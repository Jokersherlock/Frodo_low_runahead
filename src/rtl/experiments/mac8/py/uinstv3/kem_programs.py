"""Complete salted FrodoKEM-SHAKE programs, with the requested ss comparison."""
import hashlib
import json
from pathlib import Path
import struct
from isa import OP,inst
from microcode import assemble
from memory_layout import REGIONS as R,validate
from phase_vectors import sampling_program,sample,write_words,write_memory_images
from hash_program import hash_segments,pack_matrix

DESCRIPTORS={0:("ss_regenerated",1),1:("B",0),2:("S",1),3:("E_Bprime",0),
             4:("V",0),5:("E_Bprime",1),6:("M",0),7:("M",1),8:("mu",0),
             9:("mu",1),10:("encoded_mu",0),11:("encoded_mu",1),
             12:("C_received",1),13:("seedA",0),14:("ss_received",0),15:("ss_reject",1)}


def build_program(n,algorithm):
    validate()
    words=[0]
    listing=[]
    def emit(name,**fields):
        listing.append(dict(pc=len(words),name=name,fields=fields))
        words.append(inst(name,**fields))
    keylen={640:16,976:24,1344:32}[n]
    seedlen=2*keylen
    packed_bytes=n*(15 if n==640 else 16)
    cbytes=120 if n==640 else 128
    def segment(name,size,matrix=False,transpose=False):
        r=R[name]
        return (r.bank,r.word,size,matrix,transpose)
    def digest(segments,dest,length=keylen):
        r=R[dest]
        hash_segments(emit,n,segments,r.bank,r.word,length)
    def pkh(bank):
        digest([segment("seedA",16),(bank,0,packed_bytes,True,False)],"pkh")
    def derive():
        digest([segment("pkh",keylen),segment("mu",keylen),segment("salt",seedlen)],"seedSE",seedlen)
        emit("SQUEEZE",addr=R["k"].word,length=keylen//2,ram_index=1,mode=2,sample=0)
    def ciphertext_digest(cname,keyname,dest):
        digest([segment("E_Bprime",packed_bytes,True,True),segment(cname,cbytes,True),
                segment("salt",seedlen),segment(keyname,keylen)],dest)
    def regenerate():
        sampling_program(emit,n,seed_word=R["seedSE"].word,encap=True)
        emit("MATMUL",src0=1,src1=2,dst=4,mode=1)
        emit("ENCDEC",src0=9,dst=10)
        emit("MATADD",src0=11,dst=4)
        emit("AMATMUL",src0=13,src1=2,dst=3,mode=1)
    if algorithm=="keygen":
        # The future ss scratch holds seedA while RAM0 stores both S and B.
        digest([segment("z",16)],"ss_regenerated",16)
        sampling_program(emit,n,seed_word=R["seedSE"].word,e_bank=0)
        emit("AMATMUL",src0=0,src1=2,dst=1)
        emit("MOV",src0=0,dst=13,length=2)
        pkh(0)
    elif algorithm=="encap":
        pkh(0)
        derive()
        regenerate()
        ciphertext_digest("V","k","ss_received")
    elif algorithm=="decap":
        emit("MOV",src0=12,dst=6,length=16)
        emit("MATMUL",src0=5,src1=2,dst=6,signal=1)
        emit("ENCDEC",src0=7,dst=8,mode=1)
        derive()
        ciphertext_digest("C_received","k","ss_received")
        ciphertext_digest("C_received","fallback","ss_reject")
        regenerate()
        ciphertext_digest("V","k","ss_regenerated")
        emit("CHECK",src0=14,src1=0)
        # The dead M region is the final key output, on the other RAM bank.
        emit("SELECT",src0=14,src1=15,dst=6)
    else: raise ValueError(algorithm)
    assert len(words)<=512
    return words,listing


def generate_case(target,n,phase,a_rows=2,case_index=0):
    target=Path(target)
    target.mkdir(parents=True,exist_ok=True)
    algorithm="decap" if phase.startswith("decap") else phase
    invalid=phase=="decap_invalid"
    words,listing=build_program(n,algorithm)
    uw,entries=assemble()
    mem=[bytearray(32768),bytearray(24576)]
    for index,(name,port) in DESCRIPTORS.items():
        struct.pack_into("<Q",mem[0],(4032+index)*8,R[name].descriptor(port))
    for name,entry in entries.items(): struct.pack_into("<Q",mem[1],(3056+OP[name])*8,entry)
    keylen={640:16,976:24,1344:32}[n]
    bits={640:2,976:3,1344:4}[n]
    d=15 if n==640 else 16
    mask=(1<<d)-1
    shake=hashlib.shake_128 if n==640 else hashlib.shake_256
    seed0=bytes((i*7+19)&255 for i in range(2*keylen))
    z=bytes((i*11+31)&255 for i in range(16))
    fallback=bytes((i*13+41)&255 for i in range(keylen))
    mu=bytes((i*17+53)&255 for i in range(keylen))
    salt=bytes((i*23+67)&255 for i in range(2*keylen))
    if case_index:
        def vector(label,size):
            return hashlib.shake_256(f"v3:{n}:{case_index}:{label}".encode("ascii")).digest(size)
        seed0=vector("seedSE",2*keylen)
        z=vector("z",16)
        fallback=vector("fallback",keylen)
        mu=vector("mu",keylen)
        salt=vector("salt",2*keylen)
    seed_a=shake(z).digest(16)
    a=[struct.unpack(f"<{n}H",hashlib.shake_128(struct.pack("<H",i)+seed_a).digest(2*n)) for i in range(a_rows)]
    kg=sample(shake(b"\x5f"+seed0).digest(32*n),n)
    s=[kg[j*n+i] for i in range(n) for j in range(8)]
    # Keep untouched partial-A E tails in their original 16-bit representation.
    b=[x&65535 for x in kg[8*n:]]
    for i in range(a_rows):
        for j in range(8): b[i*8+j]=(b[i*8+j]+sum(a[i][k]*s[k*8+j] for k in range(n)))&mask
    pkh=shake(seed_a+pack_matrix(b,d)).digest(keylen)
    seed_k=shake(pkh+mu+salt).digest(3*keylen)
    seed_se,key=seed_k[:2*keylen],seed_k[2*keylen:]
    noise=sample(shake(b"\x96"+seed_se).digest(32*n+128),n)
    sp=noise[:8*n]
    ep=noise[8*n:16*n]
    epp=noise[16*n:]
    bp=[(ep[i*n+j]+sum(sp[i*n+k]*a[k][j] for k in range(a_rows)))&mask for i in range(8) for j in range(n)]
    encoded=[((int.from_bytes(mu,"little")>>(i*bits))&((1<<bits)-1))<<(d-bits) for i in range(64)]
    c=[(epp[i*8+j]+sum(sp[i*n+k]*b[k*8+j] for k in range(n))+encoded[i*8+j])&mask for i in range(8) for j in range(8)]
    received=bp.copy()
    received_c=c.copy()
    if invalid:
        if case_index%3==2: received_c[-1]^=1
        else: received[0 if case_index%3==0 else -1]^=1
    ct=pack_matrix(received,d)+pack_matrix(received_c,d)+salt
    accepted_ss=shake(ct+key).digest(keylen)
    rejected_ss=shake(ct+fallback).digest(keylen)
    regenerated_ss=shake(pack_matrix(bp,d)+pack_matrix(c,d)+salt+key).digest(keylen)
    checks=[]
    def put_bytes(name,value):
        r=R[name]
        mem[r.bank][r.word*8:r.word*8+len(value)]=value
    def put_coeffs(name,values,width=2,transpose=False):
        r=R[name]
        for i,value in enumerate(values):
            offset=(i%n)*8+i//n if transpose else i
            struct.pack_into("<H" if width==2 else "B",mem[r.bank],r.word*8+offset*width,value&((1<<(8*width))-1))
    def check_bytes(name,value):
        r=R[name]
        checks.extend([r.bank,r.word*8+i,v,1] for i,v in enumerate(value))
    def check_coeffs(name,values,width=2,transpose=False):
        r=R[name]
        for i,value in enumerate(values):
            offset=(i%n)*8+i//n if transpose else i
            checks.append([r.bank,r.word*8+offset*width,value&((1<<(8*width))-1),width])
    put_bytes("fallback",fallback)
    put_bytes("salt",salt)
    if algorithm=="keygen":
        put_bytes("z",z)
        put_bytes("seedSE",seed0)
        check_bytes("seedA",seed_a)
        check_coeffs("S",s,width=1)
        check_coeffs("B",b)
        check_bytes("pkh",pkh)
    else:
        put_bytes("seedA",seed_a)
        put_coeffs("B",b)
        if algorithm=="encap": put_bytes("mu",mu)
        else:
            put_bytes("pkh",pkh)
            put_coeffs("S",s,width=1)
            put_coeffs("E_Bprime",received,transpose=True)
            put_coeffs("C_received",received_c)
            recovered=[(received_c[i*8+j]-sum(received[i*n+k]*s[k*8+j] for k in range(n)))&mask for i in range(8) for j in range(8)]
            decoded=sum((((v+(1<<(d-bits-1)))>>(d-bits))&((1<<bits)-1))<<(i*bits) for i,v in enumerate(recovered)).to_bytes(keylen,"little")
            assert decoded==mu, "partial-A oracle decryption failed"
        check_bytes("mu",mu)
        check_coeffs("B",b)
        check_coeffs("S",sp,width=1,transpose=True)
        check_coeffs("E_Bprime",bp,transpose=True)
        check_coeffs("V",c)
        check_coeffs("encoded_mu",encoded)
        check_bytes("seedSE",seed_se)
        check_bytes("k",key)
        check_bytes("pkh",pkh)
        check_bytes("ss_received",accepted_ss)
        if algorithm=="decap":
            check_coeffs("C_received",received_c)
            check_bytes("ss_reject",rejected_ss)
            check_bytes("ss_regenerated",regenerated_ss)
            check_bytes("M",rejected_ss if invalid else accepted_ss)
    write_memory_images(target,mem)
    write_words(target/"inst.bin",words+[0]*(512-len(words)),28,True)
    write_words(target/"uinst.bin",uw+[0]*(256-len(uw)),32,True)
    meta=dict(n=n,phase=phase,program_start=1,program_end=len(words)-1,checks=checks,
              instruction_count=len(words)-1,micro_words=len(uw),entries=entries,listing=listing,
              a_rows=a_rows,case_index=case_index,
              mode={"keygen":1,"encap":2,"decap":3}[algorithm])
    (target/"metadata.json").write_text(json.dumps(meta),encoding="ascii")
    return meta
