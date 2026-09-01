# F-H1 production-hierarchy six-effect-grid Monte Carlo design v0.1

> **STATUS: INTERNAL DESIGN CANDIDATE — NON-AUTHORIZING — NOT YET IMPLEMENTED**
>
> This is an internal reproducibility and statistical-method record. It is not
> manuscript or Supplementary Information text, reports no study result, selects no
> confirmatory method, freezes no minimum important effect, failure-rate limit, sample
> size or missing-endpoint strategy, and authorizes no F-H1 scientific or publication
> claim. The production-path implementation and remote operating-characteristic runs
> described below have not been completed. Current execution remains blocked by the
> cost of constructing and replaying the complete production evidence hierarchy for
> every Monte Carlo replicate and effect cell.

## Purpose and strict evidence boundary

This design specifies the next smallest scientifically meaningful synthetic experiment
for the F-H1 prospective urban-road-traffic cascade-prognosis score. It is intended to
measure conditional operating characteristics of the implemented production scoring
and finite-parent-cluster inference path under one explicit reference data-generating
process (DGP). It replaces neither the required broad stress grid nor external evidence
for the real traffic-event roster, endpoint adjudication, prediction chronology,
method authenticity, parent-event-cluster independence or city representativeness.

The manuscript-facing effect is candidate minus comparator Brier score, where negative
values favour the candidate. This record uses the implementation-facing effect

```text
E = comparator Brier score - candidate Brier score,
```

where positive values favour the candidate. The final production estimand is the equal
mean of one failure-penalized Brier contrast per parent traffic-event cluster after
algorithmic repeats have been averaged within events and events have been averaged
within their parent clusters. Events, repeats, attempts, random seeds, Monte Carlo
replicates and machines never increase the scientific sample size.

Every artifact and summary created under v0.1 must retain all authority flags as false
and identify its role as conditional synthetic operating-characteristic evidence only.
Observed or locked F-H1 outcomes may not be used to choose the DGP, effect cells,
calibration parameters, inference method or requested replicate count.

## Mandatory public production path

Every requested Monte Carlo replicate and every effect cell that contains no `UNKNOWN`
endpoint must pass through this public five-stage path:

```text
issue_valid_probability / record_failed_probability
  -> issue_sealed_paired_prediction_records_v02
  -> build_score_bridge_manifest_v02
  -> materialize_parent_cluster_brier_v02
  -> evaluate_fh1_parent_cluster_inference_candidates_v01
```

The implementation must not import or call `_candidate_method_payload`, duplicate the
Brier-score calculation, create a local cluster aggregator, or substitute a separate
one-event production fixture for a six-cell simulation result. The
`FH1ParentClusterBrierEvidenceV02.cluster_rows` emitted by the fourth stage are the only
scientific score rows consumed by the fifth stage and by the operating-characteristic
summarizer.

Immutable landmark, endpoint, road-graph and parent-cluster dependencies may be reused
across the six cells of one matched replicate. Every cell must nevertheless issue its
own prediction results and sealed prediction records and must build its own score
manifest, parent-cluster Brier evidence and inference artifact. Each cell-specific
source record must bind the effect role, target effect, fixed calibration parameter and
common-random-number identity. All validation and deterministic replay required by the
public factories remain in force.

## Six prospectively named effect roles

Let `m` be a positive candidate minimum important Brier-score reduction and let all
increments below be fixed before the main simulation. The matched effect grid is:

| Effect role | Final production-scale target |
| --- | ---: |
| `BOUNDARY_NULL` | `E = m` |
| `NEAR_INTERIOR_NULL` | `E = m - d_null` |
| `ZERO_EFFECT` | `E = 0` |
| `CANDIDATE_HARM` | `E = -d_harm` |
| `SMALLEST_RELEVANT_ALTERNATIVE` | `E = m + d_alt1` |
| `STRONGER_ALTERNATIVE` | `E = m + d_alt2` |

The constraints are `d_null > 0`, `d_harm > 0`, `d_alt1 > 0` and
`d_alt2 > d_alt1`. A target outside the attainable DGP range is a configuration error;
it may not be clipped, replaced by the nearest attainable value or silently relabelled.

For software development and workload estimation only, one non-authorizing example is

```text
m = 0.05
targets = [0.05, 0.04, 0.00, -0.025, 0.075, 0.10]
```

These numbers are not scientifically frozen. The repository still records the F-H1
minimum important effect and candidate failure-rate limit as unresolved. No simulation
using the example numbers may be presented as prospective confirmation, final sample-
size justification or method selection.

## Reference scientific roster

