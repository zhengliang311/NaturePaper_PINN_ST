# Supplementary Information

**Propagation, information and storage bounds on urban traffic disruptions**

---

## Contents

- **Supplementary Note 1**: Two-front kinematics, mean-state secant and algebraic relations
- **Supplementary Note 2**: Controller, trajectory and incident observations
- **Supplementary Note 3**: California retrospective prediction and delayed-feedback replay
- **Supplementary Note 4**: Microscopic simulation comparisons and subgroup consequences
- **Supplementary Note 5**: Public data sources

---

## Supplementary Note 1: Analytical kinematic derivations and algebraic relations

### 1.1 Two-front reach with a compatible initial congested region

Consider a homogeneous corridor link governed by a triangular fundamental diagram with free-flow speed $v_f > 0$, backward release wave speed $w > 0$, jam density $k_j > 0$ and capacity $Q = v_f w k_j / (v_f + w)$. Suppose an initial congested region of length $x_0 \ge 0$, with density compatible with residual discharge, is present at blockage onset $t_0 = 0$, and an obstruction of duration $\Delta > 0$ restricts discharge to $q_{\mathrm{res}} < q_{\mathrm{in}} < Q$, driving the queue tail upstream at shock speed $s = (q_{\mathrm{in}} - q_{\mathrm{res}})/(k_b - k_{\mathrm{in}}) \in (0, w)$, where $k_b = k_j - q_{\mathrm{res}}/w$ and $k_{\mathrm{in}} = q_{\mathrm{in}}/v_f$. At capacity restoration $t_c = \Delta$, the queue tail lies at $x_0 + s\Delta$. For $t \ge \Delta$, the growing tail trajectory $x_{\mathrm{tail}}(t) = x_0 + s t$ and the upstream-moving clearing wave $x_{\mathrm{rel}}(t) = w(t - \Delta)$ intersect at:

$$t^*(x_0) = \frac{x_0 + w\Delta}{w - s} = \Delta + \frac{x_0 + s\Delta}{w - s}, \qquad x^*(x_0) = \frac{w(x_0 + s\Delta)}{w - s}.$$

When $x_0 = 0$, this reduces identically to the classical maximum queue reach formula of Taylor et al. (2017, Eq. (10)), $x^*(0) = s w \Delta / (w - s)$. Placing an upstream intersection at distance $L > x_0$ defines the blockage-end dimensionless extent $\Phi = (x_0 + s\Delta)/L$ and the maximum reach ratio $\Psi = x^*(x_0)/L$. Strict post-reopening first arrival with strictly positive blocking duration occurs if and only if $\Phi < 1 < \Psi$, equivalently:

$$x_0 + s\Delta < L < \frac{w(x_0 + s\Delta)}{w - s}.$$

In this open analytical shadow wedge, first arrival occurs strictly after reopening at lag $t_{\mathrm{reach}} - \Delta = (L - x_0)/s - \Delta > 0$, and the upstream junction remains obstructed over the strictly positive interval under the two-front assumptions:

$$\tau_{\mathrm{obs}}(L) = t_{\mathrm{clear}}(L) - t_{\mathrm{reach}}(L) = \left(\Delta + \frac{L}{w}\right) - \frac{L - x_0}{s} = \frac{w(x_0 + s\Delta) - L(w - s)}{sw} > 0.$$

At the boundary $L = x^*(x_0)$, contact collapses to instantaneous zero-measure grazing ($\tau_{\mathrm{obs}} = 0$), where first-arrival lag equals catch-up lag $(x_0 + s\Delta)/(w - s)$.

### 1.2 Mean-state secant and demand coupling

Let a constructed mean free-flow state have $q=\gamma Q$ and $k=q/v_f$, where $\gamma\in(0,1)$. The Rankine–Hugoniot secant between the jammed state $(k_j,0)$ and this mean state has magnitude $q/(k_j-k)$. Substituting $Q=v_fw k_j/(v_f+w)$ gives:

$$\bar{w}_{\mathrm{sec}}(\gamma) = \frac{\gamma w v_f}{v_f + (1 - \gamma) w}.$$

