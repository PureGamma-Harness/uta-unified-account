#!/usr/bin/env python3
import datetime, json, os, pathlib, platform, subprocess, sys, time
scope=pathlib.Path('/workspace/uta-integration-20261211-evidence')
name,cwd,*command=sys.argv[1:]
run=scope/name
run.mkdir(parents=True, exist_ok=False)
sha=subprocess.run(['git','rev-parse','HEAD'],cwd=cwd,text=True,capture_output=True)
meta={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'cwd':cwd,'command':command,'sha':sha.stdout.strip(),'python':sys.version,'platform':platform.platform(),'environment':{k:os.environ.get(k) for k in ('LANG','LC_ALL','PYTHONHASHSEED','PYTHONPATH','PYTHONDONTWRITEBYTECODE')},'scope':'fresh local synthetic integration; no existing actor/probe/process access'}
(run/'command.json').write_text(json.dumps(meta,indent=2)+'\n')
start=time.monotonic()
with (run/'stdout.txt').open('w') as out,(run/'stderr.txt').open('w') as err:
 result=subprocess.run(command,cwd=cwd,stdout=out,stderr=err,text=True)
meta.update(exit_code=result.returncode,elapsed_seconds=time.monotonic()-start)
(run/'result.json').write_text(json.dumps(meta,indent=2)+'\n')
print(json.dumps({'scope':str(run),'exit_code':result.returncode,'elapsed_seconds':meta['elapsed_seconds']}))
for filename in ('stdout.txt','stderr.txt'):
 data=(run/filename).read_text(errors='replace')
 if data:
  print(filename+':')
  print(data[-18000:])
sys.exit(result.returncode)
