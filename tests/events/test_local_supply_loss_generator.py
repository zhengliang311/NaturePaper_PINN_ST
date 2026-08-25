import copy
import json
import random

import numpy as np
import pytest

from cascade_pinn.events import (
    AssignmentRole,
    GeneratedEventBundle,
    LocalSupplyLossDesign,
    LocalSupplyLossGenerator,
    PairingContext,
    SegmentTopology,
    SupplyLossAssignment,
    canonical_json,
    verify_manifest_hash,
)


def topology() -> SegmentTopology:
    # Two directed chains guarantee a disjoint location-control corridor for
    # every eligible two-segment primary corridor.
    return SegmentTopology(
        topology_id="two_corridor_toy_v1",
        segment_ids=("a2", "a1", "b3", "b1", "a3", "b2"),
        connections=(("b2", "b3"), ("a2", "a3"), ("a1", "a2"), ("b1", "b2")),
    )


def design(**overrides: object) -> LocalSupplyLossDesign:
    values: dict[str, object] = {
        "design_id": "toy_local_supply_shock_v1",
        "onset_range": (500.0, 700.0),
        "impairment_duration_range": (120.0, 240.0),
        "recovery_duration_range": (60.0, 180.0),
        "capacity_loss_fractions": (1.0, 0.25, 0.6),
        "corridor_min_segments": 2,
        "corridor_max_segments": 2,
        "eligible_segments": ("b3", "a1", "a2", "a3", "b1", "b2"),
        "location_control_requires_disjoint": True,
        "time_control_offsets": (-1200.0, 1200.0),
        "time_control_requires_nonoverlap": True,
    }
    values.update(overrides)
    return LocalSupplyLossDesign(**values)  # type: ignore[arg-type]


def context() -> PairingContext:
    return PairingContext(
        demand_scenario_id="demand:weekday-am-v1",
        initial_state_id="state:warmup-0007",
        control_context_id="control:fixed-time-v3",
        behavior_version="behavior:fixed-turns-v1",
        simulation_seed=913,
    )


def generator(**design_overrides: object) -> LocalSupplyLossGenerator:
    return LocalSupplyLossGenerator(topology=topology(), design=design(**design_overrides))


def all_controls() -> tuple[AssignmentRole, ...]:
    return (
        AssignmentRole.NO_EVENT,
        AssignmentRole.LOCATION_PERMUTATION,
        AssignmentRole.TIME_PERMUTATION,
    )


def test_same_seed_draw_index_and_inputs_are_byte_reproducible() -> None:
    first = generator().generate(
        seed=2841,
        draw_index=17,
        pairing_context=context(),
        negative_controls=all_controls(),
    )
    second = generator().generate(
        seed=2841,
        draw_index=17,
        pairing_context=context(),
        negative_controls=all_controls(),
    )

    assert first == second
    assert canonical_json(first.manifest()) == canonical_json(second.manifest())
    assert first.manifest_sha256 == second.manifest_sha256


def test_generation_does_not_read_or_mutate_global_random_states() -> None:
    random.seed(441)
    np.random.seed(441)
    expected_python = [random.random() for _ in range(4)]
    expected_numpy = np.random.random(4)

    random.seed(441)
    np.random.seed(441)
    generator().generate(seed=99, pairing_context=context(), negative_controls=all_controls())
    actual_python = [random.random() for _ in range(4)]
    actual_numpy = np.random.random(4)

    assert actual_python == expected_python
    np.testing.assert_array_equal(actual_numpy, expected_numpy)


def test_manifest_is_self_hashing_complete_and_explicitly_non_evidentiary() -> None:
    bundle = generator().generate(
        seed=5,
        pairing_context=context(),
        negative_controls=all_controls(),
    )
    manifest = bundle.manifest()

    assert verify_manifest_hash(manifest)
    assert manifest["purpose"] == "development_software_verification_input"
    assert manifest["scientific_evidence"] is False
    assert manifest["generator"]["seed"] == 5  # type: ignore[index]
    assert (  # type: ignore[index]
        manifest["generator"]["sampling_algorithm"] == "sha256_labelled_53bit_v1"
    )
    assert manifest["pairing"]["invariants_verified"] is True  # type: ignore[index]
    assert len(manifest["assignments"]) == 4  # type: ignore[arg-type]
    json.dumps(manifest, allow_nan=False)

    tampered = copy.deepcopy(manifest)
    tampered["purpose"] = "scientific_result"
    assert not verify_manifest_hash(tampered)


