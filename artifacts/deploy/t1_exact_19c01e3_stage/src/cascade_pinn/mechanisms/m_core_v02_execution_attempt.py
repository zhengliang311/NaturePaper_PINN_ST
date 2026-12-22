"""Failure-preserving M-Core v0.2 software-fixture execution attempts.

This module is an orchestration and evidence layer over
``m_core_v02_bound_execution``.  It advances only the local urban-road-traffic
software fixture, records an exact completed-stage prefix on failure, and
exposes a successful bound outcome only after the complete public validator
has passed.  Formal research execution remains held.

The dependency direction is intentionally one way: this module consumes the
bound-execution API, while neither the bound-execution nor output-coordinate
modules import this module.  A later raw-pairing layer may qualify a successful
record and consume the returned bound outcome without creating an
output-to-bound dependency cycle.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import traceback
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Any, TypeVar

import numpy as np

from cascade_pinn.mechanisms import m_core_v02_bound_execution as bound_execution
from cascade_pinn.physics import queued_network

_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_PATH = (
    _REPOSITORY_ROOT / "configs" / "mechanisms" / "m_core_v02_execution_attempt.json"
)
M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_SHA256 = (
    "23a0cbf9c18469cc156776013a1848418a5c93be5a192e8f948baada9154fc43"
)
M_CORE_V02_EXECUTION_ATTEMPT_STATUS = (
    "FAILURE_PRESERVING_SOFTWARE_FIXTURE_ATTEMPT_CONTRACT_FORMAL_EXECUTION_HELD"
)
SOFTWARE_VERIFICATION_FIXTURE = bound_execution.SOFTWARE_VERIFICATION_FIXTURE

STAGE_ORDER = (
    "BOUND_EXECUTION_VALIDATED",
    "PRE_EVENT_SIMULATED",
    "ANALYSIS_INITIAL_STATE_BOUND",
    "ANALYSIS_SIMULATED",
    "CUMULATIVE_EVIDENCE_CONSTRUCTED",
    "BOUNDARY_DIAGNOSTICS_CONSTRUCTED",
    "TERMINAL_DRY_RUN_CONSTRUCTED",
    "OUTCOME_VALIDATED",
)

_BOUND_CONFIG_RELATIVE_PATH = "configs/mechanisms/m_core_v02_bound_execution.json"
_BOUND_CONFIG_SHA256 = "6b30d14ba1abed49b486cf329f25334238ba96de1158b48fae52d80094a56bf2"
_TRANSITIVE_UPSTREAM_BINDINGS = (
    (
        "configs/mechanisms/m_core_matched_union_network_development_v0.2.json",
        "0a15fe59be1f7626ff6322ef8cc5b6cb262fd67c986d0034f043cf92d79ac957",
    ),
    (
        "configs/mechanisms/m_core_phase1_roster_development_v0.2.json",
        "8107f47ef7e9a2dbb21f1a06d8b00ce36d81793c87e7725376132945dc8fe220",
    ),
    (
        "configs/mechanisms/m_core_v02_base_states.json",
        "02bc819a57bb177493c1460df8302ba07f19c3522f6d0781534b05e3832d2f78",
    ),
    (
        "configs/mechanisms/m_core_v02_operating_point_sensitivity.json",
        "0f1ddcbabb275029d32912feb1036c3ff9d86250e4d3a7141ecad76b7c8607bc",
    ),
    (
        "configs/mechanisms/m_core_v02_output_coordinates.json",
        "eedfd8bedef97b04e366291faaec6de6b68a3c039f16490017e5561ca8799cce",
    ),
    (
        "configs/mechanisms/m_core_v02_partial_fifo_sensitivity.json",
        "37abb293b30d46403c24ea1bd36ae9ed36d63747f52253ec9669ff6ff5891c17",
    ),
    (
        "configs/mechanisms/m_core_v02_signal_execution.json",
        "d11c21b35ecba8fd76169d75f006ca04e6b72c79e1070cad63bcb06b3e968b06",
    ),
)

_PATH_TYPE = type(Path())
_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_EXACT_MAPPING_TYPES = (dict, _MAPPING_PROXY_TYPE)
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_T = TypeVar("_T")


class MCoreV02ExecutionAttemptConfigurationError(ValueError):
    """The byte-bound attempt configuration or an upstream binding drifted."""


class MCoreV02ExecutionAttemptValidationError(ValueError):
    """An execution-attempt evidence object drifted from its contract."""


class ExecutionAttemptStatus(StrEnum):
    """The two mutually exclusive terminal states of an attempt."""

    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class RawPairMemberRole(StrEnum):
    """An attempt's narrowly scoped role in downstream raw response pairing."""

    REFERENCE_OR_PERTURBED = "REFERENCE_OR_PERTURBED"
    REFERENCE_ONLY = "REFERENCE_ONLY"
    INELIGIBLE = "INELIGIBLE"


class ExecutionAttemptFailureClass(StrEnum):
    """Stable, coarse failure classes; exception detail remains evidentiary."""

    CONFIGURATION_FAILURE = "CONFIGURATION_FAILURE"
    VALIDATION_FAILURE = "VALIDATION_FAILURE"
    NUMERICAL_FAILURE = "NUMERICAL_FAILURE"
    RESOURCE_FAILURE = "RESOURCE_FAILURE"
    INTERNAL_FAILURE = "INTERNAL_FAILURE"


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def _hex64(value: object, *, name: str) -> str:
    if type(value) is not str or _HEX64.fullmatch(value) is None:
        raise TypeError(f"{name} must be an exact lowercase hexadecimal SHA-256 string")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if not value or unicodedata.normalize("NFC", value) != value:
        raise ValueError(f"{name} must be non-empty and NFC-normalized")
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise ValueError(f"{name} must not contain control characters")
    return value


def _exact_int(value: object, *, name: str, minimum: int = 0) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact int")
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return value


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    document: dict[str, Any] = {}
    for key, value in pairs:
        if key in document:
            raise MCoreV02ExecutionAttemptConfigurationError(f"duplicate JSON object key: {key!r}")
        document[key] = value
    return document


def _decode_canonical_json(raw: bytes) -> dict[str, Any]:
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "configuration must be BOM-free LF-only UTF-8"
        )
    if not raw.endswith(b"\n") or raw.count(b"\n") != 1:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "configuration must be one canonical JSON record with one terminal LF"
        )
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "configuration is not valid UTF-8"
        ) from exc
    if unicodedata.normalize("NFC", text) != text:
        raise MCoreV02ExecutionAttemptConfigurationError("configuration is not NFC-normalized")

    def reject_constant(value: str) -> None:
        raise MCoreV02ExecutionAttemptConfigurationError(
            f"configuration contains non-finite number {value}"
        )

    try:
        document = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise MCoreV02ExecutionAttemptConfigurationError("configuration is not valid JSON") from exc
    if type(document) is not dict:
        raise MCoreV02ExecutionAttemptConfigurationError("configuration root must be an object")
    if _canonical_bytes(document) != raw:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "configuration bytes are not the unique canonical JSON encoding"
        )
    return document


def _deep_freeze_json(value: object, *, name: str) -> object:
    if type(value) is dict or type(value) is _MAPPING_PROXY_TYPE:
        frozen: dict[str, object] = {}
        for key, item in tuple(value.items()):  # type: ignore[union-attr]
            if type(key) is not str:
                raise TypeError(f"{name} contains a non-string object key")
            frozen[key] = _deep_freeze_json(item, name=f"{name}.{key}")
        return MappingProxyType(frozen)
    if type(value) in (list, tuple):
        return tuple(
            _deep_freeze_json(item, name=f"{name}[{index}]") for index, item in enumerate(value)
        )
    if value is None or type(value) in (str, bool, int):
        if type(value) is str and unicodedata.normalize("NFC", value) != value:
            raise ValueError(f"{name} contains a non-NFC string")
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError(f"{name} contains a non-finite float")
        return value
    raise TypeError(f"{name} contains a non-JSON exact type")


def _thaw_json(value: object) -> object:
    if type(value) is _MAPPING_PROXY_TYPE or type(value) is dict:
        return {key: _thaw_json(item) for key, item in value.items()}  # type: ignore[union-attr]
    if type(value) is tuple or type(value) is list:
        return [_thaw_json(item) for item in value]
    return value


def _validate_runtime_config_digest_identity() -> None:
    literal = "23a0cbf9c18469cc156776013a1848418a5c93be5a192e8f948baada9154fc43"
    if (
        type(M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_SHA256) is not str
        or M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_SHA256 != literal
    ):
        raise MCoreV02ExecutionAttemptConfigurationError(
            "runtime attempt configuration digest identity drifted"
        )


def _canonical_configuration_path() -> Path:
    _validate_runtime_config_digest_identity()
    if type(_REPOSITORY_ROOT) is not _PATH_TYPE:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "repository root has a non-exact path type"
        )
    if type(M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_PATH) is not _PATH_TYPE:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "attempt configuration path has a non-exact path type"
        )
    try:
        repository_root = Path(__file__).resolve(strict=True).parents[3]
        declared_root = _REPOSITORY_ROOT.resolve(strict=True)
        expected = (
            repository_root / "configs" / "mechanisms" / "m_core_v02_execution_attempt.json"
        ).resolve(strict=True)
        declared = M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_PATH.resolve(strict=True)
    except OSError as exc:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "canonical attempt configuration path cannot be resolved"
        ) from exc
    if (
        declared_root != repository_root
        or declared != expected
        or repository_root not in expected.parents
    ):
        raise MCoreV02ExecutionAttemptConfigurationError(
            "canonical attempt configuration path identity drifted"
        )
    return expected


def _validate_document(document: object) -> Mapping[str, Any]:
    if type(document) is not _MAPPING_PROXY_TYPE:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "configuration document must be exact frozen mappingproxy evidence"
        )
    frozen = _deep_freeze_json(document, name="configuration")
    try:
        encoded = _canonical_bytes(_thaw_json(frozen))
    except (TypeError, ValueError, UnicodeError) as exc:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "configuration document cannot be canonically encoded"
        ) from exc
    if _sha256(encoded) != M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_SHA256:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "configuration document content drifted from its byte identity"
        )
    if (
        frozen.get("status") != M_CORE_V02_EXECUTION_ATTEMPT_STATUS
        or frozen.get("execution_authorized") is not False
        or tuple(frozen.get("stage_order", ())) != STAGE_ORDER
    ):
        raise MCoreV02ExecutionAttemptConfigurationError(
            "attempt status, authorization, or stage order drifted"
        )
    digest_layers = frozen.get("digest_layers")
    if (
        type(digest_layers) is not _MAPPING_PROXY_TYPE
        or digest_layers.get("attempt_identity_phase") != bound_execution.PRE_RESULT_IDENTITY_PHASE
    ):
        raise MCoreV02ExecutionAttemptConfigurationError(
            "attempt identity must remain explicitly pre-result"
        )
    return frozen  # type: ignore[return-value]


