"""Fixed synthetic competing movements assembled for the existing serial LTM.

This module prepares prescribed profiles and reads exact cumulative curves.
It does not solve traffic or introduce a new junction-flow model.
"""
from __future__ import annotations

from fractions import Fraction as Q

from .closure_duration_predictors import Curve
from .continuous_signal_link import TriangularLink
from .demand_cohort_ledger import cohort_ledger
from .serial_signal_reference import RateProfile, RateSegment, SerialDesign, constant_profile

ACTIONS = ("KEEP", "TO_SIDE", "TO_MAIN")
LOADS = ("LOW", "HIGH")
CLEARANCES = ("1500", "2100")


def validate_design(config):
    """Reject changes to the declared finite comparison before any traffic step."""
    fd, signals, intervention = config["fundamental_diagram"], config["signals"], config["intervention"]
    v, w, jam, capacity = (Q(fd[key]) for key in ("v_mps", "w_mps", "jam_vehpm", "capacity_vehps"))
    if ((v, w, jam, capacity) != (Q(125, 9), Q(25, 6), Q(3, 20), Q(25, 52))
            or capacity != v * w * jam / (v + w)
            or list(map(Q, config["main_lengths_m"])) != [250, 250, 125, 125]
            or list(map(Q, config["side_lengths_m"])) != [250, 250]
            or Q(config["horizon_s"]) != 5400 or config["initial_density"] != "empty"
            or config["source_boundary"] != "unaccepted_attempts_not_readmitted"):
        raise ValueError("fixed geometry, fundamental diagram or source semantics differs")
    expected_actions = [("KEEP", Q(25), Q(25)), ("TO_SIDE", Q(17), Q(33)), ("TO_MAIN", Q(33), Q(17))]
    if ([(row["id"], Q(row["main_green_s"]), Q(row["side_green_s"])) for row in intervention["actions"]] != expected_actions
            or [(row["id"], Q(row["v_over_baseline_capacity"])) for row in config["demand"]["side_cases"]]
            != [("LOW", Q(1, 2)), ("HIGH", Q(19, 20))]
            or Q(config["demand"]["main_v_over_baseline_capacity"]) != Q(17, 20)
            or tuple(config["incident"]["clearance_times_s"]) != CLEARANCES
            or Q(config["incident"]["start_s"]) != 1200 or config["incident"]["node_index"] != 3
            or Q(config["incident"]["closed_fraction"]) != 0 or Q(config["incident"]["recovered_fraction"]) != 1):
        raise ValueError("fixed load, clearance or action matrix differs")
    cycle, yellow, red, startup = (Q(signals[key]) for key in
        ("cycle_s", "yellow_s", "all_red_s", "startup_no_entry_s"))
    if ((cycle, yellow, red, startup) != (Q(60), Q(7, 2), Q(3, 2), Q(2))
            or {key: Q(value) for key, value in signals["offsets_s"].items()} != {"J1": Q(0), "J2": Q(18)}
            or Q(signals["baseline_main_green_s"]) != 25 or Q(signals["baseline_side_green_s"]) != 25
            or Q(signals["minimum_displayed_green_s"]) != 15 or Q(signals["maximum_displayed_green_s"]) != 35
            or intervention["junction"] != "J2" or intervention["J1"] != "unchanged"
            or Q(intervention["start_s"]) != 1518 or Q(intervention["end_s"]) != 1578
            or Q(config["information"]["issue_s"]) != 1470):
        raise ValueError("fixed signal plan, issue or intervention cycle differs")
    for _, main, side in expected_actions:
        if main + side + 2 * (yellow + red) != cycle or min(main, side) < 15 or max(main, side) > 35:
            raise ValueError("displayed greens and both clearance intervals must fit one cycle")
    geometry = signals["clearance_geometry"]
    if (Q(geometry["grade"]) != 0
            or yellow < Q(geometry["reaction_s"]) + v / (2 * Q(geometry["deceleration_mps2"]))
            or red < (Q(geometry["width_m"]) + Q(geometry["vehicle_length_m"])) / v):
        raise ValueError("synthetic yellow or all-red is shorter than the declared geometry formula")
    expected_budget = {"new_continuous_solutions": 14, "new_ctm_solutions": 0,
        "main_components": 6, "J2_side_components": 6, "J1_side_components": 2,
        "maximum_constructor_seconds_total": 240, "maximum_independent_seconds_total": 180,
        "maximum_seconds_per_component": 60, "maximum_segments_and_root_events_per_component": 20000,
        "maximum_peak_rss_mib": 512, "threads": 1,
        "maximum_local_small_records_bytes": 131072, "automatic_retry_or_extension": False}
    if config["budget"] != expected_budget:
        raise ValueError("fixed fourteen-component budget differs")


