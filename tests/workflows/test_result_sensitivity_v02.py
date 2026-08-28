from __future__ import annotations

import copy
import inspect
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from scripts.remote import aggregate_result_sensitivity_v02 as aggregate_module
from scripts.remote import derive_registered_seeds_v01 as seed_module
from scripts.remote.compute_audit_common import (
    ComputeAuditError,
    canonical_json_bytes,
    load_json_file,
    sha256_bytes,
    sha256_value,
)

ROOT = Path(__file__).resolve().parents[2]
SENSITIVITY_PATH = ROOT / "configs/environments/result_sensitivity_contract_v0.2.json"
RUNTIME_PATH = ROOT / "configs/environments/compute_runtime_contract_v0.2.json"
SEED_PATH = ROOT / "configs/environments/seed_registry_v0.1.json"
SOURCE_COMMIT = "8f3f8521d3944ba00d6797cf8d59b486aa0f0485"


def _sha(label: str) -> str:
    return sha256_bytes(label.encode("utf-8"))


def _nested_set(target: dict[str, Any], path: str, value: Any) -> None:
    current = target
    components = path.split(".")
    for component in components[:-1]:
        current = current.setdefault(component, {})
    current[components[-1]] = value


def _stable_identity(runtime: dict[str, Any], *, label: str = "same") -> dict[str, Any]:
    stable: dict[str, Any] = {}
    fields = runtime["runtime_sensitivity_rules"]
    for path in (
        fields["full_runtime_fields"]
        + fields["software_runtime_fields"]
        + fields["hardware_fields"]
    ):
        _nested_set(stable, path, _sha(f"{path}:{label}") if path.endswith("sha256") else label)
    return stable


def _pair(stable: dict[str, Any], *, result_manifest_sha256: str) -> dict[str, Any]:
    comparison: dict[str, Any] = {}

    def read(path: str) -> Any:
        value: Any = stable
        for component in path.split("."):
            value = value[component]
        return value

    runtime, _ = load_json_file(RUNTIME_PATH, name="runtime", require_canonical=False)
    for path in (
        runtime["runtime_sensitivity_rules"]["full_runtime_fields"]
        + runtime["runtime_sensitivity_rules"]["software_runtime_fields"]
        + runtime["runtime_sensitivity_rules"]["hardware_fields"]
    ):
        comparison[path] = read(path)
    return {
        "comparison_values": comparison,
        "eligible": True,
        "formal_admission": True,
        "internal_consistency": True,
        "process_nonce": _sha("environment-process"),
        "result_manifest_sha256": result_manifest_sha256,
        "run_id": "environment_campaign_run",
        "schema_version": "COMPUTE_ENVIRONMENT_PAIR-v0.2",
        "source_identity": {
            "git_clean": True,
            "git_repository": True,
            "git_status_probe_ok": True,
            "preregistered_source_commit": SOURCE_COMMIT,
            "source_commit": SOURCE_COMMIT,
        },
        "stable_identity_sha256": sha256_value(stable),
        "workload_id": "sensitivity_campaign",
        "workload_spec_sha256": _sha("workload-specification"),
    }


def _metric() -> dict[str, Any]:
    return {
        "allowed_r2_category_transitions": [
            "BETTER->BETTER",
            "EQUIVALENT->EQUIVALENT",
            "WORSE->WORSE",
        ],
        "direction": "LOWER_IS_BETTER",
        "endpoint_role": "PRIMARY",
        "formula": "mean vehicle delay relative to free-flow travel time",
        "metric_id": "mean_delay",
        "multiplicity_family": "primary_mobility",
        "practical_equivalence_margin_hex": (0.1).hex(),
        "r0_absolute_tolerance_hex": (1e-12).hex(),
        "r0_comparison": "NUMERIC_EQUIVALENCE",
        "r0_relative_tolerance_hex": (1e-12).hex(),
        "r2_advantage_absolute_tolerance_hex": (2.0).hex(),
        "r2_advantage_relative_tolerance_hex": (0.0).hex(),
        "r2_method_shift_absolute_tolerance_hex": (2.0).hex(),
        "tolerance_basis": "PRESPECIFIED_MINIMUM_PRACTICALLY_IMPORTANT_DIFFERENCE",
        "tolerance_source_id": "analysis_protocol_delay_threshold",
        "unit": "s_per_vehicle",
    }


def _fixed_budget() -> dict[str, Any]:
    return {
        "budget_id": "fixed_epochs",
        "planned_wall_clock_seconds_hex": None,
        "planned_work_count": 100,
        "semantics": "FIXED_WORK",
        "wall_clock_qc": None,
        "work_unit": "EPOCHS",
    }


def _wall_budget() -> dict[str, Any]:
    return {
        "budget_id": "wall_time",
        "planned_wall_clock_seconds_hex": (60.0).hex(),
        "planned_work_count": None,
        "semantics": "WALL_CLOCK",
        "wall_clock_qc": {
            "max_background_load_fraction_hex": (0.1).hex(),
            "max_clock_variation_fraction_hex": (0.05).hex(),
            "max_duration_deviation_fraction_hex": (0.01).hex(),
            "max_power_variation_fraction_hex": (0.1).hex(),
            "minimum_samples": 3,
            "require_clock_power_recording": True,
            "require_resource_exclusivity": True,
        },
        "work_unit": "SECONDS",
    }


