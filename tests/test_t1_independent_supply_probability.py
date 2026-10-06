"""Artificial preparation fixtures; no traffic solution or evidence file read."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("new_probability_runner", ROOT / "scripts/run_t1_independent_supply_probability.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def configuration():
    return json.loads((ROOT / "configs/physics/t1_independent_supply_probability_development_design.json").read_text())


def test_fixed_size_and_no_confirmation_generation():
    cfg = configuration()
    assert cfg["sampling"]["prior_particle_count"] + cfg["sampling"]["development_event_count"] == 36
    assert cfg["sampling"]["calibration_events_generated"] == cfg["sampling"]["held_out_events_generated"] == 0
    assert cfg["budget"]["maximum_new_ctm_solutions"] == 0


def test_artificial_parameter_order_and_four_stages():
    cfg = configuration()
    cfg["sampling"].update(prior_particle_count=2, development_event_count=1, prior_seed=11, development_seed=12)
    rows = runner.sample_specs(cfg, 5400)
    assert [(r["candidate_id"], r["role"]) for r in rows] == [
        ("P_00", "PRIOR_PARTICLE"), ("P_01", "PRIOR_PARTICLE"), ("DEV_00", "DEV_TRUTH")]
    for r in rows:
        stages = r["capacity_stages"]
        assert len(stages) == 4 and stages[0]["capacity_fraction"] == stages[-1]["capacity_fraction"] == "1"
        assert stages[0]["start_s"] == "0" and stages[-1]["end_s"] == "5400"
        assert all(a["end_s"] == b["start_s"] for a, b in zip(stages[:-1], stages[1:]))


def test_schedule_delays_and_shared_record_selection():
    cfg = configuration()
    rows = [{**r, "value": 1} for r in runner.schedule_rows(cfg)]
    assert all(r["available_at_s"] <= 2170 for r in rows)
    assert {r["channel_id"] for r in rows} == {"COUNT_J1", "COUNT_J2", "COUNT_SINK", "DENSITY_B", "DENSITY_C_UP"}
    base = {"signals": {"phase_durations_seconds": [26, 3, 28, 3], "cycle_seconds": "60", "movement_service_factors": [1, 0, 0, 0]},
            "nodes": [{"node_id": "J1", "offset_seconds": "0"}, {"node_id": "J2", "offset_seconds": "18"}]}
    small = runner.observation_panel(rows, cfg, "1270", "BOUNDARY_COUNTS", base)
    large = runner.observation_panel(rows, cfg, "2170", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES", base)
    assert all(r in large["observations"] for r in small["observations"])
    assert all(r["available_at_s"] <= 1270 for r in small["observations"] + small["phase_history"])
    assert all("parameters" not in r and "expected_mean" not in r for r in large["observations"])
    assert small["report"]["severity"] == "UNKNOWN"


@pytest.mark.parametrize("observed,expected_status", [(0, "EVALUABLE"), (1, "ZERO_FINITE_SUPPORT")])
def test_zero_poisson_support_has_no_rescue(observed, expected_status):
    panel = {"issue_time_s": 10, "observations": [{"kind": "COUNT_INCREMENT", "value": observed}]}
    base = {"fundamental_diagram": {"jam_density_veh_per_m": "3/20"}}
    atoms = [{"state": [0]*3, "severity": [0], "recovery": [0]*3}] * 2
    result = runner.condition([{"candidate_id": "toy_a"}, {"candidate_id": "toy_b"}], panel,
                              [[0.], [0.]], atoms, configuration(), base)
    assert result["status"] == expected_status
    if observed:
        assert result["posterior_weights"] is None and result["effective_support"] is None
        assert result["log_likelihood"] == [None, None]
    else:
        assert result["posterior_weights"] == [.5, .5] and result["effective_support"] == 2
