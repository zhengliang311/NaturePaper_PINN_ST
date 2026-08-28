from __future__ import annotations

import pytest

from cascade_pinn.sumo.event_schedule import (
    CAMPAIGN_END_MS,
    EVENT_ONSET_MS,
    IMPAIRMENT_END_MS,
    RECOVERY_E50_MS,
    RECOVERY_E75_MS,
    RECOVERY_END_MS,
    TRANSITION_BOUNDARIES_MS,
    BaselineLaneState,
    BaselineSnapshot,
    BoundaryPlan,
    EventStage,
    LaneMutation,
    MutationKind,
    ObservedLaneState,
    PairMember,
    PermissionRole,
    Severity,
    affected_lanes,
    assert_lane_state_matches,
    boundary_plan,
    expected_lane_states,
    ieee754_binary64_hex,
    stage_at,
    state_stage_at,
)


CONTRACT_SHA256 = "0" * 64


def _baseline() -> BaselineSnapshot:
    return BaselineSnapshot(
        (
            BaselineLaneState("u_c_1", ("passenger",), ("bus",), 13.89),
            BaselineLaneState("u_c_0", ("passenger",), ("bus",), 12.5),
        )
    )


def _states_by_lane(*, member: PairMember, severity: Severity, time_ms: int):
    return {
        state.lane_id: state
        for state in expected_lane_states(
            _baseline(),
            pair_member=member,
            severity=severity,
            time_ms=time_ms,
        )
    }


def test_baseline_snapshot_is_exact_complete_and_canonical() -> None:
    baseline = _baseline()
    assert tuple(lane.lane_id for lane in baseline.lanes) == ("u_c_0", "u_c_1")
    assert baseline.for_lane("u_c_0").allowed_classes == ("passenger",)
    assert baseline.for_lane("u_c_0").closure_disallowed_classes == (
        "bus",
        "passenger",
    )


@pytest.mark.parametrize(
    ("allowed", "disallowed"),
    [
        (("bus",), ()),
        ((), ("passenger",)),
        (("passenger",), ("passenger",)),
    ],
)
def test_baseline_rejects_passenger_denial_or_permission_overlap(
    allowed: tuple[str, ...],
    disallowed: tuple[str, ...],
) -> None:
    with pytest.raises(ValueError):
        BaselineLaneState("u_c_0", allowed, disallowed, 13.89)


def test_baseline_rejects_incomplete_or_wrong_lane_set() -> None:
    lane = BaselineLaneState("u_c_0", (), (), 13.89)
    with pytest.raises(ValueError, match="exactly event lanes"):
        BaselineSnapshot((lane,))


@pytest.mark.parametrize("value", [0.0, -1.0, float("inf"), float("nan")])
def test_baseline_rejects_nonpositive_or_nonfinite_speed(value: float) -> None:
    with pytest.raises(ValueError, match="finite and strictly positive"):
        BaselineLaneState("u_c_0", (), (), value)


def test_ieee754_binary64_hex_is_exact_and_strict() -> None:
    assert ieee754_binary64_hex(1.0) == "3ff0000000000000"
    with pytest.raises(TypeError, match="exact float"):
        ieee754_binary64_hex(1)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("time_ms", "expected"),
    [
        (0, EventStage.PRE_EVENT_BASELINE),
        (EVENT_ONSET_MS - 1, EventStage.PRE_EVENT_BASELINE),
        (EVENT_ONSET_MS, EventStage.INCIDENT_CLOSED),
        (IMPAIRMENT_END_MS - 1, EventStage.INCIDENT_CLOSED),
        (IMPAIRMENT_END_MS, EventStage.RECOVERY_E25),
        (RECOVERY_E50_MS, EventStage.RECOVERY_E50),
        (RECOVERY_E75_MS, EventStage.RECOVERY_E75),
        (RECOVERY_END_MS, EventStage.RESTORED_E100),
        (CAMPAIGN_END_MS - 1, EventStage.RESTORED_E100),
    ],
)
def test_stage_intervals_are_left_closed_right_open(
    time_ms: int,
    expected: EventStage,
) -> None:
    assert stage_at(time_ms) is expected


def test_interval_stage_rejects_end_but_terminal_state_is_observable() -> None:
    with pytest.raises(ValueError, match="outside"):
        stage_at(CAMPAIGN_END_MS)
    assert state_stage_at(CAMPAIGN_END_MS) is EventStage.RESTORED_E100
    with pytest.raises(ValueError, match="after"):
        state_stage_at(CAMPAIGN_END_MS + 1)
    with pytest.raises(TypeError, match="not a boolean"):
        stage_at(True)  # type: ignore[arg-type]


