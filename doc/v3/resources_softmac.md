# Shared-adder soft MAC integration

The current v3 top defaults to `MAC_USE_DSP=0`: four shared-adder low-bit MAC
lanes and zero DSPs. `MAC_USE_DSP=1` selects the preserved two-clock DSP PE.
`HASH_OUT_LUTRAM` independently selects the existing FF (0) or LUTRAM (1)
output cache. The instruction ROMs, memory layout, arithmetic row accumulator,
Hash sources and original distributed RAM are unchanged.

The small signed operand must be in [-15,15], covering Frodo's +/-12, +/-10
and +/-6 ranges. Launch captures the operands; completion consumes c and level.
The first 16-bit multiplier adder row is reused for c +/- product on completion.
Latency, initiation interval and instruction scheduling match the DSP baseline.

## Verification

Verilator 5.048 passed 12 cases with A_ROWS=2, true n=640/976/1344 and complete
S/E streams: KeyGen, Encap, valid Decap and invalid Decap at every level.
There are 263,864 coefficient/byte checks. Two additional Frodo-1344 Decap
smokes cover the FF Hash cache and the parameter selecting the DSP PE; both
match the same 521,743-clock result. The 14 runs total 329,336 checks.
The exact shared PE source previously passed 10,127,011 standalone transactions.
These are partial-A regressions, not full-size functional KATs. Decapsulation
retains the selected ss/ss-prime comparison variation.

The preserved baseline is `build/v3/checkpoint_final`. Current evidence is in
`build/v3/softmac_integration/sim`; `audit_softmac.py` checks the baseline file
manifest, allowed RTL changes, unchanged instruction/model sources and images,
current simulation/source hashes, cycle counts and macro-instruction boundaries.
Full-A cycle numbers remain inherited control-model predictions, excluding
host transfers; the MAC interface and instruction streams are unchanged.
The final `build/v3/softmac_integration/validation.json` reports PASS, with
`all_target_clocks_met=true`. All 14 runs match the control model at all 677
executed macro-instruction boundaries.

## Whole-core resources

The four fresh runs are named
`build/v3/synth_{artix,zcu104}_hash_{reg,lutram}_softmac`.
Vivado 2024.2 uses AreaOptimized_high, A_ROWS=0, all nine algorithms and full
data RAM capacities. Artix uses xc7a200tfbg484-2 at 10 ns; ZCU104 uses
xczu7ev-ffvc1156-2-e at 5 ns.

| Device / Hash output cache | Logic LUT | LUTRAM | Total LUT | FF | DSP | Data RAMB36 | Total RAMB36 eq. | WNS ns |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Artix-7 / FF | 3299 | 180 | 3479 | 2564 | 0 | 14 | 15 | +0.057 |
| Artix-7 / LUTRAM | 3010 | 408 | 3418 | 1185 | 0 | 14 | 15 | +0.011 |
| ZCU104 / FF | 3286 | 198 | 3484 | 2466 | 0 | 14 | 15 | +0.405 |
| ZCU104 / LUTRAM | 3000 | 534 | 3534 | 1122 | 0 | 14 | 15 | +0.318 |

All four selected reports pass setup, hold and pulse-width checks with zero
failing endpoints. No LUTRAM is inferred outside Keccak. FF output caches
retain 1357 FFs and zero LUTRAM/SRL; the original state RAM source and
connections are unchanged.

The initial Artix FF and LUTRAM routes had WNS -0.061 ns and -0.408 ns.
One post-route `phys_opt_design -directive AggressiveExplore` followed by
`route_design -directive Explore` closed each at the original 10 ns clock,
without RTL changes. Their selected directories append `_physopt` to the
run names above. The original runs and their failing reports are retained.
ZCU104 uses the unrefined runs. Artix's positive margin is small, especially
the LUTRAM variant; these are OOC internal-clock measurements, not board or
external-interface timing signoff. No board wrapper or bitstream was tested.

Relative to the preserved four-DSP baseline under the same devices, clocks
and synthesis directive, the whole-core trade is:

| Device / Hash output cache | Logic LUT increase | FF increase | DSP change |
|---|---:|---:|---:|
| Artix-7 / FF | +217 | +374 | -4 |
| Artix-7 / LUTRAM | +224 | +340 | -4 |
| ZCU104 / FF | +219 | +278 | -4 |
| ZCU104 / LUTRAM | +180 | +260 | -4 |

LUTRAM and BRAM counts do not change. These FF increases exceed the isolated
MAC delta of 68 because whole-core mapping changes too: for example, the
Artix LUTRAM run's rebuilt `u_mem1_ram` hierarchy reports 277 FFs versus 5 in
the baseline, although its RTL is identical. Use whole-core numbers in the
paper. Zero DSP is an alternative resource trade, not proof of lower total
FPGA area. Algorithm cycles and target clock frequencies remain unchanged.

## Reproduction

From the hardware repository root in WSL:

```sh
python3 src/sim/v3/run.py kem_all --a-rows 2 --hash-buffer lutram --combined-image --mac soft --build-dir build/v3/softmac_integration/sim
python3 src/sim/v3/run.py decap --n 1344 --a-rows 2 --hash-buffer reg --combined-image --mac soft --build-dir build/v3/softmac_integration/sim
python3 src/sim/v3/run.py decap --n 1344 --a-rows 2 --hash-buffer lutram --combined-image --mac dsp --build-dir build/v3/softmac_integration/sim
```

Generate full-size images with `src/py/uinstv3/export_image.py`, then invoke
`src/synth/v3/run.tcl` from each fresh output directory. Its arguments are
part, period, synthesis directive, HASH_OUT_LUTRAM and MAC_USE_DSP, in that
order. Use `0` as the final argument for the soft implementation.
For Artix, run `src/synth/v3/refine_softmac.tcl` from a second fresh directory,
passing the completed initial run directory as its only argument.
Summarize completed runs with `src/synth/v3/summarize.py`, then run
`python3 src/sim/v3/audit_softmac.py` to write the combined validation record.
