from __future__ import annotations

import base64
import copy
import hashlib
import json
import pickle
import runpy
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

import pytest

from cascade_pinn.sumo.run_evidence_v05 import (
    FIRST_STEP_AUTHORIZATION_STATUS,
    GLOBAL_PAIR_RUN_ARM_LEDGER_ID,
    GLOBAL_PAIR_RUN_ARM_LEDGER_PATH,
    PAIR_ATTESTATION_PATH,
    PAIR_EVIDENCE_ROLE,
    PAIR_GLOBAL_UNIQUENESS_STATUS,
    PAIR_LEDGER_EVIDENCE_STATUS,
    PAIR_RAW_BUNDLE_SCHEMA_VERSION,
    PRELAUNCH_RAW_BUNDLE_SCHEMA_VERSION,
    PAIR_RUN_ARM_LEDGER_SCHEMA_VERSION,
    PAIR_RUNTIME_ATTESTATION_STATUS,
    PAIR_SERVER_GATE_STATUS,
    SHARED_AUTHORITY_PATH,
    SIX_BOUNDARY_TIMES_MS,
    ArmLaunchEvidenceV05,
    ArtifactReceiptV05,
    DurableArtifactV05,
    PairPrelaunchAttestation,
    RunEvidenceV05Error,
    SharedPairedInputAuthority,
    VerifiedPairPrelaunchAttestation,
    VerifiedPairPrelaunchRawBoundary,
    VerifiedSharedPairedInputAuthority,
    canonical_json_bytes,
    load_canonical_json_object,
    _verify_assembled_pair_prelaunch_attestation_bytes,
    _verify_assembled_shared_paired_input_authority_bytes,
    verify_pair_prelaunch_attestation_bytes,
)
from cascade_pinn.sumo.adapter_plan import build_adapter_plan_template
from cascade_pinn.sumo.demand_v05 import (
    FROZEN_CONTRACT_ARTIFACT_SHA256,
    verify_demand_route_bundle,
)
from cascade_pinn.sumo.event_schedule import (
    BaselineLaneState,
    BaselineSnapshot,
    PairMember,
    Severity,
)
from cascade_pinn.sumo.initial_state_v05 import (
    development_initial_state_raw_bundle_bytes,
    reverify_development_execution_receipt_chain_bytes,
)
from cascade_pinn.sumo.route_xml_v05 import render_route_xml_v05
from cascade_pinn.sumo.server_runtime_v05 import (
    verify_server_runtime_lock_bytes,
)
from cascade_pinn.sumo.run_manifest import (
    EXECUTION_TRACE_SCHEMA_VERSION,
    LAUNCH_ARTIFACT_NAME,
    PLAN_TEMPLATE_SCHEMA_VERSION,
    LaunchManifest,
    ManifestArtifactReceipt,
    verify_launch_manifest_bytes,
)


ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = (
    ROOT / "configs" / "physics" / "t2_demand_behaviour_contract_v0.5.yaml"
)
REFERENCE_PATH = (
    ROOT / "tests" / "sumo" / "test_t2_demand_behaviour_contract_v05.py"
)
INITIAL_STATE_TEST_PATH = (
    ROOT / "tests" / "sumo" / "test_initial_state_v05.py"
)
STRUCTURAL_CONTRACT_PATH = (
    ROOT / "configs" / "physics" / "t2_sumo_structural_contract.yaml"
)
RUNTIME_LOCK_PATH = (
    ROOT / "configs" / "environments"
    / "t2_sumo_server_runtime_lock_v0.1.yaml"
)
EXPECTED_CONTRACT_BYTES_SHA256 = hashlib.sha256(
    CONTRACT_PATH.read_bytes()
).hexdigest()
SOURCE_COMMIT = "a" * 40
SEVERITY = "PARTIAL_ONE_OF_TWO_LANES"
PHASES = (
    ("28.00", "GGr", "CORRIDOR_GREEN"),
    ("3.00", "yyr", "CORRIDOR_YELLOW"),
    ("2.00", "rrr", "ALL_RED_1"),
    ("22.00", "rrG", "CONNECTOR_GREEN"),
    ("3.00", "rry", "CONNECTOR_YELLOW"),
    ("2.00", "rrr", "ALL_RED_2"),
)


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _receipt(
    raw: bytes,
    path: str,
    sequence: int,
    *,
    record_count: int = 1,
    closed: bool = True,
    acknowledged: bool = True,
    digest: str | None = None,
) -> ArtifactReceiptV05:
    return ArtifactReceiptV05(
        relative_path=path,
        byte_count=len(raw),
        record_count=record_count,
        sha256=_sha(raw) if digest is None else digest,
        durability_sequence=sequence,
        closed=closed,
        acknowledged=acknowledged,
    )


def _artifact(
    raw: bytes,
    path: str,
    sequence: int,
    *,
    record_count: int = 1,
) -> DurableArtifactV05:
    return DurableArtifactV05(
        raw,
        _receipt(
            raw,
            path,
            sequence,
            record_count=record_count,
        ),
    )


@lru_cache(maxsize=None)
def _bundle_bytes(profile_id: str, seed: int) -> bytes:
    namespace = runpy.run_path(str(REFERENCE_PATH))
    contract_raw = CONTRACT_PATH.read_bytes()
    contract = namespace["_strict_yaml_load"](contract_raw.decode("utf-8"))
    preimage = namespace["_bundle_preimage"](contract, profile_id, seed)
    digest = _sha(canonical_json_bytes(preimage))
    return canonical_json_bytes(
        {
            **preimage,
            "demand_route_bundle_sha256": digest,
        }
    )


def _tls_plan_bytes(plan_id: str = "OFFSET_0") -> bytes:
    offsets = {
        "L1": "15.00",
        "L2": "45.00",
        "U1": "0.00",
        "U2": "30.00",
    }
    active = [
        {"program_id": plan_id, "tls_id": tls_id}
        for tls_id in ("L1", "L2", "U1", "U2")
    ]
    programs = []
    for tls_id in ("L1", "L2", "U1", "U2"):
        for program_id in ("OFFSET_0", "OFFSET_STAGGERED"):
            programs.append(
                {
                    "offset_seconds_decimal": (
                        "0.00"
                        if program_id == "OFFSET_0"
                        else offsets[tls_id]
                    ),
                    "phase_records": [
                        {
                            "duration_seconds_decimal": duration,
                            "name": name,
                            "phase_index": index,
                            "state": state,
                        }
                        for index, (duration, state, name) in enumerate(PHASES)
                    ],
                    "program_id": program_id,
                    "tls_id": tls_id,
                }
            )
    active_records = [
        row for row in programs if row["program_id"] == plan_id
    ]
    initial_hash = _sha(
        canonical_json_bytes(
            {
                "active_program_by_tls": active,
                "active_program_records": active_records,
            }
        )
    )
    preimage = {
        "active_program_by_tls": active,
        "program_records": programs,
        "schema_version": "T2-TLS-PLAN-v0.5.0",
        "tls_initial_state_sha256": initial_hash,
        "tls_plan_id": plan_id,
    }
    return canonical_json_bytes(
        {
            **preimage,
            "tls_plan_sha256": _sha(canonical_json_bytes(preimage)),
        }
    )


def _schedule_bytes() -> bytes:
    preimage = {
        "boundary_times_ms": list(SIX_BOUNDARY_TIMES_MS),
        "campaign_end_ms": 4_500_000,
        "event_onset_ms": 1_500_000,
        "impairment_end_ms": 2_400_000,
        "recovery_e50_ms": 2_550_000,
        "recovery_e75_ms": 2_700_000,
        "recovery_end_ms": 3_000_000,
        "schema_version": "T2-LATENT-EVENT-SCHEDULE-v0.5.0",
    }
    return canonical_json_bytes(
        {
            **preimage,
            "latent_event_schedule_sha256": (
                _sha(canonical_json_bytes(preimage))
            ),
        }
    )


