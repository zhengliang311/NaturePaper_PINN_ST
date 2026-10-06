"""Independent fixed-input CTM comparison; no traffic solver is imported."""
from __future__ import annotations

import argparse
from bisect import bisect_right
from fractions import Fraction as Q
import json
from math import log2
import os
from pathlib import Path
import platform
import sys
from time import monotonic

import numpy as np
from analyze_t1_continuous_boundary_evidence import Endpoint


def midpoint_front(centres, density, level):
    """One prescribed density-jump midpoint, not a threshold scan."""
    if np.any((density[:-1] == level) & (density[1:] == level)):
        return None
    crossings = np.flatnonzero((density[:-1] < level) & (density[1:] >= level))
    if len(crossings) != 1:
        return None
    i = int(crossings[0])
    return float(centres[i] + (level - density[i]) *
                 (centres[i + 1] - centres[i]) / (density[i + 1] - density[i]))


def first_red_profile_l1(density, dx, front, free_density, jam_density):
    left = np.arange(len(density)) * dx
    free_length = np.minimum(np.maximum(front - left, 0), dx)
    return float(np.sum(free_length * np.abs(density - free_density)
                        + (dx - free_length) * np.abs(density - jam_density)))


def decreasing_errors(errors):
    finite = all(e is not None and np.isfinite(e) and e >= 0 for e in errors)
    passed = finite and all(a > b for a, b in zip(errors, errors[1:]))
    rates = [log2(a / b) if finite and a > 0 and b > 0 else None
             for a, b in zip(errors, errors[1:])] if finite else [None, None]
    return {"errors": errors, "strictly_decreasing": bool(passed), "observed_orders": rates}


def recorded_endpoint(row):
    p = list(map(Q, row["minimal_polynomial_ascending"]))
    if len(p) == 2:
        return Endpoint.rational(-p[0] / p[1])
    centre = -p[1] / (2 * p[2])
    return Endpoint(centre, centre * centre - p[0] / p[2], 2 * row["root_index"] - 1)


class ExistingCurve:
    """Evaluate already-certified coefficients; do not repeat their audit."""
    def __init__(self, rows):
        self.starts = [recorded_endpoint(r["start_s"]) for r in rows]
        self.coefficients = [tuple(map(Q, r["global_coefficients"])) for r in rows]
        self.cache = {}

    def value(self, time):
        if time not in self.cache:
            index = bisect_right(self.starts, Endpoint.rational(time)) - 1
            if index < 0:
                raise ValueError("reference evaluation precedes the recorded boundary")
            p = self.coefficients[index]
            self.cache[time] = p[0] + time * (p[1] + time * p[2])
        return self.cache[time]


def reference_count(x, time, f, g, length, v, w, jam):
    tau, eta = time - x / v, time - (length - x) / w
    if tau < 0:
        return Q(0)
    entering = f.value(tau)
    return entering if eta < 0 else min(entering, g.value(eta) + jam * (length - x))


