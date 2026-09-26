# Changelog

## 2026-09-21 — Cross-generator set-valued T1 result

- Froze a structurally different continuous-domain search after the negative
  four-start diagnostic: synchronous DE/rand/1/bin uses an exact 4,096-call
  budget for each candidate mechanism and information row. Five new development
  profiles and eight new one-shot validation profiles are disjoint from all
  prior cohorts and the old Halton bank; the original V8 remains unused.
- Implemented the server-only G5/W8 runner with truth-blind search inputs,
  reference-stage caches, complete-stage barriers and independent post-search
  truth diagnostics. A reachable fractional-time defect in the reused supply
  CTM arm was corrected so the 0.25 s-aligned W profiles retain their declared
  recovery times; existing integer-time profiles are numerically unchanged.
- Preserved and stopped the first GPU2 execution attempt after its 10-worker
  thread pool used only about one CPU core and completed no reference in the
  first 24 minutes. The execution layer now uses one process per reference;
  the frozen search, profiles, random streams, budgets and decision rules are
  unchanged, and the W cohort was not generated.
- Completed the process-based formal run on GPU2. All 40 development rows and
  all 64 one-shot validation rows retained only the generating mechanism; all
  26 post-search same-parameter diagnostics were feasible. The run closed
  851,968 objective evaluations, 784,256 actual LTM trajectories, caches,
  physical ledgers and the prespecified event order. W is consumed. This
  authorizes only a separately frozen probabilistic-observation R+ study, not
  Hybrid, GP3, real-network resilience or submission claims.
- Froze the resulting minimal probabilistic-observation study before new
  traffic evolution. New RG5/RW8 profiles compare ES-MDA, strong-constraint
  multi-start 4D-Var with a Laplace ensemble, and resample-move smoothing under
  the same Poisson interval counts, 20% MCAR, asynchronous availability,
  exact-LTM call cap and 512 reported draws. Mechanism identity remains known;
  the study is a conditional synthetic R+ qualification, not GP3.
- Clarified the particle smoother before any RG/RW traffic evolution: adaptive
  tempering now targets conditional ESS, while absolute ESS remains solely the
  resampling trigger. Three fixed move stages per issue preserve the 4,096-call
  method budget; stages remaining after beta reaches one are posterior
  rejuvenation rather than zero-increment bridges.
- Closed the remaining pre-orchestration R+ contracts without traffic
  evolution. SMC now uses a strictly positive diagonal weighted-variance move
  covariance and a reporting-only systematic resample; observation and method
  streams use component-keyed SeedSequence construction. The 64-start SciPy
  1.17.1 4D-Var options, hard call caps, 19-point Hessian, strict Laplace and
  rejection-truncation rules are explicit. Future-interval normalization,
  skill, linear quantiles, score tolerance, fixed-order ties, common execution
  environment and final statuses are also fixed. The complete request and run
  ceilings were tightened to reflect the 4,006-call 4D-Var schedule rather than
  padding it to 4,096. Reference ordinals and every legal method-stream stage
  are now schedule-independent, and a per-start 4D-Var cap retains that path's
  deterministic best evaluated point; full orchestration remains fail-closed.
- Completed the zero-traffic R+ implementation and orchestration review. The
  common prior is solved once, adaptive caches remain method-reference private,
  all three methods run before the same-coordinate truth diagnostic, and the
  development-selected method cannot be replaced after one-shot validation is
  consumed. Linux process parallelism is by reference on one software
  environment; compact outputs are limited to `run.log` and
  `run-summary.json`. Physical/technical failures retain honest partial resource
  accounting, including common-prior and completed-development work. Forty-two
  zero-traffic tests and the contract preflight pass; no RG/RW traffic state has
  yet been evolved.
- Removed structurally constant recovery targets before the first RG/RW run.
  Supply-loss recovery is scored at 2100/2400/2700/3000 s and 2700/3000 s;
  demand-contraction recovery is scored at 2100/2400/2700 s and 2700 s. Every
  retained coordinate varies over the frozen common prior, so constant values
  can no longer dilute CRPS or force coverage toward one. Coverage is now
  averaged within each profile-mechanism reference and then equally across
  references; raw pooled-target diagnostics remain report-only.
- Completed the formal R+ v0.1 development run from source `d7510d8` on one
  exact GPU2 environment. All ten RG references completed without physical,
  runner, infrastructure or traffic-solver invalidity, but no method qualified and RW01--RW08 had no validation
  traffic or observations; the validation queue remained unconsumed. ES-MDA and resample-move SMC achieved positive
  CRPS skill at both issue times yet severely undercovered future traffic
  states; 4D-Var/Laplace failed on all references because the constrained mode
  or Hessian was incompatible with the frozen interior central-Laplace
  construction. The negative result and exact resource accounting are retained
  in the compact formal evidence and result audit.
- Added a consumed-RG-only diagnostic that pairs each CTM truth with the
  independent LTM truth at the same parameters. It attributes common-prior
  interval misses, measures signed generator displacement by sensor and time,
  and evaluates exploratory leave-one-profile-out residual intervals under an
  exact 1,044-run traffic budget. The full future-state estimand is retained.
- Completed the RG-only diagnostic on GPU2. Same-parameter LTM futures were
  generally highly covered, while strict CTM coverage was low. Every paired
  LTM-covered/CTM-missed target lay at most 1.365e-11 vehicles outside its
  interval; a report-only 1e-10-vehicle endpoint sensitivity reversed the
  apparent undercoverage. The formal v0.1 negative and untouched RW cohort
  remain intact; numerical boundary and probability-calibration design now
  precede another RG qualification attempt.
- Completed the consumed-D04 four-start diagnostic. All four independent
  36-axis-plus-104-neighborhood paths remained above the fixed 0.5-vehicle
  tolerance; the joint minimum was unchanged at 0.558183 vehicles, while the
  post-search same-parameter residual remained 0.035063 vehicles. Exact budgets,
  cache accounting and physical diagnostics closed. The local-template route is
  stopped on D04; K=8/K=16 are not attempted, and any replacement must use new
  development data and a structurally different continuous or global search.
- Completed the frozen D4 complete-search run: 31/32 rows separated the
  generating mechanism, while one D04 sparse terminal row remained empty at a
  0.558183-vehicle best residual. Its 0.035063-vehicle same-parameter residual
  identifies search coverage, not forward incompatibility, as the failure.
  V8 reference generation did not start; no R+, Hybrid or GP3 work was
  authorized.
- Completed a prespecified 104-neighbor, four-scale retrospective XG07
  endpoint diagnostic. One two-coordinate perturbation had a 0.499496-vehicle
  residual, only 0.000504 vehicles below the existing tolerance. Exact budget:
  one CTM and 105 LTM runs; this case-specific finding does not upgrade the
  negative cross-generator qualification.
- Ran a bounded retrospective local-search diagnostic on five consumed
  fixed-bank omissions: 5 CTM and 185 exact-LTM trajectories, with 36
  neighbors per case. Four cases gained a feasible same-mechanism candidate;
  XG07 remained above 0.5 vehicles. No original qualification was revised.
- Completed the separate GPU2 CTM grid diagnostic on consumed XG01/XG06 and
  XG02 profiles. Six refined CTM and three same-parameter LTM runs yielded 24
  observation residual rows with exact budgets and no hard physical violations.
  XG01/XG06 full-information terminal residuals decreased by roughly half at
  each grid refinement; this supports a substantial 25 m discretization effect
  but does not requalify the original fixed-candidate estimator.
- Completed the prespecified 16-reference CTM-to-LTM qualification with exact
  budgets: 16 CTM and 8,208 LTM runs, 64 evaluation rows, 128 valid finite-set
  inclusions, 524,288 fixed-bank objectives and 64 post-search truth residuals.
  Seven supply-loss rows had empty finite sets at the full-information 3600 s
  endpoint. Five reflected finite-bank omission; two also had nominal-truth
  CTM--LTM residuals above 0.5 vehicles. The fixed estimator did not qualify;
  no R+ or Hybrid confirmatory comparison was started.
- Prespecified a separate exploratory fixed-Courant grid diagnostic on two
  consumed failure cases and one consumed control; it does not reopen the
  negative qualification or use an independent holdout.

## 2026-09-20 — Off-grid, diagnostic and SUMO-envelope results

- Completed the eight-seed A02 collapse diagnostic: hard clipping produced two
  zero fields with zero component gradients, whereas the matched sigmoid map
  prevented collapse but detected no shock in any best state and did not
  establish a competitive or equal-compute strong-form baseline.
- Added a prospective fixed-incident discontinuous-flux entropy-germ
  qualification with 15 non-degenerate Riemann states, three fixed grids and a
  server-only budget of 45 runs, 2,205 steps and 264,600 cell updates.
- Completed all 45 interface runs in a supported Python 3.11 environment with
  exact budget closure and all non-refinement checks passing, but retained a
  negative qualification because only 12/36 dynamic state-time rows met the
  fixed integrated-L1 order. A Python 3.10 HPC run was retained as
  out-of-contract evidence; all non-environment summary fields matched exactly.
- Made the fixed-interface runner reject Python outside the project's declared
  3.11--3.13 range before reading its config, creating output or calling the
  traffic solver.
- Added a separate prospective contact-phase oracle for two homogeneous
  triangular-LWR contacts on five nested grids. The fixed design compares the
  Godunov solution with both exact continuum cell averages and an independent
  binomial linear-upwind solution.
- Retained the contact-phase result as negative: all 10 runs closed their fixed
  budget, phase coverage, conservation and Godunov--binomial checks, but the
  two finest-four slopes were 0.445386 and 0.442850, below the fixed 0.45 lower
  bound. The first attempt's adjacent-grid `zip(strict=True)` error was fixed
  without changing any scientific setting or criterion.
- Added a prospective two-arm project-native strong-form comparator selection
  on the consumed A01--A06 development scenarios. The matched sigmoid methods
  isolate one learnable global artificial-viscosity coefficient across four
  paired algorithmic seeds per scenario; the fixed design includes 48 neural
  runs, method-specific technical eligibility, positive-time collapse checks,
  per-seed stability, a practical aggregate-improvement requirement, and a
  pre-training Godunov--analytical consistency stop.
- Completed all 48 comparator runs with exact neural and finite-volume budgets
  and no technical failures. Global artificial viscosity reduced the aggregate
  error and won all 16 shock seed pairs, but failed the fixed A01 mass/stability
  conditions; the inviscid method failed the fixed A03 localization condition.
  No comparator was selected, so the B01--B06 dual-budget holdout was not run.
- Stopped the trilinear off-grid challenge in Stage A after 38/64 assessment
  rows failed exact-LTM checks; no CTM references were run, and the fixed
  response tensor is no longer allowed to decide compatibility or ranking.
- Completed the moving-shock diagnostic qualification after a minimal JSON
  scalar fix: analytic and smooth routes qualified, while finite-volume
  arithmetic and shock-phase findings kept training and GP1 claims paused.
- Passed all four saturated SUMO service-envelope validations, then stopped
  before event arms because the `phi=0.5` no-event baseline was K1 rather than
  K0 after 907.8 s.
- Added a two-arm, 12,000-step no-event service-margin diagnostic using only
  the frozen capacity staircase's per-cycle minimum upper service actions;
  every outcome leaves the original CTM-to-SUMO transfer unauthorized.
- Added a truth-blind exact-LTM off-grid inversion with a fixed Halton bank,
  separated primary and competitor starts, and deterministic pattern
  refinement; the finite search does not claim continuous-domain uniqueness.
- Added an 18-run finite-volume arithmetic and shock-phase certificate that
  replays every legacy-positive entropy candidate, freezes the prior positive
  control-volume counts, and cannot change the original qualification status.
- Completed the two-arm service-margin run with reproducible K0 classifications,
  but downgraded its physical interpretation after persisted stderr exposed
  analysis-window emergency stops and an actually used missing-green connection.
- Completed the exact-LTM inversion with 47/64 passing rows and no CTM runs;
  thirteen rows were search-induced false empty sets, while four exact feasible
  alternatives established tolerance-dependent, set-valued parameter recovery.
- Enclosed all 29 legacy-positive finite-volume entropy candidates within the
  measured binary64 update residual and recorded phase-aligned error patterns;
  the original finite-volume rejection and all training/publication holds remain.
- Added a 768-run phase-matched continuum comparator across all MS01--MS16 and
  fixed direct-script import plus runtime-environment reporting for the
  arithmetic certificate.
- Replaced T1 point recovery with a finite mechanism-family feasibility and
  parameter-set extent design, separating four development profiles from eight
  deterministic Latin-hypercube holdouts and prohibiting CTM in this round.
- Completed that T1 study with 32/32 separated development rows followed by
  64/64 separated one-shot holdout rows; 48--983 correct-family candidates per
  holdout row preserve set-valued parameter recovery, and no CTM was run.
- Added a prospective cross-generator set-valued T1 qualification with sixteen
  new 25 m CTM references and a shared fixed 4,096-point exact-LTM bank per
  mechanism. Integer-second Latin-hypercube times keep CTM and LTM coordinates
  identical; complete-matrix, nested-set, exact-budget and orthogonal failure-
  reason checks fail closed before a scientific status can be emitted.
