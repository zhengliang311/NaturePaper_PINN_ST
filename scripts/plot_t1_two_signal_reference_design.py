"""Draw fixed corridor geometry and prescribed capacity; no traffic response."""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    design = json.loads(args.config.read_text(encoding="utf-8"))
    roads = design["physical_links"]
    lengths = [float(Q(road["length_m"])) for road in roads]
    starts = [sum(lengths[:i]) for i in range(len(lengths))]
    end = sum(lengths)
    segments = design["computational_links"]
    segment_entrances = {segment["link_id"]: sum(float(Q(row["length_m"])) for row in segments[:i])
                         for i, segment in enumerate(segments)}
    signal_nodes = [node for node in design["nodes"] if node["type"] == "SIGNAL"]
    loss_node = next(node for node in design["nodes"] if node["type"] == "INTERNAL_POINT_CAPACITY")
    loss_position = segment_entrances[loss_node["downstream_link"]]
    event = next(arm for arm in design["arms"] if "capacity_stages" in arm)
    horizon = float(Q(design["horizon_seconds"]))
    capacity_times = [float(Q(event["capacity_stages"][0]["start_s"]))]
    capacity_values = [float(Q(event["capacity_stages"][0]["capacity_fraction"]))]
    for stage in event["capacity_stages"]:
        a, b, factor = (float(Q(stage[key])) for key in ("start_s", "end_s", "capacity_fraction"))
        if a != capacity_times[-1]:
            raise ValueError("the prescribed capacity stages are not contiguous")
        capacity_times.extend([a, b]); capacity_values.extend([factor, factor])
    plt.rcParams.update({"font.family": "Arial", "font.size": 7, "axes.linewidth": .6,
                         "xtick.major.width": .6, "ytick.major.width": .6, "svg.fonttype": "none"})
    figure = plt.figure(figsize=(180 / 25.4, 88 / 25.4))
    axes = [figure.add_axes([.10, .55, .88, .36]), figure.add_axes([.10, .135, .88, .31])]
    geometry, capacity = axes
    geometry.set(xlim=(-45, end + 45), ylim=(0, 1.85))
    geometry.axis("off")
    for i, (x, length) in enumerate(zip(starts, lengths)):
        geometry.add_patch(Rectangle((x, .77), length, .32, facecolor="#EDF0F2", edgecolor="#4A4A4A", linewidth=.7))
        geometry.text(x + length / 2, 1.20, f"Road {i + 1}: {length:g} m", ha="center", va="center")
        geometry.annotate("", xy=(x + .84 * length, .93), xytext=(x + .18 * length, .93),
                          arrowprops={"arrowstyle": "->", "lw": .8, "color": "#4A4A4A"})
    geometry.text(-14, .60, "Source", ha="center", va="center")
    geometry.text(end + 14, .60, "Sink", ha="center", va="center")
    geometry.annotate("", xy=(12, .93), xytext=(-32, .93), arrowprops={"arrowstyle": "->", "lw": .8})
    geometry.annotate("", xy=(end + 32, .93), xytext=(end - 12, .93), arrowprops={"arrowstyle": "->", "lw": .8})
    green = float(Q(design["signals"]["permitted_local_interval_seconds"][1]))
    cycle = float(Q(design["signals"]["cycle_seconds"]))
    for node in signal_nodes:
        x = segment_entrances[node["downstream_link"]]
        geometry.plot([x, x], [.74, 1.12], color="#0072B2", linewidth=1.2)
        geometry.text(x, 1.72, f"Signal {node['node_id']}", color="#0072B2", ha="center", va="center")
        geometry.text(x, 1.49, f"{green:g} s green / {cycle:g} s cycle\noffset {float(Q(node['offset_seconds'])):g} s",
                      ha="center", va="center")
    geometry.plot([loss_position, loss_position], [.72, 1.14], color="#D55E00", linewidth=1.4)
    geometry.plot(loss_position, .93, "D", color="#D55E00", markersize=4)
    geometry.annotate(f"Internal capacity-loss point\n{float(Q(loss_node['position_from_physical_link_entry_m'])):g} m into Road 3",
                      xy=(loss_position, .74), xytext=(loss_position, .26), ha="center", va="center",
                      arrowprops={"arrowstyle": "-", "color": "#D55E00", "lw": .6})
    for ax, label in zip(axes, ("a", "b")):
        ax.text(-.075, 1.05, label, transform=ax.transAxes, fontweight="bold", ha="left")
    capacity.plot(capacity_times, capacity_values, color="#D55E00", lw=1.2, label="Localized supply loss")
    no_event = next(arm for arm in design["arms"] if "internal_capacity_fraction" in arm)
    unchanged = float(Q(no_event["internal_capacity_fraction"]))
    capacity.plot([0, horizon], [unchanged, unchanged], color="#0072B2", ls="--", lw=1.1, label="Undisturbed road")
    switches = sorted({float(Q(stage["start_s"])) for stage in event["capacity_stages"]} | {horizon})
    capacity.set(xlim=(0, horizon), ylim=(-.06, 1.14), xticks=switches, yticks=[0, .25, 1],
                 yticklabels=["0", "1/4", "1"], xlabel="Time (s)", ylabel="Capacity / C")
    capacity.spines[["top", "right"]].set_visible(False)
    capacity.legend(loc="lower right", frameon=False, fontsize=7, handlelength=2.2)
    for stage in event["capacity_stages"]:
        if Q(stage["capacity_fraction"]) == 0:
            a, b = float(Q(stage["start_s"])), float(Q(stage["end_s"]))
            capacity.text((a + b) / 2, .54, "Complete closure", ha="center")
        elif Q(stage["capacity_fraction"]) == Q(1, 4):
            a, b = float(Q(stage["start_s"])), float(Q(stage["end_s"]))
            capacity.text((a + b) / 2, .37, "1/4", ha="center")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    figure.savefig(args.output_dir / "two_signal_reference_design.svg")
    figure.savefig(args.output_dir / "two_signal_reference_design.png", dpi=300)
    plt.close(figure)
    caption = ("Two-signal road corridor with a localized internal passage-capacity loss. "
               "a, Three 250 m roads are connected by signals J1 and J2. The permitted movement "
               "has 26 s of green in each 60 s cycle, with offsets of 0 and 18 s, respectively. "
               "The capacity-loss point lies 125 m into the third road; the signal permission "
               "schedules remain unchanged. b, Internal passage capacity, normalized by the "
               "road capacity C, is zero from 1200 to 2100 s, one-quarter of C from 2100 to "
               "2400 s, and C thereafter. The undisturbed road retains capacity C throughout.")
    (args.output_dir / "figure_caption.json").write_text(json.dumps({"caption": caption}, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
