# Funding supplied-history deadline: independent candidate review

Verdict: **SAFE for the reviewed D1 source correction and finite pure tests**.
Candidate `9644e62ccb11fcd6fe2ec41851884fbd119021bd`, tree
`785684e7bb5c67d7a0efb615ac880a8dd19533a6`, was reviewed independently from a
fresh worktree. The [separate rule review](funding-hold-deadline-rule-independent-review.md)
retains the base failure and explains why the reference must continue rejecting
late supplied dispatch history.

The production change adds only `last_dispatch_us < deadline_us` to the
existing `WaitRecord` consistency condition. Native integer/time checks still
run first; the fixed first deadline, prior lower/high-water bounds and existing
`dispatch_time_inconsistent` error remain. Both preview and collection paths
construct and revalidate this DTO, so sticky default and read-only requests
cannot bypass the new check. Normal expiry still accepts a lawful last time
while allowing high-watermark and observation time at or beyond the deadline.
There is no output schema or marshalling change, and target `HoldError` continues
to become the full V3 `REJECT` envelope with null value and false activation.

The five new regression methods cover direct construction, complete preview
and collection responses, sticky default, lawful late observation and the exact
signed-int64 time limit. Their expectations are hand-specified and the rejection
checks compare complete canonical native JSON, including diagnostic and fixed
flags. The accepted int64 control uses `deadline - 1` and a deadline equal to
`9223372036854775807`; equal last/deadline is rejected. The existing reference,
generator, V3 adapter and original 1024-case driver are byte-unchanged from
`03741`. The other candidate changes are its explanatory document and one
traceability CSV row; they do not activate any capability.

Fresh candidate verification on Python 3.12.14 completed once: **117 funding
tests passed**, with zero failures, errors or skips. The
[first test log](../evidence/reviews/funding-hold-deadline-independent/candidate-first-funding-tests.txt)
and [test record](../evidence/reviews/funding-hold-deadline-independent/candidate-first-funding-tests.json)
bind this result to the candidate target hash. The original full-field test
completed all 1024 requests: OK 512, REJECT 414, UNSUPPORTED 98. Its request hash
was `2f3aa186af89944f3429efc05fb9ba5d67c05c932ded00012f4a1ebc75f28a9f`;
both complete response streams were
`304358380e96d40b7b786c87c6bba365504084da5120b9ef80f7742c461233fc`.
The [saved stream summary](../evidence/reviews/funding-hold-deadline-independent/candidate-first-full-field-stream.json)
transcribes that run's emitted summary; it is separate from the base's history
and the new boundary cases.

The independently hand-written matrix completed once against this candidate:
all **16/16** manual expectations, reference responses and target responses are
fully typed equal. It retains eight unlawful supplied histories across the two
entry points and eight lawful late/sticky controls. The
[first candidate matrix](../evidence/reviews/funding-hold-deadline-independent/candidate-first-synthetic-result.json)
also records unchanged raw and independently decoded requests. No target result
was used to change an expectation. The first base artifact remains preserved.

This bounded review and test result does not qualify D2, persistence, global
ownership, physical dispatch, outbox/ACK, long-duration capacity, disaster
recovery or production finance. No SQL, lease/startup fault, thread/process
probe, network, existing-authority reseal or real query was performed. The
changed runtime source requires its own identity; no prior authority's approval
or evidence has been adopted. No unresolved issue was found within this narrow
source and pure-model scope.
