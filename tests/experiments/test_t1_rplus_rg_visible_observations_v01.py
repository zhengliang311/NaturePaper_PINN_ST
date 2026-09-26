"""Zero-traffic checks for the two-reference visible-observation diagnostic."""

from __future__ import annotations

import copy
import importlib.util
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/experiments/diagnose_t1_rplus_rg_visible_observations_v01.py"
spec = importlib.util.spec_from_file_location("rplus_rg_visible_observations_test", SCRIPT)
assert spec is not None and spec.loader is not None
diagnostic = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = diagnostic
spec.loader.exec_module(diagnostic)


def test_archived_preflight_and_diagnostic_do_not_construct_physics(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("archived-count diagnostic attempted a traffic evolution")

    monkeypatch.setattr(diagnostic.RPLUS, "ServerPhysicsAdapter", forbidden)
    admitted = diagnostic.preflight()
    assert admitted["audit"]["new_ctm_run_count"] == 0
    assert admitted["audit"]["new_ltm_run_count"] == 0
    assert admitted["audit"]["rw_run_count"] == 0
    assert [(r["reference"]["profile"]["profile_id"], r["reference"]["truth_mechanism"]) for r in admitted["selected"]] == list(diagnostic.CASES)
    result = diagnostic.diagnose(admitted)
    assert result["reference_count"] == 2
    assert result["new_ctm_run_count"] == result["new_ltm_run_count"] == 0
    for row in result["references"]:
        assert row["visible_observation_count"] >= 30
        assert sum(part["visible_count"] for part in row["by_sensor"]) == row["visible_observation_count"]
        assert sum(part["visible_count"] for part in row["by_interval_end"]) == row["visible_observation_count"]
        assert row["all_visible"]["ltm_log_likelihood_kernel"] - row["all_visible"]["ctm_log_likelihood_kernel"] == pytest.approx(row["ltm_minus_ctm_log_likelihood_kernel"], abs=1e-12)


def test_preflight_fails_on_formal_visible_count_mismatch(monkeypatch) -> None:
    archived = diagnostic.REPLAY.preflight()
    changed = copy.deepcopy(archived)
    ref = next(row for row in changed["references"] if row["profile"]["profile_id"] == "RG03" and row["truth_mechanism"] == "FLOW_EQUIVALENT_DEMAND_CONTRACTION")
    formal_row = changed["formal"]["development"]["references"][ref["reference_ordinal"]]
    formal_row["observation"]["available_slot_count_by_issue"]["2100"] += 1
    monkeypatch.setattr(diagnostic.REPLAY, "preflight", lambda: changed)
    with pytest.raises(ValueError, match="visible-slot count differs"):
        diagnostic.preflight()


def test_preflight_fails_without_selected_reference_parity(monkeypatch) -> None:
    original_read_text = Path.read_text

    def missing_parity(self, *args, **kwargs):
        if self == diagnostic.REPLAY_LOG:
            return '{"status":"RG_POSTERIOR_ENDPOINT_REPLAY_PARITY_PASSED"}\n'
        return original_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", missing_parity)
    with pytest.raises(ValueError, match="replay parity is missing"):
        diagnostic.preflight()


def test_server_run_requires_separate_ack_before_output() -> None:
    output = ROOT / "artifacts/rg-visible-observation-ack-test-should-not-exist.json"
    with pytest.raises(RuntimeError, match="server acknowledgement"):
        diagnostic.main(["--output", str(output)])
    assert not output.exists()


def test_preflight_accepts_the_existing_server_log_path(monkeypatch, capsys) -> None:
    seen = []

    def fake_preflight(path):
        seen.append(path)
        return {"audit": {"status": "ZERO_TRAFFIC_RG_VISIBLE_OBSERVATION_PREFLIGHT_PASSED"}}

    monkeypatch.setattr(diagnostic, "preflight", fake_preflight)
    assert diagnostic.main(["--preflight", "--replay-log", "/existing-stage/run.log"]) == 0
    assert seen == [Path("/existing-stage/run.log")]
    assert "ZERO_TRAFFIC_RG_VISIBLE_OBSERVATION_PREFLIGHT_PASSED" in capsys.readouterr().out
