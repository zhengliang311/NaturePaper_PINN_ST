"""Apply the non-authorizing v0.4.1 aggregation fence to a v0.4 method pair.

The historical v0.4 contract remains byte-for-byte immutable.  This successor
reruns the production v0.3 verifier from raw evidence and adds allocation
identity to the candidate/baseline common-environment binding.  Its output is
diagnostic only and can never authorize naive pooling or scientific inference.
"""

from __future__ import annotations

import argparse
import math
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

if __package__:
    from scripts.remote import verify_result_sensitivity_method_pair_v04 as v04
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        require_exact_keys,
        require_hex_float,
        require_identifier,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
else:  # pragma: no cover - direct-path deployment import
    import verify_result_sensitivity_method_pair_v04 as v04
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        require_exact_keys,
        require_hex_float,
        require_identifier,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )


DEFAULT_AGGREGATION_FENCE_CONTRACT = Path(
    "configs/environments/result_sensitivity_method_pair_aggregation_fence_contract_v0.4.1.json"
)
EXPECTED_AGGREGATION_FENCE_CONTRACT_SHA256 = (
    "c90780a85be7ae4cb7cfd1c99f0c6b5184254c22a86fb677023f69698aba3e61"
)
UPSTREAM_V04_VERIFIER_RELATIVE_PATH = Path(
    "scripts/remote/verify_result_sensitivity_method_pair_v04.py"
)
EXPECTED_UPSTREAM_V04_VERIFIER_SHA256 = (
    "915d3f12271ab1fdb9dfb25ec2998a60858805a57ecfff2368f6900476dd53b5"
)
REPLAY_SOURCE_CLOSURE = (
    {
        "relative_path": "scripts/remote/collect_compute_environment_v01.py",
        "sha256": "f4966090a8a7511323f807a7ba8e204655afc72eef43853f9602e18c946bfd84",
    },
    {
        "relative_path": "scripts/remote/collect_compute_environment_v03.py",
        "sha256": "38f2b1794734bf41524a9b55e49b1beb36e4d754e2f9cef773e3ba1eda001eae",
    },
    {
        "relative_path": "scripts/remote/compute_audit_common.py",
        "sha256": "7a46317ee1c8a17ee774d4610c936449c20fca3506282c37e76cc20ba1ec47c1",
    },
    {
        "relative_path": "scripts/remote/verify_compute_environment_v03.py",
        "sha256": "0dbcbbd397d6bf8ce5f972e8d358a3efe04400d34b029020f90bde829b4931dd",
    },
    {
        "relative_path": "scripts/remote/verify_result_sensitivity_method_pair_v04.py",
        "sha256": EXPECTED_UPSTREAM_V04_VERIFIER_SHA256,
    },
    {
        "relative_path": "scripts/remote/verify_result_sensitivity_v03.py",
        "sha256": "68f95a73f6e69acf088225dcb9a36087daeeda393e8364c783b6d4a6f81dd210",
    },
)
CONTRACT_SCHEMA_VERSION = "RESULT_SENSITIVITY_METHOD_PAIR_AGGREGATION_FENCE_CONTRACT-v0.4.1"
REPORT_SCHEMA_VERSION = "RESULT_SENSITIVITY_METHOD_PAIR_REPORT-v0.4.1"
AGGREGATION_DISPOSITION = "STRATIFIED_DIAGNOSTIC_ONLY"
ALLOCATION_IDENTITY_BINDING_SOURCE = "FRESH_PRODUCTION_V03_SUBMITTED_SELF_RECORDED_RAW_REPLAY"
COMMON_ENVIRONMENT_FIELDS = (*v04.COMMON_ENVIRONMENT_FIELDS, "allocation_identity_sha256")
FORMAL_BLOCKERS = (
    "AGGREGATION_RESTRICTED_TO_STRATIFIED_DIAGNOSTICS",
    "ALLOCATION_IDENTITY_EXTERNAL_ATTESTATION_NOT_ESTABLISHED",
    "FORMAL_METHOD_PAIR_ADMISSION_NOT_IMPLEMENTED",
    "LEGACY_V04_REPORT_NOT_ACCEPTED_FOR_AGGREGATION",
    "RUNTIME_IMPORT_SOURCE_CLOSURE_EXTERNAL_ATTESTATION_NOT_ESTABLISHED",
    "SCIENTIFIC_EFFECT_EQUIVALENCE_INFERENCE_UNIMPLEMENTED",
    "SCIENTIFIC_INFERENCE_NOT_IMPLEMENTED",
)
NONAUTHORIZING_FALSE_FIELDS = (
    "baseline_calibration_native_metric_derivation_replay_pass",
    "baseline_comparator_reproducible_build_proven",
    "baseline_selection_trusted_chronology_established",
    "cross_method_trusted_external_chronology_established",
    "diagnostic_native_adapter_replay_pass",
    "domain_semantic_unit_fingerprint_replay_pass",
    "external_immutable_execution_roster_established",
    "failed_run_omission_prevention_established",
    "formal_engineering_qc_pass",
    "formal_result_sensitivity_admission",
    "p_value_nonsignificance_interpreted_as_equivalence",
    "parent_cluster_sampling_independence_established",
    "raw_byte_identity_establishes_domain_semantic_independence",
    "scientific_effect_equivalence_evaluated",
    "scientific_independence_established",
    "scientific_inference_supported",
    "seeds_counted_as_scientific_replicates",
    "trusted_launcher_execution_issuance_established",
)

