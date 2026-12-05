# Supplementary Information: Physical, informational and control limits on urban traffic disruption waves

## Supplementary Note 1: Two-front kinematic theorems, signalized secant bounds and Lean 4 formalization

### 1.1 Open-interval arrival versus zero-measure grazing

Consider a uniform road link with incoming flow $q_{\mathrm{in}} > 0$, incoming density $k_{\mathrm{in}} > 0$, queued density $k_b > k_{\mathrm{in}}$, queue-growth front speed $s = q_{\mathrm{in}}/(k_b - k_{\mathrm{in}}) > 0$, and upstream-moving release-wave speed $w > s$ triggered when a blockage of duration $\Delta > 0$ reopens at $t_c = t_0 + \Delta$. For any initial standing queue $x_0 \ge 0$, the queue tail and release wave evolve as

$$x_q(t) = x_0 + s(t - t_0), \qquad x_r(t) = w(t - t_c).$$

Their intersection occurs at $t^* = t_c + (x_0 + s\Delta)/(w - s)$ and maximum upstream reach [18]

$$x^* = \frac{x_0 + s\Delta}{1 - s/w}.$$

An upstream junction at distance $L > 0$ is first reached at $t_{\mathrm{reach}} = t_0 + (L - x_0)/s$ (for $L > x_0$) and cleared at $t_{\mathrm{clr}} = t_c + L/w$. The contact duration is therefore

$$\tau_{\mathrm{obs}} = t_{\mathrm{clr}} - t_{\mathrm{reach}} = \frac{x_0 + s\Delta - L(1 - s/w)}{s}.$$

Thus $\tau_{\mathrm{obs}} > 0$ (strict open-interval disruption at the upstream junction) if and only if $L < x^*$ (equivalently $\Psi = (x_0 + s\Delta)/[L(1 - s/w)] > 1$), whereas $L = x^*$ produces a zero-measure grazing point ($\tau_{\mathrm{obs}} = 0$). When $x_0 = 0$ and $\Phi = s\Delta/L$, the post-reopening shadow wedge corresponds to $1 - s/w < \Phi < 1$, where $t_{\mathrm{reach}} > t_c$ yet $\tau_{\mathrm{obs}} > 0$.

### 1.2 Signalized secant bound and demand-coupled non-monotonicity

When the release wave traverses signalized intersections with cycle $C$, green time $g = \gamma C$, and red time $r = (1 - \gamma)C$, discharge pauses during every red phase and resumes across green phases. Tracking the piecewise front across $N$ complete cycles establishes that the cycle-averaged secant speed $\bar{w}_{\mathrm{sec}}$ satisfies $\bar{w}_{\mathrm{sec}} < \gamma w$ strictly whenever intermediate red-phase queue accumulation occurs, with exact secant bounds verified algebraically on signalized regimes (`[1.9491, 2.4951]` m s$^{-1}$ for canonical arterial parameters). Furthermore, when arrival demand couples to red-phase queue re-accumulation, the dimensionless ratio $s/\bar{w}_{\mathrm{sec}}$ is not guaranteed monotone in demand (proven via an explicit rational counterexample where $s/\bar{w}_{\mathrm{sec}}$ drops from $9/17$ to $67/1287$).

### 1.3 Scope of machine-checked Lean 4 theorems

The file `formal_proofs/CascadeWaveTheorems.lean` compiles under Lean 4 with zero unproven assumptions (`sorry`) and zero custom axioms, machine-checking 18 theorems spanning five groups:

| Group | Theorems | Mathematical property formally checked |
|---|---|---|
| Kinematic reach & shadow wedge | `theorem_1a`–`theorem_1d` | Exact intersection $x^*$, open-interval contact $\tau_{\mathrm{obs}} > 0 \iff L < x^*$, grazing $\tau_{\mathrm{obs}} = 0$, arbitrary $x_0 \ge 0$ generalization |
| Signalized secant bounds | `theorem_2a`–`theorem_2c` | Strict upper bound $\bar{w}_{\mathrm{sec}} < \gamma w$, exact secant interval, non-monotonicity counterexample |
| Resolution aliasing | `theorem_3` | Coarse temporal aggregation washout identity for brief queue-arrival events |
| Finite-horizon conservation & pressure | `theorem_4a`–`theorem_4d` | Single-step inventory conservation, Common-OD finite-horizon system travel-time conservation, normalized bounded pressure monotonicity |
| Partial-identification & controller safety | `theorem_5a`–`theorem_5c` | Exact rank-swap extremality for sharp AUROC bounds, Grégoire et al. (2015) Eq. (5) full-capacity saturation $P_a(C_a) = 1$, movement-safe continuous-green upper bound $g_{\mathrm{cont}} \le g_{\max}$ |

