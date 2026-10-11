"""Prescribed profiles and fully mocked lifecycle; zero traffic evolution."""
from copy import deepcopy
from fractions import Fraction as Q
import json
from pathlib import Path
import signal
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run_t1_two_signal_closure_duration as runner


def config():
    return json.loads((ROOT / "configs/physics/t1_closure_duration_development_design.json").read_text(encoding="utf-8"))


def test_four_explicit_profiles_and_unchanged_signal_permissions():
    base, parameters, designs, stages = runner.prepare(config())
    assert tuple(designs) == runner.ARM_IDS
    for arm, duration in zip(runner.ARM_IDS, (60, 180, 300, 420)):
        curve = designs[arm].node_caps[3]
        assert curve.rate_at(Q(1200)) == 0
        assert curve.rate_at(Q(1200 + duration)) == Q(25, 52)
        assert stages[arm] == ((Q(0), Q(1200), Q(1)), (Q(1200), Q(1200 + duration), Q(0)), (Q(1200 + duration), Q(5400), Q(1)))
        assert designs[arm].node_caps[1].rate_at(Q(1226)) == 0
        assert designs[arm].node_caps[2].rate_at(Q(1218)) == Q(25, 52)
    assert parameters.demand_rate == float(Q(75, 416))


@pytest.mark.parametrize("field,value", [("closure_durations_s", ["60", "180", "300", "421"]), ("recovered_capacity_fraction", "1/4")])
def test_changed_exposure_not_silently_replaced(field, value):
    changed = deepcopy(config()); changed[field] = value
    with pytest.raises(ValueError, match="changed"):
        runner.prepare(changed)


def test_prediction_write_precedes_failure_and_remaining_arms_are_not_run(tmp_path, monkeypatch):
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "ARTIFICIAL")
    monkeypatch.setitem(sys.modules, "resource", SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _: SimpleNamespace(ru_maxrss=0)))
    monkeypatch.setattr(signal, "SIGALRM", 14, raising=False)
    monkeypatch.setattr(signal, "ITIMER_REAL", 0, raising=False)
    monkeypatch.setattr(signal, "signal", lambda *args: None)
    monkeypatch.setattr(signal, "setitimer", lambda *args: None, raising=False)
    monkeypatch.setattr(runner, "environment", lambda: {"test": "ARTIFICIAL"})
    monkeypatch.setattr(runner, "read_baseline", lambda *args: {"boundaries": "ARTIFICIAL_ONLY"})
    monkeypatch.setattr(runner, "predict", lambda *args: {"fixture": True})
    out = tmp_path / "new"
    calls = []
    def stop(*args):
        assert (out / "predictions.json").is_file()
        calls.append("REFERENCE")
        raise RuntimeError("ARTIFICIAL_STOP")
    monkeypatch.setattr(runner, "solve_serial_reference", stop)
    monkeypatch.setattr(runner, "run_grid", lambda *a, **kw: pytest.fail("no CTM after failed reference"))
    args = SimpleNamespace(config=ROOT / "configs/physics/t1_closure_duration_development_design.json",
        input_run_dir=tmp_path / "old", output_dir=out, source_commit="ARTIFICIAL", server_execution_ack=runner.ACK)
    assert runner.run(args) == 2
    result = json.loads((out / "simulation-summary.json").read_text())
    assert calls == ["REFERENCE"] and result["actual_new_ctm_count"] == 0
    assert result["arms"]["D060"]["status"] == "STOPPED"
    assert all(result["arms"][key]["status"] == "NOT_RUN" for key in runner.ARM_IDS[1:])
    assert not result["all_requested_construction_completed"]
