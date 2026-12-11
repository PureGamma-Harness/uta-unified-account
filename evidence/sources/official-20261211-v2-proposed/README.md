# Replacement collector proposal — NO_GO

This directory is a source-and-scope proposal, not an executed capture. `request-plan-proposed.json` freezes the same eight targets with `execution_status=NO_GO` and `network_authorized=false`. The CLI refuses that plan before creating an opener or output paths. Independent static review and a root-authorized, separately frozen fresh scope are required for any new HTTP. Do not overwrite this proposal, the first collector, first receipts or private first bodies.

Review these files together:

- `collector_v2.py`: direct redirect error-method replacements, manual Location loop, no redirect-body read, explicit total-request and unique-URL budgets, bounded terminal read1 and absolute logical guards.
- `request-plan-proposed.json`: eight targets, <=10 attempted requests/unique URLs, <=2MiB terminal body per target and <=16MiB explicit application read returns total; HTTPS first-party document paths only; default proxy/TLS retained; no customer Authorization/Cookie headers or customer APIs.
- `test_collector_v2.py` and `offline-tests.*.txt`: 19 passing lazy synthetic tests, fake clock/opener only, socket connection forbidden, no network server.
- `../official-20261211-review/stdlib-static-review.json`: inspected stdlib source and exact original unbounded-read path. All 301/302/303/307/308 handlers in the replacement return fp directly; the default redirect handler is suppressed by build_opener's subclass rule. The HTTPError fallback is only for other status errors and does not invoke the old redirect handler first.

Offline test command (not a capture command):

```sh
python evidence/sources/official-20261211-v2-proposed/test_collector_v2.py
```

Only explicit terminal `HTTPResponse.read1(n)` return bytes enter the body budget. Redirect responses close without body reads. System proxy, TLS, HTTP parser/header and socket buffering, including bytes buffered before close, are outside this application counter; no OS/wire byte-cap proof is asserted. A transport violating read1(n)'s maximum-size contract is a GAP, not accepted evidence.

Each target has one absolute monotonic logical 30s deadline spanning all redirects and terminal reads. Guards before and after open/read/close prevent further progress after an observed overrun, and late returned body bytes are counted before rejection. Native calls cannot be cancelled by these guards; remaining socket timeout is not a hard end-to-end wall deadline. No native hard deadline is claimed.

All unknown HTTP/encoding/type/transport behavior fails closed as a GAP. Cap equality is conservatively incomplete unless EOF was observed within the cap; no extra byte is read to probe past it. No retries, implicit drain, old actor/PID operation, HTML execution, real account request, financial policy change or human signoff occurs.
