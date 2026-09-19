#!/usr/bin/env python3
"""Probe a current NDW event against a pre-mapped structured road-direction pair.

The current v3 measurement-site candidate universe is mapped to the official
legacy site table before either dynamic product is acquired.  Event selection,
site-pair selection, and value reading are separate stages so traffic outcomes
cannot influence the selected event or pair.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import platform
import socket
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = (
    ROOT
    / "configs"
    / "observations"
    / "ndw_current_structured_linkability_probe_v0.2.json"
)
XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
SOAP_ENVELOPE_NAMESPACE = "http://schemas.xmlsoap.org/soap/envelope/"


def _compact_json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
        sort_keys=True,
    )


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, value: Any) -> None:
    path.write_text(_compact_json(value) + "\n", encoding="utf-8", newline="\n")


def _log(handle: Any, event: str, **fields: Any) -> None:
    handle.write(_compact_json({"event": event, "time_utc": _now_utc(), **fields}) + "\n")
    handle.flush()


def _require_server_execution(config: dict[str, Any], acknowledgement: str) -> None:
    policy = config["execution_policy"]
    if platform.system() != policy["required_operating_system"]:
        raise RuntimeError("official-feed acquisition is restricted to the declared server OS")
    if acknowledgement != policy["required_server_acknowledgement"]:
        raise RuntimeError("the explicit server-execution acknowledgement is absent")


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _namespace(tag: str) -> str | None:
    return tag[1:].split("}", 1)[0] if tag.startswith("{") and "}" in tag else None


def _first_text(element: ET.Element, local_name: str) -> str | None:
    for child in element.iter():
        if _local_name(child.tag) == local_name:
            value = (child.text or "").strip()
            if value:
                return value
    return None


def _all_text(element: ET.Element, local_name: str) -> list[str]:
    values: list[str] = []
    for child in element.iter():
        if _local_name(child.tag) == local_name:
            value = (child.text or "").strip()
            if value:
                values.append(value)
    return values


def _nested_value(element: ET.Element, container_name: str) -> str | None:
    for container in element.iter():
        if _local_name(container.tag) != container_name:
            continue
        for child in container.iter():
            value = (child.text or "").strip()
            if value:
                return value
    return None


def _parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"timestamp lacks timezone: {value}")
    return parsed.astimezone(timezone.utc)


def _float_or_none(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        parsed = float(value)
    except ValueError:
        return None
    return parsed if math.isfinite(parsed) else None


def _header_value(header_text: str, name: str) -> str | None:
    prefix = name.casefold() + ":"
    for raw in reversed(header_text.splitlines()):
        if raw.casefold().startswith(prefix):
            return raw.split(":", 1)[1].strip() or None
    return None


def _resolve_xml_qname(value: str, namespaces: dict[str, str]) -> str:
    if value.startswith("{") and "}" in value:
        return value
    if ":" in value:
        prefix, local = value.split(":", 1)
        namespace = namespaces.get(prefix)
        if namespace is None:
            raise ValueError(f"xsi:type uses an undeclared namespace prefix: {prefix}")
        return f"{{{namespace}}}{local}"
    namespace = namespaces.get("")
    return f"{{{namespace}}}{value}" if namespace is not None else value


def _validate_v3_product_schema(
    path: Path, contract: dict[str, Any]
) -> dict[str, str]:
    namespaces: dict[str, str] = {}
    depth = -1
    root_seen = False
    payload_count = 0
    observed: dict[str, str] = {}
    with gzip.open(path, "rb") as handle:
        for event, item in ET.iterparse(
            handle, events=("start-ns", "start", "end")
        ):
            if event == "start-ns":
                prefix, namespace = item
                namespaces[prefix or ""] = namespace
                continue
            element = item
            if event == "start":
                depth += 1
                if depth == 0:
                    root_seen = True
                    root_qname = element.tag
                    root_version = element.attrib.get("modelBaseVersion")
                    if root_qname != contract["root_qname"]:
                        raise ValueError(
                            f"wrong current-product root QName: {root_qname}"
                        )
                    if root_version != contract["root_model_base_version"]:
                        raise ValueError(
                            f"wrong current-product root modelBaseVersion: {root_version}"
                        )
                    observed["root_qname"] = root_qname
                    observed["root_model_base_version"] = root_version
                elif depth == 1 and _local_name(element.tag) == "payload":
                    payload_count += 1
                    payload_qname = element.tag
                    payload_version = element.attrib.get("modelBaseVersion")
                    if payload_qname != contract["direct_payload_qname"]:
                        raise ValueError(
                            f"wrong current-product direct payload QName: {payload_qname}"
                        )
                    if payload_version != contract["payload_model_base_version"]:
                        raise ValueError(
                            "wrong current-product payload modelBaseVersion: "
                            f"{payload_version}"
                        )
                    raw_type = element.attrib.get(XSI_TYPE)
                    if raw_type is None:
                        raise ValueError("current-product payload has no xsi:type")
                    type_qname = _resolve_xml_qname(raw_type, namespaces)
                    if type_qname != contract["payload_xsi_type_qname"]:
                        raise ValueError(
                            f"wrong current-product payload xsi:type QName: {type_qname}"
                        )
                    observed["direct_payload_qname"] = payload_qname
                    observed["payload_model_base_version"] = payload_version
                    observed["payload_xsi_type_qname"] = type_qname
            else:
                depth -= 1
                element.clear()
    if not root_seen:
        raise ValueError("current product contains no XML root")
    if payload_count != 1:
        raise ValueError(
            "current product must contain exactly one direct messageContainer payload"
        )
    return observed


def _curl_fetch(
    feed: dict[str, Any], destination: Path, timeout_seconds: int
) -> dict[str, Any]:
    header_path = destination.with_suffix(destination.suffix + ".headers")
    started = _now_utc()
    command = [
        "curl",
        "--fail",
        "--location",
        "--silent",
        "--show-error",
        "--max-time",
        str(timeout_seconds),
        "--dump-header",
        os.fspath(header_path),
        "--output",
        os.fspath(destination),
        "--write-out",
        "%{http_code}\t%{size_download}\t%{content_type}\t%{url_effective}",
        feed["url"],
    ]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    finished = _now_utc()
    if completed.returncode != 0:
        detail = completed.stderr.strip() or f"curl exit {completed.returncode}"
        raise OSError(f"{feed['role']} download failed: {detail}")
    fields = completed.stdout.strip().split("\t")
    if len(fields) != 4:
        raise OSError(f"{feed['role']} returned an invalid curl receipt")
    status_code, reported_size, content_type, effective_url = fields
    if status_code != "200":
        raise OSError(f"{feed['role']} returned HTTP {status_code}")
    actual_size = destination.stat().st_size
    if actual_size > int(feed["maximum_compressed_bytes"]):
        raise ValueError(f"{feed['role']} exceeds the fixed byte limit")
    if int(float(reported_size)) != actual_size:
        raise OSError(f"{feed['role']} curl and filesystem byte counts differ")
    headers = header_path.read_text(encoding="iso-8859-1", errors="replace")
    header_path.unlink()
    return {
        "role": feed["role"],
        "url": feed["url"],
        "effective_url": effective_url,
        "http_status": int(status_code),
        "compressed_bytes": actual_size,
        "curl_reported_bytes": int(float(reported_size)),
        "content_type": content_type or None,
        "last_modified": _header_value(headers, "Last-Modified"),
        "download_started_utc": started,
        "download_finished_utc": finished,
    }


def _parse_current_candidates(
    path: Path,
    semantics: dict[str, Any],
    schema_contract: dict[str, Any],
) -> dict[str, Any]:
    schema = _validate_v3_product_schema(path, schema_contract)
    publication_time = None
    site_count = 0
    target_measurement_count = 0
    id_counts: Counter[str] = Counter()
    candidates_by_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
    required_period = float(semantics["required_period_seconds"])
    with gzip.open(path, "rb") as handle:
        for _, element in ET.iterparse(handle, events=("end",)):
            name = _local_name(element.tag)
            if name == "publicationTime" and publication_time is None:
                publication_time = (element.text or "").strip() or None
            elif name == "measurementSite":
                site_count += 1
                site_id = element.attrib.get("id")
                if site_id is not None:
                    id_counts[site_id] += 1
                latitude = _float_or_none(_first_text(element, "latitude"))
                longitude = _float_or_none(_first_text(element, "longitude"))
                flow: list[dict[str, Any]] = []
                speed: list[dict[str, Any]] = []
                for child in list(element):
                    if _local_name(child.tag) != "measurementSpecificCharacteristics":
                        continue
                    if _first_text(child, "vehicleType") != semantics["vehicle_type"]:
                        continue
                    period = _float_or_none(_first_text(child, "period"))
                    if period != required_period:
                        continue
                    raw_index = child.attrib.get("index")
                    if raw_index is None:
                        continue
                    measurement = {"index": int(raw_index), "period_seconds": period}
                    value_type = _first_text(child, "specificMeasurementValueType")
                    if value_type == semantics["flow_value_type"]:
                        flow.append(measurement)
                    elif value_type == semantics["speed_value_type"]:
                        speed.append(measurement)
                if (
                    site_id is not None
                    and latitude is not None
                    and longitude is not None
                    and flow
                    and speed
                ):
                    target_measurement_count += 1
                    candidates_by_id[site_id].append(
                        {
                            "measurement_site_id": site_id,
                            "site_version": element.attrib.get("version"),
                            "site_record_version_time_utc": _first_text(
                                element, "measurementSiteRecordVersionTime"
                            ),
                            "latitude": latitude,
                            "longitude": longitude,
                            "any_vehicle_flow": sorted(flow, key=lambda item: item["index"]),
                            "any_vehicle_speed": sorted(speed, key=lambda item: item["index"]),
                        }
                    )
                element.clear()
    if publication_time is None:
        raise ValueError("current measurement-site product has no publication time")
    candidates = {
        site_id: records[0]
        for site_id, records in candidates_by_id.items()
        if id_counts[site_id] == 1 and len(records) == 1
    }
    duplicate_ids = sum(count > 1 for count in id_counts.values())
    return {
        "schema": schema,
        "publication_time_utc": _parse_utc(publication_time).isoformat(),
        "measurement_site_count": site_count,
        "sites_with_target_measurements_before_id_uniqueness": target_measurement_count,
        "duplicate_measurement_site_id_count": duplicate_ids,
        "current_candidate_count": len(candidates),
        "_candidates": candidates,
    }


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


def _parse_legacy_record(record: ET.Element) -> dict[str, Any]:
    return {
        "measurement_site_id": record.attrib.get("id"),
        "legacy_site_version": record.attrib.get("version"),
        "record_version_time_utc": _first_text(
            record, "measurementSiteRecordVersionTime"
        ),
        "measurement_sides": sorted(set(_all_text(record, "measurementSide"))),
        "specific_locations": sorted(set(_all_text(record, "specificLocation"))),
        "coordinates_by_container": _coordinate_pairs_by_container(
            record, {"locationForDisplay"}
        ),
    }


def _parse_legacy_site_table(path: Path, target_ids: set[str]) -> dict[str, Any]:
    publication_time = None
    root_namespace = None
    model_base_version = None
    payload_type = None
    envelope_seen = False
    d2_model_seen = False
    record_count = 0
    matched: dict[str, list[dict[str, Any]]] = defaultdict(list)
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
                if record_id in target_ids:
                    matched[record_id].append(_parse_legacy_record(element))
                element.clear()
    if root_namespace is None or not root_namespace.startswith("http://datex2.eu/schema/2/"):
        raise ValueError("wrong source product: expected a DATEX II v2 namespace")
    if model_base_version is None or not model_base_version.startswith("2"):
        raise ValueError("wrong source product: expected modelBaseVersion 2")
    if payload_type is None or payload_type.split(":")[-1] != "MeasurementSiteTablePublication":
        raise ValueError("wrong source product: expected MeasurementSiteTablePublication")
    if publication_time is None:
        raise ValueError("legacy measurement-site product has no publication time")
    if record_count == 0:
        raise ValueError("legacy source contains no measurement-site records")
    return {
        "soap_envelope_namespace": SOAP_ENVELOPE_NAMESPACE,
        "datex_namespace": root_namespace,
        "model_base_version": model_base_version,
        "payload_type": payload_type,
        "publication_time_utc": _parse_utc(publication_time).isoformat(),
        "measurement_site_record_count": record_count,
        "_matched_records": matched,
    }


def _haversine_metres(
    latitude_a: float,
    longitude_a: float,
    latitude_b: float,
    longitude_b: float,
) -> float:
    radius = 6_371_008.8
    phi_a = math.radians(latitude_a)
    phi_b = math.radians(latitude_b)
    delta_phi = math.radians(latitude_b - latitude_a)
    delta_lambda = math.radians(longitude_b - longitude_a)
    haversine = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi_a) * math.cos(phi_b) * math.sin(delta_lambda / 2.0) ** 2
    )
    return 2.0 * radius * math.asin(math.sqrt(haversine))


def _build_full_candidate_mapping(
    current_candidates: dict[str, dict[str, Any]],
    current_publication_time_utc: str,
    legacy: dict[str, Any],
    rule: dict[str, Any],
) -> dict[str, Any]:
    accepted = rule["accepted_measurement_sides_degrees"]
    coordinate_container = rule["required_legacy_coordinate_container"]
    max_separation = float(rule["maximum_coordinate_separation_metres"])
    current_publication = _parse_utc(current_publication_time_utc)
    matched = legacy["_matched_records"]
    counts: Counter[str] = Counter()
    usable: dict[str, dict[str, Any]] = {}

    for site_id, current in sorted(current_candidates.items()):
        records = matched.get(site_id, [])
        if len(records) == 1:
            counts["exactly_matched"] += 1
        elif len(records) > 1:
            counts["ambiguous_exact_match"] += 1
        else:
            continue
        if len(records) != 1:
            continue
        record = records[0]
        sides = record["measurement_sides"]
        side_resolved = len(sides) == 1 and sides[0] in accepted
        if side_resolved:
            counts["direction_resolved"] += 1
        locations = record["specific_locations"]
        location_resolved = len(locations) == 1
        if location_resolved:
            counts["unique_specific_location"] += 1
        coordinate_pairs = record["coordinates_by_container"].get(coordinate_container, [])
        coordinate_separation = None
        coordinate_consistent = False
        if len(coordinate_pairs) == 1:
            coordinate_separation = _haversine_metres(
                current["latitude"],
                current["longitude"],
                coordinate_pairs[0]["latitude"],
                coordinate_pairs[0]["longitude"],
            )
            coordinate_consistent = coordinate_separation <= max_separation
        if coordinate_consistent:
            counts["coordinate_consistent"] += 1
        version_time_raw = record["record_version_time_utc"]
        record_time_not_future = False
        if version_time_raw is not None:
            record_time_not_future = _parse_utc(version_time_raw) <= current_publication
        if record_time_not_future:
            counts["record_time_not_after_current_product"] += 1
        if not (
            side_resolved
            and location_resolved
            and coordinate_consistent
            and record_time_not_future
        ):
            continue
        mapped = dict(current)
        mapped.update(
            {
                "legacy_site_version": record["legacy_site_version"],
                "legacy_record_version_time_utc": version_time_raw,
                "legacy_coordinate_separation_metres": coordinate_separation,
                "measurement_side": sides[0],
                "direction_degrees": float(accepted[sides[0]]),
                "specific_location": locations[0],
                "road_direction_key": (locations[0], sides[0]),
            }
        )
        usable[site_id] = mapped

    counts["current_candidates"] = len(current_candidates)
    counts["usable"] = len(usable)
    return {
        "source_product": {
            key: value
            for key, value in legacy.items()
            if key != "_matched_records"
        },
        "mapping_counts": {
            key: counts[key]
            for key in (
                "current_candidates",
                "exactly_matched",
                "ambiguous_exact_match",
                "coordinate_consistent",
                "direction_resolved",
                "unique_specific_location",
                "record_time_not_after_current_product",
                "usable",
            )
        },
        "_usable_candidates": usable,
    }


def _parse_measurement_clock(
    path: Path, schema_contract: dict[str, Any]
) -> dict[str, Any]:
    schema = _validate_v3_product_schema(path, schema_contract)
    publication_time = None
    measurement_times: list[datetime] = []
    site_measurement_count = 0
    with gzip.open(path, "rb") as handle:
        for _, element in ET.iterparse(handle, events=("end",)):
            name = _local_name(element.tag)
            if name == "publicationTime" and publication_time is None:
                publication_time = (element.text or "").strip() or None
            elif name == "siteMeasurements":
                site_measurement_count += 1
                value = _first_text(element, "timeValue")
                if value is not None:
                    measurement_times.append(_parse_utc(value))
                element.clear()
    if publication_time is None or not measurement_times:
        raise ValueError("current measurement product has no publication or source times")
    minimum = min(measurement_times)
    maximum = max(measurement_times)
    return {
        "schema": schema,
        "publication_time_utc": _parse_utc(publication_time).isoformat(),
        "site_measurement_count": site_measurement_count,
        "timed_site_measurement_count": len(measurement_times),
        "minimum_measurement_time_utc": minimum.isoformat(),
        "maximum_measurement_time_utc": maximum.isoformat(),
        "measurement_time_spread_seconds": (maximum - minimum).total_seconds(),
    }


def _distance_from_window_seconds(
    timestamp: datetime, start: datetime, end: datetime
) -> float:
    if timestamp < start:
        return (start - timestamp).total_seconds()
    if timestamp > end:
        return (timestamp - end).total_seconds()
    return 0.0


def _dynamic_clock_alignment(
    current_site_publication_time_utc: str,
    legacy_publication_time_utc: str,
    clock: dict[str, Any],
    rule: dict[str, Any],
) -> dict[str, Any]:
    current_site_publication = _parse_utc(current_site_publication_time_utc)
    legacy_publication = _parse_utc(legacy_publication_time_utc)
    minimum = _parse_utc(clock["minimum_measurement_time_utc"])
    maximum = _parse_utc(clock["maximum_measurement_time_utc"])
    measurement_publication = _parse_utc(clock["publication_time_utc"])
    site_distance = _distance_from_window_seconds(
        current_site_publication, minimum, maximum
    )
    measurement_publication_lag = (
        measurement_publication - maximum
    ).total_seconds()
    legacy_age = (minimum - legacy_publication).total_seconds()
    aligned = (
        legacy_publication <= current_site_publication
        and current_site_publication <= measurement_publication
        and site_distance
        <= float(rule["maximum_current_site_product_distance_from_measurement_window_seconds"])
        and 0.0 <= measurement_publication_lag
        <= float(rule["maximum_measurement_publication_lag_after_measurement_seconds"])
    )
    return {
        "aligned": aligned,
        "current_site_product_distance_from_measurement_window_seconds": site_distance,
        "measurement_publication_lag_after_measurement_seconds": measurement_publication_lag,
        "legacy_product_age_at_measurement_anchor_seconds": legacy_age,
        "legacy_product_not_after_current_site_product": (
            legacy_publication <= current_site_publication
        ),
        "current_site_product_not_after_measurement_publication": (
            current_site_publication <= measurement_publication
        ),
    }


def _event_publication_alignment(
    event_publication_time_utc: str,
    maximum_measurement_time_utc: str,
    rule: dict[str, Any],
) -> dict[str, Any]:
    lag = (
        _parse_utc(event_publication_time_utc)
        - _parse_utc(maximum_measurement_time_utc)
    ).total_seconds()
    nonnegative_required = bool(
        rule["event_product_must_be_published_at_or_after_maximum_measurement_time"]
    )
    aligned = (
        (not nonnegative_required or lag >= 0.0)
        and lag
        <= float(rule["maximum_event_publication_lag_after_measurement_seconds"])
    )
    return {
        "aligned": aligned,
        "event_publication_lag_after_measurement_seconds": lag,
    }


def _event_version_rank(record: dict[str, Any]) -> tuple[int, datetime]:
    version = str(record["record_version"])
    numeric = int(version) if version.isdigit() else -1
    return numeric, _parse_utc(record["record_version_time_utc"])


def _parse_events(path: Path, schema_contract: dict[str, Any]) -> dict[str, Any]:
    schema = _validate_v3_product_schema(path, schema_contract)
    publication_time = None
    type_counts: Counter[str] = Counter()
    latest_by_id: dict[str, dict[str, Any]] = {}
    total_records = 0
    with gzip.open(path, "rb") as handle:
        for _, element in ET.iterparse(handle, events=("end",)):
            name = _local_name(element.tag)
            if name == "publicationTime" and publication_time is None:
                publication_time = (element.text or "").strip() or None
            elif name == "situationRecord":
                total_records += 1
                record_type = element.attrib.get(XSI_TYPE, "").split(":")[-1]
                type_counts[record_type] += 1
                record_id = element.attrib.get("id")
                version_time = _first_text(element, "situationRecordVersionTime")
                if record_id is not None and version_time is not None:
                    record = {
                        "situation_record_id": record_id,
                        "record_version": element.attrib.get("version", ""),
                        "record_type": record_type,
                        "record_subtype": (
                            _first_text(element, "accidentType")
                            or _first_text(element, "vehicleObstructionType")
                            or _first_text(element, "obstructionType")
                        ),
                        "record_creation_time_utc": _first_text(
                            element, "situationRecordCreationTime"
                        ),
                        "record_version_time_utc": version_time,
                        "overall_start_time_utc": _first_text(element, "overallStartTime"),
                        "overall_end_time_utc": _first_text(element, "overallEndTime"),
                        "probability_of_occurrence": _first_text(
                            element, "probabilityOfOccurrence"
                        ),
                        "safety_related_message": _first_text(
                            element, "safetyRelatedMessage"
                        ),
                        "validity_status": _first_text(element, "validityStatus"),
                        "latitudes": _all_text(element, "latitude"),
                        "longitudes": _all_text(element, "longitude"),
                        "bearing_degrees": _float_or_none(_first_text(element, "bearing")),
                    }
                    previous = latest_by_id.get(record_id)
                    if previous is None or _event_version_rank(record) > _event_version_rank(
                        previous
                    ):
                        latest_by_id[record_id] = record
                element.clear()
    if publication_time is None:
        raise ValueError("current event product has no publication time")
    return {
        "schema": schema,
        "publication_time_utc": _parse_utc(publication_time).isoformat(),
        "situation_record_count": total_records,
        "unique_latest_record_count": len(latest_by_id),
        "record_type_counts": dict(sorted(type_counts.items())),
        "_records": list(latest_by_id.values()),
    }


def _select_event(
    records: Iterable[dict[str, Any]],
    anchor: datetime,
    rule: dict[str, Any],
    measurement_window_end: datetime,
) -> tuple[dict[str, Any] | None, int]:
    allowed_types = set(rule["allowed_record_types"])
    allowed_validity = set(rule["allowed_validity_statuses"])
    eligible: list[dict[str, Any]] = []
    for record in records:
        creation_raw = record["record_creation_time_utc"]
        start_raw = record["overall_start_time_utc"]
        end_raw = record["overall_end_time_utc"]
        bearing = record["bearing_degrees"]
        if record["record_type"] not in allowed_types:
            continue
        if record["probability_of_occurrence"] != rule["required_probability_of_occurrence"]:
            continue
        if (record["safety_related_message"] == "true") is not bool(
            rule["required_safety_related_message"]
        ):
            continue
        if record["validity_status"] not in allowed_validity:
            continue
        if creation_raw is None or start_raw is None:
            continue
        creation = _parse_utc(creation_raw)
        start = _parse_utc(start_raw)
        if rule["require_creation_not_after_anchor"] and creation > anchor:
            continue
        if rule["require_start_not_after_anchor"] and start > anchor:
            continue
        age = (anchor - start).total_seconds()
        if age < 0.0 or age > float(rule["maximum_age_at_anchor_seconds"]):
            continue
        if rule["require_no_end_before_maximum_source_measurement_time"] and end_raw:
            if _parse_utc(end_raw) < measurement_window_end:
                continue
        if rule["require_exactly_one_latitude_and_longitude"] and (
            len(record["latitudes"]) != 1 or len(record["longitudes"]) != 1
        ):
            continue
        if rule["require_bearing_degrees"] and (
            bearing is None or not 0.0 <= bearing < 360.0
        ):
            continue
        candidate = dict(record)
        candidate["latitude"] = float(record["latitudes"][0])
        candidate["longitude"] = float(record["longitudes"][0])
        candidate["age_at_anchor_seconds"] = age
        candidate.pop("latitudes")
        candidate.pop("longitudes")
        eligible.append(candidate)
    eligible.sort(
        key=lambda item: (
            -_parse_utc(item["record_creation_time_utc"]).timestamp(),
            item["situation_record_id"],
        )
    )
    return (eligible[0] if eligible else None), len(eligible)


def _circular_difference_degrees(first: float, second: float) -> float:
    return abs((first - second + 180.0) % 360.0 - 180.0)


def _compact_site(site: dict[str, Any], include_indices: bool = False) -> dict[str, Any]:
    keys = (
        "measurement_site_id",
        "site_version",
        "latitude",
        "longitude",
        "distance_metres",
        "measurement_side",
        "direction_degrees",
        "direction_difference_degrees",
        "specific_location",
        "legacy_coordinate_separation_metres",
        "legacy_record_version_time_utc",
    )
    result = {key: site.get(key) for key in keys}
    result["road_direction_key"] = {
        "specificLocation": site["specific_location"],
        "measurementSide": site["measurement_side"],
    }
    if include_indices:
        result["any_vehicle_flow"] = site["any_vehicle_flow"]
        result["any_vehicle_speed"] = site["any_vehicle_speed"]
    return result


def _select_structured_site_pair(
    event: dict[str, Any],
    mapped_candidates: Iterable[dict[str, Any]],
    rule: dict[str, Any],
) -> dict[str, Any]:
    ranked: list[dict[str, Any]] = []
    for site in mapped_candidates:
        candidate = dict(site)
        candidate["distance_metres"] = _haversine_metres(
            event["latitude"],
            event["longitude"],
            site["latitude"],
            site["longitude"],
        )
        candidate["direction_difference_degrees"] = _circular_difference_degrees(
            event["bearing_degrees"], site["direction_degrees"]
        )
        ranked.append(candidate)
    ranked.sort(key=lambda item: (item["distance_metres"], item["measurement_site_id"]))
    radius = float(rule["maximum_event_site_distance_metres"])
    direction_limit = float(
        rule["maximum_circular_event_direction_difference_degrees"]
    )
    within_radius = [item for item in ranked if item["distance_metres"] <= radius]
    direction_compatible = [
        item
        for item in within_radius
        if item["direction_difference_degrees"] <= direction_limit
    ]
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for site in direction_compatible:
        grouped[site["road_direction_key"]].append(site)
    pair_candidates: list[
        tuple[tuple[float, float, str, str], dict[str, Any], dict[str, Any]]
    ] = []
    for sites in grouped.values():
        ordered = sorted(sites, key=lambda item: item["measurement_site_id"])
        for first, second in combinations(ordered, 2):
            lower_id, upper_id = sorted(
                (first["measurement_site_id"], second["measurement_site_id"])
            )
            rank = (
                max(first["distance_metres"], second["distance_metres"]),
                first["distance_metres"] + second["distance_metres"],
                lower_id,
                upper_id,
            )
            pair_candidates.append((rank, first, second))
    pair_candidates.sort(key=lambda item: item[0])
    selected = [] if not pair_candidates else [pair_candidates[0][1], pair_candidates[0][2]]
    selected.sort(key=lambda item: item["measurement_site_id"])
    if len(within_radius) < int(rule["required_site_count"]):
        status = "SELECTED_EVENT_NO_MAPPED_SITE_PAIR_WITHIN_RADIUS"
    elif len(direction_compatible) < int(rule["required_site_count"]):
        status = "SELECTED_EVENT_NO_DIRECTION_COMPATIBLE_MAPPED_SITE_PAIR"
    elif not selected:
        status = "SELECTED_EVENT_NO_SHARED_STRUCTURED_ROAD_DIRECTION_PAIR"
    else:
        status = "STRUCTURED_SITE_PAIR_SELECTED_VALUES_NOT_YET_READ"
    return {
        "status": status,
        "maximum_event_site_distance_metres": radius,
        "maximum_circular_event_direction_difference_degrees": direction_limit,
        "usable_mapped_candidate_count": len(ranked),
        "mapped_site_count_within_radius": len(within_radius),
        "direction_compatible_mapped_site_count_within_radius": len(
            direction_compatible
        ),
        "shared_road_direction_group_count_with_at_least_two_sites": sum(
            len(sites) >= 2 for sites in grouped.values()
        ),
        "eligible_structured_site_pair_count": len(pair_candidates),
        "nearest_usable_mapped_sites": [
            _compact_site(item) for item in ranked[:3]
        ],
        "selected_sites": [
            _compact_site(item, include_indices=True) for item in selected
        ],
        "upstream_downstream_order": "UNDEFINED",
        "_selected_full": selected,
    }


def _measurement_value(
    physical_quantity: ET.Element, value_name: str
) -> tuple[float | None, bool, str | None, int | None]:
    value = _float_or_none(_first_text(physical_quantity, value_name))
    data_error = _first_text(physical_quantity, "dataError") == "true"
    reason = _nested_value(physical_quantity, "reasonForDataError")
    input_count = None
    if value_name == "speed":
        for child in physical_quantity.iter():
            if _local_name(child.tag) == "averageVehicleSpeed":
                raw = child.attrib.get("numberOfInputValuesUsed")
                input_count = int(raw) if raw not in (None, "") else None
                break
    return value, data_error, reason, input_count


def _parse_selected_measurements(
    path: Path,
    selected_sites: list[dict[str, Any]],
    maximum_clock_spread_seconds: float,
    measurement_window_start: datetime,
    measurement_window_end: datetime,
) -> dict[str, Any]:
    target = {site["measurement_site_id"]: site for site in selected_sites}
    observations: dict[str, dict[str, Any]] = {}
    with gzip.open(path, "rb") as handle:
        for _, element in ET.iterparse(handle, events=("end",)):
            if _local_name(element.tag) == "siteMeasurements":
                reference = None
                for child in list(element):
                    if _local_name(child.tag) == "measurementSiteReference":
                        reference = child
                        break
                site_id = None if reference is None else reference.attrib.get("id")
                if site_id in target:
                    site = target[site_id]
                    mapping: dict[int, str] = {
                        item["index"]: "flow" for item in site["any_vehicle_flow"]
                    }
                    mapping.update(
                        {item["index"]: "speed" for item in site["any_vehicle_speed"]}
                    )
                    lane_values: list[dict[str, Any]] = []
                    for child in list(element):
                        if _local_name(child.tag) != "physicalQuantity":
                            continue
                        raw_index = child.attrib.get("index")
                        if raw_index is None or int(raw_index) not in mapping:
                            continue
                        index = int(raw_index)
                        kind = mapping[index]
                        value_name = "vehicleFlowRate" if kind == "flow" else "speed"
                        value, data_error, reason, input_count = _measurement_value(
                            child, value_name
                        )
                        valid = value is not None and value >= 0.0 and not data_error
                        if kind == "speed" and input_count is not None:
                            valid = valid and input_count > 0
                        lane_values.append(
                            {
                                "index": index,
                                "kind": kind,
                                "value": value,
                                "data_error": data_error,
                                "reason_for_data_error": reason,
                                "number_of_speed_inputs": input_count,
                                "speed_input_count_unreported": (
                                    kind == "speed" and input_count is None
                                ),
                                "valid": valid,
                            }
                        )
                    version_match = (
                        reference is not None
                        and reference.attrib.get("version") == site["site_version"]
                    )
                    measurement_time_raw = _first_text(element, "timeValue")
                    time_in_window = False
                    if measurement_time_raw is not None:
                        measurement_time = _parse_utc(measurement_time_raw)
                        time_in_window = (
                            measurement_window_start
                            <= measurement_time
                            <= measurement_window_end
                        )
                    valid_flow = any(
                        item["kind"] == "flow" and item["valid"] for item in lane_values
                    )
                    valid_speed = any(
                        item["kind"] == "speed" and item["valid"] for item in lane_values
                    )
                    observations[site_id] = {
                        "measurement_site_id": site_id,
                        "measurement_site_reference_version": (
                            None if reference is None else reference.attrib.get("version")
                        ),
                        "configuration_version_matches": version_match,
                        "measurement_time_utc": measurement_time_raw,
                        "measurement_time_within_product_window": time_in_window,
                        "lane_values": sorted(lane_values, key=lambda item: item["index"]),
                        "has_valid_any_vehicle_flow": valid_flow,
                        "has_valid_any_vehicle_speed": valid_speed,
                        "valid_for_linkage": (
                            version_match and time_in_window and valid_flow and valid_speed
                        ),
                    }
                element.clear()
    ordered = [observations.get(site_id) for site_id in target]
    times = [
        _parse_utc(item["measurement_time_utc"])
        for item in ordered
        if item is not None and item["measurement_time_utc"] is not None
    ]
    clock_spread = (
        (max(times) - min(times)).total_seconds()
        if len(times) == len(ordered) and times
        else None
    )
    clock_coherent = (
        clock_spread is not None and clock_spread <= maximum_clock_spread_seconds
    )
    values_complete = all(
        item is not None and item["valid_for_linkage"] for item in ordered
    )
    unreported_speed_input_count = sum(
        1
        for item in ordered
        if item is not None
        for value in item["lane_values"]
        if value["speed_input_count_unreported"]
    )
    return {
        "selected_site_observations": ordered,
        "selected_site_clock_spread_seconds": clock_spread,
        "selected_site_clock_coherent": clock_coherent,
        "all_selected_sites_have_valid_current_values": values_complete,
        "unreported_speed_input_count_value_count": unreported_speed_input_count,
        "selected_site_pair_jointly_usable": clock_coherent and values_complete,
    }


def _empty_dynamic_result(status: str) -> dict[str, Any]:
    return {
        "status": status,
        "measurement_clock": None,
        "temporal_alignment": None,
        "event_product": None,
        "event_publication_lag_after_measurement_seconds": None,
        "eligible_event_count": 0,
        "selected_event": None,
        "site_linkage": None,
        "current_measurements": None,
    }


def run_probe(
    config: dict[str, Any],
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
) -> dict[str, Any]:
    _require_server_execution(config, server_execution_ack)
    output_dir.mkdir(parents=True, exist_ok=False)
    log_path = output_dir / "run.log"
    summary_path = output_dir / "run-summary.json"
    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(log_handle, "RUN_STARTED", probe_id=config["probe_id"])
        try:
            receipts: list[dict[str, Any]] = []
            with tempfile.TemporaryDirectory(prefix="ndw_structured_probe_") as temporary:
                temporary_dir = Path(temporary)

                current_feed = config["metadata_feeds"][0]
                current_path = temporary_dir / current_feed["temporary_filename"]
                receipt = _curl_fetch(
                    current_feed,
                    current_path,
                    int(config["download"]["curl_timeout_seconds"]),
                )
                receipts.append(receipt)
                _log(
                    log_handle,
                    "FEED_FETCHED",
                    role=current_feed["role"],
                    compressed_bytes=receipt["compressed_bytes"],
                    http_status=receipt["http_status"],
                )
                current_product = _parse_current_candidates(
                    current_path,
                    config["current_candidate_semantics"],
                    current_feed["schema_contract"],
                )
                current_candidates = current_product.pop("_candidates")
                _log(
                    log_handle,
                    "CURRENT_CANDIDATE_UNIVERSE_FIXED",
                    candidate_count=len(current_candidates),
                )

                legacy_feed = config["metadata_feeds"][1]
                legacy_path = temporary_dir / legacy_feed["temporary_filename"]
                receipt = _curl_fetch(
                    legacy_feed,
                    legacy_path,
                    int(config["download"]["curl_timeout_seconds"]),
                )
                receipts.append(receipt)
                _log(
                    log_handle,
                    "FEED_FETCHED",
                    role=legacy_feed["role"],
                    compressed_bytes=receipt["compressed_bytes"],
                    http_status=receipt["http_status"],
                )
                legacy = _parse_legacy_site_table(
                    legacy_path, set(current_candidates)
                )
                full_mapping = _build_full_candidate_mapping(
                    current_candidates,
                    current_product["publication_time_utc"],
                    legacy,
                    config["legacy_mapping"],
                )
                usable_candidates = full_mapping.pop("_usable_candidates")
                _log(
                    log_handle,
                    "FULL_CANDIDATE_MAPPING_FIXED",
                    current_candidate_count=len(current_candidates),
                    usable_candidate_count=len(usable_candidates),
                )

                evaluated = _empty_dynamic_result(
                    "FULL_CANDIDATE_MAPPING_HAS_FEWER_THAN_TWO_USABLE_SITES"
                )
                current_publication = _parse_utc(
                    current_product["publication_time_utc"]
                )
                legacy_publication = _parse_utc(
                    full_mapping["source_product"]["publication_time_utc"]
                )
                if legacy_publication > current_publication:
                    evaluated["status"] = "TEMPORAL_ALIGNMENT_FAILURE"
                    evaluated["temporal_alignment"] = {
                        "aligned": False,
                        "legacy_product_not_after_current_site_product": False,
                    }
                elif len(usable_candidates) >= int(
                    config["legacy_mapping"][
                        "minimum_usable_candidate_count_before_dynamic_products"
                    ]
                ):
                    measurement_feed = config["dynamic_feeds"][0]
                    measurement_path = (
                        temporary_dir / measurement_feed["temporary_filename"]
                    )
                    receipt = _curl_fetch(
                        measurement_feed,
                        measurement_path,
                        int(config["download"]["curl_timeout_seconds"]),
                    )
                    receipts.append(receipt)
                    _log(
                        log_handle,
                        "FEED_FETCHED",
                        role=measurement_feed["role"],
                        compressed_bytes=receipt["compressed_bytes"],
                        http_status=receipt["http_status"],
                    )
                    clock = _parse_measurement_clock(
                        measurement_path, measurement_feed["schema_contract"]
                    )
                    evaluated["measurement_clock"] = clock
                    if clock["measurement_time_spread_seconds"] > float(
                        config["temporal_alignment"][
                            "maximum_measurement_product_clock_spread_seconds"
                        ]
                    ):
                        evaluated["status"] = "MEASUREMENT_PRODUCT_NOT_SINGLE_SNAPSHOT"
                    else:
                        temporal = _dynamic_clock_alignment(
                            current_product["publication_time_utc"],
                            full_mapping["source_product"]["publication_time_utc"],
                            clock,
                            config["temporal_alignment"],
                        )
                        evaluated["temporal_alignment"] = temporal
                        if not temporal["aligned"]:
                            evaluated["status"] = "TEMPORAL_ALIGNMENT_FAILURE"
                        else:
                            event_feed = config["dynamic_feeds"][1]
                            event_path = temporary_dir / event_feed["temporary_filename"]
                            receipt = _curl_fetch(
                                event_feed,
                                event_path,
                                int(config["download"]["curl_timeout_seconds"]),
                            )
                            receipts.append(receipt)
                            _log(
                                log_handle,
                                "FEED_FETCHED",
                                role=event_feed["role"],
                                compressed_bytes=receipt["compressed_bytes"],
                                http_status=receipt["http_status"],
                            )
                            events = _parse_events(
                                event_path, event_feed["schema_contract"]
                            )
                            event_records = events.pop("_records")
                            evaluated["event_product"] = events
                            anchor = _parse_utc(clock["minimum_measurement_time_utc"])
                            window_end = _parse_utc(
                                clock["maximum_measurement_time_utc"]
                            )
                            event_alignment = _event_publication_alignment(
                                events["publication_time_utc"],
                                clock["maximum_measurement_time_utc"],
                                config["temporal_alignment"],
                            )
                            event_publication_lag = event_alignment[
                                "event_publication_lag_after_measurement_seconds"
                            ]
                            evaluated[
                                "event_publication_lag_after_measurement_seconds"
                            ] = event_publication_lag
                            if not event_alignment["aligned"]:
                                evaluated["status"] = "TEMPORAL_ALIGNMENT_FAILURE"
                            else:
                                selected_event, eligible_count = _select_event(
                                    event_records,
                                    anchor,
                                    config["event_selection"],
                                    window_end,
                                )
                                evaluated["eligible_event_count"] = eligible_count
                                evaluated["selected_event"] = selected_event
                                evaluated["status"] = "NO_ELIGIBLE_CURRENT_EVENT"
                                if selected_event is not None:
                                    linkage = _select_structured_site_pair(
                                        selected_event,
                                        usable_candidates.values(),
                                        config["site_linkage"],
                                    )
                                    selected_full = linkage.pop("_selected_full")
                                    evaluated["site_linkage"] = linkage
                                    evaluated["status"] = linkage["status"]
                                    if selected_full:
                                        measurements = _parse_selected_measurements(
                                            measurement_path,
                                            selected_full,
                                            float(
                                                config["temporal_alignment"][
                                                    "maximum_selected_site_clock_spread_seconds"
                                                ]
                                            ),
                                            anchor,
                                            window_end,
                                        )
                                        evaluated["current_measurements"] = measurements
                                        if not measurements[
                                            "selected_site_clock_coherent"
                                        ]:
                                            evaluated[
                                                "status"
                                            ] = "SELECTED_EVENT_SITE_PAIR_NOT_SINGLE_SNAPSHOT"
                                        elif not measurements[
                                            "all_selected_sites_have_valid_current_values"
                                        ]:
                                            evaluated[
                                                "status"
                                            ] = "SELECTED_EVENT_SITE_PAIR_NO_VALID_CURRENT_VALUES"
                                        else:
                                            evaluated["status"] = config[
                                                "decision_rule"
                                            ]["successful_linkage_status"]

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
                "feed_receipts": receipts,
                "current_site_product": current_product,
                "legacy_full_candidate_mapping": full_mapping,
                **evaluated,
                "scientific_scope": {
                    "historical_trajectory": "SINGLE_SNAPSHOT_ONLY",
                    "physical_recovery": "NOT_OBSERVED",
                    "upstream_downstream_order": "NOT_DEFINED",
                    "independent_institution_endpoint": "NOT_AVAILABLE",
                    "claim_boundary": config["claim_boundary"],
                },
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
        _write_json(summary_path, result)
        _log(log_handle, "FINAL", status=result["status"])
    return result


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the result-neutral NDW structured road-pair snapshot probe."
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
    return 2 if result["status"] in {"TECHNICAL_FAILURE", "TEMPORAL_ALIGNMENT_FAILURE"} else 0


if __name__ == "__main__":
    raise SystemExit(main())
