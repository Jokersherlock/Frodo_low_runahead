#include "VFrodo.h"
#include "VFrodo___024root.h"
#include "verilated.h"
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>

static void tick(VFrodo &d) { d.clk=0; d.eval(); d.clk=1; d.eval(); }

static uint64_t host_read(VFrodo &d, unsigned bank, unsigned address) {
    d.host_bank=bank; d.host_addr=address; d.host_en=1; d.host_write=0;
    tick(d);
    if (d.host_ready) throw std::runtime_error("host read responded before two clocks");
    d.host_en=0; tick(d);
    if (!d.host_ready) throw std::runtime_error("host read missed two-clock response");
    const uint64_t value=d.host_rdata;
    tick(d);
    return value;
}

static void host_write(VFrodo &d, unsigned bank, unsigned address,
                       uint64_t value, unsigned mask) {
    d.host_bank=bank; d.host_addr=address; d.host_en=1; d.host_write=1;
    d.host_wdata=value; d.host_wstrb=mask; tick(d);
    d.host_en=0; d.host_write=0; tick(d);
}

static void check_ram_boundaries(VFrodo &d) {
    const unsigned addresses[2][16]={
        {0,511,512,1023,1024,2687,2688,4031,4032,4047,4048,4063,4079,4089,4091,4095},
        {0,511,512,1023,1024,2047,2048,2687,2688,2703,2704,2751,2752,3055,3056,3071}};
    for (unsigned bank=0;bank<2;++bank) for (unsigned address:addresses[bank]) {
        const uint64_t original=host_read(d,bank,address);
        const uint64_t pattern=0x123456789abcdef0ULL ^ (uint64_t(address)<<32) ^ bank;
        host_write(d,bank,address,pattern,255);
        host_write(d,bank,address,0,0x24);
        const uint64_t expected=pattern & ~0x0000ff0000ff0000ULL;
        if (host_read(d,bank,address)!=expected)
            throw std::runtime_error("RAM boundary byte-mask failure");
        host_write(d,bank,address,~pattern,0);
        if (host_read(d,bank,address)!=expected)
            throw std::runtime_error("RAM zero-mask write changed data");
        host_write(d,bank,address,original,255);
        if (host_read(d,bank,address)!=original)
            throw std::runtime_error("RAM boundary restore failure");
    }
}

int main(int argc, char **argv) {
    Verilated::commandArgs(argc,argv);
    if (argc<6) return 2;
    VFrodo d;
    d.host_en=0; d.host_write=0; d.host_bank=0; d.host_addr=0; d.host_wdata=0; d.host_wstrb=0;
    d.rstn=0; d.start=0; d.level=std::stoi(argv[1]); d.mode=std::stoi(argv[4]);
    d.program_start=std::stoi(argv[5]); d.program_end=std::stoi(argv[2]);
    tick(d); tick(d); tick(d); d.rstn=1; tick(d);
    check_ram_boundaries(d);
    d.start=1; tick(d); d.start=0;
    const uint64_t limit=std::stoull(argv[3]);
    uint64_t cycle=0;
    std::ofstream trace;
    std::ofstream macro_cycles("macro_cycles.csv");
    macro_cycles<<"pc,start,end\n";
    unsigned previous_pc=d.rootp->Frodo__DOT__pc;
    uint64_t pc_start=0;
    if (argc>6) trace.open(argv[6]);
    for (;cycle<limit && !d.valid;++cycle) {
        unsigned current_pc=d.rootp->Frodo__DOT__pc;
        if (current_pc!=previous_pc) {
            macro_cycles<<previous_pc<<','<<pc_start<<','<<cycle<<'\n';
            previous_pc=current_pc; pc_start=cycle;
        }
        if (trace) {
            auto *r=d.rootp;
            trace << cycle << ',' << unsigned(r->Frodo__DOT__u_Control__DOT__state)
                  << ',' << unsigned(r->Frodo__DOT__pc)
                  << ',' << unsigned(r->Frodo__DOT__u_Control__DOT__upc)
                  << ',' << r->Frodo__DOT__u_Control__DOT__uinst
                  << ',' << unsigned(r->Frodo__DOT__u_keccak__DOT__state)
                  << ',' << unsigned(r->Frodo__DOT__di_valid)
                  << ',' << unsigned(r->Frodo__DOT__hash_in)
                  << ',' << unsigned(r->Frodo__DOT__mem_wen)
                  << ',' << unsigned(r->Frodo__DOT__addr_3)
                  << ',' << r->Frodo__DOT__mem_wr_data
                  << ',' << unsigned(r->Frodo__DOT__u_Control__DOT__u_uControl__DOT__state_reg)
                  << ',' << unsigned(r->Frodo__DOT__u_Control__DOT__u_InstDecoder__DOT__state_reg)
                  << ',' << unsigned(r->Frodo__DOT__u_Control__DOT__u_InstDecoder__DOT__ID_cnt)
                  << ',' << unsigned(r->Frodo__DOT__pack_phase)
                  << ',' << unsigned(r->Frodo__DOT__keccak_ready)
                  << ',' << unsigned(r->Frodo__DOT__absorb_en)
                  << ',' << unsigned(r->Frodo__DOT__squeeze_en)
                  << ',' << unsigned(r->Frodo__DOT__ram_reset) << '\n';
        }
        tick(d);
    }
    macro_cycles<<previous_pc<<','<<pc_start<<','<<cycle<<'\n';
    bool completed=d.valid;
    tick(d);
    std::ofstream out0("out0.hex"), out1("out1.hex");
    if (completed) for (int bank=0;bank<2;++bank) {
        auto &output=bank ? out1 : out0;
        for (int i=0;i<(bank ? 3072 : 4096);++i) {
            d.host_bank=bank; d.host_addr=i; d.host_en=1; d.host_write=0; tick(d);
            d.host_en=0; tick(d);
            if (!d.host_ready) return 4;
            output<<std::hex<<std::setw(16)<<std::setfill('0')<<d.host_rdata<<'\n';
        }
    }
    std::cout << (completed ? "DONE" : "TIMEOUT") << " cycles=" << cycle << '\n';
    d.final();
    return completed ? 0 : 1;
}
