from __future__ import annotations

import ast
import hashlib
import io
import json
import subprocess
import sys
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest

import cascade_pinn.sumo.demand_v05 as demand_v05_module
from cascade_pinn.sumo.demand_v05 import (
    BUNDLE_DIGEST_FIELD,
    BUNDLE_SCHEMA_VERSION,
    DEFAULT_CONTRACT_PATH,
    UnverifiedDemandRouteBundle,
    VerifiedDemandRouteBundle,
    DemandV05Error,
    GENERATOR_ALGORITHM_IDS,
    generate_demand_route_bundle,
    load_demand_route_bundle,
    load_demand_v05_authority,
    round_half_even_ratio,
    sha256_counter_digest,
    sha256_counter_u64,
    verify_demand_route_bundle,
)

ROOT = Path(__file__).resolve().parents[2]
SOURCE_PATH = ROOT / "src" / "cascade_pinn" / "sumo" / "demand_v05.py"
CONTRACT_PATH = DEFAULT_CONTRACT_PATH
EXPECTED_CONTRACT_ARTIFACT_SHA256 = (
    "e53b81fe2d5ad0558066e86febae50a0e332d834ec310379a2656237541d36b6"
)
EXPECTED_CONTRACT_PAYLOAD_SHA256 = (
    "a5b029ce03c99e9978d3085a945c06d8df431b41f33bfaf8abc6be28272e15e6"
)
EXPECTED_PROJECTION_ARTIFACT_SHA256 = (
    "600d0e50b6ac85c98b1d0d8ead54cd4b39c52429b0163932d31cce6a01ac3a4e"
)
EXPECTED_PROJECTION_PAYLOAD_SHA256 = (
    "6b2ab664df3763974f79268a481dfad6785a362b027054304d75337b1d55c879"
)
AUTHORIZED = (
    ("NOMINAL", 26082701, "019d14803670d62f8c505a34705b610539338763adb78d4c40c4e58fb15d00ee"),
    ("NOMINAL", 26082702, "a2b72058877d35219b9d97edac2db2667bcf4cad722b2f8345f101740b4f4551"),
    ("NOMINAL", 26082811, "9973bae4be7650cf88ea36283a0f22226a552e7535d0a057f782bbe06337f5ba"),
    ("NOMINAL", 26082812, "56d2e1bad2b818f44333f7719f1a5bc6761365ee56a7af68cbc7d0bae1e1abbc"),
    ("NOMINAL", 26082813, "94c844478216795241a76ae9e09406c37287f30ca2044a6dfe91f59ccae1b70c"),
    ("NOMINAL", 26082814, "3bbf98066803eb988ad1f9de1757ea3df401e721c48f5fbaa9b69da0b5e8abbf"),
    ("NOMINAL", 26082815, "85372948984bd930fcd2e9bbe80a209b2b44a91c7f60e196c7ea3f1d28acfedc"),
    ("HIGH", 26082811, "ca78f8563fa7505056d919b121f399833f203022a8dc14c0cc2ec8e53513e79d"),
    ("HIGH", 26082812, "867b19548fd5f8a53f9e0c0353e868f33fcf9a4aff4becb96fb030b4e0b02c53"),
    ("HIGH", 26082813, "330df40be6a0e7d9e805a129782881c2ce3a47f18766a699b5357bb55ef74eb3"),
    ("HIGH", 26082814, "b7167d4712b4112f963f4268e843af2cca7899727a156fd03ab90276320b4419"),
    ("HIGH", 26082815, "8941ef3b3305a3192bc33a5ff7229da0c8c21cf06019c5b66475ff9efc3f5cae"),
)


def _contract_sha() -> str:
    raw = CONTRACT_PATH.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == EXPECTED_CONTRACT_ARTIFACT_SHA256
    return EXPECTED_CONTRACT_ARTIFACT_SHA256


def _generate(profile: str = "NOMINAL", seed: int = 26082701) -> VerifiedDemandRouteBundle:
    return generate_demand_route_bundle(
        profile,
        seed,
        expected_contract_artifact_sha256=_contract_sha(),
    )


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


def _rehash_artifact(payload: dict[str, object]) -> bytes:
    preimage = deepcopy(payload)
    preimage.pop(BUNDLE_DIGEST_FIELD, None)
    payload[BUNDLE_DIGEST_FIELD] = hashlib.sha256(_canonical(preimage)).hexdigest()
    return _canonical(payload)


def test_authority_requires_caller_hash_and_cross_binds_v04_movements() -> None:
    authority = load_demand_v05_authority(
        expected_contract_artifact_sha256=_contract_sha(),
    )
    contract = authority.contract
    structural = authority.structural_contract
    assert authority.contract_artifact_sha256 == _contract_sha()
    assert contract["schema_version"] == "0.5.0-DRAFT-NOT-RUN"
    assert contract["status"] == "DRAFT_NOT_RUN"
    assert contract["gate_decision"] == "HOLD_BEFORE_ANY_SUMO_TRAFFIC_RUN"
    assert contract["authority"]["execution_status"] == "NOT_RUN"
    assert contract["domain_scope"]["network_meaning"] == (
        "road_transportation_network_only"
    )
    assert authority.structural_artifact_sha256 == (
        contract["authority"]["structural_contract"]["content_sha256"]
    )
    assert contract["movement_lane_bindings"]["records"] == (
        structural["lane_movement_binding"]["movement_records"]
    )
    assert len(contract["movement_lane_bindings"]["records"]) == 12
    with pytest.raises(DemandV05Error, match="caller-bound"):
        load_demand_v05_authority(expected_contract_artifact_sha256="0" * 64)


