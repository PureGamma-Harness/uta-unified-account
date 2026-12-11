# 撮合事务局部盘口重建（2026-12-11）

本次作者改动基于公开 `03741af89c7848e18d29f0b4848f2098d00a7d97`。该版本仍在每个候选回合读取整个 symbol 的 live 盘口并重新 Fraction 排序。公开 `delivery/matching-selection-snapshot` 的 `112e5444d170a4fcdab747c4d23671058a6ec6c5` 已有受 native closure 限制的显式 snapshot 实验；本次沿用其安全边界，在当前基线重建 deque 选择，并为现有扩展保留自动 scan fallback。

先前未推送的 `63b3a3a1` 源码与私有证据在环境更换后丢失。本轮没有继承旧测试数量或旧查询次数，没有修改旧 sealed manifest，也没有自动 adopt、reseal 或启用旧 financial authority。

## 选择与扩展边界

原生路径在已经取得 `BEGIN IMMEDIATE` 写锁后读取一次盘口，使用 Fraction 价格和权威 rowid 排序，双侧 deque 仅存身份及不可变字段。每次候选通过复合主键重读。终态/零剩余量直接出队；rowid、账户、订单、symbol、原数量、限价、reduce-only、created_at 改变、候选消失或剩余量增加/反向时 fail closed。没有 SQLite 浮点、REAL、NUMERIC 排价，也没有跨事务盘口缓存。

原生 `_apply_fill` 只更新既有订单累计量、状态与费用，并可能通过 `_invalidate_reductions` 取消 sibling 订单。队列不绕过 `_apply_fill`，两侧的实时风险授权、maker 价、成交 ID、保存点、整批异常回滚、分录和事件代码保持原路径。

只有 exact `Matcher`、`ExchangeService`、`Database`、`DurableLedger` 及可选 `DecisionAudit` 的原生函数/staticmethod 绑定、同一 database authority、默认 clock、无配置产品/组合模型、无自定义 fence clock 才使用队列。与旧实验相比，当前版本检查这些类的全部函数绑定，覆盖当前新增的服务函数。子类、实例/类方法替换、自定义 clock、配置 Cross 模型等全部使用旧 scan 路径，不抛新增的 unsupported 错误。没有新增公开参数或 CLI 选项。

这是受信任 Python 进程内的原生调用图兼容边界，不是 Python 沙箱。任意同进程全局 monkeypatch、可变 SQL 回调或自定义触发器在结算中插单/改价不属于 native 路径的支持范围；这与旧 snapshot 实验的闭包限制一致。增加原生 amend/insert 功能时必须重新审查选择契约。

## 本轮验证

`tests/fixtures/matching_scan_reference.py` 保留基线 `03741af` 原始 `match_once` 函数作为固定扫描版 oracle；测试无需 Git 仓库即可运行。真实 SQLite 临时合成库克隆同一 seed，比较返回结果、schema 与所有表的 rowid/完整行，包括累计订单、仓位、成交、撮合回执、ledger hashes、审计事件和自增序列。正常业务用例还执行严格撮合校验与独立 `reconcile_exchange`。

新增用例覆盖 sibling reduce-only 取消、第二腿风控拒绝后继续、多笔部分成交与 reopen、新订单重新入队、高精度价格与低 Decimal context、自成交撤新单和尝试预算、第二腿行情过期保存点回滚后重试、先成功一笔后异常整批回滚、原生 decision audit、候选不变量、扩展插单改价兼容。SQL trace 用三笔真实合成成交区分全盘口查询和主键候选查询，并用 `EXPLAIN QUERY PLAN` 验证候选走复合主键索引；查询次数不是 TPS 或持续容量。

命令：

```sh
python -m unittest discover -s tests -p 'test_matching*.py' -v
python -m unittest discover -s tests -p 'test_reconciliation.py' -v
```

可公开的精简结果、命令、源码摘要与首次结果历史见 [本轮合成证据](../evidence/matching-rebuild-20261211/README.md)。首次原始失败、完整数据库状态及 SQL trace 保存在当前环境本轮独立的私有证据目录；公开 JSON 记录其摘要，不复制私有绝对路径或完整数据库。这些作者证据不替代独立审查或长期存储。

## 部署兼容与回滚

只改变 `uta/matching.py` 这一运行时文件；运行时 inventory 仍为 `uta/` 的 67 个受跟踪文件（66 个 Python 文件及 dashboard），没有增删运行时文件。新 inventory 必须记录修改后的 matching hash，并重新绑定整个当前 source tree；本轮独立目录记录 67 文件的新摘要，旧 inventory/旧 financial binding 不可自动继承。

API、CLI、数据库 schema、事件类型、journal 格式、撮合回执和版本号均未改变。已配置 Cross 或使用扩展回调的部署保持 scan 行为，因此不应把原生选择查询的减少外推到该部署。此作者提交没有部署、启动 actor 或更改真实 venue 连接，也没有查询/操作旧受保护 actor 或 H1 authority 数据库。

回滚软件前停写并保留一致数据库备份、当前 source 与 inventory，按既有 writer fencing/交接程序核验写入者唯一性；恢复基线 `03741af` 或该变更的正常反向提交即可恢复扫描选择，无数据库降级步骤。禁止删除已提交 fills、matches、journals 或事件来回滚财务结果。本轮只交作者提交和验证证据，由独立组审查后再决定 PR 与部署。
