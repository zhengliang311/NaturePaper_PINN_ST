# Supplementary Information: Physical and informational limits on urban traffic disruption wave control

This Supplementary Information provides formal derivations, machine-checked theorem correspondence, exact algorithm pseudocode, and complete empirical and microscopic simulation tables supporting the main article (Supplementary Notes 1–7).

## Supplementary Note 1: Two-front kinematics, secant approximation and Lean 4 proofs

Under a triangular fundamental diagram with free-flow speed $v_f$, backward congestion wave speed $w > 0$, jammed density $k_b$, and capacity flow $q_{\mathrm{cap}} = w(k_b - k_c)$, consider a complete downstream lane blockage ($q_{\mathrm{res}} = 0$) lasting $\Delta = t_c - t_0 > 0$ from initial standing queue $x_0 \ge 0$ strictly below an upstream intersection at distance $L > x_0$. Incoming traffic $(q_{\mathrm{in}}, k_{\mathrm{in}})$ propagates the queue tail upstream at $s = q_{\mathrm{in}}/(k_b - k_{\mathrm{in}}) < w$. Reopening at $t_c$ initiates an upstream-moving release wave at speed $w$. Equating $x_0 + s(t - t_0) = w(t - t_c)$ yields

$$t^* = t_c + \frac{x_0 + s\Delta}{w - s}, \qquad x^* = \frac{w(x_0 + s\Delta)}{w - s}.$$

Defining clearance-time reach $\Phi = (x_0 + s\Delta)/L$ and shadow index $\Psi = \Phi + s/w$, arrival occurs strictly after reopening ($t_{\mathrm{reach}} = t_0 + (L - x_0)/s > t_c$) if and only if $\Phi < 1$, and contact persists for positive duration $\tau_{\mathrm{obs}} = t_{\mathrm{clear}} - t_{\mathrm{reach}} = \Delta + L/w - (L - x_0)/s = (L/s)(\Psi - 1) > 0$ if and only if $\Psi > 1$ (equality $\Psi = 1$ gives zero-duration grazing at $x^* = L$).

Across an intervening traffic signal with effective green ratio $\gamma \in (0, 1)$, an average-service-state secant slope satisfies $\bar{w}_{\mathrm{sec}} = \gamma w / [1 + (1 - \gamma)w/v_f] < \gamma w$. When arrival flow scales with $\gamma$ (demand-coupled saturation), the ratio $s/\bar{w}_{\mathrm{sec}}$ is not necessarily monotone in capacity parameters (verified by an explicit rational counterexample in Theorem 7 below).

### Complete 19-theorem Lean 4 correspondence table

All 19 theorems in `formal_proofs/CascadeWaveTheorems.lean` compile cleanly in Lean 4 with no proof placeholders and no added custom axioms. Their verified scope is strictly finite-dimensional integer/rational algebraic inequalities and conservation identities—not continuum partial differential equation entropy solutions or closed-loop Lyapunov stability.

| # | Lean 4 identifier | Exact mathematical claim proved | Scope boundary |
|---:|---|---|---|
| 1 | `theorem_1a_two_front_exact_meeting` | Scaled meeting identity ($x_0 = 0$): $sw\Delta = w(w\Delta - \Delta(w-s))$ | Exact algebra ($q_{\mathrm{res}}=0$) |
| 2 | `theorem_1b_open_contact_positive_duration` | $s\Delta < L$ and $L(w-s) < sw\Delta \implies \tau_{\mathrm{obs}} > 0$ | Open contact interval |
| 3 | `theorem_1b_grazing_equality_zero_duration` | $L(w-s) = sw\Delta \implies \tau_{\mathrm{obs}} = 0$ | Zero-measure grazing |
| 4 | `theorem_1c_lag_ordering` | Monotone ordering of arrival lag $(L - s\Delta)/s$ in $L, \Delta$ | Scaled integer inequality |
| 5 | `theorem_2a_secant_strictly_below_linear` | $\bar{w}_{\mathrm{sec}} < \gamma w$ for $0 < \gamma < 1$, $v_f, w > 0$ | Avg.-service secant |
| 6 | `theorem_2b_exact_secant_corner_bounds` | Exact rational enclosure $[1.9491, 2.4951]$ m s$^{-1}$ | Box corner bounds |
| 7 | `theorem_2c_green_ratio_non_monotonicity_counterexample` | Counterexample $s/\bar{w}_{\mathrm{sec}}: 9/17 \to 67/1287$ | Demand-scaled $\gamma$ only |
| 8 | `theorem_3_horizon_inversion_monotone` | Lead-time monotonicity: longer lag shrinks action window | Horizon order (not washout) |
| 9 | `theorem_4a_exact_vehicle_conservation` | Discrete cell mass balance $N_{t+1} = N_t + q_{\mathrm{in}} - q_{\mathrm{out}}$ | Single-step balance |
| 10 | `theorem_4b_upstream_storage_phase_boundary` | Upstream storage sufficiency inequality | Algebraic queue cap |
| 11 | `theorem_1d_initial_queue_two_front` | General $x_0 \ge 0$: $x^* = w(x_0+s\Delta)/(w-s)$, $\tau_{\mathrm{obs}} > 0$ | Requires $L > x_0 + s\Delta$ |
| 12 | `theorem_4c_normalized_gregoire_pressure_bounds` | Normalized Grégoire pressure bounded in $[0, 1]$ | Rational inequality |
| 13 | `theorem_4c_normalized_gregoire_pressure_endpoints` | Exact endpoints $\tilde{\psi}(0)=0$ and $\tilde{\psi}(1)=1$ | Boundary identities |
| 14 | `theorem_4c_normalized_gregoire_pressure_monotone` | Strict monotonicity of normalized pressure in $\rho$ | Integer cross-product |
| 15 | `theorem_4d_common_od_finite_horizon_conservation` | In-horizon travel time equals integrated occupancy | Discrete horizon $H$ |
| 16 | `theorem_5a_auroc_rank_swap_extremality` | Pairwise rank-swap inequality for prefix/suffix extrema | Ties allowed; not unique |
| 17 | `theorem_5b_gregoire2015_eq5_full_capacity_saturation` | Grégoire (2015) Eq. (5) saturation at $\rho = 1$ | Point evaluation |
| 18 | `theorem_5c_movement_continuous_green_bound` | Inductive cap keeping continuous green $g \le g_{\max}$ | Scalar counter invariant |
| 19 | `theorem_5d_matched_policy_breakeven_ppv` | $p G_{\mathrm{TP}} - (1-p)C_{\mathrm{FP}} > 0 \iff p > C_{\mathrm{FP}}/(G_{\mathrm{TP}}+C_{\mathrm{FP}})$ | Matched $(G_{\mathrm{TP}}, C_{\mathrm{FP}})>0$ |

