# F-H1 production-hierarchy effect-grid prototype rejection (2026-08-31)

> Internal reproducibility and scientific-method audit only. This record is not
> submission material and authorizes no scientific claim, method choice or sample size.

## Decision

The uncommitted `fh1_production_hierarchy_effect_grid` prototype and its tests were
removed after independent review. Passing deterministic and differential unit tests did
not make the prototype a valid finite-cluster operating-characteristic experiment.

## Blocking findings

1. The six-cell simulation path generated local paired-attempt dataclasses and used a
   duplicated local aggregation implementation. It did not route those generated data
   through the production sealed-prediction factories,
   `materialize_parent_cluster_brier_v02`, and
   `evaluate_fh1_parent_cluster_inference_candidates_v01`. A separate one-event fixture
   exercised the production functions, but was not bound to any six-cell simulation
   result. Consequently the prototype could not estimate type-I error, coverage, power
   or evaluability of the production inference path.
2. A random city effect was shared by multiple parent-event clusters while the artifact
   unconditionally described parent-event clusters as the scientific inference units.
   This induces marginal dependence between parent clusters within a city and violates
   the reference structure needed by parent-cluster sign-flip, WCR and CR2 candidates.
3. Setting the city random-effect scale to zero would not by itself fix independence.
   Each Monte Carlo replicate used its complete realized latent-probability roster to
   solve a shared candidate forecast offset. That oracle conditional calibration couples
   otherwise distinct parent clusters and mechanically recovers the target conditional
   mean.

## Elements retained as redesign requirements

- Prospective cells must include the composite-null boundary, an interior near-boundary
  null, zero improvement, candidate harm and at least two scientifically meaningful
  alternatives.
- Repeats are reduced within traffic events and events within parent-event clusters.
  Machines, seeds, Monte Carlo replicates, events, repeats and attempts never increase
  scientific sample size.
- Candidate failure eligibility uses candidate failures divided by all paired attempts;
  it is not an equal-parent-cluster proxy.
- Effect cells use common random numbers, while cross-machine Monte Carlo pooling remains
  forbidden.
- Synthetic design code cannot accept observed F-H1 outcomes or choose cells, methods or
  sample size from realized confirmatory evidence.

## Required replacement architecture

For every prospectively registered Monte Carlo replicate, generate endpoint and failure
randomness once. Each fixed effect cell must then pass through the public probability
result factories, sealed paired-prediction records, the production score-bridge manifest,
`materialize_parent_cluster_brier_v02`, and
`evaluate_fh1_parent_cluster_inference_candidates_v01`. The production evidence and
inference artifacts, rather than a local duplicate aggregation, are the only authoritative
inputs to evaluability, type-I-error, coverage and power summaries.

The matched parent-cluster reference design must use forecast parameters fixed before the
replicate is generated, obtained analytically, by deterministic integration or from an
independent calibration sample. It must remove shared random city effects and assign
independent random streams by parent cluster. A separate sensitivity design may introduce
shared city effects, but must either use city-level/hierarchical inference or explicitly
label parent-cluster analysis as dependence misspecification. City-level inference uses
the number of cities, not the number of parent clusters, as its scientific sample size.

## Verification record

Before rejection, the prototype passed Ruff formatting/linting and five deterministic
tests, including a one-event production differential fixture. Those results verified
software invariants only and are intentionally not retained as evidence of statistical
validity. Independent review classified the missing production-path integration and
dependence-unit mismatch as blocking findings.
