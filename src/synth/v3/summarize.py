"""Summarize completed Vivado OOC runs with auditable source manifests."""
import argparse
import hashlib
import json
from pathlib import Path
import re

ORIGINAL_DRAM_SHA256="544a8e0dc455b63d787c452c3675906630e639a6287e05dd40d1282bcf63305d"


def summarize(directory):
    directory=Path(directory)
    log=(directory/"vivado.log").read_text(errors="replace")
    match=re.findall(r"^V3_IMPLEMENTATION_COMPLETE part=(\S+) period=(\S+) directive=(\S+) A_ROWS=0(?: HASH_OUT_LUTRAM=([01]))?(?: MAC_USE_DSP=([01]))?",log,re.M)
    if not match:
        raise ValueError(f"{directory}: implementation did not finish")
    part,period,directive,hash_out,mac_use_dsp=match[-1]
    utilization=(directory/"utilization_route.rpt").read_text()
    def used(label):
        found=re.search(r"^\|\s*"+label+r"\s*\|\s*(\d+)",utilization,re.M)
        if not found: raise ValueError(f"{directory}: missing resource {label}")
        return int(found[1])
    timing=(directory/"timing_route.rpt").read_text()
    timing_row=re.search(r"WNS\(ns\)[^\n]*\n[^\n]*\n\s*([^\n]+)",timing)
    if not timing_row: raise ValueError(f"{directory}: missing timing summary")
    values=timing_row[1].split()
    if len(values)!=12: raise ValueError(f"{directory}: unexpected timing summary columns")
    slacks={name:float(values[index]) for name,index in
            (("wns_ns",0),("tns_ns",1),("whs_ns",4),("ths_ns",5),("wpws_ns",8),("tpws_ns",9))}
    failing={name:int(values[index]) for name,index in (("setup",2),("hold",6),("pulse_width",10))}
    timing_met=(all(slacks[name]>=0 for name in ("wns_ns","whs_ns","wpws_ns"))
                and not any(failing.values()))
    hierarchy={}
    headers=[]
    labels=dict(lut="Total LUTs",logic_lut="Logic LUTs",lutram="LUTRAMs",
                srl="SRLs",ff="FFs",ramb36="RAMB36",ramb18="RAMB18",dsp="DSP Blocks")
    for line in (directory/"utilization_hier_route.rpt").read_text().splitlines():
        fields=[field.strip() for field in line.split("|")[1:-1]]
        if fields and fields[0]=="Instance": headers=fields
        elif headers and len(fields)==len(headers) and fields[2].isdigit():
            row=dict(zip(headers,fields))
            hierarchy[fields[0]]={key:int(row[label]) for key,label in labels.items()}
    data_brams=sum(hierarchy[name]["ramb36"]+hierarchy[name]["ramb18"]/2
                   for name in ("u_mem0_ram","u_mem1_ram"))
    lutram=used("LUT as Memory")
    snapshot=directory/"rtl_snapshot"
    dram_sha256=hashlib.sha256((snapshot/"Hash/distributed_ram.v").read_bytes()).hexdigest()
    original_keccak=Path(__file__).resolve().parents[2]/"rtl/v2/Hash/keccak.v"
    marker="DRAM8 lane00_0"
    dram_connections_unchanged=(snapshot/"Hash/keccak.v").read_text(encoding="utf-8").split(marker,1)[1].splitlines()==original_keccak.read_text(encoding="utf-8").split(marker,1)[1].splitlines()
    physical_optimization=re.findall(r"^V3_IMPLEMENTATION_COMPLETE[^\n]* POST_ROUTE_PHYSOPT=(\S+)",log,re.M)
    result=dict(run=directory.name,part=part,period_ns=float(period),directive=directive,
                post_route_physopt=physical_optimization[-1] if physical_optimization else None,
                hash_output_buffer={"0":"reg","1":"lutram"}.get(hash_out,"historical"),
                mac_implementation={"0":"soft","1":"dsp","":"historical_dsp"}[mac_use_dsp],
                logic_lut=used("LUT as Logic"),lutram=lutram,
                ff=used("(?:Slice|CLB) Registers"),dsp=used("DSPs"),
                data_ramb36=data_brams,
                total_ramb36=used(r"RAMB36/FIFO\*")+used("RAMB18")/2,
                **slacks,timing_failing_endpoints=failing,timing_met=timing_met,
                non_keccak_lutram=lutram-hierarchy["u_keccak"]["lutram"],
                hash_output_resources=hierarchy.get("u_hash_out_buffer"),
                original_state_lutram=hierarchy["u_keccak"]["lutram"]-hierarchy["u_hash_out_buffer"]["lutram"],
                original_dram_sha256=dram_sha256,
                original_dram_connections_unchanged=dram_connections_unchanged,
                source_sha256={str(path.relative_to(directory/"rtl_snapshot")):
                    hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in sorted((directory/"rtl_snapshot").rglob("*")) if path.is_file()},
                image_sha256={name:hashlib.sha256((directory/name).read_bytes()).hexdigest()
                              for name in ("inst.bin","uinst.bin","mem0.hex","mem1.hex")})
    if hash_out:
        if mac_use_dsp:
            assert result["dsp"]==(4 if mac_use_dsp=="1" else 0), "Unexpected MAC DSP count"
        assert result["data_ramb36"]==14, result
        assert result["non_keccak_lutram"]==0, "Unexpected LUTRAM outside Keccak"
        assert dram_sha256==ORIGINAL_DRAM_SHA256, "Original distributed RAM implementation changed"
        assert dram_connections_unchanged, "Original Keccak DRAM connections changed"
        if hash_out=="0":
            cache=result["hash_output_resources"]
            assert cache["lutram"]==0 and cache["srl"]==0 and cache["ff"]>=1344, "FF output cache was not implemented as FFs"
    (directory/"summary.json").write_text(json.dumps(result,indent=2),encoding="ascii")
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("directories",nargs="+")
    args=parser.parse_args()
    for directory in args.directories:
        result=summarize(directory)
        print(json.dumps({k:v for k,v in result.items() if not k.endswith("sha256")},ensure_ascii=True))
