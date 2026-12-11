# 历史查询必须早于首次 deadline

在公开组合源码 `03741af8` 上，112 项资金费专项测试通过。独立补充四个人工输入后，
发现参考模型拒绝、目标接受的完整响应分歧：`started=0`、`deadline=30000000`、
`attempts=revision=1`，历史 `last_dispatch` 与 highwater 同为 `30000000` 或
`30000001`，分别取普通与 sticky default 状态；请求仅观察、不发起新查询。
这四例不是原 1024 流的执行结果，也不是实际查询或账务行为。

`WaitRecord` 是调用方提供的历史。已有查询时间必须满足
`started <= last_dispatch <= highwater` 且 `last_dispatch < deadline`。
新增第二个边界校验，沿用 `dispatch_time_inconsistent` 错误，不改变错误类别、
资金计算、查询预算、首次 deadline、激活标记或真实派发行为。参考模型已有相同限制，
本次不修改参考、生成器、旧比较驱动或其原 1024 请求。历史数据的内部一致性校验
不证明查询真正发生，也不认证该历史。

| 历史 last_dispatch | 观察 now | 结果 |
| ---: | ---: | --- |
| 29999999 | 30000000 | 合法历史，DEFAULT_REVIEW，不增加查询 |
| 0 | 30000001 | 合法晚观察，保留历史查询与预算 |
| 30000000 | 30000000 | REJECT，不返回替换记录 |
| 30000001 | 30000001 | REJECT，即使 default 已为 true |

所有时间为整数微秒，first deadline 为 30000000；表中数据均合成。
已到 deadline 的观察仍可成功。只有已经声称在 deadline 或其后派发的历史被拒绝，
default 状态不能使不一致历史合法。边界也在 int64 最大时间验证。

## 验证、部署与回滚

新增五项回归定义覆盖直接 DTO、两个 wire 操作、普通/default 历史、合法晚观察、
完整 typed JSON、输入不变性与 int64 边界。修改后测试结果以绑定源码的后续记录为准；
本说明提交时为 NOT_RUN。独立规则与代码审查必须区分四例挑战、原流及新回归。

这是未接入金融权威的 D1 纯模型输入收紧，没有数据库迁移或能力启用。
`uta/funding_hold_pure.py` 的内容变化会改变完整运行代码身份；旧 code-bound authority
不能被自动接管或重新密封。使用新合成工程 authority 和匹配的完整运行目录验证。
回滚采用先前完整工程版本，保留失败证据；不覆盖确认命令、仓位、义务或分录。
D2、持久查询/outbox、真实 ACK、容量、灾难恢复和真实资金审批仍为 NO_GO。

## 独立首轮验证与发布

源码 `9644e62ccb11fcd6fe2ec41851884fbd119021bd` 已完成独立规则/代码审查
及首轮正常纯测试：117 项通过、零失败/错误/跳过；独立手写 16 例完整 typed
JSON 与人工预期一致。原 1024 流仍为 OK512 / REJECT414 / UNSUPPORTED98，
请求和两侧响应 hash 保持原值。精确命令、Python 环境、完整首轮输出及限制见
[独立评审](funding-hold-deadline-fix-independent-review.md)。

随后合入的 `42084c9a` 仅为规则、审查和合成证据；运行代码保持已测源码。
首次远端 push/PR CI 将独立记录，完整回归仍以具体提交和实际结果为准。
通用安装、分布式恢复、持续性能和金融启用并未由本次纯测试验证。

## 远端首轮记录

发布源码 `c2789847` 的首次 push48686483268 与 PR48686558382 均确认
attempt1；provider 共0成功/8失败，八个作业 runner_id=0、无步骤、无
测试日志或产物。一个代表 check-run 的公开注释明确说明账户因 billing
issue 被锁定，作业未启动；其他七项未逐项取得该注释。不能将这一轮
描述为源码单测失败，也没有远端117测试、运行代码或1024流验证结果。

原始 UNKNOWN 与后续 attempt/annotation 证据分别保留，独立 RAW 复核
`32f2d2de` 通过其限定取证范围。见[首次取证](reviews/pr72-first-ci-20261211.md)
与[独立复核](reviews/pr72-first-ci-independent-ops-20261211.md)。
后续仅增加这些文档与证据，未重跑首轮或改变已测运行代码。恢复远端验证
需要账户管理员处理 GitHub 账单锁定；生产与远端验收继续 NO_GO。
