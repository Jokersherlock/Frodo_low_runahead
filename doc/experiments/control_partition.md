# Control / datapath resource partition

2026-10-21. Internal analysis of the selected four-lane, zero-DSP v3 core.
This experiment does not replace the optimized implementation or paper table.

## Scope and Functional Boundaries

The selected implementation uses `flatten_hierarchy rebuilt`. Its `Control`
module mixes sequencing and data processing, so its hierarchical resource
total is not the cost of pure control. This experiment mechanically partitions
that module in an isolated checkout and uses `flatten_hierarchy none`.

| Group | Included functions | Excluded functions |
|---|---|---|
| `u_sequence` | Macro fetch/PC, start/finish FSM, instruction decode, descriptor handling, parameter/loop setup, micro-PC/branches/wait, enables, A-row index counter | Row accumulation, ciphertext comparison, data selection, program ROMs, AGU |
| `u_datapath` | Existing 128-bit row accumulator, CHECK comparator and flag, operand/byte selectors, result selection, hash-byte formatting | Instruction sequencing and program storage |
| `u_AGU` | Existing address generation and address counters | Program sequencing |
| `u_inst_rom` | Existing 512 x 28 macroprogram ROM | Microprogram ROM |
| `u_micro_rom` | Existing 256 x 31 microprogram ROM | Macroprogram ROM |

Descriptor reads in `InstDecoder` select control metadata, not matrix operands.
The A-row index counter remains in sequencing and its byte formatting is in
the shared datapath. The CHECK flag remains with its comparator. These choices
are stated explicitly because a functional area partition is not unique.
The existing Bus and top-level data multiplexers remain separate groups.

No logic function, pipeline stage, instruction image, matrix capacity, Hash
source or MAC source is changed. The test driver's only changes are hierarchy
names used for optional debug tracing. The diagnostic portable ROM wrapper
uses the same non-IP mode as the selected implementation.

## Results and Evidence

The routed diagnostic gives the following control costs. LUT shares include
LUTRAM in the whole-core denominator; all LUTs in these control groups are
logic LUTs.

| Function | Artix-7 LUT / FF | LUT share | ZCU104 LUT / FF | LUT share |
|---|---:|---:|---:|---:|
| Pure sequencing and instruction control | 241 / 286 | 6.67% | 246 / 286 | 6.63% |
| Address generation | 228 / 91 | 6.31% | 255 / 91 | 6.88% |
| Sequencing plus address generation | 469 / 377 | 12.98% | 501 / 377 | 13.51% |
| Shared data processing formerly inside Control | 402 / 129 | 11.13% | 389 / 129 | 10.49% |
| Whole diagnostic core | 3,613 / 1,202 | 100% | 3,708 / 1,139 | 100% |

Pure control accounts for 23.79% / 25.11% of FFs on Artix-7 / ZCU104. Thus
its small LUT share should not be described as a universal area percentage.
The microsequencer alone is 72 / 75 LUT and 86 FF on Artix-7 / ZCU104;
the broader pure-control group also includes macro decode and descriptors.
The two program ROMs use two RAMB18 in total, separate from 14 data RAMB36.
Artix-7 additionally attributes one LUT and one FF to each ROM wrapper;
ZCU104 attributes no LUT or FF to them.

Both diagnostic runs meet their target clocks after routing: WNS +0.026 ns
at 100 MHz on Artix-7, and +0.484 ns at 200 MHz on ZCU104. The unchanged
optimized baselines remain 3,418 LUT / 1,185 FF and 3,534 LUT / 1,122 FF.
The retained-boundary diagnostics add 195 / 174 LUT and 17 / 17 FF to those
totals. Their purpose is functional attribution, not an area optimization.
These results support a modest control cost; they do not establish an area
advantage over an FSM without a comparable FSM implementation.

- [Diagnostic resource tables and baseline comparison](../../build/control_partition_20261021/summary.md)
- [Combined source, functional and implementation audit](../../build/control_partition_20261021/validation.json)
- [Functional audit](../../build/control_partition_20261021/functional_validation.json)
- [Original-source and selected-result manifest](../../build/control_partition_20261021/baseline.json)
- [Artix-7 routed hierarchy](../../build/control_partition_20261021/synth_artix/utilization_hier_route.rpt)
- [ZCU104 routed hierarchy](../../build/control_partition_20261021/synth_zcu104/utilization_hier_route.rpt)

The diagnostic uses Artix-7 `xc7a200tfbg484-2` at 10 ns and ZCU104
`xczu7ev-ffvc1156-2-e` at 5 ns, Vivado 2024.2, `AreaOptimized_high`,
`A_ROWS=0`, `HASH_OUT_LUTRAM=1`, `MAC_USE_DSP=0`, all nine programs and full RAM
capacities. There is no post-route physical refinement in this diagnostic.

Every reported percentage divides a group by the whole core **from the same
diagnostic run and stage**. LUT percentages use Total LUT, including LUTRAM;
Logic-LUT and FF percentages are additionally retained in the JSON. Program
storage is separate: 14 data RAMB36 plus two program RAMB18, or 15 RAMB36
equivalents overall. There is no meaningful single percentage combining LUT,
FF and BRAM without an explicitly chosen cost model.

Preserving hierarchy changes optimization opportunities, so these percentages
are not an exact partition of the old optimized core's 3,418/3,534 LUTs.
Do not divide new group counts by those old totals. The original optimized
figures remain the performance/resource baseline. Hierarchical LUT packing can
still prevent exact addition of resource rows after implementation.

Verilator validation preserves real n=640/976/1344 and full S/E streams, with
`A_ROWS=2`. All 12 KeyGen/Encap/valid-Decap/invalid-Decap cases match the old
selected runs' complete memory dumps, cycle counts and macroinstruction traces.
There are 263,864 value checks and 557 macroinstruction boundaries. This is
partial-A functional evidence, not a full-size standard KAT or formal proof.
The existing ss/ss-prime Decap comparison variation remains unchanged.

## Preservation and Reproduction

The preparation script refuses to overwrite an existing experiment. SHA-256
manifests cover the selected RTL, Python generators, simulation/synthesis
tools, four selected implementation trees and the frozen `checkpoint_final`.
The final audit checks all of them again. All new snapshots, reports, images
and checkpoints are under `build/control_partition_20261021`.

Scripts:

- [Prepare isolated functional partition](../../src/sim/control_partition/prepare.py)
- [Audit preservation and calculate resource shares](../../src/sim/control_partition/analyze.py)
- [Run hierarchy-preserving synthesis and implementation](../../src/synth/control_partition/run.tcl)

On a fresh experiment directory, run `prepare.py` from the hardware repository
root. In WSL run the copied simulation harness:

```sh
cd build/control_partition_20261021/checkout
python3 -B src/sim/v3/run.py kem_all --a-rows 2 --hash-buffer lutram --mac soft --combined-image --build-dir ../sim
```

Export the full-size images with the copied `export_image.py` into fresh
`synth_artix` and `synth_zcu104` directories. Run Vivado from each directory:

```powershell
& 'C:/Xilinx/Vivado/2024.2/bin/vivado.bat' -mode batch -source '../../../src/synth/control_partition/run.tcl' -tclargs '../checkout' xc7a200tfbg484-2 10.0
```

For ZCU104 substitute `xczu7ev-ffvc1156-2-e 5.0`. Finally run
`python -B src/sim/control_partition/analyze.py` from the hardware root.
An audit PASS verifies evidence consistency and preservation; target-clock
success is reported separately and is not implied by that status.
