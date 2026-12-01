module Macs8 #(
    parameter USE_DSP = 0
)(
    input wire clk, rstn,
    input wire [7:0] a_0, a_1, a_2, a_3,
    input wire [15:0] b_0, b_1, b_2, b_3,
    input wire [15:0] c_0, c_1, c_2, c_3,
    input wire mode, signal, en, half,
    input wire [1:0] level,
    output wire [63:0] result,
    output wire commit, commit_half
);
    wire [63:0] result_low, result_high;
    wire done_low, done_high;
    Macs #(.USE_DSP(USE_DSP)) low_group (
        .clk(clk), .rstn(rstn), .a_0(a_0), .a_1(a_1), .a_2(a_2), .a_3(a_3),
        .b_0(b_0), .b_1(b_1), .b_2(b_2), .b_3(b_3),
        .c_0(c_0), .c_1(c_1), .c_2(c_2), .c_3(c_3),
        .mode(mode), .signal(signal), .en(en && !half), .level(level),
        .result(result_low), .done(done_low)
    );
    Macs #(.USE_DSP(USE_DSP)) high_group (
        .clk(clk), .rstn(rstn), .a_0(a_0), .a_1(a_1), .a_2(a_2), .a_3(a_3),
        .b_0(b_0), .b_1(b_1), .b_2(b_2), .b_3(b_3),
        .c_0(c_0), .c_1(c_1), .c_2(c_2), .c_3(c_3),
        .mode(mode), .signal(signal), .en(en && half), .level(level),
        .result(result_high), .done(done_high)
    );
    assign result = done_high ? result_high : result_low;
    assign commit = done_low || done_high;
    assign commit_half = done_high;
`ifndef SYNTHESIS
    always @(posedge clk) if (rstn)
        assert (!(done_low && done_high)) else $fatal(1,"Eight-lane commit collision");
`endif
endmodule
