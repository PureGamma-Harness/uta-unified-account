# 单节点组件诊断首轮：不作容量结论

固定计划唯一一次运行完成，外层实际 host **exit0/reap，2.170080589 秒**，六段分别
0.4445 / 0.3643 / 0.1338 / 0.5702 / 0.3244 / 0.1602 秒，均未超时且 raw pipes 完整。
实际完成 12 次持久接纳及 4 次指定业务拒绝；匹配返回的 8 个 trade 在重开后确认有
16 条对应 fill、仓位、订单状态和完整账本。结果为 **PASS_COMPONENT_DIAGNOSTIC_ONLY**。
它只定位该固定小样本的成本，没有开放负载、尾延迟、持续吞吐、HA 或生产资格。

金融源码 C 为 `8af7584c0a2fb184246a492b1913c17301966bd8`；实际控制器 H 为
`6dbf25633a120735c4d3b6833bda20ad8b5edebb`。67 个 UTA 源条目（含 dashboard，Python66份）
与 C 的 Git blob 完全一致，执行前后相同，所有 loaded UTA origins 均指向该 worktree。
[固定计划与命令](../benchmarks/plans/20261211-component-short/README.md) 的 SHA 为
`0c74b237d89c6d22d67e4855a9e97a643568a00daaf611fa472d55602b6dcdbe`。
没有运行新 matching 候选、旧 profile/observer、历史 authority 或旧 PID 操作。

[结构化分析](evidence/component-short-20261211/analysis.json)、
[外层实际完成记录](evidence/component-short-20261211/launcher/result.json) 和
[复制来源清单](evidence/component-short-20261211/copy-provenance.json) 保留原始边界。
inner host 的 future exit 仍为 null；本结论使用调用者实际 exit0/reap，不拿 inner PASS 替代。

## 实际计数与账务闭合

| 组件 | 实际工作及 profiled operation wall | 单位与完成条件 |
| --- | --- | --- |
| 内存参考风险 | 2000 次，268.925 ms | 当前 `risk.calculate_risk`，单账户/单仓位；无接纳/拒绝含义 |
| 持久接纳 | 16 次请求，76.870 ms | 12 次 `submit_order` COMMIT 返回；4 次 insufficient_margin/409；拒绝不计接纳 |
| 原生 service risk | 64 次，168.005 ms | 两户各16活跃单；含连接、SQL、预占及事务 COMMIT，不是纯计算 |
| Paired matching | 一次 batch，135.483 ms | 8 个 unique trade，非16个 trade；不把 batch/8 或 batch/16 叫逐笔延迟 |

这些 wall 均含 profiler 开销，不能相加成同一条端到端工作流的吞吐。admission 的 76.870 ms
也包含四个业务拒绝的时间。matching setup 另有 32 次成功接纳，不能与 admission fixture
或 fill 腿混算。所有逐次 wall、原始函数行与 setup/quote 开销在各阶段 report 中保留。

admission 库重开确认 12 OPEN、四个被拒 ID 无订单，接受户版本2、拒绝户版本1，
余额合计12004、总预占120.48、无 position/fill，16笔 deposit journal /32 postings。
matching 库重开确认 8 unique receipts /16 fill、16 FILLED +16 OPEN，买卖仓位 ±8、
cost ±800、各余额999999.68、每 fill fee0.04、总 fee0.64、opening PnL0，以及
18 journal events /36 postings。`Matcher.verify(strict=True)` 为8/16/0，独立 cashflow
replay 通过；一条历史 FILL 的 numerical valuation replay 为 matches=true。该 FILL 的
admission predicates 明确为 UNSUPPORTED / decision_kind_not_supported，不证明历史执行、
授权或当时 quote freshness。订单/仓位/fill/match/ledger 原始行与全部 user tables
规范编码散列均跨重开相等，包括五个 audit 表，schema 未被重开修复或迁移。

单节点写连接实际验证 WAL / `synchronous=2`（FULL）。内存参考没有数据库；其他两库都是
本计划新建的独立 synthetic authority，没有复制、网络、队列 ACK 或由 mark 捏造的成交。
原生 UTC、五秒 TTL、future skew1秒、audit=True、fee0.0004、USD8、cache0 均保持。
64次 risk 后 quote age171027µs，matching 后140043µs；未在计时中刷新或失败重试。

## 成本归因：互斥 self-time，单位 ms

