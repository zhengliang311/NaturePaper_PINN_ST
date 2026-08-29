"""Run a synthetic Linux filesystem smoke test for the locked-bundle tools.

This Python-3.6-compatible bootstrap uses only the standard library.  It never
opens a network connection, unpacks an archive, imports a downloaded artifact,
starts SUMO or TraCI, initializes CUDA, or runs PINN code.  It executes pinned
project bootstrap sources against one in-memory synthetic payload and retains
the resulting filesystem evidence under a caller-selected new directory.
"""

import argparse
import errno
import hashlib
import io
import json
import os
import platform
import stat
import sys
import types

SCHEMA_VERSION = "LOCKED_ARTIFACT_POSIX_SMOKE-v0.1"
RECEIPT_FILENAME = "posix_smoke_receipt.canonical.json"
MAX_SOURCE_BYTES = 1024 * 1024
PINNED_SOURCES = {
    "inspect_portable_artifact_archives_v01.py": (
        "aed3e1efc2644d341d3751a60194b8cde7c522a44af355c88228edf8f7ebbd05"
    ),
    "stage_locked_artifact_bundle_v01.py": (
        "639eba0bea5b6771b014e278a6b0c18935f5ba612f51e204f3fe61309dc34e8d"
    ),
    "verify_locked_artifact_bundle_v01.py": (
        "296c83564fcaf82c39b8ee3b549e9dc517f25f3bd6a36efcf95df6db804ad45d"
    ),
}


class PosixSmokeError(ValueError):
    """The synthetic POSIX smoke test failed closed."""


def _canonical_json_bytes(value):
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("ascii")


def _sha256_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


def _read_pinned_source(filename):
    expected_sha256 = PINNED_SOURCES[filename]
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    descriptor = os.open(path, flags)
    chunks = []
    count = 0
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise PosixSmokeError("pinned source is not one unique regular file")
        if before.st_size < 1 or before.st_size > MAX_SOURCE_BYTES:
            raise PosixSmokeError("pinned source size is outside its bound")
        while True:
            chunk = os.read(descriptor, min(1024 * 1024, MAX_SOURCE_BYTES + 1 - count))
            if not chunk:
                break
            chunks.append(chunk)
            count += len(chunk)
            if count > MAX_SOURCE_BYTES:
                raise PosixSmokeError("pinned source exceeded its read bound")
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    stable = ("st_dev", "st_ino", "st_mode", "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns")
    if any(getattr(before, field) != getattr(after, field) for field in stable):
        raise PosixSmokeError("pinned source changed while read")
    raw = b"".join(chunks)
    if len(raw) != before.st_size or _sha256_bytes(raw) != expected_sha256:
        raise PosixSmokeError("pinned source bytes differ")
    return path, raw


def _load_pinned_module(filename, module_name):
    path, raw = _read_pinned_source(filename)
    module = types.ModuleType(module_name)
    module.__file__ = path
    module.__package__ = None
    exec(compile(raw, path, "exec"), module.__dict__)
    return module


def _write_exclusive(path, raw, mode):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags, mode)
    try:
        os.fchmod(descriptor, mode)
        offset = 0
        while offset < len(raw):
            offset += os.write(descriptor, raw[offset:])
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _isolated_os_proxy(original_os, replacement_read):
    proxy = types.SimpleNamespace(**vars(original_os))
    proxy.read = replacement_read
    return proxy


def _expect_rejected_without_read(
    expected_exception,
    label,
    callback,
    read_counter,
    expected_message_fragment=None,
    expected_errno=None,
):
    if (expected_message_fragment is None) == (expected_errno is None):
        raise PosixSmokeError(label + " must bind exactly one expected failure reason")
    before = read_counter[0]
    try:
        callback()
    except expected_exception as error:
        if expected_errno is not None or expected_message_fragment not in str(error):
            raise PosixSmokeError(label + " failed for an unexpected inspection reason") from error
    except OSError as error:
        if expected_message_fragment is not None or error.errno != expected_errno:
            raise PosixSmokeError(
                label + " failed for an unexpected operating-system reason"
            ) from error
    else:
        raise PosixSmokeError(label + " was not rejected")
    if read_counter[0] != before:
        raise PosixSmokeError(label + " reached a content read")
    return True


