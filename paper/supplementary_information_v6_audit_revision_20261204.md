# Supplementary Information: Upstream spillback after road reopening and storage-aware signal control

## Supplementary Note 1: Two-front calculations and evaluated control laws

The supplementary calculations use a two-front model, a cycle-averaged secant approximation and a constant-net-inflow storage balance. Ten accompanying machine-checked declarations verify associated integer cross-product identities, inequalities and exact rational examples. These declarations do not formalize general traffic entropy solutions, arbitrary periodic signal waves or network feedback stability.

### Theorem 1: Two-front intersection, strict open-interval reach and grazing separation

Assume an initially unqueued link, constant arrival flow and the two constant-speed fronts specified below. Let $s > 0$ denote the upstream queue-growth shock speed, $w > s$ the post-reopening backward release wave speed, $\Delta > 0$ the bottleneck restriction duration, and $L > 0$ the distance to the upstream junction. Define dimensionless queue extent $\Phi = s\Delta / L$ and wave-memory index $\Psi = \Phi / (1 - s/w)$.

1. **Theorem 1a (Two-front meeting identity; crediting Taylor et al. [18] Eq. 10).** At catch-up time $t^* = \Delta + s\Delta / (w - s) = w\Delta / (w - s)$, the growing queue tail $s t^*$ and the post-reopening release front $w(t^* - \Delta)$ coincide identically at $x^* = s w \Delta / (w - s)$.
2. **Theorem 1b (Strict positive contact versus zero-measure grazing).** First arrival at $L$ occurs at $t_{\mathrm{arr}} = L/s$ and release arrival at $t_{\mathrm{rel}} = \Delta + L/w$, yielding contact duration $\tau_{\mathrm{obs}} = t_{\mathrm{rel}} - t_{\mathrm{arr}} = [s w \Delta - L(w - s)] / (s w)$. Under the strict open interval $1 - s/w < \Phi < 1$ (equivalently $s\Delta < L$ and $L(w - s) < s w \Delta$), both the post-reopening arrival lag $L/s - \Delta > 0$ and the obstruction duration $\tau_{\mathrm{obs}} > 0$ are strictly positive. At exact lower-boundary equality $\Phi = 1 - s/w$, $\tau_{\mathrm{obs}} = 0$ identically (zero-measure grazing) and the first-arrival lag equals the two-front catch-up lag $s\Delta / (w - s)$.
3. **Theorem 1c (Lag ordering).** Across the post-reopening shadow band $s\Delta < L$ and $L(w - s) \le s w \Delta$, the first-arrival lag obeys $0 < L/s - \Delta \le s\Delta / (w - s)$.

### Theorem 2: Signal-averaged secant release speed and a demand-coupled counterexample

Under a triangular fundamental diagram with free-flow speed $v_f > 0$, backward wave speed $w > 0$, jam density $k_j > 0$, capacity $Q_{\mathrm{cap}} = v_f w k_j / (v_f + w)$ and effective green ratio $0 < \gamma < 1$, joining $(k_j, 0)$ to the cycle-averaged service point $(\gamma Q_{\mathrm{cap}} / v_f,\, \gamma Q_{\mathrm{cap}})$ gives the exact secant release speed:

$$
\bar{w}_{\mathrm{sec}}(\gamma) = \frac{\gamma w}{1 + (1 - \gamma)\,w / v_f}.
$$

1. **Theorem 2a (Strict deficit below linear scaling).** Because $(1 - \gamma) w > 0$, $\bar{w}_{\mathrm{sec}}(\gamma) < \gamma w$ strictly for all $v_f > 0$, $w > 0$, and $0 < \gamma < 1$.
2. **Theorem 2b (Exact rational corner evaluation).** For $w = 5\text{ m s}^{-1}$, $v_f \in [15, 18]\text{ m s}^{-1}$ and $\gamma \in [0.46, 0.56]$, the lower corner $(v_f = 15, \gamma = 46/100)$ equals $115/59 \in (1.9491, 1.9492)\text{ m s}^{-1}$ and the upper corner $(v_f = 18, \gamma = 56/100)$ equals $252/101 \in (2.4950, 2.4951)\text{ m s}^{-1}$.
3. **Theorem 2c (Demand-coupled counterexample to universal widening).** Set $v_f = 15\text{ m s}^{-1}$, $w = 5\text{ m s}^{-1}$, $k_j = 1\text{ veh m}^{-1}$ ($Q_{\mathrm{cap}} = 15/4$), bottleneck discharge $q_i = Q_{\mathrm{cap}}/2 = 15/8$, and demand-coupled arrival $q_0(\gamma) = (4/5)\gamma Q_{\mathrm{cap}} = 3\gamma$. Both operating points satisfy $q_i < q_0(\gamma) < \gamma Q_{\mathrm{cap}}$. At $\gamma = 1$, $s = 45/17$, $\bar{w}_{\mathrm{sec}} = 5$, and $s/\bar{w}_{\mathrm{sec}} = 9/17 \approx 0.5294$. Lowering $\gamma$ to $0.65$ gives $q_0 = 39/20$, $s = 5/33$, $\bar{w}_{\mathrm{sec}} = 195/67 \approx 2.9104$, and $s/\bar{w}_{\mathrm{sec}} = 67/1287 \approx 0.0521 < 9/17$. Thus lower green ratios do not universally widen the dimensionless shadow band under demand coupling.

### Theorem 3 and Theorem 4: Horizon-inversion condition, exact conservation and finite storage

