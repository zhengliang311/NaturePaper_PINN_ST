#!/usr/bin/env python3
"""Download an exact, hash-pinned runtime bundle without executing it.

This bootstrap intentionally uses only the Python standard library and remains
compatible with CPython 3.6 so that it can run before the locked interpreter is
available.  It creates a new directory, retains exact manifest bytes, streams
each HTTPS artifact once, and publishes a deterministic receipt only after all
size and SHA-256 checks pass.  It never unpacks or executes downloaded bytes.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import time
import urllib.parse
import urllib.request

SCHEMA_VERSION = "LOCKED_ARTIFACT_BUNDLE-v0.1"
RECEIPT_SCHEMA_VERSION = "LOCKED_ARTIFACT_BUNDLE_RECEIPT-v0.1"
SAFE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
SAFE_FILENAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,245}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
ALLOWED_HTTPS_HOSTS = (
    "download-r2.pytorch.org",
    "download.pytorch.org",
    "files.pythonhosted.org",
    "github.com",
    "objects.githubusercontent.com",
    "raw.githubusercontent.com",
    "release-assets.githubusercontent.com",
)
MAX_MANIFEST_BYTES = 4 * 1024 * 1024
MAX_ARTIFACT_COUNT = 512
MAX_TOTAL_ARTIFACT_BYTES = 16 * 1024 * 1024 * 1024
MIN_FREE_RESERVE_BYTES = 1024 * 1024 * 1024
MAX_TOTAL_TIMEOUT_SECONDS = 24 * 60 * 60
CONTROL_FILENAMES = {
    "bundle_manifest.canonical.json",
    "bundle_receipt.canonical.json",
}


class BundleError(ValueError):
    """Raised when a bundle specification or downloaded artifact is invalid."""


def _canonical_json_bytes(value):
    try:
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
    except (TypeError, ValueError) as exc:
        raise BundleError("value is not canonical-JSON serializable") from exc


def _sha256_bytes(raw):
    if type(raw) is not bytes:
        raise TypeError("raw must be exact bytes")
    return hashlib.sha256(raw).hexdigest()


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise BundleError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_constant(value):
    raise BundleError(f"non-finite JSON number is forbidden: {value}")


def _reject_float(value):
    raise BundleError(f"JSON floats are forbidden: {value}")


def _load_manifest(raw):
    if type(raw) is not bytes:
        raise TypeError("manifest raw bytes are required")
    if not raw or len(raw) > MAX_MANIFEST_BYTES:
        raise BundleError("manifest byte count is empty or exceeds the fixed bound")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise BundleError("manifest has a BOM or CR byte")
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
            parse_float=_reject_float,
        )
    except (UnicodeDecodeError, ValueError) as exc:
        if isinstance(exc, BundleError):
            raise
        raise BundleError("manifest is not strict UTF-8 JSON") from exc
    if type(value) is not dict:
        raise BundleError("manifest must be a JSON object")
    if raw != _canonical_json_bytes(value):
        raise BundleError("manifest is not canonical JSON with one terminal LF")
    return value


def _exact_keys(value, expected, name):
    if type(value) is not dict or set(value) != set(expected):
        raise BundleError(f"{name} keys differ")
    return value


def _safe_id(value, name):
    if type(value) is not str or SAFE_ID_RE.fullmatch(value) is None:
        raise BundleError(f"{name} is not a safe identifier")
    return value


def _sha256(value, name):
    if type(value) is not str or SHA256_RE.fullmatch(value) is None:
        raise BundleError(f"{name} is not lowercase SHA-256")
    return value


def _positive_int(value, name):
    if type(value) is not int or value <= 0:
        raise BundleError(f"{name} must be a positive integer")
    return value


def _validate_https_url(value, expected_sha256, name):
    if type(value) is not str or not value or value != value.strip():
        raise BundleError(f"{name} must be a trimmed HTTPS URL")
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HTTPS_HOSTS:
        raise BundleError(f"{name} uses a forbidden scheme or host")
    if parsed.username is not None or parsed.password is not None or parsed.port is not None:
        raise BundleError(f"{name} embeds authority material")
    if parsed.query:
        raise BundleError(f"{name} contains a query string")
    if parsed.fragment and parsed.fragment != f"sha256={expected_sha256}":
        raise BundleError(f"{name} has a nonbinding fragment")
    return value


def validate_manifest(raw):
    """Return a strict validated manifest without downloading anything."""

    manifest = _load_manifest(raw)
    _exact_keys(
        manifest,
        {
            "artifacts",
            "bundle_id",
            "execution_policy",
            "network_policy",
            "schema_version",
        },
        "bundle manifest",
    )
    if manifest["schema_version"] != SCHEMA_VERSION:
        raise BundleError("bundle schema version differs")
    _safe_id(manifest["bundle_id"], "bundle id")

    network = _exact_keys(
        manifest["network_policy"],
        {"allowed_https_hosts", "redirect_policy", "url_credentials_forbidden"},
        "network policy",
    )
    if network != {
        "allowed_https_hosts": list(ALLOWED_HTTPS_HOSTS),
        "redirect_policy": "FINAL_HOST_MUST_REMAIN_ALLOWLISTED",
        "url_credentials_forbidden": True,
    }:
        raise BundleError("network policy differs from the bootstrap policy")

    execution = _exact_keys(
        manifest["execution_policy"],
        {
            "artifact_execution_allowed",
            "artifact_unpacking_allowed",
            "pinn_training_allowed",
            "sumo_traffic_process_allowed",
            "traci_connection_allowed",
        },
        "execution policy",
    )
    if execution != {
        "artifact_execution_allowed": False,
        "artifact_unpacking_allowed": False,
        "pinn_training_allowed": False,
        "sumo_traffic_process_allowed": False,
        "traci_connection_allowed": False,
    }:
        raise BundleError("bundle staging must prohibit unpacking and execution")

    artifacts = manifest["artifacts"]
    if type(artifacts) is not list or not artifacts:
        raise BundleError("artifact records must be a non-empty list")
    if len(artifacts) > MAX_ARTIFACT_COUNT:
        raise BundleError("artifact count exceeds the fixed bound")
    ids = []
    filenames = []
    total_size_bytes = 0
    for index, record in enumerate(artifacts):
        _exact_keys(
            record,
            {"artifact_id", "filename", "sha256", "size_bytes", "source_kind", "url"},
            f"artifact record {index}",
        )
        artifact_id = _safe_id(record["artifact_id"], "artifact id")
        filename = record["filename"]
        if type(filename) is not str or SAFE_FILENAME_RE.fullmatch(filename) is None:
            raise BundleError("artifact filename is unsafe")
        if filename in {".", ".."} or os.path.basename(filename) != filename:
            raise BundleError("artifact filename is not one path component")
        if filename in CONTROL_FILENAMES:
            raise BundleError("artifact filename collides with a bundle control file")
        digest = _sha256(record["sha256"], "artifact hash")
        size_bytes = _positive_int(record["size_bytes"], "artifact size")
        total_size_bytes += size_bytes
        if total_size_bytes > MAX_TOTAL_ARTIFACT_BYTES:
            raise BundleError("total artifact byte count exceeds the fixed bound")
        _safe_id(record["source_kind"], "artifact source kind")
        _validate_https_url(record["url"], digest, "artifact URL")
        ids.append(artifact_id)
        filenames.append(filename)
    if ids != sorted(ids) or len(ids) != len(set(ids)):
        raise BundleError("artifact ids must be sorted and unique")
    if len(filenames) != len(set(filenames)):
        raise BundleError("artifact filenames must be unique")
    return manifest


def _validate_final_url(value):
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HTTPS_HOSTS:
        raise BundleError("redirected artifact URL left the HTTPS allowlist")
    if parsed.username is not None or parsed.password is not None or parsed.port is not None:
        raise BundleError("redirected artifact URL embeds authority material")


class _AllowlistedRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        _validate_final_url(new_url)
        return super().redirect_request(request, file_pointer, code, message, headers, new_url)


def _open_https(url, timeout_seconds):
    request_url = urllib.parse.urldefrag(url)[0]
    request = urllib.request.Request(
        request_url,
        headers={
            "Accept-Encoding": "identity",
            "User-Agent": "cascade-pinn-locked-bundle-bootstrap/0.1",
        },
    )
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        _AllowlistedRedirectHandler(),
    )
    return opener.open(request, timeout=timeout_seconds)


def _check_deadline(deadline):
    if time.monotonic() > deadline:
        raise BundleError("bundle staging exceeded its total wall-clock deadline")


def _hash_retained_artifact(path, record, expected_nlink, expected_identity):
    if os.path.islink(path):
        raise BundleError("published artifact is a symbolic link")
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags)
    digest = hashlib.sha256()
    byte_count = 0
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise BundleError("published artifact is not a regular file")
        if before.st_nlink != expected_nlink:
            raise BundleError("published artifact link count differs")
        if expected_identity is not None and (before.st_dev, before.st_ino) != expected_identity:
            raise BundleError("published artifact identity differs from the downloaded file")
        if before.st_size != record["size_bytes"]:
            raise BundleError("published artifact size differs from the lock")
        if os.name != "nt":
            if stat.S_IMODE(before.st_mode) != 0o400:
                raise BundleError("published artifact mode is not read-only private")
            if before.st_uid != os.geteuid():
                raise BundleError("published artifact owner differs from the staging user")
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            byte_count += len(chunk)
            if byte_count > record["size_bytes"]:
                raise BundleError("published artifact exceeded its locked size")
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
        raise BundleError("published artifact changed while it was replayed")
    if byte_count != record["size_bytes"] or digest.hexdigest() != record["sha256"]:
        raise BundleError("published artifact bytes differ from the lock")
    return digest.hexdigest(), byte_count


def _download_one(output_dir, record, timeout_seconds, deadline):
    final_path = os.path.join(output_dir, record["filename"])
    partial_path = os.path.join(output_dir, ".{}.partial".format(record["filename"]))
    if os.path.lexists(final_path) or os.path.lexists(partial_path):
        raise BundleError("refusing to replace an existing artifact or partial file")

    _check_deadline(deadline)
    remaining_seconds = max(1, int(deadline - time.monotonic()))
    response = _open_https(record["url"], min(timeout_seconds, remaining_seconds))
    descriptor = None
    try:
        _validate_final_url(response.geturl())
        content_length = response.headers.get("Content-Length")
        if content_length is not None:
            try:
                parsed_length = int(content_length)
            except ValueError as exc:
                raise BundleError("artifact Content-Length is malformed") from exc
            if parsed_length != record["size_bytes"]:
                raise BundleError("artifact Content-Length differs from the lock")

        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        descriptor = os.open(partial_path, flags, 0o600)
        digest = hashlib.sha256()
        byte_count = 0
        with os.fdopen(descriptor, "wb", closefd=False) as handle:
            while True:
                _check_deadline(deadline)
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                byte_count += len(chunk)
                if byte_count > record["size_bytes"]:
                    raise BundleError("artifact exceeded its locked size")
                digest.update(chunk)
                handle.write(chunk)
            handle.flush()
            if os.name != "nt":
                os.fchmod(descriptor, 0o400)
            os.fsync(descriptor)

        if byte_count != record["size_bytes"]:
            raise BundleError("artifact byte count differs from the lock")
        observed_sha256 = digest.hexdigest()
        if observed_sha256 != record["sha256"]:
            raise BundleError("artifact SHA-256 differs from the lock")
        source_state = os.fstat(descriptor)
        if not stat.S_ISREG(source_state.st_mode) or source_state.st_nlink != 1:
            raise BundleError("downloaded partial file identity is invalid")
        if source_state.st_size != record["size_bytes"]:
            raise BundleError("downloaded partial file size differs from the lock")
        if os.name != "nt":
            if stat.S_IMODE(source_state.st_mode) != 0o400:
                raise BundleError("downloaded partial file mode differs")
            if source_state.st_uid != os.geteuid():
                raise BundleError("downloaded partial file owner differs")
        source_identity = (source_state.st_dev, source_state.st_ino)

        _check_deadline(deadline)
        if os.path.lexists(final_path):
            raise BundleError("artifact target appeared during download")
        try:
            os.link(partial_path, final_path)
        except FileExistsError as exc:
            raise BundleError("artifact target appeared during publication") from exc
        _hash_retained_artifact(final_path, record, 2, source_identity)
        if os.name == "nt":
            os.close(descriptor)
            descriptor = None
        os.unlink(partial_path)
        _fsync_directory(output_dir)
        observed_sha256, byte_count = _hash_retained_artifact(
            final_path, record, 1, source_identity
        )
    finally:
        response.close()
        if descriptor is not None:
            os.close(descriptor)
    return {
        "artifact_id": record["artifact_id"],
        "filename": record["filename"],
        "sha256": observed_sha256,
        "size_bytes": byte_count,
        "source_url_sha256": _sha256_bytes(record["url"].encode("utf-8")),
    }


def _write_exclusive(path, raw):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(raw)
            if os.name != "nt":
                os.fchmod(handle.fileno(), 0o600)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise


def _fsync_directory(path):
    if os.name == "nt":
        return
    flags = os.O_RDONLY
    if hasattr(os, "O_DIRECTORY"):
        flags |= os.O_DIRECTORY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _physical_existing_directory(path, name):
    path = os.path.abspath(path)
    if not os.path.isdir(path) or os.path.islink(path):
        raise BundleError(f"{name} must be an existing physical directory")
    if os.path.realpath(path) != path:
        raise BundleError(f"{name} traverses a symbolic-link component")
    if os.name != "nt":
        state = os.stat(path, follow_symlinks=False)
        if state.st_uid != os.geteuid():
            raise BundleError(f"{name} owner differs from the staging user")
        if stat.S_IMODE(state.st_mode) & 0o022:
            raise BundleError(f"{name} is group- or other-writable")
    return path


def _read_bounded_regular_file(path, maximum_bytes):
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    descriptor = os.open(path, flags)
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > maximum_bytes:
            raise BundleError("manifest path is not a bounded regular file")
        chunks = []
        byte_count = 0
        while True:
            chunk = os.read(descriptor, min(1024 * 1024, maximum_bytes + 1 - byte_count))
            if not chunk:
                break
            chunks.append(chunk)
            byte_count += len(chunk)
            if byte_count > maximum_bytes:
                raise BundleError("manifest byte count exceeds the fixed bound")
        raw = b"".join(chunks)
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
        raise BundleError("manifest file changed while it was read")
    return raw


def stage_bundle(
    manifest_raw,
    expected_manifest_sha256,
    output_dir,
    timeout_seconds=120,
    total_timeout_seconds=4 * 60 * 60,
):
    """Create and populate one new locked bundle directory."""

    expected_manifest_sha256 = _sha256(expected_manifest_sha256, "expected manifest hash")
    if _sha256_bytes(manifest_raw) != expected_manifest_sha256:
        raise BundleError("manifest bytes differ from the externally expected hash")
    manifest = validate_manifest(manifest_raw)
    if type(timeout_seconds) is not int or timeout_seconds < 1:
        raise BundleError("timeout must be a positive integer")
    if (
        type(total_timeout_seconds) is not int
        or total_timeout_seconds < timeout_seconds
        or total_timeout_seconds > MAX_TOTAL_TIMEOUT_SECONDS
    ):
        raise BundleError("total timeout is outside the fixed bounds")

    output_dir = os.path.abspath(output_dir)
    parent = _physical_existing_directory(os.path.dirname(output_dir), "bundle parent")
    total_artifact_bytes = sum(record["size_bytes"] for record in manifest["artifacts"])
    required_free_bytes = total_artifact_bytes + max(MIN_FREE_RESERVE_BYTES, total_artifact_bytes)
    if shutil.disk_usage(parent).free < required_free_bytes:
        raise BundleError("insufficient free space plus reserve for one bundle attempt")
    if os.path.lexists(output_dir):
        raise BundleError("bundle output directory already exists")
    os.mkdir(output_dir, 0o700)
    if os.name != "nt":
        os.chmod(output_dir, 0o700)
    if (
        os.path.islink(output_dir)
        or not os.path.isdir(output_dir)
        or os.path.realpath(output_dir) != output_dir
    ):
        raise BundleError("bundle output is not a new physical directory")
    _fsync_directory(parent)

    _write_exclusive(os.path.join(output_dir, "bundle_manifest.canonical.json"), manifest_raw)
    _fsync_directory(output_dir)
    receipts = []
    deadline = time.monotonic() + total_timeout_seconds
    for record in manifest["artifacts"]:
        receipts.append(_download_one(output_dir, record, timeout_seconds, deadline))
    expected_pre_receipt_names = {"bundle_manifest.canonical.json"}
    expected_pre_receipt_names.update(record["filename"] for record in manifest["artifacts"])
    if set(os.listdir(output_dir)) != expected_pre_receipt_names:
        raise BundleError("bundle tree changed before final receipt replay")
    replayed_receipts = []
    for record in manifest["artifacts"]:
        _check_deadline(deadline)
        observed_sha256, byte_count = _hash_retained_artifact(
            os.path.join(output_dir, record["filename"]), record, 1, None
        )
        replayed_receipts.append(
            {
                "artifact_id": record["artifact_id"],
                "filename": record["filename"],
                "sha256": observed_sha256,
                "size_bytes": byte_count,
                "source_url_sha256": _sha256_bytes(record["url"].encode("utf-8")),
            }
        )
    if set(os.listdir(output_dir)) != expected_pre_receipt_names:
        raise BundleError("bundle tree changed during final receipt replay")
    receipts = replayed_receipts
    _check_deadline(deadline)
    artifact_set_sha256 = _sha256_bytes(_canonical_json_bytes(receipts))
    receipt = {
        "artifact_set_sha256": artifact_set_sha256,
        "artifacts": receipts,
        "bundle_id": manifest["bundle_id"],
        "execution_claims": {
            "artifact_execution_performed": False,
            "artifact_unpacking_performed": False,
            "pinn_training_performed": False,
            "sumo_traffic_process_started": False,
            "traci_connection_opened": False,
        },
        "manifest_sha256": expected_manifest_sha256,
        "schema_version": RECEIPT_SCHEMA_VERSION,
    }
    receipt_raw = _canonical_json_bytes(receipt)
    _write_exclusive(os.path.join(output_dir, "bundle_receipt.canonical.json"), receipt_raw)
    _fsync_directory(output_dir)
    return receipt


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--expected-manifest-sha256", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--timeout-seconds", type=int, default=120)
    parser.add_argument("--total-timeout-seconds", type=int, default=4 * 60 * 60)
    return parser.parse_args(argv)


def main(argv=None):
    arguments = _parse_args(argv)
    try:
        manifest_raw = _read_bounded_regular_file(arguments.manifest, MAX_MANIFEST_BYTES)
        receipt = stage_bundle(
            manifest_raw,
            arguments.expected_manifest_sha256,
            arguments.output_dir,
            timeout_seconds=arguments.timeout_seconds,
            total_timeout_seconds=arguments.total_timeout_seconds,
        )
    except (BundleError, OSError, ValueError) as exc:
        print(f"locked bundle staging failed: {exc}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(_canonical_json_bytes(receipt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
