# 2026-12-11 官方资料观察与读取边界更正

本批基于 `6f4cdf42efc9cc8cb3593a6c11742599c62a84df`，只更新文档与证据数据。没有修改运行时、本系统政策、产品开关、规则参数或真实人员签字。真实账户、行情与事故数据没有授权；现有本地规则案例继续仅指合成数据，生产状态仍为 **NO_GO**。

## 新授权 scope 已完成，独立 RAW/语义有限接受

修正后的 collector `33b54e2b` 通过[独立 CODE 审查](official-collector-33b54e2b-independent-code-review.md)后，root 授权另建一次公开文档采集范围。新 [GO plan](../evidence/sources/official-20261211-new-scope/request-plan-go.json) 先提交为 `c45c8cd3`，再使用相同 reviewed 源码 hash、相同 8 个 URL 与限额，向全新 private/output 路径执行**一次**；此前首轮与 v2/v3 NO_GO 提案均未改写。

实际 02:26:33.784–02:26:40.133 UTC、外层 6.349279444 秒，10 requests、10 unique URL，8 个终端均 HTTP200。显式 `read1(n)` returned body 总计 **3,799,638B**，两个中间重定向正文显式读取为 0，未出现 Budget poison；collector exit **1**、记录器 exit **0**。这只说明此次应用返回正文计数落在该限额内，不证明 OS/wire/TLS/parser byte cap 或 native 硬时限。实际 argv、UTC/monotonic 与退出码见[原始收据](../evidence/sources/official-20261211-new-scope/run-result.json)，逐页元数据与 hash 见[原始响应](../evidence/sources/official-20261211-new-scope/responses.json)。各页只记录 elapsed，未记录单页绝对 UTC；只主张外层收据的时间窗口。

七个终端 body 完整，但作者本地正文检查仍保留**六项有限文档观察、两项内容 GAP**：Binance PM 仍到达 2MiB，SHA 只标识截断前缀；Binance SPAN 专页仍为无目标 marker 的 HTTP200 泛页面。marker、标题、正文 hash 与窄解读见[作者评估](../evidence/sources/official-20261211-new-scope/assessment.json)，所有外部真实参数仍为 `UNDETERMINED`。八份提取可见正文与首轮一致；CME 两份 raw HTML 各增加 1B，不证明风险规则或参数改变。

新 scope 的 22 个 private 对象均有[独立 size/hash 清单](../evidence/sources/official-20261211-new-scope/raw-object-manifest.json)，raw 和全文不进 Git，目录 0700、文件 0600。公开仅新增短解读和 hash，没有新增第三方引文。[新追溯表](../evidence/sources/official-20261211-new-scope/traceability.csv)绑定同一套本地政策与既有 test ID；本次没有运行金融测试。随后[独立 RAW/语义复核](official-new-scope-ba82-independent-raw-review.md)接受冻结数据 `ba82d5b6`，保留两项内容 GAP 与全部声明边界：22 对象 size/hash/mode 匹配，8 raw 求和与 10 requests/10 unique 一致，八份旧 visible 逐字节相等。原作者 assessment 的待审标记及 collector 的 UNREVIEWED 字段按原始记录保留，终验结论只在独立报告中另记。独立审也注明无法从 dechunked snapshots 重放 headers/parser 状态、逐 read 长度或 wire traffic。此次一次性 GO 已消费，不能再次调用该计划；没有重试或额外 HTTP。

公开交付以集成基线 PR75 分支为 base，只增加文档、证据、取证工具及其离线测试；本系统 `uta/`、`tests/`、`tools/`、配置、workflow 和 `evidence/rules.csv` 不变。CODE 接受仅指源码 `33b54e2b`，RAW 接受仅指数据 `ba82d5b6`；后续交付 head 的文档提交不能冒称另一次源码或采集验收。人类金融和生产负责人签字仍 pending，生产 NO_GO；远端 CI 没有新的测试执行证明，提供者元数据不代表远端验证。

## 首轮冻结：预算验收 BLOCKED

