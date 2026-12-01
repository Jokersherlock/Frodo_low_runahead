module hash_out_buffer #(parameter USE_LUTRAM=1)(
    input wire clk,
    input wire rst,
    input wire [4:0] Rnd_cnt,
    input wire [2:0] Sub_Rnd_cnt,
    input wire [2:0] state,
    input wire [0:199] ci_out,
    input wire dout_en,
    output wire [0:15] Hash_16out
);
    generate if (!USE_LUTRAM) begin: registers
        (* shreg_extract="no" *) reg [0:1343] Hash_out_buffer;
        reg [6:0] read_word;
        reg valid;
        wire loading=state==3'd5 && Rnd_cnt==5'd24 && !dout_en;
        wire [0:15] selected_word=Hash_out_buffer[read_word*16+:16];
        integer lane;
        always @(posedge clk or posedge rst) begin
            if (rst) begin Hash_out_buffer<=1344'd0; read_word<=0; valid<=0; end
            else begin
                if (loading)
                    for (lane=0;lane<21;lane=lane+1)
                        Hash_out_buffer[lane*64+(7-Sub_Rnd_cnt)*8+:8]<=ci_out[lane*8+:8];
                if (dout_en) begin
                    if (read_word<7'd84) read_word<=read_word+1'b1;
                end else if (loading) begin
                    read_word<=0;
                    if (Sub_Rnd_cnt==0) valid<=1;
                end
            end
        end
        assign Hash_16out=valid && read_word<7'd84 ? {selected_word[8:15],selected_word[0:7]} : 16'd0;
    end else begin: lutram
        wire loading=state==3'd5 && Rnd_cnt==5'd24 && !dout_en;
        wire [1:0] write_word=~Sub_Rnd_cnt[2:1];
        reg [6:0] read_word;
        reg valid;
        wire [15:0] lane_word[0:20];
        genvar lane;
        for (lane=0;lane<21;lane=lane+1) begin: lanes
            (* ram_style="distributed" *) reg [7:0] even_bytes[0:3];
            (* ram_style="distributed" *) reg [7:0] odd_bytes[0:3];
            always @(posedge clk) if (!rst && loading) begin
                if (Sub_Rnd_cnt[0]) even_bytes[write_word]<=ci_out[lane*8+:8];
                else odd_bytes[write_word]<=ci_out[lane*8+:8];
            end
            assign lane_word[lane]={odd_bytes[read_word[1:0]],even_bytes[read_word[1:0]]};
        end
        always @(posedge clk or posedge rst) begin
            if (rst) begin read_word<=0; valid<=0; end
            else if (dout_en) begin
                if (read_word<7'd84) read_word<=read_word+1'b1;
            end else if (loading) begin
                read_word<=0;
                if (Sub_Rnd_cnt==0) valid<=1;
            end
        end
        assign Hash_16out=valid && read_word<7'd84 ? lane_word[read_word[6:2]] : 16'd0;
    end endgenerate
endmodule
