#!/usr/bin/env python3
"""v27.0 Primary-Arena-First Scientific, Editorial, Visual & Curated-SI Contract Tests (zero new sims)."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import re

import fitz

ROOT = Path(__file__).resolve().parents[1]
MS_MD = ROOT / "paper/manuscript_v27_nature_cities.md"
SI_MD = ROOT / "paper/supplementary_information_v27.md"
MS_TEX = ROOT / "paper/manuscript_v27_nature_cities.tex"
SI_TEX = ROOT / "paper/supplementary_information_v27.tex"
MS_PDF = ROOT / "paper/manuscript_v27_nature_cities.pdf"
SI_PDF = ROOT / "paper/supplementary_information_v27.pdf"
FIG_DIR = ROOT / "paper/figures_v27"
SD_DIR = ROOT / "paper/source_data_v27"
EV25 = ROOT / "artifacts/remote_evidence/v25_closure_20261219"


def _word_count(text: str) -> int:
    clean = re.sub(r"```.*?```", " ", text, flags=re.S)
    clean = re.sub(r"!\[[^\]]*\]\([^\)]*\)", " ", clean)
    clean = re.sub(r"\[[^\]]*\]\([^\)]*\)", " ", clean)
    clean = re.sub(r"\$\$?[^\$]+\$\$?", " MATH ", clean)
    clean = re.sub(r"[#*_`|]", " ", clean)
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-–—]*", clean))


def test_v27_dual_word_count_and_50_refs() -> None:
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
    assert _word_count(prose) <= 3500, f"Canonical MainProse too long: {_word_count(prose)}"
    assert len(prose.split()) <= 3550, f"RawWhitespace MainProse too long: {len(prose.split())}"
    assert _word_count(ms[m_meth.end():m_da.start()]) <= 3000
    ref_nums = [int(m.group(1)) for m in re.finditer(r"^(\d+)\.\s+", ms[m_refs.end():], flags=re.M)]
    assert ref_nums == list(range(1, 51))


def test_v27_primary_arena_first_structure_and_8_row_table1() -> None:
    ms = MS_MD.read_text(encoding="utf-8")
    assert "three-clock separation" in ms.lower()
    assert "M1" in ms and "M2" in ms and "M3" in ms
    assert "primary-arena-first" in ms.lower()
    assert "![Fig5](figures_v27/Fig5.pdf)" in ms and "![Fig6]" not in ms
    # Verify ED Fig. 1 precedes ED Fig. 2 in SI and Table 1 follows Fig. 4 in MS
    si = SI_MD.read_text(encoding="utf-8")
    assert si.index("Extended Data Fig. 1 |") < si.index("Extended Data Fig. 2 |") < si.index("Supplementary Fig. S1 |")
    assert ms.index("Figure 4 |") < ms.index("**Table 1 |") < ms.index("Figure 5 |")
    m = re.search(r"\*\*Table 1 \|.*?\n\n((?:\|.*\n)+)", ms, flags=re.S)
    assert m
    data_rows = [ln for ln in m.group(1).strip().splitlines()[2:] if ln.startswith("|")]
    assert len(data_rows) == 8, f"Expected 8 Table 1 rows, got {len(data_rows)}"
    assert "BCN 1,875 continuous shifts (0%, primary)" in data_rows[0]


def test_v27_zero_stale_v26_or_earlier_leaks() -> None:
    for p in (MS_MD, SI_MD, MS_TEX, SI_TEX):
        txt = p.read_text(encoding="utf-8")
        assert not re.search(r"figures_v(?:1[789]|2[0123456])", txt), f"Stale figure dir in {p.name}"
        assert not re.search(r"\bTable(?:s)?\s+S(?:1[2-9]|20)\b", txt), f"Stale Table S12-S20 ref in {p.name}"
        assert not re.search(r"\bNote\s+[1-7]\b", txt), f"Stale Note 1-7 ref in {p.name}"


def test_v27_curated_si_page_budget_dossier_and_three_embedded_figs() -> None:
    doc = fitz.open(str(SI_PDF))
    assert 12 <= len(doc) <= 22, f"Expected curated v27 SI (incl. 2 ED figs + S1) 12..22 pp, got {len(doc)}"
    p1 = doc[0].get_text("text")
    assert "Executive evidence dossier for editors and referees" in p1
    assert "M1" in p1 and "M2" in p1 and "M3" in p1
    full_txt = "\n".join(pg.get_text("text") for pg in doc)
    for tag in ("Extended Data Fig. 1 |", "Extended Data Fig. 2 |", "Supplementary Fig. S1 |", "Algorithm S1", "Algorithm S2", "Table S11"):
        assert tag in full_txt, f"Missing `{tag}` in SI PDF"
    doc.close()


def test_v27_all_8_figures_zero_pymupdf_text_overlaps() -> None:
    stems = [f"Fig{i}" for i in range(1, 6)] + ["EDFig1", "EDFig2", "FigS1_osm40"]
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


def test_v27_fig1_fig2_fig3_semantic_content() -> None:
    d1 = fitz.open(str(FIG_DIR / "Fig1.pdf"))
    t1 = d1[0].get_text("text")
    d1.close()
    for token in ("Q1", "Q2", "Q3", "37/44", "+13.96", "\u221210.84", "+39.92", "Primary arena: BCN", "20 in-sample + 40 unseen BCN", "Q0 + Q1 > 1", "Four steps for agencies"):
        assert token in t1, f"v27 Fig1.pdf missing `{token}`"

    d2 = fitz.open(str(FIG_DIR / "Fig2.pdf"))
    t2 = d2[0].get_text("text")
    d2.close()
    for token in ("37/44", "+7.37", "64.8%", "2.87", "43/44"):
        assert token in t2, f"v27 Fig2.pdf missing `{token}`"

    d4 = fitz.open(str(FIG_DIR / "Fig4.pdf"))
    t4 = d4[0].get_text("text")
    d4.close()
    for token in ("0/960", "Gated", "NB", "Paris"):
        assert token in t4, f"v27 Fig4.pdf missing `{token}`"


def test_v27_fig3_embedded_font_floor_ge_6_10pt() -> None:
    dms = fitz.open(str(MS_PDF))
    found = False
    for pg in dms:
        if "Figure 3 |" in pg.get_text("text"):
            found = True
            min_emb = 999.0
            for b in pg.get_text("dict")["blocks"]:
                for ln in b.get("lines", []):
                    for sp in ln.get("spans", []):
                        tx = sp["text"].strip()
                        if tx and len(tx) > 1 and "Arial" in sp.get("font", ""):
                            min_emb = min(min_emb, float(sp["size"]))
            assert min_emb >= 6.10, f"MS PDF Fig3 embedded Arial floor {min_emb:.3f} < 6.10 pt"
    dms.close()
    assert found


def test_v27_strict_zero_right_margin_overflows_both_pdfs() -> None:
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


def test_v27_source_data_manifest_8_files_and_40_city_oneway() -> None:
    mf = json.loads((SD_DIR / "plotted_series_manifest.json").read_text(encoding="utf-8"))
    assert len(mf) == 8
    for fn in ("Source_Data_Fig1.csv", "Source_Data_Fig2.csv", "Source_Data_Fig3.csv", "Source_Data_Fig4.csv", "Source_Data_Fig5.csv", "Source_Data_EDFig1.csv", "Source_Data_EDFig2.csv", "Source_Data_FigS1_osm40.csv"):
        assert fn in mf, f"Missing {fn} in manifest"
    with (SD_DIR / "Source_Data_FigS1_osm40.csv").open("r", encoding="utf-8", newline="") as fh:
        ow_rows = [r for r in csv.DictReader(fh) if r["series"] == "city_oneway_share_pct"]
    assert len(ow_rows) == 40
    ed1_txt = (SD_DIR / "Source_Data_EDFig1.csv").read_text(encoding="utf-8")
    assert "SA_WH" not in ed1_txt and "SoftHold" in ed1_txt


def test_v27_preserves_v25_cryptographic_protocol_freeze_immutability() -> None:
    fm = json.loads((EV25 / "manifests/pre_dispatch_protocol_freeze.json").read_text(encoding="utf-8"))
    for rel, exp_sha in fm["files_sha256_lf"].items():
        raw_lf = (ROOT / rel).read_bytes().replace(b"\r\n", b"\n")
        actual = hashlib.sha256(raw_lf).hexdigest()
        assert actual == exp_sha, f"Frozen protocol file mutated: {rel}"


def test_v27_zero_ascii_minus_and_unbraced_exponents() -> None:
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


def test_v27_codex_truth_audit_p0_and_v265_precision_locks() -> None:
    ms = MS_MD.read_text(encoding="utf-8")
    si = SI_MD.read_text(encoding="utf-8")
    assert "12,120 runs" in ms and "**Primary core total** | **Core suites** | **12,120**" in si
    assert "61.6%–77.7%" in ms and "50.8%–77.7%" not in ms
    assert "5.53%" in ms and "5.53%" in si
    assert "five-decimal logged-score parity" in ms and "five-decimal logged-score parity" in si
    assert "outer same-completion" in ms and "outer same-completion" in si
    assert "0.9839" in si and "0.9679" not in si
    assert "66.4%" in si and "66.5%" not in si
    assert "-21.85\\%" in ms and "-225.08" in si and "-21.85\\%" in si
    assert "+0.047270" in ms and "+0.014329" in ms and "+0.0473" not in ms
    assert "+3.70" in ms and "+1.21" in ms and "+4.25" in ms and "60/60" in ms
    assert "at most 236" in ms and "zero eligible negative" in ms and "-23.91" in ms
    assert "constructed mean-service secant speed" in ms
    assert "preserving single-step conditional IPW unbiasedness under the stated assumptions" in ms
    assert "0/226 new crossings among at-risk cycles" in ms
    assert "glides during the release wave's block transit time" in ms


def test_v27_zero_ood_revision_scars_and_unified_algorithms() -> None:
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


def test_v27_table_s11_accounts_for_archived_dev_and_parity_suites() -> None:
    si = SI_MD.read_text(encoding="utf-8")
    assert "An additional 492 shifts" in si
    assert "1,176 counterfactual branch replays" in si


def test_v27_2_codex_n1_to_n21_precision_locks() -> None:
    ms = MS_MD.read_text(encoding="utf-8")
    si = SI_MD.read_text(encoding="utf-8")
    f4_txt = (SD_DIR / "Source_Data_Fig4.csv").read_text(encoding="utf-8")
    assert not re.search(r"pHolm=0(?=[;\",\s]|$)", f4_txt) and "1.716e-10" in f4_txt
    f2_txt = (SD_DIR / "Source_Data_Fig2.csv").read_text(encoding="utf-8")
    assert "shift_average_cost_pre70_vs_unresolved" in f2_txt
    assert "per_probe_cost_pre70_vs_unresolved" not in f2_txt
    f1_txt = (SD_DIR / "Source_Data_Fig1.csv").read_text(encoding="utf-8")
    assert "1c_slc_per_history" in f1_txt
    ed2_txt = (SD_DIR / "Source_Data_EDFig2.csv").read_text(encoding="utf-8")
    assert "ED2a_ngsim_matched_dur" in ed2_txt and "NA_zero_pos" in ed2_txt
    assert "307–318" in ms and "307–317" not in ms
    assert "43/200 triggered" in ms and "67/200 triggered" in ms
    assert "43/200 triggered" in si and "67/200 triggered" in si
    assert "5.53% of full-shift affected-arterial departures" in ms
    assert "5.53% full-shift affected-arterial departures" in ms
    assert "0/640 binary disagreements in Salt Lake City" in ms
    assert "Fixed-timing, Always, Censored" in ms and "Fixed-timing, Always, Censored" in si
    dict_txt = (SD_DIR / "Source_Data_Dictionary.csv").read_text(encoding="utf-8")
    assert "shift_average_cost_pre70_vs_unresolved" in dict_txt and "Fixed-timing, Always, Censored" in dict_txt
    assert "4/0/16 $+/-/0$; 0/16/4 wins/ties/losses" in si
    assert "26,555.6 and 27,012.9" in ms
    assert "P_{\\mathrm{Holm}} = 0.0085" in ms and "P_{\\mathrm{Holm}} = 0.0007" in ms
    assert "delayed adaptive conformal singleton-$\\{1\\}$ alerting in single-event replays" in ms
    assert "With the 0% predictor held fixed, changing diversion from 0% to 20% changed 7/100" in si
