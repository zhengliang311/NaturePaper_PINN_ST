# T1 urban-junction audit supplement

Date: 2026-08-26

Decision: `CONTINUE / TECHNICAL_CANDIDATE / NOT_GATE_READY`

## Outcome

The previous T1 reference could create a false cascade by applying full FIFO
to movements that occupy different lateral road space, could not rule out
simultaneous conflicting movement capacity, and rejected every directed
network cycle. The new software slice materially reduces those construct
risks, but it does not close G3.

The latest deterministic development run over frozen inputs produced:

- 1,000 fixed-seed full-FIFO states compared against a separately written
  weighted-leximin SciPy/HiGHS LP hierarchy, with frozen input-manifest SHA256
  `75ac32d935d3c58b487d2902287d19e8fe1ba42511bb83493d92e5b7d2cafce5`:
  maximum normalized movement-flow difference
  `1.513397740373464e-08` at trial 991, maximum oracle primal residual
  `2.220446049250313e-16`, maximum production conservation residual
  `6.055260824536048e-16`, and zero hard violations;
- nine exact represented-rational event-ordering cases at binary64 offsets
  `-65, -63, -8, -1, 0, +1, +8, +63, +65` ULP, where the zero-offset case is
  true concurrency, plus a tenth order-one false-tie/false-blocker
  counterexample;
- 300 fixed-seed full-FIFO degenerations of the mutual-restriction solver:
  maximum normalized difference `2.680123535326307e-16`, maximum normalized
  conservation residual `4.574310501857545e-16`, and zero hard violations;
- 240/240 frozen rational partial-FIFO cases were unique and compared with a
  pure standard-library `Fraction` reference whose input-manifest SHA256 is
  `853ac4afbc19e55823b59b50b7cde800602b5acb3e40903ab8616fb826113a12`;
  maximum normalized movement-flow difference was
  `1.5860328923216522e-16`, maximum normalized production conservation
  residual was `3.0839528461809903e-16`, with zero hard violations;
- the retained exclusive-turn counterexample: full FIFO sends `[0, 0]`, while
  no-cross-movement FIFO sends `[0, 50]` under the same demand and supply;
- one exact six-interval GREEN, GREEN, YELLOW, YELLOW, ALL_RED, GREEN golden
  trajectory, with zero conflicting positive-capacity events, plus 8/8 frozen
  fail-closed adversarial cases; their combined frozen contract SHA256 is
  `f0a1f87f6a038125f21b202129db07247fbbd96130e9e2f8c04fedb103884b6c`;
- 100 fixed-seed synchronous cyclic finite-storage scenarios with frozen
  network-specification SHA256
  `c9ab3d91312ce17cb2848e6a707a16e281f79917415b07863c779dcd9bff690e`
  and input-manifest SHA256
  `ba3bb289807c9d60bf6a21751afa824ab399bc595e48f14305d6343923fae7b3`:
  60--90 steps at `dt=0.2`, hence 12--18 model-time units rather than minutes;
  verifier-side cycle, topology-fingerprint, positive target-support, and exact
  scheduled-factor propagation checks passed in 100/100 scenarios. The
  feedback movement was positive in 100/100 scenarios, but that is a
  descriptive observation, not a causal criterion. Maximum relative
  mass-ledger error was `2.32885764384602e-15`, maximum absolute step
  residual was `3.712308238590367e-16`, with zero node residual and zero
  density violations.

This remains a development software/numerical result, not a formal v7 evidence
artifact. The report, manifest, source hashes, environment, Git provenance, and
deterministic replay must be regenerated and verified through the separate
source and evidence commits before these values become versioned evidence.
Freezing registries and digests in the same source commit provides an auditable
version-control anchor; it is not external preregistration or independent
confirmation.

## What the current checks establish

The production event selectors compare the exact rational values represented
by binary64 numerator/denominator pairs using integer cross-products. A float
quotient is used only as a safe state-advance value, and only exactly equal
represented ratios are concurrent. The nine ULP probes and the order-one
false-tie counterexample test this discontinuous active-set boundary; they do
not establish correctness outside the declared arithmetic and model.

The frozen exclusive-turn construction demonstrates an existential
counterexample within the declared model: full FIFO erases the unrelated
discharge, whereas no-cross-movement FIFO does not. Therefore, a cascade
boundary that changes between the frozen full- and partial-FIFO semantics is
model-structure-sensitive and cannot be presented as a robust empirical
mechanism without lane-use evidence.

