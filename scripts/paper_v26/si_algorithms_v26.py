#!/usr/bin/env python3
"""Single canonical source for Supplementary Algorithms S1 and S2 (v26.2).

Guarantees 1-to-1 Markdown-to-LaTeX fidelity, disambiguated notation across policy arms
(sans-serif A, B, C, F, G, P, S), conformal sets (\\hat{\\mathcal{C}}_i), ACI learning rate (\\eta),
probing probability (p_{\\mathrm{probe}}) and IPW weights (\\omega_i), plus complete Algorithm S2
state definitions and exact 5-decimal logged-score replay consistency.
"""

from __future__ import annotations


def render_algorithm_s1_markdown() -> str:
    return "\n".join([
        "<!-- ALGO_BLOCK:S1 -->",
        "**Algorithm S1: Downstream-anchored critical-approach queue-extension operator (1-s primary vs 5-s sensitivity/admission fallback), strict through-lane check and internal-link sensitivity**",
        "",
        (
            "- **Input:** Ordered critical-approach external edges $\\mathcal{E}_{\\mathrm{crit}} = (e_1, \\dots, e_M)$ "
            "(upstream $\\to$ downstream; offsets $\\mathrm{off}(e)$; total length $L_{\\mathrm{ext}} = \\sum_{e \\in \\mathcal{E}_{\\mathrm{crit}}} \\ell(e)$; "
            "blocked edge $e_{\\mathrm{blk}} \\notin \\mathcal{E}_{\\mathrm{crit}}$); thresholds $v_{\\mathrm{thr}} = 1.5\\,\\mathrm{m\\,s^{-1}}$, "
            "$\\delta_{\\mathrm{end}} = 25.0\\,\\mathrm{m}$, $\\delta_{\\mathrm{gap}} = 15.0\\,\\mathrm{m}$; onset $t_0$, horizon $T_{\\mathrm{end}}$, "
            "post-issue observation window $\\mathcal{T}_{\\mathrm{post}} = (t_0 + 60, \\min(T_{\\mathrm{end}} - 1, t_0 + 1200)] \\cap \\mathbb{Z}$ "
            "(19 min ending 20 min after onset; earliest metering enablement $t_{\\mathrm{act}} = t_0 + 70\\,\\mathrm{s}$ leaves a 10-s pre-actuation window "
            "$(t_0+60, t_0+70]$ logged separately and never attributed as prevented by current-slot control), pre-issue window "
            "$\\mathcal{T}_{\\mathrm{pre}} = [t_0, t_0 + 60] \\cap \\mathbb{Z}$; legal connection graph $\\mathcal{G}_{\\mathrm{conn}}$ "
            "and internal lane set $\\mathcal{E}_{\\mathrm{int}}$ of length $L_{\\mathrm{int}}$ (Salt Lake City $+49.99$, Barcelona $+3.00$, Paris $+6.32\\,\\mathrm{m}$). "
            "**Output:** Primary 1-s pooled label $y_{\\mathrm{chain},25}$, 5-s sustained sensitivity and admission fallback $y_{\\mathrm{chain,5s}}$, "
            "pre-actuation flag $y_{\\mathrm{pre\\text{-}act}}$, pre-issue flag $y_{\\mathrm{pre}}$, strict through-lane labels "
            "$(y_{\\mathrm{thr,ext}}, y_{\\mathrm{thr,ext,5s}})$, and internal-link labels "
            "$(y_{\\mathrm{int,pool}}, y_{\\mathrm{int,pool,5s}}, y_{\\mathrm{int,thr}}, y_{\\mathrm{int,thr,5s}})$."
        ),
        (
            "1. **Single-seed sub-operator $\\mathrm{ChainHit}(\\mathcal{V}_t, L_{\\mathrm{tot}})$:** "
            "For each slow vehicle $v \\in \\mathcal{V}_t$ ($v(t) \\le v_{\\mathrm{thr}}$), set upstream front-bumper distance "
            "$d_f(v) \\leftarrow \\max(0, L_{\\mathrm{tot}} - [\\mathrm{off}(e_v) + x_v(t)])$ and unclamped rear-bumper distance "
            "$d_r(v) \\leftarrow d_f(v) + \\ell_v$. Sort $\\mathcal{V}_t$ in ascending order of $d_f(v)$ as $(v_0, \\dots, v_{m-1})$. "
            "If $m = 0$ or $d_f(v_0) > \\delta_{\\mathrm{end}}$, return $0$. Seed exclusively from the downstream-most slow vehicle: "
            "$\\mathcal{Q} \\leftarrow \\{v_0\\}$, $d_{\\mathrm{tail}} \\leftarrow d_r(v_0)$. For $k = 1 \\dots m-1$: "
            "if $d_f(v_k) - d_{\\mathrm{tail}} \\le \\delta_{\\mathrm{gap}}$, append $v_k$ and set $d_{\\mathrm{tail}} \\leftarrow \\max(d_{\\mathrm{tail}}, d_r(v_k))$; "
            "else break (e.g., $[1,6]\\,\\mathrm{m}$ and $[24,29]\\,\\mathrm{m}$ leave an $18\\,\\mathrm{m} > 15\\,\\mathrm{m}$ gap). "
            "Return $\\mathbf{1}[d_{\\mathrm{tail}} \\ge L_{\\mathrm{tot}} - \\delta_{\\mathrm{end}}]$."
        ),
        (
            "2. **Primary 1-s pooled label vs 5-s sustained sensitivity / admission fallback:** "
            "For each integer second $t \\in \\mathcal{T}_{\\mathrm{pre}} \\cup \\mathcal{T}_{\\mathrm{post}}$, collect slow vehicles "
            "$\\mathcal{V}_t^{\\mathrm{ext}}$ on $\\mathcal{E}_{\\mathrm{crit}}$ ($e_{\\mathrm{blk}}$ excluded; simultaneous slow traffic on $e_{\\mathrm{blk}}$ logged separately) "
            "and set $h_t^{\\mathrm{pool}} \\leftarrow \\mathrm{ChainHit}(\\mathcal{V}_t^{\\mathrm{ext}}, L_{\\mathrm{ext}})$. "
            "Set $y_{\\mathrm{chain},25} \\leftarrow \\mathbf{1}[\\max_{t \\in \\mathcal{T}_{\\mathrm{post}}} h_t^{\\mathrm{pool}} = 1]$, "
            "$y_{\\mathrm{pre\\text{-}act}} \\leftarrow \\mathbf{1}[\\max_{t \\in (t_0+60, t_0+70]} h_t^{\\mathrm{pool}} = 1]$, "
            "$y_{\\mathrm{pre}} \\leftarrow \\mathbf{1}[\\max_{t \\in \\mathcal{T}_{\\mathrm{pre}}} h_t^{\\mathrm{pool}} = 1]$, and "
            "$y_{\\mathrm{chain,5s}} \\leftarrow \\mathbf{1}[\\exists\\, t : \\{t, \\dots, t+4\\} \\subseteq \\mathcal{T}_{\\mathrm{post}} \\land \\prod_{r=0}^{4} h_{t+r}^{\\mathrm{pool}} = 1]$."
        ),
        (
            "3. **Strict legal through-lane and junction internal-link sensitivities:** "
            "Build end-to-end legal through-track set $\\mathcal{P}_{\\mathrm{thr}}$ strictly via explicit road-network connections in $\\mathcal{G}_{\\mathrm{conn}}$ "
            "across consecutive edges of $\\mathcal{E}_{\\mathrm{crit}}$ (no lane-index stitching; dead-end drop lanes such as Paris curb lane L0 are excluded). "
            "Form physical corridor $\\mathcal{E}_{\\mathrm{phys}} \\leftarrow \\mathcal{E}_{\\mathrm{crit}} \\cup \\mathcal{E}_{\\mathrm{int}}$ "
            "of length $L_{\\mathrm{phys}} \\leftarrow L_{\\mathrm{ext}} + L_{\\mathrm{int}}$. For each $t \\in \\mathcal{T}_{\\mathrm{post}}$, compute "
            "$h_t^{\\mathrm{thr}} \\leftarrow \\max_{\\pi \\in \\mathcal{P}_{\\mathrm{thr}}} \\mathrm{ChainHit}(\\mathcal{V}_{t,\\pi}^{\\mathrm{ext}}, L_{\\mathrm{ext}})$, "
            "$h_t^{\\mathrm{int,pool}} \\leftarrow \\mathrm{ChainHit}(\\mathcal{V}_t^{\\mathrm{phys}}, L_{\\mathrm{phys}})$, and "
            "$h_t^{\\mathrm{int,thr}} \\leftarrow \\max_{\\pi \\in \\mathcal{P}_{\\mathrm{thr}}} \\mathrm{ChainHit}(\\mathcal{V}_{t,\\pi}^{\\mathrm{phys}}, L_{\\mathrm{phys}})$, "
            "aggregating 1-s max and 5-s sustained indicators identically."
        ),
        "<!-- /ALGO_BLOCK:S1 -->",
    ])


