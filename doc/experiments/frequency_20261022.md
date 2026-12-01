# Artix-7 frequency optimization, 2026-10-22

## Scope

The selected v3 RTL and the manuscript table are not modified by this experiment.
The frozen reference is
`build/v3/synth_artix_hash_lutram_softmac_physopt`: four soft-MAC lanes,
LUTRAM Hash output cache, all nine programs and full memory capacity.
The device remains xc7a200tfbg484-2, Vivado 2024.2.
All new outputs are under `build/frequency_20261022`.

These are OOC internal-clock results. Host I/O timing, a board wrapper,
bitstreams and board operation are not validated. New runs explicitly assume
the clock source BUFGCTRL_X0Y0; the old result omitted HD.CLK_SRC.

## Changes

`src/synth/frequency_20261022/run.tcl` reads a generated XDC before synthesis,
instead of creating the clock after synthesis. It uses Explore placement and
routing, with AggressiveExplore physical optimization before and after routing.
Both routed stages, their resource reports and 30 setup paths are preserved.
`recheck.tcl` changes only timing constraints on an existing routed checkpoint.
`audit.py` verifies source/image hashes, functional evidence and all three
timing checks rather than treating an estimated Fmax as a passed clock.

The isolated candidate
`src/rtl/experiments/frequency_20261022/PE_Lowbit_Shared.v` balances the four
partial-product additions. The two upper partial products are added in parallel
with the shared first row, then the two sums are combined. The previous
implementation serially added each remaining partial product. Both expressions
compute the same product modulo 2^16. The shared final accumulation adder,
two-clock interface, reset behavior and coefficient range are preserved.
No Hash, memory, controller, microprogram or cycle-model source is changed.

## Functional Verification

The candidate is tested in `build/frequency_20261022/balanced_workspace`.

- Existing MAC test: 10,127,011 transactions and 60,763,062 checks pass.
  It exhausts all 16-bit multiplier operands for every coefficient in [-15,15]
  at all three parameter levels, plus accumulation, reset and interface cases.
- Existing full-core partial-A regression: 12 cases, 263,864 coefficient/byte
  checks pass. It covers KG, Enc, valid Dec and invalid Dec for 640/976/1344.
- All twelve cycle totals match the selected soft-MAC baseline. The audit also
  checks every executed macroinstruction boundary against the control model.
- These are not full-size functional KATs. Full-A latency remains an inherited
  control-model estimate excluding host transfers; the instruction images and
  the MAC interface schedule do not change.

## Implementation Results

LUT totals include LUTRAM. BRAM is in equivalent 36-Kb blocks and includes
one program BRAM36 equivalent in addition to fourteen data BRAM36s.

| Circuit / run | Target MHz | Total LUT | FF | DSP | BRAM36 eq. | WNS ns | WHS ns | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Frozen reference, unspecified OOC clock source | 100 | 3418 | 1185 | 0 | 15 | +0.011 | +0.091 | Pass under old model |
| Same reference, specified clock source | 100 | 3418 | 1185 | 0 | 15 | -0.151 | +0.020 | Setup fails |
| Same reference, specified clock source | 98 | 3418 | 1185 | 0 | 15 | +0.053 | +0.020 | All checks pass |
| Unchanged RTL, Default synthesis, initial route | 125 | 3998 | 1365 | 0 | 15 | -0.929 | +0.113 | Setup fails |
| Unchanged RTL, Default synthesis, refined route | 125 | 3999 | 1365 | 0 | 15 | -0.831 | +0.113 | Setup fails |
| Balanced MAC, AreaOptimized_high, initial route | 125 | 3709 | 1337 | 0 | 15 | -0.331 | +0.137 | Setup fails |
| Balanced MAC, AreaOptimized_high, refined route | 125 | 3709 | 1337 | 0 | 15 | -0.210 | +0.137 | Setup fails |
| Balanced MAC, initial route rechecked | 120 | 3709 | 1337 | 0 | 15 | +0.002 | +0.137 | All checks pass |
| Balanced MAC, initial route rechecked | 118 | 3709 | 1337 | 0 | 15 | +0.144 | +0.137 | All checks pass |
| **Balanced MAC, refined route rechecked (selected)** | **120** | **3709** | **1337** | **0** | **15** | **+0.123** | **+0.137** | **All checks pass** |

The unchanged-RTL trial's refined setup estimate is about 113.24 MHz, but
125 MHz fails and that estimate is not a verified operating frequency.
It increases LUT use by 17.0%, so this run alone is not a compelling replacement.

The specified-clock reference check changes clock skew sufficiently to make
the original 100 MHz constraint fail. Its worst path is now from the macro-ROM
output to a soft-MAC product register, with 9.874 ns of data delay and about
-0.300 ns clock skew. The original estimate of 100.11 MHz applied only to
the old unspecified-clock model. Comparisons must keep clock modeling aligned.

