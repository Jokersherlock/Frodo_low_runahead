"""Audit isolated partition evidence and report shares within each diagnostic run."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

from prepare import ROOT, TARGET, manifest, sha

sys.path.insert(0, str(ROOT / "src/py/uinstv3"))
from cycle_model import validate_case


LABELS = {"lut": "Total LUTs", "logic_lut": "Logic LUTs", "lutram": "LUTRAMs",
          "srl": "SRLs", "ff": "FFs", "ramb36": "RAMB36", "ramb18": "RAMB18", "dsp": "DSP Blocks"}
GROUPS = {
    "pure_control": "Frodo/u_Control/u_sequence",
    "shared_datapath": "Frodo/u_Control/u_datapath",
    "agu": "Frodo/u_AGU",
    "macro_rom": "Frodo/u_inst_rom",
    "micro_rom": "Frodo/u_Control/u_micro_rom",
    "hash": "Frodo/u_keccak",
    "mac": "Frodo/u_Macs",
    "encode": "Frodo/u_Encode", "decode": "Frodo/u_Decode",
    "ram0": "Frodo/u_mem0_ram", "ram1": "Frodo/u_mem1_ram",
    "sampler": "Frodo/u_sample", "bus": "Frodo/u_Bus",
    "wrapper_local": "Frodo/u_Control/(u_Control)", "top_local": "Frodo/(Frodo)",
}


def hierarchy(path):
    rows, headers, stack = {}, None, []
    for line in path.read_text().splitlines():
        fields = line.split("|")[1:-1]
        cleaned = [f.strip() for f in fields]
        if cleaned and cleaned[0] == "Instance":
            headers = cleaned
        elif headers and len(cleaned) == len(headers) and cleaned[2].isdigit():
            depth = (len(fields[0]) - len(fields[0].lstrip()) - 1) // 2
            stack = stack[:depth] + [cleaned[0]]
            row = dict(zip(headers, cleaned))
            resources = {key: int(row[label]) for key, label in LABELS.items()}
            resources["bram36_eq"] = resources["ramb36"] + resources["ramb18"] / 2
            rows["/".join(stack)] = resources
    assert "Frodo" in rows, path
    return rows


def functional_audit():
    baseline = json.loads((TARGET / "baseline.json").read_text())
    for name, expected in baseline.items():
        assert manifest(ROOT / name) == expected, f"Preserved tree changed: {name}"
    current = manifest(TARGET / "checkout/src/rtl/v3")
    original = baseline["src/rtl/v3"]
    assert sorted(name for name in original if current.get(name) != original[name]) == ["Control/Control.v"]
    assert sorted(set(current) - set(original)) == ["Control/ControlSequence.v", "Control/SharedDatapath.v"]
    assert manifest(TARGET / "checkout/src/py/uinstv3") == baseline["src/py/uinstv3"]
    assert manifest(TARGET / "checkout/src/synth/v3") == baseline["src/synth/v3"]
    original_driver = (ROOT / "src/sim/v3/core_test.cpp").read_text(encoding="utf-8")
    for suffix in ("state", "u_uControl", "u_InstDecoder"):
        original_driver = original_driver.replace("u_Control__DOT__" + suffix,
            "u_Control__DOT__u_sequence__DOT__" + suffix)
    assert original_driver == (TARGET / "checkout/src/sim/v3/core_test.cpp").read_text(encoding="utf-8")
    driver = sha(TARGET / "checkout/src/sim/v3/core_test.cpp")
    cases = []
    for result_path in sorted((TARGET / "sim").glob("*/result.json")):
        case = json.loads(result_path.read_text())
        assert case["status"] == "PASS" and case["a_rows"] == 2 and case["combined_image"]
        assert case["hash_buffer"] == "lutram" and case["mac_use_dsp"] == 0
        assert all(current[name] == expected for name, expected in case["rtl_sha256"].items())
        assert case["driver_sha256"] == driver
        old_path = ROOT / "build/v3/softmac_integration/sim" / result_path.parent.name
        old_case = json.loads((old_path / "result.json").read_text())
        for field in ("n", "phase", "cycles", "checks", "macro_sha256", "micro_sha256"):
            assert case[field] == old_case[field], (result_path.parent.name, field)
        assert (result_path.parent / "macro_cycles.csv").read_bytes() == (old_path / "macro_cycles.csv").read_bytes()
        for name in ("out0.hex", "out1.hex"):
            assert (result_path.parent / name).read_bytes() == (old_path / name).read_bytes(), name
        timing = validate_case(result_path.parent)
        cases.append({key: case[key] for key in ("n", "phase", "cycles", "checks")} |
                     dict(macro_boundaries=len(timing["instructions"])))
    assert len(cases) == 12
    assert {(c["n"], c["phase"]) for c in cases} == {
        (n, phase) for n in (640, 976, 1344) for phase in ("keygen", "encap", "decap", "decap_invalid")}
    result = dict(status="PASS", preserved_trees=list(baseline),
                  original_sources_and_selected_results_unchanged=True,
                  rtl_sha256=current, driver_sha256=driver, cases=cases,
                  checks=sum(c["checks"] for c in cases),
                  macro_boundaries=sum(c["macro_boundaries"] for c in cases),
                  memory_dumps_and_cycle_traces_match_baseline=True, full_size_functional_kat=False)
    (TARGET / "functional_validation.json").write_text(json.dumps(result, indent=2), encoding="ascii")
    return result


def resource_audit(board, functional):
    directory = TARGET / f"synth_{board}"
    log = (directory / "vivado.log").read_text(errors="replace")
    assert "CONTROL_PARTITION_COMPLETE" in log, f"Incomplete diagnostic run: {board}"
    assert "-flatten_hierarchy none" in log
    assert manifest(directory / "rtl_snapshot") == functional["rtl_sha256"]
    previous = "synth_artix_hash_lutram_softmac_physopt" if board == "artix" else "synth_zcu104_hash_lutram_softmac"
    old_directory = ROOT / "build/v3" / previous
    old = json.loads((old_directory / "summary.json").read_text())
    images = {}
    for name in ("inst.bin", "uinst.bin", "mem0.hex", "mem1.hex"):
        radix = 2 if name.endswith(".bin") else 16
        words = [int(line, radix) for line in (directory / name).read_text().splitlines()]
        old_words = [int(line, radix) for line in (old_directory / name).read_text().splitlines()]
        assert words == old_words, name
        images[name] = dict(file_sha256=sha(directory / name), baseline_file_sha256=sha(old_directory / name),
                            words=len(words), values_sha256=hashlib.sha256(json.dumps(words).encode("ascii")).hexdigest())
    assert json.loads((directory / "image.json").read_text()) == json.loads((old_directory / "image.json").read_text())
    hierarchy_rows = hierarchy(directory / "utilization_hier_route.rpt")
    total = hierarchy_rows["Frodo"]
    groups = {}
    omitted_zero_rows = []
    for name, path in GROUPS.items():
        if name == "wrapper_local" and path not in hierarchy_rows:
            # Vivado omits the wrapper self-row when it owns no primitives.
            assert path.rsplit("/", 1)[0] in hierarchy_rows
            row = dict.fromkeys(total, 0)
            omitted_zero_rows.append(path)
        else:
            row = hierarchy_rows[path]
        groups[name] = row | dict(lut_percent=100 * row["lut"] / total["lut"],
                                 logic_lut_percent=100 * row["logic_lut"] / total["logic_lut"],
                                 ff_percent=100 * row["ff"] / total["ff"])
    assert groups["wrapper_local"]["lut"] == groups["wrapper_local"]["ff"] == 0
    assert total["dsp"] == 0 and total["bram36_eq"] == 15
    assert groups["ram0"]["bram36_eq"] + groups["ram1"]["bram36_eq"] == 14
    assert groups["pure_control"]["bram36_eq"] == groups["shared_datapath"]["bram36_eq"] == 0
    assert groups["macro_rom"]["bram36_eq"] == groups["micro_rom"]["bram36_eq"] == 0.5
    assert sum(g["lutram"] for name, g in groups.items() if name != "hash") == 0
    timing_text = (directory / "timing_route.rpt").read_text()
    values = re.search(r"WNS\(ns\)[^\n]*\n[^\n]*\n\s*([^\n]+)", timing_text)[1].split()
    assert len(values) == 12
    slacks = {key: float(values[i]) for key, i in (("wns_ns", 0), ("whs_ns", 4), ("wpws_ns", 8))}
    failing = {key: int(values[i]) for key, i in (("setup", 2), ("hold", 6), ("pulse_width", 10))}
    timing_met = all(v >= 0 for v in slacks.values()) and not any(failing.values())
    row = dict(board=board, part=old["part"], period_ns=old["period_ns"], flatten_hierarchy="none",
               directive="AreaOptimized_high", hash_out_lutram=1, mac_use_dsp=0,
               total=total, groups=groups, timing_met=timing_met, failing_endpoints=failing, **slacks,
               optimized_baseline={key: old[key] for key in ("run", "logic_lut", "lutram", "ff", "total_ramb36", "wns_ns")},
               resource_delta_vs_optimized=dict(lut=total["lut"]-old["logic_lut"]-old["lutram"], ff=total["ff"]-old["ff"]),
               images=images, image_values_match_baseline=True,
               hierarchy_rows=hierarchy_rows, omitted_zero_rows=omitted_zero_rows,
               report_sha256={name: sha(directory / name) for name in
                              ("utilization_route.rpt", "utilization_hier_route.rpt", "timing_route.rpt", "routed.dcp")})
    (directory / "partition_summary.json").write_text(json.dumps(row, indent=2), encoding="ascii")
    return row


def report(resources, functional):
    lines = ["# Control Partition Diagnostic", "",
             "Hierarchy-preserving diagnostic, not a replacement for optimized paper results.", "",
             "Pure control includes macro fetch/PC, instruction decode, descriptor handling, loop setup, microsequencing, control enables and the A-row index counter.",
             "Shared datapath includes the 128-bit row accumulator, CHECK comparator/state, input/byte selectors, result selection and hash-byte formatting.",
             "AGU and both program ROMs are reported separately. All percentages use the total from the same diagnostic run.", "",
             "| Group | Artix LUT | Artix FF | Artix LUT % | ZCU104 LUT | ZCU104 FF | ZCU104 LUT % | BRAM36 eq. |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    a, z = resources
    for name in GROUPS:
        x, y = a["groups"][name], z["groups"][name]
        lines.append(f"| {name} | {x['lut']} | {x['ff']} | {x['lut_percent']:.2f} | {y['lut']} | {y['ff']} | {y['lut_percent']:.2f} | {x['bram36_eq']:g} |")
    lines += [f"| Whole diagnostic core | {a['total']['lut']} | {a['total']['ff']} | 100 | {z['total']['lut']} | {z['total']['ff']} | 100 | 15 |", "",
              "Total LUT includes LUTRAM. Hierarchical LUT packing can prevent exact addition across groups.", "",
              "| Device | Optimized LUT | Diagnostic LUT | Optimized FF | Diagnostic FF | Diagnostic WNS ns | Target met |",
              "|---|---:|---:|---:|---:|---:|---|"]
    for row in resources:
        old = row["optimized_baseline"]
        lines.append(f"| {row['board']} | {old['logic_lut']+old['lutram']} | {row['total']['lut']} | {old['ff']} | {row['total']['ff']} | {row['wns_ns']:.3f} | {row['timing_met']} |")
    lines += ["", f"Verilator: {len(functional['cases'])} partial-A cases, {functional['checks']:,} checks and {functional['macro_boundaries']} macroinstruction boundaries pass.",
              "Complete memory dumps, cycle counts and macroinstruction traces match the original selected runs.",
              "True n=640/976/1344, full S/E streams and A_ROWS=2; not full-size standard KATs.",
              "Original selected RTL, generators, simulation/synthesis tools, four selected implementation trees and frozen checkpoint are SHA-256 verified unchanged.", ""]
    (TARGET / "summary.md").write_text("\n".join(lines), encoding="ascii")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--functional-only", action="store_true")
    args = parser.parse_args()
    functional = functional_audit()
    if args.functional_only:
        print(json.dumps({key: functional[key] for key in ("status", "checks", "macro_boundaries", "original_sources_and_selected_results_unchanged")}, indent=2))
        return
    resources = [resource_audit(board, functional) for board in ("artix", "zcu104")]
    result = dict(status="PASS", generated_utc=datetime.now(timezone.utc).isoformat(),
                  diagnostic_only=True, functional=functional, resources=resources,
                  all_target_clocks_met=all(row["timing_met"] for row in resources),
                  tooling_sha256={name: sha(ROOT / name) for name in
                                  ("src/sim/control_partition/prepare.py", "src/sim/control_partition/analyze.py", "src/synth/control_partition/run.tcl")})
    (TARGET / "validation.json").write_text(json.dumps(result, indent=2), encoding="ascii")
    report(resources, functional)
    print(json.dumps(dict(status="PASS", resources=[{key: row[key] for key in
        ("board", "total", "wns_ns", "timing_met", "resource_delta_vs_optimized")} for row in resources]), indent=2))


if __name__ == "__main__":
    main()
