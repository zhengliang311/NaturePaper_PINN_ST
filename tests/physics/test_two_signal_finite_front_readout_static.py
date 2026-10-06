"""Handwritten finite source pieces and tiny arrays; no actual evidence readout."""

import importlib.util
import json
from fractions import Fraction as Q
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("finite_front_readout_static", ROOT / "scripts/analyze_t1_two_signal_finite_front_readout.py")
reader = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reader)
DESIGN = json.loads((ROOT / "configs/physics/t1_two_signal_finite_front_readout_design.json").read_text(encoding="utf-8"))
FAMILIES = {row["family_id"]: row for row in DESIGN["front_families"]}
FD = DESIGN["fundamental_diagram"]


def piece(start, end, initial, rate):
    return {"start_s": str(start), "end_s": str(end), "initial_count_veh": str(initial), "rate_veh_per_s": str(rate)}


def artificial_source_curves(link, exit_rate=Q(0), inlet_rate=Q(25, 52)):
    # Prescribed local pieces, not a trajectory from the registered initial state.
    if link == "C_UP":
        index, cutoff, count, end = 2, Q(1278), Q(1125, 104), Q(1300)
    else:
        index, cutoff, count, end = 1, Q(1500), Q(3675, 104), Q(1550)
    f = reader.RecordedCurve([piece(Q(1200), cutoff, count, Q(0)),
                              piece(cutoff, end, count, inlet_rate)])
    g = reader.RecordedCurve([piece(Q(1200), end, Q(0), exit_rate)])
    curves = [None] * 5
    curves[index], curves[index + 1] = f, g
    return curves


@pytest.mark.parametrize("profile_id,position", [
    ("C_UP_STATIONARY_1270", Q(1375, 26)), ("B_STATIONARY_1490", Q(375, 26)),
    ("C_UP_MOVING_1282", Q(625, 12)), ("B_MOVING_1502", Q(125, 12))])
def test_handwritten_local_profiles_certify_actual_source_equality_and_states(profile_id, position):
    descriptor = next(row for row in DESIGN["profiles"] if row["profile_id"] == profile_id)
    certificate = reader.certify_profile(artificial_source_curves(descriptor["link_id"]),
                                         descriptor, FAMILIES[descriptor["family_id"]], FD)
    assert Q(certificate["position_m"]) == position
    assert certificate["unique_finite_front_certified"]
    assert Q(certificate["minimum_D_x"]) >= Q(3, 26)


def test_nonconstant_g_source_does_not_certify_a_finite_front():
    descriptor = next(row for row in DESIGN["profiles"] if row["profile_id"] == "B_MOVING_1502")
    with pytest.raises(ValueError, match="G history is not constant"):
        reader.certify_profile(artificial_source_curves("B", Q(1, 10)), descriptor,
                               FAMILIES[descriptor["family_id"]], FD)


def test_wrong_f_source_is_not_repaired_with_a_different_position():
    descriptor = next(row for row in DESIGN["profiles"] if row["profile_id"] == "C_UP_MOVING_1282")
    with pytest.raises(ValueError, match="actual source equality"):
        reader.certify_profile(artificial_source_curves("C_UP", inlet_rate=Q(1, 4)), descriptor,
                               FAMILIES[descriptor["family_id"]], FD)


def test_initial_empty_causal_region_cannot_use_a_formal_two_branch_root():
    descriptor = dict(DESIGN["profiles"][0], time_s="10")
    with pytest.raises(ValueError, match="open physical interval"):
        reader.certify_profile(artificial_source_curves("C_UP"), descriptor,
                               FAMILIES[descriptor["family_id"]], FD)


def test_one_true_upcross_is_linearly_interpolated_inside_actual_centres():
    result = reader.cell_centre_upcross([1., 3., 5.], [0., .1, .15], .075)
    assert result == {"status": "RESOLVED", "reason": None, "position_m": 2.5}


def test_exact_centre_crossing_is_unique_not_double_counted():
    result = reader.cell_centre_upcross([1., 3., 5.], [0., .075, .15], .075)
    assert result["status"] == "RESOLVED" and result["position_m"] == 3.


def test_missing_bracket_does_not_add_boundary_density():
    result = reader.cell_centre_upcross([12.5, 37.5], [.1, .15], float(Q(6, 65)))
    assert result["status"] == "UNRESOLVED" and result["position_m"] is None
    assert result["reason"] == "NO_TRUE_CENTRE_BRACKET"


def test_exact_tangency_is_not_an_upward_crossing():
    result = reader.cell_centre_upcross([1., 3., 5.], [0., .075, 0.], .075)
    assert result["status"] == "UNRESOLVED"


def test_multiple_upcrosses_do_not_select_the_nearest_one():
    result = reader.cell_centre_upcross([1., 3., 5., 7.], [0., .15, 0., .15], .075)
    assert result["status"] == "UNRESOLVED" and result["reason"] == "MULTIPLE_TRUE_UPCROSSES"


def test_halfheight_plateau_is_not_a_unique_position():
    result = reader.cell_centre_upcross([1., 3., 5., 7.], [0., .075, .075, .15], .075)
    assert result["status"] == "UNRESOLVED" and result["reason"] == "HALF_HEIGHT_PLATEAU"


def test_continuous_profile_l1_does_not_hide_error_by_projecting_the_reference():
    assert reader.continuous_profile_l1(np.array([.5]), 2., 1., 0., 1.) == 1.
    projected_cell_mean_error = 2. * abs(.5 - .5)
    assert projected_cell_mean_error == 0.


def test_speed_requires_both_fixed_profiles_and_keeps_unresolved():
    pairs = [{"link_id": "B", "profile_ids": ["first", "second"], "reference_speed_m_per_s": "-25/6"}]
    rows = [{"profile_id": "first", "grid_id": "g", "time_s": 1., "position_status": "RESOLVED", "numerical_position_m": 10.},
            {"profile_id": "second", "grid_id": "g", "time_s": 2., "position_status": "UNRESOLVED", "numerical_position_m": None}]
    result = reader.speed_readouts(rows, pairs, ["g"])[0]
    assert result["status"] == "UNRESOLVED" and result["speed_m_per_s"] is None


def test_fixed_profile_and_speed_denominators_are_not_success_selected():
    assert len(DESIGN["profiles"]) == 18 and len(DESIGN["grids"]) == 3
    assert len(DESIGN["speed_pairs"]) == 2
    b_times = [row["time_s"] for row in DESIGN["profiles"] if row["link_id"] == "B" and row["front_kind"] == "moving"]
    assert b_times == ["1502", "1503", "1504"]

