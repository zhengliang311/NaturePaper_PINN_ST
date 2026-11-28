"""Download and structurally inspect the six fixed Songdo members on Linux."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from http.client import HTTPException
import os
from pathlib import Path
import platform
import signal
import socket
import sys
import time
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, build_opener

if __package__:
    from . import inspect_songdo_abe_members as reader
else:
    import inspect_songdo_abe_members as reader


DOWNLOADS = {
    archive: f"https://zenodo.org/records/17924857/files/{archive}?download=1"
    for archive in reader.EXPECTED_MEMBERS
}
MAX_ARCHIVE_BYTES = reader.MAX_ARCHIVE_BYTES
MAX_SUMMARY_BYTES = reader.MAX_SUMMARY_BYTES
MAX_DOWNLOAD_SECONDS = 900
MAX_INSPECTION_SECONDS = reader.MAX_SECONDS
MAX_MEMORY_BYTES = 1024 * 1024 * 1024
RUN_SUMMARY_NAME = "songdo_abe_pilot.json"
READ_CHUNK_BYTES = 1024 * 1024


class _NoRedirect(HTTPRedirectHandler):
    """A redirect does not authorize a different download URL."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def download_archives(archive_dir, *, open_url=None, max_bytes=MAX_ARCHIVE_BYTES):
    """Fetch each named archive once, preserving completed files and any partial."""
    if not 0 <= max_bytes <= MAX_ARCHIVE_BYTES:
        raise ValueError("Archive byte limit must be between 0 and 550 MiB")
    if open_url is None:
        if sys.platform != "linux":
            raise RuntimeError("The official archive download requires Linux")
        open_url = build_opener(_NoRedirect()).open
    archive_dir = Path(archive_dir)
    archive_dir.mkdir(exist_ok=True)
    for filename in DOWNLOADS:
        for path in (archive_dir / filename, archive_dir / f"{filename}.part"):
            if path.exists():
                raise FileExistsError(path)

    completed = {}
    remaining = max_bytes
    for filename, url in DOWNLOADS.items():
        if not remaining:
            raise ValueError(f"{filename}: aggregate byte limit reached before request")
        partial = archive_dir / f"{filename}.part"
        received = 0
        with partial.open("xb") as output:
            with open_url(url, timeout=MAX_DOWNLOAD_SECONDS) as response:
                if response.status != 200:
                    raise ValueError(f"{filename}: expected HTTP 200, got {response.status}")
                content_length = response.headers.get("Content-Length")
                expected = int(content_length) if content_length is not None else None
                if expected is not None and not 0 <= expected <= remaining:
                    raise ValueError(f"{filename}: Content-Length outside remaining byte budget")
                while remaining:
                    chunk = response.read(min(READ_CHUNK_BYTES, remaining))
                    if not chunk:
                        break
                    if len(chunk) > remaining:
                        raise ValueError(f"{filename}: aggregate byte limit exceeded")
                    received += len(chunk)
                    if expected is not None and received > expected:
                        raise ValueError(f"{filename}: response exceeds Content-Length")
                    output.write(chunk)
                    remaining -= len(chunk)
                if expected is not None and received != expected:
                    raise ValueError(f"{filename}: received {received} bytes, expected {expected}")
                if not remaining and expected is None:
                    raise ValueError(f"{filename}: aggregate byte limit reached before response EOF")
        partial.rename(archive_dir / filename)
        completed[filename] = received
    return completed


def _runtime_snapshot(resource):
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    return {
        "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "address_space_limit_soft_bytes": soft,
        "address_space_limit_hard_bytes": hard,
        "threads": len(os.listdir("/proc/self/task")),
    }


def _check_runtime(snapshot, cpu):
    if snapshot["cpu_affinity"] != [cpu] or snapshot["threads"] != 1:
        raise RuntimeError("A single assigned CPU and one process thread are required")
    if not 0 <= snapshot["address_space_limit_soft_bytes"] <= snapshot[
        "address_space_limit_hard_bytes"
    ] <= MAX_MEMORY_BYTES:
        raise RuntimeError("Both address-space limits must be at most 1 GiB")


