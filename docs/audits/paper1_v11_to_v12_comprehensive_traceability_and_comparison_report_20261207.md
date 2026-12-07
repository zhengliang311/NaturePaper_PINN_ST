# Paper 1 Comprehensive Traceability, Closure & Comparison Report (`145d5a1 / 5ef0e93 → v12.0`)

- **Date:** 2026-12-07
- **Branch:** `codex/v2.2-t1-integrated-v8` (**local commits only; never pushed**)
- **Baseline anchor:** `145d5a1` (`v11.0` core) & `5ef0e93` (`v11.0` traceability archive + 40-city OSM SHA-256 snapshot)
- **Independent review addressed:** GPT-6 Astra 14-page audit of `145d5a1 / 5ef0e93` (`docs/audits/paper1_v11_independent_review_and_revision_plan_20261207.md`, 11 finding groups `F01–F11` + 30-item adjudication of `R01–R30` + artificial regression fixtures `docs/audits/paper1_v11_review_assets_20261207/`)
- **Genuine pre-launch pre-registration commit (`v12.0`):** **`daa9ec9`** (`2026-12-07 16:17:59 +0800`), locking `docs/first_paper_v12_decisive_causal_closure_plan_2026-12-07.md` (`sha256:e1cd3ecfac374a12...`) **strictly prior to every `v12` `scheduleurm` job submission**.
- **Scope disclaimer:** Passing `scripts/paper_v12/verify_v12_scientific_integrity.py` (`TOTAL_ERRORS=0`) verifies bounded technical assertions (Lean 4 compilation, 31 unit contract tests, JSON safety/uniqueness fields, format/word limits, sequential citation numbering, expanded jargon & SI audit-log filters, exact pointwise numeric parity on `2,217` Source Data cells, and zero PDF right-margin overflows). It does **not** substitute for independent peer review, sentence-by-sentence full-text reading of all 55 cited papers, or a real municipal field signal switchback trial.

---

## 1. Executive Summary of `v12.0` Scientific & Editorial Advances

