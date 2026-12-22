"""Format existing small Source Data as Figure 2; no traffic or endpoint analysis.

Panel a is an analytical schematic, not sampled observations or reconstructed
traffic curves. Its observation-law statement and the prescribed action cycle
come from docs/theory/causal_service_window_readout_design.md and the competing
service section of manuscripts/nature/main_text.md. Numeric provenance:
  source_data_competing_service.json: comparison_columns/comparison_rows;
  source_data_causal_service_window.json: prefix and service_windows_s;
  source_data_clearance_message_reselection.json: original/later decision times.
Only existing paired changes are formatted; no losses are recomputed.
"""
from __future__ import annotations

import argparse
import json
from fractions import Fraction
from io import StringIO
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle


BLUE, ORANGE, GREY = "#0072B2", "#D55E00", "#707070"
METRIC = "finite_horizon_delay_lower_bound_veh_s_change"


def number(value):
    return float(Fraction(str(value)))


def read_sources(directory):
    names = ("competing_service", "causal_service_window", "clearance_message_reselection")
    return [json.loads((directory / f"source_data_{name}.json").read_text(encoding="utf-8"))
            for name in names]


def figure_inputs(competing, causal, messages):
    rows = [dict(zip(competing["comparison_columns"], row))
            for row in competing["comparison_rows"]]
    identities = [(load, clearance, action) for load in ("LOW", "HIGH")
                  for clearance in ("1500", "2100") for action in ("TO_SIDE", "TO_MAIN")]
    indexed = {(row["load"], row["clearance_s"], row["action"]): row for row in rows}
    if len(rows) != 8 or set(indexed) != set(identities):
        raise ValueError("Figure 2 requires all eight prescribed paired comparisons")
    rows = [indexed[key] for key in identities]
    # These checks prevent reversed signs or hidden nonzero endpoints in labels.
    for row in rows:
        main, side = (Fraction(row[f"{group}_{METRIC}"]) for group in ("MAIN", "SIDE_J2"))
        expected_main = 0 if row["clearance_s"] == "2100" else (1 if row["action"] == "TO_SIDE" else -1)
        if (main > 0) - (main < 0) != expected_main:
            raise ValueError("unexpected main-direction sign in the retained comparisons")
        if (side < 0) != (row["action"] == "TO_SIDE") or side == 0:
            raise ValueError("unexpected crossing-direction sign in the retained comparisons")
        if Fraction(row[f"SIDE_J1_{METRIC}"]) != 0:
            raise ValueError("the figure's unchanged J1 crossing statement no longer holds")
        for group in ("MAIN", "SIDE_J1", "SIDE_J2"):
            for endpoint in ("not_entered_vehicles_change", "unfinished_vehicles_change"):
                if Fraction(row[f"{group}_{endpoint}"]) != 0:
                    raise ValueError("the figure's unchanged demand-count statement no longer holds")
    message_rows = [dict(zip(messages["columns"], row)) for row in messages["rows"]]
    original = {number(row["decision_s"]) for row in message_rows
                if row["information_regime"] == "ORIGINAL_COMMIT"}
    later = {number(row["decision_s"]) for row in message_rows
             if row["information_regime"] != "ORIGINAL_COMMIT"}
    decision = number(causal["prefix"]["decision_s"])
    windows = {key: tuple(map(number, interval)) for key, interval in causal["service_windows_s"].items()}
    if original != {1470} or later != {decision} or decision != 1517:
        raise ValueError("the schematic requires the original 1470-s and later 1517-s decisions")
    if windows["causal_horizon"] != (1517, 1547) or windows["removed_main"] != (1535, 1543):
        raise ValueError("the retained causal and removed-service intervals have changed")
    return rows, original.pop(), decision, windows


def heading(fig, letter, title, y):
    fig.text(.035, y, letter, fontweight="bold", fontsize=8, va="baseline")
    fig.text(.069, y, title, fontsize=8, va="baseline")


