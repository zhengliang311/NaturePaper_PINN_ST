# Paired cluster inference and compute-environment sensitivity v0.1

> Internal reproducibility record. This is not manuscript or Supplementary Information
> text. Submission prose must restate the final frozen methods in professional urban
> traffic, resilience, simulation and physics-informed modelling language.

## Purpose and current status

This module makes the project's basic statistical safeguards executable before any locked
traffic result is available. It prevents three common errors: counting algorithmic seeds as
independent traffic events, discarding failed candidate runs, and interpreting a
non-significant machine difference as machine equivalence.

The implementation is `src/cascade_pinn/evaluation/paired_inference.py`; the machine-readable
method contract is `configs/governance/statistical_inference_contract_v0.1.yaml`. The code can
be dry-run on synthetic values, but it does not select scientific units, score ceilings,
minimum important effects, equivalence margins, cluster counts or the field-trial design.
Those unresolved choices keep the statistical analysis plan in draft status and prevent
confirmatory use.

## Paired effect and failed-run estimand

Candidate and comparator outputs are paired within the same road-traffic scientific unit,
algorithmic repeat and compute environment. Positive effects always favour the candidate:

```text
lower-is-better metric: D = comparator score - candidate score
higher-is-better metric: D = candidate score - comparator score
```

Every method failure remains in the registered denominator. Before locked evaluation, each
metric must receive one finite worst allowable score on its own scale. A failed candidate or
comparator is assigned that same value before the paired difference is calculated. A joint
failure therefore contributes a zero contrast, while both failure indicators remain in the
report. This is a symmetric intention-to-evaluate comparison of performance and operational
reliability; it is not a complete-case analysis. For an unbounded metric, a scientifically
defensible finite score ceiling must be established from development data and operational
harm limits before this rule can be used.

A candidate-only failure cannot favour the candidate and a comparator-only failure cannot
disfavour it. If the successful method lies exactly on the frozen failure-score boundary,
however, the one-sided failure produces a tied zero contrast rather than a strict penalty.
The failure indicator and registered denominator still retain that operational failure.
Both execution-cell and unit-level value objects retain the post-assignment candidate and
comparator scores together with their failure masks. Every failed cell must equal the frozen
failure score exactly, not merely have a contrast with the expected sign. Unit-level objects
also retain both method scores and the derived method effect in each environment for every
algorithmic repeat, then rederive method effects or target-minus-reference interactions,
collapsed unit values, per-unit failure counts and environment totals. Direct public
construction therefore cannot weaken a failure penalty, assign a positive candidate effect
to a candidate-only failure, or hide such a cell behind aggregate counts.
Retained NumPy arrays use immutable byte-backed storage, and every collapse, environment
comparison and inferential entry point reconstructs a defensive snapshot from all score,
mask, count, hierarchy, identity and reliability fields. This full revalidation prevents a
post-construction slot or generated serialization-state mutation from bypassing the evidence
relationships checked at construction.

The scientific-design record used by this primitive is canonical UTF-8 JSON with schema
`PAIRED-CLUSTER-SCIENTIFIC-DESIGN-v0.1`. It contains the ordered scientific-unit roster,
the corresponding parent traffic-event cluster and city for each unit, and the complete
algorithmic-repeat roster. These four arrays must exactly match the inferential object.
Changing traffic-event or city labels therefore cannot manufacture additional independent
clusters or degrees of freedom while retaining the original scientific-design identity.

Score-based success cannot rescue a violation of the candidate's pre-specified maximum
failure rate. Compute-environment equivalence additionally requires the comparator failure
rate to remain within its pre-specified limit in each environment. These are finite
registered-roster harm rules, not population failure-rate confidence statements; any
population reliability claim requires a separate unit-level, cluster-aware uncertainty
analysis that does not count seeds as independent observations. The implementation retains
environment-specific attempt and failure counts and exact repeat rosters. The integration
passes exact validated scientific-design, method-pair and metric-definition record bytes
through `InferenceIdentityRecords`; each `EnvironmentReliability` record separately retains
the exact compute-environment record bytes. `UnitEffects` retains those objects and exposes
only internally recomputed SHA-256 properties rather than digest constructor arguments.
These provenance-bearing value objects require exact types, and environment interaction
compares the retained compute-environment bytes directly; subclass property overrides cannot
manufacture a distinct machine identity. Upstream schema and semantic validation of the
method, metric and compute-environment records remains mandatory; the minimal
scientific-design roster binding is additionally validated inside this inference primitive.
Consequently, a different unit hierarchy, seed roster, score direction, failed score,
metric definition or machine record cannot be silently differenced.

