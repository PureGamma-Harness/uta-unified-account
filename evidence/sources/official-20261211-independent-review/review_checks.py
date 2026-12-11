"""Independent memory-only checks; no network server or socket is created."""
from contextlib import ExitStack
from hashlib import sha256
import http.client
import importlib.util
import io
import json
from pathlib import Path
import socket
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
PROPOSED = ROOT / "evidence/sources/official-20261211-v2-proposed"
SPEC = importlib.util.spec_from_file_location("reviewed_collector", PROPOSED / "collector_v2.py")
C = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(C)
URL = "https://bybit-exchange.github.io/docs/v5/account/wallet-balance"


class MemorySocket:
    def __init__(self, payload):
        self.payload = payload

    def makefile(self, mode):
        assert mode == "rb"
        return io.BytesIO(self.payload)


class Opener:
    def __init__(self, response):
        self.response = response
        self.calls = 0

    def open(self, request, timeout):
        self.calls += 1
        assert request.full_url == URL and 0 < timeout <= 30
        return self.response


class LazyResponse:
    def __init__(self, oversized=False, unknown=False):
        self.headers = {"Content-Type": "text/html"}
        self.calls = []
        self.closed = False
        self.oversized = oversized
        self.done = False
        if unknown:
            self.read1 = None

    def getcode(self):
        return 200

    def geturl(self):
        return URL

    def read(self, *args):
        raise AssertionError("unbounded read forbidden")

    def read1(self, size):
        self.calls.append(size)
        if self.oversized:
            return b"x" * (size + 1)
        if not self.done:
            self.done = True
            return b"x"
        return b""

    def close(self):
        self.closed = True


def memory_response(payload):
    response = http.client.HTTPResponse(MemorySocket(payload))
    response.begin()
    response.url = URL
    return response


def main():
    with ExitStack() as stack:
        for name in ("socket", "create_connection"):
            stack.enter_context(patch.object(socket, name, side_effect=AssertionError("network forbidden")))
        response = memory_response(b"HTTP/1.1 200 OK\r\nContent-Length: 10\r\nContent-Type: text/html\r\n\r\nabc")
        record, body = C.capture_one({"source_id": "MEMORY-TRUNCATED", "url": URL}, Opener(response), C.Budget(), lambda: 0)
        results = [{
            "case": "premature_eof_with_content_length",
            "network_execution": "NOT_RUN",
            "fixture": "stdlib HTTPResponse over BytesIO; advertised Content-Length 10, available body 3",
            "captured_bytes": len(body),
            "captured_sha256": sha256(body).hexdigest(),
            "remaining_declared_body_bytes": response.length,
            "actual_body_complete": record["body_complete"],
            "expected_body_complete": False,
            "failure_kind": record.get("failure_kind"),
            "body_hash_scope_correct": not record["body_complete"],
        }]
        budget = C.Budget()
        first = LazyResponse(oversized=True)
        first_opener = Opener(first)
        first_record, first_body = C.capture_one({"source_id": "OVERSIZED", "url": URL}, first_opener, budget, lambda: 0)
        second = LazyResponse()
        second_opener = Opener(second)
        second_record, second_body = C.capture_one({"source_id": "AFTER-OVERSIZED", "url": URL}, second_opener, budget, lambda: 0)
        results.append({
            "case": "accounting_anomaly_fail_stop",
            "network_execution": "NOT_RUN",
            "first_failure_kind": first_record.get("failure_kind"),
            "first_returned_bytes": len(first_body),
            "first_requested_bytes": first.calls,
            "second_open_calls": second_opener.calls,
            "second_read1_calls": second.calls,
            "expected_second_open_calls": 0,
            "expected_second_read1_calls": [],
            "second_body_complete": second_record["body_complete"],
        })
        unknown = LazyResponse(unknown=True)
        unknown_opener = Opener(unknown)
        unknown_record, unknown_body = C.capture_one({"source_id": "UNKNOWN", "url": URL}, unknown_opener, C.Budget(), lambda: 0)
        results.append({
            "case": "unknown_read1_fails_without_read_fallback",
            "network_execution": "NOT_RUN",
            "failure_kind": unknown_record.get("failure_kind"),
            "captured_bytes": len(unknown_body),
            "closed": unknown.closed,
            "body_complete": unknown_record["body_complete"],
        })
        print(json.dumps({"cases": results}, indent=2))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