def schematic(fig, commit, decision, clearances):
    heading(fig, "a", "Different clearance histories, indistinguishable delayed observations", .966)
    ax = fig.add_axes([.035, .755, .945, .19])
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def box(x, y, width, height, label, face="#F3F3F3", colour="#333333"):
        ax.add_patch(Rectangle((x, y), width, height, facecolor=face,
                               edgecolor="#A5A5A5", linewidth=.6))
        ax.text(x + width / 2, y + height / 2, label, ha="center", va="center",
                fontsize=7, color=colour, linespacing=1.5)

    box(.00, .36, .23, .39, f"Common exact past\nat {commit:g} s\nOriginal commitment")
    box(.36, .65, .23, .25, f"Clearance at {clearances[0]} s", "#E9F3F8", BLUE)
    box(.36, .24, .23, .25, f"Clearance at {clearances[1]} s", "#F9EEE8", ORANGE)
    box(.72, .36, .28, .39, f"Delayed measurements\navailable at {decision:g} s\nSame joint observation law")
    for y in (.775, .365):
        ax.annotate("", xy=(.36, y), xytext=(.23, .555),
                    arrowprops={"arrowstyle": "->", "linewidth": .7, "color": GREY})
        ax.annotate("", xy=(.72, .555), xytext=(.59, y),
                    arrowprops={"arrowstyle": "->", "linewidth": .7, "color": GREY})
    ax.text(0, .99, "Analytical schematic; no sampled observations", va="top", fontsize=6.5, color=GREY)
    ax.text(.50, .07, "Counts and local densities retain no clearance distinction at the later decision.",
            ha="center", va="center", fontsize=7)


def paired_changes(fig, rows):
    heading(fig, "b", "Directional consequences of both green transfers in all eight comparisons", .719)
    fig.text(.069, .695, "Change from the reference schedule in finite-horizon delay lower bound (veh s)", fontsize=7)
    ax = fig.add_axes([.035, .393, .945, .285])
    ax.set(xlim=(0, 1), ylim=(-.7, 8.7))
    ax.axis("off")
    xpos = [.015, .155, .30, .49, .645, .795, .95]
    labels = ["Crossing\nload", "Clearance\n(s)", "Green\ntransfer", "Main\ndirection",
              "J1\ncrossing", "J2\ncrossing", "Total"]
    for x, label in zip(xpos, labels):
        ax.text(x, 8.03, label, va="center", ha="left" if x == xpos[0] else "center", fontsize=6.8)
    ax.axhline(7.48, color="#999999", linewidth=.65)
    columns = [f"MAIN_{METRIC}", f"SIDE_J1_{METRIC}", f"SIDE_J2_{METRIC}", "total_delay_change_veh_s"]
    for i, row in enumerate(rows):
        y = 7 - i - .03
        if i in (2, 3, 6, 7):
            ax.add_patch(Rectangle((0, y - .45), 1, .90, color="#F4F4F4", linewidth=0))
        if i == 4:
            ax.axhline(y + .51, color="#BBBBBB", linewidth=.6)
        ax.text(xpos[0], y, row["load"].title(), va="center", fontsize=6.8)
        ax.text(xpos[1], y, row["clearance_s"], va="center", ha="center", fontsize=6.8)
        action = "To crossing" if row["action"] == "TO_SIDE" else "To main"
        ax.text(xpos[2], y, action, va="center", ha="center", fontsize=6.8)
        for x, column in zip(xpos[3:], columns):
            value = number(row[column])
            label = "0" if value == 0 else f"{value:+,.3f}".replace("-", "−")
            ax.text(x, y, label, ha="center", va="center", fontsize=7,
                    color=ORANGE if value > 0 else BLUE if value < 0 else "#333333")
    fig.text(.069, .374, "+ Increase in loss", color=ORANGE, fontsize=7)
    fig.text(.30, .374, "− Reduction in loss", color=BLUE, fontsize=7)
    fig.text(.56, .374, "0 No change", color="#333333", fontsize=7)
    fig.text(.069, .354, "Unadmitted and unfinished demand: no change for any direction in all eight comparisons.", fontsize=6.7)
    fig.text(.069, .334, "Across both histories: only the reference avoids directional worsening among the three schedules.", fontsize=6.7)


