# v3 requirement audit

This audit preserves the four-DSP baseline. The later selectable zero-DSP
integration and its separate validation record are described in
[resources_softmac.md](resources_softmac.md).

Scope: the approved v3 plan, including later memory-port and Hash-buffer
constraints. This file tracks completion; it does not replace the original
requirements. The 06:44 passing checkpoint is `build/v3/checkpoint_matpipe`.
The AGU-only candidate passed functional checks but was rejected after its
FF tradeoffs were measured. Loop-state idle clearing, loop0 width reduction
and shared arithmetic-row input selection were rejected too. The current RTL
is restored to the 06:44 checkpoint.
The final selection retains that RTL after the later trials. The exact snapshot
timestamp and file fingerprints are in `build/v3/checkpoint_final/manifest.json`.

| Requirement | Authoritative evidence | Current state |
|---|---|---|
| Separate v3; preserve trusted v1/v2 | `src/rtl/v3`, `src/py/uinstv3`; `git diff -- src/rtl/v1 src/rtl/v2 src/py/uinst src/py/uinstv2` | v3 exists; no tracked changes to v1/v2 |
| WSL Verilator simulation | Per-build `build.log`, executable, source and driver manifests in `build/v3/trials/mat_pipeline` | Verilator 5.048; 72 main and 24 boundary cases pass at 06:44 |
| Reduce only A rows, retain true n and S/E streams | `Frodo.v`/`InstDecoder.v` A_ROWS parameter; `kem_programs.generate_case`; three-level KEM results | A_ROWS=1/2/3, n=640/976/1344; complete S/E and n-column rows |
| Correct 640 before 04:00 | `verification.md`, zero-relocation 03:11 checkpoint | KeyGen/Encap/Decap valid and invalid passed before 04:00 |
| Keep four MAC lanes and folded Keccak | `Macs.v`, `PE_Simple.v`, `Hash/keccak.v`; routed hierarchy | Four DSPs in every selected implementation; original folded state RAM retained |
| 14 data RAMB36 equivalents | `Memory.v`, `memory_layout.py`; selected routed summaries | RAM0=4096x64, RAM1=3072x64; 14 data RAMB36, instruction ROM adds one equivalent |
| Avoid B/S/E movement | Generated macro listings, `kem_programs.build_program` | No large MOV; only 16-byte seedA and 128-byte C copies |
| Avoid alternating operands or holding buffers | `memory_layout.PORTS`, `Bus.v`, `Frodo.v` port assertions, `Control.v` row state | Simultaneous operand ports; 128 arithmetic row FFs, no S/B operand cache |
| ss/ss' Decap lifetime schedule | `kem_programs.build_program`, `memory_timing.md`; valid/invalid final-key checks | Hash received ciphertext with k' and fallback before overwrite; compare regenerated candidate |
| Only optimized Hash output cache gets FF/LUTRAM alternatives | `Hash/hash_out_buffer.v`, source hashes and routed hierarchy checks | FF output has >=1344 FF and zero LUTRAM/SRL; no LUTRAM outside Keccak |
| Original Keccak distributed RAM unchanged | `summarize.py` original DRAM SHA256 and DRAM1..8 connection comparison | Both variants pass source and connection checks |
| Use paper FPGA devices and report both cache variants | Four `*_matpipe/summary.json` files | Artix xc7a200tfbg484-2 at 10 ns; ZCU104 xczu7ev-ffvc1156-2-e at 5 ns; all meet internal timing |
| Clear macro/microinstruction documentation | `isa.md`, `microcode.md`, `memory_timing.md` | 28-bit macro, 31-bit micro, 372/223 used ROM words; ports, loops, delay slots and stream lengths documented |
| All three levels and nine algorithms | Combined `image.json`; KEM suite records and macro-boundary traces | All nine selected ranges execute, including PCs above 255; both Hash variants pass three vectors |
| Python cycle model, no Keccak arithmetic | `cycle_model.py`, `timing/full_cycles*.json`, `timing_validation.json` | Nine full-A predictions; 3342 main and 1114 boundary macro checks; fast-forward agrees with stepped model |
| Explain v1 timing discrepancy | `timing_diagnosis/comparison.json`, `timing_diagnosis.md` | Original 40-versus-17-clock matrix schedule identified and repaired; remaining difference is 0.75%-2.09% |
| Optimize until around 08:00, then freeze | `plan.md`, `optimization_log.md`, `build/v3/checkpoint_final` | Final selection retains 06:44 RTL; later trials rejected; actual snapshot time in manifest |
| Revalidate final selected source | Fresh source/ROM audit against all selected reports | PASS: current source matches 72 main, 24 boundary cases and four routed builds |

The functional evidence is intentionally partial-A, as requested. It is not a
full-size standard KAT, and the requested ss/ss' schedule is documented as an
algorithm variation. Full-A cycle numbers are control-model predictions.
Resource reports are OOC with full RAM capacities; physical board integration
and external IO timing are not part of this implementation signoff.
