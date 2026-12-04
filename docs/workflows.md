# 账户、订单、清算与回放流程

本页描述 [持久化模拟器](../uta/simulator.py) 的当前行为。事务时序和分片原子性见 [架构](architecture.md)，输入、错误码与重试方式见 [API](simulator.md)，保证金公式见 [风险模型](risk-model.md)。图中的成交由本地命令模拟，不代表外部交易所执行。

## 经典账户导入

```mermaid
flowchart TD
    Source["spot / margin / futures 完整源快照"] --> Validate["build_shadow 校验字段、数值与时间"]
    Validate -->|不合法或超过时限| Reject["拒绝，不创建账户"]
    Validate --> Shadow["保留账户、来源版本、时间及规范化摘要"]
    Shadow --> Convert["convert_shadow 检查产品映射与冻结余额"]
    Convert -->|不支持的产品或非零 locked| Reject
    Convert --> Seed["按币种汇总 free<br/>借款加利息单独保留"]
    Seed --> Cost["构造 FIFO 初始批次与精确入场成本"]
    Cost --> Risk["校验模拟器数值范围并计算 PM"]
    Risk --> Create["Store.create 新账户"]
    Create -->|目标账户已存在| Conflict["409，不覆盖已有账户"]
    Create -->|成功提交| Done["版本 0 快照与创世审计事件"]
```

依据：[build_shadow](../uta/migration.py)、[convert_shadow](../uta/shadow_adapter.py)、[Simulator.import_classic](../uta/simulator.py)、[Store.create](../uta/store.py)。后续数值、PM 或数据库检查失败也不会创建部分账户。

导入接受的源快照年龄为 0–30 秒，未来时间不被接受；独立 `build_shadow` 的默认未来容差为 2 秒，但导入入口显式设为零。来源版本和摘要是溯源信息，不会把目标账户版本初始化为来源版本。

导入保留 `captured_at` 作为账户行情时间，但价格、折扣与合约参数来自模拟器配置，不是源快照采集的市场报价。非零冻结余额一律拒绝；零冻结也不能证明源账户没有挂单，因为源 schema 不含订单明细。目标账户的空订单簿只属于新模拟环境。该入口不执行资金迁移、持续同步或线上切换。

## 订单生命周期与成交

```mermaid
stateDiagram-v2
    [*] --> OPEN: place_order 通过检查并提交
    OPEN --> OPEN: 部分成交，更新剩余量与 FIFO
    OPEN --> FILLED: 剩余量归零
    OPEN --> CANCELED: cancel_order 或清算撤单
    FILLED --> [*]
    CANCELED --> [*]
```

下单只建立挂单和预占，不自动撮合。订单 ID 等于下单命令 ID；后续成交和撤单使用新的命令 ID，并引用这个订单 ID。`fill_order.quantity` 必须为正，方向继承挂单；成交不能超过剩余量，也不能突破买单最高限价或卖单最低限价。

成交先按 FIFO 处理平仓和可能的新开仓，精确保存有符号入场成本，再计入实现损益与手续费。每笔成交的 `journal` 中，`user_net_usd` 的变化为实现损益减费用，对手科目分别为 `simulated_clearing` 和 `fees`；没有损益和费用时可以没有分录。全部状态、剩余量、PM 和回执一起通过账户事务提交。终态订单快照只保留最近 100 条，已提交事件与命令回执不因该清理被删除。

`_trade` 的临时 `Ledger.post` 只校验一次非零分录；它返回后，账户事务仍须通过后续检查并成功 COMMIT。`JournalEvent.sequence` 与账户 `version` 不互换，内存账本也不代替 SQLite 历史。过账、事件 ID 重试及独立 `Ledger.replay` 的限制见 [内存账本与成交分录](ledger.md)。

依据：[_place / _fill / _trade / _transition](../uta/simulator.py)；验证见 [test_simulator.py](../tests/test_simulator.py)、[test_server.py](../tests/test_server.py)。

## 清算选择与有界推进

`_health` 先检查行情时间：行情在未来或年龄超过 5 分钟时为 `STALE`；否则权益非正为 `INSOLVENT`，正权益小于等于 MM 为 `BREACH`，其余为 `HEALTHY`。健康状态是每次计算的结果，没有单独持久化的清算阶段队列。

