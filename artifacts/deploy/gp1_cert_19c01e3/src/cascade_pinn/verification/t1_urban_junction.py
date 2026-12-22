"""T1 urban-junction candidate-evidence checks.

The builders in this module return JSON-safe software metrics.  They exercise
an algorithmically separate LP oracle, mutual-restriction partial FIFO,
conflict-safe signal transitions, and synchronous cyclic CTM dynamics.  They
do not constitute independent-human replication or a scientific Gate result.
"""

from __future__ import annotations

import hashlib
import inspect
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import scipy

from cascade_pinn.physics import (
    DAGNetworkCTM,
    NetworkJunction,
    NetworkLink,
    SignalConfiguration,
    SignalControllerState,
    SignalPhase,
    SynchronousNetworkCTM,
    TriangularFundamentalDiagram,
    compose_capacity_factors,
    general_full_fifo_junction,
    mutual_restriction_partial_fifo_junction,
)
from cascade_pinn.physics.signals import _grid_time_interval
from cascade_pinn.reference.weighted_leximin import (
    HIGHS_DUAL_FEASIBILITY_TOLERANCE,
    HIGHS_PRIMAL_FEASIBILITY_TOLERANCE,
    ORACLE_COMPARISON_TOLERANCE,
    ORACLE_FORCED_FLOW_TOLERANCE,
    ORACLE_FREE_FLOW_TOLERANCE,
    ORACLE_LEVEL_RELAXATION,
    ORACLE_SOLVER_METHOD,
    weighted_leximin_full_fifo_oracle,
)
from cascade_pinn.verification.contract_consistency import (
    URBAN_JUNCTION_CONTRACT_PATH,
    audit_contract_scalars,
)
from cascade_pinn.verification.source_independence import (
    audit_source_dependencies,
)


ORACLE_RANDOM_SEED = 926_081
ORACLE_RANDOM_TRIALS = 1_000
ORACLE_MINIMUM_RANDOM_TRIALS = 1_000
STRICT_EVENT_ORDERING_ULP_OFFSETS = (-65, -63, -8, -1, 0, 1, 8, 63, 65)
STRICT_EVENT_ORDERING_ULP_OFFSETS_CSV = "-65,-63,-8,-1,0,1,8,63,65"
ORACLE_FROZEN_INPUT_MANIFEST_SHA256 = (
    "75ac32d935d3c58b487d2902287d19e8fe1ba42511bb83493d92e5b7d2cafce5"
)
PARTIAL_FIFO_RANDOM_SEED = 202_608_26
PARTIAL_FIFO_RANDOM_TRIALS = 300
PARTIAL_FIFO_FULL_FIFO_DIFFERENCE_TOLERANCE = 5.0e-10
PARTIAL_FIFO_CONSERVATION_TOLERANCE = 1.0e-12
PARTIAL_FIFO_HARD_FLOW_CONSTRAINT_VIOLATIONS_MAX = 0
PARTIAL_FIFO_FROZEN_INPUT_MANIFEST_SHA256 = (
    "39368c6b00d5b995cdd06918058cc448ffb95b1dd58825613e6544528b536bb6"
)
SIGNAL_GOLDEN_TRAJECTORY_COUNT = 1
SIGNAL_GOLDEN_INTERVAL_COUNT = 6
SIGNAL_FROZEN_FAIL_CLOSED_CASE_COUNT = 8
SIGNAL_DURATION_INTEGER_MULTIPLE_SEMANTICS = (
    "positive_integer_multiple_of_dt_with_2_ulp_tolerance_capped_at_0.125_step"
)
SIGNAL_STATE_REACHABILITY_SEMANTICS = (
    "elapsed_steps_must_not_exceed_step_index_and_step_zero_must_be_initial_"
    "green_without_pending_phase"
)
SIGNAL_EXACT_NEXT_STATE_TIME_GRID_SEMANTICS = (
    "time_bounds_must_exactly_equal_[(k-1)*dt,k*dt]_for_next_state_step_index_"
    "k_with_a_finite_strict_grid"
)
SIGNAL_CONTROLLED_STATE_CONSTRUCTION_SEMANTICS = (
    "state_instances_require_a_payload_bound_internal_witness_issued_only_by_"
    "initial_state_or_step"
)
SIGNAL_RESULT_TRANSITION_WITNESS_SEMANTICS = (
    "step_results_require_a_predecessor_request_witness_and_exact_configuration_"
    "mode_phase_factor_and_next_state_match"
)
SIGNAL_GOLDEN_FROZEN_CASE_CONTRACT_SHA256 = (
    "f0a1f87f6a038125f21b202129db07247fbbd96130e9e2f8c04fedb103884b6c"
)
SIGNAL_CONTRACT_MOVEMENT_ID = (
    "opaque_nonempty_string_in_standalone_golden_trajectory"
)
SIGNAL_CONTRACT_TOPOLOGY_BINDING = (
    "IMPLEMENTED_IN_INTEGRATED_SOFTWARE_MODEL_FALSIFICATION_V8_WITH_"
    "SignalMovement_PAIR_PLUS_node_id"
)
SIGNAL_MOVEMENT_IDENTIFIER_SEMANTICS = "opaque_nonempty_string"
SIGNAL_TOPOLOGY_BINDING = (
    "IMPLEMENTED_IN_SEPARATE_V8_DEVELOPMENT_SCOPE_AWAITING_FORMAL_REPLAY"
)
INTEGRATED_V8_STATUS = "IMPLEMENTED_DEVELOPMENT_AWAITING_FORMAL_REPLAY"
INTEGRATED_V8_SPECIFICATION_PATH = (
    "configs/physics/t1_integrated_falsification_v8.yaml"
)
INTEGRATED_V8_SPECIFICATION_SHA256 = (
    "499de9e682fc337f7a4baa0a9677d3627605e460ba214e1c2b185f809513f126"
)
INTEGRATED_V8_ANALYSIS_CONTRACT_SHA256 = (
    "8a886752d8373579d6bb0f8a0b1311ba40983cb4504e7ab3dd253781f06d5269"
)
INTEGRATED_V8_ARM_MANIFEST_SHA256 = (
    "b91d13520a3be025d9fe87531f83130d7d9d3bd03988195d38e31af12fb3e9a1"
)
INTEGRATED_V8_DEVELOPMENT_REPORT_SHA256 = (
    "b3be14e13a7aa43162185296b71dee31f2ad053c988f1b5052be3d6f91438ed8"
)
INTEGRATED_V8_DEVELOPMENT_REPORT_SHA256_ROLE = (
    "current_development_observation_only_not_formal_freeze_or_"
    "acceptance_anchor"
)
CYCLIC_NETWORK_RANDOM_SEED = 31_415_926
CYCLIC_NETWORK_SCENARIOS = 100
CYCLIC_NETWORK_MINIMUM_SCENARIOS = 100
CYCLIC_NETWORK_STEP_COUNT_MIN = 60
CYCLIC_NETWORK_STEP_COUNT_MAX = 90
CYCLIC_NETWORK_DT = 0.2
CYCLIC_NETWORK_DURATION_MODEL_TIME_MIN = 12.0
CYCLIC_NETWORK_DURATION_MODEL_TIME_MAX = 18.0
CYCLIC_NETWORK_DURATION_UNITS = "model_time_units_not_minutes"
CYCLIC_NETWORK_CALIBRATED_MINUTE_CAMPAIGN = False
CYCLIC_NETWORK_CAMPAIGN_ROLE = "CYCLIC_MASS_CONSERVATION_SMOKE_STRESS_ONLY"
CYCLIC_NETWORK_SHOCK_LOCATION = "diverge_to_sink_movement_capacity"
CYCLIC_NETWORK_SHOCK_SEMANTICS = (
    "schedule_and_control_factor_propagation_only_not_binding_effect"
)
CYCLIC_NETWORK_MINIMUM_ACTIVE_SHOCK_STEPS = 5
CYCLIC_NETWORK_MINIMUM_POST_SHOCK_STEPS = 5
CYCLIC_NETWORK_LINK_ORDER = ("source", "ab", "ba", "sink")
CYCLIC_NETWORK_LINK_ENDPOINTS = (
    ("source", None, "a"),
    ("ab", "a", "b"),
    ("ba", "b", "a"),
    ("sink", "b", None),
)
CYCLIC_NETWORK_FD_FREE_FLOW_SPEED = 1.0
CYCLIC_NETWORK_FD_CONGESTION_WAVE_SPEED = 0.5
CYCLIC_NETWORK_FD_JAM_DENSITY = 1.0
CYCLIC_NETWORK_LINK_LENGTH = 1.0
CYCLIC_NETWORK_LINK_N_CELLS = 4
CYCLIC_NETWORK_NODE_ORDER = ("a", "b")
CYCLIC_NETWORK_NODE_TYPES = ("priority_merge", "full_fifo_diverge")
CYCLIC_NETWORK_MERGE_INCOMING_LINKS = ("source", "ba")
CYCLIC_NETWORK_MERGE_OUTGOING_LINKS = ("ab",)
CYCLIC_NETWORK_MERGE_PRIORITIES = (2.0, 1.0)
CYCLIC_NETWORK_DIVERGE_INCOMING_LINKS = ("ab",)
CYCLIC_NETWORK_DIVERGE_OUTGOING_LINKS = ("ba", "sink")
CYCLIC_NETWORK_DIVERGE_TURNING_RATIOS = (0.25, 0.75)
CYCLIC_NETWORK_SHOCK_NODE_ID = "b"
CYCLIC_NETWORK_SHOCK_MOVEMENT_INDEX = 1
CYCLIC_NETWORK_SHOCK_OUTGOING_LINK = "sink"
CYCLIC_NETWORK_SHOCK_FACTOR_PLACEMENT = "movement_capacity_factors"
CYCLIC_NETWORK_FROZEN_SPEC_SHA256 = (
    "c9ab3d91312ce17cb2848e6a707a16e281f79917415b07863c779dcd9bff690e"
)
CYCLIC_NETWORK_FROZEN_INPUT_MANIFEST_SHA256 = (
    "ba3bb289807c9d60bf6a21751afa824ab399bc595e48f14305d6343923fae7b3"
)
CYCLIC_CONTRACT_OPEN_MASS_LEDGER_RELATIVE_ERROR_MAX = 1.0e-3
CYCLIC_SOFTWARE_MASS_TOLERANCE = 1.0e-12


def _strict_event_ordering_family(offset: int) -> str:
    if offset < 0:
        suffix = f"minus_{abs(offset)}_ulp"
    elif offset > 0:
        suffix = f"plus_{offset}_ulp"
    else:
        suffix = "exact"
    return f"strict_event_ordering_{suffix}"


def _offset_float_by_ulps(value: float, offset: int) -> float:
    target = -np.inf if offset < 0 else np.inf
    shifted = value
    for _ in range(abs(offset)):
        shifted = float(np.nextafter(shifted, target))
    return shifted


def _sparse_turning_matrix(
    rng: np.random.Generator,
    incoming_count: int,
    outgoing_count: int,
) -> np.ndarray:
    ratios = np.zeros((incoming_count, outgoing_count), dtype=np.float64)
    for incoming in range(incoming_count):
        support_size = int(rng.integers(1, outgoing_count + 1))
        support = rng.choice(outgoing_count, size=support_size, replace=False)
        ratios[incoming, support] = rng.dirichlet(np.ones(support_size))
    return ratios


def _normalized_maximum_error(
    left: np.ndarray,
    right: np.ndarray,
    scale: float,
) -> float:
    error = float(np.max(np.abs(left - right)))
    if scale == 0.0:
        return error
    return error / scale


