#!/usr/bin/env python3
"""Independently replay one staged, hash-pinned artifact bundle."""

import argparse
import hashlib
import os
import stat
import sys
import types

EXPECTED_STAGING_HELPER_SHA256 = "639eba0bea5b6771b014e278a6b0c18935f5ba612f51e204f3fe61309dc34e8d"
MAX_STAGING_HELPER_SOURCE_BYTES = 1024 * 1024


class VerificationBootstrapError(ValueError):
    """The verifier could not authenticate its adjacent staging helper."""


def _load_adjacent_staging_helper():
    path = os.path.join(
        os.path.dirname(os.path.realpath(__file__)),
        "stage_locked_artifact_bundle_v01.py",
    )
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    descriptor = os.open(path, flags)
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise ImportError("adjacent staging helper is not a unique regular file")
        if before.st_size < 1 or before.st_size > MAX_STAGING_HELPER_SOURCE_BYTES:
            raise ImportError("adjacent staging helper exceeds its source-size bound")
        chunks = []
        byte_count = 0
        while True:
            chunk = os.read(
                descriptor,
                min(
                    1024 * 1024,
                    MAX_STAGING_HELPER_SOURCE_BYTES + 1 - byte_count,
                ),
            )
            if not chunk:
                break
            chunks.append(chunk)
            byte_count += len(chunk)
            if byte_count > MAX_STAGING_HELPER_SOURCE_BYTES:
                raise ImportError("adjacent staging helper exceeded its read bound")
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    stable_fields = (
        "st_dev",
        "st_ino",
        "st_mode",
        "st_nlink",
        "st_size",
        "st_mtime_ns",
        "st_ctime_ns",
    )
    if any(getattr(before, field) != getattr(after, field) for field in stable_fields):
        raise ImportError("adjacent staging helper changed while it was read")
    source = b"".join(chunks)
    if len(source) != before.st_size:
        raise ImportError("adjacent staging helper size changed while it was read")
    observed_sha256 = hashlib.sha256(source).hexdigest()
    if observed_sha256 != EXPECTED_STAGING_HELPER_SHA256:
        raise ImportError("adjacent staging helper SHA-256 does not match the embedded expectation")
    try:
        code = compile(source.decode("utf-8"), path, "exec", dont_inherit=True)
    except (SyntaxError, UnicodeDecodeError) as exc:
        raise ImportError("adjacent staging helper source is invalid") from exc
    module = types.ModuleType("_adjacent_stage_locked_artifact_bundle_v01")
    module.__file__ = path
    exec(code, module.__dict__)
    return module, path, observed_sha256


try:
    staging, STAGING_HELPER_PATH, STAGING_HELPER_SHA256 = _load_adjacent_staging_helper()
except (ImportError, OSError):
    staging = None
    STAGING_HELPER_PATH = None
    STAGING_HELPER_SHA256 = None
    _STAGING_HELPER_AUTHENTICATED = False
else:
    _STAGING_HELPER_AUTHENTICATED = True


REPORT_SCHEMA_VERSION = "LOCKED_ARTIFACT_BUNDLE_VERIFICATION-v0.1"


def _require_staging_helper():
    if not _STAGING_HELPER_AUTHENTICATED:
        raise VerificationBootstrapError("adjacent staging helper could not be authenticated")