Because $(1 - \gamma) w > 0$ for all $v_f, w > 0$ and $\gamma \in (0, 1)$, $\bar{w}_{\mathrm{sec}}(\gamma)$ lies strictly below the naive linear scaling $\gamma w$. For $w = 5\text{ m s}^{-1}$, $v_f \in [15, 18]\text{ m s}^{-1}$ and $\gamma \in [0.46, 0.56]$, exact rational evaluation yields $\bar{w}_{\mathrm{sec}} \in [115/59, 252/101]\text{ m s}^{-1} = [1.94915, 2.49505]\text{ m s}^{-1}$ (contained strictly in $[1.9491, 2.4951]\text{ m s}^{-1}$). Furthermore, lowering $\gamma$ does **not** universally widen the shadow wedge when upstream arrival demand scales with signalized capacity. Under $v_f = 15\text{ m s}^{-1}$, $w = 5\text{ m s}^{-1}$, $k_j = 1\text{ veh m}^{-1}$ ($Q = 15/4$), bottleneck discharge $q_{\mathrm{res}} = Q/2 = 15/8$, and demand-coupled arrival $q_{\mathrm{in}}(\gamma) = 0.8 \gamma Q = 3\gamma$, reducing $\gamma$ from $1.00$ to $0.65$ keeps both operating points strictly within $q_{\mathrm{res}} < q_{\mathrm{in}}(\gamma) < \gamma Q$, yet **strictly decreases** the wave-speed ratio $s/\bar{w}_{\mathrm{sec}}$ from $9/17 \approx 0.5294$ down to $67/1287 \approx 0.0521$.

### 1.3 Algebraic relations

Formal proofs verify the algebraic relations below under their explicit assumptions. The two-front trajectories and mean-state construction are specified above. These relations concern wave geometry, pressure normalization and accounting, not general periodic-boundary solutions or network control stability.

| # | Mathematical statement |
|---|---|
| 1 | Exact meeting identity at $t^* = w\Delta/(w - s)$, $x^* = sw\Delta/(w - s)$ (Taylor et al. 2017 Eq. 10) |
| 2 | Strict open shadow wedge ($s\Delta < L < x^*$) implies positive arrival lag and $\tau_{\mathrm{obs}} > 0$ |
| 3 | Boundary equality $L = x^*$ implies $\tau_{\mathrm{obs}} = 0$ and arrival lag $=$ catch-up lag |
| 4 | Strict bound $0 < L/s - \Delta \le s\Delta/(w - s)$ across the post-reopening shadow band |
| 5 | Two-front generalization to compatible initial congested-region length $x_0 \ge 0$: $t^* = (x_0 + w\Delta)/(w - s)$, $x^* = w(x_0 + s\Delta)/(w - s)$ |
| 6 | Strict inequality $\bar{w}_{\mathrm{sec}}(\gamma) < \gamma w$ for all $v_f, w > 0$, $\gamma \in (0, 1)$ |
| 7 | Exact rational corner evaluation: $115/59 \in (1.9491, 1.9492)$ and $252/101 \in (2.4950, 2.4951)\text{ m s}^{-1}$ |
| 8 | Demand-coupled counterexample: lowering $\gamma$ from $1$ to $0.65$ lowers $s/\bar{w}_{\mathrm{sec}}$ from $9/17$ to $67/1287$ |
| 9 | Monotone contraction of actionable lead time $\Lambda$ under detector offset, aggregation, reporting and execution lags |
| 10 | Exact cumulative vehicle conservation $(A - N_{\mathrm{in}}) + (N_{\mathrm{in}} - N_{\mathrm{out}}) + N_{\mathrm{out}} = A$ |
| 11 | Exact upstream non-overflow iff $(q_{\mathrm{up}} - c_{\mathrm{hold}}) H_{\mathrm{hold}} \le K_{\mathrm{up}} - I_0$ |
| 12 | Strictly positive denominator $dq - bp > 0$ and exact $[0, 1]$ boundedness of $\tilde{\psi}_\beta(\rho)$ |
| 13 | Exact boundary identities $\tilde{\psi}_\beta(0) = 0$ and $\tilde{\psi}_\beta(1) = 1$ |
| 14 | Strict monotonicity $\rho_1 < \rho_2 \implies \tilde{\psi}_\beta(\rho_1) < \tilde{\psi}_\beta(\rho_2)$ for $\beta \in [0, 1)$ |
| 15 | Common-OD finite-horizon total occupancy-time conservation across arrived, unfinished and unentered cohorts |

---

## Supplementary Note 2: Multi-city empirical protocols and full endpoint tables

### 2.1 UDOT Signal 7181 controller and detector observations

The configuration workbook contains 21 worksheets, 32,965 detector records and 192 approaches. Signal 7181 controller logs from May 2018 contain 0 active-preemption entries (EC 105) and 33 input records (EC 102/104). These input records do not establish active emergency preemption.

For the clean weekday evening-peak analysis (N = 5,471 cycles across 23 days and 46 day-by-approach clusters), cycle boundaries were extracted directly from official phase-change codes (EC 1 green begin, EC 10 red begin, truncated strictly at the subsequent EC 10). Advance-detector saturation (116–119 m upstream) was evaluated using strictly causal trailing 5-s mean occupancy ($\ge 0.60$), following a separate pre-cycle 15-s condition below 0.45.