def _validate_dependency_files(document: Mapping[str, Any]) -> Mapping[str, str]:
    identity = document.get("identity_binding")
    if type(identity) is not _MAPPING_PROXY_TYPE:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "identity_binding must be exact frozen mappingproxy evidence"
        )
    bound_binding = identity.get("bound_execution_config")
    if type(bound_binding) is not _MAPPING_PROXY_TYPE or (
        tuple(bound_binding.items())
        != (("path", _BOUND_CONFIG_RELATIVE_PATH), ("sha256", _BOUND_CONFIG_SHA256))
    ):
        raise MCoreV02ExecutionAttemptConfigurationError(
            "bound-execution configuration binding drifted"
        )
    upstream = identity.get("transitive_upstream_configs")
    if type(upstream) is not tuple or len(upstream) != len(_TRANSITIVE_UPSTREAM_BINDINGS):
        raise MCoreV02ExecutionAttemptConfigurationError(
            "transitive upstream configuration binding shape drifted"
        )
    observed_bindings: list[tuple[str, str]] = []
    for index, row in enumerate(upstream):
        if type(row) is not _MAPPING_PROXY_TYPE or tuple(row) != ("path", "sha256"):
            raise MCoreV02ExecutionAttemptConfigurationError(
                f"transitive upstream binding {index} shape drifted"
            )
        observed_bindings.append((row["path"], row["sha256"]))
    if tuple(observed_bindings) != _TRANSITIVE_UPSTREAM_BINDINGS:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "transitive upstream configuration identities drifted"
        )

    all_bindings = ((_BOUND_CONFIG_RELATIVE_PATH, _BOUND_CONFIG_SHA256), *observed_bindings)
    for relative_path, expected_sha256 in all_bindings:
        if type(relative_path) is not str or type(expected_sha256) is not str:
            raise MCoreV02ExecutionAttemptConfigurationError(
                "dependency path or digest has a non-exact type"
            )
        candidate = (_REPOSITORY_ROOT / relative_path).resolve(strict=True)
        if _REPOSITORY_ROOT.resolve(strict=True) not in candidate.parents:
            raise MCoreV02ExecutionAttemptConfigurationError(
                "dependency path escapes the repository root"
            )
        observed_sha256 = _sha256(candidate.read_bytes())
        if observed_sha256 != expected_sha256:
            raise MCoreV02ExecutionAttemptConfigurationError(
                f"dependency byte identity drifted for {relative_path!r}"
            )

    if (
        bound_execution.M_CORE_V02_BOUND_EXECUTION_CONFIG_PATH.resolve(strict=True)
        != (_REPOSITORY_ROOT / _BOUND_CONFIG_RELATIVE_PATH).resolve(strict=True)
        or bound_execution.M_CORE_V02_BOUND_EXECUTION_CONFIG_SHA256 != _BOUND_CONFIG_SHA256
    ):
        raise MCoreV02ExecutionAttemptConfigurationError(
            "bound-execution runtime configuration identity drifted"
        )
    bound_contract = bound_execution.load_m_core_v02_bound_execution_contract()
    if bound_contract.sha256 != _BOUND_CONFIG_SHA256:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "bound-execution public contract digest drifted"
        )
    return MappingProxyType(dict(observed_bindings))


@dataclass(frozen=True, slots=True)
class MCoreV02ExecutionAttemptContract:
    path: Path
    sha256: str
    document: Mapping[str, Any]
    transitive_upstream_sha256: Mapping[str, str]

    def __post_init__(self) -> None:
        canonical = _canonical_configuration_path()
        if type(self.path) is not _PATH_TYPE or self.path.resolve(strict=True) != canonical:
            raise MCoreV02ExecutionAttemptConfigurationError(
                "contract path is not the canonical repository-owned path"
            )
        digest = _hex64(self.sha256, name="contract.sha256")
        if digest != M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_SHA256:
            raise MCoreV02ExecutionAttemptConfigurationError("contract SHA-256 drifted")
        frozen_document = _validate_document(self.document)
        expected_upstream = _validate_dependency_files(frozen_document)
        frozen_upstream = _freeze_digest_mapping(
            self.transitive_upstream_sha256,
            expected_items=tuple(expected_upstream.items()),
            name="contract.transitive_upstream_sha256",
        )
        object.__setattr__(self, "path", canonical)
        object.__setattr__(self, "document", frozen_document)
        object.__setattr__(self, "transitive_upstream_sha256", frozen_upstream)


def load_m_core_v02_execution_attempt_contract(
    config_path: Path = M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_PATH,
) -> MCoreV02ExecutionAttemptContract:
    """Load the sole repository-owned attempt contract and verify all bound bytes."""

    canonical = _canonical_configuration_path()
    if type(config_path) is not _PATH_TYPE:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "config_path must be an exact platform Path"
        )
    try:
        supplied = config_path.resolve(strict=True)
    except OSError as exc:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "attempt configuration path cannot be resolved"
        ) from exc
    if supplied != canonical:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "only the canonical attempt configuration path is accepted"
        )
    raw = canonical.read_bytes()
    digest = _sha256(raw)
    if digest != M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_SHA256:
        raise MCoreV02ExecutionAttemptConfigurationError(
            "attempt configuration byte identity drifted"
        )
    document = _deep_freeze_json(_decode_canonical_json(raw), name="configuration")
    if type(document) is not _MAPPING_PROXY_TYPE:
        raise AssertionError("deep-freezing a JSON object must produce mappingproxy")
    upstream = _validate_dependency_files(document)
    return MCoreV02ExecutionAttemptContract(canonical, digest, document, upstream)


def validate_m_core_v02_execution_attempt_contract(contract: object) -> None:
    if type(contract) is not MCoreV02ExecutionAttemptContract:
        raise TypeError("contract must be an exact MCoreV02ExecutionAttemptContract")
    MCoreV02ExecutionAttemptContract.__post_init__(contract)


def _freeze_digest_mapping(
    values: object,
    *,
    expected_items: tuple[tuple[str, str], ...] | None,
    name: str,
) -> Mapping[str, str]:
    if type(values) not in _EXACT_MAPPING_TYPES:
        raise TypeError(f"{name} must be exact dict or mappingproxy")
    items = tuple(values.items())  # type: ignore[union-attr]
    frozen: dict[str, str] = {}
    for index, (key, digest) in enumerate(items):
        _identifier(key, name=f"{name}.key[{index}]")
        frozen[key] = _hex64(digest, name=f"{name}[{key}]")
    if expected_items is not None and tuple(frozen.items()) != expected_items:
        raise MCoreV02ExecutionAttemptValidationError(f"{name} identity or order drifted")
    return MappingProxyType(frozen)


def _failure_payload(
    *,
    configuration_sha256: str,
    semantic_sha256: str,
    attempt_sha256: str,
    failure_class: ExecutionAttemptFailureClass,
    failed_stage_id: str,
    completed_stage_ids: tuple[str, ...],
    completed_stage_artifact_sha256_by_id: Mapping[str, str],
    exception_type_id: str,
    exception_message: str,
    error_payload_sha256: str,
    traceback_sha256: str,
) -> dict[str, object]:
    return {
        "configuration_sha256": configuration_sha256,
        "semantic_sha256": semantic_sha256,
        "attempt_sha256": attempt_sha256,
        "failure_class": failure_class.value,
        "failed_stage_id": failed_stage_id,
        "completed_stage_ids": list(completed_stage_ids),
        "completed_stage_artifact_sha256_by_id": dict(completed_stage_artifact_sha256_by_id),
        "exception_type_id": exception_type_id,
        "exception_message": exception_message,
        "error_payload_sha256": error_payload_sha256,
        "traceback_sha256": traceback_sha256,
    }


@dataclass(frozen=True, slots=True)
class ExecutionAttemptFailureEvidence:
    configuration_sha256: str
    semantic_sha256: str
    attempt_sha256: str
    failure_class: ExecutionAttemptFailureClass
    failed_stage_id: str
    completed_stage_ids: tuple[str, ...]
    completed_stage_artifact_sha256_by_id: Mapping[str, str]
    exception_type_id: str
    exception_message: str
    error_payload_sha256: str
    traceback_sha256: str
    content_sha256: str

    def __post_init__(self) -> None:
        configuration_sha = _hex64(self.configuration_sha256, name="failure.configuration_sha256")
        if configuration_sha != M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_SHA256:
            raise MCoreV02ExecutionAttemptValidationError("failure configuration SHA-256 drifted")
        _hex64(self.semantic_sha256, name="failure.semantic_sha256")
        _hex64(self.attempt_sha256, name="failure.attempt_sha256")
        if type(self.failure_class) is not ExecutionAttemptFailureClass:
            raise TypeError("failure_class must be an exact ExecutionAttemptFailureClass")
        if type(self.completed_stage_ids) is not tuple:
            raise TypeError("completed_stage_ids must be an exact tuple")
        if self.completed_stage_ids != STAGE_ORDER[: len(self.completed_stage_ids)]:
            raise MCoreV02ExecutionAttemptValidationError(
                "completed stages must be one exact ordered prefix"
            )
        if len(self.completed_stage_ids) >= len(STAGE_ORDER):
            raise MCoreV02ExecutionAttemptValidationError(
                "failed attempt cannot have completed every stage"
            )
        failed_stage = _identifier(self.failed_stage_id, name="failure.failed_stage_id")
        if failed_stage != STAGE_ORDER[len(self.completed_stage_ids)]:
            raise MCoreV02ExecutionAttemptValidationError(
                "failed stage must be the immediate successor of the completed prefix"
            )
        artifacts = _freeze_digest_mapping(
            self.completed_stage_artifact_sha256_by_id,
            expected_items=None,
            name="failure.completed_stage_artifact_sha256_by_id",
        )
        if tuple(artifacts) != self.completed_stage_ids:
            raise MCoreV02ExecutionAttemptValidationError(
                "failure artifact keys must equal the completed-stage prefix"
            )
        exception_type_id = _identifier(self.exception_type_id, name="failure.exception_type_id")
        if type(self.exception_message) is not str or (
            unicodedata.normalize("NFC", self.exception_message) != self.exception_message
        ):
            raise ValueError("exception_message must be an exact NFC string")
        error_sha = _hex64(self.error_payload_sha256, name="failure.error_payload_sha256")
        traceback_sha = _hex64(self.traceback_sha256, name="failure.traceback_sha256")
        expected_error_sha = _sha256(
            _canonical_bytes(
                {
                    "semantic_sha256": self.semantic_sha256,
                    "attempt_sha256": self.attempt_sha256,
                    "failure_class": self.failure_class.value,
                    "failed_stage_id": failed_stage,
                    "completed_stage_ids": list(self.completed_stage_ids),
                    "exception_type_id": exception_type_id,
                    "exception_message": self.exception_message,
                }
            )
        )
        if error_sha != expected_error_sha:
            raise MCoreV02ExecutionAttemptValidationError("failure error-payload digest drifted")
        expected_content_sha = _sha256(
            _canonical_bytes(
                _failure_payload(
                    configuration_sha256=configuration_sha,
                    semantic_sha256=self.semantic_sha256,
                    attempt_sha256=self.attempt_sha256,
                    failure_class=self.failure_class,
                    failed_stage_id=failed_stage,
                    completed_stage_ids=self.completed_stage_ids,
                    completed_stage_artifact_sha256_by_id=artifacts,
                    exception_type_id=exception_type_id,
                    exception_message=self.exception_message,
                    error_payload_sha256=error_sha,
                    traceback_sha256=traceback_sha,
                )
            )
        )
        if _hex64(self.content_sha256, name="failure.content_sha256") != expected_content_sha:
            raise MCoreV02ExecutionAttemptValidationError("failure evidence content digest drifted")
        object.__setattr__(self, "completed_stage_artifact_sha256_by_id", artifacts)


