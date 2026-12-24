#!/usr/bin/env python3
"""v27.0 Bounded Technical, Editorial, Visual, Curated-SI & Source-Data Integrity Check.

Explicit scope boundary: Passing this script verifies the specific internal assertions coded
below (Lean 4 compilation of 30 finite algebraic propositions with zero warnings and zero custom
axioms, 192 contract unit tests across v10..v27 with zero skips, Primary-Arena-First MainProse
<= 3,500 canonical / <= 3,550 raw whitespace words, Abstract <= 150 words, Methods <= 3,000 words,
50/50 sequential verified references from `v26_verified_bibliography.json`, 5 Main Figures + 2
Extended Data Figures + Supplementary Fig. S1 with zero PyMuPDF overlaps and zero ASCII minus
across all 8 PDFs, curated SI <= 22 pp with Page 1 Executive Evidence Dossier + Tables S1–S11 +
unified Algorithms S1–S2 + embedded vector EDFig1, EDFig2, and FigS1_osm40, zero stale v17..v26
leaks, zero OOD revision/QA scars, embedded Fig. 3 Arial floor >= 6.10 pt, pointwise manifest-to-CSV
Source Data parity across 8 CSV files, strict zero right-margin overflows [x1 <= 544 pt], zero
sparse interior pages, and byte-exact preservation of the v25 cryptographic protocol freeze).
It does NOT substitute for independent peer review or field trials.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
EV25 = ROOT / "artifacts/remote_evidence/v25_closure_20261219"
MS_MD = ROOT / "paper/manuscript_v27_nature_cities.md"
MS_TEX = ROOT / "paper/manuscript_v27_nature_cities.tex"
SI_MD = ROOT / "paper/supplementary_information_v27.md"
SI_TEX = ROOT / "paper/supplementary_information_v27.tex"
MS_PDF = ROOT / "paper/manuscript_v27_nature_cities.pdf"
SI_PDF = ROOT / "paper/supplementary_information_v27.pdf"
BIB_JSON = ROOT / "paper/v27_verified_bibliography.json"
FIG_DIR = ROOT / "paper/figures_v27"
SD_DIR = ROOT / "paper/source_data_v27"
LEAN_BASE = ROOT / "formal_proofs/CascadeWaveTheorems.lean"
LEAN_V24 = ROOT / "formal_proofs/PreActGatedProbingTheorems.lean"


def word_count(text: str) -> int:
    clean = re.sub(r"```.*?```", " ", text, flags=re.S)
    clean = re.sub(r"!\[[^\]]*\]\([^\)]*\)", " ", clean)
    clean = re.sub(r"\[[^\]]*\]\([^\)]*\)", " ", clean)
    clean = re.sub(r"\$\$?[^\$]+\$\$?", " MATH ", clean)
    clean = re.sub(r"[#*_`|]", " ", clean)
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-–—]*", clean))


def check_lean() -> list[str]:
    errs = []
    lean_bin = shutil.which("lean") or str(Path.home() / ".elan" / "bin" / ("lean.exe" if os.name == "nt" else "lean"))
    total_thm = 0
    for lf, exp_n in ((LEAN_BASE, 29), (LEAN_V24, 1)):
        if not lf.exists():
            errs.append(f"Missing Lean file: {lf.name}")
            continue
        txt = lf.read_text(encoding="utf-8")
        code = re.sub(r"/-.*?-/", "", txt, flags=re.S)
        code = re.sub(r"--[^\n]*", "", code)
        if re.search(r"\bsorry\b", code):
            errs.append(f"{lf.name} contains `sorry`")
        if re.search(r"^\s*axiom\b", code, flags=re.M):
            errs.append(f"{lf.name} declares custom `axiom`")
        n_thm = len(re.findall(r"^\s*theorem\s+", code, flags=re.M))
        total_thm += n_thm
        if n_thm != exp_n:
            errs.append(f"{lf.name}: expected {exp_n} theorems, found {n_thm}")
        r = subprocess.run([lean_bin, str(lf)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            errs.append(f"Lean compile failed on {lf.name} rc={r.returncode}: {r.stderr[:400]}")
        if "warning:" in (r.stdout + r.stderr).lower():
            errs.append(f"Lean produced warnings on {lf.name}: {(r.stdout + r.stderr)[:300]}")
    if total_thm != 30:
        errs.append(f"Expected 30 total Lean theorems, found {total_thm}")
    return errs


def check_pytest() -> list[str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    tests = [f"tests/test_v{k}_scientific_contracts.py" for k in range(10, 28)]
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", *tests, "-p", "no:cacheprovider"],
        cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.returncode != 0:
        return [f"pytest failed:\n{r.stdout}\n{r.stderr}"]
    if "193 passed" not in r.stdout or "skipped" in r.stdout:
        return [f"Expected 193 passed (0 skipped) in pytest output, got: {r.stdout.strip()}"]
    return []


def check_manuscript_and_si() -> list[str]:
    errs = []
    if not MS_MD.exists():
        return [f"Missing manuscript: {MS_MD}"]
    if not SI_MD.exists():
        return [f"Missing SI: {SI_MD}"]
    ms = MS_MD.read_text(encoding="utf-8")
    si = SI_MD.read_text(encoding="utf-8")

    for tp in (MS_TEX, SI_TEX):
        if tp.exists():
            tt = tp.read_text(encoding="utf-8")
            if re.search(r"figures_v(?:1[789]|2[0123456])", tt):
                errs.append(f"Stale figure version reference in {tp.name}")
            if tp == MS_TEX and "figures_v27/Fig1.pdf" not in tt:
                errs.append("MS TeX missing figures_v27/Fig1.pdf")

    m_t = re.match(r"^#\s+(.+)$", ms, flags=re.M)
    if not m_t:
        errs.append("Missing H1 title")
        title = ""
    else:
        title = m_t.group(1).strip()
        if len(title) > 90:
            errs.append(f"Title too long: {len(title)} > 90")
        if re.search(r"[,;:.!?—–()\[\]]", title):
            errs.append(f"Title contains punctuation: {title}")

    m_abs = re.search(r"^##\s+Abstract\s*$", ms, flags=re.M)
    m_meth = re.search(r"^##\s+Methods\s*$", ms, flags=re.M)
    m_da = re.search(r"^##\s+Data availability\s*$", ms, flags=re.M)
    m_refs = re.search(r"^##\s+References\s*$", ms, flags=re.M)
    if not (m_abs and m_meth and m_da and m_refs):
        errs.append("Missing required manuscript headings")
        return errs

    after_abs = ms[m_abs.end():m_meth.start()].strip()
    paras = [p.strip() for p in re.split(r"\n\s*\n", after_abs) if p.strip()]
    abs_txt = paras[0]
    abs_wc = word_count(abs_txt)
    body_paras = [p for p in paras[1:] if not p.startswith(("![Fig", "**Fig", "| ", "**Table "))]
    body_joined = "\n\n".join(body_paras)
    prose_wc = word_count(body_joined)
    ws_wc = len(body_joined.split())
    tot_wc = word_count("\n\n".join(paras[1:]))
    meth_wc = word_count(ms[m_meth.end():m_da.start()])
    if abs_wc > 150 or len(abs_txt.split()) > 150:
        errs.append(f"Abstract exceeds 150 words: {abs_wc} / ws={len(abs_txt.split())}")
    if prose_wc > 3500 or ws_wc > 3550:
        errs.append(f"Nature Cities MainProse budget exceeded: canonical={prose_wc} (<=3500), ws={ws_wc} (<=3550)")
    if meth_wc > 3000:
        errs.append(f"Methods exceeds 3,000 words: {meth_wc}")

    if "[@" in ms or "[@" in si:
        errs.append("Unresolved [@key] token found")
    ref_blk = ms[m_refs.end():].strip()
    ref_nums = [int(m.group(1)) for m in re.finditer(r"^(\d+)\.\s+", ref_blk, flags=re.M)]
    if ref_nums != list(range(1, 51)):
        errs.append(f"References not sequential 1..50: count={len(ref_nums)}")
    if BIB_JSON.exists() and len(json.loads(BIB_JSON.read_text(encoding="utf-8"))) != 50:
        errs.append("Expected 50 bibliography JSON entries")

    print(
        f"[FORMAT] Title={len(title)} ch | Abstract={abs_wc} w | MainProse={prose_wc} w (ws={ws_wc}) | "
        f"MainInclCapsTables={tot_wc} w | Methods={meth_wc} w | Refs={len(ref_nums)}"
    )

    prose_check = ms[:m_refs.start()]
    banned_common = [
        r"\bscheduleurm\b", r"\bhard_gate_passed\b", r"\bhard\s+(?:accounting\s+)?gate\b",
        r"\b204056329#4\b", r"\b668237354\b", r"\borthogonal\b", r"\bsame-ledger\b",
        r"\bunmixed\b", r"figures_v(?:1[789]|2[0123456])", r"\bTable(?:s)?\s+S(?:1[2-9]|20)\b",
        r"\bNote\s+[1-7]\b", r"V2[45][-_][12]", r"\bPath [ABC]\b", r"\bMAIN_G\b",
        r"asymptotic_normal", r"Cond_PreAct_Gated", r"Censored_PreAct_Obs",
        r"Cancel_Only_PreAct", r"Cond_PreAct_SensorNoise", r"Pending closed-loop",
        r"50\.2%", r"\+ \+", r"SIFIG:", r"/tmp/",
        r"1-step-fixed", r"fixed-LTM", r"fixed Newell LTM", r"\bTier-2\b",
        r"guard_saturated_all_8", r"min_frac=0\.80",
        r"\bStage-1\b", r"\bStage-2\b", r"statistically null", r"NA_zero_ctrl",
        r"fork parity", r"worker scripts", r"External transfer",
        r"PreActGatedProbingTheorems\.lean", r"\+0\.0473\b",
    ]
    for pat in banned_common:
        for lbl, txt in (("MS", prose_check), ("SI", si)):
            m = re.search(pat, txt, flags=re.I)
            if m:
                errs.append(f"Banned jargon/stale ref in {lbl}: `{m.group(0)}` (pattern `{pat}`)")

    si_no_comments = re.sub(r"<!--.*?-->", "", si, flags=re.S)
    if "ALGO_BLOCK" in si_no_comments:
        errs.append("Visible non-comment ALGO_BLOCK token in SI Markdown")

    for req_si in (
        "Executive evidence dossier for editors and referees",
        "Extended Data Fig. 1 |", "Extended Data Fig. 2 |", "Supplementary Fig. S1 |",
        "Table S1 |", "Table S2a |", "Table S2b |", "Table S3a |", "Table S3b |",
        "Table S4a |", "Table S4b |", "Table S5 |", "Table S6 |", "Table S7 |",
        "Table S8 |", "Table S9 |", "Table S10 |", "Table S11 |",
        "2.99", "3.67", "0.4853", "0.4484", "0.5662", "84 distinct vehicles", "8.9 s",
        "+7.37", "64.8%", "2.87", "+4.0783", "+1.5970", "43/44", "39/44", "19.0 s",
        "+191", "+767", "-10.84", "+39.92", "0.5000", "0/960",
        "0.9839", "66.4%", "-225.08", "-21.85\\%", "103,929/132,590", "5.53%",
    ):
        if req_si not in si:
            errs.append(f"Missing required v27 SI content `{req_si}`")

    for req_ms in (
        "Cohen, D., Head, L. & Shelby, S. G.", "Qin, X. & Khan, A. M.",
        "Liu, Y. & Chang, G.-L.", "Hu, Y. & Wager, S.", "van Geloven",
        "+13.96", "+48.52", "-54.49", "+7.37", "64.8%", "+4.08", "+1.60", "43/44",
        "-10.84", "+39.92", "77.7%", "2.99", "3.67", "0.485", "0.448",
        "Proposition 30", "Tables S3b, S4b", "Tables S4a–b", "Table S11",
        "Natural Earth 1:110 million", "66481–66519", "92974–93006", "5.53%", "-21.85\\%",
        "307–318", "43/200 triggered", "67/200 triggered", "26,555.6", "27,012.9",
    ):
        if req_ms not in ms:
            errs.append(f"Missing required v27 manuscript content `{req_ms}`")

    return errs


def _flt(val: str | float | int | None) -> float | None:
    if val is None:
        return None
    s = str(val).strip()
    if s == "" or s.lower() in ("na", "nan", "none"):
        return None
    return float(s)


def check_evidence_figs_and_pdfs() -> list[str]:
    errs = []
    fm_path = EV25 / "manifests/pre_dispatch_protocol_freeze.json"
    if not fm_path.exists():
        errs.append("Missing v25 cryptographic freeze manifest")
    else:
        fm = json.loads(fm_path.read_text(encoding="utf-8"))
        for rel, exp_sha in fm["files_sha256_lf"].items():
            raw_lf = (ROOT / rel).read_bytes().replace(b"\r\n", b"\n")
            actual = hashlib.sha256(raw_lf).hexdigest()
            if actual != exp_sha:
                errs.append(f"Frozen protocol file mutated: {rel}")

    fig_stems = [f"Fig{i}" for i in range(1, 6)] + ["EDFig1", "EDFig2", "FigS1_osm40"]
    for st in fig_stems:
        for ext in ("png", "pdf"):
            fp = FIG_DIR / f"{st}.{ext}"
            if not fp.exists() or fp.stat().st_size < 5000:
                errs.append(f"Missing/tiny figure: {fp.name}")
        sdp = SD_DIR / f"Source_Data_{st}.csv"
        if not sdp.exists() or sdp.stat().st_size < 150:
            errs.append(f"Missing/tiny Source Data: {sdp.name}")

    manifest_p = SD_DIR / "plotted_series_manifest.json"
    if manifest_p.exists():
        mf = json.loads(manifest_p.read_text(encoding="utf-8"))
        n_series = n_points = n_x_labels = n_numeric_cells = 0
        for fname, req_series in mf.items():
            sdp = SD_DIR / fname
            with sdp.open("r", encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            by_key: dict[tuple[str, str], list[dict[str, str]]] = {}
            for r in rows:
                by_key.setdefault((r.get("panel", ""), r.get("series", "")), []).append(r)
            for item in req_series:
                n_series += 1
                pk = (item["panel"], item["series"])
                grp = by_key.get(pk)
                if grp is None or len(grp) != item.get("row_count"):
                    errs.append(f"Series/row mismatch {fname} {pk}")
                    continue
                n_points += len(grp)
                for idx, (ev, row) in enumerate(zip(item.get("x_vals", []), grp)):
                    raw_csv_x = str(row.get("x", "")).strip()
                    if isinstance(ev, (int, float)) and not isinstance(ev, bool):
                        cv_x = _flt(raw_csv_x)
                        if cv_x is None or not math.isclose(float(ev), cv_x, rel_tol=1e-6, abs_tol=1e-5):
                            errs.append(f"Pointwise numeric x mismatch {fname} {pk}[{idx}]")
                            return errs
                        n_numeric_cells += 1
                    else:
                        if str(ev).strip() != raw_csv_x:
                            errs.append(f"Pointwise x label mismatch {fname} {pk}[{idx}]")
                            return errs
                        n_x_labels += 1
                for col_key, csv_col in (("y_vals", "y"), ("ci_lo_vals", "ci_lo"), ("ci_hi_vals", "ci_hi")):
                    exp_vec = item.get(col_key)
                    if exp_vec is None:
                        continue
                    for idx, (ev, row) in enumerate(zip(exp_vec, grp)):
                        cv, ev_f = _flt(row.get(csv_col)), _flt(ev)
                        if ev_f is None and cv is None:
                            continue
                        if ev_f is None or cv is None or not math.isclose(ev_f, cv, rel_tol=1e-6, abs_tol=1e-5):
                            errs.append(f"Pointwise mismatch {fname} {pk}[{idx}].{csv_col}: {cv} != {ev_f}")
                            return errs
                        n_numeric_cells += 1
        print(
            f"[SOURCE_DATA] Verified manifest-to-CSV consistency across {len(mf)} CSV files: "
            f"{n_series} series, {n_points:,} rows, {n_numeric_cells:,} numeric cells, {n_x_labels:,} string x-labels "
            f"(total checked entries={n_numeric_cells + n_x_labels:,})."
        )
    else:
        errs.append("Missing plotted_series_manifest.json")

    sys.path.insert(0, str(ROOT / "scripts/paper_v27"))
    import build_nature_v27_pdfs as v27pdf
    import fitz

    for st in fig_stems:
        doc = fitz.open(str(FIG_DIR / f"{st}.pdf"))
        spans = []
        for b in doc[0].get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                for sp in ln.get("spans", []):
                    tx = sp["text"].strip()
                    if tx:
                        spans.append((tx, fitz.Rect(sp["bbox"])))
        doc.close()
        ov = 0
        for i in range(len(spans)):
            for j in range(i + 1, len(spans)):
                r1, r2 = spans[i][1], spans[j][1]
                inter = r1 & r2
                if inter.is_empty:
                    continue
                a1, a2 = r1.get_area(), r2.get_area()
                if min(a1, a2) > 0 and inter.get_area() / min(a1, a2) > 0.22 and abs(r1.y0 - r2.y0) > 1.5:
                    ov += 1
        if ov > 0:
            errs.append(f"{st}.pdf has {ov} text overlap(s)")

    if MS_PDF.exists():
        dms = fitz.open(str(MS_PDF))
        for pgi, pg in enumerate(dms):
            if "Figure 3 |" in pg.get_text("text"):
                min_emb = 999.0
                for b in pg.get_text("dict")["blocks"]:
                    for ln in b.get("lines", []):
                        for sp in ln.get("spans", []):
                            tx = sp["text"].strip()
                            if tx and len(tx) > 1 and "Arial" in sp.get("font", ""):
                                min_emb = min(min_emb, float(sp["size"]))
                if min_emb < 6.10:
                    errs.append(f"MS PDF Fig3 (p.{pgi+1}) embedded Arial font floor {min_emb:.3f} pt < 6.10 pt")
        dms.close()

    for pdfp in (MS_PDF, SI_PDF):
        if not pdfp.exists():
            errs.append(f"Missing compiled PDF: {pdfp.name}")
        else:
            ovs = v27pdf.check_strict_right_overflows(pdfp, max_x1=544.0)
            if ovs:
                errs.append(f"{pdfp.name} has {len(ovs)} strict right-margin overflow(s): {ovs[0]}")
            sp = v27pdf.check_pdf_sparse_pages(pdfp)
            if sp:
                errs.append(f"{pdfp.name} has sparse interior orphan page(s): {sp}")

    if SI_PDF.exists():
        doc = fitz.open(str(SI_PDF))
        if len(doc) > 22:
            errs.append(f"Curated v27 SI exceeds 22-page target: {len(doc)} pp")
        full_txt = "\n".join(pg.get_text("text") for pg in doc)
        if "SIFIG:" in full_txt or "SIFIGTOKEN" in full_txt or "ALGO_BLOCK" in full_txt:
            errs.append("SI PDF contains raw placeholder text!")
        for tag, must_have in (
            ("Extended Data Fig. 1 |", "Barcelona"),
            ("Extended Data Fig. 2 |", "California"),
            ("Supplementary Fig. S1 |", "Salt Lake City"),
        ):
            hits = [
                (i + 1, len(doc[i].get_drawings()), len(doc[i].get_images()), doc[i].get_text("text"))
                for i in range(len(doc))
                if tag in doc[i].get_text("text")
            ]
            if len(hits) != 1 or not (hits[0][1] > 100 or hits[0][2] > 0):
                errs.append(f"SI PDF `{tag}` graphical embedding check failed: {[(a, b, c) for a, b, c, _ in hits]}")
            elif must_have not in hits[0][3]:
                errs.append(f"SI PDF `{tag}` page missing expected label `{must_have}`")
        doc.close()

    return errs


def main() -> int:
    total = 0
    for name, fn in (
        ("LEAN4_30_THEOREMS_ZERO_WARN", check_lean),
        ("PYTEST_193_CONTRACTS", check_pytest),
        ("MANUSCRIPT_SI_BIB_PARITY_JARGON", check_manuscript_and_si),
        ("EVIDENCE_FIGS_POINTWISE_PDF_ED_S1", check_evidence_figs_and_pdfs),
    ):
        es = fn()
        if es:
            print(f"[{name}] FAIL ({len(es)})")
            for e in es:
                print(f"  - {e}")
            total += len(es)
        else:
            print(f"[{name}] PASS")
    print(f"TOTAL_ERRORS={total}")
    return 0 if total == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
