#!/usr/bin/env python3
r"""Compile Nature Cities v12.0 Manuscript (5 main figures) and Supplementary Information
(including Supplementary Fig. S1 `figures_v12/FigS1_osm40.pdf`) into overflow-free XeLaTeX PDFs."""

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
OUT_PREVIEW = PAPER_DIR / "pdf_preview_v12"


def _extract_si_fig_blocks(md_text: str) -> tuple[str, dict[str, tuple[str, str]]]:
    """Replace `<!-- SIFIG:S1|figures_v12/FigS1_osm40.pdf -->` + following caption line with safe tokens."""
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


def compile_v12(md_path: pathlib.Path, tex_path: pathlib.Path, is_main: bool, render_previews: bool) -> int:
    v9pdf.FIGURE_REL_PATHS = {i: f"figures_v12/Fig{i}.pdf" for i in range(1, 6)}
    md_text = md_path.read_text(encoding="utf-8")
    assert "[@" not in md_text, f"Unresolved [@key] citation token in {md_path.name}!"

    si_blocks: dict[str, tuple[str, str]] = {}
    if not is_main:
        md_text, si_blocks = _extract_si_fig_blocks(md_text)

    title, abstract_tex, body_tex = v9pdf.convert_markdown_body(md_text, is_main)

    for tok, (rel_pdf, cap_md) in si_blocks.items():
        cap_tex = v9pdf.md_inline_to_tex(cap_md)
        fig_tex = "\n".join([
            r"\begin{figure}[H]",
            r"\centering",
            r"\includegraphics[width=\textwidth]{" + rel_pdf + "}",
            r"\vspace{-4pt}",
            r"\caption*{\footnotesize " + cap_tex + "}",
            r"\end{figure}",
        ])
        assert tok in body_tex, f"Missing SI figure placeholder {tok} after conversion!"
        body_tex = body_tex.replace(tok, fig_tex)

    tex_src = v9pdf.build_tex_document(title, abstract_tex, body_tex, is_main)
    assert not re.search(r"(?<![A-Za-z\\])[C-Z]:[/\\](?![,;:\s])", tex_src), f"Hardcoded drive path in {tex_path.name}!"
    assert "![Fig" not in tex_src, f"Raw markdown image token leaked into {tex_path.name}!"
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
    print(f"COMPILED_OK {pdf_path.name} ({pdf_path.stat().st_size:,} bytes) | right_margin_overflows={len(overflows)}")
    for ov in overflows[:12]:
        print("  OVERFLOW:", ov)

    for ext in (".aux", ".log", ".out"):
        ap = tex_path.with_suffix(ext)
        if ap.exists():
            ap.unlink()

    if render_previews:
        OUT_PREVIEW.mkdir(parents=True, exist_ok=True)
        import fitz
        doc = fitz.open(str(pdf_path))
        prefix = "ms" if is_main else "si"
        for pi in range(len(doc)):
            doc[pi].get_pixmap(dpi=135).save(str(OUT_PREVIEW / f"{prefix}_p{pi+1:02d}.png"))
        print(f"  Rendered {len(doc)} preview pages to {OUT_PREVIEW.name}/{prefix}_p*.png")

    return len(overflows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--render-previews", action="store_true")
    args = ap.parse_args()
    ov1 = compile_v12(
        PAPER_DIR / "manuscript_v12_nature_cities.md",
        PAPER_DIR / "manuscript_v12_nature_cities.tex",
        is_main=True,
        render_previews=args.render_previews,
    )
    ov2 = compile_v12(
        PAPER_DIR / "supplementary_information_v12.md",
        PAPER_DIR / "supplementary_information_v12.tex",
        is_main=False,
        render_previews=args.render_previews,
    )
    if ov1 + ov2 > 0:
        print(f"FAIL: {ov1 + ov2} right-margin overflow(s) detected!")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
