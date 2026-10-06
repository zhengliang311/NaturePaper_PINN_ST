"""Profile formulas and fully stubbed execution; no local traffic evolution."""
from copy import deepcopy
from fractions import Fraction as Q
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import run_t1_causal_release_witness as runner
from cascade_pinn.physics.serial_signal_ctm import nominal_node_services


def config():
    return json.loads((ROOT / "configs/physics/t1_causal_release_witness_development_design.json").read_text())


def hand_record(status="SERIAL_BOUNDARIES_CLOSED"):
    row = {"start_s": "0", "end_s": "1500", "initial_count_veh": "0", "rate_veh_per_s": "1/10"}
    return {"status": status, "error": None if status == "SERIAL_BOUNDARIES_CLOSED" else "ARTIFICIAL_STOP",
            "completed_until_s": "1500", "analytic_event_count": 1, "elapsed_seconds": 0.,
            "boundaries": [[row] for _ in range(5)], "intervals": []}


def hand_arrays():
    return {"time_s": np.asarray([0., .25]), "step_time_start_s": np.asarray([0.]),
            "step_time_end_s": np.asarray([.25]), "step_density_veh_per_m": np.zeros((2, 4)),
            "node_cumulative_veh": np.zeros((2, 5)), "ARTIFICIAL_ONLY": np.asarray(True)}


def test_preparation_truncates_only_time_and_preserves_original_signal_profiles():
    value = config()
    base, parameters, design = runner.prepare_design(value)
    _base, _parameters, original = runner.load_design(ROOT / value["base_design_path"])
    old = original[value["origin"]["arm_id"]]
    assert design.horizon == Q(1500) and old.horizon == Q(5400)
    assert design.links == old.links and design.signal_nodes == old.signal_nodes == (1, 2)
    assert parameters == _parameters
    assert base["horizon_seconds"] == "5400"  # No old document mutation.
    assert all(profile.end == 1500 for profile in design.node_caps)
    for node in (0, 1, 2, 4):
        expected = [(segment.start, min(segment.end, Q(1500)), segment.rate)
                    for segment in old.node_caps[node].segments if segment.start < 1500]
        actual = [(segment.start, segment.end, segment.rate) for segment in design.node_caps[node].segments]
        assert actual == expected
    assert design.node_caps[3].rate_at(Q(1200)) == 0
    assert design.node_caps[3].rate_at(Q(1424) - Q(1, 4)) == 0
    assert design.node_caps[3].rate_at(Q(1424)) == design.links[0].capacity


def test_new_explicit_supply_has_actual_release_not_old_label_semantics():
    value = config()
    _base, parameters, _design = runner.prepare_design(value)
    stages = tuple((float(Q(row["start_s"])), float(Q(row["end_s"])), float(Q(row["capacity_fraction"])))
                   for row in value["arm"]["capacity_stages"])
    before = nominal_node_services(1423.75, 1424., parameters, "CLEAR_AT_1424", point_capacity_stages=stages)
    after = nominal_node_services(1424., 1424.25, parameters, "CLEAR_AT_1424", point_capacity_stages=stages)
    split = nominal_node_services(1423.75, 1424.25, parameters, "CLEAR_AT_1424", point_capacity_stages=stages)
    assert before[3] == 0. and after[3] == parameters.capacity
    assert split[3] == parameters.capacity / 2


def test_changed_physical_history_or_budget_rejected_before_solve():
    value = config()
    changed = deepcopy(value)
    changed["arm"]["capacity_stages"][1]["end_s"] = "1425"
    with pytest.raises(ValueError, match="fixed release"):
        runner.prepare_design(changed)
    changed = deepcopy(value)
    changed["budget"]["maximum_exact_wall_seconds"] = 16
    with pytest.raises(ValueError, match="fixed release"):
        runner.prepare_design(changed)


def test_server_guard_precedes_input_or_physical_solver(monkeypatch):
    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    with pytest.raises(RuntimeError, match="declared server allocation"):
        runner.run(SimpleNamespace(server_execution_ack=runner.ACK))


def test_baseline_reader_uses_only_two_small_metadata_documents(monkeypatch, tmp_path):
    value = config()
    value["origin"]["run_dir"] = str(tmp_path)
    files = []
    def artificial_read(path, **_kwargs):
        files.append(path.relative_to(tmp_path).as_posix())
        common = {"source_commit": value["origin"]["source_commit"], "error": None}
        if files[-1] == "traffic-results/simulation-summary.json":
            return json.dumps({**common, "arms": {"EVENT_INTERNAL_CLOSURE": {"complete": True}}})
        if files[-1] == "independent-analysis/independent-summary.json":
            return json.dumps({**common, "all_independent_physical_checks_passed": True,
                               "all_requested_cells_analyzed": True})
        raise AssertionError("unrequested old evidence accessed")
    monkeypatch.setattr(Path, "read_text", artificial_read)
    result = runner.read_baseline_metadata(tmp_path, value)
    assert files == ["traffic-results/simulation-summary.json", "independent-analysis/independent-summary.json"]
    assert not result["original_physical_readout_repeated"]
    assert not result["original_traffic_solution_repeated"]