The first reference slice contains exactly 12 mutually independent parent traffic-event
clusters. Three city labels are retained for descriptive accounting only, with four
parent clusters per city. City labels do not create a shared random effect and do not
support city-population inference.

The fixed within-cluster event-count vector is

```text
[1, 2, 3, 4, 1, 2, 3, 4, 1, 2, 3, 4],
```

giving 30 events. Every admitted event has exactly three registered algorithmic repeats,
giving 90 paired prediction attempts per effect cell. The scientific sample size is
exactly 12 parent traffic-event clusters. The unequal event counts exercise the required
repeat-within-event and event-within-parent-cluster reductions without giving larger
clusters greater cross-cluster weight.

A cluster-specific latent traffic-event severity component may induce dependence among
events within the same parent cluster. No stochastic city component, replicate-wide
mean centring, roster-wide forecast offset or other shared random quantity may induce
dependence between parent clusters in the reference slice. A later city-dependence
stress design must be separately labelled as dependence misspecification or use an
appropriate city-level or hierarchical inferential target.

## Domain-separated randomness and common random numbers

Every Monte Carlo replicate has a recorded root identity. Parent cluster `g` receives a
separately domain-separated random stream derived from the replicate identity, cluster
identity and a fixed generator/version label. Event, repeat, endpoint, forecast-noise,
failure-category and future missingness streams are further domain separated below the
cluster stream. Stream construction must satisfy all of the following:

- removing or reordering another parent cluster does not change retained-cluster bytes;
- changing worker count, task partition, process scheduling or effect-cell order does
  not change any generated value or final summary;
- different Monte Carlo replicates have disjoint recorded stream identities;
- calibration streams, if sampling is ever used, are disjoint from all main-run streams;
- no process-global draw order determines scientific values; and
- duplicate stream identities are rejected rather than reused.

Within one matched replicate, the six effect cells use common random numbers. They share
the exact endpoint realization, attempt-level failure category, parent-cluster and event
latent variables, comparator forecast, base candidate innovation and, where sampled WCR
is used, the bootstrap-weight stream. Only the pre-main-run fixed candidate forecast
parameter differs by effect role. This pairing improves precision when comparing method
operating characteristics; it does not create six independent scientific datasets.

Each event endpoint is generated once and is shared by both prediction methods and all
three repeats. Generating separate outcomes by repeat, method or effect cell is forbidden.

## Candidate and comparator forecast DGP

One admissible reference construction generates an event risk `pi` from a fixed latent-
logit hierarchy and then generates a comparator probability `p_R`. The candidate family
can be parameterized by a fixed movement toward or away from the event risk, for example

```text
p_C(theta) = p_R + theta * (pi - p_R),
```

with any additional candidate innovation fixed prospectively and included in deterministic
calibration. Positive `theta` generally moves the candidate forecast toward the latent
event risk and negative `theta` moves it away. This is a synthetic generator definition,
not a claim that the real candidate observes `pi`.

Probability support must be guaranteed by the selected parameter domain. Post hoc clipping
that conceals an unattainable effect target is forbidden. The comparator and candidate
predictions should remain strongly correlated because they predict the same binary urban-
traffic endpoint; the DGP must still retain skewness, heterogeneous risk and non-degenerate
parent-cluster influence.

## Attempt-level mutually exclusive failures

Each event-by-repeat paired attempt draws exactly one categorical state:

```text
NONE
CANDIDATE_ONLY
COMPARATOR_ONLY
JOINT
```

The categories are exhaustive and mutually exclusive. They are drawn once per attempt
and reused across all six effect cells through common random numbers. A failed arm is
materialized only with `record_failed_probability`; a valid arm is materialized only with
`issue_valid_probability`. All result receipts remain unique even when their underlying
random category is shared across cells.

The common registered failed-prediction Brier loss of one is applied before repeat,
event and parent-cluster aggregation. A joint failure gives both methods loss one and
therefore zero paired contrast while incrementing both failure totals. Candidate failure
eligibility is calculated as

```text
(candidate-only attempt count + joint-failure attempt count)
/ all paired attempts.
```

An equal-parent-cluster failure proxy is forbidden. Development-only example category
probabilities may be asymmetric, such as candidate-only `0.015`, comparator-only `0.010`
and joint `0.005`, but these values and any reliability threshold remain unfrozen.

## Pre-main-run deterministic calibration

Each effect cell's candidate parameter must be fixed before the main Monte Carlo run.
The preferred calibration uses deterministic numerical integration over the prospective
DGP plus bounded root finding, rather than solving an offset from a realized main-run
roster.

For binary endpoint risk `pi`, define the conditional expected valid-prediction Brier loss

