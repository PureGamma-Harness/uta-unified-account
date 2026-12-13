# 独立内存保证金预留簿

[ReservationBook](../uta/reservations.py) 为一个账户维护调用方给定的容量、活动预占总额、版本及预留 ID。它不计算风险或检查行情时效；调用方先从一致且新鲜的风险快照计算容量。它使用一把进程内 `RLock`，没有数据库或外部订单接口。持久化模拟器使用 [自己的订单与 SQLite 事务](workflows.md)，未调用此预留簿。

## 预占、释放与容量

```mermaid
flowchart TD
    Input["reserve：校验 ID、金额和原生整数版本"] --> Lock["取得 RLock，进入参数完整的 Decimal 上下文"]
    Lock --> Existing{"预留 ID 已存在？"}
    Existing -->|是| Same{"金额与原记录相同？"}
    Same -->|是| Replay["返回当前预留状态<br/>已释放 ID 保持释放，版本不变"]
    Same -->|否| Conflict["IdempotencyConflict，状态不变"]
    Existing -->|否| Version{"预期版本等于当前版本？"}
    Version -->|否| Stale["VersionConflict，状态不变"]
    Version -->|是| Capacity{"金额不超过容量减活动预占？"}
    Capacity -->|否| Reject["InsufficientMargin，状态不变"]
    Capacity -->|是| Compute["计算候选活动总额<br/>尚不写条目或版本"]
    Capacity -->|算术异常| Numeric["抛出数值异常，状态不变"]
    Compute -->|算术异常| Numeric
    Compute -->|成功| Apply["写活动条目与已算总额<br/>版本加一，返回预留状态"]
```

依据：[ReservationBook.reserve / _check_version / _arithmetic_context](../uta/reservations.py)。图中金额与版本校验早于锁内幂等查找；锁保护所有公开方法的共享状态。容量减预占和候选总额都在写状态前计算。这里没有 SQLite 的 BEGIN、COMMIT 或持久化回执。

| 方法 | 当前行为 |
| --- | --- |
| `snapshot()` | 返回版本、容量、活动预占总额及可用容量；只读 |
| `reserve(id, amount, expected_version=...)` | 新 ID 须满足版本及余量；同 ID、同金额返回当前条目，预期版本可以过时；不同金额冲突 |
| `release(id, expected_version=...)` | 活动条目须满足版本，先计算减去该笔金额后的总额，再标记释放并递增版本；已释放条目重复释放不递增版本；未知 ID 拒绝 |
| `update_capacity(capacity, expected_version=...)` | 版本匹配后先构造下一版本的容量快照，计算成功才更新容量和版本；允许容量低于已有预占或为负，可用容量随之为负，新预占拒绝 |

金额必须为有限 `Decimal`，指数在 −18 到 18；非零值的调整后指数须小于 18。预占金额还须严格为正。版本须为非负的原生 `int`，布尔值不能代替版本。释放后保留 ID 和金额，重试不能重新打开原预留。版本和业务拒绝均不推进状态。

## Decimal 上下文与一致性

四个入口均在锁内使用 `_arithmetic_context()` 新建的上下文：精度 80、`ROUND_HALF_EVEN`、`Emin=-999999`、`Emax=999999`、`capitals=1`、`clamp=0`、初始标志清空，九种 Decimal 信号均启用陷阱。所有字段都显式给出，不从调用方当前上下文或可变的 `decimal.DefaultContext` 继承，也不改变它们的配置、陷阱或已有标志。受支持的金额及汇总运算在此范围内精确完成；80 位精度和指数范围是内部运算配置，不扩大原输入边界，`ROUND_HALF_EVEN` 也不是新增的资金舍入规则。

仅提高当前上下文的精度不能隔离指数和陷阱；只给 `Context` 指定精度及舍入方式，也会从 `DefaultContext` 继承其他字段。例如后者设置 `Emin=0`、`Emax=1` 并启用 `Subnormal` 陷阱时，旧实现会先写入 0.1 的活动条目，再在累计总额时抛错，留下总额 0、版本 0。恢复默认值后释放该条目，会得到总额 −0.1、可用容量 1.1。参数完整的独立上下文使这些受支持输入正常完成。

状态更新还有独立的失败边界：`reserve`、`release` 先算出候选总额，再写条目和总额；`update_capacity` 先构造返回快照，再写容量和版本，不再通过更新后的状态调用 `snapshot`。即使注入算术异常，条目、总额、容量和版本也保持原值。这是进程内数值异常的保证，不是任意资源故障或进程崩溃的事务承诺。

以下例子对应当前模块，可在仓库根目录运行：

```python
from decimal import Decimal as D, Subnormal, localcontext
from uta.reservations import ReservationBook

with localcontext() as context:
    context.Emin, context.Emax = 0, 1
    context.traps[Subnormal] = True
    book = ReservationBook(D("1"))
    book.reserve("order", D("0.1"), expected_version=0)
    snapshot = book.snapshot()
    print(snapshot.version, snapshot.reserved, snapshot.available)  # 1 0.1 0.9
    book.release("order", expected_version=1)
    snapshot = book.snapshot()
    print(snapshot.version, snapshot.reserved, snapshot.available)  # 2 0.0 1.0
```

回归见 [test_reservation_context.py](../tests/test_reservation_context.py)：两种舍入方向分别验证预占、释放、只读快照和容量更新，启用窄指数范围、clamp 及数值陷阱，保留已有标志；检查活动条目之和、版本、幂等重试，以及容量不足拒绝后的状态。[test_reservation_default_context.py](../tests/test_reservation_default_context.py) 另在当前上下文正常时修改默认上下文的全部字段、陷阱和标志，以两组设置覆盖四个入口，并在清理中恢复；向四个入口注入算术异常，检查失败后的完整状态不变。已有线程竞争和容量下降回归见 [test_reservations.py](../tests/test_reservations.py)。

## 使用边界

这是独立的单进程内存示例。重启丢失全部容量、版本和 ID；外部调用者仍须负责新鲜风险输入、订单接纳、成交与清算协同。线程锁和数值回归不证明跨进程原子性、持久化、外部幂等或崩溃恢复。有界 [预占模型](../formal/README.md) 另有固定容量和有限订单的假设，不包含 Decimal 上下文，不能代替上述运行时回归。
