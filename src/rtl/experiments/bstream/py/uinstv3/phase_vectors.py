"""Independent hashlib sample oracle and real-dimension phase programs."""
import hashlib
import json
from pathlib import Path
import struct
from isa import OP, inst
from microcode import assemble
from hash_program import hash_segments,pack_matrix

CDF = {
    640: [4643,13363,20579,25843,29227,31145,32103,32525,32689,32745,32762,32766,32767],
    976: [5638,15915,23689,28571,31116,32217,32613,32731,32760,32766,32767],
    1344: [9142,23462,30338,32361,32725,32765,32767],
}


def sample(raw, n):
    result = []
    for (r,) in struct.iter_unpack("<H", raw):
        magnitude = sum((r >> 1) > x for x in CDF[n])
        result.append(-magnitude if r & 1 else magnitude)
    return result


def write_words(path, words, width, binary=False):
    path.write_text("".join(format(w, f"0{width}{'b' if binary else 'x'}")+"\n" for w in words), encoding="ascii")


def write_memory_images(target,mem):
    for bank,data in enumerate(mem):
        words=[int.from_bytes(data[i:i+8],"little") for i in range(0,len(data),8)]
        write_words(target/f"mem{bank}.hex",words,16)
        ranges=[(0,1024),(1024,1536)] if bank==0 else [(0,2048),(2048,3072)]
        for page,(start,end) in enumerate(ranges):
            write_words(target/f"mem{bank}.hex.{page}",words[start:end],16)


