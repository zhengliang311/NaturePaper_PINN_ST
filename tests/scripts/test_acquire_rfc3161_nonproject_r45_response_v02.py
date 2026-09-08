from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import acquire_rfc3161_nonproject_r45_response_v02 as acquire

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = (
    REPOSITORY_ROOT / "scripts" / "acquire_rfc3161_nonproject_r45_response_v02.py"
).resolve()
CHALLENGE = bytes(range(32))
NONCE = bytes(range(1, 17))
RESPONSE = b"\x30\x03\x02\x01\x00"
GOOD_HEADERS = [
    ("Content-Type", "application/timestamp-reply"),
    ("Content-Length", str(len(RESPONSE))),
    ("Server", "fixture"),
]


def _fixed_random(monkeypatch: pytest.MonkeyPatch) -> None:
    values = iter((CHALLENGE, NONCE))
    monkeypatch.setattr(acquire.secrets, "token_bytes", lambda count: next(values))
    monkeypatch.setattr(acquire, "_utc_now", lambda: "2026-09-08T00:00:00.000000Z")


def _fake_transport(
    request_der: bytes,
) -> tuple[int, int, list[tuple[str, str]], bytes]:
    assert type(request_der) is bytes
    return 200, 11, list(GOOD_HEADERS), RESPONSE