def _make_fixture(
    *,
    plan_mutator: Callable[[dict[str, Any]], None] | None = None,
    clone_units: bool = False,
    wall_clock: bool = False,
    environment_b_stable: dict[str, Any] | None = None,
    environment_b_candidate: float = 9.0,
    fixed_actual_count: int = 100,
) -> dict[str, Any]:
    sensitivity, sensitivity_raw = load_json_file(
        SENSITIVITY_PATH, name="sensitivity", require_canonical=False
    )
    runtime, runtime_raw = load_json_file(RUNTIME_PATH, name="runtime", require_canonical=False)
    seed_registry, seed_raw = load_json_file(SEED_PATH, name="seed", require_canonical=False)
    environments = ["environment_a", "environment_b"]
    method_artifacts = {
        _sha("candidate-config"): b"candidate-config",
        _sha("candidate-code"): b"candidate-code",
        _sha("baseline-config"): b"baseline-config",
        _sha("baseline-code"): b"baseline-code",
    }
    methods = [
        {
            "configuration_sha256": _sha("candidate-config"),
            "frozen_before_observation": True,
            "implementation_sha256": _sha("candidate-code"),
            "method_id": "candidate",
            "role": "CANDIDATE",
            "selection_basis": "proposed physics-informed urban traffic control method",
        },
        {
            "configuration_sha256": _sha("baseline-config"),
            "frozen_before_observation": True,
            "implementation_sha256": _sha("baseline-code"),
            "method_id": "strongest_baseline",
            "role": "STRONGEST_BASELINE",
            "selection_basis": "strongest prespecified comparator on the development benchmark",
        },
    ]
    cases = []
    scientific_input_artifacts: dict[str, bytes] = {}
    for index in range(3):
        scientific_index = 0 if clone_units else index
        scientific_input_raw = f"input-{scientific_index}".encode()
        scientific_input_sha = sha256_bytes(scientific_input_raw)
        scientific_input_artifacts[scientific_input_sha] = scientific_input_raw
        cases.append(
            {
                "case_id": f"case_{index}",
                "scientific_input_sha256": scientific_input_sha,
                "scientific_unit_id": f"city_event_{scientific_index}",
                "scientific_unit_type": "city_event",
            }
        )
    budget = _wall_budget() if wall_clock else _fixed_budget()
    assignments: dict[str, bytes] = {}
    seed_manifest = []
    assignment_by_cell: dict[tuple[str, int], str] = {}
    for case in cases:
        for repeat_index in range(1):
            assignment = seed_module.build_assignment(
                registry=seed_registry,
                registry_raw=seed_raw,
                experiment_id="sensitivity_canary",
                scientific_replicate_id=case["scientific_unit_id"],
                scientific_replicate_unit=case["scientific_unit_type"],
                algorithmic_repeat_index=repeat_index,
            )
            raw = canonical_json_bytes(assignment)
            assignment_sha = sha256_bytes(raw)
            assignments[assignment_sha] = raw
            assignment_by_cell[(case["case_id"], repeat_index)] = assignment_sha
            seed_manifest.append(
                {
                    "case_id": case["case_id"],
                    "repeat_index": repeat_index,
                    "seed_assignment_sha256": assignment_sha,
                }
            )
    seed_manifest.sort(key=lambda row: (row["case_id"], row["repeat_index"]))
    expected = []
    for environment in environments:
        for stage, repeat_indices in (("R0", range(3)), ("R1", range(1))):
            for case in cases:
                for method in methods:
                    for metric_id in ("mean_delay",):
                        for repeat_index in repeat_indices:
                            observation_id = (
                                f"obs_{environment}_{stage}_{case['case_id']}_"
                                f"{method['method_id']}_{metric_id}_{repeat_index}"
                            )
                            expected.append(
                                {
                                    "budget_id": budget["budget_id"],
                                    "case_id": case["case_id"],
                                    "environment_id": environment,
                                    "method_id": method["method_id"],
                                    "metric_id": metric_id,
                                    "observation_id": observation_id,
                                    "repeat_index": repeat_index,
                                    "seed_assignment_sha256": assignment_by_cell[
                                        (case["case_id"], 0)
                                    ],
                                    "stage": stage,
                                }
                            )
    expected.sort(key=lambda row: row["observation_id"])
    plan = {
        "analysis_id": "sensitivity_canary",
        "budget_specifications": [budget],
        "environments": environments,
        "environment_workloads": [
            {
                "environment_id": environment,
                "workload_id": "sensitivity_campaign",
                "workload_spec_sha256": _sha("workload-specification"),
            }
            for environment in environments
        ],
        "expected_observations": expected,
        "methods": methods,
        "metrics": [_metric()],
        "multiple_comparison_strategy": {
            "confirmatory_endpoint_ids": ["mean_delay"],
            "familywise_alpha_hex": (0.05).hex(),
            "familywise_strategy": "NONE_SINGLE_PRIMARY",
            "scientific_inference_artifact_required_separately": True,
        },
        "preregistered_plan_sha256": aggregate_module.ZERO_SHA256,
        "preregistration_entry_id": "sensitivity_canary_registration",
        "r2_environment_pairs": [
            {
                "environment_a": "environment_a",
                "environment_b": "environment_b",
                "pair_id": "cpu_cross_machine",
            }
        ],
        "runtime_contract_sha256": sha256_bytes(runtime_raw),
        "schema_version": sensitivity["analysis_plan_schema_version"],
        "scientific_cases": cases,
        "seed_assignment_manifest": seed_manifest,
        "seed_registry_sha256": sha256_bytes(seed_raw),
        "sensitivity_contract_sha256": sha256_bytes(sensitivity_raw),
        "source_commit": SOURCE_COMMIT,
    }
    if plan_mutator is not None:
        plan_mutator(plan)
    plan["preregistered_plan_sha256"] = aggregate_module.analysis_plan_commitment(plan)
    preregistry = {
        "entries": [
            {
                "analysis_id": plan["analysis_id"],
                "entry_id": plan["preregistration_entry_id"],
                "preregistered_plan_sha256": plan["preregistered_plan_sha256"],
                "registered_at_utc": "2026-08-28T00:00:00Z",
                "source_commit": plan["source_commit"],
            }
        ],
        "policy": {
            "analysis_plan_commitment_algorithm": (
                "SHA256_CANONICAL_JSON_WITH_ZEROED_PREREGISTERED_PLAN_SHA256-v1"
            ),
            "entry_must_precede_first_result": True,
            "metric_contracts_are_frozen_by_plan_commitment": True,
            "registry_is_repository_controlled": True,
        },
        "registry_id": "test_preregistry_v02",
        "schema_version": sensitivity["preregistration"]["registry_schema_version"],
    }
    plan_raw = canonical_json_bytes(plan)
    preregistry_raw = canonical_json_bytes(preregistry)
    result_artifacts: dict[str, bytes] = {}
    seed_receipts: dict[str, bytes] = {}
    qc_artifacts: dict[str, bytes] = {}
    workload_spec_artifacts = {_sha("workload-specification"): b"workload-specification"}
    observation_records = []
    cases_by_id = {case["case_id"]: case for case in cases}
    methods_by_id = {method["method_id"]: method for method in methods}
    for row in plan["expected_observations"]:
        case = cases_by_id[row["case_id"]]
        method = methods_by_id[row["method_id"]]
        candidate_value = (
            9.0 if row["environment_id"] == "environment_a" else environment_b_candidate
        )
        value = candidate_value if method["role"] == "CANDIDATE" else 10.0
        process_nonce = _sha(
            f"process:{row['environment_id']}:{row['stage']}:{row['case_id']}:"
            f"{row['method_id']}:{row['repeat_index']}"
        )
        if wall_clock:
            budget_execution = {
                "actual_wall_clock_seconds_hex": (60.0).hex(),
                "actual_work_count": None,
                "clock_power_artifact_sha256": None,
                "finished_monotonic_ns": 61_000_000_000,
                "load_envelope_artifact_sha256": None,
                "resource_exclusive": True,
                "semantics": "WALL_CLOCK",
                "started_monotonic_ns": 1_000_000_000,
                "work_unit": "SECONDS",
            }
        else:
            budget_execution = {
                "actual_wall_clock_seconds_hex": None,
                "actual_work_count": fixed_actual_count,
                "clock_power_artifact_sha256": None,
                "finished_monotonic_ns": None,
                "load_envelope_artifact_sha256": None,
                "resource_exclusive": True,
                "semantics": "FIXED_WORK",
                "started_monotonic_ns": None,
                "work_unit": "EPOCHS",
            }
        result = {
            "analysis_plan_sha256": sha256_bytes(plan_raw),
            "budget_execution": budget_execution,
            "budget_id": row["budget_id"],
            "case_id": row["case_id"],
            "environment_id": row["environment_id"],
            "execution_process_nonce_sha256": process_nonce,
            "method_configuration_sha256": method.get(
                "configuration_sha256", _sha("intentionally-unbound-method-config")
            ),
            "method_id": row["method_id"],
            "method_implementation_sha256": method["implementation_sha256"],
            "metric_id": row["metric_id"],
            "normalized_result": {"unit": "s_per_vehicle", "value_hex": value.hex()},
            "observation_id": row["observation_id"],
            "produced_at_utc": "2026-08-29T00:00:00Z",
            "repeat_index": row["repeat_index"],
            "schema_version": sensitivity["result_artifact_schema_version"],
            "scientific_input_sha256": case["scientific_input_sha256"],
            "scientific_unit_id": case["scientific_unit_id"],
            "seed_assignment_sha256": row["seed_assignment_sha256"],
            "source_commit": SOURCE_COMMIT,
            "stage": row["stage"],
        }
        result_raw = canonical_json_bytes(result)
        result_sha = sha256_bytes(result_raw)
        result_artifacts[result_sha] = result_raw
        assignment_value = next(
            value
            for digest, raw in assignments.items()
            if digest == row["seed_assignment_sha256"]
            for value in [
                aggregate_module.load_json_bytes(raw, name="assignment", require_canonical=True)
            ]
        )
        seed_receipt = {
            "analysis_plan_sha256": sha256_bytes(plan_raw),
            "assignment_sha256": row["seed_assignment_sha256"],
            "case_id": row["case_id"],
            "environment_id": row["environment_id"],
            "event_sequence": [
                "PYTHONHASHSEED_EXPORTED",
                "INTERPRETER_STARTED",
                "PYTHONHASHSEED_READ_BACK",
            ],
            "method_id": row["method_id"],
            "interpreter_started_at_utc": "2026-08-28T23:30:00Z",
            "process_nonce_sha256": process_nonce,
            "pythonhashseed_export_value": assignment_value["pythonhashseed_export_value"],
            "pythonhashseed_observed_at_process_start": assignment_value[
                "pythonhashseed_export_value"
            ],
            "pythonhashseed_set_before_interpreter_start": True,
            "repeat_index": row["repeat_index"],
            "schema_version": sensitivity["seed_start_binding_schema_version"],
            "source_commit": SOURCE_COMMIT,
            "stage": row["stage"],
        }
        seed_receipt_raw = canonical_json_bytes(seed_receipt)
        seed_receipt_sha = sha256_bytes(seed_receipt_raw)
        seed_receipts[seed_receipt_sha] = seed_receipt_raw
        observation_records.append(
            {
                "observation_id": row["observation_id"],
                "result_artifact_sha256": result_sha,
                "seed_start_receipt_sha256": seed_receipt_sha,
            }
        )
    observation_records.sort(key=lambda row: row["observation_id"])
    observations = {
        "analysis_id": plan["analysis_id"],
        "analysis_plan_sha256": sha256_bytes(plan_raw),
        "preregistration_registry_sha256": sha256_bytes(preregistry_raw),
        "records": observation_records,
        "schema_version": sensitivity["observations_schema_version"],
        "sealed_at_utc": "2026-08-29T01:00:00Z",
    }
    stable_a = _stable_identity(runtime)
    stable_b = copy.deepcopy(environment_b_stable or stable_a)
    pre_a = canonical_json_bytes(
        {
            "collected_at_utc": "2026-08-28T23:00:00+00:00",
            "environment_id": "environment_a",
            "stable_identity": stable_a,
        }
    )
    post_a = canonical_json_bytes(
        {
            "collected_at_utc": "2026-08-29T00:30:00+00:00",
            "environment_id": "environment_a",
            "stable_identity": stable_a,
        }
    )
    pre_b = canonical_json_bytes(
        {
            "collected_at_utc": "2026-08-28T23:00:00+00:00",
            "environment_id": "environment_b",
            "stable_identity": stable_b,
        }
    )
    post_b = canonical_json_bytes(
        {
            "collected_at_utc": "2026-08-29T00:30:00+00:00",
            "environment_id": "environment_b",
            "stable_identity": stable_b,
        }
    )
    result_manifest_by_environment = {}
    for environment in environments:
        result_manifest_by_environment[environment] = sha256_value(
            {
                "analysis_plan_sha256": sha256_bytes(plan_raw),
                "environment_process_nonce": _sha("environment-process"),
                "environment_run_id": "environment_campaign_run",
                "environment_id": environment,
                "result_artifact_sha256": sorted(
                    record["result_artifact_sha256"]
                    for record in observation_records
                    if next(
                        row
                        for row in plan["expected_observations"]
                        if row["observation_id"] == record["observation_id"]
                    )["environment_id"]
                    == environment
                ),
                "schema_version": sensitivity["environment_result_manifest_schema_version"],
                "workload_id": "sensitivity_campaign",
                "workload_spec_sha256": _sha("workload-specification"),
            }
        )
    pairs = {
        sha256_bytes(pre_a): _pair(
            stable_a,
            result_manifest_sha256=result_manifest_by_environment["environment_a"],
        ),
        sha256_bytes(pre_b): _pair(
            stable_b,
            result_manifest_sha256=result_manifest_by_environment["environment_b"],
        ),
    }

    def verifier(**kwargs: Any) -> dict[str, Any]:
        assert set(kwargs) == {"pre_raw", "post_raw", "contract", "contract_raw"}
        return copy.deepcopy(pairs[sha256_bytes(kwargs["pre_raw"])])

    return {
        "analysis_plan_raw": plan_raw,
        "environment_evidence": {
            "environment_a": (pre_a, post_a),
            "environment_b": (pre_b, post_b),
        },
        "_test_environment_verifier": verifier,
        "method_artifacts": method_artifacts,
        "observations_raw": canonical_json_bytes(observations),
        "preregistry_raw": preregistry_raw,
        "qc_artifacts": qc_artifacts,
        "result_artifacts": result_artifacts,
        "scientific_input_artifacts": scientific_input_artifacts,
        "runtime_contract": runtime,
        "runtime_contract_raw": runtime_raw,
        "seed_assignment_artifacts": assignments,
        "seed_registry_raw": seed_raw,
        "seed_start_receipts": seed_receipts,
        "sensitivity_contract": sensitivity,
        "sensitivity_contract_raw": sensitivity_raw,
        "trusted_preregistry_sha256": sha256_bytes(preregistry_raw),
        "workload_spec_artifacts": workload_spec_artifacts,
    }


