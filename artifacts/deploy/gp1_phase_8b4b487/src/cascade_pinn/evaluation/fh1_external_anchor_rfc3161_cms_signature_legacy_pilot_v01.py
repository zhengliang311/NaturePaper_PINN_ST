"""Non-authorizing dual-backend CMS signature pilot for legacy F-H1 evidence.

This module deliberately does less than RFC 3161 validation. It replays the
sealed v0.1 evidence, verifies only the CMS signature layer with two fixed
backends, and records whether those backends agree. The legacy v0.1 validator
profile names a different OpenSSL operation, the portable runtime lock is on
HOLD, and the historical canary is not the response to the project request.
Consequently every artifact issued here is permanently non-authorizing.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_cms_material_v01 as _material_v01
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_evidence_v01 as _evidence_v01
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_plan_v01 as _plan_v01
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_response_v01 as _response_v01
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_runtime_identity_v01 as _runtime_v01

SCHEMA_VERSION: Final = "FH1-RFC3161-LEGACY-CMS-SIGNATURE-PILOT-v0.1"
PILOT_ID: Final = "CASCADE-PINN-FH1-RFC3161-LEGACY-CMS-SIGNATURE-PILOT-v0.1"
EXECUTION_PROFILE_ID: Final = (
    "OPENSSL-CMS-AND-CRYPTOGRAPHY-RSA-SHA384-NONAUTH-PILOT-v0.1"
)
CRYPTOGRAPHY_BACKEND_ID: Final = "CRYPTOGRAPHY-RSA-PKCS1V15-SHA384-v0.1"
OPENSSL_BACKEND_ID: Final = "OPENSSL-CMS-VERIFY-ENCAPSULATED-SIGNATURE-v0.1"

BACKEND_ACCEPTED: Final = "ACCEPTED"
BACKEND_REJECTED: Final = "REJECTED"
BACKEND_INDETERMINATE: Final = "INDETERMINATE"
BOTH_ACCEPTED_SIGNATURE_ONLY: Final = "BOTH_ACCEPTED_SIGNATURE_ONLY"
BOTH_REJECTED_SIGNATURE_ONLY: Final = "BOTH_REJECTED_SIGNATURE_ONLY"
BACKEND_DISAGREEMENT: Final = "BACKEND_DISAGREEMENT"
INDETERMINATE: Final = "INDETERMINATE"

OPENSSL_TIMEOUT_SECONDS: Final = 10.0
OPENSSL_STDOUT_CAP_BYTES: Final = 16 * 1024
OPENSSL_STDERR_CAP_BYTES: Final = 64 * 1024
_OPENSSL_REJECTION_RETURN_CODE: Final = 32
_OPENSSL_REJECTION_ERROR_CODES: Final = frozenset({"1700006D", "1700009E"})
_OPENSSL_ERROR_CODE = re.compile(rb"error:([0-9A-Fa-f]{8}):")
_PILOT_PROVENANCE = object()
_SEAL_DOMAIN = b"FH1-RFC3161-LEGACY-CMS-SIGNATURE-PILOT-v0.1\x00"

_ARGV_TEMPLATE: Final = (
    "<PINNED_OPENSSL>",
    "cms",
    "-config",
    "<PINNED_OPENSSL_CONFIG>",
    "-provider-path",
    "<PINNED_PROVIDER_DIRECTORY>",
    "-provider",
    "default",
    "-propquery",
    "provider=default",
    "-verify",
    "-binary",
    "-inform",
    "DER",
    "-in",
    "<INTERNAL_EXACT_CONTENT_INFO>",
    "-certfile",
    "<INTERNAL_EXACT_SIGNER_CERTIFICATE>",
    "-nointern",
    "-noverify",
    "-no-CAfile",
    "-no-CApath",
    "-no-CAstore",
    "-verify_retcode",
)
_ENV_TEMPLATE: Final = {
    "LANG": "C",
    "LC_ALL": "C",
    "LD_LIBRARY_PATH": "<PINNED_LIBRARY_DIRECTORY>",
    "OPENSSL_CONF": "<PINNED_OPENSSL_CONFIG>",
    "OPENSSL_MODULES": "<PINNED_PROVIDER_DIRECTORY>",
    "TZ": "UTC",
}
_FORBIDDEN_OPENSSL_FLAGS: Final = frozenset(
    {"-cades", "-content", "-no_attr_verify", "-no_content_verify", "-nosigs"}
)
_QUALIFICATION_FALSE_FIELDS: Final = frozenset(
    {
        "authorization_issued",
        "certificate_path_trust_established",
        "complete_external_anchor_validation_performed",
        "cross_machine_pooling_allowed",
        "eligible_for_external_anchor_report",
        "machine_equivalence_established",
        "plan_anchor_established",
        "production_qualified",
        "research_execution_allowed",
        "revocation_status_established",
        "temporal_validity_established",
        "v01_policy_satisfied",
        "v01_profile_conformance",
    }
)
_MANDATORY_FAILURE_CODES: Final = frozenset(
    {
        "CERTIFICATE_PATH_NOT_VALIDATED",
        "COMPLETE_VALIDATOR_SOURCE_CLOSURE_ABSENT",
        "EXTERNAL_ANCHOR_REPORT_DISABLED",
        "LEGACY_V01_PROFILE_INCOMPATIBLE",
        "OPENSSL_REJECTION_ERROR_STACK_NOT_VERSION_LOCKED",
        "PORTABLE_LOCK_ADMISSION_HOLD",
        "PORTABLE_LOCK_DRAFT",
        "POSIX_LINUX_ONLY_OPENSSL_EXECUTION",
        "PROJECT_REQUEST_RESPONSE_MATCH_NOT_ESTABLISHED",
        "REVOCATION_NOT_VALIDATED",
        "SAME_PRIVILEGE_MODIFY_RESTORE_NOT_EXCLUDED",
        "TEMPORAL_VALIDITY_NOT_VALIDATED",
        "TEMPORARY_INPUT_SAME_PRIVILEGE_TAMPER_NOT_EXCLUDED",
        "UNQUALIFIED_EXPLORATORY_PILOT",
    }
)
_MATERIAL_SOURCE_FIELDS: Final = (
    "cms_content_info_ber_octets",
    "cms_content_info_ber_sha256",
    "cms_signature_octets",
    "cms_signature_sha256",
    "cms_signed_attributes_der_for_signature_octets",
    "cms_signed_attributes_der_for_signature_sha256",
    "cms_verification_material_sha256",
    "source_timestamp_response_sha256",
    "source_validator_profile_sha256",
    "timestamp_token_signer_certificate_der_octets",
    "timestamp_token_signer_certificate_der_sha256",
    "tst_info_der_octets",
    "tst_info_der_sha256",
)
_BACKEND_BASE_FIELDS: Final = frozenset({"backend_id", "reason_code", "status"})
_CRYPTOGRAPHY_BACKEND_FIELDS: Final = _BACKEND_BASE_FIELDS | frozenset(
    {
        "hash_algorithm",
        "message_digest_binding_checked",
        "padding",
        "prehashed",
        "signed_bytes_role",
    }
)
_OPENSSL_BACKEND_FIELDS: Final = _BACKEND_BASE_FIELDS | frozenset(
    {
        "argv_template_sha256",
        "environment_template_sha256",
        "execution_error_code",
        "inherited_environment",
        "return_code",
        "shell",
        "stderr_cap_bytes",
        "stderr_error_codes",
        "stderr_octets",
        "stderr_overflow",
        "stderr_sha256",
        "stdout_cap_bytes",
        "stdout_exactly_matches_tst_info",
        "stdout_octets",
        "stdout_overflow",
        "stdout_sha256",
        "temporary_cleanup_succeeded",
        "temporary_root_policy",
        "timed_out",
        "timeout_seconds",
        "working_directory_policy",
    }
)
_SHA256_HEX = re.compile(r"[0-9a-f]{64}\Z")
_REASON_CODE = re.compile(r"[A-Z0-9_]{1,128}\Z")


class FH1ExternalAnchorRFC3161LegacyPilotV01Error(ValueError):
    """Raised before a bracketed pilot operation can safely start."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code: str, message: str) -> None:
    raise FH1ExternalAnchorRFC3161LegacyPilotV01Error(code, message)


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json_bytes(value: object) -> bytes:
    try:
        return (
            json.dumps(
                value,
                ensure_ascii=True,
                allow_nan=False,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
            + b"\n"
        )
    except (TypeError, ValueError, RecursionError) as exc:
        raise FH1ExternalAnchorRFC3161LegacyPilotV01Error(
            "PILOT_ENCODING", "pilot result is not finite canonical JSON"
        ) from exc


def _deep_freeze(value: object) -> object:
    if type(value) is dict:
        return MappingProxyType({str(key): _deep_freeze(child) for key, child in value.items()})
    if type(value) is list:
        return tuple(_deep_freeze(child) for child in value)
    return value


def _exception_code(prefix: str, exc: BaseException) -> str:
    code = getattr(exc, "code", None)
    if type(code) is str and code:
        rendered = re.sub(r"[^A-Z0-9_]+", "_", code.upper()).strip("_")
        if rendered:
            return f"{prefix}_{rendered}"[:128]
    return f"{prefix}_{type(exc).__name__.upper()}"[:128]


def _build_openssl_argv(
    *,
    executable: str,
    config: str,
    providers: str,
    token: str,
    signer: str,
) -> tuple[str, ...]:
    replacements = {
        "<INTERNAL_EXACT_CONTENT_INFO>": token,
        "<INTERNAL_EXACT_SIGNER_CERTIFICATE>": signer,
        "<PINNED_OPENSSL>": executable,
        "<PINNED_OPENSSL_CONFIG>": config,
        "<PINNED_PROVIDER_DIRECTORY>": providers,
    }
    argv = tuple(replacements.get(item, item) for item in _ARGV_TEMPLATE)
    reverse = {value: key for key, value in replacements.items()}
    if tuple(reverse.get(item, item) for item in argv) != _ARGV_TEMPLATE:
        _fail("OPENSSL_ARGV_CONTRACT", "actual argv cannot be normalized to its fixed template")
    if _FORBIDDEN_OPENSSL_FLAGS.intersection(argv):
        _fail("OPENSSL_ARGV_CONTRACT", "actual argv contains a forbidden flag")
    return argv


def _build_openssl_env(
    *,
    config: str,
    providers: str,
    library: str,
) -> Mapping[str, str]:
    replacements = {
        "<PINNED_LIBRARY_DIRECTORY>": library,
        "<PINNED_OPENSSL_CONFIG>": config,
        "<PINNED_PROVIDER_DIRECTORY>": providers,
    }
    env = {key: replacements.get(value, value) for key, value in _ENV_TEMPLATE.items()}
    reverse = {value: key for key, value in replacements.items()}
    normalized = {key: reverse.get(value, value) for key, value in env.items()}
    if normalized != _ENV_TEMPLATE:
        _fail("OPENSSL_ENV_CONTRACT", "actual environment cannot be normalized to its template")
    return MappingProxyType(env)


@dataclass(frozen=True, slots=True)
class _ProcessCapture:
    return_code: int | None
    stdout: bytes
    stderr: bytes
    timed_out: bool
    stdout_overflow: bool
    stderr_overflow: bool
    launch_error_code: str | None


def _drain_pipe(
    pipe: Any,
    cap: int,
    sink: bytearray,
    overflow: threading.Event,
) -> None:
    try:
        while True:
            chunk = pipe.read(8192)
            if not chunk:
                break
            remaining = cap + 1 - len(sink)
            if remaining > 0:
                sink.extend(chunk[:remaining])
            if len(sink) > cap or len(chunk) > remaining:
                overflow.set()
    except (OSError, ValueError):
        overflow.set()


def _kill_process_group(process: subprocess.Popen[bytes]) -> None:
    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGKILL)
        elif process.poll() is None:
            process.kill()
    except (OSError, ProcessLookupError):
        try:
            process.kill()
        except (OSError, ProcessLookupError):
            pass


