# Low-bit shared-adder MAC experiment

This document preserves the standalone experiment measurements. The shared
implementation has since been integrated into the current v3 core, with a
parameter selecting the original DSP PE. See
[the integration record](../v3/resources_softmac.md) for whole-core evidence.
The four-DSP baseline remains frozen in `build/v3/checkpoint_final`.

## Arithmetic And Interface

`src/rtl/experiments/mac_lowbit/PE_Lowbit_Shared.v` implements
`result = a*b+c mod q` using four magnitude bits and a sign bit. The interface
continues to carry `a` in an eight-bit signed byte and `b,c` in sixteen bits.
Its supported coefficient range is -15 through +15, covering all Frodo sample
ranges: +/-12, +/-10 and +/-6. This is not a general eight-bit multiplier.
Frodo-640 masks to fifteen result bits; the other levels retain sixteen bits.

| Edge | Shared first adder row | Other multiplier rows | State update |
|---|---|---|---|
| Launch, en=1 and idle | partial0 + partial1 | Add shifted partial2 and partial3 | Latch unsigned magnitude product and sign |
| Completion | c + (product XOR sign mask) + sign | Outputs unused | Latch modular result; pulse done |

The first sixteen-bit multiplier adder row is physically reused for the final
addition or subtraction. There is no separate final adder in the shared
configuration. The remaining two rows contain fourteen and thirteen useful
bits because the result is reduced modulo a power of two.

The additions are expressed as RTL arithmetic so Vivado can map the full
adder rows to native carry chains. `use_dsp="no"` prevents DSP inference.
`SHARE_ADDER=0` provides a comparison using the same narrow multiplier with a
separate final adder. The two implementations have the same external timing.

As in the selected DSP PE, launch captures a and b; c and level are consumed
on the completion edge. Busy launches are ignored. Latency and initiation
interval remain two clocks. Result holds its previous completed value on
the launch edge. Reset cancels an in-flight operation.

## Functional Evidence

Verilator 5.048 compares shared, separate and the actual selected DSP PE
against independent integer arithmetic, not just against one another.

- 10,127,011 transactions passed, with 60,763,062 checks.
- All 65,536 b values are tested for every a in [-15,15], at all three levels,
  with a varying c pattern.
- All 65,536 c values are tested for selected zero, signed and extreme products.
- Additional random tests change a,b while busy, exercise c and level sampling,
  enable timing, idle result retention, and reset cancellation.
- Before the request to stop integration, a temporary copy also passed twelve
  partial-A KEM cases: three levels times keygen, encap, valid decap and invalid
  decap; 263,864 coefficient/byte checks. Only A has two rows; real n and full
  S/E streams are retained. This did not modify the selected v3 core.

Records are in `build/mac_lowbit/unit/result.json` and
`build/mac_lowbit/kem_shared_a2/suite.json`. These are not full-size KATs.
Decapsulation retains the selected v3 ss/ss-prime comparison variation.
No speedup is claimed; no instruction scheduling was changed.

## Standalone Resource Comparison

Vivado 2024.2, four lanes, existing Macs mode/sign inputs retained, default
synthesis and implementation directives, out-of-context place and route:

| Device | Variant | Logic LUT | FF | DSP | Native Carry Cells |
|---|---|---:|---:|---:|---:|
| xc7a200tfbg484-2 | Selected DSP PE | 43 | 69 | 4 | 0 |
| xc7a200tfbg484-2 | Narrow, separate final adder | 299 | 137 | 0 | 64 CARRY4 |
| xc7a200tfbg484-2 | Narrow, shared final adder | 277 | 137 | 0 | 48 CARRY4 |
| xczu7ev-ffvc1156-2-e | Selected DSP PE | 40 | 69 | 4 | 0 |
| xczu7ev-ffvc1156-2-e | Narrow, shared final adder | 276 | 137 | 0 | 24 CARRY8 |

