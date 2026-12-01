# v3 execution plan

Time zone: Asia/Shanghai, 2026-10-20. Checkpoints: 04:00 and 08:00.

## Constraints

- v1 is the trusted reference; v1/v2 remain unmodified.
- Preserve the macro/microinstruction architecture, four MAC lanes and folded Keccak.
- Data RAM budget: 14 RAMB36 equivalents, 4096x64 + 3072x64.
- B may move if required, but minimize the number of such moves (prefer zero,
  otherwise one relocation as in the paper). S/E and other large matrices
  may not move. Dead data may be overwritten.
- Resolve port conflicts through memory placement, never alternating operand
  reads or coefficient holding registers. Follow the paper's compact layouts
  and overwrite scheme; only small buffers may move.
- Decapsulation uses the user's ss/ss' comparison schedule. Hash the received
  ciphertext for both candidate keys before overwriting its storage.
- Use WSL Verilator. Keep the true n and S/E stream lengths; restrict only A rows.
- Optimize LUT as logic, FF, DSP, BRAM; report LUTRAM separately.
- Keep Encode and loop-state storage in FFs. Hash output alone has both FF
  and LUTRAM variants, compared under the same programs and clock constraints
  at the user's request. Retain the original Keccak distributed state RAM.
- HASH_OUT_LUTRAM selects only the newly optimized output cache. Existing
  DRAM1..DRAM8 instances, their connections and distributed RAM implementation
  are common to both variants and must not be converted to registers.
- Synthesis must retain full capacities and support all three security levels.

## Checkpoints

1. Before 04:00: 640 baseline, valid/invalid decapsulation, partial-A oracle,
   memory/port checks, documented ISA and microcode.
2. At 04:00: optimize only if baseline passes. Otherwise continue correctness
   work and skip resource optimization.
3. Around 08:00: freeze the last passing implementation, stop adding optimizations.
4. Generate 976/1344 programs, verify using partial A with true dimensions.
5. Match a Python control-only cycle model to RTL, then report nine full-size
   algorithm cycle counts and phase breakdowns.

## Status

- [x] WSL Verilator 5.048, g++, make and python3 available.
- [x] Independent v3 RTL copy created from v2.
- [x] Behavioral distributed RAM models and Verilator harness.
- [x] Folded SHAKE known-answer and interface-latency tests (16 cases).
- [x] v3 control/datapath defects resolved for the tested 640 baseline.
- [x] Legal 640 macro/microprograms and partial-A regression.
- [x] 04:00 functionality condition satisfied at 03:11.
- [x] Artix-7 part selected and reproducible implementation reports produced.
- [x] Both Hash-output storage variants pass 640 KEM and SHAKE regressions.
- [x] One/two/three-row A regressions and all macro cycle boundaries matched.
- [x] Passing source checkpoint retained at 05:16; copied to checkpoint_0516.
- [x] Resource optimization completed; final selection retains the 06:44 RTL.
  The exact final snapshot time is recorded in checkpoint_final/manifest.json.
- [x] Remaining parameter-set programs and regression, both Hash variants.
- [x] RTL-aligned Python timing model and nine cycle results.
- [x] Compare baseline cycles with the original v1 measured report; identify
  the AMATMUL/MATMUL scheduling regression (see timing_diagnosis.md).
- [x] Evaluate matrix throughput recovery within the memory/port constraints
  before treating the current area results as a performance-preserving result.
  The 17-clock AMATMUL body restores v1 inner throughput. The first recovery
  predicted 1.47%-4.73% slower full programs. This uses 128 arithmetic row FFs,
  zero large-matrix moves and zero operand-holding registers. Matching area
  reports use the amat17 suffix; the 05:16 audit remains historical.
  A new audit passed at 06:10, with 72 main KEM cases, 24 row-boundary cases,
  nine full-A model predictions and four ROM-matched routed implementations.
  The 06:44 refinement reuses the same row FFs for ordinary MATMUL and streams
  seedA continuously; predictions are now 0.75%-2.09% above v1. A new audit
  passes the same 72+24 cases and four builds, with lower LUT/FF counts than
  the 06:10 recovery. See optimization_log.md for the rejected equal-page trial.

See verification.md for partial-A correctness evidence and resources.md for
full-capacity implementation results. Matched Artix/ZCU104 Hash-buffer runs
are complete. The retained FF cache uses a read pointer with data reset.
The later no-data-reset trial was rejected. The 05:16 passing checkpoint is
preserved independently of the final source selection. Subsequent
experiments use separate build roots so they do not replace its evidence.
The current audit is build/v3/trials/mat_pipeline/final_validation.json;
build/v3/final_validation.json belongs to the preserved 05:16 baseline.
timing.md contains all nine full-A model predictions, separately from partial-A
functional evidence. The final selection is recorded in checkpoint_final;
no full-size functional KAT is claimed.