def _record_payload(
    *,
    configuration_sha256: str,
    bound_execution_config_sha256: str,
    transitive_upstream_sha256: Mapping[str, str],
    semantic_sha256: str,
    attempt_sha256: str,
    status: ExecutionAttemptStatus,
    retry_index: int,
    retry_of_attempt_sha256: str | None,
    retry_parent_record_artifact_sha256: str | None,
    retry_parent_failure_evidence_sha256: str | None,
    retry_parent_status: ExecutionAttemptStatus | None,
    retry_parent_retry_index: int | None,
    completed_stage_ids: tuple[str, ...],
    completed_stage_artifact_sha256_by_id: Mapping[str, str],
    scientific_result_payload_sha256: str | None,
    failure_evidence_sha256: str | None,
    raw_pair_member_role: RawPairMemberRole,
    logical_measurement_anchor_eligible: bool,
) -> dict[str, object]:
    return {
        "configuration_sha256": configuration_sha256,
        "bound_execution_config_sha256": bound_execution_config_sha256,
        "transitive_upstream_sha256": dict(transitive_upstream_sha256),
        "semantic_sha256": semantic_sha256,
        "attempt_sha256": attempt_sha256,
        "status": status.value,
        "retry_index": retry_index,
        "retry_of_attempt_sha256": retry_of_attempt_sha256,
        "retry_parent_record_artifact_sha256": retry_parent_record_artifact_sha256,
        "retry_parent_failure_evidence_sha256": retry_parent_failure_evidence_sha256,
        "retry_parent_status": (
            retry_parent_status.value if retry_parent_status is not None else None
        ),
        "retry_parent_retry_index": retry_parent_retry_index,
        "completed_stage_ids": list(completed_stage_ids),
        "completed_stage_artifact_sha256_by_id": dict(completed_stage_artifact_sha256_by_id),
        "scientific_result_payload_sha256": scientific_result_payload_sha256,
        "failure_evidence_sha256": failure_evidence_sha256,
        "raw_pair_member_role": raw_pair_member_role.value,
        "logical_measurement_anchor_eligible": logical_measurement_anchor_eligible,
        "retry_overwrites_prior_attempt": False,
        "execution_scope": SOFTWARE_VERIFICATION_FIXTURE,
        "execution_authorized": False,
    }


