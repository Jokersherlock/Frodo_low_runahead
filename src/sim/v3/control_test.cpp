#include "VuControl.h"
#include "verilated.h"
#include <iostream>
#include <stdexcept>

static void tick(VuControl &d) { d.clk=0; d.eval(); d.clk=1; d.eval(); }

static void exercise(VuControl &d, unsigned index, unsigned requested,
                     unsigned expected, bool packed=false, unsigned phase=0) {
    d.loop_0=requested; d.loop_1=requested; d.loop_2=requested; d.loop_3=requested;
    d.flag15to8=packed; d.pack_phase=phase; d.upc_start=17+index;
    d.start=1; tick(d); d.start=0; tick(d);
    const unsigned return_pc=d.upc;
    tick(d);
    d.upc_st=4|index; tick(d); d.upc_st=0;
    d.upc_up=4|index;
    for (unsigned remaining=expected;remaining;--remaining) {
        const unsigned before=d.upc;
        tick(d);
        const unsigned wanted=remaining>1 ? return_pc : (before+1)&255;
        if (d.upc!=wanted) throw std::runtime_error("loop branch/count mismatch");
    }
    d.upc_up=0; d.done=1; tick(d); d.done=0; tick(d);
    if (d.upc!=0) throw std::runtime_error("controller did not return to idle");
}

int main(int argc,char **argv) {
    Verilated::commandArgs(argc,argv);
    VuControl d;
    d.rstn=0; d.start=0; d.stall=0; d.done=0; d.keccak_ready=0;
    d.upc_start=0; d.upc_st=0; d.upc_up=0;
    d.loop_0=0; d.loop_1=0; d.loop_2=0; d.loop_3=0;
    d.flag15to8=0; d.pack_phase=0; d.lut_flag=0;
    tick(d); tick(d); d.rstn=1; tick(d);
    unsigned cases=0;
    for (unsigned count:{1u,2u,336u,640u,976u,1023u,1024u,1344u,2047u}) {
        exercise(d,0,count,count); ++cases;
    }
    for (unsigned index=1;index<4;++index)
        for (unsigned count:{1u,2u,21u,255u}) {
            exercise(d,index,count,count); ++cases;
        }
    for (unsigned phase:{0u,1u,13u,14u,15u}) {
        exercise(d,1,168,phase==0 || phase>=14 ? 180 : 179,true,phase); ++cases;
    }
    std::cout<<"PASS CONTROL cases="<<cases<<"; upper count bits, final branch, warm restart, packed lengths\n";
    d.final();
}