## Supplementary Note 2: California prospective replay, sharp AUROC and delayed ACI

Across five California freeway months (May and October 2023; May, October, and November 2024; 72,348 issue-eligible alerts at $t_0 + 10$ min; 99.69% observable; 67,249 matched 1:1 pairs; 150 long-incident false negatives rescued via equal-length observation windows), stopping-time label maturation marks an alert positive ($Y = 1$) at the first verified upstream congestion crossing and negative ($Y = 0$) once post-clearance coverage reaches at least 75% valid 5-min bins without a crossing. In the chronologically held-out November 2024 evaluation month (reused across prior modeling iterations), $n = 13,969$ alerts are issued: 13,940 mature (4 positives rescued) and $M = 29$ (0.21%) remain censored.

### Exact $O((N+M)\log(N+M))$ sharp missing-label AUROC bounds (November 2024)

By pairwise rank-swap extremality (`theorem_5a`), assigning $k \in \{0, \dots, M\}$ censored events to positive minimizes AUROC on the $k$ lowest-scored censored events and maximizes AUROC on the $k$ highest-scored censored events (up to score ties). These bounds measure missing-label sensitivity for each fixed feature–learner pipeline rather than a Bayes-optimal ceiling.

| Feature tier (10-min issue time) | Point AUROC | Sharp min | $k_{\min}$ | Sharp max | $k_{\max}$ | ECE |
|---|---:|---:|---:|---:|---:|---:|
| Geometry & clock | 0.5954 | 0.5931 | 17 | 0.5988 | 12 | — |
| Pre-incident volume | 0.6143 | 0.6123 | 17 | 0.6166 | 12 | — |
| Live detector only | 0.7484 | 0.7451 | 17 | 0.7495 | 12 | 0.0071 |
| Plus catalog incident type | 0.7583 | 0.7551 | 17 | 0.7595 | 12 | 0.0047 |
| Hindsight duration (ref.) | 0.7842 | — | — | — | — | — |
| Hindsight severity (ref.) | 0.8516 | — | — | — | — | — |

### Algorithm S1: Delayed-feedback Mondrian adaptive conformal inference

```text
Inputs: target alpha (0.10), step size gamma (0.01 CA / 0.02 or 0.05 SUMO),
        frozen calibration nonconformity arrays S_cal[0], S_cal[1],
        boolean action_censored (false = ref. feedback, true = skip {1})
Init: alpha_t[0] <- alpha, alpha_t[1] <- alpha, min-heap H <- empty
For each alert i in non-decreasing order of t_issue[i]:
  1. While H non-empty and H.peek().t_avail <= t_issue[i]:
       (_, y_j, err_j) <- H.pop()
       alpha_t[y_j] <- clip(alpha_t[y_j] + gamma * (alpha - err_j), 0, 1)
  2. Nonconformity scores: s0 <- p_hat[i], s1 <- 1.0 - p_hat[i]
  3. Quantiles: q_y <- Quantile(S_cal[y], 1 - alpha_t[y])
  4. Prediction set: C_i <- { y in {0, 1} : s_y <= q_y }
  5. If alert i matures with label y_i at time t_avail[i]:
       If NOT (action_censored AND C_i == {1}):
         H.push((t_avail[i], y_i, 1[y_i not in C_i]))
```

In California November 2024 (live detector features, $\gamma = 0.01$, $\alpha = 0.10$), 13,924 updates are processed before the final alert timestamp, 16 resolved callbacks remain pending in the min-heap after the final alert (0 past month end), median verification lag is 20 min for positives and 60 min for negatives, and empirical coverage reaches 89.99% marginal / 89.58% positive / 90.03% negative (0.0% empty), with 56.95% `{0, 1}` abstention and 12.38% singleton `{1}` (1,730 issued, 1,727 observable; PPV 26.69%, spanning 33.16% at $\alpha=0.05$ to 20.92% at $\alpha=0.20$).

### Multi-city coarse sensor summaries (Paris 1 h and Austin 15 min)

- **Paris (`opendata.paris.fr`: `comptages-routiers-permanents`, `chantiers-perturbants`; $N = 149$ pairs, 62 day clusters):** overall propagation 38.26% vs 24.16% (1.58-fold, exact two-sided McNemar $P = 0.0025$, day-clustered diff. [+4.79, +23.45] pp); broad 1-h shadow 20.13% vs 18.12% (1.11-fold, $P = 0.74$); **narrow 1-h post-clearance shadow reversal: 9/149 (6.04%) vs 22/149 (14.77%)**, ratio 0.409, $-8.72$ pp, day-clustered 95% CI [$-15.48$, $-1.46$] pp, exact McNemar $P = 0.0192$.
- **Austin (`data.austintexas.gov`: `dx9v-zd7x`, `v7zg-5jg9`, `p53x-x73x`, `6yd9-yz29`):** 187 candidate comparison windows overlapped by raw incident records excluded (comparison windows, not independent incidents), leaving $N = 50$ clean pairs (50/50 single-direction sensor chains, 0 explicit address directions): 18.0% vs 20.0%, exact two-sided McNemar $P = 1.0$ (exact McNemar only; no day bootstrap given sparse counts).

## Supplementary Note 3: Exact movement-level pressure baselines and matched break-even PPV

### Algorithm S2: Exact signed movement-level Max-Pressure (Varaiya 2013, Eq. 21)

```text
For each controlled junction and decision step (min-green & max-green <= g_max):
  For each permitted turning movement (l, m) with turning ratios r(m, p):
    w(l, m) <- x(l, m) - sum_p r(m, p) * x(m, p)   # SIGNED, no max(0, .) clip
    c_eff(l, m) <- 0 if (inc_aware AND link m blocked) else c(l, m)
  For each eligible phase S: P(S) <- sum_{(l, m) in S} c_eff(l, m) * w(l, m)
  Select argmax_S P(S); enforce per-movement continuous green g_mv <= g_max.
```

### Algorithm S3: Turn-level Capacity-Aware Backpressure (Grégoire et al. 2015, Eq. 5 & Alg. 1)

```text
Bounded saturation map psi(rho; beta) on [0, 1] with psi(0)=0, psi(1)=1.
For each permitted turning movement (l, m):
  rho_l <- min(1, x(l, m)/x_max(l, m)); rho_m <- min(1, x(m)/x_max(m))
  w(l, m) <- max(0, psi(rho_l) - sum_p r(m, p) * psi(rho_m))
  c_eff(l, m) <- 0 if (inc_aware AND link m blocked) else c(l, m)
For each eligible phase S: P(S) <- sum_{(l, m) in S} c_eff(l, m) * w(l, m)
If max_S P(S) == 0: work-conserving tie-break over queued served movements.
```

### Complete 3-city exact movement-level pressure table (640 runs; 0 teleports, 0 safety viol.)

