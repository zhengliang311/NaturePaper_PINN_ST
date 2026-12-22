# Independent truth, citation and reproducibility audit — v26.0

## 1. Executive verdict

# **BLOCKING_DEFECTS**

**Audited repository:** `D:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST`  
**Audited commit:** `1deeed986a699daf1cc379bf6cf4b44addcb1d52`  
**Audit mode:** Strictly read-only, independent of the two excluded planning documents.

The principal Barcelona findings survive independent numerical reconstruction. The manuscript nevertheless contains factual discrepancies, an unsupported extension of the mechanism-isolation result, inaccurate counterfactual execution counts, a statistical tie-handling defect, and overstatements of the available formal and reproducibility evidence.

**The existing `TOTAL_ERRORS=0` result is insufficient to establish scientific consistency.** Several findings below pass the current verification scripts.

### Principal results independently confirmed

| Quantity | Independent reconstruction | Assessment |
|---|---:|---|
| Barcelona \(P-C\) | +13.9583 [6.4241, 21.4925] | Correct |
| Barcelona \(G-P\) | −10.8414 [−16.6353, −5.0475] | Correct |
| Barcelona \(B-P\) | −10.8414 | Correct |
| Barcelona \(G-B\) | 0.0000, 0/20 nonzero | Correct |
| Barcelona \(G-A\) | +39.9195 [30.08, 49.76] | Correct |
| In-sample Fieller recovery | 77.67% [48.30%, 125.91%] | Correct |
| Unseen 0% recovery | 61.61% [39.14%, 85.78%] | Correct |
| Noisy-sensor recovery | 50.76% [24.89%, 76.71%] | Correct |
| Unseen 20% recovery | 66.92% [48.26%, 93.14%] | Correct |
| Pre-actuation probes | 37/44, +7.3725 veh-h/shift, 64.8% | Numerically correct, attribution qualification required |
| Later-departure burden | +7.0027 veh-h/shift | Correct |
| Primary simulation total | 12,120 | Correct |
| Lean declarations | 29 + 1, successful elaboration | Correct |
| Sequential references | 50/50 | Correct |
| Source Data versus plotting manifest | 7,210/7,210 entries | Correct |

The most consequential distinction is that **the observed recovery of probing costs is supported, while several broader claims about why, where and under what conditions recovery occurs exceed the evidence.**

No files were modified.

---

## 2. Evidence locator convention

All paths below are relative to the audited repository. The following abbreviations keep paired Markdown/TeX and evidence references readable.

| Alias | Exact path |
|---|---|
| `M` | `paper/manuscript_v26_nature_cities` |
| `S` | `paper/supplementary_information_v26` |
| `F1`–`F6` | `paper/source_data_v26/Source_Data_Fig1.csv` through `Source_Data_Fig6.csv` |
| `FS1` | `paper/source_data_v26/Source_Data_FigS1_osm40.csv` |
| `D` | `paper/source_data_v26/Source_Data_Dictionary.csv` |
| `L` | `evidence_ledger/claim_evidence_ledger.yaml` |
| `R` | `paper/v25_verified_bibliography.json` |
| `V` | `scripts/paper_v26/` |
| `E` | `artifacts/remote_evidence/` |
| `J1` | `E/v25_closure_20261219/v25_1_armB_and_true_cont_summary.json` |
| `J2` | `E/v25_closure_20261219/v25_2_oos_transfer_and_sensor_summary.json` |
| `Z` | `E/v25_closure_20261219/v25_zero_sim_and_readonly_audit.json` |
| `J12` | `E/v12_closure_20261207/v12_c1b_decisive_causal_bifurcation.json` |
| `J13` | `E/v13_closure_20261208/v13_c1_homogeneous_all_event_targets.json` |
| `W1` | `scripts/remote/v25_closure/run_v25_1_armB_and_true_cont_worker.py` |
| `W2` | `scripts/remote/v25_closure/run_v25_2_oos_transfer_and_sensor_worker.py` |

`M 70/122`, for example, identifies Markdown line 70 and TeX line 122.

---

## 3. Severity-tagged findings

### 3.1 P0 — Factual, statistical and algorithmic defects