| UDOT Signal 7181 regime | Cycles ($n$) | Any adv. reach ($n$, rate) | Day-cluster 95% CI | Day×approach 95% CI | Strict post-green 1st reach ($n$, rate) | Day-cluster 95% CI | Median post-green lag (IQR) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Subcritical ($\Psi < 1$) | 4,776 | 372 (7.79%) | [7.10, 8.49]% | [6.84, 8.79]% | 164 (3.43%) | [2.99, 3.89]% | 18.0 s (10.0–27.0) |
| Shadow wedge ($\Phi < 1 \le \Psi$) | 691 | 92 (13.31%) | [11.37, 15.47]% | [11.37, 15.47]% | 38 (5.50%) | [4.04, 7.19]% | 28.0 s (18.2–49.2) |
| Supercritical ($\Phi \ge 1$) | 4 | 0 (0.00%) | [0.00, 0.00]% | [0.00, 0.00]% | 0 (0.00%) | [0.00, 0.00]% | — |
| **Wedge vs subcritical** | — | **1.71× ($P = 5.05 \times 10^{-6}$)** | — | — | **1.60× ($P = 0.0095$)** | — | **+10.0 s median shift** |

The four outputs were normalized to an approximately 30-m stop-line region (early May 1–18, 28 approach-days; late May 21–31, 18 approach-days; two through lanes; $w=4.5\text{ m s}^{-1}$). Concentrated inventory, waiting vehicles, the final CTM cell and detector time occupancy are distinct observation quantities. The tabulated residuals are the existing accounting outputs; the LTM zero is an algebraic self-difference, not an independent conservation check.

| Model (Signal 7181, approximately 30 m normalization) | Early May 10 s RMSE | Early May $\Delta$ vs CycleAvg | Early May $r$ | Early May terminal residual | Late May 10 s RMSE | Late May $\Delta$ vs CycleAvg | Late May $r$ | Late May terminal residual |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Cycle-averaged inflow (CycleAvg) | 0.6367 | 0.00% | 0.1058 | $5.85 \times 10^{-10}$ | 0.6144 | 0.00% | 0.1192 | $6.96 \times 10^{-10}$ |
| Zero-wave point queue (PointQueue) | 0.4532 | −28.82% | 0.6337 | $1.57 \times 10^{-10}$ | 0.4422 | −28.02% | 0.6273 | $1.72 \times 10^{-10}$ |
| Newell Link Transmission (Newell_LTM) | 0.4189 | −34.21% | 0.6782 | $0.00$ | 0.4064 | −33.85% | 0.6750 | $0.00$ |
| Godunov Cell Transmission (Godunov_CTM) | 0.4135 | −35.06% | 0.6796 | $1.05 \times 10^{-10}$ | 0.3994 | −35.00% | 0.6809 | $1.14 \times 10^{-10}$ |

Across the full 10-signal UDOT corridor (548 congested detector-channel days), temporal downsampling from 10-s raw logs reduces retained saturation duration as follows: 10 s (100.0%), 30 s (69.6%), 1 min (47.6%), 5 min (11.9%), 15 min (7.7%) and 60 min (4.8%).

### 2.2 NGSIM trajectory and signal observations

The two 15-min periods per site were separated by their frame-time origin. The vehicle-length lookup returned a value for all retained through-moving vehicles, but its key omits the session despite possible identifier reuse. Peachtree official through-phase logs gave 81.49% overall moving-trajectory alignment, ranging from 47.4% to 95.7% across reported intersection-direction-period groups. Lankershim discharge onset was motion-inferred. Queue chains use the recorded lane labels; intersection continuity and session-specific lengths affect the interpretation of extracted boundary crossings.

| NGSIM site & onset source | Raw rows (sessions) | Through vehicles (v_length matched) | Candidate lane-cycles | Growth $\ge 5\text{ m}$ above red max | Growth $\ge 10\text{ m}$ above red max | Median growth / lag ($\ge 10\text{ m}$) | Strict Int_ID crossings | Virtual-loop FNR (10 s / 300 s) |
|---|---|---|---|---:|---:|---:|---:|---:|
| Peachtree (official_fhwa_signal_change_log) | 873,887 (391,646 + 482,241) | 1,965 / 1,965 | 148 | 28 (18.9%) | 18 (12.2%) | +14.78 m / +5.2 s | 0 / 148 | 43.88% (43/98) / 100.0% (23/23) |
| Lankershim (motion_inferred_discharge_onset) | 1,607,319 (705,294 + 902,025) | 2,439 / 2,439 | 246 | 25 (10.2%) | 12 (4.9%) | +14.68 m / +1.6 s | 0 / 246 | 28.31% (94/332) / 80.43% (37/46) |

