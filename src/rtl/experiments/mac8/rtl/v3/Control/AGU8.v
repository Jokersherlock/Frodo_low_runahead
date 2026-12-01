module AGU8 (
    input wire clk, rstn,
    input wire [1:0] level,
    input wire [3:0] opcode,
    input wire matrix_mode,
    input wire [1:0] row_op,
    input wire row_end, matrix_sync, macs_en, macs_half, macs_commit,
    input wire [16:0] addr_start_0, addr_start_1, addr_start_2, addr_start_3,
    input wire [1:0] R0_mode,
    input wire [2:0] R3_mode,
    input wire R1_mode, R2_mode,
    input wire [3:0] addr_clr, addr_add,
    output wire [16:0] addr_0, addr_1, addr_2, addr_3,
    output wire amat_short_half
);
    wire mat = opcode == `MATMUL;
    wire amat = opcode == `AMATMUL;
    wire matrix = mat || amat;
    wire row_accum = mat || (amat && !matrix_mode);
    wire [10:0] last = level == `FRODO_640 ? 11'd639 :
                       level == `FRODO_976 ? 11'd975 : 11'd1343;
    reg [10:0] matrix_row, coefficient, s_issue;
    reg [11:0] b_issue, c_issue, write_word;
    wire initialize = matrix && addr_clr == 4'b1111;
    wire [16:0] old0, old1, old2, old3;
    wire old_half;
    AGU base (
        .clk(clk), .rstn(rstn), .level(level), .opcode(matrix ? 4'd0 : opcode),
        .matrix_mode(matrix_mode), .row_op(row_op),
        .addr_start_0(addr_start_0), .addr_start_1(addr_start_1),
        .addr_start_2(addr_start_2), .addr_start_3(addr_start_3),
        .R0_mode(R0_mode), .R3_mode(R3_mode), .R1_mode(R1_mode), .R2_mode(R2_mode),
        .addr_clr(addr_clr), .addr_add(addr_add),
        .addr_0(old0), .addr_1(old1), .addr_2(old2), .addr_3(old3),
        .amat_short_half(old_half)
    );
    wire [14:0] b_offset = matrix_mode ? {b_issue,3'b0}
                                             : {s_issue,4'b0} + {matrix_row[2:0],1'b0};
    wire [14:0] s_offset = amat && matrix_mode ? {1'b0,matrix_row,3'b0}
                                  : {1'b0,s_issue,3'b0} + (mat && matrix_mode ? {12'd0,matrix_row[2:0]} : 15'd0);
    wire [14:0] write_offset = row_accum ? {matrix_row,4'b0} + {11'd0,write_word[0],3'b0}
                                                        : {write_word,3'b0};
    assign addr_0 = mat ? {addr_start_0[16:15],addr_start_0[14:0]+b_offset} : old0;
    assign addr_1 = matrix ? {addr_start_1[16:15],addr_start_1[14:0]+s_offset} : old1;
    assign addr_3 = matrix ? {addr_start_3[16:15],addr_start_3[14:0]+write_offset} : old3;
    assign addr_2 = amat && matrix_mode
                   ? {addr_start_3[16],1'b1,addr_start_3[14:0]+{c_issue,3'b0}}
                   : matrix ? (addr_clr[2] ? addr_3 | 17'd8 : addr_3) : old2;
    assign amat_short_half = matrix ? macs_half : old_half;

    always @(posedge clk or negedge rstn) begin
        if (!rstn) begin
            matrix_row<=0; coefficient<=0; s_issue<=0;
            b_issue<=0; c_issue<=0; write_word<=0;
        end else if (initialize) begin
            matrix_row<=0; coefficient<=0; s_issue<=0;
            b_issue<=0; c_issue<=0; write_word<=0;
        end else if (matrix) begin
            if (row_end) begin
                matrix_row<=matrix_row+1'b1;
                coefficient<=0; s_issue<=0; b_issue<=0; c_issue<=0; write_word<=0;
            end else begin
                if (macs_en && macs_half)
                    coefficient<=coefficient==last ? 11'd0 : coefficient+1'b1;
                // Rebase lookahead addresses while SHAKE is busy at a block boundary.
                if (amat && matrix_sync) begin
                    s_issue<=coefficient;
                    c_issue<={coefficient,1'b0};
                end else begin
                    if (addr_add[1]) s_issue<=s_issue==last ? 11'd0 : s_issue+1'b1;
                    if (addr_add[2]) c_issue<=c_issue=={last,1'b1} ? 12'd0 : c_issue+1'b1;
                end
                if (mat && matrix_mode && addr_add[0])
                    b_issue<=b_issue=={last,1'b1} ? 12'd0 : b_issue+1'b1;
                if ((!row_accum && macs_commit) || (row_accum && row_op==3 && addr_add[3]))
                    write_word<=write_word+1'b1;
            end
        end
    end
endmodule
