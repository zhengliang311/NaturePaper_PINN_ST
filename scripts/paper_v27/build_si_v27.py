#!/usr/bin/env python3
"""Build Curated Nature Cities v27.1 Supplementary Information Markdown (`paper/supplementary_information_v27.md`).

Synced 1-to-1 with the v27.1 Primary-Arena-First manuscript in strictly monotonic order:
  - Page 1: Executive Evidence Dossier ordered M1 -> M2 -> M3 -> Field Grounding, complete CSV filenames.
  - Section 1: Kinematics, specifications, threshold redundancy, Table S1 & unified Algorithms S1–S2.
  - Section 2 (Barcelona Primary Arena): Tables S2a–b, S3a–b, S4a–b, embedded vector **Extended Data Fig. 1**, Table S5.
  - Section 3 (Cross-City Boundaries): Tables S6–S8 (endpoint taxonomy & sensing, 3-world shifts, break-even & NB_A).
  - Section 4 (Multi-Scale Field Grounding & Ledger): Tables S9–S10, embedded vector **Extended Data Fig. 2**,
    embedded vector **Supplementary Fig. S1**, Table S11 (core suites & safety).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import json
import math
import pathlib
from scipy import stats

import si_algorithms_v27 as sialgo

ROOT = pathlib.Path(__file__).resolve().parents[2]
EV8 = ROOT / "artifacts/remote_evidence/v8_audit_20261205"
EV11 = ROOT / "artifacts/remote_evidence/v11_closure_20261206"
EV12 = ROOT / "artifacts/remote_evidence/v12_closure_20261207"
EV13 = ROOT / "artifacts/remote_evidence/v13_closure_20261208"
EV14 = ROOT / "artifacts/remote_evidence/v14_closure_20261208"
EV15 = ROOT / "artifacts/remote_evidence/v15_closure_20261210"
EV20 = ROOT / "artifacts/remote_evidence/v20_closure_20261214"
EV23 = ROOT / "artifacts/remote_evidence/v23_closure_20261217"
EV24 = ROOT / "artifacts/remote_evidence/v24_closure_20261219"
EV25 = ROOT / "artifacts/remote_evidence/v25_closure_20261219"
OUT_SI = ROOT / "paper/supplementary_information_v27.md"


def load_json(p: pathlib.Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def fmt_p(p: float | None) -> str:
    if p is None:
        return "—"
    pv = float(p)
    if pv >= 1e-3:
        return f"{pv:.4f}"
    exp = int(math.floor(math.log10(max(pv, 1e-300))))
    mant = pv / (10.0 ** exp)
    return f"${mant:.2f} \\times 10^{{{exp}}}$"


def p_inline(p: float | None) -> str:
    s = fmt_p(p)
    if s == "—":
        return "$P=\\text{—}$"
    s2 = s.strip("$")
    return f"$P {s2}$" if s2.startswith("<") else f"$P={s2}$"


def fci(ci: list[float], dec: int = 2) -> str:
    return f"$[{ci[0]:+.{dec}f},\\, {ci[1]:+.{dec}f}]$"


def f_fieller(fd: dict | None) -> str:
    if not fd or fd.get("point_pct") is None:
        return "—"
    pt = 0.0 if abs(float(fd["point_pct"])) < 0.05 else float(fd["point_pct"])
    if fd.get("bounded") and fd.get("ci95_fieller_pct"):
        lo, hi = fd["ci95_fieller_pct"]
        return f"{pt:.1f}% $[{lo:.1f}\\%, {hi:.1f}\\%]$"
    return f"{pt:.1f}% (unbounded)"


def _exact_cov_pct(frac_str: str | None, fallback_frac: float) -> float:
    if frac_str and "/" in str(frac_str):
        n_s, d_s = str(frac_str).split("/", 1)
        if int(d_s) > 0:
            return 100.0 * int(n_s) / int(d_s)
    return 100.0 * float(fallback_frac)


def main() -> int:
    r1c = load_json(EV8 / "v8_r1c_paris_mcnemar_summary.json")
    r2 = load_json(EV8 / "v8_r2_ca_stopping_sharp_summary.json")
    b1_11 = load_json(EV11 / "v11_b1_identity_and_stats_closure.json")
    c2_11 = load_json(EV11 / "v11_c2_bcn_single_factor_demand.json")
    c1a = load_json(EV12 / "v12_c1a_connected_endpoint_bundles.json")
    c1b = load_json(EV12 / "v12_c1b_decisive_causal_bifurcation.json")
    b2_12 = load_json(EV12 / "v12_b2_ngsim_exact_unrounded_gate_audit.json")
    b3_12 = load_json(EV12 / "v12_b3_40city_true_directed_and_simplified_wcc.json")
    hm13 = load_json(EV13 / "v13_c1_homogeneous_all_event_targets.json")
    b13 = load_json(EV13 / "v13_b_existing_c1_and_stats_audit.json")
    c1_14 = load_json(EV14 / "v14_c1_same_ledger_time_and_spatial_decomp.json")
    c2_15 = load_json(EV15 / "v15_c2_through_and_internal_lane_audit.json")
    vb15 = load_json(EV15 / "v15_b_surgical_audit.json")
    p20 = load_json(EV20 / "v20_paris_danton_fix_summary.json")
    v23_aud = load_json(EV23 / "v23_deterministic_audit.json")
    v24_1 = load_json(EV24 / "v24_1_bcn_path_ab_summary.json")
    v25_aud = load_json(EV25 / "v25_zero_sim_and_readonly_audit.json")
    v25_1 = load_json(EV25 / "v25_1_armB_and_true_cont_summary.json")
    v25_2 = load_json(EV25 / "v25_2_oos_transfer_and_sensor_summary.json")
    freeze_man = load_json(EV25 / "manifests/pre_dispatch_protocol_freeze.json")

    fdt = datetime.fromisoformat(str(freeze_man["frozen_utc"]))
    fdt_str = f"{fdt.day} {fdt.strftime('%B %Y, %H:%M UTC')}"

    st_nice = {"bcn1875_b0": "BCN 0%", "slc_b0": "SLC 0%", "slc_b20": "SLC 20%"}
    cls_lbl = {
        "main_affected": "Affected arterial",
        "main_opposing": "Opposing arterial",
        "crit_cross": "Critical cross",
        "upstream_cross": "Upstream cross",
        "downstream_cross": "Downstream cross",
        "bypass_diverted": "Bypass diverted",
    }
    c1b_lbl = {
        "Always_Meter": "Always meter ($\\mathsf{A}$)",
        "ExAnte_NetBenefit": "Ex-ante net-benefit",
        "PriorCal_Prob": "Prior-cal. prob.",
        "Mondrian_Aug_Censored": "Censored ($\\mathsf{C}$)",
        "Mondrian_Aug_IPW20": "Uncond. probe ($\\mathsf{P}$)",
        "Mondrian_Cap_IPW20": "Capped probe",
    }

    L: list[str] = []
    add = L.append

    add("# Supplementary Information: Avoidable costs of probing for urban queue spillback")
    add("")

    # =========================================================================
    # PAGE 1: EXECUTIVE EVIDENCE DOSSIER FOR EDITORS & REFEREES
    # =========================================================================
    b1_d = v25_1["strata"]["bcn1875_b0"]
    s0_d = v25_1["strata"]["slc_b0"]
    o0_d = v25_2["strata"]["bcn1875_b0_oos"]
    o20_d = v25_2["strata"]["bcn1875_b20_oos"]
    ud_c_d = v25_aud["udot_ltm_self_contained_audit"]["may2018_before_vs_after_ltm_fix"]["strict_CONF"]["fixed"]["models_matched_ctm_inflow"]
    ca_j_d = v25_aud["california_29_missing_joint_and_marginal_bounds"]["joint_same_completion_diff_pp"]
    b1_gp_d = b1_d["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    b1_ga_d = b1_d["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["total"]
    b1_fg_d = b1_d["fieller_surcharge_recovery_G"]
    s0_gp_d = s0_d["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    o0_gp_d = o0_d["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    o0_gc_d = o0_d["paired_contrasts_20hist"]["Cond_Gated_minus_Censored"]["total"]
    o0_np_d = o0_d["paired_contrasts_20hist"]["SensorNoise_minus_Aug_IPW20"]["total"]
    o20_gp_d = o20_d["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]

    add("## Executive evidence dossier for editors and referees")
    add("")
    add(
        "This curated Supplementary Information follows the exact primary-arena-first sequence of the main text, "
        "organizing theoretical derivations, simulation and model specifications, unified algorithms, Extended Data "
        "Figs. 1–2, Supplementary Fig. S1, empirical audits and counterfactual tables (Tables S1–S11). All plotted "
        "series, 40-city one-way shares and 20-history paired vectors for primary and unseen closed-loop arms "
        "(Fixed-timing, Always, Censored, Probe-weighted, Cancel-only, Pre-actuation-gated, Sensing-only and Noisy-sensor gated; "
        "Ex-ante, Prior-calibrated and Capped-probe sensitivity arms archived as summaries) are exported in Source Data "
        "(`Source_Data_Fig1.csv`–`Source_Data_Fig5.csv`, "
        "`Source_Data_EDFig1.csv`–`Source_Data_EDFig2.csv`, `Source_Data_FigS1_osm40.csv`)."
    )
    add("")
    add("| Core scientific claim / question | Key quantitative evidence (with scope boundary) | Main text | SI locator | Source Data |")
    add("|---|---|---|---|---|")
    add("| **M1 (Q1–Q2) · Wave inertia & pre-actuation paradox (BCN)** | Two-front shadow iff $\\Phi < 1 \\land \\Psi > 1$; BCN 37/44 probes (84.1%) & 176/208 $\\{1\\}$ alerts (84.6%) hit $\\le 70$ s, carrying $+7.37$ (64.8% share, incl. **$+4.25$ $[+0.54,+7.95]$, $P_W=0.0182$ on later departures**; early$-$unres. $+3.38$ $[-4.19,+10.94]$, $P_t=0.362$; identical-prefix 24/37: $+7.31$) vs 7 unresolved ($+4.00$, $+2.75$ later dep., $2.87\\times$/probe, confounded w/ slot 4) | Fig. 1a, Fig. 2a–c | Sec. 1–2; Alg. S1–S2; Tables S1, S2a | Fig2 |")
    add("| **M2 (Q3) · Post-window burden & offset co-occurrence (BCN)** | Uncond. probing adds $+13.96$ $[+6.42, +21.49]$ (BCN 0%); single-probe $+11.37 = +1.51$ in-win $+ 9.86$ post-win; later dep. $+7.00$ (later$-$earlier $+4.15$ $[-0.68,+8.98]$, $P_W=0.0401$; $+4.08$ art., $+1.60$ crit., $+1.33$ up., $+0.0010$ down.; net sum $+191/+767=+958$); 43/44 offset shift (39/44 all cycles; no active resync; co-occurrence only) | Fig. 1a, Fig. 2d | Sec. 2; Tables S2a–S2b | Fig2 |")
    add(f"| **M2 (Q3) · Cancel-only gating, redundancy & OOS (BCN)** | $Q_0+Q_1-1 \\ge +0.047270$ (BCN) / $+0.014329$ (SLC) locks $\\mathsf{{G}}-\\mathsf{{B}}=0.00$ across 100/100 hist.; BCN $\\mathsf{{G}}-\\mathsf{{P}}=\\mathsf{{B}}-\\mathsf{{P}}={b1_gp_d['mean']:+.2f}$ ({b1_fg_d['point_pct']:.1f}% surcharge / 21.4% vs $\\mathsf{{A}}$; **$\\mathsf{{G}}-\\mathsf{{A}}={b1_ga_d['mean']:+.2f}$**, $\\mathsf{{C}}-\\mathsf{{A}}$ is 92.2%, 0/60 vs $\\mathsf{{A}}$); unseen 0% ${o0_gp_d['mean']:+.2f}$ (61.6%, $\\mathsf{{G}}-\\mathsf{{C}}={o0_gc_d['mean']:+.2f}$ $P=0.0078$, **$\\mathsf{{G}}-\\mathsf{{F}}$ upstream $+3.70$**), noisy ${o0_np_d['mean']:+.2f}$ (50.8%, 0 elig. neg.), diversion ${o20_gp_d['mean']:+.2f}$ (66.9%, **$\\mathsf{{G}}-\\mathsf{{F}}$ bypass $+1.21$**) | Fig. 1c, Fig. 3, Table 1 | Sec. 1–2; Alg. S2; ED Fig. 1; Tables S3–S5 | Fig1, Fig3, EDFig1 |")
    add(f"| **M3 (Q2–Q3) · Cross-city limits: headroom, 3-world & lock-up** | SLC guard sat. 5/7 (0%) & 7/8 (20%) $\\Rightarrow$ sparse 2/20 nz (${s0_gp_d['mean']:+.2f}$, $P=0.5000$) & 0/20 ($0.00$); SLC 3-world neg. cov. 64.9%–73.0% (1,280 SLC / 1,920 pooled primary arm-events; probed 67.0%–73.0%; $\\le 210/640$ unres. metered SLC targets & 0/640 disagr., pooled $\\le 236/960$ & 0/960); fixed-hold $\\mathrm{{NB}}_A$ flips $+5.31 \\to -29.54$ (43/200 trig.); skewed $c_{{\\mathrm{{cal}}}}$ ($+23.79$); Paris 199/200 lock-up & pressure $+7.50\\%$–$+15.81\\%$ | Fig. 1c, Fig. 4, Table 1 | Sec. 3; ED Fig. 1c; Tables S5–S8 | Fig4, EDFig1 |")
    add(f"| **M1/M3 (Q1–Q2) · Field archives, sensor grain & 40-city OSM** | Peachtree 35/148 grow (0/148 cross), Lankershim 0/226 at-risk; UDOT 43.5% post-green, CTM ${ud_c_d['Godunov_CTM']['rmse_stopzone_daymean']:.3f}$ vs LTM ${ud_c_d['Newell_LTM']['rmse_stopzone_daymean']:.3f}$; 6-m loops 10-s PPV 16.3%/23.9% vs 300-s washout 68.2%/46.7%; CA $2.39\\text{{--}}2.77\\times$, AUROC $0.7484$, outer $2^{{29}}$ diff $+{ca_j_d['min_pp']:.2f}$–$+{ca_j_d['max_pp']:.2f}$ pp; Paris $-8.72$ pp; Austin inconcl.; 40-city OSM med. 162.1 m | Fig. 5 | Sec. 4; ED Fig. 2; Fig. S1; Tables S9–S11 | Fig5, EDFig2, FigS1 |")
    add("")

    # =========================================================================
    # SECTION 1: THEORY, REPRODUCIBILITY SPEC, THRESHOLD REDUNDANCY & ALGORITHMS
    # =========================================================================
    add("## Section 1: Kinematic boundaries, model specifications, threshold redundancy and algorithms")
    add("")
    add(
        "**Two-front shadow condition & signal secant.** Under a triangular fundamental diagram ($v_f, w > s > 0, k_b, k_c$) "
        "and complete blockage ($q_{\\mathrm{res}} = 0$) of duration $\\Delta = t_c - t_0$ from initial queue $x_0 \\ge 0$ below $L > x_0$, "
        "the queue tail propagates at $s = q_{\\mathrm{in}} / (k_b - k_{\\mathrm{in}})$ and meets the reopening wave at "
        "$x^* = w(x_0 + s\\Delta)/(w - s)$. Defining reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$, "
        "first upstream contact starts strictly after $t_c$ for positive duration $\\tau_{\\mathrm{obs}} = (L/s)(\\Psi - 1) > 0$ "
        "if and only if $\\Phi < 1$ and $\\Psi > 1$ ($\\Psi = 1$ yields zero-duration grazing at $L = x^*$; $\\Psi < 1$ yields $x^* < L$). "
        "Across an idealized intervening signal with effective green ratio $\\gamma \\in (0, 1)$, the constructed mean-service secant speed satisfies "
        "$\\bar{w}_{\\mathrm{sec}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w / v_f] < \\gamma w$; under green-scaled inflow "
        "$q_{\\mathrm{in}} = \\phi_{\\mathrm{in}} \\gamma q_{\\mathrm{cap}}$ ($\\phi_{\\mathrm{in}} \\in (0, 1), q_{\\mathrm{res}} = 0$), $s/\\bar{w}_{\\mathrm{sec}}(\\gamma)$ "
        "is strictly decreasing in $\\gamma$, whereas partial residual flow ($q_{\\mathrm{res}} > 0$) can reverse that monotonicity. "
        "Thirty finite algebraic identities—including Proposition 30 checking the three denominator-cleared weighting equalities "
        "that, for exact sensing, a specified continuation and one pre-clipping update, yield single-step conditional IPW unbiasedness "
        "under the external probabilistic assumption $U_i \\perp \\Delta_i(0) \\mid (\\mathcal{F}_i, D_i)$ "
        "(probe draw independent of potential unmetered update $\\Delta_i(0)$ given pre-draw history $\\mathcal{F}_i$ and pre-actuation status $D_i \\in \\{0, 1\\}$)—were mechanically verified in Lean 4 using only standard foundational axioms (Table S1)."
    )
    add("")
    add("### Table S1 | Evidence-tier boundaries and exact declaration scope of the 30 Lean 4 algebraic checks")
    add("")
    add("| Study tier / Formal group | Objects & exact declarations | Proven / verified scope | Explicit non-claim boundary |")
    add("|---|---|---|---|")
    add("| Field propagation archives (5 archives) | NGSIM (394 cycles), UDOT (5,471), CA (67,249 pairs), Paris (149), Austin (50) | Post-release queue growth, advance-detector timing, clock-aligned Newell LTM vs CTM, grain contrast | Observational measurement and timing components only; not field signal-intervention trials |")
    add("| California retrospective replay | Nov 2024 ($n=13{,}969$, $M=29$ censored), variable 10–470 min window | Exact $2^M$ AUROC bounds, $2\\times 2$ conformal coverage vs $\\{1\\}$ recall & fixed-set $2^{29}$ bounds | Archive-derived end times & duration admission; conditional on fixed issued sets; not live control |")
    add("| Mapped SUMO corridors (3 cities) | BCN (151 m, primary), SLC (402 m), Paris (202 m, stopped); 20 4-shift histories/stratum | Common-seed paired contrasts, 3-world coverage, cancel-only split, 40 unseen within-corridor histories | Primary protocol assumes $t_0+60$ s dispatch, $t_0+70$ s enablement & 1-s labels when $A_i=0$ (BCN factorial also tests 30-s lag/$+30$-s actuation); assumed demands |")
    add("| Lean 4 Group A: Kinematics & pressure | Propositions 1–11, 21, 29 (kinematics) & 12–14 (normalized pressure) | Exact algebraic conditions for $\\Phi, \\Psi, \\tau_{\\mathrm{obs}}, \\bar{w}_{\\mathrm{sec}}$, partial-closure reversal & normalized pressure monotonicity | Finite triangular-FD & pressure algebra; does not certify microsimulation physics |")
    add("| Lean 4 Group B: Threshold, accounting & IPW | Propositions 15–20, 22–28 & 30 (archived in formal-proofs directory) | Positive-cost break-even threshold (Prop. 19), trigger discrepancy (Prop. 22), Shapley/telescoping/variance (Props. 26–28) & denominator-cleared single-step IPW equalities (Props. 20, 30) | Finite algebraic identities only; conditional independence $U_i \\perp \\Delta_i(0) \\mid (\\mathcal{F}_i, D_i)$ for one pre-clipping update under exact sensing is an external assumption, not proved in Lean |")
    add("")
    add(
        "**Predictor, shift-generation and signal-control specifications.** "
        "*20-feature logistic model & calibration split:* Each eligible corridor (Barcelona and Salt Lake City; Paris exited at connected-chain screening without fitting that predictor, whereas earlier static forecasting suites fitted an occupancy-threshold endpoint) fits a standardized $L_2$-regularized logistic regression "
        "(5-fold cross-validated penalty $\\lambda$) on 100 single-event training episodes using 20 strictly causal features extracted "
        "from detector bins ending at or before $t_{\\mathrm{issue}} = t_0 + 60$ s: blocked-lane fraction $n_{\\mathrm{blk}}/n_{\\mathrm{tot}}$, "
        "active-blockage indicator at $t_{\\mathrm{issue}}$, $\\sin$ and $\\cos$ of onset signal-cycle phase, 7 pre-incident 300-s means "
        "(blocked storage/speed, critical storage/speed, upstream/opposing/cross storage), and 9 post-onset 60-s statistics "
        "(blocked mean/last storage, last speed, halting count; critical mean/last storage, storage slope, speed drop; upstream last storage). "
        "A disjoint 100-episode calibration pool supplies class-conditional nonconformity arrays ($n_0=11$ negative / $n_1=89$ positive in Barcelona; "
        "$n_0=59$ / $n_1=41$ in Salt Lake City). "
        "*Continuous-shift generation:* Each independent history runs 4 sequential 5,400-s shifts (shifts 1–2 nominal demand load factor "
        "$\\mathrm{Unif}(0.85, 1.15)$; shifts 3–4 surge $\\mathrm{Unif}(1.00, 1.30)$) with 4 non-overlapping blockages per shift at "
        "$t_0 \\in 600 + 900k + \\mathrm{Unif}\\{-30,\\dots,30\\}$ s, duration $\\Delta \\in \\mathrm{Unif}\\{60,\\dots,480\\}$ s, and blocked-lane "
        "probabilities $(0.20, 0.35, 0.45)$ for 2/3/4 lanes in Barcelona, $(0.25, 0.35, 0.40)$ for 1/2/3 lanes in Salt Lake City and "
        "$(0.40, 0.60)$ for 1/2 lanes in Paris. "
        "*Exact green-time actuation & local-junction rule:* Nominal plans $(T_{\\mathrm{cyc}}, g_{\\mathrm{main}}, g_{\\mathrm{cross}}, y, a_r, g_{\\min})$ "
        "are $(108, 62, 36, 3, 2, 12)$ s on Salt Lake City ($g_{\\max} = 86$ s, directional split), $(80, 50, 20, 3, 2, 12)$ s on Paris "
        "($g_{\\max} = 58$ s, symmetric) and $(90, 52, 28, 3, 2, 12)$ s on Barcelona ($g_{\\max} = 68$ s, symmetric), with $G_{\\mathrm{tot}} = g_{\\mathrm{main}} + g_{\\mathrm{cross}}$. "
        "Every 1 s during active metering (or post-recovery hold: 60 s Salt Lake City, 28 s Barcelona, 24 s Paris), guard intensity "
        "$h_d = \\mathrm{clip}((0.65 - \\rho_{\\mathrm{up}}^{\\mathrm{lag}})/0.40, 0, 1)$ (attenuated by $0.35\\times$ during hold when $\\rho_{\\mathrm{crit}} < 0.22$; "
        "no trim if $h_d \\le 0.02$) maps to upstream cut $g_{\\mathrm{cut}} = \\max(g_{\\min}, \\mathrm{round}(g_{\\mathrm{main}} - h_d \\beta_{\\mathrm{hop}}(g_{\\mathrm{main}} - t_{\\mathrm{gm}})))$ "
        "with hop weights $\\beta_{\\mathrm{hop}} = 1.0$ (1st upstream) / $0.72$ (2nd upstream) and $t_{\\mathrm{gm}} = \\max(g_{\\min}, \\mathrm{round}(0.20 G_{\\mathrm{tot}}))$; "
        "at the local junction (when active or $\\rho_{\\mathrm{crit}} > 0.35$ during hold), green trims toward $0.45 G_{\\mathrm{tot}}$ with factor $0.75 h_d$. "
        "Recovery requires a 30-s minimum lock followed by 15 consecutive seconds with 20-s trailing mean lagged speed $\\ge 0.50 v_f$, "
        "20-s trailing mean lagged storage $\\rho \\le 0.25$ and lagged halted count $\\le 2$, or timeout $t_0 + 660$ s, after which splits return "
        "to nominal values without an active offset-resynchronization routine. *Worked Barcelona trace (52/28 s, lagged $\\rho_{\\mathrm{up}} = 0.35$):* "
        "$h_d = 0.75$, $t_{\\mathrm{gm}} = 16$ s $\\Rightarrow$ 1st-hop $25$ s, 2nd-hop $33$ s; during hold at $\\rho_{\\mathrm{crit}} = 0.18$, "
        "$h_d = 0.2625 \\Rightarrow$ 1st-hop $43$ s before returning to $52/28$ s."
    )
    add("")
    add(
        "**Exact threshold-redundancy proof ($\\mathsf{G}-\\mathsf{B}=0.00$ and $\\mathsf{S}-\\mathsf{C}=0.00$).** "
        "Singleton alerting $I_{\\mathrm{alert},i} = \\mathbf{1}[\\hat{\\mathcal{C}}_i = \\{1\\}]$ requires $\\hat{p}_i > Q_0$ and $\\hat{p}_i \\ge 1 - Q_1$, "
        "where $Q_y = Q(\\mathbf{s}^{(y)}, \\alpha_y)$ (Algorithm S2). Whenever $Q_0 + Q_1 \\ge 1$, $\\hat{p}_i > Q_0$ automatically implies $\\hat{p}_i > 1 - Q_1$, "
        "making $Q_1$ mathematically redundant for physical alerting. Over 16 decisions (at most 15 prior updates), a correctly covered negative takes unit weight "
        "($\\omega=1$), while a weight-5 negative under a $\\{1\\}$ alert is an error ($\\mathrm{err}=1$) that lowers $\\alpha_0$; thus "
        "$\\alpha_0 \\le 0.10 + 15(0.04)(0.10) = 0.160$. Even granting every prior slot a weight-5 covered positive gives $\\alpha_1 \\le 0.10 + 15(0.04)(5)(0.10) = 0.400$. "
        "On Barcelona's frozen calibration arrays ($n_0=11, n_1=89$), worst-case thresholds are $Q_0(0.160) = 0.984915$ (rank 11) and $Q_1(0.400) = 0.062355$ (rank 54), "
        "guaranteeing $Q_0 + Q_1 - 1 \\ge +0.047270 > 0$ for every conceivable sequence. On Salt Lake City (both 0% and 20%, $n_0=59, n_1=41$), at most 6 of the first 15 "
        "probe draws fall below $p_{\\mathrm{probe}} = 0.20$ in any history; enumerating $j \\in \\{0..15\\}$ negative updates with $\\alpha_0 \\le 0.10 + 0.004j$ and "
        "$\\alpha_1 \\le 0.10 + 0.004(15-j) + 0.016\\min(6, 15-j)$ gives minimum margin $Q_0 + Q_1 - 1 \\ge +0.014329 > 0$ (at $j = 9$). "
        "Consequently, although $\\mathsf{B}$ and $\\mathsf{G}$ differ in class-1 feedback and produce slightly different positive prediction-set coverage "
        "(Barcelona original 291/314 vs 292/314; unseen 0% 291/314 vs 289/314; unseen diversion 285/314 vs 286/314), induction guarantees identical physical actions "
        "and exact $\\mathsf{G}-\\mathsf{B} = 0.00$ across all 100 histories (and $\\mathsf{S}-\\mathsf{C} = 0.00$ across all 60). "
        "Separately, California's retrospective replay uses static split-conformal rank $1 + \\lceil(n-1)\\min(1, \\lceil(n+1)(1-\\alpha)\\rceil/n)\\rceil$ "
        "(illustratively rank 92 at $n=100, \\alpha=0.10$) vs delayed online adaptive conformal inference (ACI; $\\eta = 0.01$, no probing) rank $1 + \\lceil(n-1)(1-\\alpha_t)\\rceil$ (rank 91; adaptive $\\alpha_{t,1}$ reaches $0.048$)."
    )
    add("")

    add(sialgo.render_algorithm_s1_markdown())
    add("")
    add(sialgo.render_algorithm_s2_markdown())
    add("")

    # =========================================================================
    # SECTION 2: BARCELONA PRIMARY ARENA (Tables S2–S5 + Extended Data Fig. 1)
    # =========================================================================
    add("## Section 2: Primary Barcelona arena — mechanism decomposition, cancel-only gating and unseen replication")
    add("")
    pc_all = v25_aud["path_c_per_probe_join"]
    s07_all = v25_aud["astra_s07_bidirectional_flips"]

    add("### Table S2a | Barcelona probing decomposition ($J(h)$; Fig. 2d) and shift-average delay contributions by probe status (Fig. 2b–c)")
    add("")
    pc_b_id = pc_all["bcn1875_b0"]["shift_avg_20hist_stats"]["pre70_identical_prefix_full"]
    pc_b_pl = pc_all["bcn1875_b0"]["shift_avg_20hist_stats"]["pre70_cohort_post"]
    pa2_tab = v23_aud["stage2_singleton_alert_pre_act_table"]
    bcn_pa2, s0_pa2, s20_pa2 = pa2_tab["bcn1875_b0"], pa2_tab["slc_b0"], pa2_tab["slc_b20"]
    add(
        f"Common-definition cumulative delay $J(h; a)$ satisfies exact conservation across windows and approaches "
        f"(maximum within-replay rounded-cell discrepancy $2.9\\times 10^{{-8}}$ veh-h; cross-archive approach-by-window mean discrepancy $6.25\\times 10^{{-10}}$ veh-h). "
        f"Across all singleton $\\{{1\\}}$ alarms in unconditional probing, pre-70 s crossings occur on "
        f"**{bcn_pa2['aug_ipw20_singleton_alerts_pre_act']}/{bcn_pa2['aug_ipw20_singleton_alerts_total']} ({bcn_pa2['aug_ipw20_singleton_alerts_pre_act_pct']:.1f}%)** in Barcelona 0%, "
        f"**{s0_pa2['aug_ipw20_singleton_alerts_pre_act']}/{s0_pa2['aug_ipw20_singleton_alerts_total']} ({s0_pa2['aug_ipw20_singleton_alerts_pre_act_pct']:.1f}%)** in Salt Lake City 0%, and "
        f"**{s20_pa2['aug_ipw20_singleton_alerts_pre_act']}/{s20_pa2['aug_ipw20_singleton_alerts_total']} ({s20_pa2['aug_ipw20_singleton_alerts_pre_act_pct']:.1f}%)** in Salt Lake City 20%. "
        f"Full-policy probing excess **$+13.96$ $[+6.42, +21.49]$ veh-h/shift** (Shapley: $+14.49$ probes, $-0.53$ other) decomposes into single-probe "
        f"sum $+11.37$ ($+1.51$ in-window [arterial $+0.006$, $P = 0.89$ vs critical cross $+1.304$, $P = 7.2\\times 10^{{-5}}$] plus "
        f"$+9.86$ post-window [arterial $+5.111$, critical $+2.744$, upstream $+2.003$; exploratory time $\\times$ approach interaction "
        f"$I = +3.66$ $[+0.77, +6.56]$, Holm $P_t = 0.047, P_W = 0.069$]), multi-probe $+3.08$ and forward other $-0.49$. "
        f"Terminal slot 4 (12/12 pre-70 s) was inconclusive ($+0.64$ $[-0.12, +1.40]$, $P_W = 0.160$). Pre-70 s classifications on the "
        f"probing trajectory joined to single-probe perturbations (35 positive on both, 2 probing-only, 1 censored-only, 6 neither; "
        f"identical-prefix 24/37 sensitivity subset **${pc_b_id['mean']:+.2f}$** {fci(pc_b_id['ci95_t'], 2)}) yield a **64.8%** sample share for the 37 pre-70 s probes. "
        f"Comparing matched departure windows between the 37 early probes and 7 unresolved probes: total post-cutoff delay splits as **$+6.40$ vs $+3.46$ veh-h/shift**, "
        f"while later-departing cohort delay ($t_{{\\mathrm{{dep}}}} > t_2$) splits as **${pc_b_pl['mean']:+.2f}$ {fci(pc_b_pl['ci95_t'], 2)}** ($P_W = {pc_b_pl['wilcoxon_p_unrounded']:.4f}$) vs **$+2.75$ veh-h/shift**. "
        f"The direct paired early-minus-unresolved shift difference is uncertain (**$+3.38$ $[-4.19, +10.94]$**, $P_t = 0.362$), and terminal-slot concentration confounds the $2.87\\times$ per-probe ratio with remaining exposure time. "
        f"The final column reports $(y_{{\\mathrm{{act}}}}, y_{{\\mathrm{{cont}}}})$ transitions ($0\\to 0 / 0\\to 1 / 1\\to 0 / 1\\to 1$) among metered unresolved $\\{{1\\}}$ alerts."
    )
    add("")
    add("| Stratum | Probe subset ($n$; Slots 1–3 / Slot 4) | Shift-avg. full [$t_{19}$ CI] | Exact $P_{\\mathrm{W}}$ ($+/-/0$) | Share | Per-probe | Metered unres. $\\to \\pi_{>i}$ ($00/01/10/11$) |")
    add("|---|---|---|---:|---:|---:|---|")
    for sk_pc in ("bcn1875_b0", "slc_b0", "slc_b20"):
        dp = pc_all[sk_pc]; ov = dp["overlap_2x2_pre70_x_slot4"]
        d7 = s07_all[sk_pc]; tc = d7["transition_act_to_pi_cont"]
        fl_s = f"{d7['n_metered_unresolved_at_70s']}: {tc['0->0']}/{tc['0->1']}/{tc['1->0']}/{tc['1->1']} (net ${d7['net_upward_pi_cont']:+d}$)"
        for idx_sub, (sub_k, sub_lb, n_cnt, sh_k, pp_k, s13, s4) in enumerate((
            ("pre70_full", "Already hit $\\le 70$ s", dp["n_pre70_hit"], "pre70", "pre70", ov["pre_s123"], ov["pre_s4"]),
            ("unresolved_full", "Unresolved at $70$ s", dp["n_unresolved_at_70"], "unresolved", "unresolved", ov["unr_s123"], ov["unr_s4"]),
        )):
            st_x = dp["shift_avg_20hist_stats"][sub_k]
            nz_x = int(st_x["n_pos"]) + int(st_x["n_neg"])
            p_cell = "—" if nz_x == 0 else fmt_p(st_x["wilcoxon_p_unrounded"])
            sh_val = 0.0 if abs(float(dp["share_of_single_probe_full_pct"][sh_k])) < 1e-9 else float(dp["share_of_single_probe_full_pct"][sh_k])
            pp_val = 0.0 if abs(float(dp["per_probe_mean_vehh"][pp_k])) < 1e-9 else float(dp["per_probe_mean_vehh"][pp_k])
            sh_s = f"${sh_val:.1f}\\%$" if sh_val < 0 else f"{sh_val:.1f}%"
            add(f"| {st_nice[sk_pc]} | {sub_lb} ($n={n_cnt}$; {s13}/{s4}) | ${st_x['mean']:+.2f}$ {fci(st_x['ci95_t'], 2)} | {p_cell} ({st_x['n_pos']}/{st_x['n_neg']}/{st_x['n_zero']}) | {sh_s} | ${pp_val:+.2f}$ | {fl_s if idx_sub == 0 else '—'} |")
    add("")

    pb_po = v24_1["path_b_cross_table_post_window_4x3"]
    b25_p = v25_aud["bcn_v24_1_persistence_excl_counts_and_v14_recon"]
    sp_pers = b25_p["signal_offset_persistence"]
    mex_all = b25_p["mutually_exclusive_vehicle_counts_44probe_sum"]["all_cohorts"]
    mex_post = b25_p["mutually_exclusive_vehicle_counts_44probe_sum"]["post_cutoff_cohort"]
    lat_m = pc_all["bcn1875_b0"]["shift_avg_20hist_stats"]["post_cohort_later_minus_earlier"]

    add("### Table S2b | Barcelona $4\\times 3$ approach $\\times$ departure-cohort cross-table (post-window; Fig. 2d), mutually exclusive non-arrived counts and signal-offset co-occurrence (44/44 probes)")
    add("")
    add(
        f"Per-vehicle alignment across all 44 single-probe replays (74 distinct 5,400-s runs; 0 collisions, teleports or violations; "
        f"within-replay rounded-cell discrepancy $\\le 2.9\\times 10^{{-8}}$ veh-h, cross-archive mean discrepancy $6.25\\times 10^{{-10}}$ veh-h) "
        f"defines $t_1 = t_0 + 60$ s and $t_2 = \\min(H - 1, t_0 + 1{{,}}200)$ s and splits the **$+7.0027$ veh-h/shift** later-departing cohort ($t_{{\\mathrm{{dep}}}} > t_2$; "
        f"paired later-minus-earlier mean **${lat_m['mean']:+.2f}$** {fci(lat_m['ci95_t'], 2)}, signed-rank $P_W = {lat_m['wilcoxon_p_unrounded']:.4f}$) "
        f"into affected arterial (**58.2%**, $+4.0783$; sum of net differences across 44 replays: **$+{mex_post['main_affected']['unentered']}$ unentered "
        f"and $+{mex_post['main_affected']['entered_unfinished']}$ entered-unfinished, total $+{mex_post['main_affected']['total_non_arrived']}$**; "
        f"all cohorts: $+{mex_all['main_affected']['unentered']}$ and $+{mex_all['main_affected']['entered_unfinished']}$, total $+{mex_all['main_affected']['total_non_arrived']}$), "
        f"critical cross-street (**22.8%**, $+1.5970$), upstream cross-street (18.9%, $+1.3264$, spans zero) and downstream cross-street ($+0.0010$). "
        f"**Signal-offset co-occurrence (median {sp_pers['post_cutoff_cycles_min_median_max'][1]:.0f} post-cutoff cycles; simulated controller returns "
        f"to nominal splits without active offset resynchronization):** nonzero circular shift on **{sp_pers['n_first_cycle_nonzero']}/44** probes "
        f"on first and final cycles and **{sp_pers['n_all_post_cutoff_cycles_nonzero']}/44** with at least one junction showing nonzero displacement across every evaluated post-cutoff cycle (43/1 concordance with nonzero delay; medians "
        f"**{sp_pers['nonzero_first_shift_s_median_min_max'][0]:.1f} s** first, **{sp_pers['nonzero_cross_cycle_median_shift_s_median_min_max'][0]:.1f} s** "
        f"cross-cycle, **{sp_pers['nonzero_last_cycle_shift_s_median_min_max'][0]:.1f} s** final, **{sp_pers['nonzero_first_rel_offset_shift_s_median_min_max'][0]:.1f} s** "
        f"relative)—documenting observational co-occurrence without separating causal shares."
    )
    add("")
    add("| Approach class | Pre-window ($t_{\\mathrm{dep}} < t_1$) | In-window ($t_1 \\le t_{\\mathrm{dep}} \\le t_2$) | **Later departures ($t_{\\mathrm{dep}} > t_2$)** [$t_{19}$ CI; $P_{\\mathrm{W}}$] | Post-win sum | Mutually excl. non-arrived (later: unentered / unfinished [total]) |")
    add("|---|---:|---:|---|---:|---|")
    for ck_pb in ("main_affected", "crit_cross", "upstream_cross", "downstream_cross"):
        r_pre, r_in, r_po = pb_po[ck_pb]["pre_win"], pb_po[ck_pb]["in_win"], pb_po[ck_pb]["post_win"]
        rsum = r_pre["mean"] + r_in["mean"] + r_po["mean"]
        dec = 4 if ck_pb == "downstream_cross" else 3
        mp = mex_post[ck_pb]; ma = mex_all[ck_pb]
        add(
            f"| {cls_lbl[ck_pb]} | ${r_pre['mean']:+.{dec}f}$ | ${r_in['mean']:+.{dec}f}$ | "
            f"**${r_po['mean']:+.{dec}f}$** {fci(r_po['ci95_t'], dec)} ({p_inline(r_po['wilcoxon_p'])}) | "
            f"${rsum:+.{dec}f}$ | ${mp['unentered']:+d}$ / ${mp['entered_unfinished']:+d}$ (${mp['total_non_arrived']:+d}$) [all ${ma['total_non_arrived']:+d}$] |"
        )
    add("")

    add("### Table S3a | Closed-loop cancel-only and pre-actuation-gated outcomes (Fig. 3a,c), lagged guard, executed green time and online continuation ($n=20$ histories/stratum)")
    add("")
    add(
        f"Executed across all 60 continuous-shift histories ({4*v25_1['n_shifts_per_arm']} full 5,400-s shifts + {v25_1['branch_replays_total']:,} "
        f"counterfactual branch replays covering fixed-holdout, fixed-future comparator and true online continuations; 0 collisions, 0 teleports, 0 safety violations; "
        f"exact action and 0.0 veh-h delay parity verified across 60 probing and 3 censored reference histories, with five-decimal logged-score parity on true online continuation branches [fixed-holdout branches replay fixed action vectors; earlier Table S7 replays ran to horizon]). "
        f"Because $Q_0 + Q_1 > 1$ locks $\\mathsf{{G}}-\\mathsf{{B}} = 0.00$ and $\\mathsf{{S}}-\\mathsf{{C}} = 0.00$ structurally (Section 1), $\\mathsf{{B}}-\\mathsf{{P}} = \\mathsf{{G}}-\\mathsf{{P}}$ "
        f"measures the closed-loop effect of cancelling physical holdouts. In Barcelona, 4/36 cancelled probes were lag-saturated at enablement yet 35/36 changed executed green between enablement and the monitoring cutoff "
        f"(at least 3 initially saturated cancellations shifted green before cutoff). In Salt Lake City 0%, the two nonzero histories ($-426.17$, $-161.91$; excluding the largest saving $-426.17$ yields $-8.52$ veh-h/shift) "
        f"give exact smallest attainable $P_W = 0.5000$ ($n_{{\\mathrm{{nz}}}}=2$). Among 960 gated targets, at most 236 were unresolved and metered "
        f"(26 Barcelona, 115 Salt Lake City 0%, 95 Salt Lake City 20%; 170–290 s remaining after next enablement): live continuation changed later actions on 8 events "
        f"(which can still affect queue duration or delay) while yielding **0/960** binary ever-hit label disagreements vs fixed-future replay."
    )
    add("")
    add("| Stratum | Arm (real./can. probes) | $\\Delta$ vs Uncond. $\\mathsf{P}$ [$t_{19}$ CI; $P_{\\mathrm{W}}$] | $\\Delta$ vs Cens. $\\mathsf{C}$ / Always $\\mathsf{A}$ [$t_{19}$ CI] | Recovery ($\\mathsf{C}$ / $\\mathsf{A}$) & $\\mathsf{G}-\\mathsf{B}$ | Lagged sat. (inst.) / $\\Delta g_{\\mathrm{exec}} \\ne 0$ (shift s) | Neg. cov. $\\bar{0}$ / $\\pi_0$ / $\\pi_{>i}^{\\mathrm{online}}$ (disagr.) |")
    add("|---|---|---|---|---|---|---|")
    for sk_2 in ("bcn1875_b0", "slc_b0", "slc_b20"):
        ss2 = v25_1["strata"][sk_2]; pc2 = ss2["paired_contrasts_20hist"]
        gp = pc2["Cond_Gated_minus_Aug_IPW20"]["total"]
        bp = pc2["Cancel_Only_minus_Aug_IPW20"]["total"]
        gb = pc2["Cond_Gated_minus_Cancel_Only"]["total"]
        gc = pc2["Cond_Gated_minus_Censored"]["total"]
        ga = pc2["Cond_Gated_minus_Always"]["total"]
        sc = pc2["Censored_PreAct_Obs_minus_Censored"]["total"]
        dg_g = ss2["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
        dg_b = ss2["new_arm_diagnostics"]["Cancel_Only_PreAct_IPW20"]
        dg_s = ss2["new_arm_diagnostics"]["Censored_PreAct_Obs"]
        sg = ss2["shift_exec_green_delta_G_minus_P_s"]
        def _cw(dg: dict) -> str:
            cw = dg["coverage_4worlds"]
            p0 = _exact_cov_pct(cw["world_bar0"].get("neg_frac"), float(cw["world_bar0"]["neg_pooled_pct"]) / 100.0)
            p1 = _exact_cov_pct(cw["world_pi0"].get("neg_frac"), float(cw["world_pi0"]["neg_pooled_pct"]) / 100.0)
            p2 = _exact_cov_pct(cw["world_true_online_pi_cont"].get("neg_frac"), float(cw["world_true_online_pi_cont"]["neg_pooled_pct"]) / 100.0)
            return f"{p0:.1f}% / {p1:.1f}% / {p2:.1f}% ({dg['n_disagree_true_online_vs_fixed_future_pi_cont']}/320)"
        rec_g = f"{f_fieller(ss2['fieller_surcharge_recovery_G'])}; 21.4% vs $\\mathsf{{A}}$" if sk_2 == "bcn1875_b0" else f_fieller(ss2["fieller_surcharge_recovery_G"])
        add(f"| {st_nice[sk_2]} | Pre-act. sensing $\\mathsf{{S}}$ (0/0) | — | $\\mathsf{{S}}-\\mathsf{{C}}$: {sc['mean']:+.2f} {fci(sc['ci95_t'])}; $\\mathsf{{S}}-\\mathsf{{A}}$: {float(dg_s['mean_shift_delay_vehh']) - float(ss2['arm_mean_shift_delays_vehh']['Always_Meter']):+.2f} | $\\mathsf{{S}}-\\mathsf{{C}}=0$ ($Q_0+Q_1>1$) | — | {_cw(dg_s)} |")
        add(f"| {st_nice[sk_2]} | Cancel-only $\\mathsf{{B}}$ ({dg_b['n_realized_probes']}/{dg_b['n_cancelled_preact_probes']}) | **${bp['mean']:+.2f}$** {fci(bp['ci95_t'])} ({p_inline(bp['wilcoxon_p'])}) | $\\mathsf{{B}}-\\mathsf{{C}}$: ${pc2['Cancel_Only_minus_Censored']['total']['mean']:+.2f}$; $\\mathsf{{B}}-\\mathsf{{A}}$: ${float(dg_b['mean_shift_delay_vehh']) - float(ss2['arm_mean_shift_delays_vehh']['Always_Meter']):+.2f}$ | $\\mathsf{{G}}-\\mathsf{{B}}$: **${gb['mean']:+.2f}$** ($Q_0+Q_1>1$) | Identical physical cuts to $\\mathsf{{G}}$ | {_cw(dg_b)} |")
        add(f"| {st_nice[sk_2]} | **Pre-act. gated $\\mathsf{{G}}$ ({dg_g['n_realized_probes']}/{dg_g['n_cancelled_preact_probes']})** | **${gp['mean']:+.2f}$** {fci(gp['ci95_t'])} ({p_inline(gp['wilcoxon_p'])}) | $\\mathsf{{G}}-\\mathsf{{C}}$: ${gc['mean']:+.2f}$ {fci(gc['ci95_t'])}; **$\\mathsf{{G}}-\\mathsf{{A}}$: ${ga['mean']:+.2f}$** {fci(ga['ci95_t'])} | **{rec_g}** | **{dg_g['n_cancelled_lagged_obs_up_rho_ge_065']}/{dg_g['n_cancelled_preact_probes']}** ({dg_g['n_cancelled_inst_up_rho_ge_065']}) / **{dg_g['n_cancelled_nonzero_exec_green_delta_vs_P']}/{dg_g['n_cancelled_preact_probes']}** (${sg['mean']:+.1f}$ s) | {_cw(dg_g)} |")
    add("")

    bcn_vecs_dc = v25_1["strata"]["bcn1875_b0"]["per_history_20_vectors"]["class_shift_mean_vehh"]
    dc_diffs_exact = [
        float(Decimal(str(a)) - Decimal(str(b)))
        for a, b in zip(bcn_vecs_dc["Mondrian_Aug_IPW20"]["downstream_cross"], bcn_vecs_dc["Mondrian_Aug_Censored"]["downstream_cross"])
    ]
    dc_nz = [d for d in dc_diffs_exact if d != 0.0]
    bcn_dc_pc_p_exact = float(stats.wilcoxon(dc_nz, zero_method="wilcox", correction=False, method="approx").pvalue)
    s17_v25 = v25_aud["table_s17b_full_class_contrasts"]
    add("### Table S3b | Complete approach-level paired contrasts across all movement classes ($\\mathsf{G}-\\mathsf{P}$, $\\mathsf{G}-\\mathsf{C}$, $\\mathsf{G}-\\mathsf{A}$, $\\mathsf{G}-\\mathsf{F}$ and $\\mathsf{P}-\\mathsf{C}$; Fig. 3d; Bonferroni simultaneous 95% CIs & Holm $P$, veh-h/shift)")
    add("")
    add(
        "*Simultaneous inference note:* Columns report exact full-class Bonferroni simultaneous 95% CIs and Holm-adjusted Wilcoxon $P$. "
        "On Salt Lake City 0% vs fixed timing ($\\mathsf{F}$), the historical max-$|t|$ bootstrap yields 5/5 approaches strictly below zero for $\\mathsf{C}, \\mathsf{P}, \\mathsf{G}$ "
        "(3/5 for $\\mathsf{A}$), whereas the stricter Bonferroni family yields 3/5 for $\\mathsf{G}$ and 0/5 for $\\mathsf{A}, \\mathsf{C}, \\mathsf{P}$ (0/6 at 20% under either procedure)."
    )
    add("")
    add("| Stratum | Approach | $\\mathsf{G}-\\mathsf{P}$ [sim. CI] ($P_{\\mathrm{Holm}}$) | $\\mathsf{G}-\\mathsf{C}$ [sim. CI] ($P_{\\mathrm{Holm}}$) | **$\\mathsf{G}-\\mathsf{A}$** [sim. CI] ($P_{\\mathrm{Holm}}$) | **$\\mathsf{G}-\\mathsf{F}$ (vs Fixed)** [sim. CI] ($P_{\\mathrm{Holm}}$) | $\\mathsf{P}-\\mathsf{C}$ [sim. CI] ($P_{\\mathrm{Holm}}$) |")
    add("|---|---|---|---|---|---|---|")
    for sk_2 in ("bcn1875_b0", "slc_b0", "slc_b20"):
        ss2 = v25_1["strata"][sk_2]; pc2 = ss2["paired_contrasts_20hist"]
        for cn_2 in ss2["active_classes"]:
            dec = 4 if (sk_2 == "bcn1875_b0" and cn_2 == "downstream_cross") else 2
            def _fc(ck_p: str) -> str:
                v = pc2[ck_p]["classes"][cn_2]
                raw = float(v["mean"])
                ms = f"${0.0:.{dec}f}$" if abs(raw) < 0.5 * (10.0 ** (-dec)) else f"${raw:+.{dec}f}$"
                return f"{ms} {fci(v['sim_ci95_bonf_full'], dec)} ({p_inline(v['holm_p_full'])})"
            v_pc = s17_v25[sk_2]["IPW20_minus_Censored"]["classes"][cn_2]
            raw_pc = float(v_pc["mean"])
            pc_ms = f"${0.0:.{dec}f}$" if abs(raw_pc) < 0.5 * (10.0 ** (-dec)) else f"${raw_pc:+.{dec}f}$"
            p_pc_val = bcn_dc_pc_p_exact if (sk_2 == "bcn1875_b0" and cn_2 == "downstream_cross") else v_pc["holm_p_full_family"]
            pc_s = f"{pc_ms} {fci(v_pc['sim_ci95_bonf_full'], dec)} ({p_inline(p_pc_val)})"
            add(f"| {st_nice[sk_2]} | {cls_lbl.get(cn_2, cn_2)} | {_fc('Cond_Gated_minus_Aug_IPW20')} | {_fc('Cond_Gated_minus_Censored')} | {_fc('Cond_Gated_minus_Always')} | {_fc('Cond_Gated_minus_Baseline_Fixed')} | {pc_s} |")
    add("")

    sp2 = v25_2["sensor_params"]
    add("### Table S4a | Pre-registered within-corridor out-of-sample replication (40 unseen Barcelona histories; Fig. 3b) and 5-s noisy-sensor stress test (frozen 0% model)")
    add("")
    add(
        f"The replication protocol and frozen model specifications were cryptographically hashed on {fdt_str} (manifests archived in the repository; "
        f"SHA-256 checksums verify file contents rather than independently certifying dispatch chronology). Each stratum ran 20 unseen 4-shift histories "
        f"with disjoint random seeds (1,040 unseen 5,400-s shifts + {v25_2['branch_replays_total']:,} counterfactual branch replays covering fixed-holdout "
        f"and true online continuations; 0 collisions, 0 teleports, 0 safety violations; five-decimal logged-score parity on true online continuation branches). "
        f"**Unseen 0% bypass** evaluates $\\mathsf{{G}}$, $\\mathsf{{B}}$ and noisy-sensor gating $\\mathsf{{G}}_{{\\mathrm{{noisy}}}}$ ({sp2['lag_s']}-s lag, "
        f"{100*sp2['fn']:.0f}% false-negative rate on detectable hits, {100*sp2['fp']:.0f}% false-positive rate on non-detectable $\\{{1\\}}$ alerts); "
        f"**unseen diversion** routes 20% of disruption-window arterial departures (5.53% of full-shift affected-arterial departures) onto Carrer de Rosselló with zero refitting."
    )
    add("")
    add("| Unseen stratum ($n=20$) | Contrast | Mean [$t_{19}$ 95% CI] | $P_{\\mathrm{W}}$ ($+/-/0$) | Recovery ($\\mathsf{C}$ / $\\mathsf{A}$) & Diagnostics |")
    add("|---|---|---|---|---|")
    oos_nice = {"bcn1875_b0_oos": "BCN unseen 0% bypass", "bcn1875_b20_oos": "BCN unseen diversion"}
    gap_a = {"bcn1875_b0_oos": "16.8%", "bcn1875_b20_oos": "17.3%"}
    for ok in ("bcn1875_b0_oos", "bcn1875_b20_oos"):
        os_d = v25_2["strata"][ok]; pc_o = os_d["paired_contrasts_20hist"]
        dg_g = os_d["arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
        rows_o = [
            ("Uncond. probing $-$ Censored ($\\mathsf{P} - \\mathsf{C}$)", pc_o["Aug_IPW20_minus_Censored"]["total"], f"{os_d['arm_diagnostics']['Mondrian_Aug_IPW20']['n_realized_probes']} realized probes"),
            ("**Gated $-$ Uncond. probing ($\\mathsf{G} - \\mathsf{P}$)**", pc_o["Cond_Gated_minus_Aug_IPW20"]["total"], f"Surcharge {f_fieller(os_d['fieller_surcharge_recovery_G'])}; {gap_a[ok]} vs $\\mathsf{{A}}$; {dg_g['n_cancelled_preact_probes']} cancelled ({dg_g['n_cancelled_lagged_obs_up_rho_ge_065']} lag-sat.)"),
            ("Cancel-only $-$ Uncond. ($\\mathsf{B} - \\mathsf{P}$)", pc_o["Cancel_Only_minus_Aug_IPW20"]["total"], f"Threshold redundancy locks $\\mathsf{{G}}-\\mathsf{{B}}={pc_o['Cond_Gated_minus_Cancel_Only']['total']['mean']:+.2f}$"),
            ("**Gated $-$ Censored ($\\mathsf{G} - \\mathsf{C}$)**", pc_o["Cond_Gated_minus_Censored"]["total"], f"Online $\\pi_{{>i}}^{{\\mathrm{{online}}}}$ neg. cov. {dg_g['coverage_3worlds']['world_true_online_pi_cont']['neg_frac']}"),
            ("**Gated $-$ Always meter ($\\mathsf{G} - \\mathsf{A}$)**", pc_o["Cond_Gated_minus_Always"]["total"], f"$\\mathsf{{G}}-\\mathsf{{F}}$: ${pc_o['Cond_Gated_minus_Baseline_Fixed']['total']['mean']:+.2f}$ veh-h/shift (0/20 wins vs $\\mathsf{{A}}$)"),
        ]
        if "SensorNoise_minus_Aug_IPW20" in pc_o:
            dg_n = os_d["arm_diagnostics"]["Cond_PreAct_SensorNoise_IPW20"]
            rows_o.append((
                "**Noisy-sensor gated $-$ Uncond. ($\\mathsf{G}_{\\mathrm{noisy}} - \\mathsf{P}$)**",
                pc_o["SensorNoise_minus_Aug_IPW20"]["total"],
                f"Surcharge {f_fieller(os_d['fieller_surcharge_recovery_G_noisy'])}; $\\mathsf{{G}}_{{\\mathrm{{noisy}}}}-\\mathsf{{G}}={pc_o['SensorNoise_minus_Cond_Gated']['total']['mean']:+.2f}$ (4/0/16 $+/-/0$; 0/16/4 wins/ties/losses); {dg_n['n_cancelled_preact_probes']} cancelled*",
            ))
        for rlbl, rv, rdiag in rows_o:
            add(f"| {oos_nice[ok]} | {rlbl} | ${rv['mean']:+.2f}$ {fci(rv['ci95_t'], 2)} | {p_inline(rv['wilcoxon_p'])} ({rv['n_pos']}/{rv['n_neg']}/{rv['n_zero']}) | {rdiag} |")
    add("")
    dg_n0 = v25_2["strata"]["bcn1875_b0_oos"]["arm_diagnostics"]["Cond_PreAct_SensorNoise_IPW20"]
    sc_n0 = dg_n0["sensor_s1_confusion_counts"]
    add(
        f"*Noisy-sensor confusion breakdown:* {sc_n0.get('TP_preact', 0)} true-positive pre-70 s detections, "
        f"{sc_n0.get('FN_lag_missed', 0)} lag-induced misses, {sc_n0.get('FN_missed', 0)} random misses and "
        f"{sc_n0.get('TN_unresolved', 0)} correct non-triggers on unresolved alerts. All 5 negative fixed-holdout "
        f"outcomes were already covered by the conformal predictor (producing **zero eligible negative singleton alerts**), "
        f"so false-positive cancellation on genuinely negative outcomes remains untested here."
    )
    add("")

    add("### Table S4b | Unseen within-corridor approach-level paired contrasts ($\\mathsf{G}-\\mathsf{P}$, $\\mathsf{G}-\\mathsf{A}$, $\\mathsf{G}-\\mathsf{F}$ and $\\mathsf{G}_{\\mathrm{noisy}}-\\mathsf{P}$; Bonferroni simultaneous 95% CIs & Holm $P$, veh-h/shift)")
    add("")
    add(
        "Prespecified movement-level contrasts against fixed timing ($\\mathsf{G}-\\mathsf{F}$) reveal two statistically "
        "significant adverse burdens concealed beneath aggregate corridor savings—surviving both Bonferroni and max-$|t|$ bootstrap "
        "simultaneous 95% intervals: **upstream cross-streets lose $+3.70$ $[+1.41, +5.98]$ veh-h/shift** in unseen 0% bypass, and "
        "**diverted bypass traffic loses $+1.21$ $[+0.52, +1.89]$ veh-h/shift** under unseen Carrer de Rosselló diversion."
    )
    add("")
    add("| Unseen stratum | Approach | $\\mathsf{G}-\\mathsf{P}$ [sim. CI] ($P_{\\mathrm{Holm}}$) | $\\mathsf{G}-\\mathsf{A}$ [sim. CI] ($P_{\\mathrm{Holm}}$) | **$\\mathsf{G}-\\mathsf{F}$** [sim. CI] ($P_{\\mathrm{Holm}}$) | $\\mathsf{G}_{\\mathrm{noisy}}-\\mathsf{P}$ [sim. CI] ($P_{\\mathrm{Holm}}$) |")
    add("|---|---|---|---|---|---|")
    for ok in ("bcn1875_b0_oos", "bcn1875_b20_oos"):
        os_d = v25_2["strata"][ok]; pc_o = os_d["paired_contrasts_20hist"]
        for cn_o in os_d["active_classes"]:
            dec = 4 if cn_o == "downstream_cross" else 2
            def _fco(ck_p: str) -> str:
                if ck_p not in pc_o:
                    return "—"
                v = pc_o[ck_p]["classes"][cn_o]
                raw = float(v["mean"])
                ms = f"${0.0:.{dec}f}$" if abs(raw) < 0.5 * (10.0 ** (-dec)) else f"${raw:+.{dec}f}$"
                return f"{ms} {fci(v['sim_ci95_bonf_full'], dec)} ({p_inline(v['holm_p_full'])})"
            add(f"| {oos_nice[ok]} | {cls_lbl.get(cn_o, cn_o)} | {_fco('Cond_Gated_minus_Aug_IPW20')} | {_fco('Cond_Gated_minus_Always')} | {_fco('Cond_Gated_minus_Baseline_Fixed')} | {_fco('SensorNoise_minus_Aug_IPW20')} |")
    add("")
    o0_ng_t = v25_2["strata"]["bcn1875_b0_oos"]["paired_contrasts_20hist"]["SensorNoise_minus_Cond_Gated"]["total"]
    o0_gc_cc = v25_2["strata"]["bcn1875_b0_oos"]["paired_contrasts_20hist"]["Cond_Gated_minus_Censored"]["classes"]["crit_cross"]
    o20_dg_g = v25_2["strata"]["bcn1875_b20_oos"]["arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
    add(
        f"*Additional prespecified contrasts & diagnostics (archived in the repository's unseen-replication summary under `paired_contrasts_20hist` and `arm_diagnostics`):* "
        f"Noisy minus exact gating averaged ${o0_ng_t['mean']:+.2f}$ {fci(o0_ng_t['ci95_t'], 2)} veh-h/shift (paired $P_W = {o0_ng_t['wilcoxon_p']:.3f}$); "
        f"unseen 0% critical cross-street $\\mathsf{{G}}-\\mathsf{{C}}$ was ${o0_gc_cc['mean']:+.2f}$ {fci(o0_gc_cc['sim_ci95_bonf_full'], 2)} "
        f"(mean CI spans 0; Holm signed-rank $P = {o0_gc_cc['holm_p_full']:.4f}$; exploratory $\\mathsf{{G}}_{{\\mathrm{{noisy}}}}-\\mathsf{{C}}$ $+4.26$ $[+0.12, +8.40]$, Holm $P = 0.0156$). "
        f"Under unseen diversion, {o20_dg_g['n_preact_hit_among_s1']}/{o20_dg_g['n_singleton_1_alerts']} gated alerts were pre-70 s hits and executed green changed on "
        f"{o20_dg_g['n_cancelled_nonzero_exec_green_delta_vs_P']}/{o20_dg_g['n_cancelled_preact_probes']} cancellation windows."
    )
    add("")

    add("![EDFig1](figures_v27/EDFig1.pdf)")
    add(
        "**Extended Data Fig. 1 | Barcelona demand-by-protocol factorial, lane-closure stratification and connected-queue endpoint taxonomy.** "
        "**a**, Barcelona $2 \\times 2$ demand $\\times$ protocol-bundle factorial (0%-bypass slice, 400 of 800 runs; Table S5). "
        "**b**, Barcelona 1,874.9 veh h$^{-1}$ single-event delay changes stratified by blocked lanes ($n = 100$, 0% bypass; Table S5). "
        "**c**, Top: single-seed downstream-anchored gap rule ($\\le 15$ m) and Paris explicit legal through-lane map (excluding curb drop lane L0). "
        "Bottom: four endpoint tiers across 600 baseline episodes (Salt Lake City, Barcelona and Paris* stopped at 199/200) comparing local contact against primary 1-s and 5-s sensitivity counts (Table S6)."
    )
    add("")

    cov3 = p20["three_city_movement_coverage_audit"]
    p10b_ex = v23_aud["paris_p10b_deterministic_wilcoxon"]
    add("### Table S5 | Barcelona $2\\times 2$ demand $\\times$ protocol factorial (800 runs; Extended Data Fig. 1a), lane-closure stratification ($n=100$; Extended Data Fig. 1b) and Paris Rue Danton sensitivity (800 runs; Fig. 4d)")
    add("")
    add(
        f"In Barcelona's $2\\times 2$ factorial (360-s 4-lane closure, 20 paired seeds), raising demand from 1,350 to 1,874.9 veh h$^{{-1}}$ "
        f"interacts strongly with the timing–exit bundle (**$-53.32$ veh-h** soft hold, **$-39.85$ veh-h** fixed hold), with 0% state exit reaching "
        f"$-11.69\\%$ (20/20 safety-cap exits). In Paris, including the two-hop Rue Danton left turn achieves exact 25/25 configured cross-street "
        f"route-approach coverage across all three corridors (Salt Lake City {cov3['slc_700e_sb_osm']['n_route_approach_pairs_checked']}/10, Paris "
        f"{cov3['paris_bsg_osm']['n_route_approach_pairs_checked']}/7, Barcelona {cov3['barcelona_eixample_osm']['n_route_approach_pairs_checked']}/8), "
        f"shifting all eight 360-s pressure contrasts (each evaluated over 20 paired seeds) strictly positive (+7.50% to +15.81%; 240 fixed baselines reproduced prior runs exactly)."
    )
    add("")
    add("| Benchmark suite & scenario | Arm / factor level | Delay change % [95% CI] | $\\Delta$veh-h / Diagnostics |")
    add("|---|---|---|---|")
    for ck, clb in (
        ("d1350_P_old_b0", "BCN $2\\times 2$: 1,350 / Fixed exit (0%)"),
        ("d1875_P_old_b0", "BCN $2\\times 2$: 1,875 / Fixed exit (0%)"),
        ("d1350_P_new_b0", "BCN $2\\times 2$: 1,350 / State exit (0%)"),
        ("d1875_P_new_b0", "BCN $2\\times 2$: 1,875 / State exit (0%)"),
    ):
        aa = c2_11["cells"][ck]["arms"]
        add(f"| {clb} | Soft hold / Fixed hold / Grégoire | ${aa['SA_WH']['pct_mean']:+.2f}\\%$ / ${aa['FixedHold']['pct_mean']:+.2f}\\%$ / ${aa['Gregoire_Exact']['pct_mean']:+.2f}\\%$ | Soft cap {aa['SA_WH']['safety_cap_exits']}/20; No-hold ${aa['NoHold']['pct_mean']:+.2f}\\%$ |")
    bl0 = b1_11["bcn_1875_blocked_lane_stratification"]["by_bypass_and_lanes"]["b0_0pct"]
    for lk, llb in (("2L_of_4", "BCN 1,875 static ($n=100$, 0%): 2-lane blocked"), ("3L_of_4", "BCN 1,875 static ($n=100$, 0%): 3-lane blocked"), ("4L_of_4", "BCN 1,875 static ($n=100$, 0%): 4-lane blocked")):
        d_s = bl0[lk]["policies"]["SA_WH_Causal"]
        d_n = bl0[lk]["policies"]["NoHold_Causal"]
        add(f"| {llb} | Soft hold vs No-hold | ${d_s['pct_mean']:+.2f}\\%$ vs ${d_n['pct_mean']:+.2f}\\%$ | Soft hold savings concentrate in partial closures (2-lane/3-lane) |")
    for bk, blb in (("b0", "Paris static $n=100$ (0% bypass)"), ("b20", "Paris static $n=100$ (20% bypass)")):
        for ak, alb in (("Varaiya_Exact", "Varaiya exact (Danton incl.)"), ("Gregoire_Exact", "Grégoire exact (Danton incl.)")):
            av = p20["p10b_static100_test"][bk]["arms"][ak]
            ex_p = float(p10b_ex[bk][ak]["wilcoxon_p_unrounded"])
            add(f"| {blb} | {alb} | ${av['pct_mean']:+.2f}\\%$ {fci(av['pct_ci95'])} | ${av['diff_mean']:+.2f}$ veh-h ({p_inline(ex_p)}) |")
    p10f = p20["p10_fixed360_20seed"]
    p_vals = [float(p10f[sm]["policies"][pk]["pct_mean"]) for sm in ("main_b0", "div_b1_20") for pk in ("Varaiya_2013_MP_Exact", "Varaiya_2013_MP_IncAware_Exact", "Gregoire_2015_CA_BP_Exact", "Gregoire_2015_CA_BP_IncAware_Exact")]
    add(f"| Paris 360-s 20-seed (8 contrasts, 0% & 20%) | Varaiya & Grégoire (Danton incl.) | ${min(p_vals):+.2f}\\%$ to ${max(p_vals):+.2f}\\%$ | All 8/8 marginal bootstrap 95% CIs $>0$; seed win rates 15%–25% |")
    add("")

    # =========================================================================
    # SECTION 3: CROSS-CITY BOUNDARIES (Tables S6–S8)
    # =========================================================================
    add("## Section 3: Cross-city generalization boundaries — Salt Lake City and Paris")
    add("")
    igeom = vb15["real_net_internal_link_geometry"]
    pa1 = v23_aud["stage1_and_stage2_pre_actuation_audit"]["stage1_c1a_cal"]
    add("### Table S6 | Single-event calibration queue-extension taxonomy ($n = 600$ baseline episodes; Extended Data Fig. 1c) and four-tier sensing comparison ($n = 720$)")
    add("")
    add("| City (ext. / phys. m; tracks; drop) | Local $\\le 25$ m | Ext. pool (1-s / 5-s) | Pre-act. $\\le 70$ s (1-s / 5-s) | Through (1-s / 5-s) | Phys. int. through (1-s / 5-s) | Cal. AUROC / Status |")
    add("|---|---:|---:|---:|---:|---:|---|")
    for ck, clb in (("slc_700e_sb_osm", "SLC"), ("barcelona_imd_1875", "BCN-1875"), ("paris_bsg_osm", "Paris")):
        cb = c1a["cities"][ck]; cc = c2_15["cities"][ck]; ig = igeom[ck]; ct = cc["counts_of_200"]; p1c = pa1[f"{ck}__b0"]["all_200"]
        au = "stopped (199/200; 5-s 99/1, 100/0)" if not cb["eligible_for_c1b"] else f"{cb['cal_auroc']:.4f}"
        add(f"| {clb} ({ig['external_length_sum_m']:.1f}/{ig['physical_total_length_m']:.1f}; {len(cc['track_meta']['through_tracks'])} tr.; {len(cc['track_meta']['dead_end_lanes'])} drop) | {ct['y_local_25m']}/200 | {ct['y_primary_ext_pool_25m']} / {ct['y_primary_ext_pool_sust5s']} | {p1c['y_conn_25m_pre_act_61_70s']} / {p1c['y_conn_sust5s_pre_act_61_70s']} | {ct['y_v15_strict_through_ext_25m']} / {ct['y_v15_strict_through_ext_sust5s']} | {ct['y_v15_phys_int_through_25m']} / {ct['y_v15_phys_int_through_sust5s']} | {au} |")
    add("")
    add(
        "*Four-tier local sensing summary ($n=720$; 80 test events/city):* On Salt Lake City sustained 5-s contact (29/51 pos./neg.), "
        "AUROC rises from 0.7458 (6-m loops) to **0.8107** (loops + known blocked lanes) and **0.8438** (full-link + lanes). "
        "On Barcelona entry occupancy $\\ge 50\\%$ (74/6 pos./neg.), loops + lanes score **0.6937** vs **0.6306** for full-link + lanes "
        "(only 6 test negatives). Paris entry occupancy recorded 4/240 positives (2/100 train) and was unfitted by rule ($<5$ train positives)."
    )
    add("")

    add("### Table S7 | Continuous-shift outcomes ($n = 20$ histories/stratum; Fig. 3c), single-target 3-world coverage (Fig. 4b; 1,920 primary shift-level events + 960 capped-mode sensitivity) and SLC 20% payoff skewness")
    add("")
    add("| Stratum | Arm | $\\Delta$ vs Fixed $\\mathsf{F}$ [veh-h; %] | Direct paired contrast vs $\\mathsf{C}$ / $\\mathsf{A}$ ($P_{\\mathrm{W}}$) | 3-world neg. cov. ($\\bar{0}$ / $\\pi_0$ / $\\pi_{>i}$) | Probed $\\ne \\pi_0$ |")
    add("|---|---|---:|---|---|---:|")
    for sk in ("bcn1875_b0", "slc_b0", "slc_b20"):
        sv = c1b["strata"][sk]
        dp = sv["direct_paired_arm_contrasts_n20"]
        s_v25 = v25_1["strata"][sk]
        for ak in ("Always_Meter", "ExAnte_NetBenefit", "Mondrian_Aug_Censored", "Mondrian_Aug_IPW20"):
            t20 = sv["arms"][ak]["traj_n20_all"]
            diff_val = float(t20["diff_mean"])
            pct_val = float(t20["pct_mean"])
            if sk == "slc_b0" and ak == "ExAnte_NetBenefit":
                b_hp = float(s_v25["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])
                a_hp = float(s_v25["arm_mean_shift_delays_vehh"]["Always_Meter"])
                diff_val = (a_hp - b_hp) - float(dp["Always_Meter__minus__ExAnte_NetBenefit"]["diff_mean"])
                pct_val = 100.0 * diff_val / b_hp
            if ak == "Mondrian_Aug_IPW20":
                vc = dp["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]
                va = dp["Always_Meter__minus__Mondrian_Aug_IPW20"]
                c_str = f"$\\mathsf{{P}}-\\mathsf{{C}}$: ${vc['diff_mean']:+.2f}$ {fci(vc['diff_t_ci95'])} ({p_inline(vc['wilcoxon_p_exact'])}); $\\mathsf{{P}}-\\mathsf{{A}}$: ${-va['diff_mean']:+.2f}$"
            elif ak == "ExAnte_NetBenefit":
                vx = dp["Always_Meter__minus__ExAnte_NetBenefit"]
                nzx = int(vx.get("wins_neg", 0)) + int(vx.get("losses_pos", 0))
                px = p_inline(None if nzx == 0 else vx["wilcoxon_p_exact"])
                c_str = f"$\\mathsf{{A}}-$Ex-ante: ${vx['diff_mean']:+.2f}$ {fci(vx['diff_t_ci95'])} ({px})"
            else:
                c_str = "Reference baseline" if ak == "Always_Meter" else "Censored reference"
            if ak in hm13["strata"][sk]["arms"]:
                ha = hm13["strata"][sk]["arms"][ak]
                ext_p = _exact_cov_pct(
                    s_v25["new_arm_diagnostics"]["Censored_PreAct_Obs"]["coverage_4worlds"]["world_bar0"]["neg_frac"]
                    if (sk == "slc_b20" and ak == "Mondrian_Aug_Censored") else None,
                    ha["world_external_all_baseline"]["neg_all"],
                )
                cov_s = f"{ext_p:.1f}% / {100*ha['world_homogeneous_pi0']['neg_all']:.1f}% / {100*ha['world_homogeneous_pi_cont']['neg_all']:.1f}%"
                ld = ha["label_disagreements_exact_rng_free"]["probed_obs_vs_exact_pi0_rng_free"]
                pr_s = f"{ld[0]}/{ld[1]}" if ld[1] > 0 else "—"
            else:
                cov_s, pr_s = "—", "—"
            add(f"| {st_nice[sk]} | {c1b_lbl[ak]} | ${diff_val:+.2f}$ (${pct_val:+.2f}\\%$) | {c_str} | {cov_s} | {pr_s} |")
    shf = b13["slc_b20_shared_model_shift"]
    b0c, b2c = shf["slc_b0_cal100"], shf["slc_b20_cal100"]
    add("")
    add(
        f"*SLC 20% shared-model payoff shift ($n = 100$ calibration events):* With the 0% predictor held fixed, changing diversion from 0% to 20% changed "
        f"{shf['label_flip_0pct_to_20pct_of_100']['total_flipped']}/100 calibration outcomes (5 positive-to-negative, 2 negative-to-positive; AUROC {b0c['auroc']:.4f} $\\to$ {b2c['auroc']:.4f}), "
        f"yet right-tail non-spillback diversion drove a **22-fold jump in mean false-positive cost $c_{{\\mathrm{{cal}}}}$** "
        f"($+1.09 \\to +23.79$ veh-h vs almost flat median $+0.84 \\to +0.67$ veh-h; $35\\times$ mean-to-median ratio) while "
        f"$g_{{\\mathrm{{cal}}}}$ fell ($+53.61 \\to +35.04$), raising $p_{{\\mathrm{{thr}}}} = c_{{\\mathrm{{cal}}}}/(g_{{\\mathrm{{cal}}}}+c_{{\\mathrm{{cal}}}})$ from $0.0200$ to **$0.4043$** "
        f"and coinciding with always metering beating ex-ante by $-180.86$ veh-h/shift ($[-313.58, -48.14]$, $P = 0.0042$). "
        f"On Salt Lake City 20% fixed-$\\pi_0$, probed negative coverage (71.4%) exceeds censored (64.9%) by $+6.5$ pp pooled and $+5.6$ pp history-level paired mean ($W = 2$, $P = 0.0469$)."
    )
    add("")

    ba_fh = {t["trigger"]: t for t in b1_11["slc_trigger_conditional_BA_decomp"]["b0_FixedHold_Causal"]["triggers"]}
    ba_dir = {t["trigger"]: t for t in b1_11["slc_trigger_conditional_BA_decomp"]["b0_SA_WH_Dir_Causal"]["triggers"]}
    add("### Table S8 | Four-regime break-even precision summary (40 SLC cells) and static trigger-conditional selection reversal ($n=200$; Fig. 4c)")
    add("")
    add(
        "Under linear net benefit $\\mathrm{NB}(p) = (g_{\\mathrm{TP}} + c_{\\mathrm{FP}})p - c_{\\mathrm{FP}}$ across 40 matched-policy Salt Lake City cells (960 runs; full 40-cell "
        "bootstrap table archived in repository), precision governs metering across four qualitatively distinct regimes, and "
        "selective triggering on 200 static events reverses pool-average savings $p_A g_{\\mathrm{all}} - (1-p_A)c_{\\mathrm{all}}$."
    )
    add("")
    add("| Regime / Static contrast | Cell count / Sample | Break-even $p$ rule or Exact $\\mathrm{NB}_A$ | Pool avg. / Key mechanism |")
    add("|---|---|---|---|")
    add("| Incident-free (0 s, 20 cells) | 18 interior; 2 no-benefit | Lower thresholds **8.95%–53.40%** (2 cells $g_{\\mathrm{TP}}<0, c_{\\mathrm{FP}}>0$) | High false-positive cost blocks low-precision triggering |")
    add("| Short blockage (120–180 s): dominant | 10 / 20 cells | Beneficial for all $p \\in (0, 1]$ ($g_{\\mathrm{TP}}>0, c_{\\mathrm{FP}}\\le 0$) | Directional metering aids even short blockages under bypass |")
    add("| Short blockage: standard lower threshold | 8 / 20 cells | Lower thresholds 0.81%–6.72% plus **80.34%** (20%, 180 s) | At 80.34%, only $Q_{++}=48.8\\%$ of bootstrap draws have $g_{\\mathrm{TP}}, c_{\\mathrm{FP}}>0$ |")
    add("| Short blockage: **inverted upper threshold** | 2 / 20 cells | **$p < 39.03\\%$** (120 s) and **$p < 0.17\\%$** (180 s) ($g_{\\mathrm{TP}}, c_{\\mathrm{FP}}<0$) | Higher precision *reduces* net benefit when metering harms positives |")
    add(f"| SLC 0% Fixed hold Ref. $\\{{1\\}}$ ($n=200$) | {ba_fh['Delayed_ACI_Ref_1']['n_acted']}/200 triggered | **Exact $\\mathrm{{NB}}_A = {ba_fh['Delayed_ACI_Ref_1']['B_A_saved_per_acted_vehh']:+.2f}$ veh-h/action** | Pool avg. **${ba_fh['Delayed_ACI_Ref_1']['B_naive_pool_per_acted_vehh']:+.2f}$** (**sign reversal**; under censored dir. soft hold, {ba_dir['ActionCensored_ACI_1']['n_acted']}/200 triggered, pool-avg. payoffs overestimate trigger-conditional savings by 33.43: $+52.30$ vs $+18.86$) |")
    add(f"| SLC 0% Dir. soft hold Ref. $\\{{1\\}}$ ($n=200$) | {ba_dir['Delayed_ACI_Ref_1']['n_acted']}/200 triggered | Exact $\\mathrm{{NB}}_A = {ba_dir['Delayed_ACI_Ref_1']['B_A_saved_per_acted_vehh']:+.2f}$ veh-h/action | Pool avg. ${ba_dir['Delayed_ACI_Ref_1']['B_naive_pool_per_acted_vehh']:+.2f}$; static IPW on critical-occupancy $y_{{0.65}}$ ($p_{{\\mathrm{{probe}}}}=20\\%, \\eta=0.02$, 1,000 seeds on $n=200$) restores neg. cov. **81.4% $\\to$ 90.1%** (vs 83.3% unwt.; distinct from Table S7 25-m connected-chain shifts with $\\eta=0.04$ and 16 decisions/history) |")
    add("")

    # =========================================================================
    # SECTION 4: MULTI-SCALE FIELD ARCHIVES, GLOBAL GEOMETRY & LEDGER (Tables S9–S11 + ED Fig. 2 + Fig. S1)
    # =========================================================================
    add("## Section 4: Multi-scale field archives, global street geometry and simulation ledger")
    add("")
    pt_pk = v25_aud["ngsim_peachtree_primary_key_phase_check"]
    un12 = b2_12["union_universe"]
    ud_aud = v25_aud["udot_ltm_self_contained_audit"]
    ud_c3 = ud_aud["analytical_3_cases"]
    ud_dev_f = ud_aud["may2018_before_vs_after_ltm_fix"]["strict_DEV"]["fixed"]["models_matched_ctm_inflow"]
    ud_cnf_f = ud_aud["may2018_before_vs_after_ltm_fix"]["strict_CONF"]["fixed"]["models_matched_ctm_inflow"]
    ud_cnf_o = ud_aud["may2018_before_vs_after_ltm_fix"]["strict_CONF"]["old"]["models_matched_ctm_inflow"]

    add("### Table S9 | NGSIM trajectory outward bounds, Peachtree phase-file diagnostic and UDOT Newell LTM vs Godunov CTM (Fig. 5a–b)")
    add("")
    add(
        f"**NGSIM (Peachtree & Lankershim):** Across all 148 Peachtree union cycles (official FHWA signal logs; 542 ambiguous-length "
        f"entities bounded in double precision), 111 shorten, 2 stay flat and 35 grow (median $-0.84$ m, range $-23.31$ to $+44.72$ m; "
        f"outward bounds $[{un12['ge_5m_outward_bound'][0]}, {un12['ge_5m_outward_bound'][1]}]$ for $\\ge 5$ m and "
        f"$[{un12['ge_10m_outward_bound'][0]}, {un12['ge_10m_outward_bound'][1]}]$ for $\\ge 10$ m; 0/148 first post-release crossings at the official boundary). "
        f"On Lankershim ($n = 246$, stop-to-move release without signal logs), 20 cycles had already crossed pre-release, yielding 0/226 new crossings at the official boundary. "
        f"Moving the spatial boundary 25 m inward yields 2/147 (Peachtree) and 2/201 (Lankershim) new contacts among at-risk cycles, though differing release clocks and lane rules prevent direct simulator calibration. "
        f"At Peachtree Intersection 5 northbound (12:45–13:00 phase-file diagnostic), moving stop-line crossings span **{pt_pk['moving_lane_frames_total']} frames "
        f"across {pt_pk['n_all_moving_distinct_vehicles']} distinct vehicles**: {pt_pk['moving_lane_frames_in_green_yellow']} green/yellow frames vs "
        f"{pt_pk['n_red_crossing_lane_frames']} red frames across {pt_pk['n_red_crossing_distinct_vehicles']} vehicles (frame median **{pt_pk['frame_median_dist_to_nearest_phase_boundary_s']:.1f} s**, "
        f"IQR {pt_pk['frame_iqr_dist_to_nearest_phase_boundary_s'][0]:.1f}–{pt_pk['frame_iqr_dist_to_nearest_phase_boundary_s'][1]:.1f} s). "
        f"**UDOT Signal 7181 (5,471 weekday evening cycles):** Synchronizing Newell LTM's sending and inventory clocks removes a 1-step lag "
        f"(Case 1 free-flow pulse $\\tau_{{\\mathrm{{ff}}}} = 7$ s: $0.50 \\to {ud_c3['case1_free_flow_pulse']['fixed']['max_q_stop']:.2f}$ veh; "
        f"Case 2 saturated discharge $5$ s red: $t = 6\\text{{--}}9$ s residual $0.40 \\to 0.00$ veh; Case 3 backward spillback $\\tau_{{\\mathrm{{bw}}}} = 2$ s: recovery 1 step earlier). "
        f"Under nominal capacities all 5,471 cycles are subcritical (algebraic equivalence of $R$ and $\\Psi$ is not independent validation); "
        f"a 2-lane southbound sensitivity (691 wedge, 4,776 subcritical, 4 supercritical across 22/46 common-support clusters) yields within-cluster $+2.67$ pp "
        f"[$P = 0.067$] overall and $+0.75$ pp [$P = 0.409$] post-green vs pooled $+5.53$ / $+2.07$ pp."
    )
    add("")
    add("| UDOT model (shared CTM-admitted inflow; numerical mass error $< 10^{-9}$) | Development stop-zone RMSE | Confirmation stop-zone RMSE | Confirmation link proxy vs stop-line RMSE | Confirmation $r$ (stop-zone) |")
    add("|---|---:|---:|---:|---:|")
    for mk, mlb in (
        ("CycleAvg_4h_Const", "Cycle-avg 4 h"),
        ("CycleAvg_108s_Rolling", "Cycle-avg 108 s"),
        ("PointQueue", "Point-queue"),
        ("Newell_LTM", "**Newell-LTM (clock-aligned)**"),
        ("Godunov_CTM", "**Godunov-CTM**"),
    ):
        rv = float(ud_cnf_f[mk]["pearson_r_stopzone"])
        rs = f"${rv:.4f}$" if rv < 0 else f"{rv:.4f}"
        add(f"| {mlb} | {ud_dev_f[mk]['rmse_stopzone_daymean']:.4f} | {ud_cnf_f[mk]['rmse_stopzone_daymean']:.4f} | {ud_cnf_f[mk]['rmse_link_daymean']:.4f} | {rs} |")
    add(f"| *Newell-LTM (1-step-lagged sensitivity reference)* | *{ud_aud['may2018_before_vs_after_ltm_fix']['strict_DEV']['old']['models_matched_ctm_inflow']['Newell_LTM']['rmse_stopzone_daymean']:.4f}* | *{ud_cnf_o['Newell_LTM']['rmse_stopzone_daymean']:.4f}* | *{ud_cnf_o['Newell_LTM']['rmse_link_daymean']:.4f}* | *{ud_cnf_o['Newell_LTM']['pearson_r_stopzone']:.4f}* |")
    add("")

    ca_b25 = v25_aud["california_29_missing_joint_and_marginal_bounds"]
    ca_j25 = ca_b25["joint_same_completion_diff_pp"]
    cb_st = ca_b25["variants"]["static_mondrian"]
    cb_dl = ca_b25["variants"]["delayed_mondrian"]
    ca_rec = v23_aud["california_nov2024_2x2_conformal_recall_audit"]["arms"]
    c11 = r2["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"]["Info-2_realtime_detector_only"]["2024-11"]
    lad = r2["h2_prospective"]["lead_10m"]["ladder"]
    pa_d = r1c["strictly_causal_past_only_baseline"]["paired_1to1_mcnemar_day_clustered"]
    pa_p, pa_sb, pa_sn = pa_d["prop_dm"], pa_d["sh_b_dm"], pa_d["sh_n_dm"]

    add(
        "**California 5-min loops, Paris 1-h reversal & Austin 15-min pairs.** California spans five months (72,348 mother "
        "incidents; 67,249 matched pairs; 5-min floored starts, rounded durations $\\Delta \\in [10, 240]$ min, 2-mi/15-min "
        "union-find clustering using archive-derived end times, retrospective longest-duration tie-breaking, second upstream "
        "station within 6.5 km). Onset propagation evaluates hits on $[t_0, t_0+2\\Delta)$ and $\\ge 75\\%$ validity on "
        "$[t_0, t_c + \\max(60\\,\\mathrm{min}, \\Delta))$. Across the 31 exported phase cells (`Source_Data_Fig5.csv`; 67,228 "
        "gridded incidents and 67,233 gridded comparisons out of 67,249 pairs), $\\Phi \\in [3, 100)$ holds 35.65% of "
        "incidents (23,976/67,249) and 34.37% of comparison pairs (23,112/67,249); five bins with zero control events "
        "(among control denominators 107, 118, 40, 54 and 170) are marked unavailable in Source Data. "
        "*Detection rules:* California flags speed below $\\min(0.75\\,v_0, 45)$ mph with $\\ge 12$ mph drop plus occupancy $> \\max(o_{90}, 8\\%)$, speed $< 35$ mph, or unavailable occupancy comparison; "
        "Paris flags hourly occupancy $> \\max(P_{90}, 15\\%)$ and $\\ge 5$ pp above the 45-day baseline; "
        "Austin (direction inferred from sensor chains) flags $v < \\min(0.75\\,v_0, P_{15})$ with $\\ge 5$ mph drop ($v_0 > 8$ mph). "
        "November 2024 forecasting screens **14,333** candidates (364 pre-issue drops excluded) into **13,969** issued predictions at $t_0 + 10$ min "
        "over variable $[t_0+10, t_0+2\\Delta)$ (10–470 min; **13,940** observed outcomes, 1,248 positives [8.95%], $M = 29$ censored; all-missing feature "
        "windows encode as 0.0 without a missingness mask; Extended Data Fig. 2b–d). Holding issued sets fixed across all $2^{29}$ completions yields "
        "partial-identification bounds (excluding sampling variance and alternative feedback paths) showing static Mondrian "
        "$\\{1\\}$ recall exceeds delayed Mondrian at $\\alpha = 0.10$: marginal bounds "
        f"**{cb_st['sharp_lower_recall_pct']:.2f}%–{cb_st['sharp_upper_recall_pct']:.2f}%** vs "
        f"**{cb_dl['sharp_lower_recall_pct']:.2f}%–{cb_dl['sharp_upper_recall_pct']:.2f}%** (+{ca_b25['marginal_disjoint_gap_pp']:.2f} pp disjoint), "
        f"and conservative **outer same-completion difference** across feasible missing-alarm overlaps $r \\in \\{{0,1,2,3\\}}$ "
        f"of **+{ca_j25['min_pp']:.2f} pp ({ca_j25['min_fraction']}) to +{ca_j25['max_pp']:.2f} pp ({ca_j25['max_fraction']})** (attained at $r = 0$). "
        "Observed singleton true positives at $\\alpha = 0.10$ are 502 (static), 467 (immediate-oracle adaptive) and 461 (delayed), "
        "whereas at $\\alpha = 0.05$ delayed updating recovered 316/1,248 positives vs 315/1,248 under static calibration (Table S10). "
        "In **Paris** ($n = 149$ 1-h pairs, 62 day clusters; during-closure $[t_s, t_c)$ vs at-or-after-end $[t_c, t_c+\\Delta)$), "
        "the four mutually exclusive states (during-only / both / after-only / neither) are **27 / 21 / 9 / 92** on closures vs **9 / 5 / 22 / 113** on comparisons: "
        "the narrow first-hit reversal ($-8.72$ pp, 7 vs 20 discordances, exact McNemar $P = 0.0192$, day-cluster CI $[-15.48, -1.46]$ pp) "
        "coincides with during-closure congestion on 48/149 pairs vs 14/149 controls, though conditioning on remaining un-hit risk sets still leaves 9/101 vs 22/135. "
        "**Austin** 15-min Bluetooth segments ($n = 50$, 6 vs 7 discordances; 18.0% vs 20.0%, $P = 1.0$) are inconclusive."
    )
    add("")
    add("### Table S10 | California November 2024 retrospective replay (AUROC ladder & $2\\times 2$ conformal $2^{29}$ bounds; Extended Data Fig. 2) and Paris 1-h four-state breakdown (Fig. 5d)")
    add("")
    add("| California replay tier / Conformal arm (Nov 2024, $n=13{,}969$; $M=29$) | Metric / Coverage | Sharp $2^{29}$ bounds / Obs. $\\{1\\}$ PPV & abstention (iss. / obs.) | $\\{1\\}$ Recall (obs. / marg. $2^{29}$ / outer same-compl.) |")
    add("|---|---|---|---|")
    for rk, rlb in (
        ("Info-0_geom_clock", "AUROC: Geometry + clock"),
        ("Info-1_pre_volume", "AUROC: + Pre-incident flow"),
        ("Info-2_realtime_detector_only", "**AUROC: + Live 5-min detector**"),
        ("Info-3_plus_archived_type", "AUROC: + Catalog incident type"),
        ("Info-4a_hindsight_plus_dur", "AUROC: + Hindsight duration"),
        ("Info-4b_hindsight_plus_full_sev", "AUROC: + Hindsight severity"),
    ):
        d11 = lad[rk]["by_eval_month"]["2024-11"]
        lo, hi = d11["hgb_auroc_sharp_bounds"]
        add(f"| {rlb} | {d11['hgb_auroc_observable']:.4f} | Exact $2^{{29}}$: $[{lo:.4f}, {hi:.4f}]$ | Expected cal. error {d11['hgb_ece_observable']:.4f} |")
    for ck, clb, ad in (
        ("static_unstrat", "Static unstratified (illust. rank 92)", c11["static_split_conformal"]["naive_marginal"]),
        ("delayed_unstrat", "Delayed unstratified (illust. rank 91)", c11["online_aci_delayed_marginal"]),
        ("static_mondrian", "**Static Mondrian (illust. rank 92)**", c11["static_split_conformal"]["mondrian_class_conditional"]),
        ("delayed_mondrian", "**Delayed Mondrian (illust. rank 91)**", c11["online_aci_delayed_mondrian"]),
    ):
        rc = ca_rec[ck]
        ppv_s = f"{100*ad['singleton_pos_ppv']:.2f}%" if ad.get("singleton_pos_ppv") is not None else "NA"
        emp_s = f"; empty {ca_b25['delayed_unstrat_empty_rate_all_issued_pct']:.2f}% iss. / {ca_b25['delayed_unstrat_empty_rate_observable_pct']:.2f}% obs." if ck == "delayed_unstrat" else ""
        if ck == "static_mondrian":
            rec_s = f"**{cb_st['observable_recall_pct']:.2f}%** (502/1,248; $\\{{0,1\\}}$ {rc['reconstructed_pos_in_ambiguous_01_int']}); marg. **{cb_st['sharp_lower_recall_pct']:.2f}–{cb_st['sharp_upper_recall_pct']:.2f}%**"
        elif ck == "delayed_mondrian":
            rec_s = f"**{cb_dl['observable_recall_pct']:.2f}%** (461/1,248; $\\{{0,1\\}}$ {rc['reconstructed_pos_in_ambiguous_01_int']}); marg. **{cb_dl['sharp_lower_recall_pct']:.2f}–{cb_dl['sharp_upper_recall_pct']:.2f}%**; outer **+{ca_j25['min_pp']:.2f} to +{ca_j25['max_pp']:.2f} pp**"
        else:
            rec_s = f"{rc['reconstructed_singleton_alarm_recall_pct']:.2f}%"
        add(f"| {clb} | Marg. {100*ad['marginal_coverage']:.2f}% / Pos. {100*ad['positive_coverage']:.2f}% | Obs. PPV {ppv_s}; abstain {100*ad['all_issued_sets']['ambiguous_two_label_rate']:.2f}% iss. / {100*ad['ambiguous_two_label_rate']:.2f}% obs.{emp_s} | {rec_s} |")
    add(f"| **Paris 1-h matched pairs ($n=149$, 62 day clusters)** | States (dur./both/aft./none): 27/21/9/92 vs 9/5/22/113 | Overall {100*pa_p['real_rate']:.2f}% vs {100*pa_p['placebo_rate']:.2f}% ($P={pa_p['mcnemar_exact_two_sided_p']:.4f}$); broad {100*pa_sb['real_rate']:.2f}% vs {100*pa_sb['placebo_rate']:.2f}% ($P={pa_sb['mcnemar_exact_two_sided_p']:.2f}$) | **Narrow first-hit {100*pa_sn['real_rate']:.2f}% vs {100*pa_sn['placebo_rate']:.2f}% ($-8.72$ pp, $P={pa_sn['mcnemar_exact_two_sided_p']:.4f}$)** |")
    add("")

    add("![EDFig2](figures_v27/EDFig2.pdf)")
    add(
        "**Extended Data Fig. 2 | Virtual 6-m inductive loops, California 10-min retrospective replay and conformal abstention frontier.** "
        "**a**, Six-meter virtual inductive-loop occupancy-rule false-positive rate versus any-queue washout false-negative rate on NGSIM, "
        "with inset reporting 10-s alarm PPVs and separate matched-duration false-negative rates (Peachtree 300-s matched-duration denominator NA, distinct from the plotted any-queue washout curve; top), "
        "and UDOT Signal 7181 matched-inflow sub-cycle correlation (bottom). "
        "**b**, California fixed-clock ($t_0+10$ min, variable 10–470 min window) gradient-boosted AUROC ladder across evaluation months with exact $2^M$ missing-label bounds ($M = 37, 44, 29$). "
        "**c**, California November 2024 $2 \\times 2$ conformal comparison showing marginal coverage, positive set coverage and singleton $\\{1\\}$ recall with fixed-issued-set marginal and outer same-completion $2^{29}$ bounds (top; Table S10) plus daily delayed-Mondrian coverage and abstention trace (bottom). "
        "**d**, California singleton $\\{1\\}$ PPV–abstention frontier across miscoverage levels $\\alpha \\in \\{0.05, 0.10, 0.15, 0.20\\}$ relative to 8.95% prevalence."
    )
    add("")

    gt = b3_12["global_totals"]
    ow_pct = 100.0 * float(gt["overall_oneway_share"])
    add(
        f"**Global 40-city OpenStreetMap geometric context (Supplementary Fig. S1).** Across 40 urban $4 \\times 4$ km cores "
        f"({gt['total_oneway_arterial_segments']:,}/{gt['total_arterial_segments']:,} [{ow_pct:.2f}%] arterial segments carrying OSM "
        f"one-way/roundabout directionality; {gt['unique_clipped_arterial_segments']:,} unique boundary-clipped arterial segments), "
        f"enforcing legal `oneway` travel yields **14,204** directed signal-to-signal links (city median **162.1 m**, pooled **137.1 m**), "
        f"and degree-2 graph simplification reduces extra weakly connected components by 84.8% from **5,941** to **902** (matching the "
        f"40-m full-graph path count of **911** to 0.99%). Complete per-city metrics including per-city one-way shares across all 40 cities "
        f"are exported in `Source_Data_FigS1_osm40.csv`."
    )
    add("")
    add("![FigS1_osm40](figures_v27/FigS1_osm40.pdf)")
    add(
        "**Supplementary Fig. S1 | Global 40-city OpenStreetMap arterial spacing and graph-simplification context.** "
        "**a**, Spatial distribution of 40 sampled $4 \\times 4$ km urban cores colored by median major-arterial spacing ($L_{\\mathrm{major}}$); "
        "navy halos mark the three simulated corridors (Salt Lake City, Paris and Barcelona). "
        "**b**, Sensitivity of city median spacing to intersection definition across a 20-city display subset (all 40 cities in `Source_Data_FigS1_osm40.csv`). "
        "**c**, Degree-2 simplification cuts extra weakly connected components (WCC) from 5,941 to 902 (vs 911 path rule; top) and regional spacing shares (bottom)."
    )
    add("")

    hom_rep = int(hm13["explicit_replays_pi0"]) + int(hm13["explicit_replays_pi_cont"])
    prim_tot = 1600 + 3100 + 3120 + 800 + 720 + 1100 + int(c1b["total_shift_runs"])
    add("### Table S11 | Summary of core simulation suites, counterfactual replays and safety verification")
    add("")
    add(
        "All simulations used Eclipse SUMO 1.25.0 with decoupled paired departures and vehicle teleportation disabled (setting `time-to-teleport` to $-1$), "
        "enforcing 1-s controller minimum/maximum green and intergreen constraints. The collision column reports summed per-second colliding-vehicle steps "
        "(10 summed steps in static single-event runs, not 10 independent physical crashes; **zero** in all continuous and unseen shifts). "
        "Primary core runs (12,120 total) are separated strictly from same-seed counterfactual re-evaluations so run totals are never double-counted."
    )
    add("")
    add("| Simulation suite | Role | Runs / replays | Teleports | Colliding-veh. steps | Safety violations |")
    add("|---|---|---:|---:|---:|---:|")
    add("| Pressure & break-even precision (3 cities; Fig. 4d, Tables S5, S8) | Primary static | 1,600 | 0 | 6 | 0 |")
    add("| Salt Lake City same-clock replay ($n=200$; Fig. 4c,e, Table S8) | Primary static | 3,100 | 0 | 4 | 0 |")
    add("| Paris & Barcelona static transfer + core 360-s (Fig. 4d, ED Fig. 1b, Table S5) | Primary static | 3,120 | 0 | 0 | 0 |")
    add("| Barcelona $2\\times 2$ demand $\\times$ protocol factorial (ED Fig. 1a, Table S5) | Primary static | 800 | 0 | 0 | 0 |")
    add("| 3-city local contact & four-tier sensing (Table S6) | Primary static | 720 | 0 | 0 | 0 |")
    add("| Single-event queue-extension calibration & taxonomy (ED Fig. 1c, Table S6) | Pre-specified | 1,100 | 0 | 0 | 0 |")
    add(f"| Continuous 90-min shifts ($n=20$ histories/stratum; Figs. 2–4, Table S7) | Pre-specified | {c1b['total_shift_runs']:,} | 0 | 0 | 0 |")
    add(f"| **Primary core total** | **Core suites** | **{prim_tot:,}** | **0** | **10** | **0** |")
    add(f"| *Paris Rue Danton movement sensitivity (Table S5)* | *Same-seed audit* | *{p20['total_runs_reverified']:,}* | *0* | *0* | *0* |")
    add(f"| *Strict through-lane & internal-link endpoint audit (ED Fig. 1c, Table S6)* | *Same-seed audit* | *{c2_15['total_runs']:,}* | *0* | *0* | *0* |")
    add(f"| *Homogeneous 3-world common-prefix replays (Fig. 4b, Table S7)* | *Same-seed counterf.* | *{hom_rep:,}* | *0* | *0* | *0* |")
    add(f"| *Common-definition $J(h)$, $4\\times 3$ cohort & 1-s offset replays (Fig. 2d, Table S2)* | *Same-seed counterf.* | *{c1_14['total_distinct_5400s_runs'] + v24_1['n_distinct_5400s_runs']:,}* | *0* | *0* | *0* |")
    add(f"| *Closed-loop cancel-only & counterfactual continuation (Fig. 3a,c–d, Table S3)* | *Same-seed counterf.* | *{4*v25_1['n_shifts_per_arm']:,} (+{v25_1['branch_replays_total']:,} br.)* | *0* | *0* | *0* |")
    add(f"| *Pre-registered unseen 40-history replication & noisy sensor (Fig. 3b, Table S4)* | *Unseen OOS* | *1,040 (+{v25_2['branch_replays_total']:,} br.)* | *0* | *0* | *0* |")
    add("")
    add(
        "*Archival note:* An additional 492 shifts (1,176 counterfactual branch replays; zero teleports, collisions or safety violations) "
        "from earlier developmental sensitivity runs and baseline consistency checks are archived separately in the project repository."
    )
    add("")

    OUT_SI.write_text("\n".join(L), encoding="utf-8")
    print(f"Wrote {OUT_SI} ({len(L)} lines, {OUT_SI.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
