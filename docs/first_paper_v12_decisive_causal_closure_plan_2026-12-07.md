# Paper 1 v12.0 Pre-Registered Causal-Closure Revision Plan (2026-12-07)

- **Audited Baseline Commits**: `145d5a1` / `5ef0e93` (branch `codex/v2.2-t1-integrated-v8`, relative to `8f1f564 / 1111b6a / a6dd1eb`)
- **Independent Review Trigger**: GPT-6 Astra 14-page audit [`paper1_v11_independent_review_and_revision_plan_20261207.md`](audits/paper1_v11_independent_review_and_revision_plan_20261207.md) (11 finding groups `F01–F11` & 30-item adjudication of `R01–R30`; PDF: `output/pdf/paper1_v11_independent_review_and_revision_plan_20261207.pdf`; fixtures: `docs/audits/paper1_v11_review_assets_20261207/`)
- **Strict Pre-Launch Lock Rule (`F07`)**: This file and the exact worker scripts in `scripts/remote/v12_closure/` are committed to local Git **strictly before** submitting any `v12` `scheduleurm` job. **Zero** parameter, seed, horizon, shift length, event count, stratum, or stopping rule below may be altered silently. Any future deviation would be classified explicitly as a post-hoc exploratory amendment rather than pre-registered confirmation.
- **Retrospective `v11` Classification (`F07`, zero backfilling)**: Prior `v11` `first_paper_v11_unified_clock_scientific_revision_plan_2026-12-06.md` is left **unmodified**; because its parameter differences (`gamma`: 0.02→0.04, physics readouts: 600→720, live shifts: 864→1,152, shift length: 130→110 min, events/shift: 6→5, strata: 5→4 omitting BCN 20%, seeds) lack a separate pre-launch Git commit, the archived `v11` `c1_live_r2` batch is honestly classified as **revised developmental validation**.
- **Version Preservation**: All prior `v10` and `v11` manuscript/SI/figure/Source-Data deliverables remain untouched alongside `v12`.

---

## 1. Core Scientific Thesis & Target Title

- **Title (66 chars, zero punctuation, zero active verb — *Nature Cities* Article format)**:
  `Physical recovery and selective feedback in urban arterial control`
- **Core Falsifiable Proposition**:
  Local street disruptions create recovery lags after reopening and verification lags during sensing; upstream metering alters **both** subsequent traffic queues **and** which outcome labels can be observed. Consequently, evaluating or adapting a trigger without accounting for (i) **trigger-selected event heterogeneity** ($B_A = p_A G_A - (1 - p_A) C_A$), (ii) **finite-sample class-conditional quantile augmentation** ($k = \lceil (n_y + 1)(1 - \alpha_y)\rceil$), and (iii) **the distinction between realized history-conditional outcomes $Y_i(\mathcal{H}_i, 0; \pi_{>i})$ and all-baseline counterfactuals $Y_i(\bar{0})$** turns seemingly accurate risk classifiers into counterproductive control rules.

---

## 2. Locked Stage Map Closing All `F01–F11`

### Stage `V12-0` — Formal Lemmas, Launcher Fix & Fixture Regression Tests (Local)
- Add 2 algebraic helper lemmas to `formal_proofs/CascadeWaveTheorems.lean` (24 total; zero `sorry`, zero warnings, zero custom axioms; theorem count NOT marketed as novelty):
  - `theorem_6b_standard_augmented_quantile_threshold`: $\lceil (n+1)(1 - a_n/a_d)\rceil > n \iff (n+1)a_n < a_d$ (`F02`).
  - `theorem_6c_two_world_ht_gap_identity`: exact single-step Horvitz–Thompson discrepancy $q(e_{\mathrm{hist}}/q) - e_{\mathrm{base}} = e_{\mathrm{hist}} - e_{\mathrm{base}}$ (`F01`).