@dataclass(frozen=True, slots=True)
class BoundExecutionAttemptRecord:
    configuration_sha256: str
    bound_execution_config_sha256: str
    transitive_upstream_sha256: Mapping[str, str]
    semantic_identity: bound_execution.MCoreV02ExecutionSemanticIdentity
    attempt_identity: bound_execution.ExecutionAttemptIdentity
    status: ExecutionAttemptStatus
    retry_index: int
    retry_of_attempt_sha256: str | None
    retry_parent_record_artifact_sha256: str | None
    retry_parent_failure_evidence_sha256: str | None
    retry_parent_status: ExecutionAttemptStatus | None
    retry_parent_retry_index: int | None
    completed_stage_ids: tuple[str, ...]
    completed_stage_evidence: tuple[CompletedStageEvidence, ...]
    completed_stage_artifact_sha256_by_id: Mapping[str, str]
    successful_outcome: bound_execution.SoftwareVerificationExecutionOutcome | None
    failure_evidence: ExecutionAttemptFailureEvidence | None
    scientific_result_payload_sha256: str | None
    attempt_artifact_sha256: str
    raw_pair_member_role: RawPairMemberRole
    logical_measurement_anchor_eligible: bool
    retry_overwrites_prior_attempt: bool
    execution_scope: str
    execution_authorized: bool

    def __post_init__(self) -> None:
        if (
            _hex64(self.configuration_sha256, name="record.configuration_sha256")
            != M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_SHA256
        ):
            raise MCoreV02ExecutionAttemptValidationError("record configuration SHA-256 drifted")
        if (
            _hex64(
                self.bound_execution_config_sha256,
                name="record.bound_execution_config_sha256",
            )
            != _BOUND_CONFIG_SHA256
        ):
            raise MCoreV02ExecutionAttemptValidationError("record bound-execution SHA-256 drifted")
        upstream = _freeze_digest_mapping(
            self.transitive_upstream_sha256,
            expected_items=_TRANSITIVE_UPSTREAM_BINDINGS,
            name="record.transitive_upstream_sha256",
        )
        if type(self.semantic_identity) is not bound_execution.MCoreV02ExecutionSemanticIdentity:
            raise TypeError("semantic_identity must be exact")
        bound_execution.MCoreV02ExecutionSemanticIdentity.__post_init__(self.semantic_identity)
        if type(self.attempt_identity) is not bound_execution.ExecutionAttemptIdentity:
            raise TypeError("attempt_identity must be exact")
        bound_execution.ExecutionAttemptIdentity.__post_init__(self.attempt_identity)
        if self.attempt_identity.semantic_sha256 != self.semantic_identity.content_sha256:
            raise MCoreV02ExecutionAttemptValidationError(
                "attempt identity does not bind the record semantic identity"
            )
        if type(self.status) is not ExecutionAttemptStatus:
            raise TypeError("status must be an exact ExecutionAttemptStatus")
        retry_index = _exact_int(self.retry_index, name="record.retry_index")
        if retry_index == 0:
            if any(
                value is not None
                for value in (
                    self.retry_of_attempt_sha256,
                    self.retry_parent_record_artifact_sha256,
                    self.retry_parent_failure_evidence_sha256,
                    self.retry_parent_status,
                    self.retry_parent_retry_index,
                )
            ):
                raise MCoreV02ExecutionAttemptValidationError(
                    "initial attempt cannot carry any retry-parent binding"
                )
        else:
            parent_sha = _hex64(
                self.retry_of_attempt_sha256,
                name="record.retry_of_attempt_sha256",
            )
            _hex64(
                self.retry_parent_record_artifact_sha256,
                name="record.retry_parent_record_artifact_sha256",
            )
            _hex64(
                self.retry_parent_failure_evidence_sha256,
                name="record.retry_parent_failure_evidence_sha256",
            )
            if self.retry_parent_status is not ExecutionAttemptStatus.FAILED:
                raise MCoreV02ExecutionAttemptValidationError(
                    "retry parent status must be exact FAILED"
                )
            parent_retry_index = _exact_int(
                self.retry_parent_retry_index,
                name="record.retry_parent_retry_index",
            )
            if parent_retry_index + 1 != retry_index:
                raise MCoreV02ExecutionAttemptValidationError(
                    "retry index must be exactly one greater than its bound parent index"
                )
            if parent_sha == self.attempt_identity.content_sha256:
                raise MCoreV02ExecutionAttemptValidationError(
                    "retry must use an attempt identity distinct from its parent"
                )
        if type(self.completed_stage_ids) is not tuple or (
            self.completed_stage_ids != STAGE_ORDER[: len(self.completed_stage_ids)]
        ):
            raise MCoreV02ExecutionAttemptValidationError(
                "record completed stages must be one exact ordered prefix"
            )
        if type(self.completed_stage_evidence) is not tuple or len(
            self.completed_stage_evidence
        ) != len(self.completed_stage_ids):
            raise MCoreV02ExecutionAttemptValidationError(
                "record must retain one exact evidence object per completed stage"
            )
        recomputed_artifacts: dict[str, str] = {}
        for index, evidence in enumerate(self.completed_stage_evidence):
            if type(evidence) is not CompletedStageEvidence:
                raise TypeError("completed stage evidence must have the exact contract type")
            CompletedStageEvidence.__post_init__(evidence)
            stage_id = self.completed_stage_ids[index]
            if evidence.stage_id != stage_id:
                raise MCoreV02ExecutionAttemptValidationError(
                    "completed stage evidence order drifted from the strict prefix"
                )
            component_identity = _stage_component_identity(
                self.semantic_identity,
                self.attempt_identity,
                stage_id,
                evidence.component,
            )
            expected_stage_sha = _stage_artifact_sha256_from_identities(
                semantic_sha256=self.semantic_identity.content_sha256,
                attempt_sha256=self.attempt_identity.content_sha256,
                stage_id=stage_id,
                component_identity=component_identity,
            )
            if evidence.artifact_sha256 != expected_stage_sha:
                raise MCoreV02ExecutionAttemptValidationError(
                    f"completed stage evidence artifact drifted at {stage_id}"
                )
            recomputed_artifacts[stage_id] = expected_stage_sha
        stage_artifacts = _freeze_digest_mapping(
            self.completed_stage_artifact_sha256_by_id,
            expected_items=None,
            name="record.completed_stage_artifact_sha256_by_id",
        )
        if tuple(stage_artifacts) != self.completed_stage_ids:
            raise MCoreV02ExecutionAttemptValidationError(
                "record artifact keys must equal its completed-stage prefix"
            )
        if tuple(stage_artifacts.items()) != tuple(recomputed_artifacts.items()):
            raise MCoreV02ExecutionAttemptValidationError(
                "record stage artifact map does not equal retained evidence"
            )
        if self.retry_overwrites_prior_attempt is not False:
            raise MCoreV02ExecutionAttemptValidationError(
                "a retry must never overwrite its prior attempt"
            )
        if self.execution_scope != SOFTWARE_VERIFICATION_FIXTURE or (
            type(self.execution_scope) is not str
        ):
            raise bound_execution.MCoreV02FormalExecutionHeld(
                "attempt record scope must remain the software fixture"
            )
        if self.execution_authorized is not False:
            raise MCoreV02ExecutionAttemptValidationError(
                "attempt record cannot authorize research execution"
            )
        if type(self.raw_pair_member_role) is not RawPairMemberRole:
            raise TypeError("raw_pair_member_role must be an exact RawPairMemberRole")
        if type(self.logical_measurement_anchor_eligible) is not bool:
            raise TypeError("logical_measurement_anchor_eligible must be an exact bool")

        failure_sha: str | None
        if self.status is ExecutionAttemptStatus.SUCCESS:
            if self.completed_stage_ids != STAGE_ORDER:
                raise MCoreV02ExecutionAttemptValidationError(
                    "successful attempt must complete every stage"
                )
            if type(self.successful_outcome) is not (
                bound_execution.SoftwareVerificationExecutionOutcome
            ):
                raise TypeError("successful attempt must carry one exact bound outcome")
            bound_execution.SoftwareVerificationExecutionOutcome.__post_init__(
                self.successful_outcome
            )
            if self.failure_evidence is not None:
                raise MCoreV02ExecutionAttemptValidationError(
                    "SUCCESS and FAILED evidence are mutually exclusive"
                )
            retained_outcome = self.completed_stage_evidence[-1].component
            if (
                type(retained_outcome) is not bound_execution.SoftwareVerificationExecutionOutcome
                or retained_outcome.scientific_result_payload_sha256
                != self.successful_outcome.scientific_result_payload_sha256
                or retained_outcome.attempt_artifact_sha256
                != self.successful_outcome.attempt_artifact_sha256
            ):
                raise MCoreV02ExecutionAttemptValidationError(
                    "successful outcome must be the retained OUTCOME_VALIDATED component"
                )
            if (
                self.successful_outcome.semantic_sha256 != self.semantic_identity.content_sha256
                or self.successful_outcome.attempt_sha256 != self.attempt_identity.content_sha256
            ):
                raise MCoreV02ExecutionAttemptValidationError(
                    "successful outcome belongs to another identity"
                )
            scientific_sha = _hex64(
                self.scientific_result_payload_sha256,
                name="record.scientific_result_payload_sha256",
            )
            if scientific_sha != self.successful_outcome.scientific_result_payload_sha256:
                raise MCoreV02ExecutionAttemptValidationError(
                    "record scientific digest must exactly reuse the bound outcome digest"
                )
            allowed_success_qualification = {
                RawPairMemberRole.REFERENCE_OR_PERTURBED: True,
                RawPairMemberRole.REFERENCE_ONLY: False,
            }
            if self.raw_pair_member_role not in allowed_success_qualification:
                raise MCoreV02ExecutionAttemptValidationError(
                    "successful bound outcome must have one eligible raw-pair member role"
                )
            if (
                self.logical_measurement_anchor_eligible
                is not (allowed_success_qualification[self.raw_pair_member_role])
            ):
                raise MCoreV02ExecutionAttemptValidationError(
                    "success raw-pair role and logical-measurement anchor eligibility disagree"
                )
            failure_sha = None
        else:
            if len(self.completed_stage_ids) >= len(STAGE_ORDER):
                raise MCoreV02ExecutionAttemptValidationError(
                    "failed attempt cannot complete every stage"
                )
            if self.successful_outcome is not None:
                raise MCoreV02ExecutionAttemptValidationError(
                    "FAILED and successful outcome evidence are mutually exclusive"
                )
            if type(self.failure_evidence) is not ExecutionAttemptFailureEvidence:
                raise TypeError("failed attempt must carry exact failure evidence")
            ExecutionAttemptFailureEvidence.__post_init__(self.failure_evidence)
            if (
                self.failure_evidence.configuration_sha256 != self.configuration_sha256
                or self.failure_evidence.semantic_sha256 != self.semantic_identity.content_sha256
                or self.failure_evidence.attempt_sha256 != self.attempt_identity.content_sha256
                or self.failure_evidence.completed_stage_ids != self.completed_stage_ids
                or tuple(self.failure_evidence.completed_stage_artifact_sha256_by_id.items())
                != tuple(stage_artifacts.items())
            ):
                raise MCoreV02ExecutionAttemptValidationError(
                    "failure evidence does not bind this attempt prefix"
                )
            if self.scientific_result_payload_sha256 is not None:
                raise MCoreV02ExecutionAttemptValidationError(
                    "failed attempt must not carry a scientific-result SHA-256"
                )
            if (
                self.raw_pair_member_role is not RawPairMemberRole.INELIGIBLE
                or self.logical_measurement_anchor_eligible is not False
            ):
                raise MCoreV02ExecutionAttemptValidationError(
                    "failed or partial attempt must be ineligible for raw pairing and anchoring"
                )
            failure_sha = self.failure_evidence.content_sha256

        payload = _record_payload(
            configuration_sha256=self.configuration_sha256,
            bound_execution_config_sha256=self.bound_execution_config_sha256,
            transitive_upstream_sha256=upstream,
            semantic_sha256=self.semantic_identity.content_sha256,
            attempt_sha256=self.attempt_identity.content_sha256,
            status=self.status,
            retry_index=retry_index,
            retry_of_attempt_sha256=self.retry_of_attempt_sha256,
            retry_parent_record_artifact_sha256=(self.retry_parent_record_artifact_sha256),
            retry_parent_failure_evidence_sha256=(self.retry_parent_failure_evidence_sha256),
            retry_parent_status=self.retry_parent_status,
            retry_parent_retry_index=self.retry_parent_retry_index,
            completed_stage_ids=self.completed_stage_ids,
            completed_stage_artifact_sha256_by_id=stage_artifacts,
            scientific_result_payload_sha256=self.scientific_result_payload_sha256,
            failure_evidence_sha256=failure_sha,
            raw_pair_member_role=self.raw_pair_member_role,
            logical_measurement_anchor_eligible=(self.logical_measurement_anchor_eligible),
        )
        expected_artifact_sha = _sha256(_canonical_bytes(payload))
        if (
            _hex64(self.attempt_artifact_sha256, name="record.attempt_artifact_sha256")
            != expected_artifact_sha
        ):
            raise MCoreV02ExecutionAttemptValidationError("attempt record artifact digest drifted")
        object.__setattr__(self, "transitive_upstream_sha256", upstream)
        object.__setattr__(self, "completed_stage_artifact_sha256_by_id", stage_artifacts)


def _safe_text(value: object, *, fallback: str) -> str:
    try:
        text = str(value)
    except Exception:  # pragma: no cover - pathological exception implementations
        text = fallback
    text = unicodedata.normalize("NFC", text)
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        text = text.encode("utf-8", errors="backslashreplace").decode("utf-8")
    return text


def _classify_failure(exc: Exception) -> ExecutionAttemptFailureClass:
    if isinstance(
        exc,
        (
            MCoreV02ExecutionAttemptConfigurationError,
            bound_execution.MCoreV02BoundExecutionConfigurationError,
        ),
    ):
        return ExecutionAttemptFailureClass.CONFIGURATION_FAILURE
    if isinstance(exc, (FloatingPointError, ArithmeticError)):
        return ExecutionAttemptFailureClass.NUMERICAL_FAILURE
    if isinstance(exc, (MemoryError, OSError)):
        return ExecutionAttemptFailureClass.RESOURCE_FAILURE
    if isinstance(
        exc,
        (
            TypeError,
            ValueError,
            bound_execution.MCoreV02BoundExecutionValidationError,
            bound_execution.MCoreV02FormalExecutionHeld,
        ),
    ):
        return ExecutionAttemptFailureClass.VALIDATION_FAILURE
    return ExecutionAttemptFailureClass.INTERNAL_FAILURE


def _build_failure_evidence(
    *,
    execution: bound_execution.BoundQueuedMatchedExecution,
    failed_stage_id: str,
    completed_stage_ids: tuple[str, ...],
    stage_artifacts: Mapping[str, str],
    exc: Exception,
    traceback_utf8: bytes,
) -> ExecutionAttemptFailureEvidence:
    failure_class = _classify_failure(exc)
    exception_type_id = _safe_text(
        f"{type(exc).__module__}.{type(exc).__qualname__}",
        fallback="builtins.Exception",
    )
    exception_message = _safe_text(exc, fallback="<exception message unavailable>")
    error_sha = _sha256(
        _canonical_bytes(
            {
                "semantic_sha256": execution.semantic_identity.content_sha256,
                "attempt_sha256": execution.attempt_identity.content_sha256,
                "failure_class": failure_class.value,
                "failed_stage_id": failed_stage_id,
                "completed_stage_ids": list(completed_stage_ids),
                "exception_type_id": exception_type_id,
                "exception_message": exception_message,
            }
        )
    )
    traceback_sha = _sha256(traceback_utf8)
    frozen_artifacts = _freeze_digest_mapping(
        stage_artifacts,
        expected_items=tuple(stage_artifacts.items()),
        name="failure.completed_stage_artifact_sha256_by_id",
    )
    payload = _failure_payload(
        configuration_sha256=M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_SHA256,
        semantic_sha256=execution.semantic_identity.content_sha256,
        attempt_sha256=execution.attempt_identity.content_sha256,
        failure_class=failure_class,
        failed_stage_id=failed_stage_id,
        completed_stage_ids=completed_stage_ids,
        completed_stage_artifact_sha256_by_id=frozen_artifacts,
        exception_type_id=exception_type_id,
        exception_message=exception_message,
        error_payload_sha256=error_sha,
        traceback_sha256=traceback_sha,
    )
    return ExecutionAttemptFailureEvidence(
        configuration_sha256=M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_SHA256,
        semantic_sha256=execution.semantic_identity.content_sha256,
        attempt_sha256=execution.attempt_identity.content_sha256,
        failure_class=failure_class,
        failed_stage_id=failed_stage_id,
        completed_stage_ids=completed_stage_ids,
        completed_stage_artifact_sha256_by_id=frozen_artifacts,
        exception_type_id=exception_type_id,
        exception_message=exception_message,
        error_payload_sha256=error_sha,
        traceback_sha256=traceback_sha,
        content_sha256=_sha256(_canonical_bytes(payload)),
    )


