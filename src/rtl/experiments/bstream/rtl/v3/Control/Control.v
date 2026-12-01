// `include "global_define.v"
module Control #(parameter A_ROWS=0)(
    input clk,
    input rstn,

    input      [`INST_WIDTH-1:0]            inst,
    // input                                   inst_valid,
    input      [1:0]                        level,
    input      [1:0]                        mode,
    output reg [1:0]                        level_reg,
    output reg [1:0]                        mode_reg,


    input                                   start,
    input [63:0] stream_data,
    input stream_valid,
    output stream_ready,
    output stream_mat,
    input [`INST_ADDR_WIDTH-1:0] program_start,
    input [`INST_ADDR_WIDTH-1:0] program_end,
    output inst_done,
    output busy,
    output reg [`INST_ADDR_WIDTH-1:0] pc,
    output reg                             valid,
    input      [63:0]                       mem0_rd_data_0,mem0_rd_data_1,mem1_rd_data_0,mem1_rd_data_1,
    output     [63:0]                       mem_wr_data,

    output     [10:0]                       di_len,//hash输入长度
    output     [7:0]                        hash_in,//hash输入
    output                                 hash_lev,//hash安全等级
    output                                  di_valid,//hash输入使能
    output                                  squeeze_en,//挤压使能
    output                                  absorb_en,//吸收使能
    output                                  ram_reset,//ram复位
    output                                  hash_dout_en,//输出使能
    output                                  flag15to8,//640等级下,hash位宽转换
    input [3:0] pack_phase,
    
    // Bus模块相关输出端口
    output                                  R0_en, R1_en, R2_en,
    output     [1:0]                        R3_en,
    input     [2:0]                        R0_mask,
    input [2:0]                            R1_mask,
    output     [63:0]                       R0_out,
    output     [31:0]                       R1_32,
    output     [7:0]                        R1_8,
    output     [15:0]                       R0_16,
    output     [7:0]                        R0_8,
    output     [63:0]                       R2_out,
    //output     [7:0]                        R3_mask,
    output     [11:0]                       upc_addr,
    output                                  upc_addr_en,
    output     [11:0]                       ex_addr,
    output                                  ex_addr_en,
    input      [63:0]                       R0_in,R1_in,R2_in,
    input accumulator_half,
    input amat_short_half,
    output [1:0] row_op,
    
    // AGU相关输出端口
    output     [16:0]                       addr_start_0, addr_start_1, addr_start_2, addr_start_3,
    output     [1:0]                        R0_mode,
    output     [2:0]                        R3_mode,
    output                                  R1_mode, R2_mode,
    output     [3:0]                        addr_clr, addr_add,

    input                                  keccak_ready,
    output                                 sample_en,
    input      [7:0]                      sample_out,
    input      [15:0]                     hash_16out,

    output                                 mem_wen,

    output                                 macs_en,
    output                                 macs_mode,
    output                                 macs_signal,
    output     [1:0]                       macs_src,
    input      [63:0]                      macs_result,
    output                                 load_en,
    output                                 consume_en,

    input      [15:0]                     data_encode,
    input      [15:0]                     data_decode
);

    //wire [`INST_WIDTH-1:0] inst;
    wire inst_valid;



    localparam IDLE = 3'b000;
    localparam START = 3'b001;
    localparam IF0 = 3'b010;
    localparam IF1 = 3'b011;
    localparam IF2 = 3'b100;
    localparam EX = 3'b101;
    localparam FINISH = 3'b110;
//start上升沿检测
    reg start_reg;
    always @(posedge clk or negedge rstn) begin
        if(!rstn)begin
            start_reg <= 1'b0;
        end
        else begin
            start_reg <= start;
        end
    end

    wire start_pos;
    assign start_pos = start & (!start_reg);
//state_reg
    //reg [1:0] mode_reg,level_reg;
    reg [2:0] state,state_nxt;
    assign busy = state != IDLE;

    always @(posedge clk or negedge rstn) begin
        if(!rstn)begin
            mode_reg <= 2'b0;
            level_reg <= 2'b0;
        end
        else if(state == IDLE)begin
            mode_reg <= mode;
            level_reg <= level;
        end
    end
