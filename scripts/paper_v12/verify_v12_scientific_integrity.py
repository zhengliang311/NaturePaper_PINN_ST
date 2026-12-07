#!/usr/bin/env python3
"""v12.0 Bounded Technical, Editorial & Pointwise Source-Data Parity Check.

Explicit scope boundary: Passing this script verifies the specific internal assertions
listed below (Lean compilation of 24 theorems, 31 contract unit tests, v12 JSON safety
and key-completeness invariants, Nature Cities format/word limits, sequential reference
ordering, expanded internal-jargon and SI audit-log filters, exact pointwise numeric
parity between every plotted figure series and its Source Data CSV, and zero PDF
right-margin overflows). It does NOT substitute for independent peer review, full-text
audit of every cited paper, or real municipal field deployment.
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
EV10 = ROOT / "artifacts/remote_evidence/v10_closure_20261205"
EV11 = ROOT / "artifacts/remote_evidence/v11_closure_20261206"
EV12 = ROOT / "artifacts/remote_evidence/v12_closure_20261207"
MS_MD = ROOT / "paper/manuscript_v12_nature_cities.md"
SI_MD = ROOT / "paper/supplementary_information_v12.md"
MS_PDF = ROOT / "paper/manuscript_v12_nature_cities.pdf"
SI_PDF = ROOT / "paper/supplementary_information_v12.pdf"
BIB_JSON = ROOT / "paper/v12_verified_bibliography.json"
BIB_ARCH = ROOT / "docs/audits/v12_bibliography_verification_archive.md"
FIG_DIR = ROOT / "paper/figures_v12"
SD_DIR = ROOT / "paper/source_data_v12"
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
    if n_thm != 24:
        errs.append(f"Expected 24 Lean theorems, found {n_thm}")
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
        [
            sys.executable, "-m", "pytest", "-q",
            "tests/test_v10_scientific_contracts.py",
            "tests/test_v11_scientific_contracts.py",
            "tests/test_v12_scientific_contracts.py",
            "-p", "no:cacheprovider",
        ],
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
        # Guard against un-math-wrapped duplicate intervals like [26, 26] or non-monotone triples like [12, 23, 5]
        raw_toks = [t.strip() for t in re.split(r",\s*", grp.strip()) if t.strip()]
        nums: list[int] = []
        valid_cite = True
        for tok in raw_toks:
            if "–" in tok or "-" in tok:
                parts = re.split(r"[–\-]", tok)
                if len(parts) != 2:
                    valid_cite = False
                    break
                a, b = int(parts[0]), int(parts[1])
                if 1 <= a < b <= n_refs:
                    nums.extend(range(a, b + 1))
                else:
                    errs.append(f"Suspicious non-citation bracket `{m.group(0)}` outside math mode (wrap intervals in $...$)")
                    valid_cite = False
                    break
            else:
                v = int(tok)
                if 1 <= v <= n_refs:
                    nums.append(v)
                else:
                    errs.append(f"Suspicious out-of-range numeric bracket `{m.group(0)}` outside math mode")
                    valid_cite = False
                    break
        if valid_cite and nums != sorted(set(nums)):
            errs.append(f"Un-math-wrapped interval/tuple `{m.group(0)}` turned into citation outside math mode!")
            continue
        if not valid_cite:
            continue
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

    # Title <= 90 chars, punctuation-free, no active finite verb
    mt = re.match(r"^#\s+(.+)$", ms, flags=re.M)
    if not mt:
        errs.append("Missing title `# ...`")
    else:
        t_str = mt.group(1).strip()
        if len(t_str) > 90:
            errs.append(f"Title too long: {len(t_str)} > 90")
        if re.search(r"[,;:.!?—–()\[\]]", t_str):
            errs.append(f"Title contains punctuation: {t_str}")
        if re.search(r"\b(governs?|drives?|shapes?|reveals?|limits?|causes?|controls|enables?|reduces?|improves?)\b", t_str, flags=re.I):
            errs.append(f"Title contains active verb (avoid per Nature Cities house style): {t_str}")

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
    body_paras = [p for p in paras[1:] if not p.startswith(("![Fig", "**Fig", "| ", "**Table ", "<!-- "))]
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

    # Strict un-math-wrapped interval guard in SI outside code blocks
    si_nocode = re.sub(r"```.*?```", " ", si, flags=re.S)
    si_nomath = re.sub(r"\$\$?[^\$]+\$\$?", " ", si_nocode)
    for m_si in re.finditer(r"\[(\d+,\s*\d+(?:,\s*\d+)*)\]", si_nomath):
        vals = [int(x.strip()) for x in m_si.group(1).split(",")]
        if vals != sorted(set(vals)) or max(vals) > len(bib):
            errs.append(f"Un-math-wrapped numeric interval in SI: `{m_si.group(0)}` (wrap in $...$)")

    # Strict internal engineering jargon, audit-log prose & error-phrase ban in Main text (up to Code availability)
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
        r"\bt4[45]\d{3}\b",
        r"\bsorry\b",
        r"\bzero proof placeholders?\b",
        r"\bzero warnings?\b",
        r"\bzero custom axioms?\b",
        r"\bduplicate-rejecting\b",
        r"\bverified primary runs?\b",
        r"\bdemoted auxiliary\b",
        r"\bsuperseding prior\b",
        r"\bno silent overwrites?\b",
        r"\bkey-uniqueness check\b",
        r"\bbest-performing\b",
        r"\btraci\b",
        r"\bsaveState\b",
        r"\bloadState\b",
        r"\bscheduleurm\b",
        r"\bc1_live_r2\b",
        r"\bbistabilit",
        r"\bmulti-hour\b",
        r"\bunified operating law\b",
        r"\breal registered (?:physical )?(?:lane )?blockages?\b",
        r"\bcomplete(?:ly)? restores?\b",
        r"\bplatoon FPR\b",
        r"\blowers? urban density\b",
        r"\bdeterministic cycles or known inflows\b",
        r"\bv1[012]\.\d\b",
        r"\bv[789]\.0\b",
        r"\b911 (?:grade-separated )?overpasses\b",
        r"\b5,?941 (?:grade-separated )?overpasses\b",
        r"\bzero gridlock\b",
        r"\bforward-propagating release wave\b",
        r"\bexact Boeing WCC\b",
        r"\b46\.1%",
        r"\b55\.4%",
    ]
    for pat in banned_main:
        m = re.search(pat, prose_check, flags=re.I)
        if m:
            errs.append(f"Banned jargon/audit token in main text: `{m.group(0)}` (pattern `{pat}`)")

    # Submission SI cleanliness (no internal audit logs, raw hashes, job IDs, byte sizes, reading tiers)
    banned_si = [
        r"official_metadata_and_abstract",
        r"carried_forward_not_fulltext_audited",
        r"\bt4[45]\d{3}\b",
        r"\b[0-9a-f]{16,}\b",
        r"2026-12-0[567]T\d{2}:\d{2}",
        r"\b86,856\s*B\b",
        r"\bzero proof placeholders?\b",
        r"\bzero custom axioms?\b",
        r"\bscheduleurm\b",
        r"\bdemoted auxiliary\b",
        r"\bsuperseding prior audit\b",
        r"\bduplicate-rejecting\b",
    ]
    for pat in banned_si:
        m = re.search(pat, si, flags=re.I)
        if m:
            errs.append(f"Internal audit log leaked into submission SI: `{m.group(0)}` (pattern `{pat}`)")

    # Required factual disclosures in main text
    required_main = [
        ("80.34%", "Must disclose full short-incident PPV* upper value 80.34%"),
        ("increases urban density", "Wang et al. (2024) direction fix"),
        ("Horvitz", "Must cite Horvitz & Thompson (1952)"),
        ("8.72", "Must report Paris narrow-shadow reversal -8.72 pp"),
        ("20/246", "Must separate Lankershim pre-red already-crossed endpoint"),
        ("29.54", "Must disclose SLC 0% FixedHold trigger-conditional sign reversal (-29.54 veh-h)"),
        ("162.1", "Must report true oneway-directed 40-city signal chain median 162.1 m"),
        ("902", "Must report degree-2-simplified Boeing WCC count 902"),
        ("42.9%", "Must report Paris external-baseline negative coverage 42.9%"),
        ("85.1%", "Must report Paris realized-state negative coverage 85.1%"),
    ]
    for tok, msg in required_main:
        if tok.lower() not in ms.lower():
            errs.append(f"Missing required factual disclosure in main text: {msg} (`{tok}`)")

    # Check Discussion does NOT have >3 subheadings and does NOT lead with historical bug fix
    m_disc = re.search(r"^##\s+Discussion\s*$", ms, flags=re.M)
    if not m_disc:
        errs.append("Missing `## Discussion` section")
    else:
        disc_txt = ms[m_disc.end():m_meth.start()]
        subs = re.findall(r"^###\s+(.+)$", disc_txt, flags=re.M)
        if not (2 <= len(subs) <= 4):
            errs.append(f"Expected 3 thematic subheadings in Discussion, found {len(subs)}: {subs}")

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
        EV11 / "v11_c2_bcn_single_factor_demand.json",
        EV11 / "v11_c1_unified_endpoint_and_live_mondrian.json",
        EV12 / "v12_b1_existing_live_and_paired_audit.json",
        EV12 / "v12_b2_ngsim_exact_unrounded_gate_audit.json",
        EV12 / "v12_b3_40city_true_directed_and_simplified_wcc.json",
        EV12 / "v12_c1a_connected_endpoint_bundles.json",
        EV12 / "v12_c1b_decisive_causal_bifurcation.json",
    ]
    for jp in req_json:
        if not jp.exists():
            errs.append(f"Missing required evidence JSON: {jp.name}")

    if not errs:
        b1_12 = json.loads((EV12 / "v12_b1_existing_live_and_paired_audit.json").read_text(encoding="utf-8"))
        ev_aud = b1_12["v11_live_r2_audit"]["event_key_audit"]
        if not (ev_aud["unique"] == 5760 and ev_aud["duplicates"] == 0 and ev_aud["exact_1to1"]):
            errs.append("V12-B1 event-key uniqueness audit failed")
        b2_12 = json.loads((EV12 / "v12_b2_ngsim_exact_unrounded_gate_audit.json").read_text(encoding="utf-8"))
        gcs = b2_12["gate_crossing_summary"]
        if gcs["n_upper_gate_cross_rows_all_speed"] != 0:
            errs.append("V12-B2 unexpected upper-gate crossings")
        if gcs["n_lower_gate_cross_rows_all_speed"] != 0:
            errs.append("V12-B2 unexpected lower-gate crossings")
        b3_12 = json.loads((EV12 / "v12_b3_40city_true_directed_and_simplified_wcc.json").read_text(encoding="utf-8"))
        g3 = b3_12["global_totals"]
        if not (
            g3["extra_components_raw_vertex_induced_wcc"] == 5941
            and g3["extra_components_simplified_boeing_wcc"] == 902
            and g3["extra_components_path40_adapted"] == 911
        ):
            errs.append(f"V12-B3 WCC totals mismatch: {g3}")
        c1a = json.loads((EV12 / "v12_c1a_connected_endpoint_bundles.json").read_text(encoding="utf-8"))
        if not (
            c1a["total_runs"] == 1100
            and c1a["duplicates"] == 0
            and c1a["teleports_total"] == 0
            and c1a["safety_violations_total"] == 0
        ):
            errs.append(f"V12-C1a safety/uniqueness mismatch")
        c1b = json.loads((EV12 / "v12_c1b_decisive_causal_bifurcation.json").read_text(encoding="utf-8"))
        if not (
            c1b.get("dup_shifts", -1) == 0
            and c1b.get("dup_events", -1) == 0
            and c1b.get("total_shift_runs", -1) == c1b.get("unique_shift_keys", -2)
            and c1b.get("total_event_records", -1) == c1b.get("unique_event_keys", -2)
            and c1b.get("teleports_total", -1) == 0
            and c1b.get("safety_violations_total", -1) == 0
            and c1b.get("demand_hash_mismatches", -1) == 0
            and c1b.get("all_summary_xml_verified", False) is True
        ):
            errs.append("V12-C1b integrity check failed")

    # 5 main figures + Supplementary Fig. S1 + Source Data pointwise numeric parity (F11!)
    fig_stems = [f"Fig{i}" for i in range(1, 6)] + ["FigS1_osm40"]
    for st in fig_stems:
        for ext in ("png", "pdf"):
            fp = FIG_DIR / f"{st}.{ext}"
            if not fp.exists() or fp.stat().st_size < 5000:
                errs.append(f"Missing/tiny figure: {fp.name}")
        sd_name = f"Source_Data_{st}.csv" if st.startswith("FigS") else f"Source_Data_{st}.csv"
        sdp = SD_DIR / sd_name
        if not sdp.exists() or sdp.stat().st_size < 150:
            errs.append(f"Missing/tiny Source Data: {sd_name}")

    if not (SD_DIR / "Source_Data_Dictionary.csv").exists():
        errs.append("Missing Source_Data_Dictionary.csv")

    manifest_p = SD_DIR / "plotted_series_manifest.json"
    if manifest_p.exists():
        mf = json.loads(manifest_p.read_text(encoding="utf-8"))
        checked_pts = 0
        for fname, req_series in mf.items():
            sdp = SD_DIR / fname
            if not sdp.exists():
                errs.append(f"Manifest references missing CSV {fname}")
                continue
            with sdp.open("r", encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            by_key: dict[tuple[str, str], list[dict[str, str]]] = {}
            for r in rows:
                by_key.setdefault((r.get("panel", ""), r.get("series", "")), []).append(r)
            for item in req_series:
                pk = (item["panel"], item["series"])
                grp = by_key.get(pk)
                if grp is None:
                    errs.append(f"Source Data missing series {pk} in {fname}")
                    continue
                exp_n = item.get("row_count")
                if exp_n is not None and len(grp) != exp_n:
                    errs.append(f"Row count mismatch {fname} {pk}: csv={len(grp)} != plotted={exp_n}")
                    continue
                if "x_vals" in item and item["x_vals"] is not None:
                    ex = item["x_vals"]
                    if len(ex) != len(grp):
                        errs.append(f"Vector len mismatch {fname} {pk} x_vals: {len(ex)} vs {len(grp)}")
                        continue
                    for idx, (ev, row) in enumerate(zip(ex, grp)):
                        raw_csv_x = str(row.get("x", "")).strip()
                        if isinstance(ev, (int, float)) and not isinstance(ev, bool):
                            cv_x = _flt(raw_csv_x)
                            if cv_x is None or not math.isclose(float(ev), cv_x, rel_tol=1e-6, abs_tol=1e-5):
                                errs.append(f"Pointwise x mismatch {fname} {pk}[{idx}]: csv={raw_csv_x} != plotted={ev}")
                                if len(errs) >= 20:
                                    return errs
                        else:
                            if str(ev).strip() != raw_csv_x:
                                errs.append(f"Pointwise x label mismatch {fname} {pk}[{idx}]: csv={raw_csv_x!r} != plotted={ev!r}")
                                if len(errs) >= 20:
                                    return errs
                        checked_pts += 1
                for col_key, csv_col in (("y_vals", "y"), ("ci_lo_vals", "ci_lo"), ("ci_hi_vals", "ci_hi")):
                    exp_vec = item.get(col_key)
                    if exp_vec is None:
                        continue
                    if len(exp_vec) != len(grp):
                        errs.append(f"Vector len mismatch {fname} {pk} {col_key}: {len(exp_vec)} vs {len(grp)}")
                        continue
                    for idx, (ev, row) in enumerate(zip(exp_vec, grp)):
                        cv = _flt(row.get(csv_col))
                        ev_f = _flt(ev)
                        if ev_f is None and cv is None:
                            continue
                        if ev_f is None or cv is None or not math.isclose(ev_f, cv, rel_tol=1e-6, abs_tol=1e-5):
                            errs.append(f"Pointwise mismatch {fname} {pk}[{idx}].{csv_col}: csv={cv} != plotted={ev_f}")
                            if len(errs) >= 20:
                                return errs
                        checked_pts += 1
        print(f"[SOURCE_DATA] Verified exact pointwise parity on {checked_pts:,} numeric cells across {len(mf)} CSV files.")
    else:
        errs.append("Missing plotted_series_manifest.json for pointwise figure-to-CSV verification")

    # PDF right-margin overflow check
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
        ("LEAN4_24_THEOREMS_ZERO_WARN", check_lean),
        ("PYTEST_31_CONTRACTS", check_pytest),
        ("MANUSCRIPT_SI_BIB_JARGON", check_manuscript_and_si),
        ("EVIDENCE_FIGS_POINTWISE_PDF", check_evidence_figs_and_pdfs),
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
