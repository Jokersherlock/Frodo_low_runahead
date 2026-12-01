#include "VMacLowbitTest.h"
#include "verilated.h"
#include <cstdint>
#include <iostream>
#include <stdexcept>

static uint64_t transactions = 0;
static uint64_t checks = 0;
static uint32_t random_state = 0x6d2b79f5;

static uint32_t random_word() {
    random_state ^= random_state << 13;
    random_state ^= random_state >> 17;
    random_state ^= random_state << 5;
    return random_state;
}

static void tick(VMacLowbitTest &d) {
    d.clk = 0; d.eval();
    d.clk = 1; d.eval();
}

static void require(bool condition, const char *message) {
    ++checks;
    if (!condition) throw std::runtime_error(message);
}

static void idle(VMacLowbitTest &d) {
    const unsigned previous = d.result_shared;
    d.en = 0; tick(d);
    require(!d.done_shared && !d.done_separate && !d.done_dsp, "idle done pulse");
    require(d.result_shared == previous && d.result_separate == previous &&
            d.result_dsp == previous, "idle result changed");
}

static void transaction(VMacLowbitTest &d, int a, unsigned b, unsigned c,
                        unsigned level, bool stress = false) {
    const unsigned previous = d.result_shared;
    d.a = uint8_t(a); d.b = b; d.c = stress ? c ^ 0xaaaa : c;
    d.level = stress ? 1 + level % 3 : level;
    d.en = 1; tick(d);
    require(!d.done_shared && !d.done_separate && !d.done_dsp, "early done");
    require(d.result_shared == previous && d.result_separate == previous &&
            d.result_dsp == previous, "launch changed result");
    // Only c and level are consumed on the completion edge, matching v3.
    d.a = uint8_t(-a); d.b = b ^ 0xffff; d.c = c; d.level = level;
    d.en = stress ? transactions & 1 : 1;
    tick(d);
    const unsigned mask = level == 1 ? 0x7fff : 0xffff;
    const unsigned expected = unsigned(int64_t(a) * b + c) & mask;
    require(d.done_shared && d.done_separate && d.done_dsp, "missing done");
    if (d.result_shared != expected || d.result_separate != expected || d.result_dsp != expected) {
        std::cerr << "a=" << a << " b=" << b << " c=" << c << " level=" << level
                  << " expected=" << expected << " shared=" << d.result_shared
                  << " separate=" << d.result_separate << " dsp=" << d.result_dsp << '\n';
        throw std::runtime_error("multiply/add mismatch");
    }
    checks += 3;
    ++transactions;
}

static void reset(VMacLowbitTest &d) {
    d.rstn = 0; d.en = 0; tick(d); tick(d);
    require(!d.done_shared && !d.done_separate && !d.done_dsp, "reset done");
    require(!d.result_shared && !d.result_separate && !d.result_dsp, "reset result");
    d.rstn = 1;
    idle(d);
}

int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    VMacLowbitTest d;
    d.a = 0; d.b = 0; d.c = 0; d.level = 1;
    reset(d);
    for (unsigned level = 1; level <= 3; ++level) {
        for (int a = -15; a <= 15; ++a) {
            for (unsigned b = 0; b < 65536; ++b) {
                const unsigned c = (b * 40503u + unsigned(a + 15) * 7919u) & 0xffff;
                transaction(d, a, b, c, level);
            }
            idle(d);
        }
        for (int a : {-12, -1, 0, 1, 12}) {
            for (unsigned b : {0u, 1u, 0x8000u, 0xffffu}) {
                for (unsigned c = 0; c < 65536; ++c)
                    transaction(d, a, b, c, level, true);
            }
        }
    }
    for (unsigned i = 0; i < 100000; ++i) {
        transaction(d, int(random_word() % 31) - 15, random_word() & 0xffff,
                    random_word() & 0xffff, 1 + random_word() % 3, true);
        if ((i & 255) == 0) idle(d);
    }
    for (unsigned level = 1; level <= 3; ++level) {
        d.a = uint8_t(-12); d.b = 0xffff; d.c = 0x7fff; d.level = level;
        d.en = 1; tick(d);
        reset(d);
        idle(d); idle(d);
        transaction(d, -12, 0xffff, 0xffff, level);
    }
    d.final();
    std::cout << "{\"status\":\"PASS\",\"transactions\":" << transactions
              << ",\"checks\":" << checks
              << ",\"variants\":[\"shared\",\"separate\",\"dsp\"],"
              << "\"a_range\":[-15,15],\"levels\":[640,976,1344]}\n";
}
