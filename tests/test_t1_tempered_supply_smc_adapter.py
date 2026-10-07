"""Artificial input/cache interfaces only; no traffic evolution or real evidence."""
import copy
import importlib.util
import json
from io import StringIO
from pathlib import Path
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location("smc_adapter", ROOT / "scripts/run_t1_tempered_supply_smc.py")
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


def fixture():
    config = json.loads((ROOT / "configs/physics/t1_tempered_supply_smc_development_design.json").read_text())
    rows = [{"event_id": "TUNE_00", "role": "tune", "issue_time_s": t, "design_id": d,
             "observation_panel": {"issue_time_s": float(t), "design_id": d,
                 "report": {"available_at_s": "1210"}, "observations": [
                     {"observed_at_s": 1215., "available_at_s": 1220.}], "phase_history": [
                     {"end_s": 1200., "available_at_s": 1205.}]}}
            for t in config["issue_times_s"] for d in config["observation_designs"]]
    return config, {"panels": rows}


def test_all_six_visible_panels_are_selected():
    config, contents = fixture()
    assert len(M.select_inputs(contents, config)) == 6
    M.check_design(config)


@pytest.mark.parametrize("mutation", ["truth", "future_observation", "future_phase", "role", "duplicate"])
def test_actual_information_boundary_failures_are_rejected(mutation):
    config, contents = fixture()
    row = contents["panels"][0]
    if mutation == "truth":
        row["evaluation_truth"] = {"severity": [.9]}
    elif mutation == "future_observation":
        row["observation_panel"]["observations"][0]["available_at_s"] = 2000.
    elif mutation == "future_phase":
        row["observation_panel"]["phase_history"][0]["end_s"] = 2000.
    elif mutation == "role":
        row["role"] = "train"
    else:
        contents["panels"].append(copy.deepcopy(row))
    with pytest.raises(ValueError):
        M.select_inputs(contents, config)


def test_physical_cache_key_ignores_unused_atom_coordinate():
    z = [.1, .2, .3, .4, .5]
    other = [.2, .9, .3, .4, .5]
    assert M.physical_key(M.supply_from_unit_latents(z)) == M.physical_key(M.supply_from_unit_latents(other))
    other[2] = .31
    assert M.physical_key(M.supply_from_unit_latents(z)) != M.physical_key(M.supply_from_unit_latents(other))


def test_final_target_lookup_never_requests_a_new_forward():
    z = np.array([[.1, .2, .3, .4, .5], [.2, .9, .3, .4, .5]])
    key = M.physical_key(M.supply_from_unit_latents(z[0]))
    target = {"state": [.1, .2, .3], "severity": [1.], "recovery": [.5, 0., 0.]}
    ids, targets = M.target_records(z, {key: {"forward_id": "F0", "targets": {"1270": target}}}, "1270")
    assert ids == ["F0", "F0"] and targets == [target, target]


def test_budget_is_not_expanded_by_an_adapter_setting():
    config, _ = fixture()
    config["budget"]["maximum_constructor_wall_seconds"] += 1
    with pytest.raises(ValueError, match="prospective"):
        M.check_design(config)


def test_forward_cache_streams_then_discards_full_artificial_record(monkeypatch):
    from fractions import Fraction as Q
    from types import SimpleNamespace
    large_record = {"status": "SERIAL_BOUNDARIES_CLOSED", "error": None,
                    "boundaries": ["ARTIFICIAL_NOT_A_TRAFFIC_CURVE"]}
    solves = []
    monkeypatch.setattr(M, "solve_serial_reference", lambda *a: solves.append(a) or object())
    monkeypatch.setattr(M, "serial_boundary_record", lambda _: large_record)
    monkeypatch.setattr(M, "candidate_prediction", lambda record, observation, base: (
        2. if "value" not in observation else pytest.fail("observation value reached prediction cache")))
    monkeypatch.setattr(M, "candidate_targets", lambda *a: {"state": [.1], "severity": [1.], "recovery": [0.]})
    reference = SimpleNamespace(horizon=Q(5400), node_caps=[None] * 5,
                                links=[SimpleNamespace(capacity=Q(1))], signal_nodes=())
    monkeypatch.setattr(M, "SerialDesign", lambda *a: None)
    output = StringIO()
    cache = M.ForwardCache(reference, {}, {"population": {"onset_s": "1200"}, "issue_times_s": ["1270"]},
                           {("1270", "COUNTS"): {"observations": [{"value": 7, "kind": "COUNT_INCREMENT"}]}},
                           output, lambda: None, lambda: 0)
    first = cache.evaluate([.1, .2, .3, .4, .5])
    second = cache.evaluate([.2, .9, .3, .4, .5])
    assert len(solves) == cache.count == 1 and first is second
    assert "record" not in first and "boundaries" not in first
    assert json.loads(output.getvalue())["record"]["boundaries"] == large_record["boundaries"]
