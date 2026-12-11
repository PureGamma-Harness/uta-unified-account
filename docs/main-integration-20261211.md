# 2026-12-11 public main 与 advanced 恢复集成

本候选仅供 Draft 审阅，保持 `NO_GO`，没有生产资格、真实资金授权或新性能结论。恢复后工作只使用 GitHub public 仓库；旧 workspace 状态、私有数据、actor、probe 与历史 PID 不作为当前证据。

## 来源与变更范围

此次目标仍由用户指定为 [PureGamma-Harness/uta-unified-account](https://github.com/PureGamma-Harness/uta-unified-account)，仓库 ID `1457814529`；个人仓库独立工作不覆盖或自动同步，遵循 [CONTRIBUTING](../CONTRIBUTING.md#仓库与变更流转)。

| 对象 | 固定提交 |
| --- | --- |
| advanced public PR #65 / `delivery/funding-hold-v3-independent`，第一父提交 | `03741af89c7848e18d29f0b4848f2098d00a7d97` |
| 本轮合入的 public main，第二父提交 | `77cda99288dee94223522d10ac117c9aaf2def3b` |
| 共同基线 | `02549e5d662caa7156dc30e95f1d5e2dce18215c` |

main 自共同基线只修改一个运行时文件 `uta/liquidation.py`；其余为清算回归和研究路径说明。没有将旧 reference main 的性能记录当成本候选结果。

## 冲突与兼容性决策

- `README.md`：保留 advanced 工程主链路、入口权威及 `NO_GO` 边界，同时加入 main 的仓库来源、研究阅读导航和独立控制器说明。
- `uta/liquidation.py`：使用 main 的指数缩放精确恢复比较，保留 advanced 的 `TimedRisk` 类型、严格原生布尔、ID/字符串、80 位及指数 ±100 输入守卫和精确 `copy_abs()` 减仓上限。运行时其余文件维持 advanced。
- main 的极端指数 controller 接受测试与 advanced 公共输入范围冲突：改为 controller 超界阻断、内核直接精确比较两项，并用独立 `Fraction` 参考核对支持范围的比较结果。
- API framing/408 实现和测试两侧相同，保留源码并合入 main 说明。预留簿已用完整独立 `Context`；新增 caller flags 保留回归。修正文档中 main 对 ledger 回放精度/序号和 Store 权威检查的旧分支叙述。

独立 main merge 审阅随后指出验证矩阵仍残留一处“没有表/列探测”的 main 旧描述；已另立文档修复，拆分空文件/缺表可初始化与现有视图/缺列会拒绝两种情况，保留初始 merge 及首审历史。

不更改 schema、数据迁移、产品开关、lease、TTL、认证或金融 writer fencing。现有 advanced 组件完整保留；D1 资金费预占参考仍未自动接入金融执行。

## 本轮验证与证据

验证采用新的本地 scope，每次保存命令、工作目录、提交 SHA、Python/平台及首轮 stdout/stderr。仅运行合成输入、测试自行创建的临时库和其拥有的子进程；不访问旧 DB/PID。必要的 tracked legacy fixtures 仅为现有 checksum/历史格式拒绝测试读取，不是本候选新结果。首轮资金费定向 118 项、40 errors 均为 sparse 漏检 adapter-v2/v3 wire 及 exact-reference-v3 wire/manual fixtures；原始失败与修正 scope 见 [本轮证据](../evidence/integrations/main-20261211/README.md)。fixture 恢复工具首次不支持 `add --no-cone` 的 exit 129 同样保留，修正为已有 non-cone 配置的 `add --stdin`。定向回归、一次完整 suite 及贡献命令的最终结果将在独立证据提交记录；任何首次失败均保留，修复另立提交，不扩大 lease/TTL 求通过。

## 差距、部署与回滚

[验收门槛](acceptance-gates.md)、[差距分析](gap-analysis.md)、[产品矩阵](product-support.md) 和 [故障验收](fault-acceptance.md) 继续约束本候选。当前验证不代替跨版本 CI、安装包验收、长时容量/故障试验、独立金融签核或真实资金审批。

本任务不部署服务、不执行数据迁移，也不发布或合并 GitHub PR。审阅前只在独立 worktree 运行临时合成验收。若后续经授权部署审阅环境，应使用独立目录与合成数据库，记录精确版本，按 [运维手册](operations.md) 和 [managed CLI](durable-cli.md) 的权威/认证流程初始化，保持产品和资金启用门槛。

本轮无 schema 变化，源码回退点为第一父提交 `03741af89c7848e18d29f0b4848f2098d00a7d97`；保留此 merge 与证据记录，后续通过独立 revert 提交退回行为。若使用了审阅环境，先按原有排空与一致备份流程停止其自有 writer，再切换审核过的版本；不得因代码可回退而推断金融状态可直接倒退，也不得让旧版本接管新版权威库。
