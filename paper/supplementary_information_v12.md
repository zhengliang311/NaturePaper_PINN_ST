# Supplementary Information: Physical recovery and selective feedback in urban arterial control

This document provides derivations, formally checked algebraic scope tables, code-faithful algorithm specifications, Supplementary Fig. S1, and complete empirical and microscopic simulation tables supporting the main article (Supplementary Notes 1–7).

## Supplementary Note 1: Two-front kinematics, selective-feedback identities and formal scope

Under a triangular fundamental diagram with free-flow speed $v_f$, backward release wave speed $w > 0$, jam density $k_b$, and capacity flow $q_{\mathrm{cap}} = w(k_b - k_c)$, consider a complete downstream blockage ($q_{\mathrm{res}} = 0$) of duration $\Delta = t_c - t_0 > 0$ starting from initial queue $x_0 \ge 0$ strictly downstream of an upstream intersection at distance $L > x_0$. Constant arriving flow $(q_{\mathrm{in}}, k_{\mathrm{in}})$ pushes the queue tail upstream at $s = q_{\mathrm{in}} / (k_b - k_{\mathrm{in}}) < w$. Reopening at $t_c$ emits an upstream release wave at speed $w$ whose meeting point with the growing tail is

$$t^* = t_c + \frac{x_0 + s\Delta}{w - s}, \qquad x^* = \frac{w(x_0 + s\Delta)}{w - s}.$$

With reach $\Phi = (x_0 + s\Delta)/L$ and shadow index $\Psi = \Phi + s/w$, the queue arrives at $L$ strictly after reopening if and only if $\Phi < 1$, and contact persists for positive duration $\tau_{\mathrm{obs}} = (L/s)(\Psi - 1) > 0$ if and only if $\Psi > 1$ ($\Psi = 1$ is zero-duration grazing).

**Closed-blockage secant ratio monotonicity.** Across an intervening signal with effective green ratio $\gamma \in (0, 1)$, the average-service-state secant slope is $\bar{w}_{\mathrm{sec}}(\gamma) = \gamma w / [1 + (1 - \gamma)w / v_f] < \gamma w$. For a complete blockage ($q_{\mathrm{res}} = 0$) with demand scaled proportionally to green share $q_{\mathrm{in}} = a \gamma q_{\mathrm{cap}}$ ($a \in (0, 1)$),

$$\frac{s(\gamma)}{\bar{w}_{\mathrm{sec}}(\gamma)} = \frac{a\,(v_f + w - \gamma w)}{v_f + w - a\gamma w},$$

whose difference between $0 < \gamma_1 < \gamma_2 < 1$ has strictly positive numerator $a(1 - a)(v_f + w)w(\gamma_2 - \gamma_1) > 0$. Thus $s/\bar{w}_{\mathrm{sec}}$ is strictly decreasing in $\gamma$ under $q_{\mathrm{res}} = 0$ (Proposition 21). The separate two-point check in Proposition 7 ($9/17$ vs $67/1287$) assumes nonzero residual discharge ($q_{\mathrm{res}} = 15/8 > 0$) and illustrates that closed-blockage ordering does not extrapolate to partial-capacity models without checking residual supply.

**Trigger-conditional net benefit, augmented conformal rank and two-world target gap.** For any binary trigger $A$ selecting $n_A = n_1 + n_0 > 0$ episodes with precision $p_A = n_1 / n_A$, conditional true-positive saving $G_A$, and conditional false-positive cost $C_A$, mean delay saving per actuated episode is $B_A = p_A G_A - (1 - p_A) C_A$, differing from substituting pool averages $(G_{\mathrm{all}}, C_{\mathrm{all}})$ by exact selection discrepancy $n_1(G_A - G_{\mathrm{all}}) - n_0(C_A - C_{\mathrm{all}})$ (Proposition 22). For finite class-conditional calibration pool size $n$ and rational level $\alpha = a_n / a_d$, the standard split-conformal unrounded rank $(n+1)(1 - \alpha)$ strictly exceeds $n$ (requiring the augmented bound $1.0$ / $+\infty$ rather than capping at the maximum score) if and only if $(n+1)a_n < a_d$, i.e. $\alpha < 1/(n+1)$ (Proposition 23). Finally, when holdout probing selects an alerted episode with probability $q = q_n/q_d$ and observes history-conditional error $e_{\mathrm{hist}}$ rather than external all-baseline error $e_{\mathrm{base}}$, inverse-probability weighting eliminates missingness bias relative to $e_{\mathrm{hist}}$ while leaving exact structural carryover discrepancy $e_{\mathrm{hist}} - e_{\mathrm{base}}$ (Proposition 24).

### Table S1 | Scope boundary of the 24 formally checked algebraic propositions

The underlying algebraic statements were verified in Lean 4 without unproved placeholders; internal code identifiers are mapped in the repository reproducibility documentation. Each row states strictly what the formalized integer or rational expression establishes and what requires separate analytical or empirical verification.

| # | Mathematical proposition | What the formal expression proves | What is not proved |
|---:|---|---|---|
| 1 | Two-front meeting ($x_0=0$) | Integer identity $sw\Delta = w(w\Delta - \Delta(w-s))$ | Continuum PDE entropy solution |
| 2 | Open-interval post-reopening contact | $s\Delta < L$ and $L(w-s) < sw\Delta \Rightarrow \tau_{\mathrm{obs}} > 0$ | Stochastic or discrete vehicle queues |
| 3 | Grazing equality | $L(w-s) = sw\Delta \Rightarrow \tau_{\mathrm{obs}} = 0$ | Empirical detector hit probability |
| 4 | Arrival-lag ordering | Scaled lag ordering $(L-s\Delta)/s$ in $L$ and $\Delta$ | Signal-offset interactions |
| 5 | Secant strictly below linear rate | $\bar{w}_{\mathrm{sec}} < \gamma w$ for $\gamma \in (0,1)$ | Multi-signal trajectory stability |
| 6 | Secant evaluation at two corners | Exact rational values $115/59 \in (1.9491, 1.9492)$ at $(15,5,0.46)$ and $252/101 \in (2.4950, 2.4951)$ at $(18,5,0.56)$ | Global extremum over the full parameter box; field validity |
| 7 | Residual-supply two-point contrast | Exact evaluation at $q_{\mathrm{res}}=15/8$: $s/\bar{w}_{\mathrm{sec}}$ falls from $9/17$ to $67/1287$ as $\gamma: 1 \to 0.65$ | Shape of the full curve or closed-blockage ordering |
| 8 | Lead-window inversion | Longer arrival lag shrinks remaining pre-arrival lead window | Loop temporal washout probability |
| 9 | Three-ledger cumulative conservation | Algebraic identity $(A - N_{\mathrm{in}}) + (N_{\mathrm{in}} - N_{\mathrm{out}}) + N_{\mathrm{out}} = A$ | Single-step discrete cell dynamics or CFL convergence |
| 10 | Upstream storage phase boundary | Linear buffer inequality $(q_{\mathrm{up}} - c_{\mathrm{hold}})H \le K_{\mathrm{up}} - I_0$ | Closed-loop spillover prevention in networks |
| 11 | Initial-queue two-front meeting | General $x_0 \ge 0$ meeting distance $x^* = w(x_0+s\Delta)/(w-s)$ | Non-uniform initial density profiles |
| 12 | Normalized pressure bounds | Boundedness $\tilde{\psi}(\rho) \in [0,1]$ on $[0,1]$ | Network throughput optimality |
| 13 | Normalized pressure endpoints | Endpoint values $\tilde{\psi}(0)=0$ and $\tilde{\psi}(1)=1$ | Microscopic controller delay |
| 14 | Normalized pressure monotonicity | Strict monotonicity of $\tilde{\psi}$ in density ratio $\rho$ | Multi-phase Lyapunov stability |
| 15 | Finite-horizon cohort sum regrouping | Finite product-sum regrouping over arrived, unfinished, and unentered vehicle counts at $T_{\mathrm{end}}$ | Mapping from microscopic trajectories to continuous-time integrals |
| 16 | Pairwise rank-swap step | Additive integer inequality $R_{\mathrm{base}} + r_{\mathrm{lo}} < R_{\mathrm{base}} + r_{\mathrm{hi}}$ for $r_{\mathrm{lo}} < r_{\mathrm{hi}}$ | Tied mid-ranks, full sorting algorithm, or subset uniqueness |
| 17 | Full-capacity pressure saturation | At $X_a = C_a$, scaled Grégoire Eq. (5) numerator ($m=2$) exceeds $2C_\infty$, so clamping yields $1$ | Full algorithm equivalence or gridlock avoidance |
| 18 | Residual green-budget arithmetic | Single-step scalar inequality $d_{\mathrm{opp}} \le g_{\max} - c_{\mathrm{opp}} \Rightarrow c_{\mathrm{opp}} + d_{\mathrm{opp}} \le g_{\max}$ | Inductive invariant over the full controller state machine |
| 19 | Homogeneous break-even precision | $pG - (1-p)C > 0 \iff p > C/(G+C)$ for $G, C > 0$ | Heterogeneous event selection effects |
| 20 | Pre-clip single-step IPW expectation | Weighted probe step ($w=1/q$) matches uncensored step in expectation; unweighted ($w=1$) attenuates when $q < 1$ | Long-run clipped adaptive coverage guarantee |
| 21 | Closed-blockage demand-scaled monotonicity | At $q_{\mathrm{res}}=0$, $s/\bar{w}_{\mathrm{sec}}(\gamma)$ is strictly decreasing in $\gamma$ | Partial-capacity ($q_{\mathrm{res}} > 0$) blockages |
| 22 | Trigger-conditional net-benefit gap | Exact discrepancy $(n_1 g_A - n_0 c_A) - (n_1 g_{\mathrm{all}} - n_0 c_{\mathrm{all}}) = n_1(g_A - g_{\mathrm{all}}) - n_0(c_A - c_{\mathrm{all}})$ | Causal identification from observational records |
| 23 | Augmented conformal rank boundary | Integer equivalence $n a_d < (n+1)(a_d - a_n) \iff (n+1)a_n < a_d$ (i.e. $\alpha < 1/(n+1)$) | Long-run adaptive finite-sample coverage |
| 24 | Two-world single-step HT discrepancy | Exact identity $q(e_{\mathrm{hist}}/q) - e_{\mathrm{base}} = e_{\mathrm{hist}} - e_{\mathrm{base}}$ (integer denominator-scaled) | Magnitude of dynamic carryover $e_{\mathrm{hist}} - e_{\mathrm{base}}$ |

