# Independent finding: native registries break credit artifact construction

Candidate `1e41bd4fd819010ce7caae2757032858882ba655`, tree
`d5c20a97f1c9d284ea256d0ad21bf74a835e2879`, is **BLOCKED** for a second,
separate integration failure. It fixes the prior import-order defect; that
failed candidate and its original evidence remain immutable ancestors.

The new raw class-definition registries are uppercase module constants. The
credit artifact scanner deliberately fingerprints such roots, including the
aliases in matching. Their values contain builtin descriptors such as property,
staticmethod and getset descriptors. `credit_artifact._static` does not support
those types, so actual `credit_code_artifact()` now raises
`CreditArtifactError`, code `credit_artifact_unavailable`, with message
`unsupported loaded financial constant type`. No credit manifest can be built
or validated from this candidate. The
[first direct build result](../evidence/reviews/matching-rebuild-independent/1e41bd4f-first-artifact-build.json)
was captured without database construction, startup, lease or archive execution.

The same direct check successfully built and JSON-serialized the decision
artifact, which lists 66 Python sources. The complete runtime inventory has 67
files because it also includes the dashboard. Decision audit retains its
existing nine-module risk/replay loaded-code scope: matching helpers have source
hashes there, but are not roles in that legacy loaded-engine map. Credit's fixed
module list already includes matching and must fingerprint the new helper code
and registry roots. Treating these financial constants as excluded live state,
renaming them to bypass the scanner, or silently rewriting expected manifests
would not close this finding.

The narrower matching correction was independently verified on this exact
candidate before the artifact check. The original pre-import extension now
selects scanning on both sides, confirms 2 trades, and has equal complete before
and after states. A fresh audited native three-fill differential confirms old
selection at 4 full-book queries and new selection at 1 plus 10 indexed primary
key reads; maker prices and complete final states are equal, with final state
digest `1fef8a89ee6d969a280e5e3bb40d06957c2ea6926636a2749ef2c5dcba1f80e3`.
Strict verification and independent reconciliation pass. The reviewer's first
normal targeted discovery also passed **47 tests**, zero failures, errors or
skips. These results are preserved under the candidate-specific evidence names;
they do not qualify the broken credit artifact path.

The class registries retain class, descriptor and function object identities.
They do not freeze a function's mutable `__code__`, defaults, closure contents,
or arbitrary module/global state. The selection gate is a conservative extension
compatibility decision within a trusted Python process, not authentication of
all loaded code. Credit's distinct loaded-engine fingerprint includes code,
defaults, closures and supported constants; its descriptor representation must
be deterministic, bounded and avoid property/custom hooks to preserve that
contract. The reviewer has requested an author-owned correction and regression.

No new savepoint or whole-batch atomicity failure was found in this source.
The supported fast path remains exact native classes, default native clock and
unconfigured product/portfolio models. Configured Cross, custom clocks and
extensions use scans; `_BoundShardDatabase` fails the exact Database type gate.
The finite query counts are not TPS or managed/sharded capacity evidence. There
was no benchmark, old authority adoption/reseal, existing actor operation,
startup/lease fault probe or real financial execution.
