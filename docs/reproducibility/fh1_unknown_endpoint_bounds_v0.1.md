# F-H1 `UNKNOWN` endpoint finite-roster bounds v0.1

> Internal reproducibility and audit record only. This file is not manuscript or
> Supplementary Information text, does not state a publishable result, and does not
> authorize scientific, research or confirmatory use. Any eventual submission must
> describe only the prospectively frozen scientific method in professional urban
> road-traffic, traffic-signal-control resilience, simulation and physics-informed
> modelling language.

## Scope and status

The implementation audited here is
`src/cascade_pinn/evaluation/fh1_unknown_bounds.py`, with executable tests in
`tests/evaluation/test_fh1_unknown_bounds.py`. It consumes a fully revalidated
`FH1ScoreBridgeManifest` and the same complete typed landmark, score-design,
algorithmic-repeat, endpoint and paired-probability inputs used to build that manifest.
It emits a factory-issued, immutable
`FH1UnknownEndpointBounds` artifact under schema
`FH1-UNKNOWN-ENDPOINT-BOUNDS-v0.1`.

The artifact purpose is
`VERIFIER_ONLY_NON_AUTHORIZING_PARTIAL_IDENTIFICATION`. It supplies sharp
no-assumption bounds for the finite registered admitted-event roster when one or more
follow-up endpoints are recorded as `UNKNOWN`. The bounds are descriptive constraints
on a fixed roster. They are not a confidence interval, a missing-data imputation, a
population estimand, an uncertainty analysis or evidence for a scientific claim.

## Contrast-first event calculation

Let `e` index an admitted road-traffic event, `r` index the frozen algorithmic repeats,
`m` be either the candidate or comparator method, and `y` be a binary follow-up
spillback endpoint in `{0, 1}`, where `0` is `NO` and `1` is `YES`. For a valid issued
probability `p_mer`, the registered cell loss is binary Brier loss. A registered failed
method execution carries no probability and receives the pre-specified maximum loss:

```text
loss_mer(y) = (p_mer - y)^2    when the result is VALID
loss_mer(y) = 1                when the result is FAILED
```

The implementation forms the candidate-minus-comparator contrast in each repeat and
then averages that contrast within the event:

```text
d_er(y) = loss_candidate,e,r(y) - loss_comparator,e,r(y)
d_e(y)  = mean over r of d_er(y)
```

This contrast-first order is part of the registered arithmetic. It is not permissible
to average probabilities before scoring, to compute separate endpoint assignments for
the two methods, or to choose a different endpoint state in each repeat.

For an observed binary endpoint, the event interval collapses:

```text
endpoint NO:  [L_e, U_e] = [d_e(0), d_e(0)]
endpoint YES: [L_e, U_e] = [d_e(1), d_e(1)]
```

For an `UNKNOWN` endpoint:

```text
L_e = min(d_e(0), d_e(1))
U_e = max(d_e(0), d_e(1))
```

The event row records both counterfactual binary contrasts, the lower and upper
attaining endpoint states, the interval width and the direction classification. The
one endpoint of event `e` is shared across every repeat and across both methods. Taking
repeat-specific extrema would generally produce a wider interval and is not the
implemented estimand.

## Sharpness and its exact assumptions

The interval is sharp only for the following finite-roster problem:

- the complete registered admitted-event roster, issued predictions, failure statuses,
  repeat roster, parent-event-cluster assignments, city mapping and aggregation weights
  are held fixed;
- every endpoint has binary support `{NO, YES}`;
- each `UNKNOWN` event may independently take either binary endpoint state;
- the same event state applies jointly to both methods and all repeats;
- there is no endpoint-rate restriction and no constraint linking outcomes across
  different `UNKNOWN` events; and
- every subsequent aggregation is a fixed nonnegative linear mean.

Under those assumptions, assigning each `UNKNOWN` event its recorded lower-attaining
state simultaneously attains the aggregate lower bound; assigning each its
upper-attaining state simultaneously attains the aggregate upper bound. Thus there is
no hidden relaxation between event and aggregate intervals. Sharpness does not extend
to a superpopulation, an incomplete roster, a different missing-outcome model, or a
setting with shared prevalence, dependence, monotonicity or other cross-event
constraints. Such assumptions would require a separately frozen and validated method.

## Denominators and deterministic aggregation