def write_new(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("run-dir", "config", "origin-run-dir", "coverage-readout-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--simulation-summary", type=Path)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("actual CTM traffic evidence is read only on a server")
    import resource
    import signal
    started = monotonic()
    arms, error, checks = {}, None, {}

    def budget_check(_signum=None, _frame=None):
        if monotonic() - started > 60 or resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 512 * 1024:
            raise RuntimeError("independent comparison exceeded 60 s or 512 MiB")

    def need(name, condition):
        if not condition:
            raise ValueError(name)

    signal.signal(signal.SIGALRM, budget_check)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        simulation = json.loads((args.simulation_summary or args.run_dir / "simulation-summary.json").read_text(encoding="utf-8"))
        origin = json.loads((args.origin_run_dir / "run-summary.json").read_text(encoding="utf-8"))
        coverage = json.loads((args.coverage_readout_dir / "independent-summary.json").read_text(encoding="utf-8"))
        proof = json.loads((args.coverage_readout_dir / "host-completion.json").read_text(encoding="utf-8"))
        need("registered completed references", origin["source_commit"] == config["origin_source_commit"]
             and origin["scientific_status"] == "BOUNDARIES_CLOSED_FRONT_LINEAGE_PARTIAL"
             and proof["source"]["commit"] == config["origin_source_field_independent_commit"]
             and proof["status"] == "COMPLETED" and proof["actual_child_exit_code"] == 0
             and coverage["source_field_coverage_independently_verified"] is True)
        need("registered comparison scope", simulation["scope"] == config["scope"] ==
             "T1_FIXED_INPUT_SIGNALIZED_LINK_CTM_COMPARISON_DEVELOPMENT_ONLY")
        boundary = json.loads((args.origin_run_dir / "boundary-evidence.json").read_text(encoding="utf-8"))
        link = config["link"]
        length, v, w, jam = (Q(link[k]) for k in ("length_m", "free_flow_speed_m_per_s",
                                                 "backward_wave_speed_m_per_s", "jam_density_veh_per_m"))
        capacity = v * w * jam / (v + w)
        demand = capacity * Q(config["demand_capacity_fraction"])
        tolerance = float(Q(config["numerics"]["physical_tolerance"]))
        horizon = Q(config["horizon_seconds"])
        common_times = np.arange(0, float(horizon) + 1, 10)
        front_times = list(map(Q, config["readout"]["primary_front_times_seconds"]))
        level = float(Q(config["readout"]["front_density_level_veh_per_m"]))
        free = Q(config["readout"]["first_red_reference_free_density_veh_per_m"])
        need("prescribed finite shock", free == demand / v and level == float((free + jam) / 2)
             and front_times == [Q(50), Q(54), Q(58)] and float(horizon) == 5400
             and tolerance == 1e-10)
        expected_snapshots = np.array(sorted(set(common_times) | set(map(float, front_times))))
        for arm_id in ("NO_EVENT", "EVENT_RECOVERY"):
            f = ExistingCurve(boundary["arms"][arm_id]["entering_segments"])
            g = ExistingCurve(boundary["arms"][arm_id]["exiting_segments"])
            source_grids = simulation["arms"][arm_id]["grid_results"]
            need("three completed grids", len(source_grids) == 3 and
                 all(row["complete"] for row in source_grids))
            rows = []
            for saved, grid in zip(source_grids, config["grids"]):
                budget_check()
                dx, dt = Q(grid["dx_m"]), Q(grid["dt_s"])
                need("registered grid ordering", saved["grid_id"] == grid["grid_id"]
                     and v * dt / dx == Q(5, 9) and w * dt / dx == Q(1, 6))
                with np.load(args.run_dir / saved["npz_filename"], allow_pickle=False) as archive:
                    data = {key: archive[key] for key in archive.files}
                time = data["time_s"]
                centres, snapshots = data["cell_center_m"], data["snapshot_time_s"]
                density = data["density_veh_per_m"]
                need("time, cell and snapshot coordinates", np.array_equal(time, np.arange(len(time)) * float(dt))
                     and len(time) == int(horizon / dt) + 1
                     and np.array_equal(centres, (np.arange(int(length / dx)) + .5) * float(dx))
                     and np.array_equal(snapshots, expected_snapshots)
                     and density.shape == (len(snapshots), len(centres)))
                need("finite stored arrays", all(np.all(np.isfinite(a)) for a in data.values()))
                entered, exited = data["entered_veh"], data["exited_veh"]
                unadmitted, inventory = data["unadmitted_veh"], data["inventory_veh"]
                h = data["offered_service_veh"]
                a, b = time[:-1], time[1:]
                permitted = a % 60 < 26
                factor = np.ones_like(a)
                if arm_id == "EVENT_RECOVERY":
                    factor[(a >= 1200) & (a < 2100)] = .25
                    ramp = (a >= 2100) & (a < 2700)
                    factor[ramp] = .25 + .75 * ((a[ramp] + b[ramp]) / 2 - 2100) / 600
                service = float(capacity) * permitted * factor
                entry_rate, exit_rate = data["entrance_flux_veh_per_s"], data["exit_flux_veh_per_s"]
                balance = float(np.max(np.abs(inventory - entered + exited)))
                attempted = float(np.max(np.abs(entered + unadmitted - float(demand) * time)))
                service_error = float(np.max(np.abs(data["offered_service_rate_veh_per_s"] - service)))
                step_error = float(max(np.max(np.abs(np.diff(entered) - entry_rate * float(dt))),
                                       np.max(np.abs(np.diff(exited) - exit_rate * float(dt)))))
                snapshot_indices = np.rint(snapshots / float(dt)).astype(int)
                density_balance = float(np.max(np.abs(np.sum(density, axis=1) * float(dx)
                                                       - inventory[snapshot_indices])))
                physical = {
                    "vehicle_balance": balance <= tolerance,
                    "attempted_demand_balance": attempted <= tolerance,
                    "actual_flux_increments": step_error <= tolerance,
                    "snapshot_inventory": density_balance <= tolerance,
                    "snapshot_density_invariant_domain": bool(np.min(density) >= -tolerance and np.max(density) <= float(jam) + tolerance),
                    "phase_permission": bool(np.all(np.abs(exit_rate[~permitted]) <= tolerance)),
                    "entry_demand_bound": bool(np.min(entry_rate) >= -tolerance and np.max(entry_rate) <= float(demand) + tolerance),
                    "exit_service_and_capacity": bool(np.min(exit_rate) >= -tolerance and np.all(exit_rate <= service + tolerance)),
                    "interval_mean_service": service_error <= tolerance,
                    "cumulative_service_increments": bool(np.max(np.abs(np.diff(h) - service * float(dt))) <= tolerance),
                    "unused_service_balance": bool(np.max(np.abs(h - exited - data["unused_service_veh"])) <= tolerance),
                }
                positions, exact_positions, profile_errors = [], [], []
                display_profiles = []
                for t in front_times:
                    index = int(np.flatnonzero(snapshots == float(t))[0])
                    profile = density[index]
                    exact_position = length - Q(25, 19) * (t - 36)
                    positions.append(midpoint_front(centres, profile, level))
                    exact_positions.append(float(exact_position))
                    profile_errors.append(first_red_profile_l1(profile, float(dx), float(exact_position), float(free), float(jam)))
                    display_profiles.append({"time_s": float(t), "density_veh_per_m": profile.tolist()})
                positions_resolved = all(x is not None for x in positions)
                position_error = max(abs(a - b) for a, b in zip(positions, exact_positions)) if positions_resolved else None
                speed = (positions[-1] - positions[0]) / float(front_times[-1] - front_times[0]) if positions_resolved else None
                projected_errors, cumulative_errors = [], []
                for t_float in common_times:
                    budget_check()
                    t = Q(float(t_float))
                    index = int(np.flatnonzero(snapshots == t_float)[0])
                    counts = [reference_count(i * dx, t, f, g, length, v, w, jam)
                              for i in range(len(centres) + 1)]
                    means = np.array([float((a - b) / dx) for a, b in zip(counts, counts[1:])])
                    projected_errors.append(float(np.sum(np.abs(density[index] - means)) * float(dx)))
                    step_index = int(t / dt)
                    cumulative_errors.append([abs(entered[step_index] - float(f.value(t))),
                                              abs(exited[step_index] - float(g.value(t)))])
                onset = np.flatnonzero(float(demand) - entry_rate > tolerance)
                rows.append({
                    "grid_id": grid["grid_id"], "dx_m": float(dx), "dt_s": float(dt),
                    "physical_checks": physical,
                    "maximum_vehicle_balance_error_veh": balance,
                    "maximum_demand_balance_error_veh": attempted,
                    "maximum_density_inventory_error_veh": density_balance,
                    "maximum_step_flux_increment_error_veh": step_error,
                    "maximum_service_mean_error_veh_per_s": service_error,
                    "front_times_s": list(map(float, front_times)), "front_positions_m": positions,
                    "exact_front_positions_m": exact_positions, "maximum_front_position_error_m": position_error,
                    "front_speed_m_per_s": speed,
                    "front_speed_error_m_per_s": abs(speed + float(Q(25, 19))) if speed is not None else None,
                    "maximum_first_red_full_profile_l1_error_veh": max(profile_errors),
                    "maximum_common_time_projected_density_l1_error_veh": max(projected_errors),
                    "maximum_common_time_entered_error_veh": float(np.max(np.array(cumulative_errors)[:, 0])),
                    "maximum_common_time_exited_error_veh": float(np.max(np.array(cumulative_errors)[:, 1])),
                    "first_receiving_restriction_diagnostic_s": float(a[onset[0]]) if len(onset) else None,
                    "pre_free_flow_arrival_discharge_veh": float(exited[int(Q(36) / dt)]),
                    "final_unadmitted_veh": float(unadmitted[-1]), "final_inventory_veh": float(inventory[-1]),
                    "final_offered_service_veh": float(h[-1]),
                    "display_cell_centres_m": centres.tolist(), "display_first_red_profiles": display_profiles,
                })
            trends = {key: decreasing_errors([r[key] for r in rows]) for key in (
                "maximum_front_position_error_m", "front_speed_error_m_per_s",
                "maximum_first_red_full_profile_l1_error_veh")}
            arms[arm_id] = {"grids": rows, "first_red_trends": trends,
                            "final_offered_service_identical_within_physical_tolerance":
                            max(r["final_offered_service_veh"] for r in rows) - min(r["final_offered_service_veh"] for r in rows) <= tolerance}
        checks["all_six_cells_analyzed"] = all(len(a["grids"]) == 3 for a in arms.values())
        checks["all_physical_checks_passed"] = all(all(r["physical_checks"].values()) for a in arms.values() for r in a["grids"])
        checks["common_offered_service"] = all(a["final_offered_service_identical_within_physical_tolerance"] for a in arms.values())
        checks["first_red_front_grid_trend_passed"] = all(all(t["strictly_decreasing"] for t in a["first_red_trends"].values()) for a in arms.values())
        budget_check()
    except (ValueError, KeyError, IndexError, TypeError, OSError, RuntimeError, MemoryError) as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    result = {
        "scope": "INDEPENDENT_SINGLE_LINK_CTM_DENSITY_AND_FINITE_SHOCK_COMPARISON",
        "all_six_cells_analyzed": error is None and checks.get("all_six_cells_analyzed", False),
        "all_physical_checks_passed": error is None and checks.get("all_physical_checks_passed", False),
        "first_red_front_grid_trend_passed": error is None and checks.get("first_red_front_grid_trend_passed", False),
        "scientific_status": "FIRST_RED_GRID_TREND_SUPPORTED" if error is None and all(checks.values())
                             else "SINGLE_LINK_GRID_TREND_UNRESOLVED",
        "arms": arms, "error": error, "elapsed_seconds": monotonic() - started,
        "five_link_or_full_t1_or_gp2_validated": False,
        "physical_evidence_scope": {"all_steps": "BOUNDARY_FLUX_AND_VEHICLE_BALANCE",
            "interior_density": "RECORDED_SNAPSHOTS_ONLY", "all_step_internal_godunov_recomputed": False},
        "environment": {"hostname": platform.node(), "python_executable": sys.executable,
            "machine": platform.machine(), "kernel_release": platform.release(),
            "python": sys.version, "numpy": np.__version__, "numpy_module_file": np.__file__,
            "cpu_affinity": sorted(os.sched_getaffinity(0)),
            "pid": os.getpid(), "ppid": os.getppid(),
            "analysis_allocation_id": os.environ.get("T1_REFERENCE_ALLOCATION_ID"),
            "maximum_peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
            "thread_environment": {key: os.environ.get(key) for key in (
                "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "PYTHONNOUSERSITE", "PYTHONHASHSEED")}},
    }
    output = args.output_dir or args.run_dir
    write_new(output / "independent-readout.json", result)
    summary = dict(result)
    summary["arms"] = {key: {"grids": [{k: v for k, v in row.items() if not k.startswith("display_")}
                                        for row in arm["grids"]],
                             "first_red_trends": arm["first_red_trends"],
                             "final_offered_service_identical_within_physical_tolerance":
                             arm["final_offered_service_identical_within_physical_tolerance"]}
                       for key, arm in arms.items()}
    write_new(output / "independent-summary.json", summary)
    print(json.dumps({key: summary[key] for key in ("scientific_status", "error", "elapsed_seconds")}))
    return 0 if error is None else 2


if __name__ == "__main__":
    raise SystemExit(main())
