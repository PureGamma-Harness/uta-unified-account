# 验证、可复算案例与证据边界

## 持久化模拟系统

运行 `python -m uta scenario --shards 4` 可验证开仓、撤单、持久化清算成交、残余债务与重开数据库重放。集成测试覆盖并发订单的版本冲突、限价和过期检查、FIFO 部分成交和反向开仓、同币种资产与负债导入、批量保存点、命令重试及 HTTP 退避。

`tests/test_portfolio.py` 检验压力损失独立手算、组合对冲、结算币不变性，并测试 240 组仓位变化是否遵守 IM 上界。已完成的性能测量及其负载限制见 [性能测试](performance.md)。

| 主链路性质 | 可检查的证据 | 证据边界 |
| --- | --- | --- |
| 六场景抵押品、负债、持仓联合重估及 IM/MM 底线 | [test_portfolio.py](../tests/test_portfolio.py)，[PM 手算](risk-model.md) | 项目自定义场景；没有外部交易所结果校准 |
| 经典账户导入、总资产与借款分别保留、冻结余额拒绝 | [test_shadow_adapter.py](../tests/test_shadow_adapter.py)、[test_simulator.py](../tests/test_simulator.py) | 导入是新模拟账户创世，不证明来源接口构成原子快照 |
| 独立连接争抢相同账户版本，审计失败时状态回滚 | [test_store.py](../tests/test_store.py) | 本地 SQLite 并发与故障注入；未覆盖断电或跨主机共识 |
| FIFO 部分成交、反向开仓、撤单和清算分录 | [test_simulator.py](../tests/test_simulator.py) | 人工注入成交与固定滑点，未接入真实撮合 |
| 重开数据库后的命令幂等、记录时间回放和同一事务读取的快照比较 | [test_store.py](../tests/test_store.py)、[test_simulator.py](../tests/test_simulator.py) | 核对捕获版本与当前模型、命令历史的一致性；不认证外部会计事实 |
| 回放读取期间另一连接提交新版本，单库与四分片仍核对一致前缀 | `test_replay_verifies_its_captured_version_during_another_commit`，见同一测试文件 | 首次账户查询后注入另一真实连接的成功 COMMIT；本轮核对版本 1，下一轮核对版本 2，无时间等待或碰运气的调度 |
| 捕获历史中的跳号、回执差异与快照差异仍被拒绝 | `test_replay_rejects_inconsistent_captured_data`，见同一测试文件 | 对单库与四分片各注入三类不一致；不涵盖所有数据库损坏或存储故障 |
| 创世事件缺失、元数据或回执不符时拒绝回放，布尔或浮点零不能代替版本整数零 | [test_simulator.py](../tests/test_simulator.py) 的三项 `account_creation` 回归、[test_replay_genesis.py](../tests/test_replay_genesis.py) | 单库与四分片均注入持久化记录差异；覆盖仍有后续命令但缺失创世事件，以及正常建户和经典导入的版本 0、1 回放与无写入检查；不认证初始资金或外部报价 |
| 后续回执及嵌套快照保留 JSON 类型，字段顺序和空白变化仍可通过 | [test_replay_json_types.py](../tests/test_replay_json_types.py) | 单库与四分片共注入 8 个回执类型差异、2 个嵌套 `closed_version` 差异；正常格式变化核对版本 1、2 个事件，比较回放前后的原始 SQL 行以确认没有改写 |
| 后续历史命令须通过正常提交的信封校验，继续使用记录时间回放 | [test_replay_commands.py](../tests/test_replay_commands.py) | 单库与四分片共注入 18 个无效命令类型、字段或 ID，逐项确认正常提交和回放均拒绝；实时时钟推进一天后，合法历史仍核对版本 2、3 个事件。比较原始 SQL 行确认拒绝和成功均不改写；不是对任意损坏记录的完整检测保证 |
| 后续回执时间须可解析且带时区，损坏时间按可预期错误拒绝 | [test_replay_time.py](../tests/test_replay_time.py) | 单库与四分片共 24 个缺失、类型、日期或无时区异常用例，8 个 HTTP 用例核对 400；6 个正常偏移/小数秒对照核对版本 1、2 个事件。比较原始 SQL 行，并禁止调用实时钟；恢复原记录后回放与幂等重试仍成功。不修复历史，不涵盖任意时间或历史模型损坏 |
| 读取持久记录先拒绝重复 JSON 字段与非有限数，不返回歧义回执或误报回放成功 | [test_store_json.py](../tests/test_store_json.py) | 单库与四分片共注入 16 个快照、14 个回执异常及 8 个重复字段回放用例，另有 4 个 HTTP 用例核对 503；包含嵌套、转义同名键、非有限字面量与浮点溢出。原始 SQL 行无改写；正常有限值、字符串和不同对象内的同名键保留，不构成任意损坏检测保证 |
| 分片路由固定、检查时缺失的就绪分片拒绝、组提交保存点与分片独立失败 | [test_store.py](../tests/test_store.py) 的 `ShardedStoreTests` | 缺片测试删除整个文件；未覆盖现有空文件、缺表列、同名视图或检查后删除。无跨分片原子事务或在线重新分片 |
| HTTP 信封、同源校验、批量逐项回执与过载退避 | [test_server.py](../tests/test_server.py) | 本机 HTTP 测试，不证明互联网服务鉴权或持续容量 |

