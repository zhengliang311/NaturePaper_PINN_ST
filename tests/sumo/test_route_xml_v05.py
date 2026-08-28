from __future__ import annotations

import ast
import hashlib
import json
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree

import pytest

import cascade_pinn.sumo.route_xml_v05 as route_xml_module
from cascade_pinn.sumo.demand_v05 import (
    BUNDLE_DIGEST_FIELD,
    FROZEN_CONTRACT_ARTIFACT_SHA256 as DEMAND_CONTRACT_SHA256,
    generate_demand_route_bundle,
)
from cascade_pinn.sumo.route_xml_v05 import (
    DB_SV01_STATUS,
    EXECUTION_STATUS,
    FROZEN_CONTRACT_ARTIFACT_SHA256,
    FROZEN_ROUTE_XML_SHA256,
    FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256,
    GATE_DECISION,
    MAX_DEMAND_ARTIFACT_BYTES,
    MAX_ROUTE_XML_BYTES,
    REVERIFICATION_STATUS,
    RouteXMLArtifact,
    RouteXMLV05Error,
    parse_and_reverify_route_xml_v05,
    render_route_xml_v05,
)

ROOT = Path(__file__).resolve().parents[2]
SOURCE_PATH = ROOT / "src" / "cascade_pinn" / "sumo" / "route_xml_v05.py"
EXPECTED_XML_SHA256 = {
    ("NOMINAL", 26082701): (
        "1cdb62ab51b75f3e93f9f99f935c4078b70a209a6cbd469221f6fd1572ce9447"
    ),
    ("NOMINAL", 26082702): (
        "f7d665f03655ee5cadd5df8bf9f038fbc974b664ddddc160c546c91abd169915"
    ),
    ("NOMINAL", 26082811): (
        "a2a886afde00ce987fbcec6b4d63c870e043ff94b3271f8b359924072c614281"
    ),
    ("NOMINAL", 26082812): (
        "dbd7ee66d530a355b2cb3c8239c1ae9b57d40223faa763a85cf31c1f669c61ce"
    ),
    ("NOMINAL", 26082813): (
        "d86cecd5d3454dc90f85ee799aeebaf04bfbf1ab8aa907c01de496d02a7f96e3"
    ),
    ("NOMINAL", 26082814): (
        "103d90d4033f0b4bea6ffdff1333e77079b56f3edda204e473a7eb43d11d3364"
    ),
    ("NOMINAL", 26082815): (
        "b93557e30d7a83f03d71510549f0b143bbe7132b637d78d36296cbfdb60de089"
    ),
    ("HIGH", 26082811): (
        "83277fe40b05549f88259723819b4f39175adb47912038f1594efb4ebfa02f7d"
    ),
    ("HIGH", 26082812): (
        "b64895136d45226aa713dbd67ec539a0bf242741a5d85f4a1dd586e30b825c91"
    ),
    ("HIGH", 26082813): (
        "68826dcd6e3f2a53c5e9f8e4fdb6062aa52c6f37ab16169ab36f082b30c70a83"
    ),
    ("HIGH", 26082814): (
        "beb6947762136120ad81731e509e9ecfabb2aa77443c19e4385951a66218ef89"
    ),
    ("HIGH", 26082815): (
        "00a211613002dc73be3b32d0d3dc593ef214558c3f59828f5647439edffe9477"
    ),
}
AUTHORIZED = tuple(EXPECTED_XML_SHA256)
EXPECTED_ROUTE_IDS = (
    "LL_DIRECT",
    "LL_VIA_UPPER",
    "LU_VIA_X1",
    "LU_VIA_X2",
    "UL_VIA_X1",
    "UL_VIA_X2",
    "UU_DIRECT",
    "UU_VIA_LOWER",
)
EXPECTED_VTYPE_LINE = (
    '    <vType id="passenger_v1" vClass="passenger" '
    'carFollowModel="Krauss" length="5.00" minGap="2.50" '
    'maxSpeed="13.89" accel="2.60" decel="4.50" '
    'emergencyDecel="9.00" tau="1.00" sigma="0.00" '
    'speedFactor="1.00" speedDev="0.00"/>'
)
NOMINAL_FIRST_VEHICLE = (
    '    <vehicle id="veh_L_0000" type="passenger_v1" '
    'route="LL_VIA_UPPER" depart="300.5" departLane="best" '
    'departPos="base" departSpeed="max" arrivalLane="current" '
    'arrivalPos="max" arrivalSpeed="current"/>'
)
NOMINAL_MIDDLE_VEHICLE = (
    '    <vehicle id="veh_U_0375" type="passenger_v1" '
    'route="UU_VIA_LOWER" depart="1802.5" departLane="best" '
    'departPos="base" departSpeed="max" arrivalLane="current" '
    'arrivalPos="max" arrivalSpeed="current"/>'
)
NOMINAL_LAST_VEHICLE = (
    '    <vehicle id="veh_L_0749" type="passenger_v1" '
    'route="LU_VIA_X1" depart="3298.0" departLane="best" '
    'departPos="base" departSpeed="max" arrivalLane="current" '
    'arrivalPos="max" arrivalSpeed="current"/>'
)
HIGH_FIRST_VEHICLE = (
    '    <vehicle id="veh_L_0000" type="passenger_v1" '
    'route="LL_DIRECT" depart="301.5" departLane="best" '
    'departPos="base" departSpeed="max" arrivalLane="current" '
    'arrivalPos="max" arrivalSpeed="current"/>'
)
HIGH_MIDDLE_VEHICLE = (
    '    <vehicle id="veh_L_0500" type="passenger_v1" '
    'route="LU_VIA_X2" depart="1800.0" departLane="best" '
    'departPos="base" departSpeed="max" arrivalLane="current" '
    'arrivalPos="max" arrivalSpeed="current"/>'
)
HIGH_LAST_VEHICLE = (
    '    <vehicle id="veh_U_0999" type="passenger_v1" '
    'route="UU_VIA_LOWER" depart="3298.5" departLane="best" '
    'departPos="base" departSpeed="max" arrivalLane="current" '
    'arrivalPos="max" arrivalSpeed="current"/>'
)


