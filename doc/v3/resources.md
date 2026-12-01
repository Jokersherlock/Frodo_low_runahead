# Resource optimization record

The tables below preserve the selected four-DSP baseline and earlier trials.
The current parameterized soft-MAC integration is recorded separately in
[resources_softmac.md](resources_softmac.md).

Vivado 2024.2, out-of-context synthesis/place/route, full-size A_ROWS=0.
All nine macroprograms are present. Data RAM capacities are never reduced.
Logic LUT excludes LUTRAM. Instruction ROM is additional to the data budget.

## Final selection: seed/MATMUL refinement

The existing 128 arithmetic row FFs are now shared by AS+E and both ordinary
MATMUL modes. No additional operand buffers or RAM are used. The continuous
seedA stream and the revised 31-bit/223-word microprogram are included in all
four routed runs below. All builds retain full data RAM capacities, all nine
macroprograms, original Keccak state DRAM and four MAC lanes.

| Device / output cache | Logic LUT | LUTRAM | FF | DSP | Data RAMB36 | Total RAMB36 eq. | WNS ns |
|---|---:|---:|---:|---:|---:|---:|---:|
| Artix-7 / FF read pointer | 3082 | 180 | 2190 | 4 | 14 | 15 | +0.308 |
| Artix-7 / LUTRAM | 2786 | 408 | 845 | 4 | 14 | 15 | +0.321 |
| ZCU104 / FF read pointer | 3067 | 198 | 2188 | 4 | 14 | 15 | +0.423 |
| ZCU104 / LUTRAM | 2820 | 534 | 862 | 4 | 14 | 15 | +0.359 |

Directories are `synth_{artix,zcu104}_hash_{reg,lutram}_matpipe`. Vivado uses
AreaOptimized_high, 10 ns on Artix and 5 ns on ZCU104. Each configuration has
lower logic LUT and FF counts than its 06:10 counterpart below, while MATMUL
is faster. There is no LUTRAM outside Keccak; the output-cache selector leaves
DRAM1..DRAM8 unchanged. All four source/image manifests match the 72 main KEM
runs, 24 row-boundary runs and nine full-A control-model predictions in
`build/v3/trials/mat_pipeline/final_validation.json`. The final re-audit matches
the restored source by SHA256; the 06:44 audit is also preserved in its original
checkpoint. Setup, hold and pulse-width slacks pass on all four builds, with
zero failing endpoints. Later measured trials are recorded in optimization_log.md.
These are full-capacity OOC results, with the external IO/board limits below.

## Preserved AMATMUL recovery, 06:10 checkpoint

The 17-clock/four-coefficient AMATMUL schedule uses 128 arithmetic row FFs
for AS+E and independent RAM1 B/A accumulator read/write progression for
S'A+E'. Matrix capacities, DSP count, large-matrix placement and Hash state
DRAM are unchanged. Both Hash-cache variants execute identical programs.

| Device / output cache | Logic LUT | LUTRAM | FF | DSP | Data RAMB36 | Total RAMB36 eq. | WNS ns |
|---|---:|---:|---:|---:|---:|---:|---:|
| Artix-7 / FF read pointer | 3098 | 180 | 2191 | 4 | 14 | 15 | +0.347 |
| Artix-7 / LUTRAM | 2806 | 408 | 864 | 4 | 14 | 15 | +0.204 |
| ZCU104 / FF read pointer | 3184 | 198 | 2471 | 4 | 14 | 15 | +0.204 |
| ZCU104 / LUTRAM | 2845 | 534 | 894 | 4 | 14 | 15 | +0.487 |

Reports are `synth_{artix,zcu104}_hash_{reg,lutram}_amat17` under build/v3.
Artix uses 10 ns and ZCU104 uses 5 ns. Relative to the 05:16 slow baseline, the
LUTRAM version adds 295 logic LUT and 158 FF, while recovering v1's useful
inner-product throughput. The FF version adds 292 logic LUT and 140 FF.
All four retain 14 data RAMB36 and 4 DSP; no LUTRAM is inferred outside Keccak.
summarize.py confirms the original DRAM source and connections are unchanged.
This checkpoint's functional/timing evidence is in `build/v3/trials/matrix_pipeline`.
Its final_validation.json passed at 06:10 Asia/Shanghai, matching all four
source/ROM manifests with 72 main KEM runs plus 24 row-boundary runs. These
are OOC internal-clock results; external IO and board integration are untested.

