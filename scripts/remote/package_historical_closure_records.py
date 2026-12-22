#!/usr/bin/env python3
"""Collect this fixed batch's terminal small records between servers, not locally.

The standalone helper can live outside the fixed scientific source. It performs
no scientific analysis, SSH, scheduling, directory synchronization or retries.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import io
import json
from pathlib import Path, PurePosixPath
import platform
import tarfile


FILES = ("preflight.json", "host-completion.json", "0-process.json", "1-process.json",
         "constructor-results/constructor-summary.json", "independent-analysis/independent-summary.json")
SCIENTIFIC = "independent-analysis/scientific-event.json"
INDEX = "_collection-index.json"
NODES = {"node002", "node003", "node006"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fixed_mapping(manifest):
    """Tar members are exactly the manifest's GPU2 destination-relative names."""
    collection = manifest["collection"]
    require(collection["run_relative_files"] == list(FILES)
            and collection["event_scientific_file"] == SCIENTIFIC
            and collection["separate_parent_receipt"] == "parent-exit.json"
            and collection["copy_curves_full_readouts_or_checkpoints"] is False,
            "only the fixed small-record collection is permitted")
    side = manifest["sides"]
    require(side["node"] == "gpu2" and side["collected_run_dir"] == side["origin_run_dir"]
            and side["collected_parent_exit_path"] == side["origin_parent_exit_path"],
            "GPU2 sides must be read in place, not packaged again")
    destination_root = PurePosixPath(manifest["gpu2_batch_base_path"])
    mapping, source_paths, event_ids = {}, set(), set()
    for row in manifest["events"]:
        require(row["event_id"] not in event_ids, "duplicate mother event in collection manifest")
        event_ids.add(row["event_id"])
        require(row["node"] in NODES and row["run_dir"] == row["origin_run_dir"]
                and row["parent_exit_path"] == row["origin_parent_exit_path"], "original execution path differs")
        pairs = [(PurePosixPath(row["origin_run_dir"]) / name,
                  PurePosixPath(row["collected_run_dir"]) / name) for name in (*FILES, SCIENTIFIC)]
        pairs.append((PurePosixPath(row["origin_parent_exit_path"]), PurePosixPath(row["collected_parent_exit_path"])))
        for source, target in pairs:
            member = target.relative_to(destination_root).as_posix()
            require(member.startswith(f"collected/{row['node']}/") and ".." not in PurePosixPath(member).parts,
                    "collection destination differs from the assigned node")
            require(member not in mapping and str(source) not in source_paths, "duplicate record source or destination")
            mapping[member] = (Path(str(source)), Path(str(target)))
            source_paths.add(str(source))
    return mapping


def closed_pools(manifest):
    """A joined pool plus each real parent exit (or explicit no-start) is required."""
    by_id = {row["event_id"]: row for row in manifest["events"]}
    covered, terminals = set(), {}
    for pool in manifest["node_pools"]:
        summary = read_json(Path(pool["pool_output_dir"]) / "pool-summary.json")
        expected = {row["event_id"] for row in by_id.values() if row["node"] == pool["node"]}
        require(summary["node"] == pool["node"] and summary["source_commit"] == manifest["source_commit"]
                and summary["status"] in ("COMPLETE", "PARTIAL") and bool(summary.get("finished_at_utc")),
                "pool is not terminal for this source")
        require(set(summary["expected_event_ids"]) == expected
                and len(summary["expected_event_ids"]) == len(expected), "pool event assignment differs")
        seen = set()
        for record in summary["events"]:
            event_id = record["event_id"]
            require(event_id in expected and event_id not in seen and event_id not in covered,
                    "duplicate or cross-pool terminal identity")
            row = by_id[event_id]
            require(all(record[key] == row[key] for key in
                        ("event_index", "node", "cpu", "run_id", "allocation_id")), "terminal attempt identity differs")
            if (type(record.get("supervisor_exit_code")) is int
                    and type(record.get("actual_parent_exit_code")) is int):
                state = "PARENT_EXIT_RECORDED"
            else:
                require(record["status"] == "NOT_STARTED_SCIENTIFIC_STOP"
                        and not Path(row["origin_run_dir"]).exists()
                        and not Path(row["parent_receipt_dir"]).exists(),
                        "parent attempt has no confirmed exit or explicit no-start; do not collect")
                state = "NOT_STARTED_SCIENTIFIC_STOP"
            seen.add(event_id)
            terminals[event_id] = state
        require(seen == expected, "pool lacks terminal records for assigned events")
        covered.update(seen)
    require(covered == set(by_id), "not all assigned pools have finished")
    return terminals


