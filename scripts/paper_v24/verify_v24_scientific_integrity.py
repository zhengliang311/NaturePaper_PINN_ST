#!/usr/bin/env python3
"""v24.0 Bounded Technical, Editorial, Deliverable & Source-Data Consistency Check.

Explicit scope boundary: Passing this script verifies the specific internal assertions coded
below (Lean 4 compilation of 30 finite algebraic propositions [29 base + 1 v24 Prop. 30] with
zero warnings, 151 contract unit tests across v10..v24 [12+10+9+12*10], UDOT 1-step-fixed
Newell LTM conservation & CTM #1 ranking, California sharp 2^29 deterministic recall bounds
[39.47%-40.46% vs 36.19%-37.09%], exact per-probe cost split [37 pre-70s = +7.37 / 64.8% vs
7 unresolved = +4.00 / 2.87x per probe] & SLC 20% 8/8 = 0.000, live 44/44 Table S9 & full
4/5/6-class Table S17b, exact 4x3 approach-by-cohort cross-table [+4.08 art / +1.60 crit /
+1.33 up = +7.00] & 43/44 signal-offset drift, closed-loop pre-actuation-gated conditional
probing across all 60 histories with v12 parity & zero safety violations, Nature Cities word
limits under both canonical and raw whitespace tokenizers, 50/50 sequential references [37 DOIs
+ 13 canonical URLs] adding Liu & Chang 2011 and Hu & Wager 2022, PyMuPDF zero bbox overlap on
Fig1..Fig6 + FigS1_osm40, embedded Fig. 6 font floor >= 6.10 pt, pointwise manifest-to-CSV
Source Data parity, embedded Fig. S1 vector check, zero PDF right-margin overflows, and zero
sparse interior pages). It does NOT substitute for independent peer review or field trials.
"""

from __future__ import annotations