- Qualified the phase-matched finite-volume continuum comparator in all 16
  moving-shock scenarios; observed 400--1600-cell orders ranged from 0.976902
  to 1.000000, while GP1 and further training remained unevaluated.
- Added a server-only SUMO physical correction and recalibration study with a
  two-second yellow transition, equal-visibility zipper merge, 21 new service
  points and four no-event arms; old no-yellow calibration values are excluded.
- Qualified the fixed MS01--MS16 representation-specific diagnostic suite for
  prospective method evaluation through a zero-solver synthesis of 48 native
  finite-volume grids, 29 enclosed entropy candidates and 768 phase records;
  prior PINN conclusions, GP1, training and publication remain unchanged.
- Stopped the corrected SUMO network after its one 1,000-step witness reproduced
  an emergency-braking warning; a read-only 51-snapshot probe then localized the
  event to a free-moving cross-junction leader and a closed zipper connection,
  without authorizing a physical parameter change.
- Completed the one-run, 1,000-step internal-links witness with zero traffic
  diagnostics, collisions, teleports, ledger residual or signal-readback error;
  both A inputs used explicit internal lanes. The network-wide factor only
  authorizes design of a fresh service calibration and does not isolate A.
- Completed one GPU2 execution of the fresh 21-point internal-links service
  calibration at `467a670`: 137,550 SUMO steps produced a nondecreasing service
  staircase and strict brackets for 0.625 and 1.25 veh/cycle, with zero traffic
  diagnostics, collisions, teleports, ledger residuals or readback mismatches.
  This authorizes design of internal-links no-event conditions only.
- Fixed a source-faithful homogeneous triangular-LWR adapter contract against
  WE-PINNs commit `f68c6f3`, including six non-overlapping analytic scenarios,
  the paired strong-form comparator, and separately counted neural and Godunov
  development budgets; no six-scenario development training has been run.
- Completed the bounded GPU2 source-parity preflight at project commit
  `eee0e76`: exact clean upstream `f68c6f3`, WE-PINN and strong-form PINN each
  performed one finite update on A01, with 121,920 and 4,520 network-point
  evaluations respectively and no validation, finite-volume or L-BFGS work.
  The earlier direct SSH execution session ended before output creation or any update;
  the single detached completion supports prospective six-scenario design only.
- Completed the six-scenario homogeneous triangular-LWR Stage-A development run
  at project commit `4932f8d`: all 12 neural trainings and exact budgets closed,
  but WE-PINN used 27.8985 times the standard PINN's network-point evaluations
  and 2.4670 times its wall time. The standard A02 run collapsed to zero while
  the Godunov reference had lower relative L1 error in all six scenarios, so the
  result remains development-only pending compute-matched, multi-seed holdouts.
- Completed the four internal-links no-event boundary conditions after retaining
  a zero-step short-via accounting failure and applying the minimal observation
  repair at `e6b97ac`. All four r2 arms were technically valid, but both LOWER
  boundaries failed while both UPPER boundaries were K0, so the fixed CTM-to-SUMO
  event-migration route stops as service-boundary-sensitive without event runs.
- Added the A02 two-arm, eight-seed collapse diagnostic comparing the original
  hard-clamped strong-form PINN with an otherwise matched differentiable bounded
  output, including terminal-versus-best-state diagnostics and explicit budgets.

## 2026-09-20 — Off-grid, diagnostic-qualification and SUMO-envelope designs

- Added an eight-reference downstream-only off-grid challenge using a common
  250-trajectory LTM response tensor, issue-specific exact proposal checks and
  a maximum budget of 770 LTM plus eight CTM solves.
- Replaced the invalid common moving-discontinuity quadrature with
  representation-specific analytic, smooth-field and native finite-volume
  diagnostics; the zero-training server budget contains 16,128,000 cell updates.
- Added a CTM-to-SUMO K1/K2 transfer falsification using lower and upper
  realizable signal-service envelopes, four saturated validations and six
  network conditions within 60,000 SUMO steps.
- Independent review corrected smooth non-convergence classification, early
  off-grid severity competitors and accounting of completed invalid solves;
  32 traffic-mocked local tests pass.

## 2026-09-20 — Downstream-only T1 and diagnostic-oracle results

- Completed 54 LTM and two 25 m CTM runs with the exact 201,600-step budget;
  downstream-only sparse and full compatible sets remained `9/6/1/1` for both
  mechanisms, falsifying upstream-channel necessity in this fixed finite case.
- Completed the zero-training moving-shock oracle with 768,000 Godunov cell
  updates; the unchanged four-point face diagnostic falsely rejected all 16
  exact entropy shocks while detecting all 16 anti-entropy discontinuities.
- Paused further training of the current weak control-volume PINN candidate and
  qualified earlier control-volume mass/entropy summaries as invalid for
  moving-discontinuity claims; L1 and other unaffected records remain retained.

## 2026-09-20 — Downstream-only T1 counterexample and moving-shock diagnostic oracle

- Restricted the fixed T1 supply-versus-demand comparison to three downstream
  count channels by slicing the original delayed sparse-mask realization;
  Stage A now stops before CTM whenever either full-information target is not a
  singleton.
- Added a zero-training oracle that applies the unchanged four-point
  control-volume mass and Kruzkov diagnostics to exact entropy shocks,
  anti-entropy Rankine--Hugoniot discontinuities and the Godunov comparator.
- Fixed compact server budgets of at most 54 LTM plus 2 CTM runs for T1 and
  768,000 Godunov cell updates for the diagnostic oracle; local tests execute no
  traffic evolution.

## 2026-09-20 — NDW VILD content profile and sequence scheduler

- Read the official main DBF on GPU1 without dynamic products or traffic values;
  froze 23 reviewed point types and excluded the two documented floating types.
- Corrected zero-sentinel handling, verified the internal 6.13.A version record,
  and constructed a closed 9,768-node directed successor graph.
- Added a six-slot UTC scheduler that validates the server before waiting,
  preserves ordered prior summaries, retries only the same slot within its
  fixed window, and does not replace missed slots.

## 2026-09-20 — NDW directed-topology metadata sequence design

- Fixed six prospective snapshots and event-episode deduplication before any
  spatial outcome, with no runner-up event and no first-success stopping.
- Bound current references to the officially active VILD 6.13.A table and
  required distinct ordered sites on one directed successor path.
- Kept traffic values inaccessible; unresolved DBF member and field layout now
  stops before any dynamic product download pending a server schema preflight.

## 2026-09-20 — T1 supply-loss versus demand-contraction result

- Completed the fixed 54-LTM plus two-CTM run with the exact 201,600-step
  budget and zero hard physical violations.
- Both external references retained only their correct mechanism branch from
  1500 s and contracted to their target profiles by 2700 s.
- Preserved the supply arm's narrow 0.01923-vehicle terminal envelope margin
  and limited the finding to the fixed network, mechanism family and sensors.

## 2026-09-20 — T1 supply-loss versus demand-contraction design

- Replaced a generic demand-multiplier grid with a 54-member, two-mechanism
  library whose demand-contraction branch matches the supply-loss branch's
  quasi-steady downstream throughput.
- Added a zero-traffic analytic identity/rank screen and an internal LTM
  structure stage that must pass before either 25 m CTM reference can run.
- Preserved the five count channels, delayed sparse mask, issue times and
  half-vehicle envelope; the fixed maximum budget is 56 solver runs.

## 2026-09-20 — NDW full-candidate structured-linkability result

- Mapped all 20,531 current flow-and-speed candidates by exact ID before dynamic
  access; 16,161 retained a supported structured direction and road reference.
- The fixed event had 45 mapped sites within 3 km and three direction-compatible
  sites, but no two shared one `(specificLocation, measurementSide)` key.
- Preserved the scientific negative without reading traffic values or changing
  the event, radius or direction threshold; the next step requires official topology.

## 2026-09-20 — T1 CTM-to-LTM cross-generator finite-identifiability result

- Completed the fixed one-CTM plus 27-LTM run with the exact 100,800-step
  budget, zero hard violations and numerical-precision vehicle ledgers.
- Both sparse and full compatible sets contracted from 9 to 6 to 1 to 1 and
  retained the on-grid target across the independent numerical generators.
- Recorded the narrow 0.01923-vehicle terminal margin to the fixed envelope and
  directed the next falsification to unknown-demand confounding, not PINN training.

## 2026-09-20 — T1 CTM-to-LTM cross-generator finite-identifiability design

- Fixed one 25 m Godunov-CTM reference outside the unchanged 27-member
  independent-LTM candidate tensor while preserving the five minute-count
  channels, delayed sparse mask, issue times and half-vehicle envelope.
- Defined mutually exclusive empty, parameter-compensation, non-unique and
  target-singleton outcomes; minimax residuals remain explanatory only.
- Direct-loaded the same independent LTM file in the reused physical runner to
  avoid an unused package initializer; no traffic mathematics or budget changed.

## 2026-09-20 — NDW full-candidate structured-linkability design

- Fixed a new current snapshot that maps every eligible v3 measurement site to
  exact-ID legacy direction metadata before either dynamic product is acquired.
- Required an identical `(specificLocation, measurementSide)` key, circular
  event-direction agreement and a value-blind, non-replaceable site-pair order.
- Kept raw feeds in a server temporary directory and limited the interpretation
  to one current structured road-direction pair; no server snapshot has run yet.

## 2026-09-20 — T1 sparse-asynchronous finite-library identifiability result

- Completed all 27 fixed independent-LTM candidates with the exact 97,200-step
  budget, zero hard violations and maximum relative ledger error below 2.45e-14.
- The fixed sparse compatible set contracted from 9 to 6 to 1 to 1 candidates;
  remaining supply was unique at 1500 s and the joint truth at 2700 s.
- Retained the result as one same-model finite-library development finding, not
  continuous, off-grid, empirical-missingness or PINN evidence.

## 2026-09-20 — T1 finite-identifiability server import correction

- Preserved the GPU1 preflight failure before any output directory or traffic
  evolution: an unrelated eager SciPy import lacked a compiled component.
- Loaded the same standalone independent LTM file directly, avoiding the unused
  package initializer without changing the solver or scientific contract.

## 2026-09-20 — T1 sparse-asynchronous finite-library identifiability design

- Fixed a 27-member supply-loss/recovery candidate library on the completed T1
  independent LTM, with five minute-count channels and one 20% delayed mask.
- Defined componentwise half-vehicle compatibility sets at four issue times and
  a full-count information upper bound before any inverse-model development.
- Fixed the 97,200-step server budget, future-information falsification,
  physical validity checks and development-only interpretation; no traffic
  evolution has yet been run.

## 2026-09-20 — NDW legacy direction-mapping metadata result

- Completed the corrected server probe on the 9,810,861-byte official legacy
  site table; all three fixed exact IDs matched uniquely at zero coordinate
  separation.
- Recovered structured west/east/east directions and VILD location references
  for 3/3 targets, establishing metadata-schema feasibility only.
- Kept the completed current-event snapshot unchanged and required a new,
  result-blind full-candidate mapping before any directional linkage claim.

## 2026-09-20 — NDW legacy source-envelope parser correction

- Retained the first completed download as a technical failure because the
  official DATEX II v2 model was wrapped by the live NDW SOAP envelope.
- Restricted the repair to recognizing and reporting that reachable wrapper;
  target IDs, metadata fields, tolerances and decision rules were unchanged.

## 2026-09-20 — NDW legacy direction-mapping metadata probe design

- Fixed the three nearest exact site IDs retained by the completed current-event
  probe and one anonymous official legacy measurement-site table.
- Limited eligibility to structured `measurementSide`, a structured road
  reference and a coordinate match; free-text names and traffic values are not
  used.
- Restricted raw acquisition to a server temporary directory and kept any
  successful mapping from retrospectively changing the completed snapshot.

## 2026-09-20 — NDW current event-report linkability probe result

- Completed the single fixed server snapshot with 3.40 MB of temporary official
  feed payloads and valid 60 s measurement/product-time alignment.
- The selected accident report had 69 target measurement sites within 3 km, but
  none exposed direction through the fixed strict site-name rule.
- Retained the directional-linkage negative without reading traffic outcomes,
  replacing the event, enlarging the radius or decoding opaque equipment names.

## 2026-09-20 — NDW current event-report linkability probe design

- Fixed one result-neutral current event-report selection before inspecting site
  coverage or traffic values, with no event replacement after a negative match.
- Limited candidate linkage to two 3 km, direction-compatible sites with explicit
  60 s `anyVehicle` flow and speed mappings and source-error handling.
- Restricted all official-feed acquisition and raw XML processing to a server
  temporary directory; only a short log and compact summary may be retained.

## 2026-09-19 — Physical T1 merge--diverge CTM--LTM result

- Completed the fixed six-run comparison with the exact 32,400-step and
  1,620,000-cell-update budget; all 14 predeclared checks passed.
- Observed smaller timing and curve errors on the 25 m than the 50 m CTM grid,
  with zero hard violations and numerical-precision vehicle ledgers.
- Retained the cross-solver falsification of the auxiliary source-boundary
  non-arrival expectation and replaced its invalid aggregate-storage argument
  with the local shock and recovery-wave timing explanation.

