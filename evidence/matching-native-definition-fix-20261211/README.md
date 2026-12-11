# 撮合原生身份定义时修复

此目录保留 `1e41bd4f` 的历史作者验证。该候选后来因 [credit artifact 无法构建](../../docs/matching-artifact-registry-independent-finding.md)被第二次阻断；选择回归的通过不覆盖该集成失败。后续 [artifact 修复证据](../matching-artifact-definition-fix-20261211/README.md)单独记录第五个运行时文件与新静态回归，原 JSON 不修改。

旧候选 `c97e74dae74c81e4ab841be34a7a1fec26860e85` 因[独审反例](../../docs/matching-preimport-independent-finding.md)阻断，反例与首结果保留在祖先 `2b82bc3eae905733fbbfe669a6caf35e2d5fe056`。旧 41 项通过没有覆盖首次导入前类扩展，不代表该问题已闭合。

修复在 service、storage、decision_audit 各模块完成类定义时记录原始类对象与完整 namespace/raw descriptors。matching 验证原始键与 descriptor 身份，不再把后来可变的类现态采成原生；比较过程中不执行 property getter。修改、添加或删除类属性、实例覆盖及子类会回退扫描。clock code 从保存的原始构造器取得，导入前非 function callable 构造器替换不会导致 matching 导入期读取不存在的 `__code__`。

[`synthetic-fix-result.json`](synthetic-fix-result.json) 单独记录修复结果：

- 6 项新增 fresh interpreter 回归首次通过，覆盖导入前 `_apply_fill` 插单、现有/新增 property、方法改 property、Database/DurableLedger/DecisionAudit 类方法替换、Matcher 新 descriptor、非 function 构造器，以及正常原生默认路径仍可启用队列。
- 插单反例的旧扫描与修复候选均明确回退 scan、确认 2 笔；完整初态、返回结果与完整后态一致，strict verify 与独立 reconciliation 通过。公开 JSON 包含这次新 source 的精简四侧摘要与结果，原失败没有被覆盖。
- 正常合成验证为 matching 33 项（含上述 6 项）和 reconciliation 14 项通过，共 47 项。此补充结果不能代替新增反例回归或独立组复审。

精确重现命令，从仓库根目录运行：

```sh
python -m unittest discover -s tests -p 'test_matching_preimport.py' -v
python tests/fixtures/matching_preimport_case.py class-fill
python -m unittest discover -s tests -p 'test_matching*.py' -v
python -m unittest discover -s tests -p 'test_reconciliation.py' -v
```

命令发生时 HEAD 为 `2b82bc3e`，工作区有修复；JSON 记录每个阶段的 dirty source SHA-256，不声称运行于后来形成的作者提交。首次新增回归之后的排版整理改变 matching 文件摘要，后续 matching 33 项重新覆盖新增回归并绑定最终 runtime 内容。最早作者修复复现的历史摘要另存，不把中间排版前内容误标成最终 source。

当前相对于公开基线有 **4 个运行时文件改变**：`uta/matching.py`、`uta/service.py`、`uta/storage.py`、`uta/decision_audit.py`；全部 67 个运行时文件未增删。完整 inventory 的摘要及四个新文件 hash 见 JSON。不能继续套用旧候选“只改 matching 一个文件”的 inventory；service/storage/decision_audit 影响 source engine/artifact/authority 绑定，须重新核验，不自动 adopt/reseal、复用旧 capability 或历史 engine 身份。

本轮没有 fullsuite、startup、lease/PID 故障、既有 authority 探测、venue 或 benchmark；无 TPS 声明。正常 code rollback 应先停写、备份并按既有 fencing 规则切回公开基线 `03741af` 扫描版本，不能把已阻断 `c97e74da` 当成已修复目标，也不能删除财务效果。作者修复尚待独立组复审；本目录不提供生产启用或金融签字。
