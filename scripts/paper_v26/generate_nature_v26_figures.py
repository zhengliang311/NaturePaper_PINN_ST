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


def _polish_axes_baseline(ax, grid_axis: str = "y") -> None:
    ax.set_axisbelow(True)
    if grid_axis in ("x", "y", "both"):
        ax.grid(True, axis=grid_axis, color="#E2E8F0", lw=0.45, zorder=0)
    for sp in ("left", "bottom"):
        if sp in ax.spines:
            ax.spines[sp].set_color("#475569")
            ax.spines[sp].set_linewidth(0.65)
    for sp in ("top", "right"):
        if sp in ax.spines:
            ax.spines[sp].set_visible(False)


def _style_fig3(fig) -> None:
    loop, udot, ladder, coverage, daily, frontier, contrast = fig.axes
    for ax in (loop, udot, ladder, coverage, daily, frontier, contrast):
        _polish_axes_baseline(ax, grid_axis="y")

    # 3a top: relocate cramped PPV note strictly right of legend & clear of red curve
    ppv = next(t for t in loop.texts if t.get_text().startswith("10-s alarm PPV"))
    ppv.set(
        text=ppv.get_text().replace("10-s alarm PPV:", "10-s PPV:"),
        fontsize=4.45,
        ha="left",
        va="center",
        position=(0.45, 0.45),
    )
    ppv.get_bbox_patch().set(facecolor="#F8FAFC", edgecolor="none", alpha=0.94, boxstyle="round,pad=0.18")
    loop.set_ylim(-4, 86)
    loop.get_legend().set_frame_on(False)
    loop.get_legend().set_bbox_to_anchor((-0.01, 1.02))
    for lt in loop.get_legend().get_texts():
        lt.set_fontsize(4.45)

    # 3a bottom: harmonized palette + clean Newell-LTM tick
    ticks = [t.get_text() for t in udot.get_xticklabels()]
    udot.set_xticklabels(["Newell-LTM" if s == "LTM*" else s for s in ticks])
    udot.title.set_text(udot.get_title().removesuffix(" (*fixed LTM)"))
    harm_cols = ["#CBD5E1", "#94A3B8", "#60A5FA", "#0F766E", "#1B3B6F"]
    for patch, hc in zip(udot.patches, harm_cols):
        patch.set_facecolor(hc)

    # 3b: light regime shading + frameless legend
    ladder.axvspan(2.5, 3.5, color="#F8FAFC", alpha=0.85, zorder=0)
    ladder.axvspan(3.5, 5.4, color="#FEF2F2", alpha=0.32, zorder=0)
    ladder.get_legend().set_frame_on(False)

    # 3c top: fix huge dead space (190 -> 136), clip left spine at 100%, frameless subtitle & crisp legend
    for ax in (coverage, frontier):
        box = ax.get_position()
        ax.set_position([box.x0, box.y0, box.width, box.height + 0.025])
    bounds = next(t for t in coverage.texts if t.get_text().startswith("29-missing"))
    bounds.set(
        text=bounds.get_text().replace("joint +", "outer +").replace(" (+", "\n(+"),
        fontsize=4.55,
        y=0.995,
    )
    bounds.get_bbox_patch().set(facecolor="#F8FAFC", edgecolor="none", boxstyle="round,pad=0.18")
    coverage.set_ylim(0, 154)
    coverage.spines["left"].set_bounds(0, 100)
    coverage.get_legend().set_frame_on(False)
    coverage.get_legend().set_bbox_to_anchor((0.50, 0.835))
    for label in coverage.get_legend().get_texts():
        label.set_fontsize(4.45)

    # 3c bottom: soften abstention fill + frameless legend
    for col_art in daily.collections:
        col_art.set_alpha(0.14)
    daily.spines["left"].set_bounds(0, 100)
    daily.get_legend().set_frame_on(False)
    for label in daily.get_legend().get_texts():
        label.set_fontsize(4.45)

    # 3d top: move 2-curve frameless legend cleanly to upper-left (no collision with base-rate dashed line!)
    for label in frontier.texts:
        if label.get_text().startswith("0."):
            label.set_y(label.get_position()[1] + 2.4)
    f_handles, f_labels = frontier.get_legend_handles_labels()
    keep = [(h, l) for h, l in zip(f_handles, f_labels) if "Base rate" not in l]
    frontier.legend([h for h, _ in keep], [l for _, l in keep], loc="upper left", frameon=False, fontsize=4.45)
    frontier.text(0.99, 0.255, "Base rate (8.95%)", transform=frontier.transAxes, ha="right", va="bottom", fontsize=4.45, color="#64748B", fontweight="bold")

    # 3d bottom: soft frameless rose tint on Sign flip + synced NB_A symbols
    contrast.texts[0].arrow_patch.set_connectionstyle("arc3,rad=-0.14")
    if contrast.texts[0].get_bbox_patch() is not None:
        contrast.texts[0].get_bbox_patch().set(facecolor="#FEF2F2", edgecolor="none", boxstyle="round,pad=0.22")
    contrast.set_title(r"SLC simulation: trigger-conditional $\mathrm{NB}_A$ vs pool avg.", fontsize=5.7, pad=3)
    c_leg = contrast.get_legend()
    if c_leg is not None:
        c_leg.set_frame_on(False)
        for lt in c_leg.get_texts():
            s = lt.get_text()
            if "B_A" in s:
                lt.set_text(r"Exact $\mathrm{NB}_A = p_A g_A - (1-p_A)c_A$")
            elif "G_{\\mathrm{all}}" in s:
                lt.set_text(r"Pool avg. $p_A g_{\mathrm{all}} - (1-p_A)c_{\mathrm{all}}$")
            lt.set_fontsize(4.5)


