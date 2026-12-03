#!/usr/bin/env python3
"""Compile Nature Cities v5.0 Submission Manuscript and Supplementary Information Markdown into
publication-grade XeLaTeX PDFs with embedded vector PDF figures, auto-fitted booktabs tables,
clean math/Unicode typography, and page-by-page PNG rendering for visual inspection!
"""

from __future__ import annotations

import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PAPER_DIR = ROOT / "paper"
FIG_DIR = PAPER_DIR / "figures_v5"
OUT_PREVIEW = PAPER_DIR / "pdf_preview_v5"
OUT_PREVIEW.mkdir(parents=True, exist_ok=True)

FIGURE_FILES = {
    1: "Fig1_post_clearance_shadow_and_multiscale_proof.pdf",
    2: "Fig2_dimensionless_phase_diagram_and_validation.pdf",
    3: "Fig3_observability_horizon_inversion_and_info_ladder.pdf",
    4: "Fig4_real_osm_gis_morphology_and_control_phase_transition.pdf",
    5: "Fig5_universal_information_control_collapse_cliff.pdf",
}

UNICODE_SUBS = [
    ("−", "-"),
    ("–", "--"),
    ("—", "---"),
    ("×", r"\(\times\)"),
    ("±", r"\(\pm\)"),
    ("≤", r"\(\le\)"),
    ("≥", r"\(\ge\)"),
    ("≈", r"\(\approx\)"),
    ("≠", r"\(\ne\)"),
    ("·", r"\(\cdot\)"),
    ("→", r"\(\to\)"),
    ("↔", r"\(\leftrightarrow\)"),
    ("Δ", r"\(\Delta\)"),
    ("Φ", r"\(\Phi\)"),
    ("Ψ", r"\(\Psi\)"),
    ("Λ", r"\(\Lambda\)"),
    ("τ", r"\(\tau\)"),
    ("γ", r"\(\gamma\)"),
    ("ρ", r"\(\rho\)"),
    ("κ", r"\(\kappa\)"),
    ("α", r"\(\alpha\)"),
    ("β", r"\(\beta\)"),
    ("“", "``"),
    ("”", "''"),
    ("’", "'"),
    ("‘", "`"),
    ("é", r"\'{e}"),
    ("É", r"\'{E}"),
    ("è", r"\`{e}"),
    ("ê", r"\^{e}"),
    ("ô", r"\^{o}"),
    ("à", r"\`{a}"),
    ("ç", r"\c{c}"),
    ("ü", r'\"{u}'),
]

MATH_UNICODE_SUBS = [
    ("−", "-"),
    ("×", r"\times "),
    ("±", r"\pm "),
    ("≤", r"\le "),
    ("≥", r"\ge "),
    ("≈", r"\approx "),
    ("·", r"\cdot "),
    ("→", r"\to "),
    ("Δ", r"\Delta "),
    ("Φ", r"\Phi "),
    ("Ψ", r"\Psi "),
    ("Λ", r"\Lambda "),
    ("τ", r"\tau "),
    ("γ", r"\gamma "),
    ("ρ", r"\rho "),
    ("κ", r"\kappa "),
]


def esc_text(s: str) -> str:
    """Escape LaTeX specials in non-math plain prose segment."""
    # Backslash first only if literal? Plain markdown prose doesn't have raw LaTeX backslashes outside math
    s = s.replace("\\", r"\textbackslash{}")
    for ch, rep in [("&", r"\&"), ("%", r"\%"), ("#", r"\#"), ("_", r"\_"), ("{", r"\{"), ("}", r"\}"), ("^", r"\^{}"), ("~", r"\textasciitilde{}")]:
        s = s.replace(ch, rep)
    for ch, rep in UNICODE_SUBS:
        s = s.replace(ch, rep)
    return s


