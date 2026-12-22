# Supplementary Information: Avoidable costs of probing for urban queue spillback

## Executive evidence dossier for editors and referees

This curated Supplementary Information organizes only the theoretical derivations, algorithms, empirical audits and counterfactual tables directly supporting claims in the main text. All raw per-cell, per-city and per-history vectors are exported in the accompanying Source Data CSVs (`Source_Data_Fig1.csv`–`Fig6.csv`, `Source_Data_FigS1_osm40.csv`) and repository archive.

| Core scientific claim / question | Key quantitative evidence (with scope boundary) | Main text | SI locator | Source Data |
|---|---|---|---|---|
| **Q1 · Propagation past reopening** | Two-front shadow iff $\Phi < 1 \land \Psi > 1$; Peachtree 35/148 grow (0/148 first post cross); UDOT 43.5% post-green; CTM $0.448$ vs fixed LTM $0.485$; CA $2.39\text{--}2.77\times$; Paris 1-h reversal $-8.72$ pp | Fig. 1a, Fig. 2 | Sec. 1–2; Tables S1–S3; Fig. S1 | Fig2, FigS1 |
| **Q2 · Observation grain & conformal recall** | 6-m loop 10-s PPV 16.3%/23.9% vs 300-s washout 68.2%/46.7%; CA AUROC $0.7484$ $[0.7451, 0.7495]$; 29-missing joint recall diff $+2.99$ to $+3.67$ pp; SLC $B_A$ flips $+5.31 \to -29.54$ | Fig. 3 | Sec. 2–3; Tables S2, S5 | Fig3 |
| **Q2→Q3 · Pre-actuation observability** | BCN 37/44 probes (176/208 = 84.6% $\{1\}$ alerts) hit $\le 70$ s yet drove 64.8% ($+7.37$) of single-probe delay vs 7 unresolved ($+4.00$, $2.87\times$/probe); SLC 20% 8/8 pre-70 s $= 0.000$; SLC 3-world neg. cov. 67.0%–73.0% | Fig. 1a, Fig. 5 | Alg. S1–S2; Tables S6–S8a | Fig5 |
| **Q3 · Post-window burden & offset co-occurrence** | Uncond. probing adds $+13.96$ $[+6.42, +21.49]$ (BCN 0%); single-probe $+1.51$ in-win vs $+9.86$ post-win; later departures $+7.00$ ($+4.08$ art., $+1.60$ crit., $+1.33$ up.; $+191$ unent. / $+767$ unfin. $= +958$); 43/44 persistent offset shift (39/44 all cycles; co-occurrence only) | Fig. 6b | Table S8a–S8b | Fig6 |
| **Q3 · Cancel-only isolation & headroom boundary** | Exact split $(G-P)=(B-P)+(G-B)$ across 60 histories (0/960 true-online label disagr.): BCN $G-P = B-P = -10.84$ ($G-B = 0.00$; Fieller 77.7% $[48.3\%, 125.9\%]$; 4/36 lagged-guard sat., 35/36 green shift) vs **always meter $G-A = +39.92$** (3/3 active pos.); SLC guard-saturated (5/7, 7/8) $\to -29.40$ ($P=0.5000$) & $0.00$ ($P=\text{—}$) | Fig. 1c, Fig. 6a,c–d, Table 1 | Alg. S2; Tables S9a–S9b | Fig1, Fig6 |
| **Q3 · Pre-registered unseen 40-history OOS transfer** | Frozen 0% model, zero refit (locked 19 Dec 2026): unseen 0% $G-P = -10.70$ (61.6% rec., $G-A = +52.99$); 5-s noisy sensor $-8.82$ (50.8% rec., 0 FP on $y=0$); unseen 20% Rosselló OSM bypass $-6.49$ (66.9% rec., $G-A = +31.12$) | Fig. 1c, Fig. 6a, Table 1 | Tables S10a–S10b, S11 | Fig1, Fig6 |

## Section 1: Kinematic boundaries, formal checks and exact algorithms

**Two-front shadow condition & signal secant.** Under a triangular fundamental diagram ($v_f, w > s > 0, k_b, k_c$) and complete blockage ($q_{\mathrm{res}} = 0$) of duration $\Delta = t_c - t_0$ from initial queue $x_0 \ge 0$ below $L > x_0$, the queue tail propagates at $s = q_{\mathrm{in}} / (k_b - k_{\mathrm{in}})$ and meets the reopening wave at $x^* = w(x_0 + s\Delta)/(w - s)$. Defining reach $\Phi = (x_0 + s\Delta)/L$ and shadow index $\Psi = \Phi + s/w$, post-reopening upstream contact occurs strictly after $t_c$ for positive duration $\tau_{\mathrm{obs}} = (L/s)(\Psi - 1) > 0$ if and only if $\Phi < 1$ and $\Psi > 1$ ($\Psi = 1$ yields zero-duration grazing $x^* = L$; $\Psi < 1$ yields $x^* < L$). Across an intervening signal with effective green ratio $\gamma \in (0, 1)$, the average-service secant slope satisfies $\bar{w}_{\mathrm{sec}}(\gamma) = \gamma w / [1 + (1 - \gamma)w / v_f] < \gamma w$; under green-scaled inflow $q_{\mathrm{in}} = a \gamma q_{\mathrm{cap}}$ ($a \in (0, 1), q_{\mathrm{res}} = 0$), $s/\bar{w}_{\mathrm{sec}}(\gamma)$ is strictly decreasing in $\gamma$, whereas partial residual flow ($q_{\mathrm{res}} > 0$) can reverse that monotonicity. Thirty finite algebraic identities—including Proposition 30 proving single-step conditional IPW unbiasedness for pre-actuation-gated probing given pre-probe history $\mathcal{F}_i$ (excluding independent coin $U_i$, with $U_i \perp D_i \mid (\mathcal{F}_i, H_i)$)—were mechanically checked in Lean 4 with zero warnings, zero `sorry` and zero custom axioms (Table S1).

### Table S1 | Evidence-tier boundaries and grouped scope of the 30 Lean 4 algebraic checks

| Study tier / Formal group | Objects & count | Proven / verified scope | Explicit non-claim boundary |
|---|---|---|---|
| Field propagation archives (5 cities) | NGSIM (394 cycles), UDOT (5,471), CA (67,249 pairs), Paris (149), Austin (50) | Post-release queue growth, arrival timing, 1-step-fixed LTM vs CTM, grain-dependent contrast | Observational components only; not field signal-intervention trials |
| California retrospective replay | Nov 2024 ($n=13,969$, $M=29$ censored), variable 10–470 min window | Exact $2^M$ AUROC bounds, $2\times 2$ conformal coverage vs $\{1\}$ recall & joint $2^{29}$ bounds | Archive-derived end times & duration admission; not live control |
| Mapped SUMO corridors (3 cities) | SLC (402 m), Paris (202 m, stopped), BCN (151 m); 20 4-shift histories/stratum | Common-seed paired contrasts, 3-world coverage, cancel-only split, 40 unseen OOS histories | Assumes $t_0+60$ s dispatch, $t_0+70$ s enablement & 1-s labels when $A_i=0$ |
| Lean 4 Group A: Two-front & signal bounds | Propositions 1–14 (integer/rational kinematics) | Exact algebraic conditions for $\Phi, \Psi, \tau_{\mathrm{obs}}, \bar{w}_{\mathrm{sec}}$ and partial-closure reversal | Finite triangular-FD algebra; does not certify microsimulation physics |
| Lean 4 Group B: Selection, cost & gating IPW | Propositions 15–30 (incl. Prop. 30 conditional IPW) | Four-regime break-even $B(p)$, trigger-conditional $B_A$, single-step conditional IPW unbiasedness | Single-step conditional identity; does not prove multi-step sequential coverage |

