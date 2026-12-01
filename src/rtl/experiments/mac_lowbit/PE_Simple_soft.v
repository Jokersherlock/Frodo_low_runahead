module PE_Simple #(
    parameter SHARE_ADDER = 1
)(
    input wire clk,
    input wire rstn,
    input wire [7:0] a,
    input wire [15:0] b,
    input wire [15:0] c,
    output wire [15:0] result,
    output wire done,
    input wire en,
    input wire [1:0] level
);
    PE_Lowbit_Shared #(.SHARE_ADDER(SHARE_ADDER)) u_soft (
        .clk(clk), .rstn(rstn), .a(a), .b(b), .c(c),
        .result(result), .done(done), .en(en), .level(level)
    );
endmodule
