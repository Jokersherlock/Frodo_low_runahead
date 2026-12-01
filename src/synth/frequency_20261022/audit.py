"""Audit unchanged RTL/images and report both implementation stages."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys


def manifest(directory):
    return {path.relative_to(directory).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(directory.rglob("*")) if path.is_file()}


def summarize_stage(directory, suffix, period):
    timing = (directory / f"timing_route{suffix}.rpt").read_text()
    values = re.search(r"WNS\(ns\)[^\n]*\n[^\n]*\n\s*([^\n]+)", timing)[1].split()
    assert len(values) == 12
    slacks = {name: float(values[index]) for name, index in
              (("wns_ns", 0), ("whs_ns", 4), ("wpws_ns", 8))}
    failing = {name: int(values[index]) for name, index in
               (("setup", 2), ("hold", 6), ("pulse_width", 10))}
    utilization = (directory / f"utilization_route{suffix}.rpt").read_text()

    def used(label):
        return int(re.search(r"^\|\s*" + label + r"\s*\|\s*(\d+)", utilization, re.M)[1])

    stage = dict(stage="initial" if suffix else "refined", **slacks,
                 failing_endpoints=failing,
                 timing_met=min(slacks.values()) >= 0 and not any(failing.values()),
                 logic_lut=used("LUT as Logic"), lutram=used("LUT as Memory"),
                 ff=used("Slice Registers"), dsp=used("DSPs"),
                 total_bram36=used(r"RAMB36/FIFO\*") + used("RAMB18") / 2,
                 unconstrained_internal_endpoints=int(re.search(
                     r"checking unconstrained_internal_endpoints \((\d+)\)", timing)[1]))
    stage["total_lut"] = stage["logic_lut"] + stage["lutram"]
    stage["fixed_route_setup_estimate_mhz"] = 1000 / (period - stage["wns_ns"])
    assert stage["dsp"] == 0
    assert stage["total_bram36"] == 15
    assert stage["unconstrained_internal_endpoints"] == 0
    clock = re.search(r"^core_clk\s+\{[^}]+\}\s+([\d.]+)", timing, re.M)
    assert clock and abs(float(clock[1]) - period) <= 0.000501
    return stage


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("frozen_run", type=Path)
    parser.add_argument("run", type=Path)
    parser.add_argument("--variant-workspace", type=Path)
    args = parser.parse_args()
    baseline = json.loads((args.frozen_run / "summary.json").read_text())
    sources = manifest(args.run / "rtl_snapshot")
    frozen_sources = manifest(args.frozen_run / "rtl_snapshot")
    assert frozen_sources == {name.replace("\\", "/"): digest
                              for name, digest in baseline["source_sha256"].items()}
    functional_evidence = "Inherited: RTL and instruction images are byte-identical"
    if args.variant_workspace:
        root = Path(__file__).resolve().parents[3]
        expected = dict(frozen_sources)
        expected["Macs/PE_Lowbit_Shared.v"] = hashlib.sha256(
            (root / "src/rtl/experiments/frequency_20261022/PE_Lowbit_Shared.v").read_bytes()).hexdigest()
        assert sources == expected
        assert manifest(args.variant_workspace / "src/rtl/v3") == sources
        unit = json.loads((args.variant_workspace / "build/mac_lowbit/unit/result.json").read_text())
        assert unit["status"] == "PASS" and unit["transactions"] == 10127011
        assert unit["experiment_sha256"]["PE_Lowbit_Shared.v"] == expected["Macs/PE_Lowbit_Shared.v"]
        old_cases = json.loads((root / "build/v3/softmac_integration/validation.json").read_text())["cases"]
        old_cycles = {(row["n"], row["phase"]): row["cycles"] for row in old_cases
                      if row["hash_buffer"] == "lutram" and row["mac_use_dsp"] == 0}
        reference_case = next(row for row in old_cases
                              if row["hash_buffer"] == "lutram" and row["mac_use_dsp"] == 0)
        case_source_names = set(json.loads(
            (root / reference_case["directory"] / "result.json").read_text())["rtl_sha256"])
        sys.path.insert(0, str(root / "src/py/uinstv3"))
        from cycle_model import validate_case
        cases = []
        for path in sorted((args.variant_workspace / "build/frequency_kem").glob("*/result.json")):
            case = json.loads(path.read_text())
            assert case["status"] == "PASS" and case["a_rows"] == 2
            assert case["combined_image"] and case["mac_use_dsp"] == 0
            assert case["cycles"] == old_cycles[case["n"], case["phase"]]
            assert case["rtl_sha256"] == {name: sources[name] for name in case_source_names}
            assert case["macro_sha256"] == baseline["image_sha256"]["inst.bin"]
            assert case["micro_sha256"] == baseline["image_sha256"]["uinst.bin"]
            validate_case(path.parent)
            cases.append(case)
        assert len(cases) == 12 and {(case["n"], case["phase"]) for case in cases} == set(old_cycles)
        functional_evidence = dict(unit_transactions=unit["transactions"], unit_checks=unit["checks"],
                                   partial_A_kem_cases=len(cases),
                                   partial_A_coefficient_checks=sum(case["checks"] for case in cases),
                                   cycles_and_macro_boundaries_match=True,
                                   full_size_functional_kat=False)
    else:
        assert sources == frozen_sources
    images = {name: hashlib.sha256((args.run / name).read_bytes()).hexdigest()
              for name in ("inst.bin", "uinst.bin", "mem0.hex", "mem1.hex")}
    assert images == baseline["image_sha256"]
    log = (args.run / "vivado.log").read_text(errors="replace")
    complete = re.search(r"^V3_IMPLEMENTATION_COMPLETE part=(\S+) period=(\S+) directive=(\S+)", log, re.M)
    assert complete and "FREQUENCY_EXPERIMENT_COMPLETE" in log
    assert "No constraint files found" not in log
    assert "WARNING: [Timing 38-242]" not in log
    period = float(complete[2])
    result = dict(status="VERIFIED", run=args.run.name,
                  baseline=args.frozen_run.name, part=complete[1], period_ns=period,
                  target_mhz=1000 / period, synthesis_directive=complete[3],
                  run_kind="fixed_route_recheck" if "FIXED_ROUTE_RECHECK=1" in log else "fresh_implementation",
                  pre_synthesis_clock="PRE_SYNTH_CLOCK=1" in log, ooc_clock_source="BUFGCTRL_X0Y0",
                  board_or_io_timing_signoff=False,
                  functional_evidence=functional_evidence,
                  source_sha256=sources, image_sha256=images,
                  stages=[summarize_stage(args.run, suffix, period) for suffix in ("_initial", "")
                          if (args.run / f"timing_route{suffix}.rpt").exists()])
    if result["run_kind"] == "fixed_route_recheck":
        source = re.search(r"^FREQUENCY_EXPERIMENT_COMPLETE .*SOURCE_RUN=(.*?) SOURCE_CHECKPOINT=(\S+)", log, re.M)
        assert source
        result.update(source_run=source[1], source_checkpoint=source[2])
        for stage in result["stages"]:
            stage["stage"] = "fixed_route_recheck"
    (args.run / "experiment.json").write_text(json.dumps(result, indent=2) + "\n", encoding="ascii")
    print(json.dumps({key: value for key, value in result.items()
                      if not key.endswith("sha256")}, indent=2))


if __name__ == "__main__":
    main()
