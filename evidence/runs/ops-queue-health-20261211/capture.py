from pathlib import Path
import hashlib, json, os, platform, sqlite3, subprocess, sys, time
out = Path(sys.argv[1])
out.mkdir(mode=0o700)
argv = sys.argv[2:]
env = dict(os.environ)
for name in ("UTA_CREDIT_V2_PRIVATE_DB_DIRECTORY", "UTA_CREDIT_V2_CAPTURE_DIRECTORY"):
    env.pop(name, None)
metadata = {"argv": argv, "cwd": str(Path.cwd()), "source_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(), "launcher_python": sys.version, "launcher_sqlite": sqlite3.sqlite_version, "platform": platform.platform(), "relevant_env": {key: env.get(key) for key in ("PYTHONPATH", "PYTHONHASHSEED", "PYTHONOPTIMIZE", "UTA_CREDIT_V2_PRIVATE_DB_DIRECTORY", "UTA_CREDIT_V2_CAPTURE_DIRECTORY")}, "fresh_scope": "only temporary synthetic fixtures; retained DB/capture overrides removed"}
with (out / "invocation.json").open("x") as file: json.dump(metadata, file, indent=2)
started = time.monotonic()
with (out / "stdout.txt").open("x") as stdout, (out / "stderr.txt").open("x") as stderr:
    try:
        result = subprocess.run(argv, stdout=stdout, stderr=stderr, env=env, timeout=120)
        status = {"exit_code": result.returncode, "elapsed_seconds": time.monotonic() - started}
    except subprocess.TimeoutExpired:
        status = {"exit_code": None, "timeout": True, "elapsed_seconds": time.monotonic() - started}
with (out / "result.json").open("x") as file: json.dump(status, file, indent=2)
print(str(out))
print((out / "stderr.txt").read_text())
print("ACTUAL_RESULT", json.dumps(status))