def _execute_openssl(
    argv: tuple[str, ...],
    env: Mapping[str, str],
    *,
    cwd: str,
) -> _ProcessCapture:
    """Execute the fixed argv with bounded concurrent pipe drains."""

    if os.name != "posix" or not sys.platform.startswith("linux"):
        return _ProcessCapture(
            None,
            b"",
            b"",
            False,
            False,
            False,
            "OPENSSL_PLATFORM_NOT_POSIX_LINUX",
        )
    popen_kwargs: dict[str, Any] = {
        "args": argv,
        "close_fds": True,
        "cwd": cwd,
        "env": dict(env),
        "shell": False,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
    }
    popen_kwargs["start_new_session"] = True
    try:
        process = subprocess.Popen(**popen_kwargs)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return _ProcessCapture(
            None,
            b"",
            b"",
            False,
            False,
            False,
            _exception_code("OPENSSL_LAUNCH", exc),
        )

    if process.stdout is None or process.stderr is None:
        _kill_process_group(process)
        return _ProcessCapture(None, b"", b"", False, False, False, "OPENSSL_PIPE_ABSENT")

    stdout = bytearray()
    stderr = bytearray()
    stdout_overflow = threading.Event()
    stderr_overflow = threading.Event()
    readers = (
        threading.Thread(
            target=_drain_pipe,
            args=(process.stdout, OPENSSL_STDOUT_CAP_BYTES, stdout, stdout_overflow),
            daemon=True,
        ),
        threading.Thread(
            target=_drain_pipe,
            args=(process.stderr, OPENSSL_STDERR_CAP_BYTES, stderr, stderr_overflow),
            daemon=True,
        ),
    )
    for reader in readers:
        reader.start()

    deadline = time.monotonic() + OPENSSL_TIMEOUT_SECONDS
    timed_out = False
    execution_error_code: str | None = None
    while process.poll() is None:
        if stdout_overflow.is_set() or stderr_overflow.is_set():
            _kill_process_group(process)
            break
        if time.monotonic() >= deadline:
            timed_out = True
            _kill_process_group(process)
            break
        time.sleep(0.01)
    try:
        process.wait(timeout=2.0)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_process_group(process)
        try:
            process.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            execution_error_code = "OPENSSL_PROCESS_NOT_TERMINATED"
    for reader in readers:
        reader.join(timeout=2.0)
    if readers[0].is_alive():
        stdout_overflow.set()
        execution_error_code = execution_error_code or "OPENSSL_STDOUT_READER_NOT_TERMINATED"
    if readers[1].is_alive():
        stderr_overflow.set()
        execution_error_code = execution_error_code or "OPENSSL_STDERR_READER_NOT_TERMINATED"
    if any(reader.is_alive() for reader in readers):
        _kill_process_group(process)
    for pipe in (process.stdout, process.stderr):
        try:
            pipe.close()
        except OSError:
            pass
    for reader in readers:
        reader.join(timeout=0.5)
    return _ProcessCapture(
        process.returncode,
        bytes(stdout),
        bytes(stderr),
        timed_out,
        stdout_overflow.is_set(),
        stderr_overflow.is_set(),
        execution_error_code,
    )