恢复后静态复核发现，原 collector 只重写 `redirect_request`，默认 `HTTPRedirectHandler.http_error_302` 随后仍执行无 size 的 **`fp.read()`**，再递归请求下一页。两个中间响应的正文没有进入终端计数；**首轮整体实际读取量为 UNDETERMINED，不能声明满足 2MiB/16MiB 全读取预算，预算验收 BLOCKED**。原 README/计划/receipt 中暗示完整预算受控的文字仅作为原始记录保留，已由本更正取代；旧 README 的复跑命令不得据此执行。

[冻结清单](../evidence/sources/official-20261211-review/first-attempt-freeze.json) 保存原目录 10 个文件的 size/hash，并逐一核对 8 个 private 终端原文与原 receipt。原 collector、计划、stdout/stderr、receipts、assessment、追溯表和 private 原文均未覆盖或删除。[stdlib 静态记录](../evidence/sources/official-20261211-review/stdlib-static-review.json) 保存本机 Python 版本、模块 hash 与相关方法原文。没有补跑首轮，没有查询或操作旧 actor/PID。

## 计划、实际响应与缺口

原计划固定 [8 个目标 URL](../evidence/sources/official-20261211/request-plan.json)，声明每页 2 MiB、总计 16 MiB、socket timeout 30 秒并检查正文循环时限、零重试；上述 byte cap 实际只约束显式终端正文循环，未覆盖默认 handler 的中间响应 drain。仅 HTTPS 官方文档，保留系统 proxy 与默认 TLS 证书验证；不添加客户认证或 Cookie handler，不调用客户 API，不运行文档中的示例请求。重定向限制在三个指定官方主机，禁止 URL 用户信息、query 与 fragment，最多 10 个 unique URL；这不等于原实现已经证明总请求或全层读取预算。

2026-12-11 01:42:49–01:42:58 UTC 实际取得 8 个响应、10 个 unique URL（含两次第一方重定向），共 3,799,636 字节；最长单次请求 3.159 秒。全部 HTTP 200，但不代表全部取证有效。collector Python exit **1** 表示保留两项证据缺口；后续 shell 记账命令 exit **0** 仅表示保存 stdout/stderr/退出码成功，不能当成正文核验通过。完整 [响应记录](../evidence/sources/official-20261211/responses.json) 保存 URL、UTC、HTTP 状态、字节数、捕获正文 SHA-256、完整性及短摘录；[run-result](../evidence/sources/official-20261211/run-result.json) 分别记录两层退出码。

| 来源 | 捕获字节 / 完整性 | 允许的窄结论 | 保留的缺口 |
| --- | --- | --- | --- |
| Bybit V5 wallet | 83,321 / 完整 | 钱包的 `accountMMRate`、`totalEquity`、`totalWalletBalance` 是分别命名的字段；权益摘录注明 USD 估值 | 不能从钱包净额恢复全部总资产、负债与冻结；账户资格和完整模式适用性未验证 |
| Bybit V5 collateral | 65,416 / 完整 | 平台资格与用户开关分别表达；`collateralRatio` 弃用说明注明 2025-02-19 后不准确 | 真实阶梯、币种资格、用户开关状态与校准为 `UNDETERMINED` |
| Bybit V5 position | 92,922 / 完整 | portfolio margin 的风险档字段有明确特例 | `riskId=0` 不能解释为零风险或零 MM；未验证外部 PM 清算触发、次序与幂等 |
| Binance PM account | 2,097,152 / **截断** | 前缀出现账户字段及 `/papi/v1/account` 文本 | **触及 2 MiB 限额**；SHA 只标识已捕获前缀，不是完整页面版本。完整接口及参数仍未核验 |
| Binance PM Pro account | 1,002,238 / 完整 | 完整目录分别命名 PM Pro v1 与 PM Pro SPAN v2 账户接口，后者限定 SPAN 用户 | 接口分别存在不证明公式、单位、风险抵消或参数相同 |
| Binance PM Pro SPAN 专页 | 87,851 / 完整但泛页面 | 只能确认请求与重定向可达 | **HTTP 200 通用页面，目标 marker 为空**。Pro 目录的独立观察不能关闭此专页缺口 |
| CME SPAN overview | 185,953 / 完整 | SPAN 公开方法使用情景风险分析描述 performance bond 要求 | 不提供本系统可直接使用的产品参数、许可或认证 |
| CME SPAN 2 methodology | 184,783 / 完整 | 市场、流动性与集中度风险概念可追溯 | 专有参数、完整产品适用表、校准与认证为 `UNDETERMINED` |