def test_frozen_projection_is_canonical_source_bound_and_semantically_exact() -> None:
    projection_raw = demand_v05_module.DEFAULT_AUTHORITY_PROJECTION_PATH.read_bytes()
    contract_raw = CONTRACT_PATH.read_bytes()
    structural_raw = (
        demand_v05_module.DEFAULT_STRUCTURAL_CONTRACT_PATH.read_bytes()
    )
    assert hashlib.sha256(projection_raw).hexdigest() == (
        EXPECTED_PROJECTION_ARTIFACT_SHA256
    )
    projection = json.loads(projection_raw)
    assert _canonical(projection) == projection_raw
    payload = deepcopy(projection)
    embedded_payload_sha256 = payload.pop("projection_payload_sha256")
    assert embedded_payload_sha256 == EXPECTED_PROJECTION_PAYLOAD_SHA256
    assert hashlib.sha256(_canonical(payload)).hexdigest() == (
        EXPECTED_PROJECTION_PAYLOAD_SHA256
    )
    assert projection["demand_contract_artifact"] == {
        "byte_count": len(contract_raw),
        "sha256": EXPECTED_CONTRACT_ARTIFACT_SHA256,
    }
    assert projection["structural_contract_artifact"] == {
        "byte_count": len(structural_raw),
        "sha256": demand_v05_module.FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256,
    }

    projected_contract, projected_structural = (
        demand_v05_module._frozen_authority_projections(
            contract_raw,
            structural_raw,
        )
    )
    parsed_contract = demand_v05_module._parse_authority_bytes(
        contract_raw,
        expected_sha256=EXPECTED_CONTRACT_ARTIFACT_SHA256,
        name="test demand contract",
    )
    parsed_structural = demand_v05_module._parse_authority_bytes(
        structural_raw,
        expected_sha256=(
            demand_v05_module.FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256
        ),
        name="test structural contract",
        allow_float=True,
    )
    assert projected_contract == parsed_contract
    assert tuple(projected_contract) == tuple(parsed_contract)
    assert projected_structural == parsed_structural
    assert tuple(projected_structural) == tuple(parsed_structural)


def test_frozen_projection_rejects_tamper_and_rehashed_semantic_forgery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    projection_path = demand_v05_module.DEFAULT_AUTHORITY_PROJECTION_PATH
    original_raw = projection_path.read_bytes()
    contract_raw = CONTRACT_PATH.read_bytes()
    structural_raw = (
        demand_v05_module.DEFAULT_STRUCTURAL_CONTRACT_PATH.read_bytes()
    )
    candidate_path = tmp_path / "authority-projection.json"
    candidate_path.write_bytes(
        original_raw.replace(b'"schema_version"', b'"schema_versioN"', 1)
    )
    monkeypatch.setattr(
        demand_v05_module,
        "DEFAULT_AUTHORITY_PROJECTION_PATH",
        candidate_path,
    )
    with pytest.raises(DemandV05Error, match="artifact SHA-256"):
        demand_v05_module._frozen_authority_projections(
            contract_raw,
            structural_raw,
        )

    def bind_rehashed_projection(value: dict[str, object]) -> None:
        payload = deepcopy(value)
        payload.pop("projection_payload_sha256", None)
        payload_sha256 = hashlib.sha256(_canonical(payload)).hexdigest()
        value["projection_payload_sha256"] = payload_sha256
        raw = _canonical(value)
        candidate_path.write_bytes(raw)
        monkeypatch.setattr(
            demand_v05_module,
            "FROZEN_AUTHORITY_PROJECTION_ARTIFACT_SHA256",
            hashlib.sha256(raw).hexdigest(),
        )
        monkeypatch.setattr(
            demand_v05_module,
            "FROZEN_AUTHORITY_PROJECTION_PAYLOAD_SHA256",
            payload_sha256,
        )

    forged_source = json.loads(original_raw)
    forged_source["demand_contract_artifact"]["sha256"] = "0" * 64
    bind_rehashed_projection(forged_source)
    with pytest.raises(DemandV05Error, match="source binding"):
        demand_v05_module._frozen_authority_projections(
            contract_raw,
            structural_raw,
        )

    duplicate_key = json.loads(original_raw)
    demand_pairs = duplicate_key["demand_contract_projection"]["ordered_pairs"]
    demand_pairs.append(deepcopy(demand_pairs[0]))
    bind_rehashed_projection(duplicate_key)
    with pytest.raises(DemandV05Error, match="duplicate key"):
        demand_v05_module._frozen_authority_projections(
            contract_raw,
            structural_raw,
        )