| ID | Exact location | Observed versus supported result |
|---|---|---|
| **P0-01** | M 5,11/47,53. J1:2767–2788,5638 onward | The abstract and introduction generalize that Salt Lake City shifts remained unchanged. At 0% bypass, \(G-P=-29.403762\), CI [−76.271732,17.464207], \(P_W=0.5\), with **2/20 nonzero histories**. Exact zero applies to the 20% stratum. |
| **P0-02** | M 14/59. F6:53–56. J2:1349–1370 | Fig. 1c attributes the complete 50.8%–77.7% recovery range strictly to physical probe removal with \(G-B=0\). The 50.76% endpoint belongs to the noisy arm. There is no corresponding noisy cancel-only arm. \(G_{\rm noisy}-G=+1.884740\), CI [−0.548252,4.317732], **4/20 nonzero**. The directly isolated exact-sensor recovery range is 61.61%–77.67%. |
| **P0-03** | M 70/122. S 13/81. F1:18. L:48,67. J1:19–24,1364–1389 | The claimed **3/3 active approaches** conflicts with `strata.bcn1875_b0.active_classes`, which contains four. Downstream \(G-A=+0.000210\), simultaneous CI [−0.0033,+0.0037], Holm \(P=0.5705967\). Four means are positive, **3/4 simultaneous intervals exclude zero**. Table S9b correctly includes the fourth class. |
| **P0-04** | M 57/107. F5:27. V`v26_fig56_panels.py`:226. Z:1085–1150. J1:5443–5454 | `guard_saturated_all_8` is hardcoded. The probe join establishes eight pre-actuation hits with zero single-probe delay. The cancellation diagnostics establish **7/8** saturated guards and one executed-green change. The two populations cannot establish eight saturated single-probe perturbations. |
| **P0-05** | S 220/448. W2:84–88,114–144,428–445. `scripts/remote/v12_closure/run_v12_c1_causal_bifurcation_worker.py`:321–334 | The purported diversion of 20% of arterial demand is conditional on disruption-window eligibility. Replaying the frozen demand-generation logic for 80 unseen Barcelona shifts gives **13,120/65,453 = 20.045%** eligible departures, but **13,120/237,244 = 5.530%** of all scheduled affected-arterial departures. |
| **P0-06** | M 70,72/122,124. S 184,220/394,448. L:14,48–49,67,70. J1:12. J2:18 | The **1,855 and 646** counts are described as true-online replays. The actual `branch_replays_total` includes fixed-holdout replays and, in-sample, additional fixed-future comparators. W1:790–855 and W2:727–768 increment the same counter for distinct replay types. |
| **P0-07** | M 124/185. S 52,184,220/184,394,448. W1:440–443,708–710. W2:363–366,659–661 | The reported \(10^{-9}\) prediction parity is evaluated **after rounding predictions to five decimal places**. J1:13 and J2:19 establish zero discrepancy between rounded values. Raw prediction agreement to \(10^{-9}\) was not established. |
| **P0-08** | M 37,122/83,183. S 10,57,72/78,191,213. F3:61–68. L:30. Z:3044–3095 | The claimed sharp joint California recall endpoints +2.99 to +3.67 pp require an unverified overlap condition between the two methods' alarms among the missing observations. The implementation enumerates marginal counts without enforcing their actual joint membership. See §4.1. |
| **P0-09** | S 205/431. F6:2062. Z:1949–1966. J1:1632–1654,2089–2110,2179–2200 | The Barcelona downstream \(P-C\) Wilcoxon result is internally inconsistent. Z gives \(W=94,P=0.9679000\). J1 gives \(W=95,P=1\). Exact-decimal midranks give **\(W=94.5,P=0.983945150586\)**. See §4.2. |
| **P0-10** | F6:764. Z:4467–4486. `scripts/paper_v25/v25_fig56_panels.py`:661–671. V`v26_fig56_panels.py`:322–328 | `min_frac=0.80` is hand-entered. Frozen `signal_offset_persistence.max_frac_nonzero_cycles_min_median_max` is **[0.0,1.0,1.0]**. The exported minimum is wrong. The 39/44 all-cycle count remains correct. |
| **P0-11** | F2:363,365. V`v26_fig2_empirical.py`:202. `E/v25_closure_20261219/v25_udot_ltm_self_contained_audit.json`:708,732 | The rolling model and Newell LTM percentage improvements are exported as −0.49% and −26.17%. Frozen `vs_4h_const_stopzone_pct` values are **−0.50% and −26.18%**. The plotter recomputes percentages from rounded RMSE values. |
| **P0-12** | S 151,194/341,411. F5:32,79. J1:5538–5539 | SLC 20% external negative coverage is reported as 66.5%. The exact fraction is **101/152 = 66.447368%**, which rounds directly to **66.4%**. The intermediate export of 66.45% causes double rounding. |
| **P0-13** | M 89/152. S 146/336. F6:2036. J12:1252–1300,2653–2702. J1:4402–4445 | The SLC 0% ex-ante estimate is printed as −225.09 and −21.86%. Combining the higher-precision fixed and always vectors with the paired ex-ante differences gives **−225.084816 ±0.000175**, or **−225.08 and −21.85%**. |
| **P0-14** | S 88/240. `E/v12_closure_20261207/v12_b3_40city_true_directed_and_simplified_wcc.json`:6–18 | The 78.38% one-way share is associated with 2,393 clipped segments. The actual denominator is **103,929/132,590 arterial segments**. The 2,393 figure is `unique_clipped_arterial_segments`. |
| **P0-15** | S 27–28/103–104. `formal_proofs/CascadeWaveTheorems.lean`:387–407,516–521,561,765–776 | Table S1 misclassifies the theorem ranges and attributes a four-regime break-even proof to a declaration establishing one positive-cost threshold equivalence. See §7. |
| **P0-16** | M 96/159. R:296,436,456,466,506 | The discussion attributes a specific conflation by short-horizon arterial evaluations to references [3–13,15–17,47,49]. Several cited papers concern judicial selective labels, clinical updating, general switchback experiments and online conformal learning. They cannot substantiate this literature-wide arterial claim. See §6. |
| **P0-17** | M 136/196. S 5,88/66,240. D:3,7–8. F2:10–159. F6:62–741. FS1:2–262 | The Source Data completeness claim is factually too broad. The Peachtree trace is sampled every 0.5 s from 0.1-s data. The promised city-level `oneway_share` is absent for all 40 cities. Ex-ante outcomes appear as summaries without corresponding 20-history vectors. |

P0-11 through P0-13 are small numerical errors. They do not reverse any scientific conclusion, but they fail the requested exact-consistency standard.

### 3.2 P1 — Important precision and reproducibility gaps

