# 撮合事务局部盘口重建（2026-12-11）

本次作者改动基于公开 `03741af89c7848e18d29f0b4848f2098d00a7d97`。该版本仍在每个候选回合读取整个 symbol 的 live 盘口并重新 Fraction 排序。公开 `delivery/matching-selection-snapshot` 的 `112e5444d170a4fcdab747c4d23671058a6ec6c5` 已有受 native closure 限制的显式 snapshot 实验；本次沿用其安全边界，在当前基线重建 deque 选择，并为现有扩展保留自动 scan fallback。

先前未推送的 `63b3a3a1` 源码与私有证据在环境更换后丢失。本轮没有继承旧测试数量或旧查询次数，没有修改旧 sealed manifest，也没有自动 adopt、reseal 或启用旧 financial authority。

首个候选 `c97e74da` 已被[独审导入前扩展反例](matching-preimport-independent-finding.md)阻断：其导入时原生身份采样会误认事先替换的服务类方法，漏掉扩展新增订单；原 41 项通过不足以证明扩展兼容。首失败与该候选保留在祖先提交。当前修复改为定义时身份记录，新增 fresh interpreter 回归，结果与来源另见[修复证据](../evidence/matching-native-definition-fix-20261211/README.md)，须再次独审。

第二候选 `1e41bd4f` 的选择回归通过独审，但[credit artifact 构建失败](matching-artifact-registry-independent-finding.md)构成另一阻断。其 47 项与 native 差分结果保留在该候选来源，不能替代 artifact 兼容性。后续 [descriptor 静态编码修复](../evidence/matching-artifact-definition-fix-20261211/README.md)单独增加 credit 回归，不隐藏身份记录或扩大 decision 的 loaded-code 范围。

## 选择与扩展边界

原生路径在已经取得 `BEGIN IMMEDIATE` 写锁后读取一次盘口，使用 Fraction 价格和权威 rowid 排序，双侧 deque 仅存身份及不可变字段。每次候选通过复合主键重读。终态/零剩余量直接出队；rowid、账户、订单、symbol、原数量、限价、reduce-only、created_at 改变、候选消失或剩余量增加/反向时 fail closed。没有 SQLite 浮点、REAL、NUMERIC 排价，也没有跨事务盘口缓存。

原生 `_apply_fill` 只更新既有订单累计量、状态与费用，并可能通过 `_invalidate_reductions` 取消 sibling 订单。队列不绕过 `_apply_fill`，两侧的实时风险授权、maker 价、成交 ID、保存点、整批异常回滚、分录和事件代码保持原路径。

只有 exact `Matcher`、`ExchangeService`、`Database`、`DurableLedger` 及可选 `DecisionAudit` 的原生类定义、同一 database authority、默认 clock、无配置产品/组合模型、无自定义 fence clock 才使用队列。每个模块在其类定义完成时保存整个原始 namespace 的键与 raw descriptor 身份；matching 不再把首次导入时的可变类现态当作原生。修改/新增/删除类属性、替换方法或 property、实例覆盖、子类、自定义 clock、配置 Cross 模型均使用旧 scan 路径。检查只读类 namespace 与实例字典，不执行 property getter；clock code 从保存的原始构造器提取，因此导入前非 function 构造器替换也不会造成 matching 导入期 `__code__` 错误。没有新增公开参数或 CLI 选项。

定义时身份记录用于保持公开类/实例扩展的 scan 兼容，包括首次导入 matching 之前安装的扩展。它不是 Python 沙箱；直接篡改私有身份记录、替换模块级外部函数、可变 SQL 回调或自定义触发器在结算中插单/改价不属于 native 路径的支持范围。增加原生 amend/insert 功能时必须重新审查选择契约。

## 本轮验证

`tests/fixtures/matching_scan_reference.py` 保留基线 `03741af` 原始 `match_once` 函数作为固定扫描版 oracle；测试无需 Git 仓库即可运行。真实 SQLite 临时合成库克隆同一 seed，比较返回结果、schema 与所有表的 rowid/完整行，包括累计订单、仓位、成交、撮合回执、ledger hashes、审计事件和自增序列。正常业务用例还执行严格撮合校验与独立 `reconcile_exchange`。

新增用例覆盖 sibling reduce-only 取消、第二腿风控拒绝后继续、多笔部分成交与 reopen、新订单重新入队、高精度价格与低 Decimal context、自成交撤新单和尝试预算、第二腿行情过期保存点回滚后重试、先成功一笔后异常整批回滚、原生 decision audit、候选不变量、扩展插单改价兼容。SQL trace 用三笔真实合成成交区分全盘口查询和主键候选查询，并用 `EXPLAIN QUERY PLAN` 验证候选走复合主键索引；查询次数不是 TPS 或持续容量。

命令：

```sh
python -m unittest discover -s tests -p 'test_matching*.py' -v
python -m unittest discover -s tests -p 'test_reconciliation.py' -v
```

