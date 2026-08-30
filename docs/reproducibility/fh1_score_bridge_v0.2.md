# F-H1 landmark-to-parent-cluster Brier evidence bridge v0.2

> Internal reproducibility record only. This is not manuscript or Supplementary
> Information text, does not report study outcomes, and does not authorize a scientific
> claim or confirmatory analysis.

## Scientific role

`src/cascade_pinn/evaluation/fh1_score_bridge_v02.py` connects the revision-aware F-H1
landmark risk set to a binary spillback-propagation prognosis score. It retains the full
screened-event audit roster, requires exact follow-up and prediction coverage for every
admitted event, and emits one equally weighted Brier-score row per parent traffic-event
cluster.

The candidate-minus-comparator contrast is beneficial when negative. This module stops at
the parent-cluster score rows. It deliberately supplies no standard error, confidence
interval, hypothesis test, finite-cluster correction, or cross-city population claim.

## Revision-aware landmark lineage

Every bridge build replays the complete v0.2 landmark input rather than accepting a list of
caller-selected events. The input includes:

- the complete screened-event manifest;
- the first qualifying source revision and its event time `t0`;
- the latest source revision available as of the event-specific issue time;
- the issue-time snapshot-selection receipt and its immutable record universe;
- the issue-time cascade assessment and other prospective-rule assessment; and
- the resulting admitted, excluded, technical-hold, or scientific-unknown disposition.

Only `ADMITTED` rows receive endpoint and prediction records. All other dispositions remain
in the score-bridge manifest, so they cannot disappear through complete-case filtering.

## Frozen road-location to graph-origin crosswalk

The bridge requires one canonical road-location-to-endpoint-graph bundle. Its registry rows
bind the frozen road location, city, road-network/map identity, endpoint graph, mapped
origin vertices, source identity, and observed/received/available clocks. A per-event
receipt additionally binds the first qualifying event origin, landmark record, eligibility
assessment, and the reissued sealed graph origin.

The registry must equal the exact receipt-referenced research-use set: unused rows and
missing admitted-event receipts are rejected. This proves internal structural consistency;
it does not prove that the external geographic crosswalk or road-network map is correct or
complete.

## Prediction execution policy and information time

Information time and execution time are intentionally distinct. For every prediction cell:

- `forecast_origin_at` must equal the event-specific issue time and therefore defines the
  permitted information cutoff;
- `prediction_executed_at` is the caller-declared model execution time; and
- `caller_declared_sealed_at` is the caller-declared artifact sealing time, with
  `issue <= executed <= sealed`.

One factory-issued execution policy is bound through every sealed prediction, the manifest,
and the parent-cluster evidence artifact. It selects exactly one of two regimes:

- `PROSPECTIVE_LIVE_ISSUE_TIME`, with explicit maximum execution and sealing latencies from
  the issue time; or
- `RETROSPECTIVE_AS_OF_RECONSTRUCTION`, for which live operational-latency thresholds are
  not applicable.

The two regimes cannot be pooled in one score artifact. A different policy identity also
requires a separate artifact. These clocks and modes are caller declarations, not an
external timestamp, prospective-registration receipt, outcome-blinding certificate, or
proof that hindsight information was inaccessible.

## Sealed paired-prediction identity

Each event-by-algorithmic-repeat cell carries a factory-issued paired-prediction record. Its
canonical bytes and digest bind:

- event, parent event cluster, repeat, issue time, information cutoff, execution clocks,
  and execution-policy identity;
- score design, method pair, candidate method, comparator method, and repeat roster;
- landmark, eligibility, snapshot, road graph, sealed graph origin, endpoint parameters,
  evidence-family registry, and location-crosswalk lineage;
- the single compute-environment record identity; and
- the complete candidate and comparator `ProbabilityResult` payloads and digests.

The score bridge reconstructs the expected sealed bytes from the validated dependencies.
Keeping the seal while swapping arms, events, repeats, clocks, methods, results, or
information-regime identities is rejected. The legacy probability-result receipt itself
does not intrinsically authenticate a prediction method or external execution system, so
prediction provenance remains externally unverified.

## Endpoint, failure, and unknown-state rules

Every admitted event must have exactly one spillback endpoint record. Every admitted
event-by-repeat cell must have exactly one candidate/comparator prediction pair, and result
receipts are globally unique within the artifact.

The binary endpoint is scored only for `YES` or `NO`. `UNKNOWN` remains visible in the audit
manifest and blocks parent-cluster Brier materialization until a prospectively specified
primary unknown-outcome strategy exists. A failed prediction receives the common worst
binary Brier loss of one. The artifact separately records candidate-only, comparator-only,
and joint failures and enforces the decomposition identities

```text
candidate failures  = candidate-only failures  + joint failures
comparator failures = comparator-only failures + joint failures.
```

## Equal-weight aggregation

For each method, the bridge applies the registered order:

```text
probability -> binary Brier loss
             -> equal mean across algorithmic repeats within event
             -> equal mean across events within parent traffic-event cluster
             -> exactly one row per parent traffic-event cluster.
```

Algorithmic repeats never increase scientific sample size. The exact repeat roster applies
to every admitted event, and the artifact enforces
`paired_attempt_count = event_count * repeat_count` for every parent cluster.

## Compute-environment separation

Every endpoint and prediction cell must bind the same exact raw compute-environment record
as its enclosing artifact. Results carrying another environment identity are rejected from
that artifact. Outputs from different CPU, GPU, operating-system, numerical-library, or
simulator configurations must remain separate environment-specific sensitivity results;
machine count does not increase the number of independent traffic events.

The current bridge verifies raw-byte identity only. It does not yet establish that those
bytes truthfully or completely describe the executing machine and numerical stack.

The declared event, prediction-cell, and canonical-byte limits are defensive rejection
ceilings, not validated throughput claims. Before production execution, a clean-process
benchmark must measure wall time and peak memory across the planned event, repeat, road-graph,
and crosswalk sizes; the present small synthetic fixture cannot justify extrapolation to
the hard ceilings.

## Remaining scientific blockers

Before F-H1 can support a submission-level confirmatory claim, the study still requires
independent external verification or prospective fixation of:

- source-census completeness and event ascertainment;
- the road-location-to-graph crosswalk and endpoint adjudication;
- prediction execution chronology, method authenticity, and outcome blinding;
- the candidate/comparator method pair, repeat estimand, failure penalty, and unknown-state
  primary strategy;
- parent-event-cluster assignment and the intended city-level inference population; and
- a finite-cluster inference method whose boundary error, coverage, and power are adequate
  under the final urban-traffic dependence structure.

## Focused verification

`tests/evaluation/test_fh1_score_bridge_v02.py` covers the complete happy path, retained
unknown endpoints, failed-prediction accounting, arm and cross-repeat substitution,
pre-issue clocks, duplicate cells and receipts, rehashed method/result/information-regime
changes, unused crosswalk rows, endpoint and repeat-cell exact coverage, endpoint- and
prediction-side mixed compute environments, mixed execution regimes, rehashed execution
policy replacement, and live execution/sealing clock boundaries. The batch seal issuer and
per-call validated indexes avoid repeating the complete landmark and crosswalk replay for
every algorithmic-repeat cell; all persistent caches remain forbidden.

A larger hand-calculated fixture with at least three events in two parent traffic-event
clusters remains required before production scoring. It must exercise unequal event counts,
asymmetric probabilities, candidate-only/comparator-only/joint failures, and
event-to-crosswalk-row mismatches.
