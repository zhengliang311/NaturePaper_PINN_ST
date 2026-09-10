from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pytest

from cascade_pinn.mechanisms.m_core_v02_output_coordinates import (
    APPLICABLE,
    DEGENERATE,
    DENOMINATOR_FLOOR,
    EXOGENOUS_EFFECTIVE_MOVEMENT_CAPACITY_DEFINITION,
    EXTERNAL_BLOCK_ORDER,
    GRID_ORDER,
    HORIZON_ORDER,
    LINK_ORDER,
    M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH,
    M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256,
    MOVEMENT_BLOCK_ORDER,
    MOVEMENT_ORDER,
    MOVEMENT_REFERENCE_SCALES,
    S_JAM,
    STRUCTURAL_NOT_APPLICABLE,
    VEHICLE_CLASS_ORDER,
    CoordinateDisposition,
    CoordinateExtraction,
    DirectionalRatio,
    HomogeneousCoordinateBlock,
    MCoreV02CoordinateConfigurationError,
    MCoreV02CoordinateContract,
    MCoreV02CoordinateValidationError,
    aggregate_density_to_g0,
    aggregate_storage_to_g0,
    build_scenario_active_sets,
    capacity_h4_rms_factor,
    capacity_input_norm,
    capacity_loss_profile,
    capacity_raw_integral,
    classify_scenario_dose,
    coordinate_applicability,
    extract_external_queue_cumulative_flow,
    extract_movement_demand_capacity_flow,
    extract_normalized_density,
    extract_remaining_storage,
    horizon_boundary_times,
    load_m_core_v02_coordinate_contract,
    make_homogeneous_coordinate_block,
    movement_indices_for_roads,
    pair_coordinate_extractions,
    paired_coordinate_response_norm,
    scheduled_capacity_directional_ratio,
    trapezoid_time_weights,
)


def _is_bytes_backed(array: np.ndarray) -> bool:
    base: object = array
    while isinstance(base, np.ndarray):
        base = base.base
    return type(base) is bytes


def _projection(
    *,
    topology: str = "MATCHED_RETURN_OFF",
    family: str = "MOVEMENT_CAPACITY_LOSS",
    anchor: str = "UPSTREAM",
):
    return build_scenario_active_sets(topology, family, anchor)