## Algorithmic repeats and scientific units

The complete repeat roster must be identical for every scientific unit. Duplicate
unit-repeat cells, missing repeats, and within-unit changes of parent cluster or city are
rejected. If `D_irs` is the paired effect for unit `i` and algorithmic repeat `s`, the
inferential input is:

```text
D_i = arithmetic mean over the complete registered repeat roster of D_is
```

Thus the reported scientific sample size is the number of traffic events, event intervals,
or randomized corridor/area clusters. It is never the number of random seeds, simulation
time steps, road links or sensor timestamps.

## Cluster-robust paired mean

For unit effects `D_i`, `n` units and `G` independent outer clusters, the implemented point
estimand is the unit-weighted mean `D_bar`. Let:

```text
S_g = sum over units in cluster g of (D_i - D_bar)
```

The implemented intercept-only CR1 reference variance is:

```text
Var(D_bar) = [G / (G - 1)] * sum_g S_g^2 / n^2
```

Reference intervals and tests use a Student t distribution with `G - 1` degrees of freedom.
The caller must provide the pre-specified minimum number of independent clusters; the code
refuses confirmatory output when that minimum is unmet. The parent traffic-event cluster is
used when it is the outer independent level. City is used for a city-population claim. The
implementation does not pretend that two cities estimate a general city distribution: with
too few heterogeneous cities, results remain city-specific.

For superiority, the null is that the positive candidate effect is no larger than the
non-negative frozen minimum important effect. The analysis plan explicitly reserves
one-sided alpha 0.025, matching the lower endpoint of a two-sided 95% interval. Success
requires both a one-sided p-value below that alpha and the lower confidence bound strictly
above the effect threshold. A positive point estimate is insufficient. Non-inferiority and
harm questions require separately named estimands, directions and margins; a negative
superiority threshold is rejected.

CR1 relies on independent outer clusters and an adequate cluster count, and can be unreliable
with few or very unequal clusters. It is therefore a diagnostic reference, not a universal
confirmatory default. The final analysis must prospectively choose a design-appropriate
finite-cluster method such as CR2 with a justified degrees-of-freedom approximation,
restricted wild-cluster bootstrap, or design-based randomization inference. Equal-cluster
weighting and leave-one-city-out analysis remain required sensitivities where their
assumptions are appropriate. These methods have not yet been implemented in v0.1.

## Claim-specific effect and decision primitives

For F-H1, the manuscript-scale Brier effect remains `candidate - comparator`, so negative
values favour the candidate. The internal positive-direction primitive is exactly
`comparator - candidate`; therefore the manuscript upper bound being below `-MIE` is
equivalent to the internal lower bound being above `+MIE`. The
`fh1_brier_difference_superiority_test` wrapper exposes both signs and both bounds and never
silently re-labels the effect. It accepts only the exact canonical F-H1 Brier metric record:
`Brier_score`, `LOWER_IS_BETTER`, score range `[0,1]`, and failed score `1`. A generic
lower-is-better system-time metric, a negative retained score, a failed score other than one,
or an MIE outside `[0,1)` is rejected.

F-H2 is not an event-interval mean score difference. Its candidate effect is exactly one
minus the arithmetic mean candidate CRPS over equally weighted parent event clusters divided
by the arithmetic mean comparator CRPS over the same clusters. The dedicated primitive
requires one upstream-collapsed row per unique parent event cluster, assigns the same
pre-specified failed CRPS score before aggregation, and rejects a non-positive or
insufficiently separated comparator mean. Its cluster-robust delta/Student-t calculation is
only a draft diagnostic reference: ratio-Wald coverage can fail near a zero denominator, so
the denominator-separation rule and a Fieller, identification-robust, or otherwise
design-justified finite-cluster method remain TBD. The primitive neither verifies that its
arrays were correctly collapsed upstream nor establishes scientific evidence or
confirmatory authorization.

