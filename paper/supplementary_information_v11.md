# Supplementary Information: Three coupled clocks govern urban arterial metering under disruption

This document supplies complete derivations, machine-checked algebraic theorem correspondence, code-faithful algorithm specifications, and full empirical and microscopic simulation tables supporting the main article (Supplementary Notes 1–8).

## Supplementary Note 1: Two-front kinematics, secant monotonicity and formal proof scope

Under a triangular fundamental diagram with free-flow speed $v_f$, backward release wave speed $w > 0$, jam density $k_b$, and capacity flow $q_{\mathrm{cap}} = w(k_b - k_c)$, consider a full downstream blockage ($q_{\mathrm{res}} = 0$) of duration $\Delta = t_c - t_0 > 0$ starting from initial queue $x_0 \ge 0$ strictly downstream of an upstream intersection at distance $L > x_0$. Constant arriving flow $(q_{\mathrm{in}}, k_{\mathrm{in}})$ pushes the queue tail upstream at $s = q_{\mathrm{in}} / (k_b - k_{\mathrm{in}}) < w$. Reopening at $t_c$ launches a release wave at speed $w$ whose intersection with the tail satisfies

$$t^* = t_c + \frac{x_0 + s\Delta}{w - s}, \qquad x^* = \frac{w(x_0 + s\Delta)}{w - s}.$$

With reach $\Phi = (x_0 + s\Delta)/L$ and shadow index $\Psi = \Phi + s/w$, arrival occurs strictly after reopening iff $\Phi < 1$, and contact persists for positive duration $\tau_{\mathrm{obs}} = (L/s)(\Psi - 1) > 0$ iff $\Psi > 1$ ($\Psi = 1$ gives zero-duration grazing).

**Closed-blockage secant ratio correction (Theorem 21).** Across an intervening signal with effective green ratio $\gamma \in (0, 1)$, the average-service-state secant slope is $\bar{w}_{\mathrm{sec}}(\gamma) = \gamma w / [1 + (1 - \gamma)w / v_f] < \gamma w$. Under a **full closed blockage** ($q_{\mathrm{res}} = 0$) with demand scaled as $q_{\mathrm{in}} = a \gamma q_{\mathrm{cap}}$ ($a \in (0, 1)$), algebraic simplification yields

$$\frac{s(\gamma)}{\bar{w}_{\mathrm{sec}}(\gamma)} = \frac{a\,(v_f + w - \gamma w)}{v_f + w - a\gamma w},$$

whose difference for $0 < \gamma_1 < \gamma_2 < 1$ has strictly positive numerator $a(1 - a)(v_f + w)w(\gamma_2 - \gamma_1) > 0$. Therefore $s/\bar{w}_{\mathrm{sec}}$ is **strictly decreasing** in $\gamma$ whenever $q_{\mathrm{res}} = 0$ (Theorem 21). The two-point numerical comparison in Theorem 7 (`9/17` vs `67/1287`) uses a **non-zero residual supply** ($q_{\mathrm{res}} = 15/8$) and must not be read as non-monotonicity of the closed-blockage model.

**Trigger-conditional net benefit identity (Theorem 22).** For any binary trigger $A$ selecting $n_A = n_1 + n_0 > 0$ episodes with precision $p_A = n_1 / n_A$, trigger-conditional mean true-positive saving $G_A$, and false-positive added delay $C_A$, exact mean delay saving per actuated episode is $B_A = p_A G_A - (1 - p_A) C_A$. Its exact gap relative to substituting pool-average effects $(G_{\mathrm{all}}, C_{\mathrm{all}})$ is

$$n_A\big(B_A - [p_A G_{\mathrm{all}} - (1 - p_A)C_{\mathrm{all}}]\big) = n_1(G_A - G_{\mathrm{all}}) - n_0(C_A - C_{\mathrm{all}}),$$

showing why homogeneous break-even thresholds $\mathrm{PPV}^* = C_{\mathrm{all}}/(G_{\mathrm{all}} + C_{\mathrm{all}})$ break down when predictors preferentially select severe positives or benign negatives.

### Table S1 | Honest scope boundary of all 22 machine-checked Lean 4 algebraic lemmas

| # | Lemma name | What is formally proved | What is NOT proved |
|---:|---|---|---|
| 1 | `theorem_1a_two_front_exact_meeting` | Integer identity $sw\Delta = w(w\Delta - \Delta(w-s))$ ($x_0=0$) | Continuum PDE entropy solution |
| 2 | `theorem_1b_open_contact_positive_duration` | $s\Delta < L$ and $L(w-s) < sw\Delta \Rightarrow \tau_{\mathrm{obs}} > 0$ | Stochastic or discrete vehicle queues |
| 3 | `theorem_1b_grazing_equality_zero_duration` | $L(w-s) = sw\Delta \Rightarrow \tau_{\mathrm{obs}} = 0$ | Empirical detection probability |
| 4 | `theorem_1c_lag_ordering` | Scaled lag ordering $(L-s\Delta)/s$ in $L,\Delta$ | Signal-offset interaction |
| 5 | `theorem_2a_secant_strictly_below_linear` | $\bar{w}_{\mathrm{sec}} < \gamma w$ for $\gamma \in (0,1)$ | Multi-signal trajectory stability |
| 6 | `theorem_2b_exact_secant_corner_bounds` | Corner box bounds $[1.9491, 2.4951]$ m s$^{-1}$ | Field parameter validity |
| 7 | `theorem_2c_green_ratio_non_monotonicity_counterexample` | Two-point numeric check with $q_{\mathrm{res}}=15/8 > 0$ | Closed-blockage ($q_{\mathrm{res}}=0$) non-monotonicity |
| 8 | `theorem_3_horizon_inversion_monotone` | Longer lag shrinks remaining lead window | Loop temporal washout probability |
| 9 | `theorem_4a_exact_vehicle_conservation` | One-step cell mass balance $N_{t+1}=N_t+q_{\mathrm{in}}-q_{\mathrm{out}}$ | CFL convergence to LWR |
| 10 | `theorem_4b_upstream_storage_phase_boundary` | Algebraic upstream storage capacity check | Closed-loop spillover prevention |
| 11 | `theorem_1d_initial_queue_two_front` | General $x_0 \ge 0$ meeting $x^* = w(x_0+s\Delta)/(w-s)$ | Non-uniform initial density profiles |
| 12 | `theorem_4c_normalized_gregoire_pressure_bounds` | Normalized pressure $\tilde{\psi}(\rho) \in [0,1]$ | Network throughput optimality |
| 13 | `theorem_4c_normalized_gregoire_pressure_endpoints` | Boundary checks $\tilde{\psi}(0)=0, \tilde{\psi}(1)=1$ | SUMO controller performance |
| 14 | `theorem_4c_normalized_gregoire_pressure_monotone` | Strict monotonicity of $\tilde{\psi}$ in $\rho$ | Multi-phase Lyapunov stability |
| 15 | `theorem_4d_common_od_finite_horizon_conservation` | In-horizon travel time = integrated occupancy | Dynamic equilibrium rerouting |
| 16 | `theorem_5a_auroc_rank_swap_extremality` | Pairwise rank-swap bound for prefix/suffix sweeps | Uniqueness under tied scores |
| 17 | `theorem_5b_gregoire2015_eq5_full_capacity_saturation` | Eq. (5) equals 1 when $X_a = C_a$ | Global gridlock avoidance |
| 18 | `theorem_5c_movement_continuous_green_bound` | Scalar inductive counter bound $g \le g_{\max}$ | Full NEMA conflict verification |
| 19 | `theorem_5d_matched_policy_breakeven_ppv` | $pG-(1-p)C>0 \iff p > C/(G+C)$ for $G,C>0$ | Heterogeneous selection effects |
| 20 | `theorem_5e_ipw_holdout_probe_unbiased_step` | Single-step pre-clip IPW expectation = uncensored; $w=1$ attenuates | Long-run clipped ACI coverage guarantee |
| 21 | `theorem_2d_closed_blockage_demand_scaled_monotone_decreasing` | For $q_{\mathrm{res}}=0$, $s/\bar{w}_{\mathrm{sec}}(\gamma)$ is strictly decreasing in $\gamma$ | Partial blockage ($q_{\mathrm{res}}>0$) cases |
| 22 | `theorem_6a_trigger_conditional_net_benefit` | Exact selection gap $n_1(G_A-G_{\mathrm{all}})-n_0(C_A-C_{\mathrm{all}})$ | Causal identification from obs. data |

