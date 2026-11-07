"""Prescribed independent-event inputs and past-only packets; no traffic solver.

The observation noise, physical-closure monitor, and execution set are explicit
synthetic assumptions. This module does not authenticate field measurements or
turn MAIN_PROTECTED into a side-benefit conclusion.
"""
from __future__ import annotations

from dataclasses import replace
from fractions import Fraction as Q
import json
from pathlib import Path

import numpy as np

from ..observations.historical_closure_rule import (
    ActionExecution, ClosureRecord, CountRecord, ExecutedService, Interval,
    RuleInput, evaluate_historical_closure,
)
from .competing_service import component_design, validate_design
from .serial_signal_reference import RateProfile, RateSegment
from .supply_probability import draw_supply


def load_contract(path: Path):
    config = json.loads(path.read_text(encoding="utf-8"))
    root = Path(__file__).resolve().parents[3]
    physical = json.loads((root / config["physical_design_path"]).read_text(encoding="utf-8"))
    population = json.loads((root / config["supply_population_path"]).read_text(encoding="utf-8"))
    validate_design(physical)
    sampling, info, execution, budget = (config[key] for key in
        ("sampling", "information", "execution", "budget"))
    expected_budget = {
        "maximum_new_continuous_solutions": 802, "maximum_new_ctm_solutions": 0,
        "maximum_seconds_per_new_solution": 15,
        "maximum_segments_and_root_events_per_solution": 20000,
        "maximum_constructor_seconds_per_event": 90,
        "maximum_side_constructor_seconds_total": 60,
        "maximum_peak_rss_mib_per_worker": 512, "threads_per_worker": 1,
    }
    p = population["population"]
    if (sampling["event_count"] != 400 or sampling["event_seed"] != 627101
            or sampling["observation_seed"] != 627201
            or sampling["event_id_prefix"] != "CLOSURE_Q3"
            or sampling["role"] != "NEW_INDEPENDENT_CONDITIONAL_ACTION_EVALUATION"
            or [Q(info[key]) for key in ("decision_s", "anchor_s", "historical_service_until_s",
                "upstream_free_time_s", "target_backward_time_s", "target_storage_veh")]
                != [Q(1517), Q(1460), Q(1483), Q(18), Q(30), Q(75, 4)]
            or list(map(Q, execution["actual_main_cutoff_s"])) != [1535, 1536]
            or Q(execution["evaluated_cutoff_s"]) != 1536
            or Q(p["onset_s"]) != 1200 or Q(p["initial_zero_probability"]) != Q(1, 4)
            or list(map(Q, p["first_recovery_delay_s"])) != [180, 1200]
            or list(map(Q, p["second_recovery_delay_s"])) != [120, 900]
            or p["nonzero_initial_capacity"] != "UNIFORM_0_1"
            or p["intermediate_capacity"] != "A0_PLUS_1_MINUS_A0_TIMES_UNIFORM_0_1"
            or any(budget.get(key) != value for key, value in expected_budget.items())
            or budget["scientific_retry_or_budget_extension"]):
        raise ValueError("independent historical-closure population, timing or budget changed")
    if (list(map(Q, info["clock"]["joint_offset_bounds_s"])) != [Q(-1, 2), Q(1, 2)]
            or Q(info["clock"]["timestamp_quantum_s"]) != 1
            or Q(info["count_quantization"]["quantum_veh"]) != 1
            or Q(info["count_quantization"]["per_record_residual_bound_veh"]) != Q(1, 2)
            or list(map(Q, info["count_quantization"]["known_channel_origin_offsets_veh"])) != [0, 0, 0]
            or [(r["id"], r["boundary_index"], Q(r["reported_bucket_start_s"]))
                for r in info["count_acquisitions"]] != [("A", 1, Q(1440)), ("F", 2, Q(1458)), ("G", 3, Q(1450))]
            or Q(info["count_delivery_delay_s"]) != Q(3, 2)
            or Q(info["closure_monitor"]["confirmed_through_reported_bucket_start_s"]) != 1514
            or Q(info["closure_monitor"]["delivery_delay_s"]) != Q(3, 2)
            or list(map(Q, info["executed_service"]["effective_main_interval_s"])) != [1460, 1483]
            or Q(info["executed_service"]["delivery_delay_s"]) != Q(3, 2)
            or Q(info["executed_service"]["capacity_lower_vehps"]) != Q(25, 52)):
        raise ValueError("fixed joint synthetic observation model changed")
    return config, physical, population


