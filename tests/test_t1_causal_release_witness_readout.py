"""Hand-set arithmetic only: no retained evidence or traffic evolution."""
from fractions import Fraction as Q
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze_t1_causal_release_witness as reader


def designs():
    def read(name):
        return json.loads((ROOT / "configs/physics" / name).read_text(encoding="utf-8"))
    return (read("t1_causal_release_witness_development_design.json"),
            read("t1_two_signal_finite_measurement_development_design.json"),
            read("t1_two_signal_internal_supply_loss_development_design.json"))


def linear(rate):
    return SimpleNamespace(starts=[Q(0)], value=lambda t: Q(rate) * max(Q(t), Q(0)),
                           rate=lambda t: Q(rate) if t >= 0 else Q(0))


def test_available_clocks_keep_original_23_and_37_records():
    config, measurement, _base = designs()
    counts, combined = [reader.available_schedule(measurement, "1470", design)
                        for design in config["comparison"]["design_ids"]]
    assert (len(counts), len(combined)) == (23, 37)
    latest = {channel: max(Q(row["observed_at_s"]) for row in combined if row["channel_id"] == channel)
              for channel in ("COUNT_J1", "COUNT_J2", "COUNT_SINK", "DENSITY_B", "DENSITY_C_UP")}
    assert latest == {"COUNT_J1": Q(1440), "COUNT_J2": Q(1455), "COUNT_SINK": Q(1395),
                      "DENSITY_B": Q(1410), "DENSITY_C_UP": Q(1425)}
    assert all(Q(row["available_at_s"]) <= 1470 for row in combined)


def test_rational_count_equality_precedes_float_conversion():
    _config, _measurement, base = designs()
    row = [{"kind": "COUNT_INCREMENT", "node_index": 1, "observed_at_s": "1", "interval_start_s": "0"}]
    first = reader.exact_observations([linear(1)] * 5, row, base)
    second = reader.exact_observations([linear(1 + Q(1, 10**30))] * 5, row, base)
    assert first != second and list(map(float, first)) == list(map(float, second))


def test_hand_free_density_integral_has_scientific_units():
    _config, _measurement, base = designs()
    v, _w, _jam, _capacity, demand, lengths = reader.physics(base)
    curves = [linear(demand) for _ in range(5)]
    curves[3] = SimpleNamespace(value=lambda t: demand * max(Q(0), Q(t) - lengths[2] / v))
    row = [{"kind": "SPATIAL_MEAN_DENSITY", "segment_index": 2,
            "left_m": "75", "right_m": "100", "observed_at_s": "100"}]
    assert reader.exact_observations(curves, row, base) == [demand / v]


def test_ctm_literal_observation_equality_does_not_use_tolerance():
    data = {"time_s": np.array([0., 15.]), "node_cumulative_veh": np.zeros((2, 5)),
            "segment_cell_offsets": np.array([0, 2]), "dx_m": np.array(6.25),
            "step_density_veh_per_m": np.array([[0., 0.], [.1, .15]])}
    data["node_cumulative_veh"][1, 1] = 1.
    rows = [{"kind": "COUNT_INCREMENT", "node_index": 1, "observed_at_s": "15", "interval_start_s": "0"},
            {"kind": "SPATIAL_MEAN_DENSITY", "segment_index": 0, "observed_at_s": "15",
             "left_m": "0", "right_m": "25/2"}]
    old = reader.ctm_observations(data, rows)
    changed = {key: value.copy() for key, value in data.items()}
    changed["node_cumulative_veh"][1, 1] = np.nextafter(1., 2.)
    new = reader.ctm_observations(changed, rows)
    assert np.array_equal(old, old.copy()) and not np.array_equal(old, new)


