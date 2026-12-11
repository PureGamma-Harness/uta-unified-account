# SAFE local package evidence

This directory records the first ordinary package/install execution for source
`6f4cdf42efc9cc8cb3593a6c11742599c62a84df`, followed by read-only recovery checks.
See the [report](../../docs/release-package-6f4cdf42-20261211.md) for scope and
the unexecuted deployment/rollback procedure. The working source was clean at
the first execution and immediately before this evidence export. Runtime and
packaging implementation files are unchanged by this documentation commit.

`copy-receipts.json` binds 31 exact SAFE copies to retained originals.
`artifact-manifest.json` is the unmodified first archive verifier output.
`installed-report.json` records the separate ordinary 8-test / 8-CLI exercise.
`installed-funding-result.json` and `raw/installed-funding-tests.*.txt` record
the additional 117 methods and actual 1024-case marker. The two identity-only
reports each represent zero functional tests. The proposal's original
`PROPOSED_ONLY_NOT_ASSEMBLED_OR_EXECUTED` status is preserved as historical plan
text; `funding-addon-inputs.json` records the subsequent authorization and copy,
and the actual result/output records execution.

`phase-summary.json` carries timings, exits and logical post-phase inventories.
`private-log-receipts.json` rechecks all 24 original phase streams without
publishing pip/build raw logs. `retained-byte-audit.json` records static archive,
input, log, output, and installed-byte checks after reattachment. The first
static finalization attempts and their parser corrections are disclosed in
`recovery-finalization-notes.json`; they are not package execution attempts.
`rules.csv` contains LOCAL engineering installation rules only, with no claim
of exchange policy or financial sign-off. `public-evidence-manifest.json` hashes
every file in this new evidence directory except itself, plus the report and
the updated package-validation index.

Original raw phase logs, all plans/addenda, both venvs, input staging, and exact
binaries remain at `/workspace/package-6f4cdf42-20261211`. No original first
output was overwritten. Binaries are local only. The public raw allowlist
contains synthetic CLI output and pure funding unittest/import traces; no
network/pip raw logs, database files, source copies, or credential values are
exported. Logical resource observations are not kernel quotas or native peak
measurements. Production, financial activation, real-funds, HA, capacity, old
API25 custom captures, and cross-version remote CI remain outside this result.