## 2026-09-19 — Physical T1 completion-log serialization fix

- Reused the compact NumPy-scalar serializer for the one-line completion log
  after the full r4 summary had already been written successfully.
- Kept the complete r4 summary as the scientific result and avoided repeating
  six settled traffic evolutions solely to regenerate a derivative log line.

## 2026-09-19 — Physical T1 compact-summary serialization fix

- Preserved the completed but unserialized first full traffic evolution attempt
  and fixed compact JSON writing for NumPy scalar booleans and numbers.
- Added a focused regression check; the physical configuration, numerical
  methods, budgets and acceptance criteria remain unchanged.

## 2026-09-19 — Physical T1 merge--diverge CTM--LTM design

- Fixed a five-link, physically dimensioned equal-priority merge and full-FIFO
  diverge problem with the event applied only at the downstream PRIMARY sink.
- Added an independent cumulative-curve LTM node implementation and a paired
  six-run comparison against 50 m and 25 m Godunov CTM grids.
- Fixed analytical backspill times, named boundary/link/movement curves, timing
  and curve tolerances, the exact 32,400-step budget, and development-only scope
  before any 90-minute traffic evolution.

## 2026-09-19 — Moving-shock PINN fixed-coverage revision result

- Completed all 16 fixed MS09--MS16 method--scenario runs with the exact declared
  318,767,104 training network-point evaluations and no non-finite or density-
  domain violations.
- The weak candidate was lower in only 1/8 scenarios for both predeclared
  metrics; its mean L1 and control-volume mass residual were respectively
  48.55% and 32.68% higher than the strong-form baseline.
- Closed the coverage-only revision route without adding control volumes,
  changing seeds or weights, appending scenarios, or selecting favourable cases.

## 2026-09-19 — Moving-shock PINN fixed-coverage revision design

- Fixed a new eight-scenario cohort balanced across shock direction, speed
  magnitude and density jump, with no scenario or seed reused from the first slice.
- Increased fixed weak control volumes from 64 to 256 and matched the strong-form
  physics budget at 4,096 points per step; model, optimizer, losses, control-volume
  dimensions and evaluation definitions remain unchanged.
- Declared 318,767,104 training network-point evaluations and retained development-
  only interpretation without a GP1 or publication decision.

## 2026-09-19 — Physical CTM refinement result

- Completed the fixed 12.5 m, 0.5 s event-arm run with the exact declared
  10,800-step and 1,296,000-cell-update budget.
- Reduced analytical source-restriction-onset error from the frozen 25 m value
  of 8.714 s to 4.214 s, with zero hard violations and numerical-precision mass
  balance; all six fixed development checks passed.
- Preserved the prior coarse-grid `DEVELOPMENT_HOLD`; the three-grid sequence
  supports near-first-order convergence for this scenario but does not pass G3.

## 2026-09-19 — Physical CTM--LTM development result

- Completed the fixed six-run, 90-minute comparison on one GPU1 CPU process;
  realized solver and cell-update counts exactly matched the declared budget.
- Confirmed mass conservation, invariant-domain compliance, full-tail recovery,
  curve agreement and per-metric non-worsening from 50 m to 25 m CTM resolution.
- Retained `DEVELOPMENT_HOLD` because the 50 m source-restriction onset differed
  from the independent LTM by 17 s, exceeding the fixed 12 s tolerance; analytical
  shock timing and near-first-order refinement support coarse-grid under-resolution.

## 2026-09-14 — Moving-shock PINN development result

- Completed all 16 paired method--scenario runs on one GPU1 device with equal
  optimizer steps, network-point budgets and initial parameters.
- Found no consistent advantage for the weak control-volume plus entropy
  candidate: it won four of eight scenarios but had 13.27% higher mean L1 error,
  34.54% higher mean global mass residual and 60.32% greater optimizer time.
- Retained the mixed/negative outcome as development evidence; no GP1 threshold,
  inferential interval or publication claim was applied.

## 2026-09-14 — T0 triangular-LWR rarefaction development result

- Added the exact cell-average entropy solution for a cross-critical triangular
  LWR rarefaction, including its critical-density plateau and same-branch contact
  degeneracies.
- Ran the fixed 50/100/200-cell development case on CPU1; terminal L1 error
  decreased at every refinement, with bounded density/flux and numerical-precision
  mass and ledger residuals.
- Kept the result at development scope because physical-duration, independent-
  implementation, network, field-data and PINN evidence remain absent.

## 2026-09-14 — SUMO PRIMARY service characterization result

- Completed all 51 fixed GPU2 capacity points and 331,500 SUMO steps; every
  point met saturated-supply and technical-validity conditions.
- Observed a stepped discharge curve. The 200-vehicle nominal baseline maps to
  202.5 vehicles under the nearest admissible eight-cycle programme, exceeding
  the fixed two-vehicle tolerance; a second 100-vehicle target is also unavailable.
- Closed the exact-service SUMO transfer route without relaxing tolerances and
  did not run direct compound sequences or the continuous-route propagation matrix.

## 2026-09-13 — SUMO PRIMARY service characterization preparation

- Fixed a 51-point, all-PRIMARY saturated discharge experiment for SUMO 1.25,
  with 0.2 s green-time spacing, 100 s queue formation and 120 observed cycles.
- Mapped the four nominal CTM PRIMARY targets without applying feedback share a
  second time to microscopic discharge, and allowed only fixed eight-cycle
  interleaving of adjacent green durations when one measured point is inadequate.
- Limited the first server run to capacity characterization. Every selected
  platform--recovery sequence still requires direct saturated validation before
  the continuous-route propagation matrix can run.

## 2026-09-13 — Event-propagation susceptibility result

- Completed all 24 fixed GPU2 CTM cases in one CPU process; all 16 event-reference
  contrasts were valid and stable, and all eight G2/G3 comparisons were
  qualitatively consistent without making a numerical-convergence claim.
- Found seven K2 conditions and one K1 condition. Equal shared-lane forcing could
  yield different propagation depth, while matched primary-deficit coordinates
  retained different timing and storage responses; neither scalar coordinate is
  sufficient by itself.
- Reclassified normalized primary deficit as an implementation check and system
  vehicle time as non-discriminating in this matrix. With no post-event service
  reserve, the run does not measure recovery or traffic-signal-system resilience.

## 2026-09-13 — Real-data candidate linkability recheck

- Ranked Melbourne as the lowest-cost next linkability probe, with Amsterdam and
  Sydney retained as backups; no validation-city role was assigned.
- Kept real-event modelling on hold because the Melbourne event API needs a
  `KeyId`, 15-minute public SCATS flow cannot adjudicate the fixed short-duration
  cascade endpoints, and actual supply loss and recovery remain unverified.
- Limited the next permitted action to one event, one nearby signal site and one
  site-day after access is available; no bulk download or cross-city field splice.

## 2026-09-13 — Event-propagation server execution amendment

- Retained the CPU2 attempt as infrastructure-interrupted after its SSH-owned
  process ended with one six-case group complete and no study or run summary;
  no compact scientific values were inspected or combined.
- Moved the unchanged 24-case matrix to one GPU2 Linux CPU process using an
  isolated Python 3.13.12/NumPy 2.4.3 environment and `nohup`; the GPU is unused,
  and neither host nor the partial attempt is treated as a scientific replicate.

## 2026-09-13 — Event-propagation susceptibility design

- Fixed a five-link, one-lane full-FIFO CTM matrix crossing aggregate return
  passage share, pre-event density and primary-exit service loss, without
  retuning the closed SUMO metering study.
- Scaled the primary movement capacity to stationary demand before applying the
  event, so the registered service-deficit coordinate is physically consistent;
  used interval-average recovery service so both grids receive the same forcing,
  and separated primary-exit deficit from total shared-lane forcing.
- Preserved reverse or simultaneous A/B activation explicitly and limited the
  G2/G3 comparison to qualitative consistency rather than numerical convergence;
  retained event-side source backlog and declared the equal-priority A merge.
- Removed local trajectory execution from the focused tests. The fixed 24-case
  matrix is reserved for a single server process, with compact JSON and logs only;
  a microscopic transfer remains contingent on an independent green-time-to-service
  characterization.

## 2026-09-13 — Public CV Pilot schema result

- Confirmed that the public Tampa BSM, TIM and SPaT samples have neither a
  positive-duration common UTC envelope nor a globally common RSU, and that the
  official catalog exposes no Tampa MAP-message dataset.
- Confirmed that the public NYC EVENT schema is warning-centred and lacks exact
  incident, supply-loss, first-availability, clearance and independent cascade
  evidence; Tampa and NYC remain separate feasibility screens.
- Preserved the GPU2 HTTP-403 attempt as an access-environment failure and
  completed the same fixed metadata probe locally. No row-level payload was kept.
- Kept G1/G2 unassessed and redirected real-data work to a co-temporal Tampa
  full-data and independent operational-event request.
- Prepared an external-facing ITS DataHub request for synchronized Tampa message,
  map, controller, traffic-state and incident/recovery records; contact identity
  remains intentionally unfilled and nothing was submitted.

## 2026-09-13 — Public CV Pilot schema probe design

- Fixed a metadata-only probe of the public Tampa BSM, TIM and SPaT samples and
  the New York City EVENT sample, with no city-role assignment or outcome-based
  record selection.
- Limited retained output to official field and licence metadata, aggregate
  time/RSU coverage, attachment names and one structural parse result per nested
  field; row-level payloads are not retained.
- Made absence of a common Tampa interval, shared RSU or public MAP-message sample
  a valid scientific result that redirects work to a full same-window data request.
  The Tampa and New York City screens remain separate and column names alone never
  establish event semantics.

## 2026-09-13 — Closed-network identity-matched metering result

- Completed four same-network phase-one SUMO cases on GPU2, totalling 24,000
  simulation steps; all direct 600 s state comparisons, command readbacks and
  vehicle ledgers passed without collision or teleport.
- Both lane-use geometries retained K0 under the fixed event despite valid
  stopped exposure at C, so neither pair of metered arms ran and no targeting
  effect was estimated.  The event nevertheless increased finite-horizon
  system traffic time, which remains a local-delay result rather than a
  registered B--A spillback cascade.
- Restricted the meter-storage-overflow harm label to an actively metered arm.
  The completed no-meter summaries had additionally emitted that label from
  source insertion delay, but it did not enter either phase-one decision.

## 2026-09-13 — Closed-network identity-matched metering design

- Aligned the SEPARATE_LANES runtime movement check with SUMO 1.25's compiled
  ordering of the two synchronously controlled primary exits after the first
  case was correctly rejected before advancing traffic time.
- Fixed an eight-case closed-return SUMO comparison of no event, event without
  metering, return-targeted metering and equal-action source metering across two
  lane-use geometries, using independent full-horizon reruns and direct 600 s
  microscopic-state equality checks.
- Placed both meters in every network with matched 80 m holding and 20 m release
  distances, and fixed a storage-scaled 30% program with 700 red simulation
  steps while preserving the existing C service-loss event.
- Separated implementation invalidity from retained policy harms and fixed the
  finite-horizon traffic-time, cascade and strict targeting-support rules before
  implementation or trajectory generation.

## 2026-09-13 — SUMO control-state replay result

- Completed four no-event cases and two geometry-specific replay schedules,
  each containing 131 observed return-boundary crossings.
- Passed vehicle integrity, loading, mean activity and common-link occupancy
  checks, but both geometries failed at least one fixed baseline flow criterion.
- Stopped with zero disturbed cases as specified and closed the current SUMO
  ON/CUT transfer route without shifting replay times or relaxing limits.

## 2026-09-13 — SUMO control-state return-boundary replay design

- Replaced the closed fixed-clock comparator with a control-state boundary
  replay: each lane geometry records ON no-event return crossings once and
  reuses the same step-aligned times and observed speeds in both CUT arms.
- Preserved the 8.0 s demand and all baseline limits, with an unconditional
  stop before disturbed cases if either replay baseline remains unmatched.
- Fixed a storage-scaled service stress and event-validity checks before any
  v0.3 trajectory: 20% primary service from 600--760 s, recovery to 840 s,
  local stopped exposure, late network passage and non-gridlock at 960 s.

## 2026-09-13 — SUMO baseline recalibration result

- Completed all four fixed v0.2 no-event cases on GPU2 and stopped before every
  disturbed case. The lower demand removed gridlock, insertion starvation and
  structural failures, but the registered baseline still failed.
- Localized the remaining mismatch to one or two vehicles crossing 40 s window
  boundaries: long-horizon counts and mean network states matched, whereas the
  fixed free-flow return clock did not reproduce microscopic return phases.
- Closed the fixed-clock comparison without relaxing its limits. The next
  admissible design question is a control-state return-boundary replay; failure
  there ends this SUMO ON/CUT transfer route.

## 2026-09-13 — SUMO no-event baseline recalibration

- Recorded the first four-case SUMO result as a true no-event ON-network
  gridlock, with no disturbed case executed and no route, connection, vehicle
  ledger, collision or teleport defect found.
- Fixed one baseline-only recalibration at an 8.0 s source headway, five 40 s
  comparison bins and an absolute due-pending limit for each topology as well
  as their difference.
