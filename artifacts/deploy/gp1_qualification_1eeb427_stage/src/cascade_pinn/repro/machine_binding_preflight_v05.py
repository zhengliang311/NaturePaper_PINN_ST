"""Fail-closed host-alias preflight for machine-binding v0.5 development.

This module resolves a scheduling alias from exact canonical deployment-map
bytes.  It never reads SSH configuration, opens a connection, starts a
subprocess, or grants machine, workload, simulation, training, or scientific
authority.  A deployment map is operational routing metadata only; it is not
machine-identity evidence.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from .machine_binding_wire_v05 import (
    MAX_ARTIFACT_BYTES,
    MAX_CANONICAL_JSON_ARRAY_ITEMS,
    MachineBindingWireV05Error,
    parse_canonical_json_bytes,
)
from .machine_binding_wire_v05 import (
    canonical_json_bytes as _wire_canonical_json_bytes,
)

DEPLOYMENT_MAP_SCHEMA_VERSION = "MACHINE-BINDING-ALIAS-DEPLOYMENT-MAP-v0.5.0"
REPORT_SCHEMA_VERSION = "T2-MACHINE-BINDING-PHASE1-DIAGNOSTIC-v0.5.0"
NOT_RUN_EXIT_CODE = 3

MAX_DEPLOYMENT_MAP_BYTES = MAX_ARTIFACT_BYTES
MAX_ALIAS_RECORDS = MAX_CANONICAL_JSON_ARRAY_ITEMS

_DEPLOYMENT_MAP_KEYS = frozenset(
    {
        "alias_records",
        "contains_connection_material",
        "document_id",
        "execution_status",
        "research_authorized",
        "schema_version",
        "status",
    }
)
_ALIAS_RECORD_KEYS = frozenset(
    {
        "alias",
        "physical_instance_record_id",
        "role_kind",
        "runtime_variant_id",
        "target_kind",
    }
)

_ALIAS = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}\Z", flags=re.ASCII)
_DOCUMENT_ID = re.compile(r"DM-[A-Z0-9][A-Z0-9_-]{0,126}\Z", flags=re.ASCII)
_PHYSICAL_INSTANCE_ID = re.compile(r"PI-[A-Z0-9][A-Z0-9_-]{0,124}\Z", flags=re.ASCII)
_RUNTIME_VARIANT_ID = re.compile(r"RV-[A-Z0-9][A-Z0-9_-]{0,124}\Z", flags=re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", flags=re.ASCII)
_NODE_RANGE_ALIAS = re.compile(r".*node[0-9]+[-_]node[0-9]+.*\Z", flags=re.ASCII)

_TARGET_KINDS = frozenset({"NODE_POOL", "PHYSICAL_INSTANCE"})
_ROLE_KINDS = frozenset({"COMPUTE_INSTANCE", "JUMP_HOST", "LOGIN_NODE"})

_FIXED_AUTHORIZATION_ITEMS = (
    ("authorizes_pinn_training", False),
    ("authorizes_remote_dispatch", False),
    ("authorizes_scientific_inference", False),
    ("authorizes_sumo_execution", False),
    ("authorizes_traci_connection", False),
)
_FIXED_CLAIM_ITEMS = (
    ("alias_preflight_is_machine_identity", False),
    ("external_trust_established", False),
    ("formal_machine_binding_admission", False),
    ("formal_scientific_run_admission", False),
    ("physical_instance_binding_established", False),
    ("runtime_variant_binding_established", False),
)
_FIXED_LIMITATIONS = (
    "LOCAL_DEPLOYMENT_MAP_IS_UNAUTHENTICATED_ROUTING_METADATA",
    "NO_FILE_OR_PATH_INGESTION_API_EXISTS",
    "NO_SSH_EFFECTIVE_CONFIGURATION_WAS_READ_OR_EVALUATED",
    "NO_REMOTE_CONNECTION_OR_WORKLOAD_CAPABILITY_EXISTS",
)

_RESOLVED_STATUS = "UNIQUE_LOCAL_MAPPING_RECORD_RESOLVED_NONAUTHORIZING"
_UNRESOLVED_STATUS = "UNRESOLVED"
_UNRESOLVED_REASON_CODES = frozenset(
    {
        "ALIAS_AMBIGUOUS",
        "ALIAS_INVALID",
        "ALIAS_NOT_CONFIGURED",
        "DEPLOYMENT_MAP_INVALID",
        "NODE_POOL_FORBIDDEN",
        "NON_COMPUTE_ROLE_FORBIDDEN",
    }
)
_PERSISTENT_NONAUTHORITY_BLOCKERS = (
    "EXTERNAL_TRUST_ROOT_UNAVAILABLE",
    "FINAL_MACHINE_BINDING_ENVELOPE_UNAVAILABLE",
    "FORMAL_SCIENTIFIC_EXECUTION_NOT_AUTHORIZED",
    "PHYSICAL_INSTANCE_BINDING_UNESTABLISHED",
    "PRODUCTION_WIRE_SCHEMA_REGISTRY_UNAVAILABLE",
    "SIGNED_ALLOCATION_LAUNCHER_LIFECYCLE_EVIDENCE_UNAVAILABLE",
    "V03_TRIPLET_REPLAY_NOT_PERFORMED",
)
_REPORT_PROVENANCE_TOKEN = object()


class MachineBindingPreflightV05Error(ValueError):
    """Exact deployment-map bytes do not satisfy the local preflight schema."""

    def __init__(self, message: str, *, reason_code: str = "DEPLOYMENT_MAP_INVALID") -> None:
        super().__init__(message)
        self.reason_code = reason_code


def _require_exact_keys(value: Any, expected: frozenset[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise MachineBindingPreflightV05Error(f"{name} must be a JSON object")
    if set(value) != expected:
        raise MachineBindingPreflightV05Error(f"{name} fields differ from the schema")
    return value


def _require_string(value: Any, pattern: re.Pattern[str], *, name: str) -> str:
    if type(value) is not str or pattern.fullmatch(value) is None:
        raise MachineBindingPreflightV05Error(f"{name} is not a permitted opaque identifier")
    if unicodedata.normalize("NFC", value) != value:
        raise MachineBindingPreflightV05Error(f"{name} is not NFC-normalized")
    return value


def _alias_looks_like_forbidden_transport_or_pool(alias: str) -> bool:
    """Reject aliases that encode SSH directives, transport roles, or pools.

    The deployment map is not an SSH configuration grammar.  This defensive
    check prevents directive spellings from being smuggled through hyphen,
    underscore, or case variants of an otherwise syntactically valid alias.
    """

    compact = re.sub(r"[-_]", "", alias).lower()
    return (
        compact.startswith(("exec", "include", "match"))
        or compact.startswith(("bastion", "control", "jump", "login", "proxy"))
        or compact.startswith(("sendenv", "setenv"))
        or "command" in compact
        or "agent" in compact
        or "cert" in compact
        or "forward" in compact
        or "pool" in compact
        or _NODE_RANGE_ALIAS.fullmatch(alias.lower()) is not None
    )


def _require_literal(value: Any, expected: str, *, name: str) -> None:
    if type(value) is not str or value != expected:
        raise MachineBindingPreflightV05Error(f"{name} differs from the required literal")


def _require_false(value: Any, *, name: str) -> None:
    if type(value) is not bool or value is not False:
        raise MachineBindingPreflightV05Error(f"{name} must be the JSON boolean false")


def _validate_alias_record(value: Any) -> dict[str, Any]:
    record = _require_exact_keys(value, _ALIAS_RECORD_KEYS, name="alias record")
    alias = _require_string(record["alias"], _ALIAS, name="alias record alias")
    target_kind = record["target_kind"]
    role_kind = record["role_kind"]
    if type(target_kind) is not str or target_kind not in _TARGET_KINDS:
        raise MachineBindingPreflightV05Error("alias target kind is invalid")
    if type(role_kind) is not str or role_kind not in _ROLE_KINDS:
        raise MachineBindingPreflightV05Error("alias role kind is invalid")

    physical_id = record["physical_instance_record_id"]
    runtime_id = record["runtime_variant_id"]
    if target_kind == "NODE_POOL":
        if physical_id is not None or runtime_id is not None:
            raise MachineBindingPreflightV05Error(
                "node-pool aliases cannot carry a single-instance binding",
                reason_code="NODE_POOL_FORBIDDEN",
            )
    else:
        _require_string(
            physical_id,
            _PHYSICAL_INSTANCE_ID,
            name="physical-instance record id",
        )
        _require_string(runtime_id, _RUNTIME_VARIANT_ID, name="runtime-variant id")
    if (
        target_kind == "PHYSICAL_INSTANCE"
        and role_kind == "COMPUTE_INSTANCE"
        and _alias_looks_like_forbidden_transport_or_pool(alias)
    ):
        raise MachineBindingPreflightV05Error(
            "alias resembles a transport directive, transport role, or node pool"
        )
    return record


def _validate_deployment_map_object(value: Any) -> dict[str, Any]:
    document = _require_exact_keys(value, _DEPLOYMENT_MAP_KEYS, name="deployment map")
    _require_literal(
        document["schema_version"],
        DEPLOYMENT_MAP_SCHEMA_VERSION,
        name="deployment map schema version",
    )
    _require_string(document["document_id"], _DOCUMENT_ID, name="document id")
    _require_literal(document["status"], "NON_AUTHORITATIVE_NOT_RUN", name="deployment map status")
    _require_literal(document["execution_status"], "NOT_RUN", name="execution status")
    _require_false(document["research_authorized"], name="research authorization")
    _require_false(
        document["contains_connection_material"],
        name="connection-material declaration",
    )
    records = document["alias_records"]
    if type(records) is not list or len(records) > MAX_ALIAS_RECORDS:
        raise MachineBindingPreflightV05Error("alias records must be a bounded array")
    validated_records = [_validate_alias_record(record) for record in records]
    for validated in validated_records:
        if validated["target_kind"] == "NODE_POOL":
            raise MachineBindingPreflightV05Error(
                "node-pool aliases are forbidden in the complete deployment map",
                reason_code="NODE_POOL_FORBIDDEN",
            )
        if validated["role_kind"] != "COMPUTE_INSTANCE":
            raise MachineBindingPreflightV05Error(
                "non-compute transport roles are forbidden in the complete deployment map",
                reason_code="NON_COMPUTE_ROLE_FORBIDDEN",
            )

    seen_alias_casefolds: set[str] = set()
    seen_physical_ids: set[str] = set()
    for validated in validated_records:
        alias = validated["alias"]
        alias_casefold = alias.casefold()
        if alias_casefold in seen_alias_casefolds:
            raise MachineBindingPreflightV05Error(
                "deployment map contains a globally duplicated or case-colliding alias",
                reason_code="ALIAS_AMBIGUOUS",
            )
        seen_alias_casefolds.add(alias_casefold)
        physical_id = validated["physical_instance_record_id"]
        if physical_id is not None:
            if physical_id in seen_physical_ids:
                raise MachineBindingPreflightV05Error(
                    "deployment map physical-instance ids are not injective"
                )
            seen_physical_ids.add(physical_id)
    return document


@dataclass(frozen=True, slots=True, init=False)
class PreflightReport:
    """Immutable local alias diagnostic with fixed non-authority semantics."""

    deployment_map_raw_sha256: str | None
    alias_resolution_status: str
    alias_reason_code: str
    declared_physical_instance_record_id: str | None = None
    declared_runtime_variant_id: str | None = None
    _provenance: object = field(repr=False, compare=False)
    _sealed_fields: tuple[object, ...] = field(repr=False, compare=False)

    def __init__(self, *_args: object, **_kwargs: object) -> None:
        raise TypeError("PreflightReport instances are derived internally from exact bytes")

    def payload(self) -> dict[str, Any]:
        _validate_internal_report(self)
        resolved = self.alias_resolution_status == _RESOLVED_STATUS
        reason_codes = sorted({*_PERSISTENT_NONAUTHORITY_BLOCKERS, self.alias_reason_code})
        return {
            "alias_resolution_status": self.alias_resolution_status,
            "authorization": dict(_FIXED_AUTHORIZATION_ITEMS),
            "claims": dict(_FIXED_CLAIM_ITEMS),
            "declared_physical_instance_record_id": (self.declared_physical_instance_record_id),
            "declared_runtime_variant_id": self.declared_runtime_variant_id,
            "deployment_map_raw_sha256": self.deployment_map_raw_sha256,
            "evidence_role": "NON_AUTHORITATIVE_LOCAL_PREFLIGHT_ONLY",
            "execution_status": "NOT_RUN",
            "limitations": list(_FIXED_LIMITATIONS),
            "reason_codes": reason_codes,
            "report_schema_version": REPORT_SCHEMA_VERSION,
            "status": (
                "LOCAL_STATIC_PREFLIGHT_STRUCTURALLY_VALID_NON_AUTHORIZING"
                if resolved
                else "NOT_RUN_FAIL_CLOSED_NON_AUTHORIZING"
            ),
        }


def _report_fields(report: PreflightReport) -> tuple[object, ...]:
    return (
        report.deployment_map_raw_sha256,
        report.alias_resolution_status,
        report.alias_reason_code,
        report.declared_physical_instance_record_id,
        report.declared_runtime_variant_id,
    )


def _validate_internal_report(report: PreflightReport) -> None:
    if type(report) is not PreflightReport:
        raise MachineBindingPreflightV05Error("an exact PreflightReport is required")
    if getattr(report, "_provenance", None) is not _REPORT_PROVENANCE_TOKEN:
        raise MachineBindingPreflightV05Error("report provenance is not internal")
    try:
        current_fields = _report_fields(report)
    except AttributeError as exc:
        raise MachineBindingPreflightV05Error("report fields are incomplete") from exc
    if getattr(report, "_sealed_fields", None) != current_fields:
        raise MachineBindingPreflightV05Error("report fields changed after derivation")

    digest = report.deployment_map_raw_sha256
    if digest is not None and (type(digest) is not str or _SHA256.fullmatch(digest) is None):
        raise MachineBindingPreflightV05Error("report deployment-map digest is invalid")
    if type(report.alias_resolution_status) is not str:
        raise MachineBindingPreflightV05Error("report resolution status type is invalid")
    if type(report.alias_reason_code) is not str:
        raise MachineBindingPreflightV05Error("report reason-code type is invalid")
    if report.alias_resolution_status == _RESOLVED_STATUS:
        if report.alias_reason_code != _RESOLVED_STATUS:
            raise MachineBindingPreflightV05Error("resolved report reason is inconsistent")
        if report.deployment_map_raw_sha256 is None:
            raise MachineBindingPreflightV05Error(
                "resolved report requires the unified wire-parser raw digest"
            )
        _require_string(
            report.declared_physical_instance_record_id,
            _PHYSICAL_INSTANCE_ID,
            name="declared physical-instance record id",
        )
        _require_string(
            report.declared_runtime_variant_id,
            _RUNTIME_VARIANT_ID,
            name="declared runtime-variant id",
        )
    elif report.alias_resolution_status == _UNRESOLVED_STATUS:
        if report.alias_reason_code not in _UNRESOLVED_REASON_CODES:
            raise MachineBindingPreflightV05Error("unresolved report reason is invalid")
        if (
            report.declared_physical_instance_record_id is not None
            or report.declared_runtime_variant_id is not None
        ):
            raise MachineBindingPreflightV05Error(
                "unresolved report cannot carry declared binding ids"
            )
    else:
        raise MachineBindingPreflightV05Error("report resolution status is invalid")


def _derive_report(
    *,
    deployment_map_raw_sha256: str | None,
    alias_resolution_status: str,
    alias_reason_code: str,
    declared_physical_instance_record_id: str | None = None,
    declared_runtime_variant_id: str | None = None,
) -> PreflightReport:
    report = object.__new__(PreflightReport)
    object.__setattr__(report, "deployment_map_raw_sha256", deployment_map_raw_sha256)
    object.__setattr__(report, "alias_resolution_status", alias_resolution_status)
    object.__setattr__(report, "alias_reason_code", alias_reason_code)
    object.__setattr__(
        report,
        "declared_physical_instance_record_id",
        declared_physical_instance_record_id,
    )
    object.__setattr__(report, "declared_runtime_variant_id", declared_runtime_variant_id)
    object.__setattr__(report, "_provenance", _REPORT_PROVENANCE_TOKEN)
    object.__setattr__(report, "_sealed_fields", _report_fields(report))
    _validate_internal_report(report)
    return report


def invalid_stdin_report() -> PreflightReport:
    """Return the fixed report for unavailable or oversized stdin bytes."""

    return _derive_report(
        deployment_map_raw_sha256=None,
        alias_resolution_status=_UNRESOLVED_STATUS,
        alias_reason_code="DEPLOYMENT_MAP_INVALID",
    )


def resolve_host_alias(deployment_map_raw: bytes, alias: str) -> PreflightReport:
    """Resolve one scheduling alias without performing or authorizing dispatch."""

    try:
        parsed = parse_canonical_json_bytes(deployment_map_raw)
    except MachineBindingWireV05Error:
        return _derive_report(
            deployment_map_raw_sha256=None,
            alias_resolution_status=_UNRESOLVED_STATUS,
            alias_reason_code="DEPLOYMENT_MAP_INVALID",
        )
    digest = parsed.raw_sha256
    try:
        document = _validate_deployment_map_object(parsed.exact_object)
    except MachineBindingPreflightV05Error as exc:
        return _derive_report(
            deployment_map_raw_sha256=digest,
            alias_resolution_status=_UNRESOLVED_STATUS,
            alias_reason_code=exc.reason_code,
        )

    if (
        type(alias) is not str
        or _ALIAS.fullmatch(alias) is None
        or _alias_looks_like_forbidden_transport_or_pool(alias)
    ):
        return _derive_report(
            deployment_map_raw_sha256=digest,
            alias_resolution_status=_UNRESOLVED_STATUS,
            alias_reason_code="ALIAS_INVALID",
        )
    if unicodedata.normalize("NFC", alias) != alias:
        return _derive_report(
            deployment_map_raw_sha256=digest,
            alias_resolution_status=_UNRESOLVED_STATUS,
            alias_reason_code="ALIAS_INVALID",
        )

    matches = [record for record in document["alias_records"] if record["alias"] == alias]
    if not matches:
        return _derive_report(
            deployment_map_raw_sha256=digest,
            alias_resolution_status=_UNRESOLVED_STATUS,
            alias_reason_code="ALIAS_NOT_CONFIGURED",
        )
    match = matches[0]
    return _derive_report(
        deployment_map_raw_sha256=digest,
        alias_resolution_status=_RESOLVED_STATUS,
        alias_reason_code=_RESOLVED_STATUS,
        declared_physical_instance_record_id=match["physical_instance_record_id"],
        declared_runtime_variant_id=match["runtime_variant_id"],
    )


def canonical_report_bytes(report: PreflightReport) -> bytes:
    """Encode a diagnostic report; this operation confers no authority."""

    if type(report) is not PreflightReport:
        raise MachineBindingPreflightV05Error(
            "report serialization requires an exact immutable PreflightReport"
        )
    _validate_internal_report(report)
    return _wire_canonical_json_bytes(report.payload())


__all__ = [
    "DEPLOYMENT_MAP_SCHEMA_VERSION",
    "MAX_DEPLOYMENT_MAP_BYTES",
    "MachineBindingPreflightV05Error",
    "NOT_RUN_EXIT_CODE",
    "PreflightReport",
    "REPORT_SCHEMA_VERSION",
    "canonical_report_bytes",
    "invalid_stdin_report",
    "resolve_host_alias",
]