def _update_case_digest(hasher: Any, payload: dict[str, Any]) -> None:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    hasher.update(encoded)
    hasher.update(b"\n")


def weighted_leximin_oracle_check() -> dict[str, Any]:
    """Cross-check full FIFO against 1,000 frozen weighted-leximin LP cases."""

    rng = np.random.default_rng(ORACLE_RANDOM_SEED)
    scales = (1.0e-14, 1.0e-7, 1.0, 1.0e7, 1.0e14)
    case_digest = hashlib.sha256()
    family_counts = {
        "one_to_many": 0,
        "many_to_one": 0,
        "many_to_many": 0,
        "dense_turning": 0,
        "sparse_turning": 0,
        "zero_demand": 0,
        "zero_supply": 0,
        "simultaneous_events": 0,
        "full_closure": 0,
        "flow_scales_1e-14_to_1e14": len(scales),
        "strict_event_ordering_later_nonbinding": 0,
        **{
            _strict_event_ordering_family(offset): 0
            for offset in STRICT_EVENT_ORDERING_ULP_OFFSETS
        },
    }
    maximum_difference = 0.0
    maximum_difference_trial = -1
    maximum_primal_residual = 0.0
    maximum_production_conservation = 0.0
    maximum_lp_solves = 0
    hard_violations = 0

    for trial in range(ORACLE_RANDOM_TRIALS):
        topology = trial % 5
        if topology == 0:
            incoming_count = 1
            outgoing_count = int(rng.integers(2, 5))
            family_counts["one_to_many"] += 1
        elif topology == 1:
            incoming_count = int(rng.integers(2, 6))
            outgoing_count = 1
            family_counts["many_to_one"] += 1
        else:
            incoming_count = int(rng.integers(2, 5))
            outgoing_count = int(rng.integers(2, 5))
            family_counts["many_to_many"] += 1
        scale = scales[trial % len(scales)]
        demands = scale * rng.uniform(0.05, 2.5, size=incoming_count)
        priorities = np.exp(rng.uniform(-3.0, 3.0, size=incoming_count))
        if trial % 2 == 0:
            ratios = rng.dirichlet(np.ones(outgoing_count), size=incoming_count)
            family_counts["dense_turning"] += 1
        else:
            ratios = _sparse_turning_matrix(
                rng,
                incoming_count,
                outgoing_count,
            )
            family_counts["sparse_turning"] += 1
        supplies = scale * rng.uniform(0.05, 3.0, size=outgoing_count)

        if trial % 20 == 0:
            demands[0] = 0.0
            family_counts["zero_demand"] += 1
        if trial % 20 == 1:
            supplies[0] = 0.0
            family_counts["zero_supply"] += 1
        if trial % 40 == 2:
            supplies[:] = 0.0
            family_counts["full_closure"] += 1
        if trial % 40 == 3:
            incoming_count = 2
            outgoing_count = 2
            demands = scale * np.array([2.0, 4.0])
            priorities = np.array([1.0, 3.0])
            ratios = np.eye(2)
            supplies = scale * np.array([0.25, 0.75])
            family_counts["simultaneous_events"] += 1

        nonbinding_trial = (
            ORACLE_RANDOM_TRIALS - len(STRICT_EVENT_ORDERING_ULP_OFFSETS) - 1
        )
        if trial == nonbinding_trial:
            demands = np.array([1.0, 1.0])
            priorities = np.array([1.0, 1.0e-8])
            ratios = np.array(
                [[1.0, 0.0], [1.0e-15, 1.0 - 1.0e-15]]
            )
            supplies = np.array([(1.0 + 1.0e-23) * (1.0 + 1.0e-14), 10.0])
            family_counts["strict_event_ordering_later_nonbinding"] += 1

        ordering_index = trial - (
            ORACLE_RANDOM_TRIALS - len(STRICT_EVENT_ORDERING_ULP_OFFSETS)
        )
        if ordering_index >= 0:
            offset = STRICT_EVENT_ORDERING_ULP_OFFSETS[ordering_index]
            blocker_ratio = 2.0**-20
            low_priority = 2.0**-20
            receiving_rate = 1.0 + blocker_ratio * low_priority
            demands = np.array([1.0, 1.0])
            priorities = np.array([1.0, low_priority])
            ratios = np.array(
                [[1.0, 0.0], [blocker_ratio, 1.0 - blocker_ratio]]
            )
            supplies = np.array(
                [_offset_float_by_ulps(receiving_rate, offset), 10.0]
            )
            family_counts[_strict_event_ordering_family(offset)] += 1

        _update_case_digest(
            case_digest,
            {
                "trial": trial,
                "demands": demands.tolist(),
                "turning_ratios": ratios.tolist(),
                "priorities": priorities.tolist(),
                "supplies": supplies.tolist(),
            },
        )
        try:
            oracle = weighted_leximin_full_fifo_oracle(
                demands, ratios, priorities, supplies
            )
        except Exception as exc:
            raise RuntimeError(f"weighted-leximin oracle failed at trial {trial}") from exc
        production = general_full_fifo_junction(
            demands,
            ratios,
            priorities,
            supplies,
        )
        difference = _normalized_maximum_error(
            production.movement_flows,
            oracle.movement_flows,
            oracle.normalized_flow_scale,
        )
        if difference > maximum_difference:
            maximum_difference = difference
            maximum_difference_trial = trial
        maximum_primal_residual = max(
            maximum_primal_residual,
            oracle.max_normalized_primal_residual,
        )
        maximum_production_conservation = max(
            maximum_production_conservation,
            abs(production.conservation_residual)
            / max(oracle.normalized_flow_scale, np.finfo(np.float64).tiny),
        )
        maximum_lp_solves = max(maximum_lp_solves, oracle.lp_solve_count)
        tolerance = ORACLE_COMPARISON_TOLERANCE * max(
            oracle.normalized_flow_scale,
            np.finfo(np.float64).tiny,
        )
        hard_violations += int(np.count_nonzero(production.incoming_flows < 0.0))
        hard_violations += int(
            np.count_nonzero(production.incoming_flows > demands + tolerance)
        )
        hard_violations += int(
            np.count_nonzero(production.outgoing_flows > supplies + tolerance)
        )

    oracle_path = (
        Path(__file__).resolve().parents[1]
        / "reference"
        / "weighted_leximin.py"
    ).resolve()
    production_path = (
        Path(__file__).resolve().parents[1]
        / "physics"
        / "general_junction.py"
    ).resolve()
    oracle_source = oracle_path.read_text(encoding="utf-8")
    production_source = production_path.read_text(encoding="utf-8")
    dependency_audit = audit_source_dependencies(
        oracle_source,
        allowed_import_roots={"__future__", "dataclasses", "numpy", "scipy"},
        forbidden_identifiers={"general_full_fifo_junction"},
    )
    production_audit = audit_source_dependencies(
        production_source,
        allowed_import_roots={"__future__", "dataclasses", "numpy"},
        forbidden_identifiers={"weighted_leximin_full_fifo_oracle"},
    )
    runtime_oracle_source = inspect.getsourcefile(
        weighted_leximin_full_fifo_oracle
    )
    runtime_production_source = inspect.getsourcefile(general_full_fifo_junction)
    runtime_origins_match = (
        runtime_oracle_source is not None
        and Path(runtime_oracle_source).resolve() == oracle_path
        and runtime_production_source is not None
        and Path(runtime_production_source).resolve() == production_path
    )
    code_path_is_separate = (
        dependency_audit.passed and production_audit.passed and runtime_origins_match
    )
    family_coverage = all(count > 0 for count in family_counts.values())
    contract_consistency = audit_contract_scalars(
        URBAN_JUNCTION_CONTRACT_PATH,
        {
            "verification_design.algorithmic_oracle.solver": ORACLE_SOLVER_METHOD,
            (
                "verification_design.algorithmic_oracle."
                "primal_feasibility_tolerance"
            ): HIGHS_PRIMAL_FEASIBILITY_TOLERANCE,
            (
                "verification_design.algorithmic_oracle."
                "dual_feasibility_tolerance"
            ): HIGHS_DUAL_FEASIBILITY_TOLERANCE,
            "verification_design.algorithmic_oracle.level_relaxation": (
                ORACLE_LEVEL_RELAXATION
            ),
            (
                "verification_design.algorithmic_oracle."
                "forced_normalized_flow_tolerance"
            ): ORACLE_FORCED_FLOW_TOLERANCE,
            (
                "verification_design.algorithmic_oracle."
                "free_normalized_flow_tolerance"
            ): ORACLE_FREE_FLOW_TOLERANCE,
            (
                "verification_design.algorithmic_oracle."
                "maximum_normalized_flow_difference"
            ): ORACLE_COMPARISON_TOLERANCE,
            (
                "verification_design.algorithmic_oracle."
                "minimum_random_node_states"
            ): ORACLE_MINIMUM_RANDOM_TRIALS,
            (
                "verification_design.algorithmic_oracle."
                "frozen_input_manifest_sha256"
            ): ORACLE_FROZEN_INPUT_MANIFEST_SHA256,
            (
                "verification_design.algorithmic_oracle."
                "strict_event_ordering_ulp_offsets_csv"
            ): STRICT_EVENT_ORDERING_ULP_OFFSETS_CSV,
        },
    )
    criteria = {
        "frozen_trial_count_completed": ORACLE_RANDOM_TRIALS == 1_000,
        "contract_minimum_random_node_states_completed": (
            ORACLE_RANDOM_TRIALS >= ORACLE_MINIMUM_RANDOM_TRIALS
        ),
        "required_contract_scalar_subset_matches_runtime_oracle": (
            contract_consistency["passed"]
        ),
        "input_manifest_matches_frozen_sha256": (
            case_digest.hexdigest() == ORACLE_FROZEN_INPUT_MANIFEST_SHA256
        ),
        "required_case_families_covered": family_coverage,
        "production_matches_weighted_leximin_oracle": (
            maximum_difference <= ORACLE_COMPARISON_TOLERANCE
        ),
        "oracle_primal_residual_within_tolerance": (
            maximum_primal_residual <= 1.0e-9
        ),
        "production_conservation_within_tolerance": (
            maximum_production_conservation <= 1.0e-9
        ),
        "no_hard_flow_constraint_violation": hard_violations == 0,
        "oracle_has_no_production_junction_import_or_call": code_path_is_separate,
        "runtime_callables_match_audited_source_files": runtime_origins_match,
        "production_has_no_reference_oracle_import_or_call": production_audit.passed,
    }
    return {
        "requirement": (
            "T1 direct-static-dependency-guarded executable full-FIFO oracle"
        ),
        "contract_source": (
            "configs/physics/t1_urban_junction_contract.yaml#"
            "verification_design.algorithmic_oracle"
        ),
        "implemented": True,
        "contract_consistency": contract_consistency,
        "independence": {
            "algorithmic_code_path": code_path_is_separate,
            "runtime_callables_match_audited_source_files": runtime_origins_match,
            "static_dependency_audit": {
                "passed": dependency_audit.passed,
                "imported_roots": list(dependency_audit.imported_roots),
                "unexpected_import_roots": list(
                    dependency_audit.unexpected_import_roots
                ),
                "forbidden_identifiers_found": list(
                    dependency_audit.forbidden_identifiers_found
                ),
                "relative_import_count": dependency_audit.relative_import_count,
                "dynamic_import_calls": list(dependency_audit.dynamic_import_calls),
                "dangerous_builtin_references": list(
                    dependency_audit.dangerous_builtin_references
                ),
            },
            "production_reverse_dependency_audit": {
                "passed": production_audit.passed,
                "imported_roots": list(production_audit.imported_roots),
                "unexpected_import_roots": list(
                    production_audit.unexpected_import_roots
                ),
                "forbidden_identifiers_found": list(
                    production_audit.forbidden_identifiers_found
                ),
                "relative_import_count": production_audit.relative_import_count,
                "dynamic_import_calls": list(production_audit.dynamic_import_calls),
                "dangerous_builtin_references": list(
                    production_audit.dangerous_builtin_references
                ),
            },
            "independent_human_replication": False,
            "gate_review_or_signoff": False,
        },
        "configuration": {
            "seed": ORACLE_RANDOM_SEED,
            "trials": ORACLE_RANDOM_TRIALS,
            "flow_scales": list(scales),
            "strict_event_ordering_ulp_offsets": list(
                STRICT_EVENT_ORDERING_ULP_OFFSETS
            ),
            "solver": ORACLE_SOLVER_METHOD,
            "scipy_version": scipy.__version__,
            "primal_feasibility_tolerance": (
                HIGHS_PRIMAL_FEASIBILITY_TOLERANCE
            ),
            "dual_feasibility_tolerance": HIGHS_DUAL_FEASIBILITY_TOLERANCE,
            "level_relaxation": ORACLE_LEVEL_RELAXATION,
            "forced_normalized_flow_tolerance": ORACLE_FORCED_FLOW_TOLERANCE,
            "free_normalized_flow_tolerance": ORACLE_FREE_FLOW_TOLERANCE,
        },
        "thresholds": {
            "maximum_normalized_flow_difference": ORACLE_COMPARISON_TOLERANCE,
            "maximum_normalized_primal_residual": 1.0e-9,
            "maximum_normalized_conservation_residual": 1.0e-9,
            "hard_flow_constraint_violations_max": 0,
        },
        "metrics": {
            "input_manifest_sha256": case_digest.hexdigest(),
            "family_counts": family_counts,
            "maximum_normalized_flow_difference": maximum_difference,
            "maximum_difference_trial": maximum_difference_trial,
            "maximum_normalized_oracle_primal_residual": maximum_primal_residual,
            "maximum_normalized_production_conservation_residual": (
                maximum_production_conservation
            ),
            "maximum_lp_solves_per_case": maximum_lp_solves,
            "hard_flow_constraint_violations": hard_violations,
        },
        "criterion_results": criteria,
    }


