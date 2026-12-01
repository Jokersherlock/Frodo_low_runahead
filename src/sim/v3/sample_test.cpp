#include "Vsample.h"
#include "verilated.h"
#include <cstdint>
#include <iostream>
#include <vector>

static void tick(Vsample &d) { d.clk=0; d.eval(); d.clk=1; d.eval(); }

int main(int argc,char **argv) {
    Verilated::commandArgs(argc,argv);
    const std::vector<std::vector<unsigned>> cdf={
        {4643,13363,20579,25843,29227,31145,32103,32525,32689,32745,32762,32766,32767},
        {5638,15915,23689,28571,31116,32217,32613,32731,32760,32766,32767},
        {9142,23462,30338,32361,32725,32765,32767}
    };
    Vsample d;
    d.en=0; d.rst_n=0; d.level=1; d.random_string=0; tick(d);
    for (unsigned level=1;level<=3;++level) {
        d.rst_n=0; tick(d); d.rst_n=1; d.level=level; d.en=1;
        for (unsigned raw=0;raw<65536;++raw) {
            int expected=0;
            for (unsigned threshold:cdf[level-1]) expected+=(raw>>1)>threshold;
            if (raw&1) expected=-expected;
            d.random_string=raw; tick(d);
            if (!d.valid || d.sample_out!=uint8_t(expected)) {
                std::cerr<<"sample mismatch level="<<level<<" raw="<<raw<<'\n';
                return 1;
            }
        }
        d.en=0; tick(d);
        if (d.valid) return 2;
        std::cout<<"PASS sampler level="<<level<<" exhaustive_inputs=65536\n";
    }
    d.final();
}
