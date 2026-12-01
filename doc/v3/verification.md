# Verification record

## Toolchain

- WSL Verilator 5.048 (2026-04-26).
- WSL g++, make, python3 available.
- Vivado 2024.2 on Windows. Targets: xc7a200tfbg484-2 and
  xczu7ev-ffvc1156-2-e (ZCU104). See resources.md for package assumptions.

## Required evidence

1. SHAKE128/256 against Python hashlib, including multi-block absorb/squeeze,
   rate-boundary padding, reset and repeated transactions.
2. Sample distributions, signed arithmetic, Encode/Decode and four-lane MAC.
3. Two-cycle RAM, byte writes, port conflicts, out-of-range accesses.
4. Real S/E dimensions and continuous SHAKE offsets across all sample matrices.
5. Partial-A 640 keygen/encap/decap phase checks, valid and invalid ciphertexts.
6. Same tests at 976/1344. No large matrix MOV in the executed instruction stream.
7. RTL/Python per-instruction and total-cycle agreement before full-size timing.

## Results

Commands below run inside WSL from the hardware repository root.

| Command | Configuration | Result |
|---|---|---|
| `python3 src/sim/v3/run.py hash` | SHAKE128/256, input 0/1/18/33/rate-1/rate/rate+1/2rate+17, multi-block output | PASS, 16 cases |
| `python3 src/sim/v3/run.py sample` | n=640, full 5120 S + 5120 E coefficients, continuous SHAKE stream | PASS, 10240 checks, 56581 clocks |

SHAKE standalone trigger-to-ready: absorb=204, squeeze=202 clocks.
Empty final padding after an exact-rate input was repaired in v3.
Sample regression uses the complete folded Keccak and actual macro/micro ROMs.
This initial result was phase validation; later checkpoints below add complete
partial-A programs. Full-capacity resource reports are tracked in resources.md.

## Zero-relocation checkpoint, 2026-10-20 03:11 Asia/Shanghai

All four matrix multiplication paths pass at n=640/976/1344. Both A paths
use A_ROWS=2 with full n-column rows; B'S and S'B use the complete inner n.
S/E/S'/E'/E'' have full sizes. No B/S relocation or operand holding register.
The maximum-size capacity/port layout is checked by memory_layout.py.

Continuous S'/E'/E'' sampling, Encode/Decode, 128-byte MOV, MATADD, canonical
packed PKH/SS hashing and transposed B' traversal also pass at all three levels.

Complete 640 programs pass, including all intermediate memory checks:

| Program | A rows | Cycles | Checks |
|---|---:|---:|---:|
| KeyGen | 2 | 119138 | 10272 |
| Encap | 2 | 225967 | 15584 |
| Decap, valid | 2 | 332884 | 15696 |
| Decap, modified B' | 2 | 332884 | 15696 |

The SHAKE variant includes salt and 256/384/512-bit seedSE lengths, consistent
with src/py/frodo/frodokem.py. A is SHAKE128 at every level. The decapsulation
acceptance check uses the requested received/regenerated ss comparison.
These are partial-A functional checks, not standard full-size KAT results.

Host RAM checks cover both banks, byte write masks and the two-clock read
response. Host accesses are permitted only while idle; they do not arbitrate
with algorithm operands. The final selected key reuses dead M in RAM0.

04:00 functionality condition was satisfied before the deadline. Resource
evaluation may proceed; no synthesis result is claimed at this checkpoint.

## Historical regression, 2026-10-20 04:26 Asia/Shanghai

The RAM0 keygen layout, ten-clock coefficient microcode, paired SHAKE squeeze,
shared AGUs/counters, distributed loop-state tables and priority CDF encoder
pass the complete 640 suite for three deterministic input vectors:

| Program | A rows | Cycles | Checks per vector |
|---|---:|---:|---:|
| KeyGen | 2 | 106526 | 10272 |
| Encap | 2 | 203087 | 15584 |
| Decap, valid | 2 | 299764 | 15696 |
| Decap, invalid | 2 | 299764 | 15696 |

