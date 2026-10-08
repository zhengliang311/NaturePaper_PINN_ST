"""Format retained event-level marginal scores; no inference or new statistics."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FormatStrFormatter


MODELS = (
    ("Direct marginal regression", "data", "Direct marginal regression", "#D55E00", "o"),
    ("Conservative traffic dynamics with learned supply proposals", "h",
     "Conservative learned-supply model", "#0072B2", "D"),
)


def retained_event_scores(source_data, summary):
    """Check figure-to-source mapping, not the already completed scientific analysis."""
    if not summary["all_requested_checks_passed"] or summary["error"] is not None:
        raise ValueError("the figure requires a completed independent score summary")
    model_rows = {row["model"]: row for row in source_data["event_weighted_scores"]}
    plotted = {}
    for name, key, _label, _colour, _marker in MODELS:
        events = model_rows[name]["events"]
        expected = summary["aggregate"][key]["events"]
        if [row["event"] for row in events] != [f"Synthetic event {i}" for i in range(1, 5)]:
            raise ValueError("the four source events are missing or reordered")
        if len(expected) != 4:
            raise ValueError("the independent four-event summary differs")
        for row, recorded in zip(events, expected):
            if (row["mean_three_component_crps"] != recorded["mean_three_component_crps"]
                    or row["component_mean_crps"]["recovery"] != recorded["component_mean_crps"]["recovery"]):
                raise ValueError("figure source scores differ from the retained independent summary")
        plotted[key] = {
            "overall": [row["mean_three_component_crps"] for row in events],
            "recovery": [row["component_mean_crps"]["recovery"] for row in events],
        }
    return plotted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-data", required=True, type=Path)
    parser.add_argument("--independent-summary", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    source = json.loads(args.source_data.read_text(encoding="utf-8"))
    summary = json.loads(args.independent_summary.read_text(encoding="utf-8"))
    scores = retained_event_scores(source, summary)
    plt.rcParams.update({"font.family": "Arial", "font.size": 8,
        "axes.linewidth": .6, "xtick.major.width": .6, "ytick.major.width": .6,
        "xtick.major.size": 3, "ytick.major.size": 0, "svg.fonttype": "none"})
    figure = plt.figure(figsize=(180 / 25.4, 70 / 25.4))
    axes = [figure.add_axes([.095, .225, .375, .585]), figure.add_axes([.605, .225, .375, .585])]
    positions = [3, 2, 1, 0]
    settings = (
        ("a", "overall", "Three-component prediction", "Three-component marginal CRPS", .28, [.0, .05, .10, .15, .20, .25]),
        ("b", "recovery", "Future supply recovery", "Future-recovery marginal CRPS", .50, [.0, .10, .20, .30, .40, .50]),
    )
    for ax, (letter, component, title, xlabel, upper, ticks) in zip(axes, settings):
        for i, y in enumerate(positions):
            ax.plot([scores["data"][component][i], scores["h"][component][i]], [y, y],
                    color="#8A8A8A", linewidth=.75, zorder=2)
        for _name, key, _label, colour, marker in MODELS:
            ax.plot(scores[key][component], positions, linestyle="none", marker=marker,
                color=colour, markeredgecolor="white", markeredgewidth=.4, markersize=5, zorder=3)
        ax.set(xlim=(0, upper), ylim=(-.55, 3.55), xticks=ticks, yticks=positions,
               yticklabels=["Event 1", "Event 2", "Event 3", "Event 4"], xlabel=xlabel)
        ax.xaxis.set_major_formatter(FormatStrFormatter("%.2f"))
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="x", color="#E4E4E4", linewidth=.45, zorder=0)
        ax.set_axisbelow(True)
        ax.set_title(title, fontsize=8, loc="left", pad=8)
        ax.text(-.17, 1.105, letter, transform=ax.transAxes, fontsize=9, fontweight="bold", ha="left")
    handles = [Line2D([], [], color=colour, marker=marker, linestyle="none", markersize=5,
                     label=label) for _name, _key, label, colour, marker in MODELS]
    figure.legend(handles=handles, loc="upper center", bbox_to_anchor=(.53, 1.01),
                  ncol=2, frameon=False, fontsize=7.5, handletextpad=.6, columnspacing=2.)
    figure.text(.54, .045, "Lower CRPS indicates better marginal prediction", ha="center", fontsize=7.5)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    title = "Marginal traffic-state and road-supply predictions across four synthetic events"
    description = "Paired event-level scores for all four events: overall marginal prediction and future supply recovery."
    figure.savefig(args.output_dir / "extended_data_fig_3.svg",
                   metadata={"Title": title, "Description": description, "Creator": "Matplotlib"})
    figure.savefig(args.output_dir / "extended_data_fig_3.png", dpi=300,
                   metadata={"Title": title, "Description": description})
    plt.close(figure)


if __name__ == "__main__":
    main()
