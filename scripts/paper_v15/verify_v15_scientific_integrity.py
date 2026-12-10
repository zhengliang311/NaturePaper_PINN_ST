#!/usr/bin/env python3
"""v15.0 Bounded Technical, Editorial & Source-Data Consistency Check.

Explicit scope boundary: Passing this script verifies the specific internal assertions
coded below (Lean 4 compilation of 28 finite algebraic propositions with zero warnings,
61 contract unit tests across v10..v15 including Astra's 11-vehicle Paris dead-end
counterexample, v11..v15 summary JSON invariants, V15-B surgical audit invariants,
V15-C2 strict through-tracks-only & internal-link-inclusive 600/600 parity, 9-row
canonical Table S7b sensing parity including Paris's 240/240, 239/240 and 4/240
unfitted endpoints, Nature Cities format/word limits, 62/62 sequential citations,
internal-jargon/v14-regression filters, exact consistency between plotted figure manifest
series and Source Data CSVs separating string x-labels from numeric cells, and zero PDF
right-margin overflows or sparse interior pages). It does NOT substitute for independent
peer review, sentence-by-sentence verification of all 62 references, or municipal field trials.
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
MS_MD = ROOT / "paper/manuscript_v15_nature_cities.md"
SI_MD = ROOT / "paper/supplementary_information_v15.md"
MS_PDF = ROOT / "paper/manuscript_v15_nature_cities.pdf"
SI_PDF = ROOT / "paper/supplementary_information_v15.pdf"
BIB_JSON = ROOT / "paper/v15_verified_bibliography.json"
BIB_ARCH = ROOT / "docs/audits/v15_bibliography_verification_archive.md"
FIG_DIR = ROOT / "paper/figures_v15"
SD_DIR = ROOT / "paper/source_data_v15"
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
    if n_thm != 28:
        errs.append(f"Expected 28 Lean theorems, found {n_thm}")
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
                    errs.append(f"Suspicious non-citation bracket `{m.group(0)}` outside math mode")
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
            errs.append(f"Un-math-wrapped interval/tuple `{m.group(0)}` outside math mode")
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
    if len(bib) != 62:
        errs.append(f"Expected 62 bibliography entries (incl. Lei & Candès 2021), found {len(bib)}")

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
            errs.append(f"Title contains active verb: {t_str}")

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
    print(
        f"[FORMAT] Title={len(mt.group(1).strip())} ch | Abstract={abs_wc} w | "
        f"MainProse={prose_wc} w | MainInclCapsTables={tot_wc} w | Methods={meth_wc} w | Refs={len(bib)}"
    )
    if abs_wc > 150:
        errs.append(f"Abstract {abs_wc} > 150 words")
    if "13,992" in paras[0]:
        errs.append("Cumulative run count 13,992 should live in Methods rather than Abstract")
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
            errs.append(f"Un-math-wrapped numeric interval in SI: `{m_si.group(0)}`")

    prose_check = ms[: (m_ca.start() if m_ca else m_da.start())]
    banned_main = [
        # Internal code/audit jargon
        r"\bLive_Conformal_1\b", r"\bCausalClearanceDetector\b", r"\bNoAbstain_AllNonZero\b",
        r"\bMondrian_Aug_IPW20\b", r"\bMondrian_Aug_Censored\b", r"\bMondrian_Cap_IPW20\b",
        r"\bMondrian_Cap_Censored\b", r"\bExAnte_NetBenefit\b", r"\bAlways_Meter\b",
        r"\bStatic_Mondrian_1\b", r"\bhard_gate_passed\b", r"\bhard\s+(?:accounting\s+)?gate\b",
        r"\bIDs\s+chk/bad\b", r"\bfallback\b", r"\b204056329#4\b", r"\b668237354\b",
        r"\bVersionID\b", r"\bmin-heap\b", r"\bdemand_hash\b", r"\btripinfo\.xml\b", r"\bsummary\.xml\b",
        r"\bCascadeWaveTheorems\.lean\b", r"\bzero test peeking\b", r"\bInfo-[0-4]\b",
        r"\bshards?\b", r"\bmanifest\b", r"\bpytest\b", r"\bt4[45]\d{3}\b", r"\bsorry\b",
        r"\bzero proof placeholders?\b", r"\bzero warnings?\b", r"\bzero custom axioms?\b",
        r"\bduplicate-rejecting\b", r"\bverified primary runs?\b", r"\bdemoted auxiliary\b",
        r"\bsuperseding prior\b", r"\bno silent overwrites?\b", r"\bkey-uniqueness check\b",
        r"\bbest-performing\b", r"\bcode-faithful\b", r"\btraci\b", r"\bsaveState\b",
        r"\bloadState\b", r"\bscheduleurm\b", r"\bc1_live_r2\b", r"\bbistabilit",
        r"\bmulti-hour\b", r"\bunified operating law\b", r"\bcomplete(?:ly)? restores?\b",
        r"\bplatoon FPR\b", r"\blowers? urban density\b", r"\bv1[0-5]\.\d\b", r"\bv[789]\.0\b",
        r"\b911 (?:grade-separated )?overpasses\b", r"\b5,?941 (?:grade-separated )?overpasses\b",
        r"\bzero gridlock\b", r"\bforward-propagating release wave\b", r"\bexact Boeing WCC\b",
        r"version control prior to job launch", r"index\s*%\s*5", r"zero calibration or live leakage",
        # Legacy stale numbers & v13/v14 regressions
        r"\b46\.1%", r"\b55\.4%", r"\b0\.4847\b", r"\b0\.7685\b", r"\b0\.7793\b",
        r"\b0\.5877\b", r"\b0\.7069\b", r"\b0\.8065\b", r"\b0\.8229\b",
        r"t_0\s*\+\s*69", r"t_i\s*\+\s*69", r"19\.65,\s*20\.83",
        r"passing vehicles yield", r"at least 10 calibration positives", r"\$P\s*=\s*0\$",
        r"92\.7%\s*(?:physical|recovery|wake|of)", r"failed\s+0/9",
        r"exact unrounded", r"bit-identical micro-?state",
        r"strictly\s+(?:after|post)\s+clearance\s*\(13/13\)",
        r"\b0\.404281\b",
        # v14 Astra catches strictly prevented from regressing
        r"67\.1%–72\.8%", r"bounded-mixing", r"is worth its traffic cost",
        r"When a brief street blockage clears", r"4\.5\s*(?:e-|\\times\s*10\^\{-)13",
        r"9\.0\s*(?:e-|\\times\s*10\^\{-)13",
    ]
    for pat in banned_main:
        m = re.search(pat, prose_check, flags=re.I)
        if m:
            errs.append(f"Banned jargon/regression in main text: `{m.group(0)}` (pattern `{pat}`)")

    banned_si = [
        r"official_metadata_and_abstract", r"carried_forward_not_fulltext_audited",
        r"\bt4[45]\d{3}\b", r"\b[0-9a-f]{16,}\b", r"2026-12-0[56789]T\d{2}:\d{2}",
        r"\b86,856\s*B\b", r"\bzero proof placeholders?\b", r"\bzero custom axioms?\b",
        r"\bscheduleurm\b", r"\bdemoted auxiliary\b", r"\bsuperseding prior audit\b",
        r"\bduplicate-rejecting\b", r"\bNoAbstain_AllNonZero\b", r"\bcode-faithful\b",
        r"\bhard_gate_passed\b", r"\bhard\s+(?:accounting\s+)?gate\b", r"\bIDs\s+chk/bad\b",
        r"\bStatic_Mondrian_1\b", r"\b204056329#4\b", r"\b668237354\b", r"\bfallback\b",
        r"t_0\s*\+\s*69", r"t_i\s*\+\s*69", r"19\.65,\s*20\.83", r"19\.646,\s*20\.835",
        r"9\.124,\s*10\.282", r"\$P\s*=\s*0\$", r"E_crit\s+U\s+\{e_blk\}",
        r"\b0\.4847\b", r"\b0\.7685\b", r"\b0\.7793\b",
        r"\b0\.5877\b", r"\b0\.7069\b", r"\b0\.8065\b", r"\b0\.8229\b",
        r"failed\s+0/9", r"exact unrounded",
        r"version control prior to job launch", r"index\s*%\s*5",
        r"Paris 0%\s*\|\s*All three targets\s*\|\s*100\.0%",
        r"4\.5\s*(?:e-|\\times\s*10\^\{-)13", r"9\.0\s*(?:e-|\\times\s*10\^\{-)13",
    ]
    for pat in banned_si:
        m = re.search(pat, si, flags=re.I)
        if m:
            errs.append(f"Banned audit/regression token in submission SI: `{m.group(0)}` (pattern `{pat}`)")

    # Direct sensing-tier AUROC parity + Paris 3-endpoint separation in SI
    c1_11_p = EV11 / "v11_c1_unified_endpoint_and_live_mondrian.json"
    if c1_11_p.exists():
        p1 = json.loads(c1_11_p.read_text(encoding="utf-8"))["part1_phys_collect_summary"]["cities"]
        for ckey, tkey in (
            ("slc_700e_sb_osm", "y_phys_25m"),
            ("slc_700e_sb_osm", "y_phys_25m_sust5s"),
            ("slc_700e_sb_osm", "y_recv_50"),
            ("barcelona_imd_1875", "y_phys_25m_sust5s"),
            ("barcelona_imd_1875", "y_recv_50"),
        ):
            st = p1[ckey]["sensing_tier_comparison"][tkey]
            for tier in ("point_loop_only_no_nblk", "point_loop_plus_nblk", "full_link_no_nblk", "full_link_plus_nblk"):
                sval = f"{float(st[tier]['test_auroc']):.4f}"
                if sval not in si:
                    errs.append(f"Missing frozen sensing AUROC `{sval}` ({ckey}/{tkey}/{tier}) in SI")
    for req_si in ("240/240", "239/240", "4/240", "0.0625", "67.0%–73.0%"):
        if req_si not in si:
            errs.append(f"Missing required v15 SI disclosure `{req_si}`")

    required_main = [
        ("80.34%", "Must disclose short-incident PPV* upper value 80.34%"),
        ("increases urban density", "Wang et al. (2024) direction"),
        ("Horvitz", "Must cite Horvitz & Thompson (1952)"),
        ("Lakkaraju", "Must cite Lakkaraju et al. (2017) selective labels"),
        ("Perdomo", "Must cite Perdomo et al. (2020) performative prediction"),
        ("Brown", "Must cite Brown et al. (2022) stateful performative prediction"),
        ("Bojinov", "Must cite Bojinov, Simchi-Levi & Zhao (2023) switchback carryover"),
        ("Murphy", "Must cite Murphy (2003) dynamic treatment regimes"),
        ("Shapley", "Must cite Shapley (1953)"),
        ("Lei", "Must cite Lei & Candès (2021) counterfactual conformal inference"),
        ("8.72", "Must report Paris narrow-shadow reversal -8.72 pp"),
        ("20/246", "Must separate Lankershim pre-red already-crossed"),
        ("29.54", "Must disclose SLC 0% FixedHold sign reversal (-29.54 veh-h)"),
        ("162.1", "Must report oneway-directed 40-city signal chain median 162.1 m"),
        ("79/142", "Must report conditional share 79/142 alongside 79/200"),
        ("180.86", "Must retain SLC 20% ex-ante transfer loss (-180.86 veh-h)"),
        ("5.73", "Must report direct Barcelona upstream cross-street contrast IPW20 - Always (+5.73)"),
        ("3.03", "Must report direct Barcelona upstream cross-street contrast IPW20 - Censored (+3.03)"),
        ("13.96", "Must report Barcelona shift delay increase (+13.96)"),
        ("14.49", "Must report Barcelona symmetric Shapley probe share (+14.49)"),
        ("8.35", "Must report exploratory paired post-minus-in contrast (+8.35)"),
        ("67.0%–73.0%", "Must report full 3-world SLC negative coverage range 67.0%-73.0%"),
        ("0.0625", "Must report exact sign-flip P=0.0625 on SLC 20% external baseline"),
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
    ]
    for jp in req_json:
        if not jp.exists():
            errs.append(f"Missing required evidence JSON: {jp.name}")

    if not errs:
        vb15 = json.loads((EV15 / "v15_b_surgical_audit.json").read_text(encoding="utf-8"))
        bcn_pi = vb15["post_minus_in_and_spatial_bins"]["paired_post_minus_in"]["bcn1875_b0"]
        if not math.isclose(float(bcn_pi["post_minus_in_mean"]), 8.35, abs_tol=0.02):
            errs.append(f"V15-B BCN post-minus-in mean unexpected: {bcn_pi['post_minus_in_mean']}")
        if bcn_pi["formula_vs_direct_sd_err"] is not None and float(bcn_pi["formula_vs_direct_sd_err"]) > 1e-4:
            errs.append(f"V15-B formula vs direct SD mismatch: {bcn_pi['formula_vs_direct_sd_err']}")
        sw_ext = vb15["same_world_exact_sign_flip"]["slc_b20"]["external_baseline"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["exact_sign_flip_detail"]
        if not math.isclose(float(sw_ext["exact_sign_flip_p"]), 0.0625, abs_tol=1e-6):
            errs.append(f"V15-B SLC 20% external exact sign-flip P unexpected: {sw_ext['exact_sign_flip_p']}")
        if len(vb15["canonical_s7b_sensing_9rows"]["rows"]) != 9:
            errs.append("V15-B canonical Table S7b does not have 9 rows")

        c2_15 = json.loads((EV15 / "v15_c2_through_and_internal_lane_audit.json").read_text(encoding="utf-8"))
        if not (
            c2_15["unique_keys"] == 600
            and c2_15["duplicates"] == 0
            and c2_15["fallback_links_added"] == 0
            and c2_15["dead_end_lanes_excluded_from_strict_through"] is True
            and c2_15["teleports"] == 0
            and c2_15["safety_violations"] == 0
        ):
            errs.append("V15-C2 strict through+internal audit integrity failed")
        for ck, cv in c2_15["cities"].items():
            if cv["v12_primary_ids_checked"] != 200 or cv["v12_primary_mismatches"] != 0:
                errs.append(f"V15-C2 primary parity mismatch on {ck}: {cv['v12_primary_ids_checked']}/{cv['v12_primary_mismatches']}")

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
    sys.path.insert(0, str(ROOT / "scripts/paper_v15"))
    import build_nature_v9_pdfs as v9pdf
    import build_nature_v15_pdfs as v15pdf
    for pdfp in (MS_PDF, SI_PDF):
        if not pdfp.exists():
            errs.append(f"Missing compiled PDF: {pdfp.name}")
        else:
            ovs = v9pdf.check_pdf_right_margin_overflow(pdfp)
            if ovs:
                errs.append(f"{pdfp.name} has {len(ovs)} right-margin overflow(s): {ovs[0]}")
            sp = v15pdf.check_pdf_sparse_pages(pdfp)
            if sp:
                errs.append(f"{pdfp.name} has sparse interior orphan page(s): {sp}")
    return errs


def main() -> int:
    total = 0
    for name, fn in (
        ("LEAN4_28_THEOREMS_ZERO_WARN", check_lean),
        ("PYTEST_61_CONTRACTS", check_pytest),
        ("MANUSCRIPT_SI_BIB_SENSING_JARGON", check_manuscript_and_si),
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