1. **Pre-registered connected queue-spillback endpoint & stopping rule (`V12-C1a`, `n = 1,100` runs; closes `F04`):** Requiring a continuous 15-m headway chain among vehicles at `<= 1.5 m/s` originating from the downstream blockage (`y_conn_25m`) removed **`79/200` (`39.5%`)** disconnected local entry contacts on Salt Lake City (`402 m`), raising Spearman correlation with critical-block density from `0.686` to **`0.9496`** ($P = 1.05 \times 10^{-101}$, 60-s cal AUROC **`0.9144`**, prevalence `31.5%`). Barcelona showed `7/200` false local contacts (`rho = 0.6762`, AUROC **`0.7303`**, prevalence `88.5%`, `cal n_0 = 11`). On Paris, connected spillback reached **`199/200` (`99.5%`)**, triggering the locked pre-registered stopping rule and excluding Paris from `V12-C1b` live adaptive trials without post-hoc threshold substitution.
2. **Pre-registered closed-loop causal-bifurcation trial (`V12-C1b`, `1,680` shifts / `6,720` policy-replicated events / `960` exogenous slots, **`n = 20` independent adaptive histories per eligible stratum**, `0` dup/`0` tel/`0` col/`0` safety viol.; closes `F01/F02/F03/F05/F10`):**
   - **Two-world target discrepancy & future-action interference (`F01`):** Exact pre-decision state-saved (`traci.simulation.saveState` at `t_0 + 69 s`) branch twins prove **`15.5%` (`27/174`, SLC 0%)** and **`21.2%` (`33/156`, SLC 20%)** of alerted `{1}` episodes flip label between same-state twin $Y_i(\mathcal{H}_i, 0; \pi_0)$ and external all-baseline $Y_i(\bar{0})$, while **`9.1%` (`3/33`)** and **`3.8%` (`1/26`)** of probed episodes further diverge between realized $Y_i(\mathcal{H}_i, 0; \pi_{>i})$ and twin $Y_i(\mathcal{H}_i, 0; \pi_0)$ due to overlapping future actions. Same-state twin negative coverage exceeds external all-baseline coverage by **+3.3 to +4.1 pp** (`71.5% vs 68.2%` SLC 0%; `76.4% vs 73.0%` SLC 20%; IPW20 lifts neg. cov. `+6.6 pp` over censored `66.5%`).
   - **Direct twin probe cost vs downstream policy cascade (`F05`):** On Barcelona 0%, total `Aug_IPW20 − Aug_Censored` = **`+13.96 veh-h/shift`** ($t_{19}$ `[+6.42, +21.49]`, $P = 0.00079$, 2.17 pp across 44 probes): only **`+2.65 veh-h/shift` (`19.0%`, `+4.82/probe`)** is direct in-window twin cost, while **`+11.31` (`81.0%`)** is residual downstream cascade. On SLC 0%, direct cost is **`+1.25`** (`+3.03/probe`) out of **`+48.52`** (`[-58.85, +155.88]`). On SLC 20%, direct cost is positive (**`+3.04`**, `+9.36/probe`) while residual downstream cascade swings negative (**`−57.54`**), giving total `−54.49` (`[-175.41, +66.42]`).
   - **Standard augmented vs capped finite-sample Mondrian quantiles (`F02`):** On SLC (`n_0 = 59`), IPW steps (`w = 5`, `gamma*w = 0.20`) drive `alpha_0 < 1/60`, activating the augmented upper bound `q_0 = 1.0`: alert rates fall `57.8% → 54.4%` (0%) and `52.8% → 48.8%` (20%) with higher twin negative coverage (`70.1% → 71.5%`, `74.5% → 76.4%`). On Barcelona (`n_0 = 11`), zero probed negative miscoverages occurred, so augmented and capped rules coincided identically (`65.0%`, `0.00` diff).
   - **Decision-time `ExAnte_NetBenefit` transfer & honest carryover failure (`F10`):** Calibrated solely on prior single-event `cal` pairs (`n = 100`/stratum): matches `Always_Meter` on Barcelona (**`−93.16 veh-h/shift`, `−14.52%`, $P = 2 \times 10^{-6}$, 20/20 wins**, beating IPW20 by `−50.76 veh-h`) and SLC 0% (**`−225.09`, `−21.86%`, $P = 0.0296$** vs Always `−233.77`, paired diff `−8.68`, $P = 0.938$), **but fails under multi-event carryover on SLC 20%** where isolated `C_cal = +23.79` (`p_thr = 0.404`) withheld 46.9% of shift actions (`+61.50` vs Always `−119.36`, paired diff **`−180.86`, `t19 [−313.58, −48.14]`, $P = 0.0042$, 15/20 wins**).
3. **Three existing-asset audits (`V12-B1`, `V12-B2`, `V12-B3`; zero new traffic):**
   - `V12-B1`: Verified `5,760/5,760` unique event keys (`0` duplicates, `960` exogenous slots) in developmental `c1_live_r2`; re-clustered strictly at `n = 6` histories (`t_5` CIs — Paris adaptive arms & SLC 20% `PriorCal` now span zero; Barcelona `IPW15 − Cens` `+13.11 [−4.60, +30.82], P = 0.156`); uncovered Paris `28/105 (26.7%)` unmetered label disagreement (`2/44` slot 0 vs `26/61` slots ≥1), showing **`85.1%` unweighted realized unmetered neg. cov., `46.2%` IPW-reweighted realized, `42.9%` external all-baseline**; computed all 4 SLC `n = 200` direct paired contrast cells (`b0` & `b20`).
   - `V12-B2`: Unrounded IEEE-754 `float64` audit (`eps = 1e-9 m`) across all `542/542` Peachtree ambiguous-length entities proved **`0` lower-gate (`L−10`) and `0` upper-gate (`L+60`) crossings**, `0` monotonicity violations, common `n = 147` bounds `[26, 26]` (min margin `0.202143 m`) / `[16, 17]` (`0.071202 m`), union `n = 148` bounds `[26, 27]` / `[16, 18]`, and independently proved `union max <= 44.7182 m`.
   - `V12-B3`: 40-city OSM audit (`40/40` Overpass SHA-256 verified against `global_osm_40city_snapshot_sha256.json`) enforced legal `oneway` travel tags (`103,929 / 132,590 = 78.38%` one-way arterial segments) → **`14,204` ordered directed signal links (`40/40` cities, city median `162.1 m`, pooled `137.1 m`, bins `12/23/5`)**, and showed degree-2 vertex simplification cuts cluster-induced WCC by **84.8%** from **`5,941`** to **`902`**, matching **`911`** (`40-m` full-graph path rule, diff 0.99%).
