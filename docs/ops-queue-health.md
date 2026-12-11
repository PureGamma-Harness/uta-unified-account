# Internal inbox health observation

`QueueStore.ops_queue_health(*, allow_submit=True)` is an internal operator
observation. `allow_submit` requires an exact bool. No customer HTTP route or
existing health response calls this method. It does not claim worker liveness,
financial readiness, risk acceptance, settlement, or a terminal receipt.

One existing `Database.read_transaction()` contains the inbox schema/policy and
index checks, the fixed aggregate, and an oldest-pending `LIMIT 1` projection.
The existing read role, mode=ro open, query_only, authorizer and fence integrity
checks remain active. There is no DDL, repair, enqueue, dispatch, receipt update,
lease acquisition, or change to the FIFO protocol or persisted schema.

The result contains `status`, UTC `observed_at`, `allow_submit`, `counts`,
`kind_state_counts`, `issues`, and `pending`. Its six kind buckets are
SUBMIT_ORDER, CANCEL_ORDER, PUBLISH_MARKET, SET_HALT, REPAY and UNKNOWN. Its five
state buckets are PENDING, SUCCEEDED, REJECTED, QUARANTINED and UNKNOWN. All thirty
cells are present, including on an empty queue. Unknown values are mapped to the
fixed UNKNOWN bucket; raw values never become result keys.

`counts` are observed records: total, known pending, known terminal, unknown kind,
unknown state and invalid metadata. Unknown kind/state or malformed metadata
sets `status=DEGRADED` with fixed issue labels. An unknown state means that the
known PENDING count cannot establish the full pending population; in that case
`pending.status=UNKNOWN`, and the oldest projection has UNKNOWN status and null
sequence/age. It never turns an unknown population into a healthy empty queue.

`pending.timing` counts known pending rows as due, backoff, or unknown. Due means
no retry timestamp or a timestamp at/before the observation clock; it includes
rows blocked by an account predecessor. `pending.dispatch` partitions known
pending rows with this precedence:

1. Unknown kind or invalid metadata: unknown.
2. Any earlier PENDING row of the same account, including two NULL accounts:
   predecessor_blocked.
3. A future retry timestamp: backoff.
4. `allow_submit=False` and a SUBMIT_ORDER account head: paused_submit.
5. Otherwise: eligible.

Separate cancel_predecessor_blocked and repay_predecessor_blocked counts show
that a paused SUBMIT head does not let later CANCEL/REPAY overtake it. Other
accounts can remain eligible. The predecessor test uses two correlated indexed
branches, one for NULL account IDs and one for equality of non-NULL IDs. Both
use the existing `(account_id,state,sequence)` index; there is no OR join that
requires a predecessor history scan. Control commands retain the existing NULL
account FIFO behavior. This describes local queue selection only: worker guards
can still reject execution.

Metadata validation reads only sequence, kind/state, bounded account metadata,
enqueue/completion/retry timestamps and attempts. Timestamps require the existing
canonical microsecond UTC encoding. Attempts must be integer 0 through 100;
sequence and enqueue time must be nonnegative with sequence positive. Pending
completion must be null; terminal completion must be at/after enqueue and have
no retry timestamp. Invalid metadata has explicit unknown timing/dispatch and
never claims eligibility. SQL bounds values before passing them to Python UDFs;
timestamps/account names cross as bounded bytes with explicit ASCII validation,
so invalid UTF-8 TEXT metadata also degrades without a Python decode failure.
The projection never selects payload, result, error, last_error or command ID,
and returns no account IDs, arbitrary stored strings, database paths or native
error messages. Schema `LIMIT 0` checks inspect column descriptions only.

The oldest known pending record is ordered by sequence, with a numeric age in
seconds. Invalid enqueue metadata gives UNKNOWN age. An invalid/naive/negative
clock, clock exception, or clock before the oldest valid pending timestamp raises
`ServiceError('invalid_clock', ..., 503)`. Missing/incompatible schema or policy
and existing fence-integrity failures raise queue_health_unavailable (503).
Errors contain fixed messages, never SQLite or clock exception text.

