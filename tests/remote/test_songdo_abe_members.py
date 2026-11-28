"""Artificial CSV/ZIP fixtures only; no Songdo observations or remote execution."""
import csv
import io
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
import zipfile

import pytest

from scripts.remote import inspect_songdo_abe_members as reader


FIELDS = (
    "Vehicle_ID", "Local_Time", "Drone_ID", "Ortho_X", "Ortho_Y", "Local_X",
    "Local_Y", "Latitude", "Longitude", "Vehicle_Length", "Vehicle_Width",
    "Vehicle_Class", "Vehicle_Speed", "Vehicle_Acceleration", "Road_Section",
    "Lane_Number", "Visibility",
)
ARCHIVES = {
    "2022-10-05_A.zip": ("2022-10-05_A_AM3.csv", "2022-10-05_A_AM4.csv"),
    "2022-10-05_B.zip": ("2022-10-05_B_AM3.csv", "2022-10-05_B_AM4.csv"),
    "2022-10-05_E.zip": ("2022-10-05_E_AM3.csv", "2022-10-05_E_AM4.csv"),
}
MEMBER = "2022-10-05_A_AM3.csv"


@pytest.fixture
def tmp_path():
    # Windows Python 3.13 mode-0700 temp directories are inaccessible here.
    # Keep each artificial fixture in an ordinary workspace directory; preserve it.
    directory = (
        Path(__file__).resolve().parents[2]
        / "artifacts/local_fixtures/songdo_reader_20261112"
        / f"synthetic_{uuid4().hex}"
    )
    directory.mkdir()
    return directory


def row(**changes):
    values = dict(zip(FIELDS, (
        "7", "00:00:00.000", "1", "100", "200", "0", "10", "37", "126",
        "4", "2", "0", "0", "0", "1_1", "1", "1",
    )))
    values.update(changes)
    return values


def csv_text(rows, fields=FIELDS):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(fields)
    writer.writerows([record[field] for field in fields] for record in rows)
    return stream.getvalue()


def summarize(rows):
    return reader.summarize_member(io.StringIO(csv_text(rows)), MEMBER)


def make_archives(tmp_path, replacements=None, extras=None, omitted=()):
    for archive, members in ARCHIVES.items():
        if archive in omitted:
            continue
        with zipfile.ZipFile(tmp_path / archive, "w") as zipped:
            for member in members:
                content = (replacements or {}).get(member, csv_text([row()]))
                if content is not None:
                    zipped.writestr(member, content)
            for member, content in (extras or {}).get(archive, []):
                zipped.writestr(member, content)
    return tmp_path


def test_fixed_scope_matches_six_author_named_members():
    assert reader.EXPECTED_MEMBERS == ARCHIVES
    assert tuple(reader.EXPECTED_FIELDS) == FIELDS


def test_unordered_fractional_times_keep_second_boundary_and_gap():
    report = summarize([
        row(Local_Time="00:00:03.050", Local_X="-4", Local_Y="12"),
        row(Local_Time="00:00:00.999", Local_X="2", Local_Y="8"),
        row(Local_Time="00:00:01.000"), row(Local_Time="00:00:03.000"),
    ])
    assert report["status"] == "READ_COMPLETE"
    assert report["rows"] == 4
    assert report["record_time_ms_range"] == [999, 3050]
    assert report["local_xy_bounds"] == {"Local_X": [-4, 2], "Local_Y": [8, 12]}
    assert report["drones"][0]["record_presence_1s"] == [[0, 2], [3, 4]]


def test_reused_id_does_not_merge_drone_records_or_count_vehicles():
    report = summarize([
        row(Local_Time="00:00:02.000"), row(Local_Time="00:00:00.000"),
        row(Drone_ID="2", Local_Time="00:00:05.500"),
    ])
    drones = {item["drone_id"]: item for item in report["drones"]}
    assert report["rows"] == 3
    assert drones[1]["rows"] == 2 and drones[2]["rows"] == 1
    assert drones[1]["record_time_ms_range"] == [0, 2000]
    assert drones[1]["record_presence_1s"] == [[0, 1], [2, 3]]
    assert drones[2]["record_time_ms_range"] == [5500, 5500]
    assert drones[2]["record_presence_1s"] == [[5, 6]]
    assert "vehicle_count" not in json.dumps(report).lower()


