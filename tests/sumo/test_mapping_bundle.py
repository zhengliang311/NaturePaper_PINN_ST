from __future__ import annotations

import copy
import hashlib
import json
import struct
from dataclasses import replace
from xml.etree import ElementTree

import pytest

from cascade_pinn.sumo.mapping_bundle import (
    BASELINE_PREIMAGE_FIELD_ORDER,
    BASELINE_STATE_BINDING_SCHEMA_VERSION,
    EVENT_LANE_IDS,
    MAPPING_NORMALIZATION,
    MAPPING_PREIMAGE_FIELD_ORDER,
    MAPPING_SCHEMA_VERSION,
    EventLaneBaselineRecord,
    MappingBaselineBundle,
    MovementViaRecord,
    build_mapping_baseline_bundle,
    derive_via_to_affected_lane_pairs,
    load_and_validate_mapping_baseline_bundle,
    validate_mapping_baseline_bundle,
)
from cascade_pinn.sumo.netconvert_validation import (
    NetconvertCompatibilityError,
)


MOVEMENTS = (
    ("U1_ST", "U1", "u_w", 1, "u_c", 1, 0),
    ("U1_DIV", "U1", "u_w", 0, "x1_down", 0, 1),
    ("U1_MERGE", "U1", "x1_up", 0, "u_c", 0, 2),
    ("L1_ST", "L1", "l_w", 0, "l_c", 0, 0),
    ("L1_DIV", "L1", "l_w", 1, "x1_up", 0, 1),
    ("L1_MERGE", "L1", "x1_down", 0, "l_c", 1, 2),
    ("U2_ST", "U2", "u_c", 1, "u_e", 0, 0),
    ("U2_DIV", "U2", "u_c", 0, "x2_down", 0, 1),
    ("U2_MERGE", "U2", "x2_up", 0, "u_e", 0, 2),
    ("L2_ST", "L2", "l_c", 0, "l_e", 0, 0),
    ("L2_DIV", "L2", "l_c", 1, "x2_up", 0, 1),
    ("L2_MERGE", "L2", "x2_down", 0, "l_e", 0, 2),
)
NODE_IDS = ("U0", "U1", "U2", "U3", "L0", "L1", "L2", "L3")
EDGE_IDS = (
    "u_w",
    "u_c",
    "u_e",
    "l_w",
    "l_c",
    "l_e",
    "x1_down",
    "x1_up",
    "x2_down",
    "x2_up",
)
TLS_IDS = ("U1", "L1", "U2", "L2")
VIA_BY_MOVEMENT = {
    "U1_ST": ":U1_2_0",
    "U1_DIV": ":U1_1_0",
    "U1_MERGE": ":U1_0_0",
    "L1_ST": ":L1_1_0",
    "L1_DIV": ":L1_2_0",
    "L1_MERGE": ":L1_0_0",
    "U2_ST": ":U2_2_0",
    "U2_DIV": ":U2_1_0",
    "U2_MERGE": ":U2_0_0",
    "L2_ST": ":L2_1_0",
    "L2_DIV": ":L2_2_0",
    "L2_MERGE": ":L2_0_0",
}
PHASES = (
    ("28", "GGr", "CORRIDOR_GREEN"),
    ("3", "yyr", "CORRIDOR_YELLOW"),
    ("2", "rrr", "ALL_RED_1"),
    ("22", "rrG", "CONNECTOR_GREEN"),
    ("3", "rry", "CONNECTOR_YELLOW"),
    ("2", "rrr", "ALL_RED_2"),
)


