#!/usr/bin/env python3
"""Compile v23.0 Nature Cities manuscript (6 figs + 1 table) and SI PDFs cleanly via XeLaTeX.

Enhancements in v23:
  - Compiles manuscript_v23_nature_cities and supplementary_information_v23 strictly against
    figures_v23/ (hard-asserts zero figures_v17..v22 path leakage).
  - Syncs Algorithm S1 & S2 (`algorithm2e`) with pre-actuation observability, earliest enablement
    vs first physical phase divergence, and history-preserving prefix scope strictly for pi_0/pi_>i.
  - Verifies Fig. S1 vector embedding, zero literal \\textbackslash, zero placeholder tokens,
    zero right-margin overflows, and zero sparse interior pages.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PAPER_DIR = ROOT / "paper"
PREVIEW_DIR = PAPER_DIR / "pdf_preview_v23"

sys.path.insert(0, str(ROOT / "scripts/paper_v9"))
import build_nature_v9_pdfs as v9pdf  # noqa: E402


def _extract_si_fig_blocks(md_text: str) -> tuple[str, dict[str, tuple[str, str]]]:
    blocks: dict[str, tuple[str, str]] = {}
    pat = re.compile(
        r"!\[(FigS[^\]]+)\]\((figures_v23/[^\)]+\.pdf)\)\s*\n(\*\*Supplementary Fig(?:ure|\.)[^\n]+)"
    )

    def _repl(m: re.Match) -> str:
        tok = f"SIFIGTOKEN{len(blocks)}END"
        blocks[tok] = (m.group(2).strip(), m.group(3).strip())
        return f"\n{tok}\n"

    return pat.sub(_repl, md_text), blocks


def _si_algo_latex_map() -> dict[str, str]:
    algo_s1 = "\n".join([
        r"\begin{algorithm}[H]",
        r"\caption{Downstream-anchored critical-approach queue-extension operator (1-s primary vs 5-s sensitivity), strict through-lane check and internal-link sensitivity}",
        r"\KwIn{Ordered critical-approach external edges $\mathcal{E}_{\mathrm{crit}} = (e_1, \dots, e_M)$ (upstream $\to$ downstream; offsets $\mathrm{off}(e)$; total length $L_{\mathrm{ext}} = \sum_{e \in \mathcal{E}_{\mathrm{crit}}} \ell(e)$; blocked edge $e_{\mathrm{blk}} \notin \mathcal{E}_{\mathrm{crit}}$); thresholds $v_{\mathrm{thr}} = 1.5\,\mathrm{m\,s^{-1}}$, $\delta_{\mathrm{end}} = 25.0\,\mathrm{m}$, $\delta_{\mathrm{gap}} = 15.0\,\mathrm{m}$; onset $t_0$, horizon $T_{\mathrm{end}}$, post-issue window $\mathcal{T}_{\mathrm{post}} = (t_0 + 60,\, \min(T_{\mathrm{end}} - 1,\, t_0 + 1200)] \cap \mathbb{Z}$ ($19\,\mathrm{min}$, ending $20\,\mathrm{min}$ after onset; earliest actuation $t_{\mathrm{act}} = t_0 + 70\,\mathrm{s}$ leaves a $10\text{-s}$ pre-actuation gap $(t_0+60, t_0+70]$ logged separately and never attributed as prevented by current-slot control), pre-issue window $\mathcal{T}_{\mathrm{pre}} = [t_0, t_0 + 60] \cap \mathbb{Z}$; legal connection graph $\mathcal{G}_{\mathrm{conn}}$ and internal lane set $\mathcal{E}_{\mathrm{int}}$ of length $L_{\mathrm{int}}$ (SLC $+49.99$, Barcelona $+3.00$, Paris $+6.32\,\mathrm{m}$)}",
        r"\KwOut{\textbf{Primary 1-s pooled label} $y_{\mathrm{chain},25}$, \textbf{separate 5-s sustained sensitivity} $y_{\mathrm{chain,5s}}$, pre-actuation flag $y_{\mathrm{pre\text{-}act}}$, pre-issue flag $y_{\mathrm{pre}}$, strict through-lane labels $(y_{\mathrm{thr,ext}}, y_{\mathrm{thr,ext,5s}})$, and internal-link labels $(y_{\mathrm{int,pool}}, y_{\mathrm{int,pool,5s}}, y_{\mathrm{int,thr}}, y_{\mathrm{int,thr,5s}})$}",
        r"\tcc{Stage 1: Single-Seed Queue-Extension Sub-Operator $\mathrm{ChainHit}(\mathcal{V}_t, L_{\mathrm{tot}})$}",
        r"For each slow vehicle $v \in \mathcal{V}_t$ ($v(t) \le v_{\mathrm{thr}}$), set $d_f(v) \leftarrow \max\!\big(0,\, L_{\mathrm{tot}} - [\mathrm{off}(e_v) + x_v(t)]\big)$ and unclamped rear-bumper distance $d_r(v) \leftarrow d_f(v) + \ell_v$\;",
        r"Sort $\mathcal{V}_t$ in ascending order of $d_f(v)$ as $(v_0, v_1, \dots, v_{m-1})$\;",
        r"\If{$m = 0$ \textbf{or} $d_f(v_0) > \delta_{\mathrm{end}}$}{",
        r"  \KwReturn $0$ \emph{(no downstream seed within $25.0\,\mathrm{m}$ of stop line)}\;",
        r"}",
        r"Seed chain exclusively from the single downstream-most slow vehicle: $\mathcal{Q} \leftarrow \{v_0\}$ and $d_{\mathrm{tail}} \leftarrow d_r(v_0)$\;",
        r"\For{$k \leftarrow 1$ \KwTo $m - 1$}{",
        r"  \eIf{$d_f(v_k) - d_{\mathrm{tail}} \le \delta_{\mathrm{gap}}$}{",
        r"    $\mathcal{Q} \leftarrow \mathcal{Q} \cup \{v_k\}$;\quad $d_{\mathrm{tail}} \leftarrow \max\!\big(d_{\mathrm{tail}},\, d_r(v_k)\big)$\;",
        r"  }{",
        r"    \KwBreak \emph{(e.g., $[1, 6]\,\mathrm{m}$ and $[24, 29]\,\mathrm{m}$ leave an $18\,\mathrm{m} > 15\,\mathrm{m}$ gap cutting the chain)}\;",
        r"  }",
        r"}",
        r"\KwReturn $\mathbf{1}\!\left[d_{\mathrm{tail}} \ge L_{\mathrm{tot}} - \delta_{\mathrm{end}}\right]$ \emph{(rear bumper reaches $\le 25.0\,\mathrm{m}$ of upstream entry)}\;",
        r"\tcc{Stage 2: Primary 1-s Pooled Label vs 5-s Sustained Sensitivity}",
        r"\For{each integer second $t \in \mathcal{T}_{\mathrm{pre}} \cup \mathcal{T}_{\mathrm{post}}$}{",
        r"  Collect slow vehicles $\mathcal{V}_t^{\mathrm{ext}}$ on $\mathcal{E}_{\mathrm{crit}}$ ($e_{\mathrm{blk}}$ excluded; simultaneous slow traffic on $e_{\mathrm{blk}}$ logged separately) and set $h_t^{\mathrm{pool}} \leftarrow \mathrm{ChainHit}(\mathcal{V}_t^{\mathrm{ext}},\, L_{\mathrm{ext}})$\;",
        r"}",
        r"Set \textbf{primary 1-s label} $y_{\mathrm{chain},25} \leftarrow \mathbf{1}\!\left[\max_{t \in \mathcal{T}_{\mathrm{post}}} h_t^{\mathrm{pool}} = 1\right]$, pre-actuation flag $y_{\mathrm{pre\text{-}act}} \leftarrow \mathbf{1}\!\left[\max_{t \in (t_0+60, t_0+70]} h_t^{\mathrm{pool}} = 1\right]$, $y_{\mathrm{pre}} \leftarrow \mathbf{1}\!\left[\max_{t \in \mathcal{T}_{\mathrm{pre}}} h_t^{\mathrm{pool}} = 1\right]$, and \textbf{separate 5-s sensitivity} $y_{\mathrm{chain,5s}} \leftarrow \mathbf{1}\!\left[\exists\, t : \{t, \dots, t+4\} \subseteq \mathcal{T}_{\mathrm{post}} \land \prod_{r=0}^{4} h_{t+r}^{\mathrm{pool}} = 1\right]$\;",
        r"\tcc{Stage 3: Strict Legal Through-Lane and Junction Internal-Link Sensitivities}",
        r"Build end-to-end legal through-track set $\mathcal{P}_{\mathrm{thr}}$ strictly via explicit road-network connections in $\mathcal{G}_{\mathrm{conn}}$ across consecutive edges of $\mathcal{E}_{\mathrm{crit}}$ (no lane-index stitching; dead-end drop lanes such as Paris's curb drop lane are excluded from $\mathcal{P}_{\mathrm{thr}}$ and cannot trigger a hit)\;",
        r"Form physical corridor $\mathcal{E}_{\mathrm{phys}} \leftarrow \mathcal{E}_{\mathrm{crit}} \cup \mathcal{E}_{\mathrm{int}}$ of length $L_{\mathrm{phys}} \leftarrow L_{\mathrm{ext}} + L_{\mathrm{int}}$\;",
        r"\For{each integer second $t \in \mathcal{T}_{\mathrm{post}}$}{",
        r"  $h_t^{\mathrm{thr}} \leftarrow \max_{\pi \in \mathcal{P}_{\mathrm{thr}}} \mathrm{ChainHit}(\mathcal{V}_{t,\pi}^{\mathrm{ext}},\, L_{\mathrm{ext}})$\;",
        r"  $h_t^{\mathrm{int,pool}} \leftarrow \mathrm{ChainHit}(\mathcal{V}_t^{\mathrm{phys}},\, L_{\mathrm{phys}})$;\quad $h_t^{\mathrm{int,thr}} \leftarrow \max_{\pi \in \mathcal{P}_{\mathrm{thr}}} \mathrm{ChainHit}(\mathcal{V}_{t,\pi}^{\mathrm{phys}},\, L_{\mathrm{phys}})$\;",
        r"}",
        r"Aggregate $1\text{-s}$ indicators $\mathbf{1}\!\left[\max_{t \in \mathcal{T}_{\mathrm{post}}} h_t = 1\right]$ and $5\text{-s}$ sustained indicators $\mathbf{1}\!\left[\exists\, t : \{t, \dots, t+4\} \subseteq \mathcal{T}_{\mathrm{post}} \land \prod_{r=0}^{4} h_{t+r} = 1\right]$ (all 5 consecutive seconds inside $\mathcal{T}_{\mathrm{post}}$ with $\ge 1$ legal track hit per second, without requiring identical tracks or vehicles) across $h^{\mathrm{thr}}$, $h^{\mathrm{int,pool}}$, and $h^{\mathrm{int,thr}}$\;",
        r"\end{algorithm}",
    ])

    algo_s2 = "\n".join([
        r"\begin{algorithm}[H]",
        r"\caption{Standard augmented versus capped Mondrian ACI across four-shift histories and exact common-prefix counterfactual replay}",
        r"\KwIn{Target miscoverage $\alpha = 0.10$, step size $\gamma = 0.04$, clip bounds $[\alpha_{\min}, \alpha_{\max}] = [0.001, 0.999]$, probe probability $q = 0.20$, quantile mode $\mathsf{mode} \in \{\mathrm{augmented}, \mathrm{capped}\}$; sorted class-conditional calibration pools $\mathbf{s}^{(y)} = (s^{(y)}_{(1)} \le \dots \le s^{(y)}_{(n_y)})$ for $y \in \{0, 1\}$; $4$-shift history $s \in \{1, 2, 3, 4\}$ (shift horizon $H = 5{,}400\,\mathrm{s}$; cumulative clock $T_{\mathrm{abs}} = (s-1)H + t$) with 4 non-overlapping disruptions per shift (nominal onsets $t_i = 600 + 900k \pm 30\,\mathrm{s}$, $k \in \{0,1,2,3\}$, so every label matures within shift $s$ by $\le 4{,}530\,\mathrm{s} < H$, issue times $t_{\mathrm{issue},i} = t_i + 60\,\mathrm{s}$, actuation times $t_{\mathrm{act},i} = t_i + 70\,\mathrm{s}$, label cutoffs $\tau_{\mathrm{hor},i} = \min(H-1, t_i+1200\,\mathrm{s})$, scores $\hat{p}_i$, pre-assigned probe uniforms $U_i \sim \mathrm{Uniform}(0, 1)$)}",
        r"\KwOut{Online action sequence $(A_1, \dots, A_{16})$ and single-target counterfactual labels $Y_i(\mathcal{H}_i, 0; \pi_0)$ and $Y_i(\mathcal{H}_i, 0; \pi_{>i})$ for every slot $i$}",
        r"\tcc{Stage 1: Class-Conditional Split-Conformal Quantile Operator $Q(\mathbf{s}^{(y)}, \alpha_y; \mathsf{mode})$}",
        r"\If{$n_y = 0$ \textbf{or} $\alpha_y \le 0$}{",
        r"  \KwReturn $1$\;",
        r"}",
        r"Set $1$-indexed split-conformal rank $k \leftarrow \lceil (n_y + 1)(1 - \alpha_y) \rceil$\;",
        r"\eIf{$\mathsf{mode} = \mathrm{augmented}$}{",
        r"  \KwReturn $1$ if $k > n_y$, else $s^{(y)}_{(\max(1, k))}$\;",
        r"}{",
        r"  \KwReturn $s^{(y)}_{(\min(\max(1, k),\, n_y))}$ \emph{(capped mode)}\;",
        r"}",
        r"\tcc{Stage 2: Cross-Shift Delayed Feedback and Singleton-Alert Holdout Probing (1 History = 4 Shifts)}",
        r"Initialize feedback queue $\mathcal{Q}_{\mathrm{fb}} \leftarrow \emptyset$ and class levels $(\alpha_0, \alpha_1) \leftarrow (\alpha, \alpha)$ \emph{once at history start ($s = 1, t = 0$)}\;",
        r"\For{each shift $s \in \{1, 2, 3, 4\}$ (reinitializing traffic; carrying $(\alpha_0, \alpha_1, \mathcal{Q}_{\mathrm{fb}})$)}{",
        r"  \For{each disruption slot $i$ at cumulative time $T_{\mathrm{issue},i} = (s - 1)H + t_{\mathrm{issue},i}$}{",
        r"    \For{each matured record $(y, \mathrm{err}, w, T_{\mathrm{avail}}) \in \mathcal{Q}_{\mathrm{fb}}$ with $T_{\mathrm{avail}} \le T_{\mathrm{issue},i}$}{",
        r"      Pop record from $\mathcal{Q}_{\mathrm{fb}}$ and update $\alpha_y \leftarrow \mathrm{clip}\!\big(\alpha_y + \gamma\, w\, (\alpha - \mathrm{err}),\, \alpha_{\min},\, \alpha_{\max}\big)$\;",
        r"    }",
        r"    Form $\hat{C}_i \leftarrow \{0 : \hat{p}_i \le Q(\mathbf{s}^{(0)}, \alpha_0)\} \cup \{1 : 1 - \hat{p}_i \le Q(\mathbf{s}^{(1)}, \alpha_1)\}$ and alert $I_{\mathrm{alert},i} \leftarrow \mathbf{1}[\hat{C}_i = \{1\}]$ \emph{(never actuate on $\emptyset$)}\;",
        r"    \uIf{$I_{\mathrm{alert},i} = 1$ \textbf{and} probing enabled \textbf{and} $U_i < q$}{",
        r"      Withhold metering $A_i \leftarrow 0$ \emph{(holdout probe)} and set Horvitz--Thompson weight $w_i \leftarrow 1 / q$\;",
        r"    }\uElseIf{$I_{\mathrm{alert},i} = 1$}{",
        r"      Actuate metering $A_i \leftarrow 1$ at $t_{\mathrm{act},i} = t_i + 70\,\mathrm{s}$ (outcome censored; no feedback push): every $1\,\mathrm{s}$ during active or hold phases, set $h_d \leftarrow \mathrm{clip}\!\big((0.65 - \rho_{\mathrm{up}})/0.40,\, 0,\, 1\big)$ (multiplied by $0.35$ during hold when $\rho_{\mathrm{crit}} < 0.22$); if $h_d > 0.02$, cut upstream hops $1,2$ ($w_h \in \{1.0, 0.72\}$) toward $\max(g_{\min}, \mathrm{round}(0.20\,G_{\mathrm{tot}}))$ and local signal ($0.75\,h_d$ when active or $\rho_{\mathrm{crit}} > 0.35$) toward $\max(g_{\min}, \mathrm{round}(0.45\,G_{\mathrm{tot}}))$ (directional on SLC, symmetric on BCN/Paris). Exit active phase when $t \ge t_{\mathrm{act},i} + 30\,\mathrm{s}$ and $20\text{-s}$ trailing means of $10\text{-s}$ lagged speed ($\ge 0.50\,v_{\mathrm{ff}}$) and storage ratio ($\rho \le 0.25$) plus instantaneous lagged halted count ($\le 2$) hold for $15$ consecutive seconds, OR at safety cap $t_i + 660\,\mathrm{s}$ from onset; enter post-recovery hold ($60\,\mathrm{s}$ SLC, $28\,\mathrm{s}$ BCN, $24\,\mathrm{s}$ Paris) before nominal timing\;",
        r"    }\Else{",
        r"      Set $A_i \leftarrow 0$ and weight $w_i \leftarrow 1$\;",
        r"    }",
        r"    \If{$A_i = 0$}{",
        r"      Read simulator-confirmed vehicle-level queue label $y_{\mathrm{obs},i}$ (Alg. S1) at $T_{\mathrm{avail},i} = (s-1)H + \min(t_{\mathrm{hit},i},\, \tau_{\mathrm{hor},i})$ and push $\big(y_{\mathrm{obs},i},\, \mathbf{1}[y_{\mathrm{obs},i} \notin \hat{C}_i],\, w_i,\, T_{\mathrm{avail},i}\big)$ into $\mathcal{Q}_{\mathrm{fb}}$\;",
        r"    }",
        r"  }",
        r"}",
        r"\tcc{Stage 3: Exact Single-Target All-Event Counterfactual Replay (Verified on 9 Controls, Table S13)}",
        r"\For{every disruption slot $i$ in shift $s$ (both alerted and non-alerted; zero hybrid mixing)}{",
        r"  Replay shift $s$ from $t = 0$ with identical random seed, demand file, shift-start $(\alpha_0, \alpha_1, \mathcal{Q}_{\mathrm{fb}})$, and realized prefix actions $A_{<i}$ \emph{(identical prefix strictly for history-preserving worlds $\pi_0$ and $\pi_{>i}$; external baseline $Y_i(\bar{0})$ holds metering off from $t = 0$ and can differ on prior slots)}\;",
        r"  Force $A_i \leftarrow 0$ at slot $i$ and evaluate through $\tau_{\mathrm{hor},i} = \min(H-1, t_i+1200\,\mathrm{s})$: (i) \emph{fixed-holdout} $Y_i(\mathcal{H}_i, 0; \pi_0)$ with $A_{>i} \leftarrow 0$ (reusing the parent label whenever realized parent actions equal $0$ for slot $i$ and all $j > i$ with $t_{\mathrm{act},j} \le \tau_{\mathrm{hor},i}$); (ii) \emph{live-continuation} $Y_i(\mathcal{H}_i, 0; \pi_{>i})$ where slots $j > i$ evolve freely under the live arm policy---under forced holdout of an alerted target slot $i$, probing arms push its matured error with $w_i = 1/q$ whereas the censored arm skips ($w_i = 0$); reuse the parent label whenever the parent already had $A_i = 0$ (note: any monotone $1\text{-s}$ hit in $(t_i+60, t_i+70]$ before enablement fixes $Y_i = 1$ on both history-preserving worlds)\;",
        r"}",
        r"\end{algorithm}",
    ])
    return {"S1": algo_s1, "S2": algo_s2}


def _extract_si_algo_blocks(md_text: str) -> tuple[str, dict[str, str]]:
    algo_map = _si_algo_latex_map()
    blocks: dict[str, str] = {}
    pat = re.compile(r"<!-- ALGO_BLOCK:(S\d+) -->.*?<!-- /ALGO_BLOCK:\1 -->", flags=re.S)

    def _repl(m: re.Match) -> str:
        aid = m.group(1)
        assert aid in algo_map, f"Unknown algorithm block ID: {aid}"
        tok = f"ALGOBLOCKTOKEN{aid}END"
        blocks[tok] = algo_map[aid]
        return f"\n{tok}\n"

    return pat.sub(_repl, md_text), blocks


def check_pdf_sparse_pages(pdf_path: pathlib.Path, min_chars: int = 350) -> list[tuple[int, int]]:
    import fitz
    doc = fitz.open(str(pdf_path))
    sparse: list[tuple[int, int]] = []
    for pi in range(len(doc) - 1):
        txt = re.sub(r"\s+", " ", doc[pi].get_text("text")).strip()
        has_draw = len(doc[pi].get_images()) > 0 or len(doc[pi].get_drawings()) > 40
        if len(txt) < min_chars and not has_draw:
            sparse.append((pi + 1, len(txt)))
    return sparse


def compile_v21(
    md_path: pathlib.Path,
    tex_path: pathlib.Path,
    is_main: bool,
    render_previews: bool,
) -> tuple[int, int]:
    v9pdf.FIGURE_REL_PATHS = {i: f"figures_v23/Fig{i}.pdf" for i in range(1, 7)}
    md_text = md_path.read_text(encoding="utf-8")
    assert "[@" not in md_text, f"Unresolved [@key] citation token in {md_path.name}!"

    si_blocks: dict[str, tuple[str, str]] = {}
    algo_blocks: dict[str, str] = {}
    if not is_main:
        md_text, si_blocks = _extract_si_fig_blocks(md_text)
        assert len(si_blocks) >= 1, f"SI figure extraction found 0 figures in {md_path.name}!"
        md_text, algo_blocks = _extract_si_algo_blocks(md_text)
        assert len(algo_blocks) == 2, f"Expected 2 SI algorithm blocks, found {len(algo_blocks)}!"

    title, abstract_tex, body_tex = v9pdf.convert_markdown_body(md_text, is_main)

    if is_main:
        body_tex = re.sub(
            r"\\clearpage\s*\n\s*(\\section\*\{Methods\})",
            r"\n\\vspace{6pt}\n\\hrule height 0.4pt\n\\vspace{4pt}\n\1",
            body_tex,
        )
        body_tex = body_tex.replace(r"\begin{figure}[H]", r"\begin{figure}[htbp]")
        body_tex = re.sub(r"(\\textbf\{Table [12]\s*\|)", r"\\myneedspace{20\\baselineskip}\n\1", body_tex)
        # Keep the final reference line from spilling onto a 1-line orphan page
        body_tex = body_tex.replace(
            r"\section*{References}",
            r"\section*{References}\vspace{-2pt}\setlength{\parskip}{1.5pt}",
            1,
        )
    else:
        body_tex = re.sub(
            r"(\\(?:sub)?subsection\*\{Table S\d+)",
            r"\\myneedspace{22\\baselineskip}\n\1",
            body_tex,
        )
        # Prevent orphaned bold heading below Algorithm S2
        body_tex = re.sub(
            r"(\\textbf\{Physical blockage, recovery detection)",
            r"\\clearpage\n\1",
            body_tex,
            count=1,
        )
        # Glue Table S7b, S13, S14 cleanly to their tabular bodies; keep Note 4 compact without 2-line orphan before Note 5
        body_tex = re.sub(
            r"(\\section\*\{Supplementary Note 5:)",
            r"\\myneedspace{22\\baselineskip}\n\1",
            body_tex,
            count=1,
        )
        # Slightly tighten Table S6 spacing so all of Note 4 fits cleanly on one page with zero orphan lines
        body_tex = re.sub(
            r"(\\(?:sub)?subsection\*\{Table S6\b.*?\\begin\{table\}\[H\])",
            r"\1\\vspace{-6pt}",
            body_tex,
            count=1,
            flags=re.S,
        )
        for tbl_id in ("4b", "7b", "13", "14"):
            body_tex = re.sub(
                r"\\myneedspace\{22\\baselineskip\}\s*\n(\\(?:sub)?subsection\*\{Table S" + tbl_id + r"\b)",
                r"\\clearpage\n\1",
                body_tex,
            )
        # Keep 40-row Table S5 + caption together on one readable single-line-per-row page
        for compact_tbl, astr, fsz, ld in (("S5", "0.80", "5.9", "6.9"),):
            m_ct = re.search(
                r"(?:\\myneedspace\{22\\baselineskip\}\s*\n)?(\\(?:sub)?subsection\*\{Table " + compact_tbl + r"\b.*?\\end\{table\})",
                body_tex,
                flags=re.S,
            )
            if m_ct:
                blk = re.sub(
                    r"\\renewcommand\{\\arraystretch\}\{[0-9.]+\}",
                    r"\\renewcommand{\\arraystretch}{" + astr + "}",
                    m_ct.group(1),
                )
                blk = blk.replace(r"\scriptsize", r"\fontsize{" + fsz + "}{" + ld + r"}\selectfont", 1)
                blk = re.sub(r"\\setlength\{\\tabcolsep\}\{[0-9.]+pt\}", r"\\setlength{\\tabcolsep}{2.2pt}", blk)
                blk = blk.replace(r"\begin{table}[H]", r"\begin{table}[H]\vspace{-4pt}", 1)
                blk = re.sub(
                    r"\\begin\{tabularx\}\{\\textwidth\}\{[^\n]+\}",
                    r"\\begin{tabularx}{\\textwidth}{@{}l l l r r l l l >{\\raggedright\\arraybackslash}X@{}}",
                    blk,
                    count=1,
                )
                body_tex = body_tex[:m_ct.start()] + "\\clearpage\n" + blk + body_tex[m_ct.end():]

        body_tex = re.sub(
            r"(?m)^(\\textbf\{Table S17a-2\s*[\|—:])",
            r"\\clearpage\n\1",
            body_tex,
        )
        body_tex = re.sub(
            r"(?m)^(\\textbf\{Table S\d+[a-z]?(?:-\d+)?\s*[\|—:])",
            r"\\myneedspace{16\\baselineskip}\n\1",
            body_tex,
        )

    for tok, algo_tex in algo_blocks.items():
        assert tok in body_tex, f"Missing SI algorithm placeholder {tok} after conversion!"
        body_tex = body_tex.replace(tok, algo_tex)

    for tok, (rel_pdf, cap_md) in si_blocks.items():
        cap_tex = v9pdf.md_inline_to_tex(cap_md)
        fig_tex = "\n".join([
            r"\begin{figure}[htbp]",
            r"\centering",
            r"\includegraphics[width=\textwidth]{" + rel_pdf + "}",
            r"\vspace{-4pt}",
            r"\caption*{\footnotesize " + cap_tex + "}",
            r"\end{figure}",
        ])
        assert tok in body_tex, f"Missing SI figure placeholder {tok} after conversion!"
        body_tex = body_tex.replace(tok, fig_tex)

    tex_src = v9pdf.build_tex_document(title, abstract_tex, body_tex, is_main)
    algo_preamble = ""
    if not is_main:
        algo_preamble = (
            r"\usepackage[ruled,lined,linesnumbered]{algorithm2e}" "\n"
            r"\renewcommand{\thealgocf}{S\arabic{algocf}}" "\n"
            r"\SetKwComment{tcc}{// }{}" "\n"
            r"\SetCommentSty{ttfamily}" "\n"
            r"\SetKwInput{KwIn}{Input}" "\n"
            r"\SetKwInput{KwOut}{Output}" "\n"
            r"\SetKw{KwBreak}{break}" "\n"
            r"\SetKw{KwReturn}{return}" "\n"
            r"\SetAlgoNlRelativeSize{-1}" "\n"
            r"\SetNlSty{textbf}{}{}" "\n"
            r"\SetAlgoCaptionSeparator{:}" "\n"
            r"\SetAlCapNameFnt{\normalsize\bfseries}" "\n"
            r"\SetAlCapFnt{\normalsize\bfseries}" "\n"
            r"\SetAlFnt{\small}" "\n"
            r"\SetInd{0.45em}{0.85em}" "\n"
            r"\setlength{\algomargin}{1.5em}" "\n"
            r"\setlength{\interspacetitleruled}{4pt}" "\n"
            r"\setlength{\interspacealgoruled}{5pt}" "\n"
        )
    need_macro = (
        algo_preamble
        + r"\makeatletter" "\n"
        + r"\newcommand{\myneedspace}[1]{\par\penalty-100\begingroup\setlength{\dimen@}{#1}"
        + r"\dimen@ii\pagegoal\advance\dimen@ii-\pagetotal"
        + r"\ifdim\dimen@ii<\dimen@\ifdim\dimen@ii>0pt\vfil\break\fi\fi\endgroup}" "\n"
        + r"\makeatother" "\n"
        + r"\begin{document}"
    )
    tex_src = tex_src.replace(r"\begin{document}", need_macro, 1)
    assert r"\textbackslash" not in tex_src, f"Literal \\textbackslash detected in {tex_path.name}!"
    for stale_ver in ("v17", "v18", "v19", "v20", "v21", "v22"):
        assert f"figures_{stale_ver}" not in tex_src, f"Stale figures_{stale_ver} path detected in {tex_path.name}!"
    assert "SIFIG:" not in tex_src and "SIFIGTOKEN" not in tex_src, f"Unreplaced SI figure token in {tex_path.name}!"
    assert "ALGO_BLOCK" not in tex_src and "ALGOBLOCKTOKEN" not in tex_src, f"Unreplaced SI algorithm token in {tex_path.name}!"
    tex_path.write_text(tex_src, encoding="utf-8")

    for p in range(2):
        res = subprocess.run(
            ["xelatex", "-interaction=nonstopmode", "-halt-on-error", tex_path.name],
            cwd=str(PAPER_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if res.returncode != 0:
            print(f"XELATEX ERROR on {tex_path.name} pass {p + 1}:\n{res.stdout[-1500:]}\n{res.stderr[-800:]}")
            raise SystemExit(1)

    for ext in (".aux", ".log", ".out"):
        aux = tex_path.with_suffix(ext)
        if aux.exists():
            aux.unlink()

    pdf_path = tex_path.with_suffix(".pdf")
    import fitz
    doc = fitz.open(str(pdf_path))
    n_pages = len(doc)
    ovs = v9pdf.check_pdf_right_margin_overflow(pdf_path)
    sparse = check_pdf_sparse_pages(pdf_path)
    if not is_main:
        full_si_txt = "\n".join(pg.get_text("text") for pg in doc)
        assert "SIFIG:" not in full_si_txt and "SIFIGTOKEN" not in full_si_txt, "Placeholder leaked into SI PDF!"
        assert "ALGO_BLOCK" not in full_si_txt and "ALGOBLOCKTOKEN" not in full_si_txt, "Algorithm placeholder leaked into SI PDF!"
        s1_pages = [
            (pi + 1, len(doc[pi].get_drawings()), len(doc[pi].get_images()))
            for pi in range(n_pages)
            if "Supplementary Fig. S1 |" in doc[pi].get_text("text")
        ]
        assert s1_pages and (s1_pages[0][1] > 200 or s1_pages[0][2] > 0), f"Fig. S1 graphical object missing! {s1_pages}"
        s1_txt = doc[s1_pages[0][0] - 1].get_text("text")
        assert "Salt Lake City" in s1_txt and "Barcelona" in s1_txt, "Fig. S1 map labels missing on Fig. S1 page!"
        print(f"  Verified Fig. S1 embedded on SI page {s1_pages[0][0]} (drawings={s1_pages[0][1]}, images={s1_pages[0][2]})")
    print(
        f"COMPILED_OK {pdf_path.name} ({n_pages} pp, {pdf_path.stat().st_size:,} B) | "
        f"right_overflows={len(ovs)} | sparse_interior={sparse}"
    )
    if ovs:
        for ov in ovs[:6]:
            print("  OVERFLOW:", ov)
    if render_previews:
        PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
        prefix = "ms" if is_main else "si"
        for i, pg in enumerate(doc):
            pix = pg.get_pixmap(dpi=150)
            pix.save(str(PREVIEW_DIR / f"{prefix}_p{i + 1:02d}.png"))
        print(f"  Rendered {n_pages} preview pages to {PREVIEW_DIR.name}/{prefix}_p*.png")
    return n_pages, len(ovs)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--render-previews", action="store_true")
    args = ap.parse_args()
    _, ov1 = compile_v21(
        PAPER_DIR / "manuscript_v23_nature_cities.md",
        PAPER_DIR / "manuscript_v23_nature_cities.tex",
        True,
        args.render_previews,
    )
    _, ov2 = compile_v21(
        PAPER_DIR / "supplementary_information_v23.md",
        PAPER_DIR / "supplementary_information_v23.tex",
        False,
        args.render_previews,
    )
    return 0 if (ov1 == 0 and ov2 == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
