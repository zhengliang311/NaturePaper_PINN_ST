"""Finite cumulative-flow outer bounds; pure arithmetic, with no traffic solver.

The graph retains necessary continuous-LWR constraints, not work-conserving
equalities. Its feasible points need not all represent realizable traffic.
"""
from __future__ import annotations

from fractions import Fraction as Q
import heapq
from math import isqrt


def _ceil_sqrt(value):
    scaled = int(value) * 10**12
    root = isqrt(scaled)
    return Q(root + (root * root < scaled), 10**6)


def count_interval(y, n_records=1):
    """Fixed t=8 Poisson bounds, outward rounded including mean conversion error."""
    if int(y) != y or y < 0 or int(n_records) != n_records or n_records < 1:
        raise ValueError("counts and positive record multiplicity must be integers")
    y, n_records = int(y), int(n_records)
    margin = Q(n_records, 2**40)
    lower = Q(0) if y <= 8 else Q(y) - _ceil_sqrt(16 * y - 64)
    upper = Q(8) if y == 0 else Q(y + 8) + _ceil_sqrt(64 + 16 * y)
    return max(Q(0), lower - margin), upper + margin


def capacity_integral(base, boundary, start, end):
    """Known source/signal/sink upper capacity integrated without phase sampling."""
    start, end = Q(str(start)), Q(str(end))
    if end < start:
        raise ValueError("capacity interval is reversed")
    capacity = Q(base["fundamental_diagram"]["capacity_veh_per_s"])
    if boundary == 0:
        return (end - start) * Q(base["source"]["demand_veh_per_s"])
    if boundary == 4:
        return (end - start) * capacity * Q(base["sink"]["supply_capacity_fraction"])
    if boundary == 3:
        return (end - start) * capacity
    if boundary not in (1, 2):
        raise ValueError("unsupported corridor boundary")
    signal = base["signals"]
    durations = list(map(Q, signal["phase_durations_seconds"]))
    factors = list(map(Q, signal["movement_service_factors"]))
    cycle = Q(signal["cycle_seconds"])
    if sum(durations) != cycle or len(durations) != len(factors):
        raise ValueError("fixed signal phases do not cover their cycle")
    offset = Q(base["nodes"][boundary - 1]["offset_seconds"])
    cycle_area = sum(d * f for d, f in zip(durations, factors))

    def primitive(time):
        turns = time // cycle
        remaining, result = time - turns * cycle, turns * cycle_area
        for duration, factor in zip(durations, factors):
            used = min(remaining, duration)
            result += used * factor
            remaining -= used
        return result

    return capacity * (primitive(end - offset) - primitive(start - offset))


