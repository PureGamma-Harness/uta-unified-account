# 组件诊断原件独立复核

对 `137b9adac6d97d36dbac57bb6de6bbe5536660a4` 的结论是
**PASS_COMPONENT_DIAGNOSTIC_RAW_REVIEW_ONLY**。270 项只读核对通过；本组没有运行
benchmark、控制器、UTA import、SQL、重开数据库、进程检查或任何历史 actor。
[结构化复核记录](evidence/component-short-20261211/independent-raw-review.json) 保留检查明细。

完整50份私有首轮原件共2,030,605字节，逐文件长度、SHA-256、0600模式与固定清单一致；
目录0700，54份公开候选 JSON/text copies 与其原件字节相等。较早 pure-first 和实际
controller 的 pure-first-6dbf2563 仍分别保留。四份本地生成 `.prof` 先核验固定 SHA，
再用本组 stdlib pstats 解析；未读取外部 pickle。函数条目、调用计数、self/cumulative
时间、互斥 self group 总和与分析一致。受限审计读取4,515,823字节/189个文件；加上
早期发现读取的保守4MiB/64文件余量，仍低于授权64MiB/512文件、单文件8MiB上限。

金融源码与 controller 身份分开：67份运行源（66份Python）逐项 Git blob、长度、SHA
与金融 C `8af7584c0a2fb184246a492b1913c17301966bd8` 一致；六阶段 before/after
pin、loaded origins 和 CPU0 固定记录相符。执行 controller 的 bytes 与 H
`6dbf25633a120735c4d3b6833bda20ad8b5edebb` 一致，计划 SHA 为 `0c74b237…2b6dcdbe`。
外层实际 exit0/reap 及2.170080589秒独立于 inner future-exit=null 的字段；六个 child
均记录 exit0、pipes complete、无 timeout/overflow。本组未把 inner PASS 当作外层退出。

计数口径成立：2000次内存参考 risk；16次 admission 请求中12次 COMMIT 返回和4次
insufficient_margin/409；另32次 matching setup admission；64次含连接/SQL/COMMIT 的
service risk；一次匹配 batch 的8个 unique trade 对应16条 fill。捕获行可独立核对
16 FILLED+16 OPEN、仓位±8/cost±800、每户999999.68、总fee0.64、18 journal/36 postings，
配对ID、每事件借贷平衡、余额累积与完整表的规范行散列相符。

本组将 SQLite 原件作为不透明字节散列，没有再次打开数据库。对同一新 namespace
重开后不变的结论来自首轮 phase03/06 原始成功记录及已 pin 的 controller：它比较
同一路径的完整 schema、捕获金融行和所有 user table digest（含 audit tables），再
检查订单、仓位、fill、strict matching 与独立 cashflow。该范围不扩展为故障恢复或复制证明。

matching 的 `_risk` 48次 cumulative61.500ms 包含 `_reserve` 568次 cumulative39.623ms；
二者不能相加。matching COMMIT C API self3.605ms、其他 SQLite native self25.760ms 是
各自 group，COMMIT 不表示队列 ACK、独立fsync或复制耐久性。历史 FILL replay 仅
numerical valuation matches=true；admission predicates 的状态为
UNSUPPORTED/decision_kind_not_supported，未证明授权、当时新鲜度或历史重执行。

原报告的该 replay 简述已在 docs-only `137b9ada` 澄清，原始结果未改。本组没有发现
原件、计数、归因或源码身份的阻塞项。这里只接纳固定小样本诊断，容量、10k/s、30分钟、
HA、真实资金与生产签核仍为 NO_GO。此次只新增本报告与结构化复核文件，未 push。
