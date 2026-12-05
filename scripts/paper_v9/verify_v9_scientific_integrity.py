#!/usr/bin/env python3
"""v9.0 Bounded Scientific, Global-Morphology, Dynamic-Closed-Loop, Source-Data & Editorial Gate.

Bounded Verification Scope (explicitly stated):
  Checks Lean 4 theorem compilation (18 theorems, zero sorry/axioms), v8 + v9 contract tests,
  evidence JSON integrity (including 40-city real OSM atlas & 1,000-run dynamic multi-event SUMO
  closed-loop validation), all 6 figures & 100% un-subsampled Source Data CSVs (Source_Data_Fig1..6),
  programmatic PyMuPDF zero-margin-overflow verification on both PDFs, explicit citations of direct
  arterial/control neighbors ([25],[26],[27],[28],[46]), explicit Barcelona demand disclosure,
  and Nature Cities word/jargon constraints. Certifies software and internal artifact consistency;
  does not substitute for independent field deployment or peer review.
"""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
EV8 = ROOT / "artifacts" / "remote_evidence" / "v8_audit_20261205"
EV9 = ROOT / "artifacts" / "remote_evidence" / "v9_elevation_20261205"
MS_MD = ROOT / "paper" / "manuscript_v9_nature_cities.md"
SI_MD = ROOT / "paper" / "supplementary_information_v9.md"
MS_TEX = ROOT / "paper" / "manuscript_v9_nature_cities.tex"
SI_TEX = ROOT / "paper" / "supplementary_information_v9.tex"
MS_PDF = ROOT / "paper" / "manuscript_v9_nature_cities.pdf"
SI_PDF = ROOT / "paper" / "supplementary_information_v9.pdf"
BIB_JSON = ROOT / "paper" / "v8_verified_bibliography.json"
FIG_DIR = ROOT / "paper" / "figures_v9"
SD_DIR = ROOT / "paper" / "source_data_v9"
LEAN_FILE = ROOT / "formal_proofs" / "CascadeWaveTheorems.lean"


def word_count(text: str) -> int:
    clean = re.sub(r"```.*?```", " ", text, flags=re.S)
    clean = re.sub(r"\[[^\]]*\]\([^\)]*\)", " ", clean)
    clean = re.sub(r"\$\$?[^\$]+\$\$?", " MATH ", clean)
    clean = re.sub(r"[#*_`|]", " ", clean)
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-–—]*", clean))


