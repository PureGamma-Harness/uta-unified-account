# 单节点短组件 profile：固定计划，尚未运行

金融源码固定为 `8af7584c0a2fb184246a492b1913c17301966bd8`，UTA tree 为
`583a3f7acd877b825c403f6ed143287124e2cc7a`。本分支只增加诊断控制器、计划与验证说明，
不修改 UTA、风控、默认五秒 quote TTL、费用、缓存、schema 或 matching 机制。
[plan.json](plan.json) 的固定 SHA-256 为
`0c74b237d89c6d22d67e4855a9e97a643568a00daaf611fa472d55602b6dcdbe`。
计划的 NOT_RUN 是执行前原件；以后结果另存，不能覆盖它。

已静态阅读公开 `origin/delivery/matching-component-profile` 的完整
`f69c11dc822fc9c442913dbcd5dc8c7cf2f3ae91` 工具及说明，以及基线的
`docs/performance.md`、`benchmarks/run_benchmark.py` 和 `scripts/benchmark_pm.py`。
前者依赖原来的 snapshot/LINE observer、多 authority 和 120 秒协议，不能直接运行；
8af 只有原生 scan。现有 benchmark CLI 的默认长测、订单后撤单、独立 PM/Simulator 或
非 matching 场景也不能当作本次真实 paired trade。新控制器只复用其可信完成口径、
手算核对与 cProfile self-time 方法，不启动旧 controller/observer 或读取旧 DB。

## 固定负载与单位

六段串行，最多一个新 owned child 同时运行，每个 child pin 到允许的 CPU0。
目标 timeout 为每段八秒，任何实际阶段超过十秒均无效。host 在 55 秒停止工作序列，
预留五秒捕获与封存，总 active wall 上限六十秒。超时、未知退出、错误、raw 超限或
业务闭合不符时停止后段，保留首份 raw/partial DB/profile，不自动修复、预热或重试。
这不是内核实时保证；若原生 I/O 令终止/收尾超过上限，则记录失败/UNKNOWN，不能接受样本。

| 段 | 固定工作 | 计数与核对 |
| --- | --- | --- |
| 1 | 一账户 USD1000、BTC-PERP 仓位1@100，2000 次 `risk.calculate_risk` | 独立内存参考计算；equity1000/IM10/MM5/available990；不是 service risk 或接纳 |
| 2 | 新 admission 库16户，各一次 q1/limit100；12户 USD1000、4户 USD1 | 仅12次原生 `submit_order` 成功返回的 COMMIT；另4次必须为 insufficient_margin/409；每成功单 reserve10.04 |
| 3 | 新进程重开 admission 库 | 12 OPEN、4拒绝 ID 无订单；余额12004；无仓位/成交；16 journal events/32 postings；版本与 schema/金融行不变 |
| 4 | 新 matching 库2户各 USD1M，依序买/卖各16单 ±1@100；64次交替原生 `ExchangeService.risk` | 32笔 setup admissions 单列；每户预占160.64；64次 risk 包含连接、SQL、BEGIN/COMMIT，不能标纯计算 |
| 5 | 同一 fresh matching 库，新进程原生 scan 一次 `match_once(BTC-PERP,8)` | 预期8个 trade；仅函数返回证明其 COMMIT 返回，仍须下一段闭合；不是16个 trade |
| 6 | 新进程结束重开、四侧核对、strict verify、独立 cashflow 与一条历史 FILL replay | 8唯一trade/16fill、16FILLED+16OPEN、仓位±8/cost±800、余额各999999.68、fee总0.64、18 journals/36 postings |

所有持久对象均由同一固定源码新建，USD scale8、BTC-PERP mark100/IM0.1/MM0.05，
fee0.0004、audit=True、cache0，原生 UTC。没有 HTTP、队列 ACK、手工 mark fill、
外部资金、借款、应用 worker、并行大负载或副本。两组件 DB 计数保持 authority 限定，
不把 setup、内存计算、订单 ACK、两条 fill 腿或不同组件的完成数相加成为端到端 TPS。

