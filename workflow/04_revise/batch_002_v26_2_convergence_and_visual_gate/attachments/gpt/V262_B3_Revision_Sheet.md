# Avoidable costs of probing for urban queue spillback

## Round 2 independent revision sheet · v26.2

**Minor revision. All three Round 1 blockers are closed on their scientific merits. Six localized P1 corrections remain. No additional SUMO runs are warranted.**

[Review commit](https://github.com/zhengliang311/NaturePaper_PINN_ST/commit/3ee2c8fc30f4221ba99066b6d0ff4c25a5e5a3b1) · [MS](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/paper/manuscript_v26_nature_cities.md) · [SI](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/paper/supplementary_information_v26.md)

The numbers below refer to the two pinned Markdown files. Add 5 to MS line numbers and 217 to SI line numbers to locate the same text in the uploaded combined file. Both files matched the attachment after normalization. The read-only review used the rendered papers, implementation and archived records. I directly ran all 16 v26 contract test functions and reran the Round 1 check script. Both passed. No simulation, new field reconstruction, Lean build or independent verification of dispatch chronology was performed.

## Closure across the submission

| Location | What is resolved | Remaining revision |
|---|---|---|
| Abstract, MS 5 | Barcelona is simulated. The 60/60 result and sparse SLC responses are explicit. The abstract makes no empirical claim about the value of positive updating. | Prefer positive magnitudes after “saved” or “reduced by”. Identify the 60 histories as Barcelona. |
| Introduction and Fig. 1, MS 7–14 | Three clocks, within-corridor design, traffic-group losses, threshold redundancy and strong comparator are visible. | Match the caption to the more careful panel. Use policy differences in the attribution label. |
| Results §§1–3, MS 20–51 | Archive and policy studies are signposted. The SLC point estimate is correct. | Correct measurement and benchmark labels under P1-C and P1-D. |
| Results §§4–5, MS 55–79 | Paired subgroup comparisons, continuation, policy order, green changes, sensor limitation, adverse outcomes and simultaneous methods are reported. | Apply P1-A, B, E and F. |
| Table 1, MS 81–92 | Original and unseen G−A and G−C, storage response frequency and adverse G−F cells are present. | “Movement-level trade-off” describes the data more precisely than “equity boundary”. |
| Discussion, MS 98–106 | No field intervention or cross-city replication is claimed in the scope paragraph. | Correct the referent of “there” and the attribution to abstention. |
| Methods, MS 112–134 | Frozen horizon, class thresholds, policy rules, shift mechanics and inference families are present. | Preserve exact threshold bounds. State the IPW condition and distinguish the two reconciliation checks. |
| SI dossier and §1, SI 9–54 | Exact proof, model, feature groups, training and calibration, load schedule, local controller and both algorithms are present. | Correct shortened bound and feedback timing. Limit Proposition 30 to the algebra verified. |
| SI S7–S9a, SI 139–198 | Paired and pooled coverage, early and later contrasts, SLC sparse cases and 236-target limit are reported. | Clarify S8b masks and green-window definition. |
| SI S9b–S10b, SI 200–256 | All 106 printed movement comparisons reproduce. All 24 restored G−F estimates and all 96 corresponding numeric fields match. | Give direct access to the other prespecified comparisons. |

## P1-A · Distinguish the total policy contrast from a mechanism

**MS 11, 14, 55, 57, 72, 74, 98. SI 13, 162 and 186. Fig. 1c artwork.**

The [original Barcelona C record](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/artifacts/remote_evidence/v12_closure_20261207/v12_c1b_decisive_causal_bifurcation.json#L6972-L6980) has 207 positive singletons, 90 ambiguous sets, 23 negative singletons and no empty sets. Thus 113 non-alerts include 23 definite negative predictions. Even a broader definition of action abstention still includes downstream changes in traffic and decisions. The three ratios of means are 92.19%, 87.42% and 89.69%. They describe the intermediate policy C and depend on the chosen decomposition.

**Suggested replacement for MS 98**

> Always metering incurred less delay than gating in every Barcelona history. Switching from always metering to censored, alert-based control accounted for 87–92% of the mean gap in the three Barcelona samples. This comparison includes subsequent traffic and policy responses. Within those samples, cancellation recovered 61.6–77.7% of the estimated probing surcharge under exact sensing and 50.8% under noisy sensing. Against fixed timing, total savings coexisted with added delay on an upstream cross-street and on the diversion route.

Use “C−A represents 87–92% of G−A” in the [figure generator](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/scripts/paper_v26/v26_fig1_framework.py#L365-L373). Keep the separate discussion of false-positive costs attached to the SLC static experiments. “There” currently relocates the Barcelona estimates. State that storage constraints **coincided with** sparse SLC responses. The guard updates each second and the [green comparison](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/scripts/remote/v25_closure/run_v25_1_armB_and_true_cont_worker.py#L1193-L1212) sums the two upstream signals from +70 through +1,200 s, sometimes including the next enablement. Histories need not have identical prefixes. The seconds per shift are whole-shift differences.

Replace “most spillbacks” with “most probed Barcelona alerts”. Of the 37 early probes, 24 share a prefix and contributed +7.31. This sensitivity leaves 13 others outside the matched-prefix subset. It cannot rule out bias in their classification.

**Stronger evidence already available for MS 57 or S8a**

> In the single-probe replays, probes classified as already resolved accounted for 4.25 vehicle-hours per shift of delay to later departures (95% CI 0.54–7.95).

The [archived early-hit result](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/artifacts/remote_evidence/v25_closure_20261219/v25_zero_sim_and_readonly_audit.json#L174-L225) gives +6.396272 after cutoff, including +4.248609 to later departures. The unresolved probes contributed +2.754043 to later departures. Their sum is +7.002652. The +4.25 contribution differs from the −4.25 critical-cross-street saving under G−P.

## P1-B · Separate coverage targets and qualify the weighting claim

**MS 59, 72 and 112. SI 18, 28, 46–54, 149–156.**

The [Figure 5 data](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/paper/source_data_v26/Source_Data_Fig5.csv#L29-L46) allow a direct check of the positive counts under unconditional probing. These counts complement the negative denominators, each out of 320.

| SLC bypass | All actions off | Target and later actions off | Target off, live continuation |
|---|---:|---:|---:|
| 0% | 169 (52.8%) | 165 (51.6%) | 144 (45.0%) |
| 20% | 168 (52.5%) | 166 (51.9%) | 151 (47.2%) |

**Suggested replacement for the causal explanation in MS 59**

> Under unconditional probing, negative-class coverage ranged from 67.0% to 73.0% across targets. Positive prevalence was 41% in calibration, 52.5–52.8% under all-off evaluation and 45.0–47.2% under live continuation. Short histories, delayed feedback and sparse high-weight updates may contribute to undercoverage. Their individual effects remain unresolved.

Retain the SLC **20%** fixed-holdout contrast of 71.4% against 64.9%, +5.6 pp averaging paired histories and +6.5 pp pooling events. Replace “preserving online coverage” with “online negative coverage was 68.2% and 72.8%”. These values do not establish equivalence.

[Proposition 30](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/formal_proofs/PreActGatedProbingTheorems.lean#L20-L36) verifies integer identities for fixed contributions. Independence from the pre-hit flag alone does not guarantee independence from an unresolved potential contribution. A minimal solution is to describe only the verified identities. If retaining unbiasedness, use the following qualification.

> For exact sensing and a specified continuation, assume the probe draw is randomized independently of the potential unmetered update conditional on pre-draw history and pre-actuation status, with the specified probe probability. The identity applies to one update before clipping.

For S2 specify the absolute availability time as shift origin plus first hit for a positive, or plus cutoff for an observed negative. A noisy positive declaration is available at enablement. The code queues available data before a later decision.

## P1-C · Match the static suite, comparator and factorial

**MS 46–51. SI 99–106.** A concise replacement is sufficient.

> In a separate 20-seed Salt Lake City 0% comparison, directional soft hold changed mean delay by −23.91% relative to fixed timing (95% bootstrap CI −49.42% to +16.99%). Figure 4b shows symmetric soft hold (+13.95%, 30 seeds).

The interval here uses the [v10 10,000-resample analysis](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/artifacts/remote_evidence/v10_closure_20261205/v10_master_statistics.json#L9525-L9560). The earlier v8 summary also records −23.91%, with a different bootstrap interval. Cite the chosen analysis. The +49.53% and −5.30% results come from incident-aware directional pressure variants. Drop them or designate them separately from [Fig. 4b](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/paper/source_data_v26/Source_Data_Fig4.csv#L176-L209). Distinguish the Paris 100-event replay from 360-s runs. Describe changes relative to fixed timing when Rue Danton is included, without attributing the entire difference to including that turn.

The [Barcelona factorial](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/scripts/remote/v11_closure/run_v11_c2_bcn_single_factor_worker.py#L53-L57) changes minor-junction splits, sensing lag, actuation time and exit rule together. Name the −53.32 veh-h result a demand-by-protocol interaction. All 20 high-demand soft-hold cases reached the timeout.

## P1-D · Identify what each field comparison measures

**MS 26, 37, 118–120. SI 59, 61, 75 and 81–88.**

> Across 18 confirmation approach-days, link-average occupancy predictions scored against the same 10-s stop-line observations yielded similar RMSEs (Newell 0.5665, CTM 0.5662).

The [scoring function](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/scripts/paper_v25/run_v25_udot_ltm_fixed_audit.py#L274-L305) uses a shared detector series. Replace “whole-link RMSE” by “link proxy vs stop-line detector”. Restore the California exclusions. Of 14,333 candidates, 364 experienced pre-issue drops. There were 13,969 forecasts, 13,940 observed labels and 1,248 observed positives (8.95%). In five exported cells the controls numbered 107, 118, 40, 54 and 170. The control **event counts** were zero.

Restore the operational definitions in SI, using the [earlier detailed specifications](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/paper/supplementary_information_v25.md#L103-L105). A compact version follows.

> California required speed below the lower of 75% of baseline and 45 mph, a drop of at least 12 mph, and elevated occupancy above both the 90th percentile and 8%, speed below 35 mph, or unavailable occupancy comparison. Paris required occupancy exceeding both the historical 90th percentile and 15%, at least five percentage points above baseline. Austin required speed below 75% of baseline and below its 15th percentile when available, with a drop of at least 5 mph. Austin travel direction was inferred from sensor chains.

Paris S2 promises four states. Supply during only / both / after only / neither as 27/21/9/92 versus 9/5/22/113 or retitle the table.

## P1-E · Repair the S8b validation statement and cohort definitions

**MS 68, 126. SI 162, 175–177.** The [v24 summary](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/artifacts/remote_evidence/v24_closure_20261219/v24_1_bcn_path_ab_summary.json#L5-L18) records 2.9 × 10⁻⁸ veh-h as the maximum within-replay discrepancy after cell rounding. The [v25 extractor](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/scripts/paper_v25/extract_v25_zero_sim_and_readonly_audits.py#L209-L222) looks for a per-probe key that the worker never writes and defaults to zero. The [cross-archive comparison](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/artifacts/remote_evidence/v25_closure_20261219/v25_zero_sim_and_readonly_audit.json#L4561-L4599) compares means across histories and legitimately gives 6.25 × 10⁻¹⁰.

> The largest discrepancy after summing rounded cells within a replay was 2.9 × 10⁻⁸ vehicle-hours. The largest discrepancy between archived approach-by-window means was 6.25 × 10⁻¹⁰ vehicle-hours.

Read the required top-level `max_marginal_err` from the v24 summary in the current verification script. Preserve the frozen originals. Distinguish this accounting check from the exact telescoping identity.

Use [the implemented cohort boundaries](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/scripts/remote/v24_closure/run_v24_path_ab_bcn_worker.py#L400-L427). Define t₁ = t₀ + 60 s and t₂ = min(H − 1, t₀ + 1,200 s). The three departure cohorts are t_dep < t₁, t₁ ≤ t_dep ≤ t₂, and t_dep > t₂. The last cohort is unaffected. The +958 is a sum of net differences across replays. The 39/44 result requires at least one junction with nonzero displacement on all its evaluated post-cutoff cycles.

## P1-F · Make the remaining prespecified comparisons easy to find

**SI 224–256.** The [protocol](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/docs/first_paper_v25_pre_registered_protocol_and_revision_plan_2026-12-19.md#L58-L63) includes movement-level G−C, noisy-minus-exact and diversion diagnostics. They are archived. A footnote can preserve the SI length.

> Noisy minus exact gating averaged +1.88 [−0.55, +4.32] veh-h/shift (paired signed-rank P = 0.125). Under diversion 136/178 gated-policy alerts were already resolved and green totals differed in 33/34 cancellation windows. Additional movement contrasts and diagnostics are supplied in the archived replication summary.

Link the [replication summary](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/artifacts/remote_evidence/v25_closure_20261219/v25_2_oos_transfer_and_sensor_summary.json) under each stratum's `paired_contrasts_20hist` and `arm_diagnostics`. In unseen 0%, the critical cross-street G−C change is +3.69 [−0.32, +7.69] with Holm signed-rank P = 0.03125. Distinguish inference on the mean from signed ranks. An additional comparison outside the main prespecified set gives noisy gating minus C on the same cross-street of +4.26 [+0.12, +8.40], Holm P = 0.015625. Treat this as exploratory. The companion CSV provides 184 movement rows. A blank SI line means the row is additional. Blank P values denote all-zero differences.

## P2 · Precision and production

- MS 70 and 124, SI 13. State ≥0.047270 and ≥0.014329. The shorter ≥0.0473 rounds the first lower bound upward. Update the [string test](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/tests/test_v26_scientific_contracts.py#L260-L267). Positive feedback cannot change the singleton alert decisions here. Negative feedback remains capable of changing it.
- MS 48. Use “14,204 directed signal-to-signal links, with a median of 162.1 m across city medians and 137.1 m across all links”.
- MS 74. The 5.53% denominator is all affected-arterial departures. The noisy arm reuses the no-diversion histories.
- The manuscript and SI are clear of the specified engineering tokens. Five `NA_zero_ctrl` values remain in Figure 2 source data and the source-data dictionary still mentions Stage-1. Document any retained machine-readable values. Replace “Restoring prespecified” with “Prespecified” in SI 244.
- MS 102. Longer enablement delays expand the possible detection interval for a fixed incident clock. Separate sensing latency and controller latency. Avoid a universal claim about resynchronization eliminating drift.
- Retain Results §§1–3 with the corrected comparisons. Fill author details before submission and make the pinned evidence accessible to referees.
