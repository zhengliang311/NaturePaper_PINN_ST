"""Exact-rational cross-validation for the frozen partial-FIFO contract.

This module owns deterministic test-case generation and comparison metrics.
The exact arithmetic itself lives in :mod:`cascade_pinn.reference` and does
not import NumPy or production physics.  Results here are software evidence,
not an independent-human replication or a scientific gate decision.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import math
import random
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np

from cascade_pinn.physics.general_junction import general_full_fifo_junction
from cascade_pinn.physics.partial_fifo import (
    mutual_restriction_partial_fifo_junction,
)
from cascade_pinn.reference.partial_fifo_fraction import (
    PartialFIFOFractionResult,
    mutual_restriction_partial_fifo_fraction_oracle,
)
from cascade_pinn.verification.contract_consistency import (
    URBAN_JUNCTION_CONTRACT_PATH,
    audit_contract_scalars,
)
from cascade_pinn.verification.source_independence import (
    audit_source_dependencies,
)


PARTIAL_FIFO_EXACT_RANDOM_SEED = 8_260_031
PARTIAL_FIFO_EXACT_TRIALS = 240
PARTIAL_FIFO_EXACT_REGISTERED_TRIALS = 240
PARTIAL_FIFO_EXACT_FROZEN_UNIQUE_CASES = 240
STRICT_EVENT_ORDERING_ULP_OFFSETS = (-65, -63, -8, -1, 0, 1, 8, 63, 65)
STRICT_EVENT_ORDERING_ULP_OFFSETS_CSV = "-65,-63,-8,-1,0,1,8,63,65"
PARTIAL_FIFO_EXACT_MINIMUM_TRIALS = 200
PARTIAL_FIFO_EXACT_TOLERANCE = 5.0e-12
PARTIAL_FIFO_EXACT_HARD_FLOW_CONSTRAINT_VIOLATIONS_MAX = 0
FROZEN_INPUT_MANIFEST_SHA256 = (
    "853ac4afbc19e55823b59b50b7cde800602b5acb3e40903ab8616fb826113a12"
)

F = Fraction
Interval = tuple[F, F]
IntervalTensor = tuple[tuple[tuple[Interval, ...], ...], ...]


@dataclass(frozen=True, slots=True)
class _Case:
    demands: tuple[F, ...]
    ratios: tuple[tuple[F, ...], ...]
    priorities: tuple[F, ...]
    supplies: tuple[F, ...]
    intervals: IntervalTensor


def _intervals(
    incoming_count: int,
    outgoing_count: int,
    *,
    off_diagonal: Interval = (F(0), F(0)),
) -> list[list[list[Interval]]]:
    result = [
        [
            [off_diagonal for _ in range(outgoing_count)]
            for _ in range(outgoing_count)
        ]
        for _ in range(incoming_count)
    ]
    for incoming in range(incoming_count):
        for outgoing in range(outgoing_count):
            result[incoming][outgoing][outgoing] = (F(0), F(1))
    return result


def _freeze_intervals(values: list[list[list[Interval]]]) -> IntervalTensor:
    return tuple(
        tuple(tuple(tuple(interval) for interval in affected) for affected in blockers)
        for blockers in values
    )


def _strict_event_ordering_family(offset: int) -> str:
    if offset < 0:
        suffix = f"minus_{abs(offset)}_ulp"
    elif offset > 0:
        suffix = f"plus_{offset}_ulp"
    else:
        suffix = "exact"
    return f"strict_event_ordering_{suffix}"


def _fraction_at_ulp_offset(value: F, offset: int) -> F:
    shifted = float(value)
    target = -math.inf if offset < 0 else math.inf
    for _ in range(abs(offset)):
        shifted = math.nextafter(shifted, target)
    return F.from_float(shifted)


def _strict_event_ordering_offset_for_trial(trial: int) -> int | None:
    index = trial - (PARTIAL_FIFO_EXACT_TRIALS - len(STRICT_EVENT_ORDERING_ULP_OFFSETS))
    return STRICT_EVENT_ORDERING_ULP_OFFSETS[index] if index >= 0 else None


def _random_ratios(
    rng: random.Random,
    incoming_count: int,
    outgoing_count: int,
) -> tuple[tuple[F, ...], ...]:
    rows: list[tuple[F, ...]] = []
    for _ in range(incoming_count):
        weights = [rng.randrange(0, 10) for _ in range(outgoing_count)]
        if not any(weights):
            weights[rng.randrange(outgoing_count)] = 1
        total = sum(weights)
        rows.append(tuple(F(weight, total) for weight in weights))
    return tuple(rows)


def _random_partial_intervals(
    rng: random.Random,
    incoming_count: int,
    outgoing_count: int,
) -> IntervalTensor:
    grid = (F(0), F(1, 4), F(1, 2), F(3, 4), F(1))
    values = _intervals(incoming_count, outgoing_count)
    for incoming in range(incoming_count):
        for blocker in range(outgoing_count):
            for affected in range(outgoing_count):
                if blocker == affected:
                    continue
                left_index = rng.randrange(len(grid))
                right_index = rng.randrange(left_index, len(grid))
                values[incoming][blocker][affected] = (
                    grid[left_index],
                    grid[right_index],
                )
    return _freeze_intervals(values)


def _random_case(rng: random.Random, trial: int, *, zero_supply: bool) -> _Case:
    incoming_count = 2 + rng.randrange(2)
    outgoing_count = 2 + rng.randrange(2)
    scale = (F(1, 100), F(1, 10), F(1), F(10), F(100))[trial % 5]
    demands = tuple(F(rng.randrange(1, 81)) * scale for _ in range(incoming_count))
    priorities = tuple(F(rng.randrange(1, 8)) for _ in range(incoming_count))
    supplies = [F(rng.randrange(4, 121)) * scale for _ in range(outgoing_count)]
    if zero_supply:
        supplies[0] = F(0)
    return _Case(
        demands=demands,
        ratios=_random_ratios(rng, incoming_count, outgoing_count),
        priorities=priorities,
        supplies=tuple(supplies),
        intervals=_random_partial_intervals(rng, incoming_count, outgoing_count),
    )


def _case_for_trial(rng: random.Random, trial: int) -> _Case:
    nonbinding_trial = (
        PARTIAL_FIFO_EXACT_TRIALS - len(STRICT_EVENT_ORDERING_ULP_OFFSETS) - 1
    )
    if trial == nonbinding_trial:
        blocker_ratio = F(1, 10**15)
        low_priority = F(1, 10**8)
        supply_margin = F(1, 10**14)
        values = _intervals(2, 2)
        values[1][0][1] = (F(0), F(1))
        return _Case(
            demands=(F(1), F(1)),
            ratios=((F(1), F(0)), (blocker_ratio, F(1) - blocker_ratio)),
            priorities=(F(1), low_priority),
            supplies=(
                (F(1) + low_priority * blocker_ratio)
                * (F(1) + supply_margin),
                F(10),
            ),
            intervals=_freeze_intervals(values),
        )

    ordering_offset = _strict_event_ordering_offset_for_trial(trial)
    if ordering_offset is not None:
        blocker_ratio = F(1, 2**20)
        low_priority = F(1, 2**20)
        receiving_rate = F(1) + low_priority * blocker_ratio
        values = _intervals(2, 2)
        values[1][0][1] = (F(0), F(1))
        return _Case(
            demands=(F(1), F(1)),
            ratios=((F(1), F(0)), (blocker_ratio, F(1) - blocker_ratio)),
            priorities=(F(1), low_priority),
            supplies=(
                _fraction_at_ulp_offset(receiving_rate, ordering_offset),
                F(10),
            ),
            intervals=_freeze_intervals(values),
        )

    family = trial % 6
    scale = (F(1, 100), F(1, 10), F(1), F(10), F(100))[trial % 5]
    variant = F(1 + trial // 6, 1000)
    if family == 0:
        values = _intervals(2, 3)
        values[0][0][1] = (F(0), F(1, 2))
        values[0][0][2] = (F(0), F(1, 4))
        values[0][1][2] = (F(1, 2), F(3, 4))
        return _Case(
            demands=(F(120) * scale, (F(12) + variant) * scale),
            ratios=((F(1, 4), F(1, 4), F(1, 2)), (F(0), F(0), F(1))),
            priorities=(F(1), F(1)),
            supplies=(F(5) * scale, F(10) * scale, F(200) * scale),
            intervals=_freeze_intervals(values),
        )
    if family == 1:
        values = _intervals(2, 3)
        values[0][0][2] = (F(0), F(1, 2))
        values[0][1][2] = (F(1, 4), F(3, 4))
        return _Case(
            demands=(F(100) * scale, (F(16) + variant) * scale),
            ratios=((F(1, 4), F(1, 4), F(1, 2)), (F(0), F(0), F(1))),
            priorities=(F(1), F(1)),
            supplies=(F(0), F(0), F(200) * scale),
            intervals=_freeze_intervals(values),
        )
    if family == 2:
        return _random_case(rng, trial, zero_supply=True)
    if family == 3:
        values = _intervals(2, 2)
        values[1][0][1] = (F(0), F(1, 2))
        return _Case(
            demands=(F(0), (F(100) + variant) * scale),
            ratios=((F(1, 2), F(1, 2)), (F(1, 2), F(1, 2))),
            priorities=(F(3), F(1)),
            supplies=(F(0), F(100) * scale),
            intervals=_freeze_intervals(values),
        )
    if family == 4:
        values = _intervals(2, 2, off_diagonal=(F(0), F(1)))
        simultaneous_time = F(1, 4) + variant
        return _Case(
            demands=(F(2) * scale, F(4) * scale),
            ratios=((F(1), F(0)), (F(0), F(1))),
            priorities=(F(1), F(3)),
            supplies=(
                simultaneous_time * scale,
                F(3) * simultaneous_time * scale,
            ),
            intervals=_freeze_intervals(values),
        )
    return _random_case(rng, trial, zero_supply=False)


def _fraction_payload(value: F) -> list[int]:
    return [value.numerator, value.denominator]


def _case_payload(case: _Case) -> dict[str, Any]:
    return {
        "demands": [_fraction_payload(value) for value in case.demands],
        "ratios": [
            [_fraction_payload(value) for value in row] for row in case.ratios
        ],
        "priorities": [_fraction_payload(value) for value in case.priorities],
        "supplies": [_fraction_payload(value) for value in case.supplies],
        "intervals": [
            [
                [
                    [_fraction_payload(endpoint) for endpoint in interval]
                    for interval in affected
                ]
                for affected in blockers
            ]
            for blockers in case.intervals
        ],
    }


def _float_inputs(case: _Case) -> tuple[np.ndarray, ...]:
    return (
        np.asarray([float(value) for value in case.demands], dtype=np.float64),
        np.asarray(
            [[float(value) for value in row] for row in case.ratios],
            dtype=np.float64,
        ),
        np.asarray([float(value) for value in case.priorities], dtype=np.float64),
        np.asarray([float(value) for value in case.supplies], dtype=np.float64),
        np.asarray(case.intervals, dtype=np.float64),
    )


def _exact_array(result: PartialFIFOFractionResult) -> np.ndarray:
    return np.asarray(
        [[float(value) for value in row] for row in result.movement_flows],
        dtype=np.float64,
    )


def _no_cross_intervals(case: _Case) -> IntervalTensor:
    return _freeze_intervals(_intervals(len(case.demands), len(case.supplies)))


def _all_full_fifo(case: _Case) -> bool:
    for incoming in range(len(case.demands)):
        for blocker in range(len(case.supplies)):
            for affected in range(len(case.supplies)):
                if blocker != affected and case.intervals[incoming][blocker][affected] != (
                    F(0),
                    F(1),
                ):
                    return False
    return True


def _active_overlap(case: _Case, result: PartialFIFOFractionResult) -> bool:
    saturated = set(result.saturated_outputs)
    for incoming, row in enumerate(result.movement_flows):
        oriented = tuple(
            case.demands[incoming] * ratio for ratio in case.ratios[incoming]
        )
        blockers = [
            output
            for output in saturated
            if row[output] < oriented[output]
        ]
        for first_index, first in enumerate(blockers):
            for second in blockers[first_index + 1 :]:
                for affected in range(len(case.supplies)):
                    if affected in (first, second):
                        continue
                    left = max(
                        case.intervals[incoming][first][affected][0],
                        case.intervals[incoming][second][affected][0],
                    )
                    right = min(
                        case.intervals[incoming][first][affected][1],
                        case.intervals[incoming][second][affected][1],
                    )
                    if left < right and row[affected] < oriented[affected]:
                        return True
    return False


def _successive_output_saturation(result: PartialFIFOFractionResult) -> bool:
    event_indices = [
        index
        for index, event in enumerate(result.events)
        if event.output_saturation_events
    ]
    return len(event_indices) >= 2


def partial_fifo_exact_cross_validation_check() -> dict[str, Any]:
    """Compare production partial FIFO with 240 exact-rational cases."""

    rng = random.Random(PARTIAL_FIFO_EXACT_RANDOM_SEED)
    digest = hashlib.sha256()
    unique_cases: set[bytes] = set()
    maximum_difference = 0.0
    maximum_difference_trial = -1
    maximum_conservation_residual = 0.0
    maximum_full_fifo_difference = 0.0
    hard_violations = 0
    family_counts = {
        "multi_input_multi_output": 0,
        "zero_demand": 0,
        "zero_supply": 0,
        "full_fifo_degeneration": 0,
        "realized_non_diagonal_partial_blocking": 0,
        "active_interval_overlap": 0,
        "successive_output_saturation": 0,
        "atomic_simultaneous_event": 0,
        "strict_event_ordering_later_nonbinding": 0,
        **{
            _strict_event_ordering_family(offset): 0
            for offset in STRICT_EVENT_ORDERING_ULP_OFFSETS
        },
    }
    family_witness_trials: dict[str, int] = {}
    termination_counts: dict[str, int] = {}

    for trial in range(PARTIAL_FIFO_EXACT_TRIALS):
        case = _case_for_trial(rng, trial)
        payload = json.dumps(
            {"trial": trial, **_case_payload(case)},
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        digest.update(payload)
        digest.update(b"\n")
        unique_cases.add(
            json.dumps(
                _case_payload(case),
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
        )

        exact = mutual_restriction_partial_fifo_fraction_oracle(
            case.demands,
            case.ratios,
            case.priorities,
            case.supplies,
            case.intervals,
        )
        demands, ratios, priorities, supplies, intervals = _float_inputs(case)
        production = mutual_restriction_partial_fifo_junction(
            demands,
            ratios,
            priorities,
            supplies,
            intervals,
        )
        expected = _exact_array(exact)
        flow_scale = max(
            float(np.max(demands)),
            float(np.max(supplies)),
            np.finfo(np.float64).tiny,
        )
        difference = float(np.max(np.abs(production.movement_flows - expected))) / flow_scale
        if difference > maximum_difference:
            maximum_difference = difference
            maximum_difference_trial = trial
        normalized_conservation = abs(production.conservation_residual) / flow_scale
        maximum_conservation_residual = max(
            maximum_conservation_residual,
            normalized_conservation,
        )
        tolerance = PARTIAL_FIFO_EXACT_TOLERANCE * flow_scale
        oriented_demands = demands[:, None] * ratios
        hard_violations += int(np.count_nonzero(production.movement_flows < 0.0))
        hard_violations += int(
            np.count_nonzero(production.movement_flows > oriented_demands + tolerance)
        )
        hard_violations += int(
            np.count_nonzero(production.incoming_flows > demands + tolerance)
        )
        hard_violations += int(
            np.count_nonzero(production.outgoing_flows > supplies + tolerance)
        )
        hard_violations += int(exact.conservation_residual != 0)
        hard_violations += int(normalized_conservation > PARTIAL_FIFO_EXACT_TOLERANCE)

        no_cross = mutual_restriction_partial_fifo_fraction_oracle(
            case.demands,
            case.ratios,
            case.priorities,
            case.supplies,
            _no_cross_intervals(case),
        )
        flags = {
            "multi_input_multi_output": (
                len(case.demands) >= 2 and len(case.supplies) >= 2
            ),
            "zero_demand": any(value == 0 for value in case.demands),
            "zero_supply": any(value == 0 for value in case.supplies),
            "full_fifo_degeneration": _all_full_fifo(case),
            "realized_non_diagonal_partial_blocking": (
                exact.movement_flows != no_cross.movement_flows
            ),
            "active_interval_overlap": _active_overlap(case, exact),
            "successive_output_saturation": _successive_output_saturation(exact),
            "atomic_simultaneous_event": any(
                len(event.input_horizon_events) + len(event.output_saturation_events)
                >= 2
                for event in exact.events
            ),
        }
        nonbinding_trial = (
            PARTIAL_FIFO_EXACT_TRIALS
            - len(STRICT_EVENT_ORDERING_ULP_OFFSETS)
            - 1
        )
        flags["strict_event_ordering_later_nonbinding"] = trial == nonbinding_trial
        ordering_offset = _strict_event_ordering_offset_for_trial(trial)
        if ordering_offset is not None:
            flags[_strict_event_ordering_family(ordering_offset)] = True
        for family, present in flags.items():
            if present:
                family_counts[family] += 1
                family_witness_trials.setdefault(family, trial)

        if flags["full_fifo_degeneration"]:
            general = general_full_fifo_junction(
                demands,
                ratios,
                priorities,
                supplies,
            )
            full_difference = float(
                np.max(np.abs(production.movement_flows - general.movement_flows))
            ) / flow_scale
            maximum_full_fifo_difference = max(
                maximum_full_fifo_difference,
                full_difference,
            )

        termination_counts[exact.termination] = (
            termination_counts.get(exact.termination, 0) + 1
        )

    oracle_path = (
        Path(__file__).resolve().parents[1]
        / "reference"
        / "partial_fifo_fraction.py"
    ).resolve()
    production_path = (
        Path(__file__).resolve().parents[1]
        / "physics"
        / "partial_fifo.py"
    ).resolve()
    oracle_source = oracle_path.read_text(encoding="utf-8")
    production_source = production_path.read_text(encoding="utf-8")
    dependency_audit = audit_source_dependencies(
        oracle_source,
        allowed_import_roots={"__future__", "dataclasses", "fractions", "typing"},
        forbidden_identifiers={"mutual_restriction_partial_fifo_junction"},
    )
    production_audit = audit_source_dependencies(
        production_source,
        allowed_import_roots={"__future__", "dataclasses", "math", "numpy"},
        forbidden_identifiers={"mutual_restriction_partial_fifo_fraction_oracle"},
    )
    runtime_oracle_source = inspect.getsourcefile(
        mutual_restriction_partial_fifo_fraction_oracle
    )
    runtime_production_source = inspect.getsourcefile(
        mutual_restriction_partial_fifo_junction
    )
    runtime_origins_match = (
        runtime_oracle_source is not None
        and Path(runtime_oracle_source).resolve() == oracle_path
        and runtime_production_source is not None
        and Path(runtime_production_source).resolve() == production_path
    )
    oracle_path_is_separate = (
        dependency_audit.passed and production_audit.passed and runtime_origins_match
    )
    manifest_sha256 = digest.hexdigest()
    family_coverage = all(count > 0 for count in family_counts.values())
    contract_consistency = audit_contract_scalars(
        URBAN_JUNCTION_CONTRACT_PATH,
        {
            (
                "verification_design.exact_rational_partial_fifo_reference."
                "random_seed"
            ): PARTIAL_FIFO_EXACT_RANDOM_SEED,
            (
                "verification_design.exact_rational_partial_fifo_reference."
                "frozen_input_manifest_sha256"
            ): FROZEN_INPUT_MANIFEST_SHA256,
            (
                "verification_design.exact_rational_partial_fifo_reference."
                "strict_event_ordering_ulp_offsets_csv"
            ): STRICT_EVENT_ORDERING_ULP_OFFSETS_CSV,
            (
                "verification_design.exact_rational_partial_fifo_reference."
                "minimum_cases"
            ): PARTIAL_FIFO_EXACT_MINIMUM_TRIALS,
            (
                "verification_design.exact_rational_partial_fifo_reference."
                "frozen_cases"
            ): PARTIAL_FIFO_EXACT_TRIALS,
            (
                "verification_design.exact_rational_partial_fifo_reference."
                "frozen_unique_cases"
            ): PARTIAL_FIFO_EXACT_FROZEN_UNIQUE_CASES,
            (
                "verification_design.exact_rational_partial_fifo_reference."
                "maximum_normalized_flow_difference"
            ): PARTIAL_FIFO_EXACT_TOLERANCE,
            (
                "verification_design.exact_rational_partial_fifo_reference."
                "hard_flow_constraint_violations_max"
            ): PARTIAL_FIFO_EXACT_HARD_FLOW_CONSTRAINT_VIOLATIONS_MAX,
        },
    )
    criteria = {
        "frozen_trial_count_completed": (
            PARTIAL_FIFO_EXACT_TRIALS == PARTIAL_FIFO_EXACT_REGISTERED_TRIALS
        ),
        "minimum_trial_count_completed": (
            PARTIAL_FIFO_EXACT_TRIALS >= PARTIAL_FIFO_EXACT_MINIMUM_TRIALS
        ),
        "frozen_unique_case_count_completed": (
            len(unique_cases) == PARTIAL_FIFO_EXACT_FROZEN_UNIQUE_CASES
        ),
        "required_contract_scalar_subset_matches_runtime_exact_check": (
            contract_consistency["passed"]
        ),
        "input_manifest_matches_frozen_sha256": (
            manifest_sha256 == FROZEN_INPUT_MANIFEST_SHA256
        ),
        "required_case_families_covered": family_coverage,
        "production_matches_exact_fraction_reference": (
            maximum_difference <= PARTIAL_FIFO_EXACT_TOLERANCE
        ),
        "full_fifo_degenerations_match_general_solver": (
            maximum_full_fifo_difference <= PARTIAL_FIFO_EXACT_TOLERANCE
        ),
        "production_conservation_within_tolerance": (
            maximum_conservation_residual <= PARTIAL_FIFO_EXACT_TOLERANCE
        ),
        "no_hard_flow_constraint_violation": (
            hard_violations
            <= PARTIAL_FIFO_EXACT_HARD_FLOW_CONSTRAINT_VIOLATIONS_MAX
        ),
        "exact_reference_has_no_numpy_or_production_solver_path": (
            oracle_path_is_separate
        ),
        "runtime_callables_match_audited_source_files": runtime_origins_match,
        "production_has_no_reference_oracle_import_or_call": production_audit.passed,
    }
    return {
        "requirement": "T1 exact-rational partial-FIFO executable reference",
        "contract_source": (
            "configs/physics/t1_urban_junction_contract.yaml#"
            "verification_design.exact_rational_partial_fifo_reference"
        ),
        "implemented": True,
        "contract_consistency": contract_consistency,
        "network_integration": "BLOCKED_SEPARATE_SCOPE",
        "independence": {
            "exact_arithmetic_code_path": oracle_path_is_separate,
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
            "seed": PARTIAL_FIFO_EXACT_RANDOM_SEED,
            "trials": PARTIAL_FIFO_EXACT_TRIALS,
            "minimum_trials": PARTIAL_FIFO_EXACT_MINIMUM_TRIALS,
            "frozen_unique_cases": PARTIAL_FIFO_EXACT_FROZEN_UNIQUE_CASES,
            "strict_event_ordering_ulp_offsets": list(
                STRICT_EVENT_ORDERING_ULP_OFFSETS
            ),
            "rational_interval_grid": ["0", "1/4", "1/2", "3/4", "1"],
            "maximum_incoming_links": 3,
            "maximum_outgoing_links": 3,
        },
        "thresholds": {
            "maximum_normalized_flow_difference": PARTIAL_FIFO_EXACT_TOLERANCE,
            "maximum_normalized_conservation_residual": (
                PARTIAL_FIFO_EXACT_TOLERANCE
            ),
            "hard_flow_constraint_violations_max": (
                PARTIAL_FIFO_EXACT_HARD_FLOW_CONSTRAINT_VIOLATIONS_MAX
            ),
        },
        "metrics": {
            "input_manifest_sha256": manifest_sha256,
            "unique_canonical_case_count": len(unique_cases),
            "family_counts": family_counts,
            "family_witness_trials": family_witness_trials,
            "termination_counts": termination_counts,
            "maximum_normalized_flow_difference": maximum_difference,
            "maximum_difference_trial": maximum_difference_trial,
            "maximum_normalized_production_conservation_residual": (
                maximum_conservation_residual
            ),
            "maximum_normalized_full_fifo_degenerate_difference": (
                maximum_full_fifo_difference
            ),
            "hard_flow_constraint_violations": hard_violations,
        },
        "criterion_results": criteria,
    }