def _run(fixture: dict[str, Any]) -> dict[str, Any]:
    verifier = fixture.get("_test_environment_verifier")
    arguments = {key: value for key, value in fixture.items() if not key.startswith("_test_")}
    original = aggregate_module._environment_verifier
    if verifier is not None:
        aggregate_module._environment_verifier = lambda: verifier
    try:
        return aggregate_module.aggregate(**arguments)
    finally:
        aggregate_module._environment_verifier = original


def _rewrite_results(fixture: dict[str, Any], mutator: Callable[[dict[str, Any]], None]) -> None:
    plan = aggregate_module.load_json_bytes(
        fixture["analysis_plan_raw"], name="plan", require_canonical=True
    )
    observations = aggregate_module.load_json_bytes(
        fixture["observations_raw"], name="observations", require_canonical=True
    )
    replacement: dict[str, str] = {}
    rewritten: dict[str, bytes] = {}
    for old_sha, raw in fixture["result_artifacts"].items():
        artifact = aggregate_module.load_json_bytes(
            raw, name="result artifact", require_canonical=True
        )
        mutator(artifact)
        changed_raw = canonical_json_bytes(artifact)
        changed_sha = sha256_bytes(changed_raw)
        replacement[old_sha] = changed_sha
        rewritten[changed_sha] = changed_raw
    for record in observations["records"]:
        record["result_artifact_sha256"] = replacement[record["result_artifact_sha256"]]
    fixture["result_artifacts"] = rewritten
    fixture["observations_raw"] = canonical_json_bytes(observations)
    rows = {row["observation_id"]: row for row in plan["expected_observations"]}
    manifests: dict[str, str] = {}
    for environment_id in plan["environments"]:
        manifests[environment_id] = sha256_value(
            {
                "analysis_plan_sha256": sha256_bytes(fixture["analysis_plan_raw"]),
                "environment_process_nonce": _sha("environment-process"),
                "environment_run_id": "environment_campaign_run",
                "environment_id": environment_id,
                "result_artifact_sha256": sorted(
                    record["result_artifact_sha256"]
                    for record in observations["records"]
                    if rows[record["observation_id"]]["environment_id"] == environment_id
                ),
                "schema_version": fixture["sensitivity_contract"][
                    "environment_result_manifest_schema_version"
                ],
                "workload_id": "sensitivity_campaign",
                "workload_spec_sha256": _sha("workload-specification"),
            }
        )
    pairs: dict[str, dict[str, Any]] = {}
    for environment_id, (pre_raw, _) in fixture["environment_evidence"].items():
        pre = aggregate_module.load_json_bytes(
            pre_raw, name="synthetic ENV_PRE", require_canonical=True
        )
        pairs[sha256_bytes(pre_raw)] = _pair(
            pre["stable_identity"], result_manifest_sha256=manifests[environment_id]
        )

    def verifier(**kwargs: Any) -> dict[str, Any]:
        return copy.deepcopy(pairs[sha256_bytes(kwargs["pre_raw"])])

    fixture["_test_environment_verifier"] = verifier