@lru_cache(maxsize=None)
def _bundle_bytes(profile_id: str, seed: int) -> bytes:
    bundle = generate_demand_route_bundle(
        profile_id,
        seed,
        expected_contract_artifact_sha256=DEMAND_CONTRACT_SHA256,
    )
    return bundle.artifact_bytes


@lru_cache(maxsize=None)
def _artifact(profile_id: str, seed: int) -> RouteXMLArtifact:
    return render_route_xml_v05(_bundle_bytes(profile_id, seed))


def _canonical_json(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _self_hashed_forgery() -> bytes:
    payload = json.loads(_bundle_bytes("NOMINAL", 26082701))
    payload["seed"] = 0
    preimage = dict(payload)
    preimage.pop(BUNDLE_DIGEST_FIELD)
    payload[BUNDLE_DIGEST_FIELD] = hashlib.sha256(
        _canonical_json(preimage)
    ).hexdigest()
    return _canonical_json(payload)


def _line_sha256(line: str) -> str:
    return hashlib.sha256((line + "\n").encode("utf-8")).hexdigest()


def test_authority_hashes_and_hold_governance_are_hard_pinned() -> None:
    assert FROZEN_CONTRACT_ARTIFACT_SHA256 == (
        "e53b81fe2d5ad0558066e86febae50a0e332d834ec310379a2656237541d36b6"
    )
    assert FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256 == (
        "e717f076bada5bd79095ee0b63cdc6c41eadcc5e415dbcc98391e91ee73c0ca0"
    )
    assert GATE_DECISION == "HOLD_BEFORE_ANY_SUMO_TRAFFIC_RUN"
    assert EXECUTION_STATUS == "NOT_RUN"
    assert DB_SV01_STATUS == "NOT_RUN"
    assert REVERIFICATION_STATUS == "REVERIFIED_NON_AUTHORIZING"


def test_all_twelve_xml_hash_literals_are_exact_and_immutable() -> None:
    assert dict(FROZEN_ROUTE_XML_SHA256) == EXPECTED_XML_SHA256
    with pytest.raises(TypeError):
        FROZEN_ROUTE_XML_SHA256[("NOMINAL", 26082701)] = "0" * 64  # type: ignore[index]


@pytest.mark.parametrize(("profile_id", "seed"), AUTHORIZED)
def test_all_twelve_render_and_independent_parse_known_answers(
    profile_id: str,
    seed: int,
) -> None:
    artifact = _artifact(profile_id, seed)
    raw = artifact.canonical_xml_bytes
    assert artifact.route_xml_sha256 == EXPECTED_XML_SHA256[(profile_id, seed)]
    assert hashlib.sha256(raw).hexdigest() == artifact.route_xml_sha256
    assert artifact.demand_route_bundle_sha256 == (
        json.loads(_bundle_bytes(profile_id, seed))[BUNDLE_DIGEST_FIELD]
    )
    assert artifact.schema_version == "T2-SUMO-ROUTE-XML-v0.1.0"
    assert not artifact.authorizes_sumo_execution
    assert artifact.gate_decision == GATE_DECISION
    assert artifact.execution_status == "NOT_RUN"
    assert artifact.db_sv01_status == "NOT_RUN"
    receipt = parse_and_reverify_route_xml_v05(
        raw,
        _bundle_bytes(profile_id, seed),
    )
    assert receipt.route_xml_sha256 == artifact.route_xml_sha256
    assert receipt.demand_route_bundle_sha256 == artifact.demand_route_bundle_sha256
    assert receipt.vehicle_count == (1_500 if profile_id == "NOMINAL" else 2_000)
    assert receipt.vehicle_type_count == 1
    assert receipt.route_count == 8
    assert not receipt.authorizes_sumo_execution
    assert receipt.status == "REVERIFIED_NON_AUTHORIZING"
    assert receipt.execution_status == "NOT_RUN"
    assert receipt.db_sv01_status == "NOT_RUN"


@pytest.mark.parametrize(
    ("profile_id", "seed", "vehicle_count"),
    (("NOMINAL", 26082701, 1_500), ("HIGH", 26082811, 2_000)),
)
def test_fixed_xml_structure_attribute_order_and_complete_counts(
    profile_id: str,
    seed: int,
    vehicle_count: int,
) -> None:
    raw = _artifact(profile_id, seed).canonical_xml_bytes
    assert raw.startswith(b'<?xml version="1.0" encoding="UTF-8"?>\n<routes>\n')
    assert raw.endswith(b"</routes>\n")
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in raw
    assert b"<!DOCTYPE" not in raw and b"<!ENTITY" not in raw
    root = ElementTree.fromstring(raw)
    children = list(root)
    assert root.tag == "routes" and not root.attrib
    assert [child.tag for child in children[:9]] == ["vType", *("route",) * 8]
    assert all(child.tag == "vehicle" for child in children[9:])
    assert len(children[9:]) == vehicle_count
    assert list(children[0].attrib) == [
        "id",
        "vClass",
        "carFollowModel",
        "length",
        "minGap",
        "maxSpeed",
        "accel",
        "decel",
        "emergencyDecel",
        "tau",
        "sigma",
        "speedFactor",
        "speedDev",
    ]
    assert [child.attrib["id"] for child in children[1:9]] == list(
        EXPECTED_ROUTE_IDS
    )
    assert all(list(child.attrib) == ["id", "edges"] for child in children[1:9])
    assert all(
        list(child.attrib)
        == [
            "id",
            "type",
            "route",
            "depart",
            "departLane",
            "departPos",
            "departSpeed",
            "arrivalLane",
            "arrivalPos",
            "arrivalSpeed",
        ]
        for child in children[9:]
    )
    assert raw.decode("ascii").splitlines()[2] == EXPECTED_VTYPE_LINE


def test_independent_vehicle_line_known_answers() -> None:
    nominal = _artifact("NOMINAL", 26082701).canonical_xml_bytes.decode().splitlines()
    high = _artifact("HIGH", 26082811).canonical_xml_bytes.decode().splitlines()
    expected = (
        (
            nominal[11],
            NOMINAL_FIRST_VEHICLE,
            "3c43f5c2357a8e33838a6d3dfeb9bda5529f4484eab16c099178096c6ff96b7a",
        ),
        (
            nominal[761],
            NOMINAL_MIDDLE_VEHICLE,
            "8997fc8963b374b94015c692b5b434e117b0ac1e6c6824cadd110702da74d6b1",
        ),
        (
            nominal[-2],
            NOMINAL_LAST_VEHICLE,
            "ee880e91fcdb4526810de66903b3b482982abd9da54416e112e40b18c17b1e30",
        ),
        (
            high[11],
            HIGH_FIRST_VEHICLE,
            "35bd5b1aba91373fb9672dc83e5189bedae0b6f2ff1392bb5d71a74e10dbddad",
        ),
        (
            high[1011],
            HIGH_MIDDLE_VEHICLE,
            "d25b61b0186ef8c59b55666e3fa2e08e747b1d4b3b8082351172f50038c945d0",
        ),
        (
            high[-2],
            HIGH_LAST_VEHICLE,
            "c9db169eb61cee85eea79774c5583bb716ff7bb27fc29c64713007c62b928bd1",
        ),
    )
    for actual, literal, digest in expected:
        assert actual == literal
        assert _line_sha256(actual) == digest


def test_reverification_record_is_canonical_and_explicitly_non_authorizing() -> None:
    bundle = _bundle_bytes("NOMINAL", 26082701)
    receipt = parse_and_reverify_route_xml_v05(
        _artifact("NOMINAL", 26082701).canonical_xml_bytes,
        bundle,
    )
    payload = json.loads(receipt.canonical_json_bytes())
    assert payload == receipt.as_dict()
    assert payload["route_xml_schema_version"] == "T2-SUMO-ROUTE-XML-v0.1.0"
    assert payload["canonical_bytes_match"] is True
    assert payload["bundle_regeneration_match"] is True
    assert payload["authorizes_sumo_execution"] is False
    assert payload["gate_decision"] == GATE_DECISION
    assert payload["execution_status"] == "NOT_RUN"
    assert payload["db_sv01_status"] == "NOT_RUN"


def test_public_entries_accept_demand_bytes_only_and_reject_self_hashed_forgery() -> None:
    bundle = generate_demand_route_bundle(
        "NOMINAL",
        26082701,
        expected_contract_artifact_sha256=DEMAND_CONTRACT_SHA256,
    )
    with pytest.raises(RouteXMLV05Error, match="exact canonical bytes"):
        render_route_xml_v05(bundle)  # type: ignore[arg-type]
    with pytest.raises(RouteXMLV05Error, match="regeneration"):
        render_route_xml_v05(_self_hashed_forgery())
    artifact = _artifact("NOMINAL", 26082701)
    with pytest.raises(RouteXMLV05Error, match="exact bytes"):
        parse_and_reverify_route_xml_v05(
            artifact,  # type: ignore[arg-type]
            bundle.artifact_bytes,
        )
    with pytest.raises(RouteXMLV05Error, match="exact canonical bytes"):
        parse_and_reverify_route_xml_v05(
            artifact.canonical_xml_bytes,
            bundle,  # type: ignore[arg-type]
        )


def test_parser_is_independent_of_renderer_function(monkeypatch: pytest.MonkeyPatch) -> None:
    bundle = _bundle_bytes("NOMINAL", 26082701)
    raw = _artifact("NOMINAL", 26082701).canonical_xml_bytes

    def explode(_preimage: object) -> bytes:
        raise AssertionError("parser must not call renderer")

    monkeypatch.setattr(route_xml_module, "_render_route_xml_bytes", explode)
    receipt = parse_and_reverify_route_xml_v05(raw, bundle)
    assert receipt.route_xml_sha256 == EXPECTED_XML_SHA256[("NOMINAL", 26082701)]


def test_wrong_bundle_pairing_is_rejected() -> None:
    raw = _artifact("NOMINAL", 26082701).canonical_xml_bytes
    with pytest.raises(RouteXMLV05Error):
        parse_and_reverify_route_xml_v05(
            raw,
            _bundle_bytes("NOMINAL", 26082702),
        )


def _semantic_and_canonical_forgeries(raw: bytes) -> tuple[bytes, ...]:
    lines = raw.decode("ascii").splitlines()
    swapped_routes = list(lines)
    swapped_routes[3], swapped_routes[4] = swapped_routes[4], swapped_routes[3]
    swapped_vehicles = list(lines)
    swapped_vehicles[11], swapped_vehicles[12] = swapped_vehicles[12], swapped_vehicles[11]
    missing_vtype = [*lines[:2], *lines[3:]]
    missing_route = [*lines[:3], *lines[4:]]
    missing_vehicle = [*lines[:-2], lines[-1]]
    duplicate_route = [*lines[:4], lines[3], *lines[4:]]
    extra_element = [*lines[:-1], "    <trip id=\"extra\"/>", lines[-1]]
    return (
        ("\n".join(swapped_routes) + "\n").encode(),
        ("\n".join(swapped_vehicles) + "\n").encode(),
        ("\n".join(missing_vtype) + "\n").encode(),
        ("\n".join(missing_route) + "\n").encode(),
        ("\n".join(missing_vehicle) + "\n").encode(),
        ("\n".join(duplicate_route) + "\n").encode(),
        ("\n".join(extra_element) + "\n").encode(),
        raw.replace(b'edges="l_w l_c l_e"', b'edges="l_w u_c l_e"', 1),
        raw.replace(b'route="LL_VIA_UPPER"', b'route="LL_DIRECT"', 1),
        raw.replace(b'depart="300.5"', b'depart="300.0"', 1),
        raw.replace(b'type="passenger_v1"', b'type="forged"', 1),
        raw.replace(b'arrivalSpeed="current"', b'arrivalSpeed="max"', 1),
        raw.replace(
            b'<route id="LL_DIRECT" edges="l_w l_c l_e"/>',
            b'<route edges="l_w l_c l_e" id="LL_DIRECT"/>',
            1,
        ),
        raw.replace(b' arrivalSpeed="current"', b'', 1),
        raw.replace(b' arrivalSpeed="current"', b' extra="x" arrivalSpeed="current"', 1),
        raw.replace(b'    <route id=', b'  <route id=', 1),
        raw.replace(b'/>' + b"\n", b' />' + b"\n", 1),
        raw.replace(b'LL_DIRECT', b'LL_&#68;IRECT', 1),
    )


def test_parser_rejects_duplicate_extra_missing_wrong_order_and_attributes() -> None:
    bundle = _bundle_bytes("NOMINAL", 26082701)
    raw = _artifact("NOMINAL", 26082701).canonical_xml_bytes
    for forged in _semantic_and_canonical_forgeries(raw):
        assert forged != raw
        with pytest.raises(RouteXMLV05Error):
            parse_and_reverify_route_xml_v05(forged, bundle)


def test_parser_rejects_bom_cr_no_lf_invalid_utf8_and_declaration_drift() -> None:
    bundle = _bundle_bytes("NOMINAL", 26082701)
    raw = _artifact("NOMINAL", 26082701).canonical_xml_bytes
    candidates = (
        b"\xef\xbb\xbf" + raw,
        raw.replace(b"\n", b"\r\n"),
        raw[:-1],
        raw + b"\n",
        raw.replace(b"UTF-8", b"utf-8", 1),
        raw.replace(b"<routes>", b"<routes>\xff", 1),
    )
    for candidate in candidates:
        with pytest.raises(RouteXMLV05Error):
            parse_and_reverify_route_xml_v05(candidate, bundle)


def test_parser_rejects_dtd_entities_xinclude_pi_comments_and_duplicate_attrs() -> None:
    bundle = _bundle_bytes("NOMINAL", 26082701)
    raw = _artifact("NOMINAL", 26082701).canonical_xml_bytes
    declaration_end = raw.index(b"\n") + 1
    candidates = (
        raw[:declaration_end] + b'<!DOCTYPE routes [<!ENTITY x "x">]>\n' + raw[declaration_end:],
        raw.replace(b"<routes>", b"<routes>\n    <xi:include href=\"x\"/>", 1),
        raw.replace(b"<routes>", b"<routes>\n    <?forged x?>", 1),
        raw.replace(b"<routes>", b"<routes>\n    <!-- forged -->", 1),
        raw.replace(b'<route id="LL_DIRECT"', b'<route id="LL_DIRECT" id="duplicate"', 1),
    )
    for candidate in candidates:
        with pytest.raises(RouteXMLV05Error):
            parse_and_reverify_route_xml_v05(candidate, bundle)


def test_route_xml_and_demand_input_resource_limits_fail_closed() -> None:
    bundle = _bundle_bytes("NOMINAL", 26082701)
    declaration = b'<?xml version="1.0" encoding="UTF-8"?>\n'
    candidates = (
        b"x" * (MAX_ROUTE_XML_BYTES + 1),
        declaration + b"<routes><route><x/></route></routes>\n",
        declaration + b"<routes>" + b"<x/>" * 2_010 + b"</routes>\n",
        declaration
        + b"<routes><x "
        + b" ".join(f'a{i}="x"'.encode() for i in range(17))
        + b"/></routes>\n",
        declaration + b'<routes><x a="' + b"x" * 257 + b'"/></routes>\n',
    )
    for candidate in candidates:
        with pytest.raises(RouteXMLV05Error, match="resource|limit"):
            parse_and_reverify_route_xml_v05(candidate, bundle)
    with pytest.raises(RouteXMLV05Error, match="resource"):
        render_route_xml_v05(b"x" * (MAX_DEMAND_ARTIFACT_BYTES + 1))


def test_total_attribute_character_resource_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bundle = _bundle_bytes("NOMINAL", 26082701)
    raw = _artifact("NOMINAL", 26082701).canonical_xml_bytes
    monkeypatch.setattr(route_xml_module, "MAX_XML_TOTAL_ATTRIBUTE_CHARACTERS", 10)
    with pytest.raises(RouteXMLV05Error, match="total resource"):
        parse_and_reverify_route_xml_v05(raw, bundle)


def test_fixed_escape_and_decimal_serialization_rules() -> None:
    assert route_xml_module._renderer_escape(
        "a&b<c>d\"e'f",
        name="known answer",
    ) == "a&amp;b&lt;c&gt;d&quot;e&apos;f"
    assert route_xml_module._parser_escape("a&b<c>d\"e'f") == (
        "a&amp;b&lt;c&gt;d&quot;e&apos;f"
    )
    raw = _artifact("NOMINAL", 26082701).canonical_xml_bytes
    assert b'depart="300.5"' in raw
    assert b'depart="300.50"' not in raw
    assert b'length="5.00"' in raw


def test_artifact_constructor_rejects_wrong_byte_hash() -> None:
    artifact = _artifact("NOMINAL", 26082701)
    with pytest.raises(RouteXMLV05Error, match="does not hash"):
        RouteXMLArtifact(
            artifact.canonical_xml_bytes,
            "0" * 64,
            artifact.demand_route_bundle_sha256,
            artifact.profile_id,
            artifact.seed,
            artifact.vehicle_count,
        )


def test_source_has_no_sumo_runtime_or_process_dependency() -> None:
    source = SOURCE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    assert not imported.intersection({"traci", "sumolib", "subprocess", "random", "numpy"})
    assert "simulationStep" not in source
    assert "netconvert" not in source
    assert "duarouter" not in source


def test_source_is_utf8_lf_without_bom_and_bounded_lines() -> None:
    raw = SOURCE_PATH.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in raw
    assert raw.endswith(b"\n")
    assert max(map(len, raw.decode("utf-8").splitlines())) <= 100
