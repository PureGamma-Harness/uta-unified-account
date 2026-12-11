"""Public-document collector proposal. The frozen NO_GO plan refuses network use.

Only bytes returned by explicit terminal read1(n) calls are budgeted. Socket,
TLS, proxy and HTTP-parser buffering are outside that count. Logical deadline
guards cannot cancel an in-flight native call and are not a hard wall timer.
"""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from http.client import HTTPResponse
import os
from pathlib import Path
import time
import re
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ALLOWED_PATHS = {
    "bybit-exchange.github.io": ("/docs/",),
    "developers.binance.com": ("/docs/", "/en/docs/"),
    "www.cmegroup.com": ("/clearing/risk-management/", "/solutions/risk-management/"),
}
REDIRECT_CODES = (301, 302, 303, 307, 308)
BODY_CAP = 2 * 1024 * 1024
TOTAL_CAP = 16 * 1024 * 1024
MAX_REQUESTS = 10
MAX_UNIQUE = 10
MAX_REDIRECTS = 3
SECONDS = 30.0
CHUNK = 65536


def safe_url(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or parsed.hostname not in ALLOWED_PATHS
            or parsed.port not in (None, 443) or parsed.username or parsed.password
            or parsed.query or parsed.fragment or "%" in parsed.path
            or "\\" in value or any(ord(c) <= 32 or ord(c) == 127 for c in value)
            or ".." in parsed.path.split("/")
            or not parsed.path.startswith(ALLOWED_PATHS.get(parsed.hostname, ()))):
        raise ValueError("URL_OUTSIDE_PUBLIC_DOCUMENT_SCOPE")
    return value


class NoAutomaticRedirects(HTTPRedirectHandler):
    # build_opener suppresses its default HTTPRedirectHandler because this is
    # its subclass. Each supported alias is replaced: no base method, drain,
    # redirect_request or recursive parent.open can run along this path.
    def http_error_302(self, req, fp, code, msg, headers):
        return fp

    http_error_301 = http_error_302
    http_error_303 = http_error_302
    http_error_307 = http_error_302
    http_error_308 = http_error_302


def build_capture_opener():
    # Default ProxyHandler and HTTPSHandler retain system proxy/TLS behavior.
    # No cookie jar, customer-auth handler, TLS bypass or environment dump.
    return build_opener(NoAutomaticRedirects())


class Budget:
    def __init__(self):
        self.requests = 0
        self.seen = set()
        self.body_bytes = 0
        self.poisoned = None

    def poison(self, reason):
        if self.poisoned is None:
            self.poisoned = reason

    def reserve(self, url):
        if self.poisoned is not None:
            raise ValueError("SCOPE_ABORTED_AFTER_TRANSPORT_OR_ACCOUNTING_ANOMALY")
        safe_url(url)
        if self.requests >= MAX_REQUESTS:
            raise ValueError("REQUEST_COUNT_LIMIT")
        if url not in self.seen and len(self.seen) >= MAX_UNIQUE:
            raise ValueError("UNIQUE_URL_LIMIT")
        if self.body_bytes >= TOTAL_CAP:
            raise ValueError("TOTAL_BODY_LIMIT")
        self.requests += 1
        self.seen.add(url)


def remaining(deadline, clock):
    left = deadline - clock()
    if left <= 0:
        raise TimeoutError("ABSOLUTE_LOGICAL_DEADLINE")
    return min(SECONDS, left)


def close_response(response, deadline, clock):
    # The pre-guard records expiry but never skips mandatory resource cleanup.
    expired = None
    try:
        remaining(deadline, clock)
    except TimeoutError as exc:
        expired = exc
    try:
        response.close()
    finally:
        remaining(deadline, clock)
    if expired is not None:
        raise expired


def terminal_framing(response, budget):
    # Only the exact stdlib terminal type has the framing semantics reviewed
    # here. Unknown wrappers/subclasses are not assumed to implement read1(n).
    if not callable(getattr(response, "read1", None)):
        budget.poison("BOUNDED_READ1_UNAVAILABLE")
        raise ValueError("BOUNDED_READ1_UNAVAILABLE")
    if type(response) is not HTTPResponse:
        budget.poison("UNKNOWN_TERMINAL_TRANSPORT")
        raise ValueError("UNKNOWN_TERMINAL_TRANSPORT")
    lengths = response.headers.get_all("Content-Length", [])
    transfers = response.headers.get_all("Transfer-Encoding", [])
    if len(lengths) > 1 or len(transfers) > 1 or (lengths and transfers):
        budget.poison("AMBIGUOUS_RESPONSE_FRAMING")
        raise ValueError("AMBIGUOUS_RESPONSE_FRAMING")
    if transfers:
        if transfers[0].strip().lower() != "chunked" or not response.chunked:
            budget.poison("UNKNOWN_TRANSFER_FRAMING")
            raise ValueError("UNKNOWN_TRANSFER_FRAMING")
        return "chunked", None
    if lengths:
        value = lengths[0].strip()
        if not re.fullmatch(r"[0-9]+", value):
            budget.poison("INVALID_CONTENT_LENGTH")
            raise ValueError("INVALID_CONTENT_LENGTH")
        try:
            declared = int(value)
        except ValueError:
            budget.poison("INVALID_CONTENT_LENGTH")
            raise ValueError("INVALID_CONTENT_LENGTH")
        if response.length != declared:
            budget.poison("CONTENT_LENGTH_STATE_MISMATCH")
            raise ValueError("CONTENT_LENGTH_STATE_MISMATCH")
        return "content-length", declared
    if response.length is not None or response.chunked or not response.will_close:
        budget.poison("UNKNOWN_CLOSE_DELIMITED_FRAMING")
        raise ValueError("UNKNOWN_CLOSE_DELIMITED_FRAMING")
    return "close-delimited", None


