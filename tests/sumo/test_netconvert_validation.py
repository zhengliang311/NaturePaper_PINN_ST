from __future__ import annotations

import copy
import hashlib
import json
import shutil
from xml.etree import ElementTree

import pytest

from cascade_pinn.sumo.netconvert_validation import (
    CHECK_ID,
    NETCONVERT_ARGUMENTS,
    NetconvertCompatibilityError,
    canonical_report_json,
    run_local_netconvert_validation,
    validate_compiled_network_xml,
    verify_compiled_network_report_hashes,
)
from cascade_pinn.sumo.toy_assets import MANIFEST_NAME, original_two_corridor_asset_bytes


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
STAGGERED_OFFSETS = {"U1": "0", "L1": "15", "U2": "30", "L2": "45"}
PHASES = (
    ("28", "GGr", "CORRIDOR_GREEN"),
    ("3", "yyr", "CORRIDOR_YELLOW"),
    ("2", "rrr", "ALL_RED_1"),
    ("22", "rrG", "CONNECTOR_GREEN"),
    ("3", "rry", "CONNECTOR_YELLOW"),
    ("2", "rrr", "ALL_RED_2"),
)


def _synthetic_compiled_network() -> bytes:
    root = ElementTree.Element("net")
    for edge_id in EDGE_IDS:
        ElementTree.SubElement(root, "edge", {"id": edge_id})
    for node_id in NODE_IDS:
        junction_attributes = {"id": node_id}
        if node_id in TLS_IDS:
            junction_attributes["intLanes"] = " ".join(
                f":{node_id}_{index}_0" for index in range(3)
            )
        junction = ElementTree.SubElement(root, "junction", junction_attributes)
        if node_id in TLS_IDS:
            for index in range(3):
                ElementTree.SubElement(
                    junction,
                    "request",
                    {"index": str(index), "response": "000", "foes": "000"},
                )
    for movement_id, tls_id, source, source_lane, target, target_lane, link_index in MOVEMENTS:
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
    for tls_id in TLS_IDS:
        for program_id in ("OFFSET_0", "OFFSET_STAGGERED"):
            logic = ElementTree.SubElement(
                root,
                "tlLogic",
                {
                    "id": tls_id,
                    "programID": program_id,
                    "offset": (
                        "0"
                        if program_id == "OFFSET_0"
                        else STAGGERED_OFFSETS[tls_id]
                    ),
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


def test_frozen_plain_xml_uses_the_mixed_lane_geometry() -> None:
    manifest = json.loads(original_two_corridor_asset_bytes()[MANIFEST_NAME])
    actual = {
        (
            row["movement_id"],
            row["tls_id"],
            row["from_lane"],
            row["to_lane"],
            row["link_index"],
        )
        for row in manifest["movement_bindings"]
    }
    expected = {
        (movement_id, tls_id, f"{source}_{source_lane}", f"{target}_{target_lane}", link_index)
        for movement_id, tls_id, source, source_lane, target, target_lane, link_index in MOVEMENTS
    }

    assert actual == expected
    assert ("U1_ST", "U1", "u_w_1", "u_c_1", 0) in actual
    assert ("U1_MERGE", "U1", "x1_up_0", "u_c_0", 2) in actual
    assert ("U2_ST", "U2", "u_c_1", "u_e_0", 0) in actual
    assert ("U2_DIV", "U2", "u_c_0", "x2_down_0", 1) in actual


def test_pure_parser_accepts_the_complete_frozen_structure() -> None:
    report = validate_compiled_network_xml(
        _synthetic_compiled_network(),
        netconvert_version="1.25.0",
    )

    assert report["check_id"] == CHECK_ID
    assert report["outcome"] == "PASS"
    assert report["counts"] == {
        "controlled_movements": 12,
        "directed_edges": 10,
        "nodes": 8,
        "tls": 4,
        "tls_programs": 8,
    }
    assert report["geometry_regression"]["u_c_1_chain"] == ["U1_ST", "U2_ST"]
    assert report["geometry_regression"]["u_c_0_chain"] == ["U1_MERGE", "U2_DIV"]
    assert report["foes_green_pair_checks"] == 8
    assert len(report["movement_bindings"]) == 12
    assert report["committed_via_lane_sets"] == {
        "PARTIAL_ONE_OF_TWO_LANES": [":U1_2_0"],
        "FULL_TWO_OF_TWO_LANES": [":U1_0_0", ":U1_2_0"],
    }


def test_foes_bit_order_is_rightmost_request_zero_and_fails_closed() -> None:
    root = ElementTree.fromstring(_synthetic_compiled_network())
    junction = next(
        row for row in root.findall("junction") if row.attrib["id"] == "U1"
    )
    request_two = next(
        row
        for row in junction.findall("request")
        if row.attrib["index"] == "2"
    )
    # TLS links (0, 1) map to requests (2, 1); the penultimate bit is request 1.
    request_two.attrib["foes"] = "010"

    with pytest.raises(NetconvertCompatibilityError) as caught:
        validate_compiled_network_xml(
            ElementTree.tostring(root, encoding="utf-8"),
            netconvert_version="1.25.0",
        )
    assert caught.value.code == "GREEN_FOE_CONFLICT"


def test_foes_decoder_uses_via_lane_not_tls_link_index() -> None:
    root = ElementTree.fromstring(_synthetic_compiled_network())
    junction = next(
        row for row in root.findall("junction") if row.attrib["id"] == "L2"
    )
    junction.attrib["intLanes"] = ":L2_2_0 :L2_0_0 :L2_1_0"

    report = validate_compiled_network_xml(
        ElementTree.tostring(root, encoding="utf-8"),
        netconvert_version="1.25.0",
    )

    decoder = report["junction_conflict_decoder"]["L2"]
    assert decoder["link_index_to_request_index"] == [2, 0, 1]


def test_parser_rejects_exact_via_lane_drift() -> None:
    root = ElementTree.fromstring(_synthetic_compiled_network())
    connection = next(
        row
        for row in root.findall("connection")
        if row.attrib["tl"] == "U1" and row.attrib["linkIndex"] == "0"
    )
    connection.attrib["via"] = ":U1_1_0"

    with pytest.raises(NetconvertCompatibilityError) as caught:
        validate_compiled_network_xml(
            ElementTree.tostring(root, encoding="utf-8"),
            netconvert_version="1.25.0",
        )
    assert caught.value.code == "EXACT_VIA_LANE_MISMATCH"


def test_parser_rejects_tls_offset_or_phase_role_drift() -> None:
    root = ElementTree.fromstring(_synthetic_compiled_network())
    logic = next(
        row
        for row in root.findall("tlLogic")
        if row.attrib["id"] == "L1"
        and row.attrib["programID"] == "OFFSET_STAGGERED"
    )
    logic.attrib["offset"] = "16"
    with pytest.raises(NetconvertCompatibilityError) as caught:
        validate_compiled_network_xml(
            ElementTree.tostring(root, encoding="utf-8"),
            netconvert_version="1.25.0",
        )
    assert caught.value.code == "TLS_OFFSET_MISMATCH"

    root = ElementTree.fromstring(_synthetic_compiled_network())
    phase = root.find("tlLogic/phase")
    assert phase is not None
    phase.attrib["name"] = "DRIFTED_ROLE"
    with pytest.raises(NetconvertCompatibilityError) as caught:
        validate_compiled_network_xml(
            ElementTree.tostring(root, encoding="utf-8"),
            netconvert_version="1.25.0",
        )
    assert caught.value.code == "TLS_PHASE_MISMATCH"


def test_parser_rejects_changed_lane_tls_or_link_index_binding() -> None:
    root = ElementTree.fromstring(_synthetic_compiled_network())
    connection = root.find("connection")
    assert connection is not None
    connection.attrib["fromLane"] = "0"

    with pytest.raises(NetconvertCompatibilityError) as caught:
        validate_compiled_network_xml(
            ElementTree.tostring(root, encoding="utf-8"),
            netconvert_version="1.25.0",
        )
    assert caught.value.code == "MOVEMENT_BINDING_MISMATCH"


def test_report_json_is_canonical_and_contains_no_host_metadata() -> None:
    network_xml = _synthetic_compiled_network()
    report = validate_compiled_network_xml(
        network_xml,
        netconvert_version="1.25.0",
    )
    encoded = canonical_report_json(report)
    text = encoded.decode("utf-8")

    assert encoded.endswith(b"\n")
    assert b"\r" not in encoded
    assert json.loads(encoded) == report
    assert "timestamp" not in text.lower()
    assert "started_at" not in text.lower()
    assert "ended_at" not in text.lower()
    assert "scientific_evidence" not in text
    assert "D:\\" not in text
    assert ":/" not in text
    assert report["invocation"]["argv"] == ["netconvert", *NETCONVERT_ARGUMENTS]
    assert verify_compiled_network_report_hashes(report, network_xml)

    tampered = copy.deepcopy(report)
    tampered["movement_bindings"][0]["via_lane"] = ":forged_0"
    tampered["movement_binding_sha256"] = hashlib.sha256(
        canonical_report_json(
            {"movement_bindings": tampered["movement_bindings"]}
        )
    ).hexdigest()
    assert not verify_compiled_network_report_hashes(tampered, network_xml)

    tampered = copy.deepcopy(report)
    tampered["compiled_network"]["sha256"] = "0" * 64
    assert not verify_compiled_network_report_hashes(tampered, network_xml)


def test_generated_header_time_and_path_do_not_change_semantic_report() -> None:
    network = _synthetic_compiled_network()
    first = (
        b'<?xml version="1.0" encoding="UTF-8"?>\n'
        b'<!-- generated on 2026-08-27 19:07:29; input=/tmp/run-a -->\n'
        + network
    )
    second = (
        b'<?xml version="1.0" encoding="UTF-8"?>\n'
        b'<!-- generated on 2026-08-27 19:07:47; input=/tmp/run-b -->\n'
        + network
    )

    assert first != second
    first_report = validate_compiled_network_xml(
        first,
        netconvert_version="1.18.0",
    )
    second_report = validate_compiled_network_xml(
        second,
        netconvert_version="1.18.0",
    )
    assert first_report == second_report
    assert verify_compiled_network_report_hashes(first_report, first)
    assert verify_compiled_network_report_hashes(second_report, second)

def test_report_encoding_rejects_nonfinite_values() -> None:
    report = validate_compiled_network_xml(
        _synthetic_compiled_network(),
        netconvert_version="1.25.0",
    )
    tampered = copy.deepcopy(report)
    tampered["nonfinite"] = float("nan")

    with pytest.raises(ValueError):
        canonical_report_json(tampered)


def test_local_netconvert_compiles_deterministically_and_passes_foes_audit() -> None:
    executable = shutil.which("netconvert")
    if executable is None:
        pytest.skip("local netconvert is unavailable; structural compiler check not executed")

    first = run_local_netconvert_validation(executable)
    second = run_local_netconvert_validation(executable)

    assert first == second
    assert first["outcome"] == "PASS"
    assert first["counts"]["controlled_movements"] == 12
    assert first["counts"]["tls"] == 4
    assert first["foes_green_pair_checks"] == 8
    assert first["compiled_network"]["byte_count"] > 0
    assert len(first["compiled_network"]["sha256"]) == 64
    assert len(first["movement_bindings"]) == 12
    assert first["committed_via_lane_sets"] == {
        "PARTIAL_ONE_OF_TWO_LANES": [":U1_2_0"],
        "FULL_TWO_OF_TWO_LANES": [":U1_0_0", ":U1_2_0"],
    }
    assert all(row["status"] == "PASS" for row in first["checks"])