def _restriction_intervals(
    incoming_count: int,
    outgoing_count: int,
    *,
    off_diagonal: tuple[float, float] = (0.0, 0.0),
) -> np.ndarray:
    intervals = np.empty(
        (incoming_count, outgoing_count, outgoing_count, 2),
        dtype=np.float64,
    )
    intervals[...] = off_diagonal
    for incoming in range(incoming_count):
        for outgoing in range(outgoing_count):
            intervals[incoming, outgoing, outgoing] = (0.0, 1.0)
    return intervals


def partial_fifo_check() -> dict[str, Any]:
    """Verify frozen mutual-restriction semantics and full-FIFO degeneration."""

    exclusive_intervals = _restriction_intervals(1, 2)
    exclusive = mutual_restriction_partial_fifo_junction(
        [100.0],
        [[0.5, 0.5]],
        [1.0],
        [0.0, 100.0],
        exclusive_intervals,
    )
    full_fifo = general_full_fifo_junction(
        [100.0],
        [[0.5, 0.5]],
        [1.0],
        [0.0, 100.0],
    )

    union_intervals = _restriction_intervals(1, 3)
    union_intervals[0, 0, 2] = (0.0, 0.5)
    union_intervals[0, 1, 2] = (0.25, 0.75)
    union_case = mutual_restriction_partial_fifo_junction(
        [100.0],
        [[0.25, 0.25, 0.5]],
        [1.0],
        [0.0, 0.0, 100.0],
        union_intervals,
    )

    rng = np.random.default_rng(PARTIAL_FIFO_RANDOM_SEED)
    scales = (1.0e-14, 1.0e-7, 1.0, 1.0e7, 1.0e14)
    maximum_full_fifo_difference = 0.0
    maximum_conservation_residual = 0.0
    hard_violations = 0
    case_digest = hashlib.sha256()
    for trial in range(PARTIAL_FIFO_RANDOM_TRIALS):
        incoming_count = int(rng.integers(1, 6))
        outgoing_count = int(rng.integers(1, 6))
        scale = scales[trial % len(scales)]
        demands = scale * rng.uniform(0.0, 2.5, size=incoming_count)
        priorities = np.exp(rng.uniform(-4.0, 4.0, size=incoming_count))
        ratios = _sparse_turning_matrix(rng, incoming_count, outgoing_count)
        supplies = scale * rng.uniform(0.0, 3.0, size=outgoing_count)
        if trial % 20 == 0:
            supplies[0] = 0.0
        all_full = _restriction_intervals(
            incoming_count,
            outgoing_count,
            off_diagonal=(0.0, 1.0),
        )
        _update_case_digest(
            case_digest,
            {
                "trial": trial,
                "demands": demands.tolist(),
                "turning_ratios": ratios.tolist(),
                "priorities": priorities.tolist(),
                "supplies": supplies.tolist(),
            },
        )
        partial = mutual_restriction_partial_fifo_junction(
            demands,
            ratios,
            priorities,
            supplies,
            all_full,
        )
        reference = general_full_fifo_junction(
            demands,
            ratios,
            priorities,
            supplies,
        )
        flow_scale = max(
            float(np.max(demands)),
            float(np.max(supplies)),
            np.finfo(np.float64).tiny,
        )
        maximum_full_fifo_difference = max(
            maximum_full_fifo_difference,
            _normalized_maximum_error(
                partial.movement_flows,
                reference.movement_flows,
                flow_scale,
            ),
        )
        maximum_conservation_residual = max(
            maximum_conservation_residual,
            abs(partial.conservation_residual) / flow_scale,
        )
        tolerance = 5.0e-10 * flow_scale
        oriented_demands = demands[:, None] * ratios
        hard_violations += int(np.count_nonzero(partial.movement_flows < 0.0))
        hard_violations += int(
            np.count_nonzero(partial.movement_flows > oriented_demands + tolerance)
        )
        hard_violations += int(
            np.count_nonzero(partial.outgoing_flows > supplies + tolerance)
        )

    manifest_sha256 = case_digest.hexdigest()
    contract_consistency = audit_contract_scalars(
        URBAN_JUNCTION_CONTRACT_PATH,
        {
            "verification_design.partial_fifo_semantics.random_seed": (
                PARTIAL_FIFO_RANDOM_SEED
            ),
            "verification_design.partial_fifo_semantics.frozen_cases": (
                PARTIAL_FIFO_RANDOM_TRIALS
            ),
            (
                "verification_design.partial_fifo_semantics."
                "frozen_input_manifest_sha256"
            ): PARTIAL_FIFO_FROZEN_INPUT_MANIFEST_SHA256,
            (
                "verification_design.partial_fifo_semantics."
                "maximum_normalized_full_fifo_difference"
            ): PARTIAL_FIFO_FULL_FIFO_DIFFERENCE_TOLERANCE,
            (
                "verification_design.partial_fifo_semantics."
                "maximum_normalized_conservation_residual"
            ): PARTIAL_FIFO_CONSERVATION_TOLERANCE,
            (
                "verification_design.partial_fifo_semantics."
                "hard_flow_constraint_violations_max"
            ): PARTIAL_FIFO_HARD_FLOW_CONSTRAINT_VIOLATIONS_MAX,
        },
    )
    criteria = {
        "required_contract_scalar_subset_matches_runtime_partial_fifo": (
            contract_consistency["passed"]
        ),
        "input_manifest_matches_frozen_sha256": (
            manifest_sha256 == PARTIAL_FIFO_FROZEN_INPUT_MANIFEST_SHA256
        ),
        "exclusive_closure_does_not_freeze_unrelated_movement": bool(
            np.allclose(
                exclusive.movement_flows,
                [[0.0, 50.0]],
                rtol=0.0,
                atol=1.0e-12,
            )
        ),
        "full_fifo_false_blocking_counterexample_is_retained": bool(
            np.allclose(
                full_fifo.movement_flows,
                [[0.0, 0.0]],
                rtol=0.0,
                atol=0.0,
            )
        ),
        "overlapping_restrictions_use_union_measure": bool(
            np.allclose(
                union_case.movement_flows,
                [[0.0, 0.0, 12.5]],
                rtol=0.0,
                atol=1.0e-12,
            )
        ),
        "full_fifo_degenerate_case_matches_production": (
            maximum_full_fifo_difference
            <= PARTIAL_FIFO_FULL_FIFO_DIFFERENCE_TOLERANCE
        ),
        "random_cases_conserve_node_flow": (
            maximum_conservation_residual <= PARTIAL_FIFO_CONSERVATION_TOLERANCE
        ),
        "no_hard_flow_constraint_violation": (
            hard_violations <= PARTIAL_FIFO_HARD_FLOW_CONSTRAINT_VIOLATIONS_MAX
        ),
    }
    return {
        "requirement": "T1 mutual-restriction single-commodity partial FIFO",
        "contract_source": (
            "configs/physics/t1_urban_junction_contract.yaml#partial_fifo_contract"
        ),
        "implemented": True,
        "contract_consistency": contract_consistency,
        "network_integration": "IMPLEMENTED_DEVELOPMENT_V8_AWAITING_FORMAL_REPLAY",
        "configuration": {
            "seed": PARTIAL_FIFO_RANDOM_SEED,
            "full_fifo_differential_trials": PARTIAL_FIFO_RANDOM_TRIALS,
            "flow_scales": list(scales),
            "overlap_rule": "union_measure_not_sum",
        },
        "thresholds": {
            "maximum_normalized_full_fifo_difference": (
                PARTIAL_FIFO_FULL_FIFO_DIFFERENCE_TOLERANCE
            ),
            "maximum_normalized_conservation_residual": (
                PARTIAL_FIFO_CONSERVATION_TOLERANCE
            ),
            "hard_flow_constraint_violations_max": (
                PARTIAL_FIFO_HARD_FLOW_CONSTRAINT_VIOLATIONS_MAX
            ),
        },
        "metrics": {
            "input_manifest_sha256": manifest_sha256,
            "exclusive_partial_fifo_movement_flows": (
                exclusive.movement_flows.tolist()
            ),
            "same_case_full_fifo_movement_flows": full_fifo.movement_flows.tolist(),
            "unrelated_movement_flow_difference": float(
                exclusive.movement_flows[0, 1] - full_fifo.movement_flows[0, 1]
            ),
            "union_case_movement_flows": union_case.movement_flows.tolist(),
            "maximum_normalized_full_fifo_difference": (
                maximum_full_fifo_difference
            ),
            "maximum_normalized_conservation_residual": (
                maximum_conservation_residual
            ),
            "hard_flow_constraint_violations": hard_violations,
        },
        "criterion_results": criteria,
    }


