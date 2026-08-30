# F-H1 issue-time probability-to-endpoint score bridge v0.1

> Internal reproducibility and audit record only. This file is not manuscript or
> Supplementary Information text, does not state a publishable result, and does not
> authorize scientific or confirmatory use. Any eventual submission must restate only
> the externally frozen scientific method in professional urban road-traffic,
> traffic-signal-control resilience, simulation and physics-informed modelling language.

## Scope and status

The implementation audited here is
`src/cascade_pinn/evaluation/fh1_score_bridge.py`, with executable tests in
`tests/evaluation/test_fh1_score_bridge.py`. It joins the admitted F-H1 issue-time
landmark risk set to later movement-spillback endpoint adjudication and to paired
candidate/comparator probabilities. The output is a non-authorizing,
failure-penalized Brier diagnostic. It is not a statistical inference result and cannot
establish a scientific claim by itself.

All seven artifact schemas currently use v0.1:

- frozen algorithmic-repeat roster;
- F-H1 Brier score design;
- valid or failed probability result;
- admitted-event follow-up endpoint binding;
- paired issue-time probability record;
- exact score-bridge manifest; and
- parent-event-cluster Brier diagnostic.

The common artifact purpose is
`VERIFIER_ONLY_NON_AUTHORIZING_DIAGNOSTIC`.

## Chronology boundary: prediction first, outcome later

The bridge deliberately separates two artifacts that exist at different times.

1. `FH1PairedProbabilityRecord` is an issue-time artifact. Its
   `prediction_issued_at` must equal the validated landmark `issue_at`. It binds the
   admitted event, parent event cluster, city mapping, issue-time snapshot, landmark
   policy, road-traffic movement graph, sealed event origin, evidence-family registry,
   endpoint-parameter definition, repeat roster, score design and the two method-result
   receipts. It does **not** contain a follow-up endpoint assessment, endpoint state,
   endpoint evidence, endpoint-binding digest or outcome.
2. `FH1AdmittedEndpointBinding` is a follow-up artifact. It binds the same admitted
   landmark and common information-regime definition to the recomputed spillback
   assessment, follow-up evidence and explicit `YES`, `NO` or `UNKNOWN` endpoint state.

Changing a later endpoint from `YES` to `NO` or `UNKNOWN` therefore cannot change the
canonical bytes of an already issued probability record. Prediction and follow-up rows
are joined only when the score-bridge manifest is assembled. The join must agree exactly
on event, parent event cluster, city, issue time, landmark record, issue-time snapshot,
landmark policy, movement graph, origin, registry, endpoint parameters and the derived
information-regime digest.

This separation prevents endpoint hindsight from entering the issue-time probability
artifact. A digest match is not treated as evidence that a prediction truly existed at
issue time; external timestamp authenticity and prediction provenance remain unresolved
authority conditions.

## Full upstream re-evaluation

The validation boundary accepts complete typed inputs, not digest strings alone.

- Every landmark record is regenerated from its screened event, issue-time snapshot,
  policy and applicable eligibility, cascade and prospective-rules assessments. The
  landmark manifest is then revalidated against the exact screened-event roster and
  exact record tuple.
- One shared `LandmarkValidationInput` object is required throughout a manifest build.
  Nested endpoint and probability inputs cannot substitute a separately valid bespoke
  master. The validated master is indexed once for the manifest path.
- Every admitted endpoint binding is regenerated from the complete landmark, spillback
  assessment, road-traffic movement graph, event origin, registry, endpoint parameters
  and evidence. This invokes the upstream spillback-assessment validator.
- Every paired probability record is regenerated against the already validated shared
  master and its complete issue-time inputs. The optimized manifest path does not replay
  the follow-up endpoint, or the entire landmark master, once per event-repeat cell.
- `validate_score_bridge_manifest` rebuilds the complete manifest and requires
  byte-for-byte canonical equality. `validate_cluster_brier_diagnostic` rebuilds both
  the manifest-dependent score calculation and diagnostic and also requires byte-for-byte
  equality.