def test_v02_passes_complete_fixed_work_matrix_and_marks_engineering_qc() -> None:
    fixture = _make_fixture()
    report = _run(fixture)
    assert report["overall_engineering_qc_pass"] is True
    assert report["scientific_inference_required_separately"] is True
    assert report["engineering_qc_only"] is True
    assert report["formal_engineering_qc_pass"] is False
    assert report["formal_preregistration_admission"] is False
    assert report["preregistration_evidence_level"] == ("DIAGNOSTIC_EXTERNAL_OPERATOR_SHA256")
    assert len(report["r0_same_machine_repeatability"]) == 12
    assert all(
        row["independent_scientific_unit_count"] == 3
        for row in report["r1_paired_candidate_baseline"]
    )
    r2 = report["r2_cross_machine_sensitivity"][0]
    assert r2["identical_stable_identity"] is True
    assert r2["equivalent_runtime_reproduction_verdict"] == "PASS"
    assert r2["different_runtime_robustness_verdict"] == "NOT_APPLICABLE"
    plan = aggregate_module.load_json_bytes(
        fixture["analysis_plan_raw"], name="plan", require_canonical=True
    )
    r0_seed_hashes = {
        row["seed_assignment_sha256"]
        for row in plan["expected_observations"]
        if row["stage"] == "R0"
        and row["environment_id"] == "environment_a"
        and row["case_id"] == "case_0"
        and row["method_id"] == "candidate"
    }
    assert len(r0_seed_hashes) == 1


