"""Audit the isolated eight-lane experiment against selected four-lane sources."""
import argparse
import contextlib
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
BUILD = ROOT / "build/mac8"
CHECKOUT = BUILD / "checkout"
sys.path.insert(0, str(CHECKOUT / "src/py/uinstv3"))
from cycle_model import validate_case


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(directory):
    return {p.relative_to(directory).as_posix(): digest(p)
            for p in sorted(directory.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def main(functional_only):
    baseline = json.loads((BUILD / "baseline.json").read_text())
    for name, expected in baseline.items():
        assert manifest(ROOT / "src" / name) == expected, f"Selected four-lane source changed: {name}"
    overlay = ROOT / "src/rtl/experiments/mac8"
    assert manifest(overlay) == json.loads((BUILD / "overlay.json").read_text())
    sources = manifest(CHECKOUT / "src/rtl/v3")
    assert {k: v for k, v in sources.items() if k.startswith("Hash/")} == {
        k: v for k, v in baseline["rtl/v3"].items() if k.startswith("Hash/")}
    for group in ("rtl/v3", "py/uinstv3"):
        expected = dict(baseline[group])
        if (overlay / group).exists():
            expected.update(manifest(overlay / group))
        assert manifest(CHECKOUT / "src" / group) == expected
    full = json.loads((BUILD / "timing/full_cycles.json").read_text())
    assert full["model_sha256"] == digest(CHECKOUT / "src/py/uinstv3/cycle_model.py")
    cases = []
    with (BUILD / "audit_timing.log").open("w") as log, contextlib.redirect_stdout(log):
        for group, expected_count in (("matrix_a2", 12), ("kem_a2", 48), ("boundary_a1", 12), ("boundary_a3", 12)):
            paths = sorted((BUILD / group).glob("*/result.json"))
            assert len(paths) == expected_count, (group, len(paths))
            identities = set()
            for path in paths:
                row = json.loads(path.read_text())
                assert row["status"] == "PASS" and row["mac_use_dsp"] == 0
                assert all(sources[name] == value for name, value in row["rtl_sha256"].items())
                assert row["driver_sha256"] == digest(CHECKOUT / "src/sim/v3/core_test.cpp")
                identity = tuple(row[key] for key in ("n", "phase", "a_rows", "case_index", "hash_buffer"))
                assert identity not in identities
                identities.add(identity)
                aligned = validate_case(path.parent)
                if group == "boundary_a3" and row["phase"] == "decap":
                    stepped = validate_case(path.parent, skip=False)
                    for key in ("cycles", "by_opcode", "events"):
                        assert aligned[key] == stepped[key], (identity, key)
                if row["combined_image"]:
                    assert row["macro_sha256"] == full["macro_sha256"]
                    assert row["micro_sha256"] == full["micro_sha256"]
                cases.append({key: row[key] for key in
                              ("n", "phase", "a_rows", "case_index", "hash_buffer", "cycles", "checks")} |
                             dict(directory=path.parent.relative_to(ROOT).as_posix(),
                                  macro_boundaries=len(aligned["instructions"])))
    canonical = {}
    for row in cases:
        if row["phase"] in ("keygen", "encap", "decap", "decap_invalid"):
            key = row["n"], row["phase"].replace("_invalid", ""), row["a_rows"]
            assert canonical.setdefault(key, row["cycles"]) == row["cycles"], "Input/cache timing differs"

    previous = json.loads((ROOT / "build/v3/checkpoint_final/timing/full_cycles.json").read_text())
    assert full["macro_sha256"] == previous["macro_sha256"], "Macroinstruction image changed"
    assert len(full["results"]) == len(previous["results"]) == 9
    cycles = []
    for row, old in zip(full["results"], previous["results"]):
        assert (row["n"], row["algorithm"]) == (old["n"], old["algorithm"])
        cycles.append(dict(n=row["n"], algorithm=row["algorithm"], cycles_4=old["cycles"],
                           cycles_8=row["cycles"], reduction_percent=100*(1-row["cycles"]/old["cycles"]),
                           classification="full-A control-model prediction; host transfers excluded"))

    resources, trials, failures = [], [], []
    if not functional_only:
        for path in sorted(BUILD.glob("synth_*/failure.json")):
            assert not (path.parent / "summary.json").exists(), "Failed run has an accepted summary"
            failure = json.loads(path.read_text())
            assert not failure["completed_implementation"] and failure["exit_code"] != 0
            failures.append(failure | dict(console_sha256=digest(path.parent / "console.log")))
        old_resources = json.loads((ROOT / "build/v3/softmac_integration/validation.json").read_text())["resources"]
        for board in ("artix", "zcu104"):
            for cache in ("reg", "lutram"):
                name = f"synth_{board}_hash_{cache}"
                candidates = [json.loads((BUILD / name / "summary.json").read_text())]
                refined = BUILD / (name + "_physopt") / "summary.json"
                if refined.exists(): candidates.append(json.loads(refined.read_text()))
                for row in candidates:
                    assert row["source_sha256"] == sources
                    assert row["dsp"] == 0 and row["data_ramb36"] == 14 and row["total_ramb36"] == 15
                    assert row["non_keccak_lutram"] == 0 and row["hash_output_buffer"] == cache
                    assert row["original_dram_connections_unchanged"]
                    assert row["directive"] == "AreaOptimized_high"
                    for filename, value in row["image_sha256"].items():
                        assert digest(BUILD / row["run"] / filename) == value
                    assert row["image_sha256"]["inst.bin"] == full["macro_sha256"]
                    assert row["image_sha256"]["uinst.bin"] == full["micro_sha256"]
                    trials.append({key: row[key] for key in ("run", "wns_ns", "timing_met")})
                row = max(candidates, key=lambda r: (r["timing_met"], r["wns_ns"]))
                old = next(r for r in old_resources if r["part"] == row["part"] and f"hash_{cache}_" in r["run"])
                assert row["period_ns"] == old["period_ns"]
                resources.append({key: row[key] for key in
                                  ("run", "part", "period_ns", "hash_output_buffer", "logic_lut", "lutram", "ff", "dsp",
                                   "data_ramb36", "total_ramb36", "wns_ns", "whs_ns", "wpws_ns", "timing_met")} |
                                 dict(post_route_physopt=row.get("post_route_physopt"),
                                      delta_from_4={key: row[key]-old[key] for key in ("logic_lut", "lutram", "ff", "dsp")}))
    result = dict(status="PASS", checked_at_utc=datetime.now(timezone.utc).isoformat(),
                  selected_4_lane_sources_unchanged=True, rtl_sha256=sources, overlay_sha256=manifest(overlay),
                  cases=cases, case_count=len(cases), checks=sum(r["checks"] for r in cases),
                  macro_boundaries=sum(r["macro_boundaries"] for r in cases),
                  full_size_functional_kat=False, full_A_predictions=cycles,
                  resources=resources, implementation_trials=trials, implementation_failures=failures,
                  all_target_clocks_met=all(r["timing_met"] for r in resources) if resources else None)
    filename = "functional_validation.json" if functional_only else "validation.json"
    (BUILD / filename).write_text(json.dumps(result, indent=2), encoding="ascii")
    print(json.dumps({k: v for k, v in result.items() if k not in ("cases", "rtl_sha256", "overlay_sha256")}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--functional-only", action="store_true")
    main(parser.parse_args().functional_only)