def service_window(fig, causal, decision, windows):
    heading(fig, "c", "Exact past identifies a nonbinding main-road service window", .296)
    delay = number(causal["prefix"]["backward_delay_s"])
    fig.text(.069, .274, f"Separate sufficient condition: zero delayed storage margin and no exit passage over the preceding {delay:g} s.", fontsize=6.7)
    ax = fig.add_axes([.205, .065, .765, .19])
    ax.set(xlim=(decision - delay - 2, 1580), ylim=(-.55, 5.2),
           yticks=[4, 3, 2, 1, 0],
           yticklabels=["Past exit passage", "Receiving constraint", "Reference main", "Transferred main", "Transferred crossing"],
           xticks=[decision - delay, decision, windows["causal_horizon"][1], 1578], xlabel="Time (s)")
    ax.tick_params(axis="y", labelsize=6.5, pad=6)
    ax.tick_params(axis="x", labelsize=6.5)
    ax.spines[["top", "right", "left"]].set_visible(False)
    # The complete 60-s J2 cycle is prescribed in the theory design/main text.
    cycle = (1518, 1578)
    ax.axvspan(*cycle, color="#F4F4F4", zorder=0)
    ax.annotate("", xy=(cycle[1], 4.82), xytext=(cycle[0], 4.82),
                arrowprops={"arrowstyle": "|-|", "linewidth": .6, "color": GREY})
    ax.text(sum(cycle) / 2, 4.98, f"Action cycle [{cycle[0]}, {cycle[1]}) s",
            ha="center", va="bottom", fontsize=6.4)

    def interval(bounds, y, colour, height=.34, hatch=None):
        start, end = bounds
        ax.broken_barh([(start, end - start)], (y - height / 2, height),
                      facecolors=colour, edgecolors=colour, linewidth=.4, hatch=hatch, zorder=2)

    interval((decision - delay, decision), 4, "#C7C7C7")
    ax.text(decision - delay / 2, 4.30, "Zero passage", ha="center", fontsize=6.3)
    interval(windows["causal_horizon"], 3, "#A8CFE5")
    start, end = windows["causal_horizon"]
    ax.text((start + end) / 2, 3.29, f"[{start:g}, {end:g})", ha="center", fontsize=6.3)
    interval(windows["baseline_main"], 2, "#C7C7C7")
    interval(windows["removed_main"], 2, ORANGE, hatch="///")
    start, end = windows["removed_main"]
    ax.text(end + 2, 2, f"Removed [{start:g}, {end:g})", va="center", fontsize=6.3, color=ORANGE)
    interval(windows["transfer_main"], 1, BLUE)
    interval(windows["transfer_side"], 0, "#C7C7C7")
    interval(windows["added_side"], 0, BLUE)
    ax.axvline(decision, ymin=0, ymax=.83, color=GREY, linestyle="--", linewidth=.6)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#E4E4E4", linewidth=.4)
    fig.text(.069, .015, "The exact-past condition is not established by the delayed measurements in a.", fontsize=6.7)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-data-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    competing, causal, messages = read_sources(args.source_data_dir)
    rows, commit, decision, windows = figure_inputs(competing, causal, messages)
    plt.rcParams.update({"font.family": "Arial", "font.size": 7,
        "axes.linewidth": .6, "xtick.major.width": .6, "ytick.major.width": .6,
        "xtick.major.size": 2.5, "ytick.major.size": 0, "svg.fonttype": "none"})
    fig = plt.figure(figsize=(180 / 25.4, 175 / 25.4))
    schematic(fig, commit, decision, sorted({row["clearance_s"] for row in rows}, key=int))
    paired_changes(fig, rows)
    service_window(fig, causal, decision, windows)
    title = "Information, directional loss and a conditional service window"
    description = ("Analytical schematic; all eight existing paired directional-loss comparisons; "
        "separate exact-past service-window condition. Sources: source_data_competing_service.json "
        "comparison_rows; source_data_causal_service_window.json prefix/service_windows_s; "
        "source_data_clearance_message_reselection.json decision_s. Positive changes increase loss.")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    vector = StringIO()
    fig.savefig(vector, format="svg", metadata={"Title": title, "Description": description, "Creator": "Matplotlib"})
    (args.output_dir / "figure_2.svg").write_text(
        "\n".join(line.rstrip() for line in vector.getvalue().splitlines()) + "\n", encoding="utf-8")
    fig.savefig(args.output_dir / "figure_2.png", dpi=300, metadata={"Title": title, "Description": description})
    plt.close(fig)


if __name__ == "__main__":
    main()