| City & mode | Policy | Base | Signed | $\Delta$ % | 95% CI (%) | $\Delta$ veh-h | Win | Max $g$ | Coll. |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|
| Paris div_b1_20 | Grég. Exact | 160.2 | 160.2 | +11.55% | [+3.0, +21.0] | +18.51 | 25% | 58s | 0 |
| Paris div_b1_20 | Grég. IncAware | 160.2 | 160.2 | +9.98% | [+1.9, +19.6] | +15.99 | 25% | 58s | 0 |
| Paris div_b1_20 | Var. Exact | 160.2 | 160.2 | +11.78% | [+6.1, +17.9] | +18.87 | 15% | 58s | 0 |
| Paris div_b1_20 | Var. IncAware | 160.2 | 160.2 | +19.11% | [+8.4, +30.6] | +30.61 | 20% | 58s | 0 |
| Paris main_b0 | Grég. Exact | 171.6 | 171.6 | +5.90% | [-2.2, +13.8] | +10.13 | 20% | 58s | 0 |
| Paris main_b0 | Grég. IncAware | 171.6 | 171.6 | +4.48% | [-3.5, +12.0] | +7.69 | 20% | 58s | 0 |
| Paris main_b0 | Var. Exact | 171.6 | 171.6 | +8.25% | [+1.2, +15.1] | +14.16 | 20% | 58s | 0 |
| Paris main_b0 | Var. IncAware | 171.6 | 171.6 | +10.70% | [+2.1, +19.8] | +18.35 | 20% | 58s | 0 |
| BCN div_b1_20 | Grég. Exact | 99.2 | 99.2 | +9.95% | [+9.0, +10.9] | +9.87 | 0% | 68s | 0 |
| BCN div_b1_20 | Grég. IncAware | 99.2 | 99.2 | +10.21% | [+9.0, +11.4] | +10.13 | 0% | 68s | 0 |
| BCN div_b1_20 | Var. Exact | 99.2 | 99.2 | +3.22% | [+2.1, +4.2] | +3.19 | 20% | 68s | 0 |
| BCN div_b1_20 | Var. IncAware | 99.2 | 99.2 | +2.39% | [+1.2, +3.5] | +2.37 | 25% | 68s | 0 |
| BCN main_b0 | Grég. Exact | 101.2 | 101.2 | +9.59% | [+8.4, +10.7] | +9.70 | 0% | 68s | 0 |
| BCN main_b0 | Grég. IncAware | 101.2 | 101.2 | +10.06% | [+9.1, +11.1] | +10.18 | 0% | 68s | 0 |
| BCN main_b0 | Var. Exact | 101.2 | 101.2 | +0.93% | [-0.2, +2.0] | +0.94 | 35% | 68s | 0 |
| BCN main_b0 | Var. IncAware | 101.2 | 101.2 | -0.12% | [-1.0, +0.7] | -0.13 | 50% | 68s | 0 |
| SLC dir_b0 | Grég. IncAware Dir | 191.9 | 191.9 | -5.30% | [-36.9, +39.8] | -10.16 | 45% | 86s | 0 |
| SLC dir_b0 | Var. IncAware Dir | 191.9 | 191.9 | +49.53% | [+5.9, +109.7] | +95.03 | 30% | 86s | 0 |
| SLC div_b1_20 | Grég. Exact | 177.8 | 177.8 | -2.82% | [-40.0, +55.9] | -5.01 | 55% | 86s | 0 |
| SLC div_b1_20 | Grég. IncAware | 177.8 | 177.8 | +20.57% | [-21.8, +84.8] | +36.56 | 45% | 86s | 0 |
| SLC div_b1_20 | Var. Exact | 177.8 | 177.8 | +3.13% | [-40.5, +71.5] | +5.56 | 50% | 86s | 0 |
| SLC div_b1_20 | Var. IncAware | 177.8 | 177.8 | +32.32% | [-18.9, +109.5] | +57.45 | 45% | 86s | 2 |
| SLC main_b0 | Grég. Exact | 191.9 | 191.9 | -8.84% | [-45.1, +47.3] | -16.96 | 70% | 86s | 0 |
| SLC main_b0 | Grég. IncAware | 191.9 | 191.9 | +35.83% | [-7.3, +93.6] | +68.74 | 30% | 86s | 0 |
| SLC main_b0 | Var. Exact | 191.9 | 191.9 | -8.78% | [-38.8, +32.6] | -16.85 | 70% | 86s | 0 |
| SLC main_b0 | Var. IncAware | 191.9 | 191.9 | +36.81% | [-11.6, +101.2] | +70.63 | 45% | 86s | 0 |

### Complete strictly matched-policy break-even $\mathrm{PPV}^*$ table (960 Salt Lake City runs)

Every entry matches controller, parameter state (frozen vs calibrated), bypass rate, and diversion schedule identically between $G_{\mathrm{TP}}$ ($\Delta = 360$ s, 20/20 spillback) and $C_{\mathrm{FP}}$ ($\Delta \in \{0, 120, 180\}$ s).