- Restricted the current runner to four no-event cases. A passing result stops
  for a separately specified pre-result stress design; a failing result pivots
  the microscopic comparator without further baseline tuning.

## 2026-09-13 — Independent SUMO recirculation transfer design

- Fixed an eight-case microscopic ON/CUT comparison before generating any SUMO
  trajectory, with separate-lane and shared-approach expressions of turning
  interaction and matched no-event cases run before disturbed cases.
- Added deterministic full-horizon demand, plain SUMO network/route generation,
  a C-junction service-loss clock, same-path B-then-A spillback classification,
  and finite-window event-effect contrasts.
- Added a server-only TraCI runner that stops before disturbed cases when the
  no-event flows and common-link states do not match; raw step traces remain on
  the server and only compact summaries are intended for local retention.

## 2026-09-13 — Matched midpoint recirculation cut

- CPU2 completed both exact old-topology regression sentinels and all 12 fixed
  midpoint-cut science cases: 14 actual cases, 26,880 network steps and
  4,300,800 cell updates, with no failed or unstarted case.
- The zero-event CUT state remained analytic and stationary across PF0/PF1/PF2.
  A server-side compact comparison also matched the common links, the two return
  half-links, combined return mass, A/B/C flows, network mass and total queue
  exactly against the closed-return baseline on both grids.
- PF0 changed from K2 with closed dynamic recirculation to K1 after the cut;
  PF1/PF2 remained K2, while their finite-window traffic-time contrast changed
  direction. This bounds the finding to an interaction between recirculation
  topology and turning-restriction structure.
- G2/G3 agreed on cascade class, order and the signs of the preselected traffic-time
  and terminal-mass contrasts, so the fixed G4 condition was not met. The small CTM
  mechanism study is now frozen; independent SUMO transfer is the next generator test.

## 2026-09-12 — Server development pilot

- Saved the user's project working instructions in AGENTS.md.
- Added a twelve-case matched-road-network development driver, server subprocess
  launcher and paired density-response summary using the existing numerical core.
- Preserved two-segment state/queue continuity, raw arrays, process logs and
  failed cases; the pilot does not release the formal validation study.
- Fixed the initial experiment selection and computational budget in DEC-008.
- CPU1 completed all twelve cases. Static exit-demand differences motivate the
  separate eight-case matched-utilization, analytic-steady-state comparison
  in DEC-009; the original common-demand results remain unchanged.
- Both CPU1 comparisons completed: 20/20 cases, 5,200 network steps. Recorded
  the results, limitations and next numerical comparisons in the server-pilot note.
- Added the pre-result 24-case G1--G3 capacity-dose comparison and a transparent
  point-queue capacity-balance reference. Its thresholds distinguish local
  density redistribution from necessary network accumulation.
- Added a trajectory-only diagnostic that separates event-capacity limitation,
  physical receiving limitation and congestion-reduced receiving supply for all
  active movements, with paired cumulative movement inflows and sink outflows;
  it does not rerun CTM.
- Fixed a 16-case U80 long-recovery development comparison before execution to
  test the first cross-junction receiving restriction without changing demand;
  its point-queue reference now supports both existing linear recovery durations.
- CPU1 completed all 16 long-recovery development cases. G2 and G3 consistently
  identified upstream receiving restriction for return-off loss 0.8 and
  return-on losses 0.5/0.8, while the lower-dose controls remained negative.
  Raw trajectories remain on CPU1; only compact run and constraint summaries
  were retained locally.
- Added the pre-result twelve-case A--B--C serial road-network pilot, a two-worker
  server runner and a trajectory-only summary of persistent receiving constraints.
  Cascade depth counts only strictly ordered, distinct upstream junction boundaries;
  event-node capacity limitation and the external source queue are excluded.
- CPU1 completed all twelve serial-network cases. Both grids identified K=2 for
  downstream losses 0.5/0.8, K=0 for the 0.25 control, and the prescribed K=1/K=0
  limits for middle/upstream location controls. Strong location controls retain
  terminal density tails at time 20, so constraint release is not called full clearance.
- Fixed the next 24-case road-recirculation and PF0/PF1/PF2 restriction-structure
  study before trajectory generation. The cascade endpoint remains bounded by time 20;
  an extended tail to time 32 only measures residual clearance and cannot create K=2.
- Added the six-link recirculation model, bounded two-process server runner and
  trajectory-only analysis of ordered receiving constraints, single/multiple C-node
  blockers, paired traffic effects, terminal state and numerical conservation.
- Fixed a same-source CPU1/CPU2 repetition before execution to detect endpoint-changing
  host/runtime sensitivity; it is not treated as an independent scientific replicate.
- Excluded CPU2's unsupported NumPy 1.26 stack before trajectory generation; the
  cross-host run now uses a separate CPU2 environment within the declared NumPy 2.x
  range and treats host/runtime differences as combined sensitivity, not hardware causality.
- Added a narrow comparison of the two compact scientific summaries with exact
  discrete endpoints, a fixed mixed tolerance for continuous results and a separate
  conservation-residual bound; runtime metadata and wall time are excluded.
- CPU1 and CPU2 each completed all 24 recirculation/PF cases from the same frozen
  source. Both produced K0=12, K1=2 and K2=10, with zero differences across the
  preselected discrete and continuous cross-environment comparisons.
- Preserved the zero-step packaging failures caused by an omitted tracked mechanism
  configuration, then recovered in new directories from a locally smoke-checked archive.
- Recorded the restriction-structure interaction, single-blocker K2 cases and the
  unresolved return-loop clearance tail; these development trajectories remain outside
  the formal PINN and urban traffic-signal resilience evidence sets.
- Fixed a midpoint feedback-cut comparison before implementation. The seven-link
  construction preserves total length, cells, initial mass and the A/C junction
  structures while replacing only the severed return input with an independent
  baseline-matched source. G4 is deferred because it would not yet change a decision.
- Recorded a pre-trajectory execution-host substitution after CPU1 authentication
  failed and CPU2's previously supported numerical environment was confirmed. The
  scientific design and budget are unchanged, and old CPU2 arrays remain the required
  single-source regression reference before any cut-loop case starts.
- Generalized the existing queued-network coupling from one to multiple external
  sources while retaining one aggregate vehicle class. The original scalar path is
  unchanged; both preselected old cases retained identical pre-event and analysis
  result bindings after the modification.
- Added the seven-link midpoint-cut model, its two-source server runner, a compact
  trajectory summarizer and a CUT-versus-return-ON event-effect comparison. The runner
  recomputes both single-source sentinels and starts no CUT cases unless every retained
  array and selected scientific summary field exactly matches the prior CPU2 run.
- The focused integration set passes 104 tests covering the queue core, old and new
  mechanism models, execution budgets, fail-closed sentinel ordering, zero-event
  analytic state, cascade endpoints, two-source queues and cross-topology contrasts.
- Bound G4 escalation to strict G2/G3 sign reversals in traffic-time or terminal-mass
  effects; zero-to-nonzero changes and descriptive density/flow metrics cannot trigger it.

## 2026-09-12 — Attempt persistence and worker failure output

- Added a compact receiver that preserves successful and failed worker files,
  rejects existing attempt directories and publishes completion after readback.
- Exposed the exact failure traceback through `failure_traceback_sink`; workers
  can now encode failed records without intercepting private functions. Updated
  the existing source bindings; numerical algorithms and record schemas are unchanged.
- Added `scripts/inspect_m_core_attempt_artifact_v02.py` for server-side validation
  with a small JSON response. Arrays and complete logs remain on the server.
- Focused validation passes 14 receiver, 2 traceback, 46 lifecycle and 4 inspector
  tests. CPU1's existing Python/NumPy/SciPy environment was checked read-only.
- Recorded the next small-batch development step in DEC-007. Formal research
  execution remains pending an explicit worker and scientific execution scope.

## 2026-09-11 — M-Core v0.2 execution lifecycle and retry closure

- Added the strict result-neutral attempt sequence from planning through
  receiver completion. Every later event requires its complete predecessor
  chain, and model `FAILED` is separated from launcher, bootstrap, transport
  and receiver failures, which remain `UNRESOLVED`.
- Ordered admission before the `PRE_RESULT` identity and made receiver
  completion acyclic: validation receipt, post-result evidence, terminal
  lifecycle event, complete record and then the final marker. Legacy recursive
  completion-receipt semantics fail closed.
- Closed automatic retry because the current reported-failure digest has no
  fixed external trust anchor. A transient infrastructure classification may
  be a structural candidate, but it grants no authority; nonempty retry chains
  are rejected at construction and full validation.
- The author focused suite passes 46 tests and its combined regression passes
  118. Independent reviewers passed 29 constructed attacks and 36 additional
  mutations, reran all 46 focused tests, and found P0/P1/P2 = 0.
- This is an immutable-evidence software contract, not authenticated failure
  provenance or a durable receiver. No server or road-traffic research
  simulation was run, and formal execution remains held.

## 2026-09-11 — M-Core v0.2 lossless attempt-artifact codec

- Added a closed, explicitly tagged serializer and decoder for completed
  `SUCCESS` and `FAILED` urban-road traffic simulation attempt records. The
  worker manifest binds every payload while remaining deliberately distinct
  from receiver completion evidence.
- Preserved exact binary64 contents in one contiguous C-order little-endian
  blob, arbitrary standard-output and standard-error bytes, strict UTF-8
  failure tracebacks, collection order and repeated-object aliases. Unknown
  types, cyclic graphs, noncanonical JSON, gaps, overlaps, nonfinite values and
  negative zero fail closed.
- Closed Python's boolean--integer equality edge case for all configuration and
  wire-level counts and lengths. Big-endian arrays are rejected explicitly;
  future formal hosts must be qualified as little-endian or use a separately
  validated successor codec.
- The author suite passes 35 tests with one Windows directory-symlink
  capability skip, and related upstream suites pass 72 tests. Independent
  review reran the full suite, rejected 33 adversarial exact-type and
  byte-order mutations and found P0/P1/P2 = 0.
- Persistence remains a non-authoritative software fixture: it emits no final
  marker and does not establish a durable, race-resistant receiver. No server
  or road-traffic research simulation was run, and formal execution remains
  held.

## 2026-09-11 — M-Core v0.2 result-blind logical dispatch

- Built a deterministic host-neutral work plan for 26,757 retained urban-road
  traffic semantics: 26,613 measurement-scheduled executions plus 144 G3
  reference-support semantics, grouped into 585 indivisible reference--
  perturbation parent blocks and balanced across eight logical shards.
- Repeated the frozen 855-semantic G3 compatibility set and an independent
  24-block/972-semantic all-axis sentinel set on every target, then closed each
  target over its exact same-grid references. The resulting 43,902 planned
  target--semantic coordinates are computations, not observations, replicates
  or additional scientific samples.
- Kept logical scientific contents invariant to target order, name and
  identity. Placement accepts only `PRE_RESULT` identities, requires equal
  admission receipts within every reference closure and forbids host/runtime
  completion receipts until the later post-result evidence layer.
- The author dispatch suite passes 24 tests and its selected upstream
  regression passes 39. Independent read-only review reran 24 dispatch, 7
  upstream smoke and 28 complete raw-pairing tests, reconstructed all counts,
  rejected nine adversarial mutation classes and found P0/P1/P2 = 0.
- This is a local result-blind planning contract. No server or road-traffic
  research simulation was run; authenticated source/runtime evidence, durable
  artifacts, lifecycle/receiver semantics and cross-runtime calibration remain
  required before formal execution.

## 2026-09-11 — Current Nature submission-format recheck

- Rechecked the official Nature initial, formatting, final, figure, Extended
  Data, Supplementary Information and AI-use pages. Current manuscript lengths,
  reference guidance, exact 89/183 mm main-figure widths, 170 mm height,
  editable 5--7 pt text, ten Extended Data items and SI size limits remain
  compatible with the existing result-neutral preparation contract.
- Kept main production artwork and Extended Data export rules distinct:
  editable vector layers remain preferred for main line art, whereas Extended
  Data files are flattened/rasterized JPEG, TIFF or EPS within the online size
  limits.
- Recorded the current risk-based AI policy. Material methodological critique,
  software assistance and literature synthesis require named-author
  verification, human accountability and accurate disclosure; AI is not an
  author and cannot replace scholarly judgement or generate unverifiable
  analyses presented as human-derived.
- Superseded the older default preference for Nature Computational Science
  where it conflicts with the current novelty audit. Journal selection remains
  conditional on the eventual scientific contribution and a fresh
  target-specific official recheck immediately before submission.

## 2026-09-11 — Literature novelty surveillance and claim narrowing

- Added a primary-source novelty audit covering 77 cited records: 53
  peer-reviewed studies, eight original preprints, six official data resources
  and ten official journal-scope or publication-standard pages. All 31
  high-risk 2025--2026 entries were checked individually for title, authors,
  year, persistent identifier and publication status.
- Rejected broad priority claims for traffic cascades, spillback-aware signal
  control, finite-amplitude traffic instability, sparse physics-informed
  traffic estimation, incident detection/recovery, weak-entropy neural
  solvers, graph operators and differentiable network traffic simulation.
  Recent arXiv-only methods remain labelled as preprints rather than journal
  publications.