def validate_terminal_eof(response, framing, declared, captured, budget):
    # HTTPResponse.read1() can return b'' for premature known-length EOF
    # without raising IncompleteRead. EOF alone is not full-body evidence.
    if framing == "content-length":
        if captured != declared or response.length != 0:
            raise ValueError("INCOMPLETE_CONTENT_LENGTH")
    elif framing == "chunked":
        if response.chunk_left is not None or response.fp is not None:
            raise ValueError("INCOMPLETE_CHUNKED_BODY")
    elif framing == "close-delimited":
        if response.fp is not None:
            budget.poison("CLOSE_DELIMITED_EOF_STATE_MISMATCH")
            raise ValueError("CLOSE_DELIMITED_EOF_STATE_MISMATCH")
    else:
        budget.poison("UNKNOWN_EOF_FRAMING")
        raise ValueError("UNKNOWN_EOF_FRAMING")


def capture_one(source, opener, budget, clock=time.monotonic):
    """One target including redirects; no retries and no redirect body reads."""
    started = clock()
    deadline = started + SECONDS
    current = safe_url(source["url"])
    raw = bytearray()
    record = {"source_id": source["source_id"], "requested_url": current,
              "resolved_url": current, "redirects": [], "http_status": None,
              "body_complete": False, "logical_deadline_seconds": SECONDS,
              "semantic_status": "UNREVIEWED_MANUAL_CONTENT_REVIEW_REQUIRED"}
    response = None
    try:
        while True:
            remaining(deadline, clock)
            budget.reserve(current)
            request = Request(current, headers={
                "User-Agent": "UTA-Public-Docs-Review/20261211-v3",
                "Accept": "text/html,application/xhtml+xml;q=0.9",
                "Accept-Encoding": "identity"})
            timeout = remaining(deadline, clock)
            try:
                response = opener.open(request, timeout=timeout)
            except HTTPError as exc:
                # Nonredirect HTTP errors are closed below without body reads.
                # Redirects never reach default HTTPRedirectHandler: see aliases.
                response = exc
            remaining(deadline, clock)
            record["http_status"] = response.getcode()
            record["resolved_url"] = safe_url(response.geturl())
            if record["resolved_url"] != current:
                raise ValueError("UNEXPECTED_AUTOMATIC_REDIRECT")
            if record["http_status"] in REDIRECT_CODES:
                location = response.headers.get("Location")
                # Closing the intermediate response is deliberate. No .read(),
                # .read1(), iteration, context-manager drain or base redirect.
                intermediate = response
                response = None
                close_response(intermediate, deadline, clock)
                if not location:
                    raise ValueError("REDIRECT_LOCATION_MISSING")
                target = safe_url(urljoin(current, location))
                if len(record["redirects"]) >= MAX_REDIRECTS:
                    raise ValueError("REDIRECT_COUNT_LIMIT")
                record["redirects"].append({"status": record["http_status"],
                                             "from": current, "to": target,
                                             "intermediate_body_read_bytes": 0})
                current = target
                continue
            if record["http_status"] != 200:
                raise ValueError("HTTP_STATUS_GAP")
            encoding = response.headers.get("Content-Encoding", "identity").lower()
            record["content_encoding"] = encoding
            record["content_type"] = response.headers.get("Content-Type", "")[:100]
            if encoding not in ("", "identity"):
                raise ValueError("CONTENT_ENCODING_GAP")
            if record["content_type"].split(";", 1)[0].lower() not in ("text/html", "application/xhtml+xml"):
                raise ValueError("CONTENT_TYPE_GAP")
            framing, declared = terminal_framing(response, budget)
            record["terminal_framing"] = framing
            record["declared_content_length"] = declared
            while len(raw) < BODY_CAP and budget.body_bytes < TOTAL_CAP:
                size = min(CHUNK, BODY_CAP - len(raw), TOTAL_CAP - budget.body_bytes)
                remaining(deadline, clock)
                try:
                    chunk = response.read1(size)
                except Exception:
                    budget.poison("TERMINAL_READ_EXCEPTION")
                    raise
                if type(chunk) is not bytes:
                    budget.poison("UNKNOWN_READ1_RETURN_TYPE")
                    raise ValueError("UNKNOWN_READ1_RETURN_TYPE")
                # Count returned bytes before checking a late return. These are
                # actual application read bytes, even when deadline validation fails.
                raw.extend(chunk)
                budget.body_bytes += len(chunk)
                if len(chunk) > size:
                    budget.poison("TRANSPORT_READ1_CONTRACT_VIOLATION")
                    raise ValueError("TRANSPORT_READ1_CONTRACT_VIOLATION")
                remaining(deadline, clock)
                if not chunk:
                    validate_terminal_eof(response, framing, declared, len(raw), budget)
                    record["body_complete"] = True
                    break
            if not record["body_complete"]:
                raise ValueError("BODY_OR_TOTAL_LIMIT_REACHED")
            remaining(deadline, clock)
            break
    except Exception as exc:
        record["body_complete"] = False
        record["failure_kind"] = str(exc) if isinstance(exc, (ValueError, TimeoutError)) else type(exc).__name__
    finally:
        if response is not None:
            try:
                close_response(response, deadline, clock)
            except Exception as exc:
                record["body_complete"] = False
                record["failure_kind"] = str(exc) if isinstance(exc, (ValueError, TimeoutError)) else type(exc).__name__
    body = bytes(raw)
    record.update(captured_bytes=len(body), captured_sha256=sha256(body).hexdigest(),
                  hash_scope="captured prefix; full terminal body only when body_complete=true",
                  elapsed_seconds=round(clock() - started, 6),
                  scope_poison_reason=budget.poisoned,
                  external_parameters="UNDETERMINED", production_approved=False)
    return record, body


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--private-dir", required=True, type=Path)
    parser.add_argument("--public-output", required=True, type=Path)
    args = parser.parse_args(argv)
    plan_bytes = args.plan.read_bytes()
    plan = json.loads(plan_bytes)
    # The submitted proposal is NO_GO. Authorization requires a new reviewed
    # plan, not a CLI switch, and never changes this frozen proposal in place.
    if plan.get("execution_status") != "GO" or plan.get("network_authorized") is not True:
        raise SystemExit("NO_GO: proposed scope has no network authorization")
    sources = plan["sources"]
    if len(sources) != 8 or len({safe_url(s["url"]) for s in sources}) != 8:
        raise ValueError("FIXED_EIGHT_TARGETS_REQUIRED")
    expected = {"per_terminal_body_bytes": BODY_CAP, "total_application_body_read_bytes": TOTAL_CAP,
                "max_requests_including_redirects": MAX_REQUESTS, "max_unique_urls": MAX_UNIQUE,
                "max_redirects_per_target": MAX_REDIRECTS, "per_target_logical_deadline_seconds": SECONDS,
                "retry_count": 0}
    if plan.get("limits") != expected:
        raise ValueError("FROZEN_LIMITS_MISMATCH")
    os.umask(0o077)
    if args.public_output.exists():
        raise ValueError("OUTPUT_MUST_BE_NEW")
    args.private_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
    opener = build_capture_opener()
    budget = Budget()
    records = []
    for source in sources:
        record, body = capture_one(source, opener, budget)
        (args.private_dir / (source["source_id"] + ".response.bin")).write_bytes(body)
        records.append(record)
        print(json.dumps({key: record[key] for key in ("source_id", "http_status", "captured_bytes", "body_complete")}), flush=True)
    result = {"schema_version": 2, "base_commit": plan["base_commit"],
              "plan_sha256": sha256(plan_bytes).hexdigest(),
              "collector_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
              "finished_at_utc": datetime.now(timezone.utc).isoformat(),
              "requests_attempted": budget.requests, "unique_urls_attempted": len(budget.seen),
              "total_application_body_read_bytes": budget.body_bytes, "records": records,
              "scope_poison_reason": budget.poisoned,
              "budget_scope": "explicit terminal read1 returns; excludes transport/parser buffering",
              "content_gaps_automatically_closed": False,
              "native_hard_deadline_proven": False, "os_wire_byte_cap_proven": False,
              "financial_policy_changed": False, "production_approved": False}
    args.public_output.parent.mkdir(parents=True, exist_ok=True)
    with args.public_output.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    (args.private_dir / "capture-result.json").write_text(json.dumps(result, indent=2) + "\n")
    return int(any(not record["body_complete"] or record["http_status"] != 200 for record in records))


if __name__ == "__main__":
    raise SystemExit(main())
