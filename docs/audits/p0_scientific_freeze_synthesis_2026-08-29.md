# P0 scientific-freeze synthesis — 2026-08-29

Status: `DRAFT CANDIDATES / ZERO-OUTCOME DESIGN / NOT A G0 OR GP0 DECISION`

## Outcome

The scientifically defensible primary candidate is an incident-aware prognosis
task, not retrospective incident detection. The prediction clock starts from
the available_at time of the first immutable versioned record that is lawfully
available to the research process and maps the road-supply loss to exactly one
frozen model-conditioning and endpoint-origin location unit. Later geocoding,
finer localization and physical onset reconstructed after the event cannot be
backdated into this `available_at` clock.

The corresponding primary question is whether an independently eligible event
that has not already cascaded at issue time will produce directed,
junction-blocking spillback within a fixed horizon. Sensor-only detection,
incident localization and onset reconstruction remain supporting measurement
tasks. This narrowing removes a major ambiguity in the v2.2 draft: a method
cannot gain apparent lead time by consuming information that was unavailable
at the stated prediction origin.

## Candidate values, not frozen facts

The planning candidates are `tau0 = 5 min`, prediction horizon `H = 20 min`,
and operational follow-up `90 min`. A candidate binary endpoint requires
spillback to traverse at least two distinct physical junction boundaries along
a simple, temporally ordered path in a pre-frozen upstream spillback-influence
graph and obstruct each qualifying boundary for at least five minutes. The
influence graph is derived from lane-to-lane turning connectivity, explicitly
handles merges, diverges and cyclic road networks, and never counts a repeated
boundary twice. No global road-network topological order is assumed. These
values are not frozen and must not be selected using model performance. They
require a locked-evaluation-result-sealed, model-output-blinded endpoint-
development pilot restricted to discovery data and based on message latency,
sensor resolution, operational interpretability, endpoint prevalence and
blinded adjudicator reliability. Pilot events cannot enter locked replication
or confirmatory samples.

The binary endpoint must be established by at least two evidence families,
including at least one spatial-propagation source independent of the candidate
model. Conflicting or insufficient evidence is `UNKNOWN`; it is retained and
reported rather than silently converted to a negative or removed. An otherwise
eligible event with an unknown endpoint remains in risk-set accounting but has
no valid binary Brier contribution until a prospective missing-outcome or
partial-identification strategy is frozen. Unresolved eligibility remains in
screening-flow accounting but cannot enter the eligible risk set. Event
eligibility is assessed before, and independently of, cascade outcome.

The preferred F-H3 raw operational-outcome candidate is finite-horizon delay
per preassigned or externally measured attempted demand. The numerator starts
at each scheduled demand attempt, uses frozen free-flow trip time and retains
unentered or unfinished demand under a prospectively frozen lower-bound or
censoring rule. The denominator must be fixed before assignment and unaffected
by the traffic-signal policy. The endpoint itself contains no treatment-control
subtraction; that contrast occurs once, in the cluster-level intention-to-treat
estimand. A candidate-model counterfactual is never reference truth.

## Measurement and effect-size candidates

For the multicomponent state–supply-loss–recovery measurement task, the current
falsification candidate is weighted mean marginal CRPS with equal one-third
weights for traffic state, supply loss and recovery. Incident location receives
no primary weight in an incident-aware task because localization is part of the
prospectively available conditioning information. The proposed effect scale is
one minus the ratio of cluster-weighted candidate to comparator CRPS, so its
ten-percent threshold is genuinely relative. Marginal CRPS does not identify
cross-component posterior dependence; any joint-distribution claim would need
a separately frozen multivariate proper score. The relative-improvement and
five-percentage-point coverage candidates remain subject to the final
statistical analysis plan and comparator freeze.

For prospective cascade prognosis, an absolute Brier-score improvement of
0.02 may be used only as an initial power/utility scenario. It requires event
prevalence, operating utility and independent statistical review before it can
become a minimum important effect. The direct operational benefit and harm
noninferiority margin cannot be responsibly chosen without site-specific
traffic-operations, data-owner and safety input.

## Safety boundary

Signal conflicts, minimum-green, yellow-transition, all-red clearance and
emergency-access hard violations have zero tolerance. Benefit cannot compensate
for any such violation. Timeout and out-of-distribution states require a frozen
safe fallback. No document in the repository substitutes for independent
field-control authorization.

## What can and cannot be completed autonomously

The research code can now specify the prospective clock semantics, prohibit
model-defined endpoints, retain unknown endpoint states, separate scientific
units from seeds and machines, and implement fail-closed safety accounting.
It can also prepare schema probes, blinded adjudication materials, power
simulations and equal-budget comparator specifications without accessing
outcomes.

It cannot honestly self-create city commitments, licences, reviewer-access
rights, independent endpoint reliability, traffic-operations utility, safety
margins, or accountable independent signoffs. Those are empirical and
institutional evidence requirements, not software placeholders. Until they
exist, the project remains suitable for development and exploratory
falsification only.

The machine-readable candidate register is
`configs/governance/p0_scientific_decision_candidates_v0.1.yaml`.

## Engineering closure required before formal evidence generation

Three implementation boundaries remain deliberately fail-closed:

1. A typed F-H2 diagnostic now binds the three named marginal blocks, exact
   one-third weights, complete interval/repeat and failure rosters, parent-event-
   cluster collapse, and design/method/metric/failure/score record hashes. It
   remains non-confirmatory because the population, failed score, denominator
   separation and finite-cluster ratio method are not frozen, and its
   deliberately adverse whole-parent failure rule still requires independent review.
2. A typed F-H3 adapter now recomputes only a conditional iid common-p
   cluster-Bernoulli Clopper--Pearson arithmetic reference endpoint from bound
   target-operational exposure and five-endpoint event records.
   It requires exact draft design and method records, a separately bound complete
   stress roster, exact ordered event coverage, and explicit `evaluable: true` /
   `COMPLETE_OBSERVED` fields for operational and stress rows. ITT and soft-harm
   decisions cross-bind both exact source-result records and the common design and
   method identities. These are internal schema/hash assertions only: they do not
   prove external observation completeness or source provenance. The adapter
   deliberately rejects self-asserted model, sampling and freeze evidence and
   does not validate the source analyses. Cluster aggregation does not prove
   between-cluster independence, a common event probability, or representative
   sampling/transport. The reference therefore is not a population-risk upper
   bound, and a numeric threshold comparison is not a safety pass. The
   operational population, risk threshold, dependence structure, exposure
   denominator and confirmatory cluster-aware method remain unresolved; no
   adapter output can authorize an equal-safety conclusion.
3. The portable Python artifact inspection verifies archive integrity and
   installed-record closure but does not yet replay every wheel's
   `Requires-Dist` marker semantics against the declared dependency graph.
   That typed dependency replay is required before the runtime candidate can
   be formally admitted for scientific workloads.

These are software-evidence obligations, not empirical substitutes for the
city, endpoint, power, safety and independent-review evidence listed above.