def _backend_observation(
    *,
    backend_id: str,
    status: str,
    reason_code: str,
    extra: Mapping[str, object] | None = None,
) -> dict[str, object]:
    result: dict[str, object] = {
        "backend_id": backend_id,
        "status": status,
        "reason_code": reason_code,
    }
    if backend_id == CRYPTOGRAPHY_BACKEND_ID:
        result.update(
            {
                "padding": "PKCS1V15",
                "hash_algorithm": "SHA384",
                "prehashed": False,
                "signed_bytes_role": "CMS_SIGNED_ATTRIBUTES_DER_FOR_SIGNATURE",
                "message_digest_binding_checked": False,
            }
        )
    elif backend_id == OPENSSL_BACKEND_ID:
        result.update(
            {
                "return_code": None,
                "stdout_octets": 0,
                "stdout_sha256": _sha256(b""),
                "stderr_octets": 0,
                "stderr_sha256": _sha256(b""),
                "stderr_error_codes": [],
                "stdout_exactly_matches_tst_info": False,
                "timed_out": False,
                "stdout_overflow": False,
                "stderr_overflow": False,
                "execution_error_code": None,
                "timeout_seconds": OPENSSL_TIMEOUT_SECONDS,
                "stdout_cap_bytes": OPENSSL_STDOUT_CAP_BYTES,
                "stderr_cap_bytes": OPENSSL_STDERR_CAP_BYTES,
                "shell": False,
                "inherited_environment": False,
                "argv_template_sha256": _sha256(_canonical_json_bytes(list(_ARGV_TEMPLATE))),
                "environment_template_sha256": _sha256(_canonical_json_bytes(_ENV_TEMPLATE)),
                "working_directory_policy": "PRIVATE_VERIFIER_DIRECTORY",
                "temporary_root_policy": "FIXED_POSIX_TMP",
                "temporary_cleanup_succeeded": False,
            }
        )
    else:
        _fail("BACKEND_ID", "backend observation has an unknown identity")
    if extra is not None:
        unknown = set(extra) - (set(result) - _BACKEND_BASE_FIELDS)
        if unknown:
            _fail("BACKEND_FIELDS", "backend observation has unknown or reserved fields")
        result.update(extra)
    return result


def _cryptography_backend(
    parts: _material_v01._CMSMaterialParts,
    *,
    expected_message_digest_hex: str,
) -> dict[str, object]:
    base = {
        "padding": "PKCS1V15",
        "hash_algorithm": "SHA384",
        "prehashed": False,
        "signed_bytes_role": "CMS_SIGNED_ATTRIBUTES_DER_FOR_SIGNATURE",
        "message_digest_binding_checked": False,
    }
    try:
        observed_digest = hashlib.sha384(parts.tst_info_der).hexdigest()
        base["message_digest_binding_checked"] = True
        if observed_digest != expected_message_digest_hex:
            return _backend_observation(
                backend_id=CRYPTOGRAPHY_BACKEND_ID,
                status=BACKEND_INDETERMINATE,
                reason_code="TST_INFO_MESSAGE_DIGEST_BINDING_MISMATCH",
                extra=base,
            )
        certificate = x509.load_der_x509_certificate(
            parts.timestamp_token_signer_certificate_der
        )
        public_key = certificate.public_key()
        if not isinstance(public_key, rsa.RSAPublicKey):
            return _backend_observation(
                backend_id=CRYPTOGRAPHY_BACKEND_ID,
                status=BACKEND_INDETERMINATE,
                reason_code="SIGNER_KEY_TYPE_MISMATCH",
                extra=base,
            )
        numbers = public_key.public_numbers()
        if public_key.key_size != 3072 or numbers.e != 65537:
            return _backend_observation(
                backend_id=CRYPTOGRAPHY_BACKEND_ID,
                status=BACKEND_INDETERMINATE,
                reason_code="SIGNER_RSA_PROFILE_MISMATCH",
                extra=base,
            )
        if len(parts.cms_signature_octets) != 384:
            return _backend_observation(
                backend_id=CRYPTOGRAPHY_BACKEND_ID,
                status=BACKEND_INDETERMINATE,
                reason_code="SIGNATURE_LENGTH_MISMATCH",
                extra=base,
            )
        public_key.verify(
            parts.cms_signature_octets,
            parts.cms_signed_attributes_der_for_signature,
            padding.PKCS1v15(),
            hashes.SHA384(),
        )
    except InvalidSignature:
        return _backend_observation(
            backend_id=CRYPTOGRAPHY_BACKEND_ID,
            status=BACKEND_REJECTED,
            reason_code="INVALID_SIGNATURE",
            extra=base,
        )
    except Exception as exc:
        return _backend_observation(
            backend_id=CRYPTOGRAPHY_BACKEND_ID,
            status=BACKEND_INDETERMINATE,
            reason_code=_exception_code("CRYPTOGRAPHY", exc),
            extra=base,
        )
    return _backend_observation(
        backend_id=CRYPTOGRAPHY_BACKEND_ID,
        status=BACKEND_ACCEPTED,
        reason_code="SIGNATURE_ACCEPTED",
        extra=base,
    )


def _private_temporary_directory() -> str:
    if os.name != "posix" or not sys.platform.startswith("linux"):
        _fail("OPENSSL_PLATFORM", "legacy OpenSSL pilot execution is POSIX/Linux-only")
    path = tempfile.mkdtemp(prefix="fh1-rfc3161-cms-pilot-", dir="/tmp")
    try:
        os.chmod(path, 0o700)
        observed = os.lstat(path)
        if (
            not stat.S_ISDIR(observed.st_mode)
            or stat.S_ISLNK(observed.st_mode)
            or stat.S_IMODE(observed.st_mode) != 0o700
            or observed.st_uid != os.geteuid()
        ):
            _fail("TEMPORARY_DIRECTORY_IDENTITY", "private verifier directory is not exact")
    except BaseException as original:
        try:
            shutil.rmtree(path)
            if os.path.lexists(path):
                _fail("TEMPORARY_INITIALIZATION_CLEANUP", "failed directory still exists")
        except BaseException as cleanup:
            raise FH1ExternalAnchorRFC3161LegacyPilotV01Error(
                "TEMPORARY_INITIALIZATION_CLEANUP",
                "private verifier directory initialization and cleanup both failed",
            ) from cleanup
        raise original
    return path


def _write_private_file(directory: str, name: str, raw: bytes) -> str:
    path = os.path.join(directory, name)
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags, 0o600)
    try:
        view = memoryview(raw)
        while view:
            written = os.write(descriptor, view)
            if written <= 0:
                _fail("TEMPORARY_FILE_WRITE", "temporary verifier input write made no progress")
            view = view[written:]
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    os.chmod(path, 0o600)
    observed = os.lstat(path)
    if (
        not stat.S_ISREG(observed.st_mode)
        or stat.S_ISLNK(observed.st_mode)
        or stat.S_IMODE(observed.st_mode) != 0o600
        or (hasattr(os, "geteuid") and observed.st_uid != os.geteuid())
    ):
        _fail("TEMPORARY_FILE_IDENTITY", "private verifier input is not exact")
    return path


def _certificate_pem(certificate_der: bytes) -> bytes:
    encoded = base64.b64encode(certificate_der)
    lines = [encoded[offset : offset + 64] for offset in range(0, len(encoded), 64)]
    return b"-----BEGIN CERTIFICATE-----\n" + b"\n".join(lines) + b"\n-----END CERTIFICATE-----\n"


def _openssl_rejection_is_unambiguous(capture: _ProcessCapture) -> bool:
    if capture.return_code != _OPENSSL_REJECTION_RETURN_CODE:
        return False
    codes = set(_openssl_error_codes(capture.stderr))
    return bool(codes) and codes <= _OPENSSL_REJECTION_ERROR_CODES


def _openssl_error_codes(stderr: bytes) -> list[str]:
    return sorted(
        {match.decode("ascii").upper() for match in _OPENSSL_ERROR_CODE.findall(stderr)}
    )


