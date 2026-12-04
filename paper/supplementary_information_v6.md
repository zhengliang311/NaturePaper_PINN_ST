# Supplementary Information: Upstream spillback after road reopening and storage-aware signal control

## Supplementary Note 1: Machine-checked Lean 4 proofs and controller algorithms

All analytical propositions in the main text are formalized and machine-verified without external axioms or unproven lemmas in Lean 4 (v4.36.0; `formal_proofs/CascadeWaveTheorems.lean`, exiting with status `0` and zero warnings) using exact integer cross-multiplication (`req`, `rlt`, `rle`) over positive denominators.

### Theorem 1: Two-front intersection, strict open-interval reach and grazing separation

Let $s > 0$ denote the upstream queue-growth shock speed, $w > s$ the post-reopening backward release wave speed, $\Delta > 0$ the bottleneck restriction duration, and $L > 0$ the distance to the upstream junction. Define dimensionless queue extent $\Phi = s\Delta / L$ and wave-memory index $\Psi = \Phi / (1 - s/w)$.

1. **Theorem 1a (Two-front meeting identity; crediting Taylor et al. [18] Eq. 10).** At catch-up time $t^* = \Delta + s\Delta / (w - s) = w\Delta / (w - s)$, the growing queue tail $s t^*$ and the post-reopening release front $w(t^* - \Delta)$ coincide identically at $x^* = s w \Delta / (w - s)$ (`theorem_1a_two_front_exact_meeting`).
2. **Theorem 1b (Strict positive contact versus zero-measure grazing).** First arrival at $L$ occurs at $t_{\mathrm{arr}} = L/s$ and release arrival at $t_{\mathrm{rel}} = \Delta + L/w$, yielding contact duration $\tau_{\mathrm{obs}} = t_{\mathrm{rel}} - t_{\mathrm{arr}} = [s w \Delta - L(w - s)] / (s w)$. Under the strict open interval $1 - s/w < \Phi < 1$ (equivalently $s\Delta < L$ and $L(w - s) < s w \Delta$), both the post-reopening arrival lag $L/s - \Delta > 0$ and the obstruction duration $\tau_{\mathrm{obs}} > 0$ are strictly positive (`theorem_1b_open_contact_positive_duration`). At exact lower-boundary equality $\Phi = 1 - s/w$, $\tau_{\mathrm{obs}} = 0$ identically (zero-measure grazing) and the first-arrival lag equals the two-front catch-up lag $s\Delta / (w - s)$ (`theorem_1b_grazing_equality_zero_duration`).
3. **Theorem 1c (Lag ordering).** Across the post-reopening shadow band $s\Delta < L$ and $L(w - s) \le s w \Delta$, the first-arrival lag obeys $0 < L/s - \Delta \le s\Delta / (w - s)$ (`theorem_1c_lag_ordering`).

### Theorem 2: Signal-averaged secant release speed and demand-coupled non-monotonicity

Under a triangular fundamental diagram with free-flow speed $v_f > 0$, backward wave speed $w > 0$, jam density $k_j > 0$, capacity $Q_{\mathrm{cap}} = v_f w k_j / (v_f + w)$ and effective green ratio $0 < \gamma < 1$, joining $(k_j, 0)$ to the cycle-averaged service point $(\gamma Q_{\mathrm{cap}} / v_f,\, \gamma Q_{\mathrm{cap}})$ gives the exact secant release speed:

$$
\bar{w}_{\mathrm{sec}}(\gamma) = \frac{\gamma w}{1 + (1 - \gamma)\,w / v_f}.
$$

1. **Theorem 2a (Strict deficit below linear scaling).** Because $(1 - \gamma) w > 0$, $\bar{w}_{\mathrm{sec}}(\gamma) < \gamma w$ strictly for all $v_f > 0$, $w > 0$, and $0 < \gamma < 1$ (`theorem_2a_secant_strictly_below_linear`).
2. **Theorem 2b (Exact rational corner evaluation).** For $w = 5\text{ m s}^{-1}$, $v_f \in [15, 18]\text{ m s}^{-1}$ and $\gamma \in [0.46, 0.56]$, the lower corner $(v_f = 15, \gamma = 46/100)$ equals $115/59 \in (1.9491, 1.9492)\text{ m s}^{-1}$ and the upper corner $(v_f = 18, \gamma = 56/100)$ equals $252/101 \in (2.4950, 2.4951)\text{ m s}^{-1}$ (`theorem_2b_exact_secant_corner_bounds`).
3. **Theorem 2c (Exact non-monotonicity counterexample).** Set $v_f = 15\text{ m s}^{-1}$, $w = 5\text{ m s}^{-1}$, $k_j = 1\text{ veh m}^{-1}$ ($Q_{\mathrm{cap}} = 15/4$), bottleneck discharge $q_i = Q_{\mathrm{cap}}/2 = 15/8$, and demand-coupled arrival $q_0(\gamma) = (4/5)\gamma Q_{\mathrm{cap}} = 3\gamma$. Both operating points satisfy $q_i < q_0(\gamma) < \gamma Q_{\mathrm{cap}}$. At $\gamma = 1$, $s = 45/17$, $\bar{w}_{\mathrm{sec}} = 5$, and $s/\bar{w}_{\mathrm{sec}} = 9/17 \approx 0.5294$. Lowering $\gamma$ to $0.65$ gives $q_0 = 39/20$, $s = 5/33$, $\bar{w}_{\mathrm{sec}} = 195/67 \approx 2.9104$, and $s/\bar{w}_{\mathrm{sec}} = 67/1287 \approx 0.0521 < 9/17$ (`theorem_2c_green_ratio_non_monotonicity_counterexample`). Thus lower green ratios do not universally widen the dimensionless shadow band under demand coupling.

### Theorem 3 and Theorem 4: Horizon-inversion condition, exact conservation and finite storage

1. **Theorem 3 (Observability horizon contraction).** Scaled by $s > 0$, actionable lead time is $\Lambda_{\mathrm{scaled}} = L - [L_{\mathrm{det}} + s(\Delta t_{\mathrm{agg}} + \tau_{\mathrm{rep}} + \tau_{\mathrm{exec}})]$. Any non-negative increase in detector offset $L_{\mathrm{det}}$, aggregation interval $\Delta t_{\mathrm{agg}}$, reporting delay $\tau_{\mathrm{rep}}$ or execution lag $\tau_{\mathrm{exec}}$ monotonically reduces actionable lead time (`theorem_3_horizon_inversion_monotone`).
2. **Theorem 4a (Exact attempted-demand vehicle conservation).** For cumulative attempted arrivals $A$, admitted inflows $N_{\mathrm{in}}$ and completed exits $N_{\mathrm{out}}$, external unentered vehicles $Q_{\mathrm{ext}} = A - N_{\mathrm{in}}$ and network inventory $I = N_{\mathrm{in}} - N_{\mathrm{out}}$ satisfy $Q_{\mathrm{ext}} + I + N_{\mathrm{out}} = A$ identically (`theorem_4a_exact_vehicle_conservation`).
3. **Theorem 4b (Finite-storage upstream holding boundary).** Restricting upstream outflow to $c_{\mathrm{hold}} < q_{\mathrm{up}}$ over holding duration $H_{\mathrm{hold}} > 0$ from initial inventory $I_0$ avoids upstream storage overflow if and only if $(q_{\mathrm{up}} - c_{\mathrm{hold}}) H_{\mathrm{hold}} \le K_{\mathrm{up}} - I_0$; exceeding $K_{\mathrm{up}} - I_0$ produces a strictly positive overflow deficit (`theorem_4b_upstream_storage_phase_boundary`).