```mermaid
flowchart TD
    Start["liquidate，使用当前版本快照"] --> Fresh{"行情新鲜且不在未来？"}
    Fresh -->|否| Stale["拒绝，先刷新完整行情"]
    Fresh -->|是| Healthy{"HEALTHY？"}
    Healthy -->|是| Reject["拒绝，不需要清算"]
    Healthy -->|否| Orders{"存在 OPEN 订单？"}
    Orders -->|是| Cancel["撤销所有挂单，返回 liquidation_cancel"]
    Orders -->|否| Positions{"仍有合约仓位？"}
    Positions -->|否| Debt["拒绝，纯现金缺口需另行处置"]
    Positions -->|是| Candidates["逐仓试算半平和全平<br/>计入固定滑点与清算费"]
    Candidates --> Score["选择成交后权益减 MM 最大的候选"]
    Score --> Better{"优于清算前？"}
    Better -->|是| One["执行所选只减仓模拟成交"]
    Better -->|否| All["在同一模拟事务中关闭剩余组合"]
    One --> Commit["重新计算 PM，提交状态、成交与分录"]
    All --> Commit
    Cancel --> Commit
```

依据：[_health / _liquidate / _mark_and_liquidate](../uta/simulator.py)。半平数量向下对齐 0.000001；清算成交以标记价加 0.5% 不利滑点，费率为 0.2%。单次 `liquidate` 提交一次撤单动作或一次减仓动作，之后调用方需读取新状态，必要时继续发命令。它不等待外部撤单确认。

`mark_and_liquidate` 先更新完整报价，再在同一次账户事务内推进最多 8 个动作。达到健康状态，或没有仓位和挂单时停止；仍有待处理敞口则回执标记 `liquidation_pending`，下一命令从新版本继续。这里的 8 次是内部动作预算，不是 8 次独立提交。

平仓后仍可能欠账：负现金增加 USD 显式负债，账户可保持 `INSOLVENT`。因此 `liquidation_pending=false` 表示当前没有待推进的持仓或挂单，或账户已经健康，不表示债务已消除。测试情景刻意保留欠账，未包含保险基金或 ADL。

## 审计回放与恢复核对

```mermaid
sequenceDiagram
    participant C as 调用方
    participant R as Simulator.verify_replay
    participant D as Store
    participant DB as SQLite WAL
    participant W as 另一命令连接
    participant T as _transition
    C->>R: account_id
    R->>D: read_for_replay(account_id)
    D->>DB: BEGIN 读事务
    Note over D,R: 任一 JSON 解码失败即关闭连接并抛 StoreError<br/>HTTP 映射为 503，不进入重算
    D->>DB: SELECT 账户快照与版本 V
    DB-->>D: 快照 V，建立本次读取视图
    D->>D: _decode 快照，校验字段唯一与有限数
    opt 另一连接在读取期间提交新命令
        W->>DB: BEGIN IMMEDIATE，写快照与事件 V+1
        W->>DB: COMMIT
    end
    D->>DB: SELECT 同一账户全部事件，按 version 排序
    DB-->>D: 同一读取视图的创世事件与历史
    D->>D: _decode 每条命令与回执，执行同一校验
    D->>DB: COMMIT 读事务并关闭连接
    D-->>R: 已捕获的快照 V 与事件
    R->>R: 校验版本 0 创世事件、命令形状与回执
    break 创世记录缺失或不符合约定
        R-->>C: SimulatorError，拒绝本次回放
    end
    loop 每个后续事件
        R->>R: 检查 expected_version 与连续版本
        R->>R: _prepare 校验 ID、命令类型、字段与版本范围
        break 命令信封不合法
            R-->>C: SimulatorError，拒绝本次回放
        end
        R->>R: 校验 evaluated_at 可解析且带时区
        break 时间缺失、类型错误、非法或无时区
            R-->>C: SimulatorError，带事件版本，HTTP 400
        end
        R->>T: 已校验 command_id、command、记录的 evaluated_at
        T-->>R: 重算状态与回执
        R->>R: 按存储 JSON 编码比较回执的值与类型
        break 回执不一致
            R-->>C: SimulatorError，拒绝本次回放
        end
    end
    R->>R: 按存储 JSON 编码比较回放状态与捕获快照 V
    R-->>C: account_id、version=V、events_verified 或错误
```