These formal proofs certify the exact algebraic inequalities and discrete controller invariants listed above; they do not claim continuum PDE entropy uniqueness or closed-loop macroscopic network stability.

## Supplementary Note 2: Sharp partial-identification AUROC bounds and stopping-time delayed-feedback ACI

### 2.1 Exact $O(n\log n)$ sharp AUROC bounds over censored alerts

Let $D_{\mathrm{obs}} = \{(s_i, y_i)\}_{i=1}^{n}$ denote resolved alerts with real-valued scores $s_i$ and binary labels $y_i \in \{0, 1\}$, and let $U = \{u_1, \dots, u_M\}$ denote the $M$ censored alerts whose scores are sorted $u_1 \le u_2 \le \dots \le u_M$ and whose unobserved true labels $z_j \in \{0, 1\}$ may take any assignment $z \in \{0, 1\}^M$.

**Lemma (Rank-swap extremality; Lean 4 `theorem_5a`).** Fix the total number of censored positives $k = \sum_{j=1}^M z_j \in \{0, \dots, M\}$. Let $N_1 = |\{i : y_i = 1\}| + k$ and $N_0 = |\{i : y_i = 0\}| + (M - k)$. Because the denominator $N_1 N_0$ depends only on $k$, maximizing (respectively minimizing) the Mann–Whitney U statistic over all $\binom{M}{k}$ assignments with sum $k$ reduces to maximizing (minimizing) the sum of mid-ranks assigned to censored positives. Swapping a lower-scored positive $u_a$ with a higher-scored negative $u_b$ ($u_a \le u_b$) strictly increases or preserves the concordance sum. Therefore:

$$\max_{\sum z_j = k} \mathrm{AUROC}(z) \text{ is achieved by } z = (0, \dots, 0, \underbrace{1, \dots, 1}_{k}), \qquad \min_{\sum z_j = k} \mathrm{AUROC}(z) \text{ is achieved by } z = (\underbrace{1, \dots, 1}_{k}, 0, \dots, 0).$$

Evaluating these two extremal assignments for each $k = 0, 1, \dots, M$ in $O((n+M)\log(n+M))$ time yields the exact sharp partial-identification interval $[\mathrm{AUROC}_{\min}, \mathrm{AUROC}_{\max}]$ over all $2^M$ completions. Uniform imputation ($k = 0$ and $k = M$) is generally strictly interior to this interval: for example, on California 2024-11 `Info-2` ($M = 29$), uniform all-0 and all-1 imputation yield `[0.7465, 0.7482]`, whereas the exact sharp bounds are `[0.7451, 0.7495]` (attained at $k = 13$ and $k = 16$).

### 2.2 Stopping-time label maturation and delayed-feedback Mondrian ACI

At alert issuance time $t_{\mathrm{issue}}$ (10 min after incident start), eligibility depends solely on past detector availability over the preceding 15 min. For each issued alert:
1. If upstream congestion is confirmed at step $t_{\mathrm{hit}} > t_{\mathrm{issue}}$, the label resolves immediately as $y = 1$ with verification timestamp $t_{\mathrm{avail}} = t_{\mathrm{hit}}$ even if downstream detector dropouts occur later (rescuing 4 confirmed positives in 2024-11).
2. If no upstream congestion occurs and the full post-clearance horizon $t_{\mathrm{end}}$ completes without unrecovered missingness, the label resolves as $y = 0$ at $t_{\mathrm{avail}} = t_{\mathrm{end}}$.
3. Otherwise the alert remains censored ($M = 29$ of $13{,}969 = 0.21\%$ in 2024-11).

