# 同源码 cache 配置：首轮短诊断

四种配置均完成固定小样本金融闭合；数学模式在预声明的 cache 配置/内容ID规范化后，
所有 user tables、schema、sqlite_sequence 与 API 结果完全相等。默认 native clock 模式
保留三份真实 API cProfile，观察到启用 reserve cache 后实际未缓存公式调用减少。
结果为 **PASS_CACHE_CONFIG_DIAGNOSTIC_ONLY**，不构成参数生产启用或容量批准。

金融源码仍为 `8af7584c0a2fb184246a492b1913c17301966bd8`，实际诊断控制器为
`cffbe83ddc71cca64dcc622e8705c5ba3217d4f4`，67 个 UTA 条目/66 份 Python 源码与8af逐blob一致。
这是8af的原生 scan matching路径，未运行PR76的新snapshot实现。独立worktree为
`/workspace/uta-cache-config-20261211`，配置不进入root组合，不改变服务默认值或金融政策。
[冻结计划](../benchmarks/plans/20261211-cache-config/README.md) SHA-256 为
`c6b90f2c967aa1ac3c4e5371fa264177a71b11aa5b279d749d8893c25f07e7fb`。

唯一执行的外层实际 **exit0/reap，7.600204357秒，raw EOF完整**。八个串行child分别
0.9514 / 0.8321 / 0.9019 / 0.7973 / 1.0699 / 0.9310 / 1.0403 / 0.9046秒，均未超时。
inner host 的 future exit保持null；实际退出只取
[调用者记录](evidence/cache-config-20261211/launcher/result.json)。没有失败重试、旧DB/profile/
controller/observer/PID操作，未重复与cache无关的2000次纯内存风险。

## 相同输入的数学证据

四个math case明确使用同一个显式synthetic clock：`2026-12-11T00:00:00+00:00`，只证明有限
输入上的配置等价，不使用其wall作性能证据。0/0的报告SHA、全表规范编码散列和API结果
先写入只创建一次的 [baseline](evidence/cache-config-20261211/run/immutable-math-baseline.json)，
再执行64/0、0/2、64/2。baseline散列在比较前重检。

原始全表快照包括所有金融、事件、市场、audit与authority行、schema和sqlite_sequence。
唯一规范化是 `uta_risk_policies.payload.execution_options` 中两个cache容量、由此不同的
`policy_id`内容地址和 `uta_risk_decisions.policy_id`引用。各库先核验实际policy/market/artifact
内容hash、decision身份及引用/版本、订单和fill的decision链接、外键与ledger链，才规范化。
没有删除时间、authority、数量、价格、余额、fee、journal、事件payload或其他金融字段。
除控制器比较外，封存后又仅用标准库从四份原始全表gzip解压并独立重做上述规范化，
两库全快照和所有字段再次完全相等。

每个case使用自己新建的两个synthetic authority；四个math和四个native各自均完成：

| 工作 | 每个case的实际结果 |
| --- | --- |
| 独立admission | 16次请求，12次原生COMMIT返回，另4次insufficient_margin/409；拒绝ID无订单 |
| Admission重开 | 12 OPEN、无position/fill，现金总12004，12×10.04预占，16 journals/32 postings；账户版本2/1 |
| Matching setup/risk | 两户各16单，32次setup接纳；64次交替原生service risk，每户预占160.64、available999839.36 |
| 单次matching batch | 8 unique trades、16 paired fills、16 FILLED+16 OPEN，无blocked/cancel/unpaired |
| Matching重开 | 仓位±8、cost±800，各现金999999.68，每fill fee0.04、fee总0.64、PnL0；18 journals/36 postings |
| 独立闭合 | strict matching为8/16/0，独立cashflow通过；所有原始行、schema、sqlite_sequence跨重开相等 |

重开是同进程内创建新的原生service/matcher实例，所有进程本地cache为空；不声称进程崩溃恢复。
不同case的接纳、setup单、两条fill腿与trade不合成同一端到端计数。没有adopt、迁移或reseal旧状态。

## Native时钟与实际成本

native构造器省略clock参数，保留五秒quote TTL、一秒future skew、fee0.0004、USD8、audit=True、
WAL/FULL。admission与setup每次请求前发布等价新quote；64risk和matching各只在profile前刷新一次，
内部不刷新、不重试。四种配置的risk结束quote age为179468 /119779 /171488 /112082µs，
matching结束为100515 /68716 /97863 /65821µs。没有修改数量/价格分布或class guard。

下表均为单次有profiler开销的观察，单位ms。admission包含12成功和4业务拒绝；matching是一次8trade
batch，不能除以8或16称逐笔延迟。各阶段不同事务与完成单位，不能相加计算吞吐。

| reserve/market容量 | admission16请求 | 64次service risk | matching一次8trade batch | admission setup | matching setup |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0/0 | 69.364 | 176.327 | 97.215 | 133.806 | 291.477 |
| 64/0 | 71.890 | 116.690 | 65.759 | 113.928 | 277.342 |
| 0/2 | 68.757 | 168.049 | 94.468 | 122.890 | 280.683 |
| 64/2 | 65.782 | 109.133 | 62.754 | 107.566 | 276.279 |