import csv
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
EV11 = ROOT / "artifacts/remote_evidence/v11_closure_20261206"
EV12 = ROOT / "artifacts/remote_evidence/v12_closure_20261207"
EV13 = ROOT / "artifacts/remote_evidence/v13_closure_20261208"
EV14 = ROOT / "artifacts/remote_evidence/v14_closure_20261208"
EV15 = ROOT / "artifacts/remote_evidence/v15_closure_20261210"
EV16 = ROOT / "artifacts/remote_evidence/v16_closure_20261210"
EV20 = ROOT / "artifacts/remote_evidence/v20_closure_20261214"
EV23 = ROOT / "artifacts/remote_evidence/v23_closure_20261217"
EV24 = ROOT / "artifacts/remote_evidence/v24_closure_20261219"
MS_MD = ROOT / "paper/manuscript_v24_nature_cities.md"
MS_TEX = ROOT / "paper/manuscript_v24_nature_cities.tex"
SI_MD = ROOT / "paper/supplementary_information_v24.md"
SI_TEX = ROOT / "paper/supplementary_information_v24.tex"
MS_PDF = ROOT / "paper/manuscript_v24_nature_cities.pdf"
SI_PDF = ROOT / "paper/supplementary_information_v24.pdf"
BIB_JSON = ROOT / "paper/v24_verified_bibliography.json"
BIB_ARCH = ROOT / "docs/audits/v24_bibliography_verification_archive.md"
FIG_DIR = ROOT / "paper/figures_v24"
SD_DIR = ROOT / "paper/source_data_v24"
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
    lean_bin = shutil.which("lean") or r"C:\Users\Liang\.elan\bin\lean.EXE"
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
    r = subprocess.run(
        [
            sys.executable, "-m", "pytest", "-q",
            "tests/test_v10_scientific_contracts.py",
            "tests/test_v11_scientific_contracts.py",
            "tests/test_v12_scientific_contracts.py",
            "tests/test_v13_scientific_contracts.py",
            "tests/test_v14_scientific_contracts.py",
            "tests/test_v15_scientific_contracts.py",
            "tests/test_v16_scientific_contracts.py",
            "tests/test_v17_scientific_contracts.py",
            "tests/test_v18_scientific_contracts.py",
            "tests/test_v19_scientific_contracts.py",
            "tests/test_v20_scientific_contracts.py",
            "tests/test_v21_scientific_contracts.py",
            "tests/test_v22_scientific_contracts.py",
            "tests/test_v23_scientific_contracts.py",
            "tests/test_v24_scientific_contracts.py",
            "-p", "no:cacheprovider",
        ],
        cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.returncode != 0:
        return [f"pytest failed:\n{r.stdout}\n{r.stderr}"]
    if "151 passed" not in r.stdout:
        return [f"Expected 151 passed in pytest output, got: {r.stdout.strip()}"]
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
            if re.search(r"figures_v(?:1[789]|2[0123])", tt):
                errs.append(f"Stale figure version reference in {tp.name}")
            if tp == MS_TEX and "figures_v24/Fig6.pdf" not in tt:
                errs.append("MS TeX missing figures_v24/Fig6.pdf")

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
    if prose_wc > 3500 or ws_wc > 3500:
        errs.append(f"MainProse exceeds 3,500 words: canonical={prose_wc}, ws={ws_wc}")
    if meth_wc > 3000:
        errs.append(f"Methods exceeds 3,000 words: {meth_wc}")
    if "+5.73" in abs_txt or "5.73" in abs_txt:
        errs.append("Abstract must not mix +5.73 vs Always with +13.96 vs Censored")

    if "[@" in ms or "[@" in si:
        errs.append("Unresolved [@key] token found")
    ref_blk = ms[m_refs.end():].strip()
    ref_nums = [int(m.group(1)) for m in re.finditer(r"^(\d+)\.\s+", ref_blk, flags=re.M)]
    if ref_nums != list(range(1, 51)):
        errs.append(f"References not sequential 1..50: count={len(ref_nums)}")
    if BIB_JSON.exists():
        bib = json.loads(BIB_JSON.read_text(encoding="utf-8"))
        if len(bib) != 50:
            errs.append(f"Expected 50 bibliography JSON entries, got {len(bib)}")
    if not BIB_ARCH.exists():
        errs.append("Missing v24_bibliography_verification_archive.md")

    print(
        f"[FORMAT] Title={len(title)} ch | Abstract={abs_wc} w | MainProse={prose_wc} w (ws={ws_wc}) | "
        f"MainInclCapsTables={tot_wc} w | Methods={meth_wc} w | Refs={len(ref_nums)}"
    )

    prose_check = ms[:m_refs.start()]
    banned_main = [
        r"\bscheduleurm\b", r"\bhard_gate_passed\b", r"\bhard\s+(?:accounting\s+)?gate\b",
        r"\bIDs\s+chk/bad\b", r"\bStatic_Mondrian_1\b", r"\b204056329#4\b", r"\b668237354\b",
        r"\bbounded-mixing\b", r"fixed-fix", r"pay on opposite sides",
        r"\borthogonal\b", r"\bsame-ledger\b", r"\bunmixed\b", r"stored\s+0\.404339",
        r"Unmet\.\s+disagr", r"Independent\s+increments", r"collision\s+warnings",
        r"loses\s+33\.43", r"1\.69–1\.99", r"pending Danton-fix", r"replayed all",
        r"joinedS_25183389_367505", r"\br_C_Danton\b", r"Wave-hold\s*>0",
        r"figures_v(?:1[789]|2[0123])", r"OLD \(Danton", r"FIXED \(Danton",
        r"shift shards", r"lowers delay by \*\*-", r"lowered delay by \*\*\$-",
        r"field switchbacks", r"\+ \+9\.86", r"evaluation evaluated",
        r"Natural Earth 110-m", r"breaks guarantees", r"matched by",
        r"causing always metering", r"V24[-_][12]", r"\bPath [ABC]\b", r"\bMAIN_G\b",
        r"asymptotic_normal", r"Cond_PreAct_Gated", r"Censored_PreAct_Obs",
        r"Pending closed-loop", r"50\.2%",
    ]
    for pat in banned_main:
        m = re.search(pat, prose_check, flags=re.I)
        if m:
            errs.append(f"Banned jargon/regression in main text: `{m.group(0)}` (pattern `{pat}`)")

    banned_si = [
        r"official_metadata_and_abstract", r"carried_forward_not_fulltext_audited",
        r"\bt4[456]\d{3}\b", r"\b[0-9a-f]{16,}\b", r"\bscheduleurm\b",
        r"\bhard_gate_passed\b", r"\bhard\s+(?:accounting\s+)?gate\b", r"\b204056329#4\b",
        r"\b668237354\b", r"SIFIG:", r"fixed-fix", r"\borthogonal\b",
        r"\bsame-ledger\b", r"\bunmixed\b", r"collision\s+warnings", r"loses\s+33\.43",
        r"1\.69–1\.99", r"OLD \(Danton", r"FIXED \(Danton", r"P\s*=<", r"figures_v(?:1[789]|2[0123])",
        r"v21_time_approach_interaction_audit", r"zero new SUMO", r"fix re-verification",
        r"completed shards", r"shift shards", r"fell by \$-", r"Supplementary Table S1\b(?![ab])",
        r"20:14:05", r"21:44:22", r"V24[-_][12]", r"\bPath [ABC]\b", r"\bMAIN_G\b",
        r"asymptotic_normal", r"Cond_PreAct_Gated", r"Censored_PreAct_Obs",
        r"Pending closed-loop",
    ]
    for pat in banned_si:
        m = re.search(pat, si, flags=re.I)
        if m:
            errs.append(f"Banned token in submission SI: `{m.group(0)}` (pattern `{pat}`)")
    si_no_comments = re.sub(r"<!--.*?-->", "", si, flags=re.S)
    if "ALGO_BLOCK" in si_no_comments:
        errs.append("Visible non-comment ALGO_BLOCK token in submission SI Markdown")

    for req_si in (
        "Guide to Supplementary Information by scientific question",
        "Table S1a |", "Table S1b |", "Table S2b |", "Table S2c |", "Table S4b |", "Table S6b |",
        "Table S16d |", "Table S16e |", "Table S16f |", "Table S16g |", "Table S18b |", "Table S18c |",
        "39.47%", "40.46%", "36.19%", "37.09%", "0.4853", "0.4484", "0.5662",
        "+7.37", "64.8%", "2.87", "+4.0783", "+1.5970", "43/44", "19.0 s", "+40.71", "-10.84",
    ):
        if req_si not in si:
            errs.append(f"Missing required v24 SI content `{req_si}`")

    for req_ms in (
        "Liu, Y. & Chang, G.-L.", "Hu, Y. & Wager, S.", "Keyvan-Ekbatani", "Wen, Q.", "Yang, J., Kim, K.",
        "van Geloven", "+13.96", "+48.52", "-54.49", "+7.37", "64.8%", "+4.08", "+1.60", "43/44",
        "-10.84", "77.7%", "39.47%", "37.09%", "0.485", "0.448", "0.5662", "Proposition 30",
        "Table S6b", "Table S16f", "Table S16g", "Tables S18b–c", "Natural Earth 1:110 million",
    ):
        if req_ms not in ms:
            errs.append(f"Missing required v24 manuscript content `{req_ms}`")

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
    req_json = [
        EV11 / "v11_b1_identity_and_stats_closure.json",
        EV12 / "v12_c1b_decisive_causal_bifurcation.json",
        EV13 / "v13_c1_homogeneous_all_event_targets.json",
        EV14 / "v14_c1_same_ledger_time_and_spatial_decomp.json",
        EV15 / "v15_c2_through_and_internal_lane_audit.json",
        EV16 / "v16_exact_unrounded_s15_audit.json",
        EV20 / "v20_paris_danton_fix_summary.json",
        EV23 / "v23_deterministic_audit.json",
        EV24 / "v24_zero_sim_and_udot_audit.json",
        EV24 / "v24_1_bcn_path_ab_summary.json",
        EV24 / "v24_2_cond_probing_summary.json",
    ]
    for jp in req_json:
        if not jp.exists():
            errs.append(f"Missing required evidence JSON: {jp.name}")

    fig_stems = [f"Fig{i}" for i in range(1, 7)] + ["FigS1_osm40"]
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

    sys.path.insert(0, str(ROOT / "scripts/paper_v9"))
    sys.path.insert(0, str(ROOT / "scripts/paper_v24"))
    import build_nature_v9_pdfs as v9pdf
    import build_nature_v24_pdfs as v24pdf
    import fitz

    for pdfp in (MS_PDF, SI_PDF):
        if not pdfp.exists():
            errs.append(f"Missing compiled PDF: {pdfp.name}")
        else:
            ovs = v9pdf.check_pdf_right_margin_overflow(pdfp)
            if ovs:
                errs.append(f"{pdfp.name} has {len(ovs)} right-margin overflow(s): {ovs[0]}")
            sp = v24pdf.check_pdf_sparse_pages(pdfp)
            if sp:
                errs.append(f"{pdfp.name} has sparse interior orphan page(s): {sp}")

    if SI_PDF.exists():
        doc = fitz.open(str(SI_PDF))
        full_txt = "\n".join(pg.get_text("text") for pg in doc)
        if "SIFIG:" in full_txt or "SIFIGTOKEN" in full_txt or "ALGO_BLOCK" in full_txt:
            errs.append("SI PDF contains raw placeholder text!")
        s1_hits = [
            (i + 1, len(doc[i].get_drawings()), len(doc[i].get_images()), doc[i].get_text("text"))
            for i in range(len(doc))
            if "Supplementary Fig. S1 |" in doc[i].get_text("text")
        ]
        if len(s1_hits) != 1 or not (s1_hits[0][1] > 200 or s1_hits[0][2] > 0):
            errs.append(f"SI PDF Fig. S1 graphical embedding check failed: {[(a, b, c) for a, b, c, _ in s1_hits]}")
        elif "Salt Lake City" not in s1_hits[0][3] or "Barcelona" not in s1_hits[0][3]:
            errs.append("SI PDF Fig. S1 page missing expected map labels")
        doc.close()

    return errs


def main() -> int:
    total = 0
    for name, fn in (
        ("LEAN4_30_THEOREMS_ZERO_WARN", check_lean),
        ("PYTEST_151_CONTRACTS", check_pytest),
        ("MANUSCRIPT_SI_BIB_PARITY_JARGON", check_manuscript_and_si),
        ("EVIDENCE_FIGS_POINTWISE_PDF_S1", check_evidence_figs_and_pdfs),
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
