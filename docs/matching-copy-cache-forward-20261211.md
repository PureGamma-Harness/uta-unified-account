# PR76：stdlib copy cache 的增量修复交付

本次从远端 PR76 的精确头 `f91f12497f97ad956d96be52870da0e6b88d8f37` 前向推进，
只顺序带入已审 `2b7800988941f7aeaa6ce51849ab40c3eb27fc17` 和
`4cb8feb875324ed6c642ff3485ab977abc3ecd60` 的 copy 修复，分别成为本分支
`91c70432`、`816dcf32`。没有合入组合分支的其他 runtime、ops 或 main 改动。
最终正常测试源码提交为 `0c175d48a3b1fa795743864ce3315795a9734efa`；之后只追加文档和证据。

## 问题和修复

原生 selection gate 冻结原始类 namespace，用保守的 exact-type/descriptor 检查决定是否可用
transaction-local snapshot。Python 标准库 `copyreg` 在第一次浅复制某类时可能为该原类新增
`__slotnames__` list cache。只读重放路径复制 service、ledger 或 database 后，这个新增键会
使严格检查按设计回退 scan，原生快路径因此被意外禁用。历史组合全套的 native eligibility
失败与另两个旧 source-binding 失败仍保留，不能把它们统称为本次已全部修复或全套通过。

两个小修复仅在 `Database`、`ExchangeService`、`DurableLedger` 的类定义中预声明
`__slotnames__ = []`，随后仍按原时机冻结身份。上述三类自身无slots；stdlib为slots子类计算
自己的 cache，不把父类空list当成子类字段表。新增普通纯对象测试覆盖复制内容、原生类完整
namespace和loaded identity不变，以及slots子类字段保留、子类继续scan fallback。

相对f91，runtime只有service/storage两文件共13行声明/说明变化，测试只有
`tests/test_matching_native_artifact.py`。`uta/matching.py`、decision和credit artifact代码均未变；
没有忽略类属性、live recapture、放宽gate、改TTL、改schema或引入新的copy钩子。
完整67个runtime条目/66份Python的本轮hash保存在首轮计划中。

## 本轮精确源码的正常回归

在新独占worktree和每段新的临时合成fixture目录执行以下标准CLI，各一次，无失败重跑：

```sh
python -m unittest discover -s tests -p 'test_matching*.py' -v
python -m unittest discover -s tests -p 'test_credit_artifact.py' -v
python -m unittest discover -s tests -p 'test_reconciliation.py' -v
```

| 正常回归 | 实际结果 | unittest时长 / 调用者wall |
| --- | --- | --- |
| Matching，含10项native artifact/copy/slots | 43 tests，0F/0E/0skip，exit0/reap | 4.644s /4.889548308s |
| Credit artifact | 18 tests，0F/0E/0skip，exit0/reap | 1.887s /2.070483620s |
| Reconciliation | 14 tests，0F/0E/0skip，exit0/reap | 0.558s /0.715633139s |

总调用者wall为7.702587063s，67个runtime源码前后不变。首份命令、环境、完整stdout/stderr、
真实退出与重收记录均在[本轮证据](evidence/pr76-copy-cache-forward-20261211/regression-summary.json)，
14个SAFE文件逐字节复制并hash绑定。新源码身份只用于新合成authority；没有采用或重新密封旧状态。
未运行完整suite、native fault、自定义probe、容量测试或CI重试，也不发布数据库/二进制产物。

## 历史审查和远端资格

`1f0c2fd2` 的[历史独审](combined-copy-cache-followup-independent-20261211.md)与
[结构化报告](evidence/combined-engineering-20261211/copy-cache-followup-review.json)仅按原字节复制。
其对象是组合源码4cb的增量CODE及当时观察到的pure测试，不是本PR新head的全面独立审查。
[范围与复制hash](evidence/pr76-copy-cache-forward-20261211/historical-context.json)明确记录这一点。
旧组合2369 tests /15F /outer1不变；不能借用本轮75项正常回归改写为组合fullsuite PASS。

原first CI仍绑定源码 `dfbf379672666bc4bb8e2a7df7454285d914c3cb`，其首push/PR attempt1
元数据、0成功/8个provider failure、runner0/steps[]/无artifact及具体原因UNKNOWN原样保留。
本轮没有新的远端源码测试资格，不将本地正常回归当作远端CI通过。最终文档提交标记`[skip ci]`。

API/CLI/schema、金融金额、费用、回执、journal与扩展scan语义均保持原路径。source和loaded身份
改变，所以旧artifact/financial capability不能自动采用或reseal。本PR继续Draft，不合并、不部署。
回滚先停写并保留一致DB、原始回执及账本，切换符合既有交接规则的完整版本；不删分录、fills、
matches或registry，也不将旧绑定状态自动移到新源码。持续容量、10k/s、30分钟、HA、真实资金和
生产批准仍未取得，本次只交付正确copy修复和所列正常测试证据。
