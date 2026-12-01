# B-stream experiment: stopped

Stopped at the user's request before simulation or synthesis. The intended
deployment favors complete on-chip inputs and autonomous execution.

The selected four-lane implementation in `src/rtl/v3` and `src/py/uinstv3`
was not modified. Its existing resource and timing evidence remains the
reference result.

Partial, unverified work is isolated in `src/rtl/experiments/bstream`.
`src/sim/bstream/prepare.py` is an unused preparation utility; it was not run.
The overlay is incomplete and must not be treated as a working implementation.
In particular, the KEM programs, vectors and streaming test driver were not
completed, and there are no simulation, timing or resource results.

The proposed nine data BRAM36 / ten total BRAM36 figures were capacity
estimates only. They are not measured results and must not enter paper tables.