UPSTREAM_V04_REPORT_KEYS = frozenset(
    {
        "analysis_id",
        "baseline_calibration_native_metric_derivation_replay_pass",
        "baseline_comparator_reproducible_build_proven",
        "baseline_selection_summary",
        "baseline_selection_trusted_chronology_established",
        "budget_comparison_mode",
        "budget_specification_replay",
        "candidate_v03_report_sha256",
        "cross_method_randomization_replay_pass",
        "cross_method_trusted_external_chronology_established",
        "declared_execution_roster_byte_commitment_replay_pass",
        "declared_execution_roster_sha256",
        "diagnostic_fixed_work_four_run_block_replay_pass",
        "diagnostic_method_pair_replay_pass",
        "diagnostic_mode_authorized_scientific_input_byte_replay_pass",
        "diagnostic_native_adapter_replay_pass",
        "diagnostic_raw_unit_payload_identity_replay_pass",
        "domain_semantic_unit_fingerprint_replay_pass",
        "external_immutable_execution_roster_established",
        "failed_run_omission_prevention_established",
        "formal_engineering_qc_pass",
        "formal_result_sensitivity_admission",
        "four_run_block_count",
        "four_run_blocks",
        "interpretation_scope",
        "method_by_environment_interactions",
        "method_pair_contract_sha256",
        "method_pair_plan_sha256",
        "native_adapter_status",
        "p_value_nonsignificance_interpreted_as_equivalence",
        "paired_method_effects",
        "parent_cluster_sampling_independence_established",
        "randomized_order_replay",
        "raw_byte_identity_establishes_domain_semantic_independence",
        "reason_codes",
        "schema_version",
        "scientific_effect_equivalence_evaluated",
        "scientific_independence_established",
        "scientific_inference_supported",
        "seeds_counted_as_scientific_replicates",
        "strongest_baseline_v03_report_sha256",
        "supplied_score_baseline_selection_replay_pass",
        "trusted_launcher_execution_issuance_established",
    }
)
UPSTREAM_V04_EXCLUDED_REPORT_KEYS = frozenset(
    {
        "diagnostic_mode_authorized_scientific_input_byte_replay_pass",
        "method_by_environment_interactions",
        "paired_method_effects",
        "reason_codes",
        "schema_version",
    }
)
UPSTREAM_V04_PASSTHROUGH_REPORT_KEYS = UPSTREAM_V04_REPORT_KEYS - UPSTREAM_V04_EXCLUDED_REPORT_KEYS
UPSTREAM_EFFECT_ROW_KEYS = frozenset(
    {
        "candidate_value_hex",
        "cell_id",
        "direction",
        "direction_normalized_candidate_effect_hex",
        "environment_member",
        "family_id",
        "metric_id",
        "parent_cluster_id",
        "scientific_unit_id",
        "seed_id",
        "strongest_baseline_value_hex",
    }
)
STRATIFIED_EFFECT_ROW_KEYS = UPSTREAM_EFFECT_ROW_KEYS | {
    "aggregation_stratum_sha256",
    "allocation_identity_sha256",
}
SUCCESSOR_REPORT_KEYS = UPSTREAM_V04_PASSTHROUGH_REPORT_KEYS | {
    "aggregation_disposition",
    "aggregation_fence_contract_sha256",
    "aggregation_stratum_count",
    "allocation_identity_binding_count",
    "allocation_identity_binding_sha256",
    "allocation_identity_binding_source",
    "allocation_identity_bindings",
    "allocation_identity_external_attestation_established",
    "cross_environment_effect_rows_emitted",
    "cross_environment_pooling_authorized",
    "diagnostic_aggregation_fence_replay_pass",
    "diagnostic_scientific_input_byte_replay_pass",
    "legacy_v04_report_accepted_for_aggregation",
    "naive_pooling_allowed",
    "pooled_scientific_inference_supported",
    "reason_codes",
    "replay_source_closure",
    "replay_source_closure_sha256",
    "runtime_import_source_closure_external_attestation_established",
    "schema_version",
    "selector_fresh_raw_evidence_replay_required",
    "stratified_paired_method_effect_count",
    "stratified_paired_method_effects",
    "stratified_paired_method_effects_sha256",
    "submitted_self_recorded_allocation_receipts_only",
    "upstream_method_by_environment_interactions_sha256",
    "upstream_paired_method_effects_sha256",
    "upstream_v04_report_schema_version",
    "upstream_v04_report_sha256",
    "upstream_v04_verifier_source_sha256",
}

V03RawBundle = v04.V03RawBundle
MethodPairEvidence = v04.MethodPairEvidence
evidence_set_sha256 = v04.evidence_set_sha256


