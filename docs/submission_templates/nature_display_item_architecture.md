# Nature Article result-neutral display-item architecture

> Preparation scaffold — do not submit. It defines scientific questions and
> data requirements but contains no observations, estimates, comparisons, or
> findings. Remove every instructional field before any material is submitted.

## Shared figure requirements

- Prepare main figures at 89 mm or 183 mm width and no more than 170 mm height.
- Use RGB, accessible colours, non-colour cues, and editable Arial or Helvetica
  text at the final display size.
- Keep each legend below 250 words during initial preparation. Define every
  panel, symbol, line, interval, scientific sampling unit, and exact sample size.
- Plot event-cluster and city-level evidence where possible. Do not present time
  steps, vehicles, sensor intervals, optimization repeats, random seeds, or
  computing devices as independent scientific samples.
- Use the source observations behind each panel rather than values read from an
  image. Every plotted value must correspond to a Source Data row.
- Keep observational, simulation, and intervention evidence visually distinct.
- Retain unknown outcomes and method failures in the relevant denominators.

## Main Figure 1 — Local supply loss and directed spillback cascade

Scientific purpose: define the road-traffic phenomenon, prospective time origin,
independent cascade outcome, and finite-amplitude physical question without
asserting that a cascade boundary exists.

| Panel | Scientific question | Required input | Scientific unit | Uncertainty or error reporting | Minimum Source Data fields |
|---|---|---|---|---|---|
| a | Where does a localized road-supply loss act within lanes, movements, junctions, and signal phases? | Road geometry, lane-to-lane turns, signal timing, event location and extent | Road site and independently eligible event | Spatial resolution, location ambiguity, unavailable elements | `city_id`, `site_id`, `event_cluster_id`, `event_id`, `road_element_id`, `movement_id`, `event_category`, `location_resolution` |
| b | What information was available at the prediction origin? | Source event time, receipt time, research availability time, issue time, field availability | Parent event cluster | Clock offset, reporting delay, missing field state | `event_cluster_id`, `source_event_time_utc`, `receipt_time_utc`, `available_time_utc`, `issue_time_utc`, `field_name`, `availability_state` |
| c | Did independently measured spillback traverse distinct upstream junction boundaries within the observation horizon? | Queue or occupancy observations, signal phases, turning connectivity, independent adjudication | Parent event cluster | Adjudicator agreement, evidence-family conflict, unknown outcome state | `event_cluster_id`, `boundary_id`, `boundary_order`, `first_crossing_time_utc`, `blockage_duration_seconds`, `outcome_state`, `evidence_source_family` |
| d | How do finite perturbation size and feedback feasibility relate to the observed propagation response? | Perturbation dose, traffic state, remaining storage, feasible traffic-signal actions, propagation response | Parent event cluster for empirical evidence; independently generated road-traffic scenario for simulation-only evidence | Interval estimate, numerical resolution, model discrepancy | `event_cluster_id`, `scenario_id`, `perturbation_measure`, `response_measure`, `feedback_feasibility_measure`, `evidence_type`, `uncertainty_lower`, `uncertainty_upper` |
| e | Which negative controls or counterexamples challenge the proposed physical interpretation? | Reversed propagation directions, unaffected corridors, non-event periods, alternative physical explanations | Event cluster or independently generated road-traffic scenario | False-positive measure, missingness, failed computation | `negative_control_id`, `event_cluster_id`, `scenario_id`, `control_type`, `expected_direction`, `observed_measure`, `failure_reason` |

## Main Figure 2 — Physics-informed measurement from sparse observations

Scientific purpose: assess marginal predictive distributions for road-traffic
state, local supply-loss severity, and recovery trajectory under the same
issue-time information.

