from __future__ import annotations

import json

import pytest

from cascade_pinn.sumo.event_schedule import EVENT_ONSET_MS, IMPAIRMENT_END_MS, Severity
from cascade_pinn.sumo.grandfather import (
    AuthorizationState,
    ExpiryReason,
    FlushReceipt,
    GrandfatherDerivationError,
    GrandfatherGateError,
    OnsetCaptureReceipt,
    OnsetObservation,
    RoadPosition,
    StepObservation,
    ViaTargetBinding,
    ViaTargetMapping,
    VEHICLE_CLASS_SOURCE,
    ViolationCode,
    derive_onset,
)


BASELINE_SHA = "1" * 64
PLAN_SHA = "2" * 64
MOVEMENT_SHA = "3" * 64
NETWORK_SHA = "4" * 64


def _mapping(
    severity: Severity = Severity.PARTIAL_ONE_OF_TWO_LANES,
    *,
    movement_sha: str = MOVEMENT_SHA,
) -> ViaTargetMapping:
    bindings = (
        (ViaTargetBinding(":U1_2_0", "u_c_1"),)
        if severity is Severity.PARTIAL_ONE_OF_TWO_LANES
        else (
            ViaTargetBinding(":U1_0_0", "u_c_0"),
            ViaTargetBinding(":U1_2_0", "u_c_1"),
        )
    )
    return ViaTargetMapping(severity, bindings, movement_sha, NETWORK_SHA)


def _flush(payload_sha256: str, sequence: int = 0, *, ack: bool = True) -> FlushReceipt:
    return FlushReceipt(sequence, payload_sha256, ack)


def _tracker(
    positions: tuple[RoadPosition, ...],
    *,
    severity: Severity = Severity.PARTIAL_ONE_OF_TWO_LANES,
):
    mapping = _mapping(severity)
    active_ids = tuple(position.vehicle_id for position in positions)
    observation = OnsetObservation(
        EVENT_ONSET_MS,
        severity,
        mapping.sha256,
        BASELINE_SHA,
        PLAN_SHA,
        positions,
        active_ids,
    )
    raw = _flush(observation.sha256, 10)
    derivation = derive_onset(mapping, observation, raw)
    trace = _flush(derivation.trace_sha256, 11)
    receipt = OnsetCaptureReceipt(
        EVENT_ONSET_MS,
        severity,
        mapping.sha256,
        BASELINE_SHA,
        PLAN_SHA,
        raw,
        trace,
    )
    return derivation.commit(receipt)


def _derive_step(
    tracker,
    time_ms: int,
    positions: tuple[RoadPosition, ...],
    **kwargs,
):
    active_ids = kwargs.pop(
        "ledger_active_ids",
        tuple(position.vehicle_id for position in positions),
    )
    observation = StepObservation(
        time_ms,
        positions,
        active_ids,
        **kwargs,
    )
    raw = _flush(observation.sha256, 20)
    derivation = tracker.derive(observation, raw)
    trace = _flush(derivation.trace_sha256, 21)
    return derivation, trace


def test_mapping_canonical_bytes_are_order_independent_and_source_bound() -> None:
    forward = _mapping(Severity.FULL_TWO_OF_TWO_LANES)
    reverse = ViaTargetMapping(
        Severity.FULL_TWO_OF_TWO_LANES,
        tuple(reversed(forward.bindings)),
        MOVEMENT_SHA,
        NETWORK_SHA,
    )
    changed_source = _mapping(
        Severity.FULL_TWO_OF_TWO_LANES,
        movement_sha="5" * 64,
    )
    assert forward.canonical_bytes == reverse.canonical_bytes
    assert forward.canonical_bytes.endswith(b"\n")
    assert forward.sha256 == reverse.sha256
    assert changed_source.sha256 != forward.sha256
    assert json.loads(forward.canonical_bytes)["severity"] == (
        Severity.FULL_TWO_OF_TWO_LANES.value
    )
    assert json.loads(forward.canonical_bytes)["vehicle_class_source"] == {
        "class_method": "vehicletype.getVehicleClass",
        "type_id_method": "vehicle.getTypeID",
    }
    assert dict(VEHICLE_CLASS_SOURCE) == {
        "class_method": "vehicletype.getVehicleClass",
        "type_id_method": "vehicle.getTypeID",
    }


@pytest.mark.parametrize(
    "lookalike",
    (":U1_2_0x", ":U1_2_0_extra", "U1_2_0", ":U1_2_1"),
)
def test_exact_via_lookup_rejects_prefix_and_colon_lookalikes(lookalike: str) -> None:
    with pytest.raises(KeyError):
        _mapping().target_for_exact_via(lookalike)


