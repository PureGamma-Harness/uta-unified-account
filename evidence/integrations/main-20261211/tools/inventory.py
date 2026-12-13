from pathlib import Path
from hashlib import sha256
import collections,json,subprocess,sys
sys.path.insert(0,str(Path.cwd()))
from uta.decision_audit import code_artifact
from uta.credit_artifact import credit_code_artifact
out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
def encode(value):return json.dumps(value,sort_keys=True,separators=(',',':')).encode()
def git(*args):return subprocess.check_output(['git',*args],text=True).strip()
head,tree=git('rev-parse','HEAD'),git('rev-parse','HEAD^{tree}')
assert head=='8af7584c0a2fb184246a492b1913c17301966bd8'
assert tree=='b050e7d90935435c8bd0b03e31de7d9b8cab49d7'
records=[];missing=[]
for record in subprocess.check_output(['git','ls-tree','-r','-z','HEAD']).split(b'\0'):
 if not record:continue
 header,name=record.split(b'\t',1);mode,kind,oid=header.decode().split();name=name.decode()
 p=Path(name); present=p.is_file() or p.is_symlink() if mode!='160000' else p.is_dir()
 records.append({'path':name,'mode':mode,'kind':kind,'git_object':oid,'materialized':present})
 if not present:missing.append(name)
assert not missing,missing
assert not git('status','--porcelain')
(out/'tracked-tree-inventory.json').write_text(json.dumps(records,indent=2)+'\n')
runtime={r['path']:sha256(Path(r['path']).read_bytes()).hexdigest() for r in records if r['path'].startswith('uta/') and r['path'].endswith(('.py','.html'))}
paths={p for folder in ('uta','tests','formal','tools','benchmarks','scripts') for p in Path(folder).rglob('*.py')}
paths.update(p for p in Path('tests/fixtures').rglob('*') if p.is_file())
paths.update(Path(n) for n in ('pyproject.toml','MANIFEST.in','LICENSE') if Path(n).exists())
standard={p.as_posix():sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}
previous=json.loads(Path('/workspace/uta-integration-20261211-evidence/49-final-pretest-inventory/source-inventory.json').read_text())
assert runtime==previous['runtime_files']
manifest={'head':head,'tree':tree,'tracked_file_count':len(records),'missing_tracked_paths':missing,'tracked_inventory_sha256':sha256(encode(records)).hexdigest(),'inventory_script_sha256':sha256(Path(__file__).read_bytes()).hexdigest(),'runtime_files':runtime,'runtime_tree_sha256':sha256(encode(runtime)).hexdigest(),'standard_runner_files':standard,'standard_runner_source_sha256':sha256(encode(standard)).hexdigest(),'standard_runner_manifest_matches_first_sparse_run':standard==previous['standard_runner_files'],'tracked_clean':True,'production_approved':False,'scope':'complete tracked public checkout; fresh synthetic test DBs and owned children only; historical benchmark files only archive integrity inputs'}
(out/'source-inventory.json').write_text(json.dumps(manifest,indent=2)+'\n')
for name,func in (('decision-code-artifact',code_artifact),('credit-code-artifact',credit_code_artifact)):
 value=func();(out/(name+'.json')).write_text(json.dumps(value,indent=2)+'\n')
 assert value['source_digest']=='cb25bfc448d35e55a3c748f6c917cde98363bc230dab5085e7a1fb46632eaff8'
 print(json.dumps({'artifact':name,'source_digest':value['source_digest'],'source_file_count':len(value['source_files']),'artifact_json_sha256':sha256(encode(value)).hexdigest(),'activation_permission':value.get('activation_permission',False)}))
print(json.dumps({k:v for k,v in manifest.items() if k not in ('runtime_files','standard_runner_files')},indent=2))
