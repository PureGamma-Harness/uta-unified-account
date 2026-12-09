# UTA 事务与分片架构

当前主链路是单机持久化交易模拟器。经典账户导入建立版本 0 的创世状态；后续余额、仓位、订单和行情的变更都通过带版本的账户命令提交。旧版固定费率 API、内存清算控制器和独立预留簿仍可单独运行，不能把它们的行为直接套用到模拟器。

## 模块与调用边界

```mermaid
flowchart TD
    Browser["dashboard.html 本地交易台"] --> HTTP["server.py HTTP 校验与并发准入"]
    CLI["__main__.py scenario / replay"] --> Sim["simulator.py 账户状态转换"]
    HTTP --> Sim
    Classic["经典账户快照"] --> Shadow["migration.py build_shadow"]
    Shadow --> Adapter["shadow_adapter.py convert_shadow"]
    Adapter --> Seed["Simulator.import_classic 创世状态"]
    Seed --> Store["store.py Store / ShardedStore"]
    Sim --> PM["portfolio.py 六场景 PM 与预占上界"]
    PM --> Base["risk.py 精确权益与保证金底线"]
    Sim --> Ledger["ledger.py 校验成交双分录"]
    Sim --> Store
    Store --> DB["单库或账户分片 SQLite WAL"]
    DB --> Accounts["uta_accounts 当前快照与版本"]
    DB --> Events["uta_events 创世事件、命令与回执"]
```

`import_classic` 先校验与转换，再调用 `Store.create`；图中的导入路径不执行持续同步。`_trade` 为非零分录创建临时 `Ledger`，只取规范分录随命令回执保存为事件 JSON，没有独立的持久化总账表。临时账本事件的 ID 与序号不写入成交 `journal` 数组，也不承担账户命令幂等。内存过账流程、接口和当前回放限制见 [账本说明](ledger.md)。账户读回与命令回放仍通过 `Simulator` 和存储层进行。

| 模块 | 当前职责 | 源码入口 |
| --- | --- | --- |
| HTTP 与交易台 | 本机监听、请求形状、同源校验、64 KiB 请求体与并发上限 | [server.py](../uta/server.py)、[dashboard.html](../uta/dashboard.html) |
| 经典账户导入 | 完整字段与时间校验，保留来源摘要，拒绝不支持的产品及非零冻结余额 | [migration.py](../uta/migration.py)、[shadow_adapter.py](../uta/shadow_adapter.py) |
| 账户命令 | 下单、FIFO 成交、行情更新、撤单、模拟清算与回放 | [Simulator._transition](../uta/simulator.py) |
| 组合风险 | 六场景联合重估、IM/MM 底线与订单 IM 变化上界 | [portfolio.py](../uta/portfolio.py)、[risk.py](../uta/risk.py) |
| 分录校验 | 每种资产分别平衡，成交损益和费用生成对手科目 | [Ledger.post](../uta/ledger.py)、[模拟成交](../uta/simulator.py) |
| 事务与路由 | 账户版本、快照与回执原子提交；按账户固定路由 | [Store._apply / ShardedStore](../uta/store.py) |
| 回放读取与核对 | 同一读事务捕获单账户快照和有序历史；关闭事务后校验创世记录及后续命令信封，再重算状态 | [Store.read_for_replay](../uta/store.py)、[Simulator.verify_replay / _prepare](../uta/simulator.py) |

## 单条命令的事务时序

下图以 HTTP 下单为例。成交命令在相同事务位置调用 `_trade`，校验 FIFO 成本和分录。它们都不在事务内调用外部交易所。

```mermaid
sequenceDiagram
    participant C as 调用方
    participant H as HTTP Handler
    participant S as Simulator
    participant T as Store
    participant D as SQLite
    C->>H: command_id + expected_version + command
    H->>S: execute / _prepare 校验命令信封
    S->>T: apply 账户命令
    T->>D: BEGIN IMMEDIATE
    T->>D: 读取账户及同 ID 的历史回执
    alt 同 ID、原版本、规范化载荷均匹配
        D-->>T: 已提交的回执
        T->>D: COMMIT
        T-->>H: 原回执，不执行状态转换
        H-->>C: 200，原 version
    else ID 载荷冲突或新命令版本不匹配
        T->>D: 回滚未提交事务
        T-->>H: StoreConflict
        H-->>C: 409，读取新状态后评估
    else 新命令且账户版本匹配
        T->>S: _transition 独立快照
        S->>S: PM、健康状态、预占检查
        alt 业务检查通过
            S-->>T: 新状态与回执
            T->>D: 更新快照并写命令事件，version + 1
            T->>D: COMMIT
            T-->>H: 已持久提交的回执
            H-->>C: 200，新 version
        else 业务检查拒绝
            S-->>T: SimulatorError
            T->>D: 回滚未提交事务
            T-->>H: 拒绝结果
            H-->>C: 400，版本不变
        end
    end
```

