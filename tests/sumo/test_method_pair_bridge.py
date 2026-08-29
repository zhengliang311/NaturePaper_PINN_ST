from __future__ import annotations

import hashlib
import importlib.util
import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from cascade_pinn.sumo import method_pair_bridge as bridge

ROOT = Path(__file__).resolve().parents[2]
BRIDGE_CONTRACT_RAW = (
    ROOT / "configs/environments/sumo_method_pair_bridge_contract_v0.1.json"
).read_bytes()
NATIVE_CONTRACT_RAW = (
    ROOT / "configs/physics/sumo_native_result_adapter_contract_v0.1.json"
).read_bytes()


def _load_native_helpers() -> Any:
    path = ROOT / "tests/sumo/test_native_result_adapter.py"
    spec = importlib.util.spec_from_file_location("method_pair_native_test_helpers", path)
    if spec is None or spec.loader is None:
        raise AssertionError("cannot load native-result test helpers")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


NATIVE_HELPERS = _load_native_helpers()


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("ascii")


def _sha(value: bytes | str) -> str:
    raw = value.encode("ascii") if type(value) is str else value
    return hashlib.sha256(raw).hexdigest()


def _load(raw: bytes) -> dict[str, Any]:
    value = json.loads(raw)
    assert type(value) is dict
    return value


def _common_axes() -> dict[str, str]:
    return {axis: _sha(f"common-axis:{axis}") for axis in bridge.FACTOR_AXES}


def _compute_record(
    *,
    analysis_id: str,
    environment_id: str,
    environment_role: str,
    execution_id: str,
    run_id: str,
    scientific_cell_id: str,
    physical_instance_identity_sha256: str,
    same_placement_across_environments: bool,
    axes: dict[str, str],
) -> dict[str, Any]:
    placement_label = (
        "shared-placement" if same_placement_across_environments else f"placement:{environment_id}"
    )
    return {
        "allocation_identity_sha256": _sha(f"allocation:{run_id}"),
        "analysis_id": analysis_id,
        "cpuset_identity_sha256": _sha(f"cpuset:{placement_label}"),
        "environment_id": environment_id,
        "environment_role": environment_role,
        "execution_id": execution_id,
        "factor_axis_identity_sha256": axes,
        "gpu_visible_set_identity_sha256": _sha(f"gpu-set:{placement_label}"),
        "launcher_placement_raw_sha256": _sha(f"launcher:{run_id}"),
        "physical_instance_identity_sha256": physical_instance_identity_sha256,
        "post_raw_sha256": _sha(f"post:{run_id}"),
        "pre_raw_sha256": _sha(f"pre:{run_id}"),
        "process_identity_sha256": _sha(f"process:{run_id}"),
        "process_nonce_sha256": _sha(f"nonce:{run_id}"),
        "run_id": run_id,
        "runtime_equivalence_identity_sha256": _sha(_canonical(axes)),
        "schema_version": bridge.COMPUTE_ENVIRONMENT_SCHEMA_VERSION,
        "scientific_cell_id": scientific_cell_id,
        "selected_device_identity_sha256": _sha(f"device:{placement_label}"),
        "upstream_compute_environment_formal_admission": False,
        "upstream_compute_reason_codes": [],
        "upstream_environment_report_raw_sha256": _sha(f"environment-report:{run_id}"),
        "upstream_v03_compute_raw_replay_performed_by_bridge": False,
        "v03_environment_contract_raw_sha256": _sha("v03-environment-contract"),
        "workload_exposed_firmware_class_identity_sha256": _sha("common-firmware-class"),
        "workload_exposed_resource_class_identity_sha256": _sha("common-resource-class"),
        "workload_kind": "SUMO_TRAFFIC_SIMULATION",
    }


