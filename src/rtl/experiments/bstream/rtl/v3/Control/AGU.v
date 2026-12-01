module AGU (
    input wire clk, rstn,
    input wire [1:0] level,
    input wire [3:0] opcode,
    input wire matrix_mode,
    input wire [1:0] row_op,
    input wire [16:0] addr_start_0, addr_start_1, addr_start_2, addr_start_3,
    input wire [1:0] R0_mode,
    input wire [2:0] R3_mode,
    input wire R1_mode, R2_mode,
    input wire [3:0] addr_clr, addr_add,
    output reg [16:0] addr_0, addr_1, addr_3,
    output wire [16:0] addr_2,
    output wire amat_short_half
);
    wire [10:0] last = level == `FRODO_640 ? 11'd639 :
                       level == `FRODO_976 ? 11'd975 : 11'd1343;
    reg [11:0] stream_count0;
    reg [11:0] count3;
    reg [11:0] read_count1;
    wire mat = opcode == `MATMUL;
    wire amat = opcode == `AMATMUL;
    wire matrix = mat || amat;
    wire stream_mat = opcode==`B_STREAM && matrix_mode;
    reg [14:0] stream_read;
    reg [3:0] stream_write;
    wire [11:0] stream_s_word = addr_start_1[14:3]+{1'b0,stream_read[14:4]};
    wire [11:0] stream_v_read = addr_start_3[14:3]+{8'd0,stream_read[2:0],stream_read[3]};
    always @(posedge clk or negedge rstn) begin
        if (!rstn) begin stream_read<=0; stream_write<=0; end
        else begin
            if (addr_clr[1]) stream_read<=0;
            else if (stream_mat && addr_add[1]) stream_read<=stream_read+1'b1;
            if (addr_clr[3]) stream_write<=0;
            else if (stream_mat && addr_add[3]) stream_write<=stream_write+1'b1;
        end
    end
    wire clear0 = addr_clr[0] && !(mat && !matrix_mode && !addr_clr[3]);
    wire [11:0] count0 = mat && !matrix_mode ? {1'b0,read_count1[11:1]} : stream_count0;
    wire [11:0] count1 = read_count1;
    wire [11:0] read_word = addr_start_3[14:3]+read_count1;
    assign amat_short_half=read_count1[0];
    assign addr_2 = stream_mat ? {addr_start_3[16],1'b1,stream_v_read,3'b0} :
                    amat && matrix_mode ? {addr_start_3[16],1'b1,read_word,3'b0} :
                    matrix && addr_clr[2] ? (addr_3 | 17'd8) : addr_3;
    always @(posedge clk or negedge rstn) begin
        if (!rstn) read_count1<=0;
        else if (addr_clr[1]) read_count1<=0;
        else if (matrix && addr_add[1])
            read_count1<=read_count1=={last,1'b1} ? 12'd0 : read_count1+1'b1;
    end

    always @(posedge clk or negedge rstn) begin
        if (!rstn) begin addr_0<=0; stream_count0<=0; end
        else if (clear0) begin
            addr_0 <= addr_start_0;
            stream_count0 <= 0;
        end else if (addr_add[0]) begin
            if (mat) begin
                if (matrix_mode) begin
                    if (count0[11:1]==last && count0[0]) begin
                        addr_0<=addr_start_0;
                        stream_count0<=0;
                    end else begin
                        addr_0[14:3]<=addr_0[14:3]+1'b1;
                        stream_count0<=stream_count0+1'b1;
                    end
                end else begin
                    if (count0=={1'b0,last}) begin
                        addr_0[14:4]<=addr_start_0[14:4];
                        addr_0[3:0]<=addr_0[3:0]+4'd2;
                    end else addr_0[14:4]<=addr_0[14:4]+1'b1;
                end
            end else case (R0_mode)
                0: addr_0[14:3] <= addr_0[14:3]+1'b1;
                1: addr_0[14:1] <= addr_0[14:1]+1'b1;
                2: addr_0[14:0] <= addr_0[14:0]+1'b1;
                3: begin
                    if (!addr_0[0]) addr_0[0]<=1'b1;
                    else if (count0=={1'b0,last}) begin
                        addr_0[14:4]<=addr_start_0[14:4];
                        addr_0[3:0]<=addr_0[3:0]+1'b1; stream_count0<=0;
                    end else begin
                        addr_0[0]<=1'b0; addr_0[14:4]<=addr_0[14:4]+1'b1; stream_count0<=stream_count0+1'b1;
                    end
                end
            endcase
        end
    end

    always @(posedge clk or negedge rstn) begin
        if (!rstn) addr_1<=0;
        else if (stream_mat) addr_1<={addr_start_1[16:15],stream_s_word,stream_read[2:0]};
        else if (addr_clr[1]) addr_1<=addr_start_1;
        else if (addr_add[1]) begin
            if (opcode==`CHECK || opcode==`SELECT) addr_1[14:3]<=addr_1[14:3]+1'b1;
            else if (matrix) begin
                // Fetch the next 64-bit S word while its high half is still in the RAM pipeline.
                if (!count1[0]) begin
                    if (mat && matrix_mode) begin
                        if (count1[11:1]==last) begin
                            addr_1[14:3]<=addr_start_1[14:3];
                            addr_1[2:0]<=addr_1[2:0]+1'b1;
                        end else addr_1[14:3]<=addr_1[14:3]+1'b1;
                    end else if (amat && R1_mode) begin
                        if (count1[11:1]==last) addr_1[14:3]<=addr_1[14:3]+1'b1;
                    end else if (count1[11:1]==last) addr_1<=addr_start_1;
                    else addr_1[14:3]<=addr_1[14:3]+1'b1;
                end
            end else begin
                if (count1[11:1]==last && count1[0]) addr_1<=addr_start_1;
                else addr_1[14:2]<=addr_1[14:2]+1'b1;
            end
        end
    end

    always @(posedge clk or negedge rstn) begin
        if (!rstn) begin addr_3<=0; count3<=0; end
        else if (stream_mat) begin
            addr_3<={addr_start_3[16:15],
                (addr_start_3[14:3]+{8'd0,stream_write[2:0],stream_write[3]}),3'b0};
        end else if (addr_clr[3]) begin
            if (amat || mat || opcode==`ENCDEC || opcode==`MOV || opcode==`MATADD || opcode==`SELECT ||
                (opcode==`SQUEEZE_STRM && R3_mode==3)) begin
                addr_3<=addr_start_3; count3<=0;
            end else addr_3[16:3]<=addr_start_3[16:3];
        end else if ((mat || (amat && !matrix_mode)) && row_op==3 && addr_add[2]) begin
            addr_3[14:4]<=addr_3[14:4]+1'b1; addr_3[3]<=0; count3<=0;
        end else if (addr_add[3]) begin
            if (amat && matrix_mode) begin
                if (count3[11:1]==last && count3[0]) begin addr_3<=addr_start_3; count3<=0; end
                else begin addr_3[14:3]<=addr_3[14:3]+1'b1; count3<=count3+1'b1; end
            end else if (matrix) begin
                addr_3[3]<=~addr_3[3];
            end else case (R3_mode)
                0: addr_3[14:3]<=addr_3[14:3]+1'b1;
                1: addr_3[14:1]<=addr_3[14:1]+1'b1;
                2: addr_3[14:0]<=addr_3[14:0]+1'b1;
                3: begin
                    if (count3=={1'b0,last}) begin
                        addr_3[14:3]<=12'd0; addr_3[2:0]<=addr_3[2:0]+1'b1; count3<=0;
                    end else begin addr_3[14:3]<=addr_3[14:3]+1'b1; count3<=count3+1'b1; end
                end
                4: begin
                    if (count3=={1'b0,last}) begin
                        addr_3[14:4]<=0; addr_3[3:0]<=addr_3[3:0]+4'd2; count3<=0;
                    end else begin addr_3[14:4]<=addr_3[14:4]+1'b1; count3<=count3+1'b1; end
                end
                default: addr_3<=addr_3;
            endcase
        end
    end

`ifndef SYNTHESIS
    // Reference counters distinguish prefetched R0 addresses from active products.
    reg [11:0] reference0,reference1;
    reg matrix_active;
    always @(posedge clk or negedge rstn) begin
        if (!rstn) begin reference0<=0; reference1<=0; matrix_active<=0; end
        else begin
            if (!(mat || amat)) matrix_active<=0;
            else if (addr_clr[1] && addr_clr[3]) matrix_active<=1;
            if (clear0) reference0<=0;
            else if (addr_add[0]) begin
                if (mat && matrix_mode)
                    reference0<=reference0=={last,1'b1} ? 12'd0 : reference0+1'b1;
                else if (mat)
                    reference0<=reference0=={1'b0,last} ? 12'd0 : reference0+1'b1;
                else if (R0_mode==3 && addr_0[0])
                    reference0<=reference0=={1'b0,last} ? 12'd0 : reference0+1'b1;
            end
            if (addr_clr[1]) reference1<=0;
            else if (addr_add[1] && (mat || amat)) begin
                reference1<=reference1=={last,1'b1} ? 12'd0 : reference1+1'b1;
            end
            if (matrix_active && (mat || amat)) begin
                if (mat && matrix_mode)
                    assert (stream_count0==reference0) else $fatal(1,"R0 prefetch count mismatch");
                else if (mat)
                    assert (reference0==(count1=={last,1'b1} ? 12'd0 : {1'b0,count1[11:1]}+{11'd0,count1[0]}))
                        else $fatal(1,"R0 scalar prefetch count mismatch");
                assert (count1==reference1) else $fatal(1,"shared R1 count mismatch");
            end
        end
    end
`endif
endmodule