1. **Theorem 3 (Observability horizon contraction).** Scaled by $s > 0$, actionable lead time is $\Lambda_{\mathrm{scaled}} = L - [L_{\mathrm{det}} + s(\Delta t_{\mathrm{agg}} + \tau_{\mathrm{rep}} + \tau_{\mathrm{exec}})]$. Any non-negative increase in detector offset $L_{\mathrm{det}}$, aggregation interval $\Delta t_{\mathrm{agg}}$, reporting delay $\tau_{\mathrm{rep}}$ or execution lag $\tau_{\mathrm{exec}}$ monotonically reduces actionable lead time.
2. **Theorem 4a (Exact attempted-demand vehicle conservation).** For cumulative attempted arrivals $A$, admitted inflows $N_{\mathrm{in}}$ and completed exits $N_{\mathrm{out}}$, external unentered vehicles $Q_{\mathrm{ext}} = A - N_{\mathrm{in}}$ and network inventory $I = N_{\mathrm{in}} - N_{\mathrm{out}}$ satisfy $Q_{\mathrm{ext}} + I + N_{\mathrm{out}} = A$ identically.
3. **Theorem 4b (Finite-storage upstream holding boundary).** Restricting upstream outflow to $c_{\mathrm{hold}} < q_{\mathrm{up}}$ over holding duration $H_{\mathrm{hold}} > 0$ from initial inventory $I_0$ avoids upstream storage overflow if and only if $(q_{\mathrm{up}} - c_{\mathrm{hold}}) H_{\mathrm{hold}} \le K_{\mathrm{up}} - I_0$; exceeding $K_{\mathrm{up}} - I_0$ produces a strictly positive overflow deficit.

### Evaluated proportional-pressure and storage-aware control laws

The seven policies share a delayed observation stream, the same three-signal permitted control zone and symmetric split limits. Their implemented control laws choose different subsets of adjustments. Minimum greens and fixed clearance intervals constrain the simulated phase transitions; these constraints are not a complete field certification of pedestrian, conflict and emergency requirements.

**Capacity-weighted proportional-pressure adaptation.** This is a study-specific adaptation motivated by receiving-capacity control [45], not the published phase-argmax algorithm. Let $q_a,q_d,q_o,q_c$ denote affected, downstream, opposing and cross-street counts, $K_a,K_d,K_c$ their normalizers, $o_d$ downstream occupancy and $s_a,s_o,s_c$ saturation weights. The evaluated implementation uses
\[
r_a=\min(0.95,q_a/\max(1,K_a)),\quad
r_c=\min(0.95,q_c/\max(1,K_c)),\quad
r_d=\max(o_d,\min(0.95,q_d/\max(1,K_d))).
\]
During the delayed incident flag, $r_d$ is raised to a specified incident-dependent floor and capped at 0.98 in the affected branches. Outside those branches it retains the expression above. With $b(r)=r+\eta r/(1.1-r)$, the main and cross-street weights are
\[
P_m=s_a\max(0,b(r_a)-\alpha b(r_d))
+s_o\min(0.95,q_o/\max(1,K_a)),\qquad P_c=s_cb(r_c).
\]
The green fraction is $(P_m+\omega f_0)/(P_m+P_c+\omega)$, with $\omega=0.55(s_a+s_o+s_c)$, before rounding and minimum-green clipping. The evaluated function has a negative denominator above $r=1.1$; its value can be negative for $1.1<r<1.1+\eta$. The stored occupancy series exceeds this value in the Paris configuration; comparisons involving this adaptation require a well-defined receiving-state treatment before attributing performance to published capacity-aware pressure control.

**Storage-aware wave holding.** The nominal hold duration is a scalar multiple of the critical-link length divided by the assumed release-wave speed. During the delayed incident flag or hold interval, the metering strength decreases linearly from one to zero as upstream occupancy rises between two calibrated values. After clearance, a critical-link occupancy below 0.22 multiplies the remaining strength by 0.35. Upstream main-green share interpolates between a calibrated floor and nominal share, followed by legal split clipping. This is a feedback heuristic motivated by storage balance, not an enforcement proof of the constant-flow storage inequality.

---

## Supplementary Note 2: Traffic reconstruction and archive measurements

### 2.1 NGSIM movement-resumption and queue-distance proxies

NGSIM source trajectories [36] are recorded at 0.1-second intervals; the reconstruction uses 0.5-second samples. The end of a standing interval in a 25-metre stop zone defines movement resumption. Section length and stop-zone position come from observed longitudinal limits. Slow vehicles are connected using a 20-metre spacing rule without lane separation; the criterion is a near-upstream threshold $\max(L-20\ {\rm m},0.80L)$. The following counts retain that specific definition and do not establish independent green timing or physical junction crossing. The flag labelled post-resumption threshold crossing compares the state at resumption with the later maximum; it does not exclude an earlier crossing followed by retreat.

| Corridor | Trajectory rows | Movement-resumption episodes | Post-resumption growth $\ge 10\text{ m}$ | Median post-resumption growth (m) | Reached distance proxy | Post-resumption crossing flag | Median $s$ (IQR) ($\text{m s}^{-1}$) | Median $w$ (IQR) ($\text{m s}^{-1}$) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Peachtree St (Atlanta, 5 signals) | 873,887 | 32 | 17 (53.1%) | 22.6 | 0 | 0 | 0.624 (0.510–0.782; $n=11$) | 1.884 (1.157–3.374; $n=4$) |
| Lankershim Blvd (Los Angeles, 4 signals) | 1,607,319 | 44 | 8 (18.2%) | 31.4 | 13 | 1 (+16.5 s) | 0.719 (0.546–0.867; $n=9$) | 4.002 (2.147–6.963; $n=16$) |

The illustrated Lankershim section has a trajectory-derived length of 165.2 metres. The queue-distance proxy grows from 108.4 to 145.3 metres after movement resumption, crossing the 145.2-metre near-upstream threshold at +16.5 seconds. It remains 19.9 metres short of the stated section length. The illustration is selected from high-growth threshold-crossing cases and is not a random representative sample. The following virtual-detector comparisons use this queue proxy as the reference label, not an independent junction-spillback truth.

| Aggregation bin | Loop offset $L_{\mathrm{det}}$ | Total bins | Queue-proxy positives | False-alarm rate (FPR) | Proxy false-negative rate (FNR) | Overall misclassification | Precision | Recall |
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

### 2.2 UDOT phase records, detector thresholds and model comparisons

The workbook inspection reads sheet names and shared strings, rather than a dated numeric channel-assignment table. Signal 7181 analyses retain the specified northbound and southbound detector mappings. Codes 102 and 104 identify preemption input on and off; their 33 paired inputs are not verified emergency-control intervals. Phase-start records provide a separate green-onset clock. Five reported advance-loop threshold crossings follow green onset, but the observation windows can extend into a later red phase. The table is therefore a descriptive input/phase/detector association.

