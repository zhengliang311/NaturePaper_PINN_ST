"""Temporary artificial metadata only; no server access or traffic computation."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import tarfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "inventory_record_packager", ROOT / "scripts/remote/package_inventory_outer_records.py")
package = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(package)
DESTINATION = "/aggregation/inventory-evaluation"
PARENT_FILES = ("parent-exit.json", "parent-stdout.log", "parent-stderr.log")


def save(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def prepared(tmp_path):
    manifest = {"source_commit": "525263e-artificial-fixture", "scope": "ARTIFICIAL_PACKAGING_ONLY",
        "environment_group": "HPC_CPU_20261015_R2", "pool_output_root": str(tmp_path / "pools"),
        "entries": [{"event_index": i, "event_id": f"OUTER_{i:04d}",
            "role": "independent_inventory_evaluation", "node": f"node{4+i%3:03d}", "cpu": i//3,
            "run_dir": str(tmp_path / "events" / f"OUTER_{i:04d}"),
            "origin_run_dir": f"/original/runs/OUTER_{i:04d}",
            "parent_receipt_dir": str(tmp_path / "receipts" / f"OUTER_{i:04d}"),
            "runtime_profile": f"configs/environments/node{4+i%3:03d}.json",
            "expected_runtime": {"hostname": f"node{4+i%3:03d}", "cpu_affinity": [i//3]}}
            for i in range(256)]}
    included = {}
    first = manifest["entries"][0]
    for relative in package.FILES:
        path = Path(first["run_dir"]) / relative
        save(path, {"event_id": first["event_id"], "event_index": 0, "record": relative})
        included[f"events/{first['event_id']}/{relative}"] = path.read_bytes()
    for relative in PARENT_FILES:
        path = Path(first["parent_receipt_dir"]) / relative
        save(path, {"event_id": first["event_id"], "event_index": 0,
                    "run_dir": first["origin_run_dir"], "record": relative})
        included[f"receipts/{first['event_id']}/{relative}"] = path.read_bytes()
    last = manifest["entries"][-1]
    path = Path(last["run_dir"]) / "preflight.json"
    save(path, {"event_id": last["event_id"], "event_index": 255})
    included[f"events/{last['event_id']}/preflight.json"] = path.read_bytes()
    path = Path(manifest["pool_output_root"]) / "node004/pool-summary.json"
    save(path, {"node": "node004", "artificial": True})
    included["pools/node004/pool-summary.json"] = path.read_bytes()
    # Existing but unrequested arrays, curves and sibling events must never enter the archive.
    for path in (Path(first["run_dir"]) / "generation-results/event-record.json",
                 Path(first["run_dir"]) / "inference-results/envelope-readout.json",
                 Path(first["run_dir"]) / "checkpoint.npz",
                 tmp_path / "events/OUTER_9999/preflight.json"):
        save(path, {"must_not_be_packed": True})
    manifest_path = tmp_path / "manifest.json"
    save(manifest_path, manifest)
    return manifest, manifest_path, included


def invoke(monkeypatch, manifest_path, archive_path, destination=DESTINATION):
    monkeypatch.setattr("sys.argv", ["package", "--manifest", str(manifest_path),
        "--destination-root", destination, "--archive", str(archive_path)])
    package.main()


def test_relocated_paths_keep_all_identities_and_exact_origin_records(tmp_path, monkeypatch):
    original, path, included = prepared(tmp_path)
    archive_path = tmp_path / "small-records.tar.gz"
    invoke(monkeypatch, path, archive_path)
    with tarfile.open(archive_path, "r:gz") as archive:
        names = archive.getnames()
        assert len(names) == len(set(names))
        assert set(names) == set(included) | {"event-manifest.json", "origin-manifest.json", "transfer-record.json"}
        relocated = json.load(archive.extractfile("event-manifest.json"))
        assert json.load(archive.extractfile("origin-manifest.json")) == original
        assert len(relocated["entries"]) == 256
        assert {row["event_index"] for row in relocated["entries"]} == set(range(256))
        for source, target in zip(original["entries"], relocated["entries"]):
            expected = {**source, "run_dir": f"{DESTINATION}/events/{source['event_id']}",
                        "parent_receipt_dir": f"{DESTINATION}/receipts/{source['event_id']}"}
            assert target == expected
            assert target["origin_run_dir"] == source["origin_run_dir"]
        for name, data in included.items():
            assert archive.extractfile(name).read() == data
        receipt = json.load(archive.extractfile("receipts/OUTER_0000/parent-exit.json"))
        assert receipt["run_dir"] == relocated["entries"][0]["origin_run_dir"]
    assert json.loads(path.read_text()) == original


def test_missing_files_are_exhaustively_listed_without_dropping_events(tmp_path, monkeypatch):
    original, path, included = prepared(tmp_path)
    archive_path = tmp_path / "small-records.tar.gz"
    invoke(monkeypatch, path, archive_path)
    requested = {f"events/{e['event_id']}/{name}" for e in original["entries"] for name in package.FILES}
    requested |= {f"receipts/{e['event_id']}/{name}" for e in original["entries"] for name in PARENT_FILES}
    requested |= {f"pools/{node}/pool-summary.json" for node in ("node004", "node005", "node006")}
    with tarfile.open(archive_path, "r:gz") as archive:
        record = json.load(archive.extractfile("transfer-record.json"))
        assert set(record["missing"]) == requested - set(included)
        assert len(record["missing"]) == len(set(record["missing"]))
        assert {row["name"]: row["bytes"] for row in record["included"]} == {k: len(v) for k, v in included.items()}
        assert record["source_commit"] == original["source_commit"]
        assert record["full_curves_or_graphs_included"] is False
        assert len(json.load(archive.extractfile("event-manifest.json"))["entries"]) == 256


@pytest.mark.parametrize("change", [
    lambda m: m["entries"].pop(),
    lambda m: m["entries"].__setitem__(255, deepcopy(m["entries"][0])),
])
def test_incomplete_or_duplicate_index_manifest_rejected_before_archive(tmp_path, monkeypatch, change):
    original, path, _ = prepared(tmp_path)
    change(original)
    save(path, original)
    archive_path = tmp_path / "must-not-exist.tar.gz"
    with pytest.raises(ValueError, match="full fixed manifest"):
        invoke(monkeypatch, path, archive_path)
    assert not archive_path.exists()


def test_existing_archive_is_not_overwritten(tmp_path, monkeypatch):
    _, path, _ = prepared(tmp_path)
    archive_path = tmp_path / "existing.tar.gz"
    archive_path.write_bytes(b"original-transfer")
    with pytest.raises(FileExistsError):
        invoke(monkeypatch, path, archive_path)
    assert archive_path.read_bytes() == b"original-transfer"
