"""Tie the soft-MAC integration evidence to the preserved DSP baseline."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
BUILD = ROOT / "build/v3"
BASELINE = BUILD / "checkpoint_final"
TARGET = BUILD / "softmac_integration"
sys.path.insert(0, str(ROOT / "src/py/uinstv3"))
from cycle_model import validate_case


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(directory):
    return {path.relative_to(directory).as_posix(): digest(path)
            for path in sorted(directory.rglob("*")) if path.is_file()}


def verilog_tokens(path):
    return re.sub(r"\s+", "", re.sub(r"//[^\n]*", "", path.read_text()))


def main():
    frozen = json.loads((BASELINE / "manifest.json").read_text())
    for name, expected in frozen["files_sha256"].items():
        assert digest(BASELINE / name) == expected, f"Frozen baseline changed: {name}"
    rtl = ROOT / "src/rtl/v3"
    current, original = manifest(rtl), manifest(BASELINE / "rtl")
    changed = sorted(name for name in original if current.get(name) != original[name])
    assert changed == ["Frodo.v", "Macs/Macs.v", "Macs/PE_Simple.v", "defines.vh"], changed
    assert sorted(set(current) - set(original)) == ["Macs/PE_DSP.v", "Macs/PE_Lowbit_Shared.v"]
    assert digest(rtl / "Macs/PE_Lowbit_Shared.v") == digest(
        ROOT / "src/rtl/experiments/mac_lowbit/PE_Lowbit_Shared.v")
    assert verilog_tokens(rtl / "Macs/PE_DSP.v").replace("modulePE_DSP(", "modulePE_Simple(", 1) == verilog_tokens(
        BASELINE / "rtl/Macs/PE_Simple.v")
    old_audit = json.loads((BASELINE / "final_validation.json").read_text())
    for name, expected in old_audit["python_sha256"].items():
        assert digest(ROOT / name) == expected, f"Instruction/model source changed: {name}"
    unit = json.loads((ROOT / "build/mac_lowbit/unit/result.json").read_text())
    assert unit["status"] == "PASS"
    assert unit["experiment_sha256"]["PE_Lowbit_Shared.v"] == current["Macs/PE_Lowbit_Shared.v"]

    prior_cases = json.loads((ROOT / "build/mac_lowbit/kem_shared_a2/suite.json").read_text())
    prior_cycles = {(r["n"], r["phase"]): r["cycles"] for r in prior_cases}
    cases = []
    for path in sorted((TARGET / "sim").glob("*/result.json")):
        row = json.loads(path.read_text())
        assert row["status"] == "PASS" and row["a_rows"] == 2 and row["combined_image"]
        assert row["cycles"] == prior_cycles[row["n"], row["phase"]]
        assert all(current[name] == expected for name, expected in row["rtl_sha256"].items())
        assert row["driver_sha256"] == digest(ROOT / "src/sim/v3/core_test.cpp")
        assert row["macro_sha256"] == digest(BASELINE / "image/inst.bin")
        assert row["micro_sha256"] == digest(BASELINE / "image/uinst.bin")
        timing = validate_case(path.parent)
        cases.append({key: row[key] for key in
                      ("n", "phase", "cycles", "checks", "hash_buffer", "mac_use_dsp")} |
                     dict(directory=path.parent.relative_to(ROOT).as_posix(),
                          macro_boundaries=len(timing["instructions"])))
    main_cases = [r for r in cases if r["hash_buffer"] == "lutram" and r["mac_use_dsp"] == 0]
    assert len(cases) == 14 and len(main_cases) == 12
    assert {(r["n"], r["phase"]) for r in main_cases} == {
        (n, phase) for n in (640, 976, 1344)
        for phase in ("keygen", "encap", "decap", "decap_invalid")}
    assert {(r["n"], r["phase"], r["hash_buffer"], r["mac_use_dsp"]) for r in cases if r not in main_cases} == {
        (1344, "decap", "reg", 0), (1344, "decap", "lutram", 1)}

    resources = []
    implementation_trials = []
    for board in ("artix", "zcu104"):
        for cache in ("reg", "lutram"):
            name = f"synth_{board}_hash_{cache}_softmac"
            candidates = [json.loads((BUILD / name / "summary.json").read_text())]
            refined = BUILD / (name + "_physopt") / "summary.json"
            if refined.exists():
                candidates.append(json.loads(refined.read_text()))
            for candidate in candidates:
                assert candidate["source_sha256"] == current
                assert candidate["mac_implementation"] == "soft" and candidate["dsp"] == 0
                assert candidate["hash_output_buffer"] == cache and candidate["directive"] == "AreaOptimized_high"
                assert candidate["data_ramb36"] == 14 and candidate["total_ramb36"] == 15
                assert candidate["non_keccak_lutram"] == 0
                for filename, expected in candidate["image_sha256"].items():
                    assert digest(BUILD / candidate["run"] / filename) == expected == digest(BASELINE / "image" / filename)
                implementation_trials.append({key: candidate[key] for key in
                                              ("run", "wns_ns", "whs_ns", "wpws_ns", "timing_met")})
            row = next((r for r in candidates if r["timing_met"]), candidates[0])
            old = json.loads((BASELINE / "resources" / f"synth_{board}_hash_{cache}_matpipe" / "summary.json").read_text())
            assert row["part"] == old["part"] and row["period_ns"] == old["period_ns"]
            resources.append({key: row[key] for key in
                              ("run", "part", "period_ns", "logic_lut", "lutram", "ff", "dsp",
                               "data_ramb36", "total_ramb36", "wns_ns", "whs_ns", "wpws_ns", "timing_met")} |
                             dict(post_route_physopt=row.get("post_route_physopt")) |
                             dict(delta_from_dsp={key: row[key] - old[key] for key in
                                                  ("logic_lut", "lutram", "ff", "dsp")}))
    result = dict(status="PASS", checked_at_utc=datetime.now(timezone.utc).isoformat(),
                  baseline_manifest_sha256=digest(BASELINE / "manifest.json"),
                  rtl_sha256=current, changed_existing_rtl=changed,
                  main_kem_cases=len(main_cases), main_checks=sum(r["checks"] for r in main_cases),
                  smoke_cases=2, total_checks=sum(r["checks"] for r in cases),
                  full_size_functional_kat=False, cases=cases, resources=resources,
                  all_target_clocks_met=all(r["timing_met"] for r in resources),
                  implementation_trials=implementation_trials,
                  inherited_unit_transactions=unit["transactions"],
                  full_A_cycle_predictions=frozen["full_size_model_predictions"])
    (TARGET / "validation.json").write_text(json.dumps(result, indent=2), encoding="ascii")
    print(json.dumps({key: result[key] for key in ("status", "main_kem_cases", "main_checks", "smoke_cases", "total_checks", "all_target_clocks_met", "resources")}, indent=2))


if __name__ == "__main__":
    main()
