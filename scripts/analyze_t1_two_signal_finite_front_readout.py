"""Bounded local finite-front readout from completed serial-reference evidence.

This reads recorded boundary coefficients and eighteen prescribed event-arm
density profiles. It imports neither a reference constructor nor a CTM solver.
The pure finite-piece helpers support artificial local tests only.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

import numpy as np

INPUT_COMMIT = "e743580820edb0c12d6a3b7a648a22d3dbd4be4b"
THREAD_KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
               "PYTHONNOUSERSITE", "PYTHONHASHSEED")
LINK_INDEX = {"A": 0, "B": 1, "C_UP": 2, "C_DOWN": 3}


def need(condition, message):
    if not condition:
        raise ValueError(message)


class RecordedCurve:
    """Evaluate supplied affine coefficients only, without reconstructing traffic."""
    def __init__(self, rows):
        self.rows = [tuple(Q(row[key]) for key in ("start_s", "end_s", "initial_count_veh", "rate_veh_per_s"))
                     for row in rows]
        self.starts = [row[0] for row in self.rows]

    def piece(self, time):
        index = bisect_right(self.starts, time) - 1
        need(index >= 0 and time <= self.rows[-1][1], "local retarded time outside recorded evidence")
        return self.rows[index]

    def value(self, time):
        start, _end, initial, rate = self.piece(time)
        return initial + (time - start) * rate

    def interval_rates(self, start, end):
        need(start < end, "local source interval must have positive duration")
        rows = []
        for a, b, count, rate in self.rows:
            left, right = max(a, start), min(b, end)
            if left < right:
                rows.append((left, right, count + (left - a) * rate, rate))
        need(bool(rows) and rows[0][0] == start and rows[-1][1] == end,
             "local source interval is not completely covered")
        for first, second in zip(rows, rows[1:]):
            need(first[1] == second[0] and first[2] + (first[1] - first[0]) * first[3] == second[2],
                 "local source coefficients have a gap or discontinuity")
        return rows


def certify_profile(curves, descriptor, family, fd):
    """Certify one fixed two-state profile using its actual F/G source pieces."""
    v, w, jam, capacity = (Q(fd[key]) for key in ("free_flow_speed_m_per_s", "backward_wave_speed_m_per_s",
                                               "jam_density_veh_per_m", "capacity_veh_per_s"))
    need(capacity == v * w * jam / (v + w), "triangular capacity relation changed")
    time, length = Q(descriptor["time_s"]), Q(family["length_m"])
    kind = descriptor["front_kind"]
    portion = family[kind]
    a, b = map(Q, portion["t_interval_s"])
    need(a < time < b, "fixed profile lies outside its certified open physical interval")
    position = (Q(portion["position_m"]) if kind == "stationary"
                else w * (Q(portion["terminal_time_s"]) - time))
    left, right = Q(portion["upstream_density_veh_per_m"]), Q(portion["downstream_density_veh_per_m"])
    need(0 < position < length and right > left and right == jam,
         "profile is not an internal positive finite density jump")
    need(left == (Q(0) if kind == "stationary" else capacity / v),
         "prescribed profile side states changed")
    threshold = (left + right) / 2
    need(threshold == Q(portion["half_height_veh_per_m"]), "half height must follow the actual two side states")
    index = LINK_INDEX[descriptor["link_id"]]
    need(index == family["computational_link_index"] == family["upstream_boundary_index"]
         and index + 1 == family["downstream_boundary_index"] and descriptor["link_id"] == family["link_id"],
         "local physical link and recorded boundary indices disagree")
    f, g = curves[index], curves[index + 1]
    tau, eta = time - position / v, time - (length - position) / w
    need(time - length / v >= 0 and time - length / w >= 0,
         "fixed profile does not have a complete common causal domain")
    history = g.interval_rates(time - length / w, time)
    need(all(rate == 0 for _a, _b, _count, rate in history),
         "entire spatial G history is not constant; critical common domains remain possible")
    rates = f.interval_rates(time - length / v, time)
    need(all(0 <= rate <= capacity for _a, _b, _count, rate in rates),
         "actual F source rates do not imply a strict spatial slope")
    minimum_slope = min(jam - rate / v for _a, _b, _count, rate in rates)
    need(minimum_slope >= Q(3, 26), "strict spatial difference slope is below its fixed bound")
    need(f.value(tau) == g.value(eta) + jam * (length - position),
         "fixed finite front does not satisfy actual source equality")
    prefix = f.interval_rates(tau, time)
    need(all(rate / v == left for _a, _b, _count, rate in prefix),
         "actual upstream source does not supply the full prescribed left-state profile")
    if kind == "stationary":
        tau_a, tau_b = map(Q, portion["tau_interval_s"])
        need(tau_a < tau < tau_b, "stationary source time lies outside the specified plateau")
        need(f.value(tau) - g.value(eta) == Q(portion["source_gap_minus_constant_exit_veh"]),
             "stationary source plateau differs from its finite arithmetic prediction")
    else:
        need(eta == Q(portion["eta_s"]), "moving front uses a different G source time")
        source_a, source_b = map(Q, portion["tau_interval_s"])
        need(source_a < tau < source_b, "moving source time lies outside the prescribed C-rate interval")
    speed = Q(0) if kind == "stationary" else -w
    flux_left = v * left
    need((Q(0) - flux_left) / (right - left) == speed,
         "actual side states do not satisfy the prescribed Rankine-Hugoniot speed")
    return {"profile_id": descriptor["profile_id"], "link_id": descriptor["link_id"],
            "front_kind": kind, "time_s": str(time), "position_m": str(position),
            "upstream_density": str(left), "downstream_density": str(right),
            "half_height": str(threshold), "tau_s": str(tau), "eta_s": str(eta),
            "minimum_D_x": str(minimum_slope), "speed_m_per_s": str(speed),
            "unique_finite_front_certified": True}


def cell_centre_upcross(centres, density, threshold):
    """Only actual centres can bracket a unique upward half-height crossing."""
    centres, density = np.asarray(centres, float), np.asarray(density, float)
    need(centres.ndim == density.ndim == 1 and len(centres) == len(density) and len(centres) >= 2,
         "finite centre-density arrays are incompatible")
    need(np.all(np.isfinite(centres)) and np.all(np.isfinite(density))
         and np.all(np.diff(centres) > 0), "actual profile has nonfinite or unordered centres")
    candidates = []
    for i in range(len(density) - 1):
        lo, hi = density[i], density[i + 1]
        if lo == hi == threshold:
            return {"status": "UNRESOLVED", "reason": "HALF_HEIGHT_PLATEAU", "position_m": None}
        if lo < threshold < hi:
            x = centres[i] + (threshold - lo) * (centres[i + 1] - centres[i]) / (hi - lo)
            candidates.append(float(x))
    for i in range(1, len(density) - 1):
        if density[i] == threshold and density[i - 1] < threshold < density[i + 1]:
            candidates.append(float(centres[i]))
    if len(candidates) != 1:
        return {"status": "UNRESOLVED", "reason": "NO_TRUE_CENTRE_BRACKET" if not candidates
                else "MULTIPLE_TRUE_UPCROSSES", "position_m": None}
    return {"status": "RESOLVED", "reason": None, "position_m": candidates[0]}


def continuous_profile_l1(density, dx, position, left, right):
    """Integrate the absolute error before summing; do not project the jump."""
    density = np.asarray(density, float)
    starts = np.arange(len(density), dtype=float) * dx
    left_width = np.maximum(0., np.minimum(starts + dx, position) - starts)
    right_width = dx - left_width
    return float(np.sum(left_width * np.abs(density - left) + right_width * np.abs(density - right)))


def speed_readouts(rows, pairs, grid_ids):
    lookup = {(row["profile_id"], row["grid_id"]): row for row in rows}
    results = []
    for pair in pairs:
        for grid in grid_ids:
            first = lookup.get((pair["profile_ids"][0], grid))
            last = lookup.get((pair["profile_ids"][1], grid))
            ready = first is not None and last is not None and first["position_status"] == last["position_status"] == "RESOLVED"
            speed = ((last["numerical_position_m"] - first["numerical_position_m"])
                     / (last["time_s"] - first["time_s"])) if ready else None
            true_speed = float(Q(pair["reference_speed_m_per_s"]))
            results.append({"link_id": pair["link_id"], "grid_id": grid,
                            "status": "RESOLVED" if ready else "UNRESOLVED",
                            "speed_m_per_s": speed, "reference_speed_m_per_s": true_speed,
                            "absolute_speed_error_m_per_s": abs(speed - true_speed) if ready else None})
    return results


def write_new(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        stream.write("\n")


def environment(allocation):
    return {"hostname": platform.node(), "machine": platform.machine(), "kernel_release": platform.release(),
            "python_executable": sys.executable, "python": sys.version, "numpy": np.__version__, "numpy_module_file": np.__file__,
            "cpu_affinity": sorted(os.sched_getaffinity(0)), "pid": os.getpid(), "ppid": os.getppid(),
            "analysis_allocation_id": allocation, "thread_environment": {key: os.environ.get(key) for key in THREAD_KEYS}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "input-run-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--allocation-id", required=True)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("actual finite-front evidence analysis requires a server")
    import resource
    import signal
    started = monotonic()
    args.output_dir.mkdir(parents=True, exist_ok=False)
    certificates, rows, displays, error = [], [], [], None

    def budget_check(_signum=None, _frame=None):
        if monotonic() - started > 60 or resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 512 * 1024:
            raise RuntimeError("finite-front readout exceeded its fixed 60 s or 512 MiB budget")

    signal.signal(signal.SIGALRM, budget_check)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    speeds = []
    try:
        need(os.environ.get("T1_REFERENCE_ALLOCATION_ID") == args.allocation_id, "current analysis allocation does not match")
        design = json.loads(args.config.read_text(encoding="utf-8"))
        need(design["budget"]["maximum_wall_seconds_total"] == 60
             and design["budget"]["maximum_peak_rss_mib"] == 512
             and design["budget"]["new_traffic_cell_updates"] == 0,
             "finite-front readout budget or evidence-only scope changed")
        need(design["origin"]["source_commit"] == INPUT_COMMIT, "finite-front input source differs from the completed original")
        base = json.loads((Path(__file__).resolve().parents[1] / design["base_design_path"]).read_text(encoding="utf-8"))
        old = args.input_run_dir.resolve()
        need(old == Path(design["origin"]["run_dir"]), "finite-front readout uses a different original run")
        host = json.loads((old / design["origin"]["host_completion_relative_path"]).read_text(encoding="utf-8"))
        prior = json.loads((old / design["origin"]["independent_summary_relative_path"]).read_text(encoding="utf-8"))
        traffic = old / design["origin"]["traffic_subdir"]
        manifest = json.loads((traffic / "simulation-summary.json").read_text(encoding="utf-8"))
        record = json.loads((traffic / design["origin"]["reference_boundaries_filename"]).read_text(encoding="utf-8"))
        need(host["status"] == "COMPLETED" and host["source"]["commit"] == INPUT_COMMIT
             and prior["source_commit"] == record["source_commit"] == manifest["source_commit"] == INPUT_COMMIT
             and prior["all_requested_cells_analyzed"] and prior["all_independent_physical_checks_passed"],
             "original completion and independent source support are not established")
        need(design["arm_id"] == "EVENT_INTERNAL_CLOSURE", "only the fixed internal-closure arm is permitted")
        curves = [RecordedCurve(source) for source in record["arms"][design["arm_id"]]["boundaries"]]
        families = {family["family_id"]: family for family in design["front_families"]}
        for descriptor in design["profiles"]:
            budget_check()
            certificates.append(certify_profile(curves, descriptor, families[descriptor["family_id"]], base["fundamental_diagram"]))
        saved = {row["grid_id"]: row for row in manifest["arms"][design["arm_id"]]["grid_results"]}
        for grid in design["grids"]:
            budget_check()
            need(grid["npz_filename"] == saved[grid["grid_id"]]["npz_filename"] and saved[grid["grid_id"]]["complete"],
                 "fixed event grid is not the completed original density archive")
            with np.load(traffic / grid["npz_filename"], allow_pickle=False) as archive:
                times, states = archive["time_s"], archive["step_density_veh_per_m"]
                offsets, centres = archive["segment_cell_offsets"], archive["cell_center_m"]
                dx, dt = float(archive["dx_m"]), Q(grid["dt_s"])
                need(dx == float(Q(grid["dx_m"])) and float(archive["dt_s"]) == float(dt), "grid spacing identity changed")
                for certificate in certificates:
                    budget_check()
                    time = Q(certificate["time_s"])
                    step = time / dt
                    need(step.denominator == 1 and 0 <= step < len(times) and times[int(step)] == float(time),
                         "fixed profile has no actual saved grid-time density")
                    index = LINK_INDEX[certificate["link_id"]]
                    a, b = int(offsets[index]), int(offsets[index + 1])
                    rho, x = states[int(step), a:b], centres[a:b]
                    length = Q(families[next(row["family_id"] for row in design["profiles"]
                                           if row["profile_id"] == certificate["profile_id"])]["length_m"])
                    need((b - a) * Q(grid["dx_m"]) == length and np.all(np.isfinite(rho)),
                         "actual selected link density does not tile its physical length")
                    crossing = cell_centre_upcross(x, rho, float(Q(certificate["half_height"])))
                    ref = float(Q(certificate["position_m"]))
                    numerical = crossing["position_m"]
                    row = {"profile_id": certificate["profile_id"], "link_id": certificate["link_id"],
                           "front_kind": certificate["front_kind"], "grid_id": grid["grid_id"],
                           "time_s": float(time), "reference_position_m": ref,
                           "position_status": crossing["status"], "position_reason": crossing["reason"],
                           "reference_front_inside_centre_support": bool(x[0] <= ref <= x[-1]),
                           "numerical_position_m": numerical,
                           "absolute_position_error_m": abs(numerical - ref) if numerical is not None else None,
                           "continuous_profile_l1_error_veh": continuous_profile_l1(rho, dx, ref,
                               float(Q(certificate["upstream_density"])), float(Q(certificate["downstream_density"])))}
                    rows.append(row)
                    displays.append({"profile_id": row["profile_id"], "grid_id": row["grid_id"],
                                     "cell_center_m": x.tolist(), "cell_density_veh_per_m": rho.tolist()})
            del times, states
        speeds = speed_readouts(rows, design["speed_pairs"], [grid["grid_id"] for grid in design["grids"]])
        need(len(certificates) == 18 and len(rows) == 54, "fixed eighteen profiles and three grids were not completely read")
        budget_check()
    except (ValueError, KeyError, IndexError, TypeError, OSError, RuntimeError, MemoryError, StopIteration) as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    passed = error is None and len(certificates) == 18 and len(rows) == 54
    resolved = sum(row["position_status"] == "RESOLVED" for row in rows)
    numerical_status = "ALL_RESOLVED" if passed and resolved == 54 else "PARTIAL" if resolved else "UNRESOLVED"
    status = "LOCAL_FINITE_FRONTS_CERTIFIED_NUMERICAL_POSITION_" + numerical_status if passed else "LOCAL_FRONT_READOUT_UNRESOLVED"
    summary = {"source_commit": args.source_commit, "input_source_commit": INPUT_COMMIT,
               "status": status, "error": error,
               "all_requested_profiles_analyzed": passed, "all_local_continuous_fronts_certified": len(certificates) == 18,
               "requested_spatiotemporal_profile_count": 18, "analyzed_grid_profile_count": len(rows),
               "numerical_position_status": numerical_status, "resolved_position_count": resolved,
               "unresolved_position_count": len(rows) - resolved, "profiles": rows,
               "local_continuous_certificates": certificates, "speed_pairs": speeds,
               "actual_readout_wall_seconds": monotonic() - started,
               "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
               "finite_front_cross_node_target_status": "PARTIAL_NOT_AN_ARRIVAL_EXTRAPOLATION",
               "full_t1_or_gp2_validated": False, "environment": environment(args.allocation_id)}
    write_new(args.output_dir / "finite-front-summary.json", summary)
    write_new(args.output_dir / "finite-front-readout.json", {"summary": summary, "actual_profiles": displays})
    print(json.dumps({key: summary[key] for key in ("status", "error", "actual_readout_wall_seconds")}))
    return 0 if passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