| ID | Exact location | Finding |
|---|---|---|
| **P1-01** | M 5,57,96/47,107,159. S 164/363. Z:62–87,230–239 | The 37 pre-actuation classifications are taken from the probing trajectory and joined to single-probe perturbations on a different policy trajectory. Only **24/37** have identical prefixes. The cross-policy classification is 35 both positive, 2 probing-only, 1 censored-only and 6 neither. |
| **P1-02** | M 35/81. `E/v8_audit_20261205/v8_r1b_ngsim_session_lane0_loop_summary.json`:5009,5045,5107–5117,9452,9488,9550 | The 10-s and 300-s false-negative comparisons change endpoint definitions. The 300-s washout rates are **15/22 and 21/45** under any-queue truth. Under matched-duration truth, the corresponding results are undefined (0/0) and 0/12. |
| **P1-03** | M 59/109. J13:2043–2075 | \(P=0.0469\) tests the paired probing-versus-censored trajectory contrast, with mean difference +0.056, \(W=2\), seven nonzero trajectories. It is attached to the standalone 64.9% censored coverage level. |
| **P1-04** | M 74,89/126,152. `E/v13_closure_20261208/v13_b_existing_c1_and_stats_audit.json`:1228–1232,1246,1273,1376,1520 | The SLC 0% statement that selective arms achieve 5/5 simultaneously negative approaches needs an arm definition. The ex-ante policy achieves 3/5. The 5/5 statement holds for the indicated adaptive policies. |
| **P1-05** | S 35–38,44–52/112–141,147–184. V`build_nature_v26_pdfs.py`:45–143,186–191,267–269 | Algorithms S1 and S2 are independently authored in the TeX builder. Markdown and TeX do not have zero formula or implementation-detail drift. |
| **P1-06** | S 52/184. W1:347–349,726,797–843,1218. W2:257,734–768 | The algorithm describes full replay through the horizon for all slots. Production short-circuits resolved labels, reuses realized trajectories and terminates after a hit. The 8/960 later-action count covers detected differences before termination. It does not establish a complete later-action census. |
| **P1-07** | M 132/193. W1:618–620,729–738,768–785,1193–1210 | Lagged density is computed during execution. The retained event metadata contain rounded actuation-time densities and cumulative green snapshots. The archive does not provide the claimed exact per-second density log. |
| **P1-08** | S 137,141–152/327–342. J13:5–8,529,1660,2587. V`v26_fig56_panels.py`:246–269 | The archived 2,880-arm-event replay includes 960 capped-policy events omitted from Table S7. Its displayed censored and probing arms account for 1,920. Fig. 5d combines those arms with separately obtained gated results. |
| **P1-09** | M 122/183. S 69–72/210–213. `scripts/remote/v8_audit/run_v8_r2_ca_stopping_time_and_sharp_bounds.py`:606–615,658–665,687–706,1104,1131–1133,1186–1188 | Ranks 92 and 91 are correct for the illustrative \(n=100,\alpha=0.10\) comparison. Actual California class pools and adaptive levels vary. The final positive-class adaptive level is 0.048. |
| **P1-10** | S 57,69–72/191,210–213. F2:367–397. F3:57–58 | The 31 California grid cells sum to 67,228 and 67,233 observations, respectively. Reported 35.65%/34.37% use 67,249 as the denominator. Within-grid fractions are 35.66%/34.38%. Abstention likewise differs between 13,969 issued and 13,940 observable cases. |
| **P1-11** | M 51/102. F4:200,204. D:5. `E/v8_audit_20261205/v8_r3_faithful_sumo_master_summary.json`:1982–1983,5098–5099 | The 20-seed pressure benchmark count is correct. The accompanying Paris 0% and SLC 0% SoftHold comparators each use **30 seeds**. The dictionary records this exception. |
| **P1-12** | M 124/185. S 252–269/498–522. W1:913–936. `E/v24_closure_20261219/v24_2_cond_probing_summary.json`:3–36 | Table S11 omits separately executed developmental and parity work despite the Methods' description of separate tabulation. At least 480 v24 shifts, 1,176 v24 branches and 12 additional v25 parity shifts require explicit accounting. |
| **P1-13** | L:14. M 124/185. `E/v25_closure_20261219/manifests/pre_dispatch_protocol_freeze.json`:4–9. `scripts/paper_v25/extract_v25_zero_sim_and_readonly_audits.py`:335–345 | The saved freeze identities match the three checked inputs after LF normalization. The compact execution manifest omits submission and start timestamps. It cannot independently establish that all 100 completed histories began after the stated freeze. |
| **P1-14** | M 110/173. S 18,28/87,104. `formal_proofs/PreActGatedProbingTheorems.lean`:6–36 | Proposition 30 mechanically proves three finite algebraic equalities. The stochastic conditioning assumptions, including \(U_i\perp D_i\mid(\mathcal F_i,H_i)\), are external mathematical assumptions. |
| **P1-15** | V`build_manuscript_v26.py`:264–268. V`build_si_v26.py`:166–171,723–748 | The evidence dossier, several suite counts, safety counts and other headline results are hand-entered. The current values can reproduce faithfully even if their evidence inputs change. |
| **P1-16** | V`verify_v26_scientific_integrity.py`:107–113,153–158,185–206,243–290 | Citation ordering, text-presence assertions and verification against a manifest produced from the same plotting data do not independently verify scientific values. The comparison excludes `aux` and `unit`. |
| **P1-17** | V`run_v26_offline_reproduction_check.py`:19–48,59–125 | The offline checker compares pre-existing and regenerated outputs in the same checkout. PDF comparison uses extracted text, page count and total drawing count. This cannot establish clean-environment reconstruction or graphical equivalence. |
| **P1-18** | `scripts/paper_v25/run_v25_udot_ltm_fixed_audit.py`:196–206,399–427. `scripts/paper_v25/extract_v25_zero_sim_and_readonly_audits.py`:52–62,187–215,358–365,388–400 | Reconstructing the upstream evidence requires machine-specific interpreters, remote data, existing v8 helpers, scheduler state and inherited compact audits. The manuscript can be rebuilt locally from summaries. Full upstream evidence regeneration has additional dependencies. |

### 3.3 P2 — Minor hygiene and metadata issues

| ID | Exact location | Finding |
|---|---|---|
| **P2-01** | V`verify_v26_scientific_integrity.py`:5–7,93,148 | The documentation specifies 172 tests and Methods ≤1,500 words. The executable assertions use 174 tests and a different Methods ceiling of 3,000. |
| **P2-02** | V`verify_v26_scientific_integrity.py`:56 | Lean fallback is hardcoded to `C:\Users\Liang\.elan\bin\lean.EXE`. |
| **P2-03** | V`generate_nature_v26_figures.py`:160–162. `scripts/paper_v25/generate_nature_v25_figures.py`:1018,1047–1054 | An inherited fallback can use earlier Paris results when the corrected v20 artifact is absent. The current checkout contains the corrected artifact, so the fallback did not contaminate this delivery. |
| **P2-04** | M 172,185,203/230,243,261. R:126,340,460 | References [17] and [30] omit available proceedings page ranges. Reference [48] has a one-page discrepancy across bibliographic sources, discussed below. |
| **P2-05** | L:52. Both Lean files | The ledger's unqualified “0 axioms” is imprecise. The source contains zero custom axioms. Lean's dependency reports include standard foundational axioms. |

---

## 4. Statistical and numerical reconstruction

### 4.1 California joint missing-label bounds

**P0-08 is a mathematical identification defect.**