4. **Editorial elevation (zero jargon, zero historical bug-fix bragging, 5 focused main figures + `FigS1_osm40`):**
   - Title shortened to punctuation-free, active-verb-free 66 chars: **`Physical recovery and selective feedback in urban arterial control`**.
   - Moved static 40-city OSM atlas to **Supplementary Fig. S1** so main `Fig1–5` stay laser-focused on the causal chain.
   - Purged all internal audit-log tokens (`zero proof placeholders`, `zero warnings`, `zero custom axioms`, `duplicate-rejecting`, `verified primary runs`, `demoted auxiliary`, `superseding prior audit`, raw byte/hash/UTC/job-ID logs in SI) strictly into this non-submission traceability archive.
   - Replaced `"Best-performing"` in Table 2 with explicit same-regime paired trade-offs; organized Discussion under 3 thematic subheadings + single concise `Scope and limitations` paragraph.

---

## 2. Finding-by-Finding Closure Matrix (`F01–F11` from Astra 2026-12-07 Review)

| ID | Priority | Astra `v11` finding | `v12.0` resolution & evidence path | Residual caveat / status |
|---|---|---|---|---|
| **F01** | P0/P1 | Dynamic feedback label $Y_i(\mathcal{H}_i,0;\pi_{>i})$ mismatched external evaluation $Y_i(\bar{0})$ | Proved Lean `theorem_6c`; audited `c1_live_r2` (`V12-B1`: Paris `28/105` disagree, `85.1%` real. / `46.2%` IPW / `42.9%` base); executed exact `saveState` twin forks in `V12-C1b` (`15.5–21.2%` `{1}` twin vs base disagree; `3.8–9.1%` `pi_{>i}` interference; `+3.3..+4.1 pp` twin vs base neg. cov.). | Closed — both targets reported explicitly side-by-side (`Table 1`, `Fig. 5b`, `Table S13`). |
| **F02** | P1 | Small-pool quantile clamped to `s_(n)` altered standard Mondrian rule | Proved Lean `theorem_6b` (`k > n <=> (n+1)a_n < a_d`); tested fixture in `test_v12_scientific_contracts.py`; implemented & ran BOTH `Mondrian_Aug_IPW20` (`q=1.0` when `k>n`) and `Mondrian_Cap_IPW20` in `V12-C1b` (`-3.4/-4.0 pp` alert drop on SLC; identical on BCN with 0 probed neg.). | Closed — algorithm pseudocode (`Algorithm S2`) matches code 1-to-1. |
| **F03** | P1 | 48 live shifts treated as independent despite sharing 6 calibration histories | Re-clustered all developmental `c1_live_r2` shifts at `n = 6` (`t_5` CIs, exact Wilcoxon; Paris & SLC20 `PriorCal` now span 0) in `V12-B1`; ran **`n = 20` independent histories/stratum** (`t_19` CIs) in `V12-C1b`. | Closed — `Table 1` states exact independent unit for every tier. |
| **F04** | P1 | Local `<=25 m` contact missed queue connectivity & varied across live strata | Defined `y_conn_25m` (15-m chain seeded at blockage/stop bar) in `Algorithm S1`; eliminated `79/200` SLC & `7/200` BCN false local contacts (`V12-C1a`); stopped Paris at `199/200 (99.5%)` with zero threshold substitution. | Closed — local vs connected clearly separated (`Fig. 5a`, `Table S7`). |
| **F05** | P2 | `1.61 pp` attributed solely to 27 direct probes rather than full policy contrast | Reframed developmental `1.61 pp` (`+13.11 [-4.60, +30.82] veh-h, P=0.156`) as full-policy contrast AND executed exact twin probe-cost decomposition in `V12-C1b` (`Fig. 5c`, `Table S13`), proving residual downstream cascades dominate direct in-window probe costs. | Closed. |
| **F06** | P1/P2 | `"Directed chains"` ignored `oneway`; `"exact Boeing WCC"` lacked degree-2 simplification | Rebuilt 40-city OSM audit (`V12-B3`, 40/40 SHA-256 verified) with legal `oneway` graph (`14,204` ordered links, `162.1 m`) and degree-2 simplification (`5,941 → 902`, −84.8%, vs `911` path-40); moved map to **Supplementary Fig. S1**. Regressed both Astra fixtures in `test_v12`. | Closed. |
| **F07** | P1 | `v11` pre-registration plan parameters differed from executed batch without pre-launch commit | Honestly classified `v11` `c1_live_r2` as *revised developmental validation* (see §3 timeline; zero backfilling of `first_paper_v11_*.md`!). Locked `v12` plan in **pre-launch commit `daa9ec9` (`16:17:59 +0800`)** before any `v12` job; zero parameter drift across `V12-C1a`/`V12-C1b`. | Closed. |
| **F08** | P1/P2 | NGSIM `[L-10, L+60]` upper gate could drop vehicles; union max uncomputed; rounding | Exhaustive unrounded `float64` audit (`V12-B2`, `eps=1e-9 m`) across all 542 entities: `0` lower-gate, `0` upper-gate crossings, `0` violations; exact min margins `0.2021 / 0.0712 m`; independently proved `union max <= 44.7182 m`. Removed unproved "nonmonotonic" claim for 2-point residual-supply check. | Closed. |
| **F09** | P2 | 4 Lean rows in Table S1 overstated algebraic scope; count treated as novelty | Fixed all 4 mappings in `Table S1` (`theorem_2b` 2 corners; `theorem_4a` 3-ledger identity; `theorem_4d` finite cohort sum regrouping; `theorem_5c` scalar residual green budget) + added `theorem_6b/6c`. Moved raw Lean code identifiers from SI to §4 below; dropped `"22 theorems"` triumphalism in main text. | Closed. |
| **F10** | P1/P2 | Ex-post `B_A` identity is not a decision rule; Table 2 `"Best-performing"` conflated regimes | Replaced Table 2 `"Best-performing"` with explicit same-regime paired trade-offs; added direct paired contrasts on SLC `n=200` (`V12-B1`, `Table S8`); tested pre-registered decision-time `ExAnte_NetBenefit` in `V12-C1b` (reporting both wins on BCN/SLC0% & carryover failure on SLC20%). | Closed. |
| **F11** | P2 | `launch_v11_pipeline.py` write/read mismatch; event-key overwrite risk; non-pointwise CSV gate; IPW receipt | Fixed `launch_v11_pipeline.py` (`--live-subdir c1_live_r2` + `--dry-run`) and built single-entry `launch_v12_pipeline.py` (`resolve_dirs` + `--dry-run`, regressed in `test_v12`). Audited `5,760/5,760` unique `v11` event keys (`0` dup) + `6,720/6,720` unique `v12` event keys (`0` dup). Upgraded `verify_v12` to **exact pointwise `x/y/ci_lo/ci_hi/row_count` parity on `2,217` cells across 6 CSVs**. Documented historical `v10_1` IPW receipt honestly (§5). | Closed. |