## Supplementary Note 2: California retrospective replay, sharp bounds and ACI clipping

The California freeway archive spans five months (May/October 2023; May/October/November 2024; 72,348 issue-eligible incidents, 99.69% observable, 67,249 matched pairs). Because incidents are drawn from a retrospective published catalog and the November 2024 evaluation slice was inspected across modeling iterations, these experiments constitute a **retrospective fixed-clock replay** rather than a prospective online deployment.

### Table S2 | California November 2024 (10-min issue clock) 7-tier sharp missing-label AUROC bounds ($M=29$ censored, $2^{29}$ completions)

| Information tier | HGB AUROC (obs.) | Sharp min ($k_{\min}$) | Sharp max ($k_{\max}$) | ECE | Scope |
|---|---:|---:|---:|---:|---|
| Geometry & clock | 0.5954 | 0.5931 (11) | 0.5988 (18) | 0.0072 | Issue-time |
| + Pre-incident flow | 0.6143 | 0.6123 (13) | 0.6166 (16) | 0.0105 | Issue-time |
| + Live detector (5-min) | 0.7484 | 0.7451 (17) | 0.7495 (12) | 0.0071 | Issue-time |
| + Catalog incident type | 0.7583 | 0.7551 (17) | 0.7595 (12) | 0.0047 | Catalog field |
| + Hindsight duration | 0.7842 | 0.7815 (12) | 0.7854 (17) | 0.0027 | Retrospective |
| + Hindsight full severity | 0.8516 | 0.8473 (24) | 0.8518 (5) | 0.0046 | Retrospective |
| + Hindsight wave proxy | 0.8556 | 0.8506 (21) | 0.8559 (8) | 0.0043 | Retrospective |

### Table S3 | Explicit adaptive conformal inference clipping bounds and feedback rules across variants

| Variant | Sides | Step $\gamma$ | Clip range | Feedback clock | Action rule | Target $\alpha$ |
|---|---|---:|---|---|---|---|
| California 2024-11 replay | Two-sided ($\alpha_0, \alpha_1$) | 0.01 | $[0.001, 0.999]$ | Stopping time (non-intervened) | Singleton $\{1\}$ | 0.10 |
| Static counterfactual replays (SLC/Paris/BCN) | Two-sided ($\alpha_0, \alpha_1$) | 0.02 | $[0.0, 1.0]$ | Stopping time ($t_{\mathrm{avail}} \le t_{\mathrm{issue}}$) | Singleton $\{1\}$ | 0.10 |
| Prior 40-shift SLC audit (Note 7) | One-sided ($\alpha_{0,\mathrm{live}}$ only) | 0.02 | $[0.005, 0.50]$ | Matured un-metered $Y=0$ only | $\hat{p} > q_{0,\mathrm{live}}$ | 0.10 |
| **New 1,152-shift live trajectories (Note 5)** | **Two-sided ($\alpha_0, \alpha_1$)** | **0.04** | **$[0.001, 0.999]$** | **Overlapping 900 s vs 1,200 s horizon** | **Strict $\hat{C}_i = \{1\}$ (never $\emptyset$)** | **0.10** |

## Supplementary Note 3: Pressure control algorithms, Barcelona factorial and four-quadrant break-even precision

**Algorithm S1 (Exact signed max-pressure, Varaiya 2013 Eq. 21).** For each turn movement $(l, m)$ with queue $x(l, m)$, downstream turning fractions $r(m, p)$, and usable lane count $c_{\mathrm{eff}}(l, m)$, signed pressure is $w(l, m) = x(l, m) - \sum_p r(m, p) x(m, p)$ (no truncation at zero). Phase pressure sums $c_{\mathrm{eff}}(l, m) w(l, m)$ over movements served by the phase. Under incident-aware local disabling, $c_{\mathrm{eff}} = 0$ on movements entering a fully blocked link. *Lane-sharing note:* On shared through-turn approaches, usable lane counts approximate independent discharge channels rather than an explicit queue-blocking shared-lane service model.

**Algorithm S2 (Capacity-aware backpressure, Grégoire et al. 2015 Eq. 5 & Alg. 1).** With link vehicle count $X_a$, jam storage $C_a$, zone maximum $C_\infty$, and exponent $m = 2$, normalized pressure is

$$P_a(X_a) = \min\!\left(1,\; \frac{X_a}{C_\infty} + \left(2 - \frac{C_a}{C_\infty}\right)\frac{(X_a/C_a)^m}{1 + (X_a/C_a)^{m-1}}\right),$$

and movement weight is $w(a, b) = d_{a,b} \max(0, P_a(X_a) - P_b(X_b))$ with turn-presence indicator $d_{a,b} = \mathbf{1}[x(a, b) > 0]$ (setting $P_b = 1$ when downstream-blocked under incident-aware mode). If all phase pressures tie at zero, a work-conserving rule selects the phase with positive queued demand (retaining the active phase on ties).

**Official 2024 Barcelona vehicle gauging archives.** Municipal weekday counts (`Codi_tipus_aforament = 1`, `Codi_tipus_dia = 2`, December 2024) on Carrer de València report 27,013 veh day$^{-1}$ at station `4073` (Rambla de Catalunya) and 26,556 veh day$^{-1}$ at station `4063` (Pau Claris), mean 26,784.5 veh day$^{-1}$. Multiplying by an assumed peak-hour factor $K = 0.070$ produces the **official-IMD-derived demand scenario** of **1,874.9 veh h$^{-1}$** (note: both station descriptions represent 2-lane loop installations projected onto the 4-lane simulated OSM arterial segment; downstream station `4047` Girona records 19,388 veh day$^{-1} \times 0.070 = 1,357.2$ veh h$^{-1}$, matching the 1,350 veh h$^{-1}$ synthetic peak).

### Table S4 | Controlled single-factor Barcelona $2 \times 2$ demand $\times$ protocol decomposition (800 runs, seeds 9001–9020, 4-lane 360-s closure)

Old protocol (`P_old`): minor feeder split 68/12 s, 30-s observation buffer, actuation at $t_0+30$ s, fixed clearance-time exit. New protocol (`P_new`): uniform 52/28 s split, 10-s buffer, actuation at $t_0+70$ s, state-based recovery exit (capped at $t_0+660$ s). Zero teleports, zero collisions, zero safety violations across all 800 runs.

| Cell (bypass) | Base (veh-h) | No-hold % [95% CI] | Fixed hold % [95% CI] | Soft hold % [95% CI] (cap) | Grégoire exact % [95% CI] |
|---|---:|---|---|---|---|
| 1,350 / P_old (0%) | 102.38 | +0.04% [-0.93, +1.13] | +6.88% [+4.58, +9.56] | +8.53% [+6.52, +10.54] (0/20) | +10.07% [+8.59, +11.36] |
| 1,875 / P_old (0%) | 174.41 | +2.79% [+1.08, +4.45] | +26.32% [+24.36, +28.43] | +27.55% [+25.50, +29.59] (0/20) | +14.96% [+11.93, +18.04] |
| 1,350 / P_new (0%) | 107.60 | -2.31% [-3.01, -1.65] | -3.60% [-4.37, -2.79] | -7.01% [-7.47, -6.55] (19/20) | -5.08% [-5.90, -4.17] |
| 1,875 / P_new (0%) | 184.39 | -1.46% [-3.31, +0.44] | -2.64% [-4.57, -0.70] | -11.69% [-12.37, -11.00] (20/20) | -2.14% [-3.43, -0.84] |
| 1,350 / P_old (20%) | 100.13 | -0.03% [-0.99, +1.13] | +1.81% [+0.65, +3.08] | +2.23% [+0.67, +4.05] (0/20) | +9.94% [+8.69, +11.10] |
| 1,875 / P_old (20%) | 160.46 | +0.13% [-0.78, +1.06] | +26.88% [+24.79, +29.01] | +27.14% [+25.55, +28.77] (0/20) | +13.76% [+10.85, +16.74] |
| 1,350 / P_new (20%) | 105.40 | -2.48% [-2.99, -1.97] | -2.87% [-3.30, -2.38] | -5.67% [-6.47, -4.83] (12/20) | -4.71% [-5.32, -4.09] |
| 1,875 / P_new (20%) | 170.32 | -0.39% [-2.28, +1.68] | -0.40% [-2.45, +1.73] | -3.67% [-4.50, -2.87] (20/20) | +0.17% [-0.88, +1.14] |

