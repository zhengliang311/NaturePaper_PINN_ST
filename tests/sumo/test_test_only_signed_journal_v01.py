from __future__ import annotations

import base64
import hashlib
import json
from copy import deepcopy

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from cascade_pinn.sumo import test_only_signed_journal_v01 as module
from cascade_pinn.sumo.test_only_signed_journal_v01 import (
    assert_test_only_strict_interval_order_v01,
    build_test_only_key_registry_v01,
    build_test_only_registry_entry_v01,
    derive_test_only_ed25519_key_id_v01,
    make_test_only_unsigned_record_v01,
    sign_test_only_record_v01,
    verify_test_only_signed_journal_v01,
)

RFC8032_SEED = bytes.fromhex(
    "9d61b19deffd5a60ba844af492ec2cc4"
    "4449c5697b326919703bac031cae7f60"
)
RFC8032_PUBLIC = bytes.fromhex(
    "d75a980182b10ab7d54bfed3c964073a"
    "0ee172f3daa62325af021a68f707511a"
)
RFC8032_EMPTY_SIGNATURE = bytes.fromhex(
    "e5564300c360ac729086e2cc806e828a"
    "84877f1eb8e5d974d873e06522490155"
    "5fb8821590a33bacc61e39701cf9b46b"
    "d25bf5f0595bbe24655141438e7a100b"
)
OTHER_SEED = bytes(range(32))
DOMAIN = "TEST_ONLY/TRAFFIC_CHRONOLOGY/v0.1"
WRONG_DOMAIN = "TEST_ONLY/MACHINE_BINDING/v0.1"
PURPOSE = "TEST_ONLY_TRAFFIC_CHRONOLOGY"
OTHER_PURPOSE = "TEST_ONLY_MACHINE_BINDING"
LOWER = 1_000
UPPER = 9_000
VERIFY_TIME = 5_000

# Keep the historical spelling used throughout the negative tests without
# allowing pytest to mistake the imported exception class for a test class.
JournalError = module.TestOnlySignedJournalV01Error
TestOnlySignedJournalV01Error = JournalError
TestOnlySignedJournalV01Error.__test__ = False


def _public(seed: bytes) -> bytes:
    return Ed25519PrivateKey.from_private_bytes(seed).public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _entry(
    *,
    seed: bytes = RFC8032_SEED,
    purpose: str = PURPOSE,
    lower: int = LOWER,
    upper: int = UPPER,
    status: str = module.TEST_ONLY_KEY_STATUS_ACTIVE,
) -> dict:
    return build_test_only_registry_entry_v01(
        public_key_raw=_public(seed),
        purpose=purpose,
        not_before_unix_ns=lower,
        not_after_unix_ns=upper,
        status=status,
    )


def _registry(**entry_kwargs: object) -> bytes:
    return build_test_only_key_registry_v01(entries=[_entry(**entry_kwargs)])


def _unsigned(
    *,
    seed: bytes = RFC8032_SEED,
    purpose: str = PURPOSE,
    index: int = 0,
    previous: str | None = None,
    journal_time: int = 2_000,
    event_time: int = 1_900,
    payload: dict | None = None,
) -> dict:
    return make_test_only_unsigned_record_v01(
        event_time_unix_ns=event_time,
        issuer_key_id=derive_test_only_ed25519_key_id_v01(_public(seed)),
        issuer_purpose=purpose,
        journal_index=index,
        journal_time_unix_ns=journal_time,
        payload={"event": "道路交通网络扰动", "severity": 2} if payload is None else payload,
        previous_signed_line_sha256_or_null=previous,
    )


def _sign(
    unsigned: dict,
    *,
    seed: bytes = RFC8032_SEED,
    domain: str = DOMAIN,
) -> bytes:
    return sign_test_only_record_v01(
        unsigned_record=unsigned,
        ed25519_seed_raw=seed,
        domain=domain,
    )


def _manual_sign(unsigned: dict, *, seed: bytes = RFC8032_SEED, domain: str = DOMAIN) -> bytes:
    signature = Ed25519PrivateKey.from_private_bytes(seed).sign(
        domain.encode("utf-8") + b"\x00" + _canonical(unsigned)
    )
    signed = deepcopy(unsigned)
    signed["issuer_signature_base64"] = base64.b64encode(signature).decode("ascii")
    return _canonical(signed)


