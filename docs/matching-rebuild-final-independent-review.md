# Matching rebuild: final independent source and finite verification review

Verdict: **SAFE within the reviewed native compatibility, source-identity and
finite synthetic test scope** for candidate
`aeed6cde6174929be44fbc33e13f1ed370cceac2`, tree
`a7c117984ae7c15dd78ee09195ec108ad55760ad`. This is an independent review,
not production or real-money approval. The prior
[import-order finding](matching-preimport-independent-finding.md) against
`c97e74da` and [artifact finding](matching-artifact-registry-independent-finding.md)
against `1e41bd4f` remain preserved as historical BLOCKED decisions. The final
candidate closes both issues; expectations and failed artifacts were not rewritten.

The selector is correct only when settlement cannot insert or amend orders.
The final guard obtains its original class objects and complete raw descriptor
tables from service, storage and audit at definition time, before a caller can
extend those imported classes. Matcher records its own definition immediately
after the class. Exact class identity, complete class keys and descriptor
identity, and instance shadowing are checked without executing a property
getter. The original constructor supplies the default-clock code identity, so
an overridden callable constructor is not inspected for `__code__` during
import. Shared database identities and the existing configuration/clock checks
remain required. The independently reproduced pre-import extension now actually
selects scanning; the correctness argument does not depend on dismissing that
supported extension as unspecified mutation.

The native book starts inside the existing write transaction. Fraction prices
and authoritative rowids retain exact price/time priority. Every candidate is
reread through the composite primary key, and the original rowid, identity,
symbol, quantity, price, reduce-only and creation fields must remain fixed.
Remaining quantity cannot increase or reverse. Terminal and zero-remaining rows
are removed locally, including siblings cancelled by a native reduction fill.
The native fill path changes cumulative fills, fees, status and sibling
restrictions, while retaining the original settlement and risk checks; it does
not insert or reprice orders. These properties are the reason a transaction-local
queue is valid under the guard.

No new atomicity defect was found. Candidate refresh and local maximum tracking
happen before the fill savepoint, with no queue refresh inside either leg.
Second-leg rejection rolls back the first leg before cancelling the rejected
order. The next primary-key read sees the authoritative cancellation or partial
fill. A transient failure exits without another candidate step. Unexpected
exceptions propagate through the encompassing transaction, and the local book
is discarded with the aborted batch. Existing regressions exercise partial
fills, sibling cancellation, self-trade budgets, rejection, transient savepoint
rollback, and an exception after an earlier successful trade. The frozen scan
fixture's `match_once` AST was independently checked equal to public base `03741`.

The artifact correction preserves the registry roots as financial constants.
Exact builtin property, staticmethod/classmethod and getset/member descriptors
receive deterministic data representations. Accessor/wrapped functions retain
their code, defaults and closure fingerprints. Native descriptor access does
not call the getter; unknown custom descriptors and bounded cyclic structures
are rejected by the tested serializer paths. No root was renamed or added to
the live-state exclusions, and the retained credit manifest format remains 1.
Credit identity changes with the new source and loaded constants. Definition-time
records retain object references; they do not make function `__code__`, defaults,
closures or arbitrary Python globals immutable. The selector is an extension
compatibility guard in a trusted process, not authentication of arbitrary loaded
code. Credit's separate artifact fingerprint measures current loaded code and
supported state when built and validated.

The reviewer's actual checks and source pins are:

| Executed source | Check | First result |
| --- | --- | --- |
| `1e41bd4f` | Normal matching/reconciliation discovery | 47 passed; zero failures, errors or skips |
| `1e41bd4f` | Original pre-import extension, fresh SQLite twins | Both scan; 2 trades; complete initial/result/final states equal |
| `1e41bd4f` | Independent audited native three-fill differential | Equal maker prices and all states; old 4 full-book queries, new 1 plus 10 indexed point reads |
| `aeed6cde` | Artifact, loaded-code, audit-cache and read-only reopen regressions | 33 passed; zero failures, errors or skips |
| `aeed6cde` | Direct decision/credit build and validation | JSON roundtrips, credit retained parse and current-artifact validation pass |

The 47-test discovery and three-fill batch were not repeated. Their four runtime
files, matching/service/storage/decision_audit, are byte-identical between
`1e41bd4f` and the final candidate; the final source adds only the credit-artifact
serializer change to that runtime. Source-specific first logs and complete four
before/after database snapshots, including schema, rowids, all tables, ledger
hashes, event/audit payloads and AUTOINCREMENT state are retained in
[review evidence](../evidence/reviews/matching-rebuild-independent/).
The native batch also passes strict matching verification and independent
reconciliation. Its two final states have digest
`1fef8a89ee6d969a280e5e3bb40d06957c2ea6926636a2749ef2c5dcba1f80e3`.
Tiny Decimal context and exact high-precision priority are covered by the
normal tests. Query counts establish finite selection complexity, not TPS.

The [final direct artifact record](../evidence/reviews/matching-rebuild-independent/aeed6cde-first-artifact-build/first-result.json)
and complete manifests verify all six selected matching/helper loaded roles
and 15 related root constants: 13 definition/binding tables including imported
aliases, plus the original constructor and clock-code roots. Each root's
independently serialized hash equals its loaded-constant entry. Credit identity
is `credit-artifact:64a4d8700e17f86b687508322934741aa26434ff15680a8b494488e1eff39220`;
the manifest remains unsigned with activation false. Both artifact source maps
cover 66 Python files. Decision audit intentionally retains its existing nine
risk/replay loaded-module scope: matching is covered by its source map, not an
expanded decision loaded-code guarantee. The full runtime inventory adds the
dashboard for 67 files; its canonical path-to-SHA256 map has digest
`0b65245858da7f1f102f2ca3b7a62823d73fcc4cfabc490ecbee7e0f06484a5c`.

Only exact native components with the native default clock and no configured
product/portfolio model use the new selector. Subclasses, class/instance
overrides, custom clocks, configured Cross and custom fence clocks retain scans.
`_BoundShardDatabase` is a Database subclass and therefore also retains scans;
this change establishes no sharded/managed 10k or broader capacity claim.
Arbitrary same-process global changes, mutable SQL callbacks or triggers that
insert/amend orders during native settlement are outside this compatibility
contract. There is no Python sandbox or hostile-process attestation here.

Five runtime files differ from the public base, with no runtime file additions
or deletions. All financial source/artifact/authority bindings must be treated
as new even in deployments that use the fallback. No old seal, capability or
authority was adopted or automatically resealed. Tests used fresh synthetic
databases and normal read-only reopen paths, without custom startup/lease fault
probes, old actors, benchmarks or venue traffic. Full release, cross-runtime,
long-duration and production qualification remain outside this review. Rollback
must preserve committed financial history and use the complete approved source
and fencing procedure; a previously BLOCKED candidate is not an approved rollback
target. No unresolved finding remains within the reviewed finite scope.
