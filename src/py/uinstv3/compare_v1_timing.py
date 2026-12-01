"""Diagnose v1/v3 timing without changing either implementation or old evidence."""
import argparse
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "build/v3/timing_diagnosis"
NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def v1_program(name):
    path = ROOT / "src/py/uinst" / f"{name}.py"
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    code = next(ast.literal_eval(node.value) for node in tree.body
                if isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "multi_inst" for t in node.targets))
    # Load the assembler class alone; do not execute the original script's print loop.
    assembler_tree = ast.parse((path.parent / "mininst.py").read_text(encoding="utf-8-sig"))
    namespace = {}
    exec(compile(ast.Module(body=[assembler_tree.body[0]], type_ignores=[]), str(path), "exec"), namespace)
    return code, namespace["MicrocodeAssembler"]().assemble_batch(code)


def documented_cycles():
    rows = []
    for path in sorted((ROOT / "doc").glob("*.docx")):
        if not path.name.startswith("Frodo"):
            continue
        with zipfile.ZipFile(path) as archive:
            document = ET.fromstring(archive.read("word/document.xml"))
        for table in document.findall(".//w:body/w:tbl", NS):
            parsed = []
            for row in table.findall("w:tr", NS):
                parsed.append(["".join(node.text or "" for node in cell.findall(".//w:t", NS))
                               for cell in row.findall("w:tc", NS)])
            if parsed and parsed[0][0] == "\u8fd0\u884c\u5468\u671f\u6570":
                for row in parsed[1:]:
                    n = int(row[0].replace("Frodo", "").strip())
                    rows.append(dict(n=n, cycles=[int(value.replace(",", "").strip()) for value in row[1:]],
                                     source=str(path.relative_to(ROOT))))
    assert len(rows) == 3, rows
    return rows


def current_comparison(timing_path, output):
    timing = json.loads(timing_path.read_text())
    diagnostic_path = OUT / "comparison.json"
    diagnostic = json.loads(diagnostic_path.read_text())
    controller = ROOT / "src/rtl/v1/Control/ucontrol.v"
    assert diagnostic["v1_controller_sha256"] == hashlib.sha256(controller.read_bytes()).hexdigest()
    model = ROOT / "src/py/uinstv3/cycle_model.py"
    assert timing["model_sha256"] == hashlib.sha256(model.read_bytes()).hexdigest()
    original = documented_cycles()
    rows = []
    for result in timing["results"]:
        n, algorithm = result["n"], result["algorithm"]
        measured = next(row for row in original if row["n"] == n)["cycles"][
            ("keygen", "encap", "decap").index(algorithm)]
        amat_name = "AMatmul" if algorithm == "keygen" else "matmulA"
        v1_amat = next(row["cycles_to_done"] for row in diagnostic["v1_replay"]
                       if row["n"] == n and row["a_rows"] == n and row["program"] == amat_name)
        v1_mat = next(row["cycles_to_done"] for row in diagnostic["v1_replay"]
                      if row["n"] == n and row["program"] == "Matmul")
        amat = [row for row in result["instructions"] if row["name"] == "AMATMUL"]
        mat = [row for row in result["instructions"] if row["name"] == "MATMUL"]
        assert len(amat) == 1
        matrix_delta = amat[0]["cycles"] - v1_amat + sum(row["cycles"] - v1_mat for row in mat)
        difference = result["cycles"] - measured
        row = dict(n=n, algorithm=algorithm, v1_documented=measured,
                   v3_predicted=result["cycles"], difference=difference,
                   increase_percent=100*difference/measured,
                   v1_amat_micro_done=v1_amat, v3_amat_macro_cycles=amat[0]["cycles"],
                   ordinary_matmul_calls=len(mat), v1_matmul_micro_done=v1_mat,
                   v3_matmul_macro_cycles=[item["cycles"] for item in mat],
                   matrix_delta_with_counting_scope_offset=matrix_delta,
                   remaining_delta=difference-matrix_delta)
        rows.append(row)
        print(f"{algorithm}{n}: v1={measured}, v3={result['cycles']}, delta={difference:+d} ({row['increase_percent']:+.2f}%)")
    report = dict(classification="v1 documented full-size measurements versus v3 full-A control predictions",
                  counting_scope="Host preload/readout excluded; v1 phase replays stop at micro-DONE, v3 phases include macro overhead.",
                  remaining_delta_scope="Includes sampling, packing, digest schedule and phase overhead; no complete v1 non-matrix phase replay.",
                  current_timing_report=str(timing_path),
                  current_timing_sha256=hashlib.sha256(timing_path.read_bytes()).hexdigest(),
                  model_sha256=timing["model_sha256"], macro_sha256=timing["macro_sha256"],
                  micro_sha256=timing["micro_sha256"],
                  v1_diagnostic_sha256=hashlib.sha256(diagnostic_path.read_bytes()).hexdigest(),
                  document_sha256={row["source"]: hashlib.sha256((ROOT / row["source"]).read_bytes()).hexdigest()
                                   for row in original},
                  results=rows)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="ascii")


