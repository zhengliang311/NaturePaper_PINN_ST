from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree

import pytest

from cascade_pinn.sumo.toy_assets import (
    ASSET_NAMES,
    CONTRACT_CONTENT_SHA256,
    MANIFEST_NAME,
    PLAIN_XML_NAMES,
    original_two_corridor_asset_bytes,
    verify_original_two_corridor_assets,
    write_original_two_corridor_assets,
)


def _xml(assets: dict[str, bytes], suffix: str) -> ElementTree.Element:
    name = next(name for name in assets if name.endswith(suffix))
    return ElementTree.fromstring(assets[name])


def _manifest(assets: dict[str, bytes]) -> dict[str, object]:
    result = json.loads(assets[MANIFEST_NAME])
    assert isinstance(result, dict)
    return result


def test_generation_is_byte_reproducible_canonical_and_bom_free() -> None:
    first = original_two_corridor_asset_bytes()
    second = original_two_corridor_asset_bytes()

    assert tuple(first) == ASSET_NAMES
    assert first == second
    assert first is not second
    for payload in first.values():
        assert type(payload) is bytes
        assert not payload.startswith(b"\xef\xbb\xbf")
        assert b"\r" not in payload
        assert payload.endswith(b"\n")
        payload.decode("utf-8")


def test_original_topology_has_exact_frozen_nodes_and_edges() -> None:
    assets = original_two_corridor_asset_bytes()
    nodes = _xml(assets, ".nod.xml").findall("node")
    edges = _xml(assets, ".edg.xml").findall("edge")

    assert [node.attrib["id"] for node in nodes] == [
        "U0",
        "U1",
        "U2",
        "U3",
        "L0",
        "L1",
        "L2",
        "L3",
    ]
    assert [edge.attrib["id"] for edge in edges] == [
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
    ]
    assert sum(node.attrib["type"] == "traffic_light" for node in nodes) == 4
    assert all(edge.attrib["speed"] == "13.89" for edge in edges)
    assert all(edge.attrib["allow"] == "passenger" for edge in edges)


def test_twelve_connections_have_explicit_lane_tls_and_bijective_link_indices() -> None:
    assets = original_two_corridor_asset_bytes()
    route_connections = _xml(assets, ".con.xml").findall("connection")
    tls_connections = _xml(assets, ".tll.xml").findall("connection")
    manifest = _manifest(assets)
    bindings = manifest["movement_bindings"]

    assert isinstance(bindings, list)
    assert len(route_connections) == len(tls_connections) == len(bindings) == 12
    assert len({record["movement_id"] for record in bindings}) == 12
    for route_connection, tls_connection, record in zip(
        route_connections,
        tls_connections,
        bindings,
        strict=True,
    ):
        expected_route = {
            "from": record["from_lane"].rsplit("_", 1)[0],
            "to": record["to_lane"].rsplit("_", 1)[0],
            "fromLane": record["from_lane"].rsplit("_", 1)[1],
            "toLane": record["to_lane"].rsplit("_", 1)[1],
        }
        assert route_connection.attrib == expected_route
        assert tls_connection.attrib == {
            **expected_route,
            "tl": record["tls_id"],
            "linkIndex": str(record["link_index"]),
        }
    for tls_id in ("U1", "L1", "U2", "L2"):
        assert sorted(
            int(connection.attrib["linkIndex"])
            for connection in tls_connections
            if connection.attrib["tl"] == tls_id
        ) == [0, 1, 2]


def test_tls_programs_have_frozen_offsets_cycle_lost_time_and_all_red() -> None:
    assets = original_two_corridor_asset_bytes()
    logics = _xml(assets, ".tll.xml").findall("tlLogic")

    assert len(logics) == 8
    assert {(logic.attrib["id"], logic.attrib["programID"]) for logic in logics} == {
        (tls_id, plan_id)
        for tls_id in ("U1", "L1", "U2", "L2")
        for plan_id in ("OFFSET_0", "OFFSET_STAGGERED")
    }
    expected_roles = [
        "CORRIDOR_GREEN",
        "CORRIDOR_YELLOW",
        "ALL_RED_1",
        "CONNECTOR_GREEN",
        "CONNECTOR_YELLOW",
        "ALL_RED_2",
    ]
    for logic in logics:
        phases = logic.findall("phase")
        assert [phase.attrib["name"] for phase in phases] == expected_roles
        assert sum(float(phase.attrib["duration"]) for phase in phases) == 60.0
        assert sum(
            float(phase.attrib["duration"])
            for phase in phases
            if "YELLOW" in phase.attrib["name"] or "ALL_RED" in phase.attrib["name"]
        ) == 10.0
        assert all(len(phase.attrib["state"]) == 3 for phase in phases)
        assert [phase.attrib["state"] for phase in phases] == [
            "GGr",
            "yyr",
            "rrr",
            "rrG",
            "rry",
            "rrr",
        ]
        assert all(
            set(phase.attrib["state"]) == {"r"}
            for phase in phases
            if "ALL_RED" in phase.attrib["name"]
        )


