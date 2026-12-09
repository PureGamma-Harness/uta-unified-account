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

`manifest.sqlite3` 保存固定的分片数、`sha256-mod-v1` 路由及 `ready` 标志。首次初始化先提交布局和 `ready=0`，再在另一笔 manifest 写事务内逐片初始化；全部成功后才将 `ready` 置为 1 并提交。中途退出可能留下未补齐的空分片，下一次初始化可继续完成。构造路径的差别如下：

| 构造路径 | 文件与表的创建规则 | 打开后的权限 |
| --- | --- | --- |
| 单库默认 `Store(path)`，也用于 `Simulator(..., shards=1)` | 默认 `create_if_missing=True`，以 `mode=rwc` 打开并执行 `CREATE TABLE IF NOT EXISTS` | 配置 FULL/WAL，允许业务写入；已有单库仍可能补建缺表 |
| `ready=0` 的首次分片初始化 | 允许创建缺失分片及业务表，全部成功后提交 `ready=1` | 各分片事务独立提交 |
| `ready=1` 的就绪分片或显式 `Store(..., create_if_missing=False)` | 仅以 `mode=rw` 打开已有文件，要求真实 main 表及必需列；跳过建表 | 探测通过后仍配置 FULL/WAL 并开启写事务，`False` 不表示只读 |

下图聚焦布局校验、路由提交之后的第二笔 manifest 事务：

```mermaid
flowchart TD
    Layout["布局校验与固定路由已提交"] --> Begin["manifest BEGIN IMMEDIATE"]
    Begin --> Ready{"ready=1？"}
    Ready -->|是| Exists{"既定分片文件全部存在？"}
    Exists -->|否| Fail["StoreError，拒绝构造成功<br/>关闭未提交的 manifest 事务"]
    Exists -->|是| Check["每片 Store，create_if_missing=False<br/>mode=rw / FULL / BEGIN 只读事务"]
    Check -->|打开失败| Fail
    Check --> Tables{"main 中两个必需对象<br/>均为 table？"}
    Tables -->|否：空库、缺表或视图| Fail
    Tables -->|是| Probe["SELECT ... LIMIT 0<br/>探测 main 两表必需列"]
    Probe -->|缺列或读取失败| Fail
    Probe -->|COMMIT 并关闭读连接| Open["同一片新连接 mode=rw / FULL / WAL<br/>BEGIN IMMEDIATE 后 COMMIT<br/>不建表"]
    Open -->|打开、设置或提交失败| Fail
    Open -->|成功| More{"仍有分片？"}
    More -->|是| Check
    More -->|否| Commit["COMMIT manifest 事务"]
    Ready -->|否| Initialize["逐片初始化，允许创建缺失文件<br/>SQLite mode=rwc"]
    Initialize -->|失败| Fail
    Initialize -->|全部成功| Mark["写入 ready=1"]
    Mark --> Commit
    Commit -->|成功| Done["返回分片存储"]
    Commit -->|失败| Fail
```

依据：[ShardedStore.__init__ / Store.__init__ / _transaction](../uta/store.py)。已就绪布局的存在性检查只是提前报告缺片；实际打开也使用 `mode=rw`，文件在检查后消失时 SQLite 报错，不会通过 `mode=rwc` 创建空库。每片先在同一只读事务内查询 `main.sqlite_master`，要求 `uta_accounts`、`uta_events` 的类型均为 `table`；两者通过后，再用 `SELECT ... LIMIT 0` 探测 `main.uta_accounts` 的 `account_id / version / snapshot` 和 `main.uta_events` 的七个必需列。探测连接也配置 `foreign_keys=ON`、`synchronous=FULL`，但不设置 WAL。读事务提交并关闭连接后，另开同一片的 `mode=rw` 连接，配置 FULL 和 WAL，再开启并提交写事务。空库、缺表列、同名视图或无关数据库在 WAL 设置之前拒绝，不补建业务表。

只检查投影列会接受同名视图，构造成功后才在首次写入时失败，因此对象类型须先于列探测。目录查询与列探测显式限定 `main`，TEMP 表不能替代业务表；名称比较保留 SQLite 对 ASCII 大小写不敏感的语义，合法的 `UTA_ACCOUNTS` / `UTA_EVENTS` 表仍可重开。

`Store(..., create_if_missing=False)` 要求已有文件、`main` 中的两张必需表及可读的必需列，跳过建表，但仍允许正常业务写入；默认 `True` 保留单库创建及 `ready=0` 首次初始化行为。表列齐全而没有账户的分片也可重开。结构探测不检查列类型、约束、索引、记录内容或文件身份，也不锁定外部文件替换；它不能检测所有损坏或恢复丢失记录。

manifest 锁串行化合作初始化者，各分片仍使用自己的 SQLite 事务，不构成跨文件原子事务。重开失败不会把 `ready=1` 改回零；较早打开的健康分片也不受跨文件回滚保证。程序不应通过重置布局掩盖丢失历史。文件删除及未完成初始化回归见 [test_store_reopen.py](../tests/test_store_reopen.py)；空文件、两表和十列缺失、无关数据库拒绝，以及恢复原记录后的幂等重试见 [test_store_schema.py](../tests/test_store_schema.py)；视图、TEMP 表遮蔽和真实表大小写兼容见 [test_store_view_schema.py](../tests/test_store_view_schema.py)。

`lab`、`scenario`、`replay` 都会先构造 `Simulator` 并打开存储。命令回放不写账户事件，不代表打开数据库的过程只读；启动结构探测也不证明账户历史完整。

怀疑文件或表丢失时，先停止相关写入并保留完整数据库文件集，在隔离副本上核对 schema、预期账户清单和已有命令回执。逐账户回放只比较该账户现存事件与快照；未提供预期清单的整体账户丢失不能靠回放发现。运行方式见 [本地运行与 API](simulator.md)，测试覆盖及缺口见 [验证范围](verification.md)。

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
