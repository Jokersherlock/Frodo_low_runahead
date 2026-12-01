"""Summarize completed standalone MAC experiments, excluding failed runs."""
import argparse
import hashlib
import json
from pathlib import Path
import re


def summarize(directory):
    directory = Path(directory)
    log = (directory / "vivado.log").read_text(errors="replace")
    completed = re.findall(
        r"^LOWBIT_IMPLEMENTATION_COMPLETE variant=(\S+) scope=(\S+) part=(\S+) "
        r"period=([\d.]+) DSP=(\d+) CARRY=(\d+)$", log, re.M)
    if not completed:
        raise ValueError(f"{directory}: implementation incomplete")
    variant, scope, part, period, dsps, carries = completed[-1]
    util = (directory / "utilization_route.rpt").read_text()

    def used(label):
        found = re.search(r"^\|\s*" + label + r"\s*\|\s*(\d+)", util, re.M)
        if not found:
            raise ValueError(f"{directory}: missing {label}")
        return int(found[1])

    timing = (directory / "timing_route.rpt").read_text()
    match = re.search(r"WNS\(ns\)[^\n]*\n[^\n]*\n\s*([^\n]+)", timing)
    if not match or len(match[1].split()) != 12:
        raise ValueError(f"{directory}: unknown timing format")
    values = match[1].split()
    wns, whs, wpws = (float(values[i]) for i in (0, 4, 8))
    failed = {name: int(values[i]) for name, i in (("setup", 2), ("hold", 6), ("pulse_width", 10))}
    result = dict(run=directory.name, variant=variant, scope=scope, part=part,
                  period_ns=float(period), logic_lut=used("LUT as Logic"),
                  lutram=used("LUT as Memory"), ff=used("(?:Slice|CLB) Registers"),
                  dsp=int(dsps), carry=int(carries), wns_ns=wns, whs_ns=whs,
                  wpws_ns=wpws, failing_endpoints=failed,
                  timing_met=min(wns, whs, wpws) >= 0 and not any(failed.values()),
                  registered_boundary=scope == "bench")
    assert result["dsp"] == used("DSPs")
    assert result["lutram"] == 0
    hierarchy = {}
    headers = []
    for line in (directory / "utilization_hier_route.rpt").read_text().splitlines():
        fields = [field.strip() for field in line.split("|")[1:-1]]
        if fields and fields[0] == "Instance":
            headers = fields
        elif headers and len(fields) == len(headers) and fields[2].isdigit():
            row = dict(zip(headers, fields))
            hierarchy[fields[0]] = {key: int(row[label]) for key, label in
                                  (("logic_lut", "Logic LUTs"), ("ff", "FFs"),
                                   ("dsp", "DSP Blocks"), ("lutram", "LUTRAMs"))}
    if scope == "bench":
        result["mac_resources"] = hierarchy["u_mac"]
        result["boundary_ff"] = result["ff"] - hierarchy["u_mac"]["ff"]
        assert result["boundary_ff"] == 230
    snapshot = directory / "rtl_snapshot"
    result["rtl_sha256"] = {str(p.relative_to(snapshot)): hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in sorted(snapshot.rglob("*")) if p.is_file()}
    (directory / "summary.json").write_text(json.dumps(result, indent=2), encoding="ascii")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directories", nargs="+", type=Path)
    args = parser.parse_args()
    records = [summarize(path) for path in args.directories]
    for record in records:
        print(json.dumps({k: v for k, v in record.items() if k != "rtl_sha256"}))
