# Supplementary Information

**Propagation, information and storage bounds on urban traffic disruptions**

---

## Contents

- **Supplementary Note 1**: Analytical kinematic derivations, signal-interrupted secant bounds and scope of the 15 Lean 4 theorems
- **Supplementary Note 2**: Multi-city empirical audits (UDOT BIFF8 & 5,471-cycle ATSPM, NGSIM Peachtree/Lankershim, Songdo, Paris and Austin)
- **Supplementary Note 3**: California five-month issue-time cohort, Manski bounds, prospective ladders and delayed-feedback online adaptive conformal inference
- **Supplementary Note 4**: Code-synchronized microscopic SUMO benchmark (3,280 manifest-verified runs), calibration grids, isolation suites and six-subgroup ledgers
- **Supplementary Note 5**: Transparent 50-reference verification-tier table, municipal dataset identifiers and bounded verification scope

---

## Supplementary Note 1: Analytical kinematic derivations and Lean 4 formalization

### 1.1 Two-front reach with arbitrary pre-existing standing queue

Consider a homogeneous corridor link governed by a triangular fundamental diagram with free-flow speed $v_f > 0$, backward release wave speed $w > 0$, jam density $k_j > 0$ and capacity $Q = v_f w k_j / (v_f + w)$. Suppose a pre-existing standing queue of length $x_0 \ge 0$ is present at blockage onset $t_0 = 0$, and an obstruction of duration $\Delta > 0$ restricts discharge to $q_{\mathrm{res}} < q_{\mathrm{in}} < Q$, driving the queue tail upstream at shock speed $s = (q_{\mathrm{in}} - q_{\mathrm{res}})/(k_b - k_{\mathrm{in}}) \in (0, w)$, where $k_b = k_j - q_{\mathrm{res}}/w$ and $k_{\mathrm{in}} = q_{\mathrm{in}}/v_f$. At capacity restoration $t_c = \Delta$, the queue tail lies at $x_0 + s\Delta$. For $t \ge \Delta$, the growing tail trajectory $x_{\mathrm{tail}}(t) = x_0 + s t$ and the forward-launched clearing wave $x_{\mathrm{rel}}(t) = w(t - \Delta)$ intersect at:

$$t^*(x_0) = \frac{x_0 + w\Delta}{w - s} = \Delta + \frac{x_0 + s\Delta}{w - s}, \qquad x^*(x_0) = \frac{w(x_0 + s\Delta)}{w - s}.$$

When $x_0 = 0$, this reduces identically to the classical maximum queue reach formula of Taylor et al. (2017, Eq. (10)), $x^*(0) = s w \Delta / (w - s)$. Placing an upstream intersection at distance $L > x_0$ defines the blockage-end dimensionless extent $\Phi = (x_0 + s\Delta)/L$ and the maximum reach ratio $\Psi = x^*(x_0)/L$. Strict post-reopening first arrival with strictly positive blocking duration occurs if and only if $\Phi < 1 < \Psi$, equivalently:

$$x_0 + s\Delta < L < \frac{w(x_0 + s\Delta)}{w - s}.$$

In this open analytical shadow wedge, first arrival occurs strictly after reopening at lag $t_{\mathrm{reach}} - \Delta = (L - x_0)/s - \Delta > 0$, and the upstream junction remains obstructed over the strictly positive interval:

$$\tau_{\mathrm{obs}}(L) = t_{\mathrm{clear}}(L) - t_{\mathrm{reach}}(L) = \left(\Delta + \frac{L}{w}\right) - \frac{L - x_0}{s} = \frac{w(x_0 + s\Delta) - L(w - s)}{sw} > 0.$$

At the boundary $L = x^*(x_0)$, contact collapses to instantaneous zero-measure grazing ($\tau_{\mathrm{obs}} = 0$), where first-arrival lag equals catch-up lag $(x_0 + s\Delta)/(w - s)$.

### 1.2 Signal-interrupted secant release speed and demand-coupled non-monotonicity

Across periodic signal cycles of length $C$ with effective green ratio $\gamma = g/C \in (0, 1)$, red intervals of length $(1 - \gamma) C$ interrupt backward release-wave propagation. Over a cycle-averaged discharge traverse, the exact secant release speed is:

$$\bar{w}_{\mathrm{sec}}(\gamma) = \frac{\gamma w v_f}{v_f + (1 - \gamma) w}.$$

Because $(1 - \gamma) w > 0$ for all $v_f, w > 0$ and $\gamma \in (0, 1)$, $\bar{w}_{\mathrm{sec}}(\gamma)$ lies strictly below the naive linear scaling $\gamma w$. For $w = 5\text{ m s}^{-1}$, $v_f \in [15, 18]\text{ m s}^{-1}$ and $\gamma \in [0.46, 0.56]$, exact rational evaluation yields $\bar{w}_{\mathrm{sec}} \in [115/59, 252/101]\text{ m s}^{-1} = [1.94915, 2.49505]\text{ m s}^{-1}$ (contained strictly in $[1.9491, 2.4951]\text{ m s}^{-1}$). Furthermore, lowering $\gamma$ does **not** universally widen the shadow wedge when upstream arrival demand scales with signalized capacity. Under $v_f = 15\text{ m s}^{-1}$, $w = 5\text{ m s}^{-1}$, $k_j = 1\text{ veh m}^{-1}$ ($Q = 15/4$), bottleneck discharge $q_{\mathrm{res}} = Q/2 = 15/8$, and demand-coupled arrival $q_{\mathrm{in}}(\gamma) = 0.8 \gamma Q = 3\gamma$, reducing $\gamma$ from $1.00$ to $0.65$ keeps both operating points strictly within $q_{\mathrm{res}} < q_{\mathrm{in}}(\gamma) < \gamma Q$, yet **strictly decreases** the wave-speed ratio $s/\bar{w}_{\mathrm{sec}}$ from $9/17 \approx 0.5294$ down to $67/1287 \approx 0.0521$.