回放在同一只读事务内获取快照与事件，关闭事务后先校验创世记录，再使用命令原来的决策时间重算，避免重启后把历史行情误判为过期。读取期间另一连接可以提交新版本，本轮仍核对捕获的版本 V；后续提交在下一次回放中核对。返回成功不表示账户在响应时仍停留于 V，也不会重新下单或写事件。

读取中的 [_decode](../uta/store.py) 先拒绝重复字段和非有限数，嵌套对象及数组内的对象也受检查。失败会关闭读事务并抛出 `StoreError`，不会把重复字段的最后一个值当作原始记录继续核对。该检查也用于普通账户/事件读取和幂等旧回执读取；错误映射与合成记录回归见 [API](simulator.md)、[test_store_json.py](../tests/test_store_json.py)。

每个后续命令在重算前复用 [Simulator._prepare](../uta/simulator.py) 的提交校验。未知类型、非字符串类型、多余字段和无效命令 ID 都会拒绝；即使它们携带有效成交字段，也不能直接进入 `_transition` 的成交分支。回放仅使用校验后的 ID 与命令，不执行该方法返回的实时钟闭包。单库与四分片的拒绝、无写入检查，以及实时时钟已推进一天但历史回放仍成功的对照见 [test_replay_commands.py](../tests/test_replay_commands.py)。

时间检查也在读事务关闭后、调用 `_transition` 前进行：后续回执必须含可由 `datetime.fromisoformat` 解析的带时区字符串 `evaluated_at`。缺失、非字符串、非法日期或无时区时报 `recorded evaluation time is invalid at version N`（`SimulatorError`，HTTP 400）。它不回退到当前时间、不补时区、不改写账户或事件。保留原时区偏移和小数秒的正常记录仍可回放及幂等重试；故障注入与正常对照见 [test_replay_time.py](../tests/test_replay_time.py)。

创世检查对应 [Store.create](../uta/store.py) 写入的记录约定，普通建户和经典导入均适用：

| 检查 | 不符合时的 `SimulatorError` |
| --- | --- |
| 历史非空且首条事件版本为 0 | `account creation event is missing` |
| `command_id`、`expected_version` 均为 NULL；命令恰含 `type=create` 和 `state` 对象，状态版本为整数 0 | `account creation event is invalid` |
| 回执恰为 `{"version":0}` 且版本为整数，不能用 `false` 或 `0.0` 替代 | `receipt differs at version 0` |

上述错误不会自动补写创世记录或重置快照。经典来源的 `source.version` 可以是其他值，它与目标模拟账户从 0 开始的版本分别保留。

后续事件版本不连续、重算回执不同或最终状态与所捕获快照不同，仍按现有检查拒绝。版本比较使用这次成对读取的数据，不再把正常并发提交造成的新快照当作历史不一致。单库与四分片的确定性并发回归、三类不一致注入见 [test_simulator.py](../tests/test_simulator.py)。

回执与最终快照按 [_encode](../uta/store.py) 的规范 JSON 比较，对象键顺序和空白变化可接受，布尔、整数和浮点数保留区别。例如把已存回执的版本 `1` 改为 `true`、把 `liquidation_pending=false` 改为 `0`，或把已撤订单的 `closed_version=2` 改为 `2.0`，都会拒绝核对。测试直接修改合成数据库记录，见 [test_replay_json_types.py](../tests/test_replay_json_types.py)；拒绝或成功回放均不改写这些记录。

核对范围是当前模型、参数与已记录命令、回执、快照之间的一致性；它不认证外部行情或外部会计事实，不保证任意历史模型兼容。一次读取包含该账户全部事件，分片模式只读取该账户所属数据库，未提供跨账户或跨分片一致快照。

下面的第二条命令使用保留下来的数据库、账户和相同分片数。实现见 [Simulator.verify_replay](../uta/simulator.py)、[Store.read_for_replay / _events / _transaction](../uta/store.py)。

```bash
python -m uta scenario --db exercise.sqlite3 --account shock-demo --shards 4
python -m uta replay --db exercise.sqlite3 --account shock-demo --shards 4
```

情景会创建新账户；同名账户已存在时不会覆盖，需选择新账户 ID。纯内存 `LiquidationController` 的动作确认和 1.10 倍恢复缓冲不属于上述流程，其决策流程、确认时序与精确边界见 [独立清算控制器](liquidation-controller.md)。