| Byp. | Policy (params) | $G_{\mathrm{TP}}$ | Neg. regime | $C_{\mathrm{FP}}$ | $\mathrm{PPV}^*$ | 95% CI (%) | Status |
|---|---|---:|---|---:|---:|---|---|
| 0% | FixedHold (frz.) | +55.31 | 0 s (matched div.) | +10.30 | 15.70% | [7.5, 58.5] | well defined |
| 0% | FixedHold (frz.) | +55.31 | 0 s (no div.) | +10.30 | 15.70% | [7.4, 59.7] | well defined |
| 0% | FixedHold (frz.) | +55.31 | 120 s (real inc.) | -22.13 | 0.00% | NA | dominates |
| 0% | FixedHold (frz.) | +55.31 | 180 s (real inc.) | -0.77 | 0.00% | NA | dominates |
| 0% | SA WH (frz.) | -36.57 | 0 s (matched div.) | +6.57 | NA | NA | never breaks even tp harmful |
| 0% | SA WH (frz.) | -36.57 | 0 s (no div.) | +6.57 | NA | NA | never breaks even tp harmful |
| 0% | SA WH (frz.) | -36.57 | 120 s (real inc.) | -23.41 | NA | NA | inverted neg gain tp harm |
| 0% | SA WH (frz.) | -36.57 | 180 s (real inc.) | -0.06 | NA | NA | inverted neg gain tp harm |
| 0% | SA WH (cal.) | +17.13 | 0 s (matched div.) | +6.73 | 28.19% | [6.2, 78.1] | well defined |
| 0% | SA WH (cal.) | +17.13 | 0 s (no div.) | +6.73 | 28.19% | [6.3, 79.3] | well defined |
| 0% | SA WH (cal.) | +17.13 | 120 s (real inc.) | -21.89 | 0.00% | NA | dominates |
| 0% | SA WH (cal.) | +17.13 | 180 s (real inc.) | -0.61 | 0.00% | NA | dominates |
| 0% | SA WH Dir (frz.) | +22.31 | 0 s (matched div.) | +7.10 | 24.13% | [6.3, 76.5] | well defined |
| 0% | SA WH Dir (frz.) | +22.31 | 0 s (no div.) | +7.10 | 24.13% | [6.2, 76.5] | well defined |
| 0% | SA WH Dir (frz.) | +22.31 | 120 s (real inc.) | -1.18 | 0.00% | NA | dominates |
| 0% | SA WH Dir (frz.) | +22.31 | 180 s (real inc.) | -0.54 | 0.00% | NA | dominates |
| 0% | SA WH Dir (cal.) | +45.88 | 0 s (matched div.) | +6.89 | 13.06% | [5.2, 64.1] | well defined |
| 0% | SA WH Dir (cal.) | +45.88 | 0 s (no div.) | +6.89 | 13.06% | [5.2, 62.6] | well defined |
| 0% | SA WH Dir (cal.) | +45.88 | 120 s (real inc.) | -1.10 | 0.00% | NA | dominates |
| 0% | SA WH Dir (cal.) | +45.88 | 180 s (real inc.) | +0.38 | 0.81% | [0.1, 25.6] | well defined |
| 20% | FixedHold (frz.) | +68.65 | 0 s (matched div.) | +6.75 | 8.95% | [4.9, 26.9] | well defined |
| 20% | FixedHold (frz.) | +68.65 | 0 s (no div.) | +10.30 | 13.05% | [7.2, 35.5] | well defined |
| 20% | FixedHold (frz.) | +68.65 | 120 s (real inc.) | +1.14 | 1.64% | [0.6, 6.3] | well defined |
| 20% | FixedHold (frz.) | +68.65 | 180 s (real inc.) | -1.42 | 0.00% | NA | dominates |
| 20% | SA WH (frz.) | +5.74 | 0 s (matched div.) | +5.40 | 48.46% | [5.5, 76.7] | well defined |
| 20% | SA WH (frz.) | +5.74 | 0 s (no div.) | +6.57 | 53.40% | [6.4, 77.7] | well defined |
| 20% | SA WH (frz.) | +5.74 | 120 s (real inc.) | -0.37 | 0.00% | NA | dominates |
| 20% | SA WH (frz.) | +5.74 | 180 s (real inc.) | +23.45 | 80.34% | NA | well defined |
| 20% | SA WH (cal.) | +18.76 | 0 s (matched div.) | +4.95 | 20.87% | [4.2, 77.4] | well defined |
| 20% | SA WH (cal.) | +18.76 | 0 s (no div.) | +6.73 | 26.39% | [5.7, 82.6] | well defined |
| 20% | SA WH (cal.) | +18.76 | 120 s (real inc.) | +1.35 | 6.72% | [0.9, 45.6] | well defined |
| 20% | SA WH (cal.) | +18.76 | 180 s (real inc.) | -0.76 | 0.00% | NA | dominates |
| 20% | SA WH Dir (frz.) | +22.99 | 0 s (matched div.) | +4.91 | 17.59% | [5.0, 72.1] | well defined |
| 20% | SA WH Dir (frz.) | +22.99 | 0 s (no div.) | +7.10 | 23.59% | [7.0, 78.5] | well defined |
| 20% | SA WH Dir (frz.) | +22.99 | 120 s (real inc.) | +1.13 | 4.69% | [1.1, 34.2] | well defined |
| 20% | SA WH Dir (frz.) | +22.99 | 180 s (real inc.) | +0.55 | 2.33% | [0.2, 24.4] | well defined |
| 20% | SA WH Dir (cal.) | +40.33 | 0 s (matched div.) | +4.83 | 10.69% | [3.9, 58.0] | well defined |
| 20% | SA WH Dir (cal.) | +40.33 | 0 s (no div.) | +6.89 | 14.60% | [5.3, 65.1] | well defined |
| 20% | SA WH Dir (cal.) | +40.33 | 120 s (real inc.) | +1.14 | 2.76% | [0.8, 24.1] | well defined |
| 20% | SA WH Dir (cal.) | +40.33 | 180 s (real inc.) | +0.46 | 1.13% | [0.1, 17.7] | well defined |

## Supplementary Note 4: NGSIM length-ambiguity envelope and UDOT matched-inflow tables

**Peachtree vehicle-length ambiguity audit:** 542 distinct vehicle entities exhibit overlapping-time length discrepancies (median span 0.366 m, IQR [0.152, 0.732] m, max 7.59 m), touching 123 lane-cycles. Across minimum, tie-break, and maximum assignments:

| Assignment | Cycles | $\ge 5$ m | $\ge 10$ m | Pre-red cross | Post-green cross | Strict first cross |
|---|---:|---:|---:|---:|---:|---:|
| Peachtree min | 147 | 26 (17.7%) | 16 (10.9%) | 0 | 0 | 0 |
| Peachtree tie-break | 148 | 27 (18.2%) | 18 (12.2%) | 0 | 0 | 0 |
| Peachtree max | 148 | 27 (18.2%) | 18 (12.2%) | 0 | 0 | 0 |
| Lankershim (0 ambig.) | 246 | 25 (10.2%) | 12 (4.9%) | 20 | 16 | 0 |

**Peachtree Int. 5 northbound (12:45–01:00) frames vs distinct vehicles:** 90/190 (47.4%) moving lane-frames occur in logged green/yellow; the 100 red-phase lane-frames belong to **25 distinct vehicles** (of 84 moving vehicles; median frame distance to nearest logged phase change 8.9 s, IQR [7.1, 11.8] s; vehicle minimum 8.6 s; cause unresolved). Zero non-precrossed cycles in either dataset carried unresolved stopped `Lane_ID = 0` vehicles in the upstream intersection.

### Physical 6-m inductive-loop error rates (25% occupancy threshold, strict `NA` for 0/0)

| Bin | PT washout FNR | PT matched FNR ($k/n$) | PT platoon FPR | LK washout FNR | LK matched FNR ($k/n$) | LK platoon FPR |
|---|---:|---|---:|---:|---|---:|
| 0.1s | 1.0% | 0.96% (57/5931) | 8.6% | 0.6% | 0.60% (139/23345) | 12.9% |
| 10s | 0.0% | 0.00% (0/76) | 10.7% | 0.9% | 0.36% (1/274) | 18.4% |
| 30s | 1.9% | 0.00% (0/30) | 7.3% | 2.4% | 0.89% (1/112) | 16.1% |
| 60s | 7.7% | 0.00% (0/15) | 5.5% | 5.0% | 0.00% (0/60) | 12.9% |
| 300s | 68.2% | NA (0/0) | 6.6% | 46.7% | 0.00% (0/12) | 11.9% |