```text
BR(p, pi) = (p - pi)^2 + pi * (1 - pi).
```

For fixed mutually exclusive failure probabilities, the attempt-level expected
improvement included in calibration is

```text
q_none            * (BR_R - BR_C)
+ q_candidate_only * (BR_R - 1)
+ q_comparator_only* (1 - BR_C)
+ q_joint          * 0.
```

The root target must follow the final production aggregation exactly: equal repeats
within event, equal events within parent cluster and equal parent clusters across the
12-cluster design. If cluster strata have different risk or failure parameters, each of
the 12 fixed cluster-design types receives equal outer weight irrespective of event count.

The calibration record must be completed and sealed before main-run generation and bind
the DGP, quadrature rule, parameter bracket, solver, convergence criteria and all six
target effects. The minimum numerical acceptance requirements are:

- absolute difference between 24th- and 32nd-order quadrature target evaluations below
  `1e-7` for every effect cell;
- absolute root residual below `1e-8` for every effect cell;
- a unique accepted root inside the predeclared parameter bracket;
- no use of main-run outcomes, main-run parent-cluster identities or main-run random
  streams; and
- no replicate-specific, roster-specific or post-result recalibration.

Failure to bracket or converge is a blocked design cell, not permission to change the
target or tune on main-run results. A large independent calibration sample is an allowable
future sensitivity only if it is generated and fixed before the main run; deterministic
integration remains preferred for this reference slice.

## `UNKNOWN=0` reference boundary and future blocking semantics

The reference slice sets endpoint `UNKNOWN` probability exactly to zero. Every requested
replicate must therefore contain 30 binary endpoints and zero `UNKNOWN` endpoints. Any
`UNKNOWN` in this slice is a generation or production-validation failure.

Future missing-endpoint stress slices may assign a positive `UNKNOWN` probability through
a separately fixed MCAR, MAR, reporting-outage or MNAR mechanism. Because the current
production Brier materializer rejects a manifest containing any admitted `UNKNOWN`
endpoint, one `UNKNOWN` anywhere in a matched replicate blocks all six effect cells in
that replicate. The required state is `BLOCKED_UNKNOWN`; the implementation must not:

- delete the unknown event or use complete cases;
- treat `UNKNOWN` as endpoint `NO` or as a prediction failure;
- generate a replacement endpoint or rerun the replicate;
- send the known-event subset to finite-cluster inference; or
- choose a different missingness rule after observing method results.

The finite-roster unknown-endpoint bounds module may be run as a separately labelled
descriptive sensitivity artifact. Those bounds are not confidence intervals and cannot
be passed to the current CR1 or WCR candidate interface.

## Replicate accounting and immutable denominators

Every pre-requested replicate remains in the operating-characteristic denominator with
exactly one terminal state. At minimum, summaries must distinguish:

```text
REQUESTED
EVALUABLE
BLOCKED_UNKNOWN
NOT_EVALUABLE_MINIMUM_PARENT_CLUSTER_COUNT
NOT_EVALUABLE_ZERO_VARIANCE_OR_BOUNDARY_NONINFORMATION
PRODUCTION_STRUCTURAL_VALIDATION_FAILURE
NUMERICAL_FAILURE
PROCESS_OR_INFRASTRUCTURE_FAILURE
```

Failed or non-evaluable replicates may not be replaced. Reports must present both the
requested-denominator workflow rate and the conditional rate among evaluable replicates,
together with every blocked and failure count. The `UNKNOWN=0` reference slice is
acceptable for operating-characteristic interpretation only when `BLOCKED_UNKNOWN`,
production structural failures, numerical failures and process failures are all zero or
are otherwise explicitly shown to invalidate the requested slice.

The inference-only rejection decision must be separated from the reliability-gated
workflow decision. For CR1, ungated rejection requires the artifact's one-sided p-value
to be below alpha and its lower bound to be strictly above `m`; workflow pass additionally
requires candidate attempt-level reliability eligibility. For WCR, ungated rejection is
the strict p-value decision; workflow pass additionally requires reliability eligibility.

## CR1 and WCR operating-characteristic outputs

For CR1/t, every effect cell must report:

- requested, evaluable, blocked and failure counts;
- empirical ungated rejection and reliability-gated workflow-pass probabilities;
- exact-binomial Monte Carlo uncertainty intervals for both probabilities;
- coverage of the 97.5% one-sided lower confidence bound at alpha `0.025`;
- coverage of the corresponding derived two-sided 95% interval;
- interval width, zero-variance frequency and non-finite-statistic frequency; and
- parent-cluster influence concentration and any predeclared effective-information
  diagnostic.