def _validate_contract(raw: bytes) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise ComputeAuditError("v0.4.1 aggregation-fence contract must be exact raw bytes")
    if sha256_bytes(raw) != EXPECTED_AGGREGATION_FENCE_CONTRACT_SHA256:
        raise ComputeAuditError("aggregation-fence contract differs from the pinned v0.4.1 bytes")
    contract = load_json_bytes(
        raw, name="v0.4.1 aggregation-fence contract", require_canonical=False
    )
    require_exact_keys(
        contract,
        {
            "admission_policy",
            "aggregation_policy",
            "contract_id",
            "formal_blockers",
            "schema_version",
            "status",
            "upstream_v04",
        },
        name="v0.4.1 aggregation-fence contract",
    )
    if contract["schema_version"] != CONTRACT_SCHEMA_VERSION:
        raise ComputeAuditError("aggregation-fence contract schema differs")
    if contract["contract_id"] != (
        "urban-traffic-result-sensitivity-method-pair-aggregation-fence-v0.4.1"
    ):
        raise ComputeAuditError("aggregation-fence contract identity differs")
    if contract["status"] != "LOCAL_SYNTHETIC_TESTED_NONAUTHORIZING":
        raise ComputeAuditError("aggregation-fence contract status differs")
    if contract["admission_policy"] != {
        "allocation_identity_external_attestation_can_pass": False,
        "diagnostic_aggregation_fence_replay_can_pass": True,
        "formal_engineering_qc_can_pass": False,
        "formal_result_sensitivity_admission_can_pass": False,
        "runtime_import_source_closure_external_attestation_can_pass": False,
        "scientific_effect_equivalence_can_pass": False,
        "scientific_inference_can_pass": False,
    }:
        raise ComputeAuditError("aggregation-fence admission policy differs")
    if contract["aggregation_policy"] != {
        "aggregation_disposition": AGGREGATION_DISPOSITION,
        "allocation_identity_binding_source": ALLOCATION_IDENTITY_BINDING_SOURCE,
        "allocation_identity_external_attestation_required_for_formal_use": True,
        "common_environment_fields": list(COMMON_ENVIRONMENT_FIELDS),
        "cross_environment_effect_rows_emitted": False,
        "naive_pooling_allowed": False,
        "paired_method_rows_must_embed_allocation_identity": True,
        "selector_requires_fresh_raw_evidence_replay": True,
        "standalone_caller_allocation_projection_allowed": False,
        "submitted_self_recorded_receipts_establish_external_attestation": False,
    }:
        raise ComputeAuditError("aggregation-fence aggregation policy differs")
    if contract["formal_blockers"] != list(FORMAL_BLOCKERS):
        raise ComputeAuditError("aggregation-fence formal blockers differ")
    if contract["upstream_v04"] != {
        "contract_raw_sha256": v04.EXPECTED_CONTRACT_SHA256,
        "contract_relative_path": v04.DEFAULT_CONTRACT.as_posix(),
        "report_schema_version": v04.REPORT_SCHEMA_VERSION,
        "replay_source_closure": list(REPLAY_SOURCE_CLOSURE),
        "verifier_relative_path": UPSTREAM_V04_VERIFIER_RELATIVE_PATH.as_posix(),
        "verifier_source_sha256": EXPECTED_UPSTREAM_V04_VERIFIER_SHA256,
    }:
        raise ComputeAuditError("aggregation-fence upstream v0.4 binding differs")
    return contract


def _validate_replay_source_closure() -> None:
    source_path_text = getattr(v04, "__file__", None)
    if type(source_path_text) is not str:
        raise ComputeAuditError("upstream v0.4 verifier has no exact source path")
    source_path = Path(source_path_text)
    try:
        raw = source_path.read_bytes()
    except OSError as exc:
        raise ComputeAuditError("cannot read the pinned upstream v0.4 verifier source") from exc
    if sha256_bytes(raw) != EXPECTED_UPSTREAM_V04_VERIFIER_SHA256:
        raise ComputeAuditError("upstream v0.4 verifier source differs from pinned bytes")
    root = Path(__file__).resolve().parents[2]
    for row in REPLAY_SOURCE_CLOSURE:
        path = root / row["relative_path"]
        try:
            dependency_raw = path.read_bytes()
        except OSError as exc:
            raise ComputeAuditError(
                f"cannot read pinned replay dependency: {row['relative_path']}"
            ) from exc
        if sha256_bytes(dependency_raw) != row["sha256"]:
            raise ComputeAuditError(f"replay source closure differs: {row['relative_path']}")


def _validate_upstream_v04_report(report: object) -> Mapping[str, Any]:
    if not isinstance(report, Mapping):
        raise ComputeAuditError("upstream v0.4 report is not an object")
    require_exact_keys(
        report,
        set(UPSTREAM_V04_REPORT_KEYS),
        name="upstream v0.4 report",
    )
    if report["schema_version"] != v04.REPORT_SCHEMA_VERSION:
        raise ComputeAuditError("upstream v0.4 report schema differs")
    if report["diagnostic_mode_authorized_scientific_input_byte_replay_pass"] is not True:
        raise ComputeAuditError("upstream v0.4 diagnostic byte replay field differs")
    for field in NONAUTHORIZING_FALSE_FIELDS:
        if report[field] is not False:
            raise ComputeAuditError(f"upstream v0.4 authority field is not false: {field}")
    reason_codes = report["reason_codes"]
    if type(reason_codes) is not list or reason_codes != sorted(set(reason_codes)):
        raise ComputeAuditError("upstream v0.4 reason codes are not sorted and unique")
    return report


