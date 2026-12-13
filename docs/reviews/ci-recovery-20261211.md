# 2026-12-11 CI evidence recovery

The current PR 65 matrix remains **7 success / 1 failure; overall failed**. This restored workspace newly queried GitHub and downloaded eight unit evidence ZIPs. The earlier machine's local private archives and unpushed branches were unavailable; this report does not claim to preserve or reread them. Production remains **NO_GO**.

## Current matrix

The frozen run IDs are [push 44629996781](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/44629996781) and [PR 44630006363](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/44630006363). PR 65 describes them as the first runs. The connector exposes latest-attempt jobs, first page only, and omits `run_attempt`; the attempt counter cannot be independently attested with this response. Each response returned the complete four-job Python matrix, and all returned outcomes are retained.

| Event | Python | Job | Outcome | Tests / failures / errors / skips | Unit artifact |
| --- | --- | --- | --- | --- | --- |
| push | 3.10 | [135933770492](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/44629996781/job/135933770492) | success | 2306 / 0 / 0 / 0 | 14581621095 |
| push | 3.11 | [135933769880](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/44629996781/job/135933769880) | success | 2306 / 0 / 0 / 0 | 14582245932 |
| push | 3.12 | [135933770387](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/44629996781/job/135933770387) | success | 2306 / 0 / 0 / 0 | 14582425607 |
| push | 3.13 | [135933770489](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/44629996781/job/135933770489) | success | 2306 / 0 / 0 / 0 | 14582605145 |
| pull_request | 3.10 | [135933800791](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/44630006363/job/135933800791) | success | 2306 / 0 / 0 / 0 | 14582036138 |
| pull_request | 3.11 | [135933801369](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/44630006363/job/135933801369) | failure | 2306 / 1 / 0 / 0 | 14581436388 |
| pull_request | 3.12 | [135933801207](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/44630006363/job/135933801207) | success | 2306 / 0 / 0 / 0 | 14581885626 |
| pull_request | 3.13 | [135933801493](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/44630006363/job/135933801493) | success | 2306 / 0 / 0 / 0 | 14582565163 |

All eight unit summaries attest clean tracked source before and after, unchanged source, and `production_approved=false`. Their 421-entry before/after source digest maps are equal across all eight summaries. Push unit summaries bind head `03741af89c7848e18d29f0b4848f2098d00a7d97`; PR unit summaries bind merge `91cb9580f74e27f18404050bab8194a2c65f0cf4`. Locally read Git objects confirm both trees are `7679291ce075a819b1c88975db574a74d6c304e2`; the merge parents are `27e9442d4939465482f191fef318380dd131a2e2` and `03741af89c7848e18d29f0b4848f2098d00a7d97`.

All eight ZIP sizes and SHA-256 values match newly queried provider metadata. Every member was read with CRC validation within the 8 MiB expansion limit; each `unittest.txt` digest matches its summary's `test_log_sha256`. Each raw unit log contains 112 `test_funding_hold_*` methods individually ending in plain `ok`, plus the completed 1,024-case full-field record: OK 512 / REJECT 414 / UNSUPPORTED 98, request SHA-256 `2f3aa186af89944f3429efc05fb9ba5d67c05c932ded00012f4a1ebc75f28a9f`, and both response SHA-256 values `304358380e96d40b7b786c87c6bba365504084da5120b9ef80f7742c461233fc`. This does not turn the overall failed matrix into a pass.

## Retained failure

The newly read [Python 3.11 job 135933801369](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/44630006363/job/135933801369) ran Python 3.11.18 / SQLite 3.46.1 and recorded 2,306 tests / 1 failure / 0 errors / 0 skips. Its unit artifact `14581436388` is 112,880 bytes, ZIP SHA-256 `c11ef9b0f28f9544e91f9696d5012aeb79378e8585820ae4f05ab148f0d07f7d`. All three members (546,228 expanded bytes) passed CRC; the raw unit log SHA-256 is `c7fd1f0c955c8ecd56b0a16d4e18918a4ddf9d3b3ed4fae1a862295981a60be9`. The separately recovered provider-decoded job log is 26,790 UTF-8 bytes, SHA-256 `3e89086b4ebf138acc763a2013d2ccf4e01ed397033ab18ccce2528f1f743f4d`.

The only failed assertion is `test_own_short_financial_writer_does_not_poison_live_startup_renewal` at [tests/test_startup_write_contention.py:140](https://github.com/PureGamma-Harness/uta-unified-account/blob/03741af89c7848e18d29f0b4848f2098d00a7d97/tests/test_startup_write_contention.py#L140): `StartupError(startup_keeper_failed)` caused by `WriterFenceError(lease_expired)`. Phases are entered / constructed / writer_held / renewal_requested true, finished false. The startup test bytes match the parent, SHA-256 `4cdeec91fd4f722097e771dcf6f0e3e756311b6589f32e32c717f4e9709ab706`.

The [exact extracted failure JSON](../evidence/ci-recovery-20261211/failure-startup-evidence.json) retains all 17 observed events, `truncated=false`, with no collection or snapshot failure. The observed gap from `sleep_return` to `writer_return_and_held_cleared` is 300.428892 ms. These are test observations, without lease-clock or COMMIT attestation; they do not establish the underlying cause. The failed job skipped subsequent compile, scenario, model, build and installed-package execution. Startup/renewal integration remains blocked pending causal investigation.

## Prior failures and limits

The original PR 65 head `7a4f41a6c676e2da6f63f42f30fafd5f62adfcaf` still returns four failed jobs for [push 44374507297](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/44374507297) and four for [PR 44374579916](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/44374579916). This recovery retrieved metadata only for those runs and makes no fresh claim to their unit ZIPs, test counts or individual error stacks.

PR 67 metadata binds head `8f173cef3878a16148ae896df44843d6c1cce683`, base `7a4f41a6c676e2da6f63f42f30fafd5f62adfcaf`. Its [push 44375846527](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/44375846527) and [PR 44376070432](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/44376070432) each return four failures. Its PR body records source `21a565889356c17ee7ea77dbf0454b01a28884a9`, 29 author tests and eight independent synthetic tests; those are prior statements, not rerun results from this recovery. No PR 67 raw logs or artifacts were downloaded.

Seven current jobs report successful package and isolated-install steps in job metadata. Those package artifacts, inner wheels and raw source archives were not read in this recovery, so no fresh package or installed-component audit is claimed. D2 financial integration, authentication and actual deployment inventory, four-side reconciliation, independent RAW review, replicated recovery, sustained capacity, long stability and real-funds approval remain open.

The bounded [collection plan](../evidence/ci-recovery-20261211/collection-plan.json) preceded downloads: 128 MiB / 256 files total, 8 MiB metadata response, 32 MiB job log, 64 MiB outer ZIP, and 8 MiB expanded small ZIP. Exact connector-returned FileService URLs were used only for transfer and remain private. The [summary](../evidence/ci-recovery-20261211/summary.json) includes per-job and per-member hashes; the [new archive manifest](../evidence/ci-recovery-20261211/archive-manifest.json) hashes only files actually acquired or derived in this recovery. No workflow rerun, cancellation, remote push or main-index mutation was performed. This commit changes only documentation and evidence reports; removing these reports rolls back this documentation delta without altering financial state.