def _stage_artifact_sha256_from_identities(
    *,
    semantic_sha256: str,
    attempt_sha256: str,
    stage_id: str,
    component_identity: object,
) -> str:
    return _sha256(
        _canonical_bytes(
            {
                "stage_id": stage_id,
                "semantic_sha256": semantic_sha256,
                "attempt_sha256": attempt_sha256,
                "component_identity": component_identity,
            }
        )
    )


def _stage_artifact_sha256(
    execution: bound_execution.BoundQueuedMatchedExecution,
    *,
    stage_id: str,
    component_identity: object,
) -> str:
    return _stage_artifact_sha256_from_identities(
        semantic_sha256=execution.semantic_identity.content_sha256,
        attempt_sha256=execution.attempt_identity.content_sha256,
        stage_id=stage_id,
        component_identity=component_identity,
    )


@dataclass(frozen=True, slots=True)
class CompletedStageEvidence:
    """Minimal typed component retained for one completed attempt stage."""

    stage_id: str
    component: object | None
    artifact_sha256: str

    def __post_init__(self) -> None:
        stage_id = _identifier(self.stage_id, name="stage_evidence.stage_id")
        if stage_id not in STAGE_ORDER:
            raise MCoreV02ExecutionAttemptValidationError("stage evidence names an unknown stage")
        _hex64(self.artifact_sha256, name="stage_evidence.artifact_sha256")


def _stage_component_identity(
    semantic_identity: bound_execution.MCoreV02ExecutionSemanticIdentity,
    attempt_identity: bound_execution.ExecutionAttemptIdentity,
    stage_id: str,
    component: object | None,
) -> object:
    """Validate one retained component's exact type and derive its artifact identity."""

    if stage_id == STAGE_ORDER[0]:
        if component is not None:
            raise TypeError("BOUND_EXECUTION_VALIDATED stage component must be None")
        role = semantic_identity.raw_pair_member_role
        anchor = semantic_identity.logical_measurement_anchor_eligible
        if type(role) is not str or role not in {
            RawPairMemberRole.REFERENCE_OR_PERTURBED.value,
            RawPairMemberRole.REFERENCE_ONLY.value,
        }:
            raise MCoreV02ExecutionAttemptValidationError(
                "validated execution stage has an ineligible raw-pair role"
            )
        if type(anchor) is not bool or anchor is not (
            role == RawPairMemberRole.REFERENCE_OR_PERTURBED.value
        ):
            raise MCoreV02ExecutionAttemptValidationError(
                "validated execution stage role and measurement anchor disagree"
            )
        return {
            "semantic_sha256": semantic_identity.content_sha256,
            "attempt_sha256": attempt_identity.content_sha256,
            "raw_pair_member_role": role,
            "logical_measurement_anchor_eligible": anchor,
        }
    if stage_id in {STAGE_ORDER[1], STAGE_ORDER[3]}:
        if type(component) is not queued_network.QueuedNetworkSimulationResult:
            raise TypeError(f"{stage_id} component must be exact QueuedNetworkSimulationResult")
        queued_network.QueuedNetworkSimulationResult.__post_init__(component)
        return component.ordered_identity_binding_sha256
    if stage_id == STAGE_ORDER[2]:
        if type(component) is not bound_execution.AnalysisInitialStateBinding:
            raise TypeError("ANALYSIS_INITIAL_STATE_BOUND component must be exact")
        bound_execution.AnalysisInitialStateBinding.__post_init__(component)
        return component.content_sha256
    if stage_id == STAGE_ORDER[4]:
        if type(component) is not bound_execution.AnalysisCumulativeFlowEvidence:
            raise TypeError("CUMULATIVE_EVIDENCE_CONSTRUCTED component must be exact")
        bound_execution.AnalysisCumulativeFlowEvidence.__post_init__(component)
        return component.content_sha256
    if stage_id == STAGE_ORDER[5]:
        if type(component) is not tuple:
            raise TypeError("BOUNDARY_DIAGNOSTICS_CONSTRUCTED component must be exact tuple")
        for diagnostic in component:
            if type(diagnostic) is not bound_execution.MovementBoundaryDiagnostic:
                raise TypeError("retained interval diagnostic must be exact")
            bound_execution.MovementBoundaryDiagnostic.__post_init__(diagnostic)
        return {
            "scientific_result_payload_sha256": [
                diagnostic.scientific_result_payload_sha256 for diagnostic in component
            ],
            "attempt_artifact_sha256": [
                diagnostic.attempt_artifact_sha256 for diagnostic in component
            ],
        }
    if stage_id == STAGE_ORDER[6]:
        if type(component) is not bound_execution.TerminalBoundaryDryRun:
            raise TypeError("TERMINAL_DRY_RUN_CONSTRUCTED component must be exact")
        bound_execution.TerminalBoundaryDryRun.__post_init__(component)
        return {
            "scientific_result_payload_sha256": component.scientific_result_payload_sha256,
            "attempt_artifact_sha256": component.attempt_artifact_sha256,
        }
    if stage_id == STAGE_ORDER[7]:
        if type(component) is not bound_execution.SoftwareVerificationExecutionOutcome:
            raise TypeError("OUTCOME_VALIDATED component must be exact")
        bound_execution.SoftwareVerificationExecutionOutcome.__post_init__(component)
        return {
            "scientific_result_payload_sha256": component.scientific_result_payload_sha256,
            "attempt_artifact_sha256": component.attempt_artifact_sha256,
        }
    raise AssertionError("stage component dispatch is incomplete")


def _build_completed_stage_evidence(
    execution: bound_execution.BoundQueuedMatchedExecution,
    *,
    stage_id: str,
    component: object | None,
) -> CompletedStageEvidence:
    component_identity = _stage_component_identity(
        execution.semantic_identity,
        execution.attempt_identity,
        stage_id,
        component,
    )
    return CompletedStageEvidence(
        stage_id=stage_id,
        component=component,
        artifact_sha256=_stage_artifact_sha256(
            execution,
            stage_id=stage_id,
            component_identity=component_identity,
        ),
    )


def _execute_stage(stage_id: str, operation: Callable[[], _T]) -> _T:
    """Single monkeypatch seam for deterministic stage-failure software tests."""

    if type(stage_id) is not str or stage_id not in STAGE_ORDER:
        raise ValueError("unknown execution-attempt stage")
    if not callable(operation):
        raise TypeError("stage operation must be callable")
    return operation()


def _validate_execution_and_return(
    execution: bound_execution.BoundQueuedMatchedExecution,
) -> bound_execution.BoundQueuedMatchedExecution:
    bound_execution.validate_m_core_v02_bound_execution(execution)
    return execution


def _construct_interval_diagnostics(
    execution: bound_execution.BoundQueuedMatchedExecution,
    analysis_result: Any,
) -> tuple[bound_execution.MovementBoundaryDiagnostic, ...]:
    diagnostics: list[bound_execution.MovementBoundaryDiagnostic] = []
    for boundary_index in range(execution.analysis_signal_plan.step_count):
        state = MappingProxyType(
            {
                link_id: analysis_result.link_densities[link_id][boundary_index]
                for link_id in bound_execution.LINK_ORDER
            }
        )
        diagnostic = bound_execution.compute_m_core_v02_analysis_boundary_diagnostic(
            execution,
            state,
            external_queue=float(analysis_result.queues[boundary_index, 0, 0]),
            boundary_index=boundary_index,
            terminal_arrival_rate=execution.source_arrival_rate,
        )
        observed_a = analysis_result.network_result.node_flow_history[boundary_index]["A"]
        observed_b = analysis_result.network_result.node_flow_history[boundary_index]["B"]
        observed_realized = np.asarray(
            (
                observed_a.result.incoming_flows[0],
                observed_a.result.incoming_flows[1],
                observed_b.result.movement_flows[0, 0],
                observed_b.result.movement_flows[0, 1],
                observed_b.result.movement_flows[0, 2],
            ),
            dtype=np.float64,
        )
        if not np.array_equal(diagnostic.realized_flow, observed_realized):
            raise bound_execution.MCoreV02BoundExecutionValidationError(
                "analysis D/K/F dry reconstruction disagrees with the actual interval flow"
            )
        diagnostics.append(diagnostic)
    return tuple(diagnostics)


def _construct_terminal_boundary(
    execution: bound_execution.BoundQueuedMatchedExecution,
    analysis_result: Any,
) -> bound_execution.TerminalBoundaryDryRun:
    final_state = MappingProxyType(
        {
            link_id: analysis_result.link_densities[link_id][-1]
            for link_id in bound_execution.LINK_ORDER
        }
    )
    return bound_execution.compute_m_core_v02_terminal_boundary_dry_run(
        execution,
        final_state,
        final_external_queue=float(analysis_result.queues[-1, 0, 0]),
        terminal_arrival_rate=execution.source_arrival_rate,
    )