def _regular_file_bytes(path, expected_size=None, expected_mode=None):
    _require_staging_helper()
    if os.path.islink(path):
        raise staging.BundleError("bundle contains a symbolic link")
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    descriptor = os.open(path, flags)
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise staging.BundleError("bundle entry is not a regular file")
        if before.st_nlink != 1:
            raise staging.BundleError("bundle entry has an external hard-link alias")
        if expected_size is not None and before.st_size != expected_size:
            raise staging.BundleError("bundle entry size differs from the lock")
        if expected_mode is not None and os.name != "nt":
            if stat.S_IMODE(before.st_mode) != expected_mode:
                raise staging.BundleError("bundle entry mode differs from the locked mode")
            if before.st_uid != os.geteuid():
                raise staging.BundleError("bundle entry owner differs from the verification user")
        chunks = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    stable_fields = (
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
    if any(getattr(before, field) != getattr(after, field) for field in stable_fields):
        raise staging.BundleError("bundle entry changed while it was read")
    return b"".join(chunks)


def _sha256_file(path, expected_size, expected_mode):
    _require_staging_helper()
    if os.path.islink(path):
        raise staging.BundleError("bundle contains a symbolic link")
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    descriptor = os.open(path, flags)
    digest = hashlib.sha256()
    byte_count = 0
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise staging.BundleError("bundle artifact is not a regular file")
        if before.st_nlink != 1:
            raise staging.BundleError("bundle artifact has an external hard-link alias")
        if before.st_size != expected_size:
            raise staging.BundleError("bundle artifact size differs from the lock")
        if os.name != "nt" and stat.S_IMODE(before.st_mode) != expected_mode:
            raise staging.BundleError("bundle artifact mode is not read-only private")
        if os.name != "nt" and before.st_uid != os.geteuid():
            raise staging.BundleError("bundle artifact owner differs from the verification user")
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            byte_count += len(chunk)
            if byte_count > expected_size:
                raise staging.BundleError("bundle artifact exceeded its locked size")
            digest.update(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    stable_fields = (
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
    if any(getattr(before, field) != getattr(after, field) for field in stable_fields):
        raise staging.BundleError("bundle artifact changed while it was hashed")
    if byte_count != expected_size:
        raise staging.BundleError("bundle artifact byte count differs from the lock")
    return digest.hexdigest()


def verify_bundle(manifest_raw, expected_manifest_sha256, bundle_dir):
    """Replay exact manifest, tree, artifact, and staging-receipt bytes."""

    _require_staging_helper()

    expected_manifest_sha256 = staging._sha256(expected_manifest_sha256, "expected manifest hash")
    if staging._sha256_bytes(manifest_raw) != expected_manifest_sha256:
        raise staging.BundleError("manifest bytes differ from the externally expected hash")
    manifest = staging.validate_manifest(manifest_raw)

    bundle_dir = staging._physical_existing_directory(bundle_dir, "bundle path")
    directory_before = os.stat(bundle_dir, follow_symlinks=False)
    if os.name != "nt" and stat.S_IMODE(directory_before.st_mode) != 0o700:
        raise staging.BundleError("bundle directory mode is not private")
    if os.name != "nt" and directory_before.st_uid != os.geteuid():
        raise staging.BundleError("bundle directory owner differs from the verification user")
    expected_names = {
        "bundle_manifest.canonical.json",
        "bundle_receipt.canonical.json",
    }
    expected_names.update(record["filename"] for record in manifest["artifacts"])
    observed_names = set(os.listdir(bundle_dir))
    if observed_names != expected_names:
        raise staging.BundleError("bundle tree has missing or undeclared entries")

    captured_manifest_raw = _regular_file_bytes(
        os.path.join(bundle_dir, "bundle_manifest.canonical.json"),
        expected_size=len(manifest_raw),
        expected_mode=0o600,
    )
    if captured_manifest_raw != manifest_raw:
        raise staging.BundleError("captured manifest bytes differ from the authority")

    artifact_receipts = []
    for record in manifest["artifacts"]:
        observed_sha256 = _sha256_file(
            os.path.join(bundle_dir, record["filename"]), record["size_bytes"], 0o400
        )
        if observed_sha256 != record["sha256"]:
            raise staging.BundleError("bundle artifact SHA-256 differs from the lock")
        artifact_receipts.append(
            {
                "artifact_id": record["artifact_id"],
                "filename": record["filename"],
                "sha256": observed_sha256,
                "size_bytes": record["size_bytes"],
                "source_url_sha256": staging._sha256_bytes(record["url"].encode("utf-8")),
            }
        )
    artifact_set_sha256 = staging._sha256_bytes(staging._canonical_json_bytes(artifact_receipts))
    expected_receipt = {
        "artifact_set_sha256": artifact_set_sha256,
        "artifacts": artifact_receipts,
        "bundle_id": manifest["bundle_id"],
        "execution_claims": {
            "artifact_execution_performed": False,
            "artifact_unpacking_performed": False,
            "pinn_training_performed": False,
            "sumo_traffic_process_started": False,
            "traci_connection_opened": False,
        },
        "manifest_sha256": expected_manifest_sha256,
        "schema_version": staging.RECEIPT_SCHEMA_VERSION,
    }
    expected_receipt_raw = staging._canonical_json_bytes(expected_receipt)
    receipt_raw = _regular_file_bytes(
        os.path.join(bundle_dir, "bundle_receipt.canonical.json"),
        expected_size=len(expected_receipt_raw),
        expected_mode=0o600,
    )
    staging._load_manifest(receipt_raw)
    if receipt_raw != expected_receipt_raw:
        raise staging.BundleError("bundle receipt is not the independently derived receipt")
    if set(os.listdir(bundle_dir)) != expected_names:
        raise staging.BundleError("bundle tree changed during verification")
    directory_after = os.stat(bundle_dir, follow_symlinks=False)
    stable_directory_fields = (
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
    if any(
        getattr(directory_before, field) != getattr(directory_after, field)
        for field in stable_directory_fields
    ):
        raise staging.BundleError("bundle directory changed during verification")
    return {
        "artifact_byte_count": sum(record["size_bytes"] for record in manifest["artifacts"]),
        "artifact_bytes_verified": True,
        "artifact_count": len(manifest["artifacts"]),
        "artifact_execution_absence_proven": False,
        "artifact_set_sha256": artifact_set_sha256,
        "bundle_id": manifest["bundle_id"],
        "bundle_tree_complete": True,
        "deterministic_receipt_bytes_matched": True,
        "formal_runtime_admission": False,
        "manifest_sha256": expected_manifest_sha256,
        "publisher_authentication_proven": False,
        "receipt_origin_authenticated": False,
        "schema_version": REPORT_SCHEMA_VERSION,
        "stager_code_identity_proven": False,
        "staging_helper_sha256_expected": EXPECTED_STAGING_HELPER_SHA256,
        "staging_helper_sha256_matched_before_execution": True,
        "staging_helper_sha256_observed": STAGING_HELPER_SHA256,
    }


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--expected-manifest-sha256", required=True)
    parser.add_argument("--bundle-dir", required=True)
    return parser.parse_args(argv)


def main(argv=None):
    arguments = _parse_args(argv)
    try:
        _require_staging_helper()
        manifest_raw = staging._read_bounded_regular_file(
            arguments.manifest, staging.MAX_MANIFEST_BYTES
        )
        report = verify_bundle(
            manifest_raw, arguments.expected_manifest_sha256, arguments.bundle_dir
        )
    except (OSError, ValueError) as exc:
        print(f"locked bundle verification failed: {exc}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(staging._canonical_json_bytes(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
