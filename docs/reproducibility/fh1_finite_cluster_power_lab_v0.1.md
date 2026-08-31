# F-H1 finite-cluster operating-characteristic laboratory v0.1

> Internal reproducibility record only. This laboratory uses synthetic outcomes, does not
> validate a confirmatory method, does not freeze a sample size, and does not authorize
> an urban-traffic scientific or publication claim. Its versioning and execution language
> must not enter the manuscript or Supplementary Information.

## Scope

The implementation in
src/cascade_pinn/evaluation/fh1_finite_cluster_power_lab.py evaluates the two genuinely
distinct candidate method families used by the F-H1 finite-parent-cluster diagnostic:

1. CR1/Student-t with its analytic one-sided lower confidence bound; and
2. the common null-imposed, studentized restricted wild-cluster bootstrap.

In the present equal-row pure-intercept model, working-independence CR2 is algebraically
CR1, and WCR-S is algebraically WCR-C because the fixed null leaves no nuisance
parameter. These identities are recorded rather than counted as four independent
robustness results. The sign test targets a different sign-probability estimand and never
enters method selection.

Every requested replicate generates one paired candidate/comparator Brier row per parent
traffic-event cluster. CR1 and the common WCR receive the identical generated rows.
Monte Carlo replicates, seeds and machines never contribute to the scientific sample
size. This row-level generator is an all-or-none failure point-mass stress model. It does
not reproduce the production score bridge's paired-attempt failures, partial failures,
repeat-to-event-to-parent aggregation or global paired-attempt failure-rate gate.

## Bounded Brier-score generator

Let b be the successful-pair Brier midpoint. The non-tie improvement before a failure is

    E* = nu + s_city Z_city + s_parent Z_parent,

where each Z is an independently generated beta variate minus its exact beta mean. With
structural-tie probability tau, E* is replaced by zero. Successful scores are then

    comparator Brier = b + E*/2
    candidate Brier  = b - E*/2.

The scenario constructor derives the closed support of both centered beta components and
fails unless both scores remain inside [0, 1] for the boundary and target arms. No
clipping, truncation or post-hoc repair is permitted. Canonical scenario bytes distinguish
the successful-pair support from the final improvement support after each of the four
mutually exclusive failure categories (none, candidate-only, comparator-only and joint).

The observed estimator depends on the explicitly declared outer inference level.
PARENT_CLUSTER uses the equal-parent-cluster mean. CITY first averages parent-cluster
rows within each city and then uses one equal row per city. These are different
estimators and are never silently interchanged. Calibration and the candidate-failure
eligibility criterion use that same weighting: parent-cluster weighting for
PARENT_CLUSTER and equal-city weighting of within-city rates for CITY. Raw pooled
parent-event counts are retained only as descriptive accounting.

## Failure-penalty calibration

Candidate-only, comparator-only and joint failures are mutually exclusive. A joint
failure sets both scores to one and hence improvement to zero. Candidate-only failure
sets the candidate score to one; comparator-only failure sets the comparator score to
one. City multipliers are applied before generation and every city's category
probabilities must sum to at most one. The resulting reliability criterion is an
inference-weighted parent-row proxy, not the production ratio of failed paired attempts
to all paired attempts. Consequently, these cells quantify an abstract bounded-score
stress DGP; they do not estimate production-workflow operating characteristics.

For the estimator's declared city weighting, let qC, qR and qJ be the weighted category
probabilities and let d be the desired post-penalty mean improvement. Then

    A = 1 - qJ - (qC + qR)/2
    B = (qR - qC)(1 - b)
    mean(E*) = (d - B)/A
    nu = mean(E*)/(1 - tau).

The constructor solves this expression independently for the minimum-important-effect
boundary and target alternative, binds the constants to canonical scenario bytes and
checks their complete Brier support. For b=0.5, qC=0.1, qR=0.2 and qJ=0.1, A=0.75 and
B=0.05. With tau=0.25, desired improvements 0.1 and 0.2 give non-tie locations 4/45 and
4/15.

## UNKNOWN endpoint mechanism

The only v0.1 handling rule is CURRENT_SCORE_BRIDGE_BLOCK_ANY_UNKNOWN. A cluster's
UNKNOWN probability is the sum of a city-scaled base probability and a nonnegative
slope times the absolute successful-pair improvement. Its full support must remain at
most one.

If any parent-cluster endpoint is UNKNOWN, the complete requested replicate is
non-evaluable for both methods. It contributes no diagnostic pass to the all-requested
rate and is excluded, with an explicit denominator, from the evaluable-conditional
rate. The laboratory separately reports the pre-UNKNOWN unconditional estimator used to
check DGP calibration and the complete-case estimator after replicate blocking.

