# v1/v3 cycle discrepancy investigation

Date: 2026-10-20. The baseline v3 numbers below belong to the preserved 05:16
checkpoint. The 06:10 recovery and subsequent refinement are separate sections.

The dominant discrepancy is a real matrix scheduling regression in v3. The
control model reproduces the baseline RTL; changing model constants will not
recover v1 performance. The diagnostic replay leaves v1/v2 unchanged.

## Reference and counting scope

The original report `doc/Frodo硬件实现评估报告-低资源开销-第二部分.docx`,
section 1.1.4, measures start rising to valid rising, excluding input preloading
and result readout. It uses a 100 MHz simulation clock. Its explicit cycle table
is the reference below. Part one contains earlier estimates, not these measured
results. The v1 software already includes salt and the longer seedSE values;
the large discrepancy is not explained by switching from an unsalted algorithm.

| n | Algorithm | v1 measured | v3 baseline | Increase |
|---:|:---|---:|---:|---:|
| 640 | KeyGen | 2900539 | 5301122 | 82.76% |
| 640 | Encap | 2971562 | 5397683 | 81.64% |
| 640 | Decap | 2998542 | 5494360 | 83.23% |
| 976 | KeyGen | 6606328 | 12197861 | 84.64% |
| 976 | Encap | 6719460 | 12350162 | 83.80% |
| 976 | Decap | 6789803 | 12502770 | 84.14% |
| 1344 | KeyGen | 12306724 | 22871799 | 85.85% |
| 1344 | Encap | 12461656 | 23080659 | 85.21% |
| 1344 | Decap | 12557955 | 23289535 | 85.46% |

## Independent v1 control replay

`src/py/uinstv3/compare_v1_timing.py` extracts the original instruction lists
using Python AST and executes the unchanged v1 `ucontrol.v` through Verilator.
A one-stage synchronous micro-ROM matches the original stored-current-PC return
semantics and single branch delay slot. The extracted lists match the committed
36-bit ROM exactly: AMatmul at address 128, Matmul at 80, matmulA at 362.

The replay does not calculate Keccak or matrix values. It checks write counts,
accepted MAC operations and Hash triggers against the real dimensions. Full-row
control replay is used only for timing; functional matrix simulation remains
partial-A. The v1 values below end at micro-DONE and exclude the enclosing macro
launch/finish clocks; the v3 values include that small fixed overhead.

| n | v1 AS+E replay | v3 AMATMUL | Difference | v1 MATMUL replay | v3 MATMUL |
|---:|---:|---:|---:|---:|---:|
| 640 | 2808962 | 5210898 | 2401936 | 26243 | 51250 |
| 976 | 6481618 | 12045810 | 5564192 | 40019 | 78130 |
| 1344 | 12134978 | 22662546 | 10527568 | 55107 | 107570 |

v1 S'A+E' takes one additional micro clock compared with AS+E. Both perform
the same useful MAC/write counts. Original MATMUL also starts dummy operations
in branch slots, whose results are not written; the replay accounts for them.

The AMATMUL difference explains 99.5%-100.1% of the KeyGen increase, 98.8%-99.1%
of the Encap increase, and 96.2%-98.1% of the Decap increase. Small macro-boundary
offsets cannot affect this conclusion.

## Cause

The v1 inner body processes four A coefficients in 17 clocks, including its
branch slot: eight useful four-lane MAC operations and eight writes. Independent
C-read and D-write address generators let reads advance ahead of writes.

The baseline v3 `coefficient()` body took ten clocks per
A coefficient, hence 40 clocks for the same four coefficients. Each four-lane
MAC group occupies five clocks: product, add, write/address advance, then two
read-pipeline clocks. Ordinary MATMUL uses the same conservative schedule.

The immediate bottleneck is the combination of the storage placement and the
merged accumulator address: `assign addr_2 = addr_3` in `Control/AGU.v`.
For KeyGen, S and E/B share RAM0, S uses port B, and the accumulator reads and
writes through port A. Its read address cannot advance independently of the
write address. v1 routes accumulator reads and writes to different ports.
Restoring only an AGU register will not resolve every placement conflict.

The inner-body penalty alone is `(10 - 17/4) * n*n` clocks. Row setup, block
loop control, ROM delay handling and Hash-interface waits account for the rest
of the AMATMUL difference. Neither design uses a larger MAC array here.

Other contributors are much smaller. For 640, each ordinary MATMUL adds about
25007 clocks. After removing AMATMUL, total residuals are -1353 for KeyGen,
24185 for Encap and 93882 for Decap. Decap also intentionally hashes the
received ciphertext with both candidate keys for the requested ss/ss' schedule;
one additional ABSORB_STRM costs 42162 clocks at this level. Residuals include
other streaming/control changes and the outer-macro offsets noted above.

