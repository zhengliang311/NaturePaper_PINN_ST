from __future__ import annotations

import gzip
import importlib.util
import json
import shutil
import uuid
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "data" / "probe_ndw_current_structured_linkability_v02.py"
CONFIG = (
    ROOT
    / "configs"
    / "observations"
    / "ndw_current_structured_linkability_probe_v0.2.json"
)
SPEC = importlib.util.spec_from_file_location("ndw_structured_probe", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)

MESSAGE_CONTAINER_NAMESPACE = "http://datex2.eu/schema/3/messageContainer"
ROAD_TRAFFIC_NAMESPACE = "http://datex2.eu/schema/3/roadTrafficData"
SITUATION_NAMESPACE = "http://datex2.eu/schema/3/situation"


@pytest.fixture
def work_dir() -> Path:
    root = ROOT / ".ndw_structured_test_work"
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


def _write_gzip(path: Path, text: str) -> None:
    with gzip.open(path, "wb") as handle:
        handle.write(text.encode("utf-8"))


def _current_site(
    site_id: str, latitude: float, longitude: float, version: str = "7"
) -> str:
    return f"""<measurementSite id="{site_id}" version="{version}">
      <measurementSiteRecordVersionTime>2026-09-19T10:00:00Z</measurementSiteRecordVersionTime>
      <measurementSiteName><value>opaque hrl/hrr text richting West</value></measurementSiteName>
      <measurementSpecificCharacteristics index="1"><period>60</period><specificMeasurementValueType>trafficFlow</specificMeasurementValueType><vehicleType>anyVehicle</vehicleType></measurementSpecificCharacteristics>
      <measurementSpecificCharacteristics index="2"><period>60</period><specificMeasurementValueType>trafficSpeed</specificMeasurementValueType><vehicleType>anyVehicle</vehicleType></measurementSpecificCharacteristics>
      <measurementSiteLocation><latitude>{latitude}</latitude><longitude>{longitude}</longitude></measurementSiteLocation>
    </measurementSite>"""


def _v3_document(
    type_prefix: str, type_namespace: str, type_local_name: str, body: str
) -> str:
    return f"""<mc:messageContainer
      xmlns:mc="{MESSAGE_CONTAINER_NAMESPACE}"
      xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
      xmlns:{type_prefix}="{type_namespace}" modelBaseVersion="3">
      <mc:payload modelBaseVersion="3" xsi:type="{type_prefix}:{type_local_name}">
      {body}</mc:payload></mc:messageContainer>"""


def _current_document(body: str) -> str:
    return _v3_document(
        "rt",
        ROAD_TRAFFIC_NAMESPACE,
        "MeasurementSiteTablePublication",
        "<publicationTime>2026-09-20T12:00:00Z</publicationTime>" + body,
    )


def _legacy_site(
    site_id: str,
    latitude: float,
    longitude: float,
    specific_location: str,
    side: str = "eastBound",
) -> str:
    return f"""<measurementSiteRecord id="{site_id}" version="1">
      <measurementSiteRecordVersionTime>2026-09-19T10:00:00Z</measurementSiteRecordVersionTime>
      <measurementSiteName><value>free text deliberately unused</value></measurementSiteName>
      <measurementSpecificCharacteristics><measurementSide>{side}</measurementSide></measurementSpecificCharacteristics>
      <measurementSiteLocation>
        <locationForDisplay><latitude>{latitude}</latitude><longitude>{longitude}</longitude></locationForDisplay>
        <roadNumber><value>unused-road-number</value></roadNumber>
        <specificLocation>{specific_location}</specificLocation>
      </measurementSiteLocation>
    </measurementSiteRecord>"""


def _legacy_document(body: str) -> str:
    return f"""<SOAP:Envelope xmlns:SOAP="http://schemas.xmlsoap.org/soap/envelope/">
      <SOAP:Body><d2LogicalModel xmlns="http://datex2.eu/schema/2/2_0"
      xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" modelBaseVersion="2">
      <payloadPublication xsi:type="MeasurementSiteTablePublication">
      <publicationTime>2026-09-20T11:00:00Z</publicationTime>{body}
      </payloadPublication></d2LogicalModel></SOAP:Body></SOAP:Envelope>"""