//状态机
    always @(posedge clk or negedge rstn) begin
        if(!rstn)begin
            state <= IDLE;
        end
        else begin
            state <= state_nxt;
        end
    end
    always @(*) begin
        valid = 1'b0;
        case (state)
            IDLE:begin
                if(start_pos)begin
                    state_nxt = START;
                end
                else begin
                    state_nxt = IDLE;
                end
            end
            START:begin
                state_nxt = IF0 ;
            end
            IF0:begin
                state_nxt = IF1;
            end
            IF1:begin
                state_nxt = IF2;
            end
            IF2:begin
                state_nxt = EX;
            end
            EX:begin
                if(inst_done)begin
                    state_nxt = FINISH;
                end
                else begin
                    state_nxt = EX;
                end
            end
            FINISH:begin
                state_nxt = pc == program_end ? IDLE : IF0;
                valid = pc == program_end;
            end
            default: state_nxt = IDLE;
        endcase
    end
//pc
    always @(posedge clk or negedge rstn) begin
        if(!rstn)begin
            pc <= 8'b0;
        end
        else begin
            case (state)
                IDLE:begin
                    pc <= 8'b0;
                end
                START: pc <= program_start;
                FINISH:begin
                    pc <= pc + 1'b1;
                end
            endcase
        end
    end

    assign inst_valid = (state == IF2);
    wire [`INST_WIDTH-1:0] inst_reg;



    wire [3:0] opcode;
    wire [11:0] loop_0;
    wire [7:0] loop_1;
    wire [7:0] loop_2;
    wire [7:0] loop_3;
    wire [`UINST_ADDR_WIDTH-1:0] upc_start;
    wire [2:0] lut_flag;
//    wire [2:0] R0_mask;
//    wire R1_mask;
    // wire macs_mode;
    // wire macs_signal;
    wire hash_in_src;
    wire hash_ex_mode;
//    wire R0_en,R1_en,R2_en;
    wire ram_reset_inst;
