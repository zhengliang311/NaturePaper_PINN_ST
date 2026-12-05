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

Salt Lake City (1,396.5 veh h$^{-1}$) and Paris (869.8 veh h$^{-1}$) use field-measured municipal corridor volumes, whereas out-of-sample Barcelona Eixample pairs real OpenStreetMap Cerdà geometry with synthetically calibrated peak arterial demand (1,350 veh h$^{-1}$). All delay values report finite-horizon Common-OD excess travel time (veh-h) and paired ensemble percentage change with 95% seed-level bootstrap confidence intervals (`N = 30` seeds for `0%` bypass Salt Lake City and Paris; `N = 20` seeds for bypass, directional, normal-day false-alarm, and zero-tuning out-of-sample Barcelona Eixample):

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

## Supplementary Note 6: Global 40-city real OpenStreetMap dual-scale arterial morphology atlas

To project our three-city microscopic SUMO holding-horizon law (Regime I short-block $L < 140$ m; Regime II intermediate $140 \le L < 260$ m; Regime III wide-block $L \ge 260$ m) onto global urban street networks, we extracted topologically simplified arterial road graphs (`trunk`, `primary`, `secondary`, `tertiary` and links) across 40 major urban cores (`4.0 km` $\times$ `4.0 km` = 16 km$^2$) spanning six continents. Divided-carriageway intersections within 25 m were consolidated via spatial union-find, degree-2 chains were traversed continuously across OpenStreetMap way-ID splits ($40 \le L \le 1{,}500$ m), and degree-1 crop-box boundary stubs were excluded strictly, yielding `12,803` all-arterial interior blocks ($L_{\mathrm{all}}$) and `6,669` major primary/secondary arterial blocks ($L_{\mathrm{major}}$). This atlas is strictly a geometric projection of the three-city operating law rather than 40 city-specific microsimulations; note that Johannesburg contains only 4 interior major-arterial blocks inside its 16-km$^2$ central crop (`39` all-arterial blocks), so its $L_{\mathrm{major}}$ median reflects sparse primary-arterial spacing.