**Exact green-time actuation mapping & worked trace (Barcelona).** Nominal cycle/green/clearance plans $(C, g_{\mathrm{main}}, g_{\mathrm{cross}}, y, a_r, g_{\min})$ are $(108, 62, 36, 3, 2, 12)$ s on SLC ($g_{\max} = 86$ s), $(80, 50, 20, 3, 2, 12)$ s on Paris ($g_{\max} = 58$ s), and $(90, 52, 28, 3, 2, 12)$ s on Barcelona ($g_{\max} = 68$ s), with $G_{\mathrm{tot}} = g_{\mathrm{main}} + g_{\mathrm{cross}}$. Every 1 s during active metering (or post-recovery hold: 60 s SLC, 28 s Barcelona, 24 s Paris), upstream intensity $h_d = \mathrm{clip}((0.65 - \rho_{\mathrm{up}}^{\mathrm{lag}})/0.40, 0, 1)$ (attenuated by $0.35\times$ during hold when $\rho_{\mathrm{crit}} < 0.22$) maps to upstream cut $g_{\mathrm{cut}} = \max(g_{\min}, \mathrm{round}(g_{\mathrm{main}} - h_d w_{\mathrm{hop}}(g_{\mathrm{main}} - t_{\mathrm{gm}})))$ with $w_{\mathrm{hop}} = 1.0$ (1st upstream) / $0.72$ (2nd upstream) and $t_{\mathrm{gm}} = \max(g_{\min}, \mathrm{round}(0.20 G_{\mathrm{tot}}))$ (no green trim whenever $h_d \le 0.02$). Recovery confirmation requires a 30-s minimum actuation lock followed by 15 consecutive seconds with 20-s trailing mean lagged speed $\ge 0.50 v_{\mathrm{ff}}$, 20-s trailing mean lagged storage-ratio density $\rho \le 0.25$, and instantaneous lagged halted count $\le 2$, or safety timeout $t_0 + 660$ s. *Worked trace (Barcelona, 52/28 s, lagged $\rho_{\mathrm{up}} = 0.35$):* $h_d = 0.75$, $t_{\mathrm{gm}} = 16$ s $\Rightarrow$ 1st-hop $g_{\mathrm{cut}} = 25$ s ($g_{\mathrm{cross}} = 55$ s), 2nd-hop $33$ s; during the 28-s post-recovery hold (e.g., $[727, 755)$ s at $\rho_{\mathrm{crit}} = 0.18$), $h_d$ drops to $0.2625$ giving 1st-hop $43$ s before returning to $52/28$ s at $t = 755$ s. California's retrospective replay separately uses static split-conformal rank $1 + \lceil(n-1)\min(1, \lceil(n+1)(1-\alpha)\rceil/n)\rceil$ (rank 92 at $n=100, \alpha=0.10$) vs delayed online updating ($\gamma = 0.01$, no probing) rank $1 + \lceil(n-1)(1-\alpha_t)\rceil$ (rank 91).

<!-- ALGO_BLOCK:S1 -->
**Algorithm S1: Downstream-anchored critical-approach queue-extension operator (1-s primary vs 5-s sensitivity), strict through-lane check and internal-link sensitivity**

- **Input:** Ordered critical-approach external edges $\mathcal{E}_{\mathrm{crit}} = (e_1, \dots, e_M)$ (total length $L_{\mathrm{ext}}$; blocked edge $e_{\mathrm{blk}} \notin \mathcal{E}_{\mathrm{crit}}$); thresholds $v_{\mathrm{thr}} = 1.5\,\mathrm{m\,s^{-1}}$, $\delta_{\mathrm{end}} = 25.0\,\mathrm{m}$, $\delta_{\mathrm{gap}} = 15.0\,\mathrm{m}$; post-issue window $\mathcal{T}_{\mathrm{post}} = (t_0 + 60, \min(T_{\mathrm{end}} - 1, t_0 + 1200)] \cap \mathbb{Z}$ (pre-actuation gap $(t_0 + 60, t_0 + 70]$); legal connection graph $\mathcal{G}_{\mathrm{conn}}$ and junction internal lanes $\mathcal{E}_{\mathrm{int}}$. **Output:** Primary 1-s label $y_{\mathrm{chain},25}$, pre-actuation flag $y_{\mathrm{pre\text{-}act}}$, 5-s sustained sensitivity $y_{\mathrm{chain,5s}}$, and legal through-lane / internal-link variants.
1. **ChainHit($\mathcal{V}_t, L_{\mathrm{tot}}$):** Sort slow vehicles ($v \le 1.5\,\mathrm{m\,s^{-1}}$) by upstream front-bumper distance $d_f(v)$ from stop line. If $m = 0$ or $d_f(v_0) > 25.0\,\mathrm{m}$, return $0$. Seed $\mathcal{Q} \leftarrow \{v_0\}$, $d_{\mathrm{tail}} \leftarrow d_r(v_0)$. For $k = 1 \dots m-1$: if $d_f(v_k) - d_{\mathrm{tail}} \le 15.0\,\mathrm{m}$, append $v_k$ and update $d_{\mathrm{tail}} \leftarrow \max(d_{\mathrm{tail}}, d_r(v_k))$; else break. Return $\mathbf{1}[d_{\mathrm{tail}} \ge L_{\mathrm{tot}} - 25.0\,\mathrm{m}]$.
2. **Primary 1-s vs 5-s sensitivity:** Evaluate $h_t^{\mathrm{pool}} = \mathrm{ChainHit}(\mathcal{V}_t^{\mathrm{ext}}, L_{\mathrm{ext}})$ at each integer second $t \in \mathcal{T}_{\mathrm{post}}$. Set $y_{\mathrm{chain},25} = \mathbf{1}[\max_{t \in \mathcal{T}_{\mathrm{post}}} h_t^{\mathrm{pool}} = 1]$, $y_{\mathrm{pre\text{-}act}} = \mathbf{1}[\max_{t \in (t_0+60, t_0+70]} h_t^{\mathrm{pool}} = 1]$, and $y_{\mathrm{chain,5s}} = \mathbf{1}[\exists\, t : \{t, \dots, t+4\} \subseteq \mathcal{T}_{\mathrm{post}} \land \prod_{r=0}^{4} h_{t+r}^{\mathrm{pool}} = 1]$.
3. **Through-lane & internal-link sensitivities:** Build legal end-to-end tracks $\mathcal{P}_{\mathrm{thr}}$ strictly via explicit XML connections in $\mathcal{G}_{\mathrm{conn}}$ (excluding dead-end drop lanes such as Paris curb lane L0) and re-evaluate $1\text{-s}$ and $5\text{-s}$ indicators on $\mathcal{E}_{\mathrm{crit}}$ and $\mathcal{E}_{\mathrm{phys}} = \mathcal{E}_{\mathrm{crit}} \cup \mathcal{E}_{\mathrm{int}}$.
<!-- /ALGO_BLOCK:S1 -->

<!-- ALGO_BLOCK:S2 -->
**Algorithm S2: Augmented vs capped Mondrian ACI, cancel-only and pre-actuation-gated probing, noisy-sensor stress test, and true online continuation replay**

- **Input:** Target $\alpha = 0.10$, step $\gamma = 0.04$, clip $[0.001, 0.999]$, probe rate $q = 0.20$, $\mathsf{mode} \in \{\mathrm{augmented}, \mathrm{capped}\}$, policy $\mathsf{pol} \in \{\mathrm{Censored}, \mathrm{Probe\text{-}20}, \mathrm{PreAct\text{-}Sense}, \mathrm{Cancel\text{-}Only}, \mathrm{PreAct\text{-}Gated}, \mathrm{Gated\text{-}Noisy}\}$; sorted calibration pools $\mathbf{s}^{(y)}$; 4-shift history $s \in \{1..4\}$ ($H = 5{,}400\,\mathrm{s}$; cumulative clock $T_{\mathrm{abs}} = (s-1)H+t$) with 4 non-overlapping disruptions/shift ($t_i = 600 + 900k \pm 30\,\mathrm{s}$, issue $t_i + 60\,\mathrm{s}$, enablement $t_i + 70\,\mathrm{s}$, cutoff $\tau_{\mathrm{hor},i} = \min(H-1, t_i+1200\,\mathrm{s})$, independent $U_i \sim \mathrm{Uniform}(0, 1)$). **Output:** Action sequence $(A_1, \dots, A_{16})$, executed metering green-seconds, fixed-holdout $Y_i(\mathcal{H}_i, 0; \pi_0)$ and true online continuation $Y_i(\mathcal{H}_i, 0; \pi_{>i}^{\mathrm{online}})$.
1. **Quantile operator $Q(\mathbf{s}^{(y)}, \alpha_y; \mathsf{mode})$:** Return $1$ if $n_y = 0$ or $\alpha_y \le 0$; else set $k = \lceil (n_y + 1)(1 - \alpha_y) \rceil$. Under `augmented`, return $1$ if $k > n_y$ else $s^{(y)}_{(\max(1, k))}$; under `capped`, return $s^{(y)}_{(\min(\max(1, k), n_y))}$.
2. **Cross-shift feedback & policy execution:** Initialize $\mathcal{Q}_{\mathrm{fb}} \leftarrow \emptyset$, $(\alpha_0, \alpha_1) \leftarrow (\alpha, \alpha)$ once per history (persisting across shifts while traffic resets). At each disruption issue $T_{\mathrm{issue},i}$, pop matured entries ($T_{\mathrm{avail}} \le T_{\mathrm{issue},i}$) updating $\alpha_y \leftarrow \mathrm{clip}(\alpha_y + \gamma w (\alpha - \mathrm{err}), 0.001, 0.999)$, form $\hat{C}_i = \{0 : \hat{p}_i \le Q(\mathbf{s}^{(0)}, \alpha_0)\} \cup \{1 : 1 - \hat{p}_i \le Q(\mathbf{s}^{(1)}, \alpha_1)\}$, and set $I_{\mathrm{alert},i} = \mathbf{1}[\hat{C}_i = \{1\}]$ (never actuate on $\emptyset$). Monitor pre-actuation hit $y_{\mathrm{pre},i} \in \{0, 1\}$ over $(t_i+60, t_i+70]$ (under $\mathrm{Gated\text{-}Noisy}$, replace by $\tilde{y}_{\mathrm{pre},i}$ with 5-s lag [$t_{\mathrm{hit}} \le t_i+65$], 10% FN on detectable hits, and 2% FP on all non-detectable $\{1\}$ alerts—unresolved or post-65 s hits):
   - Non-alert ($I_{\mathrm{alert},i}=0$): $A_i \leftarrow 0$, observe $y_{\mathrm{obs},i}$ and push with $w_i \leftarrow 1$.
   - $\mathrm{Probe\text{-}20}$ ($P$): if $U_i < q$, probe ($A_i \leftarrow 0$, push $y_{\mathrm{obs},i}$ with $w_i \leftarrow 1/q = 5$); else meter ($A_i \leftarrow 1$, censored).
   - $\mathrm{Cancel\text{-}Only}$ ($B$): if $y_{\mathrm{pre},i}=1$, cancel pending probe ($U_i < q$) and meter ($A_i \leftarrow 1$) while preserving $P$'s exact feedback rule (push $y_{\mathrm{obs},i}=1$ with $w_i \leftarrow 5$ iff $U_i < q$, else censored); if $y_{\mathrm{pre},i}=0$, probe iff $U_i < q$ ($w_i \leftarrow 5$), else meter (censored).
   - $\mathrm{PreAct\text{-}Gated}$ ($G$) & $\mathrm{Gated\text{-}Noisy}$ ($G_{\mathrm{noisy}}$): let $g_i = y_{\mathrm{pre},i}$ (or $\tilde{y}_{\mathrm{pre},i}$). If $g_i = 1$, cancel any pending probe, meter ($A_i \leftarrow 1$) at $t_{\mathrm{act},i}$, and immediately push declared $y = 1$ with unit weight $w_i \leftarrow 1$ at $t_{\mathrm{act},i}$ across all triggered $\{1\}$ alerts (even on a noisy-sensor FP); if $g_i = 0$, probe ($A_i \leftarrow 0$, true $y_{\mathrm{obs},i}$, $w_i \leftarrow 5$) iff $U_i < q$, else meter (censored).
   - Metered actuation ($A_i=1$) & $\mathrm{PreAct\text{-}Sense}$ ($S$): actuate at $t_{\mathrm{act},i}$ under 10-s-lagged guard $h_d = \mathrm{clip}((0.65 - \rho_{\mathrm{up}}^{\mathrm{lag}})/0.40, 0, 1)$ and 15-s recovery detector (or $t_i+660$ s safety cap + hold); push $(1, \mathbf{1}[1 \notin \hat{C}_i], 1, T_{\mathrm{avail},i})$ iff $\mathsf{pol} = \mathrm{PreAct\text{-}Sense}$ and $y_{\mathrm{pre},i}=1$, else censored.