The two-sided CR1 interval may be deterministically reconstructed only from the public
artifact's estimate, standard error, degrees of freedom and recorded critical value. It
must be labelled as a derived CR1 diagnostic and checked against the public one-sided
lower bound. A separate local estimator is not allowed.

For the restricted wild-cluster bootstrap, every effect cell must report:

- WCR-C ungated rejection and reliability-gated workflow-pass probabilities;
- exact support size or sampled draw count, p-value resolution and Monte Carlo correction;
- non-evaluable and all-restricted-scores-zero frequencies; and
- paired CR1/WCR agreement and both discordance directions under the shared DGP draws.

In the current one-equal-row-per-parent-cluster, pure-intercept model, WCR-S is exactly
WCR-C. This equality must be validated for every artifact and may not be counted as two
independent robustness results. The current public WCR output explicitly contains no
confidence bound and no test inversion. Consequently this experiment can estimate WCR
rejection and power but **cannot estimate or claim WCR confidence-bound coverage**.
WCR coverage requires prior implementation and validation of inversion of the same
null-imposed test.

All Monte Carlo proportions must carry prospectively fixed exact-binomial uncertainty
intervals. Paired CR1/WCR comparisons should additionally retain the matched discordance
table. Monte Carlo precision criteria are computational criteria, not scientific sample-
size criteria.

## Execution schedule and scale

The initial reference configuration is:

```text
independent parent traffic-event clusters = 12
admitted events = 30
algorithmic repeats per event = 3
paired attempts per cell = 90
effect cells per matched replicate = 6
one-sided alpha = 0.025
exact Rademacher enumeration cap = 12 clusters
WCR reference support = 2^12 sign vectors
UNKNOWN probability = 0
```

Execution proceeds in three prospectively distinguished stages:

1. **250 matched replicates per six-cell grid.** Software integration, clean-process
   runtime, peak-memory, artifact-size and deterministic-partition benchmark only. This
   stage is not scientific operating-characteristic evidence.
2. **10,000 matched replicates per effect cell.** First interpretable screening slice,
   giving 60,000 complete production-path cell evaluations when no replicate is blocked.
3. **At least 50,000 replicates for each critical cell.** At minimum this includes the
   boundary null, near-interior null and smallest relevant alternative. At boundary
   rejection probability approximately `0.025`, 50,000 replicates give an approximate
   99% Monte Carlo half-width near `0.0018`; the exact interval remains authoritative.

Stage sizes, seed ranges, stopping points and any extension rule must be fixed before a
stage begins. Intermediate favourable results cannot determine whether to continue,
which cells to retain or which method to report. A screening run does not replace the
critical-cell precision requirement.

The current design is not ready for these scientific runs because the production path
performs extensive typed artifact construction and deterministic dependency replay for
every cell. Before stage 1, the implementation requires a public-API-only vertical slice
and a clean-process server benchmark. Performance work may share immutable validated
dependencies inside one bounded call stack, but may not bypass public validation, add a
persistent scientific cache, weaken replay or substitute locally aggregated scores.

## Compute-environment separation

One operating-characteristic campaign must run within one recorded machine and software
stratum. Parallel workers on that machine may process disjoint preassigned replicate IDs.
Results from different CPU, GPU, operating-system, compiler, numerical-library or Python
strata must remain separate sensitivity campaigns.

Cross-machine pooling of replicate counts, WCR draws, rejection numerators, coverage
numerators or Monte Carlo denominators is forbidden. Machine count is not scientific
replication. If the same fixed campaign is reproduced on another machine, the report must
show environment-specific summaries, artifact identities and decision agreement without
averaging them into one operating characteristic.

## Minimum implementation and acceptance tests

Before any remote scientific load, the following tests are required:

1. A static/import test proves that the six-cell runner uses only the five public stages
   listed above and imports no private score or inference kernel.
2. A hand-calculated production differential fixture contains at least three events in
   two unequal-size parent clusters, three repeats, asymmetric valid probabilities and
   all four mutually exclusive failure categories. Public parent-cluster Brier rows must
   equal the independent hand calculation within the frozen binary64 tolerance.
3. Call-spy tests prove that each evaluable cell reaches sealed issuance, manifest build,
   Brier materialization and public inference evaluation; a separate one-event fixture is
   not sufficient.
4. The evidence cluster rows are the summarizer's only score input. A monkeypatched or
   altered local aggregation path must be impossible or rejected.
5. Parent-cluster removal and permutation tests prove random-stream domain separation;
   retained-cluster bytes remain unchanged.
6. Worker-count, chunk-order and effect-cell-order tests produce byte-identical outputs
   for fixed identities.