def _measurement_site(
    site_id: str,
    flow: float,
    speed: float,
    *,
    flow_error: bool = False,
    version: str = "7",
) -> str:
    error = "<dataError>true</dataError>" if flow_error else ""
    return f"""<siteMeasurements>
      <measurementSiteReference id="{site_id}" version="{version}"/>
      <physicalQuantity index="1">{error}<vehicleFlowRate>{flow}</vehicleFlowRate></physicalQuantity>
      <physicalQuantity index="2"><averageVehicleSpeed numberOfInputValuesUsed="5"><speed>{speed}</speed></averageVehicleSpeed></physicalQuantity>
      <measurementTimeDefault><timeValue>2026-09-20T12:01:00Z</timeValue></measurementTimeDefault>
    </siteMeasurements>"""


def _measurement_document(body: str) -> str:
    return _v3_document(
        "rt",
        ROAD_TRAFFIC_NAMESPACE,
        "MeasuredDataPublication",
        "<publicationTime>2026-09-20T12:03:00Z</publicationTime>" + body,
    )


def _event_document() -> str:
    return _v3_document(
        "sit",
        SITUATION_NAMESPACE,
        "SituationPublication",
        """<publicationTime>2026-09-20T12:04:00Z</publicationTime>
      <situationRecord xsi:type="sit:Accident" id="E1" version="1">
        <situationRecordCreationTime>2026-09-20T12:00:30Z</situationRecordCreationTime>
        <situationRecordVersionTime>2026-09-20T12:00:30Z</situationRecordVersionTime>
        <probabilityOfOccurrence>certain</probabilityOfOccurrence>
        <safetyRelatedMessage>true</safetyRelatedMessage>
        <validityStatus>definedByValidityTimeSpec</validityStatus>
        <overallStartTime>2026-09-20T12:00:00Z</overallStartTime>
        <bearing>90</bearing><latitude>52.0</latitude><longitude>5.0</longitude>
        <accidentType>collision</accidentType>
      </situationRecord>""",
    )


def _mapped_site(
    site_id: str,
    latitude: float,
    longitude: float,
    specific_location: str,
    side: str = "eastBound",
    direction: float = 90.0,
) -> dict:
    return {
        "measurement_site_id": site_id,
        "site_version": "7",
        "latitude": latitude,
        "longitude": longitude,
        "any_vehicle_flow": [{"index": 1, "period_seconds": 60.0}],
        "any_vehicle_speed": [{"index": 2, "period_seconds": 60.0}],
        "legacy_site_version": "1",
        "legacy_record_version_time_utc": "2026-09-19T10:00:00+00:00",
        "legacy_coordinate_separation_metres": 0.0,
        "measurement_side": side,
        "direction_degrees": direction,
        "specific_location": specific_location,
        "road_direction_key": (specific_location, side),
    }


