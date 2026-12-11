#!/usr/bin/env python3
"""v17.0 Deterministic Offline Rebuild Check (Full Repository Checkout Scope).

Explicit scope boundary (per Astra v16 review §6.3):
  - Verifies deterministic offline regeneration of all v17.0 manuscript, SI, bibliography,
    figure, and Source Data deliverables from a complete repository checkout containing
    frozen v8..v16 evidence JSONs, prior scripts referenced by cumulative contract tests
    (test_v10..test_v17), and the local Natural Earth 110-m land basemap.
  - Does NOT claim that a narrow file subset alone reproduces raw SUMO runs or upstream
    empirical archives; raw SUMO regeneration requires SUMO 1.25.0 + OSM/scenario inputs.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import fitz

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "artifacts/remote_evidence/v17_closure_20261210/manifests"
OUT_JSON = OUT_DIR / "v17_reproduction_verification_receipt.json"

TEXT_AND_DATA_TARGETS = [
    "paper/v17_verified_bibliography.json",
    "docs/audits/v17_bibliography_verification_archive.md",
    "paper/manuscript_v17_nature_cities.md",
    "paper/manuscript_v17_nature_cities.tex",
    "paper/supplementary_information_v17.md",
    "paper/supplementary_information_v17.tex",
    "paper/source_data_v17/plotted_series_manifest.json",
    "paper/source_data_v17/Source_Data_Dictionary.csv",
    "paper/source_data_v17/Source_Data_Fig1.csv",
    "paper/source_data_v17/Source_Data_Fig2.csv",
    "paper/source_data_v17/Source_Data_Fig3.csv",
    "paper/source_data_v17/Source_Data_Fig4.csv",
    "paper/source_data_v17/Source_Data_Fig5.csv",
    "paper/source_data_v17/Source_Data_Fig6.csv",
    "paper/source_data_v17/Source_Data_FigS1_osm40.csv",
]

PNG_TARGETS = [
    "paper/figures_v17/Fig1.png",
    "paper/figures_v17/Fig2.png",
    "paper/figures_v17/Fig3.png",
    "paper/figures_v17/Fig4.png",
    "paper/figures_v17/Fig5.png",
    "paper/figures_v17/Fig6.png",
    "paper/figures_v17/FigS1_osm40.png",
]

PDF_TARGETS = [
    "paper/manuscript_v17_nature_cities.pdf",
    "paper/supplementary_information_v17.pdf",
]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def pdf_content_fingerprint(p: Path) -> dict[str, object]:
    doc = fitz.open(str(p))
    pages = len(doc)
    txt = "\n---PAGE---\n".join(pg.get_text("text") for pg in doc)
    drawings_per_page = [len(pg.get_drawings()) for pg in doc]
    doc.close()
    return {
        "pages": pages,
        "text_sha256": hashlib.sha256(txt.encode("utf-8")).hexdigest(),
        "drawings_total": sum(drawings_per_page),
    }


def main() -> int:
    before_text = {rel: sha256_file(ROOT / rel) for rel in TEXT_AND_DATA_TARGETS}
    before_png = {rel: sha256_file(ROOT / rel) for rel in PNG_TARGETS}
    before_pdf = {rel: pdf_content_fingerprint(ROOT / rel) for rel in PDF_TARGETS}

    steps = [
        [sys.executable, "scripts/paper_v17/build_v17_bibliography_and_archive.py"],
        [sys.executable, "scripts/paper_v17/generate_nature_v17_figures.py"],
        [sys.executable, "scripts/paper_v17/build_si_v17.py"],
        [sys.executable, "scripts/paper_v17/build_manuscript_v17.py"],
        [sys.executable, "scripts/paper_v17/build_nature_v17_pdfs.py"],
        [sys.executable, "scripts/paper_v17/verify_v17_scientific_integrity.py"],
    ]
    step_logs = []
    for cmd in steps:
        r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
        step_logs.append({"cmd": " ".join(cmd[1:]), "returncode": r.returncode})
        if r.returncode != 0:
            print(f"[ERROR] Step failed: {cmd}\n{r.stdout}\n{r.stderr}")
            return 1

    after_text = {rel: sha256_file(ROOT / rel) for rel in TEXT_AND_DATA_TARGETS}
    after_png = {rel: sha256_file(ROOT / rel) for rel in PNG_TARGETS}
    after_pdf = {rel: pdf_content_fingerprint(ROOT / rel) for rel in PDF_TARGETS}

    text_matches = sum(1 for k in TEXT_AND_DATA_TARGETS if before_text[k] == after_text[k])
    png_matches = sum(1 for k in PNG_TARGETS if before_png[k] == after_png[k])
    pdf_matches = sum(1 for k in PDF_TARGETS if before_pdf[k] == after_pdf[k])

    receipt = {
        "schema": "v17_offline_reproduction_receipt",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "scope_note": (
            "Full repository checkout offline rebuild of all v17.0 manuscript, SI, bibliography, "
            "figure, and Source Data outputs from frozen v8..v16 evidence JSONs; zero new SUMO/HPC simulations."
        ),
        "steps": step_logs,
        "text_and_csv_byte_identical": f"{text_matches}/{len(TEXT_AND_DATA_TARGETS)}",
        "png_byte_identical": f"{png_matches}/{len(PNG_TARGETS)}",
        "pdf_text_and_layout_identical": f"{pdf_matches}/{len(PDF_TARGETS)}",
        "text_and_csv_sha256": after_text,
        "png_sha256": after_png,
        "pdf_fingerprints": after_pdf,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[REBUILD] text/csv={receipt['text_and_csv_byte_identical']} | "
        f"png={receipt['png_byte_identical']} | pdf={receipt['pdf_text_and_layout_identical']}"
    )
    if text_matches != len(TEXT_AND_DATA_TARGETS) or png_matches != len(PNG_TARGETS) or pdf_matches != len(PDF_TARGETS):
        for k in TEXT_AND_DATA_TARGETS:
            if before_text[k] != after_text[k]:
                print("  DIFF text:", k)
        for k in PNG_TARGETS:
            if before_png[k] != after_png[k]:
                print("  DIFF png:", k)
        for k in PDF_TARGETS:
            if before_pdf[k] != after_pdf[k]:
                print("  DIFF pdf:", k, before_pdf[k], after_pdf[k])
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