### UDOT Signal 7181 five-model matched CTM-inflow conservation (May 2018, `VersionID=1923`)

Parameters: $v_f = 17.88$ m s$^{-1}$, $w = 4.5$ m s$^{-1}$, $k_{\mathrm{jam}} = 1/7.0$ veh m$^{-1}$, NB Phase 2 strict through 2 lanes (ch. 19–20; $L = 115.82$ m, 4 cells, $\Delta x_{\mathrm{eff}} = 28.96$ m, CFL $= 0.618$), SB Phase 6 strict through 3 lanes (ch. 32–34; $L = 118.87$ m, 4 cells, $\Delta x_{\mathrm{eff}} = 29.72$ m, CFL $= 0.602$). Every model receives the identical CTM-admitted inflow stream (shared unadmitted excess 3.864% on May 21–31; 0.0 veh extra discrepancy across models).

| Model family (state map) | May 1–18 RMSE | May 1–18 $r$ | May 21–31 RMSE | $\Delta$ vs 4-h | May 21–31 $r$ | Extra unadm. |
|---|---:|---:|---:|---:|---:|---:|
| Cycle-avg 4 h (lumped) | 0.6776 | -0.077 | 0.6573 | +0.00% | -0.050 | 0.0 |
| Cycle-avg 108 s (lumped) | 0.6743 | +0.019 | 0.6541 | -0.50% | +0.027 | 0.0 |
| Point-queue (lumped) | 0.5084 | +0.575 | 0.5000 | -23.93% | +0.572 | 0.0 |
| Newell LTM (stopped q.) | 0.4690 | +0.624 | 0.4590 | -30.18% | +0.625 | 0.0 |
| Godunov CTM (term. cell) | 0.4584 | +0.631 | 0.4484 | -31.78% | +0.634 | 0.0 |

## Supplementary Note 5: Same-target, same-clock online forecast-to-control loop

Every event is a real registered physical lane blockage in Salt Lake City 700 East (1–3 lanes blocked, $\Delta \in [60, 540]$ s). Twenty strictly causal detector features computed at $t_{\mathrm{issue}} = t_0 + 60$ s forecast $\max_{t > t_{\mathrm{issue}}} \rho_{\mathrm{crit}}(t) \ge 0.65$ (prevalence: 45/180 = 25.0% train, 28/120 = 23.3% calibration, 30/100 = 30.0% nominal test, 30/100 = 30.0% $+15\%$ surge test). The causal clearance exit (`CausalClearanceDetector`) triggers cleanly via detector recovery on 200/200 held-out incidents (0 safety-cap stalls; median lag $-5.0$ to $-6.0$ s relative to physical reopening).

### Online classifier & delayed Mondrian ACI coverage (200 held-out test blockages)

- **L2 Logistic Regression (`L-BFGS-B`):** overall AUROC **0.9057** (AUPRC 0.7528, ECE 0.0601, Brier 0.1079); nominal 0.8919; $+15\%$ surge 0.9181.
- **Boosted Stumps (depth 1):** overall AUROC 0.8449 (AUPRC 0.6134, ECE 0.0292, Brier 0.1096); nominal 0.8188; $+15\%$ surge 0.8719.

| Calibration variant | Marg. | Pos. all | Pos. nom. | Pos. surge | Neg. | Abstain | `{1}` | PPV | Empty |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Static Mondrian ($\gamma=0$) | 88.0% | 83.3% | 83.3% | 83.3% | 90.0% | 10.5% | 24.0% | 70.8% | 0.0% |
| Delayed ACI ref. ($\gamma=0.02$) | 90.5% | 86.7% | 83.3% | 90.0% | 92.1% | 15.0% | 21.5% | 74.4% | 0.0% |
| Delayed ACI ref. ($\gamma=0.05$) | 89.5% | 88.3% | 86.7% | 90.0% | 90.0% | 14.0% | 24.5% | 73.5% | 0.5% |
| Action-cens. ACI ($\gamma=0.02$) | 83.5% | 88.3% | 86.7% | 90.0% | 81.4% | 18.0% | 33.5% | 68.7% | 2.5% |

### Pure $2 \times 2$ single-incident counterfactuals (200 real blockages; causal & oracle exit)