### 1.3 Scope and inventory of the 15 Lean 4 machine-checked theorems

All 15 theorems in `formal_proofs/CascadeWaveTheorems.lean` compile under pure Lean 4 core (`lean`, exit code 0, zero `sorry`, zero custom axioms, exact integer/rational cross-multiplication without floating-point arithmetic or `native_decide`). **Explicit scope**: these proofs certify exact algebraic inequalities, rational corner bounds, counterexamples, pressure normalization bounds and discrete finite-horizon vehicle/time conservation identities; they do not constitute partial-differential-equation entropy-solution proofs or closed-loop multi-intersection Lyapunov stability theorems.

| # | Lean 4 theorem identifier | Verified mathematical statement |
|---|---|---|
| 1 | `theorem_1a_two_front_exact_meeting` | Exact meeting identity at $t^* = w\Delta/(w - s)$, $x^* = sw\Delta/(w - s)$ (Taylor et al. 2017 Eq. 10) |
| 2 | `theorem_1b_open_contact_positive_duration` | Strict open shadow wedge ($s\Delta < L < x^*$) implies positive arrival lag and $\tau_{\mathrm{obs}} > 0$ |
| 3 | `theorem_1b_grazing_equality_zero_duration` | Boundary equality $L = x^*$ implies $\tau_{\mathrm{obs}} = 0$ and arrival lag $=$ catch-up lag |
| 4 | `theorem_1c_lag_ordering` | Strict bound $0 < L/s - \Delta \le s\Delta/(w - s)$ across the post-reopening shadow band |
| 5 | `theorem_1d_initial_queue_two_front` | Generalization to arbitrary pre-existing queue $x_0 \ge 0$: $t^* = (x_0 + w\Delta)/(w - s)$, $x^* = w(x_0 + s\Delta)/(w - s)$ |
| 6 | `theorem_2a_secant_strictly_below_linear` | Strict inequality $\bar{w}_{\mathrm{sec}}(\gamma) < \gamma w$ for all $v_f, w > 0$, $\gamma \in (0, 1)$ |
| 7 | `theorem_2b_exact_secant_corner_bounds` | Exact rational corner evaluation: $115/59 \in (1.9491, 1.9492)$ and $252/101 \in (2.4950, 2.4951)\text{ m s}^{-1}$ |
| 8 | `theorem_2c_green_ratio_non_monotonicity_counterexample` | Demand-coupled counterexample: lowering $\gamma$ from $1$ to $0.65$ lowers $s/\bar{w}_{\mathrm{sec}}$ from $9/17$ to $67/1287$ |
| 9 | `theorem_3_horizon_inversion_monotone` | Monotone contraction of actionable lead time $\Lambda$ under detector offset, aggregation, reporting and execution lags |
| 10 | `theorem_4a_exact_vehicle_conservation` | Exact cumulative vehicle conservation $(A - N_{\mathrm{in}}) + (N_{\mathrm{in}} - N_{\mathrm{out}}) + N_{\mathrm{out}} = A$ |
| 11 | `theorem_4b_upstream_storage_phase_boundary` | Exact upstream non-overflow iff $(q_{\mathrm{up}} - c_{\mathrm{hold}}) H_{\mathrm{hold}} \le K_{\mathrm{up}} - I_0$ |
| 12 | `theorem_4c_normalized_gregoire_pressure_bounds` | Strictly positive denominator $dq - bp > 0$ and exact $[0, 1]$ boundedness of $\tilde{\psi}_\beta(\rho)$ |
| 13 | `theorem_4c_normalized_gregoire_pressure_endpoints` | Exact boundary identities $\tilde{\psi}_\beta(0) = 0$ and $\tilde{\psi}_\beta(1) = 1$ |
| 14 | `theorem_4c_normalized_gregoire_pressure_monotone` | Strict monotonicity $\rho_1 < \rho_2 \implies \tilde{\psi}_\beta(\rho_1) < \tilde{\psi}_\beta(\rho_2)$ for $\beta \in [0, 1)$ |
| 15 | `theorem_4d_common_od_finite_horizon_conservation` | Common-OD finite-horizon total occupancy-time conservation across arrived, unfinished and unentered cohorts |

---

## Supplementary Note 2: Multi-city empirical protocols and full endpoint tables

### 2.1 UDOT Signal 7181: full BIFF8 audit, preemption verification and 5,471-cycle ATSPM

All 21 relational worksheets of `All Important tables.xls` (109 DIFAT sectors, 30,606 shared strings, 32,965 detector records, 192 approaches) were decoded with a pure-Python OLE2/BIFF8 parser, verifying single-version active channel assignments across the 10-signal 700 East corridor (Salt Lake City). Auditing Signal 7181 controller event codes across May 2019 confirmed **0 active preemption entries (`EC 105`)** and **33 input-only preemption call events (`EC 102`/`104`)**; accordingly, no active emergency preemptions are claimed.

For the clean weekday evening-peak analysis (`N = 5,471` cycles across 23 days and 46 day-by-approach clusters), cycle boundaries were extracted directly from official phase-change codes (`EC 1` green begin, `EC 10` red begin, truncated strictly at the subsequent `EC 10`). Advance-detector saturation (116–119 m upstream) was evaluated using strictly causal trailing 5-s mean occupancy ($\ge 0.35$).