def render_algorithm_s1_latex() -> str:
    return "\n".join([
        r"\begin{algorithm}[H]",
        r"\caption{Downstream-anchored critical-approach queue-extension operator (1-s primary vs 5-s sensitivity/admission fallback), strict through-lane check and internal-link sensitivity}",
        r"\KwIn{Ordered critical-approach external edges $\mathcal{E}_{\mathrm{crit}} = (e_1, \dots, e_M)$ (upstream $\to$ downstream; offsets $\mathrm{off}(e)$; total length $L_{\mathrm{ext}} = \sum_{e \in \mathcal{E}_{\mathrm{crit}}} \ell(e)$; blocked edge $e_{\mathrm{blk}} \notin \mathcal{E}_{\mathrm{crit}}$); thresholds $v_{\mathrm{thr}} = 1.5\,\mathrm{m\,s^{-1}}$, $\delta_{\mathrm{end}} = 25.0\,\mathrm{m}$, $\delta_{\mathrm{gap}} = 15.0\,\mathrm{m}$; onset $t_0$, horizon $T_{\mathrm{end}}$, post-issue observation window $\mathcal{T}_{\mathrm{post}} = (t_0 + 60,\, \min(T_{\mathrm{end}} - 1,\, t_0 + 1200)] \cap \mathbb{Z}$ ($19\,\mathrm{min}$ ending $20\,\mathrm{min}$ after onset; earliest metering enablement $t_{\mathrm{act}} = t_0 + 70\,\mathrm{s}$ leaves a $10\text{-s}$ pre-actuation window $(t_0+60, t_0+70]$ logged separately and never attributed as prevented by current-slot control), pre-issue window $\mathcal{T}_{\mathrm{pre}} = [t_0, t_0 + 60] \cap \mathbb{Z}$; legal connection graph $\mathcal{G}_{\mathrm{conn}}$ and internal lane set $\mathcal{E}_{\mathrm{int}}$ of length $L_{\mathrm{int}}$ (Salt Lake City $+49.99$, Barcelona $+3.00$, Paris $+6.32\,\mathrm{m}$)}",
        r"\KwOut{\textbf{Primary 1-s pooled label} $y_{\mathrm{chain},25}$, \textbf{5-s sustained sensitivity and admission fallback} $y_{\mathrm{chain,5s}}$, pre-actuation flag $y_{\mathrm{pre\text{-}act}}$, pre-issue flag $y_{\mathrm{pre}}$, strict through-lane labels $(y_{\mathrm{thr,ext}}, y_{\mathrm{thr,ext,5s}})$, and internal-link labels $(y_{\mathrm{int,pool}}, y_{\mathrm{int,pool,5s}}, y_{\mathrm{int,thr}}, y_{\mathrm{int,thr,5s}})$}",
        r"\tcc{Step 1: Single-Seed Queue-Extension Sub-Operator $\mathrm{ChainHit}(\mathcal{V}_t, L_{\mathrm{tot}})$}",
        r"For each slow vehicle $v \in \mathcal{V}_t$ ($v(t) \le v_{\mathrm{thr}}$), set $d_f(v) \leftarrow \max\!\big(0,\, L_{\mathrm{tot}} - [\mathrm{off}(e_v) + x_v(t)]\big)$ and unclamped rear-bumper distance $d_r(v) \leftarrow d_f(v) + \ell_v$\;",
        r"Sort $\mathcal{V}_t$ in ascending order of $d_f(v)$ as $(v_0, v_1, \dots, v_{m-1})$\;",
        r"\If{$m = 0$ \textbf{or} $d_f(v_0) > \delta_{\mathrm{end}}$}{\KwReturn $0$\;}",
        r"Seed exclusively from the downstream-most slow vehicle: $\mathcal{Q} \leftarrow \{v_0\}$, $d_{\mathrm{tail}} \leftarrow d_r(v_0)$\;",
        r"\For{$k \leftarrow 1$ \KwTo $m - 1$}{",
        r"  \eIf{$d_f(v_k) - d_{\mathrm{tail}} \le \delta_{\mathrm{gap}}$}{",
        r"    $\mathcal{Q} \leftarrow \mathcal{Q} \cup \{v_k\}$;\quad $d_{\mathrm{tail}} \leftarrow \max\!\big(d_{\mathrm{tail}},\, d_r(v_k)\big)$\;",
        r"  }{",
        r"    \KwBreak \emph{(e.g., $[1, 6]\,\mathrm{m}$ and $[24, 29]\,\mathrm{m}$ leave an $18\,\mathrm{m} > 15\,\mathrm{m}$ gap)}\;",
        r"  }",
        r"}",
        r"\KwReturn $\mathbf{1}\!\left[d_{\mathrm{tail}} \ge L_{\mathrm{tot}} - \delta_{\mathrm{end}}\right]$\;",
        r"\tcc{Step 2: Primary 1-s Pooled Label vs 5-s Sustained Sensitivity / Admission Fallback}",
        r"\For{each integer second $t \in \mathcal{T}_{\mathrm{pre}} \cup \mathcal{T}_{\mathrm{post}}$}{",
        r"  Collect slow vehicles $\mathcal{V}_t^{\mathrm{ext}}$ on $\mathcal{E}_{\mathrm{crit}}$ ($e_{\mathrm{blk}}$ excluded; simultaneous slow traffic on $e_{\mathrm{blk}}$ logged separately) and set $h_t^{\mathrm{pool}} \leftarrow \mathrm{ChainHit}(\mathcal{V}_t^{\mathrm{ext}},\, L_{\mathrm{ext}})$\;",
        r"}",
        r"Set $y_{\mathrm{chain},25} \leftarrow \mathbf{1}\!\left[\max_{t \in \mathcal{T}_{\mathrm{post}}} h_t^{\mathrm{pool}} = 1\right]$, $y_{\mathrm{pre\text{-}act}} \leftarrow \mathbf{1}\!\left[\max_{t \in (t_0+60, t_0+70]} h_t^{\mathrm{pool}} = 1\right]$, $y_{\mathrm{pre}} \leftarrow \mathbf{1}\!\left[\max_{t \in \mathcal{T}_{\mathrm{pre}}} h_t^{\mathrm{pool}} = 1\right]$, and $y_{\mathrm{chain,5s}} \leftarrow \mathbf{1}\!\left[\exists\, t : \{t, \dots, t+4\} \subseteq \mathcal{T}_{\mathrm{post}} \land \prod_{r=0}^{4} h_{t+r}^{\mathrm{pool}} = 1\right]$\;",
        r"\tcc{Step 3: Strict Legal Through-Lane and Junction Internal-Link Sensitivities}",
        r"Build end-to-end legal through-track set $\mathcal{P}_{\mathrm{thr}}$ strictly via explicit road-network connections in $\mathcal{G}_{\mathrm{conn}}$ across consecutive edges of $\mathcal{E}_{\mathrm{crit}}$ (no lane-index stitching; dead-end drop lanes such as Paris curb lane L0 are excluded)\;",
        r"Form physical corridor $\mathcal{E}_{\mathrm{phys}} \leftarrow \mathcal{E}_{\mathrm{crit}} \cup \mathcal{E}_{\mathrm{int}}$ of length $L_{\mathrm{phys}} \leftarrow L_{\mathrm{ext}} + L_{\mathrm{int}}$\;",
        r"\For{each integer second $t \in \mathcal{T}_{\mathrm{post}}$}{",
        r"  $h_t^{\mathrm{thr}} \leftarrow \max_{\pi \in \mathcal{P}_{\mathrm{thr}}} \mathrm{ChainHit}(\mathcal{V}_{t,\pi}^{\mathrm{ext}},\, L_{\mathrm{ext}})$;\quad $h_t^{\mathrm{int,pool}} \leftarrow \mathrm{ChainHit}(\mathcal{V}_t^{\mathrm{phys}},\, L_{\mathrm{phys}})$;\quad $h_t^{\mathrm{int,thr}} \leftarrow \max_{\pi \in \mathcal{P}_{\mathrm{thr}}} \mathrm{ChainHit}(\mathcal{V}_{t,\pi}^{\mathrm{phys}},\, L_{\mathrm{phys}})$\;",
        r"}",
        r"Aggregate $1\text{-s}$ max and $5\text{-s}$ sustained indicators identically across $h^{\mathrm{thr}}$, $h^{\mathrm{int,pool}}$, and $h^{\mathrm{int,thr}}$\;",
        r"\end{algorithm}",
    ])