| Cell (exit) | Trigger | Act | PPV | $\Delta$ (veh-h) | 95% CI | $\Delta$ % | $Y=0$ | $Y=1$ |
|---|---|---:|---:|---:|---|---:|---:|---:|
| b0 FixedHold (c) | Always Meter | 200 | 30.0% | +9.81 | [-8.2, +27.9] | +6.2% | +20.02 | -14.01 |
| b0 FixedHold (c) | No-abstain | 73 | 71.2% | +13.39 | [+0.1, +27.6] | +8.5% | +10.14 | +20.97 |
| b0 FixedHold (c) | Static {1} | 48 | 70.8% | +8.82 | [-1.2, +19.8] | +5.6% | +4.36 | +19.25 |
| b0 FixedHold (c) | Delayed ACI {1} | 43 | 74.4% | +6.35 | [-2.7, +16.3] | +4.0% | +4.26 | +11.24 |
| b0 FixedHold (c) | Act.-cens. {1} | 67 | 68.7% | +15.35 | [+3.2, +28.7] | +9.7% | +7.94 | +32.63 |
| b0 FixedHold (c) | Eq.-rate prob. | 43 | 72.1% | +6.65 | [-2.4, +16.7] | +4.2% | +4.39 | +11.92 |
| b0 FixedHold (c) | Label oracle | 60 | 100.0% | -4.20 | [-19.5, +10.4] | -2.7% | +0.00 | -14.01 |
| b0 SA WH Dir (c) | Always Meter | 200 | 30.0% | -15.64 | [-36.4, +4.9] | -9.9% | +12.82 | -82.02 |
| b0 SA WH Dir (c) | No-abstain | 73 | 71.2% | -9.46 | [-24.3, +5.2] | -6.0% | +3.76 | -40.30 |
| b0 SA WH Dir (c) | Static {1} | 48 | 70.8% | -9.93 | [-21.9, +1.1] | -6.3% | +0.26 | -33.70 |
| b0 SA WH Dir (c) | Delayed ACI {1} | 43 | 74.4% | -12.38 | [-23.8, -2.8] | -7.8% | +0.18 | -41.69 |
| b0 SA WH Dir (c) | Act.-cens. {1} | 67 | 68.7% | -6.32 | [-20.7, +7.8] | -4.0% | +3.87 | -30.11 |
| b0 SA WH Dir (c) | Eq.-rate prob. | 43 | 72.1% | -12.10 | [-23.4, -2.4] | -7.7% | +0.26 | -40.95 |
| b0 SA WH Dir (c) | Label oracle | 60 | 100.0% | -24.61 | [-43.1, -6.6] | -15.5% | +0.00 | -82.02 |
| b20 FixedHold (c) | Always Meter | 200 | 30.0% | -10.92 | [-30.6, +8.1] | -6.3% | +12.80 | -66.25 |
| b20 FixedHold (c) | No-abstain | 73 | 71.2% | -7.23 | [-21.2, +6.3] | -4.2% | +3.04 | -31.18 |
| b20 FixedHold (c) | Static {1} | 48 | 70.8% | -8.32 | [-18.2, +1.1] | -4.8% | +0.48 | -28.86 |
| b20 FixedHold (c) | Delayed ACI {1} | 43 | 74.4% | -9.08 | [-18.9, +0.2] | -5.2% | +0.38 | -31.16 |
| b20 FixedHold (c) | Act.-cens. {1} | 67 | 68.7% | -6.73 | [-19.4, +5.3] | -3.9% | +3.87 | -31.48 |
| b20 FixedHold (c) | Eq.-rate prob. | 43 | 72.1% | -8.79 | [-18.7, +0.5] | -5.1% | +0.50 | -30.44 |
| b20 FixedHold (c) | Label oracle | 60 | 100.0% | -19.88 | [-35.2, -5.2] | -11.5% | +0.00 | -66.25 |
| b20 SA WH Dir (c) | Always Meter | 200 | 30.0% | -39.14 | [-60.1, -18.8] | -22.6% | -0.24 | -129.89 |
| b20 SA WH Dir (c) | No-abstain | 73 | 71.2% | -21.76 | [-37.0, -7.2] | -12.6% | +3.48 | -80.66 |
| b20 SA WH Dir (c) | Static {1} | 48 | 70.8% | -13.71 | [-24.9, -3.4] | -7.9% | +2.84 | -52.33 |
| b20 SA WH Dir (c) | Delayed ACI {1} | 43 | 74.4% | -14.42 | [-25.5, -4.2] | -8.3% | +2.83 | -54.67 |
| b20 SA WH Dir (c) | Act.-cens. {1} | 67 | 68.7% | -19.45 | [-34.2, -5.5] | -11.2% | +6.38 | -79.70 |
| b20 SA WH Dir (c) | Eq.-rate prob. | 43 | 72.1% | -14.16 | [-25.2, -3.9] | -8.2% | +2.83 | -53.81 |
| b20 SA WH Dir (c) | Label oracle | 60 | 100.0% | -38.97 | [-56.7, -22.7] | -22.5% | +0.00 | -129.89 |
| b0 SA WH Dir (o) | Always Meter | 200 | 30.0% | -12.46 | [-29.9, +4.8] | -7.9% | +13.19 | -72.32 |
| b0 SA WH Dir (o) | No-abstain | 73 | 71.2% | -11.91 | [-23.8, -0.7] | -7.5% | +0.08 | -39.89 |
| b0 SA WH Dir (o) | Static {1} | 48 | 70.8% | -9.45 | [-20.2, +0.7] | -6.0% | +0.13 | -31.81 |
| b0 SA WH Dir (o) | Delayed ACI {1} | 43 | 74.4% | -11.96 | [-21.8, -3.1] | -7.5% | +0.10 | -40.09 |
| b0 SA WH Dir (o) | Act.-cens. {1} | 67 | 68.7% | -10.63 | [-22.3, +0.3] | -6.7% | +0.22 | -35.93 |
| b0 SA WH Dir (o) | Eq.-rate prob. | 43 | 72.1% | -11.66 | [-21.6, -2.8] | -7.4% | +0.15 | -39.21 |
| b0 SA WH Dir (o) | Label oracle | 60 | 100.0% | -21.70 | [-37.4, -6.7] | -13.7% | +0.00 | -72.32 |
| b20 FixedHold (o) | Always Meter | 200 | 30.0% | -19.21 | [-39.8, +0.8] | -11.1% | +8.09 | -82.90 |
| b20 FixedHold (o) | No-abstain | 73 | 71.2% | -13.30 | [-29.9, +2.6] | -7.7% | +5.07 | -56.18 |
| b20 FixedHold (o) | Static {1} | 48 | 70.8% | -8.79 | [-21.1, +2.4] | -5.1% | +2.38 | -34.83 |
| b20 FixedHold (o) | Delayed ACI {1} | 43 | 74.4% | -9.45 | [-21.6, +1.8] | -5.5% | +2.33 | -36.94 |
| b20 FixedHold (o) | Act.-cens. {1} | 67 | 68.7% | -12.40 | [-27.8, +2.4] | -7.2% | +6.03 | -55.41 |
| b20 FixedHold (o) | Eq.-rate prob. | 43 | 72.1% | -9.24 | [-21.4, +2.0] | -5.3% | +2.41 | -36.44 |
| b20 FixedHold (o) | Label oracle | 60 | 100.0% | -24.87 | [-42.2, -8.7] | -14.4% | +0.00 | -82.90 |

### Unconfounded $2 \times 2$ factorial contrasts (Always Meter vs Delayed ACI `{1}`)

| Trigger | Contrast | Mean $\Delta$ (veh-h) | 95% CI | Wilcoxon $P$ |
|---|---|---:|---|---:|
| Always meter | `baseline_bypass_only_b20_minus_b0` | +14.64 | [-0.41, +30.05] | 1.80e-02 |
| Always meter | `bypass_effect_given_FixedHold_b20_minus_b0` | -6.08 | [-21.71, +9.96] | 4.41e-10 |
| Always meter | `bypass_effect_given_SA_WH_Dir_b20_minus_b0` | -8.86 | [-21.66, +2.89] | 2.51e-10 |
| Always meter | `ctrl_effect_given_b0_SA_WH_Dir_minus_FixedHold` | -25.44 | [-45.74, -6.34] | 1.35e-10 |
| Always meter | `ctrl_effect_given_b20_SA_WH_Dir_minus_FixedHold` | -28.22 | [-47.37, -10.61] | 3.13e-10 |
| Always meter | `interaction_ctrl_x_bypass` | -2.78 | [-24.28, +17.86] | 1.69e-01 |
| Always meter | `delta_vs_own_base_bypass_given_FixedHold` | -20.73 | [-40.55, -1.34] | 6.88e-03 |
| Always meter | `delta_vs_own_base_bypass_given_SA_WH_Dir` | -23.50 | [-45.00, -4.14] | 1.25e-02 |
| Delayed ACI {1} | `baseline_bypass_only_b20_minus_b0` | +14.64 | [-0.41, +30.05] | 1.80e-02 |
| Delayed ACI {1} | `bypass_effect_given_FixedHold_b20_minus_b0` | -0.79 | [-18.16, +16.77] | 1.43e-04 |
| Delayed ACI {1} | `bypass_effect_given_SA_WH_Dir_b20_minus_b0` | +12.60 | [-1.95, +27.44] | 2.77e-03 |
| Delayed ACI {1} | `ctrl_effect_given_b0_SA_WH_Dir_minus_FixedHold` | -18.73 | [-31.83, -7.12] | 1.12e-03 |
| Delayed ACI {1} | `ctrl_effect_given_b20_SA_WH_Dir_minus_FixedHold` | -5.34 | [-14.42, +2.59] | 2.65e-02 |
| Delayed ACI {1} | `interaction_ctrl_x_bypass` | +13.39 | [-1.03, +27.88] | 4.76e-02 |
| Delayed ACI {1} | `delta_vs_own_base_bypass_given_FixedHold` | -15.43 | [-29.66, -2.37] | 3.01e-02 |
| Delayed ACI {1} | `delta_vs_own_base_bypass_given_SA_WH_Dir` | -2.04 | [-15.31, +10.37] | 4.76e-01 |