def _execution_evidence(
    *,
    method_role: str = "CANDIDATE",
    environment_role: str = "REFERENCE",
    contrast_type: str = "CROSS_HOST_COMMON_RUNTIME",
    case_id: str = "single",
    physical_instance_identity_sha256: str | None = None,
    axes: dict[str, str] | None = None,
    unsafe: bool = False,
    scientific_cell_id: str = "cell_001",
    scientific_unit_id: str = "unit_001",
    scientific_unit_raw_identity_sha256: str | None = None,
    seed_id: str = "seed_001",
    scientific_design_record_raw_sha256: str | None = None,
    preregistered_changed_factor_axes: list[str] | None = None,
) -> bridge.SumoMethodPairExecutionEvidence:
    analysis_id = "bridge_analysis"
    environment_id = f"environment_{environment_role.lower()}"
    execution_id = f"{case_id}_{environment_role.lower()}_execution"
    method_label = method_role.lower()
    run_id = f"{case_id}_{method_label}_{environment_role.lower()}"
    workload_raw = _canonical(
        {
            "run_id": run_id,
            "schema_version": "TEST-V03-WORKLOAD-RECEIPT-v0.1",
        }
    )
    native = NATIVE_HELPERS._fixture(
        run_id=run_id,
        runtime_receipt_raw=workload_raw,
    )
    if unsafe:
        statistic_raw = native.statistic_xml_raw.replace(
            b'emergencyBraking="0"',
            b'emergencyBraking="1"',
        )
        native = NATIVE_HELPERS._rebind(
            native,
            field="statistic_xml_raw",
            raw=statistic_raw,
        )

    if axes is None:
        axes = _common_axes()
    if physical_instance_identity_sha256 is None:
        if contrast_type in {"SAME_HOST_REPEAT", "SAME_HOST_SUMO_VERSION"}:
            physical_instance_identity_sha256 = _sha("host:shared")
        else:
            physical_instance_identity_sha256 = _sha(f"host:{environment_role.lower()}")
    compute = _compute_record(
        analysis_id=analysis_id,
        environment_id=environment_id,
        environment_role=environment_role,
        execution_id=execution_id,
        run_id=run_id,
        scientific_cell_id=scientific_cell_id,
        physical_instance_identity_sha256=physical_instance_identity_sha256,
        same_placement_across_environments=contrast_type
        in {"SAME_HOST_REPEAT", "SAME_HOST_SUMO_VERSION"},
        axes=axes,
    )
    compute_raw = _canonical(compute)
    trace_sha256 = _sha(f"work-count-trace:{run_id}")
    work_count = {
        "allocation_identity_sha256": compute["allocation_identity_sha256"],
        "analysis_id": analysis_id,
        "declared_work_count": 2,
        "execution_id": execution_id,
        "gpu_visible_set_identity_sha256": compute["gpu_visible_set_identity_sha256"],
        "process_identity_sha256": compute["process_identity_sha256"],
        "raw_trace_sha256": trace_sha256,
        "run_id": run_id,
        "schema_version": "WORK_COUNT_RECEIPT-v0.3",
        "work_count_unit": "simulation_steps",
        "workload_kind": "SUMO_TRAFFIC_SIMULATION",
        "workload_receipt_sha256": _sha(workload_raw),
    }
    work_count_raw = _canonical(work_count)
    authority = _load(native.run_authority_raw)
    binding = {
        "analysis_id": analysis_id,
        "authorizes_sumo_execution": False,
        "bridge_contract_raw_sha256": bridge.EXPECTED_CONTRACT_SHA256,
        "budget_specification_raw_sha256": _sha(f"budget:{method_label}"),
        "city_id": "city_001",
        "compute_environment_record_raw_sha256": _sha(compute_raw),
        "contrast_id": "contrast_001",
        "environment_contrast_type": contrast_type,
        "environment_id": environment_id,
        "environment_role": environment_role,
        "execution_id": execution_id,
        "expected_output_namespace_id": authority["output_namespace_id"],
        "expected_output_namespace_sha256": authority["output_namespace_sha256"],
        "expected_run_authority_raw_sha256": _sha(native.run_authority_raw),
        "expected_scientific_input_manifest_sha256": authority["scientific_input_manifest_sha256"],
        "expected_simulation_step_count": 2,
        "expected_sumo_binary_sha256": authority["sumo_binary_sha256"],
        "expected_sumo_cli_argv_sha256": authority["sumo_cli_argv_sha256"],
        "expected_sumo_semantic_version": authority["sumo_semantic_version"],
        "external_preexecution_authority_chronology_established": False,
        "extreme_event_scenario_raw_sha256": _sha("shared-extreme-event-scenario"),
        "family_id": "family_001",
        "formal_admission": False,
        "method_configuration_raw_sha256": _sha(f"method:{method_label}"),
        "method_id": (
            "candidate_method" if method_role == "CANDIDATE" else "strongest_baseline_method"
        ),
        "method_pair_v04_contract_raw_sha256": (bridge.EXPECTED_METHOD_PAIR_V04_CONTRACT_SHA256),
        "method_role": method_role,
        "native_adapter_contract_raw_sha256": (bridge.EXPECTED_NATIVE_ADAPTER_CONTRACT_SHA256),
        "parent_cluster_id": "parent_001",
        "preregistered_changed_factor_axes": preregistered_changed_factor_axes or [],
        "primary_metric_direction": "LOWER_IS_BETTER",
        "primary_metric_id": bridge.PRIMARY_METRIC_ID,
        "road_traffic_network_raw_sha256": _sha("shared-road-traffic-network"),
        "run_id": run_id,
        "schema_version": bridge.EXECUTION_BINDING_SCHEMA_VERSION,
        "scientific_cell_id": scientific_cell_id,
        "scientific_design_record_raw_sha256": (
            scientific_design_record_raw_sha256 or _sha("scientific-design-record")
        ),
        "scientific_inference_supported": False,
        "scientific_unit_id": scientific_unit_id,
        "scientific_unit_raw_identity_sha256": (
            scientific_unit_raw_identity_sha256 or _sha("scientific-unit-raw-identity")
        ),
        "seed_id": seed_id,
        "simulation_protocol_raw_sha256": _sha("shared-simulation-protocol"),
        "source_commit": authority["source_commit"],
        "start_time_ms": authority["start_time_ms"],
        "step_length_ms": authority["step_length_ms"],
        "terminal_time_ms": authority["terminal_time_ms"],
        "traffic_demand_raw_sha256": _sha("shared-traffic-demand"),
        "v03_environment_contract_raw_sha256": compute["v03_environment_contract_raw_sha256"],
        "v03_work_count_receipt_raw_sha256": _sha(work_count_raw),
        "v03_work_count_trace_raw_sha256": trace_sha256,
        "v03_workload_receipt_raw_sha256": _sha(workload_raw),
        "work_count_unit": "simulation_steps",
    }
    return bridge.SumoMethodPairExecutionEvidence(
        binding_record_raw=_canonical(binding),
        compute_environment_record_raw=compute_raw,
        v03_workload_receipt_raw=workload_raw,
        v03_work_count_receipt_raw=work_count_raw,
        native_evidence=native,
    )