All configurations have zero BRAM and zero LUTRAM in the MAC itself.
The shared Artix implementation removes sixteen CARRY4 cells and 22 LUTs
relative to the separate-adder version: 25% of carry cells and 7.4% of LUTs.
The input muxes needed for sharing consume some of the saved adder logic.

Replacing four DSPs costs 234 LUTs and 68 FFs on Artix, or 236 LUTs and 68 FFs
on UltraScale+, in this standalone comparison. This is approximately
59 LUTs and 17 FFs per avoided DSP. These are not whole-core resource figures;
whole-core optimization and routing can change the delta.

## Timing Measurement

Raw out-of-context port paths are not a timing signoff: Vivado warns about
unrouted boundary connections and reports boundary hold failures. Those runs
are used for resources only. Their positive setup slack is not evidence that
the implementation meets the target clock.

`src/synth/mac_lowbit/MacsBench.v` adds identical preserved boundary registers
to both variants: 165 input FFs and 65 output FFs. Only paths outside these
registers are excluded. All MAC paths and paths from/to the boundary registers
are measured as internal register paths, with no unconstrained internal
endpoints. Resource summaries report the 230 test FFs separately.

| Registered Test | Target | DSP LUT | Shared LUT | DSP WNS | Shared WNS | Result |
|---|---|---:|---:|---:|---:|---|
| Artix-7 | 100 MHz | 43 | 277 | +4.744 ns | +3.167 ns | Both setup/hold/pulse checks pass |
| UltraScale+ | 200 MHz | 39 | 276 | +2.781 ns | +2.190 ns | Both setup/hold/pulse checks pass |

MAC FF counts remain 69 for DSP and 137 for shared, excluding the identical
230 boundary FFs. The registered UltraScale+ DSP result uses one fewer LUT
than the raw-port run, so the measured registered-boundary trade is 237 LUTs
and 68 FFs for four DSPs. All internal endpoints are constrained.

This demonstrates standalone feasibility, not timing closure in the full core.

## DSP Interpretation And Choice

Vivado's DSP mapping report shows `C+(A*B)'`, with MREG=1 and PREG=0 for the
selected PE. The RTL multiply/add phases therefore do not imply that the
final adder occupies LUTs: synthesis already uses the DSP's arithmetic path.

The soft implementation trades roughly 59 LUTs plus 17 FFs per DSP for zero
DSP use, while retaining the current two-clock schedule. It does not reduce
BRAM use or algorithm cycles. DSP has more timing margin and permits a future
initiation interval of one if the operands, feedback and microcode are arranged
accordingly. That future configuration has not been implemented or measured.

For minimum LUT/FF usage on the current FPGA, keep the DSP configuration.
For a strict zero-DSP target or sharing a device with other DSP-intensive
logic, the narrow shared implementation is a reasonable alternative. There
is no platform-independent conversion proving one resource vector is smaller.
Both meet the requested standalone device clocks, so zero DSP does not require
a slower clock at this boundary. The DSP configuration has more timing margin.
Both experimental resource points are retained. Whole-core integration and
timing measurements are recorded separately in the linked integration record.

## Reproduction

Run from the hardware repository root in WSL:

```sh
python3 src/sim/mac_lowbit/run.py unit
python3 src/sim/mac_lowbit/run.py prepare --variant shared
python3 src/sim/mac_lowbit/run.py prepare --variant separate
python3 src/sim/mac_lowbit/run.py prepare --variant dsp
```

Run Vivado from a new output directory, passing a variant, scope, device and
period to `src/synth/mac_lowbit/run.tcl`. Use scope `mac` for unregistered
resource comparison and `bench` for the registered timing test. Completed
reports have a `LOWBIT_IMPLEMENTATION_COMPLETE` marker. Summarize with
`python3 src/synth/mac_lowbit/summarize.py <run-directory> ...`.

Completed resource runs have names `synth_mac_*_r1`; timing runs have names
`bench_*`. Earlier `synth_mac_*` directories without `_r1` failed before
implementation due to a Tcl command incompatibility and are not results.
`build/mac_lowbit/baseline_rtl_sha256.json` protects all 25 selected RTL files.