def _two_lines(
    *,
    second_index: int = 1,
    second_previous: str | None = None,
    second_journal_time: int = 3_000,
    second_event_time: int = 2_900,
) -> tuple[bytes, bytes]:
    first = _sign(_unsigned())
    previous = hashlib.sha256(first).hexdigest() if second_previous is None else second_previous
    second = _sign(
        _unsigned(
            index=second_index,
            previous=previous,
            journal_time=second_journal_time,
            event_time=second_event_time,
            payload={"event": "signal_plan_readback", "phase": 3},
        )
    )
    return first, second


def _verify(journal: bytes, *, registry: bytes | None = None, **kwargs: object):
    parameters = {
        "journal_raw": journal,
        "registry_raw": _registry() if registry is None else registry,
        "expected_domain": DOMAIN,
        "expected_purpose": PURPOSE,
        "verification_time_unix_ns": VERIFY_TIME,
    }
    parameters.update(kwargs)
    return verify_test_only_signed_journal_v01(**parameters)


def _mutate_signed_line(line: bytes, mutator) -> bytes:
    value = json.loads(line)
    mutator(value)
    return _canonical(value)


def _mutate_registry(registry_raw: bytes, mutator) -> bytes:
    value = json.loads(registry_raw)
    mutator(value)
    return _canonical(value)


def test_rfc8032_known_answer_vector_uses_cryptography_ed25519() -> None:
    signing_key = Ed25519PrivateKey.from_private_bytes(RFC8032_SEED)
    assert _public(RFC8032_SEED) == RFC8032_PUBLIC
    assert signing_key.sign(b"") == RFC8032_EMPTY_SIGNATURE
    signing_key.public_key().verify(RFC8032_EMPTY_SIGNATURE, b"")


def test_rfc8032_key_and_normative_json_line_golden_vector() -> None:
    unsigned = make_test_only_unsigned_record_v01(
        event_time_unix_ns=-(2**63),
        issuer_key_id=derive_test_only_ed25519_key_id_v01(RFC8032_PUBLIC),
        issuer_purpose=PURPOSE,
        journal_index=0,
        journal_time_unix_ns=1_001,
        payload={"kind": "golden", "max": 2**63 - 1, "min": -(2**63)},
        previous_signed_line_sha256_or_null=None,
    )
    expected_unsigned_line = (
        b'{"authorizes_production_execution":false,'
        b'"authorizes_scientific_inference":false,'
        b'"event_time_unix_ns":-9223372036854775808,'
        b'"issuer_key_id":"21fe31dfa154a261626bf854046fd2271b7bed4b6abe45aa58877ef47f9721b9",'
        b'"issuer_purpose":"TEST_ONLY_TRAFFIC_CHRONOLOGY","journal_index":0,'
        b'"journal_time_unix_ns":1001,"payload":{"kind":"golden",'
        b'"max":9223372036854775807,"min":-9223372036854775808},'
        b'"previous_signed_line_sha256_or_null":null,'
        b'"schema_version":"TEST-ONLY-SIGNED-JOURNAL-RECORD-v0.1.0",'
        b'"status":"TEST_ONLY_SIGNED_NON_AUTHORIZING"}\n'
    )
    assert _canonical(unsigned) == expected_unsigned_line
    signed = _sign(unsigned)
    assert json.loads(signed)["issuer_signature_base64"] == (
        "1Um5twD0SNghrYCYlRzgw+VN7C1dU9KpdqZ+3lvI32yus1iTzOh+"
        "XAmkl3DIIfZ+WTsBUE0cDuvW05yT/RutBQ=="
    )


def test_two_record_journal_verifies_and_results_are_permanently_non_authorizing() -> None:
    first, second = _two_lines()
    result = _verify(first + second)
    assert result.record_count == 2
    assert result.journal_raw_sha256 == hashlib.sha256(first + second).hexdigest()
    assert result.final_signed_line_sha256 == hashlib.sha256(second).hexdigest()
    assert result.authorizes_production_execution is False
    assert result.authorizes_scientific_inference is False
    assert result.supplied_prefix_chain_valid is True
    assert result.external_completeness_established is False
    assert result.absence_of_external_forks_established is False
    assert result.absence_of_hidden_prior_attempts_established is False
    assert result.status == "TEST_ONLY_SUPPLIED_PREFIX_CHAIN_VALID_NON_AUTHORIZING"
    assert json.loads(result.records[0].payload_canonical_json_line)["severity"] == 2
    assert all(record.authorizes_production_execution is False for record in result.records)
    assert all(record.authorizes_scientific_inference is False for record in result.records)