def test_public_aggregate_cannot_replace_the_compute_v02_verifier() -> None:
    assert "environment_verifier" not in inspect.signature(aggregate_module.aggregate).parameters
    fixture = _make_fixture()
    arguments = {key: value for key, value in fixture.items() if not key.startswith("_test_")}
    with pytest.raises(ComputeAuditError, match="ENV_PRE v0.2 receipt keys"):
        aggregate_module.aggregate(**arguments)


def test_weak_plan_missing_baseline_matrix_cell_is_rejected() -> None:
    fixture = _make_fixture(plan_mutator=lambda plan: plan["expected_observations"].pop())
    with pytest.raises(ComputeAuditError, match="complete R0/R1 method matrix"):
        _run(fixture)


def test_rehashed_weaker_sensitivity_contract_is_rejected_by_authority_hash() -> None:
    contract, _ = load_json_file(SENSITIVITY_PATH, name="sensitivity", require_canonical=False)
    contract["minimums"]["r0_repeats_per_cell"] = 2
    with pytest.raises(ComputeAuditError, match="authority hash"):
        aggregate_module.validate_sensitivity_contract(contract, canonical_json_bytes(contract))


def test_observations_cannot_self_report_value_hex() -> None:
    fixture = _make_fixture()
    observations = aggregate_module.load_json_bytes(
        fixture["observations_raw"], name="observations", require_canonical=True
    )
    observations["records"][0]["value_hex"] = (999.0).hex()
    fixture["observations_raw"] = canonical_json_bytes(observations)
    with pytest.raises(ComputeAuditError, match="observation record"):
        _run(fixture)


def test_result_value_change_without_manifest_hash_change_is_rejected() -> None:
    fixture = _make_fixture()
    digest = next(iter(fixture["result_artifacts"]))
    artifact = aggregate_module.load_json_bytes(
        fixture["result_artifacts"][digest], name="result", require_canonical=True
    )
    artifact["normalized_result"]["value_hex"] = (999.0).hex()
    fixture["result_artifacts"][digest] = canonical_json_bytes(artifact)
    with pytest.raises(ComputeAuditError, match="key does not match canonical artifact bytes"):
        _run(fixture)


def test_raw_environment_receipts_are_replayed_not_pair_self_hashes() -> None:
    fixture = _make_fixture()
    calls: list[tuple[bytes, bytes]] = []
    original = fixture["_test_environment_verifier"]

    def verifier(**kwargs: Any) -> dict[str, Any]:
        calls.append((kwargs["pre_raw"], kwargs["post_raw"]))
        return original(**kwargs)

    fixture["_test_environment_verifier"] = verifier
    _run(fixture)
    assert calls == [
        fixture["environment_evidence"]["environment_a"],
        fixture["environment_evidence"]["environment_b"],
    ]


def test_internal_consistency_cannot_replace_trusted_launcher_admission() -> None:
    fixture = _make_fixture()
    original = fixture["_test_environment_verifier"]

    def verifier(**kwargs: Any) -> dict[str, Any]:
        pair = original(**kwargs)
        pair["formal_admission"] = False
        return pair

    fixture["_test_environment_verifier"] = verifier
    with pytest.raises(ComputeAuditError, match="trusted-launcher formal admission"):
        _run(fixture)


def test_env_post_must_bind_the_exact_environment_result_artifact_set() -> None:
    fixture = _make_fixture()
    original = fixture["_test_environment_verifier"]

    def verifier(**kwargs: Any) -> dict[str, Any]:
        pair = original(**kwargs)
        pair["result_manifest_sha256"] = _sha("forged-result-set")
        return pair

    fixture["_test_environment_verifier"] = verifier
    with pytest.raises(ComputeAuditError, match="ENV_POST result manifest"):
        _run(fixture)