- Fix all 4 `Table S1` Lean correspondence entries (`theorem_2b`, `theorem_4a`, `theorem_4d`, `theorem_5c`; `F09`).
- Fix `scripts/remote/v11_closure/launch_v11_pipeline.py` write/read directory consistency (`--live-subdir`, default `c1_live_r2`, `--dry-run`; `F11`).
- Create `tests/test_v12_scientific_contracts.py` (9 tests regressing every Astra `v11` artificial fixture in `paper1_v11_review_assets_20261207/`).

### Stage `V12-B` — Existing-Asset Audits (Zero New Traffic Simulation)
1. **`V12-B1` (HPC via `scheduleurm` on existing 24 `results_v11/c1_live_r2/*.json` + SLC `r3_c3`)** → `artifacts/remote_evidence/v12_closure_20261207/v12_b1_existing_live_and_paired_audit.json`:
   - Strict **event-key** uniqueness check (`5,760/5,760` unique `(stratum, traj_id, global_idx, arm)` keys, `0` duplicates; explicitly noting `960` exogenous disruption slots and `6` independent adaptive histories/stratum; `F11`).
   - **Two-world label divergence (`F01`)**: exact disagreement counts `y_obs_sim != base_y` on un-metered & probed events; fraction of events where subsequent event `i+1` actuates inside `[t_issue, t_avail]`; separate coverage on observed subset vs realized `y_obs_sim` (unweighted & IPW) and vs external `base_y`.
   - **Trajectory-clustered inference (`n = 6` independent histories; `F03`)**: raw 6 trajectory means, exact paired $t_5$ 95% CI, paired cluster bootstrap 95% CI (resampling whole 8-shift trajectories, `10,000` reps, seed `20261271`), exact sign/Wilcoxon test, and trajectory-clustered simultaneous max-$|t|$ movement-class CIs side-by-side with prior 48-row non-adaptive estimates.
   - **Direct paired strategy-vs-strategy contrasts (`F10`)**: SLC `N = 200` static replay & `v11` live `n = 6` paired differences (`Always_Meter − ACI`, `ACI_Ref − ACI_Cens`, `ACI_Ref − PriorCal_Prob`, etc.).
2. **`V12-B2` (Existing NGSIM Peachtree raw `0.1-s` CSV; `F08`)** → `v12_b2_ngsim_exact_unrounded_gate_audit.json`:
   - Full unrounded `float64` audit checking every ambiguous vehicle (`542` overlapping `v_length` entities) against the `[L - 10, L + 60]` rear-bumper inclusion gate (`run_v10_ngsim_ambiguity_audit.py:148`) and cycle admission gate (`q_at_g >= 10.0 m`).
   - Exact count of gate-crossing unknown cycles vs provably gate-invariant cycles, outward-rounded conservative `[lb, ub]` intervals, minimum safety margins (m) to `5.0 m` and `10.0 m`, and separate `union (n=148)` max-growth handling (`NA` / exact unrounded bound if gate-invariant; never copied from `common 147`).
3. **`V12-B3` (Existing 40-city OSM `4×4 km` snapshot, SHA-256 verified against `global_osm_40city_snapshot_sha256.json`; `F06`)** → `v12_b3_40city_true_directed_and_simplified_wcc.json`:
   - Side-by-side comparison of: (i) undirected geometric signal chain (`L_sig_geom_undir`, renamed `v11`), (ii) **true legally oneway-directed signal-to-signal chain (`L_sig_dir`)** honoring OSM `oneway` & `junction=roundabout` with ordered `(cs, cc)` pairs, (iii) raw-vertex cluster-induced WCC (`5,941` diagnostic), (iv) **degree-2-simplified cluster-induced subgraph WCC (`simplified_boeing_wcc`)** contracting non-junction degree-2 vertices first, and (v) 40-m shortest-path consolidation (`path40`).

### Stage `V12-C1` — Single Decisive Pre-Registered Causal-Bifurcation Experiment (HPC `node001..node007` via `scheduleurm`)