## Selected Result and Tradeoff

The selected result is
`build/frequency_20261022/balanced120_refined_recheck/routed.dcp`.
It preserves the refined placement and routing from `balanced125_area/routed.dcp`
and rechecks that circuit at an 8.333333 ns period with the same explicit OOC
clock source. Setup WNS is +0.123 ns, hold WHS is +0.137 ns and pulse-width
WPWS is +3.036 ns. All three checks have zero failing endpoints; there are
zero unconstrained internal endpoints. This is a verified 120 MHz OOC result,
not a board operating-frequency measurement.

The total is 3301 logic LUTs plus 408 LUTRAMs, 1337 FFs, zero DSPs and fifteen
BRAM36 equivalents. Relative to the frozen reference, this costs 291 LUTs
(+8.5%) and 152 FFs (+12.8%); DSP and BRAM counts do not change. Under the
consistent specified-clock model, the verified frequency increases from
98 to 120 MHz (+22.45%) and estimated latency decreases by 18.33%. Relative
to the manuscript's previous nominal 100 MHz, the frequency is 20% higher
and the estimated latency is 16.67% lower, but the old 100 MHz result passed
only under its original clock model.

The refined circuit still fails at 125 MHz with WNS -0.210 ns. The fixed-route
setup estimate is about 121.8 MHz; it is not a verified operating frequency.
The selected 120 MHz recheck supersedes the initial-route 120/118 MHz checks.
These runs combine arithmetic reassociation, pre-synthesis clock constraints,
synthesis directives and physical optimization. They are not a controlled
single-factor ablation, so the entire gain cannot be attributed to the MAC
expression change alone.

## Latency Estimates

No algorithm, instruction image or interface schedule changes. The following
full-A cycle totals are inherited from
`build/v3/softmac_integration/validation.json` (`full_A_cycle_predictions`).
Times are cycle totals divided by 120 MHz, excluding host transfers; they
are control-model predictions, not full-size simulation or board measurements.

| Parameter n | KG cycles | Enc cycles | Dec cycles | KG ms | Enc ms | Dec ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 640 | 2926722 | 2993931 | 3061256 | 24.39 | 24.95 | 25.51 |
| 976 | 6691269 | 6798762 | 6906562 | 55.76 | 56.66 | 57.55 |
| 1344 | 12445047 | 12592171 | 12739311 | 103.71 | 104.93 | 106.16 |

## Remaining Critical Path

The refined 125 MHz timing report identifies the worst path as
`u_AGU/addr_0_reg[15]` through operand selection and the soft multiplier to
`u_Macs/u_pe_0/soft_mac.u_pe/product_reg[15]`. The data path is 8.189 ns:
2.794 ns logic (34.117%) and 5.395 ns routing (65.883%), with thirteen logic
levels including four CARRY4s. Clock skew is -0.044 ns. Other leading paths
include Hash output-cache selection into MAC product registers. Further
improvements would need to address operand-selection depth and physical
locality; Keccak is not the sole current bottleneck.

The candidate remains isolated under `src/rtl/experiments/frequency_20261022`.
A final SHA256 comparison confirms all 27 main `src/rtl/v3` source files still
match the frozen reference. The manuscript and its bilingual notes have not
been edited by this experiment.

## Evidence

- `build/frequency_20261022/original100_clock_recheck_v2/experiment.json`
- `build/frequency_20261022/original98_clock_recheck/experiment.json`
- `build/frequency_20261022/timing125_default/experiment.json`
- `build/frequency_20261022/balanced_workspace/build/mac_lowbit/unit/result.json`
- `build/frequency_20261022/balanced_workspace/build/frequency_kem/`
- `build/frequency_20261022/balanced125_area/experiment.json`
- `build/frequency_20261022/balanced125_area/critical_paths.rpt`
- `build/frequency_20261022/balanced120_initial_recheck/experiment.json`
- `build/frequency_20261022/balanced118_initial_recheck/experiment.json`
- `build/frequency_20261022/balanced120_refined_recheck/experiment.json`
- `build/frequency_20261022/balanced120_refined_recheck/timing_route.rpt`
- `build/frequency_20261022/balanced120_refined_recheck/utilization_route.rpt`
- `build/frequency_20261022/balanced120_refined_recheck/routed.dcp`

All listed experiment manifests have audit status `VERIFIED`, meaning source
provenance, reports and applicable functional evidence were checked. Timing
acceptance is recorded separately in each stage's `timing_met` field; an
audited failing 125 MHz run is not a timing pass.

Failed startup/command attempts are retained separately and do not count as
implementation results. In particular, `original100_clock_recheck` stopped
before reporting timing; the successful retry is the `_v2` directory.
