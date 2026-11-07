#!/usr/bin/env python3
"""Independent finite-record physics and past-information action readout.

No new constructor, observation generator, traffic solver or decision-rule
implementation is imported. Local tests use hand-written finite records only.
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

from analyze_t1_two_signal_supply_loss_reference import AffineCurve, margin_state
from analyze_t1_competing_service import FIELDS, demand_ledger, merge_intervals

ROOT = Path(__file__).resolve().parents[1]
ROLE = "NEW_INDEPENDENT_CONDITIONAL_ACTION_EVALUATION"
THREAD_KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
               "PYTHONNOUSERSITE", "PYTHONHASHSEED")


def need(condition, message):
    if not condition:
        raise ValueError(message)


def equal(actual, expected, message):
    need(actual == expected, message)


def identity(index):
    return {"event_id": f"CLOSURE_Q3_{index:04d}", "event_index": index,
            "role": ROLE, "observation_stream_id": f"OBS_627201_{index:04d}"}


def check_identity(document, index):
    for key, value in identity(index).items():
        equal(document[key], value, "event or observation identity differs: " + key)


def environment(allocation):
    return {"hostname": platform.node(), "machine": platform.machine(),
            "kernel_release": platform.release(), "python_executable": sys.executable,
            "python": sys.version, "numpy": np.__version__, "numpy_module_file": np.__file__,
            "cpu_affinity": sorted(os.sched_getaffinity(0)), "pid": os.getpid(), "ppid": os.getppid(),
            "analysis_allocation_id": allocation,
            "thread_environment": {key: os.environ.get(key) for key in THREAD_KEYS}}


def write_new(path, document):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(document, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        stream.write("\n")


def validate_contract(config, physical, population):
    info, sample, execution, budget = (config[k] for k in ("information", "sampling", "execution", "budget"))
    equal([Q(info[k]) for k in ("decision_s", "anchor_s", "historical_service_until_s",
          "upstream_free_time_s", "target_backward_time_s", "target_storage_veh")],
          [Q(1517), Q(1460), Q(1483), Q(18), Q(30), Q(75, 4)], "fixed information context differs")
    equal((sample["event_count"], sample["event_seed"], sample["observation_seed"]),
          (400, 627101, 627201), "fixed population identity or seeds differ")
    equal(list(map(Q, execution["actual_main_cutoff_s"])), [Q(1535), Q(1536)], "execution set differs")
    equal(Q(execution["evaluated_cutoff_s"]), Q(1536), "least crossing-service execution differs")
    equal((budget["maximum_independent_seconds_per_event"], budget["maximum_side_independent_seconds_total"],
           budget["maximum_peak_rss_mib_per_worker"], budget["maximum_segments_and_root_events_per_solution"]),
          (120, 90, 512, 20000), "fixed independent budget differs")
    fd = physical["fundamental_diagram"]
    equal(tuple(Q(fd[k]) for k in ("v_mps", "w_mps", "jam_vehpm", "capacity_vehps")),
          (Q(125, 9), Q(25, 6), Q(3, 20), Q(25, 52)), "original fundamental diagram differs")
    equal(list(map(Q, physical["main_lengths_m"])), [250, 250, 125, 125], "main geometry differs")
    equal(list(map(Q, physical["side_lengths_m"])), [250, 250], "crossing geometry differs")
    need(Q(physical["horizon_s"]) == 5400 and physical["initial_density"] == "empty"
         and physical["source_boundary"] == "unaccepted_attempts_not_readmitted", "physical boundary semantics differ")
    equal(population["population"]["draw_order"],
          ["initial_atom", "a0_if_not_atom", "delay1", "recovery_fraction", "delay2"], "supply draw order differs")


def draw_parameters(config, population, index):
    """Replay the declared random numbers, never a trajectory or estimator."""
    need(0 <= index < config["sampling"]["event_count"], "event index outside fixed population")
    p = population["population"]
    rng = np.random.default_rng(np.random.SeedSequence([config["sampling"]["event_seed"], index]))
    uniform = lambda: Q.from_float(float(rng.random()))
    atom = uniform() < Q(p["initial_zero_probability"])
    a0 = Q(0) if atom else uniform()
    d1, d2 = [list(map(Q, p[k])) for k in ("first_recovery_delay_s", "second_recovery_delay_s")]
    t1 = Q(p["onset_s"]) + d1[0] + (d1[1] - d1[0]) * uniform()
    a1 = a0 + (1 - a0) * uniform()
    t2 = t1 + d2[0] + (d2[1] - d2[0]) * uniform()
    supply = {"onset_s": p["onset_s"], "t1_s": str(t1), "t2_s": str(t2), "a0": str(a0),
              "a1": str(a1), "initial_zero_atom": atom,
              "sampling_rule": "U53_UNIT_UNIFORMS_EXACT_AFFINE_FRACTIONS"}
    rng = np.random.default_rng(np.random.SeedSequence([config["sampling"]["observation_seed"], index]))
    draws = [Q.from_float(float(rng.random())) for _ in range(6)]
    lo, hi = map(Q, config["information"]["clock"]["joint_offset_bounds_s"])
    latents = dict(zip(("theta", "beta", "u_A", "u_F", "u_G", "u_closure"),
                       [lo + (hi-lo)*draws[0], *draws[1:]]))
    return supply, {key: str(value) for key, value in latents.items()}


def component_spec(physical, name, supply=None):
    cap = Q(physical["fundamental_diagram"]["capacity_vehps"])
    sig = physical["signals"]
    baseline = cap * (Q(sig["baseline_main_green_s"]) - Q(sig["startup_no_entry_s"])) / Q(sig["cycle_s"])
    if name in ("KEEP", "CUTOFF1536"):
        need(supply is not None, "main component requires the independently replayed supply")
        return {"group": "MAIN", "action": name, "load": None,
                "lengths": list(map(Q, physical["main_lengths_m"])), "signals": {1: "J1", 2: "J2"},
                "demand": baseline * Q(physical["demand"]["main_v_over_baseline_capacity"]), "supply": supply}
    need(name in ("S2_LOW_CUTOFF1536", "S2_HIGH_CUTOFF1536"), "unexpected new crossing component")
    load = name.split("_")[1]
    ratio = next(row["v_over_baseline_capacity"] for row in physical["demand"]["side_cases"] if row["id"] == load)
    return {"group": "SIDE_J2", "action": "CUTOFF1536", "load": load,
            "lengths": list(map(Q, physical["side_lengths_m"])), "signals": {1: "J2"},
            "demand": baseline * Q(ratio), "supply": None}


def signal_windows(physical, junction, action, start):
    sig = physical["signals"]
    main, side = Q(sig["baseline_main_green_s"]), Q(sig["baseline_side_green_s"])
    if junction == "J2" and start == 1518 and action == "CUTOFF1536":
        main, side = Q(18), Q(32)
    startup, transition = Q(sig["startup_no_entry_s"]), Q(sig["yellow_s"]) + Q(sig["all_red_s"])
    return (start+startup, start+main), (start+main+transition+startup, start+main+transition+side)


def node_capacities(time, spec, physical):
    cap, sig = Q(physical["fundamental_diagram"]["capacity_vehps"]), physical["signals"]
    values = [spec["demand"], *([cap]*len(spec["lengths"]))]
    for node, junction in spec["signals"].items():
        cycle, offset = Q(sig["cycle_s"]), Q(sig["offsets_s"][junction])
        start = offset + ((time-offset)//cycle)*cycle
        window = signal_windows(physical, junction, spec["action"], start)[int(spec["group"] != "MAIN")]
        values[node] = cap if window[0] <= time < window[1] else Q(0)
    if spec["supply"] is not None:
        p = spec["supply"]
        onset, t1, t2 = (Q(p[k]) for k in ("onset_s", "t1_s", "t2_s"))
        fraction = Q(1) if time < onset or time >= t2 else Q(p["a0"] if time < t1 else p["a1"])
        values[physical["incident"]["node_index"]] = cap * fraction
    return values


def service_cuts(spec, physical):
    horizon, sig = Q(physical["horizon_s"]), physical["signals"]
    cuts = {Q(0), horizon}
    for junction in spec["signals"].values():
        cycle, offset = Q(sig["cycle_s"]), Q(sig["offsets_s"][junction])
        for n in range(-1, int(horizon/cycle)+2):
            windows = signal_windows(physical, junction, spec["action"], offset+n*cycle)
            cuts.update(windows[int(spec["group"] != "MAIN")])
    if spec["supply"] is not None:
        cuts.update(Q(spec["supply"][k]) for k in ("onset_s", "t1_s", "t2_s"))
    return {time for time in cuts if 0 <= time <= horizon}


def verify_component(record, spec, physical, guard=lambda: None):
    """Check recorded fluxes, all affine intervals and delayed zero events."""
    horizon, fd = Q(physical["horizon_s"]), physical["fundamental_diagram"]
    v, w, jam, cap = (Q(fd[k]) for k in ("v_mps", "w_mps", "jam_vehpm", "capacity_vehps"))
    lengths = spec["lengths"]
    need(record["status"] == "SERIAL_BOUNDARIES_CLOSED" and record["error"] is None
         and Q(record["completed_until_s"]) == horizon and len(record["boundaries"]) == len(lengths)+1,
         "new component not complete")
    need(record["analytic_event_count"] <= 20000 and record["elapsed_seconds"] <= 15,
         "new forward exceeded its fixed event or time budget")
    curves = [AffineCurve(rows, horizon) for rows in record["boundaries"]]
    cuts = service_cuts(spec, physical)
    cuts.update(t for c in curves for t in c.starts)
    for i, length in enumerate(lengths):
        cuts.update(t+length/v for t in curves[i].starts)
        cuts.update(t+length/w for t in curves[i+1].starts)
    cuts = sorted(t for t in cuts if 0 <= t <= horizon)
    maximum, losses, end, checked = [Q(0)]*len(lengths), {j: [] for j in spec["signals"].values()}, Q(0), 0
    for row in record["intervals"]:
        guard()
        a, b = Q(row["start_s"]), Q(row["end_s"])
        need(a == end and a < b <= horizon, "new joint intervals do not tile horizon")
        next_cut = bisect_right(cuts, a)
        need(next_cut == len(cuts) or cuts[next_cut] >= b, "omitted current delayed or service cut")
        mid = (a+b)/2
        _queue, room, send, receive, fh, gh = margin_state(curves, mid, lengths, v, w, jam, cap)
        caps = node_capacities(mid, spec, physical)
        sending, receiving = [spec["demand"], *send], [*receive, caps[-1]]
        nominal = [min(x, c) for x, c in zip(sending, caps)]
        flux = [min(x, y) for x, y in zip(nominal, receiving)]
        equal(flux, [c.rate(mid) for c in curves], "new exact node minimum differs")
        for field, expected in (("node_capacity", caps), ("sending", sending), ("receiving", receiving),
                                ("nominal_permitted_sending", nominal), ("actual_flow", flux)):
            equal(list(map(Q, row[field])), expected, "recorded interval " + field + " differs")
        initial = margin_state(curves, a, lengths, v, w, jam, cap)
        final = margin_state(curves, b, lengths, v, w, jam, cap)
        dq, dr = [r-flux[i+1] for i, r in enumerate(fh)], [r-flux[i] for i, r in enumerate(gh)]
        for field, expected in (("queue_gap", initial[0]), ("storage_margin", initial[1]),
                                ("queue_gap_derivative", dq), ("storage_margin_derivative", dr)):
            equal(list(map(Q, row[field])), expected, "recorded delayed " + field + " differs")
        for i, length in enumerate(lengths):
            need(initial[0][i]+(b-a)*dq[i] == final[0][i] and initial[1][i]+(b-a)*dr[i] == final[1][i],
                 "delayed margin not affine on the entire interval")
            for value, derivative in ((initial[0][i], dq[i]), (initial[1][i], dr[i])):
                need(not (value > 0 and derivative < 0 and a < a-value/derivative < b), "omitted positive margin zero")
            for t in (a, b):
                stock = curves[i].value(t)-curves[i+1].value(t)
                need(0 <= stock <= jam*length, "physical storage violated")
                maximum[i] = max(maximum[i], stock)
            equal((curves[i].value(b)-curves[i+1].value(b))-(curves[i].value(a)-curves[i+1].value(a)),
                  (b-a)*(flux[i]-flux[i+1]), "interval vehicle conservation differs")
        limited = [False]*len(curves)
        for node, junction in spec["signals"].items():
            limited[node] = room[node] == 0 and caps[node] > 0 and nominal[node] > receiving[node]
            if limited[node]:
                losses[junction].append((a, b))
        equal(row["green_receiving_limited"], limited, "red phase or contact mislabeled receiving loss")
        end, checked = b, checked+1
    need(end == horizon and checked > 0, "new interval coverage incomplete")
    ledger = demand_ledger(curves, horizon, spec["demand"], sum(lengths, Q(0))/v)
    return {"curves": curves, "joint_intervals_checked": checked,
            "ledger": {k: str(ledger[k]) for k in FIELDS}, "max_inventory_veh": list(map(str, maximum)),
            "receiving_limited_intervals": {key: merge_intervals(rows) for key, rows in losses.items()}}


def interval_equal(first, second, stop, guard=lambda: None):
    need(len(first) == len(second), "paired boundary identities differ")
    cuts = sorted({Q(0), stop, *[t for c in (*first, *second) for t in c.starts if t < stop]})
    for time in cuts:
        guard()
        if [c.value(time) for c in first] != [c.value(time) for c in second]:
            return False
    return True


def bucket_interval(bucket, clock):
    lo, hi = map(Q, clock)
    return [str(Q(bucket)-hi), str(Q(bucket)+1-lo)]


def expected_visible_packet(config, index, latents, supply, curves):
    """Independently reconstruct only the fixed delivered past records."""
    info = config["information"]
    theta, beta = Q(latents["theta"]), Q(latents["beta"])
    clock = info["clock"]["joint_offset_bounds_s"]
    delay = Q(info["count_delivery_delay_s"])
    counts, times = [], {}
    baseline = info["count_quantization"]["baseline"]
    for row in info["count_acquisitions"]:
        channel, bucket = row["id"], Q(row["reported_bucket_start_s"])
        t = bucket+Q(latents["u_"+channel])-theta
        exact = curves[row["boundary_index"]].value(t)
        n = (exact+beta+Q(1, 2))//1
        times[channel] = str(t)
        counts.append({"id": channel, "boundary_index": row["boundary_index"], "n": n,
            "value_bounds": [str(Q(n)-Q(1, 2)), str(Q(n)+Q(1, 2))],
            "physical_time_bounds": bucket_interval(bucket, clock), "available_at_s": str(t+delay),
            "baseline_id": baseline, "origin_offset_veh": "0"})
    monitor = info["closure_monitor"]
    bucket = Q(monitor["confirmed_through_reported_bucket_start_s"])
    t = bucket+Q(latents["u_closure"])-theta
    times["CLOSURE"] = str(t)
    onset = Q(supply["onset_s"])
    # The monitor reports the actual right-continuous physical state at acquisition.
    closed = t >= onset and Q(supply["a0"]) == 0 and (t < Q(supply["t1_s"]) or
             (Q(supply["a1"]) == 0 and t < Q(supply["t2_s"])))
    closure = {"physical_closed": closed,
        "start_time_bounds": bucket_interval((onset+theta)//1, clock) if closed else None,
        "end_time_bounds": bucket_interval(bucket, clock),
        "available_at_s": str(t+Q(monitor["delivery_delay_s"]))}
    service = info["executed_service"]
    start, end = map(Q, service["effective_main_interval_s"])
    rows = [{"start_time_bounds": bucket_interval((start+theta)//1, clock),
             "end_time_bounds": bucket_interval((end+theta)//1, clock),
             "capacity_lower_vehps": service["capacity_lower_vehps"],
             "available_at_s": str(end+Q(service["delivery_delay_s"]))}]
    return {**identity(index), "decision_s": info["decision_s"],
            "counts": counts, "closure": closure, "service": rows}, times


def independent_selection(packet, config):
    """Independent scalar interval reasoning; no pure-rule function call."""
    info, execution = config["information"], config["execution"]
    d, a, s = (Q(info[k]) for k in ("decision_s", "anchor_s", "historical_service_until_s"))
    tau, b, k = (Q(info[key]) for key in ("upstream_free_time_s", "target_backward_time_s", "target_storage_veh"))
    rows = {r["id"]: r for r in packet["counts"]}
    closure, services = packet["closure"], packet["service"]
    def result(status, reason, u=None, m=None, v=None, z=None):
        return {"rule_status": status, "reason": reason,
                "selected_action": ("CUTOFF1536" if status == "MAIN_PROTECTED"
                                    else "KEEP" if status == "KEEP" else None),
                **{name: None if value is None else str(value) for name, value in zip(("U", "M", "V", "z"), (u, m, v, z))}}
    if set(rows) != {"A", "F", "G"} or len(packet["counts"]) != 3 or not services:
        return result("NOT_EVALUABLE", "MISSING_REQUIRED_RECORD")
    if any(Q(r["available_at_s"]) > d for r in (*rows.values(), closure, *services)):
        return result("NOT_EVALUABLE", "RECORD_NOT_VISIBLE_AT_DECISION")
    if any(r["origin_offset_veh"] is None or not r["baseline_id"] for r in rows.values()):
        return result("NOT_EVALUABLE", "CUMULATIVE_ORIGIN_UNKNOWN")
    if len({r["baseline_id"] for r in rows.values()}) != 1:
        return result("INCOMPATIBLE", "CUMULATIVE_ORIGINS_DIFFER")
    if not closure["physical_closed"]:
        return result("KEEP", "PHYSICAL_ZERO_PASSAGE_NOT_ESTABLISHED")
    r0, r1 = Q(closure["start_time_bounds"][1]), Q(closure["end_time_bounds"][0])
    z = r1+b
    if r0 >= r1 or r1 > d:
        return result("KEEP", "NO_COMMON_PAST_CLOSURE_INTERVAL", z=z)
    if not max(tau, b, r0+b) <= a <= s <= d < z:
        return result("KEEP", "ANCHOR_OR_SERVICE_OUTSIDE_CAUSAL_DOMAIN", z=z)
    if Q(rows["A"]["physical_time_bounds"][1]) > a-tau or Q(rows["F"]["physical_time_bounds"][1]) > a:
        return result("KEEP", "COUNT_TIME_CANNOT_BOUND_ANCHOR", z=z)
    glo, ghi = map(Q, rows["G"]["physical_time_bounds"])
    if not r0 <= glo <= ghi <= r1:
        return result("KEEP", "OUTLET_COUNT_NOT_WITHIN_COMMON_CLOSURE", z=z)
    al = Q(rows["A"]["value_bounds"][0])+Q(rows["A"]["origin_offset_veh"])
    fl = Q(rows["F"]["value_bounds"][0])+Q(rows["F"]["origin_offset_veh"])
    gu = Q(rows["G"]["value_bounds"][1])+Q(rows["G"]["origin_offset_veh"])
    u, m = gu+k-fl, al-gu-k
    if u < 0:
        return result("INCOMPATIBLE", "NEGATIVE_RECEIVING_MARGIN_BOUND", u, m, z=z)
    if m <= 0:
        return result("KEEP", "NO_STRICT_UPSTREAM_SENDING_BOUND", u, m, z=z)
    pieces = []
    for row in services:
        rate = Q(row["capacity_lower_vehps"])
        if rate < 0:
            return result("INCOMPATIBLE", "NEGATIVE_SERVICE_BOUND", u, m, z=z)
        left, right = max(a, Q(row["start_time_bounds"][1])), min(s, Q(row["end_time_bounds"][0]))
        if left < right:
            pieces.append((left, right, min(Q(25, 52), rate)))
    pieces.sort()
    if any(x[1] > y[0] for x, y in zip(pieces, pieces[1:])):
        return result("NOT_EVALUABLE", "OVERLAPPING_SERVICE_RECORDS", u, m, z=z)
    v = sum(((right-left)*rate for left, right, rate in pieces), Q(0))
    if v <= u:
        return result("KEEP", "SERVICE_DOES_NOT_EXCEED_MARGIN_BOUND", u, m, v, z)
    lower, upper = map(Q, execution["actual_main_cutoff_s"])
    arrival = d+Q(execution["command_compute_send_receive_budget_s"])
    if arrival > 1518:
        return result("KEEP", "COMMAND_MISSES_CYCLE_DEADLINE", u, m, v, z)
    if upper >= 1543 or lower-1518 < 15 or upper-1518 > 35 or 1568-upper < 15 or 1568-lower > 35:
        return result("KEEP", "ACTION_OUTSIDE_ORIGINAL_PHASE_CONSTRAINTS", u, m, v, z)
    if lower < 1535 or upper > 1536:
        return result("KEEP", "ACTION_OUTSIDE_FIXED_EXECUTION_SET", u, m, v, z)
    if lower < d or Q(1543) > z:
        return result("KEEP", "WITHDRAWAL_NOT_CONTAINED_IN_PROTECTED_WINDOW", u, m, v, z)
    return result("MAIN_PROTECTED", "PAST_INFORMATION_SUFFICIENT", u, m, v, z)


def verify_packet_witness(packet, truth, config, curves):
    info, latent = config["information"], truth["observation_latents"]
    beta, d = Q(latent["beta"]), Q(info["decision_s"])
    times = truth["acquisition_physical_times_s"]
    for row in packet["counts"]:
        t = Q(times[row["id"]])
        lo, hi = map(Q, row["physical_time_bounds"])
        lower, upper = map(Q, row["value_bounds"])
        need(lo <= t <= hi and t <= Q(row["available_at_s"]) <= d, "count witness time or delivery invalid")
        need(lower <= curves[row["boundary_index"]].value(t)+beta <= upper, "count truth not in joint error set")
    close_time = Q(times["CLOSURE"])
    need(close_time <= Q(packet["closure"]["available_at_s"]) <= d, "closure uses future or late monitoring")
    if packet["closure"]["physical_closed"]:
        r0, r1 = Q(packet["closure"]["start_time_bounds"][1]), Q(packet["closure"]["end_time_bounds"][0])
        need(r0 <= r1 <= close_time and curves[3].value(r0) == curves[3].value(r1),
             "physical zero-passage record lacks its actual witness")
    for row in packet["service"]:
        need(Q(row["available_at_s"]) <= d, "past executed phase arrived after decision")
    return {"joint_count_clock_and_bias_witness": True, "all_used_records_received_by_decision": True,
            "physical_closure_flag": packet["closure"]["physical_closed"]}


def read_component(input_dir, name, saved, spec, physical, guard):
    equal(saved["component_file"], f"components/{name}_boundaries.json", "component file identity differs")
    for key in ("group", "action", "load"):
        equal(saved.get(key), spec[key], "component specification differs: " + key)
    record = json.loads((input_dir/saved["component_file"]).read_text(encoding="utf-8"))
    report = verify_component(record, spec, physical, guard)
    for field in ("status", "error", "completed_until_s", "analytic_event_count", "elapsed_seconds"):
        equal(saved[field], record[field], "component completion metadata differs: " + field)
    for field in ("ledger", "max_inventory_veh", "receiving_limited_intervals"):
        equal(saved[field], report[field], "independent component readout differs: " + field)
    return report


def component_science(reports):
    return {name: {"ledger": row["ledger"], "maximum_link_inventory_veh": row["max_inventory_veh"],
                   "receiving_limited_intervals": row["receiving_limited_intervals"],
                   "joint_intervals_checked": row["joint_intervals_checked"]} for name, row in reports.items()}


def check_selection_order(log_text):
    """Check the recorded construction order without filesystem timestamps."""
    markers = ("KEEP SERIAL_BOUNDARIES_CLOSED", "VISIBLE_PACKET_AND_SELECTION_SAVED", "CUTOFF1536 START")
    lines = log_text.splitlines()
    positions = [[i for i, line in enumerate(lines) if line.endswith(marker)] for marker in markers]
    need(all(len(indices) == 1 for indices in positions), "missing or repeated decision ordering marker")
    need(positions[0][0] < positions[1][0] < positions[2][0], "visible selection was not saved before counterfactual")
    return True


def run(args):
    need(platform.system() == "Linux" and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == args.allocation_id
         and os.environ.get("T1_MEASUREMENT_ALLOCATION_ID") == args.allocation_id, "admitted server allocation required")
    need(len(os.sched_getaffinity(0)) == 1 and all(os.environ.get(key) == "1" for key in THREAD_KEYS[:-1])
         and os.environ.get("PYTHONHASHSEED") == "0", "fixed single-thread allocation required")
    import resource
    import signal
    args.output_dir.mkdir(parents=True, exist_ok=False)
    start, reports, readout, error = monotonic(), {}, {}, None
    limit = 120 if args.mode == "event" else 90
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
    before = environment(args.allocation_id)
    def guard(_signum=None, _frame=None):
        need(monotonic()-start <= limit and peak() <= 512, "fixed independent time or memory budget exhausted")
    def load(path):
        guard()
        return json.loads(path.read_text(encoding="utf-8"))
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir/"run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            config = load(args.config)
            physical = load(ROOT/config["physical_design_path"])
            population = load(ROOT/config["supply_population_path"])
            validate_contract(config, physical, population)
            original = load(args.input_dir/"constructor-readout.json")
            summary = load(args.input_dir/"constructor-summary.json")
            for doc in (original, summary):
                need(doc["source_commit"] == args.source_commit and doc["mode"] == args.mode
                     and doc["status"] == "COMPLETE" and doc["error"] is None and doc["all_requested_checks_passed"] is True
                     and doc["environment"]["measurement_allocation_id"] == args.allocation_id,
                     "constructor source, allocation or completion differs")
                equal(doc["role"], ROLE, "constructor scientific role differs")
                equal(doc["environment_before"], doc["environment_after"], "constructor environment changed")
                for key in before.keys() - {"pid", "ppid", "analysis_allocation_id"}:
                    equal(doc["environment"][key], before[key], "constructor and independent environment differ: " + key)
            if args.mode == "event":
                need(args.event_index is not None, "event mode requires its fixed index")
                for doc in (original, summary):
                    check_identity(doc, args.event_index)
                # First check the saved visible-only decision, before opening latent truth.
                packet = load(args.input_dir/"visible-packet.json")
                selected = load(args.input_dir/"selection.json")
                for doc in (packet, selected):
                    check_identity(doc, args.event_index)
                expected_selection = independent_selection(packet, config)
                for key, value in expected_selection.items():
                    equal(selected[key], value, "independent visible-only selection differs: " + key)
                readout["visible_only_selection_checked_before_truth"] = True
                saved_before_counterfactual = check_selection_order((args.input_dir/"run.log").read_text(encoding="utf-8"))
                log.write("VISIBLE_ONLY_SELECTION_CHECKED\n")
                truth = load(args.input_dir/"event-truth.json")
                check_identity(truth, args.event_index)
                supply, latents = draw_parameters(config, population, args.event_index)
                equal(truth["supply"], supply, "independent supply draw differs")
                equal(truth["observation_latents"], latents, "joint observation random stream differs")
                equal(set(original["components"]), {"KEEP", "CUTOFF1536"}, "main component set differs")
                for name in ("KEEP", "CUTOFF1536"):
                    reports[name] = read_component(args.input_dir, name, original["components"][name],
                                                   component_spec(physical, name, supply), physical, guard)
                    log.write(name+" NEW_PHYSICS_AND_LEDGER_CHECKED\n")
                keep, altered = reports["KEEP"]["curves"], reports["CUTOFF1536"]["curves"]
                need(interval_equal(keep, altered, Q(1536), guard), "identical pre-action inputs have different histories")
                expected_packet, times = expected_visible_packet(config, args.event_index, latents, supply, keep)
                equal(packet, expected_packet, "delivered packet differs from fixed joint observation model")
                equal(truth["acquisition_physical_times_s"], times, "actual observation acquisition times differ")
                readout.update(verify_packet_witness(packet, truth, config, keep))
                same = interval_equal(keep, altered, Q(physical["horizon_s"]), guard)
                readout.update({**identity(args.event_index), "record_stream_id": identity(args.event_index)["observation_stream_id"],
                    "selection": {"status": selected["rule_status"], "reason": selected["reason"],
                                  "action": selected["selected_action"], "saved_before_counterfactual": saved_before_counterfactual},
                    "rule_arithmetic": expected_selection, "complete_main_cumulative_flow_equal": same,
                    "supported_main_equality_failure": selected["rule_status"] == "MAIN_PROTECTED" and not same,
                    "decision_to_execution_slack_s": str(Q(config["execution"]["cycle_s"][0])-Q(config["information"]["decision_s"]))})
            else:
                need(args.event_index is None, "side mode does not consume a mother event index")
                equal(set(original["components"]), {"S2_LOW_CUTOFF1536", "S2_HIGH_CUTOFF1536"}, "new side component set differs")
                for name in ("S2_LOW_CUTOFF1536", "S2_HIGH_CUTOFF1536"):
                    reports[name] = read_component(args.input_dir, name, original["components"][name],
                                                   component_spec(physical, name), physical, guard)
                    log.write(name+" NEW_PHYSICS_AND_LEDGER_CHECKED\n")
            guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        after = environment(args.allocation_id)
        if after != before and error is None:
            error = {"type": "RuntimeError", "message": "independent environment changed"}
        complete = error is None and len(reports) == 2
        metadata = {"source_commit": args.source_commit, "mode": args.mode, "role": ROLE,
            "environment": after, "environment_before": before, "environment_after": after,
            "status": "COMPLETE" if complete else "PARTIAL", "error": error,
            "all_requested_checks_passed": complete, "all_independent_physical_checks_passed": complete,
            "actual_physical_readout_count": len(reports), "elapsed_seconds": monotonic()-start,
            "peak_rss_mib": peak(), "new_traffic_solutions": 0}
        if args.mode == "event" and args.event_index is not None:
            metadata.update(identity(args.event_index))
        scientific = {**readout, **metadata, "components": component_science(reports)}
        write_new(args.output_dir/"independent-readout.json", scientific)
        write_new(args.output_dir/("scientific-event.json" if args.mode == "event" else "scientific-sides.json"), scientific)
        small = {**metadata, "complete_main_cumulative_flow_equal": readout.get("complete_main_cumulative_flow_equal"),
                 "supported_main_equality_failure": readout.get("supported_main_equality_failure"),
                 "selection": readout.get("selection"), "component_ids": list(reports),
                 "joint_intervals_checked": sum(r["joint_intervals_checked"] for r in reports.values())}
        write_new(args.output_dir/"independent-summary.json", small)
        log.write(metadata["status"]+"\n")
    print(json.dumps({"status": metadata["status"], "mode": args.mode,
                      "actual_physical_readout_count": len(reports), "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "input-dir", "output-dir"):
        parser.add_argument("--"+name, type=Path, required=True)
    for name in ("source-commit", "allocation-id"):
        parser.add_argument("--"+name, required=True)
    parser.add_argument("--mode", choices=("event", "sides"), required=True)
    parser.add_argument("--event-index", type=int)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
