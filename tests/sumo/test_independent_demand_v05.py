from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from cascade_pinn.sumo.demand_v05 import generate_demand_route_bundle


ROOT = Path(__file__).resolve().parents[2]
ORACLE_PATH = ROOT / "scripts" / "sumo" / "independent_demand_v05.py"
CONTRACT_PATH = (
    ROOT / "configs" / "physics" / "t2_demand_behaviour_contract_v0.5.yaml"
)
STRUCTURAL_PATH = ROOT / "configs" / "physics" / "t2_sumo_structural_contract.yaml"
CONTRACT_SHA256 = "e53b81fe2d5ad0558066e86febae50a0e332d834ec310379a2656237541d36b6"
PAYLOAD_SHA256 = "a5b029ce03c99e9978d3085a945c06d8df431b41f33bfaf8abc6be28272e15e6"
STRUCTURAL_SHA256 = "e717f076bada5bd79095ee0b63cdc6c41eadcc5e415dbcc98391e91ee73c0ca0"

FROZEN_CASES = (
    (
        "NOMINAL", 26082701,
        "019d14803670d62f8c505a34705b610539338763adb78d4c40c4e58fb15d00ee",
        "2e2b428aae02c4e8d5c20f73e2436f5ac32ec18dc3770d0b4146ebb6b7b5118d",
        806240,
    ),
    (
        "NOMINAL", 26082702,
        "a2b72058877d35219b9d97edac2db2667bcf4cad722b2f8345f101740b4f4551",
        "5c99b0edf32dba20b65ec7b6f591fa135e0b2c95f46835beb973b99fd54c9c3c",
        806240,
    ),
    (
        "NOMINAL", 26082811,
        "9973bae4be7650cf88ea36283a0f22226a552e7535d0a057f782bbe06337f5ba",
        "ff599402e5d928f1363ab3448942ba341d03b4d828556225dfbcc934d7c3cd84",
        806240,
    ),
    (
        "NOMINAL", 26082812,
        "56d2e1bad2b818f44333f7719f1a5bc6761365ee56a7af68cbc7d0bae1e1abbc",
        "a8f079096189c74bac828765437ede294cfe3d39e8128c7ac9426cb77c6e6c33",
        806240,
    ),
    (
        "NOMINAL", 26082813,
        "94c844478216795241a76ae9e09406c37287f30ca2044a6dfe91f59ccae1b70c",
        "b029058088fa1341be48b778c9ccc5c27ff7c01202fc003937ef0201aa8644ed",
        806240,
    ),
    (
        "NOMINAL", 26082814,
        "3bbf98066803eb988ad1f9de1757ea3df401e721c48f5fbaa9b69da0b5e8abbf",
        "600bed4bce83a8159d599f3b3da6914b832273998f7f062f598ae18c4d343506",
        806240,
    ),
    (
        "NOMINAL", 26082815,
        "85372948984bd930fcd2e9bbe80a209b2b44a91c7f60e196c7ea3f1d28acfedc",
        "9b2a9b735c8f897fa80f527e1d26d8997711660ec13534cfaeb858c7e5b97860",
        806240,
    ),
    (
        "HIGH", 26082811,
        "ca78f8563fa7505056d919b121f399833f203022a8dc14c0cc2ec8e53513e79d",
        "d92d3626805db72d35cf18d85b4a93e5b97ecfb533a68207e8971ce03ac57709",
        1069368,
    ),
    (
        "HIGH", 26082812,
        "867b19548fd5f8a53f9e0c0353e868f33fcf9a4aff4becb96fb030b4e0b02c53",
        "66206ba1fb379501cd3dda493fc5d008fddfa65de476c42d10f096ff69411667",
        1069366,
    ),
    (
        "HIGH", 26082813,
        "330df40be6a0e7d9e805a129782881c2ce3a47f18766a699b5357bb55ef74eb3",
        "b4594c7731f3345daeeabe74664c33007adf6300bdaaa7ed7c15f9968854224c",
        1069363,
    ),
    (
        "HIGH", 26082814,
        "b7167d4712b4112f963f4268e843af2cca7899727a156fd03ab90276320b4419",
        "df37a1ff494cd357a9b9ec25e2cb5782cd8664f83444ac1986b47871f60fc231",
        1069368,
    ),
    (
        "HIGH", 26082815,
        "8941ef3b3305a3192bc33a5ff7229da0c8c21cf06019c5b66475ff9efc3f5cae",
        "cdedfb219c2001260a96ba317426a2074c2b8c5de5a5686f0aea379d9358a9fb",
        1069365,
    ),
)