def _execution_row(
    replayed: Mapping[str, Any], *, execution_id: object, role: str
) -> Mapping[str, Any]:
    if type(execution_id) is not str or execution_id not in replayed:
        raise ComputeAuditError(f"{role} v0.3 replay lacks a referenced execution")
    row = replayed[execution_id]
    if not isinstance(row, Mapping):
        raise ComputeAuditError(f"{role} v0.3 replay execution row is not an object")
    return row


def _derive_common_environment_bindings(
    *,
    upstream_report: Mapping[str, Any],
    candidate_report: Mapping[str, Any],
    baseline_report: Mapping[str, Any],
) -> list[dict[str, Any]]:
    blocks = upstream_report.get("four_run_blocks")
    candidate_replayed = candidate_report.get("replayed_executions")
    baseline_replayed = baseline_report.get("replayed_executions")
    if type(blocks) is not list or not blocks:
        raise ComputeAuditError("upstream v0.4 report has no four-run blocks")
    if not isinstance(candidate_replayed, Mapping) or not isinstance(baseline_replayed, Mapping):
        raise ComputeAuditError("fresh v0.3 replay lacks execution rows")

    bindings: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for block in sorted(blocks, key=lambda row: (row["family_id"], row["cell_id"])):
        if not isinstance(block, Mapping):
            raise ComputeAuditError("upstream v0.4 four-run block is not an object")
        execution_ids = block.get("execution_ids")
        if not isinstance(execution_ids, Mapping) or set(execution_ids) != set(
            v04.ENVIRONMENT_MEMBERS
        ):
            raise ComputeAuditError("upstream v0.4 four-run block has invalid execution ids")
        for environment_member in v04.ENVIRONMENT_MEMBERS:
            pair = execution_ids[environment_member]
            if not isinstance(pair, Mapping) or set(pair) != {
                "candidate_execution_id",
                "strongest_baseline_execution_id",
            }:
                raise ComputeAuditError("upstream v0.4 execution pair is invalid")
            candidate_id = pair["candidate_execution_id"]
            baseline_id = pair["strongest_baseline_execution_id"]
            candidate_row = _execution_row(
                candidate_replayed,
                execution_id=candidate_id,
                role="candidate",
            )
            baseline_row = _execution_row(
                baseline_replayed,
                execution_id=baseline_id,
                role="strongest baseline",
            )
            for field in COMMON_ENVIRONMENT_FIELDS:
                if field not in candidate_row or field not in baseline_row:
                    raise ComputeAuditError(
                        f"fresh v0.3 replay lacks common environment field: {field}"
                    )
                if candidate_row[field] != baseline_row[field]:
                    raise ComputeAuditError(
                        f"candidate/baseline common environment drifted: {field}"
                    )
            common_environment_identity = {
                field: candidate_row[field] for field in COMMON_ENVIRONMENT_FIELDS
            }
            execution_pair = (candidate_id, baseline_id)
            if execution_pair in seen_pairs:
                raise ComputeAuditError("one candidate/baseline execution pair was reused")
            seen_pairs.add(execution_pair)
            bindings.append(
                {
                    "aggregation_stratum_sha256": sha256_value(common_environment_identity),
                    "allocation_identity_sha256": candidate_row["allocation_identity_sha256"],
                    "candidate_execution_id": candidate_id,
                    "cell_id": block["cell_id"],
                    "environment_member": environment_member,
                    "family_id": block["family_id"],
                    "strongest_baseline_execution_id": baseline_id,
                }
            )
    if len(bindings) != 2 * upstream_report.get("four_run_block_count", -1):
        raise ComputeAuditError("allocation binding count differs from the four-run matrix")
    return bindings