def test_all_frozen_bundles_generate_under_isolated_no_site_python(
    tmp_path: Path,
) -> None:
    authorized = tuple((profile, seed) for profile, seed, _golden in AUTHORIZED)
    source_root = ROOT / "src"
    script = "\n".join(
        (
            "import json, sys",
            f"sys.path.insert(0, {str(source_root)!r})",
            "from cascade_pinn.sumo.demand_v05 import (",
            "    FROZEN_CONTRACT_ARTIFACT_SHA256, generate_demand_route_bundle,",
            ")",
            f"authorized = {authorized!r}",
            "digests = [",
            "    [profile, seed, generate_demand_route_bundle(",
            "        profile, seed,",
            "        expected_contract_artifact_sha256=(",
            "            FROZEN_CONTRACT_ARTIFACT_SHA256",
            "        ),",
            "    ).demand_route_bundle_sha256]",
            "    for profile, seed in authorized",
            "]",
            "yaml_modules = sorted(",
            "    name for name in sys.modules",
            "    if name == 'yaml' or name.startswith(('yaml.', 'ruamel'))",
            ")",
            "print(json.dumps(",
            "    {'digests': digests, 'yaml_modules': yaml_modules},",
            "    separators=(',', ':'), sort_keys=True,",
            "))",
        )
    )
    completed = subprocess.run(
        [sys.executable, "-I", "-S", "-B", "-c", script],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
        timeout=240,
    )
    assert completed.stderr == ""
    observed = json.loads(completed.stdout)
    assert observed == {
        "digests": [list(row) for row in AUTHORIZED],
        "yaml_modules": [],
    }


def test_counter_has_frozen_ascii_message_and_u64_extraction() -> None:
    digest = sha256_counter_digest("DEPART_SLOT", 26082701, "NOMINAL", "UPPER", 0)
    assert digest.hex() == (
        "a3cf1864b57da034bcd2f9441e4245c953b49309667302a6ca5f3c4a421a0a18"
    )
    assert sha256_counter_u64("DEPART_SLOT", 26082701, "NOMINAL", "UPPER", 0) == (
        11803679969182064692
    )
    assert sha256_counter_digest("OD_RANK", 26082815, "HIGH", "LOWER", 999).hex() == (
        "c1e6e6d03f763e3b9847cd57c009a96f92ea618ae2d6fb9d8133a7aa5209f76e"
    )
    assert sha256_counter_digest(
        "ROUTE_RANK", 26082811, "NOMINAL", "UPPER", 17
    ).hex() == (
        "fb2403d858256a3b63f494c8e30eaab1135a0461c7d8baba1e99cbc891e499e8"
    )
    with pytest.raises(DemandV05Error):
        sha256_counter_digest("UNKNOWN", 1, "NOMINAL", "UPPER", 0)
    with pytest.raises(DemandV05Error):
        sha256_counter_digest("OD_RANK", True, "NOMINAL", "UPPER", 0)


@pytest.mark.parametrize(
    ("numerator", "denominator", "expected"),
    ((1, 2, 0), (3, 2, 2), (5, 2, 2), (7, 2, 4), (-1, 2, 0), (-3, 2, -2),
     (4, 3, 1), (5, 3, 2)),
)
def test_round_half_even_is_exact_integer_arithmetic(
    numerator: int, denominator: int, expected: int,
) -> None:
    assert round_half_even_ratio(numerator, denominator) == expected


def test_round_half_even_rejects_bool_float_and_nonpositive_denominator() -> None:
    for numerator, denominator in ((True, 2), (1.0, 2), (1, True), (1, 0), (1, -2)):
        with pytest.raises(DemandV05Error):
            round_half_even_ratio(numerator, denominator)  # type: ignore[arg-type]


@pytest.mark.parametrize(("profile", "seed", "golden"), AUTHORIZED)
def test_all_twelve_frozen_bundle_digests(
    profile: str, seed: int, golden: str,
) -> None:
    first = _generate(profile, seed)
    second = _generate(profile, seed)
    assert first.demand_route_bundle_sha256 == golden
    assert first.preimage_canonical_json_bytes == second.preimage_canonical_json_bytes
    assert first.canonical_json_bytes() == second.canonical_json_bytes()
    assert first.canonical_json_bytes().endswith(b"\n")
    assert b"\r" not in first.canonical_json_bytes()
    assert not first.canonical_json_bytes().startswith(b"\xef\xbb\xbf")
    assert hashlib.sha256(first.preimage_canonical_json_bytes).hexdigest() == golden