During chronological replay, resolved alerts enter a min-heap ordered by $t_{\mathrm{avail}}$. Before issuing the conformal set $\mathcal{C}_t$ for alert $t$, only heap items with $t_{\mathrm{avail}} \le t_{\mathrm{issue}}(t)$ are popped to update class-conditional miscoverage targets:

$$\alpha_{t+1, y} = \mathrm{clip}\!\Big(\alpha_{t, y} + \gamma\big(\alpha - \mathbb{I}[y \notin \mathcal{C}_j]\big),\; 0.001,\; 0.999\Big), \qquad \gamma = 0.01,\; y \in \{0, 1\}.$$

Across 2024-11 (`Info-2`), positive labels verify at median delay 20.0 min (mean 33.6 min) and negative labels at median delay 60.0 min (mean 81.7 min), with mean queue backlog 28.1 pending alerts, 16 pending at the final issued timestamp, and 0 remaining unresolved at month end.

| Evaluation tier (CA 2024-11, 10-min lead, $N = 13{,}969$ issued) | Obs. AUROC | Exact sharp bounds | Uniform all-0/1 ref. | ECE |
|---|---:|---|---:|---:|
| `Info-0` (corridor geometry & clock) | 0.5954 | [0.5931, 0.5988] | [0.5950, 0.5968] | 0.0072 |
| `Info-1` (+ pre-incident volume) | 0.6143 | [0.6123, 0.6166] | [0.6140, 0.6149] | 0.0105 |
| `Info-2` (strictly real-time detector kinematics) | 0.7484 | [0.7451, 0.7495] | [0.7465, 0.7482] | 0.0071 |
| `Info-3` (+ archived incident-type code) | 0.7583 | [0.7551, 0.7595] | [0.7566, 0.7580] | 0.0047 |
| `Info-4a` (hindsight + blockage duration) | 0.7842 | [0.7815, 0.7854] | [0.7831, 0.7838] | 0.0027 |
| `Info-4b` (hindsight + full incident severity) | 0.8516 | [0.8473, 0.8518] | [0.8476, 0.8515] | 0.0046 |

| Delayed-feedback Mondrian ACI (`Info-2`, $\gamma = 0.01$, 2024-11) | Target $\alpha$ | Marginal cov. | Positive cov. | Abstention `{0,1}` (all issued) | Singleton `{1}` rate | Singleton `{1}` PPV | Empty sets |
|---|---:|---:|---:|---:|---:|---:|---:|
| Naive static marginal split (reference) | 0.10 | 91.15% | 1.20% | 0.24% | 0.01% | — | 0.00% |
| Delayed marginal ACI (reference) | 0.10 | 90.06% | 12.82% | 4.39% | 0.00% | — | 3.24% |
| Delayed Mondrian ACI | 0.05 | 94.96% | 94.79% | 73.81% | 6.84% | 33.16% | 0.00% |
| Delayed Mondrian ACI | 0.10 | 89.99% | 89.58% | 56.95% | 12.38% | 26.69% | 0.00% |
| Delayed Mondrian ACI | 0.15 | 85.00% | 84.46% | 40.18% | 17.93% | 24.00% | 0.00% |
| Delayed Mondrian ACI | 0.20 | 79.98% | 79.25% | 27.16% | 23.00% | 20.92% | 0.00% |

## Supplementary Note 3: Faithful original pressure baselines and movement-safe directional signal logic

### 3.1 Faithful Varaiya (2013) and Grégoire et al. (2015) implementations

To ensure exact equivalence to the cited control literature, our microscopic benchmark implements both canonical baselines without cross-junction heuristic coupling terms:

1. **Varaiya (2013) Max-Pressure [44] (`Varaiya_2013_MP`, `Varaiya_2013_MP_IncAware`).** For each movement $(a, b)$ at junction $j$ with incoming queue $x_a$ and downstream receiving links $p$ weighted by turn fractions $r_{a, p}$, movement weight is $w_{a,b} = \max(0, x_a - \sum_p r_{a,p} x_p)$ (zero if $x_a = 0$). In the incident-aware variant (`Varaiya_2013_MP_IncAware`), confirmed blockage of a downstream link $b$ disables throughput for movements entering $b$ ($w_{a,b} = 0$) at the immediately adjacent junction only.
2. **Grégoire et al. (2015) Capacity-Aware Backpressure [45] (`Gregoire_2015_CA_BP_IncAware`).** Using exact Eq. (5) of Grégoire et al. with $m = 2$ and uniform network reference capacity $C_\infty = \max_a C_a$:

