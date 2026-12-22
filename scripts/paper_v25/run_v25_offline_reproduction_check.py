#!/usr/bin/env python3
"""v25.0 Deterministic Offline Rebuild Check (Full Repository Checkout Scope)."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import fitz

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "artifacts/remote_evidence/v25_closure_20261219/manifests"
OUT_JSON = OUT_DIR / "v25_reproduction_verification_receipt.json"

TEXT_AND_DATA_TARGETS = [
    "paper/v25_verified_bibliography.json",
    "docs/audits/v25_bibliography_verification_archive.md",
    "paper/manuscript_v25_nature_cities.md",
    "paper/manuscript_v25_nature_cities.tex",
    "paper/supplementary_information_v25.md",
    "paper/supplementary_information_v25.tex",
    "paper/source_data_v25/plotted_series_manifest.json",
    "paper/source_data_v25/Source_Data_Dictionary.csv",
    "paper/source_data_v25/Source_Data_Fig1.csv",
    "paper/source_data_v25/Source_Data_Fig2.csv",
    "paper/source_data_v25/Source_Data_Fig3.csv",
    "paper/source_data_v25/Source_Data_Fig4.csv",
    "paper/source_data_v25/Source_Data_Fig5.csv",
    "paper/source_data_v25/Source_Data_Fig6.csv",
    "paper/source_data_v25/Source_Data_FigS1_osm40.csv",
]

PNG_TARGETS = [
    "paper/figures_v25/Fig1.png",
    "paper/figures_v25/Fig2.png",
    "paper/figures_v25/Fig3.png",
    "paper/figures_v25/Fig4.png",
    "paper/figures_v25/Fig5.png",
    "paper/figures_v25/Fig6.png",
    "paper/figures_v25/FigS1_osm40.png",
]

PDF_TARGETS = [
    "paper/manuscript_v25_nature_cities.pdf",
    "paper/supplementary_information_v25.pdf",
]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def pdf_text_page_and_drawing_count_fingerprint(p: Path) -> dict[str, object]:
    doc = fitz.open(str(p))
    pages = len(doc)
    txt = "\n---PAGE---\n".join(pg.get_text("text") for pg in doc)
    drawings_per_page = [len(pg.get_drawings()) for pg in doc]
    doc.close()
    return {
        "pages": pages,
        "extracted_text_sha256": hashlib.sha256(txt.encode("utf-8")).hexdigest(),
        "drawings_total": sum(drawings_per_page),
    }


def main() -> int:
    before_text = {rel: sha256_file(ROOT / rel) for rel in TEXT_AND_DATA_TARGETS}
    before_png = {rel: sha256_file(ROOT / rel) for rel in PNG_TARGETS}
    before_pdf = {rel: pdf_text_page_and_drawing_count_fingerprint(ROOT / rel) for rel in PDF_TARGETS}

    steps = [
        [sys.executable, "scripts/paper_v25/build_v25_bibliography_and_archive.py"],
        [sys.executable, "scripts/paper_v25/generate_nature_v25_figures.py"],
        [sys.executable, "scripts/paper_v25/build_si_v25.py"],
        [sys.executable, "scripts/paper_v25/build_manuscript_v25.py"],
        [sys.executable, "scripts/paper_v25/build_nature_v25_pdfs.py"],
        [sys.executable, "scripts/paper_v25/verify_v25_scientific_integrity.py"],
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
    after_pdf = {rel: pdf_text_page_and_drawing_count_fingerprint(ROOT / rel) for rel in PDF_TARGETS}

    text_matches = sum(1 for k in TEXT_AND_DATA_TARGETS if before_text[k] == after_text[k])
    png_matches = sum(1 for k in PNG_TARGETS if before_png[k] == after_png[k])
    pdf_matches = sum(1 for k in PDF_TARGETS if before_pdf[k] == after_pdf[k])

    receipt = {
        "schema": "v25_offline_reproduction_receipt",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "scope_note": (
            "Full repository checkout offline rebuild of all v25.0 manuscript, SI, bibliography, "
            "figure, and Source Data outputs from frozen v8..v16 evidence JSONs, archived v20 Paris "
            "summary, v24 Path A+B summary, v25 self-contained UDOT & zero-sim audit, V25-1 Arm B & "
            "true online continuation summary (60/60 histories), V25-2 out-of-sample transfer & "
            "noisy-sensor summary (40/40 unseen histories), and local Natural Earth 1:110 million "
            "basemap (does not re-run remote SUMO simulations). Distinguishes byte-identical SHA-256 "
            "checks on text/CSV/JSON and PNG outputs from PDF extracted-text, page-count, and "
            "PyMuPDF vector-drawing-count parity."
        ),
        "steps": step_logs,
        "text_and_data_byte_matches": f"{text_matches}/{len(TEXT_AND_DATA_TARGETS)}",
        "png_byte_matches": f"{png_matches}/{len(PNG_TARGETS)}",
        "pdf_text_page_drawing_matches": f"{pdf_matches}/{len(PDF_TARGETS)}",
        "all_verified": bool(
            text_matches == len(TEXT_AND_DATA_TARGETS)
            and png_matches == len(PNG_TARGETS)
            and pdf_matches == len(PDF_TARGETS)
        ),
        "text_and_data_sha256": {k: after_text[k][:16] for k in TEXT_AND_DATA_TARGETS},
        "png_sha256": {k: after_png[k][:16] for k in PNG_TARGETS},
        "pdf_fingerprints": after_pdf,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(
        f"OFFLINE_REPRO_OK: text/csv={receipt['text_and_data_byte_matches']} | "
        f"png={receipt['png_byte_matches']} | pdf_text_pages_drawings={receipt['pdf_text_page_drawing_matches']} | "
        f"all_verified={receipt['all_verified']}"
    )
    return 0 if receipt["all_verified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
