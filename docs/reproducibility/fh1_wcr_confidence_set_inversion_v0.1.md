# F-H1 WCR confidence-set inversion design v0.1

> **STATUS: UNIMPLEMENTED DESIGN — NON-AUTHORIZING — INTERNAL REPRODUCIBILITY RECORD**
>
> This document specifies a candidate numerical and statistical design. No confidence-
> set inversion described here has been implemented, verified or validated. This record
> does not select a confirmatory method, authorize a scientific conclusion, establish
> interval coverage, change any study decision, or supply manuscript or Supplementary
> Information text.

## Purpose and scope

The current F-H1 finite-parent-cluster interface evaluates a null-imposed, studentized,
one-sided restricted wild-cluster bootstrap using one equally weighted, failure-
penalized Brier-score contrast per parent traffic-event cluster. It intentionally reports
no wild-bootstrap confidence bound because inversion of the implemented test has not yet
been constructed.

This record specifies what a future inversion must do to remain exactly aligned with the
current WCR-C test. It covers:

- the parameter and family of null hypotheses to be inverted;
- the exact-enumeration and sampled-Rademacher semantics;
- the absence of a justified global monotonicity assumption;
- construction of the complete, potentially disconnected acceptance set;
- numerical treatment of ties, all-zero restricted scores and zero variances;
- the limited role of Monte Carlo and Clopper--Pearson uncertainty summaries;
- conditions under which a coverage indicator is defined in a method-validation study;
- the exact WCR-S identity in the present fully restricted pure-intercept model;
- a proposed public interface, artifact schema and deterministic replay boundary; and
- the minimum executable tests required before implementation can be reviewed.

The design applies only to the current one-row-per-parent-event-cluster, equal-weight,
pure-intercept analysis. A future model with unequal scientific weights, nuisance
covariates, strata, fixed effects or a different outer clustering level requires a new
derivation.

## Effect, parameter and inverted hypotheses

For parent traffic-event cluster \(g=1,\ldots,G\), define

```text
C_g = candidate Brier score
R_g = comparator Brier score
E_g = R_g - C_g
Delta_g = C_g - R_g = -E_g.
```

Positive \(E_g\) favours the candidate forecasting method. The population parameter for
the proposed inversion is the equal-parent-cluster mean improvement
\(\mu_E=\mathbb{E}(E_g)\), under whatever prospective sampling population is eventually
defined. Because a difference between two Brier scores lies in `[-1, 1]`, the closed
parameter domain is

```text
Theta = [-1, 1].
```

For every candidate boundary \(\theta\in\Theta\), the inverted test is

```text
H0(theta): mu_E <= theta
H1(theta): mu_E >  theta.
```

If \(m>0\) is the prospectively specified minimum important Brier-score reduction, the
registered boundary test is the member of this family with \(\theta=m\). In the
manuscript-facing direction \(\mu_\Delta=-\mu_E\), a lower bound \(L_E\) corresponds to
the upper bound

```text
U_Delta = -L_E.
```

No city-population interpretation follows from this parameter notation alone. Such an
interpretation requires a prospective sampling frame and scientifically credible
independence at the chosen outer clustering level.

## The test that must be inverted

For each tested value \(\theta\), form the raw restricted scores

```text
z_g(theta) = E_g - theta.
```

The existing whole-vector numerical boundary rule must be recomputed at every
\(\theta\):

```text
scale(theta) = max(1, |theta|, max_g |E_g|)
tol(theta)   = 64 * eps_binary64 * scale(theta)

if every |z_g(theta)| <= tol(theta):
    replace the entire restricted-score vector by exact zeros
else:
    retain every raw binary64 z_g(theta) without row-wise snapping.
```

The observed statistic is

```text
z_bar(theta) = sum_g z_g(theta) / G
SE_obs(theta)^2
    = sum_g [z_g(theta) - z_bar(theta)]^2 / [G (G - 1)]
T_obs(theta) = z_bar(theta) / SE_obs(theta).
```