## v3 model recheck

The preserved baseline Verilator executable was rerun using its matching source
manifest, original memory images and two real-width A rows. Every checked value
and every macro boundary passed against the non-skipping Python model:

| n | Partial-A KeyGen cycles | Value checks | Macro boundaries |
|---:|---:|---:|---:|
| 640 | 106526 | 10272 | 21 |
| 976 | 176753 | 15656 | 21 |
| 1344 | 242995 | 21552 | 21 |

The original 72-run baseline evidence and full-A skip/no-skip comparison remain
separate. These rechecks certify the preserved baseline, not later RTL revisions.

Reproduce from the repository root in WSL:

```sh
python3 src/py/uinstv3/compare_v1_timing.py
```

Machine-readable results, the v1 control executable/build log and isolated v3
rechecks are under `build/v3/timing_diagnosis/`. `comparison.json` includes all
nine comparisons, committed-ROM match locations and the v1 controller digest.

## First recovery checkpoint, 06:10

The current recovery keeps the same matrix placement and zero B/S/E moves.
S'A+E' reads E'/B' through RAM1 B and writes through A. AS+E preloads one row
into 128 arithmetic FFs and flushes its final result, avoiding the recurring
read-after-write dependency. S uses only the original BRAM pipeline, with no
operand holding register. The inner microprogram now processes four A values
in 17 clocks by placing the final output/write in the branch delay slots.

| n | Algorithm | v1 measured | v3 recovery prediction | Increase |
|---:|:---|---:|---:|---:|
| 640 | KeyGen | 2900539 | 2947202 | 1.61% |
| 640 | Encap | 2971562 | 3043763 | 2.43% |
| 640 | Decap | 2998542 | 3140440 | 4.73% |
| 976 | KeyGen | 6606328 | 6722501 | 1.76% |
| 976 | Encap | 6719460 | 6874802 | 2.31% |
| 976 | Decap | 6789803 | 7027410 | 3.50% |
| 1344 | KeyGen | 12306724 | 12488055 | 1.47% |
| 1344 | Encap | 12461656 | 12696915 | 1.89% |
| 1344 | Decap | 12557955 | 12905791 | 2.77% |

Full-A AMATMUL is now 2856978/6570450/12278802 clocks. It still exceeds v1
by 48016/88832/143824 clocks: matching the inner body does not match seed
input, Hash interface, row setup and block-loop overhead. Ordinary MATMUL
retains the slower 51250/78130/107570-clock schedule, contributing another
25007/38111/52463 clocks per call relative to v1 micro-DONE. Decap also hashes
the received ciphertext for both candidate keys. These explain why total
cycles do not equal v1 even after recovering inner-product throughput.
More precisely, one full-width A row takes 4464/6732/9136 clocks in current
v3 versus 4389/6641/9029 in v1 replay: 75/91/107 additional clocks per row.
The full-AMATMUL differences above also include 16 fixed launch/finish clocks.

The two Hash variants pass 72 complete partial-A KEM runs with the new
microcode. Functional evidence is under `build/v3/trials/matrix_pipeline`;
full-A numbers remain control-model predictions, not full-size KEM KATs.
The 18-clock intermediate Artix LUTRAM run used 2806 logic LUT, 864 FF,
408 LUTRAM, 4 DSP and 14 data RAMB36, WNS +0.204 ns at 10 ns. Its source is
the same RTL as the 17-clock revision; final ROM-matched runs are separate
`synth_*_hash_*_amat17` directories. See resources.md for completed reports.

## Current refinement: seed input and ordinary MATMUL

Continuous seedA input saves 32 clocks per A row. Reusing the existing 128-bit
arithmetic row state for ordinary MATMUL removes its old BRAM recurrence and
reduces a complete call to 21898/33322/45834 clocks. The v1 micro-DONE replays
take 26243/40019/55107 clocks; v3 is lower even including its macro overhead.
The FF row state is shared across matrix modes, not an additional operand
cache. Data RAM remains 14 RAMB36, with four DSPs and zero large-matrix moves.

| n | Algorithm | v1 measured | Current v3 prediction | Difference | Increase |
|---:|:---|---:|---:|---:|---:|
| 640 | KeyGen | 2900539 | 2926722 | 26183 | 0.90% |
| 640 | Encap | 2971562 | 2993931 | 22369 | 0.75% |
| 640 | Decap | 2998542 | 3061256 | 62714 | 2.09% |
| 976 | KeyGen | 6606328 | 6691269 | 84941 | 1.29% |
| 976 | Encap | 6719460 | 6798762 | 79302 | 1.18% |
| 976 | Decap | 6789803 | 6906562 | 116759 | 1.72% |
| 1344 | KeyGen | 12306724 | 12445047 | 138323 | 1.12% |
| 1344 | Encap | 12461656 | 12592171 | 130515 | 1.05% |
| 1344 | Decap | 12557955 | 12739311 | 181356 | 1.44% |

