# Local package and installed-wheel receipt — 2026-12-11

Frozen source `6f4cdf42efc9cc8cb3593a6c11742599c62a84df` (tree
`22b58637d3a8e95fc1035082bbd14c8c894ec3ca`) passed the ordinary local wheel/sdist
and isolated installation exercise on Python 3.12.14 / SQLite 3.53.1. The first
execution completed 12 phases with exit 0 and 69.67640579 seconds of active
command time. Its [SAFE evidence](../evidence/package-6f4cdf42-20261211/README.md)
retains exact plans, metadata, pure-model output, and synthetic CLI output.
The later recovery performed retained-byte checks and documentation only; it
did not rebuild, reinstall, rerun tests, start a service, or access the network.

| Exact local artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| `uta_reference_exchange-0.5.0a1-py3-none-any.whl` | 404816 | `53e0fb72392492321bdffe50aee9eb31eee768f37ff7fba68209101ab8ba96da` |
| `uta_reference_exchange-0.5.0a1.tar.gz` | 56107407 | `de7818589038e567187e5a2f0e1905ad60f419ddfa130fc69081e2e6a0689916` |

The original archive verifier has seven true checks. All 67 runtime files match
source, wheel, sdist, and the installed site, with runtime tree SHA-256
`6586867dfce973df7340df3d5a9ab93e8149014a3bfe7994b77398b85b064b2c`.
The sdist contains all 8122 tracked source files byte for byte. Its manifest's
`sdist_member_count=8129` counts regular files; the tar additionally contains
1243 directories, for 9372 total entries. This scope reads the pinned legacy
fixture and its license provenance; it does not execute its nested profile.

The build environment was user-owned and used `--system-site-packages`, so the
build is nonhermetic. The actual first version output records **pip 25.0.1**,
setuptools 84.2.1, and wheel 0.48.0. The initial plan's preflight pip 26.2.2
describes the base environment and is retained unchanged; it is not the pip
version used by the build venv. The installation venv excludes system site
packages. The original pip/build logs remain private, with public byte counts
and hashes. No proxy, certificate, or credential values are published.

The ordinary installed-release exercise passed **8 tests**, no failures,
errors, or skips, plus **8 CLI commands**, each exit 0. Its 25 imported module
paths resolve under the clean installation's site-packages, and the source
checkout is absent from `sys.path`. The frozen CLI helper SHA-256 is
`401638704e0b0c0d0ba7bd3b1e116b1db266eb16c31f880518021b04a242bf3f`.

A separately authorized addendum copied exactly 15 regular inputs (321566
bytes: 7 test files, 4 helpers, and 4 JSON files), with no `uta` source copied.
From an outside working directory, `python -I -v -m unittest discover` ran
against that staging directory and the installed wheel. The actual output has
**117 distinct plain `ok` methods in 4.922 seconds**, including all five
historical dispatch deadline regressions. Before/after input pins match. The
actual import trace locates `uta` and `uta.funding_hold_pure` only in installed
site-packages. The pre/post identity-only reports are byte-identical and each
executes **zero** functional tests; they are not additional test passes.

The newly emitted `FUNDING_HOLD_V3_FULL_FIELD` marker completes 1024 unique
cases across all ten declared operations, partitioned 512 valid / 512 negative.
Reference and target both report OK 512, REJECT 414, UNSUPPORTED 98. Its request
stream SHA-256 is
`2f3aa186af89944f3429efc05fb9ba5d67c05c932ded00012f4a1ebc75f28a9f`;
both complete response streams have SHA-256
`304358380e96d40b7b786c87c6bba365504084da5120b9ef80f7742c461233fc`.
This is a finite installed-wheel pure-model result. It does not authenticate
supplied financial history or complete D2, real dispatch/ACK/outbox, real-fund,
capacity, high availability, long stability, or production acceptance.

The preserved plan-v1 and its pre-execution v2 addendum distinguish retained
outputs (128 MiB / 512 files) from temporary build staging and two venvs
(1 GiB / 30000 files). Existing source input was separate (8122 files,
230759769 bytes). The first recorded post-phase maxima were retained 91 files /
59972970 bytes and temporary 1937 files / 28275435 bytes. These are logical
before/after observations, not OS quotas or proof of an intra-phase/native
peak. The first per-command bound was 120 seconds including its cleanup margin;
the shared active bound was 600 seconds. The final SAFE export inventory is
recorded separately from those historical observations.

The wheel and sdist are retained locally under the private namespace
`/workspace/package-6f4cdf42-20261211/output/dist`. This documentation commit is
a descendant of the frozen source and does not rebuild those archives. Binaries
were not committed, pushed, or uploaded to PyPI. Remote CI, other Python
versions, the later ops/matching/startup branches, and production have no new
installed-package qualification from this receipt. The old API25/custom capture
stages are not advanced. `production_approved` remains false; no financial human
sign-off is supplied.

## Deployment and rollback procedure status

Only local engineering package installation has been exercised. A later
engineering installation should obtain the exact wheel above, verify both its
size and SHA-256, and use a separately named isolated environment outside the
source checkout. Record the target interpreter, installed runtime digest,
module paths, and relevant installed smoke results before selecting it. Keep
the previous known-good environment, launch configuration, and artifact hashes
available. These steps describe a procedure; no target deployment or cutover
was executed here.

Production selection requires its own accepted integration, operational,
financial, backup, and migration evidence. Preserve a consistent database backup
and an explicitly reviewed data recovery procedure before any stateful cutover.
Do not treat an in-place pip change as a rollback strategy. Re-selecting a
previous application environment can roll back code selection; it does not undo
database writes, schema migrations, trades, or financial effects. No database
restore, production rollback, or service restart was executed or qualified by
this package exercise.
