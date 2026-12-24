#!/usr/bin/env python3
"""Master Nature Cities v27.0 Flagship Figure & Source Data Generator (Plan A+, zero new sims).

Architecture:
  - 5 Main Figures (100% sequential 4-Act Primary-Arena-First arc):
      * Fig1: Overview — Three-Clock Dilemma, 4-Act Primary-to-Generalization Design & Synthesis.
      * Fig2: Act I — Two-Front Wave Mechanism & Primary-Arena Probing Paradox (Barcelona).
      * Fig3: Act II — Primary-Arena Intervention: Pre-Actuation Gating, Exact Cancel-Only Isolation,
                       40-History OOS Replication & Symmetric Approach Contrasts (Barcelona).
      * Fig4: Act III — Cross-City Generalization & Failure Boundaries (Salt Lake City & Paris).
      * Fig5: Act IV — Multi-Scale Real-World Grounding Across Five Field Archives (0.1 s to 1 h).
  - 2 Extended Data Figures (embedded cleanly in curated SI + standalone PDFs/PNGs/CSVs):
      * EDFig1: Primary-Arena Envelope (Barcelona 2x2 factorial & lane stratification) & Connected-Queue Endpoints.
      * EDFig2: Virtual 6-m Loop Averaging & California 13,969-Forecast Conformal Calibration Replay.
  - 1 Supplementary Figure:
      * FigS1_osm40: Global 40-City OpenStreetMap Geometric Context (incl. 40 per-city oneway shares).

Leaves frozen v10-v26 deliverables 100% untouched.
"""

from __future__ import annotations

import csv
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/paper_v25"))
sys.path.insert(0, str(ROOT / "scripts/paper_v26"))
sys.path.insert(0, str(ROOT / "scripts/paper_v27"))

import generate_nature_v25_figures as v25f
import generate_nature_v26_figures as v26f
import v27_fig1_framework as fig1_mod
import v27_fig2_primary_paradox as fig2_mod
import v27_fig3_primary_gating as fig3_mod
import v27_fig4_cross_city_boundaries as fig4_mod
import v27_fig5_field_grounding as fig5_mod
import v27_edfigs as ed_mod

OUT_FIG = ROOT / "paper/figures_v27"
OUT_SD = ROOT / "paper/source_data_v27"


def _fix_ascii_minus_in_text(s: str) -> str:
    """Replace ASCII hyphen-as-minus on negative numbers outside $...$ math mode with Unicode U+2212."""
    parts = re.split(r"(\$[^\$]+\$)", s)
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r"(^|[\s(\[=,:;/])-(\d)", "\\1\u2212\\2", parts[i])
    return "".join(parts)


def _install_v27_save_hook() -> None:
    orig_save = v25f.save_fig

    def _v27_save_fig(fig, stem: str) -> None:
        if stem == "FigS1_osm40":
            v26f._style_figs1(fig)
        for ax in fig.axes:
            leg = ax.get_legend()
            legend_texts = leg.get_texts() if leg is not None else []
            for t in [ax.title, *ax.texts, *legend_texts]:
                old = t.get_text()
                new = _fix_ascii_minus_in_text(old)
                if new != old:
                    t.set_text(new)
        orig_save(fig, stem)

    v25f.save_fig = _v27_save_fig