| Panel | Scientific question | Required input | Scientific unit | Uncertainty or error reporting | Minimum Source Data fields |
|---|---|---|---|---|---|
| a | What road-traffic information is observed, missing, delayed, or asynchronous at issue time? | Detector, probe, connected-vehicle, signal, and event-report observations with availability times | Parent event cluster | Coverage fraction, delay distribution, missingness category | `event_cluster_id`, `sensor_id`, `road_element_id`, `measurement_name`, `measurement_time_utc`, `available_time_utc`, `availability_state`, `missingness_reason` |
| b | How are traffic conservation, junction constraints, event severity, and recovery represented by each method family? | Method inputs and mathematical operators | Not applicable for a conceptual panel; link every quantitative annotation to an event cluster | Annotation source and scope | `method_family`, `input_group`, `physical_constraint`, `output_component`, `annotation_source` |
| c | How do marginal predictive distributions compare with independently measured values for each semantic component? | Predictive quantiles or samples and independent measurements | Parent event cluster after collapsing intervals and computational repetitions | Predictive interval, missing truth, failed prediction | `event_cluster_id`, `component_name`, `road_element_id`, `prediction_time_utc`, `forecast_horizon_seconds`, `method_family`, `predictive_probability`, `predicted_value`, `observed_value`, `measurement_unit`, `failure_reason` |
| d | How does each method compare on component-level marginal proper scores under common scaling? | Component scores for pure physics-informed, hybrid, reference-assimilation, and data-only methods | Parent event cluster | Cluster interval, city heterogeneity, failed-score treatment | `city_id`, `event_cluster_id`, `component_name`, `method_family`, `comparator_name`, `marginal_score`, `component_scale`, `analysis_weight`, `uncertainty_lower`, `uncertainty_upper` |
| e | Are marginal coverage, abstention, and computational latency adequate for the stated task? | Prediction intervals, observed values, abstention flags, elapsed prediction time | Parent event cluster | Cluster interval, tail latency, unevaluable event count | `city_id`, `event_cluster_id`, `component_name`, `method_family`, `coverage_indicator`, `abstention_indicator`, `latency_milliseconds`, `evaluable_indicator`, `failure_reason` |

Marginal scores cannot support a claim about cross-component posterior
dependence. A multivariate claim would require a separately justified
multivariate scoring analysis.

## Main Figure 3 — Prospective prognosis and cross-city transportability

Scientific purpose: evaluate cascade prognosis at the parent-event-cluster
level, preserve unknown states, and show city-specific transportability without
inferring population-wide generality from a small city set.

| Panel | Scientific question | Required input | Scientific unit | Uncertainty or error reporting | Minimum Source Data fields |
|---|---|---|---|---|---|
| a | How are event eligibility, issue-time cascade state, and follow-up outcome determined? | Complete candidate-event list, independent eligibility evidence, issue-time state, follow-up outcome | Candidate event for screening; parent event cluster for prognosis | Counts and reasons for each unknown or exclusion state | `city_id`, `candidate_event_id`, `event_cluster_id`, `eligibility_state`, `issue_time_cascade_state`, `follow_up_outcome_state`, `exclusion_reason`, `unknown_reason` |
| b | Does the candidate prognosis improve a proper probability score relative to each comparator within each city? | Candidate and comparator probabilities with independent binary outcomes | Parent event cluster | Paired city-specific interval, missing-outcome sensitivity | `city_id`, `event_cluster_id`, `method_name`, `comparator_name`, `predicted_probability`, `observed_binary_outcome`, `candidate_score`, `comparator_score`, `paired_score_difference`, `uncertainty_lower`, `uncertainty_upper` |
| c | Are predicted probabilities calibrated within the supported probability range? | Raw event-cluster probabilities and outcomes | Parent event cluster | Confidence band, sparse-bin warning, calibration slope and intercept uncertainty | `city_id`, `event_cluster_id`, `method_name`, `predicted_probability`, `observed_binary_outcome`, `calibration_group`, `calibration_weight` |
| d | Does the prognosis provide useful warning time or decision utility under specified action thresholds? | Issue time, first qualifying boundary time, predicted probability, action threshold, utility inputs | Parent event cluster | Interval estimate and unknown-outcome sensitivity | `city_id`, `event_cluster_id`, `issue_time_utc`, `first_qualifying_boundary_time_utc`, `warning_time_seconds`, `decision_threshold`, `utility_component`, `utility_value` |
| e | Do effects change with city, road morphology, sensing, event type, or negative-control setting? | City-specific estimates and prospectively defined modifiers | Parent event cluster, summarized within city | Interaction interval, influence of small city counts, reversal indicator | `city_id`, `event_cluster_id`, `modifier_name`, `modifier_value`, `paired_score_difference`, `negative_control_indicator`, `uncertainty_lower`, `uncertainty_upper` |

## Main Figure 4 — Traffic signal intervention and resilience outcomes

Scientific purpose: separate assignment, exposure, direct operating outcomes,
soft harms, hard signal-control safety outcomes, and uncertainty about rare
operational risk.