Factory-only immutable artifact types, exact built-in scalar checks, canonical UTF-8
JSON, lowercase SHA-256 identities and canonical binary64 hexadecimal probabilities make
tampering visible. These software checks do not replace external source authentication.

## Exact admitted-event by repeat accounting

Let `A` be the set of events whose validated landmark disposition is exactly
`ADMITTED`, and let `R` be the immutable repeat roster. The bridge enforces:

```text
endpoint keys   = A
prediction keys = A x R
```

There must be exactly one endpoint binding per admitted event and exactly one paired
candidate/comparator probability record per admitted-event/repeat cell. Extra, missing
and duplicate cells fail closed. Repeat identifiers are unique and canonical; the city
mapping must exactly cover the admitted parent-event-cluster set; endpoint parameters
must be common across all admitted events; candidate and comparator method identifiers
must be distinct; and result receipts cannot be reused across method/cell records.

Endpoint-state and method-status counts are recomputed from the rows and must close to
their registered denominators. An empty admitted roster remains auditable in a manifest
but cannot be scored.

## `UNKNOWN` is retained and blocks primary point scoring

Every admitted endpoint remains in the endpoint denominator. `UNKNOWN` is not missing
data, is not converted to `NO`, and cannot be removed by a complete-case filter. If even
one admitted endpoint is `UNKNOWN`, the manifest records that condition and
`materialize_cluster_brier_diagnostic` rejects the entire score materialization. The
score bridge itself does not implement partial identification or bounds for an
`UNKNOWN` roster. A separate non-authorizing artifact implemented in
`fh1_unknown_bounds.py` can retain that same complete roster and report sharp
finite-roster binary-outcome bounds without creating a point estimate or bypassing this
primary-materializer block; see
`docs/reproducibility/fh1_unknown_endpoint_bounds_v0.1.md`.

The strict global block is the implemented v0.1 software rule. Its relationship to the
final analysis plan and project governance rule is not yet externally harmonized and is
therefore explicitly retained as a non-authorizing limitation.

## Failure-penalized Brier loss and aggregation

For a valid probability `p` and a binary follow-up endpoint `y`, the cell loss is

```text
(p - y)^2
```

Probabilities are stored as canonical finite binary64 hexadecimal values in `[0, 1]`.
A method execution recorded as `FAILED` has no probability and receives the
pre-specified maximum loss `1`. Accordingly, the diagnostic label is
`FAILURE_PENALIZED_BRIER_LOSS`, not an unqualified proper-score comparison. Candidate,
comparator, candidate-only, comparator-only and joint failure counts remain explicit.
A joint failure assigns one to both methods and hence contributes a zero method
difference while still increasing both failure counts.

The deterministic descriptive aggregation order is:

```text
repeat -> admitted event -> parent event cluster
```

- Repeats are equally averaged within each event.
- Events are equally averaged within each parent event cluster.
- The primary city-specific row equally averages its parent event clusters.

`candidate - comparator` is reported, so a negative difference indicates candidate
benefit, a positive difference indicates harm, and zero indicates a tie. The bridge also
emits two distinct cross-roster descriptions:

- an equal-parent-event-cluster mean over all parent event clusters; and
- a provisional equal-city mean of the city-specific, parent-cluster-equal values.

These quantities generally differ when cities contain unequal numbers of parent event
clusters. The diagnostic reports benefit, harm and tie city counts and sets
`opposite_nonzero_city_directions_present` when at least one city benefits and another is
harmed. City-specific rows are primary; neither pooled description may override a city
direction reversal. The cross-city pooling rule remains `NOT_FROZEN`, cross-city
inference is unauthorized, and no standard error, confidence interval, hypothesis test
or p-value is created.

The repeat estimand is currently labelled `RANDOM_ALGORITHMIC_REPEATS`; the bridge scores
the mean of repeat-wise Brier losses. It does not score the Brier loss of an ensemble-mean
probability. The repeat interpretation and roster still require prospective external
freeze.

