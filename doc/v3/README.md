# v3 checkpoint

Final selection: retain the 06:44 seed/MATMUL RTL. Subsequent AGU, loop-state,
counter-width and row-input-mux trials did not improve the combined area
results and were restored. `build/v3/checkpoint_final` contains the final
sources, image, reports and a timestamped manifest. The source/ROM audit is
`build/v3/trials/mat_pipeline/final_validation.json`.

Independent v3 RTL and Python microprogram tools. v1 and v2 are unchanged.
The design retains four MAC lanes, folded Keccak and the macro/microinstruction
architecture. Data RAM is 14 RAMB36 equivalents; the two instruction ROMs add
one further equivalent. No B/S/E relocation or alternating operand-read scheme
is used. Small seedA/C copies remain explicit instructions.

Only the newly optimized Hash output cache is selectable:
`HASH_OUT_LUTRAM=0` uses resettable data FFs and a read pointer; `=1` uses LUTRAM
lane buffers. Original Keccak DRAM1..DRAM8 and their connections are unchanged
in both variants. Encode and loop-state storage use FFs.
The current AMATMUL schedule uses 17 clocks per four A coefficients, with
128 bits of arithmetic row state for AS+E and independent RAM1 B/A read/write
progression for S'A+E'. See timing_diagnosis.md for the v1 discrepancy.
Ordinary MATMUL reuses that row state, also processing four inner terms in
17 clocks. Continuous seedA input uses the existing RAM pipeline.

## Files

- `isa.md`: macroinstructions, program ranges, descriptors and data layouts.
- `microcode.md`: control bits, loops, pipeline and scheduling rules.
- `memory_timing.md`: RAM ports, layout, overwrite lifetimes and host protocol.
- `memory_lifetimes.md`: internal KeyGen/Encap/Decap stage maps, lifetime
  diagrams, exact small regions and source-order audit; reference material,
  not a submission-ready paper figure.
- `verification.md`: functional evidence and historical checkpoints.
- `resources.md`: full-capacity Artix-7/ZCU104 routed measurements.
- `timing.md`: nine full-A control-model cycle counts and their calibration.
- `timing_diagnosis.md`: v1 replay, baseline regression cause and recovery.
- `optimization_log.md`: retained and rejected experiments after 06:10.
- `completion_audit.md`: requirement-by-requirement final evidence.
- `plan.md`: constraints and schedule checkpoints.
- [Control resource partition](../experiments/control_partition.md): isolated
  hierarchy-preserving diagnostic separating sequencing, shared datapath,
  address generation and program storage; original optimized results retained.

## Functional reproduction

Run inside WSL from the hardware repository root with Verilator, g++, make
and Python 3 available. No FPGA tool is required for these simulations.

```sh
python3 src/sim/v3/run.py hash --hash-buffer reg --build-dir build/v3/trials/mat_pipeline
python3 src/sim/v3/run.py hash --hash-buffer lutram --build-dir build/v3/trials/mat_pipeline
python3 src/sim/v3/run.py kem_all --cases 3 --hash-buffer reg --combined-image --build-dir build/v3/trials/mat_pipeline
python3 src/sim/v3/run.py kem_all --cases 3 --hash-buffer lutram --combined-image --build-dir build/v3/trials/mat_pipeline
```

The default A_ROWS=2 reduces only the number of A rows. It preserves real
n=640/976/1344, complete S/E SHAKE streams and full RAM capacities. These are
partial-A functional tests, not standard full-size FrodoKEM KATs. Reference
results use Python hashlib and arithmetic, checking intermediate and final data.

Generated files are under ignored `build/v3`; do not edit their ROMs manually.
The current combined ROMs and image.json entry ranges are in
`build/v3/trials/mat_pipeline/image`, recreated with export_image.py.
The original `build/v3/final_validation.json` and `image_final` belong to the
preserved 05:16 baseline. The current audit is written inside the trial directory
and ties the matpipe resource snapshots, RTL, simulation evidence and timing ROMs
together by SHA256. Synthesis is OOC on the
paper's FPGA devices, not a pin-constrained board implementation or bitstream.

For the v1 discrepancy, timing_diagnosis.md distinguishes the historical
40-versus-17-clock regression from the corrected totals. The current comparison
is `build/v3/trials/mat_pipeline/timing/v1_comparison.json`. Independent v1
sampling/PKH control replay is `build/v3/timing_diagnosis/phase_replay.json`.
