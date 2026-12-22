# Canonical Terminology & Mathematical Symbols

Locked 1-to-1 dictionary across Main Text, Supplementary Information, Figures 1–6, Supplementary Fig. S1, Algorithms S1–S2, and Source Data CSVs.

## 1. Canonical Terms (Zero Synonym Drift)
| Concept | Canonical English Term | Avoid / Forbidden Variants |
|---|---|---|
| Primary physical event | **queue spillback** (defined as a connected slow-vehicle queue nearing the upstream boundary) | spillover (except when citing Geroliminis & Skabardonis 2011 verbatim), gridlock cascade |
| Withholding control to observe | **probing** (unconditional probing $P$, cancel-only probing $B$, pre-actuation-gated probing $G$) | exploration arm, holdout arm (unless naming fixed-holdout world $\pi_0$) |
| Pre-actuation observation window | **pre-actuation window** $(t_0+60, t_0+70]$ s (or **pre-enablement**) | pre-70 s hack, Stage-2 gap |
| Metering controller arms | **Fixed timing ($F$)**, **Always metering ($A$)**, **Ex-ante net-benefit**, **Censored updating ($C$)**, **Unconditional probing ($P$)**, **Cancel-only probing ($B$)**, **Pre-actuation-gated probing ($G$)**, **Noisy-sensor gating ($G_{\mathrm{noisy}}$)**, **Pre-actuation sensing ($S$)** | `SA_WH`, `Probe-20` in prose (keep `SoftHold` only in compact CSV/plot labels, spelled out as `soft hold` in prose) |
| Upstream storage protection | **10-s controller-lagged upstream guard** ($\rho_{\mathrm{up}}^{\mathrm{lag}} \ge 0.65$) | guard saturation hack, instant density snapshot (distinguish explicitly when comparing) |
| Three counterfactual evaluation worlds | **external** $Y_i(\bar{0})$, **fixed-holdout** $Y_i(\mathcal{H}_i, 0; \pi_0)$, **true online continuation** $Y_i(\mathcal{H}_i, 0; \pi_{>i}^{\mathrm{online}})$ | oracle world, twin world, live world without definition |
| Cities in prose | **Barcelona**, **Salt Lake City**, **Paris**, **Austin**, **California**, **Peachtree**, **Lankershim** | Avoid `BCN` / `SLC` in running prose (permitted only inside compact table cells / figure ticks after defining) |
| Newell Link Transmission Model | **Newell link transmission model (Newell LTM)** (aligned/synchronized sending and inventory clocks) | "1-step-fixed Newell LTM" in prose/figure titles (describe the physical clock alignment cleanly in Methods/SI; keep only neutral "Newell LTM" in main results and figures!) |
| Pre-registration | **pre-registered** (with timestamp & protocol lock documented in Methods/SI) | "SHA-256 pre-registered" in main prose / Fig. 1b |

## 2. Locked Mathematical Symbols
| Symbol | Exact Meaning | Domain / Units |
|---|---|---|
| $v_f, w, s$ | Free-flow speed, backward release wave speed, queue-tail propagation speed | $\mathrm{m\,s^{-1}}$ ($w > s > 0$) |
| $k_b, k_c, q_{\mathrm{cap}}$ | Jam density, critical density, link capacity $w(k_b - k_c)$ | $\mathrm{veh\,m^{-1}}$, $\mathrm{veh\,s^{-1}}$ |
| $x_0, L, x^*$ | Initial queue length, upstream link length ($L > x_0$), wave meeting distance | $\mathrm{m}$ |
| $t_0, \Delta, t_c$ | Blockage start, blockage duration, reopening time $t_c = t_0 + \Delta$ | $\mathrm{s}$ (or $\mathrm{min}$ in CA) |
| $\Phi, \Psi, R, \tau_{\mathrm{obs}}$ | Reach $(x_0+s\Delta)/L$, shadow index $\Phi + s/w$, ratio $\Phi/(1-s/w)$, post-reopening contact duration $(L/s)(\Psi-1)$ | dimensionless, $\mathrm{s}$ |
| $\gamma, \bar{w}_{\mathrm{sec}}(\gamma)$ | Effective green ratio, intervening-signal average-service secant slope | $(0,1)$, $\mathrm{m\,s^{-1}}$ |
| $y_{\mathrm{chain},25}, y_{\mathrm{chain,5s}}, y_{\mathrm{pre\text{-}act}}$ | Primary 1-s connected queue-extension label, 5-s sustained sensitivity label, pre-actuation hit indicator | $\{0, 1\}$ |
| $q, w_i, U_i$ | Probing probability ($0.20$), IPW weight ($1/q = 5$ or $1$), independent uniform draw | $(0,1)$, $\mathbb{R}_+$, $[0,1]$ |
| $\alpha, \alpha_{t,y}, \gamma_{\mathrm{ACI}}$ | Target miscoverage ($0.10$), adaptive class-$y$ level, ACI step size ($0.04$ SUMO; $0.01$ CA) | $[0.001, 0.999]$ |
| $J(h; a)$ | Common-definition cumulative scheduled-departure delay through horizon $h$ under action sequence $a$ | $\mathrm{veh\text{-}h}$ |
| $h_d, \rho_{\mathrm{up}}^{\mathrm{lag}}, g_{\mathrm{cut}}$ | Storage-aware metering intensity, 10-s lagged upstream storage ratio, metered green duration | $[0,1]$, $[0,1]$, $\mathrm{s}$ |
| $B(p), B_A, G, C$ | Linear net benefit $(G+C)p - C$, trigger-conditional net benefit $p_A G_A - (1-p_A)C_A$, true-positive gain, false-positive cost | $\mathrm{veh\text{-}h}$ |