The aggregate has at most thirty result rows and reads at most thirty-one;
oldest reads one row. There is no unbounded history fetch. A fixed 2,000,000
SQLite VM instruction budget, checked every 1,000 instructions, bounds this
method's schema/aggregate/projection SQL regardless of retained terminal history.
Exhaustion raises queue_health_budget_exceeded (503) without publishing partial
counts. This is a work budget, not a latency or retention guarantee. It does not
skip or relax Database's mandatory guard validation before entry or at exit.
The existing diagnostic Database deadline hook is chained and restored for the
exit checks. SQLite's internal processing and file reads are not represented by
the Python result-memory check.

## Deployment, compatibility and rollback

There is no schema/data migration and no automatic DDL. Existing producer,
enqueue, process_one, HTTP and receipt behavior remain unchanged. Only the
existing config validation query gains `LIMIT 2`, sufficient to reject a
non-singleton policy without fetching arbitrary rows. The base implementation
already requires the two checked inbox indexes. SQL uses existing SQLite CTE,
CASE, GROUP BY and index features; Python remains >=3.10.

These source changes participate in the existing code/artifact identity. Build
and independently review a fresh artifact and a fresh synthetic authority from
the exact new source/runtime. Never hot-swap or reseal an old code-bound
authority, rewrite an activation marker, copy a previous authority to a new path,
or treat an old artifact as evidence for this source. No previous lost health
implementation or lost private test run is used as passing evidence.

Roll back by removing the internal call or deploying the previously accepted
immutable image with its own compatible authority/layout after stopping its
synthetic writers. Preserve confirmed receipts and financial evidence. This
patch does not authorize authority migration, real funds, a production rollout,
or reuse of historical proof. A source revert alone does not rebind any existing
code-bound authority.

`tests/test_ops_queue_health.py` creates only fresh temporary synthetic files.
It covers snapshot/read-only behavior, empty and terminal queues, oldest age,
paused same-account cancellation/repayment and other-account progress, NULL
control predecessors, backoff, strict input/clock rejection, damaged metadata,
unknown kind/state, schema and fence failures, non-publication of sensitive
fields, indexed predecessor query plans, fixed result/Python memory and actual
VM-budget rejection. First execution evidence is retained separately with exact
command, cwd, runtime, source SHA, stdout/stderr and actual exit status; each
execution uses a new directory and never overwrites the first result.

The retained [first-results package](../evidence/runs/ops-queue-health-20261211/README.md)
binds source candidate `8c2883ebe318b9e5aba78e9b0939fbd9e70810bb` to 20 passing
health tests on Python 3.12/3.13, 57 passing targeted compatibility/startup tests,
and the actual complete current artifact. The fixed 52-module loaded inventory
and artifact format 1 are unchanged; all three modified runtime modules already
belong to it. No new health module or dynamic health import exists. All new
methods/helpers and six SQL/budget/bucket constants are included in loaded code
identity, and the complete artifact binds all 66 deployed Python sources. New
source changes artifact identity while preserving its serialization format;
this is why the compatibility run creates a fresh synthetic authority.

## 交叉审查后的发布

实现源码 `8c2883ebe318b9e5aba78e9b0939fbd9e70810bb` 与元数据
`584a7f7c` 已完成另一组审查，报告 `716607e9`。作者首轮分别在 Python3.12
和3.13通过20项 health 测试，另有57项兼容/正常启动测试；独立组的20项
原测试及8项额外边界也全部通过。这些数字分别表示不同运行范围，不合并为
独立用例总数。完整命令、环境、首次记录和未验证项见
[独立报告](ops-queue-health-independent-review.md)。

后续仅合入审查及本节说明，代码和测试字节保持已测源码。首次远端 CI
结果单独记录；最近的仓库 CI 已因账户账单锁定未能启动，不能借用本地
测试填补远端证据。发布仍为工程 Draft，不启用客户 HTTP、金融能力或产品，
不宣称生产、复制恢复或容量验收。