def _movement_arrays(
    times: np.ndarray,
    *,
    topology: str = "MATCHED_RETURN_OFF",
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    values = np.tile(np.asarray(MOVEMENT_REFERENCE_SCALES, dtype=np.float64), (times.size, 1))
    values[:, 2 if topology == "MATCHED_RETURN_OFF" else 3] = 0.0
    return values.copy(), values.copy(), values.copy()


def _density_response(
    horizon_id: str,
    *,
    amplitude: float = 0.1,
    event_location_id: str = "UPSTREAM",
):
    times = horizon_boundary_times("G0", horizon_id)
    projection = _projection(anchor=event_location_id)
    reference_values = np.zeros((times.size, 5, 4), dtype=np.float64)
    perturbed_values = reference_values.copy()
    perturbed_values[:, LINK_ORDER.index("SOURCE"), :] = amplitude
    reference = extract_normalized_density(
        reference_values,
        times,
        solver_grid_id="G0",
        horizon_id=horizon_id,
        projection=projection,
        active_set_id="ALL_ROAD_CELLS",
    )
    perturbed = extract_normalized_density(
        perturbed_values,
        times,
        solver_grid_id="G0",
        horizon_id=horizon_id,
        projection=projection,
        active_set_id="ALL_ROAD_CELLS",
    )
    return pair_coordinate_extractions(
        reference,
        perturbed,
        pairing_id=f"PAIR::TEST::{horizon_id}",
        reference_scenario_id=f"REFERENCE::TEST::{horizon_id}",
        perturbed_scenario_id=f"PERTURBED::TEST::{horizon_id}",
    )


def test_configuration_is_canonical_byte_bound_and_execution_held(tmp_path: Path) -> None:
    raw = M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH.read_bytes()
    decoded = json.loads(raw)
    canonical = (
        json.dumps(
            decoded,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")
    assert raw == canonical
    assert hashlib.sha256(raw).hexdigest() == M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256

    contract = load_m_core_v02_coordinate_contract()
    assert contract.sha256 == M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256
    assert type(contract.document) is type(MappingProxyType({}))
    assert contract.document["execution_authorized"] is False
    assert all(value is False for value in contract.document["claim_boundary"].values())
    assert contract.document["validation_tolerances"] == {
        "absolute_comparison": 1.0e-14,
        "applies_to": (
            "movement_block_vs_positive_union_reference_scale",
            "realized_flow_vs_demand",
            "realized_flow_vs_exogenous_effective_movement_capacity",
            "remaining_storage_selected_and_dormant_lower_envelope",
            "remaining_storage_unselected_road_capacity_upper_envelope",
        ),
        "interpretation": "absolute_tolerance_only_no_relative_tolerance",
    }
    movement_contract = contract.document["coordinates"]["MOVEMENT_DEMAND_CAPACITY_FLOW"]
    assert MOVEMENT_BLOCK_ORDER == (
        "DEMAND",
        "EXOGENOUS_EFFECTIVE_MOVEMENT_CAPACITY",
        "REALIZED_FLOW",
    )
    assert movement_contract["block_order"] == MOVEMENT_BLOCK_ORDER
    assert (
        movement_contract["exogenous_effective_movement_capacity_definition"]
        == EXOGENOUS_EFFECTIVE_MOVEMENT_CAPACITY_DEFINITION
    )
    assert (
        movement_contract["exogenous_effective_movement_capacity_definition_status"]
        == "RUNNER_BINDING_REQUIRED_BEFORE_RESEARCH_EXECUTION"
    )
    assert VEHICLE_CLASS_ORDER == ("AGGREGATE_VEHICLE_CLASS",)
    assert contract.document["coordinates"]["EXTERNAL_QUEUE_CUMULATIVE_FLOW"][
        "coordinate_order"
    ] == {
        "CUMULATIVE_ADMITTED": ("SOURCE:AGGREGATE_VEHICLE_CLASS",),
        "CUMULATIVE_DISCHARGED": (
            "MATCHED_BYPASS:AGGREGATE_VEHICLE_CLASS",
            "PRIMARY_EXIT:AGGREGATE_VEHICLE_CLASS",
        ),
        "EXTERNAL_QUEUE": ("SOURCE:AGGREGATE_VEHICLE_CLASS",),
    }

    altered = tmp_path / "altered.json"
    altered.write_bytes(raw.replace(b'"S_jam":5.0', b'"S_jam":4.0'))
    with pytest.raises(MCoreV02CoordinateConfigurationError, match="SHA-256"):
        load_m_core_v02_coordinate_contract(altered)
    with pytest.raises(TypeError, match="mappingproxy"):
        MCoreV02CoordinateContract(
            M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH,
            M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256,
            decoded,
        )
    with pytest.raises(TypeError, match="deeply frozen"):
        MCoreV02CoordinateContract(
            M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH,
            M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256,
            MappingProxyType(decoded),
        )


@pytest.mark.parametrize(
    ("topology", "anchor", "expected"),
    [
        ("MATCHED_RETURN_OFF", "UPSTREAM", ("SOURCE",)),
        ("MATCHED_RETURN_ON", "UPSTREAM", ("SOURCE",)),
        ("MATCHED_RETURN_OFF", "PRIMARY_EXIT", ("SOURCE", "TRUNK")),
        (
            "MATCHED_RETURN_ON",
            "PRIMARY_EXIT",
            ("SOURCE", "TRUNK", "FEEDBACK_RETURN"),
        ),
        ("MATCHED_RETURN_OFF", "FEEDBACK_RETURN", ()),
        ("MATCHED_RETURN_ON", "FEEDBACK_RETURN", ("SOURCE", "TRUNK")),
        ("MATCHED_RETURN_OFF", "MATCHED_BYPASS", ("SOURCE", "TRUNK")),
        ("MATCHED_RETURN_ON", "MATCHED_BYPASS", ()),
    ],
)
def test_capacity_active_road_truth_table(
    topology: str, anchor: str, expected: tuple[str, ...]
) -> None:
    projection = _projection(topology=topology, anchor=anchor)
    assert projection.roads("UPSTREAM_CAUSAL_CONE_EXCLUDING_DIRECT") == expected
    assert projection.roads("FEEDBACK_LOOP") == ("TRUNK", "FEEDBACK_RETURN")
    assert projection.roads("ALL_ROAD_CELLS") == LINK_ORDER
    expected_direct = {
        "UPSTREAM": "TRUNK",
        "PRIMARY_EXIT": "PRIMARY_EXIT",
        "FEEDBACK_RETURN": "FEEDBACK_RETURN",
        "MATCHED_BYPASS": "MATCHED_BYPASS",
    }[anchor]
    assert projection.roads("DIRECT_EVENT_ROAD") == (expected_direct,)
    is_zero_baseline = (topology, anchor) in {
        ("MATCHED_RETURN_OFF", "FEEDBACK_RETURN"),
        ("MATCHED_RETURN_ON", "MATCHED_BYPASS"),
    }
    assert projection.scenario_status == (
        STRUCTURAL_NOT_APPLICABLE if is_zero_baseline else APPLICABLE
    )


@pytest.mark.parametrize(
    ("topology", "direction", "expected", "direct"),
    [
        ("MATCHED_RETURN_OFF", "UPSTREAM_BUMP", (), "SOURCE"),
        ("MATCHED_RETURN_ON", "UPSTREAM_BUMP", (), "SOURCE"),
        (
            "MATCHED_RETURN_OFF",
            "MASS_PRESERVING_UPSTREAM_SHIFT",
            (),
            "SOURCE",
        ),
        (
            "MATCHED_RETURN_ON",
            "MASS_PRESERVING_UPSTREAM_SHIFT",
            (),
            "SOURCE",
        ),
        (
            "MATCHED_RETURN_OFF",
            "DOWNSTREAM_BUMP",
            ("SOURCE", "TRUNK"),
            "PRIMARY_EXIT",
        ),
        (
            "MATCHED_RETURN_ON",
            "DOWNSTREAM_BUMP",
            ("SOURCE", "TRUNK", "FEEDBACK_RETURN"),
            "PRIMARY_EXIT",
        ),
        (
            "MATCHED_RETURN_OFF",
            "NEAR_SPILLBACK_WAVE_PACKET",
            ("SOURCE",),
            "TRUNK",
        ),
        (
            "MATCHED_RETURN_ON",
            "NEAR_SPILLBACK_WAVE_PACKET",
            ("SOURCE", "FEEDBACK_RETURN"),
            "TRUNK",
        ),
    ],
)
def test_initial_active_sets_are_direction_anchored_even_with_event_context(
    topology: str,
    direction: str,
    expected: tuple[str, ...],
    direct: str,
) -> None:
    projection = _projection(
        topology=topology,
        family="INITIAL_STATE_PERTURBATION",
        anchor=direction,
    )
    assert projection.roads("UPSTREAM_CAUSAL_CONE_EXCLUDING_DIRECT") == expected
    assert projection.roads("DIRECT_EVENT_ROAD") == (direct,)
    assert projection.scenario_status == APPLICABLE


def test_movement_receiving_road_projection_and_structural_na_are_distinct() -> None:
    assert movement_indices_for_roads(("SOURCE",)) == ()
    assert movement_indices_for_roads(("TRUNK",)) == (0, 1)
    assert movement_indices_for_roads(("FEEDBACK_RETURN",)) == (2,)
    assert movement_indices_for_roads(("MATCHED_BYPASS",)) == (3,)
    assert movement_indices_for_roads(("PRIMARY_EXIT",)) == (4,)

    upstream = _projection()
    movement_na = coordinate_applicability(
        upstream,
        "MOVEMENT_DEMAND_CAPACITY_FLOW",
        "UPSTREAM_CAUSAL_CONE_EXCLUDING_DIRECT",
    )
    external_na = coordinate_applicability(
        upstream, "EXTERNAL_QUEUE_CUMULATIVE_FLOW", "DIRECT_EVENT_ROAD"
    )
    assert movement_na.status == STRUCTURAL_NOT_APPLICABLE
    assert external_na.status == STRUCTURAL_NOT_APPLICABLE
    assert (
        coordinate_applicability(
            upstream,
            "EXTERNAL_QUEUE_CUMULATIVE_FLOW",
            "ALL_ROAD_CELLS",
        ).status
        == APPLICABLE
    )

    extraction = extract_external_queue_cumulative_flow(
        None,
        None,
        None,
        None,
        solver_grid_id="G0",
        horizon_id="H1",
        projection=upstream,
        active_set_id="DIRECT_EVENT_ROAD",
    )
    assert extraction.disposition.status == STRUCTURAL_NOT_APPLICABLE
    assert extraction.block is extraction.composite is None


def test_horizon_boundaries_counts_endpoints_and_trapezoid_half_weights() -> None:
    expected_counts = {
        "G0": (11, 21, 41, 81),
        "G1": (21, 41, 81, 161),
        "G2": (41, 81, 161, 321),
        "G3": (81, 161, 321, 641),
    }
    expected_stops = {"H1": 3.0, "H2": 4.0, "H4": 6.0, "H8": 10.0}
    for grid in GRID_ORDER:
        for horizon, count in zip(HORIZON_ORDER, expected_counts[grid], strict=True):
            times = horizon_boundary_times(grid, horizon)
            assert times.shape == (count,)
            assert times[0] == 2.0
            assert times[-1] == expected_stops[horizon]
            assert not times.flags.writeable and _is_bytes_backed(times)
            weights = trapezoid_time_weights(times)
            assert weights[0] == pytest.approx(weights[1] / 2.0)
            assert weights[-1] == pytest.approx(weights[-2] / 2.0)
            assert np.sum(weights) == pytest.approx(times[-1] - times[0])


@pytest.mark.parametrize("grid", GRID_ORDER)
def test_fine_to_g0_density_and_storage_are_conservative(grid: str) -> None:
    factor = {"G0": 1, "G1": 2, "G2": 4, "G3": 8}[grid]
    native_cells = 4 * factor
    density = (
        np.arange(2 * 5 * native_cells, dtype=np.float64).reshape(2, 5, native_cells) % 17.0
    ) / 20.0
    aggregated_density = aggregate_density_to_g0(density, grid)
    native_mass = np.sum(density, axis=(1, 2)) * (0.25 / factor)
    g0_mass = np.sum(aggregated_density, axis=(1, 2)) * 0.25
    assert np.allclose(native_mass, g0_mass, rtol=0.0, atol=2.0e-15)

    storage = np.ascontiguousarray((1.0 - density) * (0.25 / factor))
    aggregated_storage = aggregate_storage_to_g0(storage, grid)
    assert np.allclose(
        np.sum(storage, axis=(1, 2)),
        np.sum(aggregated_storage, axis=(1, 2)),
        rtol=0.0,
        atol=2.0e-15,
    )
    assert not aggregated_density.flags.writeable and _is_bytes_backed(aggregated_density)
    assert not aggregated_storage.flags.writeable and _is_bytes_backed(aggregated_storage)


def test_density_and_storage_layouts_use_common_twenty_cells_without_second_dx() -> None:
    times = horizon_boundary_times("G0", "H1")
    density = np.full((times.size, 5, 4), 0.2, dtype=np.float64)
    density[:, LINK_ORDER.index("FEEDBACK_RETURN"), :] = 0.0
    projection = _projection()
    density_result = extract_normalized_density(
        density,
        times,
        solver_grid_id="G0",
        horizon_id="H1",
        projection=projection,
        active_set_id="ALL_ROAD_CELLS",
    )
    assert density_result.block is not None
    assert density_result.block.values.shape == (11, 20)
    expected_density = density[0].reshape(20)
    assert np.all(density_result.block.values == expected_density)
    assert np.all(density_result.block.spatial_weights == 0.25)

    storage_result = extract_remaining_storage(
        density,
        times,
        solver_grid_id="G0",
        horizon_id="H1",
        projection=projection,
        active_set_id="ALL_ROAD_CELLS",
    )
    assert storage_result.block is not None
    expected_storage = ((1.0 - density[0]) * 0.25 / S_JAM).reshape(20)
    np.testing.assert_allclose(
        storage_result.block.values,
        np.tile(expected_storage, (times.size, 1)),
        rtol=0.0,
        atol=0.0,
    )
    assert np.all(storage_result.block.spatial_weights == 1.0)
    assert storage_result.total_remaining_storage is not None
    assert np.all(storage_result.total_remaining_storage == pytest.approx(4.2))

    ordered_cell_values = np.arange(20, dtype=np.float64).reshape(5, 4) / 20.0
    ordered_cell_values[LINK_ORDER.index("FEEDBACK_RETURN"), :] = 0.0
    ordered_density = np.repeat(ordered_cell_values[np.newaxis, :, :], times.size, axis=0)
    ordered_result = extract_normalized_density(
        ordered_density,
        times,
        solver_grid_id="G0",
        horizon_id="H1",
        projection=projection,
        active_set_id="ALL_ROAD_CELLS",
    )
    assert ordered_result.block is not None
    assert np.array_equal(ordered_result.block.values[0], ordered_cell_values.reshape(20))


def test_movement_layout_requires_n_plus_one_boundaries_and_keeps_dormant_scales() -> None:
    times = horizon_boundary_times("G0", "H1")
    demand, capacity, flow = _movement_arrays(times)
    demand[:, 1:3] = 0.0
    capacity[:, 1:3] = 0.0
    flow[:, 1:3] = 0.0
    result = extract_movement_demand_capacity_flow(
        demand,
        capacity,
        flow,
        times,
        solver_grid_id="G0",
        horizon_id="H1",
        projection=_projection(),
        active_set_id="ALL_ROAD_CELLS",
    )
    assert result.composite is not None
    assert tuple(block.block_id for block in result.composite.blocks) == MOVEMENT_BLOCK_ORDER
    for block in result.composite.blocks:
        assert tuple(block.reference_scales) == MOVEMENT_REFERENCE_SCALES
        assert np.all(block.reference_scales > 0.0)
        assert np.all(block.values[:, 1:3] == 0.0)
        assert not np.any(np.signbit(block.values[:, 1:3]))
        assert np.sum(block.spatial_weights) == pytest.approx(1.0)
        assert not block.values.flags.writeable and _is_bytes_backed(block.values)

    with pytest.raises(MCoreV02CoordinateValidationError, match=r"N\+1"):
        extract_movement_demand_capacity_flow(
            demand[:-1],
            capacity[:-1],
            flow[:-1],
            times,
            solver_grid_id="G0",
            horizon_id="H1",
            projection=_projection(),
            active_set_id="ALL_ROAD_CELLS",
        )
    with pytest.raises(MCoreV02CoordinateValidationError, match="final boundary"):
        extract_movement_demand_capacity_flow(
            demand[:-1],
            capacity[:-1],
            flow[:-1],
            np.ascontiguousarray(times[:-1]),
            solver_grid_id="G0",
            horizon_id="H1",
            projection=_projection(),
            active_set_id="ALL_ROAD_CELLS",
        )


def test_movement_identity_reorder_and_hostile_exact_types_fail_closed() -> None:
    times = horizon_boundary_times("G0", "H1")
    demand, capacity, flow = _movement_arrays(times)
    reordered = (MOVEMENT_ORDER[1], MOVEMENT_ORDER[0], *MOVEMENT_ORDER[2:])
    with pytest.raises(MCoreV02CoordinateValidationError, match="order drifted"):
        extract_movement_demand_capacity_flow(
            demand,
            capacity,
            flow,
            times,
            solver_grid_id="G0",
            horizon_id="H1",
            projection=_projection(),
            active_set_id="ALL_ROAD_CELLS",
            movement_order=reordered,
        )
    with pytest.raises(TypeError, match="exact float64 array"):
        extract_movement_demand_capacity_flow(
            np.asarray(demand, dtype=object),
            capacity,
            flow,
            times,
            solver_grid_id="G0",
            horizon_id="H1",
            projection=_projection(),
            active_set_id="ALL_ROAD_CELLS",
        )
    negative_zero = demand.copy()
    negative_zero[0, 0] = -0.0
    with pytest.raises(ValueError, match="canonical positive zero"):
        extract_movement_demand_capacity_flow(
            negative_zero,
            capacity,
            flow,
            times,
            solver_grid_id="G0",
            horizon_id="H1",
            projection=_projection(),
            active_set_id="ALL_ROAD_CELLS",
        )

    class StringSubclass(str):
        pass

    with pytest.raises(TypeError, match="exact string"):
        build_scenario_active_sets(
            StringSubclass("MATCHED_RETURN_OFF"),
            "MOVEMENT_CAPACITY_LOSS",
            "UPSTREAM",
        )


@pytest.mark.parametrize(
    ("topology", "dormant_index"),
    (("MATCHED_RETURN_OFF", 2), ("MATCHED_RETURN_ON", 3)),
)
def test_movement_dormant_columns_and_flow_bounds_fail_closed(
    topology: str,
    dormant_index: int,
) -> None:
    times = horizon_boundary_times("G0", "H1")
    projection = _projection(topology=topology)
    demand, capacity, flow = _movement_arrays(times, topology=topology)
    demand[:, dormant_index] = 0.01
    with pytest.raises(MCoreV02CoordinateValidationError, match="dormant"):
        extract_movement_demand_capacity_flow(
            demand,
            capacity,
            flow,
            times,
            solver_grid_id="G0",
            horizon_id="H1",
            projection=projection,
            active_set_id="ALL_ROAD_CELLS",
        )

    zeros = np.zeros_like(demand)
    impossible_flow = zeros.copy()
    impossible_flow[:, 0] = 0.1
    with pytest.raises(MCoreV02CoordinateValidationError, match="exceeds demand"):
        extract_movement_demand_capacity_flow(
            zeros,
            zeros.copy(),
            impossible_flow,
            times,
            solver_grid_id="G0",
            horizon_id="H1",
            projection=projection,
            active_set_id="ALL_ROAD_CELLS",
        )

    (
        capacity_only_violation_demand,
        capacity_only_violation_capacity,
        capacity_only_violation_flow,
    ) = _movement_arrays(times, topology=topology)
    capacity_only_violation_demand[:, 0] = 0.3
    capacity_only_violation_capacity[:, 0] = 0.1
    capacity_only_violation_flow[:, 0] = 0.2
    assert np.all(capacity_only_violation_flow[:, 0] <= capacity_only_violation_demand[:, 0])
    with pytest.raises(
        MCoreV02CoordinateValidationError,
        match="exceeds demand or exogenous effective movement capacity",
    ):
        extract_movement_demand_capacity_flow(
            capacity_only_violation_demand,
            capacity_only_violation_capacity,
            capacity_only_violation_flow,
            times,
            solver_grid_id="G0",
            horizon_id="H1",
            projection=projection,
            active_set_id="ALL_ROAD_CELLS",
        )


def test_identical_raw_trajectories_have_zero_paired_response_and_wrong_pair_fails() -> None:
    times = horizon_boundary_times("G0", "H1")
    values = np.zeros((times.size, 5, 4), dtype=np.float64)
    off_projection = _projection()
    reference = extract_normalized_density(
        values,
        times,
        solver_grid_id="G0",
        horizon_id="H1",
        projection=off_projection,
        active_set_id="ALL_ROAD_CELLS",
    )
    identical = extract_normalized_density(
        values.copy(),
        times,
        solver_grid_id="G0",
        horizon_id="H1",
        projection=off_projection,
        active_set_id="ALL_ROAD_CELLS",
    )
    response = pair_coordinate_extractions(
        reference,
        identical,
        pairing_id="PAIR::TEST::ZERO",
        reference_scenario_id="REFERENCE::TEST::ZERO",
        perturbed_scenario_id="PERTURBED::TEST::ZERO",
    )
    for norm in ("L1", "L2", "LINFINITY"):
        assert paired_coordinate_response_norm(response, norm) == 0.0
    assert response.block is not None
    assert response.block.trajectory_role == "PAIRED_RESPONSE"
    assert not np.any(np.signbit(response.block.values))
    with pytest.raises(TypeError, match="PairedCoordinateResponse"):
        paired_coordinate_response_norm(reference.block, "L2")

    on_projection = _projection(topology="MATCHED_RETURN_ON")
    wrong_topology = extract_normalized_density(
        values.copy(),
        times,
        solver_grid_id="G0",
        horizon_id="H1",
        projection=on_projection,
        active_set_id="ALL_ROAD_CELLS",
    )
    with pytest.raises(MCoreV02CoordinateValidationError, match="projection"):
        pair_coordinate_extractions(
            reference,
            wrong_topology,
            pairing_id="PAIR::TEST::WRONG",
            reference_scenario_id="REFERENCE::TEST::WRONG",
            perturbed_scenario_id="PERTURBED::TEST::WRONG",
        )


def test_direct_disposition_and_coordinate_layout_forgery_fail_closed() -> None:
    projection = _projection()
    with pytest.raises(MCoreV02CoordinateValidationError, match="not derived"):
        CoordinateDisposition(
            "EXTERNAL_QUEUE_CUMULATIVE_FLOW",
            "ALL_ROAD_CELLS",
            STRUCTURAL_NOT_APPLICABLE,
            "external boundary coordinates have no local road-support projection",
            projection,
        )

    times = horizon_boundary_times("G0", "H1")
    density_disposition = coordinate_applicability(
        projection,
        "NORMALIZED_DENSITY",
        "ALL_ROAD_CELLS",
    )
    forged_density = make_homogeneous_coordinate_block(
        "NORMALIZED_DENSITY",
        times,
        np.zeros((times.size, 1), dtype=np.float64),
        np.asarray([99.0], dtype=np.float64),
        np.asarray([7.0], dtype=np.float64),
    )
    with pytest.raises(MCoreV02CoordinateValidationError, match="count drifted"):
        CoordinateExtraction(density_disposition, block=forged_density)

    storage_disposition = coordinate_applicability(
        projection,
        "REMAINING_STORAGE",
        "DIRECT_EVENT_ROAD",
    )
    storage = make_homogeneous_coordinate_block(
        "REMAINING_STORAGE",
        times,
        np.full((times.size, 4), 0.05, dtype=np.float64),
        np.ones(4, dtype=np.float64),
        np.ones(4, dtype=np.float64),
    )
    with pytest.raises(MCoreV02CoordinateValidationError, match="must retain total"):
        CoordinateExtraction(storage_disposition, block=storage)

    empty_storage = make_homogeneous_coordinate_block(
        "REMAINING_STORAGE",
        times,
        np.zeros((times.size, 4), dtype=np.float64),
        np.ones(4, dtype=np.float64),
        np.ones(4, dtype=np.float64),
    )
    impossible_low_total = np.frombuffer(
        np.zeros(times.size, dtype=np.float64).tobytes(), dtype=np.float64
    )
    with pytest.raises(MCoreV02CoordinateValidationError, match="dormant-road minimum"):
        CoordinateExtraction(
            storage_disposition,
            block=empty_storage,
            total_remaining_storage=impossible_low_total,
        )
    impossible_high_total = np.frombuffer(
        np.full(times.size, S_JAM, dtype=np.float64).tobytes(), dtype=np.float64
    )
    with pytest.raises(MCoreV02CoordinateValidationError, match="unselected-road capacity"):
        CoordinateExtraction(
            storage_disposition,
            block=empty_storage,
            total_remaining_storage=impossible_high_total,
        )

    class StringSubclass(str):
        pass

    with pytest.raises(TypeError, match="exact string"):
        DirectionalRatio(
            APPLICABLE,
            1.0,
            1.0,
            1.0,
            StringSubclass("H4"),
            "numeric ratio uses the fixed H4 input denominator",
        )


def test_external_coordinate_has_three_global_blocks_and_fixed_sink_weights() -> None:
    times = horizon_boundary_times("G0", "H1")
    queue = np.full((times.size, 1), S_JAM, dtype=np.float64)
    admitted = np.zeros((times.size, 1), dtype=np.float64)
    discharged = np.zeros((times.size, 2), dtype=np.float64)
    result = extract_external_queue_cumulative_flow(
        queue,
        admitted,
        discharged,
        times,
        solver_grid_id="G0",
        horizon_id="H1",
        projection=_projection(),
        active_set_id="ALL_ROAD_CELLS",
    )
    assert result.composite is not None
    assert tuple(block.block_id for block in result.composite.blocks) == EXTERNAL_BLOCK_ORDER
    assert tuple(result.composite.blocks[2].spatial_weights) == (0.5, 0.5)
    for block in result.composite.blocks:
        assert np.all(block.reference_scales == S_JAM)
    baseline = extract_external_queue_cumulative_flow(
        np.zeros_like(queue),
        admitted,
        discharged,
        times,
        solver_grid_id="G0",
        horizon_id="H1",
        projection=_projection(),
        active_set_id="ALL_ROAD_CELLS",
    )
    response = pair_coordinate_extractions(
        baseline,
        result,
        pairing_id="PAIR::TEST::EXTERNAL",
        reference_scenario_id="REFERENCE::TEST::EXTERNAL",
        perturbed_scenario_id="PERTURBED::TEST::EXTERNAL",
    )
    assert paired_coordinate_response_norm(response, "L1") == pytest.approx(1.0 / 3.0)
    assert paired_coordinate_response_norm(response, "L2") == pytest.approx(1.0 / math.sqrt(3.0))
    assert paired_coordinate_response_norm(response, "LINFINITY") == pytest.approx(1.0)

    nonmonotone = np.linspace(0.0, 1.0, times.size, dtype=np.float64).reshape(-1, 1)
    nonmonotone[-1, 0] = 0.0
    with pytest.raises(ValueError, match="nondecreasing"):
        extract_external_queue_cumulative_flow(
            queue,
            nonmonotone,
            discharged,
            times,
            solver_grid_id="G0",
            horizon_id="H1",
            projection=_projection(),
            active_set_id="ALL_ROAD_CELLS",
        )

    bad_origin = np.ones_like(admitted)
    with pytest.raises(MCoreV02CoordinateValidationError, match="event-onset"):
        extract_external_queue_cumulative_flow(
            queue,
            bad_origin,
            discharged,
            times,
            solver_grid_id="G0",
            horizon_id="H1",
            projection=_projection(),
            active_set_id="ALL_ROAD_CELLS",
        )

    on_discharge = discharged.copy()
    on_discharge[:, 0] = np.linspace(0.0, 1.0, times.size, dtype=np.float64)
    with pytest.raises(MCoreV02CoordinateValidationError, match="matched-bypass"):
        extract_external_queue_cumulative_flow(
            queue,
            admitted,
            on_discharge,
            times,
            solver_grid_id="G0",
            horizon_id="H1",
            projection=_projection(topology="MATCHED_RETURN_ON"),
            active_set_id="ALL_ROAD_CELLS",
        )


def test_equal_block_composite_norms_do_not_flatten_heterogeneous_coordinates() -> None:
    times = horizon_boundary_times("G0", "H1")
    projection = _projection(anchor="PRIMARY_EXIT")
    zero = np.zeros((times.size, len(MOVEMENT_ORDER)), dtype=np.float64)
    reference = extract_movement_demand_capacity_flow(
        zero,
        zero.copy(),
        zero.copy(),
        times,
        solver_grid_id="G0",
        horizon_id="H1",
        projection=projection,
        active_set_id="DIRECT_EVENT_ROAD",
    )
    one = zero.copy()
    one[:, 4] = MOVEMENT_REFERENCE_SCALES[4]
    demand_only = extract_movement_demand_capacity_flow(
        one,
        zero.copy(),
        zero.copy(),
        times,
        solver_grid_id="G0",
        horizon_id="H1",
        projection=projection,
        active_set_id="DIRECT_EVENT_ROAD",
    )
    single = pair_coordinate_extractions(
        reference,
        demand_only,
        pairing_id="PAIR::TEST::BLOCKS",
        reference_scenario_id="REFERENCE::TEST::BLOCKS",
        perturbed_scenario_id="PERTURBED::TEST::DEMAND",
    )
    assert paired_coordinate_response_norm(single, "L1") == pytest.approx(1.0 / 3.0)
    assert paired_coordinate_response_norm(single, "L2") == pytest.approx(1.0 / math.sqrt(3.0))
    assert paired_coordinate_response_norm(single, "LINFINITY") == pytest.approx(1.0)

    all_values = extract_movement_demand_capacity_flow(
        one,
        one.copy(),
        one.copy(),
        times,
        solver_grid_id="G0",
        horizon_id="H1",
        projection=projection,
        active_set_id="DIRECT_EVENT_ROAD",
    )
    all_three = pair_coordinate_extractions(
        reference,
        all_values,
        pairing_id="PAIR::TEST::BLOCKS",
        reference_scenario_id="REFERENCE::TEST::BLOCKS",
        perturbed_scenario_id="PERTURBED::TEST::ALL",
    )
    for norm in ("L1", "L2", "LINFINITY"):
        assert paired_coordinate_response_norm(all_three, norm) == pytest.approx(1.0)
    with pytest.raises(TypeError, match="PairedCoordinateResponse"):
        paired_coordinate_response_norm(np.ones(3, dtype=np.float64), "L2")


def test_homogeneous_block_direct_writable_arrays_and_nonfinite_values_fail() -> None:
    times = np.asarray([2.0, 3.0], dtype=np.float64)
    values = np.ones((2, 1), dtype=np.float64)
    scales = np.ones(1, dtype=np.float64)
    weights = np.ones(1, dtype=np.float64)
    with pytest.raises(TypeError, match="read-only"):
        HomogeneousCoordinateBlock("DEMAND", times, values, scales, weights)
    bad = values.copy()
    bad[0, 0] = np.nan
    with pytest.raises(ValueError, match="finite"):
        make_homogeneous_coordinate_block("DEMAND", times, bad, scales, weights)


def test_capacity_profiles_are_right_continuous_and_have_exact_analytic_measures() -> None:
    times = np.asarray([1.9, 2.0, 3.999, 4.0, 4.5, 5.0, 6.0, 8.0], dtype=np.float64)
    abrupt = capacity_loss_profile(0.2, "ABRUPT", times)
    short = capacity_loss_profile(0.2, "SHORT_LINEAR", times)
    long = capacity_loss_profile(0.2, "LONG_LINEAR", times)
    assert tuple(abrupt) == pytest.approx((0.0, 0.2, 0.2, 0.0, 0.0, 0.0, 0.0, 0.0))
    assert tuple(short) == pytest.approx((0.0, 0.2, 0.2, 0.2, 0.1, 0.0, 0.0, 0.0))
    assert tuple(long) == pytest.approx((0.0, 0.2, 0.2, 0.2, 0.175, 0.15, 0.1, 0.0))
    assert capacity_h4_rms_factor("ABRUPT") == pytest.approx(math.sqrt(1.0 / 2.0))
    assert capacity_h4_rms_factor("SHORT_LINEAR") == pytest.approx(math.sqrt(7.0 / 12.0))
    assert capacity_h4_rms_factor("LONG_LINEAR") == pytest.approx(math.sqrt(19.0 / 24.0))
    for recovery, factor in (("ABRUPT", 2.0), ("SHORT_LINEAR", 2.5), ("LONG_LINEAR", 4.0)):
        assert capacity_raw_integral(0.2, recovery, "PRIMARY_EXIT") == pytest.approx(
            0.25 * 0.2 * factor
        )
    assert capacity_input_norm(0.2, "LONG_LINEAR", "PRIMARY_EXIT", "L2") == pytest.approx(
        0.25 * 0.2 * math.sqrt(19.0 / 24.0)
    )


def test_all_output_horizons_use_h4_denominator_and_zero_is_nonnumeric_degenerate() -> None:
    denominators = []
    for horizon in HORIZON_ORDER:
        result = scheduled_capacity_directional_ratio(
            _density_response(horizon, event_location_id="PRIMARY_EXIT"),
            projection=_projection(anchor="PRIMARY_EXIT"),
            epsilon=0.2,
            recovery_id="SHORT_LINEAR",
            event_location_id="PRIMARY_EXIT",
            norm_id="L2",
            output_horizon_id=horizon,
        )
        assert result.status == APPLICABLE
        assert result.input_horizon_id == "H4"
        denominators.append(result.denominator)
    assert len(set(denominators)) == 1

    zero = scheduled_capacity_directional_ratio(
        None,
        projection=_projection(),
        epsilon=0.0,
        recovery_id="ABRUPT",
        event_location_id="UPSTREAM",
        norm_id="L2",
        output_horizon_id="H8",
    )
    assert zero.status == DEGENERATE
    assert zero.value is None
    assert zero.denominator == 0.0
    with pytest.raises(MCoreV02CoordinateValidationError, match="output horizon"):
        scheduled_capacity_directional_ratio(
            _density_response("H1", amplitude=0.0),
            projection=_projection(),
            epsilon=0.0,
            recovery_id="ABRUPT",
            event_location_id="UPSTREAM",
            norm_id="L2",
            output_horizon_id="H8",
        )
    with pytest.raises(MCoreV02CoordinateValidationError, match="elementwise exact zero"):
        scheduled_capacity_directional_ratio(
            _density_response("H1", amplitude=float(np.nextafter(0.0, 1.0))),
            projection=_projection(),
            epsilon=0.0,
            recovery_id="ABRUPT",
            event_location_id="UPSTREAM",
            norm_id="L1",
            output_horizon_id="H1",
        )
    near_zero = scheduled_capacity_directional_ratio(
        _density_response("H1"),
        projection=_projection(),
        epsilon=DENOMINATOR_FLOOR,
        recovery_id="ABRUPT",
        event_location_id="UPSTREAM",
        norm_id="L2",
        output_horizon_id="H1",
    )
    assert near_zero.status == DEGENERATE and near_zero.value is None

    structural = scheduled_capacity_directional_ratio(
        None,
        projection=_projection(topology="MATCHED_RETURN_OFF", anchor="FEEDBACK_RETURN"),
        epsilon=0.2,
        recovery_id="ABRUPT",
        event_location_id="FEEDBACK_RETURN",
        norm_id="L2",
        output_horizon_id="H1",
    )
    assert structural.status == STRUCTURAL_NOT_APPLICABLE
    assert structural.value is structural.denominator is None


def test_negative_zero_bool_reorders_and_nonfinite_inputs_fail_closed() -> None:
    with pytest.raises(TypeError, match="exact float"):
        capacity_input_norm(True, "ABRUPT", "UPSTREAM", "L2")
    with pytest.raises(ValueError, match="canonical positive zero"):
        capacity_input_norm(-0.0, "ABRUPT", "UPSTREAM", "L2")
    with pytest.raises(ValueError, match="finite"):
        capacity_loss_profile(float("inf"), "ABRUPT", np.asarray([2.0, 3.0]))

    times = horizon_boundary_times("G0", "H1")
    density = np.zeros((times.size, 5, 4), dtype=np.float64)
    density[0, 0, 0] = -0.0
    with pytest.raises(ValueError, match="canonical positive zero"):
        extract_normalized_density(
            density,
            times,
            solver_grid_id="G0",
            horizon_id="H1",
            projection=_projection(),
            active_set_id="ALL_ROAD_CELLS",
        )
    reordered_links = (LINK_ORDER[1], LINK_ORDER[0], *LINK_ORDER[2:])
    with pytest.raises(MCoreV02CoordinateValidationError, match="order drifted"):
        extract_normalized_density(
            np.zeros((times.size, 5, 4), dtype=np.float64),
            times,
            solver_grid_id="G0",
            horizon_id="H1",
            projection=_projection(),
            active_set_id="ALL_ROAD_CELLS",
            link_order=reordered_links,
        )


def test_zero_dose_precedes_positive_dose_structural_scenario_classification() -> None:
    inactive = _projection(topology="MATCHED_RETURN_OFF", anchor="FEEDBACK_RETURN")
    assert inactive.scenario_status == STRUCTURAL_NOT_APPLICABLE
    assert classify_scenario_dose(inactive, 0.0) == DEGENERATE
    assert classify_scenario_dose(inactive, 0.2) == STRUCTURAL_NOT_APPLICABLE
    zero_ratio = scheduled_capacity_directional_ratio(
        None,
        projection=inactive,
        epsilon=0.0,
        recovery_id="ABRUPT",
        event_location_id="FEEDBACK_RETURN",
        norm_id="L2",
        output_horizon_id="H1",
    )
    assert zero_ratio.status == DEGENERATE
    assert zero_ratio.numerator == zero_ratio.denominator == 0.0
    assert (
        coordinate_applicability(inactive, "NORMALIZED_DENSITY", "ALL_ROAD_CELLS").status
        == APPLICABLE
    )
    assert (
        coordinate_applicability(
            inactive,
            "NORMALIZED_DENSITY",
            "UPSTREAM_CAUSAL_CONE_EXCLUDING_DIRECT",
        ).status
        == STRUCTURAL_NOT_APPLICABLE
    )

    structural_reference = extract_normalized_density(
        None,
        None,
        solver_grid_id="G0",
        horizon_id="H1",
        projection=inactive,
        active_set_id="UPSTREAM_CAUSAL_CONE_EXCLUDING_DIRECT",
    )
    structural_response = pair_coordinate_extractions(
        structural_reference,
        structural_reference,
        pairing_id="PAIR::TEST::STRUCTURAL",
        reference_scenario_id="REFERENCE::TEST::STRUCTURAL",
        perturbed_scenario_id="PERTURBED::TEST::STRUCTURAL",
    )
    with pytest.raises(ValueError, match="unknown norm_id"):
        paired_coordinate_response_norm(structural_response, "BOGUS")
    with pytest.raises(TypeError, match="exact string"):
        paired_coordinate_response_norm(structural_response, True)

    object.__setattr__(inactive, "scenario_status", APPLICABLE)
    with pytest.raises(MCoreV02CoordinateValidationError, match="status drifted"):
        coordinate_applicability(inactive, "NORMALIZED_DENSITY", "ALL_ROAD_CELLS")


def test_weighted_block_norm_uses_trapezoid_boundary_values() -> None:
    times = horizon_boundary_times("G0", "H1")
    projection = _projection()
    reference_values = np.zeros((times.size, 5, 4), dtype=np.float64)
    perturbed_values = reference_values.copy()
    perturbed_values[5, 1, 0] = 1.0
    reference = extract_normalized_density(
        reference_values,
        times,
        solver_grid_id="G0",
        horizon_id="H1",
        projection=projection,
        active_set_id="DIRECT_EVENT_ROAD",
    )
    perturbed = extract_normalized_density(
        perturbed_values,
        times,
        solver_grid_id="G0",
        horizon_id="H1",
        projection=projection,
        active_set_id="DIRECT_EVENT_ROAD",
    )
    response = pair_coordinate_extractions(
        reference,
        perturbed,
        pairing_id="PAIR::TEST::TRAPEZOID",
        reference_scenario_id="REFERENCE::TEST::TRAPEZOID",
        perturbed_scenario_id="PERTURBED::TEST::TRAPEZOID",
    )
    assert paired_coordinate_response_norm(response, "L1") == pytest.approx(0.025)
    assert paired_coordinate_response_norm(response, "L2") == pytest.approx(math.sqrt(0.025))
    assert paired_coordinate_response_norm(response, "LINFINITY") == pytest.approx(1.0)
