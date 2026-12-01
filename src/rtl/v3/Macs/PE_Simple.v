module PE_Simple #(
    parameter USE_DSP = 0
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
    generate
        if (USE_DSP != 0) begin : dsp
            PE_DSP u_pe (
                .clk(clk), .rstn(rstn), .a(a), .b(b), .c(c),
                .result(result), .done(done), .en(en), .level(level)
            );
        end else begin : soft_mac
            PE_Lowbit_Shared #(.SHARE_ADDER(1)) u_pe (
                .clk(clk), .rstn(rstn), .a(a), .b(b), .c(c),
                .result(result), .done(done), .en(en), .level(level)
            );
        end
    endgenerate
endmodule