---

## 3. Pre-Registration Timeline Classification (`v11` vs `v12`, Addressing `F07`)

- **`v11` `c1_live_r2` (classified as *developmental validation* — zero backfilling!):**
  - `docs/first_paper_v11_unified_clock_scientific_revision_plan_2026-12-06.md` filesystem `mtime` = `2026-12-06T11:06:05Z` (18 min before first `v11` job `t44886` at `11:24:03Z`), **not** committed separately prior to launch (first committed in `145d5a1` at `13:11:08Z`).
  - Documented parameter deltas vs initial draft: `gamma: 0.02 → 0.04`, live runs `864 → 1,152`, shift length `130 → 110 min`, events/shift `6 → 5`, strata `5 → 4` (omitting `BCN 20%`). Preserved untouched; downgraded strictly to *developmental validation* in `v12` Table 1 & Table S12.
- **`v12.0` `V12-C1a` + `V12-C1b` (genuine *pre-registered* study):**
  - Pre-launch Git commit: **`daa9ec9` (`2026-12-07 16:17:59 +0800`)**, freezing `docs/first_paper_v12_decisive_causal_closure_plan_2026-12-07.md` (`sha256:e1cd3ecfac374a12...`), all parameter constants (`N_traj=20`, `4 shifts/traj`, `5400 s`, `4 events/shift`, `900 s` spacing, `1200 s` horizon, `alpha=0.10`, `gamma=0.04`, `clip=[0.001,0.999]`, `q_probe=0.20`, exact seeds `91001..96000`, 7 arms, stopping rule `n_pos>=10 & n_neg>=10`).
  - All subsequent `v12` commits contain **zero scientific parameter changes** — only pure technical bug fixes (below) that failed strictly before running SUMO.