def build_graph(base, panel, with_delays):
    """Build one issue's same-information capacity/storage or causal outer graph."""
    issue = Q(str(panel["issue_time_s"]))
    links = base["computational_links"]
    if len(links) != 4 or issue <= 0:
        raise ValueError("the finite three-road corridor requires four links and a positive issue")
    records = panel["observations"]
    groups, seen, times0 = {}, set(), {Q(0), issue}
    for index, row in enumerate(records):
        start, end = Q(str(row["interval_start_s"])), Q(str(row["observed_at_s"]))
        node = row["node_index"]
        if (row["kind"] != "COUNT_INCREMENT" or node not in (1, 2, 4)
                or not 0 <= start < end <= issue or end - start != 15
                or Q(str(row["available_at_s"])) > issue
                or (row.get("revised_at_s") is not None
                    and Q(str(row["revised_at_s"])) > issue)):
            raise ValueError("only visible, unrevised-future, 15-second corridor counts are allowed")
        key = (node, start, end)
        if key in seen:
            raise ValueError("visible count records must be unique")
        seen.add(key)
        count_interval(row["value"])
        groups.setdefault(row["channel_id"], []).append((start, end, index, node))
        times0.update((start, end))
    if len(groups) > 3 or len({rows[0][3] for rows in groups.values()}) != len(groups):
        raise ValueError("count channels must correspond one-to-one to signal/sink boundaries")
    times = sorted(times0 | {t - d for t in times0 for d in (9, 18, 30, 60) if 0 <= t - d <= issue})
    vertices = [[boundary, str(t)] for boundary in range(5) for t in times]
    if len(vertices) > 3000:
        raise ValueError("the fixed 3000-vertex budget was exceeded")
    lookup = {(b, Q(t)): i for i, (b, t) in enumerate(vertices)}
    anchor, edges, intervals = lookup[0, Q(0)], [], []

    def edge(u, v, bound, kind, interval_index=None):
        row = {"u": u, "v": v, "bound": str(bound), "kind": kind}
        if interval_index is not None:
            row["interval_index"] = interval_index
        edges.append(row)
        if len(edges) > 30000:
            raise ValueError("the fixed 30000-edge budget was exceeded")

    for boundary in range(1, 5):
        edge(anchor, lookup[boundary, Q(0)], Q(0), "INITIAL")
        edge(lookup[boundary, Q(0)], anchor, Q(0), "INITIAL")
    for boundary in range(5):
        for a, b in zip(times[:-1], times[1:]):
            edge(lookup[boundary, a], lookup[boundary, b], capacity_integral(base, boundary, a, b), "CAPACITY")
            edge(lookup[boundary, b], lookup[boundary, a], Q(0), "NONNEGATIVE")
    for i, link in enumerate(links):
        storage = Q(link["jam_storage_veh"])
        for t in times:
            entry, exit_ = lookup[i, t], lookup[i + 1, t]
            edge(exit_, entry, storage, "STORAGE")
            edge(entry, exit_, Q(0), "STORAGE")
            if with_delays:
                for d, old_boundary, target, bound in (
                    (Q(link["free_flow_time_s"]), i, exit_, Q(0)),
                    (Q(link["backward_time_s"]), i + 1, entry, storage),
                ):
                    old = anchor if t - d < 0 else lookup.get((old_boundary, t - d))
                    if old is not None:
                        edge(old, target, bound, "DELAY")

    def add_interval(kind, channel, node, start, end, members, value, gap):
        lo, hi = count_interval(value, len(members))
        n = len(intervals)
        intervals.append({"kind": kind, "channel_id": channel, "node_index": node,
            "start_s": str(start), "end_s": str(end), "members": members, "value": int(value),
            "lower_veh": str(lo), "upper_veh": str(hi), "gap_capacity_veh": str(gap)})
        edge(lookup[node, start], lookup[node, end], hi + gap, kind, n)
        edge(lookup[node, end], lookup[node, start], -lo, kind, n)

    for index, row in enumerate(records):
        add_interval("COUNT", row["channel_id"], row["node_index"],
            Q(str(row["interval_start_s"])), Q(str(row["observed_at_s"])), [index], row["value"], Q(0))
    for channel, rows in sorted(groups.items()):
        rows.sort()
        node = rows[0][3]
        if any(r[3] != node for r in rows) or any(a[1] > b[0] for a, b in zip(rows[:-1], rows[1:])):
            raise ValueError("pooled records must be nonoverlapping on one boundary")
        start, end = rows[0][0], rows[-1][1]
        observed_capacity = sum(capacity_integral(base, node, a, b) for a, b, _, _ in rows)
        gap = capacity_integral(base, node, start, end) - observed_capacity
        members = [r[2] for r in rows]
        add_interval("POOL", channel, node, start, end, members,
            sum(int(records[j]["value"]) for j in members), gap)
    return {"vertices": vertices, "edges": edges, "issue_time_s": str(issue), "intervals": intervals,
        "target_nodes": [[lookup[a, issue], lookup[b, issue]] for a, b in ((0, 1), (1, 2), (2, 4))]}


def solve_graph(graph, guard=lambda: None):
    """Exact finite difference constraints: feasibility, shortest paths and bounds."""
    n = len(graph["vertices"])
    edges = [(e["u"], e["v"], Q(e["bound"])) for e in graph["edges"]]
    potential, parents = [Q(0)] * n, [None] * n
    updated = None
    for _ in range(n):
        guard()
        updated = None
        for k, (u, v, c) in enumerate(edges):
            if k % 1024 == 0:
                guard()
            candidate = potential[u] + c
            if candidate < potential[v]:
                potential[v], parents[v], updated = candidate, k, v
        if updated is None:
            break
    if updated is not None:
        vertex = updated
        for _ in range(n):
            vertex = edges[parents[vertex]][0]
        start, reverse_cycle = vertex, []
        while True:
            k = parents[vertex]
            reverse_cycle.append(k)
            vertex = edges[k][0]
            if vertex == start:
                break
        return {"status": "INFEASIBLE", "negative_cycle_edges": list(reversed(reverse_cycle))}
    adjacency = [[] for _ in range(n)]
    for k, (u, v, c) in enumerate(edges):
        reduced = c + potential[u] - potential[v]
        if reduced < 0:
            raise ArithmeticError("Bellman-Ford returned a non-feasible potential")
        adjacency[u].append((v, reduced, k))
    results, by_source = [], {}
    for source in sorted({v for pair in graph["target_nodes"] for v in pair}):
        guard()
        distances, parent_edges, heap = [None] * n, [None] * n, [(Q(0), source)]
        distances[source] = Q(0)
        while heap:
            guard()
            distance, u = heapq.heappop(heap)
            if distance != distances[u]:
                continue
            for v, reduced, k in adjacency[u]:
                candidate = distance + reduced
                if distances[v] is None or candidate < distances[v]:
                    distances[v], parent_edges[v] = candidate, k
                    heapq.heappush(heap, (candidate, v))
        if any(d is None for d in distances):
            raise ArithmeticError("the finite corridor graph has disconnected cumulative nodes")
        original = [d - potential[source] + potential[v] for v, d in enumerate(distances)]
        by_source[source] = original
        results.append({"source": source, "distances": list(map(str, original)), "parent_edges": parent_edges})
    return {"status": "FEASIBLE", "sources": results,
        "inventory_intervals_veh": [[str(-by_source[a][b]), str(by_source[b][a])]
                                    for a, b in graph["target_nodes"]]}
