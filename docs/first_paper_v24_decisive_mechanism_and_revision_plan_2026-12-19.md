# Paper 1 (`v24.0`) Pre-Submission Decisive Mechanism & Revision Plan (2026-12-19)

> **Baseline**: Committed `v23.0` (`83d3248`, branch `codex/v2.2-t1-integrated-v8`). All committed `v10–v23` deliverables remain strictly untouched (`verify_v23_scientific_integrity.py` must stay `TOTAL_ERRORS=0`).
> **Trigger**: Independent 23-section audit of `83d3248` (`docs/audits/paper1_v23_independent_review_and_revision_plan_20261219.md`, 4-dim editorial benchmark `8.5 / 8.5 / 8.0 / 8.0 = 8.25/10` vs published *Nature Cities* benchmarks `Arora et al. 2026 = 8.88`, `Wang et al. 2024 = 8.63`, `Fang et al. 2026 = 8.38`).
> **Core Scientific Focus**: Close every factual, physical, statistical, empirical, and editorial gap from Astra §§01–22 AND resolve the decisive open mechanistic question of Astra §§19–21: **(1)** how much of the Barcelona probing delay comes from the 37/44 probes already resolved before metering enablement (`t_0 + 70 s`) versus the 7/44 genuinely unresolved probes (Path C), **(2)** how post-window delay jointly crosses approach direction and departure cohort (Path B) and whether signal-offset desynchronization accompanies physical queue memory (Path A), and **(3)** in a closed-loop, strictly causal, pre-registered 4-arm comparison across all three Stage-2 strata (`bcn1875_b0`, `slc_b0`, `slc_b20`, `20` independent 4-shift histories each), what happens when an operator cancels redundant pre-actuation probes and logs already-observed pre-70s hits with unit weight `w = 1` (`Cond_PreAct_Gated_IPW20`) versus pure pre-actuation sensing (`Censored_PreAct_Obs`), unconditional probing (`Mondrian_Aug_IPW20`), and censored updates (`Mondrian_Aug_Censored`).

---

## 1. Non-Negotiable Scientific Integrity & Scope Boundaries

1. **Zero fabrication, zero cherry-picking, zero spin**: Every result — including fixed-LTM UDOT RMSE shifts, Salt Lake City null/wide-CI contrasts, bidirectional flip counts, and whatever closed-loop delay/coverage outcomes emerge from `Cond_PreAct_Gated_IPW20` and `Censored_PreAct_Obs` — is reported verbatim.
2. **Pre-registered before execution**: Both bounded microscopic experiments (`V24-1` Path A+B and `V24-2` Pre-Actuation-Gated Conditional Probing) are locked in this document BEFORE remote dispatch, using the EXACT same Eclipse SUMO 1.25.0 binary, networks, demand generators, 20 trajectory seeds, and safety invariants (`0` collisions, `0` teleports, `0` signal-safety violations) as `v12`/`v14`, with mandatory `<= 1e-4` veh-h parity verification against archived `v12`/`v14` baselines on a smoke shard before full sharding.
3. **Never split an adaptive history across shards**: Each `scheduleurm` shard executes complete 4-shift adaptive histories (`t01..t20`), with explicit merge completeness, key uniqueness, exit-code, and safety assertions executed on the remote jump host before pulling compact JSON summaries locally.
4. **Honest evidence hierarchy & no self-inflation**: Internal integrity verification (`TOTAL_ERRORS=0`), Lean 4 machine checking (`30/30`), unit tests, and internal blind subagent review are bounded consistency audits — NEVER equated with external peer review or field validation. Do NOT self-assign a `v24` numerical score.
5. **Strict *Nature Cities* prose & formatting standards**:
   - Strip ALL internal jargon, code tokens, engineering verification logs, and revision scars from Manuscript and SI.
   - Eliminate defensive-only filler: lead with conclusion -> physical/information mechanism -> explicit scope condition; respond only to real misconceptions in prior traffic/control/conformal literature.
   - Maintain `Title <= 90 ch`, `Abstract <= 150 w`, `MainProse <= 3,500 w` under BOTH markdown-stripped and raw-whitespace word counts (target headroom `<= 3,420 w`), `Methods <= 3,000 w`, `7` display items (`Figs. 1–6 + Table 1`), `50/50` sequential references.

---

## 2. Stepwise Execution Pipeline (`R01–R09`)

