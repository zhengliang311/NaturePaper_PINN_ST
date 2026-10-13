"""Independent rational checks of count envelopes and difference constraints.

No constructor, traffic solver, sampler, or optimisation routine is imported.
The graph is a necessary-condition outer relaxation, not a solved trajectory.
"""
from collections import Counter
from fractions import Fraction as Q
from math import isqrt


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _q(value):
    return Q(str(value))


def _mean_interval(value, size):
    _require(type(value) is int and value >= 0 and size > 0, "invalid count or pool")
    def upper_root(integer):
        scaled = integer * 10**12
        root = isqrt(scaled)
        return Q(root + (root * root < scaled), 10**6)
    lower = Q(0) if value <= 8 else value - upper_root(16 * value - 64)
    upper = Q(8) if value == 0 else value + 8 + upper_root(64 + 16 * value)
    error = Q(size, 2**40)
    return max(Q(0), lower - error), upper + error


def _service(base, boundary, start, end):
    capacity = _q(base["fundamental_diagram"]["capacity_veh_per_s"])
    if boundary == 0:
        return _q(base["source"]["demand_veh_per_s"]) * (end - start)
    if boundary == 4:
        return capacity * _q(base["sink"]["supply_capacity_fraction"]) * (end - start)
    if boundary == 3:
        return capacity * (end - start)
    plan = base["signals"]
    cycle = _q(plan["cycle_seconds"])
    durations = list(map(_q, plan["phase_durations_seconds"]))
    factors = list(map(_q, plan["movement_service_factors"]))
    _require(len(durations) == len(factors) and sum(durations) == cycle,
             "invalid phase cycle")
    offset = _q(base["nodes"][boundary - 1]["offset_seconds"])
    cycle_area = sum(d * f for d, f in zip(durations, factors))
    def primitive(time):
        quotient = (time - offset) // cycle
        remainder = time - offset - quotient * cycle
        area, elapsed = quotient * cycle_area, Q(0)
        for duration, factor in zip(durations, factors):
            area += max(Q(0), min(duration, remainder - elapsed)) * factor
            elapsed += duration
        return capacity * area
    return primitive(end) - primitive(start)


def _records_and_intervals(base, panel):
    issue = _q(panel["issue_time_s"])
    rows = panel["observations"]
    _require(issue > 0 and panel["design_id"] == "BOUNDARY_COUNTS", "count-only issue required")
    plan, expected = panel["known_fixed_timing_plan"], base["signals"]
    for field in ("cycle_seconds", "phase_durations_seconds", "movement_service_factors"):
        actual = plan[field]
        desired = expected[field]
        _require((list(map(_q, actual)) == list(map(_q, desired))) if isinstance(actual, list)
                 else _q(actual) == _q(desired), "visible fixed signal plan differs")
    _require(list(map(_q, plan["offset_seconds"])) ==
             [_q(n["offset_seconds"]) for n in base["nodes"][:2]], "signal offsets differ")
    _require(plan["assumption"] == "ISSUE_TIME_KNOWN_FIXED_PLAN_ASSUMED_UNCHANGED",
             "future fixed timing assumption absent")
    intervals, grouped, keys = [], {}, set()
    for index, row in enumerate(rows):
        start, end = _q(row["interval_start_s"]), _q(row["observed_at_s"])
        node, channel = row["node_index"], row["channel_id"]
        _require(row["kind"] == "COUNT_INCREMENT" and node in (1, 2, 4)
                 and channel == {1: "COUNT_J1", 2: "COUNT_J2", 4: "COUNT_SINK"}[node],
                 "invalid count channel")
        _require(Q(0) <= start < end <= _q(row["available_at_s"]) <= issue and end - start == 15
                 and row.get("revised_at_s") is None, "unavailable or revised count")
        key = (channel, start, end)
        _require(key not in keys, "duplicated count record")
        keys.add(key)
        _require(_service(base, node, start, end) < 8, "count mean rounding bound unsupported")
        lo, hi = _mean_interval(row["value"], 1)
        intervals.append({"kind": "COUNT", "node_index": node, "channel_id": channel,
                          "start_s": str(start), "end_s": str(end), "members": [index],
                          "value": row["value"], "lower_veh": str(lo), "upper_veh": str(hi),
                          "gap_capacity_veh": "0"})
        grouped.setdefault(channel, []).append(index)
    for channel, members in grouped.items():
        members = sorted(members, key=lambda i: _q(rows[i]["interval_start_s"]))
        node = rows[members[0]]["node_index"]
        spans = [(_q(rows[i]["interval_start_s"]), _q(rows[i]["observed_at_s"])) for i in members]
        _require(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])), "pool intervals overlap")
        start, end = spans[0][0], spans[-1][1]
        gap = _service(base, node, start, end) - sum(_service(base, node, a, b) for a, b in spans)
        value = sum(rows[i]["value"] for i in members)
        lo, hi = _mean_interval(value, len(members))
        intervals.append({"kind": "POOL", "node_index": node, "channel_id": channel,
                          "start_s": str(start), "end_s": str(end), "members": members,
                          "value": value, "lower_veh": str(lo), "upper_veh": str(hi),
                          "gap_capacity_veh": str(gap)})
    return issue, intervals