def test_environment_pair_must_bind_the_preregistered_workload_specification() -> None:
    fixture = _make_fixture()
    original = fixture["_test_environment_verifier"]

    def verifier(**kwargs: Any) -> dict[str, Any]:
        pair = original(**kwargs)
        pair["workload_spec_sha256"] = _sha("unrelated-workload")
        return pair

    fixture["_test_environment_verifier"] = verifier
    with pytest.raises(ComputeAuditError, match="another workload specification"):
        _run(fixture)


def test_cloned_case_ids_do_not_create_independent_scientific_units() -> None:
    with pytest.raises(ComputeAuditError, match="scientific unit ids must be distinct"):
        _run(_make_fixture(clone_units=True))


def test_relabeling_one_byte_identical_input_does_not_create_a_new_unit() -> None:
    def clone_input(plan: dict[str, Any]) -> None:
        shared = plan["scientific_cases"][0]["scientific_input_sha256"]
        for case in plan["scientific_cases"]:
            case["scientific_input_sha256"] = shared

    with pytest.raises(ComputeAuditError, match="byte-identical inputs are not units"):
        _run(_make_fixture(plan_mutator=clone_input))


def test_scientific_input_hash_is_replayed_from_raw_bytes() -> None:
    fixture = _make_fixture()
    digest = next(iter(fixture["scientific_input_artifacts"]))
    fixture["scientific_input_artifacts"][digest] = b"different scientific input bytes"
    with pytest.raises(ComputeAuditError, match="does not match raw bytes"):
        _run(fixture)


def test_one_seed_assignment_cannot_be_reused_for_another_scientific_unit() -> None:
    def reuse_assignment(plan: dict[str, Any]) -> None:
        source = next(
            row["seed_assignment_sha256"]
            for row in plan["seed_assignment_manifest"]
            if row["case_id"] == "case_0"
        )
        for row in plan["seed_assignment_manifest"]:
            if row["case_id"] == "case_1":
                row["seed_assignment_sha256"] = source
        for row in plan["expected_observations"]:
            if row["case_id"] == "case_1":
                row["seed_assignment_sha256"] = source

    fixture = _make_fixture(plan_mutator=reuse_assignment)
    plan = aggregate_module.load_json_bytes(
        fixture["analysis_plan_raw"], name="plan", require_canonical=True
    )
    required = {row["seed_assignment_sha256"] for row in plan["expected_observations"]}
    fixture["seed_assignment_artifacts"] = {
        digest: raw
        for digest, raw in fixture["seed_assignment_artifacts"].items()
        if digest in required
    }
    with pytest.raises(ComputeAuditError, match="not derived from the registered algorithm"):
        _run(fixture)


def test_strongest_baseline_string_without_code_and_config_binding_is_rejected() -> None:
    def weaken(plan: dict[str, Any]) -> None:
        baseline = next(
            method for method in plan["methods"] if method["role"] == "STRONGEST_BASELINE"
        )
        baseline.pop("configuration_sha256")

    fixture = _make_fixture(plan_mutator=weaken)
    with pytest.raises(ComputeAuditError, match="method 1"):
        _run(fixture)


def test_method_hashes_are_replayed_from_raw_implementation_and_configuration() -> None:
    fixture = _make_fixture()
    digest = next(iter(fixture["method_artifacts"]))
    fixture["method_artifacts"][digest] = b"substituted method bytes"
    with pytest.raises(ComputeAuditError, match="does not match raw bytes"):
        _run(fixture)


def test_candidate_and_baseline_cannot_clone_one_method_binding() -> None:
    def clone_method(plan: dict[str, Any]) -> None:
        candidate = next(method for method in plan["methods"] if method["role"] == "CANDIDATE")
        baseline = next(
            method for method in plan["methods"] if method["role"] == "STRONGEST_BASELINE"
        )
        baseline["implementation_sha256"] = candidate["implementation_sha256"]
        baseline["configuration_sha256"] = candidate["configuration_sha256"]

    with pytest.raises(ComputeAuditError, match="cannot clone one method binding"):
        _run(_make_fixture(plan_mutator=clone_method))


def test_r1_candidate_and_baseline_cannot_use_different_budgets() -> None:
    def change_budget(plan: dict[str, Any]) -> None:
        second = copy.deepcopy(plan["budget_specifications"][0])
        second["budget_id"] = "fixed_epochs_other"
        plan["budget_specifications"].append(second)
        target = next(
            row
            for row in plan["expected_observations"]
            if row["stage"] == "R1" and row["method_id"] == "candidate"
        )
        target["budget_id"] = second["budget_id"]

    fixture = _make_fixture(plan_mutator=change_budget)
    with pytest.raises(ComputeAuditError, match="same preregistered budget"):
        _run(fixture)


def test_r0_repeats_cannot_switch_preregistered_budget() -> None:
    def change_repeat_budget(plan: dict[str, Any]) -> None:
        second = copy.deepcopy(plan["budget_specifications"][0])
        second["budget_id"] = "fixed_epochs_repeat_other"
        plan["budget_specifications"].append(second)
        for row in plan["expected_observations"]:
            if (
                row["stage"] == "R0"
                and row["environment_id"] == "environment_a"
                and row["case_id"] == "case_0"
                and row["metric_id"] == "mean_delay"
                and row["repeat_index"] == 1
            ):
                row["budget_id"] = second["budget_id"]

    fixture = _make_fixture(plan_mutator=change_repeat_budget)
    with pytest.raises(ComputeAuditError, match="R0 repeats must use one identical"):
        _run(fixture)