| Panel | Scientific question | Required input | Scientific unit | Uncertainty or error reporting | Minimum Source Data fields |
|---|---|---|---|---|---|
| a | How are traffic-signal strategies assigned, and how can neighbouring traffic receive spillover exposure? | Assignment unit, strategy, comparator, road connectivity, exposure mapping, fallback rule | Assigned traffic-control cluster | Assignment balance, adherence, fallback occurrence | `city_id`, `assignment_cluster_id`, `strategy_name`, `comparator_name`, `assignment_time_utc`, `exposure_category`, `adherence_measure`, `fallback_indicator` |
| b | What is finite-horizon traffic delay per demand determined before treatment? | Attempted demand, trip timing, free-flow travel time, entry and exit state, follow-up | Assigned traffic-control cluster; trips contribute within cluster | Censoring or lower-bound treatment for unentered and unfinished trips | `assignment_cluster_id`, `trip_id`, `scheduled_attempt_time_utc`, `entry_time_utc`, `exit_time_utc`, `free_flow_travel_time_seconds`, `follow_up_state`, `finite_horizon_delay_seconds`, `attempted_demand_weight` |
| c | What is the intention-to-treat contrast for direct operating outcomes and spillover? | Cluster assignment, exposure, cluster outcome, baseline covariates | Assigned traffic-control cluster | Randomization-aware or design-appropriate interval, cluster dependence | `city_id`, `assignment_cluster_id`, `assigned_strategy`, `exposure_category`, `cluster_outcome`, `analysis_weight`, `effect_component`, `uncertainty_lower`, `uncertainty_upper` |
| d | Are soft harms compatible with the prospectively specified non-inferiority margins? | Queue imbalance, pedestrian delay, transit delay, emergency delay, other specified harms | Assigned traffic-control cluster | Margin, one-sided interval, missing outcome | `assignment_cluster_id`, `soft_harm_name`, `soft_harm_value`, `comparison_value`, `noninferiority_margin`, `uncertainty_lower`, `uncertainty_upper`, `missingness_reason` |
| e | Were hard safety events observed, and what upper risk is compatible with the target operating population? | Five hard safety outcomes, exposure denominator, dependence unit, target operating population | Prospectively specified independent cluster or exposure unit | One-sided risk interval; no substitution of simulation coverage for operating risk | `assignment_cluster_id`, `hard_safety_endpoint`, `event_observed`, `exposure_unit`, `exposure_amount`, `target_population`, `risk_estimate`, `risk_upper_bound`, `fallback_indicator` |

## Main Figure 5 — Applicability and failure boundaries

Scientific purpose: show where the mechanism and measurement methods are
informative, where pure physics-informed learning is or is not necessary, and
where transportation or numerical conditions limit interpretation.

| Panel | Scientific question | Required input | Scientific unit | Uncertainty or error reporting | Minimum Source Data fields |
|---|---|---|---|---|---|
| a | Which road morphology, demand, event severity, signal operation, and sensing conditions are represented? | Site and event descriptors | City and parent event cluster | Sampling coverage and missing descriptors | `city_id`, `site_id`, `event_cluster_id`, `network_morphology_measure`, `demand_measure`, `event_severity_measure`, `signal_operation_measure`, `sensor_coverage_measure` |
| b | Is a pure physics-informed neural network necessary relative to hybrid and reference methods for the same measurement task? | Same-information, same-resource method comparisons | Parent event cluster | Paired interval, method failure, city heterogeneity | `city_id`, `event_cluster_id`, `method_family`, `comparator_name`, `component_name`, `marginal_score`, `latency_milliseconds`, `failure_reason`, `uncertainty_lower`, `uncertainty_upper` |
| c | What accuracy, calibration, latency, and resource trade-offs distinguish strong comparators? | Prospective method measurements under common conditions | Parent event cluster for scientific performance; paired task for resource measurement | Joint uncertainty and non-dominated set sensitivity | `task_id`, `event_cluster_id`, `method_name`, `performance_measure`, `calibration_measure`, `latency_milliseconds`, `processor_time_seconds`, `accelerator_time_seconds`, `memory_megabytes` |
| d | Do paired computing conditions change a scientific effect or decision? | Identical scientific inputs evaluated across processor, accelerator, operating system, simulator, and numerical-library conditions | Paired scientific input unit | Equivalence interval, unit-level difference, unexplained divergence | `pair_id`, `event_cluster_id`, `computing_condition_name`, `method_name`, `scientific_measure`, `paired_difference`, `equivalence_lower`, `equivalence_upper`, `divergence_reason` |
| e | Which failures, unknown outcomes, or transport limitations bound the claims? | Complete event and method-failure accounting | Parent event cluster and city | Failure proportion, unknown proportion, influence analysis | `city_id`, `event_cluster_id`, `failure_category`, `unknown_category`, `method_name`, `included_in_primary_analysis`, `sensitivity_measure`, `transport_limitation` |