@pytest.mark.parametrize(
    ("profile", "seed", "per_source", "total", "width"),
    (("NOMINAL", 26082811, 750, 1500, 8), ("HIGH", 26082811, 1000, 2000, 6)),
)
def test_complete_vehicle_table_invariants(
    profile: str,
    seed: int,
    per_source: int,
    total: int,
    width: int,
) -> None:
    preimage = _generate(profile, seed).preimage
    rows = preimage["planned_vehicle_records"]
    routes = {row["route_id"]: row for row in preimage["route_records"]}
    assert preimage["bundle_schema_version"] == BUNDLE_SCHEMA_VERSION
    assert preimage["generator_algorithm_ids"] == GENERATOR_ALGORITHM_IDS
    assert len(rows) == total
    assert len({row["vehicle_id"] for row in rows}) == total
    assert rows == sorted(
        rows,
        key=lambda row: (row["depart_step"], row["source_order"], row["source_ordinal"]),
    )
    expected_fields = set(rows[0])
    assert len(expected_fields) == 21
    for source_id, source_code in (("UPPER", "U"), ("LOWER", "L")):
        source_rows = [row for row in rows if row["source_id"] == source_id]
        assert len(source_rows) == per_source
        assert {row["source_ordinal"] for row in source_rows} == set(range(per_source))
        assert {row["vehicle_id"] for row in source_rows} == {
            f"veh_{source_code}_{ordinal:04d}" for ordinal in range(per_source)
        }
        assert len({row["depart_step"] for row in source_rows}) == per_source
        destination_counts = Counter(row["destination_node_id"] for row in source_rows)
        assert sorted(destination_counts.values()) == [per_source // 2, per_source // 2]
        route_by_destination: dict[str, Counter[str]] = defaultdict(Counter)
        for row in source_rows:
            ordinal = row["source_ordinal"]
            assert 600 + ordinal * width <= row["depart_step"]
            assert row["depart_step"] < 600 + (ordinal + 1) * width
            assert 300000 <= row["depart_time_ms"] < 3300000
            assert row["depart_time_ms"] == row["depart_step"] * 500
            assert row["depart_time_seconds_decimal"].endswith((".0", ".5"))
            route = routes[row["initial_route_id"]]
            assert route["source_id"] == source_id
            assert route["destination_node_id"] == row["destination_node_id"]
            assert route["sink_edge_id"] == row["sink_edge_id"]
            assert route["edge_ids"] == row["initial_route_edge_ids"]
            route_by_destination[row["destination_node_id"]][row["initial_route_id"]] += 1
        for counts in route_by_destination.values():
            assert len(counts) == 2
            assert max(counts.values()) - min(counts.values()) <= 1


def test_bundle_embeds_complete_frozen_records_and_all_behaviours() -> None:
    authority = load_demand_v05_authority(
        expected_contract_artifact_sha256=_contract_sha(),
    ).contract
    preimage = _generate().preimage
    assert preimage["vehicle_type_record"] == authority["vehicle_type_record"]
    assert preimage["movement_lane_binding_records"] == (
        authority["movement_lane_bindings"]["records"]
    )
    assert preimage["route_records"] == sorted(
        authority["route_universe"]["records"], key=lambda row: row["route_id"]
    )
    assert preimage["behaviour_records"] == authority["behaviours"]
    assert set(preimage["behaviour_records"]) == {"common", "B0", "B1", "B2"}
    assert preimage["behaviour_records"]["B0"]["postlaunch_route_mutator_calls"] == 0


def test_seed_separation_and_arm_independent_input_bytes() -> None:
    first = _generate("NOMINAL", 26082701)
    repeat_for_event_arm = _generate("NOMINAL", 26082701)
    other_seed = _generate("NOMINAL", 26082702)
    assert first.artifact_bytes == repeat_for_event_arm.artifact_bytes
    assert first.artifact_bytes != other_seed.artifact_bytes
    assert first.demand_route_bundle_sha256 != other_seed.demand_route_bundle_sha256


def test_strict_load_and_verify_round_trip() -> None:
    bundle = _generate()
    loaded = load_demand_route_bundle(
        bundle.artifact_bytes,
        expected_contract_artifact_sha256=_contract_sha(),
    )
    verified = verify_demand_route_bundle(
        bundle.artifact_bytes,
        expected_contract_artifact_sha256=_contract_sha(),
    )
    assert loaded == bundle
    assert verified == bundle
    copied = bundle.preimage
    copied["seed"] = 0
    assert bundle.preimage["seed"] == 26082701


def test_generator_rejects_unfrozen_profile_seed_and_exact_types() -> None:
    for profile, seed in (
        ("NOMINAL", 1),
        ("HIGH", 26082701),
        ("UNKNOWN", 26082701),
        ("NOMINAL", True),
        ("NOMINAL", -1),
    ):
        with pytest.raises(DemandV05Error):
            generate_demand_route_bundle(
                profile,  # type: ignore[arg-type]
                seed,
                expected_contract_artifact_sha256=_contract_sha(),
            )


def test_loader_rejects_duplicate_extra_missing_and_noncanonical_bytes() -> None:
    raw = _generate().artifact_bytes
    duplicate = raw.replace(
        b'{"behaviour_records":',
        b'{"behaviour_records":null,"behaviour_records":',
        1,
    )
    payload = json.loads(raw)
    extra = deepcopy(payload)
    extra["unexpected"] = 1
    missing = deepcopy(payload)
    missing.pop("route_records")
    malformed = (
        duplicate,
        _canonical(extra),
        _canonical(missing),
        b"\xef\xbb\xbf" + raw,
        raw.replace(b"\n", b"\r\n"),
        raw[:-1],
        json.dumps(payload, indent=2).encode("utf-8") + b"\n",
        raw + b"\n",
    )
    for candidate in malformed:
        with pytest.raises(DemandV05Error):
            load_demand_route_bundle(
                candidate,
                expected_contract_artifact_sha256=_contract_sha(),
            )


def test_loader_rejects_digest_tampering() -> None:
    payload = _generate().artifact_payload()
    payload[BUNDLE_DIGEST_FIELD] = "0" * 64
    with pytest.raises(DemandV05Error, match="digest"):
        load_demand_route_bundle(
            _canonical(payload),
            expected_contract_artifact_sha256=_contract_sha(),
        )


def test_loader_rejects_rehashed_semantic_forgeries() -> None:
    original = _generate().artifact_payload()
    forgeries: list[dict[str, object]] = []

    depart = deepcopy(original)
    depart["planned_vehicle_records"][0]["depart_time_ms"] += 500  # type: ignore[index]
    forgeries.append(depart)

    source_order = deepcopy(original)
    source_order["source_records"].reverse()  # type: ignore[union-attr]
    forgeries.append(source_order)

    count = deepcopy(original)
    count["planned_vehicle_records"].pop()  # type: ignore[union-attr]
    forgeries.append(count)

    route = deepcopy(original)
    route_row = route["planned_vehicle_records"][0]  # type: ignore[index]
    route_row["initial_route_edge_ids"] = ["u_w", "u_e"]
    forgeries.append(route)

    destination = deepcopy(original)
    destination_row = destination["planned_vehicle_records"][0]  # type: ignore[index]
    first_destination = destination_row["destination_node_id"]
    destination_row["destination_node_id"] = (
        "U3" if first_destination == "L3" else "L3"
    )
    forgeries.append(destination)

    seed = deepcopy(original)
    seed["seed"] = 26082811
    forgeries.append(seed)

    profile = deepcopy(original)
    profile["profile_id"] = "HIGH"
    forgeries.append(profile)

    algorithm = deepcopy(original)
    algorithm["generator_algorithm_ids"]["counter"] = "forged"  # type: ignore[index]
    forgeries.append(algorithm)

    behaviour = deepcopy(original)
    behaviour["behaviour_records"].pop("B2")  # type: ignore[union-attr]
    forgeries.append(behaviour)

    movement = deepcopy(original)
    movement["movement_lane_binding_records"][0]["to_lane"] = "u_c_0"  # type: ignore[index]
    forgeries.append(movement)

    for forged in forgeries:
        with pytest.raises(DemandV05Error):
            load_demand_route_bundle(
                _rehash_artifact(forged),
                expected_contract_artifact_sha256=_contract_sha(),
            )


def test_loader_rejects_float_even_when_rehashed() -> None:
    payload = _generate().artifact_payload()
    payload["seed"] = 26082701.0
    raw = _rehash_artifact(payload)
    with pytest.raises(DemandV05Error, match="floating"):
        load_demand_route_bundle(
            raw,
            expected_contract_artifact_sha256=_contract_sha(),
        )


def test_bundle_constructor_rejects_noncanonical_and_wrong_hash() -> None:
    bundle = _generate()
    with pytest.raises(DemandV05Error):
        UnverifiedDemandRouteBundle(
            bundle.preimage_canonical_json_bytes[:-1],
            bundle.demand_route_bundle_sha256,
        )
    with pytest.raises(DemandV05Error):
        UnverifiedDemandRouteBundle(bundle.preimage_canonical_json_bytes, "f" * 64)


def test_self_hashed_unverified_object_is_never_mistaken_for_verified() -> None:
    verified = _generate()
    preimage = verified.preimage
    preimage["seed"] = 0
    preimage_bytes = _canonical(preimage)
    unverified = UnverifiedDemandRouteBundle(
        preimage_bytes,
        hashlib.sha256(preimage_bytes).hexdigest(),
    )
    assert type(verified) is VerifiedDemandRouteBundle
    assert not isinstance(unverified, VerifiedDemandRouteBundle)
    with pytest.raises(DemandV05Error):
        verify_demand_route_bundle(
            unverified,  # type: ignore[arg-type]
            expected_contract_artifact_sha256=_contract_sha(),
        )
    with pytest.raises(DemandV05Error, match="issued only"):
        VerifiedDemandRouteBundle(
            verified.preimage_canonical_json_bytes,
            verified.demand_route_bundle_sha256,
        )


def test_implementation_has_no_stochastic_or_sumo_dependency() -> None:
    source = SOURCE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    assert "random" not in imported
    assert "numpy" not in imported
    assert "traci" not in imported
    assert "sumolib" not in imported
    assert "traci.simulationStep" not in source


def test_source_and_artifacts_are_utf8_lf_without_bom() -> None:
    raw = SOURCE_PATH.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in raw
    assert raw.endswith(b"\n")
    assert max(map(len, raw.decode("utf-8").splitlines())) <= 100


def _write_self_consistent_mutated_contract(
    tmp_path: Path,
    mutator: object,
) -> tuple[Path, str]:
    try:
        import yaml
    except ImportError:
        from ruamel.yaml import YAML

        codec = YAML()
        codec.preserve_quotes = True
        data = codec.load(CONTRACT_PATH.read_text(encoding="utf-8"))
        mutator(data)  # type: ignore[operator]
        payload = deepcopy(data)
        payload.pop("contract_payload_sha256")
        data["contract_payload_sha256"] = hashlib.sha256(_canonical(payload)).hexdigest()
        stream = io.StringIO()
        codec.dump(data, stream)
        text = stream.getvalue()
    else:
        data = yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))
        mutator(data)  # type: ignore[operator]
        payload = deepcopy(data)
        payload.pop("contract_payload_sha256")
        data["contract_payload_sha256"] = hashlib.sha256(_canonical(payload)).hexdigest()
        text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
    raw = text.replace("\r\n", "\n").encode("utf-8")
    path = tmp_path / "mutated-v05.yaml"
    path.write_bytes(raw)
    return path, hashlib.sha256(raw).hexdigest()