## Supplementary Note 2: California replay, sharp bounds and code-faithful conformal algorithms

The California freeway archive spans five months (May and October 2023; May, October and November 2024; 72,348 issue-eligible incidents, 99.69% observable, 67,249 matched pairs). Because records come from a published retrospective catalog and the November 2024 slice was examined across modeling iterations, this analysis is a retrospective fixed-clock replay rather than an unexamined prospective trial.

### Table S2 | California November 2024 (10-min issue clock) sharp missing-label AUROC bounds ($M=29$ censored)

| Information tier | HGB AUROC (obs.) | Sharp min ($k_{\min}$) | Sharp max ($k_{\max}$) | ECE | Availability |
|---|---:|---:|---:|---:|---|
| Geometry and clock | 0.5954 | 0.5931 (11) | 0.5988 (18) | 0.0072 | Issue time |
| + Pre-incident flow | 0.6143 | 0.6123 (13) | 0.6166 (16) | 0.0105 | Issue time |
| + Live detector (5-min) | 0.7484 | 0.7451 (17) | 0.7495 (12) | 0.0071 | Issue time |
| + Catalog incident type | 0.7583 | 0.7551 (17) | 0.7595 (12) | 0.0047 | Catalog field |
| + Hindsight duration | 0.7842 | 0.7815 (12) | 0.7854 (17) | 0.0027 | Retrospective |
| + Hindsight severity | 0.8516 | 0.8473 (24) | 0.8518 (5) | 0.0046 | Retrospective |
| + Hindsight wave proxy | 0.8556 | 0.8506 (21) | 0.8559 (8) | 0.0043 | Retrospective |

**Algorithm S1 (Connected queue-spillback endpoint operator, $y_{\mathrm{conn},25}$).**
```text
Input: ordered critical-block edge list E_crit (upstream -> downstream), blocked edge e_blk,
       cumulative longitudinal coordinate x in [0, L_tot] measured from upstream entry (0 m).
1. Collect vehicles v on E_crit U {e_blk} with instantaneous speed <= 1.5 m/s.
2. Compute front position x_f(v) and rear-bumper position x_r(v) = x_f(v) - len(v).
3. Seed connected set Q with stopped vehicles on e_blk or within 25 m of downstream stop bar
   (x_f(v) >= L_crit - 25 m). Track running upstream-most connected rear bumper q_up.
4. Scan remaining stopped vehicles in descending order of x_f(v):
     if x_f(v) >= q_up - 15.0 m:  add v to Q; q_up = min(q_up, x_r(v)).
5. Declare connected upstream reach at second t iff Q != empty and q_up <= 25.0 m.
   y_conn_25m = 1 if step 5 holds at any second t in (t_0, t_0 + 1200 s].
   y_conn_sust5s = 1 if step 5 holds for >= 5 consecutive seconds in (t_0, t_0 + 1200 s].
   (Isolated vehicles stopped near x = 0 with gap > 15 m to Q are NOT counted.)
```

**Algorithm S2 (Standard augmented vs capped finite-sample Mondrian ACI and twin bifurcation).**
```text
Parameters: target alpha = 0.10, step gamma = 0.04, clip [0.001, 0.999], probe prob q = 0.20.
Calibration pools: sorted nonconformity scores s0 (class 0, size n0) and s1 (class 1, size n1).
Quantile(s_sorted, a, mode):
  n = len(s_sorted); if n == 0 or a <= 0: return 1.0
  k = ceil((n + 1) * (1 - a))   # 1-indexed rank
  if mode == 'augmented': return 1.0 if k > n else s_sorted[max(1, k) - 1]
  if mode == 'capped':    return s_sorted[min(max(1, k), n) - 1]
At disruption i (issue time t_i + 60 s, score p_hat_i):
  1. Release matured feedback entries with t_avail <= t_issue_i from priority queue:
       a_y <- clip(a_y + gamma * w * (alpha - err), 0.001, 0.999)
  2. Form two-sided set C_i: include 0 iff p_hat_i <= q0(a0), include 1 iff (1 - p_hat_i) <= q1(a1).
  3. Alert iff C_i == {1} (never trigger on empty set {}).
  4. If alerted and probing enabled: draw pre-assigned U_i ~ Uniform(0,1); probe iff U_i < q.
     Actuate A_i = 1 iff alerted and not probed (takes effect at t_i + 70 s).
  5. Twin bifurcation (evaluation only, on IPW arms whenever C_i == {1}):
     Save full microscopic state at t_i + 69 s. Fork two branches over [t_i + 69, t_i + 1200] s
     fixing subsequent actions pi_{>i} = 0: branch 0 (A_i = 0) yields exact same-state
     counterfactual label Y_i(H_i, 0; pi_0); branch 1 (A_i = 1) vs branch 0 yields exact
     direct in-window probe cost Delta_dir = occ(branch 0) - occ(branch 1).
  6. Queue realized label y_obs_i at stopping time t_avail = min(t_hit, t_i + 1200 s):
     if not alerted: w = 1.0; if probed: w = 1.0 / q; if acted (A_i = 1): censored (no update).
```

### Table S3 | Explicit adaptive conformal inference hyperparameters across study regimes

| Study regime | Rule | Step $\gamma$ | Clip range | Feedback clock | Action rule |
|---|---|---:|---|---|---|
| California 2024-11 replay | Two-sided ($\alpha_0, \alpha_1$) | 0.01 | $[0.001, 0.999]$ | Stopping time (non-intervened) | Singleton $\{1\}$ |
| Static single-event replays (SLC/Paris/BCN) | Two-sided ($\alpha_0, \alpha_1$) | 0.02 | $[0.0, 1.0]$ | Stopping time ($t_{\mathrm{avail}} \le t_{\mathrm{issue}}$) | Singleton $\{1\}$ |
| Developmental 1,152-shift suite ($n=6$ histories) | Two-sided capped | 0.04 | $[0.001, 0.999]$ | Overlapping (900 s vs 1,200 s) | Strict $\hat{C}_i = \{1\}$ |
| Pre-registered causal-bifurcation suite ($n=20$ histories) | Two-sided augmented & capped | 0.04 | $[0.001, 0.999]$ | Overlapping (900 s vs 1,200 s) | Strict $\hat{C}_i = \{1\}$ |
| Earlier one-sided 40-shift sensitivity (Note 7) | One-sided ($\alpha_{0,\mathrm{live}}$) | 0.02 | $[0.005, 0.50]$ | Matured un-metered $Y=0$ only | $\hat{p} > q_{0,\mathrm{live}}$ |

## Supplementary Note 3: Pressure control specifications, Barcelona factorial and break-even precision

**Signed max-pressure (Varaiya 2013, Eq. 21).** For each turn movement $(l, m)$ with queue $x(l, m)$, downstream turning fractions $r(m, p)$, and usable lane count $c_{\mathrm{eff}}(l, m)$, signed pressure is $w(l, m) = x(l, m) - \sum_p r(m, p) x(m, p)$ without truncation at zero. Phase pressure sums $c_{\mathrm{eff}}(l, m) w(l, m)$ over movements served by the phase. Under incident-aware local disabling, $c_{\mathrm{eff}} = 0$ on movements entering a fully blocked link. On shared through-turn approaches, usable lane counts approximate independent discharge channels rather than explicit shared-lane queue blocking.

**Capacity-aware backpressure (Grégoire et al. 2015, Eq. 5 and Alg. 1).** With link vehicle count $X_a$, jam storage $C_a$, zone maximum $C_\infty$, and exponent $m = 2$, normalized pressure is

$$P_a(X_a) = \min\!\left(1,\; \frac{X_a}{C_\infty} + \left(2 - \frac{C_a}{C_\infty}\right)\frac{(X_a/C_a)^m}{1 + (X_a/C_a)^{m-1}}\right),$$

and movement weight is $w(a, b) = d_{a,b} \max(0, P_a(X_a) - P_b(X_b))$ with turn-presence indicator $d_{a,b} = \mathbf{1}[x(a, b) > 0]$ (setting $P_b = 1$ under downstream-blocked incident-aware mode). When all phase pressures tie at zero, a work-conserving rule selects a phase with queued demand (retaining the active phase on ties).