**Pure effect summary (veh-h vs fixed, 0% bypass):** Raising demand alone under `P_old` (`1,350 -> 1,874.9` veh h$^{-1}$) shifts delay change by `+4.83` (`NoHold`), **`+38.86`** (`FixedHold`), **`+39.32`** (`SA-WH`), and `+15.79` veh-h (`Grégoire`). Switching protocol alone (`P_old -> P_new`) at `1,874.9` veh h$^{-1}$ shifts delay change by `-7.57` (`NoHold`), **`-50.77`** (`FixedHold`), **`-69.59`** (`SA-WH`, 20/20 safety-cap exits at `+300 s` past clearance vs median `+176 s` on `NoHold`/`FixedHold`), and `-30.04` veh-h (`Grégoire`). For comparison, the earlier `320`-run core-IMD fixed-360-s run launched at $t_0+30$ s (`exit_lag` median `+82 s`) produced `+29.08%` (`NoHold`, 0%) and `+29.90%` (20%), demonstrating strong sensitivity to both demand and state-exit timing.

### Table S5 | Complete four-quadrant bootstrap decomposition for Salt Lake City matched-policy break-even precision (960 runs; includes 80.34%)

Quadrant shares over 10,000 bootstrap pairs: $Q_{++} = P(G>0, C>0)$ (well-defined ratio), $Q_{+-} = P(G>0, C\le 0)$ (metering dominates), $Q_{-+} = P(G\le 0, C>0)$ (dominated), $Q_{--} = P(G\le 0, C\le 0)$ (inverted). Conditional 95% intervals are shown **only** inside $Q_{++}$ when $Q_{++} \ge 0.50$.

| Bypass | Policy | Negative regime | $G_{\mathrm{TP}}$ | $C_{\mathrm{FP}}$ | $\mathrm{PPV}^*$ (%) | Quad. (++/+−/−+/−−) | Cond. 95% int. | Net @ $p=0.30$ [95% CI] |
|---|---|---|---:|---:|---:|---|---|---|
| 0% | Fixed hold (frz.) | 0 s (matched div.) | +55.31 | +10.30 | 15.70 | 0.94/0.00/0.06/0.00 | [7.49, 58.53] | +9.38 [-11.86, +29.26] |
| 0% | Fixed hold (frz.) | 0 s (no div.) | +55.31 | +10.30 | 15.70 | 0.95/0.00/0.05/0.00 | [7.39, 59.73] | +9.38 [-10.56, +29.32] |
| 0% | Fixed hold (frz.) | 120 s blockage | +55.31 | -22.13 | 0.00 | 0.34/0.61/0.02/0.03 | — | +32.09 [-0.28, +72.61] |
| 0% | Fixed hold (frz.) | 180 s blockage | +55.31 | -0.77 | 0.00 | 0.10/0.85/0.01/0.04 | — | +17.14 [-2.90, +37.35] |
| 0% | Soft hold sym. (frz.) | 0 s (matched div.) | -36.57 | +6.57 | None | 0.17/0.00/0.83/0.00 | — | -15.57 [-37.17, +6.26] |
| 0% | Soft hold sym. (frz.) | 0 s (no div.) | -36.57 | +6.57 | None | 0.15/0.00/0.85/0.00 | — | -15.57 [-37.43, +6.12] |
| 0% | Soft hold sym. (frz.) | 120 s blockage | -36.57 | -23.41 | None | 0.02/0.14/0.16/0.68 | — | +5.42 [-29.02, +49.13] |
| 0% | Soft hold sym. (frz.) | 180 s blockage | -36.57 | -0.06 | None | 0.09/0.06/0.36/0.48 | — | -10.93 [-32.66, +10.11] |
| 0% | Soft hold sym. (cal.) | 0 s (matched div.) | +17.13 | +6.73 | 28.19 | 0.67/0.00/0.33/0.00 | [6.17, 78.06] | +0.43 [-22.02, +23.09] |
| 0% | Soft hold sym. (cal.) | 0 s (no div.) | +17.13 | +6.73 | 28.19 | 0.68/0.00/0.32/0.00 | [6.31, 79.31] | +0.43 [-22.67, +22.48] |
| 0% | Soft hold sym. (cal.) | 120 s blockage | +17.13 | -21.89 | 0.00 | 0.24/0.43/0.12/0.21 | — | +20.46 [-14.01, +62.70] |
| 0% | Soft hold sym. (cal.) | 180 s blockage | +17.13 | -0.61 | 0.00 | 0.17/0.50/0.06/0.27 | — | +5.56 [-16.82, +27.97] |
| 0% | Soft hold dir. (frz.) | 0 s (matched div.) | +22.31 | +7.10 | 24.13 | 0.72/0.00/0.28/0.00 | [6.29, 76.47] | +1.73 [-21.48, +24.12] |
| 0% | Soft hold dir. (frz.) | 0 s (no div.) | +22.31 | +7.10 | 24.13 | 0.72/0.00/0.28/0.00 | [6.23, 76.53] | +1.73 [-21.45, +24.43] |
| 0% | Soft hold dir. (frz.) | 120 s blockage | +22.31 | -1.18 | 0.00 | 0.34/0.38/0.13/0.15 | — | +7.52 [-41.64, +56.02] |
| 0% | Soft hold dir. (frz.) | 180 s blockage | +22.31 | -0.54 | 0.00 | 0.14/0.58/0.09/0.19 | — | +7.07 [-16.39, +29.61] |
| 0% | Soft hold dir. (cal.) | 0 s (matched div.) | +45.88 | +6.89 | 13.06 | 0.89/0.00/0.11/0.00 | [5.23, 64.06] | +8.94 [-13.65, +30.72] |
| 0% | Soft hold dir. (cal.) | 0 s (no div.) | +45.88 | +6.89 | 13.06 | 0.88/0.00/0.12/0.00 | [5.19, 62.64] | +8.94 [-14.23, +30.91] |
| 0% | Soft hold dir. (cal.) | 120 s blockage | +45.88 | -1.10 | 0.00 | 0.42/0.47/0.05/0.05 | — | +14.54 [-33.93, +64.36] |
| 0% | Soft hold dir. (cal.) | 180 s blockage | +45.88 | +0.38 | 0.81 | 0.58/0.31/0.10/0.01 | [0.05, 25.64] | +13.50 [-8.91, +35.69] |
| 20% | Fixed hold (frz.) | 0 s (matched div.) | +68.65 | +6.75 | 8.95 | 1.00/0.00/0.00/0.00 | [4.91, 26.87] | +15.87 [+0.79, +34.21] |
| 20% | Fixed hold (frz.) | 0 s (no div.) | +68.65 | +10.30 | 13.05 | 1.00/0.00/0.00/0.00 | [7.21, 35.52] | +13.38 [-1.66, +31.71] |
| 20% | Fixed hold (frz.) | 120 s blockage | +68.65 | +1.14 | 1.64 | 1.00/0.00/0.00/0.00 | [0.62, 6.35] | +19.79 [+4.84, +37.84] |
| 20% | Fixed hold (frz.) | 180 s blockage | +68.65 | -1.42 | 0.00 | 0.02/0.98/0.00/0.00 | — | +21.59 [+6.32, +39.80] |
| 20% | Soft hold sym. (frz.) | 0 s (matched div.) | +5.74 | +5.40 | 48.46 | 0.57/0.00/0.43/0.00 | [5.46, 76.71] | -2.06 [-26.18, +21.67] |
| 20% | Soft hold sym. (frz.) | 0 s (no div.) | +5.74 | +6.57 | 53.40 | 0.57/0.00/0.43/0.00 | [6.40, 77.65] | -2.88 [-26.87, +21.23] |
| 20% | Soft hold sym. (frz.) | 120 s blockage | +5.74 | -0.37 | 0.00 | 0.07/0.50/0.05/0.37 | — | +1.98 [-22.11, +26.04] |
| 20% | Soft hold sym. (frz.) | 180 s blockage | +5.74 | +23.45 | 80.34 | 0.49/0.09/0.39/0.03 | — | -14.69 [-56.19, +20.54] |
| 20% | Soft hold sym. (cal.) | 0 s (matched div.) | +18.76 | +4.95 | 20.87 | 0.67/0.00/0.33/0.00 | [4.18, 77.37] | +2.16 [-23.55, +27.29] |
| 20% | Soft hold sym. (cal.) | 0 s (no div.) | +18.76 | +6.73 | 26.39 | 0.68/0.00/0.32/0.00 | [5.68, 82.61] | +0.92 [-23.99, +25.82] |
| 20% | Soft hold sym. (cal.) | 120 s blockage | +18.76 | +1.35 | 6.72 | 0.67/0.00/0.33/0.00 | [0.93, 45.63] | +4.68 [-20.68, +29.93] |
| 20% | Soft hold sym. (cal.) | 180 s blockage | +18.76 | -0.76 | 0.00 | 0.05/0.63/0.01/0.31 | — | +6.16 [-18.97, +31.32] |
| 20% | Soft hold dir. (frz.) | 0 s (matched div.) | +22.99 | +4.91 | 17.59 | 0.75/0.00/0.25/0.00 | [4.96, 72.14] | +3.46 [-16.95, +23.18] |
| 20% | Soft hold dir. (frz.) | 0 s (no div.) | +22.99 | +7.10 | 23.59 | 0.76/0.00/0.24/0.00 | [7.04, 78.55] | +1.93 [-17.64, +21.55] |
| 20% | Soft hold dir. (frz.) | 120 s blockage | +22.99 | +1.13 | 4.69 | 0.76/0.00/0.24/0.00 | [1.11, 34.16] | +6.11 [-13.28, +25.61] |
| 20% | Soft hold dir. (frz.) | 180 s blockage | +22.99 | +0.55 | 2.33 | 0.66/0.11/0.16/0.07 | [0.17, 24.37] | +6.51 [-12.63, +26.08] |
| 20% | Soft hold dir. (cal.) | 0 s (matched div.) | +40.33 | +4.83 | 10.69 | 0.85/0.00/0.15/0.00 | [3.89, 58.05] | +8.72 [-13.95, +31.18] |
| 20% | Soft hold dir. (cal.) | 0 s (no div.) | +40.33 | +6.89 | 14.60 | 0.85/0.00/0.15/0.00 | [5.35, 65.09] | +7.27 [-14.85, +30.21] |
| 20% | Soft hold dir. (cal.) | 120 s blockage | +40.33 | +1.14 | 2.76 | 0.85/0.00/0.14/0.00 | [0.78, 24.07] | +11.30 [-10.53, +33.97] |
| 20% | Soft hold dir. (cal.) | 180 s blockage | +40.33 | +0.46 | 1.13 | 0.66/0.20/0.11/0.04 | [0.09, 17.74] | +11.77 [-10.89, +34.65] |

