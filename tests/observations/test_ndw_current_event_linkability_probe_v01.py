from __future__ import annotations

import gzip
import importlib.util
import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "data" / "probe_ndw_current_event_linkability_v01.py"
CONFIG = (
    ROOT / "configs" / "observations" / "ndw_current_event_linkability_probe_v0.1.json"
)
SPEC = importlib.util.spec_from_file_location("ndw_current_event_probe", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


def _write_gzip(path: Path, text: str) -> None:
    with gzip.open(path, "wb") as handle:
        handle.write(text.encode("utf-8"))


@pytest.fixture
def work_dir() -> Path:
    """Use mode-0777 test directories; Windows sandbox rejects pytest's mode 0700."""
    root = ROOT / ".ndw_test_work"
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


def _event(record_id: str, creation: str, start: str | None = None) -> dict:
    return {
        "situation_record_id": record_id,
        "record_version": "1",
        "record_type": "Accident",
        "record_subtype": "collision",
        "record_creation_time_utc": creation,
        "record_version_time_utc": creation,
        "overall_start_time_utc": start or creation,
        "overall_end_time_utc": None,
        "probability_of_occurrence": "certain",
        "safety_related_message": "true",
        "validity_status": "definedByValidityTimeSpec",
        "latitudes": ["52.0"],
        "longitudes": ["5.0"],
        "bearing_degrees": 0.0,
        "alert_c_direction": "positive",
        "road_name": None,
        "road_number": None,
    }


def test_config_fixes_three_feeds_and_contains_no_new_hashing() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert [item["role"] for item in config["feeds"]] == [
        "measurement_sites",
        "current_measurements",
        "current_events",
    ]
    assert config["site_linkage"]["maximum_event_site_distance_metres"] == 3000.0
    assert config["decision_rule"]["scientific_negative_is_a_valid_probe_result"] is True
    assert "hash" not in json.dumps(config).lower()


def test_server_guard_precedes_acquisition(monkeypatch: pytest.MonkeyPatch) -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    monkeypatch.setattr(probe.platform, "system", lambda: "Windows")
    with pytest.raises(RuntimeError, match="declared server OS"):
        probe._require_server_execution(
            config, config["execution_policy"]["required_server_acknowledgement"]
        )
    monkeypatch.setattr(probe.platform, "system", lambda: "Linux")
    with pytest.raises(RuntimeError, match="acknowledgement"):
        probe._require_server_execution(config, "WRONG")


def test_event_selection_uses_latest_pre_anchor_event_and_never_site_values() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    anchor = datetime(2026, 9, 19, 15, 47, tzinfo=timezone.utc)
    records = [
        _event("older", "2026-09-19T15:40:00Z"),
        _event("selected", "2026-09-19T15:46:00Z"),
        _event("future", "2026-09-19T15:48:00Z"),
    ]
    selected, count = probe._select_event(records, anchor, config["event_selection"])
    assert count == 2
    assert selected["situation_record_id"] == "selected"
    assert set(probe._select_event.__code__.co_varnames).isdisjoint(
        {"speed", "flow", "traffic_value"}
    )


def test_site_parser_uses_only_any_vehicle_indices_and_strict_cardinal_name(
    work_dir: Path,
) -> None:
    path = work_dir / "sites.xml.gz"
    _write_gzip(
        path,
        """<root>
        <publicationTime>2026-09-19T15:46:00Z</publicationTime>
        <measurementSite id="S1" version="3">
          <measurementSiteRecordVersionTime>2026-09-01T00:00:00Z</measurementSiteRecordVersionTime>
          <measurementSiteName><value>Ring richting Noord</value></measurementSiteName>
          <measurementSiteNumberOfLanes>1</measurementSiteNumberOfLanes>
          <measurementSpecificCharacteristics index="1"><period>60</period><specificMeasurementValueType>trafficFlow</specificMeasurementValueType><vehicleType>car</vehicleType></measurementSpecificCharacteristics>
          <measurementSpecificCharacteristics index="2"><period>60</period><specificMeasurementValueType>trafficFlow</specificMeasurementValueType><vehicleType>anyVehicle</vehicleType></measurementSpecificCharacteristics>
          <measurementSpecificCharacteristics index="3"><period>60</period><specificMeasurementValueType>trafficSpeed</specificMeasurementValueType><vehicleType>anyVehicle</vehicleType></measurementSpecificCharacteristics>
          <measurementSpecificCharacteristics index="4"><period>300</period><specificMeasurementValueType>trafficFlow</specificMeasurementValueType><vehicleType>anyVehicle</vehicleType></measurementSpecificCharacteristics>
          <measurementSiteLocation><latitude>52.0</latitude><longitude>5.0</longitude></measurementSiteLocation>
        </measurementSite></root>""",
    )
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    observed = probe._parse_sites(
        path, config["site_linkage"], config["measurement_semantics"]
    )
    assert observed["measurement_site_count"] == 1
    site = observed["sites"][0]
    assert [item["index"] for item in site["any_vehicle_flow"]] == [2]
    assert [item["index"] for item in site["any_vehicle_speed"]] == [3]
    assert site["direction_degrees"] == 0.0


def test_measurement_parser_rejects_data_error_and_speed_without_inputs(
    work_dir: Path,
) -> None:
    path = work_dir / "measurements.xml.gz"
    _write_gzip(
        path,
        """<root><siteMeasurements>
          <measurementSiteReference id="S1" version="3"/>
          <physicalQuantity index="2"><dataError>true</dataError><vehicleFlowRate>120</vehicleFlowRate></physicalQuantity>
          <physicalQuantity index="3"><averageVehicleSpeed numberOfInputValuesUsed="0"><speed>55</speed></averageVehicleSpeed></physicalQuantity>
          <measurementTimeDefault><timeValue>2026-09-19T15:47:00Z</timeValue></measurementTimeDefault>
        </siteMeasurements></root>""",
    )
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    site = {
        "measurement_site_id": "S1",
        "site_version": "3",
        "any_vehicle_flow": [{"index": 2, "period_seconds": 60.0}],
        "any_vehicle_speed": [{"index": 3, "period_seconds": 60.0}],
    }
    observed = probe._parse_selected_measurements(
        path,
        [site],
        config["measurement_semantics"],
        config["temporal_alignment"]["maximum_selected_site_clock_spread_seconds"],
    )
    item = observed["selected_site_observations"][0]
    assert item["has_valid_any_vehicle_flow"] is False
    assert item["has_valid_any_vehicle_speed"] is False
    assert observed["all_selected_sites_have_valid_current_values"] is False


def test_unreported_optional_speed_input_count_is_recorded_not_invalid(
    work_dir: Path,
) -> None:
    path = work_dir / "measurements_missing_count.xml.gz"
    _write_gzip(
        path,
        """<root><siteMeasurements>
          <measurementSiteReference id="S1" version="3"/>
          <physicalQuantity index="2"><vehicleFlowRate>120</vehicleFlowRate></physicalQuantity>
          <physicalQuantity index="3"><averageVehicleSpeed><speed>55</speed></averageVehicleSpeed></physicalQuantity>
          <measurementTimeDefault><timeValue>2026-09-19T15:47:00Z</timeValue></measurementTimeDefault>
        </siteMeasurements></root>""",
    )
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    site = {
        "measurement_site_id": "S1",
        "site_version": "3",
        "any_vehicle_flow": [{"index": 2, "period_seconds": 60.0}],
        "any_vehicle_speed": [{"index": 3, "period_seconds": 60.0}],
    }
    observed = probe._parse_selected_measurements(
        path,
        [site],
        config["measurement_semantics"],
        config["temporal_alignment"]["maximum_selected_site_clock_spread_seconds"],
    )
    assert observed["all_selected_sites_have_valid_current_values"] is True
    assert observed["unreported_speed_input_count_value_count"] == 1


def test_event_compatible_sites_must_also_be_pairwise_direction_compatible() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    event = {"latitude": 52.0, "longitude": 5.0, "bearing_degrees": 45.0}
    sites = [
        {
            "measurement_site_id": site_id,
            "site_version": "1",
            "name": site_id,
            "latitude": latitude,
            "longitude": 5.0,
            "direction_degrees": direction,
            "direction_name_phrase": "test",
            "any_vehicle_flow": [{"index": 1, "period_seconds": 60.0}],
            "any_vehicle_speed": [{"index": 2, "period_seconds": 60.0}],
        }
        for site_id, latitude, direction in (
            ("north", 52.001, 0.0),
            ("east", 52.002, 90.0),
        )
    ]
    observed = probe._site_linkage(event, sites, config["site_linkage"])
    assert observed["status"] == "SELECTED_EVENT_NO_DIRECTION_SUPPORTED_SITE_PAIR"
    assert observed["selected_sites"] == []


def test_single_snapshot_negative_run_keeps_only_log_and_summary(
    work_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sources = work_dir / "sources"
    sources.mkdir()
    _write_gzip(
        sources / "current_events.xml.gz",
        """<root xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
        <publicationTime>2026-09-19T15:49:00Z</publicationTime>
        <situationRecord xsi:type="sit:Accident" id="E1" version="1">
          <situationRecordCreationTime>2026-09-19T15:46:00Z</situationRecordCreationTime>
          <situationRecordVersionTime>2026-09-19T15:46:00Z</situationRecordVersionTime>
          <probabilityOfOccurrence>certain</probabilityOfOccurrence><safetyRelatedMessage>true</safetyRelatedMessage>
          <validityStatus>definedByValidityTimeSpec</validityStatus><overallStartTime>2026-09-19T15:46:00Z</overallStartTime>
          <bearing>0</bearing><latitude>52.0</latitude><longitude>5.0</longitude><accidentType>other</accidentType>
        </situationRecord></root>""",
    )
    _write_gzip(
        sources / "measurement_sites.xml.gz",
        """<root><publicationTime>2026-09-19T15:46:00Z</publicationTime>
        <measurementSite id="S1" version="1"><measurementSiteName><value>far richting Noord</value></measurementSiteName>
          <measurementSiteNumberOfLanes>1</measurementSiteNumberOfLanes>
          <measurementSpecificCharacteristics index="1"><period>60</period><specificMeasurementValueType>trafficFlow</specificMeasurementValueType><vehicleType>anyVehicle</vehicleType></measurementSpecificCharacteristics>
          <measurementSpecificCharacteristics index="2"><period>60</period><specificMeasurementValueType>trafficSpeed</specificMeasurementValueType><vehicleType>anyVehicle</vehicleType></measurementSpecificCharacteristics>
          <latitude>53.0</latitude><longitude>5.0</longitude></measurementSite></root>""",
    )
    _write_gzip(
        sources / "current_measurements.xml.gz",
        """<root><publicationTime>2026-09-19T15:50:00Z</publicationTime><siteMeasurements>
        <measurementSiteReference id="S1" version="1"/>
        <measurementTimeDefault><timeValue>2026-09-19T15:47:00Z</timeValue></measurementTimeDefault>
        </siteMeasurements></root>""",
    )
    config = json.loads(CONFIG.read_text(encoding="utf-8"))

    def fake_fetch(feed: dict, destination: Path, timeout_seconds: int) -> dict:
        assert timeout_seconds == config["download"]["curl_timeout_seconds"]
        payload = (sources / feed["temporary_filename"]).read_bytes()
        destination.write_bytes(payload)
        return {
            "role": feed["role"],
            "url": feed["url"],
            "effective_url": feed["url"],
            "http_status": 200,
            "compressed_bytes": len(payload),
            "curl_reported_bytes": len(payload),
            "content_type": "application/gzip",
            "last_modified": None,
            "download_started_utc": "2026-09-19T15:50:00+00:00",
            "download_finished_utc": "2026-09-19T15:50:01+00:00",
        }

    monkeypatch.setattr(probe, "_curl_fetch", fake_fetch)
    monkeypatch.setattr(probe.platform, "system", lambda: "Linux")

    class TestTemporaryDirectory:
        def __init__(self, prefix: str) -> None:
            assert prefix == "ndw_current_probe_"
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
    assert result["status"] == "SELECTED_EVENT_NO_SITE_PAIR_WITHIN_RADIUS", result
    assert sorted(path.name for path in output.iterdir()) == ["run-summary.json", "run.log"]
    assert result["current_measurements"] is None