def test_mixed_geometry_partial_severity_targets_main_straight_lane() -> None:
    assert affected_lanes(Severity.PARTIAL_ONE_OF_TWO_LANES) == ("u_c_1",)
    assert affected_lanes(Severity.FULL_TWO_OF_TWO_LANES) == ("u_c_0", "u_c_1")


def test_partial_incident_changes_only_u_c_1_permissions() -> None:
    states = _states_by_lane(
        member=PairMember.EVENT,
        severity=Severity.PARTIAL_ONE_OF_TWO_LANES,
        time_ms=EVENT_ONSET_MS,
    )
    assert states["u_c_0"].permission_role is PermissionRole.EXACT_BASELINE
    assert states["u_c_0"].expected_allowed_classes == ("passenger",)
    assert states["u_c_1"].permission_role is PermissionRole.PASSENGER_DISALLOWED
    assert states["u_c_1"].expected_allowed_classes is None
    assert states["u_c_1"].expected_disallowed_classes == ("bus", "passenger")
    assert states["u_c_1"].expected_max_speed_mps == 13.89


def test_full_incident_closes_both_lanes_without_speed_capacity_claim() -> None:
    states = _states_by_lane(
        member=PairMember.EVENT,
        severity=Severity.FULL_TWO_OF_TWO_LANES,
        time_ms=EVENT_ONSET_MS,
    )
    assert all(
        state.permission_role is PermissionRole.PASSENGER_DISALLOWED
        for state in states.values()
    )
    assert all(state.speed_multiplier_numerator == 1 for state in states.values())


@pytest.mark.parametrize(
    ("time_ms", "fraction"),
    [
        (IMPAIRMENT_END_MS, (1, 4)),
        (RECOVERY_E50_MS, (1, 2)),
        (RECOVERY_E75_MS, (3, 4)),
        (RECOVERY_END_MS, (1, 1)),
    ],
)
def test_partial_recovery_speed_exposure_applies_only_to_u_c_1(
    time_ms: int,
    fraction: tuple[int, int],
) -> None:
    states = _states_by_lane(
        member=PairMember.EVENT,
        severity=Severity.PARTIAL_ONE_OF_TWO_LANES,
        time_ms=time_ms,
    )
    assert (
        states["u_c_1"].speed_multiplier_numerator,
        states["u_c_1"].speed_multiplier_denominator,
    ) == fraction
    assert (
        states["u_c_0"].speed_multiplier_numerator,
        states["u_c_0"].speed_multiplier_denominator,
    ) == (1, 1)
    assert states["u_c_1"].permission_role is PermissionRole.EXACT_BASELINE


@pytest.mark.parametrize("time_ms", [0, EVENT_ONSET_MS, IMPAIRMENT_END_MS, RECOVERY_END_MS])
def test_no_event_member_is_exact_baseline_at_every_stage(time_ms: int) -> None:
    states = _states_by_lane(
        member=PairMember.NO_EVENT,
        severity=Severity.FULL_TWO_OF_TWO_LANES,
        time_ms=time_ms,
    )
    assert all(state.permission_role is PermissionRole.EXACT_BASELINE for state in states.values())
    assert all(
        (state.speed_multiplier_numerator, state.speed_multiplier_denominator) == (1, 1)
        for state in states.values()
    )


def test_partial_closure_plan_has_one_permission_mutation_and_update() -> None:
    plan = boundary_plan(
        _baseline(),
        contract_sha256=CONTRACT_SHA256,
        pair_member=PairMember.EVENT,
        severity=Severity.PARTIAL_ONE_OF_TWO_LANES,
        time_ms=EVENT_ONSET_MS,
    )
    assert plan.stage is EventStage.INCIDENT_CLOSED
    assert plan.requires_update_best_lanes
    assert plan.mutations == (
        LaneMutation(
            "u_c_1",
            MutationKind.SET_DISALLOWED,
            class_argument=("bus", "passenger"),
        ),
    )