## Preserved baseline checkpoint, 2026-10-20 05:16 Asia/Shanghai

All four reports below have identical RTL and instruction-image SHA256s. The
final audit matches them to 72 partial-A functional runs and the timing ROMs.

| Device / output cache | Logic LUT | LUTRAM | FF | DSP | Data RAMB36 | Total RAMB36 eq. | WNS ns |
|---|---:|---:|---:|---:|---:|---:|---:|
| Artix-7 / FF read pointer | 2806 | 180 | 2051 | 4 | 14 | 15 | +0.063 |
| Artix-7 / LUTRAM | 2511 | 408 | 706 | 4 | 14 | 15 | +0.228 |
| ZCU104 / FF read pointer | 2848 | 198 | 2049 | 4 | 14 | 15 | +0.662 |
| ZCU104 / LUTRAM | 2661 | 534 | 737 | 4 | 14 | 15 | +0.298 |

Artix runs at a 10 ns constraint and ZCU104 at 5 ns. Directories are
`synth_artix_hash_regptr`, `synth_artix_hash_lutram_final`,
`synth_zcu104_hash_regptr` and `synth_zcu104_hash_lutram_final` under build/v3.
The FF cache has 1344 data FFs plus pointer/valid control; its data reset is
retained. State DRAM accounts for the common 180/198 LUTRAM. Only the LUTRAM
output-cache variant adds 228/336 LUTRAM. Encode and loop state contain none.

The no-data-reset FF trial passed function but was not retained. Artix used
the same 2806 logic LUT/2051 FF, with WNS +0.361 ns. ZCU104 increased to 2889
logic LUT/2049 FF, with WNS +0.531 ns. Reports remain in
`synth_artix_hash_regvalid` and `synth_zcu104_hash_regvalid` for traceability.

For the selected reports, summarize.py verifies 14 data RAMB36, no LUTRAM
outside Keccak, the original DRAM source SHA256 and original v2 state-RAM
connections. It also rejects a nominal FF output cache implemented with RAM
or SRLs. These are full-capacity OOC routed results; they do not sign off
external IO timing, a board wrapper or a bitstream.

## Current constraint and withdrawn experiments

The user ruled out converting general register buffers into LUTRAM. Encode
and loop-state tables now use FFs. The user explicitly requested two Hash
output-buffer variants: HASH_OUT_LUTRAM=0 (1344 data FFs with a read pointer) and =1 (LUTRAM
lane buffers). The default remains =1. The original Keccak distributed state
RAM is retained in both. Earlier trials with LUTRAM loop state or Encode are
historical experiments, not current resource claims. Fresh matched reports
and regressions for both Hash variants follow below.

## Matched Hash-output trials

These runs use FF Encode and loop-state storage, the same nine-algorithm image,
AreaOptimized_high and full-capacity data RAM. Original Keccak DRAM source is
unchanged (SHA256 544a8e0dc455b63d787c452c3675906630e639a6287e05dd40d1282bcf63305d).
Both Hash variants pass 16 SHAKE cases and three 640 KEM vectors (valid and
invalid decapsulation) with identical cycles. Other than Keccak, the routed
design contains zero LUTRAM.

| Run | Buffer | Logic LUT | LUTRAM | FF | DSP | Data RAMB36 | Total RAMB36 eq. | WNS ns |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| synth_artix_hash_reg | FF shift | 3777 | 180 | 2048 | 4 | 14 | 15 | +0.186 |
| synth_artix_hash_regptr | FF read pointer | 2806 | 180 | 2051 | 4 | 14 | 15 | +0.063 |
| synth_artix_hash_lutram | LUTRAM | 2511 | 408 | 706 | 4 | 14 | 15 | +0.228 |
| synth_zcu104_hash_reg | FF shift | 3822 | 198 | 2046 | 4 | 14 | 15 | +0.818 |
| synth_zcu104_hash_regptr | FF read pointer | 2848 | 198 | 2049 | 4 | 14 | 15 | +0.662 |
| synth_zcu104_hash_lutram | LUTRAM | 2661 | 534 | 737 | 4 | 14 | 15 | +0.298 |

The Artix constraint is 10 ns; ZCU104 is 5 ns. Each run's summary.json includes
source/image SHA256 manifests and Hash-buffer-only resources. The read-pointer
FF version passes the same 640/SHAKE checks and both timing constraints; it is
retained instead of the shift version. It has 1344 data FFs plus 13 control FFs.
The LUTRAM implementation adds 228 LUTRAM on Artix and 336 on ZCU104; the 180/198
original Keccak state LUTRAM remain present in both output-cache variants.
HASH_OUT_LUTRAM does not change existing DRAM1..DRAM8 instances or their wiring.