def format_code_span(val: str) -> str:
    """Render true code/paths in wrappable monospace; render plain numeric stats in crisp proportional font."""
    is_numeric_or_stat = bool(re.fullmatch(r"[0-9A-Za-z .,%+\-−–—/:\[\]()<>=~×±*]+", val)) and not any(
        tok in val for tok in (".py", ".csv", ".json", ".yaml", ".md", ".xml", ".net", ".osm", ".gov", ".fr", ".org", ".com", ".de", "http", "==", "t43", "scripts/", "artifacts/", "paper/", "src/")
    )
    if is_numeric_or_stat and "_" not in val:
        return esc_text(val)
    c = val.replace("\\", r"\textbackslash{}")
    # Escape braces FIRST before inserting \allowbreak{}!
    for ch, rep in [("{", r"\{"), ("}", r"\}"), ("&", r"\&"), ("%", r"\%"), ("#", r"\#"), ("^", r"\^{}"), ("~", r"\textasciitilde{}"), ("<", r"\textless{}"), (">", r"\textgreater{}")]:
        c = c.replace(ch, rep)
    for ch, rep in [("_", r"\_\allowbreak{}"), ("/", r"/\allowbreak{}"), (".", r".\allowbreak{}")]:
        c = c.replace(ch, rep)
    for ch, rep in [("−", "-"), ("–", "--"), ("—", "---"), ("×", r"\(\times\)"), ("≥", r"\(\ge\)"), ("≤", r"\(\le\)"), ("→", r"\(\to\)"), ("Δ", r"\(\Delta\)"), ("τ", r"\(\tau\)"), ("Φ", r"\(\Phi\)"), ("Ψ", r"\(\Psi\)")]:
        c = c.replace(ch, rep)
    return r"\texttt{\footnotesize " + c + "}"


def md_inline_to_tex(text: str) -> str:
    """Convert inline markdown (bold/italic even spanning code/math, $...$, `...`, [^1]) cleanly to LaTeX."""
    # First protect escaped pipe \| -> mathematical conditional bar
    text = text.replace(r"\|", r"$\mid$")

    # 1. Extract $...$ math and `...` code spans into placeholders so bold/italic can wrap around them cleanly!
    placeholders: dict[str, str] = {}
    pid = 0

    def put(tex_val: str) -> str:
        nonlocal pid
        key = f"@@PH{pid}@@"
        pid += 1
        placeholders[key] = tex_val
        return key

    # Extract $...$ math
    out_chars, i, n = [], 0, len(text)
    while i < n:
        if text[i] == "$":
            j = text.find("$", i + 1)
            if j > i:
                m = text[i + 1 : j]
                for ch, rep in MATH_UNICODE_SUBS:
                    m = m.replace(ch, rep)
                out_chars.append(put(f"${m}$"))
                i = j + 1
                continue
        if text[i] == "`":
            j = text.find("`", i + 1)
            if j > i:
                out_chars.append(put(format_code_span(text[i + 1 : j])))
                i = j + 1
                continue
        out_chars.append(text[i])
        i += 1
    s = "".join(out_chars)

    # 2. Collapse consecutive citations [^1][^2][^3] -> \textsuperscript{1,2,3}
    def repl_cites(m: re.Match) -> str:
        nums = re.findall(r"\d+", m.group(0))
        return put(r"\textsuperscript{" + ",".join(nums) + "}")
    s = re.sub(r"(?:\[\^\d+\])+", repl_cites, s)

    # 3. Handle **bold** and *italic* (can safely contain @@PH...@@ placeholders!)
    def convert_plain_with_ph(seg: str) -> str:
        chunks = re.split(r"(@@PH\d+@@)", seg)
        res = []
        for ch in chunks:
            if ch in placeholders:
                res.append(placeholders[ch])
            else:
                res.append(esc_text(ch))
        return "".join(res)

    def convert_italics_and_plain(seg: str) -> str:
        subparts = re.split(r"(\*[^*\n]+\*)", seg)
        out_i = []
        for sp in subparts:
            if not sp:
                continue
            if sp.startswith("*") and sp.endswith("*") and len(sp) > 2:
                out_i.append(r"\textit{" + convert_plain_with_ph(sp[1:-1]) + "}")
            else:
                out_i.append(convert_plain_with_ph(sp))
        return "".join(out_i)

    # Split **bold** FIRST so nested *italic* inside **bold** works cleanly without stray asterisks!
    parts = re.split(r"(\*\*.*?\*\*)", s)
    final = []
    for p in parts:
        if not p:
            continue
        if p.startswith("**") and p.endswith("**") and len(p) > 4:
            final.append(r"\textbf{" + convert_italics_and_plain(p[2:-2]) + "}")
        else:
            final.append(convert_italics_and_plain(p))
    return "".join(final)


