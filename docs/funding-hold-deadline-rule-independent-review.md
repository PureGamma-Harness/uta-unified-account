# Funding D1 supplied-history deadline: independent rule review

Verdict: **SAFE for the narrow rule correction** that rejects a non-null
`last_dispatch_us >= deadline_us`. The inspected base
`03741af89c7848e18d29f0b4848f2098d00a7d97` does not satisfy this rule. This
verdict approves the rule interpretation, not the base implementation or any
financial integration. This review was conducted independently of the fix author.

The public [2bb contract](funding-hold-d1-contract-v2.md) says that no query is
counted at the first deadline and that dispatch is eligible only strictly before
that deadline. In the pure model, `initial` creates `attempts=0, last=None` and
only the eligible counting branch can assign a non-null last time. Consequently
every counted time is below the immutable deadline. Later observations may move
the high-watermark past the deadline while retaining the earlier last time.
This invariant is about the internal consistency of supplied pure data; it
does not establish that any physical query happened.

The original independent reference commit
`e941438522f4c74ea521ecb5c8efb70dbac9049f` already bounded last time by
`min(highwater, deadline - 1)`. Base `03741` retains that check. The target
`WaitRecord.__post_init__` instead accepts any last time between start and
high-watermark. The V3 decoder recursively constructs that target DTO without
an independent temporal validator. The same gap therefore affects both
`wait_preview` and `wait_records`; it is not an output schema or error-envelope
problem. A centralized target constructor check covers both entry points.

An expired preview cannot project a new counted query. That alone is not enough
to validate an already malformed supplied record. Sticky `default_review=True`
prevents future counting but does not make a late last time lawful. Observing a
valid record after expiry remains supported, including when `dispatch_query`
is true: the result is `DEFAULT_REVIEW`, no new count and no replacement of the
lawful historical last time. There is no reason to relax the reference to match
the target's old acceptance. Accepting actual late dispatch for reconciliation
would require a separate explicit contract and evidence; D1 does not provide it.

The independent [synthetic boundary harness](../evidence/reviews/funding-hold-deadline-independent/check_synthetic_boundaries.py)
handwrites its policy, action, requests and complete expected envelopes. It does
not import a generator, DTO builder or expected-answer helper. The
[first base result](../evidence/reviews/funding-hold-deadline-independent/base-synthetic-result.json)
contains 16 cases: eight invalid records across preview and collection, and
eight valid late/sticky observations. The manual expectation matches the
reference in 16/16 cases and target in 8/16. All eight valid controls pass on
both sides. These are finite pure checks, with synthetic identifiers and no
clock read, SQL, lease, concurrency, network or physical query. The original
first base run checked the raw request's unchanged bytes; the current harness
also checks the decoded requests independently for the candidate run.

The parent's separate four-case first artifact remains at
`/workspace/funding-historical-dispatch-challenge-20261211/first-result.json`,
SHA-256 `890e9677c550232b7beee3281934cfb9b31cb1836fdf2bec5f1bdc2a427d6cd9`.
It was read as historical evidence and was not edited or resealed. The
independent cases above use their own identities and response stream.

The acceptable correction preserves native type and range checks, CAS ordering,
the fixed first deadline, attempts and revisions, and legal high-watermarks
beyond expiry. Expected invalid-input classification is `REJECT` with null
value. This review supplies no D2 authorization, outbox or ACK evidence, and no
production or real-money approval. Candidate source review and fresh pure test
evidence must be recorded separately.
