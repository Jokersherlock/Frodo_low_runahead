#include "Vkeccak.h"
#include "verilated.h"
#include <algorithm>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

static uint64_t cycles = 0;
static void tick(Vkeccak &d) {
    d.clk = 0; d.eval(); d.clk = 1; d.eval(); ++cycles;
}
static std::vector<uint8_t> unhex(const std::string &s) {
    std::vector<uint8_t> v;
    if (s == "-") return v;
    for (size_t i=0; i<s.size(); i+=2) v.push_back(std::stoul(s.substr(i,2),nullptr,16));
    return v;
}
static void ready(Vkeccak &d, const std::string &label) {
    unsigned timeout=0;
    while (!d.keccak_ready) {
        tick(d);
        if (++timeout>250) throw std::runtime_error("hash timeout: " + label);
    }
}
int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    if (argc!=2) return 2;
    try {
        Vkeccak d;
        d.clk=0; d.rst=1; d.di_valid=0; d.squeeze_en=0; d.absorb_en=0;
        d.ram_reset=0; d.dout_en=0; d.flag15to8=0; d.Hash_in_=0; d.di_len=0;
        tick(d); tick(d); d.rst=0; tick(d);
        if (d.Hash_16out!=0) throw std::runtime_error("output cache exposed data after reset");
        std::ifstream input(argv[1]);
        if (!input) throw std::runtime_error("cannot read vectors");
        unsigned lev, count=0;
        std::string name, msghex, outhex;
        while (input >> name >> lev >> msghex >> outhex) {
            const auto msg=unhex(msghex), expected=unhex(outhex);
            const size_t rate=lev ? 136 : 168;
            d.Hash_lev=lev;
            if (count) {
                d.ram_reset=1; tick(d); d.ram_reset=0;
                unsigned timeout=0;
                while (!d.Hash_ready) {
                    tick(d);
                    if (++timeout>20) throw std::runtime_error("reset timeout");
                }
                tick(d);
            }
            size_t offset=0;
            uint64_t absorb_latency=0, squeeze_latency=0;
            do {
                const size_t size=std::min(rate,msg.size()-offset);
                d.di_len=size*8;
                for (size_t i=0;i<size;++i) {
                    d.di_valid=1; d.Hash_in_=msg[offset+i]; tick(d);
                }
                d.di_valid=0; tick(d); tick(d);
                const auto start=cycles;
                d.absorb_en=1; tick(d); d.absorb_en=0;
                ready(d,name); absorb_latency=cycles-start;
                offset+=size;
                if (size<rate) break;
            } while (offset<=msg.size());
            std::vector<uint8_t> actual;
            while (actual.size()<expected.size()) {
                const size_t size=std::min(rate,expected.size()-actual.size());
                for (size_t i=0;i<size;i+=2) {
                    d.eval();
                    actual.push_back(d.Hash_16out & 255);
                    if (i+1<size) actual.push_back(d.Hash_16out >> 8);
                    d.dout_en=1; tick(d); d.dout_en=0;
                }
                if (actual.size()<expected.size()) {
                    const auto start=cycles;
                    d.squeeze_en=1; tick(d); d.squeeze_en=0;
                    ready(d,name); squeeze_latency=cycles-start;
                }
            }
            if (actual!=expected) {
                size_t i=0; while (i<actual.size() && actual[i]==expected[i]) ++i;
                throw std::runtime_error(name + " mismatch at byte " + std::to_string(i)
                    + " actual="+std::to_string(actual[i])+" expected="+std::to_string(expected[i]));
            }
            if (absorb_latency!=204 || squeeze_latency!=202)
                throw std::runtime_error(name+" fixed permutation latency changed");
            std::cout << "PASS " << name << " in=" << msg.size() << " out=" << actual.size()
                      << " absorb_to_ready=" << absorb_latency
                      << " squeeze_to_ready=" << squeeze_latency << '\n';
            ++count;
        }
        d.rst=1; tick(d);
        if (d.Hash_16out!=0) throw std::runtime_error("output cache exposed stale data during warm reset");
        d.rst=0; tick(d);
        if (d.Hash_16out!=0) throw std::runtime_error("output cache exposed stale data after warm reset");
        std::cout << "PASS hash cases=" << count << " cycles=" << cycles << " reset_masking=PASS\n";
        d.final();
    } catch (const std::exception &e) { std::cerr << e.what() << '\n'; return 1; }
}