六项完整且含目标正文的页面只支持披露整体预算缺口后的窄文字观察，不证明交易所生产行为。两项内容缺口原样保留，没有加大限额、替换结果或额外抓取。不同日期正文 hash 变化不证明金融规则变化；截断前缀不能与旧全文 hash 作版本等同判断。原有 2026-11-14 记录不覆盖，详见 [逐来源差异表](../evidence/sources/official-20261211-review/source-difference-review.csv) 与原样保留的 [首轮评估](../evidence/sources/official-20261211/assessment.json)。

## 来源到本系统政策的追溯

[复核 CSV 追溯表](../evidence/sources/official-20261211-review/traceability-reviewed.csv) 和同内容 [JSON](../evidence/sources/official-20261211-review/traceability-reviewed.json) 分别列出来源、适用产品与模式、接口命名/日期、币种单位与精度、本地版本政策、冲突/未知以及既有 test ID，并逐行补上预算状态、文字使用边界和零账户组件差异。18 个唯一 test ID 均从基线 Git object 用 AST 确认类与方法存在，记录 blob ID 和行号；[静态核对结果](../evidence/sources/official-20261211-review/test-id-static-verification.csv)不代表本次运行这些测试。本次没有运行金融测试或校准交易所参数。

- Bybit 钱包/抵押材料关联 `ACCT-002/004/005`、`RISK-001`：资产、现金、本金和利息分开；先折扣资产、再全额扣负债，是本地明确政策。抵押边际阶梯与贷款 LTV 也属于本地选择，不能用弃用字段填充真实参数。
- Binance PM 材料关联 `RISK-002`、`NUM-RATIO-001`：本地 `E/MM` 是无量纲展示，half-even 34 位有效数；清算与恢复依据精确金额。交易所 `accountMMRate`、`uniMMR` 的分子/分母、恶化方向、门槛和抵押口径不直接映射，均留在外部命名空间并标 `UNDETERMINED`。
- PM Pro、SPAN 与 CME 材料关联 `PM-001`：`max(worst_loss, floor)+liquidity+credit`、风险单元及不自动抵消是本地参考规则，不能描述成已核验的 SPAN 公式。PM、期权、逆向、交割、保险基金及 ADL 的既有启用门槛不变。
- 外部字段为 `string` 不能推出金额 scale 或舍入方向。本地 codec 18 位与交易/存款入口最多 8 位是不同契约；PNL floor、累计费用 ceil 与严格 minor-unit 上限依本地数值契约，不冒充交易所政策。

还须保留组件适用边界：Cross 参考计算器把 `E=MM=0` 判不安全；持久 supervisor 对无仓位、无负债的零账户判 `NORMAL`。两者分别由 `test_maintenance_equality_is_unsafe_even_with_zero_mm` 与 `test_flat_zero_account_is_normal_and_flat_negative_equity_is_bankrupt` 覆盖。`MM=0` 时展示比率为 `null` 不是统一的触发规则，资料刷新不会把这两项既有政策合并或改写。

## collector 修正提案与独立 CODE

原 v2 候选 `b033c7f9` 已由[独立审查](official-collector-b033-independent-code-review.md)判 **BLOCKED**：标准库 `read1` 可在 Content-Length 未满足时返回空值，被误判全文；计数契约异常后，共享 Budget 未阻止下一目标继续 open/read。原 v2 源码、NO_GO 计划及 19-PASS 作者日志原样保留，它们未发现这两项问题，不能当作 v2 验收。

[v3 新源码](../evidence/sources/official-20261211-v3-proposed/collector_v3.py) 和 [同 8 目标的新计划提案](../evidence/sources/official-20261211-v3-proposed/request-plan-proposed.json) 仅供独立静态审查。提案的 `execution_status=NO_GO`、`network_authorized=false`，入口在创建 opener 或输出目录前拒绝；须由 root 与独立组审查后另建授权 scope，不能原地改写此提案或首轮材料。