### R01 — Live Read-Only Archive & UDOT Physical Re-Verification (`zndx` + `gpu2`)
- **Script**: `scripts/paper_v24/extract_v24_zero_sim_and_udot_audits.py`
- **Artifact**: `artifacts/remote_evidence/v24_closure_20261219/v24_zero_sim_and_udot_audit.json`
- **Exact extractions**:
  1. **Path C (`v12 × v14` per-probe join across all 60 trajectories)**:
     - `bcn1875_b0` (`44` probes): `37` pre-70s already-hit vs `7` unresolved; exact 2×2 slot-4 overlap (`Pre&S1-3=25, Pre&S4=12, Unr&S1-3=7, Unr&S4=0`); exact 20-history paired shift delay (`+7.3725 [+2.1898, +12.5551]` veh-h/shift = `64.8%`, `P_W = 0.002808` vs `+3.9972 [-0.6275, +8.6219]` = `35.2%`, per-probe `+45.68` vs `+15.94`); identical-prefix `30/44` sensitivity (`+7.3133`); Censored-trajectory pre-70s comparability (`36/44`, `Both=35, Disagree=3`); Astra §08 paired `later - earlier` post-window cohort contrast (`+4.15 [-0.68, +8.98]`, `15/4/1`, `P_W = 0.0401`).
     - `slc_b0` (`33` probes) and `slc_b20` (`26` probes) symmetric joins, including exact root-cause audit of `slc_b20`'s `8/8` zero-cost pre-70s probes (all hit at `t_0 + 61 s` with upstream guard saturation / identical control state).
  2. **Astra §07 Bidirectional Flip Tables (`v12 × v13`, metered & unresolved at `70 s`)**:
     - Exact 2×2 transition matrices (`0->0, 0->1, 1->0, 1->1`) from realized metered outcome to both `pi_cont` and `pi_0` across `bcn1875_b0` (`n=25`: `0/1/0/24`), `slc_b0` (`n=116`: `52/17/2/45` under `pi_cont`, `47/22/1/46` under `pi_0`), and `slc_b20` (`n=95`: `36/11/2/46` under `pi_cont`, `34/13/2/46` under `pi_0`).
  3. **Table S9 44/44 Live Deterministic Recomputation (`zndx` raw `results_r3_c1/r3_c3` + `v10_r3_forecast_and_aci_summary.json`)**:
     - Zero inherited legacy cells; every one of the 44 cells across 8 families (`b0/b20 × Dir/FH × Always/Ref1`) computed live via `wilcoxon_deterministic` (`n_eff <= 50` and no ties -> `exact_enumeration`, else `asymptotic_normal`), recording exact `n_eff` (fixing `S395`: `b20 Dir Always` min `194`, `b20 FH Always` min `195`), `has_ties`, `W`, `method_used`, unrounded `p_raw`, and `p_holm`.
  4. **Table S17b Full 5/6-Class SLC Contrasts & Per-Cell Method Labels**:
     - Direct 20-history paired contrasts for ALL 5 (`slc_b0`) / 6 (`slc_b20`) approach classes (`IPW20 - Censored` and `IPW20 - Always`, including `main_opposing = +40.71` and `bypass_diverted = +1.79`) with both common-4 and full-5/6 Holm families; per-cell Wilcoxon method tags fixing Barcelona `downstream_cross` (`asymptotic_normal`, `P = 0.9702 / 1.0000` due to ties).
  5. **California Nov 2024 29-Missing-Label Sharp Recall Bounds & Empty-Rate Precision**:
     - Deterministic worst/best completion bounds over the 29 unobserved outcomes under fixed prediction sets: Static Mondrian (`h=5` singleton `{1}` missing) `39.47%–40.46%` vs Delayed Mondrian (`h=3`) `36.19%–37.09%` (disjoint intervals!); exact all-issued (`3.24%`) vs observable (`3.23%`) unstratified delayed empty rate.
  6. **UDOT Signal 7181 LTM 1-Step Timing Fix (`gpu2`)**:
     - Exact 3 canonical analytical test cases (free-flow pulse: `old max_q_stop = 0.5000` vs `fixed = 0.0000`; saturated discharge; backward spillback wave),
     - Complete May 2018 before-vs-after matched-inflow and raw-inflow tables across `strict_DEV`, `strict_CONF`, `shared_DEV`, and `shared_CONF` (showing `CTM` is `#1` on BOTH stop-zone `0.4484` and whole-link `0.5662`, corrected `LTM` is `0.4853` / `0.5665`, both strictly outperforming `PointQueue` `0.5000` / `0.6097` and cycle-averaged baselines `0.6541–0.6610`),
     - Exact 5,471-cycle verification of `R = Phi / (1 - s/w)` vs `Psi = Phi + s/w` threshold equivalence (`wedge_R == wedge_Psi`, zero rounding flips).

