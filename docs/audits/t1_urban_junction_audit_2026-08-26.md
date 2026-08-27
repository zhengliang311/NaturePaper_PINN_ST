# T1 urban-junction audit supplement

Date: 2026-08-26

Current-state update: 2026-08-27

Decision: `CONTINUE / TECHNICAL_CANDIDATE / NOT_GATE_READY`

## Outcome

The previous T1 reference could create a false cascade by applying full FIFO
to movements occupying different lateral road space, could not rule out
simultaneous conflicting movement capacity, and rejected every directed
network cycle. The repository now contains two evidence layers that must not
be conflated:

1. a completed historical v7 formal software-verification artifact covering
   the standalone semantics and cyclic numerical smoke/stress scope; and
2. a distinct v8 integrated software-model falsification implementation whose
   source-commit freeze records deterministic development observations and
   formal status `NOT_RUN`; a formal result can be identified only by the later
   outer v8 evidence report and two-commit verification.

V8 connects topology-bound signal movements, incident factors,
mutual-restriction partial FIFO, and directed cycles in the same
road-transportation-network runs. That closes the obsolete claim that those
software components are disconnected. It does not close G3, physical
calibration, real-data validation, or the calibrated 60--90-minute campaign.

## Preserved historical v7 evidence

The formal v7 two-commit artifact is complete and remains historical evidence
within its declared software-only scope:

- attested source commit:
  `b0b5a1027b2bf97a8117cc6b9c245c9b4b217d46`;
- evidence commit:
  `8ef56c4ac5f62b18f64f998d23d601fe028fa01c`;
- canonical report SHA256:
  `9e9b9c97bd37df04765a38a30316d3393ef99eb1f8a15ba6aee613e1a8701e80`;
- committed verifier outcome: `PASS`, with 137 checksum-listed files and 26
  source-hashed files;
- report outcome: 16 required `PASS` checks, one explicitly scoped `BLOCKED`
  check, `PASSED_WITH_BLOCKED_SCOPE`, and gate `NOT_ASSESSED`.

The v7 artifact includes the frozen 1,000-case weighted-leximin comparison,
300 partial-FIFO degeneration cases, 240 unique exact-rational partial-FIFO
cases, the exclusive-turn counterexample, one six-interval signal golden
trajectory with 8/8 fail-closed cases, and 100 cyclic mass/schedule scenarios.
Its cyclic duration was 60--90 steps at `dt=0.2`, or 12--18 model-time units,
not 60--90 physical minutes. Preserving v7 does not upgrade it to integrated,
empirical, causal, or gate evidence.

## V8 integrated development observations

The separate v8 source-commit record has status
`IMPLEMENTED_DEVELOPMENT_AWAITING_FORMAL_REPLAY`; this status and its
`NOT_RUN` formal-replay field describe the source-commit freeze timepoint,
before
an outer v8 evidence report can exist. The frozen specification is
`configs/physics/t1_integrated_falsification_v8.yaml` with SHA256
`499de9e682fc337f7a4baa0a9677d3627605e460ba214e1c2b185f809513f126`.
Its frozen analysis-contract SHA256 is
`8a886752d8373579d6bb0f8a0b1311ba40983cb4504e7ab3dd253781f06d5269`,
and its frozen arm-definition-manifest SHA256 is
`b91d13520a3be025d9fe87531f83130d7d9d3bd03988195d38e31af12fb3e9a1`.
This is not external preregistration. Its domain is road transportation
networks only, its evidence scope is software-model falsification only, and
its time basis is model-time units only. `seconds_per_model_time_unit` and
`duration_minutes` are null; physical calibration is `BLOCKED`.

The latest deterministic development run retained 28/28 arms: 8 primary and
20 CF3 robustness arms, with 2,814 full external-boundary records. The
development observations were:

- CF1 `CF1_EXCLUSIVE_TURN_FALSE_FULL_FIFO_CASCADE`: full cross-FIFO endpoint
  `0`, lane-specific partial-FIFO endpoint `20`, contrast `+20` model-mass
  units;
- CF2 `CF2_UNSAFE_CONFLICT_EDGE_OMISSION_FALSE_IMPROVEMENT`: canonical safe
  endpoint `100`, unsafe exact-edge-omission negative-control endpoint `400`,
  contrast `+300`; canonical conflicting positive-capacity events were `0`
  versus `40` in the deliberately unsafe negative control. The unsafe arm is
  ineligible as control evidence;
- CF3 `CF3_CYCLE_FEEDBACK_REVERSES_DAG_POLICY_CONCLUSION`: the primary
  candidate-minus-baseline contrast was `+12.764321460730002` on the DAG and
  `-10.816666481762866` on the cycle. All five robustness settings retained
  the sign reversal:
  `beta_075_h40=(11.046817413241797, -11.01425778464801)`,
  `beta_085_h40=(14.550864204302457, -10.550552447441135)`,
  `beta_075_h45=(35.111575823479996, -11.5333807424621)`,
  `beta_080_h45=(39.08003063258769, -10.728962689030254)`, and
  `beta_085_h45=(43.15553019543188, -9.818269053490496)`.