3. **Single-target counterfactual replay:** Evaluated uniformly on every slot $i$ (both alerted and non-alerted), replay shift $s$ from $t = 0$ with identical seed, demand, shift-start $(\alpha_0, \alpha_1, \mathcal{Q}_{\mathrm{fb}})$, and prefix $A_{<i}$ (verifying fork parity $|\hat{p}_i^{\mathrm{fork}} - \hat{p}_i| \le 10^{-9}$), intervene $\mathrm{do}(A_i = 0)$, and evaluate through $\tau_{\mathrm{hor},i}$: (i) *fixed-holdout* $Y_i(\mathcal{H}_i, 0; \pi_0)$ with $A_{>i} \leftarrow 0$; (ii) *true online continuation* $Y_i(\mathcal{H}_i, 0; \pi_{>i}^{\mathrm{online}})$ re-executing live features, scoring, quantiles, heap pops and gating on all later slots $j > i$ inside $\tau_{\mathrm{hor},i}$ (audited against fixed-future replay in Table S9a).
<!-- /ALGO_BLOCK:S2 -->

## Section 2: Empirical propagation and retrospective detection archives

**California 5-min loops, Paris 1-h reversal & Austin 15-min pairs.** California spans five months (72,348 mother incidents; 67,249 matched pairs; 5-min floored starts, rounded durations $\Delta \in [10, 240]$ min, 2-mi/15-min union-find clustering using archive-derived end times, retrospective longest-duration tie-breaking, second upstream station within 6.5 km). Onset propagation evaluates hits on $[t_0, t_0+2\Delta)$ and $\ge 75\%$ validity on $[t_0, t_c + \max(60\,\mathrm{min}, \Delta))$. Across the 31 exported phase cells (`Source_Data_Fig2.csv`), $\Phi \in [3, 100)$ holds 35.65% of incidents (23,976) and 34.37% of comparisons (23,112); five zero-control bins export `NA_zero_ctrl`. November 2024 forecasting issues **13,969** predictions at $t_0 + 10$ min over variable $[t_0+10, t_0+2\Delta)$ (10–470 min; 1,248 positives [8.95%], $M = 29$ censored; all-missing feature windows encode as 0.0 without a missingness mask). Holding issued prediction sets fixed across all $2^{29}$ completions proves static Mondrian $\{1\}$ alarm recall strictly exceeds delayed Mondrian on every completion: marginal bounds **39.47%–40.46%** vs **36.19%–37.09%** (+2.38 pp disjoint), and tighter **joint same-completion difference +2.99 pp (38/1272) to +3.67 pp (46/1253)** (Table S2). In **Paris** ($n = 149$ 1-h pairs, 62 day clusters; equal-length during-closure $[t_s, t_c)$ vs at-or-after-end $[t_c, t_c+\Delta)$), closures already congest during closure on 48/149 pairs vs 14/149 controls (un-hit risk set 9/101 vs 22/135), driving the narrow first-hit reversal ($-8.72$ pp, exact McNemar $P = 0.0192$). **Austin** 15-min Bluetooth segments ($n = 50$) showed 18.0% vs 20.0% average-speed drops ($P = 1.0$).

### Table S2 | California November 2024 retrospective replay (AUROC ladder & $2\times 2$ conformal $2^{29}$ bounds) and Paris 1-h four-state breakdown

| California replay tier / Conformal arm (Nov 2024, $n=13,969$; $M=29$) | Metric / Coverage | Sharp $2^{29}$ bounds / $\{1\}$ PPV & abstention | $\{1\}$ Recall (obs. / sharp $2^{29}$ / joint diff) |
|---|---|---|---|
| AUROC: Geometry + clock | 0.5954 | Exact $2^{29}$: $[0.5931, 0.5988]$ | ECE 0.0072 |
| AUROC: + Pre-incident flow | 0.6143 | Exact $2^{29}$: $[0.6123, 0.6166]$ | ECE 0.0105 |
| **AUROC: + Live 5-min detector** | 0.7484 | Exact $2^{29}$: $[0.7451, 0.7495]$ | ECE 0.0071 |
| AUROC: + Catalog incident type | 0.7583 | Exact $2^{29}$: $[0.7551, 0.7595]$ | ECE 0.0047 |
| AUROC: + Hindsight duration | 0.7842 | Exact $2^{29}$: $[0.7815, 0.7854]$ | ECE 0.0027 |
| AUROC: + Hindsight severity | 0.8516 | Exact $2^{29}$: $[0.8473, 0.8518]$ | ECE 0.0046 |
| Static unstratified (rank 92) | Marg. 91.15% / Pos. 1.20% | PPV 100.00%; abstain 0.24% | 0.08% |
| Delayed unstratified (rank 91) | Marg. 90.06% / Pos. 12.82% | PPV NA; abstain 4.39%; empty 3.24% iss. / 3.23% obs. | 0.00% |
| **Static Mondrian (rank 92)** | Marg. 90.10% / Pos. 89.82% | PPV 28.60%; abstain 56.60% | **40.22%** (502/1,248; $\{0,1\}$ 619); marg. **39.47–40.46%** |
| **Delayed Mondrian (rank 91)** | Marg. 89.99% / Pos. 89.58% | PPV 26.69%; abstain 56.95% | **36.94%** (461/1,248; $\{0,1\}$ 657); marg. **36.19–37.09%**; joint **+2.99 to +3.67 pp** |
| **Paris 1-h matched pairs ($n=149$, 62 day clusters)** | Overall prop. 38.26% vs 24.16% ($P=0.0025$) | Broad post-end 20.13% vs 18.12% ($P=0.74$) | **Narrow first-hit 6.04% vs 14.77% ($-8.72$ pp, $P=0.0192$)** |

### Table S3 | NGSIM trajectory outward bounds, Peachtree phase-file diagnostic and UDOT 1-step-fixed Newell LTM vs Godunov CTM

