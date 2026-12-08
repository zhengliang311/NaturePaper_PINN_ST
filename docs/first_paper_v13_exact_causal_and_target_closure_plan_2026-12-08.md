# Paper 1 v13.0 Pre-Registered Plan: Exact Pathwise Restoration, Homogeneous All-Event Counterfactual Targets, Zero-Residual Hybrid-Policy Causal Decomposition & Editorial Refinement

- **Created / Locked Date**: `2026-12-08` (committed locally to Git **strictly prior to any `v13` `scheduleurm` task dispatch**)
- **Baseline Commits**: `daa9ec9` (v12 pre-reg) → `4012f55` (v12 deliverables) → `2b6122d` (v12 archival traceability report)
- **Trigger Review**: GPT-6 Astra independent 14-page audit of `2b6122d` (`docs/audits/paper1_v12_independent_review_and_revision_plan_20261208.md`, findings `D01–D11`, `R01–R30` carryover)
- **Historical Preservation Rule**: Every existing `v10`, `v11`, and `v12` paper file, figure, Source Data CSV, plan file (`first_paper_v11_*.md`, `first_paper_v12_*.md`), and archived `v12` shift shard remains **unmodified**. All new `v13` code writes solely to `results_v13/v13_r1/` on HPC and `artifacts/remote_evidence/v13_closure_20261208/` and `paper/*v13*` locally. No new cities, no new algorithms, no seed/gamma/threshold hunting, no retroactive replacement of the pre-registered primary endpoint.

---

## 1. Exact Scope & Mapping to Astra Findings `D01–D11`