### Code-synchronized equal-action-space controller algorithms

All seven primary controllers in Stage R3 read exclusively from an identical $\tau$-second delayed telemetry ring buffer `obs` and write symmetric legal splits $(g_{\mathrm{main}}, g_{\mathrm{cross}})$ with $g_{\mathrm{main}} + g_{\mathrm{cross}} = G_{\mathrm{tot}}$ and $g_{\mathrm{main}}, g_{\mathrm{cross}} \ge g_{\mathrm{min}}$ over the identical three-signal control zone (`local_tls`, 1-hop upstream `meter_1hop`, 2-hop upstream `meter_2hop`), enforced with NEMA-safe yellow ($3\text{ s}$) and all-red ($2\text{ s}$) clearance transitions.

**Algorithm S1: Capacity-Aware Max-Pressure (`CA_MP_Gregoire`, Gregoire et al. [44])**

1. Read delayed zone counts $(q_{\mathrm{aff}}, K_{\mathrm{aff}}, q_{\mathrm{dn}}, K_{\mathrm{dn}}, \mathrm{occ}_{\mathrm{dn}}, q_{\mathrm{opp}}, q_{\mathrm{cr}}, K_{\mathrm{cr}})$ and saturation lane weights $(s_{\mathrm{aff}}, s_{\mathrm{opp}}, s_{\mathrm{cr}})$ at each zone signal $j$.
2. Compute finite-capacity downstream barrier factor: let $r_{\mathrm{dn}} = \min(0.99, q_{\mathrm{dn}} / K_{\mathrm{dn}})$; under active delayed incident flag at `local_tls`, scale effective capacity by $(1 - \mathrm{camp\_inc\_drop})$. Set convex barrier pressure weight $p_{\mathrm{dn}} = \min(3.5,\, \mathrm{camp\_alpha} \cdot [r_{\mathrm{dn}} / (1 - 0.85 r_{\mathrm{dn}})]^{\mathrm{camp\_gamma}})$ when congested, incorporating downstream occupancy $\mathrm{occ}_{\mathrm{dn}}$.
3. Compute saturation-weighted movement pressures $P_{\mathrm{main}} = s_{\mathrm{aff}} \max(0, q_{\mathrm{aff}} - p_{\mathrm{dn}} q_{\mathrm{dn}}) + s_{\mathrm{opp}} q_{\mathrm{opp}}$ and $P_{\mathrm{cr}} = s_{\mathrm{cr}} q_{\mathrm{cr}}$, blended with nominal progression prior $w_{\mathrm{nom}} = 4(s_{\mathrm{aff}} + s_{\mathrm{opp}} + s_{\mathrm{cr}})$: $f = (P_{\mathrm{main}} + w_{\mathrm{nom}} f_{\mathrm{nom}}) / (P_{\mathrm{main}} + P_{\mathrm{cr}} + w_{\mathrm{nom}})$.
4. Set $g_{\mathrm{main}} = \mathrm{clip}(\mathrm{round}(f G_{\mathrm{tot}}), g_{\mathrm{min}}, G_{\mathrm{tot}} - g_{\mathrm{min}})$ and $g_{\mathrm{cross}} = G_{\mathrm{tot}} - g_{\mathrm{main}}$.

**Algorithm S2: Storage-Aware Wave-Hold (`SA_WH`)**

1. Compute nominal wave-hold window $H_{\mathrm{sawh}} = \mathrm{round}(\mathrm{sawh\_hold\_scale} \cdot L_{\mathrm{crit}} / w)$.
2. Trigger active control when delayed `obs["inc_active"]` holds OR delayed post-clearance elapsed time satisfies $0 \le \mathrm{obs}[\text{"since\_clr"}] < H_{\mathrm{sawh}}$ AND delayed critical occupancy exceeds threshold.
3. Read delayed upstream guard occupancy $\mathrm{occ}_{\mathrm{up}}$ across upstream storage links. Compute smooth storage-protection relief factor $\alpha_{\mathrm{store}} = \mathrm{clip}((\mathrm{sawh\_occ\_hi} - \mathrm{occ}_{\mathrm{up}}) / \max(0.05, \mathrm{sawh\_occ\_hi} - \mathrm{sawh\_occ\_lo}),\, 0,\, 1)$.
4. At upstream metering junctions (`meter_1hop`, `meter_2hop`), interpolate green share linearly between floor $\mathrm{sawh\_min\_share}$ and nominal progression share $f_{\mathrm{nom}}$: $f = f_{\mathrm{nom}} - \alpha_{\mathrm{store}}(f_{\mathrm{nom}} - \mathrm{sawh\_min\_share})$, clamping $g_{\mathrm{main}} \in [g_{\mathrm{min}}, G_{\mathrm{tot}} - g_{\mathrm{min}}]$. As upstream occupancy rises toward $\mathrm{sawh\_occ\_hi}$, metering smoothly releases to prevent upstream storage overflow (Theorem 4b).

---

## Supplementary Note 2: Direct 0.1-second physical measurements and multi-city archive audits

### 2.1 USDOT NGSIM 0.1-second physical trajectories and fixed-point loop misclassification

Through-movement trajectories (`movement == 1`) from USDOT FHWA NGSIM [35] were evaluated at $0.5\text{ s}$ cadence on Peachtree Street (Atlanta; 5 consecutive signals, $873{,}887$ trajectory rows, $8$ directional links, $L \in [105.9, 131.8]\text{ m}$) and Lankershim Boulevard (Los Angeles; 4 consecutive signals, $1{,}607{,}319$ rows, $6$ directional links, $L \in [79.5, 170.2]\text{ m}$). Physical stop-line reopening $t_c$ was detected directly from discharge resumption after continuous stop-line standing periods ($\ge 15\text{ s}$), and contiguous standing queue tails (speed $< 2.0\text{ m s}^{-1}$, inter-vehicle gap $\le 20\text{ m}$) were measured continuously upstream.

