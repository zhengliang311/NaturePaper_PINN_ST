"""Artificial finite arithmetic only: no server evidence or traffic evolution."""
from copy import deepcopy
from fractions import Fraction as Q
import json
from pathlib import Path

import numpy as np
import pytest

from cascade_pinn.observations.finite_supply_measurement import (
    candidate_prediction, candidate_targets, capacity_fraction, causal_count,
    condition_candidates, cumulative_value, extract_observation_panel,
    score_predictions, weighted_atom_crps, weighted_cdf_interval,
)

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def config():
    return json.loads((ROOT / "configs/physics/t1_two_signal_finite_measurement_development_design.json")
                      .read_text(encoding="utf-8"))


@pytest.fixture
def base():
    return json.loads((ROOT / "configs/physics/t1_two_signal_internal_supply_loss_development_design.json")
                      .read_text(encoding="utf-8"))


def curve(rate, end=5400):
    return [{"start_s": "0", "end_s": str(end), "initial_count_veh": "0", "rate_veh_per_s": str(rate)}]


def candidate(severity="0", recovery="R0", rate="1/10"):
    return {"candidate_id": f"S{0 if severity == '0' else 1}_{recovery}",
            "initial_capacity_fraction": severity, "boundaries": [curve(rate) for _ in range(5)],
            "capacity_stages": [
                {"start_s": "0", "end_s": "1200", "capacity_fraction": "1"},
                {"start_s": "1200", "end_s": "2100", "capacity_fraction": severity},
                {"start_s": "2100", "end_s": "2400", "capacity_fraction": "1/4"},
                {"start_s": "2400", "end_s": "5400", "capacity_fraction": "1"}]}


@pytest.fixture
def arrays():
    time = np.arange(0., 2201.)
    # Artificial fields deliberately need not form a solved traffic trajectory.
    return {"time_s": time, "node_cumulative_veh": time[:, None] * np.arange(1., 6.)[None, :],
            "step_density_veh_per_m": np.tile(np.linspace(.01, .1, 30), (len(time), 1)),
            "segment_cell_offsets": np.array([0, 10, 20, 25, 30]), "dx_m": np.array(25.)}


def test_piecewise_rational_and_causal_past():
    rows = [{"start_s": "0", "end_s": "3/2", "initial_count_veh": "0", "rate_veh_per_s": "2/3"},
            {"start_s": "3/2", "end_s": "3", "initial_count_veh": "1", "rate_veh_per_s": "1/3"}]
    assert cumulative_value(rows, -1) == 0
    assert cumulative_value(rows, Q(3, 2)) == 1
    assert cumulative_value(rows, 3) == Q(3, 2)
    with pytest.raises(ValueError):
        cumulative_value(rows, 4)


def test_causal_count_and_density_use_two_branches(base):
    record = candidate()
    assert causal_count(record, 1, 1, 125, base) == 0
    # Both branches are directly evaluated using the artificial affine inputs.
    expected = min(Q(1, 10) * (Q(100) - Q(125) / Q(125, 9)),
                   Q(1, 10) * (Q(100) - Q(125) / Q(25, 6)) + Q(3, 20) * 125)
    assert causal_count(record, 1, 100, 125, base) == expected
    row = {"kind": "SPATIAL_MEAN_DENSITY", "observed_at_s": 100.,
           "segment_index": 1, "left_m": 100., "right_m": 125.}
    assert candidate_prediction(record, row, base) == pytest.approx(float(Q(1, 10) / Q(125, 9)))


def test_count_prediction_differences_original_coefficients(base):
    row = {"kind": "COUNT_INCREMENT", "node_index": 2,
           "observed_at_s": 915., "interval_start_s": 900.}
    assert candidate_prediction(candidate(), row, base) == 1.5


def test_thinning_and_channel_delays_are_actual_availability(config, base, arrays):
    panel = extract_observation_panel(arrays, config, 1270, "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES", base)
    rows = panel["observations"]
    first = {row["channel_id"]: row for row in rows[:5]}
    assert [first[key]["observed_at_s"] for key in
            ("COUNT_J1", "COUNT_J2", "COUNT_SINK", "DENSITY_B", "DENSITY_C_UP")] == [915., 930., 945., 960., 975.]
    assert first["DENSITY_B"]["available_at_s"] == 968.
    assert first["DENSITY_C_UP"]["available_at_s"] == 986.
    assert max(row["available_at_s"] for row in rows) <= 1270
    assert all(row["observed_at_s"] != 1275 for row in rows)
    assert first["COUNT_J1"]["value"] == 30.
    assert first["DENSITY_B"]["value"] == pytest.approx(arrays["step_density_veh_per_m"][960, 14])
    assert first["DENSITY_C_UP"]["value"] == pytest.approx(arrays["step_density_veh_per_m"][975, 23])
    assert all(row["available_at_s"] <= 1270 for row in panel["phase_history"])
    assert not ({"candidate_id", "capacity_fraction", "truth", "sending", "receiving"} & panel.keys())