| Date | Approach ($L$) | Input-on duration (s) | Reconstructed phase interval (s) | Pre-event flow ($\text{veh s}^{-1}$) | Peak 5-s advance occ. | First threshold lag (s) | Lag after green onset (s) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2018-05-03 | SB Ph6 (118.9 m) | 20.8 | 40.9 | 0.456 | 0.64 | 126 | +85.1 |
| 2018-05-18 | NB Ph2 (115.8 m) | 18.8 | 106.2 | 0.239 | 0.60 | 203 | +96.8 |
| 2018-05-18 | SB Ph6 (118.9 m) | 41.9 | 128.1 | 0.144 | 1.00 | 146 | +17.9 |
| 2018-05-21 | SB Ph6 (118.9 m) | 13.9 | 146.0 | 0.222 | 0.74 | 208 | +62.0 |
| 2018-05-25 | NB Ph2 (115.8 m) | 19.9 | 145.4 | 0.194 | 0.92 | 182 | +36.6 |

The existing classification of $4{,}280$ weekday peak cycles uses 1-second occupancy with 5-second centred smoothing and phase-transition intervals reconstructed from codes 9–11. Code 11 marks the end, not the start, of red clearance. The following table retains those detector classifications pending a corrected phase-state reconstruction:

| Model-derived category | Cycles ($n$) | Advance-loop threshold exceedance ($n$, %) | Post-green first exceedance ($n$, uncond. %) | Conditional post-green share | Median post-green lag (IQR, s) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Subcritical ($\Psi < 1$) | 3,654 | 283 (7.74%) | 133 (3.64%) | 47.00% | 19.0 (10.0–28.0) |
| Shadow wedge ($1 - s/w \le \Phi < 1$) | 625 | 83 (13.28%) | 33 (5.28%) | 39.76% | 33.0 (16.0–48.0) |
| Supercritical ($\Phi \ge 1$) | 1 | 0 (0.00%) | 0 (0.00%) | — | — |

For the disclosed counts, unclustered two-sided Fisher tests give $P=1.7934\times10^{-5}$ for any threshold exceedance, $P=0.0563$ for post-green first exceedance, and $P=0.2611$ for the delayed fraction among exceedances. The last two tests concern different denominators. Cycles repeat within approaches and days, so these are arithmetic diagnostics rather than a clustered uncertainty analysis.


Four representations use identical advance arrivals and phase states but different state numerators. The common-capacity normalization divides terminal-cell inventory for the cell model and a concentrated queue quantity for the other representations by the same capacity. This is a normalization sensitivity comparison, not an identical spatial observation operator. The whole-table maximum reported conservation residual is $6.13\times10^{-10}$; cumulative identities and cellwise residual checks also differ in strength.

| Mapping operator | Model | Early May RMSE ($n=28$) | Early May $r$ | Early May vs cycle-avg | Late May RMSE ($n=18$) | Late May $r$ | Late May vs cycle-avg | Max mass error |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Common-capacity normalization | 1-s Godunov CTM | 0.3835 | 0.5941 | $-31.70\%$ | 0.3594 | 0.6459 | $-34.61\%$ | $5.19 \times 10^{-10}$ |
| Common-capacity normalization | Pulse Point-Queue | 0.3847 | 0.6122 | $-31.32\%$ | 0.3643 | 0.6518 | $-33.49\%$ | $6.13 \times 10^{-10}$ |
| Common-capacity normalization | Spatial Newell-LTM | 0.3916 | 0.6084 | $-30.13\%$ | 0.3714 | 0.6469 | $-32.23\%$ | $0.00$ |
| Common-capacity normalization | Cycle-Averaged | 0.5628 | 0.1968 | $0.00\%$ | 0.5510 | 0.1943 | $0.00\%$ | $1.89 \times 10^{-10}$ |
| Native mapping | 1-s Godunov CTM | 0.3261 | 0.6319 | $-38.34\%$ | 0.3069 | 0.6697 | $-40.57\%$ | $5.19 \times 10^{-10}$ |
| Native mapping | Pulse Point-Queue | 0.3738 | 0.6035 | $-29.32\%$ | 0.3561 | 0.6354 | $-31.04\%$ | $6.13 \times 10^{-10}$ |
| Native mapping | Spatial Newell-LTM | 0.3835 | 0.5967 | $-27.52\%$ | 0.3659 | 0.6279 | $-29.19\%$ | $0.00$ |
| Native mapping | Cycle-Averaged | 0.5305 | 0.2167 | $0.00\%$ | 0.5200 | 0.2164 | $0.00\%$ | $1.89 \times 10^{-10}$ |

Same-input temporal downsampling across all ten UDOT corridor signals ($n = 548$ channel-days) yielded saturation-peak retention means (95% bootstrap intervals): $10\text{ s}$: $100.0\%$; $30\text{ s}$: $69.61\%$ ($67.89\text{–}71.28\%$); $60\text{ s}$: $47.59\%$ ($45.46\text{–}49.84\%$); $300\text{ s}$: $11.93\%$ ($10.10\text{–}13.95\%$); $900\text{ s}$: $7.74\%$ ($6.17\text{–}9.61\%$); $3{,}600\text{ s}$: $4.75\%$ ($3.23\text{–}6.39\%$).

### 2.3 Songdo coverage and urban archive associations