| Corridor | Trajectory rows | Reopening episodes | Post-reopening growth $\ge 10\text{ m}$ | Median post-reopening growth (m) | Reached upstream junction | First reach after reopening | Median $s$ (IQR) ($\text{m s}^{-1}$) | Median $w$ (IQR) ($\text{m s}^{-1}$) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Peachtree St (Atlanta, 5 signals) | 873,887 | 32 | 17 (53.1%) | 22.6 | 0 | 0 | 0.624 (0.510–0.782; $n=11$) | 1.884 (1.157–3.374; $n=4$) |
| Lankershim Blvd (Los Angeles, 4 signals) | 1,607,319 | 44 | 8 (18.2%) | 31.4 | 13 | 1 (+16.5 s) | 0.719 (0.546–0.867; $n=9$) | 4.002 (2.147–6.963; $n=16$) |

On Lankershim section 3 southbound (direction 4, $L = 165.2\text{ m}$), a 27.5-second stop-line restriction left the contiguous physical queue tail at $108.4\text{ m}$ at physical green reopening $t_c$; the tail expanded by $+36.9\text{ m}$ to $145.3\text{ m}$ after reopening and crossed the upstream junction threshold $+16.5\text{ s}$ after $t_c$. Virtual fixed-point inductive loops ($6\text{ m}$ detection zone, occupancy $\ge 0.35$) evaluated directly against continuous physical spillback ground truth on Lankershim quantify point-sensor proxy error across aggregation intervals and offsets:

| Aggregation bin | Loop offset $L_{\mathrm{det}}$ | Total bins | True physical spillbacks | False-alarm rate (FPR) | Missed-spill rate (FNR) | Overall misclassification | Precision | Recall |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 s | 15 m | 832 | 79 | 66.14% | 8.86% | 60.70% | 12.63% | 91.14% |
| 10 s | 30 m | 832 | 79 | 55.11% | 0.00% | 49.88% | 15.99% | 100.00% |
| 10 s | 50 m | 832 | 79 | 44.09% | 5.06% | 40.38% | 18.43% | 94.94% |
| 30 s | 15 m | 271 | 39 | 64.66% | 5.13% | 56.09% | 19.79% | 94.87% |
| 30 s | 30 m | 271 | 39 | 53.45% | 0.00% | 45.76% | 23.93% | 100.00% |
| 30 s | 50 m | 271 | 39 | 39.66% | 0.00% | 33.95% | 29.77% | 100.00% |
| 60 s | 15 m | 132 | 27 | 70.48% | 3.70% | 56.82% | 26.00% | 96.30% |
| 60 s | 30 m | 132 | 27 | 56.19% | 0.00% | 44.70% | 31.40% | 100.00% |
| 60 s | 50 m | 132 | 27 | 38.10% | 0.00% | 30.30% | 40.30% | 100.00% |
| 300 s | 15 m | 12 | 6 | 100.00% | 0.00% | 50.00% | 50.00% | 100.00% |
| 300 s | 30 m | 12 | 6 | 83.33% | 0.00% | 41.67% | 54.55% | 100.00% |
| 300 s | 50 m | 12 | 6 | 83.33% | 0.00% | 41.67% | 54.55% | 100.00% |

### 2.2 UDOT Signal 7181 0.1-second hardware preemptions, cycles, four-model conservation and 10-signal aliasing

Parsing the binary OLE2/BIFF8 workbook `All Important tables.xls` (21 sheets, 30,606 unique strings) confirmed exact active May 2018 detector channel assignments across all ten corridor signals (`7076`, `7122`–`7129`, `7181`; $45.3$ million 0.1-second controller rows) and excluded superseded detector revisions. Signal 7181 logged 33 emergency preemption events (`EventCode 102` entry to `EventCode 104` termination, 62 directional approach checks across NB Phase 2 at $115.8\text{ m}$ and SB Phase 6 at $118.9\text{ m}$), producing 5 clean post-green first-reach shadows at the advance loop:

| Date | Approach ($L$) | Preemption duration (s) | Red duration (s) | Pre-event flow ($\text{veh s}^{-1}$) | Peak 5-s advance occ. | First reach after red (s) | Lag after green reopen (s) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2018-05-03 | SB Ph6 (118.9 m) | 20.8 | 40.9 | 0.456 | 0.64 | 126 | +85.1 |
| 2018-05-18 | NB Ph2 (115.8 m) | 18.8 | 106.2 | 0.239 | 0.60 | 203 | +96.8 |
| 2018-05-18 | SB Ph6 (118.9 m) | 41.9 | 128.1 | 0.144 | 1.00 | 146 | +17.9 |
| 2018-05-21 | SB Ph6 (118.9 m) | 13.9 | 146.0 | 0.222 | 0.74 | 208 | +62.0 |
| 2018-05-25 | NB Ph2 (115.8 m) | 19.9 | 145.4 | 0.194 | 0.92 | 182 | +36.6 |

Across all $4{,}280$ clean weekday peak 0.1-second red-to-green cycles at Signal 7181, classification by the analytical two-front criterion showed:

| Analytical regime | Clean cycles ($n$) | Advance-loop reach ($n$, %) | Post-green first reach ($n$, uncond. %) | Conditional post-green share | Median post-green lag (IQR, s) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Subcritical ($\Psi < 1$) | 3,654 | 283 (7.74%) | 133 (3.64%) | 47.00% | 19.0 (10.0–28.0) |
| Shadow wedge ($1 - s/w \le \Phi < 1$) | 625 | 83 (13.28%) | 33 (5.28%) | 39.76% | 33.0 (16.0–48.0) |
| Supercritical ($\Phi \ge 1$) | 1 | 0 (0.00%) | 0 (0.00%) | — | — |

In the four-model conservation comparison at Signal 7181 (early May $n = 28$ and late May $n = 18$ approach-days; identical 1-second advance arrivals and signal states), both native occupancy mappings and the unified stop-line zone-capacity operator confirm that pulse-resolved wave models cut 10-second RMSE by $>30\%$ with machine-precision vehicle conservation:

| Mapping operator | Model | Early May RMSE ($n=28$) | Early May $r$ | Early May vs cycle-avg | Late May RMSE ($n=18$) | Late May $r$ | Late May vs cycle-avg | Max mass error |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Unified zone-cap | 1-s Godunov CTM | 0.3835 | 0.5941 | $-31.70\%$ | 0.3594 | 0.6459 | $-34.61\%$ | $5.19 \times 10^{-10}$ |
| Unified zone-cap | Pulse Point-Queue | 0.3847 | 0.6122 | $-31.32\%$ | 0.3643 | 0.6518 | $-33.49\%$ | $6.13 \times 10^{-10}$ |
| Unified zone-cap | Spatial Newell-LTM | 0.3916 | 0.6084 | $-30.13\%$ | 0.3714 | 0.6469 | $-32.23\%$ | $0.00$ |
| Unified zone-cap | Cycle-Averaged | 0.5628 | 0.1968 | $0.00\%$ | 0.5510 | 0.1943 | $0.00\%$ | $1.89 \times 10^{-10}$ |
| Native mapping | 1-s Godunov CTM | 0.3261 | 0.6319 | $-38.34\%$ | 0.3069 | 0.6697 | $-40.57\%$ | $5.19 \times 10^{-10}$ |
| Native mapping | Pulse Point-Queue | 0.3738 | 0.6035 | $-29.32\%$ | 0.3561 | 0.6354 | $-31.04\%$ | $6.13 \times 10^{-10}$ |
| Native mapping | Spatial Newell-LTM | 0.3835 | 0.5967 | $-27.52\%$ | 0.3659 | 0.6279 | $-29.19\%$ | $0.00$ |
| Native mapping | Cycle-Averaged | 0.5305 | 0.2167 | $0.00\%$ | 0.5200 | 0.2164 | $0.00\%$ | $1.89 \times 10^{-10}$ |