def event_identity(config, event_index):
    if not isinstance(event_index, int) or not 0 <= event_index < config["sampling"]["event_count"]:
        raise ValueError("event index is outside the fixed mother-event population")
    sampling = config["sampling"]
    return {"event_id": f"{sampling['event_id_prefix']}_{event_index:04d}",
            "event_index": event_index, "role": sampling["role"],
            "observation_stream_id": f"OBS_{sampling['observation_seed']}_{event_index:04d}"}


def draw_event(config, event_index):
    """One independent supply draw and one distinct joint observation stream."""
    identity = event_identity(config, event_index)
    sampling = config["sampling"]
    supply = draw_supply(np.random.default_rng(np.random.SeedSequence(
        [sampling["event_seed"], event_index])))
    rng = np.random.default_rng(np.random.SeedSequence([sampling["observation_seed"], event_index]))
    u = [Q.from_float(float(rng.random())) for _ in range(6)]
    latents = dict(zip(("theta", "beta", "u_A", "u_F", "u_G", "u_closure"),
                       (u[0] - Q(1, 2), *u[1:])))
    return identity, supply, latents


def _modified_profile(profile, left, right, rate):
    cuts = sorted({Q(0), profile.end, left, right,
                   *(piece.start for piece in profile.segments)})
    return RateProfile(tuple(RateSegment(a, b, rate if left <= a < right else profile.rate_at(a))
                             for a, b in zip(cuts, cuts[1:])))


def main_design(physical, supply, action):
    if action not in ("KEEP", "CUTOFF1536"):
        raise ValueError("only the two fixed main components are permitted")
    base = component_design(physical, {"group": "MAIN", "clearance_s": "1500", "action": "KEEP"})
    onset, t1, t2 = (Q(supply[key]) for key in ("onset_s", "t1_s", "t2_s"))
    a0, a1 = Q(supply["a0"]), Q(supply["a1"])
    if not (0 < onset < t1 < t2 < base.horizon and 0 <= a0 <= a1 <= 1):
        raise ValueError("the full monotone two-step supply trajectory is invalid")
    capacity = Q(physical["fundamental_diagram"]["capacity_vehps"])
    cuts, levels = (Q(0), onset, t1, t2, base.horizon), (Q(1), a0, a1, Q(1))
    profiles = list(base.node_caps)
    profiles[3] = RateProfile(tuple(RateSegment(a, b, capacity * level)
        for a, b, level in zip(cuts, cuts[1:], levels)))
    if action == "CUTOFF1536":
        profiles[2] = _modified_profile(profiles[2], Q(1536), Q(1543), Q(0))
    return replace(base, node_caps=tuple(profiles))


def side_design(physical, load):
    if load not in ("LOW", "HIGH"):
        raise ValueError("only the two fixed side load factors are permitted")
    base = component_design(physical, {"group": "SIDE_J2", "load": load, "action": "KEEP"})
    profiles = list(base.node_caps)
    profiles[1] = _modified_profile(profiles[1], Q(1543), Q(1550),
                                   Q(physical["fundamental_diagram"]["capacity_vehps"]))
    return replace(base, node_caps=tuple(profiles))


def acquisition_times(config, latents):
    theta = latents["theta"]
    info = config["information"]
    times = {row["id"]: Q(row["reported_bucket_start_s"]) + latents["u_" + row["id"]] - theta
             for row in info["count_acquisitions"]}
    times["CLOSURE"] = Q(info["closure_monitor"]["confirmed_through_reported_bucket_start_s"]) + latents["u_closure"] - theta
    return times


def _bucket_bounds(bucket, clock):
    low, high = map(Q, clock["joint_offset_bounds_s"])
    return [str(Q(bucket) - high), str(Q(bucket) + Q(clock["timestamp_quantum_s"]) - low)]


def physically_closed_through(supply, through):
    """Use only the supply prefix through the past monitor acquisition."""
    onset, t1, t2 = (Q(supply[key]) for key in ("onset_s", "t1_s", "t2_s"))
    return (through >= onset and Q(supply["a0"]) == 0
            and (through < t1 or (Q(supply["a1"]) == 0 and through < t2)))


