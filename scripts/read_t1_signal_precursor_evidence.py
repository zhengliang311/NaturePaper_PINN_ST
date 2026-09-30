"""Read existing half-second evidence; no solver calls or output-file writes.

Post-result descriptive scope: fixed signal windows, recorded onset intervals,
and the two exceptional exit-storage extrema. No threshold search or regrading.
"""

import argparse
import json
from pathlib import Path

import numpy as np


METHODS = ("LTM_dt0p5", "CTM_25m_dt0p5", "CTM_12p5m_dt0p5")
POINTS = (1710, 1721.5, 1722.5, 1723, 1730, 1735.5, 1740, 1753.5, 1754, 1760)
WINDOWS = ((1680, 1706), (1710, 1736), (1740, 1766), (1770, 1796))


def read_evidence(run_dir):
    summary = json.loads((run_dir / "run-summary.json").read_text())
    dt = summary["time_step_seconds"]
    tolerance = summary["restriction_interval_mass_tolerance_vehicles"]
    capacity = 0.4807692307692308
    critical_density = capacity / (500 / 36)
    out = {
        "scope": "Existing-evidence descriptive postprocessing; no traffic evolution",
        "source_commit_of_evidence": summary["source_commit"],
        "time_step_seconds": dt,
        "restriction_mass_tolerance_unchanged": tolerance,
        "capacity_vehicles_per_second": capacity,
        "critical_density_vehicles_per_m": critical_density,
        "fixed_green_windows_seconds": WINDOWS,
        "merge": {},
        "exit_storage_extrema": {},
    }
    with np.load(run_dir / "per-step-evidence.npz", allow_pickle=False) as evidence:
        times = evidence["time_seconds"]
        intervals = times[:-1]
        factors = evidence["signal_factors"]
        if dt != 0.5 or times.shape != (10801,) or factors.shape != (10800, 2):
            raise ValueError("This readout requires the completed half-second design")
        if not np.array_equal(times, np.arange(10801) * dt):
            raise ValueError("State times do not match interval indexing")
        for method in METHODS:
            key = method + "_EVENT_RECOVERY"
            receiving = evidence[key + "__merge_receiving"]
            permitted = evidence[key + "__merge_permitted"].sum(1)
            actual = evidence[key + "__merge_actual"].sum(1)
            shortfall = permitted - actual
            first = summary["runs"][key]["downstream_receiving_restriction_at_merge"]["onset_seconds"]
            density = None if method == METHODS[0] else evidence[key + "__cell_density"][:, 2, :]
            control_density = None if density is None else evidence[method + "_NO_EVENT__cell_density"][:, 2, :]

            def point(t):
                i = int(t / dt)
                row = {
                    "time_seconds": float(t),
                    "active_movement": "A" if factors[i, 0] else ("B" if factors[i, 1] else "NONE"),
                    "receiving_fraction_of_capacity": float(receiving[i] / (capacity * dt)),
                    "permitted_vehicles_per_second": float(permitted[i] / dt),
                    "actual_vehicles_per_second": float(actual[i] / dt),
                    "shortfall_vehicles_per_second": float(shortfall[i] / dt),
                }
                if density is not None:
                    row["trunk_upstream_cell_density_minus_critical"] = float(density[i, 0] - critical_density)
                    row["trunk_upstream_cell_event_minus_no_event_density"] = float(density[i, 0] - control_density[i, 0])
                return row

            window_rows = []
            for begin, end in WINDOWS:
                mask = (intervals >= begin) & (intervals < end)
                hit = mask & (permitted > tolerance) & (shortfall > tolerance)
                window_rows.append({
                    "interval_seconds": [begin, end],
                    "first_registered_restriction_seconds": float(intervals[np.flatnonzero(hit)[0]]) if hit.any() else None,
                    "restricted_interval_count": int(hit.sum()),
                    "minimum_receiving_fraction_of_capacity": float(receiving[mask].min() / (capacity * dt)),
                    "maximum_shortfall_vehicles_per_second": float(shortfall[mask].max() / dt),
                    "integrated_sending_opportunity_shortfall_vehicles": float(shortfall[mask].sum()),
                })
            supply_hit = (intervals >= 1680) & (intervals < 1800) & ((capacity * dt - receiving) > tolerance)
            row = {
                "registered_first_restriction_detail": point(first),
                "first_capacity_receiving_shortfall_in_fixed_window_seconds": float(intervals[np.flatnonzero(supply_hit)[0]]) if supply_hit.any() else None,
                "fixed_points": [point(t) for t in POINTS],
                "green_windows": window_rows,
            }
            if density is not None:
                width = 25 if method == METHODS[1] else 12.5
                row["trunk_cell_average_density_profiles"] = [
                    {
                        "time_seconds": t,
                        "cell_width_m": width,
                        "upstream_first_six_cells_minus_critical": (density[int(t / dt), :6] - critical_density).tolist(),
                        "downstream_last_six_cells_minus_critical": (density[int(t / dt), -6:] - critical_density).tolist(),
                    }
                    for t in (1710, first, 1740, 1754)
                ]
            out["merge"][method] = row

        reference = METHODS[0] + "_EVENT_RECOVERY"
        for method in METHODS[1:]:
            key = method + "_EVENT_RECOVERY"
            sampled_times = evidence[key + "__sampled_time_seconds"]
            exit_errors = np.column_stack([
                evidence[key + "__sampled_" + name + "_link_storage_vehicles"]
                - evidence[reference + "__sampled_" + name + "_link_storage_vehicles"]
                for name in ("PRIMARY_EXIT", "BYPASS_EXIT")
            ])
            arrival_error = np.vstack([np.zeros(2), np.cumsum(evidence[key + "__diverge_outgoing"] - evidence[reference + "__diverge_outgoing"], axis=0)])
            departure_error = np.vstack([np.zeros(2), np.cumsum(evidence[key + "__sink_discharge"] - evidence[reference + "__sink_discharge"], axis=0)])
            extrema = []
            for column, name in enumerate(("PRIMARY_EXIT", "BYPASS_EXIT")):
                j = int(np.argmax(np.abs(exit_errors[:, column])))
                t = float(sampled_times[j])
                i = int(t / dt)
                extrema.append({
                    "exit": name,
                    "time_seconds": t,
                    "signed_storage_error_vehicles": float(exit_errors[j, column]),
                    "both_exit_storage_errors_vehicles": exit_errors[j].tolist(),
                    "cumulative_arrival_errors_vehicles": arrival_error[i].tolist(),
                    "cumulative_departure_errors_vehicles": departure_error[i].tolist(),
                    "neighbor_common_points": [
                        {"time_seconds": float(sampled_times[n]), "both_exit_storage_errors_vehicles": exit_errors[n].tolist()}
                        for n in range(max(0, j - 1), min(len(sampled_times), j + 2))
                    ],
                })
            out["exit_storage_extrema"][method] = {
                "extrema": extrema,
                "maximum_abs_primary_minus_three_bypass_error_vehicles": float(np.abs(exit_errors[:, 0] - 3 * exit_errors[:, 1]).max()),
            }
    out["interpretation_limits"] = [
        "Shortfall integral counts repeated sending opportunities, not distinct blocked vehicles",
        "Cell averages and first receiving restriction do not locate a continuous geometric queue front",
        "No revised acceptance, convergence, PINN effect or field-validation claim",
    ]
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(read_evidence(args.run_dir), ensure_ascii=False, separators=(",", ":"), allow_nan=False))