def test_signature_preimage_is_exact_domain_nul_unsigned_canonical_line() -> None:
    unsigned = _unsigned()
    signed = json.loads(_sign(unsigned))
    signature = base64.b64decode(signed.pop("issuer_signature_base64"), validate=True)
    Ed25519PrivateKey.from_private_bytes(RFC8032_SEED).public_key().verify(
        signature,
        DOMAIN.encode("utf-8") + b"\x00" + _canonical(unsigned),
    )


def test_key_id_is_sha256_of_exact_raw_public_key() -> None:
    assert derive_test_only_ed25519_key_id_v01(RFC8032_PUBLIC) == hashlib.sha256(
        RFC8032_PUBLIC
    ).hexdigest()


@pytest.mark.parametrize("length", [0, 31, 33])
def test_raw_public_key_length_is_exact(length: int) -> None:
    with pytest.raises(JournalError):
        derive_test_only_ed25519_key_id_v01(b"k" * length)


@pytest.mark.parametrize("length", [0, 31, 33])
def test_raw_private_key_length_is_exact(length: int) -> None:
    with pytest.raises(JournalError):
        _sign(_unsigned(), seed=b"k" * length)


def test_wrong_domain_is_rejected() -> None:
    with pytest.raises(TestOnlySignedJournalV01Error, match="signature verification failed"):
        _verify(_sign(_unsigned()), expected_domain=WRONG_DOMAIN)


def test_non_test_only_domain_and_domain_nul_are_rejected() -> None:
    with pytest.raises(TestOnlySignedJournalV01Error):
        _sign(_unsigned(), domain="PRODUCTION/TRAFFIC")
    with pytest.raises(TestOnlySignedJournalV01Error):
        _sign(_unsigned(), domain=DOMAIN + "\x00suffix")


@pytest.mark.parametrize(
    "domain",
    [
        "TEST_ONLY",
        "TEST_ONLY/",
        "TEST_ONLY//TRAFFIC",
        "TEST_ONLY/TRAFFIC/",
        "TEST_ONLY/TRAFFIC CHRONOLOGY",
        "TEST_ONLY/交通",
        "TEST_ONLY/" + "A" * 65,
        "TEST_ONLY/" + "/".join(["A" * 63] * 5),
    ],
)
def test_domain_requires_bounded_ascii_nonempty_segments(domain: str) -> None:
    with pytest.raises(TestOnlySignedJournalV01Error, match="bounded ASCII"):
        _sign(_unsigned(), domain=domain)


def test_wrong_key_signature_is_rejected() -> None:
    unsigned = _unsigned(seed=OTHER_SEED)
    forged = _manual_sign(unsigned, seed=RFC8032_SEED)
    with pytest.raises(TestOnlySignedJournalV01Error, match="signature verification failed"):
        _verify(forged, registry=_registry(seed=OTHER_SEED))


def test_signer_rejects_issuer_key_id_mismatch() -> None:
    with pytest.raises(TestOnlySignedJournalV01Error, match="does not match"):
        _sign(_unsigned(seed=OTHER_SEED), seed=RFC8032_SEED)


def test_record_purpose_mismatch_is_rejected() -> None:
    line = _sign(_unsigned(purpose=OTHER_PURPOSE))
    with pytest.raises(TestOnlySignedJournalV01Error, match="record purpose"):
        _verify(line, registry=_registry(purpose=OTHER_PURPOSE))


def test_registry_purpose_mismatch_is_rejected() -> None:
    with pytest.raises(TestOnlySignedJournalV01Error, match="registry purpose"):
        _verify(_sign(_unsigned()), registry=_registry(purpose=OTHER_PURPOSE))


@pytest.mark.parametrize("purpose", ["PRODUCTION", "TEST_ONLY_", "test_only_bad"])
def test_invalid_test_only_purpose_is_rejected(purpose: str) -> None:
    with pytest.raises(TestOnlySignedJournalV01Error):
        _entry(purpose=purpose)