### Continuous 90-min (5,400-s) live-predictor multi-event shifts (40 shifts, 720 runs, 0 collisions)

| Cell | Trigger | Act/120 | $\Delta$/shift | 95% CI | $\Delta$/inc. | $>500$ | End halt | Arr. 10m |
|---|---|---:|---:|---|---:|---|---:|---:|
| b0 FixedHold | Always Meter | 120/120 | -78.92 | [-432.5, +293.3] | -26.31 | 14/17 | 166.2 | 391 |
| b0 FixedHold | EqualRate Prob | 29/120 | -133.79 | [-349.6, +59.1] | -44.60 | 14/17 | 169.6 | 362 |
| b0 FixedHold | Live Conformal 1 | 30/120 | -133.88 | [-349.6, +59.1] | -44.63 | 14/17 | 169.6 | 362 |
| b0 FixedHold | Oracle TrueLabel | 45/120 | -222.20 | [-506.1, +48.8] | -74.07 | 11/17 | 150.8 | 397 |
| b0 SA WH Dir | Always Meter | 120/120 | -107.49 | [-366.3, +157.1] | -35.83 | 15/17 | 153.8 | 382 |
| b0 SA WH Dir | EqualRate Prob | 29/120 | -164.41 | [-334.4, -30.4] | -54.80 | 15/17 | 154.2 | 387 |
| b0 SA WH Dir | Live Conformal 1 | 30/120 | -164.54 | [-334.6, -30.5] | -54.85 | 15/17 | 154.3 | 387 |
| b0 SA WH Dir | Oracle TrueLabel | 45/120 | -193.20 | [-398.7, -16.7] | -64.40 | 15/17 | 148.2 | 383 |
| b20 FixedHold | Always Meter | 120/120 | -216.09 | [-573.1, +127.3] | -72.03 | 11/18 | 149.4 | 390 |
| b20 FixedHold | EqualRate Prob | 30/120 | -65.51 | [-267.7, +107.2] | -21.84 | 17/18 | 176.1 | 332 |
| b20 FixedHold | Live Conformal 1 | 31/120 | -65.51 | [-267.7, +107.2] | -21.84 | 17/18 | 176.1 | 332 |
| b20 FixedHold | Oracle TrueLabel | 44/120 | -284.22 | [-581.7, -18.2] | -94.74 | 13/18 | 129.8 | 432 |
| b20 SA WH Dir | Always Meter | 120/120 | -236.94 | [-532.0, +54.4] | -78.98 | 14/18 | 135.9 | 413 |
| b20 SA WH Dir | EqualRate Prob | 29/120 | -134.67 | [-309.3, -7.0] | -44.89 | 18/18 | 167.7 | 350 |
| b20 SA WH Dir | Live Conformal 1 | 30/120 | -134.67 | [-309.3, -7.0] | -44.89 | 18/18 | 167.7 | 350 |
| b20 SA WH Dir | Oracle TrueLabel | 44/120 | -226.13 | [-483.2, -5.1] | -75.38 | 16/18 | 151.0 | 395 |

## Supplementary Note 6: Complete 40-city Boeing-aligned OpenStreetMap morphology projection

Every city core spans $4.0 \times 4.0$ km around the city download center in local UTM projection. Following Boeing (2025), 25-m spatial intersection clusters are split into separate logical intersections whenever their shortest arterial graph path exceeds 40 m (preserving 911 grade-separated overpasses globally). All arterial polylines (`trunk`, `primary`, `secondary`, `tertiary` and links; `motorway` excluded) are strictly clipped via Liang–Barsky intersection (2,398 clipped segments), pruning degree-1 boundary stubs before tracing block chains. Note that this atlas is a **geometric projection** rather than a 40-city traffic microsimulation; Nairobi lacks sufficient mapped OSM traffic signals for $L_{\mathrm{sig}}$, and Johannesburg's sparse central major-arterial ring yields an outlier $L_{\mathrm{major}} = 1,022.2$ m.

**Global totals:** $L_{\mathrm{all}} = 12,826$ blocks (40/40 cities; equal-city / pooled medians 141.9 / 128.8 m); $L_{\mathrm{sig}} = 8,613$ blocks (39/40 cities; 144.4 / 131.6 m); $L_{\mathrm{major}} = 5,856$ blocks (40/40 cities; 249.1 / 199.9 m).