`UNKNOWN` events remain in every event, endpoint, parent-cluster, city and paired-attempt
denominator. They are neither treated as `NO`, treated as a method failure, dropped, nor
complete-case filtered. Bounds are aggregated in this fixed order:

```text
repeat contrast -> admitted event bounds -> parent event cluster bounds -> city bounds
```

- Repeats are equally averaged within an admitted event.
- Events are equally averaged within their parent event cluster.
- Parent event clusters are equally averaged within each city.
- The global descriptive interval equally averages all parent event clusters.
- A separate provisional cross-city interval equally averages the city-specific,
  parent-cluster-equal intervals.

The global equal-parent-cluster and provisional equal-city descriptions can differ when
cities contain unequal numbers of parent event clusters. City-specific rows remain
primary. The artifact counts cities showing benefit for every binary assignment, harm
for every assignment, exact ties or an indeterminate direction, and flags simultaneous
strict benefit and strict harm across cities. No pooled description may override a city
direction reversal, and the cross-city pooling rule is not frozen.

## Failure-penalized interpretation

The reported quantity is explicitly
`FAILURE_PENALIZED_BRIER_LOSS_DIFFERENCE_BOUNDS`. Candidate, comparator,
candidate-only, comparator-only and joint failure counts are retained at the event
level and summed into parent-cluster, city and summary rows. Failure loss `1` is applied
before either binary endpoint contrast is calculated. A joint failure gives loss `1`
to both methods and hence a zero contrast for that cell, while still incrementing both
method failure counts and the joint-failure count.

Because the contrast is `candidate - comparator`, a negative interval lying strictly
below the numerical neutral band indicates candidate benefit for every allowed binary
assignment; a positive interval lying strictly above the band indicates harm for every
assignment. The fixed absolute neutral-band tolerance is
`0x1.0000000000000p-46` (`2^-46`). The exact direction rules are:

```text
[0, 0] exactly                              -> EXACT_TIE
upper < -2^-46                              -> BENEFIT_FOR_ALL_BINARY_ASSIGNMENTS
lower >  2^-46                              -> HARM_FOR_ALL_BINARY_ASSIGNMENTS
otherwise                                  -> DIRECTION_INDETERMINATE_WITH_NUMERICAL_NEUTRAL_BAND
```

The band is a deterministic numerical classification rule, not a scientific effect-size
threshold, equivalence margin or hypothesis test.

## Separation from the primary point diagnostic

This module does not weaken or bypass the score bridge's strict primary rule.
`materialize_cluster_brier_diagnostic` still rejects the entire point diagnostic when
any admitted endpoint is `UNKNOWN`. The separate bounds materializer revalidates the
same complete manifest and retains all `UNKNOWN` rows, but emits only the lower/upper
partial-identification artifact. It does not create a preferred point within the
interval or authorize the bounds as the final missing-endpoint strategy. Prospective
external freeze of that scientific strategy remains unresolved.

When every admitted endpoint is binary, every bounds interval must collapse. In that
case the implementation also materializes the legacy point diagnostic and checks the
collapsed candidate-minus-comparator values at parent-cluster, city, global
equal-parent-cluster and provisional equal-city levels. Contrast-first reduction and
legacy separate-component reduction need not have byte-identical floating-point
representations. Compatibility therefore means numerical equivalence within the fixed
absolute tolerance `2^-46`, with zero relative tolerance; componentwise byte identity
is explicitly **not** guaranteed. The compatibility record includes the legacy
diagnostic digest and the maximum observed absolute discrepancy. This check is marked
not applicable whenever an `UNKNOWN` endpoint is present.

## Authority and inference boundary

All authority flags are exactly `false` in v0.1:

```text
confirmatory_use_authorized
cross_city_inference_authorized
endpoint_adjudication_externally_verified
finite_population_generalization_authorized
formal_missing_outcome_strategy_frozen
formal_score_established
parent_event_cluster_assignment_verified
research_authorized
research_use_authorized
sampling_uncertainty_inference_authorized
scientific_claim_established
screened_master_roster_external_completeness_verified
```

The inference payload contains no standard error, confidence interval, hypothesis test,
p-value or population generalization. Bounds are not confidence intervals. Passing the
validator establishes only deterministic structural and arithmetic consistency for the
supplied finite roster. It does not establish external roster completeness, endpoint
truth, parent-cluster independence, city representativeness, prediction chronology,
generalizability or publication readiness.

## Compute-environment stratification