def render_algorithm_s2_markdown() -> str:
    return "\n".join([
        "<!-- ALGO_BLOCK:S2 -->",
        "**Algorithm S2: Augmented vs capped Mondrian ACI, cancel-only and pre-actuation-gated probing, noisy-sensor stress test, and counterfactual continuation replay**",
        "",
        (
            "- **Input & State Definitions:** Nominal miscoverage $\\alpha = 0.10$, ACI learning rate $\\eta = 0.04$, clip range $[0.001, 0.999]$, "
            "probing probability $p_{\\mathrm{probe}} = 0.20$, $\\mathsf{mode} \\in \\{\\mathrm{augmented}, \\mathrm{capped}\\}$, "
            "policy $\\mathsf{pol} \\in \\{\\mathsf{C}, \\mathsf{P}, \\mathsf{S}, \\mathsf{B}, \\mathsf{G}, \\mathsf{G}_{\\mathrm{noisy}}\\}$ "
            "(Censored, Unconditional Probe-20, Pre-Actuation Sensing, Cancel-Only, Pre-Actuation Gated, Noisy-Sensor Gated); "
            "sorted calibration nonconformity arrays $\\mathbf{s}^{(0)} = \\{\\hat{p}_j : y_j = 0\\}$ (length $n_0$) and "
            "$\\mathbf{s}^{(1)} = \\{1 - \\hat{p}_j : y_j = 1\\}$ (length $n_1$); delayed feedback priority queue "
            "$\\mathcal{Q}_{\\mathrm{fb}}$ storing matured tuples $(y, \\mathrm{err}, \\omega, T_{\\mathrm{avail}})$ with "
            "$\\mathrm{err} = \\mathbf{1}[y \\notin \\hat{\\mathcal{C}}_i]$, class levels $(\\alpha_0, \\alpha_1) \\in [0.001, 0.999]^2$, "
            "and 10-s lagged detector buffer $\\rho_{\\mathrm{up}}^{\\mathrm{lag}}$; 4-shift history $s \\in \\{1..4\\}$ ($H = 5{,}400\\,\\mathrm{s}$; "
            "$T_{\\mathrm{abs}} = (s-1)H+t$) with 4 non-overlapping disruptions/shift ($t_i = 600 + 900k \\pm 30\\,\\mathrm{s}$, "
            "issue $t_i + 60\\,\\mathrm{s}$, enablement $t_i + 70\\,\\mathrm{s}$, cutoff $\\tau_{\\mathrm{hor},i} = \\min(H-1, t_i+1200\\,\\mathrm{s})$, "
            "independent uniforms $U_i \\sim \\mathrm{Uniform}(0, 1)$). "
            "**Output:** Action sequence $(A_1, \\dots, A_{16})$, executed metering green-seconds, fixed-holdout $Y_i(\\mathcal{H}_i, 0; \\pi_0)$ "
            "and true online continuation $Y_i(\\mathcal{H}_i, 0; \\pi_{>i}^{\\mathrm{online}})$."
        ),
        (
            "1. **Class-conditional quantile operator $Q(\\mathbf{s}^{(y)}, \\alpha_y; \\mathsf{mode})$:** "
            "Return $1$ if $n_y = 0$ or $\\alpha_y \\le 0$; else set 1-indexed rank $k \\leftarrow \\lceil (n_y + 1)(1 - \\alpha_y) \\rceil$. "
            "Under `augmented`, return $1$ if $k > n_y$, else $s^{(y)}_{(\\max(1, k))}$; under `capped`, return $s^{(y)}_{(\\min(\\max(1, k), n_y))}$."
        ),
        (
            "2. **Cross-shift delayed feedback, cancel-only, pre-actuation-gated and noisy-sensor probing:** "
            "Initialize $\\mathcal{Q}_{\\mathrm{fb}} \\leftarrow \\emptyset$ and $(\\alpha_0, \\alpha_1) \\leftarrow (\\alpha, \\alpha)$ once at history start ($s=1, t=0$), "
            "persisting across shifts while traffic resets each shift. At each disruption issue $T_{\\mathrm{issue},i} = (s-1)H + t_i + 60\\,\\mathrm{s}$, "
            "pop all matured $(y, \\mathrm{err}, \\omega, T_{\\mathrm{avail}}) \\in \\mathcal{Q}_{\\mathrm{fb}}$ with $T_{\\mathrm{avail}} \\le T_{\\mathrm{issue},i}$ and update "
            "$\\alpha_y \\leftarrow \\mathrm{clip}(\\alpha_y + \\eta \\omega (\\alpha - \\mathrm{err}), 0.001, 0.999)$. "
            "Form $\\hat{\\mathcal{C}}_i \\leftarrow \\{0 : \\hat{p}_i \\le Q_0\\} \\cup \\{1 : 1 - \\hat{p}_i \\le Q_1\\}$ "
            "(where $Q_y = Q(\\mathbf{s}^{(y)}, \\alpha_y)$) and alert $I_{\\mathrm{alert},i} \\leftarrow \\mathbf{1}[\\hat{\\mathcal{C}}_i = \\{1\\}]$ "
            "(never actuate on $\\emptyset$; note that whenever $Q_0 + Q_1 \\ge 1$, $\\hat{p}_i > Q_0$ automatically implies $\\hat{p}_i \\ge 1 - Q_1$). "
            "Monitor causal pre-actuation hit $y_{\\mathrm{pre\\text{-}act},i} \\in \\{0, 1\\}$ over $(t_i+60, t_i+70]$ by $t_{\\mathrm{act},i} = t_i + 70\\,\\mathrm{s}$ "
            "(under $\\mathsf{G}_{\\mathrm{noisy}}$, replace by $\\tilde{y}_{\\mathrm{pre\\text{-}act},i}$: 5-s lag [$t_{\\mathrm{hit}} \\le t_i+65$], "
            "10% false-negative rate on detectable hits, 2% false-positive rate on all non-detectable $\\{1\\}$ alerts—unresolved or post-65 s hits):"
        ),
        "   - Non-alert ($I_{\\mathrm{alert},i} = 0$): set $A_i \\leftarrow 0$, observe $y_{\\mathrm{obs},i}$ at maturation ($T_{\\mathrm{avail},i} = (s-1)H + t_{\\mathrm{hit},i}$ if positive, else $(s-1)H + \\tau_{\\mathrm{hor},i}$) and push with unit weight $\\omega_i \\leftarrow 1$.",
        "   - Unconditional probing ($\\mathsf{P}$) with $U_i < p_{\\mathrm{probe}}$: holdout probe ($A_i \\leftarrow 0$, push $y_{\\mathrm{obs},i}$ at maturation $T_{\\mathrm{avail},i}$ with $\\omega_i \\leftarrow 1/p_{\\mathrm{probe}} = 5$).",
        "   - Cancel-only ($\\mathsf{B}$): if $y_{\\mathrm{pre\\text{-}act},i} = 1$, cancel pending probe ($U_i < p_{\\mathrm{probe}}$) and meter ($A_i \\leftarrow 1$) while preserving $\\mathsf{P}$'s exact feedback rule (push $y_{\\mathrm{obs},i} = 1$ with $\\omega_i \\leftarrow 5$ iff $U_i < p_{\\mathrm{probe}}$, else censored); if $y_{\\mathrm{pre\\text{-}act},i} = 0$, probe iff $U_i < p_{\\mathrm{probe}}$ ($\\omega_i \\leftarrow 5$), else meter (censored).",
        "   - Pre-actuation-gated ($\\mathsf{G}$) & noisy-sensor gated ($\\mathsf{G}_{\\mathrm{noisy}}$): let $g_i \\leftarrow y_{\\mathrm{pre\\text{-}act},i}$ (or $\\tilde{y}_{\\mathrm{pre\\text{-}act},i}$). If $g_i = 1$, cancel pending probe ($U_i < p_{\\mathrm{probe}}$), meter ($A_i \\leftarrow 1$) at $t_{\\mathrm{act},i}$, and push declared $y = 1$ with unit weight $\\omega_i \\leftarrow 1$ across all sensor-triggered $\\{1\\}$ alerts (even on a noisy-sensor false positive; $T_{\\mathrm{avail},i} = (s-1)H + t_{\\mathrm{hit},i}$ under exact sensing, $(s-1)H + t_{\\mathrm{act},i}$ under noisy declaration, queued prior to the next decision); if $g_i = 0$, probe ($A_i \\leftarrow 0$, push true $y_{\\mathrm{obs},i}$ at maturation, $\\omega_i \\leftarrow 5$) iff $U_i < p_{\\mathrm{probe}}$, else meter (censored).",
        "   - Remaining metered actuation ($A_i = 1$) & pre-actuation sensing ($\\mathsf{S}$): actuate metering at $t_{\\mathrm{act},i}$ under 10-s-lagged guard $h_d = \\mathrm{clip}((0.65 - \\rho_{\\mathrm{up}}^{\\mathrm{lag}})/0.40, 0, 1)$ and 15-s recovery detector (or $t_i + 660\\,\\mathrm{s}$ cap + hold); push $(1, \\mathbf{1}[1 \\notin \\hat{\\mathcal{C}}_i], 1, T_{\\mathrm{avail},i})$ iff $\\mathsf{pol} = \\mathsf{S}$ and $y_{\\mathrm{pre\\text{-}act},i} = 1$, else censored.",
        (
            "3. **Single-target counterfactual evaluation (fixed $\\pi_0$ and true online $\\pi_{>i}^{\\mathrm{online}}$):** "
            "Evaluated uniformly across all 16 slots per history (alerted and non-alerted), distinct from external $Y_i(\\bar{0})$: "
            "when $y_{\\mathrm{pre\\text{-}act},i} = 1$ (label already fixed to 1 before enablement) or the realized trajectory already matches the required suffix "
            "($A_i = 0$ with matching future actions), the exact label is reused directly without redundant simulation. "
            "Otherwise, replay shift $s$ from $(s, t=0)$ with identical seed, demand, shift-start $(\\alpha_0, \\alpha_1, \\mathcal{Q}_{\\mathrm{fb}})$ "
            "and prefix $A_{<i}$, intervene $\\mathrm{do}(A_i = 0)$, and advance to the first 1-s hit or $\\tau_{\\mathrm{hor},i}$ (stopping once a monotone 1-s hit occurs): "
            "(i) *fixed-holdout* $Y_i(\\mathcal{H}_i, 0; \\pi_0)$ replays fixed action vectors with $A_{>i} \\leftarrow 0$; "
            "(ii) *true online continuation* $Y_i(\\mathcal{H}_i, 0; \\pi_{>i}^{\\mathrm{online}})$ verifies five-decimal logged-score parity ($|\\hat{p}_i^{\\mathrm{replay}} - \\hat{p}_i| \\le 10^{-9}$ after rounding to 5 decimals) and re-executes live features, scoring, quantiles, queue pops and gating on later slots $j > i$ prior to termination "
            "(audited against fixed-future replay in Table S9a, recording all later-slot action shifts observed before label resolution)."
        ),
        "<!-- /ALGO_BLOCK:S2 -->",
    ])