def phase_replay(output, timing_path=None):
    target = OUT / "v1_phase_control"
    target.mkdir(parents=True, exist_ok=True)
    controller = ROOT / "src/rtl/v1/Control/ucontrol.v"
    driver = ROOT / "src/sim/v3/v1_timing_test.cpp"
    command = ["verilator", "--cc", "--exe", "--build", "-j", "4", "-Wno-fatal",
               "--top-module", "ucontrol", "--Mdir", str(target), str(controller), str(driver)]
    with (target / "build.log").open("w") as log:
        subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
    # Counts from the unchanged v1 Control.v, opcode 011 and opcode 000/func=1.
    counts = {
        "genS": {640: (60,21,20,0,100), 976: (114,17,14,0,100), 1344: (158,17,2,0,100)},
        "genE": {640: (1,60,21,19,100), 976: (3,114,17,11,100), 1344: (15,157,17,4,100)},
        "pkh": {976: (15,16,113,17,100), 1344: (15,4,157,17,100)},
    }
    stored_rom = (ROOT / "src/coe/uinst_coe/uinst.bin").read_text().splitlines()
    rows = []
    for name, levels in counts.items():
        _, words = v1_program(name)
        locations = [i for i in range(len(stored_rom)-len(words)+1)
                     if stored_rom[i:i+len(words)] == words]
        assert locations, (name, "microcode differs from stored v1 ROM")
        image = OUT / f"v1_phase_{name}.bin"
        image.write_text("\n".join(words) + "\n", encoding="ascii")
        for n, loops in levels.items():
            command = [str(target / "Vucontrol"), str(image), str(n), "1", "1", name,
                       *map(str, loops)]
            row = json.loads(subprocess.check_output(command, text=True))
            if name in ("genS", "genE"):
                assert row["memory_writes"] == 8*n, row
            else:
                assert row["input_raw_bytes"] == 16*n, row
            row.update(program=name, loops=loops, stored_rom_locations=locations)
            rows.append(row)
            print(json.dumps(row), flush=True)
    report = dict(classification="v1 control-only phase replay; no data/hash arithmetic or outer macro overhead",
                  rows=rows, controller_sha256=hashlib.sha256(controller.read_bytes()).hexdigest(),
                  driver_sha256=hashlib.sha256(driver.read_bytes()).hexdigest(),
                  loop_decoder_sha256=hashlib.sha256((controller.parent / "Control.v").read_bytes()).hexdigest())
    legacy = json.loads((OUT / "comparison.json").read_text())["v1_replay"]
    for previous in legacy:
        command = [str(target / "Vucontrol"), str(OUT / f"v1_{previous['program']}.bin"),
                   str(previous["n"]), str(previous["a_rows"]), "1", previous["program"]]
        replayed = json.loads(subprocess.check_output(command, text=True))
        assert all(replayed[key] == value for key, value in previous.items() if key in replayed)
    report["unchanged_legacy_matrix_replay_cases"] = len(legacy)
    if timing_path is not None:
        timing = json.loads(timing_path.read_text())
        report["v3_timing_sha256"] = hashlib.sha256(timing_path.read_bytes()).hexdigest()
        comparisons = []
        for result in timing["results"]:
            if result["algorithm"] != "keygen":
                continue
            n, instructions = result["n"], result["instructions"]
            start = next(i for i, row in enumerate(instructions) if row["name"] == "ABSORB_BYTE")
            amat = next(i for i, row in enumerate(instructions) if row["name"] == "AMATMUL")
            sampling = instructions[start+2:amat]
            old = [row for row in rows if row["n"] == n and row["program"] in ("genS", "genE")]
            expected_permutations = sum(row["absorbs"]+row["squeezes"] for row in old)
            actual_permutations = sum(row["events"].get(name, 0) for row in sampling
                                      for name in ("absorb_permutations", "squeeze_permutations"))
            assert actual_permutations == expected_permutations
            comparison = dict(n=n, v1_sampling=sum(row["cycles_to_done"] for row in old),
                              v3_sampling=sum(row["cycles"] for row in sampling),
                              sampling_permutations=expected_permutations)
            comparison["sampling_delta"] = comparison["v3_sampling"]-comparison["v1_sampling"]
            if n != 640:
                pkh = instructions[amat+2:]
                assert pkh[0]["name"] == "ABSORB" and pkh[-1]["name"] == "SQUEEZE"
                old_pkh = next(row for row in rows if row["n"] == n and row["program"] == "pkh")
                matrix_hash = pkh[1:-1]
                assert sum(row["events"].get("input_raw_bytes", 0) for row in matrix_hash) == 16*n
                assert sum(row["events"].get("absorb_permutations", 0) for row in matrix_hash) == old_pkh["absorbs"]
                comparison.update(v1_pkh_matrix_input=old_pkh["cycles_to_done"],
                                  v3_pkh_matrix_input=sum(row["cycles"] for row in matrix_hash),
                                  pkh_permutations=old_pkh["absorbs"])
                comparison["pkh_delta"] = comparison["v3_pkh_matrix_input"]-comparison["v1_pkh_matrix_input"]
            comparisons.append(comparison)
            print(json.dumps(comparison), flush=True)
        report["keygen_phase_comparison"] = comparisons
        report["comparison_scope"] = "Sampling includes initial permutation and S/E output, excludes seed input. PKH excludes seedA input and digest output. v1 excludes macro overhead; v3 includes it."
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="ascii")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    source, words = v1_program("AMatmul")
    image = OUT / "v1_amatmul.bin"
    image.write_text("\n".join(words) + "\n", encoding="ascii")
    target = OUT / "v1_control"
    target.mkdir(exist_ok=True)
    command = ["verilator", "--cc", "--exe", "--build", "-j", "4", "-Wno-fatal",
               "--top-module", "ucontrol", "--Mdir", str(target),
               str(ROOT / "src/rtl/v1/Control/ucontrol.v"),
               str(ROOT / "src/sim/v3/v1_timing_test.cpp")]
    with (target / "build.log").open("w") as log:
        result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        print((target / "build.log").read_text()[-8000:])
        result.check_returncode()
    replay = []
    for program in ("AMatmul", "matmulA", "Matmul"):
        _, code = v1_program(program)
        program_image = OUT / f"v1_{program}.bin"
        program_image.write_text("\n".join(code) + "\n", encoding="ascii")
        stored_rom = (ROOT / "src/coe/uinst_coe/uinst.bin").read_text().splitlines()
        locations = [i for i in range(len(stored_rom)-len(code)+1) if stored_rom[i:i+len(code)] == code]
        for n in (640, 976, 1344):
            for rows in ((n,) if program=="Matmul" else (2,n)):
                text = subprocess.check_output([str(target/"Vucontrol"), str(program_image), str(n), str(rows), "1", program], text=True)
                row = json.loads(text)
                expected = n*16 if program=="Matmul" else n*rows*2
                assert row["memory_writes"] == expected, row
                # Matmul's branch slots also start two discarded operations per outer trip.
                assert row["mac_groups"] == (n*18 if program=="Matmul" else expected), row
                # v1 consumes a 64-bit cache word for four A coefficients; v3 consumes 16 bits.
                assert row["output_words"] == (0 if program=="Matmul" else n*rows//4), row
                row.update(program=program,stored_rom_locations=locations)
                replay.append(row)
                print(json.dumps(row), flush=True)
    v3 = json.loads((ROOT / "build/v3/timing/full_cycles.json").read_text())
    original = documented_cycles()
    comparison = []
    for result in v3["results"]:
        n = result["n"]
        algorithm = result["algorithm"]
        measured = next(row for row in original if row["n"] == n)["cycles"][("keygen", "encap", "decap").index(algorithm)]
        amat = next(row for row in result["instructions"] if row["name"] == "AMATMUL")
        old_amat = next(row for row in replay if row["program"]=="AMatmul" and row["n"]==n and row["a_rows"]==n)
        comparison.append(dict(n=n, algorithm=algorithm, v1_documented=measured,
                               v3_cycles=result["cycles"], difference=result["cycles"]-measured,
                               ratio=result["cycles"]/measured, v1_amat_replay=old_amat["cycles_to_done"],
                               v3_amat=amat["cycles"],
                               amat_difference=amat["cycles"]-old_amat["cycles_to_done"],
                               remainder=(result["cycles"]-amat["cycles"])
                                         -(measured-old_amat["cycles_to_done"])))
    # Reuse the immutable, previously built baseline executable and its own memory images.
    baseline_model = ROOT / "build/v3/checkpoint_0516/python/cycle_model.py"
    spec = importlib.util.spec_from_file_location("cycle_model_0516", baseline_model)
    model = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(model)
    validate_case = model.validate_case
    rtl_recheck=[]
    binary=ROOT/"build/v3/core_reg_a2/VFrodo"
    manifest=json.loads((binary.parent/"source_manifest.json").read_text())
    for n in (640,976,1344):
        original_case=ROOT/f"build/v3/keygen{n}_hash_reg_combined"
        record=json.loads((original_case/"result.json").read_text())
        assert record["rtl_sha256"]==manifest
        case=OUT/f"v3_keygen{n}"
        case.mkdir(exist_ok=True)
        for path in original_case.iterdir():
            if path.name in ("inst.bin","uinst.bin","metadata.json","result.json") or path.name.startswith("mem"):
                shutil.copy2(path,case/path.name)
        meta=json.loads((case/"metadata.json").read_text())
        command=[str(binary),str({640:1,976:2,1344:3}[n]),str(meta["program_end"]),"2000000",str(meta["mode"]),str(meta["program_start"])]
        if n==640: command.append("trace.csv")
        completed=subprocess.run(command,cwd=case,capture_output=True,text=True,check=True)
        assert f"DONE cycles={record['cycles']}" in completed.stdout
        actual=[b"".join(int(line,16).to_bytes(8,"little") for line in (case/f"out{b}.hex").read_text().splitlines()) for b in (0,1)]
        for bank,offset,expected,size in meta["checks"]:
            assert int.from_bytes(actual[bank][offset:offset+size],"little")==expected
        checked=validate_case(case,skip=False)
        rtl_recheck.append(dict(n=n,cycles=checked["cycles"],checks=len(meta["checks"]),
                                macro_boundaries=len(checked["instructions"]),status="PASS"))
    report = dict(classification="Diagnostic control replay, not a full v1 KEM functional test",
                  v1_rom_latency=1,
                  latency_evidence="Original UPC_ST stores current fetch PC; return resumes after store with one synchronous ROM stage.",
                  note="v1 replay excludes outer macro launch/finish; those few clocks are included in the comparison remainder.",
                  document_rows=original, v1_replay=replay, comparison=comparison,v3_rtl_recheck=rtl_recheck,
                  baseline_model_sha256=hashlib.sha256(baseline_model.read_bytes()).hexdigest(),
                  v1_microinstructions=[{k:v for k,v in row.items() if v} for row in source],
                  v1_controller_sha256=hashlib.sha256((ROOT/"src/rtl/v1/Control/ucontrol.v").read_bytes()).hexdigest())
    (OUT / "comparison.json").write_text(json.dumps(report, indent=2), encoding="ascii")
    for row in comparison:
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--current-report", type=Path)
    parser.add_argument("--phase-report", type=Path)
    parser.add_argument("--output", type=Path, default=OUT / "current_comparison.json")
    args = parser.parse_args()
    if args.phase_report:
        phase_replay(args.phase_report.resolve(), args.current_report.resolve() if args.current_report else None)
    elif args.current_report:
        current_comparison(args.current_report.resolve(), args.output.resolve())
    else:
        main()
