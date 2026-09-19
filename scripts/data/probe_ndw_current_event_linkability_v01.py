#!/usr/bin/env python3
"""Probe one current NDW event report against nearby minute traffic measurements.

Raw official-feed payloads live only in a server-side temporary directory.  The
runner retains a short JSON-lines log and one compact JSON summary.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import platform
import re
import socket
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from xml.etree import ElementTree as ET


DEFAULT_CONFIG = Path(
    "configs/observations/ndw_current_event_linkability_probe_v0.1.json"
)
XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"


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


def _require_server_execution(config: dict[str, Any], acknowledgement: str) -> None:
    policy = config["execution_policy"]
    if platform.system() != policy["required_operating_system"]:
        raise RuntimeError("official-feed acquisition is restricted to the declared server OS")
    if acknowledgement != policy["required_server_acknowledgement"]:
        raise RuntimeError("the explicit server-execution acknowledgement is absent")


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _first_text(element: ET.Element, local_name: str) -> str | None:
    for child in element.iter():
        if _local_name(child.tag) == local_name:
            value = (child.text or "").strip()
            if value:
                return value
    return None


def _all_text(element: ET.Element, local_name: str) -> list[str]:
    return [
        value
        for child in element.iter()
        if _local_name(child.tag) == local_name
        if (value := (child.text or "").strip())
    ]


def _nested_value(element: ET.Element, container_name: str) -> str | None:
    for child in element.iter():
        if _local_name(child.tag) != container_name:
            continue
        for descendant in child.iter():
            value = (descendant.text or "").strip()
            if value:
                return value
    return None


def _parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _float_or_none(value: str | None) -> float | None:
    if value is None:
        return None
    parsed = float(value)
    return parsed if math.isfinite(parsed) else None


def _header_value(header_text: str, name: str) -> str | None:
    target = name.casefold()
    observed = None
    for line in header_text.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        if key.strip().casefold() == target:
            observed = value.strip()
    return observed


def _curl_fetch(
    feed: dict[str, Any], destination: Path, timeout_seconds: int
) -> dict[str, Any]:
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
        detail = completed.stderr.strip() or f"curl exit {completed.returncode}"
        raise OSError(f"{feed['role']} download failed: {detail}")
    fields = completed.stdout.strip().split("\t")
    if len(fields) != 4:
        raise ValueError(f"unexpected curl receipt for {feed['role']}")
    status_code, reported_size, content_type, effective_url = fields
    if status_code != "200":
        raise OSError(f"{feed['role']} returned HTTP {status_code}")
    size = destination.stat().st_size
    if size > int(feed["maximum_compressed_bytes"]):
        raise ValueError(
            f"{feed['role']} compressed size {size} exceeds the fixed byte limit"
        )
    with gzip.open(destination, "rb") as handle:
        handle.read(1)
    headers = header_path.read_text(encoding="iso-8859-1")
    return {
        "role": feed["role"],
        "url": feed["url"],
        "effective_url": effective_url,
        "http_status": int(status_code),
        "compressed_bytes": size,
        "curl_reported_bytes": int(float(reported_size)),
        "content_type": content_type or None,
        "last_modified": _header_value(headers, "last-modified"),
        "download_started_utc": started,
        "download_finished_utc": finished,
    }


def _parse_measurement_clock(path: Path) -> dict[str, Any]:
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
        "publication_time_utc": _parse_utc(publication_time).isoformat(),
        "site_measurement_count": site_measurement_count,
        "timed_site_measurement_count": len(measurement_times),
        "minimum_measurement_time_utc": minimum.isoformat(),
        "maximum_measurement_time_utc": maximum.isoformat(),
        "measurement_time_spread_seconds": (maximum - minimum).total_seconds(),
    }


def _event_version_rank(record: dict[str, Any]) -> tuple[int, datetime]:
    version = str(record["record_version"])
    numeric = int(version) if version.isdigit() else -1
    return numeric, _parse_utc(record["record_version_time_utc"])


def _parse_events(path: Path) -> dict[str, Any]:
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
                    latitudes = _all_text(element, "latitude")
                    longitudes = _all_text(element, "longitude")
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
                        "latitudes": latitudes,
                        "longitudes": longitudes,
                        "bearing_degrees": _float_or_none(_first_text(element, "bearing")),
                        "alert_c_direction": _first_text(element, "alertCDirectionCoded"),
                        "road_name": _nested_value(element, "roadName"),
                        "road_number": _nested_value(element, "roadNumber"),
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
        "publication_time_utc": _parse_utc(publication_time).isoformat(),
        "situation_record_count": total_records,
        "unique_latest_record_count": len(latest_by_id),
        "record_type_counts": dict(sorted(type_counts.items())),
        "records": list(latest_by_id.values()),
    }


def _select_event(
    records: Iterable[dict[str, Any]],
    anchor: datetime,
    rule: dict[str, Any],
    measurement_window_end: datetime | None = None,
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
        if age < 0 or age > float(rule["maximum_age_at_anchor_seconds"]):
            continue
        if (
            rule["require_no_end_before_maximum_source_measurement_time"]
            and end_raw is not None
        ):
            required_end = measurement_window_end or anchor
            if _parse_utc(end_raw) < required_end:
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


def _site_direction(
    name: str, phrase_degrees: dict[str, float]
) -> tuple[float | None, str | None]:
    normalized = " ".join(name.casefold().split())
    matches = [
        (float(degrees), phrase)
        for phrase, degrees in phrase_degrees.items()
        if re.search(rf"(?<!\w){re.escape(phrase.casefold())}(?!\w)", normalized)
    ]
    unique = sorted({degrees for degrees, _ in matches})
    if len(unique) != 1:
        return None, None
    phrases = sorted(phrase for degrees, phrase in matches if degrees == unique[0])
    return unique[0], phrases[0]


def _parse_sites(
    path: Path, linkage: dict[str, Any], semantics: dict[str, Any]
) -> dict[str, Any]:
    publication_time = None
    sites: list[dict[str, Any]] = []
    site_count = 0
    phrases = linkage["cardinal_name_phrases_degrees"]
    required_period = float(semantics["required_period_seconds"])
    with gzip.open(path, "rb") as handle:
        for _, element in ET.iterparse(handle, events=("end",)):
            name = _local_name(element.tag)
            if name == "publicationTime" and publication_time is None:
                publication_time = (element.text or "").strip() or None
            elif name == "measurementSite":
                site_count += 1
                site_id = element.attrib.get("id")
                latitude = _float_or_none(_first_text(element, "latitude"))
                longitude = _float_or_none(_first_text(element, "longitude"))
                site_name = _nested_value(element, "measurementSiteName") or ""
                flow: list[dict[str, Any]] = []
                speed: list[dict[str, Any]] = []
                for child in list(element):
                    if _local_name(child.tag) != "measurementSpecificCharacteristics":
                        continue
                    if _first_text(child, "vehicleType") != "anyVehicle":
                        continue
                    measurement = {
                        "index": int(child.attrib["index"]),
                        "period_seconds": _float_or_none(_first_text(child, "period")),
                    }
                    if measurement["period_seconds"] != required_period:
                        continue
                    value_type = _first_text(child, "specificMeasurementValueType")
                    if value_type == "trafficFlow":
                        flow.append(measurement)
                    elif value_type == "trafficSpeed":
                        speed.append(measurement)
                direction, direction_phrase = _site_direction(site_name, phrases)
                if (
                    site_id is not None
                    and latitude is not None
                    and longitude is not None
                    and flow
                    and speed
                ):
                    sites.append(
                        {
                            "measurement_site_id": site_id,
                            "site_version": element.attrib.get("version"),
                            "site_record_version_time_utc": _first_text(
                                element, "measurementSiteRecordVersionTime"
                            ),
                            "name": site_name,
                            "latitude": latitude,
                            "longitude": longitude,
                            "number_of_lanes": int(
                                _first_text(element, "measurementSiteNumberOfLanes") or 0
                            ),
                            "direction_degrees": direction,
                            "direction_name_phrase": direction_phrase,
                            "any_vehicle_flow": sorted(flow, key=lambda item: item["index"]),
                            "any_vehicle_speed": sorted(speed, key=lambda item: item["index"]),
                        }
                    )
                element.clear()
    if publication_time is None:
        raise ValueError("measurement-site product has no publication time")
    return {
        "publication_time_utc": _parse_utc(publication_time).isoformat(),
        "measurement_site_count": site_count,
        "sites_with_any_vehicle_flow_and_speed_count": len(sites),
        "sites": sites,
    }


def _haversine_metres(lat_a: float, lon_a: float, lat_b: float, lon_b: float) -> float:
    radius = 6_371_008.8
    phi_a = math.radians(lat_a)
    phi_b = math.radians(lat_b)
    delta_phi = math.radians(lat_b - lat_a)
    delta_lambda = math.radians(lon_b - lon_a)
    value = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi_a) * math.cos(phi_b) * math.sin(delta_lambda / 2.0) ** 2
    )
    return 2.0 * radius * math.asin(math.sqrt(value))


def _circular_difference_degrees(first: float, second: float) -> float:
    return abs((first - second + 180.0) % 360.0 - 180.0)


def _site_linkage(
    event: dict[str, Any], sites: Iterable[dict[str, Any]], rule: dict[str, Any]
) -> dict[str, Any]:
    ranked: list[dict[str, Any]] = []
    for site in sites:
        candidate = dict(site)
        candidate["distance_metres"] = _haversine_metres(
            event["latitude"],
            event["longitude"],
            site["latitude"],
            site["longitude"],
        )
        direction = site["direction_degrees"]
        candidate["direction_difference_degrees"] = (
            None
            if direction is None
            else _circular_difference_degrees(event["bearing_degrees"], direction)
        )
        ranked.append(candidate)
    ranked.sort(key=lambda item: (item["distance_metres"], item["measurement_site_id"]))
    radius = float(rule["maximum_event_site_distance_metres"])
    within_radius = [item for item in ranked if item["distance_metres"] <= radius]
    same_direction = [
        item
        for item in within_radius
        if item["direction_difference_degrees"] is not None
        and item["direction_difference_degrees"]
        <= float(rule["maximum_circular_direction_difference_degrees"])
    ]
    required = int(rule["required_site_count"])
    if len(within_radius) < required:
        status = "SELECTED_EVENT_NO_SITE_PAIR_WITHIN_RADIUS"
        selected: list[dict[str, Any]] = []
    elif len(same_direction) < required:
        status = "SELECTED_EVENT_NO_DIRECTION_SUPPORTED_SITE_PAIR"
        selected = []
    else:
        nearest_compatible = same_direction[:required]
        pairwise_limit = float(
            rule["maximum_pairwise_site_direction_difference_degrees"]
        )
        pairwise_differences = [
            _circular_difference_degrees(
                nearest_compatible[first]["direction_degrees"],
                nearest_compatible[second]["direction_degrees"],
            )
            for first in range(required)
            for second in range(first + 1, required)
        ]
        if any(value > pairwise_limit for value in pairwise_differences):
            status = "SELECTED_EVENT_NO_DIRECTION_SUPPORTED_SITE_PAIR"
            selected = []
        else:
            status = "SITE_PAIR_SELECTED_VALUES_NOT_YET_READ"
            selected = nearest_compatible
    return {
        "status": status,
        "maximum_event_site_distance_metres": radius,
        "maximum_direction_difference_degrees": float(
            rule["maximum_circular_direction_difference_degrees"]
        ),
        "maximum_pairwise_site_direction_difference_degrees": float(
            rule["maximum_pairwise_site_direction_difference_degrees"]
        ),
        "configured_sites_with_target_measurements": len(ranked),
        "site_count_within_radius": len(within_radius),
        "same_direction_site_count_within_radius": len(same_direction),
        "nearest_configured_sites": [_compact_site(item) for item in ranked[:3]],
        "selected_sites": [_compact_site(item, include_mapping=True) for item in selected],
        "_selected_full": selected,
    }


def _compact_site(site: dict[str, Any], include_mapping: bool = False) -> dict[str, Any]:
    keys = (
        "measurement_site_id",
        "site_version",
        "name",
        "latitude",
        "longitude",
        "distance_metres",
        "direction_degrees",
        "direction_name_phrase",
        "direction_difference_degrees",
    )
    result = {key: site.get(key) for key in keys}
    if include_mapping:
        result["any_vehicle_flow"] = site["any_vehicle_flow"]
        result["any_vehicle_speed"] = site["any_vehicle_speed"]
    return result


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
    semantics: dict[str, Any],
    maximum_clock_spread_seconds: float,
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
                        "measurement_time_utc": _first_text(element, "timeValue"),
                        "lane_values": sorted(lane_values, key=lambda item: item["index"]),
                        "has_valid_any_vehicle_flow": valid_flow,
                        "has_valid_any_vehicle_speed": valid_speed,
                        "valid_for_linkage": version_match and valid_flow and valid_speed,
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


def _evaluate_probe(
    config: dict[str, Any], paths: dict[str, Path]
) -> dict[str, Any]:
    clock = _parse_measurement_clock(paths["current_measurements"])
    anchor = _parse_utc(clock["minimum_measurement_time_utc"])
    measurement_window_end = _parse_utc(clock["maximum_measurement_time_utc"])
    events = _parse_events(paths["current_events"])
    if (
        clock["measurement_time_spread_seconds"]
        > float(
            config["temporal_alignment"][
                "maximum_measurement_product_clock_spread_seconds"
            ]
        )
    ):
        events.pop("records")
        return {
            "status": "MEASUREMENT_PRODUCT_NOT_SINGLE_SNAPSHOT",
            "measurement_clock": clock,
            "event_product": events,
            "eligible_event_count": 0,
            "selected_event": None,
            "site_product": None,
            "site_linkage": None,
            "current_measurements": None,
        }
    event_publication = _parse_utc(events["publication_time_utc"])
    event_publication_lag = (event_publication - measurement_window_end).total_seconds()
    if (
        event_publication_lag < 0.0
        or event_publication_lag
        > float(
            config["temporal_alignment"][
                "maximum_event_publication_lag_after_measurement_seconds"
            ]
        )
    ):
        events.pop("records")
        return {
            "status": "TEMPORAL_ALIGNMENT_FAILURE",
            "measurement_clock": clock,
            "event_product": events,
            "event_publication_lag_after_measurement_seconds": event_publication_lag,
            "eligible_event_count": 0,
            "selected_event": None,
            "site_product": None,
            "site_linkage": None,
            "current_measurements": None,
        }
    selected_event, eligible_count = _select_event(
        events.pop("records"),
        anchor,
        config["event_selection"],
        measurement_window_end,
    )
    result: dict[str, Any] = {
        "status": "NO_ELIGIBLE_CURRENT_EVENT",
        "measurement_clock": clock,
        "event_product": events,
        "event_publication_lag_after_measurement_seconds": event_publication_lag,
        "eligible_event_count": eligible_count,
        "selected_event": selected_event,
        "site_product": None,
        "site_linkage": None,
        "current_measurements": None,
    }
    if selected_event is None:
        return result

    sites = _parse_sites(
        paths["measurement_sites"],
        config["site_linkage"],
        config["measurement_semantics"],
    )
    all_sites = sites.pop("sites")
    linkage = _site_linkage(selected_event, all_sites, config["site_linkage"])
    selected_full = linkage.pop("_selected_full")
    result["site_product"] = sites
    result["site_linkage"] = linkage
    result["status"] = linkage["status"]
    if not selected_full:
        return result

    measurements = _parse_selected_measurements(
        paths["current_measurements"],
        selected_full,
        config["measurement_semantics"],
        float(
            config["temporal_alignment"]["maximum_selected_site_clock_spread_seconds"]
        ),
    )
    result["current_measurements"] = measurements
    if not measurements["selected_site_clock_coherent"]:
        result["status"] = "SELECTED_EVENT_SITE_PAIR_NOT_SINGLE_SNAPSHOT"
    elif not measurements["all_selected_sites_have_valid_current_values"]:
        result["status"] = "SELECTED_EVENT_SITE_PAIR_NO_VALID_CURRENT_VALUES"
    else:
        result["status"] = config["decision_rule"]["successful_linkage_status"]
    return result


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
            with tempfile.TemporaryDirectory(prefix="ndw_current_probe_") as temporary:
                temporary_dir = Path(temporary)
                paths: dict[str, Path] = {}
                for feed in config["feeds"]:
                    destination = temporary_dir / feed["temporary_filename"]
                    receipt = _curl_fetch(
                        feed,
                        destination,
                        int(config["download"]["curl_timeout_seconds"]),
                    )
                    receipts.append(receipt)
                    paths[feed["role"]] = destination
                    _log(
                        log_handle,
                        "FEED_FETCHED",
                        role=feed["role"],
                        compressed_bytes=receipt["compressed_bytes"],
                        http_status=receipt["http_status"],
                    )
                evaluated = _evaluate_probe(config, paths)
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
                **evaluated,
                "scientific_scope": {
                    "historical_trajectory": "SINGLE_SNAPSHOT_ONLY",
                    "physical_recovery": "NOT_OBSERVED",
                    "directed_corridor_linkage": "NOT_ESTABLISHED",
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
        description="Run the fixed one-snapshot NDW event-report linkability probe."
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
    print(
        _compact_json(
            {"status": result["status"], "output_dir": str(args.output_dir)}
        )
    )
    return 2 if result["status"] in {
        "TECHNICAL_FAILURE",
        "TEMPORAL_ALIGNMENT_FAILURE",
    } else 0


if __name__ == "__main__":
    raise SystemExit(main())
