(* use_dsp = "no" *)
module PE_Lowbit_Shared #(
    parameter SHARE_ADDER = 1
)(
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
    reg [15:0] product;
    reg negative;

    // Frodo's largest sample is +/-12; four magnitude bits cover +/-15.
    wire [3:0] magnitude = a[7] ? (4'd0 - a[3:0]) : a[3:0];
    wire [15:0] partial0 = b & {16{magnitude[0]}};
    wire [15:0] partial1 = {b[14:0] & {15{magnitude[1]}}, 1'b0};
    wire [13:0] partial2 = b[13:0] & {14{magnitude[2]}};
    wire [12:0] partial3 = b[12:0] & {13{magnitude[3]}};

    // The first multiplier row becomes c +/- product on the second clock.
    wire add_phase = SHARE_ADDER != 0 && state;
    wire [15:0] row0_left = add_phase ? c : partial0;
    wire [15:0] row0_right = add_phase ? (product ^ {16{negative}}) : partial1;
    wire row0_carry = add_phase && negative;
    wire [15:0] row0_sum = row0_left + row0_right + {15'd0, row0_carry};
    // Sum the upper partial products in parallel with the shared first row.
    wire [13:0] upper_pair = partial2 + {partial3, 1'b0};
    wire [13:0] upper_sum = row0_sum[15:2] + upper_pair;
    wire [15:0] magnitude_product = {upper_sum, row0_sum[1:0]};

    wire [15:0] final_sum;
    generate
        if (SHARE_ADDER != 0) begin : shared
            assign final_sum = row0_sum;
        end else begin : separate
            assign final_sum = c + (product ^ {16{negative}}) + {15'd0, negative};
        end
    endgenerate

    always @(posedge clk) begin
        if (en && !state) begin
            product <= magnitude_product;
            negative <= a[7];
        end
    end

    always @(posedge clk or negedge rstn) begin
        if (!rstn) begin
            state <= 0;
            done <= 0;
            result <= 0;
        end else begin
            done <= 0;
            if (state) begin
                result <= final_sum & (level == 2'b01 ? 16'h7fff : 16'hffff);
                state <= 0;
                done <= 1;
            end else if (en) begin
                state <= 1;
            end
        end
    end

`ifndef SYNTHESIS
    always @(posedge clk) begin
        if (rstn && en && !state) begin
            assert ($signed(a) >= -15 && $signed(a) <= 15)
                else $error("PE_Lowbit_Shared requires a in [-15,15]");
        end
    end
`endif
endmodule