- Retained a narrower, falsifiable combination: event-qualified directed
  junction spillback amplification, a nonanticipative feedback-recoverability
  boundary, and issue-time joint state--supply-loss--recovery inference. A
  Nature-level route remains conditional on a reproducible cross-city
  phenomenon, construction-independent operational endpoints and prospective
  or field causal intervention with spillover-harm assessment.
- The resulting status is `CONDITIONAL_GO / NO_NATURE_READINESS`; it authorizes
  continued evidence generation, not a novelty, causality, resilience or
  publication-readiness claim.

## 2026-09-11 — M-Core v0.2 pre-result attempt identity

- Corrected `ExecutionAttemptIdentity` to contain only information available
  before a traffic-simulation worker produces an outcome. The fixed
  `PRE_RESULT` payload now binds the pre-admission host identity and admission
  receipt; host and runtime completion receipts are forbidden in this identity
  and remain obligations of a later post-result evidence layer.
- Made the admission receipt attempt-specific but science-neutral: changing it
  changes the attempt and record-artifact digests without changing the traffic
  semantic or reconstructed scientific-result digest. A reference/perturbed
  raw response now requires the same admission receipt as well as the same
  source, implementation, host, runtime, dependency and repeat environment.
- Rebound five transitive configurations and their frozen derived receipts.
  The five related suites pass 215/215 tests; an independent complete raw-pair
  run passes 28 tests, selected adversarial checks pass 10 tests, and 57
  declared path/digest bindings match the current bytes. Ruff, formatting,
  bytecode and whitespace checks pass, with independent P0/P1/P2 = 0.
- This is a local software-contract correction. No road-traffic research
  simulation was run, and durable artifact receipt, lifecycle, provenance and
  cross-runtime calibration remain required before formal server dispatch.

## 2026-09-11 — Nature Source Data result-neutral field coverage

- Closed the empty Source Data interface over all 25 planned Main Figure
  panels: 209 field mentions resolve to 129 unique panel fields, and the stable
  union template contains 139 unique columns after common-field overlap. The
  four information-availability clocks remain distinct from generic event
  time.
- Kept the CSV header-only and added no observations, simulated values, effect
  directions or claims. Completed exports must use panel-applicable columns,
  explain missing applicable values and avoid treating devices, seeds or
  repeated computations as scientific samples.
- Added exact panel-field and five-template byte identities, duplicate-field
  rejection and adversarial active, passive, quantified and qualitative result
  sentences. The result-neutral suite passes 20 tests, the complete governance
  suite passes 131 tests, and independent review reports P0/P1/P2 = 0.

## 2026-09-11 — M-Core v0.2 nonzero PRE_EVENT source-queue fixture

- Added a software-only two-segment road-traffic fixture in which PRE_EVENT
  arrivals exceed SOURCE fundamental-diagram capacity, producing queue 0.025
  after the first interval and 0.5 at the handoff boundary. ANALYSIS starts
  from the exact terminal road density and nonzero external queue; neither is
  reset.
- Refactored formal software-verification wrappers and the isolated fixture to
  share the queued-segment runner, terminal-state extraction, per-prefix
  `math.fsum` accumulation and non-advancing terminal-flow dry run. The formal
  PRE_EVENT wrapper now uses its bound initial queue instead of a literal zero.
- Bound each segment to the canonical replay specification, SOURCE
  fundamental diagram, time step, lane counts, mass tolerance, acyclicity,
  source-demand history and sink-supply histories. A self-consistent alternate
  SOURCE-capacity result, queue reset, signed-zero dormant factor, hostile text
  type and dependency drift fail closed.
- The fixture, bound-execution and queued-network suites pass 99 tests with
  warnings treated as errors; independent review found no P0 or P1 issue. This
  remains a local software fixture, not a formal road-traffic research run,
  attempt, scientific sample or Nature-family readiness claim.

## 2026-09-11 — M-Core v0.2 finite-amplitude input norms

- Replaced the generic dose-label denominator with explicit, result-neutral
  finite-amplitude input coordinates for movement-capacity loss and initial
  traffic-state perturbations. Capacity loss now has separate physical-rate
  and dimensionless-fraction views with analytic H4 L1/L2/L-infinity factors;
  initial state uses one five-road fixed-domain jam-storage norm that is
  invariant across G0--G3.
- Preserved zero-dose aliases as exact positive-zero degenerate cases, retained
  positive doses on dormant movements as structural nonapplicability with no
  numerical value, and kept independent event-location, recovery-profile and
  behaviour-parameter contrasts nonnumeric until common coordinates and
  matched pairs are frozen.
- Required canonical raw-context reconstruction and independently specified
  family/norm slots at every public validation boundary. Physical/scaled view,
  norm-slot, source-context and self-consistently re-signed value substitutions
  are rejected; no traffic response, numerator, ratio, gain or supremum enters
  the input-norm API.
- Added an atomically published validated input session, a complete ordered
  183,123-slot input-only inventory and a strict streaming batch validator.
  Logical keys are independent of order and disposition metadata; 858 unique
  initial-state mechanics are exhaustively bitwise-equivalent to the public
  reconstruction path. The final marker is explicitly process-local,
  non-cryptographic, non-persistent and neither a scientific sample nor an
  execution authorization.
- The focused suite passes 94 tests, including a three-base-state by
  four-direction by two-event-context extreme-dose G0--G2 grid check and
  substitutions on every retained initial context axis, complete-slot/evidence
  streaming, concurrent first publication, failure recovery and exhaustive
  cache equivalence. Ruff, formatting, bytecode compilation and package-export
  checks pass; independent review found no P0 or P1 issue. No road-traffic
  research experiment was run and no empirical, causal, resilience or
  Nature-family readiness claim is made.

## 2026-09-11 — M-Core v0.2 bound execution and raw-response pairing

- Closed the G3 same-grid reference set without changing the original 95-row
  hash selection by adding 16 reference-support-only execution rows. The
  strict-subcritical U60/U80/U90 by PF0/PF1/PF2 matrix now contains 26,757
  semantic executions, of which 26,613 are measurement-scheduled and 144 are
  G3 reference support; U100 and 26 legacy rows remain excluded.
- Added a fully bound PRE_EVENT-to-ANALYSIS queued road-traffic software
  execution with exact initial-state handoff, source/sink and augmented-mass
  evidence, N+1 movement demand/capacity/flow diagnostics, signed-zero
  protection and a terminal dry run that does not advance state or cumulative
  flow.
- Added failure-preserving eight-stage attempt records. Completed stages retain
  independently revalidated typed evidence; failures cannot carry scientific
  result digests; retries bind a complete ordered chain of failed parent
  records and never overwrite an earlier attempt.
- Added the logical-anchor-preserving raw-response catalog: 29,394 same-grid
  pairs, 64 raw coordinate responses and 192 separately normed numerators per
  pair, plus 5,832 explicit structural-not-applicable contexts. Every response
  is re-extracted from two qualified outcomes; zero aliases retain their
  logical event/direction/recovery anchors; G3 support rows can only serve as
  references; and no input denominator or directional gain is computed.
- Required within-pair implementation, source archive, host identity, runtime
  stack, dependency closure, thread environment and scheduled-repeat equality.
  Cross-machine replays remain separate compatibility evidence. A fully
  validated immutable catalog session provides constant-time batch lookup
  without weakening per-pair traffic outcome validation.
- Independently reran 38 bound-execution, 28 attempt and 27 raw-pair focused
  tests. The complete mechanism suite passes 904 tests and the traffic-physics
  suite passes 470 tests with warnings treated as errors. No road-traffic
  research experiment was run, and no empirical, causal, resilience or
  Nature-family readiness claim is made.

## 2026-09-11 — M-Core v0.2 signal and sensitivity contracts

- Replaced the ambiguous movement-capacity coordinate with the explicit
  exogenous effective movement capacity, defined as nominal movement capacity
  times signal and event factors and excluding demand and endogenous receiving
  supply; retained N+1 D/K/F boundaries and separate demand/capacity flow
  bounds.
- Added one topology-independent pass-through union signal controller with
  topology-specific dormant-movement projections, absolute PRE_EVENT and
  ANALYSIS clocks, right-continuous event timing at `t = 2`, and distinct outer
  plan identities for the matched OFF/ON road networks.
- Added result-blind PF0/PF1/PF2 partial-FIFO restriction structures with a
  shared union tensor, endpoint-only solver-response scope, complete roster
  expansion arithmetic and a no-selection robustness envelope.
- Added U60/U80/U90 strictly subcritical common-arrival sensitivity levels and
  an explicitly boundary-only U100 analytical fixture; an executable
  arrival-only overlay remains a runner requirement.
- Closed independent adversarial findings involving indirect topology leakage,
  invalid traffic-state pairing language, same-byte path splicing, duplicate or
  reordered frozen mappings, hostile runtime identities and ambiguous
  statistical-identification wording. No v0.2 road-traffic research simulation
  was run, and no scientific or Nature-family readiness claim is made.

## 2026-09-11 — M-Core v0.2 matched execution-coordinate contracts

- Implemented the byte-bound five-link matched fixed-union urban road network,
  its identity-safe return/bypass signal projection and G0--G3 normalized
  construction, while retaining explicit holds on an executable conflict,
  phase-timing, request and per-step grant plan.
- Added a single-source, aggregate-class queued road-network runner that couples
  `Q/dt + arrival` to source demand, binds realized source inflow back to queue
  admission and retains independent augmented mass and immutable network-flow
  evidence.
- Added result-neutral `FREE`, `NEAR_CRITICAL` and `QUEUED_BUT_FEASIBLE` base
  states, four initial-direction templates and exact dormant-road feasibility
  checks across the frozen solver-grid identities.
- Added four homogeneous output-coordinate families, active-road and movement
  support projections, N+1 boundary-layout requirements, paired
  perturbed-minus-reference responses and contract-derived directional-ratio
  classification; adversarial counterexamples involving raw norms, forged
  layouts, dormant coordinates, impossible storage totals, subnormal zero-dose
  aliases, horizon identity, physical flow bounds and hostile types now fail
  closed; physical-invariant comparison tolerance and scope are byte-bound.
- Recorded the remaining signal/runner, N+1 diagnostic, effective-capacity,
  pairing/authenticity, partial-FIFO, subcritical-ON, shard and cross-machine
  holds. No v0.2 road-traffic research experiment was run and this internal
  milestone establishes no scientific result or Nature-family submission
  readiness.

## 2026-09-09 — M-Core v0.2 result-neutral roster and physics primitives

- Materialized and strictly validated the held Phase 1 design roster: 1,272
  logical rows, 954 canonical matched scenarios, 2,983 planned execution units,
  192 measurement definitions and an outcome-empty primary template.
- Added full-digest G3 sentinel selection, canonical JSONL/self-hash validation,
  exact alias and not-applicable semantics, and explicit null execution/runtime
  bindings; no v0.2 road-traffic simulation was run.
- Added an identity-safe fixed-union return/bypass signal projection with
  dormant-movement protection and strict scientific numeric input types.
- Added explicit source queues and an independent network-plus-queue mass
  account with ordered source/class/sink identity binding, immutable retained
  histories, full-drain rounding audit and conservative finite-horizon/censoring
  language.
- Recorded the two remaining integration blockers: a union-aware signal/network
  runner and stepwise coupling of queue availability to realized source inflow.

## 2026-09-09 — M-Core v0.2 Phase 1 design correction

- Corrected the result-informed M-Core design before v0.2 execution: nominal
  alpha-conditioned topology is now separated from the time-varying effective
  movement graph, so a full return-movement closure is retained rather than
  misclassified as a topology failure.
- Moved the explicit external-source queue and independently reconstructed
  augmented conservation ledger into Phase 1, froze unit effective lane counts
  for the uncalibrated synthetic network, and held execution until the fixed
  union signal graph can be projected safely onto active movements.
- Resolved the normalized Phase 1 roster counts, zero-dose alias precedence,
  result-blind 95-case G3 selection and 192-definition sensitivity cube. The
  corrected independent-replay denominator gives 295 hash-selected matched
  scenario-grid units plus 48 non-overlapping edge cases, rather than the
  earlier inconsistent approximation. Supporting coordinate layouts, initial
  density directions and dispatch bindings remain explicit execution holds.

## 2026-09-09 — M-Core v0.1 dual-CPU execution evidence

- Executed the committed M-Core v0.1 archive twice on each of two CPU hosts.
  All four processes completed without simulation or projection errors; the
  four 980,861-byte reports were byte-identical despite distinct
  Python/NumPy/linear-algebra stacks. The project-bounds CPU1 executions and
  below-bound CPU2 compatibility diagnostics remain separate machine
  observations and are not pooled as scientific replicates.
- Added the complete returned host evidence and a strict receiver comparison.
  Archive/source identities, preflight and postflight checksums, inventories,
  process states, receipts, report schemas and all 2,880 retained trajectory
  projections passed receiver validation. The comparison classification is
  `CROSS_HOST_REPORT_BYTES_EQUAL_COMPATIBILITY_OBSERVATION`.
- Recorded the result interpretation in a non-submission audit. No scheduled
  finite directional gain reached one (overall maximum approximately 0.1259),
  while the boundary-admission burden proxy increased in both legacy contexts.
  Because the model is uncalibrated, the search is incomplete, the topology
  contrast is confounded, the external queue is absent and no grid convergence,
  independent replay or viability certificate exists, this is software-model
  falsification evidence only and does not support empirical, causal or
  publication-readiness claims.

