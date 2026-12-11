# 本轮撮合合成证据

此目录是已阻断候选 `c97e74da` 的历史作者结果。其 41 项通过未覆盖首次导入前类扩展；[独审首反例](../../docs/matching-preimport-independent-finding.md)证实旧新选择不等价。原 JSON 保留，不覆盖失败或宣称该候选可启用。后续[定义时身份修复证据](../matching-native-definition-fix-20261211/README.md)单独记录四文件运行时变化与新回归。

[`synthetic-result.json`](synthetic-result.json) 是这次重建的精简公开结果，包含新环境版本、精确命令、源码 SHA-256、13 个新增用例、27 个撮合测试与 14 个独立重放测试的结果、首次失败与修正历史，以及私有原始日志/SQL trace/完整合成数据库状态的文件摘要。

执行来源必须区分：

- 首次有完整源码绑定的 capture 发生在作者提交之前：HEAD 为 `03741af89c7848e18d29f0b4848f2098d00a7d97`，工作区有改动；实际运行时内容 hash 为 `f76483107bd587ff5280f1a66ae1677e704388758c8b11b255cc35e8d1ab7d63`，与后来的运行时作者提交相同。
- 提交前 staged whitespace 检查发现新测试文件结尾多一空行；移除后形成运行时作者提交 `85270e4954f5f33e4fe97d9e9620d15a380bc884`。该修正没有改变运行时文件。随后在这份干净提交上再次执行同样两条针对性命令，27 + 14 项通过。JSON 分别记录提交前后源码与执行时间，没有把先前命令标成在后来的 SHA 执行。
- 更早的探索性日志保留首次结果及文件摘要，但当时没有为每次中间编辑记录精确源码 hash，不能据其宣称最终版本已获验证。
- 后续规则/文档/结果提交不修改已测运行时；其 HEAD 不是前述测试的执行 SHA。

从仓库根目录可重现针对性验证：

```sh
python -m unittest discover -s tests -p 'test_matching*.py' -v
python -m unittest discover -s tests -p 'test_reconciliation.py' -v
```

`test_sql_trace_one_fullbook_and_indexed_fresh_candidates` 使用真实临时合成 SQLite 数据库，三笔撮合的旧扫描全盘口查询为 4 次，新队列为 1 次全盘口与 10 次候选主键重读。`EXPLAIN QUERY PLAN` 确认候选使用 `(account_id, order_id)` 复合主键索引；两侧返回结果与所有数据表（包含 rowid、自增序列、journals、事件、仓位和订单）的摘要一致。查询次数不是 TPS，也不是持续容量或生产资格。

本轮只运行授权的合成撮合与 reconciliation 针对性测试，没有执行 CONTRIBUTING 中的全套测试、demo、scenario、formal、benchmark、真实 venue 或既有 authority/actor 探测。旧未推送源码与私有证据丢失，旧 33 tests 或旧查询次数不继承。67 文件运行时 inventory 仅 `uta/matching.py` hash 变化；不修改旧 sealed manifest，不 adopt/reseal 旧 financial authority。独立组 review、完整 release 与新 authority 资格仍待后续决定。
