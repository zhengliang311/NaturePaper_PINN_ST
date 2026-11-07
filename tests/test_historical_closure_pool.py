"""Finite metadata and mocked process receipts only; no traffic or SSH."""
from copy import deepcopy
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import mock_open, patch

import pytest

ROOT = Path(__file__).resolve().parents[1]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


P = module("historical_closure_pool_fixture", "scripts/remote/run_t1_historical_closure_pool.py")
F = module("historical_closure_metadata_fixture", "tests/test_historical_closure_manifest.py")


def row_and_receipt():
    row = F.build(*F.fixture())["events"][0]
    receipt = {k: row[k] for k in ("mode", "role", "event_id", "event_index", "run_id", "allocation_id")}
    receipt.update(source_commit=F.COMMIT, status="PARENT_EXITED", actual_parent_exit_code=0,
                   parent_pid=1234, error=None)
    return row, receipt


def test_receipt_requires_actual_exit_and_exact_allocation():
    row, receipt = row_and_receipt()
    assert P.receipt_matches(row, receipt, F.COMMIT)
    for key, value in (("actual_parent_exit_code", None), ("status", "TECHNICAL_TIMEOUT"),
                       ("allocation_id", "another"), ("event_index", 1), ("source_commit", "old")):
        assert not P.receipt_matches(row, {**receipt, key: value}, F.COMMIT)


def test_command_cannot_bypass_supervision_or_change_event():
    row, _ = row_and_receipt()
    P.check_command(row, F.COMMIT)
    for fault in ("supervise", "event", "thread"):
        bad = deepcopy(row)
        if fault == "supervise": bad["argv"].remove("--supervise")
        elif fault == "event": bad["argv"][-1] = "399"
        else: bad["environment"]["OMP_NUM_THREADS"] = "2"
        with pytest.raises(ValueError):
            P.check_command(bad, F.COMMIT)


def test_whole_event_calls_parent_once_and_retains_real_exit():
    row, receipt = row_and_receipt()
    with patch.object(P.Path, "exists", return_value=False), patch.object(P.Path, "is_file", return_value=False), \
         patch.object(P.Path, "open", mock_open()), patch.object(P, "read_json", return_value=receipt), \
         patch.object(P, "write_new") as write, \
         patch.object(P.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as process:
        result = P.run_one(row, F.COMMIT, "/fixture/pool", "/usr/bin:/bin")
    assert result["status"] == "PARENT_COMPLETED" and result["actual_parent_exit_code"] == 0
    assert process.call_count == 1 and process.call_args.args == (row["argv"],)
    assert process.call_args.kwargs["env"]["OMP_NUM_THREADS"] == "1"
    assert "timeout" not in process.call_args.kwargs  # Current parent owns group timeout and reaping.
    write.assert_called_once()


def test_existing_output_refused_without_process_or_receipt_overwrite():
    row, _ = row_and_receipt()
    with patch.object(P.Path, "exists", return_value=True), patch.object(P, "write_new") as write, \
         patch.object(P.subprocess, "run") as process:
        result = P.run_one(row, F.COMMIT, "/fixture/pool", "/usr/bin:/bin")
    assert result["status"] == "REFUSED_EXISTING_OUTPUT" and result["actual_parent_exit_code"] is None
    process.assert_not_called()
    assert str(write.call_args.args[0]).endswith("CLOSURE_Q3_0000-pool-attempt.json")


def test_nonzero_parent_consumes_only_one_attempt():
    row, receipt = row_and_receipt()
    receipt["actual_parent_exit_code"] = 3
    with patch.object(P.Path, "exists", return_value=False), patch.object(P.Path, "is_file", return_value=False), \
         patch.object(P.Path, "open", mock_open()), patch.object(P, "read_json", return_value=receipt), \
         patch.object(P, "write_new"), \
         patch.object(P.subprocess, "run", return_value=SimpleNamespace(returncode=3)) as process:
        result = P.run_one(row, F.COMMIT, "/fixture/pool", "/usr/bin:/bin")
    assert result["status"] == "FAILED_OR_INCOMPLETE" and result["actual_parent_exit_code"] == 3
    assert process.call_count == 1


def test_slot_order_is_fixed_and_technical_failure_is_not_replaced():
    rows = F.build(*F.fixture())["events"][:3]
    calls = []

    def runner(row, *_):
        calls.append(row["event_id"])
        return {"event_id": row["event_id"], "status": "FAILED_OR_INCOMPLETE", "supported_main_equality_failure": None}

    with patch.object(P.Path, "exists", return_value=False):
        results = P.run_slot(rows, F.COMMIT, "/fixture/pool", "/usr/bin", "/fixture/stop", runner)
    assert calls == [r["event_id"] for r in rows] and len(results) == 3


def test_explicit_scientific_failure_stops_unstarted_events_without_changing_denominator():
    rows = F.build(*F.fixture())["events"][:3]
    state, calls = {"stop": False}, []

    def runner(row, *_):
        calls.append(row["event_id"])
        return {"event_id": row["event_id"], "status": "SUPPORTED_MAIN_EQUALITY_FAILURE", "supported_main_equality_failure": True}

    def mkdir(*_, **__):
        state["stop"] = True

    with patch.object(P.Path, "exists", side_effect=lambda: state["stop"]), \
         patch.object(P.Path, "mkdir", side_effect=mkdir), patch.object(P, "write_new") as write:
        results = P.run_slot(rows, F.COMMIT, "/fixture/pool", "/usr/bin", "/fixture/stop", runner)
    assert calls == [rows[0]["event_id"]]
    assert len(results) == 3 and [r["event_id"] for r in results] == [r["event_id"] for r in rows]
    assert all(r["status"] == "NOT_STARTED_SCIENTIFIC_STOP" for r in results[1:])
    assert str(write.call_args_list[0].args[0]).endswith("first-failure.json")


def test_independent_failure_field_is_read_only_from_matching_identity():
    row, receipt = row_and_receipt()
    small = {k: receipt[k] for k in ("source_commit", "mode", "role", "event_id", "event_index")}
    small.update(environment={"analysis_allocation_id": row["allocation_id"]}, supported_main_equality_failure=True)
    for matching in (True, False):
        current = deepcopy(small)
        if not matching: current["event_index"] = 399
        with patch.object(P.Path, "exists", return_value=False), patch.object(P.Path, "is_file", return_value=True), \
             patch.object(P.Path, "open", mock_open()), patch.object(P, "read_json", side_effect=[receipt, current]), \
             patch.object(P, "write_new"), patch.object(P.subprocess, "run", return_value=SimpleNamespace(returncode=0)):
            result = P.run_one(row, F.COMMIT, "/fixture/pool", "/usr/bin")
        assert result["supported_main_equality_failure"] is (True if matching else None)