The frozen evidence gives the following counts.

| Quantity | Static stratified | Delayed stratified |
|---|---:|---:|
| Observable true-positive alarms | 502 | 461 |
| Singleton-positive alarms among missing labels | 5 | 3 |
| Observable positives | 1,248 | 1,248 |
| Missing labels | 29 | 29 |
| Marginal lower recall | 39.47% | 36.19% |
| Marginal upper recall | 40.46% | 37.09% |

Evidence is `Z:3044–3095`, under `california_29_missing_joint_and_marginal_bounds`.

The implementation at `scripts/paper_v25/extract_v25_zero_sim_and_readonly_audits.py:96–151` optimizes over \(m,a,b\) without retaining the overlap of the missing singleton-alarm sets.

Let \(r\) denote the number of missing observations receiving singleton-positive predictions from both methods. The feasible range is \(0\leq r\leq3\).

For fixed issued prediction sets, the sharp bounds are

\[
100\frac{38+r}{1272-r}
\leq \Delta_{\mathrm{recall,pp}}
\leq
100\frac{46-r}{1253-r}.
\]

| Missing-alarm overlap \(r\) | Lower bound | Upper bound |
|---:|---:|---:|
| 0 | 2.99 pp | 3.67 pp |
| 1 | 3.07 pp | 3.59 pp |
| 2 | 3.15 pp | 3.52 pp |
| 3 | 3.23 pp | 3.44 pp |

The published endpoints are attainable when \(r=0\). The compact frozen summary does not establish \(r=0\).

**The substantive conclusion survives.** Static stratification has higher singleton-positive recall under every completion. The exact sharpness claim needs the paired missing-observation membership.

### 4.2 Wilcoxon tie-handling defect

For Barcelona downstream \(P-C\), reconstructing differences from

`J1 → strata.bcn1875_b0.per_history_20_vectors.class_shift_mean_vehh`

reveals equal absolute differences at histories 10 and 14.

\[
d_{10}=+0.002075,\qquad d_{14}=-0.002075.
\]

The differences were reconstructed as integer multiples of \(10^{-6}\) veh-h to preserve the archived decimal values.

| Computation | Nonzero pairs | \(W\) | Two-sided \(P\) |
|---|---:|---:|---:|
| Frozen v24-derived audit, Z:1949–1966 | 19 | 94 | 0.967900048614 |
| Frozen v25 worker, J1:1632–1654 | 19 | 95 | 1.000000000000 |
| Independent exact-decimal midranks | 19 | **94.5** | **0.983945150586** |

The affected implementations are W1:981–983,1153–1159 and `scripts/paper_v24/extract_v24_zero_sim_and_udot_audits.py:158–161,243`.

The tie-detection and ranking calculations operate at inconsistent floating-point precision.

The same reconstruction gives \(P=0.777066111095\) for downstream \(G-P\), compared with the exported 0.77709. Both round to the manuscript's 0.7771.

Neither contrast changes significance.

### 4.3 Pre-actuation attribution and policy histories

`Z → path_c_per_probe_join.bcn1875_b0` establishes the following.

| Diagnostic | Value |
|---|---:|
| Actual probing slots | 44 |
| Pre-actuation hits | 37 |
| Unresolved probes | 7 |
| Identical prefixes across all perturbations | 30/44 |
| Identical prefixes among pre-actuation hits | 24/37 |
| Positive under both trajectories | 35 |
| Positive only under probing trajectory | 2 |
| Positive only under censored trajectory | 1 |
| Negative under both | 6 |

The positive-delay result also survives the available identical-prefix calculation.

\[
+7.313291\ [1.993107,12.633475]\ \text{veh-h/shift}.
\]

Source is `Z:230–239 → pre70_identical_prefix_full`.

The published +7.37 and 64.8% are arithmetically correct for the implemented join. Its interpretation requires distinguishing classification on the probing trajectory from intervention on the censored trajectory.

### 4.4 Guard saturation and executed green

These headline quantities match the frozen evidence.

| Stratum | Cancelled probes | Lagged guard saturated | Executed green changed | Mean green change per shift |
|---|---:|---:|---:|---:|
| Barcelona 0% | 36 | 4 | 35 | −31.7750 s |
| SLC 0% | 7 | 5 | 2 | −2.1625 s |
| SLC 20% | 8 | 7 | 1 | −0.0625 s |

Evidence is J1:115–137,2574–2595,5443–5466 under `new_arm_diagnostics.Cond_PreAct_Gated_IPW20` and `shift_exec_green_delta_G_minus_P_s`.

The reported noisy-sensor classifications also reconcile.

\[
140+14+14+31=199.
\]

The exact-sensor and noisy-sensor cancellation counts of 33, 28 and 34 match the relevant OOS arms.

### 4.5 Table S11 run accounting

The seven primary rows reconstruct correctly.

| Primary suite | Reconstructed runs | Collision steps | Primary evidence |
|---|---:|---:|---|
| Pressure and break-even | 1,600 | 6 | `E/v10_closure_20261205/v10_master_statistics.json`:769–778 |
| SLC same-clock | 500 + 2,600 | 4 | Same file:10965–10984 and `v10_1_multicity_same_clock_summary.json`:5,810,1622 |
| Paris and Barcelona transfer | 1,400 + 1,400 + 320 | 0 | `E/v11_closure_20261206/v11_b1_identity_and_stats_closure.json`:8–88 |
| Barcelona factorial | 800 | 0 | `E/v11_closure_20261206/v11_c2_bcn_single_factor_demand.json`:3–12 |
| Three-city sensing | 720 | 0 | `E/v11_closure_20261206/v11_c1_unified_endpoint_and_live_mondrian.json`:4–7 |
| Stage 1 | 1,100 | 0 | `E/v12_closure_20261207/v12_c1a_connected_endpoint_bundles.json`:3–6 |
| Stage 2 | 1,680 | 0 | J12:21–30 |
| **Total** | **12,120** | **10** | **Matches M 124/185 and S 256–263** |

Separate rows also reconcile at their stated aggregation level.