def _openssl_backend(
    parts: _material_v01._CMSMaterialParts,
    *,
    runtime_locator: _runtime_v01.FH1RFC3161RuntimeLocatorV01,
) -> dict[str, object]:
    _, runtime_root = _runtime_v01._locator_parts(runtime_locator)
    executable = _runtime_v01._fixed_path(
        runtime_root,
        _runtime_v01._OPENSSL_EXECUTABLE_RELATIVE_PATH,
        label="OpenSSL executable",
    )
    config = _runtime_v01._fixed_path(
        runtime_root,
        _runtime_v01._OPENSSL_CONFIG_ENTRY_RELATIVE_PATH,
        label="OpenSSL configuration",
    )
    providers = _runtime_v01._fixed_path(
        runtime_root,
        _runtime_v01._OPENSSL_PROVIDER_TREE_RELATIVE_PATH,
        label="OpenSSL provider directory",
    )
    library = _runtime_v01._fixed_path(runtime_root, "openssl/lib", label="OpenSSL library")
    if _FORBIDDEN_OPENSSL_FLAGS.intersection(_ARGV_TEMPLATE):
        _fail("OPENSSL_ARGV_CONTRACT", "fixed argv template contains a forbidden flag")

    temporary: str | None = None
    capture: _ProcessCapture | None = None
    preparation_error_code: str | None = None
    cleanup_error_code: str | None = None
    try:
        temporary = _private_temporary_directory()
        token_path = _write_private_file(
            temporary, "timestamp-token-content-info.der", parts.cms_content_info_ber
        )
        signer_path = _write_private_file(
            temporary,
            "timestamp-token-signer.pem",
            _certificate_pem(parts.timestamp_token_signer_certificate_der),
        )
        argv = _build_openssl_argv(
            executable=executable,
            config=config,
            providers=providers,
            token=token_path,
            signer=signer_path,
        )
        env = _build_openssl_env(config=config, providers=providers, library=library)
        capture = _execute_openssl(argv, env, cwd=temporary)
    except Exception as exc:
        preparation_error_code = _exception_code("OPENSSL_PREPARATION", exc)
    finally:
        if temporary is not None:
            try:
                shutil.rmtree(temporary)
                if os.path.lexists(temporary):
                    _fail("TEMPORARY_CLEANUP", "private verifier directory still exists")
            except Exception as exc:
                cleanup_error_code = _exception_code("TEMPORARY_CLEANUP", exc)

    extra: dict[str, object] = {
        "return_code": None if capture is None else capture.return_code,
        "stdout_octets": 0 if capture is None else len(capture.stdout),
        "stdout_sha256": _sha256(b"" if capture is None else capture.stdout),
        "stderr_octets": 0 if capture is None else len(capture.stderr),
        "stderr_sha256": _sha256(b"" if capture is None else capture.stderr),
        "stderr_error_codes": [] if capture is None else _openssl_error_codes(capture.stderr),
        "stdout_exactly_matches_tst_info": (
            False if capture is None else capture.stdout == parts.tst_info_der
        ),
        "timed_out": False if capture is None else capture.timed_out,
        "stdout_overflow": False if capture is None else capture.stdout_overflow,
        "stderr_overflow": False if capture is None else capture.stderr_overflow,
        "execution_error_code": None if capture is None else capture.launch_error_code,
        "timeout_seconds": OPENSSL_TIMEOUT_SECONDS,
        "stdout_cap_bytes": OPENSSL_STDOUT_CAP_BYTES,
        "stderr_cap_bytes": OPENSSL_STDERR_CAP_BYTES,
        "shell": False,
        "inherited_environment": False,
        "argv_template_sha256": _sha256(_canonical_json_bytes(list(_ARGV_TEMPLATE))),
        "environment_template_sha256": _sha256(_canonical_json_bytes(_ENV_TEMPLATE)),
        "working_directory_policy": "PRIVATE_VERIFIER_DIRECTORY",
        "temporary_root_policy": "FIXED_POSIX_TMP",
        "temporary_cleanup_succeeded": temporary is not None and cleanup_error_code is None,
    }
    if cleanup_error_code is not None:
        return _backend_observation(
            backend_id=OPENSSL_BACKEND_ID,
            status=BACKEND_INDETERMINATE,
            reason_code=cleanup_error_code,
            extra=extra,
        )
    if preparation_error_code is not None or capture is None:
        return _backend_observation(
            backend_id=OPENSSL_BACKEND_ID,
            status=BACKEND_INDETERMINATE,
            reason_code=preparation_error_code or "OPENSSL_CAPTURE_ABSENT",
            extra=extra,
        )
    if capture.launch_error_code is not None:
        return _backend_observation(
            backend_id=OPENSSL_BACKEND_ID,
            status=BACKEND_INDETERMINATE,
            reason_code=capture.launch_error_code,
            extra=extra,
        )
    if capture.timed_out:
        status, reason = BACKEND_INDETERMINATE, "OPENSSL_TIMEOUT"
    elif capture.stdout_overflow or capture.stderr_overflow:
        status, reason = BACKEND_INDETERMINATE, "OPENSSL_OUTPUT_CAP_EXCEEDED"
    elif (
        capture.return_code == 0
        and capture.stdout == parts.tst_info_der
        and not _openssl_error_codes(capture.stderr)
    ):
        status, reason = BACKEND_ACCEPTED, "SIGNATURE_AND_CONTENT_ACCEPTED"
    elif capture.return_code == 0 and capture.stdout == parts.tst_info_der:
        status, reason = BACKEND_INDETERMINATE, "OPENSSL_SUCCESS_WITH_ERROR_STACK"
    elif capture.return_code == 0:
        status, reason = BACKEND_INDETERMINATE, "OPENSSL_SUCCESS_OUTPUT_MISMATCH"
    elif _openssl_rejection_is_unambiguous(capture):
        status, reason = BACKEND_REJECTED, "CMS_SIGNATURE_OR_CONTENT_REJECTED"
    else:
        status, reason = BACKEND_INDETERMINATE, "OPENSSL_FAILURE_NOT_UNAMBIGUOUS"
    return _backend_observation(
        backend_id=OPENSSL_BACKEND_ID,
        status=status,
        reason_code=reason,
        extra=extra,
    )


def _not_attempted(backend_id: str) -> dict[str, object]:
    return _backend_observation(
        backend_id=backend_id,
        status=BACKEND_INDETERMINATE,
        reason_code="NOT_ATTEMPTED_AFTER_MATERIAL_FAILURE",
    )


def _classify(
    cryptography_observation: Mapping[str, object],
    openssl_observation: Mapping[str, object],
) -> str:
    left = cryptography_observation.get("status")
    right = openssl_observation.get("status")
    if BACKEND_INDETERMINATE in (left, right):
        return INDETERMINATE
    if left == BACKEND_ACCEPTED and right == BACKEND_ACCEPTED:
        return BOTH_ACCEPTED_SIGNATURE_ONLY
    if left == BACKEND_REJECTED and right == BACKEND_REJECTED:
        return BOTH_REJECTED_SIGNATURE_ONLY
    if {left, right} == {BACKEND_ACCEPTED, BACKEND_REJECTED}:
        return BACKEND_DISAGREEMENT
    return INDETERMINATE


def _source_capture(
    evidence_bundle: _evidence_v01.FH1RFC3161UnvalidatedAnchorEvidenceBundleV01,
) -> tuple[object, bytes]:
    if type(evidence_bundle) is not _evidence_v01.FH1RFC3161UnvalidatedAnchorEvidenceBundleV01:
        raise TypeError(
            "evidence_bundle must have exact type FH1RFC3161UnvalidatedAnchorEvidenceBundleV01"
        )
    provenance = getattr(evidence_bundle, "_provenance", None)
    raw = getattr(evidence_bundle, "_canonical_bytes", None)
    if provenance is not _evidence_v01._BUNDLE_PROVENANCE or type(raw) is not bytes:
        _fail("EVIDENCE_PROVENANCE", "source evidence was not factory-issued")
    return provenance, bytes(raw)


def _source_unchanged(
    evidence_bundle: _evidence_v01.FH1RFC3161UnvalidatedAnchorEvidenceBundleV01,
    *,
    provenance: object,
    raw: bytes,
) -> bool:
    return (
        getattr(evidence_bundle, "_provenance", None) is provenance
        and getattr(evidence_bundle, "_canonical_bytes", None) == raw
    )