新实现覆写 301/302/303/307/308 handler，直接返回当前响应。manual redirect 关闭中间响应而不读正文，下一次请求单独记账；不经过原 handler 的隐式 drain。上限为 8 个目标、**总请求和 unique URL 各最多 10**、每目标最多 3 次重定向、终端每页 2MiB、显式终端读取总计 16MiB、零重试。仅三个官方主机的 HTTPS 文档路径；保留默认 TLS 验证与系统 proxy，不新增客户认证、Cookie handler 或客户 API 调用，不读取或记录 proxy 值。

计数只覆盖显式 `HTTPResponse.read1(n)` 返回的 body bytes，迟返数据先计数再判超时。它不覆盖 OS、wire、TLS、HTTP header/parser 缓冲区的全层 bytes。每目标在首次请求前建立绝对 monotonic 30 秒逻辑 deadline，open/read/close 前后检查并禁止继续推进；传给 socket 的 remaining timeout 不能中断已在执行的 native call，**不证明硬 wall-time deadline**。未知 transport、编码、类型、HTTP 错误、正文到顶或超时均保留 GAP。

v3 仅接受 exact stdlib `HTTPResponse`，先核对 Content-Length、chunked 或 close-delimited framing；EOF 后还须满足已知长度和 parser 完成状态，不能仅凭空返回称全文。未知 transport/framing、read 异常、未知返回类型或 oversized 返回会 poison 共享 Budget，后续目标在 open/read 前拒绝；超长返回的已知实际 bytes 仍先记账。正文完整性不自动关闭 generic 页面等内容缺口。

[25 项离线测试原始输出](../evidence/sources/official-20261211-v3-proposed/offline-tests.stderr.txt) 全部通过，覆盖真实 stdlib HTTPResponse + BytesIO 的三类完整 framing、Content-Length 提前 EOF、chunked 截断，以及 poison 后第二目标零 open/read；同时保留 redirect、计数、deadline 与 NO_GO 断言。首轮新 fixture 缺 flush 导致的三项失败日志另保留，修正 test stream 后通过。没有 HTTP server 或真实网络执行；这些测试不构成 native 总时限或 wire byte cap 证明。

## 原文保管、撤回与回退

原始 HTML 和提取的全文只放在本次新建的私有目录（0700），不提交 Git。公开目录只包含计划、接收元数据、短摘录、摘要和追溯资料；未发布完整网页、追踪 token、客户记录或凭据。SHA 用于识别实际捕获的字节，不是第三方时间戳或永久网页存档。本文未取得金融、流动性/保险或生产负责人的签字。

首轮 [README](../evidence/sources/official-20261211/README.md) 的复跑文字是被冻结的历史提案，本次不授权执行。上述一次性新 scope 已消费；未来如另建范围，仍须独立静态 review 与 root GO，使用全新 private/output 路径。不得覆盖旧结果、运行页面中的客户 API 或 profile 命令。任何后续观察中的正文空壳、HTTP 错误、超限或日期变化均须另记，不能自动更改 `evidence/rules.csv` 或运行时配置。

资料撤回时先在新的文档提交把对应 assessment 标为 `WITHDRAWN`，记录 UTC、来源 ID、原因及受影响追溯行；保留原 URL/响应状态/hash 和本次失败历史。停止把该来源用于后续参数依据，检查引用它的规则/测试说明；外部行为仍未核验的部分维持 `UNDETERMINED`，不以解释补齐。若需改变任何金融政策，另走负责人和独立审查流程。

私有原文的保留或删除由资料所有者按授权决定：先按该 private scope 的 `raw-object-manifest.json` 核对确切文件和 hash，记录撤回/删除凭证，不能删除其他 scope 或用 Git 历史重写掩盖此前观察。此处只提供手册，没有执行删除。文档回退使用新的 revert 提交，保留旧证据祖先；不修改真实账务、规则参数、已确认成交或产品开关。