| cProfile self group | 内存2000次 | 接纳16次 | service risk64次 | matching一次 |
| --- | ---: | ---: | ---: | ---: |
| 精确 Fraction 计算 | 77.998 | 4.194 | 34.695 | 25.678 |
| risk / reserve Python | 61.299 | 1.795 | 11.873 | 8.625 |
| JSON 序列化 | 0 | 2.627 | 5.221 | 5.889 |
| native connect | 0 | 0.571 | 2.075 | 0.038 |
| transaction / guard Python | 0 | 1.878 | 3.845 | 2.069 |
| distinct native COMMIT API | null | 16.591 | 0.346 | 3.605 |
| 其余 SQLite native | 0 | 25.184 | 42.821 | 25.760 |
| 可归因的盘口选择 Python | 0 | 0 | 0 | 0.924 |
| ledger accounting Python | 0 | 0.883 | 0.994 | 2.423 |
| decision audit Python | 0 | 3.223 | 5.175 | 11.048 |
| 其他/未归因 | 92.658 | 19.149 | 58.954 | 48.194 |

只有 self groups 互斥。Connection.commit CAPI 实际出现12 /64 /1次，分别对应三种持久
调用的成功事务；read-only-risk API 的事务没有同样的写入工作量，不能直接比较其 COMMIT
成本。这里没有独立 fsync 时长，commit CAPI 也不是物理盘/复制耐久性证明。
connect group 不是完整连接初始化，PRAGMA/SQL 等仍在其余 native/guard 行中。
共享 `sorted`/`list.sort` 的聚合行留在 other，不把审计排序冒充盘口选择；SQLite 选择成本
也未与其他 execute/fetch native 完整分开，所以0.924ms不是完整 book selection 时长。

在这一本32单的书上，64次 native risk 导致1024次 `_reserve`，cumulative65.175ms；
matching 中48次 `_risk` cumulative61.500ms，其内568次 `_reserve` 为39.623ms。
**这些 cumulative 互相包含，不能相加，也不能再加进上表 self groups。** 重复预占重算、
SQL 与 audit/序列化是值得继续阅读/验证的路径；样本不证明某项优化有收益，也不排除大书选择成本。
后续优化仍需完整功能闭合，再用同一 workload 做另一次独立授权比较，当前未执行。

内存参考逐次开关 cProfile；仅 profiler.disable 的 self-time 就有39.575ms，包含在 other。
因此其268.925ms尤其不能当作裸风险实现速度。当前没有未插桩对照、重复样本或统计显著性。

## 环境、首份原件与限制

实际 Python3.12.14 / SQLite3.53.1，AMD EPYC9V74，允许CPU0–4、cgroup quota4核，
每个 target 实际 pin CPU0，memory.max16GiB。目录为 overlay，物理介质未观测。
其他 team 同时活动，未枚举进程，也没有独占主机/CPU/磁盘结论。setup、源码 hash、native
import 与文件系统缓存可影响结果；没有额外 warmup 轮次不等于冷盘测试。
旧 performance 文档与 f69 profile 的硬件、observer、价格数量和源码不同，不能作直接比值或回归结论。

完整私有首轮为50文件 /2,030,605 B，均0600，根0700，包含两 DB、WAL/SHM sidecars
和四份 raw `.prof`。其字节与 hash 在
[完整原件 manifest](evidence/component-short-20261211/launcher/complete-original-manifest.json) 中。
公开候选 evidence 只复制 JSON/text，未覆盖任何原件。未发生超时、未知退出或技术拒绝；
四项纯标准库检查的最终源码首轮也全部通过，且这些检查不执行 UTA/SQL/负载。
较早9d753b42准备的 pure4 首轮另存，它没有执行任何组件 SQL/profile，不替代本次结果。

固定执行命令在 [launcher/invocation.json](evidence/component-short-20261211/launcher/invocation.json)，
工作目录为 `/workspace/uta-capacity-component-profile-20261211`。相同路径已存在时控制器拒绝；
可复算记录不授权重新覆盖或自动重跑。未来比较必须以相同 workload/完成口径另行固定 source、
新 namespace 与批准的 plan digest，保留当前首次结果。

部署/回滚仅涉及独立诊断工具：不部署交易服务、不迁移或 reseal 旧 authority、不调整 TTL、
风控或缓存。停止诊断调用并恢复此前已审工具即可回滚，保留所有 first raw、partial DB 与已确认
金融历史。没有 long/open-loop、10k/s、30分钟、持续容量、复制恢复、HA 或真实资金签核。
本地提交后等待另一组审查，未 push。