| UDOT Signal 7181 regime | Cycles ($n$) | Any adv. reach ($n$, rate) | Day-cluster 95% CI | Day×approach 95% CI | Strict post-green 1st reach ($n$, rate) | Day-cluster 95% CI | Median post-green lag (IQR) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Subcritical ($\Psi < 1$) | 4,776 | 372 (7.79%) | [7.10, 8.49]% | [6.84, 8.79]% | 164 (3.43%) | [2.99, 3.89]% | 18.0 s (10.0–27.0) |
| Shadow wedge ($\Phi < 1 \le \Psi$) | 691 | 92 (13.31%) | [11.37, 15.47]% | [11.37, 15.47]% | 38 (5.50%) | [4.04, 7.19]% | 28.0 s (18.2–49.2) |
| Supercritical ($\Phi \ge 1$) | 4 | 0 (0.00%) | [0.00, 0.00]% | [0.00, 0.00]% | 0 (0.00%) | [0.00, 0.00]% | — |
| **Wedge vs subcritical** | — | **1.71× ($P = 5.05 \times 10^{-6}$)** | — | — | **1.60× ($P = 0.0095$)** | — | **+10.0 s median shift** |

To compare kinematic models without spatial-support asymmetry, all four mass-conserving models were evaluated on the identical 30-m stop-line detector zone (`Early May` May 1–18, $n = 28$ approach-days; `Late May` May 21–31, $n = 18$; two through lanes, $w = 5.0\text{ m s}^{-1}$):

| Model (Signal 7181, matched 30 m zone) | Early May 10 s RMSE | Early May $\Delta$ vs CycleAvg | Early May $r$ | Early May max mass error | Late May 10 s RMSE | Late May $\Delta$ vs CycleAvg | Late May $r$ | Late May max mass error |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Cycle-averaged inflow (`CycleAvg`) | 0.6367 | 0.00% | 0.1058 | $5.85 \times 10^{-10}$ | 0.6144 | 0.00% | 0.1192 | $6.96 \times 10^{-10}$ |
| Zero-wave point queue (`PointQueue`) | 0.4532 | −28.82% | 0.6337 | $1.57 \times 10^{-10}$ | 0.4422 | −28.02% | 0.6273 | $1.72 \times 10^{-10}$ |
| Newell Link Transmission (`Newell_LTM`) | 0.4189 | −34.21% | 0.6782 | $0.00$ | 0.4064 | −33.85% | 0.6750 | $0.00$ |
| Godunov Cell Transmission (`Godunov_CTM`) | 0.4135 | −35.06% | 0.6796 | $1.05 \times 10^{-10}$ | 0.3994 | −35.00% | 0.6809 | $1.14 \times 10^{-10}$ |

Across the full 10-signal UDOT corridor ($n = 548$ saturation episodes), temporal downsampling from 10-s raw logs reduces retained saturation duration as follows: 10 s (`100.0%`), 30 s (`69.6%`), 1 min (`47.6%`), 5 min (`11.9%`), 15 min (`7.7%`) and 60 min (`4.8%`).

### 2.2 NGSIM Peachtree Street and Lankershim Boulevard (0.1-s session-separated audit)

Both recording sessions per site were strictly partitioned via the frame-anchored epoch base $\mathrm{round}((\mathrm{Global\_Time} - 100\,\mathrm{Frame\_ID})/10^4)\times 10^4$ to eliminate cross-session `Vehicle_ID` reuse, matching 100% of through-moving vehicles to official FHWA vehicle lengths (`v_length`). On Peachtree Street, official FHWA signal-change logs (`BG_Thru`, `BR_Thru`) achieved 81.49% overall moving-trajectory stop-line alignment (reaching 94.78% at Int 2 NB and 95.66% at Int 3 NB in `1245–0100`, and 91.21% at Int 2 SB and 91.34% at Int 3 SB in `0400–0415`).

| NGSIM site & onset source | Raw rows (sessions) | Through vehicles (`v_length` matched) | Candidate lane-cycles | Growth $\ge 5\text{ m}$ above red max | Growth $\ge 10\text{ m}$ above red max | Median growth / lag ($\ge 10\text{ m}$) | Strict `Int_ID` crossings | Virtual-loop FNR (10 s / 300 s) |
|---|---|---|---|---:|---:|---:|---:|---:|
| Peachtree (`official_fhwa_signal_change_log`) | 873,887 (`391,646` + `482,241`) | 1,965 / 1,965 | 148 | 28 (18.9%) | 18 (12.2%) | +14.78 m / +5.2 s | 0 / 148 | 43.88% (`43/98`) / 100.0% (`23/23`) |
| Lankershim (`motion_inferred_discharge_onset`) | 1,607,319 (`705,294` + `902,025`) | 2,439 / 2,439 | 246 | 25 (10.2%) | 12 (4.9%) | +14.68 m / +1.6 s | 0 / 246 | 28.31% (`94/332`) / 80.43% (`37/46`) |

Peak Peachtree single-lane expansion occurred during `0400–0415` on Section 2 NB Lane 1 (`L_official = 126.0 m`, official `BG_Thru` frame `7346`, red duration `55.4 s`): the contiguous rear-bumper tail grew from `25.8 m` (full-red maximum) to `69.66 m` (`+43.86 m`) at `+9.5 s` after official green onset.

### 2.3 Songdo, Paris and Austin scope audits

- **Songdo drone trajectories**: Inter-site distances are `258.7 m` (A–B), `303.0 m` (A–E) and `470.9 m` (B–E). Exact timestamp overlap across concurrent hover windows is only `60 s` (A–B) and `109 s` (A–E) in `AM3`, `66 s` (A–B) and `104 s` (A–E) in `AM4`, and **`0 s` three-way overlap (A–B–E)** in both sessions. Songdo therefore informs single-approach local kinematics only and is not used as cross-intersection propagation evidence.
- **Paris permanent loops (1-h bins, `Europe/Paris` CEST)**: Under strictly past-only 45-day rolling baselines, 1:1 paired road closures ($N = 149$ pairs) yielded upstream congestion of `38.26% [30.87, 46.31]` vs `24.16% [17.45, 31.54]` (`1.58×`, paired difference `+14.09 pp [+6.04, +22.82]`, two-sided Fisher $P = 0.0122$; full unpaired real $N = 163$: `38.65% [31.29, 46.01]`). Broad post-reopening 1-h windows overlapped (`20.13%` vs `18.12%`, $P = 0.769$). Under retrospective archive baselines ($N = 191$ pairs), the contrast was `34.03%` vs `16.75%` (`2.03×`, $P = 1.52 \times 10^{-4}$).
- **Austin 15-min Bluetooth links (`America/Chicago` CDT)**: Combined unambiguous pairs (`N = 123` real vs `114` comparison) produced a clean null (`19.51%` vs `19.30%`, Fisher $P = 1.0$). Decomposing direction provenance revealed only `1` explicit-address direction pair (`1/1` vs `0/1`) and `122/113` single-direction sensor-chain pairs (`18.85%` vs `19.47%`, $P = 1.0$).

