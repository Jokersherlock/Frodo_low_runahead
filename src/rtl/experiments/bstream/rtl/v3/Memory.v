module dual_ram #(
    parameter ADDR_WIDTH=12, DATA_WIDTH=64, MEM_DEPTH=4096,
    parameter HEX_FILE="", TIME=0, OUTPUT_FILE=""
)(
    input wire clk, rstn,
    input wire [ADDR_WIDTH-1:0] addr_a, addr_b,
    input wire [DATA_WIDTH-1:0] din_a, din_b,
    input wire [7:0] wr_mask_a, wr_mask_b,
    output wire [DATA_WIDTH-1:0] dout_a, dout_b
);
    // Keep the 3072-word bank from being rounded to 4096 physical words.
    localparam SPLIT=MEM_DEPTH==3072 || MEM_DEPTH==1536;
    localparam SPLIT_BIT=MEM_DEPTH==1536 ? 10 : 11;
    localparam HEAD_DEPTH=MEM_DEPTH==1536 ? 1024 : 2048;
    localparam PAGE_COUNT=SPLIT ? 2 : 1;
    wire [DATA_WIDTH-1:0] page_a[0:PAGE_COUNT-1],page_b[0:PAGE_COUNT-1];
    reg select_a0,select_a1,select_b0,select_b1;
    always @(posedge clk) begin
        select_a0<=SPLIT ? addr_a[SPLIT_BIT] : 1'b0; select_a1<=select_a0;
        select_b0<=SPLIT ? addr_b[SPLIT_BIT] : 1'b0; select_b1<=select_b0;
    end
    assign dout_a=page_a[select_a1];
    assign dout_b=page_b[select_b1];
    genvar page;
    generate for (page=0;page<PAGE_COUNT;page=page+1) begin: pages
        localparam [7:0] PAGE_CHAR=8'd48+page;
        localparam PAGE_DEPTH=SPLIT ? (page==0 ? HEAD_DEPTH : HEAD_DEPTH/2) : MEM_DEPTH;
        localparam PAGE_BITS=$clog2(PAGE_DEPTH);
        (* ram_style="block" *) reg [DATA_WIDTH-1:0] mem[0:PAGE_DEPTH-1];
        reg [DATA_WIDTH-1:0] read_a,read_b,out_a,out_b;
        integer byte_a,byte_b;
        initial if (HEX_FILE!="") $readmemh({HEX_FILE,".",PAGE_CHAR},mem);
        always @(posedge clk) begin
            for (byte_a=0;byte_a<8;byte_a=byte_a+1)
                if (rstn && (!SPLIT || addr_a[SPLIT_BIT]==page) && wr_mask_a[byte_a])
                    mem[addr_a[PAGE_BITS-1:0]][byte_a*8+:8]<=din_a[byte_a*8+:8];
            read_a<=mem[addr_a[PAGE_BITS-1:0]];
            out_a<=read_a;
        end
        always @(posedge clk) begin
            for (byte_b=0;byte_b<8;byte_b=byte_b+1)
                if (rstn && (!SPLIT || addr_b[SPLIT_BIT]==page) && wr_mask_b[byte_b])
                    mem[addr_b[PAGE_BITS-1:0]][byte_b*8+:8]<=din_b[byte_b*8+:8];
            read_b<=mem[addr_b[PAGE_BITS-1:0]];
            out_b<=read_b;
        end
        assign page_a[page]=out_a;
        assign page_b[page]=out_b;
    end endgenerate
`ifndef SYNTHESIS
    always @(posedge clk) if (rstn) begin
        assert (addr_a < MEM_DEPTH) else $fatal(1,"RAM A address out of range");
        assert (addr_b < MEM_DEPTH) else $fatal(1,"RAM B address out of range");
        assert (!(|wr_mask_a && |wr_mask_b && addr_a==addr_b))
            else $fatal(1,"RAM simultaneous writes collide");
    end
`endif
endmodule

module rom #(
    parameter ADDR_WIDTH=9, DATA_WIDTH=29, MEM_DEPTH=512, HEX_FILE=""
)(input wire clk, input wire [ADDR_WIDTH-1:0] addr, output reg [DATA_WIDTH-1:0] dout);
    (* rom_style = "block" *) reg [DATA_WIDTH-1:0] mem [0:MEM_DEPTH-1];
    reg [DATA_WIDTH-1:0] read_data;
    initial if (HEX_FILE != "") $readmemb(HEX_FILE, mem);
    always @(posedge clk) begin read_data <= mem[addr]; dout <= read_data; end
endmodule
