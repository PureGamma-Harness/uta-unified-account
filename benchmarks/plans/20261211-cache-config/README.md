# 四种 cache 配置的短诊断：执行前固定计划

金融源码仍为 `8af7584c0a2fb184246a492b1913c17301966bd8`，UTA tree 为
`583a3f7acd877b825c403f6ed143287124e2cc7a`。本分支只增加独立诊断工具、计划、纯检查及以后另存的证据。
不改默认配置、金融政策、class guard、schema、quote 五秒 TTL 或 native clock。
[plan.json](plan.json) 的 SHA-256 为
`c6b90f2c967aa1ac3c4e5371fa264177a71b11aa5b279d749d8893c25f07e7fb`。
其 NOT_RUN 是执行前原件，执行结果不覆盖它。

四种 `(reserve_cache_size, market_cache_size)` 为 `(0,0)`、`(64,0)`、`(0,2)`、`(64,2)`。
先完成四个显式 synthetic clock 的数学等价 case，再完成四个默认 native clock 的 API/profile case。
八个 child 串行、每个 pin CPU0、目标八秒且实际超过十秒无效，总 active wall 不超过120秒；
工作序列110秒、封存预留10秒。逻辑输出上限16MiB/256文件，raw流合计256KiB；不是内核 quota。
父只持有、等待和必要时终止本次新建的 child 对象，不查询或操作旧 PID。
任何首个失败或 UNKNOWN 均保留原件并停止，无同源循环或刷新 quote 追通过。

每个 case 各建独立 admission 和 matching authority。admission16次请求必须12次COMMIT返回、
另4次 insufficient_margin/409；matching setup为两户各16单、64次实际 service risk、一次8trade
batch。matching前用同配置新实例重开并核对所有原始行/schema，缓存从空开始；最终再重开，
确认8唯一trade/16fill、仓位±8/cost±800、各现金999999.68、fee总0.64、18journals/36postings，
strict verify与独立cashflow通过。这是同进程新实例重开，不声称进程崩溃恢复。
不再运行与cache无关的2000次纯内存风险。

数学 case 的时钟和 snapshot 都明确固定为 `2026-12-11T00:00:00+00:00`，不报告其性能。
第一份0/0报告散列、API结果和全表规范编码散列先封存；后三份比较其完全相同输入及全表。
唯一规范化的是 audit policy 的两项 treatment 配置、由此必然不同的 policy 内容ID及decision引用。
原始 policy 哈希、所有 market/artifact 内容哈希、decision身份/引用/版本、金融decision链接、
ledger链与外键各自验证，所有行和schema保留在确定性 gzip JSON 中。没有时间、authority、
订单、成交、金额、账本、事件payload或其它金融字段排除；sqlite_sequence也比较。

native case 省略 constructor clock 参数，保留默认五秒TTL和一秒future skew。setup、market刷新、
SQL/COMMIT、profile与reopen/核对都计入case/child/outer wall；逐API profile只排除事先单列的setup和刷新。
三份原始 cProfile 为 admission、64次service risk和一次matching。记录cache前后/delta与精确函数行：
`_reserve`和`ReserveKernel.calculate`是helper，不是实际未缓存内核次数；分别查看
`_reserve_reference`及`calculate_reserve`。market cache只消除其直接decoder调用，audit仍会解码；
保留 from_json 全caller次数与直接 cache caller 次数，后者才与cache miss对应。
只有互斥self-time可加，cumulative重叠，不报fsync时长、吞吐、open-loop尾延迟或容量收益。

`system-before-plan.json` 为实际只读self/system记录：EPYC9V74、允许CPU0–4、quota4核、
memory.max16GiB、overlay且物理介质未知。其他team同时活动，未查询进程，无隔离主机结论。
执行时继续绑定实际controller提交/hash、完整UTA源码hash、loaded origins、命令/环境、退出及EOF。

唯一执行命令如下；已有路径必须拒绝，不能覆盖或复用：

```bash
python benchmarks/profile_cache_config_short.py --plan benchmarks/plans/20261211-cache-config/plan.json --plan-sha256 c6b90f2c967aa1ac3c4e5371fa264177a71b11aa5b279d749d8893c25f07e7fb --out /workspace/uta-cache-config-20261211-private/run-01
```

source/plan先本地commit，纯stdlib安全检查不接SQL、不profile；执行后raw与分析另commit并独立审查。
不push、不部署、不把本实验配置并入root组合。回滚停止本工具调用、恢复此前已审工具，保留首份原件、
partial DB和金融历史；不迁移、adopt或reseal旧authority。本计划不授权生产、真实资金或容量结论。