---

## Supplementary Note 3: California five-month issue-time cohort and delayed-feedback ACI

### 3.1 Five-month H1 replication, issue-time observability and rescued long incidents

All five California months (`2023-05`, `2023-10`, `2024-05`, `2024-10`, `2024-11`) used frozen April 2023 corridor topology, exact Union-Find incident deduplication, strictly prior-month rolling baselines, full-window exclusion of all raw archived incidents from comparison slots, and issue-time eligibility requiring only detector availability in $[t_0 - 30\text{ min}, t_0 + 10\text{ min}]$.

| Month | Issue-eligible ($n$) | Observable ($n$, unobs %) | Rescued long FN | 1:1 pairs | Upstream cong. (Real / Plc, ratio) | Broad post-res. (Real / Plc, ratio) | Wedge uncond. (Real / Plc, ratio) | Wedge cond. \| prop ($n_{\mathrm{prop}}$ R/P) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `2023-05` | 13,982 | 13,947 (0.25%) | 22 | 13,087 | 11.04% / 4.06% (2.72×) | 4.84% / 2.67% (1.81×) | 3.39% / 1.28% (2.65×) | 53.7% (41) / 61.5% (13) |
| `2023-10` | 14,491 | 14,448 (0.30%) | 27 | 13,388 | 12.56% / 4.53% (2.77×) | 5.32% / 2.79% (1.91×) | 4.42% / 2.02% (2.19×) | 80.0% (35) / 65.0% (20) |
| `2024-05` | 14,203 | 14,150 (0.37%) | 26 | 13,295 | 12.53% / 4.70% (2.67×) | 5.54% / 2.79% (1.99×) | 4.03% / 2.15% (1.87×) | 61.5% (39) / 92.9% (14) |
| `2024-10` | 15,339 | 15,283 (0.37%) | 30 | 14,157 | 11.40% / 4.76% (2.39×) | 4.87% / 2.89% (1.69×) | 5.00% / 1.07% (4.67×) | 68.8% (48) / 58.3% (12) |
| `2024-11` | 14,333 | 14,295 (0.27%) | 21 | 13,322 | 10.81% / 4.04% (2.68×) | 4.71% / 2.41% (1.95×) | 5.03% / 1.72% (2.92×) | 81.1% (37) / 90.9% (11) |
| **Total** | **72,348** | **72,123 (0.31%)** | **126** | **67,249** | **2.39–2.77×** | **1.69–1.99×** | **1.87–4.67×** | Small-denom. (`11–20`) |

### 3.2 Issue-time prospective ladder, Manski worst-case bounds and exact model diagnostics

On prospectively held-out `2024-11` (`13,969` issued at 10-min lead time, `13,931` observable, `38` unobservable = `0.27%`, `1,244` positives = `8.93%`, Manski prevalence bounds `[8.91%, 9.18%]`), worst-case Manski AUROC bounds assign all 38 unobservable outcomes either `0` or `1`:

| Feature rung | `2024-05` HGB (LR) | `2024-10` HGB (LR) | `2024-11` 10 m HGB (LR) | `2024-11` HGB ECE | `2024-11` Manski AUROC bounds | `2024-11` 5 m HGB (LR) |
|---|---:|---:|---:|---:|---:|---:|
| `Info-0` (geometry + clock) | 0.6072 (0.5985) | 0.6091 (0.5868) | 0.5930 (0.5705) | 0.0059 | [0.5923, 0.5964] | 0.5938 (0.5821) |
| `Info-1` (+ pre-incident volume) | 0.6320 (0.6243) | 0.6275 (0.6070) | 0.6160 (0.5871) | 0.0022 | [0.6156, 0.6168] | 0.6220 (0.5994) |
| **`Info-2` (real-time detectors only)** | **0.7398 (0.7166)** | **0.7460 (0.7073)** | **0.7478 (0.7088)** | **0.0103** | **[0.7467, 0.7473]** | **0.7395 (0.6922)** |
| **`Info-3` (+ archived incident type)** | **0.7518 (0.7362)** | **0.7586 (0.7325)** | **0.7611 (0.7303)** | **0.0081** | **[0.7604, 0.7606]** | **0.7592 (0.7237)** |
| `Info-4a` (retrospective + duration) | 0.7858 (0.7664) | 0.7862 (0.7592) | 0.7863 (0.7566) | 0.0037 | [0.7853, 0.7857] | 0.7800 (0.7471) |
| `Info-4b` (retrospective + full S0 sev.) | 0.8442 (0.8396) | 0.8465 (0.8369) | 0.8520 (0.8423) | 0.0029 | [0.8486, 0.8518] | 0.8573 (0.8475) |
| `Info-4c` (retrospective + wave terms) | 0.8540 (0.8408) | 0.8508 (0.8350) | 0.8549 (0.8422) | 0.0067 | [0.8415, 0.8551] | 0.8643 (0.8486) |

