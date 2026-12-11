"""Read-only exact-file audit. Never executes a collector or makes network calls."""
import csv
from datetime import datetime
from hashlib import sha256
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import stat
import subprocess

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
PUBLIC = ROOT / "evidence/sources/official-20261211-new-scope"
PRIVATE = Path("/workspace/uta-official-rules-private-new-scope-20261211")
FIRST = Path("/workspace/uta-official-rules-private-20261211/first-response")
CANDIDATE = "ba82d5b6afa84a15e0f4ee37dc69183573b395cb"
MAX_BYTES = 16 * 1024 * 1024
MAX_FILES = 64


class Reads:
    def __init__(self):
        self.total = 0
        self.objects = []

    def read(self, path, public_label):
        before = path.lstat()
        assert stat.S_ISREG(before.st_mode) and not path.is_symlink()
        assert self.total + before.st_size <= MAX_BYTES
        assert len(self.objects) < MAX_FILES
        assert str(path) not in [entry["path"] for entry in self.objects]
        data = path.read_bytes()
        after = path.lstat()
        assert (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_mode) == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_mode)
        assert len(data) == before.st_size
        self.total += len(data)
        self.objects.append({"path": str(path), "label": public_label, "bytes": len(data), "sha256": sha256(data).hexdigest(), "mode": oct(stat.S_IMODE(before.st_mode)), "pre_post_stat_identity_equal": True})
        return data


class Visible(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = []
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "template"}:
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if self.hidden and tag == self.hidden[-1]:
            self.hidden.pop()

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

    def text(self):
        return " ".join(" ".join(self.parts).split())


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode().strip()


