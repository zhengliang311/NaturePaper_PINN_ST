"""Literal finite-segment band fixtures, not evolved traffic or real evidence."""

from copy import deepcopy
from fractions import Fraction as Q
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import analyze_t1_continuous_characteristic_bands as independent  # noqa: E402
from analyze_t1_continuous_boundary_evidence import endpoint_certificate  # noqa: E402
from cascade_pinn.physics import continuous_signal_link as core  # noqa: E402
from cascade_pinn.physics import continuous_interface_geometry as geometry  # noqa: E402
from cascade_pinn.physics import continuous_jump_contacts as jumps  # noqa: E402
from cascade_pinn.physics import continuous_characteristic_bands as bands  # noqa: E402

WIDTH = Q(1, 10 ** 12)
ZERO = (Q(0), Q(0), Q(0))


def curve_rows(pieces):
    return [{"start_s": core.time_record(lo, WIDTH), "end_s": core.time_record(hi, WIDTH),
             "global_coefficients": list(map(str, poly))} for lo, hi, poly in pieces]


def fixture(f_pieces, g_pieces, horizon):
    road = core.TriangularLink(Q(10), Q(5), Q(2), Q(7, 10))
    f_rows, g_rows = curve_rows(f_pieces), curve_rows(g_pieces)
    f, g = geometry.parse_curve_records(f_rows), geometry.parse_curve_records(g_rows)
    graph = geometry.build_interface_geometry(road, Q(1, 2), f, g, horizon)
    assert graph["equality_graph_closed"], graph["error"]
    lineage = jumps.build_jump_contact_lineage(road, Q(1, 2), f, g, graph, horizon)
    assert lineage["finite_jump_contacts_closed"], lineage["error"]
    result = bands.build_characteristic_bands(road, Q(1, 2), f, g, graph, lineage, horizon)
    assert result["gradient_characteristic_bands_closed"], result["error"]
    evidence = {"entering_segments": f_rows, "exiting_segments": g_rows}
    base = {"link": {"length_m": "10", "free_flow_speed_m_per_s": "5",
                     "backward_wave_speed_m_per_s": "2", "jam_density_veh_per_m": "7/10"},
            "demand_capacity_fraction": "1/2", "horizon_seconds": str(horizon)}
    config = {"representation": {"maximum_time_enclosure_width_seconds": str(WIDTH),
                                 "maximum_position_enclosure_width_m": "1/1000000000"}}
    return result, lineage, graph, evidence, base, config


def positive_gradient_fixture(horizon=Q(6)):
    f = [(Q(0), horizon, (Q(0), Q(1, 2), Q(0)))]
    g = [(Q(0), Q(3), ZERO),
         (Q(3), min(Q(4), horizon), (Q(9, 4), Q(-3, 2), Q(1, 4)))]
    if horizon > 4:
        g.append((Q(4), horizon, (Q(-7, 4), Q(1, 2), Q(0))))
    return fixture(f, g, horizon)


def receiving_gradient_fixture():
    f = [(Q(0), Q(14), (Q(0), Q(1, 2), Q(0))),
         (Q(14), Q(18), (Q(7), Q(0), Q(0))),
         (Q(18), Q(19), (Q(88), Q(-9), Q(1, 4))),
         (Q(19), Q(24), (Q(-9, 4), Q(1, 2), Q(0)))]
    g = [(Q(0), Q(13), ZERO),
         (Q(13), Q(14), (Q(169, 4), Q(-13, 2), Q(1, 4))),
         (Q(14), Q(24), (Q(-27, 4), Q(1, 2), Q(0)))]
    return fixture(f, g, Q(24))


def read_fixture(values):
    verifier = independent.BandReadout()
    result = independent.analyse_arm(*values, verifier)
    assert all(verifier.checks.values())
    return result


def test_G_affine_density_has_constant_backward_speed_and_complete_graph_clips():
    values = positive_gradient_fixture()
    result = read_fixture(values)
    family = values[0]["families"][0]
    assert family["density_coefficients_in_source_parameter"] == ["29/20", "-1/4", "0"]
    assert family["speed_m_per_s"] == "-2"
    assert result["counts"]["G_gradient_source_families"] == 1
    assert result["counts"]["interface_limited_clips"] > 0
    assert result["variable_speed_rarefaction_fan"] is False
    assert result["full_source_wave_lineage_independently_verified"] is False


def test_F_gamma_identity_has_no_free_band_or_positive_critical_coedge():
    values = receiving_gradient_fixture()
    result = read_fixture(values)
    f_family = values[0]["families"][0]
    assert f_family["source"] == "F"
    assert f_family["actual_interior_band_exists"] is False
    assert f_family["positive_duration_critical_coedge_exists"] is False
    assert f_family["upstream_boundary_patch_ids"]
    assert result["counts"]["F_gamma_zero_gradient_parts"] == 1
    assert result["completed_whole_geometry_reanalysed"] is False
    assert result["completed_finite_contacts_reanalysed"] is False