The signal check exactly matches one frozen six-interval trajectory and rejects
eight forged or non-representable boundary cases, including unbounded
duration-grid tolerance, unreachable state, distorted next-state time,
unauthorized state construction, and inconsistent result witnesses. It does
not exhaustively validate the controller, bind opaque movement strings to a
road topology, or establish that a particular city's phase plan, permissive
turns, detector logic, or lost time is correct.

The 100 frozen cyclic scenarios satisfy the registered smoke/stress numerical
mass-ledger thresholds on the tested feedback topology. The frozen
specification, per-scenario cycle, and target support are checked independently
of the simulator output; exact factor propagation is checked against the
recorded node-flow history. Positive feedback movement is reported
descriptively only. Finite numerical tests are not a mathematical
proof, and they do not establish a network-response effect, a cascade endpoint,
or the registered direction reversal between a DAG approximation and a cyclic
model.

Supporting T0/T1 integrity checks use bounded two-ULP duration-grid allowances
capped at `0.125` step where applicable, reject non-finite or non-increasing
time grids, and validate finite read-only result shapes, horizons, transition
witnesses, and mass-ledger identities. These are software-integrity properties,
not real-world scientific validation.

## Remaining blockers

1. The LP oracle is protected by bidirectional direct-static-dependency guards
   and audited callable origins, but it was created within the same project and
   shares the numerical environment and mathematical formulation. It is not
   proof of semantic independence, an independent-person reproduction, or a
   reviewer signoff.
2. The exact rational partial-FIFO reference removes float ambiguity for its
   frozen small-case scope, but it was also created inside this project and is
   not an independent-person reproduction or reviewer signoff. The Wright
   2017 Example 1 Table 1 discrepancy requires external MATH review.
3. Partial FIFO is standalone. It has no lane-state dynamics, multiple
   commodities, endogenous lane choice, route choice, or network-node
   integration.
4. The signal state machine is standalone. Its one frozen timing/configuration
   trajectory and eight fail-closed cases do not exhaust the reachable state
   space. Movement IDs remain opaque strings rather than topology-bound
   `(incoming_link_id, outgoing_link_id)` objects. Its yellow discharge factor
   is a frozen abstraction; permissive, actuated, pedestrian, pre-emption,
   controller-fault, and authoritative lost-time semantics are absent.
5. The current cyclic report binds the scheduled factor window, positive
   target support, topology, cycle, and factor propagation. Positive feedback
   movement is descriptive only. It does not bind a paired no-shock
   counterfactual, network-response effect, causal shock effect, or cascade
   endpoint.
6. The 100 cyclic scenarios use dimensionless reference units. They are not
   the calibrated 60--90 minute campaign required by the urban-junction
   contract.
7. The machine checks bind only required YAML scalar subsets and explicitly
   report `complete_yaml_validation=false`. The contract now separates
   `cyclic_mass_smoke_stress` from `integrated_calibrated_campaign`, but the
   blocked minute-calibrated campaign and the rest of the YAML still require
   explicit executable binding before that campaign is frozen.
8. The three mandatory integrated counterexamples have not all been executed
   in one partial-FIFO plus SPaT plus cyclic-network model.
9. The latest run is not yet a completed v7 source/evidence two-commit artifact.
   Same-source-commit freezing is not external preregistration.
10. G2 is not passed, and no genuine PHY/MATH/STAT/PI content-hash signoff exists.

## Decision

Replace the old blanket statement “partial FIFO, conflict SPaT, and cycles are
not implemented” with the narrower statement: standalone partial-FIFO
semantics, exact represented-rational event ordering, and one signal
configuration with eight fail-closed cases pass current development checks,
while 100 frozen cyclic scenarios pass only a topology/factor-propagation and
mass-conservation smoke/stress contract. The formal v7 evidence bundle and
integrated calibrated falsification remain open. The next technical slice must
connect these components, execute every externally registered counterexample,
and retain all reversals, non-reversals, and null results before any GP1/GP2
scale-up. None of the current T1 software checks constitutes real-world
scientific validation or evidence of Nature-level readiness.

Primary formulations: Wright et al., *Transportation Research Part B* 105
(2017), DOI `10.1016/j.trb.2017.09.001`; Wright et al.,
*IFAC-PapersOnLine* 49(18) (2016), DOI `10.1016/j.ifacol.2016.10.307`.
