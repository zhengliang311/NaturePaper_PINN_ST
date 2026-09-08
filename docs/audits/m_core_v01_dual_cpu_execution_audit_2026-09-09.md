# M-Core v0.1 dual-CPU execution and interpretation audit

## Scope and non-submission boundary

This is an internal reproducibility and scientific-interpretation record for
the urban **road traffic network** study. Here, "network" means a road
transportation network. This file is not manuscript or Supplementary
Information text. Its version, source-freeze, receipt, hash, execution and
validation vocabulary remains in the non-submission reproducibility archive.

The exercise is an uncalibrated deterministic traffic-flow software-model
falsification study. It is not empirical evidence, a causal topology
experiment, a field signal-control evaluation, a feedback-viability result or
a publication-readiness determination.

## Immutable source and returned evidence

The two hosts received the same clean-HEAD source archive:

- source commit: `fde50ea0a24896cc0f593f05e5bcaabcd1ba9706`;
- source tree: `46d2602525ac7fdfb61724b491013f03718cd04a`;
- archive byte count: `5,850,121`;
- archive SHA-256:
  `3891376e1e0fb2bf9e1cbdb72374ada25bf746fab3edc7d61b60e3cb88336ba3`;
- configuration SHA-256:
  `cd136a1cbead73a7607f0e9f907aede6991397b78abc0bb663a12223cea0e30f`.

The retained evidence is under
`reports/verification/m_core_v01_fde50ea/`. It contains 38 files and
4,685,932 bytes: the source-origin record, two 18-file host-evidence trees and
the receiver comparison. The external file SHA-256 of the comparison record is
`26d551a4fe315bf12e69916e364d048071091baa43b7f2f15afe75e43c565645`;
its canonical content SHA-256 is
`aafd68c7bad19b81cea563763a4426ca492372bc73c8441a0c5189f7714cf665`.

## Execution environments

Each host executed two fixed repeats with one visible numerical thread,
`PYTHONHASHSEED=0`, disabled user site packages, and removed `PYTHONHOME` and
`PYTHONPATH` in the child process.

| Role | Python | NumPy | Linear algebra | Interpretation |
| --- | --- | --- | --- | --- |
| CPU1 | CPython 3.13.13 | 2.3.3 | OpenBLAS 0.3.30 | project-declared Python and NumPy bounds observed |
| CPU2 | CPython 3.12.7 | 1.26.4 | Intel MKL 2023.1 | below the project NumPy bound; compatibility diagnostic only |

The runtime difference was intentional for sensitivity detection. CPU2 is not
pooled with CPU1, and neither repeated run is an independent road incident,
road network, city or scientific sample.

## Receiver validation result

The strict receiver returned
`CROSS_HOST_REPORT_BYTES_EQUAL_COMPATIBILITY_OBSERVATION`. It established all
of the following for the retained artifacts:

1. source archive, extracted source inventory, source commit, source tree and
   local validation code were mutually bound;
2. preflight and postflight checksum verification passed on both hosts;
3. all four child processes exited with code zero, and all four reports and
   receipts were present and structurally valid;
4. every report was bound to its run identity and receipt;
5. the two reports within CPU1 were byte-identical, the two reports within CPU2
   were byte-identical, and all four reports were byte-identical across hosts;
6. all four report files had 980,861 bytes and SHA-256
   `15e4ce73cadbac9f3b8277f21eefdcc797903a0a9cead0a62fb40a2b3b3066d1`;
7. every report had canonical content SHA-256
   `0234145811072bdffea8c3099c8017bda58194def6ce72d36ad5c6aa23f79901`;
8. the receiver reconstructed all event/signal schedules, validated the
   retained trajectory and evidence schemas, and rederived all state
   projections from the retained road-density histories under the declared
   tight numerical tolerance.