setup单列且计入case/child/outer总wall，不在随后64risk的profile row内。matching setup的33次
quote刷新合计分别107.249 /105.720 /104.116 /102.903ms，包含在setup列；admission的16次请求前
刷新合计48.784 /53.343 /47.821 /46.956ms，在API profile外但计入case。初始quote、risk/matching
前单次刷新、完整逐次API wall及capture/核对也保留原始report；总wall不隐藏这些工作。

这是一个固定顺序的共享主机样本，没有随机化、重复样本、未插桩对照或统计显著性。
观察值为后续优化审查提供线索，不能据此给出稳定加速比例、参数建议或容量结论。
旧137b首轮与本轮的生命周期/主机活动不同，不直接比较其wall；更不比较历史f69的硬件或负载。

## 命中与真实未缓存计算

`ExchangeService._reserve`是helper；启用时还调用 `ReserveKernel.calculate` helper，只有miss才执行
`reserve_kernel.calculate_reserve`。禁用时绕过kernel直接调用原始 `_reserve_reference`，所以禁用
kernel的hits/misses均为0，不能把它解读为零次计算。三stage的完整before/after/delta和精确函数行
保留在 [analysis.json](evidence/cache-config-20261211/analysis.json) 及原始report中。

| reserve配置与stage | `_reserve` helper | 原始未缓存`_reserve_reference` | kernel helper | kernel真实`calculate_reserve` | kernel新增hit/miss |
| --- | ---: | ---: | ---: | ---: | --- |
| 0，admission | 40 | 40 | 0 | 0 | 0/0（绕过kernel） |
| 64，admission | 40 | 0 | 40 | 1 | 39/1 |
| 0，64risk | 1024 | 1024 | 0 | 0 | 0/0（绕过kernel） |
| 64，64risk | 1024 | 0 | 1024 | 0 | 1024/0 |
| 0，matching | 568 | 568 | 0 | 0 | 0/0（绕过kernel） |
| 64，matching | 568 | 0 | 568 | 2 | 566/2 |

上述reserve计数在market0和market2的对应case相同。**64risk是warm阶段**：32单setup已留下2项
reserve输入，before为814hit/2miss/size2；profile内的0miss不能描述为cold首调用。setup成本仍已计入。
matching前明确重开，before为空，两个miss分别覆盖买/卖输入；不能把568次helper调用说成568次内核计算。

market cache以完整原始payload作key；audit仍有独立decoder调用，并未由cache跳过。以下计数在
reserve0和reserve64时相同，`from_json`总caller与直接cache caller分开：

| market配置与stage | cache helper | 新增hit/miss | cache直接`from_json` | 所有caller的`from_json` |
| --- | ---: | --- | ---: | ---: |
| 0，admission | 16 | 0/16 | 16 | 44 |
| 2，admission | 16 | 0/16 | 16 | 44 |
| 0，64risk | 64 | 0/64 | 64 | 128 |
| 2，64risk | 64 | 63/1 | 1 | 65 |
| 0，matching | 17 | 0/17 | 17 | 50 |
| 2，matching | 17 | 16/1 | 1 | 34 |

admission每次使用新quote，因此没有market hit，容量2时发生14次eviction；64risk单一新payload
产生1miss/63hit及1次eviction。matching从空cache开始为1miss/16hit。所有case错误计数均为0。
总decoder数包含audit等调用，不能拿128→65或50→34称为相同数量的cache miss减少。

只有互斥self-time可加，cumulative互相包含。例如matching的 `_risk`48次与其内
`_reserve`568次cumulative分别为：0/0的52.590/35.932ms、64/0的23.185/6.543ms、
0/2的52.446/36.191ms、64/2的22.675/6.545ms，不能相加，也不能再加进self分组。
四份matching的COMMIT CAPI self分别1.931/1.579/2.284/1.885ms，各实际1次；service risk为64次
COMMIT但写入工作量不同，不与matching比较耐久成本。没有独立fsync或物理盘/复制测量。

## 原件、环境与边界

119份完整原件/11,800,706B位于新private根，文件0600、根0700。75个SAFE复制映射均byte-identical，
包括完整gzip全表、JSON/text、pure检查和实际outer stdout/stderr/meta；16个DB、其实际WAL/SHM
sidecars和12份二进制 `.prof`保留私有，以
[完整manifest](evidence/cache-config-20261211/complete-original-manifest.json) hash绑定。
12份fresh自有profile均先对首轮summary的SHA/size核验，再由stdlib pstats读取；全部函数行、
调用数和互斥self和与JSON完全相等。四项纯stdlib安全检查首轮PASS，不执行UTA/SQL/profile。

实际Python3.12.14/SQLite3.53.1、EPYC9V74、允许CPU0–4、quota4核、memory.max16GiB，child pin CPU0；
overlay且物理介质未知。其他team活动并发，未枚举进程；无独占CPU/主机/盘或冷缓存结论。
精确命令、环境、loaded origins、source pins和退出记录完整保存。

部署/回滚只涉及独立synthetic工具：停止其调用并保留first原件/partial DB/金融历史即可，不部署服务，
不修改默认参数、金融政策或旧authority。没有open-loop、尾延迟、TPS、10k/s、30分钟、持续容量、
HA、真实资金或生产批准。本地证据提交后交独立审查，未push。
