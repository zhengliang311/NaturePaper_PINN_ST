"""Deterministic plain-XML assets for the original two-corridor road network.

This module deliberately has no SUMO, YAML, or third-party dependency.  It
serializes the development-only topology frozen in
``configs/physics/t2_sumo_structural_contract.yaml`` without reading that file
at import or generation time.  The resulting plain XML still requires a later
``netconvert`` build, structural audit, and SUMO integration test; generation
here is not evidence that the files are executable or scientifically valid.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Final, Mapping


ASSET_SET_ID: Final = "ORIGINAL_TWO_CORRIDOR_2x3_GRID-v1"
CONTRACT_DOCUMENT_ID: Final = "T2-SUMO-STRUCTURAL-CONTRACT-v0.4.0"
CONTRACT_RELATIVE_PATH: Final = "configs/physics/t2_sumo_structural_contract.yaml"
CONTRACT_CONTENT_SHA256: Final = (
    "e717f076bada5bd79095ee0b63cdc6c41eadcc5e415dbcc98391e91ee73c0ca0"
)
GENERATOR_VERSION: Final = "0.4.0"
MANIFEST_NAME: Final = "original_two_corridor.manifest.json"

PLAIN_XML_NAMES: Final = (
    "original_two_corridor.nod.xml",
    "original_two_corridor.edg.xml",
    "original_two_corridor.con.xml",
    "original_two_corridor.tll.xml",
    "original_two_corridor.rou.xml",
    "original_two_corridor.sumocfg",
)
ASSET_NAMES: Final = (*PLAIN_XML_NAMES, MANIFEST_NAME)

_NODES: Final = (
    ("U0", "0.00", "300.00", "priority"),
    ("U1", "500.00", "300.00", "traffic_light"),
    ("U2", "1000.00", "300.00", "traffic_light"),
    ("U3", "1500.00", "300.00", "priority"),
    ("L0", "0.00", "0.00", "priority"),
    ("L1", "500.00", "0.00", "traffic_light"),
    ("L2", "1000.00", "0.00", "traffic_light"),
    ("L3", "1500.00", "0.00", "priority"),
)

_EDGES: Final = (
    ("u_w", "U0", "U1", "500.00", "2"),
    ("u_c", "U1", "U2", "500.00", "2"),
    ("u_e", "U2", "U3", "500.00", "1"),
    ("l_w", "L0", "L1", "500.00", "2"),
    ("l_c", "L1", "L2", "500.00", "2"),
    ("l_e", "L2", "L3", "500.00", "1"),
    ("x1_down", "U1", "L1", "300.00", "1"),
    ("x1_up", "L1", "U1", "300.00", "1"),
    ("x2_down", "U2", "L2", "300.00", "1"),
    ("x2_up", "L2", "U2", "300.00", "1"),
)

# movement_id, tls_id, from_edge, from_lane, to_edge, to_lane, link_index
_MOVEMENTS: Final = (
    ("U1_ST", "U1", "u_w", "1", "u_c", "1", 0),
    ("U1_DIV", "U1", "u_w", "0", "x1_down", "0", 1),
    ("U1_MERGE", "U1", "x1_up", "0", "u_c", "0", 2),
    ("L1_ST", "L1", "l_w", "0", "l_c", "0", 0),
    ("L1_DIV", "L1", "l_w", "1", "x1_up", "0", 1),
    ("L1_MERGE", "L1", "x1_down", "0", "l_c", "1", 2),
    ("U2_ST", "U2", "u_c", "1", "u_e", "0", 0),
    ("U2_DIV", "U2", "u_c", "0", "x2_down", "0", 1),
    ("U2_MERGE", "U2", "x2_up", "0", "u_e", "0", 2),
    ("L2_ST", "L2", "l_c", "0", "l_e", "0", 0),
    ("L2_DIV", "L2", "l_c", "1", "x2_up", "0", 1),
    ("L2_MERGE", "L2", "x2_down", "0", "l_e", "0", 2),
)

_TLS_IDS: Final = ("U1", "L1", "U2", "L2")
_TLS_STAGGERED_OFFSETS: Final = {"U1": "0.00", "L1": "15.00", "U2": "30.00", "L2": "45.00"}
_PHASES: Final = (
    ("28.00", "GGr", "CORRIDOR_GREEN"),
    ("3.00", "yyr", "CORRIDOR_YELLOW"),
    ("2.00", "rrr", "ALL_RED_1"),
    ("22.00", "rrG", "CONNECTOR_GREEN"),
    ("3.00", "rry", "CONNECTOR_YELLOW"),
    ("2.00", "rrr", "ALL_RED_2"),
)

_ROUTES: Final = (
    ("upper_straight", "u_w u_c u_e"),
    ("lower_straight", "l_w l_c l_e"),
    ("upper_via_x1", "u_w x1_down l_c l_e"),
    ("lower_via_x1", "l_w x1_up u_c u_e"),
    ("upper_via_x2", "u_w u_c x2_down l_e"),
    ("lower_via_x2", "l_w l_c x2_up u_e"),
)

_VEHICLES: Final = (
    ("veh_000", "upper_straight", "300.00"),
    ("veh_001", "lower_straight", "350.00"),
    ("veh_002", "upper_via_x1", "400.00"),
    ("veh_003", "lower_via_x1", "450.00"),
    ("veh_004", "upper_via_x2", "500.00"),
    ("veh_005", "lower_via_x2", "550.00"),
    ("veh_006", "upper_straight", "600.00"),
    ("veh_007", "lower_straight", "650.00"),
    ("veh_008", "upper_via_x1", "700.00"),
    ("veh_009", "lower_via_x1", "750.00"),
    ("veh_010", "upper_via_x2", "800.00"),
    ("veh_011", "lower_via_x2", "850.00"),
)


def _utf8_lf(lines: tuple[str, ...]) -> bytes:
    text = "\n".join(lines) + "\n"
    return text.encode("utf-8")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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


def _node_xml() -> bytes:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<nodes>",
    ]
    lines.extend(
        f'    <node id="{node_id}" x="{x}" y="{y}" type="{node_type}"/>'
        for node_id, x, y, node_type in _NODES
    )
    lines.append("</nodes>")
    return _utf8_lf(tuple(lines))


def _edge_xml() -> bytes:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<edges>",
    ]
    lines.extend(
        f'    <edge id="{edge_id}" from="{source}" to="{target}" '
        f'length="{length}" numLanes="{lanes}" speed="13.89" allow="passenger"/>'
        for edge_id, source, target, length, lanes in _EDGES
    )
    lines.append("</edges>")
    return _utf8_lf(tuple(lines))


def _connection_xml() -> bytes:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<connections>",
    ]
    for movement_id, tls_id, source, source_lane, target, target_lane, link_index in _MOVEMENTS:
        lines.append(f"    <!-- movement_id={movement_id} -->")
        lines.append(
            f'    <connection from="{source}" to="{target}" fromLane="{source_lane}" '
            f'toLane="{target_lane}"/>'
        )
    lines.append("</connections>")
    return _utf8_lf(tuple(lines))


def _tls_xml() -> bytes:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<tlLogics>",
    ]
    plans = (
        ("OFFSET_0", {tls_id: "0.00" for tls_id in _TLS_IDS}),
        ("OFFSET_STAGGERED", _TLS_STAGGERED_OFFSETS),
    )
    for program_id, offsets in plans:
        for tls_id in _TLS_IDS:
            lines.append(
                f'    <tlLogic id="{tls_id}" type="static" programID="{program_id}" '
                f'offset="{offsets[tls_id]}">'
            )
            lines.extend(
                f'        <phase duration="{duration}" state="{state}" '
                f'name="{role}"/>'
                for duration, state, role in _PHASES
            )
            lines.append("    </tlLogic>")
    for (
        movement_id,
        tls_id,
        source,
        source_lane,
        target,
        target_lane,
        link_index,
    ) in _MOVEMENTS:
        lines.append(f"    <!-- movement_id={movement_id} -->")
        lines.append(
            f'    <connection from="{source}" to="{target}" fromLane="{source_lane}" '
            f'toLane="{target_lane}" tl="{tls_id}" linkIndex="{link_index}"/>'
        )
    lines.append("</tlLogics>")
    return _utf8_lf(tuple(lines))


def _route_xml() -> bytes:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<routes>",
        '    <vType id="passenger_v1" vClass="passenger" length="5.00" '
        'minGap="2.50" maxSpeed="13.89" accel="2.60" decel="4.50" sigma="0.00"/>',
    ]
    lines.extend(f'    <route id="{route_id}" edges="{edges}"/>' for route_id, edges in _ROUTES)
    lines.extend(
        f'    <vehicle id="{vehicle_id}" type="passenger_v1" route="{route_id}" '
        f'depart="{depart}" departLane="best" departSpeed="max"/>'
        for vehicle_id, route_id, depart in _VEHICLES
    )
    lines.append("</routes>")
    return _utf8_lf(tuple(lines))


def _sumo_config_xml() -> bytes:
    return _utf8_lf(
        (
            '<?xml version="1.0" encoding="UTF-8"?>',
            "<configuration>",
            "    <input>",
            '        <net-file value="original_two_corridor.net.xml"/>',
            '        <route-files value="original_two_corridor.rou.xml"/>',
            "    </input>",
            "    <time>",
            '        <begin value="0.00"/>',
            '        <end value="4500.00"/>',
            '        <step-length value="0.50"/>',
            "    </time>",
            "    <processing>",
            '        <route-steps value="0"/>',
            '        <ignore-route-errors value="false"/>',
            '        <no-internal-links value="false"/>',
            '        <time-to-teleport value="-1"/>',
            '        <collision.action value="warn"/>',
            '        <collision.check-junctions value="true"/>',
            '        <collision.mingap-factor value="1.0"/>',
            '        <emergencydecel.warning-threshold value="1"/>',
            '        <scale value="1"/>',
            "    </processing>",
            "</configuration>",
        )
    )


def _manifest_without_hash(xml_assets: Mapping[str, bytes]) -> dict[str, object]:
    movement_bindings = []
    for movement_id, tls_id, source, source_lane, target, target_lane, link_index in _MOVEMENTS:
        movement_bindings.append(
            {
                "from_lane": f"{source}_{source_lane}",
                "link_index": link_index,
                "movement_id": movement_id,
                "tls_id": tls_id,
                "to_lane": f"{target}_{target_lane}",
            }
        )
    return {
        "asset_set_id": ASSET_SET_ID,
        "canonical_encoding": "UTF-8_LF_NO_BOM",
        "contract": {
            "binding_status": "CONTENT_SHA256_BOUND",
            "content_sha256": CONTRACT_CONTENT_SHA256,
            "document_id": CONTRACT_DOCUMENT_ID,
            "relative_path": CONTRACT_RELATIVE_PATH,
        },
        "deterministic_generation": True,
        "external_sources": [],
        "files": [
            {
                "byte_count": len(xml_assets[name]),
                "relative_path": name,
                "sha256": _sha256(xml_assets[name]),
            }
            for name in PLAIN_XML_NAMES
        ],
        "generator": {
            "module": "cascade_pinn.sumo.toy_assets",
            "runtime_dependencies": ["python_standard_library"],
            "version": GENERATOR_VERSION,
        },
        "integration_validation": {
            "conflict_audit_passed": False,
            "netconvert_executed": False,
            "status": "PENDING_NETCONVERT_AND_SUMO_EXECUTION",
            "sumo_executed": False,
        },
        "movement_bindings": movement_bindings,
        "provenance": "authored_in_this_project_without_external_network_bytes",
        "purpose": "development_only_structural_falsification",
        "schema_version": "0.4.0",
        "scientific_evidence": False,
        "topology_counts": {
            "directed_edges": len(_EDGES),
            "explicit_movements": len(_MOVEMENTS),
            "nodes": len(_NODES),
            "traffic_lights": len(_TLS_IDS),
        },
    }


def original_two_corridor_asset_bytes() -> dict[str, bytes]:
    """Return a new, canonically ordered mapping of all deterministic assets.

    The manifest hash covers the canonical manifest payload before the
    ``manifest_sha256`` field is inserted.  Each plain-XML file is separately
    hashed in that payload.  No output contains a timestamp or absolute path.
    """

    xml_assets = {
        PLAIN_XML_NAMES[0]: _node_xml(),
        PLAIN_XML_NAMES[1]: _edge_xml(),
        PLAIN_XML_NAMES[2]: _connection_xml(),
        PLAIN_XML_NAMES[3]: _tls_xml(),
        PLAIN_XML_NAMES[4]: _route_xml(),
        PLAIN_XML_NAMES[5]: _sumo_config_xml(),
    }
    manifest = _manifest_without_hash(xml_assets)
    manifest["manifest_sha256"] = _sha256(_canonical_json(manifest))
    return {**xml_assets, MANIFEST_NAME: _canonical_json(manifest)}


def verify_original_two_corridor_assets(assets: Mapping[str, bytes]) -> bool:
    """Verify exact filenames, the manifest self-hash, and all file hashes."""

    if tuple(assets) != ASSET_NAMES:
        return False
    if any(type(value) is not bytes for value in assets.values()):
        return False
    try:
        manifest = json.loads(assets[MANIFEST_NAME])
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False
    if type(manifest) is not dict:
        return False
    supplied_hash = manifest.pop("manifest_sha256", None)
    if type(supplied_hash) is not str or supplied_hash != _sha256(_canonical_json(manifest)):
        return False
    files = manifest.get("files")
    if type(files) is not list or len(files) != len(PLAIN_XML_NAMES):
        return False
    for name, record in zip(PLAIN_XML_NAMES, files, strict=True):
        if type(record) is not dict:
            return False
        if record.get("relative_path") != name:
            return False
        if record.get("byte_count") != len(assets[name]):
            return False
        if record.get("sha256") != _sha256(assets[name]):
            return False
    expected = original_two_corridor_asset_bytes()
    return all(assets[name] == expected[name] for name in ASSET_NAMES)


def write_original_two_corridor_assets(
    target_directory: str | os.PathLike[str],
) -> dict[str, Path]:
    """Write the canonical assets into a new or existing empty directory.

    Existing non-empty directories are rejected so the function cannot
    silently overwrite or mix asset versions.  Files are opened in exclusive
    creation mode as a second overwrite guard.
    """

    target = Path(target_directory)
    if target.exists():
        if not target.is_dir():
            raise NotADirectoryError(f"target is not a directory: {target}")
        if any(target.iterdir()):
            raise FileExistsError(f"target directory is not empty: {target}")
    else:
        target.mkdir(parents=True, exist_ok=False)

    written: dict[str, Path] = {}
    for name, payload in original_two_corridor_asset_bytes().items():
        path = target / name
        with path.open("xb") as stream:
            stream.write(payload)
        written[name] = path
    return written