def test_full_first_recovery_plan_groups_speed_before_permission_writes() -> None:
    plan = boundary_plan(
        _baseline(),
        contract_sha256=CONTRACT_SHA256,
        pair_member=PairMember.EVENT,
        severity=Severity.FULL_TWO_OF_TWO_LANES,
        time_ms=IMPAIRMENT_END_MS,
    )
    assert plan.requires_update_best_lanes
    assert tuple((item.kind, item.lane_id) for item in plan.mutations) == (
        (MutationKind.SET_MAX_SPEED, "u_c_0"),
        (MutationKind.SET_MAX_SPEED, "u_c_1"),
        (MutationKind.SET_ALLOWED, "u_c_0"),
        (MutationKind.SET_ALLOWED, "u_c_1"),
    )
    assert plan.mutations[0].speed_argument_mps == 12.5 * 0.25
    assert plan.mutations[1].speed_argument_mps == 13.89 * 0.25


@pytest.mark.parametrize("boundary", [RECOVERY_E50_MS, RECOVERY_E75_MS])
def test_mid_recovery_boundaries_are_speed_only(boundary: int) -> None:
    plan = boundary_plan(
        _baseline(),
        contract_sha256=CONTRACT_SHA256,
        pair_member=PairMember.EVENT,
        severity=Severity.FULL_TWO_OF_TWO_LANES,
        time_ms=boundary,
    )
    assert not plan.requires_update_best_lanes
    assert all(item.kind is MutationKind.SET_MAX_SPEED for item in plan.mutations)


def test_final_restoration_is_speed_only_without_best_lanes_refresh() -> None:
    plan = boundary_plan(
        _baseline(),
        contract_sha256=CONTRACT_SHA256,
        pair_member=PairMember.EVENT,
        severity=Severity.PARTIAL_ONE_OF_TWO_LANES,
        time_ms=RECOVERY_END_MS,
    )
    assert not plan.requires_update_best_lanes
    assert plan.mutations == (
        LaneMutation(
            "u_c_1",
            MutationKind.SET_MAX_SPEED,
            speed_argument_mps=13.89,
        ),
    )


@pytest.mark.parametrize("boundary", TRANSITION_BOUNDARIES_MS)
@pytest.mark.parametrize("severity", tuple(Severity))
def test_no_event_boundary_plans_are_setter_free(
    boundary: int,
    severity: Severity,
) -> None:
    plan = boundary_plan(
        _baseline(),
        contract_sha256=CONTRACT_SHA256,
        pair_member=PairMember.NO_EVENT,
        severity=severity,
        time_ms=boundary,
    )
    assert plan.mutations == ()
    assert not plan.requires_update_best_lanes


def test_boundary_plan_rejects_nonboundary_and_string_enums() -> None:
    with pytest.raises(ValueError, match="exact frozen"):
        boundary_plan(
            _baseline(),
            contract_sha256=CONTRACT_SHA256,
            pair_member=PairMember.EVENT,
            severity=Severity.FULL_TWO_OF_TWO_LANES,
            time_ms=EVENT_ONSET_MS + 1,
        )
    with pytest.raises(TypeError, match="exact PairMember"):
        boundary_plan(
            _baseline(),
            contract_sha256=CONTRACT_SHA256,
            pair_member="event",  # type: ignore[arg-type]
            severity=Severity.FULL_TWO_OF_TWO_LANES,
            time_ms=EVENT_ONSET_MS,
        )


def test_lane_mutation_rejects_mixed_or_missing_arguments() -> None:
    with pytest.raises(ValueError, match="must not carry a class"):
        LaneMutation(
            "u_c_0",
            MutationKind.SET_MAX_SPEED,
            class_argument=(),
            speed_argument_mps=1.0,
        )
    with pytest.raises(TypeError, match="class_argument must be a tuple"):
        LaneMutation("u_c_0", MutationKind.SET_ALLOWED)


def test_baseline_state_hash_is_order_independent_and_bit_sensitive() -> None:
    first = _baseline()
    second = BaselineSnapshot(tuple(reversed(first.lanes)))
    drifted = BaselineSnapshot(
        (
            BaselineLaneState("u_c_0", ("passenger",), ("bus",), 12.500000000000002),
            BaselineLaneState("u_c_1", ("passenger",), ("bus",), 13.89),
        )
    )

    assert first.state_sha256 == second.state_sha256
    assert len(first.state_sha256) == 64
    assert first.state_sha256 != drifted.state_sha256


