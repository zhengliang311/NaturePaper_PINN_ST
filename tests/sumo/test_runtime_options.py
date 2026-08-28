from __future__ import annotations

from dataclasses import replace

import pytest

from cascade_pinn.sumo.runtime_options import (
    FROZEN_OPTION_LOCK_SHA256,
    FROZEN_RUNTIME_OPTIONS,
    NormalizedType,
    RuntimeOptionEvidence,
    RuntimeOptionReadback,
    RuntimeOptionSpec,
    capture_runtime_option_readbacks,
    option_lock_payload,
    option_lock_sha256,
    ordered_command_line_arguments,
)

from cascade_pinn.sumo.runtime_options import (
    RuntimeOptionFlushReceipt,
    ValidatedRuntimeOptionEvidence,
    validate_durable_runtime_option_evidence,
)


class FakeOptionPort:
    def __init__(self, values: dict[str, object]) -> None:
        self.values = dict(values)
        self.calls: list[str] = []

    def get_option(self, option_name: str) -> object:
        self.calls.append(option_name)
        return self.values[option_name]


def _raw_arguments() -> dict[str, object]:
    return {spec.option_name: spec.raw_argument for spec in FROZEN_RUNTIME_OPTIONS}


def test_frozen_option_lock_has_golden_digest_and_exact_cli_order() -> None:
    assert option_lock_sha256() == FROZEN_OPTION_LOCK_SHA256
    assert FROZEN_OPTION_LOCK_SHA256 == (
        "6e23da8afd8beb8cc7e540b4bacbaf3181bcc10a8c54eebc1a04232b7c85f6aa"
    )
    assert ordered_command_line_arguments() == (
        "--route-steps",
        "0",
        "--ignore-route-errors",
        "false",
        "--no-internal-links",
        "false",
        "--time-to-teleport",
        "-1",
        "--collision.action",
        "warn",
        "--collision.check-junctions",
        "true",
        "--collision.mingap-factor",
        "1.0",
        "--emergencydecel.warning-threshold",
        "1",
        "--scale",
        "1",
    )


def test_option_payload_contains_all_nine_exact_specs() -> None:
    payload = option_lock_payload()
    assert payload["schema_version"] == "1.0.0"
    rows = payload["ordered_options"]
    assert isinstance(rows, list)
    assert [row["order"] for row in rows] == list(range(1, 10))
    assert [row["option_name"] for row in rows] == [
        "route-steps",
        "ignore-route-errors",
        "no-internal-links",
        "time-to-teleport",
        "collision.action",
        "collision.check-junctions",
        "collision.mingap-factor",
        "emergencydecel.warning-threshold",
        "scale",
    ]


def test_capture_reads_every_option_in_frozen_order_and_matches() -> None:
    port = FakeOptionPort(_raw_arguments())
    evidence = capture_runtime_option_readbacks(port)

    assert port.calls == [spec.option_name for spec in FROZEN_RUNTIME_OPTIONS]
    evidence.assert_all_match()
    assert all(record.exact_normalized_match for record in evidence.records)
    assert all(record.normalization_error is None for record in evidence.records)
    assert evidence.readback_sha256 == capture_runtime_option_readbacks(
        FakeOptionPort(_raw_arguments())
    ).readback_sha256


def test_normalized_equivalent_boolean_and_float_readbacks_pass() -> None:
    values = _raw_arguments()
    values["ignore-route-errors"] = "FALSE"
    values["collision.check-junctions"] = "TRUE"
    values["collision.mingap-factor"] = "1.00"
    values["emergencydecel.warning-threshold"] = "1e0"
    values["scale"] = "1.000"

    evidence = capture_runtime_option_readbacks(FakeOptionPort(values))

    evidence.assert_all_match()
    assert [record.normalized_readback for record in evidence.records[-3:]] == [
        1.0,
        1.0,
        1.0,
    ]


def test_normalized_mismatch_is_retained_before_explicit_gate() -> None:
    values = _raw_arguments()
    values["scale"] = "0.5"
    evidence = capture_runtime_option_readbacks(FakeOptionPort(values))
    record = evidence.records[-1]

    assert record.raw_readback == "0.5"
    assert record.normalized_readback == 0.5
    assert record.normalization_error is None
    assert record.exact_normalized_match is False
    assert record.payload()["raw_readback"] == "0.5"
    assert len(evidence.readback_sha256) == 64
    with pytest.raises(ValueError, match="scale"):
        evidence.assert_all_match()


@pytest.mark.parametrize("raw", ["", " 1", "1 ", "nan", "inf", "not-a-number"])
def test_malformed_readback_is_retained_and_fails_the_gate(raw: str) -> None:
    values = _raw_arguments()
    values["scale"] = raw
    evidence = capture_runtime_option_readbacks(FakeOptionPort(values))
    record = evidence.records[-1]

    assert record.raw_readback == raw
    assert record.normalized_readback is None
    assert isinstance(record.normalization_error, str)
    assert record.exact_normalized_match is False
    assert record.payload()["raw_readback"] == raw
    with pytest.raises(ValueError, match="scale"):
        evidence.assert_all_match()


def test_non_string_port_readback_is_rejected_after_exact_call_prefix() -> None:
    values = _raw_arguments()
    values["no-internal-links"] = False
    port = FakeOptionPort(values)

    with pytest.raises(TypeError, match="exact str"):
        capture_runtime_option_readbacks(port)
    assert port.calls == [
        "route-steps",
        "ignore-route-errors",
        "no-internal-links",
    ]


