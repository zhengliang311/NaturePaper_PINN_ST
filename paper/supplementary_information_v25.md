# Supplementary Information: Avoidable costs of probing for urban queue spillback

This document provides kinematic and selective-feedback derivations, the full evidence-tier inventory (Supplementary Table S1a), scope boundaries for all 30 formally checked algebraic propositions (Supplementary Table S1b), exact algorithm specifications aligned with the simulation implementation (Supplementary Algorithms S1–S2), Supplementary Fig. S1, and complete empirical and microscopic simulation tables (Supplementary Notes 1–7; Supplementary Tables S1a–S20).

### Guide to Supplementary Information by scientific question

| Scientific question or audit topic | Primary locations |
|---|---|
| Two-front kinematics, selective-feedback identities & Lean algebraic scope (30 props.) | Note 1; Tables S1a–S1b |
| Five field archives: California dual windows/2×2 conformal/29-missing recall, Paris, Austin, NGSIM & UDOT fixed-LTM | Note 2 (Tables S2–S2c); Note 4 (Tables S6–S6b) |
| Connected queue-extension operator (1-s primary vs 5-s sensitivity/fallback) & control/ACI algorithms | Note 2 (Algorithms S1–S2; Table S3) |
| Pressure benchmarks, Paris Rue Danton sensitivity (800 runs), BCN factorial & break-even PPV* | Note 3 (Tables S4–S5) |
| Pre-actuation (61–70 s) observability, live 44-cell Table S9, static replays & exact 3-world trials | Note 5 (Tables S7a–S15) |
| Single-probe decomposition, pre-70 s cost & flips, joint 4×3 cross-table, offset persistence, cancel-only decomposition, true online continuation & unseen OOS transfer | Note 5 (Tables S16a–S18e) |
| Global 40-city OpenStreetMap geometric context, additional sensitivity benchmarks & safety totals | Note 6 (Fig. S1; Table S19); Note 7 (Table S20) |

## Supplementary Note 1: Two-front kinematics, selective-feedback identities and formal scope

Under a triangular fundamental diagram with free-flow speed $v_f$, backward release wave speed $w > 0$, jam density $k_b$, critical density $k_c$, and capacity flow $q_{\mathrm{cap}} = w(k_b - k_c)$, consider a complete downstream blockage ($q_{\mathrm{res}} = 0$) of duration $\Delta = t_c - t_0 > 0$ starting from initial queue $x_0 \ge 0$ strictly downstream of an upstream intersection at distance $L > x_0$. Constant arriving flow $(q_{\mathrm{in}}, k_{\mathrm{in}})$ pushes the queue tail upstream at $s = q_{\mathrm{in}} / (k_b - k_{\mathrm{in}}) < w$. Reopening at $t_c$ emits an upstream release wave at speed $w$ whose meeting point with the growing tail is

$$t^* = t_c + \frac{x_0 + s\Delta}{w - s}, \qquad x^* = \frac{w(x_0 + s\Delta)}{w - s}.$$

With reach $\Phi = (x_0 + s\Delta)/L$ and shadow index $\Psi = \Phi + s/w$, the queue tail has not yet reached $L$ by reopening if and only if $\Phi < 1$, and reaches $L$ strictly after reopening for positive duration $\tau_{\mathrm{obs}} = (L/s)(\Psi - 1) > 0$ **if and only if both $\Phi < 1$ and $\Psi > 1$** (equivalently $x_0 + s\Delta < L < x^*$). When $\Phi < 1$ and $\Psi = 1$, contact is zero-duration grazing at $x^* = L$; when $\Psi < 1$, $x^* < L$ so the release wave overtakes the tail before it reaches $L$ and the unconstrained crossing time $(L - x_0)/s$ does not represent a realized arrival (for example, $x_0 = 0$, $L = 200$ m, $s = 1$ m s$^{-1}$, $w = 5$ m s$^{-1}$ and $\Delta = 40$ s give $\Phi = 0.2 < 1$ yet $\Psi = 0.4 < 1$ and $x^* = 50$ m $< 200$ m; Proposition 29).

**Closed-blockage secant ratio monotonicity.** Across an intervening signal with effective green ratio $\gamma \in (0, 1)$, the average-service-state secant slope is $\bar{w}_{\mathrm{sec}}(\gamma) = \gamma w / [1 + (1 - \gamma)w / v_f] < \gamma w$. For a complete blockage ($q_{\mathrm{res}} = 0$) with demand scaled proportionally to green share $q_{\mathrm{in}} = a \gamma q_{\mathrm{cap}}$ ($a \in (0, 1)$),

$$\frac{s(\gamma)}{\bar{w}_{\mathrm{sec}}(\gamma)} = \frac{a\,(v_f + w - \gamma w)}{v_f + w - a\gamma w},$$

whose difference between $0 < \gamma_1 < \gamma_2 < 1$ has strictly positive numerator $a(1 - a)(v_f + w)w(\gamma_2 - \gamma_1) > 0$. Thus $s/\bar{w}_{\mathrm{sec}}$ is strictly decreasing in $\gamma$ under $q_{\mathrm{res}} = 0$ (Proposition 21). The separate two-point check in Proposition 7 ($9/17$ vs $67/1287$) assumes nonzero residual discharge ($q_{\mathrm{res}} = 15/8 > 0$) and shows that closed-blockage ordering does not extrapolate to partial-capacity models without checking residual supply.

**Four-regime break-even precision classification.** For a binary trigger with precision $p \in [0, 1]$, true-positive mean saving $G$, and false-positive mean added delay $C$, linear expected net benefit $B(p) = (G + C)p - C$ has endpoints $B(0) = -C$ and $B(1) = G$. Comparing both endpoints separates four algebraic regimes rather than a single threshold or a blanket “None”: (i) *standard lower threshold* ($B(0) < 0 < B(1)$, i.e. $G > 0, C > 0$): $B(p) > 0 \iff p > C/(G+C)$; (ii) *beneficial across all precisions* ($B(0) \ge 0, B(1) > 0$, i.e. $G > 0, C \le 0$): $B(p) > 0$ for all $p \in (0, 1]$; (iii) *no beneficial precision region* ($B(0) < 0, B(1) < 0$, i.e. $G < 0, C > 0$): $B(p) < 0$ for all $p \in [0, 1]$; and (iv) *inverted upper threshold* ($B(0) > 0 > B(1)$, i.e. $G < 0, C < 0$): $B(p) > 0 \iff p < (-C)/(-(G+C))$, where higher precision reduces net benefit because the policy harms true positives while slightly helping short-blockage negatives (e.g., 0%-bypass frozen symmetric soft hold on 120-s short blockages in Table S5: $G = -36.57$, $C = -23.41 \implies B(p) = 23.41 - 59.98p > 0 \iff p < 39.03\%$, yielding $+5.42$ $[-29.02, +49.13]$ veh-h at $p = 0.30$; this is an algebraic consequence of negative point estimates, not a field-proven anomaly).

**Trigger-conditional net benefit (total and per-actuation forms).** For any binary trigger $A$ selecting $n_A = n_1 + n_0 > 0$ episodes with precision $p_A = n_1 / n_A$, conditional true-positive saving $G_A$, and conditional false-positive cost $C_A$, total selection discrepancy relative to substituting pool averages $(G_{\mathrm{all}}, C_{\mathrm{all}})$ is $n_1(G_A - G_{\mathrm{all}}) - n_0(C_A - C_{\mathrm{all}})$ (Proposition 22). Dividing by $n_A$ gives the exact per-actuation discrepancy for $B_A = p_A G_A - (1 - p_A) C_A$ (Proposition 25):

$$B_A - \big[p_A G_{\mathrm{all}} - (1 - p_A) C_{\mathrm{all}}\big] = p_A(G_A - G_{\mathrm{all}}) - (1 - p_A)(C_A - C_{\mathrm{all}}).$$

**Augmented conformal rank, two-world gap, Shapley allocation and paired window contrast.** For finite class-conditional calibration pool size $n$ and rational level $\alpha = a_n / a_d$, the standard split-conformal unrounded rank $(n+1)(1 - \alpha)$ strictly exceeds $n$ (requiring the augmented bound $1.0$ / $+\infty$ rather than capping at the maximum score) if and only if $(n+1)a_n < a_d$, i.e. $\alpha < 1/(n+1)$ (Proposition 23). When holdout probing selects an alerted episode with probability $q = q_n/q_d$ and observes history-conditional error $e_{\mathrm{hist}}$ rather than external all-baseline error $e_{\mathrm{base}}$, inverse-probability weighting eliminates missingness bias relative to $e_{\mathrm{hist}}$ while leaving exact structural carryover discrepancy $e_{\mathrm{hist}} - e_{\mathrm{base}}$ (Proposition 24). Comparing two shift action vectors $a^C$ (censored) and $a^I$ (probing) across a fixed horizon $H = 5,400$ s with partition $\{k : a^I_k \ne a^C_k\} = P \sqcup E$ (where $P$ are forced probe-coin overrides and $E$ are other differing action slots), letting $D_{00} = D(a^C)$, $D_{10} = D(a^{(P)})$, $D_{01} = D(a^{(E)})$, and $D_{11} = D(a^I)$ denote full-horizon common-demand delays gives the zero-residual two-factor Shapley identity (Proposition 26):

$$\phi_P = \frac{(D_{10} - D_{00}) + (D_{11} - D_{01})}{2}, \qquad \phi_E = \frac{(D_{01} - D_{00}) + (D_{11} - D_{10})}{2}, \qquad \phi_P + \phi_E = D_{11} - D_{00},$$

with interaction term $I_{PE} = (D_{11} - D_{10}) - (D_{01} - D_{00})$. Breaking $D_{10} - D_{00}$ into single-probe perturbations $a^{(p)}$ ($p \in P$) on the uniform cumulative excess-delay series $J(h; a)$ separates each probe's in-window increment $I_k = \Delta J_{\mathrm{in}, k}$ on $(t_1, t_2]$ from its post-window increment $P_k = \Delta J_{\mathrm{post}, k}$ on $(t_2, H]$ (Proposition 27). Since $F_k = I_k + P_k$, the sample variance of the paired difference $P_k - I_k$ satisfies the exact parallelogram identity $\mathrm{Var}(P - I) = 2[\mathrm{Var}(P) + \mathrm{Var}(I)] - \mathrm{Var}(F)$ (Proposition 28).

### Table S1a | Evidence-tier inventory: estimand, information clock, counterfactual and independent unit

| Tier | Source / design | Target estimand | Info. clock / window | Eval. counterfactual | Continuity | Statistical unit ($n$) |
|---|---|---|---|---|---|---|
| Observational | NGSIM trajectories (Peachtree / Lankershim) | Rear-bumper growth & crossing | 0.1 s (Peachtree logs; Lankershim stop-to-move) | Observed cycles | Continuous 15 min | Sampled lane-cycles (148; 246; non-i.i.d.) |
| Observational | UDOT Signal 7181 | 5-s occ. $\ge 0.60$; 5-model RMSE | 0.1 s / 10 s | Observed cycles | Continuous evenings | Signal cycles (5,471; day / day×app.) |
| Observational | California propagation (Fig. 2) | Upstream drop / post-end shadow | 5 min from onset $t_0$ (5 months) | Matched pairs | Retrospective cohort | Matched pairs (67,249) |
| Observational | California forecasting (Fig. 3) | Drop in $[t_0+10, t_0+2\Delta)$ | $t_0+10$ min; 10–470 min var. window | Retrospective labels | Nov 2024 replay | Forecasts (13,969; 13,940 obs.) |
| Observational | Paris Open Data | Upstream occ. / shadow proxy | 1 h (equal-length windows, 1–24 h) | Matched pairs | Retrospective | Pairs (149; 62 day clusters) |
| Observational | Austin Open Data | Bluetooth avg.-speed drop proxy | 15 min | Matched pairs | Retrospective | Matched pairs (50) |
| Static sim. | 3-city pressure & BCN $2\times 2$ | Full-demand excess delay | Known / $t_0+30, 70$ s | Paired fixed timing | Independent event | Seeds (20–30 / cell; 2,400 runs) |
| Static replay | 3-city same-clock & IPW MC | $\rho_{\mathrm{crit}}$ / local contact; delay | $t_0+60$ s | Offline $Y_i(\bar{0})$ | Independent event | Events (200; 100; 100; 1 path) |
| Developmental | Live 110-min shifts (capped) | Local $\le 25$ m / $\rho \ge 0.45$ | $t_0+60$ s | Realized & $Y_i(\bar{0})$ | Traffic in shift; cal. across 8 | Adaptive histories (6) |
| Pre-specified | Continuous 90-min shifts | 1-s connected queue $\le 25$ m (5-s sens.) | $t_0+60$ s (act. $+70$ s) | Single-target $Y_i(\bar{0}), \pi_0, \pi_{>i}$ | Traffic in shift; cal. across 4 | Adaptive histories (20) |
| Pre-registered OOS | Unseen 90-min shifts (Barcelona 0% & 20% OSM bypass; noisy sensor) | 1-s connected queue $\le 25$ m; delay; green time | $t_0+60$ s (act. $+70$ s; 5-s noisy lag) | $Y_i(\bar{0}), \pi_0, \pi_{>i}^{\mathrm{online}}$ | Frozen 0% model; zero refit | Unseen histories (20 + 20) |
| Context | 40-city OpenStreetMap cores | Static arterial spacing | Static map | Descriptive only | None | Cities (40; 14,204 links) |

### Table S1b | Scope boundary of the 30 formally checked algebraic propositions

The underlying algebraic statements were verified in Lean 4 without unproved placeholders (29 core cascade and evaluation identities plus Proposition 30 for pre-actuation-gated conditional probing); internal code identifiers are mapped in the repository reproducibility documentation. Each row states strictly what the formalized integer or rational expression establishes and what requires separate analytical or empirical verification.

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
| 9 | Three-component cumulative conservation | Algebraic identity $(A - N_{\mathrm{in}}) + (N_{\mathrm{in}} - N_{\mathrm{out}}) + N_{\mathrm{out}} = A$ | Single-step discrete cell dynamics or CFL convergence |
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
| 22 | Total trigger-conditional net-benefit gap | Exact discrepancy $(n_1 g_A - n_0 c_A) - (n_1 g_{\mathrm{all}} - n_0 c_{\mathrm{all}}) = n_1(g_A - g_{\mathrm{all}}) - n_0(c_A - c_{\mathrm{all}})$ | Causal identification from observational records |
| 23 | Augmented conformal rank boundary | Integer equivalence $n a_d < (n+1)(a_d - a_n) \iff (n+1)a_n < a_d$ (i.e. $\alpha < 1/(n+1)$) | Long-run adaptive finite-sample coverage |
| 24 | Two-world single-step HT discrepancy | Exact identity $q(e_{\mathrm{hist}}/q) - e_{\mathrm{base}} = e_{\mathrm{hist}} - e_{\mathrm{base}}$ (integer denominator-scaled) | Magnitude of dynamic carryover $e_{\mathrm{hist}} - e_{\mathrm{base}}$ |
| 25 | Per-actuation average selection-bias gap | Denominator-cleared form of $B_A - [p_A G_{\mathrm{all}} - (1-p_A)C_{\mathrm{all}}] = p_A(G_A-G_{\mathrm{all}}) - (1-p_A)(C_A-C_{\mathrm{all}})$ for $n_A > 0$ | Out-of-sample transfer of $(G_A, C_A)$ |
| 26 | Two-factor Shapley hybrid-policy sum | Integer-scaled exact identity $2(\phi_P + \phi_E) = 2(D_{11} - D_{00})$ and $I_{PE}$ difference across $D_{00}, D_{10}, D_{01}, D_{11}$ | Sign or magnitude of traffic interaction $I_{PE}$ |
| 27 | Cumulative cutoff telescoping identity | Exact integer identity $(J_1^a - J_1^c) + [(J_2^a - J_1^a) - (J_2^c - J_1^c)] + [(J_H^a - J_2^a) - (J_H^c - J_2^c)] = J_H^a - J_H^c$ and zero pre-issue prefix under $J_1^a = J_1^c$ | Whether post-window delay arises from one isolated wave versus subsequent blockages |
| 28 | Paired post-minus-in variance identity | Exact parallelogram identity $\mathrm{Var}(P - I) = 2[\mathrm{Var}(P) + \mathrm{Var}(I)] - \mathrm{Var}(P + I)$ (integer-scaled numerator across finite paired samples) | Equal window length, per-minute intensity, or confirmatory test power |
| 29 | Joint post-reopening algebraic rewrite & counterexample | Integer-domain equivalence $(x_0+s\Delta < L \land L(w-s) < w(x_0+s\Delta)) \iff (x_0+s\Delta < L \land 0 < w(x_0+s\Delta) - L(w-s))$ plus numerical check $(0, 200, 1, 5, 40)$ giving $40 < 200$ yet $200 < 800$ | Continuous-time wave trajectories, first-hitting predicates, continuum PDE entropy solution, or field arrivals (physical two-front derivation is given in Note 1) |
| 30 | Pre-actuation-gated conditional probing single-step IPW unbiasedness | Given pre-probe history $\mathcal{F}_i$ (excluding the independent probe coin $U_i$, with $U_i \perp D_i \mid (\mathcal{F}_i, H_i)$), pre-actuation hit indicator $H_i \in \{0,1\}$ observed before $t_0+70$ s, and unresolved-alert probing rate $q = q_n/q_d > 0$, unit weighting ($w_i = 1$) on non-alerts and all pre-actuation hits (including all 175 pre-70 s singleton alerts in Barcelona) and $w_i = 1/q$ on probed unresolved alerts satisfies $q_d\,\mathbb{E}[w_i Z_i e_i \mid \mathcal{F}_i, H_i] = q_d\,e_i$ across all four $(I_{\mathrm{alert},i}, H_i)$ branches | Multi-step convergence under clipped nonlinear ACI updates, unbiasedness under imperfect noisy pre-actuation sensors, external baseline $Y_i(\bar{0})$ recovery, or closed-loop delay reduction (evaluated empirically in Tables S18b–S18e) |

## Supplementary Note 2: California replay, sharp bounds and exact algorithm specifications

The California freeway archive spans five months (May and October 2023; May, October and November 2024; 72,348 retrospectively admitted mother incidents, 99.69% observable, 67,249 matched pairs for onset-indexed propagation; 13,969 held-out November 2024 forecasts at $t_0+10$ min for forecasting replay). **Reproducible upstream detector, clustering and comparison rules:** timestamps are floored to the 5-min grid; raw records are merged by union-find clustering within 2 mi and 15 min using final archived end times (archive-derived incident end, not an independent field road-reopening timestamp), filtered to $\Delta \in [10, 240]$ min before and after merging. When multiple clustered records share the same 5-min start slot on a corridor, the archived pipeline breaks ties retrospectively by longest archived duration before mapping the representative location to the second upstream same-direction loop station subject to first-station distance $\le 2.4$ km, inter-station spacing $\ge 350$ m, and second-station distance $\le 6.5$ km (minimum upstream distance $\ge 0.03$ mi). Because the raw external TraffiDent CSVs are not bundled in this repository to re-run a first-seen tie-breaking variant, the California analysis is explicitly framed as a retrospective archive study. Admission requires all three pre-incident 5-min slots (15 min before $t_0$) to be valid and speed-drop-free. Matched comparison windows draw same-station, same-time-of-day offsets at $-7, +7, -14, +14$ d excluding windows overlapping any recorded incident within 3 mi on the same road and direction. Ex-post reach coordinates set $w = 5\,\mathrm{m\,s^{-1}}$, $x_0 = 0$, $q_{\mathrm{in}} \le 0.99\,q_{\mathrm{cap}}$, residual flow $q_{\mathrm{bot}}$ from the first-station minimum flow over up to 15 min (default $0.50\,q_{\mathrm{cap}}$, capped $\le 0.95\,q_{\mathrm{in}}$), $k_{\mathrm{inc}} \ge k_{\mathrm{in}} + 0.005$, $s \in [0.05, 0.95\,w]$, $L \ge 100$ m and boundary index $R = \Phi / \max(1 - s/w, 0.05) \ge 1$ (matching $\Psi = 1$ at the threshold, where equality does not guarantee positive shadow duration; continuous two-front theory uses strict inequalities $> t_c$ and $\Phi < 1 \land \Psi > 1$).

**Phase-grid accounting and exact integer ratios:** Because incident and matched comparison cohorts are binned separately across the 31 exported $(\Phi, s/w)$ cells (`Source_Data_Fig2.csv`), the grid sums to **67,228** incident events and **67,233** comparison windows—omitting **16** incident and **13** comparison records in sparse $\Phi < 1$ bins ($<15$/group) plus **5** incident and **3** comparison records with $\Phi \ge 100$. The cropped display in Fig. 2a ($\Phi \le 2.2, s/w \le 0.85$) shows full underlying bins that may straddle the crop boundary (the drawn lines are theoretical scalings, not fitted regressions); complete 31-cell counts live in `Source_Data_Fig2.csv`. Within $\Phi \in [3, 100)$ lie **23,976** incident (**35.65%**) and **23,112** comparison (**34.37%**) windows (23,981 and 23,115 for $\Phi \ge 3$ overall); all 26 positive-control cells export ratios computed from exact cell counts and displayed to three decimals (e.g. **2.910** in $[0, 0.25) \times [0, 0.20)$) while all 5 zero-control cells in $\Phi < 1.0$ export `NA_zero_ctrl`. Across the five months, exact integer propagation ratios are 1,445/531 (**2.721×**), 1,681/607 (**2.769×**), 1,666/625 (**2.666×**), 1,614/674 (**2.395×**) and 1,440/538 (**2.677×**), and exact integer broad shadow counts are 634/349 (1.82×), 712/373 (1.91×), 736/371 (1.98×), 689/409 (1.68×) and 628/321 (1.96×), spanning **1.68–1.98×** (November 2024: **1.96×**).

**Baselines, chronological split and retrospective November 2024 replay:** Forecasting models follow a fixed chronological split (trained on May 2023, calibrated on October 2023, and evaluated on May, October and November 2024). Baselines use the prior month's same weekday/weekend class and 5-min slot median speed $v_0$ and 90th-percentile occupancy $o_{90}$ (speeds in mph). A 5-min slot is valid when $v > 0.5$ mph and $v_0 > 15$ mph; a speed-drop hit requires $v < \min(0.75\,v_0,\, 45)$ mph, $v_0 - v \ge 12$ mph, and at least one of three confirmation clauses—occupancy $> \max(o_{90},\, 0.08)$, speed $< 35$ mph, or occupancy comparison unavailable (note that missing occupancy relaxes the third clause). In November 2024, **14,333** retrospectively admitted mother incidents yield **13,969** issued forecasts at $t_{\mathrm{issue}} = t_0 + 10$ min after excluding **364** incidents with already-observed pre-issue speed drops (retaining **9** incidents with partial pre-issue detector missingness), splitting into **13,940** observable outcomes (1,248 positives; base rate **8.95%**) and **29** censored forecasts (across the three evaluated 2024 months, censored counts are $M = 37$ in May, $M = 44$ in October and $M = 29$ in November, defining exact worst-case $2^M$ missing-label completion bounds—not sampling CIs—solved via rank-swap sweeping). Although issue-time prediction features at $t_0 + 10$ min use only contemporaneous detector and pre-incident records—taking maxima separately across valid slots on the incident station and encoding the feature as `0.0` whenever all valid slots in that window or all three pre-incident upstream flow bins are missing (with no separate missingness indicator passed to the predictor, so an all-missing fallback is numerically indistinguishable from an observed zero inside the model, and the 9 retained incidents with partial pre-issue missingness are not equivalent to 9 all-missing fallback triggers), while catalog incident type in tier 0.7583 lacks a verified arrival timestamp and is not treated as a guaranteed real-time feed—**both cohort admission (incident start floored to 5-min bin; duration rounded to nearest 5-min bin with $\Delta \in [10, 240]$ min; cluster representative selected by earliest start then longest archived duration) and the outcome follow-up window depend on archived final duration $\Delta$**, yielding the **variable target window $[t_0 + 10\text{ min},\; t_0 + 2\Delta)$**—a post-issue follow-up opportunity spanning **10 to 470 min** rather than a fixed forecast horizon. Within $[t_0 + 10,\; t_0 + 2\Delta)$, the first valid 5-min slot meeting the speed-drop rule irrevocably confirms $Y = 1$ at slot end ($t_{\mathrm{hit}} + 1$); if no drop occurs, $Y = 0$ is confirmed at $t_0 + 2\Delta$ **only when valid slot coverage is $\ge 75\%$**, and otherwise remains censored. Onset-indexed propagation comparisons (Fig. 2) separately use **two distinct right endpoints**: propagation hit, first-hit onset and peak drop are evaluated strictly over **$[t_0,\; t_0 + 2\Delta)$**, whereas the $\ge 75\%$ data-completeness check extends through **$t_c + \max(60\text{ min},\, \Delta)$** (for example, on a 10-min incident, a speed drop at $+30$ min affects validity screening but cannot trigger a propagation hit). Narrow California shadow requires first drop at or after recorded end $t_c$, and broad shadow also includes events whose peak speed drop occurs at or after $t_c$ with a post-end hit (distinct from Paris's 1-h broad/narrow definitions); Fig. 2b's 30/597 vs 10/580 wedge ratio (2.91) is a crude rate ratio among pairs entering the wedge rather than a paired-entry effect. The hindsight-duration tier (AUROC 0.7842) reflects both archived duration and follow-up window length. **Quantile rank distinction on California:** while all four arms in Table S2c share the identical live-detector predictor, October 2023 calibration pool and November 2024 evaluation stream, static split conformal uses $q = \min(1,\, \lceil(n+1)(1-\alpha)\rceil / n)$ with NumPy `higher` (1-based rank $1 + \lceil(n-1)q\rceil$, illustrative rank **92** at $n = 100, \alpha = 0.10$), whereas delayed online updating uses $q = 1 - \alpha_t$ with `higher` (1-based rank $1 + \lceil(n-1)(1-\alpha_t)\rceil$, illustrative rank **91** at $n = 100, \alpha_t = 0.10$, $\gamma = 0.01$, no probing; actual class sizes and dynamic $\alpha_t$ vary); hence static vs delayed differences do not isolate pure online adaptation (and both differ from the SUMO split-conformal rule $\lceil(n+1)(1-\alpha)\rceil$, $\gamma = 0.04$, 20% singleton probing; Table S3).

**Paris 1-h occupancy and Austin 15-min Bluetooth screening rules (distinct temporal structures across archives):** Paris closure episodes were identified from `Ouvert -> Barré -> Ouvert` status transitions (durations 1–24 h), clustered across 2-hop spatial neighbors and $\pm 1$ h temporal overlap (representative chosen by longest duration then earliest start), paired to the first eligible upstream hourly loop link (clean pre-closure hour $t_s - 1$, no simultaneous closure on the upstream link), and matched to the first eligible control day across $-7, +7, -14, +14$ days ($n = 149$ matched pairs across 62 day clusters), comparing two equal-length hourly windows—during closure $[t_s, t_c)$ and **at or after the recorded end** $[t_c, t_c + \Delta)$ (including hour $t_c$), each requiring at least $\max(1,\, \lfloor 0.75\,\Delta \rfloor)$ valid hourly slots—and flagging an hourly congestion hit when occupancy exceeded $\max(P_{90},\, 15\%)$ and rose $\ge 5$ pp above the past 45-day same-hour baseline. Partitioning the 149 pairs into four mutually exclusive temporal states explains why narrow post-end shadow reverses sign (**6.04% [9/149] vs 14.77% [22/149]**, discordant pairs **7 vs 20**, $-8.72$ pp, day-clustered 95% CI $[-15.48, -1.46]$ pp; exact two-sided McNemar $P = 0.0192$ is computed at the pair level across 62 day clusters): closures coincide with congestion during $[t_s, t_c)$ on **48/149** pairs (**27** during-only + **21** both vs **9 + 5 = 14/149** on comparisons), yielding the exact algebraic identity $\text{first-hit diff} = \text{broad diff} - \text{both-windows diff} = (3 - 16)/149 = -13/149 = -8.72$ pp (broad shadow $30/149$ vs $27/149$, $P = 0.74$, **no difference detected**—not equivalence; overall propagation $57/149$ vs $36/149$, $P = 0.0025$). In the **conditional un-hit risk set** (no longer full 149-pair matched), at-or-after-end rates remain lower on closures (**9/101** vs **22/135**; **92** vs **113** neither). On Austin 15-min Bluetooth segments (travel direction inferred from the sensor chain; same-month same-day-type same-slot speed baseline—including current and later month records; archived incident report updates do not certify exact physical clearance; clean pre-30-min check verifies no congestion trigger in the two prior 15-min slots without requiring both slots to be individually valid; $\ge 70\%$ valid coverage checked over the wider $[t_s - 2,\; t_c + \max(4, \Delta))$ window while propagation hits evaluate strictly over $[t_s, t_s + 2\Delta)$; $\pm 7/14$-day matched controls yielding $n = 50$ pairs after skipping **187 candidate comparison windows** under the overlap buffer rule), a valid speed drop requires baseline speed $v_0 > 8$ mph, average speed $v < \min(0.75\,v_0,\, P_{15})$, and speed drop $v_0 - v \ge 5$ mph (**18.0% vs 20.0%**, $P = 1.0$, **no difference detected**).

### Table S2 | California November 2024 (fixed $t_0+10$ min clock, variable $[t_0+10, t_0+2\Delta)$ = 10–470 min window) sharp AUROC bounds ($M=29$ censored)

| Information tier | HGB AUROC (obs.) | Sharp min ($k_{\min}$) | Sharp max ($k_{\max}$) | ECE | Availability |
|---|---:|---:|---:|---:|---|
| Geometry and clock | 0.5954 | 0.5931 (11) | 0.5988 (18) | 0.0072 | Issue time |
| + Pre-incident flow | 0.6143 | 0.6123 (13) | 0.6166 (16) | 0.0105 | Issue time |
| + Live detector (5-min) | 0.7484 | 0.7451 (17) | 0.7495 (12) | 0.0071 | Issue time |
| + Catalog incident type | 0.7583 | 0.7551 (17) | 0.7595 (12) | 0.0047 | Catalog field |
| + Hindsight duration | 0.7842 | 0.7815 (12) | 0.7854 (17) | 0.0027 | Retrospective |
| + Hindsight severity | 0.8516 | 0.8473 (24) | 0.8518 (5) | 0.0046 | Retrospective |
| + Hindsight wave proxy | 0.8556 | 0.8506 (21) | 0.8559 (8) | 0.0043 | Retrospective |