**Municipal 2024 Barcelona gauging inputs.** Weekday counts (December 2024) on Carrer de València report 27,013 veh day$^{-1}$ at station 4073 (Rambla de Catalunya) and 26,556 veh day$^{-1}$ at station 4063 (Pau Claris), mean 26,784.5 veh day$^{-1}$. Scaling by an assumed peak-hour factor $K = 0.070$ yields 1,874.9 veh h$^{-1}$ (both records correspond to 2-lane gauge installations projected onto the simulated 4-lane OSM corridor; downstream station 4047 records 19,388 veh day$^{-1} \times 0.070 = 1,357.2$ veh h$^{-1}$, close to the 1,350 veh h$^{-1}$ synthetic peak).

### Table S4 | Controlled single-factor Barcelona $2 \times 2$ demand $\times$ protocol factorial (800 runs, 4-lane 360-s closure)

Fixed-exit split: minor feeder split 68/12 s, 30-s observation buffer, actuation at $t_0+30$ s, fixed clearance-time exit. State-exit split: uniform 52/28 s split, 10-s buffer, actuation at $t_0+70$ s, state-based recovery exit (capped at $t_0+660$ s).

| Scenario (bypass) | Base (veh-h) | No-hold % [95% CI] | Fixed hold % [95% CI] | Soft hold % [95% CI] (cap) | Grégoire exact % [95% CI] |
|---|---:|---|---|---|---|
| 1,350 / Fixed exit (0%) | 102.38 | +0.04% $[-0.93, +1.13]$ | +6.88% $[+4.58, +9.56]$ | +8.53% $[+6.52, +10.54]$ (0/20) | +10.07% $[+8.59, +11.36]$ |
| 1,875 / Fixed exit (0%) | 174.41 | +2.79% $[+1.08, +4.45]$ | +26.32% $[+24.36, +28.43]$ | +27.55% $[+25.50, +29.59]$ (0/20) | +14.96% $[+11.93, +18.04]$ |
| 1,350 / State exit (0%) | 107.60 | -2.31% $[-3.01, -1.65]$ | -3.60% $[-4.37, -2.79]$ | -7.01% $[-7.47, -6.55]$ (19/20) | -5.08% $[-5.90, -4.17]$ |
| 1,875 / State exit (0%) | 184.39 | -1.46% $[-3.31, +0.44]$ | -2.64% $[-4.57, -0.70]$ | -11.69% $[-12.37, -11.00]$ (20/20) | -2.14% $[-3.43, -0.84]$ |
| 1,350 / Fixed exit (20%) | 100.13 | -0.03% $[-0.99, +1.13]$ | +1.81% $[+0.65, +3.08]$ | +2.23% $[+0.67, +4.05]$ (0/20) | +9.94% $[+8.69, +11.10]$ |
| 1,875 / Fixed exit (20%) | 160.46 | +0.13% $[-0.78, +1.06]$ | +26.88% $[+24.79, +29.01]$ | +27.14% $[+25.55, +28.77]$ (0/20) | +13.76% $[+10.85, +16.74]$ |
| 1,350 / State exit (20%) | 105.40 | -2.48% $[-2.99, -1.97]$ | -2.87% $[-3.30, -2.38]$ | -5.67% $[-6.47, -4.83]$ (12/20) | -4.71% $[-5.32, -4.09]$ |
| 1,875 / State exit (20%) | 170.32 | -0.39% $[-2.28, +1.68]$ | -0.40% $[-2.45, +1.73]$ | -3.67% $[-4.50, -2.87]$ (20/20) | +0.17% $[-0.88, +1.14]$ |

**Pure factor contrasts (0% bypass, veh-h vs fixed timing):** Holding the fixed-exit split constant and raising demand from 1,350 to 1,874.9 veh h$^{-1}$ shifts delay change by $+4.83$ (No-hold), $+38.86$ (Fixed hold), $+39.32$ (Soft hold) and $+15.79$ veh-h (Grégoire). Holding demand at 1,874.9 veh h$^{-1}$ and switching from fixed-exit to state-exit shifts delay change by $-7.57$ (No-hold), $-50.77$ (Fixed hold), $-69.59$ (Soft hold; 20/20 safety-cap exits at $+300$ s past clearance vs median $+176$ s on No-hold/Fixed hold) and $-30.04$ veh-h (Grégoire).

### Table S5 | Four-quadrant bootstrap decomposition for Salt Lake City matched-policy break-even precision (960 runs)

Quadrant shares over 10,000 paired bootstrap draws: $Q_{++} = P(G>0, C>0)$, $Q_{+-} = P(G>0, C\le 0)$, $Q_{-+} = P(G\le 0, C>0)$, $Q_{--} = P(G\le 0, C\le 0)$. Conditional 95% intervals are computed only inside $Q_{++}$ when $Q_{++} \ge 0.50$. Includes the frozen symmetric soft-hold short-incident upper case (80.34% at 20% bypass, 180 s).

| Bypass | Policy | Negative regime | $G_{\mathrm{TP}}$ | $C_{\mathrm{FP}}$ | $\mathrm{PPV}^*$ (%) | Quad. (++/+−/−+/−−) | Cond. 95% int. | Net @ $p=0.30$ [95% CI] |
|---|---|---|---:|---:|---:|---|---|---|
| 0% | Fixed hold (frz.) | 0 s (matched div.) | +55.31 | +10.30 | 15.70 | 0.94/0.00/0.06/0.00 | $[7.49, 58.53]$ | +9.38 $[-11.86, +29.26]$ |
| 0% | Fixed hold (frz.) | 0 s (no div.) | +55.31 | +10.30 | 15.70 | 0.95/0.00/0.05/0.00 | $[7.39, 59.73]$ | +9.38 $[-10.56, +29.32]$ |
| 0% | Fixed hold (frz.) | 120 s blockage | +55.31 | -22.13 | 0.00 | 0.34/0.61/0.02/0.03 | — | +32.09 $[-0.28, +72.61]$ |
| 0% | Fixed hold (frz.) | 180 s blockage | +55.31 | -0.77 | 0.00 | 0.10/0.85/0.01/0.04 | — | +17.14 $[-2.90, +37.35]$ |
| 0% | Soft hold sym. (frz.) | 0 s (matched div.) | -36.57 | +6.57 | None | 0.17/0.00/0.83/0.00 | — | -15.57 $[-37.17, +6.26]$ |
| 0% | Soft hold sym. (frz.) | 0 s (no div.) | -36.57 | +6.57 | None | 0.15/0.00/0.85/0.00 | — | -15.57 $[-37.43, +6.12]$ |
| 0% | Soft hold sym. (frz.) | 120 s blockage | -36.57 | -23.41 | None | 0.02/0.14/0.16/0.68 | — | +5.42 $[-29.02, +49.13]$ |
| 0% | Soft hold sym. (frz.) | 180 s blockage | -36.57 | -0.06 | None | 0.09/0.06/0.36/0.48 | — | -10.93 $[-32.66, +10.11]$ |
| 0% | Soft hold sym. (cal.) | 0 s (matched div.) | +17.13 | +6.73 | 28.19 | 0.67/0.00/0.33/0.00 | $[6.17, 78.06]$ | +0.43 $[-22.02, +23.09]$ |
| 0% | Soft hold sym. (cal.) | 0 s (no div.) | +17.13 | +6.73 | 28.19 | 0.68/0.00/0.32/0.00 | $[6.31, 79.31]$ | +0.43 $[-22.67, +22.48]$ |
| 0% | Soft hold sym. (cal.) | 120 s blockage | +17.13 | -21.89 | 0.00 | 0.24/0.43/0.12/0.21 | — | +20.46 $[-14.01, +62.70]$ |
| 0% | Soft hold sym. (cal.) | 180 s blockage | +17.13 | -0.61 | 0.00 | 0.17/0.50/0.06/0.27 | — | +5.56 $[-16.82, +27.97]$ |
| 0% | Soft hold dir. (frz.) | 0 s (matched div.) | +22.31 | +7.10 | 24.13 | 0.72/0.00/0.28/0.00 | $[6.29, 76.47]$ | +1.73 $[-21.48, +24.12]$ |
| 0% | Soft hold dir. (frz.) | 0 s (no div.) | +22.31 | +7.10 | 24.13 | 0.72/0.00/0.28/0.00 | $[6.23, 76.53]$ | +1.73 $[-21.45, +24.43]$ |
| 0% | Soft hold dir. (frz.) | 120 s blockage | +22.31 | -1.18 | 0.00 | 0.34/0.38/0.13/0.15 | — | +7.52 $[-41.64, +56.02]$ |
| 0% | Soft hold dir. (frz.) | 180 s blockage | +22.31 | -0.54 | 0.00 | 0.14/0.58/0.09/0.19 | — | +7.07 $[-16.39, +29.61]$ |
| 0% | Soft hold dir. (cal.) | 0 s (matched div.) | +45.88 | +6.89 | 13.06 | 0.89/0.00/0.11/0.00 | $[5.23, 64.06]$ | +8.94 $[-13.65, +30.72]$ |
| 0% | Soft hold dir. (cal.) | 0 s (no div.) | +45.88 | +6.89 | 13.06 | 0.88/0.00/0.12/0.00 | $[5.19, 62.64]$ | +8.94 $[-14.23, +30.91]$ |
| 0% | Soft hold dir. (cal.) | 120 s blockage | +45.88 | -1.10 | 0.00 | 0.42/0.47/0.05/0.05 | — | +14.54 $[-33.93, +64.36]$ |
| 0% | Soft hold dir. (cal.) | 180 s blockage | +45.88 | +0.38 | 0.81 | 0.58/0.31/0.10/0.01 | $[0.05, 25.64]$ | +13.50 $[-8.91, +35.69]$ |
| 20% | Fixed hold (frz.) | 0 s (matched div.) | +68.65 | +6.75 | 8.95 | 1.00/0.00/0.00/0.00 | $[4.91, 26.87]$ | +15.87 $[+0.79, +34.21]$ |
| 20% | Fixed hold (frz.) | 0 s (no div.) | +68.65 | +10.30 | 13.05 | 1.00/0.00/0.00/0.00 | $[7.21, 35.52]$ | +13.38 $[-1.66, +31.71]$ |
| 20% | Fixed hold (frz.) | 120 s blockage | +68.65 | +1.14 | 1.64 | 1.00/0.00/0.00/0.00 | $[0.62, 6.35]$ | +19.79 $[+4.84, +37.84]$ |
| 20% | Fixed hold (frz.) | 180 s blockage | +68.65 | -1.42 | 0.00 | 0.02/0.98/0.00/0.00 | — | +21.59 $[+6.32, +39.80]$ |
| 20% | Soft hold sym. (frz.) | 0 s (matched div.) | +5.74 | +5.40 | 48.46 | 0.57/0.00/0.43/0.00 | $[5.46, 76.71]$ | -2.06 $[-26.18, +21.67]$ |
| 20% | Soft hold sym. (frz.) | 0 s (no div.) | +5.74 | +6.57 | 53.40 | 0.57/0.00/0.43/0.00 | $[6.40, 77.65]$ | -2.88 $[-26.87, +21.23]$ |
| 20% | Soft hold sym. (frz.) | 120 s blockage | +5.74 | -0.37 | 0.00 | 0.07/0.50/0.05/0.37 | — | +1.98 $[-22.11, +26.04]$ |
| 20% | Soft hold sym. (frz.) | 180 s blockage | +5.74 | +23.45 | 80.34 | 0.49/0.09/0.39/0.03 | — | -14.69 $[-56.19, +20.54]$ |
| 20% | Soft hold sym. (cal.) | 0 s (matched div.) | +18.76 | +4.95 | 20.87 | 0.67/0.00/0.33/0.00 | $[4.18, 77.37]$ | +2.16 $[-23.55, +27.29]$ |
| 20% | Soft hold sym. (cal.) | 0 s (no div.) | +18.76 | +6.73 | 26.39 | 0.68/0.00/0.32/0.00 | $[5.68, 82.61]$ | +0.92 $[-23.99, +25.82]$ |
| 20% | Soft hold sym. (cal.) | 120 s blockage | +18.76 | +1.35 | 6.72 | 0.67/0.00/0.33/0.00 | $[0.93, 45.63]$ | +4.68 $[-20.68, +29.93]$ |
| 20% | Soft hold sym. (cal.) | 180 s blockage | +18.76 | -0.76 | 0.00 | 0.05/0.63/0.01/0.31 | — | +6.16 $[-18.97, +31.32]$ |
| 20% | Soft hold dir. (frz.) | 0 s (matched div.) | +22.99 | +4.91 | 17.59 | 0.75/0.00/0.25/0.00 | $[4.96, 72.14]$ | +3.46 $[-16.95, +23.18]$ |
| 20% | Soft hold dir. (frz.) | 0 s (no div.) | +22.99 | +7.10 | 23.59 | 0.76/0.00/0.24/0.00 | $[7.04, 78.55]$ | +1.93 $[-17.64, +21.55]$ |
| 20% | Soft hold dir. (frz.) | 120 s blockage | +22.99 | +1.13 | 4.69 | 0.76/0.00/0.24/0.00 | $[1.11, 34.16]$ | +6.11 $[-13.28, +25.61]$ |
| 20% | Soft hold dir. (frz.) | 180 s blockage | +22.99 | +0.55 | 2.33 | 0.66/0.11/0.16/0.07 | $[0.17, 24.37]$ | +6.51 $[-12.63, +26.08]$ |
| 20% | Soft hold dir. (cal.) | 0 s (matched div.) | +40.33 | +4.83 | 10.69 | 0.85/0.00/0.15/0.00 | $[3.89, 58.05]$ | +8.72 $[-13.95, +31.18]$ |
| 20% | Soft hold dir. (cal.) | 0 s (no div.) | +40.33 | +6.89 | 14.60 | 0.85/0.00/0.15/0.00 | $[5.35, 65.09]$ | +7.27 $[-14.85, +30.21]$ |
| 20% | Soft hold dir. (cal.) | 120 s blockage | +40.33 | +1.14 | 2.76 | 0.85/0.00/0.14/0.00 | $[0.78, 24.07]$ | +11.30 $[-10.53, +33.97]$ |
| 20% | Soft hold dir. (cal.) | 180 s blockage | +40.33 | +0.46 | 1.13 | 0.66/0.20/0.11/0.04 | $[0.09, 17.74]$ | +11.77 $[-10.89, +34.65]$ |