def _mutate_binding(
    evidence: bridge.SumoMethodPairExecutionEvidence,
    **updates: object,
) -> bridge.SumoMethodPairExecutionEvidence:
    binding = _load(evidence.binding_record_raw)
    binding.update(updates)
    return replace(evidence, binding_record_raw=_canonical(binding))


def _mutate_compute(
    evidence: bridge.SumoMethodPairExecutionEvidence,
    mutate: Callable[[dict[str, Any]], None],
) -> bridge.SumoMethodPairExecutionEvidence:
    compute = _load(evidence.compute_environment_record_raw)
    mutate(compute)
    compute_raw = _canonical(compute)
    return _mutate_binding(
        replace(evidence, compute_environment_record_raw=compute_raw),
        compute_environment_record_raw_sha256=_sha(compute_raw),
    )


def _mutate_work_count(
    evidence: bridge.SumoMethodPairExecutionEvidence,
    **updates: object,
) -> bridge.SumoMethodPairExecutionEvidence:
    work_count = _load(evidence.v03_work_count_receipt_raw)
    work_count.update(updates)
    work_count_raw = _canonical(work_count)
    return _mutate_binding(
        replace(evidence, v03_work_count_receipt_raw=work_count_raw),
        v03_work_count_receipt_raw_sha256=_sha(work_count_raw),
    )