def signal_conflict_check() -> dict[str, Any]:
    """Verify the frozen intergreen trajectory and fail-closed boundaries."""

    configuration = SignalConfiguration(
        movements=("north_through", "south_through", "east_through"),
        phases=(
            SignalPhase("NS", ("north_through", "south_through")),
            SignalPhase("E", ("east_through",)),
        ),
        conflicts=(
            ("north_through", "east_through"),
            ("south_through", "east_through"),
        ),
        dt=1.0,
        minimum_green=2.0,
        yellow=2.0,
        all_red=1.0,
        yellow_factor=0.25,
    )
    state = configuration.initial_state("NS")
    requests = ["E", None, None, None, None, None]
    results = []
    for request in requests:
        result = state.step(request)
        results.append(result)
        state = result.next_state
    observed_modes = [result.mode for result in results]
    expected_modes = [
        "GREEN",
        "GREEN",
        "YELLOW",
        "YELLOW",
        "ALL_RED",
        "GREEN",
    ]
    observed_factors = [result.movement_factors.tolist() for result in results]
    expected_factors = [
        [1.0, 1.0, 0.0],
        [1.0, 1.0, 0.0],
        [0.25, 0.25, 0.0],
        [0.25, 0.25, 0.0],
        [0.0, 0.0, 0.0],
        [0.0, 0.0, 1.0],
    ]
    movement_index = {
        movement: index for index, movement in enumerate(configuration.movements)
    }
    conflict_positive_events = 0
    for result in results:
        for left, right in configuration.conflicts:
            if (
                result.movement_factors[movement_index[left]] > 0.0
                and result.movement_factors[movement_index[right]] > 0.0
            ):
                conflict_positive_events += 1

    invalid_phase_rejected = False
    try:
        SignalConfiguration(
            movements=("a", "b"),
            phases=(SignalPhase("unsafe", ("a", "b")),),
            conflicts=(("a", "b"),),
            dt=1.0,
            minimum_green=1.0,
            yellow=1.0,
            all_red=1.0,
        )
    except ValueError:
        invalid_phase_rejected = True
    composition_signal = [1.0, 0.25, 0.0]
    composition_incident = [0.5, 0.4, 1.0]
    composition_expected = [0.5, 0.1, 0.0]
    composed = compose_capacity_factors(
        composition_signal,
        composition_incident,
    )
    fail_closed_cases = [
        {
            "case_id": "large_half_step_duration",
            "input": {
                "dt": 1.0,
                "minimum_green": 100_000_000_000_000.5,
                "yellow": 1.0,
                "all_red": 1.0,
            },
            "expected_rejection": {
                "exception_type": "ValueError",
                "message": (
                    "minimum_green must be a positive integer multiple of dt"
                ),
            },
        },
        {
            "case_id": "forged_initial_green_elapsed_minimum",
            "input": {
                "mode": "GREEN",
                "active_phase": "NS",
                "target_phase": None,
                "pending_phase": None,
                "elapsed_steps": configuration.minimum_green_steps,
                "step_index": 0,
            },
            "expected_rejection": {
                "exception_type": "ValueError",
                "message": "elapsed_steps cannot exceed step_index",
            },
        },
        {
            "case_id": "collapsed_float_time_grid",
            "input": {
                "dt": configuration.dt,
                "step_index": 2**53,
            },
            "expected_rejection": {
                "exception_type": "ValueError",
                "message": "signal step time must be strictly increasing",
            },
        },
        {
            "case_id": "forged_all_red_phase_skip",
            "input": {
                "mode": "ALL_RED",
                "active_phase": "NS",
                "target_phase": "E",
                "pending_phase": None,
                "elapsed_steps": 0,
                "step_index": 4,
            },
            "expected_rejection": {
                "exception_type": "ValueError",
                "message": (
                    "SignalControllerState must be created by "
                    "SignalConfiguration.initial_state or "
                    "SignalControllerState.step"
                ),
            },
        },
        {
            "case_id": "tampered_step_result_factors",
            "input": {
                "base_result": "golden_interval_0",
                "movement_factors": [0.0, 0.0, 0.0],
            },
            "expected_rejection": {
                "exception_type": "ValueError",
                "message": (
                    "SignalStepResult fields do not match the witnessed legal "
                    "transition"
                ),
            },
        },
        {
            "case_id": "tampered_step_result_mode",
            "input": {
                "base_result": "golden_interval_0",
                "mode": "YELLOW",
            },
            "expected_rejection": {
                "exception_type": "ValueError",
                "message": (
                    "SignalStepResult fields do not match the witnessed legal "
                    "transition"
                ),
            },
        },
        {
            "case_id": "tampered_step_result_phase",
            "input": {
                "base_result": "golden_interval_0",
                "active_phase": "E",
            },
            "expected_rejection": {
                "exception_type": "ValueError",
                "message": (
                    "SignalStepResult fields do not match the witnessed legal "
                    "transition"
                ),
            },
        },
        {
            "case_id": "tampered_step_result_configuration",
            "input": {
                "base_result": "golden_interval_0",
                "next_state_configuration": "distinct_but_value_equal",
            },
            "expected_rejection": {
                "exception_type": "ValueError",
                "message": (
                    "SignalStepResult fields do not match the witnessed legal "
                    "transition"
                ),
            },
        },
    ]

    duration_case = fail_closed_cases[0]
    duration_error: str | None = None
    try:
        SignalConfiguration(
            movements=configuration.movements,
            phases=configuration.phases,
            conflicts=configuration.conflicts,
            dt=duration_case["input"]["dt"],
            minimum_green=duration_case["input"]["minimum_green"],
            yellow=duration_case["input"]["yellow"],
            all_red=duration_case["input"]["all_red"],
            yellow_factor=configuration.yellow_factor,
        )
    except ValueError as error:
        duration_error = str(error)
    duration_half_step_rejected = (
        duration_error == duration_case["expected_rejection"]["message"]
    )

    state_case = fail_closed_cases[1]
    state_error: str | None = None
    try:
        SignalControllerState(
            configuration=configuration,
            mode=state_case["input"]["mode"],
            active_phase=state_case["input"]["active_phase"],
            target_phase=state_case["input"]["target_phase"],
            pending_phase=state_case["input"]["pending_phase"],
            elapsed_steps=state_case["input"]["elapsed_steps"],
            step_index=state_case["input"]["step_index"],
        )
    except ValueError as error:
        state_error = str(error)
    forged_initial_state_rejected = (
        state_error == state_case["expected_rejection"]["message"]
    )

    time_case = fail_closed_cases[2]
    time_error: str | None = None
    try:
        _grid_time_interval(
            step_index=time_case["input"]["step_index"],
            dt=time_case["input"]["dt"],
        )
    except ValueError as error:
        time_error = str(error)
    collapsed_time_grid_rejected = (
        time_error == time_case["expected_rejection"]["message"]
    )

    transition_state_case = fail_closed_cases[3]
    transition_state_error: str | None = None
    try:
        SignalControllerState(
            configuration=configuration,
            mode=transition_state_case["input"]["mode"],
            active_phase=transition_state_case["input"]["active_phase"],
            target_phase=transition_state_case["input"]["target_phase"],
            pending_phase=transition_state_case["input"]["pending_phase"],
            elapsed_steps=transition_state_case["input"]["elapsed_steps"],
            step_index=transition_state_case["input"]["step_index"],
        )
    except ValueError as error:
        transition_state_error = str(error)
    forged_transition_state_rejected = (
        transition_state_error
        == transition_state_case["expected_rejection"]["message"]
    )

    base_result = results[0]

    def tampered_result_error(**changes: object) -> str | None:
        try:
            replace(base_result, **changes)
        except ValueError as error:
            return str(error)
        return None

    factors_case = fail_closed_cases[4]
    factors_error = tampered_result_error(
        movement_factors=factors_case["input"]["movement_factors"]
    )
    tampered_factors_rejected = (
        factors_error == factors_case["expected_rejection"]["message"]
    )

    mode_case = fail_closed_cases[5]
    mode_error = tampered_result_error(mode=mode_case["input"]["mode"])
    tampered_mode_rejected = (
        mode_error == mode_case["expected_rejection"]["message"]
    )

    phase_case = fail_closed_cases[6]
    phase_error = tampered_result_error(
        active_phase=phase_case["input"]["active_phase"]
    )
    tampered_phase_rejected = (
        phase_error == phase_case["expected_rejection"]["message"]
    )

    alternate_configuration = SignalConfiguration(
        movements=configuration.movements,
        phases=configuration.phases,
        conflicts=configuration.conflicts,
        dt=configuration.dt,
        minimum_green=configuration.minimum_green,
        yellow=configuration.yellow,
        all_red=configuration.all_red,
        yellow_factor=configuration.yellow_factor,
    )
    alternate_next_state = alternate_configuration.initial_state("NS").step().next_state
    configuration_case = fail_closed_cases[7]
    configuration_error = tampered_result_error(next_state=alternate_next_state)
    tampered_configuration_rejected = (
        configuration_error
        == configuration_case["expected_rejection"]["message"]
    )

    golden_case_contract = {
        "movements": list(configuration.movements),
        "phases": [
            {
                "phase_id": phase.phase_id,
                "movements": list(phase.movements),
            }
            for phase in configuration.phases
        ],
        "conflicts": [list(pair) for pair in configuration.conflicts],
        "dt": configuration.dt,
        "minimum_green": configuration.minimum_green,
        "yellow": configuration.yellow,
        "all_red": configuration.all_red,
        "yellow_factor": configuration.yellow_factor,
        "initial_phase": "NS",
        "requests": requests,
        "expected_modes": expected_modes,
        "expected_factors": expected_factors,
        "composition": {
            "signal": composition_signal,
            "incident": composition_incident,
            "expected": composition_expected,
        },
        "frozen_fail_closed_case_count": SIGNAL_FROZEN_FAIL_CLOSED_CASE_COUNT,
        "fail_closed_semantics": {
            "duration_integer_multiple": (
                SIGNAL_DURATION_INTEGER_MULTIPLE_SEMANTICS
            ),
            "state_reachability": SIGNAL_STATE_REACHABILITY_SEMANTICS,
            "exact_next_state_time_grid": (
                SIGNAL_EXACT_NEXT_STATE_TIME_GRID_SEMANTICS
            ),
            "controlled_state_construction": (
                SIGNAL_CONTROLLED_STATE_CONSTRUCTION_SEMANTICS
            ),
            "result_transition_witness": (
                SIGNAL_RESULT_TRANSITION_WITNESS_SEMANTICS
            ),
        },
        "fail_closed_cases": fail_closed_cases,
    }
    signal_digest = hashlib.sha256()
    _update_case_digest(signal_digest, golden_case_contract)
    signal_case_contract_sha256 = signal_digest.hexdigest()
    signal_contract_root = "verification_design.signal_golden_contract"
    contract_consistency = audit_contract_scalars(
        URBAN_JUNCTION_CONTRACT_PATH,
        {
            "signal_contract.movement_id": SIGNAL_CONTRACT_MOVEMENT_ID,
            "signal_contract.topology_binding": SIGNAL_CONTRACT_TOPOLOGY_BINDING,
            f"{signal_contract_root}.status": (
                "IMPLEMENTED_STANDALONE_SOFTWARE_ONLY"
            ),
            f"{signal_contract_root}.movement_identifier_semantics": (
                SIGNAL_MOVEMENT_IDENTIFIER_SEMANTICS
            ),
            f"{signal_contract_root}.topology_binding": SIGNAL_TOPOLOGY_BINDING,
            f"{signal_contract_root}.frozen_trajectory_count": (
                SIGNAL_GOLDEN_TRAJECTORY_COUNT
            ),
            f"{signal_contract_root}.frozen_interval_count": (
                SIGNAL_GOLDEN_INTERVAL_COUNT
            ),
            f"{signal_contract_root}.frozen_fail_closed_case_count": (
                SIGNAL_FROZEN_FAIL_CLOSED_CASE_COUNT
            ),
            f"{signal_contract_root}.duration_integer_multiple_semantics": (
                SIGNAL_DURATION_INTEGER_MULTIPLE_SEMANTICS
            ),
            f"{signal_contract_root}.state_reachability_semantics": (
                SIGNAL_STATE_REACHABILITY_SEMANTICS
            ),
            f"{signal_contract_root}.exact_next_state_time_grid_semantics": (
                SIGNAL_EXACT_NEXT_STATE_TIME_GRID_SEMANTICS
            ),
            f"{signal_contract_root}.controlled_state_construction_semantics": (
                SIGNAL_CONTROLLED_STATE_CONSTRUCTION_SEMANTICS
            ),
            f"{signal_contract_root}.result_transition_witness_semantics": (
                SIGNAL_RESULT_TRANSITION_WITNESS_SEMANTICS
            ),
            f"{signal_contract_root}.frozen_case_contract_sha256": (
                SIGNAL_GOLDEN_FROZEN_CASE_CONTRACT_SHA256
            ),
            f"{signal_contract_root}.conflicting_positive_capacity_events_max": 0,
        },
    )
    criteria = {
        "golden_intergreen_mode_trajectory_matches": observed_modes == expected_modes,
        "golden_intergreen_factor_trajectory_matches": bool(
            np.allclose(observed_factors, expected_factors, rtol=0.0, atol=0.0)
        ),
        "conflicting_positive_capacity_events_are_zero": (
            conflict_positive_events == 0
        ),
        "invalid_conflicting_phase_fails_closed": invalid_phase_rejected,
        "large_half_step_duration_fails_closed": duration_half_step_rejected,
        "forged_initial_green_state_fails_closed": (
            forged_initial_state_rejected
        ),
        "unrepresentable_time_grid_fails_closed": (
            collapsed_time_grid_rejected
        ),
        "forged_transition_state_fails_closed": (
            forged_transition_state_rejected
        ),
        "tampered_step_result_factors_fail_closed": tampered_factors_rejected,
        "tampered_step_result_mode_fails_closed": tampered_mode_rejected,
        "tampered_step_result_phase_fails_closed": tampered_phase_rejected,
        "tampered_step_result_configuration_fails_closed": (
            tampered_configuration_rejected
        ),
        "frozen_fail_closed_case_count_matches_contract": (
            len(fail_closed_cases) == SIGNAL_FROZEN_FAIL_CLOSED_CASE_COUNT
        ),
        "signal_and_incident_factors_multiply": bool(
            np.allclose(
                composed,
                composition_expected,
                rtol=0.0,
                atol=1.0e-15,
            )
        ),
        "case_contract_matches_frozen_sha256": (
            signal_case_contract_sha256
            == SIGNAL_GOLDEN_FROZEN_CASE_CONTRACT_SHA256
        ),
        "required_contract_scalar_subset_matches_runtime_signal_check": (
            contract_consistency["passed"]
        ),
    }
    return {
        "requirement": "T1 conflict-safe GREEN-YELLOW-ALL_RED state machine",
        "contract_source": (
            "configs/physics/t1_urban_junction_contract.yaml#signal_contract"
        ),
        "implemented": True,
        "contract_consistency": contract_consistency,
        "network_control_integration": "IMPLEMENTED_DEVELOPMENT_V8_AWAITING_FORMAL_REPLAY",
        "topology_binding": SIGNAL_TOPOLOGY_BINDING,
        "configuration": {
            "dt": configuration.dt,
            "minimum_green_steps": configuration.minimum_green_steps,
            "yellow_steps": configuration.yellow_steps,
            "all_red_steps": configuration.all_red_steps,
            "yellow_factor": configuration.yellow_factor,
            "timeline_semantics": "left_closed_right_open",
            "movement_identifier_semantics": (
                SIGNAL_MOVEMENT_IDENTIFIER_SEMANTICS
            ),
            "frozen_trajectory_count": SIGNAL_GOLDEN_TRAJECTORY_COUNT,
            "frozen_interval_count": SIGNAL_GOLDEN_INTERVAL_COUNT,
            "frozen_fail_closed_case_count": (
                SIGNAL_FROZEN_FAIL_CLOSED_CASE_COUNT
            ),
            "duration_integer_multiple_semantics": (
                SIGNAL_DURATION_INTEGER_MULTIPLE_SEMANTICS
            ),
            "state_reachability_semantics": (
                SIGNAL_STATE_REACHABILITY_SEMANTICS
            ),
            "exact_next_state_time_grid_semantics": (
                SIGNAL_EXACT_NEXT_STATE_TIME_GRID_SEMANTICS
            ),
            "controlled_state_construction_semantics": (
                SIGNAL_CONTROLLED_STATE_CONSTRUCTION_SEMANTICS
            ),
            "result_transition_witness_semantics": (
                SIGNAL_RESULT_TRANSITION_WITNESS_SEMANTICS
            ),
        },
        "thresholds": {
            "conflicting_positive_capacity_events_max": 0,
            "golden_trajectory_exact": True,
        },
        "metrics": {
            "case_contract_sha256": signal_case_contract_sha256,
            "observed_modes": observed_modes,
            "expected_modes": expected_modes,
            "observed_movement_factors": observed_factors,
            "expected_movement_factors": expected_factors,
            "conflicting_positive_capacity_events": conflict_positive_events,
            "invalid_conflicting_phase_rejected": invalid_phase_rejected,
            "frozen_fail_closed_case_count": len(fail_closed_cases),
            "observed_fail_closed_rejection_count": sum(
                (
                    duration_half_step_rejected,
                    forged_initial_state_rejected,
                    collapsed_time_grid_rejected,
                    forged_transition_state_rejected,
                    tampered_factors_rejected,
                    tampered_mode_rejected,
                    tampered_phase_rejected,
                    tampered_configuration_rejected,
                )
            ),
            "large_half_step_duration_rejected": duration_half_step_rejected,
            "large_half_step_duration_error": duration_error,
            "forged_initial_green_state_rejected": (
                forged_initial_state_rejected
            ),
            "forged_initial_green_state_error": state_error,
            "collapsed_time_grid_rejected": collapsed_time_grid_rejected,
            "collapsed_time_grid_error": time_error,
            "forged_transition_state_rejected": (
                forged_transition_state_rejected
            ),
            "forged_transition_state_error": transition_state_error,
            "tampered_step_result_factors_rejected": tampered_factors_rejected,
            "tampered_step_result_factors_error": factors_error,
            "tampered_step_result_mode_rejected": tampered_mode_rejected,
            "tampered_step_result_mode_error": mode_error,
            "tampered_step_result_phase_rejected": tampered_phase_rejected,
            "tampered_step_result_phase_error": phase_error,
            "tampered_step_result_configuration_rejected": (
                tampered_configuration_rejected
            ),
            "tampered_step_result_configuration_error": configuration_error,
            "composed_signal_incident_factors": composed.tolist(),
        },
        "criterion_results": criteria,
    }


