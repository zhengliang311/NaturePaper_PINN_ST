#!/usr/bin/env python3
"""Regenerate and verify a permanent TEST_ONLY baseline chronology bundle.

Exit 2 means the bundle or invocation failed closed.  Exit 3 means structural
verification succeeded but remains non-authorizing by design.  This program
never exits 0 after a successful verification, so it cannot be mistaken for a
production or scientific-admission command.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import fields
from pathlib import Path
from typing import Any

from cascade_pinn.sumo.baseline_selection_external_chronology_v01 import (
    BaselineSelectionExternalChronologyV01Error,
    verify_test_only_baseline_selection_chronology_v01,
)
from cascade_pinn.sumo.baseline_selection_raw_replay_v05 import (
    BaselineSelectionRawEvidenceV05,
)
from cascade_pinn.sumo.native_result_adapter import SumoNativeResultEvidence

BUNDLE_SCHEMA_VERSION = "T2-BASELINE-SELECTION-CHRONOLOGY-RAW-BUNDLE-v0.1.0"
MAX_MANIFEST_BYTES = 8_388_608
_EVIDENCE_FIELDS = {field.name for field in fields(BaselineSelectionRawEvidenceV05)}
_NATIVE_FIELDS = {field.name for field in fields(SumoNativeResultEvidence)}
_TOP_LEVEL_KEYS = {
    "evidence_paths",
    "expected_generator_source_commit",
    "journal_path",
    "key_registry_path",
    "locked_result_identity_manifest_path_or_null",
    "schema_version",
    "selection_candidate_path",
    "verification_time_unix_ns",
}


class BundleStructureError(ValueError):
    """Raised for an invalid raw bundle manifest or bounded path."""


def _load_manifest(path: Path) -> tuple[dict[str, Any], Path]:
    raw = path.read_bytes()
    if not raw or len(raw) > MAX_MANIFEST_BYTES or raw.startswith(b"\xef\xbb\xbf"):
        raise BundleStructureError("bundle manifest must be nonempty bounded BOM-free bytes")
    if b"\r" in raw or not raw.endswith(b"\n"):
        raise BundleStructureError("bundle manifest requires LF JSON with one terminal LF")

    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise BundleStructureError(f"duplicate bundle-manifest key: {key!r}")
            result[key] = value
        return result

    def reject_number(token: str) -> None:
        raise BundleStructureError(f"forbidden bundle-manifest number: {token!r}")

    try:
        manifest = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=unique,
            parse_float=reject_number,
            parse_constant=reject_number,
        )
    except BundleStructureError:
        raise
    except (UnicodeDecodeError, ValueError) as error:
        raise BundleStructureError("bundle manifest is not strict UTF-8 JSON") from error
    if type(manifest) is not dict or set(manifest) != _TOP_LEVEL_KEYS:
        raise BundleStructureError("bundle manifest has missing or additional fields")
    if manifest["schema_version"] != BUNDLE_SCHEMA_VERSION:
        raise BundleStructureError("bundle manifest schema differs")
    verification_time = manifest["verification_time_unix_ns"]
    if type(verification_time) is not int:
        raise BundleStructureError("verification_time_unix_ns must be an exact integer")
    evidence_paths = manifest["evidence_paths"]
    if type(evidence_paths) is not dict or set(evidence_paths) != _EVIDENCE_FIELDS:
        raise BundleStructureError("evidence_paths differs from the exact evidence field set")
    return manifest, path.resolve().parent


def _resolve_file(base: Path, value: object, *, name: str) -> Path:
    if type(value) is not str or not value or "\x00" in value:
        raise BundleStructureError(f"{name} must be a nonempty relative path")
    relative = Path(value)
    if relative.is_absolute() or ".." in relative.parts:
        raise BundleStructureError(f"{name} must remain below the bundle directory")
    resolved = (base / relative).resolve()
    try:
        resolved.relative_to(base)
    except ValueError as error:
        raise BundleStructureError(f"{name} escapes the bundle directory") from error
    if not resolved.is_file():
        raise BundleStructureError(f"{name} is not a regular file")
    return resolved


def _raw_map(base: Path, value: object, *, name: str) -> dict[str, bytes]:
    if type(value) is not dict or not value:
        raise BundleStructureError(f"{name} must be a nonempty object")
    result: dict[str, bytes] = {}
    for key, path_value in value.items():
        if type(key) is not str or not key:
            raise BundleStructureError(f"{name} has an invalid key")
        result[key] = _resolve_file(base, path_value, name=f"{name}.{key}").read_bytes()
    return result


def _load_evidence(base: Path, value: dict[str, Any]) -> BaselineSelectionRawEvidenceV05:
    scalar_fields = {
        "calibration_roster_raw",
        "comparator_registry_raw",
        "main_experiment_template_raw",
    }
    native_field = "native_evidence_by_execution_id"
    kwargs: dict[str, Any] = {}
    for name, path_value in value.items():
        if name in scalar_fields:
            kwargs[name] = _resolve_file(base, path_value, name=name).read_bytes()
        elif name == native_field:
            if type(path_value) is not dict or not path_value:
                raise BundleStructureError("native evidence path map must be nonempty")
            native_by_execution: dict[str, SumoNativeResultEvidence] = {}
            for execution_id, native_paths in path_value.items():
                if type(native_paths) is not dict or set(native_paths) != _NATIVE_FIELDS:
                    raise BundleStructureError(
                        f"native evidence {execution_id!r} differs from the exact field set"
                    )
                native_by_execution[execution_id] = SumoNativeResultEvidence(
                    **{
                        field_name: _resolve_file(
                            base,
                            native_paths[field_name],
                            name=f"native.{execution_id}.{field_name}",
                        ).read_bytes()
                        for field_name in _NATIVE_FIELDS
                    }
                )
            kwargs[name] = native_by_execution
        else:
            kwargs[name] = _raw_map(base, path_value, name=name)
    return BaselineSelectionRawEvidenceV05(**kwargs)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Verify and fully regenerate a permanently TEST_ONLY, non-authorizing "
            "baseline-selection signed chronology bundle."
        )
    )
    parser.add_argument("--bundle-manifest", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        manifest, base = _load_manifest(args.bundle_manifest)
        evidence = _load_evidence(base, manifest["evidence_paths"])
        locked_path_value = manifest["locked_result_identity_manifest_path_or_null"]
        if locked_path_value is None:
            locked_raw = None
        else:
            locked_raw = _resolve_file(
                base,
                locked_path_value,
                name="locked_result_identity_manifest_path_or_null",
            ).read_bytes()
        journal_raw = _resolve_file(
            base, manifest["journal_path"], name="journal_path"
        ).read_bytes()
        result = verify_test_only_baseline_selection_chronology_v01(
            journal_raw=journal_raw,
            key_registry_raw=_resolve_file(
                base, manifest["key_registry_path"], name="key_registry_path"
            ).read_bytes(),
            selection_candidate_raw=_resolve_file(
                base, manifest["selection_candidate_path"], name="selection_candidate_path"
            ).read_bytes(),
            evidence=evidence,
            expected_generator_source_commit=manifest["expected_generator_source_commit"],
            verification_time_unix_ns=manifest["verification_time_unix_ns"],
            locked_result_identity_manifest_raw_or_null=locked_raw,
        )
        if args.output is None:
            sys.stdout.buffer.write(result.report_raw)
        else:
            args.output.write_bytes(result.report_raw)
    except (
        BaselineSelectionExternalChronologyV01Error,
        BundleStructureError,
        OSError,
        TypeError,
        ValueError,
    ) as error:
        print(f"FAIL_CLOSED: {error}", file=sys.stderr)
        return 2
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