def generate_visible_packet(config, identity, latents, supply, boundaries):
    """Generate only delivered readings; keep noise and exact sampling times out."""
    info = config["information"]
    times, theta, beta = acquisition_times(config, latents), latents["theta"], latents["beta"]
    half = Q(info["count_quantization"]["per_record_residual_bound_veh"])
    baseline = info["count_quantization"]["baseline"]
    counts = []
    for row, offset in zip(info["count_acquisitions"],
                           info["count_quantization"]["known_channel_origin_offsets_veh"]):
        n = (boundaries[row["boundary_index"]].value(times[row["id"]]) + beta + Q(1, 2)) // 1
        counts.append({"id": row["id"], "boundary_index": row["boundary_index"], "n": n,
            "value_bounds": [str(n - half), str(n + half)],
            "physical_time_bounds": _bucket_bounds(row["reported_bucket_start_s"], info["clock"]),
            "available_at_s": str(times[row["id"]] + Q(info["count_delivery_delay_s"])),
            "baseline_id": baseline, "origin_offset_veh": offset})
    monitor = info["closure_monitor"]
    is_closed = physically_closed_through(supply, times["CLOSURE"])
    start_bucket = (Q(supply["onset_s"]) + theta) // 1 if is_closed else None
    closure = {"physical_closed": is_closed,
        "start_time_bounds": _bucket_bounds(start_bucket, info["clock"]) if is_closed else None,
        "end_time_bounds": _bucket_bounds(monitor["confirmed_through_reported_bucket_start_s"], info["clock"]),
        "available_at_s": str(times["CLOSURE"] + Q(monitor["delivery_delay_s"]))}
    service = info["executed_service"]
    begin, end = map(Q, service["effective_main_interval_s"])
    executed = {"start_time_bounds": _bucket_bounds((begin + theta) // 1, info["clock"]),
        "end_time_bounds": _bucket_bounds((end + theta) // 1, info["clock"]),
        "capacity_lower_vehps": service["capacity_lower_vehps"],
        "available_at_s": str(end + Q(service["delivery_delay_s"]))}
    return {**identity, "decision_s": info["decision_s"], "counts": counts,
            "closure": closure, "service": [executed]}


def select_packet(config, packet):
    """Visible packet and fixed context only; no supply/noise/trajectory argument."""
    identity = {key: packet[key] for key in ("event_id", "event_index", "role", "observation_stream_id")}
    info, execution = config["information"], config["execution"]
    interval = lambda values: Interval(*map(Q, values))
    counts = {row["id"]: CountRecord(interval(row["value_bounds"]),
        interval(row["physical_time_bounds"]), Q(row["available_at_s"]),
        row["baseline_id"], Q(row["origin_offset_veh"])) for row in packet["counts"]}
    if len(counts) != len(packet["counts"]) or set(counts) != {"A", "F", "G"}:
        raise ValueError("the three distinct visible cumulative records are required")
    closure = packet["closure"]
    closed = ClosureRecord(interval(closure["start_time_bounds"] or ["0", "0"]),
        interval(closure["end_time_bounds"]), Q(closure["available_at_s"]), closure["physical_closed"])
    service = tuple(ExecutedService(interval(row["start_time_bounds"]),
        interval(row["end_time_bounds"]), Q(row["capacity_lower_vehps"]),
        Q(row["available_at_s"])) for row in packet["service"])
    result = evaluate_historical_closure(RuleInput(
        Q(info["decision_s"]), Q(info["anchor_s"]), Q(info["historical_service_until_s"]),
        Q(info["upstream_free_time_s"]), Q(info["target_backward_time_s"]), Q(info["target_storage_veh"]),
        Q(25, 52), Q(25, 52), counts["A"], counts["F"], counts["G"], closed, service,
        ActionExecution(interval(execution["actual_main_cutoff_s"]),
                        Q(info["decision_s"]) + Q(execution["command_compute_send_receive_budget_s"]))))
    return {**identity, "rule_status": result.status, "reason": result.reason,
        "selected_action": ("CUTOFF1536" if result.status == "MAIN_PROTECTED"
                            else "KEEP" if result.status == "KEEP" else None),
        **{key: None if getattr(result, key) is None else str(getattr(result, key))
           for key in ("U", "M", "V", "z")}}