Peak Peachtree single-lane expansion occurred during 0400–0415 on Section 2 NB Lane 1 (L_official = 126.0 m, official BG_Thru frame 7346, red duration 55.4 s): the contiguous rear-bumper tail grew from 25.8 m (full-red maximum) to 69.66 m (+43.86 m) at +9.5 s after official green onset.

### 2.3 Songdo, Paris and Austin observations

- **Songdo drone trajectories**: Inter-site distances are 258.7 m (A–B), 303.0 m (A–E) and 470.9 m (B–E). Exact timestamp overlap across concurrent hover windows is only 60 s (A–B) and 109 s (A–E) in AM3, 66 s (A–B) and 104 s (A–E) in AM4, and **0 s three-way overlap (A–B–E)** in both sessions. Songdo therefore informs single-approach local kinematics only and is not used as cross-intersection propagation evidence.
- **Paris permanent loops (1-h bins, Europe/Paris CEST)**: Under strictly past-only 45-day rolling baselines, 1:1 paired road closures ($N = 149$ pairs) yielded upstream congestion of 38.26% [30.87, 46.31] vs 24.16% [17.45, 31.54] (1.58×, paired difference +14.09 pp [+6.04, +22.82], two-sided Fisher $P = 0.0122$; full unpaired real $N = 163$: 38.65% [31.29, 46.01]). Broad post-reopening 1-h windows overlapped (20.13% vs 18.12%, $P = 0.769$). Under retrospective archive baselines ($N = 191$ pairs), the contrast was 34.03% vs 16.75% (2.03×, $P = 1.52 \times 10^{-4}$).
- **Austin 15-min Bluetooth links (America/Chicago CDT)**: Combined unambiguous pairs (N = 123 real vs 114 comparison) produced a clean null (19.51% vs 19.30%, Fisher $P = 1.0$). Decomposing direction provenance revealed only 1 explicit-address direction pair (1/1 vs 0/1) and 122/113 single-direction sensor-chain pairs (18.85% vs 19.47%, $P = 1.0$).

---

## Supplementary Note 3: California retrospective prediction and delayed-feedback replay

### 3.1 Five-month incident cohorts and observation availability

The five monthly cohorts used April 2023 topology and detector reference baselines from the preceding month. Final archived durations and connected-event grouping defined the retrospective cohort. Feature extraction then uses the prefix available at the nominal issue time, including three pre-onset 5-min bins for the standard setting. Comparison windows exclude raw incidents from the analysed monthly archive. Models were trained on May 2023 and calibrated on October 2023, then evaluated without refitting on the three 2024 months. Descriptive event counts below differ from the prediction cohort because their outcome and issue-window requirements differ.

| Month | Issue-eligible ($n$) | Observable ($n$, unobs %) | Rescued long FN | 1:1 pairs | Upstream cong. (Real / Plc, ratio) | Broad post-res. (Real / Plc, ratio) | Wedge uncond. (Real / Plc, ratio) | Wedge cond. \| prop ($n_{\mathrm{prop}}$ R/P) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2023-05 | 13,982 | 13,947 (0.25%) | 22 | 13,087 | 11.04% / 4.06% (2.72×) | 4.84% / 2.67% (1.81×) | 3.39% / 1.28% (2.65×) | 53.7% (41) / 61.5% (13) |
| 2023-10 | 14,491 | 14,448 (0.30%) | 27 | 13,388 | 12.56% / 4.53% (2.77×) | 5.32% / 2.79% (1.91×) | 4.42% / 2.02% (2.19×) | 80.0% (35) / 65.0% (20) |
| 2024-05 | 14,203 | 14,150 (0.37%) | 26 | 13,295 | 12.53% / 4.70% (2.67×) | 5.54% / 2.79% (1.99×) | 4.03% / 2.15% (1.87×) | 61.5% (39) / 92.9% (14) |
| 2024-10 | 15,339 | 15,283 (0.37%) | 30 | 14,157 | 11.40% / 4.76% (2.39×) | 4.87% / 2.89% (1.69×) | 5.00% / 1.07% (4.67×) | 68.8% (48) / 58.3% (12) |
| 2024-11 | 14,333 | 14,295 (0.27%) | 21 | 13,322 | 10.81% / 4.04% (2.68×) | 4.71% / 2.41% (1.95×) | 5.03% / 1.72% (2.92×) | 81.1% (37) / 90.9% (11) |
| **Total** | **72,348** | **72,123 (0.31%)** | **126** | **67,249** | **2.39–2.77×** | **1.69–1.99×** | **1.87–4.67×** | Small-denom. (11–20) |

### 3.2 Time-restricted prediction and missing-outcome sensitivity