**Central Unknown (`F01`, `F02`, `F03`, `F04`, `F05`, `F10`)**: Under a blockage-connected queue-spillback endpoint (`Y_conn_25m`) and an exact pre-decision same-state counterfactual estimand $Y_i(\mathcal{H}_i, 0; \pi_0)$ evaluated by `traci.simulation.saveState` twin branching, does live `q = 20%` Horvitz–Thompson probing accurately calibrate the history-conditional target it actually observes, how does **standard augmented finite-sample Mondrian** diverge from **capped max-rank Mondrian**, what share of the live probing delay gap is direct single-event probe cost versus downstream policy divergence, and how does a decision-time feasible **ex-ante net-benefit trigger** perform relative to fixed baselines?

- **Locked Connected-Queue Spillback Endpoint (`Y_conn_25m`, `F04`)**:
  At each 1-s step $t \in (t_{\mathrm{issue}}, t_0 + 1200]$, project all slow/stopped vehicles ($v \le 1.5\text{ m s}^{-1}$) on `crit_block_edges` onto upstream distance $d$ from the downstream stop line ($d_{\mathrm{front}} = L_{\mathrm{crit}} - (\mathrm{off}_e + x_{\mathrm{pos}})$, $d_{\mathrm{rear}} = d_{\mathrm{front}} + L_{\mathrm{veh}}$). Starting from a downstream anchor ($d_{\mathrm{front}} \le 25.0\text{ m}$), expand upstream while rear-to-front gap $d_{\mathrm{front},j} - d_{\mathrm{rear},i} \le 15.0\text{ m}$.
  - Primary endpoint **`y_conn_25m`**: `1` iff the contiguous downstream-anchored chain tail reaches $d_{\mathrm{rear}} \ge L_{\mathrm{crit}} - 25.0\text{ m}$ (within `25.0 m` of the upstream junction entry of `crit_block_edges[0]`) for `>= 1 s`.
  - Pre-registered secondary connected endpoint **`y_conn_sust5s`**: persists `>= 5` consecutive seconds.
  - Pre-registered diagnostic endpoints logged verbatim alongside: `y_conn_blk_25m` (also requiring `>= 1` slow vehicle on `block_edge`), `y_local_25m` (disconnected entry contact, replicating `v11` definition).
- **Part 1 (`V12-C1a`: Calibration & Connected-Endpoint Collection — `900` single-event `2,700-s` SUMO runs, `30` HPC shards × `30` runs)**:
  - Cities: `slc_700e_sb_osm` (`1,396.5 veh/h`, seeds `91001..91200`, `cat_seed=20261281`), `paris_bsg_osm` (`869.8 veh/h`, seeds `92001..92200`, `cat_seed=20261282`), `barcelona_imd_1875` (`1,874.9 veh/h`, seeds `93001..93200`, `cat_seed=20261283`).
  - Strictly disjoint single frozen split per city: **`train`: `inc_id 1..100` (`0.85–1.15×` nominal)**; **`cal`: `inc_id 101..200` (`0.85–1.15×` nominal)**.
  - Paired metered counterfactuals on `cal` (`inc_id 101..200`, `0%` bypass for all 3 cities + `20%` bypass for SLC = **`400` metered `cal` runs**, so total `V12-C1a` = `600 baseline + 100 SLC-20% baseline + 400 metered cal = 1,100` single-event runs across **`22` HPC shards × `50` runs**!).
  - Purpose of paired `cal` runs: freeze $(\hat{G}_{\mathrm{cal}}, \hat{C}_{\mathrm{cal}})$ strictly on `cal` (`inc_id 101..200`) for the decision-time feasible `ExAnte_NetBenefit` arm with **zero** exposure to live trajectories!
  - **Locked Eligibility / Stopping Rule**: A stratum advances to `V12-C1b` on `y_conn_25m` iff `train` has `>= 5` positives AND `>= 5` negatives AND `cal` has `>= 1` positive AND `>= 1` negative. If `y_conn_25m` fails, test the **single** pre-registered fallback `y_conn_sust5s` under the same rule. If still failing, **STOP** for that city and report degeneracy verbatim (NO ad-hoc occupancy threshold substitution!).