@pytest.mark.parametrize("verification_time", [UPPER, UPPER + 1, 2**63 - 1])
def test_historical_active_key_can_be_verified_after_interval(
    verification_time: int,
) -> None:
    result = _verify(_sign(_unsigned()), verification_time_unix_ns=verification_time)
    assert result.supplied_prefix_chain_valid is True


def test_verification_time_must_not_precede_any_journal_time() -> None:
    first, second = _two_lines()
    with pytest.raises(TestOnlySignedJournalV01Error, match="at or after"):
        _verify(first + second, verification_time_unix_ns=2_999)


@pytest.mark.parametrize("journal_time", [UPPER, UPPER + 1])
def test_signing_time_outside_validity_is_rejected(journal_time: int) -> None:
    line = _sign(_unsigned(journal_time=journal_time))
    with pytest.raises(TestOnlySignedJournalV01Error, match="signing journal time"):
        _verify(line, verification_time_unix_ns=journal_time)


def test_validity_interval_is_half_open_and_includes_lower_boundary() -> None:
    line = _sign(_unsigned(journal_time=LOWER, event_time=LOWER - 1))
    result = _verify(line, verification_time_unix_ns=LOWER)
    assert result.record_count == 1


def test_revoked_key_is_rejected() -> None:
    registry = _registry(status=module.TEST_ONLY_KEY_STATUS_REVOKED)
    with pytest.raises(TestOnlySignedJournalV01Error, match="not active"):
        _verify(_sign(_unsigned()), registry=registry)


def test_nonoverlapping_key_rotation_uses_each_record_journal_time() -> None:
    first = _sign(_unsigned(journal_time=2_000), seed=RFC8032_SEED)
    second = _sign(
        _unsigned(
            seed=OTHER_SEED,
            index=1,
            previous=hashlib.sha256(first).hexdigest(),
            journal_time=3_000,
            event_time=1_800,
            payload={"event": "late_observation_after_key_rotation"},
        ),
        seed=OTHER_SEED,
    )
    entries = [
        _entry(seed=RFC8032_SEED, lower=1_000, upper=2_500),
        _entry(seed=OTHER_SEED, lower=2_501, upper=4_000),
    ]
    entries.sort(key=lambda item: item["key_id"])
    registry = build_test_only_key_registry_v01(entries=entries)
    result = _verify(
        first + second,
        registry=registry,
        verification_time_unix_ns=9_000,
    )
    assert [record.issuer_key_id for record in result.records] == [
        derive_test_only_ed25519_key_id_v01(RFC8032_PUBLIC),
        derive_test_only_ed25519_key_id_v01(_public(OTHER_SEED)),
    ]


def test_static_revocation_cannot_express_historical_effective_time() -> None:
    entries = [
        _entry(
            seed=RFC8032_SEED,
            lower=1_000,
            upper=2_500,
            status=module.TEST_ONLY_KEY_STATUS_REVOKED,
        ),
        _entry(seed=OTHER_SEED, lower=2_501, upper=4_000),
    ]
    entries.sort(key=lambda item: item["key_id"])
    registry = build_test_only_key_registry_v01(entries=entries)
    with pytest.raises(TestOnlySignedJournalV01Error, match="not active"):
        _verify(
            _sign(_unsigned(journal_time=2_000)),
            registry=registry,
            verification_time_unix_ns=9_000,
        )


def test_invalid_and_reversed_registry_validity_are_rejected() -> None:
    with pytest.raises(TestOnlySignedJournalV01Error):
        _entry(lower=UPPER, upper=LOWER)
    with pytest.raises(TestOnlySignedJournalV01Error):
        _entry(lower=LOWER, upper=LOWER)


def test_invalid_registry_status_is_rejected() -> None:
    with pytest.raises(TestOnlySignedJournalV01Error):
        _entry(status="ACTIVE")


@pytest.mark.parametrize(
    ("replacement", "match"),
    [
        ("A" * 87 + "!", "Base64"),
        (base64.b64encode(b"s" * 63).decode("ascii"), "length"),
        (base64.urlsafe_b64encode(b"\xff" * 64).decode("ascii"), "Base64"),
    ],
)
def test_signature_base64_must_be_padded_standard_and_64_bytes(
    replacement: str,
    match: str,
) -> None:
    line = _mutate_signed_line(
        _sign(_unsigned()),
        lambda record: record.__setitem__("issuer_signature_base64", replacement),
    )
    with pytest.raises(TestOnlySignedJournalV01Error, match=match):
        _verify(line)