setup 每次接纳前发布新的等值原生 snapshot；quote 工作与 setup 单列但算入阶段 wall。
64次 risk 与一次 matching 各在计时前只发布一次新 quote，计时中不刷新。
stale/future quote 或匹配 blocked/cancel/少于8不能刷新重试。结束验证只读已提交的
金融事实与历史决策，不绕过 freshness 请求过期的 live risk。
结束重开比较保留订单/仓位/fill/match/账本等原始金融行，并对全部 user tables 逐行规范编码散列，
包括资产/schema、authority、deposits、liabilities、liquidation 和五个 audit 表；不把大型 archive
payload 反复展开进报告。完整 DB 原件另留。未初始化的可选 spot orders 表如出现则拒绝本样本。

## Profiler、系统与 raw

四份独立 cProfile：内存参考、持久接纳、原生 service risk、paired matching。
完整函数行及 raw `.prof` 保留。报告只汇总互斥 self-time：精确计算、序列化、连接、
事务 guard、可区分的 COMMIT/rollback CAPI、其余 SQLite、选择、风险/预占、账务和审计等。
每个函数的 cumulative time 可单独查看，但嵌套重叠，不能加总。
聚合的 `sorted`/`list.sort` builtin 无法区分调用者，留在 other，不把审计或账务排序归为盘口选择。
若 runtime 没有单独 commit CAPI 行，则其耗时留 null；即使出现，也不等于 fsync 的
独立测量或复制耐久性。阶段 wall 含 profiler 开销；不报告 open-loop tails、P99、
端到端 TPS、10k/s、30分钟、HA 或生产资格。

[system-before-plan.json](system-before-plan.json) 是只读 self/system 查询，未枚举进程：
AMD EPYC 9V74；允许 CPU0–4，cgroup quota400000/100000=4 CPU，memory.max16GiB；
工作目录为 overlay，物理介质未观测。其他组并发活动存在，亲和性不提供独占 CPU 或隔离主机。
执行时再次记录实际 Python/SQLite、source/controller SHA、精确命令与 loaded origins。
实际写连接必须验证 WAL/FULL；这是本地单节点，不是复制。

唯一新原件根为 `/workspace/uta-component-short-20261211-private/run-01`，0700/0600，
exclusive creation。保存全部阶段命令、stdout/stderr、退出/reap、timings、profile 与 DB。
逻辑数据上限64MiB/128文件、raw流合计256KiB；逻辑大小检查不是内核磁盘 quota。
父只管理其本次创建的 child 对象，固定旧 PID denylist 不用于查询或发信号。
外层真实 exit/reap/raw EOF 必须另由调用者保留，host 不声明自己的未来退出为0。

## 命令、部署与回滚

先提交控制器/计划并绑定其实际 commit，纯标准库检查不连接数据库。唯一一次计划执行命令：

```bash
python benchmarks/profile_components_short.py --plan benchmarks/plans/20261211-component-short/plan.json --plan-sha256 0c74b237d89c6d22d67e4855a9e97a643568a00daaf611fa472d55602b6dcdbe --out /workspace/uta-component-short-20261211-private/run-01
```

该命令不能复用已存在根路径。结果以后只提交 docs/evidence，不改执行代码或覆盖首轮。
未来候选必须先完成独立功能闭合，再以相同 workload/统计口径另行绑定源码与新路径；
不把 f69 不同价格/数量/硬件的旧样本作直接比值。

本工具不部署服务、不迁移数据、不升级或 reseal 旧 authority。回滚移除独立诊断调用，
恢复上一版已审控制器，保留首轮输出、partial DB 与已提交金融事实；不会清理历史以获得通过。
本地提交后由另一组审查，未 push、未授权真实资金或生产启用。