## Supplementary Note 4: Unrounded NGSIM gate-crossing bounds and UDOT conservation models

In the full preprocessing pipeline, vehicle admission filters rear-bumper positions onto $[L-10,\; L+60]$ m. While increasing a vehicle's length across the lower gate ($L-10$ m) can only add vehicles (preserving monotonicity), crossing the upper gate ($L+60$ m) can drop a vehicle and invert monotonicity in general. Exhaustive inspection of all **542** ambiguous-length entities across every raw 0.1-s Peachtree frame in unrounded IEEE-754 double precision ($\varepsilon = 10^{-9}$ m outward margin) recorded **0** lower-gate crossings, **0** upper-gate crossings, and **0** monotonicity violations. Accordingly, all 147/147 common cycles and the single admission-boundary cycle (rear tail at green onset $[9.124, 10.282]$ m; growth $[19.646, 20.835]$ m, zero upper-gate hit) satisfy exact outward-rounded mixed-assignment enclosures, including an independently proved union maximum upper bound.

### Table S6 | Peachtree vehicle-length ambiguity: unrounded scenarios and outward-rounded bounds

| Scenario / bound type | Universe ($n$) | $\ge 5$ m | $\ge 10$ m | Min margin (5 m / 10 m) | Max growth (m) |
|---|---:|---:|---:|---|---:|
| Global minimum length | 147 | 26 | 16 | — | 44.7181 |
| Global tie-break length | 148 | 27 | 18 | — | 44.7181 |
| Global maximum length | 148 | 27 | 18 | — | 43.8647 |
| Outward mixed bound (common) | 147 | $[26, 26]$ | $[16, 17]$ | 0.2021 m / 0.0712 m | $\le$ 44.7182 |
| Outward mixed bound (union) | 148 | $[26, 27]$ | $[16, 18]$ | boundary $\in [19.65, 20.83]$ m | $\le$ 44.7182 |

**Lankershim three-endpoint separation ($n = 246$):** 20/246 crossed the upstream boundary before red onset, 16/246 remained crossed after resumption, and 0/246 recorded a strict post-resumption first crossing. **Peachtree Intersection 5 NB (12:45–13:00):** 100 red-phase moving frames represent 25 distinct vehicles (median 8.9 s to nearest phase change).

**UDOT Signal 7181 matched-inflow mapping note:** All five conservation models (4-h constant cycle average, 108-s rolling cycle average, point-queue, Newell LTM and Godunov CTM) received the identical admitted inflow (3.864% shared cap on May 21–31; mass balance error $\le 3.67 \times 10^{-10}$). Each model converts its native state to a 10-s stop-zone occupancy proxy using its own representation (uniform density for cycle averages, capped stop-bar queue ratio for point-queue, cumulative boundary excess for Newell LTM and terminal cell density with $\Delta x_{\mathrm{eff}} = 28.96/29.72$ m for Godunov CTM), so RMSE reductions reflect both wave dynamics and state-to-occupancy mappings.

## Supplementary Note 5: Connected spillback, selection decomposition and causal-bifurcation trials

### Table S7 | Connected queue spillback vs disconnected local contact and 4 sensing tiers

Top rows show the pre-registered connected queue-spillback audit ($n = 200$ baseline episodes per city, 100 train + 100 calibration; 1,100 total runs including paired metered calibration arms). Paris triggers the pre-registered degeneracy stop ($199/200 = 99.5\%$ connected positive) and is excluded from live adaptive trials without post-hoc threshold substitution.

| City (block length) | Local $\le 25$ m | Connected $\le 25$ m | Sust. 5-s conn. | False local (/200) | Spearman $\rho$ vs $\rho_{\mathrm{crit}}$ | Cal. AUROC | Eligibility |
|---|---:|---:|---:|---:|---:|---:|---|
| SLC (402.0 m) | 71.0% | 31.5% | 30.5% | 79/200 | 0.9496 | 0.9144 | Eligible (`y_conn_25m`) |
| BCN-1875 (151.2 m) | 92.0% | 88.5% | 87.0% | 7/200 | 0.6762 | 0.7303 | Eligible (`y_conn_25m`) |
| Paris (201.9 m) | 100.0% | 99.5% | 99.5% | 1/200 | 0.4932 | stopped | Stopped (degenerate) |

*Local-contact sensing-tier comparison ($n = 720$ baseline runs, 80 test/city):* On Salt Lake City sustained 5-s local entry contact (36.3% prevalence), test AUROC rises from 0.7458 (6-m loops only) to 0.8107 (loops + blocked-lane count) and 0.8438 (full-link + blocked lanes); on 1-s local contact (72.5%), 0.5877 vs 0.7069; on entry-25-m occupancy $\ge 50\%$ (16.3%), 0.8065 vs 0.8229. On Barcelona entry occupancy $\ge 50\%$ (92.5%), AUROC is 0.4847 (loops only), 0.7685 (loops + lanes) and 0.7793 (full-link + lanes). Paris recorded 100.0% (240/240) local contact.

