`ifndef FRODO_V3_DEFINES
`define FRODO_V3_DEFINES
`define INST_WIDTH 28
`define UINST_WIDTH 32
`define UINST_ADDR_WIDTH 9
`define INST_ADDR_WIDTH 9
`define FRODO_640 2'b01
`define FRODO_976 2'b10
`define FRODO_1344 2'b11
`define KEYGEN 2'b01
`define ENCAP 2'b10
`define DECAP 2'b11
`define ENCDEC 4'h1
`define MATMUL 4'h2
`define MOV 4'h3
`define AMATMUL 4'h4
`define MATADD 4'h5
`define CHECK 4'h6
`define SELECT 4'h7
`define ABSORB 4'h8
`define SQUEEZE 4'h9
`define HASH_RND 4'ha
`define ABSORB_STRM 4'hb
`define SQUEEZE_STRM 4'hc
`define ABSORB_BYTE 4'hd
`define ABSORB_CONT 4'he
`define B_STREAM 4'hf
`endif
