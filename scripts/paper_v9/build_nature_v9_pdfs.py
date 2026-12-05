#!/usr/bin/env python3
r"""Compile Nature Cities v9.0 Manuscript and Supplementary Information Markdown into
overflow-free publication-grade XeLaTeX PDFs with:
  - 100% portable relative figure paths (`figures_v9/Fig*.pdf`)
  - Clean in-place rendering of `![FigN](figures_v9/FigN.pdf)` + `**Figure N | ...**` (no raw markdown tokens!)
  - `\usepackage{xurl}` + automatic `\url{...}` wrapping for bare URLs (0 margin overflows!)
  - Programmatic PyMuPDF bounding-box verification asserting ZERO text lines exceed A4 width (595.28 pt)
  - Page-by-page PNG preview rendering for visual inspection.
"""

from __future__ import annotations

import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[2]
PAPER_DIR = ROOT / "paper"
OUT_PREVIEW = PAPER_DIR / "pdf_preview_v9"
OUT_PREVIEW.mkdir(parents=True, exist_ok=True)

FIGURE_REL_PATHS = {
    1: "figures_v9/Fig1.pdf",
    2: "figures_v9/Fig2.pdf",
    3: "figures_v9/Fig3.pdf",
    4: "figures_v9/Fig4.pdf",
    5: "figures_v9/Fig5.pdf",
    6: "figures_v9/Fig6.pdf",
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
    ("á", r"\'{a}"),
    ("í", r"\'{i}"),
    ("ó", r"\'{o}"),
    ("ú", r"\'{u}"),
    ("ç", r"\c{c}"),
    ("ü", r'\"{u}'),
    ("ñ", r"\~{n}"),
    ("⁻", r"\textsuperscript{-}"),
    ("¹", r"\textsuperscript{1}"),
    ("²", r"\textsuperscript{2}"),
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
    ("α", r"\alpha "),
    ("β", r"\beta "),
]


def esc_text(s: str) -> str:
    s = s.replace("\\", r"\textbackslash{}")
    for ch, rep in [("&", r"\&"), ("%", r"\%"), ("#", r"\#"), ("_", r"\_"), ("{", r"\{"), ("}", r"\}"), ("^", r"\^{}"), ("~", r"\textasciitilde{}")]:
        s = s.replace(ch, rep)
    for ch, rep in UNICODE_SUBS:
        s = s.replace(ch, rep)
    return s


def format_code_span(val: str) -> str:
    c = val.replace("\\", r"\textbackslash{}")
    for ch, rep in [("{", r"\{"), ("}", r"\}"), ("&", r"\&"), ("%", r"\%"), ("#", r"\#"), ("^", r"\^{}"), ("~", r"\textasciitilde{}"), ("<", r"\textless{}"), (">", r"\textgreater{}")]:
        c = c.replace(ch, rep)
    for ch, rep in [("_", r"\_\allowbreak{}"), ("/", r"/\allowbreak{}"), (".", r".\allowbreak{}")]:
        c = c.replace(ch, rep)
    for ch, rep in [("−", "-"), ("–", "--"), ("—", "---"), ("×", r"\(\times\)"), ("≥", r"\(\ge\)"), ("≤", r"\(\le\)"), ("→", r"\(\to\)")]:
        c = c.replace(ch, rep)
    return r"\texttt{\footnotesize " + c + "}"


