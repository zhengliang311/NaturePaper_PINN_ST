# Candidate–baseline result-sensitivity method pairing v0.4

> Internal reproducibility and audit record only. This document is not manuscript or
> Supplementary Information text. Internal version, admission, blocker, replay and
> evidence-binding terminology must not be copied into submission prose.

## Scope and scientific interpretation

Different compute machines can change SUMO and PINN results. CPU instruction dispatch,
GPU architecture, drivers, CUDA libraries, BLAS implementations, thread scheduling,
floating-point reduction order and deterministic-algorithm support can all change numerical
trajectories. A seed fixes a stochastic input; it does not prove bitwise or scientific
machine invariance.

The v0.4 wrapper therefore compares two methods only after each method independently passes
the production v0.3 raw replay. For every declared road-traffic scientific unit, seed,
environment contrast family and metric, it requires this complete block:

| Compute-environment member | Candidate method | Frozen strongest baseline |
| --- | --- | --- |
| Reference | one complete retained run | one complete retained run |
| Target | one complete retained run | one complete retained run |

The plan must explicitly declare one of two budget-comparison modes. Every
`BUDGET_SPECIFICATION` is canonical JSON with exactly four fields: schema version,
`FIXED_WORK` kind, positive integer work count and work-count unit. The recommended primary
mode is `BEST_PRACTICE_METHOD_SPECIFIC_FIXED_WORK`: the candidate's complete canonical
budget bytes must remain constant across all environments, road-network scientific units
and seeds, and the strongest baseline's complete canonical budget bytes must independently
remain constant across the same crossing. Candidate and baseline budget specifications may
differ in this mode. The wrapper establishes only byte consistency with the self-contained
plan; it does not establish externally trusted pre-experiment freezing.

`EQUALIZED_WORK` additionally requires the complete candidate and baseline canonical budget
bytes to be identical, not merely matching count/unit labels. It is an independent
resource-sensitivity analysis, not the recommended primary method comparison.

Both modes still require the same road network, traffic demand, extreme-event
specification, signal-control specification, seed assignment and all other non-budget,
non-method semantic payload bytes. Within a corresponding environment cell, the two methods
must also use the same physical-instance identity, seven-factor compute-environment
identity, resource class, CPU-set identity, visible-device set and selected-device identity.

This separates two questions:

1. Does the candidate improve the declared urban-traffic metric within each compute
   environment?
2. Does that candidate-versus-baseline effect change when the compute environment changes?

It does not turn a compute-environment contrast into a real-world causal intervention. The
reported interaction is explicitly not a causal difference-in-differences estimand.

## Raw-input trust boundary

The implementation is
`scripts/remote/verify_result_sensitivity_method_pair_v04.py`. Its public replay function
accepts only a strict `MethodPairEvidence` containing two strict `V03RawBundle` objects, the
complete frozen-baseline-selection evidence, raw comparator implementation and dependency
artifacts, raw calibration outputs and metric-derivation reports, and the standalone SUMO
adapter contract bytes. There is deliberately no field for a caller-supplied v0.3 report or
verifier callback.

For both candidate and baseline, the wrapper calls the production
`verify_result_sensitivity_v03.verify_analysis` entry point with:

- `environment_verifier=None`;
- `test_only_allow_environment_verifier=False`;
- the complete raw v0.3 plan, evidence mapping, execution-order receipt, environment contract
  and sensitivity contract.

It then requires all three authoritative v0.3 diagnostic raw-replay fields to be true and
`environment_verifier_mode` to equal `PRODUCTION_DEFAULT`. The v0.4 plan binds every bundle
by the raw plan hash, environment-contract hash, order-receipt hash, sensitivity-contract
hash and a deterministic digest over every evidence byte. The v0.4 plan source commit, both
replayed v0.3 plan source commits and every comparator-registry source commit must be
identical. A valid-looking, self-reported v0.3 summary or a detached registry identity
cannot substitute for raw replay.