def test_u2_exit_via_cannot_enter_the_incoming_mapping() -> None:
    with pytest.raises(ValueError, match="frozen severity-specific"):
        ViaTargetMapping(
            Severity.PARTIAL_ONE_OF_TWO_LANES,
            (ViaTargetBinding(":U2_2_0", "u_c_1"),),
            MOVEMENT_SHA,
            NETWORK_SHA,
        )


def test_mapping_rejects_duplicate_and_ambiguous_bindings() -> None:
    with pytest.raises(ValueError, match="cannot map more than once"):
        ViaTargetMapping(
            Severity.FULL_TWO_OF_TWO_LANES,
            (
                ViaTargetBinding(":U1_2_0", "u_c_1"),
                ViaTargetBinding(":U1_2_0", "u_c_0"),
            ),
            MOVEMENT_SHA,
            NETWORK_SHA,
        )
    with pytest.raises(ValueError, match="exactly one incoming"):
        ViaTargetMapping(
            Severity.FULL_TWO_OF_TWO_LANES,
            (
                ViaTargetBinding(":U1_0_0", "u_c_1"),
                ViaTargetBinding(":U1_2_0", "u_c_1"),
            ),
            MOVEMENT_SHA,
            NETWORK_SHA,
        )


def test_onset_requires_acknowledged_raw_flush() -> None:
    mapping = _mapping()
    observation = OnsetObservation(
        EVENT_ONSET_MS,
        mapping.severity,
        mapping.sha256,
        BASELINE_SHA,
        PLAN_SHA,
        (),
        (),
    )
    with pytest.raises(ValueError, match="not acknowledged"):
        derive_onset(mapping, observation, _flush(observation.sha256, ack=False))
    with pytest.raises(ValueError, match="does not bind"):
        derive_onset(mapping, observation, _flush("9" * 64))


def test_onset_active_positions_must_equal_ledger_after_flush() -> None:
    mapping = _mapping()
    observation = OnsetObservation(
        EVENT_ONSET_MS,
        mapping.severity,
        mapping.sha256,
        BASELINE_SHA,
        PLAN_SHA,
        (RoadPosition("v0", "passenger", "u_c_1"),),
        (),
    )
    with pytest.raises(GrandfatherDerivationError, match="ledger"):
        derive_onset(mapping, observation, _flush(observation.sha256))


def test_onset_teleport_buffer_is_flushed_then_rejected() -> None:
    mapping = _mapping()
    observation = OnsetObservation(
        EVENT_ONSET_MS,
        mapping.severity,
        mapping.sha256,
        BASELINE_SHA,
        PLAN_SHA,
        (),
        (),
        ("buffered",),
    )
    with pytest.raises(GrandfatherDerivationError, match="teleport buffer"):
        derive_onset(mapping, observation, _flush(observation.sha256))


def test_onset_classifies_only_exact_passenger_affected_and_incoming_via() -> None:
    tracker = _tracker(
        (
            RoadPosition("affected", "passenger", "u_c_1"),
            RoadPosition("bus", "bus", "u_c_1"),
            RoadPosition("outgoing", "passenger", ":U2_2_0"),
            RoadPosition("upstream", "passenger", "u_w_1"),
            RoadPosition("via", "passenger", ":U1_2_0"),
        )
    )
    assert tuple(status.grant.vehicle_id for status in tracker.statuses) == (
        "affected",
        "via",
    )
    assert tracker.status_for("affected").affected_lane_entry_count == 1
    assert tracker.status_for("via").affected_lane_entry_count == 0
    with pytest.raises(KeyError):
        tracker.status_for("bus")


def test_onset_commit_receipt_binds_plan_and_trace_hashes() -> None:
    mapping = _mapping()
    observation = OnsetObservation(
        EVENT_ONSET_MS,
        mapping.severity,
        mapping.sha256,
        BASELINE_SHA,
        PLAN_SHA,
        (),
        (),
    )
    raw = _flush(observation.sha256)
    derivation = derive_onset(mapping, observation, raw)
    bad_plan = OnsetCaptureReceipt(
        EVENT_ONSET_MS,
        mapping.severity,
        mapping.sha256,
        BASELINE_SHA,
        "8" * 64,
        raw,
        _flush(derivation.trace_sha256),
    )
    with pytest.raises(ValueError, match="does not bind"):
        derivation.commit(bad_plan)
    good_metadata_bad_trace = OnsetCaptureReceipt(
        EVENT_ONSET_MS,
        mapping.severity,
        mapping.sha256,
        BASELINE_SHA,
        PLAN_SHA,
        raw,
        _flush("7" * 64),
    )
    with pytest.raises(ValueError, match="does not bind"):
        derivation.commit(good_metadata_bad_trace)
    with pytest.raises(ValueError, match="vehicle-class source"):
        OnsetCaptureReceipt(
            EVENT_ONSET_MS,
            mapping.severity,
            mapping.sha256,
            BASELINE_SHA,
            PLAN_SHA,
            raw,
            _flush(derivation.trace_sha256),
            "6" * 64,
        )