Outside the whole-vector zero case, subtracting a common \(\theta\) leaves the observed
centered values and observed standard error unchanged. The implementation must still use
the same numerical statistic kernel for observed and bootstrap statistics rather than a
separate algebraic shortcut.

For a Rademacher vector \(v=(v_1,\ldots,v_G)\), with every
\(v_g\in\{-1,+1\}\), define

```text
q_g(theta; v) = v_g z_g(theta)
q_bar(theta; v) = sum_g q_g(theta; v) / G
SE_v(theta)^2
    = sum_g [q_g(theta; v) - q_bar(theta; v)]^2 / [G (G - 1)]
T_v(theta) = q_bar(theta; v) / SE_v(theta).
```

The right-tail event remains inclusive:

```text
T_v(theta) >= T_obs(theta).
```

When a denominator is zero, the current extended-statistic convention is mandatory:
positive numerator gives positive infinity, negative numerator gives negative infinity,
and zero numerator gives zero. No sign vector, zero score, tie or repeated statistic may
be removed or deduplicated.

The candidate failure-rate criterion is external to this test family. It may gate a
final study decision, but it must not change a p-value, an acceptance set or a confidence
bound.

## Exact enumeration and sampled-Rademacher modes

### Exact enumeration

When \(G\) does not exceed the prospectively fixed enumeration limit, all \(2^G\) sign
vectors are retained. With

```text
K(theta) = count_v[T_v(theta) >= T_obs(theta)],
```

the p-value is

```text
p_exact(theta) = K(theta) / 2^G.
```

No extra-one correction is applied. The test rejects only when
`p_exact(theta) < alpha`; equality to `alpha` is acceptance. Exact enumeration means
that the selected Rademacher reference distribution has been evaluated completely. It
does not make the observational forecasting comparison a Fisher randomization test and
does not itself establish finite-sample size or coverage.

### Sampled Rademacher signs

Above the enumeration limit, the inversion must use the existing recorded PCG64 raw-
uint64 least-significant-bit mapping, draw count \(B\), seed and deterministic chunk
semantics. The same ordered set of sampled sign vectors must be used for every tested
\(\theta\). Re-seeding at each numerical query would turn a deterministic inversion into
stochastic root noise and is forbidden.

With sampled exceedance count \(K_B(\theta)\), the reported p-value remains

```text
p_MC(theta) = [1 + K_B(theta)] / (B + 1).
```

The strict rejection rule is `p_MC(theta) < alpha`. If the already required grid
alignment makes \(A=\alpha(B+1)\) an integer, then

```text
reject  <=> K_B(theta) <= A - 2
accept  <=> K_B(theta) >= A - 1.
```

Thus the first grid value equal to `alpha` is accepted. Sign samples from different
seeds or independent executions must not be pooled into one inversion artifact.

The sampled inversion is the inversion of the fixed-\(B\), fixed-seed corrected Monte
Carlo procedure. It is not numerically identical to full Rademacher enumeration and must
remain explicitly labelled as sampled.

## Why a single monotone root is not justified

The observed numerator is linear in \(\theta\), and the observed standard error is
constant outside the whole-vector numerical zero band. For a fixed sign vector, however,
the bootstrap numerator is linear in \(\theta\) while the squared bootstrap standard
error is quadratic in \(\theta\). Consequently, an indicator

```text
I[T_v(theta) >= T_obs(theta)]
```

can change at more than one value of \(\theta\). The sum of these indicators, and hence
the discrete p-value function, has no currently proved global monotonicity property.

It is therefore invalid to apply one bisection, Newton or Brent solve on `[-1, 1]` while
assuming that every value below one crossing rejects and every value above it accepts.
A coarse grid is also insufficient because it can miss a narrow acceptance island, an
isolated accepted equality point or a variance-zero discontinuity.

The future implementation must first construct the complete acceptance set

```text
C_E = {theta in [-1, 1] : H0(theta) is not rejected}.
```

