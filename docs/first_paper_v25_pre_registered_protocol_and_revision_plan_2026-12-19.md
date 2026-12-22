# Paper 1 v25.0 Pre-Registered Scientific Validation Protocol & Targeted Revision Plan (2026-12-19)

**Base commit**: `c5e4ebb` (`v24.0`, zero modifications to any committed `v10–v24` deliverable, `verify_v24_scientific_integrity.py` preserved at `TOTAL_ERRORS=0`)  
**Trigger**: Independent 23-chapter review of `c5e4ebb` (`docs/audits/paper1_v24_independent_review_and_revision_plan_20261219.md`; editorial benchmark `8.5 / 9.0 / 8.0 / 8.0 = 8.38/10`, with Innovation `9.0` already leading all three published *Nature Cities* benchmarks while Readability `8.0` and Journal Fit `8.0` remain the primary levers for revision).  
**Pre-dispatch freeze discipline**: This protocol and both `v25` remote worker scripts are written and cryptographically hashed (`artifacts/remote_evidence/v25_closure_20261219/manifests/pre_dispatch_protocol_freeze.json`) **strictly prior to submitting any `V25-1` or `V25-2` `scheduleurm` job**.

---

## 1. Critical Triage of Independent `v24` Review Findings

### Accepted and Closed in `v25.0`
1. **True online policy-continuation counterfactual (`Astra §11`, Highest Priority)**: `v24`'s `_run_exact_branch_y` held later slots' action indicators fixed at `realized_vec[j]` (`j > i`) instead of re-running online feature extraction, logistic prediction, augmented Mondrian quantiles, feedback pops, and pre-actuation gating after `do(A_i = 0)`. In `V25-1`, we compute **true online policy-continuation labels (`y_true_online_pi_cont`)** (checking exact `<= 1e-9` fork parity on `p_hat, a0, a1` at `t_issue`) alongside `y_fixed_future_pi_cont`, `y_exact_pi0`, and `y_base_0bar`, and publish exact event-by-event discrepancy counts.
2. **Intermediate cancel-only arm `B` separating probe cancellation from feedback reweighting (`Astra §§12, 22`, High Priority)**: In `v24`, `S − C = 0` did not prove that `G − P = -10.84` came 100% from cancelling probes rather than switching from `P`'s `w = 5` / censored feedback rule to `G`'s unit-weight (`w = 1`) updates across all 175 pre-70 s `{1}` alerts. In `V25-1`, we introduce **`Cancel_Only_PreAct_IPW20` (`B`)**, which cancels holdout withholding on drawn pre-70 s hits identically to `G` while preserving `P`'s exact feedback-weighting rule (`not is_s1 -> w = 1.0`, `is_s1 & pending_probe -> w = 5.0` [causal because `y = 1` is observed by `+70 s`], `is_s1 & not pending_probe -> censored`). Per history, `(G − P) = (B − P) + (G − B)` exactly separates pure withholding cancellation (`B − P`) from feedback reweighting (`G − B`).
3. **Controller-lagged upstream guard density & actual executed metering green-second delta (`Astra §12`, High Priority)**: `v24` logged instantaneous `up_rho` at `+70 s`, whereas `_apply_sawh_step` uses the 10-s lagged buffer `obs["up_rho"]` (and executes green cuts only when `hd > 0.02`, subject to rounding and phase). Both `V25-1` and `V25-2` log instantaneous `up_rho_inst_at_t70`, controller-lagged `up_rho_lagged_obs_at_t70` (`buf[0]`), `hd_lagged_at_t70`, and exact executed metering green-reduction seconds (`Δgreen_s_meter`) vs `P` on every cancelled probe and every shift.
4. **Pre-registered out-of-sample independent validation + imperfect-sensor stress test (`Astra §§18, 22`, High Priority)**: Because `G` was designed after inspecting `bcn1875_b0` histories `t01..t20`, `V25-2` evaluates frozen `bcn1875_b0` predictor & calibration scores (zero refitting) on **40 completely unseen 4-shift histories (`t21..t40`)** across two pre-registered OOS strata (`bcn1875_b0_oos` with 0% bypass + an imperfect lagged pre-actuation sensor arm `G_noisy`, and `bcn1875_b20_oos` on Barcelona's unseen real-OSM 20%-bypass diversion regime).
5. **Strong-baseline equity symmetry, Fieller CI & full public 20-history paired vectors (`Astra §§05–07`, High Priority)**: Every main table, abstract, Results summary, and Fig. 6 pairs `G − P` and `G − C` symmetrically with **`G − A`** (`+39.92 [+30.08, +49.76]`, `20/20` worse, plus simultaneous 4-approach Bonferroni CIs showing harm across affected arterial, critical cross, and upstream cross) and direct **`G − F`** simultaneous 4-approach CIs. Report exact Fieller 95% CI for the probing-surcharge recovery ratio `(P − G)/(P − C)` (`77.7%`, Fieller `48.3%–125.9%`), explicitly distinguishing surcharge recovery from total corridor delay (`-1.81%`). Export ALL 20-history shift-mean paired vectors (`F, A, C, S, P, B, G`) publicly in Source Data.
6. **All six confirmed technical/code/statistical bugs (`Astra §§13–17`)**:
   - **Small-sample Wilcoxon (`n_eff < 3`)**: Remove `n_nz < 3 -> P = 1.0` hardcoding; use exact enumeration for `1 <= n_nz <= 50` without ties (`n_nz = 2` same-sign -> exact `P = 0.5000`), and `None / "— (no nonzero diffs)"` when `n_nz = 0`.
   - **Mutually exclusive vehicle counts**: Separate `unentered` from `entered_unfinished` (mutually exclusive sum = `total_non_arrived`: later-cohort affected arterial `+191` unentered + `+767` entered-unfinished = `+958`; all-cohort `+163 / +822`, `-21 / +87`, `+43 / +102`, `0 / +3`).
   - **Two distinct Table S16g errors**: Report internal per-vehicle-vs-cell sum error (`<= 2.9 × 10^{-8}`) separately from exact unrounded `v14` archive parity (verifying raw `v14` shards on `zndx`).
   - **UDOT self-contained LTM script & parameter fixes**: Eliminate opaque `/tmp/v24_udot_ltm_fix_audit.json` via repository-tracked `scripts/paper_v25/run_v25_udot_ltm_fixed_audit.py`; fix analytical Case 1 (`7 s` free-flow travel time, not `6 s`) and Case 2 (`5 s` red duration, not `4 s`); report whole-link link-average proxy honestly (`0.5662` vs `0.5665`, no meaningful lead over fixed LTM; `-2.9%` LTM / `-10.3%` CTM vs point-queue).
   - **Peachtree primary-key lookup**: Extract directly from `peachtree.eval_vlen_tiebreak.signal_alignment_frames_vs_distinct_vehicles["1245-0100_Int5_NB"]` (`190` moving lane-frames across `84` distinct vehicles; `90` green/yellow frames; `100` red-phase frames across `25` distinct vehicles, median `8.9 s`, IQR `7.1–11.8 s`) with zero reverse-searching. Fix `Source_Data_Dictionary.csv` Row 5 (`0.000` pre-70 s cost holds only on `SLC 20%`; `SLC 0%` is `+8.03 [-8.92, +24.98]`).
   - **California sharp joint same-completion recall difference bound**: Add exact same-completion bound `(41 + a - b) / (1248 + m)` (`+2.99 to +3.67 pp`) alongside marginal bounds (`39.47%–40.46%` vs `36.19%–37.09%`, gap `+2.38 pp`) without claiming enumerated $2^{29}$ loops.
   - **Cycle-by-cycle signal-offset persistence (`v24_1` 44 raw shards)**: Report exact first/cross-cycle/last/relative medians (`19.0 / 10.0 / 13.0 / 12.0 s`), `43/44` first & last cycles nonzero (`39/44` all post-cutoff cycles nonzero, median `30` cycles), exact `2×2` concordance (`1/0/0/43`), AND explicit causal humility that observational co-occurrence does not separate queue carryover from phase-offset share.
   - **Proposition 30 scoping**: Explicitly state `F_i` excludes current `U_i`, `U_i ⊥ D_i | (F_i, H_i)`, `E[Z_i D_i / p_i | F_i, H_i, D_i] = D_i` (pre-clipping single-step expectation under the specified continuation world), Lean checks cleared-denominator integer algebra, and ALL `175` pre-70 s `{1}` alerts receive `w = 1`.
   - **`50/50` Bibliography & editorial overhaul**: Add `Cohen, Head & Shelby (2007)` and `Qin & Khan (2012)` (retiring 2 least-central carried-forward entries), separate identification (`[2,3]`) from control (`[1,4–6]`) in Intro, adopt title *Avoidable costs of probing for urban queue spillback* (`52` ch), commuter-first Intro, low-density Results (`<= 3,450 w` dual-tokenizer), zero jargon, zero excessive defensiveness, and upgraded `Fig. 1a / 2a / 4a / 6`.
   - **Transparent `scheduleurm` execution manifest**: Export full `v24` (85 tasks) + `v25` execution manifests cleanly from `queue.json`.

### Explicitly Bounded / Not Over-Engineered
- **New signal-phase re-synchronization controller (Astra §22 optional)**: Not added; outside Paper 1's 3-boundary scope. Instead, cycle-by-cycle observational persistence (`43/44` first & last cycles, `39/44` all cycles) is reported with explicit causal humility.
- **Pre-dispatch Git commit**: Local `git commit` is withheld until explicit user sign-off; cryptographic pre-dispatch freeze is recorded on disk via SHA-256 + UTC timestamp prior to launching any `V25-1`/`V25-2` job and disclosed transparently.

---

## 2. Locked Pre-Registered Simulation Specifications

### Experiment `V25-1` — Arm `B` Decomposition, True Online `pi_cont`, Lagged Guard & Executed Metering (`60` Shards)
- **Strata & histories**: Exact locked `bcn1875_b0`, `slc_b0`, `slc_b20` × `traj_id = 1..20` (`60` independent 4-shift histories; `1` shard = `1` complete 4-shift trajectory, never split).
- **Arms run per shard**:
  1. `Mondrian_Aug_IPW20` (`P`): verified against archived `v12` shift delays (`max_err <= 1e-4`) and exact actions on ALL `60/60` histories, logging exact 1-s executed metering green reductions for exact per-event `Δgreen_s_meter` pairing.
  2. `Cancel_Only_PreAct_IPW20` (`B`): cancels withholding on drawn pre-70 s hits (`act = True, probed = False` when `is_s1 & pending_probe & preact_hit`), preserves `P`'s exact feedback rule (`not is_s1 -> w = 1`, `is_s1 & pending_probe -> w = 5`, `is_s1 & not pending_probe -> censored`).
  3. `Cond_PreAct_Gated_IPW20` (`G`): cancels withholding on drawn pre-70 s hits and logs ALL pre-70 s `{1}` hits with `w = 1.0`, unresolved drawn probes with `w = 5.0`.
  4. `Censored_PreAct_Obs` (`S`): never probes (`act = is_s1`), logs non-metered events and pre-70 s `{1}` hits with `w = 1.0`.
- **Counterfactual worlds computed on every trajectory for `B, G, S`**:
  - `world_bar0` (all-baseline `y_base_0bar`),
  - `world_pi0` (exact common-prefix fixed-no-future-metering `y_exact_pi0`),
  - `world_true_online_pi_cont` (**true online policy continuation**, re-running online prediction/conformal/gating at all `j > i` inside `hor_i` with `<= 1e-9` fork parity check on `p_hat, a0, a1`),
  - `world_fixed_future_pi_cont` (fixed-future `v24` comparator for transparent discrepancy audit).
- **Primary pre-registered estimands**:
  - `ΔJ(B − P)` (pure withholding cancellation), `ΔJ(G − B)` (pure feedback reweighting), `ΔJ(G − P) = ΔJ(B − P) + ΔJ(G − B)` (exact per-history identity), `ΔJ(G − C)`, `ΔJ(G − A)` (with 4/5/6-approach simultaneous Bonferroni CIs), `ΔJ(G − F)` (direct 4/5/6-approach simultaneous Bonferroni CIs), exact Fieller 95% CI for `(P − G)/(P − C)`, exact lagged `obs["up_rho"] >= 0.65` saturation rate and exact executed `Δgreen_s_meter` on cancelled probes.

### Experiment `V25-2` — Out-of-Sample Independent Unseen Histories & Imperfect-Sensor Stress Test (`40` Shards)
- **Completely unseen histories**: `traj_id = 21..40` (`20` independent 4-shift histories per stratum; `160` unseen shifts per arm across both strata), using frozen `bcn1875_b0` predictor & calibration scores (ZERO refitting, ZERO threshold changes).
- **Disjoint seed offsets**:
  - `bcn1875_b0_oos`: `bypass_frac = 0.0`, `s_off = 97100` (`seed = 97100 + traj_id * 10 + sh` in `97311..97504`, event RNG `97100 * 100 + traj_id * 37 + 1219`).
  - `bcn1875_b20_oos`: `bypass_frac = 0.2` (real-OSM 21-edge Barcelona Eixample bypass route `r_bypass_aff`), `s_off = 97600` (`seed = 97600 + traj_id * 10 + sh` in `97811..98004`, event RNG `97600 * 100 + traj_id * 37 + 1219`).
- **Arms**:
  - `bcn1875_b0_oos` (7 arms): `Baseline_Fixed (F)`, `Always_Meter (A)`, `Mondrian_Aug_Censored (C)`, `Mondrian_Aug_IPW20 (P)`, `Cancel_Only_PreAct_IPW20 (B)`, `Cond_PreAct_Gated_IPW20 (G)`, and **`Cond_PreAct_SensorNoise_IPW20 (G_noisy)`** (`lag = 5 s` -> detectable only if `t_hit <= t_0 + 65 s`; `FN = 0.10` on detectable hits; `FP = 0.02` on non-detectable `{1}` alerts -> cancels probe & pushes noisy `y_sensor = 1, w = 1.0`, deterministic independent RNG `seed * 100003 + slot * 997 + 20261219`).
  - `bcn1875_b20_oos` (6 arms): `F, A, C, P, B, G`.
- **Pre-registered success/falsification criteria (all outcomes reported regardless of sign)**:
  - Transfer replication on `bcn1875_b0_oos`: direction, 95% $t_{19}$ CI, exact Wilcoxon $P$, and 4-approach simultaneous CIs for `G − P`, `B − P`, `G − B`, `G − C`, `G − A`, `G − F`, plus sensor robustness `G_noisy − P` and `G_noisy − G` and `world_true_online_pi_cont` negative coverage.
  - Zero-shot unseen-regime transfer on `bcn1875_b20_oos`: full 5-approach (`+ bypass_diverted`) contrasts for `G − P`, `B − P`, `G − B`, `G − C`, `G − A`, `G − F`, pre-70 s hit rate, lagged guard saturation, and executed `Δgreen_s_meter`.
- **Hard integrity gates**: `0` collisions, `0` teleports, `0` signal safety violations, `100%` SUMO `summary.xml` verification, exact `60/60` (`V25-1`) and `40/40` (`V25-2`) Cartesian completion, and exact `v12` delay/action parity (`<= 1e-4`) on `60/60` `V25-1` histories.

---

## 3. Execution Stages (`S01–S10`)
- **`S01`**: Lock pre-registered protocol + write frozen `V25-1`, `V25-2`, and launcher scripts; emit pre-dispatch SHA-256 freeze manifest.
- **`S02`**: Stage scripts on HPC (`node004`/`node005`), run smoke+parity shards (`V25-1 bcn1875_b0 t01` & `V25-2 bcn1875_b0_oos t21`), verify `0` errors.
- **`S03`**: Dispatch ultra-parallel wave (`98` remaining shards across `node004`/`node005`, `OPENBLAS_NUM_THREADS=1`).
- **`S04`**: Write & run self-contained `scripts/paper_v25/run_v25_udot_ltm_fixed_audit.py` + `scripts/paper_v25/extract_v25_zero_sim_and_readonly_audits.py` (Peachtree primary key, CA sharp joint same-completion bound, `v24_1` cycle-by-cycle persistence + mutually exclusive vehicle counts + raw `v14` reconciliation, Fieller 95% CI, transparent `scheduleurm` manifest).
- **`S05`**: Build `50/50` `v25` bibliography adding `Cohen, Head & Shelby (2007)` and `Qin & Khan (2012)` (retiring 2 least-central refs, zero Axis A/B conflict).
- **`S06`**: Remote exact-Cartesian merge of `V25-1` (`60/60`) and `V25-2` (`40/40`) on HPC NFS; pull compact JSON summaries locally.
- **`S07`**: Build upgraded `v25` figures (`Fig1..6 + FigS1`, PyMuPDF `0` overlaps, `Fig6 >= 6.25 pt`, visual PNG inspection) & complete public `paper/source_data_v25/` (including all 20-history paired vectors & fixed Dictionary Row 5).
- **`S08`**: Build `v25` Supplementary Information & *Nature Cities*-grade Manuscript (*Avoidable costs of probing for urban queue spillback*, commuter-first Intro, crisp low-density Results `<= 3,450 w` dual-tokenizer, zero jargon, symmetric strong-baseline reporting) & compile PDFs (`0` overflows, `0` sparse pages).
- **`S09`**: Run `pytest` (`v10..v25`, adding substantive `tests/test_v25_scientific_contracts.py`), Lean 4 (`30/30`), `verify_v25_scientific_integrity.py` (`TOTAL_ERRORS=0`), `verify_v24_scientific_integrity.py` (`TOTAL_ERRORS=0`), and offline reproduction receipt.
- **`S10`**: Fresh read-only blind subagent cold audit (`PASS 8/8`), close every finding, update `evidence_ledger/claim_evidence_ledger.yaml` (`25.0.0`) and `AGENTS.md`.