The exact 30-epoch MLP trained on `Info-3` converges monotonically across epochs `1 -> 5 -> 15 -> 30` (validation `2024-10` AUROC `0.6481 -> 0.7407 -> 0.7530 -> 0.7543`, log-loss `0.3015 -> 0.2743`) and achieves `0.7519` on `2024-11`. Staged HGB iterations `1 -> 10 -> 20 -> 40` reach `0.7253 -> 0.7431 -> 0.7549 -> 0.7584` on `2024-10` (log-loss `0.3066 -> 0.2705`).

### 3.3 True delayed-feedback online ACI (`gamma = 0.01`) and reliability–abstention frontier

Production online ACI (`scripts/remote/v7_audit/run_v7_r2_ca_issue_time_and_delayed_aci.py`) uses exact step size `gamma = 0.01` (`alpha_{t+1,y} = clip(alpha_{t,y} + gamma * (alpha_target - err_t), 0.001, 0.999)`) updated strictly from a min-heap priority queue releasing feedback only once `t_avail <= t_issue` (median verification delay `20.0 min` for positives, `60.0 min` for negatives; mean `28.11` pending predictions in flight; `13,915` updates completed before month end with `16` still pending at horizon close).

| Method on `2024-11` (`alpha = 0.10`, `gamma = 0.01`) | Marginal cov. | Positive cov. | Negative cov. | Ambiguous `{0,1}` | Empty `{}` | Singleton `{1}` (PPV) |
|---|---:|---:|---:|---:|---:|---:|
| `Info-2` Static split marginal | 91.15% | 0.88% | 100.00% | 0.20% | 0.00% | 0.00% (—) |
| `Info-2` Static split Mondrian | 89.96% | 89.55% | 90.00% | 56.35% | 0.00% | 12.66% (28.02%) |
| `Info-2` Delayed marginal ACI | 90.05% | 13.02% | 97.60% | 4.20% | 3.27% | 0.00% (—) |
| **`Info-2` Delayed Mondrian ACI** | **89.98%** | **89.63%** | **90.01%** | **56.23%** | **0.00%** | **12.55% (27.52%)** |
| `Info-2` Immediate-oracle Mondrian ACI | 90.00% | 89.63% | 90.04% | 56.32% | 0.00% | 12.50% (27.44%) |
| **`Info-3` Delayed Mondrian ACI** | **89.96%** | **89.63%** | **89.99%** | **53.83%** | **0.00%** | **12.78% (28.65%)** |
| `Info-3` Immediate-oracle Mondrian ACI | 89.99% | 89.63% | 90.03% | 53.53% | 0.00% | 12.63% (28.12%) |

Sweeping target miscoverage $\alpha \in \{0.05, 0.10, 0.15, 0.20\}$ under delayed Mondrian ACI yields the explicit operational frontier on `2024-11`:
- `Info-2`: positive coverage `94.77% -> 89.63% -> 84.32% -> 79.18%`, ambiguous `{0,1}` rate `74.09% -> 56.23% -> 41.38% -> 26.67%`, singleton `{1}` rate `6.78% -> 12.55% -> 17.76% -> 22.93%` (PPV `32.70% -> 27.52% -> 23.28% -> 20.91%`).
- `Info-3`: positive coverage `94.77% -> 89.63% -> 84.41% -> 79.42%`, ambiguous `{0,1}` rate `72.61% -> 53.83% -> 39.57% -> 25.41%`, singleton `{1}` rate `7.02% -> 12.78% -> 18.00% -> 23.05%` (PPV `34.46% -> 28.65% -> 24.25% -> 21.27%`).

---

## Supplementary Note 4: Code-synchronized SUMO benchmark (3,280 runs)

### 4.1 Verbatim controller equations, bounded density and Common-OD accounting

All equations below match `scripts/remote/v7_audit/run_v7_r3_fair_sumo_worker.py` verbatim. For any physical block $B$ composed of edges $e \in B$ with lengths $\ell_e$, lane counts $n_e$, current vehicle counts $N_e(t)$ and jam spacing $\ell_{\mathrm{veh}} = 7.0\text{ m}$:

$$\rho_B(t) = \min\!\left(1,\; \max\!\left(0,\; \frac{\sum_{e \in B} N_e(t)}{\max\!\left(1,\; \sum_{e \in B} \ell_e n_e / 7.0\right)}\right)\right) \in [0, 1].$$

Aggregating short OSM edge fragments (such as Paris edge `668237354`, length `0.20 m`) into their physical block guarantees $\max \rho_B(t) \le 1.0$ identically across all 3,280 runs (`global_max_rho_observed = 1.0`). Normalized bounded capacity-aware pressure (`theorem_4c`) is:

$$\tilde{\psi}_\beta(\rho) = \frac{(1 - \beta)\rho}{1 - \beta\rho} \in [0, 1], \qquad \beta \in [0, 0.95].$$