def test_optional_blanks_are_missing_not_numeric_zero():
    report = summarize([
        row(Vehicle_Length="", Vehicle_Width="", Vehicle_Speed="",
            Vehicle_Acceleration="", Road_Section="", Lane_Number=""), row(),
    ])
    assert report["status"] == "READ_COMPLETE"
    for field in ("Vehicle_Length", "Vehicle_Width", "Vehicle_Speed",
                  "Vehicle_Acceleration", "Road_Section", "Lane_Number"):
        assert report["missing_by_field"][field] == 1
        assert report["invalid_by_field"][field] == 0
    assert report["missing_by_field"]["Local_X"] == 0
    assert report["local_xy_bounds"]["Local_X"] == [0, 0]


def test_missing_header_is_explicit_and_not_complete():
    fields = tuple(field for field in FIELDS if field != "Local_Y")
    report = reader.summarize_member(io.StringIO(csv_text([row()], fields)), MEMBER)
    assert report["status"] != "READ_COMPLETE"
    assert report["missing_headers"] == ["Local_Y"]


def test_header_reordering_preserves_field_meanings():
    fields = tuple(reversed(FIELDS))
    report = reader.summarize_member(io.StringIO(csv_text([
        row(Local_Time="08:30:01.234", Local_X="123", Local_Y="456"),
    ], fields)), MEMBER)
    assert report["status"] == "READ_COMPLETE"
    assert report["record_time_ms_range"] == [30601234, 30601234]
    assert report["local_xy_bounds"] == {"Local_X": [123, 123], "Local_Y": [456, 456]}


@pytest.mark.parametrize("extra", [False, True])
def test_row_width_mismatch_is_not_complete(extra):
    values = [row()[field] for field in FIELDS]
    values = values + ["unexpected"] if extra else values[:-1]
    stream = io.StringIO()
    csv.writer(stream).writerows([FIELDS, values])
    report = reader.summarize_member(io.StringIO(stream.getvalue()), MEMBER)
    assert report["status"] != "READ_COMPLETE"
    assert report["malformed_rows"] == 1


@pytest.mark.parametrize("field,value", [
    ("Local_Time", "25:00:00.000"), ("Local_Time", "00:00:60.000"),
    ("Local_X", "nan"), ("Local_Y", "inf"),
])
def test_invalid_time_or_nonfinite_coordinates_are_reported(field, value):
    report = summarize([row(**{field: value})])
    assert report["status"] != "READ_COMPLETE"
    assert report["invalid_by_field"][field] == 1


@pytest.mark.parametrize("content,status", [("", "EMPTY_MEMBER"),
                                                   (csv_text([]), "HEADER_ONLY")])
def test_empty_and_header_only_have_no_observed_time(content, status):
    report = reader.summarize_member(io.StringIO(content), MEMBER)
    assert report["status"] == status
    assert report["rows"] == 0 and report["record_time_ms_range"] is None
    assert report["drones"] == []


def test_six_structural_successes_are_one_case_not_scientific_completion(tmp_path):
    report = reader.inspect_archive_set(make_archives(tmp_path))
    assert report["status"] == "STRUCTURE_READ_COMPLETE"
    assert report["development_case_count"] == 1
    assert report["validated_effective_coverage"] is None
    assert report["spillback_endpoint"] is None
    assert report["scientific_assessment"] == "NOT_PERFORMED"
    assert {(item["archive"], item["member"]) for item in report["members"]} == {
        (archive, member) for archive, members in ARCHIVES.items() for member in members
    }
    assert all(item["rows"] == 1 for item in report["members"])


def test_each_of_six_slots_retains_its_own_data(tmp_path):
    members = [member for pair in ARCHIVES.values() for member in pair]
    replacements = {
        member: csv_text([row(Local_Time=f"08:00:0{index}.123", Local_X=str(index))])
        for index, member in enumerate(members)
    }
    report = reader.inspect_archive_set(make_archives(tmp_path, replacements=replacements))
    assert report["status"] == "STRUCTURE_READ_COMPLETE"
    by_member = {item["member"]: item for item in report["members"]}
    for index, member in enumerate(members):
        assert by_member[member]["record_time_ms_range"] == [28800123 + index * 1000] * 2
        assert by_member[member]["local_xy_bounds"]["Local_X"] == [index, index]


def test_non_target_member_body_is_never_opened(tmp_path, monkeypatch):
    make_archives(tmp_path, extras={"2022-10-05_A.zip": [("AM5.csv", b"\xff")]})
    original_open = zipfile.ZipFile.open

    def target_only(zipped, name, *args, **kwargs):
        assert (name.filename if isinstance(name, zipfile.ZipInfo) else name) != "AM5.csv"
        return original_open(zipped, name, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "open", target_only)
    assert reader.inspect_archive_set(tmp_path)["status"] == "STRUCTURE_READ_COMPLETE"