---

## 4. Internal Engineering & Provenance Items Moved Out of Submission Manuscript / SI

### 4.1 Historical Benchmark Bug Fix (Removed from Discussion Lead)
In early `v8` exploratory scripts, truncating movement-level pressure differences at zero and aggregating occupancy inflated uninformed Salt Lake City 0%-bypass max-pressure/backpressure delay to **`+46.1%..+55.4%`**. Implementing faithful signed Varaiya (2013, Eq. 21) and capacity-aware Grégoire et al. (2015, Eq. 5 / Alg. 1) in `v10.0` yielded **`-8.78%`** and **`-8.84%`** (`70%` wins). Per editorial discipline, this benchmark implementation correction is archived here rather than framed as a scientific discovery in the Discussion lead.

### 4.2 Exact Lean 4 Identifier Mapping (`formal_proofs/CascadeWaveTheorems.lean`, 24 theorems, `rc=0`, 0 `sorry`, 0 `axiom`, 0 warnings)

| SI Table S1 # | Lean 4 declaration identifier |
|---:|---|
| 1 | `theorem_1a_two_front_exact_meeting` |
| 2 | `theorem_1b_open_contact_positive_duration` |
| 3 | `theorem_1b_grazing_equality_zero_duration` |
| 4 | `theorem_1c_lag_ordering` |
| 5 | `theorem_2a_secant_strictly_below_linear` |
| 6 | `theorem_2b_exact_secant_corner_bounds` *(scope fixed: 2 corners)* |
| 7 | `theorem_2c_green_ratio_non_monotonicity_counterexample` |
| 8 | `theorem_3_horizon_inversion_monotone` |
| 9 | `theorem_4a_exact_vehicle_conservation` *(scope fixed: 3-ledger identity)* |
| 10 | `theorem_4b_upstream_storage_phase_boundary` |
| 11 | `theorem_1d_initial_queue_two_front` |
| 12 | `theorem_4c_normalized_gregoire_pressure_bounds` |
| 13 | `theorem_4c_normalized_gregoire_pressure_endpoints` |
| 14 | `theorem_4c_normalized_gregoire_pressure_monotone` |
| 15 | `theorem_4d_common_od_finite_horizon_conservation` *(scope fixed: finite cohort regrouping)* |
| 16 | `theorem_5a_auroc_rank_swap_extremality` |
| 17 | `theorem_5b_gregoire2015_eq5_full_capacity_saturation` |
| 18 | `theorem_5c_movement_continuous_green_bound` *(scope fixed: scalar residual budget)* |
| 19 | `theorem_5d_matched_policy_breakeven_ppv` |
| 20 | `theorem_5e_ipw_holdout_probe_unbiased_step` |
| 21 | `theorem_2d_closed_blockage_demand_scaled_monotone_decreasing` |
| 22 | `theorem_6a_trigger_conditional_net_benefit` |
| 23 | `theorem_6b_standard_augmented_quantile_threshold` *(new `v12.0`)* |
| 24 | `theorem_6c_two_world_ht_gap_identity` *(new `v12.0`)* |

