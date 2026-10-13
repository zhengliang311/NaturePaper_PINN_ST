"""Manual finite cohort examples and artificial observations, never traffic data."""
from copy import deepcopy
from fractions import Fraction as Q

import pytest

from cascade_pinn.observations.lagged_density_bounds import (
    RADIUS, density_interval, integrate_service, latest_rows, transported_interval,
)


def row(channel, observed, value=.11):
    road, left, right, delay = ((1, 100, 125, 8) if channel == "DENSITY_B" else (2, 75, 100, 11))
    return {"channel_id": channel, "kind": "SPATIAL_MEAN_DENSITY", "segment_index": road,
            "left_m": left, "right_m": right, "observed_at_s": observed,
            "available_at_s": observed + delay, "revised_at_s": None, "value": value}


def test_density_interval_clips_physical_endpoints_without_changing_radius():
    assert list(map(Q, density_interval(0))) == [Q(0), RADIUS]
    assert list(map(Q, density_interval("3/20"))) == [Q(3, 20) - RADIUS, Q(3, 20)]
    assert list(map(Q, density_interval(.11))) == [Q.from_float(.11) - RADIUS, Q.from_float(.11) + RADIUS]


@pytest.mark.parametrize("value", [-.001, .151])
def test_density_outside_truncated_support_is_not_silently_clipped(value):
    with pytest.raises(ValueError, match="truncated support"):
        density_interval(value)


def test_service_exact_green_intersections_and_unreached_times():
    assert integrate_service(1269, 1270, 18) == 0
    assert integrate_service(1260, 1270, 0) == Q(125, 26)
    assert integrate_service(1419, 1470, 18) == Q(425, 52)
    assert integrate_service(0, 30, 18) == Q(75, 13)
    assert integrate_service(24, 10, 0) == 0
    assert integrate_service(10, 10) == 0
    assert integrate_service(10, 11) == Q(25, 52)


@pytest.mark.parametrize("observed,issue", [(1260, 1270), (2160, 2170)])
def test_fresh_B_vehicles_and_vacancies_remain_inside_physical_road(observed, issue):
    result = transported_interval(row("DENSITY_B", observed), issue)
    lo_density, hi_density = map(Q, result["density_interval"])
    assert Q(result["age_s"]) == 10
    assert Q(result["earliest_vehicle_exit_s"]) == observed + 9
    assert Q(result["earliest_vacancy_exit_s"]) == observed + 24
    assert Q(result["outflow_allowance_veh"]) == Q(result["inflow_allowance_veh"]) == 0
    lo, hi = map(Q, result["inventory_interval_veh"])
    assert lo == 25 * lo_density > 0
    assert hi == Q(135, 4) + 25 * hi_density < Q(75, 2)
    assert lo != 250 * lo_density  # A 25 m footprint is not a whole-road average.


@pytest.mark.parametrize("channel,observed,issue,age", [
    ("DENSITY_B", 1410, 1470, 60), ("DENSITY_C_UP", 1200, 1270, 70),
    ("DENSITY_C_UP", 1425, 1470, 45), ("DENSITY_C_UP", 2100, 2170, 70),
])
def test_stale_latest_record_can_lose_all_marginal_inventory_information(channel, observed, issue, age):
    result = transported_interval(row(channel, observed), issue)
    assert Q(result["age_s"]) == age
    assert list(map(Q, result["inventory_interval_veh"])) == [Q(0), Q(75, 2)]
    if channel == "DENSITY_C_UP":
        assert Q(result["earliest_vehicle_exit_s"]) == observed + Q(54, 5)
        assert Q(result["earliest_vacancy_exit_s"]) == observed + 18
        assert result["road_index"] == 2  # Exiting C_UP is not exiting physical R3.


@pytest.mark.parametrize("issue,expected", [(1270, (1260, 1200)), (1470, (1410, 1425)), (2170, (2160, 2100))])
def test_latest_record_selection_uses_availability_not_values_or_nominal_delay(issue, expected):
    records = [row("DENSITY_B", t) for t in range(960, 2250, 75)]
    records += [row("DENSITY_C_UP", t) for t in range(975, 2250, 75)]
    panel = {"issue_time_s": issue, "observations": list(reversed(records))}
    selected = latest_rows(panel)
    assert tuple(r["observed_at_s"] for r in selected) == expected
    for r in records:
        r["value"] = 0 if r["observed_at_s"] % 2 else .15
    assert tuple(r["observed_at_s"] for r in latest_rows(panel)) == expected


def test_missing_duplicate_or_changed_latest_clock_stops_instead_of_substitution():
    panel = {"issue_time_s": 1270, "observations": [row("DENSITY_B", 1260), row("DENSITY_C_UP", 1200)]}
    missing = deepcopy(panel); missing["observations"][0] = row("DENSITY_B", 1185)
    duplicate = deepcopy(panel); duplicate["observations"].append(row("DENSITY_B", 1260))
    for changed in (missing, duplicate):
        with pytest.raises(ValueError, match="latest-visible"):
            latest_rows(changed)


@pytest.mark.parametrize("field,value", [("left_m", 0), ("segment_index", 2), ("available_at_s", 1267)])
def test_changed_footprint_or_latency_cannot_use_this_physical_bound(field, value):
    observation = row("DENSITY_B", 1260)
    observation[field] = value
    with pytest.raises(ValueError, match="footprint"):
        transported_interval(observation, 1270)


def test_unavailable_density_is_not_current_information():
    with pytest.raises(ValueError, match="availability"):
        transported_interval(row("DENSITY_B", 1260), 1267)