def parse_md_table(lines: list[str], start_idx: int) -> tuple[str, int]:
    """Convert a GFM pipe table into a clean auto-fitted resizebox booktabs LaTeX table."""
    tbl_lines = []
    idx = start_idx
    while idx < len(lines) and lines[idx].strip().startswith("|"):
        tbl_lines.append(lines[idx].strip())
        idx += 1
    if len(tbl_lines) < 2:
        return "", idx

    def split_row(row_s: str) -> list[str]:
        s = row_s.strip().replace(r"\|", "@@PIPE@@")
        if s.startswith("|"): s = s[1:]
        if s.endswith("|"): s = s[:-1]
        return [c.strip().replace("@@PIPE@@", r"\|") for c in s.split("|")]

    hdr = split_row(tbl_lines[0])
    align_raw = split_row(tbl_lines[1])
    ncols = len(hdr)
    body = [split_row(r) for r in tbl_lines[2:]]

    # Build clean ragged-right X columns so zero cell overflow or ugly justification gaps occur!
    col_lens = [len(h) for h in hdr]
    for r in body:
        for ci in range(min(ncols, len(r))):
            col_lens[ci] = max(col_lens[ci], len(r[ci]))

    tot_chars = sum(col_lens)
    font_cmd = r"\scriptsize" if ncols >= 7 or tot_chars > 120 else r"\footnotesize"
    specs = []
    for ci in range(ncols):
        al = align_raw[ci] if ci < len(align_raw) else "---"
        is_right = al.endswith(":") and not al.startswith(":")
        if col_lens[ci] >= 22:
            specs.append(r">{\raggedright\arraybackslash}X")
        elif is_right:
            specs.append("r")
        else:
            specs.append("l")
    if not any("X" in sp for sp in specs):
        widest = int(max(range(ncols), key=lambda c: col_lens[c]))
        specs[widest] = r">{\raggedright\arraybackslash}X"

    col_spec = "@{}" + " ".join(specs) + "@{}"
    tex = [
        r"\begin{table}[H]",
        r"\centering",
        font_cmd,
        r"\setlength{\tabcolsep}{3.5pt}",
        r"\renewcommand{\arraystretch}{1.18}",
        r"\begin{tabularx}{\textwidth}{" + col_spec + "}",
        r"\toprule",
        " & ".join(r"\textbf{" + md_inline_to_tex(c) + "}" for c in hdr) + r" \\",
        r"\midrule",
    ]
    for r in body:
        cells = [(r[ci] if ci < len(r) else "") for ci in range(ncols)]
        tex.append(" & ".join(md_inline_to_tex(c) for c in cells) + r" \\")
    tex.extend([r"\bottomrule", r"\end{tabularx}", r"\end{table}"])
    return "\n".join(tex), idx


def extract_figure_captions(md_text: str) -> dict[int, str]:
    caps = {}
    for line in md_text.splitlines():
        m = re.match(r"^\*\*Figure\s+(\d+)\s*\|(.*)", line.strip())
        if m:
            caps[int(m.group(1))] = line.strip()
    return caps


def make_figure_block(fig_num: int, caption_md: str) -> str:
    pdf_path = (FIG_DIR / FIGURE_FILES[fig_num]).as_posix()
    # Strip leading **Figure N |** cleanly and format Nature style bold title
    cap_tex = md_inline_to_tex(caption_md)
    return "\n".join([
        r"\begin{figure}[tbp]",
        r"\centering",
        r"\includegraphics[width=\textwidth]{" + pdf_path + "}",
        r"\vspace{-4pt}",
        r"\caption*{\footnotesize " + cap_tex + "}",
        r"\end{figure}",
    ])


