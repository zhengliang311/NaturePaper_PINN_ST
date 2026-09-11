"""Result-neutral M-Core v0.2 outer execution lifecycle contract.

This module contains immutable evidence records and validators only.  It does
not launch a process, contact a host, or execute an urban-road-traffic model.
Formal research execution remains held.  The lifecycle separates a worker's
``SUCCESS``/``FAILED`` model record from an outer ``UNRESOLVED`` infrastructure
failure so an absent result can never be rewritten as a scientific failure.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from dataclasses import fields as dataclass_fields
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Any, ClassVar

from cascade_pinn.mechanisms import m_core_v02_bound_execution as bound_execution

_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_PATH = (
    _REPOSITORY_ROOT / "configs" / "mechanisms" / "m_core_v02_execution_lifecycle.json"
)
M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_SHA256 = (
    "8d1f562d43c723a032b0122c4a4d7b4454b3303ba1bdb7c61aff3207551ccd6c"
)
M_CORE_V02_EXECUTION_LIFECYCLE_STATUS = (
    "RESULT_NEUTRAL_EXECUTION_LIFECYCLE_CONTRACT_FORMAL_EXECUTION_HELD"
)

FORMAL_EXECUTION_AUTHORIZED = False
AUTOMATIC_RETRY_AUTHORIZATION_STATE = "PENDING_EXTERNAL_AUTHENTICATION"
AUTOMATIC_RETRY_AUTHORIZED = False
TRUSTED_AUTHENTICATION_RECEIPT_SCHEMA_AVAILABLE = False
MACHINES_ARE_SCIENTIFIC_SAMPLES = False
RANDOM_SEEDS_ARE_SCIENTIFIC_SAMPLES = False
SCIENTIFIC_SAMPLE_UNIT = "FROZEN_LOGICAL_MEASUREMENT_NOT_MACHINE_OR_RANDOM_SEED"
MAXIMUM_AUTOMATIC_RETRIES = 2
MAXIMUM_ATTEMPTS_PER_CHAIN = 3

ADMISSION_RECEIPT_DIGEST_FIELDS = (
    "execution_scope",
    "semantic_sha256",
    "implementation_id",
    "source_snapshot_id",
    "source_archive_sha256",
    "host_role",
    "runtime_stack_id",
    "runtime_stack_sha256",
    "dependency_closure_manifest_sha256",
    "host_identity_receipt_sha256",
    "thread_environment_id",
    "shard_id",
    "scheduled_repeat_id",
    "admission_id",
    "admission_request_sha256",
)
ADMISSION_RECEIPT_FORBIDDEN_FIELDS = (
    "pre_result_attempt_identity_sha256",
    "attempt_id",
    "host_completion_receipt_sha256",
    "runtime_completion_receipt_sha256",
    "receiver_completion_receipt_sha256",
    "receiver_validation_receipt_sha256",
)
FINAL_MARKER_BINDING_FIELDS = (
    "receiver_validation_receipt_sha256",
    "post_result_completion_evidence_sha256",
    "receiver_complete_event_sha256",
    "complete_lifecycle_record_sha256",
)

_ADMISSION_RECEIPT_FIELDS = (*ADMISSION_RECEIPT_DIGEST_FIELDS, "content_sha256")
_LIFECYCLE_EVENT_FIELDS = (
    "state",
    "event_index",
    "attempt_identity_sha256",
    "previous_event_sha256",
    "evidence_sha256",
    "model_record_status",
    "content_sha256",
)
_POST_RESULT_COMPLETION_EVIDENCE_FIELDS = (
    "attempt_identity_sha256",
    "model_record_artifact_sha256",
    "host_completion_receipt_sha256",
    "runtime_completion_receipt_sha256",
    "receiver_validation_receipt_sha256",
    "content_sha256",
)
_OUTER_UNRESOLVED_EVIDENCE_FIELDS = (
    "attempt_identity_sha256",
    "last_completed_event_sha256",
    "failure_stage",
    "failure_category",
    "failure_evidence_sha256",
    "reported_failure_receipt_sha256",
    "content_sha256",
)
_RETRY_ANCESTOR_BINDING_FIELDS = (
    "retry_index",
    "semantic_sha256",
    "scheduled_repeat_id",
    "attempt_identity_sha256",
    "admission_receipt_sha256",
    "lifecycle_record_sha256",
    "unresolved_failure_evidence_sha256",
    "content_sha256",
)
_LIFECYCLE_RECORD_FIELDS = (
    "configuration_sha256",
    "admission_receipt",
    "attempt_identity",
    "events",
    "disposition",
    "model_failure_category",
    "quarantine_state",
    "completion_evidence",
    "outer_failure_evidence",
    "receiver_persistence_state",
    "receiver_partial_evidence_sha256",
    "retry_index",
    "retry_ancestor_chain",
    "content_sha256",
)

_UPSTREAM_BINDINGS = (
    (
        "configs/mechanisms/m_core_v02_bound_execution.json",
        "6b30d14ba1abed49b486cf329f25334238ba96de1158b48fae52d80094a56bf2",
    ),
    (
        "src/cascade_pinn/mechanisms/m_core_v02_bound_execution.py",
        "efe5ba22b5c987275727e34ee544d32e00478f87a5572654b16eec1311805a86",
    ),
    (
        "configs/mechanisms/m_core_v02_execution_attempt.json",
        "23a0cbf9c18469cc156776013a1848418a5c93be5a192e8f948baada9154fc43",
    ),
    (
        "src/cascade_pinn/mechanisms/m_core_v02_execution_attempt.py",
        "f0a6383887a8de7c6b406613d24379ed4033cc2a6aad15c9bb4a00a6739daae8",
    ),
    (
        "docs/reproducibility/compute_environment_identity_admission_v0.3.md",
        "a885fd1b5dee1f86b01f4c03b61b5eef705b8f62facb1585937b92dccde51056",
    ),
)

_PATH_TYPE = type(Path())
_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_EXACT_MAPPING_TYPES = (dict, _MAPPING_PROXY_TYPE)
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")


class MCoreV02ExecutionLifecycleConfigurationError(ValueError):
    """The byte-bound lifecycle configuration or an upstream binding drifted."""


class MCoreV02ExecutionLifecycleValidationError(ValueError):
    """A lifecycle, transition, or retry evidence object is inconsistent."""


class LifecycleState(StrEnum):
    """Normal state order; ``UNRESOLVED`` is deliberately not in this enum."""

    PLANNED = "PLANNED"
    ADMITTED = "ADMITTED"
    DISPATCHED = "DISPATCHED"
    WORKER_STARTED = "WORKER_STARTED"
    MODEL_RECORD_READY = "MODEL_RECORD_READY"
    RECEIVER_COMPLETE = "RECEIVER_COMPLETE"


class ModelRecordStatus(StrEnum):
    """The only statuses that may be carried by a real model record."""

    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class LifecycleDisposition(StrEnum):
    """Outer attempt disposition, distinct from model-record status."""

    OPEN = "OPEN"
    MODEL_RECORD_READY = "MODEL_RECORD_READY"
    RECEIVER_COMPLETE = "RECEIVER_COMPLETE"
    UNRESOLVED = "UNRESOLVED"


class OuterFailureStage(StrEnum):
    """Outer orchestration boundaries that can end without a model result."""

    LAUNCHER = "LAUNCHER"
    BOOTSTRAP = "BOOTSTRAP"
    TRANSPORT = "TRANSPORT"
    RECEIVER = "RECEIVER"


class FailureCategory(StrEnum):
    """Closed failure taxonomy used by model and outer evidence."""

    TRANSIENT_INFRASTRUCTURE = "TRANSIENT_INFRASTRUCTURE"
    NUMERICAL = "NUMERICAL"
    CONFIGURATION = "CONFIGURATION"
    VALIDATION = "VALIDATION"
    INTERNAL = "INTERNAL"
    SCIENTIFIC = "SCIENTIFIC"


class ReceiverPersistenceState(StrEnum):
    """Receiver durability state; ``PARTIAL`` is never completion."""

    NOT_STARTED = "NOT_STARTED"
    PENDING = "PENDING"
    PARTIAL = "PARTIAL"
    COMPLETE = "COMPLETE"


class QuarantineState(StrEnum):
    """Explicit isolation state for numerical failures."""

    NOT_APPLICABLE = "NOT_APPLICABLE"
    QUARANTINED = "QUARANTINED"


STRICT_STATE_ORDER = tuple(state.value for state in LifecycleState)
MODEL_RECORD_READY_STATUSES = tuple(status.value for status in ModelRecordStatus)
OUTER_FAILURE_STAGES = tuple(stage.value for stage in OuterFailureStage)
FAILURE_CATEGORIES = tuple(category.value for category in FailureCategory)
DISALLOWED_AUTOMATIC_RETRY_CATEGORIES = (
    FailureCategory.NUMERICAL,
    FailureCategory.CONFIGURATION,
    FailureCategory.VALIDATION,
    FailureCategory.INTERNAL,
    FailureCategory.SCIENTIFIC,
)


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


def _optional_hex64(value: object, *, name: str) -> str | None:
    if value is None:
        return None
    return _hex64(value, name=name)


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if not value or unicodedata.normalize("NFC", value) != value:
        raise ValueError(f"{name} must be non-empty and NFC-normalized")
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise ValueError(f"{name} must not contain control characters")
    return value


def _exact_int(value: object, *, name: str, minimum: int = 0, maximum: int | None = None) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact int")
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be at most {maximum}")
    return value


def _exact_enum(value: object, enum_type: type[StrEnum], *, name: str) -> StrEnum:
    if type(value) is not enum_type:
        raise TypeError(f"{name} must be an exact {enum_type.__name__}")
    return value


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    document: dict[str, Any] = {}
    for key, value in pairs:
        if key in document:
            raise MCoreV02ExecutionLifecycleConfigurationError(
                f"duplicate JSON object key: {key!r}"
            )
        document[key] = value
    return document


def _decode_canonical_json(raw: bytes) -> dict[str, Any]:
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "configuration must be BOM-free LF-only UTF-8"
        )
    if not raw.endswith(b"\n") or raw.count(b"\n") != 1:
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "configuration must be one canonical JSON record with one terminal LF"
        )
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "configuration is not valid UTF-8"
        ) from exc
    if unicodedata.normalize("NFC", text) != text:
        raise MCoreV02ExecutionLifecycleConfigurationError("configuration is not NFC-normalized")

    def reject_constant(value: str) -> None:
        raise MCoreV02ExecutionLifecycleConfigurationError(
            f"configuration contains non-finite number {value}"
        )

    try:
        document = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "configuration is not valid JSON"
        ) from exc
    if type(document) is not dict:
        raise MCoreV02ExecutionLifecycleConfigurationError("configuration root must be an object")
    if _canonical_bytes(document) != raw:
        raise MCoreV02ExecutionLifecycleConfigurationError(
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
    if type(value) in _EXACT_MAPPING_TYPES:
        return {key: _thaw_json(item) for key, item in value.items()}  # type: ignore[union-attr]
    if type(value) in (tuple, list):
        return [_thaw_json(item) for item in value]
    return value


def _runtime_config_digest_identity() -> None:
    literal = "8d1f562d43c723a032b0122c4a4d7b4454b3303ba1bdb7c61aff3207551ccd6c"
    if (
        type(M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_SHA256) is not str
        or M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_SHA256 != literal
    ):
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "runtime lifecycle configuration digest identity drifted"
        )


def _canonical_config_path() -> Path:
    _runtime_config_digest_identity()
    if type(_REPOSITORY_ROOT) is not _PATH_TYPE:
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "repository root has a non-exact path type"
        )
    if type(M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_PATH) is not _PATH_TYPE:
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "lifecycle configuration path has a non-exact path type"
        )
    try:
        repository_root = Path(__file__).resolve(strict=True).parents[3]
        declared_root = _REPOSITORY_ROOT.resolve(strict=True)
        expected = (
            repository_root / "configs" / "mechanisms" / "m_core_v02_execution_lifecycle.json"
        ).resolve(strict=True)
        declared = M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_PATH.resolve(strict=True)
    except OSError as exc:
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "canonical lifecycle configuration path cannot be resolved"
        ) from exc
    if (
        declared_root != repository_root
        or declared != expected
        or repository_root not in expected.parents
    ):
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "canonical lifecycle configuration path identity drifted"
        )
    return expected


def _validate_document(document: object) -> Mapping[str, Any]:
    if type(document) is not _MAPPING_PROXY_TYPE:
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "configuration document must be exact frozen mappingproxy evidence"
        )
    frozen = _deep_freeze_json(document, name="configuration")
    if (
        _sha256(_canonical_bytes(_thaw_json(frozen)))
        != M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_SHA256
    ):
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "configuration document content drifted from its byte identity"
        )
    if (
        frozen.get("status") != M_CORE_V02_EXECUTION_LIFECYCLE_STATUS
        or frozen.get("formal_execution_authorized") is not FORMAL_EXECUTION_AUTHORIZED
        or frozen.get("schema_version") != "0.2.0"
    ):
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "lifecycle status, schema, or formal-execution hold drifted"
        )
    claim_boundary = frozen.get("claim_boundary")
    if type(claim_boundary) is not _MAPPING_PROXY_TYPE or any(
        type(value) is not bool or value is not False for value in claim_boundary.values()
    ):
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "claim boundary must remain a closed false-only mapping"
        )
    identity = frozen.get("identity_contract")
    if (
        type(identity) is not _MAPPING_PROXY_TYPE
        or identity.get("admission_precedes_pre_result_identity") is not True
        or identity.get("pre_result_identity_phase") != bound_execution.PRE_RESULT_IDENTITY_PHASE
        or tuple(identity.get("pre_result_identity_digest_fields", ()))
        != bound_execution.PRE_RESULT_ATTEMPT_DIGEST_FIELDS
        or tuple(identity.get("admission_receipt_digest_fields", ()))
        != ADMISSION_RECEIPT_DIGEST_FIELDS
        or tuple(identity.get("admission_receipt_forbidden_fields", ()))
        != ADMISSION_RECEIPT_FORBIDDEN_FIELDS
        or identity.get("completion_evidence_phase") != "POST_RESULT_PRE_FINAL_MARKER"
    ):
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "pre-result/admission/completion identity phases drifted"
        )
    if set(ADMISSION_RECEIPT_DIGEST_FIELDS) & set(ADMISSION_RECEIPT_FORBIDDEN_FIELDS):
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "admission receipt admits a future or post-result identity field"
        )
    lifecycle = frozen.get("lifecycle")
    if (
        type(lifecycle) is not _MAPPING_PROXY_TYPE
        or tuple(lifecycle.get("strict_state_order", ())) != STRICT_STATE_ORDER
        or tuple(lifecycle.get("model_record_ready_statuses", ())) != MODEL_RECORD_READY_STATUSES
        or tuple(lifecycle.get("outer_failure_stages", ())) != OUTER_FAILURE_STAGES
        or lifecycle.get("outer_failure_terminal_state") != LifecycleDisposition.UNRESOLVED.value
    ):
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "strict lifecycle state contract drifted"
        )
    retry = frozen.get("retry_policy")
    if (
        type(retry) is not _MAPPING_PROXY_TYPE
        or retry.get("automatic_retry_authorization_state") != AUTOMATIC_RETRY_AUTHORIZATION_STATE
        or retry.get("automatic_retry_authorized") is not AUTOMATIC_RETRY_AUTHORIZED
        or retry.get("eligible_category") != FailureCategory.TRANSIENT_INFRASTRUCTURE.value
        or retry.get("eligible_terminal_state") != LifecycleDisposition.UNRESOLVED.value
        or tuple(retry.get("disallowed_automatic_retry_categories", ()))
        != tuple(category.value for category in DISALLOWED_AUTOMATIC_RETRY_CATEGORIES)
        or type(retry.get("maximum_automatic_retries")) is not int
        or retry.get("maximum_automatic_retries") != MAXIMUM_AUTOMATIC_RETRIES
        or type(retry.get("maximum_attempts_per_chain")) is not int
        or retry.get("maximum_attempts_per_chain") != MAXIMUM_ATTEMPTS_PER_CHAIN
        or retry.get("distinct_pre_result_identity_per_attempt") is not True
        or retry.get("external_trust_anchor_required") is not True
        or retry.get("full_parent_chain_bound") is not True
        or retry.get("model_record_must_be_absent_for_automatic_retry") is not True
        or retry.get("numerical_failure_quarantined") is not True
        or retry.get("prior_attempts_immutable") is not True
        or retry.get("reported_failure_receipt_is_authentication") is not False
        or retry.get("trusted_authentication_receipt_schema_available")
        is not TRUSTED_AUTHENTICATION_RECEIPT_SCHEMA_AVAILABLE
    ):
        raise MCoreV02ExecutionLifecycleConfigurationError("retry policy drifted")
    receiver = frozen.get("receiver_persistence")
    if (
        type(receiver) is not _MAPPING_PROXY_TYPE
        or tuple(receiver.get("states", ()))
        != tuple(state.value for state in ReceiverPersistenceState)
        or receiver.get("partial_is_complete") is not False
        or receiver.get("complete_requires_receiver_completion_event") is not True
        or receiver.get("completion_marker_written_last") is not True
        or receiver.get("digest_cycle_forbidden") is not True
        or tuple(receiver.get("final_marker_binding_fields", ())) != FINAL_MARKER_BINDING_FIELDS
        or receiver.get("final_marker_binds_complete_lifecycle") is not True
        or receiver.get("final_marker_digest_is_absent_from_lifecycle_record") is not True
        or receiver.get("receiver_validation_receipt_is_final_marker") is not False
        or receiver.get("receiver_validation_receipt_precedes_final_marker") is not True
    ):
        raise MCoreV02ExecutionLifecycleConfigurationError("receiver persistence contract drifted")
    replication = frozen.get("replication_semantics")
    if (
        type(replication) is not _MAPPING_PROXY_TYPE
        or replication.get("machines_are_scientific_samples") is not MACHINES_ARE_SCIENTIFIC_SAMPLES
        or replication.get("random_seeds_are_scientific_samples")
        is not RANDOM_SEEDS_ARE_SCIENTIFIC_SAMPLES
        or replication.get("scientific_sample_unit") != SCIENTIFIC_SAMPLE_UNIT
    ):
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "scientific replication semantics drifted"
        )
    if tuple(frozen.get("failure_categories", ())) != FAILURE_CATEGORIES:
        raise MCoreV02ExecutionLifecycleConfigurationError("failure category order drifted")
    return frozen  # type: ignore[return-value]


def _validate_upstream_files(document: Mapping[str, Any]) -> Mapping[str, str]:
    rows = document.get("upstream_bindings")
    if type(rows) is not tuple or len(rows) != len(_UPSTREAM_BINDINGS):
        raise MCoreV02ExecutionLifecycleConfigurationError("upstream binding shape drifted")
    observed: list[tuple[str, str]] = []
    root = _REPOSITORY_ROOT.resolve(strict=True)
    for index, row in enumerate(rows):
        if type(row) is not _MAPPING_PROXY_TYPE or tuple(row) != ("path", "sha256"):
            raise MCoreV02ExecutionLifecycleConfigurationError(
                f"upstream binding {index} has unknown or reordered fields"
            )
        path = row["path"]
        digest = row["sha256"]
        if type(path) is not str:
            raise MCoreV02ExecutionLifecycleConfigurationError(
                f"upstream binding {index} path must be exact string"
            )
        _hex64(digest, name=f"upstream_binding[{index}].sha256")
        observed.append((path, digest))
    if tuple(observed) != _UPSTREAM_BINDINGS:
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "upstream path or digest identities drifted"
        )
    for path, expected_sha256 in observed:
        try:
            candidate = (_REPOSITORY_ROOT / path).resolve(strict=True)
        except OSError as exc:
            raise MCoreV02ExecutionLifecycleConfigurationError(
                f"upstream dependency {path!r} cannot be resolved"
            ) from exc
        if root not in candidate.parents:
            raise MCoreV02ExecutionLifecycleConfigurationError(
                "upstream dependency escapes the repository root"
            )
        if _sha256(candidate.read_bytes()) != expected_sha256:
            raise MCoreV02ExecutionLifecycleConfigurationError(
                f"upstream byte identity drifted for {path!r}"
            )
    expected_bound_config = (_REPOSITORY_ROOT / _UPSTREAM_BINDINGS[0][0]).resolve(strict=True)
    if (
        bound_execution.M_CORE_V02_BOUND_EXECUTION_CONFIG_PATH.resolve(strict=True)
        != expected_bound_config
        or bound_execution.M_CORE_V02_BOUND_EXECUTION_CONFIG_SHA256 != _UPSTREAM_BINDINGS[0][1]
        or bound_execution.PRE_RESULT_IDENTITY_PHASE != "PRE_RESULT"
        or bound_execution.PRE_RESULT_ATTEMPT_DIGEST_FIELDS
        != tuple(document["identity_contract"]["pre_result_identity_digest_fields"])
    ):
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "upstream PRE_RESULT runtime identity drifted"
        )
    bound_contract = bound_execution.load_m_core_v02_bound_execution_contract()
    if bound_contract.sha256 != _UPSTREAM_BINDINGS[0][1]:
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "upstream bound-execution public contract drifted"
        )
    return MappingProxyType(dict(observed))


@dataclass(frozen=True, slots=True)
class MCoreV02ExecutionLifecycleContract:
    path: Path
    sha256: str
    document: Mapping[str, Any]
    upstream_sha256: Mapping[str, str]

    def __post_init__(self) -> None:
        canonical = _canonical_config_path()
        if type(self.path) is not _PATH_TYPE or self.path.resolve(strict=True) != canonical:
            raise MCoreV02ExecutionLifecycleConfigurationError(
                "contract path is not the canonical repository-owned path"
            )
        if (
            _hex64(self.sha256, name="contract.sha256")
            != M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_SHA256
        ):
            raise MCoreV02ExecutionLifecycleConfigurationError("contract SHA-256 drifted")
        frozen = _validate_document(self.document)
        expected_upstream = _validate_upstream_files(frozen)
        if type(self.upstream_sha256) not in _EXACT_MAPPING_TYPES:
            raise TypeError("contract.upstream_sha256 must be exact dict or mappingproxy")
        supplied_items = tuple(self.upstream_sha256.items())
        if supplied_items != tuple(expected_upstream.items()):
            raise MCoreV02ExecutionLifecycleConfigurationError(
                "contract upstream digest mapping drifted"
            )
        for path, digest in supplied_items:
            _identifier(path, name="contract.upstream_sha256.path")
            _hex64(digest, name=f"contract.upstream_sha256[{path!r}]")
        object.__setattr__(self, "path", canonical)
        object.__setattr__(self, "document", frozen)
        object.__setattr__(self, "upstream_sha256", MappingProxyType(dict(supplied_items)))


def load_m_core_v02_execution_lifecycle_contract(
    config_path: Path = M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_PATH,
) -> MCoreV02ExecutionLifecycleContract:
    """Load the sole canonical lifecycle contract and recheck all upstream bytes."""

    canonical = _canonical_config_path()
    if type(config_path) is not _PATH_TYPE:
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "config_path must be an exact platform Path"
        )
    try:
        supplied = config_path.resolve(strict=True)
    except OSError as exc:
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "lifecycle configuration path cannot be resolved"
        ) from exc
    if supplied != canonical:
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "only the canonical lifecycle configuration path is accepted"
        )
    raw = canonical.read_bytes()
    digest = _sha256(raw)
    if digest != M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_SHA256:
        raise MCoreV02ExecutionLifecycleConfigurationError(
            "lifecycle configuration byte identity drifted"
        )
    document = _deep_freeze_json(_decode_canonical_json(raw), name="configuration")
    if type(document) is not _MAPPING_PROXY_TYPE:
        raise AssertionError("deep-freezing a JSON object must produce mappingproxy")
    upstream = _validate_upstream_files(document)
    return MCoreV02ExecutionLifecycleContract(canonical, digest, document, upstream)


def validate_m_core_v02_execution_lifecycle_contract(contract: object) -> None:
    if type(contract) is not MCoreV02ExecutionLifecycleContract:
        raise TypeError("contract must be an exact MCoreV02ExecutionLifecycleContract")
    MCoreV02ExecutionLifecycleContract.__post_init__(contract)


@dataclass(frozen=True, slots=True)
class AdmissionReceipt:
    """Admission evidence constructed before any PRE_RESULT attempt identity."""

    digest_fields: ClassVar[tuple[str, ...]] = ADMISSION_RECEIPT_DIGEST_FIELDS
    execution_scope: str
    semantic_sha256: str
    implementation_id: str
    source_snapshot_id: str
    source_archive_sha256: str
    host_role: str
    runtime_stack_id: str
    runtime_stack_sha256: str
    dependency_closure_manifest_sha256: str
    host_identity_receipt_sha256: str
    thread_environment_id: str
    shard_id: str
    scheduled_repeat_id: str
    admission_id: str
    admission_request_sha256: str
    content_sha256: str

    def __post_init__(self) -> None:
        if tuple(field.name for field in dataclass_fields(type(self))) != (
            _ADMISSION_RECEIPT_FIELDS
        ):
            raise TypeError("admission receipt admits an unknown or future identity field")
        if type(self).digest_fields != ADMISSION_RECEIPT_DIGEST_FIELDS:
            raise TypeError("admission receipt digest field identity drifted")
        if set(type(self).digest_fields) & set(ADMISSION_RECEIPT_FORBIDDEN_FIELDS):
            raise TypeError("admission receipt binds a future or post-result identity")
        if _identifier(self.execution_scope, name="admission.execution_scope") != (
            bound_execution.SOFTWARE_VERIFICATION_FIXTURE
        ):
            raise bound_execution.MCoreV02FormalExecutionHeld(
                "formal research execution remains held for lifecycle admission"
            )
        for field_name in (
            "implementation_id",
            "source_snapshot_id",
            "host_role",
            "runtime_stack_id",
            "thread_environment_id",
            "shard_id",
            "scheduled_repeat_id",
            "admission_id",
        ):
            _identifier(getattr(self, field_name), name=f"admission.{field_name}")
        for field_name in (
            "semantic_sha256",
            "source_archive_sha256",
            "runtime_stack_sha256",
            "dependency_closure_manifest_sha256",
            "host_identity_receipt_sha256",
            "admission_request_sha256",
            "content_sha256",
        ):
            _hex64(getattr(self, field_name), name=f"admission.{field_name}")
        if self.content_sha256 != _sha256(_canonical_bytes(_admission_payload(self))):
            raise MCoreV02ExecutionLifecycleValidationError(
                "admission receipt content digest drifted"
            )


def _admission_payload(receipt: AdmissionReceipt) -> dict[str, str]:
    payload = {
        field_name: getattr(receipt, field_name) for field_name in ADMISSION_RECEIPT_DIGEST_FIELDS
    }
    if tuple(payload) != ADMISSION_RECEIPT_DIGEST_FIELDS:
        raise TypeError("admission payload field order drifted")
    return payload


def construct_m_core_v02_admission_receipt(
    *,
    execution_scope: str,
    semantic_sha256: str,
    implementation_id: str,
    source_snapshot_id: str,
    source_archive_sha256: str,
    host_role: str,
    runtime_stack_id: str,
    runtime_stack_sha256: str,
    dependency_closure_manifest_sha256: str,
    host_identity_receipt_sha256: str,
    thread_environment_id: str,
    shard_id: str,
    scheduled_repeat_id: str,
    admission_id: str,
    admission_request_sha256: str,
) -> AdmissionReceipt:
    """Construct pre-identity admission evidence without launching any work."""

    values = {
        "execution_scope": execution_scope,
        "semantic_sha256": semantic_sha256,
        "implementation_id": implementation_id,
        "source_snapshot_id": source_snapshot_id,
        "source_archive_sha256": source_archive_sha256,
        "host_role": host_role,
        "runtime_stack_id": runtime_stack_id,
        "runtime_stack_sha256": runtime_stack_sha256,
        "dependency_closure_manifest_sha256": dependency_closure_manifest_sha256,
        "host_identity_receipt_sha256": host_identity_receipt_sha256,
        "thread_environment_id": thread_environment_id,
        "shard_id": shard_id,
        "scheduled_repeat_id": scheduled_repeat_id,
        "admission_id": admission_id,
        "admission_request_sha256": admission_request_sha256,
    }
    return AdmissionReceipt(
        **values,
        content_sha256=_sha256(_canonical_bytes(values)),
    )


def validate_m_core_v02_admission_receipt(receipt: object) -> None:
    if type(receipt) is not AdmissionReceipt:
        raise TypeError("receipt must be an exact AdmissionReceipt")
    AdmissionReceipt.__post_init__(receipt)


def _validate_identity_against_admission(
    identity: object,
    admission: AdmissionReceipt,
) -> bound_execution.ExecutionAttemptIdentity:
    if type(identity) is not bound_execution.ExecutionAttemptIdentity:
        raise TypeError("attempt_identity must be an exact ExecutionAttemptIdentity")
    bound_execution.ExecutionAttemptIdentity.__post_init__(identity)
    validate_m_core_v02_admission_receipt(admission)
    if tuple(field.name for field in dataclass_fields(type(identity))) != (
        *bound_execution.PRE_RESULT_ATTEMPT_DIGEST_FIELDS,
        "content_sha256",
    ):
        raise TypeError("attempt identity is not the closed PRE_RESULT schema")
    for forbidden in ADMISSION_RECEIPT_FORBIDDEN_FIELDS[2:]:
        if hasattr(identity, forbidden):
            raise TypeError("PRE_RESULT attempt identity contains post-result completion evidence")
    shared_fields = (
        "execution_scope",
        "semantic_sha256",
        "implementation_id",
        "source_snapshot_id",
        "source_archive_sha256",
        "host_role",
        "runtime_stack_id",
        "runtime_stack_sha256",
        "dependency_closure_manifest_sha256",
        "host_identity_receipt_sha256",
        "thread_environment_id",
        "shard_id",
        "scheduled_repeat_id",
    )
    if any(getattr(identity, field) != getattr(admission, field) for field in shared_fields):
        raise MCoreV02ExecutionLifecycleValidationError(
            "PRE_RESULT attempt identity disagrees with prior admission evidence"
        )
    if identity.admission_receipt_sha256 != admission.content_sha256:
        raise MCoreV02ExecutionLifecycleValidationError(
            "PRE_RESULT attempt identity does not bind the prior admission receipt"
        )
    return identity


@dataclass(frozen=True, slots=True)
class LifecycleEvent:
    state: LifecycleState
    event_index: int
    attempt_identity_sha256: str
    previous_event_sha256: str | None
    evidence_sha256: str
    model_record_status: ModelRecordStatus | None
    content_sha256: str

    def __post_init__(self) -> None:
        if tuple(field.name for field in dataclass_fields(type(self))) != _LIFECYCLE_EVENT_FIELDS:
            raise TypeError("lifecycle event schema fields drifted")
        _exact_enum(self.state, LifecycleState, name="event.state")
        _exact_int(self.event_index, name="event.event_index")
        expected_index = tuple(LifecycleState).index(self.state)
        if self.event_index != expected_index:
            raise MCoreV02ExecutionLifecycleValidationError(
                "lifecycle event state and strict-prefix index disagree"
            )
        _hex64(self.attempt_identity_sha256, name="event.attempt_identity_sha256")
        _optional_hex64(self.previous_event_sha256, name="event.previous_event_sha256")
        _hex64(self.evidence_sha256, name="event.evidence_sha256")
        _hex64(self.content_sha256, name="event.content_sha256")
        if self.state is LifecycleState.MODEL_RECORD_READY:
            _exact_enum(
                self.model_record_status,
                ModelRecordStatus,
                name="event.model_record_status",
            )
        elif self.model_record_status is not None:
            raise MCoreV02ExecutionLifecycleValidationError(
                "only MODEL_RECORD_READY may carry SUCCESS or FAILED"
            )
        if self.event_index == 0 and self.previous_event_sha256 is not None:
            raise MCoreV02ExecutionLifecycleValidationError(
                "first lifecycle event must not bind a predecessor"
            )
        if self.event_index > 0 and self.previous_event_sha256 is None:
            raise MCoreV02ExecutionLifecycleValidationError(
                "non-first lifecycle event must bind its predecessor"
            )
        if self.content_sha256 != _sha256(_canonical_bytes(_event_payload(self))):
            raise MCoreV02ExecutionLifecycleValidationError(
                "lifecycle event content digest drifted"
            )


def _event_payload(event: LifecycleEvent) -> dict[str, object]:
    return {
        "attempt_identity_sha256": event.attempt_identity_sha256,
        "event_index": event.event_index,
        "evidence_sha256": event.evidence_sha256,
        "model_record_status": (
            None if event.model_record_status is None else event.model_record_status.value
        ),
        "previous_event_sha256": event.previous_event_sha256,
        "state": event.state.value,
    }


def construct_m_core_v02_lifecycle_event(
    attempt_identity: bound_execution.ExecutionAttemptIdentity,
    *,
    state: LifecycleState,
    evidence_sha256: str,
    previous_event: LifecycleEvent | None = None,
    model_record_status: ModelRecordStatus | None = None,
) -> LifecycleEvent:
    """Append one validated normal-state event to an in-memory evidence chain."""

    if type(attempt_identity) is not bound_execution.ExecutionAttemptIdentity:
        raise TypeError("attempt_identity must be an exact ExecutionAttemptIdentity")
    bound_execution.ExecutionAttemptIdentity.__post_init__(attempt_identity)
    _exact_enum(state, LifecycleState, name="state")
    _hex64(evidence_sha256, name="evidence_sha256")
    if state is LifecycleState.MODEL_RECORD_READY:
        _exact_enum(
            model_record_status,
            ModelRecordStatus,
            name="model_record_status",
        )
    elif model_record_status is not None:
        raise MCoreV02ExecutionLifecycleValidationError(
            "only MODEL_RECORD_READY may carry SUCCESS or FAILED"
        )
    if previous_event is None:
        event_index = 0
        previous_sha256 = None
        if state is not LifecycleState.PLANNED:
            raise MCoreV02ExecutionLifecycleValidationError("first lifecycle event must be PLANNED")
    else:
        if type(previous_event) is not LifecycleEvent:
            raise TypeError("previous_event must be an exact LifecycleEvent or None")
        LifecycleEvent.__post_init__(previous_event)
        if previous_event.attempt_identity_sha256 != attempt_identity.content_sha256:
            raise MCoreV02ExecutionLifecycleValidationError(
                "event predecessor belongs to another attempt"
            )
        event_index = previous_event.event_index + 1
        if event_index >= len(LifecycleState) or state is not tuple(LifecycleState)[event_index]:
            raise MCoreV02ExecutionLifecycleValidationError(
                "lifecycle event must advance by exactly one strict state"
            )
        previous_sha256 = previous_event.content_sha256
    provisional = {
        "attempt_identity_sha256": attempt_identity.content_sha256,
        "event_index": event_index,
        "evidence_sha256": evidence_sha256,
        "model_record_status": None if model_record_status is None else model_record_status.value,
        "previous_event_sha256": previous_sha256,
        "state": state.value,
    }
    return LifecycleEvent(
        state=state,
        event_index=event_index,
        attempt_identity_sha256=attempt_identity.content_sha256,
        previous_event_sha256=previous_sha256,
        evidence_sha256=evidence_sha256,
        model_record_status=model_record_status,
        content_sha256=_sha256(_canonical_bytes(provisional)),
    )


def validate_m_core_v02_lifecycle_event(
    event: object,
    *,
    predecessor_chain: tuple[LifecycleEvent, ...] = (),
) -> None:
    """Validate one event only with its complete strict predecessor chain."""

    if type(event) is not LifecycleEvent:
        raise TypeError("event must be an exact LifecycleEvent")
    if type(predecessor_chain) is not tuple:
        raise TypeError("predecessor_chain must be an exact tuple")
    LifecycleEvent.__post_init__(event)
    if len(predecessor_chain) != event.event_index:
        raise MCoreV02ExecutionLifecycleValidationError(
            "standalone event validation requires the complete predecessor chain"
        )
    chain = (*predecessor_chain, event)
    attempt_sha256 = event.attempt_identity_sha256
    previous: LifecycleEvent | None = None
    for index, item in enumerate(chain):
        if type(item) is not LifecycleEvent:
            raise TypeError(f"predecessor_chain[{index}] must be an exact LifecycleEvent")
        LifecycleEvent.__post_init__(item)
        if item.state is not tuple(LifecycleState)[index] or item.event_index != index:
            raise MCoreV02ExecutionLifecycleValidationError(
                "standalone event chain is not the complete strict state prefix"
            )
        if item.attempt_identity_sha256 != attempt_sha256:
            raise MCoreV02ExecutionLifecycleValidationError(
                "standalone event predecessor belongs to another attempt"
            )
        expected_previous = None if previous is None else previous.content_sha256
        if item.previous_event_sha256 != expected_previous:
            raise MCoreV02ExecutionLifecycleValidationError(
                "standalone event predecessor digest chain is broken"
            )
        previous = item


@dataclass(frozen=True, slots=True)
class PostResultCompletionEvidence:
    phase: ClassVar[str] = "POST_RESULT_PRE_FINAL_MARKER"
    attempt_identity_sha256: str
    model_record_artifact_sha256: str
    host_completion_receipt_sha256: str
    runtime_completion_receipt_sha256: str
    receiver_validation_receipt_sha256: str
    content_sha256: str

    def __post_init__(self) -> None:
        if tuple(field.name for field in dataclass_fields(type(self))) != (
            _POST_RESULT_COMPLETION_EVIDENCE_FIELDS
        ):
            raise TypeError("completion evidence admits a final-marker back-reference")
        if type(self).phase != "POST_RESULT_PRE_FINAL_MARKER":
            raise TypeError("completion evidence phase must remain POST_RESULT_PRE_FINAL_MARKER")
        for field_name in (
            "attempt_identity_sha256",
            "model_record_artifact_sha256",
            "host_completion_receipt_sha256",
            "runtime_completion_receipt_sha256",
            "receiver_validation_receipt_sha256",
            "content_sha256",
        ):
            _hex64(getattr(self, field_name), name=f"completion.{field_name}")
        if self.content_sha256 != _sha256(_canonical_bytes(_completion_payload(self))):
            raise MCoreV02ExecutionLifecycleValidationError(
                "post-result completion evidence content digest drifted"
            )


def _completion_payload(completion: PostResultCompletionEvidence) -> dict[str, str]:
    return {
        "attempt_identity_sha256": completion.attempt_identity_sha256,
        "host_completion_receipt_sha256": completion.host_completion_receipt_sha256,
        "model_record_artifact_sha256": completion.model_record_artifact_sha256,
        "receiver_validation_receipt_sha256": completion.receiver_validation_receipt_sha256,
        "runtime_completion_receipt_sha256": completion.runtime_completion_receipt_sha256,
    }


def construct_m_core_v02_post_result_completion_evidence(
    attempt_identity: bound_execution.ExecutionAttemptIdentity,
    model_record_event: LifecycleEvent,
    *,
    event_predecessor_chain: tuple[LifecycleEvent, ...],
    host_completion_receipt_sha256: str,
    runtime_completion_receipt_sha256: str,
    receiver_validation_receipt_sha256: str,
) -> PostResultCompletionEvidence:
    if type(attempt_identity) is not bound_execution.ExecutionAttemptIdentity:
        raise TypeError("attempt_identity must be an exact ExecutionAttemptIdentity")
    bound_execution.ExecutionAttemptIdentity.__post_init__(attempt_identity)
    if type(model_record_event) is not LifecycleEvent:
        raise TypeError("model_record_event must be an exact LifecycleEvent")
    validate_m_core_v02_lifecycle_event(
        model_record_event,
        predecessor_chain=event_predecessor_chain,
    )
    if (
        model_record_event.state is not LifecycleState.MODEL_RECORD_READY
        or model_record_event.attempt_identity_sha256 != attempt_identity.content_sha256
    ):
        raise MCoreV02ExecutionLifecycleValidationError(
            "completion evidence requires the same attempt's MODEL_RECORD_READY event"
        )
    values = {
        "attempt_identity_sha256": attempt_identity.content_sha256,
        "host_completion_receipt_sha256": host_completion_receipt_sha256,
        "model_record_artifact_sha256": model_record_event.evidence_sha256,
        "receiver_validation_receipt_sha256": receiver_validation_receipt_sha256,
        "runtime_completion_receipt_sha256": runtime_completion_receipt_sha256,
    }
    return PostResultCompletionEvidence(
        attempt_identity_sha256=attempt_identity.content_sha256,
        model_record_artifact_sha256=model_record_event.evidence_sha256,
        host_completion_receipt_sha256=host_completion_receipt_sha256,
        runtime_completion_receipt_sha256=runtime_completion_receipt_sha256,
        receiver_validation_receipt_sha256=receiver_validation_receipt_sha256,
        content_sha256=_sha256(_canonical_bytes(values)),
    )


def validate_m_core_v02_post_result_completion_evidence(evidence: object) -> None:
    if type(evidence) is not PostResultCompletionEvidence:
        raise TypeError("evidence must be exact PostResultCompletionEvidence")
    PostResultCompletionEvidence.__post_init__(evidence)


@dataclass(frozen=True, slots=True)
class OuterUnresolvedEvidence:
    terminal_state: ClassVar[LifecycleDisposition] = LifecycleDisposition.UNRESOLVED
    attempt_identity_sha256: str
    last_completed_event_sha256: str
    failure_stage: OuterFailureStage
    failure_category: FailureCategory
    failure_evidence_sha256: str
    reported_failure_receipt_sha256: str
    content_sha256: str

    def __post_init__(self) -> None:
        if tuple(field.name for field in dataclass_fields(type(self))) != (
            _OUTER_UNRESOLVED_EVIDENCE_FIELDS
        ):
            raise TypeError("outer unresolved evidence schema fields drifted")
        if type(type(self).terminal_state) is not LifecycleDisposition or (
            type(self).terminal_state is not LifecycleDisposition.UNRESOLVED
        ):
            raise TypeError("outer failure terminal state must remain UNRESOLVED")
        _exact_enum(self.failure_stage, OuterFailureStage, name="outer_failure.failure_stage")
        _exact_enum(
            self.failure_category,
            FailureCategory,
            name="outer_failure.failure_category",
        )
        if self.failure_category in (FailureCategory.NUMERICAL, FailureCategory.SCIENTIFIC):
            raise MCoreV02ExecutionLifecycleValidationError(
                "numerical or scientific failures require a FAILED model record, not UNRESOLVED"
            )
        for field_name in (
            "attempt_identity_sha256",
            "last_completed_event_sha256",
            "failure_evidence_sha256",
            "reported_failure_receipt_sha256",
            "content_sha256",
        ):
            _hex64(getattr(self, field_name), name=f"outer_failure.{field_name}")
        if self.content_sha256 != _sha256(_canonical_bytes(_outer_failure_payload(self))):
            raise MCoreV02ExecutionLifecycleValidationError(
                "outer UNRESOLVED evidence content digest drifted"
            )


def _outer_failure_payload(evidence: OuterUnresolvedEvidence) -> dict[str, str]:
    return {
        "attempt_identity_sha256": evidence.attempt_identity_sha256,
        "failure_category": evidence.failure_category.value,
        "failure_evidence_sha256": evidence.failure_evidence_sha256,
        "failure_stage": evidence.failure_stage.value,
        "last_completed_event_sha256": evidence.last_completed_event_sha256,
        "reported_failure_receipt_sha256": evidence.reported_failure_receipt_sha256,
    }


def construct_m_core_v02_outer_unresolved_evidence(
    attempt_identity: bound_execution.ExecutionAttemptIdentity,
    last_completed_event: LifecycleEvent,
    *,
    event_predecessor_chain: tuple[LifecycleEvent, ...],
    failure_stage: OuterFailureStage,
    failure_category: FailureCategory,
    failure_evidence_sha256: str,
    reported_failure_receipt_sha256: str,
) -> OuterUnresolvedEvidence:
    if type(attempt_identity) is not bound_execution.ExecutionAttemptIdentity:
        raise TypeError("attempt_identity must be an exact ExecutionAttemptIdentity")
    bound_execution.ExecutionAttemptIdentity.__post_init__(attempt_identity)
    if type(last_completed_event) is not LifecycleEvent:
        raise TypeError("last_completed_event must be an exact LifecycleEvent")
    validate_m_core_v02_lifecycle_event(
        last_completed_event,
        predecessor_chain=event_predecessor_chain,
    )
    if last_completed_event.attempt_identity_sha256 != attempt_identity.content_sha256:
        raise MCoreV02ExecutionLifecycleValidationError(
            "outer failure event belongs to another attempt"
        )
    _exact_enum(failure_stage, OuterFailureStage, name="failure_stage")
    _exact_enum(failure_category, FailureCategory, name="failure_category")
    values = {
        "attempt_identity_sha256": attempt_identity.content_sha256,
        "failure_category": failure_category.value,
        "failure_evidence_sha256": failure_evidence_sha256,
        "failure_stage": failure_stage.value,
        "last_completed_event_sha256": last_completed_event.content_sha256,
        "reported_failure_receipt_sha256": reported_failure_receipt_sha256,
    }
    return OuterUnresolvedEvidence(
        attempt_identity_sha256=attempt_identity.content_sha256,
        last_completed_event_sha256=last_completed_event.content_sha256,
        failure_stage=failure_stage,
        failure_category=failure_category,
        failure_evidence_sha256=failure_evidence_sha256,
        reported_failure_receipt_sha256=reported_failure_receipt_sha256,
        content_sha256=_sha256(_canonical_bytes(values)),
    )


def validate_m_core_v02_outer_unresolved_evidence(evidence: object) -> None:
    if type(evidence) is not OuterUnresolvedEvidence:
        raise TypeError("evidence must be exact OuterUnresolvedEvidence")
    OuterUnresolvedEvidence.__post_init__(evidence)


@dataclass(frozen=True, slots=True)
class RetryAncestorBinding:
    retry_index: int
    semantic_sha256: str
    scheduled_repeat_id: str
    attempt_identity_sha256: str
    admission_receipt_sha256: str
    lifecycle_record_sha256: str
    unresolved_failure_evidence_sha256: str
    content_sha256: str

    def __post_init__(self) -> None:
        if tuple(field.name for field in dataclass_fields(type(self))) != (
            _RETRY_ANCESTOR_BINDING_FIELDS
        ):
            raise TypeError("retry ancestor binding schema fields drifted")
        _exact_int(
            self.retry_index,
            name="retry_binding.retry_index",
            maximum=MAXIMUM_AUTOMATIC_RETRIES - 1,
        )
        _identifier(self.scheduled_repeat_id, name="retry_binding.scheduled_repeat_id")
        for field_name in (
            "semantic_sha256",
            "attempt_identity_sha256",
            "admission_receipt_sha256",
            "lifecycle_record_sha256",
            "unresolved_failure_evidence_sha256",
            "content_sha256",
        ):
            _hex64(getattr(self, field_name), name=f"retry_binding.{field_name}")
        if self.content_sha256 != _sha256(_canonical_bytes(_retry_binding_payload(self))):
            raise MCoreV02ExecutionLifecycleValidationError(
                "retry ancestor binding content digest drifted"
            )


def _retry_binding_payload(binding: RetryAncestorBinding) -> dict[str, object]:
    return {
        "admission_receipt_sha256": binding.admission_receipt_sha256,
        "attempt_identity_sha256": binding.attempt_identity_sha256,
        "lifecycle_record_sha256": binding.lifecycle_record_sha256,
        "retry_index": binding.retry_index,
        "scheduled_repeat_id": binding.scheduled_repeat_id,
        "semantic_sha256": binding.semantic_sha256,
        "unresolved_failure_evidence_sha256": (binding.unresolved_failure_evidence_sha256),
    }


@dataclass(frozen=True, slots=True)
class MCoreV02ExecutionLifecycleRecord:
    configuration_sha256: str
    admission_receipt: AdmissionReceipt
    attempt_identity: bound_execution.ExecutionAttemptIdentity
    events: tuple[LifecycleEvent, ...]
    disposition: LifecycleDisposition
    model_failure_category: FailureCategory | None
    quarantine_state: QuarantineState
    completion_evidence: PostResultCompletionEvidence | None
    outer_failure_evidence: OuterUnresolvedEvidence | None
    receiver_persistence_state: ReceiverPersistenceState
    receiver_partial_evidence_sha256: str | None
    retry_index: int
    retry_ancestor_chain: tuple[RetryAncestorBinding, ...]
    content_sha256: str

    def __post_init__(self) -> None:
        _validate_lifecycle_record_local(self)


def _validate_events(record: MCoreV02ExecutionLifecycleRecord) -> LifecycleEvent:
    if type(record.events) is not tuple or len(record.events) < 2:
        raise MCoreV02ExecutionLifecycleValidationError(
            "lifecycle record must retain PLANNED and ADMITTED"
        )
    if len(record.events) > len(LifecycleState):
        raise MCoreV02ExecutionLifecycleValidationError(
            "lifecycle event sequence exceeds the strict state order"
        )
    expected_states = tuple(LifecycleState)[: len(record.events)]
    observed_states: list[LifecycleState] = []
    previous: LifecycleEvent | None = None
    for index, event in enumerate(record.events):
        if type(event) is not LifecycleEvent:
            raise TypeError(f"events[{index}] must be an exact LifecycleEvent")
        LifecycleEvent.__post_init__(event)
        observed_states.append(event.state)
        if event.event_index != index:
            raise MCoreV02ExecutionLifecycleValidationError(
                "lifecycle event index skips, repeats, or regresses"
            )
        if event.attempt_identity_sha256 != record.attempt_identity.content_sha256:
            raise MCoreV02ExecutionLifecycleValidationError(
                "lifecycle event belongs to another PRE_RESULT attempt"
            )
        expected_previous = None if previous is None else previous.content_sha256
        if event.previous_event_sha256 != expected_previous:
            raise MCoreV02ExecutionLifecycleValidationError(
                "lifecycle event predecessor chain is broken"
            )
        previous = event
    if tuple(observed_states) != expected_states:
        raise MCoreV02ExecutionLifecycleValidationError(
            "lifecycle transitions must follow the strict state prefix without skips or rollback"
        )
    if record.events[1].evidence_sha256 != record.admission_receipt.content_sha256:
        raise MCoreV02ExecutionLifecycleValidationError(
            "ADMITTED event does not bind the pre-identity admission receipt"
        )
    return record.events[-1]


def _validate_model_evidence(record: MCoreV02ExecutionLifecycleRecord) -> LifecycleEvent | None:
    model_event = record.events[4] if len(record.events) >= 5 else None
    if model_event is None:
        if record.model_failure_category is not None:
            raise MCoreV02ExecutionLifecycleValidationError(
                "outer UNRESOLVED or open record cannot fabricate a model failure category"
            )
        if record.quarantine_state is not QuarantineState.NOT_APPLICABLE:
            raise MCoreV02ExecutionLifecycleValidationError(
                "quarantine cannot exist before a FAILED numerical model record"
            )
        return None
    if model_event.state is not LifecycleState.MODEL_RECORD_READY:
        raise AssertionError("strict lifecycle prefix must place the model event at index four")
    if model_event.model_record_status is ModelRecordStatus.SUCCESS:
        if record.model_failure_category is not None:
            raise MCoreV02ExecutionLifecycleValidationError(
                "SUCCESS model record cannot carry a failure category"
            )
        if record.quarantine_state is not QuarantineState.NOT_APPLICABLE:
            raise MCoreV02ExecutionLifecycleValidationError(
                "SUCCESS model record cannot be quarantined as a numerical failure"
            )
    else:
        _exact_enum(
            record.model_failure_category,
            FailureCategory,
            name="record.model_failure_category",
        )
        if record.model_failure_category is FailureCategory.TRANSIENT_INFRASTRUCTURE:
            raise MCoreV02ExecutionLifecycleValidationError(
                "transient infrastructure absence must be UNRESOLVED, not FAILED"
            )
        expected_quarantine = (
            QuarantineState.QUARANTINED
            if record.model_failure_category is FailureCategory.NUMERICAL
            else QuarantineState.NOT_APPLICABLE
        )
        if record.quarantine_state is not expected_quarantine:
            raise MCoreV02ExecutionLifecycleValidationError(
                "numerical FAILED model record must be quarantined exactly"
            )
    return model_event


def _validate_unresolved_stage(
    last_event: LifecycleEvent,
    evidence: OuterUnresolvedEvidence,
) -> None:
    allowed_last_states = {
        OuterFailureStage.LAUNCHER: (LifecycleState.ADMITTED,),
        OuterFailureStage.BOOTSTRAP: (LifecycleState.DISPATCHED,),
        OuterFailureStage.TRANSPORT: (
            LifecycleState.WORKER_STARTED,
            LifecycleState.MODEL_RECORD_READY,
        ),
        OuterFailureStage.RECEIVER: (LifecycleState.MODEL_RECORD_READY,),
    }
    if last_event.state not in allowed_last_states[evidence.failure_stage]:
        raise MCoreV02ExecutionLifecycleValidationError(
            "outer failure stage disagrees with the strict completed-state prefix"
        )


def _validate_disposition(
    record: MCoreV02ExecutionLifecycleRecord,
    last_event: LifecycleEvent,
    model_event: LifecycleEvent | None,
) -> None:
    _exact_enum(record.disposition, LifecycleDisposition, name="record.disposition")
    _exact_enum(
        record.receiver_persistence_state,
        ReceiverPersistenceState,
        name="record.receiver_persistence_state",
    )
    _exact_enum(record.quarantine_state, QuarantineState, name="record.quarantine_state")
    _optional_hex64(
        record.receiver_partial_evidence_sha256,
        name="record.receiver_partial_evidence_sha256",
    )
    if record.disposition is LifecycleDisposition.OPEN:
        if model_event is not None or last_event.state is LifecycleState.RECEIVER_COMPLETE:
            raise MCoreV02ExecutionLifecycleValidationError(
                "OPEN disposition must precede MODEL_RECORD_READY"
            )
        if record.completion_evidence is not None or record.outer_failure_evidence is not None:
            raise MCoreV02ExecutionLifecycleValidationError(
                "OPEN disposition cannot carry terminal evidence"
            )
        if (
            record.receiver_persistence_state is not ReceiverPersistenceState.NOT_STARTED
            or record.receiver_partial_evidence_sha256 is not None
        ):
            raise MCoreV02ExecutionLifecycleValidationError(
                "OPEN disposition cannot claim receiver persistence"
            )
        return
    if record.disposition is LifecycleDisposition.MODEL_RECORD_READY:
        if last_event.state is not LifecycleState.MODEL_RECORD_READY:
            raise MCoreV02ExecutionLifecycleValidationError(
                "MODEL_RECORD_READY disposition requires its exact event prefix"
            )
        if record.completion_evidence is not None or record.outer_failure_evidence is not None:
            raise MCoreV02ExecutionLifecycleValidationError(
                "MODEL_RECORD_READY is not receiver completion or UNRESOLVED"
            )
        if (
            record.receiver_persistence_state is not ReceiverPersistenceState.PENDING
            or record.receiver_partial_evidence_sha256 is not None
        ):
            raise MCoreV02ExecutionLifecycleValidationError(
                "MODEL_RECORD_READY must remain receiver PENDING"
            )
        return
    if record.disposition is LifecycleDisposition.RECEIVER_COMPLETE:
        if last_event.state is not LifecycleState.RECEIVER_COMPLETE or model_event is None:
            raise MCoreV02ExecutionLifecycleValidationError(
                "RECEIVER_COMPLETE requires the full strict lifecycle"
            )
        if type(record.completion_evidence) is not PostResultCompletionEvidence:
            raise MCoreV02ExecutionLifecycleValidationError(
                "RECEIVER_COMPLETE requires post-result completion evidence"
            )
        PostResultCompletionEvidence.__post_init__(record.completion_evidence)
        if record.outer_failure_evidence is not None:
            raise MCoreV02ExecutionLifecycleValidationError(
                "RECEIVER_COMPLETE and UNRESOLVED are mutually exclusive"
            )
        if (
            record.receiver_persistence_state is not ReceiverPersistenceState.COMPLETE
            or record.receiver_partial_evidence_sha256 is not None
        ):
            raise MCoreV02ExecutionLifecycleValidationError(
                "receiver COMPLETE cannot be PARTIAL or carry partial evidence"
            )
        if (
            record.completion_evidence.attempt_identity_sha256
            != record.attempt_identity.content_sha256
            or record.completion_evidence.model_record_artifact_sha256
            != model_event.evidence_sha256
            or last_event.evidence_sha256 != record.completion_evidence.content_sha256
        ):
            raise MCoreV02ExecutionLifecycleValidationError(
                "receiver completion evidence is not post-result bound to this attempt"
            )
        return
    if last_event.state is LifecycleState.RECEIVER_COMPLETE:
        raise MCoreV02ExecutionLifecycleValidationError(
            "UNRESOLVED cannot contain a receiver completion event"
        )
    if type(record.outer_failure_evidence) is not OuterUnresolvedEvidence:
        raise MCoreV02ExecutionLifecycleValidationError(
            "UNRESOLVED requires complete outer failure evidence"
        )
    OuterUnresolvedEvidence.__post_init__(record.outer_failure_evidence)
    if record.completion_evidence is not None:
        raise MCoreV02ExecutionLifecycleValidationError(
            "UNRESOLVED cannot claim post-result receiver completion"
        )
    if (
        record.outer_failure_evidence.attempt_identity_sha256
        != record.attempt_identity.content_sha256
        or record.outer_failure_evidence.last_completed_event_sha256 != last_event.content_sha256
    ):
        raise MCoreV02ExecutionLifecycleValidationError(
            "UNRESOLVED evidence is not bound to this attempt and strict prefix"
        )
    _validate_unresolved_stage(last_event, record.outer_failure_evidence)
    if record.outer_failure_evidence.failure_stage is OuterFailureStage.RECEIVER:
        if (
            record.receiver_persistence_state is not ReceiverPersistenceState.PARTIAL
            or record.receiver_partial_evidence_sha256 is None
        ):
            raise MCoreV02ExecutionLifecycleValidationError(
                "receiver failure must remain explicit PARTIAL, never complete"
            )
    else:
        expected_state = (
            ReceiverPersistenceState.PENDING
            if last_event.state is LifecycleState.MODEL_RECORD_READY
            else ReceiverPersistenceState.NOT_STARTED
        )
        if (
            record.receiver_persistence_state is not expected_state
            or record.receiver_partial_evidence_sha256 is not None
        ):
            raise MCoreV02ExecutionLifecycleValidationError(
                "non-receiver UNRESOLVED persistence state drifted"
            )


def _record_payload(record: MCoreV02ExecutionLifecycleRecord) -> dict[str, object]:
    return {
        "admission_receipt_sha256": record.admission_receipt.content_sha256,
        "attempt_identity_sha256": record.attempt_identity.content_sha256,
        "completion_evidence_sha256": (
            None
            if record.completion_evidence is None
            else record.completion_evidence.content_sha256
        ),
        "configuration_sha256": record.configuration_sha256,
        "disposition": record.disposition.value,
        "event_sha256": [event.content_sha256 for event in record.events],
        "model_failure_category": (
            None if record.model_failure_category is None else record.model_failure_category.value
        ),
        "outer_failure_evidence_sha256": (
            None
            if record.outer_failure_evidence is None
            else record.outer_failure_evidence.content_sha256
        ),
        "quarantine_state": record.quarantine_state.value,
        "receiver_partial_evidence_sha256": record.receiver_partial_evidence_sha256,
        "receiver_persistence_state": record.receiver_persistence_state.value,
        "retry_ancestor_binding_sha256": [
            binding.content_sha256 for binding in record.retry_ancestor_chain
        ],
        "retry_index": record.retry_index,
        "semantic_sha256": record.attempt_identity.semantic_sha256,
    }


def _validate_lifecycle_record_local(record: MCoreV02ExecutionLifecycleRecord) -> None:
    if tuple(field.name for field in dataclass_fields(type(record))) != _LIFECYCLE_RECORD_FIELDS:
        raise TypeError(
            "lifecycle record schema fields drifted or admit a final-marker digest back-reference"
        )
    if _hex64(record.configuration_sha256, name="record.configuration_sha256") != (
        M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_SHA256
    ):
        raise MCoreV02ExecutionLifecycleValidationError("record configuration digest drifted")
    if type(record.admission_receipt) is not AdmissionReceipt:
        raise TypeError("record.admission_receipt must be exact AdmissionReceipt")
    _validate_identity_against_admission(record.attempt_identity, record.admission_receipt)
    last_event = _validate_events(record)
    model_event = _validate_model_evidence(record)
    _validate_disposition(record, last_event, model_event)
    retry_index = _exact_int(
        record.retry_index,
        name="record.retry_index",
        maximum=MAXIMUM_AUTOMATIC_RETRIES,
    )
    if type(record.retry_ancestor_chain) is not tuple:
        raise TypeError("record.retry_ancestor_chain must be an exact tuple")
    if (retry_index > 0 or record.retry_ancestor_chain) and not AUTOMATIC_RETRY_AUTHORIZED:
        raise MCoreV02ExecutionLifecycleValidationError(
            "automatic retry authorization is PENDING_EXTERNAL_AUTHENTICATION"
        )
    if len(record.retry_ancestor_chain) != record.retry_index:
        raise MCoreV02ExecutionLifecycleValidationError(
            "retry index must equal the complete ancestor binding count"
        )
    for index, binding in enumerate(record.retry_ancestor_chain):
        if type(binding) is not RetryAncestorBinding:
            raise TypeError(f"retry_ancestor_chain[{index}] must be exact RetryAncestorBinding")
        RetryAncestorBinding.__post_init__(binding)
        if binding.retry_index != index:
            raise MCoreV02ExecutionLifecycleValidationError(
                "retry ancestor bindings must start at zero and be contiguous"
            )
    _hex64(record.content_sha256, name="record.content_sha256")
    if record.content_sha256 != _sha256(_canonical_bytes(_record_payload(record))):
        raise MCoreV02ExecutionLifecycleValidationError("lifecycle record content digest drifted")


def _retry_binding_from_record(
    record: MCoreV02ExecutionLifecycleRecord,
) -> RetryAncestorBinding:
    if record.disposition is not LifecycleDisposition.UNRESOLVED:
        raise MCoreV02ExecutionLifecycleValidationError("automatic retry parent must be UNRESOLVED")
    evidence = record.outer_failure_evidence
    if type(evidence) is not OuterUnresolvedEvidence:
        raise MCoreV02ExecutionLifecycleValidationError(
            "automatic retry parent lacks complete failure evidence"
        )
    values = {
        "admission_receipt_sha256": record.admission_receipt.content_sha256,
        "attempt_identity_sha256": record.attempt_identity.content_sha256,
        "lifecycle_record_sha256": record.content_sha256,
        "retry_index": record.retry_index,
        "scheduled_repeat_id": record.attempt_identity.scheduled_repeat_id,
        "semantic_sha256": record.attempt_identity.semantic_sha256,
        "unresolved_failure_evidence_sha256": evidence.content_sha256,
    }
    return RetryAncestorBinding(
        retry_index=record.retry_index,
        semantic_sha256=record.attempt_identity.semantic_sha256,
        scheduled_repeat_id=record.attempt_identity.scheduled_repeat_id,
        attempt_identity_sha256=record.attempt_identity.content_sha256,
        admission_receipt_sha256=record.admission_receipt.content_sha256,
        lifecycle_record_sha256=record.content_sha256,
        unresolved_failure_evidence_sha256=evidence.content_sha256,
        content_sha256=_sha256(_canonical_bytes(values)),
    )


def _validate_retry_ancestor_records(
    record: MCoreV02ExecutionLifecycleRecord,
    retry_ancestor_records: object,
) -> None:
    if type(retry_ancestor_records) is not tuple:
        raise TypeError("retry_ancestor_records must be an exact tuple")
    if len(retry_ancestor_records) != record.retry_index:
        raise MCoreV02ExecutionLifecycleValidationError(
            "public validation requires the complete persisted parent chain"
        )
    if record.retry_index > 0 and not AUTOMATIC_RETRY_AUTHORIZED:
        raise MCoreV02ExecutionLifecycleValidationError(
            "automatic retry authorization is PENDING_EXTERNAL_AUTHENTICATION"
        )
    prior_records: list[MCoreV02ExecutionLifecycleRecord] = []
    observed_attempts: set[str] = set()
    for index, ancestor in enumerate(retry_ancestor_records):
        if type(ancestor) is not MCoreV02ExecutionLifecycleRecord:
            raise TypeError(f"retry_ancestor_records[{index}] must be an exact lifecycle record")
        _validate_lifecycle_record_local(ancestor)
        if ancestor.retry_index != index:
            raise MCoreV02ExecutionLifecycleValidationError(
                "retry ancestor record indexes must start at zero and remain contiguous"
            )
        expected_prior = tuple(_retry_binding_from_record(item) for item in prior_records)
        if ancestor.retry_ancestor_chain != expected_prior:
            raise MCoreV02ExecutionLifecycleValidationError(
                "retry ancestor record breaks the fully bound parent chain"
            )
        if ancestor.disposition is not LifecycleDisposition.UNRESOLVED:
            raise MCoreV02ExecutionLifecycleValidationError(
                "automatic retry parent must be UNRESOLVED"
            )
        evidence = ancestor.outer_failure_evidence
        if (
            type(evidence) is not OuterUnresolvedEvidence
            or evidence.failure_category is not FailureCategory.TRANSIENT_INFRASTRUCTURE
        ):
            raise MCoreV02ExecutionLifecycleValidationError(
                "only trust-anchor-verified TRANSIENT_INFRASTRUCTURE UNRESOLVED may auto-retry"
            )
        if len(ancestor.events) >= 5:
            raise MCoreV02ExecutionLifecycleValidationError(
                "automatic retry cannot rerun an attempt with a model record"
            )
        if ancestor.attempt_identity.semantic_sha256 != record.attempt_identity.semantic_sha256:
            raise MCoreV02ExecutionLifecycleValidationError(
                "retry chain changes the scientific semantic identity"
            )
        if ancestor.attempt_identity.scheduled_repeat_id != (
            record.attempt_identity.scheduled_repeat_id
        ):
            raise MCoreV02ExecutionLifecycleValidationError(
                "retry chain changes the scheduled repeat"
            )
        if ancestor.attempt_identity.content_sha256 in observed_attempts:
            raise MCoreV02ExecutionLifecycleValidationError(
                "retry chain repeats a PRE_RESULT attempt identity"
            )
        observed_attempts.add(ancestor.attempt_identity.content_sha256)
        prior_records.append(ancestor)
    if record.attempt_identity.content_sha256 in observed_attempts:
        raise MCoreV02ExecutionLifecycleValidationError(
            "retry child must have a unique PRE_RESULT attempt identity"
        )
    expected_chain = tuple(_retry_binding_from_record(item) for item in prior_records)
    if record.retry_ancestor_chain != expected_chain:
        raise MCoreV02ExecutionLifecycleValidationError(
            "retry child does not bind the complete parent chain"
        )


def validate_m_core_v02_execution_lifecycle_record(
    record: object,
    *,
    retry_ancestor_records: tuple[MCoreV02ExecutionLifecycleRecord, ...] = (),
) -> None:
    """Recompute the contract, nested evidence, state chain, and full retry chain."""

    if type(record) is not MCoreV02ExecutionLifecycleRecord:
        raise TypeError("record must be an exact MCoreV02ExecutionLifecycleRecord")
    load_m_core_v02_execution_lifecycle_contract()
    _validate_lifecycle_record_local(record)
    _validate_retry_ancestor_records(record, retry_ancestor_records)


def construct_m_core_v02_execution_lifecycle_record(
    *,
    admission_receipt: AdmissionReceipt,
    attempt_identity: bound_execution.ExecutionAttemptIdentity,
    events: tuple[LifecycleEvent, ...],
    disposition: LifecycleDisposition,
    model_failure_category: FailureCategory | None = None,
    quarantine_state: QuarantineState = QuarantineState.NOT_APPLICABLE,
    completion_evidence: PostResultCompletionEvidence | None = None,
    outer_failure_evidence: OuterUnresolvedEvidence | None = None,
    receiver_persistence_state: ReceiverPersistenceState,
    receiver_partial_evidence_sha256: str | None = None,
    retry_ancestor_records: tuple[MCoreV02ExecutionLifecycleRecord, ...] = (),
) -> MCoreV02ExecutionLifecycleRecord:
    """Construct and fully validate one data-only lifecycle record."""

    return _construct_lifecycle_record_without_placeholder(
        admission_receipt=admission_receipt,
        attempt_identity=attempt_identity,
        events=events,
        disposition=disposition,
        model_failure_category=model_failure_category,
        quarantine_state=quarantine_state,
        completion_evidence=completion_evidence,
        outer_failure_evidence=outer_failure_evidence,
        receiver_persistence_state=receiver_persistence_state,
        receiver_partial_evidence_sha256=receiver_partial_evidence_sha256,
        retry_ancestor_records=retry_ancestor_records,
    )


def _construct_lifecycle_record_without_placeholder(
    *,
    admission_receipt: AdmissionReceipt,
    attempt_identity: bound_execution.ExecutionAttemptIdentity,
    events: tuple[LifecycleEvent, ...],
    disposition: LifecycleDisposition,
    model_failure_category: FailureCategory | None,
    quarantine_state: QuarantineState,
    completion_evidence: PostResultCompletionEvidence | None,
    outer_failure_evidence: OuterUnresolvedEvidence | None,
    receiver_persistence_state: ReceiverPersistenceState,
    receiver_partial_evidence_sha256: str | None,
    retry_ancestor_records: tuple[MCoreV02ExecutionLifecycleRecord, ...],
) -> MCoreV02ExecutionLifecycleRecord:
    if type(admission_receipt) is not AdmissionReceipt:
        raise TypeError("admission_receipt must be an exact AdmissionReceipt")
    validate_m_core_v02_admission_receipt(admission_receipt)
    _validate_identity_against_admission(attempt_identity, admission_receipt)
    if type(events) is not tuple:
        raise TypeError("events must be an exact tuple")
    _exact_enum(disposition, LifecycleDisposition, name="disposition")
    if model_failure_category is not None:
        _exact_enum(
            model_failure_category,
            FailureCategory,
            name="model_failure_category",
        )
    _exact_enum(quarantine_state, QuarantineState, name="quarantine_state")
    if completion_evidence is not None and type(completion_evidence) is not (
        PostResultCompletionEvidence
    ):
        raise TypeError("completion_evidence must be exact PostResultCompletionEvidence or None")
    if outer_failure_evidence is not None and type(outer_failure_evidence) is not (
        OuterUnresolvedEvidence
    ):
        raise TypeError("outer_failure_evidence must be exact OuterUnresolvedEvidence or None")
    _exact_enum(
        receiver_persistence_state,
        ReceiverPersistenceState,
        name="receiver_persistence_state",
    )
    _optional_hex64(
        receiver_partial_evidence_sha256,
        name="receiver_partial_evidence_sha256",
    )
    if type(retry_ancestor_records) is not tuple:
        raise TypeError("retry_ancestor_records must be an exact tuple")
    if len(retry_ancestor_records) > MAXIMUM_AUTOMATIC_RETRIES:
        raise MCoreV02ExecutionLifecycleValidationError(
            "automatic retry limit exceeded: original plus at most two retries"
        )
    if retry_ancestor_records and not AUTOMATIC_RETRY_AUTHORIZED:
        raise MCoreV02ExecutionLifecycleValidationError(
            "automatic retry authorization is PENDING_EXTERNAL_AUTHENTICATION"
        )
    for index, ancestor in enumerate(retry_ancestor_records):
        if type(ancestor) is not MCoreV02ExecutionLifecycleRecord:
            raise TypeError(f"retry_ancestor_records[{index}] must be an exact lifecycle record")
        _validate_lifecycle_record_local(ancestor)
    retry_chain = tuple(_retry_binding_from_record(item) for item in retry_ancestor_records)
    payload = {
        "admission_receipt_sha256": admission_receipt.content_sha256,
        "attempt_identity_sha256": attempt_identity.content_sha256,
        "completion_evidence_sha256": (
            None if completion_evidence is None else completion_evidence.content_sha256
        ),
        "configuration_sha256": M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_SHA256,
        "disposition": disposition.value,
        "event_sha256": [event.content_sha256 for event in events],
        "model_failure_category": (
            None if model_failure_category is None else model_failure_category.value
        ),
        "outer_failure_evidence_sha256": (
            None if outer_failure_evidence is None else outer_failure_evidence.content_sha256
        ),
        "quarantine_state": quarantine_state.value,
        "receiver_partial_evidence_sha256": receiver_partial_evidence_sha256,
        "receiver_persistence_state": receiver_persistence_state.value,
        "retry_ancestor_binding_sha256": [item.content_sha256 for item in retry_chain],
        "retry_index": len(retry_ancestor_records),
        "semantic_sha256": attempt_identity.semantic_sha256,
    }
    record = MCoreV02ExecutionLifecycleRecord(
        configuration_sha256=M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_SHA256,
        admission_receipt=admission_receipt,
        attempt_identity=attempt_identity,
        events=events,
        disposition=disposition,
        model_failure_category=model_failure_category,
        quarantine_state=quarantine_state,
        completion_evidence=completion_evidence,
        outer_failure_evidence=outer_failure_evidence,
        receiver_persistence_state=receiver_persistence_state,
        receiver_partial_evidence_sha256=receiver_partial_evidence_sha256,
        retry_index=len(retry_ancestor_records),
        retry_ancestor_chain=retry_chain,
        content_sha256=_sha256(_canonical_bytes(payload)),
    )
    validate_m_core_v02_execution_lifecycle_record(
        record,
        retry_ancestor_records=retry_ancestor_records,
    )
    return record


def automatic_retry_is_eligible(
    record: object,
    *,
    retry_ancestor_records: tuple[MCoreV02ExecutionLifecycleRecord, ...] = (),
) -> bool:
    """Fail closed until a future fixed trust anchor authenticates the failure."""

    validate_m_core_v02_execution_lifecycle_record(
        record,
        retry_ancestor_records=retry_ancestor_records,
    )
    assert type(record) is MCoreV02ExecutionLifecycleRecord
    return False


def automatic_retry_is_structural_candidate(
    record: object,
    *,
    retry_ancestor_records: tuple[MCoreV02ExecutionLifecycleRecord, ...] = (),
) -> bool:
    """Identify a retry-shaped record without granting retry authorization."""

    validate_m_core_v02_execution_lifecycle_record(
        record,
        retry_ancestor_records=retry_ancestor_records,
    )
    assert type(record) is MCoreV02ExecutionLifecycleRecord
    evidence = record.outer_failure_evidence
    return (
        record.retry_index < MAXIMUM_AUTOMATIC_RETRIES
        and record.disposition is LifecycleDisposition.UNRESOLVED
        and type(evidence) is OuterUnresolvedEvidence
        and evidence.failure_category is FailureCategory.TRANSIENT_INFRASTRUCTURE
        and len(record.events) < 5
    )


__all__ = [
    "ADMISSION_RECEIPT_DIGEST_FIELDS",
    "ADMISSION_RECEIPT_FORBIDDEN_FIELDS",
    "AUTOMATIC_RETRY_AUTHORIZATION_STATE",
    "AUTOMATIC_RETRY_AUTHORIZED",
    "AdmissionReceipt",
    "DISALLOWED_AUTOMATIC_RETRY_CATEGORIES",
    "FAILURE_CATEGORIES",
    "FINAL_MARKER_BINDING_FIELDS",
    "FORMAL_EXECUTION_AUTHORIZED",
    "FailureCategory",
    "LifecycleDisposition",
    "LifecycleEvent",
    "LifecycleState",
    "MACHINES_ARE_SCIENTIFIC_SAMPLES",
    "MAXIMUM_ATTEMPTS_PER_CHAIN",
    "MAXIMUM_AUTOMATIC_RETRIES",
    "MCoreV02ExecutionLifecycleConfigurationError",
    "MCoreV02ExecutionLifecycleContract",
    "MCoreV02ExecutionLifecycleRecord",
    "MCoreV02ExecutionLifecycleValidationError",
    "M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_PATH",
    "M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_SHA256",
    "M_CORE_V02_EXECUTION_LIFECYCLE_STATUS",
    "MODEL_RECORD_READY_STATUSES",
    "ModelRecordStatus",
    "OUTER_FAILURE_STAGES",
    "OuterFailureStage",
    "OuterUnresolvedEvidence",
    "PostResultCompletionEvidence",
    "QuarantineState",
    "RANDOM_SEEDS_ARE_SCIENTIFIC_SAMPLES",
    "ReceiverPersistenceState",
    "RetryAncestorBinding",
    "SCIENTIFIC_SAMPLE_UNIT",
    "STRICT_STATE_ORDER",
    "automatic_retry_is_eligible",
    "automatic_retry_is_structural_candidate",
    "construct_m_core_v02_admission_receipt",
    "construct_m_core_v02_execution_lifecycle_record",
    "construct_m_core_v02_lifecycle_event",
    "construct_m_core_v02_outer_unresolved_evidence",
    "construct_m_core_v02_post_result_completion_evidence",
    "load_m_core_v02_execution_lifecycle_contract",
    "validate_m_core_v02_admission_receipt",
    "validate_m_core_v02_execution_lifecycle_contract",
    "validate_m_core_v02_execution_lifecycle_record",
    "validate_m_core_v02_lifecycle_event",
    "validate_m_core_v02_outer_unresolved_evidence",
    "validate_m_core_v02_post_result_completion_evidence",
    "TRUSTED_AUTHENTICATION_RECEIPT_SCHEMA_AVAILABLE",
]
