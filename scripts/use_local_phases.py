"""Run the API from the original phase sources without copying them."""
from importlib import util
import os
import sys

from snapshot_phases import PHASES, ROOT


for name, (source, _) in PHASES.items():
    spec = util.spec_from_file_location(
        name, source / "__init__.py", submodule_search_locations=[str(source)]
    )
    module = util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)

sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("verification.api:app", host="127.0.0.1", port=int(os.environ.get("VERIFICATION_PORT", "8000")))
