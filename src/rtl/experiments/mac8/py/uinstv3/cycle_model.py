"""Control-only v3 timing model: actual ROMs, two-stage fetch and fixed SHAKE events."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
from isa import OP
from export_image import combined_programs
from microcode import assemble

NAMES={value:name for name,value in OP.items()}
ABSORB_NAMES={"ABSORB","ABSORB_CONT","ABSORB_STRM"}
ROOT=Path(__file__).resolve().parents[3]


def decode(word,n,a_rows):
    name=NAMES[(word>>2)&15]
    length=((word&3)<<6)|((word>>10)&63)
    bits={640:2,976:3,1344:4}[n]
    loops={
        "ABSORB":(length,0,0,0),"ABSORB_CONT":(length,0,0,0),
        "ABSORB_STRM":(length,168 if n==640 else 136,0,0),
        "SQUEEZE":(length,0,0,0),
        "SQUEEZE_STRM":(length,42 if n==640 else 34,0,0),
        "AMATMUL":(a_rows or n,(n-1)//84,21,((n-1)%84+1)//4),
        "MATMUL":(n//4,8,0,0),"MATADD":(16,0,0,0),
        "MOV":((word>>10)&63,0,0,0),
        "CHECK":(bits,0,0,0),"SELECT":(bits,0,0,0),
        "ENCDEC":(4,16,bits,0) if word&64 else (4,bits,16,0),
    }.get(name,(0,0,0,0))
    return dict(name=name,loops=loops,row_accum=name=="MATMUL" or (name=="AMATMUL" and not word&64),
                packed=n==640 and name in ABSORB_NAMES and bool(word&256),
                reset=name=="AMATMUL" or
                      (name in ABSORB_NAMES|{"ABSORB_BYTE"} and bool(word&64)),
                squeeze=name=="SQUEEZE_STRM" or (name=="HASH_RND" and bool(word&64)))


class ControlClock:
    def __init__(self,micro,entries,n,a_rows=0,skip=True):
        self.micro=micro+[0]*(256-len(micro))
        self.entries=entries
        self.n=n
        self.a_rows=a_rows
        self.skip=skip
        self.phase=0
        self.ready_at=None
        self.clock=0

    def macro(self,word):
        config=decode(word,self.n,self.a_rows)
        name=config["name"]
        # IF0/IF1/IF2, decoder IF+six ID clocks, EX launch and finish:
        # 13 clocks outside the RUN/WAIT interval, which includes ROM fill.
        self.clock+=12
        if config["reset"]:
            self.phase=0
            self.ready_at=None
        pc=self.entries[name]
        previous_pc=0
        read_stage=out_stage=0
        counts=[0]*4
        returns=[0]*4
        initialized=[False]*4
        running=True
        start=self.clock
        stats=Counter()
        seen={}
        skipped=0
        commits=[False,False]
        while True:
            word=out_stage
            load=(word>>1)&7
            update=(word>>4)&7
            ready=self.ready_at is not None and self.clock>=self.ready_at
            if self.skip and running and update&4 and counts[update&3]>1:
                index=update&3
                relative_ready=None if self.ready_at is None else max(0,self.ready_at-self.clock)
                key=(pc,previous_pc,read_stage,out_stage,running,
                     tuple(count if i!=index else 0 for i,count in enumerate(counts)),
                     tuple(returns),tuple(initialized),self.phase,relative_ready,tuple(commits))
                if key in seen:
                    old_clock,old_count,old_stats=seen[key]
                    delta=old_count-counts[index]
                    repetitions=(counts[index]-1)//delta if delta>0 else 0
                    if repetitions:
                        elapsed=(self.clock-old_clock)*repetitions
                        for signal,count in tuple(stats.items()):
                            stats[signal]+=(count-old_stats[signal])*repetitions
                        counts[index]-=delta*repetitions
                        self.clock+=elapsed
                        skipped+=elapsed
                        if self.ready_at is not None and not ready: self.ready_at+=elapsed
                seen[key]=(self.clock,counts[index],stats.copy())

            done=bool(word&1)
            stall=bool(word&(1<<20))
            if not running:
                assert word==0, "WAIT must hold a side-effect-free microinstruction"
                stats["hash_wait_clocks"]+=1
            next_running=not stall if running else ready
            next_pc=pc
            if running:
                next_pc=(pc+1)&255
                assert not (load&4 and update&4), "simultaneous loop load/update"
                if load&4:
                    index=load&3
                    count=config["loops"][index]
                    if index==1 and config["packed"]:
                        count=180 if self.phase==0 or self.phase>=14 else 179
                    assert count>0, (name,"zero trip count",index)
                    counts[index]=count
                    returns[index]=previous_pc
                    initialized[index]=True
                elif update&4:
                    index=update&3
                    assert initialized[index] and counts[index]>0, (name,"uninitialized loop",index)
                    counts[index]-=1
                    if counts[index]: next_pc=returns[index]

            if word&(1<<18):
                self.phase=0
                self.ready_at=None
            if word&(1<<16):
                stats["input_raw_bytes"]+=1
                if config["packed"]: self.phase=(self.phase+1)&15
                if ready: self.ready_at=None
            if word&(1<<17):
                squeeze=config["squeeze"]
                if name=="AMATMUL": squeeze=((word>>22)&3)==1
                stats["squeeze_permutations" if squeeze else "absorb_permutations"]+=1
                self.ready_at=self.clock+(202 if squeeze else 204)
            matrix=name in ("AMATMUL","MATMUL")
            commit=commits[1] if matrix else False
            for bit,signal in ((15,"mac_groups"),(19,"output_words"),(21,"memory_writes")):
                if word&(1<<bit):
                    row_op=(word>>28)&3
                    if bit==21 and matrix and row_op!=3:
                        continue
                    if bit!=21 or (row_op==3 if config["row_accum"] else row_op!=3):
                        stats[signal]+=1
                    elif config["row_accum"]:
                        stats["row_accumulator_updates"]+=1
            if commit:
                stats["row_accumulator_updates" if config["row_accum"] else "memory_writes"]+=1
            commits=[bool(word&(1<<15)),commits[0]]

            previous_pc,pc=pc,next_pc
            read_stage,out_stage=self.micro[previous_pc],read_stage
            running=next_running
            self.clock+=1
            if done: break
            if self.clock-start>100_000_000: raise RuntimeError(f"microcode timeout: {name}")

        self.clock+=1
        return dict(name=name,cycles=self.clock-start+12,
                    micro_clocks=self.clock-start-1,skipped_clocks=skipped,
                    events=dict(stats),pack_phase_end=self.phase)


def simulate(words,micro,entries,n,a_rows=0,skip=True,start_pc=1):
    machine=ControlClock(micro,entries,n,a_rows,skip)
    results=[]
    cursor=1
    for pc,word in enumerate(words[start_pc:],start_pc):
        result=machine.macro(word)
        result.update(pc=pc,start=cursor,end=cursor+result["cycles"])
        results.append(result)
        cursor=result["end"]
    results[-1]["end"]-=1
    by_opcode={name:dict(calls=sum(row["name"]==name for row in results),
                        cycles=sum(row["cycles"] for row in results if row["name"]==name))
               for name in dict.fromkeys(row["name"] for row in results)}
    return dict(n=n,a_rows=a_rows,cycles=cursor-1,instructions=results,
                by_opcode=by_opcode,
                events=dict(sum((Counter(row["events"]) for row in results),Counter())))


def validate_case(directory,skip=True):
    directory=Path(directory)
    meta=json.loads((directory/"metadata.json").read_text())
    macro=[int(line,2) for line in (directory/"inst.bin").read_text().splitlines()]
    micro=[int(line,2) for line in (directory/"uinst.bin").read_text().splitlines()]
    entries=meta["entries"]
    result=simulate(macro[:meta["program_end"]+1],micro,entries,meta["n"],meta["a_rows"],skip,
                    start_pc=meta.get("program_start",1))
    expected=list(csv.DictReader((directory/"macro_cycles.csv").open(newline="")))
    assert expected[0]==dict(pc="0",start="0",end="1"), expected[0]
    assert len(expected)==len(result["instructions"])+1
    for predicted,actual in zip(result["instructions"],expected[1:]):
        wanted={key:int(actual[key]) for key in ("pc","start","end")}
        got={key:predicted[key] for key in wanted}
        assert wanted==got, (directory.name,predicted["name"],wanted,got)
    actual=json.loads((directory/"result.json").read_text())
    assert result["cycles"]==actual["cycles"], (directory,result["cycles"],actual["cycles"])
    for name,key in (("inst.bin","macro_sha256"),("uinst.bin","micro_sha256")):
        assert hashlib.sha256((directory/name).read_bytes()).hexdigest()==actual[key]
    result.update(status="PASS",rtl_result=directory.name,hash_buffer=actual.get("hash_buffer","historical"))
    (directory/"timing_validation.json").write_text(json.dumps(result,indent=2),encoding="ascii")
    print(f"PASS timing {directory.name}: {result['cycles']} clocks, all {len(result['instructions'])} macro boundaries match",flush=True)
    return result


def full_report(output,skip=True):
    micro,entries=assemble()
    image,ranges=combined_programs()
    results=[]
    for n in (640,976,1344):
        for algorithm in ("keygen","encap","decap"):
            selected=ranges[f"{algorithm}{n}"]
            result=simulate(image[:selected["end"]+1],micro,entries,n,skip=skip,start_pc=selected["start"])
            result.update(algorithm=algorithm,program_range=selected,
                          classification="control-model prediction, full A; host transfers excluded")
            results.append(result)
            print(f"{algorithm}{n}: {result['cycles']} clocks",flush=True)
    output=Path(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    def rom_sha256(words,width,capacity):
        padded=words+[0]*(capacity-len(words))
        payload="".join(f"{word:0{width}b}\n" for word in padded).encode("ascii")
        return hashlib.sha256(payload).hexdigest()
    output.write_text(json.dumps(dict(model="v3 control only; no Keccak or matrix arithmetic",
                                     hash_absorb_to_ready=204,hash_squeeze_to_ready=202,
                                     hash_buffer_cycles_equal=True,
                                     macro_sha256=rom_sha256(image,28,512),
                                     micro_sha256=rom_sha256(micro,32,256),
                                     model_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                                     results=results),indent=2),encoding="ascii")
    with output.with_suffix(".csv").open("w",newline="",encoding="ascii") as stream:
        writer=csv.DictWriter(stream,fieldnames=("n","algorithm","cycles","ms_at_100mhz","ms_at_200mhz"))
        writer.writeheader()
        for result in results:
            cycles=result["cycles"]
            writer.writerow(dict(n=result["n"],algorithm=result["algorithm"],cycles=cycles,
                                 ms_at_100mhz=cycles/100000,ms_at_200mhz=cycles/200000))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="command",required=True)
    validate=sub.add_parser("validate")
    validate.add_argument("directories",nargs="+")
    validate.add_argument("--no-skip",action="store_true")
    full=sub.add_parser("full")
    full.add_argument("--output",default=str(ROOT/"build/v3/timing/full_cycles.json"))
    full.add_argument("--no-skip",action="store_true")
    args=parser.parse_args()
    if args.command=="validate":
        for directory in args.directories: validate_case(directory,not args.no_skip)
    else: full_report(args.output,not args.no_skip)