| City | Region | $n_{\mathrm{all}}$ | $L_{\mathrm{all}}$ | $L_{\mathrm{sig}}$ | $n_{\mathrm{maj}}$ | $L_{\mathrm{maj}}$ | Splits | $t_{\mathrm{clr}}/C$ |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Johannesburg | Africa | 62 | 265.0 | 261.9 | 4 | 1022.2 | 21 | 2.84 |
| Seoul | Asia | 81 | 452.7 | 591.0 | 55 | 595.4 | 2 | 1.65 |
| Salt Lake City* | North America | 164 | 219.5 | 220.9 | 46 | 473.2 | 3 | 1.31 |
| Shenzhen | Asia | 188 | 213.4 | 228.4 | 78 | 461.7 | 14 | 1.28 |
| Los Angeles | North America | 224 | 176.6 | 201.7 | 87 | 458.1 | 1 | 1.27 |
| Bogotá | Latin America | 297 | 149.6 | 147.4 | 83 | 446.6 | 24 | 1.24 |
| Taipei | Asia | 345 | 162.4 | 169.1 | 74 | 401.5 | 63 | 1.11 |
| Osaka | Asia | 546 | 110.9 | 122.2 | 130 | 372.2 | 57 | 1.03 |
| Beijing | Asia | 89 | 262.9 | 380.6 | 23 | 339.7 | 8 | 0.94 |
| São Paulo | Latin America | 379 | 137.1 | 143.6 | 107 | 332.5 | 64 | 0.92 |
| Bangkok | Asia | 82 | 321.8 | 444.5 | 50 | 324.4 | 14 | 0.90 |
| Phoenix | North America | 151 | 200.7 | 223.9 | 43 | 323.1 | 21 | 0.90 |
| Munich | Europe | 234 | 179.9 | 194.3 | 111 | 312.6 | 11 | 0.87 |
| Shanghai | Asia | 297 | 190.5 | 189.5 | 138 | 311.5 | 29 | 0.86 |
| Toronto | North America | 337 | 180.8 | 190.3 | 147 | 293.7 | 2 | 0.82 |
| Mexico City | Latin America | 396 | 153.5 | 149.9 | 139 | 281.0 | 57 | 0.78 |
| Nairobi | Africa | 113 | 236.4 | insuff. | 93 | 279.9 | 1 | 0.78 |
| Cairo | Africa | 185 | 184.3 | 179.9 | 123 | 277.3 | 6 | 0.77 |
| Madrid | Europe | 325 | 126.8 | 121.3 | 119 | 273.1 | 60 | 0.76 |
| Berlin | Europe | 245 | 149.7 | 144.4 | 105 | 269.7 | 20 | 0.75 |
| Singapore | Asia | 263 | 195.1 | 215.8 | 157 | 228.5 | 10 | 0.64 |
| Tokyo | Asia | 556 | 127.9 | 135.7 | 196 | 225.8 | 65 | 0.63 |
| Auckland | Oceania | 234 | 137.5 | 141.0 | 154 | 211.2 | 10 | 0.59 |
| New York | North America | 987 | 80.0 | 80.0 | 445 | 200.0 | 29 | 0.56 |
| Melbourne | Oceania | 392 | 113.0 | 130.0 | 160 | 198.0 | 52 | 0.55 |
| San Francisco | North America | 626 | 132.7 | 136.7 | 318 | 192.8 | 34 | 0.54 |
| Atlanta | North America | 192 | 156.1 | 166.4 | 84 | 190.1 | 4 | 0.53 |
| Sydney | Oceania | 234 | 120.7 | 125.1 | 113 | 187.7 | 13 | 0.52 |
| Barcelona* | Europe | 480 | 108.2 | 129.4 | 160 | 185.6 | 28 | 0.52 |
| Paris* | Europe | 386 | 107.2 | 110.8 | 150 | 181.9 | 17 | 0.51 |
| Milan | Europe | 167 | 140.9 | 138.4 | 82 | 181.5 | 24 | 0.50 |
| Buenos Aires | Latin America | 470 | 124.3 | 127.6 | 156 | 177.0 | 18 | 0.49 |
| Hong Kong | Asia | 218 | 129.3 | 133.1 | 116 | 170.9 | 17 | 0.47 |
| Vienna | Europe | 337 | 130.9 | 144.2 | 125 | 169.9 | 15 | 0.47 |
| Amsterdam | Europe | 117 | 143.0 | 218.0 | 38 | 168.4 | 8 | 0.47 |
| Boston | North America | 679 | 126.9 | 135.1 | 528 | 154.5 | 20 | 0.43 |
| Rome | Europe | 212 | 128.2 | 156.8 | 112 | 152.7 | 14 | 0.42 |
| London | Europe | 470 | 95.1 | 96.8 | 295 | 145.5 | 31 | 0.40 |
| Chicago | North America | 631 | 124.5 | 126.4 | 466 | 137.9 | 22 | 0.38 |
| Houston | North America | 435 | 101.1 | 101.3 | 246 | 102.2 | 2 | 0.28 |

### Regional band shares: equal-city weight vs block-pooled

| Region ($n$) | $L_{\mathrm{all}}$ med. (m) | Eq. $L_{\mathrm{all}} <140$ m | $L_{\mathrm{maj}}$ med. (m) | Eq. $L_{\mathrm{maj}} \ge 260$ m | Pooled $L_{\mathrm{maj}} \ge 260$ m |
|---|---:|---:|---:|---:|---:|
| Africa (3) | 236.4 | 26.3% | 279.9 | 68.2% | 53.2% |
| Asia (10) | 192.8 | 36.0% | 332.0 | 60.9% | 56.0% |
| Europe (10) | 129.6 | 58.4% | 181.7 | 42.0% | 40.2% |
| Latin America (4) | 143.3 | 55.3% | 306.8 | 55.7% | 53.2% |
| North America (10) | 144.4 | 51.1% | 196.4 | 41.1% | 30.7% |
| Oceania (3) | 120.7 | 57.8% | 198.0 | 37.3% | 37.2% |

## Supplementary Note 7: Auxiliary 1,000-run exogenous-alert stress-test audit

An earlier 1,000-run closed-loop experiment (100 paired 90-min shifts $\times$ 5 trigger arms $\times$ 2 control modes; 3,000 alert slots; 0 teleports, 0 collisions, 100% demand-hash invariance) injected pre-sampled exogenous confusion strings from California's delayed Mondrian ACI matrix, with negative slots representing incident-free roads and positive slots representing 420–480 s blockages under a 30-s lag. Because it mixes cross-domain alert probabilities with a distinct blockage target and its temporary raw XML files were cleared immediately during that earlier execution, it is strictly reclassified as an **auxiliary exogenous-alert stress test** rather than the primary closed-loop bridge (Supplementary Note 5). Below we report unit-consistent per-shift and per-alert means alongside exact 10,000-resample percentile bootstrap 95% CIs:

| Mode | Trigger | $\Delta$/shift | Shift 95% CI | $\Delta$/alert | Alert 95% CI | $>500$ |
|---|---|---:|---|---:|---|---|
| 20% FixedHold | Conformal {1} | -11.38 | [-67.6, +43.5] | -3.79 | [-22.5, +14.5] | 5/6 |
| 20% FixedHold | No-abstain | +36.74 | [-50.6, +133.2] | +12.25 | [-16.9, +44.4] | 6/6 |
| 20% FixedHold | Oracle | +20.64 | [-68.4, +127.4] | +6.88 | [-22.8, +42.5] | 5/6 |
| 20% FixedHold | Always meter | +81.61 | [-17.2, +194.9] | +27.20 | [-5.7, +65.0] | 8/6 |
| 0% SA-WH Dir | Conformal {1} | +42.46 | [+2.4, +111.2] | +14.15 | [+0.8, +37.1] | 7/5 |
| 0% SA-WH Dir | No-abstain | +43.29 | [+7.4, +105.0] | +14.43 | [+2.5, +35.0] | 4/5 |
| 0% SA-WH Dir | Oracle | +62.22 | [+5.8, +137.5] | +20.74 | [+1.9, +45.8] | 7/5 |
| 0% SA-WH Dir | Always meter | +37.40 | [-16.9, +109.1] | +12.47 | [-5.6, +36.4] | 3/5 |