At each controlled intersection inside the 3-signal zone, NEMA-safe controllers share identical `{MAIN_G, CROSS_G}` legal phases, `g_min = 12 s`, `yellow = 3 s`, `allred = 2 s` and a delayed ring buffer of length `tau_blind + 1`:
- **`Varaiya_MP_Std` / `Varaiya_MP_IncAware`**: computes $P_{\mathrm{main}} = s_{\mathrm{aff}}(n_{\mathrm{aff}} - n^{\mathrm{eff}}_{\mathrm{dn}}) + s_{\mathrm{opp}} n_{\mathrm{opp}}$ and $P_{\mathrm{cross}} = s_{\mathrm{cr}} n_{\mathrm{cr}}$, where `Varaiya_MP_IncAware` sets $n^{\mathrm{eff}}_{\mathrm{dn}} = \max(n_{\mathrm{dn}}, c_{\mathrm{dn}})$ at the incident junction during active blockage, and selects $\arg\max(P_{\mathrm{main}}, P_{\mathrm{cross}})$ via `select_argmax_phase`.
- **`Gregoire_CA_BP_Std`**: replaces queue counts with $\tilde{\psi}_\beta(\rho)$ using $w_{\mathrm{aff}} = \tilde{\psi}_\beta(\rho_{\mathrm{aff}}) - \tilde{\psi}_\beta(\rho^{\mathrm{eff}}_{\mathrm{dn}})$, $w_{\mathrm{opp}} = \tilde{\psi}_\beta(\rho_{\mathrm{opp}})$ and $w_{\mathrm{cr}} = \tilde{\psi}_\beta(\rho_{\mathrm{cr}})$, selecting $\arg\max(s_{\mathrm{aff}} w_{\mathrm{aff}} + s_{\mathrm{opp}} w_{\mathrm{opp}},\, s_{\mathrm{cr}} w_{\mathrm{cr}})$. In the directional appendix (`Gregoire_CA_BP_Std_Dir`), upstream meter junctions cut only the blocked southbound phase when $w_{\mathrm{aff}} < 0$ while optimizing opposing vs cross-street phases.
- **`SA_WH` / `SA_WH_Dir`**: active during the delayed incident flag and clearing-wave hold $\tau_{\mathrm{hold}} = \mathrm{round}(\kappa_{\mathrm{hold}} L_{\mathrm{block}}/w)$, computing headroom $h = \mathrm{clip}((\rho_{\mathrm{hi}} - \rho_{\mathrm{up}})/(\rho_{\mathrm{hi}} - \rho_{\mathrm{lo}}), 0, 1)$ (attenuated by `0.35` post-clearance when $\rho_{\mathrm{crit}} < 0.22$) and tapering main-corridor green between $g_{\mathrm{nom}}$ and $\max(g_{\min}, \mathrm{round}(s_{\min}(g_{\mathrm{nom}} + g_{\mathrm{cr}})))$ (hop weights `1.0` at first upstream meter and `0.72` at second).

For every scheduled vehicle $i$ generated by decoupled random streams (`demand_rng(seed * 7919 + 17)` vs `route_rng(seed * 104729 + 31)`), **Common-OD finite-horizon excess travel time** evaluates:

$$T^{\mathrm{exc}}_i = \max\!\left(0,\; \min(t_{i,\mathrm{arr}}, H) - t_{i,\mathrm{dep}} - \min\!\left(T^{\mathrm{ff}}_{i,\mathrm{OD}},\, H - t_{i,\mathrm{dep}}\right)\right),$$

with $t_{i,\mathrm{arr}} = H$ for unfinished and unentered vehicles ($H = 2,700\text{ s}$ on Real-OSM; $2,400\text{ s}$ on controlled corridors).

### 4.2 Manifest integrity, disjoint-seed calibration (440 runs) and preflight (20 runs)

Across all 54 test shards (`2,820` runs), manifest verification confirmed `0` missing keys, `0` unexpected keys, `0` duplicate keys, `0` teleports, `0` signal-safety violations, `global_max_rho_observed = 1.0`, `decoupled_demand_invariance_verified = True` and `10` total collision warnings (`0` across all Paris main runs; `2` in SLC fixed baseline). Fixed-grid calibration on disjoint seeds `201–210` (`440` runs total, `0` collisions/`0` teleports) selected:
- **SLC 700 East**: `Gregoire_CA_BP_Std` ($\beta = 0.50$, coupling $= 0.00$; best DEV `+43.01%`), `SA_WH` ($\rho_{\mathrm{lo}} = 0.25$, $\rho_{\mathrm{hi}} = 0.68$, $\kappa_{\mathrm{hold}} = 0.75$, $s_{\min} = 0.20$; best DEV `-15.43%`).
- **Paris BSG**: `Gregoire_CA_BP_Std` ($\beta = 0.75$, coupling $= 0.85$; best DEV `+21.99%`), `SA_WH` ($\rho_{\mathrm{lo}} = 0.25$, $\rho_{\mathrm{hi}} = 0.55$, $\kappa_{\mathrm{hold}} = 0.75$, $s_{\min} = 0.20$; best DEV `+3.09%`).
- **Preflight baseline equivalence** (controlled corridor $L = 350\text{ m}$, fixed offsets, seeds `201–210`, 20 runs): mean system time under $n = 2$ vs $n = 3$ upstream lanes differed by only `-1.03%` (`151.77` vs `150.20 veh-h`, `0.0` unentered in all 20 runs), confirming clean baseline matching prior to blockage.

### 4.3 Suite B Real-OSM main, diversion, directional and latency tables

| City & condition | Policy | Mean excess (veh-h) | $\Delta$ vs fixed [95% CI] | Mean unentered | Collisions |
|---|---|---:|---:|---:|---:|
| **Paris BSG (`0%`, $N=30$)** | `Baseline_Fixed` | 169.74 | 0.00% | 107.5 | 0 |
| | `Local_Retiming` | 175.59 | +3.45% [−2.38, +9.51] | 139.3 | 0 |
| | `Varaiya_MP_Std` | 196.29 | **+15.64% [+8.97, +22.55]** | 202.7 | 0 |
| | `Varaiya_MP_IncAware` | 209.20 | **+23.25% [+14.20, +31.97]** | 248.0 | 0 |
| | `Gregoire_CA_BP_Std` | 197.38 | **+16.28% [+11.13, +21.62]** | 209.6 | 0 |
| | `Upstream_NoHold` | 170.15 | +0.24% [−4.85, +5.36] | 119.2 | 0 |
| | `Upstream_FixedHold` | 170.62 | +0.52% [−4.92, +5.71] | 123.4 | 0 |
| | `SA_WH` | 173.56 | +2.25% [−1.46, +6.03] | 116.4 | 0 |
| **SLC 700 E (`0%`, $N=30$)** | `Baseline_Fixed` | 178.67 | 0.00% | 103.2 | 2 |
| | `Local_Retiming` | 256.18 | **+43.38% [+14.59, +81.75]** | 188.6 | 0 |
| | `Varaiya_MP_Std` | 187.81 | +5.11% [−29.03, +57.82] | 116.0 | 0 |
| | `Varaiya_MP_IncAware` | 284.76 | **+59.38% [+14.94, +119.49]** | 289.2 | 0 |
| | `Gregoire_CA_BP_Std` | 220.47 | +23.40% [−14.06, +77.07] | 168.5 | 0 |
| | `Upstream_NoHold` | 203.00 | +13.62% [−11.67, +50.14] | 131.8 | 0 |
| | `Upstream_FixedHold` | 149.26 | −16.46% [−37.47, +11.60] | 43.9 | 0 |
| | `SA_WH` | 215.34 | +20.53% [−9.98, +62.20] | 159.8 | 0 |
| **SLC 700 E (`20%` bypass, $N=20$)** | `Baseline_Fixed` | 177.76 | 0.00% (vs same-div) | 97.7 | 0 |
| | `Varaiya_MP_IncAware` | 287.54 | **+61.76% [+6.85, +146.32]** | 260.1 | 0 |
| | `Gregoire_CA_BP_Std` | 173.31 | −2.50% [−37.66, +57.25] | 105.0 | 0 |
| | **`SA_WH`** | **110.17** | **−38.02% [−54.72, −12.78]** | **0.0** | **0** |
| **SLC 700 E (SB-only dir., $N=20$)** | `Gregoire_CA_BP_Std_Dir` | 224.49 | +17.00% [−30.27, +88.89] | 161.9 | 0 |
| | **`SA_WH_Dir`** | **120.67** | **−37.11% [−51.42, −15.39]** | **0.0** | **0** |

