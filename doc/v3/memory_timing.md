# Memory layout and timing

Stage-by-stage internal diagrams, complete small-region tables and source
checkpoints are in [memory_lifetimes.md](memory_lifetimes.md).

## Capacity and address units

Physical data RAM: bank 0 = 4096 x 64 bits, bank 1 = 3072 x 64 bits.
64-bit words store eight bytes; coefficients are little-endian 16-bit values.
Sampled S/S' coefficients fit signed 8 bits. B/E/B' coefficients use 16 bits.
Vivado confirms 14 data RAMB36 equivalents (8 + 6) at full capacities.
RAM0 is one 4096-word array; RAM1 is spatially split into 2048+1024 words.
Instruction/control ROM and Keccak distributed RAM are reported separately.

Fixed regions, valid at n=1344 (smaller n leaves unused tails):

| Bank | Word range | Bytes | Use |
|---|---|---:|---|
| 0 | 0..2687 | 21504 | Keygen E/B; public B stays here for encap/decap |
| 0 | 2688..4031 | 10752 | S; overwrite with S' only after B'S is complete |
| 0 | 4032..4047 | 128 | Matrix descriptor table |
| 0 | 4048..4063 | 128 | M=C-B'S, then Decode input; bank-0 port A |
| 0 | 4064..4079 | 128 | Encode(mu) |
| 0 | 4080..4081 | 16 | seedA output/input |
| 0 | 4082..4089 | 64 | seedSE, 32/48/64 active bytes |
| 0 | 4090..4091 | 16 | z |
| 1 | 0..2687 | 21504 | Received B' then E'/regenerated B'' |
| 1 | 2688..3071 | 3072 | C, E''/V, mu, small temporary buffers/tables |

S uses n*8 bytes; a large coefficient matrix uses n*8*2 bytes. No extra copy of
either matrix may be introduced in LUTRAM or a simulation-only array in RTL.
Host-side test vectors are not hardware storage.

The implemented choice has zero B relocations. The user permits B relocation
as a fallback, but prioritizes avoiding both relocation and operand time sharing.

## Keygen lifetime

Generate seedA into RAM1 words 2752..2753 (the future regenerated-ss scratch).
Generate S in RAM0 and E directly into RAM0's B region. AS+E reads S through
RAM0 B, reads/writes E/B through RAM0 A, and absorbs seedA through RAM1 B.
AS+E keeps one output row in 128 arithmetic FFs, preloading E and storing B
only once per row; this removes the BRAM read-after-write recurrence from
the MAC inner loop. These FFs hold sums, not prefetched S/B operands.
After the multiplication, a two-word MOV places the 16-byte seedA in RAM0's
public-key output region. PKH hashes B in RAM0. Thus even keygen produces B
at the same address used by encap/decap. Only a short seed moves.

## Decapsulation lifetimes

1. Inputs: B in bank 0, S in bank 0, received B' in bank 1, C and seeds in
   small regions.
2. Copy only the 128-byte C into M in bank 0, compute C-B'S there, and
   decode mu. Received C is preserved. B'/S stay in their original regions.
3. Derive seedSE'/k'. Compute H(received ciphertext || k') and
   H(received ciphertext || fallback secret) before releasing received B'.
4. S is now dead: generate S' in the same bank-0 region. Received B' is dead:
   generate E' in its bank-1 region. E'' is small and lives in bank 1.
5. Compute V=S'B+E'', C'=V+Encode(mu). B/S' do not move.
6. Compute B''=S'A+E' in place in bank 1.
7. Hash regenerated ciphertext || k' and compare ss/ss'. Select the stored
   received-ciphertext candidate or fallback, with no data-dependent early exit.
   The final 16/24/32-byte key overwrites dead M in RAM0.

The ss/ss' schedule is a user-requested algorithm variation; its exact
cryptographic/version contract must be stated before claiming standard KAT
compatibility. Both acceptance and rejection paths must be tested.

## Ports and latency

Each bank has two read ports; only port A writes. Data reads take two clocks,
including the output register. A write applies on the active clock edge.
Byte write enables must preserve all other bytes. Distributed RAM in Keccak
uses synchronous writes and asynchronous reads.

Port conflicts must be eliminated by placement. Operand holding registers,
alternating operand fetches, and conflict-induced stalls are not allowed.
Byte lane masks are delayed by the two-clock read latency. Bank/port selectors
use the current AGU fields, which remain stable for the entire macroinstruction;
the microcode provides the required read latency after initializing an address.

| Operation | RAM0 A | RAM0 B | RAM1 A | RAM1 B |
|---|---|---|---|---|
| AS+E | E row preload / B row flush | S | unused | seedA while absorbing |
| S'A+E' | seedA while absorbing | S' | E'/B' write | E'/B' read |
| S'B+E'' | B | S' | E'' row preload / V row flush | unused |
| C-B'S | M row preload / result row flush | S | unused | received B' |

Ordinary MATMUL reuses the same 128 arithmetic row FFs as AS+E, so its
product loop also has no accumulator RAM traffic. There is no additional
row or operand buffer. AMATMUL right=1 reads the next accumulator on RAM1 B while writing
the preceding result on RAM1 A; its read and write addresses advance
independently. AS+E uses no accumulator RAM traffic inside the product loop,
then flushes two words per row. R1 always uses B; R2 uses B only for right
AMATMUL. Read data and MAC results obey the existing pipeline latency.
Simulation assertions reject distinct operands sharing a port and mismatched
addresses when a read and write do share a port. No conflict is handled by
alternating operand fetches.

## Relationship to the paper

The basis is archive/TC/tex/methodology.tex, Storage Planning: compact signed
S, short-edge contiguous layout, E/B in-place accumulation, and two RAMs of
4096x64 and 3072x64. The paper relocates a large B between banks during
decapsulation. v3 generates public B directly in RAM0; received B' arrives
in RAM1. A 16-byte seedA moves during keygen, and the 128-byte C is copied
for B'S. B and S never
move; S and received B' are overwritten only after their last use.

Metadata tables are placed at the ends rather than the first sixteen words,
so the main matrix region starts at word zero. This does not add storage.

At n=1344, B/E plus S occupy 21504+10752=32256 bytes of RAM0's 32768 bytes.
RAM1 needs 21504 bytes for received B'/E'/B'' and 3072 bytes for all small
regions. E'' is only 8x8x2=128 bytes. Its coexistence with E' therefore needs
21632 bytes, not two 1344x8 matrices. Full S' is already in RAM0. Sampled S/S'
uses signed bytes without changing SHAKE's full-size output or its CDF.

The exact fixed small regions and descriptor assignments are in
src/py/uinstv3/memory_layout.py and kem_programs.py. validate() checks region
overlap/capacity and distinct operand ports at all three security levels.

## Idle host interface

host_en requests a RAM access only while busy=0. Bank/address are physical
64-bit word addresses, host_wstrb selects bytes. Writes commit on the request
edge; reads assert host_ready with host_rdata two rising edges after the
request is presented. host_en must be low during an algorithm. No host/core
arbitration or operand time sharing occurs during execution.

## Partial-A tests

n is never reduced. A_ROWS limits only the number of A rows generated/used.
AS+E tests compare the first A_ROWS output rows. S'A+E' tests compare
E' + S'[:, :A_ROWS] * A[:A_ROWS, :]. Each A row still has n coefficients.
Hashing a complete reference matrix loaded by the host is a separate phase
test, not proof of full-size end-to-end RTL correctness.