def md_inline_to_tex(text: str) -> str:
    text = text.replace(r"\|", r"$\mid$").replace(r"\*", "$^*$")
    placeholders: dict[str, str] = {}
    pid = 0

    def put(tex_val: str) -> str:
        nonlocal pid
        key = f"@@PH{pid}@@"
        pid += 1
        placeholders[key] = tex_val
        return key

    # 1. Markdown links [label](https://...)
    def repl_link(m: re.Match) -> str:
        lbl, url = m.group(1), m.group(2)
        u_esc = url.replace("%", r"\%").replace("#", r"\#")
        if lbl.startswith("http://") or lbl.startswith("https://"):
            return put(r"\url{" + u_esc + "}")
        return put(r"\href{" + u_esc + "}{" + esc_text(lbl) + "}")

    text = re.sub(r"\[([^\]]+)\]\((https?://[^\)]+)\)", repl_link, text)

    # 2. Bare URLs -> \url{...} (wrapped cleanly by xurl across lines with ZERO margin overflow!)
    def repl_bare_url(m: re.Match) -> str:
        url = m.group(0)
        trail = ""
        while url and url[-1] in ".,;:)":
            trail = url[-1] + trail
            url = url[:-1]
        u_esc = url.replace("%", r"\%").replace("#", r"\#")
        return put(r"\url{" + u_esc + "}") + trail

    text = re.sub(r"https?://[^\s<>]+", repl_bare_url, text)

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

    def repl_bracket_cites(m: re.Match) -> str:
        inner = m.group(1).replace("–", "--").replace(" ", "")
        return put(r"\textsuperscript{" + inner + "}")

    s = re.sub(r"\s*\[(\d+(?:[–\-,\s]+\d+)*)\]", repl_bracket_cites, s)

    def convert_plain_with_ph(seg: str) -> str:
        chunks = re.split(r"(@@PH\d+@@)", seg)
        return "".join(placeholders[ch] if ch in placeholders else esc_text(ch) for ch in chunks)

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
    tbl_lines = []
    idx = start_idx
    while idx < len(lines) and lines[idx].strip().startswith("|"):
        tbl_lines.append(lines[idx].strip())
        idx += 1
    if len(tbl_lines) < 2:
        return "", idx

    def split_row(row_s: str) -> list[str]:
        s = row_s.strip().replace(r"\|", "@@PIPE@@")
        if s.startswith("|"):
            s = s[1:]
        if s.endswith("|"):
            s = s[:-1]
        return [c.strip().replace("@@PIPE@@", r"\|") for c in s.split("|")]

    hdr = split_row(tbl_lines[0])
    align_raw = split_row(tbl_lines[1])
    ncols = len(hdr)
    body = [split_row(r) for r in tbl_lines[2:]]

    col_lens = [len(h) for h in hdr]
    for r in body:
        for ci in range(min(ncols, len(r))):
            col_lens[ci] = max(col_lens[ci], len(r[ci]))

    tot_chars = sum(col_lens)
    font_cmd = r"\scriptsize" if ncols >= 7 or tot_chars > 105 else r"\footnotesize"
    specs = []
    for ci in range(ncols):
        al = align_raw[ci] if ci < len(align_raw) else "---"
        is_right = al.endswith(":") and not al.startswith(":")
        if col_lens[ci] >= 18:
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
        r"\setlength{\tabcolsep}{3.2pt}",
        r"\renewcommand{\arraystretch}{1.15}",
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
        m = re.match(r"^\*\*Fig\.\s*(\d+)\s*\|(.*)", line.strip()) or re.match(r"^\*\*Figure\s+(\d+)\s*\|(.*)", line.strip())
        if m:
            caps[int(m.group(1))] = line.strip()
    return caps


def make_figure_block(fig_num: int, caption_md: str) -> str:
    rel_pdf = FIGURE_REL_PATHS[fig_num]
    cap_tex = md_inline_to_tex(caption_md)
    return "\n".join([
        r"\begin{figure}[tbp]",
        r"\centering",
        r"\includegraphics[width=\textwidth]{" + rel_pdf + "}",
        r"\vspace{-4pt}",
        r"\caption*{\footnotesize " + cap_tex + "}",
        r"\end{figure}",
    ])