The set may contain multiple intervals or isolated points. Its topology is part of the
scientific-method diagnostic and must not be silently replaced by a connected interval.

## Complete confidence set and scalar lower hull

For an evaluable test, define rejection strictly by `p(theta) < alpha`. Values with
`p(theta) >= alpha` enter \(C_E\). A value at which all numerically normalized restricted
scores are zero is non-informative, cannot reject and is conservatively included in
\(C_E\).

After every connected component and isolated point has been identified, define the
scalar lower hull

```text
L_E = inf C_E.
```

The reported one-sided interval is the conservative hull `[L_E, 1]`, which contains the
complete inverted set. If \(C_E\) is disconnected, `p(m) < alpha` need not imply
`L_E > m`. A future diagnostic boundary decision that uses the confidence result must
therefore require all of the following separately:

1. the candidate reliability condition is satisfied;
2. the direct test at \(m\) has `p(m) < alpha`; and
3. the certified lower-bound bracket lies strictly above \(m\).

Any disagreement is retained as a non-consonance diagnostic and fails closed. Equality
of either the p-value or lower bound to its decision boundary does not pass.

If the acceptance set is unexpectedly empty, the implementation must return an explicit
`EMPTY_ACCEPTANCE_SET` failure with no scalar bound. It must not serialize positive
infinity or a value outside the Brier-difference parameter domain.

## Required numerical construction

The inversion should exploit the finite collection of statistic changes without
assuming monotonicity.

For a non-degenerate observed vector and fixed sign vector, write the bootstrap mean as
a linear function of \(\theta\) and the bootstrap variance as a quadratic function.
After denominators and signs have been handled, equality of the observed and bootstrap
statistics has a polynomial candidate equation of degree no greater than four. Squaring
this equality can introduce false roots and therefore supplies candidate locations only.

The deterministic construction must:

1. start from the closed domain endpoints `-1` and `1`;
2. add every transition of the whole-vector 64-epsilon zero policy;
3. add every real bootstrap variance-zero location;
4. isolate every real candidate root of `T_v(theta) = T_obs(theta)` for every enumerated
   or sampled sign vector;
5. reject squared-equation roots that fail the unsquared sign and extended-statistic
   comparison;
6. merge only roots whose certified intervals prove that they represent the same
   location;
7. evaluate the direct common statistic kernel on every open interval and at every
   isolated boundary point; and
8. merge accepted cells while preserving endpoint closedness and singleton components.

Naive binary64 polynomial roots are not sufficient evidence of completeness. Root
isolation must return certified brackets, use deterministic tolerances and iteration
limits, and fail closed if overlapping brackets cannot be resolved. The lower confidence
bound must therefore be represented by a bracket `[L_lo, L_hi]`, not by an unsupported
claim of exact real arithmetic.

For a strict conclusion `L_E > m`, `L_lo > m` is required. If `L_hi <= m`, the bound does
not pass. If the bracket overlaps \(m\), the decision is numerically unresolved and must
not pass.

Exact Rademacher enumeration can be described as an exact reference-distribution count,
but its confidence-set endpoints remain numerically bracketed roots.

## Degenerate and boundary cases

The following cases require explicit, prospectively fixed outcomes.

### Insufficient parent-cluster count

If `G < minimum_parent_clusters`, the entire inversion is not evaluable. The confidence
set and lower bound are null, and no coverage indicator is computed.

### Zero observed empirical variance

Zero CR1 variance does not automatically make the WCR inversion unavailable. If the
restricted score vector is nonzero, the extended observed and bootstrap statistics
retain their probability mass and WCR is evaluated. For a constant observed improvement
\(E_g=c\), values below, at and above \(c\) must be treated through the same statistic
rules rather than through a CR1 shortcut.

### All restricted scores numerically zero

At any \(\theta\) for which the whole-vector numerical rule maps every restricted score
to zero, WCR is non-informative and cannot reject. That value is included conservatively
in the acceptance set and is labelled `NONINFORMATIVE_ACCEPTANCE`, rather than assigned
a fabricated p-value.