def _append_city_oneway_shares() -> None:
    fn = "Source_Data_FigS1_osm40.csv"
    cities = v25f.load_json(v25f.EV12 / "v12_b3_40city_true_directed_and_simplified_wcc.json")["cities"]
    rows = []
    v25f.add_series_rows(
        fn, rows, "S1a_oneway", "city_oneway_share_pct",
        [c["name"] for c in cities],
        [c["oneway_share"] * 100.0 for c in cities],
        auxs=[f"n_oneway/n_arterial={c['n_oneway_arterial_segments']}/{c['n_arterial_segments']}" for c in cities],
        unit="percent",
    )
    with (OUT_SD / fn).open("a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)


def write_dictionary_and_manifest_v27() -> None:
    dict_rows = [
        [
            "Source_Data_Fig1.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Conceptual overview & headline benchmark summary: Barcelona 0% event-relative clock & full-shift delay milestones (1a_clock_benchmarks) and active-headroom vs sparse-response synthesis across in-sample, 40 unseen out-of-sample histories (with 95% CIs on Barcelona bars), strong-baseline G-A, and all 40 Salt Lake City per-history scatter points (1c_regime_synthesis, 1c_slc_per_history)",
        ],
        [
            "Source_Data_Fig2.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Act I theory & primary-arena probing paradox: two-front kinematic bounds (2a_kinematics), continuous-shift pre-actuation hit share with separated denominators (2b_preact_stage2), shift-average delay contributions by probe status (shift_average_cost_pre70_vs_unresolved) comparing pre-70 s already-hit vs unresolved probes with per-probe means in aux (2c_probe_cost), and Barcelona 0% single-probe time x approach x cohort breakdown (+7.00 later departures), cycle-by-cycle signal-offset persistence (43/44 first & last, 39/44 all cycles; medians first 19 s, cross-cycle 10 s, final 13 s) & 60-s shift-clock delta J(h) (2d)",
        ],
        [
            "Source_Data_Fig3.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Act II primary-arena intervention & OOS replication: exact cancel-only decomposition (G-P = [B-P] + [G-B]) & Fieller surcharge-recovery CIs (3a), pre-registered 40 unseen Barcelona histories (0% bypass, 5-s noisy sensor with 4-cell confusion counts, 20% Rossello diversion) & 20-history paired vectors for primary and unseen closed-loop arms (Fixed-timing, Always, Censored, Probe-weighted, Cancel-only, Pre-actuation-gated, Sensing-only and Noisy-sensor gated; Ex-ante, Prior-calibrated and Capped-probe sensitivity arms archived as summaries) (3a/3b), full-policy shift delay changes vs fixed timing across all 6 arms (3c), and displayed Barcelona 0% direct paired approach contrasts G-P, P-C and G-A with 4-class Bonferroni simultaneous 95% CIs, plus additional G-F data supplied (3d)",
        ],
        [
            "Source_Data_Fig4.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Act III cross-city generalization & failure boundaries: 3-city real OSM maps with assumed demand & 5-seed simulated fixed-timing mean storage fraction (4a), Salt Lake City single-target 3-world counterfactual coverage across Censored, Probe-weighted & Gated arms plus complete 4-world live vs fixed-future audit (4b), Salt Lake City trigger-conditional NB_A selection sign flip (4c), movement-level pressure (Paris Rue Danton turn included) vs upstream metering baselines across Paris, Barcelona & Salt Lake City (4d), and Salt Lake City 2x2 directional soft-hold approach matrix (4e)",
        ],
        [
            "Source_Data_Fig5.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Act IV multi-scale real-world grounding: Peachtree 0.5-s exported peak trace & complete 148/148 cycle growth distribution with outward bounds plus Lankershim stop-to-move counts (5a), UDOT Signal 7181 arrival timing, 2-lane sensitivity & 5-model matched-inflow RMSE using clock-aligned Newell-LTM vs Godunov-CTM (5b), complete 31-cell California 5-month 2D phase grid (five zero-control cells retain machine-readable NA_zero_ctrl in aux) & monthly wedge crude ratios (5c), and grain-separated California 5-min, Paris 1-h reversal & Austin 15-min matched contrasts (5d)",
        ],
        [
            "Source_Data_EDFig1.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Extended Data Fig. 1: Barcelona 2x2 demand x protocol-bundle factorial (ED1a; SoftHold clean naming), Barcelona blocked-lane stratification (ED1b), and legal end-to-end through-lane connected queue-extension taxonomy n=600 comparing 1-s primary vs 5-s sensitivity & calibration pre-70 s hits (ED1c)",
        ],
        [
            "Source_Data_EDFig2.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Extended Data Fig. 2: Virtual 6-m loop FPR/FNR, 10-s alarm PPVs and separate matched-duration FNR numerators/denominators (Peachtree 300-s NA) + UDOT Newell-LTM sub-cycle r (ED2a), California fixed-clock 6-rung sharp 2^M AUROC bounds (ED2b), Nov 2024 2x2 conformal coverage vs singleton {1} alarm recall with sharp 29-missing marginal bounds and conservative outer same-completion recall difference (+2.99 to +3.67 pp) & daily delayed Mondrian trace (ED2c), and California {1} PPV frontier against 8.95% prevalence (ED2d)",
        ],
        [
            "Source_Data_FigS1_osm40.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Supplementary Fig. S1: Complete 40-city quad-scale OSM geometric context (all 40 cities across L_all, L_sig, L_sig_dir, L_major, WCC counts and city_oneway_share_pct) (S1a), 20-city display dumbbell (S1b), and raw-vertex vs degree-2-simplified Boeing WCC vs 40-m path counts & regional descriptive shares (S1c)",
        ],
    ]
    with (OUT_SD / "Source_Data_Dictionary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["file", "columns", "description"])
        w.writerows(dict_rows)
    (OUT_SD / "plotted_series_manifest.json").write_text(json.dumps(v25f.MANIFEST, indent=2), encoding="utf-8")
    n_ser = sum(len(v) for v in v25f.MANIFEST.values())
    n_pts = sum(it["row_count"] for v in v25f.MANIFEST.values() for it in v)
    print(f"Wrote Source_Data_Dictionary.csv & plotted_series_manifest.json ({n_ser} series, {n_pts:,} exact points)")


def main() -> int:
    OUT_FIG.mkdir(parents=True, exist_ok=True)
    OUT_SD.mkdir(parents=True, exist_ok=True)

    v25f.OUT_FIG = OUT_FIG
    v25f.OUT_SD = OUT_SD
    v25f.MANIFEST.clear()

    v25f.set_nature_style()
    _install_v27_save_hook()

    fig1_mod.build_fig1(v25f)
    fig2_mod.build_fig2(v25f)
    fig3_mod.build_fig3(v25f)
    fig4_mod.build_fig4(v25f)
    fig5_mod.build_fig5(v25f)
    ed_mod.build_edfig1(v25f)
    ed_mod.build_edfig2(v25f)
    v25f.build_figs1_osm40()
    _append_city_oneway_shares()
    write_dictionary_and_manifest_v27()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