def _roster(evidence_records: list[bridge.SumoMethodPairExecutionEvidence]) -> bytes:
    records = []
    for evidence in evidence_records:
        binding = _load(evidence.binding_record_raw)
        records.append(
            {
                "city_id": binding["city_id"],
                "contrast_id": binding["contrast_id"],
                "environment_contrast_type": binding["environment_contrast_type"],
                "environment_role": binding["environment_role"],
                "execution_binding_record_raw_sha256": _sha(evidence.binding_record_raw),
                "execution_id": binding["execution_id"],
                "family_id": binding["family_id"],
                "method_role": binding["method_role"],
                "parent_cluster_id": binding["parent_cluster_id"],
                "scientific_cell_id": binding["scientific_cell_id"],
                "scientific_unit_id": binding["scientific_unit_id"],
                "seed_id": binding["seed_id"],
            }
        )
    environment_order = {role: index for index, role in enumerate(bridge.ENVIRONMENT_ROLES)}
    method_order = {role: index for index, role in enumerate(bridge.METHOD_ROLES)}
    records.sort(
        key=lambda row: (
            row["family_id"],
            row["contrast_id"],
            row["scientific_cell_id"],
            environment_order[row["environment_role"]],
            method_order[row["method_role"]],
            row["execution_id"],
        )
    )
    return _canonical(
        {
            "authorizes_sumo_execution": False,
            "bridge_contract_raw_sha256": bridge.EXPECTED_CONTRACT_SHA256,
            "formal_admission": False,
            "records": records,
            "schema_version": bridge.ROSTER_SCHEMA_VERSION,
            "scientific_inference_supported": False,
        }
    )


def _four_run_evidence(
    *,
    contrast_type: str = "CROSS_HOST_COMMON_RUNTIME",
    case_id: str = "four_run",
    unsafe_key: tuple[str, str] | None = None,
    physical_instance_by_environment: dict[str, str] | None = None,
    scientific_cell_id: str = "cell_001",
    scientific_unit_id: str = "unit_001",
    scientific_unit_raw_identity_sha256: str | None = None,
    seed_id: str = "seed_001",
) -> list[bridge.SumoMethodPairExecutionEvidence]:
    physical_instance_by_environment = physical_instance_by_environment or {}
    records = []
    for environment_role in bridge.ENVIRONMENT_ROLES:
        axes = _common_axes()
        preregistered_changed_factor_axes: list[str] = []
        if contrast_type == "SAME_HOST_SUMO_VERSION":
            preregistered_changed_factor_axes = ["sumo_traci_runtime"]
            if environment_role == "TARGET":
                axes["sumo_traci_runtime"] = _sha("changed-sumo-traci-runtime")
        for method_role in bridge.METHOD_ROLES:
            records.append(
                _execution_evidence(
                    method_role=method_role,
                    environment_role=environment_role,
                    contrast_type=contrast_type,
                    case_id=case_id,
                    physical_instance_identity_sha256=(
                        physical_instance_by_environment.get(environment_role)
                    ),
                    axes=dict(axes),
                    unsafe=unsafe_key == (environment_role, method_role),
                    scientific_cell_id=scientific_cell_id,
                    scientific_unit_id=scientific_unit_id,
                    scientific_unit_raw_identity_sha256=(scientific_unit_raw_identity_sha256),
                    seed_id=seed_id,
                    preregistered_changed_factor_axes=preregistered_changed_factor_axes,
                )
            )
    return records


def _derive_execution(
    evidence: bridge.SumoMethodPairExecutionEvidence,
) -> dict[str, Any]:
    return _load(
        bridge.derive_sumo_method_pair_execution_receipt(
            evidence=evidence,
            contract_raw=BRIDGE_CONTRACT_RAW,
            native_adapter_contract_raw=NATIVE_CONTRACT_RAW,
        )
    )


def _derive_bundle(
    evidence_records: list[bridge.SumoMethodPairExecutionEvidence],
    *,
    roster_raw: bytes | None = None,
) -> dict[str, Any]:
    return _load(
        bridge.derive_sumo_method_pair_bridge_bundle(
            evidence_records=evidence_records,
            expected_roster_raw=roster_raw or _roster(evidence_records),
            contract_raw=BRIDGE_CONTRACT_RAW,
            native_adapter_contract_raw=NATIVE_CONTRACT_RAW,
        )
    )


