"""Server-only twelve-snapshot bridge; read saved evidence, never evolve traffic."""
from __future__ import annotations

import argparse
from bisect import bisect_right
from datetime import datetime, timezone
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

import numpy as np

from analyze_t1_continuous_boundary_evidence import Endpoint
from analyze_t1_signalized_link_ctm_comparison import ExistingCurve, recorded_endpoint, reference_count

ROOT = Path(__file__).resolve().parents[1]
TIMES = (1190, 1200, 1210, 1640, 1650, 1660, 2090, 2100, 2110, 2690, 2700, 2710)
THREAD_KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
               "PYTHONNOUSERSITE", "PYTHONHASHSEED")


class FiniteSegmentCurve:
    """A separate finite-polynomial evaluation of already-certified segments."""
    def __init__(self, rows):
        self.starts = [recorded_endpoint(row["start_s"]) for row in rows]
        self.polynomials = [tuple(map(Q, row["global_coefficients"])) for row in rows]

    def value(self, t):
        index = bisect_right(self.starts, Endpoint.rational(t)) - 1
        if index < 0:
            raise ValueError("finite-segment evaluation precedes the certified curve")
        return sum(c * t ** power for power, c in enumerate(self.polynomials[index]))


def independent_cell_means(t, dx, cell_count, f, g, length, v, w, jam):
    """Finite-cell formula, separate from reference_count and its evaluator."""
    cumulative = []
    for cell_edge in range(cell_count + 1):
        x = cell_edge * dx
        entrance_time = t - x / v
        exit_time = t - (length - x) / w
        if entrance_time < 0:
            cumulative.append(Q(0))
        elif exit_time < 0:
            cumulative.append(f.value(entrance_time))
        else:
            entrance_candidate = f.value(entrance_time)
            exit_candidate = g.value(exit_time) + jam * (length - x)
            cumulative.append(entrance_candidate if entrance_candidate <= exit_candidate else exit_candidate)
    return np.asarray([float((cumulative[j] - cumulative[j + 1]) / dx)
                       for j in range(cell_count)])


def window_readout(time, entry_rate, entered, unadmitted, demand, end, width, criterion):
    """Rate integral and a separate cumulative-ledger readout of the same window."""
    first = np.flatnonzero(time == end - width)
    last = np.flatnonzero(time == end)
    if len(first) != 1 or len(last) != 1:
        raise ValueError("the fixed ten-second window is absent from the stored step clock")
    a, b = int(first[0]), int(last[0])
    dt = np.diff(time[a:b + 1])
    deficit = demand - entry_rate[a:b]
    ledger_increments = np.diff(unadmitted[a:b + 1])
    ledger_rates = ledger_increments / dt
    amount_rate = float(np.dot(deficit, dt))
    amount_entered = float(demand * width - entered[b] + entered[a])
    amount_unadmitted = float(unadmitted[b] - unadmitted[a])
    duration_rate = float(np.sum(dt[deficit > criterion]))
    duration_ledger = float(np.sum(dt[ledger_rates > criterion]))
    return {
        "rate_deficit_veh": amount_rate,
        "entered_ledger_deficit_veh": amount_entered,
        "unadmitted_ledger_deficit_veh": amount_unadmitted,
        "receiving_limited_duration_s": duration_rate,
        "ledger_receiving_limited_duration_s": duration_ledger,
        "maximum_step_deficit_ledger_difference_veh": float(np.max(np.abs(deficit * dt - ledger_increments))),
        "integral_ledger_difference_veh": max(abs(amount_rate - amount_entered), abs(amount_rate - amount_unadmitted)),
        "duration_classification_agrees": bool(np.array_equal(deficit > criterion, ledger_rates > criterion)),
    }


def permission_and_factor(arm, t):
    """Right-continuous instantaneous signal permission, not interval-average flow."""
    permitted = t % 60 < 26
    factor = Q(1)
    if arm == "EVENT_RECOVERY":
        if Q(1200) <= t < Q(2100):
            factor = Q(1, 4)
        elif Q(2100) <= t < Q(2700):
            factor = Q(1, 4) + Q(3, 4) * (t - 2100) / 600
    return bool(permitted), float(factor)


def environment(allocation):
    return {"hostname": platform.node(), "machine": platform.machine(),
            "kernel_release": platform.release(), "python_executable": sys.executable,
            "python": sys.version, "numpy": np.__version__, "numpy_module_file": np.__file__,
            "cpu_affinity": sorted(os.sched_getaffinity(0)), "pid": os.getpid(), "ppid": os.getppid(),
            "analysis_allocation_id": allocation,
            "thread_environment": {key: os.environ.get(key) for key in THREAD_KEYS}}