def _capture_summary(capture: Mapping[str, object]) -> dict[str, object]:
    runtime_manifest = capture["runtime_manifest"]
    runtime_components = runtime_manifest["components"]
    return {
        "capture_sha256": capture["capture_sha256"],
        "release_manifest_file_sha256": capture["release_manifest_file"]["sha256"],
        "runtime_manifest_file_sha256": capture["runtime_manifest_file"]["sha256"],
        "portable_lock_status": capture["portable_lock"]["status"],
        "portable_lock_admission": capture["portable_lock"]["admission_decision"],
        "machine_profile_sha256": runtime_components["machine_profile"]["profile_sha256"],
        "python_version": runtime_components["python"]["running_process"]["version"],
        "cryptography_version": runtime_components["cryptography"]["metadata_version"],
        "openssl_executable_sha256": runtime_components["openssl"]["executable"]["sha256"],
        "openssl_config_sha256": runtime_components["openssl"]["config_entry"]["sha256"],
    }


def _material_source(
    captured_evidence_raw: bytes,
) -> tuple[
    _material_v01._CMSMaterialParts,
    dict[str, object],
    str,
]:
    replay_bundle = _evidence_v01._issue_bundle(captured_evidence_raw)
    _, binary = _evidence_v01._validated_snapshot(captured_evidence_raw)
    response_bytes = binary[1]
    profile_raw = binary[4]
    profile = _plan_v01.load_fh1_rfc3161_validator_profile_v01(profile_raw)
    profile_bindings = dict(profile.bindings)
    if profile_bindings.get("cms_verification_backend") != "OPENSSL-TS-VERIFY":
        _fail("LEGACY_PROFILE_DRIFT", "v0.1 evidence no longer names its registered backend")
    material = _material_v01.derive_fh1_rfc3161_unvalidated_cms_verification_material_v01(
        evidence_bundle=replay_bundle
    )
    parts = _material_v01._material_parts(material)
    bindings = dict(material.bindings)
    snapshot = _response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(
        response_bytes
    )
    message_digest = snapshot.bindings.get("cms_message_digest_sha384")
    if type(message_digest) is not str or len(message_digest) != 96:
        _fail("MESSAGE_DIGEST_BINDING", "response snapshot lacks the fixed SHA-384 binding")
    return parts, bindings, message_digest


def _resign(payload: dict[str, object]) -> bytes:
    body = dict(payload)
    body.pop("body_sha256", None)
    payload = dict(body)
    payload["body_sha256"] = _sha256(_canonical_json_bytes(body))
    return _canonical_json_bytes(payload)


def _validate_reason_code(record: Mapping[str, object], *, label: str) -> str:
    reason = record.get("reason_code")
    if type(reason) is not str or _REASON_CODE.fullmatch(reason) is None:
        _fail("PILOT_RESULT_BACKENDS", f"{label} backend reason is not exact")
    return reason


def _validate_cryptography_record(record: object) -> None:
    if type(record) is not dict or set(record) != _CRYPTOGRAPHY_BACKEND_FIELDS:
        _fail("PILOT_RESULT_BACKENDS", "cryptography backend key set differs")
    if record.get("backend_id") != CRYPTOGRAPHY_BACKEND_ID:
        _fail("PILOT_RESULT_BACKENDS", "cryptography backend identity differs")
    status = record.get("status")
    if status not in {BACKEND_ACCEPTED, BACKEND_INDETERMINATE, BACKEND_REJECTED}:
        _fail("PILOT_RESULT_BACKENDS", "cryptography backend status is unknown")
    reason = _validate_reason_code(record, label="cryptography")
    if (
        record.get("padding") != "PKCS1V15"
        or record.get("hash_algorithm") != "SHA384"
        or record.get("prehashed") is not False
        or record.get("signed_bytes_role")
        != "CMS_SIGNED_ATTRIBUTES_DER_FOR_SIGNATURE"
        or type(record.get("message_digest_binding_checked")) is not bool
    ):
        _fail("PILOT_RESULT_BACKENDS", "cryptography backend profile differs")
    binding_checked = record["message_digest_binding_checked"]
    if status == BACKEND_ACCEPTED and (
        reason != "SIGNATURE_ACCEPTED" or binding_checked is not True
    ):
        _fail("PILOT_RESULT_BACKENDS", "cryptography acceptance is contradictory")
    if status == BACKEND_REJECTED and (
        reason != "INVALID_SIGNATURE" or binding_checked is not True
    ):
        _fail("PILOT_RESULT_BACKENDS", "cryptography rejection is contradictory")
    if status == BACKEND_INDETERMINATE and reason in {
        "INVALID_SIGNATURE",
        "SIGNATURE_ACCEPTED",
    }:
        _fail("PILOT_RESULT_BACKENDS", "cryptography indeterminate reason is determinate")


def _validate_openssl_record(record: object, *, source: Mapping[str, object]) -> None:
    if type(record) is not dict or set(record) != _OPENSSL_BACKEND_FIELDS:
        _fail("PILOT_RESULT_BACKENDS", "OpenSSL backend key set differs")
    if record.get("backend_id") != OPENSSL_BACKEND_ID:
        _fail("PILOT_RESULT_BACKENDS", "OpenSSL backend identity differs")
    status = record.get("status")
    if status not in {BACKEND_ACCEPTED, BACKEND_INDETERMINATE, BACKEND_REJECTED}:
        _fail("PILOT_RESULT_BACKENDS", "OpenSSL backend status is unknown")
    reason = _validate_reason_code(record, label="OpenSSL")
    fixed = {
        "argv_template_sha256": _sha256(_canonical_json_bytes(list(_ARGV_TEMPLATE))),
        "environment_template_sha256": _sha256(_canonical_json_bytes(_ENV_TEMPLATE)),
        "stderr_cap_bytes": OPENSSL_STDERR_CAP_BYTES,
        "stdout_cap_bytes": OPENSSL_STDOUT_CAP_BYTES,
        "temporary_root_policy": "FIXED_POSIX_TMP",
        "working_directory_policy": "PRIVATE_VERIFIER_DIRECTORY",
    }
    if any(record.get(field) != value for field, value in fixed.items()):
        _fail("PILOT_RESULT_BACKENDS", "OpenSSL backend execution profile differs")
    if (
        record.get("shell") is not False
        or record.get("inherited_environment") is not False
        or type(record.get("timeout_seconds")) is not float
        or record.get("timeout_seconds") != OPENSSL_TIMEOUT_SECONDS
    ):
        _fail("PILOT_RESULT_BACKENDS", "OpenSSL backend execution types differ")
    for field in (
        "stdout_exactly_matches_tst_info",
        "timed_out",
        "stdout_overflow",
        "stderr_overflow",
        "temporary_cleanup_succeeded",
    ):
        if type(record.get(field)) is not bool:
            _fail("PILOT_RESULT_BACKENDS", f"OpenSSL field {field} is not exact boolean")
    return_code = record.get("return_code")
    if return_code is not None and type(return_code) is not int:
        _fail("PILOT_RESULT_BACKENDS", "OpenSSL return code is malformed")
    for field, cap in (
        ("stdout_octets", OPENSSL_STDOUT_CAP_BYTES),
        ("stderr_octets", OPENSSL_STDERR_CAP_BYTES),
    ):
        value = record.get(field)
        if type(value) is not int or not 0 <= value <= cap + 1:
            _fail("PILOT_RESULT_BACKENDS", f"OpenSSL field {field} exceeds its cap")
    for field in ("stdout_sha256", "stderr_sha256"):
        value = record.get(field)
        if type(value) is not str or _SHA256_HEX.fullmatch(value) is None:
            _fail("PILOT_RESULT_BACKENDS", f"OpenSSL field {field} is not SHA-256")
    for stream in ("stdout", "stderr"):
        octets = record[f"{stream}_octets"]
        identity_is_empty = record[f"{stream}_sha256"] == _sha256(b"")
        if (octets == 0) is not identity_is_empty:
            _fail("PILOT_RESULT_BACKENDS", f"OpenSSL {stream} length and identity differ")
        if octets == record[f"{stream}_cap_bytes"] + 1 and record[
            f"{stream}_overflow"
        ] is not True:
            _fail("PILOT_RESULT_BACKENDS", f"OpenSSL {stream} cap state differs")
    error_codes = record.get("stderr_error_codes")
    if (
        type(error_codes) is not list
        or any(
            type(code) is not str or re.fullmatch(r"[0-9A-F]{8}", code) is None
            for code in error_codes
        )
        or error_codes != sorted(set(error_codes))
        or (record["stderr_octets"] == 0 and error_codes)
    ):
        _fail("PILOT_RESULT_BACKENDS", "OpenSSL stderr error-code set is malformed")
    execution_error = record.get("execution_error_code")
    if execution_error is not None and (
        type(execution_error) is not str or _REASON_CODE.fullmatch(execution_error) is None
    ):
        _fail("PILOT_RESULT_BACKENDS", "OpenSSL execution error is malformed")
    if record["stdout_exactly_matches_tst_info"] is True:
        if source.get("material_replayed") is not True or (
            record["stdout_octets"] != source.get("tst_info_der_octets")
            or record["stdout_sha256"] != source.get("tst_info_der_sha256")
        ):
            _fail("PILOT_RESULT_BACKENDS", "OpenSSL stdout equality binding differs")
    no_execution_failure = (
        record["timed_out"] is False
        and record["stdout_overflow"] is False
        and record["stderr_overflow"] is False
        and execution_error is None
        and record["temporary_cleanup_succeeded"] is True
    )
    if status == BACKEND_ACCEPTED and not (
        reason == "SIGNATURE_AND_CONTENT_ACCEPTED"
        and return_code == 0
        and record["stdout_exactly_matches_tst_info"] is True
        and not error_codes
        and no_execution_failure
    ):
        _fail("PILOT_RESULT_BACKENDS", "OpenSSL acceptance is contradictory")
    if status == BACKEND_REJECTED and not (
        reason == "CMS_SIGNATURE_OR_CONTENT_REJECTED"
        and return_code == _OPENSSL_REJECTION_RETURN_CODE
        and bool(error_codes)
        and set(error_codes) <= _OPENSSL_REJECTION_ERROR_CODES
        and no_execution_failure
    ):
        _fail("PILOT_RESULT_BACKENDS", "OpenSSL rejection is contradictory")
    if status == BACKEND_INDETERMINATE and reason in {
        "CMS_SIGNATURE_OR_CONTENT_REJECTED",
        "SIGNATURE_AND_CONTENT_ACCEPTED",
    }:
        _fail("PILOT_RESULT_BACKENDS", "OpenSSL indeterminate reason is determinate")