## 2026-09-08 — finite-amplitude road-traffic model falsification scaffold

- Added a reconstructible event-to-signal-plan bridge for localized road-link
  supply loss. Its audit record binds the event design, road-network topology,
  traffic-flow parameters, signal configuration and request stream, and the
  validator rebuilds those inputs before recomputing every derived schedule and
  topology diagnostic. Embedded hashes detect accidental corruption only;
  external fixed digests and execution receipts remain necessary for
  authenticity.
- Added the M-Core v0.1 finite-amplitude development campaign around the frozen
  T1 integrated road-traffic example. The campaign retains all two topology
  contexts by five perturbation magnitudes, including the zero-perturbation
  degeneracy, and all 720 predeclared measurement projections. Successful rows
  retain the full traffic-density trajectories, boundary flows, signal and
  incident schedules, and mass-conservation evidence for deterministic replay.
- Added a host-independent canonical report runner, a strict receipt validator,
  and separate host-specific receipt. A clean-HEAD source-archive creator binds
  the checksum-verified Git tree to every ZIP member, while a failure-aware CPU
  host wrapper compares the received archive to the extracted tree, captures
  checksum verification and its exact input bytes before and after both fixed
  repeats, retains raw process evidence and refuses output reuse. A strict
  receiver rehashes the returned inventories, binds every available report to
  its receipt and source snapshot, and requires its locally imported project
  validation sources to match that snapshot. Cross-runtime comparison retains
  strict structural and byte binding, including tolerance-bound recomputation
  of diagnostic projections from retained road-density trajectories, without
  imposing receiver-stack CTM traffic-solver replay that would make finite
  numerical sensitivity unobservable.
  It distinguishes complete numerical sensitivity from incomplete or
  categorical divergence and records CPU2 as compatibility evidence rather
  than a pooled repeat. Archive inspection now
  uses one immutable byte observation, and report/receipt publication is
  all-or-neither. Neither the number of projections nor machine repeats is
  treated as a scientific sample count, and the current DAG/CYCLE contexts are
  explicitly structurally confounded rather than interpreted as an identified
  cycle effect.
- Recorded a result-informed M-Core v0.2 development design and a dual-CPU
  execution protocol. The next design uses a matched return-movement
  super-network, explicit external-source queues, solver-grid convergence,
  independent traffic-flow implementation and feedback-viability checks. These
  are internal development and reproducibility records, not submission text.
- No physical time mapping, city calibration, empirical or causal claim,
  independent-solver confirmation, feedback-viability result, remote campaign
  result or publication-readiness claim is established by this milestone.

## 2026-08-29 — prospective endpoint semantics and calibration chronology

- Added typed, canonical-record evidence adapters for the F-H2 and F-H3
  diagnostics. F-H2 now recomputes five record identities, requires all three
  marginal CRPS blocks with exact one-third weights, enforces the complete
  interval/repeat/failure roster and performs parent-event-cluster collapse
  internally, rejects Boolean numeric aliases and accepts only canonical safe
  identifiers. F-H3 now recomputes only the conditional iid common-p
  cluster-Bernoulli Clopper--Pearson arithmetic reference from bound operational
  exposure and five-endpoint event records, requires a
  separately bound complete stress roster, refuses non-evaluable or incomplete
  rows, and cross-binds draft design/method and ITT/soft-harm source-result
  records. The reference is not a population-risk upper bound and cannot produce
  a risk pass because independence, common-p, sampling/transport and correlation
  assumptions are unverified. These are internal record checks only. Both
  adapters remain explicitly diagnostic: scientific freeze chronology, external
  source evidence and confirmatory finite-cluster methods are still unresolved.
- Added a current-project, non-authorizing strict PINN numerical-policy
  validator. It requires float64, strict PyTorch/cuDNN determinism, disabled
  AMP and TF32, fixed single-thread PyTorch/native thread pools and exact
  intended prelaunch numerical environment values, including `PYTHONHASHSEED=0`.
  A matching v0.3 snapshot remains diagnostic only: PyTorch compile execution,
  workload lifetime, RNG application, checkpoint replay, prelaunch inheritance
  and the live uninitialized-memory fill policy are still unbound, so no
  training or research execution is authorized. The `NVIDIA_TF32_OVERRIDE=0`
  interpretation is documented only for the pinned
  PyTorch 2.6/CUDA 11.8 candidate and must be re-reviewed after runtime changes.
- Narrowed the draft flagship task to incident-aware prospective spillback
  prognosis at the first qualifying immutable record's `available_at` plus a
  candidate offset that remains to be frozen before locked-result access. The
  same issue-time location unit now conditions the model,
  defines the supply-loss origin and anchors endpoint propagation; later
  geocoding and retrospective adjudication cannot backfill the landmark risk
  set. The issue-time cascade status retains `PRESENT`, `ABSENT` and `UNKNOWN`
  as immutable states; only `ABSENT` can enter the risk set after all other
  prospective eligibility rules pass;
  eligibility `UNKNOWN` and endpoint `UNKNOWN` remain distinct.
- Aligned the v2.2 research plan, SOP and machine-readable governance records
  on a cycle-safe upstream spillback-influence graph, parent-event-cluster
  inference, the candidate-minus-comparator Brier direction, and a raw F-H3
  finite-horizon delay endpoint whose treatment contrast occurs once in the
  cluster-level ITT estimand. The exact five hard signal-safety vetoes cannot
  be offset by benefit or by soft-harm noninferiority. Zero violations in a
  stress suite establish coverage only. Every F-H3/equal-safety decision also
  requires a target-operating-distribution upper confidence bound below a
  pre-result-frozen maximum risk threshold, using a pre-result-frozen exposure
  denominator and cluster-aware method. A coverage-only stress report may omit
  that bound only by making no F-H3 operational-effect or equal-safety claim.
- Defined F-H2 as three marginal predictive-distribution components—urban
  traffic state, localized supply-loss severity and recovery—with exact
  one-third weights. Its draft effect scale is one minus the ratio of
  cluster-weighted candidate to comparator CRPS; marginal CRPS and marginal
  coverage do not establish joint posterior dependence.
- Added an independent fail-closed semantic validator and integrated it into
  P0 readiness. Structural semantic validity remains non-authorizing: the
  project freeze, city roles, licences, independent signoffs, endpoint pilot,
  power assumptions and G0/GP0 decisions remain unresolved.
- Added narrowly scoped diagnostic primitives for the exact F-H1 Brier-sign
  mapping, the F-H2 equal-parent-cluster ratio of three marginal CRPS blocks,
  and the F-H3 raw-input structural conjunction. Independent adversarial
  review found no remaining P0/P1 semantic contradiction, while retaining two
  explicit implementation limits: F-H2 still needs typed upstream score and
  failure-roster evidence, and F-H3 still needs its target-operating risk bound
  recomputed from frozen exposure and event records. None of these primitives
  authorizes confirmatory inference or a scientific claim.
- Added a permanent TEST_ONLY Ed25519 canonical-JSONL journal primitive and a
  signed baseline-calibration chronology adapter. The adapter binds an
  external content-addressed pre-outcome index, enforces six strict verified
  time boundaries, requires complete native-SUMO v0.5 raw regeneration and
  keeps calibration and locked parent-event clusters disjoint. Its explicit
  diagnostic domain is capped at 512 executions and grants no production,
  execution, baseline-admission or scientific authority.
- Patch-bumped the machine-binding specification to v0.4.2. Its acyclic graph
  now contains 33 leaf-evidence instances, two derived ancestors and one final
  envelope; the wire-schema registry is part of the trust root, derived
  artifacts cannot embed their own exact-raw hash, single-axis software and
  numerical contrasts are mutually classified, and later sensitivity
  inference must consume the externally hashed final envelope. Machines and
  random seeds remain measurement conditions rather than scientific samples.
- Independently audited cross-machine reproducibility. The current contracts
  correctly fail closed, but production machine binding, strict numerical-
  policy enforcement, SUMO seed/thread binding, PINN workload/checkpoint/RNG
  binding and a frozen statistical-analysis runtime remain incomplete. CPU and
  accelerator hosts therefore remain separate diagnostic environments; no
  cross-host scientific pooling or formal server workload was authorized.
- Added a canonical, independently hashed T2 baseline SUMO seed-registry
  successor and a non-authorizing diagnostic adapter. Five baseline seed
  fields now have distinct domains; only controller initialization varies by
  algorithmic repeat. Exact argv intent requires the registered `--seed`, one
  simulation thread, one RNG stream, disabled parallel rerouting and random
  routing weights, rejects `--random`, `--load-state`, SUMO `+option` grammar and
  meta-exit options, and cross-checks repeat-level command and seed-specification
  hashes. Configuration semantics and startup readback remain explicit blockers,
  so this companion neither changes frozen v0.5 authority nor authorizes a SUMO
  execution.
- Patch-bumped the common Linux portable-runtime candidate to v0.2.1 after
  adding the TEST_ONLY journal's `cryptography` dependency. The exact offline
  closure now contains 39 distributions and 42 artifacts, including `cffi`
  and `pycparser`; downstream static-inspection, POSIX-smoke, historical-GPU
  supersession and scientific-runtime bindings were re-pinned without
  admitting the candidate or authorizing scientific execution.
- Rechecked official public-source metadata without importing outcome data.
  The public-only evidence chain still cannot establish prospective
  availability, capacity loss, clearance, signal state and independent
  cascade truth, so no city role was assigned. Tightened the credential
  scanner so only explicitly enumerated policy metadata can be exempted.
- Recorded an internal Nature-family submission-format and journal-fit audit.
  Nature remains the high-risk reach target; Nature Computational Science is
  the current best-fit specialist route, with Nature Machine Intelligence and
  Nature Cities conditional on the eventual contribution. The record defines
  a clean scientific figure and manuscript architecture without importing
  internal versioning, admission or review vocabulary into submission text.
- No SUMO traffic step, TraCI traffic connection, PINN training, remote
  scientific workload, locked-result access or scientific result generation
  occurred in this milestone.

## 2026-08-29 - paired primary-comparator replay and machine-binding hardening

- Added a backward-compatible paired-event native SUMO adapter contract. The
  legacy contract still requires a nonempty extreme-event ledger, while the
  paired contract admits an exact empty ledger for a `NO_EVENT` control only
  when upstream scientific-input evidence binds the event arm. Both paths keep
  formal admission, city-scale use and scientific inference false.
- Implemented a bounded, non-authorizing v0.5 primary-comparator replay. Every
  comparator's configuration, dependencies, implementation, budget, build and
  entry point are bound through a per-execution scientific-input manifest to
  the native run authority. Complete method-by-case Cartesian replay is
  required; partial or corrupt evidence emits no candidate.
- Replaced absolute-case ranking with a paired urban-traffic calibration
  hierarchy. Nominal `EVENT` and `NO_EVENT` inputs are paired within scientific
  unit and controller-initialization repeat; all traffic, SUMO and event inputs
  stay fixed across repeats while only a unique controller seed changes.
  Repeats are averaged before externally frozen unit weights are applied, and
  event, no-event and paired-degradation quantities remain exact rationals.
  Feasibility, three-level reference-relative normal-condition guards and an
  absolute ceiling are applied before ranking nominal event-arm performance.
- Closed the diagnostic comparison's method-specific SUMO-configuration gap:
  each case now binds exact SUMO configuration bytes, complete argv and a
  planned-route vehicle plan, and every native run must reproduce them. Added
  a raw-hash-checked locked-design bundle, a single frozen attempt per
  method-case coordinate, explicit event/control actuation-readback false
  boundaries and fail-closed near-tie/stability claims.
- Removed the generic selected-method field. Exact co-winners are retained, a
  unique diagnostic primary comparator is null on ties, and ASCII ordering is
  identified only as an administrative representative. The locked-evaluation
  template retains every frozen public baseline; no global strongest,
  strongest-resilience or state-of-the-art claim is supported.
- Hardened the machine-binding v0.4 specification with mutually exclusive
  contrast classification, exact cross-role traffic-workload pairing,
  explicit v0.3 reason-code treatment, platform/version-indexed runtime-lock
  registries, signed chronology through locked-result access, clock-domain
  uncertainty rules, globally injective instance records, a lossless signed
  process-lifecycle stream, complete Python/SUMO/TraCI process-tree binding,
  pairwise authority-key separation, static/dynamic/release trust layers and
  bounded input resources. The verifier and real evidence remain absent and
  all admission and execution decisions remain false.
- Added fail-closed tests for legacy versus paired event semantics,
  method-to-authority relabelling, exact ties, native safety outcomes,
  threshold ineligibility, contract drift and the corrected machine-binding
  invariants. No SUMO traffic step, TraCI connection, PINN training, remote
  scientific workload or scientific result generation occurred.

## 2026-08-29 — pre-freeze T2 compute-identity correction

- Corrected the non-authorizing eight-slot companion to schema v0.6.1. Both
  the factor identity and runtime-equivalence identity are now independently
  rederived from the same closed seven-axis compute-environment object; a
  caller-supplied composite can no longer conceal component drift.
