# Optimization trials after the 06:10 checkpoint

The fully audited 17-clock AMATMUL checkpoint is preserved in
`build/v3/checkpoint_amat17`. Its evidence remains under
`build/v3/trials/matrix_pipeline` and the four `*_amat17` implementation runs.
Later experiments use independent build directories.

## Continuous seedA input

Keep the existing RAM and Hash interfaces. Advance the R0 byte pointer during
the two row-index bytes, then input all 16 seed bytes consecutively. The original
two-cycle RAM/byte-mask pipeline supplies each byte; no operand buffer is added.
This saves 32 clocks per A row, with unchanged 17-clock matrix inner bodies.
All three levels' matrix tests and 12 complete partial-A KEM paths pass.
Checkpoint: `build/v3/checkpoint_seed_stream`.

## RAM1 equal-page trial: rejected

Replace the spatial 2048+1024 partition by three 1024-word pages without changing
the 3072x64 capacity, addresses, ports or two-cycle latency. All three levels'
matrix and complete partial-A tests pass. The host harness also checks
511/512 and 1023/1024, for 32 tested words across both banks.

| Trial | Logic LUT | LUTRAM | FF | DSP | Data RAMB36 | WNS ns |
|---|---:|---:|---:|---:|---:|---:|
| Artix LUTRAM cache, original pages | 2806 | 408 | 864 | 4 | 14 | +0.204 |
| Artix LUTRAM cache, equal pages | 2930 | 408 | 945 | 4 | 14 | +0.251 |
| ZCU104 FF cache, original pages | 3184 | 198 | 2471 | 4 | 14 | +0.204 |
| ZCU104 FF cache, equal pages | 3374 | 198 | 2698 | 4 | 14 | +0.289 |

The equal-page choice increases LUT and FF on both evaluated configurations.
The original Memory.v and memory-image pagination were restored. Evidence is
under `build/v3/trials/ram1_equal_pages`, `checkpoint_equalpages`, and
`synth_{artix_hash_lutram,zcu104_hash_reg}_equalpages`.

## Ordinary MATMUL row-state reuse: retained at 06:44

Reuse the same 128 arithmetic row FFs already needed by AS+E. Both ordinary
matrix modes preload a row, accumulate its n terms, and flush two words. An
explicit PREFETCH_R0 micro bit advances the long B operand for S'B, using only
the existing BRAM pipeline. B'S advances its scalar operand on low-half
products. The four MAC lanes, DSP stages, RAM capacities and matrix placement
are unchanged. The micro word becomes 31 bits; 223 words still fit the existing
256-word RAMB18 micro-ROM. The 12-bit loop0 holds n/4 (160/244/336); loop1
holds eight output rows.

| n | Prior MATMUL cycles | Reuse trial cycles |
|---:|---:|---:|
| 640 | 51250 | 21898 |
| 976 | 78130 | 33322 |
| 1344 | 107570 | 45834 |

Both directions pass matrix and complete partial-A KEM tests at all three
levels; every macro boundary matches the non-skipping Python model. These
initial functional checks included the rejected equal-page memory variant;
the restored original pages pass the matrix suite and all 72 main KEM runs
(both Hash variants, three vectors, three levels and four paths). Another
24 one/three-row runs pass, with every macro boundary matched to the model.
Fast-forward and fully stepped full-A predictions agree for all nine programs.

The combined audit passed at 06:44 in
`build/v3/trials/mat_pipeline/final_validation.json`, matching four routed
`*_matpipe` implementations. Artix uses 3082 LUT/2190 FF with the FF cache,
2786 LUT/845 FF with LUTRAM. ZCU104 uses 3067 LUT/2188 FF and
2820 LUT/862 FF respectively. All four meet their 10/5 ns constraints and
retain 14 data RAMB36, 4 DSP and zero non-Keccak LUTRAM. See resources.md
for the separate original state/output-cache LUTRAM counts.

Current full-A predictions exceed the v1 measured totals by 0.75%-2.09%,
versus the original 81.64%-85.85% regression. timing_diagnosis.md records
the original cause, current comparison and the remaining accounting limits.

## AGU counter reuse: rejected after matched measurements

The passing seed/MATMUL source, scripts, documentation and audit are saved in
`build/v3/checkpoint_matpipe` before this trial. The candidate keeps RAM and
microcode unchanged. On mode1 MATMUL prefetch clocks, the active product
counter equals the old R0 stream counter; for S'A+E' result writes, it is one
term ahead of the old write counter. Those relationships let the two remaining
stream counters shrink from 12 to 11 bits and avoid their matrix-mode updates.
Independent simulation counters assert both relationships, including wrapping.

