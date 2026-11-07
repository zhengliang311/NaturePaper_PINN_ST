"""Finite artificial ledgers/receipts only; no traffic or saved result analysis."""
from copy import deepcopy
from fractions import Fraction as Q
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("closure_merge", ROOT / "scripts/merge_t1_historical_closure_evaluation.py")
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)
CONFIG = json.loads((ROOT / "configs/physics/t1_historical_closure_independent_evaluation_design.json").read_text(encoding="utf-8"))
COMMIT = "new-fixed-artificial-source"


def demand_ledger(delay=50, attempted=100):
    values = (attempted, attempted-10, attempted-20, 10, 20, 100, 150+delay,
              250+delay, 250, delay, Q(delay, attempted))
    return dict(zip(M.FIELDS, map(str, values)))


def runtime():
    return {"system": "Linux", "machine": "x86_64", "kernel": "fixed-kernel", "hostname": "fixture-node",
            "python_executable": "/fixture/python", "python_version": "3.11.9", "numpy_version": "2.1.0",
            "numpy_file": "/fixture/numpy.py", "float64_itemsize": 8, "cpu_affinity": [23],
            "thread_environment": dict(M.THREADS)}


def child_environment(ident, stage, parent=1234):
    result = {"hostname": "fixture-node", "machine": "x86_64", "kernel_release": "fixed-kernel",
              "python_executable": "/fixture/python", "python": "3.11.9 fixture", "numpy": "2.1.0",
              "numpy_module_file": "/fixture/numpy.py", "cpu_affinity": [23], "ppid": parent,
              "thread_environment": runtime()["thread_environment"]}
    result["measurement_allocation_id" if stage == "construction" else "analysis_allocation_id"] = ident["allocation_id"]
    return result


def entry(index=None):
    suffix = "sides" if index is None else str(index)
    result = {"mode": "sides" if index is None else "event", "role": M.ROLE, "run_id": "run-"+suffix,
              "allocation_id": "allocation-"+suffix, "run_dir": "/artificial/run-"+suffix,
              "parent_exit_path": "/artificial/stage-"+suffix+"/parent-exit.json", "expected_runtime": runtime()}
    result.update(origin_run_dir=result["run_dir"], origin_parent_exit_path=result["parent_exit_path"],
                  collected_run_dir="/collected/run-"+suffix,
                  collected_parent_exit_path="/collected/stage-"+suffix+"/parent-exit.json")
    if index is not None:
        result.update(M.event_identity(index))
    return result