The rejection vectors modify the first B' coefficient, the last B' coefficient,
or the last C coefficient. All intermediate matrices/hashes and the final
selected shared secret are checked. All four multiplication paths also pass
at 640/976/1344 on this source. Sampler verification exhausts all 65536 possible
16-bit inputs at each level (196608 checks). These remain partial-A checks.

The harness now additionally preserves and tests 24 RAM boundary words,
including RAM1 2047/2048 and 3071, and descriptor/matrix boundaries in RAM0.
It checks the two-clock host response, masked writes, zero masks and exact
restoration before the timed algorithm. All three levels' phase suites pass
with these checks enabled.

## Hash variants and control-model checkpoint

Encode and loop state have been restored to FFs. Only the Hash output buffer
offers FF/LUTRAM alternatives; original Keccak DRAM is unchanged. Both variants
pass the same 16 SHAKE cases and three complete 640 partial-A KEM vectors, with
the cycle counts in the previous table. The FF read-pointer refinement passes
these checks too. The complete 640 programs also run from their selected ranges
in the combined nine-program ROM.

LUTRAM Hash version, full-size S/E and partial A:

| A rows | KeyGen | Encap | Decap valid/invalid |
|---:|---:|---:|---:|
| 1 | 98384 | 194945 | 291622 |
| 2 | 106526 | 203087 | 299764 |
| 3 | 114668 | 211229 | 307906 |

Every additional full-width A row adds 8142 clocks at n=640. The Python
control-only model matches every macroinstruction boundary and the total for
all three A limits. Repeated-control-state skipping and a non-skipping model
also agree with RTL. Full-A counts will be reported after all parameter sets
have complete-program validation; these small-A matches are not full-size KATs.

## Preserved baseline regression, 2026-10-20 05:16

The selected FF cache uses a read pointer and retains its data reset. The
no-data-reset experiment was rejected after resource evaluation. Original
DRAM1..DRAM8 implementations and connections match the retained baseline/v2.
The final source is verified with both Hash output-cache elaboration options:

| n | KeyGen cycles/checks | Encap cycles/checks | Decap valid or invalid cycles/checks |
|---:|---:|---:|---:|
| 640 | 106526 / 10272 | 203087 / 15584 | 299764 / 15696 |
| 976 | 176753 / 15656 | 329054 / 23696 | 481662 / 23832 |
| 1344 | 242995 / 21552 | 451855 / 32576 | 660731 / 32736 |

Every entry passes for three vectors and both cache variants: 72 complete
partial-A runs, including the three corruption locations listed above. The
combined image executes all nine real program ranges, including PCs above 255.
Each cache also passes 16 SHAKE cases with cold/warm global-reset output
masking and explicit assertions for 204/202-clock permutation latencies.

Run `python3 src/sim/v3/run.py kem_all --cases 3 --hash-buffer reg --combined-image`
and repeat with `--hash-buffer lutram`. Per-case result.json records RTL and
ROM SHA256. The final audit checks these against current source and the four
selected routed resource snapshots, and matches every macro boundary to the
control model. Full-A timing predictions and the non-skipping check are in
timing.md. No full-size KEM KAT or board-level validation is claimed.

Final audit passed at 05:16 Asia/Shanghai: 72 partial-A cases, 1583184
coefficient/byte checks, 3342 macro boundaries and four routed implementations
with identical source/ROM images. All nine full-A control-model runs also agree
with fast-forwarding disabled, including per-macro boundaries and event totals.
The record is `build/v3/final_validation.json`. The reusable combined ROMs and
maximum-capacity layout are exported to `build/v3/image_final`.

## AMATMUL throughput recovery, 2026-10-20 06:10 checkpoint

