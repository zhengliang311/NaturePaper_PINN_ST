#!/usr/bin/env python3
r"""Compile Nature Cities v14.0 Manuscript (6 main figures + 2 tables = 8 display items)
and Supplementary Information (including Supplementary Fig. S1 `figures_v14/FigS1_osm40.pdf`)
into overflow-free, well-balanced XeLaTeX PDFs with page-break gluing for Tables and Algorithms."""

from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/paper_v9"))
import build_nature_v9_pdfs as v9pdf  # noqa: E402

PAPER_DIR = ROOT / "paper"
OUT_PREVIEW = PAPER_DIR / "pdf_preview_v14"


def _extract_si_fig_blocks(md_text: str) -> tuple[str, dict[str, tuple[str, str]]]:
    """Replace `<!-- SIFIG:S1|figures_v14/FigS1_osm40.pdf -->` + caption line with safe tokens."""
    lines = md_text.splitlines()
    out: list[str] = []
    blocks: dict[str, tuple[str, str]] = {}
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        m = re.match(r"^<!--\s*SIFIG:(S\d+)\|([^\s>]+)\s*-->$", s)
        if m:
            fid, rel_pdf = m.group(1), m.group(2)
            i += 1
            while i < len(lines) and not lines[i].strip():
                i += 1
            cap_md = ""
            if i < len(lines) and lines[i].strip().startswith(f"**Supplementary Fig. {fid}"):
                cap_md = lines[i].strip()
                i += 1
            tok = f"SIFIGPLACEHOLDER{fid}TOKEN"
            blocks[tok] = (rel_pdf, cap_md)
            out.append(tok)
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out) + "\n", blocks


def check_pdf_sparse_pages(pdf_path: pathlib.Path, min_chars: int = 220) -> list[tuple[int, int]]:
    """Flag interior pages (excluding final page) with very low character count."""
    import fitz
    doc = fitz.open(str(pdf_path))
    sparse: list[tuple[int, int]] = []
    for pi in range(len(doc) - 1):
        txt = re.sub(r"\s+", " ", doc[pi].get_text("text")).strip()
        has_draw = len(doc[pi].get_images()) > 0 or len(doc[pi].get_drawings()) > 40
        if len(txt) < min_chars and not has_draw:
            sparse.append((pi + 1, len(txt)))
    return sparse