def _mapping_bytes(compiled_sha256: str) -> bytes:
    mapping = {
        "baseline_state_binding_schema_version": "2.0.0",
        "compiled_network_sha256": compiled_sha256,
        "derived_via_to_affected_lane_pairs": [
            {"via_lane_id": f":via_{index}"} for index in range(3)
        ],
        "mapping_normalization": "fixture_exact",
        "mapping_schema_version": "T2-MAPPING-BINDING-v1.0.0",
        "road_lane_model_to_sumo_mapping_records": [
            {"model_identifier": f"MODEL_{index:02d}"}
            for index in range(40)
        ],
        "verified_full_12_movement_via_records": [
            {"movement_id": f"MOVEMENT_{index:02d}"}
            for index in range(12)
        ],
    }
    baseline = {
        **mapping,
        "event_lane_baseline_records": [
            {
                "allowed_classes": [],
                "disallowed_classes": [],
                "lane_id": "u_c_0",
                "max_speed_ieee754_binary64_hex": "402bc7ae147ae148",
            },
            {
                "allowed_classes": [],
                "disallowed_classes": [],
                "lane_id": "u_c_1",
                "max_speed_ieee754_binary64_hex": "402bc7ae147ae148",
            },
        ],
    }
    return canonical_json_bytes(
        {
            **baseline,
            "baseline_state_sha256": _sha(canonical_json_bytes(baseline)),
            "mapping_bundle_sha256": _sha(canonical_json_bytes(mapping)),
        }
    )


def _trace_bytes(genesis: str) -> bytes:
    previous = genesis
    lines = []
    for sequence in range(30):
        record_type = "CALL_INTENT" if sequence % 2 == 0 else "CALL_RECEIPT"
        preimage = {
            "canonical_payload_json": "{}",
            "execution_trace_schema": "1.0.0",
            "normalized_time_ms": 0,
            "previous_record_sha256": previous,
            "record_type": record_type,
            "template_operation_id": f"PRELAUNCH_CALL_{sequence // 2:02d}",
            "trace_sequence": sequence,
        }
        hash_bytes = (
            json.dumps(
                preimage,
                allow_nan=False,
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            )
            + "\n"
        ).encode("ascii")
        digest = _sha(hash_bytes)
        line = canonical_json_bytes(
            {**preimage, "record_sha256": digest}
        )
        lines.append(line)
        previous = digest
    return b"".join(lines)


def _components(
    profile_id: str = "NOMINAL",
    seed: int = 26082701,
    *,
    tls_raw: bytes | None = None,
) -> dict[str, DurableArtifactV05]:
    contract_raw = CONTRACT_PATH.read_bytes()
    structural_raw = b"schema_version: '0.4.0'\n"
    compiled_raw = b"<net version='fixture'/>\n"
    compiled = _artifact(compiled_raw, "shared/network.net.xml", 6)
    tls_bytes = _tls_plan_bytes() if tls_raw is None else tls_raw
    tls_payload = load_canonical_json_object(tls_bytes, name="fixture TLS")
    mapping_raw = _mapping_bytes(compiled.sha256)
    mapping_payload = load_canonical_json_object(
        mapping_raw,
        name="fixture mapping",
    )
    initial_raw = canonical_json_bytes(
        {
            "lane_baseline_state_sha256": (
                mapping_payload["baseline_state_sha256"]
            ),
            "registered_vehicle_ids": [],
            "simulation_time_ms": 0,
            "tls_initial_state_sha256": (
                tls_payload["tls_initial_state_sha256"]
            ),
        }
    )
    structural = _artifact(
        structural_raw,
        "shared/t2_sumo_structural_contract.yaml",
        2,
    )
    trace_raw = _trace_bytes(structural.sha256)
    return {
        "compiled_network": compiled,
        "demand_behaviour_contract": _artifact(
            contract_raw,
            "shared/t2_demand_behaviour_contract_v0.5.yaml",
            1,
        ),
        "demand_route_bundle": _artifact(
            _bundle_bytes(profile_id, seed),
            "shared/demand_route_bundle.json",
            3,
        ),
        "environment": _artifact(
            canonical_json_bytes(
                {
                    "environment_id": "local-software-fixture",
                    "source_commit": SOURCE_COMMIT,
                }
            ),
            "shared/environment.json",
            7,
        ),
        "initial_state_record": _artifact(
            initial_raw,
            "shared/initial_state_record.json",
            14,
        ),
        "latent_event_schedule": _artifact(
            _schedule_bytes(),
            "shared/latent_event_schedule.json",
            13,
        ),
        "mapping_baseline_bundle": _artifact(
            mapping_raw,
            "shared/baseline_state_binding.json",
            11,
        ),
        "prelaunch_trace": _artifact(
            trace_raw,
            "shared/prelaunch_traci_trace.jsonl",
            10,
            record_count=30,
        ),
        "route_file": _artifact(
            b"<routes fixture='complete'/>\n",
            "shared/routes.rou.xml",
            4,
        ),
        "runtime_option_lock": _artifact(
            canonical_json_bytes({"options": ["step-length=0.5"]}),
            "shared/runtime_option_lock.json",
            8,
        ),
        "runtime_option_readback": _artifact(
            canonical_json_bytes({"step-length": "0.5"}),
            "shared/runtime_option_readback.json",
            9,
        ),
        "structural_contract": structural,
        "sumo_config": _artifact(
            b"<configuration fixture='exact'/>\n",
            "shared/run.sumocfg",
            5,
        ),
        "tls_plan": _artifact(
            tls_bytes,
            "shared/tls_plan.json",
            12,
        ),
    }


def _build_verified_shared(
    profile_id: str = "NOMINAL",
    seed: int = 26082701,
    *,
    components: dict[str, DurableArtifactV05] | None = None,
) -> tuple[
    VerifiedSharedPairedInputAuthority,
    dict[str, DurableArtifactV05],
]:
    selected = (
        _components(profile_id, seed)
        if components is None
        else components
    )
    authority = SharedPairedInputAuthority(
        **selected,
        expected_demand_contract_sha256=(
            EXPECTED_CONTRACT_BYTES_SHA256
        ),
        behavior_id="B1",
        severity_id=SEVERITY,
    )
    raw = authority.canonical_json_bytes()
    receipt = _receipt(raw, SHARED_AUTHORITY_PATH, 100)
    verified = _verify_assembled_shared_paired_input_authority_bytes(
        raw,
        durable_receipt=receipt,
        component_artifacts=selected,
        expected_demand_contract_sha256=(
            EXPECTED_CONTRACT_BYTES_SHA256
        ),
    )
    return verified, selected

@lru_cache(maxsize=None)
def _cached_verified_shared(
    profile_id: str,
    seed: int,
) -> tuple[
    VerifiedSharedPairedInputAuthority,
    dict[str, DurableArtifactV05],
]:
    return _build_verified_shared(profile_id, seed)


def _verified_shared(
    profile_id: str = "NOMINAL",
    seed: int = 26082701,
    *,
    components: dict[str, DurableArtifactV05] | None = None,
) -> tuple[
    VerifiedSharedPairedInputAuthority,
    dict[str, DurableArtifactV05],
]:
    if components is None:
        return _cached_verified_shared(profile_id, seed)
    return _build_verified_shared(
        profile_id,
        seed,
        components=components,
    )


def _trace_values(shared: VerifiedSharedPairedInputAuthority) -> tuple[int, str]:
    lines = shared.authority.prelaunch_trace.raw_bytes.splitlines()
    last = json.loads(lines[-1].decode("ascii"))
    return len(lines), last["record_sha256"]


