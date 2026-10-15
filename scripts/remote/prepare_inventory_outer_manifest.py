"""Prepare the fixed event allocation without reading or generating traffic."""
from __future__ import annotations

import argparse
import json
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
CONFIG = "configs/physics/t1_inventory_outer_evaluation_design.json"
NODES = ("node004", "node005", "node006")


def build_manifest(commit, source_root, output_root):
    if len(commit) != 40 or any(c not in "0123456789abcdef" for c in commit):
        raise ValueError("use the fixed full source commit")
    source, output = PurePosixPath(source_root), PurePosixPath(output_root)
    if not source.is_absolute() or not output.is_absolute() or source == output or source in output.parents:
        raise ValueError("source and isolated output must be separate absolute paths")
    entries = []
    for index in range(256):
        node, cpu, event = NODES[index % 3], index // 3, f"OUTER_{index:04d}"
        profile_path = f"configs/environments/t1_inventory_outer_{node}_runtime.json"
        profile = json.loads((ROOT / profile_path).read_text(encoding="utf-8"))
        expected = {**profile["expected_runtime"], "cpu_affinity": [cpu]}
        run = str(output / "events" / event)
        entries.append({"event_index": index, "event_id": event,
            "role": "independent_inventory_evaluation", "node": node, "cpu": cpu,
            "run_dir": run, "origin_run_dir": run,
            "parent_receipt_dir": str(output / "receipts" / event),
            "runtime_profile": profile_path, "expected_runtime": expected})
    return {"scope": "FIRST_PAPER_INDEPENDENT_INVENTORY_OUTER_EVALUATION",
        "environment_group": "HPC_CPU_20261015_R2", "source_commit": commit,
        "source_root": str(source), "config": CONFIG,
        "python_executable": entries[0]["expected_runtime"]["python_executable"],
        "pool_output_root": str(output / "pools"), "entries": entries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source-commit", "source-root", "output-root"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = build_manifest(args.source_commit, args.source_root, args.output_root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(json.dumps({"events": len(result["entries"]), "node_counts": {
        node: sum(e["node"] == node for e in result["entries"]) for node in NODES},
        "output": str(args.output), "traffic_generated": False}))


if __name__ == "__main__":
    main()
