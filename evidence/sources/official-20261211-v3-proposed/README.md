# Replacement collector v3 proposal — NO_GO

The independent review of v2 commit `b033c7f9` is BLOCKED: an empty stdlib read1 return could incorrectly mark a short Content-Length body complete, and a read1 size-contract anomaly did not prevent subsequent targets opening. The independent evidence is retained in ancestor review commit `3991fee5` (cherry-picked as `c29a30c3`). The entire v2 directory, its 19-PASS author log and its manifest remain unchanged. Those 19 tests did not detect the two blockers and are not acceptance of v2.

This new directory contains a separate proposal. Its plan remains `NO_GO`, `network_authorized=false`, with the same eight targets and unchanged <=10 request/unique URL, 2MiB terminal and 16MiB returned-body limits. No new HTTP was executed. The CLI refuses this plan before opener creation or output paths.

`collector_v3.py` keeps the manual redirect aliases and close-without-read path. It accepts only exact stdlib HTTPResponse terminal objects. It validates one unambiguous supported framing mode before body reads: Content-Length, chunked, or close-delimited. On EOF, a known declared length must equal captured bytes with zero parser remainder; chunked must have reached the parser's terminal chunk state, and close-delimited EOF must have closed its input. Empty read alone no longer proves full body. Known-length premature EOF remains an incomplete prefix GAP.

Unknown transport/framing, terminal read exceptions, invalid return types and oversized read1 returns poison the shared Budget. Subsequent targets reject before opening or reading. Oversized returned bytes are counted before poisoning, and cannot produce accepted bounded-capture evidence. No unknown transport gets an unbounded-read fallback.

`test_collector_v3.py` uses a fake opener and real stdlib HTTPResponse objects over BytesIO or lazy in-memory streams. Its 25 tests cover full Content-Length/close-delimited/chunked bodies, short Content-Length and chunked bodies, the oversized read poison and zero open/read on the next target, missing read1/unknown transports, redirects, byte limits, logical deadlines and the NO_GO gate. No socket/server is created. Final offline output is in `offline-tests.stderr.txt`; the initial three failures caused by a missing flush method in the test stream are preserved in `offline-tests-attempt1.stderr.txt`. The stream was corrected and the final 25 tests passed.

```sh
python evidence/sources/official-20261211-v3-proposed/test_collector_v3.py
```

Only body bytes returned by explicit terminal read1(n) are counted. This excludes socket, TLS, proxy, HTTP headers/framing/parser buffering and wire bytes; it is not an OS/wire byte cap. Parser framing validation is bounded by the inspected stdlib semantics, not certification of stricter HTTP framing. Every target has the unchanged absolute monotonic 30s logical deadline across redirects/open/read/close; guards cannot interrupt an in-flight native call and do not establish a hard native wall deadline. Expired cleanup still closes resources.

Any new network scope requires independent review of the frozen new commit and root GO in a separate plan/scope. Do not edit old proposals or first receipts in place. Body completeness never automatically validates content markers, external financial formulas or parameters. Financial policies, runtime, signatures and production authority remain unchanged.