def _validate_completed_stage_evidence(
    execution: bound_execution.BoundQueuedMatchedExecution,
    record: BoundExecutionAttemptRecord,
) -> None:
    """Revalidate every retained component against its execution and predecessors."""

    components: dict[str, object | None] = {}
    for evidence in record.completed_stage_evidence:
        stage_id = evidence.stage_id
        component = evidence.component
        if stage_id == STAGE_ORDER[0]:
            expected_role, expected_anchor = _successful_pairing_qualification(execution)
            if (
                record.semantic_identity.raw_pair_member_role != expected_role.value
                or record.semantic_identity.logical_measurement_anchor_eligible
                is not expected_anchor
            ):
                raise MCoreV02ExecutionAttemptValidationError(
                    "validated-execution stage disagrees with the bound roster role"
                )
        elif record.status is ExecutionAttemptStatus.SUCCESS and stage_id != STAGE_ORDER[7]:
            # The final bound-outcome validator below revalidates this complete
            # chain; here we retain and later cross-bind every stage component
            # to the corresponding object in that validated outcome.
            pass
        elif stage_id == STAGE_ORDER[1]:
            bound_execution._validate_pre_event_result_binding(execution, component)
        elif stage_id == STAGE_ORDER[2]:
            pre_result = components.get(STAGE_ORDER[1])
            if type(pre_result) is not queued_network.QueuedNetworkSimulationResult:
                raise MCoreV02ExecutionAttemptValidationError(
                    "analysis-initial evidence is missing its PRE_EVENT predecessor"
                )
            bound_execution._validate_pre_to_analysis_initial_binding(
                execution,
                pre_result,
                component,
            )
        elif stage_id == STAGE_ORDER[3]:
            analysis_initial = components.get(STAGE_ORDER[2])
            if type(analysis_initial) is not bound_execution.AnalysisInitialStateBinding:
                raise MCoreV02ExecutionAttemptValidationError(
                    "ANALYSIS evidence is missing its initial-state predecessor"
                )
            bound_execution._validate_analysis_result_binding(
                execution,
                analysis_initial,
                component,
            )
        elif stage_id == STAGE_ORDER[4]:
            analysis_result = components.get(STAGE_ORDER[3])
            if type(analysis_result) is not queued_network.QueuedNetworkSimulationResult:
                raise MCoreV02ExecutionAttemptValidationError(
                    "cumulative evidence is missing its ANALYSIS predecessor"
                )
            expected = bound_execution.accumulate_m_core_v02_analysis_cumulative_flows(
                execution,
                np.asarray(analysis_result.admitted_rates[:, 0, 0], dtype=np.float64),
                np.asarray(analysis_result.sink_discharge_rates[:, :, 0], dtype=np.float64),
            )
            if (
                type(component) is not bound_execution.AnalysisCumulativeFlowEvidence
                or component.content_sha256 != expected.content_sha256
            ):
                raise MCoreV02ExecutionAttemptValidationError(
                    "retained cumulative evidence disagrees with ANALYSIS"
                )
        elif stage_id == STAGE_ORDER[5]:
            analysis_result = components.get(STAGE_ORDER[3])
            if type(analysis_result) is not queued_network.QueuedNetworkSimulationResult:
                raise MCoreV02ExecutionAttemptValidationError(
                    "diagnostic evidence is missing its ANALYSIS predecessor"
                )
            expected = _construct_interval_diagnostics(execution, analysis_result)
            if _stage_component_identity(
                record.semantic_identity,
                record.attempt_identity,
                stage_id,
                component,
            ) != _stage_component_identity(
                record.semantic_identity,
                record.attempt_identity,
                stage_id,
                expected,
            ):
                raise MCoreV02ExecutionAttemptValidationError(
                    "retained interval diagnostics disagree with ANALYSIS"
                )
        elif stage_id == STAGE_ORDER[6]:
            analysis_result = components.get(STAGE_ORDER[3])
            if type(analysis_result) is not queued_network.QueuedNetworkSimulationResult:
                raise MCoreV02ExecutionAttemptValidationError(
                    "terminal evidence is missing its ANALYSIS predecessor"
                )
            expected = _construct_terminal_boundary(execution, analysis_result)
            if _stage_component_identity(
                record.semantic_identity,
                record.attempt_identity,
                stage_id,
                component,
            ) != _stage_component_identity(
                record.semantic_identity,
                record.attempt_identity,
                stage_id,
                expected,
            ):
                raise MCoreV02ExecutionAttemptValidationError(
                    "retained terminal dry-run disagrees with ANALYSIS"
                )
        elif stage_id == STAGE_ORDER[7]:
            if type(component) is not bound_execution.SoftwareVerificationExecutionOutcome:
                raise TypeError("retained outcome evidence must be exact")
            bound_execution.validate_m_core_v02_software_verification_outcome(
                execution,
                component,
            )
        else:  # pragma: no cover - CompletedStageEvidence rejects this first
            raise AssertionError("unreachable attempt stage")
        components[stage_id] = component

    if record.status is ExecutionAttemptStatus.SUCCESS:
        retained_outcome = components.get(STAGE_ORDER[7])
        if type(retained_outcome) is not bound_execution.SoftwareVerificationExecutionOutcome:
            raise MCoreV02ExecutionAttemptValidationError(
                "successful record lacks retained outcome evidence"
            )
        outcome = record.successful_outcome
        if type(outcome) is not bound_execution.SoftwareVerificationExecutionOutcome:
            raise TypeError("successful record outcome must be exact")
        if (
            retained_outcome.scientific_result_payload_sha256
            != outcome.scientific_result_payload_sha256
            or retained_outcome.attempt_artifact_sha256 != outcome.attempt_artifact_sha256
        ):
            raise MCoreV02ExecutionAttemptValidationError(
                "retained outcome evidence disagrees with successful_outcome"
            )
        expected_components = {
            STAGE_ORDER[1]: outcome.pre_event_result,
            STAGE_ORDER[2]: outcome.analysis_initial_state,
            STAGE_ORDER[3]: outcome.analysis_result,
            STAGE_ORDER[4]: outcome.analysis_cumulative_flow,
            STAGE_ORDER[5]: outcome.analysis_boundary_diagnostics[:-1],
            STAGE_ORDER[6]: outcome.terminal_boundary,
        }
        for stage_id, expected_component in expected_components.items():
            if _stage_component_identity(
                record.semantic_identity,
                record.attempt_identity,
                stage_id,
                components[stage_id],
            ) != _stage_component_identity(
                record.semantic_identity,
                record.attempt_identity,
                stage_id,
                expected_component,
            ):
                raise MCoreV02ExecutionAttemptValidationError(
                    f"retained {stage_id} evidence disagrees with successful outcome"
                )


def _successful_pairing_qualification(
    execution: bound_execution.BoundQueuedMatchedExecution,
) -> tuple[RawPairMemberRole, bool]:
    role_value = execution.raw_pair_member_role
    anchor_eligible = execution.logical_measurement_anchor_eligible
    if type(role_value) is not str:
        raise TypeError("bound raw_pair_member_role must be an exact string")
    try:
        role = RawPairMemberRole(role_value)
    except ValueError as exc:
        raise MCoreV02ExecutionAttemptValidationError(
            "bound execution exposes an unknown raw-pair member role"
        ) from exc
    if role is RawPairMemberRole.INELIGIBLE:
        raise MCoreV02ExecutionAttemptValidationError(
            "a successfully bound execution cannot have the INELIGIBLE member role"
        )
    if type(anchor_eligible) is not bool:
        raise TypeError("bound logical_measurement_anchor_eligible must be an exact bool")
    expected_anchor = role is RawPairMemberRole.REFERENCE_OR_PERTURBED
    if anchor_eligible is not expected_anchor:
        raise MCoreV02ExecutionAttemptValidationError(
            "bound raw-pair member role and logical-measurement anchor disagree"
        )
    return role, anchor_eligible


def _record_artifact_sha256(
    *,
    contract: MCoreV02ExecutionAttemptContract,
    execution: bound_execution.BoundQueuedMatchedExecution,
    status: ExecutionAttemptStatus,
    retry_index: int,
    retry_of_attempt_sha256: str | None,
    retry_parent_record_artifact_sha256: str | None,
    retry_parent_failure_evidence_sha256: str | None,
    retry_parent_status: ExecutionAttemptStatus | None,
    retry_parent_retry_index: int | None,
    completed_stage_ids: tuple[str, ...],
    stage_artifacts: Mapping[str, str],
    scientific_result_payload_sha256: str | None,
    failure_evidence: ExecutionAttemptFailureEvidence | None,
    raw_pair_member_role: RawPairMemberRole,
    logical_measurement_anchor_eligible: bool,
) -> str:
    return _sha256(
        _canonical_bytes(
            _record_payload(
                configuration_sha256=contract.sha256,
                bound_execution_config_sha256=_BOUND_CONFIG_SHA256,
                transitive_upstream_sha256=contract.transitive_upstream_sha256,
                semantic_sha256=execution.semantic_identity.content_sha256,
                attempt_sha256=execution.attempt_identity.content_sha256,
                status=status,
                retry_index=retry_index,
                retry_of_attempt_sha256=retry_of_attempt_sha256,
                retry_parent_record_artifact_sha256=(retry_parent_record_artifact_sha256),
                retry_parent_failure_evidence_sha256=(retry_parent_failure_evidence_sha256),
                retry_parent_status=retry_parent_status,
                retry_parent_retry_index=retry_parent_retry_index,
                completed_stage_ids=completed_stage_ids,
                completed_stage_artifact_sha256_by_id=stage_artifacts,
                scientific_result_payload_sha256=scientific_result_payload_sha256,
                failure_evidence_sha256=(
                    failure_evidence.content_sha256 if failure_evidence is not None else None
                ),
                raw_pair_member_role=raw_pair_member_role,
                logical_measurement_anchor_eligible=(logical_measurement_anchor_eligible),
            )
        )
    )


def _bootstrap_execution_identity(
    execution: object,
) -> bound_execution.BoundQueuedMatchedExecution:
    if type(execution) is not bound_execution.BoundQueuedMatchedExecution:
        raise TypeError("execution must be an exact BoundQueuedMatchedExecution")
    if type(execution.semantic_identity) is not bound_execution.MCoreV02ExecutionSemanticIdentity:
        raise TypeError("execution semantic identity must be exact")
    bound_execution.MCoreV02ExecutionSemanticIdentity.__post_init__(execution.semantic_identity)
    if type(execution.attempt_identity) is not bound_execution.ExecutionAttemptIdentity:
        raise TypeError("execution attempt identity must be exact")
    bound_execution.ExecutionAttemptIdentity.__post_init__(execution.attempt_identity)
    if execution.attempt_identity.semantic_sha256 != execution.semantic_identity.content_sha256:
        raise MCoreV02ExecutionAttemptValidationError(
            "execution attempt identity does not bind its semantic identity"
        )
    return execution


def _retry_binding(
    execution: bound_execution.BoundQueuedMatchedExecution,
    retry_of: BoundExecutionAttemptRecord | None,
) -> tuple[
    int,
    str | None,
    str | None,
    str | None,
    ExecutionAttemptStatus | None,
    int | None,
]:
    if retry_of is None:
        return 0, None, None, None, None, None
    if type(retry_of) is not BoundExecutionAttemptRecord:
        raise TypeError("retry_of must be an exact BoundExecutionAttemptRecord or None")
    BoundExecutionAttemptRecord.__post_init__(retry_of)
    if retry_of.status is not ExecutionAttemptStatus.FAILED:
        raise MCoreV02ExecutionAttemptValidationError("a retry must bind a failed prior attempt")
    if retry_of.semantic_identity.content_sha256 != execution.semantic_identity.content_sha256:
        raise MCoreV02ExecutionAttemptValidationError(
            "retry and prior attempt must share one semantic identity"
        )
    if retry_of.attempt_identity.content_sha256 == execution.attempt_identity.content_sha256:
        raise MCoreV02ExecutionAttemptValidationError("retry requires a distinct attempt identity")
    if retry_of.failure_evidence is None:
        raise MCoreV02ExecutionAttemptValidationError(
            "failed retry parent must retain failure evidence"
        )
    return (
        retry_of.retry_index + 1,
        retry_of.attempt_identity.content_sha256,
        retry_of.attempt_artifact_sha256,
        retry_of.failure_evidence.content_sha256,
        retry_of.status,
        retry_of.retry_index,
    )


