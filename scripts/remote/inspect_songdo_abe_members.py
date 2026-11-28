"""Inspect six named CSV members in already-present Songdo archives.

Inspection only: no download, extraction, network, or scientific assessment.
The actual server runtime and 1 GiB process admission remain separate work.
Record-presence bins are not validated observation coverage or zero traffic.
"""

import argparse
import csv
import io
import json
import math
from pathlib import Path
import re
import time
import zipfile


EXPECTED_MEMBERS = {
    f"2022-10-05_{site}.zip": tuple(
        f"2022-10-05_{site}_{session}.csv" for session in ("AM3", "AM4")
    )
    for site in ("A", "B", "E")
}
EXPECTED_FIELDS = (
    "Vehicle_ID", "Local_Time", "Drone_ID", "Ortho_X", "Ortho_Y",
    "Local_X", "Local_Y", "Latitude", "Longitude", "Vehicle_Length",
    "Vehicle_Width", "Vehicle_Class", "Vehicle_Speed", "Vehicle_Acceleration",
    "Road_Section", "Lane_Number", "Visibility",
)
OPTIONAL_FIELDS = frozenset((
    "Vehicle_Length", "Vehicle_Width", "Vehicle_Speed", "Vehicle_Acceleration",
    "Road_Section", "Lane_Number",
))
MAX_ARCHIVE_BYTES = 550 * 1024 * 1024
MAX_SECONDS = 900
MAX_SUMMARY_BYTES = 256 * 1024
TIME_PATTERN = re.compile(r"([0-9]{2}):([0-9]{2}):([0-9]{2})\.([0-9]{3})")
DRONE_VALUES = frozenset(str(i) for i in range(1, 11))
SUMMARY_NAME = "songdo_abe_inspection.json"


def _empty_member(member_name, status="NOT_READ"):
    names = {name for members in EXPECTED_MEMBERS.values() for name in members}
    if member_name not in names:
        raise ValueError("Only the six explicitly named CSV members are in scope")
    date, intersection, session = member_name.removesuffix(".csv").split("_")
    return {
        "member": member_name,
        "recording_date": date,
        "recording_date_basis": "member_filename",
        "intersection": intersection,
        "session": session,
        "status": status,
        "rows": 0,
        "missing_headers": [],
        "unexpected_headers": [],
        "duplicate_headers": [],
        "missing_by_field": dict.fromkeys(EXPECTED_FIELDS, 0),
        "invalid_by_field": dict.fromkeys(EXPECTED_FIELDS, 0),
        "malformed_rows": 0,
        "record_time_ms_range": None,
        "local_xy_bounds": {"Local_X": None, "Local_Y": None},
        "drones": [],
        "errors": [],
    }


def _extend_range(bounds, value):
    return [value, value] if bounds is None else [min(bounds[0], value), max(bounds[1], value)]


def _time_ms(value):
    match = TIME_PATTERN.fullmatch(value)
    if match is None:
        raise ValueError("Local_Time must be HH:MM:SS.sss")
    hour, minute, second, millisecond = map(int, match.groups())
    if hour > 23 or minute > 59 or second > 59:
        raise ValueError("Local_Time is outside one local day")
    return ((hour * 60 + minute) * 60 + second) * 1000 + millisecond


def _presence_runs(bins):
    runs = []
    start = None
    for second, occupied in enumerate(bins):
        if occupied and start is None:
            start = second
        elif not occupied and start is not None:
            runs.append([start, second])
            start = None
    if start is not None:
        runs.append([start, len(bins)])
    return runs