//    wire [63:0] R0_in,R1_in,R2_in,R3_in;

    wire [`UINST_ADDR_WIDTH-1:0] upc;
    wire ucontrol_start;

    wire [63:0] R1_out,R3_out,R2_memory_out;
    wire row_accum = opcode == `MATMUL || (opcode == `AMATMUL && !inst_reg[6]);
    reg [63:0] row_low,row_high;
    wire [63:0] row_result = accumulator_half ? row_high : row_low;
    assign row_op = uinst[29:28];
    assign R2_out = row_accum ? row_result : R2_memory_out;
    assign mem_wr_data = row_accum && row_op==3 ? row_result : R3_out;
    // Arithmetic state for one output row, not a matrix or operand prefetch.
    always @(posedge clk or negedge rstn) begin
        if (!rstn) begin row_low<=0; row_high<=0; end
        else if (row_accum) begin
            if (row_op==1) row_low<=R2_memory_out;
            else if (row_op==2) row_high<=R2_memory_out;
            else if (uinst[21] && row_op!=3) begin
                if (accumulator_half) row_high<=macs_result;
                else row_low<=macs_result;
            end
        end
    end
    // wire [32:0] R1_32;
    // wire [15:0] R0_16;
    // wire [7:0] R0_8;
    wire [`UINST_WIDTH-1:0] uinst;
    wire stream_op = opcode==`B_STREAM;
    assign stream_mat = stream_op && inst_reg[6];
    wire stream_get = uinst[31];
    reg stream_pending,stream_received,stream_wait;
    reg [63:0] stream_word;
    reg [2:0] stream_byte;
    assign stream_ready = state==EX && (stream_get || stream_pending);
    wire stream_accept = stream_ready && stream_valid;
    // Wait only at a drained microprogram boundary; no global pipeline freeze.
    always @(posedge clk or negedge rstn) begin
        if (!rstn) begin
            stream_pending<=0; stream_received<=0; stream_wait<=0;
            stream_word<=0; stream_byte<=0;
        end else begin
            if (uinst[20]) stream_wait<=stream_get;
            if (stream_get) begin stream_pending<=1; stream_received<=0; end
            if (stream_accept) begin
                stream_word<=stream_data; stream_pending<=0; stream_received<=1;
                stream_byte<=0;
            end else if (stream_op && di_valid) stream_byte<=stream_byte+1'b1;
            if (state==IDLE) begin stream_pending<=0; stream_received<=0; end
        end
    end
    reg comparison_equal;
    always @(posedge clk or negedge rstn) begin
        if (!rstn) comparison_equal<=0;
        else if (uinst[26]) comparison_equal<=1;
        else if (uinst[27]) comparison_equal<=comparison_equal && (R0_in==R1_in);
    end

    wire [2:0] R3_src;




    wire done;
    assign done = uinst[0];
    assign inst_done = done;
    
    wire [2:0] upc_st,upc_up;
    assign upc_st = uinst[3:1];
    assign upc_up = uinst[6:4];
    
    assign addr_clr = uinst[10:7];
    assign addr_add = row_op==3 && !row_accum ? 4'd0 :
                      opcode == `MATMUL && inst_reg[6]
                    ? {uinst[14:12],uinst[30]} : uinst[14:11];
    
    assign macs_en = uinst[15];
    
    wire ex_en;
    assign di_valid = uinst[16];
    assign ex_en = uinst[17];
    assign ram_reset = uinst[18] | ram_reset_inst;
    assign hash_dout_en = uinst[19];
    
    wire stall;
    assign stall = uinst[20];

    assign mem_wen = uinst[21] && (row_accum ? row_op==3 : row_op!=3);

    wire [1:0] a_index;
    assign a_index = uinst[23:22];
    //wire load_en;
    assign load_en = uinst[24];
   // wire consume_en;
    assign consume_en = uinst[25];

    reg [15:0] A_line_index;

    always @(posedge clk or negedge rstn) begin
        if(!rstn)begin
            A_line_index <= 16'b0;
        end
        else if(state == EX)begin
            if(a_index == 2'b11)begin
                A_line_index <= A_line_index + 1'b1;
            end
        end
        else if(state == IDLE)begin
            A_line_index <= 16'b0;
        end
        else if(state == FINISH)begin
            A_line_index <= 16'b0;
        end
    end


    //hash
    wire matrix_hash = (opcode == `ABSORB || opcode == `ABSORB_STRM) && inst_reg[8];
    wire [7:0] matrix_byte = R0_mask[0] ? R0_16[7:0] : R0_16[15:8];
    assign hash_in = stream_op ? (stream_word >> {stream_byte,3'b0}) :
                     hash_in_src   ? inst_reg[`INST_WIDTH-1:`INST_WIDTH-8] :
                     (~a_index[1]) ? (matrix_hash ? matrix_byte : R0_8) :
                       a_index[0]  ? A_line_index[15:8] : A_line_index[7:0];
    reg di_valid_reg;
    always @(posedge clk or negedge rstn) begin
        if(!rstn)begin
            di_valid_reg <= 1'b0;
        end
        else begin
            di_valid_reg <= di_valid;
        end
    end
    //A参与的乘法,前一时刻di_valid使能,说明此时为吸收过程
    assign absorb_en = opcode == `AMATMUL ? ex_en & (a_index != 2'b01) : ~hash_ex_mode & ex_en;
    assign squeeze_en = opcode == `AMATMUL ? ex_en & (a_index == 2'b01) : hash_ex_mode & ex_en;
       
    // assign absorb_en = ~hash_ex_mode & ex_en;
    // assign squeeze_en = hash_ex_mode & ex_en;


    //R3_in
    localparam HASH = 3'b000;
    localparam SAMPLE = 3'b001;
    localparam MACS = 3'b010;
    localparam ENCODE = 3'b011;
    localparam DECODE = 3'b100;
    reg [63:0] R3_in;

    always @(*) begin
        case (R3_src)
            HASH:begin
                R3_in = {4{hash_16out}};
            end
            SAMPLE:begin
                R3_in = R3_en == 2'b01 ? {8{sample_out}} : {4{{8{sample_out[7]}},sample_out}};
            end
            MACS:begin
                R3_in = macs_result;
            end
            ENCODE:begin
                R3_in = {4{data_encode}};
            end
            DECODE:begin
                R3_in = {4{data_decode}};
            end
            3'd5: R3_in = R0_out;
            3'd6: R3_in = comparison_equal ? R0_in : R1_in;
            default:begin
                R3_in = 64'b0;
            end
        endcase
    end

    InstDecoder #(.A_ROWS(A_ROWS)) u_InstDecoder(
        .clk(clk),
        .rstn(rstn),
        .inst(inst),
        .inst_reg(inst_reg),
        .level(level_reg),
        .inst_valid(inst_valid),
        .opcode(opcode),
        .loop_0(loop_0),
        .loop_1(loop_1),
        .loop_2(loop_2),
        .loop_3(loop_3),
        .upc_start(upc_start),
        .flag15to8(flag15to8),
        .lut_flag(lut_flag),
        .addr_start_0(addr_start_0),
        .addr_start_1(addr_start_1),
        .addr_start_2(addr_start_2),
        .addr_start_3(addr_start_3),
        .R0_mode(R0_mode),
        .R3_mode(R3_mode),
        .R1_mode(R1_mode),
        .R2_mode(R2_mode),
        // .R0_mask(R0_mask),
        // .R1_mask(R1_mask),
        .macs_mode(macs_mode),
        .macs_signal(macs_signal),
        .macs_src(macs_src),
        .done(done),
        .di_len(di_len),
        .hash_in_src(hash_in_src),
        .hash_lev(hash_lev),
        .hash_ex_mode(hash_ex_mode),
        .ram_reset_inst(ram_reset_inst),
        .R0_en(R0_en),
        .R1_en(R1_en),
        .R2_en(R2_en),
        .R3_en(R3_en),
        .ucontrol_start(ucontrol_start),
        .upc_addr(upc_addr),
        .upc_addr_en(upc_addr_en),
        .ex_addr(ex_addr),
        .ex_addr_en(ex_addr_en),
        .mem0_rd_data_0(mem0_rd_data_0),
        .mem0_rd_data_1(mem0_rd_data_1),
        .mem1_rd_data_0(mem1_rd_data_0),
        .mem1_rd_data_1(mem1_rd_data_1),
        .R3_src(R3_src),
        .sample_en(sample_en)
    );




    uControl u_uControl(
        .clk(clk),
        .rstn(rstn),
        .start(ucontrol_start),
        .loop_0(loop_0),
        .loop_1(loop_1),
        .loop_2(loop_2),
        .loop_3(loop_3),
        .upc_start(upc_start),
        .upc(upc),
        .stall(stall),
        .upc_up(upc_up),
        .upc_st(upc_st),
        .flag15to8(flag15to8),
        .pack_phase(pack_phase),
        .lut_flag(lut_flag),
        .done(done),
        .keccak_ready(stream_wait ? stream_received : keccak_ready)
    );

    
  
    Register u_Register(
        .clk(clk),
        .rstn(rstn),
        .R0_in(stream_op ? stream_word : R0_in),
        .R1_in(R1_in),
        .R2_in(R2_in),
        .R3_in(R3_in),
        .R0_mask(R0_mask),
        .R1_mask(opcode==`AMATMUL || (opcode==`MATMUL && !inst_reg[6])
                 ? {amat_short_half,2'b0} : R1_mask),
        .R0_out(R0_out),
        .R1_out(R1_out),
        .R2_out(R2_memory_out),
        .R3_out(R3_out),
        .R1_32(R1_32),
        .R0_16(R0_16),
        .R1_8(R1_8),
        .R0_8(R0_8)
    );


    wire [`UINST_WIDTH-1:0] uinst_temp;

`ifdef USE_IP_CORE
    // 使用IP核模式
    uinst_rom u_uinst_rom(
        .clka(clk),
        .ena(1'b1),
        .addra(upc),
        .douta(uinst_temp)
    );
`else
    // 使用仿真模式
    rom #(
        .ADDR_WIDTH(`UINST_ADDR_WIDTH),
        .DATA_WIDTH(`UINST_WIDTH),
        .MEM_DEPTH(512),
        .HEX_FILE("uinst.bin")
    ) u_inst_rom(
        .clk(clk),
        .addr(upc),
        .dout(uinst_temp)
    );
`endif

assign uinst = (state == EX) ? uinst_temp : `UINST_WIDTH'b0;


endmodule
