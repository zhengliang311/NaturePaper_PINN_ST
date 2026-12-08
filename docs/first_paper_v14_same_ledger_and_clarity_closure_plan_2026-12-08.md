# Paper 1 `v14.0` Pre-Locked Same-Ledger Time-Resolved Accounting, Strict XML Lane-Link Audit & Readability Closure Plan (2026-12-08)

## Scope & Pre-Registration Nature (Explicit Boundary)

This document responds to GPT-6 Astra's independent review of commits `ff5e27b / 830e15f / a2bcf07` (`docs/audits/paper1_v13_independent_review_and_revision_plan_20261208.md`, rating `v13.0` at `8.5 / 7.5 / 7.0 / 8.0 = 7.75`). **This commit locks a bounded reanalysis protocol strictly on the existing `v12` exogenous histories (`n = 20` independent 4-shift histories/stratum, same locked seeds, same 3 OSM networks, zero new cities/algorithms/threshold tuning); it is NOT a fresh unseen municipal deployment or an external third-party timestamped registry.**

All historical `v10`, `v11`, `v12`, and `v13` paper deliverables (`paper/*v10*`–`paper/*v13*`) remain strictly unmodified.

---

## Locked Issue Closure Matrix (`E01–E10`)

1. **`E01` [P1] Exact Same-Ledger Cumulative Cutoff Decomposition $J(h)$ + Spatial Queue Trajectories (`V14-C1`)**
   - For every fixed-action run in `V13-C2-tel` (`276` distinct `5,400 s` common-demand runs across `bcn1875_b0`, `slc_b0`, `slc_b20`, split across **60 ultra-parallel HPC shards**), compute the **identical** per-vehicle positive-part excess travel-time ledger at arbitrary horizon cutoff $h \in (0, 5400]$ s from exact `tripinfo.xml` arrival times and scheduled departures:
     $$J(h; a) = \frac{1}{3600}\sum_{i \in \mathcal{V} : t_{\mathrm{dep},i} < h} \max\!\Big(0,\; \min(t_{\mathrm{arr},i}(a), h) - t_{\mathrm{dep},i} - \min\!\big(T_{\mathrm{free},i}^{\mathrm{base}},\; h - t_{\mathrm{dep},i}\big)\Big).$$
   - Independently compute three interval increments for every single-probe perturbation $a^{(p)}$ ($p \in P$) relative to $a^C$ at cutoffs $t_1 = t_{\mathrm{issue},p}$, $t_2 = \min(5399, t_{0,p}+1200)$, $H = 5400$:
     - $\Delta J_{\mathrm{pre}} = J(t_1; a^{(p)}) - J(t_1; a^C)$
     - $\Delta J_{\mathrm{in}} = [J(t_2; a^{(p)}) - J(t_1; a^{(p)})] - [J(t_2; a^C) - J(t_1; a^C)]$
     - $\Delta J_{\mathrm{post}} = [J(H; a^{(p)}) - J(t_2; a^{(p)})] - [J(H; a^C) - J(t_2; a^C)]$
   - **Also compute on the exact same $J(h)$ ledger**:
     - Approach-class cumulative excess delay $J_c(h; a)$ verifying $\sum_c J_c(h; a) = J(h; a)$ at every cutoff.
     - Signed (unclamped) cumulative excess $J_{\mathrm{signed}}(h; a)$ and exact positive-part clamping residual $J(h) - J_{\mathrm{signed}}(h)$.
     - **Time-resolved multi-probe interaction** $M(h) = [J(h; a^{(P)}) - J(h; a^C)] - \sum_{p \in P}[J(h; a^{(p)}) - J(h; a^C)]$, explicitly split into $(0, \max_{p\in P} t_{2,p}]$ (overlapping/inside probe windows) vs $(\max_{p\in P} t_{2,p}, 5400]$ (strictly after all probe label windows) AND on a 60-s grid `0, 60, ..., 5400`!
     - Full 60-s grid profiles of $\Delta J(h)$ for `a^I - a^C`, `a^{(P)} - a^C`, `a^{(E)} - a^C`, single-probe sums, and per-approach `J_c(h)`.
     - Departure-cohort split (`dep < t_1`, `t_1 <= dep <= t_2`, `dep > t_2`).
     - `summary.xml` `running(t)` vs `waiting(t)` (unentered) vehicle counts + **10-s spatial physical queue / halted-vehicle / occupancy profiles** across `block_edge`, `crit_block_edges`, `upstream_guard_edges`, `crit_cross_edges`, and `upstream_cross_edges`.
   - **Hard stopping / falsification rule**: If ANY shift fails $|\Delta J_{\mathrm{pre}}| \le 10^{-10}$, $|\Delta J_{\mathrm{pre}} + \Delta J_{\mathrm{in}} + \Delta J_{\mathrm{post}} - \Delta J(5400)| \le 10^{-8}$, $|J(5400) - D_{\mathrm{common\_od}}| \le 10^{-8}$, or $|\sum_c J_c(h) - J(h)| \le 10^{-8}$, **withdraw the time-split attribution immediately**. Even when exact, label `(t_2, 5400]` honestly as **post-window excess-delay increment** (which incorporates residual queue carryover plus interactions with subsequent 900-s blockages and signal cycles — NOT attributing it solely to a single unobstructed release wave!). Keep forward `adapt | probe` (`−0.49`) strictly distinct from symmetric Shapley $\phi_E$ (`−0.53`).

