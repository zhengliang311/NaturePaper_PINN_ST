#!/usr/bin/env python3
"""Independent new-component physics and complete-demand intervention accounts."""
from __future__ import annotations

import argparse
from bisect import bisect_right
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
from time import monotonic

from analyze_t1_two_signal_supply_loss_reference import AffineCurve, margin_state
from run_t1_two_signal_supply_loss_reference import environment, write_new

GROUPS = ("MAIN", "SIDE_J1", "SIDE_J2")
FIELDS = ("attempted_vehicles", "entered_vehicles", "completed_vehicles", "not_entered_vehicles",
          "unfinished_vehicles", "unentered_cohort_exposure_veh_s", "in_network_vehicle_time_veh_s",
          "total_cohort_vehicle_time_veh_s", "truncated_free_flow_exposure_veh_s",
          "finite_horizon_delay_lower_bound_veh_s", "delay_lower_bound_s_per_attempt")
HARM_FIELDS = (FIELDS[9], FIELDS[3], FIELDS[4])


def require(condition, message):
    if not condition:
        raise ValueError(message)


def physical(config):
    fd = config["fundamental_diagram"]
    return tuple(Q(fd[k]) for k in ("v_mps", "w_mps", "jam_vehpm", "capacity_vehps"))


def component_specs(config):
    v, _w, _jam, capacity = physical(config)
    sig, demand = config["signals"], config["demand"]
    baseline = capacity * (Q(sig["baseline_main_green_s"]) - Q(sig["startup_no_entry_s"])) / Q(sig["cycle_s"])
    main_demand = baseline * Q(demand["main_v_over_baseline_capacity"])
    actions = [r["id"] for r in config["intervention"]["actions"]]
    specs = {}
    for clearance in config["incident"]["clearance_times_s"]:
        for action in actions:
            specs[f"M_{clearance}_{action}"] = {"group": "MAIN", "clearance_s": clearance,
                "load": None, "action": action, "lengths": list(map(Q, config["main_lengths_m"])),
                "demand": main_demand, "signals": {1: "J1", 2: "J2"}}
    for load in demand["side_cases"]:
        for group, prefix, junction in (("SIDE_J1", "S1", "J1"), ("SIDE_J2", "S2", "J2")):
            for action in (["KEEP"] if junction == "J1" else actions):
                key = f"{prefix}_{load['id']}" + ("" if junction == "J1" else f"_{action}")
                specs[key] = {"group": group, "clearance_s": None, "load": load["id"], "action": action,
                    "lengths": list(map(Q, config["side_lengths_m"])),
                    "demand": baseline * Q(load["v_over_baseline_capacity"]), "signals": {1: junction}}
    for spec in specs.values():
        spec["free_time"] = sum(spec["lengths"], Q(0)) / v
    return specs


def displayed_greens(config, junction, action, cycle_start):
    signal, treatment = config["signals"], config["intervention"]
    if junction == treatment["junction"] and Q(treatment["start_s"]) <= cycle_start < Q(treatment["end_s"]):
        row = next(r for r in treatment["actions"] if r["id"] == action)
        return Q(row["main_green_s"]), Q(row["side_green_s"])
    return Q(signal["baseline_main_green_s"]), Q(signal["baseline_side_green_s"])