def compile_v14(
    md_path: pathlib.Path,
    tex_path: pathlib.Path,
    is_main: bool,
    render_previews: bool,
) -> tuple[int, int]:
    v9pdf.FIGURE_REL_PATHS = {i: f"figures_v14/Fig{i}.pdf" for i in range(1, 7)}
    md_text = md_path.read_text(encoding="utf-8")
    assert "[@" not in md_text, f"Unresolved [@key] citation token in {md_path.name}!"

    si_blocks: dict[str, tuple[str, str]] = {}
    if not is_main:
        md_text, si_blocks = _extract_si_fig_blocks(md_text)

    title, abstract_tex, body_tex = v9pdf.convert_markdown_body(md_text, is_main)

    if is_main:
        # Remove forced \clearpage immediately before Methods so Discussion flows cleanly
        body_tex = re.sub(
            r"\\clearpage\s*\n\s*(\\section\*\{Methods\})",
            r"\n\\vspace{6pt}\n\\hrule height 0.4pt\n\\vspace{4pt}\n\1",
            body_tex,
        )
        body_tex = body_tex.replace(r"\begin{figure}[H]", r"\begin{figure}[htbp]")
        # Keep Table 1 / Table 2 captions attached to their tabular bodies
        body_tex = re.sub(r"(\\textbf\{Table [12]\s*\|)", r"\\myneedspace{20\\baselineskip}\n\1", body_tex)
    else:
        # Keep SI Table S* headings AND intro captions attached to their tabular bodies
        body_tex = re.sub(
            r"(\\(?:sub)?subsection\*\{Table S\d+)",
            r"\\myneedspace{18\\baselineskip}\n\1",
            body_tex,
        )
        # Keep Table S7a+S7b together cleanly on one page
        body_tex = re.sub(
            r"\\myneedspace\{18\\baselineskip\}\s*\n(\\(?:sub)?subsection\*\{Table S7a\b)",
            r"\\clearpage\n\1",
            body_tex,
        )
        # Keep 40-row Table S5 compact enough so heading + caption + all 40 rows share one page
        m_s5 = re.search(
            r"(\\(?:sub)?subsection\*\{Table S5\b.*?\\end\{table\})",
            body_tex,
            flags=re.S,
        )
        if m_s5:
            blk = re.sub(
                r"\\renewcommand\{\\arraystretch\}\{[0-9.]+\}",
                r"\\renewcommand{\\arraystretch}{0.76}",
                m_s5.group(1),
            )
            blk = blk.replace(
                r"\begin{table}[H]",
                r"\begin{table}[H]\vspace{-6pt}\renewcommand{\arraystretch}{0.76}\fontsize{6.2}{7.2}\selectfont",
                1,
            )
            compact_blk = "\\clearpage\n" + blk
            body_tex = body_tex[:m_s5.start(1)] + compact_blk + body_tex[m_s5.end(1):]
        body_tex = re.sub(
            r"(?m)^(\\textbf\{Table S\d+[a-z]?\s*[\|—:])",
            r"\\myneedspace{15\\baselineskip}\n\1",
            body_tex,
        )
        # Keep SI Algorithm S1/S2/S3 headings glued to their fenced code block (fixes Algorithm S2 split)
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
    assert not re.search(r"(?<![A-Za-z\\])[C-Z]:[/\\](?![,;:\s])", tex_src), f"Hardcoded drive path in {tex_path.name}!"
    assert "![Fig" not in tex_src, f"Raw markdown image token leaked into {tex_path.name}!"
    assert r"\textbackslash" not in tex_src, f"Stray literal backslash leaked into {tex_path.name}!"
    tex_path.write_text(tex_src, encoding="utf-8")

    for pass_i in range(2):
        r = subprocess.run(
            ["xelatex", "-interaction=nonstopmode", "-halt-on-error", tex_path.name],
            cwd=str(PAPER_DIR), capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if r.returncode != 0:
            print(f"XELATEX ERROR on {tex_path.name} pass {pass_i + 1}:\n{r.stdout[-1400:]}\n{r.stderr[-600:]}")
            raise SystemExit(1)

    pdf_path = tex_path.with_suffix(".pdf")
    overflows = v9pdf.check_pdf_right_margin_overflow(pdf_path)
    sparse = check_pdf_sparse_pages(pdf_path)
    import fitz
    n_pp = len(fitz.open(str(pdf_path)))
    print(
        f"COMPILED_OK {pdf_path.name} ({n_pp} pp, {pdf_path.stat().st_size:,} B) | "
        f"right_overflows={len(overflows)} | sparse_interior={sparse}"
    )
    for ov in overflows[:12]:
        print("  OVERFLOW:", ov)

    for ext in (".aux", ".log", ".out"):
        ap = tex_path.with_suffix(ext)
        if ap.exists():
            ap.unlink()

    if render_previews:
        OUT_PREVIEW.mkdir(parents=True, exist_ok=True)
        doc = fitz.open(str(pdf_path))
        prefix = "ms" if is_main else "si"
        for pi in range(len(doc)):
            doc[pi].get_pixmap(dpi=130).save(str(OUT_PREVIEW / f"{prefix}_p{pi+1:02d}.png"))
        print(f"  Rendered {len(doc)} preview pages to {OUT_PREVIEW.name}/{prefix}_p*.png")

    return len(overflows), len(sparse)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--render-previews", action="store_true")
    args = ap.parse_args()
    ov1, sp1 = compile_v14(
        PAPER_DIR / "manuscript_v14_nature_cities.md",
        PAPER_DIR / "manuscript_v14_nature_cities.tex",
        is_main=True,
        render_previews=args.render_previews,
    )
    ov2, sp2 = compile_v14(
        PAPER_DIR / "supplementary_information_v14.md",
        PAPER_DIR / "supplementary_information_v14.tex",
        is_main=False,
        render_previews=args.render_previews,
    )
    if ov1 + ov2 > 0:
        print(f"FAIL: {ov1 + ov2} right-margin overflow(s) detected!")
        return 1
    if sp1 + sp2 > 0:
        print(f"WARNING: {sp1 + sp2} sparse interior page(s) detected — inspect rendered previews!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