The November 2024 prediction cohort contains 13,969 issued cases, 13,931 observable outcomes and 38 missing outcomes (0.27%). Among observed outcomes, 1,244 are positive (8.93%). Assigning every missing outcome negative or positive gives valid prevalence bounds of 8.91–9.18%. The two uniform-label AUROCs below are sensitivity scenarios, not general worst-case AUROC bounds: mixed assignments can produce more extreme rank statistics.

| Feature rung | 2024-05 HGB (LR) | 2024-10 HGB (LR) | 2024-11 10 m HGB (LR) | 2024-11 HGB ECE | 2024-11 Uniform-imputation AUROCs | 2024-11 5 m HGB (LR) |
|---|---:|---:|---:|---:|---:|---:|
| Info-0 (geometry + clock) | 0.6072 (0.5985) | 0.6091 (0.5868) | 0.5930 (0.5705) | 0.0059 | [0.5923, 0.5964] | 0.5938 (0.5821) |
| Info-1 (+ pre-incident volume) | 0.6320 (0.6243) | 0.6275 (0.6070) | 0.6160 (0.5871) | 0.0022 | [0.6156, 0.6168] | 0.6220 (0.5994) |
| **Info-2 (real-time detectors only)** | **0.7398 (0.7166)** | **0.7460 (0.7073)** | **0.7478 (0.7088)** | **0.0103** | **[0.7467, 0.7473]** | **0.7395 (0.6922)** |
| **Info-3 (+ archived incident type)** | **0.7518 (0.7362)** | **0.7586 (0.7325)** | **0.7611 (0.7303)** | **0.0081** | **[0.7604, 0.7606]** | **0.7592 (0.7237)** |
| Info-4a (retrospective + duration) | 0.7858 (0.7664) | 0.7862 (0.7592) | 0.7863 (0.7566) | 0.0037 | [0.7853, 0.7857] | 0.7800 (0.7471) |
| Info-4b (retrospective + full S0 sev.) | 0.8442 (0.8396) | 0.8465 (0.8369) | 0.8520 (0.8423) | 0.0029 | [0.8486, 0.8518] | 0.8573 (0.8475) |
| Info-4c (retrospective + wave terms) | 0.8540 (0.8408) | 0.8508 (0.8350) | 0.8549 (0.8422) | 0.0067 | [0.8415, 0.8551] | 0.8643 (0.8486) |

The exact 30-epoch MLP trained on Info-3 was evaluated at the fixed final epoch; the reported diagnostic checkpoints were at epochs 1 -> 5 -> 15 -> 30 (validation 2024-10 AUROC 0.6481 -> 0.7407 -> 0.7530 -> 0.7543, log-loss 0.3015 -> 0.2743) and achieves 0.7519 on 2024-11. Staged HGB iterations 1 -> 10 -> 20 -> 40 reach 0.7253 -> 0.7431 -> 0.7549 -> 0.7584 on 2024-10 (log-loss 0.3066 -> 0.2705).

### 3.3 Adaptive prediction-set replay with delayed feedback (gamma = 0.01) and reliability–abstention frontier

The class-conditional adaptive procedure uses $\gamma=0.01$ and updates $\alpha_{t+1,y}=\operatorname{clip}\{\alpha_{t,y}+\gamma(\alpha_{\mathrm{target}}-\mathrm{err}_t),0.001,0.999\}$ when feedback is released. Recorded median delays are 20 min for positive and 60 min for negative outcomes; 13,915 updates occurred before the last prediction, with 16 still pending. Final-window observation completeness also determines feedback admission. The following coverage values describe this observable-cohort replay rather than a fully causal operational feedback system.

| Method on 2024-11 (alpha = 0.10, gamma = 0.01) | Marginal cov. | Positive cov. | Negative cov. | Ambiguous {0,1} | Empty {} | Singleton {1} (PPV) |
|---|---:|---:|---:|---:|---:|---:|
| Info-2 Static split marginal | 91.15% | 0.88% | 100.00% | 0.20% | 0.00% | 0.00% (—) |
| Info-2 Static split Mondrian | 89.96% | 89.55% | 90.00% | 56.35% | 0.00% | 12.66% (28.02%) |
| Info-2 Delayed marginal ACI | 90.05% | 13.02% | 97.60% | 4.20% | 3.27% | 0.00% (—) |
| **Info-2 Delayed Mondrian ACI** | **89.98%** | **89.63%** | **90.01%** | **56.23%** | **0.00%** | **12.55% (27.52%)** |
| Info-2 Immediate-oracle Mondrian ACI | 90.00% | 89.63% | 90.04% | 56.32% | 0.00% | 12.50% (27.44%) |
| **Info-3 Delayed Mondrian ACI** | **89.96%** | **89.63%** | **89.99%** | **53.83%** | **0.00%** | **12.78% (28.65%)** |
| Info-3 Immediate-oracle Mondrian ACI | 89.99% | 89.63% | 90.03% | 53.53% | 0.00% | 12.63% (28.12%) |