When the UNKNOWN slope is positive, complete-case selection depends on the generated
improvement. The calibrated unconditional mean is then not the complete-case conditional
truth. Such cells are labelled outcome-dependent UNKNOWN selection stress diagnostics;
they are never labelled reference type-I error or power, even when the dependence model
is otherwise matched. With zero slope, a nonzero base UNKNOWN probability is outcome-
independent and does not trigger this particular downgrade unless an UNKNOWN-free
replicate has zero support. Support is evaluated separately for the boundary and target
arms from the structural-tie mass and the full non-tie improvement interval. This catches
both a city-scaled base probability of one and a deterministic nonzero improvement whose
MNAR term makes UNKNOWN probability identically one. A zero-support arm has no defined
complete-case estimand and every complete-case reference role is explicitly suppressed.
The scenario also records, per arm, whether positive support is certified over the full
generated-improvement support; cases that are neither certified positive nor certified
zero remain non-reference selection stresses.

Pooled parent-event UNKNOWN and failure proportions have no binomial-interval claim.
Their uncertainty is evaluated from inference-weighted rates computed once per
independent Monte Carlo replicate. The replicate-level any-UNKNOWN probability retains a
Wilson interval because requested replicates are independent. The mutually exclusive
failure ledger and UNKNOWN-by-failure cross-table are required to close exactly.

## Dependence structure

The dependence-analysis mode has no default.

- Parent-cluster inference with zero city-shared scale requires
  MATCHED_REFERENCE_STRUCTURE.
- Parent-cluster inference with a positive city-shared scale requires
  KNOWN_CITY_DEPENDENCE_IGNORED_STRESS_TEST.
- City inference uses one city mean per outer row and requires
  MATCHED_REFERENCE_STRUCTURE.

Under a known mismatch, no reported rate contains a type-I-error or power role. It is a
dependence-misspecification stress diagnostic only. Even under a matched structure and no
outcome-dependent UNKNOWN selection, v0.1 reports only synthetic-DGP ungated rejection
diagnostics and reliability-gated workflow-pass diagnostics. No rate receives a
production F-H1 reference type-I-error or power role because the production failure
hierarchy and the composite-null/alternative effect grid are not implemented.

CR1 and WCR can have different evaluability sets: CR1 requires positive empirical
standard error, whereas WCR requires nonzero restricted scores. Their method-specific
conditional rates are therefore not directly comparable. The result reports a separate
intersection-of-evaluable-replicates comparison; when that intersection is empty, its
rates are null and its role is explicitly not applicable. All-requested rates remain
comparable because they share the requested-replicate denominator.

## Random streams and machine identity

The scenario binds NumPy PCG64 and exactly four SeedSequence children:

    boundary DGP, boundary WCR, target DGP, target WCR.

One WCR seed coordinate is consumed for every requested replicate, including a replicate
later blocked by UNKNOWN, so the bootstrap stream remains attached to the requested
replicate index. Scenario, source-code, design-plan, caller environment and live
Python/NumPy/SciPy/platform/machine/architecture identities enter canonical bytes.

A changed environment creates a separate experiment. Same-seed execution on another
machine is a deterministic reproducibility copy, not an independent Monte Carlo sample.
Results from different machines or NumPy/SciPy/BLAS environments remain separate and
must not be concatenated or averaged. The server-specific execution and capacity rules
are recorded in
docs/reproducibility/fh1_finite_cluster_server_execution_v0.1.md.

## Reported operating characteristics

For each arm and method the result records:

- requested, evaluable, UNKNOWN-blocked, insufficient-cluster, degenerate and numerical
  failure counts;
- ungated nominal rejection rates on the all-requested denominator and each method's
  evaluable denominator, with two-sided Wilson intervals and explicit synthetic-DGP
  roles;
- reliability-gated final workflow-pass rates on the all-requested, method-evaluable and
  reliability-eligible-evaluable denominators, separately labelled from test behaviour;
- both ungated rejection and gated pass rates on the common CR1/WCR evaluable
  intersection, with paired both/neither/CR1-only/WCR-only decision counts;
- separate pre-UNKNOWN, complete-case and method-evaluable estimator summaries; in MNAR
  selection-stress cells, complete-case and method summaries do not report calibrated
  bias or RMSE against the unconditional truth and instead report a labelled discrepancy
  from that pre-UNKNOWN truth;
- estimator mean, bias, RMSE and Student-t Monte Carlo intervals across independent
  replicates where a calibrated reference truth exists, including an interval for RMSE
  obtained by applying a square-root transform to the Student-t interval for mean squared
  error;
- CR1 one-sided-bound coverage with its actual evaluable denominator;
- descriptive pooled endpoint counts, inference-weighted replicate-level candidate,
  comparator, joint-failure and UNKNOWN rates, plus the exact failure/UNKNOWN cross-ledger;
- reliability-eligible, nominal statistical-pass, final pass and reliability-suppressed
  pass counts so that failure-gate effects are distinguishable from test behavior; and
- common-WCR theoretical grid-floor counts, sampled-sign standard error, Clopper-Pearson
  interval half-width and both ungated p-value and reliability-gated final-decision
  instability. The laboratory confidence level is prospectively fixed at 99%. For the
  complete family of two arms times the requested replicate count, every sampled-WCR
  interval uses the Bonferroni pointwise level `1 - 0.01/(2R)`, so the conjunction of
  stability decisions has at least 99% familywise confidence.

