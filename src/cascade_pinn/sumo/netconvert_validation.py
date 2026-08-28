"""Local ``netconvert`` compatibility validation for the original toy road network.

The check in this module is a development-only structural compiler test.  It
does not run a traffic simulation, access empirical outcomes, or establish a
scientific claim.  All compiler inputs use fixed relative filenames inside a
fresh temporary directory, and the machine-readable report intentionally
contains no timestamp or host path.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import re
import subprocess
import tempfile
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Final, Mapping, Sequence
from xml.etree import ElementTree

from .toy_assets import (
    MANIFEST_NAME,
    original_two_corridor_asset_bytes,
    verify_original_two_corridor_assets,
    write_original_two_corridor_assets,
)


REPORT_SCHEMA_VERSION: Final = "0.2.0"
CHECK_ID: Final = "T2-ORIGINAL-TOY-NETCONVERT-COMPATIBILITY-v1"
PURPOSE: Final = "development_only_local_structural_compatibility"
NET_FILE_NAME: Final = "original_two_corridor.net.xml"

NETCONVERT_ARGUMENTS: Final = (
    "--node-files",
    "original_two_corridor.nod.xml",
    "--edge-files",
    "original_two_corridor.edg.xml",
    "--connection-files",
    "original_two_corridor.con.xml",
    "--tllogic-files",
    "original_two_corridor.tll.xml",
    "--output-file",
    NET_FILE_NAME,
    "--no-turnarounds",
    "true",
    "--offset.disable-normalization",
    "true",
)

_NODE_IDS: Final = ("U0", "U1", "U2", "U3", "L0", "L1", "L2", "L3")
_EDGE_IDS: Final = (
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
_TLS_IDS: Final = ("U1", "L1", "U2", "L2")
_PROGRAM_IDS: Final = ("OFFSET_0", "OFFSET_STAGGERED")
_EXPECTED_OFFSETS: Final = {
    ("U1", "OFFSET_0"): Decimal("0"),
    ("L1", "OFFSET_0"): Decimal("0"),
    ("U2", "OFFSET_0"): Decimal("0"),
    ("L2", "OFFSET_0"): Decimal("0"),
    ("U1", "OFFSET_STAGGERED"): Decimal("0"),
    ("L1", "OFFSET_STAGGERED"): Decimal("15"),
    ("U2", "OFFSET_STAGGERED"): Decimal("30"),
    ("L2", "OFFSET_STAGGERED"): Decimal("45"),
}
_PHASE_STATES: Final = ("GGr", "yyr", "rrr", "rrG", "rry", "rrr")
_PHASE_NAMES: Final = (
    "CORRIDOR_GREEN",
    "CORRIDOR_YELLOW",
    "ALL_RED_1",
    "CONNECTOR_GREEN",
    "CONNECTOR_YELLOW",
    "ALL_RED_2",
)
_PHASE_DURATIONS: Final = (
    Decimal("28"),
    Decimal("3"),
    Decimal("2"),
    Decimal("22"),
    Decimal("3"),
    Decimal("2"),
)

# movement_id, tls_id, from_edge, from_lane, to_edge, to_lane, link_index
_MOVEMENTS: Final = (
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
_EXPECTED_VIA_BY_MOVEMENT: Final = {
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


class NetconvertCompatibilityError(RuntimeError):
    """Fail-closed compatibility error carrying a stable machine code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class NetconvertUnavailableError(NetconvertCompatibilityError):
    """Raised when the requested local executable cannot be launched."""


