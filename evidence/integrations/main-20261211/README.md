# Fresh integration validation scope

Source merge: e68175fb5b4c29d12c1ec3468dba62ec11540967; advanced03741 + main77cda99.

First scoped fixture restore (20) exited129 because this Git version does not accept `sparse-checkout add --no-cone`; correction (22) uses the existing non-cone worktree configuration and `add --stdin`. First funding run (21) ran118 tests, errors40, exit1 because adapter-v2/v3 wire contracts and exact-reference-v3 wire/manual fixtures had been omitted from sparse checkout. Full original command/environment/first stdout/stderr are retained, including repeated subtest tracebacks. The corrected finite scope restores those exact tracked test schemas; it does not change runtime, tests, TTL or lease.

The finite fixture paths in fullsuite-fixture-scope.txt are existing test inputs only. Legacy checksum/rejection tests use fresh temporary synthetic databases and owned children. Historical benchmark archives are only integrity-test inputs and are not current integration performance results. New runs use a new scope. No old DB, actor, probe or historical PID is queried or signalled. NO_GO remains.