def test_single_execution_replays_native_metrics_and_work_count_without_admission() -> None:
    evidence = _execution_evidence()
    receipt_raw = bridge.derive_sumo_method_pair_execution_receipt(
        evidence=evidence,
        contract_raw=BRIDGE_CONTRACT_RAW,
        native_adapter_contract_raw=NATIVE_CONTRACT_RAW,
    )
    receipt = _load(receipt_raw)

    assert receipt_raw == _canonical(receipt)
    assert receipt["diagnostic_bridge_replay_passed"] is True
    assert receipt["work_count_three_way_match"] is True
    assert receipt["v03_declared_simulation_step_count"] == 2
    assert receipt["time_grid"]["expected_simulation_step_count"] == 2
    assert receipt["primary_metric_record"] == {
        "denominator": 1,
        "direction": "LOWER_IS_BETTER",
        "metric_id": bridge.PRIMARY_METRIC_ID,
        "native_metric_id": bridge.PRIMARY_METRIC_ID,
        "numerator": 1500,
        "population": "ALL_PLANNED_VEHICLES_WITH_FINITE_HORIZON_TERMINAL_CENSORING",
        "transformation": "IDENTITY_EXACT_INTEGER_RATIONAL",
        "unit": "milliseconds",
    }
    assert set(receipt["artifact_raw_sha256"]) == set(bridge.NATIVE_ARTIFACT_FIELDS)
    assert set(receipt["native_atomic_cross_source_replay"]) == {
        "bounded_execution_trace_replay_passed",
        "fcd_time_grid_replay_passed",
        "fcd_vehicle_ledger_crosscheck_passed",
        "manifest_raw_binding_replay_passed",
        "route_vehicle_universe_replay_passed",
        "safety_vehicle_lifecycle_crosscheck_passed",
        "statistic_summary_quality_safety_status_crosscheck_passed",
        "summary_vehicle_partition_replay_passed",
        "tripinfo_vehicle_universe_replay_passed",
        "vehicle_lifecycle_replay_passed",
    }
    assert all(receipt["native_atomic_cross_source_replay"].values())
    assert receipt["native_selection_eligibility_retained"] is True
    assert receipt["selection_eligible"] is False
    assert receipt["formal_admission"] is False
    assert receipt["scientific_inference_supported"] is False


def test_complete_cross_host_common_runtime_keeps_machines_out_of_sample_size() -> None:
    evidence = _four_run_evidence()
    bundle = _derive_bundle(evidence)
    block = bundle["four_run_blocks"][0]
    diagnostic = block["environment_contrast_diagnostic"]

    assert bundle["diagnostic_bridge_bundle_replay_passed"] is True
    assert bundle["raw_execution_count"] == 4
    assert bundle["four_run_block_count"] == 1
    assert bundle["descriptive_roster_counts"] == {
        "city_count": 1,
        "environment_count": 2,
        "environment_interaction_cell_count": 1,
        "parent_cluster_count": 1,
        "raw_execution_count": 4,
        "scientific_cell_count": 1,
        "scientific_unit_count": 1,
    }
    assert bundle["compute_environments_counted_as_scientific_replicates"] is False
    assert bundle["seeds_counted_as_scientific_replicates"] is False
    assert bundle["cross_machine_results_pooled"] is False
    assert bundle["selection_eligible"] is False
    assert diagnostic == {
        "actual_changed_factor_axes": [],
        "environment_contrast_type": "CROSS_HOST_COMMON_RUNTIME",
        "host_instance_relationship": "DIFFERENT_PHYSICAL_INSTANCES",
        "placement_identity_equal": False,
        "preregistered_changed_factor_axes": [],
    }
    assert block["four_run_joint_feasibility_for_primary_comparison"] is True
    assert block["aggregate_joint_constraint_violations"] == []
    assert block["four_run_selection_eligible"] is False

    receipts = [row["execution_receipt"] for row in bundle["execution_receipts"]]
    by_environment: dict[str, list[dict[str, Any]]] = {}
    for receipt in receipts:
        by_environment.setdefault(receipt["environment_role"], []).append(receipt)
    for rows in by_environment.values():
        assert (
            len(
                {
                    row["compute_environment_record"]["physical_instance_identity_sha256"]
                    for row in rows
                }
            )
            == 1
        )
    reference_host = by_environment["REFERENCE"][0]["compute_environment_record"][
        "physical_instance_identity_sha256"
    ]
    target_host = by_environment["TARGET"][0]["compute_environment_record"][
        "physical_instance_identity_sha256"
    ]
    assert reference_host != target_host


