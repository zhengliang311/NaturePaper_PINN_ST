# F-H1 finite-parent-cluster candidate inference v0.1

> Reproducibility and statistical-method record. This document reports no study outcome,
> selects no confirmatory method, freezes no sample size and authorizes no scientific or
> publication claim.

## Scope

The implementation in
`src/cascade_pinn/evaluation/fh1_finite_cluster_inference.py` connects the exact F-H1
v0.2 score artifact to a finite-parent-cluster candidate-method comparison. It accepts
only a factory-issued `FH1ParentClusterBrierEvidenceV02` and triggers that object's full
dependency replay before reading any score row.

The source evidence already applies the registered hierarchy:

1. Brier loss is computed for every paired prediction attempt, with failed predictions
   assigned loss one;
2. algorithmic repeats are averaged within event;
3. events are averaged within parent traffic-event cluster; and
4. exactly one equally weighted row is retained per parent traffic-event cluster.

The new interface never reconstructs a repeat dimension. Event count, algorithmic-repeat
count and paired-attempt count remain audit quantities and never enter the scientific
sample size or weighting.

## Direction and hypothesis

For parent cluster (g), let

```text
C_g = candidate Brier score
R_g = comparator Brier score
E_g = R_g - C_g
Delta_g = C_g - R_g = -E_g.
```

Positive (E_g) favours the candidate. Negative (Delta_g) is the equivalent
manuscript-facing direction. Both values are retained for every row and their exact
binary64 arithmetic identity is rechecked after the source evidence has replayed.

For a positive minimum important Brier reduction (m), the internal hypothesis is

```text
H0: mean(E_g) <= m
H1: mean(E_g) >  m.
```

The equivalent manuscript hypothesis is

```text
H0: mean(Delta_g) >= -m
H1: mean(Delta_g) <  -m.
```

The observed estimator is the equal-weight mean across the observed parent traffic-event
clusters. The inferential target population is deliberately unresolved until a prospective
sampling frame is fixed. Therefore the t and WCR quantities below are candidate working-
hypothesis diagnostics only; they do not turn the observed roster mean into a defined
parent-cluster superpopulation or city-population estimand.

## Frozen numerical boundary semantics

Paired Brier scores are binary64 values. Reconstructing an intended decimal boundary by
subtracting two scores can produce a residual of only a few units in the last place; for
example, an intended improvement of 0.05 can reconstruct as
0.050000000000000044. Treating that representation residue as scientific signal made a
constant boundary vector spuriously non-degenerate for WCR.

The implementation therefore freezes one method-wide, scale-aware rule before any test
is computed. For raw restricted score z_g = E_g - m,

```text
tol = 64 * eps_binary64 * max(1, |m|, max_g |E_g|)
if every |z_g| <= tol:
    classify the entire vector as numerically boundary-noninformative
else:
    use every raw z_g without row-wise snapping.
```

CR1, CR2, WCR-C, WCR-S and the sign sensitivity use that same whole-vector rule. Row-wise
snapping is forbidden because selectively deleting near-zero negative or positive scores
can change the mean, variance and Rademacher reference distribution and can create a
false rejection under the weak mean null. Only an entirely boundary-ambiguous vector is
mapped to zero and made non-evaluable; otherwise the original binary64 restricted scores
are untouched.

The artifact reports the raw observed effect mean, the inferential effect and mean
excess, the exact tolerance, the number of rows in the numerical ambiguity band, whether
the entire vector lies in that band, and the count of nonzero representation residues
changed to zero. The scale multiplier is 64 times binary64 machine epsilon, not 64 local
ULPs of m. This rule is a floating-point whole-vector degeneracy convention, not a
scientific equivalence margin, and cannot be tuned after seeing results.
## CR1/t reference diagnostic

With (G) parent-cluster rows,

```text
E_bar = sum_g E_g / G
V_CR1 = sum_g (E_g - E_bar)^2 / [G (G - 1)]
SE_CR1 = sqrt(V_CR1)
t_obs = (E_bar - m) / SE_CR1.
```

The reference one-sided p-value is `t(G - 1).sf(t_obs)`. The one-sided lower bound is

```text
L = E_bar - t_(1-alpha,G-1) SE_CR1.
```

The diagnostic margin can pass only when all three conditions hold: the candidate
failure-rate criterion is satisfied, `p < alpha`, and `L > m`. Equality at either
boundary does not pass. This remains a reference diagnostic, not a validated
few-cluster confirmation method.

## Exact CR2 identity in the present model

The working-independence CR2 leverage is (h_g=1/G), because there is one equally
weighted row per parent cluster and the only regressor is an intercept. The CR2 residual
multiplier is

```text
A_g = (1 - 1/G)^(-1/2).
```

Consequently,

```text
V_CR2
  = G^(-2) sum_g [A_g (E_g - E_bar)]^2
  = sum_g (E_g - E_bar)^2 / [G (G - 1)]
  = V_CR1.
```