## Frozen supplied-score baseline-selection replay

The method pair requires three canonical selection artifacts plus all raw artifacts to
which the registry and calibration records refer:

- `BASELINE_COMPARATOR_REGISTRY-v0.4`: complete sorted comparator rows. Every method id is
  bound to its configuration hash, source commit, dependency-lock hash and implementation-
  artifact hash; configuration identities must be unique. The verifier replays the exact
  dependency-lock and implementation-artifact bytes for every registered method. This is a
  raw-byte identity check only: retained implementation bytes do not prove a reproducible
  build, source provenance or equivalence of binaries produced on another machine;
- `BASELINE_SELECTION_PROTOCOL-v0.4`: selection metric and direction, non-test split roles,
  exact binary64 aggregation rule, lexicographic tie-break rule and an exact
  `locked_test_access_allowed: false` declaration;
- `BASELINE_SELECTION_REPORT-v0.4`: the complete evaluated set, retained per-record
  calibration scores, selected method and raw hashes of the registry and protocol. Every
  score record binds a unique calibration-case id, split role, raw calibration-output hash
  and canonical metric-derivation-report hash. The derivation report repeats and binds the
  method, case, role, supplied score, metric and raw-output hash. v0.4 does not independently
  derive that score from native SUMO or PINN output; both the output and derivation report are
  treated as supplied, hash-bound artifacts.

Every comparator must cover the same non-empty, unique set of
`(calibration_case_id, split_role)` pairs. Records are canonically ordered by method, case
and role, and the arithmetic mean gives every declared case-role pair equal weight. This
closes the method-specific cherry-picking path in which one comparator could be evaluated
on an easier or incomplete calibration roster. The verifier groups the canonical binary64
score records by method, replays the declared arithmetic mean with `math.fsum`, applies the
metric direction and then applies the frozen lexicographic tie break. The comparator selected
by this supplied-score replay must equal the selected id and method-pair id, and its registry
configuration hash must
equal the actual baseline configuration bytes. Consequently, another registered method id
cannot be attached to the same baseline bytes.

Accordingly, the positive report fields describe only supplied-artifact raw binding and
replayed selection. The report emits
`baseline_calibration_native_metric_derivation_replay_pass: false` and
`baseline_comparator_reproducible_build_proven: false`; the contract retains
`BASELINE_CALIBRATION_NATIVE_METRIC_DERIVATION_UNIMPLEMENTED` as a formal blocker. It must not
be interpreted as evidence that v0.4 natively re-derived the calibration metric or identified
the scientifically strongest available comparator.

These self-contained checks still do not provide trusted external chronology. The report
therefore explicitly emits both
`baseline_selection_trusted_chronology_established: false` and
`cross_method_trusted_external_chronology_established: false`, and the contract retains
`BASELINE_SELECTION_TRUSTED_CHRONOLOGY_UNIMPLEMENTED` as a formal blocker.

## Four-run blocks and randomized method order

Every candidate v0.3 contrast family is mapped exactly once to one baseline v0.3 contrast
family. Both sides must cover the same complete declared-unit-by-seed crossing and have the
same contrast type, changed axes, axis category and host-instance relationship. Member zero
is the reference compute environment and member one is the target compute environment.

Within each family × scientific cell × environment member, the first method is derived by
`SHA256_ASCII_METHOD_ORDER-v1`:

```text
SHA256(
  "SHA256_ASCII_METHOD_ORDER-v1" + "|" + seed_hex + "|" + analysis_id + "|" +
  family_id + "|" + scientific_cell_id + "|" + environment_member
)[0] mod 2
```

Zero selects `CANDIDATE`; one selects `STRONGEST_BASELINE`. The raw PRE and POST UTC times
must form non-overlapping intervals and reproduce that order. Each method's v0.3 order
receipt is also replayed independently. Candidate and baseline run ids, process-nonce
commitments and process identities must be disjoint within the supplied evidence.