| ID | Priority | Core Defect in `v12.0` (`2b6122d`) | Locked `v13.0` Resolution | Verification Gate |
| :--- | :--- | :--- | :--- | :--- |
| **D01** | P1 | `cov_vs_same_state_twin_Y_H_0` mixed `Y_i(H_i,0;pi_0)` on `{1}` alerts with `Y_i(H_i,0;pi_{>i})` on non-alerts; `exact_for_all_events=true` set solely by arm name; `Censored` lacked same-state target. | Run **`V13-C1` (`c1_homogeneous_targets`)** across **all 3 adaptive arms** (`Mondrian_Aug_Censored`, `Mondrian_Aug_IPW20`, `Mondrian_Cap_IPW20`) and **all 960 events/arm** (`2,880` arm-events; alerted AND non-alerted), computing **three strictly homogeneous, unmixed all-event targets**: (1) external baseline $Y_i(\bar{0})$, (2) fixed no-future-action $Y_i(\mathcal{H}_i,0;\pi_0)$, and (3) true closed-loop continuation $Y_i(\mathcal{H}_i,0;\pi_{>i})$ (exact estimand observed by online IPW). Also report direct `IPW20 - Censored` coverage differences within the same world family and compare against `v12`'s hybrid `tilde{Y}_i`. | `exact_homogeneous_all_events` requires **100% explicit same-world labels (`0` nulls, `0` world mixing)**; unit-tested in `test_v13`. |
| **D02** | P1 | `saveState` omitted `--save-state.rng` and used default precision 2 (`sigma=0.4` stochastic driving); no same-policy reload shadow check; internal twins omitted safety stats. | Run **Pre-Gate `V13-C0` (`c0_fidelity`)** BEFORE bulk launch on 9 non-trivial forks (3 strata × 3 shifts), comparing unbroken original runs against: (a) `saveState` v12 default (no RNG, prec 2), (b) `saveState` with `--save-state.rng true --save-state.precision 8`, and (c) **common-prefix replay from `t = 0`** (identical route, seed, `A_{<i}`). Lock exact threshold below. Record full safety stats (`collisions`, `teleports`, `safety_violations`, `max_cont_green_zone`) on **every** counterfactual branch. | See Section 2 hard stop rule (`max |pos_diff| == 0.0`, `max |spd_diff| == 0.0`, `0/9` label flips, `max |delay_diff| <= 1e-9`). |
| **D03** | P1 | `81.0%` (`+11.31 / +13.96`) was an arithmetic residual (`5,400 s` full-shift common-OD minus overlapping truncated `[t_issue, t_0+1200]` occupancy integral). | Run **`V13-C2` (`c2_telescoping_decomp`)** across all 240 shifts (`3 strata × 20 trajectories × 4 shifts`): exact **common-horizon `5,400 s` full-shift common-OD telescoping & 2-player symmetric Shapley decomposition** between `Mondrian_Aug_IPW20` (`a^I ∈ {0,1}^4`) and `Mondrian_Aug_Censored` (`a^C ∈ {0,1}^4`) (and `Cap_IPW20` vs `Censored`), isolating: (i) single-probe in-window effect `[t_issue, t_0+1200]`, (ii) single-probe post-window physical tail `(t_0+1200, 5400]`, (iii) multi-probe interaction, (iv) endogenous non-probe adaptive/carryover flips `E_slot`, plus exact forward/reverse interaction `I_{probe x adapt}` and chronological `k=0..3` telescope. Zero unattributed residual! | `max |sum_terms - (J_I - J_C)| <= 1e-9 veh-h` on every shift and trajectory; `n = 20` `t_19` 95% CIs on every component; Lean 4 `theorem_6e`. |
| **D04** | P1/P2 | Endpoint named as "continuous chain from downstream blockage"; SI Alg. S1 wrote `E_crit union e_blk`; pooled across lanes without `laneID`. | Keep pre-registered `y_conn_25m` **unchanged** as primary endpoint, renamed strictly to **"downstream-stop-line-anchored longitudinal slow-vehicle chain across the critical link"** (`y_chain_25m`). Rewrite SI Alg. S1 line-for-line to match `E_crit` only (`conn_blk` as secondary diagnostic). Report **both** SLC denominators (`79/200 = 39.5%` of all baseline episodes; `79/142 = 55.6%` of legacy local-contact positives). Run bounded secondary sensitivity **`V13-C1-lane`** (600 baseline runs, exact `C1a` seeds) measuring strict same-`laneID` contiguous chains (`y_lane_chain_25m`) and cross-junction blockage-spanning chains (`y_blk_conn_lane`, `y_blk_conn_pooled`). | Exact integer parity with `V12-C1a` pooled primary (`63/200` SLC, `177/200` BCN, `199/200` Paris). |
| **D05** | P2 | Methods/SI miswrote snapshot `t_0+69 s` (code: `t_0+60 s`), window `(t_0, t_0+1200]` (code: `(t_0+60, t_0+1200]`), admission `cal >= 10/class` (code: `train >= 5/class & cal >= 1/class`), omitted 100 SLC 20% baseline in `1,100`, CV comment said stratified. | Fix all five descriptions in Main Methods, SI Algorithms S1–S2, and archive (also record historical `first_paper_v12` line-51 title typo in errata without altering committed `daa9ec9`). | Exact regex check in `verify_v13_scientific_integrity.py`. |
| **D06** | P2/P3 | SI line 19 gave total count difference `n1 dG - n0 dC` for per-actuation `B_A`; NGSIM strict intervals `[19.65, 20.83]` rounded inward. | Fix SI average selection-bias equation (`p_A dG - (1-p_A) dC`), verify with Lean 4 `theorem_6d`. Enforce **outward** rounding on all strict NGSIM intervals: `[19.64, 20.84]` m (2 dec), `[19.645, 20.835]` m (3 dec), tail `[9.123, 10.283]` m (3 dec). | Lean `26/26` + outward rounding test in `test_v13`. |
| **D07** | P2 | `P=0.938` described as "matching always-meter"; SI Table S8 showed `P = 0`; mean CI vs Wilcoxon estimands unexplained; new `n=20` dynamic shift simultaneous movement equity omitted from main/SI tables. | Replace "matching" with "no paired difference detected" + exact `t_19` CI. Extract exact unrounded Wilcoxon `P`-values for SLC `n = 200` Table S8 in **`V13-B`** (scientific notation, never `P = 0`). Explain mean vs signed-rank estimands. Report full **`n = 20` dynamic simultaneous max-`|t|` movement-level 95% CIs** directly from `c1b_live` shards. | Zero `P = 0` matches in SI/main gate. |
| **D08** | P2 | Missing three directly adjacent nearest neighbors: selective labels, performative prediction, stateful performative prediction. | Cite and distinguish **Lakkaraju et al. (2017, KDD)**, **Perdomo et al. (2020, ICML)**, and **Brown, Hod & Kalemaj (2022, AISTATS)** (58 sequential refs). Anchor novelty strictly to conservation-coupled, finite-storage urban arterial control with costly action withholding and homogeneous vs all-baseline target separation. | 58/58 sequential citation verification. |
| **D09** | P2 | `Fig. 5b` mixed developmental Paris `n=6` realized bar with `n=20` twin coverage under same legend; `Fig. 5c` plotted unattributed `81%` residual without CIs. | Redesign **`Fig. 5`**: (a) 4-tier endpoint taxonomy (`local`, primary `chain`, `same-lane`, `blockage-linked`), (b) strictly homogeneous all-event negative coverage across 3 pure worlds ($Y(\bar{0})$, $Y(\mathcal{H},0;\pi_0)$, $Y(\mathcal{H},0;\pi_{>i})$) with developmental Paris in a visually separated sub-panel, (c) exact zero-residual `5,400 s` Shapley/telescoping causal decomposition with **`n = 20` 95% CIs on every component**, (d) full-policy delay changes (`n = 20`, `t_19` CIs). Declutter `Fig. 1b`, `Fig. 2`, `Fig. 3`, `Fig. 4`. | Exact pointwise CSV verification in `verify_v13` + visual pixel audit of every figure. |
| **D10** | P3 | OSM `<= 45°` only checked at multi-successor forks; `"passing vehicles yield"` over-attributes loop FPR; Table 1 merged CA/Paris/Austin under `[31]`, labeled UDOT 5,471 as days; code IDs like `NoAbstain_AllNonZero`; PDF p.11 near-empty whitespace. | Fix all five exact items + restructure **Introduction** into a 4-paragraph *Nature Cities* arc + strip defensive audit clutter from Main Results (conclusion → reason → concrete conditions; eliminate sentences that only defend against hypothetical attacks without advancing the argument; tighten `Scope and limitations` once at end of Discussion) + optimize LaTeX floats/page breaks to eliminate sparse page whitespace. | Full page-by-page rendered PDF inspection (`0` right overflows, no near-empty dangling pages). |
| **D11** | P2 | SLC 20% failure attributed solely to single-event cost carryover; shared 0%-bypass logistic model undisclosed. | Disclose explicitly that SLC 20% reuses the 0%-bypass logistic probability model & conformal score pool while calibrating `(G_cal, C_cal)` on paired 20%-bypass episodes. Run zero-new-SUMO **`V13-B`** score/calibration shift diagnostic comparing 0% vs 20% baseline calibration episodes (`n = 100` each: AUROC, Brier, mean `p_hat`, prevalence). Frame failure accurately as combined bypass-distribution + single-to-multi-event transfer failure. | Exact numbers from `v13_b_existing_c1_and_stats_audit.json`. |

