"""Derive domain-separated algorithmic seeds from the frozen seed registry."""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

if __package__:
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_file,
        require_bool,
        require_exact_keys,
        require_identifier,
        require_int,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
else:  # pragma: no cover - exercised by direct CLI smoke tests
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_file,
        require_bool,
        require_exact_keys,
        require_identifier,
        require_int,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )


DEFAULT_REGISTRY = Path("configs/environments/seed_registry_v0.1.json")


def validate_registry(registry: dict[str, Any]) -> None:
    require_exact_keys(
        registry,
        {
            "derivation",
            "domains",
            "pythonhashseed_must_be_set_before_interpreter_start",
            "registry_id",
            "schema_version",
            "scientific_replicates_must_be_declared_separately",
            "seed_controls_algorithmic_randomness_only",
        },
        name="seed registry",
    )
    if registry["schema_version"] != "SEED_REGISTRY-v0.1":
        raise ComputeAuditError("unsupported seed registry")
    require_identifier(registry["registry_id"], name="seed registry id")
    derivation = require_exact_keys(
        registry["derivation"],
        {
            "algorithm",
            "domain_prefix",
            "root_seed_hex",
            "uint31_modulus",
            "zero_replacement",
        },
        name="seed derivation",
    )
    if derivation["algorithm"] != "SHA256_DOMAIN_SEPARATED_UINT31-v1":
        raise ComputeAuditError("unsupported seed derivation")
    if type(derivation["domain_prefix"]) is not str or not derivation["domain_prefix"]:
        raise ComputeAuditError("seed domain prefix must be non-empty")
    if (
        type(derivation["root_seed_hex"]) is not str
        or re.fullmatch(r"[0-9a-f]{64}", derivation["root_seed_hex"]) is None
    ):
        raise ComputeAuditError("root seed must be 32-byte lowercase hex")
    modulus = require_int(derivation["uint31_modulus"], name="seed modulus", minimum=3)
    replacement = require_int(derivation["zero_replacement"], name="zero replacement", minimum=1)
    if modulus != 2**31 - 1 or replacement >= modulus:
        raise ComputeAuditError("seed integer mapping differs from v0.1")
    domains = registry["domains"]
    if type(domains) is not list or domains != sorted(set(domains)) or not domains:
        raise ComputeAuditError("seed domains must be a non-empty sorted unique list")
    for domain in domains:
        require_identifier(domain, name="seed domain")
    for name in (
        "pythonhashseed_must_be_set_before_interpreter_start",
        "scientific_replicates_must_be_declared_separately",
        "seed_controls_algorithmic_randomness_only",
    ):
        if not require_bool(registry[name], name=name):
            raise ComputeAuditError(f"{name} must remain true")
    if "python_hash" not in domains:
        raise ComputeAuditError("seed registry must contain the Python hash domain")


def _frame(value: str) -> bytes:
    raw = value.encode("utf-8")
    return len(raw).to_bytes(4, "big") + raw


def derive_seed(
    registry: dict[str, Any],
    *,
    experiment_id: str,
    scientific_replicate_id: str,
    algorithmic_repeat_index: int,
    domain: str,
) -> int:
    validate_registry(registry)
    require_identifier(experiment_id, name="experiment id")
    require_identifier(scientific_replicate_id, name="scientific replicate id")
    algorithmic_repeat_index = require_int(
        algorithmic_repeat_index, name="algorithmic repeat index", minimum=0
    )
    if domain not in registry["domains"]:
        raise ComputeAuditError("seed domain is not registered")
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


def build_assignment(
    *,
    registry: dict[str, Any],
    registry_raw: bytes,
    experiment_id: str,
    scientific_replicate_id: str,
    scientific_replicate_unit: str,
    algorithmic_repeat_index: int,
) -> dict[str, Any]:
    validate_registry(registry)
    experiment_id = require_identifier(experiment_id, name="experiment id")
    scientific_replicate_id = require_identifier(
        scientific_replicate_id, name="scientific replicate id"
    )
    scientific_replicate_unit = require_identifier(
        scientific_replicate_unit, name="scientific replicate unit"
    )
    algorithmic_repeat_index = require_int(
        algorithmic_repeat_index, name="algorithmic repeat index", minimum=0
    )
    seeds = {
        domain: derive_seed(
            registry,
            experiment_id=experiment_id,
            scientific_replicate_id=scientific_replicate_id,
            algorithmic_repeat_index=algorithmic_repeat_index,
            domain=domain,
        )
        for domain in registry["domains"]
    }
    payload: dict[str, Any] = {
        "algorithmic_repeat_index": algorithmic_repeat_index,
        "experiment_id": experiment_id,
        "pythonhashseed_export_value": str(seeds["python_hash"]),
        "pythonhashseed_must_be_set_before_interpreter_start": True,
        "registry_sha256": sha256_bytes(registry_raw),
        "schema_version": "SEED_ASSIGNMENT-v0.1",
        "scientific_replicate_id": scientific_replicate_id,
        "scientific_replicate_unit": scientific_replicate_unit,
        "seed_is_not_a_scientific_replicate": True,
        "seeds": seeds,
    }
    payload["assignment_sha256"] = sha256_value(payload)
    return payload


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--experiment-id", required=True)
    parser.add_argument("--scientific-replicate-id", required=True)
    parser.add_argument("--scientific-replicate-unit", required=True)
    parser.add_argument("--algorithmic-repeat-index", type=int, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    registry, registry_raw = load_json_file(
        args.registry, name="seed registry", require_canonical=False
    )
    assignment = build_assignment(
        registry=registry,
        registry_raw=registry_raw,
        experiment_id=args.experiment_id,
        scientific_replicate_id=args.scientific_replicate_id,
        scientific_replicate_unit=args.scientific_replicate_unit,
        algorithmic_repeat_index=args.algorithmic_repeat_index,
    )
    raw = canonical_json_bytes(assignment)
    if args.output is None:
        sys.stdout.buffer.write(raw)
    else:
        write_exclusive(args.output, raw)
        sys.stdout.write(f"{assignment['assignment_sha256']}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
