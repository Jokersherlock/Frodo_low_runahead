# v3 microinstruction contract

31-bit control word, 8-bit fetch micro-PC, 256-word ROM. Unused words are zero;
word zero is a side-effect-free idle instruction, never DONE.

| Bits | Field | Meaning |
|---|---|---|
| 0 | DONE | Finish the current macroinstruction |
| 3:1 | UPC_ST | 1xx saves a loop return PC and loads count 0..3 |
| 6:4 | UPC_UP | 1xx decrements count 0..3 and branches if nonzero |
| 10:7 | ADDR_CLR | Load AGU addresses 3..0 from decoded starts |
| 14:11 | ADDR_ADD | Advance AGU addresses 3..0 |
| 15 | MACS_EN | Start the four parallel multiply operations |
| 16 | DI_VALID | Present one input byte to Keccak |
| 17 | EX_EN | Trigger absorb or squeeze permutation |
| 18 | RAM_RESET | Request Keccak state RAM clearing |
| 19 | DOUT_EN | Consume one 16-bit Keccak output |
| 20 | STALL | Enter WAIT until Keccak ready |
| 21 | MEM_WEN | Enable decoded byte-lane write mask |
| 23:22 | A_INDEX | 00 normal byte, 10 row low byte, 11 row high byte + increment |
| 24 | LOAD_EN | Load Encode/Decode stream |
| 25 | CONSUME_EN | Consume Encode/Decode stream |
| 26 | CMP_CLEAR | Initialize the small-key equality accumulator to true |
| 27 | CMP_ACCUM | AND one 64-bit key-word comparison into the accumulator |
| 29:28 | ROW_OP | 00 normal/update, 01 load low row half, 10 load high half, 11 flush row |
| 30 | PREFETCH_R0 | Advance the mode1 MATMUL B stream through the existing RAM pipeline |

For AMATMUL, EX_EN with A_INDEX=01 requests squeeze; EX_EN with other A_INDEX
values requests absorb. This makes the trigger independent of the timing of
the last DI_VALID byte. Outside AMATMUL, the macroinstruction selects absorb
or squeeze. A_INDEX=11 must only accompany the high row-index input byte.

## Pipeline and loops

The micro-ROM has two registered read stages. UPC_ST saves the previous
fetch-side PC, corresponding to the instruction immediately after UPC_ST.
UPC_UP has two executed delay slots. They execute on both branch outcomes;
they must be explicitly scheduled. A zero loop count is illegal.

The four loop counts and return PCs are resettable FF registers with one shared
decrementer. Count widths are 12/8/8/8 bits. Each entry must be loaded by UPC_ST
before UPC_UP in every macroinstruction. Simulation tracks initialization and
compares updates with separate reference registers. LUTRAM loop tables were
withdrawn following the user's resource-optimization constraint.

STALL similarly permits the two in-flight slots to execute, then holds fetch.
Keep the slots and held word side-effect-free. WAIT uses the real Keccak ready
interface; no hardcoded 200-cycle timer is inserted in RTL.
DONE must not overlap a branch, STALL or write. One macro completes before the
next instruction enters execution.

The matrix paths share an independent 12-bit product/read counter. AS+E and
both ordinary MATMUL modes retain one 128-bit output row in two resettable
FF registers: ROW_OP=01/10 preload E or the initial result, normal MEM_WEN
updates arithmetic state, and ROW_OP=11 writes the final two words to RAM.
For S'A+E', R2 reads RAM1 B independently of R3 writes on A; ROW_OP loads and
flushes have no effect. No S/B operand cache or holding register is introduced.
A separate 12-bit R0 stream counter handles transposed ciphertext hashes and
mode1 MATMUL prefetch; the byte/word data remains in the existing RAM pipeline.

MATMUL loop0=n/4 (160/244/336), loop1=8 output rows. Its inner body also
launches eight four-lane products in 17 clocks, then preloads/flushes only at
row boundaries. Mode1 uses PREFETCH_R0 on the intervening clocks to keep the
four B operands available for S'B. Mode0 advances the scalar B' operand on
low-half products. Both consume real n terms, regardless of A_ROWS.

AMATMUL loop0 = A_ROWS or n; loop1 = floor((n-1)/84); loop2 = 21;
loop3 = (((n-1) mod 84)+1)/4, hence 13/13/21 for 640/976/1344.
A always uses SHAKE128. Each inner body processes four A coefficients using
eight four-lane products in 17 clocks. Products launch at offsets 0,2,...14;
the preceding result writes at offsets 2,4,...14, then 16. DOUT_EN at offsets
3,7,11,15 consumes exactly four A coefficients. UPC_UP at offset 14 uses
offsets 15/16 as its branch slots. This schedule restores v1's useful inner
throughput; setup, SHAKE and outer-loop costs still differ.
The 16 seedA bytes are fed on consecutive clocks after the two row-index
bytes, using the existing two-clock RAM and byte-mask pipeline.

The S address prefetches the next physical word at a low-half product. The
current word's high half remains in the existing BRAM pipeline for the product
two clocks later. AMATMUL selects its S half from the product counter rather
than the delayed byte mask. AS+E wraps S for each output row; S'A+E' advances
its S word only at the end of an A row. Both selectable MAC implementations
retain the same two-clock product/add interface; no microcode change is needed.

SQUEEZE_STRM emits two words in each four-clock inner iteration. Loop1 is
42/34 at SHAKE128/256, producing exactly 84/68 words per block. One clock
between writes preserves the registered sampler's latency. Raw output
uses the same schedule. The single-tail SQUEEZE keeps its three-clock loop.

Observed standalone Keccak trigger-to-ready latencies: absorb 204 clocks,
squeeze 202 clocks, both SHAKE levels. These exclude input/output streaming.
The Python timing model executes the pipeline and controller states and matches
the complete programs' macro boundaries. See timing.md for full-A predictions.

CHECK scans all 2/3/4 key words without early exit. SELECT then reads the
accepted and rejection candidates through distinct RAM1 ports and writes
the chosen word to dead M in RAM0. No extra data-word register is introduced.

ABSORB_STRM resumes the existing R0 pointer and performs full input blocks.
For packed 640 input, loop1 is 179 or 180 raw bytes according to the live
15-to-8 pack phase (180 at phase 0/14/15, otherwise 179). Packing state survives
macroinstruction boundaries and is cleared at the start of a new hash message.
