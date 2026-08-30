# F-H2 ratio-CRPS finite-sample operating-characteristic laboratory v0.1

> Internal reproducibility record only. This is not manuscript or Supplementary
> Information text, does not report study outcomes, does not validate CR1/delta as a
> confirmatory method, and does not authorize a sample-size or scientific claim.

## Scope

`src/cascade_pinn/evaluation/fh2_power_lab.py` is a zero-outcome, synthetic design
laboratory for the draft F-H2 estimand

```text
1 - mean(equal-parent-cluster candidate CRPS)
    / mean(equal-parent-cluster comparator CRPS).
```

Every Monte Carlo replicate contains exactly one generated row per parent event cluster.
The laboratory delegates the score calculation, failure penalty, denominator check and
CR1/delta Student-t reference diagnostic to
`fh2_equal_parent_cluster_relative_crps_diagnostic`. That reference remains diagnostic:
the final finite-cluster method is unresolved.

The generated dependence structure and the reference inference-cluster structure are
never allowed to disagree silently. The required, no-default
`cluster_dependence_analysis_mode` has exactly two values:

- `MATCHED_REFERENCE_STRUCTURE` is required for city-clustered reference inference and
  for parent-cluster reference inference when the city-shared scale is zero; and
- `KNOWN_CITY_DEPENDENCE_IGNORED_STRESS_TEST` is required only when parent-cluster
  reference inference is deliberately applied while the generator contains a positive
  city-shared component.

The latter is an explicit misspecification stress test. Its concordance flag is false,
and neither its all-requested nor evaluable-conditional diagnostic-pass rate is labelled
type-I error or power.

## Explicit scenario

`build_fh2_power_scenario` has no parameter defaults. It requires exact built-in values
for:

- parent-event-cluster counts in every city and the outer inference-cluster level;
- a bounded nonnegative paired CRPS distribution, its Gaussian-copula **latent-normal**
  residual correlation, shared city scale and shared parent-cluster heterogeneity scale;
- the common worst CRPS score;
- mutually exclusive candidate-only, comparator-only and joint parent-cluster failure
  probabilities, plus an exact city multiplier roster;
- denominator separation, minimum relative improvement, target alternative, alpha and
  minimum inference-cluster count;
- Monte Carlo replicate count, seed, confidence level, maximum numerical error and
  minimum evaluable fraction; and
- exact source, simulation-code, design-plan and compute-environment identities.

`paired_residual_gaussian_copula_latent_correlation` is the correlation between the two
latent standard-normal residuals before the normal-CDF and bounded-uniform transforms.
It is not asserted to equal the final Pearson correlation between generated candidate and
comparator CRPS values.

The generator uses explicit `numpy.random.PCG64`. The scenario records the BitGenerator
and deterministic two-stream partition. Runtime identity binds and revalidates the Python,
NumPy and SciPy versions plus `platform`, `machine`, and architecture bit/linkage strings.
The exact caller-supplied raw compute-environment record is retained by the factory object
and its SHA-256 is separately bound into canonical scenario bytes. These runtime and raw
records are byte/record identities only; their scientific or semantic truth remains
externally unverified. A scenario created under another runtime or caller record is a
separate environment-specific experiment.

## Failure-penalty calibration

Failure replacement changes the population ratio and therefore cannot be added after a
naive candidate mean is selected. For the fixed city composition, let

```text
qC = equal-parent-cluster average candidate failure probability
qR = equal-parent-cluster average comparator failure probability
F  = frozen failed score
muR = successful comparator mean
```

The expected penalized comparator mean is

```text
ER = (1 - qR) * muR + qR * F.
```

For requested post-penalty relative improvement `e`, the laboratory solves the successful
candidate mean before simulation:

```text
muC = ((1 - e) * ER - qC * F) / (1 - qC).
```

This is done separately for the MIE boundary and target alternative. Scenario construction
fails unless both solutions are finite, strictly inside `(0, F)`, and their entire additive
support remains in `[0, F]` without relying on clipping. The artifact records requested and
reconstructed post-penalty effects, both calibrated means, expected penalized means and the
binary64 calibration error. Empirical coverage is assessed against the reconstructed
post-penalty truth, not the naive successful-run effect.

## Operating characteristics

Both the boundary-null and target-alternative arms report:

- estimator mean, bias, Monte Carlo standard error and Monte Carlo confidence interval;
- evaluable-replicate-conditional coverage of the diagnostic reference lower bound,
  alongside its explicit nominal coverage `1 - alpha`;
- an all-requested-replicate diagnostic-pass rate, where every non-evaluable replicate
  contributes no pass, and a separately named evaluable-replicate-conditional
  diagnostic-pass rate;
- denominator-separation, insufficient-cluster and diagnostic-method failure rates;
- candidate, comparator and joint generated failure rates, including city rows; and
- requested effect, post-penalty true effect, calibrated successful candidate mean and
  analytic calibration error.

Rate intervals use a two-sided Wilson interval at the explicit Monte Carlo confidence
level. The estimator mean uses a Student-t Monte Carlo interval across evaluable
replicates. Non-evaluable replicates do not disappear. The
`all_requested_replicate_diagnostic_pass_rate` denominator is every requested replicate,
so it is a workflow-level diagnostic-pass probability and must not be interpreted as
type-I error or power when non-evaluable replicates exist. The separately named
`evaluable_replicate_conditional_diagnostic_pass_rate` and
`evaluable_replicate_conditional_reference_lower_bound_coverage` use only evaluable
replicates. If there are none, both estimates are `null`; no pseudo-rate is emitted.

Under a matched dependence structure, only the evaluable-conditional rate receives a
boundary-reference type-I-error or target-reference power operating-characteristic role,
and even that role remains explicitly diagnostic. Under the known dependence mismatch,
both rate roles are stress-test diagnostic-pass roles and contain no type-I-error or power
claim.

## Observational and inference units, and machine separation

Every scenario and arm separately records the observational unit and count
`N_parent` (parent event cluster), the selected inference unit and inference-cluster count
`G`, and the diagnostic Student-t reference degrees of freedom `G - 1`. Thus a city-level
reference with eight parent event clusters in two cities records `N_parent = 8`, `G = 2`,
and `df = 1`; it does not call the eight parent event clusters the only scientific `n`.
No scientific sample size is claimed or frozen. Monte Carlo replicates, seeds, sensor
intervals, algorithmic repeats and machines never augment either recorded study count.
The result records city-cluster imbalance without treating large cities or large Monte
Carlo runs as additional independent scientific evidence.

Monte Carlo results from different compute environments must be retained separately and
compared as environment-specific sensitivity results. Replicates from different machines
must not be concatenated into one apparent Monte Carlo experiment. Re-executions of the
same seed stream are deterministic duplicates, not independent replicates, and likewise
must not be pooled. The canonical result records both prohibitions.

The result object retains its factory-issued scenario binding. Ordinary result validation
reconstructs identity from that bound scenario, including raw-environment SHA, complete
runtime record, design/source/code digests, RNG algorithm and stream policy. The explicit
`validate_fh2_power_lab_result` path then reruns both deterministic streams and requires
full canonical-byte equality.

## Numerical adequacy is not design passage

`simulation_numerically_adequate` can become true only when every required Monte Carlo
quantity exists, the explicit evaluable-fraction requirement passes, and the maximum of
the reported rate-interval half-widths and estimator Monte Carlo standard errors is no
larger than the scenario threshold. Even then:

- `scientific_design_passed` remains false;
- no sample size is recommended or frozen;
- no confirmatory method is selected;
- CR1/delta is not declared valid; and
- no scientific or publication claim is authorized.

Near-zero denominators, infeasible post-failure target effects, inadequate outer-cluster
counts and inadequate Monte Carlo precision produce explicit failure or non-evaluable
rates, never a pseudo-recommendation.

## Focused verification

The executable tests are in `tests/evaluation/test_fh2_power_lab.py`. They cover
hand-checkable degenerate arms, strict MIE-boundary logic, non-symmetric failure calibration,
denominator rejection with zero-evaluable semantics, insufficient clusters, city imbalance
and failure concentration, matched-versus-known-mismatch dependence modes, city-level
`N_parent`/`G`/`G - 1` accounting, and a fixed-seed counterexample that keeps the
undercoverage caused by ignoring generated city dependence visible. They also cover
determinism and canonical input ordering, Python/NumPy/SciPy/platform/machine/architecture
identity, exact-type/NaN/Inf/bool rejection, factory immutability, identity and full-replay
tampering, duplicate-seed and cross-machine non-pooling, and the permanent non-authorizing
result contract.