## Authority flags and unresolved external bindings

Every artifact carries the same exact authority map, and **all values must remain
`false`** in v0.1:

```text
confirmatory_use_authorized
city_mapping_external_binding_verified
endpoint_adjudication_externally_verified
episode_collapse_rule_confirmatory_freeze_verified
formal_score_established
method_pair_confirmatory_freeze_verified
parent_event_cluster_assignment_verified
prediction_provenance_externally_verified
prediction_time_external_authenticity_verified
repeat_estimand_semantics_confirmatory_freeze_verified
repeat_roster_confirmatory_freeze_verified
research_authorized
research_use_authorized
screened_master_roster_external_completeness_verified
scientific_claim_established
uncertainty_inference_authorized
```

The persistent reason-code roster additionally keeps the following limitations visible:

- external completeness/freeze of the screened master roster and landmark risk set;
- external provenance/authenticity of issue-time predictions and their common
  information regime;
- external provenance/adjudication of endpoint evidence;
- freeze of endpoint parameters, episode-collapse rules, parent-event-cluster assignment
  and city mapping;
- confirmatory freeze of the method pair, failed-score rule, repeat estimand and repeat
  roster;
- prospective freeze and harmonization of the project-wide `UNKNOWN` strategy (the
  separate finite-roster bounds artifact remains non-authorizing);
- freeze of the cross-city pooling rule; and
- implementation and authorization of uncertainty inference, research use and
  confirmatory scientific claims.

Passing every local validator therefore proves only internal structural and arithmetic
consistency for the supplied objects. It does not prove roster completeness, chronology,
source truth, independence of parent event clusters, generalizability across cities or
publication readiness.

## Compute-environment stratification

Different CPU, GPU, library, compiler, simulator and numerical-kernel configurations can
change stochastic trajectories, floating-point accumulation and method failure rates. The
canonical binary64 representation detects representational drift but does not establish
cross-machine equivalence.

The v0.1 score-bridge schema does not carry a compute-environment identity. Consequently,
it cannot itself prevent rows from different machines being mixed before construction.
The audit rule is therefore:

1. preserve compute environment as an external locked stratum with its own machine and
   software identity evidence;
2. build and validate the complete F-H1 roster within that stratum;
3. do not concatenate, average or otherwise pool manifests or diagnostics across machine
   strata; and
4. admit a cross-machine comparison only through the separate, method-pair-aware
   sensitivity and machine-binding controls.

Machine allocation records, scheduler claims and source provenance that have not been
externally attested cannot be upgraded by this score bridge. The relevant companion audit
records include `compute_environment_and_cross_machine_sensitivity_v0.1.md`,
`result_sensitivity_method_pair_v0.4.1.md` and
`t2_machine_binding_admission_v0.4.md`.

## Non-streaming scale limit

The current implementation materializes endpoint rows, prediction rows, grouped score
records and canonical JSON bytes in memory. Its conservative bridge-local bounds are:

```text
MAX_REPEATS                               = 10,000
MAX_LANDMARK_MASTER_EVENTS                = 25,000
MAX_ADMITTED_EVENTS                       = 25,000
MAX_PAIRED_RECORDS                        = 25,000
MAX_SCORE_BRIDGE_MANIFEST_CANONICAL_BYTES = 64 MiB
```

The bridge checks the master-roster type and length before full landmark regeneration.
It enforces `|A| * |R| <= MAX_PAIRED_RECORDS` before constructing prediction coverage,
rejects an oversized canonical manifest before JSON parsing, and verifies the sorted
event-by-repeat Cartesian roster in one linear pass rather than materializing expected and
observed Cartesian sets. A single receipt-identity set is retained because global receipt
reuse must still be rejected.