def test_config_freezes_metadata_before_dynamic_products_and_no_fallback_keys() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert [feed["role"] for feed in config["metadata_feeds"]] == [
        "current_measurement_sites",
        "legacy_measurement_site_table",
    ]
    assert [feed["role"] for feed in config["dynamic_feeds"]] == [
        "current_measurements",
        "current_events",
    ]
    assert config["metadata_feeds"][0]["schema_contract"] == {
        "root_qname": f"{{{MESSAGE_CONTAINER_NAMESPACE}}}messageContainer",
        "root_model_base_version": "3",
        "direct_payload_qname": f"{{{MESSAGE_CONTAINER_NAMESPACE}}}payload",
        "payload_model_base_version": "3",
        "payload_xsi_type_qname": (
            f"{{{ROAD_TRAFFIC_NAMESPACE}}}MeasurementSiteTablePublication"
        ),
    }
    assert config["dynamic_feeds"][0]["schema_contract"][
        "payload_xsi_type_qname"
    ] == f"{{{ROAD_TRAFFIC_NAMESPACE}}}MeasuredDataPublication"
    assert config["dynamic_feeds"][1]["schema_contract"][
        "payload_xsi_type_qname"
    ] == f"{{{SITUATION_NAMESPACE}}}SituationPublication"
    assert "fixed_targets" not in config
    assert config["legacy_mapping"]["road_direction_key"] == [
        "specificLocation",
        "measurementSide",
    ]
    assert (
        config["legacy_mapping"][
            "must_traverse_and_freeze_all_current_candidates_before_any_dynamic_feed"
        ]
        is True
    )
    assert (
        config["legacy_mapping"][
            "early_stop_after_minimum_usable_candidates_is_forbidden"
        ]
        is True
    )
    assert config["legacy_mapping"]["measurement_site_name_is_forbidden"] is True
    assert config["legacy_mapping"]["provider_device_id_decoding_is_forbidden"] is True
    assert config["legacy_mapping"]["road_number_is_not_a_join_or_fallback_key"] is True
    assert config["site_linkage"]["upstream_downstream_order_is_not_defined"] is True
    assert (
        config["site_linkage"][
            "maximum_circular_event_direction_difference_degrees"
        ]
        == 45.0
    )
    assert (
        config["temporal_alignment"][
            "event_product_must_be_published_at_or_after_maximum_measurement_time"
        ]
        is True
    )
    assert "hash" not in json.dumps(config).lower()


@pytest.mark.parametrize(
    ("product", "fault"),
    [
        (product, fault)
        for product in ("sites", "measurements", "events")
        for fault in (
            "wrong_root",
            "wrong_root_version",
            "wrong_payload_version",
            "wrong_type",
        )
    ],
)
def test_each_current_product_rejects_wrong_schema_before_business_parsing(
    work_dir: Path, product: str, fault: str
) -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    cases = {
        "sites": (
            _current_document(""),
            config["metadata_feeds"][0]["schema_contract"],
            "MeasurementSiteTablePublication",
        ),
        "measurements": (
            _measurement_document(""),
            config["dynamic_feeds"][0]["schema_contract"],
            "MeasuredDataPublication",
        ),
        "events": (
            _v3_document(
                "sit", SITUATION_NAMESPACE, "SituationPublication", ""
            ),
            config["dynamic_feeds"][1]["schema_contract"],
            "SituationPublication",
        ),
    }
    document, schema_contract, expected_type = cases[product]
    if fault == "wrong_root":
        document = document.replace(
            "<mc:messageContainer",
            '<bad:messageContainer xmlns:bad="urn:wrong"',
            1,
        ).replace("</mc:messageContainer>", "</bad:messageContainer>", 1)
    elif fault == "wrong_root_version":
        document = document.replace('modelBaseVersion="3"', 'modelBaseVersion="2"', 1)
    elif fault == "wrong_payload_version":
        document = document.replace(
            '<mc:payload modelBaseVersion="3"',
            '<mc:payload modelBaseVersion="2"',
            1,
        )
    else:
        document = document.replace(expected_type, "WrongPublication", 1)
    path = work_dir / f"{product}_{fault}.xml.gz"
    _write_gzip(path, document)

    with pytest.raises(ValueError, match="wrong current-product"):
        if product == "sites":
            probe._parse_current_candidates(
                path, config["current_candidate_semantics"], schema_contract
            )
        elif product == "measurements":
            probe._parse_measurement_clock(path, schema_contract)
        else:
            probe._parse_events(path, schema_contract)


def test_current_product_requires_exactly_one_direct_payload(work_dir: Path) -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    document = _current_document("").replace(
        "</mc:messageContainer>",
        '<mc:payload modelBaseVersion="3" '
        'xsi:type="rt:MeasurementSiteTablePublication"></mc:payload>'
        "</mc:messageContainer>",
    )
    path = work_dir / "duplicate_payload.xml.gz"
    _write_gzip(path, document)
    with pytest.raises(ValueError, match="exactly one direct"):
        probe._parse_current_candidates(
            path,
            config["current_candidate_semantics"],
            config["metadata_feeds"][0]["schema_contract"],
        )