Same-input temporal downsampling across all ten UDOT corridor signals ($n = 548$ channel-days) yielded saturation-peak retention means (95% bootstrap intervals): $10\text{ s}$: $100.0\%$; $30\text{ s}$: $69.61\%$ ($67.89\text{–}71.28\%$); $60\text{ s}$: $47.59\%$ ($45.46\text{–}49.84\%$); $300\text{ s}$: $11.93\%$ ($10.10\text{–}13.95\%$); $900\text{ s}$: $7.74\%$ ($6.17\text{–}9.61\%$); $3{,}600\text{ s}$: $4.75\%$ ($3.23\text{–}6.39\%$).

### 2.3 Songdo aerial coverage audit, Paris hourly causal audit and Austin Bluetooth null

1. **Songdo aerial trajectories [33].** Across all 21 legs in six drone sessions, local shock speeds were $s = 1.644\text{ m s}^{-1}$ (IQR $1.377\text{–}1.947$, range $1.060\text{–}5.534$, $n = 17$), $w = 2.386\text{ m s}^{-1}$ (IQR $2.335\text{–}2.810$, range $1.517\text{–}5.849$, $n = 10$), and $s/w = 0.678$ (IQR $0.604\text{–}0.807$, max $1.123$, $n = 10$). Inter-intersection distances are $258.7\text{ m}$ (A–B), $303.0\text{ m}$ (A–E) and $470.9\text{ m}$ (B–E), whereas camera fields span $\sim 190\text{ m}$ and pairwise temporal overlaps are only $60\text{ s}$ (A–B, AM3), $109\text{ s}$ (A–E, AM3), $66\text{ s}$ (A–B, AM4), $104\text{ s}$ (A–E, AM4) and $0\text{ s}$ across all three intersections simultaneously. Songdo is therefore used strictly for single-approach kinematics. (A separate archived Madrid Calle 30 sample contains December 2022 loop counts and 2025 incident logs with zero temporal overlap and was excluded.)
2. **Paris permanent hourly loops (`Europe/Paris` IANA time).** Across 110 days ($4{,}261$ raw closures clustered into $499$ independent components), strictly past-only rolling baselines (45-day lookback ending 24 h prior) yielded $N = 163$ real closures versus $149$ matched comparison dates: upstream congestion $38.65\%$ ($31.29\text{–}46.01\%$) versus $24.16\%$ ($17.45\text{–}30.87\%$, $1.60\times$), broad post-reopening congestion $20.86\%$ ($14.72\text{–}26.99\%$) versus $18.12\%$ ($12.08\text{–}24.16\%$), and narrow post-reopening $7.98\%$ versus $14.77\%$. Stratifying daytime closures (07:00–20:00, $n = 69$) raised propagation to $52.17\%$ (AUROC $\Psi = 0.6216$, $\Phi = 0.6343$ vs $\rho_0 = 0.5737$); overnight closures (21:00–06:00, $n = 94$) gave $28.72\%$ ($\Psi = 0.6799$ vs $\rho_0 = 0.6722$). For reference, full-archive baselines ($N = 203$ vs $191$) gave $33.99\%$ vs $16.75\%$ ($2.03\times$) and broad post-reopening $13.30\%$ vs $7.33\%$.
3. **Austin 15-minute Bluetooth travel times (`America/Chicago` IANA time).** Exact Union-Find clustering and full extended-window comparison exclusions across pooled 2019 months (May and October) yielded $223$ all-proximity matched pairs ($26.01\%$ vs $22.42\%$, Fisher $P = 0.44$; broad post-resolution $10.76\%$ vs $8.52\%$, $P = 0.52$) and $161$ strict unambiguous-direction matched pairs ($22.36\%$ vs $19.88\%$, $P = 0.68$; broad post-resolution $8.07\%$ vs $5.59\%$, $P = 0.51$). Low-demand March 2021 ($n = 33$ strict pairs, 6 DST-transition records handled cleanly in `America/Chicago`) showed $15.15\%$ vs $27.27\%$ ($P = 0.37$), confirming that 15-minute Bluetooth links lack both temporal resolution and statistical power to isolate post-reopening arterial shadows.

---

## Supplementary Note 3: Zero-leakage prospective California archive evaluation

### 3.1 Equal-window upstream congestion across four calendar months (prior-month baselines)

Every target month (`2023-05`, `2023-10`, `2024-05`, and unopened `2024-10`) used station-by-hour-of-week speed and occupancy baselines computed exclusively from the immediately preceding calendar month (`2023-04`, `2023-09`, `2024-04`, `2024-09`), frozen channel indices `[0, 1, 2]` inferred once from `2023-04`, exact Union-Find incident clustering, full extended-window comparison exclusions, and directly persisted equal-window onset `onset_min_dm` (rescuing 122 long-incident false negatives across the four months).

| Month (role) | Cohort | $N$ | Rescued long FNs | Upstream congestion (%) | Broad post-res. (%) | Narrow post-res. (%) | Strict $>\Delta$ (%) | Shadow wedge uncond. (%) | Shadow wedge cond. ($n_{\mathrm{prop}}$) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2023-05 (train) | Full real | 13,951 | 24 | 11.57 | 4.99 | 2.66 | 2.06 | 3.51 | 53.3% (45) |
| 2023-05 (train) | Matched real | 13,440 | 24 | 11.17 | 4.86 | 2.63 | 2.02 | 3.61 | 55.8% (43) |
| 2023-05 (train) | Comparison | 13,440 | 23 | 4.26 | 2.76 | 1.91 | 1.62 | 1.76 | 68.8% (16) |
| 2023-10 (cal) | Full real | 14,449 | 31 | 13.34 | 5.56 | 3.12 | 2.34 | 4.54 | 78.9% (38) |
| 2023-10 (cal) | Matched real | 13,831 | 28 | 12.73 | 5.41 | 3.04 | 2.26 | 4.36 | 80.0% (35) |
| 2023-10 (cal) | Comparison | 13,831 | 34 | 4.81 | 2.95 | 2.05 | 1.76 | 1.70 | 61.1% (18) |
| 2024-05 (val) | Full real | 14,151 | 32 | 13.10 | 5.71 | 3.02 | 2.30 | 4.01 | 62.5% (40) |
| 2024-05 (val) | Matched real | 13,649 | 29 | 12.62 | 5.53 | 2.92 | 2.20 | 3.95 | 61.5% (39) |
| 2024-05 (val) | Comparison | 13,649 | 39 | 4.89 | 2.90 | 1.98 | 1.75 | 2.41 | 93.8% (16) |
| 2024-10 (unopened) | Full real | 15,286 | 35 | 11.92 | 5.10 | 2.76 | 2.11 | 5.13 | 69.2% (52) |
| 2024-10 (unopened) | Matched real | 14,585 | 33 | 11.51 | 4.90 | 2.67 | 2.05 | 4.87 | 67.3% (49) |
| 2024-10 (unopened) | Comparison | 14,585 | 30 | 5.04 | 3.04 | 2.08 | 1.81 | 1.50 | 66.7% (15) |