The maximum hard-constraint violation count was zero. Maximum relative mass
error was `3.6675925466382136e-16`, maximum absolute step residual was
`7.194245199571014e-14`, and maximum absolute cumulative residual was
`2.0605739337042905e-13`. The frozen arm-definition-manifest SHA256 is
`b91d13520a3be025d9fe87531f83130d7d9d3bd03988195d38e31af12fb3e9a1`.
The current development-report content SHA256 is
`b3be14e13a7aa43162185296b71dee31f2ad053c988f1b5052be3d6f91438ed8`.
That content digest is a development observation only, not a formal freeze or
acceptance anchor. Formal acceptance recomputes the digest and compares the full
replay through the outer v8 evidence report and two-commit verifier. No formal
result is claimed by the source-commit metadata.

## What the current checks establish

The standalone production event selectors compare exact rational values
represented by binary64 numerator/denominator pairs using integer
cross-products. The ULP probes and exact-rational reference constrain a
discontinuous active-set boundary within the declared arithmetic and model;
they are not independent-person reproduction or general proof.

The standalone exclusive-turn construction and integrated CF1 both show,
within their frozen models, that full cross-FIFO can erase unrelated discharge
that lane-specific partial FIFO retains. This establishes model-structure
sensitivity, not real lane-use validity or an empirical cascade.

The legacy signal golden check remains a deliberately narrow opaque-string
state-machine test. In v8, positive-turning movements are separately bound by
`node_id` and `SignalMovement(incoming_link_id, outgoing_link_id)`, with
signal and incident factors applied in the same network run. CF2 detects the
unsafe conflict-edge-omission negative control. Neither result validates an
actual city's phase plan, detector logic, permissive turns, pedestrian timing,
pre-emption, faults, or lost time.

The historical v7 cycle check establishes mass accounting and factor
propagation on its frozen topology. V8 CF3 adds a paired within-model DAG/cycle
policy-response reversal under frozen edits and robustness settings. That is
a software-model counterexample, not a causal estimate about a real road
network.

Supporting integrity checks reject non-finite values and audit movement
identity, hard flow/density constraints, full external-boundary histories,
stepwise and cumulative mass closure, signal states, factors, and transition
witnesses. These are software-integrity properties, not physical validation.

## Remaining blockers

At the source-commit freeze, v8 necessarily records formal replay as `NOT_RUN`.
The formal software replay is a separate outer-evidence process; it is not a
condition for unblocking the calibrated physical/empirical campaign below.

1. The v8 model has no physical-time mapping. Its arms cannot be counted as 100
   independent, calibrated 60--90-minute physical cases.
2. The calibrated campaign lacks real road topology, demand, lane-use,
   signal-timing, incident, endpoint/event, and physical-time calibration data,
   plus independent external validation and signoff.
3. The one-commodity first-order CTM still excludes lane-state dynamics,
   multiple vehicle commodities, endogenous lane/route choice, actuated and
   permissive control, pedestrian phases, pre-emption, controller faults, and
   authoritative lost-time semantics.
4. The algorithmic oracle and exact-rational reference remain same-project
   implementations. The Wright 2017 Example 1 Table 1 discrepancy still
   requires external MATH review; neither path supplies independent-human
   replication.
5. Required YAML scalar subsets are machine-bound, but
   `complete_yaml_validation=false` remains explicit. The calibrated campaign
   requires executable binding of its physical inputs, endpoint/event
   contracts, scenario independence, and thresholds before freezing.
6. G2 is not passed, and no genuine independent PHY/MATH/STAT/PI content-hash
   signoff exists.

## Decision

Replace the obsolete blanket statement “partial FIFO, conflict SPaT, and
cycles are not implemented” with the precise statement: historical v7 formal
software evidence is preserved; v8 integrates topology-bound signal,
incident, mutual-restriction partial-FIFO, and directed-cycle components and
has 28-arm CF1--CF3 development observations. The source-commit metadata
properly remains `NOT_RUN`; any formal software result can be identified only by
the outer v8 evidence report and two-commit verifier. The real-data calibrated
physical/empirical campaign remains separately open.

No current T1 result supports an empirical cascade claim, a causal
intervention claim, G3 or GP2 passage, field-control authorization,
publication-level sufficiency, or Nature/Nature-priority-subjournal readiness.

Primary formulations: Wright et al., *Transportation Research Part B* 105
(2017), DOI `10.1016/j.trb.2017.09.001`; Wright et al.,
*IFAC-PapersOnLine* 49(18) (2016), DOI `10.1016/j.ifacol.2016.10.307`.