### R02 — Experiment V24-1: Barcelona Path A + Path B Exact Cross-Table & Phase-Offset Audit (`scheduleurm` on `gpu1`)
- **Worker**: `scripts/remote/v24_closure/run_v24_path_ab_bcn_worker.py`
- **Dispatch**: `scheduleurm` on `gpu1` (Eclipse SUMO 1.25.0), `10` shards (`2` trajectories/shard, covering all `20` Barcelona histories `t01..t20` and all `44` single-probe pairs + `Censored` baselines).
- **Pre-registered outputs**:
  - **Path B Exact Cross-Table**: `4 approaches × 3 departure cohorts (pre-window, in-window, post-window) × 2 accrual windows (in-window, post-window)` + unentered/unfinished vehicle counts and excess delay, with hard runtime assertion reconstructing `+5.111`, `+2.744`, `+7.003`, `+9.859`, and `+11.370` to `<= 1e-5` veh-h!
  - **Path A Signal-Offset Desynchronization Audit**: Per-junction (`local_tls` and `meter_tls`) phase-start timestamps under `Probed` and `Censored`, measuring exact cycle-by-cycle phase-start offset shift `|phi_probe - phi_cens|` mod cycle after metering exit (`t > t_exit`) and after observation cutoff (`t > t_2`), separating pure physical queue memory (zero phase drift) from signal-offset desynchronization (nonzero persistent phase shift)!
  - **Hard gates**: `20/20` trajectories, `max_v14_parity_err <= 1e-4` veh-h, `0` collisions, `0` teleports, `0` safety violations.

### R03 — Experiment V24-2: Pre-Actuation-Gated Conditional Probing Closed-Loop Mechanism Test (`scheduleurm` on `gpu1`)
- **Worker**: `scripts/remote/v24_closure/run_v24_cond_probing_worker.py`
- **Dispatch**: `scheduleurm` on `gpu1` (Eclipse SUMO 1.25.0), `30` shards (`2` complete 4-shift histories/shard across `bcn1875_b0`, `slc_b0`, `slc_b20`; total `60` histories = `240` shifts per arm). Never splits an adaptive history across shards!
- **Pre-registered causal arms (on identical 20 histories, seeds, and `probe_u` draws as `v12`)**:
  1. `Mondrian_Aug_Censored` (archived parity check on smoke shard; loaded/verified across all 60 histories)
  2. `Mondrian_Aug_IPW20` (archived parity check on smoke shard; loaded/verified across all 60 histories)
  3. **`Censored_PreAct_Obs`** (pure pre-actuation sensing control): `act = is_s1` always (zero holdout probing); pushes `(abs_av, y_obs, err, w=1.0)` for all `not act` events AND all `act` events whose 1-s connected queue already hit in `(t_0+60, t_0+70]` before enablement.
  4. **`Cond_PreAct_Gated_IPW20`** (Astra §21 falsifiable candidate): at `t_0+60`, marks `pending_probe = (is_s1 and probe_u < 0.20)`. At `t_0+70` (earliest safe metering enablement), if the 1-s connected queue already fired in `(t_0+60, t_0+70]`, **cancels the redundant holdout probe**, meters (`act = True`), and pushes `(abs_av, 1, err, w=1.0)` (unit weight, NOT `5.0`); ALL metered already-hit `{1}` alerts also push `(abs_av, 1, err, w=1.0)`; ONLY genuinely unresolved `{1}` alerts at `t_0+70` execute the `q=0.20` holdout probe (`act = False`, `w = 1/0.20 = 5.0`).
- **Pre-registered evaluation (100% honest reporting)**:
  - 20-history paired total shift delay (with 95% $t_{19}$ CIs, exact Wilcoxon $P$, LOO range) for `Cond_PreAct_Gated_IPW20 − Aug_IPW20`, `Cond_PreAct_Gated_IPW20 − Censored`, `Cond_PreAct_Gated_IPW20 − Censored_PreAct_Obs`, and `Censored_PreAct_Obs − Censored`.
  - Unentered & unfinished vehicle counts, ALL 4/5/6 approach classes with simultaneous Bonferroni/sup-$t$ 95% CIs and full-class Holm $P$-values, realized vs cancelled probes, AND negative/positive coverage evaluated against fixed baseline $\pi_0$, live continuation $\pi_{\mathrm{cont}}$, and unblocked baseline $\bar{0}$!

