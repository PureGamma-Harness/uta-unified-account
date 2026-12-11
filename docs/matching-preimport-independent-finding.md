# Independent finding: class extension before matching import

Candidate `c97e74dae74c81e4ab841be34a7a1fec26860e85` is **BLOCKED** for the
claimed class-override compatibility. Its runtime source is
`85270e4954f5f33e4fe97d9e9620d15a380bc884`, matching SHA-256
`f76483107bd587ff5280f1a66ae1677e704388758c8b11b255cc35e8d1ab7d63`.

`_BOOK_SERVICE_BINDINGS` is populated by inspecting the current service class
when matching is first imported. A class extension installed after importing
service but before importing matching becomes the supposed native original.
The exact-type and function-identity checks then admit the extension to the
snapshot path. The existing regression checks only replacements performed after
matching has already been imported.

The independent [counterexample source](../evidence/reviews/matching-rebuild-independent/preimport_class_extension.py)
uses the ordinary first-import order and fresh synthetic SQLite twins. A class
`_apply_fill` wrapper calls the original fill, then admits one additional sell
through the existing `_admit_order` in the same transaction. This extension
must use the compatibility scan because a new order can join the book during
settlement. The old scan consumes the new sell; the candidate snapshot cannot
discover it.

The first completed [result](../evidence/reviews/matching-rebuild-independent/c97e74da-first-preimport/first-result.json)
has equal complete initial states. The old scan confirms **2** trades; the
candidate wrongly reports snapshot eligibility and confirms **1**, leaving the
new sell open. Complete final states differ. Both strict matcher verification
and independent reconciliation pass, so these checks do not establish
selection equivalence. Schema, every table, rowids, journals, events and
AUTOINCREMENT state are preserved in the four before/after JSON snapshots in
the same evidence directory. A prior harness import-path error happened before
any database creation and is separately retained; it is not target evidence.

The fix must anchor native identity before an importer can replace a class
function; matching's own late capture is insufficient. Class descriptor
overrides also need an explicit check: current `_native_bindings` excludes
`property`, including the service's product/policy properties, although class
override fallback is claimed. This review does not prescribe a production
patch and the reviewer has not edited runtime source. The author was asked to
produce a new candidate with a regression and fresh evidence while retaining
this failed candidate and result.

Separate static checks found the frozen scan fixture's `match_once` AST equal
to the public base `03741`. No new savepoint/deque rollback inconsistency was
identified: refresh occurs before the fill savepoint and an aborted whole batch
discards its local book. `_BoundShardDatabase` fails the exact Database type
gate, so the optimization does not establish a sharded/managed throughput gain.
This is a local synthetic correctness finding, with no benchmark, startup or
lease fault, old actor, real venue or existing authority operation.