| Separate suite | Verified count | Evidence |
|---|---:|---|
| Paris Danton audit | 800 | `E/v20_closure_20261214/v20_paris_danton_fix_summary.json → total_runs_reverified` |
| Through-lane audit | 600 | `E/v15_closure_20261210/v15_c2_through_and_internal_lane_audit.json → total_runs` |
| Homogeneous replay | 1,922 + 1,466 = 3,388 | J13:5–8 |
| Accounting and phase replays | 256 + 74 = 330 | `E/v14_closure_20261208/v14_c1_same_ledger_time_and_spatial_decomp.json → total_distinct_5400s_runs` and `E/v24_closure_20261219/v24_1_bcn_path_ab_summary.json`:5 |
| Mechanism isolation | 960 + 1,855 mixed branches | J1:3–15 |
| Unseen transfer | 1,040 + 646 mixed branches | J2:3–21 |

**I found no evidence of double-counting within the 12,120 primary total.** The remaining accounting defects concern the omitted developmental/parity runs and the classification of replay branches.

The local summaries do not permit an exhaustive identity-level reconciliation against every individual simulator log.

---

## 5. Algorithm and manuscript-source audit

### 5.1 Algorithm S1

| Component | Production evidence | Result |
|---|---|---|
| Slow-vehicle threshold 1.5 m/s | `scripts/remote/v12_closure/run_v12_c1_causal_bifurcation_worker.py`:68–81,137–259 | Correct |
| Downstream seed ≤25 m | Same file:137–259 | Correct |
| Maximum connected gap ≤15 m | Same file:137–259 | Correct |
| Tail reaches within 25 m of entry | Same file:137–259 | Correct |
| Post-issue window and pre-actuation interval | Same file:337–368,702–726 | Correct |
| One-second primary, five-second sustained sensitivity | Same file:702–726 | Correct |
| Explicit legal through-lane construction | `scripts/remote/v15_closure/run_v15_c2_through_and_internal_lane_worker.py`:91–210,245–291 | Correct |
| Internal-link sensitivity | Same file:394–443 | Correct |
| Markdown/TeX equivalence | S 35–38/112–141 | **P1-05** |

The TeX implementation includes additional pre-issue information, explicit bumper geometry, internal-link numerical constants and track aggregation details absent from Markdown.

### 5.2 Algorithm S2

| Component | Production evidence | Result |
|---|---|---|
| Target 0.10, update step 0.04, clipping | W1:98–137,593–649 | Correct |
| Augmented and capped quantiles | W1:98–137 | Correct |
| Feedback carried across four shifts | W1:593–649,669–750 | Correct |
| Singleton-positive alerting | W1:669–726 | Correct |
| \(P\) probe probability 0.20, weight 5 | W1:98–137 | Correct |
| Cancel-only feedback preservation | W1:98–137,632–648 | Correct |
| Gated unit-weight pre-actuation updates | W1:98–137,632–648 | Correct |
| Noisy detection cutoff +65 s, 10% FN, 2% FP | W2:146–158,533–603 | Correct |
| Positive and negative feedback maturation | W1:632–648. W2:554–576 | Execution-time distinction below |
| Counterfactual replay for every slot | W1:790–855. W2:727–768 | **P1-06** |
| Unrounded \(10^{-9}\) fork parity | W1:440–443. W2:363–366 | **P0-07** |

For exact pre-actuation sensing, production waits until actuation to push the entry but stores the actual hit time as the heap availability key. The noisy declaration uses the actuation timestamp itself. This distinction produces no intervening feedback decision in the documented schedule.

For counterfactual replay, the implementation legitimately reuses known labels when the event is already resolved or the realized trajectory supplies the required continuation. Consequently, **0/960 binary disagreements remains supported**. The description of complete replay and later-action observation is too broad.

Every explicit true-online branch requires an accompanying fixed branch in the examined loops. Therefore even the conservative upper bounds are 927 and 323 true-online branches, respectively. The exact partition is unavailable from `branch_replays_total`.

### 5.3 Markdown, TeX and Source Data drift

| Comparison | Independent result |
|---|---|
| Main manuscript table cells | 54 checked, zero normalized cell differences |
| SI table cells | 773 checked, zero normalized cell differences |
| Main mathematical expressions | 629 checked outside algorithm replacement blocks |
| SI mathematical expressions | 985 checked outside algorithm replacement blocks |
| Main reference sequence | Identical numbering and ordering |
| Algorithm S1 | Additional formulas and definitions in TeX |
| Algorithm S2 | Additional replay qualifications and separately authored control flow in TeX |
| Seven plotted CSVs | 175 series, 3,286 rows |
| Manifest numeric entries | 5,473 exact matches |
| Manifest text labels | 1,737 exact matches |

**The requested zero-drift certification fails for the algorithms.** Ordinary table-cell and mathematical-expression comparisons passed within the stated scope.

The plotting manifest agreement also leaves the independently detected `aux` errors untouched.

---

## 6. Three-layer citation audit

### 6.1 Sequential integrity

| Check | Result |
|---|---:|
| Numbered references | 50 |
| Distinct first-citation sequence | 1–50, in order |
| Citation groups | 37 |
| Expanded citation occurrences | 89 |
| Missing references | 0 |
| Orphan references | 0 |
| Duplicate numbered entries | 0 |
| Primary DOI entries | 39 |
| Primary non-DOI HTTPS entries | 11 |
| Explicit preprint entries | 3 |
| Markdown/TeX numbering discrepancy | 0 |

Locations are M 156–205/214–263 and `paper/v25_verified_bibliography.json`.

The additional correction DOI attached to [50] is separate from its primary DOI.

### 6.2 Bibliographic metadata

I checked the local registry against available live DOI and publisher records, including 37 primary Crossref records, two DataCite primary records and the additional correction record.

