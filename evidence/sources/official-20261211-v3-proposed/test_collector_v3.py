"""Offline lazy synthetic tests. No HTTP server, socket, customer API or profile."""
import importlib.util
import http.client
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import HTTPRedirectHandler, ProxyHandler, HTTPSHandler, Request

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("official_collector_v3", HERE / "collector_v3.py")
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


class MemorySocket:
    def __init__(self, stream):
        self.stream = stream

    def makefile(self, mode):
        assert mode == "rb"
        return self.stream


class LazyFile:
    def __init__(self, source):
        self.source = source
        headers = b"HTTP/1.1 200 OK\r\n" + b"".join(
            (key + ": " + value + "\r\n").encode() for key, value in source.headers.items())
        self.head = io.BytesIO(headers + ("Content-Length: " + str(source.left) + "\r\n\r\n").encode())

    def readline(self, size=-1):
        return self.head.readline(size)

    def read1(self, size):
        return self.source.read1(size)

    def read(self, *args):
        raise AssertionError("unbounded read fallback forbidden")

    def close(self):
        self.source.close()

    def flush(self):
        pass


def terminal(source):
    response = http.client.HTTPResponse(MemorySocket(LazyFile(source)))
    response.begin()
    response.url = source.url
    return response


def memory_response(headers, body):
    response = http.client.HTTPResponse(MemorySocket(io.BytesIO(
        b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n" + headers + b"\r\n" + body)))
    response.begin()
    response.url = URL
    return response


class FakeOpener:
    def __init__(self, responses, clock=None, delay=0.0):
        self.responses = iter(responses)
        self.clock, self.delay = clock, delay
        self.calls = []

    def open(self, request, timeout):
        self.calls.append((request.full_url, timeout, dict(request.header_items())))
        if self.clock:
            self.clock.value += self.delay
        response = next(self.responses)
        # Real stdlib HTTPResponse performs framing; the body remains lazy.
        if type(response) is LazyResponse and response.status == 200:
            return terminal(response)
        return response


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

    def test_real_stdlib_content_length_premature_eof_is_prefix_gap(self):
        response = memory_response(b"Content-Length: 10\r\n", b"abc")
        record, body, _, budget = self.capture([response])
        self.assertEqual(body, b"abc")
        self.assertEqual(response.length, 7)
        self.assertEqual(record["failure_kind"], "INCOMPLETE_CONTENT_LENGTH")
        self.assertFalse(record["body_complete"])
        self.assertEqual(budget.body_bytes, 3)

    def test_real_stdlib_positive_framing_variants(self):
        cases = [(b"Content-Length: 3\r\n", b"abc", "content-length"),
                 (b"Connection: close\r\n", b"abc", "close-delimited"),
                 (b"Transfer-Encoding: chunked\r\n", b"3\r\nabc\r\n0\r\n\r\n", "chunked")]
        for headers, encoded, framing in cases:
            with self.subTest(framing=framing):
                record, body, _, budget = self.capture([memory_response(headers, encoded)])
                self.assertTrue(record["body_complete"], record)
                self.assertEqual((body, budget.body_bytes), (b"abc", 3))
                self.assertEqual(record["terminal_framing"], framing)

    def test_real_stdlib_chunked_truncation_preserves_prefix_and_poison(self):
        for payload in (b"3\r\nab", b"3\r\nabc\r\n"):
            with self.subTest(payload=payload):
                record, body, _, budget = self.capture([
                    memory_response(b"Transfer-Encoding: chunked\r\n", payload)])
                self.assertFalse(record["body_complete"])
                self.assertEqual(record["failure_kind"], "IncompleteRead")
                self.assertEqual(budget.body_bytes, len(body))
                self.assertEqual(budget.poisoned, "TERMINAL_READ_EXCEPTION")

    def test_oversize_return_poison_blocks_next_target_open_and_read(self):
        first = LazyResponse(length=10**12)
        first.read1 = lambda size: b"x" * (size + 1)
        record, body, _, budget = self.capture([first])
        self.assertEqual(record["failure_kind"], "TRANSPORT_READ1_CONTRACT_VIOLATION")
        self.assertEqual((len(body), budget.body_bytes), (C.CHUNK + 1, C.CHUNK + 1))
        second = LazyResponse()
        record, body, opener, _ = self.capture([second], budget=budget)
        self.assertEqual(record["failure_kind"], "SCOPE_ABORTED_AFTER_TRANSPORT_OR_ACCOUNTING_ANOMALY")
        self.assertEqual((body, opener.calls, second.calls), (b"", [], []))

    def test_unknown_transport_poison_blocks_later_target(self):
        class Unknown(LazyResponse):
            pass
        unknown = Unknown()
        record, body, _, budget = self.capture([unknown])
        self.assertEqual(record["failure_kind"], "UNKNOWN_TERMINAL_TRANSPORT")
        self.assertTrue(unknown.closed)
        self.assertEqual((body, unknown.calls), (b"", []))
        record, _, opener, _ = self.capture([LazyResponse()], budget=budget)
        self.assertEqual(record["failure_kind"], "SCOPE_ABORTED_AFTER_TRANSPORT_OR_ACCOUNTING_ANOMALY")
        self.assertEqual(opener.calls, [])

    def test_missing_read1_has_no_fallback_and_poison_blocks_later_target(self):
        class Unknown(LazyResponse):
            read1 = None
        unknown = Unknown()
        record, body, _, budget = self.capture([unknown])
        self.assertEqual(record["failure_kind"], "BOUNDED_READ1_UNAVAILABLE")
        self.assertTrue(unknown.closed)
        self.assertEqual(body, b"")
        record, _, opener, _ = self.capture([LazyResponse()], budget=budget)
        self.assertEqual(record["failure_kind"], "SCOPE_ABORTED_AFTER_TRANSPORT_OR_ACCOUNTING_ANOMALY")
        self.assertEqual(opener.calls, [])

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
