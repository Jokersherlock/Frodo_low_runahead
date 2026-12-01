"""Check that final functional, timing and resource evidence uses the same RTL/ROMs."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[3]
BUILD=ROOT/"build/v3"
sys.path.insert(0,str(ROOT/"src/py/uinstv3"))
from cycle_model import validate_case


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(build=BUILD, resource_root=BUILD, resource_tag="", extra_a_rows=(), hash_root=None):
    hash_root=build if hash_root is None else hash_root
    rtl=ROOT/"src/rtl/v3"
    sources={str(path.relative_to(rtl)):sha256(path)
             for path in sorted(rtl.rglob("*")) if path.is_file()}
    hash_cases=[]
    for variant in ("reg","lutram"):
        directory=hash_root/f"hash_{variant}"
        row=json.loads((directory/"result.json").read_text())
        assert row["status"]=="PASS" and row["cases"]==16 and row["reset_masking"]=="PASS"
        assert row["absorb_to_ready"]==204 and row["squeeze_to_ready"]==202
        assert row["vector_sha256"]==sha256(directory/"vectors.txt")
        assert row["driver_sha256"]==sha256(ROOT/"src/sim/v3/hash_test.cpp")
        assert all(sources[name]==digest for name,digest in row["rtl_sha256"].items())
        hash_cases.append(dict(row,evidence_directory=str(directory.relative_to(ROOT))))
    full=json.loads((build/"timing/full_cycles.json").read_text())
    assert full["model_sha256"]==sha256(ROOT/"src/py/uinstv3/cycle_model.py")
    no_skip=json.loads((build/"timing/full_cycles_noskip.json").read_text())
    assert no_skip["model_sha256"]==full["model_sha256"]
    assert len(full["results"])==len(no_skip["results"])==9
    for accelerated,stepped in zip(full["results"],no_skip["results"]):
        for key in ("n","algorithm","cycles","by_opcode","events"):
            assert accelerated[key]==stepped[key], (key,"full-size model fast-forward mismatch")
        for left,right in zip(accelerated["instructions"],stepped["instructions"]):
            for key in ("pc","start","end","events","pack_phase_end"):
                assert left[key]==right[key], (key,"full-size macro fast-forward mismatch")
    timing=[]
    suites=[]
    for n in (640,976,1344):
        by_variant={}
        for variant in ("reg","lutram"):
            suite=json.loads((build/f"kem{n}_a2_hash_{variant}_combined_suite.json").read_text())
            expected={(phase,index) for phase in ("keygen","encap","decap","decap_invalid")
                      for index in range(3)}
            assert len(suite)==12 and {(row["phase"],row["case_index"]) for row in suite}==expected
            for row in suite:
                assert row["status"]=="PASS" and row["n"]==n and row["a_rows"]==2
                assert row["hash_buffer"]==variant and row["combined_image"]
                assert all(sources[name]==digest for name,digest in row["rtl_sha256"].items()), "Stale RTL simulation"
                assert row["driver_sha256"]==sha256(ROOT/"src/sim/v3/core_test.cpp"), "Stale simulation driver"
                assert row["macro_sha256"]==full["macro_sha256"] and row["micro_sha256"]==full["micro_sha256"]
                case_suffix=f"_case{row['case_index']}" if row["case_index"] else ""
                case=build/f"{row['phase']}{n}{case_suffix}_hash_{variant}_combined"
                assert json.loads((case/"result.json").read_text())==row
                aligned=validate_case(case)
                timing.append(dict(case=case.name,cycles=aligned["cycles"],
                                   macro_boundaries=len(aligned["instructions"])))
            by_variant[variant]={(row["phase"],row["case_index"]):row["cycles"] for row in suite}
            for index in range(3):
                assert by_variant[variant]["decap",index]==by_variant[variant]["decap_invalid",index]
            suites.extend(suite)
        assert by_variant["reg"]==by_variant["lutram"]

    row_boundary_cases=[]
    for a_rows in extra_a_rows:
        assert a_rows in (1,3), "Additional boundary runs use one or three A rows"
        for n in (640,976,1344):
            for phase in ("keygen","encap","decap","decap_invalid"):
                case=build/f"{phase}{n}_a{a_rows}_hash_lutram_combined"
                row=json.loads((case/"result.json").read_text())
                assert row["status"]=="PASS" and row["n"]==n and row["a_rows"]==a_rows
                assert row["hash_buffer"]=="lutram" and row["combined_image"]
                assert all(sources[name]==digest for name,digest in row["rtl_sha256"].items())
                assert row["driver_sha256"]==sha256(ROOT/"src/sim/v3/core_test.cpp")
                assert row["macro_sha256"]==full["macro_sha256"] and row["micro_sha256"]==full["micro_sha256"]
                aligned=validate_case(case,skip=False)
                row_boundary_cases.append(dict(case=case.name,cycles=aligned["cycles"],
                                               checks=row["checks"],a_rows=a_rows,
                                               macro_boundaries=len(aligned["instructions"])))

    resources=[]
    for board in ("artix","zcu104"):
        for variant, legacy in (("reg","hash_regptr"),("lutram","hash_lutram_final")):
            suffix=f"hash_{variant}_{resource_tag}" if resource_tag else legacy
            run=resource_root/f"synth_{board}_{suffix}"
            row=json.loads((run/"summary.json").read_text())
            assert row["source_sha256"]==sources, "Stale synthesis source snapshot"
            assert row["image_sha256"]["inst.bin"]==full["macro_sha256"]
            assert row["image_sha256"]["uinst.bin"]==full["micro_sha256"]
            assert row["data_ramb36"]==14 and row["timing_met"]
            assert all(row[name]>=0 for name in ("wns_ns","whs_ns","wpws_ns"))
            assert not any(row["timing_failing_endpoints"].values())
            assert row["non_keccak_lutram"]==0 and row["original_dram_connections_unchanged"]
            resources.append({key:value for key,value in row.items()
                              if key not in ("source_sha256","image_sha256")})

    record=dict(status="PASS",checked_at_utc=datetime.now(timezone.utc).isoformat(),
                rtl_sha256=sources,
                python_sha256={str(path.relative_to(ROOT)):sha256(path)
                               for path in sorted((ROOT/"src/py/uinstv3").glob("*.py"))},
                sim_sha256={path.name:sha256(path) for path in sorted(Path(__file__).parent.glob("*"))
                            if path.is_file()},
                kem_cases=len(suites),coefficient_and_byte_checks=sum(row["checks"] for row in suites),
                hash_cases=hash_cases,
                a_rows=2,full_size_functional_kat=False,
                full_size_model_skip_equivalence=True,
                macro_boundary_checks=sum(row["macro_boundaries"] for row in timing),
                row_boundary_cases=row_boundary_cases,
                timing_alignment=timing,resources=resources,
                full_A_predictions=[{key:row[key] for key in ("n","algorithm","cycles","classification")}
                                    for row in full["results"]])
    output=build/"final_validation.json"
    output.write_text(json.dumps(record,indent=2),encoding="ascii")
    print(f"FINAL PASS: {len(suites)} partial-A KEM cases, {record['macro_boundary_checks']} macro boundaries, four routed implementations")
    print(output)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--build-dir",type=Path,default=BUILD)
    parser.add_argument("--resource-root",type=Path,default=BUILD)
    parser.add_argument("--resource-tag",default="")
    parser.add_argument("--extra-a-rows",nargs="*",type=int,default=[])
    parser.add_argument("--hash-root",type=Path)
    args=parser.parse_args()
    main(args.build_dir.resolve(),args.resource_root.resolve(),args.resource_tag,args.extra_a_rows,
         args.hash_root.resolve() if args.hash_root else None)
