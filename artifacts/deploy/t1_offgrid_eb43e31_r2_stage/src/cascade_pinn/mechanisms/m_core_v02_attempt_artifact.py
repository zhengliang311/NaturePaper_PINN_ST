"""Lossless M-Core v0.2 attempt-artifact software-fixture codec.

The codec serializes a fully validated ``BoundExecutionAttemptRecord`` into a
strict JSON object graph plus one contiguous little-endian binary64 array
blob.  Decoding reconstructs the typed record and invokes the existing public
bound-execution and attempt-record validators; digests are never accepted as a
substitute for structural reconstruction.

This is deliberately *not* a durable receiver.  The optional directory I/O is
an exclusive-create local software fixture and is explicitly non-authoritative
on Windows because this module does not implement a handle-relative,
reparse-safe ``CreateFileW`` receiver.  It emits no receiver-completion marker
and formal urban-road-traffic research execution remains held.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import stat
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Any

import numpy as np

from cascade_pinn.mechanisms import m_core_v02_bound_execution as bound_execution
from cascade_pinn.mechanisms import m_core_v02_execution_attempt as execution_attempt
from cascade_pinn.physics import (
    ctm,
    external_queue,
    fundamental_diagram,
    junctions,
    network,
    partial_fifo,
    queued_network,
)

_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
M_CORE_V02_ATTEMPT_ARTIFACT_CONFIG_PATH = (
    _REPOSITORY_ROOT / "configs" / "mechanisms" / "m_core_v02_attempt_artifact.json"
)
M_CORE_V02_ATTEMPT_ARTIFACT_CONFIG_SHA256 = (
    "09fc0f11c5d4c71ff6c8ec2e3fd35a7f3879918fbd52c1c3da858a7451d0f1fe"
)
M_CORE_V02_ATTEMPT_ARTIFACT_STATUS = (
    "LOSSLESS_ATTEMPT_ARTIFACT_CODEC_SOFTWARE_FIXTURE_FORMAL_EXECUTION_HELD"
)
SOFTWARE_FIXTURE_NONAUTHORITATIVE = "SOFTWARE_FIXTURE_NONAUTHORITATIVE"

ATTEMPT_METADATA_FILE = "attempt.meta.json"
ARRAY_BLOB_FILE = "attempt.arrays.f64le"
STDOUT_FILE = "stdout.bin"
STDERR_FILE = "stderr.bin"
FAILURE_TRACEBACK_FILE = "failure.traceback.utf8"
WORKER_MANIFEST_FILE = "worker.manifest.json"
_FIXED_PAYLOAD_ORDER = (
    ATTEMPT_METADATA_FILE,
    ARRAY_BLOB_FILE,
    STDOUT_FILE,
    STDERR_FILE,
)
_ALL_ALLOWED_FILES = frozenset(
    (*_FIXED_PAYLOAD_ORDER, FAILURE_TRACEBACK_FILE, WORKER_MANIFEST_FILE)
)

_SCHEMA_ID = "M_CORE_V02_ATTEMPT_ARTIFACT_0.2.0"
_GRAPH_SCHEMA_ID = "M_CORE_V02_TYPED_OBJECT_GRAPH_0.2.0"
_SUCCESS_TRACEBACK_NA_REASON = "ATTEMPT_STATUS_SUCCESS"
_FAILED_SCIENTIFIC_NA_REASON = "ATTEMPT_STATUS_FAILED"
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_NODE_ID = re.compile(r"n[0-9]{6}\Z")
_ARRAY_ID = re.compile(r"a[0-9]{6}\Z")
_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_EXACT_MAPPING_TYPES = (dict, _MAPPING_PROXY_TYPE)
_PATH_TYPE = type(Path())
_MAX_JSON_BYTES = 67_108_864
_MAX_STREAM_BYTES = 67_108_864
_MAX_TRACEBACK_BYTES = 16_777_216
_MAX_ARRAY_BLOB_BYTES = 2_147_483_647
_MAX_GRAPH_NODES = 100_000
_MAX_ARRAYS = 100_000
_MAX_ARRAY_RANK = 8
_SIGNED_INTEGER_MIN = -(2**63)
_SIGNED_INTEGER_MAX = 2**63 - 1
_WINDOWS_REPARSE_ATTRIBUTE = 0x400
_EXACT_JSON_INTEGER_FIELDS = (
    "metadata.graph.arrays[*].byte_length",
    "metadata.graph.arrays[*].byte_offset",
    "metadata.graph.arrays[*].element_count",
    "metadata.graph.arrays[*].rank",
    "metadata.graph.arrays[*].shape[*]",
    "worker.manifest.files[*].byte_length",
)

_UPSTREAM_BINDINGS = (
    (
        "configs/mechanisms/m_core_v02_bound_execution.json",
        "6b30d14ba1abed49b486cf329f25334238ba96de1158b48fae52d80094a56bf2",
    ),
    (
        "configs/mechanisms/m_core_v02_execution_attempt.json",
        "23a0cbf9c18469cc156776013a1848418a5c93be5a192e8f948baada9154fc43",
    ),
    (
        "src/cascade_pinn/mechanisms/m_core_v02_bound_execution.py",
        "efe5ba22b5c987275727e34ee544d32e00478f87a5572654b16eec1311805a86",
    ),
    (
        "src/cascade_pinn/mechanisms/m_core_v02_execution_attempt.py",
        "fed15ba36fd99f4804b20317726bdc532e12bba14e666317e130acbdd20e9e2a",
    ),
)


class MCoreV02AttemptArtifactConfigurationError(ValueError):
    """The byte-bound codec contract or an upstream source binding drifted."""


class MCoreV02AttemptArtifactEncodingError(ValueError):
    """A validated attempt cannot be represented by the frozen codec."""


class MCoreV02AttemptArtifactValidationError(ValueError):
    """Artifact bytes fail strict structural or upstream semantic validation."""


class MCoreV02AttemptArtifactPersistenceError(OSError):
    """Exclusive-create software-fixture directory I/O failed closed."""


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _type_tag(value: type[object]) -> str:
    return f"{value.__module__}:{value.__qualname__}"


_DATACLASS_TYPES = (
    bound_execution.AnalysisCumulativeFlowEvidence,
    bound_execution.AnalysisInitialStateBinding,
    bound_execution.ExecutionAttemptIdentity,
    bound_execution.MCoreV02ExecutionSemanticIdentity,
    bound_execution.MovementBoundaryDiagnostic,
    bound_execution.SoftwareVerificationExecutionOutcome,
    bound_execution.TerminalBoundaryDryRun,
    execution_attempt.BoundExecutionAttemptRecord,
    execution_attempt.CompletedStageEvidence,
    execution_attempt.ExecutionAttemptFailureEvidence,
    ctm.MassBalanceStep,
    ctm.MassLedger,
    external_queue.AugmentedMassLedger,
    external_queue.ExternalQueueTrajectory,
    fundamental_diagram.TriangularFundamentalDiagram,
    junctions.JunctionFlowResult,
    network.NetworkFluxResult,
    network.NetworkJunctionReplaySpec,
    network.NetworkLink,
    network.NetworkNodeFlow,
    network.NetworkReplaySpec,
    network.NetworkSimulationResult,
    partial_fifo.PartialFIFOFlowResult,
    queued_network.QueuedNetworkSimulationResult,
)
_ENUM_TYPES = (
    execution_attempt.ExecutionAttemptFailureClass,
    execution_attempt.ExecutionAttemptStatus,
    execution_attempt.RawPairMemberRole,
)
_DATACLASS_BY_TAG = MappingProxyType({_type_tag(value): value for value in _DATACLASS_TYPES})
_ENUM_BY_TAG = MappingProxyType({_type_tag(value): value for value in _ENUM_TYPES})
if len(_DATACLASS_BY_TAG) != len(_DATACLASS_TYPES) or len(_ENUM_BY_TAG) != len(_ENUM_TYPES):
    raise AssertionError("attempt-artifact type tags must be unique")


def _json_walk_is_strict(value: object, *, path: str) -> None:
    if value is None:
        raise MCoreV02AttemptArtifactValidationError(f"JSON null is forbidden at {path}")
    if type(value) is float:
        raise MCoreV02AttemptArtifactValidationError(
            f"JSON float tokens are forbidden at {path}; use a typed binary64 value"
        )
    if type(value) is str:
        if unicodedata.normalize("NFC", value) != value:
            raise MCoreV02AttemptArtifactValidationError(f"non-NFC string at {path}")
        try:
            value.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise MCoreV02AttemptArtifactValidationError(f"non-UTF-8 string at {path}") from exc
        return
    if type(value) in (bool, int):
        return
    if type(value) is list:
        for index, member in enumerate(value):
            _json_walk_is_strict(member, path=f"{path}[{index}]")
        return
    if type(value) is dict:
        for key, member in value.items():
            if type(key) is not str:
                raise MCoreV02AttemptArtifactValidationError(f"non-string JSON key at {path}")
            _json_walk_is_strict(key, path=f"{path}.<key>")
            _json_walk_is_strict(member, path=f"{path}.{key}")
        return
    raise MCoreV02AttemptArtifactValidationError(
        f"non-JSON exact type {type(value).__name__} at {path}"
    )


def _canonical_json_bytes(value: object) -> bytes:
    _json_walk_is_strict(value, path="$encoding")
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


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MCoreV02AttemptArtifactValidationError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _decode_canonical_json(
    raw: bytes, *, name: str, max_bytes: int = _MAX_JSON_BYTES
) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError(f"{name} must be exact bytes")
    if len(raw) > max_bytes:
        raise MCoreV02AttemptArtifactValidationError(f"{name} exceeds its byte limit")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise MCoreV02AttemptArtifactValidationError(f"{name} must be BOM-free LF-only UTF-8")
    if not raw.endswith(b"\n") or raw.count(b"\n") != 1:
        raise MCoreV02AttemptArtifactValidationError(
            f"{name} must be one canonical JSON record with one terminal LF"
        )
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MCoreV02AttemptArtifactValidationError(f"{name} is not strict UTF-8") from exc
    if unicodedata.normalize("NFC", text) != text:
        raise MCoreV02AttemptArtifactValidationError(f"{name} is not NFC-normalized")

    def reject_float(value: str) -> None:
        raise MCoreV02AttemptArtifactValidationError(
            f"{name} contains forbidden JSON float token {value!r}"
        )

    def reject_constant(value: str) -> None:
        raise MCoreV02AttemptArtifactValidationError(
            f"{name} contains forbidden non-finite token {value!r}"
        )

    try:
        document = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_float=reject_float,
            parse_constant=reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise MCoreV02AttemptArtifactValidationError(f"{name} is not valid JSON") from exc
    if type(document) is not dict:
        raise MCoreV02AttemptArtifactValidationError(f"{name} root must be an object")
    _json_walk_is_strict(document, path=f"${name}")
    if _canonical_json_bytes(document) != raw:
        raise MCoreV02AttemptArtifactValidationError(
            f"{name} bytes are not the unique canonical JSON encoding"
        )
    return document


def _deep_freeze_json(value: object) -> object:
    if type(value) is dict:
        return MappingProxyType({key: _deep_freeze_json(member) for key, member in value.items()})
    if type(value) is list:
        return tuple(_deep_freeze_json(member) for member in value)
    return value


def _exact_keys(value: object, expected: tuple[str, ...], *, name: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise MCoreV02AttemptArtifactValidationError(f"{name} must be an exact object")
    if frozenset(value) != frozenset(expected) or len(value) != len(expected):
        raise MCoreV02AttemptArtifactValidationError(f"{name} keys must be exactly {expected!r}")
    return value


def _hex64(value: object, *, name: str) -> str:
    if type(value) is not str or _HEX64.fullmatch(value) is None:
        raise MCoreV02AttemptArtifactValidationError(
            f"{name} must be an exact lowercase SHA-256 string"
        )
    return value


def _exact_int(
    value: object,
    *,
    name: str,
    minimum: int = 0,
    maximum: int = _SIGNED_INTEGER_MAX,
) -> int:
    if type(value) is not int:
        raise MCoreV02AttemptArtifactValidationError(f"{name} must be an exact int")
    if value < minimum or value > maximum:
        raise MCoreV02AttemptArtifactValidationError(f"{name} must be in [{minimum}, {maximum}]")
    return value


def _validate_contract_document(document: Mapping[str, object]) -> None:
    expected_top = (
        "artifact_files",
        "claim_boundary",
        "codec",
        "dependency_binding",
        "execution_authorized",
        "execution_scope",
        "failure_semantics",
        "formal_execution_authorized",
        "limits",
        "persistence_boundary",
        "schema_version",
        "scientific_scope",
        "status",
        "success_semantics",
        "worker_manifest",
    )
    if type(document) not in _EXACT_MAPPING_TYPES or frozenset(document) != frozenset(expected_top):
        raise MCoreV02AttemptArtifactConfigurationError("codec contract top-level schema drifted")
    if (
        document["schema_version"] != "0.2.0"
        or document["status"] != M_CORE_V02_ATTEMPT_ARTIFACT_STATUS
    ):
        raise MCoreV02AttemptArtifactConfigurationError("codec contract identity drifted")
    if document["execution_scope"] != bound_execution.SOFTWARE_VERIFICATION_FIXTURE:
        raise MCoreV02AttemptArtifactConfigurationError("codec execution scope drifted")
    if document["execution_authorized"] is not False:
        raise MCoreV02AttemptArtifactConfigurationError("codec unexpectedly authorizes execution")
    if document["formal_execution_authorized"] is not False:
        raise MCoreV02AttemptArtifactConfigurationError(
            "codec unexpectedly authorizes formal execution"
        )
    codec = document["codec"]
    codec_keys = (
        "alias_references_preserved",
        "array_blob",
        "canonical_json",
        "dynamic_import_allowed",
        "exact_integer_fields",
        "object_dtype_allowed",
        "pickle_allowed",
        "sequence_order_preserved",
        "type_tags",
    )
    if type(codec) not in _EXACT_MAPPING_TYPES or frozenset(codec) != frozenset(codec_keys):
        raise MCoreV02AttemptArtifactConfigurationError("codec section schema drifted")
    array_blob = codec["array_blob"]
    array_blob_keys = (
        "big_endian_input_policy",
        "descriptor_fields",
        "dtype",
        "layout",
        "negative_zero_allowed",
        "nonfinite_allowed",
        "single_contiguous_blob",
        "tail_bytes_allowed",
    )
    if type(array_blob) not in _EXACT_MAPPING_TYPES or frozenset(array_blob) != frozenset(
        array_blob_keys
    ):
        raise MCoreV02AttemptArtifactConfigurationError("array-blob policy schema drifted")
    if (
        array_blob["big_endian_input_policy"] != "REJECT"
        or tuple(array_blob["descriptor_fields"])
        != (
            "id",
            "dtype",
            "rank",
            "shape",
            "element_count",
            "byte_offset",
            "byte_length",
            "blob_sha256",
        )
        or array_blob["dtype"] != "<f8"
        or array_blob["layout"] != "C"
        or array_blob["negative_zero_allowed"] is not False
        or array_blob["nonfinite_allowed"] is not False
        or array_blob["single_contiguous_blob"] is not True
        or array_blob["tail_bytes_allowed"] is not False
        or codec["alias_references_preserved"] is not True
        or codec["dynamic_import_allowed"] is not False
        or codec["object_dtype_allowed"] is not False
        or codec["pickle_allowed"] is not False
        or tuple(codec["sequence_order_preserved"]) != ("mapping", "list", "tuple")
    ):
        raise MCoreV02AttemptArtifactConfigurationError("array or graph codec policy drifted")
    type_tags = codec.get("type_tags")
    if type(type_tags) not in _EXACT_MAPPING_TYPES:
        raise MCoreV02AttemptArtifactConfigurationError("codec type_tags must be an object")
    if tuple(type_tags.get("dataclasses", ())) != tuple(_DATACLASS_BY_TAG):
        raise MCoreV02AttemptArtifactConfigurationError("dataclass whitelist drifted")
    if tuple(type_tags.get("enums", ())) != tuple(_ENUM_BY_TAG):
        raise MCoreV02AttemptArtifactConfigurationError("enum whitelist drifted")
    canonical_json = codec.get("canonical_json")
    canonical_json_keys = (
        "bom_allowed",
        "duplicate_keys_allowed",
        "json_boolean_substitution_allowed",
        "json_float_tokens_allowed",
        "json_null_allowed",
        "line_endings",
        "nonfinite_tokens_allowed",
        "terminal_lf_count",
        "unknown_keys_allowed",
    )
    if type(canonical_json) not in _EXACT_MAPPING_TYPES or frozenset(canonical_json) != frozenset(
        canonical_json_keys
    ):
        raise MCoreV02AttemptArtifactConfigurationError("canonical JSON policy schema drifted")
    if (
        any(
            canonical_json[key] is not False
            for key in canonical_json_keys
            if key not in {"line_endings", "terminal_lf_count"}
        )
        or canonical_json["line_endings"] != "LF"
        or type(canonical_json["terminal_lf_count"]) is not int
        or canonical_json["terminal_lf_count"] != 1
        or tuple(codec.get("exact_integer_fields", ())) != _EXACT_JSON_INTEGER_FIELDS
    ):
        raise MCoreV02AttemptArtifactConfigurationError("exact JSON integer field policy drifted")
    persistence = document["persistence_boundary"]
    if type(persistence) not in _EXACT_MAPPING_TYPES or persistence.get("security_scope") != (
        SOFTWARE_FIXTURE_NONAUTHORITATIVE
    ):
        raise MCoreV02AttemptArtifactConfigurationError("persistence security scope drifted")
    if any(
        persistence.get(key) is not False
        for key in (
            "completion_last_receiver_implemented",
            "formal_durable_receiver_closed",
            "windows_reparse_safe_backend_implemented",
        )
    ):
        raise MCoreV02AttemptArtifactConfigurationError(
            "codec must not claim a completed durable receiver"
        )
    limits = document["limits"]
    expected_limits = {
        "max_array_blob_bytes": _MAX_ARRAY_BLOB_BYTES,
        "max_array_count": _MAX_ARRAYS,
        "max_array_rank": _MAX_ARRAY_RANK,
        "max_graph_node_count": _MAX_GRAPH_NODES,
        "max_json_bytes": _MAX_JSON_BYTES,
        "max_stream_bytes": _MAX_STREAM_BYTES,
        "max_traceback_bytes": _MAX_TRACEBACK_BYTES,
        "signed_integer_max": _SIGNED_INTEGER_MAX,
        "signed_integer_min": _SIGNED_INTEGER_MIN,
    }
    if (
        type(limits) not in _EXACT_MAPPING_TYPES
        or frozenset(limits) != frozenset(expected_limits)
        or any(
            type(limits[key]) is not int or limits[key] != expected
            for key, expected in expected_limits.items()
        )
    ):
        raise MCoreV02AttemptArtifactConfigurationError("codec safety limits drifted")


@dataclass(frozen=True, slots=True)
class MCoreV02AttemptArtifactContract:
    path: Path
    sha256: str
    document: Mapping[str, object]
    upstream_sha256: Mapping[str, str]

    def __post_init__(self) -> None:
        if (
            type(self.path) is not _PATH_TYPE
            or self.path != M_CORE_V02_ATTEMPT_ARTIFACT_CONFIG_PATH
        ):
            raise TypeError("contract path must be the exact canonical platform Path")
        if self.sha256 != M_CORE_V02_ATTEMPT_ARTIFACT_CONFIG_SHA256:
            raise MCoreV02AttemptArtifactConfigurationError("codec contract SHA-256 drifted")
        _validate_contract_document(self.document)
        if (
            type(self.upstream_sha256) not in _EXACT_MAPPING_TYPES
            or tuple(self.upstream_sha256.items()) != _UPSTREAM_BINDINGS
        ):
            raise MCoreV02AttemptArtifactConfigurationError("upstream binding map drifted")


def load_m_core_v02_attempt_artifact_contract(
    config_path: Path = M_CORE_V02_ATTEMPT_ARTIFACT_CONFIG_PATH,
) -> MCoreV02AttemptArtifactContract:
    """Load the only accepted byte-bound codec configuration."""

    if type(config_path) is not _PATH_TYPE:
        raise TypeError("config_path must be an exact platform Path")
    try:
        supplied = config_path.resolve(strict=True)
        canonical = M_CORE_V02_ATTEMPT_ARTIFACT_CONFIG_PATH.resolve(strict=True)
    except OSError as exc:
        raise MCoreV02AttemptArtifactConfigurationError(
            "codec configuration path cannot be resolved"
        ) from exc
    if supplied != canonical:
        raise MCoreV02AttemptArtifactConfigurationError(
            "only the canonical codec configuration path is accepted"
        )
    raw = canonical.read_bytes()
    if _sha256(raw) != M_CORE_V02_ATTEMPT_ARTIFACT_CONFIG_SHA256:
        raise MCoreV02AttemptArtifactConfigurationError("codec configuration byte identity drifted")
    try:
        decoded = _decode_canonical_json(raw, name="codec configuration")
    except MCoreV02AttemptArtifactValidationError as exc:
        raise MCoreV02AttemptArtifactConfigurationError(str(exc)) from exc
    frozen = _deep_freeze_json(decoded)
    if type(frozen) is not _MAPPING_PROXY_TYPE:
        raise AssertionError("freezing the codec document must produce mappingproxy")
    _validate_contract_document(frozen)
    observed: dict[str, str] = {}
    for relative_path, expected_sha in _UPSTREAM_BINDINGS:
        path = (_REPOSITORY_ROOT / relative_path).resolve(strict=True)
        try:
            path.relative_to(_REPOSITORY_ROOT.resolve(strict=True))
        except ValueError as exc:
            raise MCoreV02AttemptArtifactConfigurationError(
                "upstream binding escapes the repository"
            ) from exc
        actual_sha = _sha256(path.read_bytes())
        if actual_sha != expected_sha:
            raise MCoreV02AttemptArtifactConfigurationError(
                f"upstream byte identity drifted for {relative_path}"
            )
        observed[relative_path] = actual_sha
    return MCoreV02AttemptArtifactContract(
        canonical,
        M_CORE_V02_ATTEMPT_ARTIFACT_CONFIG_SHA256,
        frozen,
        MappingProxyType(observed),
    )


def validate_m_core_v02_attempt_artifact_contract(contract: object) -> None:
    if type(contract) is not MCoreV02AttemptArtifactContract:
        raise TypeError("contract must be an exact MCoreV02AttemptArtifactContract")
    MCoreV02AttemptArtifactContract.__post_init__(contract)


def _strict_float64(value: object, *, name: str) -> float:
    if type(value) is not float:
        raise MCoreV02AttemptArtifactEncodingError(f"{name} must be an exact Python float")
    if not math.isfinite(value):
        raise MCoreV02AttemptArtifactEncodingError(f"{name} must be finite")
    if value == 0.0 and math.copysign(1.0, value) < 0.0:
        raise MCoreV02AttemptArtifactEncodingError(f"{name} must not be negative zero")
    return value


def _checked_product(shape: tuple[int, ...], *, name: str) -> int:
    count = 1
    for index, dimension in enumerate(shape):
        if type(dimension) is not int or dimension < 0:
            raise MCoreV02AttemptArtifactValidationError(
                f"{name}.shape[{index}] must be a non-negative exact int"
            )
        if count and dimension > _SIGNED_INTEGER_MAX // count:
            raise MCoreV02AttemptArtifactValidationError(f"{name} element-count overflow")
        count *= dimension
    return count


class _GraphEncoder:
    def __init__(self) -> None:
        self.nodes: list[dict[str, object]] = []
        self.arrays: list[dict[str, object]] = []
        self.blob_parts: list[bytes] = []
        self.seen: dict[int, str] = {}
        self.building: set[int] = set()
        self.blob_length = 0

    def encode(self, value: object, *, path: str) -> dict[str, object]:
        value_type = type(value)
        if value is None:
            return {"tag": "NONE"}
        if value_type is bool:
            return {"tag": "BOOL", "value": value}
        if value_type is str:
            if unicodedata.normalize("NFC", value) != value:
                raise MCoreV02AttemptArtifactEncodingError(f"non-NFC string at {path}")
            try:
                value.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise MCoreV02AttemptArtifactEncodingError(f"non-UTF-8 string at {path}") from exc
            return {"tag": "STR", "value": value}
        if value_type is int:
            if value < _SIGNED_INTEGER_MIN or value > _SIGNED_INTEGER_MAX:
                raise MCoreV02AttemptArtifactEncodingError(f"integer out of range at {path}")
            return {"decimal": str(value), "tag": "INT"}
        if value_type is float:
            number = _strict_float64(value, name=path)
            return {"hex": number.hex(), "tag": "FLOAT64"}
        if isinstance(value, Enum):
            tag = _type_tag(value_type)
            if _ENUM_BY_TAG.get(tag) is not value_type or type(value.value) is not str:
                raise MCoreV02AttemptArtifactEncodingError(f"unknown enum type at {path}: {tag}")
            return {"tag": "ENUM", "type": tag, "value": value.value}
        if value_type is bytes:
            raise MCoreV02AttemptArtifactEncodingError(
                f"embedded bytes are forbidden at {path}; use a declared binary artifact file"
            )

        object_id = id(value)
        if object_id in self.seen:
            if object_id in self.building:
                raise MCoreV02AttemptArtifactEncodingError(f"cyclic object graph at {path}")
            return {"ref": self.seen[object_id]}
        if len(self.nodes) >= _MAX_GRAPH_NODES:
            raise MCoreV02AttemptArtifactEncodingError("object graph exceeds node limit")
        node_id = f"n{len(self.nodes):06d}"
        self.seen[object_id] = node_id
        self.building.add(object_id)
        node_index = len(self.nodes)
        self.nodes.append({})
        try:
            if value_type is np.ndarray:
                node = self._encode_array(value, node_id=node_id, path=path)
            elif is_dataclass(value) and _DATACLASS_BY_TAG.get(_type_tag(value_type)) is value_type:
                encoded_fields: list[list[object]] = []
                for field in fields(value):
                    encoded_fields.append(
                        [
                            field.name,
                            self.encode(getattr(value, field.name), path=f"{path}.{field.name}"),
                        ]
                    )
                node = {
                    "fields": encoded_fields,
                    "id": node_id,
                    "tag": "DATACLASS",
                    "type": _type_tag(value_type),
                }
            elif value_type in _EXACT_MAPPING_TYPES:
                encoded_items = [
                    [
                        self.encode(key, path=f"{path}.key[{index}]"),
                        self.encode(member, path=f"{path}.value[{index}]"),
                    ]
                    for index, (key, member) in enumerate(value.items())
                ]
                node = {
                    "id": node_id,
                    "items": encoded_items,
                    "tag": "MAPPING_PROXY" if value_type is _MAPPING_PROXY_TYPE else "DICT",
                }
            elif value_type in (tuple, list):
                node = {
                    "id": node_id,
                    "items": [
                        self.encode(member, path=f"{path}[{index}]")
                        for index, member in enumerate(value)
                    ],
                    "tag": "TUPLE" if value_type is tuple else "LIST",
                }
            elif value_type is frozenset:
                if any(type(member) is not str for member in value):
                    raise MCoreV02AttemptArtifactEncodingError(
                        f"frozenset members must be exact strings at {path}"
                    )
                node = {
                    "id": node_id,
                    "items": [
                        self.encode(member, path=f"{path}[{index}]")
                        for index, member in enumerate(sorted(value))
                    ],
                    "tag": "FROZENSET",
                }
            else:
                raise MCoreV02AttemptArtifactEncodingError(
                    f"unknown or forbidden type at {path}: {_type_tag(value_type)}"
                )
            self.nodes[node_index] = node
        finally:
            self.building.discard(object_id)
        return {"ref": node_id}

    def _encode_array(
        self,
        value: np.ndarray,
        *,
        node_id: str,
        path: str,
    ) -> dict[str, object]:
        if len(self.arrays) >= _MAX_ARRAYS:
            raise MCoreV02AttemptArtifactEncodingError("array count exceeds codec limit")
        if value.dtype != np.dtype("<f8") or value.dtype.hasobject:
            raise MCoreV02AttemptArtifactEncodingError(
                f"{path} must be an object-free little-endian binary64 array"
            )
        if not value.flags.c_contiguous:
            raise MCoreV02AttemptArtifactEncodingError(f"{path} must be C-contiguous")
        if value.ndim > _MAX_ARRAY_RANK:
            raise MCoreV02AttemptArtifactEncodingError(f"{path} rank exceeds codec limit")
        canonical = np.asarray(value, dtype=np.dtype("<f8"), order="C")
        if np.any(~np.isfinite(canonical)):
            raise MCoreV02AttemptArtifactEncodingError(f"{path} contains NaN or infinity")
        if np.any((canonical == 0.0) & np.signbit(canonical)):
            raise MCoreV02AttemptArtifactEncodingError(f"{path} contains negative zero")
        shape = tuple(int(dimension) for dimension in canonical.shape)
        try:
            count = _checked_product(shape, name=path)
        except MCoreV02AttemptArtifactValidationError as exc:
            raise MCoreV02AttemptArtifactEncodingError(str(exc)) from exc
        byte_length = count * 8
        if byte_length != canonical.nbytes:
            raise MCoreV02AttemptArtifactEncodingError(f"{path} byte length disagrees with shape")
        if self.blob_length > _SIGNED_INTEGER_MAX - byte_length:
            raise MCoreV02AttemptArtifactEncodingError("array blob offset overflow")
        if self.blob_length + byte_length > _MAX_ARRAY_BLOB_BYTES:
            raise MCoreV02AttemptArtifactEncodingError("array blob exceeds codec byte limit")
        array_id = f"a{len(self.arrays):06d}"
        payload = canonical.tobytes(order="C")
        self.arrays.append(
            {
                "blob_sha256": "0" * 64,
                "byte_length": byte_length,
                "byte_offset": self.blob_length,
                "dtype": "<f8",
                "element_count": count,
                "id": array_id,
                "rank": len(shape),
                "shape": list(shape),
            }
        )
        self.blob_parts.append(payload)
        self.blob_length += byte_length
        return {"descriptor_id": array_id, "id": node_id, "tag": "NDARRAY"}

    def finish(self, roots: dict[str, dict[str, object]]) -> tuple[dict[str, object], bytes]:
        blob = b"".join(self.blob_parts)
        if len(blob) != self.blob_length:
            raise AssertionError("assembled array blob length drifted")
        blob_sha = _sha256(blob)
        for descriptor in self.arrays:
            descriptor["blob_sha256"] = blob_sha
        graph = {
            "arrays": self.arrays,
            "nodes": self.nodes,
            "roots": roots,
            "schema_id": _GRAPH_SCHEMA_ID,
        }
        return graph, blob


def _scalar_or_ref_schema(value: object, *, name: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise MCoreV02AttemptArtifactValidationError(f"{name} must be a typed value object")
    keys = frozenset(value)
    if keys == {"ref"}:
        return value
    tag = value.get("tag")
    expected_by_tag = {
        "NONE": frozenset({"tag"}),
        "BOOL": frozenset({"tag", "value"}),
        "STR": frozenset({"tag", "value"}),
        "INT": frozenset({"tag", "decimal"}),
        "FLOAT64": frozenset({"tag", "hex"}),
        "ENUM": frozenset({"tag", "type", "value"}),
    }
    if type(tag) is not str or expected_by_tag.get(tag) != keys:
        raise MCoreV02AttemptArtifactValidationError(f"{name} has an unknown typed-value schema")
    return value


class _GraphDecoder:
    def __init__(self, graph: object, blob: bytes) -> None:
        graph_object = _exact_keys(
            graph,
            ("arrays", "nodes", "roots", "schema_id"),
            name="metadata.graph",
        )
        if graph_object["schema_id"] != _GRAPH_SCHEMA_ID:
            raise MCoreV02AttemptArtifactValidationError("object-graph schema id drifted")
        if type(blob) is not bytes or len(blob) > _MAX_ARRAY_BLOB_BYTES:
            raise MCoreV02AttemptArtifactValidationError("array blob type or size is invalid")
        self.blob = blob
        self.array_descriptors = self._validate_arrays(graph_object["arrays"])
        raw_nodes = graph_object["nodes"]
        if type(raw_nodes) is not list or len(raw_nodes) > _MAX_GRAPH_NODES:
            raise MCoreV02AttemptArtifactValidationError("graph nodes must be a bounded list")
        self.nodes: dict[str, dict[str, Any]] = {}
        for index, raw_node in enumerate(raw_nodes):
            if type(raw_node) is not dict:
                raise MCoreV02AttemptArtifactValidationError("each graph node must be an object")
            node_id = raw_node.get("id")
            if node_id != f"n{index:06d}" or _NODE_ID.fullmatch(str(node_id)) is None:
                raise MCoreV02AttemptArtifactValidationError("graph node ids or order drifted")
            self.nodes[node_id] = raw_node
        roots = _exact_keys(
            graph_object["roots"],
            ("attempt_record", "retry_parent_chain"),
            name="metadata.graph.roots",
        )
        self.root_values = roots
        self.resolved: dict[str, object] = {}
        self.resolving: set[str] = set()
        self.used_array_descriptors: set[str] = set()

    def _validate_arrays(self, raw_arrays: object) -> dict[str, dict[str, Any]]:
        if type(raw_arrays) is not list or len(raw_arrays) > _MAX_ARRAYS:
            raise MCoreV02AttemptArtifactValidationError("array descriptors must be a bounded list")
        result: dict[str, dict[str, Any]] = {}
        expected_offset = 0
        blob_sha = _sha256(self.blob)
        for index, raw_descriptor in enumerate(raw_arrays):
            descriptor = _exact_keys(
                raw_descriptor,
                (
                    "blob_sha256",
                    "byte_length",
                    "byte_offset",
                    "dtype",
                    "element_count",
                    "id",
                    "rank",
                    "shape",
                ),
                name=f"array[{index}]",
            )
            array_id = descriptor["id"]
            if array_id != f"a{index:06d}" or _ARRAY_ID.fullmatch(str(array_id)) is None:
                raise MCoreV02AttemptArtifactValidationError(
                    "array descriptor ids or order drifted"
                )
            if descriptor["dtype"] != "<f8":
                raise MCoreV02AttemptArtifactValidationError("array dtype must be exactly <f8")
            rank = _exact_int(
                descriptor["rank"],
                name=f"array[{index}].rank",
                maximum=_MAX_ARRAY_RANK,
            )
            shape_value = descriptor["shape"]
            if type(shape_value) is not list or len(shape_value) != rank:
                raise MCoreV02AttemptArtifactValidationError("array rank and shape disagree")
            shape = tuple(
                _exact_int(
                    dimension,
                    name=f"array[{index}].shape[{axis}]",
                    maximum=_SIGNED_INTEGER_MAX,
                )
                for axis, dimension in enumerate(shape_value)
            )
            count = _checked_product(shape, name=f"array[{index}]")
            declared_count = _exact_int(
                descriptor["element_count"],
                name=f"array[{index}].element_count",
            )
            if declared_count != count:
                raise MCoreV02AttemptArtifactValidationError("array element count drifted")
            if count > _SIGNED_INTEGER_MAX // 8:
                raise MCoreV02AttemptArtifactValidationError("array byte-length overflow")
            byte_length = count * 8
            declared_byte_length = _exact_int(
                descriptor["byte_length"],
                name=f"array[{index}].byte_length",
                maximum=_MAX_ARRAY_BLOB_BYTES,
            )
            if declared_byte_length != byte_length:
                raise MCoreV02AttemptArtifactValidationError("array byte length drifted")
            offset = _exact_int(descriptor["byte_offset"], name=f"array[{index}].byte_offset")
            if offset != expected_offset:
                raise MCoreV02AttemptArtifactValidationError(
                    "array descriptors must be contiguous with no gap or overlap"
                )
            if offset > _SIGNED_INTEGER_MAX - byte_length:
                raise MCoreV02AttemptArtifactValidationError("array offset overflow")
            expected_offset += byte_length
            if expected_offset > len(self.blob):
                raise MCoreV02AttemptArtifactValidationError("array descriptor exceeds blob")
            if _hex64(descriptor["blob_sha256"], name="array.blob_sha256") != blob_sha:
                raise MCoreV02AttemptArtifactValidationError("array blob SHA-256 drifted")
            result[array_id] = descriptor
        if expected_offset != len(self.blob):
            raise MCoreV02AttemptArtifactValidationError(
                "array blob contains an undeclared tail or is truncated"
            )
        return result

    def decode_value(self, value: object, *, path: str) -> object:
        encoded = _scalar_or_ref_schema(value, name=path)
        if "ref" in encoded:
            node_id = encoded["ref"]
            if type(node_id) is not str or _NODE_ID.fullmatch(node_id) is None:
                raise MCoreV02AttemptArtifactValidationError(f"invalid graph reference at {path}")
            return self.decode_node(node_id)
        tag = encoded["tag"]
        if tag == "NONE":
            return None
        if tag == "BOOL":
            if type(encoded["value"]) is not bool:
                raise MCoreV02AttemptArtifactValidationError(f"invalid BOOL at {path}")
            return encoded["value"]
        if tag == "STR":
            if type(encoded["value"]) is not str:
                raise MCoreV02AttemptArtifactValidationError(f"invalid STR at {path}")
            return encoded["value"]
        if tag == "INT":
            decimal = encoded["decimal"]
            if type(decimal) is not str or re.fullmatch(r"0|-?[1-9][0-9]*", decimal) is None:
                raise MCoreV02AttemptArtifactValidationError(f"invalid INT at {path}")
            parsed = int(decimal)
            if parsed < _SIGNED_INTEGER_MIN or parsed > _SIGNED_INTEGER_MAX:
                raise MCoreV02AttemptArtifactValidationError(f"INT out of range at {path}")
            return parsed
        if tag == "FLOAT64":
            hexadecimal = encoded["hex"]
            if type(hexadecimal) is not str:
                raise MCoreV02AttemptArtifactValidationError(f"invalid FLOAT64 at {path}")
            try:
                parsed_float = float.fromhex(hexadecimal)
            except ValueError as exc:
                raise MCoreV02AttemptArtifactValidationError(
                    f"invalid FLOAT64 hexadecimal at {path}"
                ) from exc
            if parsed_float.hex() != hexadecimal:
                raise MCoreV02AttemptArtifactValidationError(
                    f"non-canonical FLOAT64 hexadecimal at {path}"
                )
            if not math.isfinite(parsed_float) or (
                parsed_float == 0.0 and math.copysign(1.0, parsed_float) < 0.0
            ):
                raise MCoreV02AttemptArtifactValidationError(
                    f"non-finite or negative-zero FLOAT64 at {path}"
                )
            return parsed_float
        if tag == "ENUM":
            enum_tag = encoded["type"]
            enum_type = _ENUM_BY_TAG.get(enum_tag)
            if enum_type is None or type(encoded["value"]) is not str:
                raise MCoreV02AttemptArtifactValidationError(f"unknown enum tag at {path}")
            try:
                return enum_type(encoded["value"])
            except ValueError as exc:
                raise MCoreV02AttemptArtifactValidationError(
                    f"unknown enum value at {path}"
                ) from exc
        raise AssertionError("typed-value dispatch is incomplete")

    def decode_node(self, node_id: str) -> object:
        if node_id in self.resolved:
            return self.resolved[node_id]
        if node_id in self.resolving:
            raise MCoreV02AttemptArtifactValidationError("cyclic graph reference is forbidden")
        raw = self.nodes.get(node_id)
        if raw is None:
            raise MCoreV02AttemptArtifactValidationError(f"unknown graph reference {node_id}")
        self.resolving.add(node_id)
        tag = raw.get("tag")
        if type(tag) is not str:
            self.resolving.discard(node_id)
            raise MCoreV02AttemptArtifactValidationError(f"{node_id} tag must be an exact string")
        try:
            if tag == "NDARRAY":
                node = _exact_keys(raw, ("descriptor_id", "id", "tag"), name=node_id)
                descriptor_id = node["descriptor_id"]
                if type(descriptor_id) is not str:
                    raise MCoreV02AttemptArtifactValidationError(
                        f"{node_id} array descriptor id must be a string"
                    )
                descriptor = self.array_descriptors.get(descriptor_id)
                if descriptor is None:
                    raise MCoreV02AttemptArtifactValidationError(
                        f"{node_id} names an unknown array descriptor"
                    )
                if descriptor_id in self.used_array_descriptors:
                    raise MCoreV02AttemptArtifactValidationError(
                        "two array nodes cannot impersonate an alias by sharing one descriptor"
                    )
                self.used_array_descriptors.add(descriptor_id)
                shape = tuple(descriptor["shape"])
                array = np.frombuffer(
                    self.blob,
                    dtype=np.dtype("<f8"),
                    count=descriptor["element_count"],
                    offset=descriptor["byte_offset"],
                ).reshape(shape, order="C")
                if np.any(~np.isfinite(array)) or np.any((array == 0.0) & np.signbit(array)):
                    raise MCoreV02AttemptArtifactValidationError(
                        f"{node_id} contains NaN, infinity, or negative zero"
                    )
                if array.flags.writeable or not array.flags.c_contiguous:
                    raise MCoreV02AttemptArtifactValidationError(
                        f"{node_id} did not reconstruct as frozen C-order array"
                    )
                result: object = array
            elif tag == "DATACLASS":
                node = _exact_keys(raw, ("fields", "id", "tag", "type"), name=node_id)
                dataclass_type = _DATACLASS_BY_TAG.get(node["type"])
                if dataclass_type is None:
                    raise MCoreV02AttemptArtifactValidationError(
                        f"{node_id} has an unknown dataclass tag"
                    )
                raw_fields = node["fields"]
                expected_names = tuple(field.name for field in fields(dataclass_type))
                if type(raw_fields) is not list or len(raw_fields) != len(expected_names):
                    raise MCoreV02AttemptArtifactValidationError(
                        f"{node_id} dataclass field count drifted"
                    )
                decoded_fields: dict[str, object] = {}
                observed_names: list[str] = []
                for pair in raw_fields:
                    if type(pair) is not list or len(pair) != 2 or type(pair[0]) is not str:
                        raise MCoreV02AttemptArtifactValidationError(
                            f"{node_id} has an invalid dataclass field entry"
                        )
                    field_name = pair[0]
                    observed_names.append(field_name)
                    decoded_fields[field_name] = self.decode_value(
                        pair[1], path=f"{node_id}.{field_name}"
                    )
                if tuple(observed_names) != expected_names or len(decoded_fields) != len(
                    expected_names
                ):
                    raise MCoreV02AttemptArtifactValidationError(
                        f"{node_id} dataclass fields or order drifted"
                    )
                try:
                    result = dataclass_type(**decoded_fields)
                except Exception as exc:
                    raise MCoreV02AttemptArtifactValidationError(
                        f"{node_id} failed typed dataclass reconstruction"
                    ) from exc
            elif tag in {"DICT", "MAPPING_PROXY"}:
                node = _exact_keys(raw, ("id", "items", "tag"), name=node_id)
                raw_items = node["items"]
                if type(raw_items) is not list:
                    raise MCoreV02AttemptArtifactValidationError(
                        f"{node_id} mapping items must be a list"
                    )
                rebuilt: dict[object, object] = {}
                for index, pair in enumerate(raw_items):
                    if type(pair) is not list or len(pair) != 2:
                        raise MCoreV02AttemptArtifactValidationError(
                            f"{node_id} mapping entry is invalid"
                        )
                    key = self.decode_value(pair[0], path=f"{node_id}.key[{index}]")
                    member = self.decode_value(pair[1], path=f"{node_id}.value[{index}]")
                    try:
                        duplicate = key in rebuilt
                    except TypeError as exc:
                        raise MCoreV02AttemptArtifactValidationError(
                            f"{node_id} mapping key is unhashable"
                        ) from exc
                    if duplicate:
                        raise MCoreV02AttemptArtifactValidationError(
                            f"{node_id} mapping contains a duplicate key"
                        )
                    rebuilt[key] = member
                result = MappingProxyType(rebuilt) if tag == "MAPPING_PROXY" else rebuilt
            elif tag in {"TUPLE", "LIST", "FROZENSET"}:
                node = _exact_keys(raw, ("id", "items", "tag"), name=node_id)
                raw_items = node["items"]
                if type(raw_items) is not list:
                    raise MCoreV02AttemptArtifactValidationError(
                        f"{node_id} sequence items must be a list"
                    )
                decoded_items = [
                    self.decode_value(member, path=f"{node_id}[{index}]")
                    for index, member in enumerate(raw_items)
                ]
                if tag == "TUPLE":
                    result = tuple(decoded_items)
                elif tag == "LIST":
                    result = decoded_items
                else:
                    if any(type(member) is not str for member in decoded_items):
                        raise MCoreV02AttemptArtifactValidationError(
                            f"{node_id} frozenset members must be strings"
                        )
                    if decoded_items != sorted(decoded_items) or len(set(decoded_items)) != len(
                        decoded_items
                    ):
                        raise MCoreV02AttemptArtifactValidationError(
                            f"{node_id} frozenset encoding is not canonical"
                        )
                    result = frozenset(decoded_items)
            else:
                raise MCoreV02AttemptArtifactValidationError(
                    f"{node_id} has an unknown or forbidden node tag"
                )
        finally:
            self.resolving.discard(node_id)
        self.resolved[node_id] = result
        return result

    def decode_roots(
        self,
    ) -> tuple[
        execution_attempt.BoundExecutionAttemptRecord,
        tuple[execution_attempt.BoundExecutionAttemptRecord, ...],
    ]:
        record = self.decode_value(
            self.root_values["attempt_record"], path="graph.roots.attempt_record"
        )
        parent_chain = self.decode_value(
            self.root_values["retry_parent_chain"], path="graph.roots.retry_parent_chain"
        )
        if type(record) is not execution_attempt.BoundExecutionAttemptRecord:
            raise MCoreV02AttemptArtifactValidationError("attempt-record root type drifted")
        if type(parent_chain) is not tuple or any(
            type(parent) is not execution_attempt.BoundExecutionAttemptRecord
            for parent in parent_chain
        ):
            raise MCoreV02AttemptArtifactValidationError("retry-parent-chain root type drifted")
        if frozenset(self.resolved) != frozenset(self.nodes):
            raise MCoreV02AttemptArtifactValidationError(
                "object graph contains an unreachable or unconsumed node"
            )
        if self.used_array_descriptors != set(self.array_descriptors):
            raise MCoreV02AttemptArtifactValidationError(
                "array graph contains an unreferenced descriptor"
            )
        return record, parent_chain


def _execution_reconstruction_spec(
    execution: bound_execution.BoundQueuedMatchedExecution,
) -> dict[str, object]:
    identity = execution.attempt_identity
    attempt_fields = {
        field_name: getattr(identity, field_name)
        for field_name in bound_execution.PRE_RESULT_ATTEMPT_DIGEST_FIELDS
        if field_name not in {"execution_scope", "semantic_sha256"}
    }
    return {
        "attempt_identity_fields": attempt_fields,
        "attempt_identity_sha256": identity.content_sha256,
        "constructor": "construct_m_core_v02_bound_execution",
        "execution_scope": identity.execution_scope,
        "execution_unit_id": execution.semantic_identity.roster_execution_unit_id,
        "operating_point_id": execution.semantic_identity.operating_point_id,
        "restriction_structure_id": execution.semantic_identity.restriction_structure_id,
        "semantic_sha256": execution.semantic_identity.content_sha256,
    }


def _reconstruct_execution(spec: object) -> bound_execution.BoundQueuedMatchedExecution:
    reconstruction = _exact_keys(
        spec,
        (
            "attempt_identity_fields",
            "attempt_identity_sha256",
            "constructor",
            "execution_scope",
            "execution_unit_id",
            "operating_point_id",
            "restriction_structure_id",
            "semantic_sha256",
        ),
        name="metadata.execution_reconstruction",
    )
    if reconstruction["constructor"] != "construct_m_core_v02_bound_execution":
        raise MCoreV02AttemptArtifactValidationError("execution constructor id drifted")
    if reconstruction["execution_scope"] != bound_execution.SOFTWARE_VERIFICATION_FIXTURE:
        raise MCoreV02AttemptArtifactValidationError("execution reconstruction scope drifted")
    attempt_fields = reconstruction["attempt_identity_fields"]
    expected_attempt_field_names = tuple(
        field_name
        for field_name in bound_execution.PRE_RESULT_ATTEMPT_DIGEST_FIELDS
        if field_name not in {"execution_scope", "semantic_sha256"}
    )
    if type(attempt_fields) is not dict or frozenset(attempt_fields) != frozenset(
        expected_attempt_field_names
    ):
        raise MCoreV02AttemptArtifactValidationError("attempt reconstruction fields drifted")
    for field_name, value in attempt_fields.items():
        if type(value) is not str:
            raise MCoreV02AttemptArtifactValidationError(
                f"attempt reconstruction field {field_name} must be a string"
            )
    for field_name in (
        "execution_unit_id",
        "operating_point_id",
        "restriction_structure_id",
    ):
        if type(reconstruction[field_name]) is not str:
            raise MCoreV02AttemptArtifactValidationError(
                f"execution reconstruction field {field_name} must be a string"
            )
    try:
        execution = bound_execution.construct_m_core_v02_bound_execution(
            reconstruction["execution_unit_id"],
            restriction_structure_id=reconstruction["restriction_structure_id"],
            operating_point_id=reconstruction["operating_point_id"],
            execution_scope=reconstruction["execution_scope"],
            **attempt_fields,
        )
        bound_execution.validate_m_core_v02_bound_execution(execution)
    except Exception as exc:
        raise MCoreV02AttemptArtifactValidationError(
            "canonical bound execution reconstruction failed"
        ) from exc
    if execution.semantic_identity.content_sha256 != _hex64(
        reconstruction["semantic_sha256"], name="metadata.semantic_sha256"
    ) or execution.attempt_identity.content_sha256 != _hex64(
        reconstruction["attempt_identity_sha256"], name="metadata.attempt_identity_sha256"
    ):
        raise MCoreV02AttemptArtifactValidationError(
            "reconstructed execution identity disagrees with metadata"
        )
    return execution


@dataclass(frozen=True, slots=True)
class MCoreV02AttemptArtifact:
    """In-memory exact artifact-file set; worker manifest is not completion."""

    files: Mapping[str, bytes]

    def __post_init__(self) -> None:
        if type(self.files) not in _EXACT_MAPPING_TYPES:
            raise TypeError("artifact files must be an exact dict or mappingproxy")
        if not self.files or not frozenset(self.files).issubset(_ALL_ALLOWED_FILES):
            raise MCoreV02AttemptArtifactValidationError("artifact file names are invalid")
        if WORKER_MANIFEST_FILE not in self.files:
            raise MCoreV02AttemptArtifactValidationError("artifact lacks worker manifest")
        frozen: dict[str, bytes] = {}
        for name, payload in self.files.items():
            if type(name) is not str or type(payload) is not bytes:
                raise TypeError("artifact names and payloads must be exact str/bytes")
            frozen[name] = payload
        object.__setattr__(self, "files", MappingProxyType(frozen))


@dataclass(frozen=True, slots=True)
class DecodedMCoreV02AttemptArtifact:
    execution: bound_execution.BoundQueuedMatchedExecution
    record: execution_attempt.BoundExecutionAttemptRecord
    retry_parent_chain: tuple[execution_attempt.BoundExecutionAttemptRecord, ...]
    stdout: bytes
    stderr: bytes
    failure_traceback_utf8: bytes | None
    failure_traceback_na_reason: str | None
    worker_manifest: Mapping[str, object]


def _validate_stream(payload: object, *, name: str, limit: int) -> bytes:
    if type(payload) is not bytes:
        raise TypeError(f"{name} must be exact bytes")
    if len(payload) > limit:
        raise MCoreV02AttemptArtifactEncodingError(f"{name} exceeds its byte limit")
    return payload


def encode_m_core_v02_attempt_artifact(
    execution: bound_execution.BoundQueuedMatchedExecution,
    record: execution_attempt.BoundExecutionAttemptRecord,
    *,
    stdout: bytes,
    stderr: bytes,
    failure_traceback_utf8: bytes | None,
    failure_traceback_na_reason: str | None,
    retry_parent_chain: tuple[execution_attempt.BoundExecutionAttemptRecord, ...] = (),
) -> MCoreV02AttemptArtifact:
    """Encode one validated SUCCESS or FAILED software-fixture attempt.

    A FAILED record requires the exact strict-UTF-8 traceback bytes whose digest
    is already bound by its failure evidence.  A SUCCESS record instead
    requires the explicit reason ``ATTEMPT_STATUS_SUCCESS`` and no traceback
    file.  ``None`` is therefore never used to masquerade as persisted evidence.
    """

    contract = load_m_core_v02_attempt_artifact_contract()
    if type(execution) is not bound_execution.BoundQueuedMatchedExecution:
        raise TypeError("execution must be an exact BoundQueuedMatchedExecution")
    if type(record) is not execution_attempt.BoundExecutionAttemptRecord:
        raise TypeError("record must be an exact BoundExecutionAttemptRecord")
    if type(retry_parent_chain) is not tuple:
        raise TypeError("retry_parent_chain must be an exact tuple")
    bound_execution.validate_m_core_v02_bound_execution(execution)
    execution_attempt.validate_m_core_v02_execution_attempt_record(
        execution,
        record,
        retry_parent_chain=retry_parent_chain,
    )
    stdout_bytes = _validate_stream(stdout, name="stdout", limit=_MAX_STREAM_BYTES)
    stderr_bytes = _validate_stream(stderr, name="stderr", limit=_MAX_STREAM_BYTES)

    traceback_bytes: bytes | None
    traceback_manifest: dict[str, object]
    if record.status is execution_attempt.ExecutionAttemptStatus.FAILED:
        if failure_traceback_na_reason is not None:
            raise MCoreV02AttemptArtifactEncodingError(
                "FAILED traceback cannot be replaced by an N/A reason"
            )
        if record.failure_evidence is None:
            raise MCoreV02AttemptArtifactEncodingError("FAILED record lacks failure evidence")
        traceback_bytes = _validate_stream(
            failure_traceback_utf8,
            name="failure traceback",
            limit=_MAX_TRACEBACK_BYTES,
        )
        if not traceback_bytes:
            raise MCoreV02AttemptArtifactEncodingError("FAILED traceback must not be empty")
        try:
            traceback_text = traceback_bytes.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise MCoreV02AttemptArtifactEncodingError(
                "FAILED traceback must be strict UTF-8"
            ) from exc
        if unicodedata.normalize("NFC", traceback_text) != traceback_text:
            raise MCoreV02AttemptArtifactEncodingError("FAILED traceback must be NFC-normalized")
        traceback_sha = _sha256(traceback_bytes)
        if traceback_sha != record.failure_evidence.traceback_sha256:
            raise MCoreV02AttemptArtifactEncodingError(
                "FAILED traceback bytes disagree with bound failure evidence"
            )
        traceback_manifest = {
            "availability": "PRESENT",
            "file": FAILURE_TRACEBACK_FILE,
            "sha256": traceback_sha,
        }
    else:
        if failure_traceback_utf8 is not None:
            raise MCoreV02AttemptArtifactEncodingError(
                "SUCCESS must not carry a failure traceback file"
            )
        if failure_traceback_na_reason != _SUCCESS_TRACEBACK_NA_REASON:
            raise MCoreV02AttemptArtifactEncodingError(
                "SUCCESS requires explicit ATTEMPT_STATUS_SUCCESS traceback N/A reason"
            )
        traceback_bytes = None
        traceback_manifest = {
            "availability": "NOT_APPLICABLE",
            "reason": _SUCCESS_TRACEBACK_NA_REASON,
        }

    encoder = _GraphEncoder()
    record_root = encoder.encode(record, path="record")
    parent_root = encoder.encode(retry_parent_chain, path="retry_parent_chain")
    graph, array_blob = encoder.finish(
        {"attempt_record": record_root, "retry_parent_chain": parent_root}
    )
    metadata = {
        "codec_config_sha256": contract.sha256,
        "execution_reconstruction": _execution_reconstruction_spec(execution),
        "graph": graph,
        "schema_id": _SCHEMA_ID,
    }
    metadata_bytes = _canonical_json_bytes(metadata)
    if len(metadata_bytes) > _MAX_JSON_BYTES:
        raise MCoreV02AttemptArtifactEncodingError("attempt metadata exceeds JSON byte limit")

    payload_files: dict[str, bytes] = {
        ATTEMPT_METADATA_FILE: metadata_bytes,
        ARRAY_BLOB_FILE: array_blob,
        STDOUT_FILE: stdout_bytes,
        STDERR_FILE: stderr_bytes,
    }
    if traceback_bytes is not None:
        payload_files[FAILURE_TRACEBACK_FILE] = traceback_bytes
    file_entries = [
        {"byte_length": len(payload), "name": name, "sha256": _sha256(payload)}
        for name, payload in payload_files.items()
    ]
    if record.status is execution_attempt.ExecutionAttemptStatus.SUCCESS:
        scientific_result: dict[str, object] = {
            "availability": "PRESENT",
            "sha256": record.scientific_result_payload_sha256,
        }
    else:
        scientific_result = {
            "availability": "NOT_APPLICABLE",
            "reason": _FAILED_SCIENTIFIC_NA_REASON,
        }
    manifest = {
        "attempt_identity_sha256": record.attempt_identity.content_sha256,
        "attempt_record_artifact_sha256": record.attempt_artifact_sha256,
        "attempt_status": record.status.value,
        "codec_config_sha256": contract.sha256,
        "completed_stage_ids": list(record.completed_stage_ids),
        "execution_authorized": False,
        "execution_scope": bound_execution.SOFTWARE_VERIFICATION_FIXTURE,
        "failure_traceback": traceback_manifest,
        "files": file_entries,
        "identity_phase": bound_execution.PRE_RESULT_IDENTITY_PHASE,
        "schema_id": _SCHEMA_ID,
        "scientific_result": scientific_result,
        "security_scope": SOFTWARE_FIXTURE_NONAUTHORITATIVE,
        "semantic_sha256": record.semantic_identity.content_sha256,
    }
    manifest_bytes = _canonical_json_bytes(manifest)
    all_files = dict(payload_files)
    all_files[WORKER_MANIFEST_FILE] = manifest_bytes
    return MCoreV02AttemptArtifact(MappingProxyType(all_files))


def _validate_manifest_files(
    manifest: dict[str, Any],
    files: Mapping[str, bytes],
) -> tuple[str, ...]:
    raw_entries = manifest["files"]
    if type(raw_entries) is not list:
        raise MCoreV02AttemptArtifactValidationError("manifest files must be an ordered list")
    status = manifest["attempt_status"]
    expected_payload_order = (
        (*_FIXED_PAYLOAD_ORDER, FAILURE_TRACEBACK_FILE)
        if status == execution_attempt.ExecutionAttemptStatus.FAILED.value
        else _FIXED_PAYLOAD_ORDER
    )
    if len(raw_entries) != len(expected_payload_order):
        raise MCoreV02AttemptArtifactValidationError("manifest payload-file count drifted")
    observed_names: list[str] = []
    for index, raw_entry in enumerate(raw_entries):
        entry = _exact_keys(
            raw_entry,
            ("byte_length", "name", "sha256"),
            name=f"manifest.files[{index}]",
        )
        name = entry["name"]
        if name != expected_payload_order[index]:
            raise MCoreV02AttemptArtifactValidationError("manifest file order or name drifted")
        payload = files.get(name)
        if type(payload) is not bytes:
            raise MCoreV02AttemptArtifactValidationError(f"missing exact payload file {name}")
        declared_byte_length = _exact_int(
            entry["byte_length"],
            name=f"manifest.files[{index}].byte_length",
        )
        if declared_byte_length != len(payload):
            raise MCoreV02AttemptArtifactValidationError(f"payload length drifted for {name}")
        if _hex64(entry["sha256"], name=f"manifest.files[{index}].sha256") != _sha256(payload):
            raise MCoreV02AttemptArtifactValidationError(f"payload SHA-256 drifted for {name}")
        observed_names.append(name)
    expected_all = frozenset((*expected_payload_order, WORKER_MANIFEST_FILE))
    if frozenset(files) != expected_all or len(files) != len(expected_all):
        raise MCoreV02AttemptArtifactValidationError(
            "artifact contains a missing, duplicate, conditional, or unknown file"
        )
    return tuple(observed_names)


def decode_m_core_v02_attempt_artifact(
    files: Mapping[str, bytes],
) -> DecodedMCoreV02AttemptArtifact:
    """Strictly decode, reconstruct, and publicly revalidate an artifact set."""

    contract = load_m_core_v02_attempt_artifact_contract()
    if type(files) not in _EXACT_MAPPING_TYPES:
        raise TypeError("files must be an exact dict or mappingproxy")
    if not files or not frozenset(files).issubset(_ALL_ALLOWED_FILES):
        raise MCoreV02AttemptArtifactValidationError("artifact contains an invalid file name")
    for name, payload in files.items():
        if type(name) is not str or type(payload) is not bytes:
            raise TypeError("artifact names and payloads must be exact str/bytes")
    manifest_bytes = files.get(WORKER_MANIFEST_FILE)
    if type(manifest_bytes) is not bytes:
        raise MCoreV02AttemptArtifactValidationError("worker manifest is absent")
    manifest = _decode_canonical_json(manifest_bytes, name="worker manifest")
    manifest = _exact_keys(
        manifest,
        (
            "attempt_identity_sha256",
            "attempt_record_artifact_sha256",
            "attempt_status",
            "codec_config_sha256",
            "completed_stage_ids",
            "execution_authorized",
            "execution_scope",
            "failure_traceback",
            "files",
            "identity_phase",
            "schema_id",
            "scientific_result",
            "security_scope",
            "semantic_sha256",
        ),
        name="worker manifest",
    )
    if manifest["schema_id"] != _SCHEMA_ID:
        raise MCoreV02AttemptArtifactValidationError("worker manifest schema id drifted")
    if manifest["codec_config_sha256"] != contract.sha256:
        raise MCoreV02AttemptArtifactValidationError("worker manifest codec binding drifted")
    if (
        manifest["execution_authorized"] is not False
        or manifest["execution_scope"] != bound_execution.SOFTWARE_VERIFICATION_FIXTURE
        or manifest["identity_phase"] != bound_execution.PRE_RESULT_IDENTITY_PHASE
        or manifest["security_scope"] != SOFTWARE_FIXTURE_NONAUTHORITATIVE
    ):
        raise MCoreV02AttemptArtifactValidationError(
            "worker manifest scope, phase, or authority drifted"
        )
    if manifest["attempt_status"] not in {
        execution_attempt.ExecutionAttemptStatus.SUCCESS.value,
        execution_attempt.ExecutionAttemptStatus.FAILED.value,
    }:
        raise MCoreV02AttemptArtifactValidationError("worker manifest status is invalid")
    _validate_manifest_files(manifest, files)
    if len(files[STDOUT_FILE]) > _MAX_STREAM_BYTES or len(files[STDERR_FILE]) > (_MAX_STREAM_BYTES):
        raise MCoreV02AttemptArtifactValidationError("stdout or stderr exceeds its byte limit")

    metadata_bytes = files[ATTEMPT_METADATA_FILE]
    metadata = _decode_canonical_json(metadata_bytes, name="attempt metadata")
    metadata = _exact_keys(
        metadata,
        ("codec_config_sha256", "execution_reconstruction", "graph", "schema_id"),
        name="attempt metadata",
    )
    if metadata["schema_id"] != _SCHEMA_ID or metadata["codec_config_sha256"] != contract.sha256:
        raise MCoreV02AttemptArtifactValidationError("attempt metadata identity drifted")
    decoder = _GraphDecoder(metadata["graph"], files[ARRAY_BLOB_FILE])
    record, retry_parent_chain = decoder.decode_roots()
    execution = _reconstruct_execution(metadata["execution_reconstruction"])
    try:
        execution_attempt.validate_m_core_v02_execution_attempt_record(
            execution,
            record,
            retry_parent_chain=retry_parent_chain,
        )
    except Exception as exc:
        raise MCoreV02AttemptArtifactValidationError(
            "reconstructed attempt failed the public upstream validator"
        ) from exc

    completed_stage_ids = manifest["completed_stage_ids"]
    if (
        type(completed_stage_ids) is not list
        or tuple(completed_stage_ids) != record.completed_stage_ids
    ):
        raise MCoreV02AttemptArtifactValidationError("manifest completed-stage prefix drifted")
    if (
        _hex64(manifest["semantic_sha256"], name="manifest.semantic_sha256")
        != record.semantic_identity.content_sha256
        or _hex64(manifest["attempt_identity_sha256"], name="manifest.attempt_identity_sha256")
        != record.attempt_identity.content_sha256
        or _hex64(
            manifest["attempt_record_artifact_sha256"],
            name="manifest.attempt_record_artifact_sha256",
        )
        != record.attempt_artifact_sha256
        or manifest["attempt_status"] != record.status.value
    ):
        raise MCoreV02AttemptArtifactValidationError(
            "worker manifest disagrees with reconstructed attempt identity or record"
        )
    if (
        execution.semantic_identity.content_sha256 != record.semantic_identity.content_sha256
        or execution.attempt_identity.content_sha256 != record.attempt_identity.content_sha256
    ):
        raise MCoreV02AttemptArtifactValidationError(
            "canonical execution reconstruction disagrees with record identities"
        )

    scientific = manifest["scientific_result"]
    traceback_state = manifest["failure_traceback"]
    failure_traceback: bytes | None
    traceback_na_reason: str | None
    if record.status is execution_attempt.ExecutionAttemptStatus.SUCCESS:
        scientific_object = _exact_keys(
            scientific,
            ("availability", "sha256"),
            name="manifest.scientific_result",
        )
        if (
            scientific_object["availability"] != "PRESENT"
            or _hex64(scientific_object["sha256"], name="manifest.scientific_result.sha256")
            != record.scientific_result_payload_sha256
        ):
            raise MCoreV02AttemptArtifactValidationError("SUCCESS scientific result drifted")
        traceback_object = _exact_keys(
            traceback_state,
            ("availability", "reason"),
            name="manifest.failure_traceback",
        )
        if (
            traceback_object["availability"] != "NOT_APPLICABLE"
            or traceback_object["reason"] != _SUCCESS_TRACEBACK_NA_REASON
        ):
            raise MCoreV02AttemptArtifactValidationError("SUCCESS traceback N/A state drifted")
        failure_traceback = None
        traceback_na_reason = _SUCCESS_TRACEBACK_NA_REASON
    else:
        scientific_object = _exact_keys(
            scientific,
            ("availability", "reason"),
            name="manifest.scientific_result",
        )
        if (
            scientific_object["availability"] != "NOT_APPLICABLE"
            or scientific_object["reason"] != _FAILED_SCIENTIFIC_NA_REASON
            or record.scientific_result_payload_sha256 is not None
        ):
            raise MCoreV02AttemptArtifactValidationError(
                "FAILED attempt acquired a scientific result"
            )
        traceback_object = _exact_keys(
            traceback_state,
            ("availability", "file", "sha256"),
            name="manifest.failure_traceback",
        )
        if (
            traceback_object["availability"] != "PRESENT"
            or traceback_object["file"] != FAILURE_TRACEBACK_FILE
            or record.failure_evidence is None
        ):
            raise MCoreV02AttemptArtifactValidationError("FAILED traceback state drifted")
        failure_traceback = files[FAILURE_TRACEBACK_FILE]
        if not failure_traceback or len(failure_traceback) > _MAX_TRACEBACK_BYTES:
            raise MCoreV02AttemptArtifactValidationError("FAILED traceback size is invalid")
        try:
            traceback_text = failure_traceback.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise MCoreV02AttemptArtifactValidationError(
                "FAILED traceback is not strict UTF-8"
            ) from exc
        if unicodedata.normalize("NFC", traceback_text) != traceback_text:
            raise MCoreV02AttemptArtifactValidationError("FAILED traceback is not NFC-normalized")
        traceback_sha = _sha256(failure_traceback)
        if (
            _hex64(traceback_object["sha256"], name="manifest.failure_traceback.sha256")
            != traceback_sha
            or traceback_sha != record.failure_evidence.traceback_sha256
        ):
            raise MCoreV02AttemptArtifactValidationError(
                "FAILED traceback bytes disagree with bound failure evidence"
            )
        traceback_na_reason = None

    frozen_manifest = _deep_freeze_json(manifest)
    if type(frozen_manifest) is not _MAPPING_PROXY_TYPE:
        raise AssertionError("freezing manifest must yield mappingproxy")
    return DecodedMCoreV02AttemptArtifact(
        execution=execution,
        record=record,
        retry_parent_chain=retry_parent_chain,
        stdout=files[STDOUT_FILE],
        stderr=files[STDERR_FILE],
        failure_traceback_utf8=failure_traceback,
        failure_traceback_na_reason=traceback_na_reason,
        worker_manifest=frozen_manifest,
    )


def _is_reparse_or_symlink(path: Path) -> bool:
    metadata = path.lstat()
    if stat.S_ISLNK(metadata.st_mode):
        return True
    return bool(getattr(metadata, "st_file_attributes", 0) & _WINDOWS_REPARSE_ATTRIBUTE)


def _validate_exact_absolute_target(path: object, *, must_exist: bool) -> Path:
    if type(path) is not _PATH_TYPE:
        raise TypeError("artifact directory must be an exact platform Path")
    if not path.is_absolute() or path != Path(os.path.abspath(path)):
        raise MCoreV02AttemptArtifactPersistenceError(
            "artifact directory must be an exact normalized absolute path"
        )
    candidate = path
    ancestor = candidate if must_exist else candidate.parent
    if not ancestor.exists():
        raise MCoreV02AttemptArtifactPersistenceError("artifact directory parent is absent")
    current = ancestor
    while True:
        if _is_reparse_or_symlink(current):
            raise MCoreV02AttemptArtifactPersistenceError(
                "symlink or reparse path components are forbidden"
            )
        if current.parent == current:
            break
        current = current.parent
    return candidate


def write_m_core_v02_attempt_artifact(
    target_directory: Path,
    artifact: MCoreV02AttemptArtifact,
) -> None:
    """Exclusive-create a non-authoritative local software-fixture directory.

    Existing targets are never overwritten.  A failure leaves any partial
    directory in place for forensic inspection; this function does not emit a
    receiver completion marker and must not be used as a formal receiver.
    """

    load_m_core_v02_attempt_artifact_contract()
    if type(artifact) is not MCoreV02AttemptArtifact:
        raise TypeError("artifact must be an exact MCoreV02AttemptArtifact")
    MCoreV02AttemptArtifact.__post_init__(artifact)
    decode_m_core_v02_attempt_artifact(artifact.files)
    target = _validate_exact_absolute_target(target_directory, must_exist=False)
    try:
        target.mkdir(mode=0o700, parents=False, exist_ok=False)
    except OSError as exc:
        raise MCoreV02AttemptArtifactPersistenceError(
            "exclusive artifact-directory creation failed"
        ) from exc
    if _is_reparse_or_symlink(target):
        raise MCoreV02AttemptArtifactPersistenceError(
            "new artifact directory unexpectedly became a reparse point"
        )
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    flags |= getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    try:
        for name, payload in artifact.files.items():
            if name not in _ALL_ALLOWED_FILES or Path(name).name != name:
                raise MCoreV02AttemptArtifactPersistenceError("unsafe artifact file name")
            output = target / name
            descriptor = os.open(output, flags, 0o600)
            try:
                view = memoryview(payload)
                written = 0
                while written < len(view):
                    count = os.write(descriptor, view[written:])
                    if count <= 0:
                        raise MCoreV02AttemptArtifactPersistenceError(
                            "artifact file write made no progress"
                        )
                    written += count
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
    except OSError as exc:
        raise MCoreV02AttemptArtifactPersistenceError(
            "exclusive artifact-file creation failed; partial directory retained"
        ) from exc


def read_m_core_v02_attempt_artifact_directory(
    target_directory: Path,
) -> DecodedMCoreV02AttemptArtifact:
    """Read and validate one exact non-authoritative software-fixture directory."""

    load_m_core_v02_attempt_artifact_contract()
    target = _validate_exact_absolute_target(target_directory, must_exist=True)
    if not target.is_dir() or _is_reparse_or_symlink(target):
        raise MCoreV02AttemptArtifactPersistenceError(
            "artifact target must be a non-reparse directory"
        )
    observed_names = {entry.name for entry in target.iterdir()}
    if not observed_names or not observed_names.issubset(_ALL_ALLOWED_FILES):
        raise MCoreV02AttemptArtifactPersistenceError(
            "artifact directory contains an unknown or missing file set"
        )
    payloads: dict[str, bytes] = {}
    for name in (*_FIXED_PAYLOAD_ORDER, FAILURE_TRACEBACK_FILE, WORKER_MANIFEST_FILE):
        if name not in observed_names:
            continue
        path = target / name
        metadata = path.lstat()
        if (
            _is_reparse_or_symlink(path)
            or not stat.S_ISREG(metadata.st_mode)
            or metadata.st_nlink != 1
        ):
            raise MCoreV02AttemptArtifactPersistenceError(
                f"artifact member {name} is not one regular single-link file"
            )
        payloads[name] = path.read_bytes()
    return decode_m_core_v02_attempt_artifact(payloads)


__all__ = [
    "ARRAY_BLOB_FILE",
    "ATTEMPT_METADATA_FILE",
    "DecodedMCoreV02AttemptArtifact",
    "FAILURE_TRACEBACK_FILE",
    "M_CORE_V02_ATTEMPT_ARTIFACT_CONFIG_PATH",
    "M_CORE_V02_ATTEMPT_ARTIFACT_CONFIG_SHA256",
    "M_CORE_V02_ATTEMPT_ARTIFACT_STATUS",
    "MCoreV02AttemptArtifact",
    "MCoreV02AttemptArtifactConfigurationError",
    "MCoreV02AttemptArtifactContract",
    "MCoreV02AttemptArtifactEncodingError",
    "MCoreV02AttemptArtifactPersistenceError",
    "MCoreV02AttemptArtifactValidationError",
    "SOFTWARE_FIXTURE_NONAUTHORITATIVE",
    "STDERR_FILE",
    "STDOUT_FILE",
    "WORKER_MANIFEST_FILE",
    "decode_m_core_v02_attempt_artifact",
    "encode_m_core_v02_attempt_artifact",
    "load_m_core_v02_attempt_artifact_contract",
    "read_m_core_v02_attempt_artifact_directory",
    "validate_m_core_v02_attempt_artifact_contract",
    "write_m_core_v02_attempt_artifact",
]
