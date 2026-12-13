# main 集成 e68175f 独立 CODE 首审

结论：**BLOCKED（文档事实冲突，须另立修复提交）**。冻结审阅源码为 `e68175fb5b4c29d12c1ec3468dba62ec11540967`，tree `5a574c2455ea8803418f55c9b1772de79435200d`。本首报告保留发现，不因后续修正改标。当前没有发现本次运行时 delta 的数值错误；这不代替完整回归、跨版本 CI、RAW 审阅或生产资格，生产仍为 **NO_GO**。

## 阻断发现

`docs/verification.md:125` 将“就绪文件为空、缺表列或包含同名视图”合为一项，并声称“没有启动前的真实表与必需列探测”。冻结源码 `uta/store.py:153–168` 的 `_claim_authority` 已读取 `sqlite_master` 的对象类型、通过 `PRAGMA table_info` 核对精确列名，并拒绝错误 authority。`docs/architecture.md:118` 已正确说明同名视图与现有缺列真实表会被拒绝。

这里必须区分两种事实：空文件或缺表仍可能被初始化；现有同名视图、列名不匹配或错误 authority 已有拒绝。现有检查也不证明完整约束、文件身份或历史完整。已通知集成作者在新提交修正，不修改作者源或重写本次首审记录。

## 精确双父与运行时范围

双父顺序为 advanced `03741af89c7848e18d29f0b4848f2098d00a7d97`、public main `77cda99288dee94223522d10ac117c9aaf2def3b`，共同基线为 `02549e5d662caa7156dc30e95f1d5e2dce18215c`。只读取 Git 路径和对象身份来比较完整树，没有打开 benchmark 或历史归档。

main 从共同基线改动 12 个路径，其中唯一运行时文件为 `uta/liquidation.py`。merge 相对第一父改动 15 个路径：main 说明与回归、三处冲突适配，以及新增集成说明、规则登记和 caller-context 回归；唯一运行时 delta 仍为 `uta/liquidation.py`。全部其他 `uta/` 路径的 Git blob 与第一父相同。具体清单、被读源码散列及精确父提交见 [source identity](../evidence/main-integration-e68175f-independent/source-identity.json)。

新比较 helper 的 AST 与 main 完全相同；布尔标志测试逐字节与 main 相同。`uta/models.py`、`uta/reservations.py` 和 `uta/ledger.py` 保留 advanced 版本，HTTP server 在双父及 merge 三者逐字节相同。没有引入 schema、认证、writer fencing、lease、TTL、风险参数或产品启用变更。

## 输入与数值检查

公共控制器保留 `TimedRisk`、`PositionReduction`、字符串和时间校验。`complete is True` 与 `type(success) is bool` 保证原生布尔语义，后者在已确认 ID 去重之前拒绝非法值；返回失败不推进动作确认。数值沿用 advanced 的 `Decimal` 实例检查（现有 `isinstance` 契约），拒绝非 Decimal、非有限值、超过 80 位尾数、原始指数或非零调整后指数绝对值大于 100。没有将 private helper 的宽指数支持当作公共契约扩张。

helper 仅用于已校验的有限 equity、非负 MM 和不小于 1 的 buffer：equity 不大于 MM 可直接判否；正 equity 和零 MM 直接判真。其余先由调整后指数判断数量级，只在可能相交的两档内构造缩放尾数，用两操作数尾数位数之和作为独立 `Context` 精度进行精确乘积比较。它没有按原始巨大指数构造 `10 ** exponent` 或巨大 `Fraction`。持仓减量仍使用 `copy_abs()`，不会被调用方低精度舍入放宽。

main 极端指数测试被分为公共控制器拒绝和 private kernel 紧凑精确比较。新控制器回归保留 `_last_observed_at`，拒绝输入不推进已接纳时间，再以同一较晚时间的有效快照恢复。private kernel 测试通过不授予该指数的公共接纳能力。

## 本次独立合成验证

Python 3.12.14，在冻结源码和清洁独立工作树运行，命令前后 `git status --porcelain` 均为空：

| 命令或独立检查 | 本次首次结果 |
| --- | --- |
| `python -m unittest discover -s tests -p 'test_liquidation*.py' -v` | 14 tests，全部通过 |
| `python -m unittest discover -s tests -p 'test_decimal_context.py' -v` | 3 tests，全部通过 |
| seed 20261211：独立 `Fraction` 参考差分 | 2,050 个支持范围案例，全部一致 |
| 独立字符串/整数尾数比较，不展开极端指数 | 14 个紧凑极端指数案例，全部一致 |
| precision 1/2/7、上下舍入、窄指数、全部 traps 与预置 flags | 282 次 helper 检查，结果一致且 caller context 完整保留 |
| 公共接口尾数、原始/调整后指数、非有限/错误类型边界 | 15 个案例，接纳/阻断及已接纳时间均符合原契约 |

命令与日志散列见 [定向结果](../evidence/main-integration-e68175f-independent/targeted-results.json)，独立脚本见 [probe source](../evidence/main-integration-e68175f-independent/independent-liquidation-probe.py.txt)，结果与脚本散列见 [probe result](../evidence/main-integration-e68175f-independent/independent-liquidation-probe-result.json)。所有输入均为合成数据。未运行 full suite、真实 HTTP、数据库恢复、安装、跨版本 CI、长稳或性能实验，没有读取旧 actor、DB、PID 或 raw tar/wheel。

## 文档与链路边界

README 明确区分 v1 同步认证数据库、v2 managed writer、研究 Simulator/Store，以及本地无认证参考入口；独立清算控制器没有接入 `lab` 的 SQLite 清算。默认 PM/期权/反向/交割禁用、真实资金审批和持续容量门槛均保留。API framing/408 说明与未改动的 `Handler._body`、5 秒 socket 配置相符，仅作静态核对，没有发起鉴权探针。

ledger 文档按现有源码说明默认 38、显式 38–60 位上限、原生连续整数 sequence、独立 replay 与账户命令回放的区别；临时 `_trade` 过账不代表 SQLite COMMIT。预留簿使用完整独立 `Context(prec=80, rounding=ROUND_HALF_EVEN)`，原有状态写入顺序没有通用异常回滚保证；文档没有把 main 旧继承 context 缺口误当作本候选未实现。风险文档的 80 位、±100 指数和有限十进制说明与 advanced 输入契约相符。

本报告为窄范围 CODE 审阅。首个文档阻断须由新 source commit 关闭并另记复核；最终完整验证由集成组记录，本报告不授权部署、发布、合并或真实资金启用。