def test_routes_are_explicit_loop_free_and_use_only_declared_transitions() -> None:
    assets = original_two_corridor_asset_bytes()
    edge_elements = _xml(assets, ".edg.xml").findall("edge")
    route_root = _xml(assets, ".rou.xml")
    connections = _xml(assets, ".con.xml").findall("connection")
    endpoints = {
        edge.attrib["id"]: (edge.attrib["from"], edge.attrib["to"])
        for edge in edge_elements
    }
    declared = {(row.attrib["from"], row.attrib["to"]) for row in connections}
    routes = {
        route.attrib["id"]: route.attrib["edges"].split()
        for route in route_root.findall("route")
    }

    assert len(routes) == 6
    assert route_root.findall("flow") == []
    for edges in routes.values():
        assert len(edges) == len(set(edges))
        nodes = [endpoints[edges[0]][0], *(endpoints[edge][1] for edge in edges)]
        assert len(nodes) == len(set(nodes))
        assert all(pair in declared for pair in zip(edges, edges[1:], strict=False))

    vehicles = route_root.findall("vehicle")
    assert len(vehicles) == 12
    assert len({vehicle.attrib["id"] for vehicle in vehicles}) == 12
    assert all(vehicle.attrib["route"] in routes for vehicle in vehicles)
    assert all(300.0 <= float(vehicle.attrib["depart"]) < 3300.0 for vehicle in vehicles)


def test_sumo_config_uses_only_relative_paths_and_frozen_clock() -> None:
    config = _xml(original_two_corridor_asset_bytes(), ".sumocfg")

    assert config.find("./input/net-file").attrib["value"] == "original_two_corridor.net.xml"
    assert config.find("./input/route-files").attrib["value"] == (
        "original_two_corridor.rou.xml"
    )
    assert config.find("./time/begin").attrib["value"] == "0.00"
    assert config.find("./time/end").attrib["value"] == "4500.00"
    assert config.find("./time/step-length").attrib["value"] == "0.50"
    processing = {
        row.tag: row.attrib["value"]
        for row in config.findall("./processing/*")
    }
    assert processing == {
        "route-steps": "0",
        "ignore-route-errors": "false",
        "no-internal-links": "false",
        "time-to-teleport": "-1",
        "collision.action": "warn",
        "collision.check-junctions": "true",
        "collision.mingap-factor": "1.0",
        "emergencydecel.warning-threshold": "1",
        "scale": "1",
    }


def test_manifest_is_self_hashing_complete_and_explicitly_not_evidence() -> None:
    assets = original_two_corridor_asset_bytes()
    manifest = _manifest(assets)

    assert verify_original_two_corridor_assets(assets)
    assert manifest["external_sources"] == []
    assert manifest["scientific_evidence"] is False
    assert manifest["purpose"] == "development_only_structural_falsification"
    assert manifest["canonical_encoding"] == "UTF-8_LF_NO_BOM"
    assert manifest["schema_version"] == "0.4.0"
    assert manifest["contract"] == {
        "binding_status": "CONTENT_SHA256_BOUND",
        "content_sha256": CONTRACT_CONTENT_SHA256,
        "document_id": "T2-SUMO-STRUCTURAL-CONTRACT-v0.4.0",
        "relative_path": "configs/physics/t2_sumo_structural_contract.yaml",
    }
    assert manifest["integration_validation"] == {
        "conflict_audit_passed": False,
        "netconvert_executed": False,
        "status": "PENDING_NETCONVERT_AND_SUMO_EXECUTION",
        "sumo_executed": False,
    }

    supplied = manifest.pop("manifest_sha256")
    canonical = (
        json.dumps(
            manifest,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")
    assert supplied == hashlib.sha256(canonical).hexdigest()


def test_verifier_rejects_tampering_and_noncanonical_filename_order() -> None:
    assets = original_two_corridor_asset_bytes()
    tampered = copy.copy(assets)
    tampered[PLAIN_XML_NAMES[0]] += b" "
    assert not verify_original_two_corridor_assets(tampered)

    reordered = dict(reversed(tuple(assets.items())))
    assert not verify_original_two_corridor_assets(reordered)

    forged = copy.copy(assets)
    manifest = _manifest(forged)
    manifest["contract"]["content_sha256"] = "0" * 64
    manifest.pop("manifest_sha256")
    canonical = (
        json.dumps(
            manifest,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")
    manifest["manifest_sha256"] = hashlib.sha256(canonical).hexdigest()
    forged[MANIFEST_NAME] = (
        json.dumps(
            manifest,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")
    assert not verify_original_two_corridor_assets(forged)


def test_writer_creates_exact_files_and_refuses_overwrite(tmp_path: Path) -> None:
    target = tmp_path / "asset-set"
    written = write_original_two_corridor_assets(target)
    expected = original_two_corridor_asset_bytes()

    assert tuple(written) == ASSET_NAMES
    assert sorted(path.name for path in target.iterdir()) == sorted(ASSET_NAMES)
    assert {name: path.read_bytes() for name, path in written.items()} == expected
    with pytest.raises(FileExistsError, match="not empty"):
        write_original_two_corridor_assets(target)


def test_writer_rejects_a_file_as_target(tmp_path: Path) -> None:
    target = tmp_path / "already-a-file"
    target.write_text("sentinel", encoding="utf-8")

    with pytest.raises(NotADirectoryError):
        write_original_two_corridor_assets(target)
    assert target.read_text(encoding="utf-8") == "sentinel"
