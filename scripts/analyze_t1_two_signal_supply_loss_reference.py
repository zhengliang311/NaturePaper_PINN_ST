"""Independently read exact serial boundaries and every saved Godunov step.

No reference or traffic constructor is imported. Actual evidence is server-only;
the pure finite-record helpers are also used by artificial arithmetic tests.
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

ARM_IDS = ("NO_EVENT", "EVENT_INTERNAL_CLOSURE")
NODE_IDS = ("SOURCE", "J1", "J2", "I_INTERNAL", "SINK")
THREAD_KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
               "PYTHONNOUSERSITE", "PYTHONHASHSEED")


def need(name, condition):
    if not condition:
        raise ValueError(name)


class AffineCurve:
    """A separate evaluation of recorded rational coefficients."""
    def __init__(self, rows, horizon):
        self.rows = [tuple(Q(row[k]) for k in ("start_s", "end_s", "initial_count_veh", "rate_veh_per_s"))
                     for row in rows]
        previous, count = Q(0), Q(0)
        for start, end, initial, rate in self.rows:
            need("contiguous continuous nonnegative cumulative boundary",
                 start == previous and end > start and initial == count and rate >= 0)
            previous, count = end, initial + (end - start) * rate
        need("complete initially zero boundary", bool(self.rows) and previous == horizon)
        self.starts = [row[0] for row in self.rows]
        self.horizon = horizon

    def piece(self, time):
        need("recorded boundary causal time", 0 <= time <= self.horizon)
        return self.rows[bisect_right(self.starts, time) - 1]

    def value(self, time):
        if time < 0:
            return Q(0)
        start, _end, initial, rate = self.piece(time)
        return initial + (time - start) * rate

    def rate(self, time):
        return Q(0) if time < 0 else self.piece(time)[3]


def physics(design):
    fd = design["fundamental_diagram"]
    v, w, jam, capacity = (Q(fd[k]) for k in ("free_flow_speed_m_per_s", "backward_wave_speed_m_per_s",
                                             "jam_density_veh_per_m", "capacity_veh_per_s"))
    lengths = [Q(row["length_m"]) for row in design["computational_links"]]
    need("triangular capacity and positive geometry", v > 0 and w > 0 and jam > 0
         and all(length > 0 for length in lengths) and capacity == v * w * jam / (v + w))
    return v, w, jam, capacity, Q(design["source"]["demand_veh_per_s"]), lengths


def node_capacities(time, design, arm_id):
    _v, _w, _jam, capacity, demand, _lengths = physics(design)
    signal = design["signals"]
    cycle, green = Q(signal["cycle_seconds"]), Q(signal["permitted_local_interval_seconds"][1])
    permitted = [capacity if (time - Q(node["offset_seconds"])) % cycle < green else Q(0)
                 for node in design["nodes"][:2]]
    arm = next(row for row in design["arms"] if row["arm_id"] == arm_id)
    if arm_id == "NO_EVENT":
        point = capacity * Q(arm["internal_capacity_fraction"])
    else:
        stage = next(row for row in arm["capacity_stages"] if Q(row["start_s"]) <= time < Q(row["end_s"]))
        point = capacity * Q(stage["capacity_fraction"])
    return [demand, *permitted, point, capacity * Q(design["sink"]["supply_capacity_fraction"])]


def necessary_cuts(curves, design, arm_id):
    v, w, _jam, _capacity, _demand, lengths = physics(design)
    horizon = Q(design["horizon_seconds"])
    cuts = {Q(0), horizon}
    for curve in curves:
        cuts.update(curve.starts)
    for i, length in enumerate(lengths):
        cuts.update(start + length / v for start in curves[i].starts)
        cuts.update(start + length / w for start in curves[i + 1].starts)
    cycle = Q(design["signals"]["cycle_seconds"])
    green = Q(design["signals"]["permitted_local_interval_seconds"][1])
    for node in design["nodes"][:2]:
        offset = Q(node["offset_seconds"])
        for n in range(-1, int(horizon / cycle) + 2):
            cuts.update((offset + n * cycle, offset + n * cycle + green))
    if arm_id != "NO_EVENT":
        arm = next(row for row in design["arms"] if row["arm_id"] == arm_id)
        cuts.update(Q(stage[k]) for stage in arm["capacity_stages"] for k in ("start_s", "end_s"))
    return sorted(cut for cut in cuts if 0 <= cut <= horizon)


def margin_state(curves, time, lengths, v, w, jam, capacity):
    queues, rooms, sending, receiving, entry_history, exit_history = [], [], [], [], [], []
    for i, length in enumerate(lengths):
        tf, tb = length / v, length / w
        delayed_f, delayed_g = curves[i].value(time - tf), curves[i + 1].value(time - tb)
        f_rate, g_rate = curves[i].rate(time - tf), curves[i + 1].rate(time - tb)
        queue = delayed_f - curves[i + 1].value(time)
        room = delayed_g + jam * length - curves[i].value(time)
        need("nonnegative exact delayed margin", queue >= 0 and room >= 0)
        queues.append(queue); rooms.append(room)
        sending.append(Q(0) if time < tf else capacity if queue > 0 else min(capacity, f_rate))
        receiving.append(capacity if time < tb or room > 0 else min(capacity, g_rate))
        entry_history.append(f_rate); exit_history.append(g_rate)
    return queues, rooms, sending, receiving, entry_history, exit_history


def merged_losses(pieces):
    merged = []
    for start, end, gap in pieces:
        need("strict positive-duration loss", end > start and gap > 0)
        if merged and merged[-1][1] == start:
            merged[-1][1] = end
            merged[-1][2] += (end - start) * gap
        else:
            merged.append([start, end, (end - start) * gap])
    return merged


def window_exact(pieces, start, end):
    duration, opportunity = Q(0), Q(0)
    for a, b, gap in pieces:
        width = max(Q(0), min(b, end) - max(a, start))
        duration += width; opportunity += width * gap
    return {"duration_s": float(duration), "unserved_sending_opportunity_veh": float(opportunity)}


def loss_summary(pieces, windows):
    merged = merged_losses(pieces)
    return {"first_positive_loss_interval_s": [str(value) for value in merged[0][:2]] if merged else None,
            "positive_loss_interval_count": len(merged),
            "total_positive_loss_duration_s": float(sum((b - a for a, b, _ in merged), Q(0))),
            "total_unserved_sending_opportunity_veh": float(sum((loss for _, _, loss in merged), Q(0))),
            "window_metrics": [window_exact(pieces, Q(a), Q(b)) for a, b in windows],
            "opportunity_integral_is_unique_vehicle_count": False}


def verify_reference_arm(record, design, arm_id, budget_check=lambda: None):
    v, w, jam, capacity, demand, lengths = physics(design)
    horizon = Q(design["horizon_seconds"])
    need("completed continuous reference", record["status"] == "SERIAL_BOUNDARIES_CLOSED"
         and Q(record["completed_until_s"]) == horizon and len(record["boundaries"]) == 5)
    curves = [AffineCurve(rows, horizon) for rows in record["boundaries"]]
    cuts = necessary_cuts(curves, design, arm_id)
    losses, previous, checked = {"J1": [], "J2": []}, Q(0), 0
    minimum_queue, minimum_room = None, None
    for row in record["intervals"]:
        budget_check()
        a, b = Q(row["start_s"]), Q(row["end_s"])
        need("joint intervals cover horizon without gaps", a == previous and a < b <= horizon)
        index = bisect_right(cuts, a)
        need("no omitted current delayed or capacity switch", index == len(cuts) or cuts[index] >= b)
        midpoint = (a + b) / 2
        queue, room, sending, receiving, history_f, history_g = margin_state(curves, midpoint, lengths, v, w, jam, capacity)
        caps = node_capacities(midpoint, design, arm_id)
        s, r = [demand, *sending], [*receiving, caps[-1]]
        nominal = [min(x, cap) for x, cap in zip(s, caps)]
        flux = [min(x, y) for x, y in zip(nominal, r)]
        need("exact shared boundary rates satisfy independent node minimum", flux == [curve.rate(midpoint) for curve in curves])
        for key, values in (("node_capacity", caps), ("sending", s), ("receiving", r),
                            ("nominal_permitted_sending", nominal), ("actual_flow", flux)):
            need("recorded " + key + " equals independent interval state", list(map(Q, row[key])) == values)
        start_state = margin_state(curves, a, lengths, v, w, jam, capacity)
        end_state = margin_state(curves, b, lengths, v, w, jam, capacity)
        need("recorded starting queue and storage margins", list(map(Q, row["queue_gap"])) == start_state[0]
             and list(map(Q, row["storage_margin"])) == start_state[1])
        dq = [rate - flux[i + 1] for i, rate in enumerate(history_f)]
        dr = [rate - flux[i] for i, rate in enumerate(history_g)]
        need("independent affine margin derivatives", list(map(Q, row["queue_gap_derivative"])) == dq
             and list(map(Q, row["storage_margin_derivative"])) == dr)
        for i, length in enumerate(lengths):
            need("no missing margin event inside interval", start_state[0][i] + (b - a) * dq[i] == end_state[0][i]
                 and start_state[1][i] + (b - a) * dr[i] == end_state[1][i])
            for t in (a, b):
                inventory = curves[i].value(t) - curves[i + 1].value(t)
                need("finite exact inventory", 0 <= inventory <= jam * length)
        limited = [False] * 5
        for node in (1, 2):
            limited[node] = room[node] == 0 and caps[node] > 0 and nominal[node] > r[node]
            if limited[node]:
                losses[NODE_IDS[node]].append((a, b, nominal[node] - flux[node]))
        need("strict receiving loss excludes red equal and isolated contacts", row["green_receiving_limited"] == limited)
        margin_values = start_state[0] + end_state[0]
        room_values = start_state[1] + end_state[1]
        minimum_queue = min(margin_values + ([] if minimum_queue is None else [minimum_queue]))
        minimum_room = min(room_values + ([] if minimum_room is None else [minimum_room]))
        previous, checked = b, checked + 1
    need("full joint interval coverage", previous == horizon and checked > 0)
    if arm_id == "NO_EVENT":
        need("no-event reference has no strict receiving loss", not losses["J1"] and not losses["J2"])
    windows = design["readout"]["fixed_comparison_windows_s"]
    summary = {"all_exact_interval_checks_passed": True, "joint_interval_count": checked,
               "minimum_delayed_queue_margin_veh": str(minimum_queue), "minimum_delayed_storage_margin_veh": str(minimum_room),
               "nodes": {node: loss_summary(pieces, windows) for node, pieces in losses.items()}}
    return {"curves": curves, "losses": losses, "summary": summary}


def equal_before_event(first, second, event_time, budget_check=lambda: None):
    for a, b in zip(first, second):
        cuts = sorted({Q(0), event_time, *[t for t in a.starts if t < event_time], *[t for t in b.starts if t < event_time]})
        for time in cuts:
            budget_check()
            need("two references identical before supply loss", a.value(time) == b.value(time))


def reference_count(x, time, f, g, length, v, w, jam):
    tau, eta = time - x / v, time - (length - x) / w
    if tau < 0:
        return Q(0)
    entering = f.value(tau)
    return entering if eta < 0 else min(entering, g.value(eta) + jam * (length - x))


def maximum_abs(array):
    return float(np.max(np.abs(array)))


def independent_godunov_arrays(states, offsets, v, w, jam, capacity, demand, caps, dt, dx):
    """Recompute saved-step fluxes and updates, not a trajectory constructor."""
    old = states[:-1]
    sends = np.minimum(v * old, capacity)
    receives = np.minimum(w * (jam - old), capacity)
    node_s = np.column_stack([np.full(len(old), demand)] + [sends[:, i - 1] for i in offsets[1:]])
    node_r = np.column_stack([receives[:, i] for i in offsets[:-1]] + [np.full(len(old), capacity)])
    nominal = np.minimum(node_s, caps)
    shared = np.minimum(nominal, node_r)
    flux = np.empty((len(old), old.shape[1] + 1))
    flux[:, 1:-1] = np.minimum(sends[:, :-1], receives[:, 1:])
    flux[:, offsets] = shared
    updated = old + dt / dx * (flux[:, :-1] - flux[:, 1:])
    return node_s, node_r, nominal, shared, updated, flux


def grid_capacities(time, design, arm_id):
    _v, _w, _jam, c, d, _lengths = physics(design)
    c, d = float(c), float(d)
    a = time[:-1]
    caps = np.empty((len(a), 5)); caps[:, 0], caps[:, -1] = d, c
    cycle = float(Q(design["signals"]["cycle_seconds"]))
    green = float(Q(design["signals"]["permitted_local_interval_seconds"][1]))
    for node in (1, 2):
        offset = float(Q(design["nodes"][node - 1]["offset_seconds"]))
        caps[:, node] = c * ((a - offset) % cycle < green)
    caps[:, 3] = c
    if arm_id != "NO_EVENT":
        stages = next(row for row in design["arms"] if row["arm_id"] == arm_id)["capacity_stages"]
        for stage in stages:
            lower, upper = float(Q(stage["start_s"])), float(Q(stage["end_s"]))
            mask = (a >= lower) & (a < upper)
            need("fixed step does not straddle point-capacity switch", bool(np.all(time[1:][mask] <= upper)))
            caps[mask, 3] = c * float(Q(stage["capacity_fraction"]))
    return caps


def ctm_window(gaps, mask, starts, ends, lower, upper):
    widths = np.maximum(0., np.minimum(ends, float(Q(upper))) - np.maximum(starts, float(Q(lower))))
    return {"duration_s": float(np.sum(widths[mask])),
            "unserved_sending_opportunity_veh": float(np.sum(widths[mask] * gaps[mask]))}


def analyze_ctm(data, grid, design, arm_id, reference, common_reference, budget_check=lambda: None):
    vq, wq, jamq, cq, dq, lengths = physics(design)
    v, w, jam, c, d = map(float, (vq, wq, jamq, cq, dq))
    dxq, dtq = Q(grid["dx_m"]), Q(grid["dt_s"])
    dx, dt = float(dxq), float(dtq)
    horizon, tolerance = Q(design["horizon_seconds"]), float(Q(design["numerics"]["physical_tolerance"]))
    need("fixed CFL grid", vq * dtq / dxq == Q(5, 9) and wq * dtq / dxq == Q(1, 6))
    counts = [int(length / dxq) for length in lengths]
    need("grid cells tile physical and internal boundaries", all(count * dxq == length for count, length in zip(counts, lengths)))
    offsets = np.asarray([0, *np.cumsum(counts)], dtype=int)
    time = data["time_s"]
    steps = int(horizon / dtq)
    snapshots = data["snapshot_time_s"]
    states = data["step_density_veh_per_m"]
    need("full coordinates and every saved state", np.array_equal(time, np.arange(steps + 1) * dt)
         and np.array_equal(data["step_time_start_s"], time[:-1]) and np.array_equal(data["step_time_end_s"], time[1:])
         and np.array_equal(data["segment_cell_offsets"], offsets)
         and states.shape == (steps + 1, int(offsets[-1])) and np.array_equal(snapshots, np.arange(0, float(horizon) + 1, 10))
         and np.array_equal(data["segment_lengths_m"], list(map(float, lengths))))
    need("finite saved arrays", all(np.all(np.isfinite(array)) for array in data.values()))
    need("empty initial state and cumulative boundaries", np.all(states[0] == 0.) and np.all(data["node_cumulative_veh"][0] == 0.)
         and data["unadmitted_veh"][0] == 0.)
    need("all-step density invariant domain", np.min(states) >= -tolerance and np.max(states) <= jam + tolerance)
    budget_check()
    caps = grid_capacities(time, design, arm_id)
    s, r, nominal, flux, updated, all_flux = independent_godunov_arrays(states, offsets, v, w, jam, c, d, caps, dt, dx)
    errors = {}

    def close(name, difference):
        error = maximum_abs(difference)
        errors[name] = error
        need(name, np.isfinite(error) and error <= tolerance)

    for key, expected in (("node_sending_veh_per_s", s), ("node_receiving_veh_per_s", r),
                          ("node_nominal_service_veh_per_s", caps), ("node_nominal_permitted_sending_veh_per_s", nominal),
                          ("node_flux_veh_per_s", flux), ("node_receiving_reduction_veh_per_s", nominal - flux)):
        close("independent_" + key, data[key] - expected)
    close("every_cell_conservative_update", states[1:] - updated)
    need("all internal and shared fluxes within capacity", np.min(all_flux) >= -tolerance and np.max(all_flux) <= c + tolerance)
    need("both signal clearances prohibit flow", bool(np.all(np.abs(flux[:, 1:3][caps[:, 1:3] == 0.]) <= tolerance)))
    cumulative = data["node_cumulative_veh"]
    close("actual_shared_cumulative_increments", np.diff(cumulative, axis=0) - dt * flux)
    inventories = np.column_stack([dx * np.sum(states[:, a:b], axis=1) for a, b in zip(offsets, offsets[1:])])
    close("all_step_segment_inventory", data["segment_inventory_veh"] - inventories)
    close("all_step_segment_ledger", inventories - cumulative[:, :-1] + cumulative[:, 1:])
    close("three_physical_road_inventory", data["road_inventory_veh"] - np.column_stack((inventories[:, 0], inventories[:, 1], inventories[:, 2] + inventories[:, 3])))
    close("attempted_demand_ledger", cumulative[:, 0] + data["unadmitted_veh"] - d * time)
    close("unadmitted_step_increments", np.diff(data["unadmitted_veh"]) - dt * (d - flux[:, 0]))
    need("finite segment storage and nonnegative unadmitted", np.min(inventories) >= -tolerance
         and np.all(inventories <= np.asarray(list(map(float, lengths))) * jam + tolerance) and np.min(data["unadmitted_veh"]) >= -tolerance)
    snapshot_indices = np.rint(snapshots / dt).astype(int)
    close("snapshot_matches_saved_step", data["density_veh_per_m"] - states[snapshot_indices])
    close("final_density_matches_last_step", data["final_density_veh_per_m"] - states[-1])
    centres = np.concatenate([(np.arange(n) + .5) * dx for n in counts])
    need("recorded local cell centres", np.array_equal(data["cell_center_m"], centres))
    projected = []
    curves = reference["curves"]
    for index, t_float in enumerate(snapshots):
        budget_check()
        t, total = Q(float(t_float)), 0.
        for i, length in enumerate(lengths):
            values = [reference_count(cell * dxq, t, curves[i], curves[i + 1], length, vq, wq, jamq)
                      for cell in range(counts[i] + 1)]
            means = np.asarray([float((a - b) / dxq) for a, b in zip(values, values[1:])])
            actual = data["density_veh_per_m"][index, offsets[i]:offsets[i + 1]]
            total += float(np.sum(np.abs(actual - means)) * dx)
        projected.append(total)
    public_indices = np.rint(np.arange(0, float(horizon) + 1) / dt).astype(int)
    cumulative_error = np.abs(cumulative[public_indices] - common_reference)
    windows = design["readout"]["fixed_comparison_windows_s"]
    node_metrics = {}
    for node in (1, 2):
        gap = nominal[:, node] - flux[:, node]
        limited = (caps[:, node] > 0.) & (gap > tolerance)
        indices = np.flatnonzero(limited)
        metrics = [ctm_window(gap, limited, time[:-1], time[1:], a, b) for a, b in windows]
        ref_metrics = reference["summary"]["nodes"][NODE_IDS[node]]["window_metrics"]
        for metric, exact in zip(metrics, ref_metrics):
            metric["duration_difference_from_reference_s"] = metric["duration_s"] - exact["duration_s"]
            metric["opportunity_difference_from_reference_veh"] = metric["unserved_sending_opportunity_veh"] - exact["unserved_sending_opportunity_veh"]
        node_metrics[NODE_IDS[node]] = {"earliest_micro_gap_diagnostic_s": float(time[indices[0]]) if len(indices) else None,
            "total_micro_gap_duration_s": float(np.sum(limited) * dt),
            "total_unserved_sending_opportunity_veh": float(np.sum(gap[limited]) * dt), "window_metrics": metrics,
            "micro_gap_is_finite_front_arrival": False}
    cumulative_windows = []
    for a, b in windows:
        selector = (np.arange(len(common_reference)) >= float(Q(a))) & (np.arange(len(common_reference)) <= float(Q(b)))
        cumulative_windows.append(np.max(cumulative_error[selector], axis=0).tolist())
    return {"grid_id": grid["grid_id"], "dx_m": dx, "dt_s": dt, "every_requested_physical_check_passed": True,
        "maximum_independent_physical_residuals": errors, "minimum_density_veh_per_m": float(np.min(states)),
        "maximum_density_veh_per_m": float(np.max(states)), "maximum_projected_density_l1_error_veh": max(projected),
        "maximum_common_1s_node_cumulative_error_veh": np.max(cumulative_error, axis=0).tolist(),
        "window_maximum_1s_node_cumulative_error_veh": cumulative_windows, "nodes": node_metrics,
        "final_source_admitted_veh": float(cumulative[-1, 0]), "final_sink_discharged_veh": float(cumulative[-1, -1]),
        "final_inventory_veh": float(np.sum(inventories[-1])), "final_unadmitted_veh": float(data["unadmitted_veh"][-1]),
        "finite_front_cross_node_target_status": "PARTIAL_NOT_CERTIFIED_FROM_MICRO_GAP"}


def display_reference(curves, horizon, demand):
    times = list(range(0, int(horizon) + 1, 90))
    admitted = [curves[0].value(Q(time)) for time in times]
    discharged = [curves[-1].value(Q(time)) for time in times]
    return {"time_s": times, "source_admitted_veh": list(map(float, admitted)),
            "sink_discharged_veh": list(map(float, discharged)),
            "total_inventory_veh": [float(a - b) for a, b in zip(admitted, discharged)],
            "unadmitted_veh": [float(demand * time - a) for time, a in zip(times, admitted)],
            "display_sampling_defines_first_arrival": False}


def write_new(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("run-dir", "config", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--allocation-id", required=True)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("actual two-signal evidence readout requires a server")
    import resource
    import signal
    started = monotonic()
    args.output_dir.mkdir(parents=True, exist_ok=False)
    arms, references, error, analyzed_cells = {}, {}, None, 0

    def budget_check(_signum=None, _frame=None):
        if monotonic() - started > 60 or resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 512 * 1024:
            raise RuntimeError("independent serial readout exceeded 60 s or 512 MiB")

    signal.signal(signal.SIGALRM, budget_check)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        need("same requested parent allocation", os.environ.get("T1_REFERENCE_ALLOCATION_ID") == args.allocation_id)
        design = json.loads(args.config.read_text(encoding="utf-8"))
        summary = json.loads((args.run_dir / "simulation-summary.json").read_text(encoding="utf-8"))
        records = json.loads((args.run_dir / "reference-boundaries.json").read_text(encoding="utf-8"))
        need("registered exact and CTM evidence binding", records["scope"] == summary["scope"] == design["scope"]
             and records["source_commit"] == summary["source_commit"] == args.source_commit and records["node_ids"] == list(NODE_IDS)
             and records["computational_link_ids"] == [row["link_id"] for row in design["computational_links"]]
             and list(records["arms"]) == list(ARM_IDS) and list(summary["arms"]) == list(ARM_IDS))
        horizon, demand = Q(design["horizon_seconds"]), Q(design["source"]["demand_veh_per_s"])
        for arm_id in ARM_IDS:
            references[arm_id] = verify_reference_arm(records["arms"][arm_id], design, arm_id, budget_check)
            arms[arm_id] = {"reference": references[arm_id]["summary"], "ctm_grids": [],
                            "display_reference": display_reference(references[arm_id]["curves"], horizon, demand)}
        event_start = Q(design["arms"][1]["capacity_stages"][1]["start_s"])
        equal_before_event(references[ARM_IDS[0]]["curves"], references[ARM_IDS[1]]["curves"], event_start, budget_check)
        for node in ("J1", "J2"):
            first = arms[ARM_IDS[1]]["reference"]["nodes"][node]["first_positive_loss_interval_s"]
            need("independent full-interval support for manual " + node,
                 first is not None and list(map(Q, first)) == list(map(Q, design["hand_predictions"]["conditional_first_strict_loss_interval_s"][node])))
        before_event = {}
        for arm_id in ARM_IDS:
            common = np.asarray([[float(curve.value(Q(t))) for curve in references[arm_id]["curves"]]
                                 for t in range(int(horizon) + 1)])
            grid_rows = summary["arms"][arm_id]["grid_results"]
            need("all three actual grids complete", len(grid_rows) == 3 and summary["arms"][arm_id]["complete"] is True)
            for saved, grid in zip(grid_rows, design["grids"]):
                budget_check()
                need("registered grid is complete", saved["grid_id"] == grid["grid_id"] and saved["complete"] is True)
                with np.load(args.run_dir / saved["npz_filename"], allow_pickle=False) as archive:
                    data = {key: archive[key] for key in archive.files}
                result = analyze_ctm(data, grid, design, arm_id, references[arm_id], common, budget_check)
                stop = int(event_start / Q(grid["dt_s"]))
                prefix = {"density": data["step_density_veh_per_m"][:stop + 1], "cumulative": data["node_cumulative_veh"][:stop + 1]}
                if arm_id == "NO_EVENT":
                    before_event[grid["grid_id"]] = {key: value.copy() for key, value in prefix.items()}
                else:
                    need("same-grid trajectories identical before supply loss", all(np.array_equal(value, before_event[grid["grid_id"]][key]) for key, value in prefix.items()))
                arms[arm_id]["ctm_grids"].append(result)
                analyzed_cells += 1
        budget_check()
    except (ValueError, KeyError, IndexError, TypeError, OSError, RuntimeError, MemoryError, StopIteration) as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    passed = error is None and analyzed_cells == 6
    result = {"scope": "INDEPENDENT_TWO_SIGNAL_EXACT_BOUNDARY_AND_ALL_STEP_GODUNOV_READOUT",
        "source_commit": args.source_commit, "input_run_dir": str(args.run_dir),
        "all_requested_cells_analyzed": passed, "all_independent_physical_checks_passed": passed,
        "reference_strict_green_receiving_contacts_independently_verified": passed,
        "actual_readout_wall_seconds": monotonic() - started, "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        "scientific_status": "NODE_BOUNDARIES_AND_ALL_STEP_PHYSICS_VERIFIED_FINITE_FRONT_PARTIAL" if passed else "PARTIAL_INDEPENDENT_READOUT_UNRESOLVED",
        "arms": arms, "error": error, "finite_front_cross_node_target_status": "PARTIAL",
        "full_t1_or_gp2_validated": False, "pinn_benefit_or_real_world_validation": False,
        "environment": {"hostname": platform.node(), "machine": platform.machine(), "kernel_release": platform.release(),
            "python_executable": sys.executable, "python": sys.version, "numpy": np.__version__, "numpy_module_file": np.__file__,
            "cpu_affinity": sorted(os.sched_getaffinity(0)), "pid": os.getpid(), "ppid": os.getppid(),
            "analysis_allocation_id": args.allocation_id, "thread_environment": {key: os.environ.get(key) for key in THREAD_KEYS}}}
    full = dict(result)
    full["exact_positive_loss_pieces"] = {arm: {node: [[str(a), str(b), str(gap)] for a, b, gap in pieces]
                                              for node, pieces in reference["losses"].items()}
                                           for arm, reference in references.items()}
    write_new(args.output_dir / "independent-readout.json", full)
    write_new(args.output_dir / "independent-summary.json", result)
    print(json.dumps({key: result[key] for key in ("scientific_status", "error", "actual_readout_wall_seconds")}))
    return 0 if passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