The receiver intentionally did not rerun the CTM traffic solver, because a
receiver-stack replay would erase rather than expose a finite cross-runtime
difference. A separate local full numerical replay of the common report passed
against the committed implementation. The retained comparison therefore
distinguishes artifact equality from execution authenticity: self-hashes
detect accidental mutation, but they do not cryptographically prove host
identity or that an external process executed exactly as represented.

## Numerical observations

Each report retains 10 simulations: two legacy topology contexts crossed with
five capacity-loss levels, including zero. All 10 completed, with no simulation
error. The complete measurement collection has 720 predeclared diagnostic
projections, of which 144 are zero-dose degeneracies and 576 are
nondegenerate. These are projections of 10 deterministic simulations, not 720
scientific samples.

All scheduled nondegenerate finite-directional gains were below one. Across
the full sensitivity collection:

- DAG context: 288 values, range
  `0.00033407237362046278--0.11435938379598902`;
- CYCLE context: 288 values, range
  `0.00044190891517363558--0.12588197905054599`;
- overall scheduled maximum: `0.12588197905054599`, in the legacy CYCLE
  context using all road cells, the infinity norm, the full horizon and the
  complete output grid.

For the single predeclared primary definition—upstream source/trunk cells,
L2 norm, complete output grid, onset-to-horizon window—the results were:

| Capacity-loss level | DAG directional gain | CYCLE directional gain |
| ---: | ---: | ---: |
| 0.125 | 0.012212579558204871 | 0.018476928777856349 |
| 0.250 | 0.020168923134261937 | 0.026772026497241610 |
| 0.500 | 0.028679537231741877 | 0.035580119785952560 |
| 1.000 | 0.037735761508322113 | 0.041220383222407668 |

Thus the correct development statement is: **amplification at or above one
was not detected among the scheduled v0.1 perturbation directions and
measurement definitions in this uncalibrated traffic-flow model**. The study
does not provide a certified upper bound over the feasible perturbation set;
it therefore cannot conclude that road traffic networks do not amplify or
that the model is generally stable.

The signed boundary-admission burden proxy was positive for both legacy
contexts at every positive perturbation and larger in the CYCLE context:

| Capacity-loss level | DAG proxy | CYCLE proxy |
| ---: | ---: | ---: |
| 0.125 | 0.0378999151644166 | 0.38424998464063265 |
| 0.250 | 0.4335510767664914 | 1.5413378661095294 |
| 0.500 | 2.1976748070109124 | 5.397167630923491 |
| 1.000 | 8.284641862519436 | 16.115173520544147 |

This proxy is neither total delay nor unserved demand because the model has no
explicit external-source queue. The legacy DAG/CYCLE arms also change boundary
and junction structure together, so their contrast does not identify a
feedback-cycle effect.

Across the 10 retained simulations, the largest absolute step and cumulative
mass-balance residuals were respectively
`7.9936057773011271e-14` and `1.7053025658242404e-13`, both below the
configured `1e-12` tolerance. This verifies internal numerical accounting for
this implementation and grid only; it is not solver-grid convergence or an
independent implementation check.

## Decision and next development phase

M-Core v0.1 passes its intended software-model falsification and
cross-runtime reproducibility purpose. It does not pass any empirical,
mechanistic-causal, feedback-viability or publication-readiness threshold.

Development therefore proceeds to M-Core v0.2 without changing scales or
selecting a more favorable v0.1 definition. The next implementation must first
produce a complete result-neutral roster and validator for:

- a matched return-OFF/return-ON union road network with fixed storage,
  junction, signal and paired branch-service structures;
- explicit capacity-location-recovery and feasible initial-state directions;
- real G0/G1/G2 traffic-solver refinements plus a hash-selected G3 sentinel;
- explicit external-source queues and an independently reconstructed augmented
  conservation ledger;
- the full, non-selectively retained output-sensitivity cube; and
- later non-anticipating feedback-viability bounds and independent CTM replay.

Any v0.2 result remains result-informed development. A later confirmatory
exercise requires a new outcome-unread partition and a complete freeze before
its outcomes are inspected.