### 3.2 Zero-leakage prospective 5-minute and 10-minute prediction ladders and hindsight decomposition

Causal feature extractors read strictly slots preceding $t_0 + \text{lead}$ with zero post-issue validity checks (verified bit-for-bit invariant under arbitrary corruption of all slots $\ge t_0 + \text{lead}$ in automated unit tests `tests/test_v6_zero_leakage_and_clock.py`). Models were fitted once on `2023-05`, frozen for calibration on `2023-10`, monitored on `2024-05`, and scored once on unopened `2024-10`.

| Lead | Information rung | Model family | Cal `2023-10` AUROC | Val `2024-05` AUROC | Unopened `2024-10` AUROC | Unopened `2024-10` Brier | Unopened `2024-10` ECE |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| 10 min | `Info-0` (geom + clock) | LogisticReg | 0.5861 | 0.5985 | 0.5867 | 0.0844 | — |
| 10 min | `Info-1` (+ pre flow) | LogisticReg | 0.6134 | 0.6243 | 0.6069 | 0.0840 | — |
| 10 min | `Info-2` (+ $S_0$ occ/spd, no type) | LogisticReg | 0.7069 | 0.7165 | 0.7071 | 0.0801 | 0.0084 |
| 10 min | `Info-2` (+ $S_0$ occ/spd, no type) | HistGB | 0.7393 | 0.7379 | 0.7434 | 0.0773 | 0.0061 |
| 10 min | `Info-2` (+ $S_0$ occ/spd, no type) | MLP (32, 16) | 0.7250 | 0.7345 | 0.7332 | 0.0781 | 0.0135 |
| 10 min | `Info-3` (+ incident category) | LogisticReg | 0.7301 | 0.7361 | 0.7323 | 0.0785 | 0.0080 |
| 10 min | `Info-3` (+ incident category) | HistGB | 0.7532 | 0.7522 | 0.7612 | 0.0759 | 0.0044 |
| 10 min | `Info-3` (+ incident category) | MLP (32, 16) | 0.7336 | 0.7374 | 0.7388 | 0.0791 | 0.0219 |
| 10 min | `Info-4a` (hindsight + duration only) | LogisticReg | 0.7577 | 0.7664 | 0.7591 | 0.0769 | — |
| 10 min | `Info-4b` (hindsight + full $S_0$ sev.) | LogisticReg | 0.8384 | 0.8398 | 0.8368 | 0.0656 | — |
| 10 min | `Info-4c` (hindsight + wave ratios) | LogisticReg | 0.8386 | 0.8409 | 0.8347 | 0.0657 | — |
| 5 min | `Info-0` (geom + clock) | LogisticReg | 0.5951 | 0.6079 | 0.5915 | 0.0972 | — |
| 5 min | `Info-1` (+ pre flow) | LogisticReg | 0.6300 | 0.6416 | 0.6154 | 0.0966 | — |
| 5 min | `Info-2` (+ $S_0$ occ/spd, no type) | HistGB | 0.7318 | 0.7316 | 0.7290 | 0.0903 | 0.0072 |
| 5 min | `Info-3` (+ incident category) | LogisticReg | 0.7289 | 0.7353 | 0.7266 | 0.0910 | 0.0089 |
| 5 min | `Info-3` (+ incident category) | HistGB | 0.7585 | 0.7582 | 0.7559 | 0.0882 | 0.0080 |
| 5 min | `Info-3` (+ incident category) | MLP (32, 16) | 0.7316 | 0.7253 | 0.7236 | 0.0920 | 0.0241 |
| 5 min | `Info-4a` / `4b` / `4c` (hindsight) | LogisticReg | 0.7527 / 0.8510 / 0.8515 | 0.7621 / 0.8488 / 0.8505 | 0.7482 / 0.8453 / 0.8448 | 0.0893 / 0.0728 / 0.0727 | — |

Sample sizes: 10-minute lead (`2023-05`: $13{,}529$, $1{,}192$ pos; `2023-10`: $13{,}926$, $1{,}405$ pos; `2024-05`: $13{,}670$, $1{,}373$ pos; unopened `2024-10`: $14{,}859$, $1{,}395$ pos = $9.39\%$); 5-minute lead (`2023-05`: $13{,}763$, $1{,}426$ pos; `2023-10`: $14{,}236$, $1{,}715$ pos; `2024-05`: $13{,}964$, $1{,}667$ pos; unopened `2024-10`: $15{,}134$, $1{,}670$ pos = $11.03\%$).

### 3.3 Disjoint Split Conformal, Mondrian class-conditional conformal and Online ACI on unopened `2024-10`

Quantiles were calibrated strictly on disjoint `2023-10` without refitting and evaluated at nominal $90\%$ coverage on unopened `2024-10` (trivial always-negative marginal coverage: $90.61\%$ at 10-min lead, $88.97\%$ at 5-min lead):

| Lead / Rung / Model | Conformal method | Marginal coverage | Positive-class coverage | Singleton $\{0\}$ rate | Singleton $\{1\}$ rate | Ambiguous $\{0,1\}$ rate |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| 10 min / `Info-3` / HistGB | Marginal Split Conformal | 90.73% | 3.80% | 99.30% | 0.50% | 0.20% |
| 10 min / `Info-3` / HistGB | Mondrian Class-Conditional | 89.72% | 90.75% | 32.89% | 13.32% | 53.79% |
| 10 min / `Info-3` / HistGB | Online ACI ($\gamma = 0.005$) | 90.03% | 10.75% | — | — | 2.79% |
| 10 min / `Info-3` / LR | Marginal Split Conformal | 90.69% | 5.95% | 98.79% | 0.85% | 0.36% |
| 10 min / `Info-3` / LR | Mondrian Class-Conditional | 89.80% | 90.90% | 29.14% | 12.87% | 57.99% |
| 10 min / `Info-3` / LR | Online ACI ($\gamma = 0.005$) | 90.03% | 11.40% | — | — | 3.32% |
| 5 min / `Info-3` / HistGB | Marginal Split Conformal | 91.04% | 19.04% | 95.07% | 0.05% | 4.88% |
| 5 min / `Info-3` / HistGB | Mondrian Class-Conditional | 89.82% | 90.54% | 33.86% | 13.49% | 52.64% |
| 5 min / `Info-3` / HistGB | Online ACI ($\gamma = 0.005$) | 90.03% | 18.26% | — | — | 5.54% |