---

## 2. Hard Pre-Registered Pass/Stop Rules for `V13-C0` (Restoration Fidelity Gate)

Before launching ANY bulk `V13-C1` or `V13-C2` shard, `V13-C0` tests **9 non-trivial forks** (strata `slc_b0`, `slc_b20`, `bcn1875_b0` × trajectories `1, 2, 3`; shift `1` for traj 1–2, shift `3` surge for traj 3; first metered or alerted slot `si ∈ {0, 1}` under `Mondrian_Aug_IPW20`). On each fork, the unbroken original run (`0 → 5,400 s`) is compared against three candidate continuation methods executing the **exact same action vector `(a_0, a_1, a_2, a_3)`**:

1. `saveState_v12_default`: `saveState` without `--save-state.rng` (default precision 2), reloaded with identical `--seed`. (Diagnostic quantifying `v12`'s actual restart artifact.)
2. `saveState_rng_prec8`: `saveState` with `--save-state.rng true --save-state.precision 8`, reloaded with identical `--seed`.
3. `common_prefix_replay_t0`: independent SUMO launch from `t = 0` using identical `.net.xml`, `.rou.xml`, `--seed`, and identical `A_{<i}` through `t_issue_i`, continuing identical `A_{\ge i}`.

**Exact Equivalence Criterion (all 9/9 forks must satisfy EVERY condition):**
- At fork instant `t = t_issue_i`: identical active vehicle ID set; `max |lanePosition diff| == 0.0 m`; `max |speed diff| == 0.0 m/s`; identical TLS phase index and remaining phase timer across all zone signals; identical blocked-lane `maxSpeed` values; identical critical-link chain tail (`0.0 m` diff).
- Across `[t_issue_i + 1, hor]` and full `[0, 5,400 s]`: `0 / 9` label flips on `y_chain_25m` and `y_lane_chain_25m`; `max |occ_vehh_diff| <= 1e-9 veh-h`; `max |common_od_delay_diff| <= 1e-9 veh-h`; identical `collisions`, `teleports`, `safety_violations`, and `max_cont_green_zone`.

**Method Selection Rule (fixed before running):**
- If `saveState_rng_prec8` passes **9/9** strictly (`<= 1e-9`), select `saveState_rng_prec8` (fastest bit-exact).
- Else if `common_prefix_replay_t0` passes **9/9** strictly (`<= 1e-9`), select `common_prefix_replay_t0` (strictly eliminates all SUMO serialization limitations!).
- Else **HALT** bulk `V13-C1`/`V13-C2` launch and retract all path-exact counterfactual claims in favor of stochastic-restart conditional contrasts.

---

## 3. Exact Locked Shard & Key Budgets (`V13-B`, `V13-C0`, `V13-C1`, `V13-C2`)

All parameters stay 100% locked to `v12` (`daa9ec9`): `N_traj = 20`, `4 shifts/traj` (`2` nominal, `2` `+15%` surge), `SHIFT_END_S = 5400`, `4 events/shift`, `EVENT_SPACING_S = 900`, `LABEL_HORIZON_S = 1200`, `t_issue = t_0 + 60`, `t_act = t_0 + 70`, `alpha = 0.10`, `gamma = 0.04`, `clip = [0.001, 0.999]`, `q_probe = 0.20`, identical seeds `91001..96000` (`c1b`) and `1..200` (`c1a`).

| Sub-stage | Shards | Exact Unit / Scope | Expected Unique Keys | Key Merge Assertions |
| :--- | ---: | :--- | :--- | :--- |
| **`V13-B`** | 1 | Existing `c1a_cal` (`22`), `c1b_live` (`60`), `v10` SLC `n=200` (`r3_c1/r3_c3`) | `1,100` C1a + `1,680` shifts + `6,720` events | `0` dup, exact Cartesian sets, exact unrounded `P`-values |
| **`V13-C0`** | 1 | 9 non-trivial forks × 4 methods (`unbroken` + 3 candidates) | `9` forks × `3` comparisons | Hard stop rule above |
| **`V13-C1-lane`** | 12 | 3 cities × `200` baseline runs (`50/shard`, `C1a` seeds `1..200`) | `600` `(city, ep_id)` | `0` dup, exact match to `V12-C1a` `y_chain_25m` (`63/177/199`) |
| **`V13-C1-hom`** | 60 | 3 strata × `20` traj × `3` adaptive arms × `16` events (`1 traj/shard`) | `2,880` `(stratum, traj, global_idx, arm)` | `0` dup, `0` nulls on `Y(H,0;pi_0)` & `Y(H,0;pi_{>i})`, exact parity with `v12` `acted/y_obs/delay` |
| **`V13-C2-tel`** | 60 | 3 strata × `20` traj × `4` shifts (`Aug_IPW20` & `Cap_IPW20` vs `Aug_Censored`) | `240` shifts × `2` pairs | `0` dup, `max |sum_terms - (J_I - J_C)| <= 1e-9 veh-h`, exact `a^C/a^I` delay parity with `v12` |

All trajectories in `V13-C1-hom` and `V13-C2-tel` run un-sliced per shard (`1 traj = 4 shifts`) with full safety instrumentation (`collisions`, `teleports`, `safety_violations`, `max_cont_green_zone`, `summary_xml_verified`) on **every** counterfactual rollout. Remote aggregation runs on HPC; only compact verified JSON summaries are pulled locally (`scheduleurm` rule).

---

## 4. Exact Full-Shift Hybrid-Policy Decomposition Formulas (`V13-C2`)

For any shift `s` with realized 4-bit action vectors `a^C = (a_0^C, a_1^C, a_2^C, a_3^C)` (`Mondrian_Aug_Censored`) and `a^I = (a_0^I, a_1^I, a_2^I, a_3^I)` (`Mondrian_Aug_IPW20` or `Cap_IPW20`):

- Direct randomized probe withhold set: $\mathcal{P}_s = \{k \in \{0,1,2,3\} : \text{probed}_k^I = 1,\; a_k^I = 0,\; a_k^C = 1\}$.
- Endogenous non-probe action flip set: $\mathcal{E}_s = \{k \in \{0,1,2,3\} : a_k^I \neq a_k^C\} \setminus \mathcal{P}_s$.
- Probe-only hybrid: $a_k^H = 0$ if $k \in \mathcal{P}_s$ else $a_k^C$.
- Adapt-only hybrid: $a_k^{H'} = a_k^I$ if $k \in \mathcal{E}_s$ else $a_k^C$.
- Single-probe shift (for each $k \in \mathcal{P}_s$): $a^{C,-k}$ equals $a^C$ with only bit $k$ set to `0`.

Then under the **same full `5,400 s` common-OD excess-delay ledger** $J(a)$:
1. **Symmetric 2-player Shapley decomposition** (order-invariant):
   $$J(a^I) - J(a^C) \equiv \Phi_{\mathrm{probe}} + \Phi_{\mathrm{adapt}},$$
   $$\Phi_{\mathrm{probe}} = \tfrac{1}{2}\big([J(a^H)-J(a^C)] + [J(a^I)-J(a^{H'})]\big),\quad \Phi_{\mathrm{adapt}} = \tfrac{1}{2}\big([J(a^{H'})-J(a^C)] + [J(a^I)-J(a^H)]\big),$$
   with exact interaction $I_{\mathrm{probe}\times\mathrm{adapt}} = [J(a^I)-J(a^H)] - [J(a^{H'})-J(a^C)]$.
2. **4-term forward telescoping decomposition** (zero residual):
   $$J(a^I) - J(a^C) \equiv \underbrace{\sum_{k\in\mathcal{P}_s} d_k^{\mathrm{in\text{-}win}}}_{\Delta_{\mathrm{probe}}^{\mathrm{in\text{-}win}}} + \underbrace{\sum_{k\in\mathcal{P}_s}\!\big([J(a^{C,-k})-J(a^C)] - d_k^{\mathrm{in\text{-}win}}\big)}_{\Delta_{\mathrm{probe}}^{\mathrm{tail}}} + \underbrace{\Big([J(a^H)-J(a^C)] - \sum_{k\in\mathcal{P}_s}[J(a^{C,-k})-J(a^C)]\Big)}_{\Delta_{\mathrm{probe}}^{\mathrm{multi}}} + \underbrace{[J(a^I)-J(a^H)]}_{\Delta_{\mathrm{adapt}\mid\mathrm{probe}}},$$
   where $d_k^{\mathrm{in\text{-}win}} = \frac{1}{3600}\sum_{t=t_{\mathrm{issue},k}}^{\min(5399,t_{0,k}+1200)} [N(a^{C,-k},t) - N(a^C,t)]$ is the exact single-probe in-window system-occupancy difference (`getMinExpectedNumber()`).
3. **Chronological slot-by-slot telescope**: $h^{(0)} = a^C$, $h^{(m)}$ adopts $a_k^I$ for $k < m$ and $a_k^C$ for $k \ge m$ ($m = 1,\dots,4$), verifying $\sum_{m=1}^4 [J(h^{(m)}) - J(h^{(m-1)})] \equiv J(a^I) - J(a^C)$.

All components are reported as **per-shift means clustered by independent adaptive history (`n = 20`)** with $t_{19}$ 95% CIs and two-sided Wilcoxon signed-rank $P$-values. All zero, negative, and non-significant terms are retained verbatim.

---

## 5. Stop Conditions & Non-Negotiable Integrity Guardrails

- **No post-hoc retuning** of $\gamma$, $\alpha$, $q_{\mathrm{probe}}$, endpoint thresholds, features, CV splits, or seeds.
- **No suppression of unfavorable results**: Paris 99.5% stop, SLC 20% `ExAnte` failure, `< 90%` finite-horizon negative coverage, `80.34%` short-incident `PPV*`, BCN 4L CI spanning zero, and non-significant `n = 20` contrasts remain verbatim.
- **Reporting honesty**: `verify_v13_scientific_integrity.py` passing `TOTAL_ERRORS=0` is explicitly declared a *bounded technical check*, never independent peer review or field-trial validation. All 58 bibliography entries record exact reading tier without claiming unverified full-text reading.
- **4-dimension benchmark restraint**: Scores against Arora et al. (2026), Wang et al. (2024), and Fang et al. (2026) remain uninflated editorial self-assessments (`±0.5` resolution).