Under this stated working model the Satterthwaite degrees of freedom are exactly
`G - 1`. CR2 is therefore not a second robustness result here. This identity ceases to
be automatic if a prospectively fixed analysis introduces non-uniform scientific
weights, nuisance covariates, fixed effects, strata or a different outer clustering
structure.

## Restricted wild-cluster bootstrap

The implemented WCR-C diagnostic is null imposed and studentized. Define restricted
scores (z_g=E_g-m) and apply the frozen numerical boundary rule above. For each
Rademacher vector
(v=(v_1,...,v_G)), where every (v_g\in\{-1,+1\}), compute

```text
q_g(v) = v_g z_g
q_bar(v) = sum_g q_g(v) / G
SE(v)^2 = sum_g [q_g(v) - q_bar(v)]^2 / [G (G - 1)]
t(v) = q_bar(v) / SE(v).
```

The right-tail comparison is inclusive: `t(v) >= t_obs`. Each sign vector retains its
probability mass even when different vectors produce the same statistic. Zero restricted
scores and ties are not deduplicated. When `SE(v)=0`, the statistic retains the
appropriate positive infinity, negative infinity or zero state rather than dropping the
pattern.

When (G) is no larger than the frozen enumeration cap, all (2^G) sign vectors are
used and

```text
p_exact = count[t(v) >= t_obs] / 2^G.
```

No extra-one correction is applied after full enumeration. Otherwise, the implementation
uses a recorded NumPy PCG64 seed and (B) Monte Carlo sign vectors:

```text
p_MC = (1 + count[t_b >= t_obs]) / (B + 1).
```

The public analysis boundary additionally requires `alpha * (B + 1)` to be an integer,
with zero relative tolerance, so the configured Monte Carlo grid represents the decision
threshold exactly. For exact enumeration, the artifact reports `2^-G` only as the
theoretical Rademacher support-grid floor ignoring ties. For Monte Carlo, it reports
`1/(B+1)` as the corrected reported-p-value grid floor. Neither is labelled a
data-conditional attainable p-value. The artifact also records support or draw count,
exceedance count, seed, generator, an add-one-smoothed binomial Monte Carlo standard
error, and a 95% equal-tail Clopper-Pearson interval for the exceedance probability.
The standard error remains positive at `K=0` and `K=B`, while the interval remains
non-degenerate at both boundaries.

Monte Carlo signs are derived from the least-significant bit of a contiguous, row-major
PCG64 raw-uint64 stream. This fixed mapping makes the requested sign stream independent
of how rows are split into chunks. A deterministic chunk algorithm caps the estimated
working allocation at 64 MiB and refuses non-exact requests above 100,000,000 transformed
elements. These are defensive execution limits, not evidence of benchmarked machine
capacity. Cross-machine bootstrap-draw pooling and duplicate-seed pooling are not allowed.

Exact enumeration means that the selected bootstrap reference distribution has been
computed exactly. It does not make the procedure a finite-sample exact randomization
test: the observational prediction methods were not randomly assigned and a weak mean
null does not imply sign exchangeability.

## Exact WCR-S identity in the present model

WCR-S normally replaces classical restricted empirical scores with jackknife-transformed
restricted scores. In the current model the sole intercept is fixed at (m) under the
null. There are no free nuisance parameters, the restricted design matrix is empty and
the restricted residual-maker is the identity. Thus the transformed score for every
parent cluster equals (z_g), the WCR-C score.

WCR-S and WCR-C therefore produce exactly the same bootstrap data-generating process,
every bootstrap statistic and the final p-value. Reporting their agreement as two
independent robustness results is forbidden. They can differ only after the prospective
model contains a non-degenerate restricted nuisance design.

## Degenerate cases and resolution

- `G < minimum_parent_clusters`: CR1/CR2 and WCR decisions are not evaluable.
- zero empirical CR1 variance: CR1/CR2 are marked degenerate and cannot pass; WCR still
  retains its extended-statistic probability mass when restricted scores contain
  information.
- all numerically normalized restricted scores equal zero: WCR is non-informative and
  cannot pass; CR1/CR2 have zero empirical standard error and the sign sensitivity has no
  non-tied row.
- at one-sided alpha 0.025, the theoretical exact Rademacher support-grid floor is
  (2^{-G}). It lies above alpha for five clusters and below alpha for six. Ties and zero
  restricted scores can make the data-conditional minimum much larger (for example,
  five zero scores plus one positive score give `p=0.5`, not `1/64`). The implementation
  therefore makes no automatic data-conditional resolution or validity claim.
- the sign test discards boundary ties and tests a sign-probability statement. It is
  explicitly a sensitivity analysis for a different estimand.

## Failure handling

The v0.2 score artifact retains candidate-only, comparator-only and joint-failure counts
at the paired-attempt level while its Brier score already incorporates the common loss-one
penalty before repeat, event and parent-cluster averaging. The finite-cluster adapter
computes failure rates directly from those exact aggregate counts. It does not fabricate
one binary failure indicator per parent cluster and does not overwrite a partially failed
cluster's already aggregated Brier score.