7. The six cells have identical endpoint and attempt-failure masks, while their sealed
   result receipts remain unique.
8. A test rejects any shared stochastic city effect, roster-wide centring or main-roster
   offset calibration in the reference DGP.
9. Calibration tests verify 24th/32nd-order agreement below `1e-7`, root residual below
   `1e-8`, unique bracketing and complete calibration/main stream separation.
10. Failure-count tests prove candidate failures equal candidate-only plus joint failures
    and use all paired attempts as the denominator.
11. `UNKNOWN=0` tests require complete evaluability; one injected `UNKNOWN` blocks the
    entire matched replicate without invoking Brier materialization or inference.
12. CR1 summaries reproduce the artifact lower bound and the derived two-sided interval;
    WCR summaries reject any request for confidence-bound coverage.
13. Every artifact verifies `CR2 == CR1` and `WCR-S == WCR-C` under the current model and
    refuses to label those identities as independent robustness results.
14. Requested/evaluable/blocked/numerical/process denominators survive serialization,
    merge and deterministic replay; failed replicate IDs cannot be replaced.
15. Single-worker and multi-worker clean-process reruns have identical canonical summaries
    and no duplicate seed, receipt or replicate identities.
16. Environment tests reject cross-machine result pooling and retain separate campaign
    summaries.
17. All authority fields remain false, no claim or method-selection status changes, and
    the result labels remain synthetic and non-authorizing.

Ruff, focused unit tests, production-path regressions, clean-process replay, tracked-file
checksum verification and a sensitive-information scan are required before any milestone
commit. Passing software tests establishes implementation consistency only; it does not
validate the reference DGP or authorize a scientific claim.

## What the completed reference slice could support

Conditional on the exact synthetic DGP and successful public-path replay, the reference
slice could support statements that:

- the complete F-H1 production scoring hierarchy is executable at the tested scale;
- algorithmic repeats and unequal event counts are collapsed without inflating the 12
  independent parent-cluster sample size;
- attempt-level asymmetric failures and the registered loss-one penalty reach the final
  equal-parent-cluster estimand and reliability rule;
- CR1 boundary rejection, one- and two-sided coverage and power have the reported
  conditional operating characteristics under independent parent clusters;
- WCR-C has the reported conditional rejection and power, support resolution and
  evaluability under the same DGP; and
- matched CR1/WCR disagreement has been measured using common random numbers.

These statements remain conditional software-and-method evidence. They do not establish
that the DGP describes the real study population.

## What the reference slice cannot support

The reference slice cannot establish or authorize:

- real parent traffic-event cluster independence or absence of city-wide dependence;
- a city-population, road-network-population or other external generalization;
- external completeness of event ascertainment or correctness of the road-location
  crosswalk and spillback endpoint;
- prediction chronology, outcome blinding, method authenticity or real compute-environment
  semantics;
- a frozen minimum important effect, candidate failure limit, minimum cluster count,
  missing-endpoint rule or final sample size;
- error control under shared city effects, training overlap, MNAR missingness, different
  cluster counts, influential distributions or any untested stress cell;
- WCR confidence-bound coverage or a WCR interval-based confirmatory decision;
- selection of CR1, CR2, WCR-C or WCR-S as the confirmatory method;
- the F-H1 scientific claim, completion of the wider study, Nature-level evidentiary
  sufficiency or publication readiness.

The required successor is a prospectively enumerated stress grid spanning plausible
cluster counts, city dependence, event imbalance, forecast distributions, failure rates,
influence concentration and missing-endpoint mechanisms, together with external study
evidence and an independently reviewed selection rule.

## Submission-narrative exclusion

This record is an internal reproducibility document. Internal development language such
as version labels, eligibility stages, locks, fingerprints, gates, pipelines, approvals,
certificates, audit records and execution-control states must not enter the manuscript or
Supplementary Information. Submission text, if eventually warranted by completed
evidence, must use professional terminology from urban road-network traffic-signal
control, traffic-system resilience, urban traffic simulation, extreme-event resilience,
physics-informed neural networks and statistical prediction evaluation.

No development-only numerical choice, internal acceptance state, artifact identity,
software benchmark or non-authorizing synthetic result may be presented as a prospectively
fixed scientific method or empirical finding.

## Current disposition

The design is scientifically suitable as the next production-path reference experiment
after its public-API-only implementation and performance benchmark are completed. It is
not yet executable at evidentiary scale because production artifact construction and full
dependency replay remain a material performance bottleneck. The persistent status is

```text
DESIGN_ONLY_NON_AUTHORIZING_IMPLEMENTATION_AND_PERFORMANCE_BLOCKED
```