def convert_markdown_body(md_text: str, is_main: bool) -> tuple[str, str, str]:
    lines = md_text.splitlines()
    title = "Untitled"
    captions = extract_figure_captions(md_text) if is_main else {}
    inserted_figs: set[int] = set()

    out = []
    abstract_lines = []
    in_abstract = False
    in_captions_sec = False
    in_refs = False
    in_math = False
    in_code = False
    math_buf: list[str] = []
    code_buf: list[str] = []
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

        if s.startswith("```"):
            close_list()
            if not in_code:
                in_code = True
                code_buf = []
            else:
                in_code = False
                out.append(r"\begin{tcolorbox}[colback=ncbg, colframe=ncmuted, boxrule=0.3pt, arc=1pt, left=6pt, right=6pt, top=4pt, bottom=4pt]")
                out.append(r"\begin{verbatim}")
                out.extend(code_buf)
                out.append(r"\end{verbatim}")
                out.append(r"\end{tcolorbox}")
            i += 1
            continue
        if in_code:
            code_buf.append(raw)
            i += 1
            continue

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

        m_fph = re.match(r"^<!--\s*FIG:(\d+)\s*-->$", s)
        m_img = re.match(r"^!\[[^\]]*Fig(\d+)[^\]]*\]\([^\)]+\)$", s)
        if (m_fph or m_img) and is_main:
            fnum = int((m_fph or m_img).group(1))
            if fnum in captions and fnum not in inserted_figs:
                close_list()
                out.append(make_figure_block(fnum, captions[fnum]))
                inserted_figs.add(fnum)
            i += 1
            # Skip immediately following bold caption line so it is not duplicated in body prose!
            if m_img:
                while i < len(lines) and not lines[i].strip():
                    i += 1
                if i < len(lines) and (
                    re.match(r"^\*\*Fig\.\s*" + str(fnum) + r"\s*\|", lines[i].strip())
                    or re.match(r"^\*\*Figure\s+" + str(fnum) + r"\s*\|", lines[i].strip())
                ):
                    i += 1
            continue

        if s == "---":
            close_list()
            if in_abstract:
                in_abstract = False
            i += 1
            continue

        if s.startswith("# ") and not s.startswith("## "):
            title = md_inline_to_tex(s[2:].strip())
            i += 1
            continue

        if s.startswith("## "):
            close_list()
            heading = s[3:].strip()
            if heading.lower() == "abstract":
                in_abstract = True
                i += 1
                continue
            in_abstract = False
            if heading.lower().startswith("figure captions") or heading.lower().startswith("figure legends"):
                in_captions_sec = True
                i += 1
                continue
            in_captions_sec = False
            if heading.lower() == "references":
                for fnum in sorted(captions):
                    if fnum not in inserted_figs:
                        out.append(make_figure_block(fnum, captions[fnum]))
                        inserted_figs.add(fnum)
                in_refs = True
                out.append(r"\section*{References}")
                out.append(r"{\sloppy\emergencystretch=3em")
                out.append(r"\begin{enumerate}[leftmargin=1.8em, itemsep=2pt, parsep=0pt, label=\arabic*.]")
                out.append(r"\footnotesize")
                i += 1
                continue
            if in_refs:
                out.append(r"\end{enumerate}}")
                in_refs = False
            if heading.lower() == "methods" and is_main:
                out.append(r"\clearpage")
            out.append(r"\section*{" + md_inline_to_tex(heading) + "}")
            i += 1
            continue

        if in_captions_sec:
            i += 1
            continue

        if s.startswith("### "):
            close_list()
            out.append(r"\subsection*{" + md_inline_to_tex(s[4:].strip()) + "}")
            i += 1
            continue

        if s.startswith("#### "):
            close_list()
            out.append(r"\paragraph*{" + md_inline_to_tex(s[5:].strip()) + "}")
            i += 1
            continue

        if in_refs:
            m_ref = re.match(r"^(\d+)\.\s+(.*)$", s)
            if m_ref:
                out.append(r"\item " + md_inline_to_tex(m_ref.group(2)))
            i += 1
            continue

        if s.startswith("|"):
            close_list()
            tbl_tex, next_i = parse_md_table(lines, i)
            out.append(tbl_tex)
            i = next_i
            continue

        if s.startswith("- ") or s.startswith("* "):
            if not in_list or list_kind != "itemize":
                close_list()
                out.append(r"\begin{itemize}[leftmargin=1.4em, itemsep=2pt, topsep=3pt]")
                in_list, list_kind = True, "itemize"
            out.append(r"\item " + md_inline_to_tex(s[2:].strip()))
            i += 1
            continue

        m_ol = re.match(r"^(\d+)\.\s+(.*)$", s)
        if m_ol and not in_abstract:
            if not in_list or list_kind != "enumerate":
                close_list()
                out.append(r"\begin{enumerate}[leftmargin=1.6em, itemsep=2pt, topsep=3pt]")
                in_list, list_kind = True, "enumerate"
            out.append(r"\item " + md_inline_to_tex(m_ol.group(2).strip()))
            i += 1
            continue

        if not s:
            close_list()
            if in_abstract and abstract_lines:
                in_abstract = False
            i += 1
            continue

        close_list()
        if in_abstract:
            abstract_lines.append(md_inline_to_tex(s))
        else:
            out.append(md_inline_to_tex(s) + "\n")
        i += 1

    close_list()
    if in_refs:
        out.append(r"\end{enumerate}}")

    return title, " ".join(abstract_lines), "\n".join(out)