def _canonical(payload: object) -> bytes:
    return (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _synthetic_compiled_network() -> bytes:
    root = ElementTree.Element("net")
    lane_counts = {
        "u_w": 2,
        "u_c": 2,
        "u_e": 1,
        "l_w": 2,
        "l_c": 2,
        "l_e": 1,
        "x1_down": 1,
        "x1_up": 1,
        "x2_down": 1,
        "x2_up": 1,
    }
    for edge_id in EDGE_IDS:
        edge = ElementTree.SubElement(root, "edge", {"id": edge_id})
        for lane_index in range(lane_counts[edge_id]):
            ElementTree.SubElement(
                edge,
                "lane",
                {"id": f"{edge_id}_{lane_index}"},
            )
    for node_id in NODE_IDS:
        attributes = {"id": node_id}
        if node_id in TLS_IDS:
            attributes["intLanes"] = " ".join(
                f":{node_id}_{index}_0" for index in range(3)
            )
        junction = ElementTree.SubElement(root, "junction", attributes)
        if node_id in TLS_IDS:
            for index in range(3):
                ElementTree.SubElement(
                    junction,
                    "request",
                    {"index": str(index), "response": "000", "foes": "000"},
                )
    for (
        movement_id,
        tls_id,
        source,
        source_lane,
        target,
        target_lane,
        link_index,
    ) in MOVEMENTS:
        ElementTree.SubElement(
            root,
            "connection",
            {
                "from": source,
                "to": target,
                "fromLane": str(source_lane),
                "toLane": str(target_lane),
                "tl": tls_id,
                "linkIndex": str(link_index),
                "via": VIA_BY_MOVEMENT[movement_id],
            },
        )
    offsets = {"U1": "0", "L1": "15", "U2": "30", "L2": "45"}
    for tls_id in TLS_IDS:
        for program_id in ("OFFSET_0", "OFFSET_STAGGERED"):
            logic = ElementTree.SubElement(
                root,
                "tlLogic",
                {
                    "id": tls_id,
                    "programID": program_id,
                    "offset": "0" if program_id == "OFFSET_0" else offsets[tls_id],
                    "type": "static",
                },
            )
            for duration, state, name in PHASES:
                ElementTree.SubElement(
                    logic,
                    "phase",
                    {"duration": duration, "state": state, "name": name},
                )
    return ElementTree.tostring(root, encoding="utf-8")


def _baselines() -> tuple[EventLaneBaselineRecord, ...]:
    return (
        EventLaneBaselineRecord(
            "u_c_1",
            ("passenger",),
            (),
            13.89,
        ),
        EventLaneBaselineRecord(
            "u_c_0",
            (),
            ("truck",),
            12.5,
        ),
    )


def _bundle(
    *,
    network_xml: bytes | None = None,
    baselines: tuple[EventLaneBaselineRecord, ...] | None = None,
) -> MappingBaselineBundle:
    return build_mapping_baseline_bundle(
        compiled_network_xml=(
            _synthetic_compiled_network()
            if network_xml is None
            else network_xml
        ),
        netconvert_version="1.25.0",
        event_lane_baseline_records=(
            _baselines() if baselines is None else baselines
        ),
    )


def _rehash_artifact(payload: dict[str, object]) -> bytes:
    mapping_preimage = {
        key: payload[key] for key in MAPPING_PREIMAGE_FIELD_ORDER
    }
    baseline_preimage = {
        key: payload[key] for key in BASELINE_PREIMAGE_FIELD_ORDER
    }
    payload["mapping_bundle_sha256"] = hashlib.sha256(
        _canonical(mapping_preimage)
    ).hexdigest()
    payload["baseline_state_sha256"] = hashlib.sha256(
        _canonical(baseline_preimage)
    ).hexdigest()
    return _canonical(payload)


def _mutated_network(attribute: str, value: str) -> bytes:
    root = ElementTree.fromstring(_synthetic_compiled_network())
    row = next(
        connection
        for connection in root.findall("connection")
        if connection.attrib["tl"] == "U1"
        and connection.attrib["linkIndex"] == "0"
    )
    row.attrib[attribute] = value
    return ElementTree.tostring(root, encoding="utf-8")


def test_builds_complete_deterministic_canonical_bundle() -> None:
    first = _bundle()
    second = _bundle(baselines=tuple(reversed(_baselines())))

    assert first.canonical_json_bytes() == second.canonical_json_bytes()
    assert first.event_lane_baseline_records == second.event_lane_baseline_records
    assert tuple(row.lane_id for row in first.event_lane_baseline_records) == (
        EVENT_LANE_IDS
    )
    assert len(first.verified_full_12_movement_via_records) == 12
    assert len(first.derived_via_to_affected_lane_pairs) == 3
    assert len(first.road_lane_model_to_sumo_mapping_records) == 40
    encoded = first.canonical_json_bytes()
    assert encoded.endswith(b"\n")
    assert b"\r" not in encoded
    assert not encoded.startswith(b"\xef\xbb\xbf")
    assert json.loads(encoded) == first.artifact_payload()
    assert first.artifact_sha256 == hashlib.sha256(encoded).hexdigest()


def test_hashes_are_recomputed_from_full_canonical_preimages() -> None:
    bundle = _bundle()
    assert bundle.mapping_bundle_sha256 == hashlib.sha256(
        _canonical(bundle.mapping_preimage_payload())
    ).hexdigest()
    assert bundle.baseline_state_sha256 == hashlib.sha256(
        _canonical(bundle.baseline_preimage_payload())
    ).hexdigest()
    assert "event_lane_baseline_records" not in bundle.mapping_preimage_payload()
    assert "event_lane_baseline_records" in bundle.baseline_preimage_payload()
    assert bundle.artifact_payload()["baseline_state_binding_schema_version"] == (
        BASELINE_STATE_BINDING_SCHEMA_VERSION
    )
    assert bundle.artifact_payload()["mapping_schema_version"] == (
        MAPPING_SCHEMA_VERSION
    )
    assert bundle.artifact_payload()["mapping_normalization"] == (
        MAPPING_NORMALIZATION
    )


def test_exact_via_pairs_are_derived_from_verified_entry_movements() -> None:
    bundle = _bundle()
    actual = [
        (
            row.severity_id,
            row.entry_movement_id,
            row.exact_via_lane_id,
            row.affected_lane_id,
        )
        for row in bundle.derived_via_to_affected_lane_pairs
    ]
    assert actual == [
        ("FULL_TWO_OF_TWO_LANES", "U1_MERGE", ":U1_0_0", "u_c_0"),
        ("FULL_TWO_OF_TWO_LANES", "U1_ST", ":U1_2_0", "u_c_1"),
        ("PARTIAL_ONE_OF_TWO_LANES", "U1_ST", ":U1_2_0", "u_c_1"),
    ]


def test_model_to_sumo_mapping_covers_upper_and_lower_semantics() -> None:
    rows = {
        (row.mapping_domain, row.model_identifier): row.sumo_identifier
        for row in _bundle().road_lane_model_to_sumo_mapping_records
    }
    assert rows[("road", "UPPER_CORRIDOR_EVENT_ROAD")] == "u_c"
    assert rows[("road", "LOWER_CORRIDOR_CENTRAL_ROAD")] == "l_c"
    assert rows[("lane", "UPPER_EVENT_STRAIGHT_LANE")] == "u_c_1"
    assert rows[("lane", "UPPER_EVENT_MERGE_DIVERSION_LANE")] == "u_c_0"
    assert rows[("lane", "LOWER_CENTRAL_STRAIGHT_LANE")] == "l_c_0"
    assert rows[("lane", "LOWER_CENTRAL_MERGE_DIVERSION_LANE")] == "l_c_1"
    assert rows[("movement", "U1_ST")] == "U1[0]"
    assert rows[("movement", "L2_MERGE")] == "L2[2]"
    assert rows[("tls", "UPPER_DOWNSTREAM_SIGNAL")] == "U2"
    assert rows[("tls", "LOWER_UPSTREAM_SIGNAL")] == "L1"


def test_model_mapping_rejects_unresolved_compiled_lane_id() -> None:
    root = ElementTree.fromstring(_synthetic_compiled_network())
    lane = next(
        row for row in root.findall("edge/lane") if row.attrib["id"] == "u_c_1"
    )
    lane.attrib["id"] = "u_c_9"
    network = ElementTree.tostring(root, encoding="utf-8")

    with pytest.raises(ValueError, match="exact compiled lanes"):
        _bundle(network_xml=network)

def test_baseline_binds_permissions_speed_and_binary64_values() -> None:
    rows = {
        row["lane_id"]: row
        for row in _bundle().artifact_payload()["event_lane_baseline_records"]
    }
    assert rows["u_c_0"]["allowed_classes"] == []
    assert rows["u_c_0"]["disallowed_classes"] == ["truck"]
    assert rows["u_c_0"]["max_speed_ieee754_hex"] == struct.pack(
        ">d", 12.5
    ).hex()
    assert rows["u_c_1"]["max_speed_ieee754_hex"] == struct.pack(
        ">d", 13.89
    ).hex()


@pytest.mark.parametrize("mode", ["missing", "duplicate", "extra"])
def test_compiled_network_rejects_missing_duplicate_or_extra_movement(
    mode: str,
) -> None:
    root = ElementTree.fromstring(_synthetic_compiled_network())
    first = root.findall("connection")[0]
    if mode == "missing":
        root.remove(first)
    elif mode == "duplicate":
        root.append(copy.deepcopy(first))
    else:
        extra = copy.deepcopy(first)
        extra.attrib["linkIndex"] = "9"
        root.append(extra)
    network = ElementTree.tostring(root, encoding="utf-8")

    with pytest.raises(NetconvertCompatibilityError):
        _bundle(network_xml=network)


@pytest.mark.parametrize(
    ("attribute", "value"),
    [
        ("via", ":U1_1_0"),
        ("fromLane", "0"),
        ("toLane", "0"),
        ("tl", "L1"),
        ("linkIndex", "1"),
    ],
)
def test_compiled_network_rejects_wrong_via_lane_tls_or_link(
    attribute: str,
    value: str,
) -> None:
    with pytest.raises(NetconvertCompatibilityError):
        _bundle(network_xml=_mutated_network(attribute, value))


def test_pair_derivation_rejects_missing_duplicate_extra_and_drift() -> None:
    records = _bundle().verified_full_12_movement_via_records
    with pytest.raises(ValueError, match="missing, duplicated, extra, or drifted"):
        derive_via_to_affected_lane_pairs(records[:-1])
    with pytest.raises(ValueError, match="missing, duplicated, extra, or drifted"):
        derive_via_to_affected_lane_pairs((*records, records[0]))
    drifted = replace(records[0], exact_via_lane_id=":forged_0")
    with pytest.raises(ValueError, match="missing, duplicated, extra, or drifted"):
        derive_via_to_affected_lane_pairs((drifted, *records[1:]))


@pytest.mark.parametrize(
    "speed",
    [
        float("nan"),
        float("inf"),
        0.0,
        -1.0,
    ],
)
def test_nonfinite_or_nonpositive_speed_is_rejected(speed: float) -> None:
    with pytest.raises(ValueError, match="finite and strictly positive"):
        EventLaneBaselineRecord(
            "u_c_0",
            ("passenger",),
            (),
            speed,
        )

def test_invalid_permission_or_lane_baseline_is_rejected() -> None:
    with pytest.raises(ValueError, match="effectively allow passenger"):
        EventLaneBaselineRecord(
            "u_c_0",
            (),
            ("passenger",),
            13.89,
        )
    with pytest.raises(ValueError, match="duplicates"):
        EventLaneBaselineRecord(
            "u_c_0",
            ("passenger", "passenger"),
            (),
            13.89,
        )
    wrong_lane = replace(_baselines()[0], lane_id="u_w_0")
    with pytest.raises(ValueError, match="exactly event lanes"):
        _bundle(baselines=(wrong_lane, _baselines()[1]))


def test_artifact_round_trip_requires_independent_network_and_baseline() -> None:
    network = _synthetic_compiled_network()
    baseline = _baselines()
    bundle = _bundle(network_xml=network, baselines=baseline)
    loaded = load_and_validate_mapping_baseline_bundle(
        bundle.canonical_json_bytes(),
        compiled_network_xml=network,
        netconvert_version="1.25.0",
        expected_event_lane_baseline_records=baseline,
    )
    validated = validate_mapping_baseline_bundle(
        bundle,
        compiled_network_xml=network,
        netconvert_version="1.25.0",
        expected_event_lane_baseline_records=baseline,
    )
    assert loaded.canonical_json_bytes() == bundle.canonical_json_bytes()
    assert validated.canonical_json_bytes() == bundle.canonical_json_bytes()


@pytest.mark.parametrize(
    "field",
    [
        "compiled_network_sha256",
        "verified_full_12_movement_via_records",
        "road_lane_model_to_sumo_mapping_records",
        "event_lane_baseline_records",
        "mapping_schema_version",
        "mapping_normalization",
    ],
)
def test_forged_and_fully_rehashed_artifact_is_rejected(field: str) -> None:
    bundle = _bundle()
    payload = copy.deepcopy(bundle.artifact_payload())
    if field == "compiled_network_sha256":
        payload[field] = "0" * 64
    elif field == "verified_full_12_movement_via_records":
        payload[field][0]["exact_via_lane_id"] = ":forged_0"
    elif field == "road_lane_model_to_sumo_mapping_records":
        payload[field][0]["sumo_identifier"] = "forged_lane"
    elif field == "event_lane_baseline_records":
        payload[field][0]["max_speed_mps"] = 0.5
        payload[field][0]["max_speed_ieee754_hex"] = struct.pack(">d", 0.5).hex()
    elif field == "mapping_schema_version":
        payload[field] = "T2-MAPPING-BINDING-v9.9.9"
    else:
        payload[field] = "forged_normalization"
    forged = _rehash_artifact(payload)

    with pytest.raises(ValueError, match="forged, or mismatched"):
        load_and_validate_mapping_baseline_bundle(
            forged,
            compiled_network_xml=_synthetic_compiled_network(),
            netconvert_version="1.25.0",
            expected_event_lane_baseline_records=_baselines(),
        )


def test_object_validation_recomputes_instead_of_trusting_cached_fields() -> None:
    bundle = _bundle()
    object.__setattr__(bundle, "compiled_network_sha256", "0" * 64)
    with pytest.raises(ValueError, match="does not match concrete material"):
        validate_mapping_baseline_bundle(
            bundle,
            compiled_network_xml=_synthetic_compiled_network(),
            netconvert_version="1.25.0",
            expected_event_lane_baseline_records=_baselines(),
        )


@pytest.mark.parametrize(
    "artifact_transform",
    [
        lambda value: b"\xef\xbb\xbf" + value,
        lambda value: value.replace(b"\n", b"\r\n"),
        lambda value: value + b"\n",
        lambda value: value[:-1],
    ],
)
def test_artifact_loader_rejects_noncanonical_encoding(
    artifact_transform,
) -> None:
    artifact = artifact_transform(_bundle().canonical_json_bytes())
    with pytest.raises(ValueError):
        load_and_validate_mapping_baseline_bundle(
            artifact,
            compiled_network_xml=_synthetic_compiled_network(),
            netconvert_version="1.25.0",
            expected_event_lane_baseline_records=_baselines(),
        )


def test_exact_record_types_are_required() -> None:
    records = _bundle().verified_full_12_movement_via_records
    with pytest.raises(TypeError, match="exact tuple"):
        derive_via_to_affected_lane_pairs(list(records))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="exact EventLaneBaselineRecord"):
        build_mapping_baseline_bundle(
            compiled_network_xml=_synthetic_compiled_network(),
            netconvert_version="1.25.0",
            event_lane_baseline_records=(object(),),  # type: ignore[arg-type]
        )