- Corrected the same-host SUMO-version contrast to require exactly one changed
  SUMO/TraCI axis, different recomputed runtime composites and changes in the
  command, binary and semantic-version identities. Cross-host common-runtime
  now requires zero changed axes, while hardware-stack sensitivity permits
  only physical hardware plus optional firmware/driver changes.
- Kept the complete normalized execution-environment hash as a role-specific
  deployment binding rather than comparing it directly across REFERENCE and
  TARGET, because its canonical preimage contains the environment-role field.
  Cross-role equivalence is instead decided by the replayed seven-axis
  scientific-environment projection.
- Added positive and fail-closed coverage for all five preregistered machine
  contrasts and patch-bumped the binding-evidence/release contract so evidence
  shaped under the earlier identity semantics cannot be silently reused. This
  remains structural software validation only and grants no execution,
  machine admission or scientific inference authority.

## 2026-08-29 — one-way T2 release-pin dependency

- Added a non-authorizing release-semantics overlay and T2 v0.6 terminal
  release-pin contract that replace the impossible contract/companion
  bidirectional hash dependency with an acyclic exact-byte dependency graph.
- Added a pure release-pin generator/verifier that completely regenerates the
  1,056-slot companion, cross-checks evidence-derived method/environment
  bindings, derives the complete slot-union digest, and rejects downstream
  references from upstream evidence.
- Added fail-closed tests for evidence downgrades, byte substitution, graph
  cycles, overlay drift, internal-hash recomputation and incomplete project
  binding prerequisites. No project release pin or execution authority was
  created.
- Recorded a new zero-traffic server recapture failure at the GPU1 SSH
  key-exchange boundary. No authentication, deployment, SUMO process, TraCI
  session or traffic step occurred; the external authority ledger remains
  healthy and preserves the failed reservations.
- Red-team hardening pins the base/release/overlay contracts to exact bytes,
  includes the previously omitted contract/overlay/source-set dependency
  edges, requires an externally supplied complete-object hash during
  verification, and blocks production generation until a real raw-evidence
  replay verifier is pinned. Synthetic positive fixtures can now create only a
  permanently marked test candidate and can never claim project binding.

## External eight-slot machine audit and production raw replay - 2026-08-29

- Recorded a sanitized, read-only access recheck for the designated compute
  resources. Connectivity remains only a dispatch precondition: the Linux GPU
  roles, Windows CPU role, temporarily unreachable CPU role and supercomputer
  path cannot substitute for one another or inherit one another's evidence.
- Defined the complete urban traffic resilience execution cell as two traffic
  event arms by two traffic-control methods by two preregistered compute
  environments. The resulting eight retained SUMO slots are coverage members,
  not eight independent scientific observations; machines and seeds remain
  technical repeats rather than additions to sample size.
- Defined exact nested traffic contrasts for event-induced system-time loss,
  candidate resilience advantage and method-by-compute-environment interaction.
  Exact integer-millisecond arithmetic, complete failure retention, clustered
  scientific units, superiority testing and machine-equivalence testing remain
  separate requirements.
- Added a non-authorizing external execution-authority design with a centrally
  signed append-only journal, immutable eight-slot roster, two-stage start
  chronology, one-shot action responses with safe closure, complete terminal
  union, non-retroactive global-stop semantics, bounded checkpoint proofs,
  contract-level companion-manifest pinning and fixed-path offline replay.
  Role-specific deployment manifests must close every top-level versus inline
  runtime, image, namespace and deployment-mode declaration and match the
  process actually launched. All absent trust, transport, schema, roster and
  deployment artifacts fail closed.
- Added a diagnostic v0.2 raw-replay bridge that invokes the production-default
  v0.3 PRE/workload/POST verifier for candidate and strongest-baseline bundles,
  independently replays every native SUMO result, and cross-binds actual CPU
  placement, visible and selected accelerator identities, SUMO binary/version,
  scientific inputs, source revision and simulation-step counts. Candidate and
  baseline now require the same canonical fixed-work budget and complete SUMO
  time grid; method-configuration bytes remain distinct.
- Implemented a pure, non-authorizing T2 v0.6 companion generator and isolated
  writer. Each frozen EVENT or NO_EVENT planned run is preserved verbatim and
  expanded to exactly four method-by-environment descendants; all 132 traffic
  scenario cells therefore contain eight slots and the two campaigns contain
  1,056 slots. Canonical identity order is separate from a deterministic,
  result-independent blocked execution permutation.
- Required closed per-axis compute-environment hashes whose aggregate identity
  and preregistered changed-axis list are independently recomputed. Same-host,
  cross-host common-runtime, SUMO-version, hardware-stack and multi-axis claims
  now have distinct structural checks; duplicate aggregate versus explicit
  runtime declarations fail closed.
- Bounded raw replay by aggregate bytes, per-execution bytes, global semantic
  payload entries and total identifier bytes before any supplied-byte parse,
  hash, snapshot or verifier call. Empty semantic payloads, unknown budget
  schemas and object-count expansion fail before the production verifier.
- Kept external execution, trusted chronology, method selection, formal
  admission, scientific inference and the eight-slot resilience estimand false.
  No SUMO traffic step, TraCI connection, PINN training, remote scientific
  workload or scientific result generation was performed for this milestone.

## Native SUMO method-pair machine-audit bridge - 2026-08-29

- Added a versioned, diagnostic-only bridge that re-derives every native SUMO
  traffic result from the complete raw authority, manifest, trace, XML and
  ledger evidence before placing it in a candidate-versus-strongest-baseline
  reference/target four-run block. The legacy v0.4 verifier is not silently
  changed and does not consume this projection.
- Preserved the all-planned-demand finite-horizon system-time lower-bound sum
  as an exact integer-millisecond rational. Completed-only time loss, runner
  scalars, seconds conversion and binary64 rounding cannot replace the primary
  traffic efficiency quantity, including above the exact binary64 integer
  range.
- Required the identical start time, terminal time, step length and exact
  no-argument `simulationStep()` count across all four traffic simulations.
  Binding, native-manifest, native replay and retained v0.3 work counts must
  agree in the fixed unit `simulation_steps`.
- Added canonical seven-axis compute-environment projections and explicit
  same-host repeat, same-host SUMO-version, cross-host common-runtime,
  cross-host hardware-stack and multi-axis robustness rules. Stable CPU/GPU
  placement and runtime identities are separated from per-execution process,
  allocation and PRE/POST identities.
- Bound the analysis, scientific design, urban road-traffic unit, parent event
  cluster, city, algorithmic repeat, method configuration, traffic inputs,
  source revision and environment contract across the appropriate execution,
  cell and bundle boundaries. Exact scientific-unit byte reuse under another
  unit id is rejected, while machines and seeds remain excluded from the
  scientific sample size.
- Kept bridge, block and bundle selection eligibility, execution authority,
  formal admission and scientific inference false. Native safety feasibility
  is retained per run and aggregated across the four-run block, but cannot
  promote status. External immutable roster chronology, failed-run omission
  prevention, trusted launcher issuance and production v0.3 raw replay remain
  explicit blockers.
- Added duplicate-key and deep-JSON rejection, exact schemas, a 4,096-execution
  roster limit, a 512 MiB per-execution native-artifact limit and a 1 GiB
  bundle raw-evidence limit for the bounded in-memory diagnostic path.
- Final associated local software verification passed 77/77 native-adapter and
  bridge tests, 31/31 method-pair v0.4 tests, 42/42 result-sensitivity v0.3
  tests, 70/70 compute-environment v0.3 tests and 29/29 paired-inference tests.
  Ruff checks, format checks and `git diff --check` passed.
- No SUMO traffic step, TraCI connection, PINN training, remote scientific
  workload or scientific result generation was performed for this milestone.

## Paired inference and deterministic T2 roster preparation - 2026-08-29

- Added paired, cluster-aware traffic-study inference primitives that assign
  every registered failure a pre-specified finite score, collapse algorithmic
  repeats before inference, retain exact failure denominators, and prevent
  random seeds from inflating the scientific sample size.
- Retained the post-assignment candidate and comparator score for every
  execution cell, rederived all method and compute-environment effects from
  those scores, and stored NumPy evidence in immutable byte-backed arrays so a
  caller cannot reopen write access after validation. Collapse, interaction
  and inference boundaries also rebuild fully validated defensive snapshots,
  closing ordinary Python slot and generated serialization-state mutation
  paths.
- Bound every ordered scientific unit, parent traffic-event cluster, city and
  algorithmic-repeat roster to canonical scientific-design record bytes, so
  relabelling clusters cannot manufacture independent samples or degrees of
  freedom.
- Added explicit candidate-versus-comparator superiority, CR1 diagnostic
  intervals, Holm adjustment, and compute-environment TOST with unit-level and
  repeat-level interaction guards. Different machines remain separate
  environments unless environment-specific reliability, average equivalence,
  heterogeneity and repeat-stability rules all pass.
- Bound statistical comparisons to exact scientific-design, method-pair,
  metric-definition and compute-environment record bytes. Public analysis
  objects no longer accept caller-supplied identity digests, require exact
  provenance value-object types, and compare machine records byte-for-byte.
- Linked the draft statistical contract to the statistical analysis plan and
  estimand/endpoint registry. Every current `TBD` or `TBD_*` value across that
  direct authority closure is explicitly enumerated and keeps confirmatory use
  false.
- Added a deterministic, non-authorizing T2 v0.5 roster generator covering the
  12-pair/24-run smoke and 120-pair/240-run frozen campaign. It preserves
  authority order, EVENT/NO_EVENT pairing, globally unique planned run IDs,
  exact demand/route inputs, method-source bytes and complete run-ID retention.
- Added source-provenance preflight around CLI generation: exact clean `HEAD`,
  bound Git blob bytes, replacement-object suppression, sanitized Git
  redirection variables, isolated Python imports from the repository, a second
  pre-write preflight, structural regeneration and exclusive output creation.
  The pure generator and structural verifier remain non-authorizing and cannot
  by themselves prove Git history or scientific evidence.
- Final associated local verification passed 388/388 T2 authority, demand,
  route, behaviour, event and paired-run tests plus 91/91 evaluation and
  governance tests. Ruff checks, format checks and `git diff --check` passed.
- No SUMO traffic step, TraCI connection, PINN training, remote scientific
  workload or locked-result access was performed for this software milestone.

## Portable runtime and native-result evidence hardening - 2026-08-29

- Added a 39-artifact, manylinux-2.17-compatible common Linux candidate for
  GPU1/GPU2. The exact CPython, uv, PyTorch CUDA 11.8, scientific-wheel and
  Eclipse SUMO bytes are frozen, while staging, installation, runtime
  admission and research execution remain explicitly false.
- Corrected the pre-staging GPU1 glibc diagnostic from the earlier transcribed
  2.25 value to the three-source-consistent 2.27 observation; GPU2 remains
  2.39. Immutable v0.1 bytes retain 2.25 only as historical audit evidence and
  no longer represent the current GPU1 host.
- Superseded the earlier GPU runtime candidates for current-project use after
  `ruamel.yaml` moved into the base runtime dependency set. Their original
  bytes remain verifiable as historical evidence but cannot authorize a
  current result.
- Added a no-execution bundle stager and separate tree verifier with exact
  manifest, network-host, size, timeout, free-space, no-follow, publication
  and immutable-mode checks. Downloading never implies unpacking or runtime
  eligibility.
- Added a Linux-only static archive inspection phase for tar and wheel bytes.
  It rejects path/link escapes, special and sparse members, unsafe PAX data,
  ZIP structural drift, hidden raw-DEFLATE suffixes, expansion abuse and
  incomplete wheel metadata/RECORD coverage without extracting or loading a
  payload. Real bundle inspection remains not run.
- Added a Python-3.6-compatible, standard-library Linux POSIX synthetic smoke
  that reuses the pinned production stager, bundle verifier and Phase A0 safe
  reader. It closes local platform skips without downloading, unpacking or
  executing a runtime artifact and cannot grant formal or scientific status.
- Hardened bootstrap readers with nonblocking POSIX opens and made the bundle
  verifier require the embedded expected stager SHA-256 before compilation or
  execution.
- Ran the committed synthetic POSIX smoke on GPU1 under system CPython 3.6.9;
  all retained byte, filesystem and negative-path checks passed while every
  formal/scientific claim remained false. GPU2 remains not run because its SSH
  service closed sessions, and the Windows CPU roles were not used as Linux
  substitutes.
- Added a diagnostic SUMO native-result adapter that binds a pre-execution run
  authority, planned traffic demand, extreme-event specification and native
  outputs; replays exact simulation steps and vehicle lifecycles; derives the
  all-planned-demand finite-horizon system-time measure; and retains unsafe
  outcomes while excluding them from primary comparison and method selection.
- Added paired candidate-versus-strongest-baseline result-sensitivity replay
  with fully crossed calibration cases, raw selection evidence, source and
  implementation byte binding, fixed-work budgets and explicit
  method-by-compute-environment interaction reporting. Native calibration
  metric derivation, trusted chronology and scientific inference remain
  blocked.
