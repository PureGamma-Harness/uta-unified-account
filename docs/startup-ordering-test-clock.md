# 启动 writer 排序测试使用独立 lease clock

PR65 的公开首轮 Python3.11 失败发生在受协调 writer 退出期间。日志记录
`renew_return` 到 `lease_expired` 约511ms，其中退出 writer 区间约300ms；
该正例 fixture 的 lease 为400ms。公开观察不能区分具体 SQLite COMMIT、
关闭连接或调度停顿，也不能据此认定运行时提前错误拒绝。到期拒绝应保留。

本改动只修测试准备：协调 writer 的正例从首次 acquire 起使用线程安全的
受控整数纳秒 clock，真实 SQLite 持锁、keeper thread、80ms pause、
400ms TTL、约33ms busy timeout 和全部断言仍在。这样把该正例的租约有效性与不可控存储/调度耗时分开验证。运行时的真实 gate
超时、startup deadline、线程等待与清理预算仍保留；本改动不保证任意调度停顿下
测试都能成功，也不把正例通过解释为物理400ms服务时限保障。

新增精确 expiry 边界用该 clock 推进400ms，仍须由原运行时守卫拒绝并
回滚写入；原 native-clock 550ms 到期拒绝和未协调 producer 的真实 SQLite
BUSY 负例原字节保留。共享 fixture 的默认 clock 仍为 None，其他调用保留
原 clock 选择，注入仅用于两个明确测试。没有修改任何 uta 代码或 lease规则。

本变更只涉及普通仓库单测准备。新测试需独立源码审查及正常定向单测
之后才能报告通过，本说明提交时 NOT_RUN。部署及回滚仅增加/撤回测试与
说明，无金融配置、schema、权限或运行代码身份变化。已有经济历史不变。
生产、真实时间 SLO、容量与资金上线门槛继续 NO_GO。

## 独立常规单测结果

源码 `72e86c1ef2e3a81cb67e478bed8b549f81c10fab` 已完成另一组静态审查，
其正常仓库命令 `python -m unittest -v tests.test_startup_write_contention
tests.test_owned_startup` 首次运行21项通过、零失败/错误/跳过，Python3.12.14。
具体命令与完整输出见[独立报告](reviews/startup-ordering-72e86c1-independent.md)。
所有 uta blob 与基线相同；原 real-clock expiry 与 BUSY 两个负例的测试体
字节未改变。后续合入审查/说明也不改变已测测试代码。

此结果不诊断原 CI 的存储或调度根因，不表示真实 lease 时间保障。
远端验证单独记录；最近的仓库 CI 有账户账单锁定导致作业未启动的记录。