def test_exact_via_entry_is_one_shot_then_first_exit_expires() -> None:
    tracker = _tracker((RoadPosition("v", "passenger", ":U1_2_0"),))
    waiting, receipt = _derive_step(
        tracker,
        EVENT_ONSET_MS + 1_000,
        (RoadPosition("v", "passenger", ":U1_2_0"),),
    )
    tracker = waiting.commit(receipt)
    entered, receipt = _derive_step(
        tracker,
        EVENT_ONSET_MS + 2_000,
        (RoadPosition("v", "passenger", "u_c_1"),),
    )
    tracker = entered.commit(receipt)
    assert tracker.status_for("v").state is (
        AuthorizationState.ON_AFFECTED_UNTIL_FIRST_EXIT
    )
    assert tracker.status_for("v").affected_lane_entry_count == 1
    exited, receipt = _derive_step(
        tracker,
        EVENT_ONSET_MS + 3_000,
        (RoadPosition("v", "passenger", "u_e_0"),),
    )
    tracker = exited.commit(receipt)
    status = tracker.status_for("v")
    assert status.state is AuthorizationState.AUTHORIZATION_EXPIRED
    assert status.expiry_reason is ExpiryReason.FIRST_EXIT
    assert status.first_affected_lane_exit_time_ms == EVENT_ONSET_MS + 3_000


def test_wrong_next_lane_expires_and_later_target_is_reentry() -> None:
    tracker = _tracker((RoadPosition("v", "passenger", ":U1_2_0"),))
    wrong, receipt = _derive_step(
        tracker,
        EVENT_ONSET_MS + 1_000,
        (RoadPosition("v", "passenger", "u_w_0"),),
    )
    tracker = wrong.commit(receipt)
    assert tracker.status_for("v").expiry_reason is ExpiryReason.WRONG_NEXT_LANE
    reentry, trace = _derive_step(
        tracker,
        EVENT_ONSET_MS + 2_000,
        (RoadPosition("v", "passenger", "u_c_1"),),
    )
    assert {violation.code for violation in reentry.violations} == {
        ViolationCode.GRANDFATHER_REENTRY
    }
    with pytest.raises(GrandfatherGateError):
        reentry.commit(trace)


def test_affected_incumbent_may_remain_then_expires_on_first_exit() -> None:
    tracker = _tracker((RoadPosition("v", "passenger", "u_c_1"),))
    staying, receipt = _derive_step(
        tracker,
        EVENT_ONSET_MS + 1_000,
        (RoadPosition("v", "passenger", "u_c_1"),),
    )
    tracker = staying.commit(receipt)
    assert tracker.status_for("v").state is (
        AuthorizationState.ON_AFFECTED_UNTIL_FIRST_EXIT
    )
    exiting, receipt = _derive_step(
        tracker,
        EVENT_ONSET_MS + 2_000,
        (RoadPosition("v", "passenger", "u_e_0"),),
    )
    tracker = exiting.commit(receipt)
    assert tracker.status_for("v").expiry_reason is ExpiryReason.FIRST_EXIT


def test_full_lane_switch_is_exit_plus_forbidden_reentry() -> None:
    tracker = _tracker(
        (RoadPosition("v", "passenger", "u_c_0"),),
        severity=Severity.FULL_TWO_OF_TWO_LANES,
    )
    derivation, trace = _derive_step(
        tracker,
        EVENT_ONSET_MS + 1_000,
        (RoadPosition("v", "passenger", "u_c_1"),),
    )
    assert ViolationCode.GRANDFATHER_REENTRY in {
        violation.code for violation in derivation.violations
    }
    with pytest.raises(GrandfatherGateError):
        derivation.commit(trace)