def convert_markdown_body(md_text: str, is_main: bool) -> tuple[str, str, str]:
    """Return (title_tex, abstract_tex, body_tex) with inline figures inserted cleanly for main manuscript."""
    lines = md_text.splitlines()
    title = "Untitled"
    captions = extract_figure_captions(md_text) if is_main else {}
    inserted_figs: set[int] = set()

    # Figure placement triggers: after specific ### headings or section transitions!
    fig_after_heading = {
        "Post-clearance spillback shadows and signalized": 1,
        "Empirical 2D phase diagram": 2,
        "Observability horizon inversion": 3,
        "Morphological control phase transition": 4,
        "Universal information-to-control collapse": 5,
    }

    out = []
    abstract_lines = []
    in_abstract = False
    in_captions_sec = False
    in_refs = False
    in_math = False
    math_buf = []
    in_list = False
    list_kind = None

    def close_list():
        nonlocal in_list, list_kind
        if in_list:
            out.append(r"\end{" + list_kind + "}")
            in_list = False
            list_kind = None

    i = 0
    while i < len(lines):
        raw = lines[i]
        s = raw.strip()

        # Display math block $$ ... $$
        if s == "$$" or (s.startswith("$$") and s.endswith("$$") and len(s) > 4):
            close_list()
            if s.startswith("$$") and s.endswith("$$") and len(s) > 4:
                m_body = s[2:-2].strip()
                for ch, rep in MATH_UNICODE_SUBS:
                    m_body = m_body.replace(ch, rep)
                out.append(r"\begin{equation*}" + "\n" + m_body + "\n" + r"\end{equation*}")
                i += 1
                continue
            if not in_math:
                in_math = True
                math_buf = []
            else:
                in_math = False
                m_body = "\n".join(math_buf)
                for ch, rep in MATH_UNICODE_SUBS:
                    m_body = m_body.replace(ch, rep)
                out.append(r"\begin{equation*}" + "\n" + m_body + "\n" + r"\end{equation*}")
            i += 1
            continue
        if in_math:
            math_buf.append(raw)
            i += 1
            continue

        # Horizontal rules
        if s == "---":
            close_list()
            if in_abstract:
                in_abstract = False
            # Insert Fig 5 right before Discussion if Fig 4 already inserted!
            i += 1
            continue

        # Top title
        if s.startswith("# ") and not s.startswith("## "):
            title = md_inline_to_tex(s[2:].strip())
            i += 1
            continue

        # Section headings ##
        if s.startswith("## "):
            close_list()
            htxt = s[3:].strip()
            if htxt.lower() == "abstract":
                in_abstract = True
                i += 1
                continue
            in_abstract = False
            if htxt.startswith("Figure Captions") or htxt.startswith("Figure Legends"):
                # Embed any remaining figures right here instead of duplicating captions as plain paragraphs!
                in_captions_sec = True
                for fn in sorted(captions.keys()):
                    if fn not in inserted_figs:
                        out.append(make_figure_block(fn, captions[fn]))
                        inserted_figs.add(fn)
                i += 1
                continue
            in_captions_sec = False
            if htxt.startswith("Discussion"):
                # Insert Fig 4 & Fig 5 cleanly at end of Results before Discussion!
                for fn in (4, 5):
                    if fn in captions and fn not in inserted_figs:
                        out.append(make_figure_block(fn, captions[fn]))
                        inserted_figs.add(fn)
            if htxt.startswith("References"):
                in_refs = True
                out.append(r"\section*{" + md_inline_to_tex(htxt) + "}")
                out.append(r"\begin{enumerate}[leftmargin=1.8em, itemsep=2pt, topsep=4pt]\footnotesize")
                i += 1
                continue
            if htxt.startswith("Table 1"):
                out.append(r"\subsection*{" + md_inline_to_tex(htxt) + "}")
                i += 1
                continue
            out.append(r"\section*{" + md_inline_to_tex(htxt) + "}")
            i += 1
            continue

        if in_captions_sec:
            i += 1
            continue

        # Sub-subsections ####
        if s.startswith("#### "):
            close_list()
            htxt = s[5:].strip()
            out.append(r"\subsubsection*{" + md_inline_to_tex(htxt) + "}")
            i += 1
            continue

        # Subsections ###
        if s.startswith("### "):
            close_list()
            htxt = s[4:].strip()
            # Before starting the next Results subsection, flush previous subsection's figure!
            if is_main:
                hl = htxt.lower()
                if "empirical 2d phase diagram" in hl and 1 in captions and 1 not in inserted_figs:
                    out.append(make_figure_block(1, captions[1])); inserted_figs.add(1)
                elif "observability horizon inversion" in hl and 2 in captions and 2 not in inserted_figs:
                    out.append(make_figure_block(2, captions[2])); inserted_figs.add(2)
                elif "morphological control phase transition" in hl and 3 in captions and 3 not in inserted_figs:
                    out.append(make_figure_block(3, captions[3])); inserted_figs.add(3)
                elif "universal information-to-control collapse" in hl and 4 in captions and 4 not in inserted_figs:
                    out.append(make_figure_block(4, captions[4])); inserted_figs.add(4)
            out.append(r"\subsection*{" + md_inline_to_tex(htxt) + "}")
            i += 1
            continue

        # References lines [^1]: ...
        if in_refs and re.match(r"^\[\^\d+\]:\s*", s):
            ref_body = re.sub(r"^\[\^\d+\]:\s*", "", s)
            out.append(r"\item " + md_inline_to_tex(ref_body))
            i += 1
            continue

        # Tables
        if s.startswith("|"):
            close_list()
            t_tex, idx_next = parse_md_table(lines, i)
            out.append(t_tex)
            i = idx_next
            continue

        # Lists (numbered or bullet)
        m_num = re.match(r"^(\d+)\.\s+(.*)", s)
        m_bul = re.match(r"^-\s+(.*)", s)
        if m_num:
            if not in_list or list_kind != "enumerate":
                close_list()
                out.append(r"\begin{enumerate}[leftmargin=1.6em, itemsep=2.5pt, topsep=3pt]")
                in_list, list_kind = True, "enumerate"
            out.append(r"\item " + md_inline_to_tex(m_num.group(2)))
            i += 1
            continue
        if m_bul:
            if not in_list or list_kind != "itemize":
                close_list()
                out.append(r"\begin{itemize}[leftmargin=1.4em, itemsep=2pt, topsep=3pt]")
                in_list, list_kind = True, "itemize"
            out.append(r"\item " + md_inline_to_tex(m_bul.group(1)))
            i += 1
            continue

        if not s:
            close_list()
            if not in_abstract:
                out.append("")
            i += 1
            continue

        # Normal paragraph
        close_list()
        p_tex = md_inline_to_tex(s)
        if in_abstract:
            abstract_lines.append(p_tex)
        else:
            out.append(p_tex)
        i += 1

    close_list()
    if in_refs:
        out.append(r"\end{enumerate}")
    return title, "\n\n".join(abstract_lines), "\n".join(out)