- **Part 2 (`V12-C1b`: Independent Adaptive Histories with Exact Same-State Pre-Decision Twin Bifurcation)**:
  - Eligible strata pool: `slc_b0` (`seed_off=95100`), `slc_b20` (`seed_off=95400`), `bcn1875_b0` (`seed_off=95700`), `paris_b0` (`seed_off=96000`) — strictly filtered by the `V12-C1a` eligibility rule above.
  - **Independent Statistical Unit**: **`N_traj = 20` independent adaptive histories per eligible stratum** (`traj_id = 1..20`; **1 `scheduleurm` shard = 1 complete un-sliced trajectory**, 8 CPUs/shard, `20 × n_eligible` shards total!).
  - **Trajectory Structure**: **`4` sequential `90-min` (`5,400 s`) shifts per trajectory** (`shifts 1..2` nominal `0.85–1.15×`, `shifts 3..4` `+15%` demand surge `1.00–1.30×`; seed = `seed_off + traj_id * 10 + shift_idx`). **`4` physically imposed overlapping blockages per shift** (`t_0 = 600 + slot * 900 + U[-30, 30]`, `slot ∈ {0, 1, 2, 3}`, `dur_s ∈ [60, 480]`, `t_issue = t_0 + 60`, `t_act = t_0 + 70`, label horizon `H = 1,200 s` → `900 s < 1,200 s` genuine within-shift overlap; **`16` decision events per history = `320` events per stratum**). **Physical continuity**: traffic and signal states carry over among the 4 blockages inside each 90-min shift; across the 4 shifts only the calibration state $(\alpha_0, \alpha_1, \text{feedback heap})$ carries over while traffic is reinitialized.
  - **Frozen ACI & Probing Parameters**: `alpha_target = 0.10`, `gamma = 0.04`, `clip = [0.001, 0.999]`, `q_probe = 0.20` (uniform RNG `probe_u` pre-drawn per `(traj_id, shift_idx, slot)` for identical pairing!).
  - **7 Frozen Control Arms** (identical `demand_hash` per `(traj_id, shift_idx)`):
    1. `Baseline_Fixed` (all-baseline counterfactual world $\bar{0}$)
    2. `Always_Meter` (always apply corridor metering rule)
    3. `PriorCal_Prob` (single probability threshold frozen at `cal` negative-class standard augmented `1 - alpha` quantile; falls back to `cal` `90th` percentile if augmented `= 1.0`, logged explicitly)
    4. `ExAnte_NetBenefit` (acts iff $\hat{p}_i \hat{G}_{\mathrm{cal}} - (1 - \hat{p}_i)\hat{C}_{\mathrm{cal}} > 0$, using ONLY `cal` paired counterfactual means $\hat{G}_{\mathrm{cal}}, \hat{C}_{\mathrm{cal}}$; if $\hat{G}_{\mathrm{cal}} \le 0$ and $\hat{C}_{\mathrm{cal}} \ge 0$, never acts; if $\hat{G}_{\mathrm{cal}} > 0$ and $\hat{C}_{\mathrm{cal}} \le 0$, acts always!)
    5. `Mondrian_Aug_Censored` (**standard finite-sample augmented quantile**: $k = \lceil (n_y + 1)(1 - \alpha_y)\rceil$, $q_y = 1.0$ if $k > n_y$, $0.0$ if $k \le 0$; strict $\hat{C}_i = \{1\}$, `q = 0%`)
    6. `Mondrian_Aug_IPW20` (standard augmented quantile; strict $\hat{C}_i = \{1\}$, live `q = 20%` random holdout probe with weight $w = 1/q = 5.0$)
    7. `Mondrian_Cap_IPW20` (capped max-rank quantile $k_{\mathrm{cap}} = \min(n_y, \max(1, k))$; strict $\hat{C}_i = \{1\}$, live `q = 20%` random holdout probe with $w = 5.0$)
  - **Exact Same-State Pre-Decision Twin Bifurcation (`traci.simulation.saveState` + `--load-state`)**:
    On `Mondrian_Aug_IPW20` and `Mondrian_Cap_IPW20`, at every eligible event `i` (`is_s1 == True`) at `t_issue = t_0 + 60 s`, save the exact pre-decision SUMO state + deep-copied `FairNEMAControllerV8` state and execute a fast twin rollout over `[t_issue, min(5400, t_0 + 1200)]` toggling **only** `A_i` under frozen continuation $\pi_{>i} = 0$ (no metering on event `i+1` during the 1,200-s window). This directly measures:
    - Exact history-conditional no-action label $Y_i(\mathcal{H}_i, 0; \pi_0)$ for **every** event (even when `A_i = 1`!).
    - Exact three-way label concordance: $Y_i(\mathcal{H}_i, 0; \pi_{>i})$ vs $Y_i(\mathcal{H}_i, 0; \pi_0)$ vs $Y_i(\bar{0})$.
    - Exact single-event direct probe delay delta $\Delta D_i^{\mathrm{twin}} = D_{\mathrm{win}}(\mathcal{H}_i, 0) - D_{\mathrm{win}}(\mathcal{H}_i, 1)$ (in-window cumulative vehicle-hours) separating direct probe cost from downstream policy/feedback divergence!
  - **Primary Statistical Inference**: Paired across the **`N_traj = 20` independent trajectories** (mean, paired $t_{19}$ 95% CI, paired cluster bootstrap 95% CI with `10,000` reps, paired Wilcoxon P-value, direct paired arm-vs-arm differences, and trajectory-clustered simultaneous max-$|t|$ movement-class 95% CIs).
  - **Stopping Conditions**: Report all positive, null, conservative (e.g., standard augmented `q_0 = 1.0` zero-actuation), and unfavorable outcomes verbatim. Never expand budget, tune thresholds, or switch endpoints after inspecting `V12-C1b` outputs.