Direct paired comparisons in Paris (`N = 30`): `SA_WH` beat `Gregoire_CA_BP_Std` by `-12.07% [-16.12, -8.07]` (`86.7%` win rate), `Varaiya_MP_Std` by `-11.58% [-16.51, -6.42]` (`83.3%`) and `Varaiya_MP_IncAware` by `-17.04% [-22.02, -11.29]` (`83.3%`). In SLC directional phasing (`N = 20`), `SA_WH_Dir` beat `Gregoire_CA_BP_Std_Dir` by `-46.25% [-60.89, -22.45]` (`85.0%` win rate). Under Paris `20%` / `40%` diversion (`N = 20`), `Gregoire` (`+17.86%` / `+12.59%`) and `Varaiya_Inc` (`+19.73%` / `+9.80%`) remained significantly harmful vs same-diversion fixed timing while `SA_WH` remained neutral (`+1.39%` / `-0.47%`; `-5.34%` / `-5.26%` vs `0%`-bypass fixed).

**Six-subgroup Common-OD equity ledger (`SA_WH` / `SA_WH_Dir` vs matched fixed baseline):**

| Subgroup | Paris `0%` $\Delta$ (s/veh, % [CI]) | SLC `0%` $\Delta$ (s/veh, % [CI]) | SLC `20%` bypass $\Delta$ (s/veh, % [CI]) | SLC SB-only dir. $\Delta$ (s/veh, % [CI]) |
|---|---:|---:|---:|---:|
| `main_affected` | −1.4 s (−0.2% [−3.2, +2.9]) | +68.0 s (+18.8% [−2.3, +43.8]) | **−89.5 s (−25.1% [−40.6, −5.2])** | **−78.1 s (−20.7% [−33.5, −6.0])** |
| `main_opposing` | — (one-way EB) | +45.9 s (+18.6% [−22.9, +86.5]) | **−133.0 s (−55.1% [−70.9, −23.5])** | **−164.4 s (−58.7% [−70.7, −33.0])** |
| `crit_cross` | +18.3 s (+13.3% [−1.5, +30.0]) | +37.1 s (+32.7% [−13.4, +92.3]) | **−65.0 s (−48.5% [−66.4, −16.4])** | **−49.9 s (−41.2% [−56.5, −16.2])** |
| `upstream_cross` | +21.1 s (+5.8% [−3.6, +16.8]) | +31.4 s (+20.7% [−28.2, +105.9]) | **−91.0 s (−63.9% [−77.3, −32.7])** | **−115.2 s (−67.0% [−77.9, −41.1])** |
| `downstream_cross` | −0.3 s (−0.3% [−0.9, +0.2]) | +38.3 s (+64.7% [−5.3, +167.4]) | **−47.3 s (−53.3% [−73.3, −10.0])** | **−24.3 s (−37.5% [−54.0, −10.9])** |
| `bypass_diverted` | — | — | −30.0 s (−8.3% [−27.7, +7.3]) | — |

### 4.4 Suites A1 & A2 causal isolation and 9-point reporting-latency sweep

| Isolation setting | `Gregoire_CA_BP_Std` vs fixed | `Upstream_FixedHold` vs fixed | `SA_WH` vs fixed |
|---|---:|---:|---:|
| **Suite A1**: SLC $\Delta = 180\text{ s}$ ($N=20$) | **+69.33% [+8.42, +156.62]** | −0.17% [−2.06, +1.73] | +0.93% [−1.71, +4.99] |
| **Suite A1**: SLC $\Delta = 300\text{ s}$ ($N=20$) | −1.61% [−32.31, +37.53] | **−38.77% [−55.39, −11.43]** | −9.37% [−45.88, +60.74] |
| **Suite A1**: SLC $\Delta = 420\text{ s}$ ($N=20$) | +5.94% [−28.81, +55.17] | +31.01% [−5.72, +80.21] | +17.63% [−12.70, +59.23] |
| **Suite A1**: SLC $\Delta = 540\text{ s}$ ($N=20$) | +14.20% [−4.14, +38.04] | −4.36% [−21.61, +17.54] | +0.39% [−14.92, +19.30] |
| **Suite A2**: `L150_n2_fixed` / `matched` | +6.24% / **+71.66% [+14.7, +166.2]** | −6.55% / **+31.01% [+12.6, +53.2]** | −11.71% / **+67.99% [+12.0, +148.3]** |
| **Suite A2**: `L250_n2_fixed` / `matched` | −15.39% / −12.37% | +4.93% / **−45.63% [−61.2, −16.6]** | **−35.02% [−53.3, −6.7]** / −37.51% |
| **Suite A2**: `L350_n2_fixed` / `matched` ($N=30/20$) | **+40.64% [+3.2, +88.5]** / +30.57% | +11.51% / +17.35% | +13.38% / −0.14% |
| **Suite A2**: `L350_n3_fixed` (pure lane storage, $N=30$) | −19.97% [−47.1, +25.2] | +32.73% [−4.1, +87.0] | +9.96% [−22.2, +57.6] |
| **Suite A2**: `L450_n2_fixed` / `matched` | **−28.45% [−49.4, −3.7]** / +31.57% | −28.86% / +20.43% | −28.06% / +15.53% |

