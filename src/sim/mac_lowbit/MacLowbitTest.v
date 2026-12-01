module MacLowbitTest(
    input wire clk,
    input wire rstn,
    input wire [7:0] a,
    input wire [15:0] b,
    input wire [15:0] c,
    input wire en,
    input wire [1:0] level,
    output wire [15:0] result_shared,
    output wire [15:0] result_separate,
    output wire [15:0] result_dsp,
    output wire done_shared,
    output wire done_separate,
    output wire done_dsp
);
    PE_Lowbit_Shared #(.SHARE_ADDER(1)) u_shared (
        .clk(clk), .rstn(rstn), .a(a), .b(b), .c(c), .en(en), .level(level),
        .result(result_shared), .done(done_shared)
    );
    PE_Lowbit_Shared #(.SHARE_ADDER(0)) u_separate (
        .clk(clk), .rstn(rstn), .a(a), .b(b), .c(c), .en(en), .level(level),
        .result(result_separate), .done(done_separate)
    );
    PE_Simple u_dsp (
        .clk(clk), .rstn(rstn), .a(a), .b(b), .c(c), .en(en), .level(level),
        .result(result_dsp), .done(done_dsp)
    );
endmodule
