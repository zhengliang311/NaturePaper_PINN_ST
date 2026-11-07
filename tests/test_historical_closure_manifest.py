"""Artificial admission records and mappings only; no scientific event generation."""
from collections import Counter
from copy import deepcopy
import importlib.util
import json
from pathlib import Path, PurePosixPath
import unittest


ROOT = Path(__file__).resolve().parents[1]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


M = module("closure_manifest", "scripts/remote/prepare_historical_closure_manifest.py")
CONFIG = json.loads((ROOT / M.CONFIG).read_text(encoding="utf-8"))
COMMIT = "a" * 40
BASE = "/home/zhengliang01/NaturePaper_PINN_ST_runs/t1_closure_aaaaaaa_r1"
SIDE = "/home/erzhu419/NaturePaper_PINN_ST_runs/t1_closure_aaaaaaa_r1"


def fixture():
    nodes, data = [], {}
    for name in ("node002", "node003", "node006", "gpu2"):
        source = f"/fixture/{name}/source"
        relative = f"configs/environments/t1_historical_closure_{name}_runtime.json"
        runtime = {"system": "Linux", "machine": "x86_64", "kernel": "fixed-kernel",
                   "hostname": name, "python_executable": f"/fixture/{name}/python",
                   "python_version": "3.11.9", "numpy_version": "2.1.0",
                   "numpy_file": f"/fixture/{name}/numpy.py", "float64_itemsize": 8,
                   "cpu_affinity": [0], "thread_environment": dict(M.THREADS)}
        physical = list(range(96))
        profile = {"design_path": M.CONFIG, "expected_runtime": deepcopy(runtime),
                   "physical_cpu_ids": physical}
        receipt = {"node": name, "source_commit": COMMIT, "dirty": False,
                   "source_root": source, "python_executable": runtime["python_executable"],
                   "runtime_profile": relative, "runtime": deepcopy(runtime),
                   "physical_cpu_ids": physical, "admitted": True,
                   "checks": dict.fromkeys(M.REQUIRED_CHECKS, True), "entry_help": {},
                   "scientific_result": False, "new_traffic_solutions": 0}
        item = {"node": name, "source_root": source, "runtime_profile": relative,
                "profile_path": name + "-profile.json", "admission_receipt_path": name + "-ready.json",
                "readiness_path": f"/fixture/{name}/readiness.json", "batch_path": "/usr/bin:/bin",
                "event_cpus": [] if name == "gpu2" else list(range(32, 96))}
        data[item["profile_path"]], data[item["admission_receipt_path"]] = profile, receipt
        nodes.append(item)
    plan = {"nodes": nodes, "sides": {"node": "gpu2", "cpu": 11, "output_root": SIDE}}
    return plan, data


def build(plan, data):
    return M.build_manifest(plan, COMMIT, BASE, CONFIG, load=lambda p: deepcopy(data[p]), batch_id="artificial")