The remaining AMATMUL difference is much smaller than the original regression:

| n | v1 AS+E replay | Current AMATMUL | Difference | Extra clocks per A row |
|---:|---:|---:|---:|---:|
| 640 | 2808962 | 2836498 | 27536 | 43 |
| 976 | 6481618 | 6539218 | 57600 | 59 |
| 1344 | 12134978 | 12235794 | 100816 | 75 |

These differences equal n times the row increment plus 16 fixed clocks.
The v1 replay ends at micro-DONE; the v3 count includes macro launch/finish.
The useful product schedule is now identical in throughput. Row setup, the
Hash trigger/ready interface and block-loop control account for the remaining
per-row overhead. A full-width row now takes 4432/6700/9104 clocks versus
4389/6641/9029 in v1. The per-row difference is 4 times the number of SHAKE
permutations (8/12/16) plus 11 fixed clocks; this aggregate does not imply
that the Keccak permutation itself was shortened or lengthened by four clocks.

Decap additionally executes three ciphertext digests: received/k',
received/fallback, regenerated/k'. The extra full-matrix ABSORB_STRM alone
costs 42162/70416/97828 clocks. Those are block-stream costs, not the total
extra digest, and savings in other phases offset part of them. Residual
differences outside matrix multiplication also include sampling, packing,
small-buffer operations and macro overhead. The additional phase replay below
separates sampling and the non-packed public-key digest; other v1 phases have
not all been replayed. These differences must not all be attributed to Hash
arithmetic.

Current functional evidence is in `build/v3/trials/mat_pipeline`. All 72 main
partial-A KEM cases and 24 one/three-row cases pass. The full-size stepped and
fast-forward control models agree. Full-A counts remain predictions, not a
full-size functional KAT or a rerun of the original v1 full KEM testbench.

## Remaining phase differences, 07:41 investigation

The unchanged v1 controller and stored microprograms were also replayed for
genS, genE and the non-packed pkh routine. Loop counts come from v1 Control.v.
Each sampling routine writes exactly 8*n coefficients; pkh accepts exactly
16*n matrix bytes. All three levels' sampling permutation counts match v3,
as do pkh's permutation counts at 976 and 1344. The extended replay driver
also reproduces all 15 earlier matrix replays with unchanged counts/cycles.

| n | Stage | v1 micro-DONE cycles | v3 macro cycles | Difference |
|---:|:---|---:|---:|---:|
| 640 | S and E generation | 48297 | 46371 | -1926 |
| 976 | S and E generation | 82749 | 79755 | -2994 |
| 1344 | S and E generation | 114006 | 109773 | -4233 |
| 976 | Public B input and digest permutations | 41372 | 71642 | +30270 |
| 1344 | Public B input and digest permutations | 57104 | 98766 | +41662 |

Sampling excludes the seed/domain-byte input but includes the initial
permutation and both S/E output streams. PKH excludes seedA input and final
digest output in both comparisons. v1 replay excludes its outer macro
overhead; v3 includes its own macro overhead in the numbers above.

The v3 generic ABSORB_STRM body feeds one byte every three clocks. v1 pkh
unrolls eight consecutive byte inputs with a branch slot. The permutation
counts are identical: 115 for 976 and 159 for 1344. The remaining PKH penalty
therefore comes from input/control scheduling, not extra Keccak rounds.

KeyGen-976's total +84941 clocks decompose into +57600 AMATMUL, -2994
sampling, +30270 public-B digest input/control and +65 other clocks.
KeyGen-1344's +138323 clocks similarly decompose into +100816, -4233,
+41662 and +78. The small last remainder includes seed input/output,
fixed macro overhead and the micro-DONE versus macro accounting offset.
The separate 640 packed-pkh routine and all Encap/Decap non-matrix phases
have not been independently replayed, so this decomposition is not extended
to them by assumption.

Reproduce the additional phase evidence and the current nine-way comparison:

```sh
python3 src/py/uinstv3/compare_v1_timing.py --phase-report build/v3/timing_diagnosis/phase_replay.json --current-report build/v3/trials/mat_pipeline/timing/full_cycles.json
python3 src/py/uinstv3/compare_v1_timing.py --current-report build/v3/trials/mat_pipeline/timing/full_cycles.json --output build/v3/trials/mat_pipeline/timing/v1_comparison.json
```

The comparison records source-document, model, ROM and evidence SHA256s.
Its current totals are separate from the historical baseline comparison.json.
