from __future__ import annotations

import gzip
import importlib.util
import json
import shutil
import uuid
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "data" / "probe_ndw_legacy_direction_mapping_v01.py"
CONFIG = (
    ROOT / "configs" / "observations" / "ndw_legacy_direction_mapping_probe_v0.1.json"
)
SPEC = importlib.util.spec_from_file_location("ndw_legacy_direction_probe", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


@pytest.fixture
def work_dir() -> Path:
    root = ROOT / ".ndw_legacy_direction_test_work"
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


def _site(site_id: str, side: str = "northBound", latitude: float = 51.0) -> str:
    return f"""<measurementSiteRecord id="{site_id}" version="7">
      <measurementSiteRecordVersionTime>2026-09-01T00:00:00Z</measurementSiteRecordVersionTime>
      <measurementSiteName><value>opaque free text richting Zuid</value></measurementSiteName>
      <measurementSpecificCharacteristics><measurementSide>{side}</measurementSide></measurementSpecificCharacteristics>
      <measurementSiteLocation><locationForDisplay>
        <latitude>{latitude}</latitude><longitude>4.0</longitude>
      </locationForDisplay><roadNumber><values><value>A12</value></values></roadNumber>
      <specificLocation>12345</specificLocation></measurementSiteLocation>
    </measurementSiteRecord>"""


def _document(body: str) -> str:
    return f"""<SOAP:Envelope xmlns:SOAP="http://schemas.xmlsoap.org/soap/envelope/">
      <SOAP:Body><d2LogicalModel xmlns="http://datex2.eu/schema/2/2_0"
      xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" modelBaseVersion="2">
      <payloadPublication xsi:type="MeasurementSiteTablePublication">
      <publicationTime>2026-09-20T00:00:00Z</publicationTime>{body}
      </payloadPublication></d2LogicalModel></SOAP:Body></SOAP:Envelope>"""


def _config_for_targets(*site_ids: str) -> dict:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    config["fixed_targets"] = [
        {
            "measurement_site_id": site_id,
            "current_site_version": "7",
            "current_latitude": 51.0 + index * 0.001,
            "current_longitude": 4.0,
            "current_distance_to_selected_event_metres": 100.0 + index,
        }
        for index, site_id in enumerate(site_ids)
    ]
    return config


def test_config_fixes_one_official_metadata_source_and_forbids_traffic_values() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert config["feed"]["url"] == "https://opendata.ndw.nu/measurement_current.xml.gz"
    assert len(config["fixed_targets"]) == 3
    semantics = config["mapping_semantics"]
    assert semantics["join_key"] == "exact_measurement_site_id_only"
    assert semantics["measurement_site_name_is_not_a_location_or_direction_source"] is True
    assert semantics["traffic_values_forbidden"] is True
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


def test_parser_uses_exact_id_and_structured_side_not_free_text(work_dir: Path) -> None:
    source = work_dir / "measurement.xml.gz"
    _write_gzip(
        source,
        _document(_site("target", side="eastBound") + _site("other", side="westBound")),
    )
    parsed = probe._parse_site_table(source, {"target"})
    assert parsed["measurement_site_record_count"] == 2
    assert len(parsed["matched_records"]["target"]) == 1
    record = parsed["matched_records"]["target"][0]
    assert record["measurement_sides"] == ["eastBound"]
    assert record["road_numbers"] == ["A12"]
    assert record["coordinates_by_container"]["locationForDisplay"] == [
        {"latitude": 51.0, "longitude": 4.0}
    ]
    assert "measurement_site_name" not in record


def test_display_coordinate_is_never_mixed_with_openlr_coordinate(work_dir: Path) -> None:
    source = work_dir / "measurement.xml.gz"
    _write_gzip(
        source,
        _document("""<measurementSiteRecord id="S1" version="7">
        <measurementSpecificCharacteristics><measurementSide>northBound</measurementSide></measurementSpecificCharacteristics>
        <measurementSiteLocation>
          <locationForDisplay><latitude>51.0</latitude></locationForDisplay>
          <openlrCoordinate><latitude>52.0</latitude><longitude>5.0</longitude></openlrCoordinate>
          <roadNumber>A12</roadNumber>
        </measurementSiteLocation></measurementSiteRecord>"""),
    )
    config = _config_for_targets("S1")
    config["mapping_semantics"]["minimum_usable_target_count"] = 1
    evaluated = probe._evaluate_mapping(
        config, probe._parse_site_table(source, {"S1"})
    )
    target = evaluated["targets"][0]
    assert target["minimum_coordinate_separation_metres"] is None
    assert target["coordinate_consistent"] is False
    assert target["usable_mapping"] is False


def test_v3_or_redirected_wrong_product_is_rejected(work_dir: Path) -> None:
    source = work_dir / "wrong.xml.gz"
    _write_gzip(
        source,
        """<SOAP:Envelope xmlns:SOAP="http://schemas.xmlsoap.org/soap/envelope/">
        <SOAP:Body><d2LogicalModel xmlns="http://datex2.eu/schema/3/common"
        xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" modelBaseVersion="3">
        <payloadPublication xsi:type="MeasurementSiteTablePublication">
        <measurementSite id="S1" version="1"/></payloadPublication></d2LogicalModel>
        </SOAP:Body></SOAP:Envelope>""",
    )
    with pytest.raises(ValueError, match="DATEX II v2 namespace"):
        probe._parse_site_table(source, {"S1"})


def test_mapping_requires_two_exact_direction_road_and_location_matches(work_dir: Path) -> None:
    source = work_dir / "measurement.xml.gz"
    _write_gzip(
        source,
        _document(
            _site("S1", latitude=51.0)
            + _site("S2", side="eastBound", latitude=51.001)
        ),
    )
    config = _config_for_targets("S1", "S2", "S3")
    evaluated = probe._evaluate_mapping(
        config, probe._parse_site_table(source, {"S1", "S2", "S3"})
    )
    assert evaluated["status"] == "EXACT_ID_STRUCTURED_ROAD_DIRECTION_MAPPING_AVAILABLE"
    assert evaluated["target_counts"]["usable"] == 2


def test_noncardinal_or_duplicate_target_is_not_usable(work_dir: Path) -> None:
    source = work_dir / "measurement.xml.gz"
    _write_gzip(
        source,
        _document(
            _site("S1", side="clockwise", latitude=51.0)
            + _site("S2", latitude=51.001)
            + _site("S2", latitude=51.001)
        ),
    )
    config = _config_for_targets("S1", "S2")
    evaluated = probe._evaluate_mapping(
        config, probe._parse_site_table(source, {"S1", "S2"})
    )
    assert evaluated["status"] == "AMBIGUOUS_EXACT_TARGET_ID_MATCH"
    assert evaluated["target_counts"]["usable"] == 0


def test_run_retains_only_log_and_summary(work_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = work_dir / "source.xml.gz"
    _write_gzip(
        source,
        _document(_site("S1", latitude=51.0) + _site("S2", latitude=51.001)),
    )
    config = _config_for_targets("S1", "S2")

    def fake_fetch(feed: dict, destination: Path, timeout_seconds: int) -> dict:
        assert timeout_seconds == config["download"]["curl_timeout_seconds"]
        destination.write_bytes(source.read_bytes())
        return {
            "role": feed["role"],
            "url": feed["url"],
            "effective_url": feed["url"],
            "http_status": 200,
            "compressed_bytes": destination.stat().st_size,
            "curl_reported_bytes": destination.stat().st_size,
            "content_type": "application/gzip",
            "last_modified": None,
            "download_started_utc": "2026-09-20T00:00:00+00:00",
            "download_finished_utc": "2026-09-20T00:00:01+00:00",
        }

    monkeypatch.setattr(probe, "_curl_fetch", fake_fetch)
    monkeypatch.setattr(probe.platform, "system", lambda: "Linux")

    class TestTemporaryDirectory:
        def __init__(self, prefix: str) -> None:
            assert prefix == "ndw_legacy_direction_probe_"
            self.path = work_dir / "temporary_raw_feed"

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
    assert result["status"] == "EXACT_ID_STRUCTURED_ROAD_DIRECTION_MAPPING_AVAILABLE", result
    assert sorted(path.name for path in output.iterdir()) == ["run-summary.json", "run.log"]
