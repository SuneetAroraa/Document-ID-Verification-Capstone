"""Refresh the source-only packages from the three original worktrees."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent.parent
COMMON = ("pyproject.toml", "__init__.py")
PHASES = {
    "catalogue_phase": (
        WORKSPACE / "Image Catalogue Tool",
        ("database.py", "image_catalogue.py", "main.py", "schema.sql"),
    ),
    "scanner_phase": (WORKSPACE / "Doc Scanner and Deskew", ("app.py", "main.py")),
    "extractor_phase": (
        ROOT.parent,
        ("app.py", "main.py", "clean.py", "detection.py", "ocr.py", "parse.py",
         "trace_logging.py", "DocScanner_Deskew.py"),
    ),
}


def main():
    manifest = {}
    vendor = ROOT / "phase_sources"
    for name, (source, files) in PHASES.items():
        target = vendor / name
        target.mkdir(parents=True, exist_ok=True)
        revision = subprocess.check_output(
            ["git", "-C", str(source), "rev-parse", "HEAD"], text=True,
        ).strip()
        hashes = {}
        for filename in COMMON + files:
            shutil.copyfile(source / filename, target / filename)
            hashes[filename] = hashlib.sha256((target / filename).read_bytes()).hexdigest()
        manifest[name] = {"base_commit": revision, "snapshot_sha256": hashes}
    (vendor / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