$$P_a(x_a) = \min\!\left(1,\; \frac{x_a}{C_\infty} + \left(2 - \frac{C_a}{C_\infty}\right) \frac{(x_a / C_a)^m}{1 + (x_a / C_a)^{m - 1}}\right).$$

This function satisfies $P_a(0) = 0$, $P_a'(0) = 1/C_\infty$ (strictly independent of link capacity $C_a$), and $P_a(C_a) = 1$ (Lean 4 `theorem_5b`). Movement weights follow Algorithm 1: $w_{a,b} = \mathbb{I}(x_a > 0)\max(0, P_a(x_a) - P_b(x_b))$, setting $P_b = 1.0$ when link $b$ is confirmed blocked. Phase pressures sum movement weights over concurrent green movements and select via `argmax` subject to shared `g_min`, `g_max`, yellow (3 s), and all-red (2 s) clearances.

### 3.2 Movement-safe directional phasing (`FairNEMAControllerV8`)

Standard single-timer controllers can violate per-movement maximum green limits when transitioning from concurrent main green (`MAIN_G`) through affected-yellow/opposing-green (`AFF_Y_OPP_G`) into opposing-only green (`OPP_ONLY_G`). Our movement-safe controller tracks continuous green counters independently for affected (`cont_green_aff`), opposing (`cont_green_opp`), and crossing (`cont_green_cross`) signal groups, plus every individual signal link index $i$:

- Transition from `MAIN_G` to `AFF_Y_OPP_G` is permitted only if `cont_green_opp + yellow_s < g_max`; otherwise both directions clear together via `MAIN_Y`.
- During `OPP_ONLY_G`, the phase terminates immediately once `cont_green_opp >= g_max` (entering `OPP_Y` $\to$ `ALL_R1` $\to$ `CROSS_G`).
- A continuous four-invariant hardware safety monitor checks at every 1-s step: (i) zero direct green-to-red jumps without yellow, (ii) per-link continuous green $\le g_{\max}$ (`86` s Salt Lake City, `58` s Paris, `68` s Barcelona), (iii) zero simultaneous green on conflicting main and cross links, and (iv) zero simulation teleports. Across all 900 real-OSM runs, total safety violations, max-green violations, and teleports are identically zero.

## Supplementary Note 4: Empirical detector provenance and complete 3-city benchmark tables

### 4.1 UDOT Signal 7181 May 2018 relational detector join and 5-model conservation

Joining the `Signals` (`VersionID = 1923`, active from 2011-01-01 across May 2018), `Approaches`, and `Detectors` tables of the UDOT Signal 7181 workbook resolves 16 active detectors:

| Approach | ApproachID | Advance channel (distance) | Strict through stop-bar channels | Shared through-right channel | Active through lanes |
|---|---:|---|---|---|---:|
| Northbound Phase 2 | 3053 | Ch 2 (380 ft = 115.82 m) | Ch 19, Ch 20 | Ch 21 | 2 (+1 shared) |
| Southbound Phase 6 | 3056 | Ch 4 (390 ft = 118.87 m) | Ch 32, Ch 33, Ch 34 | None | 3 |

| 5-model conservation (exact 2L NB / 3L SB; May 21–31 held-out) | 10-s stop-zone RMSE | vs 4-h cycle-avg | vs 108-s rolling | Pearson $r$ | Max stepwise mass error | Unadmitted inflow |
|---|---:|---:|---:|---:|---:|---:|
| `CycleAvg_4h_Const` | 0.6550 | 0.00% | +0.66% | -0.0202 | $3.26 \times 10^{-10}$ | 0.00% |
| `CycleAvg_108s_Rolling` | 0.6507 | -0.65% | 0.00% | 0.0369 | $5.94 \times 10^{-11}$ | 0.00% |
| `PointQueue` | 0.4954 | -24.36% | -23.87% | 0.5754 | $9.01 \times 10^{-11}$ | 0.00% |
| `Newell_LTM` | 0.4590 | -29.93% | -29.47% | 0.6249 | $8.11 \times 10^{-11}$ | 3.86% |
| `Godunov_CTM` | 0.4484 | -31.54% | -31.09% | 0.6341 | $7.48 \times 10^{-11}$ | 3.86% |