实现依据：[Simulator.execute / _prepare / _transition](../uta/simulator.py)，[Store.apply / _apply / _transaction](../uta/store.py)，[HTTP 错误映射](../uta/server.py)。数据库异常会使本次事务失败，HTTP 返回 503；响应丢失时不能据此判断命令未提交，须用原请求重试。已提交回执的查找先于当前版本比较，所以旧命令可在账户版本继续推进后恢复原结果。业务拒绝不写入成功事件。

## 批量提交与账户分片

`Simulator` 在 `shards=1` 时使用单个 `Store`；`shards=2..64` 时使用 `ShardedStore`。路由为 `int(SHA256(account_id), 16) % shards`，记录在分片目录的 `manifest.sqlite3` 中。分片数和路由在首次创建后固定；重开必须提供相同配置，不支持在线重新分片。

```mermaid
flowchart TD
    Batch["批量命令，保留原输入位置"] --> Prepare["逐项校验信封与账户路由"]
    Prepare --> Group["按账户所属分片分组"]
    Group --> Begin["每组 BEGIN IMMEDIATE"]
    Begin --> Save["每条命令建立 SAVEPOINT"]
    Save --> Apply["幂等、版本检查与状态转换"]
    Apply -->|成功| Write["暂存快照和回执"]
    Apply -->|已知业务拒绝| Undo["ROLLBACK TO SAVEPOINT"]
    Write --> Release["释放 SAVEPOINT，处理组内下一条"]
    Undo --> Release
    Release -->|仍有命令| Save
    Release -->|全部处理完| Commit["一次 COMMIT 后返回该组结果"]
    Begin -->|SQLite 事务失败| Fail["该分片组整体失败"]
    Commit --> Merge["按原输入位置合并逐项回执"]
    Fail --> Merge
```

图中 SQLite 失败分支代表整个分片事务期间的数据库错误，包括提交失败。单库或同一分片内按输入顺序处理；分片组可并行提交，最多使用 8 个组工作线程。一个分片失败不会回滚其他分片，批量接口没有跨分片的全局原子性。实现与故障测试分别见 [Store.apply_many / ShardedStore.apply_many](../uta/store.py)、[test_store.py](../tests/test_store.py)。

## 分片创建与重开

`Store` 构造器同时用于新建和重开；`lab`、`scenario`、`replay` 都会先构造 `Simulator` 并打开存储。命令回放不写账户事件，不代表打开数据库的过程只读。

| 入口或阶段 | 当前行为 | 能确认的范围 |
| --- | --- | --- |
| 单库 `Store(path)`，也用于 `Simulator(..., shards=1)` | 以 `mode=rwc` 打开，配置 FULL/WAL，再执行两条 `CREATE TABLE IF NOT EXISTS` | 允许创建缺失文件或补建缺表；构造成功不证明原有历史完整 |
| 分片 manifest 布局 | 先提交固定分片数、`sha256-mod-v1` 路由及 `ready=0`；后续事务逐片打开，全部成功后置 `ready=1` | `ready` 是初始化完成标志，不是数据完整性证明 |
| 已就绪布局重开 | 先检查既定分片路径均为文件，再逐片调用同一个 `Store(path)` 构造器 | 检查时缺片会拒绝；已有空文件或缺表仍可能被初始化。存在性检查与实际打开分离，检查后消失的文件也可能被重新创建 |
| 已有同名对象 | `IF NOT EXISTS` 不主动核验两对象是否为真实表，也不探测全部必需列 | 同名视图或缺列不能保证在启动时拒绝，后续读写可能失败 |
| 构造完成后的 `read / apply / events` 等普通操作 | 另开连接，使用 `mode=rw` | 此时缺失数据库会报错，不会由普通操作创建替代文件；该保护不等于构造器的重开行为 |

