"""Tiny artificial file maps only; no traffic, scientific sample or server access."""
from copy import deepcopy
from contextlib import contextmanager
import importlib.util
import json
from pathlib import Path
import tarfile
import shutil
import unittest
import uuid


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("closure_package", ROOT / "scripts/remote/package_historical_closure_records.py")
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


@contextmanager
def fixture_directory():
    parent = (ROOT / "tmp").resolve()
    root = parent / ("closure-package-fixture-" + uuid.uuid4().hex)
    root.mkdir(parents=True)
    try:
        yield root
    finally:
        assert root.resolve().parent == parent
        shutil.rmtree(root)


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def fixture(root):
    original, target = root / "hpc", root / "gpu2"
    events, terminals = [], []
    for index in range(2):
        name = f"CLOSURE_Q3_{index:04d}"
        run, receipt = original / "events" / name, original / "receipts" / name
        row = {"event_id": name, "event_index": index, "node": "node002", "cpu": 32 + index,
               "run_id": f"run-{index}", "allocation_id": f"allocation-{index}",
               "run_dir": run.as_posix(), "origin_run_dir": run.as_posix(),
               "parent_receipt_dir": receipt.as_posix(),
               "parent_exit_path": (receipt / "parent-exit.json").as_posix(),
               "origin_parent_exit_path": (receipt / "parent-exit.json").as_posix(),
               "collected_run_dir": (target / "collected/node002/events" / name).as_posix(),
               "collected_parent_exit_path": (target / "collected/node002/receipts" / name / "parent-exit.json").as_posix()}
        events.append(row)
        terminals.append({**{key: row[key] for key in ("event_id", "event_index", "node", "cpu", "run_id", "allocation_id")},
                          "supervisor_exit_code": 0, "actual_parent_exit_code": 0, "status": "PARENT_COMPLETED"})
        for relative in (*M.FILES, M.SCIENTIFIC):
            write(run / relative, {"event_id": name, "relative": relative})
        write(receipt / "parent-exit.json", {"actual_parent_exit_code": 0, "event_id": name})
        write(run / "unrequested-full-curves.json", {"not_for_collection": True})
    pool = original / "pools/node002"
    manifest = {"source_commit": "a" * 40, "batch_id": "artificial", "gpu2_batch_base_path": target.as_posix(),
                "events": events, "node_pools": [{"node": "node002", "pool_output_dir": pool.as_posix()}],
                "sides": {"node": "gpu2", "origin_run_dir": "/fixture/gpu2/sides", "collected_run_dir": "/fixture/gpu2/sides",
                          "origin_parent_exit_path": "/fixture/gpu2/side-receipt", "collected_parent_exit_path": "/fixture/gpu2/side-receipt"},
                "collection": {"run_relative_files": list(M.FILES), "event_scientific_file": M.SCIENTIFIC,
                               "separate_parent_receipt": "parent-exit.json", "copy_curves_full_readouts_or_checkpoints": False}}
    summary = {"node": "node002", "source_commit": manifest["source_commit"], "status": "COMPLETE",
               "finished_at_utc": "artificial-finished", "expected_event_ids": [e["event_id"] for e in events], "events": terminals}
    write(pool / "pool-summary.json", summary)
    return manifest, pool / "pool-summary.json"


class HistoricalClosurePackageTests(unittest.TestCase):
    def test_exact_map_missing_record_and_no_side_or_curve_copy(self):
        with fixture_directory() as temporary:
            root = Path(temporary)
            manifest, _summary = fixture(root)
            missing = Path(manifest["events"][1]["origin_run_dir"]) / "host-completion.json"
            missing.unlink()
            archive = root / "records.tar.gz"
            result = M.pack(manifest, archive)
            self.assertEqual((result["event_count"], result["present_files"], result["missing_files"]), (2, 15, 1))
            with tarfile.open(archive) as tar:
                self.assertEqual(len(tar.getnames()), 16)
                self.assertFalse(any("curves" in name or "sides" in name for name in tar.getnames()))
            received = M.receive(manifest, archive)
            self.assertEqual(len(received["missing_members"]), 1)
            for row in manifest["events"]:
                saved = M.read_json(Path(row["collected_run_dir"]) / M.SCIENTIFIC)
                self.assertEqual(saved["event_id"], row["event_id"])
            with self.assertRaisesRegex(ValueError, "already exists"):
                M.receive(manifest, archive)

    def test_running_or_unclosed_parent_refuses_pack(self):
        with fixture_directory() as temporary:
            root = Path(temporary)
            manifest, summary_path = fixture(root)
            summary = M.read_json(summary_path)
            summary["events"][0]["actual_parent_exit_code"] = None
            write(summary_path, summary)
            with self.assertRaisesRegex(ValueError, "no confirmed exit"):
                M.pack(manifest, root / "unknown.tar.gz")
            self.assertFalse((root / "unknown.tar.gz").exists())
            summary_path.unlink()
            with self.assertRaises(FileNotFoundError):
                M.pack(manifest, root / "running.tar.gz")

    def test_explicit_scientific_stop_is_retained_as_missing(self):
        with fixture_directory() as temporary:
            root = Path(temporary)
            manifest, summary_path = fixture(root)
            # Use a new, nonexistent origin for one explicitly unstarted identity.
            row = manifest["events"][1]
            row["run_dir"] = row["origin_run_dir"] = (root / "never-started/run").as_posix()
            row["parent_receipt_dir"] = (root / "never-started/receipt").as_posix()
            row["parent_exit_path"] = row["origin_parent_exit_path"] = (root / "never-started/receipt/parent-exit.json").as_posix()
            summary = M.read_json(summary_path)
            summary["status"] = "PARTIAL"
            summary["events"][1].update(status="NOT_STARTED_SCIENTIFIC_STOP", supervisor_exit_code=None, actual_parent_exit_code=None)
            write(summary_path, summary)
            result = M.pack(manifest, root / "partial.tar.gz")
            self.assertEqual(result["missing_files"], 8)

    def test_duplicate_or_other_manifest_member_refuses_receive_before_writes(self):
        with fixture_directory() as temporary:
            root = Path(temporary)
            manifest, _summary = fixture(root)
            original, duplicate = root / "original.tar.gz", root / "duplicate.tar.gz"
            M.pack(manifest, original)
            with tarfile.open(original) as source, tarfile.open(duplicate, "w:gz") as output:
                for member in source.getmembers():
                    output.addfile(member, source.extractfile(member))
                member = source.getmembers()[-1]
                output.addfile(member, source.extractfile(member))
            with self.assertRaisesRegex(ValueError, "duplicate archive"):
                M.receive(manifest, duplicate)
            changed = deepcopy(manifest)
            changed["events"][0]["origin_run_dir"] = changed["events"][0]["run_dir"] = "/different/origin"
            with self.assertRaisesRegex(ValueError, "mapping differs"):
                M.receive(changed, original)
            self.assertFalse((root / "gpu2/collected").exists())


if __name__ == "__main__":
    unittest.main()
