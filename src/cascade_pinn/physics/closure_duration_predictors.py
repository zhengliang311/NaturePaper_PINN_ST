"""Finite exact arithmetic for two open-loop storage predictors.

These functions do not solve a road network. Actual baseline curves may be
read only on the server; local tests use hand-written arithmetic fixtures.
Rows are (start, end, initial cumulative count, constant rate), all Fraction.
"""
from bisect import bisect_right
from fractions import Fraction as Q


class Curve:
    def __init__(self, rows):
        self.rows = [tuple(map(Q, row)) for row in rows]
        if not self.rows:
            raise ValueError("empty cumulative curve")
        previous, count = Q(0), Q(0)
        for start, end, initial, rate in self.rows:
            if start != previous or end <= start or initial != count or rate < 0:
                raise ValueError("cumulative curve must be contiguous, nonnegative and initially zero")
            previous, count = end, initial + (end - start) * rate
        self.horizon = previous
        self.starts = [row[0] for row in self.rows]

    def value(self, time):
        time = Q(time)
        if time < 0:
            return Q(0)
        if time > self.horizon:
            raise ValueError("curve queried after its horizon")
        start, _, initial, rate = self.rows[bisect_right(self.starts, time) - 1]
        return initial + (time - start) * rate

    def rate(self, time):
        time = Q(time)
        if time < 0:
            return Q(0)
        if time >= self.horizon:
            raise ValueError("rate requires a right-open interval")
        return self.rows[bisect_right(self.starts, time) - 1][3]


def reflected_departures(arrivals, stages):
    """Work-conserving infinite-buffer scalar queue, not a spatial solver."""
    stages = [tuple(map(Q, row)) for row in stages]
    previous = Q(0)
    for start, end, rate in stages:
        if start != previous or end <= start or rate < 0:
            raise ValueError("service must be contiguous and nonnegative")
        previous = end
    if previous != arrivals.horizon:
        raise ValueError("arrival and service horizons differ")
    service_starts = [row[0] for row in stages]
    cuts = sorted(set(arrivals.starts + service_starts + [arrivals.horizon]))
    rows, count = [], Q(0)
    for start, end in zip(cuts, cuts[1:]):
        incoming = arrivals.rate(start)
        capacity = stages[bisect_right(service_starts, start) - 1][2]
        queue = arrivals.value(start) - count
        if queue < 0:
            raise ArithmeticError("negative scalar backlog")
        rate = capacity if queue > 0 else min(capacity, incoming)
        empty = start + queue / (capacity - incoming) if queue > 0 and capacity > incoming else end
        cut = min(empty, end)
        rows.append((start, cut, count, rate))
        count += (cut - start) * rate
        if cut < end:
            rows.append((cut, end, count, incoming))
            count += (end - cut) * incoming
    return Curve(rows)


def positive_intervals(left, right, *, lag, storage, eligibility, offset,
                       start, end, cycle=Q(60), green=Q(26)):
    """Exact strict positive pressure intervals under shared signal eligibility."""
    lag, storage, offset, start, end = map(Q, (lag, storage, offset, start, end))
    cuts = {start, end}
    cuts.update(t for t in left.starts + eligibility.starts if start < t < end)
    cuts.update(t + lag for t in right.starts if start < t + lag < end)
    for k in range(int((start - offset) // cycle) - 1, int((end - offset) // cycle) + 2):
        cuts.update(t for t in (offset + k * cycle, offset + k * cycle + green) if start < t < end)
    ordered, intervals = sorted(cuts), []
    for a, b in zip(ordered, ordered[1:]):
        middle = (a + b) / 2
        if (middle - offset) % cycle >= green or eligibility.rate(middle) <= 0:
            continue
        ea = left.value(a) - right.value(a - lag) - storage
        eb = left.value(b) - right.value(b - lag) - storage
        if max(ea, eb) <= 0:
            continue
        lower, upper = a, b
        if ea <= 0:
            lower = a - ea * (b - a) / (eb - ea)
        if eb <= 0:
            upper = a - ea * (b - a) / (eb - ea)
        if upper > lower:
            if intervals and intervals[-1][1] == lower:
                intervals[-1][1] = upper
            else:
                intervals.append([lower, upper])
    return intervals


def predict(base_boundaries, design, duration):
    """Inputs are old no-event curves plus prescribed exposure, never event output."""
    horizon, onset, duration = Q(design["horizon_s"]), Q(design["event_start_s"]), Q(duration)
    if str(duration) not in design["closure_durations_s"]:
        raise ValueError("duration is outside the prescribed four exposures")
    # Fixed base physics, shared with the completed reference configuration.
    capacity, demand = Q(25, 52), Q(75, 416)
    stages = [(Q(0), onset, capacity), (onset, onset + duration, Q(0)),
              (onset + duration, horizon, capacity)]
    curves = [Curve([tuple(row[k] for k in ("start_s", "end_s", "initial_count_veh", "rate_veh_per_s"))
                     for row in boundary]) for boundary in base_boundaries]
    if len(curves) != 5 or any(c.horizon != horizon for c in curves):
        raise ValueError("expected five full-horizon no-event boundaries")
    point = curves[3]
    departure = reflected_departures(point, stages)
    mean_arrival = Curve([(Q(0), horizon, Q(0), demand)])
    mean_departure = reflected_departures(mean_arrival, stages)
    results = {"mean_demand_storage": {}, "phase_causal_storage": {}}
    for prefix in design["prefixes"]:
        node, index = prefix["node_id"], prefix["baseline_boundary_index"]
        initial = curves[index].value(onset) - point.value(onset)
        if initial != Q(prefix["initial_inventory_veh"]):
            raise ValueError("event-time baseline prefix differs from fixed initial inventory")
        for name, left, right, lag, storage in (
            ("mean_demand_storage", mean_arrival, mean_departure, Q(0), Q(prefix["storage_veh"]) - initial),
            ("phase_causal_storage", curves[index], departure, Q(prefix["backward_time_s"]), Q(prefix["storage_veh"]))):
            intervals = positive_intervals(left, right, lag=lag, storage=storage,
                eligibility=curves[index], offset=prefix["signal_offset_s"], start=onset, end=horizon)
            results[name][node] = {
                "predicted_receiving_loss": bool(intervals),
                "first_interval_s": list(map(str, intervals[0])) if intervals else None,
                "positive_pressure_intervals_s": [list(map(str, interval)) for interval in intervals],
                "exact_physical_receiving_equivalence_claimed": False}
    return results
