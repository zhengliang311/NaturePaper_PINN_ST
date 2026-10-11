"""Format existing closure-duration Source Data; no traffic or endpoint analysis."""
from __future__ import annotations

import argparse
import json
from fractions import Fraction
from io import StringIO
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch


def first_time(row, node):
    interval = row["nodes"][node]["first_positive_loss_interval_s"]
    return None if interval is None else float(Fraction(str(interval[0])))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-data", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    source = json.loads(args.source_data.read_text(encoding="utf-8"))
    rows = [row for row in source["physical_comparisons"]
            if row["traffic_model"] == "Continuous-time link transmission reference"]
    durations = [int(row["closure_duration_s"]) for row in rows]
    if durations != source["experiment"]["closure_durations_s"] or durations != [60, 180, 300, 420]:
        raise ValueError("the figure must contain all four prescribed closure histories")
    start = source["experiment"]["closure_start_s"]
    clearance = start + durations[2]
    restriction = first_time(rows[2], "J1")
    if restriction is None:
        raise ValueError("the retained 300-s result has no J1 onset to display")

    plt.rcParams.update({"font.family": "Arial", "font.size": 7,
        "axes.linewidth": .6, "xtick.major.width": .6, "ytick.major.width": .6,
        "xtick.major.size": 2.5, "ytick.major.size": 0, "svg.fonttype": "none"})
    fig = plt.figure(figsize=(180 / 25.4, 78 / 25.4))
    ax = fig.add_axes([.105, .24, .49, .55])
    zoom = fig.add_axes([.72, .24, .26, .55])
    grey, orange, blue = "#C7C7C7", "#D55E00", "#0072B2"
    for row, duration, y in zip(rows, durations, [3, 2, 1, 0]):
        ax.broken_barh([(start, duration)], (y - .20, .40),
                      facecolors=grey, edgecolors="none", zorder=2)
        for node, colour, marker, offset in (
                ("J2", orange, "^", .11), ("J1", blue, "o", -.11)):
            t = first_time(row, node)
            if t is not None:
                ax.plot(t, y + offset, color=colour, marker=marker, markersize=4.5,
                        markeredgecolor="white", markeredgewidth=.4, zorder=3)
        if first_time(row, "J2") is None and first_time(row, "J1") is None:
            ax.text(start + duration + 16, y, "No receiving restriction", va="center", fontsize=6.5)
    ax.set(xlim=(1170, 1655), ylim=(-.5, 3.6),
           yticks=[3, 2, 1, 0], yticklabels=["60", "180", "300", "420"],
           xticks=[1200, 1300, 1400, 1500, 1600],
           xlabel="Time (s)", ylabel="Closure duration (s)")
    ax.set_title("Closure duration and upstream restriction", loc="left", fontsize=7, pad=12)
    ax.grid(axis="x", color="#E8E8E8", linewidth=.4, zorder=0)
    ax.set_axisbelow(True)

    zoom.axvspan(1496, clearance, color=grey, alpha=.55, linewidth=0)
    zoom.axvline(clearance, color="#555555", linewidth=.7, linestyle="--")
    zoom.axvline(restriction, color=blue, linewidth=.7, linestyle="--")
    zoom.plot(clearance, .72, "s", color="#555555", markersize=4)
    zoom.plot(restriction, .24, "o", color=blue, markersize=4.5)
    zoom.text(clearance + .25, .77, "Passage reopens", fontsize=6.5, va="bottom",
              bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})
    zoom.text(restriction - .3, .12, "First J1 restriction", color=blue,
              fontsize=6.5, ha="center", va="top",
              bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})
    zoom.annotate("", xy=(restriction, .48), xytext=(clearance, .48),
                  arrowprops={"arrowstyle": "<->", "linewidth": .7, "color": "#333333"})
    zoom.text((clearance + restriction) / 2, .53, f"{restriction - clearance:g} s",
              ha="center", fontsize=7)
    zoom.set(xlim=(1496, 1511), ylim=(0, 1), yticks=[],
             xticks=[1500, 1504.5, 1510], xticklabels=["1500", "1504.5", "1510"], xlabel="Time (s)")
    zoom.set_title("After the 300-s closure", loc="left", fontsize=7, pad=12)
    for letter, panel in zip(["a", "b"], [ax, zoom]):
        panel.spines[["top", "right"]].set_visible(False)
        panel.text(-.12, 1.12, letter, transform=panel.transAxes, fontsize=7,
                   fontweight="bold", ha="left")
    zoom.spines["left"].set_visible(False)
    handles = [Patch(facecolor=grey, label="Closed passage"),
               Line2D([], [], color=orange, marker="^", linestyle="none", markersize=4.5,
                      label="First J2 receiving restriction"),
               Line2D([], [], color=blue, marker="o", linestyle="none", markersize=4.5,
                      label="First J1 receiving restriction")]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(.53, .025),
               frameon=False, ncol=3, fontsize=6.5, columnspacing=1.8, handletextpad=.5)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    title = "Closure duration and delayed upstream receiving restriction"
    description = "All four prescribed closure histories and the 300-s clearance-to-J1 onset interval."
    vector = StringIO()
    fig.savefig(vector, format="svg",
                metadata={"Title": title, "Description": description, "Creator": "Matplotlib"})
    (args.output_dir / "figure_1.svg").write_text(
        "\n".join(line.rstrip() for line in vector.getvalue().splitlines()) + "\n", encoding="utf-8")
    fig.savefig(args.output_dir / "figure_1.png", dpi=300,
                metadata={"Title": title, "Description": description})
    plt.close(fig)


if __name__ == "__main__":
    main()