### Table S8 | Salt Lake City single-event replay ($n=200$): trigger-conditional $B_A$ and direct paired contrasts

| Cell | Trigger | Act % | $p_A$ | $G_A$ | $C_A$ | $B_A$ | $B_{\mathrm{naive}}$ | Gap | $\Delta$Delay/event [95% CI] |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 0% Dir. soft | Always meter | 100.0% | 30.0% | +82.02 | +12.82 | +15.64 | +15.64 | +0.00 | -15.64 $[-36.63, +4.70]$ |
| 0% Dir. soft | NoAbstain_AllNonZero | 36.5% | 71.2% | +46.50 | +25.08 | +25.91 | +54.74 | -28.83 | -9.46 $[-24.63, +5.46]$ |
| 0% Dir. soft | Static_Mondrian_1 | 24.0% | 70.8% | +59.47 | +2.62 | +41.36 | +54.36 | -13.00 | -9.93 $[-21.93, +1.42]$ |
| 0% Dir. soft | Prior-cal. prob. | 24.0% | 70.8% | +59.47 | +2.62 | +41.36 | +54.36 | -13.00 | -9.93 $[-21.93, +1.42]$ |
| 0% Dir. soft | Ref. ACI {1} | 21.5% | 74.4% | +78.17 | +2.29 | +57.59 | +57.76 | -0.17 | -12.38 $[-23.72, -2.41]$ |
| 0% Dir. soft | Cens. ACI {1} | 33.5% | 68.7% | +39.27 | +25.83 | +18.86 | +52.30 | -33.43 | -6.32 $[-20.98, +8.14]$ |
| 0% Dir. soft | Equal-rate (post-hoc) | 21.5% | 72.1% | +79.25 | +3.02 | +56.29 | +55.55 | +0.74 | -12.10 $[-23.43, -2.12]$ |
| 0% Dir. soft | Label oracle | 30.0% | 100.0% | +82.02 | — | +82.02 | +82.02 | +0.00 | -24.61 $[-43.94, -6.79]$ |
| 0% Fixed hold | Always meter | 100.0% | 30.0% | +14.01 | +20.02 | -9.81 | -9.81 | +0.00 | +9.81 $[-8.09, +27.91]$ |
| 0% Fixed hold | NoAbstain_AllNonZero | 36.5% | 71.2% | -24.20 | +67.60 | -36.69 | +4.22 | -40.91 | +13.39 $[+0.03, +28.13]$ |
| 0% Fixed hold | Static_Mondrian_1 | 24.0% | 70.8% | -33.96 | +43.58 | -36.77 | +4.09 | -40.86 | +8.82 $[-1.31, +20.22]$ |
| 0% Fixed hold | Prior-cal. prob. | 24.0% | 70.8% | -33.96 | +43.58 | -36.77 | +4.09 | -40.86 | +8.82 $[-1.31, +20.22]$ |
| 0% Fixed hold | Ref. ACI {1} | 21.5% | 74.4% | -21.08 | +54.16 | -29.54 | +5.31 | -34.85 | +6.35 $[-2.81, +16.44]$ |
| 0% Fixed hold | Cens. ACI {1} | 33.5% | 68.7% | -42.56 | +52.96 | -45.82 | +3.35 | -49.17 | +15.35 $[+2.95, +29.06]$ |
| 0% Fixed hold | Equal-rate (post-hoc) | 21.5% | 72.1% | -23.07 | +51.21 | -30.92 | +4.52 | -35.44 | +6.65 $[-2.48, +16.75]$ |
| 0% Fixed hold | Label oracle | 30.0% | 100.0% | +14.01 | — | +14.01 | +14.01 | +0.00 | -4.20 $[-19.40, +10.64]$ |
| 20% Dir. soft | Always meter | 100.0% | 30.0% | +129.89 | -0.24 | +39.14 | +39.14 | +0.00 | -39.14 $[-60.33, -18.49]$ |
| 20% Dir. soft | NoAbstain_AllNonZero | 36.5% | 71.2% | +93.06 | +23.21 | +59.61 | +92.60 | -32.98 | -21.76 $[-37.26, -7.05]$ |
| 20% Dir. soft | Static_Mondrian_1 | 24.0% | 70.8% | +92.35 | +28.41 | +57.13 | +92.08 | -34.95 | -13.71 $[-25.45, -3.70]$ |
| 20% Dir. soft | Prior-cal. prob. | 24.0% | 70.8% | +92.35 | +28.41 | +57.13 | +92.08 | -34.95 | -13.71 $[-25.45, -3.70]$ |
| 20% Dir. soft | Ref. ACI {1} | 21.5% | 74.4% | +102.50 | +35.96 | +67.08 | +96.73 | -29.65 | -14.42 $[-25.95, -4.52]$ |
| 20% Dir. soft | Cens. ACI {1} | 33.5% | 68.7% | +103.96 | +42.51 | +58.05 | +89.26 | -31.21 | -19.45 $[-33.90, -5.69]$ |
| 20% Dir. soft | Equal-rate (post-hoc) | 21.5% | 72.1% | +104.16 | +33.05 | +65.87 | +93.71 | -27.85 | -14.16 $[-25.70, -4.23]$ |
| 20% Dir. soft | Label oracle | 30.0% | 100.0% | +129.89 | — | +129.89 | +129.89 | +0.00 | -38.97 $[-56.86, -22.54]$ |
| 20% Fixed hold | Always meter | 100.0% | 30.0% | +66.25 | +12.80 | +10.92 | +10.92 | +0.00 | -10.92 $[-30.57, +8.27]$ |
| 20% Fixed hold | NoAbstain_AllNonZero | 36.5% | 71.2% | +35.98 | +20.27 | +19.80 | +43.51 | -23.72 | -7.23 $[-21.16, +6.44]$ |
| 20% Fixed hold | Static_Mondrian_1 | 24.0% | 70.8% | +50.93 | +4.79 | +34.68 | +43.20 | -8.52 | -8.32 $[-18.25, +0.94]$ |
| 20% Fixed hold | Prior-cal. prob. | 24.0% | 70.8% | +50.93 | +4.79 | +34.68 | +43.20 | -8.52 | -8.32 $[-18.25, +0.94]$ |
| 20% Fixed hold | Ref. ACI {1} | 21.5% | 74.4% | +58.42 | +4.81 | +42.24 | +46.03 | -3.79 | -9.08 $[-18.88, +0.07]$ |
| 20% Fixed hold | Cens. ACI {1} | 33.5% | 68.7% | +41.06 | +25.83 | +20.09 | +41.48 | -21.38 | -6.73 $[-19.28, +5.53]$ |
| 20% Fixed hold | Equal-rate (post-hoc) | 21.5% | 72.1% | +58.92 | +5.79 | +40.86 | +44.19 | -3.33 | -8.79 $[-18.59, +0.41]$ |
| 20% Fixed hold | Label oracle | 30.0% | 100.0% | +66.25 | — | +66.25 | +66.25 | +0.00 | -19.88 $[-35.37, -4.97]$ |

**Direct paired policy contrasts on the same 200 Salt Lake City single events (veh-h/event, paired bootstrap 95% CI, Wilcoxon $P$):**

| Cell | Always − Ref. ACI {1} | Always − Cens. ACI {1} | Always − Prior-cal. | Ref. − Cens. ACI {1} |
|---|---|---|---|---|
| 0% Dir. soft | -3.25 $[-21.08, +14.23]$ ($P=0.00395$) | -9.32 $[-24.50, +5.08]$ ($P=0.000687$) | -5.71 $[-22.78, +11.29]$ ($P=0.00905$) | -6.06 $[-16.41, +2.51]$ ($P=0.812$) |
| 0% Fixed hold | +3.46 $[-11.65, +18.39]$ ($P=0$) | -5.54 $[-18.25, +6.61]$ ($P=0$) | +0.98 $[-13.40, +15.44]$ ($P=0$) | -9.00 $[-18.86, -1.23]$ ($P=0.0839$) |
| 20% Dir. soft | -24.72 $[-43.30, -7.35]$ ($P=0.0968$) | -19.69 $[-35.80, -5.00]$ ($P=0.00702$) | -25.43 $[-43.79, -8.21]$ ($P=0.179$) | +5.02 $[-4.01, +14.55]$ ($P=0.208$) |
| 20% Fixed hold | -1.84 $[-18.87, +14.46]$ ($P=0$) | -4.19 $[-19.56, +10.27]$ ($P=0$) | -2.60 $[-19.53, +13.76]$ ($P=2e-06$) | -2.35 $[-10.58, +5.40]$ ($P=0.439$) |

### Table S9 | Simultaneous max-$|t|$ studentized 95% CIs for Salt Lake City movement classes ($n=200$)