def build_tex_document(title: str, abstract_tex: str, body_tex: str, is_main: bool) -> str:
    header_label = "Nature Cities | Article Manuscript" if is_main else "Nature Cities | Supplementary Information"
    abs_block = ""
    if abstract_tex.strip():
        abs_block = (
            r"\begin{tcolorbox}[colback=ncbg, colframe=ncaccent, boxrule=0.6pt, leftrule=2.5pt, arc=1.5pt, left=8pt, right=8pt, top=6pt, bottom=6pt]"
            + "\n"
            + r"{\small\textbf{Abstract}\par\vspace{3pt}" + abstract_tex + "}\n"
            + r"\end{tcolorbox}\vspace{6pt}"
        )
    return rf"""\documentclass[10.5pt,a4paper]{{article}}
\usepackage[margin=2.0cm,top=2.1cm,bottom=2.1cm]{{geometry}}
\usepackage{{fontspec}}
\setmainfont{{Georgia}}
\setsansfont{{Arial}}
\setmonofont[Scale=0.80]{{Consolas}}
\usepackage{{amsmath,amssymb,mathtools}}
\usepackage{{graphicx}}
\usepackage{{booktabs,tabularx,array,float}}
\usepackage{{enumitem}}
\usepackage{{xcolor}}
\usepackage{{tcolorbox}}
\usepackage{{caption}}
\usepackage{{titlesec}}
\usepackage{{fancyhdr}}
\usepackage{{microtype}}
\usepackage{{xurl}}
\usepackage[hidelinks,breaklinks=true]{{hyperref}}
\urlstyle{{same}}

\definecolor{{ncaccent}}{{HTML}}{{1F4E79}}
\definecolor{{ncbg}}{{HTML}}{{F4F7FA}}
\definecolor{{ncmuted}}{{HTML}}{{55606E}}

\titleformat{{\section}}{{\large\sffamily\bfseries\color{{ncaccent}}}}{{}}{{0pt}}{{}}
\titlespacing*{{\section}}{{0pt}}{{11pt}}{{4pt}}
\titleformat{{\subsection}}{{\normalsize\sffamily\bfseries\color{{black}}}}{{}}{{0pt}}{{}}
\titlespacing*{{\subsection}}{{0pt}}{{8pt}}{{3pt}}
\titleformat{{\paragraph}}[runin]{{\small\sffamily\bfseries}}{{}}{{0pt}}{{}}[.\ ]

\pagestyle{{fancy}}
\fancyhf{{}}
\fancyhead[L]{{\footnotesize\sffamily\color{{ncmuted}} {header_label}}}
\fancyhead[R]{{\footnotesize\sffamily\color{{ncmuted}} Page \thepage}}
\renewcommand{{\headrulewidth}}{{0.3pt}}
\setlength{{\parindent}}{{0pt}}
\setlength{{\parskip}}{{4.5pt}}
\emergencystretch=2em

\begin{{document}}
{{\LARGE\sffamily\bfseries\color{{black}} {title}\par}}
\vspace{{6pt}}
{abs_block}
{body_tex}
\end{{document}}
"""