1. **Songdo aerial trajectories [34].** Across all 21 legs in six drone sessions, local shock speeds were $s = 1.644\text{ m s}^{-1}$ (IQR $1.377\text{–}1.947$, range $1.060\text{–}5.534$, $n = 17$), $w = 2.386\text{ m s}^{-1}$ (IQR $2.335\text{–}2.810$, range $1.517\text{–}5.849$, $n = 10$), and $s/w = 0.678$ (IQR $0.604\text{–}0.807$, max $1.123$, $n = 10$). Inter-intersection distances are $258.7\text{ m}$ (A–B), $303.0\text{ m}$ (A–E) and $470.9\text{ m}$ (B–E), whereas camera fields span $\sim 190\text{ m}$ and pairwise temporal overlaps are only $60\text{ s}$ (A–B, AM3), $109\text{ s}$ (A–E, AM3), $66\text{ s}$ (A–B, AM4), $104\text{ s}$ (A–E, AM4) and $0\text{ s}$ across all three intersections simultaneously. Songdo is therefore used strictly for single-approach kinematics. (A separate archived Madrid Calle 30 sample contains December 2022 loop counts and 2025 incident logs with zero temporal overlap and was excluded.)
2. **Paris permanent hourly loops (Europe/Paris IANA time).** Across 110 days ($4{,}261$ raw closures clustered into $499$ independent components), strictly past-only rolling baselines (45-day lookback ending 24 h prior) yielded $N = 163$ real closures and $149$ available comparison dates, rather than a fully paired cohort: upstream congestion $38.65\%$ ($31.29\text{–}46.01\%$) versus $24.16\%$ ($17.45\text{–}30.87\%$, $1.60\times$), broad post-reopening congestion $20.86\%$ ($14.72\text{–}26.99\%$) versus $18.12\%$ ($12.08\text{–}24.16\%$), and narrow post-reopening $7.98\%$ versus $14.77\%$. Stratifying daytime closures (07:00–20:00, $n = 69$) raised propagation to $52.17\%$ (AUROC $\Psi = 0.6216$, $\Phi = 0.6343$ vs $\rho_0 = 0.5737$); overnight closures (21:00–06:00, $n = 94$) gave $28.72\%$ ($\Psi = 0.6799$ vs $\rho_0 = 0.6722$). For reference, full-archive baselines ($N = 203$ vs $191$) gave $33.99\%$ vs $16.75\%$ ($2.03\times$) and broad post-reopening $13.30\%$ vs $7.33\%$.
3. **Austin 15-minute Bluetooth travel times (America/Chicago IANA time).** Exact Union-Find clustering and extended-window exclusions of eligible archived incidents across pooled 2019 months (May and October) yielded $223$ all-proximity matched pairs ($26.01\%$ vs $22.42\%$, Fisher $P = 0.44$; broad post-resolution $10.76\%$ vs $8.52\%$, $P = 0.52$) and $161$ direction-filtered matched pairs ($22.36\%$ vs $19.88\%$, $P = 0.68$; broad post-resolution $8.07\%$ vs $5.59\%$, $P = 0.51$). Low-demand March 2021 ($n = 33$ strict pairs, 6 DST-transition records handled cleanly in America/Chicago) showed $15.15\%$ vs $27.27\%$ ($P = 0.37$), leaving the association unresolved in these samples. The direction rule can accept a single candidate direction even when the incident record lacks an explicit direction; limited candidate coverage does not independently verify event direction. A null estimate does not identify its cause as temporal averaging.

---

## Supplementary Note 3: Temporally separated California archive evaluation

### 3.1 Equal-window upstream congestion across four calendar months (prior-month baselines)

Every target month (2023-05, 2023-10, 2024-05, and 2024-10) used station-by-hour-of-week speed and occupancy baselines computed exclusively from the immediately preceding calendar month (2023-04, 2023-09, 2024-04, 2024-09), a channel assignment inferred once from 2023-04, exact Union-Find incident clustering, full extended-window comparison exclusions, and equal-window onset times (rescuing 122 long-incident false negatives across the four months).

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
| 2024-10 (test) | Full real | 15,286 | 35 | 11.92 | 5.10 | 2.76 | 2.11 | 5.13 | 69.2% (52) |
| 2024-10 (test) | Matched real | 14,585 | 33 | 11.51 | 4.90 | 2.67 | 2.05 | 4.87 | 67.3% (49) |
| 2024-10 (test) | Comparison | 14,585 | 30 | 5.04 | 3.04 | 2.08 | 1.81 | 1.50 | 66.7% (15) |

### 3.2 Archive prediction five and ten minutes after the incident-start grid point

Sensor-feature extraction reads values strictly before issue. Production cohort inclusion additionally depends on later outcome availability, final archived incident duration and retrospective clustering. The tables describe the resulting observable-outcome archive cohort. Issue at five or ten minutes after the incident-start grid point is not a guaranteed five- or ten-minute warning before onset. Incident-category models assume the final category is available at issue.



| Issue offset | Information rung | Model family | Cal 2023-10 AUROC | Val 2024-05 AUROC | 2024-10 AUROC | 2024-10 Brier | 2024-10 ECE |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| 10 min | geometry and clock (geom + clock) | LogisticReg | 0.5861 | 0.5985 | 0.5867 | 0.0844 | — |
| 10 min | prior flow (+ pre flow) | LogisticReg | 0.6134 | 0.6243 | 0.6069 | 0.0840 | — |
| 10 min | downstream observations (+ $S_0$ occ/spd, no type) | LogisticReg | 0.7069 | 0.7165 | 0.7071 | 0.0801 | 0.0084 |
| 10 min | downstream observations (+ $S_0$ occ/spd, no type) | HistGB | 0.7393 | 0.7379 | 0.7434 | 0.0773 | 0.0061 |
| 10 min | downstream observations (+ $S_0$ occ/spd, no type) | MLP (32, 16) | 0.7250 | 0.7345 | 0.7332 | 0.0781 | 0.0135 |
| 10 min | additional archived category (+ incident category) | LogisticReg | 0.7301 | 0.7361 | 0.7323 | 0.0785 | 0.0080 |
| 10 min | additional archived category (+ incident category) | HistGB | 0.7532 | 0.7522 | 0.7612 | 0.0759 | 0.0044 |
| 10 min | additional archived category (+ incident category) | MLP (32, 16) | 0.7336 | 0.7374 | 0.7388 | 0.0791 | 0.0219 |
| 10 min | duration hindsight (hindsight + duration only) | LogisticReg | 0.7577 | 0.7664 | 0.7591 | 0.0769 | — |
| 10 min | severity hindsight (hindsight + full $S_0$ sev.) | LogisticReg | 0.8384 | 0.8398 | 0.8368 | 0.0656 | — |
| 10 min | wave-feature hindsight (hindsight + wave ratios) | LogisticReg | 0.8386 | 0.8409 | 0.8347 | 0.0657 | — |
| 5 min | geometry and clock (geom + clock) | LogisticReg | 0.5951 | 0.6079 | 0.5915 | 0.0972 | — |
| 5 min | prior flow (+ pre flow) | LogisticReg | 0.6300 | 0.6416 | 0.6154 | 0.0966 | — |
| 5 min | downstream observations (+ $S_0$ occ/spd, no type) | HistGB | 0.7318 | 0.7316 | 0.7290 | 0.0903 | 0.0072 |
| 5 min | additional archived category (+ incident category) | LogisticReg | 0.7289 | 0.7353 | 0.7266 | 0.0910 | 0.0089 |
| 5 min | additional archived category (+ incident category) | HistGB | 0.7585 | 0.7582 | 0.7559 | 0.0882 | 0.0080 |
| 5 min | additional archived category (+ incident category) | MLP (32, 16) | 0.7316 | 0.7253 | 0.7236 | 0.0920 | 0.0241 |
| 5 min | duration / severity / wave-feature hindsight | LogisticReg | 0.7527 / 0.8510 / 0.8515 | 0.7621 / 0.8488 / 0.8505 | 0.7482 / 0.8453 / 0.8448 | 0.0893 / 0.0728 / 0.0727 | — |