def test_same_host_repeat_retains_same_instance_and_placement_relationship() -> None:
    bundle = _derive_bundle(
        _four_run_evidence(
            contrast_type="SAME_HOST_REPEAT",
            case_id="same_host",
        )
    )

    assert bundle["four_run_blocks"][0]["environment_contrast_diagnostic"] == {
        "actual_changed_factor_axes": [],
        "environment_contrast_type": "SAME_HOST_REPEAT",
        "host_instance_relationship": "SAME_PHYSICAL_INSTANCE",
        "placement_identity_equal": True,
        "preregistered_changed_factor_axes": [],
    }
    assert bundle["same_host_repeat_stability_evaluated"] is False


@pytest.mark.parametrize("case", ["schema", "missing_axis", "stale_axis_composite"])
def test_rejects_compute_environment_schema_and_seven_axis_drift(case: str) -> None:
    evidence = _execution_evidence(case_id=f"bad_compute_{case}")

    def mutate(compute: dict[str, Any]) -> None:
        if case == "schema":
            compute["schema_version"] = "SUMO-METHOD-PAIR-COMPUTE-ENVIRONMENT-v9.9"
        elif case == "missing_axis":
            del compute["factor_axis_identity_sha256"]["numerical_policy"]
        else:
            compute["factor_axis_identity_sha256"]["os_kernel"] = _sha("changed-kernel")

    changed = _mutate_compute(evidence, mutate)
    expected = {
        "schema": "projection schema differs",
        "missing_axis": "factor axes has missing or additional fields",
        "stale_axis_composite": "runtime-equivalence composite differs from seven axes",
    }[case]
    with pytest.raises(bridge.SumoMethodPairBridgeError, match=expected):
        _derive_execution(changed)


def test_rejects_duplicate_json_keys_before_binding_semantics() -> None:
    evidence = _execution_evidence(case_id="duplicate_json")
    duplicated = evidence.binding_record_raw.replace(
        b'{"analysis_id":"bridge_analysis",',
        b'{"analysis_id":"bridge_analysis","analysis_id":"bridge_analysis",',
        1,
    )
    assert duplicated != evidence.binding_record_raw

    with pytest.raises(
        bridge.SumoMethodPairBridgeError,
        match="execution binding record is not strict UTF-8 JSON",
    ) as caught:
        _derive_execution(replace(evidence, binding_record_raw=duplicated))
    assert caught.value.__cause__ is not None
    assert "duplicate JSON object key" in str(caught.value.__cause__)


def test_rejects_excessively_deep_json_without_leaking_recursion_error() -> None:
    deeply_nested = b'{"nested":' + b"[" * 2000 + b"0" + b"]" * 2000 + b"}\n"

    with pytest.raises(
        bridge.SumoMethodPairBridgeError,
        match="deep JSON exceeds the JSON nesting limit",
    ) as caught:
        bridge._json_object(
            deeply_nested,
            name="deep JSON",
            maximum_bytes=len(deeply_nested) + 1,
            canonical=False,
        )
    assert isinstance(caught.value.__cause__, RecursionError)


def test_rejects_upstream_compute_formal_status_self_assertion() -> None:
    evidence = _execution_evidence(case_id="formal_compute")
    changed = _mutate_compute(
        evidence,
        lambda compute: compute.update({"upstream_compute_environment_formal_admission": True}),
    )

    with pytest.raises(
        bridge.SumoMethodPairBridgeError,
        match="upstream compute formal status must remain false",
    ):
        _derive_execution(changed)


def test_rejects_declared_work_count_drift_after_raw_hash_is_rebound() -> None:
    evidence = _execution_evidence(case_id="bad_work_count")
    changed = _mutate_work_count(evidence, declared_work_count=3)

    with pytest.raises(
        bridge.SumoMethodPairBridgeError,
        match="planned, native and v0.3 simulation-step counts differ",
    ):
        _derive_execution(changed)