def signal_capacity(time, config, junction, action, side):
    signal = config["signals"]
    cycle, offset = Q(signal["cycle_s"]), Q(signal["offsets_s"][junction])
    start = offset + ((time-offset)//cycle)*cycle
    main, cross = displayed_greens(config, junction, action, start)
    local, startup = time-start, Q(signal["startup_no_entry_s"])
    side_start = main + Q(signal["yellow_s"]) + Q(signal["all_red_s"])
    active = side_start+startup <= local < side_start+cross if side else startup <= local < main
    return physical(config)[3] if active else Q(0)


def capacities(time, spec, config):
    capacity = physical(config)[3]
    result = [spec["demand"], *([capacity] * len(spec["lengths"]))]
    for node, junction in spec["signals"].items():
        result[node] = signal_capacity(time, config, junction, spec["action"], spec["group"] != "MAIN")
    if spec["group"] == "MAIN":
        incident = config["incident"]
        fraction = incident["closed_fraction"] if Q(incident["start_s"]) <= time < Q(spec["clearance_s"]) else incident["recovered_fraction"]
        result[incident["node_index"]] = capacity * Q(fraction)
    return result


def capacity_cuts(spec, config):
    horizon, signal = Q(config["horizon_s"]), config["signals"]
    cycle, startup = Q(signal["cycle_s"]), Q(signal["startup_no_entry_s"])
    transition = Q(signal["yellow_s"]) + Q(signal["all_red_s"])
    points = {Q(0), horizon}
    for junction in spec["signals"].values():
        offset = Q(signal["offsets_s"][junction])
        for n in range(-1, int(horizon/cycle)+2):
            start = offset+n*cycle
            main, side = displayed_greens(config, junction, spec["action"], start)
            points.update((start+startup, start+main, start+main+transition+startup,
                           start+main+transition+side))
    if spec["group"] == "MAIN":
        points.update((Q(config["incident"]["start_s"]), Q(spec["clearance_s"])))
    points = sorted(t for t in points if 0 <= t <= horizon)
    rates = [capacities((a+b)/2, spec, config) for a, b in zip(points, points[1:])]
    return [points[0], *[points[i] for i in range(1, len(points)-1) if rates[i-1] != rates[i]], points[-1]]


def validate_design(config):
    v, w, jam, capacity = physical(config)
    sig, treatment = config["signals"], config["intervention"]
    require(v > 0 and w > 0 and jam > 0 and capacity == v*w*jam/(v+w), "invalid triangular fundamental diagram")
    require(config["initial_density"] == "empty" and config["source_boundary"] == "unaccepted_attempts_not_readmitted",
            "empty initial state and discarded unaccepted attempts required")
    cycle, offset = Q(sig["cycle_s"]), Q(sig["offsets_s"][treatment["junction"]])
    require((Q(treatment["start_s"])-offset) % cycle == 0 and Q(treatment["end_s"])-Q(treatment["start_s"]) == cycle
            and Q(config["information"]["issue_s"]) < Q(treatment["start_s"]), "one future complete cycle required")
    geometry = sig["clearance_geometry"]
    require(Q(geometry["grade"]) == 0 and Q(sig["yellow_s"]) >= Q(geometry["reaction_s"])+v/(2*Q(geometry["deceleration_mps2"]))
            and Q(sig["all_red_s"]) >= (Q(geometry["width_m"])+Q(geometry["vehicle_length_m"]))/v,
            "displayed clearance does not meet declared geometry formula")
    pairs = [(Q(sig["baseline_main_green_s"]), Q(sig["baseline_side_green_s"]))]
    pairs += [(Q(a["main_green_s"]), Q(a["side_green_s"])) for a in treatment["actions"]]
    for main, side in pairs:
        require(main+side+2*(Q(sig["yellow_s"])+Q(sig["all_red_s"])) == cycle
                and all(Q(sig["minimum_displayed_green_s"]) <= g <= Q(sig["maximum_displayed_green_s"])
                        and Q(sig["startup_no_entry_s"]) < g for g in (main, side)), "unsafe model timing or free extra service")
    require([a["id"] for a in treatment["actions"]] == ["KEEP", "TO_SIDE", "TO_MAIN"]
            and len(component_specs(config)) == 14 and config["budget"]["new_continuous_solutions"] == 14
            and config["budget"]["new_ctm_solutions"] == 0 and config["budget"]["maximum_independent_seconds_total"] == 180
            and config["budget"]["maximum_peak_rss_mib"] == 512, "fixed comparison or budget differs")


def merge_intervals(rows):
    result = []
    for a, b in rows:
        if result and result[-1][1] == a:
            result[-1][1] = b
        else:
            result.append([a, b])
    return [[str(a), str(b)] for a, b in result]


def verify_component(record, spec, config, guard=lambda: None):
    horizon = Q(config["horizon_s"])
    v, w, jam, capacity = physical(config)
    lengths = spec["lengths"]
    require(record["status"] == "SERIAL_BOUNDARIES_CLOSED" and record["error"] is None
            and Q(record["completed_until_s"]) == horizon and len(record["boundaries"]) == len(lengths)+1,
            "new component not complete")
    curves = [AffineCurve(rows, horizon) for rows in record["boundaries"]]
    cuts = set(capacity_cuts(spec, config))
    cuts.update(t for c in curves for t in c.starts)
    for i, length in enumerate(lengths):
        cuts.update(t+length/v for t in curves[i].starts)
        cuts.update(t+length/w for t in curves[i+1].starts)
    cuts = sorted(t for t in cuts if 0 <= t <= horizon)
    maximum, losses, end, checked = [Q(0)]*len(lengths), {j: [] for j in spec["signals"].values()}, Q(0), 0
    for row in record["intervals"]:
        guard()
        a, b = Q(row["start_s"]), Q(row["end_s"])
        require(a == end and a < b <= horizon, "new joint intervals do not tile horizon")
        next_index = bisect_right(cuts, a)
        require(next_index == len(cuts) or cuts[next_index] >= b, "omitted current delayed or service cut")
        mid = (a+b)/2
        queue, room, send, receive, fh, gh = margin_state(curves, mid, lengths, v, w, jam, capacity)
        caps = capacities(mid, spec, config)
        sending, receiving = [spec["demand"], *send], [*receive, caps[-1]]
        nominal = [min(x, c) for x, c in zip(sending, caps)]
        flux = [min(s, r) for s, r in zip(nominal, receiving)]
        require(flux == [c.rate(mid) for c in curves], "new exact node minimum differs from recorded boundary flux")
        for field, values in (("node_capacity", caps), ("sending", sending), ("receiving", receiving),
                              ("nominal_permitted_sending", nominal), ("actual_flow", flux)):
            require(list(map(Q, row[field])) == values, "recorded interval "+field+" differs")
        initial = margin_state(curves, a, lengths, v, w, jam, capacity)
        final = margin_state(curves, b, lengths, v, w, jam, capacity)
        dq, dr = [r-flux[i+1] for i, r in enumerate(fh)], [r-flux[i] for i, r in enumerate(gh)]
        require(list(map(Q, row["queue_gap"])) == initial[0] and list(map(Q, row["storage_margin"])) == initial[1]
                and list(map(Q, row["queue_gap_derivative"])) == dq and list(map(Q, row["storage_margin_derivative"])) == dr,
                "new delayed margins or derivatives differ")
        for i, length in enumerate(lengths):
            require(initial[0][i]+(b-a)*dq[i] == final[0][i] and initial[1][i]+(b-a)*dr[i] == final[1][i],
                    "delayed margin not affine on recorded interval")
            for m0, derivative in ((initial[0][i], dq[i]), (initial[1][i], dr[i])):
                require(not (m0 > 0 and derivative < 0 and a < a-m0/derivative < b), "omitted positive margin zero event")
            for t in (a, b):
                inventory = curves[i].value(t)-curves[i+1].value(t)
                require(0 <= inventory <= jam*length, "new component violates finite physical storage")
                maximum[i] = max(maximum[i], inventory)
            require((curves[i].value(b)-curves[i+1].value(b))-(curves[i].value(a)-curves[i+1].value(a))
                    == (b-a)*(flux[i]-flux[i+1]), "new link vehicle conservation differs")
        limited = [False]*len(curves)
        for node, junction in spec["signals"].items():
            limited[node] = room[node] == 0 and caps[node] > 0 and nominal[node] > receiving[node]
            if limited[node]:
                losses[junction].append((a, b))
        require(row["green_receiving_limited"] == limited, "red phase or isolated contact mislabeled receiving loss")
        end, checked = b, checked+1
    require(end == horizon and checked > 0, "new interval readout incomplete")
    return {"curves": curves, "joint_intervals_checked": checked, "max_inventory_veh": list(map(str, maximum)),
            "receiving_limited_intervals": {j: merge_intervals(r) for j, r in losses.items()}}


def demand_ledger(curves, horizon, demand, free_time):
    """Increment time moments, not the constructor's cumulative trapezoids."""
    entered, exited = curves[0], curves[-1]
    points = sorted({Q(0), horizon, *entered.starts, *exited.starts, *([free_time] if free_time < horizon else [])})
    for t in points:
        require(0 <= exited.value(t) <= entered.value(t) <= demand*t
                and exited.value(t) <= demand*max(Q(0), t-free_time), "complete-demand order or free travel violated")
    def integral(curve):
        return sum((rate*(b-a)*(horizon-(a+b)/2) for a, b, _n, rate in curve.rows), Q(0))
    attempted, a_area = demand*horizon, demand*horizon*horizon/2
    free_area = demand*max(Q(0), horizon-free_time)**2/2
    f_area, e_area = integral(entered), integral(exited)
    values = (attempted, entered.value(horizon), exited.value(horizon), attempted-entered.value(horizon),
        attempted-exited.value(horizon), a_area-f_area, f_area-e_area, a_area-e_area, a_area-free_area,
        free_area-e_area, (free_area-e_area)/attempted)
    return dict(zip(FIELDS, values))


def same_prefix(first, second, stop, first_spec, second_spec, config, guard=lambda: None):
    require(len(first) == len(second), "prefix geometry differs")
    cuts = {Q(0), stop}
    cuts.update(t for c in (*first, *second) for t in c.starts if t < stop)
    cuts.update(t for spec in (first_spec, second_spec) for t in capacity_cuts(spec, config) if t < stop)
    cuts = sorted(cuts)
    for t in cuts:
        guard()
        require([c.value(t) for c in first] == [c.value(t) for c in second], "common physical history differs")
    for a, b in zip(cuts, cuts[1:]):
        require(capacities((a+b)/2, first_spec, config) == capacities((a+b)/2, second_spec, config),
                "common exogenous supply or action prefix differs")


def verify_prefixes(checked, specs, config, guard=lambda: None):
    actions = [a["id"] for a in config["intervention"]["actions"]]
    futures = config["incident"]["clearance_times_s"]
    pairs = []
    for action in actions:
        pairs.append((f"M_{futures[0]}_{action}", f"M_{futures[1]}_{action}", Q(config["information"]["issue_s"])))
    for future in futures:
        pairs += [(f"M_{future}_KEEP", f"M_{future}_{action}", Q(config["intervention"]["start_s"])) for action in actions[1:]]
    for load in config["demand"]["side_cases"]:
        pairs += [(f"S2_{load['id']}_KEEP", f"S2_{load['id']}_{action}", Q(config["intervention"]["start_s"])) for action in actions[1:]]
    for left, right, stop in pairs:
        same_prefix(checked[left]["curves"], checked[right]["curves"], stop, specs[left], specs[right], config, guard)
    return len(pairs)


def expected_cases(config):
    return [{"load": load["id"], "clearance_s": future, "action": action["id"], "component_ids": {
        "MAIN": f"M_{future}_{action['id']}", "SIDE_J1": f"S1_{load['id']}", "SIDE_J2": f"S2_{load['id']}_{action['id']}"}}
        for load in config["demand"]["side_cases"] for future in config["incident"]["clearance_times_s"]
        for action in config["intervention"]["actions"]]


def paired_readout(cases, ledgers, config):
    group_rows, total_rows, comparisons, values = [], [], [], {}
    for case in cases:
        key = (case["load"], case["clearance_s"], case["action"])
        groups = {group: ledgers[case["component_ids"][group]] for group in GROUPS}
        total = {field: sum((g[field] for g in groups.values()), Q(0)) for field in FIELDS[:-1]}
        total[FIELDS[-1]] = total[FIELDS[9]]/total[FIELDS[0]]
        values[key] = (groups, total)
        group_rows += [[*key, group, *[str(groups[group][f]) for f in FIELDS]] for group in GROUPS]
        total_rows.append([*key, *[str(total[f]) for f in FIELDS]])
    good = {}
    for key, (groups, total) in values.items():
        if key[2] == "KEEP":
            continue
        baseline_groups, baseline = values[(*key[:2], "KEEP")]
        total_delta = total[FIELDS[9]]-baseline[FIELDS[9]]
        differences = [groups[group][field]-baseline_groups[group][field] for group in GROUPS for field in HARM_FIELDS]
        benefit = total_delta < 0 and all(d <= 0 for d in differences)
        good[key] = benefit
        comparisons.append([*key, str(total_delta), str(total[FIELDS[-1]]-baseline[FIELDS[-1]]),
                            *list(map(str, differences)), benefit])
    intersection = {}
    for load in config["demand"]["side_cases"]:
        intersection[load["id"]] = [a["id"] for a in config["intervention"]["actions"] if a["id"] != "KEEP"
            and all(good[(load["id"], t, a["id"])] for t in config["incident"]["clearance_times_s"])]
    return {"group_columns": ["load", "clearance_s", "action", "group", *FIELDS], "group_rows": group_rows,
        "total_columns": ["load", "clearance_s", "action", *FIELDS], "total_rows": total_rows,
        "comparison_columns": ["load", "clearance_s", "action", "total_delay_change_veh_s", "delay_change_s_per_attempt",
                               *[group+"_"+f+"_change" for group in GROUPS for f in HARM_FIELDS], "conditional_benefit"],
        "comparison_rows": comparisons, "beneficial_action_intersection": intersection,
        "comparison_class": "two fixed clearance histories, not an exhaustive or calibrated uncertainty set"}


def run(args):
    allocation = os.environ.get("T1_REFERENCE_ALLOCATION_ID")
    require(platform.system() == "Linux" and allocation, "allocated server required")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    validate_design(config)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    start, checked, ledgers, scientific, error, prefix_count = monotonic(), {}, {}, None, None, 0
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
    def guard(_signum=None, _frame=None):
        if monotonic()-start > 180 or peak() > 512:
            raise RuntimeError("fixed independent 180 s/512 MiB budget exhausted")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir/"run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            readout = json.loads((args.input_dir/"service-readout.json").read_text(encoding="utf-8"))
            require(readout["source_commit"] == args.source_commit and readout["all_requested_checks_passed"]
                    and readout["error"] is None and readout["environment"]["t1_reference_allocation_id"] == allocation,
                    "new component construction incomplete or environment differs")
            specs = component_specs(config)
            require(set(readout["components"]) == set(specs), "all 14 distinct new components required")
            for name, spec in specs.items():
                saved = readout["components"][name]
                require(all(saved[k] == spec[k] for k in ("group", "clearance_s", "load", "action"))
                        and saved["component_file"] == f"components/{name}_boundaries.json", "component identity differs")
                record = json.loads((args.input_dir/saved["component_file"]).read_text(encoding="utf-8"))
                checked[name] = verify_component(record, spec, config, guard)
                ledgers[name] = demand_ledger(checked[name]["curves"], Q(config["horizon_s"]), spec["demand"], spec["free_time"])
                require(saved["ledger"] == {k: str(v) for k, v in ledgers[name].items()}, "independent increment-moment ledger differs")
                require(all(saved[k] == checked[name][k] for k in ("max_inventory_veh", "receiving_limited_intervals")),
                        "independent maximum inventory or receiving interval differs")
                log.write(name+" PHYSICS_AND_ALL_DEMAND_CHECKED\n")
            prefix_count = verify_prefixes(checked, specs, config, guard)
            require(readout["cases"] == expected_cases(config), "complete paired 12-case design differs")
            scientific = paired_readout(readout["cases"], ledgers, config)
            scientific["component_columns"] = ["component", "maximum_inventory_veh", "receiving_limited_intervals"]
            scientific["component_rows"] = [[name, r["max_inventory_veh"], r["receiving_limited_intervals"]] for name, r in checked.items()]
            guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and scientific is not None and len(checked) == 14
        summary = {"source_commit": args.source_commit, "environment": environment(),
            "all_requested_checks_passed": complete, "error": error, "elapsed_seconds": monotonic()-start,
            "peak_rss_mib": peak(), "components_checked": len(checked), "joint_intervals_checked":
                sum(r["joint_intervals_checked"] for r in checked.values()), "common_prefix_pairs_checked": prefix_count,
            "group_rows": len(scientific["group_rows"]) if scientific else 0,
            "total_rows": len(scientific["total_rows"]) if scientific else 0,
            "paired_actions": len(scientific["comparison_rows"]) if scientific else 0,
            "beneficial_action_intersection": scientific["beneficial_action_intersection"] if scientific else None,
            "new_solutions_in_independent_readout": 0, "full_journey_welfare_or_real_safety": False,
            "scientific_status": "COMPETING_SERVICE_PAIRED_COMPARISON_COMPLETE" if complete else "PARTIAL"}
        write_new(args.output_dir/"independent-summary.json", summary)
        write_new(args.output_dir/"independent-readout.json", {**summary,
            "components": {name: {k: v for k, v in result.items() if k != "curves"} for name, result in checked.items()}})
        if scientific is not None:
            write_new(args.output_dir/"scientific-source-data.json", scientific)
        log.write(summary["scientific_status"]+"\n")
    print(json.dumps({"complete": complete, "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "input-dir", "output-dir"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