## Supplementary Note 4: High-resolution trajectory monotonicity bounds and UDOT conservation models

### Table S6 | NGSIM Peachtree vehicle-length ambiguity: three global scenarios vs provable mixed-assignment bounds

Because the 15-m rear-to-front queue connectivity criterion ($d_{f,i+1} - (d_{f,i} + L_i) \le 15$ m) and rear-bumper position $d_{r,i} = d_{f,i} + L_i$ are monotone non-decreasing in every vehicle length $L_i$, every admissible mixed assignment $v \in [v_{\min}, v_{\max}]^{542}$ satisfies $q_{\mathrm{tail}}(v_{\min}, t) \le q_{\mathrm{tail}}(v, t) \le q_{\mathrm{tail}}(v_{\max}, t)$ at every 0.1-s frame $t$. Thus post-green growth $\Delta(v)$ is enclosed inside $[q_{\mathrm{post}}(v_{\min}) - q_{\mathrm{pre}}(v_{\max}),\; q_{\mathrm{post}}(v_{\max}) - q_{\mathrm{pre}}(v_{\min})]$. One cycle (`1245-0100|sec3|SB|ln1|g3361`) lies on the admission boundary between $v_{\min}$ ($n=147$) and $v_{\max}$ ($n=148$).

| Scenario / bound type | Universe ($n$) | $\ge 5$ m | $\ge 10$ m | Max growth (m) |
|---|---:|---:|---:|---:|
| Global minimum length | 147 | 26 | 16 | 44.72 |
| Global tie-break length | 148 | 27 | 18 | 44.72 |
| Global maximum length | 148 | 27 | 18 | 43.86 |
| **Provable mixed-assignment bound (common)** | **147** | **$[26, 26]$** | **$[16, 17]$** | **$\le$ 44.72** |
| **Provable mixed-assignment bound (union)** | **148** | **$[26, 27]$** | **$[16, 18]$** | **$\le$ 44.72** |

**Lankershim three-endpoint separation ($n = 246$):** 20/246 already crossed upstream pre-red, 16/246 crossed post-resumption, and 0/246 recorded a strict post-resumption first crossing. **Peachtree Intersection 5 NB (`1245–0100`):** 100 red-phase moving frames correspond to 25 distinct vehicles (of 84 moving; median 8.9 s to nearest phase change).

**UDOT Signal 7181 matched-inflow model mapping note:** All five conservation models (4-h constant cycle average, 108-s rolling cycle average, point-queue, Newell LTM, Godunov CTM) received the identical cell-transmission-admitted inflow (3.864% shared cap on May 21–31; 0.0 veh extra discrepancy; mass error $\le 3.67 \times 10^{-10}$). Importantly, each model maps its native state variable to a 10-s terminal stop-zone occupancy proxy using its own representation (uniform link density for cycle averages, capped stop-bar queue ratio for point-queue, cumulative boundary excess for Newell LTM, and terminal cell density $\Delta x_{\mathrm{eff}} = 28.96/29.72$ m for Godunov CTM); RMSE differences therefore reflect both dynamics and native state-to-occupancy mappings.

## Supplementary Note 5: Unified physical endpoint, point-loop sensing, trigger-conditional net benefit and live two-sided Mondrian shifts

### Table S7 | Unified physical rear-of-queue endpoint and 4 sensing-tier test AUROCs (720 baseline runs, $n=80$ test/city)

Every corridor is measured by the **identical** physical contact operator on the first upstream critical-block edge (rear bumper $\le 25$ m at speed $\le 1.5$ m s$^{-1}$). Sensing tiers compare 16 realistic 6-m inductive-loop features (`point_loop`, without or with dispatcher blocked-lane count) against 20 full-link features.

| City (critical block) | Endpoint | Test prev. | 6-m loops only | Loops + lanes | Full-link only | Full-link + lanes |
|---|---|---:|---:|---:|---:|---:|
| SLC (402.0 m) | Contact ≤25 m (1 s) | 72.5% | 0.6442 | 0.6638 | 0.7022 | 0.7163 |
| SLC (402.0 m) | Sustained ≤25 m (5 s) | 36.2% | 0.7458 | 0.8107 | 0.8310 | 0.8438 |
| SLC (402.0 m) | Entry 25-m occ ≥50% | 16.2% | 0.7669 | 0.8266 | 0.8381 | 0.8427 |
| BCN-1875 (151.2 m) | Contact ≤25 m (1 s) | 98.8% | 0.5823 | 0.6329 | 0.4684 | 0.6709 |
| BCN-1875 (151.2 m) | Sustained ≤25 m (5 s) | 98.8% | 0.5823 | 0.6329 | 0.4684 | 0.6709 |
| BCN-1875 (151.2 m) | Entry 25-m occ ≥50% | 92.5% | 0.6486 | 0.6937 | 0.5653 | 0.6306 |
| Paris (201.9 m) | Contact ≤25 m (1 s) | 100.0% | deg. | deg. | deg. | deg. |
| Paris (201.9 m) | Sustained ≤25 m (5 s) | 100.0% | deg. | deg. | deg. | deg. |
| Paris (201.9 m) | Entry 25-m occ ≥50% | 2.5% | deg. | deg. | deg. | deg. |