def test_member_in_wrong_archive_cannot_fill_missing_slot(tmp_path):
    make_archives(tmp_path, replacements={MEMBER: None}, extras={
        "2022-10-05_B.zip": [(MEMBER, csv_text([row()]))],
    })
    report = reader.inspect_archive_set(tmp_path)
    assert report["status"] == "PARTIAL" and len(report["members"]) == 6
    slots = {(item["archive"], item["member"]): item for item in report["members"]}
    assert len(slots) == 6
    assert slots[("2022-10-05_A.zip", MEMBER)]["status"] != "READ_COMPLETE"
    assert sum(item["status"] == "READ_COMPLETE" for item in slots.values()) == 5


def test_duplicate_target_member_is_not_silently_selected(tmp_path):
    with pytest.warns(UserWarning, match="Duplicate name"):
        make_archives(tmp_path, extras={"2022-10-05_A.zip": [(MEMBER, csv_text([row()]))]})
    report = reader.inspect_archive_set(tmp_path)
    assert report["status"] == "PARTIAL" and len(report["members"]) == 6
    assert next(item for item in report["members"] if item["member"] == MEMBER)[
        "status"] != "READ_COMPLETE"


def test_missing_archive_retains_both_expected_slots(tmp_path):
    report = reader.inspect_archive_set(make_archives(tmp_path, omitted=("2022-10-05_E.zip",)))
    assert report["status"] == "PARTIAL" and len(report["members"]) == 6
    assert sum(item["status"] == "READ_COMPLETE" for item in report["members"]) == 4


def test_budget_callback_stops_reading_without_success():
    checks = 0

    def expire():
        nonlocal checks
        checks += 1
        if checks >= 3:
            raise TimeoutError("artificial budget exhausted")

    report = reader.summarize_member(io.StringIO(csv_text([row()] * 10)), MEMBER,
                                     check_budget=expire)
    assert report["status"] == "PARTIAL_BUDGET"
    assert report["rows"] < 10


def test_max_seconds_boundary_expires_without_sleep(tmp_path, monkeypatch):
    make_archives(tmp_path)
    readings = iter([100.0])
    monkeypatch.setattr(reader.time, "monotonic", lambda: next(readings, 1000.0))
    report = reader.inspect_archive_set(tmp_path, max_seconds=900)
    assert report["status"] == "PARTIAL" and len(report["members"]) == 6
    assert not any(item["status"] == "READ_COMPLETE" for item in report["members"])


def test_json_size_cap_fails_instead_of_truncating():
    report = {"status": "PARTIAL", "message": "artificial fixture"}
    encoded = reader.encode_summary(report)
    assert json.loads(encoded) == report
    assert reader.encode_summary(report, max_bytes=len(encoded)) == encoded
    with pytest.raises(ValueError):
        reader.encode_summary(report, max_bytes=len(encoded) - 1)


def test_cli_preserves_existing_summary(tmp_path):
    archives = tmp_path / "archives"
    archives.mkdir()
    make_archives(archives)
    output = tmp_path / "output"
    output.mkdir()
    summary = output / "songdo_abe_inspection.json"
    summary.write_bytes(b"existing artificial result\n")
    result = subprocess.run([
        sys.executable, str(Path(reader.__file__).resolve()), "--archives-dir", str(archives),
        "--output-dir", str(output),
    ], capture_output=True, text=True, encoding="utf-8", timeout=20, check=False)
    assert result.returncode != 0
    assert summary.read_bytes() == b"existing artificial result\n"


def test_cli_writes_artificial_complete_structure_not_science(tmp_path):
    archives = tmp_path / "archives"
    archives.mkdir()
    make_archives(archives)
    output = tmp_path / "output"
    result = subprocess.run([
        sys.executable, str(Path(reader.__file__).resolve()), "--archives-dir", str(archives),
        "--output-dir", str(output),
    ], capture_output=True, text=True, encoding="utf-8", timeout=20, check=False)
    assert result.returncode == 0, result.stderr
    summary = output / "songdo_abe_inspection.json"
    report = json.loads(summary.read_text(encoding="utf-8"))
    assert report["status"] == "STRUCTURE_READ_COMPLETE" and len(report["members"]) == 6
    assert report["scientific_assessment"] == "NOT_PERFORMED"
    assert report["validated_effective_coverage"] is None
    assert summary.stat().st_size <= 262144