def _payload_sha256(payload: dict[str, Any]) -> str:
    hasher = hashlib.sha256()
    _update_case_digest(hasher, payload)
    return hasher.hexdigest()


def _cyclic_network_spec_payload() -> dict[str, Any]:
    """Return the complete ordered static specification for the cyclic smoke test."""

    if (
        tuple(item[0] for item in CYCLIC_NETWORK_LINK_ENDPOINTS)
        != CYCLIC_NETWORK_LINK_ORDER
    ):
        raise ValueError("cyclic link order and endpoint registry disagree")
    return {
        "schema_version": 1,
        "links": [
            {
                "link_id": link_id,
                "upstream_node": upstream,
                "downstream_node": downstream,
                "fundamental_diagram": {
                    "free_flow_speed": CYCLIC_NETWORK_FD_FREE_FLOW_SPEED,
                    "congestion_wave_speed": CYCLIC_NETWORK_FD_CONGESTION_WAVE_SPEED,
                    "jam_density": CYCLIC_NETWORK_FD_JAM_DENSITY,
                },
                "length": CYCLIC_NETWORK_LINK_LENGTH,
                "n_cells": CYCLIC_NETWORK_LINK_N_CELLS,
            }
            for link_id, upstream, downstream in CYCLIC_NETWORK_LINK_ENDPOINTS
        ],
        "nodes": [
            {
                "node_id": CYCLIC_NETWORK_NODE_ORDER[0],
                "node_type": CYCLIC_NETWORK_NODE_TYPES[0],
                "incoming_links": list(CYCLIC_NETWORK_MERGE_INCOMING_LINKS),
                "outgoing_links": list(CYCLIC_NETWORK_MERGE_OUTGOING_LINKS),
                "priorities": list(CYCLIC_NETWORK_MERGE_PRIORITIES),
                "turning_ratios": None,
                "movement_capacity_factor_placements": [
                    {"kind": "constant", "value": 1.0},
                    {"kind": "constant", "value": 1.0},
                ],
            },
            {
                "node_id": CYCLIC_NETWORK_NODE_ORDER[1],
                "node_type": CYCLIC_NETWORK_NODE_TYPES[1],
                "incoming_links": list(CYCLIC_NETWORK_DIVERGE_INCOMING_LINKS),
                "outgoing_links": list(CYCLIC_NETWORK_DIVERGE_OUTGOING_LINKS),
                "priorities": None,
                "turning_ratios": list(CYCLIC_NETWORK_DIVERGE_TURNING_RATIOS),
                "movement_capacity_factor_placements": [
                    {"kind": "constant", "value": 1.0},
                    {"kind": "scheduled_shock_factor"},
                ],
            },
        ],
        "dt": CYCLIC_NETWORK_DT,
        "shock_control": {
            "node_id": CYCLIC_NETWORK_SHOCK_NODE_ID,
            "movement_index": CYCLIC_NETWORK_SHOCK_MOVEMENT_INDEX,
            "outgoing_link": CYCLIC_NETWORK_SHOCK_OUTGOING_LINK,
            "factor_placement": CYCLIC_NETWORK_SHOCK_FACTOR_PLACEMENT,
            "interval_semantics": "shock_start<=step*dt<shock_end",
        },
    }


def _runtime_network_spec_payload(network: SynchronousNetworkCTM) -> dict[str, Any]:
    """Serialize the constructed network independently of its declared constants."""

    nodes: list[dict[str, Any]] = []
    for node in network.junctions:
        placements: list[dict[str, Any]] = []
        for movement_index, factor in enumerate(node.movement_capacity_factors):
            if callable(factor):
                kind = (
                    "scheduled_shock_factor"
                    if node.node_id == CYCLIC_NETWORK_SHOCK_NODE_ID
                    and movement_index == CYCLIC_NETWORK_SHOCK_MOVEMENT_INDEX
                    else "unexpected_callable"
                )
                placements.append({"kind": kind})
            else:
                placements.append({"kind": "constant", "value": float(factor)})
        nodes.append(
            {
                "node_id": node.node_id,
                "node_type": node.node_type,
                "incoming_links": list(node.incoming_links),
                "outgoing_links": list(node.outgoing_links),
                "priorities": (
                    None if node.priorities is None else list(node.priorities)
                ),
                "turning_ratios": (
                    None
                    if node.turning_ratios is None
                    else np.asarray(node.turning_ratios, dtype=np.float64).tolist()
                ),
                "movement_capacity_factor_placements": placements,
            }
        )
    return {
        "schema_version": 1,
        "links": [
            {
                "link_id": link.link_id,
                "upstream_node": link.upstream_node,
                "downstream_node": link.downstream_node,
                "fundamental_diagram": {
                    "free_flow_speed": link.fd.free_flow_speed,
                    "congestion_wave_speed": link.fd.congestion_wave_speed,
                    "jam_density": link.fd.jam_density,
                },
                "length": link.length,
                "n_cells": link.n_cells,
            }
            for link in network.links
        ],
        "nodes": nodes,
        "dt": network.dt,
        "shock_control": {
            "node_id": CYCLIC_NETWORK_SHOCK_NODE_ID,
            "movement_index": CYCLIC_NETWORK_SHOCK_MOVEMENT_INDEX,
            "outgoing_link": CYCLIC_NETWORK_SHOCK_OUTGOING_LINK,
            "factor_placement": CYCLIC_NETWORK_SHOCK_FACTOR_PLACEMENT,
            "interval_semantics": "shock_start<=step*dt<shock_end",
        },
    }