WCR one-sided confidence-bound inversion is not implemented. Therefore WCR coverage is
always null and no WCR coverage or interval-validity claim is allowed.

Numerical adequacy uses interval half-widths at the prospectively fixed 99% confidence
level, not a mixture of interval half-widths and one-standard-error quantities. Its
registry includes
all reported Wilson rates, all required Student-t mean and RMSE summaries, and sampled-
WCR Clopper-Pearson uncertainty. Any required interval that is undefined (including a
single-replicate Student-t interval) fails closed. Every method's two-sided Wilson lower
bound for its evaluability probability must be at or above the declared minimum; the
plug-in fraction alone is insufficient. Any algorithm-level numerical failure is an
independent hard failure and is counted once per failed joint CR1/WCR call; method
unavailability caused by that call is reported separately. A sampled-WCR interval may cross alpha without destabilizing the final workflow decision
when the reliability criterion already fixes that replicate to no pass, but this cannot
hide uncertainty in the intrinsic test. Any ungated p-value decision instability is now
a hard numerical-adequacy failure; final workflow instability is additionally reported.
Even if all numerical checks pass, scientific_design_passed remains false and no
automatic method or sample-size recommendation is emitted.

## Canonical replay and verification

A scenario retains every normalized factory input behind an immutable mapping. The
explicit scenario validator rebuilds the complete canonical scenario and compares bytes
and digest. The result retains its exact scenario object; explicit result validation
first validates the scenario, reruns both DGP and WCR streams, and requires complete
canonical-byte and digest equality. Rehashing a changed calibration or method count does
not pass explicit replay.

Public canonical-bytes loaders now close the same-runtime cross-process boundary. A
scenario loader requires both the exact canonical compute-environment record and an
independently retained expected scenario SHA-256 from the execution manifest. It rejects
duplicate JSON object keys at any depth, verifies the manifest digest and live runtime
identity, reconstructs every factory parameter, rebuilds the scenario and requires byte
equality. A result loader likewise requires the manifest's expected result SHA-256,
binds a fully validated scenario, reruns both complete arms and requires byte equality
before returning a new factory object. Ordinary result accessors also verify the hidden
scenario binding. Noncanonical bytes, duplicate keys, a wrong environment record, a
different scenario, a substituted but self-consistent scenario and a canonical rehash
of changed method results all fail closed.

The loaders deliberately do not pretend that a different runtime is the same experiment.
Caller-supplied identities are bound but cannot prove where an expected digest came from.
The server execution manifest must independently retain design, scenario-source,
simulation-code, seed and environment-neutral scenario-configuration identities; the
runner must recompute every locally observable source/code identity and reject any
mismatch. Environment identity legitimately changes raw scenario/result bytes across
machines. A manifest-loaded semantic projection remains transport-only until source
replay or an independently verified machine-bound receipt promotes it, and no comparison
may pool Monte Carlo replicates.

The focused tests are in
tests/evaluation/test_fh1_finite_cluster_power_lab.py. They cover analytic parent/city
calibration, all failure-category supports, zero complete-case support, MNAR selection-role
downgrade, pre-UNKNOWN versus complete-case summaries, unequal-city reliability
weighting, empty and nonempty common-evaluable intersections, single-replicate precision
failure, complete uncertainty-registry maxima, fixed-99% Bonferroni familywise sampled-WCR
uncertainty and decision stability, evaluability-interval and unique numerical-failure
refusal, per-replicate workload refusal, matched/mismatched dependence roles, city outer
inference, canonical roster ordering, seed/environment identity, factory immutability,
manifest-digest binding, duplicate-key rejection, a real clean-Python-process
scenario/result round trip, wrong-environment/wrong-scenario and rehashed artifact
tampering, exact input types and the WCR alpha grid.

## Remaining blockers

This implementation is sufficient to run a design-blind synthetic scenario roster, but
not sufficient to select the final F-H1 method. Before method selection, the project
still requires:

1. a production-matched city-to-parent-to-event-to-repeat/attempt generator that reuses or
   differentially verifies the real score-bridge aggregation and global paired-attempt
   failure gate;
2. a preregistered effect grid containing the boundary, near-boundary interior null,
   no-improvement and harm cells plus at least two scientifically relevant alternatives;
3. a prospectively fixed plausible and worst-case scenario roster, seed map, simultaneous
   error-control rule, coverage, power and tie-breaking criteria;
4. clean-process runtime and peak-memory benchmarks on every intended server class;
5. test inversion if WCR confidence-bound coverage is required;
6. adequate independent cities for any city-population claim;
7. an independently reviewed CPU-only runtime closure and manifest-bound server runner;
   and
8. successful environment-separated replication without cross-machine Monte Carlo
   pooling.

The persistent status is synthetic diagnostic only, non-authorizing and method-unfrozen.