def _style_fig4(fig) -> None:
    import matplotlib.patheffects as pe
    slc, paris, bcn, scale, pressure, bundle, lanes, approaches = fig.axes
    # Add crisp white halos to map labels & replace ASCII arrows
    for ax in (slc, paris, bcn):
        for label in ax.texts:
            if "->" in label.get_text():
                label.set_text(label.get_text().replace("->", "→"))
            if not label.get_text().startswith("Grey:"):
                label.set_path_effects([pe.withStroke(linewidth=1.5, foreground="white")])
    note = next(t for t in bcn.texts if t.get_text().startswith("Grey:"))
    note.set(fontsize=4.7, position=(0.98, 0.03))
    note.get_bbox_patch().set(facecolor="white", edgecolor="none", alpha=0.88, boxstyle="round,pad=0.18")
    scale.yaxis.label.set_fontsize(5.0)
    # Tighten top suptitle spacing slightly
    for ft in fig.texts:
        if "Simulated corridors" in ft.get_text():
            ft.set_y(0.962)

    # 4b: light horizontal gridlines, subtle alternating band on Barcelona, cleanly spaced 4-col legend
    _polish_axes_baseline(pressure, grid_axis="y")
    pressure.axvspan(1.5, 3.5, color="#F8FAFC", alpha=0.85, zorder=0)
    p_handles, p_labels = pressure.get_legend_handles_labels()
    p_labels = [l.replace("0% Par/SLC n=30", "0% Par/SLC: 30") for l in p_labels]
    pressure.legend(
        p_handles, p_labels, loc="upper left", ncol=4, frameon=False,
        fontsize=4.35, columnspacing=1.05, handletextpad=0.35, handlelength=1.05,
    )

    # 4c & 4d: unify controller colors with 4b! (No-hold=purple, Fixed hold=teal, Soft hold=navy, Gregoire=amber)
    unified_map = {
        "No-hold": v25f.C_PURPLE,
        "Fixed hold": v25f.C_TEAL,
        "Soft hold": v25f.C_NAVY,
        "Grégoire": v25f.C_AMBER,
    }
    for ax in (bundle, lanes):
        _polish_axes_baseline(ax, grid_axis="y")
        for cont in ax.containers:
            lbl = cont.get_label()
            if lbl in unified_map:
                for patch in cont.patches:
                    patch.set_facecolor(unified_map[lbl])
        handles, labels = ax.get_legend_handles_labels()
        ax.legend(handles, labels, loc="upper right", ncol=2, frameon=False, fontsize=4.6)
    bundle.set_ylim(top=39.5)
    lanes.set_ylim(top=23.5)

    # 4e: subtle zebra row bands, light vertical gridlines, softened legend
    _polish_axes_baseline(approaches, grid_axis="x")
    for yr_band in (1, 3, 5):
        approaches.axhspan(yr_band - 0.45, yr_band + 0.45, color="#F8FAFC", alpha=0.90, zorder=0)
    a_leg = approaches.get_legend()
    if a_leg is not None:
        a_leg.get_frame().set(facecolor="white", edgecolor="none", alpha=0.94)
        for label in a_leg.get_texts():
            label.set_fontsize(4.75)


