"""Artificial entry records only: no traffic solver, remote files or SSH."""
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
import read_t1_propagation_memory as constructor
import analyze_t1_propagation_memory as independent


def prediction(first):
    return {"predicted_receiving_loss": first is not None,
            "first_interval_s": None if first is None else [str(first), str(Q(first) + 1)],
            "positive_pressure_intervals_s": [] if first is None else [[str(first), str(Q(first) + 1)]],
            "exact_physical_receiving_equivalence_claimed": False}


@pytest.mark.parametrize("predicted,observed,error,match", [
    (None, None, None, True), (None, ["12", "13"], None, False),
    ("10", None, None, False), ("10", ["12", "13"], "2", True),
])
def test_missing_or_false_occurrence_is_not_zero_timing_error(predicted, observed, error, match):
    legacy = {("D060", "J2", method): {"observed_first_time_s": None if observed is None else observed[0],
              "observed_receiving_loss": observed is not None} for method in constructor.METHODS}
    a = constructor.compare("D060", "J2", prediction(predicted), observed, legacy)
    b = independent.comparison("D060", "J2", prediction(predicted), observed)
    assert a == b and a["first_time_absolute_error_s"] == error and a["occurrence_match"] == match


def test_ordering_keeps_missing_and_inverted_cases():
    assert independent.pattern([None, None]) == "NONE"
    assert independent.pattern([None, "1"]) == "J1_ONLY"
    assert independent.pattern(["2", "1"]) == "J1_BEFORE_J2"
    assert independent.pattern(["1", "1"]) == "SIMULTANEOUS"