The method-pair plan also commits a deterministic byte digest over the two declared
execution rosters, including method role, execution id, contrast id, environment id and
scientific cell. This detects roster drift relative to the supplied v0.3 plans. It is not an
external immutable roster, trusted timestamp or launcher-issued execution namespace. The
report therefore always keeps `external_immutable_execution_roster_established`,
`trusted_launcher_execution_issuance_established` and
`failed_run_omission_prevention_established` false. The corresponding external-roster and
launcher-issuance blockers remain active.

## Fixed work, failures and input identity

Every execution must use a supported workload kind and one canonical four-field
`METHOD-FIXED-WORK-BUDGET-SPECIFICATION-v0.4` payload. Its fixed-work kind, positive count
and unit must agree with the v0.3 execution and work-count evidence. Under the recommended
method-specific mode, the complete payload bytes are invariant within each method across
every environment, scientific unit and seed, while the two methods may use different
canonical specifications. Under `EQUALIZED_WORK`, the two complete payloads must be byte
identical. There is no free-form budget field in which stopping, data-access, evaluation or
checkpoint semantics can be hidden.

Wall-clock duration is optional telemetry and cannot be the scientific work budget. A
non-zero workload exit code is retained and fails closed. Removing a failed execution from
an already supplied, byte-bound v0.3 matrix fails. Complete-case deletion is declared
forbidden. Because neither an external immutable pre-execution roster nor trusted launcher
issuance exists yet, the wrapper cannot prove that a failed slot was not removed before the
self-contained plan was supplied; it never reports such prevention as established.

Semantic payload ids and roles must match across methods. Every payload outside the
mode-authorized roles is compared as exact bytes, not merely by a caller-stated label. In
the recommended mode, only `METHOD_CONFIGURATION` and `BUDGET_SPECIFICATION` may differ;
in `EQUALIZED_WORK`, only `METHOD_CONFIGURATION` may differ. Structured scientific
workloads are compared after excluding only the fields necessarily changed by the declared
mode.

## Sampling hierarchy and seed pseudoreplication

The v0.4 plan declares parent clusters separately from scientific units. A raw-byte payload
identity is derived after excluding only:

- `BUDGET_SPECIFICATION`;
- `METHOD_CONFIGURATION`;
- `SEED_ASSIGNMENT`.

That raw-byte identity must remain constant across seeds, environments and methods. Two
different declared scientific-unit ids may not reuse the same exact-byte identity. This
blocks byte-identical payload duplication, but it is not a domain-semantic fingerprint: two
SUMO networks or demand/event specifications that differ only in comments, whitespace,
ordering or another scientifically inert representation can still have different hashes.
The report therefore distinguishes successful raw-byte replay from
`domain_semantic_unit_fingerprint_replay_pass: false` and never treats byte inequality as
semantic independence. `DOMAIN_SEMANTIC_UNIT_FINGERPRINT_UNIMPLEMENTED` remains a blocker.
Seeds remain within-unit repeated computations and are never counted as scientific
replicates. Parent-cluster sampling independence is also declared but not proven, so formal
scientific inference remains unavailable.

## Descriptive estimands

Let `C(e,u,s)` and `B(e,u,s)` denote candidate and baseline metric values at compute
environment `e`, scientific unit `u` and seed `s`. The direction-normalized paired method
effect is:

```text
HIGHER_IS_BETTER: D(e,u,s) = C(e,u,s) - B(e,u,s)
LOWER_IS_BETTER:  D(e,u,s) = B(e,u,s) - C(e,u,s)
```

Positive values favour the candidate in either case. Compute-environment sensitivity of the
method effect is reported as:

```text
I(u,s) = D(target,u,s) - D(reference,u,s)
```

`I` is a descriptive paired method-by-compute-environment interaction. It is not evidence of
a real-world causal difference-in-differences effect. The wrapper reports exact binary64 hex
values and unit, seed and parent-cluster labels; it does not pool seeds as independent
replicates and does not calculate a formal inferential interval.