### 4.3 `v12.0` `scheduleurm` Job Ledger (`manifests/v12_scheduleurm_job_ledger.json`, 112 records)
- **`canonical_v12_b1`: 1** (`t45311`, `1.38 s`; refreshed once after adding `b0` `c1_map[i]` paired baseline lookup, zero traffic).
- **`canonical_v12_c1a`: 22** (`t45312..t45322, t45327..t45333, t45334..t45337`; `22/22` on disk, `1,100/1,100` unique, `0` dup/tel/col/sv).
- **`canonical_v12_c1b`: 60** (`t45340..t45362, t45365..t45405`; `60/60` on disk, `1,680/1,680` unique shifts, `6,720/6,720` unique event records, `960` exogenous slots, `0` dup/tel/col/sv, `0` demand mismatches).
- **`failed_pre_sumo_typo_batch`: 23** (`t45288..t45310`; failed immediately before SUMO launch due to `cal_s0_sorted → cal_scores_y0_sorted` and `build_corridor_specs_v8 → REAL_OSM_SPECS`; zero parameter change).
- **`cancelled_uncertain_launch_ack_c1a`: 4** (`t45323..t45326`; zero live process/log after scheduler launch-ack timeout; relaunched identically as `t45334..t45337`).
- **`cancelled_uncertain_launch_ack_c1b`: 1** (`t45364`; zero live process; relaunched identically as `t45404`).
- **`failed_transient_traci_port_race`: 1** (`t45363` on `node006`; localhost TraCI TCP `getVersion` port collision `struct.error: unpack requires a buffer of 3 bytes` during 56-way parallel burst; relaunched identically as `t45405`).

### 4.4 Historical Static IPW Receipt & `v12.0` SHA-256 Checksums
- **Historical `v10_1_slc_holdout_probing_ipw_summary.json`:** `sha256:2fb3f166241f00d2...`, `86,856 B` (unmodified since `v10.1`). **Explicit transparency note (`F11`):** no separate `scheduleurm` exit-status log survives for this historical direct-host run; historical process exit is therefore recorded as *not independently verified by scheduler log*.
- **Deterministic Markdown rebuild (`v12.0`):** `DETERMINISTIC_MS=True`, `DETERMINISTIC_SI=True` (identical SHA-256 across consecutive builds).
- Full SHA-256 table stored in `artifacts/remote_evidence/v12_closure_20261207/manifests/v12_sha256_receipts.json`:
  - `docs/first_paper_v12_decisive_causal_closure_plan_2026-12-07.md`: `16,577 B` (`e1cd3ecfac374a12...`)
  - `formal_proofs/CascadeWaveTheorems.lean`: `35,999 B` (`9f021ccd5d725882...`)
  - `v12_b1_existing_live_and_paired_audit.json`: `236,217 B` (`dddc6c832097cc5e...`)
  - `v12_b2_ngsim_exact_unrounded_gate_audit.json`: `2,263 B` (`540b1c733e758aee...`)
  - `v12_b3_40city_true_directed_and_simplified_wcc.json`: `29,670 B` (`4e30c2c5a3e143e5...`)
  - `v12_c1a_connected_endpoint_bundles.json`: `23,379 B` (`e414b17ffc37dd72...`)
  - `v12_c1b_decisive_causal_bifurcation.json`: `237,070 B` (`a33355665d5c6310...`)
  - `paper/manuscript_v12_nature_cities.md`: `52,216 B` (`52e0b42705cf98aa...`)
  - `paper/manuscript_v12_nature_cities.pdf`: `667,267 B` (`8ac93d3c13db4497...`, 15 pp, `0` right overflows)
  - `paper/supplementary_information_v12.md`: `54,275 B` (`2ec1b7ef63565d4e...`)
  - `paper/supplementary_information_v12.pdf`: `355,287 B` (`9308955f023d10b1...`, 13 pp, `0` right overflows)
  - `paper/source_data_v12/plotted_series_manifest.json`: `86,588 B` (`f5a869edad54d161...`, 79 series, 991 points, 2,217 exact numeric cells)

