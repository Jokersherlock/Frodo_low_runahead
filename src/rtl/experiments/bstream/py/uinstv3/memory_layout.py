"""Fixed maximum-size layout; no large-matrix relocation or operand buffers."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Region:
    bank: int
    word: int
    words: int

    def descriptor(self, port=0):
        return self.bank*8192+port*4096+self.word


REGIONS = {
    "B": Region(1,0,2688),
    "S": Region(0,0,1344),
    "descriptors": Region(0,1344,16),
    "M": Region(0,1360,16),
    "encoded_mu": Region(0,1376,16),
    "seedA": Region(0,1392,2),
    "seedSE": Region(0,1394,8),
    "z": Region(0,1402,2),
    "E_Bprime": Region(1,0,2688),
    "C_received": Region(1,2688,16),
    "V": Region(1,2704,16),
    "mu": Region(1,2720,4),
    "salt": Region(1,2724,8),
    "pkh": Region(1,2732,4),
    "k": Region(1,2736,4),
    "fallback": Region(1,2740,4),
    "ss_received": Region(1,2744,4),
    "ss_reject": Region(1,2748,4),
    "ss_regenerated": Region(1,2752,4),
    "ss_output": Region(1,2756,4),
    "microentries": Region(1,3040,32),
}

# AS+E loads/flushes one row on A; S'A+E' reads on B and writes on A.
PORTS = {
    "AS+E": {"seedA":(1,1),"S":(0,1),"accumulator":(1,0)},
    "S'A+E'": {"seedA":(0,0),"S":(0,1),"accumulator_read":(1,1),"accumulator":(1,0)},
    "S'B+E''": {"S":(0,1),"accumulator_read":(1,1),"accumulator":(1,0)},
    "C-B'S": {"Bprime":(1,1),"S":(0,1),"accumulator":(0,0)},
}


def validate():
    for bank, capacity in enumerate((1536,3072)):
        regions=sorted((r.word,r.word+r.words,name) for name,r in REGIONS.items()
                       if r.bank==bank and name!="B")
        previous=0
        for start,end,name in regions:
            assert start>=previous and end<=capacity, (bank,name,start,end)
            previous=end
    for operation,ports in PORTS.items():
        assert len(set(ports.values()))==len(ports), operation
        assert ports["accumulator"][1]==0, operation
    for n in (640,976,1344):
        assert 2*n<=REGIONS["B"].words
        assert n<=REGIONS["S"].words
    return {"capacity_bytes":36864,"target_data_ramb36":9,
            "B_relocations":0,"operand_prefetch_registers":0,"arithmetic_row_accumulator_bits":128}


if __name__=="__main__":
    print(validate())
