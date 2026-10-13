"""Fixed-footprint density bounds carried by vehicle and vacancy conservation.

Only finite arithmetic is performed. No traffic solver, evidence loader, model
fit, or density measurement is constructed in this module.
"""
from fractions import Fraction as Q


CAPACITY = Q(25, 52)
JAM = Q(3, 20)
ROAD_LENGTH = Q(250)
RADIUS = Q(1, 50) + Q(1, 2**40)
ZONES = {
    "DENSITY_B": (1, Q(100), Q(125), Q(8), Q(0), Q(18)),
    "DENSITY_C_UP": (2, Q(75), Q(100), Q(11), Q(18), None),
}
LATEST = {
    Q(1270): (Q(1260), Q(1200)),
    Q(1470): (Q(1410), Q(1425)),
    Q(2170): (Q(2160), Q(2100)),
}


def density_interval(value):
    """The fixed synthetic-density interval, including outward conversion slack."""
    value = Q.from_float(value) if isinstance(value, float) else Q(value)
    if not 0 <= value <= JAM:
        raise ValueError("density observation lies outside the specified truncated support")
    return [str(max(Q(0), value - RADIUS)), str(min(JAM, value + RADIUS))]


def integrate_service(start, end, offset=None):
    """Exact permitted passage capacity; an unreached departure time contributes zero."""
    start, end = Q(str(start)), Q(str(end))
    if end <= start:
        return Q(0)
    if offset is None:
        return CAPACITY * (end - start)
    offset = Q(str(offset))
    if offset not in (0, 18):
        raise ValueError("only the two specified signal offsets are supported")

    def primitive(time):
        turns = (time - offset) // 60
        remainder = time - offset - 60 * turns
        return 26 * turns + min(remainder, Q(26))

    return CAPACITY * (primitive(end) - primitive(start))


def transported_interval(row, issue):
    """Current physical-road inventory bounds from one delayed local observation."""
    channel = row["channel_id"]
    if channel not in ZONES or row["kind"] != "SPATIAL_MEAN_DENSITY":
        raise ValueError("the declared B or C_UP density footprint is required")
    road, left, right, delay, offset_in, offset_out = ZONES[channel]
    observed, available, issue = map(lambda x: Q(str(x)),
                                     (row["observed_at_s"], row["available_at_s"], issue))
    if (row["segment_index"] != road or Q(str(row["left_m"])) != left
            or Q(str(row["right_m"])) != right or observed < 0
            or available != observed + delay or available > issue
            or row.get("revised_at_s") is not None):
        raise ValueError("density footprint, availability or unrevised clock differs")
    interval = density_interval(row["value"])
    lower_density, upper_density = map(Q, interval)
    width = right - left
    vehicle_exit = observed + (ROAD_LENGTH - right) / Q(125, 9)
    vacancy_exit = observed + left / Q(25, 6)
    outflow = integrate_service(vehicle_exit, issue, offset_out)
    inflow = integrate_service(vacancy_exit, issue, offset_in)
    lower = max(Q(0), width * lower_density - outflow)
    upper = min(JAM * ROAD_LENGTH, JAM * ROAD_LENGTH - width * (JAM - upper_density) + inflow)
    return {"channel_id": channel, "road_index": road,
        "observed_at_s": str(observed), "available_at_s": str(available), "age_s": str(issue - observed),
        "density_interval": interval, "earliest_vehicle_exit_s": str(vehicle_exit),
        "earliest_vacancy_exit_s": str(vacancy_exit), "outflow_allowance_veh": str(outflow),
        "inflow_allowance_veh": str(inflow), "inventory_interval_veh": [str(lower), str(upper)]}


def latest_rows(panel):
    """Select the two predeclared latest-visible records solely by their clocks."""
    issue = Q(str(panel["issue_time_s"]))
    if issue not in LATEST:
        raise ValueError("the prediction time is outside the fixed three-issue design")
    selected = []
    for channel, expected in zip(ZONES, LATEST[issue]):
        available = [row for row in panel["observations"] if row["channel_id"] == channel
                     and Q(str(row["available_at_s"])) <= issue]
        if not available:
            raise ValueError("a predeclared density channel has no visible record")
        latest = max(Q(str(row["observed_at_s"])) for row in available)
        matches = [row for row in available if Q(str(row["observed_at_s"])) == latest]
        if latest != expected or len(matches) != 1:
            raise ValueError("the latest-visible density clock differs from the fixed selection")
        selected.append(matches[0])
    return selected