def _plan_artifact(
    shared: VerifiedSharedPairedInputAuthority,
    arm_id: str,
) -> DurableArtifactV05:
    mapping = load_canonical_json_object(
        shared.authority.mapping_baseline_bundle.raw_bytes,
        name="fixture mapping",
    )
    trace_count, trace_head = _trace_values(shared)
    preimage = {
        "adapter_name": "SUMO_LANE_EVENT_ADAPTER",
        "adapter_version": "1.0.0",
        "arm_id": arm_id,
        "baseline_state_sha256": mapping["baseline_state_sha256"],
        "contract_sha256": shared.authority.structural_contract.sha256,
        "execution_trace_schema": EXECUTION_TRACE_SCHEMA_VERSION,
        "expected_lane_states_sha256": _sha(
            f"expected-{arm_id}".encode("ascii")
        ),
        "fixed_event_lane_ids": ["u_c_0", "u_c_1"],
        "fixed_impaired_lane_ids": ["u_c_1"],
        "mapping_bundle_sha256": mapping["mapping_bundle_sha256"],
        "ordered_static_operation_rows": [],
        "plan_template_schema": PLAN_TEMPLATE_SCHEMA_VERSION,
        "prelaunch_traci_trace_head_sha256": trace_head,
        "prelaunch_traci_trace_record_count": trace_count,
        "runtime_option_lock_sha256": (
            shared.authority.runtime_option_lock.sha256
        ),
        "runtime_option_readback_sha256": (
            shared.authority.runtime_option_readback.sha256
        ),
        "runtime_selector_declarations": [],
        "severity_id": SEVERITY,
    }
    raw = canonical_json_bytes(
        {
            **preimage,
            "adapter_plan_template_sha256": (
                _sha(canonical_json_bytes(preimage))
            ),
        }
    )
    return _artifact(
        raw,
        f"arms/{arm_id.lower()}/adapter_plan_template.json",
        120 if arm_id == "EVENT" else 121,
    )


def _verified_launch(
    shared: VerifiedSharedPairedInputAuthority,
    arm_id: str,
    plan: DurableArtifactV05,
    **overrides: object,
):
    common = shared.authority
    mapping = load_canonical_json_object(
        common.mapping_baseline_bundle.raw_bytes,
        name="fixture mapping",
    )
    plan_payload = load_canonical_json_object(
        plan.raw_bytes,
        name="fixture plan",
    )
    trace_count, trace_head = _trace_values(shared)
    values = {
        "run_id": f"t2-{arm_id.lower()}-run",
        "source_commit": SOURCE_COMMIT,
        "contract_sha256": common.structural_contract.sha256,
        "config_sha256": common.sumo_config.sha256,
        "compiled_network_sha256": common.compiled_network.sha256,
        "route_sha256": common.route_file.sha256,
        "environment_sha256": common.environment.sha256,
        "runtime_option_lock_sha256": common.runtime_option_lock.sha256,
        "runtime_option_readback_sha256": (
            common.runtime_option_readback.sha256
        ),
        "prelaunch_traci_trace_record_count": trace_count,
        "prelaunch_traci_trace_head_sha256": trace_head,
        "mapping_bundle_sha256": mapping["mapping_bundle_sha256"],
        "baseline_state_sha256": mapping["baseline_state_sha256"],
        "expected_lane_states_sha256": (
            plan_payload["expected_lane_states_sha256"]
        ),
        "plan_template_schema": PLAN_TEMPLATE_SCHEMA_VERSION,
        "execution_trace_schema": EXECUTION_TRACE_SCHEMA_VERSION,
        "adapter_plan_template_sha256": (
            plan_payload["adapter_plan_template_sha256"]
        ),
        "seed": common.seed,
        "scenario_pair_id": common.scenario_pair_id,
        "arm_id": arm_id,
        "severity_id": SEVERITY,
        "started_at_utc": (
            "2026-08-27T10:00:00Z"
            if arm_id == "EVENT"
            else "2026-08-27T10:00:01Z"
        ),
    }
    values.update(overrides)
    manifest = LaunchManifest(**values)
    raw = manifest.canonical_json_bytes()
    receipt = ManifestArtifactReceipt(
        artifact_name=LAUNCH_ARTIFACT_NAME,
        byte_count=len(raw),
        sha256=_sha(raw),
        flush_sequence=110 if arm_id == "EVENT" else 111,
        acknowledged=True,
        closed=True,
    )
    return verify_launch_manifest_bytes(raw, durable_receipt=receipt)


def _arm(
    shared: VerifiedSharedPairedInputAuthority,
    arm_id: str,
    **launch_overrides: object,
) -> ArmLaunchEvidenceV05:
    plan = _plan_artifact(shared, arm_id)
    launch = _verified_launch(
        shared,
        arm_id,
        plan,
        **launch_overrides,
    )
    return ArmLaunchEvidenceV05(shared, launch, plan)


def _verified_pair(
    shared: VerifiedSharedPairedInputAuthority,
) -> tuple[
    VerifiedPairPrelaunchAttestation,
    ArmLaunchEvidenceV05,
    ArmLaunchEvidenceV05,
]:
    event = _arm(shared, "EVENT")
    no_event = _arm(shared, "NO_EVENT")
    attestation = PairPrelaunchAttestation((no_event, event))
    raw = attestation.canonical_json_bytes()
    receipt = _receipt(raw, PAIR_ATTESTATION_PATH, 200)
    verified = _verify_assembled_pair_prelaunch_attestation_bytes(
        raw,
        durable_receipt=receipt,
        arms=(event, no_event),
    )
    return verified, event, no_event


def test_strict_loader_accepts_unicode_and_rejects_noncanonical_forms() -> None:
    payload = {"研究": "道路交通网络", "value": 1}
    raw = canonical_json_bytes(payload)
    assert load_canonical_json_object(raw, name="unicode") == payload

    invalid = (
        b'{"a":1,"a":2}\n',
        b"\xef\xbb\xbf" + raw,
        raw.replace(b"\n", b"\r\n"),
        raw.rstrip(b"\n"),
        b'{"value":1,"\\xe7\\xa0\\x94\\xe7\\xa9\\xb6":'
        b'"\\xe9\\x81\\x93\\xe8\\xb7\\xaf\\xe4\\xba\\xa4\\xe9\\x80\\x9a'
        b'\\xe7\\xbd\\x91\\xe7\\xbb\\x9c"}\n',
        b'{"value":NaN}\n',
    )
    for candidate in invalid:
        with pytest.raises(RunEvidenceV05Error):
            load_canonical_json_object(candidate, name="invalid")


def test_receipt_requires_exact_path_bytes_count_close_and_ack() -> None:
    raw = canonical_json_bytes({"value": 1})
    receipt = _receipt(raw, "evidence/value.json", 1)
    receipt.assert_binds(raw, record_count=1)
    assert set(receipt.payload()) == {
        "acknowledged",
        "byte_count",
        "closed",
        "durability_sequence",
        "record_count",
        "relative_path",
        "sha256",
    }

    with pytest.raises(RunEvidenceV05Error):
        DurableArtifactV05(
            raw,
            replace(receipt, acknowledged=False),
        )
    with pytest.raises(RunEvidenceV05Error):
        DurableArtifactV05(
            raw,
            replace(receipt, closed=False),
        )
    with pytest.raises(RunEvidenceV05Error):
        DurableArtifactV05(
            raw,
            replace(receipt, sha256="0" * 64),
        )


def test_shared_authority_binds_final_contract_full_bundle_tls_and_initial() -> None:
    shared, components = _verified_shared()
    payload = load_canonical_json_object(
        shared.artifact_bytes,
        name=SHARED_AUTHORITY_PATH,
    )
    bundle = payload["demand_route_bundle"]

    assert components["demand_behaviour_contract"].sha256 == (
        EXPECTED_CONTRACT_BYTES_SHA256
    )
    assert len(
        shared.authority.contract_payload["contract_payload_sha256"]
    ) == 64
    assert len(bundle["planned_vehicle_records"]) == 1500
    assert payload["demand_profile_id"] == "NOMINAL"
    assert payload["seed"] == 26082701
    assert payload["tls_plan_id"] == "OFFSET_0"
    assert len(
        load_canonical_json_object(
            components["tls_plan"].raw_bytes,
            name="TLS",
        )["program_records"]
    ) == 8
    assert payload["paired_input_identity_sha256"] == (
        shared.authority.paired_input_identity_sha256
    )
    assert payload["contract_gate_snapshot"]["contract_status"] == (
        "DRAFT_NOT_RUN"
    )
    assert payload["contract_gate_snapshot"]["generator_status"] == (
        "NOT_IMPLEMENTED"
    )
    assert payload["contract_gate_snapshot"]["micro_gate_execution_location"] == (
        "SERVER_ONLY"
    )
    policy = payload["contract_gate_snapshot"]["execution_location_policy"]
    assert policy["owner_constraint"] == (
        "all_road_traffic_experiments_execute_on_servers_only"
    )
    assert policy["local_simulationStep_calls"] == "FORBIDDEN"
    assert policy["local_SUMO_traffic_runs"] == "FORBIDDEN"
    assert payload["contract_gate_snapshot"]["tls_plan_activation_gate"] == {
        "active_program_readback_receipt_required": True,
        "complete_plan_bytes_retained": True,
        "execution_location": "SERVER_ONLY",
        "gate_id": "T2-TLS-SV01",
        "required_before_first_simulation_step": True,
        "setup_receipt_required": True,
        "status": "NOT_RUN",
    }