Sample sizes: issue ten minutes after start (2023-05: $13{,}529$, $1{,}192$ pos; 2023-10: $13{,}926$, $1{,}405$ pos; 2024-05: $13{,}670$, $1{,}373$ pos; 2024-10: $14{,}859$, $1{,}395$ pos = $9.39\%$); issue five minutes after start (2023-05: $13{,}763$, $1{,}426$ pos; 2023-10: $14{,}236$, $1{,}715$ pos; 2024-05: $13{,}964$, $1{,}667$ pos; 2024-10: $15{,}134$, $1{,}670$ pos = $11.03\%$).

### 3.3 Disjoint Split Conformal, Mondrian class-conditional conformal and Immediate-feedback ACI replay on 2024-10

Quantiles were calibrated strictly on disjoint 2023-10 without refitting and evaluated at nominal $90\%$ coverage on 2024-10 (trivial always-negative marginal coverage: $90.61\%$ at the ten-minute issue, $88.97\%$ at the five-minute issue):

| Issue offset / inputs / model | Conformal method | Marginal coverage | Positive-class coverage | Singleton $\{0\}$ rate | Singleton $\{1\}$ rate | Ambiguous $\{0,1\}$ rate |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| 10 min / additional archived category / HistGB | Marginal Split Conformal | 90.73% | 3.80% | 99.30% | 0.50% | 0.20% |
| 10 min / additional archived category / HistGB | Mondrian Class-Conditional | 89.72% | 90.75% | 32.89% | 13.32% | 53.79% |
| 10 min / additional archived category / HistGB | Immediate-feedback ACI ($\gamma = 0.01$) | 90.03% | 10.75% | — | — | 2.79% |
| 10 min / additional archived category / LR | Marginal Split Conformal | 90.69% | 5.95% | 98.79% | 0.85% | 0.36% |
| 10 min / additional archived category / LR | Mondrian Class-Conditional | 89.80% | 90.90% | 29.14% | 12.87% | 57.99% |
| 10 min / additional archived category / LR | Immediate-feedback ACI ($\gamma = 0.01$) | 90.03% | 11.40% | — | — | 3.32% |
| 5 min / additional archived category / HistGB | Marginal Split Conformal | 91.04% | 19.04% | 95.07% | 0.05% | 4.88% |
| 5 min / additional archived category / HistGB | Mondrian Class-Conditional | 89.82% | 90.54% | 33.86% | 13.49% | 52.64% |
| 5 min / additional archived category / HistGB | Immediate-feedback ACI ($\gamma = 0.01$) | 90.03% | 18.26% | — | — | 5.54% |

---


The adaptive replay updates after each final event label in event-start order, without a label-availability clock. It is an immediate-feedback diagnostic. For the ten-minute issue, gradient-boosting, October 2024 case, empty sets constitute 2.52% in addition to 2.79% two-label sets. Both require an explicit decision rule. Positive-class coverage is conditional on a true positive outcome and is not the precision of singleton-positive predictions. The separate optimization traces use different fitting procedures; in particular, the stochastic-gradient diagnostic is not the fitted logistic-regression model used for scoring.

## Supplementary Note 4: Microscopic comparisons and complete-demand accounts

### 4.1 Finite-horizon demand accounting and phase constraints

The simulations use a one-second step, disabled teleportation, specified minimum greens, three-second yellow intervals and two-second all-red intervals. The 2,640 test records report vehicle accounting $N_{\mathrm{demand}} = N_{\mathrm{arrived}} + N_{\mathrm{unfinished}} + N_{\mathrm{unentered}}$, zero teleports and zero counted direct transitions from green to red. These checks do not establish all conflict, pedestrian or jurisdiction-specific safety constraints. The calibration code specifies a further 490 calls including ten fixed-timing evaluations; their complete per-run checks are not contained in the test summary. The reported finite-horizon delay metric is $\sum_{v \in \mathrm{entered}} (\mathrm{departDelay}_v + \mathrm{timeLoss}_v) + \sum_{v \in \mathrm{unentered}} \max(0, T_{\mathrm{end}} - t_{\mathrm{depart}, v})$. SUMO time loss is referenced to current allowed speed; incident speed-limit changes and additional free-flow diversion distance mean this is not automatically a common-OD total travel-time difference.

### 4.2 Parameter selection on five development seeds

Both capacity-weighted adaptation and storage-aware holding underwent identical 24-candidate parameter grid on five disjoint development seeds (201..205, strictly excluded from test seeds 401..430), minimizing composite objective $\text{obj} = \text{mean\_delay\_vehh} + 0.05 \times \text{mean\_lockup\_pct}$:

| Real-OSM corridor | Policy | Development delay (veh h) | Development lockup (%) | Development unentered (veh) | Selected parameters |
| :--- | :--- | ---: | ---: | ---: | :--- |
| SLC 700 E (SB-aligned) | fixed timing | 258.25 | 21.64% | 237.2 | Nominal fixed split ($g_{\mathrm{main}}=62\text{ s}, C=108\text{ s}$) |
| SLC 700 E (SB-aligned) | capacity-weighted adaptation | 52.37 | 8.68% | 0.0 | $\alpha=1.2, \gamma=0.20, \mathrm{inc\_drop}=0.80$ |
| SLC 700 E (SB-aligned) | storage-aware holding | 117.33 | 9.15% | 0.0 | $\theta_{\mathrm{lo}}=0.40, \theta_{\mathrm{hi}}=0.82, \kappa=0.50, f_{\min}=0.20$ |
| Paris Bd Saint-Germain | fixed timing | 168.88 | 21.85% | 87.8 | Nominal fixed split ($g_{\mathrm{main}}=46\text{ s}, C=80\text{ s}$) |
| Paris Bd Saint-Germain | capacity-weighted adaptation | 177.81 | 24.28% | 122.2 | $\alpha=4.2, \gamma=0.45, \mathrm{inc\_drop}=0.55$ |
| Paris Bd Saint-Germain | storage-aware holding | 167.84 | 24.56% | 83.2 | $\theta_{\mathrm{lo}}=0.30, \theta_{\mathrm{hi}}=0.70, \kappa=0.50, f_{\min}=0.20$ |

