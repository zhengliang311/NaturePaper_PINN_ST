#!/usr/bin/env python3
"""Probe official legacy NDW metadata for three fixed measurement-site IDs.

The compressed source exists only in a server-side temporary directory.  The
probe does not read traffic values and retains only a short log and summary.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import platform
import socket
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET


DEFAULT_CONFIG = Path(
    "configs/observations/ndw_legacy_direction_mapping_probe_v0.1.json"
)
XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
SOAP_ENVELOPE_NAMESPACE = "http://schemas.xmlsoap.org/soap/envelope/"


def _compact_json(value: Any) -> str:
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, value: Any) -> None:
    path.write_text(_compact_json(value) + "\n", encoding="utf-8")


def _log(handle: Any, event: str, **fields: Any) -> None:
    handle.write(_compact_json({"event": event, "time_utc": _now_utc(), **fields}) + "\n")
    handle.flush()


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _namespace(tag: str) -> str | None:
    return tag[1:].split("}", 1)[0] if tag.startswith("{") and "}" in tag else None


def _all_text(element: ET.Element, local_name: str) -> list[str]:
    return sorted(
        {
            value
            for child in element.iter()
            if _local_name(child.tag) == local_name
            if (value := (child.text or "").strip())
        }
    )


def _first_text(element: ET.Element, local_name: str) -> str | None:
    values = _all_text(element, local_name)
    return values[0] if values else None


def _float_or_none(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        parsed = float(value)
    except ValueError:
        return None
    return parsed if math.isfinite(parsed) else None


def _nested_scalar_values(element: ET.Element, container_name: str) -> list[str]:
    values: set[str] = set()
    for container in element.iter():
        if _local_name(container.tag) != container_name:
            continue
        for descendant in container.iter():
            value = (descendant.text or "").strip()
            if value and (descendant is container or len(descendant) == 0):
                values.add(value)
    return sorted(values)


def _coordinate_pairs_by_container(
    record: ET.Element, container_names: set[str]
) -> dict[str, list[dict[str, float]]]:
    pairs: dict[str, set[tuple[float, float]]] = {
        name: set() for name in container_names
    }
    for element in record.iter():
        name = _local_name(element.tag)
        if name not in pairs:
            continue
        latitude = _float_or_none(_first_text(element, "latitude"))
        longitude = _float_or_none(_first_text(element, "longitude"))
        if latitude is not None and longitude is not None:
            pairs[name].add((latitude, longitude))
    return {
        name: [
            {"latitude": latitude, "longitude": longitude}
            for latitude, longitude in sorted(observed)
        ]
        for name, observed in sorted(pairs.items())
    }


def _parse_record(record: ET.Element) -> dict[str, Any]:
    return {
        "measurement_site_id": record.attrib.get("id"),
        "legacy_site_version": record.attrib.get("version"),
        "record_version_time_utc": _first_text(
            record, "measurementSiteRecordVersionTime"
        ),
        "measurement_sides": _all_text(record, "measurementSide"),
        "coordinates_by_container": _coordinate_pairs_by_container(
            record, {"locationForDisplay", "pointCoordinates", "openlrCoordinate"}
        ),
        "road_numbers": _nested_scalar_values(record, "roadNumber"),
        "road_names": _nested_scalar_values(record, "roadName"),
        "specific_locations": _all_text(record, "specificLocation"),
        "alert_c_directions": _all_text(record, "alertCDirectionCoded"),
        "openlr_bearings": _nested_scalar_values(record, "openlrBearing"),
        "carriageways": _nested_scalar_values(record, "carriageway"),
    }


def _parse_site_table(path: Path, target_ids: set[str]) -> dict[str, Any]:
    publication_time = None
    root_namespace = None
    model_base_version = None
    payload_type = None
    envelope_seen = False
    d2_model_seen = False
    record_count = 0
    matched: dict[str, list[dict[str, Any]]] = {target: [] for target in target_ids}
    with gzip.open(path, "rb") as handle:
        for event, element in ET.iterparse(handle, events=("start", "end")):
            name = _local_name(element.tag)
            if event == "start" and not envelope_seen:
                envelope_seen = True
                if name != "Envelope" or _namespace(element.tag) != SOAP_ENVELOPE_NAMESPACE:
                    raise ValueError("wrong source product: expected the NDW SOAP envelope")
            elif event == "start" and name == "d2LogicalModel":
                if d2_model_seen:
                    raise ValueError("wrong source product: multiple d2LogicalModel elements")
                d2_model_seen = True
                root_namespace = _namespace(element.tag)
                model_base_version = element.attrib.get("modelBaseVersion")
            elif event == "start" and name == "payloadPublication" and payload_type is None:
                payload_type = element.attrib.get(XSI_TYPE)
            elif event == "end" and name == "publicationTime" and publication_time is None:
                publication_time = (element.text or "").strip() or None
            elif event == "end" and name == "measurementSiteRecord":
                record_count += 1
                record_id = element.attrib.get("id")
                if record_id in matched:
                    matched[record_id].append(_parse_record(element))
                element.clear()
    if root_namespace is None or not root_namespace.startswith("http://datex2.eu/schema/2/"):
        raise ValueError("wrong source product: expected a DATEX II v2 namespace")
    if model_base_version is None or not model_base_version.startswith("2"):
        raise ValueError("wrong source product: expected modelBaseVersion 2")
    if payload_type is None or payload_type.split(":")[-1] != "MeasurementSiteTablePublication":
        raise ValueError("wrong source product: expected MeasurementSiteTablePublication")
    if record_count == 0:
        raise ValueError("legacy source contains no measurement-site records")
    return {
        "soap_envelope_namespace": SOAP_ENVELOPE_NAMESPACE,
        "datex_namespace": root_namespace,
        "model_base_version": model_base_version,
        "payload_type": payload_type,
        "publication_time_utc": publication_time,
        "measurement_site_record_count": record_count,
        "matched_records": matched,
    }


def _haversine_metres(
    latitude_a: float,
    longitude_a: float,
    latitude_b: float,
    longitude_b: float,
) -> float:
    radius = 6_371_000.0
    phi_a = math.radians(latitude_a)
    phi_b = math.radians(latitude_b)
    delta_phi = math.radians(latitude_b - latitude_a)
    delta_lambda = math.radians(longitude_b - longitude_a)
    haversine = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi_a) * math.cos(phi_b) * math.sin(delta_lambda / 2.0) ** 2
    )
    return 2.0 * radius * math.asin(math.sqrt(haversine))


def _evaluate_mapping(config: dict[str, Any], parsed: dict[str, Any]) -> dict[str, Any]:
    semantics = config["mapping_semantics"]
    accepted = semantics["accepted_cardinal_measurement_sides"]
    structured_road_fields = semantics["structured_road_reference_fields"]
    coordinate_container = semantics["required_legacy_coordinate_container"]
    maximum_separation = float(semantics["maximum_coordinate_separation_metres"])
    target_results: list[dict[str, Any]] = []

    for target in config["fixed_targets"]:
        target_id = target["measurement_site_id"]
        records = parsed["matched_records"][target_id]
        result: dict[str, Any] = {
            "measurement_site_id": target_id,
            "current_site_version": target["current_site_version"],
            "exact_match_count": len(records),
            "record": records[0] if len(records) == 1 else None,
            "resolved_direction_degrees": None,
            "minimum_coordinate_separation_metres": None,
            "coordinate_consistent": False,
            "has_structured_road_reference": False,
            "usable_mapping": False,
        }
        if len(records) == 1:
            record = records[0]
            directions = sorted(
                {accepted[value] for value in record["measurement_sides"] if value in accepted}
            )
            unresolved = [
                value for value in record["measurement_sides"] if value not in accepted
            ]
            if len(directions) == 1 and not unresolved:
                result["resolved_direction_degrees"] = directions[0]
            separations = [
                _haversine_metres(
                    float(target["current_latitude"]),
                    float(target["current_longitude"]),
                    float(pair["latitude"]),
                    float(pair["longitude"]),
                )
                for pair in record["coordinates_by_container"].get(
                    coordinate_container, []
                )
            ]
            if separations:
                result["minimum_coordinate_separation_metres"] = min(separations)
                result["coordinate_consistent"] = min(separations) <= maximum_separation
            result["has_structured_road_reference"] = any(
                record[
                    {
                        "roadNumber": "road_numbers",
                        "specificLocation": "specific_locations",
                    }[field]
                ]
                for field in structured_road_fields
            )
            result["usable_mapping"] = bool(
                result["resolved_direction_degrees"] is not None
                and result["coordinate_consistent"]
                and result["has_structured_road_reference"]
            )
        target_results.append(result)

    exact_matches = sum(item["exact_match_count"] == 1 for item in target_results)
    ambiguous_matches = sum(item["exact_match_count"] > 1 for item in target_results)
    direction_resolved = sum(
        item["resolved_direction_degrees"] is not None for item in target_results
    )
    coordinate_consistent = sum(item["coordinate_consistent"] for item in target_results)
    road_referenced = sum(
        item["has_structured_road_reference"] for item in target_results
    )
    usable = sum(item["usable_mapping"] for item in target_results)
    required = int(semantics["minimum_usable_target_count"])
    if usable >= required:
        status = config["decision_rule"]["usable_status"]
    elif sum(item["exact_match_count"] for item in target_results) == 0:
        status = "NO_EXACT_TARGET_ID_MATCH"
    elif ambiguous_matches:
        status = "AMBIGUOUS_EXACT_TARGET_ID_MATCH"
    elif exact_matches < required:
        status = "INSUFFICIENT_EXACT_TARGET_ID_MATCHES"
    elif direction_resolved < required:
        status = "EXACT_ID_WITHOUT_USABLE_STRUCTURED_DIRECTION"
    elif road_referenced < required:
        status = "EXACT_ID_WITHOUT_STRUCTURED_ROAD_REFERENCE"
    else:
        status = "EXACT_ID_LOCATION_INCONSISTENT"
    return {
        "status": status,
        "source_product": {
            "soap_envelope_namespace": parsed["soap_envelope_namespace"],
            "datex_namespace": parsed["datex_namespace"],
            "model_base_version": parsed["model_base_version"],
            "payload_type": parsed["payload_type"],
            "publication_time_utc": parsed["publication_time_utc"],
            "measurement_site_record_count": parsed["measurement_site_record_count"],
        },
        "target_counts": {
            "fixed": len(target_results),
            "exactly_matched": exact_matches,
            "ambiguous": ambiguous_matches,
            "direction_resolved": direction_resolved,
            "coordinate_consistent": coordinate_consistent,
            "structured_road_referenced": road_referenced,
            "usable": usable,
        },
        "targets": target_results,
    }


def _require_server_execution(config: dict[str, Any], acknowledgement: str) -> None:
    policy = config["execution_policy"]
    if platform.system() != policy["required_operating_system"]:
        raise RuntimeError("official-feed acquisition is restricted to the declared server OS")
    if acknowledgement != policy["required_server_acknowledgement"]:
        raise RuntimeError("the explicit server-execution acknowledgement is absent")


def _header_value(header_text: str, name: str) -> str | None:
    target = name.casefold()
    observed = None
    for line in header_text.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            if key.strip().casefold() == target:
                observed = value.strip()
    return observed


def _curl_fetch(feed: dict[str, Any], destination: Path, timeout_seconds: int) -> dict[str, Any]:
    header_path = destination.with_suffix(destination.suffix + ".headers")
    started = _now_utc()
    completed = subprocess.run(
        [
            "curl",
            "--fail",
            "--location",
            "--silent",
            "--show-error",
            "--max-time",
            str(timeout_seconds),
            "--dump-header",
            str(header_path),
            "--output",
            str(destination),
            "--write-out",
            "%{http_code}\t%{size_download}\t%{content_type}\t%{url_effective}",
            feed["url"],
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    finished = _now_utc()
    if completed.returncode != 0:
        raise OSError(completed.stderr.strip() or f"curl exit {completed.returncode}")
    fields = completed.stdout.strip().split("\t")
    if len(fields) != 4 or fields[0] != "200":
        raise OSError("legacy measurement-site download did not return HTTP 200")
    size = destination.stat().st_size
    if size > int(feed["maximum_compressed_bytes"]):
        raise ValueError("legacy measurement-site source exceeds the fixed byte limit")
    with gzip.open(destination, "rb") as handle:
        handle.read(1)
    headers = header_path.read_text(encoding="iso-8859-1")
    return {
        "role": feed["role"],
        "url": feed["url"],
        "effective_url": fields[3],
        "http_status": int(fields[0]),
        "compressed_bytes": size,
        "curl_reported_bytes": int(float(fields[1])),
        "content_type": fields[2] or None,
        "last_modified": _header_value(headers, "last-modified"),
        "download_started_utc": started,
        "download_finished_utc": finished,
    }


def run_probe(
    config: dict[str, Any],
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
) -> dict[str, Any]:
    _require_server_execution(config, server_execution_ack)
    output_dir.mkdir(parents=True, exist_ok=False)
    with (output_dir / "run.log").open("x", encoding="utf-8", newline="\n") as log:
        _log(log, "RUN_STARTED", probe_id=config["probe_id"])
        try:
            with tempfile.TemporaryDirectory(prefix="ndw_legacy_direction_probe_") as temporary:
                source = Path(temporary) / config["feed"]["temporary_filename"]
                receipt = _curl_fetch(
                    config["feed"], source, int(config["download"]["curl_timeout_seconds"])
                )
                _log(
                    log,
                    "FEED_FETCHED",
                    role=receipt["role"],
                    compressed_bytes=receipt["compressed_bytes"],
                    http_status=receipt["http_status"],
                )
                target_ids = {
                    target["measurement_site_id"] for target in config["fixed_targets"]
                }
                evaluated = _evaluate_mapping(
                    config, _parse_site_table(source, target_ids)
                )
            result = {
                "schema_version": config["schema_version"],
                "probe_id": config["probe_id"],
                "source_commit": source_commit,
                "observed_at_utc": _now_utc(),
                "host_environment": {
                    "hostname": socket.gethostname(),
                    "operating_system": platform.system(),
                    "python_version": platform.python_version(),
                },
                "feed_receipt": receipt,
                **evaluated,
                "claim_boundary": config["claim_boundary"],
            }
        except Exception as exc:
            result = {
                "schema_version": config.get("schema_version"),
                "probe_id": config.get("probe_id"),
                "source_commit": source_commit,
                "observed_at_utc": _now_utc(),
                "status": "TECHNICAL_FAILURE",
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
        _write_json(output_dir / "run-summary.json", result)
        _log(log, "FINAL", status=result["status"])
    return result


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Probe official legacy NDW direction metadata for three fixed sites."
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    try:
        result = run_probe(
            config,
            args.output_dir,
            args.source_commit,
            args.server_execution_ack,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        print(_compact_json({"status": "TECHNICAL_FAILURE", "error": str(exc)}))
        return 2
    print(_compact_json({"status": result["status"], "output_dir": str(args.output_dir)}))
    return 2 if result["status"] == "TECHNICAL_FAILURE" else 0


if __name__ == "__main__":
    raise SystemExit(main())