### Zero bootstrap variance

Every sign vector remains in the denominator even when its transformed scores have zero
variance. Positive infinity, negative infinity and zero are compared by the inclusive
tail rule. Removing these vectors changes the reference probability and is forbidden.

### Discrete p-values and equality

Every exact or corrected Monte Carlo p-value lies on a finite grid. A p-value exactly
equal to `alpha` is accepted. An accepted isolated equality point can determine
\(\inf C_E\), so root points cannot be classified only from adjacent open intervals.

## Monte Carlo error and Clopper--Pearson limits

For sampled WCR, the current equal-tail Clopper--Pearson interval is an interval for the
unadjusted exceedance probability represented by \(K_B/B\). It is not an interval for
the corrected reported p-value `(K_B + 1)/(B + 1)`.

At one prospectively fixed \(\theta\), a pointwise interval can be interpreted as:

```text
upper_CP < alpha  -> exceedance probability is stably on the rejection side
lower_CP >= alpha -> exceedance probability is stably on the acceptance side
otherwise         -> Monte Carlo side classification is unstable.
```

Boundary counts `K_B=0` and `K_B=B` must retain valid, non-degenerate one-sided
uncertainty on the open side; neither may be replaced by a zero-width normal interval.

A pointwise Clopper--Pearson interval does not certify the complete inverted confidence
set. The locations used to form a lower endpoint are selected from the same sampled sign
stream, and the inversion can inspect many cells. Reusing an unadjusted pointwise 95%
interval at those adaptive locations does not provide simultaneous 95% control over the
whole p-value function.

Accordingly, the first implementation must report

```text
simultaneous_inversion_monte_carlo_stability_certified = false
```

unless a separate prospectively fixed procedure supplies simultaneous control. A future
such procedure could use an independent validation sign stream, a finite query family
fixed independently of that stream and an explicit familywise adjustment. Repeating the
complete inversion under independent seeds can be a useful sensitivity analysis, but it
does not retroactively turn pointwise Clopper--Pearson intervals into simultaneous
coverage.

The direct test at the prospectively fixed margin \(m\) may continue to report its
pointwise Clopper--Pearson interval and stable/unstable classification. If that interval
crosses `alpha`, the sampled-WCR decision at \(m\) is numerically unstable and must be
blocked, even when the reliability criterion independently prevents a positive study
decision.

Monte Carlo uncertainty is distinct from scientific sampling uncertainty. Neither an
increased \(B\) nor a narrow Clopper--Pearson interval establishes validity of WCR for
the target traffic-event-cluster population.

## Coverage definition and limits

Let \(\mu_E^{(s)}\) be the known generating mean in method-validation scenario \(s\). A
one-sided coverage indicator may be computed only when:

- the requested parent-cluster count is met;
- the complete inversion finishes without unresolved roots, non-finite serialization or
  an empty acceptance-set failure;
- the lower-bound bracket gives a deterministic conservative value under the frozen
  numerical rule; and
- the scenario's target mean uses the same equal-parent-cluster estimand as the
  inversion.

For an exact-enumeration replicate, the diagnostic coverage indicator is

```text
I[L_E <= mu_E^(s)].
```

For a sampled-WCR replicate, the fixed seed coordinate and \(B\) are part of the method
randomness. Coverage of that sampled procedure must be evaluated across complete data-
generation replicates using the prospectively assigned bootstrap-seed coordinates. A
single favourable seed, pooled sign draws or repeated inversion of one dataset cannot be
treated as independent scientific replication.

Every study cell must report requested, evaluable, blocked and numerical-failure counts.
Blocked inversions, unresolved endpoint outcomes and numerical failures must not be
discarded through complete-case coverage calculation. Any conditional coverage rate
must state its exact denominator and be accompanied by the blocked fraction.