| City | Region | $N_{\mathrm{all}}$ | $L_{\mathrm{all}}$ (m) | Reg. (all) | $N_{\mathrm{maj}}$ | $L_{\mathrm{maj}}$ (m) | $T_{\mathrm{clr}}$ (s) | Reg. (maj) |
|---|---|---:|---:|---|---:|---:|---:|---|
| Johannesburg | Africa & ME | 39 | 261.0 | R-III | 4 | 1021.0 | 255.3 | R-III |
| Nairobi | Africa & ME | 125 | 230.7 | R-II | 105 | 308.7 | 77.2 | R-III |
| Cairo | Africa & ME | 213 | 194.0 | R-II | 155 | 260.7 | 65.2 | R-III |
| Seoul | Asia | 110 | 464.8 | R-III | 77 | 592.1 | 148.0 | R-III |
| Shenzhen | Asia | 201 | 230.2 | R-II | 82 | 479.0 | 119.7 | R-III |
| Beijing | Asia | 105 | 304.4 | R-III | 29 | 410.8 | 102.7 | R-III |
| Osaka | Asia | 543 | 114.4 | R-I | 141 | 370.2 | 92.5 | R-III |
| Taipei | Asia | 292 | 164.4 | R-II | 85 | 364.6 | 91.2 | R-III |
| Bangkok | Asia | 73 | 344.0 | R-III | 48 | 356.8 | 89.2 | R-III |
| Shanghai | Asia | 299 | 199.3 | R-II | 157 | 290.8 | 72.7 | R-III |
| Tokyo | Asia | 512 | 127.6 | R-I | 203 | 229.3 | 57.3 | R-II |
| Singapore | Asia | 274 | 190.8 | R-II | 184 | 227.1 | 56.8 | R-II |
| Hong Kong | Asia | 229 | 134.1 | R-I | 141 | 167.5 | 41.9 | R-II |
| Madrid | Europe | 287 | 127.7 | R-I | 125 | 263.6 | 65.9 | R-III |
| Berlin | Europe | 243 | 138.1 | R-I | 128 | 237.6 | 59.4 | R-II |
| Munich | Europe | 238 | 178.0 | R-II | 141 | 214.2 | 53.5 | R-II |
| Barcelona (SUMO) | Europe | 474 | 107.8 | R-I | 185 | 195.8 | 48.9 | R-II |
| Paris (SUMO) | Europe | 397 | 107.0 | R-I | 192 | 172.8 | 43.2 | R-II |
| Vienna | Europe | 357 | 129.0 | R-I | 175 | 167.3 | 41.8 | R-II |
| Milan | Europe | 164 | 120.1 | R-I | 130 | 144.6 | 36.1 | R-II |
| Rome | Europe | 237 | 116.3 | R-I | 189 | 130.1 | 32.5 | R-I |
| Amsterdam | Europe | 124 | 131.0 | R-I | 57 | 130.1 | 32.5 | R-I |
| London | Europe | 475 | 90.9 | R-I | 346 | 129.6 | 32.4 | R-I |
| Bogotá | Latin America | 292 | 150.0 | R-II | 109 | 405.2 | 101.3 | R-III |
| Mexico City | Latin America | 372 | 154.0 | R-II | 157 | 268.2 | 67.0 | R-III |
| São Paulo | Latin America | 364 | 139.8 | R-I | 148 | 254.6 | 63.7 | R-II |
| Buenos Aires | Latin America | 473 | 123.8 | R-I | 171 | 173.6 | 43.4 | R-II |
| Salt Lake City (SUMO) | North America | 168 | 220.0 | R-II | 53 | 473.2 | 118.3 | R-III |
| Los Angeles | North America | 237 | 183.4 | R-II | 94 | 414.0 | 103.5 | R-III |
| Toronto | North America | 358 | 176.1 | R-II | 161 | 268.9 | 67.2 | R-III |
| Phoenix | North America | 136 | 218.2 | R-II | 46 | 192.5 | 48.1 | R-II |
| San Francisco | North America | 602 | 136.6 | R-I | 326 | 192.2 | 48.0 | R-II |
| Atlanta | North America | 197 | 157.5 | R-II | 91 | 187.8 | 47.0 | R-II |
| New York | North America | 1023 | 79.9 | R-I | 465 | 166.7 | 41.7 | R-II |
| Boston | North America | 693 | 128.0 | R-I | 552 | 152.9 | 38.2 | R-II |
| Chicago | North America | 627 | 124.3 | R-I | 484 | 138.1 | 34.5 | R-I |
| Houston | North America | 452 | 101.0 | R-I | 267 | 102.3 | 25.6 | R-I |
| Auckland | Oceania | 233 | 136.9 | R-I | 165 | 197.9 | 49.5 | R-II |
| Melbourne | Oceania | 339 | 116.1 | R-I | 174 | 177.5 | 44.4 | R-II |
| Sydney | Oceania | 226 | 121.6 | R-I | 127 | 175.8 | 43.9 | R-II |

### 6.1 Regional morphology summary across six continents

| World region | Cities | All median $L$ (m) | All R-I / R-II / R-III | Major median $L$ (m) | Major R-I / R-II / R-III |
|---|---:|---:|---|---:|---|
| Europe | 10 | 123.9 | 60.9% / 24.7% / 14.4% | 170.1 | 42.6% / 21.1% / 36.3% |
| Oceania | 3 | 121.6 | 57.6% / 31.2% / 11.2% | 177.5 | 39.2% / 26.6% / 34.2% |
| North America | 10 | 147.1 | 50.7% / 33.1% / 16.2% | 190.0 | 34.7% / 25.5% / 39.8% |
| Latin America | 4 | 144.9 | 55.2% / 29.6% / 15.1% | 261.4 | 30.3% / 18.8% / 50.9% |
| Asia | 10 | 195.1 | 34.6% / 30.7% / 34.7% | 360.7 | 20.9% / 19.5% / 59.6% |
| Africa & ME | 3 | 230.7 | 26.0% / 28.4% / 45.7% | 308.7 | 22.3% / 10.2% / 67.6% |

## Supplementary Note 7: End-to-end dynamic multi-event closed-loop SUMO validation (1,000 runs)

We executed `1,000` continuous 5,400-s (90-min) real OpenStreetMap Salt Lake City `700 East` operational shifts (100 paired shift seeds $\times$ 5 trigger architectures $\times$ 2 control modes = 3,000 operational alert episodes at $t = 450, 1{,}950, 3{,}450$ s). Safety and conservation checks confirmed `0` duplicates, `0` teleports, `0` signal-safety violations, `0` continuous maximum-green violations (max observed `78` / 86 s), `0` collisions, and exact decoupled demand-hash invariance across all five policies on every shift.

