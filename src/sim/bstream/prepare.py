"""Prepare the B-stream experiment without modifying selected v3 sources."""
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[3]
TARGET = ROOT / "build/bstream/checkout"
OVERLAY = ROOT / "src/rtl/experiments/bstream"


def manifest(directory):
    return {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(directory.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


def prepare():
    baseline = {name: manifest(ROOT / "src" / name)
                for name in ("rtl/v3", "py/uinstv3", "sim/v3", "synth/v3")}
    record = TARGET.parent / "baseline.json"
    if record.exists():
        assert json.loads(record.read_text()) == baseline, "Selected v3 changed"
    else:
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps(baseline, indent=2), encoding="ascii")
    for name in baseline:
        shutil.copytree(ROOT / "src" / name, TARGET / "src" / name,
                        dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(OVERLAY, TARGET / "src", dirs_exist_ok=True)
    (TARGET.parent / "overlay.json").write_text(
        json.dumps(manifest(OVERLAY), indent=2), encoding="ascii")
    print(TARGET)
    return TARGET


if __name__ == "__main__":
    prepare()