class HistoricalClosureManifestTests(unittest.TestCase):
    def test_fixed_400_complete_events_use_192_explicit_serial_slots(self):
        plan, data = fixture()
        before = deepcopy((plan, data))
        manifest = build(plan, data)
        self.assertEqual((plan, data), before)
        self.assertEqual(len(manifest["events"]), 400)
        self.assertEqual([r["event_index"] for r in manifest["events"]], list(range(400)))
        self.assertEqual(len({r["record_stream_id"] for r in manifest["events"]}), 400)
        rows = [*manifest["events"], manifest["sides"]]
        for key in ("run_id", "allocation_id", "run_dir", "parent_exit_path", "collected_run_dir", "collected_parent_exit_path"):
            self.assertEqual(len({r[key] for r in rows}), 401)
        self.assertEqual(manifest["node_event_counts"], {"node002": 144, "node003": 128, "node006": 128})
        slots = [s for p in manifest["node_pools"] for s in p["slots"]]
        self.assertEqual(len(slots), 192)
        self.assertEqual(Counter(len(s["event_ids"]) for s in slots), {2: 176, 3: 16})
        self.assertEqual(sorted(i for s in slots for i in s["event_indices"]), list(range(400)))
        self.assertEqual(manifest["maximum_new_continuous_solutions"], 802)
        self.assertEqual(manifest["new_traffic_solutions"], 0)
        self.assertFalse(manifest["scientific_result"])
        self.assertTrue(manifest["current_resource_and_readiness_check_required_at_dispatch"])

    def test_origin_commands_and_collected_paths_are_distinct_and_explicit(self):
        manifest = build(*fixture())
        row = manifest["events"][0]
        self.assertEqual(row["run_dir"], BASE + "/events/CLOSURE_Q3_0000")
        self.assertEqual(row["collected_run_dir"], SIDE + "/collected/node002/events/CLOSURE_Q3_0000")
        self.assertEqual(row["argv"][row["argv"].index("--output-dir") + 1], row["origin_run_dir"])
        self.assertEqual(row["argv"][row["argv"].index("--runtime-profile") + 1],
                         str(PurePosixPath(row["source_root"]) / row["runtime_profile"]))
        self.assertEqual(row["expected_runtime"]["cpu_affinity"], [32])
        self.assertEqual(row["scientific_auto_retry"], 0)
        side = manifest["sides"]
        self.assertEqual((side["node"], side["cpu"]), ("gpu2", 11))
        self.assertEqual(side["collected_run_dir"], side["origin_run_dir"])
        self.assertEqual(side["collected_parent_exit_path"], side["origin_parent_exit_path"])
        self.assertTrue(side["readiness_local_path"].endswith("gpu2-ready.json"))
        self.assertEqual(manifest["old_sides"]["run_dir"], M.OLD_RUN)
        self.assertFalse(manifest["collection"]["copy_curves_full_readouts_or_checkpoints"])

    def test_manifest_agrees_with_current_pool_and_parent_command_contract(self):
        plan, data = fixture()
        manifest = build(plan, data)
        pool_module = module("closure_pool_for_manifest", "scripts/remote/run_t1_historical_closure_pool.py")
        self.assertEqual(len(pool_module.validate_layout(manifest, COMMIT)), 400)
        for pool in manifest["node_pools"]:
            name = pool["node"]
            pool_module.check_readiness(pool, data[name + "-ready.json"], COMMIT, data[name + "-profile.json"])
            self.assertEqual(pool["batch_path"], "/usr/bin:/bin")
        pool_module.check_command(manifest["sides"], COMMIT)

    def test_unadmitted_stale_failed_or_different_deployment_is_rejected(self):
        for failure in ("admitted", "source", "dirty", "check", "runtime", "deployment"):
            with self.subTest(failure=failure):
                plan, data = fixture()
                receipt = data["node002-ready.json"]
                if failure == "admitted": receipt["admitted"] = False
                elif failure == "source": receipt["source_commit"] = "b" * 40
                elif failure == "dirty": receipt["dirty"] = True
                elif failure == "check": receipt["checks"]["entry_imports"] = False
                elif failure == "runtime": receipt["runtime"]["numpy_version"] = "different"
                else: receipt["source_root"] = "/other/source"
                with self.assertRaises(ValueError): build(plan, data)

    def test_duplicate_node_duplicate_cpu_or_unadmitted_cpu_rejected(self):
        for failure in ("node", "cpu", "physical"):
            with self.subTest(failure=failure):
                plan, data = fixture()
                if failure == "node": plan["nodes"].append(deepcopy(plan["nodes"][0]))
                elif failure == "cpu": plan["nodes"][0]["event_cpus"].append(32)
                else: plan["nodes"][0]["event_cpus"].append(999)
                with self.assertRaises(ValueError): build(plan, data)

    def test_side_cpu_must_be_separately_reserved(self):
        plan, data = fixture()
        plan["nodes"][-1]["event_cpus"] = [11]
        with self.assertRaisesRegex(ValueError, "reserved"): build(plan, data)

    def test_numerically_different_admitted_nodes_are_not_implicitly_pooled(self):
        plan, data = fixture()
        data["node003-profile.json"]["expected_runtime"]["numpy_version"] = "other"
        data["node003-ready.json"]["runtime"]["numpy_version"] = "other"
        with self.assertRaisesRegex(ValueError, "no implicit pooling"): build(plan, data)

    def test_empty_worker_allocation_does_not_choose_free_cpus_automatically(self):
        plan, data = fixture()
        for row in plan["nodes"]: row["event_cpus"] = []
        with self.assertRaisesRegex(ValueError, "no event worker"): build(plan, data)

    def test_excluded_cpu_server_is_not_an_allowed_node(self):
        plan, data = fixture()
        plan["nodes"][0]["node"] = "cpu1"
        with self.assertRaisesRegex(ValueError, "excluded"): build(plan, data)

    def test_outputs_must_remain_outside_fixed_source(self):
        plan, data = fixture()
        plan["nodes"][0]["source_root"] = BASE
        data["node002-ready.json"]["source_root"] = BASE
        with self.assertRaisesRegex(ValueError, "separate"): build(plan, data)


if __name__ == "__main__":
    unittest.main()
