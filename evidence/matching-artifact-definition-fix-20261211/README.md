# 原生 descriptor 的 credit artifact 修复

`1e41bd4f` 的选择回归虽通过，新增身份记录仍使 `credit_code_artifact()` 因 unsupported loaded financial constant type 失败。[独审首失败](../../docs/matching-artifact-registry-independent-finding.md)及该候选结果保留在祖先 `4c6a09efcafb94d5514b94eeec9d80d38849e1f1`；先前 47 项撮合/重放通过不代表 artifact 可用。

修复只在既有 `uta/credit_artifact.py` 增加确定、静态、精确类型的 builtin descriptor 表示。property 保存访问器函数/code/defaults/closures 及静态 doc；staticmethod/classmethod 保存所包函数；getset/member descriptor 保存静态 owner 与 name。不调用 `__get__`、getter、repr 或未知对象属性钩子；未知自定义 descriptor/元类及超过原深度 16 的循环结构仍拒绝。原生记录及其导入别名全部纳入 loaded constants，不改名、不加入 `_LIVE_GLOBALS`。

[`synthetic-artifact-fix-result.json`](synthetic-artifact-fix-result.json) 保存精确命令、dirty 源码摘要、每次首结果与私有日志摘要。本阶段执行 HEAD 为 `4c6a09ef`，有修复源码；不把命令写成执行于后来形成的作者提交。

本阶段最终通过 **31 项静态测试**：6 项新增 artifact 回归、18 项既有 credit artifact、4 项 v2 code binding、3 项既有 enum/lease-tag 静态 identity 用例。它们不创建数据库、不启动 actor、不探测既有 authority。新增回归还明确验证：guard root 改变导致旧 artifact 被 `assert_current_credit_artifact` 拒绝；root 不能被 live 排除；未知 descriptor 包装、循环 list/dict/property 闭包有界失败且不执行钩子。

首次新回归失败保留；第二次有一处 fixture 自身在构造 hostile property 时读取 doc，发生在被测 serializer 之前，纠正后再次运行并保留各阶段日志。独立报告脚本首次误将 native roots 数量固定为 9；实际还包括 matching 的四个导入别名，共 13 个，故报告断言失败。该 harness 结果单独保存，随后脚本输出全部实际 roots 并通过构建、校验及回读，不把 harness 错误记成生产 artifact 错误。

从仓库根目录可运行：

```sh
python -m unittest discover -s tests -p 'test_matching_native_artifact.py' -v
python -m unittest discover -s tests -p 'test_credit_artifact.py' -v
python -m unittest discover -s tests -p 'test_credit_v2_code_binding.py' -v
python evidence/matching-artifact-definition-fix-20261211/build_summary.py
```

三项原 enum/lease-tag 静态用例的完整限定名与精确 `python -c` 命令列在 JSON。这里没有重跑完整 release、47 项撮合集或性能测试；独审在 `1e41bd4f` 实跑的 47 项、原反例关闭与 native 三笔差分继续只归属于该来源。当前阶段改变 credit artifact，另外四个运行时文件的内容与 `1e41bd4f` 相同。

新的完整 runtime inventory 仍有 67 个文件（66 Python 加 dashboard），相对公开基线变更 **5 个**：matching、service、storage、decision_audit、credit_artifact。完整 inventory 的 hash 和五个新文件摘要见 JSON。外层 credit manifest format 1 未变，旧记录仍可按原 retained 结构读回；新增静态内容与 source hash 改变 actual credit identity，旧 artifact/capability/seal 不能自动采用或重封。

decision artifact 的 66 文件源码清单完整；其 loaded-engine 维持原九个 risk/replay 模块，不认证全部 matching loaded helpers。credit 的既有固定范围包含 matching 并指纹这些 helpers 和 13 个原生身份根。未扩大 decision 范围、金融权限或产品模式。

本作者修复须独立组复审；没有 fullsuite、startup、lease/PID 故障、既有 authority 探测、真实 venue、benchmark、TPS、部署、push 或金融签字。回滚先停写与一致备份，再按既有 fencing 规则切回公开基线 `03741af` 扫描版本；不能选择已阻断候选作为已修复目标，或删除已提交财务效果。
