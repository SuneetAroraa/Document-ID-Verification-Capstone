import json
from datetime import datetime,timezone
 
def log(trace_path, stage, data):
    if trace_path is None:
        return
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "stage": stage,
        **data
    }
    with open(trace_path, "a") as f:
        f.write(json.dumps(entry) + "\n")