class _MemoryResponse:
    def __init__(self, payload, final_url):
        self._stream = io.BytesIO(payload)
        self._url = final_url
        self.headers = {"Content-Length": str(len(payload))}

    def read(self, size=-1):
        return self._stream.read(size)

    def geturl(self):
        return self._url

    def close(self):
        self._stream.close()


def _synthetic_manifest(payload):
    digest = _sha256_bytes(payload)
    return {
        "artifacts": [
            {
                "artifact_id": "posix_smoke_artifact_001",
                "filename": "posix-smoke-0.1-py3-none-any.whl",
                "sha256": digest,
                "size_bytes": len(payload),
                "source_kind": "PYPI_WHEEL",
                "url": ("https://files.pythonhosted.org/posix-smoke.whl#sha256=" + digest),
            }
        ],
        "bundle_id": "posix_smoke_bundle",
        "execution_policy": {
            "artifact_execution_allowed": False,
            "artifact_unpacking_allowed": False,
            "pinn_training_allowed": False,
            "sumo_traffic_process_allowed": False,
            "traci_connection_allowed": False,
        },
        "network_policy": {
            "allowed_https_hosts": [
                "download-r2.pytorch.org",
                "download.pytorch.org",
                "files.pythonhosted.org",
                "github.com",
                "objects.githubusercontent.com",
                "raw.githubusercontent.com",
                "release-assets.githubusercontent.com",
            ],
            "redirect_policy": "FINAL_HOST_MUST_REMAIN_ALLOWLISTED",
            "url_credentials_forbidden": True,
        },
        "schema_version": "LOCKED_ARTIFACT_BUNDLE-v0.1",
    }


def _expect_bundle_rejected(verifier, callback, label, expected_message_fragment):
    try:
        callback()
    except verifier.staging.BundleError as error:
        if expected_message_fragment not in str(error):
            raise PosixSmokeError(
                label + " failed for an unexpected verification reason"
            ) from error
        return True
    raise PosixSmokeError(label + " was not rejected")