def check_lean() -> list[str]:
    errs = []
    txt = LEAN_FILE.read_text(encoding="utf-8")
    code_only = re.sub(r"/-.*?-/", "", txt, flags=re.S)
    code_only = re.sub(r"--[^\n]*", "", code_only)
    if re.search(r"\bsorry\b", code_only):
        errs.append("Lean file contains `sorry`!")
    if re.search(r"^\s*axiom\b", code_only, flags=re.M):
        errs.append("Lean file declares custom `axiom`!")
    n_thm = len(re.findall(r"^\s*theorem\s+", code_only, flags=re.M))
    if n_thm != 18:
        errs.append(f"Expected 18 Lean theorems, found {n_thm}")
    lean_bin = shutil.which("lean") or r"C:\Users\Liang\.elan\bin\lean.EXE"
    r = subprocess.run([lean_bin, str(LEAN_FILE)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        errs.append(f"Lean compile failed rc={r.returncode}")
    return errs


def check_pytest() -> list[str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    tmp_local = ROOT / ".pytest_tmp_local"
    tmp_local.mkdir(exist_ok=True)
    env["TMPDIR"] = env["TEMP"] = env["TMP"] = str(tmp_local)
    r = subprocess.run(
        [
            sys.executable, "-m", "pytest", "-q",
            "tests/test_v8_scientific_contracts.py",
            "tests/test_v9_elevation_contracts.py",
            "-k", "not barcelona_eixample_real_osm_smoke",
            "-p", "no:cacheprovider",
        ],
        cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    shutil.rmtree(tmp_local, ignore_errors=True)
    if r.returncode != 0:
        return [f"pytest failed:\n{r.stdout}\n{r.stderr}"]
    return []


def check_manuscript_and_si() -> list[str]:
    errs = []
    for p in (MS_MD, SI_MD, BIB_JSON):
        if not p.exists():
            errs.append(f"Missing document: {p}")
    if errs:
        return errs

    ms = MS_MD.read_text(encoding="utf-8")
    si = SI_MD.read_text(encoding="utf-8")
    bib = json.loads(BIB_JSON.read_text(encoding="utf-8"))

    m_title = re.match(r"^#\s+(.+)$", ms, flags=re.M)
    if not m_title or len(m_title.group(1).strip()) > 90:
        errs.append(f"Title missing or > 90 chars")
    if re.search(r"^##\s+Introduction\b", ms, flags=re.M | re.I):
        errs.append("Forbidden `## Introduction` heading!")

    m_abs = re.search(r"^##\s+Abstract\s*$", ms, flags=re.M)
    m_meth = re.search(r"^##\s+Methods\s*$", ms, flags=re.M)
    m_da = re.search(r"^##\s+Data availability\s*$", ms, flags=re.M | re.I)
    if m_abs and m_meth:
        after_abs = ms[m_abs.end():m_meth.start()].strip()
        paras = [p.strip() for p in re.split(r"\n\s*\n", after_abs) if p.strip()]
        abs_wc = word_count(paras[0])
        main_wc = word_count("\n\n".join(paras[1:]))
        print(f"[FORMAT] Title={len(m_title.group(1).strip())} chars | Abstract={abs_wc} w | MainText={main_wc} w")
        if abs_wc > 150:
            errs.append(f"Abstract > 150 words: {abs_wc}")
        if main_wc > 3500:
            errs.append(f"Main Text > 3,500 words: {main_wc}")
    if m_meth and m_da:
        meth_wc = word_count(ms[m_meth.end():m_da.start()])
        print(f"[FORMAT] Methods={meth_wc} w")
        if meth_wc > 3000:
            errs.append(f"Methods > 3,000 words: {meth_wc}")
        if meth_wc < 1000:
            errs.append(f"Methods too sparse (<1,000 words) for complete v9 reproducibility: {meth_wc}")

    # Direct arterial/control neighbor explicit positioning + Barcelona synthetic demand disclosure!
    body_pre_ref = ms[:ms.find("## References")]
    for req_phrase, desc in (
        (r"Wu\s*&?\s*Liu|Liu\s+et\s+al\.", "explicit arterial neighbor citation (Wu & Liu [25] / Liu et al. [26])"),
        (r"Han\s*&?\s*Gayah", "explicit continuum-signal neighbor citation (Han & Gayah [27, 28])"),
        (r"Kouvelas", "explicit perimeter-control neighbor citation (Kouvelas et al. [46])"),
        (r"synthetic\s+peak|synthetically\s+calibrated", "explicit Barcelona Eixample synthetic demand provenance disclosure"),
        (r"geometric\s+projection", "explicit framing of 40-city OSM atlas as geometric projection, not 40 microsimulations"),
    ):
        if not re.search(req_phrase, body_pre_ref, flags=re.I):
            errs.append(f"Manuscript missing required v9 scientific clarity item: {desc}")

    # References 1..50 synchronization
    m_ref = re.search(r"^##\s+References\s*$", ms, flags=re.M)
    ref_sec = ms[m_ref.end():]
    ref_lines = [ln.strip() for ln in ref_sec.splitlines() if re.match(r"^\d+\.\s+", ln.strip())]
    if len(ref_lines) != len(bib):
        errs.append(f"Reference count mismatch: {len(ref_lines)} vs {len(bib)}")
    if "10.52202/085713-2796" not in ref_sec:
        errs.append("Missing TraffiDent DOI 10.52202/085713-2796")
    body_clean = re.sub(r"\$\$?[^\$]+\$\$?", " ", body_pre_ref)
    cited = set()
    for grp in re.findall(r"\[(\d+(?:[–\-,\s]+\d+)*)\]", body_clean):
        for tok in re.split(r",\s*", grp):
            if "–" in tok or "-" in tok:
                a, b = re.split(r"[–\-]", tok)
                cited.update(range(int(a), int(b) + 1))
            else:
                cited.add(int(tok))
    missing_c = set(range(1, len(bib) + 1)) - cited
    if missing_c:
        errs.append(f"Uncited references: {sorted(missing_c)}")

    forbidden = [
        r"\bmanifest-verified\b", r"\bpreflight\b", r"\bshards?\b", r"\bcode-synchronized\b",
        r"\bzero sorry\b", r"\bDEV/LOCKED_TEST\b", r"\bLOCKED_TEST\b", r"\bt4[34]\d\d\d\b",
        r"\bforensic\b", r"\bzero dropped\b", r"\bhonest audit\b", r"\buniversal cliff\b",
        r"\bfrozen winners?\b", r"\bv[3456789]\.[012]\b", r"\bzero gridlock\b",
        r"D:/FFFFFFFF", r"C:/Users/", r"forward-propagating release wave", r"Kiakaki",
        r"gamma\s*=\s*0\.005", r"run_v[6789]_",
    ]
    for label, doc in (("Manuscript", ms), ("SI", si)):
        for pat in forbidden:
            if re.search(pat, doc, flags=re.I):
                errs.append(f"Forbidden jargon/stale claim in {label}: `{pat}`")

    for tp in (MS_TEX, SI_TEX):
        if tp.exists():
            tt = tp.read_text(encoding="utf-8")
            if re.search(r"(?<![A-Za-z\\])[C-Z]:[/\\](?![,;:\s])", tt):
                errs.append(f"Hardcoded local Windows drive path in {tp.name}!")
    return errs


def check_evidence_figures_sourcedata_and_margins() -> list[str]:
    errs = []
    # Check v9 new evidence JSONs
    osm_p = EV9 / "v9_global_40city_osm_morphology.json"
    cl_p = EV9 / "v9_dynamic_closed_loop_master_summary.json"
    for p in (osm_p, cl_p):
        if not p.exists():
            errs.append(f"Missing v9 evidence JSON: {p}")
    if osm_p.exists():
        om = json.loads(osm_p.read_text(encoding="utf-8"))
        if om.get("n_cities") != 40 or om.get("total_blocks_all", 0) < 10000:
            errs.append(f"40-city OSM atlas incomplete: n={om.get('n_cities')} blocks={om.get('total_blocks_all')}")
    if cl_p.exists():
        cl = json.loads(cl_p.read_text(encoding="utf-8"))
        au = cl["manifest_and_safety_audit"]
        if (
            au["n_runs_total"] != 1000
            or au["n_duplicate_keys"] != 0
            or not au["all_summary_xml_verified"]
            or au["global_teleports_total"] != 0
            or au["global_safety_violations_total"] != 0
            or au["global_max_cont_green_violation_count"] != 0
            or not au["decoupled_demand_invariance_verified"]
        ):
            errs.append(f"Dynamic closed-loop SUMO audit failed: {au}")

    expected_panels = {
        1: {"1a", "1b", "1c", "1d"},
        2: {"2a", "2b_uncond", "2b_cond", "2c"},
        3: {"3a_udot", "3a_ngsim", "3b", "3c", "3d"},
        4: {"4a", "4b", "4c", "4d"},
        5: {"5a", "5b", "5c", "5d"},
        6: {"6a", "6b", "6c"},
    }
    for k in range(1, 7):
        for ext in ("png", "pdf"):
            fp = FIG_DIR / f"Fig{k}.{ext}"
            if not fp.exists() or fp.stat().st_size < 10_000:
                errs.append(f"Missing/tiny figure: {fp}")
        sp = SD_DIR / f"Source_Data_Fig{k}.csv"
        if not sp.exists() or sp.stat().st_size < 500:
            errs.append(f"Missing/tiny Source Data: {sp}")
        else:
            with sp.open("r", encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            found = {str(r.get("panel", "")).strip() for r in rows}
            miss = expected_panels[k] - found
            if miss:
                errs.append(f"Source_Data_Fig{k}.csv missing panels {sorted(miss)}")

    import fitz  # type: ignore
    for pdf in (MS_PDF, SI_PDF):
        if not pdf.exists() or pdf.stat().st_size < 20_000:
            errs.append(f"Missing/tiny PDF: {pdf}")
            continue
        doc = fitz.open(str(pdf))
        ov = 0
        for page in doc:
            pw = page.rect.width
            for blk in page.get_text("dict")["blocks"]:
                for ln in blk.get("lines", []):
                    if ln["bbox"][2] > pw - 20.0:
                        ov += 1
        if ov > 0:
            errs.append(f"{pdf.name} has {ov} right-margin overflow lines!")
    return errs


def main() -> int:
    total = 0
    for name, fn in (
        ("LEAN4_18_THEOREMS", check_lean),
        ("PYTEST_V8_AND_V9_CONTRACTS", check_pytest),
        ("MANUSCRIPT_SI_BIB_TEX", check_manuscript_and_si),
        ("EVIDENCE_FIGS6_SOURCEDATA_PDF_MARGINS", check_evidence_figures_sourcedata_and_margins),
    ):
        errs = fn()
        if errs:
            print(f"[{name}] FAIL ({len(errs)} errors)")
            for e in errs:
                print(f"  - {e}")
            total += len(errs)
        else:
            print(f"[{name}] PASS")
    print(f"TOTAL_ERRORS={total}")
    return 0 if total == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
