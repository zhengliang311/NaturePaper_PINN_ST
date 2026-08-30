# F-H1 finite-cluster inference method review v0.1

> **STATUS: DRAFT CANDIDATE REVIEW — NON_AUTHORIZING**
>
> Internal reproducibility record only. This is not manuscript or Supplementary
> Information text. It does not freeze a confirmatory method, minimum cluster count,
> minimum important effect, missing-outcome rule, city-population target, or decision.
> Any eventual submission text must describe the final prospectively fixed statistical
> method in professional urban-road-traffic prognosis language and must not reproduce
> internal project-control terminology from this record.

## Purpose

This record evaluates finite-cluster methods for the draft F-H1 prospective cascade-
prognosis estimand. The manuscript-oriented effect is

```text
Delta = candidate Brier score - comparator Brier score,
```

so negative values favour the candidate. The implementation-oriented sign-reversed
effect is

```text
E = comparator Brier score - candidate Brier score = -Delta,
```

so positive values favour the candidate. If `m` is the prospectively fixed minimum
important Brier-score reduction, the two exactly equivalent decision statements are:

```text
upper confidence bound for Delta < -m
lower confidence bound for E     > +m
```

The statistical input is one failure-penalized, algorithmic-repeat-collapsed paired
Brier contrast per parent traffic-event cluster. Random seeds, repeated incident reports,
simulation time steps, sensor intervals, and compute environments do not increase the
scientific sample size.

## Repository facts on which this review is conditioned

This review is tied to the current draft design represented by:

- `configs/governance/statistical_analysis_plan.yaml`;
- `configs/governance/statistical_inference_contract_v0.1.yaml`;
- `configs/governance/estimand_registry.yaml`;
- `src/cascade_pinn/evaluation/fh1_score_bridge.py`;
- `src/cascade_pinn/evaluation/paired_inference.py`; and
- `docs/reproducibility/paired_cluster_inference_v0.1.md`.

The current score bridge first averages registered algorithmic repeats within an event
and then averages correlated events within their preassigned parent event cluster. It
therefore emits exactly one cluster-level row for each parent event cluster. Each parent
event cluster is nested in exactly one city. The current cross-city rows are descriptive,
use equal city weighting, and explicitly do not authorize cross-city inference.

The current paired-inference primitive implements an intercept-only, unit-weighted CR1
cluster-robust mean with a Student `t` reference distribution and `G - 1` degrees of
freedom. The statistical analysis plan already labels this calculation as a diagnostic
reference and leaves CR2 with Satterthwaite degrees of freedom, a restricted wild-cluster
bootstrap, or a design-based method as unresolved candidates.

## The target of inference must precede method selection

Three scientifically different targets must not be conflated:

1. **City-specific event-cluster effect.** Parent event clusters within one named city
   are the independent units. Any conclusion is conditional on that city's operating
   environment and event population.
2. **Effect for the finite set of included cities.** The weighting of cities and parent
   event clusters must be explicit. Equal-city and equal-parent-event-cluster averages
   are different estimands when city event counts differ.
3. **City-population effect.** City is the outer independent sampling unit. Generalizing
   to a population of cities requires a prospectively powered number of genuinely
   independent and relevant cities.

Event-cluster inference within two cities cannot by itself justify a city-population
claim. Conversely, clustering only by parent event cluster is inadequate for a
city-population claim when city-wide demand, weather, sensing, reporting, calibration,
or operational shocks induce dependence among event clusters from the same city.

If the confirmatory candidate and comparator are retrained repeatedly on overlapping
parts of the evaluation roster, shared fitted-model uncertainty can also correlate
otherwise distinct event-cluster contrasts. The preferred confirmatory design fixes the
trained and calibrated models before the confirmatory outcomes are opened. If overlapping
cross-fitting is scientifically unavoidable, the dependence created by the complete
training and fold procedure must be represented in the power and coverage simulation;
ordinary event-cluster CR1, CR2, or wild-bootstrap calculations do not automatically
account for it.

## Candidate method comparison

### CR1 with a Student t reference distribution

CR1 is a useful transparent reference when the number of independent outer clusters is
large relative to model complexity, no cluster dominates the score or leverage, and the
cluster influence distribution is not severely irregular. Conventional cluster-robust
Wald procedures can over-reject with few clusters. There is no defensible universal
cluster-count rule: severe imbalance can make conventional inference unreliable even
with cluster counts that would otherwise appear adequate.