def _server_policy_mutation(data: dict[str, object]) -> None:
    policy = data["authority"]["execution_location_policy"]  # type: ignore[index]
    policy["local_SUMO_traffic_runs"] = "ALLOWED"  # type: ignore[index]


def _missing_algorithm_mutation(data: dict[str, object]) -> None:
    bundle = data["bundle_contract"]  # type: ignore[assignment]
    bundle.pop("generator_algorithm_ids")  # type: ignore[union-attr]


def _topology_length_mutation(data: dict[str, object]) -> None:
    edges = data["road_edge_records"]["records"]  # type: ignore[index]
    next(row for row in edges if row["edge_id"] == "u_c")["length_m"] = 501


def _duplicate_od_mapping_mutation(data: dict[str, object]) -> None:
    mapping = data["od_and_initial_route_assignment"]["mapping"]  # type: ignore[index]
    mapping.append(deepcopy(mapping[0]))


def _db_gate_order_mutation(data: dict[str, object]) -> None:
    gates = data["sumo_api_micro_gates"]["gates"]  # type: ignore[index]
    gates[0], gates[1] = gates[1], gates[0]


def _failure_governance_mutation(data: dict[str, object]) -> None:
    governance = data["failure_governance"]  # type: ignore[assignment]
    governance["current_campaign_status"] = "PASS"  # type: ignore[index]