| Cell & trigger ($c_{0.95}$) | Movement class | $\Delta$Delay (veh-h) | Marginal 95% CI | Simultaneous 95% CI | $P_{\mathrm{raw}}$ | $P_{\mathrm{Holm}}$ |
|---|---|---:|---|---|---:|---:|
| 0% Dir. ref. {1} (2.28) | Critical cross | -0.653 | $[-1.698, +0.310]$ | $[-1.831, +0.525]$ | 0.02827 | 0.07697 |
| 0% Dir. ref. {1} (2.28) | Downstream cross | -0.415 | $[-1.243, +0.387]$ | $[-1.368, +0.537]$ | 0.04892 | 0.07697 |
| 0% Dir. ref. {1} (2.28) | Main affected | -3.963 | $[-8.148, -0.029]$ | $[-8.694, +0.767]$ | 0.02566 | 0.07697 |
| 0% Dir. ref. {1} (2.28) | Main opposing | -4.453 | $[-7.746, -1.470]$ | $[-8.095, -0.812]$ | 0.005784 | 0.02313 |
| 0% Dir. ref. {1} (2.28) | Upstream cross | -2.897 | $[-5.028, -1.040]$ | $[-5.222, -0.571]$ | 2.83e-06 | 1.415e-05 |
| 20% Dir. always (2.36) | Bypass diverted | -0.019 | $[-0.338, +0.284]$ | $[-0.396, +0.358]$ | 6e-07 | 2.98e-06 |
| 20% Dir. always (2.36) | Critical cross | -3.406 | $[-5.665, -1.312]$ | $[-6.016, -0.795]$ | 0.003947 | 0.01184 |
| 20% Dir. always (2.36) | Downstream cross | -2.871 | $[-4.592, -1.288]$ | $[-4.878, -0.864]$ | 0.2034 | 0.2034 |
| 20% Dir. always (2.36) | Main affected | -14.785 | $[-22.960, -7.009]$ | $[-24.444, -5.127]$ | 0.05576 | 0.1115 |
| 20% Dir. always (2.36) | Main opposing | -10.573 | $[-16.355, -5.081]$ | $[-17.398, -3.747]$ | 0.0008171 | 0.003269 |
| 20% Dir. always (2.36) | Upstream cross | -7.484 | $[-10.950, -4.186]$ | $[-11.535, -3.433]$ | 0 | 0 |

### Table S10 | Static replay holdout-probing frontier on Salt Lake City (1,000 Monte Carlo draws)

Brackets show **5th–95th percentile Monte Carlo variation** over probe draws on the fixed 200-event catalog, not population 95% confidence intervals. At $q = 100\%$, every alert is probed (zero actuations), so delay change relative to fixed timing is identically $0.00$ veh-h.

| Weighting | Probe $q$ | Alert $\{1\}$ % | Acted % | Neg. cov. % [5–95th MC] | Surge pos. cov. % | 0% Dir. $\Delta$veh-h | 20% Dir. $\Delta$veh-h |
|---|---:|---:|---:|---|---:|---:|---:|
| Unweighted ($w=1$) | 0% | 33.5% | 33.5% | 81.4% $[81.4, 81.4]$ | 90.0% | -6.32 | -19.45 |
| Unweighted ($w=1$) | 5% | 32.8% | 31.2% | 81.9% $[81.4, 82.9]$ | 90.0% | -6.64 | -18.38 |
| Unweighted ($w=1$) | 10% | 32.3% | 29.1% | 82.4% $[81.4, 83.6]$ | 90.0% | -6.67 | -17.31 |
| Unweighted ($w=1$) | 15% | 31.8% | 27.1% | 82.8% $[81.4, 84.3]$ | 90.0% | -6.58 | -16.09 |
| Unweighted ($w=1$) | 20% | 31.5% | 25.2% | 83.3% $[82.1, 85.0]$ | 90.0% | -6.38 | -15.05 |
| Unweighted ($w=1$) | 30% | 30.9% | 21.6% | 84.4% $[82.9, 86.4]$ | 90.0% | -5.95 | -12.98 |
| Unweighted ($w=1$) | 50% | 29.1% | 14.5% | 86.7% $[84.3, 89.3]$ | 90.0% | -5.00 | -8.94 |
| Unweighted ($w=1$) | 100% | 21.5% | 0.0% | 92.1% $[92.1, 92.1]$ | 90.0% | +0.00 | +0.00 |
| HT-IPW ($w=1/q$) | 0% | 33.5% | 33.5% | 81.4% $[81.4, 81.4]$ | 90.0% | -6.32 | -19.45 |
| HT-IPW ($w=1/q$) | 5% | 25.8% | 24.6% | 85.9% $[81.4, 92.2]$ | 87.9% | -6.09 | -15.09 |
| HT-IPW ($w=1/q$) | 10% | 21.9% | 19.7% | 88.8% $[81.4, 95.0]$ | 88.6% | -5.94 | -12.41 |
| HT-IPW ($w=1/q$) | 15% | 22.2% | 18.8% | 90.0% $[82.1, 95.7]$ | 88.2% | -7.41 | -13.51 |
| HT-IPW ($w=1/q$) | 20% | 21.8% | 17.5% | 90.1% $[84.3, 95.0]$ | 88.5% | -6.06 | -10.80 |
| HT-IPW ($w=1/q$) | 30% | 22.2% | 15.5% | 90.8% $[85.7, 94.3]$ | 88.7% | -6.81 | -11.10 |
| HT-IPW ($w=1/q$) | 50% | 22.0% | 11.0% | 91.2% $[87.9, 93.6]$ | 89.1% | -5.18 | -7.58 |
| HT-IPW ($w=1/q$) | 100% | 21.5% | 0.0% | 92.1% $[92.1, 92.1]$ | 90.0% | +0.00 | +0.00 |

### Table S11 | Barcelona municipal-count-scaled blockages ($n=100$) by blocked-lane count

| Bypass | Blocked lanes ($n$) | Base (veh-h) | No-hold % [CI] | Fixed hold % [CI] | Soft hold % [CI] | Grégoire exact % [CI] |
|---|---|---:|---|---|---|---|
| 0% | 2L of 4 (18) | 160.28 | +12.99% $[+6.46, +19.59]$ | +12.15% $[+5.92, +18.80]$ | -10.24% $[-12.39, -7.64]$ | +1.10% $[-1.51, +3.97]$ |
| 0% | 3L of 4 (41) | 182.32 | +7.29% $[+2.82, +12.24]$ | +2.70% $[-0.69, +6.55]$ | -8.75% $[-10.62, -6.55]$ | -1.73% $[-3.46, +0.06]$ |
| 0% | 4L of 4 (41) | 199.49 | +11.05% $[+6.06, +16.10]$ | +5.45% $[+0.82, +10.31]$ | -2.88% $[-7.17, +1.94]$ | +0.53% $[-1.40, +2.37]$ |
| 20% | 2L of 4 (18) | 153.85 | +8.98% $[+2.67, +15.56]$ | +10.23% $[+3.81, +17.04]$ | -5.30% $[-7.64, -2.57]$ | +1.07% $[-0.78, +3.08]$ |
| 20% | 3L of 4 (41) | 172.03 | +5.40% $[+0.86, +10.44]$ | +3.09% $[-0.35, +7.00]$ | -4.54% $[-6.80, -1.92]$ | +0.04% $[-1.87, +2.03]$ |
| 20% | 4L of 4 (41) | 187.90 | +11.36% $[+6.38, +16.59]$ | +5.98% $[+1.28, +11.05]$ | -0.59% $[-4.12, +3.79]$ | +0.52% $[-1.11, +2.18]$ |

### Table S12 | Developmental live shifts (1,152 shifts; 960 exogenous slots; $n=6$ independent calibration histories)

Re-evaluated strictly at the independent adaptive-history unit ($n = 6$ trajectories per stratum, $t_5$ 95% CIs; 8 sequential 110-min shifts share one calibration trajectory while traffic is reinitialized across shift boundaries). Because this batch used capped finite-sample quantiles and local contact / occupancy thresholds during iterative revision, it is classified as developmental validation alongside the pre-registered causal-bifurcation trial in Table S13.

| Stratum | Arm | Shift $\Delta$veh-h | $t_5$ 95% CI ($n=6$) | Shift % | Exact Wilc. $P$ | Unmet. disagree | Neg. cov. (real. / IPW / base) |
|---|---|---:|---|---:|---:|---|---|
| SLC 0% | Always meter | -740.1 | $[-1480.1, -0.2]$ | -43.83% | 0.0625 | 0/0 | NA / NA / 100.0% |
| SLC 0% | Prior-cal. prob. | -70.3 | $[-129.4, -11.3]$ | -4.16% | 0.0625 | 11/222 | 100.0% / 100.0% / 97.6% |
| SLC 0% | Cap. ACI (cens.) | -44.5 | $[-380.4, +291.4]$ | -2.64% | 0.6875 | 14/213 | 100.0% / 100.0% / 95.1% |
| SLC 0% | Cap. ACI + IPW15 | -21.5 | $[-353.9, +310.9]$ | -1.27% | 1.0000 | 11/218 | 100.0% / 100.0% / 97.6% |
| SLC 0% | Label oracle | -702.7 | $[-1446.5, +41.2]$ | -41.62% | 0.0625 | 24/41 | 100.0% / 100.0% / 95.1% |
| SLC 20% | Always meter | -605.2 | $[-1026.5, -183.8]$ | -31.23% | 0.0312 | 0/0 | NA / NA / 95.1% |
| SLC 20% | Prior-cal. prob. | -226.7 | $[-545.0, +91.7]$ | -11.70% | 0.1562 | 18/210 | 100.0% / 100.0% / 98.4% |
| SLC 20% | Cap. ACI (cens.) | -158.8 | $[-619.4, +301.8]$ | -8.20% | 0.3125 | 29/199 | 100.0% / 100.0% / 96.7% |
| SLC 20% | Cap. ACI + IPW15 | -143.7 | $[-607.4, +319.9]$ | -7.42% | 0.5625 | 26/203 | 100.0% / 100.0% / 96.7% |
| SLC 20% | Label oracle | -536.6 | $[-928.1, -145.0]$ | -27.69% | 0.0312 | 26/61 | 100.0% / 100.0% / 98.4% |
| BCN 0% | Always meter | -153.5 | $[-172.9, -134.1]$ | -18.79% | 0.0312 | 0/0 | NA / NA / NA |
| BCN 0% | Prior-cal. prob. | -146.7 | $[-167.6, -125.9]$ | -17.96% | 0.0312 | 0/28 | NA / NA / NA |
| BCN 0% | Cap. ACI (cens.) | -146.7 | $[-167.6, -125.9]$ | -17.96% | 0.0312 | 0/28 | NA / NA / NA |
| BCN 0% | Cap. ACI + IPW15 | -133.6 | $[-170.5, -96.8]$ | -16.36% | 0.0312 | 0/54 | NA / NA / NA |
| BCN 0% | Label oracle | -153.5 | $[-172.9, -134.1]$ | -18.79% | 0.0312 | 0/0 | NA / NA / NA |
| Paris 0% | Always meter | +22.9 | $[-6.1, +52.0]$ | +2.30% | 0.1562 | 0/0 | NA / NA / 40.5% |
| Paris 0% | Prior-cal. prob. | +45.0 | $[-12.0, +102.1]$ | +4.52% | 0.0938 | 16/56 | 100.0% / 100.0% / 40.5% |
| Paris 0% | Cap. ACI (cens.) | +45.0 | $[-12.0, +102.1]$ | +4.52% | 0.0938 | 16/56 | 100.0% / 100.0% / 40.5% |
| Paris 0% | Cap. ACI + IPW15 | +39.4 | $[-12.6, +91.3]$ | +3.95% | 0.0938 | 28/105 | 85.1% / 46.2% / 42.9% |
| Paris 0% | Label oracle | +34.5 | $[+4.5, +64.5]$ | +3.46% | 0.0625 | 12/42 | 63.3% / 100.0% / 45.2% |