def sampling_program(emit, n, seed_word=4064, encap=False, e_bank=1):
    seed_len = {640:32,976:48,1344:64}[n]
    emit("ABSORB_BYTE", byte=0x96 if encap else 0x5f,ram_reset=1)
    emit("ABSORB", addr=seed_word, length=seed_len, ram_index=0)
    emit("HASH_RND", length=seed_len+1, mode=0, hash_lev=int(n!=640))
    rate = 84 if n==640 else 68
    available = rate
    sections = [(8*n,0,0,0),(8*n,e_bank,0,1 if encap else 2)]
    if encap: sections.append((64,1,2704,2))
    for size, bank, base, layout in sections:
        position = 0
        while position < size:
            if available == 0:
                emit("HASH_RND",length=0,mode=1,hash_lev=int(n!=640))
                available = rate
            word = base + (position % n if layout==0 else
                           2*(position%n)+(position//n)//4 if layout==1 else position//4)
            if available == rate and size-position >= rate:
                blocks = min(255,(size-position)//rate)
                emit("SQUEEZE_STRM",addr=word,loop=blocks,ram_index=bank,mode=layout,sample=1)
                position += blocks*rate
            else:
                take = min(size-position,available)
                emit("SQUEEZE",addr=word,length=take,ram_index=bank,mode=layout,sample=1)
                position += take
                available -= take


def generate(target, n=640, phase="sample", a_rows=2):
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    mem = [bytearray(32768), bytearray(24576)]
    uw, entries = assemble()
    for name, entry in entries.items():
        struct.pack_into("<Q", mem[1], (3056+OP[name])*8, entry)
    instructions = [0]
    def emit(name, **fields):
        instructions.append(inst(name, **fields))
    seed_len = {640:32,976:48,1344:64}[n]
    seed = bytes(range(seed_len))
    mem[0][4064*8:4064*8+seed_len] = seed
    count = 8*n
    encap = phase=="sample_encap"
    sampling_program(emit,n,encap=encap)
    shake = hashlib.shake_128 if n==640 else hashlib.shake_256
    samples = sample(shake(bytes([0x96 if encap else 0x5f])+seed).digest(4*count+(128 if encap else 0)), n)
    checks = []
    for i, s in enumerate(samples[:count]):
        checks.append([0, 2688*8+(i % n)*8+i//n, s & 255, 1])
    for i, e in enumerate(samples[count:2*count]):
        checks.append([1, (i%n)*16+(i//n)*2 if encap else i*2, e & 65535, 2])
    if encap:
        for i,e in enumerate(samples[2*count:]): checks.append([1,2704*8+i*2,e&65535,2])
    if phase in ("encdec", "small_ops"):
        instructions = [0]
        bits={640:2,976:3,1344:4}[n]
        message=bytes((i*37+93)&255 for i in range(bits*8))
        mem[1][2736*8:2736*8+len(message)] = message
        descriptors={1:8192+4096+2736,2:4064,3:4096+4064,4:8192+2752,
                     5:8192+4096+2688,6:4048,7:8192+2704}
        for index,desc in descriptors.items(): struct.pack_into("<Q",mem[0],(4032+index)*8,desc)
        emit("ENCDEC",src0=1,dst=2)
        emit("ENCDEC",src0=3,dst=4,mode=1)
        raw=int.from_bytes(message,"little")
        encoded=[((raw>>(i*bits))&((1<<bits)-1))<<(15-bits if n==640 else 16-bits) for i in range(64)]
        checks=[[0,4064*8+i*2,value,2] for i,value in enumerate(encoded)]
        checks += [[1,2752*8+i,value,1] for i,value in enumerate(message)]
        if phase=="small_ops":
            for i in range(128): mem[1][2688*8+i]=(i*29+3)&255
            for i in range(64): struct.pack_into("<H",mem[1],2704*8+i*2,(i*997+53)&65535)
            emit("MOV",src0=5,dst=6,length=16)
            emit("MATADD",src0=3,dst=7)
            checks += [[0,4048*8+i,(i*29+3)&255,1] for i in range(128)]
            checks += [[1,2704*8+i*2,(value+i*997+53)&(32767 if n==640 else 65535),2] for i,value in enumerate(encoded)]
    if phase in ("amat_left", "amat_right"):
        instructions = [0]
        right = phase=="amat_right"
        seed_a = bytes(range(16))
        seed_bank,seed_word=(0,4072) if right else (1,2752)
        mem[seed_bank][seed_word*8:seed_word*8+16] = seed_a
        s = [[((i*13+j*7)%19)-9 for j in range(8)] for i in range(n)]
        e = [[(i*29+j*17)&65535 for j in range(8)] for i in range(n)]
        for i in range(n):
            mem[0][2688*8+i*8:2688*8+(i+1)*8] = bytes(v&255 for v in s[i])
            for j in range(8): struct.pack_into("<H",mem[int(right)],i*16+j*2,e[i][j])
        # Descriptor: bit 13 bank, bit 12 port; low 12 bits word index.
        seed_descriptor=4072 if right else 8192+4096+2752
        for index, descriptor in ((1,seed_descriptor), (2,4096+2688), (3,8192 if right else 0)):
            struct.pack_into("<Q",mem[0],(4032+index)*8,descriptor)
        emit("AMATMUL",src0=1,src1=2,dst=3,mode=int(right))
        mask=32767 if n==640 else 65535
        a = [struct.unpack(f"<{n}H",hashlib.shake_128(struct.pack("<H",r)+seed_a).digest(2*n)) for r in range(a_rows)]
        checks=[]
        for i in range(n):
            for j in range(8):
                value = e[i][j]
                if right: value += sum(s[k][j]*a[k][i] for k in range(a_rows))
                elif i<a_rows: value += sum(a[i][k]*s[k][j] for k in range(n))
                checks.append([int(right), i*16+j*2, value&mask if right or i<a_rows else value, 2])
        for i in range(n):
            for j in range(8): checks.append([0,2688*8+i*8+j,s[i][j]&255,1])
    if phase in ("mat_v", "mat_decap"):
        instructions = [0]
        s = [[((i*13+j*7)%19)-9 for j in range(8)] for i in range(n)]
        b = [[(i*29+j*101+17)&65535 for j in range(8)] for i in range(n)]
        c = [[(i*43+j*37+3)&65535 for j in range(8)] for i in range(8)]
        mask=32767 if n==640 else 65535
        for i in range(n):
            mem[0][2688*8+i*8:2688*8+(i+1)*8] = bytes(v&255 for v in s[i])
            for j in range(8):
                struct.pack_into("<H",mem[0],i*16+j*2,b[i][j]&mask)
                struct.pack_into("<H",mem[1],i*16+j*2,b[i][j]&mask)
        decap=phase=="mat_decap"
        acc_bank, acc_word = (0,4048) if decap else (1,2704)
        for i in range(8):
            for j in range(8): struct.pack_into("<H",mem[acc_bank],acc_word*8+i*16+j*2,c[i][j])
        for index, descriptor in ((1,12288 if decap else 0), (2,4096+2688), (3,acc_bank*8192+acc_word)):
            struct.pack_into("<Q",mem[0],(4032+index)*8,descriptor)
        emit("MATMUL",src0=1,src1=2,dst=3,mode=int(not decap),signal=int(decap))
        checks=[]
        for i in range(8):
            for j in range(8):
                product = sum((b[k][i]&mask)*s[k][j] for k in range(n)) if decap else sum(s[k][i]*(b[k][j]&mask) for k in range(n))
                checks.append([acc_bank,acc_word*8+i*16+j*2,(c[i][j]+(-product if decap else product))&mask,2])
        for i in range(n):
            for j in range(8):
                checks.append([0,2688*8+i*8+j,s[i][j]&255,1])
                checks.append([0,i*16+j*2,b[i][j]&mask,2])
                checks.append([1,i*16+j*2,b[i][j]&mask,2])
    if phase=="packed_hash":
        instructions=[0]
        bits=15 if n==640 else 16
        seed_a=bytes(range(16))
        salt=bytes((i*53+7)&255 for i in range({640:32,976:48,1344:64}[n]))
        key=bytes((i*19+3)&255 for i in range({640:16,976:24,1344:32}[n]))
        mem[0][4080*8:4080*8+16]=seed_a
        mem[1][2724*8:2724*8+len(salt)]=salt
        mem[1][2736*8:2736*8+len(key)]=key
        b=[(i*397+53)&((1<<bits)-1) for i in range(n*8)]
        bp=[(i*1009+71)&((1<<bits)-1) for i in range(n*8)]
        c=[(i*733+83)&((1<<bits)-1) for i in range(64)]
        for i,value in enumerate(b): struct.pack_into("<H",mem[0],i*2,value)
        for i,value in enumerate(bp): struct.pack_into("<H",mem[1],(i%n)*16+(i//n)*2,value)
        for i,value in enumerate(c): struct.pack_into("<H",mem[1],2688*8+i*2,value)
        outlen=len(key)
        hash_segments(emit,n,[(0,4080,16,False,False),(0,0,len(b)*bits//8,True,False)],1,2732,outlen)
        hash_segments(emit,n,[(1,0,len(bp)*bits//8,True,True),(1,2688,len(c)*bits//8,True,False),
                             (1,2724,len(salt),False,False),(1,2736,len(key),False,False)],1,2744,outlen)
        pkh=shake(seed_a+pack_matrix(b,bits)).digest(outlen)
        ss=shake(pack_matrix(bp,bits)+pack_matrix(c,bits)+salt+key).digest(outlen)
        checks=[[1,2732*8+i,value,1] for i,value in enumerate(pkh)]
        checks += [[1,2744*8+i,value,1] for i,value in enumerate(ss)]
    if phase in ("check_equal","check_last"):
        instructions=[0]
        keylen={640:16,976:24,1344:32}[n]
        accepted=bytes((i*71+3)&255 for i in range(keylen))
        regenerated=bytearray(accepted)
        if phase=="check_last": regenerated[-1]^=128
        rejected=bytes((i*37+91)&255 for i in range(keylen))
        for word,data in ((2744,accepted),(2748,rejected),(2752,regenerated)):
            mem[1][word*8:word*8+keylen]=data
        for index,descriptor in ((1,8192+2744),(2,8192+4096+2752),
                                 (3,8192+4096+2748),(4,4048)):
            struct.pack_into("<Q",mem[0],(4032+index)*8,descriptor)
        emit("CHECK",src0=1,src1=2)
        emit("SELECT",src0=1,src1=3,dst=4)
        expected=accepted if phase=="check_equal" else rejected
        checks=[[0,4048*8+i,value,1] for i,value in enumerate(expected)]
    write_memory_images(target,mem)
    write_words(target/"inst.bin", instructions+[0]*(512-len(instructions)),28,True)
    write_words(target/"uinst.bin", uw+[0]*(256-len(uw)),31,True)
    meta = dict(n=n, phase=phase, program_start=1, program_end=len(instructions)-1,
                checks=checks, instruction_count=len(instructions)-1,
                micro_words=len(uw), entries=entries,a_rows=a_rows)
    (target/"metadata.json").write_text(json.dumps(meta), encoding="ascii")
    return meta
