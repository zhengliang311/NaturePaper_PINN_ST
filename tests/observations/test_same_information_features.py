"""Artificial panels only: no traffic evolution or server evidence."""
from copy import deepcopy
import json
from pathlib import Path

import numpy as np
import pytest

from cascade_pinn.observations.finite_supply_measurement import _phase_history
from cascade_pinn.observations.same_information_features import build_feature_schema, encode_visible_panel


def fixture():
    base = {"fundamental_diagram": {"capacity_veh_per_s": "1/2", "jam_density_veh_per_m": "3/20"},
            "signals": {"cycle_seconds": "60", "phase_durations_seconds": ["26", "34"],
                        "movement_service_factors": ["1", "0"]},
            "nodes": [{"node_id": "J1", "offset_seconds": "0"}, {"node_id": "J2", "offset_seconds": "18"}]}
    population = {"issue_times_s": ["65", "75", "95"], "synthetic_report": {
        "observed_at_s": "10", "available_at_s": "20", "location": "I", "severity": "UNKNOWN"},
        "observations": {"start_s": "0", "interval_s": "15", "temporal_retention_every_n": 5,
        "counts": [{"id": f"C{i}", "node_index": i, "retain_remainder": i, "available_delay_s": "5"} for i in range(3)],
        "densities": [{"id": f"D{i}", "segment_index": i, "left_m": "0", "right_m": "25",
                       "retain_remainder": i + 3, "available_delay_s": "8"} for i in range(2)],
        "designs": ["BOUNDARY_COUNTS", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES"]}}
    schema = build_feature_schema(population, base)
    panel = {"issue_time_s": 95., "design_id": "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES",
             "report": deepcopy(schema["report"]), "known_fixed_timing_plan": deepcopy(schema["known_fixed_timing_plan"]),
             "phase_history": _phase_history(base, 0., 90.), "observations": [
                 {**{k: v for k, v in s.items() if k != "value_scale"}, "value": 0., "revised_at_s": None}
                 for s in schema["observation_slots"] if s["available_at_s"] <= 95.]}
    return schema, panel, base


def test_values_masks_and_every_visible_record_are_preserved():
    schema, panel, _ = fixture()
    vector = encode_visible_panel(panel, schema)
    assert len(vector) == len(schema["feature_names"])
    assert sum(vector[i] for i, n in enumerate(schema["feature_names"]) if n.endswith(":mask") and n.startswith("observation:")) == len(panel["observations"])
    altered = deepcopy(panel); altered["observations"].pop(0)
    assert not np.array_equal(vector, encode_visible_panel(altered, schema))
    for issue in schema["issues"]:
        # Different issue-clipped final phase intervals all have declared slots.
        later = deepcopy(panel); later["issue_time_s"] = issue
        later["observations"] = [r for r in later["observations"] if r["available_at_s"] <= issue]
        later["phase_history"] = _phase_history(fixture()[2], 0., issue - 5.)
        assert np.isfinite(encode_visible_panel(later, schema)).all()


@pytest.mark.parametrize("kind,clock", [("observations", "observed_at_s"), ("observations", "available_at_s"),
                                       ("observations", "revised_at_s"), ("phase_history", "available_at_s")])
def test_future_clocks_are_rejected(kind, clock):
    schema, panel, _ = fixture(); panel[kind][0][clock] = 96.
    with pytest.raises(ValueError, match="future"):
        encode_visible_panel(panel, schema)


def test_labels_roles_duplicates_and_count_only_visibility():
    schema, panel, _ = fixture(); original = encode_visible_panel(panel, schema)
    panel.update(event_id="UNSEEN", role="test", evaluation_truth={"severity": [1.]})
    assert np.array_equal(original, encode_visible_panel(panel, schema))
    panel["design_id"] = "BOUNDARY_COUNTS"
    with pytest.raises(ValueError, match="density"):
        encode_visible_panel(panel, schema)
    panel["observations"] = [r for r in panel["observations"] if r["kind"] == "COUNT_INCREMENT"]
    encode_visible_panel(panel, schema)
    panel["observations"].append(deepcopy(panel["observations"][0]))
    with pytest.raises(ValueError, match="unique"):
        encode_visible_panel(panel, schema)


def test_published_configuration_with_artificial_values_not_traffic_evidence():
    root = Path(__file__).resolve().parents[2]
    population = json.loads((root / "configs/physics/t1_independent_supply_probability_development_design.json").read_text())
    base = json.loads((root / population["base_design_path"]).read_text())
    schema = build_feature_schema(population, base)
    for issue in schema["issues"]:
        for design in schema["designs"]:
            panel = {"issue_time_s": issue, "design_id": design,
                     "report": deepcopy(schema["report"]), "known_fixed_timing_plan": deepcopy(schema["known_fixed_timing_plan"]),
                     "phase_history": _phase_history(base, 900., issue - 5.), "observations": [
                         {**{k: v for k, v in row.items() if k != "value_scale"}, "value": 0., "revised_at_s": None}
                         for row in schema["observation_slots"] if row["available_at_s"] <= issue
                         and (design != "BOUNDARY_COUNTS" or row["kind"] == "COUNT_INCREMENT")]}
            vector = encode_visible_panel(panel, schema)
            assert vector.shape == (len(schema["feature_names"]),)
            assert np.isfinite(vector).all()