def _counter_separator_mutation(data: dict[str, object]) -> None:
    counter = data["hash_counter"]  # type: ignore[assignment]
    counter["separator"] = ":"  # type: ignore[index]


def _nested_behaviour_schema_mutation(data: dict[str, object]) -> None:
    dijkstra = data["behaviours"]["B2"]["dijkstra"]  # type: ignore[index]
    dijkstra["unexpected"] = "forged"


def _bool_source_order_mutation(data: dict[str, object]) -> None:
    sources = data["source_records"]["records"]  # type: ignore[index]
    sources[0]["source_order"] = False


def _db_sv01_assumption_mutation(data: dict[str, object]) -> None:
    gates = data["sumo_api_micro_gates"]["gates"]  # type: ignore[index]
    gates[0]["assumption"] = "forged"


def _db_sv01_observation_scope_mutation(data: dict[str, object]) -> None:
    gates = data["sumo_api_micro_gates"]["gates"]  # type: ignore[index]
    observation = gates[0]["observation_contract"]
    observation["comparison_semantics"]["binary64_fields"] = "tolerant"


def _paired_difference_mutation(data: dict[str, object]) -> None:
    paired = data["paired_arm_identity"]  # type: ignore[assignment]
    paired["only_exogenous_pair_difference"] = "seed"  # type: ignore[index]


def _tls_pass_condition_mutation(data: dict[str, object]) -> None:
    paired = data["paired_arm_identity"]  # type: ignore[assignment]
    gate = paired["tls_active_program_hard_gate"]  # type: ignore[index]
    gate["pass_condition"] = "forged"


@pytest.mark.parametrize(
    "mutator",
    (
        _server_policy_mutation,
        _missing_algorithm_mutation,
        _topology_length_mutation,
        _duplicate_od_mapping_mutation,
        _db_gate_order_mutation,
        _failure_governance_mutation,
        _counter_separator_mutation,
        _nested_behaviour_schema_mutation,
        _bool_source_order_mutation,
        _db_sv01_assumption_mutation,
        _db_sv01_observation_scope_mutation,
        _paired_difference_mutation,
        _tls_pass_condition_mutation,
    ),
)
def test_self_consistent_authority_drift_is_rejected(
    tmp_path: Path,
    mutator: object,
) -> None:
    path, digest = _write_self_consistent_mutated_contract(tmp_path, mutator)
    with pytest.raises(DemandV05Error):
        demand_v05_module.load_demand_v05_authority_for_test(
            expected_contract_artifact_sha256=digest,
            contract_path=path,
        )


def test_counter_rejects_separator_controls_nfd_and_surrogate() -> None:
    ambiguous = ("UP|PER", "UP\x00PER", "UP\x1fPER", "U\u0308PPER", "UP\ud800PER")
    for source_id in ambiguous:
        with pytest.raises(DemandV05Error):
            sha256_counter_digest("OD_RANK", 0, "NOMINAL", source_id, 0)


def test_contract_payload_and_execution_gates_are_independently_pinned() -> None:
    authority = load_demand_v05_authority(
        expected_contract_artifact_sha256=EXPECTED_CONTRACT_ARTIFACT_SHA256,
    ).contract
    payload = deepcopy(authority)
    embedded = payload.pop("contract_payload_sha256")
    assert embedded == EXPECTED_CONTRACT_PAYLOAD_SHA256
    assert hashlib.sha256(_canonical(payload)).hexdigest() == embedded
    policy = authority["authority"]["execution_location_policy"]
    assert policy["local_simulationStep_calls"] == "FORBIDDEN"
    assert policy["local_SUMO_traffic_runs"] == "FORBIDDEN"
    assert authority["reference_implementation"]["campaign_generator_status"] == (
        "NOT_IMPLEMENTED"
    )
    assert authority["reference_implementation"]["campaign_generator_source_sha256"] is None
    tls_gate = authority["paired_arm_identity"]["tls_active_program_hard_gate"]
    assert tls_gate["status"] == "NOT_RUN"
    assert tls_gate["execution_location"] == "SERVER_ONLY"
    assert authority["sumo_api_micro_gates"]["status"] == "NOT_RUN"
    assert [row["gate_id"] for row in authority["sumo_api_micro_gates"]["gates"]] == [
        f"DB-SV{index:02d}" for index in range(1, 14)
    ]
    db_sv01 = authority["sumo_api_micro_gates"]["gates"][0]
    assert db_sv01["observation_contract"]["formal_coverage"] == {
        "profile_seed_route_XML_artifacts_per_environment": 12,
        "frozen_server_environments": 2,
        "independent_zero_step_sessions_total": 24,
        "canary_sessions_count_as_formal_evidence": False,
    }
    assert db_sv01["observation_contract"]["source_bytes_and_native_load_only"] == [
        "vType.carFollowModel",
        "vType.numeric_XML_lexemes",
        "vehicle.type",
        "vehicle.route",
        "vehicle.depart",
        "vehicle.departLane",
        "vehicle.departPos",
        "vehicle.departSpeed",
        "vehicle.arrivalLane",
        "vehicle.arrivalPos",
        "vehicle.arrivalSpeed",
    ]
    assert authority["sumo_api_micro_gates"]["gates"][-1]["status"] == "NOT_RUN"
    assert authority["failure_governance"]["current_smoke_status"] == "NOT_RUN"
    assert authority["failure_governance"]["current_campaign_status"] == "NOT_RUN"