**NGSIM (Peachtree & Lankershim):** Across all 148 Peachtree union cycles (official FHWA signal logs; 542 ambiguous-length entities bounded in double precision), 111 shorten, 2 stay flat and 35 grow (median $-0.84$ m, range $-23.31$ to $+44.72$ m; outward bounds $[26, 27]$ for $\ge 5$ m and $[16, 18]$ for $\ge 10$ m; 0/148 first post-release crossings). At Intersection 5 NB (12:45–13:00 phase-file diagnostic), moving stop-line crossings span **190 frames across 84 distinct vehicles**: 90 green/yellow frames vs 100 red frames across 25 vehicles (frame-level median **8.9 s**, IQR 7.1–11.8 s). **UDOT Signal 7181 (5,471 weekday evening cycles):** Aligning Newell LTM's sending and inventory clocks removes a 1-step lag (Case 1 free-flow pulse $\tau_{\mathrm{ff}} = 7$ s: $0.50 \to 0.00$ veh; Case 2 saturated discharge $5$ s red: $t = 6\text{--}9$ s residual queue $0.40 \to 0.00$ veh; Case 3 backward spillback $\tau_{\mathrm{bw}} = 2$ s: recovery 1 step earlier). Across all 5,471 cycles, $R = \Phi/(1-s/w) \ge 1$ and $\Psi \ge 1$ have zero boundary disagreements (nominal 0 wedge cycles; 2-lane southbound sensitivity: 691 wedge vs 4,776 subcritical across 22/46 common-support clusters, within-cluster $+2.67$ pp [$P = 0.067$] all / $+0.75$ pp [$P = 0.409$] post-green vs pooled $+5.53$ / $+2.07$ pp).

| UDOT model (matched CTM inflow; mass err $\le 3.7\times 10^{-10}$) | DEV stop-zone RMSE | CONF stop-zone RMSE | CONF whole-link RMSE | CONF $r$ (stop-zone) |
|---|---:|---:|---:|---:|
| Cycle-avg 4 h | 0.6776 | 0.6573 | 0.6610 | $-0.0495$ |
| Cycle-avg 108 s | 0.6743 | 0.6541 | 0.6600 | 0.0274 |
| Point-queue | 0.5084 | 0.5000 | 0.6097 | 0.5720 |
| **Newell-LTM (1-step fixed)** | 0.4956 | 0.4853 | 0.5665 | 0.6018 |
| **Godunov-CTM** | 0.4584 | 0.4484 | 0.5662 | 0.6341 |
| *Newell-LTM (uncorrected 1-step-lagged reference)* | *0.4690* | *0.4590* | *0.5598* | *0.6249* |

**Global 40-city OpenStreetMap geometric context (Supplementary Fig. S1).** Across 40 urban $4 \times 4$ km cores (2,393 unique clipped segments; 78.38% carrying OSM one-way/roundabout directionality), enforcing legal `oneway` travel yields **14,204** directed signal-to-signal links (city median **162.1 m**, pooled **137.1 m**), and degree-2 graph simplification reduces extra weakly connected components by 84.8% from **5,941** to **902** (matching the 40-m full-graph path count of **911** to 0.99%). Complete per-city metrics across all 40 cities are exported in `Source_Data_FigS1_osm40.csv`.

![FigS1_osm40](figures_v26/FigS1_osm40.pdf)
**Supplementary Fig. S1 | Global 40-city OpenStreetMap arterial spacing and graph-simplification context.** **a**, Spatial distribution of 40 sampled $4 \times 4$ km urban cores colored by median major-arterial spacing ($L_{\mathrm{major}}$); navy halos mark the three simulated corridors (Salt Lake City, Paris and Barcelona). **b**, Sensitivity of city median spacing to intersection definition across a 20-city display subset (all 40 cities in `Source_Data_FigS1_osm40.csv`). **c**, Degree-2 simplification cuts extra WCC components from 5,941 to 902 (vs 911 path rule; top) and regional spacing shares (bottom).

## Section 3: Corridor benchmarks, break-even regimes and pre-actuation observability

### Table S4 | Barcelona $2\times 2$ demand $\times$ protocol factorial (800 runs), Paris Rue Danton movement sensitivity (800 runs) and Barcelona lane-closure stratification ($n=100$)

In Barcelona's $2\times 2$ factorial (360-s 4-lane closure, seeds 9001–9020), raising demand from 1,350 to 1,874.9 veh h$^{-1}$ interacts strongly with the timing–exit bundle (**$-53.32$ veh-h** soft hold, **$-39.85$ veh-h** fixed hold), with 0% state exit reaching $-11.69\%$ (20/20 safety-cap exits). In Paris, including the two-hop Rue Danton left turn achieves exact 25/25 configured cross-street route-approach coverage across all three corridors (SLC 10/10, Paris 7/7, Barcelona 8/8), shifting all eight 360-s pressure runs strictly positive (+7.50% to +15.81%; 240 fixed baselines matched prior baselines to 0.0 veh-h).

| Benchmark suite & scenario | Arm / factor level | Delay change % [95% CI] | $\Delta$veh-h / Diagnostics |
|---|---|---|---|
| BCN $2\times 2$: 1,350 / Fixed exit (0%) | Soft hold / Fixed hold / Grégoire | $+8.53\%$ / $+6.88\%$ / $+10.07\%$ | Soft cap 0/20; No-hold $+0.04\%$ |
| BCN $2\times 2$: 1,875 / Fixed exit (0%) | Soft hold / Fixed hold / Grégoire | $+27.55\%$ / $+26.32\%$ / $+14.96\%$ | Soft cap 0/20; No-hold $+2.79\%$ |
| BCN $2\times 2$: 1,350 / State exit (0%) | Soft hold / Fixed hold / Grégoire | $-7.01\%$ / $-3.60\%$ / $-5.08\%$ | Soft cap 19/20; No-hold $-2.31\%$ |
| BCN $2\times 2$: 1,875 / State exit (0%) | Soft hold / Fixed hold / Grégoire | $-11.69\%$ / $-2.64\%$ / $-2.14\%$ | Soft cap 20/20; No-hold $-1.46\%$ |
| Paris static $n=100$ (0% bypass) | Varaiya exact (Danton incl.) | $+10.25\%$ $[+6.77,\, +13.93]$ | $+17.91$ veh-h ($P=9.74 \times 10^{-11}$) |
| Paris static $n=100$ (0% bypass) | Grégoire exact (Danton incl.) | $+1.62\%$ $[-0.94,\, +4.04]$ | $+2.83$ veh-h ($P=0.0022$) |
| Paris static $n=100$ (20% bypass) | Varaiya exact (Danton incl.) | $+11.09\%$ $[+7.87,\, +14.29]$ | $+18.43$ veh-h ($P=2.61 \times 10^{-11}$) |
| Paris static $n=100$ (20% bypass) | Grégoire exact (Danton incl.) | $+3.12\%$ $[+0.69,\, +5.62]$ | $+5.18$ veh-h ($P=0.0013$) |
| Paris 360-s 20-seed (all 8 arms, 0% & 20%) | Varaiya & Grégoire (Danton incl.) | $+7.50\%$ to $+15.81\%$ | All 8/8 marginal bootstrap 95% CIs $>0$; seed win rates 15%–25% |
| BCN 1,875 static ($n=100$, 0%): 2L blocked | Soft hold vs No-hold | $-10.24\%$ vs $+12.99\%$ | Soft hold savings concentrate in partial closures (2L/3L) |
| BCN 1,875 static ($n=100$, 0%): 3L blocked | Soft hold vs No-hold | $-8.75\%$ vs $+7.29\%$ | Soft hold savings concentrate in partial closures (2L/3L) |
| BCN 1,875 static ($n=100$, 0%): 4L blocked | Soft hold vs No-hold | $-2.88\%$ vs $+11.05\%$ | Soft hold savings concentrate in partial closures (2L/3L) |

### Table S5 | Four-regime break-even precision summary (40 SLC cells) and static trigger-conditional selection reversal ($n=200$)

Under linear net benefit $B(p) = (G + C)p - C$ across 40 matched-policy Salt Lake City cells (960 runs; full 40-cell bootstrap table archived in repository), precision governs metering across four qualitatively distinct regimes, and selective triggering on 200 static events reverses pool-average savings $p_A G_{\mathrm{all}} - (1-p_A)C_{\mathrm{all}}$.

