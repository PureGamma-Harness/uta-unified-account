# Fresh integration validation scope

Tested source: `8af7584c0a2fb184246a492b1913c17301966bd8`; tree `b050e7d90935435c8bd0b03e31de7d9b8cab49d7`. This is a Draft review candidate, production `NO_GO`.

| Run | Input scope | Result | Raw evidence |
| --- | --- | --- | --- |
| First funding selection | incomplete sparse design fixtures | 118 tests; 40 errors; exit 1 | [first raw stderr](21-fresh-funding-v3/stderr.txt) |
| Corrected funding selection | exact tracked v2/v3 schema and manual fixture files | 118 tests passed; 1024 full-field cases matched | [raw log](27-corrected-funding-v3/stderr.txt), [field stream](27-corrected-funding-v3/stdout.txt) |
| First full suite | sparse checkout omitted two `20261114-v1-*` archive dirs and stability profiles | 2321 tests; 1 failure; 7 errors; 364.810s | [summary](first-sparse-fullsuite/summary.json), [full raw log](first-sparse-fullsuite/unittest.txt) |
| Complete-checkout full suite | all 8029 tracked paths materialized; no missing input | 2321 tests passed; zero failures/errors/skips; 359.517s | [summary](complete-checkout-fullsuite/summary.json), [full raw log](complete-checkout-fullsuite/unittest.txt) |

The first full suite failed only on missing test data (`0 != 2`, one `FileNotFoundError`, six profile `KeyError` errors). Its source and tracked standard inputs were clean and unchanged. The recovery plan was then corrected to materialize the complete public tracked tree. HEAD/tree and every UTA runtime byte stayed fixed. The standard runner's selected input manifest widened from `88683409b81de12c9a7fba2f82c625e9f3c0f44956da965ddd623a2b96263d6b` to `1ad70824a69b1657bbeed1e5c9e3b6043ff766c639b5764a9fd9df2fbb6c245a`; these are two distinct input environments and the first failure remains permanent.

The complete-checkout run preserved first stdout/stderr, command, SHA, environment, native worker log, worker result and before/after source hashes. It reports source unchanged, tracked source clean before/after, no lease observations, and `production_approved: false`. [Pretest inventory](61-complete-checkout-pretest-inventory/source-inventory.json), [all tracked path identities](61-complete-checkout-pretest-inventory/tracked-tree-inventory.json), [posttest identity](posttest-source-identity.json) and [combined summary](integration-summary.json) bind the results to the source.

Runtime tree SHA256: `6586867dfce973df7340df3d5a9ab93e8149014a3bfe7994b77398b85b064b2c`. Both independent artifact source digests are `cb25bfc448d35e55a3c748f6c917cde98363bc230dab5085e7a1fb46632eaff8` across 66 Python files. Full decision/credit artifact JSON hashes are `0019b231d3e0ab2c8785af371be01c7b858b76a23127834c58ecad84e9c6cb01` / `e8d4a41286fd8fde1a6c3a462dcdbe8302968e4f003d3605ae8185b927e6f3f0`, identical before both full suites. These inventories grant no DB, lease, reseal or activation permission.

Initial main safety selections passed 14 liquidation/flag and 24 context/API/server/reservation/sequence tests. On the final source, demo, scenario with four shards, and reservation enumeration all exited 0; the safe bounded model found 2628 reachable states. They are separate from the full suite and from production capacity or financial approval.

Fixture scope and ownership: existing legacy checksum/rejection tests use fresh temporary synthetic DBs and their own children. Historical benchmark artifacts are integrity-test inputs, not current performance measurements. Profiles are read by existing mocked contract tests; no historical profile command, old DB, actor, probe or PID was invoked, queried or signalled. No credential or real customer data was accessed.

Tool failure retention: restore command 20 exited 129 because this Git version does not accept `sparse-checkout add --no-cone`; command 22 corrected it to `add --stdin` in the already non-cone worktree. Raw first stdout/stderr is byte-preserved, including trailing whitespace. Source/docs whitespace checks exclude raw logs. The complete checkout is the authoritative final test preparation; the earlier finite sparse list is retained only to explain the failure.

The original recorder and exact complete-checkout inventory script are retained under [tools](tools/). Validation commands use fresh output directories; do not run retained historical plans. [Artifact manifest](artifact-manifest.json) hashes every retained file except itself. This evidence does not replace a current multi-Python CI matrix, wheel/sdist installed validation, long-run fault/capacity qualification or owner approval for real funds.