def _validate_result_bytes(raw: object) -> dict[str, Any]:
    if type(raw) is not bytes or len(raw) > 256 * 1024:
        _fail("PILOT_RESULT_SIZE", "pilot result bytes are absent or exceed their cap")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH1ExternalAnchorRFC3161LegacyPilotV01Error(
            "PILOT_RESULT_ENCODING", "pilot result is not UTF-8 JSON"
        ) from exc
    if type(payload) is not dict or _canonical_json_bytes(payload) != raw:
        _fail("PILOT_RESULT_ENCODING", "pilot result is not exact canonical JSON")
    if set(payload) != {
        "backends",
        "body_sha256",
        "execution_profile_id",
        "overall_status",
        "pilot_id",
        "qualification",
        "runtime",
        "schema_version",
        "source",
    }:
        _fail("PILOT_RESULT_KEYS", "pilot result has an unexpected top-level key set")
    if payload.get("schema_version") != SCHEMA_VERSION:
        _fail("PILOT_RESULT_SCHEMA", "pilot result schema differs")
    if payload.get("pilot_id") != PILOT_ID or payload.get("execution_profile_id") != (
        EXECUTION_PROFILE_ID
    ):
        _fail("PILOT_RESULT_IDENTITY", "pilot or execution-profile identity differs")
    body_hash = payload.get("body_sha256")
    if type(body_hash) is not str:
        _fail("PILOT_RESULT_BODY_HASH", "pilot body digest is absent")
    body = dict(payload)
    del body["body_sha256"]
    if body_hash != _sha256(_canonical_json_bytes(body)):
        _fail("PILOT_RESULT_BODY_HASH", "pilot body digest differs")
    qualification = payload.get("qualification")
    if type(qualification) is not dict or set(qualification) != (
        _QUALIFICATION_FALSE_FIELDS | {"failure_codes"}
    ):
        _fail("PILOT_RESULT_QUALIFICATION", "pilot qualification key set differs")
    if any(qualification.get(field) is not False for field in _QUALIFICATION_FALSE_FIELDS):
        _fail("PILOT_RESULT_QUALIFICATION", "pilot result acquired forbidden authority")
    failure_codes = qualification.get("failure_codes")
    if (
        type(failure_codes) is not list
        or any(type(code) is not str or not code for code in failure_codes)
        or len(set(failure_codes)) != len(failure_codes)
        or failure_codes != sorted(failure_codes)
        or not _MANDATORY_FAILURE_CODES <= set(failure_codes)
    ):
        _fail("PILOT_RESULT_QUALIFICATION", "pilot failure-code set is not exact")
    if payload.get("overall_status") not in {
        BACKEND_DISAGREEMENT,
        BOTH_ACCEPTED_SIGNATURE_ONLY,
        BOTH_REJECTED_SIGNATURE_ONLY,
        INDETERMINATE,
    }:
        _fail("PILOT_RESULT_STATUS", "pilot result has an unknown status")
    source = payload.get("source")
    if type(source) is not dict or type(source.get("material_replayed")) is not bool:
        _fail("PILOT_RESULT_SOURCE", "pilot source record is malformed")
    expected_source_keys = {"evidence_bundle_sha256", "material_replayed"}
    if source["material_replayed"] is True:
        expected_source_keys.update(_MATERIAL_SOURCE_FIELDS)
    if set(source) != expected_source_keys:
        _fail("PILOT_RESULT_SOURCE", "pilot source key set differs")
    if (
        type(source.get("evidence_bundle_sha256")) is not str
        or _SHA256_HEX.fullmatch(source["evidence_bundle_sha256"]) is None
    ):
        _fail("PILOT_RESULT_SOURCE", "pilot evidence identity is absent")
    if source["material_replayed"] is True:
        for field in _MATERIAL_SOURCE_FIELDS:
            value = source[field]
            if field.endswith("_octets"):
                if type(value) is not int or value <= 0:
                    _fail("PILOT_RESULT_SOURCE", f"source field {field} is not positive")
            elif type(value) is not str or _SHA256_HEX.fullmatch(value) is None:
                _fail("PILOT_RESULT_SOURCE", f"source field {field} is not SHA-256")
    runtime = payload.get("runtime")
    if type(runtime) is not dict or set(runtime) != {
        "evidence_unchanged",
        "layout_id",
        "locator_unchanged",
        "post_capture",
        "post_capture_attempted",
        "post_capture_succeeded",
        "pre_capture",
        "pre_post_identity_equal",
    }:
        _fail("PILOT_RESULT_RUNTIME", "pilot runtime record is malformed")
    if runtime.get("layout_id") != _runtime_v01.LAYOUT_ID:
        _fail("PILOT_RESULT_RUNTIME", "pilot runtime layout identity differs")
    if runtime.get("post_capture_attempted") is not True:
        _fail("PILOT_RESULT_RUNTIME", "post-operation capture was not attempted")
    for field in (
        "evidence_unchanged",
        "locator_unchanged",
        "post_capture_succeeded",
        "pre_post_identity_equal",
    ):
        if type(runtime.get(field)) is not bool:
            _fail("PILOT_RESULT_RUNTIME", f"runtime field {field} is not exact boolean")
    capture_keys = {
        "capture_sha256",
        "cryptography_version",
        "machine_profile_sha256",
        "openssl_config_sha256",
        "openssl_executable_sha256",
        "portable_lock_admission",
        "portable_lock_status",
        "python_version",
        "release_manifest_file_sha256",
        "runtime_manifest_file_sha256",
    }
    for label, capture in (
        ("pre_capture", runtime["pre_capture"]),
        ("post_capture", runtime["post_capture"]),
    ):
        if capture is None:
            if label == "pre_capture" or runtime["post_capture_succeeded"] is True:
                _fail("PILOT_RESULT_RUNTIME", f"{label} is unexpectedly absent")
            continue
        if type(capture) is not dict or set(capture) != capture_keys:
            _fail("PILOT_RESULT_RUNTIME", f"{label} key set differs")
        for field in (
            "capture_sha256",
            "machine_profile_sha256",
            "openssl_config_sha256",
            "openssl_executable_sha256",
            "release_manifest_file_sha256",
            "runtime_manifest_file_sha256",
        ):
            value = capture[field]
            if type(value) is not str or _SHA256_HEX.fullmatch(value) is None:
                _fail("PILOT_RESULT_RUNTIME", f"{label} field {field} is not SHA-256")
    if (runtime["post_capture"] is not None) is not runtime["post_capture_succeeded"]:
        _fail("PILOT_RESULT_RUNTIME", "post-capture presence and status differ")
    if runtime["pre_post_identity_equal"] is True and (
        runtime["pre_capture"] != runtime["post_capture"]
    ):
        _fail("PILOT_RESULT_RUNTIME", "equal capture claim has different summaries")
    backends = payload.get("backends")
    if type(backends) is not dict or set(backends) != {"cryptography", "openssl"}:
        _fail("PILOT_RESULT_BACKENDS", "pilot backend record is malformed")
    _validate_cryptography_record(backends["cryptography"])
    _validate_openssl_record(backends["openssl"], source=source)
    if source["material_replayed"] is False:
        if backends["cryptography"] != _not_attempted(CRYPTOGRAPHY_BACKEND_ID) or backends[
            "openssl"
        ] != _not_attempted(OPENSSL_BACKEND_ID):
            _fail("PILOT_RESULT_BACKENDS", "unreplayed material has attempted backends")
    elif any(
        record["reason_code"] == "NOT_ATTEMPTED_AFTER_MATERIAL_FAILURE"
        for record in backends.values()
    ):
        _fail("PILOT_RESULT_BACKENDS", "replayed material has a not-attempted backend")
    derived = _classify(backends["cryptography"], backends["openssl"])
    identity_closed = (
        source["material_replayed"] is True
        and runtime["evidence_unchanged"] is True
        and runtime["locator_unchanged"] is True
        and runtime["post_capture_succeeded"] is True
        and runtime["pre_post_identity_equal"] is True
    )
    expected_overall = derived if identity_closed else INDETERMINATE
    if payload["overall_status"] != expected_overall:
        _fail("PILOT_RESULT_STATUS", "overall status differs from backend/runtime records")
    return payload


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class FH1RFC3161NonAuthorizingLegacyCMSSignaturePilotV01(_FactoryArtifact):
    """Sealed dual-backend observation with no external-anchor validity meaning."""

    __slots__ = (
        "_canonical_bytes",
        "_evidence_raw",
        "_locator_parts",
        "_locator_seal",
        "_provenance",
        "_seal",
    )

    def canonical_json_bytes(self) -> bytes:
        raw, _ = _pilot_parts(self)
        return bytes(raw)

    @property
    def sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def bindings(self) -> Mapping[str, object]:
        _, payload = _pilot_parts(self)
        return _deep_freeze(payload)  # type: ignore[return-value]

    @property
    def overall_status(self) -> str:
        _, payload = _pilot_parts(self)
        return str(payload["overall_status"])


