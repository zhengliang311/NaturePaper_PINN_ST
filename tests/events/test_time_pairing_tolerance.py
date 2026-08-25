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
)


def _bundle() -> GeneratedEventBundle:
    topology = SegmentTopology(
        topology_id="large_time_offset_regression",
        segment_ids=("x", "y"),
        connections=(("x", "y"),),
    )
    design = LocalSupplyLossDesign(
        design_id="large_time_offset_regression",
        onset_range=(100.0, 100.0),
        impairment_duration_range=(20.0, 20.0),
        recovery_duration_range=(40.0, 40.0),
        capacity_loss_fractions=(0.5,),
        corridor_min_segments=2,
        corridor_max_segments=2,
        time_control_offsets=(1.0e12,),
        time_control_requires_nonoverlap=True,
    )
    context = PairingContext(
        demand_scenario_id="demand-v1",
        initial_state_id="state-v1",
        control_context_id="control-v1",
        behavior_version="behavior-v1",
        simulation_seed=7,
    )
    return LocalSupplyLossGenerator(topology, design).generate(
        seed=8,
        pairing_context=context,
        negative_controls=(AssignmentRole.TIME_PERMUTATION,),
    )


def test_large_registered_time_offset_absorbs_only_binary64_subtraction_roundoff() -> None:
    bundle = _bundle()
    primary = bundle.primary
    control = bundle.control(AssignmentRole.TIME_PERMUTATION)
    tolerance = (
        8.0
        * np.finfo(np.float64).eps
        * max(1.0, abs(primary.recovery_end), abs(control.recovery_end))
    )

    assert abs(control.impairment_duration - primary.impairment_duration) <= tolerance
    assert abs(control.recovery_duration - primary.recovery_duration) <= tolerance
    bundle.assert_pairing_invariants()


def test_duration_change_well_above_ulp_tolerance_is_rejected() -> None:
    bundle = _bundle()
    primary = bundle.primary
    control = bundle.control(AssignmentRole.TIME_PERMUTATION)
    altered = SupplyLossAssignment(
        assignment_id=control.assignment_id,
        pair_id=control.pair_id,
        role=control.role,
        corridor=control.corridor,
        capacity_loss_fraction=control.capacity_loss_fraction,
        onset=control.onset,
        impairment_end=control.impairment_end + 1.0,
        recovery_end=control.recovery_end + 1.0,
        pairing_context=control.pairing_context,
    )

    with pytest.raises(ValueError, match="preserve impairment duration"):
        GeneratedEventBundle(
            topology=bundle.topology,
            design=bundle.design,
            generator_seed=bundle.generator_seed,
            draw_index=bundle.draw_index,
            assignments=(primary, altered),
        )