The bounds schema does not carry a compute-environment identity. CPU, GPU, compiler,
library, simulator and numerical-kernel differences can affect issued probabilities,
failure statuses and floating-point trajectories before this artifact is built. Machine
environment must therefore remain an external locked stratum:

1. build and validate the complete score bridge and bounds artifact within one recorded
   machine/software stratum;
2. do not concatenate, average or otherwise pool event rows, bounds artifacts or
   summaries across machine strata; and
3. admit any cross-machine comparison only through the separate method-pair-aware
   machine-binding and sensitivity controls.

Canonical binary64 text and deterministic replay make representational drift visible;
they do not prove cross-machine equivalence.

## Fail-closed caps and replay

The bounds implementation is non-streaming and enforces these local rejection caps:

```text
MAX_EVENTS          = 25,000
MAX_PAIRED_RECORDS  = 25,000
MAX_CANONICAL_BYTES = 64 MiB
```

The complete score-bridge validator is called before bounds construction, so its exact
admitted-event-by-repeat coverage, upstream replay, receipt-uniqueness and scale caps
also remain in force. Zero admitted events can be retained in a score-bridge manifest
but cannot be bounded. The bounds artifact uses exact schemas, canonical UTF-8 JSON,
canonical finite binary64 hexadecimal values, lowercase SHA-256 identities,
factory-only construction and immutability. Oversized canonical bytes are rejected
before acceptance.

`validate_unknown_endpoint_bounds` first validates the supplied artifact, replays the
complete score bridge and every typed upstream input, deterministically regenerates the
bounds, and requires byte-for-byte equality with the regenerated canonical artifact.
The lightweight artifact properties perform structural and arithmetic self-checks but
cannot independently authenticate an upstream legacy-diagnostic digest; callers must
complete this full replay before consuming the compatibility record.
This replay is an internal integrity check, not external source authentication.

## Minimal construction and validation API

```python
bounds = materialize_unknown_endpoint_bounds(
    manifest,
    landmark_input=landmark_context,
    score_design=design,
    repeat_roster=roster,
    endpoint_inputs=endpoint_inputs,
    paired_probability_inputs=paired_probability_inputs,
)

validate_unknown_endpoint_bounds(
    bounds,
    score_bridge_manifest=manifest,
    landmark_input=landmark_context,
    score_design=design,
    repeat_roster=roster,
    endpoint_inputs=endpoint_inputs,
    paired_probability_inputs=paired_probability_inputs,
)
```

Callers must pass the same complete typed inputs used by the validated score bridge.
Digest-only substitution, direct artifact construction, mutable replacement rows and
partial-roster scoring are intentionally refused.

## Reproduction commands and required tests

Run from the repository root in the configured development environment:

```powershell
python -m ruff check src/cascade_pinn/evaluation/fh1_unknown_bounds.py tests/evaluation/test_fh1_unknown_bounds.py
python -m ruff format --check src/cascade_pinn/evaluation/fh1_unknown_bounds.py tests/evaluation/test_fh1_unknown_bounds.py
python -m py_compile src/cascade_pinn/evaluation/fh1_unknown_bounds.py
python -m pytest -q tests/evaluation/test_fh1_unknown_bounds.py
python -m pytest -q tests/evaluation/test_fh1_score_bridge.py tests/evaluation/test_fh1_unknown_bounds.py
```

The focused suite must cover the two endpoint counterfactuals, a counterexample that
distinguishes one shared event outcome from illegal repeat-wise extrema, retention of
`UNKNOWN` denominators, continued rejection by the primary point materializer,
all-binary collapse and `2^-46` legacy compatibility, equal-event and equal-parent-
cluster weighting, unequal global and provisional equal-city summaries, direction
classification and city reversals, valid/failed method combinations, exact-set replay,
permutation determinism, zero-admission refusal, input and artifact tampering,
non-canonical numeric values, immutable/factory-only construction, all-false authority
and empty inference fields. Repository-wide regression and tracked-file checksum
verification remain required before a milestone commit.

## Audit disposition

The v0.1 artifact is suitable for fail-closed software development of finite-roster
`UNKNOWN`-endpoint sensitivity bounds. It is deliberately unsuitable as evidence of a
completed urban traffic-signal-control resilience study until the missing-endpoint
strategy, source completeness, prediction chronology, endpoint adjudication,
parent-cluster and city bindings, compute environment, uncertainty method and research
authority are prospectively and independently closed.