The usual test-inversion argument is conditional on a valid level-\(\alpha\) family:
if the test has size no greater than \(\alpha\) at every true \(\mu_E\), then

```text
P[mu_E in C_E] >= 1 - alpha
and therefore
P[L_E <= mu_E] >= 1 - alpha.
```

The current observational WCR candidate has not yet established that premise. Scientific
coverage requires prospective verification of the sampling frame, independent outer
clusters, the weak-mean-null approximation, failure and missing-outcome mechanisms, and
design-specific boundary performance. Exact sign enumeration and numerical root
certification address computation, not those scientific assumptions.

## WCR-S is an identity alias, not a second inversion

In the present model the sole intercept is fixed at \(\theta\) under every restricted
null. There are no free restricted nuisance parameters; the restricted design matrix is
empty and its residual-maker is the identity. Therefore every WCR-S transformed
restricted score equals the WCR-C restricted score for every parent cluster and every
\(\theta\).

WCR-S and WCR-C consequently have the same sign vectors, bootstrap statistics, p-value
function, complete acceptance set and confidence lower hull. A future artifact must
compute the inversion once and expose WCR-S only as an exact identity alias referencing
the WCR-C result. It must not consume a second random stream, repeat enumeration, repeat
root isolation or present agreement as independent robustness evidence.

This identity must be re-derived if a non-degenerate restricted nuisance design is ever
introduced.

## Proposed public API

A future implementation should expose a public factory such as

```python
invert_fh1_parent_cluster_wcr_c_confidence_set_v01(
    evidence,
    *,
    minimum_brier_reduction,
    alpha,
    minimum_parent_clusters,
    maximum_candidate_failure_rate,
    exact_rademacher_max_clusters,
    monte_carlo_draws,
    monte_carlo_seed,
    analysis_plan_record_raw,
    inference_source_record_raw,
    inference_compute_environment_record_raw,
    parameter_domain_lower=-1.0,
    parameter_domain_upper=1.0,
    root_absolute_tolerance,
    root_maximum_iterations,
) -> FH1WCRCOneSidedConfidenceSetV01
```

The factory should first replay the complete existing finite-cluster inference boundary
from the same source evidence and inputs. It must use a shared public or reviewed
internal statistic kernel; it must not promote the private candidate-method payload into
an unsupported scientific API. A separate validator must regenerate the confidence-set
artifact from all exact inputs and compare canonical bytes and digest.

The public API must not provide a second WCR-S inversion function while the exact identity
holds.

## Proposed artifact content

The immutable canonical artifact should contain at least the following groups.

### Identity and authority

- source finite-cluster artifact and score-evidence digests;
- analysis-plan, inference-source and inference-environment record digests;
- algorithm and schema identity;
- persistent false flags for confirmatory inference, publication claims, scientific
  coverage and automatic method selection; and
- an explicit `UNIMPLEMENTED` status until executable code and independent validation
  exist.

### Estimand and test family

- `E = comparator Brier - candidate Brier` and the sign-reversed manuscript direction;
- `H0(theta): mu_E <= theta` and `H1(theta): mu_E > theta`;
- equal parent-cluster weighting;
- the closed domain `[-1, 1]`;
- alpha, confidence level and strict-rejection semantics; and
- the registered minimum important reduction \(m\).

### Bootstrap computation

- exact or sampled execution mode;
- parent-cluster count and exact support size, or \(B\), seed and corrected-p rule;
- Rademacher distribution, raw-bit stream mapping and deterministic chunk schedule;
- inclusive-tail and extended-statistic semantics;
- the whole-vector numerical-zero rule; and
- an explicit prohibition on sign-draw pooling.

### Confidence-set topology and numerical certification

- every accepted component with lower and upper endpoint brackets and endpoint-closed
  flags;
- isolated accepted points;
- component count, disconnected-set flag and empty-set flag;
- certified lower-hull bracket for \(L_E\);
- the sign-reversed manuscript upper-bound bracket;
- root-isolation algorithm, tolerance, iteration cap, unresolved-root count and
  certification state; and
