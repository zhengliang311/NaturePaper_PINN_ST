"""Artificial finite polynomial pieces; no real evidence or traffic solver."""

import importlib.util
from fractions import Fraction as Q
from pathlib import Path
import sys
from types import ModuleType


DIRECTORY = Path(__file__).parents[2] / "src" / "cascade_pinn" / "physics"
PACKAGE = "continuous_characteristic_bands_static_package"
package = ModuleType(PACKAGE)
package.__path__ = [str(DIRECTORY)]
sys.modules[PACKAGE] = package


def load(stem):
    name = f"{PACKAGE}.{stem}"
    spec = importlib.util.spec_from_file_location(name, DIRECTORY / f"{stem}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


core = load("continuous_signal_link")
geom = load("continuous_interface_geometry")
jump = load("continuous_jump_contacts")
bands = load("continuous_characteristic_bands")
P = core.Polynomial
LINK = core.TriangularLink(Q(500), Q(125, 9), Q(25, 6), Q(3, 20))
C, D = LINK.capacity, LINK.capacity * Q(3, 8)


def curve(pieces):
    result = core.Curve()
    for lo, hi, poly in pieces:
        result.append(core.Segment(Q(lo), Q(hi), poly))
    return result


def run(f, g, horizon, **kwargs):
    graph = geom.build_interface_geometry(LINK, D, f, g, Q(horizon))
    assert graph["equality_graph_closed"], graph["error"]
    contacts = jump.build_jump_contact_lineage(LINK, D, f, g, graph, Q(horizon))
    assert contacts["finite_jump_contacts_closed"], contacts["error"]
    return bands.build_characteristic_bands(LINK, D, f, g, graph, contacts, Q(horizon), **kwargs), graph


def gradient_release(horizon=100):
    f = curve([(0, horizon, P(Q(0), D))])
    kappa = D / 100
    g = curve([(0, 60, P()), (60, horizon, P(3600 * kappa, -120 * kappa, kappa))])
    return f, g


def matching_receiving_gradient():
    kappa = D / 40
    f = curve([(0, 416, P(Q(0), D)), (416, 420, P(75)),
               (420, 440, P(75 + 420 ** 2 * kappa, -840 * kappa, kappa)),
               (440, 460, P(75 - 430 * D, D))])
    g = curve([(0, 300, P()), (300, 320, P(300 ** 2 * kappa, -600 * kappa, kappa)),
               (320, 460, P(-310 * D, D))])
    return f, g


def test_all_quadratic_sources_selected_and_no_constant_family_grid():
    result, _ = run(*matching_receiving_gradient(), 460)
    assert result["gradient_characteristic_bands_closed"], result["error"]
    assert [(f["source"], f["source_segment_index"]) for f in result["families"]] == [("F", 2), ("G", 1)]
    assert result["counts"]["F_quadratic_source_families"] == result["counts"]["G_quadratic_source_families"] == 1
    assert not result["full_source_wave_lineage_closed"]


def test_zero_receiving_margin_has_empty_free_band_and_complete_upstream_links():
    result, graph = run(*matching_receiving_gradient(), 460)
    family = result["families"][0]
    assert family["kind"] == "inactive_free_characteristic_family"
    assert family["actual_interior_band_exists"] is False
    assert family["positive_duration_critical_coedge_exists"] is False
    assert family["parts"][0]["gamma_coefficients"] == ["0", "0", "0"]
    assert family["upstream_boundary_patch_ids"]
    for index in family["upstream_boundary_patch_ids"]:
        assert graph["patches"][index]["location"] == "upstream_boundary"
        assert graph["patches"][index]["entering_source_segment_index"] == 2
    assert Q(family["speed_m_per_s"]) == LINK.free_speed_mps


def test_G_affine_density_and_parallel_speed_are_retained():
    result, _ = run(*gradient_release(), 100)
    assert result["gradient_characteristic_bands_closed"], result["error"]
    family = result["families"][0]
    assert family["kind"] == "parallel_congested_characteristic_family"
    assert Q(family["speed_m_per_s"]) == -LINK.backward_speed_mps
    density = P(*(Q(x) for x in family["density_coefficients_in_source_parameter"]))
    g = P(*(Q(x) for x in family["cumulative_coefficients"]))
    assert density == P(LINK.jam_density_vehpm) - g.derivative().scale(1 / LINK.backward_speed_mps)


def test_horizon_clip_excludes_terminal_eta_but_interface_keeps_it():
    result, graph = run(*gradient_release(), 100)
    clips = result["families"][0]["parts"][0]["clips"]
    assert clips[-1]["kind"] == "horizon_limited"
    assert clips[-1]["source_eta_domain"]["lower"] == {"kind": "graph_node", "node_id": len(graph["patches"])}
    assert clips[-1]["source_eta_domain"]["lower_inclusive"] is False
    assert clips[-1]["tau_upper_inclusive"] is True
    assert clips[-2]["kind"] == "interface_limited"
    assert clips[-2]["source_eta_domain"]["upper_inclusive"] is True
    assert clips[-2]["tau_upper_inclusive"] is False
    assert all(c["physical_domain"]["strict_D_positive"] and c["physical_domain"]["strict_space"] for c in clips)


def test_terminal_G_source_cut_retains_right_trace_singleton_fibre():
    horizon = Q(924, 13)
    result, graph = run(*gradient_release(horizon), horizon)
    assert result["gradient_characteristic_bands_closed"], result["error"]
    clips = result["families"][0]["parts"][0]["clips"]
    singleton, tail = clips
    assert singleton["source_endpoint_trace"] == "right"
    assert singleton["parameter_dimension"] == 0
    assert singleton["source_eta_domain"]["lower_inclusive"] is True
    assert singleton["source_eta_domain"]["upper_inclusive"] is True
    assert singleton["graph_patch_id"] == graph["patches"][-1]["patch_id"]
    assert tail["kind"] == "horizon_limited" and tail["source_eta_domain"]["lower_inclusive"] is False


def test_zero_lambda_source_origin_is_not_in_positive_parameter_band():
    kappa = D / 1000
    f = curve([(0, 100, P(Q(0), D))])
    g = curve([(0, 36, P()), (36, 100, P(-36 * D - 1296 * kappa, D + 72 * kappa, -kappa))])
    result, _ = run(f, g, 100)
    assert result["gradient_characteristic_bands_closed"], result["error"]
    family = result["families"][0]
    assert family["parts"][0]["source_domain"]["lower_inclusive"] is False
    assert [geom._endpoint(x) for x in family["zero_length_boundary_parameters"]] == [Q(36)]


def test_double_lambda_root_preserved_without_density_threshold():
    kappa = D / 100
    f = curve([(0, 140, P(Q(0), D))])
    middle = P(-36 * D - 6400 * kappa, D + 160 * kappa, -kappa)
    after = P(middle.value(Q(100)) - Q(3, 5) * D * 100, Q(3, 5) * D)
    g = curve([(0, 40, P()), (40, 60, P(-40 * D, D)), (60, 100, middle), (100, 140, after)])
    result, _ = run(f, g, 140)
    assert result["gradient_characteristic_bands_closed"], result["error"]
    family = result["families"][0]
    assert len(family["parts"]) == 2
    assert [geom._endpoint(x) for x in family["zero_length_boundary_parameters"]] == [Q(80)]
    assert family["parts"][0]["source_domain"]["upper_inclusive"] is False
    assert family["parts"][1]["source_domain"]["lower_inclusive"] is False


def test_nonzero_gamma_counterexample_keeps_partial_family_and_stops():
    f = curve([(0, 100, P(Q(0), Q(0), D / 1000))])
    g = curve([(0, 100, P())])
    result, _ = run(f, g, 100)
    assert result["status"] == "UNRESOLVED"
    assert not result["gradient_characteristic_bands_closed"]
    assert not result["full_source_wave_lineage_closed"]
    assert len(result["families"]) == len(result["counterexamples"]) == 1
    assert result["counterexamples"][0]["gamma_coefficients"] != ["0", "0", "0"]


def test_budget_stop_preserves_prepared_family():
    result, _ = run(*gradient_release(), 100, max_events=1)
    assert result["status"] == "UNRESOLVED"
    assert "budget exhausted" in result["error"]
    assert len(result["families"]) == 1
    assert result["budget"]["analytic_events"] == 1


def test_prearrival_quadratic_G_is_not_silently_trimmed():
    family = {"family_id": 0, "source": "G", "source_segment_index": 0}
    g = curve([(0, 100, P(Q(0), Q(0), D / 1000))])
    result = {"counterexamples": []}
    try:
        bands._g_family(family, result, None, g, None, LINK, Q(100), Q(1, 10 ** 12),
                        Q(1, 10 ** 9), core.EventBudget(20000, 60))
    except core.UnclosedReference as error:
        assert "pre-arrival" in str(error)
    else:
        raise AssertionError("pre-arrival quadratic source must be retained as an unresolved input")
    assert len(result["counterexamples"]) == 1
