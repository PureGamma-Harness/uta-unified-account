# 内存双分录账本与模拟器分录

[uta/ledger.py](../uta/ledger.py) 的 `Ledger` 按资产分别检查分录平衡，使用整数最小单位保存余额、日记簿和事件 ID。它允许负余额，没有授信或保证金判断，也不写数据库。模拟器在成交中临时使用它校验分录，再由 [Store 账户事务](architecture.md) 保存状态与命令回执。

## 接口、金额与序号

| 接口 | 当前行为 |
| --- | --- |
| `Ledger(scales, unit_digits=38)` | 拷贝资产精度配置；每种资产的小数位数为原生整数 0–18，单位位数上限为原生整数 38–60 |
| `post(event_id, postings)` | 校验并提交一个内存事件；相同 ID 与规范分录重试返回原事件，不再次改变余额 |
| `balance(account, asset)` | 按资产精度返回精确 `Decimal`；已配置资产的未知账户返回零，未配置资产报 `LedgerError` |
| `journal()` | 返回已提交 `JournalEvent` 的元组；事件与分录使用 frozen dataclass |
| `Ledger.replay(scales, events)` | 新建默认 38 位账本，从序号 1 依次重新过账；当前没有 `unit_digits` 参数，限制见下文 |

`Posting(account, asset, amount)` 的金额必须是有限 `Decimal`，不能为零；每个事件至少包含两条分录。账户、资产配置名和事件 ID 须为非空白字符串。资产名由 `scales` 指定，独立账本不使用模拟器的三币产品限制。

金额先精确转换为资产的整数最小单位，超出资产小数位的非零余数直接拒绝，不进行舍入。输入尾数最多 `unit_digits` 位，原始十进制指数在 −38 到 38；单条分录与过账后余额的最小单位绝对值均须严格小于 `10 ** unit_digits`。金额转换和余额累加不依赖调用方的 Decimal 精度。

`JournalEvent(event_id, sequence, postings)` 的正常事件序号由 `post` 生成，从 1 开始，每次新事件递增一次。它与模拟器从 0 开始的账户版本、订单 ID、命令 ID 分别属于不同对象；不能互换。

## 过账、幂等与锁边界

```mermaid
flowchart TD
    Input["post：事件 ID 与 Posting 列表或元组"] --> Validate["逐条校验名称与金额，精确转整数单位<br/>检查资产精度和范围"]
    Validate -->|通过| Normalize["排序规范分录<br/>计算逐资产合计及逐账户变化"]
    Validate -->|拒绝| Reject
    Normalize --> Balanced{"每种资产合计均为零？"}
    Balanced -->|否| Reject["LedgerError，内存状态不变"]
    Balanced -->|是| Lock["取得 RLock"]
    Lock --> Existing{"事件 ID 已存在？"}
    Existing -->|是| Same{"规范分录与原事件相同？"}
    Same -->|是| Retry["返回原事件与原序号<br/>余额和日记簿不变"]
    Same -->|否| Reject
    Existing -->|否| Bounds{"候选余额均在单位范围内？"}
    Bounds -->|否| Reject
    Bounds -->|是| Event["构造序号为事件数加一的 JournalEvent"]
    Event --> Apply["更新余额、追加事件、记录 ID<br/>返回新事件，释放锁"]
```

依据：[Ledger._units / post](../uta/ledger.py)。图中名称、金额、逐资产平衡检查在查找已用 ID 之前完成，重试也须提供合法分录。已知校验失败发生在共享状态更新前；锁保证同一实例的并发提交和读取互相协调，不构成数据库提交或跨进程保证。

幂等比较的是排序后的 `(account, asset, integer_units)` 分录序列。输入顺序或等值金额的十进制写法可变化；重复条目保留，不能仅凭净额相同就认定两个请求相同。被拒绝的 ID 未被占用，可用于后续合法事件。每种资产独立平衡，不能用一笔 USD 借项与一笔 BTC 贷项相互抵消。

## 可运行示例

在仓库根目录执行下面的 Python 代码。此处 USDT 六位小数是独立账本的合成配置，不是模拟器产品配置或交易所结算规则。

```python
from decimal import Decimal as D
from uta.ledger import Ledger, Posting

ledger = Ledger({"USDT": 6})
postings = [Posting("external", "USDT", D("-12.500000")),
            Posting("customer", "USDT", D("12.500000"))]
first = ledger.post("deposit:1", postings)
assert ledger.post("deposit:1", postings[::-1]) == first
restored = Ledger.replay({"USDT": 6}, ledger.journal())
print(first.sequence, len(ledger.journal()))  # 1 1
print(restored.balance("customer", "USDT"))  # 12.500000
```

## 内存回放的当前限制

`replay` 接受 `JournalEvent` 序列，检查序号与预期值相等，并用 `post` 重新核对金额、逐资产平衡和 ID。缺号、乱序或重复 ID 报 `LedgerError`。资产精度仍须由调用方保留；事件本身不携带 `scales` 或原 `unit_digits` 配置，也不是已持久化的检查点。

| 当前 main 中的限制 | 可复算的触发条件与既有工作 |
| --- | --- |
| 回放固定使用默认 38 位上限 | `Ledger({"USD": 0}, unit_digits=60)` 可过账金额为正负 `1e38` 的平衡分录，但其日记簿交给当前 `replay` 会报精度错误。[PR #7](https://github.com/PureGamma-Harness/uta-unified-account/pull/7) 的显式回放精度参数仍待合并，不能作为当前 API 使用 |
| 序号检查使用值相等，未强制原生整数 | 第一条事件的 `sequence=True` 或 `1.0` 可因等于整数 1 而被接受，不能据此声称类型已校验。[PR #43](https://github.com/PureGamma-Harness/uta-unified-account/pull/43) 的原生整数守卫仍待合并；调用方应保留并校验真实整数序号 |

这些限制针对独立 `Ledger.replay`。模拟器的 [命令回放](workflows.md) 重算账户状态与命令回执，不调用该方法。

## 模拟器如何使用分录校验

[_trade](../uta/simulator.py) 在存在非零损益或费用分录时，新建 `Ledger({"USD": 18}, unit_digits=60)`，以事件 ID `trade` 过账一次，取出规范分录的 `account`、`asset`、`amount` 字段构成成交的 `journal` 数组。临时事件的 ID 与序号不写入这个数组；每次新实例都从序号 1 开始。没有损益及费用分录时数组为空。

临时账本不累计模拟账户的历史余额。模拟器先在内存状态转换中完成 FIFO、损益、费用和分录校验，随后由 [Store._apply / _transaction](../uta/store.py) 将账户快照和含成交分录的回执写入 SQLite/WAL。持久幂等由账户范围内的命令 ID、原预期版本和载荷实现；数据库或后续业务检查失败时，不会仅因临时 `Ledger.post` 已返回就留下已提交成交。

验证依据：[test_ledger.py](../tests/test_ledger.py) 覆盖逐资产平衡、精度、幂等、顺序及线程竞争；[test_simulator.py](../tests/test_simulator.py)、[test_store.py](../tests/test_store.py) 分别覆盖成交分录及账户事务。内存账本的成功过账不证明持久化、外部结算、授信、历史真实性或跨主机恢复。
