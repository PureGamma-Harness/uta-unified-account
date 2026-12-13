from pathlib import Path
from hashlib import sha256
import csv,json,shutil,subprocess
scope=Path('/workspace/uta-integration-20261211-evidence')
root=Path('/workspace/uta-main-integration-20261211')
assert Path.cwd()==root
source='8af7584c0a2fb184246a492b1913c17301966bd8'
assert subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()==source
assert subprocess.run(['git','diff','--quiet','HEAD','--']).returncode==0
first=json.loads((scope/'final-fullsuite/summary.json').read_text())
last=json.loads((scope/'complete-checkout-fullsuite/summary.json').read_text())
inv=json.loads((scope/'61-complete-checkout-pretest-inventory/source-inventory.json').read_text())
assert first['code_commit']==last['code_commit']==source
assert first['failures']==1 and first['errors']==7 and not first['passed']
assert last['passed'] and last['source_unchanged'] and last['tracked_source_clean_before'] and last['tracked_source_clean_after']
assert not inv['missing_tracked_paths']
for name,digest in inv['runtime_files'].items():
 assert sha256((root/name).read_bytes()).hexdigest()==digest,name
for name,digest in inv['standard_runner_files'].items():
 assert sha256((root/name).read_bytes()).hexdigest()==digest,name
post={'tested_source':source,'tested_tree':inv['tree'],'runtime_files_equal_after_tests':True,'standard_runner_files_equal_after_tests':True,'runtime_tree_sha256':inv['runtime_tree_sha256'],'standard_runner_source_sha256':inv['standard_runner_source_sha256'],'production_approved':False}
(scope/'posttest-source-identity.json').write_text(json.dumps(post,indent=2)+'\n')
dest=root/'evidence/integrations/main-20261211'
selected=('17-targeted-safety','18-targeted-context-api','27-corrected-funding-v3','28-demo','29-scenario','30-reservation-formal','34-runtime-environment','49-final-pretest-inventory','50-final-fullsuite','60-materialize-complete-tracked-tree','61-complete-checkout-pretest-inventory','62-complete-checkout-fullsuite','63-final-demo','64-final-scenario','65-final-reservation-formal')
for name in selected:
 shutil.copytree(scope/name,dest/name)
shutil.copytree(scope/'final-fullsuite',dest/'first-sparse-fullsuite')
shutil.copytree(scope/'complete-checkout-fullsuite',dest/'complete-checkout-fullsuite')
(dest/'tools').mkdir()
for name in ('run.py','inventory.py','finalize_evidence.py'):
 shutil.copyfile(scope/name,dest/'tools'/name)
for name in ('bootstrap.md','posttest-source-identity.json','post-fullsuite-profile-scope.txt'):
 shutil.copyfile(scope/name,dest/name)