### R04 — Lean 4 Formalization (`29 -> 30` Machine-Checked Declarations)
- Add `preact_gated_ipw_unbiased` in `formal/lean4/SpillbackTheorem/Basic.lean` verifying the exact single-step conditional unbiasedness identity for pre-actuation-gated conditional probing (`w=1` when `preact_hit = 1`, `w = 1/q` with observation probability `q` when `preact_hit = 0`). Build with `ELAN_TOOLCHAIN=leanprover/lean4:v4.37.0 lake build` (0 `sorry`, 0 `axiom`).

### R05 — Empirical, Statistical & Implementation Alignment (Astra §§06–14, §22)
- Close EVERY line-item catch: `S311` Peachtree `90` green/yellow vs `100` red (`190` total, `25` vehicles, phase-mapping diagnostic), UDOT nominal lane-count capacities + single-channel proxies + `R = Phi/(1-s/w)` + fixed LTM table, California 29-missing sharp recall bounds + `encoded as 0 without a separate missingness flag` + `3.24% / 3.23%` empty rate, 5-s pre-specified fallback, Algorithm S2 `1,922` vs `1,466` replays, distinct static/continuous bypass windows, `15%` turn-source & BCN `K=0.070`, `Table S9` 44/44 live deterministic, `Table S17b` full SLC 5/6-class + per-cell methods, `67.0%–73.0%` scoped to `Aug. IPW20` + pooled `+6.49 pp` vs equal-weight `+5.60 pp`, Paris `149` pairs & Austin `187` excluded controls, `M63` remove `"rising"`, `M54` distinguish fixed `-2.64%` vs soft `-11.69%`, `M78` separate halted vs unentered `+4.18` vs running `+13.39`.

### R06 — Bibliography Refinement (`50/50`, Astra §15)
- `scripts/paper_v24/build_v24_bibliography_and_archive.py`: Add `Liu & Chang (2011)` (*Transp. Res. Part C* 19(1):130–144, DOI `10.1016/j.trc.2010.04.005`) and `Hu & Wager (2022)` (`arXiv:2209.00197`, Preprint), retiring two redundant introductory refs while preserving `50/50` sequential numbering and exact 3-axis accounting (zero Axis A/B conflict).

### R07 — Publication Figures & Source Data (`v24`, Astra §17)
- Rebuild `Fig1` (`1a` two-row/non-uniform clock with `H - t_0`, `+60 s`, separated full-shift `+13.96` vs single-probe `+1.51 / +9.86`; `1b–e` clean), `Fig3` (`3c` coverage vs recall + 29-missing sharp bounds + example rank note), `Fig4` (simulated + assumed-demand title & seed labels), `Fig5` (`5b` distinct probe vs alert denominators + Path C `+7.37 vs +4.00` & SLC 20% headroom contrast), `Fig6` (uncluttered `>= 6.10 pt` print layout integrating Path B exact cross-table, Path A phase-offset audit, and V24-2 Conditional Probing closed-loop benchmark), and `paper/source_data_v24/` (1-to-1 panel keys).

### R08 — Clean *Nature Cities* Manuscript, SI & PDF Build (`v24`)
- Adopt Astra §16's crisp 3-paragraph Introduction updated with our Path C / Path B / Path A / V24-2 findings; enforce Writing Rules #1–#5 (zero internal jargon, zero defensive filler, conclusion -> mechanism -> condition); compile `paper/manuscript_v24_nature_cities.{md,tex,pdf}` and `paper/supplementary_information_v24.{md,tex,pdf}` with `0` right overflows, `0` sparse interior pages, vector Fig. S1 embedded, and dual word counts strictly inside *Nature Cities* limits.

### R09 — Substantive Verification, Offline Rebuild & Blind Cold Audit
- `tests/test_v24_scientific_contracts.py` (live LTM 3 analytical cases, California 29-missing bounds, Path C exact join, `Table S9` 44/44 live deterministic, `Table S17b` per-cell methods, V24-1 Path B marginal reconstruction & Path A phase-offset check, V24-2 conditional probing parity & weight rules, PyMuPDF overlap/typography & clean-prose checks).
- `scripts/paper_v24/verify_v24_scientific_integrity.py` (`TOTAL_ERRORS=0`) + `verify_v23_scientific_integrity.py` (`TOTAL_ERRORS=0`).
- `scripts/paper_v24/run_v24_offline_reproduction_check.py` (clean temp-dir full rebuild).
- Fresh read-only blind subagent (`v24 Blind Pre-Submission Auditor`) -> close any catches -> **`PASS (8/8)`**.
- Update `evidence_ledger/claim_evidence_ledger.yaml` (`24.0.0`) and `AGENTS.md` (NO `git commit` / NO `git push` until requested).