- Kept machine identity, numerical-runtime equivalence and resource placement
  separate. Cross-machine results are robustness evidence rather than pooled
  scientific replicates, and wall-clock performance remains separate from
  fixed-work scientific outcomes.
- Kept structurally valid compute-evidence replay distinct from scientific
  admission at the process boundary: the v0.4 CLI emits the structural report
  but exits with status 3 while formal admission remains false; malformed or
  incomplete evidence exits with status 2.
- Replayed all 93 local test files in disjoint groups after the final hardening:
  3,246 tests passed, 15 platform-specific tests were skipped and none failed.
  The split execution avoided masking results behind the duration of the
  longest evidence-replay tests; it did not weaken or omit a test file.
- No SUMO traffic step, TraCI traffic connection, PINN training, remote
  scientific workload, archive extraction or artifact execution was performed
  for this milestone.

## Compute-resource attribution and result-sensitivity closure - 2026-08-29

- Added a seven-axis compute-environment identity model that separates the
  physical host, numerical runtime equivalence, and exact scheduler/resource
  allocation. Workload-exposed CPU topology, NUMA/memory capacity and cgroup
  limits, selected GPU hardware class, and selected GPU firmware class are
  replayed without placing instance identifiers in factor axes.
- Bound strict GPU diagnostics to one canonical GPU UUID, rejected ordinal
  visibility and known unavailable identifiers, linked hardware and firmware
  through one hashed allocation-only device record, and retained the inability
  to attest arbitrary identifier preimages as an explicit formal blocker.
- Repaired pointer-width-safe Windows process-affinity and loaded-module API
  calls. Windows hosts above one processor group, or hosts without complete
  CPU-topology, memory-capacity, firmware, or group-aware evidence, remain
  fail-closed rather than being treated as comparable resources.
- Added exact PRE/workload/POST scientific-input binding, workload monotonic
  bounds, selected-resource class hashes, strict namespace/cpuset/memset and
  scheduler cross-checks, and anchored dynamic-library classification. Missing
  BIOS or CPU-microcode evidence now blocks a common-runtime interpretation.
- Added result-sensitivity replay with complete contrast-family crossing over
  declared urban-traffic scientific units and algorithmic seeds, exact
  scientific payload bytes, fixed-work counts, execution order, resource
  placement, upstream compute reasons, and scalar tolerance calculations.
- Closed diagnostic false-pass paths involving resource drift, scientific
  input substitution, injected environment verifiers, block-label aliasing,
  unequal fixed work, wall-clock window substitution, incomplete condition
  coverage, negative-zero tolerances, and missing upstream evidence.
- Kept scientific inference, candidate-versus-strongest-baseline
  difference-in-differences, native SUMO/PINN estimand replay, formal compute
  admission, and wall-clock performance comparability explicitly false. No
  SUMO traffic step, TraCI traffic process, PINN training step, or remote
  scientific experiment was executed for this engineering milestone.
- Final independent validation used compute contract
  `a209971e70ebf763a0a7767fca451f355d7c1d04f0cfbcfe40ab12f297c17a0f`
  and result-sensitivity contract
  `a3738193c2ae05c3ac1ced92c17e843deb6cb38fb8c42b306f8493d102f6307e`;
  compute tests passed 70/70, result tests passed 42/42, the selected
  compatibility suite passed 68/68, and both independent red teams reported
  no remaining P0 or P1 false-pass path in their tested scope.

## Machine reproducibility and DB diagnostic closure — 2026-08-29

- Recorded read-only GPU/CPU environment differences without storing private
  connection details, kept every host outside formal admission, and prohibited
  pooling across nonidentical runtime identities.
- Documented and blocked priority-label factor confounding, physical-instance
  versus numerical-equivalence identity mixing, R2 workload drift, Windows
  processor-group ambiguity, scientific-unit pseudoreplication, incomplete
  semantic work/result replay, and wall-clock/order confounding.
- Made the legacy Windows affinity fallback fail closed above one 64-processor
  group until group-aware processor, thread, CPU-set, and NUMA evidence exists.
- Added server-only DB-SV02--06 fixture, collector, raw trace verifier, paired
  replay and protocol. The complete diagnostic replay can never change the
  five formal gate states from `NOT_RUN/HOLD` under the current fixed blockers.
- Corrected the TraCI departure-delay API to `vehicle.getDepartDelay`, required
  exact setRoute/readback semantics, and verified ordered external/internal
  lane, route-index, lane-position, compiled-lane-length and all-12-via
  transitions. No local or remote SUMO traffic step was executed for this
  development checkpoint.
- Added the server-only DB-SV07--12 diagnostic collector and independent raw
  replay verifier. The replay now requires an exact empty-list return from
  subscription-free `simulationStep`, derives every active lane length from
  archived compiled-network bytes, covers all eight frozen routes and all four
  `u_c` lane histories, and rejects lane-length/history mutations.
- Closed diagnostic false-pass paths by enforcing an exact per-session vehicle
  state machine, exact event/issue/departure call epochs, every authoritative
  external--internal movement lane, and a compiled-length global route progress
  bound of at most 6.945 m per 500 ms step through isolated completion.
- Kept all six DB-SV07--12 formal states at `NOT_RUN/HOLD`; the current
  cross-environment role pair is compatibility evidence only and cannot be
  interpreted as an identifiable machine-configuration effect or a scientific
  replicate.

## Runtime evidence correction — 2026-08-28

- Replaced the infeasible cached-grammar `netconvert` probe with local-only XSD
  validation, removed warning suppression, froze exact successful stdout, and
  bound the corrected semantics into the runtime lock and attestation receipt.
- Hardened generated-network evidence to a stable, nonempty, bounded regular
  file read through a no-follow descriptor, and rejected Boolean/integer type
  aliases throughout the affected receipt fields.
- Retained the failed formal attempt as historical evidence; no traffic process
  or simulation step was started during diagnosis.
- Collected and independently reverified three authoritative server receipts on
  append-only sequences 4--6: each role passed SV01--SV04 and the isolated
  SUMO 1.25 pair passed narrow selected-artifact/tree SV05. No SUMO traffic
  process or simulation step was started.

## v2.2-draft — 2026-08-25

- 完成 v2.1 科学、执行、完整性和新颖性审计。
- 将旗舰主线收窄为现实机制、事前测量与可干预性。
- 增加有限幅度放大和因果反馈可生存定义。
- 将稀疏状态—事件联合反演设为首要物理智能方法任务。
- 建立 Git、治理合同、测试隔离、基线公平、远程安全和冻结层级。
- 修复 DAG 自依赖、现场安全绕行、测试集重复使用和 P/H/R 分支归因问题。
- 建立 F-H1/F-H2/F-H3 的 estimand—endpoint—test 外键及 Gate registry。
- 将增广输入、有限幅度增益、非预知反馈可生存裕度和联合边界写成可冻结合同。
- 实现 T0 Godunov-CTM、事故界面、质量账本和 T1 full-FIFO/priority 节点核心。
- 实现有限幅放大、尺度/活动集/网格敏感性和保守可生存分类。
- 将 Nature 旗舰路线与证据匹配投稿路线分离，并新增广度/强定理 Gate G11B。
- 开始实现 T0/T1 Godunov-CTM 参考物理及局部供给冲击测试。
- 登记 UTD19、USDOT Connected Vehicle Pilots、NYC、NGSIM 与 I-24 的现实数据适配和缺口，不把公开覆盖误判为 G1 通过。
- 增加不读取凭据的远程只读 preflight 与 fail-closed 资源检查，为服务器实验冻结做准备。
- 实现拓扑感知、严格配对且带自哈希 manifest 的局部供给损失与负对照生成器。
- 实现小型 DAG 多链路 CTM、时变 movement capacity、有限存储回溢和全网质量账本；
  单商品、固定转向、正优先级的一般 M×N full-FIFO 已实现，并复现 Wright et al. (2017) 的 4×4 公开算例。
- 增加与生产渐进填充不同的加权 leximin/HiGHS 可执行路径，完成 1,000 个冻结状态交叉验证；
  冻结 manifest 为
  `75ac32d935d3c58b487d2902287d19e8fe1ba42511bb83493d92e5b7d2cafce5`，最新开发态
  最大归一化差异为 `1.513397740373464e-08`（trial 991），oracle primal residual 为
  `2.220446049250313e-16`，生产守恒 residual 为 `6.055260824536048e-16`。该路径只称
  direct-dependency-guarded executable comparison，不冒充独立人员复现。
- 将 general/partial FIFO 事件排序改为 binary64 表示值的精确有理交叉乘法；冻结
  `-65/-63/-8/-1/0/+1/+8/+63/+65` ULP 分支、真实并发和一个量级为一的假并发/
  假阻塞反例，禁止对不连续 active set 使用对称时间容差。
- 实现 standalone 互限区间 partial-FIFO、一个冻结配置的冲突安全
  GREEN–YELLOW–ALL_RED golden trajectory 与 8 个 fail-closed 状态/时间/结果完整性案例；
  signal 合同 digest 为
  `f0a1f87f6a038125f21b202129db07247fbbd96130e9e2f8c04fedb103884b6c`。
- 增加 240/240 唯一、固定种子的精确有理数 partial-FIFO 交叉验证案例，覆盖区间重叠、
  连续饱和、原子并发事件、零需求/供给和 full-FIFO 退化；精确 reference manifest 为
  `853ac4afbc19e55823b59b50b7cde800602b5acb3e40903ab8616fb826113a12`，该路径不冒充
  独立人员复现。
- 加固同步环状 CTM smoke/stress：冻结 network spec
  `c9ab3d91312ce17cb2848e6a707a16e281f79917415b07863c779dcd9bff690e` 与 100 场
  manifest `ba3bb289807c9d60bf6a21751afa824ab399bc595e48f14305d6343923fae7b3`；
  100/100 场分别验证 cycle、topology fingerprint、目标正支撑和精确 factor 传播。反馈
  movement 正流仅作描述，不作因果判据；当前误差上限为 relative ledger
  `2.32885764384602e-15`、absolute step `3.712308238590367e-16`。
- 当前循环实验仍仅为 60–90 步、12–18 模型时间单位的 smoke/stress。统一网络接入、
  100 场校准 60–90 分钟反证战役、方向反转、行为改道及真实信控仍显式阻断。
- 将 Wright et al. (2017) Example 1 Table 1 的算术与 full-FIFO 内部矛盾登记为
  待外部数学复核的内部复现发现，不将论文表格盲目用作数值金标准。
- 实现四时钟 issue-time 观测快照、修订历史完整性校验、任务信息隔离与缺失/延迟审计。
- 实现可冻结的经验/有限集合 CRPS 与 Brier score 基元，并保留逐分量、权重和有效掩码审计。
- 增加独立运营端点试标协议；阈值只能依据构念、可靠性与数据可得性选择，禁止按模型效果选择。
- 强化 P0 fail-closed 校验、远程安全、公共数据适配、风险登记和软件证据与科学 Gate 的分离。
- 将 T0/T1 软件证据升级为 v7（schema/runner `1.7.0`）双提交机器约束：source commit
  必须不含报告与清单，正式 runner 必须从该提交的 detached linked worktree 以
  `python -I -B -X utf8 ... --evidence-mode` 运行；外部同目录 pending 文件通过 atomic
  create-if-absent hard link 发布，禁止覆盖竞态，清理失败则回滚。
- 冻结 16 个有序必需 `PASS` 检查与 1 个 integrated-scope `BLOCKED` 检查；严格拒绝
  重复 JSON key、非有限数、伪造 criteria/summary 和 provenance-only 报告。
- index 阶段以 `HEAD` 为 source revision，要求报告与清单恰为两个 mode-`100644`
  staged additions；committed 阶段直接解析 raw commit，要求唯一父提交为 source revision，
  且 evidence commit 只新增这两个文件。
- 将 checksum manifest 绑定到 HEAD、完整 index/HEAD 元数据快照 SHA256 与 manifest blob OID；
  从 source revision blob 加载 checksum verifier，并增加未 stage、旧 HEAD、mode/对象漂移、
  Git 环境重定向、replace/graft 与提交后脏工作树负测。
- 从 source commit blob 私有物化声明源码，以 `-I -B -X utf8` 重放并对确定性字段进行
  类型敏感 canonical JSON 比较；provenance 使用精确键集合，环境与 determinism 稳定子集
  必须与 replay 一致，`generated_at_utc` 和 snapshot 特有字段不声称逐字节可复现。
- nominal success 的 Git 检查或 runner replay 只要产生 stderr 即 fail closed。
- 将 oracle 独立性措辞收窄为双向静态直接依赖守卫，并绑定实际运行 callable 的源码位置；
  仍明确不构成独立人员复现或 Gate 签字。
- 加固 T0/T1 数值结果契约：duration 使用 2 ULP 且上限 `0.125` step 的 bounded 判定，
  时间网格必须 finite 且严格递增；状态、流量、结果 shape/horizon、transition witness 与
  逐步/累计质量 ledger 必须有限、自洽并以只读对象返回。
- 同一 source commit 内的冻结注册表与 digest 仅是版本控制审计锚点，不是外部预注册。
  本 changelog 不表示正式 v7 证据已生成或研究已达到 Nature/现实世界验证水平。

原始 v2.1 文件保留不变，供审计和变更追踪。