def receipts(ent, support=True):
    ident = {k: ent[k] for k in ("mode", "role", "run_id", "allocation_id")}
    if ent["mode"] == "event":
        ident.update(M.event_identity(ent["event_index"]))
    common = {**ident, "parent_pid": 1234, "runtime": runtime(), "source": {"commit": COMMIT, "dirty": False}}
    docs = {"preflight": {**common, "admitted": True, "runtime_mismatch": {}},
            "host": {**common, "status": "COMPLETED", "all_requested_checks_passed": True,
                "runtime_and_source_unchanged": True, "allocation_id_after": ent["allocation_id"],
                "child_runtime_and_allocation_match": [True, True], "child_inputs_unchanged": [True, True],
                "actual_child_exit_codes": {"construction": 0, "independent": 0},
                "actual_construction_exit_code": 0, "actual_independent_exit_code": 0, "process_record_failure": None},
            "parent": {**ident, "parent_pid": 1234, "actual_parent_exit_code": 0,
                       "status": "PARENT_EXITED", "source_commit": COMMIT, "error": None}}
    for i, stage in enumerate(("construction", "independent")):
        destination = str(Path(ent["run_dir"]) / ("constructor-results" if i == 0 else "independent-analysis"))
        args = ["python", "script.py", "--source-commit", COMMIT, "--mode", ent["mode"],
                "--allocation-id", ent["allocation_id"], "--output-dir", destination]
        if ent["mode"] == "event":
            args += ["--event-index", str(ent["event_index"])]
        docs[f"p{i}"] = {"exit_code": 0, "launch_error": None, "arguments": args,
                         "input_state_before": {"input": {"state": "REGULAR_FILE", "byte_count": 12}},
                         "input_state_after": {"input": {"state": "REGULAR_FILE", "byte_count": 12}}}
        docs[stage] = {**ident, "source_commit": COMMIT, "all_requested_checks_passed": True,
                       "status": "COMPLETE", "error": None, "elapsed_seconds": 1., "peak_rss_mib": 30.,
                       "environment": child_environment(ent, stage)}
        docs[stage]["environment_before"] = deepcopy(docs[stage]["environment"])
        docs[stage]["environment_after"] = deepcopy(docs[stage]["environment"])
    docs["construction"].update(actual_new_reference_count=2, new_ctm_solutions=0, completed_components=2)
    docs["independent"].update(actual_physical_readout_count=2, new_traffic_solutions=0,
                               all_independent_physical_checks_passed=True)
    scientific = {**docs["independent"]}
    if ent["mode"] == "event":
        scientific.update(record_stream_id=f"OBS_627201_{ent['event_index']:04d}",
            selection={"status": "MAIN_PROTECTED" if support else "KEEP", "reason": "FINITE_FIXTURE",
                       "action": "CUTOFF1536" if support else "KEEP", "saved_before_counterfactual": True},
            components={key: {"ledger": demand_ledger(), "maximum_link_inventory_veh": ["10", "12", "9", "5"]}
                        for key in ("KEEP", "CUTOFF1536")},
            complete_main_cumulative_flow_equal=True, decision_to_execution_slack_s="18")
        docs["independent"].update(selection=deepcopy(scientific["selection"]), complete_main_cumulative_flow_equal=True)
    else:
        scientific["components"] = {f"S2_{load}_CUTOFF1536": {"ledger": demand_ledger(40), "maximum_link_inventory_veh": ["10", "12"]}
                                    for load in M.LOADS}
    docs["scientific"] = scientific
    return docs


def fixture(count=2):
    entries = [entry(i) for i in range(count)]
    side = entry()
    old = {"source_commit": M.OLD_SOURCE, "run_dir": CONFIG["reuse_and_independence"]["old_side_only_run_dir"],
           "parent_exit_path": "/artificial/old-stage/parent-exit.json"}
    manifest = {"source_commit": COMMIT, "role": M.ROLE, "events": entries, "sides": side, "old_sides": old,
                "environment_equivalence": {"status": "EXPLICITLY_ADMITTED_FOR_THIS_BATCH",
                                            "numeric_runtime": {key: runtime()[key] for key in M.NUMERIC}}}
    data = {}
    def store(ent, docs):
        for key, name in M.FILES.items():
            data[str(Path(ent["collected_run_dir"]) / name)] = docs[key]
        data[str(Path(ent["collected_run_dir"]) / "independent-analysis" / f"scientific-{ent['mode']}.json")] = docs["scientific"]
        data[str(Path(ent["collected_parent_exit_path"]))] = docs["parent"]
    for i, ent in enumerate(entries):
        store(ent, receipts(ent, support=i % 2 == 0))
    store(side, receipts(side))
    base = Path(old["run_dir"])
    old_common = {"source": {"commit": M.OLD_SOURCE, "dirty": False}, "runtime": runtime(),
                  "run_id": "old-run", "parent_pid": 123, "allocation_id": "old-allocation"}
    data[str(base / "preflight.json")] = {**old_common, "admitted": True, "runtime_mismatch": {}}
    data[str(base / "host-completion.json")] = {**old_common, "status": "COMPLETED",
        "all_requested_checks_passed": True, "runtime_and_source_unchanged": True,
        "child_runtime_and_allocation_match": [True, True], "child_inputs_unchanged": [True, True],
        "actual_child_exit_code": 0, "actual_independent_exit_code": 0, "allocation_id": "old-allocation"}
    data[str(base / "independent-analysis/independent-summary.json")] = {"source_commit": M.OLD_SOURCE,
        "all_requested_checks_passed": True, "error": None, "environment": {"t1_reference_allocation_id": "old-allocation"}}
    data[str(Path(old["parent_exit_path"]))] = {"actual_exit_code": 0, "parent_pid": 123}
    data[str(base / "independent-analysis/scientific-source-data.json")] = {
        "group_columns": ["load", "clearance_s", "action", "group", *M.FIELDS],
        "group_rows": [[load, "1500", "KEEP", group, *demand_ledger().values()]
                       for load in M.LOADS for group in ("SIDE_J1", "SIDE_J2")]}
    def load(path):
        if str(path) not in data:
            raise FileNotFoundError(str(path))
        return deepcopy(data[str(path)])
    return manifest, data, load