def test_public_key_base64_and_length_are_strict() -> None:
    registry = _registry()
    bad_character = _mutate_registry(
        registry,
        lambda value: value["entries"][0].__setitem__("public_key_base64", "!" * 44),
    )
    short_key = _mutate_registry(
        registry,
        lambda value: value["entries"][0].__setitem__(
            "public_key_base64", base64.b64encode(b"k" * 31).decode("ascii")
        ),
    )
    with pytest.raises(TestOnlySignedJournalV01Error):
        _verify(_sign(_unsigned()), registry=bad_character)
    with pytest.raises(TestOnlySignedJournalV01Error):
        _verify(_sign(_unsigned()), registry=short_key)


def test_registry_key_id_must_bind_raw_public_key() -> None:
    bad = _mutate_registry(
        _registry(),
        lambda value: value["entries"][0].__setitem__("key_id", "0" * 64),
    )
    with pytest.raises(TestOnlySignedJournalV01Error, match="does not bind"):
        _verify(_sign(_unsigned()), registry=bad)


def test_payload_tamper_is_rejected() -> None:
    tampered = _mutate_signed_line(
        _sign(_unsigned()),
        lambda record: record["payload"].__setitem__("severity", 3),
    )
    with pytest.raises(TestOnlySignedJournalV01Error, match="signature verification failed"):
        _verify(tampered)


@pytest.mark.parametrize("operation", ["missing", "additional"])
def test_signed_record_exact_fields_are_enforced(operation: str) -> None:
    def mutate(record: dict) -> None:
        if operation == "missing":
            del record["status"]
        else:
            record["unexpected"] = False

    with pytest.raises(TestOnlySignedJournalV01Error, match="missing or additional"):
        _verify(_mutate_signed_line(_sign(_unsigned()), mutate))


@pytest.mark.parametrize("operation", ["missing", "additional"])
def test_registry_exact_fields_are_enforced(operation: str) -> None:
    def mutate(registry: dict) -> None:
        if operation == "missing":
            del registry["status"]
        else:
            registry["unexpected"] = False

    with pytest.raises(TestOnlySignedJournalV01Error, match="missing or additional"):
        _verify(_sign(_unsigned()), registry=_mutate_registry(_registry(), mutate))


def test_duplicate_json_key_is_rejected() -> None:
    line = _sign(_unsigned())
    duplicate = line.replace(
        b'{"authorizes_production_execution":false,',
        b'{"authorizes_production_execution":false,'
        b'"authorizes_production_execution":false,',
        1,
    )
    with pytest.raises(TestOnlySignedJournalV01Error, match="duplicate JSON key"):
        _verify(duplicate)


