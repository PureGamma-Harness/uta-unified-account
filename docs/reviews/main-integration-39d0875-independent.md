# main 集成文档修复独立 CODE 复核

结论：**SAFE_FOR_REVIEW，限本次 CODE 范围；生产仍 NO_GO**。复核源码为 `39d0875efbde5dcc614a763ceb0a70a1d3623926`。`e68175f` 的 [BLOCKED 首审](main-integration-e68175f-independent.md) 及提交保留，不改写为通过。

作者在 `ec1c285476dfa2938cf007c0c65ffe1432ba5980` 独立修复 `_claim_authority` 文档冲突：空文件/缺表可能被补建，与现有同名视图/缺列/错误 authority 会被拒绝分列说明，并明确不证明完整约束、文件身份或历史。该表与 `uta/store.py:153–168`、架构说明一致，首审阻断已关闭。

随后 `39d0875efbde5dcc614a763ceb0a70a1d3623926` 在验证文档顶部明确本节研究入口与独立内存示例范围，并把无认证 HTTP 和无凭据存储说明限定到研究 `serve` / `lab`；认证 `exchange` 与 managed v2 链接至各自契约。此修正关闭先前非阻断的范围歧义，不新增认证能力。

通过 Git blob 差分确认，从初审 `e68175f` 至本次复核源码，`uta/` 和 `tests/` 完全相同；累计变化仅为文档与 `evidence/integrations/main-20261211/` 记录。因此首审的 14+3 定向测试、2,050 个有理数差分、14 个紧凑极端指数、282 次 caller-context 检查和 15 个公共输入边界仍绑定同一运行时/测试字节。没有为纯文档修复重复运行测试。两份被修改文档的全部本地文件目标已用冻结 Git tree 逐项确认存在。

完整提交链、最终 tree、被读源码散列及链接检查见 [复核记录](../evidence/main-integration-e68175f-independent/final-doc-fix-review.json)。中间新增的集成日志仅做 Git 路径/对象范围核对，本 CODE 审阅没有读取或审计其 RAW 内容，不背书完整 suite 或执行结论。

当前没有本次 delta 的待关闭 CODE 发现。SAFE 只表示适合继续 Draft 审阅与后续验证；完整回归、独立 RAW、跨版本 CI、安装后新组件功能、D2 金融集成、真实查询与 ACK/outbox、四侧对账、复制恢复、持续容量、长稳和真实资金审批仍是独立门槛。没有部署、推送、发布、合并、访问旧 DB/PID 或执行鉴权探针。
