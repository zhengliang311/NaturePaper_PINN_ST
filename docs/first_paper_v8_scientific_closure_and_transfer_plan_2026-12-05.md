# Paper 1 v8.0 Scientific Closure, Transferable Governance Rule & Independent Out-of-Sample Validation Plan

**Date:** 2026-12-05  
**Baseline:** Local commits `9eb025e` & `11698ca` (v7.0)  
**Trigger:** Independent 42-page forensic audit (`docs/audits/paper1_v7_independent_review_and_revision_plan_20261205.md`, `output/pdf/paper1_v7_independent_review_and_revision_plan_20261205.pdf`, plus reference text revisions `paper/manuscript_v7_audit_revision_20261205.md` and `paper/supplementary_information_v7_audit_revision_20261205.md`)  
**Target Journal:** *Nature Cities* (Article: Title $\le 90$ chars, Abstract $\le 150$ words, Main Text $\le 3,500$ words without `## Introduction`, Methods $\le 3,000$ words, $\approx 50$ references, $\le 8$ display items)

---

## 1. Strategic Objective: Closing All 24 Residual Audit Findings AND Elevating the Paper to *Nature Cities* Standard

The v7 independent audit verified major progress (official Peachtree signal logs, session separation, `EC 105` vs `EC 102/104` correction, decoupled RNG, Common-OD accounting, manifest-exact testing) while uncovering **five conclusion-level technical flaws (`F01, F02, F05, F06, F09–F13`)** and a **structural *Nature Cities* positioning gap** relative to Arora et al. (2026, *Nat. Cities* 3, 591–598), Fang et al. (2026, *Nat. Cities* 3, 89–101), and Wang, Saiz & Li (2024, *Nat. Cities* 1, 642–653):

1. **Close ALL 24 audit items (`F01–F24`) at the code, mathematical, statistical, and visual level**—never by text-only relabeling where a real defect exists.
2. **Unify H1 + H2 + H3 into ONE Pre-Specified, Ex-Ante Computable Urban Disruption Operating Law** (*Recovery–Observability–Storage Rule*) and verify it via TWO bounded, decisive tests that eliminate the conceptual disconnect in v7:
   - **Test 1 (H2 $\to$ H3 Closed-Loop Uncertainty Coupling)**: Drive movement-safe corridor control directly from the calibrated California conformal prediction-set regimes (singleton confident alert $\{1\}$, abstention fallback $\{0, 1\} \to \text{Fixed}$, and uncalibrated false-trigger baseline) across normal vs incident days, quantifying directly how abstention protects non-incident corridors while retaining disruption savings.
   - **Test 2 (Zero-Tuning Out-of-Sample 3rd-City Transfer Validation — Barcelona Eixample)**: Extract a real-world intermediate-morphology OpenStreetMap urban grid (**Barcelona Eixample**, `~133 m` chamfered blocks sitting morphologically between Haussmannian Paris `86–140 m` and wide-grid Salt Lake City `402 m`), and evaluate **pre-registered operating-law predictions ONCE with ZERO Barcelona parameter tuning**, benchmarked against **faithful original Varaiya (2013)** and **faithful original Grégoire et al. (2015)**!

---

## 2. Pre-Registered Operating Law & Out-of-Sample Predictions (Frozen BEFORE Running Barcelona or H2$\to$H3 Coupling)

### 2.1 Ex-Ante Computable Urban Disruption Operating Law
Given an urban arterial block of upstream storage capacity $S_{\mathrm{up}}$ (veh), link length $L$, release wave speed $w$, pre-existing queue $x_0$ compatible with residual discharge $q_{\mathrm{res}}$, incident demand $q_{\mathrm{in}}$, calibrated prediction set $C(x) \subseteq \{0, 1\}$, and relief configuration $\mathcal{R} \in \{\text{none}, \text{bypass}, \text{directional}\}$:

1. **Propagation contact index**: $\Psi = \frac{w(x_0 + s\Delta)}{L(w - s)}$; post-reopening holding window $\tau_{\mathrm{hold}} = \kappa L / w$ (frozen generic physical parameter $\kappa = 0.75$, $\rho_{\mathrm{lo}} = 0.25$, $\rho_{\mathrm{hi}} = 0.65$, $s_{\min} = 0.20$ — NO tuning on any new city!).
2. **Relief-gated decision rule**:
   - **Abstain (`Fixed Timing`)** whenever $C(x) \in \{\{0\}, \{0, 1\}\}$ (insufficient warning certainty) **OR** ($\mathcal{R} = \text{none}$ and short upstream block storage $L_{\mathrm{up}} < 180\text{ m}$ cannot absorb bidirectional/cross-street holding spillover).
   - **Engage Movement-Safe Storage-Gated Wave-Hold (`SA_WH` / `SA_WH_Dir`)** whenever $C(x) = \{1\}$, $\Psi > 1$, and relief $\mathcal{R} \in \{\text{bypass}, \text{directional}\}$ decouples held demand from opposing/cross-street traffic.

### 2.2 Pre-Registered Out-of-Sample Directional Predictions for Barcelona Eixample (Zero Tuning)
- **P-BCN-1 (`0%` bypass, symmetric control)**: Because Eixample's `~133 m` blocks closely resemble short-block storage constraints, corridor-only symmetric metering without diversion will **not** beat fixed timing cleanly and will transfer delay to cross streets; faithful original `Varaiya (2013)` and `Grégoire (2015)` will suffer cross-street/downstream contention under severe blockage.
- **P-BCN-2 (`20%` parallel Eixample avenue bypass OR movement-safe directional phasing)**: Adding parallel-avenue diversion or directional phasing unlocks storage-gated wave-hold gains relative to fixed timing and outperforms or matches faithful original `Grégoire (2015)` while respecting strict per-movement continuous `g_max` safety (`0` violations).
- **Hard Honesty Commitment**: All raw paired bootstrap 95% CIs on Barcelona (`N = 20` unseen seeds `601..620`) will be reported verbatim whether each pre-registered prediction is confirmed, narrowed, or falsified—ZERO post-hoc parameter tuning!

---

## 3. Complete Remediation Matrix for All 24 Audit Findings (`F01–F24`)

### Stage V8-0: Formal Proofs (Lean 4) + Production Contract Unit Tests
- **Lean 4 (`formal_proofs/CascadeWaveTheorems.lean`)**:
  - Add exact proofs for:
    1. **Sharp AUROC Partial-Identification Rank-Sum Extremality** (`theorem_5a_auroc_rank_extremality`): for fixed $k$ unobservable positives, picking the $k$ highest / $k$ lowest unknown ranks strictly maximizes / minimizes the Mann–Whitney rank sum over all $\binom{M}{k}$ assignments (curing `F01`).
    2. **Grégoire (2015) Eq. (5) Zero-Density Slope Invariance & `[0, 1]` Boundary Properties** (`theorem_5b_gregoire2015_eq5_properties`): exact algebraic verification that $P_a(C_a) = 1$ and $\lim_{x \to 0^+} P_a(x)/x = 1/C_\infty$ independent of link capacity $C_a \le C_\infty$ (curing `F05`).
    3. **Per-Movement Continuous Green Safety Invariant** (`theorem_5c_movement_continuous_green_bound`): capping `OPP_ONLY_G` duration by `g_max - cont_green_opp` guarantees total continuous opposing green never exceeds `g_max` (curing `F06`).
    4. Clarify `theorem_1d` hypothesis (compatible constant congested state $k_b = k_j - q_{\mathrm{res}}/w$ or $q_{\mathrm{res}} = 0$, curing `F14`/`F23`) and `theorem_4d` (signed sum vs per-vehicle $\max(0, \cdot)$ excess, curing `C7-08`).
