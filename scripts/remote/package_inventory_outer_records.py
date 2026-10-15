"""Pack only manifest-listed small records for server-to-server aggregation."""
import argparse
import copy
import io
import json
from pathlib import Path, PurePosixPath
import tarfile

FILES = ("preflight.json", "host-completion.json", "0-process.json", "1-process.json", "2-process.json",
    "0-stdout.log", "0-stderr.log", "1-stdout.log", "1-stderr.log", "2-stdout.log", "2-stderr.log",
    "generation-results/generation-summary.json", "inference-results/inference-summary.json",
    "independent-analysis/independent-summary.json", "independent-analysis/scientific-event.json")


def add_json(archive, name, value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    info = tarfile.TarInfo(name)
    info.size = len(data)
    archive.addfile(info, io.BytesIO(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--destination-root", required=True)
    parser.add_argument("--archive", type=Path, required=True)
    args = parser.parse_args()
    original = json.loads(args.manifest.read_text(encoding="utf-8"))
    if len(original["entries"]) != 256 or {e["event_index"] for e in original["entries"]} != set(range(256)):
        raise ValueError("the full fixed manifest is required")
    destination = PurePosixPath(args.destination_root)
    if not destination.is_absolute():
        raise ValueError("explicit server aggregation destination required")
    relocated, included, missing = copy.deepcopy(original), [], []
    args.archive.parent.mkdir(parents=True, exist_ok=True)
    with args.archive.open("xb") as output, tarfile.open(fileobj=output, mode="w:gz") as archive:
        def add(path, name):
            if not path.is_file():
                missing.append(name)
                return
            size = path.stat().st_size
            if size > 262144:
                raise ValueError(f"not a small record: {path} ({size} bytes)")
            archive.add(path, arcname=name, recursive=False)
            included.append({"name": name, "bytes": size})
        for source, target in zip(original["entries"], relocated["entries"]):
            event = source["event_id"]
            target["run_dir"] = str(destination / "events" / event)
            target["parent_receipt_dir"] = str(destination / "receipts" / event)
            for name in FILES:
                add(Path(source["run_dir"]) / name, f"events/{event}/{name}")
            for name in ("parent-exit.json", "parent-stdout.log", "parent-stderr.log"):
                add(Path(source["parent_receipt_dir"]) / name, f"receipts/{event}/{name}")
        for node in ("node004", "node005", "node006"):
            add(Path(original["pool_output_root"]) / node / "pool-summary.json", f"pools/{node}/pool-summary.json")
        add_json(archive, "event-manifest.json", relocated)
        add_json(archive, "origin-manifest.json", original)
        add_json(archive, "transfer-record.json", {"source_commit": original["source_commit"],
            "included": included, "missing": missing, "full_curves_or_graphs_included": False})
    print(json.dumps({"archive": str(args.archive), "archive_bytes": args.archive.stat().st_size,
        "included_record_count": len(included), "missing_record_count": len(missing),
        "scientific_aggregation_performed": False}))


if __name__ == "__main__":
    main()
