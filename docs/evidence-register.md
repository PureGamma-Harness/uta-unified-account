# 证据库与本系统政策

2026-12-11 补充观察：[本轮报告与边界更正](official-rule-evidence-20261211.md) 和 [复核追溯表](../evidence/sources/official-20261211-review/traceability-reviewed.csv) 基于交付提交 `6f4cdf42`。首轮 8 个目标、10 个 unique URL 的终端正文合计 3,799,636B，八个 private 原文均与 receipt hash 相符；但默认 redirect handler 对两个中间响应执行未计数的无界 `fp.read()`，**首轮整体读取预算为 UNDETERMINED，预算验收 BLOCKED**。六项完整目标正文仅可作披露此缺口的窄文字观察；Binance PM 前缀截断和 SPAN 专页泛页面两项内容缺口保留。原 collector/receipts/原文冻结不改；新 collector 与同 8 目标计划仅供静态复核，**NO_GO、没有新 HTTP**。本次不改金融政策、不运行金融测试、不开启 PM、不取得负责人签字；所有未知外部参数为 `UNDETERMINED`。

随后独立 CODE 接受修正源码 `33b54e2b`，root 授权全新一次性 scope，先提交 GO plan `c45c8cd3` 再执行：02:26:33–02:26:40 UTC、10 requests/10 unique、显式 returned body 3,799,638B、无 Budget poison；collector1/记录器0。六项有限文档观察、Binance PM prefix 和 SPAN generic 两项 GAP 均经[独立 RAW/语义复核](official-new-scope-ba82-independent-raw-review.md)确认，冻结数据为 `ba82d5b6`，只在声明边界内接受。旧首轮与 v2 BLOCKED 历史保留，v3 原始 NO_GO 提案不改；一次性新 GO 已消费，不授权额外 HTTP、金融政策变更或生产上线。

## 2026-11-14 原有观察（按原记录保留）

远端代码证据补充：初次检出之后出现的 `main@f8d72ef` 已在本分支合并，其六条基准已原样复跑；[复跑报告](main-baseline-rerun.md) 更正了初始 checkout 缺少基准材料的时间线。新增场景 PM 与控制台保留为研究系统，不绕过认证交易链路的产品启用门槛。

观察日期：2026-11-14 UTC。首次拉取的 main 为 `30deff6`；没有获得客户账户、交易所后台参数、历史逐笔盘口或生产事故的授权数据。所有测试账户、资金、成交、借贷和压力场景均为合成数据。官方网页只用于理解接口和方法，不证明本项目复现了任何交易所的规则或实测行为。

原始网页的请求地址、重定向后地址、HTTP 状态、取证时间、字节数、SHA-256 和简短摘录保存在 [证据清单](../evidence/sources/official-20261114.json)。重新取证运行 `python tools/collect_sources.py --output /tmp/official-new.json`，人工比较后新增记录；不得覆盖旧证据或自动修改风险政策。哈希用于识别取得的文档版本，不是第三方时间戳或网页永久存档。

| 来源 ID | 核验结果 | 可以支持的结论 | 不支持的结论 |
| --- | --- | --- | --- |
| BYBIT-WALLET | V5 钱包字段文档 HTTP 200 | `totalEquity`、`totalWalletBalance`、账户 IM/MM 及可用余额是不同字段；手动借款存在新旧钱包口径变化 | 仅凭钱包净额重建全部资产负债、订单冻结或生产 PM |
| BYBIT-COLLATERAL | V5 抵押品文档 HTTP 200 | `collateralRatio` 已标注过时；阶梯抵押和平台资格、用户开关需要分别考虑 | 把单一折扣参数当成当前 Bybit 实际阶梯表 |
| BYBIT-BORROW | V5 手动借款文档 HTTP 200 | 借款是显式业务接口 | 未授权账户的借贷额度、自动还款与利息时点 |
| BYBIT-CHANGELOG | V5 变更日志 HTTP 200 | API 口径有版本变化，需要记录适用时间 | 所有历史口径向当前余额公式直接兼容 |
| BINANCE-PM | 官方 PM account 目录 HTTP 200 | `uniMMR`、`accountEquity`、`actualEquity`、IM/MM 有不同字段和单位 | 内部 `equity/MM` 与交易所风险率数值等同、风险恶化方向可互换 |
| BINANCE-PRO-SPAN | 官方 PM Pro account 目录 HTTP 200 | PM Pro 与 Pro SPAN 有各自账户信息接口 | 两者的风险单元、抵消规则及参数等价 |
| CME-SPAN2 | 官方方法页面 HTTP 200 | 市场、流动性及集中度风险需要可解释归因 | 本项目获得 CME 专有参数、通过清算所认证或复制 SPAN 2 |

查询错误也保留为证据缺口：Bybit `/v5/account/info`、CME `/risk-management/span-2.html` 最初返回 404；Binance 若干旧详情路径返回 HTTP 200 的通用首页。取证脚本因此同时检查语义标记，不能只凭 HTTP 200 宣称证据有效。当前采用的是清单中的有效页面。

## 冲突、未获授权与选择

1. 不将钱包净值视为原始总资产。客户资产、借款本金和利息独立保存；先对资产折扣，再扣全部负债。依据为本地规则 ACCT-002；不假设 Bybit/Binance 的字段可以无损互换。
2. 抵押阶梯、借贷限额、压力参数与风险隔离是本系统的版本化政策。未取得交易所逐账户参数时，所有合成默认值只用于测试，不标注为交易所参数。
3. 内部 `margin_ratio=equity/MM` 在 MM 大于零时越低越危险；MM 为零时返回 `null`。清算直接比较金额，不能通过风险率字符串判断。外部 `accountMMRate`、`uniMMR` 留在各自适配器命名空间，未完成口径核验前不自动映射。
4. 第一批纵向链路采用单节点、Cross、单一合成 USD 结算。USDT/USDC 实际结算、真实经典账户写入者失效证明、跨可用区复制和 PM 产品启用均是未关闭的验收项，不将合成 USD 当作已上线的稳定币产品。
5. 没有获得真实事故与历史深度样本。行情中断、跳价、脱锚、无流动性、磁盘满和重复回执用标明假设的合成场景复现。历史校准、样本外回测和真实交易所差分结果保留为缺口。

## 规则变更与签核

每次规则 PR 需要更新 [追溯矩阵](../evidence/rules.csv)，提供人工案例、实现与独立验证结果，并保留代码 SHA、配置版本、市场快照和命令 ID。量化风险组负责公式；独立验证组可以否决启用。工程 agent 的审查记录不替代金融规则负责人的真实授权签字、模型委员会批准或真实资金上线审批。
