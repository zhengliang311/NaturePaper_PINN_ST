"""Diagnostic binding from a successor seed registry to T2 baseline SUMO argv.

This module is deliberately a companion to, not a replacement for, the frozen
T2 baseline raw replay v0.5.  It derives the five v0.5 seed fields from five
separate registered domains and checks command-line *intent*.  It does not run
SUMO, parse the referenced SUMO configuration, read options back from a live
process, or grant execution or scientific authority.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .baseline_selection_raw_replay_v05 import (
    RANDOM_SEED_SPEC_SCHEMA_VERSION,
    SUMO_COMMAND_SPEC_SCHEMA_VERSION,
)
from .campaign_manifest_v05 import canonical_json_bytes

ROOT = Path(__file__).resolve().parents[3]
PREDECESSOR_REGISTRY_RELATIVE_PATH = "configs/environments/seed_registry_v0.1.json"
SUCCESSOR_REGISTRY_RELATIVE_PATH = "configs/environments/t2_baseline_sumo_seed_registry_v0.2.json"
DEFAULT_PREDECESSOR_REGISTRY = ROOT / PREDECESSOR_REGISTRY_RELATIVE_PATH
DEFAULT_SUCCESSOR_REGISTRY = ROOT / SUCCESSOR_REGISTRY_RELATIVE_PATH

PREDECESSOR_REGISTRY_RAW_SHA256 = "5fbb1c22433272f3a39407774acc3faae90e141fa22eb624a298ebfb0b8bff9c"
SUCCESSOR_REGISTRY_RAW_SHA256 = "d89ad49cc12c59dadb8cd0e7a448e8c8ebc19ca8aaa9f7afd30b9c94f8a44583"
SUCCESSOR_REGISTRY_SCHEMA_VERSION = "T2-BASELINE-SUMO-SEED-REGISTRY-v0.2"
REPORT_SCHEMA_VERSION = "T2-BASELINE-REGISTERED-SEED-ARGV-DIAGNOSTIC-v0.1.0"
REPORT_STATUS = "PASS_NON_AUTHORIZING_ARGV_INTENT_ONLY"

MAX_REGISTRY_BYTES = 64_000
MAX_ARTIFACT_BYTES = 1_000_000
MAX_REPORT_BYTES = 4_000_000
MAX_REPEATS = 64
MAX_ARGV_TOKENS = 4096
MAX_ARGV_UTF8_BYTES = 256_000
MAX_REPEAT_INDEX = 2**63 - 1

_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}\Z", flags=re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", flags=re.ASCII)


class BaselineRegisteredSeedArgvBindingV01Error(ValueError):
    """Raised when registry, seed, repeat, or argv intent evidence fails closed."""


@dataclass(frozen=True, slots=True)
class SeedFieldDomainBinding:
    baseline_seed_field: str
    registered_domain: str
    repeat_index_policy: str

    def payload(self) -> dict[str, str]:
        return {
            "baseline_seed_field": self.baseline_seed_field,
            "registered_domain": self.registered_domain,
            "repeat_index_policy": self.repeat_index_policy,
        }


FIELD_DOMAIN_BINDINGS = (
    SeedFieldDomainBinding(
        "algorithmic_initialization_seed",
        "controller_initialization",
        "ACTUAL_ALGORITHMIC_REPEAT_INDEX",
    ),
    SeedFieldDomainBinding(
        "event_realization_seed",
        "incident_realization",
        "FIXED_ZERO",
    ),
    SeedFieldDomainBinding("route_choice_seed", "route_choice", "FIXED_ZERO"),
    SeedFieldDomainBinding("sumo_simulation_seed", "sumo_simulation", "FIXED_ZERO"),
    SeedFieldDomainBinding("traffic_demand_seed", "traffic_demand", "FIXED_ZERO"),
)

SEED_FIELD_NAMES = tuple(binding.baseline_seed_field for binding in FIELD_DOMAIN_BINDINGS)
SHARED_SEED_FIELD_NAMES = tuple(
    binding.baseline_seed_field
    for binding in FIELD_DOMAIN_BINDINGS
    if binding.repeat_index_policy == "FIXED_ZERO"
)

REQUIRED_STATIC_ARGV_PAIRS = (
    ("--threads", "1"),
    ("--thread-rngs", "1"),
    ("--device.rerouting.threads", "0"),
    ("--weights.random-factor", "1"),
    ("--weights.random-factor.dynamic", "false"),
)
FORBIDDEN_ARGV_OPTIONS = ("--load-state", "--random")
FORBIDDEN_META_EXIT_OPTIONS = (
    "--help",
    "-?",
    "--version",
    "-V",
    "--save-configuration",
    "-C",
    "--save-template",
    "--save-schema",
)
FORBIDDEN_ARGV_PREFIXES = ("+",)
FORBIDDEN_ARGV_TOKENS = ("--",)
ARGV_INTENT_SCOPE = "REGISTERED_RANDOMNESS_OPTIONS_ONLY_NOT_PROCESS_LIVENESS_OR_RUNTIME_CLOSURE"

UNRESOLVED_RUNTIME_BLOCKERS = (
    "CONFIGURATION_RANDOM_STATE_UNVERIFIED",
    "SUMO_STARTUP_OPTION_READBACK_UNIMPLEMENTED",
    "TRUSTED_LAUNCHER_AND_INPUT_CONSUMPTION_UNVERIFIED",
    "T2_BASELINE_RAW_REPLAY_V0_5_REMAINS_REQUIRED",
    "FORMAL_SCIENTIFIC_EXECUTION_NOT_AUTHORIZED",
)

_EXPECTED_AUTHORIZATION = {
    "argv_intent_can_authorize_execution": False,
    "diagnostic_only": True,
    "formal_scientific_use_authorized": False,
    "runtime_closure_claim_allowed": False,
}

_EXPECTED_ARGV_POLICY = {
    "forbidden_meta_exit_options": list(FORBIDDEN_META_EXIT_OPTIONS),
    "forbidden_option_prefixes": list(FORBIDDEN_ARGV_PREFIXES),
    "forbidden_options": list(FORBIDDEN_ARGV_OPTIONS),
    "forbidden_tokens": list(FORBIDDEN_ARGV_TOKENS),
    "intent_scope": ARGV_INTENT_SCOPE,
    "required_exact_pairs": [list(pair) for pair in REQUIRED_STATIC_ARGV_PAIRS],
    "sumo_seed_field": "sumo_simulation_seed",
}


@dataclass(frozen=True, slots=True)
class BaselineSeedArgvRepeatEvidence:
    """Exact v0.5 seed and command bytes for one controller repeat."""

    algorithmic_repeat_id: str
    algorithmic_repeat_index: int
    random_seed_specification_raw: bytes
    sumo_command_specification_raw: bytes

    def __post_init__(self) -> None:
        _identifier(self.algorithmic_repeat_id, name="algorithmic repeat id")
        _nonnegative_int(
            self.algorithmic_repeat_index,
            name="algorithmic repeat index",
            maximum=MAX_REPEAT_INDEX,
        )
        for value, name in (
            (self.random_seed_specification_raw, "random-seed specification"),
            (self.sumo_command_specification_raw, "SUMO command specification"),
        ):
            if type(value) is not bytes or not value or len(value) > MAX_ARTIFACT_BYTES:
                raise BaselineRegisteredSeedArgvBindingV01Error(
                    f"{name} must be nonempty bounded exact bytes"
                )


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json(value: object) -> bytes:
    try:
        return canonical_json_bytes(value)
    except (RecursionError, TypeError, UnicodeError, ValueError) as error:
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "value cannot be encoded as canonical JSON"
        ) from error


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise BaselineRegisteredSeedArgvBindingV01Error(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise BaselineRegisteredSeedArgvBindingV01Error(
        f"non-finite JSON constant is forbidden: {value}"
    )


def _reject_float(value: str) -> None:
    raise BaselineRegisteredSeedArgvBindingV01Error(f"JSON float is forbidden: {value}")


def _strict_object(
    raw: bytes,
    *,
    name: str,
    maximum_bytes: int,
    canonical_required: bool,
) -> dict[str, Any]:
    if type(raw) is not bytes or not raw or len(raw) > maximum_bytes:
        raise BaselineRegisteredSeedArgvBindingV01Error(
            f"{name} must be nonempty bounded exact bytes"
        )
    if raw.startswith(b"\xef\xbb\xbf") or not raw.endswith(b"\n"):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            f"{name} must be BOM-free UTF-8 with a terminal LF"
        )
    if canonical_required and b"\r" in raw:
        raise BaselineRegisteredSeedArgvBindingV01Error(
            f"{name} canonical JSON must not contain CR"
        )
    try:
        text = raw.decode("utf-8", errors="strict")
        value = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
            parse_float=_reject_float,
        )
    except BaselineRegisteredSeedArgvBindingV01Error:
        raise
    except (RecursionError, UnicodeDecodeError, ValueError) as error:
        raise BaselineRegisteredSeedArgvBindingV01Error(f"{name} is not strict JSON") from error
    if type(value) is not dict or unicodedata.normalize("NFC", text) != text:
        raise BaselineRegisteredSeedArgvBindingV01Error(f"{name} is not a normalized JSON object")
    if canonical_required and _canonical_json(value) != raw:
        raise BaselineRegisteredSeedArgvBindingV01Error(f"{name} is not canonical JSON")
    return value


def _exact_keys(value: object, expected: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != expected:
        raise BaselineRegisteredSeedArgvBindingV01Error(f"{name} has missing or additional fields")
    return value


def _exact_value_equal(left: object, right: object) -> bool:
    """Compare JSON-like values without bool/int or other subclass aliases."""

    if type(left) is not type(right):
        return False
    if type(left) is dict:
        if set(left) != set(right):
            return False
        return all(_exact_value_equal(left[key], right[key]) for key in left)
    if type(left) is list:
        return len(left) == len(right) and all(
            _exact_value_equal(left_value, right_value)
            for left_value, right_value in zip(left, right, strict=True)
        )
    return left == right


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or _IDENTIFIER.fullmatch(value) is None:
        raise BaselineRegisteredSeedArgvBindingV01Error(f"{name} is not a canonical identifier")
    return value


def _nonnegative_int(value: object, *, name: str, maximum: int) -> int:
    if type(value) is not int or not (0 <= value <= maximum):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            f"{name} must be a bounded nonnegative exact integer"
        )
    return value


def _lower_sha256(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA256.fullmatch(value) is None:
        raise BaselineRegisteredSeedArgvBindingV01Error(f"{name} must be lowercase SHA-256")
    return value


def _frame(value: str) -> bytes:
    raw = value.encode("utf-8")
    return len(raw).to_bytes(4, "big") + raw


def validate_registry_pair(
    *,
    predecessor_registry_raw: bytes,
    successor_registry_raw: bytes,
) -> dict[str, Any]:
    """Validate the exact predecessor bytes and canonical successor registry."""

    if _sha256(predecessor_registry_raw) != PREDECESSOR_REGISTRY_RAW_SHA256:
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "predecessor seed-registry raw hash differs"
        )
    if _sha256(successor_registry_raw) != SUCCESSOR_REGISTRY_RAW_SHA256:
        raise BaselineRegisteredSeedArgvBindingV01Error("successor seed-registry raw hash differs")
    predecessor = _strict_object(
        predecessor_registry_raw,
        name="predecessor seed registry",
        maximum_bytes=MAX_REGISTRY_BYTES,
        canonical_required=False,
    )
    successor = _strict_object(
        successor_registry_raw,
        name="successor seed registry",
        maximum_bytes=MAX_REGISTRY_BYTES,
        canonical_required=True,
    )
    _exact_keys(
        predecessor,
        {
            "derivation",
            "domains",
            "pythonhashseed_must_be_set_before_interpreter_start",
            "registry_id",
            "schema_version",
            "scientific_replicates_must_be_declared_separately",
            "seed_controls_algorithmic_randomness_only",
        },
        name="predecessor seed registry",
    )
    if (
        predecessor["schema_version"] != "SEED_REGISTRY-v0.1"
        or predecessor["registry_id"] != "urban-traffic-cascade-seeds-v0.1"
    ):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "predecessor seed-registry identity differs"
        )
    predecessor_derivation = _exact_keys(
        predecessor["derivation"],
        {
            "algorithm",
            "domain_prefix",
            "root_seed_hex",
            "uint31_modulus",
            "zero_replacement",
        },
        name="predecessor derivation",
    )
    _exact_keys(
        successor,
        {
            "authorization",
            "argv_intent_policy",
            "derivation",
            "domains",
            "field_domain_mapping",
            "predecessor_registry",
            "registry_id",
            "schema_version",
            "scientific_replicates_must_be_declared_separately",
            "seed_controls_algorithmic_randomness_only",
            "unresolved_runtime_blockers",
        },
        name="successor seed registry",
    )
    if (
        successor["schema_version"] != SUCCESSOR_REGISTRY_SCHEMA_VERSION
        or successor["registry_id"] != "t2-baseline-sumo-seeds-v0.2"
        or not _exact_value_equal(successor["authorization"], _EXPECTED_AUTHORIZATION)
        or not _exact_value_equal(successor["argv_intent_policy"], _EXPECTED_ARGV_POLICY)
        or successor["scientific_replicates_must_be_declared_separately"] is not True
        or successor["seed_controls_algorithmic_randomness_only"] is not True
        or not _exact_value_equal(
            successor["unresolved_runtime_blockers"], list(UNRESOLVED_RUNTIME_BLOCKERS)
        )
    ):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "successor seed-registry fixed semantics differ"
        )
    expected_mapping = [binding.payload() for binding in FIELD_DOMAIN_BINDINGS]
    if not _exact_value_equal(successor["field_domain_mapping"], expected_mapping):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "successor seed field-to-domain mapping differs"
        )
    expected_domains = sorted(binding.registered_domain for binding in FIELD_DOMAIN_BINDINGS)
    if successor["domains"] != expected_domains or len(set(expected_domains)) != len(
        expected_domains
    ):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "successor registered domains are not exact, sorted, and unique"
        )
    predecessor_binding = _exact_keys(
        successor["predecessor_registry"],
        {"raw_sha256", "registry_id", "relative_path", "schema_version"},
        name="successor predecessor binding",
    )
    if not _exact_value_equal(
        predecessor_binding,
        {
            "raw_sha256": PREDECESSOR_REGISTRY_RAW_SHA256,
            "registry_id": "urban-traffic-cascade-seeds-v0.1",
            "relative_path": PREDECESSOR_REGISTRY_RELATIVE_PATH,
            "schema_version": "SEED_REGISTRY-v0.1",
        },
    ):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "successor predecessor-registry binding differs"
        )
    derivation = _exact_keys(
        successor["derivation"],
        {
            "algorithm",
            "domain_prefix",
            "root_seed_hex",
            "uint31_modulus",
            "zero_replacement",
        },
        name="successor derivation",
    )
    if (
        derivation["algorithm"] != "SHA256_DOMAIN_SEPARATED_UINT31-v1"
        or derivation["domain_prefix"] != "CASCADE_PINN_T2_BASELINE_SUMO_SEED_V2"
        or derivation["root_seed_hex"] != predecessor_derivation["root_seed_hex"]
        or type(derivation["root_seed_hex"]) is not str
        or re.fullmatch(r"[0-9a-f]{64}", derivation["root_seed_hex"]) is None
        or derivation["uint31_modulus"] != 2**31 - 1
        or type(derivation["uint31_modulus"]) is not int
        or derivation["zero_replacement"] != 1
        or type(derivation["zero_replacement"]) is not int
    ):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "successor domain-separated derivation differs"
        )
    return successor


def _derive_registered_seed(
    registry: dict[str, Any],
    *,
    experiment_id: str,
    scientific_replicate_id: str,
    algorithmic_repeat_index: int,
    domain: str,
) -> int:
    if domain not in registry["domains"]:
        raise BaselineRegisteredSeedArgvBindingV01Error("seed domain is not registered")
    derivation = registry["derivation"]
    preimage = b"".join(
        (
            _frame(derivation["domain_prefix"]),
            bytes.fromhex(derivation["root_seed_hex"]),
            _frame(experiment_id),
            _frame(scientific_replicate_id),
            algorithmic_repeat_index.to_bytes(8, "big"),
            _frame(domain),
        )
    )
    raw_value = int.from_bytes(hashlib.sha256(preimage).digest()[:8], "big")
    seed = raw_value % derivation["uint31_modulus"]
    return derivation["zero_replacement"] if seed == 0 else seed


def _derive_expected_seed_specification(
    registry: dict[str, Any],
    *,
    experiment_id: str,
    scientific_replicate_id: str,
    algorithmic_repeat_index: int,
) -> dict[str, Any]:
    seeds: dict[str, Any] = {"schema_version": RANDOM_SEED_SPEC_SCHEMA_VERSION}
    for binding in FIELD_DOMAIN_BINDINGS:
        domain_repeat_index = (
            algorithmic_repeat_index
            if binding.repeat_index_policy == "ACTUAL_ALGORITHMIC_REPEAT_INDEX"
            else 0
        )
        seeds[binding.baseline_seed_field] = _derive_registered_seed(
            registry,
            experiment_id=experiment_id,
            scientific_replicate_id=scientific_replicate_id,
            algorithmic_repeat_index=domain_repeat_index,
            domain=binding.registered_domain,
        )
    return seeds


def derive_expected_random_seed_specification(
    *,
    predecessor_registry_raw: bytes,
    successor_registry_raw: bytes,
    experiment_id: str,
    scientific_replicate_id: str,
    algorithmic_repeat_index: int,
) -> dict[str, Any]:
    """Derive one exact v0.5 seed object without running any workload."""

    experiment_id = _identifier(experiment_id, name="experiment id")
    scientific_replicate_id = _identifier(scientific_replicate_id, name="scientific replicate id")
    algorithmic_repeat_index = _nonnegative_int(
        algorithmic_repeat_index,
        name="algorithmic repeat index",
        maximum=MAX_REPEAT_INDEX,
    )
    registry = validate_registry_pair(
        predecessor_registry_raw=predecessor_registry_raw,
        successor_registry_raw=successor_registry_raw,
    )
    return _derive_expected_seed_specification(
        registry,
        experiment_id=experiment_id,
        scientific_replicate_id=scientific_replicate_id,
        algorithmic_repeat_index=algorithmic_repeat_index,
    )


def _parse_random_seed_specification(raw: bytes) -> dict[str, Any]:
    value = _strict_object(
        raw,
        name="random-seed specification",
        maximum_bytes=MAX_ARTIFACT_BYTES,
        canonical_required=True,
    )
    _exact_keys(
        value,
        {*SEED_FIELD_NAMES, "schema_version"},
        name="random-seed specification",
    )
    if value["schema_version"] != RANDOM_SEED_SPEC_SCHEMA_VERSION:
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "random-seed specification is not the frozen v0.5 schema"
        )
    for field in SEED_FIELD_NAMES:
        _nonnegative_int(value[field], name=field, maximum=2**31 - 2)
    return value


def _parse_sumo_command_specification(raw: bytes) -> dict[str, Any]:
    value = _strict_object(
        raw,
        name="SUMO command specification",
        maximum_bytes=MAX_ARTIFACT_BYTES,
        canonical_required=True,
    )
    _exact_keys(
        value,
        {
            "caller_classified_semantic_tokens_allowed",
            "exact_sumo_cli_argv",
            "output_namespace_transport",
            "schema_version",
            "shell_command_allowed",
            "sumo_configuration_raw_sha256",
        },
        name="SUMO command specification",
    )
    argv = value["exact_sumo_cli_argv"]
    if (
        value["schema_version"] != SUMO_COMMAND_SPEC_SCHEMA_VERSION
        or value["caller_classified_semantic_tokens_allowed"] is not False
        or value["shell_command_allowed"] is not False
        or value["output_namespace_transport"] != "OUT_OF_BAND_ISOLATED_WORKING_DIRECTORY"
        or type(argv) is not list
        or not argv
        or len(argv) > MAX_ARGV_TOKENS
    ):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "SUMO command specification differs from v0.5 argv semantics"
        )
    _lower_sha256(
        value["sumo_configuration_raw_sha256"],
        name="SUMO configuration raw hash",
    )
    utf8_total = 0
    for token in argv:
        if (
            type(token) is not str
            or not token
            or "\x00" in token
            or unicodedata.normalize("NFC", token) != token
        ):
            raise BaselineRegisteredSeedArgvBindingV01Error(
                "SUMO argv contains an invalid exact token"
            )
        utf8_total += len(token.encode("utf-8"))
    if utf8_total > MAX_ARGV_UTF8_BYTES or argv[0].startswith("-"):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "SUMO argv is oversized or lacks an executable token"
        )
    return value


def _validate_argv_intent(argv: list[str], *, expected_sumo_seed: int) -> dict[str, str]:
    expected_pairs = (("--seed", str(expected_sumo_seed)), *REQUIRED_STATIC_ARGV_PAIRS)
    sensitive_flags = tuple(flag for flag, _ in expected_pairs)
    occurrences: dict[str, list[int]] = {flag: [] for flag in sensitive_flags}
    for index, token in enumerate(argv):
        if token in FORBIDDEN_ARGV_TOKENS or any(
            token.startswith(prefix) for prefix in FORBIDDEN_ARGV_PREFIXES
        ):
            raise BaselineRegisteredSeedArgvBindingV01Error(
                "SUMO argv contains forbidden option grammar"
            )
        for forbidden in FORBIDDEN_META_EXIT_OPTIONS:
            if token == forbidden or token.startswith(f"{forbidden}="):
                raise BaselineRegisteredSeedArgvBindingV01Error(
                    f"SUMO argv must not contain meta-exit option {forbidden}"
                )
        for forbidden in FORBIDDEN_ARGV_OPTIONS:
            if token == forbidden or token.startswith(f"{forbidden}="):
                raise BaselineRegisteredSeedArgvBindingV01Error(
                    f"SUMO argv must not contain {forbidden} in any form"
                )
        for flag in sensitive_flags:
            if token.startswith(f"{flag}="):
                raise BaselineRegisteredSeedArgvBindingV01Error(
                    f"SUMO argv must use canonical two-token form for {flag}"
                )
            if token == flag:
                occurrences[flag].append(index)
    controlled_values: dict[str, str] = {}
    for flag, expected_value in expected_pairs:
        positions = occurrences[flag]
        if len(positions) != 1:
            raise BaselineRegisteredSeedArgvBindingV01Error(
                f"SUMO argv must contain {flag} exactly once"
            )
        position = positions[0]
        if position + 1 >= len(argv) or argv[position + 1] != expected_value:
            raise BaselineRegisteredSeedArgvBindingV01Error(f"SUMO argv value differs for {flag}")
        controlled_values[flag] = expected_value
    if int(controlled_values["--thread-rngs"]) < int(controlled_values["--threads"]):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "thread RNG count is below the simulation thread count"
        )
    if controlled_values["--device.rerouting.threads"] != "0":
        raise BaselineRegisteredSeedArgvBindingV01Error("parallel rerouting must remain disabled")
    return controlled_values


def build_diagnostic_seed_argv_binding_report(
    *,
    predecessor_registry_raw: bytes,
    successor_registry_raw: bytes,
    experiment_id: str,
    scientific_replicate_id: str,
    repeat_evidence: tuple[BaselineSeedArgvRepeatEvidence, ...],
) -> bytes:
    """Replay registry-to-seed-to-argv intent and emit a non-authorizing report."""

    experiment_id = _identifier(experiment_id, name="experiment id")
    scientific_replicate_id = _identifier(scientific_replicate_id, name="scientific replicate id")
    registry = validate_registry_pair(
        predecessor_registry_raw=predecessor_registry_raw,
        successor_registry_raw=successor_registry_raw,
    )
    if (
        type(repeat_evidence) is not tuple
        or not (2 <= len(repeat_evidence) <= MAX_REPEATS)
        or any(type(row) is not BaselineSeedArgvRepeatEvidence for row in repeat_evidence)
    ):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "repeat evidence must be an exact tuple of two to 64 exact records"
        )
    ordering = [
        (row.algorithmic_repeat_index, row.algorithmic_repeat_id) for row in repeat_evidence
    ]
    if ordering != sorted(ordering):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "repeat evidence must be ordered by repeat index and id"
        )
    if len({row.algorithmic_repeat_index for row in repeat_evidence}) != len(
        repeat_evidence
    ) or len({row.algorithmic_repeat_id for row in repeat_evidence}) != len(repeat_evidence):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "repeat indices and repeat ids must each be unique"
        )

    parsed_seed_rows: list[dict[str, Any]] = []
    report_records: list[dict[str, Any]] = []
    for row in repeat_evidence:
        expected_seed_specification = _derive_expected_seed_specification(
            registry,
            experiment_id=experiment_id,
            scientific_replicate_id=scientific_replicate_id,
            algorithmic_repeat_index=row.algorithmic_repeat_index,
        )
        observed_seed_specification = _parse_random_seed_specification(
            row.random_seed_specification_raw
        )
        if observed_seed_specification != expected_seed_specification:
            raise BaselineRegisteredSeedArgvBindingV01Error(
                "v0.5 random-seed specification differs from registered derivation"
            )
        if len({observed_seed_specification[field] for field in SEED_FIELD_NAMES}) != len(
            SEED_FIELD_NAMES
        ):
            raise BaselineRegisteredSeedArgvBindingV01Error(
                "distinct registered seed fields collide within one repeat"
            )
        command_specification = _parse_sumo_command_specification(
            row.sumo_command_specification_raw
        )
        controlled_values = _validate_argv_intent(
            command_specification["exact_sumo_cli_argv"],
            expected_sumo_seed=observed_seed_specification["sumo_simulation_seed"],
        )
        field_bindings = {
            binding.baseline_seed_field: {
                "registered_domain": binding.registered_domain,
                "registered_seed": observed_seed_specification[binding.baseline_seed_field],
                "repeat_index_policy": binding.repeat_index_policy,
                "repeat_index_used": (
                    row.algorithmic_repeat_index
                    if binding.repeat_index_policy == "ACTUAL_ALGORITHMIC_REPEAT_INDEX"
                    else 0
                ),
            }
            for binding in FIELD_DOMAIN_BINDINGS
        }
        report_records.append(
            {
                "algorithmic_repeat_id": row.algorithmic_repeat_id,
                "algorithmic_repeat_index": row.algorithmic_repeat_index,
                "argv_controlled_values": controlled_values,
                "exact_sumo_cli_argv_sha256": _sha256(
                    _canonical_json(command_specification["exact_sumo_cli_argv"])
                ),
                "random_seed_specification_raw_sha256": _sha256(row.random_seed_specification_raw),
                "seed_field_bindings": field_bindings,
                "sumo_command_specification_raw_sha256": _sha256(
                    row.sumo_command_specification_raw
                ),
                "sumo_configuration_raw_sha256": command_specification[
                    "sumo_configuration_raw_sha256"
                ],
            }
        )
        parsed_seed_rows.append(observed_seed_specification)
    if any(
        row.sumo_command_specification_raw != repeat_evidence[0].sumo_command_specification_raw
        for row in repeat_evidence[1:]
    ):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "algorithmic repeats change the exact SUMO command specification"
        )
    reference_seeds = parsed_seed_rows[0]
    for seeds in parsed_seed_rows[1:]:
        changed_fields = {
            field for field in SEED_FIELD_NAMES if seeds[field] != reference_seeds[field]
        }
        if changed_fields != {"algorithmic_initialization_seed"}:
            raise BaselineRegisteredSeedArgvBindingV01Error(
                "algorithmic repeats must change only controller initialization seed"
            )
    initialization_seeds = [seeds["algorithmic_initialization_seed"] for seeds in parsed_seed_rows]
    if len(initialization_seeds) != len(set(initialization_seeds)):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "algorithmic repeats reuse a controller initialization seed"
        )
    for field in SHARED_SEED_FIELD_NAMES:
        if len({seeds[field] for seeds in parsed_seed_rows}) != 1:
            raise BaselineRegisteredSeedArgvBindingV01Error(
                f"algorithmic repeats change shared registered field {field}"
            )

    report: dict[str, Any] = {
        "algorithmic_repeat_count": len(repeat_evidence),
        "algorithmic_repeats_change_only_controller_initialization_seed": True,
        "argv_intent_constraints": registry["argv_intent_policy"],
        "argv_intent_verified": True,
        "authorization": registry["authorization"],
        "configuration_random_state_verified": False,
        "diagnostic_binding_status": REPORT_STATUS,
        "experiment_id": experiment_id,
        "field_domain_mapping": registry["field_domain_mapping"],
        "original_inputs_replayed_verified": False,
        "predecessor_registry_raw_sha256": PREDECESSOR_REGISTRY_RAW_SHA256,
        "records": report_records,
        "remaining_runtime_blockers": list(UNRESOLVED_RUNTIME_BLOCKERS),
        "runtime_closure_established": False,
        "schema_version": REPORT_SCHEMA_VERSION,
        "scientific_replicate_id": scientific_replicate_id,
        "shared_seed_fields": list(SHARED_SEED_FIELD_NAMES),
        "successor_registry_raw_sha256": SUCCESSOR_REGISTRY_RAW_SHA256,
        "sumo_startup_option_readback_verified": False,
        "t2_baseline_raw_replay_v0_5_authorization_changed": False,
    }
    report["report_sha256"] = _sha256(_canonical_json(report))
    raw = _canonical_json(report)
    if len(raw) > MAX_REPORT_BYTES:
        raise BaselineRegisteredSeedArgvBindingV01Error("diagnostic report is oversized")
    return raw


def verify_diagnostic_report_envelope(raw: bytes) -> dict[str, Any]:
    """Verify canonical form/self-hash and immutable non-authorizing flags only."""

    report = _strict_object(
        raw,
        name="diagnostic seed/argv report",
        maximum_bytes=MAX_REPORT_BYTES,
        canonical_required=True,
    )
    required_keys = {
        "algorithmic_repeat_count",
        "algorithmic_repeats_change_only_controller_initialization_seed",
        "argv_intent_constraints",
        "argv_intent_verified",
        "authorization",
        "configuration_random_state_verified",
        "diagnostic_binding_status",
        "experiment_id",
        "field_domain_mapping",
        "original_inputs_replayed_verified",
        "predecessor_registry_raw_sha256",
        "records",
        "remaining_runtime_blockers",
        "report_sha256",
        "runtime_closure_established",
        "schema_version",
        "scientific_replicate_id",
        "shared_seed_fields",
        "successor_registry_raw_sha256",
        "sumo_startup_option_readback_verified",
        "t2_baseline_raw_replay_v0_5_authorization_changed",
    }
    _exact_keys(report, required_keys, name="diagnostic seed/argv report")
    report_sha256 = _lower_sha256(report["report_sha256"], name="diagnostic report hash")
    preimage = dict(report)
    del preimage["report_sha256"]
    if _sha256(_canonical_json(preimage)) != report_sha256:
        raise BaselineRegisteredSeedArgvBindingV01Error("diagnostic report self-hash differs")
    if (
        report["schema_version"] != REPORT_SCHEMA_VERSION
        or report["diagnostic_binding_status"] != REPORT_STATUS
        or not _exact_value_equal(report["authorization"], _EXPECTED_AUTHORIZATION)
        or not _exact_value_equal(report["argv_intent_constraints"], _EXPECTED_ARGV_POLICY)
        or not _exact_value_equal(
            report["field_domain_mapping"],
            [binding.payload() for binding in FIELD_DOMAIN_BINDINGS],
        )
        or not _exact_value_equal(report["shared_seed_fields"], list(SHARED_SEED_FIELD_NAMES))
        or report["predecessor_registry_raw_sha256"] != PREDECESSOR_REGISTRY_RAW_SHA256
        or report["successor_registry_raw_sha256"] != SUCCESSOR_REGISTRY_RAW_SHA256
        or report["algorithmic_repeats_change_only_controller_initialization_seed"] is not True
        or report["argv_intent_verified"] is not True
        or report["configuration_random_state_verified"] is not False
        or report["original_inputs_replayed_verified"] is not False
        or report["runtime_closure_established"] is not False
        or report["sumo_startup_option_readback_verified"] is not False
        or report["t2_baseline_raw_replay_v0_5_authorization_changed"] is not False
        or not _exact_value_equal(
            report["remaining_runtime_blockers"], list(UNRESOLVED_RUNTIME_BLOCKERS)
        )
    ):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "diagnostic report non-authorizing envelope differs"
        )
    _identifier(report["experiment_id"], name="report experiment id")
    _identifier(report["scientific_replicate_id"], name="report scientific replicate id")
    repeat_count = _nonnegative_int(
        report["algorithmic_repeat_count"],
        name="report algorithmic repeat count",
        maximum=MAX_REPEATS,
    )
    records = report["records"]
    if type(records) is not list or not (2 <= repeat_count == len(records) <= MAX_REPEATS):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "diagnostic report repeat count or record list differs"
        )
    ordering: list[tuple[int, str]] = []
    seed_rows: list[dict[str, int]] = []
    for index, record in enumerate(records):
        row = _exact_keys(
            record,
            {
                "algorithmic_repeat_id",
                "algorithmic_repeat_index",
                "argv_controlled_values",
                "exact_sumo_cli_argv_sha256",
                "random_seed_specification_raw_sha256",
                "seed_field_bindings",
                "sumo_command_specification_raw_sha256",
                "sumo_configuration_raw_sha256",
            },
            name=f"diagnostic report record {index}",
        )
        repeat_id = _identifier(row["algorithmic_repeat_id"], name=f"report repeat id {index}")
        repeat_index = _nonnegative_int(
            row["algorithmic_repeat_index"],
            name=f"report repeat index {index}",
            maximum=MAX_REPEAT_INDEX,
        )
        ordering.append((repeat_index, repeat_id))
        for field in (
            "exact_sumo_cli_argv_sha256",
            "random_seed_specification_raw_sha256",
            "sumo_command_specification_raw_sha256",
            "sumo_configuration_raw_sha256",
        ):
            _lower_sha256(row[field], name=f"report record {index} {field}")
        controlled_values = row["argv_controlled_values"]
        if type(controlled_values) is not dict or set(controlled_values) != {
            "--seed",
            *(flag for flag, _ in REQUIRED_STATIC_ARGV_PAIRS),
        }:
            raise BaselineRegisteredSeedArgvBindingV01Error(
                "diagnostic report controlled argv fields differ"
            )
        if any(
            type(controlled_values[flag]) is not str or controlled_values[flag] != expected
            for flag, expected in REQUIRED_STATIC_ARGV_PAIRS
        ):
            raise BaselineRegisteredSeedArgvBindingV01Error(
                "diagnostic report static argv values differ"
            )
        bindings = _exact_keys(
            row["seed_field_bindings"],
            set(SEED_FIELD_NAMES),
            name=f"diagnostic report seed bindings {index}",
        )
        seeds: dict[str, int] = {}
        for binding in FIELD_DOMAIN_BINDINGS:
            binding_row = _exact_keys(
                bindings[binding.baseline_seed_field],
                {
                    "registered_domain",
                    "registered_seed",
                    "repeat_index_policy",
                    "repeat_index_used",
                },
                name=f"diagnostic report {binding.baseline_seed_field} binding",
            )
            expected_repeat_index = (
                repeat_index
                if binding.repeat_index_policy == "ACTUAL_ALGORITHMIC_REPEAT_INDEX"
                else 0
            )
            seed = _nonnegative_int(
                binding_row["registered_seed"],
                name=f"diagnostic report {binding.baseline_seed_field}",
                maximum=2**31 - 2,
            )
            if seed == 0 or not _exact_value_equal(
                binding_row,
                {
                    "registered_domain": binding.registered_domain,
                    "registered_seed": seed,
                    "repeat_index_policy": binding.repeat_index_policy,
                    "repeat_index_used": expected_repeat_index,
                },
            ):
                raise BaselineRegisteredSeedArgvBindingV01Error(
                    "diagnostic report seed-binding semantics differ"
                )
            seeds[binding.baseline_seed_field] = seed
        if controlled_values["--seed"] != str(seeds["sumo_simulation_seed"]):
            raise BaselineRegisteredSeedArgvBindingV01Error(
                "diagnostic report --seed differs from SUMO simulation seed"
            )
        if len(set(seeds.values())) != len(SEED_FIELD_NAMES):
            raise BaselineRegisteredSeedArgvBindingV01Error(
                "diagnostic report has a within-repeat seed collision"
            )
        reconstructed_seed_specification = {
            "schema_version": RANDOM_SEED_SPEC_SCHEMA_VERSION,
            **seeds,
        }
        if row["random_seed_specification_raw_sha256"] != _sha256(
            _canonical_json(reconstructed_seed_specification)
        ):
            raise BaselineRegisteredSeedArgvBindingV01Error(
                "diagnostic report random-seed raw hash differs from its bindings"
            )
        seed_rows.append(seeds)
    if ordering != sorted(ordering) or len(set(ordering)) != len(ordering):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "diagnostic report repeat ordering or identity differs"
        )
    if len({repeat_index for repeat_index, _ in ordering}) != len(ordering) or len(
        {repeat_id for _, repeat_id in ordering}
    ) != len(ordering):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "diagnostic report repeat ids or indices are not unique"
        )
    for field in (
        "exact_sumo_cli_argv_sha256",
        "sumo_command_specification_raw_sha256",
        "sumo_configuration_raw_sha256",
    ):
        if len({record[field] for record in records}) != 1:
            raise BaselineRegisteredSeedArgvBindingV01Error(
                f"diagnostic report repeats disagree on {field}"
            )
    reference = seed_rows[0]
    for seeds in seed_rows[1:]:
        changed = {field for field in SEED_FIELD_NAMES if seeds[field] != reference[field]}
        if changed != {"algorithmic_initialization_seed"}:
            raise BaselineRegisteredSeedArgvBindingV01Error(
                "diagnostic report repeat seed relation differs"
            )
    initialization_seeds = [seeds["algorithmic_initialization_seed"] for seeds in seed_rows]
    if len(initialization_seeds) != len(set(initialization_seeds)):
        raise BaselineRegisteredSeedArgvBindingV01Error(
            "diagnostic report reuses a controller initialization seed"
        )
    return report


__all__ = [
    "BaselineRegisteredSeedArgvBindingV01Error",
    "BaselineSeedArgvRepeatEvidence",
    "DEFAULT_PREDECESSOR_REGISTRY",
    "DEFAULT_SUCCESSOR_REGISTRY",
    "FIELD_DOMAIN_BINDINGS",
    "FORBIDDEN_ARGV_OPTIONS",
    "FORBIDDEN_ARGV_PREFIXES",
    "FORBIDDEN_ARGV_TOKENS",
    "FORBIDDEN_META_EXIT_OPTIONS",
    "PREDECESSOR_REGISTRY_RAW_SHA256",
    "REPORT_SCHEMA_VERSION",
    "REPORT_STATUS",
    "REQUIRED_STATIC_ARGV_PAIRS",
    "SHARED_SEED_FIELD_NAMES",
    "SUCCESSOR_REGISTRY_RAW_SHA256",
    "UNRESOLVED_RUNTIME_BLOCKERS",
    "build_diagnostic_seed_argv_binding_report",
    "derive_expected_random_seed_specification",
    "validate_registry_pair",
    "verify_diagnostic_report_envelope",
]