Alignment with $\rho_{\mathrm{crit}} \ge 0.65$: Barcelona 99.58% (`225 TP, 1 FP, 0 FN, 14 TN`, Spearman $r = 0.466, P = 2.5 \times 10^{-14}$), Salt Lake City 49.58% (`49 TP, 0 FP, 121 FN, 70 TN`, Spearman $r = 0.686, P = 9.3 \times 10^{-35}$ — showing transient 1-s rear-bumper contact precedes full-block saturation), Paris 0.42% (`1 TP, 239 FN`, Spearman $r = 0.112, P = 0.083$; 100% of runs record a vehicle stopped $\le 25$ m during red phases).

### Table S8 | Trigger-conditional net benefit decomposition $B_A = p_A G_A - (1 - p_A) C_A$ on Salt Lake City (N=200 single blockages)

| Cell | Trigger | Act rate | $p_A$ | $G_A$ | $C_A$ | $B_A$ (/act) | $B_{\mathrm{naive}}$ | Gap | $\Delta$Delay/event [95% CI] |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 0% Dir. soft | Always_Meter | 100.0% | 30.0% | +82.02 | +12.82 | +15.64 | +15.64 | +0.00 | -15.64 [-36.63, +4.70] |
| 0% Dir. soft | NoAbstain_AllNonZero | 36.5% | 71.2% | +46.50 | +25.08 | +25.91 | +54.74 | -28.83 | -9.46 [-24.63, +5.46] |
| 0% Dir. soft | Static_Mondrian_1 | 24.0% | 70.8% | +59.47 | +2.62 | +41.36 | +54.36 | -13.00 | -9.93 [-21.93, +1.42] |
| 0% Dir. soft | PriorCal_Prob_p_gt_q90 | 24.0% | 70.8% | +59.47 | +2.62 | +41.36 | +54.36 | -13.00 | -9.93 [-21.93, +1.42] |
| 0% Dir. soft | Delayed_ACI_Ref_1 | 21.5% | 74.4% | +78.17 | +2.29 | +57.59 | +57.76 | -0.17 | -12.38 [-23.72, -2.41] |
| 0% Dir. soft | ActionCensored_ACI_1 | 33.5% | 68.7% | +39.27 | +25.83 | +18.86 | +52.30 | -33.43 | -6.32 [-20.98, +8.14] |
| 0% Dir. soft | PostHoc_EqualRate_Prob | 21.5% | 72.1% | +79.25 | +3.02 | +56.29 | +55.55 | +0.74 | -12.10 [-23.43, -2.12] |
| 0% Dir. soft | Label_Oracle | 30.0% | 100.0% | +82.02 | — | +82.02 | +82.02 | +0.00 | -24.61 [-43.94, -6.79] |
| 0% Fixed hold | Always_Meter | 100.0% | 30.0% | +14.01 | +20.02 | -9.81 | -9.81 | +0.00 | +9.81 [-8.09, +27.91] |
| 0% Fixed hold | NoAbstain_AllNonZero | 36.5% | 71.2% | -24.20 | +67.60 | -36.69 | +4.22 | -40.91 | +13.39 [+0.03, +28.13] |
| 0% Fixed hold | Static_Mondrian_1 | 24.0% | 70.8% | -33.96 | +43.58 | -36.77 | +4.09 | -40.86 | +8.82 [-1.31, +20.22] |
| 0% Fixed hold | PriorCal_Prob_p_gt_q90 | 24.0% | 70.8% | -33.96 | +43.58 | -36.77 | +4.09 | -40.86 | +8.82 [-1.31, +20.22] |
| 0% Fixed hold | Delayed_ACI_Ref_1 | 21.5% | 74.4% | -21.08 | +54.16 | -29.54 | +5.31 | -34.85 | +6.35 [-2.81, +16.44] |
| 0% Fixed hold | ActionCensored_ACI_1 | 33.5% | 68.7% | -42.56 | +52.96 | -45.82 | +3.35 | -49.17 | +15.35 [+2.95, +29.06] |
| 0% Fixed hold | PostHoc_EqualRate_Prob | 21.5% | 72.1% | -23.07 | +51.21 | -30.92 | +4.52 | -35.44 | +6.65 [-2.48, +16.75] |
| 0% Fixed hold | Label_Oracle | 30.0% | 100.0% | +14.01 | — | +14.01 | +14.01 | +0.00 | -4.20 [-19.40, +10.64] |
| 20% Dir. soft | Always_Meter | 100.0% | 30.0% | +129.89 | -0.24 | +39.14 | +39.14 | +0.00 | -39.14 [-60.33, -18.49] |
| 20% Dir. soft | NoAbstain_AllNonZero | 36.5% | 71.2% | +93.06 | +23.21 | +59.61 | +92.60 | -32.98 | -21.76 [-37.26, -7.05] |
| 20% Dir. soft | Static_Mondrian_1 | 24.0% | 70.8% | +92.35 | +28.41 | +57.13 | +92.08 | -34.95 | -13.71 [-25.45, -3.70] |
| 20% Dir. soft | PriorCal_Prob_p_gt_q90 | 24.0% | 70.8% | +92.35 | +28.41 | +57.13 | +92.08 | -34.95 | -13.71 [-25.45, -3.70] |
| 20% Dir. soft | Delayed_ACI_Ref_1 | 21.5% | 74.4% | +102.50 | +35.96 | +67.08 | +96.73 | -29.65 | -14.42 [-25.95, -4.52] |
| 20% Dir. soft | ActionCensored_ACI_1 | 33.5% | 68.7% | +103.96 | +42.51 | +58.05 | +89.26 | -31.21 | -19.45 [-33.90, -5.69] |
| 20% Dir. soft | PostHoc_EqualRate_Prob | 21.5% | 72.1% | +104.16 | +33.05 | +65.87 | +93.71 | -27.85 | -14.16 [-25.70, -4.23] |
| 20% Dir. soft | Label_Oracle | 30.0% | 100.0% | +129.89 | — | +129.89 | +129.89 | +0.00 | -38.97 [-56.86, -22.54] |
| 20% Fixed hold | Always_Meter | 100.0% | 30.0% | +66.25 | +12.80 | +10.92 | +10.92 | +0.00 | -10.92 [-30.57, +8.27] |
| 20% Fixed hold | NoAbstain_AllNonZero | 36.5% | 71.2% | +35.98 | +20.27 | +19.80 | +43.51 | -23.72 | -7.23 [-21.16, +6.44] |
| 20% Fixed hold | Static_Mondrian_1 | 24.0% | 70.8% | +50.93 | +4.79 | +34.68 | +43.20 | -8.52 | -8.32 [-18.25, +0.94] |
| 20% Fixed hold | PriorCal_Prob_p_gt_q90 | 24.0% | 70.8% | +50.93 | +4.79 | +34.68 | +43.20 | -8.52 | -8.32 [-18.25, +0.94] |
| 20% Fixed hold | Delayed_ACI_Ref_1 | 21.5% | 74.4% | +58.42 | +4.81 | +42.24 | +46.03 | -3.79 | -9.08 [-18.88, +0.07] |
| 20% Fixed hold | ActionCensored_ACI_1 | 33.5% | 68.7% | +41.06 | +25.83 | +20.09 | +41.48 | -21.38 | -6.73 [-19.28, +5.53] |
| 20% Fixed hold | PostHoc_EqualRate_Prob | 21.5% | 72.1% | +58.92 | +5.79 | +40.86 | +44.19 | -3.33 | -8.79 [-18.59, +0.41] |
| 20% Fixed hold | Label_Oracle | 30.0% | 100.0% | +66.25 | — | +66.25 | +66.25 | +0.00 | -19.88 [-35.37, -4.97] |

### Table S9 | Simultaneous max-$|t|$ studentized 95% CIs and Holm–Bonferroni Wilcoxon $P$-values for Salt Lake City movement classes (N=200)