Sweeping target miscoverage $\alpha \in \{0.05, 0.10, 0.15, 0.20\}$ under delayed Mondrian ACI yields the explicit operational frontier on 2024-11:
- Info-2: positive coverage 94.77% -> 89.63% -> 84.32% -> 79.18%, ambiguous {0,1} rate 74.09% -> 56.23% -> 41.38% -> 26.67%, singleton {1} rate 6.78% -> 12.55% -> 17.76% -> 22.93% (PPV 32.70% -> 27.52% -> 23.28% -> 20.91%).
- Info-3: positive coverage 94.77% -> 89.63% -> 84.41% -> 79.42%, ambiguous {0,1} rate 72.61% -> 53.83% -> 39.57% -> 25.41%, singleton {1} rate 7.02% -> 12.78% -> 18.00% -> 23.05% (PPV 34.46% -> 28.65% -> 24.25% -> 21.27%).

---

## Supplementary Note 4: Microscopic simulation comparisons

### 4.1 Implemented controller equations, bounded density and Common-OD accounting

The equations below describe the implemented pressure-control variants; they are not exact reproductions of the cited movement-level algorithms. For any physical block $B$ composed of edges $e \in B$ with lengths $\ell_e$, lane counts $n_e$, current vehicle counts $N_e(t)$ and jam spacing $\ell_{\mathrm{veh}} = 7.0\text{ m}$:

$$\rho_B(t) = \min\!\left(1,\; \max\!\left(0,\; \frac{\sum_{e \in B} N_e(t)}{\max\!\left(1,\; \sum_{e \in B} \ell_e n_e / 7.0\right)}\right)\right) \in [0, 1].$$

Physical-block aggregation reduces the influence of short edge fragments. Utilization is then capped at one by definition; its maximum of one is not an independent physical-density test. The implemented capacity-aware pressure function is:

$$\tilde{\psi}_\beta(\rho) = \frac{(1 - \beta)\rho}{1 - \beta\rho} \in [0, 1], \qquad \beta \in [0, 0.95].$$

The controlled three-signal zone uses main-road and cross-street phases, nominal minimum green of 12 s, yellow of 3 s and all-red clearance of 2 s, with observations delayed by $\tau_{\mathrm{blind}}$. The equations below specify the implementations. Movement-level continuous green across directional states is a separate constraint from these nominal phase parameters.

For every scheduled vehicle $i$, using independent demand-generation and route-choice random streams, **Common-OD finite-horizon excess travel time** evaluates:

$$T^{\mathrm{exc}}_i = \max\!\left(0,\; \min(t_{i,\mathrm{arr}}, H) - t_{i,\mathrm{dep}} - \min\!\left(T^{\mathrm{ff}}_{i,\mathrm{OD}},\, H - t_{i,\mathrm{dep}}\right)\right),$$

with $t_{i,\mathrm{arr}} = H$ for unfinished and unentered vehicles ($H = 2,700\text{ s}$ on Real-OSM; $2,400\text{ s}$ on controlled corridors).

### 4.2 Parameter selection and baseline comparison

The comparison includes 2,820 test runs, 440 parameter-selection runs and 20 baseline comparisons. Existing test summaries record no teleports and 10 collision warnings (none in Paris main comparisons; 2 in the SLC fixed baseline). City-corridor parameter selection used seeds 201–210; controlled-corridor cases used fixed defaults. Selected parameters were:

### 4.3 Suite B Real-OSM main, diversion, directional and latency tables