---

## Supplementary Note 4: Strictly fair equal-action-space microscopic simulations

### 4.1 Unified delay accounting, safety assertions and calibration protocol

All 3,120 simulations executed in Eclipse SUMO [48] (`step-length = 1.0 s`, `--time-to-teleport -1`, NEMA minimum green, $3\text{ s}$ yellow and $2\text{ s}$ all-red intervals). Every simulation verified exact vehicle conservation $N_{\mathrm{demand}} = N_{\mathrm{arrived}} + N_{\mathrm{unfinished}} + N_{\mathrm{unentered}}$, zero teleports and zero signal-safety violations. Finite-horizon attempted-demand delay equalled $\sum_{v \in \mathrm{entered}} (\mathrm{departDelay}_v + \mathrm{timeLoss}_v) + \sum_{v \in \mathrm{unentered}} \max(0, T_{\mathrm{end}} - t_{\mathrm{depart}, v})$.

### 4.2 Disjoint development calibration frozen winners (Suite C, seeds `201..205`, 480 runs)

Both `CA_MP_Gregoire` and `SA_WH` underwent identical 24-evaluation sequential coordinate search on five disjoint development seeds (`201..205`, strictly excluded from test seeds `401..430`), minimizing composite objective $\text{obj} = \text{mean\_delay\_vehh} + 0.05 \times \text{mean\_lockup\_pct}$:

| Real-OSM corridor | Policy | Best dev delay (veh h) | Best dev lockup (%) | Best dev unentered (veh) | Frozen parameters |
| :--- | :--- | ---: | ---: | ---: | :--- |
| SLC 700 E (SB-aligned) | `Baseline_Fixed` | 258.25 | 21.64% | 237.2 | Nominal fixed split ($g_{\mathrm{main}}=62\text{ s}, C=108\text{ s}$) |
| SLC 700 E (SB-aligned) | `CA_MP_Gregoire` | 52.37 | 8.68% | 0.0 | $\alpha=1.2, \gamma=0.20, \mathrm{inc\_drop}=0.80$ |
| SLC 700 E (SB-aligned) | `SA_WH` | 117.33 | 9.15% | 0.0 | $\theta_{\mathrm{lo}}=0.40, \theta_{\mathrm{hi}}=0.82, \kappa=0.50, f_{\min}=0.20$ |
| Paris Bd Saint-Germain | `Baseline_Fixed` | 168.88 | 21.85% | 87.8 | Nominal fixed split ($g_{\mathrm{main}}=46\text{ s}, C=80\text{ s}$) |
| Paris Bd Saint-Germain | `CA_MP_Gregoire` | 177.81 | 24.28% | 122.2 | $\alpha=4.2, \gamma=0.45, \mathrm{inc\_drop}=0.55$ |
| Paris Bd Saint-Germain | `SA_WH` | 167.84 | 24.56% | 83.2 | $\theta_{\mathrm{lo}}=0.30, \theta_{\mathrm{hi}}=0.70, \kappa=0.50, f_{\min}=0.20$ |

### 4.3 Single-network causal upstream storage sweep (Suite A, $L_{\mathrm{crit}} = 300\text{ m}$, $N = 20$ seeds `401..420`, 700 runs)

| Upstream block $L_{\mathrm{up}}$ | Baseline delay (veh h, lockup %, unent.) | `SA_WH` vs base (95% CI) | `Upstream_FixedHold` vs base (95% CI) | `Upstream_NoHold` vs base (95% CI) | `CA_MP_Gregoire` vs base (95% CI) | `Queue_MP` vs base (95% CI) | `Local_Retiming` vs base (95% CI) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 120 m | 111.94 (17.6%, 28.9) | $+69.38\%$ ($-1.3, +170.2$) | $+109.12\%$ ($+42.2, +205.5$) | $+48.16\%$ ($-18.8, +149.6$) | $+70.23\%$ ($+1.0, +166.7$) | $+138.41\%$ ($+47.2, +271.4$) | $+87.49\%$ ($+12.0, +186.5$) |
| 180 m | 84.85 (13.2%, 30.2) | $+32.99\%$ ($-35.0, +149.3$) | $+8.30\%$ ($-49.1, +115.5$) | $+28.46\%$ ($-41.5, +150.1$) | $+61.97\%$ ($-20.5, +211.7$) | $+51.96\%$ ($+17.5, +126.1$) | $+95.34\%$ ($-4.8, +260.3$) |
| 250 m | 142.76 (19.8%, 80.7) | $-10.08\%$ ($-49.3, +58.1$) | $+22.24\%$ ($-40.2, +142.2$) | $-20.06\%$ ($-54.0, +59.8$) | $+7.47\%$ ($-42.3, +89.9$) | $-13.49\%$ ($-53.0, +71.9$) | $+2.13\%$ ($-44.9, +104.6$) |
| 350 m | 165.49 (19.9%, 85.0) | $-40.15\%$ ($-59.6, +2.4$; 0.0 unent.) | $-31.21\%$ ($-60.3, +31.3$) | $-21.74\%$ ($-55.9, +47.4$) | $-9.73\%$ ($-50.3, +76.9$) | $-26.75\%$ ($-58.1, +35.5$) | $-31.63\%$ ($-51.5, +15.3$) |
| 480 m | 60.36 (16.6%, 17.8) | $+32.61\%$ ($-49.6, +207.0$) | $+3.45\%$ ($-56.9, +140.5$) | $+58.99\%$ ($-33.6, +255.3$) | $+89.36\%$ ($-22.6, +321.2$) | $+220.74\%$ ($+77.8, +531.0$) | $+59.14\%$ ($+23.9, +151.3$) |

### 4.4 Real-OSM equal-action-space main comparison without diversion (Suite B main, $N = 30$ unseen seeds `401..430`, 420 runs)