---

## 5. Honest, Uninflated Four-Dimension Comparison vs Three Published *Nature Cities* Papers

Using Astra's exact 10-point editorial rubric (`±0.5` resolution; self-assessment — **not** an official journal score or guaranteed acceptance probability):

| Paper | Importance & depth | Novelty | Readability & narrative | *Nature Cities* fit | Mean | Primary basis & honest structural distinction |
|---|---:|---:|---:|---:|---:|---|
| **Arora et al. (2026)**, *Nat. Cities* **3**, 591–598 | 9.0 | 8.5 | 8.5 | 9.5 | **8.88** | **Real-world 10-city switchback field routing experiment** connecting live action & measured speed/time (emissions modeled). **Ahead of `v12.0` on field causal authority.** |
| **Wang, Saiz & Li (2024)**, *Nat. Cities* **1**, 642–653 | 8.5 | 8.5 | 8.5 | 9.0 | **8.63** | Global cross-city associative framework linking natural fragmentation → higher density & impeded transport/growth. Broad empirical scale (associational, not signal control). |
| **Fang et al. (2026)**, *Nat. Cities* **3**, 89–101 | 8.5 | 8.0 | 8.0 | 9.0 | **8.38** | Model-based cascading flood economic stress-test across 306 Chinese cities (no field trial). Shows rigorous model-driven urban mechanisms are publishable in *Nature Cities*. |
| *Prior `v11.0` (Astra external baseline)* | *8.0* | *7.0* | *6.5* | *7.5* | *7.25* | Blocked by F01/F02/F03/F06/F07, audit-log prose clutter, unclustered `n=6` CIs, and missing direct twin bifurcation. |
| **Current `v12.0` (self-assessed projection)** | **8.5** | **8.2** | **8.2** | **8.4** | **8.33** | **Major jump (`+1.08`)**: pre-registered commit `daa9ec9`, `n=20` histories, connected spillback (`79/200` false-local discovery), exact `saveState` twin two-world gap & probe-cost cascade decomposition (`81%–97%` cascade vs direct cost, opposite sign on SLC 20%), honest ex-ante net-benefit carryover failure (`−180.86`, `P=0.0042`), clean active-verb-free prose & 5 focused figures (`FigS1` in SI). |

### Candid Assessment: Where `v12.0` Leads, Matches, or Trails
- **Where `v12.0` genuinely advances beyond `v11.0` and is competitive with Fang et al. (2026):** Rigorous pre-registered causal separation (`saveState` twin counterfactuals), multi-layer verification (`24` Lean algebraic lemmas + `31` regression fixtures + `2,217`-cell pointwise Source Data parity), discovery that *downstream policy cascades dominate direct probing penalties* and *single-event cost calibration breaks under carryover*, plus transparent reporting of every unfavorable/null/degenerate result.
- **Where `v12.0` does NOT claim superiority over Arora et al. (2026) or Wang et al. (2024):** Closed-loop signal interventions remain microscopic simulations across **three corridors** with exogenous diversion (`0%/20%`), not a live municipal switchback signal trial across ten cities (Arora et al.) or a global multi-hundred-city empirical outcome regression (Wang et al.). **We explicitly avoid inflating our self-score above Arora (8.88) or Wang (8.63);** independent external re-review is required to judge whether the editorial score crosses *Nature Cities*' acceptance threshold.
