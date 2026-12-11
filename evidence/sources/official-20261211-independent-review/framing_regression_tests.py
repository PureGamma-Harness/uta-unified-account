"""Independent body-framing regressions using the real stdlib over BytesIO."""
from contextlib import ExitStack
import http.client
import importlib.util
import io
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("reviewed_collector_framing", ROOT / "evidence/sources/official-20261211-v3-proposed/collector_v3.py")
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


class IndependentFramingTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        for name in ("socket", "create_connection"):
            stack.enter_context(patch.object(socket, name, side_effect=AssertionError("network forbidden")))

    def capture(self, fields, body):
        payload = b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n" + fields + b"\r\n" + body
        response = http.client.HTTPResponse(MemorySocket(payload))
        response.begin()
        response.url = URL
        record, captured = C.capture_one({"source_id": "MEMORY-FRAMING", "url": URL}, Opener(response), C.Budget(), lambda: 0)
        self.assertTrue(response.closed)
        return record, captured

    def test_known_length_premature_eof_is_prefix(self):
        record, body = self.capture(b"Content-Length: 10\r\n", b"abc")
        self.assertEqual(body, b"abc")
        self.assertFalse(record["body_complete"])
        self.assertIn("failure_kind", record)

    def test_known_length_exact_body_completes(self):
        record, body = self.capture(b"Content-Length: 3\r\n", b"abc")
        self.assertEqual(body, b"abc")
        self.assertTrue(record["body_complete"])
        self.assertNotIn("failure_kind", record)

    def test_zero_length_body_completes(self):
        record, body = self.capture(b"Content-Length: 0\r\n", b"")
        self.assertEqual(body, b"")
        self.assertTrue(record["body_complete"])

    def test_close_delimited_body_completes_at_eof(self):
        record, body = self.capture(b"Connection: close\r\n", b"abc")
        self.assertEqual(body, b"abc")
        self.assertTrue(record["body_complete"])

    def test_chunked_complete_body_completes(self):
        record, body = self.capture(b"Transfer-Encoding: chunked\r\n", b"3\r\nabc\r\n0\r\n\r\n")
        self.assertEqual(body, b"abc")
        self.assertTrue(record["body_complete"])

    def test_chunked_premature_data_eof_is_prefix(self):
        record, body = self.capture(b"Transfer-Encoding: chunked\r\n", b"3\r\nab")
        self.assertEqual(body, b"ab")
        self.assertFalse(record["body_complete"])
        self.assertIn("failure_kind", record)

    def test_chunked_missing_terminator_is_prefix(self):
        record, body = self.capture(b"Transfer-Encoding: chunked\r\n", b"3\r\nabc\r\n")
        self.assertEqual(body, b"abc")
        self.assertFalse(record["body_complete"])
        self.assertIn("failure_kind", record)

    def assert_aborted_before_next_open(self, budget):
        opener = Opener(None)
        record, body = C.capture_one({"source_id": "AFTER-ANOMALY", "url": URL}, opener, budget, lambda: 0)
        self.assertEqual(opener.calls, 0)
        self.assertEqual(body, b"")
        self.assertEqual(record["failure_kind"], "SCOPE_ABORTED_AFTER_TRANSPORT_OR_ACCOUNTING_ANOMALY")

    def test_oversized_return_counts_then_stops_shared_scope(self):
        response = http.client.HTTPResponse(MemorySocket(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 1000000000000\r\n\r\n"))
        response.begin()
        response.url = URL
        response.read1 = lambda size: b"x" * (size + 1)
        budget = C.Budget()
        record, body = C.capture_one({"source_id": "OVERSIZED", "url": URL}, Opener(response), budget, lambda: 0)
        self.assertEqual(record["failure_kind"], "TRANSPORT_READ1_CONTRACT_VIOLATION")
        self.assertEqual((len(body), budget.body_bytes), (C.CHUNK + 1, C.CHUNK + 1))
        self.assertFalse(record["body_complete"])
        self.assert_aborted_before_next_open(budget)

    def test_unknown_transport_stops_scope_without_read(self):
        class Unknown:
            headers = {"Content-Type": "text/html"}
            closed = False

            def getcode(self):
                return 200

            def geturl(self):
                return URL

            def read1(self, size):
                raise AssertionError("unknown transport must not be read")

            def close(self):
                self.closed = True

        response = Unknown()
        budget = C.Budget()
        record, body = C.capture_one({"source_id": "UNKNOWN", "url": URL}, Opener(response), budget, lambda: 0)
        self.assertEqual(record["failure_kind"], "UNKNOWN_TERMINAL_TRANSPORT")
        self.assertEqual(body, b"")
        self.assertTrue(response.closed)
        self.assert_aborted_before_next_open(budget)

    def test_missing_read1_stops_scope_without_fallback(self):
        response = http.client.HTTPResponse(MemorySocket(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 3\r\n\r\nabc"))
        response.begin()
        response.url = URL
        response.read1 = None
        response.read = lambda *args: self.fail("unbounded fallback forbidden")
        budget = C.Budget()
        record, body = C.capture_one({"source_id": "NO-READ1", "url": URL}, Opener(response), budget, lambda: 0)
        self.assertEqual(record["failure_kind"], "BOUNDED_READ1_UNAVAILABLE")
        self.assertEqual(body, b"")
        self.assert_aborted_before_next_open(budget)


if __name__ == "__main__":
    unittest.main(verbosity=2)
