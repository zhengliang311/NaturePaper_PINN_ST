"""Render recorded small-summary density profiles; perform no traffic analysis."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readout", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    record = json.loads(args.readout.read_text(encoding="utf-8"))
    rows = record["arms"]["NO_EVENT"]["grids"]
    plt.rcParams.update({"font.family": "Arial", "font.size": 7,
                         "axes.linewidth": .6, "svg.fonttype": "none",
                         "xtick.major.width": .6, "ytick.major.width": .6})
    figure, axes = plt.subplots(1, 3, figsize=(180 / 25.4, 65 / 25.4), sharey=True)
    colours = ["#0072B2", "#D55E00", "#009E73"]
    styles = ["-", "--", "-."]
    # The exact two states and positions are the already-recorded fixed reference.
    free, jam, midpoint = 1000 * 27 / 2080, 150, 1000 * 339 / 4160
    for panel, (ax, time) in enumerate(zip(axes, rows[0]["front_times_s"])):
        exact = rows[0]["exact_front_positions_m"][panel]
        ax.plot([420, exact, exact, 500], [free, free, jam, jam], "k-", lw=1,
                label="Continuous reference")
        ax.axhline(midpoint, color=".65", lw=.5, ls=":")
        for row, colour, style in zip(rows, colours, styles):
            centres = np.asarray(row["display_cell_centres_m"])
            density = np.asarray(row["display_first_red_profiles"][panel]["density_veh_per_m"])
            edges = np.r_[centres - row["dx_m"] / 2, centres[-1] + row["dx_m"] / 2]
            ax.stairs(1000 * density, edges, baseline=None, color=colour, lw=.8, ls=style,
                      label=f"CTM, {row['dx_m']:g} m")
            ax.plot(row["front_positions_m"][panel], midpoint, "o", color=colour, ms=2.5)
        ax.set(xlim=(420, 500), ylim=(-5, 160), xticks=[420, 460, 500],
               yticks=[0, 50, 100, 150], xlabel="Distance from entrance (m)", title=f"{time:g} s")
        ax.text(-.16 if panel == 0 else -.07, 1.06, "abc"[panel],
                transform=ax.transAxes, fontweight="bold")
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Density (vehicles km$^{-1}$)")
    handles, labels = axes[0].get_legend_handles_labels()
    figure.legend(handles, labels, loc="lower center", bbox_to_anchor=(.5, .005),
                  ncol=4, frameon=False, handlelength=2, columnspacing=1.2)
    figure.subplots_adjust(left=.09, right=.985, top=.86, bottom=.30, wspace=.22)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    figure.savefig(args.output_dir / "extended_data_figure_1.svg")
    figure.savefig(args.output_dir / "extended_data_figure_1_preview.png", dpi=300)
    plt.close(figure)
    # Export only display data and scientific quantities, without host/run metadata.
    figure_source = {"distance_unit": "m", "density_unit": "vehicles per m",
        "reference_free_density": 27 / 2080, "reference_jam_density": .15,
        "front_density_midpoint": 339 / 4160,
        "grids": [{key: row[key] for key in (
            "dx_m", "dt_s", "display_cell_centres_m", "display_first_red_profiles",
            "front_times_s", "front_positions_m", "exact_front_positions_m")} for row in rows]}
    table_keys = ("dx_m", "dt_s", "maximum_front_position_error_m", "front_speed_error_m_per_s",
        "maximum_first_red_full_profile_l1_error_veh", "maximum_common_time_projected_density_l1_error_veh",
        "maximum_common_time_entered_error_veh", "maximum_common_time_exited_error_veh",
        "final_unadmitted_veh", "first_receiving_restriction_diagnostic_s", "pre_free_flow_arrival_discharge_veh")
    table_source = {"scenarios": [
        {"downstream_service": label, "grids": [{key: row[key] for key in table_keys}
            for row in record["arms"][arm]["grids"]]}
        for arm, label in [("NO_EVENT", "unchanged"), ("EVENT_RECOVERY", "reduced and restored")]]}
    for name, source in [("source_data_extended_data_figure_1.json", figure_source),
                         ("source_data_extended_data_table_1.json", table_source)]:
        (args.output_dir / name).write_text(json.dumps(source, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
