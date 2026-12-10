#!/usr/bin/env python3
"""Compile v15.0 Nature Cities manuscript (6 figs + 2 tables) and SI PDFs cleanly via XeLaTeX.

Enhancements over v14:
  - Glues Table S13, Table S14, Table S15 headings/captions to their tabular bodies (Astra G09)
  - Keeps 40-row Table S5 compact on one single page and Table S7a + S7b cleanly grouped
  - Verifies zero literal `\textbackslash`, zero right-margin overflows, and zero sparse interior pages
"""

from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PAPER_DIR = ROOT / "paper"
PREVIEW_DIR = PAPER_DIR / "pdf_preview_v15"

sys.path.insert(0, str(ROOT / "scripts/paper_v9"))
import build_nature_v9_pdfs as v9pdf  # noqa: E402


def _extract_si_fig_blocks(md_text: str) -> tuple[str, dict[str, tuple[str, str]]]:
    blocks: dict[str, tuple[str, str]] = {}
    pat = re.compile(r"!\[(FigS[^\]]+)\]\((figures_v15/[^\)]+\.pdf)\)\s*\n(\*\*Supplementary Figure[^\n]+)")

    def _repl(m: re.Match) -> str:
        tok = f"SIFIGTOKEN{len(blocks)}END"
        blocks[tok] = (m.group(2).strip(), m.group(3).strip())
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


def compile_v15(
    md_path: pathlib.Path,
    tex_path: pathlib.Path,
    is_main: bool,
    render_previews: bool,
) -> tuple[int, int]:
    v9pdf.FIGURE_REL_PATHS = {i: f"figures_v15/Fig{i}.pdf" for i in range(1, 7)}
    md_text = md_path.read_text(encoding="utf-8")
    assert "[@" not in md_text, f"Unresolved [@key] citation token in {md_path.name}!"

    si_blocks: dict[str, tuple[str, str]] = {}
    if not is_main:
        md_text, si_blocks = _extract_si_fig_blocks(md_text)

    title, abstract_tex, body_tex = v9pdf.convert_markdown_body(md_text, is_main)

    if is_main:
        body_tex = re.sub(
            r"\\clearpage\s*\n\s*(\\section\*\{Methods\})",
            r"\n\\vspace{6pt}\n\\hrule height 0.4pt\n\\vspace{4pt}\n\1",
            body_tex,
        )
        body_tex = body_tex.replace(r"\begin{figure}[H]", r"\begin{figure}[htbp]")
        body_tex = re.sub(r"(\\textbf\{Table [12]\s*\|)", r"\\myneedspace{20\\baselineskip}\n\1", body_tex)
    else:
        body_tex = re.sub(
            r"(\\(?:sub)?subsection\*\{Table S\d+)",
            r"\\myneedspace{22\\baselineskip}\n\1",
            body_tex,
        )
        # Glue Table S7a, S7b, S13, S14, S15 cleanly to their tabular bodies (zero orphan captions!)
        for tbl_id in ("7a", "7b", "13", "14", "15"):
            body_tex = re.sub(
                r"\\myneedspace\{22\\baselineskip\}\s*\n(\\(?:sub)?subsection\*\{Table S" + tbl_id + r"\b)",
                r"\\clearpage\n\1",
                body_tex,
            )
        # Keep 40-row Table S5 and multi-stratum Table S17a compact so heading + caption + all rows share one page
        for compact_tbl, astr, fsz, ld in (("S5", "0.76", "6.2", "7.2"), ("S17a", "0.68", "5.9", "6.8")):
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
                blk = blk.replace(
                    r"\begin{table}[H]",
                    r"\begin{table}[H]\vspace{-6pt}\renewcommand{\arraystretch}{" + astr + r"}\fontsize{" + fsz + "}{" + ld + r"}\selectfont",
                    1,
                )
                body_tex = body_tex[:m_ct.start()] + "\\clearpage\n" + blk + body_tex[m_ct.end():]

        body_tex = re.sub(
            r"(?m)^(\\textbf\{Table S\d+[a-z]?\s*[\|—:])",
            r"\\myneedspace{16\\baselineskip}\n\1",
            body_tex,
        )
        body_tex = re.sub(
            r"(\\(?:sub)?subsection\*\{Algorithm S\d+)",
            r"\\myneedspace{22\\baselineskip}\n\1",
            body_tex,
        )
        body_tex = re.sub(
            r"(?m)^(\\textbf\{Algorithm S\d+)",
            r"\\myneedspace{22\\baselineskip}\n\1",
            body_tex,
        )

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
    need_macro = (
        r"\makeatletter" "\n"
        r"\newcommand{\myneedspace}[1]{\par\penalty-100\begingroup\setlength{\dimen@}{#1}"
        r"\dimen@ii\pagegoal\advance\dimen@ii-\pagetotal"
        r"\ifdim\dimen@ii<\dimen@\ifdim\dimen@ii>0pt\vfil\break\fi\fi\endgroup}" "\n"
        r"\makeatother" "\n"
        r"\begin{document}"
    )
    tex_src = tex_src.replace(r"\begin{document}", need_macro, 1)
    assert r"\textbackslash" not in tex_src, f"Literal \\textbackslash detected in {tex_path.name}!"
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
    _, ov1 = compile_v15(
        PAPER_DIR / "manuscript_v15_nature_cities.md",
        PAPER_DIR / "manuscript_v15_nature_cities.tex",
        True,
        args.render_previews,
    )
    _, ov2 = compile_v15(
        PAPER_DIR / "supplementary_information_v15.md",
        PAPER_DIR / "supplementary_information_v15.tex",
        False,
        args.render_previews,
    )
    return 0 if (ov1 == 0 and ov2 == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