def main():
    reads = Reads()
    names = json.loads((HERE / "new-scope-raw-review-plan.json").read_text())["public_files"]
    public = {name: reads.read(PUBLIC / name, "public/" + name) for name in names}
    plan = json.loads(public["request-plan-go.json"])
    response = json.loads(public["responses.json"])
    receipt = json.loads(public["run-result.json"])
    manifest = json.loads(public["raw-object-manifest.json"])
    assessment = json.loads(public["assessment.json"])
    proposal = json.loads((ROOT / "evidence/sources/official-20261211-v3-proposed/request-plan-proposed.json").read_text())
    assert plan["sources"] == proposal["sources"] and plan["limits"] == proposal["limits"]
    assert plan["root_authorization"]["execution_count_authorized"] == 1
    plan_hash = sha256(public["request-plan-go.json"]).hexdigest()
    assert plan_hash == receipt["plan_sha256"] == response["plan_sha256"] == "9ae7091a8b9688a3b20831ba5e6b94d6cf5050e2cf2d5890ef10824db540c7ad"
    assert stat.S_IMODE(PRIVATE.stat().st_mode) == stat.S_IMODE((PRIVATE / "raw").stat().st_mode) == 0o700
    private = {}
    assert len(manifest["objects"]) == 22
    for item in manifest["objects"]:
        relative = item["relative_private_path"]
        assert not Path(relative).is_absolute() and ".." not in Path(relative).parts
        path = PRIVATE / relative
        assert path.resolve().is_relative_to(PRIVATE.resolve())
        data = reads.read(path, "new-private/" + relative)
        assert len(data) == item["bytes"] and sha256(data).hexdigest() == item["sha256"]
        assert reads.objects[-1]["mode"] == item["mode"] == "0o600"
        private[relative] = data
    assert len(private) == 22
    assert sum(len(data) for data in private.values()) == 3995795
    assert sha256(private["collector_v3.py"]).hexdigest() == plan["pins"]["collector_sha256"] == receipt["collector_sha256"] == response["collector_sha256"] == "c22bfdd60375c28b2906aaad5d0450424cd0ebc17d592d3736767bf81c238790"
    assert private["capture.stdout.jsonl"] == public["capture.stdout.jsonl"]
    assert private["capture.stderr.txt"] == public["capture.stderr.txt"] == b""
    assert private["run-result.json"] == public["run-result.json"]
    assert private["raw/capture-result.json"] == public["responses.json"]
    assert json.loads(private["command.json"])["argv"] == receipt["argv"] == plan["execution_argv"]
    stdout = [json.loads(line) for line in public["capture.stdout.jsonl"].splitlines()]
    assert len(stdout) == len(response["records"]) == len(plan["sources"]) == 8
    assessment_records = {entry["source_id"]: entry for entry in assessment["records"]}
    records = []
    contexts = []
    requests = []
    for source, record, line in zip(plan["sources"], response["records"], stdout):
        source_id = source["source_id"]
        assert source_id == record["source_id"] == line["source_id"]
        assert source["url"] == record["requested_url"]
        assert line == {key: record[key] for key in ("source_id", "http_status", "captured_bytes", "body_complete")}
        requests.append(record["requested_url"])
        current = record["requested_url"]
        for redirect in record["redirects"]:
            assert redirect["from"] == current and redirect["status"] in (301, 302, 303, 307, 308)
            assert redirect["intermediate_body_read_bytes"] == 0
            current = redirect["to"]
            requests.append(current)
        assert current == record["resolved_url"]
        raw = private["raw/" + source_id + ".response.bin"]
        visible = private["raw/" + source_id + ".visible-text.txt"]
        assert len(raw) == record["captured_bytes"] <= 2097152
        assert sha256(raw).hexdigest() == record["captured_sha256"]
        assert record["http_status"] == 200 and record["scope_poison_reason"] is None
        assert record["semantic_status"] == "UNREVIEWED_MANUAL_CONTENT_REVIEW_REQUIRED"
        assert record["elapsed_seconds"] < 30
        if record["terminal_framing"] == "content-length":
            assert (len(raw) == record["declared_content_length"]) is record["body_complete"]
        else:
            assert record["terminal_framing"] == "chunked" and record["declared_content_length"] is None and record["body_complete"]
        first = reads.read(FIRST / (source_id + ".visible-text.txt"), "first-visible-only/" + source_id)
        assert visible == first
        author = assessment_records[source_id]
        assert sha256(visible).hexdigest() == author["visible_text_sha256"]
        assert len(visible.decode()) == author["visible_text_chars"]
        parser = Visible()
        parser.feed(raw.decode("utf-8"))
        extracted = parser.text()
        stored_visible = " ".join(visible.decode().split())
        found = [marker for marker in source["markers"] if marker.casefold() in extracted.casefold()]
        assert found == author["visible_markers_found"]
        compact_equal = re.sub(r"\s+", "", extracted) == re.sub(r"\s+", "", stored_visible)
        records.append({"source_id": source_id, "captured_bytes": len(raw), "captured_sha256": sha256(raw).hexdigest(), "recorded_body_complete": record["body_complete"], "terminal_framing": record["terminal_framing"], "declared_content_length": record["declared_content_length"], "recorded_failure_kind": record.get("failure_kind"), "elapsed_seconds": record["elapsed_seconds"], "redirects": record["redirects"], "visible_bytes": len(visible), "visible_sha256": sha256(visible).hexdigest(), "independent_html_parser_marker_matches": found, "independent_extraction_whitespace_removed_equal_to_stored_visible": compact_equal, "visible_equal_to_first_bytes": True, "semantic_review_state": "UNREVIEWED_PENDING_MANUAL_CONTEXT_REVIEW"})
        select = {"BYBIT-WALLET-20261211": ["totalEquity", "accountMMRate"], "BYBIT-COLLATERAL-20261211": ["2025-02-19", "collateralSwitch"], "BYBIT-POSITION-20261211": ["riskId"], "BINANCE-PRO-20261211": ["/sapi/v2/portfolio/account", "SPAN users"], "CME-SPAN-OVERVIEW-20261211": ["performance bond"], "CME-SPAN2-20261211": ["market risk", "liquidity", "concentration"]}.get(source_id, [])
        snippets = []
        for term in select:
            pos = extracted.casefold().find(term.casefold())
            snippets.append({"term": term, "present": pos >= 0, "context": extracted[max(0, pos - 35):pos + len(term) + 115] if pos >= 0 else ""})
        contexts.append({"source_id": source_id, "review_snippets": snippets, "found_markers": found, "normalized_extracted_chars": len(extracted)})
    total = sum(entry["captured_bytes"] for entry in records)
    assert total == response["total_application_body_read_bytes"] == 3799638 < 16777216
    assert len(requests) == response["requests_attempted"] == 10
    assert len(set(requests)) == response["unique_urls_attempted"] == 10
    assert response["scope_poison_reason"] is None
    assert receipt["execution_count"] == 1 and receipt["retries"] == 0
    assert receipt["collector_python_exit_code"] == 1 and receipt["recording_wrapper_exit_code"] == 0
    assert (receipt["finished_monotonic_ns"] - receipt["started_monotonic_ns"]) / 1e9 == receipt["elapsed_seconds"] == 6.349279444
    assert datetime.fromisoformat(receipt["started_at_utc"]) <= datetime.fromisoformat(response["finished_at_utc"]) <= datetime.fromisoformat(receipt["finished_at_utc"])
    trace_json = json.loads(public["traceability.json"])
    trace_csv = list(csv.DictReader(io.StringIO(public["traceability.csv"].decode())))
    assert trace_json["rows"] == trace_csv and len(trace_csv) == 10
    tree = git("rev-parse", CANDIDATE + "^{tree}")
    assert git("rev-parse", "HEAD^{tree}") == tree
    result = {"reviewed_commit": CANDIDATE, "reviewed_tree": tree, "network_execution": "NOT_RUN", "scope": "local exact-file RAW/semantic evidence review", "result": "MECHANICAL_CHECKS_PASS; semantic context review pending", "file_reads": {"explicit_bytes": reads.total, "unique_named_files": len(reads.objects), "max_bytes": MAX_BYTES, "max_files": MAX_FILES, "objects": reads.objects}, "private_directory_modes": {"root": "0o700", "raw": "0o700"}, "private_manifest_members_verified": 22, "private_manifest_total_bytes": 3995795, "collector_and_plan_pins_verified": True, "private_public_admin_copies_equal": True, "source_records": records, "record_count": 8, "derived_requests": len(requests), "derived_unique_urls": len(set(requests)), "returned_terminal_body_sum": total, "recorded_scope_poison": None, "traceability_equal_rows": len(trace_csv), "collector_exit": 1, "recorder_exit": 0, "recorded_execution_count": 1, "outer_elapsed_seconds": receipt["elapsed_seconds"], "utc_window": [receipt["started_at_utc"], receipt["finished_at_utc"]], "per_page_absolute_utc_recorded": False, "native_hard_deadline_proven": False, "os_wire_byte_cap_proven": False, "raw_snapshots_replay_wire_framing": False, "per_read_call_lengths_separately_logged": False, "redirect_body_zero_basis": "recorded zero plus exact pinned reviewed manual-close source; no intermediate body object/wire capture", "old_raw_read": False, "financial_tests_executed": False}
    (HERE / "new-scope-raw-checks.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"mechanical_result": "PASS", "explicit_named_bytes_read": reads.total, "unique_named_files": len(reads.objects), "raw_body_sum": total, "requests": len(requests), "unique_urls": len(set(requests)), "contexts_for_manual_review_only": contexts}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