def _derive_stratified_effect_rows(
    *, upstream_report: Mapping[str, Any], bindings: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    effects = upstream_report["paired_method_effects"]
    if type(effects) is not list or not effects:
        raise ComputeAuditError("upstream v0.4 report has no paired method effects")
    binding_by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
    for binding in bindings:
        key = (
            binding["family_id"],
            binding["cell_id"],
            binding["environment_member"],
        )
        if key in binding_by_key:
            raise ComputeAuditError("allocation bindings repeat an effect-row key")
        binding_by_key[key] = binding

    rows: list[dict[str, Any]] = []
    seen_effect_keys: set[tuple[str, str, str, str]] = set()
    covered_binding_keys: set[tuple[str, str, str]] = set()
    for effect in effects:
        if not isinstance(effect, Mapping):
            raise ComputeAuditError("upstream paired method effect is not an object")
        require_exact_keys(effect, set(UPSTREAM_EFFECT_ROW_KEYS), name="upstream effect row")
        binding_key = (
            effect["family_id"],
            effect["cell_id"],
            effect["environment_member"],
        )
        effect_key = (*binding_key, effect["metric_id"])
        if effect_key in seen_effect_keys:
            raise ComputeAuditError("upstream paired method effects repeat a metric-row key")
        seen_effect_keys.add(effect_key)
        covered_binding_keys.add(binding_key)
        binding = binding_by_key.get(binding_key)
        if binding is None:
            raise ComputeAuditError("upstream effect row lacks an allocation binding")
        rows.append(
            {
                **dict(effect),
                "aggregation_stratum_sha256": binding["aggregation_stratum_sha256"],
                "allocation_identity_sha256": binding["allocation_identity_sha256"],
            }
        )
    if covered_binding_keys != set(binding_by_key):
        raise ComputeAuditError("every allocation binding must have at least one effect row")
    return sorted(
        rows,
        key=lambda row: (
            row["family_id"],
            row["cell_id"],
            row["environment_member"],
            row["metric_id"],
        ),
    )


def _validate_effect_row_semantics(row: Mapping[str, Any]) -> None:
    require_exact_keys(row, set(STRATIFIED_EFFECT_ROW_KEYS), name="stratified effect row")
    for field in (
        "cell_id",
        "family_id",
        "metric_id",
        "parent_cluster_id",
        "scientific_unit_id",
        "seed_id",
    ):
        require_identifier(row[field], name=f"effect-row {field}")
    if row["environment_member"] not in v04.ENVIRONMENT_MEMBERS:
        raise ComputeAuditError("effect-row environment member is invalid")
    if row["direction"] not in {"HIGHER_IS_BETTER", "LOWER_IS_BETTER"}:
        raise ComputeAuditError("effect-row metric direction is invalid")
    candidate = require_hex_float(row["candidate_value_hex"], name="candidate effect value")
    baseline = require_hex_float(
        row["strongest_baseline_value_hex"], name="strongest-baseline effect value"
    )
    directional = require_hex_float(
        row["direction_normalized_candidate_effect_hex"],
        name="direction-normalized candidate effect",
    )
    expected = (
        candidate - baseline if row["direction"] == "HIGHER_IS_BETTER" else baseline - candidate
    )
    if not math.isfinite(expected) or directional != expected:
        raise ComputeAuditError("direction-normalized candidate effect arithmetic differs")
    require_sha256(row["aggregation_stratum_sha256"], name="effect-row stratum digest")
    require_sha256(row["allocation_identity_sha256"], name="effect-row allocation digest")


def _validate_single_stratum_effect_rows(
    rows: tuple[Mapping[str, Any], ...],
) -> tuple[dict[str, Any], ...]:
    """Validate rows for one diagnostic stratum; cross-stratum pooling fails closed."""

    if type(rows) is not tuple or not rows:
        raise ComputeAuditError("stratified effect rows must be a non-empty immutable tuple")
    checked: list[dict[str, Any]] = []
    strata: set[str] = set()
    allocations: set[str] = set()
    effect_keys: set[tuple[str, str, str, str]] = set()
    for row in rows:
        if not isinstance(row, Mapping):
            raise ComputeAuditError("stratified effect row is not an object")
        _validate_effect_row_semantics(row)
        effect_key = (
            row["family_id"],
            row["cell_id"],
            row["environment_member"],
            row["metric_id"],
        )
        if effect_key in effect_keys:
            raise ComputeAuditError("stratified effect rows repeat a metric-row key")
        effect_keys.add(effect_key)
        strata.add(
            require_sha256(
                row["aggregation_stratum_sha256"],
                name="aggregation stratum digest",
            )
        )
        allocations.add(
            require_sha256(
                row["allocation_identity_sha256"],
                name="allocation identity digest",
            )
        )
        checked.append(dict(row))
    if len(strata) != 1 or len(allocations) != 1:
        raise ComputeAuditError("cross-stratum or cross-allocation pooling is forbidden")
    return tuple(checked)


def _validate_successor_report(report: object) -> Mapping[str, Any]:
    if not isinstance(report, Mapping):
        raise ComputeAuditError("v0.4.1 report is not an object")
    require_exact_keys(report, set(SUCCESSOR_REPORT_KEYS), name="v0.4.1 report")
    if report["schema_version"] != REPORT_SCHEMA_VERSION:
        raise ComputeAuditError("v0.4.1 report schema differs")
    if report["aggregation_disposition"] != AGGREGATION_DISPOSITION:
        raise ComputeAuditError("v0.4.1 aggregation disposition differs")
    if report["aggregation_fence_contract_sha256"] != (EXPECTED_AGGREGATION_FENCE_CONTRACT_SHA256):
        raise ComputeAuditError("v0.4.1 aggregation-fence contract binding differs")
    if report["allocation_identity_binding_source"] != ALLOCATION_IDENTITY_BINDING_SOURCE:
        raise ComputeAuditError("v0.4.1 allocation binding source differs")
    if report["upstream_v04_report_schema_version"] != v04.REPORT_SCHEMA_VERSION:
        raise ComputeAuditError("v0.4.1 upstream report schema binding differs")
    if report["upstream_v04_verifier_source_sha256"] != (EXPECTED_UPSTREAM_V04_VERIFIER_SHA256):
        raise ComputeAuditError("v0.4.1 upstream verifier source binding differs")
    for field in (
        "upstream_v04_report_sha256",
        "upstream_method_by_environment_interactions_sha256",
        "upstream_paired_method_effects_sha256",
    ):
        require_sha256(report[field], name=f"v0.4.1 {field}")
    required_false = {
        *NONAUTHORIZING_FALSE_FIELDS,
        "allocation_identity_external_attestation_established",
        "cross_environment_effect_rows_emitted",
        "cross_environment_pooling_authorized",
        "legacy_v04_report_accepted_for_aggregation",
        "naive_pooling_allowed",
        "pooled_scientific_inference_supported",
        "runtime_import_source_closure_external_attestation_established",
    }
    for field in required_false:
        if report[field] is not False:
            raise ComputeAuditError(f"v0.4.1 non-authority field is not false: {field}")
    if report["diagnostic_aggregation_fence_replay_pass"] is not True:
        raise ComputeAuditError("v0.4.1 diagnostic replay did not pass")
    if report["diagnostic_scientific_input_byte_replay_pass"] is not True:
        raise ComputeAuditError("v0.4.1 diagnostic input-byte replay did not pass")
    if report["submitted_self_recorded_allocation_receipts_only"] is not True:
        raise ComputeAuditError("v0.4.1 allocation receipt scope differs")
    if report["selector_fresh_raw_evidence_replay_required"] is not True:
        raise ComputeAuditError("v0.4.1 selector replay requirement differs")
    if report["replay_source_closure"] != list(REPLAY_SOURCE_CLOSURE):
        raise ComputeAuditError("v0.4.1 replay source closure differs")
    if report["replay_source_closure_sha256"] != sha256_value(REPLAY_SOURCE_CLOSURE):
        raise ComputeAuditError("v0.4.1 replay source-closure digest differs")

    bindings = report["allocation_identity_bindings"]
    if type(bindings) is not list or not bindings:
        raise ComputeAuditError("v0.4.1 allocation bindings are absent")
    binding_keys = {
        "aggregation_stratum_sha256",
        "allocation_identity_sha256",
        "candidate_execution_id",
        "cell_id",
        "environment_member",
        "family_id",
        "strongest_baseline_execution_id",
    }
    for binding in bindings:
        require_exact_keys(binding, binding_keys, name="v0.4.1 allocation binding")
        require_sha256(
            binding["aggregation_stratum_sha256"], name="allocation binding stratum digest"
        )
        require_sha256(
            binding["allocation_identity_sha256"], name="allocation binding identity digest"
        )
    binding_effect_keys = [
        (row["family_id"], row["cell_id"], row["environment_member"]) for row in bindings
    ]
    if len(set(binding_effect_keys)) != len(binding_effect_keys):
        raise ComputeAuditError("v0.4.1 allocation bindings repeat an effect-row key")
    if report["allocation_identity_binding_count"] != len(bindings):
        raise ComputeAuditError("v0.4.1 allocation binding count differs")
    if report["allocation_identity_binding_sha256"] != sha256_value(bindings):
        raise ComputeAuditError("v0.4.1 allocation binding digest differs")

    rows = report["stratified_paired_method_effects"]
    if type(rows) is not list or not rows:
        raise ComputeAuditError("v0.4.1 stratified effect rows are absent")
    binding_by_key = {key: row for key, row in zip(binding_effect_keys, bindings, strict=True)}
    effect_keys: list[tuple[str, str, str, str]] = []
    covered_binding_keys: set[tuple[str, str, str]] = set()
    for row in rows:
        _validate_effect_row_semantics(row)
        binding_key = (row["family_id"], row["cell_id"], row["environment_member"])
        effect_keys.append((*binding_key, row["metric_id"]))
        covered_binding_keys.add(binding_key)
        binding = binding_by_key.get(binding_key)
        if binding is None:
            raise ComputeAuditError("stratified effect row lacks an allocation binding")
        if row["aggregation_stratum_sha256"] != binding["aggregation_stratum_sha256"]:
            raise ComputeAuditError("effect-row aggregation stratum differs from its binding")
        if row["allocation_identity_sha256"] != binding["allocation_identity_sha256"]:
            raise ComputeAuditError("effect-row allocation identity differs from its binding")
    if len(set(effect_keys)) != len(effect_keys):
        raise ComputeAuditError("v0.4.1 stratified effect rows repeat a binding key")
    if covered_binding_keys != set(binding_effect_keys):
        raise ComputeAuditError("every v0.4.1 allocation binding must have an effect row")
    if report["stratified_paired_method_effect_count"] != len(rows):
        raise ComputeAuditError("v0.4.1 stratified effect-row count differs")
    if report["stratified_paired_method_effects_sha256"] != sha256_value(rows):
        raise ComputeAuditError("v0.4.1 stratified effect-row digest differs")
    if report["aggregation_stratum_count"] != len(
        {row["aggregation_stratum_sha256"] for row in rows}
    ):
        raise ComputeAuditError("v0.4.1 aggregation-stratum count differs")
    reason_codes = report["reason_codes"]
    if type(reason_codes) is not list or reason_codes != sorted(set(reason_codes)):
        raise ComputeAuditError("v0.4.1 reason codes are not sorted and unique")
    if not set(FORMAL_BLOCKERS).issubset(reason_codes):
        raise ComputeAuditError("v0.4.1 report omits formal blockers")
    return report


def select_single_stratum_effect_rows(
    report: Mapping[str, Any],
    *,
    aggregation_stratum_sha256: str,
    method_pair_plan_raw: bytes,
    evidence: MethodPairEvidence,
    method_pair_contract_raw: bytes | None = None,
    aggregation_fence_contract_raw: bytes | None = None,
) -> tuple[dict[str, Any], ...]:
    """Replay raw evidence before selecting one allocation-bound diagnostic stratum."""

    supplied = _validate_successor_report(report)
    regenerated = verify_method_pair(
        method_pair_plan_raw=method_pair_plan_raw,
        evidence=evidence,
        method_pair_contract_raw=method_pair_contract_raw,
        aggregation_fence_contract_raw=aggregation_fence_contract_raw,
    )
    if canonical_json_bytes(supplied) != canonical_json_bytes(regenerated):
        raise ComputeAuditError("supplied v0.4.1 report differs from fresh raw-evidence replay")
    expected = require_sha256(
        aggregation_stratum_sha256, name="requested aggregation stratum digest"
    )
    selected = tuple(
        row
        for row in regenerated["stratified_paired_method_effects"]
        if row["aggregation_stratum_sha256"] == expected
    )
    if not selected:
        raise ComputeAuditError("requested aggregation stratum is absent")
    return _validate_single_stratum_effect_rows(selected)


def verify_method_pair(
    *,
    method_pair_plan_raw: bytes,
    evidence: MethodPairEvidence,
    method_pair_contract_raw: bytes | None = None,
    aggregation_fence_contract_raw: bytes | None = None,
) -> dict[str, Any]:
    """Replay raw evidence and enforce the fixed v0.4.1 aggregation disposition."""

    if aggregation_fence_contract_raw is None:
        try:
            aggregation_fence_contract_raw = DEFAULT_AGGREGATION_FENCE_CONTRACT.read_bytes()
        except OSError as exc:
            raise ComputeAuditError(
                "cannot read the authoritative v0.4.1 aggregation-fence contract"
            ) from exc
    contract = _validate_contract(aggregation_fence_contract_raw)
    _validate_replay_source_closure()
    upstream_report = v04.verify_method_pair(
        method_pair_plan_raw=method_pair_plan_raw,
        evidence=evidence,
        method_pair_contract_raw=method_pair_contract_raw,
    )
    upstream_report = _validate_upstream_v04_report(upstream_report)
    candidate_report = v04._replay_v03(evidence.candidate, name="candidate v0.4.1 replay")
    baseline_report = v04._replay_v03(
        evidence.strongest_baseline, name="strongest baseline v0.4.1 replay"
    )
    if sha256_value(candidate_report) != upstream_report.get("candidate_v03_report_sha256"):
        raise ComputeAuditError("fresh candidate v0.3 replay differs from upstream v0.4")
    if sha256_value(baseline_report) != upstream_report.get("strongest_baseline_v03_report_sha256"):
        raise ComputeAuditError("fresh baseline v0.3 replay differs from upstream v0.4")
    bindings = _derive_common_environment_bindings(
        upstream_report=upstream_report,
        candidate_report=candidate_report,
        baseline_report=baseline_report,
    )
    stratified_effect_rows = _derive_stratified_effect_rows(
        upstream_report=upstream_report,
        bindings=bindings,
    )
    reason_codes = set(upstream_report["reason_codes"])
    reason_codes.update(contract["formal_blockers"])
    report = {key: upstream_report[key] for key in sorted(UPSTREAM_V04_PASSTHROUGH_REPORT_KEYS)}
    report.update(
        {
            "aggregation_disposition": AGGREGATION_DISPOSITION,
            "aggregation_fence_contract_sha256": (EXPECTED_AGGREGATION_FENCE_CONTRACT_SHA256),
            "aggregation_stratum_count": len(
                {row["aggregation_stratum_sha256"] for row in stratified_effect_rows}
            ),
            "allocation_identity_binding_count": len(bindings),
            "allocation_identity_binding_sha256": sha256_value(bindings),
            "allocation_identity_binding_source": ALLOCATION_IDENTITY_BINDING_SOURCE,
            "allocation_identity_bindings": bindings,
            "allocation_identity_external_attestation_established": False,
            "cross_environment_effect_rows_emitted": False,
            "cross_environment_pooling_authorized": False,
            "diagnostic_aggregation_fence_replay_pass": True,
            "diagnostic_scientific_input_byte_replay_pass": True,
            "formal_engineering_qc_pass": False,
            "formal_result_sensitivity_admission": False,
            "legacy_v04_report_accepted_for_aggregation": False,
            "naive_pooling_allowed": False,
            "pooled_scientific_inference_supported": False,
            "reason_codes": sorted(reason_codes),
            "replay_source_closure": list(REPLAY_SOURCE_CLOSURE),
            "replay_source_closure_sha256": sha256_value(REPLAY_SOURCE_CLOSURE),
            "runtime_import_source_closure_external_attestation_established": False,
            "schema_version": REPORT_SCHEMA_VERSION,
            "scientific_effect_equivalence_evaluated": False,
            "scientific_independence_established": False,
            "scientific_inference_supported": False,
            "selector_fresh_raw_evidence_replay_required": True,
            "stratified_paired_method_effect_count": len(stratified_effect_rows),
            "stratified_paired_method_effects": stratified_effect_rows,
            "stratified_paired_method_effects_sha256": sha256_value(stratified_effect_rows),
            "submitted_self_recorded_allocation_receipts_only": True,
            "upstream_method_by_environment_interactions_sha256": sha256_value(
                upstream_report["method_by_environment_interactions"]
            ),
            "upstream_paired_method_effects_sha256": sha256_value(
                upstream_report["paired_method_effects"]
            ),
            "upstream_v04_report_schema_version": v04.REPORT_SCHEMA_VERSION,
            "upstream_v04_report_sha256": sha256_value(upstream_report),
            "upstream_v04_verifier_source_sha256": (EXPECTED_UPSTREAM_V04_VERIFIER_SHA256),
        }
    )
    _validate_successor_report(report)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Replay a raw candidate/strongest-baseline method pair through the "
            "non-authorizing v0.4.1 allocation-bound aggregation fence"
        )
    )
    parser.add_argument("--method-pair-plan", type=Path, required=True)
    parser.add_argument("--method-pair-contract", type=Path, default=v04.DEFAULT_CONTRACT)
    parser.add_argument(
        "--aggregation-fence-contract",
        type=Path,
        default=DEFAULT_AGGREGATION_FENCE_CONTRACT,
    )
    parser.add_argument("--candidate-analysis-plan", type=Path, required=True)
    parser.add_argument("--candidate-evidence-catalog", type=Path, required=True)
    parser.add_argument("--candidate-execution-order-receipt", type=Path, required=True)
    parser.add_argument("--candidate-environment-contract", type=Path, required=True)
    parser.add_argument(
        "--candidate-sensitivity-contract", type=Path, default=v04.v03.DEFAULT_CONTRACT
    )
    parser.add_argument("--baseline-analysis-plan", type=Path, required=True)
    parser.add_argument("--baseline-evidence-catalog", type=Path, required=True)
    parser.add_argument("--baseline-execution-order-receipt", type=Path, required=True)
    parser.add_argument("--baseline-environment-contract", type=Path, required=True)
    parser.add_argument(
        "--baseline-sensitivity-contract", type=Path, default=v04.v03.DEFAULT_CONTRACT
    )
    parser.add_argument("--baseline-comparator-registry", type=Path, required=True)
    parser.add_argument(
        "--baseline-comparator-dependency-lock",
        action="append",
        required=True,
        metavar="METHOD_ID=PATH",
    )
    parser.add_argument(
        "--baseline-comparator-implementation-artifact",
        action="append",
        required=True,
        metavar="METHOD_ID=PATH",
    )
    parser.add_argument(
        "--baseline-calibration-output",
        action="append",
        required=True,
        metavar="SCORE_RECORD_ID=PATH",
    )
    parser.add_argument(
        "--baseline-metric-derivation-report",
        action="append",
        required=True,
        metavar="SCORE_RECORD_ID=PATH",
    )
    parser.add_argument("--baseline-selection-protocol", type=Path, required=True)
    parser.add_argument("--baseline-selection-report", type=Path, required=True)
    parser.add_argument(
        "--sumo-native-adapter-contract",
        type=Path,
        default=v04.SUMO_NATIVE_ADAPTER_CONTRACT,
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        candidate = v04._read_bundle(
            plan=args.candidate_analysis_plan,
            catalog=args.candidate_evidence_catalog,
            order=args.candidate_execution_order_receipt,
            environment_contract=args.candidate_environment_contract,
            sensitivity_contract=args.candidate_sensitivity_contract,
        )
        baseline = v04._read_bundle(
            plan=args.baseline_analysis_plan,
            catalog=args.baseline_evidence_catalog,
            order=args.baseline_execution_order_receipt,
            environment_contract=args.baseline_environment_contract,
            sensitivity_contract=args.baseline_sensitivity_contract,
        )
        evidence = MethodPairEvidence(
            candidate=candidate,
            strongest_baseline=baseline,
            baseline_calibration_output_raw_by_score_record_id=(
                v04._read_named_raw_artifacts(
                    args.baseline_calibration_output,
                    name="baseline calibration output",
                )
            ),
            baseline_comparator_registry_raw=args.baseline_comparator_registry.read_bytes(),
            baseline_comparator_dependency_lock_raw_by_method=(
                v04._read_named_raw_artifacts(
                    args.baseline_comparator_dependency_lock,
                    name="baseline comparator dependency lock",
                )
            ),
            baseline_comparator_implementation_artifact_raw_by_method=(
                v04._read_named_raw_artifacts(
                    args.baseline_comparator_implementation_artifact,
                    name="baseline comparator implementation artifact",
                )
            ),
            baseline_metric_derivation_report_raw_by_score_record_id=(
                v04._read_named_raw_artifacts(
                    args.baseline_metric_derivation_report,
                    name="baseline metric derivation report",
                )
            ),
            baseline_selection_protocol_raw=args.baseline_selection_protocol.read_bytes(),
            baseline_selection_report_raw=args.baseline_selection_report.read_bytes(),
            sumo_native_adapter_contract_raw=args.sumo_native_adapter_contract.read_bytes(),
        )
        report = verify_method_pair(
            method_pair_plan_raw=args.method_pair_plan.read_bytes(),
            evidence=evidence,
            method_pair_contract_raw=args.method_pair_contract.read_bytes(),
            aggregation_fence_contract_raw=args.aggregation_fence_contract.read_bytes(),
        )
        write_exclusive(args.output, canonical_json_bytes(report))
    except (ComputeAuditError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0 if report["formal_result_sensitivity_admission"] else 3


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