| Reference | Location | Finding |
|---|---|---|
| [4] | M 159/217. R:400 | Author-name segmentation differs across indexing services. The [publisher record](https://www.sciencedirect.com/science/article/pii/S0968090X21004022) supports the identified author. |
| [16] | M 171/229. R:499–507 | The cited 2022 preprint is genuine. A [Management Science publication record](https://doi.org/10.1287/mnsc.2024.05538) is now available, dated after the stated protocol freeze. |
| [17] | M 172/230. R:460 | Correct authors, year and volume. The official [PMLR record](https://proceedings.mlr.press/v267/wen25d.html) supplies omitted pages **66481–66519**. |
| [24] | M 179/237 | The agency's recommended dataset citation and DOI-registration year differ. The [USDOT NGSIM record](https://data.transportation.gov/stories/s/Next-Generation-Simulation-NGSIM-Open-Data/i5zb-xe34) supports the dataset identity. |
| [30] | M 185/243. R:126 | DOI and dataset identity agree. The [Crossref record](https://api.crossref.org/works/10.52202/085713-2796) supplies pages **92974–93006**. |
| [35] | M 190/248 | Genuine [arXiv preprint](https://arxiv.org/abs/2609.07251). No peer-reviewed publication status was established in this pass. |
| [36] | M 191/249. R:225 | Alvarez Lopez name segmentation differs in indexed metadata. The [SUMO project](https://eclipse.dev/sumo/about/) supports the author identity. |
| [48] | M 203/261. R:340 | The manuscript uses 307–317. A [bibliographic DOI record](https://cir.nii.ac.jp/crid/1364233270196504832) gives 307–318. The conventional reprint pagination supports 307–317. This is an unresolved metadata convention. |
| [49] | M 204/262. R:449–457 | The [arXiv record](https://arxiv.org/abs/2312.15574) is genuine. The [author's publication listing](https://nathankallus.com/) indicates subsequent journal status. |
| [50] | M 205/263 | The [original article](https://doi.org/10.1038/s44284-026-00443-x) and [author correction](https://doi.org/10.1038/s44284-026-00480-6) are correctly associated. |

No retraction relationship was identified in the retrieved DOI metadata. This is a bounded metadata finding. Some live DBLP queries failed to return usable structured results.

### 6.3 Claim-to-citation attribution

The following table covers all 50 references and the substantive citation locations. Repeated citations are assessed in their additional contexts.

| References | Manuscript location | Attribution assessment |
|---|---|---|
| [1–2] | M 9/51 | Appropriate support for spillover identification and oversaturation detection. |
| [3–6] | M 9/51,96/159 | Appropriate traffic-control background. The broader allegation in the discussion is unsupported. |
| [7–8] | M 9/51,96/159 | Appropriate background for information, feedback and dual control. Insufficient support for the specific discussion allegation. |
| [9–10] | M 9/51,68/120,96/159 | Appropriate support for signal-transition disruption. The 43/44 phase-offset result is project-specific. |
| [11–13] | M 9/51,96/159 | Appropriate support for selective labels and holdout updating. These sources cannot establish a defect in arterial evaluation practice. |
| [14] | M 9/51,59/109,100/162 | Appropriate conceptual support for intervention-dependent prediction targets. The three traffic counterfactuals are project-specific constructions. |
| [15–17] | M 9/51,68/120,96/159 | Appropriate switchback and carryover background. They do not establish the manuscript's precise delay decomposition or its general arterial-literature allegation. |
| [18–23] | M 20/63 | Appropriate kinematic-wave, arterial queue and signal-model background. The specialized algebra requires the manuscript's own derivation. |
| [24] | M 26/70,114/176,136/196 | Appropriate NGSIM data attribution. |
| [25–26] | M 26/70,116/178,136/196 | [25] supports the event-based signal-performance methodology. [26] is the actual archived dataset. |
| [27–29] | M 26/70 | Appropriate CTM/LTM foundations. The corrected numerical implementation and RMSE values depend on the local audit. |
| [30] | M 28/72,118/180,136/196 | Appropriate California dataset attribution. The sample filtering and inference are project-specific. |
| [31–35] | M 37/83 | Appropriate general conformal and delayed-feedback background. [34] addresses potential-outcome inference and gives indirect support for this particular comparison. |
| [36–37] | M 46/94,132/193 | [36] supports SUMO. [37] concerns perimeter control and does not substantiate the three mapped corridor geometries. |
| [38–39] | M 46/94,132/193 | Appropriate pressure-control foundations. |
| [40–41] | M 48/96,132/193 | [41] supports topology simplification. [40] concerns macroscopic gridlock and does not substantiate the 40-city geometric sample. |
| [42] | M 59/109,122/183 | Appropriate inverse-probability weighting foundation. |
| [43–45] | M 59/109,100/162 | Relevant dynamic treatment and performative-feedback context. These sources do not independently validate the project-specific replay construction. |
| [46] | M 59/109 | Online selective conformal inference is relevant context. Its formal target differs from the three counterfactual traffic outcomes. |
| [47] | M 59/109,96/159 | Relevant semi-bandit comparator. It does not substantiate the broader assertion about arterial evaluations. |
| [48] | M 66/118 | Appropriate foundation for Shapley allocation. |
| [49] | M 68/120,96/159 | Relevant spatiotemporal interference background. It does not establish the particular \(J(h;a)\) decomposition or the discussion allegation. |
| [50] | M 68/120,100/162,104/165 | Relevant routing-intervention field evidence. The proposed symmetric audit rule and movement-specific delay decomposition are the manuscript's own contributions. |

The clearest citation defect is P0-16. For example, [Lakkaraju et al.](https://doi.org/10.1145/3097983.3098066), [Haidar-Wehbe et al.](https://doi.org/10.1214/24-AOAS1982), [Wen et al.](https://proceedings.mlr.press/v267/wen25d.html) and [Jia et al.](https://arxiv.org/abs/2312.15574) address different methodological settings. Their relevance as conceptual antecedents is genuine. The collective assertion about established arterial evaluations lacks direct support.

The attribution assessment also identifies narrower P1 placement problems involving [25], [34], [37], [40], [46] and [50]. Relevant source records include the [event-based signal methodology](https://digitalcommons.unl.edu/civilengfacpub/21/), [counterfactual conformal inference](https://www.gsb.stanford.edu/faculty-research/publications/conformal-inference-counterfactuals-individual-treatment-effects), [perimeter control](https://www.sciencedirect.com/science/article/abs/pii/S019126151630710X), [macroscopic gridlock](https://www.sciencedirect.com/science/article/pii/S0191261506000282), [CAP](https://www.jmlr.org/papers/v26/24-0452.html) and the [routing intervention study](https://www.nature.com/articles/s44284-026-00443-x).

---

## 7. Formal verification scope

### 7.1 Lean execution

I independently elaborated the Lean sources using Lean 4.36.0 through standard input and inspected theorem dependencies.

| File | Theorems | `sorry` | Custom axioms | Compilation |
|---|---:|---:|---:|---|
| `formal_proofs/CascadeWaveTheorems.lean` | 29 | 0 | 0 | PASS |
| `formal_proofs/PreActGatedProbingTheorems.lean` | 1 | 0 | 0 | PASS |
| **Total** | **30** | **0** | **0** | **PASS** |

The dependency inspection identified standard Lean foundations, including `propext`, `Quot.sound` and `Classical.choice`.

### 7.2 Table S1 classification

The actual declaration ordering contradicts the two contiguous groups in Table S1.

| Proposition | Lean location | Actual content |
|---|---|---|
| 12–14 | `CascadeWaveTheorems.lean`:387–407 | Normalized pressure bounds, endpoints and monotonicity |
| 19 | Same file:516–521 | Positive-gain, positive-cost break-even threshold |
| 20 | Same file:535 | Single-step unconditional IPW identity |
| 21 | Same file:561 | Closed-blockage demand-scaled monotonicity |
| 22 | Same file:611 | Trigger-conditional net-benefit discrepancy |
| 26–28 | Same file:694–735 | Shapley decomposition, telescoping and variance identities |
| 29 | Same file:765–776 | Post-reopening algebraic equivalence and counterexample |
| 30 | `PreActGatedProbingTheorems.lean`:20–36 | Gated IPW algebraic identity |

The original declaration mapping in `scripts/paper_v25/build_si_v25.py:289–319` agrees with this inspection.

### 7.3 Proposition 30

The formal statement at `PreActGatedProbingTheorems.lean:20–28` takes four integers and two inequalities,

\[
0<q_{\rm num}<q_{\rm den}.
\]

It establishes three algebraic equalities, including

\[
q_{\rm num}(q_{\rm den}\delta_{\rm unr})
+(q_{\rm den}-q_{\rm num})0
=
q_{\rm num}q_{\rm den}\delta_{\rm unr}.
\]

This correctly verifies the denominator-cleared single-step weighting calculation.

The following objects do not appear as formal probabilistic definitions or hypotheses in the Lean declaration.

- A probability space and conditional expectation.
- The filtration \(\mathcal F_i\).
- Random variables \(U_i,D_i,H_i\).
- The conditional independence \(U_i\perp D_i\mid(\mathcal F_i,H_i)\).
- The clipped adaptive update or sequential policy guarantees.
- Imperfect-sensor misclassification.

**The formal arithmetic passes.** The probability-theoretic interpretation requires the external assumptions stated in the manuscript. Those assumptions were not mechanically proved.

---

## 8. Reproducibility and active-script hygiene

### 8.1 Script inspection

All nine active v26 Python files and the two requested v25 audit files were inspected.

| Script | Primary finding |
|---|---|
| `V/build_manuscript_v26.py` | Mixed evidence extraction and literal numerical values |
| `V/build_si_v26.py` | Hand-entered dossier, suite totals and safety cells |
| `V/build_nature_v26_pdfs.py` | Independently authored algorithm blocks |
| `V/generate_nature_v26_figures.py` | Delegates substantial plotting and export logic to earlier scripts |
| `V/v26_fig1_framework.py` | Hardcoded three-active-approach characterization at line 397 |
| `V/v26_fig2_empirical.py` | Trace subsampling at lines 89–104 and rounded RMSE percentage reconstruction at line 202 |
| `V/v26_fig56_panels.py` | Unsupported SLC guard annotation at line 226 and inherited numerical annotations |
| `V/verify_v26_scientific_integrity.py` | Internal consistency checks with incomplete independent evidence validation |
| `V/run_v26_offline_reproduction_check.py` | Same-checkout regeneration comparison |
| `scripts/paper_v25/run_v25_udot_ltm_fixed_audit.py` | Machine-specific remote interpreter, raw input and helper paths |
| `scripts/paper_v25/extract_v25_zero_sim_and_readonly_audits.py` | Machine-specific scheduler and HPC paths, inherited summaries, joint-bound defect |

I found no active temporary-file dependency on the old `/tmp/` UDOT artifact and no newly introduced unseeded stochastic computation in these eleven files.

### 8.2 Absolute runtime dependencies

| File and line | Runtime dependency |
|---|---|
| `V/verify_v26_scientific_integrity.py`:56 | `C:\Users\Liang\.elan\bin\lean.EXE` |
| `scripts/paper_v25/run_v25_udot_ltm_fixed_audit.py`:405 | `/home/erzhu419/miniconda3/envs/bapr-jax/bin/python` |
| Same file:405,420 | `/home/erzhu419/NaturePaper_PINN_ST_runs/…` |
| `scripts/paper_v25/extract_v25_zero_sim_and_readonly_audits.py`:52 | `C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json` |
| Same file:53 | `/home/zhengliang01/NaturePaper_PINN_ST_envs/…` |
| Same file:187 | `/home/zhengliang01/scheduleurm_work/v10_sumo_stage` |

### 8.3 Verification-script independence

`V/verify_v26_scientific_integrity.py:243–290` checks Source Data against `plotted_series_manifest.json`. Its numerical comparison uses

```python
math.isclose(ev_f, cv, rel_tol=1e-6, abs_tol=1e-5)
```

The current files match exactly for the 7,210 covered entries. However, the manifest and CSV values originate from the same plotting construction, including the inherited implementation at `scripts/paper_v25/generate_nature_v25_figures.py:99–136`.

The consequences are observable in this submission.

- An erroneous hand-entered numerical value can appear consistently in both outputs.
- The incorrect `min_frac=0.80` annotation is outside the verified fields.
- A difference of \(4\times10^{-6}\) can pass the absolute tolerance.
- Agreement of manuscript strings with expected literals does not independently establish their underlying statistical computation.

`V/run_v26_offline_reproduction_check.py:59–75` compares extracted text, page count and total drawing count for the two document PDFs. It cannot detect all changes in vector coordinates, graphical values, color assignments or label placement.

### 8.4 Frozen execution provenance

The existing freeze record contains

`frozen_utc = 2026-12-19T09:25:09.260026+00:00`.

The three recorded protocol and worker identities matched the checked content under LF normalization.

The compact execution manifest at

`E/v25_closure_20261219/manifests/v24_v25_scheduleurm_execution_manifest.json:627` onward

contains 100 distinct completed v25 tasks with exit zero, two failed tasks and one cancelled task. One failed task also carries exit zero, which illustrates why status and exit code must be interpreted separately.

The compact task export retains ID, signature, status, node and exit code. It omits execution timestamps. The first Git commit containing the freeze record is `1be44ce`, dated 22 December 2026.

Consequently, the retained evidence supports content consistency and completed-history identity. It does not independently establish the claimed temporal ordering of freeze and dispatch. I found no evidence warranting an allegation of retrospective manipulation.

---

## 9. Verification coverage ledger

The table distinguishes checks actually executed from source inspection and historical receipts.

| Check | Execution in this audit | Result |
|---|---|---|
| Git commit identity and tracked working-tree status | Executed | Correct HEAD, no tracked modifications |
| Excluded planning documents | Not accessed | Scope respected |
| Main Markdown and TeX | Parsed and compared | Ordinary cells and expressions agree |
| SI Markdown and TeX | Parsed and compared | Algorithm differences identified |
| Manuscript and SI builders | Evaluated in memory with file-writing suppressed | Four source outputs reproduced |
| SI Executive Dossier and Tables S1–S11 | Cross-checked against available production evidence | Findings above |
| Table 1 | Cell-level comparison and numerical cross-check | Rounding and arm-scope findings |
| Seven plotted Source Data CSVs | Regenerated in memory and compared | 175 series, 3,286 rows |
| Source Data dictionary | Inspected all seven entries | Completeness discrepancies |
| Pointwise plotting manifest | Exact comparison | 5,473 numeric + 1,737 label matches |
| Closed-loop and OOS history vectors | Independent Python reconstruction | 680 exported values checked |
| Statistical contrasts | Independent numerical calculations | 277 contrasts examined, including 48 policy contrasts |
| Fig. 5–6 numeric ordinates and intervals | Compared against archived calculations | 2,146 values examined |
| Fieller confidence sets | Independently recomputed | Four bounded and two unbounded cases confirmed |
| Wilcoxon, Holm and paired intervals | Independently recomputed from available vectors | Tie defect identified |
| NGSIM | Reconciled archived summaries and phase audit | Peachtree 111/2/35 and Lankershim 246 confirmed |
| California | Recomputed available recall bounds, grid counts, AUROC and coverage comparisons | Joint-bound identification defect |
| UDOT | Executed three analytical time-alignment cases and checked frozen model outputs | Main RMSE results confirmed |
| Paris and Austin | Independently recalculated paired tests | Paris \(P=0.0024589,0.7358788,0.0191573\), Austin \(P=1\) |
| Static policy suites | Cross-checked frozen summaries and factor tables | Main results supported |
| Algorithms S1/S2 | Production-source comparison and extracted pure-function tests | 7 queue cases, 60 quantile cases, 30 policy cases and 945 noisy-sensor cases passed |
| Frozen demand generation | Executed extracted demand-generation functions without SUMO | Diversion denominator defect |
| v23/v24/v25 consistency | Compared supplied deterministic and inherited audit summaries | Five inherited v24 audit components matched |
| Lean 4 | Fresh read-only elaboration and axiom inspection | 30/30 passed |
| Bibliographic numbering | Programmatic extraction and expansion | 50/50 |
| Bibliographic metadata | Local registry and live public metadata checks | 39 primary DOI records plus correction |
| Claim attribution | Examined all citation groups against available sources | P0-16 and narrower attribution gaps |
| v26 internal verification functions | Executed `check_manuscript_and_si` and `check_evidence_figs_and_pdfs` in read-only mode | Both returned empty error lists |
| Existing reproduction receipt | Independently compared stored outputs | 13/13 text/data, 7/7 PNG, 2/2 document PDF receipt comparisons |
| New `pytest` execution | **Not run** | Historical 174-test result not independently renewed |
| Full offline reproduction CLI | **Not run** | Would regenerate files |
| Fresh XeLaTeX compilation | **Not run** | Existing compiled documents inspected |
| New SUMO simulation or remote dispatch | **Not run** | Strictly read-only |
| Complete remote raw-log reconstruction | **Not run** | Compact local evidence was used |

The existing PDF receipt comparisons match 14 pages and 2,721 drawings for the manuscript, and 13 pages and 568 drawings for the SI.

## 10. Limitations

The local evidence archive contains detailed history vectors, event summaries and aggregated simulator receipts. It does not contain every original microscopic trajectory, individual branch execution trace or scheduler timestamp required to certify all upstream computations.

The citation pass covered all 50 references using the local registry, public metadata, publisher records, abstracts and accessible primary material. It did not constitute a full-text reading of all 50 publications. The absence of a detected retraction is limited to the records retrieved.

No historical test pass, reproduction receipt or scheduler exit was treated as a substitute for a fresh scientific reconstruction.

---

## 11. Final disposition

**Submission-level truth and reproducibility clearance is withheld.**

The strongest independently supported scientific result remains the Barcelona probing surcharge and its substantial recovery through exact-sensor cancellation, alongside continued inferiority to always metering.

The priority factual corrections are the noisy-sensor mechanism attribution, the active-approach denominator, Salt Lake City heterogeneity, diversion eligibility, replay classification, California joint bounds, Wilcoxon ties, formal-proof scope and citation attribution.

Most identified defects are addressable from existing evidence and production code. The paired California missing-alarm membership, full replay-type partition and independent dispatch chronology require additional primary records for definitive resolution.

**No new simulation was performed or shown necessary to establish the principal findings of this audit.**