def _positive_movement_graph_has_cycle(network: SynchronousNetworkCTM) -> bool:
    """Detect a directed cycle using only strictly positive movement support."""

    adjacency = {link.link_id: set() for link in network.links}
    for node in network.junctions:
        if node.node_type == "full_fifo_diverge":
            if node.turning_ratios is None:
                raise RuntimeError(
                    f"node[{node.node_id}] diverge lacks turning ratios"
                )
            ratios = np.asarray(node.turning_ratios, dtype=np.float64)
            for index, outgoing in enumerate(node.outgoing_links):
                if ratios[index] > 0.0:
                    adjacency[node.incoming_links[0]].add(outgoing)
        elif node.node_type == "priority_merge":
            if node.priorities is None:
                raise RuntimeError(
                    f"node[{node.node_id}] merge lacks priorities"
                )
            for index, incoming in enumerate(node.incoming_links):
                if node.priorities[index] > 0.0:
                    adjacency[incoming].add(node.outgoing_links[0])
        elif node.node_type == "one_to_one":
            adjacency[node.incoming_links[0]].add(node.outgoing_links[0])
        elif node.node_type in {
            "general_full_fifo",
            "mutual_restriction_partial_fifo",
        }:
            if node.turning_ratios is None:
                if node.node_type == "general_full_fifo":
                    raise RuntimeError(
                        f"node[{node.node_id}] general node lacks turning ratios"
                    )
                raise RuntimeError(
                    f"node[{node.node_id}] partial-FIFO node lacks turning ratios"
                )
            ratios = np.asarray(node.turning_ratios, dtype=np.float64)
            for i, incoming in enumerate(node.incoming_links):
                for j, outgoing in enumerate(node.outgoing_links):
                    if ratios[i, j] > 0.0:
                        adjacency[incoming].add(outgoing)
        else:
            raise RuntimeError(
                f"unsupported node type in cycle verifier: {node.node_type!r}"
            )

    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(link_id: str) -> bool:
        if link_id in visiting:
            return True
        if link_id in visited:
            return False
        visiting.add(link_id)
        if any(visit(successor) for successor in adjacency[link_id]):
            return True
        visiting.remove(link_id)
        visited.add(link_id)
        return False

    return any(visit(link_id) for link_id in adjacency if link_id not in visited)


def _shock_target_has_positive_turning_support(network: SynchronousNetworkCTM) -> bool:
    targets = [
        node
        for node in network.junctions
        if node.node_id == CYCLIC_NETWORK_SHOCK_NODE_ID
    ]
    if len(targets) != 1:
        return False
    node = targets[0]
    index = CYCLIC_NETWORK_SHOCK_MOVEMENT_INDEX
    if (
        node.turning_ratios is None
        or index < 0
        or index >= len(node.outgoing_links)
        or node.outgoing_links[index] != CYCLIC_NETWORK_SHOCK_OUTGOING_LINK
    ):
        return False
    ratios = np.asarray(node.turning_ratios, dtype=np.float64)
    return bool(
        ratios.ndim == 1
        and index < ratios.size
        and np.isfinite(ratios[index])
        and ratios[index] > 0.0
    )


def _network_link(
    link_id: str,
    upstream: str | None,
    downstream: str | None,
) -> NetworkLink:
    return NetworkLink(
        link_id=link_id,
        fd=TriangularFundamentalDiagram(
            CYCLIC_NETWORK_FD_FREE_FLOW_SPEED,
            CYCLIC_NETWORK_FD_CONGESTION_WAVE_SPEED,
            CYCLIC_NETWORK_FD_JAM_DENSITY,
        ),
        length=CYCLIC_NETWORK_LINK_LENGTH,
        n_cells=CYCLIC_NETWORK_LINK_N_CELLS,
        upstream_node=upstream,
        downstream_node=downstream,
    )


def _cyclic_network(
    *,
    source_demand: float,
    sink_supply: float,
    shock_start: float,
    shock_end: float,
    shock_factor: float,
) -> SynchronousNetworkCTM:
    links = tuple(
        _network_link(link_id, upstream, downstream)
        for link_id, upstream, downstream in CYCLIC_NETWORK_LINK_ENDPOINTS
    )

    def incident_factor(time: float) -> float:
        return shock_factor if shock_start <= time < shock_end else 1.0

    junctions = (
        NetworkJunction(
            node_id=CYCLIC_NETWORK_NODE_ORDER[0],
            node_type=CYCLIC_NETWORK_NODE_TYPES[0],
            incoming_links=CYCLIC_NETWORK_MERGE_INCOMING_LINKS,
            outgoing_links=CYCLIC_NETWORK_MERGE_OUTGOING_LINKS,
            priorities=CYCLIC_NETWORK_MERGE_PRIORITIES,
        ),
        NetworkJunction(
            node_id=CYCLIC_NETWORK_NODE_ORDER[1],
            node_type=CYCLIC_NETWORK_NODE_TYPES[1],
            incoming_links=CYCLIC_NETWORK_DIVERGE_INCOMING_LINKS,
            outgoing_links=CYCLIC_NETWORK_DIVERGE_OUTGOING_LINKS,
            turning_ratios=CYCLIC_NETWORK_DIVERGE_TURNING_RATIOS,
            movement_capacity_factors=(1.0, incident_factor),
        ),
    )
    return SynchronousNetworkCTM(
        links=links,
        junctions=junctions,
        dt=CYCLIC_NETWORK_DT,
        source_demands={"source": source_demand},
        sink_supplies={"sink": sink_supply},
    )


