#!/usr/bin/env python3
"""v7.0 Stage V7-6: Hardened Non-Circular Scientific, Formal-Proof, Source-Data & Editorial Gate.

Bounded Verification Scope (stated explicitly per audit finding P1/R6):
  This script checks internal consistency, formal algebraic compilation, production-path unit
  contracts, manifest completeness, code-to-SI formula/parameter synchronization, Source Data
  completeness across all figure panels, and Nature Cities formatting rules. Passing this gate
  verifies internal artifact consistency and executable software contracts; it does NOT substitute
  for independent field validation or peer review of scientific interpretation.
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
EV_DIR = ROOT / "artifacts" / "remote_evidence" / "v7_audit_20261204"
MS_MD = ROOT / "paper" / "manuscript_v7_nature_cities.md"
SI_MD = ROOT / "paper" / "supplementary_information_v7.md"
MS_TEX = ROOT / "paper" / "manuscript_v7_nature_cities.tex"
SI_TEX = ROOT / "paper" / "supplementary_information_v7.tex"
BIB_JSON = ROOT / "paper" / "v7_verified_bibliography.json"
FIG_DIR = ROOT / "paper" / "figures_v7"
SD_DIR = ROOT / "paper" / "source_data_v7"
LEAN_FILE = ROOT / "formal_proofs" / "CascadeWaveTheorems.lean"


def word_count(text: str) -> int:
    clean = re.sub(r"```.*?```", " ", text, flags=re.S)
    clean = re.sub(r"\[[^\]]*\]\([^\)]*\)", " ", clean)
    clean = re.sub(r"\$\$?[^\$]+\$\$?", " MATH ", clean)
    clean = re.sub(r"[#*_`|]", " ", clean)
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-–—]*", clean))


def check_lean() -> list[str]:
    errs = []
    if not LEAN_FILE.exists():
        return [f"Missing Lean file: {LEAN_FILE}"]
    txt = LEAN_FILE.read_text(encoding="utf-8")
    code_only = re.sub(r"/-.*?-/", "", txt, flags=re.S)
    code_only = re.sub(r"--[^\n]*", "", code_only)
    if re.search(r"\bsorry\b", code_only):
        errs.append("Lean file contains `sorry`!")
    if re.search(r"^\s*axiom\b", code_only, flags=re.M):
        errs.append("Lean file declares custom `axiom`!")
    n_thm = len(re.findall(r"^\s*theorem\s+", code_only, flags=re.M))
    if n_thm != 15:
        errs.append(f"Expected exactly 15 Lean theorem declarations in v7.0, found {n_thm}")
    lean_bin = shutil.which("lean") or r"C:\Users\Liang\.elan\bin\lean.EXE"
    if not Path(lean_bin).exists():
        errs.append(f"Lean binary not found: {lean_bin}")
        return errs
    # Exit-code-based check with explicit UTF-8 decoding (fixes v6 non-zero/encoding fragilities!)
    r = subprocess.run([lean_bin, str(LEAN_FILE)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        errs.append(f"Lean compilation failed rc={r.returncode}: {r.stdout[:300]} {r.stderr[:300]}")
    if re.search(r"\berror:", r.stdout + "\n" + r.stderr, flags=re.I):
        errs.append(f"Lean reported error diagnostics: {(r.stdout + r.stderr)[:300]}")
    return errs


def check_pytest() -> list[str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/test_v7_scientific_contracts.py"],
        cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.returncode != 0:
        return [f"pytest v7 contracts failed:\n{r.stdout}\n{r.stderr}"]
    return []


def check_manuscript_and_si() -> list[str]:
    errs = []
    for p in (MS_MD, SI_MD, BIB_JSON):
        if not p.exists():
            errs.append(f"Missing required document: {p}")
    if errs:
        return errs

    ms = MS_MD.read_text(encoding="utf-8")
    si = SI_MD.read_text(encoding="utf-8")
    bib = json.loads(BIB_JSON.read_text(encoding="utf-8"))

    # 1. Title <= 90 chars
    m_title = re.match(r"^#\s+(.+)$", ms, flags=re.M)
    if not m_title:
        errs.append("Manuscript missing level-1 title (# ...)")
    else:
        title = m_title.group(1).strip()
        if len(title) > 90:
            errs.append(f"Title exceeds 90-char Nature Cities limit: {len(title)} chars")

    # 2. NO explicit ## Introduction heading
    if re.search(r"^##\s+Introduction\b", ms, flags=re.M | re.I):
        errs.append("Nature Cities forbids an explicit `## Introduction` heading!")

    # 3. Exact Nature Cities word budgets
    m_abs = re.search(r"^##\s+Abstract\s*$", ms, flags=re.M)
    m_meth = re.search(r"^##\s+Methods\s*$", ms, flags=re.M)
    m_da = re.search(r"^##\s+Data availability\s*$", ms, flags=re.M | re.I)
    if m_abs and m_meth:
        after_abs = ms[m_abs.end():m_meth.start()].strip()
        paras = [p.strip() for p in re.split(r"\n\s*\n", after_abs) if p.strip()]
        if paras:
            abs_wc = word_count(paras[0])
            main_wc = word_count("\n\n".join(paras[1:]))
            print(f"[FORMAT] Title={len(m_title.group(1).strip()) if m_title else 0} chars | Abstract={abs_wc} w | MainText={main_wc} w")
            if abs_wc > 150:
                errs.append(f"Abstract exceeds 150-word limit: {abs_wc} words")
            if main_wc > 3500:
                errs.append(f"Main Text exceeds 3,500-word limit: {main_wc} words")
    if m_meth and m_da:
        meth_wc = word_count(ms[m_meth.end():m_da.start()])
        print(f"[FORMAT] Methods={meth_wc} w")
        if meth_wc > 3000:
            errs.append(f"Methods exceeds 3,000-word limit: {meth_wc} words")

    # 4. Exact sequential 50-reference synchronization + Diakaki / NGSIM 2017 / Nie 2008 / Samandar 2023 checks
    n_bib = len(bib)
    if n_bib > 50:
        errs.append(f"Bibliography exceeds 50 references: {n_bib}")
    m_ref = re.search(r"^##\s+References\s*$", ms, flags=re.M)
    if not m_ref:
        errs.append("Missing `## References` section in manuscript!")
    else:
        ref_sec = ms[m_ref.end():]
        ref_lines = [ln.strip() for ln in ref_sec.splitlines() if re.match(r"^\d+\.\s+", ln.strip())]
        if len(ref_lines) != n_bib:
            errs.append(f"Manuscript reference count ({len(ref_lines)}) != verified bibliography ({n_bib})")
        if "Kiakaki" in ms or "Kiakaki" in si:
            errs.append("Stale misspelled author `Kiakaki` found (must be `Diakaki, C.`)!")
        if "Diakaki, C." not in ref_sec:
            errs.append("Missing corrected author `Diakaki, C.` in References!")
        if "Samandar, S." not in ref_sec or "8229485" not in ref_sec:
            errs.append("Missing Samandar (2023) Zenodo 8229485 UDOT dataset citation!")
        if "Nie, Y." not in ref_sec:
            errs.append("Missing Nie, Ma & Zhang (2008) dynamic network loading citation!")
        if "10.21949/1504477" not in ref_sec or "(2017)" not in ref_sec:
            errs.append("NGSIM citation must use DataCite publication year (2017) and DOI 10.21949/1504477!")

        body_before_refs = re.sub(r"\$\$?[^\$]+\$\$?", " ", ms[:m_ref.start()])
        cited = set()
        for grp in re.findall(r"\[(\d+(?:[–\-,\s]+\d+)*)\]", body_before_refs):
            for tok in re.split(r",\s*", grp):
                if "–" in tok or "-" in tok:
                    a, b = re.split(r"[–\-]", tok)
                    cited.update(range(int(a), int(b) + 1))
                else:
                    cited.add(int(tok))
        missing_c = set(range(1, n_bib + 1)) - cited
        oob_c = {c for c in cited if c < 1 or c > n_bib}
        if oob_c:
            errs.append(f"Out-of-bounds citation numbers: {sorted(oob_c)}")
        if missing_c:
            errs.append(f"Uncited references in bibliography: {sorted(missing_c)}")

    # 5. Zero engineering jargon / stale claims / defensive meta-governance phrases
    forbidden = [
        r"\bDEV/LOCKED_TEST\b", r"\bLOCKED_TEST\b", r"\bt4[34]\d\d\d\b",
        r"\bforensic\b", r"\bzero dropped\b", r"\bhonest audit\b", r"\buniversal cliff\b",
        r"\bfrozen winners?\b", r"\bv[3456]\.[012]\b",
        r"D:/FFFFFFFF", r"D:\\\\FFFFFFFF", r"C:/Users/",
        r"2\.30[–\-]2\.80", r"slower release wave", r"Kiakaki",
        r"gamma\s*=\s*0\.005",
    ]
    for label, doc in (("Manuscript", ms), ("SI", si)):
        for pat in forbidden:
            if re.search(pat, doc, flags=re.I):
                errs.append(f"Forbidden jargon/stale claim matched in {label}: `{pat}`")

    # 6. Code-to-SI parameter synchronization: ACI gamma = 0.01 must appear in production code & SI!
    r2_code = (ROOT / "scripts/remote/v7_audit/run_v7_r2_ca_issue_time_and_delayed_aci.py").read_text(encoding="utf-8")
    if "gamma: float = 0.01" not in r2_code or "0.01" not in si:
        errs.append("ACI step size `gamma = 0.01` synchronization check failed between code and SI!")

    # 7. TeX portability check (ZERO absolute Windows paths!)
    for tp in (MS_TEX, SI_TEX):
        if tp.exists():
            tt = tp.read_text(encoding="utf-8")
            if re.search(r"(?<![A-Za-z])[A-Za-z]:[/\\]", tt):
                errs.append(f"Absolute local path detected in {tp.name}!")

    return errs


def check_provenance_figures_and_source_data() -> list[str]:
    errs = []
    req_json = [
        "v7_r1a_udot_biff8_atspm_summary.json",
        "v7_r1b_ngsim_01s_official_summary.json",
        "v7_r1c_paris_paired_summary.json",
        "v7_r1d_austin_dir_prov_summary.json",
        "v7_r2_ca_issue_time_delayed_aci_summary.json",
        "v7_r3_fair_sumo_master_summary.json",
        "v7_r3_spatial_maps.json",
    ]
    for fn in req_json:
        if not (EV_DIR / fn).exists():
            errs.append(f"Missing v7 evidence JSON: {fn}")

    # Verify Stage V7-3 manifest completeness & physical/safety invariants
    r3_p = EV_DIR / "v7_r3_fair_sumo_master_summary.json"
    if r3_p.exists():
        r3 = json.loads(r3_p.read_text(encoding="utf-8"))
        ma = r3["manifest_integrity_audit"]
        if (
            ma["n_missing_keys"] != 0
            or ma["n_unexpected_keys"] != 0
            or ma["n_duplicate_keys"] != 0
            or ma["global_teleports_total"] != 0
            or ma["global_safety_violations_total"] != 0
            or float(ma["global_max_rho_observed"]) > 1.0 + 1e-9
            or not ma["decoupled_demand_invariance_verified"]
        ):
            errs.append(f"Stage V7-3 manifest/physics audit failed: {ma}")

    # Verify all 5 figures (PNG+PDF) AND complete all-subpanel Source Data CSVs!
    expected_panels = {
        1: {"1a", "1b", "1c", "1d"},
        2: {"2a", "2b", "2c"},
        3: {"3a", "3b", "3c", "3d"},
        4: {"4a", "4b", "4c", "4d"},
        5: {"5a", "5b", "5c", "5d"},
    }
    for k in range(1, 6):
        for ext in ("png", "pdf"):
            fp = FIG_DIR / f"Fig{k}.{ext}"
            if not fp.exists() or fp.stat().st_size < 10_000:
                errs.append(f"Missing/tiny figure: {fp}")
        sp = SD_DIR / f"Source_Data_Fig{k}.csv"
        if not sp.exists() or sp.stat().st_size < 200:
            errs.append(f"Missing/tiny Source Data CSV: {sp}")
        else:
            with sp.open("r", encoding="utf-8-sig", newline="") as f:
                panels_found = {str(r.get("panel", "")).strip() for r in csv.DictReader(f)}
            missing_p = expected_panels[k] - panels_found
            if missing_p:
                errs.append(f"Source_Data_Fig{k}.csv missing panels {sorted(missing_p)} (found {sorted(panels_found)})!")

    for pdf in (ROOT / "paper/manuscript_v7_nature_cities.pdf", ROOT / "paper/supplementary_information_v7.pdf"):
        if not pdf.exists() or pdf.stat().st_size < 50_000:
            errs.append(f"Missing/tiny compiled PDF: {pdf}")
    return errs


def main() -> int:
    all_errs = []
    for name, fn in (
        ("LEAN4_15_THEOREMS", check_lean),
        ("PYTEST_V7_CONTRACTS", check_pytest),
        ("MANUSCRIPT_SI_BIB_TEX", check_manuscript_and_si),
        ("PROVENANCE_FIGS_SOURCEDATA_PDF", check_provenance_figures_and_source_data),
    ):
        es = fn()
        print(f"[{name}] {'PASS' if not es else f'FAIL ({len(es)} errors)'}")
        for e in es:
            print(f"  - {e}")
        all_errs.extend(es)
    print(f"TOTAL_ERRORS={len(all_errs)}")
    return 0 if not all_errs else 1


if __name__ == "__main__":
    raise SystemExit(main())