For the current F-H1 parent-cluster input, there is exactly one scalar row per inference
cluster. With only an intercept, parent-cluster CR1 is algebraically the ordinary
one-sample standard error and `t` test applied to those equally weighted cluster rows.
It remains a diagnostic baseline and does not by itself authorize few-cluster inference.

Primary sources:

- A. C. Cameron, J. B. Gelbach and D. L. Miller,
  [Bootstrap-Based Improvements for Inference with Clustered Errors](https://doi.org/10.1162/rest.90.3.414),
  *Review of Economics and Statistics* 90, 414–427 (2008).
- J. G. MacKinnon and M. D. Webb,
  [Wild Bootstrap Inference for Wildly Different Cluster Sizes](https://doi.org/10.1002/jae.2508),
  *Journal of Applied Econometrics* 32, 233–254 (2017).

### CR2 with Satterthwaite degrees of freedom

CR2 uses a working covariance model to adjust residual contributions for leverage and
then uses a coefficient-specific Satterthwaite approximation. It is a serious candidate
when outer clusters are independent, fixed effects or prospectively selected covariates
create unequal leverage, and the resulting effective degrees of freedom are not
degenerate. It is a model-assisted bias correction, not a distribution-free exact test.

#### Why CR2 is approximately CR1 in the current pure-intercept parent-cluster case

Suppose the analysis has `G` equally weighted rows, exactly one per parent event cluster,
and the only regressor is an intercept. Under a working-independence CR2 calculation,
every row has leverage

```text
h_g = 1 / G.
```

The CR2 residual multiplier is `A_g = (1 - h_g)^(-1/2)`. The resulting variance is

```text
Var_CR2(mean)
  = (1 / G^2) * sum_g A_g^2 * residual_g^2
  = [G / (G - 1)] * sum_g residual_g^2 / G^2,
```

which is the current CR1 variance. Under this balanced working model, the Satterthwaite
degrees of freedom also reduce to `G - 1`. Thus changing the label from CR1 to CR2 does
not solve small-`G`, skewness, ties, or influential-observation problems for the existing
one-row-per-parent-cluster pure-intercept analysis.

CR2 can differ materially when the final model contains prospectively selected
covariates, city strata or fixed effects, non-uniform scientific weights, or when city is
the outer cluster and contains multiple event-cluster rows. In those settings its
coefficient-specific effective degrees of freedom, rather than the nominal `G - 1`, must
be reported. A very small Satterthwaite degree of freedom is evidence that the design
contains little independent information, not a quantity to override.

Primary sources:

- R. M. Bell and D. F. McCaffrey,
  [Bias Reduction in Standard Errors for Linear Regression with Multi-Stage Samples](https://www150.statcan.gc.ca/n1/en/catalogue/12-001-X20020029058),
  *Survey Methodology* 28, 169–181 (2002).
- J. E. Pustejovsky and E. Tipton,
  [Small-Sample Methods for Cluster-Robust Variance Estimation and Hypothesis Testing in Fixed Effects Models](https://doi.org/10.1080/07350015.2016.1247004),
  *Journal of Business & Economic Statistics* 36, 672–683 (2018).

### Restricted wild-cluster bootstrap

A null-imposed, studentized restricted wild-cluster bootstrap is the other principal
candidate. It preserves the cluster-level dependence represented in the model while
using cluster-level random weights to approximate the sampling distribution under the
null. It is often more reliable than conventional CR1 critical values under
heteroskedasticity or cluster-size imbalance, but it is not a finite-sample guarantee.

The candidate roster for design-blind simulation should include at least:

- the classical null-imposed restricted wild-cluster bootstrap (`WCR-C`); and
- the restricted bootstrap using cluster-jackknife-transformed scores (`WCR-S`).

The latter has favourable simulation evidence in difficult unbalanced designs, but this
evidence does not establish that it must be the F-H1 primary method. The choice must be
validated against the actual F-H1 hierarchy and plausible influence distributions.

With one collapsed scalar per parent event cluster, a restricted wild-cluster bootstrap
is effectively applying cluster-level wild weights to restricted residuals. It therefore
does not manufacture additional information. With Rademacher weights there are only
`2^G` distinct sign patterns. All patterns should be enumerated when feasible; otherwise
Monte Carlo p-values must use a non-zero correction such as

```text
(1 + number of equally or more extreme bootstrap statistics) / (B + 1).
```

Webb six-point weights can improve numerical resolution in very small samples, but they
do not turn the procedure into exact assignment-based inference. Confidence intervals
must be obtained by inversion of the same null-imposed test used for the decision, not by
an unrelated percentile bootstrap.

Primary sources:

- A. C. Cameron, J. B. Gelbach and D. L. Miller,
  [NBER technical-paper version of the original wild-cluster-bootstrap method](https://www.nber.org/papers/t0344)
  (2007; published 2008).
- J. G. MacKinnon and M. D. Webb,
  [Wild Bootstrap Inference for Wildly Different Cluster Sizes](https://doi.org/10.1002/jae.2508)
  (2017).
- J. G. MacKinnon, M. Ø. Nielsen and M. D. Webb,
  [Fast and Reliable Jackknife and Bootstrap Methods for Cluster-Robust Inference](https://doi.org/10.1002/jae.2969),
  *Journal of Applied Econometrics* 38, 671–694 (2023).
- D. Roodman, J. G. MacKinnon, M. Ø. Nielsen and M. D. Webb,
  [Fast and Wild: Bootstrap Inference in Stata Using boottest](https://doi.org/10.1177/1536867X19830877),
  *Stata Journal* 19, 4–60 (2019).

### Cluster sign and signed-rank procedures

An exact sign test can be defined from independent parent-cluster signs, but it tests a
median or sign-probability statement rather than the registered mean Brier-score
contrast. It is therefore at most a separately labelled sensitivity analysis unless the
estimand itself is prospectively changed. The test is discrete and low-powered: at a
one-sided level of 0.025, fewer than six independent non-tied clusters cannot reject even
when every observed sign favours the candidate.

A Wilcoxon signed-rank or an unqualified sign-flip test additionally relies on symmetry
of the paired-difference distribution about the tested location. F-H1 Brier differences
are bounded, can be skewed or multimodal, and may contain ties and point masses from the
registered failure score. Symmetry cannot be assumed merely because observations are
paired.

Official method references:

- NIST,
  [Sign Test](https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/signtest.htm).
- R Core Team,
  [Wilcoxon Rank Sum and Signed Rank Tests](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/wilcox.test.html).

## Why observational paired predictions do not support randomization inference

Candidate and comparator predictions are evaluated on the same traffic event and binary
outcome. This pairing is scientifically valuable because it removes outcome-realization
variation from the between-method contrast. It does not randomly assign an event to the
candidate or comparator.

The F-H1 candidate and comparator are fixed prediction procedures with different model
structures, information processing, failure behaviour, and probability outputs. Under
the registered weak null

```text
mean(candidate Brier - comparator Brier) >= -m,
```

their labels are not exchangeable. Equality of an average does not imply that swapping
candidate and comparator labels within every parent event cluster preserves the joint
distribution. A paired label-permutation test would therefore test a much stronger and
scientifically inappropriate exchangeability hypothesis.

Fisher randomization inference requires a known assignment mechanism controlled by the
study design, usually together with a sharp null that permits outcomes under every
allowed assignment to be reconstructed. F-H1 has no such algorithm-assignment mechanism.
Randomizing execution order, compute host, random seed, or cross-validation fold does not
randomly assign the scientific prediction method and cannot justify a Fisher test.

Approximate sign-randomization methods require an explicit invariance or approximate-
symmetry argument. A prominent fixed-number-of-clusters result assumes that each large
cluster supplies an approximately normal cluster estimator. One already-collapsed Brier
contrast per parent event cluster does not provide that within-cluster asymptotic regime.
Such a method could only be reconsidered at a higher aggregation level if each outer
cluster supplied an independently estimated, asymptotically normal quantity and the
resulting randomization support were adequate.

Primary sources:

- G. W. Imbens and D. B. Rubin,
  [A Classification of Assignment Mechanisms](https://doi.org/10.1017/CBO9781139025751.004),
  in *Causal Inference for Statistics, Social, and Biomedical Sciences* (2015).
- E. Chung and J. P. Romano,
  [Exact and Asymptotically Robust Permutation Tests](https://doi.org/10.1214/13-AOS1090),
  *Annals of Statistics* 41, 484–507 (2013).
- I. A. Canay, J. P. Romano and A. M. Shaikh,
  [Randomization Tests Under an Approximate Symmetry Assumption](https://doi.org/10.3982/ECTA13081),
  *Econometrica* 85, 1013–1030 (2017).
- A. Hagemann,
  [Permutation Inference with a Finite Number of Heterogeneous Clusters](https://hgmn.github.io/assets/hagemann_rperm.pdf)
  (original paper and author-hosted version). Its treated-versus-control-cluster design
  does not map to the observational paired F-H1 prediction comparison.

## Too few cities cannot be repaired statistically

If city is the outer inference cluster, the independent sample size is the number of
cities, not the number of parent event clusters, prediction repeats, or sensor records.
CR2 changes a variance estimate and degrees-of-freedom approximation; the wild bootstrap
changes a reference distribution. Neither creates new independent city realizations.

For example, with two outer city clusters a Rademacher bootstrap has only four sign
patterns. Such a design cannot support a one-sided 0.025 city-population decision. More
generally, extreme event-count imbalance between cities reduces the effective amount of
independent information even if the nominal city count appears larger.

When the prospectively powered minimum city count is unmet, the defensible outputs are:

- city-specific estimates and uncertainty statements using independent parent event
  clusters within each city, if their independence is scientifically credible;
- the pre-specified per-city replication criterion;
- descriptive finite-city summaries with their weighting stated; and
- an explicit refusal to infer a city-population effect.

No finite-sample correction can convert two heterogeneous cities into a representative
sample of an urban-city population.

## Design-specific simulation programme

The confirmatory method and minimum independent-cluster count should be selected from a
prospectively specified simulation study conducted without access to confirmatory F-H1
outcomes or method differences.

### Data-generating hierarchy

Each simulated dataset should reproduce:

1. the number of cities and unequal numbers of parent event clusters per city;
2. city-level demand, weather, sensing, reporting, and operations effects;
3. event-level cascade prevalence and severity strata;
4. correlated candidate and comparator probability forecasts for the same binary
   endpoint;
5. the complete algorithmic-repeat collapse, without treating repeats as independent;
6. registered method failures and the common worst Brier loss assignment;
7. endpoint `UNKNOWN` under plausible MCAR, MAR, reporting-outage and MNAR mechanisms;
8. any overlap induced by model training, calibration, or cross-fitting; and
9. the exact city and parent-event-cluster weighting for each candidate estimand.

Generating outcome and forecast probabilities jointly on a latent-logit scale and then
computing the actual paired Brier losses is preferable to relying only on Gaussian score
differences. Direct bounded-score generators should additionally stress skewness,
multimodality, ties, and point masses. The simulated contrast must remain in `[-1, 1]`.

### Scenario grid

The grid should vary at least:

- total parent-event-cluster count and city count;
- city event-count coefficient of variation and largest-city share;
- city intraclass correlation and residual temporal or corridor dependence;
- between-city and between-event variance ratios;
- event prevalence and candidate-comparator forecast correlation;
- skewness, multimodality, ties, and high-influence parent clusters;
- prospectively eligible covariate leverage;
- method-failure rate and asymmetric candidate/comparator failure patterns; and
- endpoint-unknown rates and sensitivity parameters.

Ranges must come from blinded development or pilot information and conservative
scientific envelopes, not from confirmatory method comparisons.

### Null, coverage, and power targets

For type-I-error assessment, simulate the boundary

```text
E[E] = +m
```

or equivalently

```text
E[Delta] = -m.
```

Also simulate interior null cases, no improvement, and candidate harm. For every method,
record:

- the empirical one-sided rejection probability at the registered alpha;
- a binomial Monte Carlo uncertainty interval for that probability;
- coverage of the corresponding two-sided 95% interval and one-sided decision bound;
- interval width, bias, non-finite or disconnected confidence-set frequency;
- Satterthwaite effective degrees of freedom;
- cluster leverage, influence concentration, and effective-cluster diagnostics;
- bootstrap support size, Monte Carlo error, and p-value discreteness; and
- disagreement among CR1, CR2, WCR-C, WCR-S, and sign-test sensitivity results.

Power must be evaluated over a range of improvements beyond `m`, including the smallest
scientifically relevant alternative. The F-H1 Go probability is a conjunction, so the
simulation must additionally estimate the probability that the Brier-score rule,
calibration requirements, lead-time requirement, net-benefit requirement, and registered
failure-rate limit all pass together. Marginal Brier-test power alone overstates final
decision power.

A practical computational schedule is at least 10,000 Monte Carlo datasets per screening
cell and 50,000 or more for critical boundary cells. Simulation seeds quantify numerical
Monte Carlo uncertainty; they are not scientific replications.

Endpoint-outcome `UNKNOWN` remains unresolved in the current SAP. Candidate missing-
outcome and partial-identification rules may be compared in the simulation, but no
complete-case or worst-case rule becomes primary through this review. The selected
missing-outcome rule and denominator must be fixed separately before confirmatory access.

## Prospective method-selection rule

The simulation comparison must use exactly the same generated datasets for every
candidate method. Selection should follow a written rule with this priority order:

1. eliminate any method whose type-I error or interval coverage fails a prospectively
   declared tolerance in any designated plausible design cell;
2. eliminate any method that becomes undefined, has unusable randomization resolution,
   or produces insufficient effective degrees of freedom at the planned minimum design;
3. among surviving methods, require the prospectively declared minimum joint F-H1 power;
4. compare interval precision and numerical stability only after error control and power
   requirements are met; and
5. retain all non-selected methods as named sensitivity analyses rather than choosing the
   most favourable confirmatory result.

The tolerance itself, the set of designated worst-case cells, the required power, the
minimum city and parent-event-cluster counts, and the tie-breaking rule remain unfrozen.
They must be specified before confirmatory outcomes are examined. If no candidate method
meets the error-control, coverage, and power requirements, the required response is to
increase genuinely independent cities or parent event clusters, redesign the analysis,
or narrow the scientific claim. Selecting the least distorted invalid method is not an
acceptable alternative.

## Non-authorizing implementation candidate

A future software addition may expose a common finite-cluster candidate interface with:

- exactly one F-H1 score row per parent event cluster;
- city identifier and explicit inference scope;
- exact scientific-design and score-record identities;
- pre-specified alpha, MIE, weights, cluster level, and outcome-blind covariates;
- CR1/t, CR2/Satterthwaite, WCR-C and WCR-S candidate calculations;
- exact Rademacher enumeration when feasible and corrected Monte Carlo p-values
  otherwise;
- test-inverted confidence sets;
- cluster leverage, influence, effective-df and bootstrap-resolution diagnostics; and
- persistent `confirmatory_authorized: false` while any scientific choice is unresolved.

CR2 calculations should be cross-validated against the original-method implementation in
`clubSandwich`. Restricted wild-cluster calculations should be independently checked
against `boottest` or an official equivalent. Closed-form tests must verify that the pure-
intercept, one-row-per-parent-cluster CR2 result reduces to the CR1/one-sample calculation
under working independence.

This review does not request or implement that software. It changes no code or
machine-readable statistical contract.

## Current disposition

- **CR1/t:** retained as a diagnostic reference; not a few-cluster confirmation method.
- **CR2/Satterthwaite:** retained as a candidate, especially for prespecified leverage or
  outer-city clustering; offers no material correction in the current equal-weight,
  pure-intercept, one-row-per-parent-cluster special case.
- **Restricted wild-cluster bootstrap:** retained as a principal candidate; WCR-C and
  WCR-S require design-specific null-boundary, coverage, and power simulation.
- **Sign test:** optional sensitivity for a separately stated median/sign estimand.
- **Wilcoxon/sign-flip:** unavailable without a justified symmetry target.
- **Permutation or Fisher randomization inference:** unavailable for the observational
  paired F-H1 prediction comparison because no prediction-method assignment mechanism
  exists.
- **City-population inference:** unavailable when the prospectively powered independent-
  city count is unmet, regardless of finite-sample correction.

**Overall status remains `DRAFT_CANDIDATE_METHODS_UNFROZEN_NON_AUTHORIZING`.**