### 4.3 Geometry and coordination sensitivity ($L_{\mathrm{crit}} = 300\text{ m}$, twenty seeds, 700 runs)

| Upstream block $L_{\mathrm{up}}$ | Baseline delay (veh h, lockup %, unentered.) | storage-aware holding vs base (95% CI) | fixed-duration holding vs base (95% CI) | holding without an extension vs base (95% CI) | capacity-weighted adaptation vs base (95% CI) | queue-pressure adaptation vs base (95% CI) | local retiming vs base (95% CI) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 120 m | 111.94 (17.6%, 28.9) | $+69.38\%$ ($-1.3, +170.2$) | $+109.12\%$ ($+42.2, +205.5$) | $+48.16\%$ ($-18.8, +149.6$) | $+70.23\%$ ($+1.0, +166.7$) | $+138.41\%$ ($+47.2, +271.4$) | $+87.49\%$ ($+12.0, +186.5$) |
| 180 m | 84.85 (13.2%, 30.2) | $+32.99\%$ ($-35.0, +149.3$) | $+8.30\%$ ($-49.1, +115.5$) | $+28.46\%$ ($-41.5, +150.1$) | $+61.97\%$ ($-20.5, +211.7$) | $+51.96\%$ ($+17.5, +126.1$) | $+95.34\%$ ($-4.8, +260.3$) |
| 250 m | 142.76 (19.8%, 80.7) | $-10.08\%$ ($-49.3, +58.1$) | $+22.24\%$ ($-40.2, +142.2$) | $-20.06\%$ ($-54.0, +59.8$) | $+7.47\%$ ($-42.3, +89.9$) | $-13.49\%$ ($-53.0, +71.9$) | $+2.13\%$ ($-44.9, +104.6$) |
| 350 m | 165.49 (19.9%, 85.0) | $-40.15\%$ ($-59.6, +2.4$; 0.0 unentered.) | $-31.21\%$ ($-60.3, +31.3$) | $-21.74\%$ ($-55.9, +47.4$) | $-9.73\%$ ($-50.3, +76.9$) | $-26.75\%$ ($-58.1, +35.5$) | $-31.63\%$ ($-51.5, +15.3$) |
| 480 m | 60.36 (16.6%, 17.8) | $+32.61\%$ ($-49.6, +207.0$) | $+3.45\%$ ($-56.9, +140.5$) | $+58.99\%$ ($-33.6, +255.3$) | $+89.36\%$ ($-22.6, +321.2$) | $+220.74\%$ ($+77.8, +531.0$) | $+59.14\%$ ($+23.9, +151.3$) |

### 4.4 OpenStreetMap-derived corridor comparison without diversion (thirty test seeds, 420 runs)

| Corridor | Policy | Mean delay (veh h) | Mean delay ($\text{s veh}^{-1}$) | Ensemble % vs base (95% CI) | Paired median % | Critical lockup % | Mean unentered (deadlock %) | Collisions |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SLC 700 E (SB) | fixed timing | 168.67 | 230.7 | $0.00\%$ | $0.00\%$ | 12.06% | 90.2 (17%) | 0 |
| SLC 700 E (SB) | fixed-duration holding | 152.57 | 208.8 | $-9.54\%$ ($-37.7, +29.6$) | $-5.52\%$ | 13.13% | 69.9 (13%) | 0 |
| SLC 700 E (SB) | holding without an extension | 153.17 | 209.4 | $-9.19\%$ ($-34.1, +27.6$) | $-5.36\%$ | 12.26% | 52.1 (10%) | 0 |
| SLC 700 E (SB) | capacity-weighted adaptation | 171.40 | 234.7 | $+1.62\%$ ($-31.3, +43.7$) | $-39.83\%$ | 19.37% | 182.4 (37%) | 0 |
| SLC 700 E (SB) | storage-aware holding | 198.69 | 271.3 | $+17.80\%$ ($-16.2, +62.1$) | $-0.33\%$ | 16.38% | 146.0 (30%) | 0 |
| SLC 700 E (SB) | local retiming | 250.69 | 344.2 | $+48.63\%$ ($+7.8, +103.3$) | $+49.42\%$ | 19.31% | 173.7 (40%) | 0 |
| SLC 700 E (SB) | queue-pressure adaptation | 393.86 | 539.0 | $+133.51\%$ ($+72.6, +206.1$) | $+200.89\%$ | 39.33% | 440.5 (70%) | 0 |
| Paris BSG (EB) | fixed timing | 159.96 | 310.1 | $0.00\%$ | $0.00\%$ | 22.46% | 76.6 (100%) | 2 |
| Paris BSG (EB) | fixed-duration holding | 170.21 | 330.0 | $+6.41\%$ ($+2.8, +10.6$) | $+3.19\%$ | 24.53% | 116.2 (100%) | 0 |
| Paris BSG (EB) | storage-aware holding | 172.37 | 334.5 | $+7.76\%$ ($+1.9, +14.6$) | $-0.68\%$ | 24.97% | 115.7 (100%) | 2 |
| Paris BSG (EB) | holding without an extension | 173.08 | 335.8 | $+8.21\%$ ($+3.1, +14.1$) | $+2.71\%$ | 25.19% | 128.6 (100%) | 0 |
| Paris BSG (EB) | capacity-weighted adaptation | 185.93 | 360.4 | $+16.24\%$ ($+10.4, +22.5$) | $+9.82\%$ | 24.67% | 152.4 (100%) | 0 |
| Paris BSG (EB) | queue-pressure adaptation | 191.62 | 371.1 | $+19.80\%$ ($+14.3, +25.7$) | $+15.17\%$ | 34.71% | 163.8 (100%) | 0 |
| Paris BSG (EB) | local retiming | 192.22 | 373.0 | $+20.17\%$ ($+14.3, +26.8$) | $+9.36\%$ | 18.51% | 169.9 (100%) | 0 |