def test_untracked_passenger_entry_is_a_hard_gate() -> None:
    tracker = _tracker((RoadPosition("upstream", "passenger", "u_w_1"),))
    derivation, trace = _derive_step(
        tracker,
        EVENT_ONSET_MS + 1_000,
        (RoadPosition("upstream", "passenger", "u_c_1"),),
    )
    assert derivation.violations[0].code is (
        ViolationCode.UNAUTHORIZED_PASSENGER_ENTRY
    )
    with pytest.raises(GrandfatherGateError):
        derivation.commit(trace)


def test_tracked_vehicle_class_drift_is_a_hard_gate() -> None:
    tracker = _tracker((RoadPosition("v", "passenger", "u_c_1"),))
    derivation, trace = _derive_step(
        tracker,
        EVENT_ONSET_MS + 1_000,
        (RoadPosition("v", "bus", "u_c_1"),),
    )
    assert ViolationCode.CLASS_DRIFT in {
        violation.code for violation in derivation.violations
    }
    with pytest.raises(GrandfatherGateError):
        derivation.commit(trace)


def test_arrival_expires_normally_and_preserves_identity() -> None:
    tracker = _tracker((RoadPosition("v", "passenger", "u_c_1"),))
    derivation, trace = _derive_step(
        tracker,
        EVENT_ONSET_MS + 1_000,
        (),
        arrived_ids=("v",),
    )
    tracker = derivation.commit(trace)
    assert tracker.status_for("v").expiry_reason is ExpiryReason.ARRIVED


@pytest.mark.parametrize(
    ("events", "expected_code"),
    (
        ({"removed_ids": ("v",)}, ViolationCode.REMOVED_VEHICLE),
        (
            {
                "ledger_teleport_buffer_ids": ("v",),
                "teleport_started_ids": ("v",),
            },
            ViolationCode.TELEPORT_EVENT,
        ),
    ),
)
def test_removed_and_teleport_are_retained_then_gated(events, expected_code) -> None:
    tracker = _tracker((RoadPosition("v", "passenger", "u_c_1"),))
    derivation, trace = _derive_step(
        tracker,
        EVENT_ONSET_MS + 1_000,
        (),
        **events,
    )
    assert expected_code in {violation.code for violation in derivation.violations}
    with pytest.raises(GrandfatherGateError):
        derivation.commit(trace)


def test_teleport_end_flag_is_retained_then_gated_without_reauthorization() -> None:
    tracker = _tracker((RoadPosition("v", "passenger", "u_c_1"),))
    derivation, trace = _derive_step(
        tracker,
        EVENT_ONSET_MS + 1_000,
        (RoadPosition("v", "passenger", "u_c_1"),),
        teleport_ended_ids=("v",),
    )
    assert ViolationCode.TELEPORT_EVENT in {
        violation.code for violation in derivation.violations
    }
    with pytest.raises(GrandfatherGateError):
        derivation.commit(trace)


def test_trace_flush_must_succeed_before_gate_evaluation() -> None:
    tracker = _tracker((RoadPosition("upstream", "passenger", "u_w_1"),))
    derivation, _ = _derive_step(
        tracker,
        EVENT_ONSET_MS + 1_000,
        (RoadPosition("upstream", "passenger", "u_c_1"),),
    )
    with pytest.raises(ValueError, match="not acknowledged"):
        derivation.commit(_flush(derivation.trace_sha256, ack=False))


def test_step_active_positions_are_checked_against_ledger_set() -> None:
    tracker = _tracker((RoadPosition("v", "passenger", "u_c_1"),))
    derivation, trace = _derive_step(
        tracker,
        EVENT_ONSET_MS + 1_000,
        (RoadPosition("v", "passenger", "u_c_1"),),
        ledger_active_ids=(),
    )
    assert ViolationCode.ACTIVE_LEDGER_MISMATCH in {
        violation.code for violation in derivation.violations
    }
    with pytest.raises(GrandfatherGateError):
        derivation.commit(trace)


def test_recovery_boundary_absorbs_remaining_authorization() -> None:
    tracker = _tracker((RoadPosition("v", "passenger", "u_c_1"),))
    derivation, trace = _derive_step(
        tracker,
        IMPAIRMENT_END_MS,
        (RoadPosition("v", "passenger", "u_c_1"),),
    )
    tracker = derivation.commit(trace)
    status = tracker.status_for("v")
    assert status.state is AuthorizationState.AUTHORIZATION_EXPIRED
    assert status.expiry_reason is ExpiryReason.RECOVERY_BOUNDARY
    assert status.first_affected_lane_exit_time_ms is None
