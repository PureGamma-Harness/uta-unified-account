"""Offline lazy synthetic tests. No HTTP server, socket, customer API or profile."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import HTTPRedirectHandler, ProxyHandler, HTTPSHandler, Request

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("official_collector_v2", HERE / "collector_v2.py")
C = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(C)
URL = "https://bybit-exchange.github.io/docs/v5/account/wallet-balance"
NEXT = "https://bybit-exchange.github.io/docs/v5/position"


class Clock:
    def __init__(self):
        self.value = 0.0

    def __call__(self):
        return self.value


class LazyResponse:
    def __init__(self, url=URL, status=200, length=5, location=None, clock=None,
                 read_delay=0.0, close_delay=0.0, fail_read=False):
        self.url, self.status, self.left = url, status, length
        self.clock, self.read_delay, self.close_delay = clock, read_delay, close_delay
        self.headers = {"Content-Type": "text/html", "Content-Encoding": "identity"}
        if location is not None:
            self.headers["Location"] = location
        self.calls = []
        self.closed = False
        self.fail_read = fail_read

    def getcode(self):
        return self.status

    def geturl(self):
        return self.url

    def read(self, *args):
        raise AssertionError("unbounded/redirect read forbidden")

    def read1(self, size):
        if self.status in C.REDIRECT_CODES:
            raise AssertionError("redirect read1 forbidden")
        self.calls.append(size)
        if self.clock:
            self.clock.value += self.read_delay
        if self.fail_read:
            raise OSError("synthetic read failure")
        amount = min(size, self.left)
        self.left -= amount
        return b"x" * amount  # Allocate only the requested chunk, never full lazy body.

    def close(self):
        self.closed = True
        if self.clock:
            self.clock.value += self.close_delay


class FakeOpener:
    def __init__(self, responses, clock=None, delay=0.0):
        self.responses = iter(responses)
        self.clock, self.delay = clock, delay
        self.calls = []

    def open(self, request, timeout):
        self.calls.append((request.full_url, timeout, dict(request.header_items())))
        if self.clock:
            self.clock.value += self.delay
        return next(self.responses)


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.no_socket = patch("socket.create_connection", side_effect=AssertionError("network forbidden in offline tests"))
        self.no_socket.start()
        self.addCleanup(self.no_socket.stop)

    def capture(self, responses, budget=None, clock=None, delay=0.0):
        clock = clock or Clock()
        opener = FakeOpener(responses, clock, delay)
        budget = budget or C.Budget()
        record, body = C.capture_one({"source_id": "SYNTHETIC", "url": URL}, opener, budget, clock)
        return record, body, opener, budget

    def test_all_redirect_aliases_return_fp_without_base_handler_or_reads(self):
        opener = C.build_capture_opener()
        redirects = [h for h in opener.handlers if isinstance(h, HTTPRedirectHandler)]
        self.assertEqual([type(h) for h in redirects], [C.NoAutomaticRedirects])
        self.assertTrue(any(isinstance(h, ProxyHandler) for h in opener.handlers))
        self.assertTrue(any(isinstance(h, HTTPSHandler) for h in opener.handlers))
        for status in C.REDIRECT_CODES:
            with self.subTest(status=status):
                response = LazyResponse(status=status, length=10**12, location=NEXT)
                with patch.object(HTTPRedirectHandler, "http_error_302", side_effect=AssertionError("base handler forbidden")):
                    returned = opener.error("http", Request(URL), response, status, "synthetic", response.headers)
                self.assertIs(returned, response)
                self.assertEqual(response.calls, [])

    def test_lazy_redirect_body_is_closed_without_reading(self):
        redirect = LazyResponse(status=302, length=10**12, location=NEXT)
        terminal = LazyResponse(url=NEXT)
        record, body, opener, budget = self.capture([redirect, terminal])
        self.assertTrue(redirect.closed and terminal.closed)
        self.assertEqual(redirect.calls, [])
        self.assertEqual(body, b"xxxxx")
        self.assertTrue(record["body_complete"])
        self.assertEqual((budget.requests, budget.body_bytes), (2, 5))
        self.assertEqual(record["redirects"][0]["intermediate_body_read_bytes"], 0)
        for _, _, headers in opener.calls:
            self.assertFalse({k.lower() for k in headers} & {"authorization", "cookie"})

    def test_non_document_redirect_is_closed_and_never_requested(self):
        for location in ("https://example.com/docs/", "http://bybit-exchange.github.io/docs/",
                         "https://bybit-exchange.github.io/api/v5/order", NEXT + "?secret=x",
                         NEXT + "#section", "https://user@bybit-exchange.github.io/docs/",
                         "https://bybit-exchange.github.io:444/docs/", "https://bybit-exchange.github.io/docs/%2e%2e/api"):
            with self.subTest(location=location):
                redirect = LazyResponse(status=301, location=location)
                record, body, opener, _ = self.capture([redirect])
                self.assertEqual(record["failure_kind"], "URL_OUTSIDE_PUBLIC_DOCUMENT_SCOPE")
                self.assertTrue(redirect.closed)
                self.assertEqual((len(opener.calls), len(body)), (1, 0))

    def test_redirect_without_location_is_gap_and_closed(self):
        response = LazyResponse(status=303)
        record, _, opener, _ = self.capture([response])
        self.assertEqual(record["failure_kind"], "REDIRECT_LOCATION_MISSING")
        self.assertEqual(len(opener.calls), 1)
        self.assertTrue(response.closed)

    def test_repeated_url_uses_request_budget_not_just_unique_count(self):
        budget = C.Budget()
        budget.requests = 9
        response = LazyResponse(status=307, location=URL)
        record, _, opener, budget = self.capture([response], budget)
        self.assertEqual(record["failure_kind"], "REQUEST_COUNT_LIMIT")
        self.assertEqual((len(opener.calls), budget.requests, len(budget.seen)), (1, 10, 1))

    def test_fourth_redirect_is_closed_then_stopped(self):
        responses = [LazyResponse(status=308, location=URL, length=10**12) for _ in range(4)]
        record, _, opener, _ = self.capture(responses)
        self.assertEqual(record["failure_kind"], "REDIRECT_COUNT_LIMIT")
        self.assertEqual(len(opener.calls), 4)
        self.assertTrue(all(r.closed and not r.calls for r in responses))

    def test_lazy_large_terminal_never_reads_past_two_mib(self):
        response = LazyResponse(length=10**12)
        record, body, _, budget = self.capture([response])
        self.assertEqual((len(body), budget.body_bytes), (C.BODY_CAP, C.BODY_CAP))
        self.assertEqual(record["failure_kind"], "BODY_OR_TOTAL_LIMIT_REACHED")
        self.assertFalse(record["body_complete"])
        self.assertEqual(sum(response.calls), C.BODY_CAP)
        self.assertLessEqual(max(response.calls), C.CHUNK)

    def test_total_budget_limits_final_read_and_blocks_next_target(self):
        budget = C.Budget()
        budget.body_bytes = C.TOTAL_CAP - 3
        response = LazyResponse(length=10**12)
        record, body, _, budget = self.capture([response], budget)
        self.assertEqual((body, response.calls, budget.body_bytes), (b"xxx", [3], C.TOTAL_CAP))
        self.assertFalse(record["body_complete"])
        record, _, opener, _ = self.capture([], budget)
        self.assertEqual(record["failure_kind"], "TOTAL_BODY_LIMIT")
        self.assertEqual(opener.calls, [])

    def test_eof_below_cap_is_complete(self):
        record, body, _, _ = self.capture([LazyResponse(length=17)])
        self.assertTrue(record["body_complete"])
        self.assertEqual(body, b"x" * 17)

    def test_open_return_at_deadline_is_closed_without_read(self):
        response = LazyResponse()
        record, body, opener, _ = self.capture([response], delay=30.0)
        self.assertEqual(record["failure_kind"], "ABSOLUTE_LOGICAL_DEADLINE")
        self.assertEqual((body, response.calls), (b"", []))
        self.assertTrue(response.closed)
        self.assertLessEqual(opener.calls[0][1], 30.0)

    def test_late_read_bytes_are_counted_and_complete_is_false(self):
        clock = Clock()
        response = LazyResponse(clock=clock, read_delay=30.0, length=11)
        record, body, _, budget = self.capture([response], clock=clock)
        self.assertEqual((len(body), budget.body_bytes), (11, 11))
        self.assertEqual(record["failure_kind"], "ABSOLUTE_LOGICAL_DEADLINE")
        self.assertFalse(record["body_complete"])
        self.assertTrue(response.closed)

    def test_deadline_spans_redirect_open_and_terminal_read(self):
        clock = Clock()
        redirect = LazyResponse(status=302, location=NEXT)
        response = LazyResponse(url=NEXT, clock=clock, read_delay=11.0)
        record, body, opener, _ = self.capture([redirect, response], clock=clock, delay=10.0)
        self.assertEqual([call[1] for call in opener.calls], [30.0, 20.0])
        self.assertEqual(record["failure_kind"], "ABSOLUTE_LOGICAL_DEADLINE")
        self.assertEqual(len(body), 5)

    def test_redirect_close_crossing_deadline_prevents_next_open(self):
        clock = Clock()
        response = LazyResponse(status=302, location=NEXT, clock=clock, close_delay=30.0)
        record, _, opener, _ = self.capture([response], clock=clock)
        self.assertEqual(record["failure_kind"], "ABSOLUTE_LOGICAL_DEADLINE")
        self.assertEqual(len(opener.calls), 1)

    def test_terminal_close_crossing_deadline_invalidates_completion(self):
        clock = Clock()
        response = LazyResponse(length=0, clock=clock, close_delay=30.0)
        record, _, _, _ = self.capture([response], clock=clock)
        self.assertEqual(record["failure_kind"], "ABSOLUTE_LOGICAL_DEADLINE")
        self.assertFalse(record["body_complete"])

    def test_expired_guard_raises_before_new_native_operation(self):
        with self.assertRaisesRegex(TimeoutError, "ABSOLUTE_LOGICAL_DEADLINE"):
            C.remaining(30.0, lambda: 30.0)

    def test_expired_close_pre_guard_still_cleans_up(self):
        response = LazyResponse()
        with self.assertRaisesRegex(TimeoutError, "ABSOLUTE_LOGICAL_DEADLINE"):
            C.close_response(response, 30.0, lambda: 30.0)
        self.assertTrue(response.closed)

    def test_read_error_closes_response_and_preserves_gap(self):
        response = LazyResponse(fail_read=True)
        record, body, _, _ = self.capture([response])
        self.assertEqual(record["failure_kind"], "OSError")
        self.assertEqual(body, b"")
        self.assertTrue(response.closed)

    def test_non_200_or_encoding_or_type_never_reads_body(self):
        cases = [LazyResponse(status=403), LazyResponse(), LazyResponse()]
        cases[1].headers["Content-Encoding"] = "gzip"
        cases[2].headers["Content-Type"] = "application/json"
        for response in cases:
            with self.subTest(headers=response.headers, status=response.status):
                record, body, _, _ = self.capture([response])
                self.assertFalse(record["body_complete"])
                self.assertEqual((body, response.calls), (b"", []))
                self.assertTrue(response.closed)

    def test_no_go_plan_refuses_before_output_or_opener_creation(self):
        with tempfile.TemporaryDirectory() as folder:
            private = Path(folder) / "private"
            public = Path(folder) / "result.json"
            with patch.object(C, "build_capture_opener", side_effect=AssertionError("no opener on NO_GO")):
                with self.assertRaisesRegex(SystemExit, "NO_GO"):
                    C.main(["--plan", str(HERE / "request-plan-proposed.json"),
                            "--private-dir", str(private), "--public-output", str(public)])
            self.assertFalse(private.exists() or public.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
