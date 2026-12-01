"""Isolated low-bit MAC experiments; never edit the selected v3 RTL."""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
BUILD = ROOT / "build/mac_lowbit"
EXPERIMENT = ROOT / "src/rtl/experiments/mac_lowbit"
BASELINE = ROOT / "build/v3/checkpoint_final/rtl"
sys.path.insert(0, str(ROOT / "src/py/uinstv3"))


def manifest(directory):
    return {str(p.relative_to(directory)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(directory.rglob("*")) if p.is_file()}


def protect_baseline():
    BUILD.mkdir(parents=True, exist_ok=True)
    path = BUILD / "baseline_rtl_sha256.json"
    current = manifest(BASELINE)
    if path.exists():
        assert json.loads(path.read_text()) == current, "Selected v3 RTL changed"
    else:
        path.write_text(json.dumps(current, indent=2), encoding="ascii")
    return current


def snapshot(variant):
    protect_baseline()
    target = BUILD / "snapshots" / variant
    rtl = target / "src/rtl/v3"
    if not rtl.exists():
        shutil.copytree(BASELINE, rtl)
        driver = target / "src/sim/v3"
        driver.mkdir(parents=True)
        shutil.copy2(ROOT / "src/sim/v3/core_test.cpp", driver / "core_test.cpp")
        if variant != "dsp":
            wrapper = (EXPERIMENT / "PE_Simple_soft.v").read_text()
            if variant == "separate":
                wrapper = wrapper.replace("parameter SHARE_ADDER = 1", "parameter SHARE_ADDER = 0")
            source = (EXPERIMENT / "PE_Lowbit_Shared.v").read_text() + "\n" + wrapper
            (rtl / "Macs/PE_Simple.v").write_text(source, encoding="ascii")
        record = dict(variant=variant, source_sha256=manifest(rtl), baseline_sha256=protect_baseline())
        (target / "snapshot.json").write_text(json.dumps(record, indent=2), encoding="ascii")
    else:
        record = json.loads((target / "snapshot.json").read_text())
        assert record["source_sha256"] == manifest(rtl), "Experiment snapshot changed"
        if variant != "dsp":
            assert (rtl / "Macs/PE_Simple.v").read_text().startswith(
                (EXPERIMENT / "PE_Lowbit_Shared.v").read_text()), "Rebuild stale snapshot in a new directory"
    return target


def unit_test():
    protect_baseline()
    target = BUILD / "unit"
    target.mkdir(exist_ok=True)
    command = ["verilator", "--cc", "--exe", "--build", "-j", "4", "--assert",
               "-Wno-fatal", "--top-module", "MacLowbitTest", "--Mdir", str(target),
               str(BASELINE / "defines.vh"), str(BASELINE / "Macs/PE_Simple.v"),
               str(EXPERIMENT / "PE_Lowbit_Shared.v"), str(ROOT / "src/sim/mac_lowbit/MacLowbitTest.v"),
               str(ROOT / "src/sim/mac_lowbit/mac_test.cpp")]
    with (target / "build.log").open("w") as log:
        result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        print((target / "build.log").read_text()[-12000:])
        result.check_returncode()
    result = subprocess.run([str(target / "VMacLowbitTest")], cwd=ROOT, check=True,
                            capture_output=True, text=True)
    print(result.stdout, end="")
    record = json.loads(result.stdout)
    record["experiment_sha256"] = manifest(EXPERIMENT)
    record["test_sha256"] = manifest(ROOT / "src/sim/mac_lowbit")
    (target / "result.json").write_text(json.dumps(record, indent=2), encoding="ascii")
    protect_baseline()


def kem_test(variant, rows, cases):
    target = snapshot(variant)
    spec = importlib.util.spec_from_file_location("v3_runner", ROOT / "src/sim/v3/run.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    runner.ROOT = target
    runner.BUILD = BUILD / f"kem_{variant}_a{rows}"
    records = []
    for n in (640, 976, 1344):
        for case in range(cases):
            for phase in ("keygen", "encap", "decap", "decap_invalid"):
                records.append(runner.core_test(
                    n, phase, build=not records, a_rows=rows, case_index=case,
                    hash_buffer="reg", combined=True))
    (runner.BUILD / "suite.json").write_text(json.dumps(records, indent=2), encoding="ascii")
    print(json.dumps(dict(status="PASS", variant=variant, cases=len(records),
                          checks=sum(r["checks"] for r in records), a_rows=rows)))
    protect_baseline()


def prepare(variant):
    from export_image import export
    rtl_root = snapshot(variant)
    image_dir = BUILD / "images"
    with contextlib.redirect_stdout(io.StringIO()):
        export(image_dir)
    print(json.dumps(dict(variant=variant, rtl_root=str(rtl_root), images=str(image_dir))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("test", choices=("unit", "kem", "prepare"))
    parser.add_argument("--variant", choices=("shared", "separate", "dsp"), default="shared")
    parser.add_argument("--a-rows", type=int, default=2)
    parser.add_argument("--cases", type=int, default=1)
    args = parser.parse_args()
    if not 1 <= args.a_rows <= 640 or args.cases < 1:
        parser.error("a-rows must be 1..640 and cases must be positive")
    if args.test == "unit":
        unit_test()
    elif args.test == "kem":
        kem_test(args.variant, args.a_rows, args.cases)
    else:
        prepare(args.variant)
