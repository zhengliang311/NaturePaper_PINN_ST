#!/usr/bin/env python3
"""Run the prospective NDW metadata-only directed-linkability sequence.

The probe fixes the current-site universe and its complete exact-ID legacy
Alert-C mapping before it acquires either dynamic product.  It never reads a
traffic flow or speed value.  The checked-in VILD archive profile is currently
unresolved, so the formal runner fails closed with a compact list of schema
observations required from a server-side archive preflight before any feed is
downloaded.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import platform
import socket
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.data import (  # noqa: E402
    probe_ndw_current_structured_linkability_v02 as v02,
)


DEFAULT_CONFIG = (
    ROOT
    / "configs"
    / "observations"
    / "ndw_metadata_directed_linkability_sequence_v0.3.json"
)
XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
SOAP_ENVELOPE_NAMESPACE = "http://schemas.xmlsoap.org/soap/envelope/"
SUPPORTED_ALERTC_TYPES = {
    "AlertCMethod4Point": "alertCPoint",
    "AlertCMethod4Linear": "alertCLinear",
}


class VildSchemaPreflightRequired(ValueError):
    """The official archive layout has not yet been observed and frozen."""

    def __init__(self, required_observations: Sequence[str]) -> None:
        self.required_observations = list(required_observations)
        super().__init__(
            "VILD archive schema is not frozen; run the server-side schema-only "
            "preflight for: " + ", ".join(self.required_observations)
        )


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _namespace(tag: str) -> str | None:
    return tag[1:].split("}", 1)[0] if tag.startswith("{") and "}" in tag else None


def _texts(element: ET.Element, local_name: str) -> list[str]:
    values: list[str] = []
    for child in element.iter():
        if _local_name(child.tag) == local_name:
            value = (child.text or "").strip()
            if value:
                values.append(value)
    return values


def _one_text(element: ET.Element, local_name: str) -> str | None:
    values = _texts(element, local_name)
    return values[0] if len(values) == 1 else None


def _nonnegative_float(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    return number if math.isfinite(number) and number >= 0.0 else None


def _parent_map(root: ET.Element) -> dict[ET.Element, ET.Element]:
    return {child: parent for parent in root.iter() for child in list(parent)}


def _nearest_location_group(
    record: ET.Element,
    alertc_container: ET.Element,
    parents: dict[ET.Element, ET.Element],
) -> dict[str, Any] | None:
    """Bind coordinates and bearing to the nearest non-record Alert-C ancestor."""

    ancestor = parents.get(alertc_container)
    while ancestor is not None and ancestor is not record:
        nested_references = sum(
            _local_name(item.tag) in {"alertCPoint", "alertCLinear"}
            for item in ancestor.iter()
        )
        latitudes = _texts(ancestor, "latitude")
        longitudes = _texts(ancestor, "longitude")
        bearings = _texts(ancestor, "bearing")
        if (
            nested_references == 1
            and len(latitudes) == 1
            and len(longitudes) == 1
            and len(bearings) == 1
        ):
            latitude = v02._float_or_none(latitudes[0])
            longitude = v02._float_or_none(longitudes[0])
            bearing = v02._float_or_none(bearings[0])
            if (
                latitude is not None
                and longitude is not None
                and bearing is not None
                and -90.0 <= latitude <= 90.0
                and -180.0 <= longitude <= 180.0
                and 0.0 <= bearing < 360.0
            ):
                return {
                    "container_local_name": _local_name(ancestor.tag),
                    "latitude": latitude,
                    "longitude": longitude,
                    "bearing_degrees": bearing,
                }
        ancestor = parents.get(ancestor)
    return None


def _point_component(
    container: ET.Element, component: str
) -> dict[str, Any] | None:
    marker = f"{component.casefold()}pointlocation"
    matches = [
        item
        for item in container.iter()
        if marker in _local_name(item.tag).casefold()
    ]
    if len(matches) != 1:
        return None
    point = matches[0]
    location = _one_text(point, "specificLocation")
    offset = _nonnegative_float(_one_text(point, "offsetDistance"))
    if location is None or offset is None:
        return None
    return {"specific_location": location, "offset_metres": offset}


def _parse_alertc_container(
    container: ET.Element,
    *,
    record: ET.Element | None = None,
    parents: dict[ET.Element, ET.Element] | None = None,
    itinerary_index: str | None = None,
) -> dict[str, Any] | None:
    local = _local_name(container.tag)
    raw_type = container.attrib.get(XSI_TYPE, "").split(":")[-1]
    if local == "alertCPoint" and raw_type == "AlertCMethod4Point":
        method = raw_type
    elif local == "alertCLinear" and raw_type == "AlertCMethod4Linear":
        method = raw_type
    else:
        return None

    country = _one_text(container, "alertCLocationCountryCode")
    table_number = _one_text(container, "alertCLocationTableNumber")
    table_version = _one_text(container, "alertCLocationTableVersion")
    direction = _one_text(container, "alertCDirectionCoded")
    primary = _point_component(container, "primary")
    if (
        country is None
        or table_number is None
        or table_version is None
        or direction not in {"positive", "negative"}
        or primary is None
    ):
        return None

    reference: dict[str, Any] = {
        "_valid": True,
        "method": method,
        "country_code": country,
        "table_number": table_number,
        "table_version": table_version,
        "direction_coded": direction,
        "primary": primary,
        "itinerary_index": itinerary_index,
    }
    affected_values = _texts(container, "alertCAffectedDirection")
    if affected_values:
        if len(affected_values) != 1 or affected_values[0] not in {
            "aligned",
            "opposite",
            "both",
        }:
            return None
        reference["affected_direction"] = affected_values[0]
    if method == "AlertCMethod4Linear":
        secondary = _point_component(container, "secondary")
        if secondary is None:
            return None
        reference["secondary"] = secondary
    if record is not None and parents is not None:
        reference["location_group"] = _nearest_location_group(
            record, container, parents
        )
    return reference


def _iter_alertc_containers(
    element: ET.Element, itinerary_index: str | None = None
) -> Iterator[tuple[ET.Element, str | None]]:
    name = _local_name(element.tag)
    if name == "locationContainedInItinerary":
        itinerary_index = element.attrib.get("index")
    if name in {"alertCPoint", "alertCLinear"}:
        yield element, itinerary_index
        return
    for child in list(element):
        yield from _iter_alertc_containers(child, itinerary_index)


def _parse_alertc_references(record: ET.Element) -> list[dict[str, Any]]:
    parents = _parent_map(record)
    references: list[dict[str, Any]] = []
    for container, itinerary_index in _iter_alertc_containers(record):
        parsed = _parse_alertc_container(
            container,
            record=record,
            parents=parents,
            itinerary_index=itinerary_index,
        )
        if parsed is not None:
            references.append(parsed)
            continue
        raw_type = container.attrib.get(XSI_TYPE, "").split(":")[-1]
        if raw_type in SUPPORTED_ALERTC_TYPES:
            references.append(
                {
                    "_valid": False,
                    "method": raw_type,
                    "itinerary_index": itinerary_index,
                }
            )
    return references


def _coordinate_pairs_by_container(
    record: ET.Element, container_name: str
) -> list[dict[str, float]]:
    pairs: list[dict[str, float]] = []
    for container in record.iter():
        if _local_name(container.tag) != container_name:
            continue
        latitudes = _texts(container, "latitude")
        longitudes = _texts(container, "longitude")
        if len(latitudes) != 1 or len(longitudes) != 1:
            continue
        latitude = v02._float_or_none(latitudes[0])
        longitude = v02._float_or_none(longitudes[0])
        if latitude is not None and longitude is not None:
            pairs.append({"latitude": latitude, "longitude": longitude})
    return pairs


def _parse_legacy_record(record: ET.Element) -> dict[str, Any]:
    references = _parse_alertc_references(record)
    return {
        "measurement_site_id": record.attrib.get("id"),
        "legacy_site_version": record.attrib.get("version"),
        "record_version_time_utc": _one_text(
            record, "measurementSiteRecordVersionTime"
        ),
        "measurement_sides": _texts(record, "measurementSide"),
        "coordinates": _coordinate_pairs_by_container(record, "locationForDisplay"),
        "alertc_references": references,
    }


def _parse_legacy_site_table(
    path: Path, target_ids: set[str]
) -> dict[str, Any]:
    publication_time = None
    root_namespace = None
    model_base_version = None
    payload_type = None
    envelope_seen = False
    d2_model_count = 0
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
                d2_model_count += 1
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
    if d2_model_count != 1:
        raise ValueError("wrong source product: expected one d2LogicalModel")
    if root_namespace is None or not root_namespace.startswith(
        "http://datex2.eu/schema/2/"
    ):
        raise ValueError("wrong source product: expected a DATEX II v2 namespace")
    if model_base_version is None or not model_base_version.startswith("2"):
        raise ValueError("wrong source product: expected modelBaseVersion 2")
    if payload_type is None or payload_type.split(":")[-1] != (
        "MeasurementSiteTablePublication"
    ):
        raise ValueError("wrong source product: expected MeasurementSiteTablePublication")
    if publication_time is None or record_count == 0:
        raise ValueError("legacy measurement-site product is empty or undated")
    return {
        "soap_envelope_namespace": SOAP_ENVELOPE_NAMESPACE,
        "datex_namespace": root_namespace,
        "model_base_version": model_base_version,
        "payload_type": payload_type,
        "publication_time_utc": v02._parse_utc(publication_time).isoformat(),
        "measurement_site_record_count": record_count,
        "_matched_records": matched,
    }


def _table_identity(reference: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(reference["country_code"]),
        str(reference["table_number"]),
        str(reference["table_version"]),
    )


def _expected_table_identity(feed: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(feed["expected_country_code"]),
        str(feed["expected_location_table_number"]),
        str(feed["expected_location_table_version"]),
    )


def _build_full_candidate_mapping(
    current_candidates: dict[str, dict[str, Any]],
    current_publication_time_utc: str,
    legacy: dict[str, Any],
    rule: dict[str, Any],
    expected_table_identity: tuple[str, str, str],
) -> dict[str, Any]:
    accepted_sides = rule["accepted_measurement_sides_degrees"]
    maximum_separation = float(rule["maximum_coordinate_separation_metres"])
    current_publication = v02._parse_utc(current_publication_time_utc)
    matched = legacy["_matched_records"]
    counts: Counter[str] = Counter()
    usable: dict[str, dict[str, Any]] = {}

    for site_id, current in sorted(current_candidates.items()):
        records = matched.get(site_id, [])
        if len(records) == 1:
            counts["exactly_matched"] += 1
        elif len(records) > 1:
            counts["ambiguous_exact_match"] += 1
        if len(records) != 1:
            continue
        record = records[0]
        sides = record["measurement_sides"]
        side_ok = len(sides) == 1 and sides[0] in accepted_sides
        if side_ok:
            counts["direction_resolved"] += 1
        coordinates = record["coordinates"]
        separation = None
        coordinate_ok = False
        if len(coordinates) == 1:
            separation = v02._haversine_metres(
                current["latitude"],
                current["longitude"],
                coordinates[0]["latitude"],
                coordinates[0]["longitude"],
            )
            coordinate_ok = separation <= maximum_separation
        if coordinate_ok:
            counts["coordinate_consistent"] += 1
        references = record["alertc_references"]
        reference_ok = (
            len(references) == 1
            and references[0].get("_valid") is True
            and references[0]["method"] == rule["required_alertc_method"]
            and "affected_direction" not in references[0]
            and _table_identity(references[0]) == expected_table_identity
        )
        if reference_ok:
            counts["unique_supported_alertc_reference"] += 1
        version_time = record["record_version_time_utc"]
        time_ok = (
            version_time is not None
            and v02._parse_utc(version_time) <= current_publication
        )
        if time_ok:
            counts["record_time_not_after_current_product"] += 1
        if not (side_ok and coordinate_ok and reference_ok and time_ok):
            continue
        mapped = dict(current)
        mapped.update(
            {
                "legacy_site_version": record["legacy_site_version"],
                "legacy_record_version_time_utc": version_time,
                "legacy_coordinate_separation_metres": separation,
                "measurement_side": sides[0],
                "direction_degrees": float(accepted_sides[sides[0]]),
                "alertc_reference": references[0],
            }
        )
        usable[site_id] = mapped

    counts["current_candidates"] = len(current_candidates)
    counts["usable"] = len(usable)
    keys = (
        "current_candidates",
        "exactly_matched",
        "ambiguous_exact_match",
        "coordinate_consistent",
        "direction_resolved",
        "unique_supported_alertc_reference",
        "record_time_not_after_current_product",
        "usable",
    )
    return {
        "source_product": {
            key: value for key, value in legacy.items() if key != "_matched_records"
        },
        "mapping_counts": {key: counts[key] for key in keys},
        "_usable_candidates": usable,
    }


def _read_dbf_table(
    handle: Any, encoding: str
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    fixed = handle.read(32)
    if len(fixed) != 32:
        raise ValueError("VILD DBF header is truncated")
    record_count = int.from_bytes(fixed[4:8], "little")
    header_length = int.from_bytes(fixed[8:10], "little")
    record_length = int.from_bytes(fixed[10:12], "little")
    if header_length < 33 or record_length < 2:
        raise ValueError("VILD DBF header lengths are invalid")
    remaining_header = handle.read(header_length - 32)
    if len(remaining_header) != header_length - 32:
        raise ValueError("VILD DBF field descriptors are truncated")
    descriptors: list[dict[str, Any]] = []
    cursor = 0
    while cursor + 32 <= len(remaining_header):
        descriptor = remaining_header[cursor : cursor + 32]
        if descriptor[0] == 0x0D:
            break
        name = descriptor[:11].split(b"\x00", 1)[0].decode(
            "ascii", errors="strict"
        )
        descriptors.append(
            {
                "name": name,
                "type": chr(descriptor[11]),
                "width": descriptor[16],
                "decimal_count": descriptor[17],
            }
        )
        cursor += 32
    if not descriptors or 1 + sum(item["width"] for item in descriptors) != record_length:
        raise ValueError("VILD DBF field widths do not match the record length")
    rows: list[dict[str, str]] = []
    deleted_record_count = 0
    for _ in range(record_count):
        raw = handle.read(record_length)
        if len(raw) != record_length:
            raise ValueError("VILD DBF record data are truncated")
        if raw[:1] == b"*":
            deleted_record_count += 1
            continue
        if raw[:1] != b" ":
            raise ValueError("VILD DBF record has an invalid deletion marker")
        row: dict[str, str] = {}
        offset = 1
        for descriptor in descriptors:
            width = descriptor["width"]
            row[descriptor["name"]] = raw[offset : offset + width].decode(
                encoding, errors="strict"
            ).strip()
            offset += width
        rows.append(row)
    return (
        {
            "version_byte": fixed[0],
            "language_driver_byte": fixed[29],
            "header_record_count": record_count,
            "active_record_count": len(rows),
            "deleted_record_count": deleted_record_count,
            "header_length": header_length,
            "record_length": record_length,
            "fields": descriptors,
        },
        rows,
    )


def _read_dbf_rows(handle: Any, encoding: str) -> Iterator[dict[str, str]]:
    _, rows = _read_dbf_table(handle, encoding)
    yield from rows


def _vild_dbf_profile(feed: dict[str, Any]) -> dict[str, Any]:
    contract = feed["schema_contract"]
    required = (
        "archive_member_count",
        "main_database_member_name",
        "main_database_uncompressed_bytes",
        "main_database_record_count",
        "storage_format",
        "dbf_version_byte",
        "dbf_language_driver_byte",
        "text_encoding",
        "required_field_descriptors",
        "location_number_field",
        "location_type_field",
        "version_record_first_name_field",
        "expected_version_record",
        "positive_successor_field",
        "negative_successor_field",
        "linear_reference_field",
        "table_identity_source",
        "observed_table_identity",
    )
    missing = [field for field in required if field not in contract]
    if missing:
        raise ValueError("VILD DBF profile is incomplete: " + ", ".join(missing))
    if contract["storage_format"] != "DBF":
        raise ValueError("VILD main database storage profile is not DBF")
    observed_identity = contract["observed_table_identity"]
    if (
        str(observed_identity.get("country_code")),
        str(observed_identity.get("table_number")),
        str(observed_identity.get("table_version")),
    ) != _expected_table_identity(feed):
        raise ValueError("frozen VILD archive identity differs from the configured table")
    return contract


def _validate_main_dbf_header(
    info: zipfile.ZipInfo, header: dict[str, Any], contract: dict[str, Any]
) -> None:
    if info.file_size != int(contract["main_database_uncompressed_bytes"]):
        raise ValueError("VILD main DBF uncompressed byte count changed")
    if header["version_byte"] != int(contract["dbf_version_byte"]):
        raise ValueError("VILD main DBF version byte changed")
    if header["language_driver_byte"] != int(contract["dbf_language_driver_byte"]):
        raise ValueError("VILD main DBF language-driver byte changed")
    if header["header_record_count"] != int(contract["main_database_record_count"]):
        raise ValueError("VILD main DBF record count changed")
    observed = {item["name"]: item for item in header["fields"]}
    for name, expected in contract["required_field_descriptors"].items():
        if name not in observed:
            raise ValueError(f"VILD main DBF lacks required field: {name}")
        actual = observed[name]
        if any(
            actual[key] != expected[key]
            for key in ("type", "width", "decimal_count")
        ):
            raise ValueError(f"VILD main DBF field descriptor changed: {name}")


def _rows_by_location_type(
    rows: Iterable[dict[str, str]], location_type_field: str
) -> dict[str, list[dict[str, str]]]:
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[row[location_type_field] or "<EMPTY>"].append(row)
    return grouped


def _validate_vild_version_record(
    rows: Sequence[dict[str, str]], contract: dict[str, Any]
) -> dict[str, str]:
    location_field = contract["location_number_field"]
    location_type_field = contract["location_type_field"]
    first_name_field = contract["version_record_first_name_field"]
    expected = contract["expected_version_record"]
    required_fields = {
        location_field,
        location_type_field,
        first_name_field,
        *expected["required_zero_fields"],
    }
    matches: list[dict[str, str]] = []
    for row in rows:
        missing = sorted(required_fields.difference(row))
        if missing:
            raise ValueError(
                "VILD version-record check lacks fields: " + ", ".join(missing)
            )
        if row[location_field] == expected["location_number"]:
            matches.append(row)
    if len(matches) != 1:
        raise ValueError("VILD main DBF does not contain one unique version record")
    record = matches[0]
    if record[location_type_field] != expected["location_type"]:
        raise ValueError("VILD version record has an unexpected location type")
    if record[first_name_field] != expected["first_name"]:
        raise ValueError("VILD version record differs from the configured table identity")
    if any(record[field] != "0" for field in expected["required_zero_fields"]):
        raise ValueError("VILD version record has a nonzero reference field")
    return {
        "location_number": record[location_field],
        "location_type": record[location_type_field],
        "first_name": record[first_name_field],
    }


def _compact_counter(counter: Counter[str], sample_limit: int = 25) -> dict[str, Any]:
    ordered = sorted(counter.items())
    return {
        "count": sum(counter.values()),
        "distinct_value_count": len(counter),
        "sample": dict(ordered[:sample_limit]),
        "sample_truncated": len(ordered) > sample_limit,
    }


def _summarize_vild_content(
    rows: Sequence[dict[str, str]], contract: dict[str, Any]
) -> dict[str, Any]:
    location_field = contract["location_number_field"]
    location_type_field = contract["location_type_field"]
    positive_field = contract["positive_successor_field"]
    negative_field = contract["negative_successor_field"]
    linear_field = contract["linear_reference_field"]
    required_fields = {
        location_field,
        location_type_field,
        positive_field,
        negative_field,
        linear_field,
    }
    for row in rows:
        missing = sorted(required_fields.difference(row))
        if missing:
            raise ValueError("VILD main DBF row lacks fields: " + ", ".join(missing))

    version_record = _validate_vild_version_record(rows, contract)
    grouped = _rows_by_location_type(rows, location_type_field)
    location_counts = Counter(row[location_field] for row in rows if row[location_field])
    duplicate_locations = sorted(
        location for location, count in location_counts.items() if count > 1
    )
    location_types_by_number: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        if row[location_field]:
            location_types_by_number[row[location_field]].add(
                row[location_type_field] or "<EMPTY>"
            )

    successor_summary: dict[str, Any] = {}
    for direction, field in (("positive", positive_field), ("negative", negative_field)):
        by_type: dict[str, Any] = {}
        for location_type, type_rows in sorted(grouped.items()):
            values = [row[field] for row in type_rows]
            target_types: Counter[str] = Counter()
            unresolved = Counter(
                value
                for value in values
                if value not in {"", "0"} and value not in location_types_by_number
            )
            for value in values:
                if value in {"", "0"}:
                    continue
                for target_type in location_types_by_number.get(value, set()):
                    target_types[target_type] += 1
            by_type[location_type] = {
                "row_count": len(type_rows),
                "blank_count": values.count(""),
                "zero_count": values.count("0"),
                "resolves_to_any_location_count": sum(
                    value not in {"", "0"} and value in location_types_by_number
                    for value in values
                ),
                "target_location_type_counts": dict(sorted(target_types.items())),
                "unresolved_nonblank_nonzero": _compact_counter(unresolved),
            }
        successor_summary[direction] = {"field": field, "by_location_type": by_type}

    linear_summary: dict[str, Any] = {}
    for location_type, type_rows in sorted(grouped.items()):
        values = [row[linear_field] for row in type_rows]
        target_types: Counter[str] = Counter()
        unresolved = Counter()
        for value in values:
            if value in {"", "0"}:
                continue
            if value in location_types_by_number:
                for target_type in location_types_by_number[value]:
                    target_types[target_type] += 1
            else:
                unresolved[value] += 1
        linear_summary[location_type] = {
            "row_count": len(type_rows),
            "blank_count": values.count(""),
            "zero_count": values.count("0"),
            "resolves_to_any_location_count": sum(
                value not in {"", "0"} and value in location_types_by_number
                for value in values
            ),
            "target_location_type_counts": dict(sorted(target_types.items())),
            "unresolved": _compact_counter(unresolved),
        }

    return {
        "active_row_count": len(rows),
        "version_record": version_record,
        "loc_type_distribution": {
            location_type: len(type_rows)
            for location_type, type_rows in sorted(grouped.items())
        },
        "location_numbers": {
            "blank_count": sum(not row[location_field] for row in rows),
            "unique_nonblank_count": len(location_counts),
            "duplicate_value_count": len(duplicate_locations),
            "duplicate_value_sample": duplicate_locations[:25],
            "duplicate_value_sample_truncated": len(duplicate_locations) > 25,
            "zero_is_a_location_number": "0" in location_counts,
        },
        "successors": successor_summary,
        "linear_reference": {"field": linear_field, "by_location_type": linear_summary},
        "point_row_selection_status": "REQUIRES_REVIEW_OF_LOC_TYPE_SEMANTICS",
    }


def inspect_vild_archive_schema(
    path: Path, feed: dict[str, Any]
) -> dict[str, Any]:
    """Fully inspect the frozen main DBF without reading dynamic products."""

    contract = _vild_dbf_profile(feed)
    member_name = contract["main_database_member_name"]
    with zipfile.ZipFile(path) as archive:
        infos = [info for info in archive.infolist() if not info.is_dir()]
        if len(infos) != int(contract["archive_member_count"]):
            raise ValueError("VILD ZIP member count changed")
        matches = [info for info in infos if info.filename == member_name]
        if len(matches) != 1:
            raise ValueError("VILD main database member is not unique")
        main_info = matches[0]
        with archive.open(main_info) as handle:
            header, rows = _read_dbf_table(handle, contract["text_encoding"])
        _validate_main_dbf_header(main_info, header, contract)

        auxiliary: list[dict[str, Any]] = []
        for info in infos:
            if Path(info.filename).name.casefold() != "vild_point.dbf":
                continue
            with archive.open(info) as handle:
                auxiliary_header, _ = _read_dbf_table(
                    handle, contract["text_encoding"]
                )
            auxiliary.append(
                {
                    "member_name": info.filename,
                    "record_count": auxiliary_header["header_record_count"],
                    "field_names": [
                        item["name"] for item in auxiliary_header["fields"]
                    ],
                    "role": contract["auxiliary_vild_point_dbf_role"],
                }
            )
    return {
        "status": "VILD_DBF_CONTENT_PREFLIGHT_COMPLETE",
        "archive_format": "ZIP",
        "archive_member_count": len(infos),
        "main_database": {
            "member_name": main_info.filename,
            "uncompressed_bytes": main_info.file_size,
            "header": header,
            "table_identity": contract["observed_table_identity"],
        },
        "content": _summarize_vild_content(rows, contract),
        "auxiliary_vild_point_databases": auxiliary,
        "traffic_values_read": False,
    }


def _frozen_vild_contract(feed: dict[str, Any]) -> dict[str, Any]:
    contract = _vild_dbf_profile(feed)
    if contract.get("status") != "FROZEN_DBF_v0.3":
        raise VildSchemaPreflightRequired(
            contract.get("required_preflight_observations", [])
        )
    required = (
        "selected_location_types",
        "excluded_floating_point_location_types",
        "null_successor_values",
        "require_nonempty_linear_reference_for_selected_rows",
        "invalid_linear_reference_values_for_selected_rows",
        "required_linear_reference_target_type_prefix",
    )
    missing = [field for field in required if field not in contract]
    if missing:
        raise ValueError("frozen VILD content contract is incomplete: " + ", ".join(missing))
    if not contract["selected_location_types"]:
        raise ValueError("frozen VILD contract selects no location type")
    selected = set(contract["selected_location_types"])
    excluded = set(contract["excluded_floating_point_location_types"])
    if selected.intersection(excluded):
        raise ValueError("frozen VILD selected and excluded point types overlap")
    return contract


def _validate_vild_point_type_contract(
    rows: Sequence[dict[str, str]], contract: dict[str, Any]
) -> None:
    field = contract["location_type_field"]
    observed = {row[field] for row in rows if row[field].startswith("P")}
    expected = set(contract["selected_location_types"]).union(
        contract["excluded_floating_point_location_types"]
    )
    if observed != expected:
        raise ValueError("VILD point-location types differ from the reviewed table")


def _normalize_successor(value: str, null_values: set[str]) -> str | None:
    stripped = value.strip()
    return None if stripped in null_values else stripped


def _build_vild_graph(
    rows: Iterable[dict[str, str]],
    *,
    location_field: str,
    location_type_field: str,
    selected_location_types: Iterable[str],
    positive_field: str,
    negative_field: str,
    linear_reference_field: str,
    null_successor_values: Iterable[str],
    require_nonempty_linear_reference: bool,
    invalid_linear_reference_values: Iterable[str],
    required_linear_reference_target_type_prefix: str,
    table_identity: tuple[str, str, str],
) -> dict[str, Any]:
    nulls = {str(value) for value in null_successor_values}
    invalid_linear_references = {
        str(value) for value in invalid_linear_reference_values
    }
    selected_types = {str(value) for value in selected_location_types}
    row_list = list(rows)
    nodes: dict[str, dict[str, Any]] = {}
    required_fields = {
        location_field,
        location_type_field,
        positive_field,
        negative_field,
        linear_reference_field,
    }
    locations: dict[str, str] = {}
    for row in row_list:
        missing_fields = sorted(required_fields.difference(row))
        if missing_fields:
            raise ValueError(
                "VILD main DBF row lacks frozen fields: "
                + ", ".join(missing_fields)
            )
        location = row[location_field].strip()
        if not location:
            raise ValueError("VILD row has no location number")
        if location in locations:
            raise ValueError(f"VILD location number is not unique: {location}")
        locations[location] = row[location_type_field].strip()

    for row in row_list:
        if row[location_type_field] not in selected_types:
            continue
        location = row[location_field].strip()
        linear_reference = row[linear_reference_field].strip()
        if (
            require_nonempty_linear_reference
            and linear_reference in invalid_linear_references
        ):
            raise ValueError(f"VILD location {location} has no linear reference")
        if linear_reference not in invalid_linear_references:
            target_type = locations.get(linear_reference)
            if target_type is None:
                raise ValueError(
                    f"VILD location {location} has an unresolved linear reference"
                )
            if not target_type.startswith(required_linear_reference_target_type_prefix):
                raise ValueError(
                    f"VILD location {location} linear reference does not target a line"
                )
        nodes[location] = {
            "positive": _normalize_successor(row[positive_field], nulls),
            "negative": _normalize_successor(row[negative_field], nulls),
            "linear_reference": linear_reference or None,
            "location_type": row[location_type_field],
        }
    for location, node in nodes.items():
        for direction in ("positive", "negative"):
            successor = node[direction]
            if successor is not None and successor not in nodes:
                raise ValueError(
                    f"VILD {direction} successor {successor} from {location} is absent"
                )
    return {
        "table_identity": table_identity,
        "location_count": len(nodes),
        "selected_location_types": sorted(selected_types),
        "_nodes": nodes,
    }


def _parse_vild_archive(path: Path, feed: dict[str, Any]) -> dict[str, Any]:
    contract = _frozen_vild_contract(feed)
    member_name = contract["main_database_member_name"]
    with zipfile.ZipFile(path) as archive:
        infos = [info for info in archive.infolist() if not info.is_dir()]
        if len(infos) != int(contract["archive_member_count"]):
            raise ValueError("VILD ZIP member count changed")
        matches = [info for info in infos if info.filename == member_name]
        if len(matches) != 1:
            raise ValueError("frozen VILD main database member is not unique")
        with archive.open(matches[0]) as raw:
            header, rows = _read_dbf_table(raw, contract["text_encoding"])
        _validate_main_dbf_header(matches[0], header, contract)
        _validate_vild_version_record(rows, contract)
        _validate_vild_point_type_contract(rows, contract)
        graph = _build_vild_graph(
            rows,
            location_field=contract["location_number_field"],
            location_type_field=contract["location_type_field"],
            selected_location_types=contract["selected_location_types"],
            positive_field=contract["positive_successor_field"],
            negative_field=contract["negative_successor_field"],
            linear_reference_field=contract["linear_reference_field"],
            null_successor_values=contract["null_successor_values"],
            require_nonempty_linear_reference=bool(
                contract["require_nonempty_linear_reference_for_selected_rows"]
            ),
            invalid_linear_reference_values=contract[
                "invalid_linear_reference_values_for_selected_rows"
            ],
            required_linear_reference_target_type_prefix=contract[
                "required_linear_reference_target_type_prefix"
            ],
            table_identity=_expected_table_identity(feed),
        )
    graph["archive_member_name"] = member_name
    graph["schema_status"] = contract["status"]
    return graph


def _event_version_rank(record: dict[str, Any]) -> tuple[int, datetime]:
    raw_version = str(record["record_version"])
    version = int(raw_version) if raw_version.isdigit() else -1
    return version, v02._parse_utc(record["record_version_time_utc"])


def _parse_events(path: Path, schema_contract: dict[str, Any]) -> dict[str, Any]:
    schema = v02._validate_v3_product_schema(path, schema_contract)
    with gzip.open(path, "rb") as handle:
        root = ET.parse(handle).getroot()
    publication_values = _texts(root, "publicationTime")
    if len(publication_values) != 1:
        raise ValueError("current event product must have one publication time")

    type_counts: Counter[str] = Counter()
    latest: dict[tuple[str, str], dict[str, Any]] = {}
    total_records = 0
    situations = [item for item in root.iter() if _local_name(item.tag) == "situation"]
    for situation in situations:
        situation_id = situation.attrib.get("id")
        if not situation_id:
            continue
        for element in situation.iter():
            if _local_name(element.tag) != "situationRecord":
                continue
            total_records += 1
            record_type = element.attrib.get(XSI_TYPE, "").split(":")[-1]
            type_counts[record_type] += 1
            record_id = element.attrib.get("id")
            version_time = v02._first_text(element, "situationRecordVersionTime")
            if record_id is None or version_time is None:
                continue
            references = _parse_alertc_references(element)
            record = {
                "situation_id": situation_id,
                "situation_record_id": record_id,
                "record_version": element.attrib.get("version", ""),
                "record_type": record_type,
                "record_subtype": (
                    v02._first_text(element, "accidentType")
                    or v02._first_text(element, "vehicleObstructionType")
                    or v02._first_text(element, "obstructionType")
                ),
                "record_creation_time_utc": v02._first_text(
                    element, "situationRecordCreationTime"
                ),
                "record_version_time_utc": version_time,
                "overall_start_time_utc": v02._first_text(element, "overallStartTime"),
                "overall_end_time_utc": v02._first_text(element, "overallEndTime"),
                "probability_of_occurrence": v02._first_text(
                    element, "probabilityOfOccurrence"
                ),
                "safety_related_message": v02._first_text(
                    element, "safetyRelatedMessage"
                ),
                "validity_status": v02._first_text(element, "validityStatus"),
                "latitudes": _texts(element, "latitude"),
                "longitudes": _texts(element, "longitude"),
                "bearing_degrees": v02._float_or_none(
                    _one_text(element, "bearing")
                ),
                "alertc_references": references,
            }
            key = (situation_id, record_id)
            previous = latest.get(key)
            if previous is None or _event_version_rank(record) > _event_version_rank(
                previous
            ):
                latest[key] = record
    return {
        "schema": schema,
        "publication_time_utc": v02._parse_utc(publication_values[0]).isoformat(),
        "situation_count": len(situations),
        "situation_record_count": total_records,
        "unique_latest_record_count": len(latest),
        "record_type_counts": dict(sorted(type_counts.items())),
        "_records": list(latest.values()),
    }


def _episode_key(
    selected_event: dict[str, Any], fields: Sequence[str]
) -> dict[str, str]:
    key: dict[str, str] = {}
    for field in fields:
        value = selected_event.get(field)
        if value is None:
            raise ValueError(f"selected event has no episode-key field: {field}")
        if field.endswith("_time_utc"):
            key[field] = v02._parse_utc(str(value)).isoformat()
        else:
            key[field] = str(value)
    return key


def _episode_key_token(key: dict[str, str]) -> str:
    return v02._compact_json(key)


def _select_event_then_deduplicate(
    records: Iterable[dict[str, Any]],
    anchor: datetime,
    window_end: datetime,
    selection_rule: dict[str, Any],
    sequence_rule: dict[str, Any],
    prior_episode_keys: Iterable[dict[str, str]],
) -> dict[str, Any]:
    selected, eligible_count = v02._select_event(
        records, anchor, selection_rule, window_end
    )
    if selected is None:
        return {
            "status": sequence_rule["duplicate_only_status"],
            "eligible_event_count": eligible_count,
            "selected_event": None,
            "selected_event_episode_key": None,
            "selected_event_is_prior_episode": False,
        }
    key = _episode_key(selected, sequence_rule["event_episode_key_fields"])
    prior_tokens = {
        _episode_key_token(_episode_key(item, sequence_rule["event_episode_key_fields"]))
        for item in prior_episode_keys
    }
    duplicate = _episode_key_token(key) in prior_tokens
    return {
        "status": (
            sequence_rule["duplicate_only_status"] if duplicate else "EVENT_SELECTED"
        ),
        "eligible_event_count": eligible_count,
        "selected_event": selected,
        "selected_event_episode_key": key,
        "selected_event_is_prior_episode": duplicate,
    }


def _effective_directions(reference: dict[str, Any]) -> list[str]:
    coded = reference["direction_coded"]
    affected = reference.get("affected_direction")
    if affected == "aligned":
        return [coded]
    return []


def _effective_bearing(reference: dict[str, Any], direction: str) -> float:
    location = reference.get("location_group")
    if location is None:
        raise ValueError("event Alert-C reference is not grouped with coordinates")
    if direction != reference["direction_coded"]:
        raise ValueError("ordered positioning cannot reverse a coded Alert-C reference")
    return float(location["bearing_degrees"])


def _position_key(position: dict[str, Any]) -> tuple[str, float]:
    return str(position["specific_location"]), float(position["offset_metres"])


def _directed_node_path(
    graph: dict[str, Any], start: str, target: str, direction: str
) -> list[str] | None:
    nodes = graph["_nodes"]
    if start not in nodes or target not in nodes:
        return None
    path = [start]
    seen = {start}
    while path[-1] != target:
        successor = nodes[path[-1]][direction]
        if successor is None or successor in seen:
            return None
        path.append(successor)
        seen.add(successor)
    return path


def _position_relation(
    graph: dict[str, Any],
    first: dict[str, Any],
    second: dict[str, Any],
    direction: str,
) -> dict[str, Any]:
    first_location, first_offset = _position_key(first)
    second_location, second_offset = _position_key(second)
    if first_location == second_location:
        if first_offset > second_offset:
            return {"relation": "upstream", "hops": 0, "node_path": [first_location]}
        if first_offset < second_offset:
            return {"relation": "downstream", "hops": 0, "node_path": [first_location]}
        return {"relation": "same", "hops": 0, "node_path": [first_location]}
    forward = _directed_node_path(graph, first_location, second_location, direction)
    reverse = _directed_node_path(graph, second_location, first_location, direction)
    if forward is not None and reverse is None:
        return {"relation": "upstream", "hops": len(forward) - 1, "node_path": forward}
    if reverse is not None and forward is None:
        return {"relation": "downstream", "hops": len(reverse) - 1, "node_path": reverse}
    return {"relation": "not_unique", "hops": None, "node_path": None}


def _event_boundaries(
    reference: dict[str, Any], direction: str, graph: dict[str, Any]
) -> dict[str, Any] | None:
    if reference["method"] == "AlertCMethod4Point":
        return {"upstream": reference["primary"], "downstream": reference["primary"]}
    primary = reference["primary"]
    secondary = reference["secondary"]
    if direction != reference["direction_coded"]:
        return None
    upstream, downstream = secondary, primary
    relation = _position_relation(graph, upstream, downstream, direction)
    if relation["relation"] != "upstream":
        return None
    return {"upstream": upstream, "downstream": downstream}


def _compact_reference(reference: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "method",
        "country_code",
        "table_number",
        "table_version",
        "direction_coded",
        "affected_direction",
        "primary",
        "secondary",
        "itinerary_index",
    )
    return {key: reference[key] for key in keys if key in reference}


def _compact_site(site: dict[str, Any]) -> dict[str, Any]:
    return {
        "measurement_site_id": site["measurement_site_id"],
        "site_version": site.get("site_version"),
        "latitude": site["latitude"],
        "longitude": site["longitude"],
        "distance_metres": site["distance_metres"],
        "measurement_side": site["measurement_side"],
        "direction_degrees": site["direction_degrees"],
        "direction_difference_degrees": site["direction_difference_degrees"],
        "alertc_reference": _compact_reference(site["alertc_reference"]),
    }


def _path_audit(graph: dict[str, Any], node_path: list[str]) -> dict[str, Any]:
    references = [graph["_nodes"][node]["linear_reference"] for node in node_path]
    compact_sequence: list[str] = []
    for reference in references:
        if not compact_sequence or compact_sequence[-1] != reference:
            compact_sequence.append(reference)
    return {
        "directed_hops": len(node_path) - 1,
        "linear_reference_sequence": compact_sequence,
    }


def _select_directed_site_pair(
    event: dict[str, Any],
    mapped_candidates: Iterable[dict[str, Any]],
    graph: dict[str, Any],
    event_reference_rule: dict[str, Any],
    linkage_rule: dict[str, Any],
) -> dict[str, Any]:
    references = [
        item
        for item in event.get("alertc_references", [])
        if item.get("_valid") is True
        and item["method"] in set(event_reference_rule["supported_methods"])
        and item.get("location_group") is not None
        and "affected_direction" in item
    ]
    if len(references) != 1:
        return {"status": "SELECTED_EVENT_NO_UNIQUE_SUPPORTED_ALERTC_REFERENCE"}
    event_reference = references[0]
    if _table_identity(event_reference) != tuple(graph["table_identity"]):
        return {"status": "SELECTED_EVENT_ALERTC_TABLE_IDENTITY_MISMATCH"}
    if event_reference.get("affected_direction") != event_reference_rule[
        "ordered_positioning_supported_affected_direction"
    ]:
        return {
            "status": event_reference_rule["unsupported_reverse_position_status"],
            "affected_direction": event_reference.get("affected_direction"),
        }
    directions = _effective_directions(event_reference)
    if not directions:
        return {"status": "SELECTED_EVENT_NO_UNIQUE_SUPPORTED_ALERTC_REFERENCE"}

    radius = float(linkage_rule["maximum_event_site_distance_metres"])
    direction_limit = float(
        linkage_rule["maximum_circular_event_measurement_side_difference_degrees"]
    )
    event_location = event_reference["location_group"]
    ranked: list[dict[str, Any]] = []
    for site in mapped_candidates:
        candidate = dict(site)
        candidate["distance_metres"] = v02._haversine_metres(
            event_location["latitude"],
            event_location["longitude"],
            site["latitude"],
            site["longitude"],
        )
        ranked.append(candidate)
    identity_matches = [
        site
        for site in ranked
        if _table_identity(site["alertc_reference"]) == _table_identity(event_reference)
    ]
    within_radius = [site for site in identity_matches if site["distance_metres"] <= radius]
    if not within_radius:
        return {
            "status": "SELECTED_EVENT_NO_MAPPED_SITE_WITHIN_RADIUS",
            "mapped_site_count_within_radius": 0,
        }

    direction_compatible_count = 0
    topologically_connected_count = 0
    distinct_position_pair_seen = False
    bracket_pair_seen = False
    pair_candidates: list[dict[str, Any]] = []
    successful_directions: set[str] = set()
    for direction in directions:
        bearing = _effective_bearing(event_reference, direction)
        compatible: list[dict[str, Any]] = []
        for site in within_radius:
            if site["alertc_reference"]["direction_coded"] != direction:
                continue
            difference = v02._circular_difference_degrees(
                bearing, float(site["direction_degrees"])
            )
            if difference > direction_limit:
                continue
            candidate = dict(site)
            candidate["direction_difference_degrees"] = difference
            compatible.append(candidate)
        direction_compatible_count += len(compatible)
        boundaries = _event_boundaries(event_reference, direction, graph)
        if boundaries is None:
            continue
        upstream_sites: list[tuple[dict[str, Any], dict[str, Any]]] = []
        downstream_sites: list[tuple[dict[str, Any], dict[str, Any]]] = []
        connected_positions: set[tuple[str, float]] = set()
        for site in compatible:
            position = site["alertc_reference"]["primary"]
            upstream_relation = _position_relation(
                graph, position, boundaries["upstream"], direction
            )
            downstream_relation = _position_relation(
                graph, position, boundaries["downstream"], direction
            )
            connected = (
                upstream_relation["relation"] != "not_unique"
                or downstream_relation["relation"] != "not_unique"
            )
            topologically_connected_count += int(connected)
            if connected:
                connected_positions.add(_position_key(position))
            if upstream_relation["relation"] == "upstream":
                upstream_sites.append((site, upstream_relation))
            if downstream_relation["relation"] == "downstream":
                downstream_sites.append((site, downstream_relation))
        if len(connected_positions) >= 2:
            distinct_position_pair_seen = True
        for upstream_site, upstream_relation in upstream_sites:
            for downstream_site, downstream_relation in downstream_sites:
                if upstream_site["measurement_site_id"] == downstream_site[
                    "measurement_site_id"
                ]:
                    continue
                if _position_key(upstream_site["alertc_reference"]["primary"]) == _position_key(
                    downstream_site["alertc_reference"]["primary"]
                ):
                    continue
                between = _position_relation(
                    graph,
                    upstream_site["alertc_reference"]["primary"],
                    downstream_site["alertc_reference"]["primary"],
                    direction,
                )
                if between["relation"] != "upstream":
                    continue
                bracket_pair_seen = True
                rank = (
                    int(upstream_relation["hops"]) + int(downstream_relation["hops"]),
                    max(upstream_site["distance_metres"], downstream_site["distance_metres"]),
                    upstream_site["distance_metres"] + downstream_site["distance_metres"],
                    upstream_site["measurement_site_id"],
                    downstream_site["measurement_site_id"],
                )
                pair_candidates.append(
                    {
                        "rank": rank,
                        "direction": direction,
                        "effective_bearing_degrees": bearing,
                        "upstream_site": upstream_site,
                        "downstream_site": downstream_site,
                        "upstream_relation": upstream_relation,
                        "downstream_relation": downstream_relation,
                        "between_relation": between,
                    }
                )
                successful_directions.add(direction)

    if direction_compatible_count == 0:
        return {
            "status": "SELECTED_EVENT_NO_DIRECTION_COMPATIBLE_MAPPED_SITES",
            "mapped_site_count_within_radius": len(within_radius),
            "direction_compatible_site_count": 0,
        }
    if topologically_connected_count == 0:
        return {"status": "SELECTED_EVENT_NO_UNIQUE_DIRECTED_VILD_PATH"}
    if not distinct_position_pair_seen:
        return {"status": "SELECTED_EVENT_NO_DISTINCT_TOPOLOGICAL_SITE_PAIR"}
    if not bracket_pair_seen or not pair_candidates:
        return {"status": "SELECTED_EVENT_NOT_BRACKETED_BY_MAPPED_SITE_PAIR"}
    if len(successful_directions) != 1:
        return {"status": "SELECTED_EVENT_NO_UNIQUE_DIRECTED_VILD_PATH"}

    selected = min(pair_candidates, key=lambda item: item["rank"])
    upstream_path = selected["upstream_relation"]["node_path"]
    downstream_path = selected["downstream_relation"]["node_path"]
    return {
        "status": "DIRECTED_EVENT_SITE_PAIR_FROZEN_TRAFFIC_VALUES_NOT_READ",
        "mapped_site_count_within_radius": len(within_radius),
        "direction_compatible_site_count": direction_compatible_count,
        "effective_vild_direction": selected["direction"],
        "effective_event_bearing_degrees": selected["effective_bearing_degrees"],
        "event_alertc_reference": _compact_reference(event_reference),
        "upstream_site": _compact_site(selected["upstream_site"]),
        "downstream_site": _compact_site(selected["downstream_site"]),
        "upstream_path_audit": _path_audit(graph, upstream_path),
        "downstream_path_audit": _path_audit(graph, downstream_path),
        "selected_pair_rank": list(selected["rank"]),
        "traffic_values_read": False,
    }


def _validate_sequence_config(config: dict[str, Any]) -> list[dict[str, Any]]:
    sequence = config["snapshot_sequence"]
    slots = sequence["slots"]
    if not slots:
        raise ValueError("snapshot sequence has no slots")
    identifiers = [slot["slot_id"] for slot in slots]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("snapshot slot identifiers are not unique")
    timestamps = [v02._parse_utc(slot["scheduled_at_utc"]) for slot in slots]
    if timestamps != sorted(timestamps):
        raise ValueError("snapshot slots are not chronological")
    cadence = float(sequence["cadence_seconds"])
    if any(
        (second - first).total_seconds() != cadence
        for first, second in zip(timestamps, timestamps[1:])
    ):
        raise ValueError("snapshot slots do not follow the frozen cadence")
    vild_feed = config["feeds"]["vild_topology"]
    active_from = date.fromisoformat(vild_feed["official_active_from_date"])
    active_through = date.fromisoformat(vild_feed["official_active_through_date"])
    if active_from > active_through or any(
        not active_from <= timestamp.date() <= active_through
        for timestamp in timestamps
    ):
        raise ValueError("snapshot slot lies outside the official VILD table activity dates")
    required_true = (
        "select_event_before_episode_deduplication",
        "duplicate_selected_event_does_not_trigger_runner_up_selection",
        "continue_after_first_success",
        "stop_only_after_all_planned_slots_are_resolved",
        "technical_retry_must_reuse_the_same_slot",
        "missed_slots_are_not_replaced",
        "additional_slots_are_forbidden",
    )
    if any(sequence.get(field) is not True for field in required_true):
        raise ValueError("snapshot sequence weakens a frozen prospective rule")
    maximum_attempts = sequence.get("maximum_technical_attempts_per_slot")
    if (
        isinstance(maximum_attempts, bool)
        or not isinstance(maximum_attempts, int)
        or maximum_attempts < 1
    ):
        raise ValueError("snapshot sequence has an invalid technical-attempt limit")
    retry_interval = float(sequence.get("technical_retry_interval_seconds", 0))
    maximum_lateness = float(sequence["maximum_slot_start_lateness_seconds"])
    if retry_interval <= 0 or retry_interval > maximum_lateness:
        raise ValueError("snapshot sequence has an invalid technical-retry interval")
    retryable_statuses = sequence.get("retryable_technical_statuses")
    technical_statuses = set(config["decision_rule"]["technical_statuses"])
    if (
        not isinstance(retryable_statuses, list)
        or not retryable_statuses
        or not set(retryable_statuses).issubset(technical_statuses)
    ):
        raise ValueError("snapshot sequence has invalid retryable technical statuses")
    if config["execution_policy"]["traffic_value_access"] != "FORBIDDEN_IN_V0.3":
        raise ValueError("v0.3 must forbid traffic-value access")
    if config["directed_linkage"]["traffic_value_reader_is_absent_from_v0.3"] is not True:
        raise ValueError("v0.3 declares an unexpected traffic-value reader")
    return slots


def _validate_prior_summaries(
    config: dict[str, Any],
    slot_id: str,
    prior_summaries: Sequence[dict[str, Any]],
) -> list[dict[str, str]]:
    slots = _validate_sequence_config(config)
    slot_ids = [slot["slot_id"] for slot in slots]
    if slot_id not in slot_ids:
        raise ValueError("requested slot is outside the frozen sequence")
    position = slot_ids.index(slot_id)
    expected = slot_ids[:position]
    observed = [str(item.get("slot_id")) for item in prior_summaries]
    if observed != expected:
        raise ValueError("prior summaries do not resolve exactly the preceding slots")
    decision = config["decision_rule"]
    resolved_statuses = {
        decision["successful_metadata_status"],
        *decision["scientific_negative_statuses"],
        *decision["resolved_without_snapshot_statuses"],
    }
    key_fields = set(config["snapshot_sequence"]["event_episode_key_fields"])
    prior_keys: list[dict[str, str]] = []
    for expected_slot, summary in zip(expected, prior_summaries):
        if summary.get("sequence_id") != config["snapshot_sequence"]["sequence_id"]:
            raise ValueError(f"prior summary {expected_slot} has another sequence id")
        if summary.get("status") not in resolved_statuses:
            raise ValueError(f"prior slot {expected_slot} is not resolved")
        key = summary.get("selected_event_episode_key")
        if key is not None:
            if not isinstance(key, dict) or set(key) != key_fields:
                raise ValueError(f"prior slot {expected_slot} has an invalid episode key")
            if any(value is None or str(value) == "" for value in key.values()):
                raise ValueError(f"prior slot {expected_slot} has an empty episode key field")
            prior_keys.append({str(field): str(value) for field, value in key.items()})
    return prior_keys


def _slot_window_status(
    config: dict[str, Any], slot_id: str, observed_at: datetime
) -> dict[str, Any]:
    slot = next(
        item for item in config["snapshot_sequence"]["slots"] if item["slot_id"] == slot_id
    )
    scheduled = v02._parse_utc(slot["scheduled_at_utc"])
    lateness = (observed_at - scheduled).total_seconds()
    maximum = float(
        config["snapshot_sequence"]["maximum_slot_start_lateness_seconds"]
    )
    if lateness < 0.0:
        status = "SLOT_NOT_OPEN"
    elif lateness > maximum:
        status = "PLANNED_SLOT_MISSED"
    else:
        status = "OPEN"
    return {
        "status": status,
        "scheduled_at_utc": scheduled.isoformat(),
        "observed_at_utc": observed_at.isoformat(),
        "start_lateness_seconds": lateness,
        "maximum_start_lateness_seconds": maximum,
    }


def _feed(config: dict[str, Any], key: str) -> dict[str, Any]:
    return {"role": key, **config["feeds"][key]}


def _base_result(
    config: dict[str, Any], source_commit: str, slot_id: str, observed_at: datetime
) -> dict[str, Any]:
    return {
        "schema_version": config["schema_version"],
        "probe_id": config["probe_id"],
        "source_commit": source_commit,
        "sequence_id": config["snapshot_sequence"]["sequence_id"],
        "slot_id": slot_id,
        "observed_at_utc": observed_at.isoformat(),
        "host_environment": {
            "hostname": socket.gethostname(),
            "operating_system": platform.system(),
            "python_version": platform.python_version(),
        },
        "traffic_values_read": False,
    }


def _run_resolved_schema_slot(
    config: dict[str, Any],
    temporary_dir: Path,
    log_handle: Any,
    prior_episode_keys: Sequence[dict[str, str]],
) -> dict[str, Any]:
    receipts: list[dict[str, Any]] = []
    timeout = int(config["download"]["curl_timeout_seconds"])

    current_feed = _feed(config, "current_measurement_sites")
    current_path = temporary_dir / current_feed["temporary_filename"]
    receipt = v02._curl_fetch(current_feed, current_path, timeout)
    receipts.append(receipt)
    current = v02._parse_current_candidates(
        current_path,
        config["current_candidate_semantics"],
        current_feed["schema_contract"],
    )
    current_candidates = current.pop("_candidates")
    v02._log(
        log_handle,
        "CURRENT_CANDIDATE_UNIVERSE_FIXED",
        candidate_count=len(current_candidates),
    )

    legacy_feed = _feed(config, "legacy_measurement_site_table")
    legacy_path = temporary_dir / legacy_feed["temporary_filename"]
    receipt = v02._curl_fetch(legacy_feed, legacy_path, timeout)
    receipts.append(receipt)
    legacy = _parse_legacy_site_table(legacy_path, set(current_candidates))

    vild_feed = _feed(config, "vild_topology")
    vild_path = temporary_dir / vild_feed["temporary_filename"]
    receipt = v02._curl_fetch(vild_feed, vild_path, timeout)
    receipts.append(receipt)
    graph = _parse_vild_archive(vild_path, vild_feed)
    full_mapping = _build_full_candidate_mapping(
        current_candidates,
        current["publication_time_utc"],
        legacy,
        config["legacy_alertc_mapping"],
        tuple(graph["table_identity"]),
    )
    usable = full_mapping.pop("_usable_candidates")
    v02._log(
        log_handle,
        "FULL_ALERTC_CANDIDATE_MAPPING_FIXED",
        current_candidate_count=len(current_candidates),
        usable_candidate_count=len(usable),
    )
    common = {
        "feed_receipts": receipts,
        "current_site_product": current,
        "legacy_full_alertc_candidate_mapping": full_mapping,
        "vild_topology": {
            key: value for key, value in graph.items() if key != "_nodes"
        },
        "measurement_clock": None,
        "temporal_alignment": None,
        "event_product": None,
        "eligible_event_count": 0,
        "selected_event": None,
        "selected_event_episode_key": None,
        "directed_linkage": None,
    }
    if len(usable) < int(config["directed_linkage"]["required_site_count"]):
        return {
            **common,
            "status": "FULL_ALERTC_CANDIDATE_MAPPING_HAS_FEWER_THAN_TWO_USABLE_SITES",
        }
    if v02._parse_utc(full_mapping["source_product"]["publication_time_utc"]) > v02._parse_utc(
        current["publication_time_utc"]
    ):
        return {
            **common,
            "status": "TEMPORAL_ALIGNMENT_FAILURE",
            "temporal_alignment": {
                "aligned": False,
                "legacy_product_not_after_current_site_product": False,
            },
        }

    measurement_feed = _feed(config, "current_measurement_clock_only")
    measurement_path = temporary_dir / measurement_feed["temporary_filename"]
    receipt = v02._curl_fetch(measurement_feed, measurement_path, timeout)
    receipts.append(receipt)
    clock = v02._parse_measurement_clock(
        measurement_path, measurement_feed["schema_contract"]
    )
    common["measurement_clock"] = clock
    if clock["measurement_time_spread_seconds"] > float(
        config["temporal_alignment"]["maximum_measurement_product_clock_spread_seconds"]
    ):
        return {**common, "status": "TEMPORAL_ALIGNMENT_FAILURE"}
    temporal = v02._dynamic_clock_alignment(
        current["publication_time_utc"],
        full_mapping["source_product"]["publication_time_utc"],
        clock,
        config["temporal_alignment"],
    )
    common["temporal_alignment"] = temporal
    if not temporal["aligned"]:
        return {**common, "status": "TEMPORAL_ALIGNMENT_FAILURE"}

    event_feed = _feed(config, "current_events")
    event_path = temporary_dir / event_feed["temporary_filename"]
    receipt = v02._curl_fetch(event_feed, event_path, timeout)
    receipts.append(receipt)
    events = _parse_events(event_path, event_feed["schema_contract"])
    event_records = events.pop("_records")
    common["event_product"] = events
    event_alignment = v02._event_publication_alignment(
        events["publication_time_utc"],
        clock["maximum_measurement_time_utc"],
        config["temporal_alignment"],
    )
    common["event_publication_alignment"] = event_alignment
    if not event_alignment["aligned"]:
        return {**common, "status": "TEMPORAL_ALIGNMENT_FAILURE"}
    selection = _select_event_then_deduplicate(
        event_records,
        v02._parse_utc(clock["minimum_measurement_time_utc"]),
        v02._parse_utc(clock["maximum_measurement_time_utc"]),
        config["event_selection"],
        config["snapshot_sequence"],
        prior_episode_keys,
    )
    common.update(
        {
            "eligible_event_count": selection["eligible_event_count"],
            "selected_event": selection["selected_event"],
            "selected_event_episode_key": selection[
                "selected_event_episode_key"
            ],
            "selected_event_is_prior_episode": selection[
                "selected_event_is_prior_episode"
            ],
        }
    )
    if selection["status"] != "EVENT_SELECTED":
        return {**common, "status": selection["status"]}
    linkage = _select_directed_site_pair(
        selection["selected_event"],
        usable.values(),
        graph,
        config["event_alertc_reference"],
        config["directed_linkage"],
    )
    return {**common, "status": linkage["status"], "directed_linkage": linkage}


def run_probe(
    config: dict[str, Any],
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
    slot_id: str,
    prior_summaries: Sequence[dict[str, Any]] = (),
    *,
    observed_at: datetime | None = None,
) -> dict[str, Any]:
    v02._require_server_execution(config, server_execution_ack)
    observed_at = observed_at or datetime.now(timezone.utc)
    if observed_at.tzinfo is None:
        raise ValueError("observed_at must be timezone-aware")
    observed_at = observed_at.astimezone(timezone.utc)
    prior_episode_keys = _validate_prior_summaries(
        config, slot_id, prior_summaries
    )
    output_dir.mkdir(parents=True, exist_ok=False)
    summary_path = output_dir / "run-summary.json"
    log_path = output_dir / "run.log"
    result = _base_result(config, source_commit, slot_id, observed_at)
    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        v02._log(log_handle, "RUN_STARTED", probe_id=config["probe_id"], slot_id=slot_id)
        try:
            _frozen_vild_contract(config["feeds"]["vild_topology"])
            slot_window = _slot_window_status(config, slot_id, observed_at)
            result["slot_window"] = slot_window
            if slot_window["status"] == "SLOT_NOT_OPEN":
                result["status"] = "SLOT_NOT_OPEN"
            elif slot_window["status"] == "PLANNED_SLOT_MISSED":
                result["status"] = "PLANNED_SLOT_MISSED"
            else:
                with tempfile.TemporaryDirectory(prefix="ndw_metadata_v03_") as temporary:
                    evaluated = _run_resolved_schema_slot(
                        config, Path(temporary), log_handle, prior_episode_keys
                    )
                result.update(evaluated)
        except VildSchemaPreflightRequired as exc:
            result.update(
                {
                    "status": "VILD_SCHEMA_PREFLIGHT_REQUIRED",
                    "feed_receipts": [],
                    "required_preflight_observations": exc.required_observations,
                    "error": str(exc),
                }
            )
        except Exception as exc:
            result.update(
                {
                    "status": "TECHNICAL_FAILURE",
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                }
            )
        result["traffic_values_read"] = False
        result["claim_boundary"] = config["claim_boundary"]
        v02._write_json(summary_path, result)
        v02._log(log_handle, "FINAL", status=result["status"])
    return result


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run or schema-preflight the NDW metadata-only v0.3 sequence."
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--preflight-vild-archive", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--source-commit")
    parser.add_argument("--server-execution-ack")
    parser.add_argument("--slot-id")
    parser.add_argument("--prior-summary", type=Path, action="append", default=[])
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    if args.preflight_vild_archive is not None:
        try:
            v02._require_server_execution(config, args.server_execution_ack or "")
        except RuntimeError as exc:
            print(v02._compact_json({"status": "TECHNICAL_FAILURE", "error": str(exc)}))
            return 2
        print(
            v02._compact_json(
                inspect_vild_archive_schema(
                    args.preflight_vild_archive, config["feeds"]["vild_topology"]
                )
            )
        )
        return 0
    required = {
        "--output-dir": args.output_dir,
        "--source-commit": args.source_commit,
        "--server-execution-ack": args.server_execution_ack,
        "--slot-id": args.slot_id,
    }
    missing = [name for name, value in required.items() if value is None]
    if missing:
        print(v02._compact_json({"status": "TECHNICAL_FAILURE", "error": "missing " + ", ".join(missing)}))
        return 2
    prior = [json.loads(path.read_text(encoding="utf-8")) for path in args.prior_summary]
    try:
        result = run_probe(
            config,
            args.output_dir,
            args.source_commit,
            args.server_execution_ack,
            args.slot_id,
            prior,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        print(v02._compact_json({"status": "TECHNICAL_FAILURE", "error": str(exc)}))
        return 2
    print(v02._compact_json({"status": result["status"], "output_dir": str(args.output_dir)}))
    technical = set(config["decision_rule"]["technical_statuses"])
    return 2 if result["status"] in technical else 0


if __name__ == "__main__":
    raise SystemExit(main())
