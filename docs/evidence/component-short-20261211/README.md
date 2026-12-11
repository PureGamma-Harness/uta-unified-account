# Frozen short component diagnostic originals

Financial source8af, controller6dbf2563 and plan0c74 are distinct identities.
This is one completed six-phase diagnostic, not a throughput/production pass.
The actual outer host exit0/reap and2.170080589s observation are retained in
`launcher/result.json`; inner future-exit fields intentionally remain null.

`raw/` contains byte-identical JSON/text from the unique private run. Two SQLite
DBs with their WAL/SHM sidecars and four raw cProfile binaries remain private;
`launcher/complete-original-manifest.json` pins all50 originals/2030605bytes.
`copy-provenance.json` records actual sizes/hashes and exact copy mappings.
`analysis.json` is derived only from these first results and asserts exclusive
self-time sums; cumulative rows overlap and are never summed.

`pure-first-6dbf2563/` retains the four pure stdlib test results for the actual
controller source. `pure-first/` separately retains the first four pure tests
from the earlier9d753b42 preparation. Neither pure suite connects SQL, imports
UTA or starts a component workload; no earlier component attempt occurred.
The later complete-row capture and quote-timing source changes were committed
before the unique financial/profile execution. No actual first failure is
discarded, overwritten or replaced.

See [the report](../../component-short-20261211.md) and
[frozen plan](../../../benchmarks/plans/20261211-component-short/README.md).