`fh2_typed_evidence_relative_crps_diagnostic` is the stricter integration path. It accepts
only canonical exact-record bytes, recomputes the scientific-design, method-pair, metric,
failure-roster and score-record identities, requires the complete registered interval by
algorithmic-repeat roster, and requires all three marginal CRPS blocks with exact rational
one-third weights. It collapses intervals and repeats within each parent event cluster, then
passes exactly one row per parent cluster to the ratio diagnostic. Under this draft adapter,
any registered component/interval/repeat failure sets that method's complete parent-cluster
score to the record-specified failed score. Public numerical parameters are validated locally
as exact built-in finite numbers before delegation, with Boolean and NumPy-Boolean aliases
rejected; identifiers must already be NFC-normalized, have no surrounding whitespace or
control characters, and use the conservative ASCII identifier alphabet. The adapter validates
internal record hashes and this software evidence boundary but
does not freeze the scientific population, failed score, denominator separation or
finite-cluster inferential method and therefore remains non-authorizing.

F-H3 uses `fh3_raw_input_structural_conjunction`, deliberately named to describe its limited
role. It checks only the supplied raw Boolean and numeric inputs: ITT benefit, every soft-harm
non-inferiority result, zero violations for all five hard-safety endpoints in both the stress
suite and target operational evaluation, and a cluster-aware target-operational one-sided
risk upper bound no larger than a prospectively frozen `p_max`. A zero-violation stress suite
is a deterministic coverage check, not an operational event-probability estimate. The iid
Bernoulli rule-of-three is not used for clustered traffic-operation exposures. The pure
function does not bind evidence records, verify an upstream freeze, establish scientific
evidence, or authorize confirmatory analysis or field control; formal integration must do so
separately.

`fh3_typed_evidence_conditional_cluster_binomial_reference` removes the caller-supplied
operational-risk number from its arithmetic path. It binds exact draft scientific-design and
method-pair records, a complete target-operational cluster roster, and one five-endpoint
hard-event vector per cluster. Every operational row must explicitly state `evaluable: true` and
`missingness_status: COMPLETE_OBSERVED`; a missing or non-evaluable endpoint vector cannot be
represented as zero. Stress scenarios are declared in a separate complete roster record, and
the event record must bind that roster's exact bytes and cover it once in order. Stress rows
have the same explicit evaluability and missingness requirements.

The ITT and soft-harm diagnostic decisions bind their respective exact source-result bytes,
each other's source-result bytes, and the same policy, scientific-design and method-pair
identities. A decision that differs from its source result, or mixing results from another
design or method pair, fails closed. These are only internal record-hash and schema checks:
the source records must explicitly say that external source provenance is unverified, and
neither `evaluable` nor `COMPLETE_OBSERVED` proves that an external observation was actually
complete. A cluster record is marked positive when any hard endpoint occurs. The adapter then
recomputes the one-sided Clopper--Pearson endpoint that would apply *conditionally* under an
iid, common-event-probability cluster-Bernoulli model. Aggregating within a cluster avoids the
iid opportunity-level rule of three for correlated signal cycles, but it does not establish
independence between clusters, a common cluster event probability, target-population sampling
or transport, or a frozen correlation structure. Consequently, the computed value is only an
arithmetic reference: it is not a target-operational population-risk upper bound and its
comparison with the recorded draft threshold is not a risk pass. The adapter rejects
self-asserted model, sampling and freeze evidence, does not verify the ITT or soft-harm source
analysis, and cannot choose the still-TBD operational exposure, dependence structure,
threshold or confirmatory cluster-aware method.

## Compute-environment interaction

For the identical unit and repeat roster in reference and target compute environments:

```text
I_i = D_target,i - D_reference,i
```