def test_shared_loader_rejects_mutation_forgery_duplicate_and_late_input() -> None:
    shared, components = _verified_shared()
    payload = load_canonical_json_object(
        shared.artifact_bytes,
        name="shared",
    )
    payload["seed"] += 1
    forged_raw = canonical_json_bytes(payload)
    with pytest.raises(RunEvidenceV05Error):
        _verify_assembled_shared_paired_input_authority_bytes(
            forged_raw,
            durable_receipt=_receipt(
                forged_raw,
                SHARED_AUTHORITY_PATH,
                100,
            ),
            component_artifacts=components,
            expected_demand_contract_sha256=(
                EXPECTED_CONTRACT_BYTES_SHA256
            ),
        )

    duplicate = shared.artifact_bytes.replace(
        b'{"behavior_id":"B1",',
        b'{"behavior_id":"B1","behavior_id":"B1",',
        1,
    )
    with pytest.raises(RunEvidenceV05Error, match="duplicate"):
        _verify_assembled_shared_paired_input_authority_bytes(
            duplicate,
            durable_receipt=_receipt(
                duplicate,
                SHARED_AUTHORITY_PATH,
                100,
            ),
            component_artifacts=components,
            expected_demand_contract_sha256=(
                EXPECTED_CONTRACT_BYTES_SHA256
            ),
        )

    with pytest.raises(RunEvidenceV05Error):
        _verify_assembled_shared_paired_input_authority_bytes(
            shared.artifact_bytes,
            durable_receipt=replace(
                shared.durable_receipt,
                sha256="0" * 64,
            ),
            component_artifacts=components,
            expected_demand_contract_sha256=(
                EXPECTED_CONTRACT_BYTES_SHA256
            ),
        )
    with pytest.raises(RunEvidenceV05Error, match="durable after"):
        VerifiedSharedPairedInputAuthority(
            shared.authority,
            shared.artifact_bytes,
            replace(shared.durable_receipt, durability_sequence=14),
        )


def test_tls_plan_requires_both_programs_and_initial_active_program_proof() -> None:
    tls = load_canonical_json_object(_tls_plan_bytes(), name="TLS")
    tls["program_records"].pop()
    preimage = {
        key: value for key, value in tls.items()
        if key != "tls_plan_sha256"
    }
    tls["tls_plan_sha256"] = _sha(canonical_json_bytes(preimage))
    bad_components = _components(tls_raw=canonical_json_bytes(tls))
    with pytest.raises(RunEvidenceV05Error, match="two ordered programs"):
        SharedPairedInputAuthority(
            **bad_components,
            expected_demand_contract_sha256=(
                EXPECTED_CONTRACT_BYTES_SHA256
            ),
            behavior_id="B1",
            severity_id=SEVERITY,
        )

    components = _components()
    wrong_initial = canonical_json_bytes(
        {
            "lane_baseline_state_sha256": load_canonical_json_object(
                components["mapping_baseline_bundle"].raw_bytes,
                name="mapping",
            )["baseline_state_sha256"],
            "registered_vehicle_ids": [],
            "simulation_time_ms": 0,
            "tls_initial_state_sha256": "0" * 64,
        }
    )
    components["initial_state_record"] = _artifact(
        wrong_initial,
        "shared/initial_state_record.json",
        14,
    )
    with pytest.raises(RunEvidenceV05Error, match="active TLS programs"):
        SharedPairedInputAuthority(
            **components,
            expected_demand_contract_sha256=(
                EXPECTED_CONTRACT_BYTES_SHA256
            ),
            behavior_id="B1",
            severity_id=SEVERITY,
        )

@pytest.mark.parametrize(
    ("field", "bad_value"),
    (
        ("seed", 26082702),
        ("scenario_pair_id", "different-pair"),
        ("severity_id", "FULL_TWO_OF_TWO_LANES"),
        ("route_sha256", "0" * 64),
        ("config_sha256", "1" * 64),
        ("compiled_network_sha256", "2" * 64),
        ("environment_sha256", "3" * 64),
        ("runtime_option_lock_sha256", "4" * 64),
        ("runtime_option_readback_sha256", "5" * 64),
        ("prelaunch_traci_trace_record_count", 3),
        ("prelaunch_traci_trace_head_sha256", "6" * 64),
        ("mapping_bundle_sha256", "7" * 64),
        ("baseline_state_sha256", "8" * 64),
        ("expected_lane_states_sha256", "9" * 64),
        ("source_commit", "b" * 40),
    ),
)
def test_arm_launch_checks_each_field_against_durable_shared_inputs(
    field: str,
    bad_value: object,
) -> None:
    shared, _ = _verified_shared()
    plan = _plan_artifact(shared, "EVENT")
    bad_launch = _verified_launch(
        shared,
        "EVENT",
        plan,
        **{field: bad_value},
    )
    with pytest.raises(RunEvidenceV05Error, match=f"field {field}"):
        ArmLaunchEvidenceV05(shared, bad_launch, plan)


def test_exact_event_no_event_attestation_has_two_distinct_arm_identities() -> None:
    shared, _ = _verified_shared()
    verified, event, no_event = _verified_pair(shared)
    payload = load_canonical_json_object(
        verified.artifact_bytes,
        name=PAIR_ATTESTATION_PATH,
    )

    assert isinstance(verified, VerifiedPairPrelaunchAttestation)
    assert [row["arm_id"] for row in payload["arm_records"]] == [
        "EVENT",
        "NO_EVENT",
    ]
    assert event.arm_execution_identity != no_event.arm_execution_identity
    assert payload["attested_before_any_first_step"] is True
    assert payload["common_input_bytes_sha256"] == _sha(
        shared.artifact_bytes
    )
    assert verified.durable_receipt.durability_sequence > max(
        event.adapter_plan.receipt.durability_sequence,
        no_event.adapter_plan.receipt.durability_sequence,
        event.launch.durable_receipt.flush_sequence,
        no_event.launch.durable_receipt.flush_sequence,
    )


def test_attestation_rejects_duplicate_or_missing_arm() -> None:
    shared, _ = _verified_shared()
    event = _arm(shared, "EVENT")
    no_event = _arm(shared, "NO_EVENT")

    with pytest.raises(RunEvidenceV05Error, match="exactly EVENT and NO_EVENT"):
        PairPrelaunchAttestation((event, event))
    with pytest.raises(RunEvidenceV05Error, match="exactly two"):
        PairPrelaunchAttestation((event,))  # type: ignore[arg-type]
    with pytest.raises(RunEvidenceV05Error, match="wrong exact type"):
        PairPrelaunchAttestation((event, object()))  # type: ignore[arg-type]

    assert PairPrelaunchAttestation((no_event, event)).arms == (
        event,
        no_event,
    )


def test_real_different_seed_pair_is_rejected_before_attestation() -> None:
    event_shared, _ = _verified_shared("NOMINAL", 26082701)
    no_event_shared, _ = _verified_shared("NOMINAL", 26082702)

    assert (
        event_shared.authority.demand_route_bundle.raw_bytes
        != no_event_shared.authority.demand_route_bundle.raw_bytes
    )
    assert (
        event_shared.authority.paired_input_identity_sha256
        != no_event_shared.authority.paired_input_identity_sha256
    )
    event = _arm(event_shared, "EVENT")
    no_event = _arm(no_event_shared, "NO_EVENT")
    with pytest.raises(RunEvidenceV05Error, match="byte-identical"):
        PairPrelaunchAttestation((event, no_event))


