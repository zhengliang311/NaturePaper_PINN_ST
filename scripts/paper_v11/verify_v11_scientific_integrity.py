#!/usr/bin/env python3
"""v11.0 Bounded Technical, Editorial & Source-Data Parity Check.

Explicit scope boundary: Passing this script verifies the specific internal assertions
listed below (Lean compilation, unit fixtures, JSON schema/safety fields, word limits,
sequential reference ordering, jargon filter, 1-to-1 plotted-series presence in Source Data,
and PDF right-margin bounding boxes). It does NOT substitute for peer review, full-text
audit of every reference, or real-world municipal field deployment.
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
EV11 = ROOT / "artifacts/remote_evidence/v11_closure_20261206"
MS_MD = ROOT / "paper/manuscript_v11_nature_cities.md"
SI_MD = ROOT / "paper/supplementary_information_v11.md"
MS_PDF = ROOT / "paper/manuscript_v11_nature_cities.pdf"
SI_PDF = ROOT / "paper/supplementary_information_v11.pdf"
BIB_JSON = ROOT / "paper/v11_verified_bibliography.json"
BIB_ARCH = ROOT / "docs/audits/v11_bibliography_verification_archive.md"
FIG_DIR = ROOT / "paper/figures_v11"
SD_DIR = ROOT / "paper/source_data_v11"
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
    code = re.sub(r"/-.*?-/", "", txt, flags=re.S)
    code = re.sub(r"--[^\n]*", "", code)
    if re.search(r"\bsorry\b", code):
        errs.append("Lean file contains `sorry`")
    if re.search(r"^\s*axiom\b", code, flags=re.M):
        errs.append("Lean file declares custom `axiom`")
    n_thm = len(re.findall(r"^\s*theorem\s+", code, flags=re.M))
    if n_thm != 22:
        errs.append(f"Expected 22 Lean theorems, found {n_thm}")
    lean_bin = shutil.which("lean") or r"C:\Users\Liang\.elan\bin\lean.EXE"
    r = subprocess.run([lean_bin, str(LEAN_FILE)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        errs.append(f"Lean compile failed rc={r.returncode}: {r.stderr[:400]}")
    if "warning:" in (r.stdout + r.stderr).lower():
        errs.append(f"Lean produced warnings: {(r.stdout + r.stderr)[:300]}")
    return errs


def check_pytest() -> list[str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q",
         "tests/test_v10_scientific_contracts.py",
         "tests/test_v11_scientific_contracts.py",
         "-p", "no:cacheprovider"],
        cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.returncode != 0:
        return [f"pytest failed:\n{r.stdout}\n{r.stderr}"]
    return []


def check_sequential_citations(body_pre_ref: str, n_refs: int) -> list[str]:
    errs = []
    clean = re.sub(r"\$\$?[^\$]+\$\$?", " ", body_pre_ref)
    clean = re.sub(r"!\[[^\]]*\]\([^\)]*\)", " ", clean)
    clean = re.sub(r"\[[^\]]*\]\([^\)]*\)", " ", clean)
    max_seen = 0
    seen: set[int] = set()
    for m in re.finditer(r"\[(\d+(?:[–\-,\s]+\d+)*)\]", clean):
        grp = m.group(1)
        nums: list[int] = []
        for tok in re.split(r",\s*", grp.strip()):
            if "–" in tok or "-" in tok:
                a_s, b_s = re.split(r"[–\-]", tok)
                a, b = int(a_s), int(b_s)
                if a <= b <= n_refs:
                    nums.extend(range(a, b + 1))
                else:
                    nums = []; break
            else:
                v = int(tok)
                if 1 <= v <= n_refs:
                    nums.append(v)
                else:
                    nums = []; break
        for v in nums:
            if v not in seen:
                if v != max_seen + 1:
                    errs.append(f"Out-of-order first citation [{v}] after max [{max_seen}] in `{m.group(0)}`")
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
    bib = json.loads(BIB_JSON.read_text(encoding="utf-8"))

    # Title <= 90 chars, punctuation-free
    mt = re.match(r"^#\s+(.+)$", ms, flags=re.M)
    if not mt:
        errs.append("Missing title `# ...`")
    else:
        t_str = mt.group(1).strip()
        if len(t_str) > 90:
            errs.append(f"Title too long: {len(t_str)} > 90")
        if re.search(r"[,;:.!?—–()\[\]]", t_str):
            errs.append(f"Title contains punctuation: {t_str}")

    if re.search(r"^##\s+Introduction\b", ms, flags=re.M):
        errs.append("Nature Cities forbids explicit `## Introduction` heading")

    m_abs = re.search(r"^##\s+Abstract\s*$", ms, flags=re.M)
    m_meth = re.search(r"^##\s+Methods\s*$", ms, flags=re.M)
    m_da = re.search(r"^##\s+Data availability\s*$", ms, flags=re.M)
    m_ca = re.search(r"^##\s+Code availability\s*$", ms, flags=re.M)
    m_ref = re.search(r"^##\s+References\s*$", ms, flags=re.M)
    if not all((m_abs, m_meth, m_da, m_ref)):
        return errs + ["Missing required manuscript section headers"]

    after_abs = ms[m_abs.end():m_meth.start()].strip()
    paras = [p.strip() for p in re.split(r"\n\s*\n", after_abs) if p.strip()]
    abs_wc = word_count(paras[0])
    body_paras = [p for p in paras[1:] if not p.startswith(("![Fig", "**Figure ", "| ", "**Table "))]
    prose_wc = word_count("\n\n".join(body_paras))
    tot_wc = word_count("\n\n".join(paras[1:]))
    meth_wc = word_count(ms[m_meth.end():m_da.start()])
    print(f"[FORMAT] Title={len(mt.group(1).strip())} ch | Abstract={abs_wc} w | MainProse={prose_wc} w | MainInclCapsTables={tot_wc} w | Methods={meth_wc} w | Refs={len(bib)}")
    if abs_wc > 150:
        errs.append(f"Abstract {abs_wc} > 150 words")
    if prose_wc > 3500:
        errs.append(f"MainProse {prose_wc} > 3,500 words")
    if meth_wc > 3000:
        errs.append(f"Methods {meth_wc} > 3,000 words")

    if "[@" in ms or "[@" in si:
        errs.append("Unresolved `[@key]` citation token")
    errs.extend(check_sequential_citations(ms[:m_ref.start()], len(bib)))

    # Strict internal code / engineering jargon ban in Main prose (up to Code availability!)
    prose_check = ms[: (m_ca.start() if m_ca else m_da.start())]
    banned_main = [
        r"\bLive_Conformal_1\b",
        r"\bCausalClearanceDetector\b",
        r"\bVersionID\b",
        r"\bmin-heap\b",
        r"\bdemand_hash\b",
        r"\btripinfo\.xml\b",
        r"\bsummary\.xml\b",
        r"\bCascadeWaveTheorems\.lean\b",
        r"\bzero test peeking\b",
        r"\bInfo-[0-4]\b",
        r"\bshards?\b",
        r"\bmanifest\b",
        r"\bpytest\b",
        r"\bt44\d{3}\b",
        r"\bsorry\b",
        r"\bbistabilit",
        r"\bmulti-hour\b",
        r"\bunified operating law\b",
        r"\breal registered (?:physical )?(?:lane )?blockages?\b",
        r"\bcomplete(?:ly)? restores?\b",
        r"\bplatoon FPR\b",
        r"\blowers? urban density\b",
        r"\bdeterministic cycles or known inflows\b",
        r"\bv1[01]\.\d\b",
        r"\bv[789]\.0\b",
        r"\b911 (?:grade-separated )?overpasses\b",
        r"\bzero gridlock\b",
        r"\bforward-propagating release wave\b",
    ]
    for pat in banned_main:
        m = re.search(pat, prose_check, flags=re.I)
        if m:
            errs.append(f"Banned jargon/error token in main text: `{m.group(0)}` (pattern `{pat}`)")

    # Key factual checks (R06, R21, R22, Paris reversal, Lankershim 20/16/0)
    required_main = [
        ("80.34%", "Must include full short-incident PPV* upper value 80.34% (R06)"),
        ("increases urban density", "Wang et al. (2024) direction fix (R21)"),
        ("Horvitz", "Must cite Horvitz & Thompson 1952 (R22)"),
        ("8.72", "Must report Paris narrow-shadow reversal -8.72 pp"),
        ("20/246", "Must separate Lankershim pre-red already-crossed endpoint"),
    ]
    for tok, msg in required_main:
        if tok.lower() not in ms.lower():
            errs.append(f"Missing required factual item in main text: {msg} (token `{tok}`)")

    # Ensure bibliography reading-tier archive is NOT embedded inside SI
    if "official_metadata_and_abstract" in si or "carried_forward_not_fulltext_audited" in si:
        errs.append("Internal reading-tier table leaked into submission SI")

    return errs


def check_evidence_figs_and_pdfs() -> list[str]:
    errs = []
    req_json = [
        EV11 / "v11_b1_identity_and_stats_closure.json",
        EV11 / "v11_c2_bcn_single_factor_demand.json",
        EV11 / "v11_c1_unified_endpoint_and_live_mondrian.json",
        EV11 / "v11_c3_ngsim_conservative_bounds.json",
        EV11 / "v11_c3_40city_topology_audit.json",
    ]
    for jp in req_json:
        if not jp.exists():
            errs.append(f"Missing v11 evidence JSON: {jp.name}")
    if not errs:
        b1 = json.loads((EV11 / "v11_b1_identity_and_stats_closure.json").read_text(encoding="utf-8"))
        if not b1["identity_audit_no_silent_overwrite"]["all_v10_1_exact_1to1"]:
            errs.append("B1 identity audit reports v10.1 non-1-to-1 keys!")
        c2 = json.loads((EV11 / "v11_c2_bcn_single_factor_demand.json").read_text(encoding="utf-8"))
        if not (c2["total_runs"] == 800 and c2["exact_1to1_set_equality"] and c2["teleports_total"] == 0 and c2["safety_violations_total"] == 0):
            errs.append("C2 single-factor BCN audit failed safety/completeness invariant")
        c1 = json.loads((EV11 / "v11_c1_unified_endpoint_and_live_mondrian.json").read_text(encoding="utf-8"))
        p2 = c1["part2_live_continuous_shifts"]
        if not (p2["exact_1to1_set_equality"] and p2["duplicates"] == 0 and p2["teleports_total"] == 0 and p2["safety_violations_total"] == 0 and p2["demand_hash_mismatches"] == 0):
            errs.append("C1 live continuous shift audit failed safety/completeness invariant")

    # Figures + Source Data 1-to-1 panel/series parity!
    manifest_p = SD_DIR / "plotted_series_manifest.json"
    for i in range(1, 7):
        for ext in ("png", "pdf"):
            fp = FIG_DIR / f"Fig{i}.{ext}"
            if not fp.exists() or fp.stat().st_size < 5000:
                errs.append(f"Missing/tiny figure: {fp.name}")
        sdp = SD_DIR / f"Source_Data_Fig{i}.csv"
        if not sdp.exists() or sdp.stat().st_size < 200:
            errs.append(f"Missing/tiny Source Data: {sdp.name}")
    if not (SD_DIR / "Source_Data_Dictionary.csv").exists():
        errs.append("Missing Source_Data_Dictionary.csv")
    if manifest_p.exists():
        mf = json.loads(manifest_p.read_text(encoding="utf-8"))
        for fname, req_series in mf.items():
            sdp = SD_DIR / fname
            if not sdp.exists():
                errs.append(f"Manifest references missing CSV {fname}")
                continue
            with sdp.open("r", encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            present = {(r.get("panel", ""), r.get("series", "")) for r in rows}
            for item in req_series:
                pk = (item["panel"], item["series"])
                if pk not in present:
                    errs.append(f"Source Data parity gap in {fname}: missing plotted series {pk}")
    else:
        errs.append("Missing plotted_series_manifest.json for 1-to-1 figure-to-CSV check")

    # PDF right-margin check
    sys.path.insert(0, str(ROOT / "scripts/paper_v9"))
    import build_nature_v9_pdfs as v9pdf
    for pdfp in (MS_PDF, SI_PDF):
        if not pdfp.exists():
            errs.append(f"Missing compiled PDF: {pdfp.name}")
        else:
            ovs = v9pdf.check_pdf_right_margin_overflow(pdfp)
            if ovs:
                errs.append(f"{pdfp.name} has {len(ovs)} right-margin overflow(s): {ovs[0]}")
    return errs


def main() -> int:
    total = 0
    for name, fn in (
        ("LEAN4_22_THEOREMS_ZERO_WARN", check_lean),
        ("PYTEST_V10_AND_V11_CONTRACTS", check_pytest),
        ("MANUSCRIPT_SI_BIB_JARGON", check_manuscript_and_si),
        ("EVIDENCE_FIGS_PARITY_PDF", check_evidence_figs_and_pdfs),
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