### Table S2b | Paris 1-h matched-pair four-state temporal breakdown ($n = 149$ pairs, 62 day clusters)

| Mutually exclusive 1-h congestion state | Closure pairs ($n=149$) | Matched comparisons ($n=149$) | Derived indicator membership |
|---|---:|---:|---|
| Hit during closure only | 27 (18.12%) | 9 (6.04%) | Contributes to overall propagation only |
| Hit both during and at/after end | 21 (14.09%) | 5 (3.36%) | Contributes to propagation & broad shadow |
| First hit at or after recorded end (narrow shadow) | 9 (6.04%) | 22 (14.77%) | Narrow shadow (−8.72 pp; discordant 7 vs 20, $P = 0.0192$) |
| Neither during nor at/after end | 92 (61.74%) | 113 (75.84%) | No upstream hit |
| **Derived totals (Prop. / Broad / Narrow)** | **57 / 30 / 9** | **36 / 27 / 22** | Prop. $P = 0.0025$; Broad $P = 0.74$; Narrow $P = 0.0192$ |

### Table S2c | California November 2024 same-information $2 \times 2$ conformal comparison: set coverage, singleton $\{1\}$ recall and sharp 29-missing bounds (Live detector, $\alpha = 0.10$)

All four schemes share the exact same live-detector predictor, October 2023 calibration pool, and November 2024 evaluation stream (**13,969** issued forecasts; **13,940** observable outcomes with **1,248** positives [base rate **8.95%**] and **12,692** negatives; **29** censored), though static conformal uses $q = \min(1, \lceil(n+1)(1-\alpha)\rceil/n)$ with `higher` (illustrative rank 92 at $n=100, \alpha=0.10$) while delayed updating uses $q = 1-\alpha_t$ with `higher` (illustrative rank 91 at $n=100, \alpha_t=0.10$), so static vs delayed point differences do not isolate pure online adaptation. Static class-conditional calibration already reaches **89.82%** positive set coverage (vs **89.58%** delayed), whereas **actionable singleton $\{1\}$ alarm recall** is **40.22%** (502/1,248 positives; **619** positives placed in ambiguous $\{0,1\}$) under Static Mondrian and **36.94%** (461/1,248; **657** in $\{0,1\}$) under Delayed Mondrian. **Sharp deterministic 29-missing recall bounds (holding issued prediction sets fixed, without replaying feedback):** with $h = 5$ (static) and $h = 3$ (delayed) of the 29 unobserved episodes falling inside singleton $\{1\}$ alarms, exact recall across all $2^{29}$ outcome completions spans **39.47%–40.46%** (502/1272 to 507/1253) for Static Mondrian versus **36.19%–37.09%** (461/1274 to 464/1251) for Delayed Mondrian—marginally disjoint by **+2.38 pp**—and under the **joint same-completion recall difference** $((502+a)-(461+b))/(1248+m)$ across every shared completion of all 29 missing outcomes, Static Mondrian exceeds Delayed Mondrian by **+2.99 pp (38/1272) to +3.67 pp (46/1253)** (strictly positive across all $2^{29}$ completions; deterministic completion bounds, not sampling CIs). For Delayed unstratified, empty-set rate is **3.24%** across all 13,969 issued forecasts versus **3.23%** across 13,940 observable outcomes.

| Conformal scheme | Marg. / Pos. / Neg. cov. | $\{1\}$ obs. TP / alarms (PPV) | $\{1\}$ alarm recall [29-miss bounds] | Pos. in $\{0,1\}$ | Abstain $\{0,1\}$ (iss.) | Empty (iss. / obs.) |
|---|---|---|---:|---:|---:|---:|
| Static unstratified | 91.15% / 1.20% / 100.00% | 1/1 (100.00%) | 0.08% | 14 | 0.24% | 0.00% / 0.00% |
| Delayed ACI unstratified ($\gamma=0.01$) | 90.06% / 12.82% / 97.66% | 0/0 (NA) | 0.00% | 160 | 4.39% | 3.24% / 3.23% |
| Static Mondrian (class-conditional) | 90.10% / 89.82% / 90.13% | 502/1,755 (28.60%) | 40.22% [39.47–40.46%] | 619 | 56.60% | 0.00% / 0.00% |
| Delayed ACI Mondrian ($\gamma=0.01$) | 89.99% / 89.58% / 90.03% | 461/1,727 (26.69%) | 36.94% [36.19–37.09%] | 657 | 56.95% | 0.00% / 0.00% |

<!-- ALGO_BLOCK:S1 -->
**Algorithm S1: Downstream-anchored critical-approach queue-extension operator (1-s primary vs 5-s sensitivity), strict through-lane check and internal-link sensitivity**

- **Input:** Ordered critical-approach external edges $\mathcal{E}_{\mathrm{crit}} = (e_1, \dots, e_M)$ (upstream $\to$ downstream; offsets $\mathrm{off}(e)$; total external length $L_{\mathrm{ext}} = \sum_{e \in \mathcal{E}_{\mathrm{crit}}} \ell(e)$; blocked edge $e_{\mathrm{blk}} \notin \mathcal{E}_{\mathrm{crit}}$); thresholds $v_{\mathrm{thr}} = 1.5\,\mathrm{m\,s^{-1}}$, $\delta_{\mathrm{end}} = 25.0\,\mathrm{m}$, $\delta_{\mathrm{gap}} = 15.0\,\mathrm{m}$; onset $t_0$, horizon $T_{\mathrm{end}}$, post-issue window $\mathcal{T}_{\mathrm{post}} = (t_0 + 60,\, \min(T_{\mathrm{end}} - 1,\, t_0 + 1200)] \cap \mathbb{Z}$ ($19\,\mathrm{min} = 1{,}140\,\mathrm{s}$, ending $20\,\mathrm{min}$ after onset; earliest metering actuation is $t_{\mathrm{act}} = t_0 + 70\,\mathrm{s}$, leaving a $10\text{-s}$ pre-actuation gap $(t_0 + 60, t_0 + 70]$ whose hits are logged separately and never attributed as prevented by current-slot control), pre-issue window $\mathcal{T}_{\mathrm{pre}} = [t_0, t_0 + 60] \cap \mathbb{Z}$; legal connection graph $\mathcal{G}_{\mathrm{conn}}$ and junction internal lane set $\mathcal{E}_{\mathrm{int}}$ of length $L_{\mathrm{int}}$ (SLC $+49.99\,\mathrm{m}$, Barcelona $+3.00\,\mathrm{m}$, Paris $+6.32\,\mathrm{m}$).
- **Output:** **Primary 1-s external pooled label** $y_{\mathrm{chain},25}$ (used for model training, online feedback and continuous-shift coverage), **5-s sustained contact** $y_{\mathrm{chain,5s}}$ (both a separate sensitivity check and the pre-specified Stage-1 admission fallback, under which Paris still fails 99/1 train, 100/0 cal), pre-issue flag $y_{\mathrm{pre}}$, pre-actuation flag $y_{\mathrm{pre\text{-}act}}$ on $(t_0+60, t_0+70]$, strict legal through-lane labels $(y_{\mathrm{thr,ext}},\, y_{\mathrm{thr,ext,5s}})$, and internal-link-inclusive labels $(y_{\mathrm{int,pool}},\, y_{\mathrm{int,pool,5s}},\, y_{\mathrm{int,thr}},\, y_{\mathrm{int,thr,5s}})$.

*Stage 1: Single-seed queue-extension sub-operator $\mathrm{ChainHit}(\mathcal{V}_t, L_{\mathrm{tot}})$*
1. For each slow vehicle $v \in \mathcal{V}_t$ ($v(t) \le v_{\mathrm{thr}}$), set front-bumper distance $d_f(v) \leftarrow \max\!(0,\, L_{\mathrm{tot}} - [\mathrm{off}(e_v) + x_v(t)])$ and unclamped rear-bumper distance $d_r(v) \leftarrow d_f(v) + \ell_v$.
2. Sort $\mathcal{V}_t$ in ascending order of $d_f(v)$ as $(v_0, v_1, \dots, v_{m-1})$.
3. **if** $m = 0$ **or** $d_f(v_0) > \delta_{\mathrm{end}}$ **then return** $0$ (no downstream seed within $25.0\,\mathrm{m}$ of stop line).
4. Initialize chain exclusively from the single downstream-most slow vehicle: $\mathcal{Q} \leftarrow \{v_0\}$ and $d_{\mathrm{tail}} \leftarrow d_r(v_0)$.
5. **for** $k \leftarrow 1$ **to** $m - 1$ **do**: **if** $d_f(v_k) - d_{\mathrm{tail}} \le \delta_{\mathrm{gap}}$ **then** $\mathcal{Q} \leftarrow \mathcal{Q} \cup \{v_k\}$, $d_{\mathrm{tail}} \leftarrow \max(d_{\mathrm{tail}},\, d_r(v_k))$; **else break** (e.g., $[1,6]\,\mathrm{m}$ and $[24,29]\,\mathrm{m}$ leave an $18\,\mathrm{m} > 15\,\mathrm{m}$ gap cutting the chain).
6. **return** $\mathbf{1}[d_{\mathrm{tail}} \ge L_{\mathrm{tot}} - \delta_{\mathrm{end}}]$ (rear bumper reaches $\le 25.0\,\mathrm{m}$ of upstream entry).

*Stage 2: Primary 1-s external-edge pooled-lane label vs 5-s sustained sensitivity*
7. **for** each integer second $t \in \mathcal{T}_{\mathrm{pre}} \cup \mathcal{T}_{\mathrm{post}}$ **do** collect slow vehicles $\mathcal{V}_t^{\mathrm{ext}}$ on $\mathcal{E}_{\mathrm{crit}}$ (excluding $e_{\mathrm{blk}}$, whose simultaneous slow traffic is logged separately) and set $h_t^{\mathrm{pool}} \leftarrow \mathrm{ChainHit}(\mathcal{V}_t^{\mathrm{ext}},\, L_{\mathrm{ext}})$.
8. Set **primary 1-s label** $y_{\mathrm{chain},25} \leftarrow \mathbf{1}[\max_{t \in \mathcal{T}_{\mathrm{post}}} h_t^{\mathrm{pool}} = 1]$ (positive on any single qualifying second in $\mathcal{T}_{\mathrm{post}}$), pre-actuation flag $y_{\mathrm{pre\text{-}act}} \leftarrow \mathbf{1}[\max_{t \in (t_0+60, t_0+70]} h_t^{\mathrm{pool}} = 1]$, pre-issue flag $y_{\mathrm{pre}} \leftarrow \mathbf{1}[\max_{t \in \mathcal{T}_{\mathrm{pre}}} h_t^{\mathrm{pool}} = 1]$, and **separate 5-s sustained sensitivity** $y_{\mathrm{chain,5s}} \leftarrow \mathbf{1}[\exists\, t : \{t, \dots, t+4\} \subseteq \mathcal{T}_{\mathrm{post}} \land \prod_{r=0}^{4} h_{t+r}^{\mathrm{pool}} = 1]$.

