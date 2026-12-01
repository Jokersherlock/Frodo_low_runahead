"""Run v3 Verilator tests from the hardware repository root, inside WSL."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "py/uinstv3"))
from phase_vectors import generate,write_words
from kem_programs import generate_case
from export_image import combined_programs

ROOT = Path(__file__).resolve().parents[3]
BUILD = ROOT / "build" / "v3"
MAC_USE_DSP = None


def run(command):
    print("+", "verilator build" if command[0]=="verilator" else " ".join(map(str, command)), flush=True)
    if command[0] == "verilator":
        log = Path(command[command.index("--Mdir")+1]) / "build.log"
        with log.open("w") as output:
            result = subprocess.run(list(map(str, command)), cwd=ROOT, stdout=output, stderr=subprocess.STDOUT)
        if result.returncode:
            print("\n".join(log.read_text().splitlines()[-60:]))
            result.check_returncode()
        print(f"Build log: {log}")
    else:
        subprocess.run(list(map(str, command)), cwd=ROOT, check=True)


def hash_test(hash_buffer="lutram"):
    target = BUILD / f"hash_{hash_buffer}"
    target.mkdir(parents=True, exist_ok=True)
    vectors = target / "vectors.txt"
    lines = []
    for lev, rate, shake in ((0, 168, hashlib.shake_128), (1, 136, hashlib.shake_256)):
        for size in (1, 18, 33, rate-1, rate, rate+1, 2*rate+17, 0):
            msg = bytes((i*37+size) & 255 for i in range(size))
            out = shake(msg).digest(2*rate+10)
            lines.append(f"shake{128 if lev == 0 else 256}_{size} {lev} {msg.hex() or '-'} {out.hex()}")
    vectors.write_text("\n".join(lines)+"\n", encoding="ascii")
    sources = sorted((ROOT / "src/rtl/v3/Hash").glob("*.v"))
    run(["verilator", "--cc", "--exe", "--build", "-j", "4", "--assert",
         "-Wno-fatal", "--top-module", "keccak", "--Mdir", target,
         f"-GHASH_OUT_LUTRAM={int(hash_buffer=='lutram')}",
         *sources, ROOT / "src/sim/v3/hash_test.cpp"])
    run([target / "Vkeccak", vectors])
    record=dict(status="PASS",cases=len(lines),hash_buffer=hash_buffer,
                absorb_to_ready=204,squeeze_to_ready=202,reset_masking="PASS",
                vector_sha256=hashlib.sha256(vectors.read_bytes()).hexdigest(),
                driver_sha256=hashlib.sha256((ROOT/"src/sim/v3/hash_test.cpp").read_bytes()).hexdigest(),
                rtl_sha256={str(path.relative_to(ROOT/"src/rtl/v3")):hashlib.sha256(path.read_bytes()).hexdigest()
                            for path in sources})
    (target/"result.json").write_text(json.dumps(record,indent=2),encoding="ascii")


def sampler_test():
    target=BUILD/"sampler"
    target.mkdir(parents=True,exist_ok=True)
    rtl=ROOT/"src/rtl/v3"
    run(["verilator","--cc","--exe","--build","-j","4","--assert",
         "-Wno-fatal","--top-module","sample","--Mdir",target,
         rtl/"defines.vh",rtl/"sample.v",ROOT/"src/sim/v3/sample_test.cpp"])
    run([target/"Vsample"])


def encode_test():
    target=BUILD/"encode"
    target.mkdir(parents=True,exist_ok=True)
    rtl=ROOT/"src/rtl/v3"
    run(["verilator","--cc","--exe","--build","-j","4","--assert",
         "-Wno-fatal","--top-module","Encode","--Mdir",target,
         rtl/"defines.vh",rtl/"Encode.v",ROOT/"src/sim/v3/encode_test.cpp"])
    run([target/"VEncode"])


def control_test():
    target=BUILD/"control"
    target.mkdir(parents=True,exist_ok=True)
    rtl=ROOT/"src/rtl/v3"
    sources=[rtl/"defines.vh",rtl/"Control/uControl.v"]
    driver=ROOT/"src/sim/v3/control_test.cpp"
    run(["verilator","--cc","--exe","--build","-j","4","--assert",
         "-Wno-fatal","--top-module","uControl","--Mdir",target,*sources,driver])
    run([target/"VuControl"])
    record=dict(status="PASS",cases=26,max_count=2047,
                rtl_sha256={str(path.relative_to(rtl)):hashlib.sha256(path.read_bytes()).hexdigest()
                            for path in sources},
                driver_sha256=hashlib.sha256(driver.read_bytes()).hexdigest())
    (target/"result.json").write_text(json.dumps(record,indent=2),encoding="ascii")


def core_test(n, phase="sample", build=True, a_rows=2, case_index=0, hash_buffer="lutram", combined=False):
    mac_suffix = "" if MAC_USE_DSP is None else ("_mac_dsp" if MAC_USE_DSP else "_mac_soft")
    target = BUILD / f"core_{hash_buffer}_a{a_rows}{mac_suffix}"
    target.mkdir(parents=True, exist_ok=True)
    rtl = ROOT / "src/rtl/v3"
    sources = [rtl/"defines.vh", rtl/"Frodo.v", rtl/"Bus.v", rtl/"Memory.v",
               rtl/"Encode.v", rtl/"Decode.v", rtl/"sample.v"]
    sources += sorted((rtl/"Macs").glob("*.v"))
    sources += sorted((rtl/"Control").glob("*.v"))
    sources += sorted((rtl/"Hash").glob("*.v"))
    source_sha256={str(path.relative_to(rtl)):hashlib.sha256(path.read_bytes()).hexdigest()
                   for path in sources}
    driver_sha256=hashlib.sha256((ROOT/"src/sim/v3/core_test.cpp").read_bytes()).hexdigest()
    if build:
        run(["verilator", "--cc", "--exe", "--build", "-j", "4", "--assert",
             "--public-flat-rw", "-Wno-fatal", "--top-module", "Frodo", "--Mdir", target,
             f"-GA_ROWS={a_rows}", f"-GHASH_OUT_LUTRAM={int(hash_buffer=='lutram')}",
             *([] if MAC_USE_DSP is None else [f"-GMAC_USE_DSP={MAC_USE_DSP}"]),
             *sources, ROOT/"src/sim/v3/core_test.cpp"])
        (target/"source_manifest.json").write_text(json.dumps(source_sha256,indent=2),encoding="ascii")
        (target/"driver_manifest.json").write_text(json.dumps(driver_sha256),encoding="ascii")
    else:
        assert json.loads((target/"source_manifest.json").read_text())==source_sha256, "RTL changed since this core was built"
        assert json.loads((target/"driver_manifest.json").read_text())==driver_sha256, "Test driver changed since this core was built"
    case = BUILD / (f"{phase}{n}" + (f"_a{a_rows}" if a_rows!=2 else "")
                    + (f"_case{case_index}" if case_index else "")+f"_hash_{hash_buffer}"
                    + ("_combined" if combined else "") + mac_suffix)
    meta = generate_case(case,n,phase,a_rows=a_rows,case_index=case_index) if phase in ("keygen","encap","decap","decap_invalid") else generate(case,n,phase,a_rows=a_rows)
    if combined:
        image,ranges=combined_programs()
        algorithm="decap" if phase.startswith("decap") else phase
        selected=ranges[f"{algorithm}{n}"]
        meta.update(program_start=selected["start"],program_end=selected["end"],combined_image=True)
        write_words(case/"inst.bin",image+[0]*(512-len(image)),28,True)
        (case/"metadata.json").write_text(json.dumps(meta),encoding="ascii")
    command=[str(target/"VFrodo"),str({640:1,976:2,1344:3}[n]),str(meta["program_end"]),"2000000",str(meta.get("mode",1)),str(meta.get("program_start",1))]
    result=subprocess.run(command,cwd=case,capture_output=True,text=True)
    print(result.stdout,end="")
    if result.stderr: print(result.stderr,end="")
    if result.returncode:
        subprocess.run(command+["trace.csv"],cwd=case)
        result.check_returncode()
    actual = [b"".join(int(line,16).to_bytes(8,"little") for line in (case/f"out{b}.hex").read_text().splitlines()) for b in (0,1)]
    for bank, offset, expected, size in meta["checks"]:
        got = int.from_bytes(actual[bank][offset:offset+size],"little")
        if got != expected:
            subprocess.run(command+["trace.csv"],cwd=case,check=True)
            raise AssertionError(f"n={n} bank={bank} byte={offset} expected={expected} actual={got}")
    print(f"PASS {phase}{n}: {len(meta['checks'])} coefficient checks; true n, A_ROWS={a_rows}")
    cycles=int(re.search(r"DONE cycles=(\d+)",result.stdout)[1])
    record=dict(n=n,phase=phase,cycles=cycles,case_index=case_index,
        checks=len(meta["checks"]),a_rows=a_rows,status="PASS",hash_buffer=hash_buffer,combined_image=combined,
        mac_use_dsp=MAC_USE_DSP,
        rtl_sha256=source_sha256,
        driver_sha256=driver_sha256,
        macro_sha256=hashlib.sha256((case/"inst.bin").read_bytes()).hexdigest(),
        micro_sha256=hashlib.sha256((case/"uinst.bin").read_bytes()).hexdigest())
    (case/"result.json").write_text(json.dumps(record,indent=2),encoding="ascii")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("test", choices=["hash", "sampler", "encode", "control", "kem", "kem_all", "phase_suite", "matrix_suite", "sample", "sample_encap", "encdec", "small_ops", "packed_hash", "check_equal", "check_last", "keygen", "encap", "decap", "decap_invalid", "amat_left", "amat_right", "mat_v", "mat_decap"])
    parser.add_argument("--n", type=int, choices=[640,976,1344], default=640)
    parser.add_argument("--a-rows", type=int, default=2)
    parser.add_argument("--cases", type=int, default=1)
    parser.add_argument("--hash-buffer", choices=["reg","lutram"], default="lutram")
    parser.add_argument("--mac", choices=["soft","dsp"], default="soft")
    parser.add_argument("--combined-image",action="store_true")
    parser.add_argument("--build-dir",type=Path,default=BUILD)
    args = parser.parse_args()
    BUILD=args.build_dir.resolve()
    MAC_USE_DSP=int(args.mac=="dsp")
    if not 1 <= args.a_rows <= args.n:
        parser.error("--a-rows must be between 1 and n")
    if args.cases<1 or (args.cases!=1 and args.test not in ("kem","kem_all")):
        parser.error("--cases is a positive count supported by the kem suite")
    if args.combined_image and args.test not in ("kem","kem_all","keygen","encap","decap","decap_invalid"):
        parser.error("--combined-image requires a KEM algorithm or suite")
    if args.test == "hash": hash_test(args.hash_buffer)
    elif args.test == "sampler": sampler_test()
    elif args.test == "encode": encode_test()
    elif args.test == "control": control_test()
    elif args.test in ("kem","kem_all"):
        levels=(640,976,1344) if args.test=="kem_all" else (args.n,)
        if args.a_rows>min(levels): parser.error("--a-rows exceeds the smallest tested n")
        for n in levels:
            records=[]
            for case_index in range(args.cases):
                for index,phase in enumerate(("keygen","encap","decap","decap_invalid")):
                    records.append(core_test(n,phase,build=n==levels[0] and case_index==0 and index==0,
                                            a_rows=args.a_rows,case_index=case_index,hash_buffer=args.hash_buffer,combined=args.combined_image))
            suffix=("_combined" if args.combined_image else "")+f"_mac_{args.mac}"
            (BUILD/f"kem{n}_a{args.a_rows}_hash_{args.hash_buffer}{suffix}_suite.json").write_text(
                json.dumps(records,indent=2),encoding="ascii")
    elif args.test == "matrix_suite":
        for n in (640,976,1344):
            for index,phase in enumerate(("amat_left","amat_right","mat_v","mat_decap")):
                core_test(n,phase,build=n==640 and index==0,a_rows=args.a_rows,hash_buffer=args.hash_buffer)
    elif args.test == "phase_suite":
        for n in (640,976,1344):
            for index,phase in enumerate(("sample","sample_encap","small_ops","packed_hash","check_equal","check_last")):
                core_test(n,phase,build=n==640 and index==0,a_rows=args.a_rows,hash_buffer=args.hash_buffer)
    else: core_test(args.n,args.test,a_rows=args.a_rows,hash_buffer=args.hash_buffer,combined=args.combined_image)