An equivalence margin is declared for future interval-based inference, but v0.4 does not
evaluate equivalence. `p > 0.05` is explicitly rejected as an equivalence rule.

## Native SUMO and PINN integration status

The method-pair integration contract distinguishes a standalone diagnostic implementation
from evidence integrated into this method-pair replay:

- `SUMO-SIMULATION-STEP-TRAJECTORY-v0.1` is
  `IMPLEMENTED_DIAGNOSTIC_NOT_INTEGRATED`. The plan binds the exact standalone contract at
  `configs/physics/sumo_native_result_adapter_contract_v0.1.json` and its current raw SHA-256
  `a5a6f231122d616507d92169f22ec3453270894d3c2de73ee8a595a10c9dbb49`. The wrapper replays
  those contract bytes, but native SUMO receipts are not yet carried through the paired
  v0.3 bundles;
- `PINN-OPTIMIZER-CHECKPOINT-PREDICTION-v0.1` must derive optimizer/backward/closure work
  counts, replay checkpoint and loss-component chains, and derive evaluation metrics from
  retained predictions, targets and checkpoint bytes. It remains
  `REQUIRED_NOT_IMPLEMENTED`.

The active SUMO blocker is
`NATIVE_SUMO_METHOD_PAIR_INTEGRATION_UNIMPLEMENTED`, not absence of a standalone diagnostic
adapter. Until native receipts pass through this wrapper, synthetic result bytes or generic
work counters cannot support formal SUMO/PINN claims. The v0.4 report keeps native adapter
replay false for both workloads, formal engineering QC false, formal result-sensitivity
admission false and scientific inference false.

## Expected rejection conditions

The wrapper fails closed for, among other cases:

- a missing member of any 2 × 2 four-run block;
- caller-supplied or injected v0.3 verification;
- baseline registry identity, raw implementation/dependency artifact, source-commit,
  protocol, raw calibration-output, metric-derivation-report, calibration-case roster,
  supplied calibration-score, replayed selection or selected-method drift;
- any non-method scientific-input byte drift;
- method configuration drift within either method role;
- environment or placement drift between corresponding method runs;
- malformed/free-form budget payloads, complete budget-byte drift within one method, or
  unequal complete budget specifications in `EQUALIZED_WORK`;
- duplicated raw scientific-unit payload identity or seeds treated as independent replicates;
- a drifted declared execution-roster byte commitment or an attempt to self-assert external
  roster/launcher trust;
- randomized method-order mismatch or overlapping method intervals;
- missing evidence from the supplied matrix, non-zero execution exit, undeclared budget mode
  or within-method fixed-work drift;
- `p > 0.05` used as equivalence;
- an attempt to enable scientific inference, to declare PINN implemented, or to claim that
  the standalone SUMO diagnostic adapter is already integrated into the method pair.

## Command-line replay and exit status

The CLI requires both complete v0.3 bundles, the v0.4 method-pair plan, the three baseline
selection artifacts, repeated `METHOD_ID=PATH` inputs for every comparator dependency lock
and implementation artifact, repeated `SCORE_RECORD_ID=PATH` inputs for every raw
calibration output and metric-derivation report, the standalone SUMO adapter contract and an
exclusive output path. It never overwrites an existing report. Use
`python scripts/remote/verify_result_sensitivity_method_pair_v04.py --help` for the exact
arguments.

A structurally and diagnostically valid replay exits with code `3`, because formal
result-sensitivity admission is intentionally false. Malformed or inconsistent evidence
exits with code `2`. The focused regression suite is:

```powershell
$env:PYTHONPATH='src'
D:\miniconda3\python.exe -m pytest -q `
  tests/workflows/test_result_sensitivity_method_pair_v04.py
```

The tests use two complete real-compute v0.3 raw fixtures and the production v0.3 verifier;
they do not use an injected environment-verifier callback.
