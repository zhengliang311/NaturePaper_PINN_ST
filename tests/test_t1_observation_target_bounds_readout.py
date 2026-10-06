"""Finite artificial endpoint pairs; no recorded traffic data is loaded."""
from copy import deepcopy
from fractions import Fraction as Q
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from analyze_t1_observation_target_bounds import verify


def fixture_pair():
    source = {"issue_time_s": "1470", "current_supply_loss_at_issue": {"closed": "1", "released": "0"},
              "continuous_closed_window": {"positive_receiving_loss_duration_s": "12"},
              "continuous_released_window": {"positive_receiving_loss_duration_s": "0"},
              "continuous_physical_road_inventory_veh_at_issue": {"closed": ["10", "20", "30"], "released": ["5", "25", "15"]},
              "fine_ctm_closed_window": {"road_inventory_veh_at_issue": [.1, 10.5, 20.75]},
              "fine_ctm_released_window": {"road_inventory_veh_at_issue": [.2, 5.25, 20.75]}}
    pairs = {"CONTINUOUS": [(Q(1), Q(0)), (Q(4, 15), Q(2, 15)), (Q(8, 15), Q(2, 3)), (Q(4, 5), Q(2, 5))],
             "FINE_CTM": [(Q(1), Q(0)), (Q.from_float(.1) / Q(75, 2), Q.from_float(.2) / Q(75, 2)),
                          (Q(7, 25), Q(7, 50)), (Q(83, 150), Q(83, 150))]}
    targets = ("CURRENT_SUPPLY_LOSS", "ROAD_A_INVENTORY_FRACTION", "ROAD_B_INVENTORY_FRACTION", "ROAD_C_INVENTORY_FRACTION")
    rows = []
    for model, endpoints in pairs.items():
        for target, (left, right) in zip(targets, endpoints):
            values = {"closed_target": left, "released_target": right, "target_pair_diameter": abs(right - left),
                      "worst_case_absolute_error_lower_bound": abs(right - left) / 2, "pair_midpoint": (left + right) / 2}
            row = {"model_id": model, "target_id": target}
            row.update({name: str(value) for name, value in values.items()})
            row.update({name + "_decimal": float(value) for name, value in values.items()})
            rows.append(row)
    bounds = {"issue_time_s": "1470", "interpretation": "PAIRWISE_DETERMINISTIC_LOWER_BOUNDS",
              "continuous_current_J2_labels": ["RECEIVING_BLOCKED", "RECEIVING_CLEAR"], "scalar_targets": rows}
    return source, bounds, ["75/2"] * 3


def test_eight_normalized_pairs_and_literal_binary64_endpoints():
    source, bounds, storage = fixture_pair()
    report = verify(source, bounds, storage)
    assert report["all_requested_checks_passed"] and report["verified_scalar_target_count"] == 8
    fine = bounds["scalar_targets"][5]
    assert Q(fine["closed_target"]) == Q.from_float(.1) / Q(75, 2)
    assert Q(fine["closed_target"]) != Q("0.1") / Q(75, 2)


@pytest.mark.parametrize("field", ["pair_midpoint", "worst_case_absolute_error_lower_bound", "closed_target", "target_pair_diameter"])
def test_wrong_algebraic_fields_are_rejected(field):
    source, bounds, storage = fixture_pair()
    bounds["scalar_targets"][0][field] = "7/8"
    with pytest.raises(ValueError):
        verify(source, bounds, storage)


@pytest.mark.parametrize("change", ["missing", "duplicate", "unknown", "decimal", "ctm_decimal_literal", "wrong_storage", "labels"])
def test_contract_errors_are_rejected(change):
    source, bounds, storage = fixture_pair()
    if change == "missing":
        bounds["scalar_targets"].pop()
    elif change == "duplicate":
        bounds["scalar_targets"][-1] = deepcopy(bounds["scalar_targets"][0])
    elif change == "unknown":
        bounds["scalar_targets"][0]["target_id"] = "FUTURE_RECOVERY"
    elif change == "decimal":
        bounds["scalar_targets"][0]["pair_midpoint_decimal"] = .75
    elif change == "ctm_decimal_literal":
        bounds["scalar_targets"][5]["closed_target"] = str(Q("0.1") / Q(75, 2))
    elif change == "wrong_storage":
        storage[-1] = "75/4"
    else:
        bounds["continuous_current_J2_labels"].reverse()
    with pytest.raises(ValueError):
        verify(source, bounds, storage)
