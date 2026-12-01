"""Prepare a mechanical, isolated control/datapath partition for area analysis."""
import hashlib
import json
from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parents[3]
TARGET = ROOT / "build/control_partition_20261021"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(directory):
    return {p.relative_to(directory).as_posix(): sha(p)
            for p in sorted(directory.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


def between(text, start, end):
    assert text.count(start) == text.count(end) == 1, (start, end)
    return text.split(start, 1)[1].split(end, 1)[0]


def connect(module, instance, names, parameter=""):
    ports = ",\n".join(f"        .{name}({name})" for name in names.split())
    return f"    {module} {parameter}{instance}(\n{ports}\n    );\n"


SEQUENCE_HEADER = """module ControlSequence #(parameter A_ROWS=0)(
    input clk, rstn, start,
    input [`INST_WIDTH-1:0] inst,
    input [1:0] level, mode,
    input [`INST_ADDR_WIDTH-1:0] program_start, program_end,
    output reg [1:0] level_reg, mode_reg,
    output reg [`INST_ADDR_WIDTH-1:0] pc,
    output reg valid,
    output busy, inst_done,
    input [63:0] mem0_rd_data_0, mem0_rd_data_1, mem1_rd_data_0, mem1_rd_data_1,
    input [3:0] pack_phase,
    input keccak_ready,
    input [`UINST_WIDTH-1:0] uinst_temp,
    output [`UINST_ADDR_WIDTH-1:0] upc,
    output [`UINST_WIDTH-1:0] uinst,
    output [`INST_WIDTH-1:0] inst_reg,
    output [3:0] opcode,
    output row_accum,
    output [1:0] row_op,
    output reg [15:0] A_line_index,
    output hash_in_src,
    output [2:0] R3_src,
    output [10:0] di_len,
    output hash_lev, di_valid, squeeze_en, absorb_en, ram_reset, hash_dout_en, flag15to8,
    output R0_en, R1_en, R2_en,
    output [1:0] R3_en,
    output [11:0] upc_addr, ex_addr,
    output upc_addr_en, ex_addr_en,
    output [16:0] addr_start_0, addr_start_1, addr_start_2, addr_start_3,
    output [1:0] R0_mode,
    output [2:0] R3_mode,
    output R1_mode, R2_mode,
    output [3:0] addr_clr, addr_add,
    output sample_en, mem_wen, macs_en, macs_mode, macs_signal,
    output [1:0] macs_src,
    output load_en, consume_en
);
"""

DATA_HEADER = """module SharedDatapath(
    input clk, rstn,
    input [`UINST_WIDTH-1:0] uinst,
    input [`INST_WIDTH-1:0] inst_reg,
    input [3:0] opcode,
    input row_accum,
    input [1:0] row_op,
    input [15:0] A_line_index,
    input hash_in_src,
    input [2:0] R3_src,
    input [1:0] R3_en,
    input [63:0] R0_in, R1_in, R2_in,
    input [2:0] R0_mask, R1_mask,
    input accumulator_half, amat_short_half,
    input [63:0] macs_result,
    input [7:0] sample_out,
    input [15:0] hash_16out, data_encode, data_decode,
    output [63:0] R0_out, R2_out, mem_wr_data,
    output [31:0] R1_32,
    output [7:0] R1_8, R0_8, hash_in,
    output [15:0] R0_16
);
    wire [1:0] a_index = uinst[23:22];
"""


def partition(original):
    header = original.split(");", 1)[0] + ");\n"
    header = header.replace("output reg", "output wire")
    body = original.split(");", 1)[1]
    prefix = body.split("    wire [63:0] R1_out,R3_out,R2_memory_out;", 1)[0]
    sequence = prefix + "\n    wire done;" + between(body, "    wire done;", "    //hash")
    sequence += "    reg di_valid_reg;" + between(body, "    reg di_valid_reg;", "    //R3_in")
    sequence += "    InstDecoder #(.A_ROWS(A_ROWS)) u_InstDecoder(" + between(
        body, "    InstDecoder #(.A_ROWS(A_ROWS)) u_InstDecoder(", "    Register u_Register(")
    sequence += "\n    assign row_accum = opcode == `MATMUL || (opcode == `AMATMUL && !inst_reg[6]);\n"
    sequence += "    assign row_op = uinst[29:28];\n"
    sequence += "    assign uinst = (state == EX) ? uinst_temp : `UINST_WIDTH'b0;\n"
    for declaration in (
        "wire [`INST_WIDTH-1:0] inst_reg;", "wire [3:0] opcode;",
        "wire [`UINST_ADDR_WIDTH-1:0] upc;", "wire hash_in_src;",
        "reg [15:0] A_line_index;",
    ):
        assert declaration in sequence, declaration
        sequence = sequence.replace(declaration, "")

    data = "    wire [63:0] R1_out,R3_out,R2_memory_out;" + between(
        body, "    wire [63:0] R1_out,R3_out,R2_memory_out;", "    wire [2:0] R3_src;")
    for declaration in (
        "wire row_accum = opcode == `MATMUL || (opcode == `AMATMUL && !inst_reg[6]);",
        "assign row_op = uinst[29:28];", "wire [`UINST_WIDTH-1:0] uinst;",
    ):
        assert declaration in data, declaration
        data = data.replace(declaration, "")
    data += between(body, "    //hash", "    reg di_valid_reg;")
    data += between(body, "    //R3_in", "    InstDecoder #(.A_ROWS(A_ROWS)) u_InstDecoder(")
    data += "    Register u_Register(" + between(body, "    Register u_Register(", "    wire [`UINST_WIDTH-1:0] uinst_temp;")

    wrapper = header + """
    wire [`INST_WIDTH-1:0] inst_reg;
    wire [`UINST_WIDTH-1:0] uinst, uinst_temp;
    wire [`UINST_ADDR_WIDTH-1:0] upc;
    wire [3:0] opcode;
    wire row_accum, hash_in_src;
    wire [2:0] R3_src;
    wire [15:0] A_line_index;
"""
    wrapper += connect("ControlSequence", "u_sequence", """
        clk rstn start inst level mode program_start program_end level_reg mode_reg pc valid busy inst_done
        mem0_rd_data_0 mem0_rd_data_1 mem1_rd_data_0 mem1_rd_data_1 pack_phase keccak_ready
        uinst_temp upc uinst inst_reg opcode row_accum row_op A_line_index hash_in_src R3_src
        di_len hash_lev di_valid squeeze_en absorb_en ram_reset hash_dout_en flag15to8
        R0_en R1_en R2_en R3_en upc_addr ex_addr upc_addr_en ex_addr_en
        addr_start_0 addr_start_1 addr_start_2 addr_start_3 R0_mode R3_mode R1_mode R2_mode
        addr_clr addr_add sample_en mem_wen macs_en macs_mode macs_signal macs_src load_en consume_en
    """, "#(.A_ROWS(A_ROWS)) ")
    wrapper += connect("SharedDatapath", "u_datapath", """
        clk rstn uinst inst_reg opcode row_accum row_op A_line_index hash_in_src R3_src R3_en
        R0_in R1_in R2_in R0_mask R1_mask accumulator_half amat_short_half macs_result
        sample_out hash_16out data_encode data_decode R0_out R2_out mem_wr_data R1_32 R1_8 R0_8 hash_in R0_16
    """)
    wrapper += """
    rom #(.ADDR_WIDTH(`UINST_ADDR_WIDTH), .DATA_WIDTH(`UINST_WIDTH),
          .MEM_DEPTH(256), .HEX_FILE("uinst.bin")) u_micro_rom(
        .clk(clk), .addr(upc), .dout(uinst_temp)
    );
endmodule
"""
    return {"Control.v": wrapper, "ControlSequence.v": SEQUENCE_HEADER + sequence + "endmodule\n",
            "SharedDatapath.v": DATA_HEADER + data + "endmodule\n"}


def main():
    if TARGET.exists():
        raise FileExistsError(f"Refusing to overwrite an existing experiment: {TARGET}")
    source_trees = ("rtl/v3", "py/uinstv3", "sim/v3", "synth/v3")
    baseline = {f"src/{name}": manifest(ROOT / "src" / name) for name in source_trees}
    selected = ("synth_artix_hash_lutram_softmac_physopt", "synth_artix_hash_reg_softmac_physopt",
                "synth_zcu104_hash_lutram_softmac", "synth_zcu104_hash_reg_softmac", "checkpoint_final")
    baseline.update({f"build/v3/{name}": manifest(ROOT / "build/v3" / name) for name in selected})
    TARGET.mkdir(parents=True)
    (TARGET / "baseline.json").write_text(json.dumps(baseline, indent=2), encoding="ascii")
    checkout = TARGET / "checkout"
    for name in source_trees:
        shutil.copytree(ROOT / "src" / name, checkout / "src" / name,
                        ignore=shutil.ignore_patterns("__pycache__"))
    original = (ROOT / "src/rtl/v3/Control/Control.v").read_text(encoding="utf-8")
    for name, contents in partition(original).items():
        (checkout / "src/rtl/v3/Control" / name).write_text(contents, encoding="utf-8")
    driver = checkout / "src/sim/v3/core_test.cpp"
    driver_text = driver.read_text(encoding="utf-8")
    for suffix in ("state", "u_uControl", "u_InstDecoder"):
        old = "u_Control__DOT__" + suffix
        assert old in driver_text
        driver_text = driver_text.replace(old, "u_Control__DOT__u_sequence__DOT__" + suffix)
    driver.write_text(driver_text, encoding="utf-8")
    (TARGET / "partition_manifest.json").write_text(json.dumps({
        "rtl_sha256": manifest(checkout / "src/rtl/v3"),
        "driver_sha256": sha(driver), "hash_out_lutram": 1, "mac_use_dsp": 0,
        "original_control_sha256": sha(ROOT / "src/rtl/v3/Control/Control.v"),
        "purpose": "Hierarchy-preserving diagnostic; not a replacement for optimized results",
    }, indent=2), encoding="ascii")
    print(checkout)


if __name__ == "__main__":
    main()