def test_readback_oracle_is_exact_for_baseline_and_effective_for_closure() -> None:
    baseline_expected = _states_by_lane(
        member=PairMember.NO_EVENT,
        severity=Severity.PARTIAL_ONE_OF_TWO_LANES,
        time_ms=EVENT_ONSET_MS,
    )["u_c_0"]
    assert_lane_state_matches(
        baseline_expected,
        ObservedLaneState("u_c_0", ("passenger",), ("bus",), 12.5),
    )

    closure_expected = _states_by_lane(
        member=PairMember.EVENT,
        severity=Severity.PARTIAL_ONE_OF_TWO_LANES,
        time_ms=EVENT_ONSET_MS,
    )["u_c_1"]
    assert_lane_state_matches(
        closure_expected,
        ObservedLaneState(
            "u_c_1",
            ("truck",),
            ("bus", "passenger"),
            13.89,
        ),
    )


def test_readback_oracle_rejects_one_bit_speed_drift() -> None:
    expected = _states_by_lane(
        member=PairMember.NO_EVENT,
        severity=Severity.FULL_TWO_OF_TWO_LANES,
        time_ms=0,
    )["u_c_0"]
    with pytest.raises(ValueError, match="bit-exact"):
        assert_lane_state_matches(
            expected,
            ObservedLaneState(
                "u_c_0",
                ("passenger",),
                ("bus",),
                12.500000000000002,
            ),
        )


def test_boundary_plan_constructor_rejects_scope_drift() -> None:
    with pytest.raises(ValueError, match="arguments or order"):
        BoundaryPlan(
            EVENT_ONSET_MS,
            PairMember.EVENT,
            Severity.PARTIAL_ONE_OF_TWO_LANES,
            EventStage.INCIDENT_CLOSED,
            _baseline(),
            CONTRACT_SHA256,
            (
                LaneMutation(
                    "u_c_0",
                    MutationKind.SET_DISALLOWED,
                    class_argument=("passenger",),
                ),
            ),
            True,
        )


def test_plan_binds_contract_baseline_arguments_and_expected_post_state() -> None:
    plan = boundary_plan(
        _baseline(),
        contract_sha256=CONTRACT_SHA256,
        pair_member=PairMember.EVENT,
        severity=Severity.PARTIAL_ONE_OF_TWO_LANES,
        time_ms=EVENT_ONSET_MS,
    )

    assert plan.adapter_id == "TRACI_PERMISSION_SPEED_EXPOSURE-v1.0.0"
    assert plan.contract_sha256 == CONTRACT_SHA256
    assert plan.baseline_state_sha256 == _baseline().state_sha256
    assert len(plan.plan_sha256) == 64
    assert plan.expected_post_states[1].lane_id == "u_c_1"
    assert (
        plan.expected_post_states[1].permission_role
        is PermissionRole.PASSENGER_DISALLOWED
    )

    other_contract = boundary_plan(
        _baseline(),
        contract_sha256="1" * 64,
        pair_member=PairMember.EVENT,
        severity=Severity.PARTIAL_ONE_OF_TWO_LANES,
        time_ms=EVENT_ONSET_MS,
    )
    assert other_contract.plan_sha256 != plan.plan_sha256


def test_plan_constructor_rejects_correct_shape_with_wrong_arguments() -> None:
    with pytest.raises(ValueError, match="arguments or order"):
        BoundaryPlan(
            EVENT_ONSET_MS,
            PairMember.EVENT,
            Severity.PARTIAL_ONE_OF_TWO_LANES,
            EventStage.INCIDENT_CLOSED,
            _baseline(),
            CONTRACT_SHA256,
            (
                LaneMutation(
                    "u_c_1",
                    MutationKind.SET_DISALLOWED,
                    class_argument=("passenger",),
                ),
            ),
            True,
        )

    with pytest.raises(ValueError, match="arguments or order"):
        BoundaryPlan(
            RECOVERY_E50_MS,
            PairMember.EVENT,
            Severity.PARTIAL_ONE_OF_TWO_LANES,
            EventStage.RECOVERY_E50,
            _baseline(),
            CONTRACT_SHA256,
            (
                LaneMutation(
                    "u_c_1",
                    MutationKind.SET_MAX_SPEED,
                    speed_argument_mps=6.945000000000001,
                ),
            ),
            False,
        )


def test_expected_terminal_lane_state_is_exact_baseline() -> None:
    states = _states_by_lane(
        member=PairMember.EVENT,
        severity=Severity.FULL_TWO_OF_TWO_LANES,
        time_ms=CAMPAIGN_END_MS,
    )
    assert all(
        state.permission_role is PermissionRole.EXACT_BASELINE
        for state in states.values()
    )
    assert all(
        (state.speed_multiplier_numerator, state.speed_multiplier_denominator)
        == (1, 1)
        for state in states.values()
    )