def test_count_design_excludes_density_and_future_record_values(config, base, arrays):
    design = "BOUNDARY_COUNTS"
    original = extract_observation_panel(arrays, config, 1270, design, base)
    altered = deepcopy(arrays)
    altered["node_cumulative_veh"][1270:] = 9e9
    altered["step_density_veh_per_m"][:] = 9e9
    assert extract_observation_panel(altered, config, 1270, design, base) == original
    assert all(row["kind"] == "COUNT_INCREMENT" for row in original["observations"])


def test_capacity_and_three_physical_inventory_targets(config, base):
    record = candidate()
    record["boundaries"] = [curve(rate) for rate in ("1/5", "3/20", "1/10", "3/40", "1/20")]
    values = candidate_targets(record, 1270, config, base)
    assert values["state"] == pytest.approx([1270 * .05 / 37.5] * 3)
    assert values["severity"] == [1.]
    assert values["recovery"] == [.75, 0., 0.]
    assert capacity_fraction(record, 2100) == Q(1, 4)
    assert capacity_fraction(record, 2400) == 1


def test_stable_likelihood_and_equal_early_conditional_recoveries(config, base):
    records = [candidate(severity, f"R{r}", "1/10" if severity == "0" else "1/5")
               for severity in ("0", "1/4") for r in range(4)]
    panel = {"issue_time_s": 1270., "observations": [
        {"channel_id": "COUNT_J1", "kind": "COUNT_INCREMENT", "observed_at_s": 915., "interval_start_s": 900.,
         "node_index": 1, "value": 1000., "working_sigma": 1.}]}
    result = condition_candidates(records, panel, config, base)
    assert sum(result["posterior_weights"]) == pytest.approx(1.)
    assert result["posterior_weights"][:4] == [0.] * 4
    assert result["posterior_weights"][4:] == [.25] * 4
    assert all(row["weights"] == [.25] * 4 for row in result["conditional_recovery_weights"].values())
    assert result["effective_support"] == 4.


def test_missing_observations_leave_uniform_prior(config, base):
    records = [candidate(severity, f"R{r}") for severity in ("0", "1/4") for r in range(4)]
    result = condition_candidates(records, {"issue_time_s": 1470., "observations": []}, config, base)
    assert result["posterior_weights"] == [.125] * 8
    assert result["effective_support"] == 8.


def test_weighted_atom_crps_has_no_ensemble_correction():
    assert weighted_atom_crps([0., 1.], [.5, .5], 0.) == .25
    assert weighted_atom_crps([0., 1.], [.75, .25], 0.) == .0625
    assert weighted_atom_crps([.2], [1.], .8) == pytest.approx(.6)


def test_weighted_cdf_interval_handles_repeated_atoms():
    assert weighted_cdf_interval([0., 0., 1.], [.5, .49, .01]) == [0., 0.]
    assert weighted_cdf_interval([0., 1.], [.5, .5]) == [0., 1.]


def test_semantic_equal_weights_and_missing_block_no_reweighting():
    atoms = [{"state": [0., 0., 0.], "severity": [0.], "recovery": [0., 0., 0.]},
             {"state": [1., 1., 1.], "severity": [1.], "recovery": [1., 1., 1.]}]
    truths = {"state": [0., 0., 0.], "severity": [0.], "recovery": [0., 0., 0.]}
    result = score_predictions(atoms, [.5, .5], truths)
    assert result["status"] == "EVALUABLE"
    assert result["three_component_crps"] == .25
    truths["recovery"] = None
    missing = score_predictions(atoms, [.5, .5], truths)
    assert missing["status"] == "NOT_EVALUABLE"
    assert missing["three_component_crps"] is None
    assert missing["component_scores"]["state"]["mean_crps"] == .25


def test_partial_missing_target_is_not_silently_dropped():
    atoms = [{"state": [0., 0., 0.], "severity": [0.], "recovery": [0., 0., 0.]}]
    result = score_predictions(atoms, [1.], {"state": [0., None, 0.], "severity": [0.], "recovery": [0., 0., 0.]})
    assert result["component_scores"]["state"]["status"] == "NOT_EVALUABLE"
    assert result["three_component_crps"] is None
