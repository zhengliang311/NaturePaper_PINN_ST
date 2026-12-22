#!/usr/bin/env python3
"""Master Nature Cities v26.1 Figure & Source Data Generator (ZERO new simulations).

Upgrades vs v25.0:
  - Fig. 1 (NEW Nature Portfolio Overview & Conceptual Framework): Urban corridor spillback
    schematic, decoupled information-vs-cost clocks (Q1->Q2->Q3), 4-stage multi-scale methodology
    & evidence boundaries, and 2-regime mechanism synthesis (headroom vs guard saturation).
  - Fig. 2 (CONSOLIDATED Empirical Q1 Physics & Field Archives): Two-front kinematics, Peachtree
    0.5-s trace & 148-cycle growth bounds, UDOT post-green arrival & 5-model matched-inflow RMSE
    (clock-aligned Newell LTM vs Godunov CTM), California 5-month cropped phase diagram & wedge
    ratios, and grain-separated CA/Paris/Austin matched contrasts.
  - Fig. 3, Fig. 4, Fig. 6, FigS1_osm40: Verified publication-grade vector figures routed cleanly
    into `paper/figures_v26/` & `paper/source_data_v26/`.
  - Fig. 5 (UPGRADED): Panel 5c replaces developmental bug-stepdown with direct pre-70 s vs
    unresolved per-probe cost split (+7.37 [64.8%] vs +4.00 [2.87x/probe]; SLC 20% exact 0);
    Panel 5d adds Gated true-online coverage cleanly without developmental Paris n=6 clutter.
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

import generate_nature_v25_figures as v25f
import v26_fig1_framework as fig1_mod
import v26_fig2_empirical as fig2_mod
import v26_fig56_panels as fig56_mod

OUT_FIG = ROOT / "paper/figures_v26"
OUT_SD = ROOT / "paper/source_data_v26"


def _fix_ascii_minus_in_text(s: str) -> str:
    """Replace ASCII hyphen-as-minus on negative numbers outside $...$ math mode with Unicode U+2212."""
    parts = re.split(r"(\$[^\$]+\$)", s)
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r"(^|[\s(\[=,:;/])-(\d)", "\\1\u2212\\2", parts[i])
    return "".join(parts)


def _install_v26_save_hook() -> None:
    """Wrap v25f.save_fig cleanly (zero mutation to v25) to enforce typographic minus & Fig 6a spacing."""
    orig_save = v25f.save_fig

    def _v26_save_fig(fig, stem: str) -> None:
        # Polish P9: widen Fig 6a left subpanel internally (preserving outer bbox so embedded Arial stays >= 6.11 pt!)
        if stem == "Fig6" and len(fig.axes) >= 2:
            ax0, ax1 = fig.axes[0], fig.axes[1]
            p0, p1 = ax0.get_position(), ax1.get_position()
            ax0.set_position([p0.x0, p0.y0, p0.width + 0.014, p0.height])
            ax1.set_position([p1.x0 + 0.014, p1.y0, p1.width - 0.014, p1.height])
        for ax in fig.axes:
            if stem == "Fig3":
                # The inherited UDOT panel pairs a starred tick with a revision note.
                labels = [tick.get_text() for tick in ax.get_xticklabels()]
                if "LTM*" in labels:
                    ax.set_xticklabels(["Newell-LTM" if s == "LTM*" else s for s in labels])
            for t in [ax.title, *ax.texts]:
                old = t.get_text()
                new = _fix_ascii_minus_in_text(old)
                if stem == "Fig3":
                    new = new.replace(" (*fixed LTM)", "").replace("fixed-LTM", "Newell-LTM").replace("1-step-fixed", "Newell-LTM")
                if new != old:
                    t.set_text(new)
            leg = ax.get_legend()
            if leg is not None:
                for t in leg.get_texts():
                    old = t.get_text()
                    new = _fix_ascii_minus_in_text(old)
                    if new != old:
                        t.set_text(new)
        orig_save(fig, stem)

    v25f.save_fig = _v26_save_fig


def _sanitize_fig4_source_data() -> None:
    """Polish P4: map internal controller name `SA_WH` / `SA_WH_Causal` -> `SoftHold` in v26 Source_Data_Fig4.csv."""
    fn = "Source_Data_Fig4.csv"
    p = OUT_SD / fn
    if not p.exists():
        return

    def _clean(val: str) -> str:
        return val.replace("SA_WH_Causal", "SoftHold").replace("SA_WH", "SoftHold")

    with p.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    new_rows = [rows[0]] + [[_clean(c) for c in r] for r in rows[1:]]
    with p.open("w", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerows(new_rows)
    if fn in v25f.MANIFEST:
        for item in v25f.MANIFEST[fn]:
            item["series"] = _clean(str(item["series"]))
            if "x_vals" in item:
                item["x_vals"] = [_clean(x) if isinstance(x, str) else x for x in item["x_vals"]]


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


def write_dictionary_and_manifest_v26() -> None:
    dict_rows = [
        [
            "Source_Data_Fig1.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Conceptual framework & headline benchmark summary: Barcelona 0% event-relative clock & full-shift delay milestones (1a_clock_benchmarks) and two-regime closed-loop mechanism synthesis across in-sample, 40 unseen out-of-sample histories (0%, 5-s noisy sensor, 20% real-OSM bypass), strong-baseline G-A, and guard-saturated Salt Lake City (1c_regime_synthesis)",
        ],
        [
            "Source_Data_Fig2.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Two-front kinematic bounds (2a_kinematics), Peachtree 0.5-s exported peak trace from 0.1-s trajectories & complete 148/148 cycle growth distribution with outward bounds plus Lankershim stop-to-move counts (2b), UDOT Signal 7181 arrival timing, 2-lane sensitivity contrasts, and self-contained 5-model matched-inflow RMSE using clock-aligned Newell LTM vs Godunov CTM (2c), complete 31-cell California 5-month 2D phase grid & monthly wedge crude ratios (2d), and grain-separated California 5-min, Paris 1-h reversal, and Austin 15-min matched contrasts (2e)",
        ],
        [
            "Source_Data_Fig3.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Virtual 6-m loop FPR/FNR & 10-s alarm PPVs + UDOT Newell-LTM sub-cycle r (0.6018 vs CTM 0.6341) (3a), California fixed-clock 6-rung sharp 2^M AUROC bounds (3b), Nov 2024 2x2 conformal coverage vs singleton {1} alarm recall with sharp 29-missing deterministic marginal bounds (39.47%-40.46% vs 36.19%-37.09%, +2.38 pp disjoint) and conservative outer same-completion recall difference (+2.99 to +3.67 pp across all feasible missing-alarm overlaps r in {0..3}) & daily delayed Mondrian trace (3c), California {1} PPV frontier & Salt Lake City exact B_A sign flip (3d)",
        ],
        [
            "Source_Data_Fig4.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "3-city real OSM maps with assumed demand & 5-seed simulated fixed-timing mean storage fraction (4a), movement-level pressure (n=20 seeds; Paris Rue Danton turn included) vs upstream metering (n=20; Paris & SLC 0% soft hold n=30) (4b), Barcelona 2x2 demand x protocol-bundle factorial (4c), Barcelona blocked-lane stratification (4d), complete SLC 2x2 directional soft-hold approach matrix (4e)",
        ],
        [
            "Source_Data_Fig5.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Legal end-to-end through-lane connected queue-extension taxonomy n=600 (1-s primary vs 5-s sensitivity & Stage-1 pre-70s hits) (5a), Stage-2 pre-actuation observability separating probe vs singleton-alert denominators (5b), direct per-probe delay attribution comparing pre-70 s already-hit vs unresolved probes (BCN 37 pre-70 s +7.37 [64.8%] vs 7 unresolved +4.00 [2.87x/probe]; SLC 0% +8.03 spans 0; SLC 20% pre-70 s zero delay with 7/8 lagged-guard saturation) (5c), single-target 3-world all-event coverage across Censored, Probe-wt., and Gated plus complete 4-world true online vs fixed-future audit (5d)",
        ],
        [
            "Source_Data_Fig6.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Closed-loop probing decomposition (G-P = [B-P] + [G-B]) & strong-baseline G-A alongside pre-registered unseen out-of-sample histories (BCN 0% OOS + 5-s noisy sensor confusion counts + BCN 20% OOS), Fieller recovery CIs and 20-history paired vectors for all closed-loop, cancel-only and unseen OOS arms (Ex-ante exported as shift-mean summary) (6a), BCN 0% single-probe time x approach x cohort breakdown (+4.08 arterial / +1.60 crit. cross / +1.33 up. cross = +7.00 later departures) + cycle-by-cycle signal-offset persistence (43/44 first & last cycles, 39/44 all cycles, med 19 s first / 10 s cross-cycle) & shift-clock delta J(h) (6b), full-policy shift delay changes vs fixed timing with exact t19 95% CIs (6c), BCN 0% direct paired approach contrasts around zero including Gated - Always (+39.92) & Gated - Probe-wt. (-10.84) with unified 4-class Bonferroni simultaneous 95% CIs (6d)",
        ],
        [
            "Source_Data_FigS1_osm40.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Complete 40-city quad-scale OSM geometric context (no traffic outcomes; all 40 cities across L_all, L_sig, L_sig_dir, L_major, WCC counts and city_oneway_share_pct exported for all 40 cities) (S1a), 20-city display dumbbell (S1b), raw-vertex vs degree-2-simplified Boeing WCC vs 40-m path counts & regional descriptive shares (S1c)",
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

    # Redirect v25 module output directories & reset manifest cleanly into v26!
    v25f.OUT_FIG = OUT_FIG
    v25f.OUT_SD = OUT_SD
    v25f.MANIFEST.clear()

    v25f.set_nature_style()
    _install_v26_save_hook()
    fig1_mod.build_fig1(v25f)
    fig2_mod.build_fig2(v25f)
    v25f.build_fig3()
    v25f.build_fig4()
    _sanitize_fig4_source_data()
    fig56_mod.build_fig5(v25f)
    fig56_mod.build_fig6(v25f)
    v25f.build_figs1_osm40()
    _append_city_oneway_shares()
    write_dictionary_and_manifest_v26()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