### Stage `V12-4–5` — Publication-Grade Figures, Pointwise-Verified Source Data & Zero-Jargon Narrative Overhaul
- **5 or 6 crisp focused main figures** (Global 40-city OSM geometry moved to **Supplementary Fig. S1** or streamlined Fig. 6 with zero unsupported "exact" overclaim — wait: moving 40-city static OSM to **Extended Data / Supplementary Fig. S1** OR keeping 5 tightly focused causal main figures makes the *Nature Cities* narrative 2× sharper and stops reviewers from reading static geometry as a universal operating law! Locked choice: **5 razor-sharp main figures `Fig1..5` + Supplementary Fig. S1 (`40-city OSM directed & simplified WCC`)**, keeping every single visual data asset while giving main text maximum causal focus!).
- **Strict editorial polish** (`R23`, Astra §5.3–5.5, user 4 writing rules):
  - Purge ALL audit-log / engineering jargon (`zero proof placeholders`, `zero warnings`, `zero custom axioms`, `duplicate-rejecting key checks`, `verified primary runs`, `demoted auxiliary`, `superseding prior audit`, byte/hash/UTC/wall-time logs in SI Note 8 → moved strictly to internal non-submission traceability archive!).
  - Remove historical bug-fixing triumphalism (old truncated pressure bug `+46%→-8.8%` stays strictly in internal archive / brief methods footnote, NOT Discussion lead finding!).
  - Structure every paragraph **Conclusion → Mechanism → Exact Condition**; delete pure CYA filler; Discussion uses 3 thematic subheadings; single clean `Scope` paragraph at end of Discussion.
  - **Table 1**: unified estimand–information–evaluation–unit hierarchy. **Table 2**: same-regime policy trade-offs (NO "uniformly best-performing" claim; direct paired differences reported!).
- **100% Pointwise Numeric Source Data Parity**: `verify_v12_scientific_integrity.py` checks **exact row counts, x/y values, and error bars** (not just `(panel, series)` presence; `F11`).
- **Final Local Traceability Archive & Clean Local Git Commit** (NEVER `git push`).
