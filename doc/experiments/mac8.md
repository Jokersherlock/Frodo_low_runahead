# Eight-lane shared-adder soft MAC experiment

This experiment doubles the number of two-clock soft MAC lanes from four to
eight. It is isolated from the selected four-lane v3 sources. The overlay is
`src/rtl/experiments/mac8`; its prepared runnable checkout is
`build/mac8/checkout`. The original `src/rtl/v3`, Python generators, simulation
driver, synthesis scripts and frozen baselines are protected by SHA-256
manifests. Hash sources, including the original distributed RAM, are identical.

## Datapath and memory contract

`Macs8` contains two original four-lane `Macs` instances, each using the verified
shared-adder `PE_Lowbit_Shared`. Group 0 launches on one clock and group 1 on the
next. Each PE still has latency two and initiation interval two; the groups
share the existing 64-bit operand and completion paths. The throughput becomes
four coefficient products per clock during the launch burst. This is eight
physical lanes with staggered launches, not eight new products every clock.

The completing group consumes the live c input. `commit` and `commit_half`
identify its result, so no 128-bit result drain buffer is added. The existing
128-bit arithmetic row accumulator remains. A one-bit register remembers the
previous launch half to select its feedback independently of the current
writeback half.

The original data-bank layout and capacities remain: RAM0 is 4096 x 64 and
RAM1 is 3072 x 64, totaling 14 RAMB36 equivalents. There is no matrix relocation,
no new S/B operand cache and no operand read serialization to resolve conflicts.
Existing RAM output pipeline registers remain in use. No new LUTRAM is used
outside the original Hash module and its selectable output cache.

For right AMATMUL (`S'A + E'`), RAM1 port B streams the old accumulator and
port A writes completed 64-bit words. Eight consecutive launches produce eight
consecutive writes two clocks later. S is fetched through the separate bank.
For left AMATMUL and MATMUL, the existing row accumulator holds the two output
halves; only the final row flush writes them to RAM.

`AGU8` retains the original AGU for nonmatrix operations and SHAKE seed input.
Small matrix address counters independently look ahead to the read and write
pipelines. At a SHAKE block boundary, these counters rebase to the logical
coefficient index while SHAKE is running. The base AGU receives an inactive
opcode during matrix execution. All original top-level RAM/port assertions
remain enabled in Verilator.

## Instruction and microinstruction changes

Macroinstructions remain 28 bits, with all nine KEM programs in the same
512-word ROM capacity. The combined macroinstruction image is bit-for-bit
identical to the four-lane image: each inner-loop iteration still covers
four A coefficients, with fewer microinstructions. The micro-ROM changes
from 31 to 32 bits per word,
retaining 256 entries and one RAMB18. Used entries decrease from 223 to 199.
Total instruction storage remains two RAMB18s, or one RAMB36 equivalent.

The microinstruction fields are:

| Bits | Field | Meaning |
|---|---|---|
| 0 | DONE | Complete macroinstruction |
| 3:1 | UPC_ST | Save micro-loop entry |
| 6:4 | UPC_UP | Conditional micro-loop branch |
| 10:7 | ADDR_CLR | Clear/initialize four address streams |
| 14:11 | ADDR_ADD | Advance four address streams |
| 15 | MACS_EN | Launch the selected MAC group |
| 16 | DI_VALID | Hash input byte valid |
| 17 | EX_EN | Start Hash execution |
| 18 | RAM_RESET | Reset Hash input RAM state |
| 19 | DOUT_EN | Consume Hash output |
| 20 | STALL | Wait for Hash completion |
| 21 | MEM_WEN | Ordinary write or row flush |
| 23:22 | A_INDEX | Existing Hash input selection; bit 22 also selects matrix MAC group |
| 24 | LOAD_EN | Load encoding/decoding state |
| 25 | CONSUME_EN | Consume encoding/decoding state |
| 26 | CMP_CLEAR | Clear comparison state |
| 27 | CMP_ACCUM | Accumulate comparison result |
| 29:28 | ROW_OP | Existing arithmetic row state operation |
| 30 | PREFETCH_R0 | Existing MATMUL operand lookahead |
| 31 | ROW_END | New: advance matrix output row and reset its address counters |

`A_INDEX[0]` selects group 0 or 1 only for matrix launches. Its existing Hash
seed-byte interpretation is retained on input steps. Nonmatrix arithmetic
uses group 0. In a matrix instruction, result writeback follows `commit` rather
than requiring a separate write microinstruction for every product group.
Row-accumulating instructions still use the explicit two-word row flush.

The steady matrix loop covers four A coefficients in nine clocks:

| Phase | Launch | S lookahead advance | Right-AMATMUL c advance | Mode-1 MATMUL B advance |
|---:|---|---|---|---|
| 0 | coefficient 0, low half | no | yes | yes |
| 1 | coefficient 0, high half | yes | yes | yes |
| 2 | coefficient 1, low half | no | yes | yes |
| 3 | coefficient 1, high half | yes | yes | yes |
| 4 | coefficient 2, low half | no | yes | yes |
| 5 | coefficient 2, high half | yes | yes | no |
| 6 | coefficient 3, low half; request loop branch | no | no | yes |
| 7 | coefficient 3, high half; branch delay | no | yes | yes |
| 8 | prefetch; branch delay | yes | yes | yes |

There is an initial read warmup before the loop. AMATMUL consumes A at phases
1, 3, 5 and 7. Completion is two clocks after launch; the last high-half commit
can overlap phase 0 of the next iteration, or the low-half row flush after the
last iteration. This is why launch-half, feedback-half and writeback-half
controls must remain separate. The original four-lane loop takes 17 clocks
for the same four A coefficients.

## Functional and timing-model verification

Verilator 5.048 passes 84 cases, totaling 1,820,368 coefficient/byte checks:

| Set | Cases | Coverage |
|---|---:|---|
| Matrix, A_ROWS=2 | 12 | Three levels x left/right AMATMUL and both MATMUL forms |
| KEM, A_ROWS=2 | 48 | Three levels x KG/Enc/valid Dec/invalid Dec x two inputs x two Hash caches |
| KEM, A_ROWS=1 | 12 | Three levels x four KEM paths |
| KEM, A_ROWS=3 | 12 | Three levels x four KEM paths |

Only the generated A row count is reduced. The actual n values and full S/E
streams remain. These are partial-A regressions, not full-size functional KATs.
Decapsulation retains the selected ss/ss-prime comparison variation.

The control model matches RTL at all 3354 executed macroinstruction boundaries.
For three A_ROWS=3 Decap cases, a second run with fast-forward disabled also
matches every model event and cycle count. Input changes, valid/invalid Decap
and Hash output-cache choice do not change the relevant KEM cycle counts.
The model includes both two-clock completion pipelines and their state in its
fast-forward key; it does not compute Keccak or matrix arithmetic.

A_ROWS=2 combined-image RTL cycle counts are:

| n | KeyGen | Encap | Decap, valid or invalid |
|---:|---:|---:|---:|
| 640 | 96,546 | 153,515 | 210,600 |
| 976 | 161,565 | 253,442 | 345,626 |
| 1344 | 222,103 | 347,723 | 473,359 |

Full-A counts below are control-model predictions, excluding host transfers.
The four-lane model applies to both the selected soft MAC and the earlier DSP
baseline, which have identical latency and instruction schedules.

| n | Algorithm | Four-lane cycles | Eight-lane cycles | Reduction |
|---:|---|---:|---:|---:|
| 640 | KeyGen | 2,926,722 | 2,107,522 | 28.0% |
| 640 | Encap | 2,993,931 | 2,164,491 | 27.7% |
| 640 | Decap | 3,061,256 | 2,221,576 | 27.4% |
| 976 | KeyGen | 6,691,269 | 4,786,117 | 28.5% |
| 976 | Encap | 6,798,762 | 4,877,994 | 28.3% |
| 976 | Decap | 6,906,562 | 4,970,178 | 28.0% |
| 1344 | KeyGen | 12,445,047 | 8,832,375 | 29.0% |
| 1344 | Encap | 12,592,171 | 8,957,995 | 28.9% |
| 1344 | Decap | 12,739,311 | 9,083,631 | 28.7% |

## Implementation results

Implementation reports are in
`build/mac8/synth_{artix,zcu104}_hash_{reg,lutram}`. All runs use Vivado 2024.2,
AreaOptimized_high, A_ROWS=0, the complete nine-program image and full data RAM
capacities. Artix uses xc7a200tfbg484-2 at 10 ns; ZCU104 uses
xczu7ev-ffvc1156-2-e at 5 ns. A failed target is not an achieved clock.

| Device / Hash output cache | Logic LUT | LUTRAM | Total LUT | FF | DSP | Data RAMB36 | Total RAMB36 eq. | WNS ns | Target met |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Artix-7 / FF | 3821 | 180 | 4001 | 2818 | 0 | 14 | 15 | -1.048 | no |
| Artix-7 / LUTRAM | 3539 | 408 | 3947 | 1489 | 0 | 14 | 15 | -0.315 | no |
| ZCU104 / FF | 3799 | 198 | 3997 | 2703 | 0 | 14 | 15 | +0.205 | yes |
| ZCU104 / LUTRAM | 3516 | 534 | 4050 | 1488 | 0 | 14 | 15 | +0.104 | yes |

