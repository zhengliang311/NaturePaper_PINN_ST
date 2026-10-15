"""Finite parent-process interfaces; mocked children do not solve traffic."""
import ast
import json
from pathlib import Path
import types

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "scripts/remote/run_t1_lattice_supply_smc.py"
DESIGN = "configs/physics/t1_lattice_supply_smc_development_design.json"
PROFILE = "configs/environments/t1_lattice_supply_smc_cpu_runtime.json"


def artificial_parent(monkeypatch, *, exits=(0, 0), affinity=0, missing_summary=False):
    # Keep the real entry functions and stdlib imports; replace remote process helpers.
    tree = ast.parse(PARENT.read_text(encoding="utf-8"))
    tree.body = [node for node in tree.body
                 if not (isinstance(node, ast.ImportFrom) and node.module in
                         {"run_t1_signal_reference_attempt", "run_t1_two_signal_supply_loss_reference"})
                 and not isinstance(node, ast.If)]
    entry = types.ModuleType("artificial_lattice_parent")
    exec(compile(tree, str(PARENT), "exec"), entry.__dict__)
    entry.REPO = Path("D:/ARTIFICIAL_LATTICE_PARENT/source")
    dataset = Path("D:/ARTIFICIAL_LATTICE_PARENT/inference")
    output = Path("D:/ARTIFICIAL_LATTICE_PARENT/output")
    design = json.loads((ROOT / DESIGN).read_text(encoding="utf-8"))
    design["dataset_run_dir"] = str(dataset)
    profile = json.loads((ROOT / PROFILE).read_text(encoding="utf-8"))
    files = {}
    original_read = Path.read_text
    monkeypatch.setattr(Path, "resolve", lambda path: path)
    monkeypatch.setattr(Path, "mkdir", lambda path, **kwargs: None)
    monkeypatch.setattr(Path, "is_file", lambda path: path in files)
    monkeypatch.setattr(Path, "read_text", lambda path, **kwargs:
                        files[path] if path in files else original_read(path, **kwargs))
    def memory_write(path, text, **kwargs):
        files[path] = text
        return len(text)
    monkeypatch.setattr(Path, "write_text", memory_write)
    for path, value in ((entry.REPO / DESIGN, design), (entry.REPO / PROFILE, profile)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")
    observed = {**profile["expected_runtime"], "cpu_affinity": [affinity]}
    entry.runtime = lambda keys: dict(observed)
    entry.source = lambda: {"commit": "fixed-test-source", "dirty": False, "status_porcelain": ""}
    entry._utc_now = lambda: "2026-10-15T00:00:00Z"
    entry.write = lambda path, value: path.write_text(json.dumps(value), encoding="utf-8")
    entry.inputs_unchanged = lambda record: record["inputs_unchanged"]
    entry.child_matches = lambda summary, runtime, allocation, key: bool(summary) and (
        summary["environment"][key] == allocation and
        summary["environment"]["cpu_affinity"] == runtime["cpu_affinity"])
    calls = []

    def fake_process(**kwargs):
        index = len(calls)
        calls.append(kwargs)
        arguments = kwargs["arguments"]
        allocation = arguments[arguments.index("--allocation-id") + 1]
        key = "measurement_allocation_id" if index == 0 else "analysis_allocation_id"
        summary = {"source_commit": "fixed-test-source", "all_requested_checks_passed": exits[index] == 0,
                   "error": None, "environment": {key: allocation, "cpu_affinity": [affinity]}}
        path = kwargs["output_paths"]["summary"]
        path.parent.mkdir(parents=True, exist_ok=False)
        if not missing_summary:
            path.write_text(json.dumps(summary), encoding="utf-8")
        return {"exit_code": exits[index], "inputs_unchanged": True}

    entry._process_evidence = fake_process
    monkeypatch.setattr(entry.platform, "system", lambda: "Linux")
    monkeypatch.setattr(entry.sys, "argv", [str(PARENT), "--config", str(entry.REPO / DESIGN),
        "--runtime-profile", str(entry.REPO / PROFILE), "--dataset-dir", str(dataset),
        "--output-dir", str(output), "--source-commit", "fixed-test-source",
        "--panel-index", "0", "--cpu", "0"])
    return entry, calls, output


def test_complete_children_and_fixed_panel_arguments(monkeypatch):
    entry, calls, output = artificial_parent(monkeypatch)
    assert entry.main() == 0
    assert [c["process_role"] for c in calls] == ["CONSTRUCTION", "INDEPENDENT_READOUT"]
    for call in calls:
        args = call["arguments"]
        assert args[args.index("--panel-index") + 1] == "0"
        assert args[args.index("--source-commit") + 1] == "fixed-test-source"
    assert calls[0]["environment"]["T1_REFERENCE_ALLOCATION_ID"] == calls[1]["environment"]["T1_REFERENCE_ALLOCATION_ID"]
    result = json.loads((output / "host-completion.json").read_text())
    assert result["status"] == "COMPLETED"
    assert result["actual_child_exit_code"] == result["actual_independent_exit_code"] == 0


def test_partial_constructor_still_receives_independent_readout(monkeypatch):
    entry, calls, output = artificial_parent(monkeypatch, exits=(2, 2))
    assert entry.main() == 3
    assert len(calls) == 2
    result = json.loads((output / "host-completion.json").read_text())
    assert result["status"] == "FAILED_OR_INCOMPLETE"
    assert result["actual_child_exit_code"] == result["actual_independent_exit_code"] == 2
    assert result["process_record_failure"] is None


def test_unexpected_actual_exit_stops_followon(monkeypatch):
    entry, calls, output = artificial_parent(monkeypatch, exits=(1, 0))
    assert entry.main() == 3
    assert len(calls) == 1
    result = json.loads((output / "host-completion.json").read_text())
    assert result["actual_child_exit_code"] == 1
    assert result["actual_independent_exit_code"] is None
    assert result["process_record_failure"] is not None


def test_missing_summary_is_not_success(monkeypatch):
    entry, calls, output = artificial_parent(monkeypatch, missing_summary=True)
    assert entry.main() == 3
    assert len(calls) == 1
    assert json.loads((output / "host-completion.json").read_text())["status"] == "FAILED_OR_INCOMPLETE"


def test_affinity_mismatch_prevents_both_children(monkeypatch):
    entry, calls, output = artificial_parent(monkeypatch, affinity=1)
    assert entry.main() == 3
    assert calls == []
    preflight = json.loads((output / "preflight.json").read_text())
    assert preflight["admitted"] is False
    assert preflight["runtime_mismatch"]["cpu_affinity"] == {"expected": [0], "actual": [1]}


def test_twelve_panel_budget_is_the_sum_not_twelve_full_budgets():
    design = json.loads((ROOT / DESIGN).read_text(encoding="utf-8"))
    budget = design["budget"]
    ns = [n for _issue in design["issue_times_s"] for _observation in design["observation_designs"]
          for n in design["particle_counts"]]
    assert len(ns) == budget["panel_count"] == 12
    assert sum(ns) * (1 + 16 * 3 + 1 + 16 * 4) == budget["maximum_likelihood_callback_evaluations"] == 65664
    assert sum(ns) * 2 == budget["maximum_new_full_horizon_solutions"] == 1152
    assert budget["maximum_new_continuous_solutions"] == 65664 + 1152
    for kind in ("constructor", "independent"):
        assert sum(budget[f"{kind}_wall_seconds_by_particle_count"][str(n)] for n in ns) == budget[f"maximum_{kind}_wall_seconds"] == 16200
