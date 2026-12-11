# 组合 copy cache 修复后续独审

对 `4cb8feb875324ed6c642ff3485ab977abc3ecd60` 的增量结论为
**PASS_COPY_CACHE_DELTA_CODE_AND_OBSERVED_PURE_TESTS_ONLY**；81项只读核对见
[结构化报告](evidence/combined-engineering-20261211/copy-cache-followup-review.json)。
这不改变2b唯一完整suite的 **2369 tests /15F /0E /0skip，outer exit1**。13项native
eligibility失败与另2项旧rev2 source-binding失败仍保留；`601d7373`只属于其明确的
历史静态范围，不能作为全套通过。

现有 `test_managed_liquidation.py` 在94行保存router原service，168行copy service、
170行copy ledger。03d首轮纯对象诊断记录nativeTrue，service copy给原类新增
`__slotnames__`后变False，ledger copy又给ledger原类新增同名cache，其他三类无增项。
这与stdlib copyreg逐类缓存机制及冻结raw namespace检查一致。原fullsuite worker没有
保存实际namespace，不能把此后纯诊断写成那个历史worker的逐项var观测。

03d invocation的 `capture_source_sha256`实际pin的是capture.py包装器，并非被调用
diagnostic脚本。本组最初将其误认为目标脚本hash而触发准备断言，已在JSON保留。
本组核验wrapper pin、原stdout/exit/runtime hash，并只读审查当前diagnostic脚本，
分别记录其现有hash与该历史字节绑定限制，没有改期待去追绿。

4cb仅在ExchangeService和DurableLedger类定义中各预置空list，再执行原有定义期身份
冻结。原matching gate、namespace/descriptor身份比较和2b全部原pure断言字节未变；
新两项纯测试覆盖service+ledger copy前后完整namespace/loaded identity，以及两类
slots子类的copy内容和scan fallback。没有忽略属性、live recapture或构造金融状态。
Database的2b修复保持原样；没有猜测性修改未出现copy路径的Matcher/DecisionAudit。

67份runtime逐项Git blob/作者worktree/freeze一致，新runtime digest为
`00d8bd43…252dedf`；两种artifact的66份Python source map独立重算为
`6227cc5c…ffcf4faa`。作者本轮唯一最小pure module10项实际PASS，outer0/0.952秒，
原stderr hash和source unchanged已核对；本组没有重复执行任何测试或SQL。

当前durable_process仍为956e19源码，旧rev2 pin9b346不变，因此4cb不恢复旧native
shared-gate fault资格。后续独立rev3仅能做SOURCE/pure预检；worker、SIGSTOP/kill、
旧fault/H1/custom probe及fullsuite均未由本组执行，实际native资格仍PENDING。
此处只接纳copy修复的静态与有限pure范围，完整suite、安装包、容量、部署及生产仍未通过。
