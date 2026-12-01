#include "VEncode.h"
#include "verilated.h"
#include <cstdint>
#include <iostream>
#include <random>

static void tick(VEncode &d) { d.clk=0; d.eval(); d.clk=1; d.eval(); }

int main(int argc, char **argv) {
    Verilated::commandArgs(argc,argv);
    VEncode d;
    std::mt19937_64 random(0x66726f646fULL);
    unsigned checks=0;
    for (unsigned level=1;level<=3;++level) {
        const unsigned bits=level+1, mask=(1u<<bits)-1;
        const unsigned shift=level==3 ? 12 : 13;
        d.rstn=0; d.level=level; d.clr=0; d.load_en=0; d.consume_en=0;
        tick(d); d.rstn=1; tick(d);
        for (unsigned block=0;block<128;++block) {
            const uint64_t message=block==0 ? 0 : block==1 ? ~uint64_t(0) : random();
            if (block%7==0) { d.clr=1; tick(d); d.clr=0; }
            for (unsigned word=0;word<bits;++word) {
                d.data_in=message>>(16*word); d.load_en=1; tick(d);
            }
            d.load_en=0; tick(d);
            for (unsigned index=0;index<16;++index) {
                const unsigned expected=((message>>(bits*index))&mask)<<shift;
                if (d.dout16!=expected) {
                    std::cerr<<"Encode mismatch level="<<level<<" block="<<block
                             <<" symbol="<<index<<" expected="<<expected
                             <<" got="<<d.dout16<<'\n';
                    return 1;
                }
                ++checks;
                d.consume_en=1; tick(d); d.consume_en=0; tick(d); tick(d);
            }
            if (d.dout16!=0) { std::cerr<<"Encode exhausted buffer not zero\n"; return 1; }
        }
    }
    std::cout<<"PASS Encode: "<<checks<<" symbols, all levels and 16-bit crossings\n";
    d.final();
}
