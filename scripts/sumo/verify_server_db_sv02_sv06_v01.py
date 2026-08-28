#!/usr/bin/env python3
"""Read-only independent verifier for the DB-SV02--DB-SV06 microgates."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from cascade_pinn.sumo.db_sv02_sv06_v01 import (
    CONTRACT_SHA256,
    ROLE_IDS,
    load_contract,
    verify_failure_evidence_bytes,
    verify_observation_bytes,
    verify_paired_observation_bytes,
)


def _read(path: Path, *, maximum: int) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"input must be a non-symlink regular file: {path}")
    raw = path.read_bytes()
    if not raw or len(raw) > maximum:
        raise ValueError(f"input is absent or exceeds its byte bound: {path}")
    return raw


def _emit(value: object) -> None:
    sys.stdout.buffer.write(
        (
            json.dumps(
                value,
                allow_nan=False,
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            )
            + "\n"
        ).encode("ascii")
    )


def _common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--campaign-id", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--runtime-lock", required=True, type=Path)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("contract")

    observation = commands.add_parser("observation")
    _common(observation)
    observation.add_argument("--receipt", required=True, type=Path)
    observation.add_argument("--runtime-receipt", required=True, type=Path)
    observation.add_argument("--runtime-deployment-manifest", required=True, type=Path)

    pair = commands.add_parser("pair")
    _common(pair)
    for prefix in ("reference", "compatibility"):
        pair.add_argument(f"--{prefix}-receipt", required=True, type=Path)
        pair.add_argument(f"--{prefix}-runtime-receipt", required=True, type=Path)
        pair.add_argument(f"--{prefix}-runtime-deployment-manifest", required=True, type=Path)

    failure = commands.add_parser("failure")
    failure.add_argument("--receipt", required=True, type=Path)
    failure.add_argument("--campaign-id", required=True)
    failure.add_argument("--fixture-archive-sha256", required=True)
    failure.add_argument("--role-id", required=True, choices=ROLE_IDS)
    failure.add_argument("--run-id", required=True)
    failure.add_argument("--runtime-receipt-sha256", required=True)
    failure.add_argument("--source-commit", required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    if arguments.command == "contract":
        contract, raw = load_contract()
        _emit(
            {
                "contract_sha256": CONTRACT_SHA256,
                "gate_decision": contract["gate_decision"],
                "gate_statuses": [
                    {"gate_id": item["gate_id"], "status": item["status"]}
                    for item in contract["gates"]
                ],
                "machine_effect_status": contract["machine_difference_policy"][
                    "machine_effect_status"
                ],
                "raw_byte_count": len(raw),
                "status": contract["status"],
            }
        )
        return 0
    if arguments.command == "failure":
        result = verify_failure_evidence_bytes(
            _read(arguments.receipt, maximum=96_000_000),
            expected_campaign_id=arguments.campaign_id,
            expected_fixture_archive_sha256=arguments.fixture_archive_sha256,
            expected_role_id=arguments.role_id,
            expected_run_id=arguments.run_id,
            expected_runtime_receipt_sha256=arguments.runtime_receipt_sha256,
            source_commit=arguments.source_commit,
        )
        _emit(result)
        return 0
    runtime_lock = _read(arguments.runtime_lock, maximum=2_000_000)
    if arguments.command == "observation":
        result = verify_observation_bytes(
            _read(arguments.receipt, maximum=32_000_000),
            _read(arguments.runtime_receipt, maximum=32_000_000),
            _read(arguments.runtime_deployment_manifest, maximum=2_000_000),
            expected_campaign_id=arguments.campaign_id,
            expected_run_id=arguments.run_id,
            source_commit=arguments.source_commit,
            runtime_lock_raw=runtime_lock,
        )
        _emit(
            {
                "artifact_sha256": result.artifact_sha256,
                "campaign_id": result.campaign_id,
                "gate_ids": list(result.gate_ids),
                "machine_fingerprint": result.machine_fingerprint,
                "research_execution_authorized": False,
                "role_id": result.role_id,
                "run_id": result.run_id,
                "session_semantics_sha256": result.session_semantics_sha256,
                "source_commit": result.source_commit,
                "status": result.status,
            }
        )
        return 0
    result = verify_paired_observation_bytes(
        _read(arguments.reference_receipt, maximum=32_000_000),
        _read(arguments.reference_runtime_receipt, maximum=32_000_000),
        _read(arguments.reference_runtime_deployment_manifest, maximum=2_000_000),
        _read(arguments.compatibility_receipt, maximum=32_000_000),
        _read(arguments.compatibility_runtime_receipt, maximum=32_000_000),
        _read(arguments.compatibility_runtime_deployment_manifest, maximum=2_000_000),
        expected_campaign_id=arguments.campaign_id,
        expected_run_id=arguments.run_id,
        source_commit=arguments.source_commit,
        runtime_lock_raw=runtime_lock,
    )
    sys.stdout.buffer.write(result.canonical_json_bytes())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