def test_rejects_native_authority_not_fixed_by_external_binding() -> None:
    evidence = _execution_evidence(case_id="bad_authority")
    changed = _mutate_binding(
        evidence,
        expected_run_authority_raw_sha256=_sha("another-authority"),
    )

    with pytest.raises(
        bridge.SumoMethodPairBridgeError,
        match="native run authority differs from external binding",
    ):
        _derive_execution(changed)


def test_rejects_roster_that_omits_one_complete_four_run_member() -> None:
    evidence = _four_run_evidence(case_id="bad_roster")
    incomplete_roster = _roster(evidence[:-1])

    with pytest.raises(
        bridge.SumoMethodPairBridgeError,
        match="bridge evidence differs from the complete roster",
    ):
        _derive_bundle(evidence, roster_raw=incomplete_roster)


@pytest.mark.parametrize(
    ("contrast_type", "host_ids", "message"),
    [
        (
            "CROSS_HOST_COMMON_RUNTIME",
            {"REFERENCE": _sha("same-host"), "TARGET": _sha("same-host")},
            "cross-host common-runtime contrast is inconsistent",
        ),
        (
            "SAME_HOST_REPEAT",
            {"REFERENCE": _sha("host-a"), "TARGET": _sha("host-b")},
            "same-host repeat changed host, runtime, or placement",
        ),
    ],
)
def test_rejects_false_same_host_or_cross_host_relationship(
    contrast_type: str,
    host_ids: dict[str, str],
    message: str,
) -> None:
    evidence = _four_run_evidence(
        contrast_type=contrast_type,
        case_id=f"bad_relation_{contrast_type.lower()}",
        physical_instance_by_environment=host_ids,
    )

    with pytest.raises(bridge.SumoMethodPairBridgeError, match=message):
        _derive_bundle(evidence)


def test_same_host_sumo_version_contrast_requires_semantic_version_change() -> None:
    evidence = _four_run_evidence(
        contrast_type="SAME_HOST_SUMO_VERSION",
        case_id="same_version_attack",
    )

    with pytest.raises(
        bridge.SumoMethodPairBridgeError,
        match="SUMO-version contrast retained the same semantic version",
    ):
        _derive_bundle(evidence)


def test_unsafe_native_run_is_retained_but_disables_four_run_joint_feasibility() -> None:
    evidence = _four_run_evidence(
        case_id="unsafe",
        unsafe_key=("TARGET", "CANDIDATE"),
    )
    bundle = _derive_bundle(evidence)
    block = bundle["four_run_blocks"][0]
    unsafe_receipt = next(
        row["execution_receipt"]
        for row in bundle["execution_receipts"]
        if row["execution_receipt"]["run_id"] == "unsafe_candidate_target"
    )

    assert unsafe_receipt["diagnostic_bridge_replay_passed"] is True
    assert unsafe_receipt["joint_constraint_violation_codes"] == ["EMERGENCY_BRAKING_NONZERO"]
    assert unsafe_receipt["joint_feasibility_for_primary_comparison"] is False
    assert unsafe_receipt["native_selection_eligibility_retained"] is False
    assert unsafe_receipt["selection_eligible"] is False
    assert unsafe_receipt["primary_metric_record"]["numerator"] == 1500
    assert block["four_run_joint_feasibility_for_primary_comparison"] is False
    assert block["all_four_native_primary_metrics_selection_eligible"] is False
    assert block["four_run_selection_eligible"] is False
    assert block["aggregate_joint_constraint_violations"] == [
        {
            "joint_constraint_violation_codes": ["EMERGENCY_BRAKING_NONZERO"],
            "run_id": "unsafe_candidate_target",
        }
    ]
    assert bundle["selection_eligible"] is False


def test_rejects_4097_execution_records_before_native_derivation() -> None:
    evidence = _execution_evidence(case_id="record_limit")

    with pytest.raises(
        bridge.SumoMethodPairBridgeError,
        match="evidence record count is empty or exceeds the limit",
    ):
        bridge.derive_sumo_method_pair_bridge_bundle(
            evidence_records=[evidence] * 4097,
            expected_roster_raw=b"{}\n",
            contract_raw=BRIDGE_CONTRACT_RAW,
            native_adapter_contract_raw=NATIVE_CONTRACT_RAW,
        )