compact=lambda value:{k:v for k,v in value.items() if not k.startswith('source_sha256')}
summary={'scope':'fresh public source integration only','tested_source':source,'tested_tree':inv['tree'],'main_merge':'e68175fb5b4c29d12c1ec3468dba62ec11540967','funding_review_source':'42084c9a3f7c3132d331deda2bfcf713fc5dbd23','ci_recovery_source':'8f1054f495219ca2aaefb8b2d0cac0182c828c6b','first_sparse_fullsuite':compact(first),'complete_checkout_fullsuite':compact(last),'tracked_file_count':inv['tracked_file_count'],'missing_tracked_paths':[],'runtime_tree_sha256':inv['runtime_tree_sha256'],'complete_checkout_standard_runner_source_sha256':inv['standard_runner_source_sha256'],'codebound_source_digest':'cb25bfc448d35e55a3c748f6c917cde98363bc230dab5085e7a1fb46632eaff8','production_approved':False,'performance_claim':False,'old_actor_or_database_access':False,'source_or_test_fixes_after_fullsuite':False}
(dest/'integration-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
(dest/'README.md').write_text(f'''# Fresh integration validation scope

Tested source: `{source}`; tree `{inv['tree']}`. This is a Draft review candidate, production `NO_GO`.

| Run | Input scope | Result | Raw evidence |
| --- | --- | --- | --- |
| First funding selection | incomplete sparse design fixtures | 118 tests; 40 errors; exit 1 | [first raw stderr](21-fresh-funding-v3/stderr.txt) |
| Corrected funding selection | exact tracked v2/v3 schema and manual fixture files | 118 tests passed; 1024 full-field cases matched | [raw log](27-corrected-funding-v3/stderr.txt), [field stream](27-corrected-funding-v3/stdout.txt) |
| First full suite | sparse checkout omitted two `20261114-v1-*` archive dirs and stability profiles | {first['tests_run']} tests; 1 failure; 7 errors; {first['duration_seconds']:.3f}s | [summary](first-sparse-fullsuite/summary.json), [full raw log](first-sparse-fullsuite/unittest.txt) |
| Complete-checkout full suite | all {inv['tracked_file_count']} tracked paths materialized; no missing input | {last['tests_run']} tests passed; zero failures/errors/skips; {last['duration_seconds']:.3f}s | [summary](complete-checkout-fullsuite/summary.json), [full raw log](complete-checkout-fullsuite/unittest.txt) |

The first full suite failed only on missing test data (`0 != 2`, one `FileNotFoundError`, six profile `KeyError` errors). Its source and tracked standard inputs were clean and unchanged. The recovery plan was then corrected to materialize the complete public tracked tree. HEAD/tree and every UTA runtime byte stayed fixed. The standard runner's selected input manifest widened from `88683409b81de12c9a7fba2f82c625e9f3c0f44956da965ddd623a2b96263d6b` to `{inv['standard_runner_source_sha256']}`; these are two distinct input environments and the first failure remains permanent.

The complete-checkout run preserved first stdout/stderr, command, SHA, environment, native worker log, worker result and before/after source hashes. It reports source unchanged, tracked source clean before/after, no lease observations, and `production_approved: false`. [Pretest inventory](61-complete-checkout-pretest-inventory/source-inventory.json), [all tracked path identities](61-complete-checkout-pretest-inventory/tracked-tree-inventory.json), [posttest identity](posttest-source-identity.json) and [combined summary](integration-summary.json) bind the results to the source.

Runtime tree SHA256: `{inv['runtime_tree_sha256']}`. Both independent artifact source digests are `cb25bfc448d35e55a3c748f6c917cde98363bc230dab5085e7a1fb46632eaff8` across 66 Python files. Full decision/credit artifact JSON hashes are `0019b231d3e0ab2c8785af371be01c7b858b76a23127834c58ecad84e9c6cb01` / `e8d4a41286fd8fde1a6c3a462dcdbe8302968e4f003d3605ae8185b927e6f3f0`, identical before both full suites. These inventories grant no DB, lease, reseal or activation permission.

Initial main safety selections passed 14 liquidation/flag and 24 context/API/server/reservation/sequence tests. On the final source, demo, scenario with four shards, and reservation enumeration all exited 0; the safe bounded model found 2628 reachable states. They are separate from the full suite and from production capacity or financial approval.

Fixture scope and ownership: existing legacy checksum/rejection tests use fresh temporary synthetic DBs and their own children. Historical benchmark artifacts are integrity-test inputs, not current performance measurements. Profiles are read by existing mocked contract tests; no historical profile command, old DB, actor, probe or PID was invoked, queried or signalled. No credential or real customer data was accessed.

Tool failure retention: restore command 20 exited 129 because this Git version does not accept `sparse-checkout add --no-cone`; command 22 corrected it to `add --stdin` in the already non-cone worktree. Raw first stdout/stderr is byte-preserved, including trailing whitespace. Source/docs whitespace checks exclude raw logs. The complete checkout is the authoritative final test preparation; the earlier finite sparse list is retained only to explain the failure.

The original recorder and exact complete-checkout inventory script are retained under [tools](tools/). Validation commands use fresh output directories; do not run retained historical plans. [Artifact manifest](artifact-manifest.json) hashes every retained file except itself. This evidence does not replace a current multi-Python CI matrix, wheel/sdist installed validation, long-run fault/capacity qualification or owner approval for real funds.
''')
p=root/'docs/main-integration-20261211.md';s=p.read_text()
needle='## 本轮验证与证据\n';start=s.index(needle);end=s.index('## 差距、部署与回滚',start)
section=f'''## 本轮验证与证据

本批随后以 merge 保留祖先的方式合入独立 SAFE 资金费截止时间修复 `42084c9a3f7c3132d331deda2bfcf713fc5dbd23`（含作者 `9644e62c`）和 CI 恢复证据 `8f1054f495219ca2aaefb8b2d0cac0182c828c6b`。资金费 merge 仅在规则表的追加行冲突，保留两条规则；当前批运行时相对 advanced 只改 `uta/liquidation.py` 和 `uta/funding_hold_pure.py`。撮合快照、运维队列及被阻断的启动任务不纳入此批。

最终测试固定 source `{source}`、tree `{inv['tree']}`。Python 3.12.14、SQLite 3.53.1、CPU quota 4；全部为新 scope 的合成输入、临时 DB 与测试持有的子进程。每轮保存首 stdout/stderr、命令、SHA、环境与源码清单，详见 [完整证据](../evidence/integrations/main-20261211/README.md)。

| 检查 | 实际结果与范围 |
| --- | --- |
| main 安全定向 | 清算/布尔 14 项及 Context/API/server/预留簿/序号 24 项通过 |
| funding 首轮与恢复 | 首轮 118 项、40 errors，因 sparse 缺 wire/manual fixture；保留原失败。准确恢复后 118 项通过，1024 full-field 响应完整匹配 |
| 首轮完整 suite | {first['tests_run']} 项、1 failure / 7 errors，{first['duration_seconds']:.3f}s；两组 benchmark archive 目录与 stability profile 缺失，原日志永久保留 |
| 完整 checkout suite | 全部 {inv['tracked_file_count']} tracked 路径物化且 missing=0；同一 source/tree 下 {last['tests_run']} 项通过，零 failure/error/skip，{last['duration_seconds']:.3f}s；运行前后源码干净且字节不变 |
| 最终 source 的贡献命令 | demo、scenario --shards 4、预留模型枚举均 exit 0；安全抽象 2628 可达状态 |

连续发现动态 fixture 依赖后修正了测试准备计划：首轮保持固定输入至结束，再关闭 sparse 并完整物化同一 public 提交，第二轮使用新输出 scope；没有通过重复同一失败、改金融代码或放宽 TTL/lease 求绿。两轮 standard runner 输入清单范围不同，不能混用；UTA runtime tree 与完整 decision/credit artifact JSON 在两轮间完全相同。必要历史 fixture 仅作现有测试输入，不是新性能结果。

Runtime tree SHA256 为 `{inv['runtime_tree_sha256']}`，66 个 Python 文件的 code-bound source digest 为 `cb25bfc448d35e55a3c748f6c917cde98363bc230dab5085e7a1fb46632eaff8`。完整 checkout 的标准验证输入 digest 为 `{inv['standard_runner_source_sha256']}`。结果不授予 lease、自动 reseal、权限或产品启用；旧 SHA 的审核、安装包和 code-bound 证书不能替代本 SHA 的资格。

'''
s=s[:start]+section+s[end:]
s=s.replace('当前验证不代替跨版本 CI、安装包验收、长时容量/故障试验、独立金融签核或真实资金审批。','当前验证不代替跨版本 CI、安装包验收、长时容量/故障试验、独立金融签核或真实资金审批。恢复的 [CI 历史证据](reviews/ci-recovery-20261211.md) 仍按原 SHA 与原失败解释，当前本地通过不会改写其结论。')
s=s.replace('本轮无 schema 变化，源码回退点为第一父提交','本批没有 schema 变化；资金费修复的独立边界及回退注意事项见 [历史派发截止时间](funding-historical-dispatch-deadline.md)。本轮 main merge 的源码回退点为第一父提交')
p.write_text(s)
p=root/'evidence/rules.csv';s=p.read_text();s=s.replace('liquidation+flags+context and fresh synthetic fullsuite planned','liquidation+flags+context; complete-checkout2321 pass; original sparse1F7E retained');s=s.replace('results recorded separately; no deployment or production qualification','fresh local evidence pinned8af7584; no deployment or production qualification');p.write_text(s)
with p.open(newline='') as f:
 rows=list(csv.reader(f));width=len(rows[0]);assert all(len(r)==width for r in rows),[(i+1,len(r)) for i,r in enumerate(rows) if len(r)!=width]
files={p.relative_to(dest).as_posix():{'sha256':sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size} for p in sorted(dest.rglob('*')) if p.is_file() and p.name!='artifact-manifest.json'}
(dest/'artifact-manifest.json').write_text(json.dumps({'files':files,'excludes_this_manifest':True,'production_approved':False},indent=2)+'\n')
print(json.dumps({'evidence_files':len(files),'evidence_bytes':sum(v['bytes'] for v in files.values()),'final_fullsuite_passed':last['passed'],'tests_run':last['tests_run'],'source':source,'source_unchanged_after_evidence':subprocess.run(['git','diff','--quiet',source,'--','uta','tests','formal','tools','benchmarks','scripts','pyproject.toml','MANIFEST.in','LICENSE']).returncode==0},indent=2))