def test_repository_known_answer_vehicle_records_and_complete_artifact() -> None:
    nominal = _generate("NOMINAL", 26082701)
    assert hashlib.sha256(nominal.artifact_bytes).hexdigest() == (
        "2e2b428aae02c4e8d5c20f73e2436f5ac32ec18dc3770d0b4146ebb6b7b5118d"
    )
    expected_record_hashes = {
        ("UPPER", 0): "3699a3a518aee39e5c864d90ac1005d45e9278dbdee7eab1ce96d5ce65b86384",
        ("UPPER", 749): "e90510a572290407a0d1e22281a8fc831a52dc442b65eea12885c1d7ab2d954a",
        ("LOWER", 0): "81c40419fb55947c13cd91ffe658a46cedd25c06cd0f183910389f1578a05962",
        ("LOWER", 749): "b47e4ee0d16e06201fccac2752699a5c2a9107cbed5bf012fae1bcbe4f92dcdc",
    }
    rows = nominal.preimage["planned_vehicle_records"]
    for key, digest in expected_record_hashes.items():
        row = next(
            item
            for item in rows
            if (item["source_id"], item["source_ordinal"]) == key
        )
        assert hashlib.sha256(_canonical(row)).hexdigest() == digest

    high = _generate("HIGH", 26082811)
    high_record_hashes = {
        ("UPPER", 0): "e11644e8c323c5a0c0e2b490c0b949c85c15fd92055d500651d14566d47a37f9",
        ("UPPER", 999): "167705fb0e48b0066a00dc3435fc4aff74ee07e587ca63191e8038d0c263f8b9",
        ("LOWER", 0): "5997b6942e31892e45bc22e0884e98a3ba5ceaf77163024bb442cc8161d45d8e",
        ("LOWER", 999): "9773a094833784e18976139976170f64d28be414560bb6f821764db5e16abce8",
    }
    high_rows = high.preimage["planned_vehicle_records"]
    for key, digest in high_record_hashes.items():
        row = next(
            item
            for item in high_rows
            if (item["source_id"], item["source_ordinal"]) == key
        )
        assert hashlib.sha256(_canonical(row)).hexdigest() == digest


def test_nested_nfd_surrogate_nan_and_wrong_type_are_demand_errors() -> None:
    raw = _generate().artifact_bytes
    payload = json.loads(raw)
    nfd = deepcopy(payload)
    nfd["planned_vehicle_records"][0]["vehicle_id"] = "ve\u0301h"
    wrong_type = deepcopy(payload)
    wrong_type["planned_vehicle_records"] = {}
    candidates = (
        _rehash_artifact(nfd),
        _canonical(wrong_type),
        raw.replace(b'"seed":26082701', b'"seed":NaN', 1),
        raw.replace(b'"profile_id":"NOMINAL"', b'"profile_id":"\\ud800"', 1),
    )
    for candidate in candidates:
        with pytest.raises(DemandV05Error):
            load_demand_route_bundle(
                candidate,
                expected_contract_artifact_sha256=_contract_sha(),
            )

def test_production_authority_is_factory_only_and_cannot_be_rerooted(
    tmp_path: Path,
) -> None:
    with pytest.raises(DemandV05Error, match="factory-issued"):
        demand_v05_module.DemandV05Authority()
    authority = load_demand_v05_authority(
        expected_contract_artifact_sha256=EXPECTED_CONTRACT_ARTIFACT_SHA256,
    )
    with pytest.raises(AttributeError, match="immutable"):
        authority._production_frozen = False  # type: ignore[misc]
    rerooted = tmp_path / "rerooted-v05.yaml"
    rerooted.write_bytes(CONTRACT_PATH.read_bytes())
    with pytest.raises(DemandV05Error, match="re-rooted"):
        load_demand_v05_authority(
            expected_contract_artifact_sha256=EXPECTED_CONTRACT_ARTIFACT_SHA256,
            contract_path=rerooted,
        )


def test_generation_revalidates_even_an_object_new_authority_forgery() -> None:
    authority = load_demand_v05_authority(
        expected_contract_artifact_sha256=EXPECTED_CONTRACT_ARTIFACT_SHA256,
    )
    forged = object.__new__(demand_v05_module.DemandV05Authority)
    for field_name in authority.__slots__:
        object.__setattr__(forged, field_name, getattr(authority, field_name))
    object.__setattr__(forged, "_contract_json_bytes", b"{}\n")
    with pytest.raises(DemandV05Error, match="parsed authority bytes drifted"):
        demand_v05_module._generate(forged, profile_id="NOMINAL", seed=26082701)


