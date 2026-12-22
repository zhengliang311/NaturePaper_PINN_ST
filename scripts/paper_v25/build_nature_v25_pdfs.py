#!/usr/bin/env python3
"""Compile v25.0 Nature Cities manuscript (6 figs + 1 table) and SI PDFs cleanly via XeLaTeX.

Enhancements in v25:
  - Compiles manuscript_v25_nature_cities and supplementary_information_v25 strictly against
    figures_v25/ (hard-asserts zero figures_v17..v24 path leakage).
  - Syncs Algorithm S1 and Algorithm S2 1-to-1 with V25-1 & V25-2 production workers:
      * Includes intermediate cancel-only arm `Cancel-Only-IPW20` (B) preserving P's w=5 / censored
        feedback rule while cancelling withholding on pre-70 s hits;
      * Includes pre-actuation-gated conditional probing `Cond-Gated-IPW20` (G) with unit-weight
        updates across all pre-70 s `{1}` hits (w=1) and IPW updates (w=1/q=5) only on unresolved
        probed alerts;
      * Includes realistic lagged/noisy sensor arm `Cond-Gated-SensorNoise-IPW20` (5-s lag,
        10% FN, 2% FP);
      * Replaces fixed-future continuation with TRUE live online policy continuation `pi_{>i}`
        re-running online prediction, quantiles, feedback heap and pre-actuation gating on all
        subsequent slots j > i inside horizon hor_i with <= 1e-9 fork parity verification!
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
PREVIEW_DIR = PAPER_DIR / "pdf_preview_v25"

sys.path.insert(0, str(ROOT / "scripts/paper_v9"))
import build_nature_v9_pdfs as v9pdf  # noqa: E402


def _extract_si_fig_blocks(md_text: str) -> tuple[str, dict[str, tuple[str, str]]]:
    blocks: dict[str, tuple[str, str]] = {}
    pat = re.compile(
        r"!\[(FigS[^\]]+)\]\((figures_v25/[^\)]+\.pdf)\)\s*\n(\*\*Supplementary Fig(?:ure|\.)[^\n]+)"
    )

    def _repl(m: re.Match) -> str:
        tok = f"SIFIGTOKEN{len(blocks)}END"
        blocks[tok] = (m.group(2).strip(), m.group(3).strip())
        return f"\n{tok}\n"

    return pat.sub(_repl, md_text), blocks


def _si_algo_latex_map() -> dict[str, str]:
    algo_s1 = "\n".join([
        r"\begin{algorithm}[H]",
        r"\caption{Downstream-anchored critical-approach queue-extension operator (1-s primary vs 5-s sensitivity/admission fallback), strict through-lane check and internal-link sensitivity}",
        r"\KwIn{Ordered critical-approach external edges $\mathcal{E}_{\mathrm{crit}} = (e_1, \dots, e_M)$ (upstream $\to$ downstream; offsets $\mathrm{off}(e)$; total length $L_{\mathrm{ext}} = \sum_{e \in \mathcal{E}_{\mathrm{crit}}} \ell(e)$; blocked edge $e_{\mathrm{blk}} \notin \mathcal{E}_{\mathrm{crit}}$); thresholds $v_{\mathrm{thr}} = 1.5\,\mathrm{m\,s^{-1}}$, $\delta_{\mathrm{end}} = 25.0\,\mathrm{m}$, $\delta_{\mathrm{gap}} = 15.0\,\mathrm{m}$; onset $t_0$, horizon $T_{\mathrm{end}}$, post-issue window $\mathcal{T}_{\mathrm{post}} = (t_0 + 60,\, \min(T_{\mathrm{end}} - 1,\, t_0 + 1200)] \cap \mathbb{Z}$ ($19\,\mathrm{min}$, ending $20\,\mathrm{min}$ after onset; earliest actuation $t_{\mathrm{act}} = t_0 + 70\,\mathrm{s}$ leaves a $10\text{-s}$ pre-actuation window $(t_0+60, t_0+70]$ logged separately and never attributed as prevented by current-slot control), pre-issue window $\mathcal{T}_{\mathrm{pre}} = [t_0, t_0 + 60] \cap \mathbb{Z}$; legal connection graph $\mathcal{G}_{\mathrm{conn}}$ and internal lane set $\mathcal{E}_{\mathrm{int}}$ of length $L_{\mathrm{int}}$ (SLC $+49.99$, Barcelona $+3.00$, Paris $+6.32\,\mathrm{m}$)}",
        r"\KwOut{\textbf{Primary 1-s pooled label} $y_{\mathrm{chain},25}$, \textbf{5-s sustained sensitivity and pre-specified admission fallback} $y_{\mathrm{chain,5s}}$, pre-actuation flag $y_{\mathrm{pre\text{-}act}}$, pre-issue flag $y_{\mathrm{pre}}$, strict through-lane labels $(y_{\mathrm{thr,ext}}, y_{\mathrm{thr,ext,5s}})$, and internal-link labels $(y_{\mathrm{int,pool}}, y_{\mathrm{int,pool,5s}}, y_{\mathrm{int,thr}}, y_{\mathrm{int,thr,5s}})$}",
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
        r"\tcc{Stage 2: Primary 1-s Pooled Label vs 5-s Sustained Sensitivity / Admission Fallback}",
        r"\For{each integer second $t \in \mathcal{T}_{\mathrm{pre}} \cup \mathcal{T}_{\mathrm{post}}$}{",
        r"  Collect slow vehicles $\mathcal{V}_t^{\mathrm{ext}}$ on $\mathcal{E}_{\mathrm{crit}}$ ($e_{\mathrm{blk}}$ excluded; simultaneous slow traffic on $e_{\mathrm{blk}}$ logged separately) and set $h_t^{\mathrm{pool}} \leftarrow \mathrm{ChainHit}(\mathcal{V}_t^{\mathrm{ext}},\, L_{\mathrm{ext}})$\;",
        r"}",
        r"Set \textbf{primary 1-s label} $y_{\mathrm{chain},25} \leftarrow \mathbf{1}\!\left[\max_{t \in \mathcal{T}_{\mathrm{post}}} h_t^{\mathrm{pool}} = 1\right]$, pre-actuation flag $y_{\mathrm{pre\text{-}act}} \leftarrow \mathbf{1}\!\left[\max_{t \in (t_0+60, t_0+70]} h_t^{\mathrm{pool}} = 1\right]$, $y_{\mathrm{pre}} \leftarrow \mathbf{1}\!\left[\max_{t \in \mathcal{T}_{\mathrm{pre}}} h_t^{\mathrm{pool}} = 1\right]$, and \textbf{5-s sustained sensitivity / admission fallback} $y_{\mathrm{chain,5s}} \leftarrow \mathbf{1}\!\left[\exists\, t : \{t, \dots, t+4\} \subseteq \mathcal{T}_{\mathrm{post}} \land \prod_{r=0}^{4} h_{t+r}^{\mathrm{pool}} = 1\right]$\;",
        r"\tcc{Stage 3: Strict Legal Through-Lane and Junction Internal-Link Sensitivities}",
        r"Build end-to-end legal through-track set $\mathcal{P}_{\mathrm{thr}}$ strictly via explicit road-network connections in $\mathcal{G}_{\mathrm{conn}}$ across consecutive edges of $\mathcal{E}_{\mathrm{crit}}$ (no lane-index stitching; dead-end drop lanes such as Paris's curb drop lane are excluded from $\mathcal{P}_{\mathrm{thr}}$ and cannot trigger a hit)\;",
        r"Form physical corridor $\mathcal{E}_{\mathrm{phys}} \leftarrow \mathcal{E}_{\mathrm{crit}} \cup \mathcal{E}_{\mathrm{int}}$ of length $L_{\mathrm{phys}} \leftarrow L_{\mathrm{ext}} + L_{\mathrm{int}}$\;",
        r"\For{each integer second $t \in \mathcal{T}_{\mathrm{post}}$}{",
        r"  $h_t^{\mathrm{thr}} \leftarrow \max_{\pi \in \mathcal{P}_{\mathrm{thr}}} \mathrm{ChainHit}(\mathcal{V}_{t,\pi}^{\mathrm{ext}},\, L_{\mathrm{ext}})$\;",
        r"  $h_t^{\mathrm{int,pool}} \leftarrow \mathrm{ChainHit}(\mathcal{V}_t^{\mathrm{phys}},\, L_{\mathrm{phys}})$;\quad $h_t^{\mathrm{int,thr}} \leftarrow \max_{\pi \in \mathcal{P}_{\mathrm{thr}}} \mathrm{ChainHit}(\mathcal{V}_{t,\pi}^{\mathrm{phys}},\, L_{\mathrm{phys}})$\;",
        r"}",
        r"Aggregate $1\text{-s}$ indicators $\mathbf{1}\!\left[\max_{t \in \mathcal{T}_{\mathrm{post}}} h_t = 1\right]$ and $5\text{-s}$ sustained indicators $\mathbf{1}\!\left[\exists\, t : \{t, \dots, t+4\} \subseteq \mathcal{T}_{\mathrm{post}} \land \prod_{r=0}^{4} h_{t+r} = 1\right]$ across $h^{\mathrm{thr}}$, $h^{\mathrm{int,pool}}$, and $h^{\mathrm{int,thr}}$\;",
        r"\end{algorithm}",
    ])

    algo_s2 = "\n".join([
        r"\begingroup\SetAlFnt{\footnotesize}\SetAlCapFnt{\small}\SetAlCapNameFnt{\small}",
        r"\begin{algorithm}[H]",
        r"\caption{Augmented vs capped Mondrian ACI, cancel-only and pre-actuation-gated probing, noisy-sensor stress test, and true online continuation replay}",
        r"\KwIn{Target $\alpha = 0.10$, step $\gamma = 0.04$, clip $[0.001, 0.999]$, probe rate $q = 0.20$, $\mathsf{mode} \in \{\mathrm{augmented}, \mathrm{capped}\}$, policy $\mathsf{pol} \in \{\mathrm{Censored}, \mathrm{Probe\text{-}20}, \mathrm{PreAct\text{-}Sense}, \mathrm{Cancel\text{-}Only}, \mathrm{PreAct\text{-}Gated}, \mathrm{Gated\text{-}Noisy}\}$; sorted pools $\mathbf{s}^{(y)}$ ($y \in \{0, 1\}$); 4-shift history $s \in \{1..4\}$ ($H = 5{,}400\,\mathrm{s}$; $T_{\mathrm{abs}} = (s-1)H + t$) with 4 non-overlapping disruptions/shift ($t_i = 600 + 900k \pm 30\,\mathrm{s}$, issue $t_i + 60\,\mathrm{s}$, enablement $t_i + 70\,\mathrm{s}$, cutoff $\tau_{\mathrm{hor},i} = \min(H-1, t_i+1200\,\mathrm{s})$, independent uniforms $U_i \sim \mathrm{Uniform}(0, 1)$)}",
        r"\KwOut{Action sequence $(A_1, \dots, A_{16})$, executed metering green-seconds, fixed-holdout $Y_i(\mathcal{H}_i, 0; \pi_0)$ and true online continuation $Y_i(\mathcal{H}_i, 0; \pi_{>i}^{\mathrm{online}})$}",
        r"\tcc{Stage 1: Class-Conditional Split-Conformal Quantile Operator $Q(\mathbf{s}^{(y)}, \alpha_y; \mathsf{mode})$}",
        r"\If{$n_y = 0$ \textbf{or} $\alpha_y \le 0$}{\KwReturn $1$\;}",
        r"Set $1$-indexed rank $k \leftarrow \lceil (n_y + 1)(1 - \alpha_y) \rceil$\;",
        r"\eIf{$\mathsf{mode} = \mathrm{augmented}$}{\KwReturn $1$ if $k > n_y$, else $s^{(y)}_{(\max(1, k))}$\;}{\KwReturn $s^{(y)}_{(\min(\max(1, k),\, n_y))}$ \emph{(capped mode)}\;}",
        r"\tcc{Stage 2: Cross-Shift Delayed Feedback, Cancel-Only, Pre-Actuation-Gated and Noisy-Sensor Probing}",
        r"Initialize $\mathcal{Q}_{\mathrm{fb}} \leftarrow \emptyset$ and $(\alpha_0, \alpha_1) \leftarrow (\alpha, \alpha)$ \emph{once at history start ($s = 1, t = 0$)}\;",
        r"\For{each shift $s \in \{1, 2, 3, 4\}$ (reinitializing traffic; carrying $(\alpha_0, \alpha_1, \mathcal{Q}_{\mathrm{fb}})$)}{",
        r"  \For{each disruption slot $i$ at $T_{\mathrm{issue},i} = (s - 1)H + t_i + 60\,\mathrm{s}$}{",
        r"    Pop all matured $(y, \mathrm{err}, w, T_{\mathrm{avail}}) \in \mathcal{Q}_{\mathrm{fb}}$ with $T_{\mathrm{avail}} \le T_{\mathrm{issue},i}$; update $\alpha_y \leftarrow \mathrm{clip}\!\big(\alpha_y + \gamma\, w\, (\alpha - \mathrm{err}),\, 0.001,\, 0.999\big)$\;",
        r"    Form $\hat{C}_i \leftarrow \{0 : \hat{p}_i \le Q(\mathbf{s}^{(0)}, \alpha_0)\} \cup \{1 : 1 - \hat{p}_i \le Q(\mathbf{s}^{(1)}, \alpha_1)\}$ and alert $I_{\mathrm{alert},i} \leftarrow \mathbf{1}[\hat{C}_i = \{1\}]$ \emph{(never actuate on $\emptyset$)}\;",
        r"    Monitor causal pre-actuation hit $y_{\mathrm{pre},i} \in \{0, 1\}$ over $(t_i + 60,\, t_i + 70]$ by $t_{\mathrm{act},i} = t_i + 70\,\mathrm{s}$ (under $\mathrm{Gated\text{-}Noisy}$, replace by $\tilde{y}_{\mathrm{pre},i}$: 5-s lag [$t_{\mathrm{hit}} \le t_i+65$], 10\% FN on detectable hits, 2\% FP on all non-detectable $\{1\}$ alerts—unresolved or post-65 s hits)\;",
        r"    \uIf{$I_{\mathrm{alert},i} = 0$}{",
        r"      Set $A_i \leftarrow 0$, observe $y_{\mathrm{obs},i}$ at maturation and push with unit weight $w_i \leftarrow 1$\;",
        r"    }\uElseIf{$\mathsf{pol} = \mathrm{Probe\text{-}20}$ \textbf{and} $U_i < q$}{",
        r"      Unconditional holdout probe: $A_i \leftarrow 0$, push $y_{\mathrm{obs},i}$ with $w_i \leftarrow 1/q$\;",
        r"    }\uElseIf{$\mathsf{pol} = \mathrm{Cancel\text{-}Only}$}{",
        r"      \eIf{$y_{\mathrm{pre},i} = 1$}{",
        r"        Cancel pending probe ($U_i < q$); meter $A_i \leftarrow 1$; preserve unconditional feedback: push $y_{\mathrm{obs},i} = 1$ with $w_i \leftarrow 1/q$ iff $U_i < q$, else censored (pure withholding cancellation)\;",
        r"      }{",
        r"        If $U_i < q$, probe ($A_i \leftarrow 0$, $w_i \leftarrow 1/q$); else meter ($A_i \leftarrow 1$, censored)\;",
        r"      }",
        r"    }\uElseIf{$\mathsf{pol} \in \{\mathrm{PreAct\text{-}Gated},\, \mathrm{Gated\text{-}Noisy}\}$}{",
        r"      Let $g_i \leftarrow y_{\mathrm{pre},i}$ (or $\tilde{y}_{\mathrm{pre},i}$ for noisy sensor)\;",
        r"      \eIf{$g_i = 1$}{",
        r"        Cancel pending probe ($U_i < q$); meter $A_i \leftarrow 1$ at $t_{\mathrm{act},i}$; push declared $y = 1$ with \textbf{unit weight} $w_i \leftarrow 1$ (across all pre-70 s $\{1\}$ alerts)\;",
        r"      }{",
        r"        If $U_i < q$, probe ($A_i \leftarrow 0$, push true $y_{\mathrm{obs},i}$, $w_i \leftarrow 1/q$); else meter ($A_i \leftarrow 1$, censored)\;",
        r"      }",
        r"    }\Else{",
        r"      Actuate metering $A_i \leftarrow 1$ at $t_{\mathrm{act},i}$ under 10-s-lagged guard $h_d = \mathrm{clip}((0.65 - \rho_{\mathrm{up}}^{\mathrm{lag}})/0.40, 0, 1)$ and 15-s recovery detector (or $t_i + 660\,\mathrm{s}$ cap + hold); push $(1, \mathbf{1}[1 \notin \hat{C}_i], 1, T_{\mathrm{avail},i})$ iff $\mathsf{pol} = \mathrm{PreAct\text{-}Sense}$ and $y_{\mathrm{pre},i} = 1$, else censored\;",
        r"    }",
        r"  }",
        r"}",
        r"\tcc{Stage 3: Exact Single-Target All-Event Counterfactual Replay (Fixed $\pi_0$ and True Online $\pi_{>i}^{\mathrm{online}}$)}",
        r"\For{every disruption slot $i$ in shift $s$ (both alerted and non-alerted; zero hybrid mixing)}{",
        r"  Evaluate two history-preserving worlds through $\tau_{\mathrm{hor},i}$ with identical seed, demand and prefix $A_{<i}$ (distinct from external $Y_i(\bar{0})$): (i)~\emph{fixed-holdout} $Y_i(\mathcal{H}_i, 0; \pi_0)$ replays $(A_{<i}, 0, \dots, 0)$; (ii)~\emph{true online continuation} $Y_i(\mathcal{H}_i, 0; \pi_{>i}^{\mathrm{online}})$ replays from shift start $(s, t=0)$ with exact $(\alpha_0, \alpha_1, \mathcal{Q}_{\mathrm{fb}})$, verifies fork parity $|\hat{p}_i^{\mathrm{fork}} - \hat{p}_i| \le 10^{-9}$ at $t_{\mathrm{issue},i}$, intervenes $\mathrm{do}(A_i = 0)$, and re-runs live features, scoring, conformal quantiles, heap pops and gating on all later slots $j > i$ inside $\tau_{\mathrm{hor},i}$ (audited vs fixed-future replay in Table S18b; $y_{\mathrm{pre},i} = 1$ fixes $Y_i = 1$ in both worlds)\;",
        r"}",
        r"\end{algorithm}",
        r"\endgroup",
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


def compile_v25(
    md_path: pathlib.Path,
    tex_path: pathlib.Path,
    is_main: bool,
    render_previews: bool,
) -> tuple[int, int]:
    v9pdf.FIGURE_REL_PATHS = {i: f"figures_v25/Fig{i}.pdf" for i in range(1, 7)}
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
        body_tex = body_tex.replace(
            r"\section*{References}",
            r"\section*{References}\vspace{-4pt}",
            1,
        )
        body_tex = body_tex.replace(
            r"\begin{enumerate}[leftmargin=1.8em, itemsep=2pt, parsep=0pt, label=\arabic*.]",
            r"\begin{enumerate}[leftmargin=1.8em, itemsep=0pt, topsep=2pt, parsep=0pt, label=\arabic*.]",
            1,
        )
    else:
        body_tex = re.sub(
            r"(\\(?:sub)?subsection\*\{Table S\d+)",
            r"\\myneedspace{22\\baselineskip}\n\1",
            body_tex,
        )
        body_tex = re.sub(
            r"(\\textbf\{Physical blockage, recovery detection)",
            r"\\clearpage\n\1",
            body_tex,
            count=1,
        )
        body_tex = re.sub(
            r"(\\section\*\{Supplementary Note 5:)",
            r"\\myneedspace{22\\baselineskip}\n\1",
            body_tex,
            count=1,
        )
        body_tex = re.sub(
            r"(\\(?:sub)?subsection\*\{Table S6\b.*?\\begin\{table\}\[H\])",
            r"\1\\vspace{-6pt}",
            body_tex,
            count=1,
            flags=re.S,
        )
        for tbl_id in ("4b", "13", "14"):
            body_tex = re.sub(
                r"\\myneedspace\{22\\baselineskip\}\s*\n(\\(?:sub)?subsection\*\{Table S" + tbl_id + r"\b)",
                r"\\clearpage\n\1",
                body_tex,
            )
        # Compact Table S19 slightly so Note 7 stays on the same page and Table S20 sits intact on the final page!
        m_s19 = re.search(
            r"(\\(?:sub)?subsection\*\{Table S19\b.*?\\end\{table\})",
            body_tex,
            flags=re.S,
        )
        if m_s19:
            blk19 = re.sub(
                r"\\renewcommand\{\\arraystretch\}\{[0-9.]+\}",
                r"\\renewcommand{\\arraystretch}{0.88}",
                m_s19.group(1),
            )
            blk19 = blk19.replace(r"\begin{table}[H]", r"\begin{table}[H]\vspace{-4pt}", 1)
            body_tex = body_tex[:m_s19.start()] + blk19 + body_tex[m_s19.end():]
        body_tex = re.sub(
            r"\\myneedspace\{22\\baselineskip\}\s*\n(\\(?:sub)?subsection\*\{Table S20\b)",
            r"\\clearpage\n\1",
            body_tex,
        )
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
    for stale_ver in ("v17", "v18", "v19", "v20", "v21", "v22", "v23", "v24"):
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
    _, ov1 = compile_v25(
        PAPER_DIR / "manuscript_v25_nature_cities.md",
        PAPER_DIR / "manuscript_v25_nature_cities.tex",
        True,
        args.render_previews,
    )
    _, ov2 = compile_v25(
        PAPER_DIR / "supplementary_information_v25.md",
        PAPER_DIR / "supplementary_information_v25.tex",
        False,
        args.render_previews,
    )
    return 0 if (ov1 == 0 and ov2 == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