The paper names ZCU104 and XC7A200T-2. Artix builds use
xc7a200tfbg484-2; the package is an explicit build choice because the original
Artix board/package was not identified. ZCU104 uses xczu7ev-ffvc1156-2-e.
OOC internal timing is not board-level timing signoff.

## Artix-7 routed trials

Clock constraint: 10 ns. Figures below are post-route.

| Trial directory under build/v3 | Logic LUT | LUTRAM | FF | DSP | Data RAMB36 | Total RAMB36 equivalent | WNS ns |
|---|---:|---:|---:|---:|---:|---:|---:|
| synth_artix_baseline | 4490 | 180 | 2353 | 4 | 16 | 17.5 | +0.147 |
| synth_artix_paged | 4717 | 180 | 3016 | 4 | 14 | 15.5 | -0.360 |
| synth_artix_rom | 4663 | 180 | 3008 | 4 | 14 | 15 | -0.666 |
| synth_artix_compact | 4481 | 180 | 2473 | 4 | 14 | 15 | -0.133 |
| synth_artix_buffer | 3285 | 408 | 1146 | 4 | 14 | 15 | -0.521 |
| synth_artix_dsp | 3146 | 408 | 762 | 4 | 14 | 15 | +0.364 |
| synth_artix_bus | 2946 | 408 | 755 | 4 | 14 | 15 | +0.445 |

The baseline is a diagnostic reference: its flat 3072-word RAM rounded up to
4096 physical words and did not meet the data RAM target. Explicit spatial
pages fix inference. The compact trial uses one 4096-word RAM0 and
2048+1024-word RAM1, a shared macroinstruction register, 15-bit AGU address
adds preserving bank/port bits, 512x28 macro ROM and 256x29 micro ROM.
The compact source snapshot is build/v3/rtl_compact_checkpoint.

Every trial retains zero large-matrix relocation and simultaneous operand
reads. A negative WNS is reported as a timing miss, not a passing frequency.

## Output buffer trial

The buffer trial replaces the 1344-FF shifting SHAKE output buffer with 21 lane
buffers. Each lane has four even and four odd bytes in distributed RAM;
an output pointer selects one 16-bit word. The folded permutation and its
absorb/squeeze interface latencies remain unchanged. No matrix storage is
added. Standalone 16-case SHAKE regression and the complete 640 partial-A
suite pass, without a cycle change.

The DSP trial exposes the existing product stage as an unreset register,
which Vivado absorbs into the DSP. The output stage still adds the BRAM
accumulator on the next clock; no operand registers or extra clocks are
added. Signed 8-bit noise times an unsigned 16-bit coefficient is truncated
modulo 2^16, then masked modulo 2^15 for 640. This also removes an unnecessary
640 input sign-extension mux. Source snapshot: rtl_dsp_checkpoint.

The bus trial reserves B ports for R1 and A ports for R2. All existing
programs obey this narrower v3 ISA contract; RTL assertions check it during
MAC/write activity. Four multiply paths pass at all three n values. Its
source snapshot is rtl_bus_checkpoint.

The subsequent shared trial combines R2/R3's accumulator AGU and start
descriptor. Their advance/clear controls must match. Ordinary MATMUL retained
this arrangement at that checkpoint; the later AMATMUL/MATMUL recovery
separates read progression or uses arithmetic row state as documented in
memory_timing.md.

## ZCU104 routed trials

Clock constraint: 5 ns. Figures below are post-route.

| Trial directory under build/v3 | Logic LUT | LUTRAM | FF | DSP | Data RAMB36 | Total RAMB36 equivalent | WNS ns |
|---|---:|---:|---:|---:|---:|---:|---:|
| synth_zcu104_dsp | 3233 | 534 | 762 | 4 | 14 | 15 | +0.820 |

Reproduction: export_image.py creates memory/ROM initialization files in a
new run directory; run Vivado batch with src/synth/v3/run.tcl from there,
passing the part, clock period, and optional synthesis directive as Tcl arguments.
New runs capture src/rtl/v3 as rtl_snapshot before reading the sources.
Reports and checkpoints
are written into that run directory. Synthesis has A_ROWS=0 explicitly.
