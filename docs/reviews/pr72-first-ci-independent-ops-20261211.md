# PR72 首次 CI：独立 RAW 取证复核

复核结论为 **PASS_WITH_SCOPE_LIMITS（仅 RAW 来源、字节一致性与摘要边界）**。CI 摘要仍为 **0S / 8 provider F，NOT_EXECUTED_OR_NOT_VERIFIED**，没有源码测试失败或正常 CI 通过的证据。

本复核基于 collector 提交 `a2de80b945ad6414766321e3f6f4ebbb3b531cfd` 的独立 worktree，未执行 collector、UTA、测试、benchmark 或归档解码，也没有新网络请求、进程/proc 查询或信号操作。health 实现工作树与其冻结 metadata 提交保持不变。[结构化独立报告](../evidence/pr72-first-ci-independent-ops-20261211.json) 保留输入计划、每份实际 hash、SAFE 映射、逐 job 结论与限制；本次只新增这两份 SAFE 报告，原件未改写。

## 有界文件计划与实际字节

在读取 SAFE 内容前固定 43 份输入：42 JSON 与 1 Markdown，共 **188,870 B**，上限为 4 MiB / 128 文件。再由其中的显式 manifest 固定原件清单，之后才读取原件；原件上限为 2 MiB / 128 文件，没有目录递归发现或清单外扩读。

- [当前 manifest](../evidence/pr72-first-ci-20261211/archive-manifest.json) 列出的 **41 份 / 171,825 B**，实际 size 与 SHA-256 全部一致。
- 额外核验 manifest 自身 **1 份 / 8,013 B**，所以原件实际为 **42 份 / 179,838 B**；manifest 自身不冒充列内第 42 份 raw。
- 41 份列内原件及 manifest 自身与对应 SAFE 文件均逐字节相同，43 份 SAFE 输入也与 a2de 的 Git blob 一致。私有 provider 原件映射至 `provider/`，admin 的 `public-check-details/` 映射至 `root-public-check-details/`；未重新收集或重写响应。
- collector Markdown 的 12 个相对链接均存在。所有 42 份输入 JSON 完成结构解析；没有运行其包含的源码、命令或链接。

## 身份、attempt 与实际缺失

a2de 的直接 parent 为 `c278984714e07032b3ca0cb724868dbc7b6e7c80`，该 source 的实际 Git tree 为 `0b96b996c3f57ba980668ea05e1086989d8ff25e`。计划、PR 元数据、完整 run 与 job 响应均绑定 source head 和 `delivery/funding-historical-deadline`。PR 为 Draft。这些是候选与 provider 元数据绑定，**没有实际 CI checkout 的 commit/tree 证明**；PR advertised merge commit 不替代检出证据。

| Run | Event | 明确记录的 attempt | Provider success/failure | Job 观测 |
| --- | --- | --- | --- | --- |
| 48686483268 | push | 1 | 0 / 4 | 四个 runner_id=0、steps=[]；四份日志 404 BlobNotFound；artifacts=[] |
| 48686558382 | pull_request | 1 | 0 / 4 | 四个 runner_id=0、steps=[]；四份日志 404 BlobNotFound；artifacts=[] |

attempt 来自完整 run JSON 与逐 job 的 `run_attempt=1`，不是 latest-attempt 包装器的猜测。[最初冻结记录](../evidence/pr72-first-ci-20261211/frozen-run-ids.json) 的 attempt UNKNOWN 原字节仍保留，[补充证明](../evidence/pr72-first-ci-20261211/resolved-attempt-proof.json) 与之分开。八个 job 的独立 steps 端点也都是空数组。Python 3.10–3.13 只作为矩阵标签保留，不标为实际 runtime。

[summary.json](../evidence/pr72-first-ci-20261211/summary.json) 的全部 `remote_qualification` 项为 null，包含 source before/after、runtime hash、测试数、五个新增方法观测、full-field/1024 marker 与流 hash、打包、隔离安装及安装后功能。每个 matrix 的 unit/package summary 也为 null。这些空值表示没有取得本次执行证据，不是单测或代码 FAIL。

静态清单中七模块声明数相加为 117；本 RAW 复核只核对 JSON 清单及其作用域，没有执行源码或重新运行 AST/测试。**不能声称远端运行了 117 项，也不能继承旧 1024 或专项本地通过结果。**

## root 公开补证只覆盖一个 job

root 新公开 subscope 的三份输入均在上述有界计划内，总 **4,501 B**：plan 436 B、check body 3,706 B、annotation body **359 B**。实际 hash 与 [fallback provenance](../evidence/pr72-first-ci-20261211/root-fallback-proof.json) 完全匹配。check `149650500338` 绑定本 source head 与 push run，`annotations_count=1`；annotation 的确切 message 为：

> The job was not started because your account is locked due to a billing issue.

因此，仅该代表 job 可独立标为 **NOT_STARTED**。其他七个未逐项核 annotation，具体原因仍 **INDIVIDUALLY_UNVERIFIED**；相同 runner/steps/log 模式不能扩展为七份同原因证明。

两响应 HTTP 200 是 root acquisition 报告的状态。保留的原 body 没有 HTTP response headers，本复核没有重发请求，也不把 body hash 当作独立 HTTP 状态证明。

## UNKNOWN 与初始 seal 保留

[初始 UNKNOWN summary](../evidence/pr72-first-ci-20261211/summary-initial-unknown.json) 和 [初始终态 seal](../evidence/pr72-first-ci-20261211/terminal-seal.json) 的实际字节均与 manifest 一致。seal SHA 为 `a776684442a2c32373793aef28b4b89ae23d4575efe7a1fc9ca93840be6d245c`，等于 addendum 指向的初始 seal，未被新归因覆盖。

初始 manifest 的全部 37 份 / 136,236 B 也完成核对；其中旧 `admin/summary.json` 的旧 hash 通过已声明的保留别名 `admin/summary-initial-unknown.json` 验证，其他路径不变。原初始 manifest、frozen UNKNOWN、旧 summary、seal 与后续 addendum 各自保留，不把补证伪装为最初已知信息。

这份复核通过不等于 CI 通过、源码通过、生产容量、吞吐或真实资金批准。provider 来源的可信基础仍是已保留的 connector/root 获取 provenance；本地 hash 一致性不是新的网络查询或 provider 签名证明。
