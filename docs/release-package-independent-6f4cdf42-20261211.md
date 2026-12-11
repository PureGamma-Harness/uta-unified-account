# Independent SAFE package RAW acceptance

The retained ordinary package/install result for source
`6f4cdf42efc9cc8cb3593a6c11742599c62a84df` passes this independent read-only
acceptance with the limits below. The reviewed author commit is
`f11de9aaed657f5c966d2ba893f5a413c147dcca`, tree
`2ae91808b14bb8f2d2ee7a2ca9eb8785fcb17511`. Its runtime, tools, tests,
configuration and package definitions have zero diff from the frozen source.
This review adds two SAFE reports and one JSON record only.

No build, installation, repository helper, functional test, package import,
compilation, SQL, service, actor or network operation was executed by this
review. Only isolated Python standard-library parsing/hashing and Git object
metadata were used. The [machine record](../evidence/package-independent-6f4cdf42-20261211/result.json)
separates observed records from the limitations of those records.

| Binding | Independent result |
| --- | --- |
| Public evidence manifest | 8233 bytes, SHA-256 `92c561dadeab0f334a16835c58bf1fe6e8aa7b2f3bd3f79d23db64b0425e1923`; 41 exact entries plus itself |
| Retained originals | All 31 copy receipts and 24 original phase-stream size/hash receipts matched; pip/build streams remain private |
| Wheel | 404816 bytes, SHA-256 `53e0fb72392492321bdffe50aee9eb31eee768f37ff7fba68209101ab8ba96da`; all 73 members read for CRC and RECORD, 1538666 expanded bytes |
| Sdist | 56107407 bytes, SHA-256 `de7818589038e567187e5a2f0e1905ad60f419ddfa130fc69081e2e6a0689916`; one sequential decode, 9372 members = 8129 regular + 1243 directories |
| Frozen source | All 8122 tracked payloads, totaling 230759769 bytes, matched immutable Git blob OIDs; source payloads were not read again |
| Runtime | All 67 source-bound path hashes matched wheel, sdist and the actual installed files; recorded runtime tree SHA-256 `6586867dfce973df7340df3d5a9ab93e8149014a3bfe7994b77398b85b064b2c` |

Every sdist payload remained in a bounded read-only stream. No member was
extracted to the filesystem. Each regular member was at most 64 MiB, member
count was below 12000, and the expanded stream remained below 300 MiB. Nested
archives were hashed as opaque ordinary payloads and were never opened.
The producer's seven strict verifier checks were also true and source-bound.
Its nested fixture license check is producer evidence, not an independently
reopened nested archive result.

The ordinary installed report records 8 successful tests and 8 CLI exit-zero
commands. Independently parsed raw unittest output contains eight unique plain
`ok` IDs and its success summary. All 25 module paths in that report resolve
to the actual isolated installed site. The source checkout is absent from its
recorded `sys.path`. The pre/post identity-only reports contain **23** module
paths each; their bytes are identical, their actual paths are installed-site
paths, and each report records **zero functional tests**.

The additional funding exercise remains separate: its original raw output
contains all 117 exact proposed method IDs as unique plain `ok`, including all
five historical-deadline methods, with 117 run / 0 failures / 0 errors /
0 skips in 4.922 seconds. The entire emitted 1024-case marker matches its JSON
result, including all ten operations, eight families, the 512/512 partition,
512 OK / 414 REJECT / 98 UNSUPPORTED, and the actual request and equal
reference/target response hashes. This verifies the complete emitted marker;
the underlying request/response streams were not independently reconstructed.
Four actual uta source/bytecode import-path lines point only to the isolated
installed site. All 15 staged test/helper/JSON files, 321566 bytes, match both
their pins and the frozen source Git blobs. Bounded staging name inspection
found no `uta` directory or symlink. No staged code or bytecode was executed
or opened as code.

Actual build dependencies were pip **25.0.1**, setuptools 84.2.1 and wheel
0.48.0. The plan's preflight pip 26.2.2 describes the base environment and is
not the actual build-venv pip. The build venv reused system-site packages and
was nonhermetic; the separate install venv was isolated. Original plan v1 is
unchanged. Its pre-execution v2 addendum separately allows temporary staging
and two venvs up to 1 GiB / 30000 files while retaining the original
128 MiB / 512 retained-output bound.

All twelve original phases record exit zero and clean source before/after,
with 69.67640579000044 active seconds. Observed post-phase maxima were
59972970 bytes / 91 retained files and 28275435 bytes / 1937 temporary files.
These are logical snapshots, not kernel quota enforcement or native/intra-phase
peak measurements.

The independent first audit successfully passed its wheel, full sequential
sdist, source-OID and 67-installed-file assertions, then stopped at an overly
broad parser assertion that required 25 paths in the identity-only reports.
The preserved script and traceback identify that exact stop. Continuation
correctly separates ordinary 25 from identity-only 23 and reads only the
remaining small evidence; the sdist was not decoded again. The exact expanded
byte count and seven generated-extra descriptions were not persisted before
that stop, so this record states the proven expanded bound and extra count
without inventing those details. A preceding presentation-only script also
stopped after treating a JSON list as a dictionary. Both failures are review
parser failures, not package execution attempts, and neither changes the
original evidence or expected functional result.

The author's recovery notes list four administrative static-finalization
attempts, including a parser failure and an interrupted read-only audit.
Those four outcomes are **AUTHOR_REPORTED_NOT_INDEPENDENTLY_VERIFIED**:
individual first/interrupted diagnostic-stream originals have no supplied
persistent mapping and were not rehashed or included in the independent PASS.
The current finalizer script matches its published SHA-256, which does not
establish the bytes of a historical execution. No old session or PID was
queried or resumed to fill this gap.

The independent read budget uses a conservative whole-first-run reserve and
counts continuation reads, including compressed and expanded stream bytes.
The final JSON records the bound and original first/corrected output hashes.
Its budget is 512 MiB / 512 physical inputs. Git internal object I/O and OS
peaks are outside this logical accounting claim. Its final conservative bound
is 436022914 bytes / 441 physical inputs, including follow-up reserves.
The exact binaries and receipt-listed private originals remain local under
`/workspace/package-6f4cdf42-20261211`;
independent scripts and first/corrected outputs remain under
`/workspace/package-independent-6f4cdf42-20261211`.

The result does not authorize binary publication, deployment, rollback,
cross-version remote CI, D2 financial integration, real dispatch/ACK/outbox,
four-side financial reconciliation, replicated recovery, capacity, long
stability, real funds or production. Production and financial activation
remain **NO_GO**.