def _admit_runtime():
    if sys.platform != "linux" or not (3, 11) <= sys.version_info[:2] < (3, 14):
        raise RuntimeError("The pilot requires Linux and Python 3.11–3.13")
    import resource

    allowed = sorted(os.sched_getaffinity(0))
    if len(allowed) != 1:
        raise RuntimeError(f"Expected one scheduler-assigned CPU; observed affinity {allowed}")
    initial_soft, initial_hard = resource.getrlimit(resource.RLIMIT_AS)
    hard = MAX_MEMORY_BYTES if initial_hard == resource.RLIM_INFINITY else min(initial_hard, MAX_MEMORY_BYTES)
    soft = hard if initial_soft == resource.RLIM_INFINITY else min(initial_soft, hard)
    if (soft, hard) != (initial_soft, initial_hard):
        resource.setrlimit(resource.RLIMIT_AS, (soft, hard))
    before = _runtime_snapshot(resource)
    _check_runtime(before, allowed[0])
    return {
        "python": sys.version.split()[0], "python_executable": sys.executable,
        "platform": sys.platform, "kernel": platform.release(), "pid": os.getpid(),
        "host": socket.gethostname(), "initial_cpu_affinity": allowed, "before": before,
    }


def _runtime_after(runtime):
    import resource

    return _runtime_snapshot(resource)


@contextmanager
def _stage_deadline(stage, seconds):
    def expired(_signum, _frame):
        raise TimeoutError(f"{stage} exceeded its {seconds}s wall-clock limit")

    old_handler = signal.signal(signal.SIGALRM, expired)
    deadline = time.monotonic() + seconds
    try:
        signal.setitimer(signal.ITIMER_REAL, seconds)
        yield
        if time.monotonic() >= deadline:
            expired(None, None)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_handler)


def _utc():
    return datetime.now(timezone.utc).isoformat()


def _error(exc):
    if isinstance(exc, HTTPError) and 300 <= exc.code < 400:
        return f"HTTP {exc.code} redirect not followed"
    return f"{type(exc).__name__}: {exc}"[:512]


OPERATIONAL_ERRORS = (OSError, HTTPException, ValueError, RuntimeError, ImportError, MemoryError)


@contextmanager
def _record_stage(receipt, stage):
    record = receipt["stages"][stage]
    started = time.monotonic()
    record.update(status="COMPLETE", started_utc=_utc())
    try:
        yield record
    except OPERATIONAL_ERRORS as exc:
        record.update(status="PARTIAL", error=_error(exc))
    finally:
        record.update(ended_utc=_utc(), elapsed_seconds=time.monotonic() - started)


def _archive_receipts(archive_dir):
    records = []
    for name, url in DOWNLOADS.items():
        complete, partial = archive_dir / name, archive_dir / f"{name}.part"
        if complete.is_file():
            state, size = "DOWNLOAD_COMPLETE", complete.stat().st_size
        elif partial.is_file():
            state, size = "DOWNLOAD_INCOMPLETE", partial.stat().st_size
        else:
            state, size = "NOT_REQUESTED", 0
        records.append({"filename": name, "url": url, "status": state, "retained_bytes": size})
    return records


def _unavailable_inspection(status, member_status):
    return {
        "status": status, "development_case_count": 1, "scientific_assessment": "NOT_PERFORMED",
        "validated_effective_coverage": None, "spillback_endpoint": None,
        "members": [
            {"archive": archive, "member": name, "recording_date": date,
             "intersection": site, "session": session, "status": member_status, "rows": None}
            for archive, names in reader.EXPECTED_MEMBERS.items() for name in names
            for date, site, session in [name.removesuffix(".csv").split("_")]
        ],
    }


def _omit_inspection_detail(receipt, reason):
    source = receipt["inspection"]
    keys = ("archive", "member", "recording_date", "intersection", "session", "status", "rows")
    receipt["inspection"] = {
        **{key: source[key] for key in ("status", "development_case_count", "scientific_assessment",
                                      "validated_effective_coverage", "spillback_endpoint")},
        "detail_omitted": True, "detail_omission_reason": reason,
        "members": [{key: member[key] for key in keys} for member in source["members"]],
    }