- the action taken at all-zero and variance-zero points.

### Registered-margin decision diagnostics

- p-value, exceedance count and direct strict rejection at \(m\);
- whether the certified lower bracket is strictly above \(m\);
- direct-test/bound consonance;
- reliability eligibility reported separately; and
- a final diagnostic pass that is false if any required condition is unresolved.

### Monte Carlo uncertainty

- pointwise Clopper--Pearson interval at the registered \(m\), its confidence level and
  exact target \(K_B/B\);
- pointwise stable-reject, stable-accept or unstable state;
- positive boundary uncertainty at `K_B=0` and `K_B=B`; and
- `simultaneous_inversion_monte_carlo_stability_certified`, false unless supported by a
  separate registered simultaneous procedure.

### WCR-S identity

- an alias to the WCR-C confidence-set result;
- `algebraically_identical_to_wcr_c = true`;
- `transformed_restricted_scores_equal_classical_restricted_scores = true`; and
- a statement that no second computation or random stream was used.

## Algorithm pseudocode

```text
validate every exact input and replay the existing parent-cluster score evidence
rebuild the existing finite-cluster candidate artifact from the same inputs
extract one equal-weight E_g value per parent traffic-event cluster

if G < minimum_parent_clusters:
    return NOT_EVALUABLE_MINIMUM_PARENT_CLUSTER_COUNT_UNMET with no bound

freeze the exact full sign support or one sampled ordered sign stream
initialize breakpoints with -1 and +1

for every theta-transition of the whole-vector numerical-zero rule:
    add a certified transition bracket

for every frozen sign vector v:
    derive its linear bootstrap numerator and quadratic variance
    isolate all real variance-zero points in [-1, 1]
    isolate all real candidate roots of T_v(theta) = T_obs(theta)
    reject algebraic candidates that fail the direct unsquared extended-statistic check
    add every certified breakpoint bracket

resolve and order all breakpoint brackets; fail closed on unresolved overlap

for every open cell between consecutive breakpoints:
    evaluate the common observed/bootstrap statistic kernel at a certified interior point
    count inclusive exceedances
    compute exact K/2^G or corrected (K+1)/(B+1)
    accept the complete cell iff p >= alpha

for every breakpoint and isolated numerical-zero point:
    evaluate the direct common kernel at the point
    retain inclusive equality and extended-statistic probability mass
    accept iff p >= alpha, or include as non-informative when all scores normalize to zero

merge adjacent accepted cells without losing endpoint closedness or singleton points
if the acceptance set is empty:
    return EMPTY_ACCEPTANCE_SET with no scalar bound

set L_E = infimum of the complete accepted set and retain its certified bracket
set U_Delta = -L_E with reversed endpoint bracket
evaluate the registered theta=m member directly
evaluate reliability separately
require certified L_E > m, direct p(m) < alpha and reliability for a diagnostic pass

attach pointwise Monte Carlo diagnostics without claiming simultaneous inversion stability
attach WCR-S as an identity alias to the single WCR-C result
serialize canonical bytes, digest and false authority flags
```

## Minimum executable acceptance tests

Implementation review requires, at minimum:

1. **Direct-kernel equivalence:** at independently selected \(\theta\) values, inversion
   p-values exactly equal an independent full enumeration using the current inclusive
   statistic definition.
2. **Non-monotone fixture:** a fixed gold vector yields more than one acceptance
   component or an isolated accepted point and proves that a single monotone solve would
   return the wrong set.
3. **Constant-vector boundary:** for constant \(E_g=c\), `G=6` and `alpha=0.025`, the
   all-zero point at \(c\) is included and the expected discrete behaviour below and
   above \(c\) is preserved.
4. **Insufficient exact resolution:** an all-favourable `G=5` fixture at
   `alpha=0.025` cannot reject because the exact support floor is `1/32`.
5. **Strict alpha equality:** a p-value exactly equal to alpha is accepted; the next
   lower attainable grid value rejects.
