"""Finite hand-solvable artificial interfaces, without traffic evolution."""

from dataclasses import asdict
import importlib.util
from pathlib import Path
import sys

import pytest

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.point_capacity_interface import solve_point_capacity_riemann


FD = TriangularFundamentalDiagram(2.0, 1.0, 3.0)  # kc=1, C=2.


@pytest.mark.parametrize(
    "left,right,cap,q,traces,kinds,speeds",
    [
        (.25, .5, 2., .5, (.25, .25), ("NONE", "CONTACT"), (None, 2.)),
        (.75, .25, .5, .5, (2.5, .25), ("SHOCK", "NONE"), (-4/7, None)),
        (2., .25, .5, .5, (2.5, .25), ("CONTACT", "NONE"), (-1., None)),
        (.75, 2., 2., 1., (2., 2.), ("SHOCK", "NONE"), (-.4, None)),
        (2., 2.5, 2., .5, (2.5, 2.5), ("CONTACT", "NONE"), (-1., None)),
        (2., .5, 2., 2., (1., 1.), ("CONTACT", "CONTACT"), (-1., 2.)),
        (.5, 2., 0., 0., (3., 0.), ("SHOCK", "SHOCK"), (-.4, .5)),
        (0., .5, 0., 0., (0., 0.), ("NONE", "CONTACT"), (None, 2.)),
        (1.5, 3., 0., 0., (3., 3.), ("CONTACT", "NONE"), (-1., None)),
        (1., 1., 2., 2., (1., 1.), ("NONE", "NONE"), (None, None)),
        (.5, 2., 1., 1., (.5, 2.), ("NONE", "NONE"), (None, None)),
        (2.5, .25, .5, .5, (2.5, .25), ("NONE", "NONE"), (None, None)),
    ],
)
def test_exact_artificial_interfaces(left, right, cap, q, traces, kinds, speeds):
    result = solve_point_capacity_riemann(FD, left, right, cap)
    assert result.flux == q
    assert (result.left_trace, result.right_trace) == pytest.approx(traces)
    for wave, kind, speed in zip((result.left_wave, result.right_wave), kinds, speeds):
        assert wave.kind == kind
        if speed is None:
            assert wave.minimum_speed is wave.maximum_speed is None
        else:
            assert wave.minimum_speed == pytest.approx(speed)
            assert wave.maximum_speed == pytest.approx(speed)


def test_exact_all_limiter_tie_retains_two_original_states():
    result = solve_point_capacity_riemann(FD, .5, 2., 1.)
    assert result.active_limiters == ("DEMAND", "SUPPLY", "POINT_CAPACITY")
    assert not result.point_constraint_active
    assert result.interface_jump_kind == "CLASSICAL_STATIONARY"
    assert result.left_wave.kind == result.right_wave.kind == "NONE"


def test_active_closure_has_nonclassical_stationary_jump():
    result = solve_point_capacity_riemann(FD, .5, 2., 0.)
    assert result.interface_jump_kind == "CONSTRAINED_STATIONARY"
    assert result.point_constraint_active
    # Homogeneous stationary entropy would reject the intended active gate.
    k = 1.
    left_entropy_flux = result.flux - 2.
    right_entropy_flux = -(result.flux - 2.)
    assert right_entropy_flux - left_entropy_flux == 4.
    assert result.left_trace > k > result.right_trace


@pytest.mark.parametrize("capacity", [-1., 2.01, float("nan")])
def test_reachable_invalid_capacity_is_rejected(capacity):
    with pytest.raises(ValueError, match="point_capacity"):
        solve_point_capacity_riemann(FD, .5, 2., capacity)


def _independent_module():
    scripts = Path(__file__).resolve().parents[2] / "scripts"
    sys.path.insert(0, str(scripts))
    spec = importlib.util.spec_from_file_location(
        "point_capacity_independent", scripts / "analyze_t1_point_capacity_interface.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_independent_equations_accept_and_detect_wrong_trace():
    independent = _independent_module()
    config = {
        "fundamental_diagram": {"free_flow_speed": 2., "congestion_wave_speed": 1.,
                                "jam_density": 3.},
        "comparison": {"absolute_flux_tolerance": 1e-10,
                       "absolute_density_tolerance": 1e-10,
                       "absolute_speed_tolerance": 1e-10},
    }
    case = {"case_id": "ARTIFICIAL", "left_density": .75,
            "right_density": .25, "point_capacity": .5}
    row = {"case_id": case["case_id"], **asdict(solve_point_capacity_riemann(FD, .75, .25, .5))}
    row["active_limiters"] = list(row["active_limiters"])
    verified = independent.verify_case(case, row, config)
    assert verified["all_checks_passed"]
    row["left_trace"] = .25
    with pytest.raises(ValueError, match="left_trace"):
        independent.verify_case(case, row, config)


def test_independent_detects_entropy_wrong_side_wave():
    independent = _independent_module()
    config = {
        "fundamental_diagram": {"free_flow_speed": 2., "congestion_wave_speed": 1.,
                                "jam_density": 3.},
        "comparison": {"absolute_flux_tolerance": 1e-10,
                       "absolute_density_tolerance": 1e-10,
                       "absolute_speed_tolerance": 1e-10},
    }
    case = {"case_id": "ARTIFICIAL", "left_density": .75,
            "right_density": .25, "point_capacity": .5}
    row = {"case_id": case["case_id"], **asdict(solve_point_capacity_riemann(FD, .75, .25, .5))}
    row["active_limiters"] = list(row["active_limiters"])
    row["left_wave"]["minimum_speed"] = 1.
    with pytest.raises(ValueError, match="minimum_speed"):
        independent.verify_case(case, row, config)