@pytest.fixture
def artificial_run(tmp_path, monkeypatch):
    monkeypatch.setattr(constructor.platform, "system", lambda: "Linux")
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "ARTIFICIAL")
    monkeypatch.setitem(sys.modules, "resource", SimpleNamespace(RUSAGE_SELF=0,
        getrusage=lambda _: SimpleNamespace(ru_maxrss=0)))
    monkeypatch.setattr(signal, "SIGALRM", 14, raising=False)
    monkeypatch.setattr(signal, "ITIMER_REAL", 0, raising=False)
    monkeypatch.setattr(signal, "signal", lambda *args: None)
    monkeypatch.setattr(signal, "setitimer", lambda *args: None, raising=False)
    for module in (constructor, independent):
        monkeypatch.setattr(module, "environment", lambda: {"t1_reference_allocation_id": "ARTIFICIAL"})
    config = json.loads((ROOT / "configs/physics/t1_propagation_memory_readout_design.json").read_text(encoding="utf-8"))

    def write(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    reference = {}
    legacy = []
    for arm in constructor.ARMS:
        reference[arm] = {"continuous_reference": {"nodes": {
            node: {"first_positive_loss_interval_s": ["12", "13"] if node == "J2" else None}
            for node in constructor.NODES}}}
        for node in constructor.NODES:
            for method in constructor.METHODS:
                legacy.append({"arm_id": arm, "node_id": node, "comparator": method,
                    "observed_first_time_s": "12" if node == "J2" else None,
                    "observed_receiving_loss": node == "J2", "predicted_first_time_s": None,
                    "predicted_receiving_loss": False, "occurrence_match": node != "J2",
                    "first_time_absolute_error_s": None, "first_time_within_tolerance": None})
    for name, origin in config["origins"].items():
        origin["run_dir"] = str(tmp_path / name)
        root = Path(origin["run_dir"])
        write(root / "host-completion.json", {"status": "COMPLETED", "source": {"commit": origin["source_commit"]},
             "actual_child_exit_code": 0, "actual_independent_exit_code": 0})
        write(root / "independent-analysis/independent-summary.json", {
            "source_commit": origin["source_commit"], "error": None,
            "all_requested_cells_analyzed": True, "all_independent_physical_checks_passed": True,
            "all_requested_checks_passed": True, "arms": reference,
            "predictor_occurrence_and_timing_rows": legacy})
    write(Path(config["origins"]["baseline"]["run_dir"]) / config["origins"]["baseline"]["boundary_file"], {
        "status": "SERIAL_BOUNDARIES_CLOSED", "error": None, "completed_until_s": "5400",
        "boundaries": [[{"start_s": "0", "end_s": "5400", "initial_count_veh": "0", "rate_veh_per_s": "0"}]] * 5})
    path = tmp_path / "config.json"
    write(path, config)

    def core(_boundaries, _design, duration, *, cut_budget):
        cut_budget["used"] += 2
        return {"duration_s": duration, "comparator": "phase_instant_storage",
            "nodes": {node: prediction("10" if node == "J2" else None) for node in constructor.NODES},
            "decomposition": {node: {"checked_union_endpoint_count": 2, "max_abs_identity_residual_veh": "0",
                                     "probes": []} for node in constructor.NODES}}, {"fixture": "ARTIFICIAL"}

    def probes(context, times):
        assert context == {"fixture": "ARTIFICIAL"}
        return {node: [{"time_s": str(t), "identity_residual_veh": "0"} for t in values]
                for node, values in times.items()}

    monkeypatch.setattr(constructor, "read_propagation_memory", core)
    monkeypatch.setattr(independent, "independent_propagation_memory_readout", core)
    monkeypatch.setattr(constructor, "evaluate_decomposition", probes)
    monkeypatch.setattr(independent, "evaluate_decomposition", probes)
    args = SimpleNamespace(config=path, output_dir=tmp_path / "constructed", source_commit="ARTIFICIAL",
                           server_execution_ack=constructor.ACK)
    analysis = SimpleNamespace(config=path, input_dir=args.output_dir, output_dir=tmp_path / "independent",
                               source_commit="ARTIFICIAL")
    return args, analysis


def test_all_predictions_saved_before_any_event_endpoint_read(artificial_run, monkeypatch):
    args, analysis = artificial_run
    original = constructor.read_endpoints
    def endpoints(config):
        saved = json.loads((args.output_dir / "predictions.json").read_text())
        assert saved["event_endpoints_read"] is False and tuple(saved["predictions"]) == constructor.ARMS
        return original(config)
    monkeypatch.setattr(constructor, "read_endpoints", endpoints)
    assert constructor.run(args) == 0
    # An independent pass cannot invoke the constructor, even incidentally.
    monkeypatch.setattr(constructor, "read_propagation_memory", lambda *a, **kw: pytest.fail("constructor called"))
    assert independent.run(analysis) == 0
    source = json.loads((analysis.output_dir / "scientific-source-data.json").read_text())
    assert len(source["rows"]) == 8
    text = json.dumps(source)
    assert "source_commit" not in text and "arm_id" not in text
    assert source["rows"][0]["pressure_terms_at_selected_times"] == [
        {"time_s": "10", "identity_residual_veh": "0"}, {"time_s": "12", "identity_residual_veh": "0"}]


def test_independent_rejects_modified_new_comparison(artificial_run):
    args, analysis = artificial_run
    assert constructor.run(args) == 0
    path = args.output_dir / "propagation-readout.json"
    saved = json.loads(path.read_text())
    saved["rows"][0]["first_time_absolute_error_s"] = "0"
    path.write_text(json.dumps(saved))
    assert independent.run(analysis) == 2
    summary = json.loads((analysis.output_dir / "independent-summary.json").read_text())
    assert summary["scientific_status"] == "PARTIAL"
    assert not (analysis.output_dir / "scientific-source-data.json").exists()


def test_construction_failure_keeps_partial_and_never_reads_endpoints(artificial_run, monkeypatch):
    args, _ = artificial_run
    original = constructor.read_propagation_memory
    def stop(boundaries, design, duration, *, cut_budget):
        if duration == "300":
            raise RuntimeError("ARTIFICIAL_BUDGET_STOP")
        return original(boundaries, design, duration, cut_budget=cut_budget)
    monkeypatch.setattr(constructor, "read_propagation_memory", stop)
    monkeypatch.setattr(constructor, "read_endpoints", lambda *a: pytest.fail("endpoint opened after failure"))
    assert constructor.run(args) == 2
    saved = json.loads((args.output_dir / "propagation-readout.json").read_text())
    assert tuple(saved["predictions"]) == ("D060", "D180") and saved["row_count"] == 0
    assert not (args.output_dir / "predictions.json").exists()


def test_fixed_budget_and_cli_do_not_accept_expansion(artificial_run):
    args, _ = artificial_run
    config = constructor.read_config(args.config)
    config["budget"]["maximum_joint_cut_and_root_events_per_child"] = 20001
    args.config.write_text(json.dumps(config))
    with pytest.raises(ValueError, match="budget changed"):
        constructor.read_config(args.config)
    parsed = independent.parser().parse_args(["--config", "c", "--input-dir", "i",
        "--output-dir", "o", "--source-commit", "ARTIFICIAL"])
    assert parsed.input_dir == Path("i") and parsed.output_dir == Path("o")