def test_module_hard_pins_authorities_and_software_crosscheck_boundary() -> None:
    assert demand_v05_module.FROZEN_CONTRACT_ARTIFACT_SHA256 == (
        EXPECTED_CONTRACT_ARTIFACT_SHA256
    )
    assert demand_v05_module.FROZEN_CONTRACT_PAYLOAD_SHA256 == (
        EXPECTED_CONTRACT_PAYLOAD_SHA256
    )
    assert demand_v05_module.FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256 == (
        "e717f076bada5bd79095ee0b63cdc6c41eadcc5e415dbcc98391e91ee73c0ca0"
    )
    assert demand_v05_module.SECOND_IMPLEMENTATION_STATUS == (
        "AVAILABLE_SOFTWARE_CROSSCHECK_NOT_EXTERNAL"
    )
    assert (
        demand_v05_module.SECOND_IMPLEMENTATION_EXTERNAL_INDEPENDENT_EVIDENCE
        is False
    )
    stale_name = "SECOND_IMPLEMENTATION_" + "NOT_" + "AVAILABLE"
    assert not hasattr(demand_v05_module, stale_name)
    assert stale_name not in demand_v05_module.__all__
    assert "SECOND_IMPLEMENTATION_STATUS" in demand_v05_module.__all__
    assert (
        "SECOND_IMPLEMENTATION_EXTERNAL_INDEPENDENT_EVIDENCE"
        in demand_v05_module.__all__
    )


def test_software_crosscheck_status_is_byte_and_digest_neutral() -> None:
    nominal = _generate("NOMINAL", 26082701)
    assert nominal.demand_route_bundle_sha256 == (
        "019d14803670d62f8c505a34705b610539338763adb78d4c40c4e58fb15d00ee"
    )
    assert hashlib.sha256(nominal.artifact_bytes).hexdigest() == (
        "2e2b428aae02c4e8d5c20f73e2436f5ac32ec18dc3770d0b4146ebb6b7b5118d"
    )
    assert len(nominal.artifact_bytes) == 806240
    assert b"AVAILABLE_SOFTWARE_CROSSCHECK_NOT_EXTERNAL" not in nominal.artifact_bytes


def test_verified_result_cannot_be_replaced_or_reissued_with_module_seal() -> None:
    verified = _generate()
    preimage = verified.preimage
    preimage["seed"] = 0
    preimage_bytes = _canonical(preimage)
    digest = hashlib.sha256(preimage_bytes).hexdigest()
    with pytest.raises((DemandV05Error, TypeError)):
        replace(
            verified,
            _preimage_bytes=preimage_bytes,
            demand_route_bundle_sha256=digest,
        )
    assert not hasattr(demand_v05_module, "_VERIFICATION_SEAL")
    with pytest.raises((DemandV05Error, TypeError)):
        VerifiedDemandRouteBundle(preimage_bytes, digest)


def test_pair_facing_verify_accepts_only_bytes_and_regenerates() -> None:
    bundle = _generate()
    result = verify_demand_route_bundle(
        bundle.artifact_bytes,
        expected_contract_artifact_sha256=EXPECTED_CONTRACT_ARTIFACT_SHA256,
    )
    assert type(result) is VerifiedDemandRouteBundle
    with pytest.raises(DemandV05Error):
        verify_demand_route_bundle(
            bundle,  # type: ignore[arg-type]
            expected_contract_artifact_sha256=EXPECTED_CONTRACT_ARTIFACT_SHA256,
        )


def test_generator_algorithm_mapping_is_deeply_immutable() -> None:
    with pytest.raises(TypeError):
        GENERATOR_ALGORITHM_IDS["counter"] = "forged"  # type: ignore[index]
    assert GENERATOR_ALGORITHM_IDS["counter"] == "T2-SHA256-COUNTER-v1"


def test_strict_json_resource_limits_fail_closed() -> None:
    oversized = b"{" + b'"x":"' + b"a" * 2_500_000 + b'"}\n'
    deep = b'{"x":' + b"[" * 80 + b"0" + b"]" * 80 + b"}\n"
    long_integer = b'{"seed":123456789012345678901234567890}\n'
    excessive_cardinality = _canonical({"x": [0] * 100_001})
    for raw in (oversized, deep, long_integer, excessive_cardinality):
        with pytest.raises(DemandV05Error, match="resource"):
            load_demand_route_bundle(
                raw,
                expected_contract_artifact_sha256=EXPECTED_CONTRACT_ARTIFACT_SHA256,
            )
    high = _generate("HIGH", 26082811)
    assert len(high.artifact_bytes) < demand_v05_module.MAX_BUNDLE_BYTES
    assert load_demand_route_bundle(
        high.artifact_bytes,
        expected_contract_artifact_sha256=EXPECTED_CONTRACT_ARTIFACT_SHA256,
    ) == high

def test_strict_yaml_resource_limits_fail_closed(tmp_path: Path) -> None:
    candidates = (
        b"{" + b'"x":"' + b"a" * 600_000 + b'"}\n',
        b'{"x":' + b"[" * 80 + b"0" + b"]" * 80 + b"}\n",
        b'{"x":123456789012345678901234567890}\n',
        _canonical({"x": [0] * 10_001}),
        b"{" + b'"x":"' + b"a" * 100_001 + b'"}\n',
    )
    for index, raw in enumerate(candidates):
        path = tmp_path / f"resource-{index}.yaml"
        path.write_bytes(raw)
        with pytest.raises(DemandV05Error, match="resource"):
            demand_v05_module.load_demand_v05_authority_for_test(
                expected_contract_artifact_sha256=hashlib.sha256(raw).hexdigest(),
                contract_path=path,
            )