| Cell & trigger ($c_{0.95}$) | Class | $\Delta$Delay (veh-h) | Marginal 95% CI | Simultaneous 95% CI | $P_{\mathrm{raw}}$ | $P_{\mathrm{Holm}}$ |
|---|---|---:|---|---|---:|---:|
| 0% Dir. ACI {1} (2.28) | crit_cross | -0.653 | [-1.698, +0.310] | [-1.831, +0.525] | 0.02827 | 0.07697 |
| 0% Dir. ACI {1} (2.28) | downstream_cross | -0.415 | [-1.243, +0.387] | [-1.368, +0.537] | 0.04892 | 0.07697 |
| 0% Dir. ACI {1} (2.28) | main_affected | -3.963 | [-8.148, -0.029] | [-8.694, +0.767] | 0.02566 | 0.07697 |
| 0% Dir. ACI {1} (2.28) | main_opposing | -4.453 | [-7.746, -1.470] | [-8.095, -0.812] | 0.005784 | 0.02313 |
| 0% Dir. ACI {1} (2.28) | upstream_cross | -2.897 | [-5.028, -1.040] | [-5.222, -0.571] | 2.83e-06 | 1.415e-05 |
| 20% Dir. Always (2.36) | bypass_diverted | -0.019 | [-0.338, +0.284] | [-0.396, +0.358] | 6e-07 | 2.98e-06 |
| 20% Dir. Always (2.36) | crit_cross | -3.406 | [-5.665, -1.312] | [-6.016, -0.795] | 0.003947 | 0.01184 |
| 20% Dir. Always (2.36) | downstream_cross | -2.871 | [-4.592, -1.288] | [-4.878, -0.864] | 0.2034 | 0.2034 |
| 20% Dir. Always (2.36) | main_affected | -14.785 | [-22.960, -7.009] | [-24.444, -5.127] | 0.05576 | 0.1115 |
| 20% Dir. Always (2.36) | main_opposing | -10.573 | [-16.355, -5.081] | [-17.398, -3.747] | 0.0008171 | 0.003269 |
| 20% Dir. Always (2.36) | upstream_cross | -7.484 | [-10.950, -4.186] | [-11.535, -3.433] | 0 | 0 |

### Table S10 | Static counterfactual replay holdout-probing frontier on Salt Lake City (1,000 Monte Carlo seeds; 5–95th MC band)

Note: Brackets denote **5th–95th percentile Monte Carlo trajectory variation** over randomized probe draws on the *fixed* 200 test blockages, not population 95% confidence intervals. Alert rate $\mathrm{frac}(\{1\})$ differs from actual actuation rate $(1-q)\cdot\mathrm{frac}(\{1\})$ because probed alerts remain un-metered.

| Weighting | Probe $q$ | Alert $\{1\}$ % | Actual act % | Neg. cov. % [5–95th MC] | Surge pos. cov. % | 0% Dir. $\Delta$veh-h | 20% Dir. $\Delta$veh-h |
|---|---:|---:|---:|---|---:|---:|---:|
| Unweighted (w=1) | 0% | 33.5% | 33.5% | 81.4% [81.4, 81.4] | 90.0% | -6.32 | -19.45 |
| Unweighted (w=1) | 5% | 32.8% | 31.2% | 81.9% [81.4, 82.9] | 90.0% | -6.64 | -18.38 |
| Unweighted (w=1) | 10% | 32.3% | 29.1% | 82.4% [81.4, 83.6] | 90.0% | -6.67 | -17.31 |
| Unweighted (w=1) | 15% | 31.8% | 27.1% | 82.8% [81.4, 84.3] | 90.0% | -6.58 | -16.09 |
| Unweighted (w=1) | 20% | 31.5% | 25.2% | 83.3% [82.1, 85.0] | 90.0% | -6.38 | -15.05 |
| Unweighted (w=1) | 30% | 30.9% | 21.6% | 84.4% [82.9, 86.4] | 90.0% | -5.95 | -12.98 |
| Unweighted (w=1) | 50% | 29.1% | 14.5% | 86.7% [84.3, 89.3] | 90.0% | -5.00 | -8.94 |
| Unweighted (w=1) | 100% | 21.5% | 0.0% | 92.1% [92.1, 92.1] | 90.0% | +0.00 | +0.00 |
| HT-IPW (w=1/q) | 0% | 33.5% | 33.5% | 81.4% [81.4, 81.4] | 90.0% | -6.32 | -19.45 |
| HT-IPW (w=1/q) | 5% | 25.8% | 24.6% | 85.9% [81.4, 92.2] | 87.9% | -6.09 | -15.09 |
| HT-IPW (w=1/q) | 10% | 21.9% | 19.7% | 88.8% [81.4, 95.0] | 88.6% | -5.94 | -12.41 |
| HT-IPW (w=1/q) | 15% | 22.2% | 18.8% | 90.0% [82.1, 95.7] | 88.2% | -7.41 | -13.51 |
| HT-IPW (w=1/q) | 20% | 21.8% | 17.5% | 90.1% [84.3, 95.0] | 88.5% | -6.06 | -10.80 |
| HT-IPW (w=1/q) | 30% | 22.2% | 15.5% | 90.8% [85.7, 94.3] | 88.7% | -6.81 | -11.10 |
| HT-IPW (w=1/q) | 50% | 22.0% | 11.0% | 91.2% [87.9, 93.6] | 89.1% | -5.18 | -7.58 |
| HT-IPW (w=1/q) | 100% | 21.5% | 0.0% | 92.1% [92.1, 92.1] | 90.0% | +0.00 | +0.00 |

### Table S11 | Barcelona official-IMD-derived heterogeneous blockages (N=100) stratified by blocked-lane count (0% and 20% bypass)

| Bypass | Lanes ($n$) | Base (veh-h) | No-hold % [CI] | Fixed hold % [CI] | Soft hold % [CI] | Grégoire exact % [CI] |
|---|---|---:|---|---|---|---|
| 0% | 2L of 4 (18) | 160.28 | +12.99% [+6.46, +19.59] | +12.15% [+5.92, +18.80] | -10.24% [-12.39, -7.64] | +1.10% [-1.51, +3.97] |
| 0% | 3L of 4 (41) | 182.32 | +7.29% [+2.82, +12.24] | +2.70% [-0.69, +6.55] | -8.75% [-10.62, -6.55] | -1.73% [-3.46, +0.06] |
| 0% | 4L of 4 (41) | 199.49 | +11.05% [+6.06, +16.10] | +5.45% [+0.82, +10.31] | -2.88% [-7.17, +1.94] | +0.53% [-1.40, +2.37] |
| 20% | 2L of 4 (18) | 153.85 | +8.98% [+2.67, +15.56] | +10.23% [+3.81, +17.04] | -5.30% [-7.64, -2.57] | +1.07% [-0.78, +3.08] |
| 20% | 3L of 4 (41) | 172.03 | +5.40% [+0.86, +10.44] | +3.09% [-0.35, +7.00] | -4.54% [-6.80, -1.92] | +0.04% [-1.87, +2.03] |
| 20% | 4L of 4 (41) | 187.90 | +11.36% [+6.38, +16.59] | +5.98% [+1.28, +11.05] | -0.59% [-4.12, +3.79] | +0.52% [-1.11, +2.18] |

### Table S12 | New live continuous two-sided full Mondrian ACI & in-the-loop 15% IPW probing trajectories (1,152 shifts, 5,760 overlapping blockages)

Each stratum executes 6 independent, un-sliced chronological trajectories $\times$ 8 sequential 110-min (6,600-s) shifts (4 nominal + 4 $+15\%$ demand surge) $\times$ 5 overlapping blockages/shift (mean onset gap 900 s $<$ 1,200-s label horizon). Two-sided Mondrian levels $(\alpha_0, \alpha_1) \in [0.001, 0.999]$ ($\gamma=0.04$) act **strictly iff** $\hat{C}_i = \{1\}$ (never on $\emptyset$). Safety totals: 0 teleports, 0 collisions, 0 safety violations, 0 demand mismatches.