def _style_figs1(fig) -> None:
    import matplotlib.patheffects as pe
    ax_map, ax_db, ax_wcc, ax_reg = fig.axes
    # S1a: subtle dotted ocean graticules, softer frame, crisp white text halos on all labels
    ax_map.grid(True, color="#E2E8F0", lw=0.40, ls=":", zorder=0)
    for sp in ax_map.spines.values():
        sp.set_color("#94A3B8")
        sp.set_linewidth(0.65)
    offsets = {
        "Salt Lake City* 473 m": (-21, 18),
        "New York": (9, -6),
        "Chicago 138 m": (4, 17),
        "Los Angeles": (-15, -16),
        "Houston 102 m": (9, -12),
        "London": (-30, 8),
        "Sydney": (6, -13),
        "Shanghai": (-40, -5),
        "Tokyo": (13, -3),
    }
    for label in ax_map.texts:
        if label.get_text() in offsets:
            label.set_position(offsets[label.get_text()])
        if label.get_fontweight() == "normal":
            label.set_fontsize(4.75)
        label.set_path_effects([pe.withStroke(linewidth=1.6, foreground="white")])
    if ax_map.get_legend() is not None:
        ax_map.get_legend().get_frame().set_edgecolor("#CBD5E1")

    # S1b: direct colored top labels (140 m / 260 m), faint row guides + anchor city highlight
    _polish_axes_baseline(ax_db, grid_axis="x")
    ax_db.text(140, 20.15, "140 m", ha="center", va="bottom", fontsize=4.55, fontweight="bold", color=v25f.C_CORAL)
    ax_db.text(260, 20.15, "260 m", ha="center", va="bottom", fontsize=4.55, fontweight="bold", color=v25f.C_TEAL)
    for yi, tl in enumerate(ax_db.get_yticklabels()):
        if tl.get_text().endswith("*"):
            ax_db.axhspan(yi - 0.42, yi + 0.42, color="#EFF6FF", alpha=0.85, zorder=0)
        else:
            ax_db.axhline(yi, color="#F1F5F9", lw=0.45, zorder=0)
    if ax_db.get_legend() is not None:
        ax_db.get_legend().get_frame().set_edgecolor("#E2E8F0")

    # S1c top: harmonized muted palette, borderless bars, light vertical gridlines
    _polish_axes_baseline(ax_wcc, grid_axis="x")
    wcc_cols = ["#CBD5E1", "#3B6EA5", v25f.C_TEAL]
    for patch, wc in zip(ax_wcc.patches, wcc_cols):
        patch.set_facecolor(wc)
        patch.set_edgecolor("none")

    # S1c bottom: subtle vertical gridlines + interleaved 2-row frameless legend (colors row 1, defs row 2!)
    _polish_axes_baseline(ax_reg, grid_axis="x")
    r_leg = ax_reg.get_legend()
    if r_leg is not None:
        r_handles = list(r_leg.legend_handles)
        r_labels = [lt.get_text() for lt in r_leg.get_texts()]
        if len(r_handles) == 6:
            order = [0, 3, 1, 4, 2, 5]
            ax_reg.legend(
                [r_handles[k] for k in order],
                [r_labels[k] for k in order],
                loc="lower center", bbox_to_anchor=(0.5, -0.66), ncol=3, frameon=False, fontsize=4.55,
                columnspacing=0.9,
            )