def cyclic_network_check() -> dict[str, Any]:
    """Run frozen cyclic mass smoke/stress cases and audit shock scheduling."""

    rng = np.random.default_rng(CYCLIC_NETWORK_RANDOM_SEED)
    maximum_relative_balance_error = 0.0
    maximum_absolute_step_residual = 0.0
    maximum_node_residual = 0.0
    hard_density_violations = 0
    nonfinite_state_count = 0
    nonfinite_ledger_count = 0
    nonfinite_flow_count = 0
    nonfinite_node_flow_count = 0
    shock_window_scheduled_scenarios = 0
    shock_window_completed_scenarios = 0
    shock_factor_propagated_scenarios = 0
    shock_target_positive_turning_scenarios = 0
    positive_turning_cycle_scenarios = 0
    topology_fingerprint_match_scenarios = 0
    feedback_movement_positive_scenarios = 0
    feedback_movement_positive_steps = 0
    minimum_active_shock_steps = 10**9
    minimum_post_shock_steps = 10**9
    minimum_step_count = 10**9
    maximum_step_count = 0
    minimum_duration_model_time = float("inf")
    maximum_duration_model_time = 0.0
    case_digest = hashlib.sha256()
    network_spec_payload = _cyclic_network_spec_payload()
    network_spec_sha256 = _payload_sha256(network_spec_payload)
    _update_case_digest(
        case_digest,
        {"record_type": "network_spec", "payload": network_spec_payload},
    )
    topology_fingerprints: set[str] = set()
    representative_network: SynchronousNetworkCTM | None = None
    ledger_step_fields = (
        "time_start",
        "time_end",
        "mass_before",
        "inflow_mass",
        "outflow_mass",
        "source_mass",
        "mass_after",
        "balance_residual",
        "cumulative_inflow_mass",
        "cumulative_outflow_mass",
        "cumulative_source_mass",
        "cumulative_balance_residual",
    )

    for scenario in range(CYCLIC_NETWORK_SCENARIOS):
        source_demand = float(rng.uniform(0.1, 0.3))
        sink_supply = float(rng.uniform(0.2, 0.34))
        steps = int(
            rng.integers(
                CYCLIC_NETWORK_STEP_COUNT_MIN,
                CYCLIC_NETWORK_STEP_COUNT_MAX + 1,
            )
        )
        minimum_step_count = min(minimum_step_count, steps)
        maximum_step_count = max(maximum_step_count, steps)
        shock_start_step = int(rng.integers(5, max(6, steps // 3)))
        maximum_shock_steps = (
            steps - shock_start_step - CYCLIC_NETWORK_MINIMUM_POST_SHOCK_STEPS
        )
        shock_steps = int(
            rng.integers(
                CYCLIC_NETWORK_MINIMUM_ACTIVE_SHOCK_STEPS,
                maximum_shock_steps + 1,
            )
        )
        shock_start = shock_start_step * CYCLIC_NETWORK_DT
        shock_end = (shock_start_step + shock_steps) * CYCLIC_NETWORK_DT
        shock_factor = float(rng.uniform(0.05, 0.4))
        active_steps = sum(
            shock_start <= step * CYCLIC_NETWORK_DT < shock_end
            for step in range(steps)
        )
        post_shock_steps = sum(
            step * CYCLIC_NETWORK_DT >= shock_end for step in range(steps)
        )
        shock_window_scheduled_scenarios += int(active_steps > 0)
        shock_window_completed_scenarios += int(post_shock_steps > 0)
        minimum_active_shock_steps = min(minimum_active_shock_steps, active_steps)
        minimum_post_shock_steps = min(minimum_post_shock_steps, post_shock_steps)
        duration_model_time = steps * CYCLIC_NETWORK_DT
        minimum_duration_model_time = min(
            minimum_duration_model_time, duration_model_time
        )
        maximum_duration_model_time = max(
            maximum_duration_model_time, duration_model_time
        )
        network = _cyclic_network(
            source_demand=source_demand,
            sink_supply=sink_supply,
            shock_start=shock_start,
            shock_end=shock_end,
            shock_factor=shock_factor,
        )
        representative_network = network
        runtime_spec_sha256 = _payload_sha256(_runtime_network_spec_payload(network))
        topology_fingerprints.add(runtime_spec_sha256)
        topology_fingerprint_match_scenarios += int(
            runtime_spec_sha256 == network_spec_sha256
        )
        positive_turning_cycle_scenarios += int(
            _positive_movement_graph_has_cycle(network)
        )
        shock_target_positive_turning_scenarios += int(
            _shock_target_has_positive_turning_support(network)
        )

        initial = {
            link.link_id: rng.uniform(0.02, 0.45, size=link.n_cells)
            for link in network.links
        }
        _update_case_digest(
            case_digest,
            {
                "record_type": "scenario",
                "scenario": scenario,
                "source_demand": source_demand,
                "sink_supply": sink_supply,
                "shock_start": shock_start,
                "shock_end": shock_end,
                "shock_factor": shock_factor,
                "steps": steps,
                "initial": {key: values.tolist() for key, values in initial.items()},
            },
        )
        result = network.run(initial, steps=steps)

        flow_arrays = [
            *result.link_fluxes.values(),
            *result.source_inflows.values(),
            *result.sink_outflows.values(),
        ]
        nonfinite_flow_count += sum(
            int(np.count_nonzero(~np.isfinite(values))) for values in flow_arrays
        )
        state_arrays = [result.times, *result.link_densities.values()]
        nonfinite_state_count += sum(
            int(np.count_nonzero(~np.isfinite(values))) for values in state_arrays
        )
        ledger_values = [
            result.ledger.initial_mass,
            result.ledger.final_mass,
            result.ledger.cumulative_inflow_mass,
            result.ledger.cumulative_outflow_mass,
            result.ledger.cumulative_source_mass,
            result.ledger.cumulative_balance_residual,
            result.ledger.relative_balance_error,
        ]
        ledger_values.extend(
            float(getattr(item, field_name))
            for item in result.ledger.steps
            for field_name in ledger_step_fields
        )
        nonfinite_ledger_count += int(
            np.count_nonzero(~np.isfinite(np.asarray(ledger_values)))
        )
        if np.isfinite(result.ledger.relative_balance_error):
            maximum_relative_balance_error = max(
                maximum_relative_balance_error,
                result.ledger.relative_balance_error,
            )
        finite_step_residuals = [
            abs(item.balance_residual)
            for item in result.ledger.steps
            if np.isfinite(item.balance_residual)
        ]
        maximum_absolute_step_residual = max(
            maximum_absolute_step_residual,
            max(finite_step_residuals, default=0.0),
        )

        factor_propagated = len(result.node_flow_history) == steps
        positive_feedback_in_scenario = False
        for step_index, history in enumerate(result.node_flow_history):
            expected_factor = (
                shock_factor
                if shock_start <= step_index * CYCLIC_NETWORK_DT < shock_end
                else 1.0
            )
            target_record = history.get(CYCLIC_NETWORK_SHOCK_NODE_ID)
            if (
                target_record is None
                or target_record.movement_capacity_factors.size
                <= CYCLIC_NETWORK_SHOCK_MOVEMENT_INDEX
                or target_record.movement_capacity_factors[
                    CYCLIC_NETWORK_SHOCK_MOVEMENT_INDEX
                ] != expected_factor
            ):
                factor_propagated = False
            for record in history.values():
                residual = float(record.result.conservation_residual)
                if np.isfinite(residual):
                    maximum_node_residual = max(maximum_node_residual, abs(residual))
                else:
                    nonfinite_node_flow_count += 1
                node_arrays = [
                    record.raw_incoming_demands,
                    record.raw_outgoing_supplies,
                    record.effective_incoming_demands,
                    record.effective_outgoing_supplies,
                    record.movement_capacity_factors,
                    record.result.incoming_flows,
                    record.result.outgoing_flows,
                ]
                movement_flows = getattr(record.result, "movement_flows", None)
                if movement_flows is not None:
                    node_arrays.append(movement_flows)
                nonfinite_node_flow_count += sum(
                    int(np.count_nonzero(~np.isfinite(values)))
                    for values in node_arrays
                )
            if target_record is not None:
                feedback_flow = float(target_record.result.outgoing_flows[0])
                if np.isfinite(feedback_flow) and feedback_flow > 0.0:
                    feedback_movement_positive_steps += 1
                    positive_feedback_in_scenario = True
                elif not np.isfinite(feedback_flow):
                    nonfinite_node_flow_count += 1
        shock_factor_propagated_scenarios += int(factor_propagated)
        feedback_movement_positive_scenarios += int(positive_feedback_in_scenario)

        for link, history in zip(
            network.links, result.link_densities.values(), strict=True
        ):
            tolerance = 1.0e-12 * max(1.0, link.fd.jam_density)
            hard_density_violations += int(
                np.count_nonzero(
                    (history < -tolerance)
                    | (history > link.fd.jam_density + tolerance)
                )
            )

    if representative_network is None:
        raise RuntimeError("cyclic scenario registry is empty")
    dag_rejected_cycle = False
    try:
        DAGNetworkCTM(
            links=representative_network.links,
            junctions=representative_network.junctions,
            dt=representative_network.dt,
            source_demands=representative_network.source_demands,
            sink_supplies=representative_network.sink_supplies,
        )
    except ValueError as exc:
        dag_rejected_cycle = "acyclic" in str(exc)

    root = "verification_design.cyclic_mass_smoke_stress"
    expected_contract_scalars = {
        f"{root}.status": "IMPLEMENTED_SOFTWARE_ONLY",
        f"{root}.campaign_role": CYCLIC_NETWORK_CAMPAIGN_ROLE,
        f"{root}.random_seed": CYCLIC_NETWORK_RANDOM_SEED,
        f"{root}.frozen_scenarios": CYCLIC_NETWORK_SCENARIOS,
        f"{root}.minimum_count": CYCLIC_NETWORK_MINIMUM_SCENARIOS,
        f"{root}.step_count_min": CYCLIC_NETWORK_STEP_COUNT_MIN,
        f"{root}.step_count_max": CYCLIC_NETWORK_STEP_COUNT_MAX,
        f"{root}.dt_model_time_units": CYCLIC_NETWORK_DT,
        f"{root}.duration_model_time_min": CYCLIC_NETWORK_DURATION_MODEL_TIME_MIN,
        f"{root}.duration_model_time_max": CYCLIC_NETWORK_DURATION_MODEL_TIME_MAX,
        f"{root}.duration_units": CYCLIC_NETWORK_DURATION_UNITS,
        f"{root}.calibrated_60_to_90_minute_campaign": (
            CYCLIC_NETWORK_CALIBRATED_MINUTE_CAMPAIGN
        ),
        f"{root}.shock_location": CYCLIC_NETWORK_SHOCK_LOCATION,
        f"{root}.shock_semantics": CYCLIC_NETWORK_SHOCK_SEMANTICS,
        f"{root}.minimum_active_shock_steps": (
            CYCLIC_NETWORK_MINIMUM_ACTIVE_SHOCK_STEPS
        ),
        f"{root}.minimum_post_shock_steps": (
            CYCLIC_NETWORK_MINIMUM_POST_SHOCK_STEPS
        ),
        f"{root}.frozen_input_manifest_sha256": (
            CYCLIC_NETWORK_FROZEN_INPUT_MANIFEST_SHA256
        ),
        f"{root}.network_spec.link_order_csv": ",".join(CYCLIC_NETWORK_LINK_ORDER),
        f"{root}.network_spec.link_endpoints_csv": (
            "source:null->a,ab:a->b,ba:b->a,sink:b->null"
        ),
        f"{root}.network_spec.fd_free_flow_speed": (
            CYCLIC_NETWORK_FD_FREE_FLOW_SPEED
        ),
        f"{root}.network_spec.fd_congestion_wave_speed": (
            CYCLIC_NETWORK_FD_CONGESTION_WAVE_SPEED
        ),
        f"{root}.network_spec.fd_jam_density": CYCLIC_NETWORK_FD_JAM_DENSITY,
        f"{root}.network_spec.link_length": CYCLIC_NETWORK_LINK_LENGTH,
        f"{root}.network_spec.link_n_cells": CYCLIC_NETWORK_LINK_N_CELLS,
        f"{root}.network_spec.node_order_csv": ",".join(CYCLIC_NETWORK_NODE_ORDER),
        f"{root}.network_spec.node_types_csv": ",".join(CYCLIC_NETWORK_NODE_TYPES),
        f"{root}.network_spec.node_incidence_csv": (
            "a:(source+ba)->ab,b:ab->(ba+sink)"
        ),
        f"{root}.network_spec.merge_priorities_csv": ",".join(
            str(value) for value in CYCLIC_NETWORK_MERGE_PRIORITIES
        ),
        f"{root}.network_spec.diverge_turning_ratios_csv": ",".join(
            str(value) for value in CYCLIC_NETWORK_DIVERGE_TURNING_RATIOS
        ),
        f"{root}.network_spec.dt_model_time_units": CYCLIC_NETWORK_DT,
        f"{root}.network_spec.shock_node_id": CYCLIC_NETWORK_SHOCK_NODE_ID,
        f"{root}.network_spec.shock_movement_index": (
            CYCLIC_NETWORK_SHOCK_MOVEMENT_INDEX
        ),
        f"{root}.network_spec.shock_outgoing_link": (
            CYCLIC_NETWORK_SHOCK_OUTGOING_LINK
        ),
        f"{root}.network_spec.shock_factor_placement": (
            CYCLIC_NETWORK_SHOCK_FACTOR_PLACEMENT
        ),
        f"{root}.network_spec.frozen_spec_sha256": (
            CYCLIC_NETWORK_FROZEN_SPEC_SHA256
        ),
        f"{root}.open_mass_ledger_relative_error_max": (
            CYCLIC_CONTRACT_OPEN_MASS_LEDGER_RELATIVE_ERROR_MAX
        ),
        f"{root}.software_mass_tolerance": CYCLIC_SOFTWARE_MASS_TOLERANCE,
        f"{root}.hard_density_violations_max": 0,
        f"{root}.nonfinite_state_count_max": 0,
        f"{root}.nonfinite_ledger_count_max": 0,
        f"{root}.nonfinite_flow_count_max": 0,
        f"{root}.nonfinite_node_flow_count_max": 0,
    }
    contract_consistency = audit_contract_scalars(
        URBAN_JUNCTION_CONTRACT_PATH,
        expected_contract_scalars,
    )
    manifest_sha256 = case_digest.hexdigest()
    criteria = {
        "frozen_cyclic_scenario_count_completed": CYCLIC_NETWORK_SCENARIOS == 100,
        "observed_step_count_range_matches_frozen_contract": (
            minimum_step_count == CYCLIC_NETWORK_STEP_COUNT_MIN
            and maximum_step_count == CYCLIC_NETWORK_STEP_COUNT_MAX
        ),
        "observed_duration_range_matches_frozen_contract": (
            minimum_duration_model_time == CYCLIC_NETWORK_DURATION_MODEL_TIME_MIN
            and maximum_duration_model_time == CYCLIC_NETWORK_DURATION_MODEL_TIME_MAX
        ),
        "contract_minimum_cyclic_scenarios_completed": (
            CYCLIC_NETWORK_SCENARIOS >= CYCLIC_NETWORK_MINIMUM_SCENARIOS
        ),
        "required_contract_scalar_subset_matches_runtime_cyclic_check": (
            contract_consistency["passed"]
        ),
        "every_smoke_scenario_schedules_nonempty_shock_window": (
            shock_window_scheduled_scenarios == CYCLIC_NETWORK_SCENARIOS
        ),
        "every_smoke_scenario_completes_shock_window_before_termination": (
            shock_window_completed_scenarios == CYCLIC_NETWORK_SCENARIOS
        ),
        "every_smoke_scenario_has_minimum_active_shock_steps": (
            minimum_active_shock_steps >= CYCLIC_NETWORK_MINIMUM_ACTIVE_SHOCK_STEPS
        ),
        "every_smoke_scenario_retains_post_shock_steps": (
            minimum_post_shock_steps >= CYCLIC_NETWORK_MINIMUM_POST_SHOCK_STEPS
        ),
        "shock_factor_propagates_exactly_in_every_scenario": (
            shock_factor_propagated_scenarios == CYCLIC_NETWORK_SCENARIOS
        ),
        "shock_target_has_positive_turning_support_in_every_scenario": (
            shock_target_positive_turning_scenarios == CYCLIC_NETWORK_SCENARIOS
        ),
        "every_scenario_has_positive_turning_movement_cycle": (
            positive_turning_cycle_scenarios == CYCLIC_NETWORK_SCENARIOS
        ),
        "every_scenario_topology_matches_declared_network_spec": (
            topology_fingerprint_match_scenarios == CYCLIC_NETWORK_SCENARIOS
            and len(topology_fingerprints) == 1
        ),
        "network_spec_matches_frozen_sha256": (
            network_spec_sha256 == CYCLIC_NETWORK_FROZEN_SPEC_SHA256
        ),
        "input_manifest_matches_frozen_sha256": (
            manifest_sha256 == CYCLIC_NETWORK_FROZEN_INPUT_MANIFEST_SHA256
        ),
        "cyclic_open_mass_ledger_meets_contract": (
            maximum_relative_balance_error
            <= CYCLIC_CONTRACT_OPEN_MASS_LEDGER_RELATIVE_ERROR_MAX
        ),
        "cyclic_open_mass_ledgers_close": (
            maximum_relative_balance_error <= CYCLIC_SOFTWARE_MASS_TOLERANCE
        ),
        "cyclic_stepwise_mass_ledgers_close": (
            maximum_absolute_step_residual <= CYCLIC_SOFTWARE_MASS_TOLERANCE
        ),
        "cyclic_internal_node_flows_are_conservative": (
            maximum_node_residual <= CYCLIC_SOFTWARE_MASS_TOLERANCE
        ),
        "cyclic_density_domain_is_invariant": hard_density_violations == 0,
        "cyclic_states_are_finite": nonfinite_state_count == 0,
        "cyclic_mass_ledgers_are_finite": nonfinite_ledger_count == 0,
        "cyclic_link_and_boundary_flows_are_finite": nonfinite_flow_count == 0,
        "cyclic_node_flow_records_are_finite": nonfinite_node_flow_count == 0,
        "dag_compatibility_class_still_rejects_cycles": dag_rejected_cycle,
    }
    return {
        "requirement": (
            "T1 cyclic finite-storage CTM mass-conservation smoke/stress with "
            "shock schedule and control-factor propagation checks only"
        ),
        "contract_source": "configs/physics/t1_urban_junction_contract.yaml",
        "implemented": True,
        "contract_consistency": contract_consistency,
        "calibrated_60_to_90_minute_campaign": (
            CYCLIC_NETWORK_CALIBRATED_MINUTE_CAMPAIGN
        ),
        "configuration": {
            "seed": CYCLIC_NETWORK_RANDOM_SEED,
            "scenario_count": CYCLIC_NETWORK_SCENARIOS,
            "step_count_range": [
                CYCLIC_NETWORK_STEP_COUNT_MIN,
                CYCLIC_NETWORK_STEP_COUNT_MAX,
            ],
            "duration_units": CYCLIC_NETWORK_DURATION_UNITS,
            "duration_model_time_range": [
                CYCLIC_NETWORK_DURATION_MODEL_TIME_MIN,
                CYCLIC_NETWORK_DURATION_MODEL_TIME_MAX,
            ],
            "dt": CYCLIC_NETWORK_DT,
            "campaign_role": CYCLIC_NETWORK_CAMPAIGN_ROLE,
            "topology": "source->merge->diverge->sink with diverge->merge feedback",
            "shock_location": CYCLIC_NETWORK_SHOCK_LOCATION,
            "shock_semantics": CYCLIC_NETWORK_SHOCK_SEMANTICS,
            "network_spec_sha256": network_spec_sha256,
        },
        "thresholds": {
            "contract_maximum_relative_balance_error": (
                CYCLIC_CONTRACT_OPEN_MASS_LEDGER_RELATIVE_ERROR_MAX
            ),
            "maximum_relative_balance_error": CYCLIC_SOFTWARE_MASS_TOLERANCE,
            "maximum_absolute_step_residual": CYCLIC_SOFTWARE_MASS_TOLERANCE,
            "maximum_node_conservation_residual": CYCLIC_SOFTWARE_MASS_TOLERANCE,
            "minimum_active_shock_steps": CYCLIC_NETWORK_MINIMUM_ACTIVE_SHOCK_STEPS,
            "minimum_post_shock_steps": CYCLIC_NETWORK_MINIMUM_POST_SHOCK_STEPS,
            "hard_density_violations_max": 0,
            "nonfinite_state_count_max": 0,
            "nonfinite_ledger_count_max": 0,
            "nonfinite_flow_count_max": 0,
            "nonfinite_node_flow_count_max": 0,
        },
        "metrics": {
            "input_manifest_sha256": manifest_sha256,
            "network_spec_sha256": network_spec_sha256,
            "topology_fingerprint_count": len(topology_fingerprints),
            "topology_fingerprint_match_scenarios": (
                topology_fingerprint_match_scenarios
            ),
            "positive_turning_cycle_scenarios": positive_turning_cycle_scenarios,
            "shock_target_positive_turning_scenarios": (
                shock_target_positive_turning_scenarios
            ),
            "observed_step_count_range": [minimum_step_count, maximum_step_count],
            "observed_duration_model_time_range": [
                minimum_duration_model_time,
                maximum_duration_model_time,
            ],
            "maximum_relative_balance_error": maximum_relative_balance_error,
            "maximum_absolute_step_residual": maximum_absolute_step_residual,
            "maximum_node_conservation_residual": maximum_node_residual,
            "hard_density_violations": hard_density_violations,
            "nonfinite_state_count": nonfinite_state_count,
            "nonfinite_ledger_count": nonfinite_ledger_count,
            "nonfinite_flow_count": nonfinite_flow_count,
            "nonfinite_node_flow_count": nonfinite_node_flow_count,
            "dag_rejected_same_cycle": dag_rejected_cycle,
            "shock_window_scheduled_scenarios": (
                shock_window_scheduled_scenarios
            ),
            "shock_window_completed_scenarios": (
                shock_window_completed_scenarios
            ),
            "shock_factor_propagated_scenarios": (
                shock_factor_propagated_scenarios
            ),
            "feedback_movement_positive_scenarios": (
                feedback_movement_positive_scenarios
            ),
            "feedback_movement_positive_steps": feedback_movement_positive_steps,
            "minimum_active_shock_steps": minimum_active_shock_steps,
            "minimum_post_shock_steps": minimum_post_shock_steps,
        },
        "criterion_results": criteria,
    }


def integrated_software_model_falsification_v8_record() -> dict[str, Any]:
    """Describe v8 development observations without claiming a formal replay."""

    return {
        "status": INTEGRATED_V8_STATUS,
        "implemented": True,
        "domain": "road_transportation_network_only",
        "evidence_scope": "software_model_falsification_only",
        "freeze_provenance": (
            "source_commit_development_freeze_before_outer_v8_evidence_commit"
        ),
        "evidence_identity_timepoint": (
            "source_commit_before_outer_v8_evidence_report_and_commit"
        ),
        "formal_result_source": (
            "outer_v8_evidence_report_and_commit_only"
        ),
        "specification": {
            "path": INTEGRATED_V8_SPECIFICATION_PATH,
            "sha256": INTEGRATED_V8_SPECIFICATION_SHA256,
        },
        "analysis_contract_sha256": INTEGRATED_V8_ANALYSIS_CONTRACT_SHA256,
        "arm_definition_manifest_sha256": INTEGRATED_V8_ARM_MANIFEST_SHA256,
        "arm_counts": {
            "scheduled": 28,
            "retained": 28,
            "passing_in_development": 28,
            "primary": 8,
            "cf3_robustness": 20,
        },
        "boundary_record_count": 2_814,
        "counterexamples": [
            {
                "case_id": "CF1_EXCLUSIVE_TURN_FALSE_FULL_FIFO_CASCADE",
                "development_status": "PASS",
                "endpoint_values_model_mass_units": {
                    "full_cross_fifo": 0.0,
                    "lane_specific_partial_fifo": 20.0,
                },
                "contrast_model_mass_units": 20.0,
            },
            {
                "case_id": (
                    "CF2_UNSAFE_CONFLICT_EDGE_OMISSION_FALSE_IMPROVEMENT"
                ),
                "development_status": "PASS",
                "endpoint_values_model_mass_units": {
                    "canonical_safe_alternating": 100.0,
                    "exact_edge_omission_joint_phase_negative_control": 400.0,
                },
                "contrast_model_mass_units": 300.0,
                "canonical_conflicting_positive_capacity_events": 0,
                "negative_control_conflicting_positive_capacity_events": 40,
                "negative_control_is_control_evidence": False,
            },
            {
                "case_id": "CF3_CYCLE_FEEDBACK_REVERSES_DAG_POLICY_CONCLUSION",
                "development_status": "PASS",
                "primary_delta_candidate_minus_baseline_model_mass_units": {
                    "DAG": 12.764321460730002,
                    "CYCLE": -10.816666481762866,
                },
                "robustness_delta_candidate_minus_baseline_model_mass_units": {
                    "beta_075_h40": {
                        "DAG": 11.046817413241797,
                        "CYCLE": -11.01425778464801,
                    },
                    "beta_085_h40": {
                        "DAG": 14.550864204302457,
                        "CYCLE": -10.550552447441135,
                    },
                    "beta_075_h45": {
                        "DAG": 35.111575823479996,
                        "CYCLE": -11.5333807424621,
                    },
                    "beta_080_h45": {
                        "DAG": 39.08003063258769,
                        "CYCLE": -10.728962689030254,
                    },
                    "beta_085_h45": {
                        "DAG": 43.15553019543188,
                        "CYCLE": -9.818269053490496,
                    },
                },
            },
        ],
        "development_integrity_observations": {
            "analysis_contract_sha256": (
                INTEGRATED_V8_ANALYSIS_CONTRACT_SHA256
            ),
            "arm_definition_manifest_sha256": (
                INTEGRATED_V8_ARM_MANIFEST_SHA256
            ),
            "development_report_content_sha256": (
                INTEGRATED_V8_DEVELOPMENT_REPORT_SHA256
            ),
            "development_report_content_role": (
                INTEGRATED_V8_DEVELOPMENT_REPORT_SHA256_ROLE
            ),
            "maximum_hard_constraint_violation_count": 0,
            "maximum_relative_mass_error": 3.6675925466382136e-16,
            "maximum_absolute_step_residual": 7.194245199571014e-14,
            "maximum_absolute_cumulative_residual": 2.0605739337042905e-13,
        },
        "time_basis": "model_time_units",
        "seconds_per_model_time_unit": None,
        "duration_minutes": None,
        "physical_calibration_status": "BLOCKED",
        "formal_replay": {
            "status": "NOT_RUN",
            "status_timepoint": "source_commit_freeze",
            "claimed": False,
            "formal_result_source": (
                "outer_v8_evidence_report_and_commit_only"
            ),
        },
        "external_preregistration": False,
        "claim_support": {
            "empirical_cascade": False,
            "causal_intervention": False,
            "G3_gate_passage": False,
            "GP2_gate_passage": False,
            "nature_or_priority_subjournal_readiness": False,
        },
    }


def remaining_urban_junction_scope_record() -> dict[str, Any]:
    """Describe only the calibrated physical/empirical campaign blocker."""

    return {
        "check_id": "T1_URBAN_JUNCTION_INTEGRATED_FALSIFICATION",
        "required_for_implemented_scope": False,
        "status": "BLOCKED",
        "requirement": (
            "calibrated physical and empirical urban-road-network campaign"
        ),
        "contract_source": "configs/physics/t1_urban_junction_contract.yaml",
        "implemented": False,
        "reason": (
            "The integrated road-network software-model falsification v8 is "
            "the separate required PASS check and is not blocked by this "
            "record. This record covers only the absent real road topology, "
            "demand, signal timing, incident/event, and physical-time "
            "calibration campaign, together with external validation."
        ),
        "gate_effect": (
            "Do not claim empirical or causal evidence, G3 or GP2 passage, "
            "field-control validity, or Nature-level publication readiness."
        ),
        "unblock_requires": [
            (
                "real road-network topology, demand, signal-timing, "
                "incident/event, and physical-time calibration data"
            ),
            (
                "at least 100 independent frozen physical 60--90-minute "
                "scenarios with the registered endpoints and event contracts"
            ),
            (
                "independent external validation and genuine PHY/MATH/STAT/PI "
                "content-hash signoff after G2"
            ),
        ],
    }