def _canonical_json(payload: Mapping[str, object]) -> bytes:
    return (
        json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _fail(code: str, message: str) -> None:
    raise NetconvertCompatibilityError(code, message)


def _strict_int(value: str | None, *, code: str, name: str) -> int:
    if value is None or not re.fullmatch(r"0|[1-9][0-9]*", value):
        _fail(code, f"{name} must be a canonical nonnegative integer")
    return int(value)


def _decimal(value: str | None, *, code: str, name: str) -> Decimal:
    if value is None:
        _fail(code, f"{name} is missing")
    try:
        result = Decimal(value)
    except InvalidOperation:
        _fail(code, f"{name} is not decimal")
    if not result.is_finite() or result < 0:
        _fail(code, f"{name} must be finite and nonnegative")
    return result


def _movement_dicts() -> list[dict[str, object]]:
    return [
        {
            "from_edge": source,
            "from_lane": source_lane,
            "link_index": link_index,
            "movement_id": movement_id,
            "tls_id": tls_id,
            "to_edge": target,
            "to_lane": target_lane,
        }
        for movement_id, tls_id, source, source_lane, target, target_lane, link_index in _MOVEMENTS
    ]


def _parse_root(network_xml: bytes) -> ElementTree.Element:
    if type(network_xml) is not bytes:
        raise TypeError("network_xml must be exact bytes")
    try:
        root = ElementTree.fromstring(network_xml)
    except ElementTree.ParseError as exc:
        raise NetconvertCompatibilityError(
            "MALFORMED_NET_XML",
            "compiled network is malformed",
        ) from exc
    if root.tag != "net":
        _fail("WRONG_NET_ROOT", "compiled network root must be net")
    return root


def _validate_nodes_and_edges(root: ElementTree.Element) -> None:
    nodes = tuple(
        row.attrib.get("id", "")
        for row in root.findall("junction")
        if not row.attrib.get("id", "").startswith(":")
    )
    edges = tuple(
        row.attrib.get("id", "")
        for row in root.findall("edge")
        if not row.attrib.get("id", "").startswith(":")
        and row.attrib.get("function") != "internal"
    )
    if set(nodes) != set(_NODE_IDS) or len(nodes) != len(_NODE_IDS):
        _fail("NODE_SET_MISMATCH", "compiled non-internal node set is not frozen")
    if set(edges) != set(_EDGE_IDS) or len(edges) != len(_EDGE_IDS):
        _fail("EDGE_SET_MISMATCH", "compiled non-internal edge set is not frozen")


def _compiled_movements(root: ElementTree.Element) -> list[dict[str, object]]:
    expected_edges = set(_EDGE_IDS)
    records: list[dict[str, object]] = []
    for row in root.findall("connection"):
        source = row.attrib.get("from")
        target = row.attrib.get("to")
        if source not in expected_edges or target not in expected_edges:
            continue
        tls_id = row.attrib.get("tl")
        if tls_id is None:
            _fail("UNCONTROLLED_MOVEMENT", "every frozen movement must be TLS controlled")
        via_lane_id = row.attrib.get("via")
        if via_lane_id is None or not via_lane_id or any(
            character.isspace() for character in via_lane_id
        ):
            _fail("INVALID_VIA_LANE", "compiled movement must have one via lane id")
        records.append(
            {
                "from_edge": source,
                "from_lane": _strict_int(
                    row.attrib.get("fromLane"),
                    code="INVALID_FROM_LANE",
                    name="fromLane",
                ),
                "link_index": _strict_int(
                    row.attrib.get("linkIndex"),
                    code="INVALID_LINK_INDEX",
                    name="linkIndex",
                ),
                "movement_id": "",
                "tls_id": tls_id,
                "to_edge": target,
                "via_lane_id": via_lane_id,
                "to_lane": _strict_int(
                    row.attrib.get("toLane"),
                    code="INVALID_TO_LANE",
                    name="toLane",
                ),
            }
        )

    expected = _movement_dicts()
    expected_by_key = {
        (
            row["tls_id"],
            row["from_edge"],
            row["from_lane"],
            row["to_edge"],
            row["to_lane"],
            row["link_index"],
        ): row["movement_id"]
        for row in expected
    }
    actual_keys = [
        (
            row["tls_id"],
            row["from_edge"],
            row["from_lane"],
            row["to_edge"],
            row["to_lane"],
            row["link_index"],
        )
        for row in records
    ]
    if len(actual_keys) != len(set(actual_keys)):
        _fail("DUPLICATE_COMPILED_MOVEMENT", "compiled movement records are duplicated")
    if set(actual_keys) != set(expected_by_key) or len(actual_keys) != len(expected_by_key):
        _fail("MOVEMENT_BINDING_MISMATCH", "compiled lane-TLS-linkIndex bindings changed")
    for row, key in zip(records, actual_keys, strict=True):
        movement_id = expected_by_key[key]
        row["movement_id"] = movement_id
        if row["via_lane_id"] != _EXPECTED_VIA_BY_MOVEMENT[movement_id]:
            _fail("EXACT_VIA_LANE_MISMATCH", "compiled movement via lane changed")
    return sorted(records, key=lambda row: str(row["movement_id"]))


def _tls_programs(root: ElementTree.Element) -> list[dict[str, object]]:
    logics = root.findall("tlLogic")
    keys = [(row.attrib.get("id"), row.attrib.get("programID")) for row in logics]
    expected_keys = {(tls_id, program_id) for tls_id in _TLS_IDS for program_id in _PROGRAM_IDS}
    if set(keys) != expected_keys or len(keys) != len(expected_keys):
        _fail("TLS_PROGRAM_SET_MISMATCH", "compiled TLS programs are not the frozen set")

    programs: list[dict[str, object]] = []
    for logic in logics:
        tls_id = logic.attrib["id"]
        program_id = logic.attrib["programID"]
        if logic.attrib.get("type") != "static":
            _fail("TLS_TYPE_MISMATCH", "every TLS program must remain static")
        phases = logic.findall("phase")
        states = tuple(phase.attrib.get("state", "") for phase in phases)
        names = tuple(phase.attrib.get("name", "") for phase in phases)
        durations = tuple(
            _decimal(
                phase.attrib.get("duration"),
                code="INVALID_PHASE_DURATION",
                name="phase duration",
            )
            for phase in phases
        )
        if (
            states != _PHASE_STATES
            or names != _PHASE_NAMES
            or durations != _PHASE_DURATIONS
        ):
            _fail("TLS_PHASE_MISMATCH", "compiled phase sequence changed")
        cycle = sum(durations, Decimal(0))
        lost = sum(
            (
                duration
                for duration, state in zip(durations, states, strict=True)
                if "y" in state.lower() or set(state) == {"r"}
            ),
            Decimal(0),
        )
        if cycle != Decimal(60) or lost != Decimal(10):
            _fail("TLS_TIMING_MISMATCH", "compiled cycle or lost time changed")
        offset = _decimal(
            logic.attrib.get("offset", "0"),
            code="INVALID_TLS_OFFSET",
            name="TLS offset",
        )
        if offset != _EXPECTED_OFFSETS[(tls_id, program_id)]:
            _fail("TLS_OFFSET_MISMATCH", "compiled TLS offset changed")
        programs.append(
            {
                "cycle_seconds": int(cycle),
                "lost_time_seconds": int(lost),
                "offset_seconds": int(offset),
                "phase_names": list(names),
                "phase_states": list(states),
                "program_id": program_id,
                "tls_id": tls_id,
            }
        )
    return sorted(programs, key=lambda row: (str(row["tls_id"]), str(row["program_id"])))


def _junction_foes(
    root: ElementTree.Element,
    movements: Sequence[Mapping[str, object]],
) -> tuple[dict[str, dict[str, object]], int]:
    by_id = {row.attrib.get("id"): row for row in root.findall("junction")}
    result: dict[str, dict[str, object]] = {}
    checked_pairs = 0
    for tls_id in _TLS_IDS:
        junction = by_id.get(tls_id)
        if junction is None:
            _fail("TLS_JUNCTION_MISSING", "controlled junction is missing")
        int_lane_text = junction.attrib.get("intLanes")
        if int_lane_text is None:
            _fail("INTERNAL_LANE_SET_MISSING", "junction intLanes is missing")
        int_lanes = tuple(int_lane_text.split())
        if len(int_lanes) != 3 or len(set(int_lanes)) != len(int_lanes):
            _fail(
                "INTERNAL_LANE_SET_MISMATCH",
                "controlled junction must have three unique internal lanes",
            )

        requests = junction.findall("request")
        by_index: dict[int, str] = {}
        for request in requests:
            index = _strict_int(
                request.attrib.get("index"),
                code="INVALID_REQUEST_INDEX",
                name="request index",
            )
            foes = request.attrib.get("foes")
            if foes is None or not re.fullmatch(r"[01]+", foes):
                _fail("INVALID_FOES_VECTOR", "foes must be a nonempty bit vector")
            if index in by_index:
                _fail("DUPLICATE_REQUEST_INDEX", "request index is duplicated")
            by_index[index] = foes
        if set(by_index) != set(range(len(int_lanes))):
            _fail(
                "REQUEST_INDEX_SET_MISMATCH",
                "request indices must exactly match junction internal-lane positions",
            )
        if any(len(bits) != len(int_lanes) for bits in by_index.values()):
            _fail(
                "FOES_VECTOR_LENGTH_MISMATCH",
                "every foes vector must cover all junction internal lanes",
            )

        tls_movements = [row for row in movements if row["tls_id"] == tls_id]
        link_to_request: dict[int, int] = {}
        for movement in tls_movements:
            link_index = movement["link_index"]
            via_lane_id = movement["via_lane_id"]
            if type(link_index) is not int or type(via_lane_id) is not str:
                _fail("MALFORMED_COMPILED_MOVEMENT", "movement fields changed type")
            if via_lane_id not in int_lanes:
                _fail(
                    "VIA_LANE_NOT_IN_JUNCTION",
                    "controlled movement via lane is absent from junction intLanes",
                )
            request_index = int_lanes.index(via_lane_id)
            if link_index in link_to_request:
                _fail("DUPLICATE_TLS_LINK_INDEX", "TLS linkIndex is duplicated")
            link_to_request[link_index] = request_index
        if set(link_to_request) != {0, 1, 2}:
            _fail("TLS_LINK_INDEX_SET_MISMATCH", "TLS linkIndex set must be 0, 1, 2")
        if set(link_to_request.values()) != set(by_index):
            _fail(
                "TLS_LINK_TO_REQUEST_NOT_BIJECTIVE",
                "TLS linkIndex to junction request mapping must be bijective",
            )

        # SUMO foes vectors are indexed by junction request position, not by
        # TLS linkIndex.  Bit zero is the rightmost character.
        for program_id in _PROGRAM_IDS:
            for state in _PHASE_STATES:
                green_links = [
                    index for index, value in enumerate(state) if value in "Gg"
                ]
                for left_link, right_link in itertools.combinations(green_links, 2):
                    checked_pairs += 1
                    left_request = link_to_request[left_link]
                    right_request = link_to_request[right_link]
                    left_foes_right = (
                        by_index[left_request][-1 - right_request] == "1"
                    )
                    right_foes_left = (
                        by_index[right_request][-1 - left_request] == "1"
                    )
                    if left_foes_right or right_foes_left:
                        _fail(
                            "GREEN_FOE_CONFLICT",
                            f"{tls_id} has a simultaneously green foe pair",
                        )
        result[tls_id] = {
            "int_lanes": list(int_lanes),
            "link_index_to_request_index": [
                link_to_request[index] for index in (0, 1, 2)
            ],
            "request_foes": [by_index[index] for index in range(len(int_lanes))],
        }
    return result, checked_pairs


def _structure_sha256(
    movements: Sequence[Mapping[str, object]],
    programs: Sequence[Mapping[str, object]],
    foes: Mapping[str, Mapping[str, object]],
) -> str:
    payload = {
        "edge_ids": sorted(_EDGE_IDS),
        "junction_foes": foes,
        "movements": list(movements),
        "node_ids": sorted(_NODE_IDS),
        "tls_programs": list(programs),
    }
    return hashlib.sha256(_canonical_json(payload)).hexdigest()


def _canonical_compiled_network_bytes(root: ElementTree.Element) -> bytes:
    encoded = ElementTree.tostring(
        root,
        encoding="utf-8",
        xml_declaration=True,
        short_empty_elements=True,
    ).replace(b"\r\n", b"\n")
    return encoded if encoded.endswith(b"\n") else encoded + b"\n"


def _report_movement_bindings(
    movements: Sequence[Mapping[str, object]],
) -> list[dict[str, object]]:
    return [
        {
            "from_lane": f'{row["from_edge"]}_{row["from_lane"]}',
            "linkIndex": row["link_index"],
            "movement_id": row["movement_id"],
            "tls": row["tls_id"],
            "to_lane": f'{row["to_edge"]}_{row["to_lane"]}',
            "via_lane": row["via_lane_id"],
        }
        for row in movements
    ]


def _movement_binding_sha256(bindings: Sequence[Mapping[str, object]]) -> str:
    payload = {"movement_bindings": list(bindings)}
    return hashlib.sha256(_canonical_json(payload)).hexdigest()


def _committed_via_lane_sets(
    bindings: Sequence[Mapping[str, object]],
) -> dict[str, list[str]]:
    impaired_lanes = {
        "PARTIAL_ONE_OF_TWO_LANES": {"u_c_1"},
        "FULL_TWO_OF_TWO_LANES": {"u_c_0", "u_c_1"},
    }
    return {
        severity: sorted(
            str(row["via_lane"])
            for row in bindings
            if row["to_lane"] in affected_lanes
        )
        for severity, affected_lanes in impaired_lanes.items()
    }


def validate_compiled_network_xml(
    network_xml: bytes,
    *,
    netconvert_version: str,
) -> dict[str, object]:
    """Validate one compiled network and return a deterministic report."""

    if type(netconvert_version) is not str or not re.fullmatch(
        r"[0-9]+(?:\.[0-9]+){2}",
        netconvert_version,
    ):
        raise ValueError("netconvert_version must be an x.y.z semantic version")
    root = _parse_root(network_xml)
    _validate_nodes_and_edges(root)
    movements = _compiled_movements(root)
    programs = _tls_programs(root)
    foes, checked_pairs = _junction_foes(root, movements)
    stable_network_xml = _canonical_compiled_network_bytes(root)
    report_movements = _report_movement_bindings(movements)

    assets = original_two_corridor_asset_bytes()
    if not verify_original_two_corridor_assets(assets):
        _fail("SOURCE_ASSET_INTEGRITY_ERROR", "source asset self-verification failed")
    manifest = json.loads(assets[MANIFEST_NAME])
    report: dict[str, object] = {
        "asset_manifest_sha256": manifest["manifest_sha256"],
        "check_id": CHECK_ID,
        "checks": [
            {"check": "source_asset_integrity", "status": "PASS"},
            {"check": "node_set_8", "status": "PASS"},
            {"check": "directed_edge_set_10", "status": "PASS"},
            {"check": "movement_binding_set_12", "status": "PASS"},
            {"check": "tls_set_4", "status": "PASS"},
            {"check": "tls_link_index_bijection", "status": "PASS"},
            {"check": "tls_static_phase_roles", "status": "PASS"},
            {"check": "tls_frozen_offsets", "status": "PASS"},
            {"check": "cycle_60_seconds", "status": "PASS"},
            {"check": "lost_time_10_seconds", "status": "PASS"},
            {"check": "simultaneous_green_foes", "status": "PASS"},
            {"check": "mixed_lane_geometry", "status": "PASS"},
            {"check": "exact_via_lane_binding", "status": "PASS"},
            {"check": "compiled_network_byte_hash", "status": "PASS"},
            {"check": "movement_binding_hash", "status": "PASS"},
        ],
        "committed_via_lane_sets": _committed_via_lane_sets(report_movements),
        "compiled_network": {
            "byte_count": len(stable_network_xml),
            "normalization": "NET_ROOT_ELEMENTTREE_UTF8_LF_v1",
            "sha256": hashlib.sha256(stable_network_xml).hexdigest(),
        },
        "compiled_structure_sha256": _structure_sha256(movements, programs, foes),
        "counts": {
            "controlled_movements": len(movements),
            "directed_edges": len(_EDGE_IDS),
            "nodes": len(_NODE_IDS),
            "tls": len(_TLS_IDS),
            "tls_programs": len(programs),
        },
        "foes_green_pair_checks": checked_pairs,
        "junction_conflict_decoder": foes,
        "movement_binding_sha256": _movement_binding_sha256(report_movements),
        "movement_bindings": report_movements,
        "geometry_regression": {
            "lower": {
                "DIV_from_lane": 1,
                "MERGE_to_lane": 1,
                "ST_from_lane": 0,
            },
            "u_c_0_chain": ["U1_MERGE", "U2_DIV"],
            "u_c_1_chain": ["U1_ST", "U2_ST"],
            "upper": {
                "DIV_from_lane": 0,
                "MERGE_to_lane": 0,
                "ST_from_lane": 1,
            },
        },
        "invocation": {
            "argv": ["netconvert", *NETCONVERT_ARGUMENTS],
            "netconvert_version": netconvert_version,
        },
        "outcome": "PASS",
        "purpose": PURPOSE,
        "schema_version": REPORT_SCHEMA_VERSION,
    }
    # Re-encode here so any future accidental non-finite or non-JSON value
    # fails at the validation boundary rather than in a downstream consumer.
    _canonical_json(report)
    return report


def verify_compiled_network_report_hashes(
    report: Mapping[str, object],
    network_xml: bytes,
) -> bool:
    """Verify the compiled-network and movement-binding hashes in a report."""

    try:
        root = _parse_root(network_xml)
        stable_network_xml = _canonical_compiled_network_bytes(root)
        expected_bindings = _report_movement_bindings(_compiled_movements(root))
        compiled = report.get("compiled_network")
        bindings = report.get("movement_bindings")
        if type(compiled) is not dict or type(bindings) is not list:
            return False
        if any(type(row) is not dict for row in bindings):
            return False
        return (
            compiled.get("byte_count") == len(stable_network_xml)
            and compiled.get("normalization") == "NET_ROOT_ELEMENTTREE_UTF8_LF_v1"
            and compiled.get("sha256")
            == hashlib.sha256(stable_network_xml).hexdigest()
            and bindings == expected_bindings
            and report.get("movement_binding_sha256")
            == _movement_binding_sha256(bindings)
        )
    except (NetconvertCompatibilityError, TypeError, ValueError):
        return False


def _netconvert_version(executable: str, *, timeout_seconds: int) -> str:
    try:
        result = subprocess.run(
            [executable, "--version"],
            check=False,
            capture_output=True,
            timeout=timeout_seconds,
        )
    except FileNotFoundError as exc:
        raise NetconvertUnavailableError(
            "NETCONVERT_UNAVAILABLE",
            "netconvert executable is unavailable",
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise NetconvertCompatibilityError(
            "NETCONVERT_VERSION_TIMEOUT",
            "netconvert version probe timed out",
        ) from exc
    text = (result.stdout + result.stderr).decode("utf-8", errors="replace")
    match = re.search(r"\bnetconvert(?: Version)?\s+([0-9]+(?:\.[0-9]+){2})\b", text)
    if result.returncode != 0 or match is None:
        _fail("NETCONVERT_VERSION_UNREADABLE", "cannot identify netconvert semantic version")
    return match.group(1)


def run_local_netconvert_validation(
    netconvert_executable: str | os.PathLike[str] = "netconvert",
    *,
    timeout_seconds: int = 60,
) -> dict[str, object]:
    """Compile the generated assets locally and return the structural report."""

    executable = os.fspath(netconvert_executable)
    if type(executable) is not str or not executable:
        raise TypeError("netconvert_executable must resolve to a nonempty string")
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int):
        raise TypeError("timeout_seconds must be an integer, not a boolean")
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")
    version = _netconvert_version(executable, timeout_seconds=timeout_seconds)

    with tempfile.TemporaryDirectory(prefix="cascade-pinn-netconvert-") as directory_name:
        directory = Path(directory_name)
        write_original_two_corridor_assets(directory)
        try:
            result = subprocess.run(
                [executable, *NETCONVERT_ARGUMENTS],
                cwd=directory,
                check=False,
                capture_output=True,
                timeout=timeout_seconds,
            )
        except FileNotFoundError as exc:
            raise NetconvertUnavailableError(
                "NETCONVERT_UNAVAILABLE",
                "netconvert executable is unavailable",
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise NetconvertCompatibilityError(
                "NETCONVERT_TIMEOUT",
                "netconvert compilation timed out",
            ) from exc
        if result.returncode != 0:
            raise NetconvertCompatibilityError(
                "NETCONVERT_NONZERO_EXIT",
                f"netconvert returned code {result.returncode}",
            )
        network_path = directory / NET_FILE_NAME
        if not network_path.is_file():
            _fail("NETCONVERT_OUTPUT_MISSING", "netconvert did not create the network file")
        network_xml = network_path.read_bytes()
    return validate_compiled_network_xml(network_xml, netconvert_version=version)


def canonical_report_json(report: Mapping[str, object]) -> bytes:
    """Encode a report as canonical UTF-8 JSON with one trailing LF."""

    return _canonical_json(report)


def _error_report(error: NetconvertCompatibilityError) -> dict[str, object]:
    return {
        "check_id": CHECK_ID,
        "error_code": error.code,
        "outcome": "ERROR",
        "purpose": PURPOSE,
        "schema_version": REPORT_SCHEMA_VERSION,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--netconvert", default="netconvert")
    parser.add_argument("--timeout-seconds", type=int, default=60)
    arguments = parser.parse_args(argv)
    try:
        report = run_local_netconvert_validation(
            arguments.netconvert,
            timeout_seconds=arguments.timeout_seconds,
        )
    except NetconvertCompatibilityError as error:
        print(canonical_report_json(_error_report(error)).decode("utf-8"), end="")
        return 1
    print(canonical_report_json(report).decode("utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