def signal_profile(config, junction, direction, action):
    """Compile one movement from the common displayed-phase schedule."""
    if junction not in ("J1", "J2") or direction not in ("MAIN", "SIDE") or action not in ACTIONS:
        raise ValueError("unknown fixed junction, movement or action")
    signals = config["signals"]
    horizon, capacity = Q(config["horizon_s"]), Q(config["fundamental_diagram"]["capacity_vehps"])
    cycle, offset = Q(signals["cycle_s"]), Q(signals["offsets_s"][junction])
    yellow, red, startup = (Q(signals[key]) for key in ("yellow_s", "all_red_s", "startup_no_entry_s"))
    choices = {row["id"]: (Q(row["main_green_s"]), Q(row["side_green_s"]))
               for row in config["intervention"]["actions"]}
    intervention_start = Q(config["intervention"]["start_s"])
    cuts, services = {Q(0), horizon}, []
    for n in range(int((-offset) // cycle) - 1, int((horizon - offset) // cycle) + 1):
        beginning = offset + n * cycle
        chosen = action if junction == "J2" and beginning == intervention_start else "KEEP"
        main, side = choices[chosen]
        side_start = beginning + main + yellow + red
        phases = (beginning, beginning + startup, beginning + main, beginning + main + yellow,
                  side_start, side_start + startup, side_start + side,
                  side_start + side + yellow, beginning + cycle)
        cuts.update(t for t in phases if 0 < t < horizon)
        services.append((beginning + startup, beginning + main) if direction == "MAIN"
                        else (side_start + startup, side_start + side))
    ordered = sorted(cuts)
    return RateProfile(tuple(RateSegment(a, b, capacity if any(lo <= a < hi for lo, hi in services) else Q(0))
                             for a, b in zip(ordered, ordered[1:])))


def component_specs(config):
    """Exactly 14 distinct physical inputs; reused IDs are not extra solutions."""
    validate_design(config)
    main = [{"component_id": f"M_{clearance}_{action}", "group": "MAIN", "clearance_s": clearance,
             "load": None, "action": action} for clearance in CLEARANCES for action in ACTIONS]
    side2 = [{"component_id": f"S2_{load}_{action}", "group": "SIDE_J2", "clearance_s": None,
              "load": load, "action": action} for load in LOADS for action in ACTIONS]
    side1 = [{"component_id": f"S1_{load}", "group": "SIDE_J1", "clearance_s": None,
              "load": load, "action": "KEEP"} for load in LOADS]
    return main + side2 + side1


def network_cases(config):
    validate_design(config)
    return [{"load": load, "clearance_s": clearance, "action": action,
             "component_ids": {"MAIN": f"M_{clearance}_{action}", "SIDE_J1": f"S1_{load}",
                               "SIDE_J2": f"S2_{load}_{action}"}}
            for load in LOADS for clearance in CLEARANCES for action in ACTIONS]


def component_design(config, spec):
    """Prepare a serial design only; callers execute the unchanged solver remotely."""
    fd, signals = config["fundamental_diagram"], config["signals"]
    v, w, jam, capacity = (Q(fd[key]) for key in ("v_mps", "w_mps", "jam_vehpm", "capacity_vehps"))
    horizon = Q(config["horizon_s"])
    effective_fraction = (Q(signals["baseline_main_green_s"]) - Q(signals["startup_no_entry_s"])) / Q(signals["cycle_s"])
    if spec["group"] == "MAIN":
        demand = capacity * effective_fraction * Q(config["demand"]["main_v_over_baseline_capacity"])
        links = tuple(TriangularLink(Q(length), v, w, jam) for length in config["main_lengths_m"])
        onset, clearance = Q(config["incident"]["start_s"]), Q(spec["clearance_s"])
        point = RateProfile((RateSegment(Q(0), onset, capacity), RateSegment(onset, clearance, Q(0)),
                             RateSegment(clearance, horizon, capacity)))
        profiles = (constant_profile(horizon, demand), signal_profile(config, "J1", "MAIN", "KEEP"),
                    signal_profile(config, "J2", "MAIN", spec["action"]), point, constant_profile(horizon, capacity))
        signal_nodes = (1, 2)
    else:
        load = next(row for row in config["demand"]["side_cases"] if row["id"] == spec["load"])
        demand = capacity * effective_fraction * Q(load["v_over_baseline_capacity"])
        links = tuple(TriangularLink(Q(length), v, w, jam) for length in config["side_lengths_m"])
        junction = "J1" if spec["group"] == "SIDE_J1" else "J2"
        profiles = (constant_profile(horizon, demand), signal_profile(config, junction, "SIDE", spec["action"]),
                    constant_profile(horizon, capacity))
        signal_nodes = (1,)
    return SerialDesign(links, profiles, horizon, signal_nodes)


def component_statistics(solution, spec):
    """Read full attempted-demand accounting and finite-storage signal diagnostics."""
    horizon, demand = solution.design.horizon, solution.design.node_caps[0].rate_at(Q(0))
    curves = [Curve([(piece.start, piece.end, piece.initial_count, piece.rate) for piece in curve.segments])
              for curve in solution.boundaries]
    attempts = Curve([(Q(0), horizon, Q(0), demand)])
    ledger = cohort_ledger(attempts, curves[0], curves[-1], sum((link.free_time for link in solution.design.links), Q(0)))
    maxima = []
    for entering, exiting in zip(curves[:-1], curves[1:]):
        cuts = sorted({Q(0), horizon, *entering.starts, *exiting.starts})
        maxima.append(max(entering.value(time) - exiting.value(time) for time in cuts))
    nodes = {1: "J1", 2: "J2"} if spec["group"] == "MAIN" else {1: spec["group"].removeprefix("SIDE_")}
    limited = {name: [] for name in nodes.values()}
    for interval in solution.intervals:
        for node, name in nodes.items():
            if interval.green_receiving_limited[node]:
                rows = limited[name]
                if rows and rows[-1][1] == interval.start:
                    rows[-1][1] = interval.end
                else:
                    rows.append([interval.start, interval.end])
    return {"ledger": {key: str(value) for key, value in ledger.items()},
            "max_inventory_veh": list(map(str, maxima)),
            "receiving_limited_intervals": {name: [[str(a), str(b)] for a, b in rows] for name, rows in limited.items()}}