def test_topology_and_design_input_order_do_not_change_draws_or_hashes() -> None:
    reversed_topology = SegmentTopology(
        topology_id="two_corridor_toy_v1",
        segment_ids=tuple(reversed(topology().segment_ids)),
        connections=tuple(reversed(topology().connections)),
    )
    reversed_design = design(
        capacity_loss_fractions=(0.6, 0.25, 1.0),
        eligible_segments=tuple(reversed(design().eligible_segments or ())),
        time_control_offsets=(1200.0, -1200.0),
    )
    first = generator().generate(
        seed=19, pairing_context=context(), negative_controls=all_controls()
    )
    second = LocalSupplyLossGenerator(reversed_topology, reversed_design).generate(
        seed=19,
        pairing_context=context(),
        negative_controls=all_controls(),
    )

    assert first.manifest_sha256 == second.manifest_sha256
    assert first.assignments == second.assignments


def test_primary_profile_covers_onset_intensity_end_and_linear_recovery() -> None:
    fixed_design = design(
        onset_range=(100.0, 100.0),
        impairment_duration_range=(20.0, 20.0),
        recovery_duration_range=(40.0, 40.0),
        capacity_loss_fractions=(0.6,),
    )
    primary = LocalSupplyLossGenerator(topology(), fixed_design).generate(
        seed=0, pairing_context=context()
    ).primary

    assert primary.onset == 100.0
    assert primary.impairment_end == 120.0
    assert primary.recovery_end == 160.0
    assert primary.reduced_capacity_multiplier == pytest.approx(0.4)
    assert primary.capacity_multiplier_at(99.999) == 1.0
    assert primary.capacity_multiplier_at(100.0) == pytest.approx(0.4)
    assert primary.capacity_multiplier_at(119.999) == pytest.approx(0.4)
    assert primary.capacity_multiplier_at(120.0) == pytest.approx(0.4)
    assert primary.capacity_multiplier_at(140.0) == pytest.approx(0.7)
    assert primary.capacity_multiplier_at(160.0) == 1.0


def test_complete_closure_and_zero_duration_recovery_are_valid() -> None:
    assignment = SupplyLossAssignment(
        assignment_id="pair-x:primary",
        pair_id="pair-x",
        role=AssignmentRole.PRIMARY,
        corridor=("a1", "a2"),
        capacity_loss_fraction=1.0,
        onset=10.0,
        impairment_end=20.0,
        recovery_end=20.0,
        pairing_context=context(),
    )

    assert assignment.capacity_multiplier_at(10.0) == 0.0
    assert assignment.capacity_multiplier_at(19.999) == 0.0
    assert assignment.capacity_multiplier_at(20.0) == 1.0


def test_no_event_control_preserves_all_latent_parameters_and_disables_loss() -> None:
    bundle = generator().generate(
        seed=12,
        pairing_context=context(),
        negative_controls=(AssignmentRole.NO_EVENT,),
    )
    primary = bundle.primary
    control = bundle.control(AssignmentRole.NO_EVENT)

    assert control.pairing_context == primary.pairing_context
    assert control.pair_id == primary.pair_id
    assert control.corridor == primary.corridor
    assert control.capacity_loss_fraction == primary.capacity_loss_fraction
    assert (control.onset, control.impairment_end, control.recovery_end) == (
        primary.onset,
        primary.impairment_end,
        primary.recovery_end,
    )
    assert primary.supply_loss_assigned
    assert not control.supply_loss_assigned
    assert all(control.capacity_multiplier_at(time) == 1.0 for time in (0.0, 600.0, 1e6))


def test_location_control_is_connected_disjoint_and_preserves_dose_and_timing() -> None:
    bundle = generator().generate(
        seed=38,
        pairing_context=context(),
        negative_controls=(AssignmentRole.LOCATION_PERMUTATION,),
    )
    primary = bundle.primary
    control = bundle.control(AssignmentRole.LOCATION_PERMUTATION)

    assert topology().is_connected_corridor(primary.corridor)
    assert topology().is_connected_corridor(control.corridor)
    assert set(primary.corridor).isdisjoint(control.corridor)
    assert len(primary.corridor) == len(control.corridor)
    assert control.capacity_loss_fraction == primary.capacity_loss_fraction
    assert (control.onset, control.impairment_end, control.recovery_end) == (
        primary.onset,
        primary.impairment_end,
        primary.recovery_end,
    )


def test_time_control_is_nonoverlapping_and_preserves_location_dose_and_durations() -> None:
    bundle = generator().generate(
        seed=55,
        pairing_context=context(),
        negative_controls=(AssignmentRole.TIME_PERMUTATION,),
    )
    primary = bundle.primary
    control = bundle.control(AssignmentRole.TIME_PERMUTATION)

    assert control.corridor == primary.corridor
    assert control.capacity_loss_fraction == primary.capacity_loss_fraction
    assert control.impairment_duration == pytest.approx(primary.impairment_duration)
    assert control.recovery_duration == pytest.approx(primary.recovery_duration)
    assert control.recovery_end <= primary.onset or control.onset >= primary.recovery_end


