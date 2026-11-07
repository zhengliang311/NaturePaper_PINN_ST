"""Artificial interface receipts only; no traffic and no remote execution."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import json
import subprocess
import sys
from unittest.mock import patch

import pytest

PATH = Path(__file__).resolve().parents[1] / "scripts/remote/run_t1_historical_closure_evaluation.py"
spec = importlib.util.spec_from_file_location("closure_parent_fixture", PATH)
parent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(parent)


def test_fixed_whole_event_identity():
    assert parent.identity("event", 399)["event_id"] == "CLOSURE_Q3_0399"
    assert parent.identity("sides", None) == {"mode": "sides", "role": parent.ROLE}
    for mode, index in (("event", -1), ("event", 400), ("event", True), ("sides", 0)):
        with pytest.raises(ValueError):
            parent.identity(mode, index)


def test_summary_needs_actual_complete_identity_and_source():
    ident = parent.identity("event", 0)
    summary = {**ident, "source_commit": "fixed", "status": "COMPLETE", "error": None,
               "all_requested_checks_passed": True}
    assert parent.summary_complete(summary, ident, "fixed")
    for key, bad in (("event_index", 1), ("role", "old_tune"), ("source_commit", "old"),
                     ("status", "PARTIAL"), ("error", {"message": "budget"}),
                     ("all_requested_checks_passed", False)):
        assert not parent.summary_complete({**summary, key: bad}, ident, "fixed")


def test_constructor_dependency_set_has_both_arms_and_saved_choice(tmp_path):
    paths = parent.constructor_artifacts(tmp_path, "event")
    assert {"KEEP", "CUTOFF1536", "selection", "visible-packet", "event-truth"} <= paths.keys()
    assert parent.constructor_artifacts(tmp_path, "sides").keys() == {
        "summary", "readout", "log", "S2_LOW_CUTOFF1536", "S2_HIGH_CUTOFF1536"}


def fake_attempt(tmp_path, *, fail_first=False, source_dirty=False):
    repo = tmp_path / "source"
    config = repo / parent.CONFIG
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({"sampling": {"event_count": 400}, "scope": "finite_fixture",
        "budget": {}, "physical_design_path": "physical.json", "supply_population_path": "population.json"}))
    for name in ("physical.json", "population.json"):
        (repo / name).write_text("{}")
    expected = {"cpu_affinity": [7], "thread_environment": {
        "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}}
    profile = repo / "profile.json"
    profile.write_text(json.dumps({"design_path": parent.CONFIG, "expected_runtime": expected}))
    args = SimpleNamespace(mode="event", event_index=0, config=config, runtime_profile=profile,
        output_dir=tmp_path / "new_run", cpu=7, run_id="fixture-run", allocation_id="fixture-allocation",
        source_commit="fixed")
    calls = []

    def write(path, value):
        with path.open("x") as out:
            json.dump(value, out)

    def process(**kwargs):
        index = len(calls)
        calls.append(kwargs)
        for key, path in kwargs["output_paths"].items():
            path.parent.mkdir(parents=True, exist_ok=True)
            doc = {**parent.identity("event", 0), "source_commit": "fixed", "status": "COMPLETE",
                   "all_requested_checks_passed": True, "error": None, "actual_new_reference_count": 2,
                   "actual_physical_readout_count": 2}
            write(path, doc if key == "summary" else {})
        return {"exit_code": 2 if fail_first and index == 0 else 0}

    helpers = SimpleNamespace(_process_evidence=process, _utc_now=lambda: "fixture",
        runtime=lambda keys: expected, source=lambda: {"commit": "fixed", "dirty": source_dirty}, write=write)
    matchers = SimpleNamespace(child_matches=lambda *a: True, inputs_unchanged=lambda r: True)
    with patch.object(parent, "REPO", repo), patch.object(parent.platform, "system", return_value="Linux"), \
         patch.object(parent, "run_dependencies", return_value=(helpers, matchers)), \
         patch.dict(parent.os.environ, {}, clear=False):
        code = parent.run(args)
    completion = json.loads((args.output_dir / "host-completion.json").read_text())
    return code, calls, completion


def test_failed_constructor_never_starts_independent(tmp_path):
    code, calls, completion = fake_attempt(tmp_path, fail_first=True)
    assert code == 3 and len(calls) == 1
    assert completion["actual_child_exit_codes"] == {"construction": 2, "independent": None}
    assert completion["status"] == "FAILED_OR_INCOMPLETE"


def test_source_admission_failure_starts_no_child(tmp_path):
    code, calls, completion = fake_attempt(tmp_path, source_dirty=True)
    assert code == 3 and not calls
    assert completion["actual_child_exit_codes"] == {"construction": None, "independent": None}


def test_complete_pair_records_both_exits_and_passes_inputs(tmp_path):
    code, calls, completion = fake_attempt(tmp_path)
    assert code == 0 and len(calls) == 2
    assert completion["actual_child_exit_codes"] == {"construction": 0, "independent": 0}
    assert completion["child_inputs_unchanged"] == [True, True]
    assert "constructed_selection" in calls[1]["input_paths"]
    assert "constructed_CUTOFF1536" in calls[1]["input_paths"]


def test_supervisor_refuses_existing_run_without_launch(tmp_path):
    output = tmp_path / "run"
    output.mkdir()
    args = SimpleNamespace(mode="event", event_index=0, parent_receipt_dir=tmp_path / "receipts",
        output_dir=output, source_commit="fixed", run_id="run", allocation_id="allocation")
    with patch.object(parent, "REPO", tmp_path / "source"), \
         patch.object(parent.platform, "system", return_value="Linux"), patch.object(parent.subprocess, "Popen") as popen:
        assert parent.supervise(args, ["--supervise"]) == 3
    popen.assert_not_called()
    record = json.loads((args.parent_receipt_dir / "parent-exit.json").read_text())
    assert record["status"] == "REFUSED_EXISTING_OUTPUT" and record["actual_parent_exit_code"] is None


def real_dependency_subprocess(body):
    # Windows lacks resource. Only this unused OS module is represented; both
    # project modules and their imports execute from their real source files.
    bootstrap = """
