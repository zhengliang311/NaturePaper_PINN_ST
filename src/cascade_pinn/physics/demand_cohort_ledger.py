"""Exact finite-horizon accounting for a fixed attempted-demand cohort.

No traffic is solved here. Real cumulative curves are read only on servers;
local checks use finite hand-written curves. An unentered cohort is not
automatically a simulated external queue or evidence of later readmission.
"""
from fractions import Fraction as Q

from .closure_duration_predictors import Curve


def cohort_ledger(attempts: Curve, entered: Curve, exited: Curve, free_time):
    """Return raw exposure and delayed-free-flow excess for an empty corridor.

    For an unfinished traveller the excess is max(0, H - attempt - free_time),
    not zero. The denominator is attempted demand, not admitted/completed flow.
    Fractions are preserved, and the endpoint contains no treatment subtraction.
    """
    horizon, free_time = attempts.horizon, Q(free_time)
    if entered.horizon != horizon or exited.horizon != horizon or free_time < 0:
        raise ValueError("common horizon and nonnegative free-flow time required")
    denominator = attempts.value(horizon)
    if denominator <= 0:
        raise ValueError("a normalized cohort endpoint needs positive attempted demand")
    cuts = {Q(0), horizon, *attempts.starts, *entered.starts, *exited.starts}
    cuts.update(t + free_time for t in attempts.starts if 0 < t + free_time < horizon)
    cuts = sorted(cuts)
    at_cuts = []
    for time in cuts:
        a, f, e = attempts.value(time), entered.value(time), exited.value(time)
        free = attempts.value(time - free_time)
        if not 0 <= e <= f <= a:
            raise ValueError("cohort order requires exited <= entered <= attempted")
        if e > free:
            raise ValueError("exit precedes attempted departure plus free-flow travel")
        at_cuts.append((a - f, f - e, a - free, free - e))
    # Each difference is affine between the union of its actual breakpoints.
    areas = [Q(0)] * 4
    for left, right, y0, y1 in zip(cuts, cuts[1:], at_cuts, at_cuts[1:]):
        for index in range(4):
            areas[index] += (right - left) * (y0[index] + y1[index]) / 2
    unentered, road_time, free_exposure, delay = areas
    if unentered + road_time != free_exposure + delay:
        raise ArithmeticError("attempted-cohort time identity did not close")
    return {
        "attempted_vehicles": denominator,
        "entered_vehicles": entered.value(horizon),
        "completed_vehicles": exited.value(horizon),
        "not_entered_vehicles": denominator - entered.value(horizon),
        "unfinished_vehicles": denominator - exited.value(horizon),
        "unentered_cohort_exposure_veh_s": unentered,
        "in_network_vehicle_time_veh_s": road_time,
        "total_cohort_vehicle_time_veh_s": unentered + road_time,
        "truncated_free_flow_exposure_veh_s": free_exposure,
        "finite_horizon_delay_lower_bound_veh_s": delay,
        "delay_lower_bound_s_per_attempt": delay / denominator,
    }