def test_rejects_bundle_aggregate_raw_evidence_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    evidence = _execution_evidence(case_id="raw_byte_limit")
    exact_size = bridge._execution_evidence_raw_byte_count(evidence)
    monkeypatch.setattr(bridge, "_MAX_BUNDLE_ALL_RAW_EVIDENCE_BYTES", exact_size - 1)

    with pytest.raises(
        bridge.SumoMethodPairBridgeError,
        match="bundle exceeds the aggregate raw-evidence limit",
    ):
        bridge.derive_sumo_method_pair_bridge_bundle(
            evidence_records=[evidence],
            expected_roster_raw=b"{}\n",
            contract_raw=BRIDGE_CONTRACT_RAW,
            native_adapter_contract_raw=NATIVE_CONTRACT_RAW,
        )


def test_rejects_cross_cell_v03_environment_contract_global_drift() -> None:
    first = _four_run_evidence(
        case_id="global_cell_a",
        scientific_cell_id="cell_001",
        scientific_unit_id="unit_001",
        scientific_unit_raw_identity_sha256=_sha("unit-raw-001"),
        seed_id="seed_001",
    )
    second = _four_run_evidence(
        case_id="global_cell_b",
        scientific_cell_id="cell_002",
        scientific_unit_id="unit_002",
        scientific_unit_raw_identity_sha256=_sha("unit-raw-002"),
        seed_id="seed_002",
    )
    changed_v03_contract = _sha("another-v03-environment-contract")
    repaired_second = []
    for evidence in second:
        changed = _mutate_compute(
            evidence,
            lambda compute: compute.update(
                {"v03_environment_contract_raw_sha256": changed_v03_contract}
            ),
        )
        repaired_second.append(
            _mutate_binding(
                changed,
                v03_environment_contract_raw_sha256=changed_v03_contract,
            )
        )
    combined = first + repaired_second

    with pytest.raises(
        bridge.SumoMethodPairBridgeError,
        match="bundle-global execution identity changed",
    ):
        _derive_bundle(combined)


def test_rejects_two_scientific_unit_ids_reusing_one_raw_identity() -> None:
    repeated_raw_identity = _sha("byte-exact-repeated-scientific-unit")
    first = _four_run_evidence(
        case_id="pseudo_cell_a",
        scientific_cell_id="cell_001",
        scientific_unit_id="unit_001",
        scientific_unit_raw_identity_sha256=repeated_raw_identity,
        seed_id="seed_001",
    )
    second = _four_run_evidence(
        case_id="pseudo_cell_b",
        scientific_cell_id="cell_002",
        scientific_unit_id="unit_002",
        scientific_unit_raw_identity_sha256=repeated_raw_identity,
        seed_id="seed_002",
    )

    with pytest.raises(
        bridge.SumoMethodPairBridgeError,
        match="two scientific unit ids reuse one raw identity",
    ):
        _derive_bundle(first + second)


def test_metric_crosswalk_preserves_integer_larger_than_binary64_exact_range() -> None:
    huge_exact_integer = 2**53 + 1
    native_receipt = {
        "metric_records": [
            {
                "denominator": 1,
                "metric_id": bridge.PRIMARY_METRIC_ID,
                "numerator": huge_exact_integer,
                "unit": "milliseconds",
            }
        ]
    }
    contract = _load(BRIDGE_CONTRACT_RAW)

    records, primary = bridge._metric_records(native_receipt, contract=contract)

    assert records[0]["numerator"] == huge_exact_integer
    assert primary["numerator"] == huge_exact_integer
    assert int(float(primary["numerator"])) != primary["numerator"]
    with pytest.raises(
        bridge.SumoMethodPairBridgeError,
        match="native metric rational must use exact integers",
    ):
        bridge._metric_records(
            {
                "metric_records": [
                    {
                        "denominator": 1,
                        "metric_id": bridge.PRIMARY_METRIC_ID,
                        "numerator": float(huge_exact_integer),
                        "unit": "milliseconds",
                    }
                ]
            },
            contract=contract,
        )