## Extended Data routing

Use at most ten display items, and include only items supported by completed
scientific evidence. Each item must be cited in the main text.

| Planned item | Scientific role | Source Data requirement |
|---|---|---|
| Extended Data Figure 1 | Event screening, eligibility, and unknown-state flow by city | Candidate-event accounting with one row per screened event |
| Extended Data Figure 2 | Endpoint adjudication examples and inter-rater reliability | De-identified ratings and evidence-family indicators |
| Extended Data Figure 3 | Traffic-flow and junction falsification cases | Scenario inputs, reference solutions, conservation errors, and failure states |
| Extended Data Figure 4 | Observation timing, missingness, and sensing coverage | Raw availability-time and missingness descriptors |
| Extended Data Figure 5 | Comparator definitions and common-information assessment | Method-level inputs, resource measures, and event-cluster outputs |
| Extended Data Figure 6 | Detailed component calibration and abstention | Raw predictive distributions, observations, and abstention indicators |
| Extended Data Figure 7 | City and road-morphology heterogeneity | Event-cluster estimates and prospectively specified modifiers |
| Extended Data Figure 8 | Traffic-signal fallback and safety diagnostics | Cluster exposure and all soft and hard safety outcomes |
| Extended Data Figure 9 | Paired computing-condition sensitivity | Paired inputs, scientific outputs, and condition descriptors |
| Extended Data Figure 10 | Failure, unknown-outcome, and transport sensitivity | Complete failure and unknown-state accounting |

## Supplementary Information routing

- **Supplementary Methods:** event ascertainment, endpoint adjudication,
  observation timing, traffic-flow equations, physics-informed learning,
  comparator implementation, missing-data methods, causal design, and computing
  sensitivity.
- **Supplementary Tables:** site characteristics, event definitions, method
  inputs, sampling-unit definitions, effect measures, sensitivity analyses, and
  complete numerical estimates unsuitable for a compact main table.
- **Supplementary Equations:** conservation laws, junction coupling,
  finite-amplitude response, feedback feasibility, proper scores, and causal
  estimands.
- **Supplementary Discussion:** alternative physical explanations,
  transportability, method failure, and limits of observational, simulation,
  and intervention evidence.
- **Supplementary Notes:** technical definitions that do not belong in the main
  text or Methods.
- Route ordinary additional figures to Extended Data rather than Supplementary
  Information. Use separate files only for Supplementary Data, video, audio, or
  their legends when scientifically necessary.

## Source Data companion files

- `nature_source_data_empty.csv` is a header-only union schema. Its columns
  comprise the common lineage fields and every unique field listed for the 25
  Main Figure panels above. Populate it only with real, checked scientific
  observations or derived values.
- For the completed Source Data package, export the applicable columns by
  Figure and panel. Retain the stable common lineage fields, but omit fields
  that are structurally inapplicable to that panel instead of producing a
  monolithic table of unexplained empty cells.
- Preserve a stable row identifier for each reported value and include the
  scientific sampling unit, method, endpoint, uncertainty, and missingness
  fields needed to reconstruct the panel. Every blank value in an applicable
  column must be accompanied by an explicit applicability state or a specific
  missingness, unknown-outcome, exclusion, or failure reason.
- Keep `source_event_time_utc`, `receipt_time_utc`, `available_time_utc`, and
  `issue_time_utc` as four distinct clocks. The generic `time_utc` lineage
  field does not replace any of them.
- Computing devices, operating systems, random seeds, optimization repeats,
  and repeated evaluations are not independent scientific samples. Link paired
  computing-condition records with `pair_id` and do not use them to inflate a
  scientific sample size.
- Provide separate human-readable field definitions and units with the completed
  Source Data package.
- Do not add illustrative rows, synthetic values, or copied plot coordinates to
  an empty Source Data file.