def path(manifest, event=0, name="scientific"):
    ent = manifest["events"][event]
    return str(Path(ent["collected_run_dir"]) / ("independent-analysis/scientific-event.json" if name == "scientific" else M.FILES[name]))


def collect(manifest, load):
    emitted = []
    summary, terminals = M.collect(manifest, CONFIG, COMMIT, load=load, emit=emitted.append,
                                  expected_count=len(manifest["events"]))
    return summary, terminals, emitted


class HistoricalClosureMergeTests(unittest.TestCase):
    def test_complete_mother_denominator_and_network_normalization(self):
        manifest, _data, load = fixture()
        summary, terminals, paired = collect(manifest, load)
        self.assertEqual(summary["status"], "COMPLETE")
        self.assertEqual(summary["assigned_event_count"], 2)
        self.assertEqual(summary["support"]["count"], 1)
        self.assertEqual(len(terminals), 2)
        for condition in M.LOADS:
            methods = summary["load_conditions"][condition]["all_evaluable"]["methods"]
            self.assertEqual(methods["KEEP"]["strict_benefit"]["count"], 0)
            self.assertEqual(methods["FIXED_PAST_INFORMATION_RULE"]["strict_benefit"]["count"], 1)
            self.assertEqual(methods["KEEP"]["complete_demand"]["NETWORK"]["ledger_totals"][M.FIELDS[-1]], "1/2")
            self.assertEqual(methods["FIXED_PAST_INFORMATION_RULE"]["delay_change_s_per_attempt_pooled"], "-1/60")
            self.assertEqual(paired[0]["loads"][condition]["FIXED_PAST_INFORMATION_RULE"]["delay_change_s_per_attempt"], Q(-1, 30))

    def test_missing_event_keeps_denominator_without_fabricated_success(self):
        manifest, data, load = fixture()
        del data[path(manifest, 1, "host")]
        summary, terminals, _ = collect(manifest, load)
        self.assertEqual((summary["assigned_event_count"], summary["evaluable_event_count"]), (2, 1))
        self.assertEqual(summary["status"], "PARTIAL_FIXED_DENOMINATOR")
        self.assertIsNone(summary["support"]["rate"])
        self.assertEqual(summary["support"]["missingness_range"], [.5, 1.])
        self.assertIsNone(summary["support"]["clopper_pearson_95"])
        self.assertEqual(terminals[1]["status"], "NOT_EVALUABLE")

    def test_duplicate_manifest_or_attempt_is_a_merge_conflict(self):
        for key in ("event_id", "event_index", "run_dir", "allocation_id", "run_id", "parent_exit_path",
                    "collected_run_dir", "collected_parent_exit_path"):
            with self.subTest(key=key):
                manifest, _data, load = fixture()
                manifest["events"][1][key] = manifest["events"][0][key]
                with self.assertRaises(M.MergeConflict):
                    collect(manifest, load)

    def test_cross_attempt_child_is_not_treated_as_missing(self):
        manifest, data, load = fixture()
        del data[path(manifest, 0, "host")]
        data[path(manifest, 0, "independent")]["environment"]["analysis_allocation_id"] = "other-attempt"
        with self.assertRaises(M.MergeConflict):
            collect(manifest, load)

    def test_process_from_other_output_is_a_conflict(self):
        manifest, data, load = fixture()
        args = data[path(manifest, 0, "p1")]["arguments"]
        args[args.index("--output-dir") + 1] = "/other/independent-analysis"
        with self.assertRaises(M.MergeConflict):
            collect(manifest, load)

    def test_actual_nonzero_exit_or_changed_input_is_not_evaluable(self):
        for kind in ("exit", "input", "budget", "parent"):
            with self.subTest(kind=kind):
                manifest, data, load = fixture()
                if kind == "exit":
                    data[path(manifest, 0, "p1")]["exit_code"] = 2
                elif kind == "input":
                    data[path(manifest, 0, "p0")]["input_state_after"]["input"]["byte_count"] = 13
                elif kind == "budget":
                    data[path(manifest, 0, "construction")]["elapsed_seconds"] = 91
                else:
                    data[str(Path(manifest["events"][0]["collected_parent_exit_path"]))]["actual_parent_exit_code"] = None
                summary, terminals, _ = collect(manifest, load)
                self.assertEqual(summary["not_evaluable_event_count"], 1)
                self.assertEqual(terminals[0]["status"], "NOT_EVALUABLE")

    def test_supported_harm_is_scientific_failure_even_with_total_gain(self):
        manifest, data, load = fixture()
        data[path(manifest)]["components"]["CUTOFF1536"]["ledger"] = demand_ledger(55)
        data[path(manifest)]["complete_main_cumulative_flow_equal"] = False
        data[path(manifest, 0, "independent")]["complete_main_cumulative_flow_equal"] = False
        summary, terminals, paired = collect(manifest, load)
        self.assertEqual(summary["status"], "SCIENTIFIC_FAILURE")
        self.assertEqual(summary["evaluable_event_count"], 2)
        self.assertEqual(terminals[0]["status"], "SCIENTIFIC_FAILURE")
        row = paired[0]["loads"]["LOW"]["FIXED_PAST_INFORMATION_RULE"]
        self.assertEqual(row["delay_change_veh_s"], -5)
        self.assertFalse(row["strict_benefit"])
        self.assertIn("SUPPORTED_DIRECTIONAL_HARM", paired[0]["scientific_failures"])

    def test_equal_ledgers_do_not_hide_cumulative_protection_failure(self):
        manifest, data, load = fixture()
        data[path(manifest)]["complete_main_cumulative_flow_equal"] = False
        data[path(manifest, 0, "independent")]["complete_main_cumulative_flow_equal"] = False
        summary, _terminals, paired = collect(manifest, load)
        self.assertEqual(summary["status"], "SCIENTIFIC_FAILURE")
        self.assertEqual(paired[0]["scientific_failures"], ["SUPPORTED_MAIN_CUMULATIVE_FLOW_NOT_EQUAL"])

    def test_invalid_rule_input_not_successful_keep(self):
        manifest, data, load = fixture()
        data[path(manifest)]["selection"].update(status="INCOMPATIBLE", action="KEEP", reason="NEGATIVE_MARGIN")
        data[path(manifest, 0, "independent")]["selection"] = deepcopy(data[path(manifest)]["selection"])
        summary, terminals, _ = collect(manifest, load)
        self.assertEqual(summary["not_evaluable_event_count"], 1)
        self.assertIn("INCOMPATIBLE", terminals[0]["reason"])

    def test_duplicate_observation_stream_cannot_count_twice(self):
        manifest, data, load = fixture()
        data[path(manifest, 1)]["record_stream_id"] = data[path(manifest, 0)]["record_stream_id"]
        with self.assertRaises(M.MergeConflict):
            collect(manifest, load)

    def test_side_dependency_missing_retains_all_events(self):
        manifest, data, load = fixture()
        del data[str(Path(manifest["sides"]["collected_run_dir"]) / "host-completion.json")]
        summary, terminals, _ = collect(manifest, load)
        self.assertEqual((summary["assigned_event_count"], summary["not_evaluable_event_count"]), (2, 2))
        self.assertTrue(all(row["status"] == "NOT_EVALUABLE" for row in terminals))

    def test_deterministic_side_duplication_must_be_identical(self):
        manifest, data, load = fixture()
        key = str(Path(manifest["old_sides"]["run_dir"]) / "independent-analysis/scientific-source-data.json")
        duplicate = deepcopy(data[key]["group_rows"][0])
        duplicate[1] = "2100"
        duplicate[4:] = list(demand_ledger(51).values())
        data[key]["group_rows"].append(duplicate)
        with self.assertRaises(M.MergeConflict):
            collect(manifest, load)

    def test_same_information_choice_must_precede_consequences(self):
        manifest, data, load = fixture()
        data[path(manifest)]["selection"]["saved_before_counterfactual"] = False
        data[path(manifest, 0, "independent")]["selection"] = deepcopy(data[path(manifest)]["selection"])
        summary, _terminals, _ = collect(manifest, load)
        self.assertEqual(summary["not_evaluable_event_count"], 1)

    def test_numerical_environment_requires_explicit_common_admission(self):
        manifest, _data, load = fixture()
        manifest["events"][1]["expected_runtime"]["numpy_version"] = "other"
        with self.assertRaisesRegex(ValueError, "numerical runtime"):
            collect(manifest, load)

    def test_eleven_field_time_identity_and_ratio_checked(self):
        for key in (M.FIELDS[7], M.FIELDS[10]):
            with self.subTest(key=key):
                row = demand_ledger()
                row[key] = "123"
                with self.assertRaises(ValueError):
                    M.ledger(row)

    def test_fixed_cli_population_cannot_be_reduced(self):
        manifest, _data, _load = fixture()
        with self.assertRaisesRegex(ValueError, "every assigned"):
            M.validate_manifest(manifest, CONFIG, COMMIT)

    def test_clopper_pearson_boundaries_and_symmetry(self):
        self.assertIsNone(M.clopper_pearson(0, 0))
        self.assertAlmostEqual(M.clopper_pearson(0, 1)[1], .975)
        self.assertAlmostEqual(M.clopper_pearson(1, 1)[0], .025)
        low, high = M.clopper_pearson(200, 400)
        self.assertAlmostEqual(low, 1-high, places=12)
        self.assertTrue(.449 < low < .451 and .549 < high < .551)

    def test_compact_aggregate_labels_approximation_and_retains_exact_server_reference(self):
        manifest, _data, load = fixture()
        summary, terminals, _ = collect(manifest, load)
        small = M.compact_summary(summary)
        self.assertEqual(small["exact_aggregate_file"], "closure-evaluation-exact.json")
        value = small["load_conditions"]["LOW"]["all_evaluable"]["methods"]["FIXED_PAST_INFORMATION_RULE"]
        self.assertAlmostEqual(value["delay_change_s_per_attempt_pooled_approx"], -1/60)
        self.assertLess(len(M.json_bytes(small)) + len(M.json_bytes(terminals)), M.SMALL_LIMIT)
        self.assertEqual(summary["load_conditions"]["LOW"]["all_evaluable"]["methods"]["FIXED_PAST_INFORMATION_RULE"]["delay_change_s_per_attempt_pooled"], "-1/60")

    def test_fixed_400_artificial_receipts_fit_compact_return_and_802_accounting(self):
        manifest, _data, load = fixture(400)
        summary, terminals, paired = collect(manifest, load)
        self.assertEqual(summary["assigned_event_count"], 400)
        self.assertEqual(summary["verified_new_continuous_solutions"], 802)
        self.assertEqual(summary["support"]["count"], 200)
        self.assertEqual(len(paired), 400)
        self.assertLess(len(M.json_bytes(M.compact_summary(summary))) + len(M.json_bytes(terminals)), M.SMALL_LIMIT)


if __name__ == "__main__":
    unittest.main()