def test_terminal_eta_is_not_included_in_the_horizon_D_positive_band():
    values = positive_gradient_fixture(Q(9, 2))
    result = read_fixture(values)
    assert result["counts"]["interface_limited_clips"] > 0
    assert result["counts"]["horizon_limited_clips"] == 1
    malformed = list(values)
    malformed[0] = deepcopy(values[0])
    clip = next(c for c in malformed[0]["families"][0]["parts"][0]["clips"] if c["kind"] == "horizon_limited")
    clip["source_eta_domain"]["lower_inclusive"] = True
    with pytest.raises(ValueError, match="gradient_band_exact_parameter_projection"):
        independent.analyse_arm(*malformed, independent.BandReadout())


def test_late_gradient_source_is_entirely_horizon_censored():
    result = read_fixture(positive_gradient_fixture(Q(7, 2)))
    assert result["counts"]["horizon_limited_clips"] == 1
    assert result["counts"].get("interface_limited_clips", 0) == 0


def test_missing_family_and_false_activity_cannot_pass_the_new_catalog():
    values = positive_gradient_fixture()
    malformed = list(values)
    malformed[0] = deepcopy(values[0])
    malformed[0]["families"].clear()
    with pytest.raises(ValueError, match="complete_all_and_only_original_gradient_source_catalog"):
        independent.analyse_arm(*malformed, independent.BandReadout())
    malformed[0] = deepcopy(values[0])
    malformed[0]["families"][0]["actual_interior_band_exists"] = False
    with pytest.raises(ValueError, match="G_gradient_parallel_congested_family"):
        independent.analyse_arm(*malformed, independent.BandReadout())


def test_density_or_nonzero_gamma_is_not_repaired_by_a_tolerance():
    values = receiving_gradient_fixture()
    malformed = list(values)
    malformed[0] = deepcopy(values[0])
    malformed[0]["families"][0]["parts"][0]["gamma_coefficients"][0] = "1/100000000000000000000"
    with pytest.raises(ValueError, match="gradient_delayed_source_and_margin_polynomial"):
        independent.analyse_arm(*malformed, independent.BandReadout())
    malformed[0] = deepcopy(values[0])
    malformed[0]["families"][1]["density_coefficients_in_source_parameter"][0] = "0"
    with pytest.raises(ValueError, match="gradient_affine_density_and_fixed_characteristic_speed"):
        independent.analyse_arm(*malformed, independent.BandReadout())


def test_double_lambda_root_excludes_one_source_characteristic_not_a_jump_wave():
    f = [(Q(0), Q(6), (Q(0), Q(1, 2), Q(0)))]
    g = [(Q(0), Q(2), ZERO),
         (Q(2), Q(3), (Q(-31, 32), Q(31, 64), Q(0))),
         (Q(3), Q(5), (Q(-5, 4), Q(5, 8), Q(-1, 64))),
         (Q(5), Q(6), (Q(-65, 64), Q(1, 2), Q(0)))]
    values = fixture(f, g, Q(6))
    result = read_fixture(values)
    family = values[0]["families"][0]
    verifier = independent.BandReadout()
    assert verifier.endpoint(family["zero_length_boundary_parameters"][0], WIDTH) == independent.Endpoint.rational(4)
    assert len(family["parts"]) == 2
    assert family["parts"][1]["source_domain"]["lower_inclusive"] is False
    assert result["counts"]["G_positive_gradient_parts"] == 2


def test_exact_zero_lambda_gradient_and_prearrival_violation_in_literal_subpieces():
    endpoint = independent.Endpoint.rational
    # Local polynomial identity, not a full evolved constant-demand history.
    f = SimpleNamespace(pieces=[(endpoint(0), endpoint(30), (Q(7), Q(0), Q(1, 100)))], starts=[endpoint(0)])
    gp = (Q(176, 25), Q(-1, 25), Q(1, 100))  # F(eta-2)
    g = SimpleNamespace(pieces=[(endpoint(20), endpoint(21), gp)], starts=[endpoint(20)])
    parts, zeros = independent.margin_parts("G", 0, {"F": f, "G": g}, (Q(10), Q(5), Q(2), Q(1)),
                                          Q(7, 10), independent.BandReadout())
    assert parts[0]["poly"] == ZERO
    assert parts[0]["activity"] == "zero_length_boundary_family"
    assert zeros == []
    early = SimpleNamespace(pieces=[(endpoint(1), endpoint(2), (Q(0), Q(0), Q(1, 100)))], starts=[endpoint(1)])
    with pytest.raises(ValueError, match="G_gradient_no_prearrival_source"):
        independent.margin_parts("G", 0, {"F": f, "G": early}, (Q(10), Q(5), Q(2), Q(1)),
                                 Q(7, 10), independent.BandReadout())


def test_per_arm_object_budget_does_not_count_previous_arm_records_twice():
    values = positive_gradient_fixture()
    verifier = independent.BandReadout()
    verifier.part_count = verifier.clip_count = 19999
    result = independent.analyse_arm(*values, verifier)
    assert result["gradient_characteristic_bands_independently_verified"] is True


def test_independent_reader_has_no_builder_or_solver_import():
    import ast
    tree = ast.parse((ROOT / "scripts/analyze_t1_continuous_characteristic_bands.py").read_text(encoding="utf-8"))
    imports = [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    assert not any(x and ("cascade_pinn" in x or "continuous_signal_link" in x or "continuous_characteristic_bands" in x)
                   for x in imports)
