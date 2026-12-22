"""Format existing small scientific tables as Figure 3; no traffic analysis."""
from __future__ import annotations

import argparse
import json
from fractions import Fraction
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D


BLUE, ORANGE, GREY = "#0072B2", "#D55E00", "#909090"
ALL = "All independently sampled histories"
RULE = "Past-information rule"
FIXED = "Unconditional fixed transfer evaluated under the realized supply history"
GROUPS = ("MAIN", "SIDE_J1", "SIDE_J2")


def inputs(directory):
    evaluation = json.loads((directory / "source_data_historical_closure_evaluation.json").read_text(encoding="utf-8"))
    bounds = json.loads((directory / "source_data_service_benefit_bounds.json").read_text(encoding="utf-8"))
    index = {(r["crossing_demand"], r["population"], r["method"]): r for r in evaluation["results"]}
    if len(index) != 12 or len(evaluation["results"]) != 12:
        raise ValueError("All twelve method/load/population rows are required")
    endpoints = {(r["crossing_load"], r["advance_s"]): r for r in bounds["results"]}
    if len(endpoints) != 4 or len(bounds["results"]) != 4:
        raise ValueError("The four analytical execution endpoints are required")
    n = evaluation["sampling"]["independent_mother_events"]
    if evaluation["sampling"]["evaluable_mother_events"] != n:
        raise ValueError("Figure requires the completely evaluated population")
    for method in (RULE, FIXED):
        low, high = (index[(load, ALL, method)] for load in ("LOW", "HIGH"))
        if low["directional_harm_counts"] != high["directional_harm_counts"]:
            raise ValueError("A shared harm-count panel would hide a load difference")
        for row in (low, high):
            if any(row["directional_harm_counts"][group][key] for group in GROUPS
                   for key in ("not_entered_vehicles", "unfinished_vehicles")):
                raise ValueError("The caption's unchanged demand counts would be incorrect")
            if method == RULE and (row["strict_benefit"]["count"] != evaluation["decisions"]["service_transfer"]
                                   or row["directional_nonharm"]["count"] != n):
                raise ValueError("The caption's supported benefit or nonharm count differs")
    return evaluation, index, endpoints, n


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#E5E5E5", linewidth=.45)


def plot(evaluation, index, endpoints, n):
    plt.rcParams.update({"font.family": "Arial", "font.size": 7,
        "axes.linewidth": .6, "xtick.major.width": .6, "ytick.major.width": .6,
        "xtick.major.size": 2.5, "ytick.major.size": 0, "svg.fonttype": "none"})
    fig = plt.figure(figsize=(180 / 25.4, 148 / 25.4))
    grid = fig.add_gridspec(2, 2, height_ratios=(1, 1.1), hspace=.76, wspace=.57,
                           left=.14, right=.96, top=.91, bottom=.16)
    ax = fig.add_subplot(grid[0, 0])
    supported = evaluation["decisions"]["service_transfer"]
    kept = evaluation["decisions"]["unchanged_timing"]
    if supported + kept != n:
        raise ValueError("Decision categories do not cover the population")
    ax.barh([1, 0], [supported, kept], color=[BLUE, GREY], height=.47)
    for y, value in ((1, supported), (0, kept)):
        ax.text(value + n * .025, y, f"{value}/{n}", va="center", fontsize=7)
    ax.set(yticks=[1, 0], yticklabels=["Transfer\nsupported", "Retain\nservice"],
           xlim=(0, n * 1.12), ylim=(-.55, 1.65), xlabel="Supply-loss histories")
    ax.set_title("a  Decisions from past information", loc="left", fontsize=8, pad=12)
    style(ax)

    ax = fig.add_subplot(grid[0, 1])
    for group, y in zip(GROUPS, (2, 1, 0)):
        for method, offset, colour in ((RULE, .16, BLUE), (FIXED, -.16, ORANGE)):
            value = index[("LOW", ALL, method)]["directional_harm_counts"][group]["finite_horizon_delay_lower_bound_veh_s"]
            ax.barh(y + offset, value, height=.28, color=colour)
            ax.text(value + n * .025, y + offset, str(value), va="center", color=colour, fontsize=7)
    ax.set(yticks=[2, 1, 0], yticklabels=["Main", "J1 crossing", "J2 crossing"],
           xlim=(0, n), ylim=(-.65, 2.65), xlabel="Histories with increased delay bound")
    ax.set_title("b  Directional delay increases", loc="left", fontsize=8, pad=12)
    ax.legend(handles=[Line2D([], [], color=BLUE, lw=3, label="Past-information rule"),
                       Line2D([], [], color=ORANGE, lw=3, label="Unconditional transfer")],
              loc="lower right", fontsize=6, frameon=False, handlelength=1.1)
    style(ax)

    ax = fig.add_subplot(grid[1, :])
    rendered = []
    for load, y in (("LOW", 1), ("HIGH", 0)):
        lo = float(Fraction(endpoints[(load, "7")]["reduction_s_per_attempt"]))
        hi = float(Fraction(endpoints[(load, "8")]["reduction_s_per_attempt"]))
        mean = -index[(load, ALL, RULE)]["change_in_delay_lower_bound_s_per_attempt"]
        ax.plot([lo, hi], [y, y], color=BLUE, lw=2)
        ax.plot(lo, y, "o", color=BLUE, ms=4)
        ax.plot(hi, y, "o", mfc="white", mec=BLUE, ms=4)
        ax.plot(mean, y, "D", color="#333333", ms=3.8)
        ax.text((lo + hi) / 2, y + .19, f"{lo:.5f}–{hi:.5f}", ha="center", fontsize=6.8)
        ax.text(mean, y - .23, f"{mean:.5f}", ha="center", fontsize=6.8)
        rendered.append({"load": load, "all_event_mean": mean, "supported_minimum": lo, "supported_maximum": hi})
    ax.set(yticks=[1, 0], yticklabels=["Low crossing\ndemand", "High crossing\ndemand"],
           xlim=(0, .031), ylim=(-.55, 1.65),
           xlabel="Reduction in network delay lower bound (s per attempted trip)")
    ax.set_title("c  Population benefit and the permitted execution range", loc="left", fontsize=8, pad=12)
    style(ax)
    handles = [Line2D([], [], marker="D", color="#333333", lw=0, ms=3.8, label="All events, latest execution"),
               Line2D([], [], marker="o", color=BLUE, lw=0, ms=4, label="Supported, latest execution"),
               Line2D([], [], marker="o", mfc="white", mec=BLUE, color=BLUE, lw=0, ms=4,
                      label="Supported, nominal execution")]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(.54, .025), ncol=3,
               frameon=False, fontsize=6, columnspacing=1.2, handletextpad=.4)
    return fig, rendered


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-data-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    evaluation, index, endpoints, n = inputs(args.source_data_dir)
    fig, rendered = plot(evaluation, index, endpoints, n)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    metadata = {"Title": "Historical information, directional harm and bounded service benefit",
                "Description": "Fixed synthetic population of 400 supply histories; both crossing loads are paired. "
                "Analytical execution ranges are not confidence intervals. No traffic or loss is recomputed."}
    fig.savefig(args.output_dir / "figure_3.svg", metadata=metadata)
    fig.savefig(args.output_dir / "figure_3.png", dpi=300)
    plt.close(fig)
    print(json.dumps({"status": "FORMATTED_EXISTING_SCIENTIFIC_TABLES", "mother_events": n,
                      "supported": evaluation["decisions"]["service_transfer"], "benefit_labels": rendered}))


if __name__ == "__main__":
    main()
