from __future__ import annotations

import hashlib

import pytest

from cascade_pinn.sumo.statistic_safety import (
    DurableArtifactReceipt,
    StatisticSafetyError,
    StatisticSafetyObservation,
    parse_final_statistic_safety,
)


def _xml(
    *,
    collisions: str = "0",
    emergency_stops: str = "0",
    emergency_braking: str = "0",
    newline: bytes = b"\n",
) -> bytes:
    text = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        + newline
        + b"<statistics>"
        + newline
        + b'  <safety collisions="'
        + collisions.encode("ascii")
        + b'" emergencyStops="'
        + emergency_stops.encode("ascii")
        + b'" emergencyBraking="'
        + emergency_braking.encode("ascii")
        + b'"/>'
        + newline
        + b"</statistics>"
        + newline
    )
    return text


def _receipt(raw: bytes, **overrides: object) -> DurableArtifactReceipt:
    values = {
        "artifact_name": "statistic-output.xml",
        "byte_count": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "flush_sequence": 7,
        "acknowledged": True,
        "closed": True,
    }
    values.update(overrides)
    return DurableArtifactReceipt(**values)


def test_zero_final_native_safety_counters_pass_after_exact_receipt() -> None:
    raw = _xml()
    observation = parse_final_statistic_safety(
        raw,
        durable_receipt=_receipt(raw),
    )

    assert observation == StatisticSafetyObservation(
        raw_xml_sha256=hashlib.sha256(raw).hexdigest(),
        raw_xml_byte_count=len(raw),
        collisions=0,
        emergency_stops=0,
        emergency_braking=0,
    )
    assert len(observation.observation_sha256) == 64
    observation.assert_zero_hard_gates()


@pytest.mark.parametrize(
    ("field", "kwargs", "expected"),
    [
        ("collisions", {"collisions": "1"}, 1),
        ("emergency_stops", {"emergency_stops": "2"}, 2),
        ("emergency_braking", {"emergency_braking": "3"}, 3),
    ],
)
def test_each_final_native_counter_is_an_independent_hard_gate(
    field: str,
    kwargs: dict[str, str],
    expected: int,
) -> None:
    raw = _xml(**kwargs)
    observation = parse_final_statistic_safety(
        raw,
        durable_receipt=_receipt(raw),
    )

    assert getattr(observation, field) == expected
    with pytest.raises(StatisticSafetyError, match=field):
        observation.assert_zero_hard_gates()


@pytest.mark.parametrize("attribute", ["collisions", "emergency_stops", "emergency_braking"])
@pytest.mark.parametrize("raw_value", ["-1", "+1", "01", "1.0", " 1", "1 "])
def test_noncanonical_native_integer_is_rejected(
    attribute: str,
    raw_value: str,
) -> None:
    kwargs = {attribute: raw_value}
    raw = _xml(**kwargs)
    with pytest.raises(StatisticSafetyError, match="canonical nonnegative integer"):
        parse_final_statistic_safety(raw, durable_receipt=_receipt(raw))


def test_receipt_must_bind_exact_closed_durable_native_bytes() -> None:
    raw = _xml()
    with pytest.raises(StatisticSafetyError, match="exact raw bytes"):
        parse_final_statistic_safety(
            raw,
            durable_receipt=_receipt(raw, sha256="0" * 64),
        )
    with pytest.raises(StatisticSafetyError, match="exact raw bytes"):
        parse_final_statistic_safety(
            raw,
            durable_receipt=_receipt(raw, byte_count=len(raw) + 1),
        )
    with pytest.raises(ValueError, match="closed and durably acknowledged"):
        _receipt(raw, acknowledged=False)
    with pytest.raises(ValueError, match="closed and durably acknowledged"):
        _receipt(raw, closed=False)


def test_receipt_and_parser_reject_wrong_exact_types() -> None:
    raw = _xml()
    with pytest.raises(TypeError, match="exact DurableArtifactReceipt"):
        parse_final_statistic_safety(raw, durable_receipt=object())
    with pytest.raises(StatisticSafetyError, match="exact bytes"):
        parse_final_statistic_safety(raw.decode("utf-8"), durable_receipt=_receipt(raw))
    with pytest.raises(TypeError, match="exact bool"):
        _receipt(raw, acknowledged=1)


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"<statistics>",
        b"<wrong><safety collisions='0' emergencyStops='0' "
        b"emergencyBraking='0'/></wrong>",
        b"<statistics/>",
        b"<statistics><safety collisions='0' emergencyStops='0' "
        b"emergencyBraking='0'/><safety collisions='0' emergencyStops='0' "
        b"emergencyBraking='0'/></statistics>",
        b"<statistics xmlns='urn:changed'><safety collisions='0' "
        b"emergencyStops='0' emergencyBraking='0'/></statistics>",
        b"<statistics><safety collisions='0' emergencyStops='0' "
        b"emergencyBraking='0' extra='0'/></statistics>",
    ],
)
def test_malformed_or_schema_drifted_native_output_is_rejected(raw: bytes) -> None:
    receipt_raw = raw or b"sentinel"
    receipt = _receipt(receipt_raw)
    if not raw:
        with pytest.raises(StatisticSafetyError, match="non-empty exact bytes"):
            parse_final_statistic_safety(raw, durable_receipt=receipt)
    else:
        with pytest.raises(StatisticSafetyError):
            parse_final_statistic_safety(raw, durable_receipt=receipt)


def test_native_crlf_bytes_are_preserved_and_hashed_without_rewriting() -> None:
    raw = _xml(newline=b"\r\n")
    observation = parse_final_statistic_safety(
        raw,
        durable_receipt=_receipt(raw),
    )

    assert observation.raw_xml_sha256 == hashlib.sha256(raw).hexdigest()
    assert observation.raw_xml_byte_count == len(raw)