These constants are rejection caps, not a claim that a near-cap roster is suitable on
every host. Runtime and memory remain at least linear in the admitted-event by repeat
table, with bounded additional work during sorting, canonicalization and deterministic
regeneration. Large real rosters require measured capacity planning and, if needed, a
separately reviewed streaming or sharded design that preserves global exact-set,
receipt-uniqueness, denominator and canonical-order checks. Independently scored shards
must not be naively averaged or treated as equivalent to the current global aggregation.

## Minimal construction and validation API

The intended high-level order is:

```python
roster = build_frozen_algorithmic_repeat_roster(...)
design = build_fh1_score_design(..., repeat_roster=roster)

candidate = issue_valid_probability(...)       # or record_failed_probability(...)
comparator = issue_valid_probability(...)      # or record_failed_probability(...)
prediction = issue_paired_probability_record(...)
validate_paired_probability_record(
    prediction,
    landmark_validation=landmark_context,
    landmark_input=landmark_row,
    graph=graph,
    origin=origin,
    registry=registry,
    parameters=parameters,
    score_design=design,
    repeat_roster=roster,
    repeat_id=repeat_id,
    prediction_issued_at=issue_at,
    candidate_result=candidate,
    comparator_result=comparator,
)

endpoint = bind_admitted_endpoint(...)
validate_admitted_endpoint_binding(
    endpoint,
    landmark_input=landmark_row,
    assessment=assessment,
    graph=graph,
    origin=origin,
    registry=registry,
    parameters=parameters,
    evidence=evidence,
)

manifest = build_score_bridge_manifest(
    landmark_context,
    design,
    roster,
    endpoint_inputs,
    paired_probability_inputs,
)
validate_score_bridge_manifest(
    manifest,
    landmark_input=landmark_context,
    score_design=design,
    repeat_roster=roster,
    endpoint_inputs=endpoint_inputs,
    paired_probability_inputs=paired_probability_inputs,
)

diagnostic = materialize_cluster_brier_diagnostic(
    manifest,
    landmark_input=landmark_context,
    score_design=design,
    repeat_roster=roster,
    endpoint_inputs=endpoint_inputs,
    paired_probability_inputs=paired_probability_inputs,
)
validate_cluster_brier_diagnostic(
    diagnostic,
    score_bridge_manifest=manifest,
    landmark_input=landmark_context,
    score_design=design,
    repeat_roster=roster,
    endpoint_inputs=endpoint_inputs,
    paired_probability_inputs=paired_probability_inputs,
)
```

Callers must construct `LandmarkValidationInput`, `EndpointValidationInput` and
`PairedProbabilityValidationInput` with complete upstream typed objects. Direct artifact
construction, digest-only substitution and mutable list rosters are intentionally refused.

## Reproduction commands

Run from the repository root in the configured development environment:

```powershell
python -m ruff check src/cascade_pinn/evaluation/fh1_score_bridge.py tests/evaluation/test_fh1_score_bridge.py
python -m ruff format --check src/cascade_pinn/evaluation/fh1_score_bridge.py tests/evaluation/test_fh1_score_bridge.py
python -m py_compile src/cascade_pinn/evaluation/fh1_score_bridge.py
python -m pytest -q tests/evaluation/test_fh1_score_bridge.py
python -m pytest -q tests/evaluation/test_spillback_endpoint.py tests/evaluation/test_fh1_landmark_risk_set.py tests/evaluation/test_fh1_score_bridge.py
```

The focused suite must cover chronology separation, master-context substitution,
deterministic upstream replay, exact Cartesian coverage, duplicate/missing/extra cells,
receipt reuse, endpoint/prediction join drift, `UNKNOWN` blocking, failed-score accounting,
aggregation order, unequal city cluster counts, opposite city directions, diagnostic
tampering and factory/serialization mutation attempts. Repository-wide regression and
tracked-file checksum verification remain required before a milestone commit.

## Audit disposition

The v0.1 bridge is suitable as a fail-closed software boundary for developing and checking
F-H1 inputs. It is deliberately unsuitable as evidence of a completed traffic-resilience
study until the external roster, chronology, provenance, scientific-design, machine,
cross-city and inference limitations above are independently closed and recorded.
