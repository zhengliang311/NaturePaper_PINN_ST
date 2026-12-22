You are executing a strictly scoped, surgical **NON-PROSE CODE, FIGURE, SOURCE-DATA, BIBLIOGRAPHY-JSON & LEDGER FIX** for `v26.1` in `D:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST`.

## STRICT FILE OWNERSHIP & INVARIANTS
- **ONLY** create/edit these 6 files:
  1. `paper/v26_verified_bibliography.json` (NEW file cloned from `paper/v25_verified_bibliography.json`)
  2. `scripts/paper_v26/v26_fig1_framework.py`
  3. `scripts/paper_v26/v26_fig2_empirical.py`
  4. `scripts/paper_v26/v26_fig56_panels.py`
  5. `scripts/paper_v26/generate_nature_v26_figures.py`
  6. `evidence_ledger/claim_evidence_ledger.yaml`
- **NEVER** touch `scripts/paper_v26/build_manuscript_v26.py`, `scripts/paper_v26/build_si_v26.py`, `scripts/paper_v26/build_nature_v26_pdfs.py`, `scripts/paper_v26/verify_v26_scientific_integrity.py`, `tests/*`, `formal_proofs/*`, or ANY `v10–v25` file (`scripts/paper_v25/*`, `paper/*v25*`, `artifacts/remote_evidence/*`). Another agent is editing the manuscript/SI prose builders concurrently.
- Do NOT run `build_manuscript_v26.py` or `build_nature_v26_pdfs.py`, but DO run `python scripts/paper_v26/generate_nature_v26_figures.py` at the end to regenerate `paper/figures_v26/*` and `paper/source_data_v26/*`, and verify:
  - 0 PyMuPDF text overlaps across all 7 standalone PDFs (`Fig1`–`Fig6`, `FigS1_osm40`),
  - 0 ASCII hyphen-as-minus on negative numbers in figure texts,
  - `Fig6.pdf` embedded Arial non-subscript font size remains `>= 6.10 pt` (matching `verify_v26_scientific_integrity.py`),
  - `git diff --name-only` shows ZERO edits to `v10–v25` files or prose builders.

## EXACT REQUIRED FIXES (Closing Codex Audit Findings)

### 1. `paper/v26_verified_bibliography.json` (`P2-04`)
- Copy `paper/v25_verified_bibliography.json` verbatim to `paper/v26_verified_bibliography.json`.
- Update strictly two verified proceedings page ranges (leaving all 50 keys, order, DOIs, and other entries untouched):
  - `wen2025_switchback_carryover` (`[17]`): add official PMLR Vol. 267 page range `66481–66519` (`Proc. 42nd Int. Conf. Mach. Learn. (ICML) (PMLR 267), 66481–66519 (2025)` or exact consistent format matching other entries in the JSON).
  - `gou2025_traffident` (`[30]`): add official Crossref/NeurIPS page range `92974–93006` (check exact `citation_text` formatting in `v25_verified_bibliography.json` and insert cleanly without breaking DOI).

### 2. `scripts/paper_v26/v26_fig1_framework.py` (`P0-02`, `P0-03`, OOD scar cleanup)
- In Stage 4 card (`ax_b`, ~line 274): change `"SHA-256 frozen mechanism & OOS"` to `"Pre-registered mechanism & OOS"` (remove OOD `"SHA-256"` engineering jargon from Figure 1 graphic).
- In Regime I panel (`ax_c`): keep all 5 horizontal bars (`In-sample 0%`, `Cancel-only`, `Unseen 0% OOS`, `Unseen 0% noisy`, `Unseen 20% OSM`), ensuring the Regime I text clearly distinguishes exact-sensor physical isolation (`61.6%–77.7%`, `G - B = 0.00`) from noisy-sensor recovery (`50.8%`, `G_noisy - G = +1.88`) — do NOT conflate `50.8%` into `G - B = 0.00`.
- In `Source_Data_Fig1.csv` export (`line 397`): replace hardcoded `"strong_baseline_bound_all_3_active_pos"` with `"strong_baseline_bound_3of4_classes_sim_pos"` (computed or verified from `b1["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["classes"]`: 4 active classes, all 4 means positive, 3/4 simultaneous 95% CIs strictly > 0).

### 3. `scripts/paper_v26/v26_fig2_empirical.py` (`P0-11`, OOD scar cleanup)
- Line 183: change y-tick label `"Newell-LTM (fixed)"` to `"Newell-LTM"` (remove meta-revision scar while plotting the exact same aligned Newell LTM data!).
- Lines 192–196 & line 202 (`Source_Data_Fig2.csv`): read `vs_4h_const_stopzone_pct` directly from frozen `cnf_f[k]["vs_4h_const_stopzone_pct"]` (exact `-0.50%` for rolling and `-26.18%` for Newell LTM) instead of recomputing `100.0*(cv[i]-c_ref)/c_ref` from rounded RMSEs! Ensure both the bar annotation and `aux` (`pct=...`) use the frozen `vs_4h_const_stopzone_pct` directly.

