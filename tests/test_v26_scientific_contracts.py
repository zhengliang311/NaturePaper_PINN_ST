#!/usr/bin/env python3
"""v26.0 Scientific, Editorial, Visual & Curated-SI Contract Tests (Option B, zero new sims)."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import re

import fitz

ROOT = Path(__file__).resolve().parents[1]
MS_MD = ROOT / "paper/manuscript_v26_nature_cities.md"
SI_MD = ROOT / "paper/supplementary_information_v26.md"
MS_TEX = ROOT / "paper/manuscript_v26_nature_cities.tex"
SI_TEX = ROOT / "paper/supplementary_information_v26.tex"
MS_PDF = ROOT / "paper/manuscript_v26_nature_cities.pdf"
SI_PDF = ROOT / "paper/supplementary_information_v26.pdf"
FIG_DIR = ROOT / "paper/figures_v26"
SD_DIR = ROOT / "paper/source_data_v26"
EV25 = ROOT / "artifacts/remote_evidence/v25_closure_20261219"


def _word_count(text: str) -> int:
    clean = re.sub(r"```.*?```", " ", text, flags=re.S)
    clean = re.sub(r"!\[[^\]]*\]\([^\)]*\)", " ", clean)
    clean = re.sub(r"\[[^\]]*\]\([^\)]*\)", " ", clean)
    clean = re.sub(r"\$\$?[^\$]+\$\$?", " MATH ", clean)
    clean = re.sub(r"[#*_`|]", " ", clean)
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-–—]*", clean))


def test_v26_dual_word_count_slimdown_and_50_refs() -> None:
    ms = MS_MD.read_text(encoding="utf-8")
    m_abs = re.search(r"^##\s+Abstract\s*$", ms, flags=re.M)
    m_meth = re.search(r"^##\s+Methods\s*$", ms, flags=re.M)
    m_da = re.search(r"^##\s+Data availability\s*$", ms, flags=re.M)
    m_refs = re.search(r"^##\s+References\s*$", ms, flags=re.M)
    assert m_abs and m_meth and m_da and m_refs
    after_abs = ms[m_abs.end():m_meth.start()].strip()
    paras = [p.strip() for p in re.split(r"\n\s*\n", after_abs) if p.strip()]
    assert _word_count(paras[0]) <= 150 and len(paras[0].split()) <= 150
    body_paras = [p for p in paras[1:] if not p.startswith(("![Fig", "**Fig", "| ", "**Table "))]
    prose = "\n\n".join(body_paras)
    assert _word_count(prose) <= 3000, f"Canonical MainProse too long: {_word_count(prose)}"
    assert len(prose.split()) <= 3100, f"RawWhitespace MainProse too long: {len(prose.split())}"
    assert _word_count(ms[m_meth.end():m_da.start()]) <= 1500
    ref_nums = [int(m.group(1)) for m in re.finditer(r"^(\d+)\.\s+", ms[m_refs.end():], flags=re.M)]
    assert ref_nums == list(range(1, 51))


def test_v26_streamlined_table1_has_8_headline_rows() -> None:
    ms = MS_MD.read_text(encoding="utf-8")
    m = re.search(r"\*\*Table 1 \|.*?\n\n((?:\|.*\n)+)", ms, flags=re.S)
    assert m
    data_rows = [ln for ln in m.group(1).strip().splitlines()[2:] if ln.startswith("|")]
    assert len(data_rows) == 8, f"Expected 8 streamlined Table 1 rows, got {len(data_rows)}"
    assert "Paris 0% dev. shifts" not in m.group(1)
    assert "BCN 1,350 fixed" not in m.group(1)


def test_v26_zero_stale_v25_table_or_figure_leaks() -> None:
    for p in (MS_MD, SI_MD, MS_TEX, SI_TEX):
        txt = p.read_text(encoding="utf-8")
        assert not re.search(r"figures_v(?:1[789]|2[012345])", txt), f"Stale figure dir in {p.name}"
        assert not re.search(r"\bTable(?:s)?\s+S(?:1[2-9]|20)\b", txt), f"Stale v25 Table S12-S20 ref in {p.name}"
        assert not re.search(r"\bNote\s+[1-7]\b", txt), f"Stale v25 Note 1-7 ref in {p.name}"


def test_v26_curated_si_page_budget_and_page1_executive_dossier() -> None:
    doc = fitz.open(str(SI_PDF))
    assert 10 <= len(doc) <= 18, f"Expected curated SI 10..18 pages, got {len(doc)}"
    p1 = doc[0].get_text("text")
    assert "Executive evidence dossier for editors and referees" in p1
    assert "Q1" in p1 and "Q2" in p1 and "Q3" in p1
    full_txt = "\n".join(pg.get_text("text") for pg in doc)
    assert "Table S9a" in full_txt and "Table S11" in full_txt
    assert "Table S18b" not in full_txt
    assert "Algorithm S1" in full_txt and "Algorithm S2" in full_txt
    doc.close()


def test_v26_all_7_figures_zero_pymupdf_text_overlaps() -> None:
    stems = [f"Fig{i}" for i in range(1, 7)] + ["FigS1_osm40"]
    for st in stems:
        doc = fitz.open(str(FIG_DIR / f"{st}.pdf"))
        spans = []
        for b in doc[0].get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                for sp in ln.get("spans", []):
                    t = sp["text"].strip()
                    if t:
                        spans.append((t, fitz.Rect(sp["bbox"])))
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
        assert ov == 0, f"{st}.pdf has {ov} real text overlap(s)"


def test_v26_nature_fig1_and_upgraded_fig5_semantic_content() -> None:
    d1 = fitz.open(str(FIG_DIR / "Fig1.pdf"))
    t1 = d1[0].get_text("text")
    d1.close()
    for token in ("Q1", "Q2", "Q3", "37/44", "+13.96", "\u221210.84", "+39.92", "Kinematics (Q1)", "Closed-loop comparisons", "Q0 + Q1 > 1", "Four steps for agencies"):
        assert token in t1, f"Nature Fig1.pdf missing `{token}`"
    assert "Statistically null" not in t1 and "Stage-1" not in t1 and "Stage-2" not in t1

    d5 = fitz.open(str(FIG_DIR / "Fig5.pdf"))
    t5 = d5[0].get_text("text")
    d5.close()
    for token in ("37/44", "+7.37", "64.8%", "2.87", "0/960", "Gated"):
        assert token in t5, f"Upgraded Fig5.pdf missing `{token}`"
    assert "Dev. Paris" not in t5 and "Stage-1" not in t5 and "Stage-2" not in t5


def test_v26_fig6_embedded_font_floor_ge_6_10pt() -> None:
    dms = fitz.open(str(MS_PDF))
    found = False
    for pg in dms:
        if "Figure 6 |" in pg.get_text("text"):
            found = True
            min_emb = 999.0
            for b in pg.get_text("dict")["blocks"]:
                for ln in b.get("lines", []):
                    for sp in ln.get("spans", []):
                        tx = sp["text"].strip()
                        if tx and len(tx) > 1 and "Arial" in sp.get("font", ""):
                            min_emb = min(min_emb, float(sp["size"]))
            assert min_emb >= 6.10, f"MS PDF Fig6 embedded Arial floor {min_emb:.3f} < 6.10 pt"
    dms.close()
    assert found


def test_v26_strict_zero_right_margin_overflows_both_pdfs() -> None:
    for pdfp in (MS_PDF, SI_PDF):
        doc = fitz.open(str(pdfp))
        for pi, pg in enumerate(doc):
            for b in pg.get_text("dict")["blocks"]:
                for ln in b.get("lines", []):
                    for sp in ln.get("spans", []):
                        if sp["text"].strip():
                            assert float(sp["bbox"][2]) <= 544.0, (
                                f"{pdfp.name} p.{pi + 1} overflow x1={sp['bbox'][2]:.2f}: {sp['text'][:40]}"
                            )
        doc.close()


def test_v26_source_data_manifest_and_dictionary_integrity() -> None:
    mf = json.loads((SD_DIR / "plotted_series_manifest.json").read_text(encoding="utf-8"))
    assert len(mf) == 7
    assert "Source_Data_Fig1.csv" in mf and "Source_Data_Fig5.csv" in mf
    with (SD_DIR / "Source_Data_Fig1.csv").open("r", encoding="utf-8", newline="") as fh:
        rows1 = list(csv.DictReader(fh))
    assert any(r["panel"] == "1c_regime_synthesis" and r["series"] == "gating_delay_savings_and_bounds" for r in rows1)
    with (SD_DIR / "Source_Data_Fig5.csv").open("r", encoding="utf-8", newline="") as fh:
        rows5 = list(csv.DictReader(fh))
    assert any(r["panel"] == "5c_probe_cost" and r["series"] == "per_probe_cost_pre70_vs_unresolved" for r in rows5)
    assert any(r["panel"] == "5d_3worlds" and r["series"] == "world_true_online_pi_cont" for r in rows5)


def test_v26_preserves_v25_cryptographic_protocol_freeze_immutability() -> None:
    fm = json.loads((EV25 / "manifests/pre_dispatch_protocol_freeze.json").read_text(encoding="utf-8"))
    for rel, exp_sha in fm["files_sha256_lf"].items():
        raw_lf = (ROOT / rel).read_bytes().replace(b"\r\n", b"\n")
        actual = hashlib.sha256(raw_lf).hexdigest()
        assert actual == exp_sha, f"Frozen protocol file mutated: {rel}"


def test_v26_zero_ascii_minus_and_unbraced_exponents() -> None:
    for p in (MS_TEX, SI_TEX, SI_MD):
        txt = p.read_text(encoding="utf-8")
        assert not re.search(r"10\^-[0-9]", txt), f"Unbraced negative exponent in {p.name}"
    for pdfp in (MS_PDF, SI_PDF) + tuple(sorted(FIG_DIR.glob("*.pdf"))):
        doc = fitz.open(str(pdfp))
        for pi, pg in enumerate(doc):
            for b in pg.get_text("dict")["blocks"]:
                for ln in b.get("lines", []):
                    for sp in ln.get("spans", []):
                        t = sp["text"]
                        if re.search(r"(^|[\s(\[=,:;/])-(\d)", t) and "time-to-teleport" not in t:
                            raise AssertionError(f"ASCII hyphen-as-minus in {pdfp.name} p.{pi + 1}: {t!r}")
        doc.close()


def test_v26_primary_run_count_and_lankershim_ppv_parity() -> None:
    ms = MS_MD.read_text(encoding="utf-8")
    si = SI_MD.read_text(encoding="utf-8")
    assert "12,120 runs" in ms
    assert "**Primary core total** | **Core suites** | **12,120**" in si
    assert "16.3%/23.9%" in si and "16.3%/24.0%" not in si
    f4_txt = (SD_DIR / "Source_Data_Fig4.csv").read_text(encoding="utf-8")
    assert "SA_WH" not in f4_txt and "SoftHold" in f4_txt


def test_v26_codex_truth_audit_p0_numerical_and_aux_fixes() -> None:
    """Lock all numerical, statistical, denominator and Source Data P0 fixes from Track B1 audit."""
    ms = MS_MD.read_text(encoding="utf-8")
    si = SI_MD.read_text(encoding="utf-8")
    # P0-01, P0-02, P0-03, P0-05, P0-06, P0-07, P0-08, P0-09, P0-12, P0-13, P0-14, P0-15
    assert "61.6%–77.7%" in ms and "50.8%–77.7%" not in ms
    assert "all three active approaches" not in ms and "3/3 active pos." not in si
    assert "5.53%" in ms and "5.53%" in si
    assert "five-decimal logged-score parity" in ms and "five-decimal logged-score parity" in si
    assert "outer same-completion" in ms and "outer same-completion" in si
    assert "0.9839" in si and "0.9679" not in si
    assert "66.4%" in si and "66.5%" not in si
    assert "-21.85\\%" in ms and "-21.86" not in ms and "-225.08" in si and "-225.09" not in si and "-21.85\\%" in si
    assert "103,929/132,590" in si
    assert "Propositions 1–11, 21, 29" in si and "Propositions 1–14 (integer" not in si
    assert "66481–66519" in ms and "92974–93006" in ms

    # P0-04, P0-10, P0-11, P0-17 Source Data aux & column integrity
    f1 = (SD_DIR / "Source_Data_Fig1.csv").read_text(encoding="utf-8")
    f2 = (SD_DIR / "Source_Data_Fig2.csv").read_text(encoding="utf-8")
    f5 = (SD_DIR / "Source_Data_Fig5.csv").read_text(encoding="utf-8")
    f6 = (SD_DIR / "Source_Data_Fig6.csv").read_text(encoding="utf-8")
    fs1 = (SD_DIR / "Source_Data_FigS1_osm40.csv").read_text(encoding="utf-8")
    assert "strong_baseline_bound_all_3_active_pos" not in f1
    assert "pct=-0.50" in f2 and "pct=-26.18" in f2
    assert "guard_saturated_all_8" not in f5 and "lag_sat=7/8" in f5
    assert "min_frac=0.80" not in f6 and "min_frac=0.00" in f6
    assert "0.9839" in f6
    with (SD_DIR / "Source_Data_FigS1_osm40.csv").open("r", encoding="utf-8", newline="") as fh:
        ow_rows = [r for r in csv.DictReader(fh) if r["series"] == "city_oneway_share_pct"]
    assert len(ow_rows) == 40, f"Expected 40 per-city oneway_share rows in Source_Data_FigS1_osm40.csv, got {len(ow_rows)}"


def test_v26_unified_algorithms_and_zero_ood_revision_scars() -> None:
    """Lock P1-05 single-source algorithms and Pass 1 + v26.2 OOD revision-scar elimination."""
    ms = MS_MD.read_text(encoding="utf-8")
    si = SI_MD.read_text(encoding="utf-8")
    si_tex = SI_TEX.read_text(encoding="utf-8")
    for scar in (
        "1-step-fixed", "fixed-LTM", "fixed Newell LTM", "Tier-2", "SHA-256 pre-registered",
        "Stage-1", "Stage-2", "statistically null", "NA_zero_ctrl", "fork parity",
        "worker scripts", "External transfer", "PreActGatedProbingTheorems.lean",
    ):
        assert scar not in ms, f"OOD revision scar `{scar}` leaked into manuscript"
        assert scar not in si, f"OOD revision scar `{scar}` leaked into SI"
    assert "five-decimal logged-score parity" in si_tex
    assert "stopping once a monotone 1-s hit occurs" in si and "stopping once a monotone 1-s hit occurs" in si_tex


def test_v26_table_s11_accounts_for_archived_dev_and_parity_suites() -> None:
    si = SI_MD.read_text(encoding="utf-8")
    assert "An additional 492 shifts" in si
    assert "1,176 counterfactual branch replays" in si


def test_v26_2_dual_track_tier_s_p0_and_p1_closures() -> None:
    """Lock Track A (Gemini Web) & Track B2 (ChatGPT Web B3) P0/P1/P2 scientific & visual closures."""
    ms = MS_MD.read_text(encoding="utf-8")
    si = SI_MD.read_text(encoding="utf-8")
    # P0.1 + P2: exact 6-decimal threshold-redundancy lower bounds (never upward-rounded >= +0.0473)
    assert "+0.047270" in ms and "+0.014329" in ms and "+0.0473" not in ms
    assert "+0.047270" in si and "+0.014329" in si and "+0.0473" not in si
    assert "291/314" in ms and "292/314" in ms
    # P0.2: contracted SLC sparse-response framing (no 'statistically null' overclaim)
    assert "sparse" in ms.lower() and "smallest attainable" in ms
    # P0.3: restored adverse movement-level G - F burdens & Bonferroni vs max-|t| reconciliation
    assert "+3.70" in ms and "+1.21" in ms
    assert "+3.70" in si and "+1.21" in si
    assert "5/5" in ms and "3/5" in ms and "0/5" in ms and "0/6" in ms
    # P1: complete 4-comparator transparency, joint +4.25 gem, <=236 continuation opportunities, zero eligible negs, -23.91%
    assert "60/60" in ms and "at most 236" in ms and "-23.91" in ms
    assert "+4.25" in ms and "+4.25" in si
    assert "zero eligible negative" in ms and "zero eligible negative" in si
    # P1-E: distinct within-replay (2.9e-8) and cross-archive (6.25e-10) reconciliation bounds verified against v24 top-level JSON
    v24_p = ROOT / "artifacts/remote_evidence/v24_closure_20261219/v24_1_bcn_path_ab_summary.json"
    v24_d = json.loads(v24_p.read_text(encoding="utf-8"))
    assert "max_marginal_err" in v24_d and abs(float(v24_d["max_marginal_err"]) - 2.9e-8) < 1e-9
    assert "2.9" in ms and "2.9" in si and "6.25" in ms and "6.25" in si
    # Track A Mode A3 visual P1: Fig. 3d synced to NB_A / g_A / c_A and Fig. 3c 'outer'
    d3 = fitz.open(str(FIG_DIR / "Fig3.pdf"))
    t3 = d3[0].get_text("text")
    d3.close()
    assert "NB" in t3 and "outer +2.99" in t3 and "joint +2.99" not in t3