| Control mode | Trigger architecture | Realized trig. / TP / FP (PPV) | Shift delay (veh-h) | vs Fixed (veh-h/alert) [95% CI] | Perm. $P$ |
|---|---|---|---:|---|---:|
| **SLC 20% byp. FixedHold** | Baseline fixed (never meter) | 0 / 0 / 0 (—) | 212.01 | +0.00 [+0.00, +0.00] | 1 |
|  | Uncalibrated always-meter | 300 / 21 / 279 (7.0%) | 293.62 | +27.20 [-5.62, +64.72] | 0.1456 |
|  | No abstention ({1} U {0,1}) | 199 / 17 / 182 (8.5%) | 248.75 | +12.25 [-17.33, +44.62] | 0.4473 |
|  | Conformal abstain ({1} only) | 32 / 6 / 26 (18.8%) | 200.63 | -3.79 [-23.72, +14.41] | 0.7519 |
|  | Oracle perfect foresight | 21 / 21 / 0 (100.0%) | 232.65 | +6.88 [-22.47, +42.65] | 0.6325 |
| **SLC 0% byp. SA-WH Dir.** | Baseline fixed (never meter) | 0 / 0 / 0 (—) | 182.38 | +0.00 [+0.00, +0.00] | 1 |
|  | Uncalibrated always-meter | 300 / 21 / 279 (7.0%) | 219.78 | +12.47 [-5.63, +36.37] | 0.4134 |
|  | No abstention ({1} U {0,1}) | 199 / 17 / 182 (8.5%) | 225.67 | +14.43 [+2.48, +35.00] | 9.999e-05 |
|  | Conformal abstain ({1} only) | 32 / 6 / 26 (18.8%) | 224.84 | +14.15 [+0.82, +37.11] | 9.999e-05 |
|  | Oracle perfect foresight | 21 / 21 / 0 (100.0%) | 244.60 | +20.74 [+1.84, +46.33] | 0.09129 |

### 7.1 Direct paired shift-level contrasts, robust medians, normal-shift savings and tipping tail

| Control mode | Direct paired comparison | Median diff (veh-h/shift) [95% CI] | Mean diff (veh-h/shift) [95% CI] | Win frac | Wilcoxon $P$ | Perm. $P$ |
|---|---|---:|---:|---:|---:|---:|
| SLC 20% byp. FixedHold | Conformal {1} vs Always-meter | -43.37 [-43.97, -42.63] | -92.99 [-201.49, +1.16] | 94.0% | 1.899e-12 | 0.08199 |
| SLC 20% byp. FixedHold | Conformal {1} vs No abstention | -29.04 [-31.17, -22.76] | -48.11 [-140.00, +34.28] | 83.0% | 6.581e-10 | 0.2977 |
| SLC 0% byp. SA-WH Dir. | Conformal {1} vs Always-meter | -27.45 [-28.29, -26.74] | +5.06 [-23.76, +46.21] | 90.0% | 2.234e-09 | 0.7141 |
| SLC 0% byp. SA-WH Dir. | Conformal {1} vs No abstention | -18.35 [-19.74, -13.57] | -0.83 [-18.23, +25.85] | 80.0% | 3.081e-09 | 0.9888 |

Across the 82 incident-free shifts (0 tipping events across all policies), conformal `{1}` abstention reduces routine false-alarm burden by **91.3%** under `20%` bypass (`+44.51` to `+3.88` veh-h/shift; 100% win vs always-meter) and **90.7%** under `0%` bypass (`+29.07` to `+2.71` veh-h/shift; 100% win vs always-meter). Across all 100 shifts, catastrophic gridlock-tipping counts (`>500` veh-h/shift) are `6` (baseline), `8` (always-meter), `6` (no-abstention), `5` (conformal `{1}`), and `5` (oracle) under `20%` bypass, versus `5`, `3`, `4`, `7`, and `7` under `0%` bypass—demonstrating that prolonged 420–480 s blockages without spatial diversion create a heavy-tailed bistable tipping hazard even under oracle foresight.