| Corridor | Policy | Mean delay (veh h) | Mean delay ($\text{s veh}^{-1}$) | Ensemble % vs base (95% CI) | Paired median % | Critical lockup % | Mean unentered (deadlock %) | Collisions |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SLC 700 E (SB) | `Baseline_Fixed` | 168.67 | 230.7 | $0.00\%$ | $0.00\%$ | 12.06% | 90.2 (17%) | 0 |
| SLC 700 E (SB) | `Upstream_FixedHold` | 152.57 | 208.8 | $-9.54\%$ ($-37.7, +29.6$) | $-5.52\%$ | 13.13% | 69.9 (13%) | 0 |
| SLC 700 E (SB) | `Upstream_NoHold` | 153.17 | 209.4 | $-9.19\%$ ($-34.1, +27.6$) | $-5.36\%$ | 12.26% | 52.1 (10%) | 0 |
| SLC 700 E (SB) | `CA_MP_Gregoire` | 171.40 | 234.7 | $+1.62\%$ ($-31.3, +43.7$) | $-39.83\%$ | 19.37% | 182.4 (37%) | 0 |
| SLC 700 E (SB) | `SA_WH` | 198.69 | 271.3 | $+17.80\%$ ($-16.2, +62.1$) | $-0.33\%$ | 16.38% | 146.0 (30%) | 0 |
| SLC 700 E (SB) | `Local_Retiming` | 250.69 | 344.2 | $+48.63\%$ ($+7.8, +103.3$) | $+49.42\%$ | 19.31% | 173.7 (40%) | 0 |
| SLC 700 E (SB) | `Queue_MP` | 393.86 | 539.0 | $+133.51\%$ ($+72.6, +206.1$) | $+200.89\%$ | 39.33% | 440.5 (70%) | 0 |
| Paris BSG (EB) | `Baseline_Fixed` | 159.96 | 310.1 | $0.00\%$ | $0.00\%$ | 22.46% | 76.6 (100%) | 2 |
| Paris BSG (EB) | `Upstream_FixedHold` | 170.21 | 330.0 | $+6.41\%$ ($+2.8, +10.6$) | $+3.19\%$ | 24.53% | 116.2 (100%) | 0 |
| Paris BSG (EB) | `SA_WH` | 172.37 | 334.5 | $+7.76\%$ ($+1.9, +14.6$) | $-0.68\%$ | 24.97% | 115.7 (100%) | 2 |
| Paris BSG (EB) | `Upstream_NoHold` | 173.08 | 335.8 | $+8.21\%$ ($+3.1, +14.1$) | $+2.71\%$ | 25.19% | 128.6 (100%) | 0 |
| Paris BSG (EB) | `CA_MP_Gregoire` | 185.93 | 360.4 | $+16.24\%$ ($+10.4, +22.5$) | $+9.82\%$ | 24.67% | 152.4 (100%) | 0 |
| Paris BSG (EB) | `Queue_MP` | 191.62 | 371.1 | $+19.80\%$ ($+14.3, +25.7$) | $+15.17\%$ | 34.71% | 163.8 (100%) | 0 |
| Paris BSG (EB) | `Local_Retiming` | 192.22 | 373.0 | $+20.17\%$ ($+14.3, +26.8$) | $+9.36\%$ | 18.51% | 169.9 (100%) | 0 |

Direct paired comparisons (`SA_WH` versus comparators, $N = 30$): on Salt Lake City, `SA_WH` beat `Queue_MP` by $-49.55\%$ ($-62.81, -32.66$, win rate $73.3\%$), edged `Local_Retiming` by $-20.74\%$ ($-44.90, +12.41$, win rate $73.3\%$), and trailed `CA_MP_Gregoire` ($+15.92\%$, $-17.36, +67.12$), `Upstream_FixedHold` ($+30.23\%$, $-3.50, +76.92$) and `Upstream_NoHold` ($+29.72\%$, $+0.41, +69.11$). On Paris, `SA_WH` beat `Local_Retiming` ($-10.33\%$, $-15.70, -4.67$, win rate $80.0\%$), `Queue_MP` ($-10.05\%$, $-16.62, -2.59$, win rate $76.7\%$), and `CA_MP_Gregoire` ($-7.29\%$, $-13.44, +0.09$, win rate $76.7\%$), while remaining statistically indistinguishable from `Upstream_NoHold` ($-0.41\%$) and `Upstream_FixedHold` ($+1.27\%$).

### 4.5 Complete movement-subgroup absolute and relative delay ledger ($N = 30$ seeds, no diversion)

| Corridor | Movement subgroup | Mean vehicles | `Baseline_Fixed` ($\text{s veh}^{-1}$) | `SA_WH` ($\text{s veh}^{-1}$, $\Delta\text{ s veh}^{-1}$) | `SA_WH` % vs base (95% CI) | `CA_MP_Gregoire` ($\text{s veh}^{-1}$, $\Delta\text{ s veh}^{-1}$) | `CA_MP` % vs base |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| SLC 700 E | `main_affected` (SB) | 1,025.7 | 354.3 | 410.9 ($+56.7$) | $+15.6\%$ ($-8.9, +45.6$) | 226.8 ($-127.4$) | $-36.5\%$ |
| SLC 700 E | `main_opposing` (NB) | 636.9 | 230.1 | 265.5 ($+35.4$) | $+15.1\%$ ($-28.8, +77.5$) | 362.7 ($+132.6$) | $+59.0\%$ |
| SLC 700 E | `crit_cross` (600 S) | 245.0 | 93.9 | 115.7 ($+21.8$) | $+25.9\%$ ($-21.1, +99.2$) | 147.8 ($+53.9$) | $+56.5\%$ |
| SLC 700 E | `upstream_cross` | 480.2 | 128.1 | 159.4 ($+31.4$) | $+26.2\%$ ($-26.8, +116.8$) | 196.6 ($+68.6$) | $+52.2\%$ |
| SLC 700 E | `downstream_cross` | 240.1 | 49.5 | 77.5 ($+28.0$) | $+59.9\%$ ($-15.6, +196.3$) | 95.0 ($+45.5$) | $+91.8\%$ |
| Paris BSG | `main_affected` (EB) | 638.9 | 582.5 | 627.1 ($+44.6$) | $+7.6\%$ ($+2.3, +13.7$) | 704.8 ($+122.3$) | $+20.9\%$ |
| Paris BSG | `crit_cross` | 411.2 | 123.8 | 104.7 ($-19.1$) | $-15.5\%$ ($-17.2, -13.7$) | 100.7 ($-23.0$) | $-18.5\%$ |
| Paris BSG | `upstream_cross` | 350.7 | 310.6 | 381.6 ($+70.9$) | $+21.9\%$ ($+7.6, +38.5$) | 382.7 ($+72.0$) | $+23.1\%$ |
| Paris BSG | `downstream_cross` | 454.6 | 93.1 | 93.4 ($+0.3$) | $+0.4\%$ ($-0.6, +1.5$) | 92.8 ($-0.3$) | $-0.3\%$ |

### 4.6 Parallel-bypass diversion sensitivity (B1 20% and B2 40%, $N = 20$ seeds, 400 runs)

| Corridor & bypass share | Baseline delay (veh h, lockup %, unent.) | `SA_WH` vs same-div base (95% CI; lockup %, unent.) | `Upstream_FixedHold` vs base (95% CI) | `CA_MP_Gregoire` vs base (95% CI) | `Queue_MP` vs base (95% CI) |
| :--- | :--- | :--- | ---: | ---: | ---: |
| SLC 700 E, 20% (`500 E`) | 211.94 (18.66%, 163.7) | **$-53.12\%$** ($-65.24, -29.73$; 8.28%, **0.0**) | $-34.89\%$ ($-61.18, +21.93$) | $-20.10\%$ ($-51.47, +29.29$) | $+43.59\%$ ($-11.45, +141.19$) |
| SLC 700 E, 40% (`500 E`) | 164.53 (14.32%, 95.6) | $-36.41\%$ ($-58.00, +4.30$; 8.83%, 19.1) | $-25.62\%$ ($-49.23, +8.17$) | $-38.71\%$ ($-72.54, +20.25$) | $+54.70\%$ ($-8.01, +163.72$) |
| Paris BSG, 20% (Left Bank) | 172.15 (22.56%, 111.0) | $-5.43\%$ ($-12.69, +3.53$; 25.12%, 79.2) | $-3.36\%$ ($-11.02, +5.61$) | $+1.59\%$ ($-8.08, +13.35$) | $+4.41\%$ ($-3.11, +13.56$) |
| Paris BSG, 40% (Left Bank) | 156.14 (22.81%, 60.1) | $-2.88\%$ ($-11.78, +7.68$; 25.48%, 49.0) | $+7.68\%$ ($+0.14, +16.23$) | $+9.45\%$ ($+0.36, +19.50$) | $+8.25\%$ ($-0.93, +17.50$) |