| Regime / Static contrast | Cell count / Sample | Break-even $p$ rule or Exact $B_A$ | Pool avg. / Key mechanism |
|---|---|---|---|
| Incident-free (0 s, 20 cells) | 18 interior; 2 no-benefit | Lower thresholds **8.95%–53.40%** (2 cells $G<0, C>0$) | High false-positive cost blocks low-precision triggering |
| Short blockage (120–180 s): dominant | 10 / 20 cells | Beneficial for all $p \in (0, 1]$ ($G>0, C\le 0$) | Directional metering aids even short blockages under bypass |
| Short blockage: standard lower threshold | 8 / 20 cells | Lower thresholds 0.81%–6.72% plus **80.34%** (20%, 180 s) | At 80.34%, only $Q_{++}=48.8\%$ of bootstrap draws have $G,C>0$ |
| Short blockage: **inverted upper threshold** | 2 / 20 cells | **$p < 39.03\%$** (120 s) and **$p < 0.17\%$** (180 s) ($G,C<0$) | Higher precision *reduces* net benefit when metering harms positives |
| SLC 0% Fixed hold Ref. $\{1\}$ ($n=200$) | Triggered events | **Exact $B_A = -29.54$ veh-h/action** | Pool avg. **$+5.31$** (**sign reversal**; censoring overstates by 33.43 on dir. soft hold) |
| SLC 0% Dir. soft hold Ref. $\{1\}$ ($n=200$) | Triggered events | Exact $B_A = +57.59$ veh-h/action | Pool avg. $+57.76$; static IPW ($q=20\%$) restores neg. cov. **81.4% $\to$ 90.1%** (vs 83.3% unwt.) |

### Table S6 | Stage-1 queue-extension taxonomy ($n = 600$ baseline episodes) and four-tier sensing comparison ($n = 720$)

| City (ext. / phys. m; tracks; drop) | Local $\le 25$ m | Ext. pool (1-s / 5-s) | Pre-act. $\le 70$ s (1-s / 5-s) | Through (1-s / 5-s) | Phys. int. through (1-s / 5-s) | Cal. AUROC / Status |
|---|---:|---:|---:|---:|---:|---|
| SLC (402.1/452.1; 5 tr.; 0 drop) | 142/200 | 63 / 61 | 0 / 0 | 63 / 60 | 63 / 59 | 0.9144 |
| BCN-1875 (151.1/154.1; 4 tr.; 0 drop) | 184/200 | 177 / 174 | 15 / 11 | 177 / 174 | 177 / 174 | 0.7303 |
| Paris (201.9/208.2; 2 tr.; 1 drop) | 200/200 | 199 / 199 | 50 / 29 | 199 / 199 | 199 / 194 | stopped (199/200; 5-s 99/1, 100/0) |

*Four-tier local sensing summary ($n=720$; 80 test events/city):* On SLC sustained 5-s contact (29/51 pos./neg.), AUROC rises from 0.7458 (6-m loops) to **0.8107** (loops + known blocked lanes) and **0.8438** (full-link + lanes). On Barcelona entry occupancy $\ge 50\%$ (74/6 pos./neg.), loops + lanes score **0.6937** vs **0.6306** for full-link + lanes (only 6 test negatives). Paris entry occupancy recorded 4/240 positives (2/100 train) and was unfitted by rule ($<5$ train positives).

### Table S7 | Pre-specified continuous-shift outcomes ($n = 20$ histories/stratum), single-target 3-world coverage (2,880 arm-events) and SLC 20% payoff skewness

| Stratum | Arm | $\Delta$ vs Fixed F [veh-h; %] | Direct paired contrast vs $C$ / $A$ ($P_{\mathrm{W}}$) | 3-world neg. cov. ($\bar{0}$ / $\pi_0$ / $\pi_{>i}$) | Probed $\ne \pi_0$ |
|---|---|---:|---|---|---:|
| BCN 0% | Always meter ($A$) | $-93.16$ ($-14.52\%$) | Reference baseline | — | — |
| BCN 0% | Ex-ante net-benefit | $-93.16$ ($-14.52\%$) | $A-$Ex-ante: $+0.00$ $[+0.00,\, +0.00]$ ($P=\text{—}$) | — | — |
| BCN 0% | Censored ($C$) | $-56.35$ ($-8.78\%$) | Censored reference | 100.0% / 100.0% / 100.0% | — |
| BCN 0% | Uncond. probe ($P$) | $-42.40$ ($-6.61\%$) | $P-C$: $+13.96$ $[+6.42,\, +21.49]$ ($P=7.90 \times 10^{-4}$); $P-A$: $+50.76$ | 100.0% / 100.0% / 100.0% | 0/44 |
| SLC 0% | Always meter ($A$) | $-233.77$ ($-22.70\%$) | Reference baseline | — | — |
| SLC 0% | Ex-ante net-benefit | $-225.09$ ($-21.86\%$) | $A-$Ex-ante: $-8.68$ $[-34.62,\, +17.26]$ ($P=0.9375$) | — | — |
| SLC 0% | Censored ($C$) | $-203.08$ ($-19.72\%$) | Censored reference | 66.2% / 66.0% / 66.7% | — |
| SLC 0% | Uncond. probe ($P$) | $-154.56$ ($-15.01\%$) | $P-C$: $+48.52$ $[-58.85,\, +155.88]$ ($P=0.1297$); $P-A$: $+79.20$ | 68.2% / 67.1% / 67.0% | 1/33 |
| SLC 20% | Always meter ($A$) | $-119.36$ ($-13.30\%$) | Reference baseline | — | — |
| SLC 20% | Ex-ante net-benefit | $+61.50$ ($+6.85\%$) | $A-$Ex-ante: $-180.86$ $[-313.58,\, -48.14]$ ($P=0.0042$) | — | — |
| SLC 20% | Censored ($C$) | $+78.66$ ($+8.76\%$) | Censored reference | 66.5% / 64.9% / 68.7% | — |
| SLC 20% | Uncond. probe ($P$) | $+24.17$ ($+2.69\%$) | $P-C$: $-54.49$ $[-175.41,\, +66.42]$ ($P=0.5771$); $P-A$: $+143.53$ | 73.0% / 71.4% / 72.8% | 0/26 |

*SLC 20% shared-model payoff shift ($n = 100$ calibration events):* Reusing the 0% model produced only 7/100 label flips (AUROC 0.9144 $\to$ 0.9053), yet right-tail non-spillback diversion drove a **22-fold jump in mean false-positive cost $C_{\mathrm{cal}}$** ($+1.09 \to +23.79$ veh-h vs almost flat median $+0.84 \to +0.67$ veh-h; $35\times$ mean-to-median ratio) while $G_{\mathrm{cal}}$ fell ($+53.61 \to +35.04$), raising $p_{\mathrm{thr}} = C/(G+C)$ from $0.0200$ to **$0.4043$** and coinciding with Always metering beating Ex-ante by $-180.86$ veh-h/shift ($[-313.58, -48.14]$, $P = 0.0042$).

## Section 4: Mechanism decomposition, cancel-only isolation and unseen out-of-sample transfer

### Table S8a | Barcelona probing decomposition ($J(h)$) and exact per-probe pre-70 s vs unresolved cost attribution

Common-definition cumulative delay $J(h; a)$ satisfies telescoping residual $\le 4.6 \times 10^{-13}$ and class-sum residual $\le 9.1 \times 10^{-13}$ veh-h. Full-policy probing excess **$+13.96$ $[+6.42, +21.49]$ veh-h/shift** (Shapley: **$+14.49$** probes, **$-0.53$** other) decomposes into single-probe in-window **$+1.51$** (arterial $+0.006$, $P = 0.89$ vs critical cross $+1.304$, $P = 7.2\times 10^{-5}$), post-window **$+9.86$** (arterial $+5.111$, critical $+2.744$, upstream $+2.003$; exploratory time $\times$ approach interaction $I = +3.66$ $[+0.77, +6.56]$, Holm $P_t = 0.047, P_W = 0.069$), multi-probe **$+3.08$** and forward other **$-0.49$**. Terminal slot 4 (12/12 pre-70 s) was inconclusive ($+0.64$ $[-0.12, +1.40]$, $P_W = 0.160$). Below, slot counts report slots 1–3 vs slot 4 split by pre-70 s hit vs unresolved status (pre1–3/pre4/unr1–3/unr4), and the final column reports $(y_{\mathrm{act}}, y_{\mathrm{cont}})$ label transitions 00/01/10/11 among metered unresolved $\{1\}$ alerts.

| Stratum | Probe subset ($n$; pre1–3/pre4/unr1–3/unr4) | Shift-avg. full [$t_{19}$ CI] | Exact $P_{\mathrm{W}}$ ($+/-/0$) | Share | Per-probe mean | Metered unres. $\to \pi_{>i}$ (00/01/10/11) |
|---|---|---|---:|---:|---:|---|
| BCN 0% | Already hit $\le 70$ s ($n=37$; 25/12/7/0) | $+7.37$ $[+2.19,\, +12.56]$ | 0.0028 (14/4/2) | 64.8% | $+15.94$ | 25: 0/1/0/24 (net $+1$) |
| BCN 0% | Unresolved at $70$ s ($n=7$; 25/12/7/0) | $+4.00$ $[-0.63,\, +8.62]$ | 0.1094 (6/1/13) | 35.2% | $+45.68$ | — |
| SLC 0% | Already hit $\le 70$ s ($n=7$; 4/3/22/4) | $+8.03$ $[-8.92,\, +24.98]$ | 0.8750 (1/3/16) | 24.8% | $+91.74$ | 116: 52/17/2/45 (net $+15$) |
| SLC 0% | Unresolved at $70$ s ($n=26$; 4/3/22/4) | $+24.36$ $[-80.58,\, +129.30]$ | 0.4263 (8/6/6) | 75.2% | $+74.96$ | — |
| SLC 20% | Already hit $\le 70$ s ($n=8$; 2/6/14/4) | $+0.00$ $[+0.00,\, +0.00]$ | — (0/0/20) | 0.0% | $+0.00$ | 95: 36/11/2/46 (net $+9$) |
| SLC 20% | Unresolved at $70$ s ($n=18$; 2/6/14/4) | $-20.99$ $[-74.19,\, +32.21]$ | 0.3750 (4/6/10) | 100.0% | $-93.27$ | — |

