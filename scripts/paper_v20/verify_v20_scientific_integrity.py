#!/usr/bin/env python3
"""v20.0 Bounded Technical, Editorial, Deliverable & Source-Data Consistency Check.

Explicit scope boundary: Passing this script verifies the specific internal assertions
coded below (Lean 4 compilation of 29 finite algebraic propositions with zero warnings and
synced header, 111 contract unit tests across v10..v20 [12+10+9+10+10+10+10+10+10+10+10] incl.
direct production execution of 3-city 1-to-1 movement conservation, CausalClearanceDetector,
FairNEMAControllerV8 & _apply_sawh_step, bounded 800-run Paris Rue Danton fix summary parity,
Nature Cities format/word limits, 50/50 sequential references incl. Haidar-Wehbe et al. (2025),
Noaeen et al. (2021), Han et al. (2024), Wei (2021), Huang, Viti & Tampere (2016) and Heydecker
(2004), M01-M14 disclosures, banned jargon & v15-v19 regression filters, zero stale figures_v17..v19
paths in TeX, pointwise manifest-to-CSV Source Data parity, PyMuPDF verification of embedded
Fig. S1 vector/map objects with zero placeholder text, zero PDF right-margin overflows, and
zero sparse interior pages). It does NOT substitute for independent peer review, sentence-by-
sentence verification of all 50 references, or municipal field trials.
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
MS_MD = ROOT / "paper/manuscript_v20_nature_cities.md"
MS_TEX = ROOT / "paper/manuscript_v20_nature_cities.tex"
SI_MD = ROOT / "paper/supplementary_information_v20.md"
SI_TEX = ROOT / "paper/supplementary_information_v20.tex"
MS_PDF = ROOT / "paper/manuscript_v20_nature_cities.pdf"
SI_PDF = ROOT / "paper/supplementary_information_v20.pdf"
BIB_JSON = ROOT / "paper/v20_verified_bibliography.json"
BIB_ARCH = ROOT / "docs/audits/v20_bibliography_verification_archive.md"
FIG_DIR = ROOT / "paper/figures_v20"
SD_DIR = ROOT / "paper/source_data_v20"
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
    if n_thm != 29:
        errs.append(f"Expected 29 Lean theorems, found {n_thm}")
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
            "tests/test_v13_scientific_contracts.py",
            "tests/test_v14_scientific_contracts.py",
            "tests/test_v15_scientific_contracts.py",
            "tests/test_v16_scientific_contracts.py",
            "tests/test_v17_scientific_contracts.py",
            "tests/test_v18_scientific_contracts.py",
            "tests/test_v19_scientific_contracts.py",
            "tests/test_v20_scientific_contracts.py",
            "-p", "no:cacheprovider",
        ],
        cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.returncode != 0:
        return [f"pytest failed:\n{r.stdout}\n{r.stderr}"]
    if "111 passed" not in r.stdout:
        return [f"Expected 111 passed in pytest output, got: {r.stdout.strip()}"]
    return []


def check_manuscript_and_si() -> list[str]:
    errs = []
    if not MS_MD.exists():
        return [f"Missing manuscript: {MS_MD}"]
    if not SI_MD.exists():
        return [f"Missing SI: {SI_MD}"]
    ms = MS_MD.read_text(encoding="utf-8")
    si = SI_MD.read_text(encoding="utf-8")

    # 0. Verify TeX files reference figures_v20 only (never stale figures_v17..v19)
    for tp in (MS_TEX, SI_TEX):
        if tp.exists():
            tt = tp.read_text(encoding="utf-8")
            if re.search(r"figures_v1[789]", tt):
                errs.append(f"Stale figures_v17/v18/v19 reference in {tp.name}")
            if tp == MS_TEX and "figures_v20/Fig4.pdf" not in tt:
                errs.append("MS TeX missing figures_v20/Fig4.pdf")

    # 1. Title check
    m_t = re.match(r"^#\s+(.+)$", ms, flags=re.M)
    if not m_t:
        errs.append("Missing H1 title")
        title = ""
    else:
        title = m_t.group(1).strip()
        if len(title) > 75:
            errs.append(f"Title too long: {len(title)} > 75")
        if re.search(r"[,;:.!?—–()\[\]]", title):
            errs.append(f"Title contains punctuation: {title}")

    # 2. Word-count compliance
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
    prose_wc = word_count("\n\n".join(body_paras))
    tot_wc = word_count("\n\n".join(paras[1:]))
    meth_wc = word_count(ms[m_meth.end():m_da.start()])
    if abs_wc > 150:
        errs.append(f"Abstract exceeds 150 words: {abs_wc}")
    if prose_wc > 3500:
        errs.append(f"MainProse exceeds 3,500 words: {prose_wc}")
    if meth_wc > 3000:
        errs.append(f"Methods exceeds 3,000 words: {meth_wc}")
    if "13,992" in abs_txt:
        errs.append("Abstract must not cite cumulative 13,992 runs")
    if "downstream delay" in abs_txt.lower():
        errs.append("Abstract must not use `downstream delay`")
    if "+5.73" in abs_txt or "5.73" in abs_txt:
        errs.append("Abstract must use a single comparator (no +5.73 vs Always mixed with +13.96 vs Censored)")

    # 3. Sequential citations 1..50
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
        errs.append("Missing v20_bibliography_verification_archive.md")

    print(
        f"[FORMAT] Title={len(title)} ch | Abstract={abs_wc} w | MainProse={prose_wc} w | "
        f"MainInclCapsTables={tot_wc} w | Methods={meth_wc} w | Refs={len(ref_nums)}"
    )

    # 4. Banned jargon & v14-v19 regressions
    prose_check = ms[:m_refs.start()]
    banned_main = [
        r"\bscheduleurm\b", r"\bhard_gate_passed\b", r"\bhard\s+(?:accounting\s+)?gate\b",
        r"\bIDs\s+chk/bad\b", r"\bStatic_Mondrian_1\b", r"\b204056329#4\b", r"\b668237354\b",
        r"\bfallback\b", r"\bbounded-mixing\b", r"is worth its traffic cost",
        r"When a brief street blockage clears", r"4\.5\s*(?:e-|\\times\s*10\^\{-)13",
        r"9\.0\s*(?:e-|\\times\s*10\^\{-)13", r"travel-time drop", r"61 to 59 through",
        r"P\s*>\s*0\.75", r"900-s blockages", r"(?<!non-)overlapping blockages",
        r"Across three corridors,\s*we show", r"Legacy hybrid", r"strict zero-fallback XML",
        r"California post-clearance", r"92\.7%", r"81\.0%\s+policy\s+cascade",
        r"before red onset", r"remained crossed", r"20-city representative subset",
        r"reserved for ground-truth endpoint evaluation", r"Execution-plan note:",
        r"precision \(12\.38%\)", r"issue-eligible mother incidents", r"2\.92-fold",
        r"1\.87–4\.67", r"wave-hold adds \$\+0\.74", r"Soft hold \$\+0\.74",
        r"every controller increases delay \(\$\+4\.48", r"lacks official signal",
        r"which lacks phase logs", r"figures_v1[789]",
        r"8\.95%–24\.13%", r"peak edge occupancy", r"alters the counterfactual",
        r"\b79\.365\b", r"\b256\.410\b", r"\b612\.245\b", r"\b344\.828\b",
        r"\bv8 hold\b", r"\bpre-registered\b", r"Legacy count-int",
        r"\bsame-ledger\b", r"\bunmixed\b", r"stored\s+0\.404339", r"Unmet\.\s+disagr",
        r"Independent\s+increments", r"collision\s+warnings", r"trailing.*by.*-50\.76",
        r"loses\s+33\.43", r"1\.69–1\.99", r"pending Danton-fix",
        r"joinedS_25183389_367505", r"\br_C_Danton\b", r"Wave-hold\s*>0", r"Holm\s*\$P\s*=\s*0\.9843",
    ]
    for pat in banned_main:
        m = re.search(pat, prose_check, flags=re.I)
        if m:
            errs.append(f"Banned jargon/regression in main text: `{m.group(0)}` (pattern `{pat}`)")

    banned_si = [
        r"official_metadata_and_abstract", r"carried_forward_not_fulltext_audited",
        r"\bt4[456]\d{3}\b", r"\b[0-9a-f]{16,}\b", r"2026-12-0[56789]T\d{2}:\d{2}",
        r"\bscheduleurm\b", r"\bhard_gate_passed\b", r"\bhard\s+(?:accounting\s+)?gate\b",
        r"\bIDs\s+chk/bad\b", r"\bStatic_Mondrian_1\b", r"\b204056329#4\b", r"\b668237354\b",
        r"\bfallback\b", r"\$P\s*=\s*0\$", r"4\.5\s*(?:e-|\\times\s*10\^\{-)13",
        r"9\.0\s*(?:e-|\\times\s*10\^\{-)13", r"900-s blockages", r"(?<!non-)overlapping blockages",
        r"Legacy unseeded hybrid", r"SIFIG:",
        r"strictly after reopening if and only if \$\\Phi < 1\$",
        r"before red onset", r"remained crossed", r"20-city representative subset",
        r"Execution-plan note:", r"issue-eligible mother incidents",
        r"lacks official signal", r"900±30 s onset spacing", r"run_v10_r3_same_clock_worker\.py",
        r"figures_v1[789]", r"8\.95%–24\.13%", r"peak edge occupancy",
        r"alters the counterfactual", r"\bpre-registered\b", r"Legacy count-int",
        r"\bsame-ledger\b", r"\bunmixed\b", r"Unmet\.\s+disagr", r"collision\s+warnings",
        r"loses\s+33\.43", r"1\.69–1\.99", r"pending Danton-fix",
    ]
    for pat in banned_si:
        m = re.search(pat, si, flags=re.I)
        if m:
            errs.append(f"Banned audit/regression token in submission SI: `{m.group(0)}` (pattern `{pat}`)")
    si_no_comments = re.sub(r"<!--.*?-->", "", si, flags=re.S)
    if "ALGO_BLOCK" in si_no_comments:
        errs.append("Visible non-comment ALGO_BLOCK token in submission SI Markdown")

    # 5. Required v20 disclosures
    for req_si in (
        "240/240", "239/240", "4/240", "0.0625", "67.0%–73.0%", "60 → 59", "199 → 194",
        "2/20", "3/20", "Proposition 29", "+5.60", "10–470 min", "75%", "0.001", "60 s",
        "28 s", "24 s", "stop-to-move", "$L_{\\mathrm{sig}}$ (m)", "scheduled to start",
        "20-s trailing mean", "retrospectively admitted", "did not use cycle-by-cycle executed signal",
        "8.95%–53.40%", "Inv. $p < 39.03\\%$", "Inv. $p < 0.17\\%$", "| 25% |",
        "98/320", "83/207", "64/164", "= 25$ s", "14,333", "0.5598", "1.3417",
        "Table S2b |", "Table S4b |", "Table S16d |", "first-hit reversal",
        "1.68–1.98", "1.96×", "23,112", "34.37%", "2.910", "-53.32", "-39.85",
        "overstated savings by 33.43", "+5.111", "+1.304", "+0.0004", "colliding-vehicle steps",
    ):
        if req_si not in si:
            errs.append(f"Missing required v20 SI disclosure `{req_si}`")

    required_main = [
        ("Haidar-Wehbe, S., Emerson, S. R., Aslett, L. J. M. & Liley, J.", "Holdout-set updating nearest neighbor"),
        ("Noaeen, M., Mohajerpoor, R., Far, B. H. & Ramezani, M.", "Spillback control nearest neighbor"),
        ("Han, Y., Han, Z., Ding, F., Li, F., Wang, H. & Wang, X.", "Field spillover trajectory controller"),
        ("Wei, D.", "Selective-label optimal policy nearest neighbor"),
        ("Huang, W., Viti, F. & Tampère, C. M. J.", "Direct traffic dual-control predecessor"),
        ("Heydecker, B. G.", "Signal stimulus/feedback/objective separation"),
        ("Geroliminis, N. & Skabardonis, A.", "Nearest-neighbor spillover paper"),
        ("Wu, X., Liu, H. X. & Gettman, D.", "Nearest-neighbor oversaturation paper"),
        ("Lei, L. & Candès, E. J.", "Counterfactual conformal inference"),
        ("Bojinov", "Switchback carryover"),
        ("Murphy", "Dynamic treatment regimes"),
        ("Shapley", "Shapley value"),
        ("California propagation (Fig. 2)", "Table 1 California propagation row"),
        ("California forecasting (Fig. 3)", "Table 1 California forecasting row"),
        ("Table S4b", "Paris Rue Danton fix table reference"),
        ("Rue Danton", "Paris Rue Danton fix disclosure"),
        ("148/148", "Complete Peachtree cycle distribution"),
        ("111", "Peachtree shortening count"),
        ("-0.84", "Peachtree median growth"),
        ("-23.31", "Peachtree minimum shrinkage"),
        ("12/246", "Lankershim >=10 m count"),
        ("0.5598", "UDOT whole-link LTM reversal"),
        ("35.65%", "Fig. 2a Phi>=3 incident share"),
        ("34.37%", "Fig. 2a Phi>=3 comparison share"),
        ("2.910", "Upstream unrounded Fig. 2a ratio"),
        ("1.68–1.98", "Exact CA broad shadow range"),
        ("628/321", "Exact Nov 2024 CA broad shadow integer counts"),
        ("first-hit reversal", "Paris 1-h 4-state reversal explanation"),
        ("8.95%–53.40%", "Table S5 incident-free upper range"),
        ("39.03", "Table S5 inverted 120-s upper threshold"),
        ("0.17", "Table S5 inverted 180-s upper threshold"),
        ("overstated savings by 33.43", "M61 censored overstatement wording"),
        ("13.95", "Fig. 4b SLC 0% frozen symmetric soft hold"),
        ("+49.53", "SLC 0% directional Varaiya pressure"),
        ("-5.30", "SLC 0% directional Gregoire pressure"),
        ("-53.32", "Barcelona 2x2 Soft hold interaction"),
        ("-39.85", "Barcelona 2x2 Fixed hold interaction"),
        ("+0.0369", "SLC 20% Ref. {1} bypass diverted shift"),
        ("0/44", "Barcelona actual-probe label flips vs pi_0"),
        ("+5.74", "BCN affected arterial Probe - Censored"),
        ("+5.19", "BCN critical cross Probe - Censored"),
        ("+3.03", "BCN upstream cross Probe - Censored"),
        ("+0.0004", "BCN downstream cross Probe - Censored"),
        ("+50.76", "Unified former-minus-latter Probe - Always"),
        ("+0.006", "BCN single-probe in-window affected arterial"),
        ("+5.111", "BCN single-probe post-window affected arterial"),
        ("+1.304", "BCN single-probe in-window critical cross"),
        ("+2.744", "BCN single-probe post-window critical cross"),
        ("5.73", "BCN upstream cross vs Always (secondary)"),
        ("30/597", "Nov 2024 wedge incident denominator"),
        ("10/580", "Nov 2024 wedge comparison denominator"),
        ("1.88–4.67", "Exact 5-month wedge crude ratio range"),
        ("2.91", "Exact Nov 2024 wedge crude ratio"),
        ("12.38%", "California positive-only warning issuance rate"),
        ("26.69%", "California positive-only PPV"),
        ("8.95%", "California observed prevalence"),
        ("+6.64\\%", "Barcelona 1,350 0% soft hold"),
        ("+0.93\\%", "Barcelona 1,350 20% soft hold"),
        ("+0.74\\%", "Barcelona 1,350 20% fixed hold"),
        ("-0.73\\%", "Barcelona 1,350 20% post-hoc no-hold"),
        ("20-s trailing mean", "Production recovery detector 20-s mean"),
        ("post-release sub-link growth", "Umbrella post-release wording"),
        ("did not use cycle-by-cycle executed signal", "Accurate Lankershim phrasing"),
        ("colliding-vehicle steps", "Exact TraCI collision-step wording"),
        ("https://github.com/XAITraffic/XTraffic", "California XTraffic GitHub repository"),
        ("https://www.kaggle.com/datasets/gpxlcj/xtraffic/", "California Kaggle data portal"),
        ("80.34%", "Short-incident PPV* upper value"),
        ("8.72", "Paris narrow-shadow reversal"),
        ("20/246", "Lankershim pre-release crossed"),
        ("16/246", "Lankershim post-release crossed"),
        ("10–470 min", "California variable 2*Delta follow-up window"),
        ("post-recovery hold", "Post-recovery hold phase disclosure"),
        ("scheduled to start", "Scheduled-departure cohort attribution"),
        ("29.54", "SLC 0% FixedHold sign reversal"),
        ("162.1", "40-city directed signal chain median"),
        ("60→59", "SLC same-definition through-lane 5-s count"),
        ("199→194", "Paris same-definition 5-s count"),
        ("0.3750, 0.7695, 0.9697", "Exact SLC 0% P-values"),
        ("+5.6", "Unrounded SLC 20% fixed-pi0 history mean"),
        ("13.96", "BCN shift probing cost"),
        ("14.49", "BCN Shapley probe allocation"),
        ("8.35", "Exploratory post-minus-in contrast"),
        ("67.0%–73.0%", "Full 3-world SLC negative coverage range"),
        ("0.0625", "Exact sign-flip P on SLC 20% external"),
        ("average-speed", "Austin Bluetooth average-speed drop"),
    ]
    for tok, msg in required_main:
        if tok.lower() not in ms.lower():
            errs.append(f"Missing required disclosure in main text: {msg} (`{tok}`)")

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
        EV11 / "v11_c1_unified_endpoint_and_live_mondrian.json",
        EV11 / "v11_c2_bcn_single_factor_demand.json",
        EV12 / "v12_b1_existing_live_and_paired_audit.json",
        EV12 / "v12_b2_ngsim_exact_unrounded_gate_audit.json",
        EV12 / "v12_b3_40city_true_directed_and_simplified_wcc.json",
        EV12 / "v12_c1a_connected_endpoint_bundles.json",
        EV12 / "v12_c1b_decisive_causal_bifurcation.json",
        EV13 / "v13_b_existing_c1_and_stats_audit.json",
        EV13 / "v13_c1_homogeneous_all_event_targets.json",
        EV14 / "v14_b_zero_sumo_audit.json",
        EV14 / "v14_c0_expanded_restoration_fidelity_gate.json",
        EV14 / "v14_c2_strict_xml_lane_endpoint_audit.json",
        EV14 / "v14_c1_same_ledger_time_and_spatial_decomp.json",
        EV15 / "v15_b_surgical_audit.json",
        EV15 / "v15_c2_through_and_internal_lane_audit.json",
        EV16 / "v16_exact_unrounded_s15_audit.json",
        EV20 / "v20_paris_danton_fix_summary.json",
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
        n_series = 0
        n_points = 0
        n_x_labels = 0
        n_numeric_cells = 0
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
    sys.path.insert(0, str(ROOT / "scripts/paper_v20"))
    import build_nature_v9_pdfs as v9pdf
    import build_nature_v20_pdfs as v20pdf
    import fitz

    for pdfp in (MS_PDF, SI_PDF):
        if not pdfp.exists():
            errs.append(f"Missing compiled PDF: {pdfp.name}")
        else:
            ovs = v9pdf.check_pdf_right_margin_overflow(pdfp)
            if ovs:
                errs.append(f"{pdfp.name} has {len(ovs)} right-margin overflow(s): {ovs[0]}")
            sp = v20pdf.check_pdf_sparse_pages(pdfp)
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
        ("LEAN4_29_THEOREMS_ZERO_WARN", check_lean),
        ("PYTEST_111_CONTRACTS", check_pytest),
        ("MANUSCRIPT_SI_BIB_SENSING_JARGON", check_manuscript_and_si),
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