def render_algorithm_s2_latex() -> str:
    return "\n".join([
        r"\begingroup\SetAlFnt{\footnotesize}\SetAlCapFnt{\small}\SetAlCapNameFnt{\small}",
        r"\begin{algorithm}[H]",
        r"\caption{Augmented vs capped Mondrian ACI, cancel-only and pre-actuation-gated probing, noisy-sensor stress test, and counterfactual continuation replay}",
        r"\KwIn{Nominal miscoverage $\alpha = 0.10$, ACI learning rate $\eta = 0.04$, clip $[0.001, 0.999]$, probing rate $p_{\mathrm{probe}} = 0.20$, $\mathsf{mode} \in \{\mathrm{augmented}, \mathrm{capped}\}$, policy $\mathsf{pol} \in \{\mathsf{C}, \mathsf{P}, \mathsf{S}, \mathsf{B}, \mathsf{G}, \mathsf{G}_{\mathrm{noisy}}\}$; sorted calibration arrays $\mathbf{s}^{(0)} = \{\hat{p}_j : y_j = 0\}$ ($n_0$), $\mathbf{s}^{(1)} = \{1 - \hat{p}_j : y_j = 1\}$ ($n_1$); feedback queue $\mathcal{Q}_{\mathrm{fb}}$ storing $(y, \mathrm{err}, \omega, T_{\mathrm{avail}})$ with $\mathrm{err} = \mathbf{1}[y \notin \hat{\mathcal{C}}_i]$, levels $(\alpha_0, \alpha_1) \in [0.001, 0.999]^2$, 10-s lagged density $\rho_{\mathrm{up}}^{\mathrm{lag}}$; 4-shift history $s \in \{1..4\}$ ($H = 5{,}400\,\mathrm{s}$; $T_{\mathrm{abs}} = (s-1)H + t$) with 4 non-overlapping disruptions/shift ($t_i = 600 + 900k \pm 30\,\mathrm{s}$, issue $t_i + 60\,\mathrm{s}$, enablement $t_i + 70\,\mathrm{s}$, cutoff $\tau_{\mathrm{hor},i} = \min(H-1, t_i+1200\,\mathrm{s})$, $U_i \sim \mathrm{Uniform}(0, 1)$)}",
        r"\KwOut{Action sequence $(A_1, \dots, A_{16})$, executed metering green-seconds, fixed-holdout $Y_i(\mathcal{H}_i, 0; \pi_0)$ and true online continuation $Y_i(\mathcal{H}_i, 0; \pi_{>i}^{\mathrm{online}})$}",
        r"\tcc{Step 1: Class-Conditional Split-Conformal Quantile Operator $Q(\mathbf{s}^{(y)}, \alpha_y; \mathsf{mode})$}",
        r"\If{$n_y = 0$ \textbf{or} $\alpha_y \le 0$}{\KwReturn $1$\;}",
        r"Set $1$-indexed rank $k \leftarrow \lceil (n_y + 1)(1 - \alpha_y) \rceil$\;",
        r"\eIf{$\mathsf{mode} = \mathrm{augmented}$}{\KwReturn $1$ if $k > n_y$, else $s^{(y)}_{(\max(1, k))}$\;}{\KwReturn $s^{(y)}_{(\min(\max(1, k),\, n_y))}$ \emph{(capped mode)}\;}",
        r"\tcc{Step 2: Cross-Shift Delayed Feedback, Cancel-Only, Pre-Actuation-Gated and Noisy-Sensor Probing}",
        r"Initialize $\mathcal{Q}_{\mathrm{fb}} \leftarrow \emptyset$ and $(\alpha_0, \alpha_1) \leftarrow (\alpha, \alpha)$ once at history start ($s = 1, t = 0$), persisting across shifts while traffic resets each shift\;",
        r"\For{each shift $s \in \{1, 2, 3, 4\}$}{",
        r"  \For{each disruption slot $i$ at $T_{\mathrm{issue},i} = (s - 1)H + t_i + 60\,\mathrm{s}$}{",
        r"    Pop all matured $(y, \mathrm{err}, \omega, T_{\mathrm{avail}}) \in \mathcal{Q}_{\mathrm{fb}}$ with $T_{\mathrm{avail}} \le T_{\mathrm{issue},i}$; update $\alpha_y \leftarrow \mathrm{clip}\!\big(\alpha_y + \eta\, \omega\, (\alpha - \mathrm{err}),\, 0.001,\, 0.999\big)$\;",
        r"    Form $\hat{\mathcal{C}}_i \leftarrow \{0 : \hat{p}_i \le Q_0\} \cup \{1 : 1 - \hat{p}_i \le Q_1\}$ ($Q_y = Q(\mathbf{s}^{(y)}, \alpha_y)$) and alert $I_{\mathrm{alert},i} \leftarrow \mathbf{1}[\hat{\mathcal{C}}_i = \{1\}]$ \emph{(never actuate on $\emptyset$; when $Q_0 + Q_1 \ge 1$, $\hat{p}_i > Q_0 \Rightarrow \hat{p}_i \ge 1 - Q_1$)}\;",
        r"    Monitor causal pre-actuation hit $y_{\mathrm{pre\text{-}act},i} \in \{0, 1\}$ over $(t_i + 60,\, t_i + 70]$ by $t_{\mathrm{act},i} = t_i + 70\,\mathrm{s}$ (under $\mathsf{G}_{\mathrm{noisy}}$, replace by $\tilde{y}_{\mathrm{pre\text{-}act},i}$: 5-s lag [$t_{\mathrm{hit}} \le t_i+65$], 10\% FN on detectable hits, 2\% FP on non-detectable $\{1\}$ alerts)\;",
        r"    \uIf{$I_{\mathrm{alert},i} = 0$}{",
        r"      Set $A_i \leftarrow 0$, observe $y_{\mathrm{obs},i}$ at maturation ($T_{\mathrm{avail},i} = (s-1)H + t_{\mathrm{hit},i}$ if positive, else $(s-1)H + \tau_{\mathrm{hor},i}$) and push with unit weight $\omega_i \leftarrow 1$\;",
        r"    }\uElseIf{$\mathsf{pol} = \mathsf{P}$ \textbf{and} $U_i < p_{\mathrm{probe}}$}{",
        r"      Unconditional holdout probe: $A_i \leftarrow 0$, push $y_{\mathrm{obs},i}$ at maturation $T_{\mathrm{avail},i}$ with $\omega_i \leftarrow 1/p_{\mathrm{probe}} = 5$\;",
        r"    }\uElseIf{$\mathsf{pol} = \mathsf{B}$}{",
        r"      \eIf{$y_{\mathrm{pre\text{-}act},i} = 1$}{",
        r"        Cancel pending probe ($U_i < p_{\mathrm{probe}}$); meter $A_i \leftarrow 1$; preserve $\mathsf{P}$'s feedback rule (push $y_{\mathrm{obs},i} = 1$ with $\omega_i \leftarrow 5$ iff $U_i < p_{\mathrm{probe}}$, else censored)\;",
        r"      }{",
        r"        If $U_i < p_{\mathrm{probe}}$, probe ($A_i \leftarrow 0$, $\omega_i \leftarrow 5$); else meter ($A_i \leftarrow 1$, censored)\;",
        r"      }",
        r"    }\uElseIf{$\mathsf{pol} \in \{\mathsf{G},\, \mathsf{G}_{\mathrm{noisy}}\}$}{",
        r"      Let $g_i \leftarrow y_{\mathrm{pre\text{-}act},i}$ (or $\tilde{y}_{\mathrm{pre\text{-}act},i}$)\;",
        r"      \eIf{$g_i = 1$}{",
        r"        Cancel pending probe ($U_i < p_{\mathrm{probe}}$); meter $A_i \leftarrow 1$ at $t_{\mathrm{act},i}$; push declared $y = 1$ with unit weight $\omega_i \leftarrow 1$ across all sensor-triggered $\{1\}$ alerts ($T_{\mathrm{avail},i} = (s-1)H + t_{\mathrm{hit},i}$ exact, $(s-1)H + t_{\mathrm{act},i}$ noisy, queued before the next decision)\;",
        r"      }{",
        r"        If $U_i < p_{\mathrm{probe}}$, probe ($A_i \leftarrow 0$, push true $y_{\mathrm{obs},i}$, $\omega_i \leftarrow 5$); else meter ($A_i \leftarrow 1$, censored)\;",
        r"      }",
        r"    }\Else{",
        r"      Actuate metering $A_i \leftarrow 1$ at $t_{\mathrm{act},i}$ under 10-s-lagged guard $h_d = \mathrm{clip}((0.65 - \rho_{\mathrm{up}}^{\mathrm{lag}})/0.40, 0, 1)$ and 15-s recovery detector (or $t_i + 660\,\mathrm{s}$ cap + hold); push $(1, \mathbf{1}[1 \notin \hat{\mathcal{C}}_i], 1, T_{\mathrm{avail},i})$ iff $\mathsf{pol} = \mathsf{S}$ and $y_{\mathrm{pre\text{-}act},i} = 1$, else censored\;",
        r"    }",
        r"  }",
        r"}",
        r"\tcc{Step 3: Single-Target Counterfactual Evaluation (Fixed $\pi_0$ and True Online $\pi_{>i}^{\mathrm{online}}$)}",
        r"\For{every disruption slot $i$ in shift $s$ (evaluated uniformly on alerted and non-alerted slots, distinct from external $Y_i(\bar{0})$)}{",
        r"  When $y_{\mathrm{pre\text{-}act},i} = 1$ (label fixed to 1 before enablement) or the realized trajectory already supplies the required suffix ($A_i = 0$ with matching future actions), reuse the exact label directly without redundant simulation\;",
        r"  Otherwise, replay shift $s$ from $(s, t=0)$ with identical seed, demand, shift-start $(\alpha_0, \alpha_1, \mathcal{Q}_{\mathrm{fb}})$ and prefix $A_{<i}$, intervene $\mathrm{do}(A_i = 0)$, and advance to the first 1-s hit or $\tau_{\mathrm{hor},i}$ (stopping once a monotone 1-s hit occurs): (i)~\emph{fixed-holdout} $Y_i(\mathcal{H}_i, 0; \pi_0)$ replays fixed action vectors with $A_{>i} \leftarrow 0$; (ii)~\emph{true online continuation} $Y_i(\mathcal{H}_i, 0; \pi_{>i}^{\mathrm{online}})$ verifies five-decimal logged-score parity ($|\hat{p}_i^{\mathrm{replay}} - \hat{p}_i| \le 10^{-9}$ after rounding to 5 decimals) and re-executes live features, scoring, quantiles, queue pops and gating on later slots $j > i$ prior to termination (audited vs fixed-future replay in Table S9a, recording all later-slot action shifts observed before label resolution)\;",
        r"}",
        r"\end{algorithm}",
        r"\endgroup",
    ])