Direct paired changes in the reported delay metric (storage-aware holding versus comparator, $N = 30$) in Salt Lake City are $-49.55\%$ ($-62.81, -32.66$; win rate $73.3\%$) against the queue-pressure adaptation, $-20.74\%$ ($-44.90, +12.41$; $73.3\%$) against local retiming, $+15.92\%$ ($-17.36, +67.12$) against the capacity-weighted adaptation, $+30.23\%$ ($-3.50, +76.92$) against fixed-duration holding, and $+29.72\%$ ($+0.41, +69.11$) against holding without an extension. Paris estimates are $-10.33\%$ ($-15.70, -4.67$; win rate $80.0\%$), $-10.05\%$ ($-16.62, -2.59$; $76.7\%$), and $-7.29\%$ ($-13.44, +0.09$; $76.7\%$) against local retiming, queue-pressure and capacity-weighted adaptations, respectively. Paris point changes against holding without an extension and fixed-duration holding are $-0.41\%$ and $+1.27\%$. Intervals containing zero do not establish a directional difference.

### 4.5 Complete movement-subgroup absolute and relative delay ledger ($N = 30$ seeds, no diversion)

| Corridor | Movement subgroup | Mean vehicles | fixed timing ($\text{s veh}^{-1}$) | storage-aware holding ($\text{s veh}^{-1}$, $\Delta\text{ s veh}^{-1}$) | storage-aware holding % vs base (95% CI) | capacity-weighted adaptation ($\text{s veh}^{-1}$, $\Delta\text{ s veh}^{-1}$) | Capacity-weighted policy % vs base |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| SLC 700 E | affected arterial (SB) | 1,025.7 | 354.3 | 410.9 ($+56.7$) | $+15.6\%$ ($-8.9, +45.6$) | 226.8 ($-127.4$) | $-36.5\%$ |
| SLC 700 E | opposing arterial (NB) | 636.9 | 230.1 | 265.5 ($+35.4$) | $+15.1\%$ ($-28.8, +77.5$) | 362.7 ($+132.6$) | $+59.0\%$ |
| SLC 700 E | critical cross street (600 S) | 245.0 | 93.9 | 115.7 ($+21.8$) | $+25.9\%$ ($-21.1, +99.2$) | 147.8 ($+53.9$) | $+56.5\%$ |
| SLC 700 E | upstream cross streets | 480.2 | 128.1 | 159.4 ($+31.4$) | $+26.2\%$ ($-26.8, +116.8$) | 196.6 ($+68.6$) | $+52.2\%$ |
| SLC 700 E | downstream cross streets | 240.1 | 49.5 | 77.5 ($+28.0$) | $+59.9\%$ ($-15.6, +196.3$) | 95.0 ($+45.5$) | $+91.8\%$ |
| Paris BSG | affected arterial (EB) | 638.9 | 582.5 | 627.1 ($+44.6$) | $+7.6\%$ ($+2.3, +13.7$) | 704.8 ($+122.3$) | $+20.9\%$ |
| Paris BSG | critical cross street | 411.2 | 123.8 | 104.7 ($-19.1$) | $-15.5\%$ ($-17.2, -13.7$) | 100.7 ($-23.0$) | $-18.5\%$ |
| Paris BSG | upstream cross streets | 350.7 | 310.6 | 381.6 ($+70.9$) | $+21.9\%$ ($+7.6, +38.5$) | 382.7 ($+72.0$) | $+23.1\%$ |
| Paris BSG | downstream cross streets | 454.6 | 93.1 | 93.4 ($+0.3$) | $+0.4\%$ ($-0.6, +1.5$) | 92.8 ($-0.3$) | $-0.3\%$ |

### 4.6 Parallel-bypass diversion sensitivity (B1 20% and B2 40%, $N = 20$ seeds, 400 runs)

| Corridor & bypass share | Baseline delay (veh h, lockup %, unentered.) | storage-aware holding vs same-div base (95% CI; lockup %, unentered.) | fixed-duration holding vs base (95% CI) | capacity-weighted adaptation vs base (95% CI) | queue-pressure adaptation vs base (95% CI) |
| :--- | :--- | :--- | ---: | ---: | ---: |
| SLC 700 E, 20% (500 E) | 211.94 (18.66%, 163.7) | **$-53.12\%$** ($-65.24, -29.73$; 8.28%, **0.0**) | $-34.89\%$ ($-61.18, +21.93$) | $-20.10\%$ ($-51.47, +29.29$) | $+43.59\%$ ($-11.45, +141.19$) |
| SLC 700 E, 40% (500 E) | 164.53 (14.32%, 95.6) | $-36.41\%$ ($-58.00, +4.30$; 8.83%, 19.1) | $-25.62\%$ ($-49.23, +8.17$) | $-38.71\%$ ($-72.54, +20.25$) | $+54.70\%$ ($-8.01, +163.72$) |
| Paris BSG, 20% (Left Bank) | 172.15 (22.56%, 111.0) | $-5.43\%$ ($-12.69, +3.53$; 25.12%, 79.2) | $-3.36\%$ ($-11.02, +5.61$) | $+1.59\%$ ($-8.08, +13.35$) | $+4.41\%$ ($-3.11, +13.56$) |
| Paris BSG, 40% (Left Bank) | 156.14 (22.81%, 60.1) | $-2.88\%$ ($-11.78, +7.68$; 25.48%, 49.0) | $+7.68\%$ ($+0.14, +16.23$) | $+9.45\%$ ($+0.36, +19.50$) | $+8.25\%$ ($-0.93, +17.50$) |

### 4.7 Complete 9-point dispatch-delay sweep ($\tau_{\mathrm{blind}} \in [0, 420]\text{ s}$, $N = 20$ seeds, 1,080 runs)