def test_evidence_rejects_missing_reordered_or_wrong_record_types() -> None:
    evidence = capture_runtime_option_readbacks(FakeOptionPort(_raw_arguments()))
    with pytest.raises(ValueError, match="all frozen options in order"):
        RuntimeOptionEvidence(evidence.records[:-1])
    with pytest.raises(ValueError, match="all frozen options in order"):
        RuntimeOptionEvidence(tuple(reversed(evidence.records)))
    with pytest.raises(TypeError, match="exact RuntimeOptionReadback"):
        RuntimeOptionEvidence((*evidence.records[:-1], object()))


def test_readback_rebuilds_its_spec_and_rejects_subclasses() -> None:
    spec = FROZEN_RUNTIME_OPTIONS[0]
    record = RuntimeOptionReadback(spec, "0")
    assert record.spec == spec
    with pytest.raises(TypeError, match="exact RuntimeOptionSpec"):
        RuntimeOptionReadback(object(), "0")


def test_option_spec_is_fail_closed_on_type_flag_and_value_drift() -> None:
    spec = FROZEN_RUNTIME_OPTIONS[0]
    with pytest.raises(ValueError, match="cli_flag"):
        replace(spec, cli_flag="--scale")
    with pytest.raises(TypeError, match="wrong exact type"):
        replace(spec, normalized_value=False)
    with pytest.raises(ValueError, match="does not match"):
        replace(spec, normalized_value=1)
    with pytest.raises(TypeError, match="exact NormalizedType"):
        RuntimeOptionSpec(1, "x", "--x", "1", "integer", 1)
    with pytest.raises(ValueError, match="leading zeroes"):
        RuntimeOptionSpec(1, "x", "--x", "01", NormalizedType.INTEGER, 1)

def _matching_evidence() -> RuntimeOptionEvidence:
    return capture_runtime_option_readbacks(FakeOptionPort(_raw_arguments()))


def _flush_receipt(
    evidence: RuntimeOptionEvidence,
) -> RuntimeOptionFlushReceipt:
    return RuntimeOptionFlushReceipt(
        artifact_name="runtime_option_readback.json",
        record_count=len(evidence.records),
        option_lock_sha256=option_lock_sha256(),
        readback_sha256=evidence.readback_sha256,
        flush_sequence=1,
        acknowledged=True,
        closed=True,
    )


def test_durable_runtime_option_validation_issues_certificate() -> None:
    evidence = _matching_evidence()
    receipt = _flush_receipt(evidence)

    validated = validate_durable_runtime_option_evidence(evidence, receipt)

    assert type(validated) is ValidatedRuntimeOptionEvidence
    assert validated.option_lock_sha256 == option_lock_sha256()
    assert validated.readback_sha256 == evidence.readback_sha256
    assert len(validated.validation_certificate_sha256) == 64
    assert validated.validation_certificate_sha256 == (
        validate_durable_runtime_option_evidence(
            evidence,
            receipt,
        ).validation_certificate_sha256
    )


def test_mismatching_readback_cannot_receive_validation_certificate() -> None:
    values = _raw_arguments()
    values["scale"] = "0.5"
    evidence = capture_runtime_option_readbacks(FakeOptionPort(values))
    receipt = _flush_receipt(evidence)

    with pytest.raises(ValueError, match="scale"):
        validate_durable_runtime_option_evidence(evidence, receipt)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("record_count", 8, "record count"),
        ("readback_sha256", "0" * 64, "does not bind"),
    ],
)
def test_durable_receipt_must_bind_exact_readback_artifact(
    field: str,
    value: object,
    message: str,
) -> None:
    evidence = _matching_evidence()
    receipt = replace(_flush_receipt(evidence), **{field: value})

    with pytest.raises(ValueError, match=message):
        validate_durable_runtime_option_evidence(evidence, receipt)


def test_receipt_rejects_wrong_lock_artifact_and_hash_syntax() -> None:
    evidence = _matching_evidence()
    receipt = _flush_receipt(evidence)
    with pytest.raises(ValueError, match="frozen lock"):
        replace(receipt, option_lock_sha256="0" * 64)
    with pytest.raises(ValueError, match="artifact_name"):
        replace(receipt, artifact_name="forged.json")
    with pytest.raises(ValueError, match="lowercase SHA-256"):
        replace(receipt, readback_sha256="A" * 64)


@pytest.mark.parametrize(
    ("field", "value"),
    [("acknowledged", False), ("closed", False)],
)
def test_receipt_must_be_acknowledged_and_closed(
    field: str,
    value: bool,
) -> None:
    evidence = _matching_evidence()
    with pytest.raises(ValueError, match="closed and durable"):
        replace(_flush_receipt(evidence), **{field: value})


def test_validated_wrapper_requires_exact_component_types() -> None:
    evidence = _matching_evidence()
    receipt = _flush_receipt(evidence)
    with pytest.raises(TypeError, match="exact RuntimeOptionEvidence"):
        ValidatedRuntimeOptionEvidence(object(), receipt)
    with pytest.raises(TypeError, match="exact RuntimeOptionFlushReceipt"):
        ValidatedRuntimeOptionEvidence(evidence, object())
