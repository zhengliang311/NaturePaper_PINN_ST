"""Pure, non-authorizing T2 v0.6.1 eight-slot companion generator.

The companion expands each exact T2 v0.5 EVENT or NO_EVENT planned run into
two traffic-control method roles by two preregistered compute-environment
roles.  It imports neither SUMO nor TraCI, starts no process, and cannot grant
execution or scientific authority.  Production method selection, machine
admission, external roster freeze, and signed pre-execution authority remain
separate evidence boundaries.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

from .campaign_manifest_v05 import (
    CampaignManifestV05Error,
    canonical_json_bytes,
    verify_campaign_manifest_structure_v05,
)

SCHEMA_VERSION = "T2-EIGHT-SLOT-COMPANION-v0.6.1"
BINDING_PLAN_SCHEMA_VERSION = "T2-EIGHT-SLOT-BINDING-PLAN-v0.6.1"
SOFTWARE_STATUS = "IMPLEMENTED_LOCAL_PURE_GENERATOR_EXTERNAL_BINDINGS_REQUIRED"
BLOCK_RANDOMIZATION_ALGORITHM = "SHA256_RANKED_CELL_BLOCKS_AND_SLOTS-v0.6"

ARM_ROLES = ("EVENT", "NO_EVENT")
METHOD_ROLES = ("CANDIDATE", "STRONGEST_BASELINE")
ENVIRONMENT_ROLES = ("REFERENCE", "TARGET")
FACTOR_AXES = (
    "physical_hardware",
    "firmware_driver",
    "os_kernel",
    "interpreter_runtime",
    "sumo_traci_runtime",
    "scientific_libraries",
    "numerical_policy",
)
FACTOR_IDENTITY_DOMAIN = "T2-COMPUTE-FACTOR-AXIS-IDENTITY-v0.6.1"
RUNTIME_EQUIVALENCE_DOMAIN = "T2-COMPUTE-RUNTIME-EQUIVALENCE-v0.6.1"
ENVIRONMENT_CONTRAST_TYPES = (
    "CROSS_HOST_COMMON_RUNTIME",
    "CROSS_HOST_HARDWARE_STACK_BUNDLE",
    "MULTI_AXIS_ROBUSTNESS",
    "SAME_HOST_REPEAT",
    "SAME_HOST_SUMO_VERSION",
)

ROOT = Path(__file__).resolve().parents[3]
EXTERNAL_AUTHORITY_CONTRACT_RELATIVE_PATH = (
    "configs/environments/sumo_external_execution_authority_contract_v0.2.json"
)
DEFAULT_EXTERNAL_AUTHORITY_CONTRACT = ROOT / EXTERNAL_AUTHORITY_CONTRACT_RELATIVE_PATH
SOURCE_PATHS = (
    "src/cascade_pinn/__init__.py",
    "src/cascade_pinn/sumo/__init__.py",
    "src/cascade_pinn/sumo/campaign_manifest_v05.py",
    "src/cascade_pinn/sumo/eight_slot_companion_v06.py",
    "scripts/sumo/generate_eight_slot_companion_v06.py",
)

MAX_T2_MANIFEST_BYTES = 4_000_000
MAX_BINDING_PLAN_BYTES = 2_000_000
MAX_COMPANION_BYTES = 32_000_000
MAX_SCIENTIFIC_CELLS = 512
MAX_EXECUTION_SLOTS = 4096

_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}\Z", flags=re.ASCII)
_COMMIT = re.compile(r"[0-9a-f]{40}\Z", flags=re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", flags=re.ASCII)
_SUMO_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+\Z", flags=re.ASCII)


class EightSlotCompanionV06Error(ValueError):
    """Raised when a T2 companion input or regenerated structure drifts."""


def _sha256(raw: bytes) -> str:
    if type(raw) is not bytes:
        raise TypeError("hash input must be exact bytes")
    return hashlib.sha256(raw).hexdigest()


def _payload_sha256(value: object) -> str:
    return _sha256(canonical_json_bytes(value))


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise EightSlotCompanionV06Error(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise EightSlotCompanionV06Error(f"non-finite JSON constant is forbidden: {value}")


def _reject_floats(value: object, *, name: str, depth: int = 0) -> None:
    if depth > 64:
        raise EightSlotCompanionV06Error(f"{name} exceeds the JSON nesting limit")
    if type(value) is float:
        raise EightSlotCompanionV06Error(f"{name} contains a JSON float")
    if type(value) is dict:
        for key, child in value.items():
            _reject_floats(child, name=f"{name}.{key}", depth=depth + 1)
    elif type(value) is list:
        for index, child in enumerate(value):
            _reject_floats(child, name=f"{name}[{index}]", depth=depth + 1)


def _strict_json_object(
    raw: bytes,
    *,
    name: str,
    maximum_bytes: int,
    canonical: bool,
    reject_floats: bool,
) -> dict[str, Any]:
    if type(raw) is not bytes or not raw or len(raw) > maximum_bytes:
        raise EightSlotCompanionV06Error(f"{name} must be nonempty bounded exact bytes")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or not raw.endswith(b"\n"):
        raise EightSlotCompanionV06Error(f"{name} must be BOM-free UTF-8 with terminal LF")
    try:
        text = raw.decode("utf-8", errors="strict")
        value = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except EightSlotCompanionV06Error:
        raise
    except (RecursionError, UnicodeDecodeError, ValueError) as error:
        raise EightSlotCompanionV06Error(f"{name} is not strict JSON") from error
    if type(value) is not dict:
        raise EightSlotCompanionV06Error(f"{name} must be a JSON object")
    if unicodedata.normalize("NFC", text) != text:
        raise EightSlotCompanionV06Error(f"{name} must already be Unicode NFC")
    if reject_floats:
        _reject_floats(value, name=name)
    if canonical and canonical_json_bytes(value) != raw:
        raise EightSlotCompanionV06Error(f"{name} must use canonical JSON bytes")
    return value


def _exact_keys(value: object, expected: tuple[str, ...], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != set(expected):
        raise EightSlotCompanionV06Error(f"{name} has missing or additional fields")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or _IDENTIFIER.fullmatch(value) is None:
        raise EightSlotCompanionV06Error(f"{name} is not a canonical identifier")
    return value


def _sha256_value(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA256.fullmatch(value) is None:
        raise EightSlotCompanionV06Error(f"{name} is not a lowercase SHA-256")
    return value


def _optional_sha256(value: object, *, name: str) -> str | None:
    if value is None:
        return None
    return _sha256_value(value, name=name)


def _positive_int(value: object, *, name: str) -> int:
    if type(value) is not int or value < 1:
        raise EightSlotCompanionV06Error(f"{name} must be a positive integer")
    return value


def _source_commit(value: object) -> str:
    if type(value) is not str or _COMMIT.fullmatch(value) is None:
        raise EightSlotCompanionV06Error(
            "generator_source_commit must be one lowercase 40-character Git commit"
        )
    return value


def _factor_axes(value: object, *, name: str) -> list[str]:
    if type(value) is not list or any(type(item) is not str for item in value):
        raise EightSlotCompanionV06Error(f"{name} must be an array of factor axes")
    expected = [axis for axis in FACTOR_AXES if axis in value]
    if value != expected:
        raise EightSlotCompanionV06Error(f"{name} must be unique in the frozen factor-axis order")
    return list(value)


def _external_contract_binding(raw: bytes) -> dict[str, Any]:
    contract = _strict_json_object(
        raw,
        name="external authority contract",
        maximum_bytes=2_000_000,
        canonical=False,
        reject_floats=True,
    )
    if (
        contract.get("schema_version") != "SUMO-EXTERNAL-EXECUTION-AUTHORITY-CONTRACT-v0.2"
        or contract.get("status") != "DESIGN_IMPLEMENTED_EXTERNAL_ARTIFACTS_ABSENT_NON_AUTHORIZING"
        or any(value is not False for value in contract.get("admission_policy", {}).values())
    ):
        raise EightSlotCompanionV06Error("external authority contract is not fail-closed v0.2")
    crosswalk = contract.get("crosswalk_policy", {}).get("t2_v05")
    matrix = contract.get("matrix_policy")
    if type(crosswalk) is not dict or type(matrix) is not dict:
        raise EightSlotCompanionV06Error("external authority crosswalk or matrix is absent")
    if (
        tuple(matrix.get("arm_roles", ())) != ARM_ROLES
        or tuple(matrix.get("method_roles", ())) != METHOD_ROLES
        or tuple(matrix.get("environment_roles", ())) != ENVIRONMENT_ROLES
        or matrix.get("exact_execution_slots_per_scientific_cell") != 8
        or crosswalk.get("combined_scenario_pair_count") != 132
        or crosswalk.get("combined_t2_arm_run_count") != 264
        or crosswalk.get("combined_external_execution_slot_count") != 1056
    ):
        raise EightSlotCompanionV06Error("external authority eight-slot semantics differ")
    return {"contract": contract, "crosswalk": crosswalk}


def _binding_plan(
    raw: bytes,
    *,
    t2_manifest_raw_sha256: str,
    external_contract_raw_sha256: str,
) -> dict[str, Any]:
    plan = _strict_json_object(
        raw,
        name="eight-slot binding plan",
        maximum_bytes=MAX_BINDING_PLAN_BYTES,
        canonical=True,
        reject_floats=True,
    )
    _exact_keys(
        plan,
        (
            "authorizes_sumo_execution",
            "binding_readiness",
            "blocked_randomization_algorithm",
            "blocked_randomization_key_sha256",
            "contrast_family_id",
            "environment_bindings",
            "environment_contrast_type",
            "external_authority_contract_raw_sha256",
            "method_bindings",
            "plan_id",
            "preregistered_changed_factor_axes",
            "schema_version",
            "t2_v05_manifest_raw_sha256",
        ),
        name="eight-slot binding plan",
    )
    if (
        plan["schema_version"] != BINDING_PLAN_SCHEMA_VERSION
        or plan["authorizes_sumo_execution"] is not False
        or plan["blocked_randomization_algorithm"] != BLOCK_RANDOMIZATION_ALGORITHM
    ):
        raise EightSlotCompanionV06Error("binding plan identity or authority status differs")
    _identifier(plan["plan_id"], name="plan_id")
    _identifier(plan["contrast_family_id"], name="contrast_family_id")
    if plan["environment_contrast_type"] not in ENVIRONMENT_CONTRAST_TYPES:
        raise EightSlotCompanionV06Error("environment contrast type is not closed")
    changed_axes = _factor_axes(
        plan["preregistered_changed_factor_axes"],
        name="preregistered_changed_factor_axes",
    )
    _sha256_value(plan["blocked_randomization_key_sha256"], name="randomization key")
    if plan["t2_v05_manifest_raw_sha256"] != t2_manifest_raw_sha256:
        raise EightSlotCompanionV06Error("binding plan T2 manifest hash differs")
    if plan["external_authority_contract_raw_sha256"] != external_contract_raw_sha256:
        raise EightSlotCompanionV06Error("binding plan authority contract hash differs")

    methods = _method_bindings(plan["method_bindings"])
    environments = _environment_bindings(
        plan["environment_bindings"],
        contrast_type=plan["environment_contrast_type"],
        changed_axes=changed_axes,
    )
    readiness = _binding_readiness(plan["binding_readiness"], methods=methods)
    plan["method_bindings"] = methods
    plan["environment_bindings"] = environments
    plan["binding_readiness"] = readiness
    return plan


def _method_bindings(value: object) -> list[dict[str, Any]]:
    if type(value) is not list or len(value) != 2:
        raise EightSlotCompanionV06Error("method_bindings must contain exactly two rows")
    rows: list[dict[str, Any]] = []
    keys = (
        "budget_specification_raw_sha256",
        "expected_work_count",
        "implementation_artifact_set_raw_sha256",
        "method_configuration_raw_sha256",
        "method_id",
        "method_order",
        "method_role",
        "selection_report_raw_sha256_or_null",
        "work_count_unit",
    )
    for index, item in enumerate(value):
        row = _exact_keys(item, keys, name=f"method_bindings[{index}]")
        if row["method_order"] != index or row["method_role"] != METHOD_ROLES[index]:
            raise EightSlotCompanionV06Error("method binding order or role differs")
        _identifier(row["method_id"], name=f"method_bindings[{index}].method_id")
        _identifier(row["work_count_unit"], name=f"method_bindings[{index}].work_count_unit")
        for field in (
            "budget_specification_raw_sha256",
            "implementation_artifact_set_raw_sha256",
            "method_configuration_raw_sha256",
        ):
            _sha256_value(row[field], name=f"method_bindings[{index}].{field}")
        _optional_sha256(
            row["selection_report_raw_sha256_or_null"],
            name=f"method_bindings[{index}].selection_report_raw_sha256_or_null",
        )
        _positive_int(row["expected_work_count"], name="expected_work_count")
        rows.append(dict(row))
    candidate, baseline = rows
    if candidate["selection_report_raw_sha256_or_null"] is not None:
        raise EightSlotCompanionV06Error("candidate cannot carry baseline-selection evidence")
    if candidate["method_id"] == baseline["method_id"] or (
        candidate["method_configuration_raw_sha256"] == baseline["method_configuration_raw_sha256"]
        and candidate["implementation_artifact_set_raw_sha256"]
        == baseline["implementation_artifact_set_raw_sha256"]
    ):
        raise EightSlotCompanionV06Error("candidate and baseline method bindings collapse")
    fairness = (
        "budget_specification_raw_sha256",
        "expected_work_count",
        "work_count_unit",
    )
    if any(candidate[field] != baseline[field] for field in fairness):
        raise EightSlotCompanionV06Error("candidate and baseline fixed-work budgets differ")
    return rows


def _environment_bindings(
    value: object,
    *,
    contrast_type: str,
    changed_axes: list[str],
) -> list[dict[str, Any]]:
    if type(value) is not list or len(value) != 2:
        raise EightSlotCompanionV06Error(
            "environment_bindings must contain exactly reference and target"
        )
    keys = (
        "canonical_sumo_command_raw_sha256",
        "environment_id",
        "environment_order",
        "environment_role",
        "factor_axis_component_sha256_by_axis",
        "factor_axis_identity_sha256",
        "host_role_id",
        "normalized_environment_raw_sha256",
        "physical_instance_identity_sha256",
        "runtime_equivalence_identity_sha256",
        "sumo_binary_raw_sha256",
        "sumo_semantic_version",
        "v03_environment_contract_raw_sha256",
    )
    rows: list[dict[str, Any]] = []
    for index, item in enumerate(value):
        row = _exact_keys(item, keys, name=f"environment_bindings[{index}]")
        if row["environment_order"] != index or row["environment_role"] != ENVIRONMENT_ROLES[index]:
            raise EightSlotCompanionV06Error("environment binding order or role differs")
        for field in ("environment_id", "host_role_id"):
            _identifier(row[field], name=f"environment_bindings[{index}].{field}")
        for field in (
            "canonical_sumo_command_raw_sha256",
            "normalized_environment_raw_sha256",
            "physical_instance_identity_sha256",
            "runtime_equivalence_identity_sha256",
            "sumo_binary_raw_sha256",
            "v03_environment_contract_raw_sha256",
        ):
            _sha256_value(row[field], name=f"environment_bindings[{index}].{field}")
        components = _exact_keys(
            row["factor_axis_component_sha256_by_axis"],
            FACTOR_AXES,
            name=f"environment_bindings[{index}].factor_axis_component_sha256_by_axis",
        )
        for axis, digest in components.items():
            _sha256_value(
                digest,
                name=f"environment_bindings[{index}].factor_axis_component.{axis}",
            )
        factor_preimage = {
            "domain": FACTOR_IDENTITY_DOMAIN,
            "factor_axis_component_sha256_by_axis": components,
        }
        if row["factor_axis_identity_sha256"] != _payload_sha256(factor_preimage):
            raise EightSlotCompanionV06Error("factor-axis identity does not match components")
        runtime_preimage = {
            "domain": RUNTIME_EQUIVALENCE_DOMAIN,
            "factor_axis_component_sha256_by_axis": components,
        }
        if row["runtime_equivalence_identity_sha256"] != _payload_sha256(runtime_preimage):
            raise EightSlotCompanionV06Error(
                "runtime-equivalence identity does not match factor-axis components"
            )
        if (
            type(row["sumo_semantic_version"]) is not str
            or _SUMO_VERSION.fullmatch(row["sumo_semantic_version"]) is None
        ):
            raise EightSlotCompanionV06Error("SUMO semantic version is not exact")
        rows.append(dict(row))

    reference, target = rows
    observed_changed_axes = [
        axis
        for axis in FACTOR_AXES
        if reference["factor_axis_component_sha256_by_axis"][axis]
        != target["factor_axis_component_sha256_by_axis"][axis]
    ]
    if observed_changed_axes != changed_axes:
        raise EightSlotCompanionV06Error(
            "preregistered changed factor axes differ from exact component comparison"
        )
    same_host = reference["host_role_id"] == target["host_role_id"]
    same_physical_instance = (
        reference["physical_instance_identity_sha256"]
        == target["physical_instance_identity_sha256"]
    )
    same_runtime = (
        reference["runtime_equivalence_identity_sha256"]
        == target["runtime_equivalence_identity_sha256"]
    )
    explicit_common_runtime_fields = (
        "canonical_sumo_command_raw_sha256",
        "sumo_binary_raw_sha256",
        "sumo_semantic_version",
        "v03_environment_contract_raw_sha256",
    )
    explicit_sumo_identity_fields = (
        "canonical_sumo_command_raw_sha256",
        "sumo_binary_raw_sha256",
        "sumo_semantic_version",
    )
    if "sumo_traci_runtime" in changed_axes:
        if any(reference[field] == target[field] for field in explicit_sumo_identity_fields):
            raise EightSlotCompanionV06Error(
                "changed SUMO/TraCI axis lacks an explicit command, binary, or version change"
            )
    elif any(reference[field] != target[field] for field in explicit_sumo_identity_fields):
        raise EightSlotCompanionV06Error(
            "unchanged SUMO/TraCI axis has inconsistent explicit runtime fields"
        )
    if contrast_type in {"SAME_HOST_REPEAT", "SAME_HOST_SUMO_VERSION"} and not (
        same_host and same_physical_instance
    ):
        raise EightSlotCompanionV06Error("same-host contrast maps to different hosts")
    if contrast_type.startswith("CROSS_HOST_") and (same_host or same_physical_instance):
        raise EightSlotCompanionV06Error("cross-host contrast maps to the same host")
    if contrast_type == "SAME_HOST_REPEAT" and (
        changed_axes
        or not same_runtime
        or reference["factor_axis_identity_sha256"] != target["factor_axis_identity_sha256"]
        or any(reference[field] != target[field] for field in explicit_common_runtime_fields)
    ):
        raise EightSlotCompanionV06Error("same-host repeat changes a frozen factor axis")
    if contrast_type == "SAME_HOST_SUMO_VERSION" and (
        changed_axes != ["sumo_traci_runtime"]
        or same_runtime
    ):
        raise EightSlotCompanionV06Error("SUMO-version contrast is not isolated")
    if contrast_type == "CROSS_HOST_COMMON_RUNTIME" and (
        changed_axes
        or not same_runtime
        or any(reference[field] != target[field] for field in explicit_common_runtime_fields)
    ):
        raise EightSlotCompanionV06Error(
            "common-runtime cross-host contrast has inconsistent explicit runtime fields"
        )
    if contrast_type == "CROSS_HOST_HARDWARE_STACK_BUNDLE" and (
        "physical_hardware" not in changed_axes
        or any(axis not in {"physical_hardware", "firmware_driver"} for axis in changed_axes)
        or same_runtime
        or reference["factor_axis_identity_sha256"] == target["factor_axis_identity_sha256"]
    ):
        raise EightSlotCompanionV06Error("hardware-stack contrast lacks hardware change")
    if contrast_type == "MULTI_AXIS_ROBUSTNESS" and len(changed_axes) < 2:
        raise EightSlotCompanionV06Error("multi-axis contrast freezes fewer than two axes")
    return rows


def _binding_readiness(
    value: object,
    *,
    methods: list[dict[str, Any]],
) -> dict[str, Any]:
    readiness = _exact_keys(
        value,
        (
            "baseline_selection_chronology_declared",
            "baseline_selection_report_raw_sha256_or_null",
            "binding_prerequisites_declared_complete",
            "environment_admission_report_raw_sha256_or_null",
            "environment_host_role_mapping_declared_frozen",
            "environment_runtime_admission_declared",
            "method_implementation_and_budget_bindings_declared_frozen",
        ),
        name="binding_readiness",
    )
    bool_fields = (
        "baseline_selection_chronology_declared",
        "binding_prerequisites_declared_complete",
        "environment_host_role_mapping_declared_frozen",
        "environment_runtime_admission_declared",
        "method_implementation_and_budget_bindings_declared_frozen",
    )
    if any(type(readiness[field]) is not bool for field in bool_fields):
        raise EightSlotCompanionV06Error("binding readiness flags must be exact booleans")
    baseline_report = _optional_sha256(
        readiness["baseline_selection_report_raw_sha256_or_null"],
        name="baseline selection report",
    )
    environment_report = _optional_sha256(
        readiness["environment_admission_report_raw_sha256_or_null"],
        name="environment admission report",
    )
    baseline_method_report = methods[1]["selection_report_raw_sha256_or_null"]
    if readiness["baseline_selection_chronology_declared"] != (
        baseline_report is not None and baseline_method_report == baseline_report
    ):
        raise EightSlotCompanionV06Error("baseline-selection readiness and evidence differ")
    if readiness["environment_runtime_admission_declared"] != (environment_report is not None):
        raise EightSlotCompanionV06Error("environment-admission readiness and evidence differ")
    expected_complete = all(
        readiness[field]
        for field in (
            "baseline_selection_chronology_declared",
            "environment_host_role_mapping_declared_frozen",
            "environment_runtime_admission_declared",
            "method_implementation_and_budget_bindings_declared_frozen",
        )
    )
    if readiness["binding_prerequisites_declared_complete"] is not expected_complete:
        raise EightSlotCompanionV06Error(
            "binding_prerequisites_declared_complete is not derived exactly"
        )
    return dict(readiness)


def _source_binding() -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    for order, relative_path in enumerate(SOURCE_PATHS):
        path = (ROOT / relative_path).resolve(strict=True)
        if path.relative_to(ROOT).as_posix() != relative_path:
            raise EightSlotCompanionV06Error("generator source path escaped or changed")
        raw = path.read_bytes()
        records.append(
            {
                "byte_count": len(raw),
                "relative_path": relative_path,
                "sha256": _sha256(raw),
                "source_order": order,
            }
        )
    preimage = {"source_records": records}
    return {**preimage, "source_set_sha256": _payload_sha256(preimage)}


def _scientific_unit(
    *,
    campaign_id: str,
    pair: dict[str, Any],
    t2_manifest_raw_sha256: str,
) -> dict[str, str]:
    pair_raw_sha256 = _payload_sha256(pair)
    preimage = {
        "campaign_id": campaign_id,
        "domain": "T2-EIGHT-SLOT-SCIENTIFIC-UNIT-v0.6",
        "roster_pair_id": pair["roster_pair_id"],
        "t2_manifest_raw_sha256": t2_manifest_raw_sha256,
        "t2_pair_order": pair["pair_order"],
        "t2_pair_record_raw_sha256": pair_raw_sha256,
    }
    identity = _payload_sha256(preimage)
    campaign_slug = "smoke" if "SMOKE" in campaign_id else "frozen"
    return {
        "scientific_unit_id": (
            f"t2v06-{campaign_slug}-u{pair['pair_order'] + 1:03d}-{identity[:16]}"
        ),
        "scientific_unit_raw_identity_sha256": identity,
        "t2_pair_record_raw_sha256": pair_raw_sha256,
    }


def _rank_digest(
    *,
    domain: bytes,
    randomization_key_sha256: str,
    parts: tuple[str, ...],
) -> str:
    framed = bytearray(domain)
    framed.extend(b"\x00")
    framed.extend(bytes.fromhex(randomization_key_sha256))
    for part in parts:
        raw = part.encode("utf-8", errors="strict")
        framed.extend(len(raw).to_bytes(8, "big"))
        framed.extend(raw)
    return _sha256(bytes(framed))


def _campaign_record(
    *,
    campaign: dict[str, Any],
    plan: dict[str, Any],
    t2_manifest_raw_sha256: str,
) -> dict[str, Any]:
    method_hashes = {row["method_role"]: _payload_sha256(row) for row in plan["method_bindings"]}
    environment_hashes = {
        row["environment_role"]: _payload_sha256(row) for row in plan["environment_bindings"]
    }
    randomization_key = plan["blocked_randomization_key_sha256"]
    block_rows: list[tuple[str, str, list[dict[str, Any]]]] = []
    canonical_slot_order = 0

    for pair in campaign["pair_records"]:
        unit = _scientific_unit(
            campaign_id=campaign["campaign_id"],
            pair=pair,
            t2_manifest_raw_sha256=t2_manifest_raw_sha256,
        )
        block_id = f"block-{unit['scientific_unit_raw_identity_sha256'][:24]}"
        slots: list[dict[str, Any]] = []
        if tuple(run["arm_id"] for run in pair["runs"]) != ARM_ROLES:
            raise EightSlotCompanionV06Error("T2 pair arm order differs")
        for run in pair["runs"]:
            arm_order = ARM_ROLES.index(run["arm_id"])
            for method in plan["method_bindings"]:
                for environment in plan["environment_bindings"]:
                    coordinate_preimage = {
                        "arm_role": run["arm_id"],
                        "campaign_id": campaign["campaign_id"],
                        "domain": "T2-EIGHT-SLOT-COMPANION-SLOT-v0.6",
                        "environment_role": environment["environment_role"],
                        "method_role": method["method_role"],
                        "scientific_unit_raw_identity_sha256": unit[
                            "scientific_unit_raw_identity_sha256"
                        ],
                        "t2_v05_planned_run_id": run["run_id"],
                    }
                    coordinate_hash = _payload_sha256(coordinate_preimage)
                    slot = {
                        "arm_order": arm_order,
                        "arm_role": run["arm_id"],
                        "blocked_randomization_block_id": block_id,
                        "canonical_slot_order": canonical_slot_order,
                        "companion_slot_id": f"t2v06-slot-{coordinate_hash[:32]}",
                        "companion_slot_raw_identity_sha256": coordinate_hash,
                        "contrast_family_id": plan["contrast_family_id"],
                        "environment_binding_raw_sha256": environment_hashes[
                            environment["environment_role"]
                        ],
                        "environment_contrast_type": plan["environment_contrast_type"],
                        "environment_order": environment["environment_order"],
                        "environment_role": environment["environment_role"],
                        "execution_order": -1,
                        "execution_order_within_block": -1,
                        "host_role_id": environment["host_role_id"],
                        "method_binding_raw_sha256": method_hashes[method["method_role"]],
                        "method_order": method["method_order"],
                        "method_role": method["method_role"],
                        "retained_terminal_record_required": True,
                        "roster_pair_id": pair["roster_pair_id"],
                        "scientific_unit_id": unit["scientific_unit_id"],
                        "scientific_unit_raw_identity_sha256": unit[
                            "scientific_unit_raw_identity_sha256"
                        ],
                        "t2_pair_order": pair["pair_order"],
                        "t2_pair_record_raw_sha256": unit["t2_pair_record_raw_sha256"],
                        "t2_v05_planned_run_id": run["run_id"],
                        "t2_v05_planned_run_order": run["campaign_run_order"],
                    }
                    slots.append(slot)
                    canonical_slot_order += 1
        if len(slots) != 8:
            raise EightSlotCompanionV06Error("scientific cell did not expand to eight slots")
        block_rank = _rank_digest(
            domain=b"T2-V06-CELL-BLOCK-RANK",
            randomization_key_sha256=randomization_key,
            parts=(campaign["campaign_id"], unit["scientific_unit_raw_identity_sha256"]),
        )
        block_rows.append((block_rank, block_id, slots))

    execution_order = 0
    randomized_block_ids: list[str] = []
    for _, block_id, slots in sorted(block_rows, key=lambda row: (row[0], row[1])):
        randomized_block_ids.append(block_id)
        ranked_slots = sorted(
            slots,
            key=lambda row: (
                _rank_digest(
                    domain=b"T2-V06-WITHIN-CELL-SLOT-RANK",
                    randomization_key_sha256=randomization_key,
                    parts=(row["companion_slot_raw_identity_sha256"],),
                ),
                row["companion_slot_id"],
            ),
        )
        for within_block, slot in enumerate(ranked_slots):
            slot["execution_order"] = execution_order
            slot["execution_order_within_block"] = within_block
            execution_order += 1

    canonical_slots = [
        slot
        for _, _, slots in sorted(
            block_rows,
            key=lambda row: min(item["canonical_slot_order"] for item in row[2]),
        )
        for slot in sorted(slots, key=lambda item: item["canonical_slot_order"])
    ]
    record = {
        "campaign_id": campaign["campaign_id"],
        "campaign_order": campaign["campaign_order"],
        "canonical_slot_records": canonical_slots,
        "execution_slot_count": len(canonical_slots),
        "randomized_block_order": randomized_block_ids,
        "scientific_cell_count": len(campaign["pair_records"]),
        "t2_arm_run_count": campaign["sumo_run_count"],
    }
    record["campaign_payload_sha256"] = _payload_sha256(record)
    return record


def _manifest_payload(
    *,
    t2_manifest_raw: bytes,
    binding_plan_raw: bytes,
    generator_source_commit: str,
    external_authority_contract_raw: bytes,
) -> dict[str, Any]:
    commit = _source_commit(generator_source_commit)
    external_raw_sha256 = _sha256(external_authority_contract_raw)
    external = _external_contract_binding(external_authority_contract_raw)
    crosswalk = external["crosswalk"]
    t2_raw_sha256 = _sha256(t2_manifest_raw)
    if (
        t2_raw_sha256 != crosswalk.get("campaign_manifest_raw_sha256")
        or len(t2_manifest_raw) > MAX_T2_MANIFEST_BYTES
    ):
        raise EightSlotCompanionV06Error("T2 manifest is not the contract-pinned artifact")
    try:
        t2_manifest = verify_campaign_manifest_structure_v05(
            t2_manifest_raw,
            expected_source_commit=crosswalk["campaign_manifest_source_commit"],
        )
    except (CampaignManifestV05Error, KeyError, TypeError) as error:
        raise EightSlotCompanionV06Error("T2 v0.5 manifest regeneration failed") from error

    plan = _binding_plan(
        binding_plan_raw,
        t2_manifest_raw_sha256=t2_raw_sha256,
        external_contract_raw_sha256=external_raw_sha256,
    )
    campaigns = [
        _campaign_record(
            campaign=campaign,
            plan=plan,
            t2_manifest_raw_sha256=t2_raw_sha256,
        )
        for campaign in t2_manifest["campaigns"]
    ]
    cells = sum(campaign["scientific_cell_count"] for campaign in campaigns)
    slots = sum(campaign["execution_slot_count"] for campaign in campaigns)
    arm_runs = sum(campaign["t2_arm_run_count"] for campaign in campaigns)
    if (
        cells != crosswalk["combined_scenario_pair_count"]
        or arm_runs != crosswalk["combined_t2_arm_run_count"]
        or slots != crosswalk["combined_external_execution_slot_count"]
        or cells > MAX_SCIENTIFIC_CELLS
        or slots > MAX_EXECUTION_SLOTS
    ):
        raise EightSlotCompanionV06Error("combined companion cardinality differs")

    all_slots = [slot for campaign in campaigns for slot in campaign["canonical_slot_records"]]
    planned_multiplicity = Counter(slot["t2_v05_planned_run_id"] for slot in all_slots)
    if set(planned_multiplicity.values()) != {4} or len(planned_multiplicity) != arm_runs:
        raise EightSlotCompanionV06Error("T2 planned-run one-to-four multiplicity differs")
    slot_ids = [slot["companion_slot_id"] for slot in all_slots]
    slot_hashes = [slot["companion_slot_raw_identity_sha256"] for slot in all_slots]
    if len(slot_ids) != len(set(slot_ids)) or len(slot_hashes) != len(set(slot_hashes)):
        raise EightSlotCompanionV06Error("companion slot identities are not globally unique")

    readiness = plan["binding_readiness"]
    return {
        "admission_policy": {
            "authorizes_sumo_execution": False,
            "external_frozen_roster_established": False,
            "formal_admission": False,
            "scientific_inference_supported": False,
            "structural_companion_regeneration_can_pass": True,
        },
        "authorizes_sumo_execution": False,
        "binding_plan_payload_sha256": _payload_sha256(plan),
        "binding_plan_raw_sha256": _sha256(binding_plan_raw),
        "binding_evidence_raw_replay_established": False,
        "binding_prerequisites_declared_complete": readiness[
            "binding_prerequisites_declared_complete"
        ],
        "campaign_order": [campaign["campaign_id"] for campaign in campaigns],
        "campaigns": campaigns,
        "combined_execution_slot_count": slots,
        "combined_scientific_cell_count": cells,
        "combined_t2_arm_run_count": arm_runs,
        "external_authority_contract_raw_sha256": external_raw_sha256,
        "generator_binding": _source_binding(),
        "generator_source_commit": commit,
        "machine_and_seed_count_as_scientific_units": False,
        "production_binding_complete": False,
        "schema_version": SCHEMA_VERSION,
        "software_status": SOFTWARE_STATUS,
        "t2_v05_manifest_payload_sha256": t2_manifest["manifest_payload_sha256"],
        "t2_v05_manifest_raw_sha256": t2_raw_sha256,
        "t2_v05_manifest_source_commit": t2_manifest["source_commit"],
    }


def generate_eight_slot_companion_v06(
    *,
    t2_manifest_raw: bytes,
    binding_plan_raw: bytes,
    generator_source_commit: str,
    external_authority_contract_raw: bytes | None = None,
) -> bytes:
    """Return deterministic companion bytes without granting execution authority."""

    if external_authority_contract_raw is None:
        external_authority_contract_raw = DEFAULT_EXTERNAL_AUTHORITY_CONTRACT.read_bytes()
    payload = _manifest_payload(
        t2_manifest_raw=t2_manifest_raw,
        binding_plan_raw=binding_plan_raw,
        generator_source_commit=generator_source_commit,
        external_authority_contract_raw=external_authority_contract_raw,
    )
    payload["companion_payload_sha256"] = _payload_sha256(payload)
    raw = canonical_json_bytes(payload)
    if len(raw) > MAX_COMPANION_BYTES:
        raise EightSlotCompanionV06Error("generated companion exceeds its byte cap")
    return raw


def verify_eight_slot_companion_v06(
    raw: bytes,
    *,
    t2_manifest_raw: bytes,
    binding_plan_raw: bytes,
    expected_generator_source_commit: str,
    external_authority_contract_raw: bytes | None = None,
) -> dict[str, Any]:
    """Regenerate the complete companion and reject any byte or semantic drift."""

    companion = _strict_json_object(
        raw,
        name="T2 eight-slot companion",
        maximum_bytes=MAX_COMPANION_BYTES,
        canonical=True,
        reject_floats=True,
    )
    supplied = companion.get("companion_payload_sha256")
    if type(supplied) is not str:
        raise EightSlotCompanionV06Error("companion payload hash is absent")
    preimage = dict(companion)
    preimage.pop("companion_payload_sha256")
    if supplied != _payload_sha256(preimage):
        raise EightSlotCompanionV06Error("companion payload hash differs")
    expected = generate_eight_slot_companion_v06(
        t2_manifest_raw=t2_manifest_raw,
        binding_plan_raw=binding_plan_raw,
        generator_source_commit=expected_generator_source_commit,
        external_authority_contract_raw=external_authority_contract_raw,
    )
    if raw != expected:
        raise EightSlotCompanionV06Error("companion differs from complete regeneration")
    return companion


def _git_stdout(repository_root: Path, arguments: list[str]) -> bytes:
    environment = {
        key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")
    }
    environment["GIT_NO_REPLACE_OBJECTS"] = "1"
    try:
        completed = subprocess.run(
            [
                "git",
                "--no-replace-objects",
                "-c",
                "core.fsmonitor=false",
                "-c",
                "core.untrackedCache=false",
                "-C",
                str(repository_root),
                *arguments,
            ],
            check=False,
            capture_output=True,
            env=environment,
        )
    except OSError as error:
        raise EightSlotCompanionV06Error("Git is unavailable for source binding") from error
    if completed.returncode != 0:
        raise EightSlotCompanionV06Error("Git source-binding command failed")
    return completed.stdout


def verify_local_source_commit_binding_v06(
    source_commit: str,
    *,
    repository_root: Path = ROOT,
) -> str:
    """Require a clean exact HEAD and committed bytes for companion sources."""

    commit = _source_commit(source_commit)
    try:
        root = Path(repository_root).resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise EightSlotCompanionV06Error("repository root cannot be resolved") from error
    if not root.is_dir():
        raise EightSlotCompanionV06Error("repository root must be a directory")
    top = Path(
        _git_stdout(root, ["rev-parse", "--show-toplevel"]).decode("utf-8", errors="strict").strip()
    ).resolve(strict=True)
    if top != root:
        raise EightSlotCompanionV06Error("repository root is not the exact Git top level")
    resolved = _git_stdout(root, ["rev-parse", "--verify", f"{commit}^{{commit}}"])
    head = _git_stdout(root, ["rev-parse", "--verify", "HEAD^{commit}"])
    if resolved.decode("ascii").strip() != commit or head.decode("ascii").strip() != commit:
        raise EightSlotCompanionV06Error("source commit is not the exact current HEAD")
    if _git_stdout(root, ["status", "--porcelain=v1", "--untracked-files=all"]):
        raise EightSlotCompanionV06Error("source-binding worktree must be clean")
    for relative_path in (*SOURCE_PATHS, EXTERNAL_AUTHORITY_CONTRACT_RELATIVE_PATH):
        path = (root / relative_path).resolve(strict=True)
        try:
            path.relative_to(root)
        except ValueError as error:  # pragma: no cover - fixed constants
            raise EightSlotCompanionV06Error("bound source path escapes repository") from error
        if path.read_bytes() != _git_stdout(root, ["show", f"{commit}:{relative_path}"]):
            raise EightSlotCompanionV06Error(f"bound working bytes differ: {relative_path}")
    return commit