def stubbed_runtime(monkeypatch, tmp_path, exact_status, fine_complete):
    value = config()
    base, parameters, design = runner.prepare_design(value)
    path = tmp_path / "artificial-config.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "ARTIFICIAL_ONLY")
    monkeypatch.setattr(runner, "environment", lambda: {"t1_reference_allocation_id": "ARTIFICIAL_ONLY"})
    monkeypatch.setitem(sys.modules, "resource", SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _: SimpleNamespace(ru_maxrss=1)))
    monkeypatch.setitem(sys.modules, "signal", SimpleNamespace(SIGALRM=0, ITIMER_REAL=0, signal=lambda *a: None, setitimer=lambda *a: None))
    monkeypatch.setattr(runner, "prepare_design", lambda _: (base, parameters, design))
    monkeypatch.setattr(runner, "read_baseline_metadata", lambda *a: {"ARTIFICIAL_ONLY": True})
    calls = []
    def exact(actual_design, budget):
        calls.append(("exact_stub", actual_design.horizon, budget.maximum_wall_seconds, budget.maximum_events))
    monkeypatch.setattr(runner, "solve_serial_reference", exact)
    monkeypatch.setattr(runner, "serial_boundary_record", lambda _: hand_record(exact_status))
    def fine(_parameters, arm_id, dx, dt, horizon, _snapshots, budget, _tolerance, **kwargs):
        calls.append(("fine_stub", arm_id, dx, dt, horizon, budget.maximum_wall_seconds, kwargs["point_capacity_stages"]))
        return SimpleNamespace(arrays=hand_arrays(), complete=fine_complete, status="ARTIFICIAL_ONLY",
                               error=None if fine_complete else "ARTIFICIAL_PREFIX_STOP",
                               physical_checks={"artificial_fixture": True}, diagnostics={})
    monkeypatch.setattr(runner, "run_grid", fine)
    args = SimpleNamespace(config=path, input_run_dir=tmp_path / "not-real-baseline",
                           output_dir=tmp_path / "artificial-output", source_commit="ARTIFICIAL_ONLY",
                           server_execution_ack=runner.ACK)
    return args, calls


def test_stubbed_single_new_exact_and_fine_keep_output_contract_without_witness_verdict(monkeypatch, tmp_path):
    args, calls = stubbed_runtime(monkeypatch, tmp_path, "SERIAL_BOUNDARIES_CLOSED", True)
    assert runner.run(args) == 0
    summary = json.loads((args.output_dir / "simulation-summary.json").read_text())
    boundaries = json.loads((args.output_dir / "reference-boundaries.json").read_text())
    assert summary["all_requested_construction_completed"]
    assert summary["new_exact_solution_count"] == summary["new_ctm_solution_count"] == 1
    assert summary["environment"]["t1_reference_allocation_id"] == "ARTIFICIAL_ONLY"
    assert list(boundaries["arms"]) == ["CLEAR_AT_1424"]
    assert calls[0] == ("exact_stub", Q(1500), 15., 20000)
    assert calls[1] == ("fine_stub", "CLEAR_AT_1424", 6.25, .25, 1500., 30.,
                        ((0., 1200., 1.), (1200., 1424., 0.), (1424., 1500., 1.)))
    assert summary["arms"]["CLEAR_AT_1424"]["grid_results"][0]["npz_filename"] == "CLEAR_AT_1424_CTM_FINE.npz"
    assert not summary["scientific_witness_validated"]
    assert not summary["independent_comparison_completed"]


@pytest.mark.parametrize("exact_status,fine_complete,ctm_count", [
    ("UNRESOLVED", True, 0), ("SERIAL_BOUNDARIES_CLOSED", False, 1),
])
def test_stubbed_stop_preserves_new_prefix_does_not_retry(monkeypatch, tmp_path, exact_status, fine_complete, ctm_count):
    args, calls = stubbed_runtime(monkeypatch, tmp_path, exact_status, fine_complete)
    assert runner.run(args) == 2
    summary = json.loads((args.output_dir / "simulation-summary.json").read_text())
    boundaries = json.loads((args.output_dir / "reference-boundaries.json").read_text())
    assert summary["error"] is not None and not summary["all_requested_construction_completed"]
    assert summary["new_exact_solution_count"] == 1 and summary["new_ctm_solution_count"] == ctm_count
    assert len(calls) == 1 + ctm_count
    assert boundaries["arms"]["CLEAR_AT_1424"]["status"] == exact_status
    assert (args.output_dir / "CLEAR_AT_1424_CTM_FINE.npz").exists() == bool(ctm_count)