### Table S13 | Pre-registered causal-bifurcation trial ($n = 20$ independent adaptive histories per stratum)

Total shift simulations: **1,680** (1,680 unique shift keys, 960 exogenous disruption slots, 6,720 policy-replicated event records). Within each 90-min (5,400-s) shift, traffic and signal states carry over across 4 overlapping blockages (900-s spacing vs 1,200-s label horizon); across the 4 shifts of a trajectory, only calibration state persists while traffic is reinitialized. Safety totals: 0 teleports, 0 collisions, 0 safety violations, 0 demand mismatches.

| Stratum (cal $n_0$) | Arm | Alert / Act % (probed) | Empty % | Neg. cov. twin / base | Shift $\Delta$veh-h [$t_{19}$ 95% CI] | Shift % | Wilc. $P$ | Wins (/20) |
|---|---|---|---:|---|---|---:|---:|---:|
| SLC 0% (59) | Always meter | 58.8 / 100.0 (0) | 0.0% | — / 66.2% | -233.77 $[-436.49, -31.04]$ | -22.70% | 0.02664 | 14/20 |
| SLC 0% (59) | Ex-ante net ben. | 59.1 / 97.8 (0) | 0.0% | — / 66.2% | -225.09 $[-426.57, -23.59]$ | -21.86% | 0.02958 | 14/20 |
| SLC 0% (59) | Prior-cal. prob. | 59.1 / 59.1 (0) | 0.0% | — / 66.2% | -203.08 $[-364.28, -41.88]$ | -19.72% | 0.02148 | 15/20 |
| SLC 0% (59) | Aug. ACI (cens.) | 59.1 / 59.1 (0) | 0.0% | — / 66.2% | -203.08 $[-364.28, -41.88]$ | -19.72% | 0.02148 | 15/20 |
| SLC 0% (59) | Aug. ACI + IPW20 | 54.4 / 44.1 (33) | 0.0% | 71.5% / 68.2% | -154.56 $[-272.12, -37.01]$ | -15.01% | 0.008308 | 15/20 |
| SLC 0% (59) | Cap. ACI + IPW20 | 57.8 / 47.5 (33) | 0.0% | 70.1% / 67.5% | -156.07 $[-272.71, -39.42]$ | -15.15% | 0.00639 | 15/20 |
| SLC 20% (59) | Always meter | 54.7 / 100.0 (0) | 0.0% | — / 63.8% | -119.36 $[-315.33, +76.61]$ | -13.30% | 0.1769 | 14/20 |
| SLC 20% (59) | Ex-ante net ben. | 55.6 / 53.1 (0) | 0.0% | — / 66.5% | +61.50 $[-118.85, +241.84]$ | +6.85% | 0.7012 | 11/20 |
| SLC 20% (59) | Prior-cal. prob. | 55.9 / 55.9 (0) | 0.0% | — / 66.5% | +78.66 $[-93.88, +251.20]$ | +8.76% | 0.5459 | 11/20 |
| SLC 20% (59) | Aug. ACI (cens.) | 55.9 / 55.9 (0) | 0.0% | — / 66.5% | +78.66 $[-93.88, +251.20]$ | +8.76% | 0.5459 | 11/20 |
| SLC 20% (59) | Aug. ACI + IPW20 | 48.8 / 40.6 (26) | 0.0% | 76.4% / 73.0% | +24.17 $[-115.39, +163.72]$ | +2.69% | 0.8695 | 11/20 |
| SLC 20% (59) | Cap. ACI + IPW20 | 52.8 / 43.8 (29) | 0.0% | 74.5% / 70.4% | +13.86 $[-123.76, +151.49]$ | +1.54% | 1 | 10/20 |
| BCN 0% (11) | Always meter | 65.6 / 100.0 (0) | 0.0% | — / 100.0% | -93.16 $[-106.71, -79.60]$ | -14.52% | 2e-06 | 20/20 |
| BCN 0% (11) | Ex-ante net ben. | 65.6 / 100.0 (0) | 0.0% | — / 100.0% | -93.16 $[-106.71, -79.60]$ | -14.52% | 2e-06 | 20/20 |
| BCN 0% (11) | Prior-cal. prob. | 64.7 / 64.7 (0) | 0.0% | — / 100.0% | -56.35 $[-73.29, -39.41]$ | -8.78% | 2.7e-05 | 18/20 |
| BCN 0% (11) | Aug. ACI (cens.) | 64.7 / 64.7 (0) | 0.0% | — / 100.0% | -56.35 $[-73.29, -39.41]$ | -8.78% | 2.7e-05 | 18/20 |
| BCN 0% (11) | Aug. ACI + IPW20 | 65.0 / 51.2 (44) | 0.0% | 100.0% / 100.0% | -42.40 $[-57.42, -27.38]$ | -6.61% | 0.00021 | 19/20 |
| BCN 0% (11) | Cap. ACI + IPW20 | 65.0 / 51.2 (44) | 0.0% | 100.0% / 100.0% | -42.40 $[-57.42, -27.38]$ | -6.61% | 0.00021 | 19/20 |

**Direct paired policy contrasts and exact twin probe-cost decomposition ($n = 20$ histories, veh-h/shift):**

| Stratum | Total (Aug. IPW20 − Cens.) [$t_{19}$ CI] | Direct twin probe cost | Residual downstream cascade | Aug. − Cap. IPW20 [$t_{19}$ CI] | Always − Ex-ante [$t_{19}$ CI] |
|---|---|---:|---:|---|---|
| SLC 0% | +48.52 $[-58.85, +155.88]$ | +1.25 | +47.27 | +1.50 $[-0.67, +3.67]$ | -8.68 $[-34.62, +17.26]$ |
| SLC 20% | -54.49 $[-175.41, +66.42]$ | +3.04 | -57.54 | +10.30 $[-14.41, +35.02]$ | -180.86 $[-313.58, -48.14]$ |
| BCN 0% | +13.96 $[+6.42, +21.49]$ | +2.65 | +11.31 | +0.00 $[+0.00, +0.00]$ | +0.00 $[+0.00, +0.00]$ |

## Supplementary Note 6: Global 40-city OpenStreetMap spacing context

These static street-network measurements provide geometric boundary context across 40 urban cores ($4.0 \times 4.0$ km local equirectangular $\cos(\mathrm{lat})$ projection, motorway and ramp links excluded, 40–1,500 m length truncation); they are not 40-city microscopic control validations. Across all 40 networks (132,590 arterial segments, of which **103,929 [78.38%]** carry legal one-way or roundabout directionality), boundary clipping executes 2,398 endpoint operations on **2,393** unique arterial segments. Importantly, enforcing OSM `oneway` travel legality yields **14,204** ordered directed signal-to-signal links across **40/40** cities (city median **162.1 m**, pooled **137.1 m**; counts $<140$ / $140\text{–}260$ / $\ge 260$ m: $12 / 23 / 5$), compared with 11,761 undirected geometric chains (city median 164.8 m). Moreover, collapsing redundant degree-2 geometry vertices before evaluating cluster-induced weakly connected components (WCC) reduces extra components by **84.8%** from **5,941** (unsimplified vertex-induced diagnostic) to **902** (simplified Boeing WCC), closely matching the **911** components produced by the 40-m full-graph path rule (difference: 9 components, or 0.99%). Neither metric certifies physical grade-separated overpasses.