*Stage 3: Strict legal through-lane and junction internal-link sensitivities*
9. Construct end-to-end legal through-track set $\mathcal{P}_{\mathrm{thr}}$ strictly via explicit road-network connections in $\mathcal{G}_{\mathrm{conn}}$ across consecutive edges of $\mathcal{E}_{\mathrm{crit}}$ (no lane-index stitching; dead-end drop lanes such as Paris's curb drop lane are excluded from $\mathcal{P}_{\mathrm{thr}}$ and cannot trigger a hit).
10. **for** each $t \in \mathcal{T}_{\mathrm{post}}$ **do** set $h_t^{\mathrm{thr}} \leftarrow \max_{\pi \in \mathcal{P}_{\mathrm{thr}}} \mathrm{ChainHit}(\mathcal{V}_{t,\pi}^{\mathrm{ext}},\, L_{\mathrm{ext}})$; form physical corridor $\mathcal{E}_{\mathrm{phys}} = \mathcal{E}_{\mathrm{crit}} \cup \mathcal{E}_{\mathrm{int}}$ of length $L_{\mathrm{phys}} = L_{\mathrm{ext}} + L_{\mathrm{int}}$ and evaluate $h_t^{\mathrm{int,pool}} \leftarrow \mathrm{ChainHit}(\mathcal{V}_t^{\mathrm{phys}},\, L_{\mathrm{phys}})$ and $h_t^{\mathrm{int,thr}} \leftarrow \max_{\pi \in \mathcal{P}_{\mathrm{thr}}} \mathrm{ChainHit}(\mathcal{V}_{t,\pi}^{\mathrm{phys}},\, L_{\mathrm{phys}})$.
11. Aggregate $1\text{-s}$ indicators $\mathbf{1}[\max_{t \in \mathcal{T}_{\mathrm{post}}} h_t = 1]$ and $5\text{-s}$ sustained indicators $\mathbf{1}[\exists\, t : \{t, \dots, t+4\} \subseteq \mathcal{T}_{\mathrm{post}} \land \prod_{r=0}^{4} h_{t+r} = 1]$ (all 5 consecutive seconds inside $\mathcal{T}_{\mathrm{post}}$ with $\ge 1$ legal track hit per second, without requiring identical tracks or vehicles) across $h^{\mathrm{thr}}, h^{\mathrm{int,pool}}, h^{\mathrm{int,thr}}$.
<!-- /ALGO_BLOCK:S1 -->

<!-- ALGO_BLOCK:S2 -->
**Algorithm S2: Augmented vs capped Mondrian ACI, cancel-only and pre-actuation-gated probing, noisy-sensor stress test, and true online continuation replay**

- **Input:** Target miscoverage $\alpha = 0.10$, step size $\gamma = 0.04$, clipping bounds $[\alpha_{\min}, \alpha_{\max}] = [0.001, 0.999]$, holdout probing probability $q = 0.20$, quantile mode $\mathsf{mode} \in \{\mathrm{augmented},\, \mathrm{capped}\}$, policy $\mathsf{pol} \in \{\mathrm{Censored},\, \mathrm{Probe\text{-}20},\, \mathrm{PreAct\text{-}Sense},\, \mathrm{Cancel\text{-}Only},\, \mathrm{PreAct\text{-}Gated},\, \mathrm{Gated\text{-}Noisy}\}$; sorted class-conditional calibration nonconformity pools $\mathbf{s}^{(y)} = (s^{(y)}_{(1)} \le \dots \le s^{(y)}_{(n_y)})$ for $y \in \{0, 1\}$; $4$-shift history $s \in \{1, 2, 3, 4\}$ (horizon $H = 5{,}400\,\mathrm{s}$ per shift; traffic reinitialized per shift while $(\alpha_0, \alpha_1, \mathcal{Q}_{\mathrm{fb}})$ persist on cumulative clock $T_{\mathrm{abs}} = (s-1)H + t$) with 4 non-overlapping disruptions per shift (onsets $t_i = 600 + 900k \pm 30\,\mathrm{s}$, issue times $t_{\mathrm{issue},i} = t_i + 60\,\mathrm{s}$, enablement $t_{\mathrm{act},i} = t_i + 70\,\mathrm{s}$, label cutoffs $\tau_{\mathrm{hor},i} = \min(H-1, t_i+1200\,\mathrm{s})$, predicted scores $\hat{p}_i$, and independent pre-assigned probe uniforms $U_i \sim \mathrm{Uniform}(0, 1)$).
- **Output:** Online action sequence $(A_1, \dots, A_{16})$, executed affected-main metering green-seconds, and single-target counterfactual labels $Y_i(\mathcal{H}_i, 0; \pi_0)$ and true online continuation $Y_i(\mathcal{H}_i, 0; \pi_{>i}^{\mathrm{online}})$ for every slot $i$.

*Stage 1: Class-conditional split-conformal quantile operator $Q(\mathbf{s}^{(y)}, \alpha_y; \mathsf{mode})$*
1. **if** $n_y = 0$ **or** $\alpha_y \le 0$ **then return** $1$; otherwise set $1$-indexed split-conformal rank $k \leftarrow \lceil (n_y + 1)(1 - \alpha_y) \rceil$.
2. **if** $\mathsf{mode} = \mathrm{augmented}$ **then return** $1$ if $k > n_y$, else $s^{(y)}_{(\max(1, k))}$; **else** (*capped*) **return** $s^{(y)}_{(\min(\max(1, k),\, n_y))}$.

*Stage 2: Cross-shift delayed feedback, cancel-only, pre-actuation-gated and noisy-sensor probing (one history = 4 shifts)*
3. Initialize priority queue $\mathcal{Q}_{\mathrm{fb}} \leftarrow \emptyset$ and class levels $(\alpha_0, \alpha_1) \leftarrow (\alpha, \alpha)$ **once at history start ($s = 1, t = 0$)**.
4. **for** each shift $s \in \{1, 2, 3, 4\}$ (reinitializing traffic; carrying $(\alpha_0, \alpha_1, \mathcal{Q}_{\mathrm{fb}})$) and each disruption slot $i$ at cumulative time $T_{\mathrm{issue},i} = (s-1)H + t_{\mathrm{issue},i}$ **do**:
   - **for** each matured entry $(y, \mathrm{err}, w, T_{\mathrm{avail}}) \in \mathcal{Q}_{\mathrm{fb}}$ with $T_{\mathrm{avail}} \le T_{\mathrm{issue},i}$ **do** pop entry and set $\alpha_y \leftarrow \mathrm{clip}(\alpha_y + \gamma\, w\, (\alpha - \mathrm{err}),\, \alpha_{\min},\, \alpha_{\max})$.
   - Form two-sided prediction set $\hat{C}_i \leftarrow \{0 : \hat{p}_i \le Q(\mathbf{s}^{(0)}, \alpha_0)\} \cup \{1 : 1 - \hat{p}_i \le Q(\mathbf{s}^{(1)}, \alpha_1)\}$ and alert indicator $I_{\mathrm{alert},i} \leftarrow \mathbf{1}[\hat{C}_i = \{1\}]$ (never actuate on $\emptyset$).
   - Monitor causal pre-actuation hit $y_{\mathrm{pre},i} \in \{0, 1\}$ over $(t_i + 60, t_i + 70]$ by $t_{\mathrm{act},i} = t_i + 70\,\mathrm{s}$ (under $\mathrm{Gated\text{-}Noisy}$, replace $y_{\mathrm{pre},i}$ by imperfect sensor indicator $\tilde{y}_{\mathrm{pre},i}$ with $5\text{-s}$ reporting lag [$t_{\mathrm{hit}} \le t_i+65$], $10\%$ false-negative miss rate on detectable hits, and $2\%$ false-positive trigger on all non-detectable $\{1\}$ alerts—both truly unresolved alerts and post-65 s lag-censored hits).
   - **Non-alert ($I_{\mathrm{alert},i} = 0$):** set $A_i \leftarrow 0$, observe simulator-confirmed label $y_{\mathrm{obs},i}$ (Algorithm S1) at maturation $T_{\mathrm{avail},i} = (s-1)H + \min(t_{\mathrm{hit},i}, \tau_{\mathrm{hor},i})$, and push with unit weight $w_i \leftarrow 1$.
   - **Unconditional probing ($\mathrm{Probe\text{-}20}$, $P$):** if $I_{\mathrm{alert},i} = 1$ and $U_i < q$, withhold $A_i \leftarrow 0$ and push $y_{\mathrm{obs},i}$ with $w_i \leftarrow 1/q = 5$; else meter ($A_i \leftarrow 1$, censored).
   - **Cancel-only probing ($\mathrm{Cancel\text{-}Only}$, $B$):** when $I_{\mathrm{alert},i} = 1$ and $y_{\mathrm{pre},i} = 1$, cancel any pending probe ($U_i < q$) and execute metering ($A_i \leftarrow 1$) while preserving $P$'s exact feedback rule—pushing $y_{\mathrm{obs},i} = 1$ with $w_i \leftarrow 1/q = 5$ iff $U_i < q$, and censoring non-drawn pre-70 s alerts. When $y_{\mathrm{pre},i} = 0$, probe ($A_i \leftarrow 0, w_i \leftarrow 5$) iff $U_i < q$, else meter (censored). Comparing $B - P$ isolates pure physical probe cancellation, while $G - B$ isolates feedback reweighting: $(G - P) = (B - P) + (G - B)$.
   - **Pre-actuation-gated probing ($\mathrm{PreAct\text{-}Gated}$, $G$) and noisy-sensor gating ($\mathrm{Gated\text{-}Noisy}$, $G_{\mathrm{noisy}}$):** let $g_i \leftarrow y_{\mathrm{pre},i}$ (or $\tilde{y}_{\mathrm{pre},i}$). If $g_i = 1$, cancel any pending probe ($U_i < q$), actuate metering ($A_i \leftarrow 1$) at $t_{\mathrm{act},i}$, and immediately push sensor-declared positive $y = 1$ with **unit weight** $w_i \leftarrow 1$ at $T_{\mathrm{avail},i} = (s-1)H + t_{\mathrm{act},i}$ across all triggered $\{1\}$ alerts (even if triggered by a noisy-sensor false positive); if $g_i = 0$, probe ($A_i \leftarrow 0$, push true $y_{\mathrm{obs},i}$ with $w_i \leftarrow 1/q = 5$) iff $U_i < q$, else meter (censored; Proposition 30).
   - **Metered actuation ($A_i = 1$) & pre-actuation sensing ($\mathrm{PreAct\text{-}Sense}$, $S$):** actuate at $t_{\mathrm{act},i}$ using the 10-s-lagged upstream storage guard $h_d = \mathrm{clip}((0.65 - \rho_{\mathrm{up}}^{\mathrm{lag}})/0.40, 0, 1)$ and 15-s recovery detector (or $t_i + 660\,\mathrm{s}$ safety cap + hold); push $(1, \mathbf{1}[1 \notin \hat{C}_i], 1, T_{\mathrm{avail},i})$ iff $\mathsf{pol} = \mathrm{PreAct\text{-}Sense}$ and $y_{\mathrm{pre},i} = 1$, else censored. (Withholding metering in the field does not automatically supply a continuous queue-tail sensor.)

*Stage 3: Exact single-target counterfactual replay separating true online continuation from fixed-future continuation*
5. **for** every disruption slot $i$ in shift $s$ (both alerted and non-alerted; zero hybrid mixing) **do**:
   - Replay shift $s$ from $t = 0$ with identical random seed, demand file, shift-start $(\alpha_0, \alpha_1, \mathcal{Q}_{\mathrm{fb}})$, and realized prefix actions $A_{<i}$ (verifying fork-state parity $\max|\hat{p}_{\mathrm{branch}} - \hat{p}_{\mathrm{parent}}| \le 10^{-9}$ at $t_{\mathrm{issue},i}$).
   - Intervene by forcing $A_i \leftarrow 0$ at slot $i$ and evaluate pure continuation worlds through $\tau_{\mathrm{hor},i} = \min(H-1, t_i+1200\,\mathrm{s})$:
     (i) *Fixed-holdout world* $Y_i(\mathcal{H}_i, 0; \pi_0)$: set all subsequent actions $A_{>i} \leftarrow 0$.
     (ii) *True online policy-continuation world* $Y_i(\mathcal{H}_i, 0; \pi_{>i}^{\mathrm{online}})$: carry live $(\alpha_0, \alpha_1, \mathcal{Q}_{\mathrm{fb}})$ across the intervention and **re-execute the arm's live features, logistic scoring, conformal quantiles, feedback heap pops, and pre-actuation gating at every subsequent slot $j > i$** inside $\tau_{\mathrm{hor},i}$ (audited against fixed-future replay $\pi_{>i}^{\mathrm{fixed}}$ in Table S18b; $y_{\mathrm{pre},i} = 1$ fixes $Y_i = 1$ across both history-preserving worlds).
<!-- /ALGO_BLOCK:S2 -->

**Physical blockage, recovery detection, green-time actuation mapping and hand-checkable worked trace.** Algorithm S2 provides a concise methods specification alongside the archived recovery-detector, signal-controller and continuous-shift simulation modules. Dynamic SUMO shifts distinguish three separate timestamps: (i) **blockage speed-cap release**, capping affected lanes to $0.001\,\mathrm{m\,s^{-1}}$ over $[t_0, t_0 + \Delta)$ and restoring nominal speed limits at $t_0 + \Delta$; (ii) **detector recovery confirmation or safety timeout** (ending active metering), reading a ~10-s lagged observation buffer, suppressing recovery exit during the first 30 s of actuation ($t < t_{\mathrm{act}} + 30$ s), and requiring the **20-s trailing mean** of lagged incident-link speed ($\ge 0.50\,v_{\mathrm{ff}}$), the **20-s trailing mean** of lagged **storage-ratio density** ($\rho \le 0.25$, vehicle count divided by $7\,\mathrm{m/veh}$ estimated link storage, not loop time occupancy), and the **instantaneous** lagged halted count ($\le 2$) to persist jointly for 15 consecutive seconds (inclusive of the first satisfying second), OR reaching the safety timeout $t \ge t_0 + 660$ s measured from **incident onset $t_0$** (timeout indicates cap expiration, not confirmed physical clearance; events that already reach the queue-extension threshold between issue $t_0 + 60$ s and actuation $t_0 + 70$ s are not post-actuation arrivals); and (iii) **post-recovery hold expiration** (60 s SLC, 28 s Barcelona; 24 s configured on Paris) before full return to nominal timing. **Exact green-time actuation mapping (evaluated every 1 s):** nominal cycle/green/clearance plans $(C, g_{\mathrm{main}}, g_{\mathrm{cross}}, y, a_r, g_{\min})$ are $(108, 62, 36, 3, 2, 12)$ s on SLC ($g_{\max} = 86$ s), $(80, 50, 20, 3, 2, 12)$ s on Paris ($g_{\max} = 58$ s), and $(90, 52, 28, 3, 2, 12)$ s on Barcelona ($g_{\max} = 68$ s), with total green $G_{\mathrm{tot}} = g_{\mathrm{main}} + g_{\mathrm{cross}}$. During active or hold phases ($A_i = 1$), upstream metering intensity is $h_d = \mathrm{clip}((0.65 - \rho_{\mathrm{up}}) / 0.40,\, 0,\, 1)$, attenuated by $0.35\times$ during post-recovery hold whenever $\rho_{\mathrm{crit}} < 0.22$. When $h_d > 0.02$ (note that alert trigger rate does not equal actual green-trimming rate when $h_d \le 0.02$), upstream signals use hop weights $w_{\mathrm{hop}} = 1.0$ (1st upstream) and $0.72$ (2nd upstream) toward floor $t_{\mathrm{gm}} = \max(g_{\min},\, \mathrm{round}(0.20\,G_{\mathrm{tot}}))$, giving $g_{\mathrm{cut}} = \max(g_{\min},\, \mathrm{round}(g_{\mathrm{main}} - h_d w_{\mathrm{hop}}(g_{\mathrm{main}} - t_{\mathrm{gm}})))$; the local signal (when active or $\rho_{\mathrm{crit}} > 0.35$) uses floor $t_{\mathrm{loc}} = \max(g_{\min},\, \mathrm{round}(0.45\,G_{\mathrm{tot}}))$ and $g_{\mathrm{cut}} = \max(g_{\min},\, \mathrm{round}(g_{\mathrm{main}} - 0.75\,h_d(g_{\mathrm{main}} - t_{\mathrm{loc}})))$. On two-way SLC (directional mode), only the affected main direction is capped at $g_{\mathrm{aff}} = g_{\mathrm{cut}}$ (transitioning through affected-yellow/opposing-green into opposing-only green bounded by $g_{\max}$ while keeping $g_{\mathrm{cross}}$ nominal); on one-way Barcelona and Paris (symmetric mode), $g_{\mathrm{main}} \leftarrow g_{\mathrm{cut}}$ and $g_{\mathrm{cross}} \leftarrow G_{\mathrm{tot}} - g_{\mathrm{cut}}$. Targets update every 1-s tick and take effect within the NEMA phase state machine subject to $g_{\min}$, $g_{\max}$, yellow $y$ and all-red $a_r$. **Hand-checkable worked trace (Barcelona):** for nominal $52/28$ s ($G_{\mathrm{tot}} = 80$, $g_{\min} = 12$) with lagged $\rho_{\mathrm{up}} = 0.35$, active intensity is $h_d = (0.65 - 0.35)/0.40 = 0.75 > 0.02$; upstream floor $t_{\mathrm{gm}} = \max(12, \mathrm{round}(0.20 \times 80)) = 16$ s gives 1st-hop $g_{\mathrm{cut}} = \mathrm{round}(52 - 0.75 \times 1.0 \times 36) = 25$ s ($g_{\mathrm{cross}} = 55$ s) and 2nd-hop $g_{\mathrm{cut}} = \mathrm{round}(52 - 0.75 \times 0.72 \times 36) = 33$ s ($g_{\mathrm{cross}} = 47$ s), while local floor $t_{\mathrm{loc}} = \mathrm{round}(0.45 \times 80) = 36$ s gives $g_{\mathrm{cut}} = \mathrm{round}(52 - 0.75 \times 0.75 \times 16) = 43$ s ($g_{\mathrm{cross}} = 37$ s). Once 20-s lagged means pass recovery for 15 consecutive ticks (e.g., exiting active phase at $t = 727$ s; or at onset safety cap $t = 600 + 660 = 1{,}260$ s if unrecovered for nominal $t_0 = 600$ s), the 28-s post-recovery hold spans the half-open interval $[727, 755)$ s; if $\rho_{\mathrm{crit}} = 0.18 < 0.22$ and $\rho_{\mathrm{up}} = 0.35$, $h_d$ drops to $0.75 \times 0.35 = 0.2625$, relaxing 1st-hop $g_{\mathrm{cut}}$ to $\mathrm{round}(52 - 0.2625 \times 36) = 43$ s ($g_{\mathrm{cross}} = 37$ s), 2nd-hop to $\mathrm{round}(52 - 0.2625 \times 0.72 \times 36) = 45$ s ($g_{\mathrm{cross}} = 35$ s), and local to nominal $52/28$ s (since $\rho_{\mathrm{crit}} \le 0.35$) before full return to $52/28$ s at $t = 755$ s. Note that $t_{\mathrm{act},i} = t_0 + 70$ s marks controller enablement rather than necessarily the first second at which an actual physical signal phase diverges from un-metered timing (which also depends on active NEMA phase timers, $g_{\min}$, $g_{\max}$, yellow and all-red clearance). Because nominal disruption onsets follow $t_0 = 600 + 900k \pm 30$ s ($k \in \{0,1,2,3\}$), every slot matures by $\le 4{,}530$ s inside its own 5,400-s shift; cross-shift persistence therefore carries already-matured feedback records from shift $s$ to drain before the first alert of shift $s+1$ (calibration persists while traffic is reinitialized across shifts).

### Table S3 | Explicit adaptive conformal inference hyperparameters across study regimes

| Study regime | Quantile & update rule | Step $\gamma$ | Clip range | Feedback clock | Action rule |
|---|---|---:|---|---|---|
| California 2024-11 replay | Two-sided empirical “higher” $1+\lceil(n-1)(1-\alpha)\rceil$; no probing | 0.01 | $[0.001, 0.999]$ | $Y=1$ at $t_{\mathrm{hit}}+1$ slot end; $Y=0$ at right endpoint $t_0+2\Delta$ with $\ge 75\%$ valid coverage (10–470 min) | Singleton $\{1\}$ |
| Static single-event replays (SLC/Paris/BCN) | Two-sided split-conformal ($\alpha_0, \alpha_1$) | 0.02 | $[0.0, 1.0]$ | Stopping time ($t_{\mathrm{avail}} \le t_{\mathrm{issue}}$) | Singleton $\{1\}$ |
| Developmental 1,152-shift suite ($n=6$ histories) | Two-sided capped $\lceil(n+1)(1-\alpha)\rceil$ | 0.04 | $[0.001, 0.999]$ | Overlapping 1,200-s windows (non-overlapping blockages) | Strict $\hat{C}_i = \{1\}$ |
| Pre-specified continuous-shift suite ($n=20$ histories) | Two-sided augmented & capped $\lceil(n+1)(1-\alpha)\rceil$; 20% singleton probing | 0.04 | $[0.001, 0.999]$ | Overlapping 1,200-s windows (independent $\pm 30$ s jitter on nominal $600+900k$ s onsets; 840–960 s inter-onset) | Strict $\hat{C}_i = \{1\}$ |
| Earlier one-sided 40-shift sensitivity (Note 7) | One-sided ($\alpha_{0,\mathrm{live}}$) | 0.02 | $[0.005, 0.50]$ | Matured un-metered $Y=0$ only | $\hat{p} > q_{0,\mathrm{live}}$ |

## Supplementary Note 3: Pressure control specifications, Barcelona factorial and break-even precision

**Signed max-pressure (Varaiya 2013, Eq. 21).** For each turn movement $(l, m)$ with queue $x(l, m)$, downstream turning fractions $r(m, p)$, and usable lane count $c_{\mathrm{eff}}(l, m)$, signed pressure is $w(l, m) = x(l, m) - \sum_p r(m, p) x(m, p)$ without truncation at zero. Phase pressure sums $c_{\mathrm{eff}}(l, m) w(l, m)$ over movements served by the phase. Under incident-aware local disabling, $c_{\mathrm{eff}} = 0$ on movements entering a fully blocked link. On shared through-turn approaches, usable lane counts approximate independent discharge channels rather than explicit shared-lane queue blocking.

**Capacity-aware backpressure (Grégoire et al. 2015, Eq. 5 and Alg. 1).** With link vehicle count $X_a$, jam storage $C_a$, zone maximum $C_\infty$, and exponent $m = 2$, normalized pressure is

$$P_a(X_a) = \min\!\left(1,\; \frac{X_a}{C_\infty} + \left(2 - \frac{C_a}{C_\infty}\right)\frac{(X_a/C_a)^m}{1 + (X_a/C_a)^{m-1}}\right),$$

and movement weight is $w(a, b) = d_{a,b} \max(0, P_a(X_a) - P_b(X_b))$ with turn-presence indicator $d_{a,b} = \mathbf{1}[x(a, b) > 0]$ (setting $P_b = 1$ under downstream-blocked incident-aware mode). Link vehicle counts include both queued and moving vehicles on monitored approach and downstream links, aggregated across downstream receiving edges. When all phase pressures tie at zero, the work-conserving rule compares unblocked weighted demand across phases before retaining the active phase on remaining ties. In the 360-s pressure benchmark (Fig. 4b), controllers update continuously with a 30-s incident-aware detection delay on incident-aware arms; in the static $n=100$ benchmark (Table S4b), controllers read 10-s lagged observations without external incident notification.

**Municipal 2024 Barcelona gauging inputs and synthetic cross-street flows.** Weekday counts (December 2024) on Carrer de València report 27,013 veh day$^{-1}$ at station 4073 (Rambla de Catalunya) and 26,556 veh day$^{-1}$ at station 4063 (Pau Claris), mean 26,784.5 veh day$^{-1}$. Scaling those 2-lane gauge counts by an assumed peak-hour factor $K = 0.070$ projects **1,874.9 veh h$^{-1}$** onto the simulated 4-lane OSM corridor (not same-day network-wide observed turning flows; downstream station 4047 records 19,388 veh day$^{-1} \times 0.070 = 1,357.2$ veh h$^{-1}$, close to the 1,350 veh h$^{-1}$ synthetic peak). Synthetic cross-street approach demands are set to 420 / 220 veh h$^{-1}$ at the critical intersection, 260 / 260 / 320 / 120 / 120 veh h$^{-1}$ across upstream cross approaches, and 260 / 240 veh h$^{-1}$ downstream, with 15% turning shares applied specifically to demand sources configured with turning routes. **Paired ratio-of-means bootstrap versus mean-difference $t_{19}$ CIs:** percentage changes in Fig. 4b and Tables S4–S11 report paired bootstrap 95% CIs on the ratio of paired means $100\,(\bar{D}_a - \bar{D}_0)/\bar{D}_0$, whereas Table S14 and Fig. 6c report $t_{19}$ CIs on mean shift delay differences scaled by baseline mean (e.g. Salt Lake City 20% Always metering: $[-29.26, +8.49]\%$ paired ratio-of-means bootstrap vs $[-35.13, +8.54]\%$ baseline-scaled $t_{19}$ mean-difference CI).

### Table S4 | Controlled single-factor Barcelona $2 \times 2$ demand $\times$ protocol-bundle factorial (800 runs, 4-lane 360-s closure)

Fixed-exit bundle: minor feeder split 68/12 s, 30-s observation buffer, actuation at $t_0+30$ s, fixed clearance-time exit. State-exit bundle: uniform 52/28 s split, 10-s buffer, actuation at $t_0+70$ s, state-based recovery exit (capped at $t_0+660$ s). *(Static single-event configuration using seeds 9001–9020: isolated 360-s 4-lane closure—distinct seed draw from Fig. 4b's Barcelona 1,350 benchmark [seeds 601–620] and distinct from continuous 4-blockage shifts in Table S14.)*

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

**Pure factor & interaction contrasts (0% bypass, veh-h vs fixed timing):** Holding the fixed-exit bundle constant and raising demand from 1,350 to 1,874.9 veh h$^{-1}$ shifts delay change by $+4.83$ (No-hold), $+38.86$ (Fixed hold), $+39.32$ (Soft hold) and $+15.79$ veh-h (Grégoire), whereas under state-exit raising demand shifts Soft hold by $-14.01$ veh-h (demand $\times$ bundle interaction **$-53.32$ veh-h** for Soft hold and **$-39.85$ veh-h** for Fixed hold). Holding demand at 1,874.9 veh h$^{-1}$ and switching from fixed-exit to state-exit shifts delay change by $-7.57$ (No-hold), $-50.77$ (Fixed hold), $-69.59$ (Soft hold; vs $-16.27$ at 1,350; **20/20** safety-cap exits specifically for Soft hold at $+300$ s past clearance vs median $+176$ s on No-hold/Fixed hold) and $-30.04$ veh-h (Grégoire); the resulting state-exit bundle delay levels relative to its own fixed-timing baseline are $-2.64\%$ (Fixed hold) and $-11.69\%$ (Soft hold) (percentages of baseline, not percentages of $-50.77$ / $-69.59$).

### Table S4b | Paris Rue Danton movement-definition sensitivity: turn excluded vs turn included (800 runs)

At the Paris joined signal on Boulevard Saint-Germain and Rue Danton, the one-lane Rue Danton approach (186.87 m, 159.2 veh h$^{-1}$) traverses a 0.45-m intra-junction connector before turning left onto the downstream affected arterial during the cross-street green phase. Including this two-hop turn in cross-street phase pressure achieves exact 1-to-1 route-movement coverage across all **25 configured cross-street route-approach combinations** across the three corridors—Salt Lake City (10/10), Paris (7/7) and Barcelona (8/8), with zero dropped or duplicated configured routes (scope: configured cross-street movements, not full-network vehicle conservation). The 800 Paris sensitivity runs decompose into **240 fixed-timing baselines** (**40** per-seed across seeds 501–520 $\times$ 2 bypass + **200** per-event across events 201–300 $\times$ 2 bypass, matching prior fixed-timing baselines to exact **0.0 veh-h** across all **40/40** per-seed and **200/200** per-event comparisons) plus **560 pressure runs** (160 fixed 360-s + 400 static 100-event; 0 teleports, 0 colliding-vehicle steps, 0 signal-safety violations). With the Rue Danton turn included, all eight 360-s Paris pressure comparisons have strictly positive marginal paired bootstrap 95% CIs (+7.50% to +15.81%; seed win rates vs fixed timing 15%–25%; unadjusted two-sided Wilcoxon $P = 0.00059$–$0.040$, exploratory 8-test Holm $P = 0.0047$–$0.061$ with 4/8 below 0.05), and static $n = 100$ Grégoire shifts from −0.39%/−0.42% to +1.62% (spans zero, 0% bypass) and +3.12% (20% bypass); static $n = 100$ two-sided Wilcoxon $P$-values below ($n_{\mathrm{eff}} = 100$, zero ties) use the unrounded asymptotic normal approximation ($W = 643, 1{,}635, 586, 1{,}592$).

| Paris suite & bypass | Policy arm | Danton turn excluded % [95% CI] | Danton turn included % [95% CI] | $\Delta$veh-h | Win rate / raw $P$ |
|---|---|---|---|---:|---|
| 360-s 20-seed (0% byp) | Varaiya (uninf.) | +8.25% $[+1.17, +15.11]$ | +9.38% $[+1.11, +18.78]$ | +16.10 | 20% / $P = 0.0400$ |
| 360-s 20-seed (0% byp) | Varaiya (inc.-aware) | +10.70% $[+2.14, +19.79]$ | +11.19% $[+3.27, +18.92]$ | +19.19 | 15% / $P = 0.0192$ |
| 360-s 20-seed (0% byp) | Grégoire (uninf.) | +5.90% $[-2.24, +13.76]$ | +11.14% $[+1.97, +19.98]$ | +19.11 | 15% / $P = 0.0094$ |
| 360-s 20-seed (0% byp) | Grégoire (inc.-aware) | +4.48% $[-3.49, +12.03]$ | +9.15% $[+0.86, +17.12]$ | +15.71 | 15% / $P = 0.0153$ |
| 360-s 20-seed (20% byp) | Varaiya (uninf.) | +11.78% $[+6.12, +17.91]$ | +13.99% $[+6.66, +22.29]$ | +22.42 | 15% / $P = 0.0010$ |
| 360-s 20-seed (20% byp) | Varaiya (inc.-aware) | +19.11% $[+8.39, +30.62]$ | +15.81% $[+8.21, +24.19]$ | +25.32 | 15% / $P = 7.076 \times 10^{-4}$ |
| 360-s 20-seed (20% byp) | Grégoire (uninf.) | +11.55% $[+2.98, +20.96]$ | +7.50% $[+1.96, +13.10]$ | +12.02 | 25% / $P = 0.0240$ |
| 360-s 20-seed (20% byp) | Grégoire (inc.-aware) | +9.98% $[+1.88, +19.56]$ | +11.74% $[+6.44, +17.53]$ | +18.82 | 15% / $P = 5.856 \times 10^{-4}$ |
| Static $n=100$ (0% byp) | Varaiya (exact) | +10.05% $[+7.19, +12.83]$ | +10.25% $[+6.77, +13.93]$ | +17.91 | 14% / $P = 9.740 \times 10^{-11}$ |
| Static $n=100$ (0% byp) | Grégoire (exact) | -0.39% $[-2.91, +2.25]$ | +1.62% $[-0.94, +4.04]$ | +2.83 | 32% / $P = 0.0022$ |
| Static $n=100$ (20% byp) | Varaiya (exact) | +11.84% $[+9.00, +14.65]$ | +11.09% $[+7.87, +14.29]$ | +18.43 | 13% / $P = 2.612 \times 10^{-11}$ |
| Static $n=100$ (20% byp) | Grégoire (exact) | -0.42% $[-2.59, +1.64]$ | +3.12% $[+0.69, +5.62]$ | +5.18 | 36% / $P = 0.0013$ |

### Table S5 | Four-regime break-even precision & bootstrap decomposition for Salt Lake City (40 matched-policy cells, 960 runs)

Linear net benefit $B(p) = (G + C)p - C$ has endpoints $B(0) = -C$ and $B(1) = G$ (Supplementary Note 1). Across the 20 incident-free cells (comparison cells, not independent samples), 18 have a standard interior lower threshold spanning **8.95%–53.40%** (including 26.39%, 28.19%, 48.46% and 53.40%), while 2 cells (0%-bypass frozen symmetric soft hold) have no beneficial precision region ($G < 0, C > 0$). Across the 20 simulated short-blockage cells, 10 dominate across all $p \in (0, 1]$ ($G > 0, C \le 0$), 8 have standard lower thresholds (0.81%–6.72% plus 80.34% at 20% bypass, 180 s where $Q_{++} = 0.49$, i.e. 48.8% of bootstrap draws have $G > 0, C > 0$), and **2 cells have inverted upper thresholds** ($G < 0, C < 0$: 0%-bypass frozen symmetric soft hold at 120 s [$B(p) > 0 \iff p < 39.03\%$] and 180 s [$B(p) > 0 \iff p < 0.17\%$, or 0.16% from 2-decimal rounded values]). Quadrant shares over 10,000 paired bootstrap draws: $Q_{++}/Q_{+-}/Q_{-+}/Q_{--}$. Conditional 95% intervals are computed only inside $Q_{++}$ when $Q_{++} \ge 0.50$. Note that Table S5 compares fixed 360-s vs 0/120/180-s closures—distinct from Table S8/S10 density-proxy labels and dynamic $y_{\mathrm{chain},25}$ endpoints.

| Bypass | Policy | Negative regime | $G_{\mathrm{TP}}$ | $C_{\mathrm{FP}}$ | Beneficial $p$ rule | Quad. (++ / +− / −+ / −−) | Cond. 95% int. | Net @ $p=0.30$ [95% CI] |
|---|---|---|---:|---:|---|---|---|---|
| 0% | Fixed hold (frz.) | 0 s (matched div.) | +55.31 | +10.30 | $p > 15.70\%$ | 0.94/0.00/0.06/0.00 | $[7.49, 58.53]$ | +9.38 $[-11.86, +29.26]$ |
| 0% | Fixed hold (frz.) | 0 s (no div.) | +55.31 | +10.30 | $p > 15.70\%$ | 0.95/0.00/0.05/0.00 | $[7.39, 59.73]$ | +9.38 $[-10.56, +29.32]$ |
| 0% | Fixed hold (frz.) | 120 s blockage | +55.31 | -22.13 | All $p \ge 0$ | 0.34/0.61/0.02/0.03 | — | +32.09 $[-0.28, +72.61]$ |
| 0% | Fixed hold (frz.) | 180 s blockage | +55.31 | -0.77 | All $p \ge 0$ | 0.10/0.85/0.01/0.04 | — | +17.14 $[-2.90, +37.35]$ |
| 0% | Soft hold sym. (frz.) | 0 s (matched div.) | -36.57 | +6.57 | None ($B < 0$) | 0.17/0.00/0.83/0.00 | — | -15.57 $[-37.17, +6.26]$ |
| 0% | Soft hold sym. (frz.) | 0 s (no div.) | -36.57 | +6.57 | None ($B < 0$) | 0.15/0.00/0.85/0.00 | — | -15.57 $[-37.43, +6.12]$ |
| 0% | Soft hold sym. (frz.) | 120 s blockage | -36.57 | -23.41 | Inv. $p < 39.03\%$ | 0.02/0.14/0.16/0.68 | — | +5.42 $[-29.02, +49.13]$ |
| 0% | Soft hold sym. (frz.) | 180 s blockage | -36.57 | -0.06 | Inv. $p < 0.17\%$ | 0.09/0.06/0.36/0.48 | — | -10.93 $[-32.66, +10.11]$ |
| 0% | Soft hold sym. (cal.) | 0 s (matched div.) | +17.13 | +6.73 | $p > 28.19\%$ | 0.67/0.00/0.33/0.00 | $[6.17, 78.06]$ | +0.43 $[-22.02, +23.09]$ |
| 0% | Soft hold sym. (cal.) | 0 s (no div.) | +17.13 | +6.73 | $p > 28.19\%$ | 0.68/0.00/0.32/0.00 | $[6.31, 79.31]$ | +0.43 $[-22.67, +22.48]$ |
| 0% | Soft hold sym. (cal.) | 120 s blockage | +17.13 | -21.89 | All $p \ge 0$ | 0.24/0.43/0.12/0.21 | — | +20.46 $[-14.01, +62.70]$ |
| 0% | Soft hold sym. (cal.) | 180 s blockage | +17.13 | -0.61 | All $p \ge 0$ | 0.17/0.50/0.06/0.27 | — | +5.56 $[-16.82, +27.97]$ |
| 0% | Soft hold dir. (frz.) | 0 s (matched div.) | +22.31 | +7.10 | $p > 24.13\%$ | 0.72/0.00/0.28/0.00 | $[6.29, 76.47]$ | +1.73 $[-21.48, +24.12]$ |
| 0% | Soft hold dir. (frz.) | 0 s (no div.) | +22.31 | +7.10 | $p > 24.13\%$ | 0.72/0.00/0.28/0.00 | $[6.23, 76.53]$ | +1.73 $[-21.45, +24.43]$ |
| 0% | Soft hold dir. (frz.) | 120 s blockage | +22.31 | -1.18 | All $p \ge 0$ | 0.34/0.38/0.13/0.15 | — | +7.52 $[-41.64, +56.02]$ |
| 0% | Soft hold dir. (frz.) | 180 s blockage | +22.31 | -0.54 | All $p \ge 0$ | 0.14/0.58/0.09/0.19 | — | +7.07 $[-16.39, +29.61]$ |
| 0% | Soft hold dir. (cal.) | 0 s (matched div.) | +45.88 | +6.89 | $p > 13.06\%$ | 0.89/0.00/0.11/0.00 | $[5.23, 64.06]$ | +8.94 $[-13.65, +30.72]$ |
| 0% | Soft hold dir. (cal.) | 0 s (no div.) | +45.88 | +6.89 | $p > 13.06\%$ | 0.88/0.00/0.12/0.00 | $[5.19, 62.64]$ | +8.94 $[-14.23, +30.91]$ |
| 0% | Soft hold dir. (cal.) | 120 s blockage | +45.88 | -1.10 | All $p \ge 0$ | 0.42/0.47/0.05/0.05 | — | +14.54 $[-33.93, +64.36]$ |
| 0% | Soft hold dir. (cal.) | 180 s blockage | +45.88 | +0.38 | $p > 0.81\%$ | 0.58/0.31/0.10/0.01 | $[0.05, 25.64]$ | +13.50 $[-8.91, +35.69]$ |
| 20% | Fixed hold (frz.) | 0 s (matched div.) | +68.65 | +6.75 | $p > 8.95\%$ | 1.00/0.00/0.00/0.00 | $[4.91, 26.87]$ | +15.87 $[+0.79, +34.21]$ |
| 20% | Fixed hold (frz.) | 0 s (no div.) | +68.65 | +10.30 | $p > 13.05\%$ | 1.00/0.00/0.00/0.00 | $[7.21, 35.52]$ | +13.38 $[-1.66, +31.71]$ |
| 20% | Fixed hold (frz.) | 120 s blockage | +68.65 | +1.14 | $p > 1.64\%$ | 1.00/0.00/0.00/0.00 | $[0.62, 6.35]$ | +19.79 $[+4.84, +37.84]$ |
| 20% | Fixed hold (frz.) | 180 s blockage | +68.65 | -1.42 | All $p \ge 0$ | 0.02/0.98/0.00/0.00 | — | +21.59 $[+6.32, +39.80]$ |
| 20% | Soft hold sym. (frz.) | 0 s (matched div.) | +5.74 | +5.40 | $p > 48.46\%$ | 0.57/0.00/0.43/0.00 | $[5.46, 76.71]$ | -2.06 $[-26.18, +21.67]$ |
| 20% | Soft hold sym. (frz.) | 0 s (no div.) | +5.74 | +6.57 | $p > 53.40\%$ | 0.57/0.00/0.43/0.00 | $[6.40, 77.65]$ | -2.88 $[-26.87, +21.23]$ |
| 20% | Soft hold sym. (frz.) | 120 s blockage | +5.74 | -0.37 | All $p \ge 0$ | 0.07/0.50/0.05/0.37 | — | +1.98 $[-22.11, +26.04]$ |
| 20% | Soft hold sym. (frz.) | 180 s blockage | +5.74 | +23.45 | $p > 80.34\%$ | 0.49/0.09/0.39/0.03 | — | -14.69 $[-56.19, +20.54]$ |
| 20% | Soft hold sym. (cal.) | 0 s (matched div.) | +18.76 | +4.95 | $p > 20.87\%$ | 0.67/0.00/0.33/0.00 | $[4.18, 77.37]$ | +2.16 $[-23.55, +27.29]$ |
| 20% | Soft hold sym. (cal.) | 0 s (no div.) | +18.76 | +6.73 | $p > 26.39\%$ | 0.68/0.00/0.32/0.00 | $[5.68, 82.61]$ | +0.92 $[-23.99, +25.82]$ |
| 20% | Soft hold sym. (cal.) | 120 s blockage | +18.76 | +1.35 | $p > 6.72\%$ | 0.67/0.00/0.33/0.00 | $[0.93, 45.63]$ | +4.68 $[-20.68, +29.93]$ |
| 20% | Soft hold sym. (cal.) | 180 s blockage | +18.76 | -0.76 | All $p \ge 0$ | 0.05/0.63/0.01/0.31 | — | +6.16 $[-18.97, +31.32]$ |
| 20% | Soft hold dir. (frz.) | 0 s (matched div.) | +22.99 | +4.91 | $p > 17.59\%$ | 0.75/0.00/0.25/0.00 | $[4.96, 72.14]$ | +3.46 $[-16.95, +23.18]$ |
| 20% | Soft hold dir. (frz.) | 0 s (no div.) | +22.99 | +7.10 | $p > 23.59\%$ | 0.76/0.00/0.24/0.00 | $[7.04, 78.55]$ | +1.93 $[-17.64, +21.55]$ |
| 20% | Soft hold dir. (frz.) | 120 s blockage | +22.99 | +1.13 | $p > 4.69\%$ | 0.76/0.00/0.24/0.00 | $[1.11, 34.16]$ | +6.11 $[-13.28, +25.61]$ |
| 20% | Soft hold dir. (frz.) | 180 s blockage | +22.99 | +0.55 | $p > 2.33\%$ | 0.66/0.11/0.16/0.07 | $[0.17, 24.37]$ | +6.51 $[-12.63, +26.08]$ |
| 20% | Soft hold dir. (cal.) | 0 s (matched div.) | +40.33 | +4.83 | $p > 10.69\%$ | 0.85/0.00/0.15/0.00 | $[3.89, 58.05]$ | +8.72 $[-13.95, +31.18]$ |
| 20% | Soft hold dir. (cal.) | 0 s (no div.) | +40.33 | +6.89 | $p > 14.60\%$ | 0.85/0.00/0.15/0.00 | $[5.35, 65.09]$ | +7.27 $[-14.85, +30.21]$ |
| 20% | Soft hold dir. (cal.) | 120 s blockage | +40.33 | +1.14 | $p > 2.76\%$ | 0.85/0.00/0.14/0.00 | $[0.78, 24.07]$ | +11.30 $[-10.53, +33.97]$ |
| 20% | Soft hold dir. (cal.) | 180 s blockage | +40.33 | +0.46 | $p > 1.13\%$ | 0.66/0.20/0.11/0.04 | $[0.09, 17.74]$ | +11.77 $[-10.89, +34.65]$ |

## Supplementary Note 4: Double-precision NGSIM gate-crossing bounds and UDOT conservation models

In the full preprocessing pipeline, vehicle admission filters rear-bumper positions onto $[L-10,\; L+60]$ m. While increasing a vehicle's length across the lower gate ($L-10$ m) can only add vehicles (preserving monotonicity), crossing the upper gate ($L+60$ m) can drop a vehicle and invert monotonicity in general. Exhaustive inspection of all **542** ambiguous-length entities across every raw 0.1-s Peachtree frame in IEEE-754 double precision ($\varepsilon = 10^{-9}$ m outward margin) recorded **0** lower-gate crossings, **0** upper-gate crossings, and **0** monotonicity violations. All displayed decimal intervals below are **strictly outward-rounded** (lower endpoints floored, upper endpoints ceiled). All 147/147 common cycles and the single admission-boundary cycle (double-precision rear tail at green onset $[9.12395, 10.28219]$ m, outward 3-decimal $[9.123, 10.283]$ m; growth $[19.645884, 20.834604]$ m, outward 3-decimal $[19.645, 20.835]$ m and outward 2-decimal $[19.64, 20.84]$ m; zero upper-gate hit) satisfy exact mixed-assignment enclosures, including an independently proved union maximum upper bound.

### Table S6 | Peachtree vehicle-length ambiguity: double-precision scenarios and outward-rounded bounds

| Scenario / bound type | Universe ($n$) | $\ge 5$ m | $\ge 10$ m | Min margin (5 m / 10 m) | Max growth (m) |
|---|---:|---:|---:|---|---:|
| Global minimum length | 147 | 26 | 16 | — | 44.7181 |
| Global tie-break length | 148 | 27 | 18 | — | 44.7181 |
| Global maximum length | 148 | 27 | 18 | — | 43.8647 |
| Outward mixed bound (common) | 147 | $[26, 26]$ | $[16, 17]$ | 0.2021 m / 0.0712 m | $\le$ 44.7182 |
| Outward mixed bound (union) | 148 | $[26, 27]$ | $[16, 18]$ | boundary $\in [19.64, 20.84]$ m | $\le$ 44.7182 |

**Peachtree vs Lankershim release clocks, full distribution and admission rules (sampled lane-cycles within 15-min sessions, not i.i.d.):** At each 0.1-s frame, slow vehicles ($v \le 1.5\,\mathrm{m\,s^{-1}}$, front bumper $\ge -3$ m) are chained upstream from the downstream-most lead vehicle within 45 m of the stop line across $\le 15$-m bumper gaps. A cycle is admitted if the **maximum queue-tail distance across the six frames from 0.5 s before release through the release frame reaches at least 10 m**; ordinary within-link trajectories filter onto $[-5, L+40]$ m whereas the extension gate uses rear-bumper admission $[L-10, L+60]$ m. The reported growth metric is **post-release maximum tail minus full pre-release maximum tail**, where both slices include the release frame (not instantaneous at-release difference).

Across all **148/148** Peachtree cycles, **111** shorten ($<0$ m), **2** are unchanged ($0$ m), and **35** grow ($>0$ m), with median **$-0.84$ m** and range $-23.31$ to $+44.72$ m (including 5 negative shrinkages $-23.31, -21.09, -20.26, -18.05, -14.14$ m, all shown in Fig. 1c; 18 cycles $\ge 10$ m under tie-break lengths, $[16, 18]$ under candidate-length ambiguity). Peachtree ($n = 148$ union cycles; filtered to straight-through movements, with section boundary coordinates estimated from adjacent-frame link-transition midpoints rounded to $0.01$ m and assigned to upstream intersections) aligns directly to **official FHWA signal phase logs** (post-release window extending to next red) and records **0/148** strict post-green first upstream crossings (note: routine signal green is not an independent incident reopening; outward-rounded count enclosures such as $[16, 18]$ capture deterministic candidate vehicle-length ambiguity on fixed link geometry rather than video-tracking position CIs; at Intersection 5 NB during 12:45–13:00, **90 green/yellow and 100 red-phase** moving lane-frames out of **190** total across **84 distinct vehicles** [with the 100 red-phase lane-frames spanning **25** distinct vehicles; frame-level median **8.9 s**, IQR **7.1–11.8 s**, vehicle-level median **8.6 s** to nearest phase boundary] constitute a **phase-file alignment diagnostic** rather than confirmed red-light running; Fig. 1c's $+44.72$ m peak trace comes from Intersection 2 NB in the separate 16:00–16:15 session, peaking at 69.66 m below the 126 m boundary). Virtual 6-m inductive loops (Fig. 3a) are lane-time cells derived from the same NGSIM trajectories (not independent physical hardware alarms), placed at half-segment midpoints (`6 m` physical body footprint); at each 0.1-s frame, physical queue presence requires a connected queue tail reaching at least half the segment with $\ge 2$ slow vehicles, and over a 10-s (100-frame) bin under the matched-duration $\ge 25\%$ rule, each of the two bin indicators (physical queue presence and loop occupancy) must hold on $\ge 25$ of the 100 frames (not required contiguous; $\ge 0.25$ of bin frames across multi-frame bins). Under the 10-s matched-duration occupancy rule ($\ge 25\%$), operator-facing alarm positive predictive value (PPV) is **16.34%** on Peachtree (76/465 alarms: TP 76, FP 389, FN 0, TN 3,231; FPR 10.7%, FNR 0.0%) and **23.95%** on Lankershim (273/1,140 alarms: TP 273, FP 867, FN 1, TN 3,855; FPR 18.4%, FNR 0.36%). For Lankershim ($n = 246$ cycles; exported directly as `1c_lankershim_summary` in `Source_Data_Fig1.csv`), our analysis did not use cycle-by-cycle executed signal phase logs and instead inferred release from **vehicle stop-to-move transitions** (stopped duration 12–180 s with sustained stop $\ge 85\%$ over 10 s to resumed movement $\ge 50\%$ over 2 s; post-release extends to the next stop searched from $+4$ s onward [$\ge 85\%$ over 3 s] or 45 s, requiring $\ge 2$ s of post-release frames): **12/246** grew $\ge 10$ m above full pre-release maximum, **20/246** ever crossed the upstream boundary during the stop-to-inferred-release window, **16/246** ever crossed during the post-release window, and **0/246** appeared first strictly during that post-release window (these counts do not track identical vehicles or imply 16 intersections remained blocked). Lankershim is therefore not a second independent signal-green verification.

**UDOT Signal 7181 matched-inflow mapping, arrival proxies, $R$ vs $\Psi$ check, and 1-step Newell LTM timing fix ($n = 5,471$ weekday evening cycles):** Detector channels use SB upstream channel 4 (stopbar channels 32–34) and NB upstream channel 2; because single upstream channels are not independently verified as full cross-section multi-lane counts, upstream flows are treated explicitly as **arrival-rate proxies** alongside nominal capacities computed from configured lane counts (2L NB / 3L SB). Cycle-level advance-detector reach clips pre-red 180-s inflow to $[0.02,\, 0.45\,n_{\mathrm{lanes}}]$ veh s$^{-1}$, requires the **maximum of the 15 per-second 5-s trailing-mean occupancies** preceding red onset to be $< 0.45$, searches the half-open interval $[t_{\mathrm{red}},\; \min(t_{\mathrm{next\,red}},\; t_{\mathrm{green}} + \min(\mathrm{round}(\text{red dur.}),\, 60)))$ for the first 5-s trailing occupancy $\ge 0.60$, flags strictly post-green arrivals via $\mathrm{lag} > 0$, and bins regimes using the production formula **$R = \Phi / (1 - s/w)$** (algebraically equivalent to $\Psi = \Phi + s/w = 1$ when $s/w < 1$; **0 exact and 0 four-decimal rounding disagreements** across all weekday cycles). Among 464 threshold crossings, 262 (56.5%) occurred during red or at green onset and 202 (43.5% of crossings; **3.69%** of 5,471 cycles) first arrived strictly post-green. Under nominal configured capacities, zero cycles entered the target wedge; reducing **southbound capacity only to two lanes** yields **691** wedge vs **4,776** subcritical cycles (**22/46** day $\times$ approach clusters with common support), with harmonic-precision within-cluster differences reported separately from pooled cluster-bootstrap risk differences. **1-step Newell LTM timing correction (Table S6b):** In the earlier code, potential sending flow read $N_{\mathrm{in}}[n-1-\tau_f]$ while stop-zone inventory read $N_{\mathrm{in}}[n-\tau_f]$, creating a 1-step lag that falsely recorded $+0.50$ veh stopped on a free-flow unit pulse even though step-wise mass balance held. Aligning sending and receiving indices to the identical arrival clock eliminates the spurious pulse ($0.50 \to 0.00$ veh) and raises Newell LTM RMSE on matched CTM inflow from 0.4590 to **0.4853** (stop-zone, May 21–31; $r$: 0.6249 $\to$ **0.6018**) and 0.5598 to **0.5665** (whole-link); **Godunov CTM leads stop-zone RMSE (0.4484, $-31.8\%$, $r = 0.6341$ vs fixed Newell LTM 0.4853, $r = 0.6018$) and is virtually tied with fixed Newell LTM on the whole-link proxy (0.5662 vs 0.5665, difference $0.0003$ veh)** across both May 1–18 and May 21–31 (reproduced directly by the self-contained repository script without external temporary files), while both wave models continue to outperform point-queue and cycle-average models.

### Table S6b | UDOT Signal 7181 1-step Newell LTM timing fix: analytical checks and matched-inflow May 2018 RMSE

Analytical checks (exact discrete self-contained tests): Case 1 free-flow pulse ($0.5$ veh at $t=0$, always green, $\tau_{\mathrm{ff}} = 7$ s): legacy peak stop-zone queue $q_{\mathrm{stop,max}} = 0.50$ veh $\to$ fixed **$0.00$ veh**; Case 2 saturated discharge ($5$ s red [$t=0\text{–}4$], $0.4$ veh s$^{-1}$ inflow over $t=0\text{–}7$, $\tau_{\mathrm{ff}}=2$ s): legacy retains $+0.40$ veh residual during green discharge $\to$ fixed clears cleanly to $0.00$; Case 3 backward spillback ($4$ s red [$t=0\text{–}3$], $\tau_{\mathrm{bw}}=2$ s): fixed admits capacity recovery 1 step earlier upon release-wave arrival.

| Model (matched CTM inflow) | DEV stop-zone RMSE | DEV whole-link RMSE | CONF stop-zone RMSE | CONF whole-link RMSE | CONF $r$ (stop-zone) |
|---|---:|---:|---:|---:|---:|
| Cycle-avg 4 h | 0.6776 | 0.6813 | 0.6573 | 0.6610 | -0.0495 |
| Cycle-avg 108 s | 0.6743 | 0.6804 | 0.6541 | 0.6600 | 0.0274 |
| Point-queue | 0.5084 | 0.6250 | 0.5000 | 0.6097 | 0.5720 |
| **Newell-LTM (1-step fixed)** | 0.4956 | 0.5808 | 0.4853 | 0.5665 | 0.6018 |
| **Godunov-CTM** | 0.4584 | 0.5804 | 0.4484 | 0.5662 | 0.6341 |
| *Newell-LTM (uncorrected 1-step-lagged reference)* | *0.4690* | *0.5739* | *0.4590* | *0.5598* | *0.6249* |

## Supplementary Note 5: Queue-extension taxonomy, static replays and exact causal-feedback trials

### Table S7a | Queue-extension taxonomy (1-s primary vs 5-s sensitivity), pre-actuation timing and junction internal-link audit ($n = 600$ baseline episodes)

The calibration catalog contains 1,100 runs total: 600 zero-bypass baseline episodes (200 per city; 100 train + 100 calibration), 100 Salt Lake City 20%-bypass baseline calibration episodes, and 400 paired metered calibration episodes (100 each for SLC 0%, SLC 20%, Barcelona 0% and Paris 0%). All **primary queue-extension labels** ($y_{\mathrm{chain},25}$) evaluate the **first 1-s observation** of a connected slow-vehicle chain on external critical-approach edges during $(t_0+60,\, t_0+1200]$ s (Algorithm S1) and match the archived calibration records identically across **600/600** episodes (0 mismatches); **5-s sustained contact** ($y_{\mathrm{chain,5s}}$) serves both as a **separate sensitivity check** and as the **pre-specified Stage-1 admission fallback** (under which Paris still fails 99/1 train, 100/0 cal). **Pre-actuation observability $(t_0 + 60, t_0 + 70]$ s and monotonicity:** because forecast issue and probing assignment occur at $t_0 + 60$ s while earliest current-slot metering enablement occurs at $t_0 + 70$ s (not necessarily the first physical phase divergence), any 1-s first hit in $(t_0 + 60, t_0 + 70]$ s irrevocably fixes the at-least-once indicator $Y = 1$ before current metering can act. Under continuous monitoring of the same endpoint, such pre-actuation positives do not require withholding current metering to observe $Y = 1$ (and are never attributed as preventable by current-slot metering). In Stage 1 isolated baselines ($n = 200$/city), pre-actuation 1-s hits occur in **0/200** SLC episodes (min hit $+180$ s; 0/100 on SLC 20% cal), **15/200** Barcelona episodes (11/100 cal; 5-s: 11/200), and **50/200** Paris episodes (25/100 cal; 5-s: 29/200). On Stage 2 continuous shifts ($n = 320$ shift-events/stratum, where prior blockages leave carryover), under Aug. ACI + IPW20, pre-actuation 1-s hits occur in **37/44** probed alerts and **139/164** acted alerts (**176/208 = 84.6%** of singleton alerts; 182/320 all events; censored acted 173/207), leaving **7** unresolved Barcelona probes at $t_0 + 70$ s (exact per-probe join in Table S16f: **25** pre-70 s in slots 1–3, **12** pre-70 s in terminal slot 4 [100% of slot-4 probes], **7** unresolved in slots 1–3, and **0** unresolved in slot 4), compared with **7/33** probed / **25/141** acted (**32/174 = 18.4%**) on SLC 0% and **8/26** probed / **35/130** acted (**43/156 = 27.6%**) on SLC 20%. Five-fold regularization selection splits training indices into five deterministic folds, with standardization fit exclusively on the 100-event training split. Admission required $\ge 5$ training and $\ge 1$ calibration events per class (SLC 41/59, Barcelona 89/11; Paris 199/200 [calibration 100/0] exited under the stopping rule). Strict same-lane verification traverses **only legal end-to-end road-network `<connection>` through tracks** (excluding dead-end drop lanes from evaluation entirely; on Paris, the upstream 3-lane segment enters the 2-lane downstream segment via two legal through tracks 1 → 0 and 2 → 1, excluding its curb drop lane; excluding that drop lane changes **0** of 200 Paris episodes relative to the lane-pooled check including curb drop lanes). Junction internal-link sensitivity additionally inserts exact internal junction lengths (SLC +49.99 m across 4 junctions [21.05, 12.52, 8.21, 8.21 m]; Barcelona +3.00 m; Paris +6.32 m) and slow vehicles traversing those internal lanes. Holding endpoint definitions fixed, 1-s counts stay identical across all three cities (**63/63**, **177/177**, **199/199**), while 5-s sustained counts change as follows: **pooled external → pooled internal** gives SLC 61 → 61, BCN 174 → 174, Paris 199 → 194; **strict through external → strict through internal** gives SLC 60 → 59, BCN 174 → 174, Paris 199 → 194. Spearman $\rho$ reports the rank correlation between peak queue-extension tail length (external or internal-inclusive through-lane) and peak critical-link occupancy. The 79 SLC episodes positive under local entry contact ($142/200$) but negative under downstream-anchored queue extension ($63/200$) reflect definition divergence rather than independently field-verified false positives. Information availability in continuous simulations distinguishes three separate roles: (i) **issue-time prediction inputs**—10-s aggregated link/detector metrics plus assumed contemporaneous incident dispatch reports at $t_0 + 60$ s (damaged lane count and whether the blockage is still active at issue time, without future clearance duration); (ii) **online feedback measurement and availability time**—when metering is withheld ($A_i = 0$), the **simulator-confirmed vehicle-by-vehicle 1-s queue-extension label** $y_{\mathrm{obs},i}$ matures at stopping time $t_{\mathrm{avail}} = \min(t_{\mathrm{hit}}, t_0+1200)$ s and updates subsequent online calibration (withholding control in the field does not automatically provide such a continuous queue-tail sensor); and (iii) **offline counterfactual evaluation labels**—single-target replay labels $Y_i(\bar{0}), Y_i(\mathcal{H}_i,0;\pi_0), Y_i(\mathcal{H}_i,0;\pi_{>i})$ used solely for evaluation. Among SLC's 13 primary chain positives without simultaneous blocked-link slow traffic, post-issue first hits occurred 0 during blockage, 0 at clearance and 13 strictly after clearance ($+3$ to $+261$ s), with **0/13** also recording a chain hit during the initial pre-issue window $[t_0, t_0+60]$ s.

| City (ext. / phys. length; tracks; drop) | Local $\le 25$ m | Ext. pool (1-s / 5-s) | Pre-act. $\le 70$ s (1-s / 5-s) | Ext. through (1-s / 5-s) | Phys. int. pool (1-s / 5-s) | Phys. int. through (1-s / 5-s) | Chain + blk. slow | No-blk. post ($< / = / > t_c$; pre-60s) | Spearman $\rho$ | AUROC |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|
| SLC (402.1 / 452.1 m; 5 tr.; 0 drop) | 142/200 (71.0%) | 63 / 61 | 0 / 0 | 63 / 60 | 63 / 61 | 63 / 59 | 50/200 | 0/0/13 (of 13; pre60=0) | 0.9571 / 0.9553 | 0.9144 |
| BCN-1875 (151.1 / 154.1 m; 4 tr.; 0 drop) | 184/200 (92.0%) | 177 / 174 | 15 / 11 | 177 / 174 | 177 / 174 | 177 / 174 | 177/200 | 0/0/0 (of 0; pre60=0) | 0.6532 / 0.6504 | 0.7303 |
| Paris (201.9 / 208.2 m; 2 tr.; 1 drop) | 200/200 (100.0%) | 199 / 199 | 50 / 29 | 199 / 199 | 199 / 194 | 199 / 194 | 199/200 | 0/0/0 (of 0; pre60=0) | 0.4888 / 0.4899 | stopped |

### Table S7b | Complete nine-row local-contact sensing comparison ($n = 720$ baseline runs; 100 train / 60 cal / 80 test per city)

All nine city-by-target cells are read directly from the archived unified-endpoint evaluation. Tiers including known blocked-lane count represent assumed contemporaneous incident-severity dispatch rather than loop-only inference. On Barcelona entry-zone occupancy $\ge 50\%$, point estimates are 0.6937 for 6-m loops plus known blocked-lane count versus 0.6306 for full-link sensing plus known blocked-lane count (6-m loops alone 0.6486, full-link alone 0.5653), but the held-out test set contains only **6 negative events** ($74/80$ positive; similarly, Barcelona 1-s and 5-s contact have only 1 test negative each, $79/80$ positive), so we report point estimates without ranking sensor tiers on Barcelona. On Paris, the three targets are strictly separated: 1-s contact ($240/240$) and 5-s sustained contact ($239/240$; 80/80 test) are single-class in the test set, whereas entry-zone occupancy $\ge 50\%$ recorded **4/240** positives (**2/100** training, 0/60 calibration, **2/80** test) and was **unfitted** due to the pre-specified $<5$ training-positive rule rather than having a single-class test set.

| City | Physical target | All (/240) | Test pos./neg. ($n=80$) | 6-m loop only | Loop + known lanes | Full-link only | Full-link + known lanes | Fit status |
|---|---|---:|---:|---:|---:|---:|---:|---|
| SLC 0% | 1-s local entry contact $\le 25$ m | 170/240 | 58 / 22 | 0.6442 | 0.6638 | 0.7022 | 0.7163 | Evaluated |
| SLC 0% | Sustained 5-s entry contact $\le 25$ m | 111/240 | 29 / 51 | 0.7458 | 0.8107 | 0.8310 | 0.8438 | Evaluated |
| SLC 0% | Entry-25-m occupancy $\ge 50\%$ | 52/240 | 13 / 67 | 0.7669 | 0.8266 | 0.8381 | 0.8427 | Evaluated |
| BCN-1875 0% | 1-s local entry contact $\le 25$ m | 225/240 | 79 / 1 | 0.5823 | 0.6329 | 0.4684 | 0.6709 | Evaluated |
| BCN-1875 0% | Sustained 5-s entry contact $\le 25$ m | 225/240 | 79 / 1 | 0.5823 | 0.6329 | 0.4684 | 0.6709 | Evaluated |
| BCN-1875 0% | Entry-25-m occupancy $\ge 50\%$ | 217/240 | 74 / 6 | 0.6486 | 0.6937 | 0.5653 | 0.6306 | Evaluated |
| Paris 0% | 1-s local entry contact $\le 25$ m | 240/240 | 80 / 0 | — | — | — | — | Single-class test (80/0) |
| Paris 0% | Sustained 5-s entry contact $\le 25$ m | 239/240 | 80 / 0 | — | — | — | — | Single-class test (80/0) |
| Paris 0% | Entry-25-m occupancy $\ge 50\%$ | 4/240 | 2 / 78 | — | — | — | — | Unfitted (2/100 train pos.) |

### Table S8 | Salt Lake City single-event replay ($n=200$): trigger-conditional $B_A$ and direct paired contrasts

Under 0% directional soft hold with censored ACI $\{1\}$, the naive pool-average estimate ($+52.30$ veh-h/action) **overstated savings by 33.43 veh-h per action** relative to realized trigger-conditional savings ($B_A = +18.86$ veh-h/action), while corridor delay still changed by $-6.32$ veh-h/event (positive realized savings, not a net loss). By contrast, on 0% fixed hold Ref. ACI $\{1\}$, realized benefit reverses sign ($+5.31$ predicted vs $-29.54$ realized).

| Cell | Trigger | Act % | $p_A$ | $G_A$ | $C_A$ | $B_A$ | $B_{\mathrm{naive}}$ | Gap | $\Delta$Delay/event [95% CI] |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 0% Dir. soft | Always meter | 100.0% | 30.0% | +82.02 | +12.82 | +15.64 | +15.64 | +0.00 | -15.64 $[-36.63, +4.70]$ |
| 0% Dir. soft | All non-zero (no abstain) | 36.5% | 71.2% | +46.50 | +25.08 | +25.91 | +54.74 | -28.83 | -9.46 $[-24.63, +5.46]$ |
| 0% Dir. soft | Static Mondrian {1} | 24.0% | 70.8% | +59.47 | +2.62 | +41.36 | +54.36 | -13.00 | -9.93 $[-21.93, +1.42]$ |
| 0% Dir. soft | Prior-cal. prob. | 24.0% | 70.8% | +59.47 | +2.62 | +41.36 | +54.36 | -13.00 | -9.93 $[-21.93, +1.42]$ |
| 0% Dir. soft | Ref. ACI {1} | 21.5% | 74.4% | +78.17 | +2.29 | +57.59 | +57.76 | -0.17 | -12.38 $[-23.72, -2.41]$ |
| 0% Dir. soft | Cens. ACI {1} | 33.5% | 68.7% | +39.27 | +25.83 | +18.86 | +52.30 | -33.43 | -6.32 $[-20.98, +8.14]$ |
| 0% Dir. soft | Equal-rate (post-hoc) | 21.5% | 72.1% | +79.25 | +3.02 | +56.29 | +55.55 | +0.74 | -12.10 $[-23.43, -2.12]$ |
| 0% Dir. soft | Label oracle | 30.0% | 100.0% | +82.02 | — | +82.02 | +82.02 | +0.00 | -24.61 $[-43.94, -6.79]$ |
| 0% Fixed hold | Always meter | 100.0% | 30.0% | +14.01 | +20.02 | -9.81 | -9.81 | +0.00 | +9.81 $[-8.09, +27.91]$ |
| 0% Fixed hold | All non-zero (no abstain) | 36.5% | 71.2% | -24.20 | +67.60 | -36.69 | +4.22 | -40.91 | +13.39 $[+0.03, +28.13]$ |
| 0% Fixed hold | Static Mondrian {1} | 24.0% | 70.8% | -33.96 | +43.58 | -36.77 | +4.09 | -40.86 | +8.82 $[-1.31, +20.22]$ |
| 0% Fixed hold | Prior-cal. prob. | 24.0% | 70.8% | -33.96 | +43.58 | -36.77 | +4.09 | -40.86 | +8.82 $[-1.31, +20.22]$ |
| 0% Fixed hold | Ref. ACI {1} | 21.5% | 74.4% | -21.08 | +54.16 | -29.54 | +5.31 | -34.85 | +6.35 $[-2.81, +16.44]$ |
| 0% Fixed hold | Cens. ACI {1} | 33.5% | 68.7% | -42.56 | +52.96 | -45.82 | +3.35 | -49.17 | +15.35 $[+2.95, +29.06]$ |
| 0% Fixed hold | Equal-rate (post-hoc) | 21.5% | 72.1% | -23.07 | +51.21 | -30.92 | +4.52 | -35.44 | +6.65 $[-2.48, +16.75]$ |
| 0% Fixed hold | Label oracle | 30.0% | 100.0% | +14.01 | — | +14.01 | +14.01 | +0.00 | -4.20 $[-19.40, +10.64]$ |
| 20% Dir. soft | Always meter | 100.0% | 30.0% | +129.89 | -0.24 | +39.14 | +39.14 | +0.00 | -39.14 $[-60.33, -18.49]$ |
| 20% Dir. soft | All non-zero (no abstain) | 36.5% | 71.2% | +93.06 | +23.21 | +59.61 | +92.60 | -32.98 | -21.76 $[-37.26, -7.05]$ |
| 20% Dir. soft | Static Mondrian {1} | 24.0% | 70.8% | +92.35 | +28.41 | +57.13 | +92.08 | -34.95 | -13.71 $[-25.45, -3.70]$ |
| 20% Dir. soft | Prior-cal. prob. | 24.0% | 70.8% | +92.35 | +28.41 | +57.13 | +92.08 | -34.95 | -13.71 $[-25.45, -3.70]$ |
| 20% Dir. soft | Ref. ACI {1} | 21.5% | 74.4% | +102.50 | +35.96 | +67.08 | +96.73 | -29.65 | -14.42 $[-25.95, -4.52]$ |
| 20% Dir. soft | Cens. ACI {1} | 33.5% | 68.7% | +103.96 | +42.51 | +58.05 | +89.26 | -31.21 | -19.45 $[-33.90, -5.69]$ |
| 20% Dir. soft | Equal-rate (post-hoc) | 21.5% | 72.1% | +104.16 | +33.05 | +65.87 | +93.71 | -27.85 | -14.16 $[-25.70, -4.23]$ |
| 20% Dir. soft | Label oracle | 30.0% | 100.0% | +129.89 | — | +129.89 | +129.89 | +0.00 | -38.97 $[-56.86, -22.54]$ |
| 20% Fixed hold | Always meter | 100.0% | 30.0% | +66.25 | +12.80 | +10.92 | +10.92 | +0.00 | -10.92 $[-30.57, +8.27]$ |
| 20% Fixed hold | All non-zero (no abstain) | 36.5% | 71.2% | +35.98 | +20.27 | +19.80 | +43.51 | -23.72 | -7.23 $[-21.16, +6.44]$ |
| 20% Fixed hold | Static Mondrian {1} | 24.0% | 70.8% | +50.93 | +4.79 | +34.68 | +43.20 | -8.52 | -8.32 $[-18.25, +0.94]$ |
| 20% Fixed hold | Prior-cal. prob. | 24.0% | 70.8% | +50.93 | +4.79 | +34.68 | +43.20 | -8.52 | -8.32 $[-18.25, +0.94]$ |
| 20% Fixed hold | Ref. ACI {1} | 21.5% | 74.4% | +58.42 | +4.81 | +42.24 | +46.03 | -3.79 | -9.08 $[-18.88, +0.07]$ |
| 20% Fixed hold | Cens. ACI {1} | 33.5% | 68.7% | +41.06 | +25.83 | +20.09 | +41.48 | -21.38 | -6.73 $[-19.28, +5.53]$ |
| 20% Fixed hold | Equal-rate (post-hoc) | 21.5% | 72.1% | +58.92 | +5.79 | +40.86 | +44.19 | -3.33 | -8.79 $[-18.59, +0.41]$ |
| 20% Fixed hold | Label oracle | 30.0% | 100.0% | +66.25 | — | +66.25 | +66.25 | +0.00 | -19.88 $[-35.37, -4.97]$ |

**Direct paired policy contrasts on the same 200 Salt Lake City single events (veh-h/event, paired bootstrap 95% CI for the mean, two-sided Wilcoxon signed-rank $P$ excluding zero diffs; asymptotic normal approx. when $n_{\mathrm{nz}} > 50$):**

| Cell | Always − Ref. ACI {1} | Always − Cens. ACI {1} | Always − Prior-cal. | Ref. − Cens. ACI {1} |
|---|---|---|---|---|
| 0% Dir. soft | -3.25 $[-21.08, +14.23]$ ($P = 0.0040$, asymp., $n_\mathrm{nz}=157$) | -9.32 $[-24.50, +5.08]$ ($P = 6.875 \times 10^{-4}$, asymp., $n_\mathrm{nz}=133$) | -5.71 $[-22.78, +11.29]$ ($P = 0.0090$, asymp., $n_\mathrm{nz}=152$) | -6.06 $[-16.41, +2.51]$ ($P = 0.8115$, exact, $n_\mathrm{nz}=24$) |
| 0% Fixed hold | +3.46 $[-11.65, +18.39]$ ($P = 2.671 \times 10^{-8}$, asymp., $n_\mathrm{nz}=157$) | -5.54 $[-18.25, +6.61]$ ($P = 1.611 \times 10^{-8}$, asymp., $n_\mathrm{nz}=133$) | +0.98 $[-13.40, +15.44]$ ($P = 6.244 \times 10^{-8}$, asymp., $n_\mathrm{nz}=152$) | -9.00 $[-18.86, -1.23]$ ($P = 0.0839$, exact, $n_\mathrm{nz}=24$) |
| 20% Dir. soft | -24.72 $[-43.30, -7.35]$ ($P = 0.0968$, asymp., $n_\mathrm{nz}=157$) | -19.69 $[-35.80, -5.00]$ ($P = 0.0070$, asymp., $n_\mathrm{nz}=133$) | -25.43 $[-43.79, -8.21]$ ($P = 0.1793$, asymp., $n_\mathrm{nz}=152$) | +5.02 $[-4.01, +14.55]$ ($P = 0.2076$, exact, $n_\mathrm{nz}=24$) |
| 20% Fixed hold | -1.84 $[-18.87, +14.46]$ ($P = 4.754 \times 10^{-7}$, asymp., $n_\mathrm{nz}=157$) | -4.19 $[-19.56, +10.27]$ ($P = 1.525 \times 10^{-7}$, asymp., $n_\mathrm{nz}=133$) | -2.60 $[-19.53, +13.76]$ ($P = 2.233 \times 10^{-6}$, asymp., $n_\mathrm{nz}=152$) | -2.35 $[-10.58, +5.40]$ ($P = 0.4389$, exact, $n_\mathrm{nz}=24$) |

*Estimand note:* The bootstrap 95% confidence interval targets the **mean** paired difference across all 200 events (heavily sensitive to rare severe right-tail spillbacks), whereas the two-sided Wilcoxon signed-rank test evaluates rank symmetry around zero across **discordant** pairs (e.g., on 0% fixed hold Always − Ref. ACI {1}, 157/200 pairs differ: 116 positive vs 41 negative, median discordant diff $+4.01$ veh-h, giving asymptotic normal $P = 2.671 \times 10^{-8}$ even though the mean CI $[-11.65, +18.39]$ spans zero). Moreover, because each 200-event static adaptive replay forms one sequential trajectory (later thresholds depend on prior labels), these event-level intervals describe performance along **that single realized adaptive path** rather than uncertainty over drawing a fresh adaptive history (quantified in Table S14 using $n = 20$ independent histories).

### Table S9 | Complete Salt Lake City $2 \times 2$ directional soft-hold simultaneous max-$|t|$ 95% CIs ($n=200$, live deterministic recomputation)

Complete $2 \times 2$ directional soft-hold matrix (0%/20% bypass $\times$ Ref. $\{1\}$ / Always meter), yielding **2/5** (0% Ref.), **1/5** (0% Always), **3/6** (20% Ref.; bypass diverted $+0.0369$ $[-0.1771, +0.2508]$ veh-h, spanning zero), and **5/6** (20% Always) simultaneously strictly negative classes. Under 0% Fixed Hold Ref. $\{1\}$ (Table S8), downstream cross-street delay increases by $+1.0489$ $[+0.0640, +2.0337]$ veh-h ($+17.29\%$). All 44 cells across the 8 SLC families (the 22 directional rows tabulated below plus the 22 auxiliary fixed-hold rows deposited in the repository statistical archive) were recomputed live from the raw 200-event paired difference vectors using the single pre-specified deterministic rule (`exact` when $n_{\mathrm{eff}} \le 50$ without ties, `asym` otherwise; $P_{\mathrm{Holm}} \le m P_{\mathrm{raw}}$ verified on every row across $m = 5$ or $6$ classes). Effective non-zero sample sizes span **$n_{\mathrm{eff}} = 194$–$200$** on directional Always-meter rows (lowest `194` on 20% directional always-meter downstream cross-streets; `195` on auxiliary 20% fixed-hold always-meter downstream cross-streets) and **$n_{\mathrm{eff}} = 42$–$43$** on Ref. $\{1\}$ rows (where downstream cross-street differences contain ties and therefore use the asymptotic normal approximation). Simultaneous max-$|t|$ 95% CIs use a centered studentized bootstrap scaled by the original full-sample standard error ($10{,}000$ draws).

| Cell & trigger ($c_{0.95}$; neg./tot.) | Movement class | $\Delta$Delay (veh-h) | Marginal 95% CI | Simultaneous 95% CI | Method ($n_{\mathrm{eff}}$) | $P_{\mathrm{raw}}$ | $P_{\mathrm{Holm}}$ |
|---|---|---:|---|---|---|---|---:|
| 0% Dir. ref. {1} (2.28; 2/5) | Critical cross | -0.653 | $[-1.698, +0.310]$ | $[-1.831, +0.525]$ | exact (43) | $0.0283$ | $0.0770$ |
| 0% Dir. ref. {1} (2.28; 2/5) | Downstream cross | -0.415 | $[-1.243, +0.387]$ | $[-1.368, +0.537]$ | asym (42) | $0.0489$ | $0.0770$ |
| 0% Dir. ref. {1} (2.28; 2/5) | Main affected | -3.963 | $[-8.148, -0.029]$ | $[-8.694, +0.767]$ | exact (43) | $0.0257$ | $0.0770$ |
| 0% Dir. ref. {1} (2.28; 2/5) | Main opposing | -4.453 | $[-7.746, -1.470]$ | $[-8.095, -0.812]$ | exact (42) | $0.0058$ | $0.0231$ |
| 0% Dir. ref. {1} (2.28; 2/5) | Upstream cross | -2.897 | $[-5.028, -1.040]$ | $[-5.222, -0.571]$ | exact (43) | $2.831 \times 10^{-6}$ | $1.415 \times 10^{-5}$ |
| 0% Dir. always (2.21; 1/5) | Critical cross | -0.628 | $[-2.714, +1.485]$ | $[-3.048, +1.792]$ | asym (198) | $0.0334$ | $0.1002$ |
| 0% Dir. always (2.21; 1/5) | Downstream cross | -0.221 | $[-1.770, +1.321]$ | $[-2.014, +1.572]$ | asym (198) | $0.5705$ | $1.0000$ |
| 0% Dir. always (2.21; 1/5) | Main affected | -4.122 | $[-12.037, +3.966]$ | $[-13.354, +5.109]$ | asym (200) | $0.6836$ | $1.0000$ |
| 0% Dir. always (2.21; 1/5) | Main opposing | -6.327 | $[-12.049, -0.612]$ | $[-12.811, +0.157]$ | asym (199) | $0.0048$ | $0.0192$ |
| 0% Dir. always (2.21; 1/5) | Upstream cross | -4.337 | $[-7.874, -0.883]$ | $[-8.274, -0.400]$ | asym (200) | $2.138 \times 10^{-7}$ | $1.069 \times 10^{-6}$ |
| 20% Dir. ref. {1} (2.43; 3/6) | Bypass diverted | +0.037 | $[-0.153, +0.201]$ | $[-0.177, +0.251]$ | exact (43) | $2.161 \times 10^{-4}$ | $0.0011$ |
| 20% Dir. ref. {1} (2.43; 3/6) | Critical cross | -1.094 | $[-2.148, -0.144]$ | $[-2.330, +0.143]$ | exact (42) | $0.0040$ | $0.0119$ |
| 20% Dir. ref. {1} (2.43; 3/6) | Downstream cross | -0.954 | $[-1.907, -0.126]$ | $[-2.048, +0.140]$ | asym (42) | $0.0856$ | $0.1166$ |
| 20% Dir. ref. {1} (2.43; 3/6) | Main affected | -5.326 | $[-9.824, -1.294]$ | $[-10.582, -0.070]$ | exact (42) | $0.0011$ | $0.0043$ |
| 20% Dir. ref. {1} (2.43; 3/6) | Main opposing | -4.038 | $[-7.178, -1.174]$ | $[-7.807, -0.269]$ | exact (43) | $0.0583$ | $0.1166$ |
| 20% Dir. ref. {1} (2.43; 3/6) | Upstream cross | -3.047 | $[-5.047, -1.304]$ | $[-5.369, -0.726]$ | exact (43) | $4.355 \times 10^{-9}$ | $2.613 \times 10^{-8}$ |
| 20% Dir. always (2.36; 5/6) | Bypass diverted | -0.019 | $[-0.338, +0.284]$ | $[-0.396, +0.358]$ | asym (200) | $5.965 \times 10^{-7}$ | $2.983 \times 10^{-6}$ |
| 20% Dir. always (2.36; 5/6) | Critical cross | -3.406 | $[-5.665, -1.312]$ | $[-6.016, -0.795]$ | asym (198) | $0.0039$ | $0.0118$ |
| 20% Dir. always (2.36; 5/6) | Downstream cross | -2.871 | $[-4.592, -1.288]$ | $[-4.878, -0.864]$ | asym (194) | $0.2034$ | $0.2034$ |
| 20% Dir. always (2.36; 5/6) | Main affected | -14.785 | $[-22.960, -7.009]$ | $[-24.444, -5.127]$ | asym (199) | $0.0558$ | $0.1115$ |
| 20% Dir. always (2.36; 5/6) | Main opposing | -10.573 | $[-16.355, -5.081]$ | $[-17.398, -3.747]$ | asym (200) | $8.171 \times 10^{-4}$ | $0.0033$ |
| 20% Dir. always (2.36; 5/6) | Upstream cross | -7.484 | $[-10.950, -4.186]$ | $[-11.535, -3.433]$ | asym (200) | $2.860 \times 10^{-11}$ | $1.716 \times 10^{-10}$ |

### Table S10 | Static replay holdout-probing frontier on Salt Lake City (full 9-point grid, 1,000 Monte Carlo draws)

Brackets show **5th–95th percentile Monte Carlo variation** over probe draws on the fixed 200-event density-proxy catalog (distinct from continuous-shift $y_{\mathrm{chain},25}$ trajectories), not population 95% confidence intervals. All 9 evaluated probing rates ($0\%$–$100\%$, including $q = 25\%$) are tabulated. At the same nominal $q = 20\%$, unweighted probing vs HT-IPW gives negative coverage **83.3% vs 90.1%**, surge positive coverage **90.0% vs 88.5%**, and actual actuation rate **25.2% vs 17.5%** (illustrating that identical nominal probing rates do not imply identical protection budgets). At $q = 100\%$, every alert is probed (0.0% acted), so delay change relative to fixed timing is identically $0.00$ veh-h. Note that Table S8's 0%- and 20%-bypass static replays share the 0%-bypass alert mask (paired same-event comparison rather than independent retraining).

| Weighting | Probe $q$ | Alert $\{1\}$ % | Acted % | Neg. cov. % [5–95th MC] | Surge pos. cov. % | 0% Dir. $\Delta$veh-h | 20% Dir. $\Delta$veh-h |
|---|---:|---:|---:|---|---:|---:|---:|
| Unweighted ($w=1$) | 0% | 33.5% | 33.5% | 81.4% $[81.4, 81.4]$ | 90.0% | -6.32 | -19.45 |
| Unweighted ($w=1$) | 5% | 32.8% | 31.2% | 81.9% $[81.4, 82.9]$ | 90.0% | -6.64 | -18.38 |
| Unweighted ($w=1$) | 10% | 32.3% | 29.1% | 82.4% $[81.4, 83.6]$ | 90.0% | -6.67 | -17.31 |
| Unweighted ($w=1$) | 15% | 31.8% | 27.1% | 82.8% $[81.4, 84.3]$ | 90.0% | -6.58 | -16.09 |
| Unweighted ($w=1$) | 20% | 31.5% | 25.2% | 83.3% $[82.1, 85.0]$ | 90.0% | -6.38 | -15.05 |
| Unweighted ($w=1$) | 25% | 31.2% | 23.4% | 83.8% $[82.1, 86.4]$ | 90.0% | -6.14 | -13.96 |
| Unweighted ($w=1$) | 30% | 30.9% | 21.6% | 84.4% $[82.9, 86.4]$ | 90.0% | -5.95 | -12.98 |
| Unweighted ($w=1$) | 50% | 29.1% | 14.5% | 86.7% $[84.3, 89.3]$ | 90.0% | -5.00 | -8.94 |
| Unweighted ($w=1$) | 100% | 21.5% | 0.0% | 92.1% $[92.1, 92.1]$ | 90.0% | +0.00 | +0.00 |
| HT-IPW ($w=1/q$) | 0% | 33.5% | 33.5% | 81.4% $[81.4, 81.4]$ | 90.0% | -6.32 | -19.45 |
| HT-IPW ($w=1/q$) | 5% | 25.8% | 24.6% | 85.9% $[81.4, 92.2]$ | 87.9% | -6.09 | -15.09 |
| HT-IPW ($w=1/q$) | 10% | 21.9% | 19.7% | 88.8% $[81.4, 95.0]$ | 88.6% | -5.94 | -12.41 |
| HT-IPW ($w=1/q$) | 15% | 22.2% | 18.8% | 90.0% $[82.1, 95.7]$ | 88.2% | -7.41 | -13.51 |
| HT-IPW ($w=1/q$) | 20% | 21.8% | 17.5% | 90.1% $[84.3, 95.0]$ | 88.5% | -6.06 | -10.80 |
| HT-IPW ($w=1/q$) | 25% | 20.8% | 15.6% | 90.5% $[84.3, 95.0]$ | 88.9% | -6.55 | -10.16 |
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

Evaluated strictly at the independent adaptive-history unit ($n = 6$ trajectories per stratum, $t_5$ 95% CIs; 8 sequential 110-min shifts share one calibration trajectory while traffic is reinitialized across shift boundaries). This batch used capped finite-sample quantiles and local contact / occupancy thresholds during development.

| Stratum | Arm | Shift $\Delta$veh-h | $t_5$ 95% CI ($n=6$) | Shift % | Two-sided Wilc. $P$ | Unmetered mismatch | Neg. cov. (real. / IPW / base) |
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

**Direct paired developmental Barcelona contrast ($n = 6$ histories):** Cap. ACI + IPW15 minus Cap. ACI (cens.) = **$+13.11$ veh-h/shift** ($t_5$ 95% CI $[-4.60, +30.82]$, exact two-sided Wilcoxon $P = 0.1562$).

### Table S13 | Expanded microscopic state-restoration verification ($n = 9$ pre-specified forks, slots 1–2)

Tested on Eclipse SUMO 1.25.0 by comparing each same-policy candidate branch against an unbroken continuous run carrying the identical future action vector (3 strata $\times$ 3 pre-specified forks covering disruption slots 1–2 across nominal and $+15\%$ demand surge regimes, stochastic driver imperfection $\sigma = 0.4$). Both serialized state-reload modes **passed 0/9** controls (1/9 label flip each; observation-window vehicle-count integral differences up to 55.85 and 146.12 veh-h—not full-shift common-demand delays). Because serialization affects multiple internal state fields, reload divergence is not attributed exclusively to RNG. Common-prefix replay from $t = 0$ **passed 9/9** across all recorded vehicle, traffic-light timing (max next-switch diff $= 0.0$ s), controller timer ($0$ s), pooled/lane queue tails (0.0 / 0.0 m), clearance detector, observation buffer, end-of-shift max continuous green (0 s), observation-window integral (0.0), and 5,400-s common-demand delay (max difference vs archived continuous-shift outputs: **0.0 veh-h**). Scope note: on all 9 controls (slots 1–2), the fork timestamp occurs before disruption clearance, so the recovery-exit detector is inactive (0 consecutive clear seconds) at the fork; these 9 controls do not exhaustively test active mid-recovery detector handoffs, slots 3–4, or arbitrary unrecorded internal variables.

| Candidate branching method | Exact pass | Chain flips | Lane flips | Max pos. diff at fork (m) | Mean obs.-win. count diff (veh-h) | Max obs.-win. count diff (veh-h) | Extended fork fields exact | Max 5,400-s delay diff |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Serialized reload (default, prec. 2, no RNG flag) | 0/9 | 1/9 | 1/9 | $0.0050$ | 20.02 | 55.85 | — | — |
| Serialized reload (with RNG flag, prec. 8) | 0/9 | 1/9 | 1/9 | $4.999 \times 10^{-9}$ | 37.18 | 146.12 | — | — |
| Common-prefix replay from $t = 0$ (**selected**) | 9/9 | 0/9 | 0/9 | 0.0 | 0.00 | 0.00 | 9/9 | 0.0 |

### Table S14 | Pre-specified continuous-shift trial outcomes ($n = 20$ independent adaptive histories per stratum)

Total primary shift simulations: **1,680** across 7 arms (the 6 active policies tabulated below plus the fixed-timing baseline; 1,680 unique shift keys, 960 exogenous disruption slots, 6,720 policy-replicated event records). Within each 90-min (5,400-s) shift, 4 **non-overlapping** blockages (60–480 s duration; affected lanes capped to $0.001\,\mathrm{m\,s^{-1}}$ and restored at $t_0+\Delta$; independent $\pm 30$ s jitter around nominal 900-s onsets, giving 840–960 s inter-onset intervals and $\ge 360$ s separation between blockages) have **overlapping 1,200-s outcome observation windows** (240–360 s overlap from onset, or 180–300 s for the 19-min / 1,140-s post-issue window $(t_0+60, t_0+1200]$ s) with residual queue carryover across blockages. Active metering ends upon 15-s confirmed recovery (~10-s lagged buffer, 30-s min active lock, 20-s trailing mean speed $\ge 0.50 v_{\mathrm{ff}}$ and storage-ratio density $\rho \le 0.25$ plus instantaneous lagged halted $\le 2$) or the safety timeout at $t_0 + 660$ s from incident onset, then enters a post-recovery hold (60 s SLC, 28 s BCN; 24 s configured on Paris) before full return to nominal timing. Across the 4 sequential shifts of a history (shifts 1–4), calibration state persists while traffic is reinitialized, with demand factors shifting from nominal $[0.85, 1.15]$ (shifts 1–2) to $+15\%$ surge $[1.00, 1.30]$ (shifts 3–4); dynamic scheduled departures are generated through $5{,}340$ s (60 s before shift end). Bypass diversion windows differ explicitly across stages: the classical static same-clock suite applies diversion during $[t_0+70\text{ s},\; t_{\mathrm{clear}}+180\text{ s}]$, whereas Stage-1 SLC 20% calibration and Stage-2 continuous shifts apply diversion strictly to scheduled affected-arterial departures during $[t_0+30\text{ s},\; t_{\mathrm{clear}}+120\text{ s}]$. Pedestrians, public transit, and unmodeled corridor rerouting lie outside the directional delay ledger. Probing ($q = 0.20$) applies specifically to singleton $\{1\}$ alerts (not every fifth incident or vehicle). In Barcelona 0% shifts, safety-cap timeout exits ($t_0 + 660$ s) by actual-actuation denominator occurred in **98/320** (Always meter & Ex-ante), **83/207** (Censored adaptive & Prior-cal.), and **64/164** (Probe-weighted aug. & cap.). Salt Lake City 0%-bypass and 20%-bypass histories draw separate random seeds, so cross-bypass rows compare independent strata rather than paired seeds. *(Continuous-shift configuration differs from static single-event replays in Tables S4, S5, S8, S10: 4 non-overlapping blockages per 90-min shift with carryover, connected queue-extension endpoint $y_{\mathrm{chain},25}$, and 4-shift cross-shift calibration persistence.)* On SLC 0% single-event 360-s benchmarks (Fig. 4b context), note that directional 20-seed incident-aware pressure arms give $+49.53\%$ ($[+5.92, +109.66]\%$, Varaiya) and $-5.30\%$ ($[-36.90, +39.75]\%$, Grégoire), and frozen symmetric soft hold averages $+13.95\%$ ($n = 30$; paired 20-seed $+19.06\%$) versus calibrated directional soft hold $-23.9\%$ ($-45.88$ veh-h, $n = 20$). Safety totals: 0 teleports, 0 summed colliding-vehicle steps, 0 safety violations.

| Stratum (cal $n_0$) | Arm | Alert / Act % (probed) | Empty % | Shift $\Delta$veh-h [$t_{19}$ 95% CI] | Shift % [$t_{19}$ 95% CI] | Two-sided Wilc. $P$ | Wins (/20) |
|---|---|---|---:|---|---|---:|---:|
| SLC 0% (59) | Always meter | 58.8 / 100.0 (0) | 0.0% | -233.77 $[-436.49, -31.04]$ | -22.70% $[-42.38, -3.01]$ | $0.0266$ | 14/20 |
| SLC 0% (59) | Ex-ante net ben. | 59.1 / 97.8 (0) | 0.0% | -225.09 $[-426.57, -23.59]$ | -21.86% $[-41.42, -2.29]$ | $0.0296$ | 14/20 |
| SLC 0% (59) | Prior-cal. prob. | 59.1 / 59.1 (0) | 0.0% | -203.08 $[-364.28, -41.88]$ | -19.72% $[-35.37, -4.07]$ | $0.0215$ | 15/20 |
| SLC 0% (59) | Aug. ACI (cens.) | 59.1 / 59.1 (0) | 0.0% | -203.08 $[-364.28, -41.88]$ | -19.72% $[-35.37, -4.07]$ | $0.0215$ | 15/20 |
| SLC 0% (59) | Aug. ACI + IPW20 | 54.4 / 44.1 (33) | 0.0% | -154.56 $[-272.12, -37.01]$ | -15.01% $[-26.42, -3.59]$ | $0.0083$ | 15/20 |
| SLC 0% (59) | Cap. ACI + IPW20 | 57.8 / 47.5 (33) | 0.0% | -156.07 $[-272.71, -39.42]$ | -15.15% $[-26.48, -3.83]$ | $0.0064$ | 15/20 |
| SLC 20% (59) | Always meter | 54.7 / 100.0 (0) | 0.0% | -119.36 $[-315.33, +76.61]$ | -13.30% $[-35.13, +8.54]$ | $0.1769$ | 14/20 |
| SLC 20% (59) | Ex-ante net ben. | 55.6 / 53.1 (0) | 0.0% | +61.50 $[-118.85, +241.84]$ | +6.85% $[-13.24, +26.95]$ | $0.7012$ | 11/20 |
| SLC 20% (59) | Prior-cal. prob. | 55.9 / 55.9 (0) | 0.0% | +78.66 $[-93.88, +251.20]$ | +8.76% $[-10.46, +27.99]$ | $0.5459$ | 11/20 |
| SLC 20% (59) | Aug. ACI (cens.) | 55.9 / 55.9 (0) | 0.0% | +78.66 $[-93.88, +251.20]$ | +8.76% $[-10.46, +27.99]$ | $0.5459$ | 11/20 |
| SLC 20% (59) | Aug. ACI + IPW20 | 48.8 / 40.6 (26) | 0.0% | +24.17 $[-115.39, +163.72]$ | +2.69% $[-12.86, +18.24]$ | $0.8695$ | 11/20 |
| SLC 20% (59) | Cap. ACI + IPW20 | 52.8 / 43.8 (29) | 0.0% | +13.86 $[-123.76, +151.49]$ | +1.54% $[-13.79, +16.88]$ | $1.0000$ | 10/20 |
| BCN 0% (11) | Always meter | 65.6 / 100.0 (0) | 0.0% | -93.16 $[-106.71, -79.60]$ | -14.52% $[-16.63, -12.40]$ | $2.000 \times 10^{-6}$ | 20/20 |
| BCN 0% (11) | Ex-ante net ben. | 65.6 / 100.0 (0) | 0.0% | -93.16 $[-106.71, -79.60]$ | -14.52% $[-16.63, -12.40]$ | $2.000 \times 10^{-6}$ | 20/20 |
| BCN 0% (11) | Prior-cal. prob. | 64.7 / 64.7 (0) | 0.0% | -56.35 $[-73.29, -39.41]$ | -8.78% $[-11.42, -6.14]$ | $2.700 \times 10^{-5}$ | 18/20 |
| BCN 0% (11) | Aug. ACI (cens.) | 64.7 / 64.7 (0) | 0.0% | -56.35 $[-73.29, -39.41]$ | -8.78% $[-11.42, -6.14]$ | $2.700 \times 10^{-5}$ | 18/20 |
| BCN 0% (11) | Aug. ACI + IPW20 | 65.0 / 51.2 (44) | 0.0% | -42.40 $[-57.42, -27.38]$ | -6.61% $[-8.95, -4.27]$ | $2.100 \times 10^{-4}$ | 19/20 |
| BCN 0% (11) | Cap. ACI + IPW20 | 65.0 / 51.2 (44) | 0.0% | -42.40 $[-57.42, -27.38]$ | -6.61% $[-8.95, -4.27]$ | $2.100 \times 10^{-4}$ | 19/20 |

**Direct paired full-policy contrasts ($n = 20$ histories, veh-h/shift, $t_{19}$ 95% CI, two-sided Wilcoxon $P$):**

| Stratum | Aug. IPW20 − Cens. | Aug. − Cap. IPW20 | Always − Ex-ante | Aug. IPW20 − Always | Always − Prior-cal. |
|---|---|---|---|---|---|
| SLC 0% | +48.52 $[-58.85, +155.88]$ ($P=0.1297$) | +1.50 $[-0.67, +3.67]$ ($P=0.5000$) | -8.68 $[-34.62, +17.26]$ ($P=0.9375$) | +79.20 $[-70.57, +228.97]$ ($P=0.1054$) | -30.69 $[-128.68, +67.31]$ ($P=0.5459$) |
| SLC 20% | -54.49 $[-175.41, +66.42]$ ($P=0.5771$) | +10.30 $[-14.41, +35.02]$ ($P=1.0000$) | -180.86 $[-313.58, -48.14]$ ($P=0.0042$) | +143.53 $[-26.87, +313.93]$ ($P=0.0400$) | -198.02 $[-325.39, -70.65]$ ($P=0.0010$) |
| BCN 0% | +13.96 $[+6.42, +21.49]$ ($P=7.900 \times 10^{-4}$) | +0.00 $[+0.00, +0.00]$ ($P=\text{—}$) | +0.00 $[+0.00, +0.00]$ ($P=\text{—}$) | +50.76 $[+42.72, +58.81]$ ($P=2.000 \times 10^{-6}$) | -36.80 $[-48.56, -25.04]$ ($P=2.000 \times 10^{-6}$) |

### Table S15 | Strictly homogeneous all-event three-world coverage via exact common-prefix replay ($n = 2,880$ arm-events)

Every event across all three adaptive arms and all three strata ($3 \times 3 \times 320 = 2,880$ arm-events, **0 missing labels, 0 hybrid mixing**) is evaluated against three pure counterfactual targets via common-prefix replay from $t = 0$ (1,922 explicit fixed-$\pi_0$ replays and 1,466 explicit continuation-$\pi_{>i}$ replays; 0 collisions, 0 teleports, 0 safety violations). Across all three single-target worlds, Salt Lake City augmented probe-weighted negative coverage spans **67.0%–73.0%** (68.2% / 67.1% / 67.0% at 0% bypass; 73.0% / 71.4% / 72.8% at 20% bypass; fixed-$\pi_0$ alone: 67.1%–71.4%). Standard augmentation **slightly improves** fixed-$\pi_0$ negative coverage over capping ($66.0\% \to 67.1\%$ at 0% bypass; $69.3\% \to 71.4\%$ at 20% bypass), yet coverage remains well below 90% under carryover. Under augmented probe weighting, all-event continuation-vs-fixed label interference is **21/320** (SLC 0%), **15/320** (SLC 20%), and **1/320** (Barcelona), whereas disagreement on **actually probed events** against fixed-holdout $\pi_0$ is only **1/33** (SLC 0%), **0/26** (SLC 20%), and **0/44** (Barcelona)—demonstrating that withholding protection on Barcelona can yield zero observed binary label flips across all 44 probes while still imposing $+13.96$ veh-h/shift in cross-window and cross-approach delay (Tables S16–S17; the final diagnostic column `Reload != pi_0` is defined in Supplementary Note 7).

| Stratum | Arm | $\bar{0}$ neg. / pos. ($n_0$) | $\pi_0$ neg. / pos. ($n_0$) | $\pi_{>i}$ neg. / pos. ($n_0$) | $\pi_0 \ne \bar{0}$ | $\pi_{>i} \ne \pi_0$ | Non-alert $\ne \pi_0$ | Probed $\ne \pi_0$ | Reload $\ne \pi_0$ |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| SLC 0% | Aug. ACI (cens.) | 66.2% / 88.2% (151) | 66.0% / 88.0% (153) | 66.7% / 95.7% (180) | 38/320 | 27/320 | 19/131 | 0/0 | — |
| SLC 0% | Aug. ACI + IPW20 | 68.2% / 88.2% (151) | 67.1% / 87.9% (155) | 67.0% / 93.1% (176) | 30/320 | 21/320 | 14/146 | 1/33 | 14/174 |
| SLC 0% | Cap. ACI + IPW20 | 67.5% / 88.2% (151) | 66.0% / 87.8% (156) | 66.1% / 93.0% (177) | 31/320 | 21/320 | 14/135 | 1/33 | 15/185 |
| SLC 20% | Aug. ACI (cens.) | 66.4% / 85.7% (152) | 64.9% / 85.5% (154) | 68.7% / 95.0% (179) | 30/320 | 25/320 | 23/141 | 0/0 | — |
| SLC 20% | Aug. ACI + IPW20 | 73.0% / 85.1% (152) | 71.4% / 84.9% (154) | 72.8% / 90.7% (169) | 24/320 | 15/320 | 13/164 | 0/26 | 10/156 |
| SLC 20% | Cap. ACI + IPW20 | 70.4% / 85.1% (152) | 69.3% / 85.0% (153) | 71.0% / 90.7% (169) | 25/320 | 16/320 | 14/151 | 0/29 | 10/169 |
| BCN 0% | Aug. ACI (cens.) | 100.0% / 93.4% (3) | 100.0% / 93.7% (5) | 100.0% / 93.6% (6) | 2/320 | 1/320 | 1/113 | 0/0 | — |
| BCN 0% | Aug. ACI + IPW20 | 100.0% / 92.7% (3) | 100.0% / 93.0% (4) | 100.0% / 93.0% (5) | 1/320 | 1/320 | 1/112 | 0/44 | 0/208 |
| BCN 0% | Cap. ACI + IPW20 | 100.0% / 92.7% (3) | 100.0% / 93.0% (4) | 100.0% / 93.0% (5) | 1/320 | 1/320 | 1/112 | 0/44 | 0/208 |

**Same-world paired negative-coverage contrasts from exact reduced rational per-history ratios (pooled pp difference, valid paired histories $n_{\mathrm{valid}}/20$, equal-weighted trajectory mean $[t\text{-CI}]$, exact mid-rank sign-flip enumeration $P_{\mathrm{enum}}$ under paired-difference sign symmetry alongside Wilcoxon $P_{\mathrm{W}}$, $n_{\mathrm{nz}}$, and ties):** Because different adaptive policies alter prior actions and therefore which events qualify as negative (e.g., SLC 0% fixed-$\pi_0$ has $n_0 = 153$ censored vs $155$ probing; Barcelona $5$ vs $4$), these contrasts compare **two full policies evaluated under the same counterfactual target definition** rather than identical fixed negative event sets. Exact reduced rational per-history values ($\le 16$ events/history, uniquely identified as reduced fractions via Farey(16) separation without claiming unique unreduced numerator/denominator pairs from rounded rates alone) unify SLC 20% fixed-$\pi_0$ to $+5.60$ $[+0.19, +11.02]$ pp ($+5.6$ $[+0.2, +11.0]$ pp at 1 decimal; event-pooled $+6.49$ pp; $P_{\mathrm{enum}} = P_{\mathrm{W}} = 0.0469$, 7 untied non-zero differences $6+/1-$). On SLC 20% external baseline, 5 positive non-zero differences with ties yield normal-approximation $P_{\mathrm{W}} = 0.0422$ versus exact sign-flip $P_{\mathrm{enum}} = 2/2^5 = 0.0625$ (crossing 0.05). On Barcelona, negative events occur in only $n_{\mathrm{valid}} = 2/20$ (external) or $3/20$ (fixed-$\pi_0$ / continuation) paired histories, so 100% coverage does not establish superiority over Salt Lake City.

| Stratum | World | Valid hist. | Aug. IPW20 − Aug. Censored (pp; traj. $t$-CI; $P_{\mathrm{enum}}$ / $P_{\mathrm{W}}$) | Aug. IPW20 − Cap. IPW20 (pp; traj. $t$-CI; $P_{\mathrm{enum}}$ / $P_{\mathrm{W}}$) |
|---|---|---:|---|---|
| SLC 0% | External $Y_i(\bar{0})$ | 20/20 | +1.99 pp (+3.02 $[-2.45, +8.49]$; $P_{\mathrm{enum}}=0.3750$, $n_{\mathrm{nz}}=4$) | +0.66 pp (+1.25 $[-1.37, +3.87]$; $P_{\mathrm{enum}}=1.0000$, $n_{\mathrm{nz}}=1$) |
| SLC 0% | Fixed $Y_i(\mathcal{H}_i,0;\pi_0)$ | 20/20 | +1.08 pp (+2.33 $[-4.50, +9.15]$; $P_{\mathrm{enum}}=0.7695$, $n_{\mathrm{nz}}=10$) | +1.07 pp (+1.44 $[-0.80, +3.69]$; $P_{\mathrm{enum}}=0.5000$, $n_{\mathrm{nz}}=2$) |
| SLC 0% | Continuation $Y_i(\mathcal{H}_i,0;\pi_{>i})$ | 20/20 | +0.38 pp (+1.13 $[-4.89, +7.15]$; $P_{\mathrm{enum}}=0.9697$, $n_{\mathrm{nz}}=12$) | +0.94 pp (+1.20 $[-0.67, +3.06]$; $P_{\mathrm{enum}}=0.5000$, $n_{\mathrm{nz}}=2$) |
| SLC 20% | External $Y_i(\bar{0})$ | 20/20 | +6.58 pp (+5.70 $[+0.83, +10.56]$; $P_{\mathrm{enum}}=0.0625$ / $P_{\mathrm{W}}=0.0422$, $n_{\mathrm{nz}}=5$, ties=1) | +2.63 pp (+2.47 $[-0.79, +5.73]$; $P_{\mathrm{enum}}=0.2500$, $n_{\mathrm{nz}}=3$) |
| SLC 20% | Fixed $Y_i(\mathcal{H}_i,0;\pi_0)$ | 20/20 | +6.49 pp (+5.60 $[+0.19, +11.02]$; $P_{\mathrm{enum}}=0.0469$, $n_{\mathrm{nz}}=7$) | +2.15 pp (+2.42 $[-0.90, +5.73]$; $P_{\mathrm{enum}}=0.2500$, $n_{\mathrm{nz}}=3$) |
| SLC 20% | Continuation $Y_i(\mathcal{H}_i,0;\pi_{>i})$ | 20/20 | +4.07 pp (+2.97 $[-2.06, +8.00]$; $P_{\mathrm{enum}}=0.2324$, $n_{\mathrm{nz}}=10$) | +1.78 pp (+2.26 $[-0.99, +5.50]$; $P_{\mathrm{enum}}=0.2500$, $n_{\mathrm{nz}}=3$) |
| BCN 0% | External $Y_i(\bar{0})$ | 2/20 | +0.00 pp (0 non-zero; $n=2/20$) | +0.00 pp (0 non-zero; $n=2/20$) |
| BCN 0% | Fixed $Y_i(\mathcal{H}_i,0;\pi_0)$ | 3/20 | +0.00 pp (0 non-zero; $n=3/20$) | +0.00 pp (0 non-zero; $n=3/20$) |
| BCN 0% | Continuation $Y_i(\mathcal{H}_i,0;\pi_{>i})$ | 3/20 | +0.00 pp (0 non-zero; $n=3/20$) | +0.00 pp (0 non-zero; $n=3/20$) |

**Table S15b | Order-dependent negative-coverage step-down separating state-restore differences from target unification (exact integer fractions):**

Step 1 holds the alert-only hybrid target fixed and replaces unseeded serialized state restoration with common-prefix replay from $t = 0$ (isolating state-restore difference first). Step 2 replaces non-alert realized labels with fixed-$\pi_0$ labels so all 320 events share one homogeneous counterfactual target. Because this decomposition is order-dependent, both steps are reported explicitly. Positive-coverage shifts from $\pi_0$ to $\pi_{>i}$ reflect changes in which events qualify as positive under subsequent metering rather than predictor improvement.

| Stratum | Arm | Unseeded serialized hybrid | Common-prefix hybrid | Single-target fixed $\pi_0$ | Step 1: state-restore (pp) | Step 2: unify target (pp) | Total shift (pp) |
|---|---|---:|---:|---:|---:|---:|---:|
| SLC 0% | Aug. ACI + IPW20 | 118/165 (71.52%) | 118/169 (69.82%) | 104/155 (67.10%) | -1.69 | -2.73 | -4.42 |
| SLC 0% | Cap. ACI + IPW20 | 117/167 (70.06%) | 117/170 (68.82%) | 103/156 (66.03%) | -1.24 | -2.80 | -4.03 |
| SLC 0% | Aug. ACI (cens.) | — | 120/172 (69.77%) | 101/153 (66.01%) | — | — | — |
| SLC 20% | Aug. ACI + IPW20 | 123/161 (76.40%) | 123/167 (73.65%) | 110/154 (71.43%) | -2.74 | -2.22 | -4.97 |
| SLC 20% | Cap. ACI + IPW20 | 120/161 (74.53%) | 120/167 (71.86%) | 106/153 (69.28%) | -2.68 | -2.58 | -5.25 |
| SLC 20% | Aug. ACI (cens.) | — | 123/177 (69.49%) | 100/154 (64.94%) | — | — | — |

### Table S16 | Common-definition cumulative excess-delay decomposition $J(h)$ ($480/480$ pair-shifts; $n = 20$ histories)

Every full-shift and interval term below uses the **identical per-vehicle positive-part excess travel-time definition** $J(h; a)$ partitioned by **scheduled departure (attempted entry) time** $t_{\mathrm{dep}, i}$ (including unentered vehicles, with unfinished trips truncated at $H = 5,400$ s) and evaluated via **successive differences of cumulative delay** at cutoffs $t_1 = t_{\mathrm{issue},p}$, $t_2 = \min(5399, t_{0,p}+1200)$ and $H = 5400$ s across all 480 pair-shifts (independent unit: $n = 20$ adaptive histories; 0 colliding-vehicle steps, 0 teleports, 0 safety violations). Note that the action allocation (Table S16a), windowed single-probe time split (Table S16b/S16d, summing to $+11.37$ before multi-probe $+3.08$ and forward other $-0.49$), and four-approach split (Table S17b, summing to $+13.96$) are **three complementary views** of the same $+13.96$ veh-h/shift total rather than additive components. Across the 303/480 pair-shifts sharing identical realized action vectors, $\max|D_{\mathrm{IPW}} - D_{\mathrm{cens}}| = 0.0$ veh-h; numerical residuals satisfy $\max|\Delta J_{\mathrm{pre}}| = 0.0$, telescoping $\le 4.6 \times 10^{-13}$ veh-h and approach-class sum $\le 9.1 \times 10^{-13}$ veh-h. **Interpretation boundary:** Realized action-vector contrasts compare two given sequences partitioned into probe overrides ($P$) and other differing slots ($E$; on Barcelona, non-zero $\phi_E$ arises in only **2/20** histories across 3 slots total; augmented and capped arms share identical actions and are not independent replications). As an **exploratory post-hoc paired readout** on pre-specified Barcelona histories (Proposition 28; comparing cumulative delay over unequal windows $t_2 - t_1 \le 1,140$ s vs $5,400 - t_2$, not per-minute intensity), post-window minus in-window single-probe delay is **$+8.35$ veh-h/shift** ($[+2.87, +13.83]$, $P = 9.651 \times 10^{-4}$). **Trips scheduled to start after the observation window** ($t_{\mathrm{dep},i} > t_2$, including unentered vehicles) bear **$+7.00$** veh-h/shift, equal to **61.6%** of single-probe full-shift $+11.37$ and **71.0%** of single-probe post-window $+9.86$. Across the 60 half-minute bins during 60–90 min on Barcelona, positive-differential bin counts are critical cross 60/60 (mean $+3.13$ veh), upstream arterial 40/60 ($+1.98$), upstream cross 55/60 ($+1.41$), critical approach 20/60 ($+0.58$), **system-wide** unentered waiting 60/60 ($+4.18$), and **system-wide** running vehicles 60/60 ($+13.39$). Note that these spatial queue differentials compare the complete policies (Aug. ACI + IPW20 minus Aug. ACI censored) rather than single-probe perturbations alone, and post-window increments reflect residual queue carryover **plus** interactions with subsequent blockages spaced nominally 900 s apart and signal cycles rather than one isolated release wave.

**Table S16a | Symmetric two-factor Shapley allocation ($\phi_P + \phi_E = \Delta$, $H = 5,400$ s, veh-h/shift):**

| Stratum & contrast ($P, E$; id./80) | Total $\Delta J(H)$ [$t_{19}$ CI] | Signed $\Delta J_{\mathrm{sig}}$ (clamp diff) | Shapley probe $\phi_P$ [$t_{19}$ CI] | Shapley other $\phi_E$ [$t_{19}$ CI] | Inter. $I_{PE}$ [$t_{19}$ CI] |
|---|---|---|---|---|---|
| BCN 0% Aug. IPW20 − Cens. (44, 3; 50/80) | +13.96 $[+6.42, +21.49]$ ($P=7.896 \times 10^{-4}$, $n_{\mathrm{nz}}=19$) | +13.96 (-0.00009) | +14.49 $[+7.46, +21.51]$ ($P=4.196 \times 10^{-4}$, $n_{\mathrm{nz}}=19$) | -0.53 $[-1.59, +0.53]$ ($P=0.5000$, $n_{\mathrm{nz}}=2$) | +0.08 $[-0.09, +0.24]$ ($P=1.0000$, $n_{\mathrm{nz}}=2$) |
| BCN 0% Cap. IPW20 − Cens. (44, 3; 50/80) | +13.96 $[+6.42, +21.49]$ ($P=7.896 \times 10^{-4}$, $n_{\mathrm{nz}}=19$) | +13.96 (-0.00009) | +14.49 $[+7.46, +21.51]$ ($P=4.196 \times 10^{-4}$, $n_{\mathrm{nz}}=19$) | -0.53 $[-1.59, +0.53]$ ($P=0.5000$, $n_{\mathrm{nz}}=2$) | +0.08 $[-0.09, +0.24]$ ($P=1.0000$, $n_{\mathrm{nz}}=2$) |
| SLC 0% Aug. IPW20 − Cens. (33, 17; 50/80) | +48.52 $[-58.85, +155.88]$ ($P=0.1297$, $n_{\mathrm{nz}}=16$) | +48.52 (-0.00007) | +47.31 $[-60.17, +154.79]$ ($P=0.2524$, $n_{\mathrm{nz}}=15$) | +1.20 $[-0.58, +2.99]$ ($P=0.3750$, $n_{\mathrm{nz}}=4$) | -0.01 $[-0.06, +0.03]$ ($P=1.0000$, $n_{\mathrm{nz}}=2$) |
| SLC 0% Cap. IPW20 − Cens. (33, 6; 52/80) | +47.01 $[-60.50, +154.52]$ ($P=0.2979$, $n_{\mathrm{nz}}=16$) | +47.01 (-0.00006) | +47.31 $[-60.17, +154.79]$ ($P=0.2524$, $n_{\mathrm{nz}}=15$) | -0.30 $[-0.87, +0.27]$ ($P=0.3750$, $n_{\mathrm{nz}}=4$) | -0.01 $[-0.06, +0.03]$ ($P=1.0000$, $n_{\mathrm{nz}}=2$) |
| SLC 20% Aug. IPW20 − Cens. (26, 23; 50/80) | -54.49 $[-175.41, +66.42]$ ($P=0.5771$, $n_{\mathrm{nz}}=11$) | -54.49 (+0.00004) | -27.13 $[-81.14, +26.89]$ ($P=0.3223$, $n_{\mathrm{nz}}=10$) | -27.37 $[-105.56, +50.83]$ ($P=1.0000$, $n_{\mathrm{nz}}=5$) | -0.65 $[-2.00, +0.71]$ ($P=0.7500$, $n_{\mathrm{nz}}=3$) |
| SLC 20% Cap. IPW20 − Cens. (29, 10; 51/80) | -64.80 $[-180.58, +50.98]$ ($P=0.2402$, $n_{\mathrm{nz}}=11$) | -64.80 (+0.00007) | -26.18 $[-94.84, +42.47]$ ($P=0.6250$, $n_{\mathrm{nz}}=10$) | -38.62 $[-99.13, +21.90]$ ($P=0.0625$, $n_{\mathrm{nz}}=5$) | +1.98 $[-26.57, +30.54]$ ($P=0.7500$, $n_{\mathrm{nz}}=3$) |

**Table S16b | Single-probe successive differences of cumulative delay $\Delta J(h)$ vs signed, clamping and count-integral comparison (veh-h/shift):**

| Stratum & contrast | Pre $[0, t_1]$ | In-win. $\Delta J_{\mathrm{in}}$ [$t_{19}$ CI] | Post-win. $\Delta J_{\mathrm{post}}$ [$t_{19}$ CI] | 5400-bound in / post | Signed in / post (clamp in / post) | Count-int. in-win. |
|---|---:|---|---|---|---:|---:|
| BCN 0% Aug. IPW20 − Cens. | 0.0 | +1.51 $[+0.77, +2.25]$ | +9.86 $[+4.02, +15.70]$ | +1.51 / +9.86 | +1.51 / +9.86 (-0.00005 / -0.00004) | +1.51 |
| SLC 0% Aug. IPW20 − Cens. | 0.0 | +2.70 $[-1.19, +6.59]$ | +29.69 $[-73.39, +132.76]$ | +2.70 / +29.69 | +2.70 / +29.69 (-0.00002 / -0.00001) | +2.70 |
| SLC 20% Aug. IPW20 − Cens. | 0.0 | -1.23 $[-3.46, +1.01]$ | -19.76 $[-71.06, +31.55]$ | -1.23 / -19.76 | -1.23 / -19.76 (+0.00001 / +0.00003) | -1.23 |

**Table S16c | Time-resolved multi-probe interaction $M(h)$ (split at $\max_{p \in P} t_{2,p}$), forward $\mathrm{other}\mid\mathrm{probe}$, and departure-cohort split (Aug. IPW20 − Cens., veh-h/shift):**

| Stratum | Multi $M(H)$ total [$t_{19}$ CI] | $M$ up to $\le \max t_2$ | $M$ after $> \max t_2$ | Fwd. $\mathrm{other}\mid\mathrm{probe}$ | Single-probe cohorts: $\mathrm{dep} < t_1$ / $[t_1, t_2]$ / $> t_2$ |
|---|---|---|---|---|---|
| BCN 0% | +3.08 $[+0.33, +5.83]$ ($P=0.0425$) | +0.02 $[-0.33, +0.37]$ ($P=0.9097$) | +3.06 $[+0.50, +5.62]$ ($P=0.0210$) | -0.49 $[-1.47, +0.49]$ ($P=0.5000$) | +0.51 / +3.86 / +7.00 |
| SLC 0% | +14.93 $[-35.86, +65.72]$ ($P=0.4375$) | -1.34 $[-8.61, +5.92]$ ($P=0.5625$) | +16.27 $[-30.42, +62.96]$ ($P=0.5625$) | +1.20 $[-0.59, +2.99]$ ($P=0.3750$) | +0.20 / +9.80 / +22.39 |
| SLC 20% | -5.82 $[-18.00, +6.36]$ ($P=1.0000$) | -1.05 $[-3.25, +1.15]$ ($P=1.0000$) | -4.77 $[-14.75, +5.21]$ ($P=1.0000$) | -27.69 $[-105.87, +50.49]$ ($P=0.4375$) | -1.58 / -11.56 / -7.85 |

**Table S16d | Single-probe time $\times$ approach cross-decomposition (in-window $(t_1, t_2]$ vs post-window $(t_2, 5400]$, Aug. IPW20 − Cens., $n = 20$, marginal $t_{19}$ 95% CIs, veh-h/shift):**

| Stratum | Movement class | In-window $(t_1, t_2]$ [$t_{19}$ CI] | In-win. $P_{\mathrm{W}}$ | Post-window $(t_2, 5400]$ [$t_{19}$ CI] | Post-win. $P_{\mathrm{W}}$ | Full single-probe sum |
|---|---|---|---:|---|---:|---:|
| BCN 0% | Main affected | +0.006 $[-0.202, +0.214]$ | $0.8906$ | +5.111 $[+2.021, +8.201]$ | $0.0020$ | +5.117 |
| BCN 0% | Critical cross | +1.304 $[+0.698, +1.910]$ | $7.248 \times 10^{-5}$ | +2.744 $[+0.991, +4.497]$ | $0.0046$ | +4.048 |
| BCN 0% | Upstream cross | +0.200 $[-0.338, +0.738]$ | $0.3321$ | +2.003 $[-1.834, +5.840]$ | $0.0874$ | +2.203 |
| BCN 0% | Downstream cross | +0.000 $[-0.001, +0.002]$ | $0.6009$ | +0.001 $[-0.002, +0.004]$ | $0.8596$ | +0.001 |
| SLC 0% | Main affected | +0.427 $[-0.889, +1.742]$ | $0.7615$ | +14.020 $[-24.225, +52.266]$ | $0.3894$ | +14.447 |
| SLC 0% | Main opposing | +1.428 $[-0.083, +2.939]$ | $0.0833$ | +4.846 $[-23.292, +32.983]$ | $0.5416$ | +6.273 |
| SLC 0% | Critical cross | +0.120 $[-0.453, +0.693]$ | $0.1205$ | +2.674 $[-7.102, +12.450]$ | $0.2676$ | +2.794 |
| SLC 0% | Upstream cross | +0.782 $[+0.012, +1.552]$ | $0.0479$ | +5.915 $[-13.534, +25.364]$ | $0.4543$ | +6.697 |
| SLC 0% | Downstream cross | -0.053 $[-0.369, +0.262]$ | $0.7764$ | +2.230 $[-6.957, +11.417]$ | $0.6257$ | +2.177 |
| SLC 20% | Main affected | -0.575 $[-1.451, +0.301]$ | $0.1934$ | -8.296 $[-27.465, +10.873]$ | $0.6406$ | -8.871 |
| SLC 20% | Main opposing | -0.222 $[-0.808, +0.364]$ | $1.0000$ | -2.984 $[-16.320, +10.351]$ | $0.4609$ | -3.206 |
| SLC 20% | Critical cross | -0.199 $[-0.556, +0.157]$ | $0.6250$ | -2.561 $[-7.617, +2.495]$ | $0.5469$ | -2.760 |
| SLC 20% | Upstream cross | +0.076 $[-0.233, +0.385]$ | $0.2754$ | -2.243 $[-10.634, +6.148]$ | $0.4316$ | -2.167 |
| SLC 20% | Downstream cross | -0.192 $[-0.473, +0.088]$ | $0.2500$ | -2.692 $[-7.399, +2.015]$ | $0.7422$ | -2.884 |
| SLC 20% | Bypass diverted | -0.115 $[-0.209, -0.021]$ | $0.0020$ | -0.983 $[-2.534, +0.567]$ | $0.1484$ | -1.098 |

**Table S16e | Exploratory 20-history paired time $\times$ approach interaction and terminal-slot (slot 4) vs non-terminal-slot (slots 1–3) split (Aug. IPW20 − Cens., veh-h/shift):**

Computed directly from all 60 archived per-history shift records (maximum numerical difference versus Table S16d $\le 5 \times 10^{-7}$ veh-h). Because the interaction contrast $I = (\text{Post}-\text{In})_{\mathrm{main}} - (\text{Post}-\text{In})_{\mathrm{crit}}$ was formed after inspecting the four-cell means in Table S16d, all $P$-values below are explicitly labeled **exploratory**; applying post-hoc Holm adjustment either across the three strata or across the five Barcelona approach contrasts gives Barcelona $I$ $t_{19}$ $P_{\mathrm{Holm}} = 0.0471$ and exact Wilcoxon $P_{\mathrm{Holm}} = 0.0690$. Separating **accrual window** from **departure cohort** on Barcelona, of the $+9.86$ veh-h/shift accrued after $t_2$ across all approaches, **$+7.00$ $[+1.86, +12.15]$ veh-h/shift** ($t_{19}$ $P = 0.0102$, exact $P_{\mathrm{W}} = 0.0053$; 71.0% of post-window accrual and 61.6% of single-probe $+11.37$; paired later-minus-earlier cohort contrast $+4.15$ $[-0.68, +8.98]$, $P_{\mathrm{W}} = 0.0401$, $15/4/1$) is borne by trips scheduled to depart after $t_2$ and $+2.86$ veh-h/shift by earlier departures ($J(h)$ measures cumulative excess time above free-flow over scheduled demand truncated at shift end $H = 5{,}400$ s, not instantaneous queue location or post-shift residual loss). Splitting by slot shows that on terminal slot 4 (zero subsequent blockage; 12 probes across 10 histories, all 12 already pre-70 s hit; Table S16f), the point estimate is positive ($+6.11$ vs $+1.86$ veh-h per probe; **$8/12$ probes have post-window delay $> 0$**, while **$7/12$ have post-window $>$ in-window delay**), and the direct paired 20-history shift-average post-minus-in contrast is **$+0.64$ $[-0.12, +1.40]$ veh-h/shift** ($t_{19}$ $P = 0.0944$, exact $P_{\mathrm{W}} = 0.1602$, $6/4/10$), which is **insufficient to confirm a stable post-window excess in the absence of subsequent blockages**. The remaining **90.7%** accounting share ($+8.94$ of $+9.86$ veh-h/shift; paired post-minus-in **$+7.71$ $[+2.10, +13.32]$**, $P_{\mathrm{W}} = 0.0056$) arises across non-terminal slots 1–3, which combine subsequent blockages with much longer remaining shift exposure (1,770–3,630 s vs 870–930 s after slot 4) and is therefore an accounting share rather than a pure causal share attributable solely to later blockages. For the capped-quantile probing arm (Cap. ACI + IPW20), total probe counts from Table S16a are **44** (BCN 0%), **33** (SLC 0%), and **29** (SLC 20%); per-probe slot breakdowns were not archived (NA, never zero).

| Stratum | Paired 20-history contrast | Mean [$t_{19}$ 95% CI] | $t_{19}$ $P$ / exact $P_{\mathrm{W}}$ | $+/-/0$ | LOO range |
|---|---|---|---:|---:|---|
| BCN 0% | Explor. interaction $I = (\text{Post}-\text{In})_{\mathrm{main}} - (\text{Post}-\text{In})_{\mathrm{crit}}$ | +3.66 $[+0.77, +6.56]$ | $0.0157$ / $0.0230$ | 15/4/1 | $[+3.03, +4.16]$ |
| BCN 0% | In-window $(\text{Crit} - \text{Main})_{\mathrm{in}}$ | +1.30 $[+0.59, +2.00]$ | $0.0011$ / $2.098 \times 10^{-4}$ | 18/1/1 | $[+1.10, +1.44]$ |
| BCN 0% | Post-window $(\text{Main} - \text{Crit})_{\mathrm{post}}$ | +2.37 $[-0.40, +5.13]$ | $0.0894$ / $0.1232$ | 13/6/1 | $[+1.68, +2.91]$ |
| BCN 0% | Affected arterial $(\text{Post} - \text{In})_{\mathrm{main}}$ | +5.10 $[+1.99, +8.22]$ | $0.0028$ / $0.0014$ | 16/3/1 | $[+4.27, +5.72]$ |
| BCN 0% | Critical cross $(\text{Post} - \text{In})_{\mathrm{crit}}$ | +1.44 $[-0.08, +2.96]$ | $0.0615$ / $0.1564$ | 10/9/1 | $[+1.05, +1.69]$ |
| BCN 0% | Terminal slot 4 post-window (shift avg.) | +0.92 $[-0.24, +2.07]$ | $0.1130$ / $0.1934$ | 6/4/10 | $[+0.52, +1.10]$ |
| BCN 0% | Terminal slot 4 post − in (shift avg.) | +0.64 $[-0.12, +1.40]$ | $0.0944$ / $0.1602$ | 6/4/10 | $[+0.44, +0.75]$ |
| BCN 0% | Non-terminal slots 1–3 post-window (shift avg.) | +8.94 $[+2.95, +14.94]$ | $0.0056$ / $0.0046$ | 14/3/3 | $[+7.59, +10.17]$ |
| BCN 0% | Non-terminal slots 1–3 post − in (shift avg.) | +7.71 $[+2.10, +13.32]$ | $0.0097$ / $0.0056$ | 14/3/3 | $[+6.51, +8.91]$ |
| SLC 0% | Explor. interaction $I = (\text{Post}-\text{In})_{\mathrm{main}} - (\text{Post}-\text{In})_{\mathrm{crit}}$ | +11.04 $[-17.99, +40.07]$ | $0.4359$ / $0.7615$ | 7/8/5 | $[+1.99, +17.18]$ |
| SLC 0% | In-window $(\text{Crit} - \text{Main})_{\mathrm{in}}$ | -0.31 $[-1.37, +0.76]$ | $0.5541$ / $0.6788$ | 8/7/5 | $[-0.60, -0.04]$ |
| SLC 0% | Post-window $(\text{Main} - \text{Crit})_{\mathrm{post}}$ | +11.35 $[-18.03, +40.72]$ | $0.4288$ / $0.6788$ | 8/7/5 | $[+2.32, +17.34]$ |
| SLC 20% | Explor. interaction $I = (\text{Post}-\text{In})_{\mathrm{main}} - (\text{Post}-\text{In})_{\mathrm{crit}}$ | -5.36 $[-19.24, +8.52]$ | $0.4290$ / $0.6250$ | 4/6/10 | $[-7.79, +0.14]$ |
| SLC 20% | In-window $(\text{Crit} - \text{Main})_{\mathrm{in}}$ | +0.38 $[-0.31, +1.06]$ | $0.2631$ / $0.2324$ | 7/3/10 | $[+0.06, +0.45]$ |
| SLC 20% | Post-window $(\text{Main} - \text{Crit})_{\mathrm{post}}$ | -5.74 $[-20.23, +8.76]$ | $0.4179$ / $0.7422$ | 4/4/12 | $[-8.24, +0.08]$ |

| Stratum & slot group | Probes ($n_{\mathrm{hist}}$) | Per-probe in / post / full | Per-probe dep $>t_2$ | Post $>0$ / Post $>$ In | Shift-avg. post |
|---|---:|---|---|---:|---:|
| BCN 0% — Terminal slot 4 (zero later blockage) | 12 (10) | +1.86 / +6.11 / +7.97 | +1.75 | 8/12 / 7/12 | +0.92 |
| BCN 0% — Non-terminal slots 1–3 | 32 (17) | +3.08 / +22.36 / +25.43 | +16.85 | 23/32 / 22/32 | +8.94 |
| SLC 0% — Terminal slot 4 (zero later blockage) | 7 (7) | +0.32 / -30.12 / -29.80 | -7.78 | 0/7 / 1/7 | -2.64 |
| SLC 0% — Non-terminal slots 1–3 | 26 (16) | +8.23 / +99.45 / +107.68 | +70.98 | 13/26 / 12/26 | +32.32 |
| SLC 20% — Terminal slot 4 (zero later blockage) | 10 (9) | -0.02 / +0.02 / +0.00 | +0.00 | 2/10 / 1/10 | +0.00 |
| SLC 20% — Non-terminal slots 1–3 | 16 (11) | -6.12 / -98.81 / -104.93 | -39.25 | 4/16 / 4/16 | -19.76 |

**Table S16f | Exact per-probe cost split (pre-70 s already-hit vs unresolved probes) and bidirectional counterfactual flips on metered unresolved alerts (Aug. IPW20):**

Joining every realized probe key `(stratum, traj_id, shift_idx, slot)` across the archived Stage-2 event logs and single-probe delay perturbations directly resolves how much delay attaches to already-hit probes versus unresolved probes. In **Barcelona 0%** (44 probes), the **37 pre-70 s already-hit probes** account for **$+7.37$ $[+2.19, +12.56]$ veh-h/shift** (**64.84%** of single-probe $+11.37$; exact $P_{\mathrm{W}} = 0.0028$, 14/4/2; post-window $+6.40$, later cohort $+4.25$; restricted to the **24** identical-prefix pre-70 s probes: $+7.31$), while the **7 unresolved probes** account for $+4.00$ $[-0.63, +8.62]$ veh-h/shift (**35.16%**, $P_{\mathrm{W}} = 0.1094$)—yet their **per-probe mean is 2.87× larger** ($+45.68$ vs $+15.94$ veh-h/probe). The exact $2\times 2$ overlap with slot 4 is 25 pre-70 s in slots 1–3, 12 pre-70 s in slot 4, 7 unresolved in slots 1–3, and 0 unresolved in slot 4 (**100% of terminal slot-4 probes were already hit before 70 s**), and **35/37** were also pre-70 s hit on the censored trajectory (35 both, 2 probing-only, 1 censored-only, 6 neither). In **SLC 20%**, all **8/8** pre-70 s probes hit at $\Delta t_{\mathrm{iss}} = 1$ s and produced **exact `0.0000` veh-h** single-probe delay because upstream storage guards or active detectors were already saturated, contrasting sharply with Barcelona where upstream metering headroom remained available. Bottom block: exact bidirectional transitions (metered $\to \pi_{>i}$ and metered $\to \pi_0$) among metered alerts still unresolved at $t_0 + 70$ s (showing SLC holds nearly all unresolved label-identification leverage, whereas Barcelona has 24/25 already positive under metering).

| Stratum | Probe subset ($n$ probes; 2×2 pre1–3 / pre4 / unr1–3 / unr4) | Shift-avg. full [$t_{19}$ CI] | Exact $P_{\mathrm{W}}$ ($+/-/0$) | Share of $+11.37$ / sum | Per-probe mean (veh-h) |
|---|---|---|---:|---:|---:|
| BCN 0% | Already hit $\le 70$ s ($n=37$; 25/12/7/0) | +7.37 $[+2.19, +12.56]$ | $0.0028$ (14/4/2) | 64.8% | +15.94 |
| BCN 0% | Unresolved at $70$ s ($n=7$; 25/12/7/0) | +4.00 $[-0.63, +8.62]$ | $0.1094$ (6/1/13) | 35.2% | +45.68 |
| SLC 0% | Already hit $\le 70$ s ($n=7$; 4/3/22/4) | +8.03 $[-8.92, +24.98]$ | $0.8750$ (1/3/16) | 24.8% | +91.74 |
| SLC 0% | Unresolved at $70$ s ($n=26$; 4/3/22/4) | +24.36 $[-80.58, +129.30]$ | $0.4263$ (8/6/6) | 75.2% | +74.96 |
| SLC 20% | Already hit $\le 70$ s ($n=8$; 2/6/14/4) | +0.00 $[+0.00, +0.00]$ | — (0/0/20) | 0.0% | +0.00 |
| SLC 20% | Unresolved at $70$ s ($n=18$; 2/6/14/4) | -20.99 $[-74.19, +32.21]$ | $0.3750$ (4/6/10) | 100.0% | -93.27 |

| Stratum | Metered & unresolved at 70 s ($n$) | Metered $\to \pi_{>i}$ (`0->0 / 0->1 / 1->0 / 1->1`; net) | Metered $\to \pi_0$ (`0->0 / 0->1 / 1->0 / 1->1`; net) |
|---|---:|---|---|
| BCN 0% | 25 | `0 / 1 / 0 / 24` (net +1) | `0 / 1 / 0 / 24` (net +1) |
| SLC 0% | 116 | `52 / 17 / 2 / 45` (net +15) | `47 / 22 / 1 / 46` (net +21) |
| SLC 20% | 95 | `36 / 11 / 2 / 46` (net +9) | `34 / 13 / 2 / 46` (net +11) |

**Table S16g | Exact joint approach $\times$ departure-cohort cross-table (post-window $(t_2, 5400]$), mutually exclusive non-arrived counts, and cycle-by-cycle signal-offset persistence (Barcelona 0%, $44/44$ probes, $20/20$ histories):**

Every vehicle scheduled in the 5,400-s shift was aligned by identical vehicle ID, scheduled departure time, route and movement class between each single-probe replay $a^{(p)}$ and its censored baseline $a^C$ (74 distinct 5,400-s runs; 0 collisions, 0 teleports, 0 safety violations). **Two-tier marginal verification:** Tier 1 internal row/column sums match the per-vehicle decomposition to $\le 2.9 \times 10^{-8}$ veh-h; Tier 2 comparison against the unrounded raw single-probe archive records matches every approach-by-window cell to **$\le 6.3 \times 10^{-10}$ veh-h** (exact max $6.250 \times 10^{-10}$ veh-h; the $2.59 \times 10^{-4}$ difference noted previously against a 4-decimal frozen summary table arose solely from summary rounding of $5.110941$ vs $5.1112$). Within the **$+7.0027$ veh-h/shift** later-departing cohort ($t_{\mathrm{dep}} > t_2$), **58.2%** (**$+4.0783$ $[+1.1786, +6.9781]$**, exact $P_{\mathrm{W}} = 0.00233$; 79.8% of post-window arterial delay) falls on the **affected arterial**, **22.8%** (**$+1.5970$ $[+0.3365, +2.8575]$**, $P_{\mathrm{W}} = 0.01083$) on the **critical cross-street**, **18.9%** ($+1.3264$ $[-1.4018, +4.0546]$, $P_{\mathrm{W}} = 0.0728$, spanning zero) on the **upstream cross-street**, and $+0.0010$ downstream. **Mutually exclusive non-arrived vehicle counts (summed across 44 probes):** every vehicle that did not arrive by $H = 5,400$ s is partitioned cleanly into **unentered** (never departed) plus **entered-unfinished** (departed but still inside the corridor at $H$): on the later-departing affected-arterial cohort, **$+191$ unentered and $+767$ entered-unfinished, summing to $+958$ total non-arrived** (all cohorts: $+163$ unentered and $+822$ entered-unfinished, summing to $+985$). **Cycle-by-cycle post-cutoff signal-offset persistence (observational co-occurrence):** exact 1-s green-start logging across all post-cutoff cycles (range 10–41 cycles, median 30) shows nonzero circular phase shift on **43/44** probes on the first post-cutoff cycle (41/44 local, 43/44 upstream metering, 43/44 relative offset), **43/44** on the final cycle of the shift, and **39/44** across **every** post-cutoff cycle (exact $2\times 2$ concordance between nonzero first-cycle shift and nonzero single-probe delay: 43 both, 1 neither, 0 discordant). Across the 43 shifted probes, four distinct circular-shift medians are **19.0 s** (first cycle, range 1–45 s), **10.0 s** (cross-cycle median, 1–41 s), **13.0 s** (final cycle, 1–45 s), and **12.0 s** (first relative local-minus-meter offset, 1–37 s). *Causal scope:* because physical queue carryover and offset drift co-occur on the same 43 probes without an independent phase-resynchronizing counterfactual, this audit establishes persistent **co-occurrence** across cycles rather than separating the individual causal delay share of offset drift from physical queue carryover.

| Movement class | Pre-win. ($< t_1$) | In-win. ($[t_1, t_2]$) | Later cohort ($> t_2$) [$t_{19}$ CI; $P_{\mathrm{W}}$] | Post-win. sum | Later / all-cohort unent. $+$ ent.-unfin. $=$ non-arr. |
|---|---:|---:|---|---:|---|
| Main affected | +0.011 | +1.022 | **+4.078** $[+1.179, +6.978]$ ($P=0.0023$) | +5.111 | +191 / +767 (+958) ; all +163 / +822 (+985) |
| Critical cross | +0.125 | +1.022 | **+1.597** $[+0.336, +2.857]$ ($P=0.0108$) | +2.744 | -21 / +85 (+64) ; all -21 / +87 (+66) |
| Upstream cross | +0.154 | +0.523 | **+1.326** $[-1.402, +4.055]$ ($P=0.0728$) | +2.003 | +35 / +25 (+60) ; all +43 / +102 (+145) |
| Downstream cross | +0.0000 | -0.0002 | **+0.0010** $[-0.0017, +0.0037]$ ($P=0.5949$) | +0.0008 | +0 / +3 (+3) ; all +0 / +3 (+3) |

### Table S17a | Approach-level delay shifts vs fixed timing by stratum: simultaneous max-$|t|$ 95% CIs ($n = 20$ histories)

Mean paired difference vs fixed timing (veh-h/shift) clustered strictly by independent adaptive history ($n = 20$), split by stratum for readability. On Barcelona 0%, selective adaptive arms (Aug. ACI censored and Aug. ACI + IPW20) exhibit **strictly positive simultaneous harm on upstream cross-street approaches** ($+3.86$ and $+6.89$ veh-h/shift), whereas Always-meter and Ex-ante net-benefit show **no change detected** ($+1.16$ veh-h, interval spanning zero—not equivalence or proven zero harm). Approach groups measure directional traffic incidence rather than socioeconomic or individual equity. Simultaneous mean CIs and Holm–Bonferroni Wilcoxon rank tests address different hypotheses (e.g., BCN censored upstream cross: simultaneous mean CI strictly positive while Holm rank $P \approx 0.0655$). On Salt Lake City 0%, selective arms yield 5/5 simultaneously strictly negative classes versus 3/5 for Always-meter and Ex-ante; on Salt Lake City 20%, 0/6 classes are simultaneously strictly negative across all arms.

**Table S17a-1 | Barcelona 0% bypass (4 movement classes):**

| Arm ($c_{0.95}$; neg./tot.) | Movement class | $\Delta$veh-h | $\Delta$% | Simultaneous 95% CI (veh-h) | $P_{\mathrm{Holm}}$ |
|---|---|---:|---:|---|---:|
| Always meter (2.40; 2/4) | Critical cross | -45.41 | -52.04% | $[-51.79, -39.03]$ | $7.630 \times 10^{-6}$ |
| Always meter (2.40; 2/4) | Downstream cross | +0.00 | +0.00% | $[-0.00, +0.00]$ | $1.0000$ |
| Always meter (2.40; 2/4) | Main affected | -48.91 | -9.84% | $[-60.07, -37.74]$ | $7.630 \times 10^{-6}$ |
| Always meter (2.40; 2/4) | Upstream cross | +1.16 | +2.33% | $[-3.49, +5.81]$ | $1.0000$ |
| Ex-ante net ben. (2.40; 2/4) | Critical cross | -45.41 | -52.04% | $[-51.79, -39.03]$ | $7.630 \times 10^{-6}$ |
| Ex-ante net ben. (2.40; 2/4) | Downstream cross | +0.00 | +0.00% | $[-0.00, +0.00]$ | $1.0000$ |
| Ex-ante net ben. (2.40; 2/4) | Main affected | -48.91 | -9.84% | $[-60.07, -37.74]$ | $7.630 \times 10^{-6}$ |
| Ex-ante net ben. (2.40; 2/4) | Upstream cross | +1.16 | +2.33% | $[-3.49, +5.81]$ | $1.0000$ |
| Aug. ACI (cens.) (2.40; 2/4) | Critical cross | -27.85 | -31.92% | $[-37.67, -18.04]$ | $1.888 \times 10^{-4}$ |
| Aug. ACI (cens.) (2.40; 2/4) | Downstream cross | +0.00 | +0.00% | $[-0.00, +0.00]$ | $0.9563$ |
| Aug. ACI (cens.) (2.40; 2/4) | Main affected | -32.36 | -6.51% | $[-43.62, -21.10]$ | $1.450 \times 10^{-4}$ |
| Aug. ACI (cens.) (2.40; 2/4) | Upstream cross | +3.86 | +7.75% | $[+0.47, +7.24]$ | $0.0655$ |
| Aug. ACI + IPW20 (2.41; 2/4) | Critical cross | -22.67 | -25.97% | $[-32.21, -13.12]$ | $0.0014$ |
| Aug. ACI + IPW20 (2.41; 2/4) | Downstream cross | +0.00 | +0.01% | $[-0.00, +0.00]$ | $0.9273$ |
| Aug. ACI + IPW20 (2.41; 2/4) | Main affected | -26.62 | -5.36% | $[-35.75, -17.49]$ | $1.526 \times 10^{-5}$ |
| Aug. ACI + IPW20 (2.41; 2/4) | Upstream cross | +6.89 | +13.83% | $[+0.67, +13.10]$ | $0.0242$ |

**Table S17a-2 | Salt Lake City 0% bypass (5 movement classes):**

| Arm ($c_{0.95}$; neg./tot.) | Movement class | $\Delta$veh-h | $\Delta$% | Simultaneous 95% CI (veh-h) | $P_{\mathrm{Holm}}$ |
|---|---|---:|---:|---|---:|
| Always meter (2.11; 3/5) | Critical cross | -17.16 | -23.72% | $[-35.95, +1.64]$ | $0.1595$ |
| Always meter (2.11; 3/5) | Downstream cross | -16.52 | -26.64% | $[-34.36, +1.33]$ | $0.1595$ |
| Always meter (2.11; 3/5) | Main affected | -88.06 | -17.42% | $[-171.29, -4.84]$ | $0.1595$ |
| Always meter (2.11; 3/5) | Main opposing | -70.70 | -29.01% | $[-124.72, -16.68]$ | $0.0243$ |
| Always meter (2.11; 3/5) | Upstream cross | -41.33 | -28.27% | $[-74.83, -7.83]$ | $0.0687$ |
| Ex-ante net ben. (2.11; 3/5) | Critical cross | -16.16 | -22.35% | $[-34.56, +2.23]$ | $0.1595$ |
| Ex-ante net ben. (2.11; 3/5) | Downstream cross | -15.60 | -25.15% | $[-33.14, +1.95]$ | $0.1595$ |
| Ex-ante net ben. (2.11; 3/5) | Main affected | -84.59 | -16.73% | $[-167.67, -1.51]$ | $0.1595$ |
| Ex-ante net ben. (2.11; 3/5) | Main opposing | -68.41 | -28.07% | $[-122.40, -14.43]$ | $0.0319$ |
| Ex-ante net ben. (2.11; 3/5) | Upstream cross | -40.32 | -27.58% | $[-73.85, -6.79]$ | $0.0859$ |
| Aug. ACI (cens.) (2.16; 5/5) | Critical cross | -16.28 | -22.51% | $[-31.19, -1.36]$ | $0.0983$ |
| Aug. ACI (cens.) (2.16; 5/5) | Downstream cross | -15.46 | -24.93% | $[-29.88, -1.04]$ | $0.0983$ |
| Aug. ACI (cens.) (2.16; 5/5) | Main affected | -78.53 | -15.53% | $[-146.59, -10.47]$ | $0.0983$ |
| Aug. ACI (cens.) (2.16; 5/5) | Main opposing | -57.55 | -23.61% | $[-102.15, -12.96]$ | $0.0243$ |
| Aug. ACI (cens.) (2.16; 5/5) | Upstream cross | -35.26 | -24.12% | $[-63.06, -7.46]$ | $0.0687$ |
| Aug. ACI + IPW20 (2.22; 5/5) | Critical cross | -12.56 | -17.37% | $[-22.63, -2.50]$ | $0.0256$ |
| Aug. ACI + IPW20 (2.22; 5/5) | Downstream cross | -12.87 | -20.76% | $[-22.95, -2.80]$ | $0.0256$ |
| Aug. ACI + IPW20 (2.22; 5/5) | Main affected | -58.23 | -11.52% | $[-109.26, -7.21]$ | $0.0256$ |
| Aug. ACI + IPW20 (2.22; 5/5) | Main opposing | -44.34 | -18.19% | $[-80.89, -7.79]$ | $0.0136$ |
| Aug. ACI + IPW20 (2.22; 5/5) | Upstream cross | -26.55 | -18.16% | $[-48.35, -4.75]$ | $0.0256$ |

**Table S17a-3 | Salt Lake City 20% bypass (6 movement classes):**

| Arm ($c_{0.95}$; neg./tot.) | Movement class | $\Delta$veh-h | $\Delta$% | Simultaneous 95% CI (veh-h) | $P_{\mathrm{Holm}}$ |
|---|---|---:|---:|---|---:|
| Always meter (2.12; 0/6) | Bypass diverted | -0.52 | -2.23% | $[-5.40, +4.37]$ | $0.7682$ |
| Always meter (2.12; 0/6) | Critical cross | -9.98 | -15.17% | $[-28.86, +8.91]$ | $0.7682$ |
| Always meter (2.12; 0/6) | Downstream cross | -7.13 | -13.06% | $[-24.21, +9.96]$ | $0.7682$ |
| Always meter (2.12; 0/6) | Main affected | -41.14 | -10.06% | $[-112.96, +30.68]$ | $0.7682$ |
| Always meter (2.12; 0/6) | Main opposing | -37.82 | -17.38% | $[-90.57, +14.92]$ | $0.6324$ |
| Always meter (2.12; 0/6) | Upstream cross | -22.78 | -17.88% | $[-58.19, +12.64]$ | $0.7682$ |
| Ex-ante net ben. (2.10; 0/6) | Bypass diverted | +3.00 | +12.95% | $[-1.63, +7.64]$ | $1.0000$ |
| Ex-ante net ben. (2.10; 0/6) | Critical cross | +8.50 | +12.93% | $[-7.09, +24.10]$ | $1.0000$ |
| Ex-ante net ben. (2.10; 0/6) | Downstream cross | +7.40 | +13.56% | $[-7.72, +22.53]$ | $1.0000$ |
| Ex-ante net ben. (2.10; 0/6) | Main affected | +23.35 | +5.71% | $[-42.46, +89.16]$ | $1.0000$ |
| Ex-ante net ben. (2.10; 0/6) | Main opposing | +12.17 | +5.59% | $[-36.64, +60.99]$ | $1.0000$ |
| Ex-ante net ben. (2.10; 0/6) | Upstream cross | +7.07 | +5.54% | $[-26.13, +40.26]$ | $1.0000$ |
| Aug. ACI (cens.) (2.10; 0/6) | Bypass diverted | +3.26 | +14.04% | $[-1.31, +7.83]$ | $0.7386$ |
| Aug. ACI (cens.) (2.10; 0/6) | Critical cross | +10.14 | +15.42% | $[-4.77, +25.05]$ | $1.0000$ |
| Aug. ACI (cens.) (2.10; 0/6) | Downstream cross | +8.99 | +16.46% | $[-5.51, +23.49]$ | $1.0000$ |
| Aug. ACI (cens.) (2.10; 0/6) | Main affected | +30.39 | +7.43% | $[-32.30, +93.07]$ | $1.0000$ |
| Aug. ACI (cens.) (2.10; 0/6) | Main opposing | +16.04 | +7.37% | $[-31.02, +63.10]$ | $1.0000$ |
| Aug. ACI (cens.) (2.10; 0/6) | Upstream cross | +9.84 | +7.73% | $[-21.85, +41.54]$ | $1.0000$ |
| Aug. ACI + IPW20 (2.17; 0/6) | Bypass diverted | +1.27 | +5.48% | $[-2.30, +4.85]$ | $1.0000$ |
| Aug. ACI + IPW20 (2.17; 0/6) | Critical cross | +4.62 | +7.03% | $[-8.41, +17.66]$ | $1.0000$ |
| Aug. ACI + IPW20 (2.17; 0/6) | Downstream cross | +3.14 | +5.75% | $[-8.82, +15.11]$ | $1.0000$ |
| Aug. ACI + IPW20 (2.17; 0/6) | Main affected | +10.61 | +2.59% | $[-42.03, +63.24]$ | $1.0000$ |
| Aug. ACI + IPW20 (2.17; 0/6) | Main opposing | +2.89 | +1.33% | $[-35.87, +41.65]$ | $1.0000$ |
| Aug. ACI + IPW20 (2.17; 0/6) | Upstream cross | +1.64 | +1.28% | $[-25.41, +28.69]$ | $1.0000$ |

**Table S17b | Complete direct paired approach-level contrasts across ALL movement classes (4 Barcelona, 5 SLC 0%, 6 SLC 20%, $n = 20$ histories, veh-h/shift; per-cell Wilcoxon method `exact` vs `asym` under deterministic tie rule, full-class Holm $P_{\mathrm{Holm,full}}$ and Bonferroni simultaneous 95% CIs):**

Every approach class present in each stratum is reported directly (replacing the earlier 4-class SLC truncation: SLC 0% includes opposing arterial traffic, and SLC 20% includes both opposing arterial [$+40.71$ veh-h/shift on Probe $-$ Always, $P_{\mathrm{raw}} = 0.0215$, $P_{\mathrm{Holm,6}} = 0.1289$] and bypass-diverted traffic [$+1.79$, $P_{\mathrm{raw}} = 0.3300$]). Wilcoxon test methods are labeled **per cell**: on Barcelona downstream cross-streets, tied paired differences trigger the deterministic `asym` (asymptotic normal) branch ($P = 0.9679$ and $0.9702$), whereas all untied cells with $n_{\mathrm{eff}} \le 50$ use `exact` enumeration.

| Stratum | Approach | Probe-wt. (aug.) − Always [marg. / sim. CI] (meth; $P_{\mathrm{raw}}$ / $P_{\mathrm{Holm,full}}$) | Probe-wt. (aug.) − Censored [marg. / sim. CI] (meth; $P_{\mathrm{raw}}$ / $P_{\mathrm{Holm,full}}$) |
|---|---|---|---|
| BCN 0% | Main affected | +22.29 $[+14.18, +30.40]$ / sim. $[+11.60, +32.98]$ (exact; $P=3.624 \times 10^{-5}$ / $1.087 \times 10^{-4}$) | +5.74 $[+1.48, +9.99]$ / sim. $[+0.13, +11.35]$ (exact; $P=0.0028$ / $0.0085$) |
| BCN 0% | Critical cross | +22.74 $[+15.22, +30.27]$ / sim. $[+12.83, +32.66]$ (exact; $P=1.907 \times 10^{-6}$ / $7.629 \times 10^{-6}$) | +5.19 $[+2.81, +7.57]$ / sim. $[+2.05, +8.33]$ (exact; $P=1.640 \times 10^{-4}$ / $6.561 \times 10^{-4}$) |
| BCN 0% | Upstream cross | +5.73 $[+1.47, +9.99]$ / sim. $[+0.12, +11.34]$ (exact; $P=0.0049$ / $0.0097$) | +3.03 $[-1.69, +7.75]$ / sim. $[-3.19, +9.25]$ (exact; $P=0.0602$ / $0.1204$) |
| BCN 0% | Downstream cross | +0.0003 $[-0.0021, +0.0026]$ / sim. $[-0.0028, +0.0033]$ (asym; $P=0.9702$ / $0.9702$) | +0.0004 $[-0.0015, +0.0023]$ / sim. $[-0.0021, +0.0030]$ (asym; $P=0.9679$ / $0.9679$) |
| SLC 0% | Main affected | +29.83 $[-26.52, +86.18]$ / sim. $[-47.20, +106.86]$ (exact; $P=0.1536$ / $0.4609$) | +20.29 $[-19.12, +59.71]$ / sim. $[-33.58, +74.17]$ (exact; $P=0.1928$ / $0.5784$) |
| SLC 0% | Main opposing | +26.36 $[-16.12, +68.83]$ / sim. $[-31.70, +84.42]$ (exact; $P=0.2611$ / $0.4910$) | +13.21 $[-18.29, +44.71]$ / sim. $[-29.84, +56.27]$ (exact; $P=0.2979$ / $0.5784$) |
| SLC 0% | Critical cross | +4.60 $[-9.45, +18.65]$ / sim. $[-14.61, +23.80]$ (exact; $P=0.0826$ / $0.4128$) | +3.72 $[-6.31, +13.75]$ / sim. $[-9.99, +17.43]$ (exact; $P=0.0934$ / $0.4672$) |
| SLC 0% | Upstream cross | +14.78 $[-12.46, +42.01]$ / sim. $[-22.45, +52.00]$ (exact; $P=0.1140$ / $0.4559$) | +8.71 $[-11.14, +28.56]$ / sim. $[-18.43, +35.84]$ (exact; $P=0.1297$ / $0.5189$) |
| SLC 0% | Downstream cross | +3.64 $[-8.65, +15.94]$ / sim. $[-13.16, +20.45]$ (exact; $P=0.2455$ / $0.4910$) | +2.59 $[-6.21, +11.38]$ / sim. $[-9.43, +14.61]$ (exact; $P=0.2312$ / $0.5784$) |
| SLC 20% | Main affected | +51.75 $[-11.40, +114.90]$ / sim. $[-37.08, +140.57]$ (exact; $P=0.0759$ / $0.2276$) | -19.78 $[-63.47, +23.91]$ / sim. $[-81.23, +41.68]$ (exact; $P=0.5195$ / $1.0000$) |
| SLC 20% | Main opposing | +40.71 $[-4.65, +86.07]$ / sim. $[-23.09, +104.51]$ (exact; $P=0.0215$ / $0.1289$) | -13.16 $[-45.94, +19.62]$ / sim. $[-59.26, +32.95]$ (exact; $P=0.6250$ / $1.0000$) |
| SLC 20% | Critical cross | +14.60 $[-1.43, +30.63]$ / sim. $[-7.95, +37.15]$ (exact; $P=0.0296$ / $0.1479$) | -5.52 $[-15.71, +4.68]$ / sim. $[-19.85, +8.82]$ (exact; $P=0.9658$ / $1.0000$) |
| SLC 20% | Upstream cross | +24.41 $[-4.17, +52.99]$ / sim. $[-15.79, +64.61]$ (exact; $P=0.0296$ / $0.1479$) | -8.21 $[-29.29, +12.87]$ / sim. $[-37.86, +21.44]$ (exact; $P=0.8984$ / $1.0000$) |
| SLC 20% | Downstream cross | +10.27 $[-4.20, +24.74]$ / sim. $[-10.08, +30.62]$ (exact; $P=0.0759$ / $0.2276$) | -5.85 $[-16.18, +4.49]$ / sim. $[-20.39, +8.69]$ (exact; $P=0.3750$ / $1.0000$) |
| SLC 20% | Bypass diverted | +1.79 $[-2.36, +5.94]$ / sim. $[-4.05, +7.63]$ (exact; $P=0.3300$ / $0.3300$) | -1.99 $[-5.36, +1.39]$ / sim. $[-6.74, +2.76]$ (exact; $P=0.1475$ / $0.8848$) |

### Table S18 | Salt Lake City 20%-bypass shared 0%-bypass model calibration and payoff shift (calibration $n = 100$)

In the pre-specified dynamic trial, the Salt Lake City 20%-bypass stratum reused the 0%-bypass logistic probability model and calibration score pool while estimating paired treatment-effect payoffs $(G_{\mathrm{cal}}, C_{\mathrm{cal}})$ on 20%-bypass calibration episodes. Across the 100 calibration events, only **7/100** binary labels flipped (5 from $1 \to 0$; 2 from $0 \to 1$), and probability discrimination/calibration barely changed (AUROC 0.9144 $\to$ 0.9053, Brier 0.1534 $\to$ 0.1460, fraction above $0.4043$ unchanged at 30%). By contrast, the isolated single-event false-positive **mean** cost $C_{\mathrm{cal}}$ jumped 22-fold ($+1.09 \to +23.79$ veh-h) despite an almost unchanged **median** ($+0.84 \to +0.67$ veh-h; **35$\times$ mean-to-median ratio** driven by right-tail non-spillback diversion episodes). Note distinct denominators: **22$\times$** compares mean $C_{\mathrm{cal}}$ across bypass levels ($23.79 / 1.09$), whereas **35$\times$** compares mean to median within 20% bypass ($23.79 / 0.67$). Meanwhile, $G_{\mathrm{cal}}$ fell from $+53.61$ to $+35.04$. By single-factor arithmetic substitution in $p_{\mathrm{thr}} = C/(G+C)$ (from $0.0200$ to **0.4043**), swapping $C$ alone gives 0.3073 versus 0.0303 when swapping $G$ alone (with 0/100 calibration scores and 0/320 live-shift scores sensitive to 4-decimal rounding of $p_{\mathrm{thr}}$). Cost skewness is thus the primary arithmetic driver of the threshold increase—without attributing the entire 180.86 veh-h/shift gap to one factor or implying that medians should replace means for expected-delay optimization; mean predicted probability also ran 0.106 below 20%-bypass calibration prevalence, and 46.9% represents withheld decisions rather than independently verified missed positives.

| Metric (calibration events $n = 100$) | SLC 0% bypass | SLC 20% bypass | Shift (20% − 0%) |
|---|---:|---:|---:|
| Positive prevalence ($n_1 / n_0$) | 41.0% (41/59) | 38.0% (38/62) | -3.0 pp |
| Mean predicted probability $\bar{\hat{p}}$ | 0.2735 | 0.2738 | +0.0003 |
| Calibration bias ($\bar{\hat{p}} - \text{prev.}$) | -0.1365 | -0.1062 | +0.0303 |
| AUROC | 0.9144 | 0.9053 | -0.0091 |
| Brier score | 0.1534 | 0.1460 | -0.0074 |
| Log loss | 0.4565 | 0.4390 | -0.0175 |
| Augmented $q_0(\alpha=0.10)$ | 0.32750 | 0.34195 | +0.01445 |
| Share with $\hat{p} > 0.4043$ (own pool) | 30/100 (30.0%) | 30/100 (30.0%) | +0.0 pp |
| True-positive saving $G_{\mathrm{cal}}$ mean (median), veh-h | +53.61 (+7.51) | +35.04 (+0.60) | -18.57 |
| False-positive cost $C_{\mathrm{cal}}$ mean (median), veh-h | +1.09 (+0.84) | +23.79 (+0.67) | +22.69 |
| Share of $Y=0$ harmed by metering | 93.2% | 79.0% | -14.2 pp |

### Table S18b | Closed-loop mechanism decomposition (cancel-only $B$ vs gated $G$ vs sensing $S$), strong-baseline contrasts, lagged guard & true online continuation ($n = 20$ histories/stratum)

All four closed-loop evaluation arms—unconditional probing ($P$), **cancel-only probing** ($B$, cancels pre-70 s probe withholding while preserving $P$'s $w=5$ / censored feedback rule), **pre-actuation-gated probing** ($G$, cancels pre-70 s probes and logs pre-70 s hits at $w = 1$), and **pre-actuation sensing** ($S$, no probing)—were executed on all 60 independent 4-shift histories (240 shifts/arm = 960 full 5,400-s shifts + 1,855 counterfactual branch replays; 0 collisions, 0 teleports, 0 safety violations; exact archived reference parity verified across **63/63** trajectories with max error 0.0 veh-h and exact action match; true online policy-continuation fork parity $\max|\Delta\hat{p}| = 0.0$). Every history satisfies the exact additive identity $(G - P) = (B - P) + (G - B)$ (max residual $\le 10^{-9}$ veh-h). Small-sample Wilcoxon rules strictly report — when $n_{\mathrm{nz}} = 0$ and exact $P = 0.5000$ when $n_{\mathrm{nz}} = 2$ share the same sign. Coverage reports **true online policy continuation** $Y_i(\mathcal{H}_i, 0; \pi_{>i}^{\mathrm{online}})$ (re-executing live decisions on later slots) alongside fixed-holdout $\pi_0$ and external $\bar{0}$, explicitly tabulating any discrepancy against the fixed-future approximation $\pi_{>i}^{\mathrm{fixed}}$. Guard saturation reports the **exact 10-s controller-lagged upstream density** ($\rho_{\mathrm{up}}^{\mathrm{lag}} \ge 0.65$) alongside instantaneous density and actual **executed affected-main metering green-time change** vs $P$.

| Stratum | Arm | Real. / can. probes | $\Delta$ vs Uncond. probe $P$ [$t_{19}$ CI; $P_{\mathrm{W}}$] | $\Delta$ vs Censored $C$ [$t_{19}$ CI] | $\Delta$ vs Always meter $A$ [$t_{19}$ CI] | $\Delta$ vs Fixed $F$ (%) | Neg. cov. $\bar{0}$ / $\pi_0$ / $\pi_{>i}^{\mathrm{online}}$ (disagr. vs fixed-fut.) |
|---|---|---:|---|---|---|---:|---|
| BCN 0% | Pre-act. sensing ($S$) | 0 / 0 | — | +0.00 $[+0.00, +0.00]$ | +36.80 | -8.78% | 100.0% / 100.0% / 100.0% (0/320) |
| BCN 0% | Cancel-only probing ($B$) | 8 / 36 | **-10.84** $[-16.64, -5.05]$ ($P=1.068 \times 10^{-4}$) | +3.12 $[-2.19, +8.43]$ | +39.92 | -8.30% | 100.0% / 100.0% / 100.0% (0/320) |
| BCN 0% | **Pre-act.-gated probing ($G$)** | 8 / 36 | **-10.84** $[-16.64, -5.05]$ ($P=1.068 \times 10^{-4}$) | +3.12 $[-2.19, +8.43]$ | +39.92 $[+30.08, +49.76]$ | -8.30% | 100.0% / 100.0% / 100.0% (0/320) |
| SLC 0% | Pre-act. sensing ($S$) | 0 / 0 | — | +0.00 $[+0.00, +0.00]$ | +30.69 | -19.72% | 66.2% / 66.0% / 66.7% (0/320) |
| SLC 0% | Cancel-only probing ($B$) | 26 / 7 | **-29.40** $[-76.27, +17.46]$ ($P=0.5000$) | +19.11 $[-75.62, +113.84]$ | +49.80 | -17.86% | 68.2% / 68.9% / 68.2% (0/320) |
| SLC 0% | **Pre-act.-gated probing ($G$)** | 26 / 7 | **-29.40** $[-76.27, +17.46]$ ($P=0.5000$) | +19.11 $[-75.62, +113.84]$ | +49.80 $[-88.37, +187.97]$ | -17.86% | 68.2% / 68.9% / 68.2% (0/320) |
| SLC 20% | Pre-act. sensing ($S$) | 0 / 0 | — | +0.00 $[+0.00, +0.00]$ | +198.02 | +8.76% | 66.5% / 64.9% / 68.7% (0/320) |
| SLC 20% | Cancel-only probing ($B$) | 18 / 8 | **+0.00** $[+0.00, +0.00]$ ($P=\text{—}$) | -54.49 $[-175.41, +66.42]$ | +143.53 | +2.69% | 73.0% / 71.4% / 72.8% (0/320) |
| SLC 20% | **Pre-act.-gated probing ($G$)** | 18 / 8 | **+0.00** $[+0.00, +0.00]$ ($P=\text{—}$) | -54.49 $[-175.41, +66.42]$ | +143.53 $[-26.87, +313.93]$ | +2.69% | 73.0% / 71.4% / 72.8% (0/320) |

**Mechanism isolation summary (exact additive split $(G - P) = (B - P) + (G - B)$, Fieller 95% surcharge-recovery CI, lagged guard & executed green time):**

| Stratum | Total $G - P$ | Cancel-only $B - P$ | Feedback-only $G - B$ [$t_{19}$ CI; $P_{\mathrm{W}}$] | Fieller recovery $(P-G)/(P-C)$ | Cancelled lagged sat. (inst. sat.) / $h_d \le 0.02$ | Cancelled w/ $\Delta g_{\mathrm{exec}} \ne 0$ (shift $\Delta g_{\mathrm{exec}}$ s) |
|---|---:|---:|---|---|---|---|
| BCN 0% | -10.84 | -10.84 | +0.00 $[+0.00, +0.00]$ ($P=\text{—}$) | 77.7% $[48.3\%, 125.9\%]$ | 4/36 (3) / 4 | 35/36 (-31.8 s) |
| SLC 0% | -29.40 | -29.40 | +0.00 $[+0.00, +0.00]$ ($P=\text{—}$) | 60.6% (unbounded Fieller) | 5/7 (5) / 5 | 2/7 (-2.2 s) |
| SLC 20% | +0.00 | +0.00 | +0.00 $[+0.00, +0.00]$ ($P=\text{—}$) | 0.0% (unbounded Fieller) | 7/8 (7) / 7 | 1/8 (-0.1 s) |

### Table S18c | Closed-loop approach-level paired contrasts: gated vs unconditional probing ($G-P$), cancel-only ($B-P$), censored ($G-C$), and always metering ($G-A$) (full-class Bonferroni simultaneous 95% CIs & Holm $P$, veh-h/shift)

| Stratum | Approach | $G - P$ [marg. / sim. CI] ($P_{\mathrm{Holm}}$) | $B - P$ [marg. CI] ($P_{\mathrm{Holm}}$) | $G - C$ [marg. / sim. CI] ($P_{\mathrm{Holm}}$) | $G - A$ (vs Always meter) [marg. / sim. CI] ($P_{\mathrm{Holm}}$) |
|---|---|---|---|---|---|
| BCN 0% | Main affected | -3.98 $[-7.04, -0.91]$ / $[-8.02, +0.07]$ ($P=0.0361$) | -3.98 $[-7.04, -0.91]$ ($P=0.0361$) | +1.76 $[-1.37, +4.89]$ / $[-2.36, +5.89]$ ($P=0.9375$) | +18.31 $[+10.74, +25.89]$ / $[+8.33, +28.30]$ ($P=1.888 \times 10^{-4}$) |
| BCN 0% | Critical cross | -4.25 $[-6.36, -2.13]$ / $[-7.03, -1.46]$ ($P=0.0010$) | -4.25 $[-6.36, -2.13]$ ($P=0.0010$) | +0.94 $[-0.41, +2.30]$ / $[-0.85, +2.73]$ ($P=0.7812$) | +18.50 $[+10.89, +26.11]$ / $[+8.47, +28.53]$ ($P=7.629 \times 10^{-6}$) |
| BCN 0% | Upstream cross | -2.62 $[-7.24, +2.00]$ / $[-8.71, +3.47]$ ($P=0.2374$) | -2.62 $[-7.24, +2.00]$ ($P=0.2374$) | +0.41 $[-0.85, +1.67]$ / $[-1.25, +2.07]$ ($P=0.9375$) | +3.11 $[+0.91, +5.30]$ / $[+0.22, +6.00]$ ($P=0.0128$) |
| BCN 0% | Downstream cross | +0.0000 $[-0.0019, +0.0018]$ / $[-0.0025, +0.0024]$ ($P=0.7771$) | +0.0000 $[-0.0019, +0.0018]$ ($P=0.7771$) | +0.0004 $[-0.0008, +0.0015]$ / $[-0.0012, +0.0019]$ ($P=0.9375$) | +0.0002 $[-0.0024, +0.0028]$ / $[-0.0033, +0.0037]$ ($P=0.5706$) |
| SLC 0% | Main affected | -9.80 $[-26.05, +6.46]$ / $[-32.01, +12.42]$ ($P=1.0000$) | -9.80 $[-26.05, +6.46]$ ($P=1.0000$) | +10.50 $[-23.82, +44.81]$ / $[-36.41, +57.40]$ ($P=1.0000$) | +20.03 $[-32.14, +72.20]$ / $[-51.28, +91.34]$ ($P=0.5716$) |
| SLC 0% | Main opposing | -10.33 $[-26.43, +5.76]$ / $[-32.34, +11.67]$ ($P=1.0000$) | -10.33 $[-26.43, +5.76]$ ($P=1.0000$) | +2.88 $[-23.62, +29.38]$ / $[-33.34, +39.10]$ ($P=1.0000$) | +16.02 $[-21.82, +53.87]$ / $[-35.71, +67.75]$ ($P=0.5885$) |
| SLC 0% | Critical cross | -1.95 $[-5.35, +1.44]$ / $[-6.60, +2.69]$ ($P=1.0000$) | -1.95 $[-5.35, +1.44]$ ($P=1.0000$) | +1.76 $[-7.74, +11.26]$ / $[-11.22, +14.74]$ ($P=0.7571$) | +2.64 $[-10.87, +16.15]$ / $[-15.83, +21.11]$ ($P=0.4865$) |
| SLC 0% | Upstream cross | -5.66 $[-14.17, +2.85]$ / $[-17.29, +5.97]$ ($P=1.0000$) | -5.66 $[-14.17, +2.85]$ ($P=1.0000$) | +3.05 $[-14.99, +21.09]$ / $[-21.61, +27.71]$ ($P=1.0000$) | +9.12 $[-16.37, +34.61]$ / $[-25.73, +43.96]$ ($P=0.5716$) |
| SLC 0% | Downstream cross | -1.66 $[-4.50, +1.18]$ / $[-5.54, +2.22]$ ($P=1.0000$) | -1.66 $[-4.50, +1.18]$ ($P=1.0000$) | +0.93 $[-7.42, +9.27]$ / $[-10.48, +12.33]$ ($P=1.0000$) | +1.98 $[-9.84, +13.81]$ / $[-14.18, +18.15]$ ($P=0.5885$) |
| SLC 20% | Main affected | +0.00 $[+0.00, +0.00]$ / $[+0.00, +0.00]$ ($P=\text{—}$) | +0.00 $[+0.00, +0.00]$ ($P=\text{—}$) | -19.78 $[-63.47, +23.91]$ / $[-81.23, +41.68]$ ($P=1.0000$) | +51.75 $[-11.40, +114.90]$ / $[-37.08, +140.57]$ ($P=0.2276$) |
| SLC 20% | Main opposing | +0.00 $[+0.00, +0.00]$ / $[+0.00, +0.00]$ ($P=\text{—}$) | +0.00 $[+0.00, +0.00]$ ($P=\text{—}$) | -13.16 $[-45.94, +19.62]$ / $[-59.26, +32.95]$ ($P=1.0000$) | +40.71 $[-4.65, +86.07]$ / $[-23.09, +104.51]$ ($P=0.1289$) |
| SLC 20% | Critical cross | +0.00 $[+0.00, +0.00]$ / $[+0.00, +0.00]$ ($P=\text{—}$) | +0.00 $[+0.00, +0.00]$ ($P=\text{—}$) | -5.52 $[-15.71, +4.68]$ / $[-19.85, +8.82]$ ($P=1.0000$) | +14.60 $[-1.43, +30.63]$ / $[-7.95, +37.15]$ ($P=0.1479$) |
| SLC 20% | Upstream cross | +0.00 $[+0.00, +0.00]$ / $[+0.00, +0.00]$ ($P=\text{—}$) | +0.00 $[+0.00, +0.00]$ ($P=\text{—}$) | -8.21 $[-29.29, +12.87]$ / $[-37.86, +21.44]$ ($P=1.0000$) | +24.41 $[-4.17, +52.99]$ / $[-15.79, +64.61]$ ($P=0.1479$) |
| SLC 20% | Downstream cross | +0.00 $[+0.00, +0.00]$ / $[+0.00, +0.00]$ ($P=\text{—}$) | +0.00 $[+0.00, +0.00]$ ($P=\text{—}$) | -5.85 $[-16.18, +4.49]$ / $[-20.39, +8.69]$ ($P=1.0000$) | +10.27 $[-4.20, +24.74]$ / $[-10.08, +30.62]$ ($P=0.2276$) |
| SLC 20% | Bypass diverted | +0.00 $[+0.00, +0.00]$ / $[+0.00, +0.00]$ ($P=\text{—}$) | +0.00 $[+0.00, +0.00]$ ($P=\text{—}$) | -1.99 $[-5.36, +1.39]$ / $[-6.74, +2.76]$ ($P=0.8848$) | +1.79 $[-2.36, +5.94]$ / $[-4.05, +7.63]$ ($P=0.3300$) |

### Table S18d | Pre-registered unseen 40-history out-of-sample transfer and imperfect-sensor stress test (Barcelona 0% bypass + noisy sensor, and Barcelona 20% real-OSM bypass; frozen 0%-bypass model, zero refitting)

Pre-registered and cryptographically frozen prior to dispatch (19 December 2026, 09:25 UTC; 20 unseen 4-shift histories per stratum, trajectory IDs 21–40, disjoint seed offsets 97,100 and 97,600; 1,040 unseen 5,400-s shifts + 646 true online continuation branch replays; 0 collisions, 0 teleports, 0 safety violations; fork parity $\max|\Delta\hat{p}| = 0.0$). Both unseen regimes reuse the frozen Barcelona 0%-bypass logistic model and calibration pools with zero refitting: (i) **Unseen 0% bypass** tests both exact gating ($G$), cancel-only ($B$), and **noisy-sensor gating** ($G_{\mathrm{noisy}}$, 5-s reporting lag, 10% false-negative miss rate on detectable hits, 2% false-positive trigger on non-detectable $\{1\}$ alerts); and (ii) **Unseen 20% real-OSM bypass** reroutes 20% of arterial demand along the real parallel OSM corridor (Carrer de Rosselló) without refitting the 0%-bypass classifier or changing gating parameters.

| Unseen OOS stratum | Contrast / arm | Mean [$t_{19}$ 95% CI] | $P_{\mathrm{W}}$ ($+/-/0$) | Fieller recovery / Diagnostics |
|---|---|---|---|---|
| BCN unseen 0% bypass ($n=20$) | Uncond. probing − Censored ($P - C$) | +17.37 $[+8.78, +25.95]$ | $P=1.221 \times 10^{-4}$ (14/0/6) | 43 realized probes |
| BCN unseen 0% bypass ($n=20$) | **Gated − Uncond. probing ($G - P$)** | -10.70 $[-16.86, -4.54]$ | $P=6.104 \times 10^{-4}$ (1/13/6) | Recovery 61.6% $[39.1\%, 85.8\%]$; 33 cancelled (2 lagged-guard sat.) |
| BCN unseen 0% bypass ($n=20$) | Cancel-only − Uncond. probing ($B - P$) | -10.70 $[-16.86, -4.54]$ | $P=6.104 \times 10^{-4}$ (1/13/6) | Feedback residual $G-B=+0.00$ |
| BCN unseen 0% bypass ($n=20$) | Gated − Censored ($G - C$) | +6.67 $[+1.70, +11.64]$ | $P=0.0078$ (8/0/12) | True online $\pi_{>i}^{\mathrm{online}}$ neg. cov. 6/6 |
| BCN unseen 0% bypass ($n=20$) | Gated − Always meter ($G - A$) | +52.99 $[+37.23, +68.75]$ | $P=1.907 \times 10^{-6}$ (20/0/0) | G vs Fixed $F$: -52.20 veh-h/shift |
| BCN unseen 0% bypass ($n=20$) | **Noisy-sensor gated − Uncond. ($G_{\mathrm{noisy}} - P$)** | -8.82 $[-14.67, -2.97]$ | $P=8.545 \times 10^{-4}$ (1/13/6) | Recovery 50.8% $[24.9\%, 76.7\%]$; $G_{\mathrm{noisy}}-G=+1.88$; 28 cancelled (140 TP / 14 lag-FN / 14 FN / 31 TN / 0 FP w/ $y=0$) |
| BCN unseen 20% OSM bypass ($n=20$) | Uncond. probing − Censored ($P - C$) | +9.70 $[+4.71, +14.69]$ | $P=7.629 \times 10^{-6}$ (18/0/2) | 44 realized probes |
| BCN unseen 20% OSM bypass ($n=20$) | **Gated − Uncond. probing ($G - P$)** | -6.49 $[-9.81, -3.17]$ | $P=5.341 \times 10^{-5}$ (1/17/2) | Recovery 66.9% $[48.3\%, 93.1\%]$; 34 cancelled (7 lagged-guard sat.) |
| BCN unseen 20% OSM bypass ($n=20$) | Cancel-only − Uncond. probing ($B - P$) | -6.49 $[-9.81, -3.17]$ | $P=5.341 \times 10^{-5}$ (1/17/2) | Feedback residual $G-B=+0.00$ |
| BCN unseen 20% OSM bypass ($n=20$) | Gated − Censored ($G - C$) | +3.21 $[+0.41, +6.01]$ | $P=0.0547$ (6/3/11) | True online $\pi_{>i}^{\mathrm{online}}$ neg. cov. 6/6 |
| BCN unseen 20% OSM bypass ($n=20$) | Gated − Always meter ($G - A$) | +31.12 $[+22.86, +39.38]$ | $P=1.907 \times 10^{-6}$ (20/0/0) | G vs Fixed $F$: -37.95 veh-h/shift |

### Table S18e | Unseen out-of-sample approach-level paired contrasts ($G - P$, $G - A$, and $G_{\mathrm{noisy}} - P$; full-class Bonferroni simultaneous 95% CIs & Holm $P$, veh-h/shift)

| Unseen stratum | Approach | $G - P$ [marg. / sim. CI] ($P_{\mathrm{Holm}}$) | $G - A$ [marg. / sim. CI] ($P_{\mathrm{Holm}}$) | $G_{\mathrm{noisy}} - P$ [marg. / sim. CI] ($P_{\mathrm{Holm}}$) |
|---|---|---|---|---|
| BCN unseen 0% bypass ($n=20$) | Main affected | -3.58 $[-6.77, -0.40]$ / $[-7.79, +0.62]$ ($P=0.1058$) | +26.79 $[+19.55, +34.03]$ / $[+17.25, +36.34]$ ($P=2.861 \times 10^{-5}$) | -2.38 $[-5.26, +0.50]$ / $[-6.17, +1.42]$ ($P=0.3120$) |
| BCN unseen 0% bypass ($n=20$) | Critical cross | -4.07 $[-6.25, -1.89]$ / $[-6.95, -1.20]$ ($P=0.0024$) | +21.27 $[+13.15, +29.39]$ / $[+10.57, +31.97]$ ($P=7.629 \times 10^{-6}$) | -3.50 $[-5.64, -1.35]$ / $[-6.32, -0.67]$ ($P=0.0034$) |
| BCN unseen 0% bypass ($n=20$) | Upstream cross | -3.05 $[-6.61, +0.52]$ / $[-7.75, +1.66]$ ($P=0.2378$) | +4.93 $[+2.66, +7.19]$ / $[+1.95, +7.91]$ ($P=9.651 \times 10^{-4}$) | -2.94 $[-6.48, +0.59]$ / $[-7.60, +1.72]$ ($P=0.3120$) |
| BCN unseen 0% bypass ($n=20$) | Downstream cross | +0.0003 $[-0.0020, +0.0026]$ / $[-0.0027, +0.0033]$ ($P=0.7148$) | +0.0003 $[-0.0026, +0.0032]$ / $[-0.0035, +0.0041]$ ($P=0.8124$) | -0.0001 $[-0.0022, +0.0019]$ / $[-0.0029, +0.0026]$ ($P=0.9515$) |
| BCN unseen 20% OSM bypass ($n=20$) | Main affected | -2.17 $[-3.84, -0.51]$ / $[-4.46, +0.11]$ ($P=0.0637$) | +14.72 $[+9.89, +19.54]$ / $[+8.12, +21.31]$ ($P=2.289 \times 10^{-5}$) | — |
| BCN unseen 20% OSM bypass ($n=20$) | Critical cross | -3.82 $[-6.02, -1.61]$ / $[-6.83, -0.80]$ ($P=7.248 \times 10^{-4}$) | +12.65 $[+8.45, +16.85]$ / $[+6.91, +18.40]$ ($P=9.537 \times 10^{-6}$) | — |
| BCN unseen 20% OSM bypass ($n=20$) | Upstream cross | -0.72 $[-2.30, +0.86]$ / $[-2.88, +1.44]$ ($P=0.2443$) | +3.89 $[+2.43, +5.35]$ / $[+1.89, +5.88]$ ($P=5.722 \times 10^{-5}$) | — |
| BCN unseen 20% OSM bypass ($n=20$) | Downstream cross | +0.0032 $[+0.0000, +0.0064]$ / $[-0.0012, +0.0076]$ ($P=0.2443$) | +0.0021 $[-0.0012, +0.0054]$ / $[-0.0024, +0.0066]$ ($P=0.5222$) | — |
| BCN unseen 20% OSM bypass ($n=20$) | Bypass diverted | +0.22 $[-0.10, +0.53]$ / $[-0.21, +0.65]$ ($P=0.2443$) | -0.14 $[-0.63, +0.35]$ / $[-0.82, +0.53]$ ($P=0.7841$) | — |

## Supplementary Note 6: Global 40-city OpenStreetMap spacing context

These static street-network measurements provide geometric boundary context across 40 urban cores ($4.0 \times 4.0$ km local equirectangular $\cos(\mathrm{lat})$ projection, motorway and ramp links excluded, 40–1,500 m length truncation); they are not 40-city microscopic control validations. Across all 40 networks (132,590 arterial segments, of which **103,929 [78.38%]** carry legal one-way or roundabout directionality), boundary clipping executes 2,398 endpoint operations on **2,393** unique arterial segments. When tracing legally directed signal-to-signal chains under OSM `oneway` travel legality, the $\le 45^\circ$ deflection rule is enforced **at multi-successor branching nodes**, whereas single-successor geometric bends continue along the unique outgoing segment. This yields **14,204** ordered directed signal-to-signal links across **40/40** cities (city median **162.1 m**, pooled **137.1 m**; counts $<140$ / $140\text{–}260$ / $\ge 260$ m: $12 / 23 / 5$), compared with 11,761 undirected geometric chains (city median 164.8 m). Collapsing redundant degree-2 geometry vertices before evaluating cluster-induced weakly connected components (WCC) reduces extra components by **84.8%** from **5,941** (unsimplified vertex-induced diagnostic) to **902** (simplified Boeing WCC), closely matching the **911** components produced by the 40-m full-graph path rule (difference: 9 components, or 0.99%). Neither metric certifies physical grade-separated overpasses.

![FigS1](figures_v25/FigS1_osm40.pdf)
**Supplementary Fig. S1 | Global 40-city OpenStreetMap arterial spacing and graph-simplification context.** **a**, Spatial distribution of 40 sampled $4 \times 4$ km urban cores colored by median major-arterial spacing ($L_{\mathrm{major}}$); navy halos mark the three simulated corridors (Salt Lake City, Paris and Barcelona). **b**, Sensitivity of city median spacing to intersection definition across a **20-city display subset selected for readability** (complete 40-city values across all four spacing scales are tabulated in Supplementary Table S19 and exported as `global_40_*` series in `Source_Data_FigS1_osm40.csv` alongside the 20-city panel-b series): all arterial crossings ($L_{\mathrm{all}}$), unbranched signal links ($L_{\mathrm{sig}}$), legally one-way-directed signal chains ($L_{\mathrm{sig,dir}}$, 14,204 ordered links across all 40 cities, city median 162.1 m), and major crossings ($L_{\mathrm{major}}$). **c**, Top: collapsing redundant degree-2 vertices cuts extra cluster-induced WCC components from 5,941 to 902 (−84.8%), aligning with the 40-m full-graph path rule (911). Bottom: equal-weighted regional city shares across descriptive spacing bins ($<140$, $140\text{–}260$, $\ge 260$ m).

### Table S19 | Complete 40-city quad-scale spacing, one-way share and WCC consolidation audit

| City | Region | $L_{\mathrm{all}}$ (m) | $L_{\mathrm{sig}}$ (m) | $L_{\mathrm{sig,dir}}$ (m, $n$) | $L_{\mathrm{major}}$ (m) | Oneway % | Path-40 | Simp. WCC | Raw WCC |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|
| Salt Lake City | North America | 219.5 | 220.9 | 221.2 (263) | 473.2 | 59.5% | 3 | 3 | 105 |
| New York | North America | 80.0 | 80.0 | 80.4 (1088) | 200.0 | 87.8% | 29 | 29 | 170 |
| Chicago | North America | 124.5 | 126.4 | 130.1 (862) | 137.9 | 72.3% | 22 | 22 | 161 |
| Los Angeles | North America | 176.6 | 201.7 | 201.7 (409) | 458.1 | 5.7% | 1 | 1 | 18 |
| Phoenix | North America | 200.7 | 223.9 | 231.8 (175) | 323.1 | 55.3% | 21 | 21 | 32 |
| Houston | North America | 101.1 | 101.3 | 101.6 (477) | 102.2 | 81.8% | 2 | 2 | 126 |
| Toronto | North America | 180.8 | 190.3 | 189.7 (548) | 293.7 | 37.4% | 2 | 2 | 53 |
| San Francisco | North America | 132.7 | 136.7 | 139.1 (731) | 192.8 | 80.0% | 34 | 32 | 122 |
| Atlanta | North America | 156.1 | 166.4 | 172.8 (268) | 190.1 | 46.6% | 4 | 4 | 14 |
| Boston | North America | 126.9 | 135.1 | 142.5 (735) | 154.5 | 71.7% | 20 | 20 | 467 |
| Paris | Europe | 107.2 | 110.8 | 113.1 (475) | 181.9 | 66.5% | 17 | 17 | 154 |
| Barcelona | Europe | 108.2 | 129.4 | 127.4 (560) | 185.6 | 92.1% | 28 | 28 | 233 |
| London | Europe | 95.1 | 96.8 | 92.2 (662) | 145.5 | 62.1% | 31 | 31 | 594 |
| Berlin | Europe | 149.7 | 144.4 | 165.3 (302) | 269.7 | 76.9% | 20 | 20 | 223 |
| Madrid | Europe | 126.8 | 121.3 | 115.4 (365) | 273.1 | 92.4% | 60 | 60 | 223 |
| Rome | Europe | 128.2 | 156.8 | 162.1 (113) | 152.7 | 90.2% | 14 | 13 | 113 |
| Amsterdam | Europe | 143.0 | 218.0 | 228.8 (121) | 168.4 | 86.0% | 8 | 9 | 106 |
| Milan | Europe | 140.9 | 138.4 | 162.2 (205) | 181.5 | 89.9% | 24 | 24 | 165 |
| Munich | Europe | 179.9 | 194.3 | 206.8 (303) | 312.6 | 72.5% | 11 | 9 | 182 |
| Vienna | Europe | 130.9 | 144.2 | 150.7 (357) | 169.9 | 85.9% | 15 | 15 | 229 |
| Tokyo | Asia | 127.9 | 135.7 | 146.1 (595) | 225.8 | 92.8% | 65 | 63 | 237 |
| Seoul | Asia | 452.7 | 591.0 | 720.1 (25) | 595.4 | 72.2% | 2 | 2 | 17 |
| Beijing | Asia | 262.9 | 380.6 | 362.2 (40) | 339.7 | 98.8% | 8 | 8 | 24 |
| Shanghai | Asia | 190.5 | 189.5 | 208.4 (267) | 311.5 | 80.2% | 29 | 29 | 41 |
| Singapore | Asia | 195.1 | 215.8 | 233.9 (242) | 228.5 | 99.0% | 10 | 10 | 18 |
| Hong Kong | Asia | 129.3 | 133.1 | 179.9 (130) | 170.9 | 70.7% | 17 | 17 | 131 |
| Taipei | Asia | 162.4 | 169.1 | 168.0 (423) | 401.5 | 95.6% | 63 | 67 | 188 |
| Osaka | Asia | 110.9 | 122.2 | 125.3 (670) | 372.2 | 76.0% | 57 | 55 | 126 |
| Bangkok | Asia | 321.8 | 444.5 | 620.0 (33) | 324.4 | 88.6% | 14 | 13 | 28 |
| Shenzhen | Asia | 213.4 | 228.4 | 260.9 (132) | 461.7 | 98.9% | 14 | 14 | 115 |
| Mexico City | Latin America | 153.5 | 149.9 | 157.1 (320) | 281.0 | 98.3% | 57 | 57 | 128 |
| Buenos Aires | Latin America | 124.3 | 127.6 | 128.3 (493) | 177.0 | 85.1% | 18 | 18 | 57 |
| São Paulo | Latin America | 137.1 | 143.6 | 143.6 (389) | 332.5 | 84.6% | 64 | 64 | 108 |
| Bogotá | Latin America | 149.6 | 147.4 | 164.9 (265) | 446.6 | 97.1% | 24 | 24 | 203 |
| Cairo | Africa | 184.3 | 179.9 | 204.2 (24) | 277.3 | 96.0% | 6 | 5 | 36 |
| Nairobi | Africa | 236.4 | NA | 78.8 (4) | 279.9 | 91.7% | 1 | 1 | 69 |
| Johannesburg | Africa | 265.0 | 261.9 | 261.9 (72) | 1022.2 | 100.0% | 21 | 21 | 24 |
| Melbourne | Oceania | 113.0 | 130.0 | 161.1 (417) | 198.0 | 93.9% | 52 | 50 | 423 |
| Sydney | Oceania | 120.7 | 125.1 | 125.1 (329) | 187.7 | 69.7% | 13 | 13 | 222 |
| Auckland | Oceania | 137.5 | 141.0 | 154.8 (315) | 211.2 | 43.9% | 10 | 9 | 256 |

## Supplementary Note 7: Additional sensitivity benchmarks and simulation safety summary

1. **Earlier one-sided 40-shift sensitivity (720 runs, 0 collisions):** Applies a one-sided negative-exclusion update ($\alpha_{0,\mathrm{live}} \in [0.005, 0.50]$, $\gamma = 0.02$, updated only on matured un-metered $Y=0$ events across 3 non-overlapping blockages per 90-min shift). Under 0%-bypass directional soft hold, live triggering changed delay by $-164.54$ veh-h/shift (95% CI $[-334.60, -30.52]$, $-18.4\%$) vs Always-Meter $-107.49$ ($[-366.29, +157.06]$). At 20% bypass, live triggering gave $-134.67$ ($[-309.29, -6.99]$, $-14.5\%$) vs Always-Meter $-236.94$ ($[-531.97, +54.45]$).
2. **Exogenous-alert multi-event stress test (1,000 runs):** Samples exogenous confusion labels from the California archive without same-clock local feature prediction (100 paired 90-min shifts $\times$ 5 triggers $\times$ 2 bypass levels). Expressed strictly per shift: 20%-bypass fixed hold $-11.38$ veh-h/shift (95% CI $[-67.62, +43.51]$; $-3.79$ veh-h/alert) versus 0%-bypass $+42.46$ ($[+2.39, +111.16]$).
3. **Exploratory Barcelona severe-saturation threshold note:** On the 1,874.9 veh h$^{-1}$ Barcelona catalog, 95% of test episodes crossed $\rho_{\mathrm{crit}} \ge 0.65$; using the training-split 70th percentile ($\rho_{\mathrm{crit}} \ge 0.9737$) yielded exploratory single-event test AUROC 0.7359. Table S7a instead evaluates the unadjusted physical queue-extension endpoint across all three cities.
4. **Experimental composition and diagnostic column definitions:** Table S4b's Paris Rue Danton sensitivity comprises **800** completed Eclipse SUMO 1.25.0 simulations (**240** fixed-timing baselines [40 per-seed + 200 per-event, matching prior baselines to 0.0 veh-h] + **560** pressure runs [160 fixed 360-s + 400 static 100-event], with zero teleports, zero colliding-vehicle steps, and zero signal-safety violations; complete scheduler queue records are archived separately in the repository provenance manifest). In Table S15, the final diagnostic column `Reload != pi_0` counts alerted slots whose earlier unseeded serialized state-reload replay differed from the exact common-prefix fixed-holdout $\pi_0$ replay.

### Table S20 | Summary of primary simulation suites and same-seed counterfactual replay evaluations

Across all suites below, vehicles are never teleported (`time-to-teleport = -1`) and minimum/maximum green and intergreen constraints are enforced inside the controller at every 1-s step. The collision column reports **summed per-second colliding-vehicle steps** across the simulation horizon (6 + 4 = 10 summed vehicle-steps across static single-event suites, **not** 10 independent physical crashes). Primary trajectory suites (top block, **13,992** cumulative runs across developmental and pre-specified stages, plus 1,000 auxiliary stress-test runs) are kept strictly separate from same-seed counterfactual and sensitivity re-evaluations (bottom block) so run counts are never double-counted. Truncated same-seed replay audits report zero colliding-vehicle steps/violations strictly over their simulated horizon and do not extrapolate beyond unsimulated intervals. Run provenance records and archive digests are deposited separately in the repository documentation.

| Suite | Role | Runs / replays | Teleports | Colliding-veh. steps | Signal-safety violations |
|---|---|---:|---:|---:|---:|
| Pressure & break-even precision (3 cities) | Primary static | 1,600 | 0 | 6 | 0 |
| Salt Lake City same-clock replay ($n=200$) | Primary static | 3,100 | 0 | 4 | 0 |
| Paris & Barcelona same-clock transfer + core 360-s | Primary static | 3,120 | 0 | 0 | 0 |
| Barcelona single-factor $2\times 2$ factorial | Primary static | 800 | 0 | 0 | 0 |
| 3-city local contact & 4 sensing tiers | Primary static | 720 | 0 | 0 | 0 |
| Developmental 2-sided shifts ($n=6$ histories) | Developmental | 1,152 | 0 | 0 | 0 |
| Pre-specified queue-extension calibration | Pre-specified | 1,100 | 0 | 0 | 0 |
| Pre-specified continuous shifts ($n=20$ histories) | Pre-specified | 1,680 | 0 | 0 | 0 |
| Earlier one-sided 40-shift sensitivity | Sensitivity | 720 | 0 | 0 | 0 |
| **Primary total (excl. exogenous stress test)** | — | **13,992** | **0** | **10** | **0** |
| Exogenous-alert stress test | Auxiliary | 1,000 | 0 | 0 | 0 |
| *Restoration fidelity verification (9 forks, 5 rollouts each)* | *Same-seed audit* | *45* | *0* | *0* | *0* |
| *Same-lane & blockage-span endpoint sensitivity* | *Same-seed audit* | *600* | *0* | *0* | *0* |
| *Homogeneous 3-world common-prefix replays ($\pi_0 + \pi_{>i}$)* | *Same-seed counterf.* | *3,388* | *0* | *0* | *0* |
| *Exact 5,400-s hybrid-policy telescoping runs* | *Same-seed counterf.* | *276* | *0* | *0* | *0* |
| *Expanded 9-fork state-restoration verification (TLS/ctrl/tails)* | *Same-seed audit* | *45* | *0* | *0* | *0* |
| *Through-lane check (lane-pooled sensitivity check)* | *Same-seed audit* | *600* | *0* | *0* | *0* |
| *Common-definition $J(h)$ & spatial-queue replays* | *Same-seed counterf.* | *256* | *0* | *0* | *0* |
| *Strict through-tracks-only & internal-link endpoint audit* | *Same-seed audit* | *600* | *0* | *0* | *0* |
| *Paris Rue Danton movement-definition sensitivity (Table S4b)* | *Same-seed audit* | *800* | *0* | *0* | *0* |
| *Barcelona exact 4×3 approach-by-cohort & signal-offset audit (Table S16g)* | *Same-seed audit* | *74* | *0* | *0* | *0* |
| *Closed-loop pre-actuation-gated conditional probing (initial 2 arms)* | *Same-seed counterf.* | *480 (+1,176 br.)* | *0* | *0* | *0* |
| *Closed-loop cancel-only decomposition & true online continuation (4 arms, Table S18b)* | *Same-seed counterf.* | *960 (+1,855 br.)* | *0* | *0* | *0* |
| *Pre-registered unseen 40-history OOS transfer & noisy-sensor test (Table S18d)* | *Unseen OOS* | *1,040 (+646 br.)* | *0* | *0* | *0* |