BOUNDARY_RECORDS = {
    ("NOMINAL", 26082701, "UPPER", 0): (
        "3699a3a518aee39e5c864d90ac1005d45e9278dbdee7eab1ce96d5ce65b86384",
        604, "U3", "UU_VIA_LOWER", ("u_w", "x1_down", "l_c", "x2_up", "u_e"),
    ),
    ("NOMINAL", 26082701, "UPPER", 749): (
        "e90510a572290407a0d1e22281a8fc831a52dc442b65eea12885c1d7ab2d954a",
        6592, "L3", "UL_VIA_X1", ("u_w", "x1_down", "l_c", "l_e"),
    ),
    ("NOMINAL", 26082701, "LOWER", 0): (
        "81c40419fb55947c13cd91ffe658a46cedd25c06cd0f183910389f1578a05962",
        601, "L3", "LL_VIA_UPPER", ("l_w", "x1_up", "u_c", "x2_down", "l_e"),
    ),
    ("NOMINAL", 26082701, "LOWER", 749): (
        "b47e4ee0d16e06201fccac2752699a5c2a9107cbed5bf012fae1bcbe4f92dcdc",
        6596, "U3", "LU_VIA_X1", ("l_w", "x1_up", "u_c", "u_e"),
    ),
    ("HIGH", 26082811, "UPPER", 0): (
        "e11644e8c323c5a0c0e2b490c0b949c85c15fd92055d500651d14566d47a37f9",
        605, "U3", "UU_VIA_LOWER", ("u_w", "x1_down", "l_c", "x2_up", "u_e"),
    ),
    ("HIGH", 26082811, "UPPER", 999): (
        "167705fb0e48b0066a00dc3435fc4aff74ee07e587ca63191e8038d0c263f8b9",
        6597, "U3", "UU_VIA_LOWER", ("u_w", "x1_down", "l_c", "x2_up", "u_e"),
    ),
    ("HIGH", 26082811, "LOWER", 0): (
        "5997b6942e31892e45bc22e0884e98a3ba5ceaf77163024bb442cc8161d45d8e",
        603, "L3", "LL_DIRECT", ("l_w", "l_c", "l_e"),
    ),
    ("HIGH", 26082811, "LOWER", 999): (
        "9773a094833784e18976139976170f64d28be414560bb6f821764db5e16abce8",
        6594, "U3", "LU_VIA_X2", ("l_w", "l_c", "x2_up", "u_e"),
    ),
}


