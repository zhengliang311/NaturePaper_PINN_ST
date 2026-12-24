#!/usr/bin/env python3
"""Compile Nature Cities v27.0 Primary-Arena-First Manuscript & Curated SI PDFs via XeLaTeX.

Enhancements in v27:
  - Compiles `manuscript_v27_nature_cities` (5 Main Figures + Table 1) strictly against
    `figures_v27/` (hard-asserts zero `figures_v17..v26` leakage).
  - Compiles `supplementary_information_v27` (Page 1 Executive Evidence Dossier + Tables S1–S11 +
    unified Algorithms S1–S2 + embedded vector `Extended Data Fig. 1`, `Extended Data Fig. 2`,
    and `Supplementary Fig. S1`).
  - Verifies vector embedding of all 3 SI/ED figures, zero literal \\textbackslash, zero placeholder
    tokens, zero right-margin overflows (strict x1 <= 544 pt), and zero sparse interior pages.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PAPER_DIR = ROOT / "paper"
PREVIEW_DIR = PAPER_DIR / "pdf_preview_v27"

sys.path.insert(0, str(ROOT / "scripts/paper_v9"))
sys.path.insert(0, str(ROOT / "scripts/paper_v27"))
import build_nature_v9_pdfs as v9pdf  # noqa: E402
import si_algorithms_v27 as sialgo  # noqa: E402


def _extract_si_fig_blocks(md_text: str) -> tuple[str, dict[str, tuple[str, str]]]:
    blocks: dict[str, tuple[str, str]] = {}
    pat = re.compile(
        r"!\[(EDFig\d+|FigS[^\]]+)\]\((figures_v27/[^\)]+\.pdf)\)\s*\n"
        r"(\*\*(?:Extended Data|Supplementary) Fig(?:ure|\.)[^\n]+)"
    )

    def _repl(m: re.Match) -> str:
        tok = f"SIFIGTOKEN{len(blocks)}END"
        blocks[tok] = (m.group(2).strip(), m.group(3).strip())
        return f"\n{tok}\n"

    return pat.sub(_repl, md_text), blocks


def _si_algo_latex_map() -> dict[str, str]:
    """Single canonical source shared with build_si_v27.py (zero MD/TeX drift)."""
    return {
        "S1": sialgo.render_algorithm_s1_latex(),
        "S2": sialgo.render_algorithm_s2_latex(),
    }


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


def check_strict_right_overflows(pdf_path: pathlib.Path, max_x1: float = 544.0) -> list[tuple[int, float, str]]:
    import fitz
    doc = fitz.open(str(pdf_path))
    ovs: list[tuple[int, float, str]] = []
    for pi, pg in enumerate(doc):
        for b in pg.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                for sp in ln.get("spans", []):
                    x1 = float(sp["bbox"][2])
                    txt = sp["text"].strip()
                    if txt and x1 > max_x1:
                        ovs.append((pi + 1, round(x1, 2), txt[:60]))
    return ovs


def compile_v27(
    md_path: pathlib.Path,
    tex_path: pathlib.Path,
    is_main: bool,
    render_previews: bool,
) -> tuple[int, int]:
    v9pdf.FIGURE_REL_PATHS = {i: f"figures_v27/Fig{i}.pdf" for i in range(1, 6)}
    md_text = md_path.read_text(encoding="utf-8")
    assert "[@" not in md_text, f"Unresolved [@key] citation token in {md_path.name}!"

    si_blocks: dict[str, tuple[str, str]] = {}
    algo_blocks: dict[str, str] = {}
    if not is_main:
        md_text, si_blocks = _extract_si_fig_blocks(md_text)
        assert len(si_blocks) == 3, f"Expected 3 SI/ED figures (EDFig1, EDFig2, FigS1), found {len(si_blocks)} in {md_path.name}!"
        md_text, algo_blocks = _extract_si_algo_blocks(md_text)
        assert len(algo_blocks) == 2, f"Expected 2 SI algorithm blocks, found {len(algo_blocks)}!"

    title, abstract_tex, body_tex = v9pdf.convert_markdown_body(md_text, is_main)

    if is_main:
        body_tex = body_tex.replace(
            r"\section*{Results}",
            r"\myneedspace{12\baselineskip}" "\n" r"\section*{Results}",
            1,
        )
        body_tex = re.sub(
            r"\\clearpage\s*\n\s*(\\section\*\{Methods\})",
            r"\n\\myneedspace{12\\baselineskip}\n\\vspace{6pt}\n\\hrule height 0.4pt\n\\vspace{4pt}\n\1",
            body_tex,
        )
        body_tex = body_tex.replace(r"\begin{figure}[H]", r"\begin{figure}[htbp]")
        body_tex = re.sub(r"(\\textbf\{Table [12]\s*\|)", r"\\clearpage\n\1", body_tex)
        m_t1 = re.search(r"(\\textbf\{Table 1\s*\|.*?\\end\{table\})", body_tex, flags=re.S)
        if m_t1:
            bt1 = re.sub(r"\\renewcommand\{\\arraystretch\}\{[0-9.]+\}", r"\\renewcommand{\\arraystretch}{1.07}", m_t1.group(1))
            body_tex = body_tex[:m_t1.start()] + bt1 + body_tex[m_t1.end():]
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
            r"(\\(?:sub)?subsection\*\{Table S\d+[a-z]?)",
            r"\\myneedspace{24\\baselineskip}\n\1",
            body_tex,
        )
        for forced_tbl in ("S4a", "S11"):
            body_tex = re.sub(
                r"\\myneedspace\{24\\baselineskip\}\s*\n(\\(?:sub)?subsection\*\{Table " + forced_tbl + r"\b)",
                r"\\clearpage\n\1",
                body_tex,
            )
        m_s2a = re.search(
            r"(\\(?:sub)?subsection\*\{Table S2a\b.*?\\end\{table\})",
            body_tex,
            flags=re.S,
        )
        if m_s2a:
            b2 = re.sub(r"\\setlength\{\\tabcolsep\}\{[0-9.]+pt\}", r"\\setlength{\\tabcolsep}{2.4pt}", m_s2a.group(1))
            body_tex = body_tex[:m_s2a.start()] + b2 + body_tex[m_s2a.end():]
        body_tex = re.sub(
            r"(\\section\*\{Section [34]:)",
            r"\\clearpage\n\1",
            body_tex,
        )
        body_tex = re.sub(
            r"(\\section\*\{Section 2:)",
            r"\\myneedspace{20\\baselineskip}\n\1",
            body_tex,
        )
        m_dos = re.search(
            r"(\\section\*\{Executive evidence dossier.*?\\begin\{tabularx\}\{\\textwidth\}\{)[^\n]+(\})",
            body_tex,
            flags=re.S,
        )
        if m_dos:
            body_tex = (
                body_tex[:m_dos.start(1)]
                + m_dos.group(1)
                + r"@{}>{\raggedright\arraybackslash}p{0.18\textwidth} >{\raggedright\arraybackslash}p{0.44\textwidth} >{\raggedright\arraybackslash}p{0.11\textwidth} >{\raggedright\arraybackslash}p{0.14\textwidth} >{\raggedright\arraybackslash}X@{}"
                + m_dos.group(2)
                + body_tex[m_dos.end(2):]
            )
        for compact_tbl in ("S4b", "S11"):
            m_ct = re.search(
                r"(\\(?:sub)?subsection\*\{Table " + compact_tbl + r"\b.*?\\end\{table\})",
                body_tex,
                flags=re.S,
            )
            if m_ct:
                bct = re.sub(r"\\renewcommand\{\\arraystretch\}\{[0-9.]+\}", r"\\renewcommand{\\arraystretch}{1.05}", m_ct.group(1))
                body_tex = body_tex[:m_ct.start()] + bct + body_tex[m_ct.end():]
        m_s11 = re.search(
            r"(\\(?:sub)?subsection\*\{Table S11\b.*?\\begin\{tabularx\}\{\\textwidth\}\{)[^\n]+(\})",
            body_tex,
            flags=re.S,
        )
        if m_s11:
            body_tex = (
                body_tex[:m_s11.start(1)]
                + m_s11.group(1)
                + r"@{}>{\raggedright\arraybackslash}X l r c c c@{}"
                + m_s11.group(2)
                + body_tex[m_s11.end(2):]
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
    for stale_ver in ("v17", "v18", "v19", "v20", "v21", "v22", "v23", "v24", "v25", "v26"):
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
    ovs = check_strict_right_overflows(pdf_path, max_x1=544.0)
    sparse = check_pdf_sparse_pages(pdf_path)
    if not is_main:
        full_si_txt = "\n".join(pg.get_text("text") for pg in doc)
        assert "SIFIG:" not in full_si_txt and "SIFIGTOKEN" not in full_si_txt, "Placeholder leaked into SI PDF!"
        assert "ALGO_BLOCK" not in full_si_txt and "ALGOBLOCKTOKEN" not in full_si_txt, "Algorithm placeholder leaked into SI PDF!"
        for tag, must_have in (
            ("Extended Data Fig. 1 |", "Barcelona"),
            ("Extended Data Fig. 2 |", "California"),
            ("Supplementary Fig. S1 |", "Salt Lake City"),
        ):
            pages = [
                (pi + 1, len(doc[pi].get_drawings()), len(doc[pi].get_images()))
                for pi in range(n_pages)
                if tag in doc[pi].get_text("text")
            ]
            assert pages and (pages[0][1] > 100 or pages[0][2] > 0), f"{tag} graphical object missing! {pages}"
            ptxt = doc[pages[0][0] - 1].get_text("text")
            assert must_have in ptxt, f"Expected label '{must_have}' missing on {tag} page!"
            print(f"  Verified {tag} embedded on SI page {pages[0][0]} (drawings={pages[0][1]}, images={pages[0][2]})")
    print(
        f"COMPILED_OK {pdf_path.name} ({n_pages} pp, {pdf_path.stat().st_size:,} B) | "
        f"strict_right_overflows={len(ovs)} | sparse_interior={sparse}"
    )
    if ovs:
        for ov in ovs[:8]:
            print("  OVERFLOW:", ov)
    if render_previews:
        PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
        prefix = "ms" if is_main else "si"
        for old_png in PREVIEW_DIR.glob(f"{prefix}_p*.png"):
            old_png.unlink()
        for i, pg in enumerate(doc):
            pix = pg.get_pixmap(dpi=150)
            pix.save(str(PREVIEW_DIR / f"{prefix}_p{i + 1:02d}.png"))
        print(f"  Rendered {n_pages} preview pages to {PREVIEW_DIR.name}/{prefix}_p*.png")
    return n_pages, len(ovs)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--render-previews", action="store_true")
    args = ap.parse_args()
    _, ov1 = compile_v27(
        PAPER_DIR / "manuscript_v27_nature_cities.md",
        PAPER_DIR / "manuscript_v27_nature_cities.tex",
        True,
        args.render_previews,
    )
    _, ov2 = compile_v27(
        PAPER_DIR / "supplementary_information_v27.md",
        PAPER_DIR / "supplementary_information_v27.tex",
        False,
        args.render_previews,
    )
    return 0 if (ov1 == 0 and ov2 == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
