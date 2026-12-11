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

本批随后以 merge 保留祖先的方式合入独立 SAFE 资金费截止时间修复 `42084c9a3f7c3132d331deda2bfcf713fc5dbd23`（含作者 `9644e62c`）和 CI 恢复证据 `8f1054f495219ca2aaefb8b2d0cac0182c828c6b`。资金费 merge 仅在规则表的追加行冲突，保留两条规则；当前批运行时相对 advanced 只改 `uta/liquidation.py` 和 `uta/funding_hold_pure.py`。撮合快照、运维队列及被阻断的启动任务不纳入此批。

最终测试固定 source `8af7584c0a2fb184246a492b1913c17301966bd8`、tree `b050e7d90935435c8bd0b03e31de7d9b8cab49d7`。Python 3.12.14、SQLite 3.53.1、CPU quota 4；全部为新 scope 的合成输入、临时 DB 与测试持有的子进程。每轮保存首 stdout/stderr、命令、SHA、环境与源码清单，详见 [完整证据](../evidence/integrations/main-20261211/README.md)。

| 检查 | 实际结果与范围 |
| --- | --- |
| main 安全定向 | 清算/布尔 14 项及 Context/API/server/预留簿/序号 24 项通过 |
| funding 首轮与恢复 | 首轮 118 项、40 errors，因 sparse 缺 wire/manual fixture；保留原失败。准确恢复后 118 项通过，1024 full-field 响应完整匹配 |
| 首轮完整 suite | 2321 项、1 failure / 7 errors，364.810s；两组 benchmark archive 目录与 stability profile 缺失，原日志永久保留 |
| 完整 checkout suite | 全部 8029 tracked 路径物化且 missing=0；同一 source/tree 下 2321 项通过，零 failure/error/skip，359.517s；运行前后源码干净且字节不变 |
| 最终 source 的贡献命令 | demo、scenario --shards 4、预留模型枚举均 exit 0；安全抽象 2628 可达状态 |

连续发现动态 fixture 依赖后修正了测试准备计划：首轮保持固定输入至结束，再关闭 sparse 并完整物化同一 public 提交，第二轮使用新输出 scope；没有通过重复同一失败、改金融代码或放宽 TTL/lease 求绿。两轮 standard runner 输入清单范围不同，不能混用；UTA runtime tree 与完整 decision/credit artifact JSON 在两轮间完全相同。必要历史 fixture 仅作现有测试输入，不是新性能结果。

Runtime tree SHA256 为 `6586867dfce973df7340df3d5a9ab93e8149014a3bfe7994b77398b85b064b2c`，66 个 Python 文件的 code-bound source digest 为 `cb25bfc448d35e55a3c748f6c917cde98363bc230dab5085e7a1fb46632eaff8`。完整 checkout 的标准验证输入 digest 为 `1ad70824a69b1657bbeed1e5c9e3b6043ff766c639b5764a9fd9df2fbb6c245a`。结果不授予 lease、自动 reseal、权限或产品启用；旧 SHA 的审核、安装包和 code-bound 证书不能替代本 SHA 的资格。

## 差距、部署与回滚

[验收门槛](acceptance-gates.md)、[差距分析](gap-analysis.md)、[产品矩阵](product-support.md) 和 [故障验收](fault-acceptance.md) 继续约束本候选。当前验证不代替跨版本 CI、安装包验收、长时容量/故障试验、独立金融签核或真实资金审批。恢复的 [CI 历史证据](reviews/ci-recovery-20261211.md) 仍按原 SHA 与原失败解释，当前本地通过不会改写其结论。

本任务不部署服务、不执行数据迁移，也不发布或合并 GitHub PR。审阅前只在独立 worktree 运行临时合成验收。若后续经授权部署审阅环境，应使用独立目录与合成数据库，记录精确版本，按 [运维手册](operations.md) 和 [managed CLI](durable-cli.md) 的权威/认证流程初始化，保持产品和资金启用门槛。

本批没有 schema 变化；资金费修复的独立边界及回退注意事项见 [历史派发截止时间](funding-historical-dispatch-deadline.md)。本轮 main merge 的源码回退点为第一父提交 `03741af89c7848e18d29f0b4848f2098d00a7d97`；保留此 merge 与证据记录，后续通过独立 revert 提交退回行为。若使用了审阅环境，先按原有排空与一致备份流程停止其自有 writer，再切换审核过的版本；不得因代码可回退而推断金融状态可直接倒退，也不得让旧版本接管新版权威库。

## 集成交付验收记录

完整检出后的冻结测试提交 `8af7584c0a2fb184246a492b1913c17301966bd8`
在 Python3.12.14 / SQLite3.53.1 上完成2321项测试，零失败/错误/跳过；
unittest正文358.796秒、runner总用时359.517099秒，二者口径分列。
demo、四分片 scenario 和 reservation2628状态有界检查通过。
第一稀疏检出环境的2321项、1F/7E记录永久保留，不改为通过；完整输入
检出是明确的测试准备修正，两个环境的输入清单/摘要分别保存。

代码独立审查 `d226af4c` 与 RAW 独立复核 `6675fbe1` 已合入。RAW核对
94项manifest、原始复制件、67项runtime字节和8029项tracked身份；
外层Python退出1与内部Git129的元数据歧义已更正，原始日志未改。
见[RAW报告](main-integration-raw-independent-review-20261211.md)和
[代码审查](reviews/main-integration-39d0875-independent.md)。此后提交仅为
文档与证据，测试及运行代码仍保持该冻结源码。

本批包括最新main修复与独立资金费历史deadline校验，不包含另行审查的
队列health、撮合snapshot、startup测试clock改动。完整集成是单机合成
工程基线，无自动迁移/真实资金启用。新远端CI及安装验证单独记录；
近期远端CI因账户billing锁定未启动，不能把本地全套测试代为远端通过。
分布式提交/恢复、真实产品校准、持续万笔容量和金融上线审批仍为NO_GO。