def _load_oracle() -> object:
    spec = importlib.util.spec_from_file_location("t2_independent_demand_oracle", ORACLE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ORACLE = _load_oracle()


def _canonical(value: object) -> bytes:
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


_DYNAMIC_LOAD_NAMES = frozenset({"__import__", "exec", "eval", "getattr"})
_FORBIDDEN_MODULE_ROOTS = frozenset(
    {
        "cascade_pinn",
        "demand_v05",
        "importlib",
        "libsumo",
        "numpy",
        "random",
        "sumo",
        "sumolib",
        "traci",
    }
)


def _ast_dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _ast_dotted_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    return ""


def _looks_like_forbidden_module_reference(value: str) -> bool:
    normalized = value.strip().casefold().replace("\\", "/")
    if "cascade_pinn" in normalized or "demand_v05" in normalized:
        return True
    if normalized == "sumo_home" or "$sumo_home" in normalized:
        return True
    for root in _FORBIDDEN_MODULE_ROOTS - {"cascade_pinn", "demand_v05"}:
        if (
            normalized == root
            or normalized.startswith(f"{root}.")
            or normalized.startswith(f"{root}/")
            or normalized.endswith(f"/{root}")
            or f"/{root}/" in normalized
        ):
            return True
    return False


def _oracle_ast_violations(source: str) -> list[str]:
    tree = ast.parse(source)
    violations: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                for name in (alias.name, alias.asname or ""):
                    if name and _looks_like_forbidden_module_reference(name):
                        violations.append(f"import:{name}")
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
            names.extend(alias.name for alias in node.names)
            names.extend(alias.asname or "" for alias in node.names)
            for name in names:
                if name and _looks_like_forbidden_module_reference(name):
                    violations.append(f"import-from:{name}")
        elif isinstance(node, (ast.Name, ast.Attribute)):
            dotted = _ast_dotted_name(node)
            final_name = dotted.rsplit(".", 1)[-1].casefold()
            if final_name in _DYNAMIC_LOAD_NAMES:
                violations.append(f"dynamic-name:{dotted}")
            if dotted and _looks_like_forbidden_module_reference(dotted):
                violations.append(f"module-path:{dotted}")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            normalized = node.value.strip().casefold()
            if normalized in _DYNAMIC_LOAD_NAMES:
                violations.append(f"dynamic-string:{normalized}")
            if _looks_like_forbidden_module_reference(node.value):
                violations.append(f"module-string:{node.value}")
    return sorted(set(violations))


def test_oracle_authority_hashes_are_frozen_repository_known_answers() -> None:
    contract_raw = CONTRACT_PATH.read_bytes()
    structural_raw = STRUCTURAL_PATH.read_bytes()
    assert hashlib.sha256(contract_raw).hexdigest() == CONTRACT_SHA256
    assert hashlib.sha256(structural_raw).hexdigest() == STRUCTURAL_SHA256
    assert ORACLE.CONTRACT_ARTIFACT_SHA256 == CONTRACT_SHA256
    assert ORACLE.CONTRACT_PAYLOAD_SHA256 == PAYLOAD_SHA256
    assert ORACLE.STRUCTURAL_ARTIFACT_SHA256 == STRUCTURAL_SHA256
    assert ORACLE.SOFTWARE_CROSSCHECK_STATUS == (
        "AVAILABLE_SOFTWARE_CROSSCHECK_NOT_EXTERNAL"
    )
    assert len(contract_raw) == ORACLE.CONTRACT_ARTIFACT_BYTES == 39302
    assert len(structural_raw) == ORACLE.STRUCTURAL_ARTIFACT_BYTES == 66238


def test_ast_guard_keeps_oracle_implementation_dependency_free() -> None:
    oracle_source = ORACLE_PATH.read_text(encoding="utf-8")
    harness_source = Path(__file__).read_text(encoding="utf-8")
    assert _oracle_ast_violations(oracle_source) == []
    assert "from cascade_pinn.sumo.demand_v05 import" in harness_source


@pytest.mark.parametrize(
    "regression_source",
    (
        "__import__('math')\n",
        "import importlib\n",
        "exec('answer = 1')\n",
        "eval('1 + 1')\n",
        "getattr(object(), 'value')\n",
        "importlib.import_module('yaml')\n",
        "cascade_pinn.sumo.demand_v05.generate()\n",
        "traci.simulationStep()\n",
        "libsumo.start([])\n",
        "numpy.random.default_rng()\n",
        "import cascade_pinn.sumo.demand_v05\n",
        "import random\n",
        "import numpy.random\n",
        "import sumo\n",
        "import traci\n",
        "import libsumo\n",
        "import sumolib\n",
        "module = 'cascade_pinn.sumo.demand_v05'\n",
        "module = 'random.random'\n",
        "binary = '/opt/sumo/bin/sumo'\n",
        "home = 'SUMO_HOME'\n",
    ),
)
def test_ast_guard_rejects_dynamic_and_forbidden_module_regressions(
    regression_source: str,
) -> None:
    assert _oracle_ast_violations(regression_source)


def test_counter_messages_have_three_hardcoded_known_answers() -> None:
    first = ORACLE.counter_digest("DEPART_SLOT", 26082701, "NOMINAL", "UPPER", 0)
    assert first.hex() == (
        "a3cf1864b57da034bcd2f9441e4245c953b49309667302a6ca5f3c4a421a0a18"
    )
    assert ORACLE.counter_u64(
        "DEPART_SLOT", 26082701, "NOMINAL", "UPPER", 0
    ) == 11803679969182064692
    assert ORACLE.counter_digest(
        "OD_RANK", 26082815, "HIGH", "LOWER", 999
    ).hex() == (
        "c1e6e6d03f763e3b9847cd57c009a96f92ea618ae2d6fb9d8133a7aa5209f76e"
    )
    assert ORACLE.counter_digest(
        "ROUTE_RANK", 26082811, "NOMINAL", "UPPER", 17
    ).hex() == (
        "fb2403d858256a3b63f494c8e30eaab1135a0461c7d8baba1e99cbc891e499e8"
    )


@pytest.mark.parametrize(
    ("profile", "seed", "preimage_sha", "artifact_sha", "artifact_size"),
    FROZEN_CASES,
)
def test_all_12_exact_artifacts_match_golden_and_production_bytes(
    profile: str,
    seed: int,
    preimage_sha: str,
    artifact_sha: str,
    artifact_size: int,
) -> None:
    independent = ORACLE.generate_bundle(profile, seed)
    production = generate_demand_route_bundle(
        profile,
        seed,
        expected_contract_artifact_sha256=CONTRACT_SHA256,
    )
    assert independent.demand_route_bundle_sha256 == preimage_sha
    assert hashlib.sha256(independent.preimage_bytes).hexdigest() == preimage_sha
    assert independent.artifact_sha256 == artifact_sha
    assert hashlib.sha256(independent.artifact_bytes).hexdigest() == artifact_sha
    assert len(independent.artifact_bytes) == artifact_size
    assert independent.preimage_bytes == production.preimage_canonical_json_bytes
    assert independent.artifact_bytes == production.artifact_bytes
    assert independent.research_authorized is False


@pytest.mark.parametrize(
    ("profile", "seed", "source", "ordinal", "known"),
    [(*key, value) for key, value in BOUNDARY_RECORDS.items()],
)
def test_nominal_and_high_boundary_vehicle_records_are_hardcoded(
    profile: str,
    seed: int,
    source: str,
    ordinal: int,
    known: tuple[str, int, str, str, tuple[str, ...]],
) -> None:
    bundle = ORACLE.generate_bundle(profile, seed)
    row = next(
        item
        for item in bundle.preimage["planned_vehicle_records"]
        if item["source_id"] == source and item["source_ordinal"] == ordinal
    )
    row_sha, depart_step, destination, route_id, edge_ids = known
    assert hashlib.sha256(_canonical(row)).hexdigest() == row_sha
    assert row["depart_step"] == depart_step
    assert row["destination_node_id"] == destination
    assert row["initial_route_id"] == route_id
    assert tuple(row["initial_route_edge_ids"]) == edge_ids
    assert row["vehicle_id"] == f"veh_{source[0]}_{ordinal:04d}"


def test_complete_preimage_and_canonical_artifact_semantics() -> None:
    bundle = ORACLE.generate_bundle("NOMINAL", 26082701)
    preimage = bundle.preimage
    assert set(preimage) == set(ORACLE.PREIMAGE_FIELDS)
    assert len(preimage["planned_vehicle_records"]) == 1500
    assert set(preimage["behaviour_records"]) == {"common", "B0", "B1", "B2"}
    assert len(preimage["route_records"]) == 8
    assert len(preimage["movement_lane_binding_records"]) == 12
    payload = json.loads(bundle.artifact_bytes)
    supplied = payload.pop(ORACLE.BUNDLE_DIGEST_FIELD)
    assert hashlib.sha256(_canonical(payload)).hexdigest() == supplied
    assert supplied == bundle.demand_route_bundle_sha256
    assert bundle.artifact_bytes.endswith(b"\n")
    assert b"\r" not in bundle.artifact_bytes
    assert not bundle.artifact_bytes.startswith(b"\xef\xbb\xbf")


def test_strict_yaml_duplicate_and_artifact_mutations_fail_closed() -> None:
    with pytest.raises(ORACLE.IndependentDemandOracleError, match="duplicate YAML"):
        ORACLE._strict_yaml_object(b"a: 1\na: 2\n", name="duplicate fixture")
    contract_raw = CONTRACT_PATH.read_bytes()
    structural_raw = STRUCTURAL_PATH.read_bytes()
    changed_contract = bytearray(contract_raw)
    changed_contract[100] ^= 1
    with pytest.raises(ORACLE.IndependentDemandOracleError):
        ORACLE.generate_bundle_from_frozen_bytes(
            "NOMINAL",
            26082701,
            contract_raw=bytes(changed_contract),
            structural_raw=structural_raw,
        )
    changed_structural = bytearray(structural_raw)
    changed_structural[100] ^= 1
    with pytest.raises(ORACLE.IndependentDemandOracleError):
        ORACLE.generate_bundle_from_frozen_bytes(
            "NOMINAL",
            26082701,
            contract_raw=contract_raw,
            structural_raw=bytes(changed_structural),
        )


@pytest.mark.parametrize(
    ("profile", "seed"),
    (
        ("NOMINAL", 1),
        ("HIGH", 26082701),
        ("UNKNOWN", 26082701),
        ("NOMINAL", True),
    ),
)
def test_unfrozen_or_wrong_type_profile_seed_is_rejected(
    profile: object,
    seed: object,
) -> None:
    with pytest.raises(ORACLE.IndependentDemandOracleError):
        ORACLE.generate_bundle(profile, seed)


def test_yaml_text_canonicalization_is_strict() -> None:
    with pytest.raises(ORACLE.IndependentDemandOracleError):
        ORACLE._strict_yaml_object(b"a: 1\r\n", name="CR fixture")
    with pytest.raises(ORACLE.IndependentDemandOracleError):
        ORACLE._strict_yaml_object(b"\xef\xbb\xbfa: 1\n", name="BOM fixture")


def test_yaml_byte_type_and_size_limits_are_enforced() -> None:
    with pytest.raises(TypeError, match="exact bytes"):
        ORACLE._strict_yaml_object("a: 1\n", name="text fixture")
    with pytest.raises(ORACLE.IndependentDemandOracleError, match="byte count"):
        ORACLE._strict_yaml_object(
            b"a" * (ORACLE.MAX_AUTHORITY_BYTES + 1),
            name="oversize fixture",
        )


def test_yaml_depth_limit_is_enforced() -> None:
    levels = ORACLE.MAX_YAML_DEPTH + 2
    lines = [f"{'  ' * index}k{index}:" for index in range(levels)]
    lines.append(f"{'  ' * levels}leaf: 1")
    raw = ("\n".join(lines) + "\n").encode("utf-8")
    assert len(raw) < ORACLE.MAX_AUTHORITY_BYTES
    with pytest.raises(ORACLE.IndependentDemandOracleError, match="nesting"):
        ORACLE._strict_yaml_object(raw, name="deep fixture")


def test_yaml_node_limit_is_enforced() -> None:
    unit = ",".join("0" for _index in range(100))
    aliases = ",".join("*unit" for _index in range(2600))
    raw = f"unit: &unit [{unit}]\nroot: [{aliases}]\n".encode("utf-8")
    assert len(raw) < ORACLE.MAX_AUTHORITY_BYTES
    with pytest.raises(ORACLE.IndependentDemandOracleError, match="node count"):
        ORACLE._strict_yaml_object(raw, name="node-heavy fixture")


def test_yaml_string_limit_is_enforced() -> None:
    oversized = "x" * (ORACLE.MAX_STRING_UTF8_BYTES + 1)
    raw = f"value: {oversized}\n".encode("utf-8")
    assert len(raw) < ORACLE.MAX_AUTHORITY_BYTES
    with pytest.raises(ORACLE.IndependentDemandOracleError, match="string exceeds"):
        ORACLE._strict_yaml_object(raw, name="long-string fixture")


def test_yaml_value_type_limit_is_enforced() -> None:
    with pytest.raises(ORACLE.IndependentDemandOracleError, match="forbidden type float"):
        ORACLE._strict_yaml_object(b"value: 1.25\n", name="float fixture")


def test_contract_remains_draft_hold_and_db_sv_not_run() -> None:
    contract = ORACLE._frozen_contract(
        CONTRACT_PATH.read_bytes(),
        STRUCTURAL_PATH.read_bytes(),
    )
    assert contract["status"] == "DRAFT_NOT_RUN"
    assert contract["gate_decision"] == "HOLD_BEFORE_ANY_SUMO_TRAFFIC_RUN"
    assert contract["reference_implementation"]["campaign_generator_status"] == (
        "NOT_IMPLEMENTED"
    )
    micro_gates = contract["sumo_api_micro_gates"]
    assert micro_gates["status"] == "NOT_RUN"
    assert [row["gate_id"] for row in micro_gates["gates"]] == [
        f"DB-SV{index:02d}" for index in range(1, 14)
    ]
    assert all(row.get("status", "NOT_RUN") == "NOT_RUN" for row in micro_gates["gates"])
    assert contract["paired_arm_identity"]["tls_active_program_hard_gate"][
        "status"
    ] == "NOT_RUN"
    assert contract["authority"]["execution_status"] == "NOT_RUN"
    assert contract["authority"]["execution_location_policy"][
        "local_simulationStep_calls"
    ] == "FORBIDDEN"
