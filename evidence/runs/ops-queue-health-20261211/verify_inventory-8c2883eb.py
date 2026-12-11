from pathlib import Path
from hashlib import sha256
import json
import sys
sys.path.insert(0, str(Path.cwd()))
from uta.credit_artifact import credit_artifact_id, credit_code_artifact
manifest = credit_code_artifact()
expected_functions = {"uta.durable_commands.QueueStore.ops_queue_health", "uta.durable_commands._queue_health_time", "uta.durable_commands._queue_health_metadata", "uta.storage.Database._read_progress_handler", "uta.durable_process._DiagnosticDatabase._read_progress_handler"}
expected_constants = {"uta.durable_commands." + name for name in ("_QUEUE_HEALTH_SQL", "_QUEUE_HEALTH_OLDEST_SQL", "_QUEUE_HEALTH_VM_STEPS", "_QUEUE_HEALTH_VM_INTERVAL", "_QUEUE_HEALTH_KINDS", "_QUEUE_HEALTH_STATES")}
assert expected_functions <= set(manifest["loaded_credit_engine"])
assert expected_constants <= set(manifest["loaded_credit_constants"])
for name in ("durable_commands.py", "durable_process.py", "storage.py"):
    assert manifest["source_files"][name] == sha256(Path("uta", name).read_bytes()).hexdigest()
artifact_id = credit_artifact_id(manifest)
with Path("/workspace/uta-ops-queue-health-evidence-20261211/current-artifact-8c2883eb.json").open("x") as file: json.dump(manifest, file, sort_keys=True)
print(json.dumps({"artifact_id": artifact_id, "artifact_format": manifest["format"], "source_files": len(manifest["source_files"]), "expected_functions": sorted(expected_functions), "expected_constants": sorted(expected_constants), "source_digest": manifest["source_digest"], "loaded_engine_digest": manifest["loaded_engine_digest"], "scope": "current real complete artifact, no database opened"}, indent=2))