### Table S8b | Barcelona exact $4\times 3$ approach $\times$ departure-cohort cross-table (post-window), mutually exclusive non-arrived counts and cycle-by-cycle offset persistence (44/44 probes)

Per-vehicle alignment across all 44 single-probe replays (74 distinct 5,400-s runs; 0 collisions, teleports or violations; internal marginal error $\le 2.9\times 10^{-8}$ veh-h; Tier-2 unrounded raw-archive reconciliation exact max $6.25 \times 10^{-10}$ veh-h) splits the **$+7.0027$ veh-h/shift** later-departing cohort ($t_{\mathrm{dep}} > t_2$) cleanly into affected arterial (**58.2%**, $+4.0783$; mutually exclusive non-arrived: **$+191$ unentered and $+767$ entered-unfinished, summing to $+958$**; all cohorts: $+163$ and $+822$, sum $+985$), critical cross-street (**22.8%**, $+1.5970$) and upstream cross-street (18.9%, $+1.3264$, spans zero). **Cycle-by-cycle signal-offset co-occurrence (median 30 post-cutoff cycles):** nonzero circular shift on **43/44** probes on both first and final cycles and **39/44** across every cycle (exact 43/1 concordance with nonzero delay; medians **19.0 s** first, **10.0 s** cross-cycle, **13.0 s** final, **12.0 s** relative)—establishing observational co-occurrence without separating causal shares.

| Approach class | Pre-win dep. ($t_{\mathrm{dep}} \le t_1$) | In-win dep. ($t_1 < t_{\mathrm{dep}} \le t_2$) | **Later dep. ($t_{\mathrm{dep}} > t_2$)** [$t_{19}$ CI; $P_{\mathrm{W}}$] | Post-win sum | Mutually excl. non-arrived (later: unent./unfin. [tot.]) |
|---|---:|---:|---|---:|---|
| Affected arterial | $+0.011$ | $+1.022$ | **$+4.078$** $[+1.179,\, +6.978]$ ($P=0.0023$) | $+5.111$ | $+191$ / $+767$ ($+958$) [all $+985$] |
| Critical cross | $+0.125$ | $+1.022$ | **$+1.597$** $[+0.336,\, +2.857]$ ($P=0.0108$) | $+2.744$ | $-21$ / $+85$ ($+64$) [all $+66$] |
| Upstream cross | $+0.154$ | $+0.523$ | **$+1.326$** $[-1.402,\, +4.055]$ ($P=0.0728$) | $+2.003$ | $+35$ / $+25$ ($+60$) [all $+145$] |
| Downstream cross | $+0.0000$ | $-0.0002$ | **$+0.0010$** $[-0.0017,\, +0.0037]$ ($P=0.5949$) | $+0.0008$ | $+0$ / $+3$ ($+3$) [all $+3$] |

### Table S9a | Closed-loop mechanism isolation: exact $(G-P)=(B-P)+(G-B)$, lagged guard, executed green time and true online continuation ($n=20$ histories/stratum)

Executed across all 60 Stage-2 histories (960 full 5,400-s shifts + 1,855 true online continuation branch replays; 0 collisions, 0 teleports, 0 safety violations; 63/63 exact reference parity [max error 0.0 veh-h]; fork parity $\max|\Delta\hat{p}| = 0.0$). Small-sample Wilcoxon rules report — when $n_{\mathrm{nz}} = 0$ and exact $P = 0.5000$ when $n_{\mathrm{nz}} = 2$ share sign. True online continuation $Y_i(\mathcal{H}_i, 0; \pi_{>i}^{\mathrm{online}})$ changed later actions on 8/960 gated events yet produced **0/960** binary label disagreements vs fixed-future replay.

| Stratum | Arm (real./can. probes) | $\Delta$ vs Uncond. $P$ [$t_{19}$ CI; $P_{\mathrm{W}}$] | $\Delta$ vs Cens. $C$ / Always $A$ [$t_{19}$ CI] | Fieller rec. / $G-B$ | Lagged sat. (inst.) / $\Delta g_{\mathrm{exec}} \ne 0$ (shift s) | Neg. cov. $\bar{0}$ / $\pi_0$ / $\pi_{>i}^{\mathrm{online}}$ (disagr.) |
|---|---|---|---|---|---|---|
| BCN 0% | Pre-act. sensing $S$ (0/0) | — | $S-C$: +0.00 $[+0.00,\, +0.00]$; $S-A$: +36.80 | — | — | 100.0% / 100.0% / 100.0% (0/320) |
| BCN 0% | Cancel-only $B$ (8/36) | **$-10.84$** $[-16.64,\, -5.05]$ ($P=1.07 \times 10^{-4}$) | $B-C$: $+3.12$; $B-A$: $+39.92$ | $G-B$: **$+0.00$** ($P=\text{—}$) | Same physical cuts as $G$ | 100.0% / 100.0% / 100.0% (0/320) |
| BCN 0% | **Pre-act. gated $G$ (8/36)** | **$-10.84$** $[-16.64,\, -5.05]$ ($P=1.07 \times 10^{-4}$) | $G-C$: $+3.12$ $[-2.19,\, +8.43]$; **$G-A$: $+39.92$** $[+30.08,\, +49.76]$ | **77.7% $[48.3\%, 125.9\%]$** | **4/36** (3) / **35/36** ($-31.8$ s) | 100.0% / 100.0% / 100.0% (0/320) |
| SLC 0% | Pre-act. sensing $S$ (0/0) | — | $S-C$: +0.00 $[+0.00,\, +0.00]$; $S-A$: +30.69 | — | — | 66.2% / 66.0% / 66.7% (0/320) |
| SLC 0% | Cancel-only $B$ (26/7) | **$-29.40$** $[-76.27,\, +17.46]$ ($P=0.5000$) | $B-C$: $+19.11$; $B-A$: $+49.80$ | $G-B$: **$+0.00$** ($P=\text{—}$) | Same physical cuts as $G$ | 68.2% / 68.9% / 68.2% (0/320) |
| SLC 0% | **Pre-act. gated $G$ (26/7)** | **$-29.40$** $[-76.27,\, +17.46]$ ($P=0.5000$) | $G-C$: $+19.11$ $[-75.62,\, +113.84]$; **$G-A$: $+49.80$** $[-88.37,\, +187.97]$ | **60.6% (unbounded)** | **5/7** (5) / **2/7** ($-2.2$ s) | 68.2% / 68.9% / 68.2% (0/320) |
| SLC 20% | Pre-act. sensing $S$ (0/0) | — | $S-C$: +0.00 $[+0.00,\, +0.00]$; $S-A$: +198.02 | — | — | 66.5% / 64.9% / 68.7% (0/320) |
| SLC 20% | Cancel-only $B$ (18/8) | **$+0.00$** $[+0.00,\, +0.00]$ ($P=\text{—}$) | $B-C$: $-54.49$; $B-A$: $+143.53$ | $G-B$: **$+0.00$** ($P=\text{—}$) | Same physical cuts as $G$ | 73.0% / 71.4% / 72.8% (0/320) |
| SLC 20% | **Pre-act. gated $G$ (18/8)** | **$+0.00$** $[+0.00,\, +0.00]$ ($P=\text{—}$) | $G-C$: $-54.49$ $[-175.41,\, +66.42]$; **$G-A$: $+143.53$** $[-26.87,\, +313.93]$ | **0.0% (unbounded)** | **7/8** (7) / **1/8** ($-0.1$ s) | 73.0% / 71.4% / 72.8% (0/320) |

### Table S9b | Complete approach-level paired contrasts across all movement classes ($G-P$, $G-C$, $G-A$, and $P-C$; full-class Bonferroni simultaneous 95% CIs & Holm $P$, veh-h/shift)