def build_tex_document(title: str, abstract: str, body: str, subtitle: str, is_main: bool) -> str:
    preamble = r"""\documentclass[10pt,a4paper]{article}
\usepackage[margin=1.85cm, top=2.0cm, bottom=2.1cm]{geometry}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{tabularx}
\usepackage{array}
\usepackage{float}
\usepackage{xcolor}
\usepackage{titlesec}
\usepackage{caption}
\usepackage{enumitem}
\usepackage{fancyhdr}
\usepackage[colorlinks=true, linkcolor=navy, urlcolor=navy, citecolor=navy]{hyperref}
\usepackage{microtype}
\usepackage{fontspec}
\setmainfont{Georgia}
\setsansfont{Arial}
\setmonofont[Scale=0.84]{Consolas}

\definecolor{navy}{RGB}{0,72,124}
\definecolor{slate}{RGB}{65,78,92}
\definecolor{absbg}{RGB}{244,247,250}
\definecolor{rulec}{RGB}{0,114,178}

\titleformat{\section}{\sffamily\bfseries\large\color{navy}}{}{0em}{}[\vspace{2pt}\color{rulec}\titlerule]
\titleformat{\subsection}{\sffamily\bfseries\normalsize\color{slate}}{}{0em}{}
\titlespacing*{\section}{0pt}{13pt}{5pt}
\titlespacing*{\subsection}{0pt}{9pt}{3.5pt}

\setlength{\parindent}{0pt}
\setlength{\parskip}{5.2pt}
\linespread{1.12}

\pagestyle{fancy}
\fancyhf{}
\fancyhead[L]{\sffamily\scriptsize\color{slate} """ + subtitle + r"""}
\fancyhead[R]{\sffamily\scriptsize\color{slate} Post-clearance spillback shadows and observability horizon inversion}
\fancyfoot[C]{\sffamily\footnotesize\color{slate} \thepage}
\renewcommand{\headrulewidth}{0.4pt}
\renewcommand{\footrulewidth}{0pt}

\begin{document}
\thispagestyle{plain}
{\sffamily\scriptsize\bfseries\color{rulec} ARTICLE \quad|\quad NATURE CITIES SUBMISSION MANUSCRIPT (v5.0)}
\vspace{4pt}

{\sffamily\bfseries\LARGE\color{black} """ + title + r"""}
\vspace{6pt}

{\sffamily\small\color{slate} \textit{Manuscript prepared from verified v5.0 multi-city open-data receipts and real-OpenStreetMap SUMO 1.26 counterfactuals}}
\vspace{8pt}
"""
    if not is_main:
        preamble = preamble.replace("ARTICLE \\quad|\\quad NATURE CITIES SUBMISSION MANUSCRIPT (v5.0)", "SUPPLEMENTARY INFORMATION \\quad|\\quad NATURE CITIES (v5.0)")

    abs_block = ""
    if abstract.strip():
        abs_block = (
            r"\noindent\colorbox{absbg}{\parbox{\dimexpr\textwidth-2\fboxsep\relax}{"
            r"\vspace{4pt}{\sffamily\bfseries\small\color{navy} Abstract}\vspace{3pt}\par\small "
            + abstract
            + r"\vspace{4pt}}}\vspace{8pt}"
        )

    return preamble + "\n" + abs_block + "\n\n" + body + "\n\n\\end{document}\n"