def test_full_mapping_uses_every_current_candidate_before_any_event_filter(
    work_dir: Path,
) -> None:
    current_path = work_dir / "current.xml.gz"
    legacy_path = work_dir / "legacy.xml.gz"
    _write_gzip(
        current_path,
        _current_document(
            _current_site("S1", 52.0, 5.0)
            + _current_site("S2", 52.001, 5.0)
            + _current_site("S3", 53.0, 6.0)
        ),
    )
    _write_gzip(
        legacy_path,
        _legacy_document(
            _legacy_site("S1", 52.0, 5.0, "8107")
            + _legacy_site("S2", 52.001, 5.0, "8107")
            + _legacy_site("S3", 53.0, 6.0, "9999", side="northBound")
        ),
    )
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    current = probe._parse_current_candidates(
        current_path,
        config["current_candidate_semantics"],
        config["metadata_feeds"][0]["schema_contract"],
    )
    candidates = current.pop("_candidates")
    legacy = probe._parse_legacy_site_table(legacy_path, set(candidates))
    mapping = probe._build_full_candidate_mapping(
        candidates,
        current["publication_time_utc"],
        legacy,
        config["legacy_mapping"],
    )
    assert mapping["mapping_counts"]["current_candidates"] == 3
    assert (
        config["legacy_mapping"][
            "minimum_usable_candidate_count_before_dynamic_products"
        ]
        == 2
    )
    assert mapping["mapping_counts"]["exactly_matched"] == 3
    assert mapping["mapping_counts"]["usable"] == 3
    assert set(mapping["_usable_candidates"]) == {"S1", "S2", "S3"}
    assert mapping["_usable_candidates"]["S1"]["road_direction_key"] == (
        "8107",
        "eastBound",
    )


def test_mapping_rejects_ambiguous_specific_location_not_station_name(
    work_dir: Path,
) -> None:
    current_path = work_dir / "current.xml.gz"
    legacy_path = work_dir / "legacy.xml.gz"
    _write_gzip(current_path, _current_document(_current_site("S1", 52.0, 5.0)))
    ambiguous = _legacy_site("S1", 52.0, 5.0, "8107").replace(
        "<specificLocation>8107</specificLocation>",
        "<specificLocation>8107</specificLocation><specificLocation>8108</specificLocation>",
    )
    _write_gzip(legacy_path, _legacy_document(ambiguous))
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    current = probe._parse_current_candidates(
        current_path,
        config["current_candidate_semantics"],
        config["metadata_feeds"][0]["schema_contract"],
    )
    candidates = current.pop("_candidates")
    mapping = probe._build_full_candidate_mapping(
        candidates,
        current["publication_time_utc"],
        probe._parse_legacy_site_table(legacy_path, set(candidates)),
        config["legacy_mapping"],
    )
    assert mapping["mapping_counts"]["unique_specific_location"] == 0
    assert mapping["mapping_counts"]["usable"] == 0


def test_pair_requires_exact_structured_key_and_uses_fixed_rank() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    event = {"latitude": 52.0, "longitude": 5.0, "bearing_degrees": 90.0}
    sites = [
        _mapped_site("A1", 52.0020, 5.0, "A"),
        _mapped_site("A2", 52.0025, 5.0, "A"),
        _mapped_site("B1", 52.0005, 5.0, "B"),
        _mapped_site("B2", 52.0010, 5.0, "B"),
        _mapped_site("B3", 52.0003, 5.0, "B", side="westBound", direction=270.0),
        _mapped_site("C1", 52.0001, 5.0, "C"),
    ]
    observed = probe._select_structured_site_pair(
        event, sites, config["site_linkage"]
    )
    assert observed["status"] == "STRUCTURED_SITE_PAIR_SELECTED_VALUES_NOT_YET_READ"
    assert [item["measurement_site_id"] for item in observed["selected_sites"]] == [
        "B1",
        "B2",
    ]
    assert observed["selected_sites"][0]["road_direction_key"] == {
        "specificLocation": "B",
        "measurementSide": "eastBound",
    }
    assert observed["upstream_downstream_order"] == "UNDEFINED"