| Stratum | Approach | $G - P$ [marg. / sim. CI] ($P_{\mathrm{Holm}}$) | $G - C$ [sim. CI] ($P_{\mathrm{Holm}}$) | **$G - A$ (vs Always)** [sim. CI] ($P_{\mathrm{Holm}}$) | $P - C$ [sim. CI] ($P_{\mathrm{Holm}}$) |
|---|---|---|---|---|---|
| BCN 0% | Affected arterial | $-3.98$ $[-7.04,\, -0.91]$ / $[-8.02,\, +0.07]$ ($P=0.0361$) | $+1.76$ $[-2.36,\, +5.89]$ ($P=0.9375$) | $+18.31$ $[+8.33,\, +28.30]$ ($P=1.89 \times 10^{-4}$) | $+5.74$ $[+0.13,\, +11.35]$ ($P=0.0085$) |
| BCN 0% | Critical cross | $-4.25$ $[-6.36,\, -2.13]$ / $[-7.03,\, -1.46]$ ($P=0.0010$) | $+0.94$ $[-0.85,\, +2.73]$ ($P=0.7812$) | $+18.50$ $[+8.47,\, +28.53]$ ($P=7.63 \times 10^{-6}$) | $+5.19$ $[+2.05,\, +8.33]$ ($P=6.56 \times 10^{-4}$) |
| BCN 0% | Upstream cross | $-2.62$ $[-7.24,\, +2.00]$ / $[-8.71,\, +3.47]$ ($P=0.2374$) | $+0.41$ $[-1.25,\, +2.07]$ ($P=0.9375$) | $+3.11$ $[+0.22,\, +6.00]$ ($P=0.0128$) | $+3.03$ $[-3.19,\, +9.25]$ ($P=0.1204$) |
| BCN 0% | Downstream cross | $0.0000$ $[-0.0019,\, +0.0018]$ / $[-0.0025,\, +0.0024]$ ($P=0.7771$) | $+0.0004$ $[-0.0012,\, +0.0019]$ ($P=0.9375$) | $+0.0002$ $[-0.0033,\, +0.0037]$ ($P=0.5706$) | $+0.0004$ $[-0.0021,\, +0.0030]$ ($P=0.9679$) |
| SLC 0% | Affected arterial | $-9.80$ $[-26.05,\, +6.46]$ / $[-32.01,\, +12.42]$ ($P=1.0000$) | $+10.50$ $[-36.41,\, +57.40]$ ($P=1.0000$) | $+20.03$ $[-51.28,\, +91.34]$ ($P=0.5716$) | $+20.29$ $[-33.58,\, +74.17]$ ($P=0.5784$) |
| SLC 0% | Opposing arterial | $-10.33$ $[-26.43,\, +5.76]$ / $[-32.34,\, +11.67]$ ($P=1.0000$) | $+2.88$ $[-33.34,\, +39.10]$ ($P=1.0000$) | $+16.02$ $[-35.71,\, +67.75]$ ($P=0.5885$) | $+13.21$ $[-29.84,\, +56.27]$ ($P=0.5784$) |
| SLC 0% | Critical cross | $-1.95$ $[-5.35,\, +1.44]$ / $[-6.60,\, +2.69]$ ($P=1.0000$) | $+1.76$ $[-11.22,\, +14.74]$ ($P=0.7571$) | $+2.64$ $[-15.83,\, +21.11]$ ($P=0.4865$) | $+3.72$ $[-9.99,\, +17.43]$ ($P=0.4672$) |
| SLC 0% | Upstream cross | $-5.66$ $[-14.17,\, +2.85]$ / $[-17.29,\, +5.97]$ ($P=1.0000$) | $+3.05$ $[-21.61,\, +27.71]$ ($P=1.0000$) | $+9.12$ $[-25.73,\, +43.96]$ ($P=0.5716$) | $+8.71$ $[-18.43,\, +35.84]$ ($P=0.5189$) |
| SLC 0% | Downstream cross | $-1.66$ $[-4.50,\, +1.18]$ / $[-5.54,\, +2.22]$ ($P=1.0000$) | $+0.93$ $[-10.48,\, +12.33]$ ($P=1.0000$) | $+1.98$ $[-14.18,\, +18.15]$ ($P=0.5885$) | $+2.59$ $[-9.43,\, +14.61]$ ($P=0.5784$) |
| SLC 20% | Affected arterial | $0.00$ $[+0.00,\, +0.00]$ / $[+0.00,\, +0.00]$ ($P=\text{—}$) | $-19.78$ $[-81.23,\, +41.68]$ ($P=1.0000$) | $+51.75$ $[-37.08,\, +140.57]$ ($P=0.2276$) | $-19.78$ $[-81.23,\, +41.68]$ ($P=1.0000$) |
| SLC 20% | Opposing arterial | $0.00$ $[+0.00,\, +0.00]$ / $[+0.00,\, +0.00]$ ($P=\text{—}$) | $-13.16$ $[-59.26,\, +32.95]$ ($P=1.0000$) | $+40.71$ $[-23.09,\, +104.51]$ ($P=0.1289$) | $-13.16$ $[-59.26,\, +32.95]$ ($P=1.0000$) |
| SLC 20% | Critical cross | $0.00$ $[+0.00,\, +0.00]$ / $[+0.00,\, +0.00]$ ($P=\text{—}$) | $-5.52$ $[-19.85,\, +8.82]$ ($P=1.0000$) | $+14.60$ $[-7.95,\, +37.15]$ ($P=0.1479$) | $-5.52$ $[-19.85,\, +8.82]$ ($P=1.0000$) |
| SLC 20% | Upstream cross | $0.00$ $[+0.00,\, +0.00]$ / $[+0.00,\, +0.00]$ ($P=\text{—}$) | $-8.21$ $[-37.86,\, +21.44]$ ($P=1.0000$) | $+24.41$ $[-15.79,\, +64.61]$ ($P=0.1479$) | $-8.21$ $[-37.86,\, +21.44]$ ($P=1.0000$) |
| SLC 20% | Downstream cross | $0.00$ $[+0.00,\, +0.00]$ / $[+0.00,\, +0.00]$ ($P=\text{—}$) | $-5.85$ $[-20.39,\, +8.69]$ ($P=1.0000$) | $+10.27$ $[-10.08,\, +30.62]$ ($P=0.2276$) | $-5.85$ $[-20.39,\, +8.69]$ ($P=1.0000$) |
| SLC 20% | Bypass diverted | $0.00$ $[+0.00,\, +0.00]$ / $[+0.00,\, +0.00]$ ($P=\text{—}$) | $-1.99$ $[-6.74,\, +2.76]$ ($P=0.8848$) | $+1.79$ $[-4.05,\, +7.63]$ ($P=0.3300$) | $-1.99$ $[-6.74,\, +2.76]$ ($P=0.8848$) |

### Table S10a | Pre-registered unseen 40-history out-of-sample transfer and 5-s noisy-sensor stress test (frozen 0%-bypass model, zero refitting)

Cryptographically frozen prior to dispatch (19 December 2026, 09:25 UTC; 20 unseen 4-shift histories/stratum, trajectory IDs 21–40, disjoint seed offsets 97,100 and 97,600; 1,040 unseen 5,400-s shifts + 646 true online continuation replays; 0 collisions, 0 teleports, 0 safety violations; fork parity $\max|\Delta\hat{p}| = 0.0$). **Unseen 0% bypass** evaluates $G$, $B$, and noisy-sensor gating $G_{\mathrm{noisy}}$ (5-s lag, 10% FN on detectable hits, 2% FP on non-detectable $\{1\}$ alerts); **unseen 20% real-OSM bypass** reroutes 20% of arterial demand onto Carrer de Rosselló with zero refitting.

