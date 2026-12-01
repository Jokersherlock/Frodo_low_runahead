from isa import micro as u


def programs():
    # Two ROM pipeline stages execute after every branch/WAIT request.
    wait = [u(EX_EN=1, STALL=1), 0, 0, 0]
    def coefficient(loop):
        code=[]
        for product in range(8):
            code.append(u(MACS_EN=1,A_INDEX=product&1,DOUT_EN=product&1,
                          ADDR_ADD=(2 if product in (1,3,5) else 0) | (4 if product!=6 else 0),
                          UPC_UP=loop if product==6 else 0))
        return code+[u(ADDR_ADD=6)]
    amat = [u(ADDR_CLR=15), u(UPC_ST=4), u(ADDR_CLR=1, RAM_RESET=1),
            0,0,u(ROW_OP=1),u(ADDR_CLR=4),u(ADDR_CLR=4),u(ADDR_CLR=4),u(ROW_OP=2,ADDR_CLR=4),0,
            u(DI_VALID=1,A_INDEX=2,ADDR_ADD=1), u(DI_VALID=1,A_INDEX=3,ADDR_ADD=1)]
    # Address and byte-mask pipeline is two clocks ahead of the input stream.
    amat += [u(DI_VALID=1,ADDR_ADD=int(i<14)) for i in range(16)]
    amat += [*wait, u(UPC_ST=5), u(UPC_ST=6,ADDR_ADD=6), *coefficient(6),
             u(EX_EN=1,STALL=1,A_INDEX=1), 0, 0, 0, u(UPC_UP=5), 0, 0,
             u(UPC_ST=7,ADDR_ADD=6), *coefficient(7),u(ROW_OP=3,MEM_WEN=1,ADDR_ADD=8),
             u(ROW_OP=3,MEM_WEN=1,ROW_END=1),u(UPC_UP=4), 0, 0, u(DONE=1)]
    mat = [u(ADDR_CLR=15),u(UPC_ST=5),u(ADDR_CLR=1),0,0,
           u(ROW_OP=1),u(ADDR_CLR=4),u(ADDR_CLR=4),u(ADDR_CLR=4),
           u(ROW_OP=2,ADDR_CLR=4),u(PREFETCH_R0=1),u(UPC_ST=4,ADDR_ADD=6,PREFETCH_R0=1)]
    for product in range(8):
        mat += [u(MACS_EN=1,A_INDEX=product&1,
                  ADDR_ADD=2 if product in (1,3,5) else 0,
                  PREFETCH_R0=int(product!=5),UPC_UP=4 if product==6 else 0)]
    mat += [u(ADDR_ADD=2,PREFETCH_R0=1),
            u(ROW_OP=3,MEM_WEN=1,ADDR_ADD=8),
            u(ROW_OP=3,MEM_WEN=1,ROW_END=1),u(UPC_UP=5),0,0,u(DONE=1)]
    return {
        "ABSORB_BYTE": [u(DI_VALID=1), u(DONE=1)],
        "ABSORB": [u(UPC_ST=4, ADDR_CLR=1), u(UPC_UP=4, ADDR_ADD=1),
                   0, u(DI_VALID=1), u(DONE=1)],
        "ABSORB_CONT": [u(UPC_ST=4), u(UPC_UP=4,ADDR_ADD=1),
                        0,u(DI_VALID=1),u(DONE=1)],
        "ABSORB_STRM": [u(UPC_ST=4),u(UPC_ST=5),
                        u(UPC_UP=5,ADDR_ADD=1),0,u(DI_VALID=1),0,0,0,
                        *wait,u(UPC_UP=4),0,0,u(DONE=1)],
        "HASH_RND": wait + [u(DONE=1)],
        "SQUEEZE": [u(UPC_ST=4, ADDR_CLR=8),
                    u(UPC_UP=4, ADDR_ADD=8, DOUT_EN=1, MEM_WEN=1),
                    0, 0, u(DONE=1)],
        "SQUEEZE_STRM": [u(UPC_ST=4, ADDR_CLR=8), u(UPC_ST=5),
                         u(ADDR_ADD=8, DOUT_EN=1, MEM_WEN=1), u(UPC_UP=5),
                         u(ADDR_ADD=8, DOUT_EN=1, MEM_WEN=1), 0,
                         *wait, u(UPC_UP=4), 0, 0, u(DONE=1)],
        "AMATMUL": amat,
        "MATMUL": mat,
        "ENCDEC": [u(ADDR_CLR=9), u(UPC_ST=4), u(UPC_ST=5), 0, 0,
                   u(LOAD_EN=1,ADDR_ADD=1,UPC_UP=5), 0, 0,
                   u(UPC_ST=6), 0, 0,
                   u(CONSUME_EN=1,MEM_WEN=1,ADDR_ADD=8,UPC_UP=6), 0, 0,
                   u(UPC_UP=4), 0, 0, u(DONE=1)],
        "MATADD": [u(ADDR_CLR=13), u(UPC_ST=4), 0, 0,
                   u(MACS_EN=1), 0,
                   u(MEM_WEN=1,ADDR_ADD=13,UPC_UP=4), 0, 0, u(DONE=1)],
        "MOV": [u(ADDR_CLR=9), u(UPC_ST=4), 0, 0,
                u(MEM_WEN=1,ADDR_ADD=9,UPC_UP=4), 0, 0, u(DONE=1)],
        "CHECK": [u(ADDR_CLR=3,CMP_CLEAR=1),u(UPC_ST=4),0,0,
                  u(CMP_ACCUM=1,ADDR_ADD=3,UPC_UP=4),0,0,u(DONE=1)],
        "SELECT": [u(ADDR_CLR=11),u(UPC_ST=4),0,0,
                   u(MEM_WEN=1,ADDR_ADD=11,UPC_UP=4),0,0,u(DONE=1)],
    }


def assemble():
    words, entries = [0], {}
    for name, code in programs().items():
        entries[name] = len(words)
        words.extend(code)
    if len(words) > 256:
        raise ValueError("micro-ROM overflow")
    return words, entries