## 本地与 CI 验证路径

在仓库根目录依次运行：

```bash
python -m unittest discover -s tests -v
python -m uta demo
python -m uta scenario --shards 4
python formal/explore_reservation.py
```

当前 [CI 工作流](../.github/workflows/ci.yml) 在 Python 3.10、3.11、3.12 的独立作业中执行相同的四个检查，任一步失败会阻止该作业继续：

```mermaid
flowchart LR
    Matrix["Python 3.10 / 3.11 / 3.12 各自运行"] --> Tests["unittest 测试"]
    Tests --> Demo["固定费率 demo"]
    Demo --> Scenario["4 分片情景、重开与回放"]
    Scenario --> Model["Python 有界预占枚举"]
```

本地单一 Python 版本通过，不等于整个 CI 矩阵已通过。`scenario` 未指定数据库时使用临时目录并清理；要保存并再次回放，使用 [流程文档](workflows.md) 中带 `--db` 的命令。Python 枚举器与 TLA+ TLC 是不同工具；当前 CI 没有执行 TLC，范围见 [形式化模型说明](../formal/README.md)。

## 验证问题和证据

下表描述基础模块中可重复运行的测试范围，不能证明交易所真实规则、市场数据正确性或生产安全。运行 `python -m unittest discover -s tests -v` 获得当次结果；在 CI 中查看具体提交的运行记录。不同模块的测试不等于端到端系统验收。