依据：[_transaction / Store.__init__ / ShardedStore.__init__](../uta/store.py)。manifest 与每个分片分别提交事务；某片初始化失败时，manifest 的回滚不会撤销较早分片已经提交的 schema 或 WAL 设置。重开检查不核对文件身份、完整约束或历史记录，也不恢复丢失数据。更严格的就绪分片表、列与打开方式检查在 [PR #70](https://github.com/PureGamma-Harness/uta-unified-account/pull/70) 中待合并，本节没有将该 PR 的行为视为默认分支已实现。

怀疑文件或表丢失时，先停止相关写入并保留完整数据库文件集，在隔离副本上核对 schema、预期账户清单和已有命令回执。逐账户回放只比较该账户现存事件与快照；未提供预期清单的整体账户丢失不能靠回放发现。运行方式见 [本地运行与 API](simulator.md)，测试覆盖及缺口见 [验证范围](verification.md)。

## 持久化 JSON 与回放读事务

存储层 [_decode](../uta/store.py) 读取快照、命令和回执时要求根值为对象，所有嵌套对象的字段唯一，数值有限。转义后相同的键也算重复；不同对象各自使用同名键不冲突。拒绝 `NaN`、`Infinity`、`-Infinity`，以及 `1e400` 这类解析后溢出为无穷的数值。有限浮点数、整数、布尔值和字符串仍保留各自类型，字符串 `"NaN"` 可正常保存。

检查覆盖账户读取、事件读取、回放捕获、新命令读取快照及幂等重试读取旧回执。非法记录抛出 `StoreError`，由现有 HTTP 映射返回 503；事务关闭后不补写或修复记录。单库与四分片的合成记录注入、无写入检查及正常值对照见 [test_store_json.py](../tests/test_store_json.py)。

`Store.read_for_replay(account_id)` 用同一连接的 `BEGIN` 读事务取得账户快照，再读取全部按版本排序的事件。WAL 中的读取视图由首次账户查询建立：另一连接随后提交新命令，已捕获的快照与历史仍属于同一视图。返回这对数据前，读事务已提交并关闭连接；`Simulator.verify_replay` 的状态重算和比较在事务外完成，时序见 [审计回放](workflows.md)。

回放必须从版本 0 开始；建户事件的命令标识和预期版本应为空，命令只能包含 `type=create` 与版本为整数 0 的状态对象，回执必须恰为 `{"version":0}` 且版本为整数。创世记录缺失或不符合这些约定会先行拒绝，不计入成功核对的事件数。它核对记录的一致性，不认证初始资产与行情来源。

后续事件先检查版本连续，再复用正常提交的 `Simulator._prepare` 校验账户和命令 ID、已知字符串命令类型、精确字段集合及预期版本范围。随后要求回执的 `evaluated_at` 是 `datetime.fromisoformat` 可解析且带时区的字符串；缺失、非字符串、非法日期及无时区时间抛出带事件版本的 `SimulatorError`，HTTP 返回 400。这些语义检查在读事务关闭后完成，不改写记录；存储 JSON 解码错误仍按前述 503 处理。

校验完成后直接调用 `_transition(..., now=recorded)`，不调用 `_prepare` 返回的实时钟转换闭包，也不调用存储写入接口；历史行情按原 `evaluated_at` 判断时效。回放不以当前时间替代坏值，不给无时区记录补 UTC；正常记录的时区偏移和小数秒保留。单库、四分片、HTTP 错误映射与原始 SQL 行不变的回归见 [test_replay_time.py](../tests/test_replay_time.py)。

后续重算回执和最终快照使用存储层 [_encode](../uta/store.py) 的同一套 JSON 编码后比较。对象键顺序和空白不影响结果；布尔值、整数与浮点数的差异会保留，例如 `true`、`1`、`1.0` 各不相同。金额字符串逐字比较，数组保持原顺序。编码与比较在读事务关闭后进行，只影响回放核对。

`ShardedStore.read_for_replay` 将整个读取交给账户所属的同一 `Store`；这里没有跨分片一致快照。结果中的 `version` 是所核对的捕获版本，返回时账户可能已推进。独立调用 `view` 与 `events` 仍是两次读取，不提供上述成对读取语义。

## 独立示例与生产化边界

| 路径 | 状态与职责 |
| --- | --- |
| `lab`、`scenario`、`replay` | SQLite 持久化模拟主链路，使用六场景 PM |
| `serve` / `uta.api` | 固定费率无状态计算，未接入账户事务 |
| [`Ledger`](ledger.md) | 独立内存逐资产账本；模拟器只临时调用 `post` 校验成交分录，持久回执由 `Store` 提交 |
| [`LiquidationController`](liquidation-controller.md) | 内存动作提议与确认，严格校验完整性和确认布尔标志；默认恢复缓冲为 1.10 倍 MM，精确比较恢复阈值和减仓上限，不负责模拟器清算成交 |
| `ReservationBook` | 单进程独立预留簿，未用于持久化模拟器的下单路径；Decimal 算术异常可能留下部分更新，见 [异常边界](verification.md#独立预留簿的异常与验证边界) |
| `ShadowMigrationStore` | 只读镜像的独立内存版本与幂等示例，不是持续导入服务 |

主链路的导入、清算和审计回放见 [关键业务流程](workflows.md)；输入与重试见 [本地运行与 API](simulator.md)。系统没有真实撮合、资金转移、外部行情认证、多副本共识或跨主机故障恢复。扩容仍需账户写入所有权、热账户与清算队列、行情版本扇出、分片迁移和端到端持续负载验收；当前证据见 [性能测试](performance.md) 与 [验证范围](verification.md)。
