"""Exact post-hoc pressure decomposition, not a new traffic prediction study.

Only the instantaneous phase-aware pressure receives a new classification.
The two previously studied pressures appear as algebraic values, never as
recomputed occurrence/timing results. Real boundary evidence is server-only.
"""
from bisect import bisect_right
from fractions import Fraction as Q

from .closure_duration_predictors import Curve, positive_intervals, reflected_departures


def _charge(budget, count):
    """One caller-owned counter covers all four durations in each child."""
    if not 0 < budget["limit"] <= 20000:
        raise ValueError("joint-cut/root budget must be positive and at most 20000")
    budget["used"] += count
    if budget["used"] > budget["limit"]:
        raise RuntimeError("joint-cut/root event budget exhausted")


def _inputs(base_boundaries, design, duration):
    horizon, onset, duration = map(Q, (design["horizon_s"], design["event_start_s"], duration))
    if duration not in map(Q, design["closure_durations_s"]):
        raise ValueError("duration is outside the prescribed exposures")
    if not 0 < onset < onset + duration < horizon:
        raise ValueError("expected an interior positive-length closure")
    curves = [Curve([tuple(row[key] for key in (
        "start_s", "end_s", "initial_count_veh", "rate_veh_per_s"))
        for row in boundary]) for boundary in base_boundaries]
    if len(curves) != 5 or any(c.horizon != horizon for c in curves):
        raise ValueError("expected five full-horizon no-event boundaries")
    # These are unchanged constants of the original duration comparison.
    capacity, demand = Q(25, 52), Q(75, 416)
    stages = [(Q(0), onset, capacity), (onset, onset + duration, Q(0)),
              (onset + duration, horizon, capacity)]
    mean = Curve([(0, horizon, 0, demand)])
    for prefix in design["prefixes"]:
        inventory = curves[prefix["baseline_boundary_index"]].value(onset) - curves[3].value(onset)
        if inventory != Q(prefix["initial_inventory_veh"]):
            raise ValueError("event-time baseline prefix differs from fixed initial inventory")
        if Q(prefix["backward_time_s"]) < 0:
            raise ValueError("negative backward time")
    return curves, mean, stages, onset, horizon, duration


def _reflected_with_cost(arrivals, stages, budget):
    cuts = set(arrivals.starts + [row[0] for row in stages] + [arrivals.horizon])
    _charge(budget, len(cuts))
    departure = reflected_departures(arrivals, stages)
    # The only new scalar cut is an interior queue-emptying root.
    _charge(budget, len(set(departure.starts) - cuts))
    return departure


def independent_minplus_departures(arrivals, stages, *, cut_budget):
    """D(t)=C(t)+min_{0<=s<=t}(A(s)-C(s)), using running affine minima.

    This does not call the reflected queue or its balance recursion. Cut
    endpoints and interior minimum-contact roots are charged explicitly.
    """
    stages = [tuple(map(Q, stage)) for stage in stages]
    previous = Q(0)
    for start, end, rate in stages:
        if start != previous or end <= start or rate < 0:
            raise ValueError("service must be contiguous and nonnegative")
        previous = end
    if previous != arrivals.horizon:
        raise ValueError("arrival and service horizons differ")
    service_starts = [row[0] for row in stages]
    cuts = sorted(set(arrivals.starts + service_starts + [arrivals.horizon]))
    _charge(cut_budget, len(cuts))
    cumulative_service, running_minimum, rows = Q(0), Q(0), []
    for start, end in zip(cuts, cuts[1:]):
        service_rate = stages[bisect_right(service_starts, start) - 1][2]
        incoming = arrivals.rate(start)
        difference = arrivals.value(start) - cumulative_service
        running_minimum = min(running_minimum, difference)
        slope = incoming - service_rate
        contact = end
        if slope < 0:
            contact = max(start, min(end, start + (running_minimum - difference) / slope))
        if contact > start:
            rows.append((start, contact, cumulative_service + running_minimum, service_rate))
        if contact < end:
            if contact > start:
                _charge(cut_budget, 1)
            rows.append((contact, end, arrivals.value(contact), incoming))
        cumulative_service += (end - start) * service_rate
        running_minimum = min(running_minimum, difference + (end - start) * slope)
    return Curve(rows)