def test_attestation_loader_rejects_mutation_duplicate_receipt_and_order() -> None:
    shared, _ = _verified_shared()
    verified, event, no_event = _verified_pair(shared)
    payload = load_canonical_json_object(
        verified.artifact_bytes,
        name="attestation",
    )
    payload["scenario_pair_id"] = "forged-pair"
    forged = canonical_json_bytes(payload)
    with pytest.raises(RunEvidenceV05Error):
        _verify_assembled_pair_prelaunch_attestation_bytes(
            forged,
            durable_receipt=_receipt(
                forged,
                PAIR_ATTESTATION_PATH,
                200,
            ),
            arms=(event, no_event),
        )

    duplicate = verified.artifact_bytes.replace(
        b'{"arm_records":',
        b'{"arm_records":[],"arm_records":',
        1,
    )
    with pytest.raises(RunEvidenceV05Error, match="duplicate"):
        _verify_assembled_pair_prelaunch_attestation_bytes(
            duplicate,
            durable_receipt=_receipt(
                duplicate,
                PAIR_ATTESTATION_PATH,
                200,
            ),
            arms=(event, no_event),
        )

    with pytest.raises(RunEvidenceV05Error):
        _verify_assembled_pair_prelaunch_attestation_bytes(
            verified.artifact_bytes,
            durable_receipt=replace(
                verified.durable_receipt,
                sha256="f" * 64,
            ),
            arms=(event, no_event),
        )
    with pytest.raises(RunEvidenceV05Error, match="durable after"):
        VerifiedPairPrelaunchAttestation(
            verified.attestation,
            verified.artifact_bytes,
            replace(
                verified.durable_receipt,
                durability_sequence=121,
            ),
        )


def test_first_step_authorization_remains_explicitly_unimplemented() -> None:
    import cascade_pinn.sumo.run_evidence_v05 as module

    assert FIRST_STEP_AUTHORIZATION_STATUS == "NOT_IMPLEMENTED_FAIL_CLOSED"
    assert not hasattr(module, "authorize_first_step")


def test_source_files_are_utf8_lf_no_bom_and_within_line_limit() -> None:
    for path in (
        ROOT / "src" / "cascade_pinn" / "sumo" / "run_evidence_v05.py",
        Path(__file__),
    ):
        raw = path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf")
        assert b"\r" not in raw
        assert raw.endswith(b"\n")
        text = raw.decode("utf-8", errors="strict")
        assert max(map(len, text.splitlines())) <= 100