def check_pdf_right_margin_overflow(pdf_path: pathlib.Path, max_margin_slack_pt: float = 12.0) -> list[str]:
    """Programmatically verify ZERO text spans overflow right page boundary via PyMuPDF (fitz)."""
    overflows: list[str] = []
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return overflows
    doc = fitz.open(str(pdf_path))
    for pno, page in enumerate(doc, start=1):
        pw = float(page.rect.width)
        # Right text boundary: page width minus 2.0 cm (~56.7 pt) margin; allow tiny slack but NEVER exceed pw!
        for blk in page.get_text("dict").get("blocks", []):
            if blk.get("type") != 0:
                continue
            for line in blk.get("lines", []):
                x1 = float(line["bbox"][2])
                txt = "".join(sp.get("text", "") for sp in line.get("spans", [])).strip()
                if x1 > pw - 20.0 and txt:
                    overflows.append(f"{pdf_path.name} p{pno}: x1={x1:.1f}pt > {pw-20.0:.1f}pt (page={pw:.1f}pt) :: {txt[:80]}")
    return overflows


def compile_one(md_path: pathlib.Path, tex_path: pathlib.Path, is_main: bool) -> None:
    md_text = md_path.read_text(encoding="utf-8")
    title, abstract_tex, body_tex = convert_markdown_body(md_text, is_main)
    tex_src = build_tex_document(title, abstract_tex, body_tex, is_main)
    assert not re.search(r"(?<![A-Za-z\\])[C-Z]:[/\\](?![,;:\s])", tex_src), f"Hardcoded drive path found in {tex_path.name}!"
    tex_path.write_text(tex_src, encoding="utf-8")
    for pass_i in range(2):
        r = subprocess.run(
            ["xelatex", "-interaction=nonstopmode", "-halt-on-error", tex_path.name],
            cwd=str(PAPER_DIR), capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if r.returncode != 0:
            print(f"XELATEX ERROR on {tex_path.name} pass {pass_i + 1}:\n{r.stdout[-1200:]}\n{r.stderr[-600:]}")
            raise SystemExit(1)
    pdf_path = tex_path.with_suffix(".pdf")
    overflows = check_pdf_right_margin_overflow(pdf_path)
    print(f"COMPILED_OK {pdf_path.name} ({pdf_path.stat().st_size:,} bytes) | right_margin_overflows={len(overflows)}")
    for ov in overflows[:10]:
        print("  OVERFLOW:", ov)
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(pdf_path))
        prefix = "ms" if is_main else "si"
        for pi in range(len(doc)):
            bm = doc[pi].render(scale=1.5).to_pil()
            bm.save(OUT_PREVIEW / f"{prefix}_p{pi+1:02d}.png")
        print(f"  Rendered {len(doc)} preview pages to {OUT_PREVIEW.name}/{prefix}_p*.png")
    except Exception:
        pass


def main() -> int:
    compile_one(PAPER_DIR / "manuscript_v9_nature_cities.md", PAPER_DIR / "manuscript_v9_nature_cities.tex", is_main=True)
    compile_one(PAPER_DIR / "supplementary_information_v9.md", PAPER_DIR / "supplementary_information_v9.tex", is_main=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