- **Contract Unit Tests (`tests/test_v8_scientific_contracts.py`)**:
  - All 6 Astra synthetic counterexamples converted into permanent regression tests:
    1. Exact $O(n\log n)$ sharp AUROC bounds vs brute-force $2^M$ enumeration (including Astra's `[0.2, 0.8]` + `[0.1, 0.9]` $\to$ `[0.25, 1.00]`).
    2. Stopping-time delayed-feedback ACI: mutating future slots after confirmed positive trigger (`slot 60..74 = NaN`) causes **0 bit change** in `slot 56` maturation and `slot 58` ACI update (`F02`).
    3. Pre-issue missingness (`I7-05`): valid pre-issue congestion at `slot 50` with `NaN` at `slot 51` is strictly flagged `pre_issue_cong = True` (excluded from early-warning risk set, never coerced to `False`).
    4. Masked zero-speed peak (`I7-08`): `0.0` invalid speed is masked identically in `dv` peak calculation as `NaN` (`sh_b_dm` identical!).
    5. Directional movement-level continuous green (`F06`): runs Astra's exact `directional_green_fixture.py` scenario (60 s `MAIN_G` then `cut_aff_now=True` for 100 s) and asserts `max_continuous_opposing_green <= 86` AND `safety_violations == 0`, PLUS verifies violating controller triggers `safety_violations > 0`!
    6. Faithful original `Varaiya (2013)` & `Grégoire (2015)` Eq. (5)/Alg. 1 unit tests: verifies `d_ab * max(P_a - P_b, 0)` never subtracts negative affected pressure from opposing movement, verifies zero-density derivative equality across unequal capacities $C_1 \ne C_2$, and verifies downstream tracking for all movements!
    7. NGSIM session-aware `v_length` join & `Local_X` `lane 1 -> lane 0 -> lane 1` continuity test (`F09`).
    8. UDOT independent step-by-step mass-conservation residual (non-tautological for all 4 models, `F12`) & joint day-clustered bootstrap contrast + exact McNemar test (`F13`).

### Stage V8-1 (Parallel on `gpu2` via `scheduleurm`): Physical Endpoints & Statistical Inference Closure (`F09–F13, F19, F20, F22`)
- **V8-1A (`run_v8_r1a_udot_relational_and_cluster.py`)**:
  - True relational join of BIFF8 `Signals` (`VersionID`, `Start`) $\bowtie$ `Approaches` (`VersionID`, `ProtectedPhaseNumber`, `DirectionTypeID`) $\bowtie$ `Detectors` (`ApproachID`, `DateAdded`, `DateDisabled`, `MovementTypeID`, `LaneNumber`, `DistanceFromStopBar`) active in **May 2018**! Explicitly resolves `[19, 20, 21]` (`MovementTypeID=1` vs `4`) and `[32, 33, 34]` (`n_lanes`), reporting exact diff vs v7 hardcoding and running Signal 7181 cycles + 4 models using the relationally joined configuration!
  - Exact **joint day-clustered bootstrap 95% CIs AND day-cluster permutation $p$-values** for UDOT risk difference & rate ratio (both any reach and strict post-green first reach), reporting `0.60` reach threshold, `0.45` pre-cycle condition, `May 2018`, and `w = 4.5 m/s` verbatim!
  - True **independent step-by-step inventory vs cumulative boundary mass check** across ALL `t = 0..T` for all 4 models (eliminating tautological LTM subtraction), rolling 108-s cycle-average green baseline alongside 4-h constant, and explicit unadmitted/rejected inflow ledger!
- **V8-1B (`run_v8_r1b_ngsim_session_lane0_and_loop.py`)**:
  - Fetch narrow session-disambiguated `v_length` table (`location, vehicle_id, total_frames, min(global_time), v_length, v_width, v_class`) from Socrata `8ect-6jqj` -> exact `(location, session, vehicle_id)` entity join with collision/ambiguity counts logged!
  - Reconstruct intersection **`Lane_ID = 0` continuity** via `Local_X` lateral proximity + track continuity (`lane k -> 0 -> k`), classifying every candidate into confirmed crossing / ambiguous / non-crossing; diagnose Peachtree `1245-0100_Int5_NB` `47.4%` alignment honestly.
  - **Decomposed Virtual Fixed Loop Audit (`F10`)**: evaluate **exact vehicle-body occupancy** (`[rear, front]` overlapping `6-m` loop at `50%` link length, NO speed filter) under pure temporal aggregation (`0.1 s -> 10 s -> 30 s -> 60 s -> 300 s`) against matched-duration physical presence, cleanly separating spatial visibility, duration criterion, and temporal aggregation!
- **V8-1C & V8-1D (`run_v8_r1c_paris_mcnemar.py`, `run_v8_r1d_austin_excluded.py`)**:
  - **Paris**: output exact discordant pair counts `(1,0)` vs `(0,1)`, **exact two-sided McNemar $P$-value**, and day/corridor-clustered paired bootstrap 95% CI!
  - **Austin**: apply full raw-incident exclusion (`all_raw_by_rd`) to comparison windows and report transparently as low-resolution candidate association!

### Stage V8-2 (`gpu2` via `scheduleurm`): Exact Sharp AUROC Bounds + Stopping-Time Delayed-Feedback ACI (`F01–F04, F17, F18, F24`)
- **`run_v8_r2_ca_stopping_time_and_sharp_bounds.py`**:
  - Keep fixed chronological split (`2023-05` train, `2023-10` calibration, `2024-05/10/11` evaluation; document accurately in Methods!).
  - Fix pre-issue missingness (`I7-05`: separate observed congestion from unknown), fix masked zero-speed peak (`I7-08`: identical validity mask in `dv`), and implement **true stopping-time online label maturation** (`I7-03`: positive confirmed at `t_hit + 1` NEVER revoked by subsequent NaN; negative confirmed only upon complete valid window close; incomplete remains `censored/unknown`).
  - Compute **exact $O(n\log n)$ sharp partial-identification AUROC bounds** (`I7-01`) alongside the sharp prevalence bounds AND both uniform imputations!
  - Report ALL-issued (`N_issued`) set-size / ambiguous / empty distributions alongside observable-labeled coverage (`N_obs`), true month-end pending counts vs last-issue pending counts, and exact `n_affected` diff counts vs v7!

### Stage V8-3 (Ultra-Parallel Sharded on HPC `node001..node007` via `scheduleurm`): Faithful Original Baselines, Movement-Safe Directional Control, H2$\to$H3 Coupling & Out-of-Sample Barcelona Eixample (`F05–F08, F15, F21`)
- **`run_v8_r3_faithful_sumo_worker.py`** + **`launch_v8_r3_hpc_suite.py`** + **`run_v8_r3_merge_and_verify.py`**:
  - **Movement-safe `FairNEMAControllerV8`**: per-movement continuous green timers (`cont_green_aff`, `cont_green_opp`, `cont_green_cross`), strict `<= g_max` enforcement on `OPP_ONLY_G`, no silent `'g' -> 'G'` upgrade during yellow, full 4-invariant NEMA safety verifier (`0` violations verified on every run + Astra 134 s fixture regression test!).
  - **Faithful Original Baselines (verbatim Eq. (16)–(18) Varaiya 2013 & Eq. (5)/Alg. 1 Grégoire 2015)**:
    - `Varaiya_2013_MP` & `Varaiya_2013_MP_IncAware`: movement-level saturation flow $s_{l,m}$ and turn-weighted downstream queues across ALL movements (`aff`, `opp`, `cross`).
    - `Gregoire_2015_CA_BP` & `Gregoire_2015_CA_BP_Dir`: exact Eq. (5) equal-zero-slope pressure $P_a(x_a)$ (`m = 2`, $C_\infty = \max_a C_a$) with positive-part presence-gated movement weight $d_{a,b}\max(0, P_a - P_b)$ across ALL movements, ZERO ad-hoc `up_inc_coupling` hack!
  - **Full Diagnostic Integrity (`F21`, `C7-08`)**: log `max_raw_rho`, `n_rho_clipped`, require valid `tripinfo.xml` AND independent SUMO `--summary-output` verification (`loaded == departed + unentered`, `departed == arrived + unfinished`), AND embed `task_id`, `shard_id`, `git_commit`, `params`, and `exit_code` directly in EVERY shard JSON!
  - **Ultra-Parallel Sharded Matrix (`~100` balanced shards across `node001..node007`)**:
    1. **SLC & Paris Main + Diversion + Movement-Safe Directional Re-evaluation** (`N = 30` unseen seeds `501..530` for B0; `N = 20` for B1 20% bypass & Directional SB-only) comparing `Baseline_Fixed`, `Varaiya_2013_MP`, `Varaiya_2013_MP_IncAware`, `Gregoire_2015_CA_BP`, `SA_WH` (and directional `Gregoire_2015_CA_BP_Dir` vs `SA_WH_Dir`) — directly testing whether our gains hold against **truly faithful original baselines** AND **strict movement-safe `g_max <= 86 s`**!
    2. **H2 $\to$ H3 Closed-Loop Uncertainty-Coupled Control on SLC (`N = 20` seeds × 4 trigger regimes)**: compares (i) Oracle Incident Trigger, (ii) Conformal-Abstention Trigger (acts on $\{1\}$, abstains to Fixed on $\{0, 1\}$, zero false alarms on non-incident background), (iii) Uncalibrated False-Alarm Trigger (triggers metering on 25% non-incident congestion bursts!), quantifying the exact network cost of false-alarm metering vs abstention safety!
    3. **Zero-Tuning Out-of-Sample 3rd-City Transfer Validation — Barcelona Eixample (`N = 20` unseen seeds `601..620`, `0%` bypass + `20%` parallel-avenue bypass + directional)**: real OpenStreetMap Eixample grid (`~133 m` chamfered blocks) evaluated ONCE under the **frozen pre-registered operating-law parameters** (ZERO Barcelona calibration!) against faithful original `Varaiya_2013_MP` & `Gregoire_2015_CA_BP`!

### Stages V8-4 to V8-6: Faceted Magazine-Grade Figures, Full Un-Subsampled Source Data, Clean *Nature Cities* Manuscript/SI PDFs & Local Commit
- **V8-4 (Figures & Full Source Data, `F16`)**:
  - Fix EVERY visual issue identified in Section 6.3 of the audit: separate Fig. 1a exact two-front vs constructed secant layer; show full distribution alongside labeled max case in Fig. 1b; facet Fig. 2b (unconditional vs conditional separate panels!); facet Fig. 3a (UDOT duration retention vs NGSIM physical-body loop aggregation); add street names, blocked direction, meter junctions & bypass labels to Fig. 4a–b AND **95% CI error bars to Fig. 4d**; showcase **3-city morphological spectrum (Paris → Barcelona Eixample → SLC) + H2$\to$H3 conformal-abstention coupling** cleanly in Fig. 5!
  - Export **100% un-subsampled, every-plotted-point, every-map-edge** `Source_Data_Fig1..5.csv` (removing `[::2]`, `[::3]`, `[:40]` truncation!).
- **V8-5 (Zero-Jargon, Zero-Defensive Manuscript & SI + Overflow-Free PDFs)**:
  - Enforce ALL Four Writing Iron Laws; unbundle [7–14] citations cleanly; remove ALL engineering log phrases (`manifest-verified`, `preflight`, `54 shards`, `code-synchronized`, `zero sorry`, internal script paths); move review-tier audit & gate scope strictly to `docs/audits/`; fix XeLaTeX URL wrapping so **0 lines exceed `595.28 pt` page width** (verify programmatically via PyMuPDF bounding boxes!).
- **V8-6 (Bounded Integrity Gate, Traceability Report & Clean Local Commit)**:
  - Run `verify_v8_scientific_integrity.py` (with explicit bounded scope + Windows-safe temp dir + PyMuPDF PDF margin overflow check + un-subsampled Source Data verification!), update ledger `v8.0.0` & `AGENTS.md`, write comprehensive `v7 -> v8` traceability report, and commit cleanly locally (NO `git push`).