def write_new(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, separators=(",", ":"), allow_nan=False)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ctm-run-dir", "origin-run-dir", "ctm-proof-dir", "reference-proof-dir", "config", "output-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--allocation-id", required=True)
    args = parser.parse_args()
    if platform.system() != "Linux" or args.allocation_id != os.environ.get("T1_REFERENCE_ALLOCATION_ID"):
        raise RuntimeError("actual event evidence is read only within the declared server allocation")
    import resource
    import signal
    started, started_utc = monotonic(), datetime.now(timezone.utc).isoformat()
    rows, error, completed = [], None, False
    checks = {"finite_segment_cell_means_agree": True, "snapshot_inventory_ledger_agrees": True,
              "fixed_window_deficit_ledgers_agree": True, "fixed_criterion_duration_classification_agrees": True}

    def budget(_signum=None, _frame=None):
        if monotonic() - started > 60 or resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 512 * 1024:
            raise RuntimeError("bounded bridge exceeded total 60 seconds or 512 MiB")

    signal.signal(signal.SIGALRM, budget)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        if (tuple(config["times_seconds"]) != TIMES or config["preceding_window_seconds"] != 10
                or Q(config["rate_criterion_veh_per_s"]) != Q(1, 10**10)
                or Q(config["comparison_tolerance_veh"]) != Q(1, 10**10)
                or config["budget"] != {"maximum_total_readout_wall_seconds": 60, "maximum_peak_rss_mib": 512,
                                       "maximum_summary_bytes": 40000, "threads": 1, "automatic_retry": False}):
            raise ValueError("the prescribed times, criterion or total readout budget changed")
        design = json.loads((ROOT / config["comparison_design_path"]).read_text(encoding="utf-8"))
        if (config["arm_ids"] != ["NO_EVENT", "EVENT_RECOVERY"]
                or config["grid_ids"] != [grid["grid_id"] for grid in design["grids"]]):
            raise ValueError("the declared six original cells changed")
        origin = json.loads((args.origin_run_dir / "run-summary.json").read_text(encoding="utf-8"))
        ctm_proof = json.loads((args.ctm_proof_dir / "host-completion.json").read_text(encoding="utf-8"))
        reference_proof = json.loads((args.reference_proof_dir / "host-completion.json").read_text(encoding="utf-8"))
        if (origin["source_commit"] != config["origin_source_commit"]
                or ctm_proof["source"]["commit"] != config["ctm_independent_source_commit"]
                or reference_proof["source"]["commit"] != config["reference_independent_source_commit"]
                or any(p["status"] != "COMPLETED" or p["actual_child_exit_code"] != 0
                       for p in (ctm_proof, reference_proof))):
            raise ValueError("the bridge does not point to the recorded completed origins")
        boundary = json.loads((args.origin_run_dir / "boundary-evidence.json").read_text(encoding="utf-8"))
        link = design["link"]
        length, v, w, jam = (Q(link[key]) for key in ("length_m", "free_flow_speed_m_per_s",
                                                   "backward_wave_speed_m_per_s", "jam_density_veh_per_m"))
        demand = v * w * jam / (v + w) * Q(design["demand_capacity_fraction"])
        tolerance, criterion = float(Q(config["comparison_tolerance_veh"])), float(Q(config["rate_criterion_veh_per_s"]))
        for arm in ("NO_EVENT", "EVENT_RECOVERY"):
            f_rows, g_rows = boundary["arms"][arm]["entering_segments"], boundary["arms"][arm]["exiting_segments"]
            f, g = ExistingCurve(f_rows), ExistingCurve(g_rows)
            independent_f, independent_g = FiniteSegmentCurve(f_rows), FiniteSegmentCurve(g_rows)
            for grid in design["grids"]:
                budget()
                dx, dt = Q(grid["dx_m"]), Q(grid["dt_s"])
                with np.load(args.ctm_run_dir / f"{arm}_{grid['grid_id']}.npz", allow_pickle=False) as archive:
                    time, snapshots = archive["time_s"], archive["snapshot_time_s"]
                    density, centres = archive["density_veh_per_m"], archive["cell_center_m"]
                    entered, exited = archive["entered_veh"], archive["exited_veh"]
                    unadmitted, inventory = archive["unadmitted_veh"], archive["inventory_veh"]
                    entry_rate = archive["entrance_flux_veh_per_s"]
                    saved_dx, saved_dt = float(archive["dx_m"]), float(archive["dt_s"])
                if (len(centres) != int(length / dx) or density.shape != (len(snapshots), len(centres))
                        or saved_dx != float(dx) or saved_dt != float(dt)):
                    raise ValueError("stored fixed-grid density coordinates are inconsistent")
                for t_int in TIMES:
                    budget()
                    t = Q(t_int)
                    matches = np.flatnonzero(snapshots == t_int)
                    step_matches = np.flatnonzero(time == t_int)
                    if len(matches) != 1 or len(step_matches) != 1:
                        raise ValueError("a prescribed existing snapshot or ledger sample is absent")
                    profile, step_index = density[int(matches[0])], int(step_matches[0])
                    counts = [reference_count(j * dx, t, f, g, length, v, w, jam) for j in range(len(centres) + 1)]
                    means = np.asarray([float((counts[j] - counts[j + 1]) / dx) for j in range(len(centres))])
                    separate_means = independent_cell_means(t, dx, len(centres), independent_f, independent_g,
                                                           length, v, w, jam)
                    formula_difference = float(np.max(np.abs(means - separate_means)))
                    density_inventory_difference = float(abs(np.sum(profile) * float(dx) - inventory[step_index]))
                    window = window_readout(time, entry_rate, entered, unadmitted, float(demand), t_int, 10., criterion)
                    independent_boundary_difference = float(max(abs(f.value(t) - independent_f.value(t)),
                                                                abs(g.value(t) - independent_g.value(t))))
                    checks["finite_segment_cell_means_agree"] &= formula_difference <= tolerance and independent_boundary_difference <= tolerance
                    checks["snapshot_inventory_ledger_agrees"] &= density_inventory_difference <= tolerance
                    checks["fixed_window_deficit_ledgers_agree"] &= (window["integral_ledger_difference_veh"] <= tolerance
                        and window["maximum_step_deficit_ledger_difference_veh"] <= tolerance)
                    checks["fixed_criterion_duration_classification_agrees"] &= window["duration_classification_agrees"]
                    permitted, factor = permission_and_factor(arm, t)
                    row = {"arm_id": arm, "grid_id": grid["grid_id"], "time_s": t_int,
                           "projected_profile_l1_error_veh": float(np.sum(np.abs(profile - means)) * float(dx)),
                           "maximum_density_error_veh_per_m": float(np.max(np.abs(profile - means))),
                           "inventory_error_veh": float(inventory[step_index] - float(f.value(t) - g.value(t))),
                           "entered_error_veh": float(entered[step_index] - float(f.value(t))),
                           "exited_error_veh": float(exited[step_index] - float(g.value(t))),
                           **window, "signal_permitted": permitted, "instantaneous_service_factor": factor,
                           "cell_mean_formula_difference_veh_per_m": formula_difference,
                           "snapshot_inventory_difference_veh": density_inventory_difference}
                    if not all(np.isfinite(value) for value in row.values() if isinstance(value, (float, int))):
                        raise ValueError("a requested bridge readout contains nonfinite evidence")
                    rows.append(row)
        completed = len(rows) == 72
        budget()
    except (ValueError, KeyError, IndexError, TypeError, OSError, RuntimeError, MemoryError) as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    verified = completed and error is None and all(checks.values())
    result = {"scope": "BOUNDED_EXISTING_SIGNALIZED_LINK_EVENT_BRIDGE", "source_commit": args.source_commit,
              "started_at_utc": started_utc, "finished_at_utc": datetime.now(timezone.utc).isoformat(),
              "all_requested_times_read": completed and error is None, "all_independent_checks_passed": verified,
              "scientific_status": "BOUNDED_EVENT_BRIDGE_READOUT_COMPLETE" if verified else "BOUNDED_EVENT_BRIDGE_READOUT_UNRESOLVED",
              "checks": {key: bool(value) for key, value in checks.items()}, "error": error,
              "readout_seconds": monotonic() - started,
              "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
              "environment": environment(args.allocation_id), "rows": rows,
              "interpretation": {"density_error": "EXACT_CELL_MEAN_PROJECTION_NOT_FULL_CONTINUOUS_PROFILE_L1",
                  "window": "PRECEDING_TEN_SECONDS_LEFT_CLOSED_RIGHT_OPEN",
                  "receiving_duration": "NUMERICAL_ENTRANCE_RESTRICTION_DIAGNOSTIC_NOT_PHYSICAL_FRONT",
                  "unadmitted_demand": "AMOUNT_OF_DISCARDED_DEMAND_NOT_INDEPENDENT_VEHICLE_SAMPLE",
                  "instantaneous_service_factor": "RIGHT_CONTINUOUS_AT_SNAPSHOT_TIME",
                  "certified_receiving_time_s": 1650,
                  "traffic_evolution_executed": False, "convergence_verdict_created": False}}
    write_new(args.output_dir / "bridge-readout.json", result)
    summary = {key: value for key, value in result.items() if key != "rows"}
    summary["columns"] = list(rows[0]) if rows else []
    summary["rows"] = [[row[column] for column in summary["columns"]] for row in rows]
    if len(json.dumps(summary, separators=(",", ":"), allow_nan=False).encode("utf-8")) + 1 > 40000:
        raise RuntimeError("the fixed small-summary size was exceeded; preserve the full server readout")
    write_new(args.output_dir / "bridge-summary.json", summary)
    print(json.dumps({key: summary[key] for key in ("scientific_status", "error", "readout_seconds", "peak_rss_mib")}))
    return 0 if verified else 2


if __name__ == "__main__":
    raise SystemExit(main())