| City & condition | Policy | Mean excess (veh-h) | $\Delta$ vs fixed [95% CI] | Mean unentered | Collisions |
|---|---|---:|---:|---:|---:|
| **Paris BSG (0%, $N=30$)** | Fixed timing | 169.74 | 0.00% | 107.5 | 0 |
| | Local retiming | 175.59 | +3.45% [−2.38, +9.51] | 139.3 | 0 |
| | Aggregate pressure | 196.29 | **+15.64% [+8.97, +22.55]** | 202.7 | 0 |
| | Incident-aware aggregate pressure | 209.20 | **+23.25% [+14.20, +31.97]** | 248.0 | 0 |
| | Capacity-aware pressure variant | 197.38 | **+16.28% [+11.13, +21.62]** | 209.6 | 0 |
| | Upstream metering without hold | 170.15 | +0.24% [−4.85, +5.36] | 119.2 | 0 |
| | Fixed-duration hold | 170.62 | +0.52% [−4.92, +5.71] | 123.4 | 0 |
| | Storage-aware hold | 173.56 | +2.25% [−1.46, +6.03] | 116.4 | 0 |
| **SLC 700 E (0%, $N=30$)** | Fixed timing | 178.67 | 0.00% | 103.2 | 2 |
| | Local retiming | 256.18 | **+43.38% [+14.59, +81.75]** | 188.6 | 0 |
| | Aggregate pressure | 187.81 | +5.11% [−29.03, +57.82] | 116.0 | 0 |
| | Incident-aware aggregate pressure | 284.76 | **+59.38% [+14.94, +119.49]** | 289.2 | 0 |
| | Capacity-aware pressure variant | 220.47 | +23.40% [−14.06, +77.07] | 168.5 | 0 |
| | Upstream metering without hold | 203.00 | +13.62% [−11.67, +50.14] | 131.8 | 0 |
| | Fixed-duration hold | 149.26 | −16.46% [−37.47, +11.60] | 43.9 | 0 |
| | Storage-aware hold | 215.34 | +20.53% [−9.98, +62.20] | 159.8 | 0 |
| **SLC 700 E (20% bypass, $N=20$)** | Fixed timing | 177.76 | 0.00% (vs same-div) | 97.7 | 0 |
| | Incident-aware aggregate pressure | 287.54 | **+61.76% [+6.85, +146.32]** | 260.1 | 0 |
| | Capacity-aware pressure variant | 173.31 | −2.50% [−37.66, +57.25] | 105.0 | 0 |
| | **Storage-aware hold** | **110.17** | **−38.02% [−54.72, −12.78]** | **0.0** | **0** |
| **SLC 700 E (SB-only dir., $N=20$)** | Directional capacity-aware pressure variant | 224.49 | +17.00% [−30.27, +88.89] | 161.9 | 0 |
| | **Directional storage-aware hold** | **120.67** | **−37.11% [−51.42, −15.39]** | **0.0** | **0** |

Direct paired comparisons in Paris (N = 30): Storage-aware hold beat Capacity-aware pressure variant by -12.07% [-16.12, -8.07] (86.7% win rate), Aggregate pressure by -11.58% [-16.51, -6.42] (83.3%) and Incident-aware aggregate pressure by -17.04% [-22.02, -11.29] (83.3%). In SLC directional phasing (N = 20), Directional storage-aware hold beat Directional capacity-aware pressure variant by -46.25% [-60.89, -22.45] (85.0% win rate). Under Paris 20% / 40% diversion (N = 20), Gregoire (+17.86% / +12.59%) and incident-aware aggregate pressure (+19.73% / +9.80%) remained significantly harmful vs same-diversion fixed timing while Storage-aware hold remained neutral (+1.39% / -0.47%; -5.34% / -5.26% vs 0%-bypass fixed).

**Six-subgroup Common-OD equity ledger (Storage-aware hold / Directional storage-aware hold vs matched fixed baseline):**

| Subgroup | Paris 0% $\Delta$ (s/veh, % [CI]) | SLC 0% $\Delta$ (s/veh, % [CI]) | SLC 20% bypass $\Delta$ (s/veh, % [CI]) | SLC SB-only dir. $\Delta$ (s/veh, % [CI]) |
|---|---:|---:|---:|---:|
| main_affected | −1.4 s (−0.2% [−3.2, +2.9]) | +68.0 s (+18.8% [−2.3, +43.8]) | **−89.5 s (−25.1% [−40.6, −5.2])** | **−78.1 s (−20.7% [−33.5, −6.0])** |
| main_opposing | — (one-way EB) | +45.9 s (+18.6% [−22.9, +86.5]) | **−133.0 s (−55.1% [−70.9, −23.5])** | **−164.4 s (−58.7% [−70.7, −33.0])** |
| crit_cross | +18.3 s (+13.3% [−1.5, +30.0]) | +37.1 s (+32.7% [−13.4, +92.3]) | **−65.0 s (−48.5% [−66.4, −16.4])** | **−49.9 s (−41.2% [−56.5, −16.2])** |
| upstream_cross | +21.1 s (+5.8% [−3.6, +16.8]) | +31.4 s (+20.7% [−28.2, +105.9]) | **−91.0 s (−63.9% [−77.3, −32.7])** | **−115.2 s (−67.0% [−77.9, −41.1])** |
| downstream_cross | −0.3 s (−0.3% [−0.9, +0.2]) | +38.3 s (+64.7% [−5.3, +167.4]) | **−47.3 s (−53.3% [−73.3, −10.0])** | **−24.3 s (−37.5% [−54.0, −10.9])** |
| bypass_diverted | — | — | −30.0 s (−8.3% [−27.7, +7.3]) | — |

### 4.4 Suites A1 & A2 causal isolation and 9-point reporting-latency sweep

