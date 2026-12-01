module MacsBench(
    input wire clk,
    input wire rstn,
    input wire [31:0] a,
    input wire [63:0] b,
    input wire [63:0] c,
    input wire mode,
    input wire signal,
    input wire en,
    input wire [1:0] level,
    output wire [63:0] result,
    output wire done
);
    // Fixed boundary registers make every measured MAC path fully internal.
    (* DONT_TOUCH = "yes" *) reg [31:0] a_q;
    (* DONT_TOUCH = "yes" *) reg [63:0] b_q, c_q;
    (* DONT_TOUCH = "yes" *) reg mode_q, signal_q, en_q;
    (* DONT_TOUCH = "yes" *) reg [1:0] level_q;
    (* DONT_TOUCH = "yes" *) reg [63:0] result_q;
    (* DONT_TOUCH = "yes" *) reg done_q;
    wire [63:0] mac_result;
    wire mac_done;

    always @(posedge clk) begin
        a_q <= a;
        b_q <= b;
        c_q <= c;
        mode_q <= mode;
        signal_q <= signal;
        en_q <= en;
        level_q <= level;
        result_q <= mac_result;
        done_q <= mac_done;
    end

    assign result = result_q;
    assign done = done_q;

    Macs u_mac(
        .clk(clk), .rstn(rstn),
        .a_0(a_q[7:0]), .a_1(a_q[15:8]), .a_2(a_q[23:16]), .a_3(a_q[31:24]),
        .b_0(b_q[15:0]), .b_1(b_q[31:16]), .b_2(b_q[47:32]), .b_3(b_q[63:48]),
        .c_0(c_q[15:0]), .c_1(c_q[31:16]), .c_2(c_q[47:32]), .c_3(c_q[63:48]),
        .mode(mode_q), .signal(signal_q), .en(en_q), .level(level_q),
        .result(mac_result), .done(mac_done)
    );
endmodule