| Unseen stratum ($n=20$) | Contrast | Mean [$t_{19}$ 95% CI] | $P_{\mathrm{W}}$ ($+/-/0$) | Fieller recovery / Diagnostics |
|---|---|---|---|---|
| BCN unseen 0% bypass | Uncond. probing $-$ Censored ($P - C$) | $+17.37$ $[+8.78,\, +25.95]$ | $P=1.22 \times 10^{-4}$ (14/0/6) | 43 realized probes |
| BCN unseen 0% bypass | **Gated $-$ Uncond. probing ($G - P$)** | $-10.70$ $[-16.86,\, -4.54]$ | $P=6.10 \times 10^{-4}$ (1/13/6) | Recovery 61.6% $[39.1\%, 85.8\%]$; 33 can. (2 lag-sat.) |
| BCN unseen 0% bypass | Cancel-only $-$ Uncond. ($B - P$) | $-10.70$ $[-16.86,\, -4.54]$ | $P=6.10 \times 10^{-4}$ (1/13/6) | Exact zero feedback residual $G-B=+0.00$ |
| BCN unseen 0% bypass | Gated $-$ Censored ($G - C$) | $+6.67$ $[+1.70,\, +11.64]$ | $P=0.0078$ (8/0/12) | True online $\pi_{>i}^{\mathrm{online}}$ neg. cov. 6/6 |
| BCN unseen 0% bypass | **Gated $-$ Always meter ($G - A$)** | $+52.99$ $[+37.23,\, +68.75]$ | $P=1.91 \times 10^{-6}$ (20/0/0) | $G-F$: $-52.20$ veh-h/shift |
| BCN unseen 0% bypass | **Noisy-sensor gated $-$ Uncond. ($G_{\mathrm{noisy}} - P$)** | $-8.82$ $[-14.67,\, -2.97]$ | $P=8.54 \times 10^{-4}$ (1/13/6) | Recovery 50.8% $[24.9\%, 76.7\%]$; $G_{\mathrm{noisy}}-G=+1.88$; 28 can. (140 TP / 14 lag-FN / 14 FN / 31 TN / 0 FP w/ $y=0$) |
| BCN unseen 20% OSM bypass | Uncond. probing $-$ Censored ($P - C$) | $+9.70$ $[+4.71,\, +14.69]$ | $P=7.63 \times 10^{-6}$ (18/0/2) | 44 realized probes |
| BCN unseen 20% OSM bypass | **Gated $-$ Uncond. probing ($G - P$)** | $-6.49$ $[-9.81,\, -3.17]$ | $P=5.34 \times 10^{-5}$ (1/17/2) | Recovery 66.9% $[48.3\%, 93.1\%]$; 34 can. (7 lag-sat.) |
| BCN unseen 20% OSM bypass | Cancel-only $-$ Uncond. ($B - P$) | $-6.49$ $[-9.81,\, -3.17]$ | $P=5.34 \times 10^{-5}$ (1/17/2) | Exact zero feedback residual $G-B=+0.00$ |
| BCN unseen 20% OSM bypass | Gated $-$ Censored ($G - C$) | $+3.21$ $[+0.41,\, +6.01]$ | $P=0.0547$ (6/3/11) | True online $\pi_{>i}^{\mathrm{online}}$ neg. cov. 6/6 |
| BCN unseen 20% OSM bypass | **Gated $-$ Always meter ($G - A$)** | $+31.12$ $[+22.86,\, +39.38]$ | $P=1.91 \times 10^{-6}$ (20/0/0) | $G-F$: $-37.95$ veh-h/shift |

### Table S10b | Unseen out-of-sample approach-level paired contrasts ($G-P$, $G-A$, and $G_{\mathrm{noisy}}-P$; full-class Bonferroni simultaneous 95% CIs & Holm $P$, veh-h/shift)

| Unseen stratum | Approach | $G - P$ [marg. / sim. CI] ($P_{\mathrm{Holm}}$) | $G - A$ [marg. / sim. CI] ($P_{\mathrm{Holm}}$) | $G_{\mathrm{noisy}} - P$ [marg. / sim. CI] ($P_{\mathrm{Holm}}$) |
|---|---|---|---|---|
| BCN unseen 0% bypass | Affected arterial | $-3.58$ $[-6.77,\, -0.40]$ / $[-7.79,\, +0.62]$ ($P=0.1058$) | $+26.79$ $[+19.55,\, +34.03]$ / $[+17.25,\, +36.34]$ ($P=2.86 \times 10^{-5}$) | $-2.38$ $[-5.26,\, +0.50]$ / $[-6.17,\, +1.42]$ ($P=0.3120$) |
| BCN unseen 0% bypass | Critical cross | $-4.07$ $[-6.25,\, -1.89]$ / $[-6.95,\, -1.20]$ ($P=0.0024$) | $+21.27$ $[+13.15,\, +29.39]$ / $[+10.57,\, +31.97]$ ($P=7.63 \times 10^{-6}$) | $-3.50$ $[-5.64,\, -1.35]$ / $[-6.32,\, -0.67]$ ($P=0.0034$) |
| BCN unseen 0% bypass | Upstream cross | $-3.05$ $[-6.61,\, +0.52]$ / $[-7.75,\, +1.66]$ ($P=0.2378$) | $+4.93$ $[+2.66,\, +7.19]$ / $[+1.95,\, +7.91]$ ($P=9.65 \times 10^{-4}$) | $-2.94$ $[-6.48,\, +0.59]$ / $[-7.60,\, +1.72]$ ($P=0.3120$) |
| BCN unseen 0% bypass | Downstream cross | $+0.0003$ $[-0.0020,\, +0.0026]$ / $[-0.0027,\, +0.0033]$ ($P=0.7148$) | $+0.0003$ $[-0.0026,\, +0.0032]$ / $[-0.0035,\, +0.0041]$ ($P=0.8124$) | $-0.0001$ $[-0.0022,\, +0.0019]$ / $[-0.0029,\, +0.0026]$ ($P=0.9515$) |
| BCN unseen 20% OSM bypass | Affected arterial | $-2.17$ $[-3.84,\, -0.51]$ / $[-4.46,\, +0.11]$ ($P=0.0637$) | $+14.72$ $[+9.89,\, +19.54]$ / $[+8.12,\, +21.31]$ ($P=2.29 \times 10^{-5}$) | — |
| BCN unseen 20% OSM bypass | Critical cross | $-3.82$ $[-6.02,\, -1.61]$ / $[-6.83,\, -0.80]$ ($P=7.25 \times 10^{-4}$) | $+12.65$ $[+8.45,\, +16.85]$ / $[+6.91,\, +18.40]$ ($P=9.54 \times 10^{-6}$) | — |
| BCN unseen 20% OSM bypass | Upstream cross | $-0.72$ $[-2.30,\, +0.86]$ / $[-2.88,\, +1.44]$ ($P=0.2443$) | $+3.89$ $[+2.43,\, +5.35]$ / $[+1.89,\, +5.88]$ ($P=5.72 \times 10^{-5}$) | — |
| BCN unseen 20% OSM bypass | Downstream cross | $+0.0032$ $[+0.0000,\, +0.0064]$ / $[-0.0012,\, +0.0076]$ ($P=0.2443$) | $+0.0021$ $[-0.0012,\, +0.0054]$ / $[-0.0024,\, +0.0066]$ ($P=0.5222$) | — |
| BCN unseen 20% OSM bypass | Bypass diverted | $+0.22$ $[-0.10,\, +0.53]$ / $[-0.21,\, +0.65]$ ($P=0.2443$) | $-0.14$ $[-0.63,\, +0.35]$ / $[-0.82,\, +0.53]$ ($P=0.7841$) | — |

### Table S11 | Summary of core simulation suites, counterfactual replays and safety verification

All simulations used Eclipse SUMO 1.25.0 with decoupled paired departures (`time-to-teleport = -1`) and 1-s controller minimum/maximum green and intergreen enforcement. The collision column reports summed per-second colliding-vehicle steps (10 summed steps in static single-event runs, not 10 independent physical crashes; **zero** in all continuous and unseen OOS shifts). Primary core runs (12,120 total) are separated strictly from same-seed counterfactual re-evaluations and archived developmental sensitivity runs so run totals are never double-counted.

| Simulation suite | Role | Runs / replays | Teleports | Colliding-veh. steps | Safety violations |
|---|---|---:|---:|---:|---:|
| Pressure & break-even precision (3 cities; Fig. 4b, Table S5) | Primary static | 1,600 | 0 | 6 | 0 |
| Salt Lake City same-clock replay ($n=200$; Figs. 3d, 4e, Table S5) | Primary static | 3,100 | 0 | 4 | 0 |
| Paris & Barcelona static transfer + core 360-s (Fig. 4b,d, Table S4) | Primary static | 3,120 | 0 | 0 | 0 |
| Barcelona $2\times 2$ demand $\times$ protocol factorial (Fig. 4c, Table S4) | Primary static | 800 | 0 | 0 | 0 |
| 3-city local contact & four-tier sensing (Table S6) | Primary static | 720 | 0 | 0 | 0 |
| Stage-1 queue-extension calibration & taxonomy (Fig. 5a, Table S6) | Pre-specified | 1,100 | 0 | 0 | 0 |
| Stage-2 continuous shifts ($n=20$ histories/stratum; Figs. 5–6, Table S7) | Pre-specified | 1,680 | 0 | 0 | 0 |
| **Primary core total** | **Core suites** | **12,120** | **0** | **10** | **0** |
| *Paris Rue Danton movement sensitivity (Table S4)* | *Same-seed audit* | *800* | *0* | *0* | *0* |
| *Strict through-lane & internal-link endpoint audit (Fig. 5a, Table S6)* | *Same-seed audit* | *600* | *0* | *0* | *0* |
| *Homogeneous 3-world common-prefix replays (Fig. 5d, Table S7)* | *Same-seed counterf.* | *3,388* | *0* | *0* | *0* |
| *Common-definition $J(h)$, $4\times 3$ cohort & 1-s offset replays (Fig. 6b, Table S8)* | *Same-seed counterf.* | *330* | *0* | *0* | *0* |
| *Closed-loop cancel-only isolation & true online continuation (Fig. 6a,c–d, Table S9)* | *Same-seed counterf.* | *960 (+1,855 br.)* | *0* | *0* | *0* |
| *Pre-registered unseen 40-history OOS transfer & noisy sensor (Fig. 6a, Table S10)* | *Unseen OOS* | *1,040 (+646 br.)* | *0* | *0* | *0* |