The new microcode processes four A coefficients in 17 clocks. AS+E adds
128 bits of arithmetic row state; S'A+E' uses RAM1 B for reads and A for
writes. No large matrix moves, operand holding register or alternating operand
fetch is introduced. Ordinary MATMUL retains its previous schedule.

| n | KeyGen cycles/checks | Encap cycles/checks | Decap valid or invalid cycles/checks |
|---:|---:|---:|---:|
| 640 | 99170 / 10272 | 195731 / 15584 | 292408 / 15696 |
| 976 | 165533 / 15656 | 317834 / 23696 | 470442 / 23832 |
| 1344 | 227543 / 21552 | 436403 / 32576 | 645279 / 32736 |

These 72 complete partial-A cases pass for three input vectors and both
Hash-cache variants in `build/v3/trials/matrix_pipeline`. Both standalone
Hash regressions pass the same 16 cases and 204/202-clock ready latencies.
The current full-A control-model totals agree with fast-forwarding disabled.
The prior baseline audit above is historical; the new source/ROM audit is
recorded separately in this trial directory.

Additional one-row and three-row tests pass for all three levels and all four
algorithm paths (24 cases), with every macro boundary matched by the
non-skipping model. At n=640 the per-row increment is 4464 clocks; it is
6732 at n=976 and 9136 at n=1344. These exercise row flush, S wrap/advance
and A index changes with the true column counts and unchanged S/E streams.

The new source/ROM audit passed at 06:10 Asia/Shanghai, including all four
Artix/ZCU104 routed runs. Record:
`build/v3/trials/matrix_pipeline/final_validation.json`. The 72 main runs
check 1583184 values and 3342 macro boundaries; the 24 additional cases check
527728 values and 1114 boundaries. No full-size functional KAT is claimed.

## Seed/MATMUL refinement after 06:10

The original 2048+1024 RAM1 pagination is retained. Continuous seedA input
reuses the two-clock RAM pipeline. Ordinary MATMUL reuses AS+E's existing
128 arithmetic row FFs; four inner terms take 17 clocks. Its PREFETCH_R0 bit
makes the micro word 31 bits, with 223 used words in the 256-word ROM.

| n | KeyGen cycles/checks | Encap cycles/checks | Decap valid or invalid cycles/checks |
|---:|---:|---:|---:|
| 640 | 99106 / 10272 | 166315 / 15584 | 233640 / 15696 |
| 976 | 165469 / 15656 | 272962 / 23696 | 380762 / 23832 |
| 1344 | 227479 / 21552 | 374603 / 32576 | 521743 / 32736 |

Both Hash variants pass all three input vectors and four paths per level,
72 cases. Additional one/three-row A runs pass all four paths at each level,
24 cases. Per-row increments are 4432/6700/9104 clocks. Host RAM boundary
checks now cover 32 words, including 511/512 and 1023/1024. The run harness
records the C++ driver hash and rejects stale executables on build reuse.

Evidence is in `build/v3/trials/mat_pipeline`. See timing.md for the combined
source/ROM audit command and full-A model predictions. The Hash-only tests
can reuse the 06:10 directory because their RTL, vectors and driver are
unchanged; audit.py checks those hashes explicitly. Full-size functional KATs
and board-level testing remain outside the claimed evidence.

## Final source selection

Restore and retain the 06:44 seed/MATMUL RTL after the later area trials.
The final audit matches every current RTL SHA256 against 72 main cases,
24 one/three-row cases and all four routed implementations. That is 2110912
coefficient/byte checks and 4456 macro boundary checks. Standalone Hash
evidence remains valid for both variants because all Hash RTL/driver hashes
are unchanged. The final 26-case controller test additionally exercises
loop0 through 2047, the supported 640/976/1344 values, packed lengths,
the last loop branch and warm restarts.

`build/v3/checkpoint_final` records the exact selection timestamp and includes
source/document snapshots, the nine-program image and the audited report.
Later rejected trial evidence remains in its own directories. Their functional
passes are not substituted for the selected source's resource measurements.