| Stratum (endpoint, prev.) | Arm | Alert $\{1\}$ % | Actual act % (probed) | Marg. / Pos. / Neg. cov. % | Empty % | Shift $\Delta$veh-h [95% CI] | Shift % | Traj wins (/6) |
|---|---|---:|---:|---|---:|---|---:|---:|
| SLC 0% (contact ≤25 m, 82.9%) | Always meter | 5.0% | 100.0% (0) | 72.9 / 67.3 / 100.0 | 0.0% | -740.13 [-1181.04, -318.97] | -43.83% | 5/6 |
| SLC 0% (contact ≤25 m, 82.9%) | Prior-cal. prob. | 7.5% | 7.5% (0) | 72.1 / 66.8 / 97.6 | 0.0% | -70.31 [-141.99, -14.26] | -4.16% | 5/6 |
| SLC 0% (contact ≤25 m, 82.9%) | 2-sided ACI (cens.) | 11.2% | 11.2% (0) | 74.6 / 70.3 / 95.1 | 0.0% | -44.51 [-265.29, +189.61] | -2.64% | 4/6 |
| SLC 0% (contact ≤25 m, 82.9%) | 2-sided ACI + IPW 15% | 11.2% | 9.2% (5) | 74.2 / 69.3 / 97.6 | 0.0% | -21.50 [-238.12, +212.60] | -1.27% | 3/6 |
| SLC 0% (contact ≤25 m, 82.9%) | Label oracle | 5.8% | 82.9% (0) | 71.2 / 66.3 / 95.1 | 0.0% | -702.66 [-1151.31, -257.81] | -41.62% | 5/6 |
| SLC 20% (contact ≤25 m, 74.6%) | Always meter | 13.3% | 100.0% (0) | 79.6 / 74.3 / 95.1 | 0.0% | -605.16 [-1182.82, -37.72] | -31.23% | 6/6 |
| SLC 20% (contact ≤25 m, 74.6%) | Prior-cal. prob. | 12.5% | 12.5% (0) | 75.4 / 67.6 / 98.4 | 0.0% | -226.67 [-494.46, -19.81] | -11.70% | 5/6 |
| SLC 20% (contact ≤25 m, 74.6%) | 2-sided ACI (cens.) | 17.1% | 17.1% (0) | 77.5 / 71.0 / 96.7 | 0.0% | -158.80 [-461.58, +118.51] | -8.19% | 5/6 |
| SLC 20% (contact ≤25 m, 74.6%) | 2-sided ACI + IPW 15% | 17.5% | 15.4% (5) | 77.1 / 70.4 / 96.7 | 0.0% | -143.72 [-445.76, +131.41] | -7.42% | 4/6 |
| SLC 20% (contact ≤25 m, 74.6%) | Label oracle | 13.3% | 74.6% (0) | 80.8 / 74.9 / 98.4 | 0.0% | -536.55 [-1090.17, +8.91] | -27.69% | 6/6 |
| BCN-1875 0% (contact ≤25 m, 100.0%) | Always meter | 87.5% | 100.0% (0) | 95.4 / 95.4 / NA | 0.0% | -153.50 [-173.18, -132.17] | -18.79% | 6/6 |
| BCN-1875 0% (contact ≤25 m, 100.0%) | Prior-cal. prob. | 88.3% | 88.3% (0) | 97.1 / 97.1 / NA | 0.0% | -146.75 [-167.24, -125.01] | -17.96% | 6/6 |
| BCN-1875 0% (contact ≤25 m, 100.0%) | 2-sided ACI (cens.) | 88.3% | 88.3% (0) | 97.1 / 97.1 / NA | 0.0% | -146.75 [-167.24, -125.01] | -17.96% | 6/6 |
| BCN-1875 0% (contact ≤25 m, 100.0%) | 2-sided ACI + IPW 15% | 88.8% | 77.5% (27) | 97.5 / 97.5 / NA | 0.0% | -133.64 [-155.05, -111.69] | -16.35% | 6/6 |
| BCN-1875 0% (contact ≤25 m, 100.0%) | Label oracle | 87.5% | 100.0% (0) | 95.4 / 95.4 / NA | 0.0% | -153.50 [-173.18, -132.17] | -18.79% | 6/6 |
| Paris 0% ($\rho_{\mathrm{crit}} \ge 0.45$, 82.5%) | Always meter | 79.6% | 100.0% (0) | 85.8 / 95.5 / 40.5 | 0.0% | +22.92 [-10.38, +57.55] | +2.30% | 1/6 |
| Paris 0% ($\rho_{\mathrm{crit}} \ge 0.45$, 82.5%) | Prior-cal. prob. | 76.7% | 76.7% (0) | 82.5 / 91.4 / 40.5 | 0.0% | +45.03 [+5.47, +85.47] | +4.52% | 1/6 |
| Paris 0% ($\rho_{\mathrm{crit}} \ge 0.45$, 82.5%) | 2-sided ACI (cens.) | 76.7% | 76.7% (0) | 84.2 / 93.4 / 40.5 | 0.0% | +45.03 [+5.47, +85.47] | +4.52% | 1/6 |
| Paris 0% ($\rho_{\mathrm{crit}} \ge 0.45$, 82.5%) | 2-sided ACI + IPW 15% | 68.8% | 56.2% (30) | 84.2 / 92.9 / 42.9 | 0.0% | +39.37 [+4.95, +76.34] | +3.95% | 1/6 |
| Paris 0% ($\rho_{\mathrm{crit}} \ge 0.45$, 82.5%) | Label oracle | 76.7% | 82.5% (0) | 85.0 / 93.4 / 45.2 | 0.0% | +34.50 [+4.21, +67.31] | +3.46% | 1/6 |

## Supplementary Note 6: Global 40-city OpenStreetMap arterial spacing sensitivity

All 40 city cores ($4.0 \times 4.0$ km) use a local equirectangular $\cos(\mathrm{lat})$ metric approximation, exclude motorway and `*_link` ramp tags, and apply 40–1,500 m length truncation. Raw Liang–Barsky clipping executes **2,398 endpoint clip operations** on **2,393 unique arterial edge segments**. Splitting 25-m spatial clusters yields **911 additional disconnected components** under our 40-m full-graph shortest-path adaptation versus **5,941 additional disconnected components** under Boeing's (2025) exact cluster-induced subgraph weakly connected components (WCC) rule; neither count directly certifies physical grade-separated overpasses. Directed straight-through signal chaining ($L_{\mathrm{sig,thru}}$, continuing across unsignalized T/cross junctions with deflection $\le 45^\circ$) covers **40/40 cities** (**11,758 blocks**, city median **164.8 m**, pooled median **137.0 m**; counts `<140 / 140–260 / ≥260 m`: **12 / 23 / 5**).

### Table S13 | Complete 40-city quad-scale spacing and consolidation audit