def test_noncanonical_field_order_and_whitespace_are_rejected() -> None:
    value = json.loads(_sign(_unsigned()))
    value = dict(reversed(list(value.items())))
    unsorted = (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    pretty = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    with pytest.raises(TestOnlySignedJournalV01Error, match="canonical"):
        _verify(unsorted)
    with pytest.raises(TestOnlySignedJournalV01Error):
        _verify(pretty)


@pytest.mark.parametrize(
    "transform",
    [
        lambda line: line[:-1],
        lambda line: line[:-1] + b"\r\n",
        lambda line: line + b"\n",
        lambda line: b"\xef\xbb\xbf" + line,
    ],
)
def test_line_framing_requires_bom_free_exact_lf(transform) -> None:
    with pytest.raises(TestOnlySignedJournalV01Error):
        _verify(transform(_sign(_unsigned())))


def test_previous_hash_covers_full_signed_line_including_lf() -> None:
    first = _sign(_unsigned())
    wrong_hash = hashlib.sha256(first[:-1]).hexdigest()
    second = _sign(_unsigned(index=1, previous=wrong_hash, journal_time=3_000, event_time=2_900))
    with pytest.raises(TestOnlySignedJournalV01Error, match="full signed-line hash"):
        _verify(first + second)


def test_gap_duplicate_and_two_branches_in_one_supplied_file_are_rejected() -> None:
    first = _sign(_unsigned())
    previous = hashlib.sha256(first).hexdigest()
    gap = _sign(_unsigned(index=2, previous=previous, journal_time=3_000, event_time=2_900))
    branch_a = _sign(
        _unsigned(
            index=1,
            previous=previous,
            journal_time=3_000,
            event_time=2_900,
            payload={"branch": "a"},
        )
    )
    branch_b = _sign(
        _unsigned(
            index=1,
            previous=previous,
            journal_time=3_001,
            event_time=2_901,
            payload={"branch": "b"},
        )
    )
    with pytest.raises(TestOnlySignedJournalV01Error, match="gapless"):
        _verify(first + gap)
    with pytest.raises(TestOnlySignedJournalV01Error, match="gapless"):
        _verify(first + first)
    with pytest.raises(TestOnlySignedJournalV01Error):
        _verify(first + branch_a + branch_b)


def test_independent_forks_each_validate_only_as_supplied_prefixes() -> None:
    first = _sign(_unsigned())
    previous = hashlib.sha256(first).hexdigest()
    branch_a = _sign(
        _unsigned(
            index=1,
            previous=previous,
            journal_time=3_000,
            event_time=2_900,
            payload={"branch": "a"},
        )
    )
    branch_b = _sign(
        _unsigned(
            index=1,
            previous=previous,
            journal_time=3_001,
            event_time=2_901,
            payload={"branch": "b"},
        )
    )
    result_a = _verify(first + branch_a)
    result_b = _verify(first + branch_b)
    assert result_a.final_signed_line_sha256 != result_b.final_signed_line_sha256
    for result in (result_a, result_b):
        assert result.supplied_prefix_chain_valid is True
        assert result.external_completeness_established is False
        assert result.absence_of_external_forks_established is False
        assert result.absence_of_hidden_prior_attempts_established is False


def test_optional_count_and_head_bind_supplied_prefix_without_external_claims() -> None:
    first, second = _two_lines()
    head = hashlib.sha256(second).hexdigest()
    result = _verify(
        first + second,
        expected_record_count=2,
        expected_final_signed_line_sha256=head,
    )
    assert result.supplied_prefix_chain_valid is True
    assert result.external_completeness_established is False
    assert result.absence_of_external_forks_established is False
    assert result.absence_of_hidden_prior_attempts_established is False
    with pytest.raises(TestOnlySignedJournalV01Error, match="expected_record_count"):
        _verify(first + second, expected_record_count=1)
    with pytest.raises(TestOnlySignedJournalV01Error, match="expected final"):
        _verify(first + second, expected_final_signed_line_sha256="0" * 64)


def test_journal_times_are_ordered_but_late_event_times_are_allowed() -> None:
    first, journal_backwards = _two_lines(second_journal_time=1_999)
    _, late_event = _two_lines(second_event_time=1_899)
    with pytest.raises(TestOnlySignedJournalV01Error, match="journal_time"):
        _verify(first + journal_backwards)
    result = _verify(first + late_event)
    assert [record.event_time_unix_ns for record in result.records] == [1_900, 1_899]


def test_event_time_must_not_exceed_its_own_journal_time() -> None:
    line = _sign(_unsigned(journal_time=2_000, event_time=2_001))
    with pytest.raises(TestOnlySignedJournalV01Error, match="must not exceed"):
        _verify(line)


def test_json_float_nan_and_out_of_int64_are_rejected() -> None:
    line = _sign(_unsigned())
    float_line = line.replace(b'"severity":2', b'"severity":2.0')
    nan_line = line.replace(b'"severity":2', b'"severity":NaN')
    huge_line = line.replace(b'"severity":2', b'"severity":9223372036854775808')
    tiny_line = line.replace(b'"severity":2', b'"severity":-9223372036854775809')
    for bad in (float_line, nan_line, huge_line, tiny_line):
        with pytest.raises(TestOnlySignedJournalV01Error):
            _verify(bad)


def test_exact_int64_boundaries_are_accepted() -> None:
    line = _sign(
        _unsigned(
            event_time=-(2**63),
            payload={"maximum": 2**63 - 1, "minimum": -(2**63)},
        )
    )
    result = _verify(line, verification_time_unix_ns=2**63 - 1)
    assert result.records[0].event_time_unix_ns == -(2**63)
    assert json.loads(result.records[0].payload_canonical_json_line) == {
        "maximum": 2**63 - 1,
        "minimum": -(2**63),
    }


@pytest.mark.parametrize("field", ["journal_index", "journal_time_unix_ns", "event_time_unix_ns"])
def test_bool_is_not_an_integer_for_record_fields(field: str) -> None:
    unsigned = _unsigned()
    unsigned[field] = True
    with pytest.raises(TestOnlySignedJournalV01Error, match="booleans"):
        _sign(unsigned)


def test_status_schema_and_authority_values_are_fixed() -> None:
    for field, replacement in (
        ("status", "PRODUCTION_READY"),
        ("schema_version", "v2"),
        ("authorizes_production_execution", True),
        ("authorizes_scientific_inference", 0),
    ):
        unsigned = _unsigned()
        unsigned[field] = replacement
        with pytest.raises(TestOnlySignedJournalV01Error):
            _sign(unsigned)


@pytest.mark.parametrize("bad_status", [None, False, 0, [], {}])
def test_non_string_statuses_uniformly_raise_module_error(bad_status: object) -> None:
    with pytest.raises(TestOnlySignedJournalV01Error, match="must be a string"):
        _entry(status=bad_status)

    unsigned = _unsigned()
    unsigned["status"] = bad_status
    with pytest.raises(TestOnlySignedJournalV01Error, match="must be a string"):
        _sign(unsigned)

    bad_registry_status = _mutate_registry(
        _registry(),
        lambda value: value.__setitem__("status", bad_status),
    )
    with pytest.raises(TestOnlySignedJournalV01Error, match="must be a string"):
        _verify(_sign(_unsigned()), registry=bad_registry_status)

    bad_entry_status = _mutate_registry(
        _registry(),
        lambda value: value["entries"][0].__setitem__("status", bad_status),
    )
    with pytest.raises(TestOnlySignedJournalV01Error, match="must be a string"):
        _verify(_sign(_unsigned()), registry=bad_entry_status)


@pytest.mark.parametrize(
    "forbidden_key",
    sorted(module._FORBIDDEN_PAYLOAD_AUTHORIZATION_KEYS),
)
def test_payload_cannot_smuggle_caller_authorization_booleans(forbidden_key: str) -> None:
    with pytest.raises(TestOnlySignedJournalV01Error, match="caller authorization"):
        _unsigned(payload={"nested": [{forbidden_key: False}]})


@pytest.mark.parametrize(
    "forbidden_key",
    [
        "authorizes_any_future_capability",
        "Authorizes_Production_Execution",
        "release_authorized",
        "release_authorised",
        "formal_admission",
        "gate_authorization",
        "production_authority",
        "scientific_inference_ready",
    ],
)
def test_payload_permission_key_patterns_are_recursively_rejected(
    forbidden_key: str,
) -> None:
    with pytest.raises(TestOnlySignedJournalV01Error, match="caller authorization"):
        _unsigned(payload={"level_1": [{"level_2": {forbidden_key: "ignored"}}]})


def test_payload_values_are_never_read_to_grant_result_authority() -> None:
    result = _verify(
        _sign(
            _unsigned(
                payload={
                    "decision_text": "PRODUCTION_AND_SCIENTIFIC_PERMISSION_GRANTED",
                    "grant": True,
                }
            )
        )
    )
    assert result.authorizes_production_execution is False
    assert result.authorizes_scientific_inference is False
    assert result.external_completeness_established is False


def test_public_api_rejects_caller_authorization_keywords() -> None:
    with pytest.raises(TypeError):
        sign_test_only_record_v01(
            unsigned_record=_unsigned(),
            ed25519_seed_raw=RFC8032_SEED,
            domain=DOMAIN,
            authorizes_production_execution=True,
        )
    first = _sign(_unsigned())
    with pytest.raises(TypeError):
        verify_test_only_signed_journal_v01(
            journal_raw=first,
            registry_raw=_registry(),
            expected_domain=DOMAIN,
            expected_purpose=PURPOSE,
            verification_time_unix_ns=VERIFY_TIME,
            authorizes_scientific_inference=True,
        )


def test_non_ascii_object_key_decomposed_unicode_and_lone_surrogate_are_rejected() -> None:
    for payload in (
        {"道路": 1},
        {"label": "e\u0301"},
        {"label": "\ud800"},
    ):
        with pytest.raises(TestOnlySignedJournalV01Error):
            _unsigned(payload=payload)


def test_depth_string_array_object_and_node_caps_are_enforced() -> None:
    deep: dict = {"leaf": 1}
    for _ in range(module.MAX_TEST_ONLY_JSON_DEPTH + 1):
        deep = {"nested": deep}
    oversized_string = "路" * (module.MAX_TEST_ONLY_STRING_UTF8_BYTES // 3 + 1)
    oversized_array = [0] * (module.MAX_TEST_ONLY_ARRAY_ITEMS + 1)
    oversized_object = {
        f"k{index}": index for index in range(module.MAX_TEST_ONLY_OBJECT_MEMBERS + 1)
    }
    excessive_nodes = [
        [0] * module.MAX_TEST_ONLY_ARRAY_ITEMS
        for _ in range(module.MAX_TEST_ONLY_JSON_NODES // module.MAX_TEST_ONLY_ARRAY_ITEMS + 1)
    ]
    for payload in (
        deep,
        {"value": oversized_string},
        {"value": oversized_array},
        oversized_object,
        {"value": excessive_nodes},
    ):
        with pytest.raises(TestOnlySignedJournalV01Error):
            _unsigned(payload=payload)


def test_total_journal_and_line_caps_are_enforced(monkeypatch: pytest.MonkeyPatch) -> None:
    line = _sign(_unsigned())
    monkeypatch.setattr(module, "MAX_TEST_ONLY_JOURNAL_BYTES", len(line) - 1)
    with pytest.raises(TestOnlySignedJournalV01Error, match="total byte limit"):
        _verify(line)
    monkeypatch.setattr(module, "MAX_TEST_ONLY_JOURNAL_BYTES", len(line) + 1)
    monkeypatch.setattr(module, "MAX_TEST_ONLY_LINE_BYTES", len(line) - 1)
    with pytest.raises(TestOnlySignedJournalV01Error, match="bounded exact bytes"):
        _verify(line)


def test_registry_entry_count_cap_empty_duplicate_and_order_are_enforced() -> None:
    with pytest.raises(TestOnlySignedJournalV01Error):
        build_test_only_key_registry_v01(entries=[])
    with pytest.raises(TestOnlySignedJournalV01Error):
        build_test_only_key_registry_v01(
            entries=[_entry()] * (module.MAX_TEST_ONLY_REGISTRY_ENTRIES + 1)
        )
    with pytest.raises(TestOnlySignedJournalV01Error, match="duplicate"):
        build_test_only_key_registry_v01(entries=[_entry(), _entry()])
    entries = [_entry(seed=RFC8032_SEED), _entry(seed=OTHER_SEED)]
    entries.sort(key=lambda item: item["key_id"], reverse=True)
    with pytest.raises(TestOnlySignedJournalV01Error, match="sorted"):
        build_test_only_key_registry_v01(entries=entries)


def test_registry_authority_fields_are_exact_false_booleans() -> None:
    for field, replacement in (
        ("authorizes_production_execution", True),
        ("authorizes_scientific_inference", 0),
    ):
        def mutate(value: dict, *, key: str = field, item: object = replacement) -> None:
            value[key] = item

        bad = _mutate_registry(_registry(), mutate)
        with pytest.raises(TestOnlySignedJournalV01Error):
            _verify(_sign(_unsigned()), registry=bad)


def test_strict_interval_helper_accepts_only_earlier_upper_less_than_later_lower() -> None:
    result = assert_test_only_strict_interval_order_v01(
        earlier_upper_unix_ns=100,
        later_lower_unix_ns=101,
    )
    assert result.strictly_precedes is True
    assert result.authorizes_production_execution is False
    assert result.authorizes_scientific_inference is False
    for earlier, later in ((100, 100), (101, 100)):
        with pytest.raises(TestOnlySignedJournalV01Error, match="earlier_upper"):
            assert_test_only_strict_interval_order_v01(
                earlier_upper_unix_ns=earlier,
                later_lower_unix_ns=later,
            )
    with pytest.raises(TestOnlySignedJournalV01Error, match="booleans"):
        assert_test_only_strict_interval_order_v01(
            earlier_upper_unix_ns=False,
            later_lower_unix_ns=101,
        )


def test_genesis_and_non_genesis_previous_hash_shape_is_enforced() -> None:
    with pytest.raises(TestOnlySignedJournalV01Error):
        _unsigned(index=0, previous="0" * 64)
    with pytest.raises(TestOnlySignedJournalV01Error):
        _unsigned(index=1, previous=None)
    with pytest.raises(TestOnlySignedJournalV01Error):
        _unsigned(index=-1, previous=None)