def test_event_bearing_boundary_is_inclusive_at_45_degrees() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    event = {"latitude": 52.0, "longitude": 5.0, "bearing_degrees": 45.0}
    sites = [
        _mapped_site("S1", 52.0001, 5.0, "8107"),
        _mapped_site("S2", 52.0002, 5.0, "8107"),
    ]
    observed = probe._select_structured_site_pair(
        event, sites, config["site_linkage"]
    )
    assert observed["status"] == "STRUCTURED_SITE_PAIR_SELECTED_VALUES_NOT_YET_READ"
    assert all(
        item["direction_difference_degrees"] == 45.0
        for item in observed["selected_sites"]
    )


def test_event_direction_uses_circular_difference_across_zero_degrees() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    event = {"latitude": 52.0, "longitude": 5.0, "bearing_degrees": 359.0}
    sites = [
        _mapped_site(
            "S1", 52.0001, 5.0, "8107", side="northBound", direction=0.0
        ),
        _mapped_site(
            "S2", 52.0002, 5.0, "8107", side="northBound", direction=0.0
        ),
    ]
    observed = probe._select_structured_site_pair(
        event, sites, config["site_linkage"]
    )
    assert observed["status"] == "STRUCTURED_SITE_PAIR_SELECTED_VALUES_NOT_YET_READ"
    assert all(
        item["direction_difference_degrees"] == 1.0
        for item in observed["selected_sites"]
    )


def test_temporal_alignment_rejects_future_legacy_or_stale_current_config() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    clock = {
        "minimum_measurement_time_utc": "2026-09-20T12:01:00+00:00",
        "maximum_measurement_time_utc": "2026-09-20T12:01:00+00:00",
        "publication_time_utc": "2026-09-20T12:03:00+00:00",
    }
    aligned = probe._dynamic_clock_alignment(
        "2026-09-20T12:00:00+00:00",
        "2026-09-20T11:00:00+00:00",
        clock,
        config["temporal_alignment"],
    )
    assert aligned["aligned"] is True
    future_legacy = probe._dynamic_clock_alignment(
        "2026-09-20T12:00:00+00:00",
        "2026-09-20T12:00:01+00:00",
        clock,
        config["temporal_alignment"],
    )
    assert future_legacy["aligned"] is False
    stale_config = probe._dynamic_clock_alignment(
        "2026-09-20T11:50:00+00:00",
        "2026-09-20T11:00:00+00:00",
        clock,
        config["temporal_alignment"],
    )
    assert stale_config["aligned"] is False


def test_event_publication_before_measurement_window_end_is_rejected() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    observed = probe._event_publication_alignment(
        "2026-09-20T12:00:59+00:00",
        "2026-09-20T12:01:00+00:00",
        config["temporal_alignment"],
    )
    assert observed == {
        "aligned": False,
        "event_publication_lag_after_measurement_seconds": -1.0,
    }