def _install_v26_save_hook() -> None:
    """Apply v26 typography to the figures built by frozen helpers before both exports."""
    orig_save = v25f.save_fig

    def _v26_save_fig(fig, stem: str) -> None:
        if stem == "Fig3":
            _style_fig3(fig)
        elif stem == "Fig4":
            _style_fig4(fig)
        elif stem == "FigS1_osm40":
            _style_figs1(fig)
        for ax in fig.axes:
            leg = ax.get_legend()
            legend_texts = leg.get_texts() if leg is not None else []
            for t in [ax.title, *ax.texts, *legend_texts]:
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
            "Conceptual framework & headline benchmark summary: Barcelona 0% event-relative clock & full-shift delay milestones (1a_clock_benchmarks) and headroom vs sparse-response closed-loop synthesis across in-sample, 40 unseen out-of-sample histories (0%, 5-s noisy sensor, 20% window-eligible real-OSM diversion), strong-baseline G-A, and sparse-response Salt Lake City (1c_regime_synthesis)",
        ],
        [
            "Source_Data_Fig2.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Two-front kinematic bounds (2a_kinematics), Peachtree 0.5-s exported peak trace from 0.1-s trajectories & complete 148/148 cycle growth distribution with outward bounds plus Lankershim stop-to-move counts (2b), UDOT Signal 7181 arrival timing, 2-lane sensitivity contrasts, and self-contained 5-model matched-inflow RMSE using clock-aligned Newell LTM vs Godunov CTM (2c), complete 31-cell California 5-month 2D phase grid (five cells with zero control events among control denominators 107, 118, 40, 54, 170 retain machine-readable NA_zero_ctrl in aux) & monthly wedge crude ratios (2d), and grain-separated California 5-min, Paris 1-h reversal, and Austin 15-min matched contrasts (2e)",
        ],
        [
            "Source_Data_Fig3.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Virtual 6-m loop FPR/FNR & 10-s alarm PPVs + UDOT Newell-LTM sub-cycle r (0.6018 vs CTM 0.6341) (3a), California fixed-clock 6-rung sharp 2^M AUROC bounds (3b), Nov 2024 2x2 conformal coverage vs singleton {1} alarm recall with sharp 29-missing deterministic marginal bounds (39.47%-40.46% vs 36.19%-37.09%, +2.38 pp disjoint) and conservative outer same-completion recall difference (+2.99 to +3.67 pp across all feasible missing-alarm overlaps r in {0..3}) & daily delayed Mondrian trace (3c), California {1} PPV frontier & Salt Lake City exact NB_A sign flip (3d)",
        ],
        [
            "Source_Data_Fig4.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "3-city real OSM maps with assumed demand & 5-seed simulated fixed-timing mean storage fraction (4a), movement-level pressure (n=20 seeds; Paris Rue Danton turn included) vs upstream metering (n=20; Paris & SLC 0% soft hold n=30) (4b), Barcelona 2x2 demand x protocol-bundle factorial (4c), Barcelona blocked-lane stratification (4d), complete SLC 2x2 directional soft-hold approach matrix (4e)",
        ],
        [
            "Source_Data_Fig5.csv",
            "panel, series, x, y, ci_lo, ci_hi, aux, unit",
            "Legal end-to-end through-lane connected queue-extension taxonomy n=600 (1-s primary vs 5-s sensitivity & calibration pre-70s hits) (5a), continuous-shift pre-actuation observability separating probe vs singleton-alert denominators (5b), direct per-probe delay attribution comparing pre-70 s already-hit vs unresolved probes (BCN 37 pre-70 s +7.37 [64.8%] vs 7 unresolved +4.00 [2.87x/probe]; SLC 0% +8.03 spans 0; SLC 20% pre-70 s zero delay with 7/8 lagged-guard saturation) (5c), single-target 3-world all-event coverage across Censored, Probe-wt., and Gated plus complete 4-world true online vs fixed-future audit (5d)",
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