def run_smoke(work_root):
    """Run the retained synthetic smoke and return its canonical receipt object."""

    if os.name != "posix" or platform.system() != "Linux":
        raise PosixSmokeError("the POSIX smoke requires Linux")
    for attribute in ("O_NOFOLLOW", "O_NONBLOCK", "O_DIRECTORY"):
        if not hasattr(os, attribute):
            raise PosixSmokeError("platform lacks " + attribute)

    stager = _load_pinned_module("stage_locked_artifact_bundle_v01.py", "posix_smoke_stager")
    inspector = _load_pinned_module(
        "inspect_portable_artifact_archives_v01.py", "posix_smoke_inspector"
    )
    verifier = _load_pinned_module("verify_locked_artifact_bundle_v01.py", "posix_smoke_verifier")
    verifier._require_staging_helper()

    work_root = os.path.abspath(work_root)
    parent = stager._physical_existing_directory(os.path.dirname(work_root), "smoke parent")
    if os.path.lexists(work_root):
        raise PosixSmokeError("smoke work root already exists")
    os.mkdir(work_root, 0o700)
    os.chmod(work_root, 0o700)
    stager._fsync_directory(parent)

    primitive_root = os.path.join(work_root, "filesystem-primitives")
    os.mkdir(primitive_root, 0o700)
    os.chmod(primitive_root, 0o700)
    control = os.path.join(primitive_root, "control.bin")
    _write_exclusive(control, b"stable-control\n", 0o600)
    captured, state = inspector._read_stable_regular(control, 128, "control", 0o600)
    if captured != b"stable-control\n" or state["mode_octal"] != "0600":
        raise PosixSmokeError("stable regular-file positive control differs")

    mode_bad = os.path.join(primitive_root, "mode-bad.bin")
    _write_exclusive(mode_bad, b"mode-bad\n", 0o600)
    hard_source = os.path.join(primitive_root, "hard-source.bin")
    hard_alias = os.path.join(primitive_root, "hard-alias.bin")
    _write_exclusive(hard_source, b"hard-link\n", 0o400)
    os.link(hard_source, hard_alias)
    fifo = os.path.join(primitive_root, "fifo")
    os.mkfifo(fifo, 0o600)
    directory_input = os.path.join(primitive_root, "directory-input")
    os.mkdir(directory_input, 0o700)
    final_symlink = os.path.join(primitive_root, "final-symlink")
    os.symlink(control, final_symlink)
    physical_parent = os.path.join(primitive_root, "physical-parent")
    linked_parent = os.path.join(primitive_root, "linked-parent")
    os.mkdir(physical_parent, 0o700)
    linked_control = os.path.join(physical_parent, "linked-control.bin")
    _write_exclusive(linked_control, b"linked-parent\n", 0o600)
    os.symlink(physical_parent, linked_parent)

    read_counter = [0]
    original_inspector_os = inspector.os

    def forbidden_read(*_arguments, **_keywords):
        read_counter[0] += 1
        raise PosixSmokeError("negative fixture reached os.read")

    isolated_inspector_os = _isolated_os_proxy(original_inspector_os, forbidden_read)
    inspector.os = isolated_inspector_os
    try:
        filesystem_checks = {
            "directory_rejected_before_read": _expect_rejected_without_read(
                inspector.StaticInspectionError,
                "directory input",
                lambda: inspector._read_stable_regular(
                    directory_input, 128, "directory input", 0o600
                ),
                read_counter,
                expected_message_fragment="is not a regular file",
            ),
            "fifo_rejected_before_read": _expect_rejected_without_read(
                inspector.StaticInspectionError,
                "FIFO input",
                lambda: inspector._read_stable_regular(fifo, 128, "FIFO input", 0o600),
                read_counter,
                expected_message_fragment="is not a regular file",
            ),
            "final_symlink_rejected_before_read": _expect_rejected_without_read(
                inspector.StaticInspectionError,
                "final symlink",
                lambda: inspector._read_stable_regular(final_symlink, 128, "final symlink", 0o600),
                read_counter,
                expected_errno=errno.ELOOP,
            ),
            "hardlink_rejected_before_read": _expect_rejected_without_read(
                inspector.StaticInspectionError,
                "hard-link input",
                lambda: inspector._read_stable_regular(hard_source, 128, "hard-link input", 0o400),
                read_counter,
                expected_message_fragment="has a hard-link alias",
            ),
            "mode_mismatch_rejected_before_read": _expect_rejected_without_read(
                inspector.StaticInspectionError,
                "mode mismatch",
                lambda: inspector._read_stable_regular(mode_bad, 128, "mode mismatch", 0o400),
                read_counter,
                expected_message_fragment="mode differs",
            ),
            "symlinked_parent_rejected_before_read": _expect_rejected_without_read(
                inspector.StaticInspectionError,
                "symlinked parent",
                lambda: inspector._read_stable_regular(
                    os.path.join(linked_parent, "linked-control.bin"),
                    128,
                    "symlinked parent",
                    0o600,
                ),
                read_counter,
                expected_message_fragment="is not a physical directory",
            ),
        }
    finally:
        inspector.os = original_inspector_os
    if read_counter[0] != 0:
        raise PosixSmokeError("a negative filesystem fixture reached os.read")

    stager_read_counter = [0]
    original_stager_os = stager.os

    def forbidden_stager_read(*_arguments, **_keywords):
        stager_read_counter[0] += 1
        raise PosixSmokeError("stager FIFO fixture reached os.read")

    stager.os = _isolated_os_proxy(original_stager_os, forbidden_stager_read)
    try:
        filesystem_checks["stager_fifo_rejected_before_read"] = _expect_rejected_without_read(
            stager.BundleError,
            "stager FIFO manifest",
            lambda: stager._read_bounded_regular_file(fifo, 128),
            stager_read_counter,
            expected_message_fragment="manifest path is not a bounded regular file",
        )
    finally:
        stager.os = original_stager_os

    verifier_read_counter = [0]
    original_verifier_os = verifier.os

    def forbidden_verifier_read(*_arguments, **_keywords):
        verifier_read_counter[0] += 1
        raise PosixSmokeError("verifier FIFO fixture reached os.read")

    verifier.os = _isolated_os_proxy(original_verifier_os, forbidden_verifier_read)
    try:
        filesystem_checks["verifier_fifo_rejected_before_read"] = _expect_rejected_without_read(
            verifier.staging.BundleError,
            "verifier FIFO entry",
            lambda: verifier._regular_file_bytes(fifo),
            verifier_read_counter,
            expected_message_fragment="bundle entry is not a regular file",
        )
    finally:
        verifier.os = original_verifier_os

    payload = b"synthetic-locked-posix-smoke-v0.1\n"
    manifest_raw = _canonical_json_bytes(_synthetic_manifest(payload))
    manifest_sha256 = _sha256_bytes(manifest_raw)
    network_calls = [0]
    original_open_https = stager._open_https

    def memory_open(_url, _timeout):
        network_calls[0] += 1
        return _MemoryResponse(payload, "https://files.pythonhosted.org/posix-smoke.whl")

    stager._open_https = memory_open
    bundle_dir = os.path.join(work_root, "synthetic-bundle")
    try:
        staging_receipt = stager.stage_bundle(
            manifest_raw,
            manifest_sha256,
            bundle_dir,
            timeout_seconds=30,
            total_timeout_seconds=30,
        )
    finally:
        stager._open_https = original_open_https
    if network_calls[0] != 1:
        raise PosixSmokeError("synthetic response injection call count differs")

    verification_report = verifier.verify_bundle(manifest_raw, manifest_sha256, bundle_dir)
    artifact_path = os.path.join(bundle_dir, "posix-smoke-0.1-py3-none-any.whl")
    manifest_path = os.path.join(bundle_dir, "bundle_manifest.canonical.json")
    receipt_path = os.path.join(bundle_dir, "bundle_receipt.canonical.json")
    bundle_alias = os.path.join(work_root, "synthetic-bundle-alias")
    os.symlink(bundle_dir, bundle_alias)

    os.chmod(artifact_path, 0o600)
    artifact_mode_rejected = _expect_bundle_rejected(
        verifier,
        lambda: verifier.verify_bundle(manifest_raw, manifest_sha256, bundle_dir),
        "writable artifact mode",
        "bundle artifact mode is not read-only private",
    )
    os.chmod(artifact_path, 0o400)
    os.chmod(manifest_path, 0o644)
    manifest_control_mode_rejected = _expect_bundle_rejected(
        verifier,
        lambda: verifier.verify_bundle(manifest_raw, manifest_sha256, bundle_dir),
        "public manifest control-file mode",
        "bundle entry mode differs from the locked mode",
    )
    os.chmod(manifest_path, 0o600)
    os.chmod(receipt_path, 0o644)
    receipt_control_mode_rejected = _expect_bundle_rejected(
        verifier,
        lambda: verifier.verify_bundle(manifest_raw, manifest_sha256, bundle_dir),
        "public receipt control-file mode",
        "bundle entry mode differs from the locked mode",
    )
    os.chmod(receipt_path, 0o600)
    os.chmod(bundle_dir, 0o755)
    directory_mode_rejected = _expect_bundle_rejected(
        verifier,
        lambda: verifier.verify_bundle(manifest_raw, manifest_sha256, bundle_dir),
        "public bundle-directory mode",
        "bundle directory mode is not private",
    )
    os.chmod(bundle_dir, 0o700)
    symlink_bundle_rejected = _expect_bundle_rejected(
        verifier,
        lambda: verifier.verify_bundle(manifest_raw, manifest_sha256, bundle_alias),
        "symlinked bundle path",
        "must be an existing physical directory",
    )
    final_report = verifier.verify_bundle(manifest_raw, manifest_sha256, bundle_dir)

    if final_report != verification_report:
        raise PosixSmokeError("bundle verification report changed after restored negatives")
    if (
        final_report["staging_helper_sha256_observed"]
        != PINNED_SOURCES["stage_locked_artifact_bundle_v01.py"]
    ):
        raise PosixSmokeError("verifier loaded a different adjacent stager source")
    if (
        final_report["staging_helper_sha256_expected"]
        != PINNED_SOURCES["stage_locked_artifact_bundle_v01.py"]
        or final_report["staging_helper_sha256_matched_before_execution"] is not True
    ):
        raise PosixSmokeError("verifier did not bind the stager before execution")
    required_false = (
        "artifact_execution_absence_proven",
        "formal_runtime_admission",
        "publisher_authentication_proven",
        "receipt_origin_authenticated",
        "stager_code_identity_proven",
    )
    if any(final_report[field] is not False for field in required_false):
        raise PosixSmokeError("bundle report elevated a prohibited claim")

    receipt = {
        "configuration_independence_proven": False,
        "execution_boundary": {
            "archive_extraction_performed": False,
            "artifact_execution_performed": False,
            "cuda_initialized": False,
            "network_absence_independently_attested": False,
            "network_open_replaced_by_in_memory_response": True,
            "pinn_training_or_inference_performed": False,
            "sumo_or_traci_started": False,
        },
        "filesystem_checks": filesystem_checks,
        "formal_runtime_admission": False,
        "phase_a0_archive_inspection_performed": False,
        "platform": {
            "operating_system": platform.system(),
            "python_implementation": platform.python_implementation(),
            "python_version": platform.python_version(),
        },
        "production_source_sha256": dict(PINNED_SOURCES),
        "research_execution_authorized": False,
        "schema_version": SCHEMA_VERSION,
        "synthetic_bundle": {
            "adjacent_stager_sha256_matched_before_execution": True,
            "adjacent_stager_source_sha256_matched": True,
            "artifact_count": final_report["artifact_count"],
            "artifact_mode_rejected": artifact_mode_rejected,
            "artifact_set_sha256": final_report["artifact_set_sha256"],
            "bundle_directory_mode_octal": format(
                stat.S_IMODE(os.stat(bundle_dir, follow_symlinks=False).st_mode), "04o"
            ),
            "bundle_tree_complete": final_report["bundle_tree_complete"],
            "deterministic_receipt_bytes_matched": final_report[
                "deterministic_receipt_bytes_matched"
            ],
            "directory_mode_rejected": directory_mode_rejected,
            "manifest_control_mode_rejected": manifest_control_mode_rejected,
            "manifest_sha256": manifest_sha256,
            "receipt_control_mode_rejected": receipt_control_mode_rejected,
            "staging_receipt_sha256": _sha256_bytes(stager._canonical_json_bytes(staging_receipt)),
            "symlinked_bundle_rejected": symlink_bundle_rejected,
            "verifier_relationship": (
                "HASH_PINNED_ADJACENT_STAGER_DYNAMIC_REPLAY_NOT_INDEPENDENT_IMPLEMENTATION"
            ),
            "verification_report_sha256": _sha256_bytes(stager._canonical_json_bytes(final_report)),
        },
        "synthetic_only": True,
        "work_root_retained": True,
    }
    receipt_raw = _canonical_json_bytes(receipt)
    _write_exclusive(os.path.join(work_root, RECEIPT_FILENAME), receipt_raw, 0o600)
    stager._fsync_directory(work_root)
    return receipt


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-root", required=True)
    return parser.parse_args(argv)


def main(argv=None):
    arguments = _parse_args(argv)
    try:
        receipt = run_smoke(arguments.work_root)
    except (ImportError, OSError, PosixSmokeError, ValueError) as error:
        failure = {
            "error_message_sha256": _sha256_bytes(str(error).encode("utf-8", errors="replace")),
            "error_type": type(error).__name__,
            "formal_runtime_admission": False,
            "research_execution_authorized": False,
            "schema_version": SCHEMA_VERSION,
            "status": "FAIL",
        }
        sys.stderr.buffer.write(_canonical_json_bytes(failure))
        return 2
    sys.stdout.buffer.write(_canonical_json_bytes(receipt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