def _encode_pair_raw(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _raw_octets_from_bundle(payload: dict[str, object], field: str) -> bytes:
    value = payload[field]
    assert type(value) is list
    return bytes(value)


def _with_hash(payload: dict[str, object], field: str) -> dict[str, object]:
    preimage = dict(payload)
    preimage.pop(field, None)
    return {**preimage, field: _sha(canonical_json_bytes(preimage))}


def _prelaunch_receipt_payload(receipt) -> dict[str, object]:
    return {
        "acknowledged": receipt.acknowledged,
        "artifact_name": receipt.artifact_name,
        "byte_count": receipt.byte_count,
        "closed": receipt.closed,
        "record_count": receipt.record_count,
        "relative_path": receipt.relative_path,
        "sha256": receipt.sha256,
    }


def _runtime_flush_receipt_payload(receipt) -> dict[str, object]:
    return {
        "acknowledged": receipt.acknowledged,
        "artifact_name": receipt.artifact_name,
        "closed": receipt.closed,
        "flush_sequence": receipt.flush_sequence,
        "option_lock_sha256": receipt.option_lock_sha256,
        "readback_sha256": receipt.readback_sha256,
        "record_count": receipt.record_count,
    }


def _prelaunch_raw_bundle(prelaunch) -> bytes:
    mapping = prelaunch.mapping_bundle
    payload = {
        "baseline_artifact_receipt": _prelaunch_receipt_payload(
            prelaunch.baseline_artifact_receipt
        ),
        "compiled_network_xml_raw_bytes": list(
            mapping._compiled_network_xml
        ),
        "contract_sha256": prelaunch.contract_sha256,
        "mapping_bundle_raw_bytes": list(prelaunch.baseline_artifact),
        "netconvert_version": mapping._netconvert_version,
        "prelaunch_trace_artifact_receipt": (
            _prelaunch_receipt_payload(prelaunch.trace_artifact_receipt)
        ),
        "prelaunch_trace_raw_bytes": list(prelaunch.trace_artifact),
        "runtime_option_artifact_raw_bytes": list(
            prelaunch.runtime_option_artifact
        ),
        "runtime_option_artifact_receipt": (
            _prelaunch_receipt_payload(
                prelaunch.runtime_option_artifact_receipt
            )
        ),
        "runtime_option_flush_receipt": (
            _runtime_flush_receipt_payload(
                prelaunch.runtime_option_evidence.durable_receipt
            )
        ),
        "schema_version": PRELAUNCH_RAW_BUNDLE_SCHEMA_VERSION,
    }
    return canonical_json_bytes(
        _with_hash(payload, "prelaunch_bundle_sha256")
    )

@lru_cache(maxsize=1)
def _raw_pair_inputs() -> dict[str, object]:
    initial_namespace = runpy.run_path(str(INITIAL_STATE_TEST_PATH))
    capture = initial_namespace["_capture"]
    capture.__globals__["CONTRACT"] = _sha(
        STRUCTURAL_CONTRACT_PATH.read_bytes()
    )
    event_capture = capture(
        run_id="pair-event-run",
        arm_id="EVENT",
    )
    no_event_capture = capture(
        run_id="pair-no-event-run",
        arm_id="NO_EVENT",
    )
    event_evidence = event_capture[0]
    no_event_evidence = no_event_capture[0]
    event_prelaunch = event_capture[4]
    no_event_prelaunch = no_event_capture[4]
    event_initial_raw = development_initial_state_raw_bundle_bytes(
        event_evidence
    )
    no_event_initial_raw = development_initial_state_raw_bundle_bytes(
        no_event_evidence
    )
    event_bundle = json.loads(event_initial_raw)
    no_event_bundle = json.loads(no_event_initial_raw)
    event_arm = json.loads(
        _raw_octets_from_bundle(
            event_bundle,
            "arm_evidence_raw_bytes",
        )
    )
    no_event_arm = json.loads(
        _raw_octets_from_bundle(
            no_event_bundle,
            "arm_evidence_raw_bytes",
        )
    )
    assert event_arm["prelaunch_authority"] == (
        no_event_arm["prelaunch_authority"]
    )
    assert event_prelaunch.baseline_artifact == (
        no_event_prelaunch.baseline_artifact
    )
    mapping_raw = event_prelaunch.baseline_artifact
    prelaunch_bundle_raw = _prelaunch_raw_bundle(event_prelaunch)
    assert prelaunch_bundle_raw == _prelaunch_raw_bundle(no_event_prelaunch)
    tls_plan_raw = event_evidence.tls_plan_authority.canonical_plan_bytes
    assert tls_plan_raw == no_event_evidence.tls_plan_authority.canonical_plan_bytes

    demand_artifact_raw = _bundle_bytes("NOMINAL", 26082701)
    demand = verify_demand_route_bundle(
        demand_artifact_raw,
        expected_contract_artifact_sha256=(
            FROZEN_CONTRACT_ARTIFACT_SHA256
        ),
    )
    route_xml_raw = render_route_xml_v05(
        demand_artifact_raw
    ).canonical_xml_bytes
    runtime_lock_raw = RUNTIME_LOCK_PATH.read_bytes()
    sumo_config_raw = b"<configuration></configuration>\n"
    environment_raw = canonical_json_bytes(
        {
            "environment_id": "non-authoritative-software-fixture",
            "source_commit": SOURCE_COMMIT,
        }
    )
    common = {
        "demand_preimage_raw_b64": demand.preimage_canonical_json_bytes,
        "demand_artifact_raw_b64": demand_artifact_raw,
        "route_xml_raw_b64": route_xml_raw,
        "demand_contract_raw_b64": CONTRACT_PATH.read_bytes(),
        "structural_contract_raw_b64": (
            STRUCTURAL_CONTRACT_PATH.read_bytes()
        ),
        "sumo_config_raw_b64": sumo_config_raw,
        "environment_raw_b64": environment_raw,
        "tls_plan_raw_b64": tls_plan_raw,
        "event_schedule_raw_b64": _schedule_bytes(),
        "mapping_raw_b64": mapping_raw,
        "prelaunch_bundle_raw_b64": prelaunch_bundle_raw,
    }
    return {
        "common": common,
        "event_arm_payload": event_arm,
        "event_initial_raw": event_initial_raw,
        "event_bundle_payload": event_bundle,
        "no_event_arm_payload": no_event_arm,
        "no_event_initial_raw": no_event_initial_raw,
        "no_event_bundle_payload": no_event_bundle,
        "prelaunch": event_prelaunch,
        "runtime_lock_raw": runtime_lock_raw,
    }


def _pair_adapter_raw(
    arm_id: str,
    *,
    prelaunch,
) -> bytes:
    mapping = prelaunch.mapping_bundle
    baseline = BaselineSnapshot(
        tuple(
            BaselineLaneState(
                record.lane_id,
                record.allowed_classes,
                record.disallowed_classes,
                record.max_speed_mps,
            )
            for record in mapping.event_lane_baseline_records
        )
    )
    plan = build_adapter_plan_template(
        baseline,
        mapping_bundle=mapping,
        runtime_option_evidence=prelaunch.runtime_option_evidence,
        contract_sha256=prelaunch.contract_sha256,
        prelaunch_traci_trace_record_count=(
            prelaunch.prelaunch_traci_trace_record_count
        ),
        prelaunch_traci_trace_head_sha256=(
            prelaunch.prelaunch_traci_trace_head_sha256
        ),
        pair_member=(
            PairMember.EVENT
            if arm_id == "EVENT"
            else PairMember.NO_EVENT
        ),
        severity=Severity.PARTIAL_ONE_OF_TWO_LANES,
    )
    return plan.canonical_json_bytes()

def _pair_launch_raw(
    arm_id: str,
    *,
    chain,
    adapter_raw: bytes,
    prelaunch,
    route_xml_raw: bytes,
    sumo_config_raw: bytes,
    environment_raw: bytes,
    seed: int,
) -> bytes:
    adapter = load_canonical_json_object(
        adapter_raw,
        name="pair adapter fixture",
    )
    mapping = prelaunch.mapping_bundle
    runtime = prelaunch.runtime_option_evidence
    manifest = LaunchManifest(
        run_id=chain.run_id,
        source_commit=SOURCE_COMMIT,
        contract_sha256=prelaunch.contract_sha256,
        config_sha256=_sha(sumo_config_raw),
        compiled_network_sha256=mapping.compiled_network_sha256,
        route_sha256=_sha(route_xml_raw),
        environment_sha256=_sha(environment_raw),
        runtime_option_lock_sha256=runtime.option_lock_sha256,
        runtime_option_readback_sha256=runtime.readback_sha256,
        prelaunch_traci_trace_record_count=(
            prelaunch.prelaunch_traci_trace_record_count
        ),
        prelaunch_traci_trace_head_sha256=(
            prelaunch.prelaunch_traci_trace_head_sha256
        ),
        mapping_bundle_sha256=mapping.mapping_bundle_sha256,
        baseline_state_sha256=mapping.baseline_state_sha256,
        expected_lane_states_sha256=(
            adapter["expected_lane_states_sha256"]
        ),
        plan_template_schema=PLAN_TEMPLATE_SCHEMA_VERSION,
        execution_trace_schema=EXECUTION_TRACE_SCHEMA_VERSION,
        adapter_plan_template_sha256=(
            adapter["adapter_plan_template_sha256"]
        ),
        seed=seed,
        scenario_pair_id=chain.scenario_pair_id,
        arm_id=arm_id,
        severity_id=SEVERITY,
        started_at_utc=(
            "2026-08-28T10:00:00Z"
            if arm_id == "EVENT"
            else "2026-08-28T10:00:01Z"
        ),
    )
    return manifest.canonical_json_bytes()


def _pair_chain(inputs: dict[str, object], arm_id: str):
    bundle = inputs[
        "event_bundle_payload"
        if arm_id == "EVENT"
        else "no_event_bundle_payload"
    ]
    chain_raw = _raw_octets_from_bundle(
        bundle,
        "execution_receipt_chain_raw_bytes",
    )
    return reverify_development_execution_receipt_chain_bytes(
        chain_raw,
        server_runtime_lock_raw_bytes=inputs["runtime_lock_raw"],
    )


def _pair_ledger_raw(
    rows: tuple[dict[str, object], ...],
) -> bytes:
    ledger_id = GLOBAL_PAIR_RUN_ARM_LEDGER_ID
    genesis = _sha(
        canonical_json_bytes(
            {
                "evidence_role": PAIR_EVIDENCE_ROLE,
                "ledger_id": ledger_id,
                "ledger_scope": "GLOBAL_PAIR_RUN_ARM",
                "schema_version": PAIR_RUN_ARM_LEDGER_SCHEMA_VERSION,
            }
        )
    )
    header = _with_hash(
        {
            "append_only": True,
            "evidence_role": PAIR_EVIDENCE_ROLE,
            "genesis_sha256": genesis,
            "ledger_id": ledger_id,
            "ledger_scope": "GLOBAL_PAIR_RUN_ARM",
            "record_type": "GENESIS",
            "schema_version": PAIR_RUN_ARM_LEDGER_SCHEMA_VERSION,
        },
        "header_sha256",
    )
    lines = [canonical_json_bytes(header)]
    previous = header["header_sha256"]
    for sequence, row in enumerate(rows, start=1):
        chain = row["chain"]
        entry = _with_hash(
            {
                "adapter_plan_sha256": _sha(row["adapter_raw"]),
                "arm_id": chain.arm_id,
                "connection_id": chain.connection_id,
                "evidence_role": PAIR_EVIDENCE_ROLE,
                "initial_state_bundle_sha256": _sha(
                    row["initial_state_raw"]
                ),
                "launch_id": chain.launch_id,
                "launch_manifest_artifact_sha256": _sha(
                    row["launch_raw"]
                ),
                "ledger_id": ledger_id,
                "namespace_path": (
                    f"pairs/{chain.scenario_pair_id}/"
                    f"{chain.arm_id.lower()}/{chain.run_id}"
                ),
                "previous_entry_sha256": previous,
                "process_id": chain.process_id,
                "process_start_time_ns": (
                    chain.process_start_time_ns
                ),
                "record_type": "PAIR_ARM",
                "run_id": chain.run_id,
                "scenario_pair_id": chain.scenario_pair_id,
                "schema_version": PAIR_RUN_ARM_LEDGER_SCHEMA_VERSION,
                "sequence": sequence,
                "session_id": chain.session_id,
            },
            "entry_sha256",
        )
        lines.append(canonical_json_bytes(entry))
        previous = entry["entry_sha256"]
    return b"".join(lines)


@lru_cache(maxsize=1)
def _pair_raw_fixture() -> tuple[bytes, dict[str, object]]:
    inputs = _raw_pair_inputs()
    common = inputs["common"]
    mapping = load_canonical_json_object(
        common["mapping_raw_b64"],
        name="pair mapping fixture",
    )
    demand = load_canonical_json_object(
        common["demand_artifact_raw_b64"],
        name="pair demand fixture",
    )
    event_chain = _pair_chain(inputs, "EVENT")
    no_event_chain = _pair_chain(inputs, "NO_EVENT")
    event_adapter = _pair_adapter_raw(
        "EVENT", prelaunch=inputs["prelaunch"]
    )
    no_event_adapter = _pair_adapter_raw(
        "NO_EVENT", prelaunch=inputs["prelaunch"]
    )
    event_launch = _pair_launch_raw(
        "EVENT",
        chain=event_chain,
        adapter_raw=event_adapter,
        prelaunch=inputs["prelaunch"],
        route_xml_raw=common["route_xml_raw_b64"],
        sumo_config_raw=common["sumo_config_raw_b64"],
        environment_raw=common["environment_raw_b64"],
        seed=demand["seed"],
    )
    no_event_launch = _pair_launch_raw(
        "NO_EVENT",
        chain=no_event_chain,
        adapter_raw=no_event_adapter,
        prelaunch=inputs["prelaunch"],
        route_xml_raw=common["route_xml_raw_b64"],
        sumo_config_raw=common["sumo_config_raw_b64"],
        environment_raw=common["environment_raw_b64"],
        seed=demand["seed"],
    )
    rows = (
        {
            "adapter_raw": event_adapter,
            "chain": event_chain,
            "initial_state_raw": inputs["event_initial_raw"],
            "launch_raw": event_launch,
        },
        {
            "adapter_raw": no_event_adapter,
            "chain": no_event_chain,
            "initial_state_raw": inputs["no_event_initial_raw"],
            "launch_raw": no_event_launch,
        },
    )
    ledger_raw = _pair_ledger_raw(rows)
    encoded_common = {
        key: _encode_pair_raw(value)
        for key, value in common.items()
    }
    arms = [
        {
            **encoded_common,
            "adapter_plan_raw_b64": _encode_pair_raw(event_adapter),
            "arm_id": "EVENT",
            "initial_state_bundle_raw_b64": _encode_pair_raw(
                inputs["event_initial_raw"]
            ),
            "launch_manifest_raw_b64": _encode_pair_raw(event_launch),
        },
        {
            **encoded_common,
            "adapter_plan_raw_b64": _encode_pair_raw(no_event_adapter),
            "arm_id": "NO_EVENT",
            "initial_state_bundle_raw_b64": _encode_pair_raw(
                inputs["no_event_initial_raw"]
            ),
            "launch_manifest_raw_b64": _encode_pair_raw(no_event_launch),
        },
    ]
    payload = _with_hash(
        {
            "arms": arms,
            "attested_before_any_first_step": True,
            "evidence_role": PAIR_EVIDENCE_ROLE,
            "first_step_authorization_status": (
                FIRST_STEP_AUTHORIZATION_STATUS
            ),
            "global_pair_run_arm_ledger_path": (
                GLOBAL_PAIR_RUN_ARM_LEDGER_PATH
            ),
            "global_pair_run_arm_ledger_raw_b64": _encode_pair_raw(
                ledger_raw
            ),
            "global_uniqueness_status": (
                PAIR_GLOBAL_UNIQUENESS_STATUS
            ),
            "ledger_evidence_status": PAIR_LEDGER_EVIDENCE_STATUS,
            "runtime_attestation_status": (
                PAIR_RUNTIME_ATTESTATION_STATUS
            ),
            "runtime_lock_raw_b64": _encode_pair_raw(
                inputs["runtime_lock_raw"]
            ),
            "scenario_pair_id": event_chain.scenario_pair_id,
            "schema_version": PAIR_RAW_BUNDLE_SCHEMA_VERSION,
            "server_gate_status": PAIR_SERVER_GATE_STATUS,
        },
        "pair_raw_bundle_sha256",
    )
    parts = {
        "event_chain": event_chain,
        "event_initial_raw": inputs["event_initial_raw"],
        "ledger_raw": ledger_raw,
        "no_event_chain": no_event_chain,
        "no_event_initial_raw": inputs["no_event_initial_raw"],
        "rows": rows,
        "runtime_lock_raw": inputs["runtime_lock_raw"],
    }
    return canonical_json_bytes(payload), parts


def _rehash_pair_payload(payload: dict[str, object]) -> bytes:
    return canonical_json_bytes(
        _with_hash(payload, "pair_raw_bundle_sha256")
    )


def test_raw_pair_boundary_reverifies_every_component_and_stays_hold() -> None:
    raw, parts = _pair_raw_fixture()
    verified = verify_pair_prelaunch_attestation_bytes(raw)
    assert type(verified) is VerifiedPairPrelaunchRawBoundary
    assert verified.artifact_sha256 == _sha(raw)
    assert verified.scenario_pair_id == "pair-001"
    assert verified.event_run_id == "pair-event-run"
    assert verified.no_event_run_id == "pair-no-event-run"
    assert verified.runtime_lock_artifact_sha256 == _sha(
        parts["runtime_lock_raw"]
    )
    assert verified.event_execution_chain_sha256 == (
        parts["event_chain"].chain_sha256
    )
    assert verified.no_event_execution_chain_sha256 == (
        parts["no_event_chain"].chain_sha256
    )
    assert verified.event_execution_chain_sha256 != (
        verified.no_event_execution_chain_sha256
    )
    assert verified.evidence_role == PAIR_EVIDENCE_ROLE
    assert verified.runtime_attestation_status == (
        "NOT_IMPLEMENTED_FAIL_CLOSED"
    )
    assert verified.server_gate_status == "NOT_IMPLEMENTED_FAIL_CLOSED"
    assert verified.global_uniqueness_status == (
        PAIR_GLOBAL_UNIQUENESS_STATUS
    )
    assert verified.ledger_evidence_status == PAIR_LEDGER_EVIDENCE_STATUS
    assert verified.first_step_authorization_status == (
        "NOT_IMPLEMENTED_FAIL_CLOSED"
    )
    assert verified.gate_decision == "HOLD"
    assert verified.research_execution_authorized is False
    assert verified.is_authorization_capability is False


def test_repeated_snapshot_verification_never_claims_global_reservation() -> None:
    raw, _ = _pair_raw_fixture()
    first = verify_pair_prelaunch_attestation_bytes(raw)
    second = verify_pair_prelaunch_attestation_bytes(raw)
    assert first.ledger_head_sha256 == second.ledger_head_sha256
    assert first.global_uniqueness_status == "NOT_IMPLEMENTED_FAIL_CLOSED"
    assert second.global_uniqueness_status == "NOT_IMPLEMENTED_FAIL_CLOSED"
    assert first.ledger_evidence_status == (
        "CALLER_SUPPLIED_CONSISTENCY_SNAPSHOT_NOT_DURABILITY_PROOF"
    )
    assert first.research_execution_authorized is False
def test_event_no_event_raw_execution_receipts_are_all_distinct() -> None:
    _, parts = _pair_raw_fixture()
    event = parts["event_chain"]
    no_event = parts["no_event_chain"]
    for field in (
        "launch_manifest_raw_bytes",
        "launch_receipt_raw_bytes",
        "process_receipt_raw_bytes",
        "session_receipt_raw_bytes",
        "connection_receipt_raw_bytes",
    ):
        assert getattr(event, field) != getattr(no_event, field)
    assert event.launch_id != no_event.launch_id
    assert (event.process_id, event.process_start_time_ns) != (
        no_event.process_id,
        no_event.process_start_time_ns,
    )
    assert event.session_id != no_event.session_id
    assert event.connection_id != no_event.connection_id


def test_public_pair_boundary_rejects_every_object_capability_shape() -> None:
    raw, parts = _pair_raw_fixture()
    demand = verify_demand_route_bundle(
        _raw_pair_inputs()["common"]["demand_artifact_raw_b64"],
        expected_contract_artifact_sha256=(
            FROZEN_CONTRACT_ARTIFACT_SHA256
        ),
    )
    runtime = verify_server_runtime_lock_bytes(parts["runtime_lock_raw"])
    legacy_shared, _ = _verified_shared()
    legacy_pair, _, _ = _verified_pair(legacy_shared)
    for candidate in (
        object(),
        bytearray(raw),
        demand,
        runtime,
        legacy_shared,
        legacy_pair,
    ):
        with pytest.raises(RunEvidenceV05Error, match="raw bytes only"):
            verify_pair_prelaunch_attestation_bytes(candidate)


def test_pair_raw_result_cannot_be_constructed_copied_pickled_or_replaced() -> None:
    verified = verify_pair_prelaunch_attestation_bytes(
        _pair_raw_fixture()[0]
    )
    with pytest.raises(TypeError, match="verifier-issued"):
        VerifiedPairPrelaunchRawBoundary()
    with pytest.raises(TypeError, match="copied"):
        copy.copy(verified)
    with pytest.raises(TypeError, match="deep-copied"):
        copy.deepcopy(verified)
    with pytest.raises(TypeError, match="serialized"):
        pickle.dumps(verified)
    with pytest.raises(TypeError):
        replace(verified, _scenario_pair_id="forged")


@pytest.mark.parametrize(
    "field",
    [
        "demand_preimage_raw_b64",
        "demand_artifact_raw_b64",
        "route_xml_raw_b64",
        "demand_contract_raw_b64",
        "structural_contract_raw_b64",
        "sumo_config_raw_b64",
        "environment_raw_b64",
        "tls_plan_raw_b64",
        "event_schedule_raw_b64",
        "mapping_raw_b64",
        "prelaunch_bundle_raw_b64",
    ],
)
def test_pair_rejects_any_cross_arm_common_raw_difference(field) -> None:
    raw, _ = _pair_raw_fixture()
    payload = json.loads(raw)
    original = base64.b64decode(payload["arms"][1][field])
    payload["arms"][1][field] = _encode_pair_raw(
        original + bytes((0,))
    )
    forged = _rehash_pair_payload(payload)
    with pytest.raises(RunEvidenceV05Error, match="common raw bytes differ"):
        verify_pair_prelaunch_attestation_bytes(forged)


@pytest.mark.parametrize(
    "field,replacement",
    [
        (
            "sumo_config_raw_b64",
            b"<configuration fixture='rewritten'></configuration>\n",
        ),
        (
            "environment_raw_b64",
            canonical_json_bytes(
                {
                    "environment_id": "rewritten-but-canonical",
                    "source_commit": SOURCE_COMMIT,
                }
            ),
        ),
    ],
)
def test_pair_rejects_common_valid_but_unbound_config_or_environment(
    field,
    replacement,
) -> None:
    raw, _ = _pair_raw_fixture()
    payload = json.loads(raw)
    encoded = _encode_pair_raw(replacement)
    payload["arms"][0][field] = encoded
    payload["arms"][1][field] = encoded
    forged = _rehash_pair_payload(payload)
    with pytest.raises(RunEvidenceV05Error, match="launch manifest"):
        verify_pair_prelaunch_attestation_bytes(forged)
def test_pair_rejects_common_but_wrong_demand_preimage() -> None:
    raw, _ = _pair_raw_fixture()
    payload = json.loads(raw)
    wrong = _encode_pair_raw(canonical_json_bytes({}))
    payload["arms"][0]["demand_preimage_raw_b64"] = wrong
    payload["arms"][1]["demand_preimage_raw_b64"] = wrong
    forged = _rehash_pair_payload(payload)
    with pytest.raises(RunEvidenceV05Error, match="demand preimage"):
        verify_pair_prelaunch_attestation_bytes(forged)


@pytest.mark.parametrize(
    "field,value",
    [
        ("runtime_attestation_status", "PASS"),
        ("server_gate_status", "PASS"),
        ("first_step_authorization_status", "PASS"),
        ("global_uniqueness_status", "PASS"),
        ("ledger_evidence_status", "DURABLE_GLOBAL_AUTHORITY"),
        ("attested_before_any_first_step", False),
    ],
)
def test_pair_rejects_pass_forgery_and_gate_rewrite(field, value) -> None:
    raw, _ = _pair_raw_fixture()
    payload = json.loads(raw)
    payload[field] = value
    forged = _rehash_pair_payload(payload)
    with pytest.raises(RunEvidenceV05Error, match="rewritten"):
        verify_pair_prelaunch_attestation_bytes(forged)


def test_pair_rejects_noncanonical_arm_record_order() -> None:
    raw, _ = _pair_raw_fixture()
    payload = json.loads(raw)
    payload["arms"].reverse()
    forged = _rehash_pair_payload(payload)
    with pytest.raises(RunEvidenceV05Error, match="canonical EVENT then NO_EVENT"):
        verify_pair_prelaunch_attestation_bytes(forged)
def test_pair_rejects_missing_required_raw_component() -> None:
    raw, _ = _pair_raw_fixture()
    payload = json.loads(raw)
    del payload["arms"][0]["route_xml_raw_b64"]
    forged = _rehash_pair_payload(payload)
    with pytest.raises(RunEvidenceV05Error, match="keys differ"):
        verify_pair_prelaunch_attestation_bytes(forged)


def test_pair_rejects_reused_initial_bundle_and_execution_chain() -> None:
    raw, _ = _pair_raw_fixture()
    payload = json.loads(raw)
    payload["arms"][1]["initial_state_bundle_raw_b64"] = (
        payload["arms"][0]["initial_state_bundle_raw_b64"]
    )
    forged = _rehash_pair_payload(payload)
    with pytest.raises(RunEvidenceV05Error, match="physical initial|identit"):
        verify_pair_prelaunch_attestation_bytes(forged)


def test_pair_rejects_non_frozen_runtime_lock_raw() -> None:
    raw, _ = _pair_raw_fixture()
    payload = json.loads(raw)
    runtime = base64.b64decode(payload["runtime_lock_raw_b64"])
    payload["runtime_lock_raw_b64"] = _encode_pair_raw(
        runtime[:-1] + bytes((0,))
    )
    forged = _rehash_pair_payload(payload)
    with pytest.raises(RunEvidenceV05Error, match="runtime-lock"):
        verify_pair_prelaunch_attestation_bytes(forged)


def test_pair_rejects_forbidden_adapter_operation_even_if_rehashed() -> None:
    raw, _ = _pair_raw_fixture()
    payload = json.loads(raw)
    adapter = json.loads(
        base64.b64decode(
            payload["arms"][1]["adapter_plan_raw_b64"]
        )
    )
    adapter["ordered_static_operation_rows"] = [
        {"method": "simulationStep"}
    ]
    adapter_raw = canonical_json_bytes(
        _with_hash(adapter, "adapter_plan_template_sha256")
    )
    payload["arms"][1]["adapter_plan_raw_b64"] = _encode_pair_raw(
        adapter_raw
    )
    forged = _rehash_pair_payload(payload)
    with pytest.raises(RunEvidenceV05Error, match="forbidden operation"):
        verify_pair_prelaunch_attestation_bytes(forged)


def test_global_pair_run_arm_ledger_rejects_duplicate_identity() -> None:
    raw, parts = _pair_raw_fixture()
    payload = json.loads(raw)
    lines = parts["ledger_raw"].splitlines(keepends=True)
    previous = json.loads(lines[-1])["entry_sha256"]
    duplicate = json.loads(lines[1])
    duplicate["sequence"] = 3
    duplicate["previous_entry_sha256"] = previous
    duplicate_line = canonical_json_bytes(
        _with_hash(duplicate, "entry_sha256")
    )
    payload["global_pair_run_arm_ledger_raw_b64"] = _encode_pair_raw(
        parts["ledger_raw"] + duplicate_line
    )
    forged = _rehash_pair_payload(payload)
    with pytest.raises(RunEvidenceV05Error, match="duplicates"):
        verify_pair_prelaunch_attestation_bytes(forged)


def test_global_pair_run_arm_ledger_rejects_truncated_tail() -> None:
    raw, parts = _pair_raw_fixture()
    payload = json.loads(raw)
    payload["global_pair_run_arm_ledger_raw_b64"] = _encode_pair_raw(
        parts["ledger_raw"][:-1]
    )
    forged = _rehash_pair_payload(payload)
    with pytest.raises(RunEvidenceV05Error, match="framing"):
        verify_pair_prelaunch_attestation_bytes(forged)


def test_run_evidence_has_no_launch_or_simulation_step_call() -> None:
    source = (
        ROOT / "src" / "cascade_pinn" / "sumo" / "run_evidence_v05.py"
    ).read_text(encoding="utf-8")
    assert ".start(" not in source
    assert ".launch(" not in source
    assert ".simulationStep(" not in source
    assert FIRST_STEP_AUTHORIZATION_STATUS == "NOT_IMPLEMENTED_FAIL_CLOSED"
