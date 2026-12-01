# v3 control-only timing model

Implementation: `src/py/uinstv3/cycle_model.py`. Only Python's standard library
is required. It executes the generated combined macro ROM and actual micro ROM.
It models two-stage fetch, branch delay slots, four FF loop counters, RUN/WAIT,
the live 15-to-8 packing phase and fixed Hash trigger-to-ready events. It does
not calculate Keccak permutations, matrix coefficients or shared secrets.

The Hash interface is checked against RTL for both output-cache versions:
absorb-to-ready is 204 clocks and squeeze-to-ready is 202 clocks. Input/output
streaming and waits are counted separately by the microinstruction execution.
Repeated control states can be skipped; `--no-skip` instead steps every clock.

## Functional and timing calibration

The current combined image contains 372 macro words and 223 micro words. All nine
algorithm ranges execute in Verilator, including PCs above 255. There are three
input vectors, two Hash-cache variants and four algorithm paths per level:
KeyGen, Encap, valid Decap and invalid Decap, for 72 runs in total.

These RTL runs use A_ROWS=2, true n-column A rows, full S/E dimensions and
full-capacity data RAM. All intermediate checks and macro boundaries must pass.
The invalid vectors alter the first B' coefficient, last B' coefficient or last
C coefficient. Valid and invalid Decap have identical cycle counts.

| n | Partial-A KeyGen | Partial-A Encap | Partial-A Decap, either result |
|---:|---:|---:|---:|
| 640 | 99106 | 166315 | 233640 |
| 976 | 165469 | 272962 | 380762 |
| 1344 | 227479 | 374603 | 521743 |

## Full-A model results

The preserved 05:16 baseline took 1.82-1.86 times the measured v1 cycles.
Independent control replay identified the matrix scheduling regression. The
current AMATMUL schedule restores 17 clocks per four A coefficients. Continuous
seedA input and row-state reuse for ordinary MATMUL further reduce the totals
to 0.75%-2.09% above v1, depending on level/algorithm. A generation, row control
and the requested Decap digest schedule still differ. See
`timing_diagnosis.md` for the evidence and the full comparison.
Independent v1 sampling/PKH replays also show that S/E generation is faster
in v3, while the generic non-packed public-B Hash input stream is slower.
This explains almost all of the remaining KeyGen-976/1344 non-matrix difference;
it does not imply different Keccak permutation counts.

The following counts execute the complete n-row control schedule in Python.
They are predictions calibrated against partial-A RTL, not full-size KEM KATs.
Both Hash output-cache variants have identical instruction schedules and cycles.
Host preloading, output reads and external interface transfers are excluded.
Internal Hash streaming and instruction overhead are included.

| n | KeyGen cycles | Encap cycles | Decap cycles |
|---:|---:|---:|---:|
| 640 | 2926722 | 2993931 | 3061256 |
| 976 | 6691269 | 6798762 | 6906562 |
| 1344 | 12445047 | 12592171 | 12739311 |

`build/v3/trials/mat_pipeline/timing/full_cycles.json` contains every macroinstruction boundary,
opcode cycle breakdowns, Hash/MAC event totals, ROM SHA256s and model SHA256.
The adjacent CSV contains milliseconds at 100 and 200 MHz. The non-skipping
full-size run is saved separately as `full_cycles_noskip.json`; the final audit
requires both models to agree on all nine totals, macro boundaries and events.

## Reproduction

Run from the hardware repository root inside WSL:

```sh
python3 src/py/uinstv3/cycle_model.py validate build/v3/trials/mat_pipeline/decap1344_hash_lutram_combined --no-skip
python3 src/py/uinstv3/cycle_model.py full --output build/v3/trials/mat_pipeline/timing/full_cycles.json
python3 src/py/uinstv3/cycle_model.py full --no-skip --output build/v3/trials/mat_pipeline/timing/full_cycles_noskip.json
python3 src/sim/v3/audit.py --build-dir build/v3/trials/mat_pipeline --resource-tag matpipe --extra-a-rows 1 3 --hash-root build/v3/trials/matrix_pipeline
```

The audit also requires the final simulation and routed resource reports.
See `README.md` and `resources.md` for their commands and limits.
The standalone Hash RTL and harness are unchanged from the 06:10 checkpoint;
the command explicitly reuses that directory's Hash-only evidence and checks
its source/driver hashes. Core functional and timing evidence is newly generated.

`timing/v1_comparison.json` in the selected trial records all nine comparisons
against the source DOCX cycle table, with document/model/ROM fingerprints.
`build/v3/timing_diagnosis/phase_replay.json` records eight additional v1
sampling/PKH replays and confirms the earlier 15 matrix replays are unchanged.
The final checkpoint includes these files separately from the historical
baseline comparison.
