# main 集成独立 RAW 验收

结论：**SAFE_FOR_RAW_REVIEW，限冻结合成验证范围；生产仍 NO_GO**。测试源码为
`8af7584c0a2fb184246a492b1913c17301966bd8`，tree 为
`b050e7d90935435c8bd0b03e31de7d9b8cab49d7`。最终元数据提交
`e0ea736c083e57764f203c1e0948e15912bd620c` 已复核。审阅在独立工作树进行，
未执行仓库脚本、UTA 源码、测试、SQL、归档、历史计划、网络或进程操作。

两个输入范围的原始记录分别保留，不把首次失败改为通过：

| 输入范围 | 原生 unittest 结果 | worker / 外层退出码 | unittest 秒 | 验证器秒 | 外层捕获秒 |
| --- | --- | --- | --- | --- | --- |
| 首次 sparse | 2321；1F / 7E / 0skip；FAILED | 1 / 1 | 363.596 | 364.809659 | 364.969087 |
| complete checkout | 2321；0F / 0E / 0skip；OK | 0 / 0 | 358.796 | 359.517099 | 359.657965 |

逐项核对了完整原生日志、唯一 unittest 结尾、worker 结果、外层 command/result、
所记录环境、clean before/after、source_unchanged 和原生日志 SHA256。首轮失败
包含 `0 != 2`、一个缺文件异常及六个 profile KeyError；原始失败仍保留。
随后完整 checkout 的 8029 条 path/mode/Git 对象记录与冻结 tree 完全匹配，
全部记录 materialized=true，missing_tracked_paths=[]。首次 sparse 范围没有
声明缺项为零。这里只核验历史记录和 Git 元数据，没有重新打开历史归档或重跑测试。

标准验证器选择的输入清单分别为 418 和 423 项，散列分别为
`88683409b81de12c9a7fba2f82c625e9f3c0f44956da965ddd623a2b96263d6b` 与
`1ad70824a69b1657bbeed1e5c9e3b6043ff766c639b5764a9fd9df2fbb6c245a`。
原有项字节身份一致，完整物化后增加五个被选中的历史辅助脚本路径；这两个散列
都不是 8029 项完整 tree 的代称。没有执行这些历史脚本。两轮 HEAD/tree、67 个
UTA 运行时文件及 code-bound source digest 均未变。运行时 SHA256 和 Git blob
身份已独立重算，runtime tree hash 为
`6586867dfce973df7340df3d5a9ab93e8149014a3bfe7994b77398b85b064b2c`。

两轮保留的 decision/credit 完整 artifact JSON 字节分别相同，66 个 Python
源文件散列与运行时清单一致；source digest 均为
`cb25bfc448d35e55a3c748f6c917cde98363bc230dab5085e7a1fb46632eaff8`。
README 的 `0019…` / `e8d4…` 是排序紧凑 JSON 内容散列，manifest 的
`115f…` / `1974…` 是原始文件字节散列；两种口径均独立核算并分开记录。
本审阅没有执行 artifact 生成器或打开 authority，也不授予 reseal/activation 权限。

环境记录显示 Python 3.12.14、SQLite 3.53.1，两个 full-suite 各自保留相同的
平台和所选环境字段。`34-runtime-environment` 的详细主机快照采于较早的
`e1a9696`，没有冒称它在后来的测试进程内部采集。最终 demo、四 shard scenario
和 reservation 枚举的原始退出码均为 0；后者保留安全抽象 2628 状态及不安全
抽象反例，不能据此宣称容量或形式化生产资格。

94 项 public manifest 全部通过 byte count/SHA256 核验；86 个同名 external
原件逐字节一致，首 sparse 的三个重命名副本也与 external `final-fullsuite/`
原件一致。审查发现旧 README 把 command 20 的 Git 子进程 129 与外层 Python
实际退出码 1 混为同一口径。`e0ea736c` 只纠正 README 及其 manifest 条目，
明确两层退出码；原始 result/stderr、94 项文件集合和历史 finalizer 模板均保留。
这个元数据发现已关闭，没有重跑或替换原始结果。

冻结 source 包含 main `77cda992`、advanced `03741af8`、funding guard
`9644e62c` / 独立 review `42084c9a` 和 CI 证据 `8f1054f4`。最终 metadata
相对测试 source 的 84 个变化路径全部位于 docs/evidence，UTA/tests 无变化。
先前 CODE source `39d0875` 的独立报告提交为 `d226af4c`；原始
`9d9c731c` BLOCKED 首审保留，文档修复另有复核。该 CODE 审查明确没有审 RAW，
也不覆盖后来加入的 funding guard 两文件 delta。此次 RAW 验收不扩大其 CODE
结论；后续 matching、ops、新 clock 分支也不在本次冻结测试范围内。

只读输入总计 256 个文件、8,952,105 字节，最大单文件 1,837,421 字节，均在
512 文件 / 64 MiB / 单文件 8 MiB 的预算内。精确范围、计时、身份和发现关闭
记录见 [SAFE JSON](../evidence/reviews/main-integration-raw-independent-20261211/review.safe.json)。
私有核验输入账本保留于 `/workspace/uta-main-integration-raw-independent-private-20261211`。

本验收不代表跨 Python 远端 CI、wheel/sdist 安装后验证、HA、复制恢复、10k 吞吐、
长稳、完整金融集成或真实资金审批。没有修改作者工作树、主克隆索引或任何原始日志；
没有部署、推送或发布。