### 4.2 Complete three-city real-OSM simulation summary (900 runs)

All delay values report finite-horizon Common-OD excess travel time (veh-h) and paired ensemble percentage change with 95% seed-level bootstrap confidence intervals (`N = 30` seeds for `0%` bypass Salt Lake City and Paris; `N = 20` seeds for bypass, directional, normal-day false-alarm, and zero-tuning out-of-sample Barcelona Eixample):

| Corridor & regime | Policy | Common-OD (veh-h) | vs Fixed (%) [95% CI] | Win frac | Unentered veh | Crit. lockup (%) | Max cont. green |
|---|---|---:|---|---:|---:|---:|---:|
| **SLC 700 E (`0%` byp)** | `Baseline_Fixed` | 178.67 | 0.00% | — | 103.2 | 12.41% | 62 / 86 s |
| | `Varaiya_2013_MP` | 277.59 | +55.37% [+12.43, +111.27] | 0.40 | 266.0 | 24.08% | 86 / 86 s |
| | `Varaiya_2013_MP_IncAware` | 261.69 | +46.47% [+6.80, +97.78] | 0.47 | 235.0 | 23.78% | 86 / 86 s |
| | `Gregoire_2015_CA_BP_IncAware` | 261.02 | +46.09% [+6.43, +97.49] | 0.40 | 252.8 | 22.98% | 86 / 86 s |
| | `SA_WH` (symmetric) | 203.59 | +13.95% [-14.27, +51.86] | 0.37 | 141.5 | 16.37% | 78 / 86 s |
| **SLC 700 E (`0%` byp, Dir.)** | `Gregoire_2015_Dir` | 281.57 | +46.75% [-2.75, +119.66] | 0.45 | 265.6 | 22.22% | 86 / 86 s |
| | `SA_WH_Dir` (frozen) | 169.56 | -11.63% [-41.82, +37.03] | 0.60 | 75.1 | 12.78% | 62 / 86 s |
| | `SA_WH_Dir` (calibrated) | 145.99 | -23.91% [-49.26, +18.33] | 0.80 | 54.0 | 10.10% | 62 / 86 s |
| **SLC 700 E (`20%` byp)** | `Baseline_Fixed` | 177.76 | 0.00% | — | 97.7 | 14.05% | 62 / 86 s |
| | `Varaiya_2013_MP_IncAware` | 204.96 | +15.30% [-33.05, +89.52] | 0.50 | 139.4 | 16.89% | 86 / 86 s |
| | `Gregoire_2015_CA_BP_IncAware` | 229.94 | +29.35% [-26.07, +120.63] | 0.50 | 200.8 | 20.37% | 86 / 86 s |
| | `SA_WH` (frozen / calibrated) | 172.02 / 159.00 | -3.23% / -10.55% | 0.60 / 0.65 | 97.8 / 75.2 | 14.37 / 12.28% | 78 / 86 s |
| | `Upstream_FixedHold` | 109.11 | -38.62% [-54.67, -14.56] | 0.65 | 0.0 | 7.36% | 78 / 86 s |
| **SLC Normal-Day False Alarm** | `Baseline_Fixed` (abstain) | 64.10 | 0.00% | — | 0.0 | 0.08% | 62 / 86 s |
| | `Gregoire_2015_CA_BP_IncAware` | 67.78 | +5.74% [+4.41, +7.25] | 0.00 | 0.0 | 0.11% | 86 / 86 s |
| | `SA_WH` | 70.67 | +10.26% [+9.31, +11.22] | 0.00 | 0.0 | 0.05% | 78 / 86 s |
| | `SA_WH_Dir` | 71.20 | +11.07% [+10.31, +11.92] | 0.00 | 0.0 | 0.07% | 62 / 86 s |
| **Paris BSG (`0%` byp)** | `Baseline_Fixed` | 169.74 | 0.00% | — | 107.5 | 22.10% | 50 / 58 s |
| | `Varaiya_2013_MP` / `IncAware` | 196.34 / 205.96 | +15.67% / +21.34% | 0.13 / 0.17 | 198.1 / 247.4 | 23.75 / 27.75% | 58 / 58 s |
| | `Gregoire_2015_CA_BP_IncAware` | 190.19 | +12.05% [+6.66, +16.78] | 0.07 | 176.6 | 23.41% | 58 / 58 s |
| | `SA_WH` | 176.11 | +3.75% [-1.39, +8.82] | 0.30 | 134.8 | 24.95% | 56 / 58 s |
| **Paris BSG (`20%` byp)** | `Baseline_Fixed` | 160.21 | 0.00% | — | 75.6 | 22.16% | 50 / 58 s |
| | `Gregoire_2015_CA_BP_IncAware` | 181.54 | +13.31% [+8.60, +17.69] | 0.15 | 163.9 | 23.26% | 58 / 58 s |
| | `Upstream_FixedHold` / `SA_WH` | 162.44 / 169.36 | +1.39% / +5.71% | 0.40 / 0.25 | 108.0 / 114.2 | 23.87 / 23.84% | 56 / 58 s |
| **Barcelona Eixample (`0%` byp, OOS)** | `Baseline_Fixed` | 101.22 | 0.00% | — | 0.0 | 21.22% | 52 / 68 s |
| | `Local_Retiming` | 111.64 | +10.29% [+8.26, +12.20] | 0.05 | 0.0 | 14.43% | 52 / 68 s |
| | `Varaiya_2013_MP` / `IncAware` | 112.37 / 112.20 | +11.02% / +10.85% | 0.00 / 0.00 | 0.0 / 0.0 | 11.70 / 22.70% | 68 / 68 s |
| | `Gregoire_2015_CA_BP_IncAware` | 113.05 | +11.69% [+10.07, +13.21] | 0.00 | 0.0 | 22.76% | 68 / 68 s |
| | `SA_WH` | 107.94 | +6.64% [+5.02, +8.17] | 0.05 | 0.0 | 27.35% | 64 / 68 s |
| **Barcelona Eixample (`20%` byp, OOS)** | `Baseline_Fixed` | 99.16 | 0.00% | — | 0.0 | 18.44% | 52 / 68 s |
| | `Varaiya_2013_MP_IncAware` | 109.47 | +10.40% [+8.62, +12.26] | 0.00 | 0.0 | 22.40% | 68 / 68 s |
| | `Gregoire_2015_CA_BP_IncAware` | 109.90 | +10.84% [+9.40, +12.16] | 0.00 | 0.0 | 21.89% | 68 / 68 s |
| | `SA_WH` | 100.08 | +0.93% [-0.25, +2.35] | 0.50 | 0.0 | 19.68% | 64 / 68 s |
| | `Upstream_FixedHold` | 99.89 | +0.74% [+0.08, +1.44] | 0.30 | 0.0 | 19.69% | 64 / 68 s |
| | `Upstream_NoHold` | 98.43 | -0.73% [-1.20, -0.21] | 0.75 | 0.0 | 21.45% | 64 / 68 s |

## Supplementary Note 5: Bibliography verification provenance

All 50 references cited in the main text were checked against publisher records, DOI resolvers, or primary manuscript files (`paper/v8_verified_bibliography.json`), with verification depth recorded transparently by tier: 10 references verified via full text of relevant sections (`[5, 7–10, 14, 18, 24, 36, 41, 49]`), 3 via author manuscripts and official metadata (`[2, 6, 45]`), 3 via repository records (`[21, 23, 50]`), 33 via publisher metadata and abstracts (`[1, 3, 4, 11–13, 15, 16, 19, 20, 22, 25–35, 37–40, 42–44, 46–48]`), and 1 via official bibliographic metadata (`[17]`). In particular, Ref. 33 cites the published NeurIPS 2025 TraffiDent proceedings DOI (`10.52202/085713-2796`).
