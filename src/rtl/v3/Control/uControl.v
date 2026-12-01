module uControl (
    input wire clk, rstn, start,
    input wire [`UINST_ADDR_WIDTH-1:0] upc_start,
    output reg [`UINST_ADDR_WIDTH-1:0] upc,
    input wire stall,
    input wire [11:0] loop_0,
    input wire [7:0] loop_1,loop_2,loop_3,
    input wire [2:0] upc_up,upc_st,
    input wire flag15to8,
    input wire [3:0] pack_phase,
    input wire [2:0] lut_flag,
    input wire done,keccak_ready
);
    localparam IDLE=2'd0, START=2'd1, RUN=2'd2, WAIT=2'd3;
    reg [1:0] state_reg,state_nxt;
    reg [`UINST_ADDR_WIDTH-1:0] upc_reg;
    wire [1:0] index = upc_st[2] ? upc_st[1:0] : upc_up[1:0];
    wire [7:0] loop1_initial = !flag15to8 ? loop_1
                              : pack_phase==0 || pack_phase>=14 ? 8'd180 : 8'd179;
    wire [11:0] initial_count = index==0 ? loop_0 : index==1 ? {4'd0,loop1_initial}
                               : index==2 ? {4'd0,loop_2} : {4'd0,loop_3};

    reg [11:0] count0;
    reg [7:0] count1,count2,count3;
    reg [`UINST_ADDR_WIDTH-1:0] return0,return1,return2,return3;
    wire [11:0] selected_count=index==0 ? count0 : index==1 ? {4'd0,count1}
                                : index==2 ? {4'd0,count2} : {4'd0,count3};
    wire [`UINST_ADDR_WIDTH-1:0] selected_return=index==0 ? return0 : index==1 ? return1
                                                 : index==2 ? return2 : return3;
    wire [11:0] remaining=selected_count-1'b1;
    wire [11:0] next_count=upc_st[2] ? initial_count : remaining;

    // Explicit resettable registers keep loop state in FFs, sharing arithmetic.
    always @(posedge clk or negedge rstn) begin
        if (!rstn) begin
            count0<=0; count1<=0; count2<=0; count3<=0;
            return0<=0; return1<=0; return2<=0; return3<=0;
        end else if (state_reg==IDLE) begin
            count0<=0; count1<=0; count2<=0; count3<=0;
            return0<=0; return1<=0; return2<=0; return3<=0;
        end else if (state_reg==RUN && (upc_st[2] || upc_up[2])) begin
            case (index)
                0: begin count0<=next_count; if (upc_st[2]) return0<=upc_reg; end
                1: begin count1<=next_count[7:0]; if (upc_st[2]) return1<=upc_reg; end
                2: begin count2<=next_count[7:0]; if (upc_st[2]) return2<=upc_reg; end
                3: begin count3<=next_count[7:0]; if (upc_st[2]) return3<=upc_reg; end
            endcase
        end
    end

    always @(posedge clk or negedge rstn) begin
        if (!rstn) begin state_reg<=IDLE; upc_reg<=0; upc<=0; end
        else begin
            state_reg<=state_nxt;
            upc_reg<=upc;
            case (state_reg)
                IDLE: upc<=0;
                START: upc<=upc_start;
                RUN: upc<=upc_up[2] && remaining!=0 ? selected_return : upc+1'b1;
                default: upc<=upc;
            endcase
        end
    end

    always @(*) begin
        state_nxt=state_reg;
        case (state_reg)
            IDLE: if (start) state_nxt=START;
            START: state_nxt=RUN;
            RUN: if (stall) state_nxt=WAIT; else if (done) state_nxt=IDLE;
            WAIT: if (keccak_ready) state_nxt=RUN;
        endcase
    end

`ifndef SYNTHESIS
    reg [3:0] initialized;
    reg [11:0] reference_counts[0:3];
    reg [`UINST_ADDR_WIDTH-1:0] reference_returns[0:3];
    integer i;
    always @(posedge clk or negedge rstn) begin
        if (!rstn) begin
            initialized<=0;
            for (i=0;i<4;i=i+1) begin reference_counts[i]<=0; reference_returns[i]<=0; end
        end else if (state_reg==IDLE) begin
            initialized<=0;
            for (i=0;i<4;i=i+1) begin reference_counts[i]<=0; reference_returns[i]<=0; end
        end else if (state_reg==RUN) begin
            assert (!(upc_st[2] && upc_up[2])) else $fatal(1,"simultaneous loop load/update");
            if (upc_st[2]) begin
                assert (initial_count!=0) else $fatal(1,"zero micro-loop trip count");
                initialized[index]<=1;
                reference_counts[index]<=initial_count;
                reference_returns[index]<=upc_reg;
            end else if (upc_up[2]) begin
                assert (initialized[index] && selected_count!=0)
                    else $fatal(1,"micro-loop used before initialization or after zero");
                assert (selected_count==reference_counts[index] && selected_return==reference_returns[index])
                    else $fatal(1,"micro-loop register file mismatch");
                reference_counts[index]<=reference_counts[index]-1'b1;
            end
        end
    end
`endif
endmodule