<!-- SIFIG:S1|figures_v12/FigS1_osm40.pdf -->
**Supplementary Fig. S1 | Global 40-city OpenStreetMap arterial spacing and graph-simplification context.** **a**, Spatial distribution of 40 sampled $4 \times 4$ km urban cores colored by median major-arterial spacing ($L_{\mathrm{major}}$); navy halos mark the three simulated corridors (Salt Lake City, Paris and Barcelona). **b**, Sensitivity of city median spacing to intersection definition: all arterial crossings ($L_{\mathrm{all}}$), unbranched signal links ($L_{\mathrm{sig}}$), legally one-way-directed signal chains ($L_{\mathrm{sig,dir}}$, 14,204 ordered links, city median 162.1 m), and major crossings ($L_{\mathrm{major}}$). **c**, Top: collapsing redundant degree-2 vertices cuts extra cluster-induced WCC components from 5,941 to 902 (−84.8%), aligning with the 40-m full-graph path rule (911). Bottom: equal-weighted regional city shares across descriptive spacing bins ($<140$, $140\text{–}260$, $\ge 260$ m).

### Table S14 | Complete 40-city quad-scale spacing, one-way share and WCC consolidation audit

| City | Region | $L_{\mathrm{all}}$ (m) | $L_{\mathrm{sig,dir}}$ (m, $n$) | $L_{\mathrm{major}}$ (m) | Oneway % | Path-40 | Simp. WCC | Raw WCC |
|---|---|---:|---|---:|---:|---:|---:|---:|
| Salt Lake City | North America | 219.5 | 221.2 (263) | 473.2 | 59.5% | 3 | 3 | 105 |
| New York | North America | 80.0 | 80.4 (1088) | 200.0 | 87.8% | 29 | 29 | 170 |
| Chicago | North America | 124.5 | 130.1 (862) | 137.9 | 72.3% | 22 | 22 | 161 |
| Los Angeles | North America | 176.6 | 201.7 (409) | 458.1 | 5.7% | 1 | 1 | 18 |
| Phoenix | North America | 200.7 | 231.8 (175) | 323.1 | 55.3% | 21 | 21 | 32 |
| Houston | North America | 101.1 | 101.6 (477) | 102.2 | 81.8% | 2 | 2 | 126 |
| Toronto | North America | 180.8 | 189.7 (548) | 293.7 | 37.4% | 2 | 2 | 53 |
| San Francisco | North America | 132.7 | 139.1 (731) | 192.8 | 80.0% | 34 | 32 | 122 |
| Atlanta | North America | 156.1 | 172.8 (268) | 190.1 | 46.6% | 4 | 4 | 14 |
| Boston | North America | 126.9 | 142.5 (735) | 154.5 | 71.7% | 20 | 20 | 467 |
| Paris | Europe | 107.2 | 113.1 (475) | 181.9 | 66.5% | 17 | 17 | 154 |
| Barcelona | Europe | 108.2 | 127.4 (560) | 185.6 | 92.1% | 28 | 28 | 233 |
| London | Europe | 95.1 | 92.2 (662) | 145.5 | 62.1% | 31 | 31 | 594 |
| Berlin | Europe | 149.7 | 165.3 (302) | 269.7 | 76.9% | 20 | 20 | 223 |
| Madrid | Europe | 126.8 | 115.4 (365) | 273.1 | 92.4% | 60 | 60 | 223 |
| Rome | Europe | 128.2 | 162.1 (113) | 152.7 | 90.2% | 14 | 13 | 113 |
| Amsterdam | Europe | 143.0 | 228.8 (121) | 168.4 | 86.0% | 8 | 9 | 106 |
| Milan | Europe | 140.9 | 162.2 (205) | 181.5 | 89.9% | 24 | 24 | 165 |
| Munich | Europe | 179.9 | 206.8 (303) | 312.6 | 72.5% | 11 | 9 | 182 |
| Vienna | Europe | 130.9 | 150.7 (357) | 169.9 | 85.9% | 15 | 15 | 229 |
| Tokyo | Asia | 127.9 | 146.1 (595) | 225.8 | 92.8% | 65 | 63 | 237 |
| Seoul | Asia | 452.7 | 720.1 (25) | 595.4 | 72.2% | 2 | 2 | 17 |
| Beijing | Asia | 262.9 | 362.2 (40) | 339.7 | 98.8% | 8 | 8 | 24 |
| Shanghai | Asia | 190.5 | 208.4 (267) | 311.5 | 80.2% | 29 | 29 | 41 |
| Singapore | Asia | 195.1 | 233.9 (242) | 228.5 | 99.0% | 10 | 10 | 18 |
| Hong Kong | Asia | 129.3 | 179.9 (130) | 170.9 | 70.7% | 17 | 17 | 131 |
| Taipei | Asia | 162.4 | 168.0 (423) | 401.5 | 95.6% | 63 | 67 | 188 |
| Osaka | Asia | 110.9 | 125.3 (670) | 372.2 | 76.0% | 57 | 55 | 126 |
| Bangkok | Asia | 321.8 | 620.0 (33) | 324.4 | 88.6% | 14 | 13 | 28 |
| Shenzhen | Asia | 213.4 | 260.9 (132) | 461.7 | 98.9% | 14 | 14 | 115 |
| Mexico City | Latin America | 153.5 | 157.1 (320) | 281.0 | 98.3% | 57 | 57 | 128 |
| Buenos Aires | Latin America | 124.3 | 128.3 (493) | 177.0 | 85.1% | 18 | 18 | 57 |
| São Paulo | Latin America | 137.1 | 143.6 (389) | 332.5 | 84.6% | 64 | 64 | 108 |
| Bogotá | Latin America | 149.6 | 164.9 (265) | 446.6 | 97.1% | 24 | 24 | 203 |
| Cairo | Africa | 184.3 | 204.2 (24) | 277.3 | 96.0% | 6 | 5 | 36 |
| Nairobi | Africa | 236.4 | 78.8 (4) | 279.9 | 91.7% | 1 | 1 | 69 |
| Johannesburg | Africa | 265.0 | 261.9 (72) | 1022.2 | 100.0% | 21 | 21 | 24 |
| Melbourne | Oceania | 113.0 | 161.1 (417) | 198.0 | 93.9% | 52 | 50 | 423 |
| Sydney | Oceania | 120.7 | 125.1 (329) | 187.7 | 69.7% | 13 | 13 | 222 |
| Auckland | Oceania | 137.5 | 154.8 (315) | 211.2 | 43.9% | 10 | 9 | 256 |

## Supplementary Note 7: Additional sensitivity benchmarks and simulation safety summary

1. **Earlier one-sided 40-shift sensitivity (720 runs, 0 collisions):** Applies a one-sided negative-exclusion update ($\alpha_{0,\mathrm{live}} \in [0.005, 0.50]$, $\gamma = 0.02$, updated only on matured un-metered $Y=0$ events across 3 non-overlapping blockages per 90-min shift). Under 0%-bypass directional soft hold, live triggering changed delay by $-164.54$ veh-h/shift (95% CI $[-334.60, -30.52]$, $-18.4\%$) vs Always-Meter $-107.49$ ($[-366.29, +157.06]$). At 20% bypass, live triggering gave $-134.67$ ($[-309.29, -6.99]$, $-14.5\%$) vs Always-Meter $-236.94$ ($[-531.97, +54.45]$).
2. **Exogenous-alert multi-event stress test (1,000 runs):** Samples exogenous confusion labels from the California archive without same-clock local feature prediction (100 paired 90-min shifts $\times$ 5 triggers $\times$ 2 bypass levels). Expressed strictly per shift: 20%-bypass fixed hold $-11.38$ veh-h/shift (95% CI $[-67.62, +43.51]$; $-3.79$ veh-h/alert) versus 0%-bypass $+42.46$ ($[+2.39, +111.16]$).
3. **Exploratory Barcelona severe-saturation threshold note:** On the 1,874.9 veh h$^{-1}$ Barcelona catalog, 95% of test episodes crossed $\rho_{\mathrm{crit}} \ge 0.65$; using the training-split 70th percentile ($\rho_{\mathrm{crit}} \ge 0.9737$) yielded exploratory single-event test AUROC 0.7359. Table S7 instead evaluates the unadjusted physical connected queue-spillback endpoint across all three cities.

### Table S15 | Summary of microscopic simulation suites and physical safety indicators

Across all suites below, vehicles are never teleported (`time-to-teleport = -1`) and minimum/maximum green and intergreen constraints are enforced inside the controller at every 1-s step. Exact run manifests and cryptographic archive digests are deposited separately in the repository provenance archive.

| Suite | Role | Shift / event runs | Teleports | Collision warnings | Signal-safety violations |
|---|---|---:|---:|---:|---:|
| Pressure & break-even precision (3 cities) | Primary static | 1,600 | 0 | 6 | 0 |
| Salt Lake City same-clock replay ($n=200$) | Primary static | 3,100 | 0 | 4 | 0 |
| Paris & Barcelona same-clock transfer + core 360-s | Primary static | 3,120 | 0 | 0 | 0 |
| Barcelona single-factor $2\times 2$ factorial | Primary static | 800 | 0 | 0 | 0 |
| 3-city local contact & 4 sensing tiers | Primary static | 720 | 0 | 0 | 0 |
| Developmental 2-sided shifts ($n=6$ histories) | Developmental | 1,152 | 0 | 0 | 0 |
| Pre-registered connected-endpoint calibration | Pre-registered | 1,100 | 0 | 0 | 0 |
| Pre-registered causal-bifurcation shifts ($n=20$ histories) | Pre-registered | 1,680 | 0 | 0 | 0 |
| Earlier one-sided 40-shift sensitivity | Sensitivity | 720 | 0 | 0 | 0 |
| Exogenous-alert stress test | Sensitivity | 1,000 | 0 | 0 | 0 |
| **Total (excl. auxiliary exogenous stress test)** | — | **13,992** | **0** | **10** | **0** |