def summarize_member(text_stream, member_name, *, check_budget=None):
    """Stream one exact member; retain partial counts on read/budget failures.

    Times are milliseconds since Korean local midnight, not event times.
    Per-drone occupancy uses fixed 86,400-byte arrays, independent of row count.
    Input rows need not be ordered by time or vehicle. No ID matching is done.
    """
    result = _empty_member(member_name)
    drones = {}
    check_budget = check_budget or (lambda: None)
    reader = csv.reader(text_stream, strict=True)
    try:
        check_budget()
        header = next(reader, None)
        if header is None:
            result["status"] = "EMPTY_MEMBER"
            result["missing_headers"] = list(EXPECTED_FIELDS)
            return result
        result["missing_headers"] = [f for f in EXPECTED_FIELDS if f not in header]
        result["unexpected_headers"] = sorted(set(header) - set(EXPECTED_FIELDS))
        result["duplicate_headers"] = sorted({f for f in header if header.count(f) > 1})
        if any(result[key] for key in ("missing_headers", "unexpected_headers", "duplicate_headers")):
            result["status"] = "PARTIAL_SCHEMA"
            return result
        while True:
            check_budget()
            row = next(reader, None)
            if row is None:
                break
            result["rows"] += 1
            if len(row) != len(header):
                result["malformed_rows"] += 1
            values = dict(zip(header, row))
            values = {field: values.get(field, "").strip() for field in EXPECTED_FIELDS}
            for field, value in values.items():
                if not value:
                    result["missing_by_field"][field] += 1

            stamp = None
            if values["Local_Time"]:
                try:
                    stamp = _time_ms(values["Local_Time"])
                    result["record_time_ms_range"] = _extend_range(result["record_time_ms_range"], stamp)
                except ValueError:
                    result["invalid_by_field"]["Local_Time"] += 1

            drone_id = None
            if values["Drone_ID"]:
                if values["Drone_ID"] in DRONE_VALUES:
                    drone_id = int(values["Drone_ID"])
                else:
                    result["invalid_by_field"]["Drone_ID"] += 1
            if drone_id is not None:
                if drone_id not in drones:
                    drones[drone_id] = {"drone_id": drone_id, "rows": 0,
                                        "record_time_ms_range": None, "bins": bytearray(86400)}
                drone = drones[drone_id]
                drone["rows"] += 1
                if stamp is not None:
                    drone["record_time_ms_range"] = _extend_range(drone["record_time_ms_range"], stamp)
                    drone["bins"][stamp // 1000] = 1

            for field in ("Local_X", "Local_Y"):
                if not values[field]:
                    continue
                try:
                    value = float(values[field])
                    if not math.isfinite(value):
                        raise ValueError("non-finite coordinate")
                    result["local_xy_bounds"][field] = _extend_range(result["local_xy_bounds"][field], value)
                except ValueError:
                    result["invalid_by_field"][field] += 1
            if values["Visibility"] and values["Visibility"] not in ("0", "1"):
                result["invalid_by_field"]["Visibility"] += 1

        has_missing = any(result["missing_by_field"][f] for f in EXPECTED_FIELDS if f not in OPTIONAL_FIELDS)
        if not result["rows"]:
            result["status"] = "HEADER_ONLY"
        elif has_missing or any(result["invalid_by_field"].values()) or result["malformed_rows"]:
            result["status"] = "PARTIAL_VALUES"
        else:
            result["status"] = "READ_COMPLETE"
    except TimeoutError as exc:
        result["status"] = "PARTIAL_BUDGET"
        result["errors"].append(str(exc))
    except (OSError, UnicodeError, csv.Error, zipfile.BadZipFile) as exc:
        result["status"] = "PARTIAL_READ_ERROR"
        result["errors"].append(f"{type(exc).__name__}: {exc}")
    finally:
        for drone_id in sorted(drones):
            drone = drones[drone_id]
            drone["record_presence_1s"] = _presence_runs(drone.pop("bins"))
            result["drones"].append(drone)
    return result


def inspect_archive_set(archive_dir, *, max_seconds=MAX_SECONDS):
    """Inspect existing named archives; ignore all non-target member bodies."""
    if not math.isfinite(max_seconds) or not 0 <= max_seconds <= MAX_SECONDS:
        raise ValueError("max_seconds must be between 0 and 900")
    started = time.monotonic()

    def check_budget():
        if time.monotonic() - started >= max_seconds:
            raise TimeoutError("900s inspection ceiling or requested lower test limit reached")

    report = {
        "status": "PARTIAL", "development_case_count": 1,
        "scientific_assessment": "NOT_PERFORMED",
        "validated_effective_coverage": None, "spillback_endpoint": None,
        "local_time_zone": "Asia/Seoul (UTC+09:00)",
        "coordinate_reference": "EPSG:5186",
        "record_presence_definition": "Observed record timestamps in half-open one-second runs; not road coverage or zero traffic",
        "limits": {"max_seconds": max_seconds, "max_archive_bytes": MAX_ARCHIVE_BYTES,
                   "max_summary_bytes": MAX_SUMMARY_BYTES, "threads": 1, "automatic_retries": 0},
        "archive_bytes": 0, "members": [], "errors": [],
    }
    for archive, names in EXPECTED_MEMBERS.items():
        for name in names:
            report["members"].append({"archive": archive, **_empty_member(name)})
    paths = {}
    for archive in EXPECTED_MEMBERS:
        path = Path(archive_dir) / archive
        try:
            report["archive_bytes"] += path.stat().st_size
            paths[archive] = path
        except OSError as exc:
            for member in report["members"]:
                if member["archive"] == archive:
                    member["status"] = "MISSING_ARCHIVE" if isinstance(exc, FileNotFoundError) else "PARTIAL_ARCHIVE_ERROR"
                    member["errors"].append(f"{type(exc).__name__}: {exc}")
    if report["archive_bytes"] > MAX_ARCHIVE_BYTES:
        report["errors"].append("Named archive bytes exceed 550 MiB; no member bodies read")
        for member in report["members"]:
            if member["status"] == "NOT_READ":
                member["status"] = "PARTIAL_ARCHIVE_BYTE_LIMIT"
        report["elapsed_seconds"] = time.monotonic() - started
        return report
    try:
        for archive, path in paths.items():
            check_budget()
            members = [m for m in report["members"] if m["archive"] == archive]
            try:
                with zipfile.ZipFile(path) as zipped:
                    entries = zipped.infolist()
                    for member in members:
                        check_budget()
                        matches = [entry for entry in entries if entry.filename == member["member"]]
                        if len(matches) != 1:
                            member["status"] = "MISSING_MEMBER" if not matches else "DUPLICATE_MEMBER"
                            continue
                        try:
                            with zipped.open(matches[0]) as raw:
                                with io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as stream:
                                    member.update(summarize_member(stream, member["member"], check_budget=check_budget))
                        except (OSError, RuntimeError, NotImplementedError, zipfile.BadZipFile) as exc:
                            member["status"] = "PARTIAL_READ_ERROR"
                            member["errors"].append(f"{type(exc).__name__}: {exc}")
                        check_budget()
            except TimeoutError:
                raise
            except (OSError, zipfile.BadZipFile) as exc:
                for member in members:
                    if member["status"] == "NOT_READ":
                        member["status"] = "PARTIAL_ARCHIVE_ERROR"
                        member["errors"].append(f"{type(exc).__name__}: {exc}")
    except TimeoutError as exc:
        report["errors"].append(str(exc))
        for member in report["members"]:
            if member["status"] == "NOT_READ":
                member["status"] = "PARTIAL_BUDGET"
    if not report["errors"] and all(member["status"] == "READ_COMPLETE" for member in report["members"]):
        report["status"] = "STRUCTURE_READ_COMPLETE"
    report["elapsed_seconds"] = time.monotonic() - started
    return report


def encode_summary(report, *, max_bytes=MAX_SUMMARY_BYTES):
    """Serialize without silently dropping detail or exceeding the return cap."""
    if not 0 <= max_bytes <= MAX_SUMMARY_BYTES:
        raise ValueError("max_bytes must be between 0 and 262144")
    encoded = json.dumps(report, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"
    if len(encoded.encode("utf-8")) > max_bytes:
        raise ValueError("Summary exceeds byte ceiling; detailed summary was not written")
    return encoded


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / SUMMARY_NAME
    # Reserve the output before reading, so an existing receipt is never replaced.
    with output.open("x", encoding="utf-8", newline="\n") as target:
        report = inspect_archive_set(args.archives_dir)
        try:
            encoded = encode_summary(report)
        except ValueError as exc:
            report = {
                "status": "PARTIAL_SUMMARY_SIZE", "development_case_count": 1,
                "scientific_assessment": "NOT_PERFORMED",
                "validated_effective_coverage": None, "spillback_endpoint": None,
                "errors": [str(exc)], "detail_omitted": True,
                "members": [{key: member[key] for key in (
                    "archive", "member", "recording_date", "intersection", "session", "status", "rows"
                )} for member in report["members"]],
            }
            encoded = encode_summary(report)
        target.write(encoded)
    print(f"{report['status']}: {output}")
    return 0 if report["status"] == "STRUCTURE_READ_COMPLETE" else 2


if __name__ == "__main__":
    raise SystemExit(main())