2. **`E02` [P1] Fix Reversed Sensing-Tier AUROC Hardcoded Literals (`V14-B` + `build_si_v14.py`)**
   - Eliminate ALL hardcoded sensing-tier AUROC numbers; pull all 4 tiers (`point_loop_only_no_nblk`, `point_loop_plus_nblk`, `full_link_no_nblk`, `full_link_plus_nblk`) across all 3 endpoints (`y_phys_25m`, `y_phys_25m_sust5s`, `y_recv_50`) directly from `v11_c1_unified_endpoint_and_live_mondrian.json` (showing Barcelona `y_recv_50` = **`0.6486 / 0.6937 / 0.5653 / 0.6306`**, where loops + **known** blocked-lane count outperforms full-link + known blocked-lane count!). Enforce automated parity check in `verify_v14`.

3. **`E03` [P1] Strict Zero-Fallback XML Lane-to-Lane Connections & Algorithm S1 Fix (`V14-C2`)**
   - Remove the geometric lane-index fallback (`min(li, n_down-1)`) from `_build_lane_tracks`. Use explicit SUMO XML/TraCI `<connection>` links ONLY (on Paris `204056329#4 → 668237354`: `1→0` and `2→1`, NO `0→0`!).
   - Re-evaluate all `600/600` baseline episodes (`12` ultra-parallel shards) with:
     - exact per-episode `inc_id` label parity check vs archived `V12-C1a` shards;
     - strict 3-way clearance timing (`t < t_0 + dur_s`, `t == t_0 + dur_s`, `t > t_0 + dur_s`).
   - Fix `Algorithm S1` pseudocode to match production code: seed strictly from the **single downstream-most slow vehicle** (`lead_df <= 25.0 m`), then require `df - prev_dr <= 15.0 m` sequentially (regressed by `[1,6] m` vs `[24,29] m` unit test). Do NOT claim simultaneous `blk_slow` proves cross-junction vehicle-to-vehicle continuity.

4. **`E04` [P2] Complete `V14-C0` 9-Fork Micro-State Verification (`9` ultra-parallel shards)**
   - Re-check the exact 9 original forks (`slots 0–1`) including remaining phase time, elapsed phase timer, active phase name, `conn_tail_m`, `lane_tail_m`, `max_link_cont_green`, `safety_violations`, clearance-detector timer/state, and observation buffer alongside vehicle IDs/lanes/positions/speeds/TLS/maxSpeed.
   - Correct phrasing: serialized reload **passed `0/9`** (not `"failed 0/9"`); label `55.85 / 146.12 veh-h` explicitly as *observation-window vehicle-count integral differences*; do not isolate divergence solely to RNG without ruling out other serialization effects.

5. **`E05` [P1/P2] Zero-New-SUMO Archive Audit (`V14-B`)**
   - Verify all **`303/480`** identical-action pair-shifts directly against both archived `v12_c1b` shift delays (`max |J_ipw - J_cens|`).
   - Compute exact order-dependent coverage shift decomposition (`Old hybrid → Common-prefix hybrid → Common-prefix homogeneous pi_0`) with exact numerators/denominators.
   - Read exact stored `ex_ante_breakeven_p_thr` (`0.404339` on SLC 20%), check if any `cal` (100) or `live` (320) `p_hat` falls between `0.404281` and `0.404339`, and report single-factor arithmetic sensitivity (`swap C alone` vs `swap G alone`).
   - Record exact non-zero pair count, tie count, and exact vs asymptotic Wilcoxon method for every `P`-value (`SLC n=200` `n_nz=157` reported as *asymptotic* two-sided normal-approximation!).
   - Output direct movement-level paired contrasts on Barcelona `upstream_cross` (`IPW20 − Always = +5.73 [+0.79, +10.66]`, `IPW20 − Cens = +3.03 [−2.40, +8.46]`).

6. **`E06–E10` [P1/P2] Terminology, Literature, Readability Leap (`Fig. 5` + `Fig. 6` = 8 Display Items!), SI Hygiene & Honest Comparison**
   - Replace unqualified `"equity"` with **approach-level / movement-level delay**; replace `"neutral"` on `Always +1.16` with **"no change detected"**; note `P=0.0425` multi-probe interaction as one exploratory member of a decomposition family; flag static `n=200` replay as a single realized adaptive path.
   - Add **Bojinov, Simchi-Levi & Zhao (2023)**, **Murphy (2003)**, and **Shapley (1953)** (`61/61` sequential refs); fix 4 citation-grouping mismatches (`Geifman`, `Guo`, `NGSIM`, `Horvitz–Thompson`, preprints marked explicitly, macro MFD citations separated).
   - **Split `Fig. 5` into `Fig. 5` (Endpoints & 3-world targets + step-down decomposition) + `Fig. 6` (Traffic cost of learning: Shapley, same-ledger `J(h)` time + spatial queue curves, `n=20` shift delays & Barcelona approach-level harm)** (`6 figs + 2 tables = 8` display items, minimum legible font sizes!).
   - Rewrite Abstract around **1 physical, 1 information, 1 intervention result** (moving `13,992` to Methods; distinguishing evidence strength across the 3 questions); sharpen decision-first 4-para Intro; scrub remaining audit phrases (`version control`, `index % 5`, script arm names); note Barcelona `2×2` protocol is a **bundle**; fix SI page splits (`Alg. S2`, `Table S5`, `Table S7`); add explicit author/AI-tool disclosure placeholder block; lock exact 4-column comparison schema (`重要性与深度 | 创新与贡献 | 可读性 | 期刊匹配度 | 均分`) & note Arora et al. (2026) is a **navigation-app** (not municipal traffic-signal) switchback trial; separate `x` labels vs numeric cells in `verify_v14`!

---

## Locked Lean 4 & Contract Tests

- Lean 4: `27/27` algebraic propositions (`+theorem_6f_cumulative_cutoff_telescoping`), 0 warnings / 0 `sorry` / 0 custom axioms.
- Contract tests: `tests/test_v10..v14_scientific_contracts.py` (`51/51` passing).