A failure rate above the pre-specified candidate threshold is not treated as malformed
data. The artifact preserves all method statistics but sets reliability eligibility and
every diagnostic margin decision to false.

## Identity, environment and replay

The artifact binds:

- the complete parent-cluster Brier evidence SHA-256 and its full lineage map;
- canonical analysis-plan record bytes;
- exact inference-source record bytes;
- canonical inference compute-environment record bytes;
- Python, NumPy, SciPy, platform, machine and architecture values observed at execution;
- alpha, minimum Brier reduction, minimum parent-cluster count, reliability limit,
  enumeration cap, Monte Carlo draw count and seed;
- the frozen whole-vector scale-aware 64-machine-epsilon restricted-score boundary policy; and
- the exact parent-cluster and city roster with both score directions.

Caller-supplied analysis-plan chronology, source semantics and compute-environment
semantics are not externally self-verifying. They remain false in the artifact. The
prediction compute environment bound upstream and the inference execution environment
are different identities and must not be conflated.

Public accessors perform bounded structural and digest validation without rerunning a
potentially large bootstrap. The explicit validator is the full assurance boundary: it
regenerates from all supplied inputs and compares canonical bytes and digest. Rehashing a
changed method result therefore passes only the structural accessor and is rejected by
explicit deterministic replay.

## Executable gold standards

`tests/evaluation/test_fh1_finite_cluster_inference.py` includes the following independent
numeric checks:

- for `E=(0, 0.125, 0.5, 0.75)` and `m=0.25`,
  `SE=sqrt(91/3072)`, `t=sqrt(27/91)`, the CR1/CR2 one-sided p-value is
  `0.3119188323905365`, and WCR-C/WCR-S count `6/16=0.375`;
- zero-score multiplicities give `4/16=0.25` rather than a deduplicated support;
- bootstrap patterns with zero denominators retain infinity states and give
  `11/16` in the fixed gold vector;
- the five- versus six-cluster theoretical support-grid floors are `1/32` and `1/64`,
  while a tie-heavy six-cluster vector demonstrates an actual `p=0.5`;
- constant nonzero restricted scores retain WCR mass while CR1/CR2 report zero empirical
  variance;
- all-zero restricted scores are non-informative;
- constant boundary vectors reconstructed through paired scores at decimal boundaries
  0.05 and 0.1 and the dyadic boundary 0.125 all normalize to ties and cannot create a
  WCR, CR1 or sign-test rejection;
- corrected Monte Carlo counts `K=249,B=9999` give exactly `p=0.025` and do not pass a
  strict `p < alpha` rule, while `K=248` gives `p=0.0249`;
- boundary counts `K=0` and `K=B` retain positive Monte Carlo standard errors;
- a fixed 13-cluster one-ULP regression proves the all-positive exact sign vector has
  count exactly one, while one-block and split-block raw streams produce the identical
  weight matrix and final Monte Carlo count; and
- exact evidence replay, immutable factory provenance, canonical plan/environment bytes,
  workload caps and explicit-replay rejection of rehashed-result tampering are checked.

## Remaining scientific blockers

This implementation closes a typed numerical and provenance gap. It does not validate a
confirmatory inference method. The following remain required before any F-H1 scientific
claim:

1. prospective enumeration, independent review and server execution of the implemented
   zero-outcome laboratory across plausible bounded skewness, failure point masses,
   UNKNOWN mechanisms, unequal city/event composition and shared city dependence;
2. boundary type-I error, interval coverage, power, Monte Carlo adequacy and method
   tie-breaking criteria fixed before confirmatory outcomes are accessed;
3. test inversion for any WCR one-sided confidence bound used in a final decision;
4. clean-process peak-memory and runtime benchmarks on each intended server class, plus
   independent comparison against an official WCR implementation in every design where
   WCR-S no longer algebraically equals WCR-C;
5. prospective verification of parent-cluster independence or a design with genuinely
   adequate independent cities for city-population inference; and
6. external evidence for endpoint adjudication, roster completeness, prediction
   chronology, method authenticity and machine-record semantics.

The persistent status is
`CANDIDATE_DIAGNOSTICS_ONLY_NON_AUTHORIZING_METHOD_UNFROZEN`.

## Primary method sources

- Cameron, Gelbach and Miller, *Review of Economics and Statistics* 90, 414-427
  (2008), https://doi.org/10.1162/rest.90.3.414.
- Bell and McCaffrey, *Survey Methodology* 28, 169-181 (2002),
  https://www150.statcan.gc.ca/n1/en/catalogue/12-001-X20020029058.
- Pustejovsky and Tipton, *Journal of Business & Economic Statistics* 36, 672-683
  (2018), https://doi.org/10.1080/07350015.2016.1247004.
- MacKinnon, Nielsen and Webb, *Journal of Applied Econometrics* 38, 671-694
  (2023), https://doi.org/10.1002/jae.2969.
- Roodman, MacKinnon, Nielsen and Webb, *Stata Journal* 19, 4-60 (2019),
  https://doi.org/10.1177/1536867X19830877.