def _artifact_seal(
    raw: bytes,
    evidence_raw: bytes,
    locator_parts: tuple[str, str],
    locator_seal: str,
) -> bytes:
    digest = hashlib.sha256()
    digest.update(_SEAL_DOMAIN)
    for part in (
        raw,
        evidence_raw,
        locator_parts[0].encode("utf-8", errors="strict"),
        locator_parts[1].encode("utf-8", errors="strict"),
        locator_seal.encode("ascii", errors="strict"),
    ):
        digest.update(len(part).to_bytes(8, "big"))
        digest.update(part)
    return digest.digest()


def _pilot_parts(
    pilot: object,
) -> tuple[bytes, dict[str, Any]]:
    if type(pilot) is not FH1RFC3161NonAuthorizingLegacyCMSSignaturePilotV01:
        raise TypeError(
            "pilot must have exact type FH1RFC3161NonAuthorizingLegacyCMSSignaturePilotV01"
        )
    if getattr(pilot, "_provenance", None) is not _PILOT_PROVENANCE:
        _fail("PILOT_PROVENANCE", "pilot result was not factory-issued")
    raw = getattr(pilot, "_canonical_bytes", None)
    evidence_raw = getattr(pilot, "_evidence_raw", None)
    locator_parts = getattr(pilot, "_locator_parts", None)
    locator_seal = getattr(pilot, "_locator_seal", None)
    seal = getattr(pilot, "_seal", None)
    if (
        type(raw) is not bytes
        or type(evidence_raw) is not bytes
        or type(locator_parts) is not tuple
        or len(locator_parts) != 2
        or not all(type(item) is str for item in locator_parts)
        or type(locator_seal) is not str
        or type(seal) is not bytes
    ):
        _fail("PILOT_SEAL", "pilot result seal is incomplete")
    if locator_seal != _runtime_v01._locator_seal(locator_parts[0], locator_parts[1]):
        _fail("LOCATOR_SNAPSHOT", "captured runtime locator seal differs")
    if seal != _artifact_seal(raw, evidence_raw, locator_parts, locator_seal):
        _fail("PILOT_SEAL", "pilot result seal differs")
    payload = _validate_result_bytes(raw)
    if payload["source"]["evidence_bundle_sha256"] != _sha256(evidence_raw):
        _fail("EVIDENCE_SNAPSHOT", "captured evidence digest differs from the result")
    return bytes(raw), payload


def _issue_pilot(
    *,
    payload: dict[str, object],
    evidence_raw: bytes,
    locator_parts: tuple[str, str],
    locator_seal: str,
) -> FH1RFC3161NonAuthorizingLegacyCMSSignaturePilotV01:
    raw = _resign(payload)
    _validate_result_bytes(raw)
    seal = _artifact_seal(raw, evidence_raw, locator_parts, locator_seal)
    pilot = object.__new__(FH1RFC3161NonAuthorizingLegacyCMSSignaturePilotV01)
    object.__setattr__(pilot, "_canonical_bytes", raw)
    object.__setattr__(pilot, "_evidence_raw", evidence_raw)
    object.__setattr__(pilot, "_locator_parts", locator_parts)
    object.__setattr__(pilot, "_locator_seal", locator_seal)
    object.__setattr__(pilot, "_seal", seal)
    object.__setattr__(pilot, "_provenance", _PILOT_PROVENANCE)
    _pilot_parts(pilot)
    return pilot


def diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
    *,
    evidence_bundle: _evidence_v01.FH1RFC3161UnvalidatedAnchorEvidenceBundleV01,
    runtime_locator: _runtime_v01.FH1RFC3161RuntimeLocatorV01,
) -> FH1RFC3161NonAuthorizingLegacyCMSSignaturePilotV01:
    """Run one bracketed, permanently non-authorizing signature diagnostic."""

    if type(evidence_bundle) is not _evidence_v01.FH1RFC3161UnvalidatedAnchorEvidenceBundleV01:
        raise TypeError(
            "evidence_bundle must have exact type FH1RFC3161UnvalidatedAnchorEvidenceBundleV01"
        )
    if type(runtime_locator) is not _runtime_v01.FH1RFC3161RuntimeLocatorV01:
        raise TypeError("runtime_locator must have exact type FH1RFC3161RuntimeLocatorV01")
    evidence_provenance, evidence_raw = _source_capture(evidence_bundle)
    locator_parts = _runtime_v01._locator_parts(runtime_locator)
    locator_seal = getattr(runtime_locator, "_seal", None)
    if type(locator_seal) is not str:
        _fail("LOCATOR_SEAL", "runtime locator seal is absent")

    try:
        pre_capture = _runtime_v01._capture(runtime_locator)
        pre_capture_summary = _capture_summary(pre_capture)
        pre_capture_bytes = _canonical_json_bytes(pre_capture)
    except Exception as exc:
        raise FH1ExternalAnchorRFC3161LegacyPilotV01Error(
            _exception_code("PRE_CAPTURE", exc),
            "runtime identity could not be captured before the operation",
        ) from exc

    material_bindings: dict[str, object] | None = None
    cryptography_observation = _not_attempted(CRYPTOGRAPHY_BACKEND_ID)
    openssl_observation = _not_attempted(OPENSSL_BACKEND_ID)
    operation_error_code: str | None = None
    post_capture: dict[str, object] | None = None
    post_capture_summary: dict[str, object] | None = None
    post_capture_bytes: bytes | None = None
    post_capture_error_code: str | None = None
    try:
        try:
            parts, material_bindings, expected_message_digest = _material_source(evidence_raw)
        except Exception as exc:
            operation_error_code = _exception_code("MATERIAL_REPLAY", exc)
        else:
            try:
                cryptography_observation = _cryptography_backend(
                    parts,
                    expected_message_digest_hex=expected_message_digest,
                )
            except Exception as exc:
                cryptography_observation = _backend_observation(
                    backend_id=CRYPTOGRAPHY_BACKEND_ID,
                    status=BACKEND_INDETERMINATE,
                    reason_code=_exception_code("CRYPTOGRAPHY", exc),
                )
            try:
                openssl_observation = _openssl_backend(parts, runtime_locator=runtime_locator)
            except Exception as exc:
                openssl_observation = _backend_observation(
                    backend_id=OPENSSL_BACKEND_ID,
                    status=BACKEND_INDETERMINATE,
                    reason_code=_exception_code("OPENSSL", exc),
                )
    finally:
        try:
            post_capture = _runtime_v01._capture(runtime_locator)
            post_capture_summary = _capture_summary(post_capture)
            post_capture_bytes = _canonical_json_bytes(post_capture)
        except Exception as exc:
            post_capture = None
            post_capture_summary = None
            post_capture_bytes = None
            post_capture_error_code = _exception_code("POST_CAPTURE", exc)

    evidence_unchanged = _source_unchanged(
        evidence_bundle,
        provenance=evidence_provenance,
        raw=evidence_raw,
    )
    try:
        locator_unchanged = (
            getattr(runtime_locator, "_seal", None) == locator_seal
            and _runtime_v01._locator_parts(runtime_locator) == locator_parts
        )
    except Exception:
        locator_unchanged = False
    pre_post_equal = post_capture_bytes is not None and pre_capture_bytes == post_capture_bytes
    overall = _classify(cryptography_observation, openssl_observation)
    if (
        operation_error_code is not None
        or post_capture_error_code is not None
        or not pre_post_equal
        or not evidence_unchanged
        or not locator_unchanged
    ):
        overall = INDETERMINATE

    failure_codes = [
        "UNQUALIFIED_EXPLORATORY_PILOT",
        "LEGACY_V01_PROFILE_INCOMPATIBLE",
        "PORTABLE_LOCK_DRAFT",
        "PORTABLE_LOCK_ADMISSION_HOLD",
        "COMPLETE_VALIDATOR_SOURCE_CLOSURE_ABSENT",
        "POSIX_LINUX_ONLY_OPENSSL_EXECUTION",
        "SAME_PRIVILEGE_MODIFY_RESTORE_NOT_EXCLUDED",
        "TEMPORARY_INPUT_SAME_PRIVILEGE_TAMPER_NOT_EXCLUDED",
        "OPENSSL_REJECTION_ERROR_STACK_NOT_VERSION_LOCKED",
        "PROJECT_REQUEST_RESPONSE_MATCH_NOT_ESTABLISHED",
        "CERTIFICATE_PATH_NOT_VALIDATED",
        "REVOCATION_NOT_VALIDATED",
        "TEMPORAL_VALIDITY_NOT_VALIDATED",
        "EXTERNAL_ANCHOR_REPORT_DISABLED",
    ]
    for optional in (
        operation_error_code,
        post_capture_error_code,
        None if pre_post_equal else "PRE_POST_RUNTIME_IDENTITY_DRIFT",
        None if evidence_unchanged else "EVIDENCE_DRIFT",
        None if locator_unchanged else "LOCATOR_DRIFT",
    ):
        if optional is not None:
            failure_codes.append(optional)
    failure_codes = sorted(set(failure_codes))

    source: dict[str, object] = {
        "evidence_bundle_sha256": _sha256(evidence_raw),
        "material_replayed": material_bindings is not None,
    }
    if material_bindings is not None:
        for field in _MATERIAL_SOURCE_FIELDS:
            source[field] = material_bindings[field]

    payload: dict[str, object] = {
        "schema_version": SCHEMA_VERSION,
        "pilot_id": PILOT_ID,
        "execution_profile_id": EXECUTION_PROFILE_ID,
        "source": source,
        "runtime": {
            "layout_id": _runtime_v01.LAYOUT_ID,
            "pre_capture": pre_capture_summary,
            "post_capture": post_capture_summary,
            "post_capture_attempted": True,
            "post_capture_succeeded": post_capture is not None,
            "pre_post_identity_equal": pre_post_equal,
            "evidence_unchanged": evidence_unchanged,
            "locator_unchanged": locator_unchanged,
        },
        "backends": {
            "cryptography": cryptography_observation,
            "openssl": openssl_observation,
        },
        "overall_status": overall,
        "qualification": {
            "complete_external_anchor_validation_performed": False,
            "certificate_path_trust_established": False,
            "revocation_status_established": False,
            "temporal_validity_established": False,
            "plan_anchor_established": False,
            "eligible_for_external_anchor_report": False,
            "production_qualified": False,
            "authorization_issued": False,
            "research_execution_allowed": False,
            "machine_equivalence_established": False,
            "cross_machine_pooling_allowed": False,
            "v01_profile_conformance": False,
            "v01_policy_satisfied": False,
            "failure_codes": failure_codes,
        },
    }
    return _issue_pilot(
        payload=payload,
        evidence_raw=evidence_raw,
        locator_parts=locator_parts,
        locator_seal=locator_seal,
    )


__all__ = [
    "BACKEND_ACCEPTED",
    "BACKEND_DISAGREEMENT",
    "BACKEND_INDETERMINATE",
    "BACKEND_REJECTED",
    "BOTH_ACCEPTED_SIGNATURE_ONLY",
    "BOTH_REJECTED_SIGNATURE_ONLY",
    "CRYPTOGRAPHY_BACKEND_ID",
    "EXECUTION_PROFILE_ID",
    "FH1ExternalAnchorRFC3161LegacyPilotV01Error",
    "FH1RFC3161NonAuthorizingLegacyCMSSignaturePilotV01",
    "INDETERMINATE",
    "OPENSSL_BACKEND_ID",
    "OPENSSL_STDERR_CAP_BYTES",
    "OPENSSL_STDOUT_CAP_BYTES",
    "OPENSSL_TIMEOUT_SECONDS",
    "PILOT_ID",
    "SCHEMA_VERSION",
    "diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01",
]
