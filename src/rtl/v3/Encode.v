//`include "global_define.v"
module Encode (
    input              clk,           
    input              rstn,         
    input              load_en,       // 模式一：载入 16bit 数据
    input              consume_en,    // 模式二：消费并输出 16bit 数据
    input              clr,    
    input       [1:0]  level,          // 11→640(2bit)，10→976(3bit)，01→1344(4bit)
    input       [15:0] data_in,       // 从 RAM 读回的 16bit
    output reg  [15:0] dout16         // 并行输出 16bit
);

    (* shreg_extract="no" *) reg [63:0] shift_reg;
    reg [1:0] bia;
    always @(posedge clk or negedge rstn) begin
        if (!rstn) bia<=0;
        else if (clr) bia<=0;
        else if (load_en) begin
            if ((level==`FRODO_640 && bia==1) || (level==`FRODO_976 && bia==2)) bia<=0;
            else bia<=bia+1'b1;
        end
    end
    always @(posedge clk or negedge rstn) begin
        if (!rstn) shift_reg<=0;
        else if (load_en) shift_reg[bia*16+:16]<=data_in;
        else if (consume_en) case (level)
            `FRODO_640: shift_reg<=shift_reg>>2;
            `FRODO_976: shift_reg<=shift_reg>>3;
            `FRODO_1344: shift_reg<=shift_reg>>4;
        endcase
    end
    reg [15:0] symbol;
    always @(*) begin
        case (level)
            `FRODO_640: symbol={1'b0,shift_reg[1:0],13'd0};
            `FRODO_976: symbol={shift_reg[2:0],13'd0};
            `FRODO_1344: symbol={shift_reg[3:0],12'd0};
            default: symbol=0;
        endcase
    end
    always @(posedge clk or negedge rstn) begin
        if (!rstn) dout16<=0;
        else dout16<=symbol;
    end

endmodule
