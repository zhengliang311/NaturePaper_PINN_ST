#!/usr/bin/env python3
"""Replay one Phase A0 inspection with the same pinned inspector implementation."""

import argparse
import hashlib
import os
import stat
import sys
import types

EXPECTED_INSPECTOR_SOURCE_SHA256 = (
    "c8f70c127a9d6a05f7a3f01235747e3d9cd1143c848e7e8b86e9334cfde0edeb"
)


def _load_adjacent_inspector():
    path = os.path.join(
        os.path.dirname(os.path.realpath(__file__)),
        "inspect_portable_artifact_archives_v01.py",
    )
    if os.name != "nt" and (not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_NONBLOCK")):
        raise ImportError("platform lacks O_NOFOLLOW/O_NONBLOCK")
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    descriptor = os.open(path, flags)
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise ImportError("adjacent inspector is not a unique regular file")
        if before.st_size < 1 or before.st_size > 2 * 1024 * 1024:
            raise ImportError("adjacent inspector exceeds its source-size bound")
        chunks = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    names = (
        "st_dev",
        "st_ino",
        "st_mode",
        "st_nlink",
        "st_size",
        "st_mtime_ns",
        "st_ctime_ns",
        "st_uid",
        "st_gid",
    )
    if any(getattr(before, name) != getattr(after, name) for name in names):
        raise ImportError("adjacent inspector changed while read")
    source = b"".join(chunks)
    observed_sha256 = hashlib.sha256(source).hexdigest()
    if observed_sha256 != EXPECTED_INSPECTOR_SOURCE_SHA256:
        raise ImportError("adjacent inspector source hash differs from the pinned implementation")
    try:
        code = compile(source.decode("utf-8"), path, "exec", dont_inherit=True)
    except (SyntaxError, UnicodeDecodeError) as exc:
        raise ImportError("adjacent inspector source is invalid") from exc
    module = types.ModuleType("_adjacent_portable_artifact_static_inspector_v01")
    module.__file__ = path
    exec(code, module.__dict__)
    return module, observed_sha256


inspector, INSPECTOR_SOURCE_SHA256 = _load_adjacent_inspector()
REPORT_SCHEMA = "PORTABLE-ARTIFACT-STATIC-INSPECTION-VERIFICATION-v0.1"


def verify_inspection(
    contract_raw,
    portable_contract_raw,
    stage_manifest_raw,
    bundle_receipt_raw,
    expected_bundle_receipt_sha256,
    bundle_report_raw,
    expected_bundle_report_sha256,
    bundle_dir,
    inspection_receipt_raw,
    expected_inspection_receipt_sha256,
    operation_receipt_raw,
    expected_operation_receipt_sha256,
):
    """Replay all inputs with the pinned implementation and require exact receipt bytes."""

    inspector._sha256_value(expected_inspection_receipt_sha256, "external inspection receipt hash")
    inspector._sha256_value(expected_operation_receipt_sha256, "external operation receipt hash")
    inspector._require(
        inspector.sha256_bytes(inspection_receipt_raw) == expected_inspection_receipt_sha256,
        "inspection receipt external hash differs",
    )
    inspector._require(
        inspector.sha256_bytes(operation_receipt_raw) == expected_operation_receipt_sha256,
        "operation receipt external hash differs",
    )
    inspection_value = inspector.strict_json_bytes(
        inspection_receipt_raw, "inspection receipt", canonical=True
    )
    operation_value = inspector.strict_json_bytes(
        operation_receipt_raw, "operation receipt", canonical=True
    )
    inspector._require(
        inspection_value.get("schema_version") == inspector.INSPECTION_SCHEMA,
        "inspection receipt schema differs",
    )
    inspector._require(
        operation_value.get("schema_version") == inspector.OPERATION_SCHEMA,
        "operation receipt schema differs",
    )
    inspector._require(
        inspection_value.get("artifact_count") == 39
        and type(inspection_value.get("artifacts")) is list
        and len(inspection_value["artifacts"]) == 39,
        "inspection receipt artifact count differs",
    )
    inspector._require(
        inspection_value.get("formal_eligible") is False
        and inspection_value.get("research_execution_authorized") is False,
        "inspection receipt overclaims admission",
    )
    inspector._require(
        inspection_value.get("status") == "PASS_STATIC_INSPECTION_ONLY",
        "inspection receipt status differs",
    )
    inspection_claims = inspection_value.get("claims")
    inspector._require(
        type(inspection_claims) is dict
        and inspection_claims
        and all(value is False for value in inspection_claims.values()),
        "inspection receipt claims differ",
    )
    blockers = inspection_value.get("blockers")
    inspector._require(
        type(blockers) is list and blockers == sorted(set(blockers)),
        "inspection receipt blockers differ",
    )
    inspector._require(
        operation_value.get("formal_eligible") is False
        and operation_value.get("research_execution_authorized") is False,
        "operation receipt overclaims admission",
    )
    operation_claims = operation_value.get("claims")
    inspector._require(
        type(operation_claims) is dict
        and operation_claims
        and all(value is False for value in operation_claims.values()),
        "operation receipt claims differ",
    )
    inspector._require(
        operation_value.get("nofollow_open_required_and_used") is True
        and operation_value.get("nonblocking_open_before_fstat_required_and_used") is True
        and operation_value.get("parent_directory_descriptor_relative_open_required_and_used")
        is True
        and operation_value.get("stable_fstat_replay_performed") is True,
        "operation receipt file replay flags differ",
    )
    inspector._require(
        operation_value.get("inspection_receipt_sha256") == expected_inspection_receipt_sha256,
        "operation receipt does not bind the inspection receipt",
    )
    expected_inspection_raw, expected_operation_raw = inspector.inspect_bundle(
        contract_raw,
        portable_contract_raw,
        stage_manifest_raw,
        bundle_receipt_raw,
        expected_bundle_receipt_sha256,
        bundle_report_raw,
        expected_bundle_report_sha256,
        bundle_dir,
    )
    inspector._require(
        inspection_receipt_raw == expected_inspection_raw,
        "inspection receipt differs from the same-implementation replayed canonical receipt",
    )
    inspector._require(
        operation_receipt_raw == expected_operation_raw,
        "operation receipt differs from the same-implementation replayed private receipt",
    )
    return {
        "artifact_count": inspection_value["artifact_count"],
        "archive_extraction_absence_independently_attested": False,
        "blockers": blockers,
        "configuration_independence_proven": False,
        "deterministic_inspection_receipt_bytes_matched": True,
        "formal_eligible": False,
        "independent_parser_implementation_replay_passed": False,
        "inspection_receipt_sha256": expected_inspection_receipt_sha256,
        "inspector_source_sha256_expected": EXPECTED_INSPECTOR_SOURCE_SHA256,
        "inspector_source_sha256_observed": INSPECTOR_SOURCE_SHA256,
        "operation_receipt_bytes_matched": True,
        "operation_receipt_sha256": expected_operation_receipt_sha256,
        "payload_materialization_absence_independently_attested": False,
        "research_execution_authorized": False,
        "replay_implementation_relationship": "SAME_PINNED_INSPECTOR_IMPLEMENTATION",
        "same_implementation_replay_passed": True,
        "schema_version": REPORT_SCHEMA,
        "static_inspection_replay_passed": True,
    }


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspection-contract", required=True)
    parser.add_argument("--portable-contract", required=True)
    parser.add_argument("--stage-manifest", required=True)
    parser.add_argument("--bundle-receipt", required=True)
    parser.add_argument("--expected-bundle-receipt-sha256", required=True)
    parser.add_argument("--bundle-verification-report", required=True)
    parser.add_argument("--expected-bundle-verification-report-sha256", required=True)
    parser.add_argument("--bundle-dir", required=True)
    parser.add_argument("--inspection-receipt", required=True)
    parser.add_argument("--expected-inspection-receipt-sha256", required=True)
    parser.add_argument("--operation-receipt", required=True)
    parser.add_argument("--expected-operation-receipt-sha256", required=True)
    return parser.parse_args(argv)


def main(argv=None):
    arguments = _parse_args(argv)
    try:
        contract_raw, _ = inspector._read_stable_regular(
            arguments.inspection_contract, 1024 * 1024, "inspection contract"
        )
        portable_raw, _ = inspector._read_stable_regular(
            arguments.portable_contract, 16 * 1024 * 1024, "portable contract"
        )
        manifest_raw, _ = inspector._read_stable_regular(
            arguments.stage_manifest, 4 * 1024 * 1024, "stage manifest"
        )
        bundle_receipt_raw, _ = inspector._read_stable_regular(
            arguments.bundle_receipt, 16 * 1024 * 1024, "external bundle receipt"
        )
        bundle_report_raw, _ = inspector._read_stable_regular(
            arguments.bundle_verification_report,
            4 * 1024 * 1024,
            "external bundle verification report",
        )
        inspection_raw, _ = inspector._read_stable_regular(
            arguments.inspection_receipt, 64 * 1024 * 1024, "inspection receipt"
        )
        operation_raw, _ = inspector._read_stable_regular(
            arguments.operation_receipt, 16 * 1024 * 1024, "operation receipt"
        )
        report = verify_inspection(
            contract_raw,
            portable_raw,
            manifest_raw,
            bundle_receipt_raw,
            arguments.expected_bundle_receipt_sha256,
            bundle_report_raw,
            arguments.expected_bundle_verification_report_sha256,
            arguments.bundle_dir,
            inspection_raw,
            arguments.expected_inspection_receipt_sha256,
            operation_raw,
            arguments.expected_operation_receipt_sha256,
        )
    except (inspector.StaticInspectionError, OSError, ValueError) as exc:
        print(f"portable artifact inspection verification failed: {exc}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(inspector.canonical_json_bytes(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