def test_full_runtime_change_is_robustness_not_equivalent_runtime_reproduction() -> None:
    runtime, _ = load_json_file(RUNTIME_PATH, name="runtime", require_canonical=False)
    changed = _stable_identity(runtime)
    changed["python_runtime"]["major_minor"] = "3.12"
    report = _run(_make_fixture(environment_b_stable=changed))
    row = report["r2_cross_machine_sensitivity"][0]
    assert row["runtime_classification"] == "FULL_RUNTIME_SENSITIVITY"
    assert row["different_runtime_robustness_verdict"] == "PASS"
    assert row["equivalent_runtime_reproduction_verdict"] == "NOT_APPLICABLE"


def test_any_nonidentical_classified_environment_is_not_equivalent_runtime() -> None:
    runtime, _ = load_json_file(RUNTIME_PATH, name="runtime", require_canonical=False)
    changed = _stable_identity(runtime)
    changed["software_identity"]["lock_set_sha256"] = _sha("different-lock")
    report = _run(_make_fixture(environment_b_stable=changed))
    row = report["r2_cross_machine_sensitivity"][0]
    assert row["runtime_classification"] == "SOFTWARE_RUNTIME_SENSITIVITY"
    assert row["different_runtime_robustness_verdict"] == "PASS"
    assert row["equivalent_runtime_reproduction_verdict"] == "NOT_APPLICABLE"


def test_stable_identity_difference_outside_classification_rules_fails_closed() -> None:
    runtime, _ = load_json_file(RUNTIME_PATH, name="runtime", require_canonical=False)
    changed = _stable_identity(runtime)
    changed["thread_environment"] = {"OMP_NUM_THREADS": "2"}
    report = _run(_make_fixture(environment_b_stable=changed))
    row = report["r2_cross_machine_sensitivity"][0]
    assert row["runtime_classification"] == "UNCLASSIFIED_STABLE_IDENTITY_DIFFERENCE"
    assert row["passed"] is False
    assert row["unclassified_stable_identity_fields"] == ["thread_environment"]


def test_better_to_equivalent_transition_is_not_accepted_by_default() -> None:
    report = _run(_make_fixture(environment_b_candidate=9.95))
    row = report["r2_cross_machine_sensitivity"][0]
    assert row["category_transition_pass"] is False
    assert row["passed"] is False
    assert any("R2_CATEGORY_TRANSITION_NOT_ALLOWED" in reason for reason in report["reason_codes"])


def test_plan_cannot_preregister_a_better_to_worse_transition_as_success() -> None:
    def weaken(plan: dict[str, Any]) -> None:
        plan["metrics"][0]["allowed_r2_category_transitions"].append("BETTER->WORSE")
        plan["metrics"][0]["allowed_r2_category_transitions"].sort()

    with pytest.raises(ComputeAuditError, match="category invariance"):
        _run(_make_fixture(plan_mutator=weaken))


def test_tolerance_change_cannot_bypass_repository_registry_trust_root() -> None:
    fixture = _make_fixture()
    fixture["trusted_preregistry_sha256"] = _sha("attacker-registry")
    with pytest.raises(ComputeAuditError, match="trusted repository artifact"):
        _run(fixture)


def test_pythonhashseed_must_be_bound_before_interpreter_start() -> None:
    fixture = _make_fixture()
    digest = next(iter(fixture["seed_start_receipts"]))
    receipt = aggregate_module.load_json_bytes(
        fixture["seed_start_receipts"].pop(digest), name="receipt", require_canonical=True
    )
    receipt["pythonhashseed_set_before_interpreter_start"] = False
    raw = canonical_json_bytes(receipt)
    changed_digest = sha256_bytes(raw)
    fixture["seed_start_receipts"][changed_digest] = raw
    observations = aggregate_module.load_json_bytes(
        fixture["observations_raw"], name="observations", require_canonical=True
    )
    for record in observations["records"]:
        if record["seed_start_receipt_sha256"] == digest:
            record["seed_start_receipt_sha256"] = changed_digest
    fixture["observations_raw"] = canonical_json_bytes(observations)
    with pytest.raises(ComputeAuditError, match="not bound before interpreter start"):
        _run(fixture)


def test_result_artifact_must_bind_the_seed_start_process_nonce() -> None:
    fixture = _make_fixture()

    def wrong_nonce(artifact: dict[str, Any]) -> None:
        artifact["execution_process_nonce_sha256"] = _sha(f"wrong:{artifact['observation_id']}")

    _rewrite_results(fixture, wrong_nonce)
    with pytest.raises(ComputeAuditError, match="another seed-start process nonce"):
        _run(fixture)


def test_r0_repeats_require_independent_process_nonces() -> None:
    fixture = _make_fixture()
    observations = aggregate_module.load_json_bytes(
        fixture["observations_raw"], name="observations", require_canonical=True
    )
    selected = [
        record
        for record in observations["records"]
        if "environment_a_R0_case_0_candidate" in record["observation_id"]
    ]
    selected.sort(key=lambda record: record["observation_id"])
    first = aggregate_module.load_json_bytes(
        fixture["seed_start_receipts"][selected[0]["seed_start_receipt_sha256"]],
        name="first seed receipt",
        require_canonical=True,
    )
    second_old_sha = selected[1]["seed_start_receipt_sha256"]
    second = aggregate_module.load_json_bytes(
        fixture["seed_start_receipts"].pop(second_old_sha),
        name="second seed receipt",
        require_canonical=True,
    )
    second["process_nonce_sha256"] = first["process_nonce_sha256"]
    second_raw = canonical_json_bytes(second)
    second_new_sha = sha256_bytes(second_raw)
    fixture["seed_start_receipts"][second_new_sha] = second_raw
    selected[1]["seed_start_receipt_sha256"] = second_new_sha
    fixture["observations_raw"] = canonical_json_bytes(observations)
    with pytest.raises(ComputeAuditError, match="process nonce was cloned"):
        _run(fixture)