def _validate_retry_edge(
    child: BoundExecutionAttemptRecord,
    parent: BoundExecutionAttemptRecord,
) -> None:
    if parent.status is not ExecutionAttemptStatus.FAILED or parent.failure_evidence is None:
        raise MCoreV02ExecutionAttemptValidationError(
            "retry parent must be an independently validated FAILED record"
        )
    if child.semantic_identity.content_sha256 != parent.semantic_identity.content_sha256:
        raise MCoreV02ExecutionAttemptValidationError("retry edge crosses semantic identities")
    if child.attempt_identity.content_sha256 == parent.attempt_identity.content_sha256:
        raise MCoreV02ExecutionAttemptValidationError(
            "retry edge reuses its parent attempt identity"
        )
    expected = (
        parent.attempt_identity.content_sha256,
        parent.attempt_artifact_sha256,
        parent.failure_evidence.content_sha256,
        parent.status,
        parent.retry_index,
    )
    observed = (
        child.retry_of_attempt_sha256,
        child.retry_parent_record_artifact_sha256,
        child.retry_parent_failure_evidence_sha256,
        child.retry_parent_status,
        child.retry_parent_retry_index,
    )
    if observed != expected or child.retry_index != parent.retry_index + 1:
        raise MCoreV02ExecutionAttemptValidationError(
            "retry child does not exactly bind its parent record, failure, status, and index"
        )


def _validate_parent_chain_records(
    execution: bound_execution.BoundQueuedMatchedExecution,
    parent_chain: tuple[BoundExecutionAttemptRecord, ...],
) -> None:
    if type(parent_chain) is not tuple:
        raise TypeError("retry parent chain must be an exact tuple")
    attempt_ids: set[str] = set()
    artifact_ids: set[str] = set()
    for expected_index, parent in enumerate(parent_chain):
        if type(parent) is not BoundExecutionAttemptRecord:
            raise TypeError("retry parent chain members must be exact records")
        parent_execution = replace(execution, attempt_identity=parent.attempt_identity)
        _validate_record_against_execution(parent_execution, parent)
        if parent.status is not ExecutionAttemptStatus.FAILED:
            raise MCoreV02ExecutionAttemptValidationError("every retry ancestor must be FAILED")
        if parent.retry_index != expected_index:
            raise MCoreV02ExecutionAttemptValidationError(
                "retry parent chain must start at index zero and be contiguous"
            )
        attempt_id = parent.attempt_identity.content_sha256
        artifact_id = parent.attempt_artifact_sha256
        if attempt_id in attempt_ids or artifact_id in artifact_ids:
            raise MCoreV02ExecutionAttemptValidationError(
                "retry parent chain contains an ambiguous duplicate identity"
            )
        attempt_ids.add(attempt_id)
        artifact_ids.add(artifact_id)
        if expected_index:
            _validate_retry_edge(parent, parent_chain[expected_index - 1])


def _validate_retry_ancestry_before_execution(
    execution: bound_execution.BoundQueuedMatchedExecution,
    *,
    retry_of: BoundExecutionAttemptRecord | None,
    retry_ancestor_chain: tuple[BoundExecutionAttemptRecord, ...],
) -> None:
    if type(retry_ancestor_chain) is not tuple:
        raise TypeError("retry_ancestor_chain must be an exact tuple")
    if retry_of is None:
        if retry_ancestor_chain:
            raise MCoreV02ExecutionAttemptValidationError(
                "an initial attempt cannot supply retry ancestors"
            )
        return
    full_parent_chain = (*retry_ancestor_chain, retry_of)
    _validate_parent_chain_records(execution, full_parent_chain)
    if len(full_parent_chain) != retry_of.retry_index + 1:
        raise MCoreV02ExecutionAttemptValidationError(
            "retry execution requires the complete persisted parent chain"
        )


def run_m_core_v02_execution_attempt(
    execution: bound_execution.BoundQueuedMatchedExecution,
    *,
    retry_of: BoundExecutionAttemptRecord | None = None,
    retry_ancestor_chain: tuple[BoundExecutionAttemptRecord, ...] = (),
    failure_traceback_sink: Callable[[bytes], None] | None = None,
) -> BoundExecutionAttemptRecord:
    """Run one failure-preserving two-segment software-fixture attempt.

    Exceptions raised during one of the eight declared stages are converted to
    an immutable ``FAILED`` record.  Contract/identity bootstrapping errors are
    fail-closed because no trusted attempt identity exists from which to build
    evidence.  ``BaseException`` subclasses are deliberately not intercepted.

    On model failure, ``failure_traceback_sink`` receives the exact UTF-8 bytes
    bound by the failed record, so a worker can persist them through the artifact
    codec. Sink errors propagate as output-handling failures. The sink is not
    called on success.
    """

    contract = load_m_core_v02_execution_attempt_contract()
    trusted_execution = _bootstrap_execution_identity(execution)
    (
        retry_index,
        retry_of_attempt_sha256,
        retry_parent_record_artifact_sha256,
        retry_parent_failure_evidence_sha256,
        retry_parent_status,
        retry_parent_retry_index,
    ) = _retry_binding(trusted_execution, retry_of)
    _validate_retry_ancestry_before_execution(
        trusted_execution,
        retry_of=retry_of,
        retry_ancestor_chain=retry_ancestor_chain,
    )
    persisted_parent_chain = (*retry_ancestor_chain, retry_of) if retry_of is not None else ()
    completed: list[str] = []
    completed_evidence: list[CompletedStageEvidence] = []
    stage_artifacts: dict[str, str] = {}
    current_stage = STAGE_ORDER[0]

    try:
        validated_execution = _execute_stage(
            current_stage,
            lambda: _validate_execution_and_return(trusted_execution),
        )
        success_pair_member_role, success_anchor_eligible = _successful_pairing_qualification(
            validated_execution
        )
        stage_evidence = _build_completed_stage_evidence(
            trusted_execution,
            stage_id=current_stage,
            component=None,
        )
        stage_artifacts[current_stage] = stage_evidence.artifact_sha256
        completed_evidence.append(stage_evidence)
        completed.append(current_stage)

        current_stage = STAGE_ORDER[1]
        pre_event_result = _execute_stage(
            current_stage,
            lambda: bound_execution.run_m_core_v02_pre_event_software_fixture(trusted_execution),
        )
        stage_evidence = _build_completed_stage_evidence(
            trusted_execution,
            stage_id=current_stage,
            component=pre_event_result,
        )
        stage_artifacts[current_stage] = stage_evidence.artifact_sha256
        completed_evidence.append(stage_evidence)
        completed.append(current_stage)

        current_stage = STAGE_ORDER[2]
        analysis_initial_state = _execute_stage(
            current_stage,
            lambda: bound_execution.bind_m_core_v02_analysis_initial_state(
                trusted_execution, pre_event_result
            ),
        )
        stage_evidence = _build_completed_stage_evidence(
            trusted_execution,
            stage_id=current_stage,
            component=analysis_initial_state,
        )
        stage_artifacts[current_stage] = stage_evidence.artifact_sha256
        completed_evidence.append(stage_evidence)
        completed.append(current_stage)

        current_stage = STAGE_ORDER[3]
        analysis_result = _execute_stage(
            current_stage,
            lambda: bound_execution.run_m_core_v02_analysis_software_fixture(
                trusted_execution, pre_event_result, analysis_initial_state
            ),
        )
        stage_evidence = _build_completed_stage_evidence(
            trusted_execution,
            stage_id=current_stage,
            component=analysis_result,
        )
        stage_artifacts[current_stage] = stage_evidence.artifact_sha256
        completed_evidence.append(stage_evidence)
        completed.append(current_stage)

        current_stage = STAGE_ORDER[4]
        cumulative = _execute_stage(
            current_stage,
            lambda: bound_execution.accumulate_m_core_v02_analysis_cumulative_flows(
                trusted_execution,
                np.asarray(analysis_result.admitted_rates[:, 0, 0], dtype=np.float64),
                np.asarray(analysis_result.sink_discharge_rates[:, :, 0], dtype=np.float64),
            ),
        )
        stage_evidence = _build_completed_stage_evidence(
            trusted_execution,
            stage_id=current_stage,
            component=cumulative,
        )
        stage_artifacts[current_stage] = stage_evidence.artifact_sha256
        completed_evidence.append(stage_evidence)
        completed.append(current_stage)

        current_stage = STAGE_ORDER[5]
        interval_diagnostics = _execute_stage(
            current_stage,
            lambda: _construct_interval_diagnostics(trusted_execution, analysis_result),
        )
        stage_evidence = _build_completed_stage_evidence(
            trusted_execution,
            stage_id=current_stage,
            component=interval_diagnostics,
        )
        stage_artifacts[current_stage] = stage_evidence.artifact_sha256
        completed_evidence.append(stage_evidence)
        completed.append(current_stage)

        current_stage = STAGE_ORDER[6]
        terminal_boundary = _execute_stage(
            current_stage,
            lambda: _construct_terminal_boundary(trusted_execution, analysis_result),
        )
        stage_evidence = _build_completed_stage_evidence(
            trusted_execution,
            stage_id=current_stage,
            component=terminal_boundary,
        )
        stage_artifacts[current_stage] = stage_evidence.artifact_sha256
        completed_evidence.append(stage_evidence)
        completed.append(current_stage)

        current_stage = STAGE_ORDER[7]
        all_diagnostics = (*interval_diagnostics, terminal_boundary.diagnostic)
        outcome = _execute_stage(
            current_stage,
            lambda: bound_execution.assemble_m_core_v02_software_verification_outcome(
                trusted_execution,
                pre_event_result=pre_event_result,
                analysis_initial_state=analysis_initial_state,
                analysis_result=analysis_result,
                analysis_cumulative_flow=cumulative,
                analysis_boundary_diagnostics=all_diagnostics,
                terminal_boundary=terminal_boundary,
            ),
        )
        stage_evidence = _build_completed_stage_evidence(
            trusted_execution,
            stage_id=current_stage,
            component=outcome,
        )
        stage_artifacts[current_stage] = stage_evidence.artifact_sha256
        completed_evidence.append(stage_evidence)
        completed.append(current_stage)
    except Exception as exc:
        completed_tuple = tuple(completed)
        frozen_stage_artifacts = MappingProxyType(dict(stage_artifacts))
        traceback_utf8 = _safe_text(
            traceback.format_exc(), fallback="<traceback unavailable>"
        ).encode("utf-8")
        failure = _build_failure_evidence(
            execution=trusted_execution,
            failed_stage_id=current_stage,
            completed_stage_ids=completed_tuple,
            stage_artifacts=frozen_stage_artifacts,
            exc=exc,
            traceback_utf8=traceback_utf8,
        )
        artifact_sha = _record_artifact_sha256(
            contract=contract,
            execution=trusted_execution,
            status=ExecutionAttemptStatus.FAILED,
            retry_index=retry_index,
            retry_of_attempt_sha256=retry_of_attempt_sha256,
            retry_parent_record_artifact_sha256=(retry_parent_record_artifact_sha256),
            retry_parent_failure_evidence_sha256=(retry_parent_failure_evidence_sha256),
            retry_parent_status=retry_parent_status,
            retry_parent_retry_index=retry_parent_retry_index,
            completed_stage_ids=completed_tuple,
            stage_artifacts=frozen_stage_artifacts,
            scientific_result_payload_sha256=None,
            failure_evidence=failure,
            raw_pair_member_role=RawPairMemberRole.INELIGIBLE,
            logical_measurement_anchor_eligible=False,
        )
        record = BoundExecutionAttemptRecord(
            configuration_sha256=contract.sha256,
            bound_execution_config_sha256=_BOUND_CONFIG_SHA256,
            transitive_upstream_sha256=contract.transitive_upstream_sha256,
            semantic_identity=trusted_execution.semantic_identity,
            attempt_identity=trusted_execution.attempt_identity,
            status=ExecutionAttemptStatus.FAILED,
            retry_index=retry_index,
            retry_of_attempt_sha256=retry_of_attempt_sha256,
            retry_parent_record_artifact_sha256=(retry_parent_record_artifact_sha256),
            retry_parent_failure_evidence_sha256=(retry_parent_failure_evidence_sha256),
            retry_parent_status=retry_parent_status,
            retry_parent_retry_index=retry_parent_retry_index,
            completed_stage_ids=completed_tuple,
            completed_stage_evidence=tuple(completed_evidence),
            completed_stage_artifact_sha256_by_id=frozen_stage_artifacts,
            successful_outcome=None,
            failure_evidence=failure,
            scientific_result_payload_sha256=None,
            attempt_artifact_sha256=artifact_sha,
            raw_pair_member_role=RawPairMemberRole.INELIGIBLE,
            logical_measurement_anchor_eligible=False,
            retry_overwrites_prior_attempt=False,
            execution_scope=SOFTWARE_VERIFICATION_FIXTURE,
            execution_authorized=False,
        )
        if failure_traceback_sink is not None:
            failure_traceback_sink(traceback_utf8)
        return record

    completed_tuple = tuple(completed)
    frozen_stage_artifacts = MappingProxyType(dict(stage_artifacts))
    artifact_sha = _record_artifact_sha256(
        contract=contract,
        execution=trusted_execution,
        status=ExecutionAttemptStatus.SUCCESS,
        retry_index=retry_index,
        retry_of_attempt_sha256=retry_of_attempt_sha256,
        retry_parent_record_artifact_sha256=retry_parent_record_artifact_sha256,
        retry_parent_failure_evidence_sha256=(retry_parent_failure_evidence_sha256),
        retry_parent_status=retry_parent_status,
        retry_parent_retry_index=retry_parent_retry_index,
        completed_stage_ids=completed_tuple,
        stage_artifacts=frozen_stage_artifacts,
        scientific_result_payload_sha256=outcome.scientific_result_payload_sha256,
        failure_evidence=None,
        raw_pair_member_role=success_pair_member_role,
        logical_measurement_anchor_eligible=success_anchor_eligible,
    )
    record = BoundExecutionAttemptRecord(
        configuration_sha256=contract.sha256,
        bound_execution_config_sha256=_BOUND_CONFIG_SHA256,
        transitive_upstream_sha256=contract.transitive_upstream_sha256,
        semantic_identity=trusted_execution.semantic_identity,
        attempt_identity=trusted_execution.attempt_identity,
        status=ExecutionAttemptStatus.SUCCESS,
        retry_index=retry_index,
        retry_of_attempt_sha256=retry_of_attempt_sha256,
        retry_parent_record_artifact_sha256=retry_parent_record_artifact_sha256,
        retry_parent_failure_evidence_sha256=(retry_parent_failure_evidence_sha256),
        retry_parent_status=retry_parent_status,
        retry_parent_retry_index=retry_parent_retry_index,
        completed_stage_ids=completed_tuple,
        completed_stage_evidence=tuple(completed_evidence),
        completed_stage_artifact_sha256_by_id=frozen_stage_artifacts,
        successful_outcome=outcome,
        failure_evidence=None,
        scientific_result_payload_sha256=outcome.scientific_result_payload_sha256,
        attempt_artifact_sha256=artifact_sha,
        raw_pair_member_role=success_pair_member_role,
        logical_measurement_anchor_eligible=success_anchor_eligible,
        retry_overwrites_prior_attempt=False,
        execution_scope=SOFTWARE_VERIFICATION_FIXTURE,
        execution_authorized=False,
    )
    validate_m_core_v02_execution_attempt_record(
        trusted_execution,
        record,
        retry_parent_chain=persisted_parent_chain,
    )
    return record


