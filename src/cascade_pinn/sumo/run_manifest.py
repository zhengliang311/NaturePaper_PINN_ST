"""Immutable launch and completion manifests for the T2 SUMO evidence chain."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import PurePosixPath

from .event_schedule import _sha256_hex
from .model import _identifier, _strict_nonnegative_int, _strict_positive_int


PLAN_TEMPLATE_SCHEMA_VERSION = "2.0.0"
EXECUTION_TRACE_SCHEMA_VERSION = "1.0.0"
LAUNCH_ARTIFACT_NAME = "launch_manifest.json"
COMPLETION_ARTIFACT_NAME = "completion_manifest.json"
ALLOWED_ARM_IDS = frozenset({"EVENT", "NO_EVENT"})
ALLOWED_SEVERITY_IDS = frozenset(
    {
        "PARTIAL_ONE_OF_TWO_LANES",
        "FULL_TWO_OF_TWO_LANES",
    }
)
PASS_CRITICAL_OUTPUT_PATHS = frozenset(
    {
        LAUNCH_ARTIFACT_NAME,
        "runtime_option_readback.json",
        "prelaunch_traci_trace.jsonl",
        "baseline_state_binding.json",
        "adapter_plan_template.json",
        "adapter_execution_trace.jsonl",
        "vehicle_ledger.csv",
        "tls_trace.csv",
        "movement_interval.csv",
        "lane_interval.csv",
        "event_trace.csv",
        "event_lane_state.csv",
        "grandfather_state_trace.csv",
        "terminal_state_audit.json",
        "traci_emergency_stop_trace.csv",
        "native_statistic_safety.json",
        "route_decision.csv",
        "summary.xml",
        "tripinfo.xml",
        "statistic-output.xml",
        "stdout.log",
        "stderr.log",
    }
)

_LAUNCH_KEYS = frozenset(
    {
        "run_id",
        "source_commit",
        "contract_sha256",
        "config_sha256",
        "compiled_network_sha256",
        "route_sha256",
        "environment_sha256",
        "runtime_option_lock_sha256",
        "runtime_option_readback_sha256",
        "prelaunch_traci_trace_record_count",
        "prelaunch_traci_trace_head_sha256",
        "mapping_bundle_sha256",
        "baseline_state_sha256",
        "expected_lane_states_sha256",
        "plan_template_schema",
        "execution_trace_schema",
        "adapter_plan_template_sha256",
        "seed",
        "scenario_pair_id",
        "arm_id",
        "severity_id",
        "started_at_utc",
        "launch_manifest_sha256",
    }
)
_COMPLETION_KEYS = frozenset(
    {
        "run_id",
        "launch_manifest_sha256",
        "ended_at_utc",
        "exit_code",
        "completion_status",
        "execution_trace_schema",
        "adapter_execution_trace_record_count",
        "adapter_execution_trace_head_sha256",
        "terminal_state_audit_sha256_or_null",
        "statistic_output_sha256_or_null",
        "output_file_hashes",
        "hard_gate_summary",
        "completion_manifest_sha256",
    }
)
_AVAILABILITY_KEYS = frozenset({"sha256", "reason"})
_OUTPUT_HASH_KEYS = frozenset({"relative_path", "sha256"})
_GATE_KEYS = frozenset({"gate_id", "status", "reason_code"})
_UTC_PATTERN = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
    flags=re.ASCII,
)
_REASON_CODE_PATTERN = re.compile(r"[A-Z][A-Z0-9_]{0,95}", flags=re.ASCII)
_MAX_SIGNED_32 = 2**31 - 1


class ManifestError(ValueError):
    """Raised when manifest evidence is absent, forged, or non-canonical."""


class CompletionStatus(str, Enum):
    COMPLETED_PASS = "COMPLETED_PASS"
    COMPLETED_HARD_FAILURE = "COMPLETED_HARD_FAILURE"
    PROCESS_ABORTED_WITH_PARTIAL_EVIDENCE = (
        "PROCESS_ABORTED_WITH_PARTIAL_EVIDENCE"
    )


class HardGateStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    NOT_EVALUATED = "NOT_EVALUATED"


class MissingArtifactReason(str, Enum):
    NOT_PRODUCED_BEFORE_PROCESS_ABORT = "NOT_PRODUCED_BEFORE_PROCESS_ABORT"
    WRITE_OR_FLUSH_FAILED = "WRITE_OR_FLUSH_FAILED"
    NATIVE_OUTPUT_NOT_CLOSED = "NATIVE_OUTPUT_NOT_CLOSED"
    ARTIFACT_VALIDATION_FAILED = "ARTIFACT_VALIDATION_FAILED"
    HASH_UNAVAILABLE = "HASH_UNAVAILABLE"


def _canonical_json_bytes(payload: object) -> bytes:
    return (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("ascii")


def _exact_keys(payload: object, expected: frozenset[str], *, name: str) -> dict:
    if type(payload) is not dict:
        raise ManifestError(f"{name} must be an exact JSON object")
    actual = frozenset(payload)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        raise ManifestError(
            f"{name} keys differ from the frozen schema; "
            f"missing={missing!r}, extra={extra!r}"
        )
    return payload


def _reject_json_constant(value: str) -> None:
    raise ManifestError(f"non-finite JSON constant is forbidden: {value}")


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ManifestError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _decode_json_artifact(raw: object, *, name: str) -> dict[str, object]:
    if type(raw) is not bytes or not raw:
        raise ManifestError(f"{name} must be non-empty exact bytes")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ManifestError(f"{name} must not contain a UTF-8 BOM")
    if b"\r" in raw:
        raise ManifestError(f"{name} must use LF and must not contain CR")
    if not raw.endswith(b"\n"):
        raise ManifestError(f"{name} must end in exactly one LF")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise ManifestError(f"{name} is not strict UTF-8") from error
    try:
        payload = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_constant,
        )
    except json.JSONDecodeError as error:
        raise ManifestError(f"{name} is not valid JSON") from error
    if type(payload) is not dict:
        raise ManifestError(f"{name} root must be an exact JSON object")
    return payload


def _git_commit(value: object) -> str:
    if type(value) is not str or len(value) != 40:
        raise ValueError("source_commit must be a 40-character lowercase Git hash")
    if any(character not in "0123456789abcdef" for character in value):
        raise ValueError("source_commit must be a 40-character lowercase Git hash")
    return value


def _utc_timestamp(value: object, *, name: str) -> str:
    if type(value) is not str or _UTC_PATTERN.fullmatch(value) is None:
        raise ValueError(f"{name} must be canonical UTC YYYY-MM-DDTHH:MM:SSZ")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
    except ValueError as error:
        raise ValueError(f"{name} is not a valid canonical UTC timestamp") from error
    if parsed.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        raise ValueError(f"{name} is not a canonical UTC timestamp")
    return value


def _strict_exit_code(value: object) -> int:
    if type(value) is not int:
        raise TypeError("exit_code must be an exact int")
    if value < -_MAX_SIGNED_32 - 1 or value > _MAX_SIGNED_32:
        raise ValueError("exit_code must fit a signed 32-bit integer")
    return value


def _exact_nonnegative_int(value: object, *, name: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact int")
    return _strict_nonnegative_int(value, name=name)


def _exact_positive_int(value: object, *, name: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact int")
    return _strict_positive_int(value, name=name)


def _relative_path(value: object) -> str:
    if type(value) is not str or not value:
        raise ValueError("relative_path must be a non-empty exact str")
    if unicodedata.normalize("NFC", value) != value:
        raise ValueError("relative_path must be NFC-normalized")
    if "\\" in value or ":" in value:
        raise ValueError("relative_path must use safe POSIX relative syntax")
    if any(
        character.isspace() or unicodedata.category(character).startswith("C")
        for character in value
    ):
        raise ValueError("relative_path must not contain whitespace or controls")
    path = PurePosixPath(value)
    if (
        not path.parts
        or path.is_absolute()
        or any(part in {"", ".", ".."} for part in path.parts)
    ):
        raise ValueError("relative_path must not be absolute or contain dot segments")
    if path.as_posix() != value:
        raise ValueError("relative_path must already be in canonical POSIX form")
    return value


def _reason_code(value: object, *, name: str) -> str:
    if type(value) is not str or _REASON_CODE_PATTERN.fullmatch(value) is None:
        raise ValueError(f"{name} must be a canonical uppercase reason code")
    return value


@dataclass(frozen=True, slots=True)
class ManifestArtifactReceipt:
    artifact_name: str
    byte_count: int
    sha256: str
    flush_sequence: int
    acknowledged: bool
    closed: bool

    def __post_init__(self) -> None:
        if type(self.artifact_name) is not str:
            raise TypeError("artifact_name must be an exact str")
        if self.artifact_name not in {
            LAUNCH_ARTIFACT_NAME,
            COMPLETION_ARTIFACT_NAME,
        }:
            raise ValueError("artifact_name is not a frozen manifest artifact")
        object.__setattr__(
            self,
            "byte_count",
            _exact_positive_int(self.byte_count, name="byte_count"),
        )
        object.__setattr__(
            self,
            "sha256",
            _sha256_hex(self.sha256, name="sha256"),
        )
        object.__setattr__(
            self,
            "flush_sequence",
            _exact_nonnegative_int(self.flush_sequence, name="flush_sequence"),
        )
        if type(self.acknowledged) is not bool or type(self.closed) is not bool:
            raise TypeError("acknowledged and closed must be exact bool values")
        if not self.acknowledged or not self.closed:
            raise ValueError("manifest artifact must be closed and durably acknowledged")

    def assert_binds(self, raw: bytes, *, artifact_name: str) -> None:
        if self.artifact_name != artifact_name:
            raise ManifestError("durable receipt names a different manifest artifact")
        if self.byte_count != len(raw):
            raise ManifestError("durable receipt byte count does not bind the artifact")
        if self.sha256 != hashlib.sha256(raw).hexdigest():
            raise ManifestError("durable receipt hash does not bind the artifact")


@dataclass(frozen=True, slots=True)
class LaunchManifest:
    run_id: str
    source_commit: str
    contract_sha256: str
    config_sha256: str
    compiled_network_sha256: str
    route_sha256: str
    environment_sha256: str
    runtime_option_lock_sha256: str
    runtime_option_readback_sha256: str
    prelaunch_traci_trace_record_count: int
    prelaunch_traci_trace_head_sha256: str
    mapping_bundle_sha256: str
    baseline_state_sha256: str
    expected_lane_states_sha256: str
    plan_template_schema: str
    execution_trace_schema: str
    adapter_plan_template_sha256: str
    seed: int
    scenario_pair_id: str
    arm_id: str
    severity_id: str
    started_at_utc: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "run_id", _identifier(self.run_id, name="run_id"))
        object.__setattr__(self, "source_commit", _git_commit(self.source_commit))
        for name in (
            "contract_sha256",
            "config_sha256",
            "compiled_network_sha256",
            "route_sha256",
            "environment_sha256",
            "runtime_option_lock_sha256",
            "runtime_option_readback_sha256",
            "prelaunch_traci_trace_head_sha256",
            "mapping_bundle_sha256",
            "baseline_state_sha256",
            "expected_lane_states_sha256",
            "adapter_plan_template_sha256",
        ):
            object.__setattr__(self, name, _sha256_hex(getattr(self, name), name=name))
        object.__setattr__(
            self,
            "prelaunch_traci_trace_record_count",
            _exact_positive_int(
                self.prelaunch_traci_trace_record_count,
                name="prelaunch_traci_trace_record_count",
            ),
        )
        if self.plan_template_schema != PLAN_TEMPLATE_SCHEMA_VERSION:
            raise ValueError("plan_template_schema must be exactly 2.0.0")
        if self.execution_trace_schema != EXECUTION_TRACE_SCHEMA_VERSION:
            raise ValueError("execution_trace_schema must be exactly 1.0.0")
        object.__setattr__(self, "seed", _exact_positive_int(self.seed, name="seed"))
        object.__setattr__(
            self,
            "scenario_pair_id",
            _identifier(self.scenario_pair_id, name="scenario_pair_id"),
        )
        if type(self.arm_id) is not str or self.arm_id not in ALLOWED_ARM_IDS:
            raise ValueError(f"arm_id must be one of {sorted(ALLOWED_ARM_IDS)!r}")
        if (
            type(self.severity_id) is not str
            or self.severity_id not in ALLOWED_SEVERITY_IDS
        ):
            raise ValueError(
                f"severity_id must be one of {sorted(ALLOWED_SEVERITY_IDS)!r}"
            )
        object.__setattr__(
            self,
            "started_at_utc",
            _utc_timestamp(self.started_at_utc, name="started_at_utc"),
        )

    def payload_without_self_hash(self) -> dict[str, object]:
        return {
            "adapter_plan_template_sha256": self.adapter_plan_template_sha256,
            "arm_id": self.arm_id,
            "baseline_state_sha256": self.baseline_state_sha256,
            "compiled_network_sha256": self.compiled_network_sha256,
            "config_sha256": self.config_sha256,
            "contract_sha256": self.contract_sha256,
            "environment_sha256": self.environment_sha256,
            "execution_trace_schema": self.execution_trace_schema,
            "expected_lane_states_sha256": self.expected_lane_states_sha256,
            "mapping_bundle_sha256": self.mapping_bundle_sha256,
            "plan_template_schema": self.plan_template_schema,
            "prelaunch_traci_trace_head_sha256": (
                self.prelaunch_traci_trace_head_sha256
            ),
            "prelaunch_traci_trace_record_count": (
                self.prelaunch_traci_trace_record_count
            ),
            "route_sha256": self.route_sha256,
            "run_id": self.run_id,
            "runtime_option_lock_sha256": self.runtime_option_lock_sha256,
            "runtime_option_readback_sha256": self.runtime_option_readback_sha256,
            "scenario_pair_id": self.scenario_pair_id,
            "seed": self.seed,
            "severity_id": self.severity_id,
            "source_commit": self.source_commit,
            "started_at_utc": self.started_at_utc,
        }

    @property
    def launch_manifest_sha256(self) -> str:
        return hashlib.sha256(
            _canonical_json_bytes(self.payload_without_self_hash())
        ).hexdigest()

    def artifact_payload(self) -> dict[str, object]:
        return {
            **self.payload_without_self_hash(),
            "launch_manifest_sha256": self.launch_manifest_sha256,
        }

    def canonical_json_bytes(self) -> bytes:
        return _canonical_json_bytes(self.artifact_payload())


@dataclass(frozen=True, slots=True)
class VerifiedLaunchManifest:
    manifest: LaunchManifest
    artifact_bytes: bytes
    durable_receipt: ManifestArtifactReceipt

    def __post_init__(self) -> None:
        if type(self.manifest) is not LaunchManifest:
            raise TypeError("manifest must be an exact LaunchManifest")
        if type(self.artifact_bytes) is not bytes:
            raise TypeError("artifact_bytes must be exact bytes")
        if type(self.durable_receipt) is not ManifestArtifactReceipt:
            raise TypeError("durable_receipt must be an exact ManifestArtifactReceipt")
        if self.artifact_bytes != self.manifest.canonical_json_bytes():
            raise ManifestError("launch artifact bytes do not match the immutable manifest")
        self.durable_receipt.assert_binds(
            self.artifact_bytes,
            artifact_name=LAUNCH_ARTIFACT_NAME,
        )

    @property
    def artifact_sha256(self) -> str:
        return self.durable_receipt.sha256


@dataclass(frozen=True, slots=True, order=True)
class OutputFileHash:
    relative_path: str
    sha256: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "relative_path", _relative_path(self.relative_path))
        object.__setattr__(
            self,
            "sha256",
            _sha256_hex(self.sha256, name="output file sha256"),
        )
        if self.relative_path == COMPLETION_ARTIFACT_NAME:
            raise ValueError("completion manifest cannot include its circular file hash")

    def payload(self) -> dict[str, str]:
        return {"relative_path": self.relative_path, "sha256": self.sha256}


@dataclass(frozen=True, slots=True)
class ArtifactAvailability:
    sha256: str | None
    reason: MissingArtifactReason | None

    def __post_init__(self) -> None:
        if self.sha256 is None:
            if type(self.reason) is not MissingArtifactReason:
                raise TypeError("missing artifact requires an exact missing reason")
            return
        object.__setattr__(
            self,
            "sha256",
            _sha256_hex(self.sha256, name="available artifact sha256"),
        )
        if self.reason is not None:
            raise ValueError("available artifact must have a null missing reason")

    @classmethod
    def available(cls, sha256: str) -> ArtifactAvailability:
        return cls(sha256=sha256, reason=None)

    @classmethod
    def missing(cls, reason: MissingArtifactReason) -> ArtifactAvailability:
        return cls(sha256=None, reason=reason)

    @property
    def is_available(self) -> bool:
        return self.sha256 is not None

    def payload(self) -> dict[str, str | None]:
        return {
            "reason": None if self.reason is None else self.reason.value,
            "sha256": self.sha256,
        }


@dataclass(frozen=True, slots=True, order=True)
class HardGateResult:
    gate_id: str
    status: HardGateStatus
    reason_code: str | None = None

    def __post_init__(self) -> None:
        gate_id = _identifier(self.gate_id, name="gate_id")
        if type(self.status) is not HardGateStatus:
            raise TypeError("status must be an exact HardGateStatus")
        if self.status is HardGateStatus.PASS:
            if self.reason_code is not None:
                raise ValueError("PASS hard gate must have a null reason_code")
        else:
            object.__setattr__(
                self,
                "reason_code",
                _reason_code(self.reason_code, name="reason_code"),
            )
        object.__setattr__(self, "gate_id", gate_id)

    def payload(self) -> dict[str, str | None]:
        return {
            "gate_id": self.gate_id,
            "reason_code": self.reason_code,
            "status": self.status.value,
        }


def _rebuild_outputs(values: object) -> tuple[OutputFileHash, ...]:
    if type(values) is not tuple:
        raise TypeError("output_file_hashes must be a tuple")
    if any(type(value) is not OutputFileHash for value in values):
        raise TypeError("output_file_hashes must contain exact OutputFileHash values")
    rebuilt = tuple(OutputFileHash(value.relative_path, value.sha256) for value in values)
    if rebuilt != tuple(sorted(rebuilt, key=lambda item: item.relative_path)):
        raise ValueError("output_file_hashes must be sorted by relative_path")
    folded_paths = [item.relative_path.casefold() for item in rebuilt]
    if len(folded_paths) != len(set(folded_paths)):
        raise ValueError("output_file_hashes must not contain duplicate paths")
    return rebuilt


def _rebuild_gates(values: object) -> tuple[HardGateResult, ...]:
    if type(values) is not tuple:
        raise TypeError("hard_gate_summary must be a tuple")
    if not values:
        raise ValueError("hard_gate_summary must not be empty")
    if any(type(value) is not HardGateResult for value in values):
        raise TypeError("hard_gate_summary must contain exact HardGateResult values")
    rebuilt = tuple(
        HardGateResult(value.gate_id, value.status, value.reason_code)
        for value in values
    )
    if rebuilt != tuple(sorted(rebuilt, key=lambda item: item.gate_id)):
        raise ValueError("hard_gate_summary must be sorted by gate_id")
    folded_ids = [item.gate_id.casefold() for item in rebuilt]
    if len(folded_ids) != len(set(folded_ids)):
        raise ValueError("hard_gate_summary must not contain duplicate gate ids")
    return rebuilt


@dataclass(frozen=True, slots=True)
class CompletionManifest:
    launch: VerifiedLaunchManifest
    ended_at_utc: str
    exit_code: int
    completion_status: CompletionStatus
    execution_trace_schema: str
    adapter_execution_trace_record_count: int
    adapter_execution_trace_head_sha256: str
    terminal_state_audit: ArtifactAvailability
    statistic_output: ArtifactAvailability
    output_file_hashes: tuple[OutputFileHash, ...]
    hard_gate_summary: tuple[HardGateResult, ...]

    def __post_init__(self) -> None:
        if type(self.launch) is not VerifiedLaunchManifest:
            raise TypeError("launch must be an exact VerifiedLaunchManifest")
        ended = _utc_timestamp(self.ended_at_utc, name="ended_at_utc")
        if ended < self.launch.manifest.started_at_utc:
            raise ValueError("ended_at_utc must not precede started_at_utc")
        object.__setattr__(self, "ended_at_utc", ended)
        object.__setattr__(self, "exit_code", _strict_exit_code(self.exit_code))
        if type(self.completion_status) is not CompletionStatus:
            raise TypeError("completion_status must be an exact CompletionStatus")
        if self.execution_trace_schema != EXECUTION_TRACE_SCHEMA_VERSION:
            raise ValueError("execution_trace_schema must be exactly 1.0.0")
        count = _exact_nonnegative_int(
            self.adapter_execution_trace_record_count,
            name="adapter_execution_trace_record_count",
        )
        object.__setattr__(self, "adapter_execution_trace_record_count", count)
        head = _sha256_hex(
            self.adapter_execution_trace_head_sha256,
            name="adapter_execution_trace_head_sha256",
        )
        object.__setattr__(self, "adapter_execution_trace_head_sha256", head)
        if count == 0 and head != self.launch.manifest.adapter_plan_template_sha256:
            raise ValueError("zero-record trace head must equal its plan-template genesis")
        if type(self.terminal_state_audit) is not ArtifactAvailability:
            raise TypeError("terminal_state_audit must be exact ArtifactAvailability")
        if type(self.statistic_output) is not ArtifactAvailability:
            raise TypeError("statistic_output must be exact ArtifactAvailability")
        terminal = ArtifactAvailability(
            self.terminal_state_audit.sha256,
            self.terminal_state_audit.reason,
        )
        statistic = ArtifactAvailability(
            self.statistic_output.sha256,
            self.statistic_output.reason,
        )
        outputs = _rebuild_outputs(self.output_file_hashes)
        gates = _rebuild_gates(self.hard_gate_summary)
        object.__setattr__(self, "terminal_state_audit", terminal)
        object.__setattr__(self, "statistic_output", statistic)
        object.__setattr__(self, "output_file_hashes", outputs)
        object.__setattr__(self, "hard_gate_summary", gates)
        self._assert_artifact_bindings()
        self._assert_status_consistency()

    @property
    def run_id(self) -> str:
        return self.launch.manifest.run_id

    @property
    def launch_manifest_sha256(self) -> str:
        return self.launch.manifest.launch_manifest_sha256

    def _assert_artifact_bindings(self) -> None:
        by_path = {item.relative_path: item.sha256 for item in self.output_file_hashes}
        if by_path.get(LAUNCH_ARTIFACT_NAME) != self.launch.artifact_sha256:
            raise ValueError("output hashes must bind the exact immutable launch bytes")
        for path, availability in (
            ("terminal_state_audit.json", self.terminal_state_audit),
            ("statistic-output.xml", self.statistic_output),
        ):
            listed = by_path.get(path)
            if availability.is_available and listed != availability.sha256:
                raise ValueError(f"{path} availability and output hash disagree")
            if not availability.is_available and listed is not None:
                raise ValueError(f"{path} cannot be listed when its hash is unavailable")

    def _assert_status_consistency(self) -> None:
        statuses = tuple(gate.status for gate in self.hard_gate_summary)
        if self.completion_status is CompletionStatus.COMPLETED_PASS:
            if self.exit_code != 0:
                raise ValueError("COMPLETED_PASS requires exit_code zero")
            if self.adapter_execution_trace_record_count == 0:
                raise ValueError("COMPLETED_PASS requires a non-empty execution trace")
            if not self.terminal_state_audit.is_available:
                raise ValueError("COMPLETED_PASS requires terminal-state evidence")
            if not self.statistic_output.is_available:
                raise ValueError("COMPLETED_PASS requires native statistic evidence")
            if any(status is not HardGateStatus.PASS for status in statuses):
                raise ValueError("COMPLETED_PASS requires every hard gate to PASS")
            paths = {item.relative_path for item in self.output_file_hashes}
            missing = sorted(PASS_CRITICAL_OUTPUT_PATHS - paths)
            if missing:
                raise ValueError(
                    f"COMPLETED_PASS is missing critical artifacts: {missing!r}"
                )
        elif self.completion_status is CompletionStatus.COMPLETED_HARD_FAILURE:
            if HardGateStatus.FAIL not in statuses:
                raise ValueError("COMPLETED_HARD_FAILURE requires a failed hard gate")
        else:
            if self.exit_code == 0:
                raise ValueError("PROCESS_ABORTED status requires a nonzero exit code")
            if HardGateStatus.NOT_EVALUATED not in statuses:
                raise ValueError("PROCESS_ABORTED requires a not-evaluated hard gate")

    def payload_without_self_hash(self) -> dict[str, object]:
        return {
            "adapter_execution_trace_head_sha256": (
                self.adapter_execution_trace_head_sha256
            ),
            "adapter_execution_trace_record_count": (
                self.adapter_execution_trace_record_count
            ),
            "completion_status": self.completion_status.value,
            "ended_at_utc": self.ended_at_utc,
            "execution_trace_schema": self.execution_trace_schema,
            "exit_code": self.exit_code,
            "hard_gate_summary": [gate.payload() for gate in self.hard_gate_summary],
            "launch_manifest_sha256": self.launch_manifest_sha256,
            "output_file_hashes": [item.payload() for item in self.output_file_hashes],
            "run_id": self.run_id,
            "statistic_output_sha256_or_null": self.statistic_output.payload(),
            "terminal_state_audit_sha256_or_null": (
                self.terminal_state_audit.payload()
            ),
        }

    @property
    def completion_manifest_sha256(self) -> str:
        return hashlib.sha256(
            _canonical_json_bytes(self.payload_without_self_hash())
        ).hexdigest()

    def artifact_payload(self) -> dict[str, object]:
        return {
            **self.payload_without_self_hash(),
            "completion_manifest_sha256": self.completion_manifest_sha256,
        }

    def canonical_json_bytes(self) -> bytes:
        return _canonical_json_bytes(self.artifact_payload())


@dataclass(frozen=True, slots=True)
class VerifiedCompletionManifest:
    manifest: CompletionManifest
    artifact_bytes: bytes
    durable_receipt: ManifestArtifactReceipt

    def __post_init__(self) -> None:
        if type(self.manifest) is not CompletionManifest:
            raise TypeError("manifest must be an exact CompletionManifest")
        if type(self.artifact_bytes) is not bytes:
            raise TypeError("artifact_bytes must be exact bytes")
        if type(self.durable_receipt) is not ManifestArtifactReceipt:
            raise TypeError("durable_receipt must be an exact ManifestArtifactReceipt")
        if self.artifact_bytes != self.manifest.canonical_json_bytes():
            raise ManifestError(
                "completion artifact bytes do not match the immutable manifest"
            )
        self.durable_receipt.assert_binds(
            self.artifact_bytes,
            artifact_name=COMPLETION_ARTIFACT_NAME,
        )

    @property
    def artifact_sha256(self) -> str:
        return self.durable_receipt.sha256


def verify_launch_manifest_bytes(
    raw: bytes,
    *,
    durable_receipt: ManifestArtifactReceipt,
) -> VerifiedLaunchManifest:
    """Verify exact launch bytes against schema, self-hash, and durable receipt."""

    payload = _exact_keys(
        _decode_json_artifact(raw, name=LAUNCH_ARTIFACT_NAME),
        _LAUNCH_KEYS,
        name=LAUNCH_ARTIFACT_NAME,
    )
    claimed_hash = payload["launch_manifest_sha256"]
    try:
        _sha256_hex(claimed_hash, name="launch_manifest_sha256")
        manifest = LaunchManifest(
            **{
                key: value
                for key, value in payload.items()
                if key != "launch_manifest_sha256"
            }
        )
    except (TypeError, ValueError) as error:
        raise ManifestError("launch manifest field validation failed") from error
    if claimed_hash != manifest.launch_manifest_sha256:
        raise ManifestError("launch manifest self-hash mismatch")
    if raw != manifest.canonical_json_bytes():
        raise ManifestError("launch manifest is not canonical UTF-8/LF JSON")
    try:
        return VerifiedLaunchManifest(manifest, raw, durable_receipt)
    except (TypeError, ValueError) as error:
        raise ManifestError("launch manifest durable validation failed") from error


def _availability_from_payload(value: object, *, name: str) -> ArtifactAvailability:
    payload = _exact_keys(value, _AVAILABILITY_KEYS, name=name)
    sha256 = payload["sha256"]
    reason = payload["reason"]
    try:
        parsed_reason = None if reason is None else MissingArtifactReason(reason)
        return ArtifactAvailability(sha256=sha256, reason=parsed_reason)
    except (TypeError, ValueError) as error:
        raise ManifestError(f"{name} field validation failed") from error


def _outputs_from_payload(value: object) -> tuple[OutputFileHash, ...]:
    if type(value) is not list:
        raise ManifestError("output_file_hashes must be an exact JSON array")
    records = []
    for index, item in enumerate(value):
        payload = _exact_keys(
            item,
            _OUTPUT_HASH_KEYS,
            name=f"output_file_hashes[{index}]",
        )
        try:
            records.append(OutputFileHash(**payload))
        except (TypeError, ValueError) as error:
            raise ManifestError("output file hash validation failed") from error
    return tuple(records)


def _gates_from_payload(value: object) -> tuple[HardGateResult, ...]:
    if type(value) is not list:
        raise ManifestError("hard_gate_summary must be an exact JSON array")
    records = []
    for index, item in enumerate(value):
        payload = _exact_keys(item, _GATE_KEYS, name=f"hard_gate_summary[{index}]")
        try:
            records.append(
                HardGateResult(
                    gate_id=payload["gate_id"],
                    status=HardGateStatus(payload["status"]),
                    reason_code=payload["reason_code"],
                )
            )
        except (TypeError, ValueError) as error:
            raise ManifestError("hard gate summary validation failed") from error
    return tuple(records)


def verify_completion_manifest_bytes(
    raw: bytes,
    *,
    launch: VerifiedLaunchManifest,
    durable_receipt: ManifestArtifactReceipt,
) -> VerifiedCompletionManifest:
    """Verify completion bytes and their exact immutable launch reference."""

    if type(launch) is not VerifiedLaunchManifest:
        raise TypeError("launch must be an exact VerifiedLaunchManifest")
    payload = _exact_keys(
        _decode_json_artifact(raw, name=COMPLETION_ARTIFACT_NAME),
        _COMPLETION_KEYS,
        name=COMPLETION_ARTIFACT_NAME,
    )
    if payload["run_id"] != launch.manifest.run_id:
        raise ManifestError("completion run_id does not match immutable launch")
    if payload["launch_manifest_sha256"] != launch.manifest.launch_manifest_sha256:
        raise ManifestError("completion launch hash does not match immutable launch")
    claimed_hash = payload["completion_manifest_sha256"]
    try:
        _sha256_hex(claimed_hash, name="completion_manifest_sha256")
        manifest = CompletionManifest(
            launch=launch,
            ended_at_utc=payload["ended_at_utc"],
            exit_code=payload["exit_code"],
            completion_status=CompletionStatus(payload["completion_status"]),
            execution_trace_schema=payload["execution_trace_schema"],
            adapter_execution_trace_record_count=(
                payload["adapter_execution_trace_record_count"]
            ),
            adapter_execution_trace_head_sha256=(
                payload["adapter_execution_trace_head_sha256"]
            ),
            terminal_state_audit=_availability_from_payload(
                payload["terminal_state_audit_sha256_or_null"],
                name="terminal_state_audit_sha256_or_null",
            ),
            statistic_output=_availability_from_payload(
                payload["statistic_output_sha256_or_null"],
                name="statistic_output_sha256_or_null",
            ),
            output_file_hashes=_outputs_from_payload(payload["output_file_hashes"]),
            hard_gate_summary=_gates_from_payload(payload["hard_gate_summary"]),
        )
    except ManifestError:
        raise
    except (TypeError, ValueError) as error:
        raise ManifestError("completion manifest field validation failed") from error
    if claimed_hash != manifest.completion_manifest_sha256:
        raise ManifestError("completion manifest self-hash mismatch")
    if raw != manifest.canonical_json_bytes():
        raise ManifestError("completion manifest is not canonical UTF-8/LF JSON")
    try:
        return VerifiedCompletionManifest(manifest, raw, durable_receipt)
    except (TypeError, ValueError) as error:
        raise ManifestError("completion manifest durable validation failed") from error