def test_seed_assignment_batch_rejects_domain_collision(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry, registry_raw = load_json_file(SEED_PATH, name="seed", require_canonical=False)
    assignment = seed_module.build_assignment(
        registry=registry,
        registry_raw=registry_raw,
        experiment_id="collision_test",
        scientific_replicate_id="city_event_0",
        scientific_replicate_unit="city_event",
        algorithmic_repeat_index=0,
    )
    first_domain, second_domain = registry["domains"][:2]
    assignment["seeds"][second_domain] = assignment["seeds"][first_domain]
    preimage = dict(assignment)
    preimage.pop("assignment_sha256")
    assignment["assignment_sha256"] = sha256_value(preimage)
    raw = canonical_json_bytes(assignment)
    artifact_sha = sha256_bytes(raw)
    plan = {
        "analysis_id": "collision_test",
        "cases": {
            "case_0": {
                "scientific_unit_id": "city_event_0",
                "scientific_unit_type": "city_event",
            }
        },
        "seed_manifest": {("case_0", 0): artifact_sha},
    }
    monkeypatch.setattr(aggregate_module, "build_assignment", lambda **_: assignment)
    with pytest.raises(ComputeAuditError, match="seed-domain collision"):
        aggregate_module._validate_seed_assignments(
            artifacts={artifact_sha: (assignment, raw)},
            required={artifact_sha},
            plan=plan,
            seed_registry=registry,
            seed_registry_raw=registry_raw,
        )


def test_fixed_work_requires_actual_epoch_count_to_match_plan() -> None:
    fixture = _make_fixture(fixed_actual_count=99)
    with pytest.raises(ComputeAuditError, match="actual steps/epochs/episodes"):
        _run(fixture)


def test_finite_inputs_cannot_overflow_to_infinite_advantage_and_pass() -> None:
    fixture = _make_fixture()

    def extreme_values(artifact: dict[str, Any]) -> None:
        artifact["normalized_result"]["value_hex"] = (
            "0x1.fffffffffffffp+1023"
            if artifact["method_id"] == "candidate"
            else "-0x1.fffffffffffffp+1023"
        )

    _rewrite_results(fixture, extreme_values)
    with pytest.raises(ComputeAuditError, match="became non-finite"):
        _run(fixture)


def test_observations_cannot_be_sealed_before_results_and_env_post() -> None:
    fixture = _make_fixture()
    for environment_id, (pre_raw, post_raw) in list(fixture["environment_evidence"].items()):
        post = aggregate_module.load_json_bytes(
            post_raw, name="synthetic ENV_POST", require_canonical=True
        )
        post["collected_at_utc"] = "2026-08-30T00:30:00+00:00"
        fixture["environment_evidence"][environment_id] = (
            pre_raw,
            canonical_json_bytes(post),
        )

    def future_result(artifact: dict[str, Any]) -> None:
        artifact["produced_at_utc"] = "2026-08-30T00:00:00Z"

    _rewrite_results(fixture, future_result)
    with pytest.raises(ComputeAuditError, match="observations were sealed before"):
        _run(fixture)


def test_wall_clock_duration_must_match_plan_and_monotonic_window() -> None:
    fixture = _make_fixture(wall_clock=True)

    def wrong_duration(artifact: dict[str, Any]) -> None:
        seconds = 1.0 if artifact["method_id"] == "candidate" else 1000.0
        artifact["budget_execution"]["actual_wall_clock_seconds_hex"] = seconds.hex()
        artifact["budget_execution"]["finished_monotonic_ns"] = int((seconds + 1.0) * 1_000_000_000)

    _rewrite_results(fixture, wrong_duration)
    with pytest.raises(ComputeAuditError, match="differs from preregistered plan"):
        _run(fixture)


def test_wall_clock_samples_must_span_the_exact_execution_window() -> None:
    fixture = _make_fixture(wall_clock=True)
    qc_artifacts: dict[str, bytes] = {}

    def attach_bad_qc(artifact: dict[str, Any]) -> None:
        execution = artifact["budget_execution"]
        nonce = artifact["execution_process_nonce_sha256"]
        common = {
            "analysis_plan_sha256": artifact["analysis_plan_sha256"],
            "execution_process_nonce_sha256": nonce,
            "observation_id": artifact["observation_id"],
            "source_commit": artifact["source_commit"],
        }
        load = {
            **common,
            "samples": [
                {"background_load_fraction_hex": (0.01).hex(), "monotonic_ns": time_ns}
                for time_ns in (1_000_000_001, 31_000_000_000, 60_999_999_999)
            ],
            "schema_version": "LOAD_ENVELOPE_SAMPLES-v0.2",
        }
        clock = {
            **common,
            "samples": [
                {
                    "clock_mhz_hex": (2000.0).hex(),
                    "monotonic_ns": time_ns,
                    "power_watts_hex": (100.0).hex(),
                }
                for time_ns in (1_000_000_001, 31_000_000_000, 60_999_999_999)
            ],
            "schema_version": "CLOCK_POWER_SAMPLES-v0.2",
        }
        load_raw = canonical_json_bytes(load)
        clock_raw = canonical_json_bytes(clock)
        load_sha = sha256_bytes(load_raw)
        clock_sha = sha256_bytes(clock_raw)
        qc_artifacts[load_sha] = load_raw
        qc_artifacts[clock_sha] = clock_raw
        execution["load_envelope_artifact_sha256"] = load_sha
        execution["clock_power_artifact_sha256"] = clock_sha

    _rewrite_results(fixture, attach_bad_qc)
    fixture["qc_artifacts"] = qc_artifacts
    with pytest.raises(ComputeAuditError, match="endpoints do not cover"):
        _run(fixture)


def test_wall_clock_budget_without_raw_load_and_clock_power_qc_is_rejected() -> None:
    fixture = _make_fixture(wall_clock=True)
    with pytest.raises(ComputeAuditError, match="lowercase SHA-256|lacks raw"):
        _run(fixture)