def compile_and_render(tex_path: pathlib.Path, preview_prefix: str) -> int:
    # Run xelatex twice cleanly for references/page layout
    for run_i in (1, 2):
        res = subprocess.run(
            ["xelatex", "-interaction=nonstopmode", "-halt-on-error", "-output-directory", str(tex_path.parent), str(tex_path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if res.returncode != 0:
            print(f"XELATEX ERROR on {tex_path.name} (pass {run_i}):")
            print("\n".join(res.stdout.splitlines()[-40:]))
            return res.returncode
    pdf_path = tex_path.with_suffix(".pdf")
    print(f"COMPILED OK: {pdf_path} ({pdf_path.stat().st_size:,} bytes)")

    # Render every page to PNG via PyMuPDF (fitz) for visual inspection!
    import fitz
    doc = fitz.open(pdf_path)
    print(f"  Page count: {len(doc)}")
    for pi, page in enumerate(doc, 1):
        pix = page.get_pixmap(dpi=150)
        out_png = OUT_PREVIEW / f"{preview_prefix}_p{pi:02d}.png"
        pix.save(out_png)
    doc.close()
    return 0


def main() -> int:
    # 1. Main Manuscript
    main_md = (PAPER_DIR / "manuscript_v5_nature_cities.md").read_text(encoding="utf-8")
    t1, a1, b1 = convert_markdown_body(main_md, is_main=True)
    tex1 = build_tex_document(t1, a1, b1, "Nature Cities (v5.0 Main Manuscript)", is_main=True)
    tex1_p = PAPER_DIR / "manuscript_v5_nature_cities.tex"
    tex1_p.write_text(tex1, encoding="utf-8")
    rc1 = compile_and_render(tex1_p, "main_v5")

    # 2. Supplementary Information
    si_md = (PAPER_DIR / "supplementary_information_v5.md").read_text(encoding="utf-8")
    t2, a2, b2 = convert_markdown_body(si_md, is_main=False)
    tex2 = build_tex_document(t2, a2, b2, "Nature Cities (v5.0 Supplementary Information)", is_main=False)
    tex2_p = PAPER_DIR / "supplementary_information_v5.tex"
    tex2_p.write_text(tex2, encoding="utf-8")
    rc2 = compile_and_render(tex2_p, "si_v5")
    return 0 if (rc1 == 0 and rc2 == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