def test_ctm_adapter_preserves_profile_and_no_event_has_no_restriction() -> None:
    bundle = generator(
        onset_range=(10.0, 10.0),
        impairment_duration_range=(10.0, 10.0),
        recovery_duration_range=(10.0, 10.0),
        capacity_loss_fractions=(0.25,),
    ).generate(seed=4, pairing_context=context(), negative_controls=(AssignmentRole.NO_EVENT,))
    mapping = {segment: index + 1 for index, segment in enumerate(topology().segment_ids)}

    incidents = bundle.primary.to_interface_incidents(mapping)
    assert len(incidents) == len(bundle.primary.corridor)
    assert {incident.interface for incident in incidents} == {
        mapping[segment] for segment in bundle.primary.corridor
    }
    assert all(incident.multiplier_at(10.0) == pytest.approx(0.75) for incident in incidents)
    assert all(incident.multiplier_at(25.0) == pytest.approx(0.875) for incident in incidents)
    assert bundle.control(AssignmentRole.NO_EVENT).to_interface_incidents(mapping) == ()


def test_ctm_adapter_rejects_missing_or_duplicate_interface_mapping() -> None:
    primary = generator().generate(seed=3, pairing_context=context()).primary
    with pytest.raises(KeyError, match="missing interface"):
        primary.to_interface_incidents({primary.corridor[0]: 1})
    with pytest.raises(ValueError, match="distinct interfaces"):
        primary.to_interface_incidents({segment: 1 for segment in primary.corridor})


def test_requested_control_must_be_feasible_under_registered_design() -> None:
    one_path = SegmentTopology(
        topology_id="single_path",
        segment_ids=("x", "y"),
        connections=(("x", "y"),),
    )
    one_path_design = design(
        eligible_segments=("x", "y"),
        corridor_min_segments=2,
        corridor_max_segments=2,
    )
    one_path_generator = LocalSupplyLossGenerator(one_path, one_path_design)
    with pytest.raises(ValueError, match="no eligible alternative corridor"):
        one_path_generator.generate(
            seed=1,
            pairing_context=context(),
            negative_controls=(AssignmentRole.LOCATION_PERMUTATION,),
        )

    with pytest.raises(ValueError, match="no valid registered offset"):
        generator(time_control_offsets=()).generate(
            seed=1,
            pairing_context=context(),
            negative_controls=(AssignmentRole.TIME_PERMUTATION,),
        )


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"onset_range": (-1.0, 1.0)}, "onset_range"),
        ({"impairment_duration_range": (0.0, 1.0)}, "impairment_duration_range"),
        ({"recovery_duration_range": (-1.0, 0.0)}, "recovery_duration_range"),
        ({"capacity_loss_fractions": (0.0,)}, "capacity_loss_fractions"),
        ({"capacity_loss_fractions": (1.1,)}, "capacity_loss_fractions"),
        ({"capacity_loss_fractions": (0.5, 0.5)}, "unique"),
        ({"corridor_min_segments": 0}, "corridor_min_segments"),
        ({"time_control_offsets": (0.0,)}, "non-zero"),
    ],
)
def test_event_design_rejects_invalid_parameters(
    overrides: dict[str, object], message: str
) -> None:
    with pytest.raises((TypeError, ValueError), match=message):
        design(**overrides)


@pytest.mark.parametrize("seed", [-1, 2**64, True, 1.5])
def test_generator_rejects_invalid_seed(seed: object) -> None:
    with pytest.raises((TypeError, ValueError), match="seed"):
        generator().generate(seed=seed, pairing_context=context())  # type: ignore[arg-type]


def test_topology_rejects_unknown_duplicate_and_disconnected_corridors() -> None:
    with pytest.raises(ValueError, match="declared segment_ids"):
        SegmentTopology(segment_ids=("a", "b"), connections=(("a", "c"),))
    with pytest.raises(ValueError, match="unique"):
        SegmentTopology(segment_ids=("a", "a"), connections=())
    assert not topology().is_connected_corridor(("a1", "a3"))
    assert not topology().is_connected_corridor(("a1", "a2", "a1"))


def test_bundle_constructor_detects_broken_pairing_context() -> None:
    original = generator().generate(seed=22, pairing_context=context())
    primary = original.primary
    broken_control = SupplyLossAssignment(
        assignment_id=f"{primary.pair_id}:no_event",
        pair_id=primary.pair_id,
        role=AssignmentRole.NO_EVENT,
        corridor=primary.corridor,
        capacity_loss_fraction=primary.capacity_loss_fraction,
        onset=primary.onset,
        impairment_end=primary.impairment_end,
        recovery_end=primary.recovery_end,
        pairing_context=PairingContext(
            demand_scenario_id="different-demand",
            initial_state_id=context().initial_state_id,
            control_context_id=context().control_context_id,
            behavior_version=context().behavior_version,
            simulation_seed=context().simulation_seed,
        ),
    )
    with pytest.raises(ValueError, match="complete pairing context"):
        GeneratedEventBundle(
            topology=original.topology,
            design=original.design,
            generator_seed=original.generator_seed,
            draw_index=original.draw_index,
            assignments=(primary, broken_control),
        )
