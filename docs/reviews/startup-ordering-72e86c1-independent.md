# 启动排序测试 72e86c1 独立审阅

结论：**SAFE_FOR_REVIEW**。冻结源码 `72e86c1ef2e3a81cb67e478bed8b549f81c10fab`，tree `f286ab5aadb3d525db5f55e7176ec99e6d66271a`，父提交 `03741af89c7848e18d29f0b4848f2098d00a7d97`。未发现本次普通单测 fixture 改动的待关闭 CODE 问题。生产、物理租约 SLO、容量与真实资金启用仍为 **NO_GO**。

## 静态源码与因果边界

精确 delta 只有四个路径：`tests/test_owned_startup.py`、`tests/test_startup_write_contention.py`、`docs/startup-ordering-test-clock.md` 和 `evidence/rules.csv`。全部 `uta/` Git blob 与父提交相同，没有运行时守卫、金融政策、schema、权限或参数变更；本审阅没有修改作者源码。

`OwnedStartupTests._fence_clock_ns` 默认 `None`，作为显式参数在 `_CommitFaultDatabase` 构造时传入，早于首次 enable/acquire。正例与新增精确 expiry 测试各创建自己的 `ControlledLeaseClock` 实例，只有这两个 fixture 实例覆盖该值；其他实例保持原 `CLOCK_BOOTTIME` 选择。`Database.for_writer` 和 `_OwnedStartup._renew` 都浅拷贝数据库对象，因此 acquisition、金融事务和 keeper 使用同一个受锁保护的 callable。clock 的读取和非负整数推进持有同一 `Lock`，并不在 clock 锁内执行 SQLite 操作。

正例仅将租约时间与真实持锁/线程排序分开：fixture TTL 仍为 0.4 秒，持锁后的 sleep 仍为 80ms，keeper busy timeout 仍按 `min(database.timeout, lease_seconds/12, .1)` 取值；确有 keeper renewal 请求的断言、原事务和完成后的断言均保留。新精确到期测试在普通仓库事务体中推进 400,000,000ns，仍由未改动的 `lease_expired` 守卫拒绝并回滚插入，随后 `finish` 失败、`_finished` 为 false 且 fence inactive。没有设置运行时 hook 或放宽到期相等条件。

原 `test_owned_financial_writer_past_actual_expiry_still_rolls_back`（真实 sleep 550ms）和 `test_uncoordinated_producer_writer_busy_is_still_technical_poison`（真实 SQLite BUSY）的方法体逐字节与父提交相同，分别 SHA-256 `9f1a180a3d2234a6f366393193ce8410e62b1c4b8ca1f34399412782fefc21b8` 和 `e6a9dd4484bd887490ed46dec43519ffc22282ac41ca59619bd3149209999edd`。`test_owned_startup.py` 的 16 个既有测试方法体全部未变；只为共享 fixture 增加可选 clock 传递。详细源码散列与方法身份见 [source review](../evidence/startup-ordering-72e86c1-independent/source-review.json)。

公开 PR65 原失败的约 511ms renew-to-expiry 与约 300ms writer-exit 观察支持拆分该测试的两个因果维度，但不证明 fsync、COMMIT、连接关闭或调度中的具体根因。本次没有新增延迟诊断实验。运行时 gate、startup deadline、keeper real-time 调度、线程等待与清理预算仍使用真实时间；受控 lease clock 不保证任意真实停顿下测试成功，也不证明物理 400ms 服务时限。

## 首次正常定向单测

在新独立 scope、Python 3.12.14 / SQLite 3.53.1，只运行一次：

```sh
python -m unittest -v tests.test_startup_write_contention tests.test_owned_startup
```

实际为 **21 tests / 0 failures / 0 errors / 0 skips**，unittest 5.249 秒，exit 0。包括新 equality 到期拒绝、原 native 550ms 到期拒绝、producer BUSY、正向排序，以及既有 deadline、损坏和未知续租结果拒绝。命令前后 tracked 工作树均 clean，输入与临时数据库由原单测创建，线程由这些测试持有。

[执行计划](../evidence/startup-ordering-72e86c1-independent/plan.json)、[结果与环境](../evidence/startup-ordering-72e86c1-independent/result.json)、[完整 stderr](../evidence/startup-ordering-72e86c1-independent/stderr.txt)、[stdout](../evidence/startup-ordering-72e86c1-independent/stdout.txt) 与 [结构化审阅](../evidence/startup-ordering-72e86c1-independent/review.json) 保留首次结果。stdout 为零字节，stderr 为 4,084 字节，SHA-256 `3a32076be9cbe5fe81487b059567f21308ff574c867dabf9efcc359353e7498d`。未重复求绿，未运行 full suite、旧 CI、长稳、性能或自定义暂停/probe，未访问旧 actor、数据库、PID 或鉴权路径。

该结论仅支持继续普通 Draft 审阅与集成验证，不代替全套回归、跨版本 CI、独立 RAW、安装后新组件功能或生产门槛。作者说明中的 NOT_RUN 是冻结提交时状态，本报告单独记录之后取得的独立首轮 21 项结果。此提交只增加审阅文档与证据，本地保留，不部署、推送、发布或合并。
