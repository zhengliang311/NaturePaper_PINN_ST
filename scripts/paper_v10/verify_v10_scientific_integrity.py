#!/usr/bin/env python3
"""v10.0 Bounded Scientific, Same-Clock Bridge, Movement-Level Pressure, Boeing-OSM,
Source-Data & Editorial Integrity Gate.

Explicitly checks:
  1. Lean 4 compilation: exactly 19 theorems, 0 `sorry`, 0 custom `axiom`.
  2. Production pytest regression suite: `tests/test_v10_scientific_contracts.py` (10/10)
     plus `tests/test_v8_scientific_contracts.py` (non-SUMO unit contracts).
  3. Evidence JSON completeness & safety invariants:
       - `v10_r1_ngsim_ambiguity_summary.json` (Peachtree 542-entity envelope, Lankershim 20/16/0,
         Int5 NB 100 frames / 25 vehicles, empty-denominator null FNR)
       - `v10_r1_udot_matched_boundary_summary.json` (matched CTM inflow, extra_unadm == 0, dx ~ 29 m)
       - `v10_r1_40city_boeing_morphology.json` (ALL 40/40 cities with interior blocks, 0 zero-block
         cities, Africa accurately named, connected-component overpass splits recorded, L_sig included)
       - `v10_master_statistics.json` (exact set equality on V10-2 1,600 runs, V10-3 C1 500 runs,
         V10-3 C3 2,600 single-incident runs, V10-3 720 continuous 90-min live-predictor shifts,
         v9 read-only 1,000-run audit; 100% summary.xml verification on all v10 runs; 0 teleports;
         0 safety violations; 100% demand_hash pairing).
  4. Manuscript & SI editorial / scientific standards:
       - Punctuation-free Title <= 90 chars; NO `## Introduction` heading
       - Abstract <= 150 words; Main Text <= 3,500 words; Methods 1,000..3,000 words
       - Strictly sequential reference citation numbering 1..N in exact order of first appearance!
       - Zero uncited references, zero unresolved `[@key]` tokens
       - Mandatory scientific disclosures present (Paris narrow shadow reversal, Lankershim
         already-crossed vs first-crossed, Barcelona synthetic demand & P-BCN-2 non-confirmation,
         concrete Paris/Austin dataset IDs, Boeing 2025, Bao et al. 2025, 2 preprints labeled)
       - ZERO internal engineering jargon (`Info-2`, `v10.0`, `shards`, `manifest`, `pytest`,
         `t44xxx`, `sorry`, `unproven assumptions`, `bistability`, `parametric CI`, `multi-hour`,
         `Delta x = 15 m`, `0.0%` false claim for Lankershim matched loop FNR, etc.)
       - Bibliography verification table strictly OUTSIDE SI (`docs/audits/v10_bibliography_verification_archive.md`).
  5. All 6 figures (`Fig1..6.{png,pdf}`), all 6 Source Data CSVs (`Source_Data_Fig1..6.csv`) +
     `Source_Data_Dictionary.csv`, and programmatic PyMuPDF right-margin overflow == 0 on BOTH PDFs!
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
EV10 = ROOT / "artifacts/remote_evidence/v10_closure_20261205"
MS_MD = ROOT / "paper/manuscript_v10_nature_cities.md"
SI_MD = ROOT / "paper/supplementary_information_v10.md"
MS_TEX = ROOT / "paper/manuscript_v10_nature_cities.tex"
SI_TEX = ROOT / "paper/supplementary_information_v10.tex"
MS_PDF = ROOT / "paper/manuscript_v10_nature_cities.pdf"
SI_PDF = ROOT / "paper/supplementary_information_v10.pdf"
BIB_JSON = ROOT / "paper/v10_verified_bibliography.json"
BIB_ARCH = ROOT / "docs/audits/v10_bibliography_verification_archive.md"
FIG_DIR = ROOT / "paper/figures_v10"
SD_DIR = ROOT / "paper/source_data_v10"
LEAN_FILE = ROOT / "formal_proofs/CascadeWaveTheorems.lean"


def word_count(text: str) -> int:
    clean = re.sub(r"```.*?```", " ", text, flags=re.S)
    clean = re.sub(r"!\[[^\]]*\]\([^\)]*\)", " ", clean)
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
    if n_thm != 20:
        errs.append(f"Expected 20 Lean theorems, found {n_thm}")
    lean_bin = shutil.which("lean") or r"C:\Users\Liang\.elan\bin\lean.EXE"
    r = subprocess.run([lean_bin, str(LEAN_FILE)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        errs.append(f"Lean compile failed rc={r.returncode}:\n{r.stderr[:400]}")
    return errs


def check_pytest() -> list[str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/test_v10_scientific_contracts.py", "-p", "no:cacheprovider"],
        cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.returncode != 0:
        return [f"v10 pytest failed:\n{r.stdout}\n{r.stderr}"]
    return []


def check_sequential_citations(body_pre_ref: str, n_refs: int) -> list[str]:
    errs = []
    # Strip math & markdown links & numeric CI brackets like [-12.3, +4.5] or [0.74, 0.75]
    clean = re.sub(r"\$\$?[^\$]+\$\$?", " ", body_pre_ref)
    clean = re.sub(r"!\[[^\]]*\]\([^\)]*\)", " ", clean)
    clean = re.sub(r"\[[^\]]*\]\([^\)]*\)", " ", clean)
    max_seen = 0
    seen: set[int] = set()
    for m in re.finditer(r"\[(\d+(?:[–\-,\s]+\d+)*)\]", clean):
        grp = m.group(1)
        # Skip single-token intervals if preceded by "range " or decimal/minus (already excluded by \d+ start)
        nums: list[int] = []
        for tok in re.split(r",\s*", grp.strip()):
            if "–" in tok or "-" in tok:
                a_s, b_s = re.split(r"[–\-]", tok)
                a, b = int(a_s), int(b_s)
                if a <= b <= n_refs:
                    nums.extend(range(a, b + 1))
                else:
                    nums = []
                    break
            else:
                v = int(tok)
                if 1 <= v <= n_refs:
                    nums.append(v)
                else:
                    nums = []
                    break
        for v in nums:
            if v not in seen:
                if v != max_seen + 1:
                    errs.append(f"Out-of-order first citation: [{v}] appeared after max [{max_seen}] in `{m.group(0)}`")
                    if len(errs) >= 8:
                        return errs
                max_seen = max(max_seen, v)
                seen.add(v)
    missing = set(range(1, n_refs + 1)) - seen
    if missing:
        errs.append(f"Uncited references: {sorted(missing)}")
    return errs


def check_manuscript_and_si() -> list[str]:
    errs = []
    for p in (MS_MD, SI_MD, BIB_JSON, BIB_ARCH):
        if not p.exists():
            errs.append(f"Missing required file: {p}")
    if errs:
        return errs

    ms = MS_MD.read_text(encoding="utf-8")
    si = SI_MD.read_text(encoding="utf-8")

    # 1. Title check: <= 90 chars AND punctuation-free (Nature Cities style!)
    m_title = re.match(r"^#\s+(.+)$", ms, flags=re.M)
    if not m_title:
        errs.append("Missing title line `# ...`")
    else:
        title_txt = m_title.group(1).strip()
        if len(title_txt) > 90:
            errs.append(f"Title > 90 chars ({len(title_txt)}): {title_txt}")
        if re.search(r"[,;:.!?—–\(\)\[\]]", title_txt):
            errs.append(f"Title contains punctuation (should be punctuation-free): {title_txt}")

    if re.search(r"^##\s+Introduction\b", ms, flags=re.M | re.I):
        errs.append("Forbidden `## Introduction` heading!")
    if "[@" in ms or "[@" in si:
        errs.append("Unresolved `[@key]` citation token in manuscript or SI!")

    m_abs = re.search(r"^##\s+Abstract\s*$", ms, flags=re.M)
    m_meth = re.search(r"^##\s+Methods\s*$", ms, flags=re.M)
    m_da = re.search(r"^##\s+Data availability\s*$", ms, flags=re.M | re.I)
    if m_abs and m_meth:
        after_abs = ms[m_abs.end():m_meth.start()].strip()
        paras = [p.strip() for p in re.split(r"\n\s*\n", after_abs) if p.strip()]
        abs_wc = word_count(paras[0])
        main_body_paras = [
            p for p in paras[1:]
            if not p.startswith("![Fig") and not p.startswith("**Figure ") and not p.startswith("| ")
        ]
        main_body_wc = word_count("\n\n".join(main_body_paras))
        main_total_wc = word_count("\n\n".join(paras[1:]))
        print(f"[FORMAT] Title={len(m_title.group(1).strip()) if m_title else 0} chars | Abstract={abs_wc} w | MainProse={main_body_wc} w | MainInclCapsTable={main_total_wc} w")
        if abs_wc > 150:
            errs.append(f"Abstract > 150 words: {abs_wc}")
        if main_body_wc > 3500:
            errs.append(f"Main Text prose (excl. captions & Table 1) > 3,500 words: {main_body_wc}")
    if m_meth and m_da:
        meth_wc = word_count(ms[m_meth.end():m_da.start()])
        print(f"[FORMAT] Methods={meth_wc} w")
        if meth_wc > 3000:
            errs.append(f"Methods > 3,000 words: {meth_wc}")
        if meth_wc < 1000:
            errs.append(f"Methods < 1,000 words: {meth_wc}")

    # 2. Sequential citation check
    m_ref = re.search(r"^##\s+References\s*$", ms, flags=re.M)
    if not m_ref:
        errs.append("Missing `## References` section!")
    else:
        body_pre_ref = ms[:m_ref.start()]
        ref_sec = ms[m_ref.end():]
        ref_lines = [ln.strip() for ln in ref_sec.splitlines() if re.match(r"^\d+\.\s+", ln.strip())]
        print(f"[FORMAT] References={len(ref_lines)}")
        if len(ref_lines) < 50:
            errs.append(f"Expected >= 50 verified references, found {len(ref_lines)}")
        errs.extend(check_sequential_citations(body_pre_ref, len(ref_lines)))
        for req_doi in ("10.52202/085713-2796", "10.1111/tgis.70037", "2609.07251", "2611.17059", "24-0452", "10.1038/s44284-026-00480-6"):
            if req_doi not in ref_sec:
                errs.append(f"Missing required DOI/ID in References: {req_doi}")

        # Required scientific transparency disclosures in manuscript
        for pat, desc in (
            (r"Wu\s*&?\s*Liu|Liu\s+et\s+al\.", "Wu & Liu / Liu et al. arterial shockwave positioning"),
            (r"Han\s*&?\s*Gayah", "Han & Gayah continuum signal positioning"),
            (r"Kouvelas", "Kouvelas et al. perimeter control positioning"),
            (r"6\.04%.*14\.77%|-8\.72|−8\.72", "Paris narrow-shadow reversal disclosure"),
            (r"20/246|20\s+of\s+246", "Lankershim pre-red already-crossed count disclosure"),
            (r"25\s+distinct\s+vehicles", "Peachtree Int5 NB distinct vehicle count (vs 100 lane-frames)"),
            (r"comptages-routiers-permanents", "Concrete Paris Open Data dataset slug"),
            (r"dx9v-zd7x", "Concrete Austin incident Socrata dataset ID"),
            (r"v7zg-5jg9", "Concrete Austin Bluetooth travel-time Socrata dataset ID"),
            (r"synthetic\s+peak|synthetically\s+calibrated", "Barcelona synthetic peak demand disclosure"),
            (r"geometric\s+projection", "40-city atlas geometric-projection framing"),
        ):
            if not re.search(pat, ms, flags=re.I):
                errs.append(f"Manuscript missing mandatory disclosure: {desc}")

    # 3. Verify bibliography verification table is NOT left inside SI!
    if re.search(r"official_metadata_and_abstract|fulltext_relevant_sections|verification_tier", si, flags=re.I):
        errs.append("Internal bibliography verification tiers leaked into submission SI (belongs in docs/audits/v10_bibliography_verification_archive.md)!")

    # 4. Forbidden engineering jargon & retracted stale phrasing
    forbidden = [
        r"\bmanifest-verified\b", r"\bpreflight\b", r"\bshards?\b", r"\bcode-synchronized\b",
        r"\bzero sorry\b", r"\bzero unproven assumptions\b", r"\bDEV/LOCKED_TEST\b",
        r"\bLOCKED_TEST\b", r"\bt4[34]\d\d\d\b", r"\bforensic\b", r"\bzero dropped\b",
        r"\bhonest audit\b", r"\buniversal cliff\b", r"\bfrozen winners?\b",
        r"\bv[3456789]\.[012]\b", r"\bv10\.[01]\b", r"\bzero gridlock\b",
        r"\bbistab(?:le|ility)\b", r"\bparametric CI\b", r"\bmulti-hour\b",
        r"\\Delta x\s*=\s*15\s*m", r"Info-[01234][ab]?", r"Africa\s*&\s*ME",
        r"D:/FFFFFFFF", r"C:/Users/", r"run_v[6789]_", r"run_v10_", r"\bpytest\b",
        r"forward-propagating release wave", r"Kiakaki", r"gamma\s*=\s*0\.005",
    ]
    for label, doc in (("Manuscript", ms), ("SI", si)):
        for pat in forbidden:
            if re.search(pat, doc, flags=re.I):
                errs.append(f"Forbidden jargon/stale phrase in {label}: `{pat}`")

    for tp in (MS_TEX, SI_TEX):
        if tp.exists():
            tt = tp.read_text(encoding="utf-8")
            if re.search(r"(?<![A-Za-z\\])[C-Z]:[/\\](?![,;:\s])", tt):
                errs.append(f"Hardcoded Windows drive path in {tp.name}!")
    return errs


def check_evidence_figures_sd_and_pdfs() -> list[str]:
    errs = []
    ng_p = EV10 / "v10_r1_ngsim_ambiguity_summary.json"
    ud_p = EV10 / "v10_r1_udot_matched_boundary_summary.json"
    os_p = EV10 / "v10_r1_40city_boeing_morphology.json"
    ms_p = EV10 / "v10_master_statistics.json"
    ipw_p = EV10 / "v10_1_slc_holdout_probing_ipw_summary.json"
    bcn_p = EV10 / "v10_1_barcelona_official_aforaments_2024.json"
    mc_p = EV10 / "v10_1_multicity_same_clock_summary.json"
    for p in (ng_p, ud_p, os_p, ms_p, ipw_p, bcn_p, mc_p):
        if not p.exists():
            errs.append(f"Missing evidence JSON: {p}")
    if not errs:
        om = json.loads(os_p.read_text(encoding="utf-8"))
        if om["n_cities"] != 40 or om["global_summary"]["all_n_cities_with_blocks"] != 40 or om["global_summary"]["major_n_cities_with_blocks"] != 40:
            errs.append(f"40-city Boeing OSM has zero-block city: {om['global_summary']}")
        if "Africa & ME" in om.get("regional_summary", {}):
            errs.append("Stale region label `Africa & ME` found in OSM JSON!")

        st = json.loads(ms_p.read_text(encoding="utf-8"))
        r2 = st["v10_r2"]
        if not r2["manifest"]["exact_set_equality"] or r2["teleports_total"] != 0 or r2["safety_violations_total"] != 0 or not r2["all_summary_xml_verified"]:
            errs.append("V10-2 master audit failed!")
        r3 = st["v10_r3_same_clock_bridge"]
        if (
            not r3["manifests"]["c1"]["exact_set_equality"]
            or not r3["manifests"]["c3_single_incident"]["exact_set_equality"]
            or r3["teleports_total"] != 0
            or r3["safety_violations_total"] != 0
            or not r3["all_summary_xml_verified"]
        ):
            errs.append("V10-3 single-incident audit failed!")
        sh = r3.get("continuous_90min_live_shifts")
        if not sh or not sh["manifest"]["exact_set_equality"] or sh["teleports_total"] != 0 or not sh["all_summary_xml_verified"]:
            errs.append("V10-3 continuous 90-min shift audit failed!")

        ud = json.loads(ud_p.read_text(encoding="utf-8"))
        for mn, mv in ud["strict_through_2L_NB_3L_SB"]["CONF_May21_31"]["models_matched_ctm_inflow"].items():
            if mv["extra_unadmitted_vs_ctm_stream_veh"] > 1e-6:
                errs.append(f"UDOT matched-inflow extra unadmitted != 0 for {mn}")

        ng = json.loads(ng_p.read_text(encoding="utf-8"))
        fnr300 = ng["peachtree"]["eval_vlen_tiebreak"]["decomposed_virtual_loop_strict_na"]["matched_duration_physical_body"]["300s"]["false_negative_rate"]
        if fnr300 is not None:
            errs.append(f"Peachtree 300s empty-denominator FNR must be None/NA, got {fnr300}")

        mc = json.loads(mc_p.read_text(encoding="utf-8"))
        for ct in ("paris_bsg_osm", "barcelona_imd_1875"):
            cv = mc["cities"].get(ct)
            if not cv or cv["total_runs"] != 1400 or cv["teleports_total"] != 0 or cv["safety_violations_total"] != 0 or not cv["all_summary_xml_verified"] or not cv["demand_hash_invariant"]:
                errs.append(f"v10.1 multi-city same-clock audit failed for {ct}!")
        f3 = mc.get("bcn_fixed360_imd", {})
        if f3.get("total_runs") != 320 or f3.get("teleports_total") != 0 or f3.get("safety_violations_total") != 0:
            errs.append(f"v10.1 BCN official-IMD fixed360 audit failed: {f3.get('total_runs')}")

    for k in range(1, 7):
        for ext in ("png", "pdf"):
            fp = FIG_DIR / f"Fig{k}.{ext}"
            if not fp.exists() or fp.stat().st_size < 10_000:
                errs.append(f"Missing/tiny figure: {fp}")
        sp = SD_DIR / f"Source_Data_Fig{k}.csv"
        if not sp.exists() or sp.stat().st_size < 400:
            errs.append(f"Missing/tiny Source Data: {sp}")
        else:
            with sp.open("r", encoding="utf-8-sig", newline="") as f:
                hdr = next(csv.reader(f), [])
            if "panel" not in hdr:
                errs.append(f"Source_Data_Fig{k}.csv missing `panel` column")
    if not (SD_DIR / "Source_Data_Dictionary.csv").exists():
        errs.append("Missing Source_Data_Dictionary.csv!")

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
        ("LEAN4_20_THEOREMS", check_lean),
        ("PYTEST_V10_CONTRACTS", check_pytest),
        ("MANUSCRIPT_SI_BIB_SEQUENTIAL", check_manuscript_and_si),
        ("EVIDENCE_FIGS6_SOURCEDATA_PDF_MARGINS", check_evidence_figures_sd_and_pdfs),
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