### 4. `scripts/paper_v26/v26_fig56_panels.py` (`P0-04`, `P0-09`, `P0-10`, `P0-12`, `P0-13`)
- **In `build_fig5(mod)`**:
  - Fix `P0-04` (line 226): Replace hardcoded `"per_probe=0.000;guard_saturated_all_8"` with dynamically pulled values from `v25_1["strata"]["slc_b20"]["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]`: e.g. `f"per_probe=0.000;lag_sat={s2_dg['n_cancelled_lagged_obs_up_rho_ge_065']}/{s2_dg['n_cancelled_preact_probes']};exec_green_chg={s2_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{s2_dg['n_cancelled_preact_probes']}"`.
  - Fix `P0-12` (lines 265–276 & `Source_Data_Fig5.csv`): For `slc_b20` `Mondrian_Aug_Censored` `world_external_all_baseline` (and all `hm13` coverage entries), compute the exact percentage directly from numerator/denominator counts in `hm13` (or `v25_1` `neg_frac` `101/152 = 66.447368%` -> `66.4%`, NOT double-rounded `66.45% -> 66.5%`!). Check every bar label in `5d` and `Source_Data_Fig5.csv` so `slc_b20` Censored external coverage is `66.447368` (label `66.4`).
  - Also in `5d` annotation box (line 304): state `"8/960 later-slot action shifts before early hit stop"` or `"0/960 label disagreements (8/960 detected action shifts)"` cleanly.
- **Standalone `build_fig6(mod)` in `v26_fig56_panels.py`** (do NOT mutate `scripts/paper_v25/v25_fig56_panels.py`! Copy `build_fig6` cleanly into `v26_fig56_panels.py` and fix all three P0 bugs):
  - Fix `P0-09`: Recompute Barcelona `downstream_cross` `P - C` Wilcoxon in exact `Decimal` arithmetic (matching `scipy.stats.wilcoxon` midranks for exact tie `d_10 = +0.002075`, `d_14 = -0.002075` -> `W = 94.5`, `P = 0.983945`, formatted `0.9839`) when exporting `Source_Data_Fig6.csv` (`6d` `P-C` row)!
  - Fix `P0-10`: Replace hardcoded `"of_44;min_frac=0.80"` at `6b_signal_offset` with dynamically read `off_p["max_frac_nonzero_cycles_min_median_max"][0]` (`min_frac=0.00`) from `v25_zero_sim_and_readonly_audit.json`!
  - Fix `P0-13`: Compute SLC 0% Ex-ante shift delay from higher-precision vectors (`fixed`, `always`, paired `always - ex_ante`) giving `-225.084816` (`-225.08`, `-21.85%`) instead of `-225.09` / `-21.86%` in Fig. 6c and `Source_Data_Fig6.csv`!
  - Preserve the exact native `6.93-in` print width, zero text overlaps, and embedded Arial non-subscript font floor `>= 6.11 pt`!

### 5. `scripts/paper_v26/generate_nature_v26_figures.py` (`P0-17`, OOD scar cleanup)
- After `v25f.build_figs1_osm40()`, enrich `Source_Data_FigS1_osm40.csv` (and `v25f.MANIFEST["Source_Data_FigS1_osm40.csv"]`) by appending a clean 40-row series `("S1a_oneway", "city_oneway_share_pct", ...)` directly from `artifacts/remote_evidence/v12_closure_20261207/v12_b3_40city_true_directed_and_simplified_wcc.json` (`cities[i]["oneway_share"] * 100.0`, with `aux` showing `n_oneway/n_arterial`) so `oneway_share` is genuinely present for all 40 cities!
- In `_v26_save_fig` hook: if `stem == "Fig3"`, clean any `"fixed-LTM"` / `"1-step-fixed"` label on axes titles/texts to `"Newell-LTM"` so Fig. 3 has zero revision-history scars without mutating `v25`!
- Update `write_dictionary_and_manifest_v26()` (`Source_Data_Dictionary.csv`) accurately (`P0-17`, `P0-08`, `P0-02`, OOD scars):
  - `Source_Data_Fig2.csv`: describe Peachtree trace honestly as `"0.5-s exported peak trace from 0.1-s trajectories"` and remove `"1-step-fixed"` scar (`"clock-aligned Newell LTM vs Godunov CTM"`).
  - `Source_Data_Fig3.csv`: remove `"fixed-LTM"` scar (`"UDOT Newell-LTM sub-cycle r"`) and describe CA 29-missing joint difference accurately as `"conservative outer same-completion recall difference (+2.99 to +3.67 pp across all feasible missing-alarm overlaps r in {0..3})"`.
  - `Source_Data_Fig5.csv`: note SLC 20% pre-70 s zero delay with `7/8` lagged-guard saturation.
  - `Source_Data_Fig6.csv`: state honestly `"20-history paired vectors for all closed-loop, cancel-only and unseen OOS arms (Ex-ante exported as shift-mean summary)"`.
  - `Source_Data_FigS1_osm40.csv`: confirm `city_oneway_share_pct` exported for all 40 cities.

### 6. `evidence_ledger/claim_evidence_ledger.yaml` (`P0-03`, `P0-06`, `P0-12`, `P0-13`, `P2-05`)
- Update `version: "26.1.0"` and fix:
  - `"3/3 active approaches"` -> `"3/4 approach classes (all three non-downstream approaches)"` (all 4 means positive, 3/4 simultaneous CIs strictly positive).
  - `1,855` and `646` -> `"counterfactual branch replays (combined fixed-holdout, fixed-future comparator, and true online continuation branches)"`.
  - `66.5%` -> `66.4%` (`101/152`) for SLC 20% external negative coverage.
  - `-225.09` / `-21.86%` -> `-225.08` / `-21.85%` for SLC 0% Ex-ante.
  - `"0 axioms"` -> `"0 custom axioms (standard Lean foundational axioms only)"`.

Run `python scripts/paper_v26/generate_nature_v26_figures.py` and verify 0 overlaps, `Fig6` Arial floor `>= 6.10 pt`, exact `Source_Data_Fig*.csv` values for every fix above, and zero modifications outside your 6 owned files + `paper/figures_v26/*` + `paper/source_data_v26/*`. Print a concise verification summary at the end.