This is a paired method-by-compute-environment interaction. It describes whether the
candidate's advantage changes with the computational environment; it is not a causal effect
on urban traffic. Candidate and comparator must first be reported separately within each
environment. Results from different machines are not treated as homogeneous repetitions.

Machine robustness requires a metric-specific smallest scientifically relevant interaction
margin `delta` fixed before results. The implementation applies two one-sided tests to:

```text
H01: mean(I) <= -delta
H02: mean(I) >= +delta
```

At alpha 0.05, equivalence additionally requires the cluster-robust 90% interval to lie
strictly inside `(-delta, +delta)`. Failing to reject an ordinary zero-difference test does
not establish equivalence. A pooled secondary model may be considered only after
environment-specific reporting and must include the compute-environment indicator and
method-by-environment interaction; naive pooling is prohibited.

This TOST concerns the **average interaction**. Opposite scenario-specific shifts can cancel
in that average. Machine robustness therefore also requires a prospectively chosen upper
bound on a prospectively chosen quantile of `abs(I_i)`, reports the maximum absolute unit
interaction, and reports interactions by traffic-event stratum and city. Average TOST cannot
be narrated as configuration independence when the heterogeneity rule or a scientifically
important decision-invariance check fails.

Algorithmic repeats are still not scientific replicates, but their individual environment
interactions are retained rather than discarded. A second finite-roster guard places a
prospectively selected upper bound on a prospectively selected quantile of the absolute
repeat-level interactions and reports their maximum. This prevents `+x` and `-x` seed-level
machine shifts from cancelling inside every traffic event before the unit-level guard is
evaluated. Passing this descriptive stability rule does not turn seeds into independent
evidence.

The environment record must include the physical host identity token, processor and GPU
identity, microcode, allocated CPU set, thread controls, operating system, kernel, glibc,
SUMO/Python/compiler/numerical-library versions, GPU driver and CUDA/framework versions,
floating-point precision, deterministic-algorithm controls, resource limits and fixed
scientific-work budget.

## Multiplicity and boundaries

`holm_adjust` implements Holm step-down adjusted p-values for a prospectively defined family.
The overarching conjunctive thesis uses an intersection-union rule: every required flagship
component must succeed. Supportive metrics cannot rescue a failed primary endpoint.

This implementation does not yet provide covariate adjustment, longitudinal correlation
models, MNAR correction, competing-risk analysis, power simulation, predictive calibration,
field-trial randomization inference or network-interference estimators. In particular, the
FH3 assignment design and exposure mapping must be fixed before an ITT estimator can be
implemented. None of the positive software-test results is evidence that a traffic-control,
resilience or PINN scientific claim is true.

The generic pairing primitive covers F-H1's sign-normalized internal Brier contrast and
compute-environment interactions. F-H2 instead uses its dedicated equal-parent-cluster ratio
diagnostic. The F-H3 raw-input conjunction is not an ITT estimator: a conventional
cluster-randomized trial still requires a prospectively frozen randomization-aware ITT,
network-interference mapping, target-operational risk method, and evidence-binding
integration. The old paired primitive applies to F-H3 only if a matched-pair randomized
design is selected prospectively and the randomized pair is defined as the analysis unit.

## Statistical references

- Cameron AC, Miller DL. *A Practitioner's Guide to Cluster-Robust Inference*. Journal of
  Human Resources 50, 317-372 (2015). https://doi.org/10.3368/jhr.50.2.317
- MacKinnon JG, Webb MD. *The wild bootstrap for few (treated) clusters*. The Econometrics
  Journal 21, 114-135 (2018). https://doi.org/10.1111/ectj.12107
- Schuirmann DJ. *A comparison of the two one-sided tests procedure and the power approach
  for assessing the equivalence of average bioavailability*. Journal of Pharmacokinetics and
  Biopharmaceutics 15, 657-680 (1987). https://doi.org/10.1007/BF01068419

## Focused verification

```powershell
$env:PYTHONPATH='src'
D:\miniconda3\python.exe -m pytest -q `
  tests/evaluation/test_paired_inference.py `
  tests/governance/test_statistical_inference_contract.py
```
