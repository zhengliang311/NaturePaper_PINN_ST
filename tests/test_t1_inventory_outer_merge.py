"""Artificial receipt/row fixtures only; no traffic generation or real events."""
from copy import deepcopy
from fractions import Fraction as Q
import json
from pathlib import Path

import pytest

import summarize_t1_inventory_outer_evaluation as merge

COMMIT = "a" * 40
CONFIG = json.loads((merge.ROOT / "configs/physics/t1_inventory_outer_evaluation_design.json").read_text())


def runtime(index=0):
    return {"system": "Linux", "machine": "x86_64", "kernel": "fixture-kernel",
        "hostname": f"node{4 + index % 3:03d}", "python_executable": "/fixture/bin/python",
        "python_version": "3.11.15", "numpy_version": "2.4.4", "numpy_file": "/fixture/numpy/__init__.py",
        "float64_itemsize": 8, "cpu_affinity": [index // 3], "thread_environment": {"OMP_NUM_THREADS": "1"}}


def manifest():
    return {"scope": merge.SCOPE, "source_commit": COMMIT, "environment_group": merge.GROUP,
        "entries": [{**merge.identity(i), "run_dir": f"/copied/OUTER_{i:04d}",
            "origin_run_dir": f"/original/OUTER_{i:04d}", "node": f"node{4 + i % 3:03d}", "cpu": i // 3,
            "runtime_profile": f"configs/environments/fixture_node{4+i%3:03d}.json",
            "parent_receipt_dir": f"/copied/receipt_{i:04d}", "expected_runtime": runtime(i)} for i in range(256)]}


def child_env(index, analysis=False):
    rt = runtime(index)
    return {"hostname": rt["hostname"], "machine": rt["machine"], "kernel_release": rt["kernel"],
        "python_executable": rt["python_executable"], "python": rt["python_version"] + " fixture",
        "numpy": rt["numpy_version"], "numpy_module_file": rt["numpy_file"],
        "cpu_affinity": rt["cpu_affinity"], "thread_environment": rt["thread_environment"],
        "ppid": 1000 + index, "pid": 2000 + index,
        "analysis_allocation_id" if analysis else "measurement_allocation_id": f"allocation-{index}"}


def scientific_rows(index):
    result = []
    for method in merge.METHODS:
        lo, hi = {"STORAGE": (Q(0), Q(75, 2)), "CAUSAL_COUNTS": (Q(5), Q(25)),
                  "CAUSAL_COUNTS_PLUS_DENSITY": (Q(8), Q(12))}[method]
        for issue in merge.ISSUES:
            for road in merge.ROADS:
                width = (hi - lo) / merge.STORAGE
                result.append({**merge.identity(index), "method_id": method, "issue_time_s": issue,
                    "road": road, "status": "FEASIBLE", "lower_exact": str(lo), "upper_exact": str(hi),
                    "lower_vehicles": float(lo), "upper_vehicles": float(hi), "reference_inventory_exact": "10",
                    "reference_inventory_vehicles": 10.0, "reference_contained": True,
                    "width_fraction_of_storage_exact": str(width), "width_fraction_of_storage": float(width),
                    "full_storage": method == "STORAGE"})
    return result


def records(index=0):
    ident = merge.identity(index)
    source = {"commit": COMMIT, "dirty": False, "status_porcelain": ""}
    common = {**ident, "evidence_scope": merge.SCOPE, "source": source, "runtime": runtime(index),
        "allocation_id": f"allocation-{index}", "run_id": f"run-{index}", "parent_pid": 1000+index,
        "scientific_config": "/source/config.json", "runtime_profile": "/source/runtime.json"}
    pre = {**deepcopy(common), "admitted": True, "runtime_mismatch": {}}
    host = {**deepcopy(common), "allocation_id_after": common["allocation_id"],
        "status": "COMPLETED", "all_requested_checks_passed": True, "runtime_and_source_unchanged": True,
        "child_runtime_and_allocation_match": [True] * 3, "child_inputs_unchanged": [True] * 3,
        "process_record_failure": None, "actual_child_exit_codes": {"generation": 0, "inference": 0, "independent": 0},
        "actual_generation_exit_code": 0, "actual_inference_exit_code": 0, "actual_independent_exit_code": 0}
    parent = {**ident, "source_commit": COMMIT, "actual_parent_exit_code": 0, "timed_out": False,
        "node": f"node{4+index%3:03d}", "cpu": index//3, "run_dir": f"/original/OUTER_{index:04d}", "parent_pid": 1000+index}
    documents = {"preflight": pre, "host": host, "parent": parent}
    for i, stage in enumerate(("generation", "inference", "independent")):
        documents[f"p{i}"] = {"exit_code": 0, "launch_error": None, "process_role": stage.upper(),
            "input_state_before": {"design": {"state": "REGULAR_FILE", "byte_count": 3}},
            "input_state_after": {"design": {"state": "REGULAR_FILE", "byte_count": 3}},
            "arguments": ["python", "--event-index", str(index), "--source-commit", COMMIT,
                          "--allocation-id", f"allocation-{index}"]}
        documents[stage] = {**ident, "source_commit": COMMIT, "scope": merge.SCOPE, "error": None,
            "all_requested_checks_passed": True, "elapsed_seconds": .1, "peak_rss_mib": 20,
            "environment": child_env(index, analysis=stage == "independent")}
    documents["generation"]["event_status"] = "SERIAL_BOUNDARIES_CLOSED"
    documents["generation"].update(new_continuous_solutions=1, new_ctm_solutions=0)
    documents["inference"].update(evaluation_labels_read=False, graph_count=3, new_continuous_solutions=0, new_ctm_solutions=0,
        panel_statuses=[{"issue_time_s": t, "method_id": m, "status": "FEASIBLE"} for t in merge.ISSUES for m in merge.METHODS])
    documents["independent"].update(status="COMPLETE", all_independent_physical_checks_passed=True,
        new_traffic_solutions=0, fit_or_calibration=False, action_selection=False, current_supply_loss_interval=["0", "1"],
        future_recovery_intervals=[["0", "1"]] * 3, joint_history_or_control_guarantee=False,
        rows=scientific_rows(index), event_metrics={"untrusted_fixture": "ignore this"},
        paired_width_reduction={"untrusted_fixture": "ignore this"})
    documents["scientific"] = deepcopy(documents["independent"])
    documents["independent"].update(physical_readout_count=1, inference_certificate_checks_completed=True)
    return documents


def loaded_records(docs_by_index):
    reverse = {value: key for key, value in merge.FILES.items()}
    def load(path):
        parts = path.as_posix().split("/")
        folder = parts[2]
        index = int(folder.rsplit("_", 1)[-1])
        if index not in docs_by_index:
            raise FileNotFoundError("artificial missing event")
        return docs_by_index[index]["parent" if folder.startswith("receipt_") else reverse["/".join(parts[3:])]]
    return load


def one(doc=None):
    m = manifest()
    return merge.verify_event(m["entries"][0], records() if doc is None else doc, runtime(), COMMIT)


def test_complete_receipt_and_exact_rows_recompute_without_reported_metrics():
    result = one()
    assert len(result) == 27
    assert result["CAUSAL_COUNTS", "1270", "R1"]["width"] == Q(8, 15)


@pytest.mark.parametrize("change", [
    lambda m: m["entries"].__setitem__(255, deepcopy(m["entries"][0])),
    lambda m: m["entries"][1].update(event_id="OUTER_0000"),
    lambda m: m["entries"][1].update(run_dir=m["entries"][0]["run_dir"]),
    lambda m: m["entries"][1].update(origin_run_dir=m["entries"][0]["origin_run_dir"]),
    lambda m: m["entries"].pop(),
    lambda m: m["entries"][0].update(role="tune"),
    lambda m: m.update(environment_group="GPU2_DIFFERENT_ENVIRONMENT"),
    lambda m: m["entries"][1]["expected_runtime"].update(numpy_version="different"),
])
def test_manifest_conflict_refuses_merge_before_read(change):
    m = manifest()
    change(m)
    with pytest.raises(ValueError):
        merge.collect(m, CONFIG, COMMIT, load=lambda _: pytest.fail("must not read records"))


@pytest.mark.parametrize("change", [
    lambda d: d["p2"].update(exit_code=2),
    lambda d: d["parent"].update(actual_parent_exit_code=3),
    lambda d: d["parent"].update(timed_out=True),
    lambda d: d["parent"].update(run_dir="/another/attempt"),
    lambda d: d["parent"].update(parent_pid=888),
    lambda d: d["host"].update(allocation_id_after="other"),
    lambda d: d["independent"].update(status="NOT_EVALUABLE"),
    lambda d: d["inference"].update(evaluation_labels_read=True),
    lambda d: d["p1"]["input_state_after"]["design"].update(byte_count=4),
    lambda d: d["generation"].update(elapsed_seconds=31),
    lambda d: d["independent"]["environment"].update(numpy="different"),
    lambda d: d["preflight"]["runtime"].update(numpy_version="different"),
])
def test_partial_or_mismatched_attempt_never_accepted(change):
    d = records()
    change(d)
    with pytest.raises(ValueError):
        one(d)


@pytest.mark.parametrize("change", [
    lambda rows: rows[0].update(road="R4"),
    lambda rows: rows[1].update(road="R1"),
    lambda rows: rows[1].update(event_id="OUTER_0001"),
    lambda rows: rows[9].update(reference_inventory_exact="11", reference_inventory_vehicles=11.0),
    lambda rows: rows[9].update(reference_contained=False),
    lambda rows: rows[9].update(width_fraction_of_storage=0),
])
def test_mislabeled_or_inconsistent_scientific_rows_rejected(change):
    rows = scientific_rows(0)
    change(rows)
    with pytest.raises(ValueError):
        merge.verify_rows(rows, merge.identity(0))


def empty_density(doc, issue="1270"):
    for key in ("scientific", "independent"):
        for row in doc[key]["rows"]:
            if row["method_id"] == merge.METHODS[2] and row["issue_time_s"] == issue:
                row.update(status="EMPTY", reference_contained=False)
                for field in ("lower_exact", "upper_exact", "lower_vehicles", "upper_vehicles",
                              "width_fraction_of_storage_exact", "width_fraction_of_storage", "full_storage"):
                    row[field] = None
    for p in doc["inference"]["panel_statuses"]:
        if p["method_id"] == merge.METHODS[2] and p["issue_time_s"] == issue:
            p["status"] = "INFEASIBLE"


def test_empty_is_evaluable_noncontainment_not_zero_width_or_failure():
    doc = records()
    empty_density(doc)
    rows = one(doc)
    result = merge.aggregate([rows], [], COMMIT, ci=lambda *_: pytest.fail("partial CI forbidden"))
    density = result["methods"][2]
    assert density["joint_contained_event_count"] == 0
    assert density["empty_target_count"] == 3
    assert density["conditional_width_target_count"] == 6
    assert density["conditional_mean_normalized_width"] == float(Q(8, 75))
    assert result["paired_width_reduction"][1]["eligible_event_count"] == 0


def test_missing_retains_256_denominator_and_never_calls_ci():
    result = merge.collect(manifest(), CONFIG, COMMIT, load=loaded_records({0: records()}),
                           ci=lambda *_: pytest.fail("no complete-subset CI"))
    assert result["status"] == "PARTIAL_FIXED_DENOMINATOR"
    assert result["evaluable_event_count"] == 1
    assert result["not_evaluable_event_count"] == 255
    assert len(result["events"]) == 256 and len(result["target_aggregates"]) == 27
    for row in result["methods"]:
        assert row["joint_coverage"] is None and row["joint_coverage_cp95"] is None
        assert row["joint_coverage_missingness_range"] == [1/256, 1]


def test_independent_exit_two_retained_as_missing_not_noncontainment():
    d = records()
    d["p2"]["exit_code"] = 2
    result = merge.collect(manifest(), CONFIG, COMMIT, load=loaded_records({0: d}))
    assert result["not_evaluable_event_count"] == 256
    assert result["methods"][0]["empty_event_count"] == 0
    assert result["methods"][0]["joint_coverage_missingness_range"] == [0, 1]


def test_complete_batch_calls_cp_only_with_fixed_256_unit_and_stays_small():
    calls = []
    def ci(k, n):
        calls.append((k, n))
        return [.98, 1]
    result = merge.collect(manifest(), CONFIG, COMMIT,
        load=loaded_records({i: records(i) for i in range(256)}), ci=ci)
    assert result["status"] == "COMPLETE"
    assert calls == [(256, 256)] * 3
    assert result["paired_width_reduction"][0]["eligible_event_count"] == 256
    assert result["paired_width_reduction"][0]["mean_event_normalized_width_reduction"] == float(Q(7, 15))
    assert len(json.dumps(result, separators=(",", ":")).encode()) < 262144
    assert result["observed_generated_continuous_solutions"] == 256
    assert result["observed_stage_costs"]["generation"]["observed_event_count"] == 256
    assert result["observed_stage_costs"]["generation"]["elapsed_seconds"]["sum"] == pytest.approx(25.6)
    assert result["events"][0]["method_metrics"][0]["all_nine_contained"] is True


@pytest.mark.parametrize("change", [
    lambda d: d["parent"].update(run_dir="/wrong/attempt"),
    lambda d: d["host"].update(allocation_id="wrong-allocation"),
    lambda d: d["generation"].update(event_id="OUTER_0001"),
    lambda d: d["scientific"].update(source_commit="b" * 40),
    lambda d: d["independent"]["environment"].update(analysis_allocation_id="other"),
    lambda d: d["scientific"]["rows"][0].update(event_index=1),
])
def test_collected_identity_or_attempt_conflict_stops_whole_merge(change):
    d = records()
    change(d)
    with pytest.raises(merge.MergeConflict, match="MERGE_CONFLICT"):
        merge.collect(manifest(), CONFIG, COMMIT, load=loaded_records({0: d}))


def test_partial_costs_are_observed_not_imputed_and_not_scientific_success():
    d = records()
    d["p2"]["exit_code"] = 2
    d["independent"]["elapsed_seconds"] = 90.2
    d["scientific"]["elapsed_seconds"] = 90.2
    result = merge.collect(manifest(), CONFIG, COMMIT, load=loaded_records({0: d}))
    assert result["evaluable_event_count"] == 0
    assert result["observed_generation_event_count"] == 1
    assert result["observed_generated_continuous_solutions"] == 1
    costs = result["observed_stage_costs"]["independent"]
    assert costs["observed_event_count"] == 1 and costs["unobserved_event_count"] == 255
    assert costs["elapsed_seconds"]["sum"] == 90.2


def test_actual_clopper_pearson_endpoints():
    low, high = merge.clopper_pearson(243, 256)
    assert low == pytest.approx(.914727874, abs=1e-8)
    assert high == pytest.approx(.972687475, abs=1e-8)
    assert merge.clopper_pearson(0, 256)[0] == 0
    assert merge.clopper_pearson(256, 256)[1] == 1


def test_server_only_cli(monkeypatch):
    monkeypatch.setattr("sys.argv", ["merge", "--manifest", "unused", "--config", "unused",
        "--source-commit", COMMIT, "--output-dir", "unused"])
    monkeypatch.setattr(merge.platform, "system", lambda: "Windows")
    with pytest.raises(RuntimeError, match="server only"):
        merge.main()
