#include "Vucontrol.h"
#include "verilated.h"
#include <cstdint>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    if (argc != 6 && argc != 11) return 2;
    std::ifstream input(argv[1]);
    std::vector<uint64_t> rom(512);
    std::string line;
    unsigned index = 1;
    while (std::getline(input, line)) rom.at(index++) = std::stoull(line, nullptr, 2);
    const unsigned n = std::stoul(argv[2]);
    const unsigned rows = std::stoul(argv[3]);
    const unsigned latency = std::stoul(argv[4]);
    if (latency != 1 && latency != 2) return 2;
    Vucontrol d;
    uint64_t read_stage = 0, out_stage = 0;
    auto connect = [&]() {
        d.done = out_stage & 1;
        d.upc_up = (out_stage >> 1) & 7;
        d.upc_st = (out_stage >> 4) & 7;
    };
    auto tick = [&]() {
        connect(); d.clk = 0; d.eval();
        const unsigned address = d.upc;
        d.clk = 1; d.eval();
        out_stage = latency == 1 ? rom.at(address) : read_stage;
        read_stage = rom.at(address);
        connect(); d.eval();
    };
    d.rstn = 0; d.start_pos = 0; d.upc_start = 1;
    d.flag15to8 = 0; d.flag_clr = 0; d.lut_flag = 0;
    d.loop_0 = rows; d.loop_1 = 100; d.loop_2 = (n - 1) / 84;
    d.loop_3 = 21; d.loop_4 = ((n - 1) % 84 + 1) / 4;
    if (std::string(argv[5]) == "Matmul") {
        d.loop_0 = n; d.loop_1 = 2; d.loop_2 = 4; d.loop_3 = 0; d.loop_4 = 0;
    }
    if (argc == 11) {
        d.loop_0=std::stoul(argv[6]); d.loop_1=std::stoul(argv[7]);
        d.loop_2=std::stoul(argv[8]); d.loop_3=std::stoul(argv[9]);
        d.loop_4=std::stoul(argv[10]);
    }
    tick(); tick(); d.rstn = 1; d.start_pos = 1; tick(); d.start_pos = 0;
    uint64_t clocks = 0, writes = 0, outputs = 0, absorbs = 0, squeezes = 0;
    uint64_t accepted_macs = 0, input_bytes = 0;
    bool mac_state = false;
    for (; clocks < 50000000 && !(out_stage & 1); ++clocks) {
        writes += (out_stage >> 27) & 1;
        outputs += (out_stage >> 26) & 1;
        absorbs += (out_stage >> 30) & 1;
        squeezes += (out_stage >> 24) & 1;
        input_bytes += (out_stage >> 23) & 1;
        const bool mac_en = (out_stage >> 7) & 1;
        if (mac_state) mac_state = false;
        else if (mac_en) { ++accepted_macs; mac_state = true; }
        tick();
    }
    if (clocks == 50000000) throw std::runtime_error("v1 replay timed out");
    std::cout << "{\"n\":" << n << ",\"a_rows\":" << rows
              << ",\"rom_latency\":" << latency << ",\"cycles_to_done\":" << clocks
              << ",\"mac_groups\":" << accepted_macs << ",\"memory_writes\":" << writes
              << ",\"output_words\":" << outputs << ",\"absorbs\":" << absorbs
              << ",\"squeezes\":" << squeezes << ",\"input_raw_bytes\":" << input_bytes << "}\n";
    d.final();
}