def pack(manifest, archive):
    mapping = fixed_mapping(manifest)
    terminals = closed_pools(manifest)
    present, missing = [], []
    for member, (source, _target) in mapping.items():
        (present if source.is_file() else missing).append(member)
    index = {"source_commit": manifest["source_commit"], "batch_id": manifest["batch_id"],
             "event_count": len(manifest["events"]), "created_at_utc": datetime.now(timezone.utc).isoformat(),
             "original_sources": {member: str(pair[0]) for member, pair in mapping.items()},
             "present_members": present, "missing_members": missing, "terminal_events": terminals,
             "scientific_acceptance": "NOT_EVALUATED_BY_COLLECTION", "local_download": False}
    payload = json.dumps(index, separators=(",", ":"), allow_nan=False).encode("utf-8")
    archive = Path(archive)
    archive.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "x:gz") as tar:
        info = tarfile.TarInfo(INDEX)
        info.size = len(payload)
        tar.addfile(info, io.BytesIO(payload))
        for member in present:
            tar.add(mapping[member][0], arcname=member, recursive=False)
    return {"status": "PACKAGED_TERMINAL_RECORDS", "present_files": len(present),
            "missing_files": len(missing), "event_count": len(terminals), "archive": str(archive)}


def receive(manifest, archive):
    mapping = fixed_mapping(manifest)
    receipt_path = Path(manifest["gpu2_batch_base_path"]) / "collection-receipt.json"
    require(not receipt_path.exists(), "collection receipt already exists; no repeated extraction")
    with tarfile.open(archive, "r:gz") as tar:
        members = tar.getmembers()
        names = [member.name for member in members]
        require(len(names) == len(set(names)), "duplicate archive member")
        require(INDEX in names and all(member.isfile() for member in members), "expected regular record files only")
        index = json.load(tar.extractfile(INDEX))
        require(index["source_commit"] == manifest["source_commit"] and index["batch_id"] == manifest["batch_id"]
                and index["event_count"] == len(manifest["events"]), "archive belongs to another batch")
        require(index["original_sources"] == {member: str(pair[0]) for member, pair in mapping.items()},
                "archive source-to-destination mapping differs")
        present, missing = index["present_members"], index["missing_members"]
        require(len(present) == len(set(present)) and len(missing) == len(set(missing))
                and not set(present) & set(missing) and set(present) | set(missing) == set(mapping)
                and set(names) == {INDEX, *present}, "present/missing archive coverage differs")
        expected_ids = {row["event_id"] for row in manifest["events"]}
        require(set(index["terminal_events"]) == expected_ids and all(state in
                ("PARENT_EXIT_RECORDED", "NOT_STARTED_SCIENTIFIC_STOP") for state in index["terminal_events"].values()),
                "archive terminal coverage differs")
        require(all(not target.exists() for _source, target in mapping.values()),
                "a collected record already exists; no overwrite or cross-attempt mixture")
        for name in present:
            target = mapping[name][1]
            target.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(name) as source, target.open("xb") as output:
                while chunk := source.read(1024 * 1024):
                    output.write(chunk)
    receipt = {"status": "RECEIVED_TERMINAL_RECORDS", "source_commit": manifest["source_commit"],
               "batch_id": manifest["batch_id"], "event_count": len(expected_ids), "present_files": len(present),
               "missing_members": missing, "terminal_events": index["terminal_events"],
               "scientific_acceptance": "REQUIRES_INDEPENDENT_IDENTITY_AND_LEDGER_MERGE"}
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    with receipt_path.open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2, allow_nan=False)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("pack", "receive"))
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--archive", type=Path, required=True)
    args = parser.parse_args()
    manifest = read_json(args.manifest)
    require(platform.system() == "Linux", "server-to-server records only; no local result collection")
    require(manifest["source_commit"] == args.source_commit and len(manifest["events"]) == 400
            and {row["event_id"] for row in manifest["events"]} == {f"CLOSURE_Q3_{i:04d}" for i in range(400)}
            and {pool["node"] for pool in manifest["node_pools"]} == NODES and len(manifest["node_pools"]) == 3,
            "fixed source, 400 mother events and three pools required")
    result = pack(manifest, args.archive) if args.mode == "pack" else receive(manifest, args.archive)
    print(json.dumps({key: result[key] for key in ("status", "event_count", "present_files")}, allow_nan=False))


if __name__ == "__main__":
    main()