| 性质或问题 | 证据 | 当前边界 |
| --- | --- | --- |
| 正资产折扣、负余额、线性合约损益与固定费率保证金 | `tests/test_risk.py` 和下方手算 | 简化模型；输入新鲜度由调用方负责，暂无交易所实盘对账 |
| 固定案例与订单结果的差分计算 | `tests/test_reference_validation.py` 中黄金案例及固定随机种子的 500 组样例，参考计算使用有理数 | 参考实现和主实现基于同一项目假设；结果一致不能证明模型等同交易所规则 |
| 输入缺失、不合法值 | 风险、镜像、API 测试 | 不代表所有源头故障均已检测 |
| 镜像版本、重试、数据字段完整性 | `tests/test_migration.py` | 不保证不同来源接口构成原子快照，本行验证独立镜像。另见模拟器导入及 PM 集成验证 |
| 清算撤单、再评估、动作确认、过期快照 | [test_liquidation.py](../tests/test_liquidation.py)、[控制器流程](liquidation-controller.md) | 内存状态机；无实际执行、成交、重启恢复和跨进程幂等 |
| 独立控制器精确恢复阈值、减仓上限与 Decimal 上下文隔离 | 同一文件的 `test_recovery_threshold_uses_exact_product`、`test_reduction_uses_exact_absolute_position_size`、`test_recovery_comparison_preserves_caller_context`、`test_recovery_threshold_below_context_exponent_range` | 覆盖低精度、严格相等边界、不同舍入方向、窄指数范围、陷阱与标志保留，以及紧凑表示的极小指数；不证明上游风险计算、持久化清算或真实执行正确 |
| 独立控制器完整性与确认标志必须为原生布尔值 | [test_liquidation_flags.py](../tests/test_liquidation_flags.py) | 14 种非布尔值覆盖健康/待确认快照、撤单/减仓确认及已确认 ID 重试；验证拒绝后待确认动作、时间记录与阶段不被误推进，并检查合法 `False` 重试和 `True` 确认。仅覆盖内存控制器，不证明外部动作成功或持久化模拟器链路正确 |
| 每个资产的分录平衡、幂等与按序重放 | [test_ledger.py](../tests/test_ledger.py)、[账本接口与边界](ledger.md) | 内存账本允许负余额；当前独立回放固定默认 38 位上限，序号只按值比较，相关修复分别在 #7、#43 待审。不提供真实结算、授信或持久化证明 |
| 独立预留簿并发、版本与释放幂等 | [test_reservations.py](../tests/test_reservations.py) | 覆盖线程竞争、容量下降和低精度等情景；不验证跨进程、数据库隔离或交易网关原子性，Decimal 算术异常见 [预留簿边界](#独立预留簿的异常与验证边界) |
| API 示例和错误输入 | `tests/test_api.py` | 仅本机无认证演示；不是生产 API |

尚未取得的证据包括真实交易所逐字段对账、第三方独立审计、真实行情历史回放、连续端到端压力验收、业务参数校准、进程崩溃/断电与跨主机故障恢复、形式化证明覆盖真实实现及监管适用性审查。现有有界模型只覆盖 [公开的假设与状态空间](../formal/README.md)，不能把规格文件存在、Python 枚举通过或数据库重开成功描述为这些目标已完成。

## 可人工复算的基准

此例对应 `test_collateral_liability_unrealized_pnl_and_margins`，所有数值均为合成示例，不对应任何交易所参数。报告单位为 USD，合约乘数假设为 1。

输入：持有 1 BTC，价格 100 USD，抵押系数 0.8；USD 净余额 -10；BTC 线性永续多头 2，开仓价 80，标记价 100；初始保证金率 10%，维持保证金率 5%；现有订单占用 3。

| 计算 | 算式 | 结果（USD） |
| --- | --- | ---: |
| 折扣后 BTC 资产 | 1 × 100 × 0.8 | 80 |
| USD 负余额 | -10 × 1 | -10 |
| 未实现损益 | 2 × (100 − 80) | 40 |
| 折扣后权益 | 80 − 10 + 40 | 110 |
| 初始保证金 | 2 × 100 × 10% | 20 |
| 维持保证金 | 2 × 100 × 5% | 10 |
| 可用保证金 | 110 − 20 − 3 | 87 |
| 示例保证金比率 | 110 ÷ 10 | 11 |

该比率不是任何交易所的 UniMMR 或其相反数。模型支持分别输入同币种资产和负债，但借款利息须由调用方作为负债输入；它不自动产生利息、资金费或现金流变动。

## 主链路与独立示例的失效场景

| 失效场景 | 当前处理或缺口 |
| --- | --- |
| 价格缺失、非法数值 | 风险函数拒绝缺失配置和非法数值；模拟器行情更新要求完整产品集合。纯计算函数不检查时效，所有路径均不认证外部价格来源。 |
| 镜像采集并非原子 | 源适配器负责提供一致快照；跨接口数据一致性未经保证。 |
| 清算数据过期或时间倒退 | 持久化模拟器拒绝过期下单、成交及单独清算，允许撤单或刷新报价；独立控制器还有自己的完整性与严格更新检查。 |
| 并发订单 | 主链路的版本、PM、预占和接单在同一 SQLite 写事务内；独立 `ReservationBook` 仅提供进程内锁，`check_order` 本身无原子接单能力。 |
| 服务重启、网络分区或多副本 | 主链路保存快照、命令和清算回执，测试覆盖完整数据库的重开与逐账户回放；构造成功不证明历史完整。独立镜像、预留簿和清算控制器仍在内存中。跨主机复制、网络分区和崩溃恢复未验收。 |
| 就绪分片文件存在，但为空、缺表列或包含同名视图 | 当前构造器仍可能初始化缺表，且没有启动前的真实表与必需列探测；不能保证拒绝不完整文件。源码、manifest 事务边界与待合并修复见 [分片创建与重开](architecture.md#分片创建与重开)。 |
| 掉单、撤单结果未知、部分成交 | 主链路支持模拟部分成交及原请求恢复已提交回执；交易台没有持久化重试队列，且所有路径均未连接真实执行系统。 |
| 清算成交已完成但权益仍为负 | 保留 USD 负债，可出现仓位清零但 `health=INSOLVENT`；没有保险基金或 ADL，不能把处置完成解释为偿付能力恢复。 |
| API 被公网访问 | 两套本地 HTTP 服务均无用户身份认证；模拟器的 Host/Origin 检查不能替代鉴权，不能通过代理当作生产服务暴露。 |
| 客户数据、密钥泄露 | 不提供凭据存储；公开测试必须使用合成或获授权脱敏数据，不能提交密钥。 |

## 独立预留簿的异常与验证边界

[ReservationBook](../uta/reservations.py) 是单进程内存示例，未接入 `lab` 的下单与 SQLite 事务。`snapshot`、`reserve`、`release` 建立 `localcontext()` 后只将精度设为 80，舍入方式、指数范围和陷阱等设置仍继承当前线程的 Decimal 上下文。`update_capacity` 最后也通过 `snapshot` 计算余量。

| 入口 | 当前写入与算术顺序 | 算术抛错时的边界 |
| --- | --- | --- |
| `snapshot` | 计算容量减总预占，再构造返回值 | 本身不写共享状态，但余量计算可能抛错 |
| 新的 `reserve` | 检查版本和余量，写入活动条目，再累加总预占，最后递增版本 | 总额累加失败时，活动条目可能已写入，而总额及版本未更新 |
| 首次 `release` | 检查版本，写入已释放条目，再扣减总预占，最后递增版本 | 总额扣减失败时，条目可能已标为释放，而总额及版本未更新 |
| `update_capacity` | 写入新容量、递增版本，再调用 `snapshot` | 返回快照失败时，容量和版本可能已经改变 |

进程锁协调并发访问；异常后的状态还取决于上述写入顺序。发生 Decimal 算术异常后，不能仅凭调用抛错判断实例未变化；当前接口没有自动回滚或持久化恢复机制。金额、ID、版本或余量的正常校验拒绝与这些算术异常应分别核对。

现有低精度测试只把调用方精度改为 4，没有覆盖完整的上下文隔离及算术失败后的全部状态。完整指定 Context、先计算候选值再写共享状态的修订及相关回归位于 [PR #71](https://github.com/PureGamma-Harness/uta-unified-account/pull/71)，尚未合并。本节按当前主分支源码说明缺口，没有将待审行为视为已实现。[有界预占模型](../formal/README.md) 使用固定容量和整数抽象，不覆盖这些 Decimal 异常。

## 官方一手资料与适用性

以下仅用于确认官方公开的账户模式、字段或监管背景，**不是本项目公式的来源证明或兼容性认证**。读取时应记录访问日期、适用产品和账户版本，并对文档变更重新核验。

- [Binance Portfolio Margin 账户接口](https://developers.binance.com/zh-CN/docs/catalog/advanced-trading-derivatives-trading-portfolio-margin/api/rest-api/account)：公开账户状态及风险字段。
- [Binance Portfolio Margin 交易接口](https://developers.binance.com/zh-CN/docs/catalog/advanced-trading-derivatives-trading-portfolio-margin/api/rest-api/trade)：文档提示部分风险清算调整不出现在指定强平记录接口，不能单靠一个接口重建全部事件。
- [Bybit 账户模式](https://bybit-exchange.github.io/docs/v5/acct-mode)：不同账户模式的产品和保证金边界存在差异。
- [Bybit 抵押品信息](https://bybit-exchange.github.io/docs/v5/account/collateral-info)：账户抵押资格、转换率等信息。
- [CFTC 清算机构说明](https://www.cftc.gov/IndustryOversight/ClearingOrganizations/index.htm)：监管背景参考，不表明本原型取得任何许可或适用于该制度。