def run_pilot(output_dir, *, open_url=None):
    """Use a fresh directory; exit 0 means six structurally complete members only."""
    output_dir = Path(output_dir)
    output_dir.mkdir()
    archive_dir = output_dir / "archives"
    receipt = {
        "status": "PARTIAL", "record_id": 17924857, "release": "v2", "started_utc": _utc(),
        "transport": "OFFICIAL_ZENODO_HTTPS" if open_url is None else "INJECTED_OPENER",
        "limits": {"download_max_bytes": MAX_ARCHIVE_BYTES, "download_max_seconds": MAX_DOWNLOAD_SECONDS,
                   "inspection_max_seconds": MAX_INSPECTION_SECONDS, "address_space_max_bytes": MAX_MEMORY_BYTES,
                   "local_return_max_bytes": MAX_SUMMARY_BYTES, "threads": 1, "automatic_retries": 0},
        "stages": {stage: {"status": "NOT_RUN"} for stage in ("runtime", "download", "inspection")},
        "inspection": _unavailable_inspection("NOT_RUN", "NOT_RUN"),
    }
    stages = receipt["stages"]
    oversized = False
    with _record_stage(receipt, "runtime"):
        receipt["runtime"] = _admit_runtime()
    if stages["runtime"]["status"] == "COMPLETE":
        with _record_stage(receipt, "download"):
            with _stage_deadline("download", MAX_DOWNLOAD_SECONDS):
                download_archives(archive_dir, open_url=open_url)
    receipt["archives"] = _archive_receipts(archive_dir)
    if stages["download"]["status"] == "PARTIAL":
        stages["download"]["filename"] = next((
            row["filename"] for row in receipt["archives"] if row["status"] != "DOWNLOAD_COMPLETE"
        ), None)
    elif stages["download"]["status"] == "COMPLETE":
        with _record_stage(receipt, "inspection") as stage:
            with _stage_deadline("inspection", MAX_INSPECTION_SECONDS):
                receipt["inspection"] = _unavailable_inspection("PARTIAL", "RESULT_UNAVAILABLE")
                receipt["inspection"] = reader.inspect_archive_set(archive_dir, max_seconds=MAX_INSPECTION_SECONDS)
                stage["status"] = (
                    "COMPLETE" if receipt["inspection"]["status"] == "STRUCTURE_READ_COMPLETE" else "PARTIAL"
                )
                try:
                    reader.encode_summary(receipt)
                except ValueError:
                    oversized = True
                    _omit_inspection_detail(receipt, "Combined summary exceeds 256 KiB; detail not written")
        if "error" in stages["inspection"] and not oversized:
            _omit_inspection_detail(receipt, "Inspection did not finish within its stage; detail not written")
    if "runtime" in receipt:
        runtime = receipt["runtime"]
        try:
            runtime["after"] = _runtime_after(runtime)
            _check_runtime(runtime["after"], runtime["before"]["cpu_affinity"][0])
        except OPERATIONAL_ERRORS as exc:
            stages["runtime"].update(status="PARTIAL", postcheck_error=_error(exc))

    if oversized:
        receipt["status"] = "PARTIAL_SUMMARY_SIZE"
    elif all(stage["status"] == "COMPLETE" for stage in stages.values()):
        receipt["status"] = "STRUCTURE_READ_COMPLETE"
    receipt["ended_utc"] = _utc()
    receipt["expected_process_exit_code"] = 0 if receipt["status"] == "STRUCTURE_READ_COMPLETE" else 2
    try:
        encoded = reader.encode_summary(receipt)
    except ValueError:
        receipt["status"] = "PARTIAL_SUMMARY_SIZE"
        receipt["expected_process_exit_code"] = 2
        _omit_inspection_detail(receipt, "Combined summary exceeds 256 KiB; detail not written")
        encoded = reader.encode_summary(receipt)
    (output_dir / RUN_SUMMARY_NAME).write_text(encoded, encoding="utf-8", newline="\n")
    return receipt["expected_process_exit_code"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True, help="new directory on the server")
    args = parser.parse_args(argv)
    try:
        return run_pilot(args.output_dir)
    except OPERATIONAL_ERRORS as exc:
        print(_error(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
