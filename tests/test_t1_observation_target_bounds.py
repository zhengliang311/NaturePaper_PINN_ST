"""Hand-set scientific scalars only; no SourceData or traffic trajectory."""
from fractions import Fraction as Q
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_t1_observation_target_bounds as runner


def artificial_source():
    return {"issue_time_s": "1470",
            "current_supply_loss_at_issue": {"closed": "1", "released": "0"},
            "continuous_physical_road_inventory_veh_at_issue": {
                "closed": ["15/2", "15", "75/2"], "released": ["15/2", "0", "0"]},
            "fine_ctm_closed_window": {"road_inventory_veh_at_issue": [0.1, 0.2, 0.3]},
            "fine_ctm_released_window": {"road_inventory_veh_at_issue": [0.1, 0.0, 0.0]},
            "continuous_closed_window": {"positive_receiving_loss_duration_s": "12"},
            "continuous_released_window": {"positive_receiving_loss_duration_s": "0"}}


def test_exact_continuous_diameters_half_bounds_and_midpoint_attainment():
    result = runner.derive(artificial_source(), ["75/2"] * 3)
    assert len(result["scalar_targets"]) == 8
    assert result["interpretation"] == "PAIRWISE_DETERMINISTIC_LOWER_BOUNDS"
    assert result["continuous_current_J2_labels"] == ["RECEIVING_BLOCKED", "RECEIVING_CLEAR"]
    rows = result["scalar_targets"][:4]
    assert [row["target_pair_diameter"] for row in rows] == ["1", "0", "2/5", "1"]
    assert [row["worst_case_absolute_error_lower_bound"] for row in rows] == ["1/2", "0", "1/5", "1/2"]
    for row in result["scalar_targets"]:
        midpoint, closed, released = (Q(row[key]) for key in ("pair_midpoint", "closed_target", "released_target"))
        assert max(abs(midpoint - closed), abs(midpoint - released)) == Q(row["worst_case_absolute_error_lower_bound"])


def test_ctm_uses_exact_literal_binary64_not_rounded_decimal_inventory():
    result = runner.derive(artificial_source(), ["75/2"] * 3)
    row = result["scalar_targets"][5]
    assert row["model_id"] == "FINE_CTM" and row["target_id"] == "ROAD_A_INVENTORY_FRACTION"
    assert Q(row["closed_target"]) == Q.from_float(0.1) / Q(75, 2)
    assert Q(row["closed_target"]) != Q("0.1") / Q(75, 2)
    assert row["target_pair_diameter"] == "0"


def test_models_not_pooled_and_supply_loss_shared_from_prescribed_truth():
    source = artificial_source()
    rows = runner.derive(source, ["75/2"] * 3)["scalar_targets"]
    assert rows[0]["closed_target"] == rows[4]["closed_target"] == "1"
    assert rows[0]["released_target"] == rows[4]["released_target"] == "0"
    assert rows[2]["target_pair_diameter"] != rows[6]["target_pair_diameter"]
    for row in rows:
        for key in ("closed_target", "released_target", "target_pair_diameter",
                    "worst_case_absolute_error_lower_bound", "pair_midpoint"):
            assert row[key + "_decimal"] == float(Q(row[key]))
    assert set(runner.derive(source, ["75/2"] * 3)) == {
        "issue_time_s", "scalar_targets", "interpretation", "continuous_current_J2_labels"}


def test_swap_case_order_preserves_diameter_and_midpoint_not_signed_difference():
    source = artificial_source()
    original = runner.derive(source, ["75/2"] * 3)
    for key in ("current_supply_loss_at_issue", "continuous_physical_road_inventory_veh_at_issue"):
        source[key]["closed"], source[key]["released"] = source[key]["released"], source[key]["closed"]
    source["fine_ctm_closed_window"], source["fine_ctm_released_window"] = source["fine_ctm_released_window"], source["fine_ctm_closed_window"]
    swapped = runner.derive(source, ["75/2"] * 3)
    for first, second in zip(original["scalar_targets"], swapped["scalar_targets"]):
        for key in ("target_pair_diameter", "worst_case_absolute_error_lower_bound", "pair_midpoint"):
            assert first[key] == second[key]


def test_server_guard_precedes_input_read(monkeypatch):
    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    with pytest.raises(RuntimeError, match="declared server allocation"):
        runner.run(SimpleNamespace())


def test_artificial_small_json_run_has_exclusive_output_and_no_new_traffic(monkeypatch, tmp_path):
    source_path = tmp_path / "independent-analysis" / "causal-release-source-data.json"
    source_path.parent.mkdir()
    source_path.write_text(json.dumps(artificial_source()), encoding="utf-8")
    config = {"scope": "T1_OBSERVATION_EQUIVALENCE_TARGET_BOUNDS_DEVELOPMENT_ONLY",
              "jam_storage_veh_per_physical_road": ["75/2"] * 3,
              "origin": {"run_dir": str(tmp_path), "source_data_relative_path": "independent-analysis/causal-release-source-data.json"},
              "budget": {"maximum_readout_wall_seconds": 10, "maximum_independent_wall_seconds": 10,
                         "maximum_peak_rss_mib": 512, "maximum_scalar_targets": 8, "threads": 1}}
    config_path = tmp_path / "artificial-config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "ARTIFICIAL_ONLY")
    monkeypatch.setattr(runner, "environment", lambda: {"t1_reference_allocation_id": "ARTIFICIAL_ONLY"})
    monkeypatch.setitem(sys.modules, "resource", SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _: SimpleNamespace(ru_maxrss=1)))
    monkeypatch.setitem(sys.modules, "signal", SimpleNamespace(SIGALRM=0, ITIMER_REAL=0, signal=lambda *a: None, setitimer=lambda *a: None))
    args = SimpleNamespace(config=config_path, input_path=source_path, output_dir=tmp_path / "artificial-output", source_commit="ARTIFICIAL_ONLY")
    assert runner.run(args) == 0
    summary = json.loads((args.output_dir / "summary.json").read_text())
    assert summary["all_requested_checks_passed"] and summary["scalar_target_count"] == 8
    assert summary["new_traffic_solution_count"] == 0
    assert summary["environment"]["t1_reference_allocation_id"] == "ARTIFICIAL_ONLY"
    assert (args.output_dir / "bounds-source-data.json").exists()
    with pytest.raises(FileExistsError):
        runner.run(args)