首次重建的历史结果、命令与源码摘要见 [原候选合成证据](../evidence/matching-rebuild-20261211/README.md)；该候选已被导入前反例阻断，不能凭其测试通过启用。定义时身份修复的 fresh interpreter 回归与后续正常合成验证单独保存在 [修复证据](../evidence/matching-native-definition-fix-20261211/README.md)。首次原始失败、完整数据库状态及 SQL trace 的摘要均保留，不复制私有绝对路径或覆盖旧失败。这些作者证据不替代独立审查或长期存储。

## 部署兼容与回滚

当前源代码相对于公开基线改变五个运行时文件：`uta/matching.py`、`uta/service.py`、`uta/storage.py`、`uta/decision_audit.py` 和 `uta/credit_artifact.py`。三个定义模块增加原始身份记录，credit artifact 增加这些 raw descriptor 的静态表示，避免 matching 首次导入前扩展被采为原生，也避免身份根使 artifact 不可构建。运行时 inventory 仍为 `uta/` 的 67 个受跟踪文件（66 个 Python 文件及 dashboard），没有增删运行时文件。新 inventory 必须记录五个新 hash，并重新核验整个当前 source tree；旧候选的一文件/四文件 inventory 只属于各自旧证据。

service/storage/decision_audit 的源摘要参与审计 engine/artifact 与 authority 绑定。虽然没有数据/schema 迁移，也不能据此自动复用旧 financial capability、seal 或历史 engine 身份；新 source 必须独立审查并按既有交接规则重新核验，历史记录继续绑定其原始 artifact。当前修复不自动采用、重封或部署旧 authority。

credit identity 的静态内容契约新增精确 builtin property、staticmethod、classmethod、getset/member descriptor 表示；访问器的函数/code/defaults/closure 参与 hash，未知类型或循环仍有界拒绝，不执行 getter 或自定义钩子。原生身份记录及 imported aliases 继续属于 loaded financial constants，没有重命名或加入 live exclusions。外层 retained JSON format 1 未改，旧 manifest 可按原格式读回，但新 source/loaded identity 产生新 artifact，不能作为 current engine 或金融权限自动采用旧记录。

decision artifact 仍保存全部 66 个 Python 源码摘要，但其 loaded-engine 仅原有九个 risk/replay 模块；这不是 matching 的完整 loaded-code 认证。credit 的既有固定模块范围包含 matching，纳入新 helper 与常量。此修复不扩大 decision 范围或任何 financial permission。

API、CLI、数据库 schema、事件类型、journal 格式、撮合回执和版本号均未改变。已配置 Cross 或使用扩展回调的部署保持 scan 行为，因此不应把原生选择查询的减少外推到该部署。此作者提交没有部署、启动 actor 或更改真实 venue 连接，也没有查询/操作旧受保护 actor 或 H1 authority 数据库。

回滚软件前停写并保留一致数据库备份、当前 source 与 inventory，按既有 writer fencing/交接程序核验写入者唯一性；恢复基线 `03741af` 的扫描版本或相应完整变更反向提交，无数据库降级步骤。不要把已阻断的 `c97e74da` 作为已修复回滚目标。禁止删除已提交 fills、matches、journals 或事件来回滚财务结果。本轮只交作者提交和验证证据，由独立组审查后再决定 PR 与部署。

## 独立闭合与最终源码统一回归

独立审查 `d9aaac99` 关闭了两轮阻断，旧反例与 artifact build 首失败仍为
祖先。`1e41bd4f` 的47项撮合相关验证、`aeed6cde` 的33项artifact/兼容验证
按源码分开记录，不互相覆盖；五个runtime的新身份和有限支持范围均在
[最终独审](matching-rebuild-final-independent-review.md)中核定。

由于最后又改变credit serializer，随后对最终审查源码 `d9aaac99` 进行了
一次统一正常回归：39项 `test_matching*.py`（含artifact新测试）和14项
reconciliation全部通过，五个runtime源码hash前后相同。该独立后续运行
的[命令、完整输出和结果](../evidence/matching-final-regression-20261211/result.json)
与较早两轮分别保留。它验证当前结算/产物组合，不新增吞吐量或模式资格。

本交付仍是工程Draft；首次远端CI另记，近期仓库有未启动的billing锁定
记录。原生查询减少不能推广到configured Cross或sharded扫描回退路径，
不能据此宣称10,000/s、长稳、复制恢复或真实资金上线。

## 后续stdlib copy cache修复

PR76远端文档头f91之后，另行顺序带入2b780098和4cb8feb8的三类定义期
`__slotnames__`声明，使标准库浅复制不再给原生类新增namespace键而意外禁用snapshot。
gate及matching实现不变。新精确源码0c175d48的43项matching、18项credit artifact和
14项reconciliation正常回归通过；历史1f0的delta独审不能外推为新head全面审查，
旧组合2369/15F和旧firstCI source dfbf均不改写。见
[本次增量交付说明](matching-copy-cache-forward-20261211.md)及其首份完整证据。
