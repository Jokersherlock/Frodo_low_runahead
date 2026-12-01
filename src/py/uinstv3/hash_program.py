"""SHAKE byte streams over existing RAM, including canonical matrix packing."""


def raw_bytes(outputs, phase):
    count=0
    while outputs:
        if phase: outputs-=1
        phase=(phase+1)&15
        count+=1
    return count,phase


def hash_segments(emit,n,segments,output_bank,output_word,output_bytes):
    """Segments: (bank, word, canonical byte count, matrix, transpose)."""
    rate=168 if n==640 else 136
    buffered=0
    first_message=True
    for bank,word,size,matrix,transpose in segments:
        phase=0
        first_segment=True
        remaining=size
        while remaining:
            # Once the pointer is initialized, a micro-loop handles full blocks.
            if not first_segment and buffered==0 and remaining>=rate:
                blocks=min(255,remaining//rate)
                emit("ABSORB_STRM",addr=0,loop=blocks,ram_index=bank,
                     flag15to8=int(matrix),mode=int(transpose))
                if matrix and n==640:
                    for _ in range(blocks): _,phase=raw_bytes(rate,phase)
                remaining-=blocks*rate
                continue
            take=min(remaining,rate-buffered)
            raw,phase=raw_bytes(take,phase) if matrix and n==640 else (take,phase)
            emit("ABSORB" if first_segment else "ABSORB_CONT",addr=word,
                 length=raw,ram_index=bank,flag15to8=int(matrix),
                 mode=int(transpose),ram_reset=int(first_message))
            first_segment=False
            first_message=False
            remaining-=take
            buffered+=take
            if buffered==rate:
                emit("HASH_RND",length=rate,mode=0,hash_lev=int(n!=640))
                buffered=0
        if matrix and n==640: assert phase==0, "matrix must contain whole 8-coefficient packing groups"
    emit("HASH_RND",length=buffered,mode=0,hash_lev=int(n!=640))
    emit("SQUEEZE",addr=output_word,length=output_bytes//2,
         ram_index=output_bank,mode=2,sample=0)


def pack_matrix(values,bits):
    accumulator=0
    pending=0
    output=bytearray()
    for value in values:
        accumulator=(accumulator<<bits)|(value&((1<<bits)-1))
        pending+=bits
        while pending>=8:
            pending-=8
            output.append((accumulator>>pending)&255)
        accumulator &= (1<<pending)-1
    assert pending==0
    return bytes(output)
