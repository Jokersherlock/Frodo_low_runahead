// Vivado distributed RAM: synchronous write, asynchronous second read port.
`define FRODO_DRAM(N) \
module DRAM``N(input wire clk, input wire we, input wire [3:0] a, \
    input wire [N-1:0] d, input wire [3:0] dpra, output wire [N-1:0] dpo); \
    (* ram_style = "distributed" *) reg [N-1:0] mem [0:15]; \
    integer i; \
    initial for (i=0; i<16; i=i+1) mem[i] = {N{1'b0}}; \
    always @(posedge clk) if (we) mem[a] <= d; \
    assign dpo = mem[dpra]; \
endmodule

`FRODO_DRAM(1)
`FRODO_DRAM(2)
`FRODO_DRAM(3)
`FRODO_DRAM(4)
`FRODO_DRAM(5)
`FRODO_DRAM(6)
`FRODO_DRAM(7)
`FRODO_DRAM(8)
`undef FRODO_DRAM