def check_graph(base, panel, graph, with_delays):
    """Reconstruct the prescribed constraints without using the constructor."""
    issue, expected_intervals = _records_and_intervals(base, panel)
    _require(_q(graph["issue_time_s"]) == issue, "graph issue differs")
    def interval_key(row):
        return (row["kind"], row["node_index"], row["channel_id"], _q(row["start_s"]),
                _q(row["end_s"]), tuple(row["members"]), row["value"],
                _q(row["lower_veh"]), _q(row["upper_veh"]), _q(row["gap_capacity_veh"]))
    _require(Counter(map(interval_key, graph["intervals"])) ==
             Counter(map(interval_key, expected_intervals)), "count intervals or pooling differ")
    initial_times = {Q(0), issue}
    for row in panel["observations"]:
        initial_times.update((_q(row["interval_start_s"]), _q(row["observed_at_s"])))
    times = sorted(initial_times | {t - delay for t in initial_times for delay in (9, 18, 30, 60)
                                   if t >= delay})
    vertices = [(boundary, time) for boundary in range(5) for time in times]
    _require([(row[0], _q(row[1])) for row in graph["vertices"]] == vertices, "vertex times differ")
    position = {vertex: i for i, vertex in enumerate(vertices)}
    anchor = position[0, Q(0)]
    edges = []
    def add(u, v, bound):
        edges.append((u, v, bound))
    for boundary in range(1, 5):
        add(anchor, position[boundary, Q(0)], Q(0))
        add(position[boundary, Q(0)], anchor, Q(0))
    for boundary in range(5):
        for left, right in zip(times, times[1:]):
            a, b = position[boundary, left], position[boundary, right]
            add(b, a, Q(0))
            add(a, b, _service(base, boundary, left, right))
    for link, row in enumerate(base["computational_links"]):
        storage = _q(row["jam_storage_veh"])
        forward, backward = _q(row["free_flow_time_s"]), _q(row["backward_time_s"])
        for time in times:
            entering, exiting = position[link, time], position[link + 1, time]
            add(entering, exiting, Q(0))
            add(exiting, entering, storage)
            if with_delays:
                for delay, boundary, destination, bound in (
                    (forward, link, exiting, Q(0)),
                    (backward, link + 1, entering, storage),
                ):
                    past = time - delay
                    if past < 0:
                        add(anchor, destination, bound)
                    elif (boundary, past) in position:
                        add(position[boundary, past], destination, bound)
    for row in expected_intervals:
        a = position[row["node_index"], _q(row["start_s"])]
        b = position[row["node_index"], _q(row["end_s"])]
        add(a, b, _q(row["upper_veh"]) + _q(row["gap_capacity_veh"]))
        add(b, a, -_q(row["lower_veh"]))
    recorded = [(e["u"], e["v"], _q(e["bound"])) for e in graph["edges"]]
    _require(Counter(recorded) == Counter(edges), "missing or altered physical/count constraint")
    targets = [[position[a, issue], position[b, issue]] for a, b in ((0, 1), (1, 2), (2, 4))]
    _require(graph["target_nodes"] == targets, "inventory target nodes differ")
    return {"all_requested_checks_passed": True, "vertex_count": len(vertices),
            "edge_count": len(edges), "interval_count": len(expected_intervals)}


def check_solution(graph, solution):
    """Check feasible potentials plus tight paths, or a negative closed walk."""
    edges = [(e["u"], e["v"], _q(e["bound"])) for e in graph["edges"]]
    size = len(graph["vertices"])
    _require(all(type(u) is int and type(v) is int and 0 <= u < size and 0 <= v < size
                 for u, v, _ in edges), "edge vertex outside graph")
    def edge(index):
        _require(type(index) is int and 0 <= index < len(edges), "invalid edge certificate index")
        return edges[index]
    if solution["status"] == "INFEASIBLE":
        cycle = [edge(i) for i in solution["negative_cycle_edges"]]
        _require(bool(cycle) and all(a[1] == b[0] for a, b in zip(cycle, cycle[1:] + cycle[:1])),
                 "negative-cycle edges are not a directed closed walk")
        _require(sum(e[2] for e in cycle) < 0, "closed walk is not negative")
        return {"all_requested_checks_passed": True, "status": "INFEASIBLE",
                "negative_cycle_length": len(cycle)}
    _require(solution["status"] == "FEASIBLE", "unresolved graph solution")
    expected_sources = sorted({node for pair in graph["target_nodes"] for node in pair})
    _require(sorted(row["source"] for row in solution["sources"]) == expected_sources,
             "missing or repeated target source")
    distances = {}
    for row in solution["sources"]:
        source, parent = row["source"], row["parent_edges"]
        d = list(map(_q, row["distances"]))
        _require(len(d) == len(parent) == size and d[source] == 0 and parent[source] is None,
                 "invalid source potential")
        _require(all(d[v] - d[u] <= bound for u, v, bound in edges), "infeasible source potential")
        done = {source}
        for vertex in range(size):
            current, trail = vertex, set()
            while current not in done:
                _require(current not in trail, "parent path cycles without reaching source")
                trail.add(current)
                u, v, bound = edge(parent[current])
                _require(v == current and d[v] == d[u] + bound, "parent edge is not a tight arrival")
                current = u
            done.update(trail)
        distances[source] = d
    intervals = [[-distances[a][b], distances[b][a]] for a, b in graph["target_nodes"]]
    actual = [list(map(_q, pair)) for pair in solution["inventory_intervals_veh"]]
    _require(actual == intervals and all(lo <= hi for lo, hi in intervals),
             "inventory bounds do not match certified shortest paths")
    return {"all_requested_checks_passed": True, "status": "FEASIBLE",
            "checked_source_count": len(distances), "inventory_intervals_veh":
            [[str(lo), str(hi)] for lo, hi in intervals]}
