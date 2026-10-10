"""Artificial finite records only; no actual traffic evidence or neural training."""
from fractions import Fraction as Q
import json
import math
from pathlib import Path

import pytest

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics import neural_density_readout as readout


def event(**changes):
    result = {"candidate_id": "TRAIN_00", "role": "train",
              "status": "SERIAL_BOUNDARIES_CLOSED", "parameters": {"a0": "1/2"}}
    result.update(changes)
    return result


def test_first_training_event_stops_before_forbidden_tail(tmp_path, monkeypatch):
    path = tmp_path / "artificial-dataset.json"
    path.write_text('{"scope":"ARTIFICIAL","events":[' + json.dumps(event())
                    + ', THIS_TUNE_OBJECT_MUST_NOT_BE_DECODED' + "x" * 20000, encoding="utf-8")
    original_open, reads = Path.open, []

    class ReadOnce:
        def __init__(self, stream):
            self.stream = stream
        def __enter__(self):
            return self
        def __exit__(self, *_):
            self.stream.close()
        def read(self, size):
            reads.append(size)
            if len(reads) > 1:
                raise AssertionError("first complete event must stop subsequent chunk reads")
            return self.stream.read(size)

    monkeypatch.setattr(Path, "open", lambda p, *a, **kw: ReadOnce(original_open(p, *a, **kw)))
    assert readout.load_first_training_reference(path) == event()
    assert reads == [4096]


@pytest.mark.parametrize("changes", [{"candidate_id": "TUNE_00"}, {"role": "tune"},
                                      {"status": "UNRESOLVED"}])
def test_first_training_selection_rejects_different_or_incomplete_event(tmp_path, changes):
    path = tmp_path / "artificial-dataset.json"
    path.write_text(json.dumps({"events": [event(**changes)]}), encoding="utf-8")
    with pytest.raises(ValueError, match="completed TRAIN_00"):
        readout.load_first_training_reference(path)


def test_first_event_chunk_spanning_and_prefix_budget(tmp_path, monkeypatch):
    path = tmp_path / "artificial-dataset.json"
    record = event(parameters={"artificial_padding": "x" * 5000})
    path.write_text(json.dumps({"scope": "ARTIFICIAL", "events": [record]}), encoding="utf-8")
    assert readout.load_first_training_reference(path) == record
    assert readout.PREFIX_LIMIT_BYTES == 16 * 1024 * 1024
    monkeypatch.setattr(readout, "PREFIX_LIMIT_BYTES", 4096)
    with pytest.raises(ValueError, match="prefix budget"):
        readout.load_first_training_reference(path)


def test_reference_cell_mean_from_artificial_affine_counts():
    # A constant free flow after its initial empty-road arrival, no reference solve.
    curve = [{"start_s": "0", "end_s": "10", "initial_count_veh": "0", "rate_veh_per_s": "1/10"}]
    zero = [{**curve[0], "rate_veh_per_s": "0"}]
    base = {"computational_links": [{"length_m": "10"}], "fundamental_diagram": {
        "free_flow_speed_m_per_s": "2", "backward_wave_speed_m_per_s": "1",
        "jam_density_veh_per_m": "1"}}
    reference = {"boundaries": [curve, zero]}
    assert readout.exact_cell_mean_density(reference, 0, 3, 0, 4, base) == pytest.approx(.05)
    assert readout.exact_cell_mean_density(reference, 0, 1, 0, 4, base) == pytest.approx(.025)
    with pytest.raises(ValueError, match="positive physical width"):
        readout.exact_cell_mean_density(reference, 0, 1, 4, 0, base)


def test_independent_vehicle_balance_and_wrong_outflow():
    inputs = {"start_density": [.02, .02], "end_density": [.03, .03],
              "space_weights": [125., 125.], "left_flux": [.2, .2],
              "right_flux": [.1, .1], "time_weights": [12.5, 12.5]}
    assert readout.independent_mass_residual(**inputs) == pytest.approx(0., abs=1e-14)
    inputs["right_flux"] = [.2, .2]
    assert readout.independent_mass_residual(**inputs) == pytest.approx(2.5)


def test_independent_mass_rejects_mismatched_quadrature():
    with pytest.raises(ValueError, match="quadrature"):
        readout.independent_mass_residual(start_density=[0], end_density=[0, 0],
            space_weights=[1], left_flux=[0], right_flux=[0], time_weights=[1])


def test_compact_entropy_integral_sign_for_artificial_stationary_jump():
    fd = TriangularFundamentalDiagram(1., 1., 1.)
    # Symmetric compact test's spatial derivative at +/- interior samples.
    arguments = {"k": .5, "test_function": [.5, .5], "test_time_derivative": [0., 0.],
                 "test_space_derivative": [1., -1.], "area_weights": [.5, .5],
                 "boundary_test_values": [0., 0., 0., 0.]}
    assert readout.independent_entropy_integral(fd, density=[.25, .75], **arguments) == pytest.approx(.25)
    assert readout.independent_entropy_integral(fd, density=[.75, .25], **arguments) == pytest.approx(-.25)


def test_canonical_germ_reports_valid_constraint_and_wrong_trace():
    fd = TriangularFundamentalDiagram(125 / 9, 25 / 6, 3 / 20)
    capacity = .1
    left, right = fd.jam_density - capacity / fd.congestion_wave_speed, capacity / fd.free_flow_speed
    result = readout.interface_trace_readout(fd, left, right, capacity)
    assert result["point_constraint_active"]
    for key in ("left_flux_residual_veh_per_s", "right_flux_residual_veh_per_s",
                "left_germ_density_residual_veh_per_m", "right_germ_density_residual_veh_per_m"):
        assert result[key] == pytest.approx(0., abs=1e-14)
    wrong = readout.interface_trace_readout(fd, .01, .01, capacity)
    assert wrong["left_germ_density_residual_veh_per_m"] != 0.
    assert wrong["left_flux_residual_veh_per_s"] > 0.


def test_source_and_sink_road_trace_only():
    fd = TriangularFundamentalDiagram(125 / 9, 25 / 6, 3 / 20)
    demand = 75 / 416
    source = readout.external_trace_readout(fd, demand / fd.free_flow_speed, "SOURCE", demand)
    sink = readout.external_trace_readout(fd, .01, "SINK", fd.capacity)
    assert source["flux_residual_veh_per_s"] == pytest.approx(0.)
    assert source["germ_density_residual_veh_per_m"] == pytest.approx(0.)
    assert sink["flux_residual_veh_per_s"] == pytest.approx(0.)
    assert sink["germ_density_residual_veh_per_m"] == pytest.approx(0.)
    wrong_sink = readout.external_trace_readout(fd, .14, "SINK", fd.capacity)
    assert wrong_sink["germ_density_residual_veh_per_m"] > 0.


def test_global_startup_mask_cannot_represent_immediate_source_trace():
    # Finite mathematical obstruction only, not a measured traffic result.
    free_trace = Q(75, 416) / Q(125, 9)
    assert free_trace == Q(27, 2080)
    assert free_trace / Q(3, 20) == Q(9, 104)
    first_representable_time = 60. * math.log(104. / 95.)
    assert 5.4 < first_representable_time < 5.5
    assert .15 * (1. - math.exp(-first_representable_time / 120.)) < float(free_trace)