import importlib, json, runpy, sys, types
from pathlib import Path
parent_path = Path(sys.argv[1])
if sys.platform == 'win32':
    sys.modules['resource'] = types.ModuleType('resource')
sys.path.insert(0, str(parent_path.parent))
import run_t1_historical_closure_evaluation as parent
import run_t1_signal_reference_attempt
wrong = importlib.import_module('run_t1_two_signal_supply_loss_reference')
assert Path(wrong.__file__).resolve() == parent_path.parents[1] / 'run_t1_two_signal_supply_loss_reference.py'
assert not hasattr(wrong, 'child_matches')
"""
    result = subprocess.run([sys.executable, "-B", "-c", bootstrap + body, str(PATH)],
                            cwd=PATH.parents[2], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def test_runtime_dependencies_resolve_real_remote_module_despite_cached_constructor():
    output = real_dependency_subprocess("""
sys.argv = [str(parent_path), '--check-runtime-imports']
runpy.run_path(str(parent_path), run_name='__main__')
""")
    record = json.loads(output)
    assert Path(record["matchers_module"]) == PATH.with_name("run_t1_two_signal_supply_loss_reference.py")
    assert Path(record["evidence_module"]) == PATH.with_name("run_t1_signal_reference_attempt.py")
    assert record["required_callables_available"] is True and record["new_traffic_solutions"] == 0


def test_runtime_dependencies_reach_real_run_input_check_without_traffic():
    output = real_dependency_subprocess("""
from types import SimpleNamespace
args = SimpleNamespace(mode='event', event_index=0, config=parent_path,
    runtime_profile=parent_path, output_dir=parent_path, cpu=0, run_id='fixture', allocation_id='fixture')
try:
    parent.run(args)
except ValueError as exc:
    assert str(exc) == 'fixed source configuration, current host profile and isolated server output required'
    print('ACTUAL_RUN_DEPENDENCIES_RESOLVED_BEFORE_ZERO_TRAFFIC_INPUT_REFUSAL')
else:
    raise AssertionError('invalid artificial inputs should be refused before source or output access')
""")
    assert "ACTUAL_RUN_DEPENDENCIES_RESOLVED" in output