6. **Zero-score multiplicity:** repeated zero restricted scores retain every sign-
   vector probability mass.
7. **Infinite statistics:** positive infinity, negative infinity and zero from bootstrap
   variance-zero patterns match a hand-computed inclusive count.
8. **Numerical boundary vectors:** reconstructed decimal boundaries `0.05`, `0.1` and
   dyadic `0.125` cannot create a false rejection or a spurious bound.
9. **No row-wise snapping:** a vector with only a subset inside the 64-epsilon band uses
   every raw restricted score.
10. **Root certification:** known algebraic roots are enclosed, false squared roots are
    rejected, overlapping unresolved brackets fail closed, and a lower bracket crossing
    \(m\) cannot pass.
11. **Topology preservation:** open, closed and singleton accepted components survive
    canonical serialization and exact replay.
12. **Sampled-stream invariance:** one fixed PCG64 seed produces the same sign rows,
    p-value function and confidence set under every allowed chunk schedule.
13. **Corrected Monte Carlo boundary:** `K=249,B=9999` gives `p=0.025` and accepts,
    whereas `K=248` gives `p=0.0249` and rejects.
14. **Clopper--Pearson endpoints:** `K=0` and `K=B` retain non-degenerate uncertainty;
    an interval crossing alpha is marked unstable and cannot be relabelled as global
    inversion stability.
15. **Failure-rate separation:** changing only reliability eligibility leaves the entire
    p-value function and confidence set byte-identical while changing only the external
    decision gate.
16. **WCR-S single computation:** a call-count spy proves that WCR-S consumes no second
    random stream, enumeration or root solve and is an exact alias to WCR-C.
17. **Defensive failures:** insufficient \(G\), empty acceptance, non-finite endpoints,
    root-iteration exhaustion and workload-cap violations return explicit non-evaluable
    states with no fabricated bound.
18. **Artifact replay:** canonical-byte replay rejects changed topology, endpoint
    closedness, p-values, root brackets, numerical settings, stream identity or authority
    flags even after a result digest is recomputed.
19. **Coverage accounting:** method-validation summaries conserve requested, evaluable,
    blocked and numerical-failure counts; blocked replicates are not silently removed
    from a favourable denominator.

## Scientific validation still required

Implementing this design would close a computational test-inversion gap only. Before a
WCR confidence bound can support an urban traffic-control resilience conclusion, at
least the following remain necessary:

- prospective definition of the target traffic-event-cluster or city population;
- scientific verification of the outer-cluster independence structure;
- design-blind simulation of boundary type-I error, interior-null behaviour, coverage,
  power and non-connected-set frequency under the complete traffic-event hierarchy;
- stress tests for bounded skewness, point masses from prediction failures, unequal city
  composition, dependence and endpoint-unknown mechanisms;
- independent numerical comparison with an established WCR implementation where an
  equivalent model is available; and
- a prospectively fixed rule for handling sampled-WCR numerical instability.

Until those conditions are met, every output remains a non-authorizing method diagnostic.

## Submission-narrative exclusion

This document is an internal, non-submission reproducibility record. Its schema names,
status labels, implementation version, replay controls, root-certification controls,
artifact identities, decision-control vocabulary and internal review history must not be
copied into a scientific manuscript or Supplementary Information.

If the method is eventually implemented, independently validated and prospectively
selected, submission text may describe only the scientifically relevant analysis in
professional urban-road-traffic forecasting and statistical language: the parent
traffic-event-cluster estimand, failure-penalized paired Brier contrast, restricted
wild-cluster bootstrap, one-sided test inversion, confidence-set topology, numerical
uncertainty and validated operating characteristics. Internal versioning, gates,
approvals, locks, fingerprints, execution-pipeline labels and certificate records remain
confined to non-submission reproducibility archives.

**Persistent disposition: `UNIMPLEMENTED_NON_AUTHORIZING_CONFIDENCE_SET_DESIGN`.**