The Artix LUTRAM row uses `_physopt`: one post-route AggressiveExplore pass
followed by Explore routing improves WNS from -0.875 ns to -0.315 ns, but does
not close timing. Its original route has 3520 logic LUTs. The attempted Artix
FF refinement exits during phys_opt_design with Windows exception 0xC0000374
(process exit -1073740940), so its incomplete result is excluded. Its log and
failure record are retained in `synth_artix_hash_reg_physopt`; the FF table row
uses the completed initial route. Neither ZCU104 row requires refinement.

Relative to the selected four-lane soft MAC under the same device, clock and
Hash-cache choice:

| Device / Hash output cache | Logic LUT increase | FF increase | Total LUT increase |
|---|---:|---:|---:|
| Artix-7 / FF | +522 | +254 | 15.0% |
| Artix-7 / LUTRAM | +529 | +304 | 15.5% |
| ZCU104 / FF | +513 | +237 | 14.7% |
| ZCU104 / LUTRAM | +516 | +366 | 14.6% |

LUTRAM, BRAM and DSP counts are unchanged. Total LUT includes LUTRAM; it is not
a weighted FPGA-area metric. Whole-core deltas include synthesis remapping of
unchanged modules as well as the extra MAC lanes and control logic.

Both FF Hash output caches retain 1357 FFs with zero LUTRAM/SRL. No LUTRAM is
inferred outside Keccak, and original state-RAM source and connections are
unchanged. These are OOC internal-clock measurements, not board or external-I/O
timing signoff. No board wrapper or bitstream was tested.

At the verified ZCU104 200 MHz clock, the predicted 27.4%-29.0% cycle reduction
is also the predicted core execution-time reduction. For example, Frodo-1344
Decap changes from 63.697 ms to 45.418 ms, excluding host transfers. The same
claim cannot be made at Artix's original 100 MHz target because timing fails.
No lower Artix operating frequency has been implemented or verified.

The eight-lane variant is a useful performance option on ZCU104: roughly 15%
more total LUTs reduces predicted execution time by roughly 28%, while DSP and
BRAM remain fixed. The four-lane variant remains the lower-resource choice and
the only one of these two implementations currently meeting the Artix target.
Keep the experiment isolated until a deliberate selection is made; it does
not replace the selected four-lane design.

## Reproduction and evidence

From the hardware repository root in WSL, prepare the isolated checkout once:

```sh
python3 src/sim/mac8/run.py
```

Run the existing simulation harness from that checkout, not the selected v3:

```sh
python3 build/mac8/checkout/src/sim/v3/run.py matrix_suite --a-rows 2 --mac soft --build-dir build/mac8/matrix_a2
python3 build/mac8/checkout/src/sim/v3/run.py kem_all --a-rows 2 --cases 2 --hash-buffer lutram --combined-image --mac soft --build-dir build/mac8/kem_a2
python3 build/mac8/checkout/src/sim/v3/run.py kem_all --a-rows 2 --cases 2 --hash-buffer reg --combined-image --mac soft --build-dir build/mac8/kem_a2
python3 build/mac8/checkout/src/sim/v3/run.py kem_all --a-rows 1 --combined-image --mac soft --build-dir build/mac8/boundary_a1
python3 build/mac8/checkout/src/sim/v3/run.py kem_all --a-rows 3 --combined-image --mac soft --build-dir build/mac8/boundary_a3
python3 build/mac8/checkout/src/py/uinstv3/cycle_model.py full --output build/mac8/timing/full_cycles.json
python3 src/sim/mac8/audit.py --functional-only
```

Generate full-size images with the experimental `export_image.py`, passing
fresh implementation directories. Invoke experimental `src/synth/v3/run.tcl`
from each directory, with arguments part, period, AreaOptimized_high,
HASH_OUT_LUTRAM and 0. A physical refinement, if present, uses the selected
`src/synth/v3/refine_softmac.tcl` on a preserved routed checkpoint without RTL
changes. Summarize with the selected `src/synth/v3/summarize.py`, which can
access the original v2 Hash reference. Then run `python3 src/sim/mac8/audit.py`.

The audits check selected-source preservation, checkout/overlay identity,
unchanged Hash, simulation source and driver hashes, model boundaries, image
hashes, memory resources and the absence of new non-Hash LUTRAM. Detailed model
alignment is in `build/mac8/audit_timing.log`; the functional record is
`build/mac8/functional_validation.json` and the combined record is
`build/mac8/validation.json`.

The final combined audit reports PASS for evidence consistency and functional
checks, with `selected_4_lane_sources_unchanged=true` and
`all_target_clocks_met=false`. Audit PASS does not mean Artix timing closed.
The incomplete Artix FF refinement is recorded under `implementation_failures`
and is excluded from accepted resource and timing measurements.
