from __future__ import annotations

import gzip
import io
import json
import shutil
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts.data import probe_ndw_metadata_directed_linkability_sequence_v03 as probe


ROOT = Path(__file__).resolve().parents[2]
CONFIG = (
    ROOT
    / "configs"
    / "observations"
    / "ndw_metadata_directed_linkability_sequence_v0.3.json"
)
MESSAGE_NAMESPACE = "http://datex2.eu/schema/3/messageContainer"
SITUATION_NAMESPACE = "http://datex2.eu/schema/3/situation"


@pytest.fixture
def work_dir() -> Path:
    root = ROOT / ".ndw_metadata_v03_test_work"
    root.mkdir(exist_ok=True)
    case = root / uuid.uuid4().hex
    case.mkdir()
    try:
        yield case
    finally:
        shutil.rmtree(case)
        try:
            root.rmdir()
        except OSError:
            pass


def _config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def _write_gzip(path: Path, text: str) -> None:
    with gzip.open(path, "wt", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def _dbf_bytes(
    fields: list[tuple[str, str, int, int]],
    rows: list[dict[str, str]],
    *,
    version_byte: int = 3,
    language_driver_byte: int = 87,
) -> bytes:
    header_length = 32 + 32 * len(fields) + 1
    record_length = 1 + sum(width for _, _, width, _ in fields)
    fixed = bytearray(32)
    fixed[0] = version_byte
    fixed[4:8] = len(rows).to_bytes(4, "little")
    fixed[8:10] = header_length.to_bytes(2, "little")
    fixed[10:12] = record_length.to_bytes(2, "little")
    fixed[29] = language_driver_byte
    descriptors = bytearray()
    for name, field_type, width, decimal_count in fields:
        descriptor = bytearray(32)
        encoded = name.encode("ascii")
        descriptor[: len(encoded)] = encoded
        descriptor[11] = ord(field_type)
        descriptor[16] = width
        descriptor[17] = decimal_count
        descriptors.extend(descriptor)
    encoded_rows = bytearray()
    for row in rows:
        encoded_rows.extend(b" ")
        for name, field_type, width, _ in fields:
            value = row.get(name, "")
            encoded = value.rjust(width) if field_type == "N" else value.ljust(width)
            encoded_rows.extend(encoded.encode("cp1252"))
    return bytes(fixed) + bytes(descriptors) + b"\r" + bytes(encoded_rows)


def _alertc_point(
    location: str,
    *,
    offset: float = 0.0,
    direction: str = "positive",
    affected: str | None = None,
    table_number: str = "6.13",
    table_version: str = "A",
) -> str:
    affected_xml = (
        f"<alertCAffectedDirection>{affected}</alertCAffectedDirection>"
        if affected is not None
        else ""
    )
    return f"""<alertCPoint xsi:type="d2:AlertCMethod4Point">
      <alertCLocationCountryCode>8</alertCLocationCountryCode>
      <alertCLocationTableNumber>{table_number}</alertCLocationTableNumber>
      <alertCLocationTableVersion>{table_version}</alertCLocationTableVersion>
      <alertCDirectionCoded>{direction}</alertCDirectionCoded>{affected_xml}
      <alertCMethod4PrimaryPointLocation>
        <alertCLocation><specificLocation>{location}</specificLocation></alertCLocation>
        <offsetDistance>{offset}</offsetDistance>
      </alertCMethod4PrimaryPointLocation>
    </alertCPoint>"""


def _alertc_linear(
    primary: str,
    secondary: str,
    *,
    direction: str = "positive",
    affected: str = "aligned",
) -> str:
    return f"""<alertCLinear xsi:type="d2:AlertCMethod4Linear">
      <alertCLocationCountryCode>8</alertCLocationCountryCode>
      <alertCLocationTableNumber>6.13</alertCLocationTableNumber>
      <alertCLocationTableVersion>A</alertCLocationTableVersion>
      <alertCDirectionCoded>{direction}</alertCDirectionCoded>
      <alertCAffectedDirection>{affected}</alertCAffectedDirection>
      <alertCMethod4PrimaryPointLocation>
        <alertCLocation><specificLocation>{primary}</specificLocation></alertCLocation>
        <offsetDistance>0</offsetDistance>
      </alertCMethod4PrimaryPointLocation>
      <alertCMethod4SecondaryPointLocation>
        <alertCLocation><specificLocation>{secondary}</specificLocation></alertCLocation>
        <offsetDistance>0</offsetDistance>
      </alertCMethod4SecondaryPointLocation>
    </alertCLinear>"""


def _legacy_document(records: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"
 xmlns:d2="http://datex2.eu/schema/2/2_0" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
 <soap:Body><d2:d2LogicalModel modelBaseVersion="2.0">
  <d2:payloadPublication xsi:type="d2:MeasurementSiteTablePublication">
   <d2:publicationTime>2026-09-20T10:00:00Z</d2:publicationTime>
   {records}
  </d2:payloadPublication>
 </d2:d2LogicalModel></soap:Body>
</soap:Envelope>"""


def _legacy_record(site_id: str, alertc: str, *, extra: str = "") -> str:
    return f"""<measurementSiteRecord id="{site_id}" version="1">
      <measurementSiteRecordVersionTime>2026-09-20T09:00:00Z</measurementSiteRecordVersionTime>
      <measurementSide>eastBound</measurementSide>
      <measurementSiteLocation>
        <locationForDisplay><latitude>52.0</latitude><longitude>5.0</longitude></locationForDisplay>
        {alertc}{extra}
      </measurementSiteLocation>
    </measurementSiteRecord>"""


def _event_document(location_body: str, *, second_record: str = "") -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<mc:messageContainer xmlns:mc="{MESSAGE_NAMESPACE}" xmlns:sit="{SITUATION_NAMESPACE}"
 xmlns:d2="{SITUATION_NAMESPACE}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
 modelBaseVersion="3">
 <mc:payload modelBaseVersion="3" xsi:type="sit:SituationPublication">
  <publicationTime>2026-09-20T12:02:00Z</publicationTime>
  <situation id="SIT1"><situationRecord xsi:type="sit:GeneralObstruction" id="E1" version="1">
   <situationRecordCreationTime>2026-09-20T11:59:30Z</situationRecordCreationTime>
   <situationRecordVersionTime>2026-09-20T11:59:30Z</situationRecordVersionTime>
   <probabilityOfOccurrence>certain</probabilityOfOccurrence><safetyRelatedMessage>true</safetyRelatedMessage>
   <validityStatus>definedByValidityTimeSpec</validityStatus><overallStartTime>2026-09-20T11:59:00Z</overallStartTime>
   <obstructionType>objectOnTheRoad</obstructionType>{location_body}
  </situationRecord>{second_record}</situation>
 </mc:payload>
</mc:messageContainer>"""


def _location_group(alertc: str, *, latitude: float = 52.0, longitude: float = 5.0, bearing: float = 90.0) -> str:
    return f"""<locationReference>
      <pointByCoordinates><latitude>{latitude}</latitude><longitude>{longitude}</longitude><bearing>{bearing}</bearing></pointByCoordinates>
      {alertc}
    </locationReference>"""


def _graph() -> dict:
    rows = [
        {"LOC": "A", "TYPE": "POINT", "POS": "B", "NEG": "0", "LIN": "L1"},
        {"LOC": "B", "TYPE": "POINT", "POS": "C", "NEG": "A", "LIN": "L2"},
        {"LOC": "C", "TYPE": "POINT", "POS": "D", "NEG": "B", "LIN": "L2"},
        {"LOC": "D", "TYPE": "POINT", "POS": "0", "NEG": "C", "LIN": "L3"},
        {"LOC": "L1", "TYPE": "LINE", "POS": "0", "NEG": "0", "LIN": "0"},
        {"LOC": "L2", "TYPE": "LINE", "POS": "0", "NEG": "0", "LIN": "0"},
        {"LOC": "L3", "TYPE": "LINE", "POS": "0", "NEG": "0", "LIN": "0"},
    ]
    return probe._build_vild_graph(
        rows,
        location_field="LOC",
        location_type_field="TYPE",
        selected_location_types=["POINT"],
        positive_field="POS",
        negative_field="NEG",
        linear_reference_field="LIN",
        null_successor_values=["0", ""],
        require_nonempty_linear_reference=True,
        invalid_linear_reference_values=["", "0"],
        required_linear_reference_target_type_prefix="L",
        table_identity=("8", "6.13", "A"),
    )


def _reference(location: str, direction: str = "positive", offset: float = 0.0) -> dict:
    return {
        "_valid": True,
        "method": "AlertCMethod4Point",
        "country_code": "8",
        "table_number": "6.13",
        "table_version": "A",
        "direction_coded": direction,
        "primary": {"specific_location": location, "offset_metres": offset},
        "itinerary_index": None,
    }


def _site(site_id: str, location: str, latitude: float) -> dict:
    return {
        "measurement_site_id": site_id,
        "site_version": "1",
        "latitude": latitude,
        "longitude": 5.0,
        "measurement_side": "eastBound",
        "direction_degrees": 90.0,
        "alertc_reference": _reference(location),
    }


def _selected_event(reference: dict) -> dict:
    return {
        "situation_id": "SIT1",
        "situation_record_id": "E1",
        "record_creation_time_utc": "2026-09-20T11:59:30+00:00",
        "latitude": 52.0,
        "longitude": 5.0,
        "bearing_degrees": 90.0,
        "alertc_references": [reference],
    }


def test_config_freezes_six_slots_identity_and_metadata_only_boundary() -> None:
    config = _config()
    sequence = config["snapshot_sequence"]
    assert len(sequence["slots"]) == 6
    assert sequence["cadence_seconds"] == 21600
    assert sequence["continue_after_first_success"] is True
    assert sequence["stop_only_after_all_planned_slots_are_resolved"] is True
    assert sequence["select_event_before_episode_deduplication"] is True
    assert sequence["duplicate_selected_event_does_not_trigger_runner_up_selection"] is True
    assert sequence["maximum_technical_attempts_per_slot"] == 3
    assert sequence["technical_retry_interval_seconds"] == 30
    assert sequence["retryable_technical_statuses"] == [
        "TECHNICAL_FAILURE",
        "TEMPORAL_ALIGNMENT_FAILURE",
    ]
    vild = config["feeds"]["vild_topology"]
    assert (
        vild["expected_country_code"],
        vild["expected_location_table_number"],
        vild["expected_location_table_version"],
    ) == ("8", "6.13", "A")
    assert (
        vild["official_active_from_date"],
        vild["official_active_through_date"],
    ) == ("2025-10-22", "2026-11-03")
    probe._validate_sequence_config(config)
    schema = vild["schema_contract"]
    assert schema["status"] == "FROZEN_DBF_v0.3"
    assert schema["storage_format"] == "DBF"
    assert schema["main_database_member_name"] == "VILD6.13.A.dbf"
    assert schema["main_database_record_count"] == 11939
    assert schema["dbf_version_byte"] == 3
    assert schema["dbf_language_driver_byte"] == 87
    assert schema["text_encoding"] == "cp1252"
    assert schema["required_field_descriptors"]["LOC_TYPE"] == {
        "type": "C",
        "width": 10,
        "decimal_count": 0,
    }
    assert len(schema["selected_location_types"]) == 23
    assert schema["excluded_floating_point_location_types"] == ["P3.7", "P3.8"]
    assert schema["null_successor_values"] == ["0"]
    assert config["execution_policy"]["traffic_value_access"] == "FORBIDDEN_IN_V0.3"
    assert config["directed_linkage"]["traffic_value_reader_is_absent_from_v0.3"] is True
    assert config["openlr_handling"]["decoded_openlr_topology_support"] == "ABSENT_IN_V0.3"
    assert config["openlr_handling"]["openlr_does_not_replace_a_missing_or_ambiguous_alertc_reference"] is True


def test_sequence_rejects_a_slot_outside_the_frozen_vild_activity_dates() -> None:
    config = _config()
    config["feeds"]["vild_topology"]["official_active_through_date"] = "2026-09-22"
    with pytest.raises(ValueError, match="activity dates"):
        probe._validate_sequence_config(config)


def test_legacy_parser_keeps_alertc_fields_inside_one_container(work_dir: Path) -> None:
    decoy = """<openlrLocationReference><alertCLocationTableNumber>wrong</alertCLocationTableNumber>
      <specificLocation>DECOY</specificLocation></openlrLocationReference>"""
    path = work_dir / "legacy.xml.gz"
    _write_gzip(
        path,
        _legacy_document(_legacy_record("S1", _alertc_point("B", offset=25), extra=decoy)),
    )
    parsed = probe._parse_legacy_site_table(path, {"S1"})
    record = parsed["_matched_records"]["S1"][0]
    assert len(record["alertc_references"]) == 1
    reference = record["alertc_references"][0]
    assert probe._table_identity(reference) == ("8", "6.13", "A")
    assert reference["primary"] == {"specific_location": "B", "offset_metres": 25.0}


def test_legacy_mapping_rejects_two_grouped_alertc_points(work_dir: Path) -> None:
    path = work_dir / "legacy.xml.gz"
    _write_gzip(
        path,
        _legacy_document(
            _legacy_record("S1", _alertc_point("B"), extra=_alertc_point("C"))
        ),
    )
    legacy = probe._parse_legacy_site_table(path, {"S1"})
    current = {
        "S1": {
            "measurement_site_id": "S1",
            "site_version": "2",
            "latitude": 52.0,
            "longitude": 5.0,
            "any_vehicle_flow": [{"index": 1, "period_seconds": 60.0}],
            "any_vehicle_speed": [{"index": 2, "period_seconds": 60.0}],
        }
    }
    mapping = probe._build_full_candidate_mapping(
        current,
        "2026-09-20T10:01:00+00:00",
        legacy,
        _config()["legacy_alertc_mapping"],
        ("8", "6.13", "A"),
    )
    assert mapping["mapping_counts"]["usable"] == 0


def test_event_point_parser_binds_reference_to_its_location_group(work_dir: Path) -> None:
    path = work_dir / "event.xml.gz"
    _write_gzip(path, _event_document(_location_group(_alertc_point("B", affected="aligned"))))
    events = probe._parse_events(path, _config()["feeds"]["current_events"]["schema_contract"])
    record = events["_records"][0]
    reference = record["alertc_references"][0]
    assert reference["location_group"] == {
        "container_local_name": "locationReference",
        "latitude": 52.0,
        "longitude": 5.0,
        "bearing_degrees": 90.0,
    }


def test_event_reference_does_not_borrow_coordinates_from_sibling_location(work_dir: Path) -> None:
    path = work_dir / "event.xml.gz"
    body = (
        "<locationReference><pointByCoordinates><latitude>52</latitude><longitude>5</longitude>"
        "<bearing>90</bearing></pointByCoordinates></locationReference>"
        f"<locationReference>{_alertc_point('B', affected='aligned')}</locationReference>"
    )
    _write_gzip(path, _event_document(body))
    events = probe._parse_events(path, _config()["feeds"]["current_events"]["schema_contract"])
    assert events["_records"][0]["alertc_references"][0]["location_group"] is None


def test_event_linear_preserves_primary_secondary_and_itinerary_index(work_dir: Path) -> None:
    path = work_dir / "event.xml.gz"
    body = (
        '<locationContainedInItinerary index="4">'
        + _location_group(_alertc_linear("C", "B"))
        + "</locationContainedInItinerary>"
    )
    _write_gzip(path, _event_document(body))
    reference = probe._parse_events(
        path, _config()["feeds"]["current_events"]["schema_contract"]
    )["_records"][0]["alertc_references"][0]
    assert reference["method"] == "AlertCMethod4Linear"
    assert reference["primary"]["specific_location"] == "C"
    assert reference["secondary"]["specific_location"] == "B"
    assert reference["itinerary_index"] == "4"


def test_event_is_selected_before_episode_deduplication_without_runner_up() -> None:
    config = _config()
    first = {
        "situation_id": "S1",
        "situation_record_id": "E1",
        "record_version": "1",
        "record_type": "GeneralObstruction",
        "record_subtype": "objectOnTheRoad",
        "record_creation_time_utc": "2026-09-20T11:59:30Z",
        "record_version_time_utc": "2026-09-20T11:59:30Z",
        "overall_start_time_utc": "2026-09-20T11:59:00Z",
        "overall_end_time_utc": None,
        "probability_of_occurrence": "certain",
        "safety_related_message": "true",
        "validity_status": "definedByValidityTimeSpec",
        "latitudes": ["52"],
        "longitudes": ["5"],
        "bearing_degrees": 90.0,
        "alertc_references": [],
    }
    second = dict(first, situation_record_id="E2", record_creation_time_utc="2026-09-20T11:59:00Z")
    key = {field: first[field] for field in config["snapshot_sequence"]["event_episode_key_fields"]}
    result = probe._select_event_then_deduplicate(
        [second, first],
        datetime(2026, 9, 20, 12, tzinfo=timezone.utc),
        datetime(2026, 9, 20, 12, tzinfo=timezone.utc),
        config["event_selection"],
        config["snapshot_sequence"],
        [key],
    )
    assert result["status"] == "NO_NEW_ELIGIBLE_CURRENT_EVENT"
    assert result["selected_event"]["situation_record_id"] == "E1"
    assert result["eligible_event_count"] == 2


def test_directed_pair_uses_successors_across_linear_reference_changes() -> None:
    config = _config()
    reference = _reference("B")
    reference.update(
        {
            "affected_direction": "aligned",
            "location_group": {
                "container_local_name": "locationReference",
                "latitude": 52.0,
                "longitude": 5.0,
                "bearing_degrees": 90.0,
            },
        }
    )
    result = probe._select_directed_site_pair(
        _selected_event(reference),
        [_site("UP", "A", 52.001), _site("DOWN", "C", 51.999)],
        _graph(),
        config["event_alertc_reference"],
        config["directed_linkage"],
    )
    assert result["status"] == "DIRECTED_EVENT_SITE_PAIR_FROZEN_TRAFFIC_VALUES_NOT_READ"
    assert result["upstream_site"]["measurement_site_id"] == "UP"
    assert result["downstream_site"]["measurement_site_id"] == "DOWN"
    assert result["traffic_values_read"] is False
    assert result["upstream_path_audit"]["linear_reference_sequence"] == ["L1", "L2"]


def test_table_identity_mismatch_is_not_joined() -> None:
    config = _config()
    reference = _reference("B")
    reference.update(
        {
            "table_version": "B",
            "affected_direction": "aligned",
            "location_group": {
                "container_local_name": "locationReference",
                "latitude": 52.0,
                "longitude": 5.0,
                "bearing_degrees": 90.0,
            },
        }
    )
    result = probe._select_directed_site_pair(
        _selected_event(reference),
        [_site("UP", "A", 52.001), _site("DOWN", "C", 51.999)],
        _graph(),
        config["event_alertc_reference"],
        config["directed_linkage"],
    )
    assert result["status"] == "SELECTED_EVENT_ALERTC_TABLE_IDENTITY_MISMATCH"


@pytest.mark.parametrize("affected_direction", ["opposite", "both"])
def test_reverse_affected_direction_is_not_fabricated_from_coded_offset(
    affected_direction: str,
) -> None:
    config = _config()
    reference = _reference("B")
    reference.update(
        {
            "affected_direction": affected_direction,
            "location_group": {
                "container_local_name": "locationReference",
                "latitude": 52.0,
                "longitude": 5.0,
                "bearing_degrees": 90.0,
            },
        }
    )
    result = probe._select_directed_site_pair(
        _selected_event(reference),
        [_site("UP", "A", 52.001), _site("DOWN", "C", 51.999)],
        _graph(),
        config["event_alertc_reference"],
        config["directed_linkage"],
    )
    assert result == {
        "status": "SELECTED_EVENT_AFFECTED_DIRECTION_REQUIRES_OFFICIAL_REVERSE_POSITION_TRANSFORM",
        "affected_direction": affected_direction,
    }


def test_frozen_dbf_reader_exposes_vild_successor_fields() -> None:
    fields = [
        ("LOC_NR", "C", 5, 0),
        ("POS_OFF", "C", 5, 0),
        ("NEG_OFF", "C", 5, 0),
        ("LIN_REF", "C", 5, 0),
    ]
    payload = _dbf_bytes(
        fields,
        [
            {"LOC_NR": "A", "POS_OFF": "B", "NEG_OFF": "0", "LIN_REF": "L1"},
            {"LOC_NR": "B", "POS_OFF": "0", "NEG_OFF": "A", "LIN_REF": "L2"},
        ],
    )
    rows = list(probe._read_dbf_rows(io.BytesIO(payload), "cp1252"))
    assert rows == [
        {"LOC_NR": "A", "POS_OFF": "B", "NEG_OFF": "0", "LIN_REF": "L1"},
        {"LOC_NR": "B", "POS_OFF": "0", "NEG_OFF": "A", "LIN_REF": "L2"},
    ]


def test_schema_preflight_reads_only_main_dbf_for_mixed_location_semantics(
    work_dir: Path,
) -> None:
    fields = [
        ("LOC_NR", "N", 6, 0),
        ("LOC_TYPE", "C", 10, 0),
        ("FIRST_NAME", "C", 39, 0),
        ("LIN_REF", "N", 6, 0),
        ("POS_OFF", "N", 6, 0),
        ("NEG_OFF", "N", 6, 0),
    ]
    mixed_rows = [
        {"LOC_NR": "0", "LOC_TYPE": "V1.0", "FIRST_NAME": "6.13.A", "LIN_REF": "0", "POS_OFF": "0", "NEG_OFF": "0"},
        {"LOC_NR": "1", "LOC_TYPE": "POINT", "LIN_REF": "10", "POS_OFF": "2", "NEG_OFF": "0"},
        {"LOC_NR": "2", "LOC_TYPE": "POINT", "LIN_REF": "10", "POS_OFF": "0", "NEG_OFF": "1"},
        {"LOC_NR": "10", "LOC_TYPE": "LINE", "LIN_REF": "", "POS_OFF": "", "NEG_OFF": ""},
        {"LOC_NR": "20", "LOC_TYPE": "AREA", "LIN_REF": "", "POS_OFF": "", "NEG_OFF": ""},
    ]
    main = _dbf_bytes(fields, mixed_rows)
    auxiliary = _dbf_bytes(
        [("LOC_NR", "N", 6, 0)],
        [{"LOC_NR": "1"}, {"LOC_NR": "2"}],
    )
    archive_path = work_dir / "synthetic_vild.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("VILD6.13.A.dbf", main)
        archive.writestr("WGS84/vild_point.dbf", auxiliary)
        archive.writestr("RD/vild_point.dbf", auxiliary)
        for index in range(35):
            archive.writestr(f"other/member_{index:02d}.txt", b"")
    feed = json.loads(json.dumps(_config()["feeds"]["vild_topology"]))
    feed["schema_contract"]["main_database_uncompressed_bytes"] = len(main)
    feed["schema_contract"]["main_database_record_count"] = 5
    observed = probe.inspect_vild_archive_schema(archive_path, feed)
    assert observed["status"] == "VILD_DBF_CONTENT_PREFLIGHT_COMPLETE"
    assert observed["archive_member_count"] == 38
    assert observed["content"]["loc_type_distribution"] == {
        "AREA": 1,
        "LINE": 1,
        "POINT": 2,
        "V1.0": 1,
    }
    assert observed["content"]["version_record"] == {
        "location_number": "0",
        "location_type": "V1.0",
        "first_name": "6.13.A",
    }
    assert observed["content"]["location_numbers"]["duplicate_value_count"] == 0
    positive_points = observed["content"]["successors"]["positive"]["by_location_type"]["POINT"]
    assert positive_points["zero_count"] == 1
    assert positive_points["resolves_to_any_location_count"] == 1
    assert positive_points["target_location_type_counts"] == {"POINT": 1}
    assert positive_points["unresolved_nonblank_nonzero"]["count"] == 0
    point_linear = observed["content"]["linear_reference"]["by_location_type"]["POINT"]
    assert point_linear["blank_count"] == 0
    assert point_linear["target_location_type_counts"] == {"LINE": 2}
    version_positive = observed["content"]["successors"]["positive"]["by_location_type"]["V1.0"]
    assert version_positive["zero_count"] == 1
    assert version_positive["resolves_to_any_location_count"] == 0
    assert version_positive["target_location_type_counts"] == {}
    version_linear = observed["content"]["linear_reference"]["by_location_type"]["V1.0"]
    assert version_linear["zero_count"] == 1
    assert version_linear["resolves_to_any_location_count"] == 0
    assert version_linear["target_location_type_counts"] == {}
    assert [item["field_names"] for item in observed["auxiliary_vild_point_databases"]] == [
        ["LOC_NR"],
        ["LOC_NR"],
    ]
    assert all(
        item["role"] == "GEOMETRY_ATTRIBUTE_ONLY_NOT_MAIN_TOPOLOGY"
        for item in observed["auxiliary_vild_point_databases"]
    )
    graph = probe._build_vild_graph(
        mixed_rows,
        location_field="LOC_NR",
        location_type_field="LOC_TYPE",
        selected_location_types=["POINT"],
        positive_field="POS_OFF",
        negative_field="NEG_OFF",
        linear_reference_field="LIN_REF",
        null_successor_values=["0", ""],
        require_nonempty_linear_reference=True,
        invalid_linear_reference_values=["", "0"],
        required_linear_reference_target_type_prefix="L",
        table_identity=("8", "6.13", "A"),
    )
    assert graph["location_count"] == 2
    assert graph["selected_location_types"] == ["POINT"]


def test_vild_graph_rejects_a_missing_successor_column() -> None:
    with pytest.raises(ValueError, match="lacks frozen fields: POS"):
        probe._build_vild_graph(
            [{"LOC": "A", "TYPE": "POINT", "NEG": "0", "LIN": "L1"}],
            location_field="LOC",
            location_type_field="TYPE",
            selected_location_types=["POINT"],
            positive_field="POS",
            negative_field="NEG",
            linear_reference_field="LIN",
            null_successor_values=["0", ""],
            require_nonempty_linear_reference=True,
            invalid_linear_reference_values=["", "0"],
            required_linear_reference_target_type_prefix="L",
            table_identity=("8", "6.13", "A"),
        )


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        (
            [{"LOC": "A", "TYPE": "POINT", "POS": "0", "NEG": "0", "LIN": "0"}],
            "has no linear reference",
        ),
        (
            [{"LOC": "A", "TYPE": "POINT", "POS": "0", "NEG": "0", "LIN": "L1"}],
            "has an unresolved linear reference",
        ),
        (
            [
                {"LOC": "A", "TYPE": "POINT", "POS": "0", "NEG": "0", "LIN": "10"},
                {"LOC": "10", "TYPE": "AREA", "POS": "0", "NEG": "0", "LIN": "0"},
            ],
            "does not target a line",
        ),
    ],
)
def test_vild_graph_rejects_invalid_selected_point_linear_reference(
    rows: list[dict[str, str]], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        probe._build_vild_graph(
            rows,
            location_field="LOC",
            location_type_field="TYPE",
            selected_location_types=["POINT"],
            positive_field="POS",
            negative_field="NEG",
            linear_reference_field="LIN",
            null_successor_values=["0"],
            require_nonempty_linear_reference=True,
            invalid_linear_reference_values=["", "0"],
            required_linear_reference_target_type_prefix="L",
            table_identity=("8", "6.13", "A"),
        )


def test_frozen_vild_contract_rejects_another_table_identity() -> None:
    feed = json.loads(json.dumps(_config()["feeds"]["vild_topology"]))
    feed["schema_contract"].update(
        {
            "status": "FROZEN_DBF_v0.3",
            "selected_location_types": ["POINT"],
            "null_successor_values": ["0", ""],
            "require_nonempty_linear_reference_for_selected_rows": True,
            "observed_table_identity": {
                "country_code": "8",
                "table_number": "6.14",
                "table_version": "A",
            },
        }
    )
    with pytest.raises(ValueError, match="identity differs"):
        probe._frozen_vild_contract(feed)


def test_frozen_point_type_contract_rejects_an_unreviewed_point_type() -> None:
    contract = json.loads(
        json.dumps(_config()["feeds"]["vild_topology"]["schema_contract"])
    )
    rows = [
        {"LOC_TYPE": location_type}
        for location_type in (
            contract["selected_location_types"]
            + contract["excluded_floating_point_location_types"]
            + ["P9.9"]
        )
    ]
    with pytest.raises(ValueError, match="differ from the reviewed table"):
        probe._validate_vild_point_type_contract(rows, contract)


def test_unresolved_vild_schema_stops_before_any_download(
    work_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config()
    config["feeds"]["vild_topology"]["schema_contract"]["status"] = (
        "DBF_CONTENT_PREFLIGHT_REQUIRED"
    )
    monkeypatch.setattr(probe.v02.platform, "system", lambda: "Linux")

    def forbidden_fetch(*args: object, **kwargs: object) -> None:
        raise AssertionError("feed download occurred before VILD schema was frozen")

    monkeypatch.setattr(probe.v02, "_curl_fetch", forbidden_fetch)
    output = work_dir / "result"
    result = probe.run_probe(
        config,
        output,
        "test-commit",
        config["execution_policy"]["required_server_acknowledgement"],
        "S01",
        observed_at=datetime(2026, 9, 22, 0, 0, 1, tzinfo=timezone.utc),
    )
    assert result["status"] == "VILD_SCHEMA_PREFLIGHT_REQUIRED"
    assert result["feed_receipts"] == []
    assert result["traffic_values_read"] is False
    assert sorted(path.name for path in output.iterdir()) == ["run-summary.json", "run.log"]


@pytest.mark.parametrize(
    "summary",
    [
        {
            "sequence_id": "NDW_V03_20260922_20260923_6H",
            "slot_id": "S01",
            "status": "UNRECOGNIZED_STATUS",
            "selected_event_episode_key": None,
        },
        {
            "sequence_id": "NDW_V03_20260922_20260923_6H",
            "slot_id": "S01",
            "status": "NO_NEW_ELIGIBLE_CURRENT_EVENT",
            "selected_event_episode_key": {
                "situation_id": "S1",
                "situation_record_id": "E1",
            },
        },
    ],
)
def test_prior_slot_requires_a_resolved_status_and_exact_episode_key(
    summary: dict,
) -> None:
    with pytest.raises(ValueError, match="not resolved|invalid episode key"):
        probe._validate_prior_summaries(_config(), "S02", [summary])


def test_v03_source_contains_no_traffic_value_reader() -> None:
    source = Path(probe.__file__).read_text(encoding="utf-8")
    assert "_parse_selected_measurements" not in source
    assert "vehicleFlowRate" not in source
    assert "averageVehicleSpeed" not in source
