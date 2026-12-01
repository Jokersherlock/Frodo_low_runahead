"""v3 encoding. Offsets count from the least significant bit."""
OP = dict(ENCDEC=1, MATMUL=2, MOV=3, AMATMUL=4, MATADD=5, CHECK=6, SELECT=7,
          ABSORB=8, SQUEEZE=9, HASH_RND=10, ABSORB_STRM=11,
          SQUEEZE_STRM=12, ABSORB_BYTE=13, ABSORB_CONT=14, B_STREAM=15)
MICRO = dict(DONE=(0,1), UPC_ST=(1,3), UPC_UP=(4,3), ADDR_CLR=(7,4),
             ADDR_ADD=(11,4), MACS_EN=(15,1), DI_VALID=(16,1), EX_EN=(17,1),
             RAM_RESET=(18,1), DOUT_EN=(19,1), STALL=(20,1), MEM_WEN=(21,1),
             A_INDEX=(22,2), LOAD_EN=(24,1), CONSUME_EN=(25,1),
             CMP_CLEAR=(26,1), CMP_ACCUM=(27,1),ROW_OP=(28,2),PREFETCH_R0=(30,1),
             STREAM_GET=(31,1))


def pack(fields, values):
    word = 0
    for name, value in values.items():
        shift, width = fields[name]
        if not isinstance(value, int) or not 0 <= value < 1 << width:
            raise ValueError(f"{name}={value} does not fit {width} bits")
        word |= value << shift
    return word


def micro(**fields):
    return pack(MICRO, fields)


def inst(name, **v):
    fields = dict(opcode=(2,4))
    v = dict(v, opcode=OP[name])
    if name == "B_STREAM":
        fields.update(src1=(20,4), dst=(16,4), count=(8,8), blocks=(7,1), mode=(6,1))
    elif name in ("ABSORB", "ABSORB_CONT", "SQUEEZE", "ABSORB_STRM", "SQUEEZE_STRM"):
        length = v.pop("length", v.pop("loop", 0))
        if not 1 <= length <= 255:
            raise ValueError("stream length must be 1..255")
        fields.update(addr=(16,12), low=(10,6), high=(0,2), ram_index=(9,1))
        v.update(low=length & 63, high=length >> 6)
        if name.startswith("ABSORB"):
            fields.update(flag15to8=(8,1), mode=(7,1), ram_reset=(6,1))
        else:
            fields.update(mode=(7,2), sample=(6,1))
    elif name == "HASH_RND":
        fields.update(length=(10,8), mode=(6,1), hash_lev=(8,1))
    elif name == "ABSORB_BYTE":
        fields.update(byte=(20,8),ram_reset=(6,1))
    else:
        fields.update(src0=(24,4), src1=(20,4), dst=(16,4), mode=(6,1), signal=(7,1))
        if name == "MOV":
            fields.update(length=(10,6))
            if not 1 <= v.get("length", 0) <= 16:
                raise ValueError("MOV is limited to 1..16 64-bit words")
    return pack(fields, v)
