# T2 fixed-time speed-reduction development pilot — preparation (2026-09-27)

This is a separate `DEVELOPMENT_ONLY` four-cell pilot, not a revision of the
hard-closure `PARTIAL_ONE_OF_TWO_LANES` experiment. It reuses the previously
exposed NOMINAL/B0 demand and seed 26082701, the original two-corridor network,
and `NO_EVENT/EVENT × OFFSET_0/OFFSET_STAGGERED`. In the event arm alone,
`u_c_1` changes from 13.89 to 6.945 m/s immediately before the 1500 s step and
returns to 13.89 m/s immediately before the 2400 s step. Passenger permissions
and `u_c_0` remain unchanged. The earlier five-step microprobe established
route-preserving insertion for one vehicle, not full-demand performance.

The runner retains the earlier probe's 0–4500 s, 0.5 s, 9000-step-per-cell
SUMO command, frozen demand generation, initial TLS checks, planned-demand
ledger, finite-horizon system-time lower bound, upstream diagnostics, and
TraCI/native safety observations. Four cells cap traffic execution at 36,000
steps. A failed or unsafe first `NO_EVENT/OFFSET_0` canary stops the remaining
cells; the descriptive interaction is calculated only from four completed,
safe cells. Any failed cell keeps its local logs and failure summary. Server
transfer, if authorized, should start with the small JSON/log evidence, not
bulk trajectories or checkpoints. The staging package must include both this
runner and `run_t2_fixed_time_offset_probe_v01.py`, whose unchanged common
input/metric helpers it imports.

Zero-traffic contract tests pass locally. No traffic run has been made for
this pilot. The formal T2 smoke/campaign remains `HOLD/NOT_RUN`; the pilot
cannot establish the original hard-closure effect, formal PARTIAL behavior,
or traffic-control resilience.
