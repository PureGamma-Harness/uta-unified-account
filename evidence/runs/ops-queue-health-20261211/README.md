# Queue health first results, 2026-12-11

Final source candidate **8c2883ebe318b9e5aba78e9b0939fbd9e70810bb** is based on
public PR65 `03741af89c7848e18d29f0b4848f2098d00a7d97`. No push or deployment was
performed. Every retained execution created a distinct directory and opened its
invocation, stdout, stderr and actual result with exclusive creation. The
external originals under `/workspace/uta-ops-queue-health-evidence-20261211`
remain intact; [copies.json](copies.json) binds every copied byte and input.
The [public duplicate search](public-duplicate-search.json) found no health
implementation name in 86 recovered public remote-tip/baseline commits; the new
local candidate was excluded from that search.

## Final source results

| First execution | Actual result |
| --- | --- |
| [Health Python 3.12](first-targeted-8c2883eb-py312/stderr.txt) | 20 tests, zero failures/errors/skips, actual exit 0 |
| [Health Python 3.13](first-targeted-8c2883eb-py313/stderr.txt) | 20 tests, zero failures/errors/skips, actual exit 0 |
| [Protocol, read/control owner, artifact, fresh authority and startup](first-compat-startup-8c2883eb-py312/stderr.txt) | 57 tests, zero failures/errors/skips, actual exit 0 |
| [Actual complete artifact inventory](first-actual-inventory-8c2883eb-py312/stdout.txt) | Required new loaded functions/constants and all three source hashes present; actual exit 0 |

The 57 compatibility tests comprise 17 existing QueueStore command/repayment
tests, 17 existing read/control construction and negative tests, four existing
code-binding tests, one actual fresh synthetic credit-authority
borrow/COMMIT/reopen test, and 18 owned-startup/lease tests. The lease-expiry
negative case intentionally leaves the child's lease-expired traceback in the
complete stderr; its parent assertion succeeds. Only fresh temporary synthetic
databases and newly created test children were involved. No old authority was
upgraded or resealed, and no H1/auth database, live benchmark, observer or
historical process was probed or signalled.

The literal commands and cwd are in each `invocation.json`. Final commands were:

```text
python -m unittest discover -s tests -p test_ops_queue_health.py -v
/usr/bin/python3.13 -m unittest discover -s tests -p test_ops_queue_health.py -v
python -m unittest tests.test_durable_commands tests.test_existing_services tests.test_existing_services_negative tests.test_credit_v2_code_binding tests.test_credit_v2_runtime_chain.CreditV2RuntimeChainTests.test_actual_borrow_commit_and_reopen_have_complete_original_evidence tests.test_owned_startup tests.test_worker_startup_lease -v
python /workspace/uta-ops-queue-health-evidence-20261211/verify_inventory-8c2883eb.py
```

The cwd was `/workspace/uta-ops-queue-health-20261211`. Python 3.12.14 used SQLite
3.53.1; `/usr/bin/python3.13` is Python 3.13.5 with SQLite 3.46.1. The shared host
was Linux 6.18.64 x86_64, glibc 2.41. Relevant PYTHON/UTA settings are recorded
in the invocation files; retained private DB and capture overrides were removed
for compatibility runs. [runtime-supplement.json](runtime-supplement.json)
explicitly records the later executable metadata supplement to the original
3.13 invocation, whose launcher metadata describes Python 3.12. It is not
presented as instrumentation collected inside that earlier test process.

## Code inventory and compatibility

[inventory-8c2883eb.json](inventory-8c2883eb.json) retains both complete literal
module lists: all **52** entries and artifact format **1** match the public
base. No UTA module or dynamic health import was added. The three changed
runtime modules, durable_commands, storage and durable_process, were already in
that literal list. The real complete artifact contains all **66** deployed
Python source files. The actual artifact, rather than just its method-presence
test, is retained in [current-artifact-8c2883eb.json](current-artifact-8c2883eb.json).
It includes the new QueueStore method, both metadata helpers, both read-progress
hooks and all six SQL/budget/bucket constants in loaded identity. No exclusions
or artifact parser contracts were changed.

Its Python 3.12 artifact ID is
`credit-artifact:b3af475e831aa3458a95bb2f7947880d092a01c0b933a6fa11d736096f8034b9`.
Its source digest is
`eecad4726605c2f18191071a63ffd796df2290710574c571d3d57584ebe5c92a`.
These identities describe these exact sources/runtime only. The compatibility
test installs and opens its own newly built synthetic authority using the current
artifact. It never rebinds or rebuilds an old authority seal. Deployment and
rollback constraints are in [ops-queue-health.md](../../../docs/ops-queue-health.md).

## Earlier first results remain separate

Initial source `ad6f9c4f6352b27eeb34a024aefd927fc930c0dc` had passing first runs
of 19 health tests on each runtime, 39 compatibility tests and 18 startup tests.
Self-review then found that malformed UTF-8 SQLite TEXT could fail decoding
before reaching the metadata UDF. Candidate 8c2883eb adds byte-bounded ASCII
validation and six damaged-TEXT subcases, so its first results are independently
retained above. All earlier ad6f9c4f logs and complete artifact remain available;
their passes are not substituted for final-source results. No lost earlier
health implementation, lost 14-test/private result or historical authority is
used as evidence.

The UTF-8 gap was found solely by static inspection of SQLite-to-Python TEXT
conversion before UDF entry. **No failing probe was executed (未执行失败 probe).**
There is no observed first-failure command, exit status, stdout/stderr or raw
failure capsule to retain, and no such result is claimed. The six damaged-TEXT
subcases first executed within the retained passing 8c2883eb 20-test runs.

Local milestone rule `OPS-QUEUE-HEALTH-001` is appended to
[rules.csv](../../rules.csv). This rule and the provenance clarification are
metadata only; source/tests remain candidate 8c2883eb and the existing test
results were not rerun to produce this metadata update.

These are targeted synthetic checks, not complete CI, production qualification,
financial readiness or approval to run real funds. Independent review is pending.