def test_run_maps_before_dynamic_fetches_events_last_and_never_replaces_pair(
    work_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sources = work_dir / "sources"
    sources.mkdir()
    coordinates = {
        "S1": (52.0001, 5.0, "A"),
        "S2": (52.0002, 5.0, "A"),
        "S3": (52.0010, 5.0, "B"),
        "S4": (52.0011, 5.0, "B"),
    }
    _write_gzip(
        sources / "current.xml.gz",
        _current_document(
            "".join(
                _current_site(site_id, latitude, longitude)
                for site_id, (latitude, longitude, _) in coordinates.items()
            )
        ),
    )
    _write_gzip(
        sources / "legacy.xml.gz",
        _legacy_document(
            "".join(
                _legacy_site(site_id, latitude, longitude, location)
                for site_id, (latitude, longitude, location) in coordinates.items()
            )
        ),
    )
    _write_gzip(
        sources / "measurements.xml.gz",
        _measurement_document(
            _measurement_site("S1", 100.0, 50.0, flow_error=True)
            + _measurement_site("S2", 110.0, 51.0)
            + _measurement_site("S3", 120.0, 52.0)
            + _measurement_site("S4", 130.0, 53.0)
        ),
    )
    _write_gzip(sources / "events.xml.gz", _event_document())
    by_role = {
        "current_measurement_sites": sources / "current.xml.gz",
        "legacy_measurement_site_table": sources / "legacy.xml.gz",
        "current_measurements": sources / "measurements.xml.gz",
        "current_events": sources / "events.xml.gz",
    }
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    calls: list[str] = []
    mapping_fixed = False
    original_mapping = probe._build_full_candidate_mapping

    def observed_mapping(*args: object, **kwargs: object) -> dict:
        nonlocal mapping_fixed
        result = original_mapping(*args, **kwargs)
        mapping_fixed = True
        return result

    def fake_fetch(feed: dict, destination: Path, timeout_seconds: int) -> dict:
        assert timeout_seconds == config["download"]["curl_timeout_seconds"]
        role = feed["role"]
        if role in {"current_measurements", "current_events"}:
            assert mapping_fixed, "dynamic product fetched before full candidate mapping"
        if role == "current_events":
            assert calls[-1] == "current_measurements"
        calls.append(role)
        payload = by_role[role].read_bytes()
        destination.write_bytes(payload)
        return {
            "role": role,
            "url": feed["url"],
            "effective_url": feed["url"],
            "http_status": 200,
            "compressed_bytes": len(payload),
            "curl_reported_bytes": len(payload),
            "content_type": "application/gzip",
            "last_modified": None,
            "download_started_utc": "2026-09-20T12:00:00+00:00",
            "download_finished_utc": "2026-09-20T12:00:01+00:00",
        }

    monkeypatch.setattr(probe, "_build_full_candidate_mapping", observed_mapping)
    monkeypatch.setattr(probe, "_curl_fetch", fake_fetch)
    monkeypatch.setattr(probe.platform, "system", lambda: "Linux")

    class TestTemporaryDirectory:
        def __init__(self, prefix: str) -> None:
            assert prefix == "ndw_structured_probe_"
            self.path = work_dir / "temporary_raw_feeds"

        def __enter__(self) -> str:
            self.path.mkdir()
            return str(self.path)

        def __exit__(self, *args: object) -> None:
            shutil.rmtree(self.path)

    monkeypatch.setattr(
        probe,
        "tempfile",
        type("TestTempfile", (), {"TemporaryDirectory": TestTemporaryDirectory}),
    )
    output = work_dir / "result"
    result = probe.run_probe(
        config,
        output,
        "test-commit",
        config["execution_policy"]["required_server_acknowledgement"],
    )
    assert calls == [
        "current_measurement_sites",
        "legacy_measurement_site_table",
        "current_measurements",
        "current_events",
    ]
    assert result["status"] == "SELECTED_EVENT_SITE_PAIR_NO_VALID_CURRENT_VALUES"
    assert result["current_site_product"]["schema"]["payload_xsi_type_qname"] == (
        f"{{{ROAD_TRAFFIC_NAMESPACE}}}MeasurementSiteTablePublication"
    )
    assert result["measurement_clock"]["schema"]["payload_xsi_type_qname"] == (
        f"{{{ROAD_TRAFFIC_NAMESPACE}}}MeasuredDataPublication"
    )
    assert result["event_product"]["schema"]["payload_xsi_type_qname"] == (
        f"{{{SITUATION_NAMESPACE}}}SituationPublication"
    )
    assert [
        item["measurement_site_id"]
        for item in result["site_linkage"]["selected_sites"]
    ] == ["S1", "S2"]
    assert sorted(path.name for path in output.iterdir()) == [
        "run-summary.json",
        "run.log",
    ]
    assert not (work_dir / "temporary_raw_feeds").exists()