def _run_success(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> tuple[Path, dict[str, object]]:
    _fixed_random(monkeypatch)
    bundle = tmp_path / "bundle"
    manifest = acquire.acquire_nonproject_r45_response(bundle, _transport=_fake_transport)
    return bundle, manifest


def _failure_manifest(bundle: Path) -> dict[str, object]:
    return json.loads((bundle / acquire.FAILURE_FILE).read_bytes())


def test_fixed_transport_surface_has_no_caller_override() -> None:
    assert acquire.ENDPOINT == "http://timestamp.globalsign.com/tsa/r45standard"
    assert acquire.HOST == "timestamp.globalsign.com"
    assert acquire.PORT == 80
    assert acquire.REQUEST_TARGET == "/tsa/r45standard"
    assert acquire.CONNECT_SOCKET_TIMEOUT_SECONDS == 10.0
    assert acquire.COOPERATIVE_DEADLINE_SECONDS == 30.0
    assert acquire.MAX_RESPONSE_BYTES == 256 * 1024
    parser_actions = acquire._parser()._actions
    option_strings = {option for action in parser_actions for option in action.option_strings}
    assert option_strings == {"-h", "--help", "--output-dir"}


def test_source_uses_direct_standard_library_http_without_ambient_transport_helpers() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert "http.client" in imported
    assert "urllib.request" not in imported
    assert "requests" not in imported
    assert "subprocess" not in imported
    assert "ProxyHandler" not in source
    assert "redirect_request" not in source


def test_request_der_matches_independent_golden_vector() -> None:
    request = acquire.build_timestamp_request_der(imprint=b"\x00" * 32, nonce=NONCE)
    assert request.hex() == (
        "30580201013031300d060960864801650304020105000420"
        + "00" * 32
        + "060b2b06010401a0320203020202100102030405060708090a0b0c0d0e0f10"
        + "0101ff"
    )
    assert len(request) == 90


def test_request_der_prepends_only_required_positive_integer_octet() -> None:
    high_nonce = b"\x80" + b"n" * 15
    request = acquire.build_timestamp_request_der(imprint=b"i" * 32, nonce=high_nonce)
    assert b"\x02\x11\x00" + high_nonce in request
    assert len(request) == 91


@pytest.mark.parametrize(
    ("imprint", "nonce"),
    [
        (bytearray(32), NONCE),
        (b"i" * 31, NONCE),
        (b"i" * 33, NONCE),
        (b"i" * 32, bytearray(NONCE)),
        (b"i" * 32, b"\x00" + b"n" * 15),
        (b"i" * 32, b"n" * 15),
    ],
)
def test_request_der_rejects_non_exact_inputs(imprint: object, nonce: object) -> None:
    with pytest.raises(acquire.AcquisitionError):
        acquire.build_timestamp_request_der(imprint=imprint, nonce=nonce)  # type: ignore[arg-type]


def test_random_nonce_retries_zero_leading_candidate(monkeypatch: pytest.MonkeyPatch) -> None:
    candidates = iter((b"\x00" + b"z" * 15, NONCE))
    monkeypatch.setattr(acquire.secrets, "token_bytes", lambda count: next(candidates))
    assert acquire._random_exact(16, nonzero_first=True) == NONCE


def test_random_nonce_fails_after_fixed_draw_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    draws = 0

    def all_zero(count: int) -> bytes:
        nonlocal draws
        draws += 1
        return b"\x00" * count

    monkeypatch.setattr(acquire.secrets, "token_bytes", all_zero)
    with pytest.raises(acquire.AcquisitionError, match="permitted nonce"):
        acquire._random_exact(16, nonzero_first=True)
    assert draws == acquire.MAX_RANDOM_DRAWS


def test_success_bundle_is_exact_and_test_callback_never_claims_network(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bundle, manifest = _run_success(monkeypatch, tmp_path)
    assert {path.name for path in bundle.iterdir()} == {
        acquire.CHALLENGE_FILE,
        acquire.PREIMAGE_FILE,
        acquire.REQUEST_FILE,
        acquire.RESPONSE_FILE,
        acquire.HEADERS_FILE,
        acquire.MANIFEST_FILE,
    }
    assert (bundle / acquire.CHALLENGE_FILE).read_bytes() == CHALLENGE
    preimage = acquire.DOMAIN_SEPARATOR + CHALLENGE
    assert (bundle / acquire.PREIMAGE_FILE).read_bytes() == preimage
    request = (bundle / acquire.REQUEST_FILE).read_bytes()
    expected_request = acquire.build_timestamp_request_der(
        imprint=hashlib.sha256(preimage).digest(),
        nonce=NONCE,
    )
    assert request == expected_request
    assert (bundle / acquire.RESPONSE_FILE).read_bytes() == RESPONSE
    assert json.loads((bundle / acquire.MANIFEST_FILE).read_bytes()) == manifest
    body = dict(manifest)
    body_digest = body.pop("acquisition_manifest_body_sha256")
    assert body_digest == hashlib.sha256(
        acquire._canonical(
            body,
            name="test manifest body",
            maximum=acquire.MAX_MANIFEST_BYTES,
        )
    ).hexdigest()
    assert manifest["scope"] == acquire.SCOPE
    assert manifest["outcome"] == "TEST_CALLBACK_RESPONSE_OBSERVED_UNVALIDATED"
    assert manifest["transport_mode"] == "TEST_CALLBACK_NON_NETWORK"
    assert manifest["test_callback_returned"] is True
    assert manifest["live_direct_transport_selected"] is False
    assert manifest["network_submission_attempt_invoked"] is False
    assert manifest["http_response_returned"] is False
    assert manifest["nonproject_transport_observed"] is False
    assert manifest["nonproject_response_observed"] is False


def test_success_manifest_retains_exact_hashes_and_only_denial_states(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bundle, manifest = _run_success(monkeypatch, tmp_path)
    for prefix, filename in (
        ("challenge", acquire.CHALLENGE_FILE),
        ("preimage", acquire.PREIMAGE_FILE),
        ("request", acquire.REQUEST_FILE),
        ("response", acquire.RESPONSE_FILE),
        ("response_headers", acquire.HEADERS_FILE),
    ):
        raw = (bundle / filename).read_bytes()
        assert manifest[f"{prefix}_sha256"] == hashlib.sha256(raw).hexdigest()
        if f"{prefix}_octets" in manifest:
            assert manifest[f"{prefix}_octets"] == len(raw)
    assert manifest["implementation_file_sha256"] == hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
    assert manifest["implementation_file_octets"] == len(SCRIPT.read_bytes())
    for field in (
        "response_structure_validated",
        "request_structure_validated",
        "cryptographic_verification_performed",
        "cms_signature_validated",
        "certificate_path_validated",
        "revocation_validated",
        "external_time_established",
        "project_artifact_eligible",
        "scientific_evidence_authorized",
        "validation_report_authorized",
        "report_issued",
        "authorization_issued",
        "research_execution_allowed",
        "production_qualified",
        "promotion_allowed",
        "publication_claim_authorized",
        "fresh_random_generation_established",
        "nonproject_origin_established",
        "filesystem_identity_proven",
        "same_privilege_process_mutation_excluded",
        "cross_machine_result_pooling_allowed",
        "local_clock_is_authoritative",
        "http_transport_is_authenticity_evidence",
        "response_bytes_are_validation_evidence",
    ):
        assert manifest[field] is False


def test_success_manifest_records_complete_fixed_request_headers(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bundle, manifest = _run_success(monkeypatch, tmp_path)
    request = (bundle / acquire.REQUEST_FILE).read_bytes()
    assert manifest["request_headers"] == [
        ["Host", acquire.HOST],
        ["Accept", "application/timestamp-reply"],
        ["Content-Type", "application/timestamp-query"],
        ["Accept-Encoding", "identity"],
        ["User-Agent", "cascade-pinn-nonproject-rfc3161-acquirer/0.2"],
        ["Content-Length", str(len(request))],
        ["Connection", "close"],
    ]
    assert manifest["maximum_submission_attempts"] == 1
    assert manifest["connect_socket_timeout_seconds"] == 10.0
    assert manifest["cooperative_deadline_seconds"] == 30.0
    assert manifest["process_wall_clock_hard_limit_enforced"] is False
    assert manifest["dns_resolution_hard_bounded"] is False
    assert manifest["address_level_connect_attempt_count_observed"] is False
    assert manifest["redirects_enabled"] is False
    assert manifest["proxies_enabled"] is False
    assert manifest["retry_count"] == 0
    assert manifest["credentials_submitted"] is False
    assert manifest["cache_reuse_allowed"] is False
    assert manifest["response_header_representation"] == (
        "HTTP_CLIENT_PARSED_FIELDS_NOT_WIRE_BYTES"
    )
    assert manifest["response_wire_header_octets_retained"] is False


def test_response_header_document_preserves_order_and_duplicates(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _fixed_random(monkeypatch)
    headers = [
        ("Content-Type", "application/timestamp-reply"),
        ("X-Fixture", "one"),
        ("X-Fixture", "two"),
    ]
    bundle = tmp_path / "headers"
    acquire.acquire_nonproject_r45_response(
        bundle,
        _transport=lambda request: (200, 10, headers, RESPONSE),
    )
    document = json.loads((bundle / acquire.HEADERS_FILE).read_bytes())
    assert document == {
        "schema_version": acquire.HEADERS_SCHEMA_VERSION,
        "representation": "HTTP_CLIENT_PARSED_FIELDS_NOT_WIRE_BYTES",
        "wire_header_octets_retained": False,
        "http_version": "HTTP/1.0",
        "http_status": 200,
        "ordered_fields": [[name, value] for name, value in headers],
    }


def test_existing_directory_is_rejected_before_random_or_transport(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "existing"
    bundle.mkdir()
    monkeypatch.setattr(
        acquire.secrets,
        "token_bytes",
        lambda count: pytest.fail("randomness must not be requested"),
    )
    with pytest.raises(acquire.AcquisitionError, match="fresh acquisition directory"):
        acquire.acquire_nonproject_r45_response(
            bundle,
            _transport=lambda request: pytest.fail("transport must not run"),
        )
    assert list(bundle.iterdir()) == []


def test_relative_output_directory_is_rejected_without_creation(tmp_path: Path) -> None:
    relative = Path("relative-acquisition-bundle")
    with pytest.raises(acquire.AcquisitionError, match="must be absolute"):
        acquire.acquire_nonproject_r45_response(relative, _transport=_fake_transport)
    assert not (tmp_path / relative).exists()


def test_exact_path_type_is_required(tmp_path: Path) -> None:
    class DerivedPath(type(Path())):  # type: ignore[misc]
        pass

    with pytest.raises(TypeError, match="exact platform"):
        acquire.acquire_nonproject_r45_response(
            DerivedPath(str(tmp_path / "derived")),
            _transport=_fake_transport,
        )


@pytest.mark.parametrize(
    "result",
    [
        None,
        (200, 11, GOOD_HEADERS),
        [200, 11, GOOD_HEADERS, RESPONSE],
        (True, 11, GOOD_HEADERS, RESPONSE),
        (200, True, GOOD_HEADERS, RESPONSE),
        (200, 12, GOOD_HEADERS, RESPONSE),
        (200, 11, tuple(GOOD_HEADERS), RESPONSE),
        (200, 11, [(1, "value")], RESPONSE),
        (200, 11, GOOD_HEADERS, bytearray(RESPONSE)),
    ],
)
def test_malformed_transport_result_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    result: object,
) -> None:
    _fixed_random(monkeypatch)
    bundle = tmp_path / f"malformed-{abs(hash(repr(result)))}"
    with pytest.raises(acquire.AcquisitionError):
        acquire.acquire_nonproject_r45_response(
            bundle,
            _transport=lambda request: result,  # type: ignore[return-value]
        )
    failure = _failure_manifest(bundle)
    assert failure["outcome"] == "NONPROJECT_ACQUISITION_FAILED_PARTIAL"
    assert failure["test_callback_returned"] is True
    assert failure["network_submission_attempt_invoked"] is False
    assert not (bundle / acquire.MANIFEST_FILE).exists()
    assert not (bundle / acquire.RESPONSE_FILE).exists()


@pytest.mark.parametrize(
    ("status", "headers", "body", "message"),
    [
        (201, GOOD_HEADERS, RESPONSE, "status"),
        (200, [("Content-Length", "5")], RESPONSE, "Content-Type"),
        (200, [("Content-Type", "application/octet-stream")], RESPONSE, "Content-Type"),
        (
            200,
            [
                ("Content-Type", "application/timestamp-reply"),
                ("Content-Type", "application/timestamp-reply"),
            ],
            RESPONSE,
            "Content-Type",
        ),
        (
            200,
            [("Content-Type", "application/timestamp-reply"), ("Content-Encoding", "gzip")],
            RESPONSE,
            "Content-Encoding",
        ),
        (
            200,
            [("Content-Type", "application/timestamp-reply"), ("Location", "/elsewhere")],
            RESPONSE,
            "Location",
        ),
        (200, [("Content-Type", "application/timestamp-reply")], b"", "empty"),
        (
            200,
            [("Content-Type", "application/timestamp-reply"), ("Content-Length", "4")],
            RESPONSE,
            "differs",
        ),
        (
            200,
            [("Content-Type", "application/timestamp-reply"), ("Content-Length", "+5")],
            RESPONSE,
            "decimal",
        ),
        (
            200,
            [
                ("Content-Type", "application/timestamp-reply"),
                ("Content-Length", "5"),
                ("Content-Length", "5"),
            ],
            RESPONSE,
            "decimal",
        ),
    ],
)
def test_response_policy_failures_are_retained_only_as_partial_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    status: int,
    headers: list[tuple[str, str]],
    body: bytes,
    message: str,
) -> None:
    _fixed_random(monkeypatch)
    bundle = tmp_path / f"failure-{message}-{status}-{len(headers)}"
    with pytest.raises(acquire.AcquisitionError, match=message):
        acquire.acquire_nonproject_r45_response(
            bundle,
            _transport=lambda request: (status, 11, headers, body),
        )
    failure = _failure_manifest(bundle)
    assert failure["test_callback_returned"] is True
    assert failure["nonproject_response_observed"] is False
    assert not (bundle / acquire.MANIFEST_FILE).exists()
    assert not (bundle / acquire.RESPONSE_FILE).exists()


def test_response_body_cap_fails_closed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _fixed_random(monkeypatch)
    body = b"x" * (acquire.MAX_RESPONSE_BYTES + 1)
    bundle = tmp_path / "oversized-body"
    with pytest.raises(acquire.AcquisitionError, match="256 KiB"):
        acquire.acquire_nonproject_r45_response(
            bundle,
            _transport=lambda request: (
                200,
                11,
                [("Content-Type", "application/timestamp-reply")],
                body,
            ),
        )
    assert not (bundle / acquire.RESPONSE_FILE).exists()


def test_exact_response_body_cap_is_accepted(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _fixed_random(monkeypatch)
    body = b"x" * acquire.MAX_RESPONSE_BYTES
    bundle = tmp_path / "exact-body-cap"
    manifest = acquire.acquire_nonproject_r45_response(
        bundle,
        _transport=lambda request: (
            200,
            11,
            [
                ("Content-Type", "application/timestamp-reply"),
                ("Content-Length", str(len(body))),
            ],
            body,
        ),
    )
    assert manifest["response_octets"] == acquire.MAX_RESPONSE_BYTES
    assert (bundle / acquire.RESPONSE_FILE).read_bytes() == body


def test_response_header_cap_fails_closed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _fixed_random(monkeypatch)
    headers = [
        ("Content-Type", "application/timestamp-reply"),
        ("X-Oversized", "x" * acquire.MAX_HEADERS_BYTES),
    ]
    bundle = tmp_path / "oversized-headers"
    with pytest.raises(acquire.AcquisitionError, match="header document"):
        acquire.acquire_nonproject_r45_response(
            bundle,
            _transport=lambda request: (200, 11, headers, RESPONSE),
        )
    assert not (bundle / acquire.HEADERS_FILE).exists()


def test_callback_exception_is_classified_without_message_disclosure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _fixed_random(monkeypatch)
    bundle = tmp_path / "callback-error"

    def broken(request: bytes) -> tuple[int, int, list[tuple[str, str]], bytes]:
        raise ValueError("secret callback detail")

    with pytest.raises(acquire.AcquisitionError, match="transport callback failed"):
        acquire.acquire_nonproject_r45_response(bundle, _transport=broken)
    failure_raw = (bundle / acquire.FAILURE_FILE).read_bytes()
    failure = json.loads(failure_raw)
    assert failure["failure_class"] == "ValueError"
    assert b"secret callback detail" not in failure_raw
    assert failure["test_callback_returned"] is False
    assert failure["network_submission_attempt_invoked"] is False
    assert failure["retained_member_inventory_complete"] is True
    retained = failure["retained_members_before_failure_manifest"]
    assert [record["name"] for record in retained] == [
        acquire.CHALLENGE_FILE,
        acquire.PREIMAGE_FILE,
        acquire.REQUEST_FILE,
    ]
    for record in retained:
        raw = (bundle / record["name"]).read_bytes()
        assert record["regular_file"] is True
        assert record["octets"] == len(raw)
        assert record["sha256"] == hashlib.sha256(raw).hexdigest()
    failure_body = dict(failure)
    failure_digest = failure_body.pop("failure_manifest_body_sha256")
    assert failure_digest == hashlib.sha256(
        acquire._canonical(
            failure_body,
            name="test failure body",
            maximum=acquire.MAX_MANIFEST_BYTES,
        )
    ).hexdigest()


def test_atomic_publish_does_not_overwrite_existing_target(tmp_path: Path) -> None:
    target = tmp_path / "member.bin"
    target.write_bytes(b"existing")
    with pytest.raises(acquire.AcquisitionError, match="cannot publish"):
        acquire._write_new(target, b"replacement")
    assert target.read_bytes() == b"existing"
    assert not (tmp_path / ".member.bin.partial").exists()


def test_atomic_publish_cleans_temporary_after_fsync_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    target = tmp_path / "member.bin"
    monkeypatch.setattr(acquire.os, "fsync", lambda descriptor: (_ for _ in ()).throw(OSError()))
    with pytest.raises(acquire.AcquisitionError, match="cannot publish"):
        acquire._write_new(target, b"value")
    assert not target.exists()
    assert not (tmp_path / ".member.bin.partial").exists()


def test_atomic_publish_cleans_temporary_after_link_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    target = tmp_path / "member.bin"
    monkeypatch.setattr(
        acquire.os,
        "link",
        lambda source, destination, **kwargs: (_ for _ in ()).throw(OSError()),
    )
    with pytest.raises(acquire.AcquisitionError, match="cannot publish"):
        acquire._write_new(target, b"value")
    assert not target.exists()
    assert not (tmp_path / ".member.bin.partial").exists()


def test_direct_http_sends_one_exact_request_and_closes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    instances: list[object] = []

    class SocketFixture:
        def __init__(self) -> None:
            self.timeouts: list[float] = []

        def settimeout(self, value: float) -> None:
            self.timeouts.append(value)

    class RawFixture:
        def __init__(self, response_socket: SocketFixture) -> None:
            self._sock = response_socket

    class FileFixture:
        def __init__(self, response_socket: SocketFixture) -> None:
            self.raw = RawFixture(response_socket)

    class ResponseFixture:
        status = 200
        version = 11

        def __init__(self, response_socket: SocketFixture) -> None:
            self.remaining = RESPONSE
            self.fp = FileFixture(response_socket)

        def getheaders(self) -> list[tuple[str, str]]:
            return list(GOOD_HEADERS)

        def read1(self, amount: int) -> bytes:
            value, self.remaining = self.remaining[:amount], self.remaining[amount:]
            return value

    class ConnectionFixture:
        def __init__(self, host: str, port: int, timeout: float) -> None:
            self.args = (host, port, timeout)
            self.sock = SocketFixture()
            self.connected = 0
            self.requests: list[tuple[object, ...]] = []
            self.headers: list[tuple[str, str]] = []
            self.body: bytes | None = None
            self.closed = 0
            instances.append(self)

        def connect(self) -> None:
            self.connected += 1

        def putrequest(self, *args: object, **kwargs: object) -> None:
            self.requests.append((*args, kwargs))

        def putheader(self, name: str, value: str) -> None:
            self.headers.append((name, value))

        def endheaders(self, body: bytes) -> None:
            self.body = body

        def getresponse(self) -> ResponseFixture:
            return ResponseFixture(self.sock)

        def close(self) -> None:
            self.closed += 1

    monkeypatch.setattr(acquire.http.client, "HTTPConnection", ConnectionFixture)
    request = b"request"
    assert acquire._direct_http(request) == (200, 11, GOOD_HEADERS, RESPONSE)
    assert len(instances) == 1
    connection = instances[0]
    assert connection.args == (  # type: ignore[attr-defined]
        acquire.HOST,
        acquire.PORT,
        acquire.CONNECT_SOCKET_TIMEOUT_SECONDS,
    )
    assert connection.connected == 1  # type: ignore[attr-defined]
    assert connection.requests == [  # type: ignore[attr-defined]
        (
            "POST",
            acquire.REQUEST_TARGET,
            {"skip_host": True, "skip_accept_encoding": True},
        )
    ]
    assert connection.headers == list(acquire._request_headers(request))  # type: ignore[attr-defined]
    assert connection.body == request  # type: ignore[attr-defined]
    assert connection.closed == 1  # type: ignore[attr-defined]
    assert len(connection.sock.timeouts) >= 4  # type: ignore[attr-defined]


def test_direct_http_closes_after_transport_error(monkeypatch: pytest.MonkeyPatch) -> None:
    closed: list[bool] = []

    class BrokenConnection:
        sock = None

        def __init__(self, host: str, port: int, timeout: float) -> None:
            pass

        def connect(self) -> None:
            raise OSError("fixture failure")

        def close(self) -> None:
            closed.append(True)

    monkeypatch.setattr(acquire.http.client, "HTTPConnection", BrokenConnection)
    with pytest.raises(acquire.AcquisitionError, match="direct HTTP transport failed"):
        acquire._direct_http(b"request")
    assert closed == [True]


def test_cli_refuses_non_isolated_runtime_before_network(tmp_path: Path) -> None:
    bundle = tmp_path / "must-not-exist"
    result = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), "--output-dir", str(bundle)],
        cwd=REPOSITORY_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2
    assert "requires python -I -S -B" in result.stderr
    assert not bundle.exists()


def test_cli_help_succeeds_under_required_runtime() -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(SCRIPT), "--help"],
        cwd=REPOSITORY_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "--output-dir" in result.stdout
    assert "--endpoint" not in result.stdout


def test_canonical_json_rejects_nonfinite_and_cap() -> None:
    with pytest.raises(acquire.AcquisitionError, match="finite"):
        acquire._canonical({"value": float("nan")}, name="fixture", maximum=100)
    with pytest.raises(acquire.AcquisitionError, match="byte cap"):
        acquire._canonical({"value": "too long"}, name="fixture", maximum=2)
