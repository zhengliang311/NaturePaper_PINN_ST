"""Frozen, dependency-free SUMO runtime-option lock and readback oracle."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Protocol

from .model import _identifier


OPTION_LOCK_SCHEMA_VERSION = "1.0.0"
FROZEN_OPTION_LOCK_SHA256 = (
    "6e23da8afd8beb8cc7e540b4bacbaf3181bcc10a8c54eebc1a04232b7c85f6aa"
)


class NormalizedType(str, Enum):
    INTEGER = "integer"
    BOOLEAN = "boolean"
    FLOAT = "float"
    STRING = "string"


NormalizedValue = int | bool | float | str
_ComparisonValue = int | bool | Decimal | str


def _canonical_json(payload: object) -> bytes:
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


def _exact_raw(value: object, *, name: str) -> str:
    if type(value) is not str or not value:
        raise ValueError(f"{name} must be a non-empty exact str")
    if value != value.strip() or any(character.isspace() for character in value):
        raise ValueError(f"{name} must not contain whitespace")
    return value


def _normalize_raw(
    kind: NormalizedType,
    raw: str,
) -> tuple[_ComparisonValue, NormalizedValue]:
    text = _exact_raw(raw, name="raw option value")
    if kind is NormalizedType.BOOLEAN:
        folded = text.casefold()
        if folded not in {"true", "false"}:
            raise ValueError("boolean option must normalize from true or false")
        value = folded == "true"
        return value, value
    if kind is NormalizedType.INTEGER:
        if text.startswith("+") or text in {"-0", ""}:
            raise ValueError("integer option must use canonical signed decimal syntax")
        unsigned = text[1:] if text.startswith("-") else text
        if not unsigned.isascii() or not unsigned.isdecimal():
            raise ValueError("integer option must use decimal digits")
        if len(unsigned) > 1 and unsigned.startswith("0"):
            raise ValueError("integer option must not contain leading zeroes")
        value = int(text)
        return value, value
    if kind is NormalizedType.FLOAT:
        try:
            decimal = Decimal(text)
        except InvalidOperation as error:
            raise ValueError("float option must use finite decimal syntax") from error
        if not decimal.is_finite():
            raise ValueError("float option must be finite")
        value = float(decimal)
        if not math.isfinite(value):
            raise ValueError("float option is outside binary64 finite range")
        return decimal, value
    return text, text


@dataclass(frozen=True, slots=True, order=True)
class RuntimeOptionSpec:
    order: int
    option_name: str
    cli_flag: str
    raw_argument: str
    normalized_type: NormalizedType
    normalized_value: NormalizedValue

    def __post_init__(self) -> None:
        if type(self.order) is not int or self.order <= 0:
            raise ValueError("order must be a strictly positive exact int")
        option_name = _identifier(self.option_name, name="option_name")
        cli_flag = _identifier(self.cli_flag, name="cli_flag")
        if cli_flag != f"--{option_name}":
            raise ValueError("cli_flag must be exactly two hyphens plus option_name")
        if type(self.normalized_type) is not NormalizedType:
            raise TypeError("normalized_type must be an exact NormalizedType")
        raw = _exact_raw(self.raw_argument, name="raw_argument")
        comparison, normalized = _normalize_raw(self.normalized_type, raw)
        expected_type = {
            NormalizedType.INTEGER: int,
            NormalizedType.BOOLEAN: bool,
            NormalizedType.FLOAT: float,
            NormalizedType.STRING: str,
        }[self.normalized_type]
        if type(self.normalized_value) is not expected_type:
            raise TypeError("normalized_value has the wrong exact type")
        expected_comparison = (
            Decimal(str(self.normalized_value))
            if self.normalized_type is NormalizedType.FLOAT
            else self.normalized_value
        )
        if comparison != expected_comparison or normalized != self.normalized_value:
            raise ValueError("raw_argument does not match normalized_value")
        object.__setattr__(self, "option_name", option_name)
        object.__setattr__(self, "cli_flag", cli_flag)
        object.__setattr__(self, "raw_argument", raw)

    def payload(self) -> dict[str, object]:
        return {
            "cli_flag": self.cli_flag,
            "normalized_type": self.normalized_type.value,
            "normalized_value": self.normalized_value,
            "option_name": self.option_name,
            "order": self.order,
            "raw_argument": self.raw_argument,
        }


FROZEN_RUNTIME_OPTIONS = (
    RuntimeOptionSpec(1, "route-steps", "--route-steps", "0", NormalizedType.INTEGER, 0),
    RuntimeOptionSpec(
        2,
        "ignore-route-errors",
        "--ignore-route-errors",
        "false",
        NormalizedType.BOOLEAN,
        False,
    ),
    RuntimeOptionSpec(
        3,
        "no-internal-links",
        "--no-internal-links",
        "false",
        NormalizedType.BOOLEAN,
        False,
    ),
    RuntimeOptionSpec(
        4,
        "time-to-teleport",
        "--time-to-teleport",
        "-1",
        NormalizedType.INTEGER,
        -1,
    ),
    RuntimeOptionSpec(
        5,
        "collision.action",
        "--collision.action",
        "warn",
        NormalizedType.STRING,
        "warn",
    ),
    RuntimeOptionSpec(
        6,
        "collision.check-junctions",
        "--collision.check-junctions",
        "true",
        NormalizedType.BOOLEAN,
        True,
    ),
    RuntimeOptionSpec(
        7,
        "collision.mingap-factor",
        "--collision.mingap-factor",
        "1.0",
        NormalizedType.FLOAT,
        1.0,
    ),
    RuntimeOptionSpec(
        8,
        "emergencydecel.warning-threshold",
        "--emergencydecel.warning-threshold",
        "1",
        NormalizedType.FLOAT,
        1.0,
    ),
    RuntimeOptionSpec(9, "scale", "--scale", "1", NormalizedType.FLOAT, 1.0),
)


def option_lock_payload() -> dict[str, object]:
    return {
        "ordered_options": [spec.payload() for spec in FROZEN_RUNTIME_OPTIONS],
        "schema_version": OPTION_LOCK_SCHEMA_VERSION,
    }


def option_lock_sha256() -> str:
    digest = hashlib.sha256(_canonical_json(option_lock_payload())).hexdigest()
    if digest != FROZEN_OPTION_LOCK_SHA256:
        raise RuntimeError("frozen runtime option lock drifted")
    return digest


def ordered_command_line_arguments() -> tuple[str, ...]:
    return tuple(
        value
        for spec in FROZEN_RUNTIME_OPTIONS
        for value in (spec.cli_flag, spec.raw_argument)
    )


@dataclass(frozen=True, slots=True)
class RuntimeOptionReadback:
    spec: RuntimeOptionSpec
    raw_readback: str

    def __post_init__(self) -> None:
        if type(self.spec) is not RuntimeOptionSpec:
            raise TypeError("spec must be an exact RuntimeOptionSpec")
        rebuilt = RuntimeOptionSpec(
            self.spec.order,
            self.spec.option_name,
            self.spec.cli_flag,
            self.spec.raw_argument,
            self.spec.normalized_type,
            self.spec.normalized_value,
        )
        if type(self.raw_readback) is not str:
            raise TypeError("raw_readback must be an exact str")
        raw = self.raw_readback
        object.__setattr__(self, "spec", rebuilt)
        object.__setattr__(self, "raw_readback", raw)

    @property
    def normalized_readback(self) -> NormalizedValue | None:
        try:
            return _normalize_raw(self.spec.normalized_type, self.raw_readback)[1]
        except ValueError:
            return None

    @property
    def normalization_error(self) -> str | None:
        try:
            _normalize_raw(self.spec.normalized_type, self.raw_readback)
        except ValueError as error:
            return str(error)
        return None

    @property
    def exact_normalized_match(self) -> bool:
        try:
            observed = _normalize_raw(self.spec.normalized_type, self.raw_readback)[0]
        except ValueError:
            return False
        expected = _normalize_raw(
            self.spec.normalized_type,
            self.spec.raw_argument,
        )[0]
        return observed == expected

    def payload(self) -> dict[str, object]:
        return {
            "cli_flag": self.spec.cli_flag,
            "exact_normalized_match": self.exact_normalized_match,
            "normalized_argument": self.spec.normalized_value,
            "normalized_readback": self.normalized_readback,
            "normalization_error": self.normalization_error,
            "normalized_type": self.spec.normalized_type.value,
            "option_name": self.spec.option_name,
            "ordered_index": self.spec.order,
            "raw_argument": self.spec.raw_argument,
            "raw_readback": self.raw_readback,
            "runtime_option_lock_sha256": option_lock_sha256(),
        }


@dataclass(frozen=True, slots=True)
class RuntimeOptionEvidence:
    records: tuple[RuntimeOptionReadback, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.records, tuple):
            raise TypeError("records must be a tuple")
        if any(type(record) is not RuntimeOptionReadback for record in self.records):
            raise TypeError("records must contain exact RuntimeOptionReadback objects")
        rebuilt = tuple(
            RuntimeOptionReadback(record.spec, record.raw_readback)
            for record in self.records
        )
        if tuple(record.spec for record in rebuilt) != FROZEN_RUNTIME_OPTIONS:
            raise ValueError("readback records must match all frozen options in order")
        object.__setattr__(self, "records", rebuilt)

    @property
    def readback_sha256(self) -> str:
        payload = {
            "records": [record.payload() for record in self.records],
            "runtime_option_lock_sha256": option_lock_sha256(),
        }
        return hashlib.sha256(_canonical_json(payload)).hexdigest()

    def assert_all_match(self) -> None:
        mismatches = [
            record.spec.option_name
            for record in self.records
            if not record.exact_normalized_match
        ]
        if mismatches:
            raise ValueError(f"runtime option readback mismatch: {mismatches!r}")


def _lower_sha256(value: object, *, name: str) -> str:
    if type(value) is not str or len(value) != 64:
        raise ValueError(f"{name} must be a lowercase SHA-256 hex string")
    if any(character not in "0123456789abcdef" for character in value):
        raise ValueError(f"{name} must be a lowercase SHA-256 hex string")
    return value


@dataclass(frozen=True, slots=True)
class RuntimeOptionFlushReceipt:
    artifact_name: str
    record_count: int
    option_lock_sha256: str
    readback_sha256: str
    flush_sequence: int
    acknowledged: bool
    closed: bool

    def __post_init__(self) -> None:
        if self.artifact_name != "runtime_option_readback.json":
            raise ValueError("artifact_name must be runtime_option_readback.json")
        if type(self.record_count) is not int or self.record_count <= 0:
            raise ValueError("record_count must be a strictly positive exact int")
        lock_hash = _lower_sha256(
            self.option_lock_sha256,
            name="option_lock_sha256",
        )
        if lock_hash != option_lock_sha256():
            raise ValueError("receipt option lock differs from the frozen lock")
        readback_hash = _lower_sha256(
            self.readback_sha256,
            name="readback_sha256",
        )
        if type(self.flush_sequence) is not int or self.flush_sequence < 0:
            raise ValueError("flush_sequence must be a nonnegative exact int")
        if type(self.acknowledged) is not bool or type(self.closed) is not bool:
            raise TypeError("acknowledged and closed must be exact bool values")
        if not self.acknowledged or not self.closed:
            raise ValueError("runtime option evidence must be closed and durable")
        object.__setattr__(self, "option_lock_sha256", lock_hash)
        object.__setattr__(self, "readback_sha256", readback_hash)


@dataclass(frozen=True, slots=True)
class ValidatedRuntimeOptionEvidence:
    evidence: RuntimeOptionEvidence
    durable_receipt: RuntimeOptionFlushReceipt

    def __post_init__(self) -> None:
        if type(self.evidence) is not RuntimeOptionEvidence:
            raise TypeError("evidence must be an exact RuntimeOptionEvidence")
        if type(self.durable_receipt) is not RuntimeOptionFlushReceipt:
            raise TypeError(
                "durable_receipt must be an exact RuntimeOptionFlushReceipt"
            )
        evidence = RuntimeOptionEvidence(self.evidence.records)
        evidence.assert_all_match()
        receipt = RuntimeOptionFlushReceipt(
            self.durable_receipt.artifact_name,
            self.durable_receipt.record_count,
            self.durable_receipt.option_lock_sha256,
            self.durable_receipt.readback_sha256,
            self.durable_receipt.flush_sequence,
            self.durable_receipt.acknowledged,
            self.durable_receipt.closed,
        )
        if receipt.record_count != len(evidence.records):
            raise ValueError("durable receipt record count does not match evidence")
        if receipt.readback_sha256 != evidence.readback_sha256:
            raise ValueError("durable receipt does not bind the readback evidence")
        object.__setattr__(self, "evidence", evidence)
        object.__setattr__(self, "durable_receipt", receipt)

    @property
    def option_lock_sha256(self) -> str:
        return self.durable_receipt.option_lock_sha256

    @property
    def readback_sha256(self) -> str:
        return self.durable_receipt.readback_sha256

    @property
    def validation_certificate_sha256(self) -> str:
        payload = {
            "artifact_name": self.durable_receipt.artifact_name,
            "flush_sequence": self.durable_receipt.flush_sequence,
            "option_lock_sha256": self.option_lock_sha256,
            "readback_sha256": self.readback_sha256,
            "record_count": self.durable_receipt.record_count,
            "validated_all_match": True,
        }
        return hashlib.sha256(_canonical_json(payload)).hexdigest()


def validate_durable_runtime_option_evidence(
    evidence: RuntimeOptionEvidence,
    durable_receipt: RuntimeOptionFlushReceipt,
) -> ValidatedRuntimeOptionEvidence:
    return ValidatedRuntimeOptionEvidence(evidence, durable_receipt)


class RuntimeOptionPort(Protocol):
    def get_option(self, option_name: str) -> str: ...


def capture_runtime_option_readbacks(
    port: RuntimeOptionPort,
) -> RuntimeOptionEvidence:
    records = []
    for spec in FROZEN_RUNTIME_OPTIONS:
        raw = port.get_option(spec.option_name)
        if type(raw) is not str:
            raise TypeError("runtime option readback must be an exact str")
        records.append(RuntimeOptionReadback(spec, raw))
    return RuntimeOptionEvidence(tuple(records))


option_lock_sha256()