### 4.7 Complete 9-point dispatch-delay sweep ($\tau_{\mathrm{blind}} \in [0, 420]\text{ s}$, $N = 20$ seeds, 1,080 runs)

| Corridor & policy | 0 s | 30 s | 60 s | 90 s | 120 s | 180 s | 240 s | 300 s | 420 s |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SLC `SA_WH` | $+23.4\%$ | $+19.1\%$ | $-10.8\%$ | $-2.3\%$ | $+9.8\%$ | $+7.1\%$ | $+26.7\%$ | $+4.5\%$ | $+1.4\%$ |
| SLC `Upstream_FixedHold` | $-9.2\%$ | $+8.3\%$ | $-11.8\%$ | $+9.9\%$ | $-20.8\%$ | $-15.0\%$ | $+50.8\%$* | $-1.7\%$ | $+7.2\%$ |
| SLC `CA_MP_Gregoire` | $+83.6\%$* | $+10.2\%$ | $+90.4\%$* | $+30.0\%$ | $+95.4\%$* | $+100.5\%$* | $+1.8\%$ | $+28.1\%$ | $+87.8\%$* |
| Paris `SA_WH` | $+8.5\%$* | $+6.7\%$ | $+6.3\%$ | $+2.7\%$ | $+1.9\%$ | $+2.1\%$* | $+6.0\%$* | $-3.4\%$* | $+4.9\%$* |
| Paris `Upstream_FixedHold` | $+5.2\%$* | $+5.7\%$* | $+7.5\%$* | $+4.1\%$* | $+3.2\%$* | $+10.1\%$* | $+5.3\%$* | $+3.2\%$ | $+9.5\%$* |
| Paris `CA_MP_Gregoire` | $+8.3\%$* | $+19.9\%$* | $+13.3\%$* | $+5.1\%$ | $+15.2\%$* | $+12.9\%$* | $+10.4\%$* | $+14.6\%$* | $+13.9\%$* |

Asterisks (*) denote $95\%$ paired bootstrap intervals excluding zero.

### 4.8 Equal-action-space directional-phase sensitivity on Salt Lake City ($N = 20$ seeds, 40 runs)

Granting identical southbound-only metering phase authority to both `CA_MP_Gregoire_Dir` and `SA_WH_Dir` (protecting the $862.3\text{ veh h}^{-1}$ northbound opposing stream; $0$ collisions, $0$ teleports, $0$ safety violations) yielded:

| Policy (directional SB-only authority) | Mean delay (veh h, $\text{s veh}^{-1}$) | Ensemble % vs base (95% CI) | Paired median % | Seed win rate | Critical spill occ (s, % vs base) | Mean unentered (deadlock %) | Main affected (SB) vs base | Main opposing (NB) vs base |
| :--- | :--- | ---: | ---: | ---: | :--- | ---: | ---: | ---: |
| `CA_MP_Gregoire_Dir` | 109.07 (149.1) | $-32.90\%$ ($-55.81, +4.69$) | $-31.15\%$ | 80.0% | 697.0 ($-14.43\%$, $-24.3, -2.8$) | 30.9 (15%) | $-39.5\%$ ($-56.6, -15.6$) | $-15.9\%$ ($-49.7, +50.2$) |
| `SA_WH_Dir` | 152.29 (208.4) | $-6.31\%$ ($-41.31, +47.98$) | $-10.48\%$ | 70.0% | 925.2 ($+13.59\%$, $-3.8, +35.8$) | 50.8 (10%) | $+0.9\%$ ($-27.4, +40.4$) | $-31.3\%$ ($-64.8, +31.1$) |

Direct paired comparison `SA_WH_Dir` versus `CA_MP_Gregoire_Dir`: $+39.63\%$ ($-12.75, +115.82$, paired median $+33.18\%$, `SA_WH_Dir` win rate $20.0\%$).

---

## Supplementary Note 5: Open-access data provenance, licensing and bibliography verification

| Dataset | Geographic scope | Native resolution | Time period used | Endpoint type | Access / license |
| :--- | :--- | :--- | :--- | :--- | :--- |
| USDOT FHWA NGSIM [35] | Peachtree St (Atlanta), Lankershim Blvd (LA) | 0.1 s vehicle trajectories | 2005–2006 field campaigns | Physical stop-line reopening & contiguous queue tail | Public domain (`doi:10.21949/1504477`) |
| UDOT ATSPM [34] | Salt Lake City 700 East (10 signals; Signal 7181) | 0.1 s hardware events & loops | May 2018 (31 days) | Physical preemptions, cycles & advance-loop occupancy | CC-BY 4.0 (`doi:10.5281/zenodo.8229485`) |
| Songdo Traffic [33] | Songdo, South Korea (3 intersections, 21 legs) | 1 s aerial trajectories | 6 peak sessions | Local single-approach wave kinematics only | CC-BY 4.0 (`doi:10.5281/zenodo.17924857`) |
| TraffiDent California [32] | California statewide freeways | 5-min loops + CHP incidents | Apr/May & Sep/Oct 2023–2024 | Speed/occupancy archive proxy (strict prior-month baseline) | Open academic release (NeurIPS 2025) |
| Paris Open Data | Paris permanent loop network | 1-h permanent loops + closures | 110 days (`Europe/Paris`) | Hourly occupancy proxy (strict past-only baseline) | Open Licence Etalab 2.0 (`opendata.paris.fr`) |
| Austin Open Data [36] | Austin arterial Bluetooth + 911 incidents | 15-min link travel time | May/Oct 2019, Mar 2021 (`America/Chicago`) | Link travel-time proxy (null control) | Public domain (`data.austintexas.gov`) |
| OpenStreetMap | SLC 700 E & Paris Bd Saint-Germain | Verbatim street geometry | Snapshot exported for SUMO | Corridor-plus-bypass microscopic simulation | ODbL (`openstreetmap.org/copyright`) |

All 48 references cited in the main manuscript were checked against primary publication metadata and DOIs (`paper/v6_verified_bibliography.json`), ensuring exact author-year-journal-volume-page fidelity and strict alignment between each cited work and the claim it supports.