def _phase_cuts(left, right, onset, horizon, offset):
    cuts = {onset, horizon}
    cuts.update(t for t in left.starts + right.starts if onset < t < horizon)
    for k in range(int((onset - offset) // 60) - 1, int((horizon - offset) // 60) + 2):
        cuts.update(t for t in (offset + 60 * k, offset + 60 * k + 26)
                    if onset < t < horizon)
    return sorted(cuts)


def _instant_intervals(left, departure, prefix, onset, horizon, budget):
    storage, offset = Q(prefix["storage_veh"]), Q(prefix["signal_offset_s"])
    cuts = _phase_cuts(left, departure, onset, horizon, offset)
    _charge(budget, len(cuts))
    roots = []
    for a, b in zip(cuts, cuts[1:]):
        middle = (a + b) / 2
        if (middle - offset) % 60 >= 26 or left.rate(middle) <= 0:
            continue
        pa, pb = left.value(a) - departure.value(a) - storage, left.value(b) - departure.value(b) - storage
        if pa * pb < 0:
            roots.append(a - pa * (b - a) / (pb - pa))
    _charge(budget, len(roots))
    intervals = positive_intervals(left, departure, lag=0, storage=storage,
        eligibility=left, offset=offset, start=onset, end=horizon)
    return intervals, cuts + roots


def independent_instant_intervals(left, departure, *, storage, offset, start, end, cut_budget):
    """Independent affine-slope roots for strict, signal-eligible pressure."""
    storage, offset, start, end = map(Q, (storage, offset, start, end))
    knots = {start, end}
    for curve in (left, departure):
        knots.update(a for a, _, _, _ in curve.rows if start < a < end)
    period_index = int((start - offset) // 60) - 1
    while offset + 60 * period_index < end:
        for time in (offset + 60 * period_index, offset + 60 * period_index + 26):
            if start < time < end:
                knots.add(time)
        period_index += 1
    ordered = sorted(knots)
    _charge(cut_budget, len(ordered))
    intervals, roots = [], []
    for a, b in zip(ordered, ordered[1:]):
        middle = (a + b) / 2
        if (middle - offset) % 60 >= 26 or left.rate(middle) == 0:
            continue
        value = left.value(a) - departure.value(a) - storage
        slope = left.rate(middle) - departure.rate(middle)
        lower, upper = a, b
        if slope == 0:
            if value <= 0:
                continue
        else:
            root = a - value / slope
            if a < root < b:
                roots.append(root)
                _charge(cut_budget, 1)
            if slope > 0:
                lower = max(a, root)
            else:
                upper = min(b, root)
        if upper <= lower:
            continue
        if intervals and intervals[-1][1] == lower:
            intervals[-1][1] = upper
        else:
            intervals.append([lower, upper])
    return intervals, ordered + roots


def _values(context, node, time):
    prefix = context["prefixes"][node]
    left = context["curves"][prefix["baseline_boundary_index"]]
    point, mean = context["curves"][3], context["mean"]
    departure, mean_departure = context["departure"], context["mean_departure"]
    time, lag, storage = Q(time), Q(prefix["backward_time_s"]), Q(prefix["storage_veh"])
    initial = Q(prefix["initial_inventory_veh"])
    if not context["onset"] <= time <= context["horizon"]:
        raise ValueError("decomposition probe outside the prescribed interval")
    if context["independent"]:
        pulse = (point.value(time) - mean.value(time)) - (departure.value(time) - mean_departure.value(time))
        inventory = left.value(time) - point.value(time) - initial
        memory = departure.value(time) - departure.value(time - lag)
        mean_pressure = mean.value(time) - mean_departure.value(time) + initial - storage
        instant_pressure = left.value(time) - departure.value(time) - storage
        causal_pressure = left.value(time) - departure.value(time - lag) - storage
        residual = causal_pressure - mean_pressure - pulse - inventory - memory
    else:
        pulse = (point.value(time) - departure.value(time)) - (mean.value(time) - mean_departure.value(time))
        inventory = (left.value(time) - point.value(time)) - initial
        memory = departure.value(time) - departure.value(time - lag)
        mean_pressure = mean.value(time) - mean_departure.value(time) + initial - storage
        instant_pressure = left.value(time) - departure.value(time) - storage
        causal_pressure = left.value(time) - departure.value(time - lag) - storage
        residual = (causal_pressure - mean_pressure) - (pulse + inventory + memory)
    return {
        "time_s": time,
        "mean_pressure_veh": mean_pressure,
        "phase_instant_pressure_veh": instant_pressure,
        "phase_causal_pressure_veh": causal_pressure,
        "pulsed_backlog_minus_mean_backlog_veh": pulse,
        "baseline_prefix_inventory_change_veh": inventory,
        "retarded_departure_memory_veh": memory,
        "identity_residual_veh": residual,
    }


def evaluate_decomposition(context, probe_times_by_node):
    """Evaluate compact probes after predictions; endpoint times cannot change them.

    The context contains in-memory curves, not a serializable evidence payload.
    Only the returned exact-string records belong in the compact readout.
    """
    return {node: [{key: str(value) for key, value in _values(context, node, time).items()}
                   for time in sorted(set(map(Q, times)))]
            for node, times in probe_times_by_node.items()}


def _readout(base_boundaries, design, duration, budget, independent):
    curves, mean, stages, onset, horizon, duration = _inputs(base_boundaries, design, duration)
    if independent:
        departure = independent_minplus_departures(curves[3], stages, cut_budget=budget)
        mean_departure = independent_minplus_departures(mean, stages, cut_budget=budget)
    else:
        departure = _reflected_with_cost(curves[3], stages, budget)
        mean_departure = _reflected_with_cost(mean, stages, budget)
    context = {"curves": curves, "mean": mean, "departure": departure,
        "mean_departure": mean_departure, "onset": onset, "horizon": horizon,
        "prefixes": {p["node_id"]: p for p in design["prefixes"]}, "independent": independent}
    result = {"duration_s": str(duration), "comparator": "phase_instant_storage",
              "nodes": {}, "decomposition": {}}
    for prefix in design["prefixes"]:
        node, lag = prefix["node_id"], Q(prefix["backward_time_s"])
        left = curves[prefix["baseline_boundary_index"]]
        if independent:
            intervals, pressure_cuts = independent_instant_intervals(left, departure,
                storage=prefix["storage_veh"], offset=prefix["signal_offset_s"],
                start=onset, end=horizon, cut_budget=budget)
        else:
            intervals, pressure_cuts = _instant_intervals(left, departure, prefix, onset, horizon, budget)
        result["nodes"][node] = {
            "predicted_receiving_loss": bool(intervals),
            "first_interval_s": list(map(str, intervals[0])) if intervals else None,
            "positive_pressure_intervals_s": [list(map(str, interval)) for interval in intervals],
            "exact_physical_receiving_equivalence_claimed": False,
        }
        # Every term is affine between this complete union of breakpoints.
        union = set(pressure_cuts + [onset, onset + duration, horizon])
        for curve in (left, curves[3], mean, departure, mean_departure):
            union.update(t for t in curve.starts if onset < t < horizon)
        union.update(t + lag for t in departure.starts if onset < t + lag < horizon)
        _charge(budget, len(union))
        residues = [abs(_values(context, node, time)["identity_residual_veh"]) for time in sorted(union)]
        maximum = max(residues)
        if maximum:
            raise ArithmeticError("pressure decomposition identity failed")
        probes = {node: [intervals[0][0]] if intervals else []}
        result["decomposition"][node] = {
            "checked_union_endpoint_count": len(union),
            "max_abs_identity_residual_veh": str(maximum),
            "probes": evaluate_decomposition(context, probes)[node],
        }
    return result, context


def read_propagation_memory(base_boundaries, design, duration, *, cut_budget):
    """Construct the one new comparator and exact three-term pressure identity.

    ``cut_budget`` is shared across all durations. It conservatively counts
    scalar and pressure union endpoints, their interior roots, and the identity
    union endpoints, including an endpoint again when used by another operation.
    No old predictor classifications or physical endpoints are computed here.
    """
    return _readout(base_boundaries, design, duration, cut_budget, False)


def independent_propagation_memory_readout(base_boundaries, design, duration, *, cut_budget):
    """Separate min-plus and slope-root verification, without the constructor."""
    return _readout(base_boundaries, design, duration, cut_budget, True)