def _validate_record_against_execution(
    execution: bound_execution.BoundQueuedMatchedExecution,
    record: BoundExecutionAttemptRecord,
) -> None:
    bound_execution.validate_m_core_v02_bound_execution(execution)
    if type(record) is not BoundExecutionAttemptRecord:
        raise TypeError("record must be an exact BoundExecutionAttemptRecord")
    BoundExecutionAttemptRecord.__post_init__(record)
    if (
        record.semantic_identity.content_sha256 != execution.semantic_identity.content_sha256
        or record.attempt_identity.content_sha256 != execution.attempt_identity.content_sha256
    ):
        raise MCoreV02ExecutionAttemptValidationError(
            "attempt record belongs to another bound execution"
        )
    _validate_completed_stage_evidence(execution, record)
    if record.status is ExecutionAttemptStatus.SUCCESS:
        expected_role, expected_anchor = _successful_pairing_qualification(execution)
        if (
            record.raw_pair_member_role is not expected_role
            or record.logical_measurement_anchor_eligible is not expected_anchor
        ):
            raise MCoreV02ExecutionAttemptValidationError(
                "successful record pairing qualification drifted from the bound execution"
            )


def validate_m_core_v02_execution_attempt_record(
    execution: bound_execution.BoundQueuedMatchedExecution,
    record: BoundExecutionAttemptRecord,
    *,
    retry_parent_chain: tuple[BoundExecutionAttemptRecord, ...] = (),
) -> None:
    """Validate a record and, for retries, its complete persisted parent chain."""

    _validate_record_against_execution(execution, record)
    if type(retry_parent_chain) is not tuple:
        raise TypeError("retry_parent_chain must be an exact tuple")
    if record.retry_index == 0:
        if retry_parent_chain:
            raise MCoreV02ExecutionAttemptValidationError(
                "initial attempt cannot have a retry parent chain"
            )
        return
    if len(retry_parent_chain) != record.retry_index:
        raise MCoreV02ExecutionAttemptValidationError(
            "retry validation requires the complete persisted parent chain"
        )
    _validate_parent_chain_records(execution, retry_parent_chain)
    _validate_retry_edge(record, retry_parent_chain[-1])


def qualify_m_core_v02_execution_attempt_for_raw_pairing(
    execution: bound_execution.BoundQueuedMatchedExecution,
    record: BoundExecutionAttemptRecord,
    *,
    retry_parent_chain: tuple[BoundExecutionAttemptRecord, ...] = (),
) -> bound_execution.SoftwareVerificationExecutionOutcome:
    """Return a fully validated bound outcome or reject failed/partial evidence."""

    validate_m_core_v02_execution_attempt_record(
        execution,
        record,
        retry_parent_chain=retry_parent_chain,
    )
    if (
        record.status is not ExecutionAttemptStatus.SUCCESS
        or record.raw_pair_member_role is RawPairMemberRole.INELIGIBLE
        or record.successful_outcome is None
    ):
        raise MCoreV02ExecutionAttemptValidationError(
            "failed or partial attempt is ineligible for raw response pairing"
        )
    return record.successful_outcome


def qualify_m_core_v02_execution_attempt_as_logical_measurement_anchor(
    execution: bound_execution.BoundQueuedMatchedExecution,
    record: BoundExecutionAttemptRecord,
    *,
    retry_parent_chain: tuple[BoundExecutionAttemptRecord, ...] = (),
) -> bound_execution.SoftwareVerificationExecutionOutcome:
    """Return a scheduled logical-measurement anchor; reject support-only outcomes."""

    outcome = qualify_m_core_v02_execution_attempt_for_raw_pairing(
        execution,
        record,
        retry_parent_chain=retry_parent_chain,
    )
    if (
        record.raw_pair_member_role is not RawPairMemberRole.REFERENCE_OR_PERTURBED
        or record.logical_measurement_anchor_eligible is not True
    ):
        raise MCoreV02ExecutionAttemptValidationError(
            "reference-support outcome cannot anchor or generate a logical measurement"
        )
    return outcome


__all__ = [
    "BoundExecutionAttemptRecord",
    "CompletedStageEvidence",
    "ExecutionAttemptFailureClass",
    "ExecutionAttemptFailureEvidence",
    "ExecutionAttemptStatus",
    "M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_PATH",
    "M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_SHA256",
    "M_CORE_V02_EXECUTION_ATTEMPT_STATUS",
    "MCoreV02ExecutionAttemptConfigurationError",
    "MCoreV02ExecutionAttemptContract",
    "MCoreV02ExecutionAttemptValidationError",
    "RawPairMemberRole",
    "SOFTWARE_VERIFICATION_FIXTURE",
    "STAGE_ORDER",
    "load_m_core_v02_execution_attempt_contract",
    "qualify_m_core_v02_execution_attempt_as_logical_measurement_anchor",
    "qualify_m_core_v02_execution_attempt_for_raw_pairing",
    "run_m_core_v02_execution_attempt",
    "validate_m_core_v02_execution_attempt_contract",
    "validate_m_core_v02_execution_attempt_record",
]