def test_nearest_footprint_cell_dependency_arrives_at_1425_25():
    # One-step nearest-neighbour Godunov dependence, not a simulated trajectory.
    length, dx, dt, release = Q(125), Q(25, 4), Q(1, 4), Q(1424)
    last_cell = int(length / dx) - 1
    nearest_footprint_cell = int(Q(100) / dx) - 1
    required_updates = last_cell - nearest_footprint_cell + 1
    assert (last_cell, nearest_footprint_cell, required_updates) == (19, 15, 5)
    assert release + required_updates * dt == Q(5701, 4)
    assert int((Q(1425) - release) / dt) == 4 < required_updates


def test_hand_current_green_opportunity_and_two_density_traces():
    _config, _measurement, base = designs()
    v, _w, jam, capacity, _demand, _lengths = reader.physics(base)
    record = {"intervals": [{"start_s": "1458", "end_s": "1470"}]}
    closed = [linear(0) for _ in range(5)]
    released = [linear(capacity) for _ in range(5)]
    def state(curves, *_args):
        return ([Q(1)] * 4, [Q(0)] * 4, [capacity] * 4,
                [capacity, capacity, Q(0) if curves is closed else capacity, capacity], [], [])
    with patch.object(reader, "margin_state", side_effect=state):
        old = reader.continuous_window(record, closed, base, Q(1458), Q(1470))
        new = reader.continuous_window(record, released, base, Q(1458), Q(1470))
    assert old["unserved_sending_opportunity_veh"] == "75/13"
    assert new["unserved_sending_opportunity_veh"] == "0"
    assert old["full_capacity_blockage_throughout_window"]
    assert new["capacity_service_without_receiving_loss_throughout_window"]
    assert Q(old["pieces"][0]["downstream_right_density_veh_per_m"]) == jam
    assert Q(new["pieces"][0]["downstream_right_density_veh_per_m"]) == capacity / v


def test_negative_scientific_witness_is_completed_readout_not_physics_failure():
    config, measurement, base = designs()
    curves = [linear(0) for _ in range(5)]
    record = {"boundaries": [[] for _ in range(5)], "elapsed_seconds": 0., "analytic_event_count": 1}
    grid = {"complete": True, "error": None, "elapsed_seconds": 0., "step_count": 1, "cell_count": 1}
    verified = []
    def new_reference(_record, design, arm, _check):
        verified.append((design["horizon_seconds"], arm,
                         next(row for row in design["arms"] if row["arm_id"] == arm)["capacity_stages"]))
        return {"curves": curves, "summary": {"all_new_physical_checks_passed": True}}
    def window(_record, current, *_args):
        return {"window_s": ["1458", "1470"], "unserved_sending_opportunity_veh": "0",
                "positive_receiving_loss_duration_s": "0", "pieces": [],
                "full_capacity_blockage_throughout_window": False,
                "capacity_service_without_receiving_loss_throughout_window": True}
    with patch.object(reader, "AffineCurve", side_effect=lambda *_args: linear(0)), \
         patch.object(reader, "verify_reference_arm", side_effect=new_reference), \
         patch.object(reader, "verify_new_ctm", return_value={"step_count": 1, "cell_count": 1}), \
         patch.object(reader, "exact_observations", side_effect=lambda _curves, rows, _base: [Q(0)] * len(rows)), \
         patch.object(reader, "ctm_observations", side_effect=lambda _data, rows: np.zeros(len(rows))), \
         patch.object(reader, "continuous_window", side_effect=window), \
         patch.object(reader, "ctm_window", return_value={"step_readout": [], "finite_sharp_front_category_certified": False}):
        summary, source = reader.analyse_witness(config, measurement, base, record, record, {}, {}, grid)
    assert verified == [("1500", "EVENT_INTERNAL_CLOSURE", config["arm"]["capacity_stages"])]
    assert summary["all_requested_checks_passed"] and not summary["continuous_witness_established"]
    assert summary["scientific_status"] == "WITNESS_UNRESOLVED"
    assert source["release"]["backward_release_arrival_s"] is None
    assert all(not key.endswith(("_verified", "_supported", "_certified")) for key in source["release"])
    assert not source["fine_ctm_closed_window"].get("finite_sharp_front_category_certified")
