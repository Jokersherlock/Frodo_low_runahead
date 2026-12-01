"""Create one ROM image containing all nine full-size algorithms."""
import argparse
import json
from pathlib import Path
import struct
from isa import OP
from kem_programs import build_program,DESCRIPTORS
from memory_layout import REGIONS as R,validate
from microcode import assemble
from phase_vectors import write_words,write_memory_images


def combined_programs():
    image=[0]
    ranges={}
    for n in (640,976,1344):
        for algorithm in ("keygen","encap","decap"):
            program,listing=build_program(n,algorithm)
            start=len(image)
            image.extend(program[1:])
            ranges[f"{algorithm}{n}"]=dict(start=start,end=len(image)-1)
    assert len(image)<=512
    return image,ranges


def export(target):
    target=Path(target)
    target.mkdir(parents=True,exist_ok=True)
    image,ranges=combined_programs()
    micro,entries=assemble()
    mem=[bytearray(32768),bytearray(24576)]
    for index,(name,port) in DESCRIPTORS.items():
        struct.pack_into("<Q",mem[0],(4032+index)*8,R[name].descriptor(port))
    for name,entry in entries.items(): struct.pack_into("<Q",mem[1],(3056+OP[name])*8,entry)
    write_words(target/"inst.bin",image+[0]*(512-len(image)),28,True)
    write_words(target/"uinst.bin",micro+[0]*(256-len(micro)),31,True)
    write_memory_images(target,mem)
    metadata=dict(ranges=ranges,macro_words=len(image),micro_words=len(micro),memory=validate(),A_ROWS=0)
    (target/"image.json").write_text(json.dumps(metadata,indent=2),encoding="ascii")
    print(json.dumps(metadata,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("targets",nargs="+")
    for target in parser.parse_args().targets: export(target)