| Corridor & policy | 0 s | 30 s | 60 s | 90 s | 120 s | 180 s | 240 s | 300 s | 420 s |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SLC storage-aware holding | $+23.4\%$ | $+19.1\%$ | $-10.8\%$ | $-2.3\%$ | $+9.8\%$ | $+7.1\%$ | $+26.7\%$ | $+4.5\%$ | $+1.4\%$ |
| SLC fixed-duration holding | $-9.2\%$ | $+8.3\%$ | $-11.8\%$ | $+9.9\%$ | $-20.8\%$ | $-15.0\%$ | $+50.8\%$* | $-1.7\%$ | $+7.2\%$ |
| SLC capacity-weighted adaptation | $+83.6\%$* | $+10.2\%$ | $+90.4\%$* | $+30.0\%$ | $+95.4\%$* | $+100.5\%$* | $+1.8\%$ | $+28.1\%$ | $+87.8\%$* |
| Paris storage-aware holding | $+8.5\%$* | $+6.7\%$ | $+6.3\%$ | $+2.7\%$ | $+1.9\%$ | $+2.1\%$* | $+6.0\%$* | $-3.4\%$* | $+4.9\%$* |
| Paris fixed-duration holding | $+5.2\%$* | $+5.7\%$* | $+7.5\%$* | $+4.1\%$* | $+3.2\%$* | $+10.1\%$* | $+5.3\%$* | $+3.2\%$ | $+9.5\%$* |
| Paris capacity-weighted adaptation | $+8.3\%$* | $+19.9\%$* | $+13.3\%$* | $+5.1\%$ | $+15.2\%$* | $+12.9\%$* | $+10.4\%$* | $+14.6\%$* | $+13.9\%$* |

Asterisks (*) denote $95\%$ paired bootstrap intervals excluding zero.

### 4.8 Equal-action-space directional-phase sensitivity on Salt Lake City ($N = 20$ seeds, 40 runs)

Granting identical southbound-only metering phase authority to both directional capacity-weighted adaptation and directional storage-aware holding (protecting the $862.3\text{ veh h}^{-1}$ northbound opposing stream; $0$ collisions, $0$ teleports, $0$ safety violations) yielded:

| Policy (directional SB-only authority) | Mean delay (veh h, $\text{s veh}^{-1}$) | Ensemble % vs base (95% CI) | Paired median % | Seed win rate | Critical spill occ (s, % vs base) | Mean unentered (deadlock %) | Main affected (SB) vs base | Main opposing (NB) vs base |
| :--- | :--- | ---: | ---: | ---: | :--- | ---: | ---: | ---: |
| directional capacity-weighted adaptation | 109.07 (149.1) | $-32.90\%$ ($-55.81, +4.69$) | $-31.15\%$ | 80.0% | 697.0 ($-14.43\%$, $-24.3, -2.8$) | 30.9 (15%) | $-39.5\%$ ($-56.6, -15.6$) | $-15.9\%$ ($-49.7, +50.2$) |
| directional storage-aware holding | 152.29 (208.4) | $-6.31\%$ ($-41.31, +47.98$) | $-10.48\%$ | 70.0% | 925.2 ($+13.59\%$, $-3.8, +35.8$) | 50.8 (10%) | $+0.9\%$ ($-27.4, +40.4$) | $-31.3\%$ ($-64.8, +31.1$) |

Direct paired comparison directional storage-aware holding versus directional capacity-weighted adaptation: $+39.63\%$ ($-12.75, +115.82$, paired median $+33.18\%$, directional storage-aware holding win rate $20.0\%$).

---

## Supplementary Note 5: Data sources and licensing

| Dataset | Geographic scope | Native resolution | Time period used | Measurement | Access / license |
| :--- | :--- | :--- | :--- | :--- | :--- |
| USDOT FHWA NGSIM [36] | Peachtree St (Atlanta), Lankershim Blvd (LA) | 0.1 s vehicle trajectories | 2005–2006 field campaigns | Movement-resumption and distance-threshold queue proxies | Public domain (doi:10.21949/1504477) |
| UDOT ATSPM [50] | Salt Lake City 700 East (10 signals; Signal 7181) | 0.1 s hardware events & loops | May 2018 (31 days) | Preemption inputs, phase starts and advance-loop occupancy | CC-BY 4.0 (doi:10.5281/zenodo.8229485) |
| Songdo Traffic [34] | Songdo, South Korea (3 intersections, 21 legs) | 1 s aerial trajectories | 6 peak sessions | Local single-approach wave kinematics only | CC-BY 4.0 (doi:10.5281/zenodo.17924857) |
| TraffiDent California [33] | California statewide freeways | 5-min loops + CHP incidents | Apr/May & Sep/Oct 2023–2024 | Speed/occupancy archive proxy (strict prior-month baseline) | Open academic release (NeurIPS 2025) |
| Paris Open Data | Paris permanent loop network | 1-h permanent loops + closures | 110 days (Europe/Paris) | Hourly occupancy proxy (strict past-only baseline) | Open Licence Etalab 2.0 (opendata.paris.fr) |
| Austin Open Data | Austin arterial Bluetooth + 911 incidents | 15-min link travel time | May/Oct 2019, Mar 2021 (America/Chicago) | Link travel-time proxy (null control) | Public domain (data.austintexas.gov) |
| OpenStreetMap | SLC 700 E & Paris Bd Saint-Germain | Verbatim street geometry | Snapshot exported for SUMO | Corridor-plus-bypass microscopic simulation | ODbL (openstreetmap.org/copyright) |

Reference numbers follow the main article. Dataset identifiers distinguish the NGSIM archive [36], the ATSPM data release [50], the Songdo release and the municipal source tables from methodological papers describing the corresponding measurement technologies.

### Measurement and interpretation limits

The trajectory queue proxy uses observed coordinate limits and aggregates slow vehicles across lanes; the existing first-crossing flag does not inspect the complete pre-resumption history. UDOT phase-transition timing and historical detector mappings require a separate metadata reconstruction before their derived wave-regime labels are used as physical validation. Paris real and comparison cohorts are not fully paired, and Austin's candidate-chain uniqueness is not an independent incident-direction observation. Archive outcome availability conditions the predictive cohort; final event fields do not establish their real-time availability. The geometry sensitivity also changes travel and offsets, all five storage-aware-holding intervals include zero, and custom pressure-control results cannot be attributed to the published algorithms. Six subgroup definitions do not by themselves demonstrate that every subgroup benefits in the favorable diversion scenario.
