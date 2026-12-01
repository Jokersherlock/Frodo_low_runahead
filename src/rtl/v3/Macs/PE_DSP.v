module PE_DSP (
    input wire clk,
    input wire rstn,
    input wire [7:0] a,
    input wire [15:0] b,
    input wire [15:0] c,
    output reg [15:0] result,
    output reg done,
    input wire en,
    input wire [1:0] level
);
    reg state;
    wire signed [7:0] signed_a = a;
    wire signed [16:0] unsigned_b = {1'b0,b};
    (* use_dsp="yes" *) reg [15:0] product;

    // Keep the selected baseline's two-clock interface and DSP inference.
    always @(posedge clk) if (en && !state) product <= signed_a * unsigned_b;

    always @(posedge clk or negedge rstn) begin
        if (!rstn) begin
            result <= 0;
            state <= 0;
            done <= 0;
        end else begin
            done <= 0;
            if (state) begin
                result <= (product + c) & (level == `FRODO_640 ? 16'h7fff : 16'hffff);
                state <= 0;
                done <= 1;
            end else if (en) state <= 1;
        end
    end
endmodule