| City | Region | $L_{\mathrm{all}}$ (m) | $L_{\mathrm{sig}}$ (m) | $L_{\mathrm{sig,thru}}$ (m, $n$) | $L_{\mathrm{major}}$ (m) | Path-40 splits | Induced WCC | Clipped segs |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Salt Lake City | North America | 219.5 | 220.9 | 237.1 (184) | 473.2 | 3 | 105 | 42 |
| New York | North America | 80.0 | 80.0 | 80.1 (990) | 200.0 | 29 | 170 | 51 |
| Chicago | North America | 124.5 | 126.4 | 130.3 (654) | 137.9 | 22 | 161 | 49 |
| Los Angeles | North America | 176.6 | 201.7 | 201.7 (208) | 458.1 | 1 | 18 | 46 |
| Phoenix | North America | 200.7 | 223.9 | 223.9 (137) | 323.1 | 21 | 32 | 38 |
| Houston | North America | 101.1 | 101.3 | 101.6 (424) | 102.2 | 2 | 126 | 59 |
| Toronto | North America | 180.8 | 190.3 | 190.0 (330) | 293.7 | 2 | 53 | 48 |
| San Francisco | North America | 132.7 | 136.7 | 138.5 (611) | 192.8 | 34 | 122 | 73 |
| Atlanta | North America | 156.1 | 166.4 | 172.3 (175) | 190.1 | 4 | 14 | 34 |
| Boston | North America | 126.9 | 135.1 | 144.8 (590) | 154.5 | 20 | 467 | 81 |
| Paris | Europe | 107.2 | 110.8 | 114.3 (362) | 181.9 | 17 | 154 | 62 |
| Barcelona | Europe | 108.2 | 129.4 | 129.3 (522) | 185.6 | 28 | 233 | 57 |
| London | Europe | 95.1 | 96.8 | 99.6 (490) | 145.5 | 31 | 594 | 53 |
| Berlin | Europe | 149.7 | 144.4 | 168.0 (238) | 269.7 | 20 | 223 | 47 |
| Madrid | Europe | 126.8 | 121.3 | 116.1 (346) | 273.1 | 60 | 223 | 57 |
| Rome | Europe | 128.2 | 156.8 | 173.5 (106) | 152.7 | 14 | 113 | 70 |
| Amsterdam | Europe | 143.0 | 218.0 | 238.7 (111) | 168.4 | 8 | 106 | 56 |
| Milan | Europe | 140.9 | 138.4 | 163.0 (179) | 181.5 | 24 | 165 | 51 |
| Munich | Europe | 179.9 | 194.3 | 207.2 (237) | 312.6 | 11 | 182 | 46 |
| Vienna | Europe | 130.9 | 144.2 | 151.0 (325) | 169.9 | 15 | 229 | 70 |
| Tokyo | Asia | 127.9 | 135.7 | 148.8 (541) | 225.8 | 65 | 237 | 118 |
| Seoul | Asia | 452.7 | 591.0 | 720.1 (15) | 595.4 | 2 | 17 | 61 |
| Beijing | Asia | 262.9 | 380.6 | 362.2 (42) | 339.7 | 8 | 24 | 68 |
| Shanghai | Asia | 190.5 | 189.5 | 209.4 (226) | 311.5 | 29 | 41 | 89 |
| Singapore | Asia | 195.1 | 215.8 | 246.8 (227) | 228.5 | 10 | 18 | 67 |
| Hong Kong | Asia | 129.3 | 133.1 | 177.9 (115) | 170.9 | 17 | 131 | 44 |
| Taipei | Asia | 162.4 | 169.1 | 169.7 (396) | 401.5 | 63 | 188 | 95 |
| Osaka | Asia | 110.9 | 122.2 | 125.9 (537) | 372.2 | 57 | 126 | 98 |
| Bangkok | Asia | 321.8 | 444.5 | 740.6 (28) | 324.4 | 14 | 28 | 60 |
| Shenzhen | Asia | 213.4 | 228.4 | 260.1 (134) | 461.7 | 14 | 115 | 77 |
| Mexico City | Latin America | 153.5 | 149.9 | 156.8 (315) | 281.0 | 57 | 128 | 79 |
| Buenos Aires | Latin America | 124.3 | 127.6 | 128.4 (439) | 177.0 | 18 | 57 | 45 |
| São Paulo | Latin America | 137.1 | 143.6 | 143.9 (330) | 332.5 | 64 | 108 | 81 |
| Bogotá | Latin America | 149.6 | 147.4 | 166.7 (252) | 446.6 | 24 | 203 | 60 |
| Cairo | Africa | 184.3 | 179.9 | 208.3 (25) | 277.3 | 6 | 36 | 65 |
| Nairobi | Africa | 236.4 | NA | 66.1 (5) | 279.9 | 1 | 69 | 47 |
| Johannesburg | Africa | 265.0 | 261.9 | 261.9 (72) | 1022.2 | 21 | 24 | 18 |
| Melbourne | Oceania | 113.0 | 130.0 | 155.4 (386) | 198.0 | 52 | 423 | 71 |
| Sydney | Oceania | 120.7 | 125.1 | 133.7 (248) | 187.7 | 13 | 222 | 30 |
| Auckland | Oceania | 137.5 | 141.0 | 161.7 (206) | 211.2 | 10 | 256 | 30 |

## Supplementary Note 7: Earlier one-sided 40-shift audit and demoted exogenous-alert stress test

1. **Prior 40-shift Salt Lake City continuous audit (720 runs, 0 collisions):** Uses a **one-sided negative-exclusion update** ($\alpha_{0,\mathrm{live}} \in [0.005, 0.50]$, $\gamma = 0.02$, updated on matured un-metered $Y=0$ events only; 3 non-overlapping blockages per 90-min shift). Under 0%-bypass directional soft hold, live triggering saved **$-164.54$ veh-h/shift** (95% CI $[-334.60, -30.52]$, $-18.4\%$; nominal $-161.3$, surge $-167.8$) vs Always-Meter $-107.49$ ($[-366.29, +157.06]$). At 20% bypass, live triggering saved **$-134.67$ veh-h/shift** ($[-309.29, -6.99]$, $-14.5\%$) vs Always-Meter $-236.94$ ($[-531.97, +54.45]$). Replaced in the main conclusions by the exact two-sided full Mondrian overlapping-feedback shifts in Table S12.
2. **Demoted exogenous-alert stress test (1,000 runs, 100 paired 90-min shifts $\times$ 5 triggers $\times$ 2 bypass levels):** Samples exogenous confusion labels from the California archive without same-clock local feature prediction. Corrected per-shift (not per-alert) units: 20%-bypass fixed hold $-11.38$ veh-h/shift (95% CI $[-67.62, +43.51]$; $-3.79$ veh-h/alert) versus 0%-bypass $+42.46$ ($[+2.39, +111.16]$). Retained solely as an auxiliary sensitivity boundary.

## Supplementary Note 8: Exact key-uniqueness audit, safety ledger and provenance receipts

Every archived result set was re-loaded under a strict duplicate-rejecting key check (zero silent dictionary overwrites):

| Suite | Expected runs | Raw read | Unique keys | Duplicates | Teleports | Collisions | Safety viol. |
|---|---:|---:|---:|---:|---:|---:|---:|
| Prior pressure & PPV* suite | 1,600 | 1,600 | 1,600 | 0 | 0 | 6 | 0 |
| SLC same-clock baseline + replay | 3,100 | 3,100 | 3,100 | 0 | 0 | 4 | 0 |
| SLC prior 40-shift one-sided suite | 720 | 720 | 720 | 0 | 0 | 0 | 0 |
| Paris same-clock transfer | 1,400 | 1,400 | 1,400 | 0 | 0 | 0 | 0 |
| BCN-1875 same-clock transfer | 1,400 | 1,400 | 1,400 | 0 | 0 | 0 | 0 |
| BCN-1875 fixed 360-s (t_0+30 s) | 320 | 320 | 320 | 0 | 0 | 0 | 0 |
| **New BCN single-factor $2\times 2$** | **800** | **800** | **800** | **0** | **0** | **0** | **0** |
| **New 3-city unified phys. & loops** | **720** | **720** | **720** | **0** | **0** | **0** | **0** |
| **New live 2-sided Mondrian shifts** | **1,152** | **1,152** | **1,152** | **0** | **0** | **0** | **0** |

**Total primary verified SUMO simulations:** **11,212** (8,540 prior + 2,672 new) plus 1,000 demoted auxiliary stress-test runs; total microscopic collision warnings across all 11,212 primary runs = **10** (6 in the 1,600-run single-incident suite + 4 in the 2,600-run SLC counterfactual suite; **0** across all 720 prior shifts, all 3,120 Paris/BCN runs, and all 2,672 new runs). **Static IPW replay file receipt:** `2fb3f166241f00d2...` (86,856 bytes, UTC `2026-12-06T01:46:25.938869+00:00`, executed directly on the compute host in 18.59 s after correcting a model-key lookup).

**Exploratory Barcelona p70 threshold disclosure:** On the official-IMD-derived Barcelona 1,874.9 veh h$^{-1}$ catalog, 95% of test episodes crossed $\rho_{\mathrm{crit}} \ge 0.65$; during development, the fixed ladder threshold `0.55` returned an all-positive nominal test slice (undefined AUROC), motivating addition of the training-split 70th-percentile rule ($\rho_{\mathrm{crit}} \ge 0.9737$). That occupancy-quantile endpoint is therefore reported as an **exploratory severe-saturation target**, whereas Table S7 evaluates identical unadjusted physical contact endpoints across all three cities.