Nine-point reporting latency sweep ($\tau_{\mathrm{blind}} \in \{0, 30, 60, 90, 120, 180, 240, 300, 420\}\text{ s}$, $N = 20$):
- **Paris BSG**: `Gregoire_CA_BP_Std` = `+17.42%`, `+15.36%`, `+23.53%`, `+23.11%`, `+23.16%`, `+24.80%`, `+25.68%`, `+28.13%`, `+27.73%` (all nine 95% CIs strictly positive); `SA_WH` = `+4.26%`, `+1.36%`, `+0.56%`, `+5.49%`, `−3.03%`, `+2.10%`, `+2.80%`, `−3.94% [−6.66, −1.65]`, `−1.19%`.
- **SLC 700 E**: `Gregoire_CA_BP_Std` = `+66.77%`, `+2.29%`, `+11.81%`, `+58.35%`, `+65.38%`, `+105.14%`, `+41.14%`, `+116.10%`, `+105.99%`; `SA_WH` = `−10.45%`, `+11.96%`, `−10.06%`, `−35.23% [−49.84, −12.62]`, `−24.73%`, `−10.42%`, `+28.50%`, `−21.47%`, `−12.12%`.

---

## Supplementary Note 5: Reference verification-tier audit, dataset DOIs and gate scope

### 5.1 Transparent verification tiers for all 50 cited references

Each reference in `paper/v7_verified_bibliography.json` is tagged with its exact verification depth without inflating abstract-level checks into full-text claims:

- **`fulltext_relevant_sections` (7 references)**: `[5]` Loder et al. (2019), `[18]` Taylor et al. (2017, Eq. 10), `[36]` USDOT FHWA NGSIM (2017, DOI `10.21949/1504477`, official signal logs & metadata), `[41]` Gibbs & Candès (2021), `[44]` Varaiya (2013), `[45]` Grégoire et al. (2015), `[49]` Alvarez Lopez et al. (2018).
- **`author_manuscript_and_metadata` (2 references)**: `[2]` Geroliminis & Daganzo (2008), `[6]` Ambühl et al. (2020).
- **`repository_record_and_metadata` (3 references)**: `[21]` Yperman (2007), `[23]` Godunov (1959), `[50]` Samandar (2023, Zenodo `8229485`).
- **`official_metadata_and_abstract` (37 references)**: `[1, 3, 4, 7–16, 19, 20, 22, 24–35, 37–40, 42, 43, 46–48]` (including corrected `[43]` Papageorgiou, M., Diakaki, C. et al. 2003 and `[24]` Nie, Ma & Zhang 2008).
- **`official_metadata_only` (1 reference)**: `[17]` Newell (1993).

### 5.2 Public dataset persistent identifiers and licenses

| City / archive | Persistent identifier / portal | Scope used in study | License / access |
|---|---|---|---|
| NGSIM Peachtree & Lankershim | `https://doi.org/10.21949/1504477` | 0.1-s vehicle trajectories & official Peachtree signal logs | US Public Domain (FHWA) |
| UDOT Signal 7181 / 700 East | `https://doi.org/10.5281/zenodo.8229485` | 0.1-s ATSPM logs & 21-sheet BIFF8 configuration workbook | CC BY 4.0 (Zenodo) |
| California TraffiDent (PeMS/CHP) | NeurIPS 2025 Datasets & Benchmarks [33] | Five monthly incident & 5-min loop detector cohorts | Open research benchmark |
| Songdo Traffic drone dataset | `https://doi.org/10.5281/zenodo.17924857` | Single-approach local kinematics & hover-overlap audit | CC BY 4.0 (Zenodo) |
| Paris permanent loop counts | `https://opendata.paris.fr` | Hourly loop occupancy/flow & road-closure records | Open Licence 2.0 (Etalab) |
| Austin arterial Bluetooth & 911 | `data.austintexas.gov` (`v7zg-5jg9`, `dx9v-zd7x`, `p53x-x73x`) | 15-min travel times, incidents and signal locations | Public Domain (City of Austin) |
| Salt Lake City & Paris street maps | OpenStreetMap (`© OpenStreetMap contributors`) | Exact road geometry for SUMO microscopic subnetworks | ODbL 1.0 |

### 5.3 Bounded scope of the automated consistency gate

The verification suite (`scripts/paper_v7/verify_v7_scientific_integrity.py` and `tests/test_v7_scientific_contracts.py`) checks Lean 4 compilation exit codes, production unit contracts (issue-time future-corruption invariance, delayed-feedback heap ordering, physical-block density bounds, NEMA safety, decoupled RNG invariance, Common-OD conservation, BIFF8 decoding and exact Fisher tests), manifest completeness (`2,820` unseen-seed test runs), code-to-SI parameter synchronization (`gamma = 0.01`), Source Data coverage across all 19 figure panels (`1a–5d`), relative-path TeX portability and *Nature Cities* formatting limits. Passing this suite confirms internal software and artifact consistency; it does not substitute for independent field validation or peer review of scientific interpretation.