| Isolation setting | Capacity-aware pressure variant vs fixed | Fixed-duration hold vs fixed | Storage-aware hold vs fixed |
|---|---:|---:|---:|
| **Suite A1**: SLC $\Delta = 180\text{ s}$ ($N=20$) | **+69.33% [+8.42, +156.62]** | −0.17% [−2.06, +1.73] | +0.93% [−1.71, +4.99] |
| **Suite A1**: SLC $\Delta = 300\text{ s}$ ($N=20$) | −1.61% [−32.31, +37.53] | **−38.77% [−55.39, −11.43]** | −9.37% [−45.88, +60.74] |
| **Suite A1**: SLC $\Delta = 420\text{ s}$ ($N=20$) | +5.94% [−28.81, +55.17] | +31.01% [−5.72, +80.21] | +17.63% [−12.70, +59.23] |
| **Suite A1**: SLC $\Delta = 540\text{ s}$ ($N=20$) | +14.20% [−4.14, +38.04] | −4.36% [−21.61, +17.54] | +0.39% [−14.92, +19.30] |
| **Suite A2**: 150 m, two lanes, fixed / matched offsets | +6.24% / **+71.66% [+14.7, +166.2]** | −6.55% / **+31.01% [+12.6, +53.2]** | −11.71% / **+67.99% [+12.0, +148.3]** |
| **Suite A2**: 250 m, two lanes, fixed / matched offsets | −15.39% / −12.37% | +4.93% / **−45.63% [−61.2, −16.6]** | **−35.02% [−53.3, −6.7]** / −37.51% |
| **Suite A2**: 350 m, two lanes, fixed / matched offsets ($N=30/20$) | **+40.64% [+3.2, +88.5]** / +30.57% | +11.51% / +17.35% | +13.38% / −0.14% |
| **Suite A2**: 350 m, three lanes, fixed offsets ($N=30$) | −19.97% [−47.1, +25.2] | +32.73% [−4.1, +87.0] | +9.96% [−22.2, +57.6] |
| **Suite A2**: 450 m, two lanes, fixed / matched offsets | **−28.45% [−49.4, −3.7]** / +31.57% | −28.86% / +20.43% | −28.06% / +15.53% |

Nine-point reporting latency sweep ($\tau_{\mathrm{blind}} \in \{0, 30, 60, 90, 120, 180, 240, 300, 420\}\text{ s}$, $N = 20$):
- **Paris BSG**: Capacity-aware pressure variant = +17.42%, +15.36%, +23.53%, +23.11%, +23.16%, +24.80%, +25.68%, +28.13%, +27.73% (all nine 95% CIs strictly positive); Storage-aware hold = +4.26%, +1.36%, +0.56%, +5.49%, −3.03%, +2.10%, +2.80%, −3.94% [−6.66, −1.65], −1.19%.
- **SLC 700 E**: Capacity-aware pressure variant = +66.77%, +2.29%, +11.81%, +58.35%, +65.38%, +105.14%, +41.14%, +116.10%, +105.99%; Storage-aware hold = −10.45%, +11.96%, −10.06%, −35.23% [−49.84, −12.62], −24.73%, −10.42%, +28.50%, −21.47%, −12.12%.

---

## Supplementary Note 5: Data sources

### Public dataset identifiers and licenses

| City / archive | Persistent identifier / portal | Scope used in study | License / access |
|---|---|---|---|
| NGSIM Peachtree & Lankershim | https://doi.org/10.21949/1504477 | 0.1-s vehicle trajectories & official Peachtree signal logs | US Public Domain (FHWA) |
| UDOT Signal 7181 / 700 East | https://doi.org/10.5281/zenodo.8229485 | 0.1-s ATSPM logs & 21-sheet BIFF8 configuration workbook | CC BY 4.0 (Zenodo) |
| California TraffiDent (PeMS/CHP) | NeurIPS 2025 Datasets & Benchmarks [33] | Five monthly incident & 5-min loop detector cohorts | Open research benchmark |
| Songdo Traffic drone dataset | https://doi.org/10.5281/zenodo.17924857 | Single-approach local kinematics & hover-overlap audit | CC BY 4.0 (Zenodo) |
| Paris permanent loop counts | https://opendata.paris.fr | Hourly loop occupancy/flow & road-closure records | Open Licence 2.0 (Etalab) |
| Austin arterial Bluetooth & 911 | data.austintexas.gov (v7zg-5jg9, dx9v-zd7x, p53x-x73x) | 15-min travel times, incidents and signal locations | Public Domain (City of Austin) |
| Salt Lake City & Paris street maps | OpenStreetMap (© OpenStreetMap contributors) | Exact road geometry for SUMO microscopic subnetworks | ODbL 1.0 |

