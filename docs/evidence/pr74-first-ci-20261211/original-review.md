# PR 74 首次 CI 元数据封存

结论：**SAFE_FOR_REVIEW，仅元数据取证范围**；CI 本身没有通过。startup ordering fixture 候选 head `51a93fb3b85faee49da86f03da320c94b4f12a9a`、tree `f5cd14637b802b56df53381f92c0751d1f8742d5` 的首次 push/PR 均为 provider **0 成功 / 8 失败**。全部作业 `runner_id=0`、runner 名为空、`steps=[]`，每个运行的 artifact 列表为空。没有远端测试执行证据，不能归为源码单测失败；具体失败原因保持 UNKNOWN，生产仍 **NO_GO**。

PR [#74](https://github.com/PureGamma-Harness/uta-unified-account/pull/74) 保持 Draft，base `03741af89c7848e18d29f0b4848f2098d00a7d97`。原 root 计划与本次私有副本逐字节相同，SHA-256 `dfd51ed7c67a6280d4061d39b809c08df6768595d961e1e2ba8b2b5baf4412d6`；先固定 ID，再取得完整 run 与精确 `/attempts/1/jobs?per_page=100`。provider 的两份 run 和全部八个 job 都明确 `run_attempt=1`，每份 jobs 响应 `total_count=4`，不依靠 latest-attempt 包装器推断。

| Event | Matrix label | Job | Attempt | Provider outcome | Runner ID | Steps |
| --- | --- | --- | --- | --- | --- | --- |
| push | test (3.10) | [149662008390](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/48689817222/job/149662008390) | 1 | failure | 0 | [] |
| push | test (3.11) | [149662008842](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/48689817222/job/149662008842) | 1 | failure | 0 | [] |
| push | test (3.12) | [149662009158](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/48689817222/job/149662009158) | 1 | failure | 0 | [] |
| push | test (3.13) | [149662008888](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/48689817222/job/149662008888) | 1 | failure | 0 | [] |
| pull_request | test (3.10) | [149662286961](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/48689897490/job/149662286961) | 1 | failure | 0 | [] |
| pull_request | test (3.11) | [149662287373](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/48689897490/job/149662287373) | 1 | failure | 0 | [] |
| pull_request | test (3.12) | [149662287354](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/48689897490/job/149662287354) | 1 | failure | 0 | [] |
| pull_request | test (3.13) | [149662287248](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/48689897490/job/149662287248) | 1 | failure | 0 | [] |

首次 push run 为 [48689817222](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/48689817222)，首次 PR run 为 [48689897490](https://github.com/PureGamma-Harness/uta-unified-account/actions/runs/48689897490)；完整 provider 元数据、创建/终态时间、runner/step 字段和空 artifact 列表保留在 [provider 记录](../evidence/pr74-first-ci-20261211/provider)。Python 数字只是矩阵标签，不称实际 Python/SQLite 版本。PR advertised merge commit 也不称实际检出代码。

本 scope 只使用 GitHub connector 读取元数据，没有日志请求、FileService/包/ZIP/二进制下载、逐作业 check/annotation、非 connector 网络或新源码测试。没有发现 runner 启动或测试成果，未触发完整取证扩读；如以后出现此类证据，应另立预算和 scope，保留本首轮记录。没有重跑、取消、修改仓库或账户设置，也未推送。

PR72 某代表作业曾有公开 billing-lock/not-started annotation，这只能作为既有基础设施背景，不能代替 PR74 任一作业的逐项 annotation。本次没有作该项查询，不猜测当前具体原因，也未复制 PR72/旧03741 的证据来补空。`remote_qualification` 中测试数量、source before/after、运行时身份、1024 marker、编译、模型、包与安装字段全部为 null。

原 [计划](../evidence/pr74-first-ci-20261211/root-plan.json)、[最初冻结 ID](../evidence/pr74-first-ci-20261211/frozen-ids.json)、[结构化摘要](../evidence/pr74-first-ci-20261211/summary.json)、[终态 seal](../evidence/pr74-first-ci-20261211/terminal-seal.json) 及 [散列清单](../evidence/pr74-first-ci-20261211/archive-manifest.json) 相互绑定。新 namespace 原始及派生文件共 8 个（不含自清单），107608 字节，低于各自 4 MiB / 32 文件预算。工作树仅新增该报告与 JSON；这是可继续审阅的忠实元数据封存，不授予测试、RAW、部署或生产资格。