All four matrix paths pass at 640/976/1344 with identical cycle counts.
Full partial-A KEM regression is under `build/v3/trials/agu_counter_reuse`.
The complete 72+24-case source/ROM audit passes with all four `*_agureuse`
routed builds. The cycle model and ROMs are unchanged; the full-size stepped
model evidence was copied from mat_pipeline only after matching all three
model/macro/micro SHA256s and the nine totals. The audit compares all macro
boundaries and event totals too.

| Configuration | Logic LUT | FF | Change versus matpipe LUT/FF | WNS ns |
|---|---:|---:|---|---:|
| Artix FF cache | 3080 | 2206 | -2 / +16 | +0.371 |
| Artix LUTRAM cache | 2767 | 843 | -19 / -2 | +0.248 |
| ZCU104 FF cache | 3047 | 2186 | -20 / -2 | +0.549 |
| ZCU104 LUTRAM cache | 2773 | 1004 | -47 / +142 | +0.350 |

Data RAM remains 14 RAMB36 and DSP remains four, but the FF cost rises in two
configurations. The ZCU104 LUTRAM RAM1 hierarchy uses 149 external FFs versus
5 before; its RAM mapping changed despite the unchanged Memory.v. Keep this
as a measured tradeoff, not a universal area win. AGU.v was restored to the
06:44 source before the next trial.

## Loop-state idle clearing: rejected

Remove only the synchronous IDLE clearing of the four loop counts and return
PCs. Their global asynchronous reset remains, with explicit FF registers.
UPC_ST initializes each state entry before UPC_UP; simulation still clears
its independent initialized/reference state in IDLE and checks every update.
No ISA field, microprogram, RAM, arithmetic schedule or Hash source changes.
The 72 main and 24 boundary KEM cases pass with unchanged cycles. All macro
boundaries match the model. Reports are in `build/v3/trials/loop_idle_hold`
and `*_loophold` builds. The stepped-model report is reused only after
matching model/macro/micro hashes and all nine totals.

Artix LUTRAM uses 2784 LUT/845 FF, saving two LUT versus matpipe. ZCU104 FF
uses 3073 LUT/2206 FF, increasing both LUT (+6) and FF (+18). Both meet setup,
hold and pulse-width checks. The small Artix gain does not justify the cost
on ZCU104; the trial is rejected without running the other two configurations.
Its unused exported images are not implementation results. IDLE clearing is
restored before the next trial.

## Loop0 width: rejected

Keep the 06:44 behavior, including IDLE clearing. Narrow only loop0's decoded
count, state and shared decrementer from 12 to 11 bits. The largest supported
count is n=1344; other macroinstruction counts are <=336 or <=255. The other
three counters stay eight bits. The independent simulation reference remains
12 bits. ISA encodings, ROMs, matrix schedule, RAM and Hash are unchanged.
Evidence uses `build/v3/trials/loop_width11` and `*_loop11` runs.

All 26 standalone controller boundary/restart cases and 12 partial-A KEM paths
pass. The non-skipping timing model matches every macro boundary. Narrowing
the counter does not improve total mapped area:

| Configuration | Logic LUT | FF | Change versus matpipe LUT/FF | WNS ns |
|---|---:|---:|---|---:|
| Artix LUTRAM cache | 2791 | 844 | +5 / -1 | +0.092 |
| ZCU104 FF cache | 3075 | 2253 | +8 / +65 | +0.208 |

Both pass setup, hold and pulse-width checks. The original 12-bit loop0 is
restored; no other two configurations were implemented for this trial.

## Arithmetic row input mux: rejected

Starting from the 06:44 RTL, share the 64-bit preload/MAC-result mux between
row_low and row_high. Separate FF enables select the low/high destination.
The two preloads still take priority over arithmetic writes. No new registers,
RAM, microinstructions or cycles are introduced. Initial 12 partial-A KEM
paths pass; expanded regression and two representative routed builds are
under `build/v3/trials/row_shared_mux` and `*_rowmux`.

All 72 main and 24 one/three-row cases pass, with unchanged cycles. The
non-skipping full-size model evidence is reused from mat_pipeline after
checking model/macro/micro SHA256 and all nine totals.

| Configuration | Logic LUT | FF | Change versus matpipe LUT/FF | WNS ns |
|---|---:|---:|---|---:|
| Artix LUTRAM cache | 2789 | 845 | +3 / 0 | +0.399 |
| ZCU104 FF cache | 3071 | 2206 | +4 / +18 | +0.648 |

Both pass setup, hold and pulse-width checks, but neither lowers area. Restore
the 06:44 row state; the two unevaluated configurations are not claimed.

## Timing summary gate

summarize.py and audit.py now check setup, hold and pulse-width slack and
failing endpoints. The four matpipe native reports pass all three checks;
their original summaries are retained as summary_0644.json. No Vivado rerun
was needed to read these additional fields from the completed native reports.
