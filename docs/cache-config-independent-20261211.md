# Cache 配置首轮原件独立复核

对作者 `c5df047d071f12405db11b1f4af83bf767f40131` 的结论是
**PASS_CACHE_CONFIG_DIAGNOSTIC_RAW_REVIEW_ONLY**。12398 条主审计只读断言及完整表清单、
schema、sqlite_sequence 补核通过；它们不是新增功能测试。本组没有运行 controller、
benchmark、profile、UTA import、SQL、数据库重开、测试、网络或任何 PID/历史 actor 操作。
[结构化记录](evidence/cache-config-20261211/independent-raw-review.json) 保留明细及首次审计修正。

119 份完整原件共 11800706 字节，逐项长度、SHA-256、regular/nonsymlink 和0600模式匹配；
三个已声明根为0700。75 份 SAFE 映射逐字节相同。16 个数据库及实际 WAL/SHM 仅作为不透明
字节散列，从未作为数据库打开。另按显式路径独立重算作者 retained accounting：205 文件 /
14443472 字节；含4096字节 accounting余量的206文件 /14447568字节在原16MiB/256文件界内。
这是逻辑封存观察，不证明内核配额、阶段内峰值或物理磁盘特性。

固定计划 SHA-256 为 `c6b90f2c967aa1ac3c4e5371fa264177a71b11aa5b279d749d8893c25f07e7fb`。
实际 controller `cffbe83ddc71cca64dcc622e8705c5ba3217d4f4` 的现存字节、Git blob 和执行记录一致。
67 个运行条目（66 份 Python 源码）逐长度/Git blob/SHA 与金融源码
`8af7584c0a2fb184246a492b1913c17301966bd8` 相等；八份 pins、loaded origins 和CPU0记录一致。
这仍是8af的旧 scan matching路径，不是 PR76 snapshot 或新 combined 的验收。

实际外层记录为 exit0/reap、7.600204357 秒、完整 pipes、无 timeout/overflow；八个 child
各自 exit0、EOF完整、无 timeout/overflow，与原 summary 和 analysis 完全相符。
inner future-exit 的 null 保持为 null，未拿它代替实际外层退出。四项纯stdlib检查的首份
raw输出有四个唯一 plain `ok` ID及成功 summary；本组没有重跑它们。

四个 math case 的八份原始 gzip 及四个 native case 的八份 gzip 均先核压缩 SHA，再受限
解码；每份不超过4MiB，未打开任何嵌套归档。数学等价是从原始完整快照重新推导：只将
policy payload 的两个 cache容量规范化为固定标记，重新生成其内容地址，并更新对应
policy ID与risk-decision引用。每个原始 policy、market、artifact 内容地址，decision身份、
版本和订单/fill链接先验证。没有去掉时间、authority、金额、价格、fee、事件payload、
audit行或其他字段。

规范化后的完整快照、所有22/24张 user tables、70/78项schema、sqlite_sequence及每张表
规范散列完全相等；表名清单与 sqlite_master 的全部非内部表相符，sequence值与原始最大
sequence行一致。八个case的schema和清单相同。immutable baseline绑定case00的实际report
SHA；全部16次admission outcomes、64次risk完整结果和matching完整API receipt在四个math
case间逐字段相等。该模式显式使用同一个 synthetic clock，其wall不作为性能证据。

八个case都从原始行独立确认：12笔接纳、4笔精确insufficient_margin/409且拒绝ID无订单；
admission现金12004、16 journals/32 postings、账户版本2/1。matching为8个唯一trade、16条
配对fill、16 FILLED+16 OPEN；仓位±8、cost±800，各现金999999.68，每fill fee0.04、总fee0.64、
PnL0，18 journals/36 postings。逐笔journal按asset平衡，fingerprint、previous/event hash链和
所有ledger余额由postings重新推导；trade/fill/order/decision链接一致。64个service-risk结果
均为1000000 equity、160.64预占和999839.36 available。原strict/reconciliation成功记录也匹配。
同进程新实例重开相等来自首轮完整捕获及已绑定controller；本组不把它扩展为亲自重开、
进程崩溃恢复或复制耐久性证明。

12份fresh自有 `.prof` 共413654字节，均先核原件SHA，再用stdlib pstats解析；未读取外部
pickle。全部2750个函数行的身份、primitive/total调用数、self/cumulative时间与JSON相等，
互斥self分组及总和正确。三阶段 `_reserve` helper调用为40/1024/568；禁用cache时同数
执行 `_reserve_reference`，而kernel hit/miss保持0。reserve64时kernel真实公式调用为1/0/2，
对应39/1024/566 hits。64risk阶段在32单setup后已是warm，before为814hit/2miss/size2；
matching前新实例cache为空，两个miss分别计算买卖输入。setup与quote刷新计入case总wall。

market cache直接decoder与全部caller分别核对；admission/risk/matching的audit decoder
仍分别执行28/64/33次。market2时risk为63hit/1miss、matching为16hit/1miss，不能把包含
audit的总decoder数解释成cache miss。native构造器按已绑定controller省略clock参数，
保留原始默认clock、TTL/future限制及金融政策。cumulative行互相包含，不能相加或加回self
分组；COMMIT C API不等于独立fsync、队列ACK或复制耐久性。

首轮独立审计在1019项通过后，因本组把fill decision kind误写为`FILL`而停止；原始8af源码
及已hash快照均为`FILL_CONFIRMED`。首次脚本、stdout/stderr和failure JSON保持原件，续审只
修正该解析假设，没有改变实验期望、金融字段或作者原件。两个更早的展示查询也因把list/
dict形状误判而exit1，均没有执行实验。所有重复只读和gzip展开均纳入预算。

主审计累计逻辑读取47532505字节（含8MiB先期余量），再为schema补核、收尾与导出预留
8MiB后，最终保守上界为55921113字节 /362物理输入，低于64MiB/512。所有只读阶段的gzip
展开合计9798290字节，低于总32MiB上限；16个唯一gzip的完整展开为6124600字节。
本组脚本、首失败、修正输出和checkpoint保留在
`/workspace/cache-config-raw-review-20261211-private`。Git内部对象I/O和环境stdlib读取不作
物理I/O或原生峰值声明。

这里只接纳共享主机上固定顺序、单样本、有profiler开销的有限配置诊断。没有随机化、重复
样本、未插桩对照或统计显著性，不给稳定加速比例、默认cache启用建议、TPS、开放负载尾延迟、
持续容量、长稳、HA、真实资金或生产批准。默认配置启用及金融激活均未批准，生产仍为 **NO_GO**。
