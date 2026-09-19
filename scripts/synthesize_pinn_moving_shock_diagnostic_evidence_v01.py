"""Combine three completed moving-shock diagnostic summaries without solving.

The module deliberately depends only on the Python standard library.  It reads
the existing qualification, arithmetic-certificate and continuum-comparator
JSON summaries and writes one new JSON decision.  It never mutates an input.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONTRACT = (
    ROOT
    / "configs"
    / "physics"
    / "pinn_moving_shock_diagnostic_evidence_synthesis_v0.1.json"
)


def _load_json_object(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain one JSON object")
    return value


def _reason(reasons: list[str], code: str, condition: bool) -> None:
    if condition and code not in reasons:
        reasons.append(code)


def _check_identity_and_decision(
    *,
    name: str,
    summary: dict[str, Any],
    expected: dict[str, Any],
    reasons: list[str],
) -> None:
    for field in ("schema_version", "experiment_id", "source_revision", "status"):
        _reason(
            reasons,
            f"{name.upper()}_{field.upper()}_MISMATCH",
            summary.get(field) != expected[field],
        )

    decision = summary.get("decision")
    if not isinstance(decision, dict):
        _reason(reasons, f"{name.upper()}_DECISION_MISSING", True)
        return
    for field, value in expected["decision_flags"].items():
        _reason(
            reasons,
            f"{name.upper()}_{field.upper()}_MISMATCH",
            decision.get(field) != value,
        )


def _validate_contract(contract: dict[str, Any]) -> None:
    policy = contract["execution_policy"]
    required_zero = ("solver_calls", "training_runs", "optimizer_steps", "backward_passes")
    if any(policy.get(field) != 0 for field in required_zero):
        raise ValueError("synthesis contract must have zero numerical and training budget")
    if policy.get("remote_computation") is not False:
        raise ValueError("synthesis contract cannot authorize remote computation")
    if policy.get("rewrite_input_summaries") is not False:
        raise ValueError("synthesis contract cannot rewrite input summaries")
    if policy.get("create_hashes") is not False:
        raise ValueError("synthesis contract cannot create hashes")

    qualified = contract["decision"]["qualified_flags"]
    unresolved = contract["decision"]["unresolved_flags"]
    required_false = (
        "existing_pinn_output_reevaluation_authorized",
        "prior_qualification_records_mutated",
        "prior_pinn_conclusion_changed",
        "gp1_decision_authorized",
        "pinn_training_authorized",
        "publication_claim_authorized",
    )
    if qualified.get("prospective_diagnostic_use_authorized") is not True:
        raise ValueError("qualified synthesis must authorize only prospective diagnostic use")
    if any(qualified.get(field) is not False for field in required_false):
        raise ValueError("qualified synthesis exceeds the permitted decision boundary")
    if unresolved.get("prospective_diagnostic_use_authorized") is not False:
        raise ValueError("unresolved synthesis cannot authorize diagnostic use")
    if any(unresolved.get(field) is not False for field in required_false):
        raise ValueError("unresolved synthesis exceeds the permitted decision boundary")


def synthesize_evidence(
    contract: dict[str, Any],
    qualification: dict[str, Any],
    arithmetic_certificate: dict[str, Any],
    continuum_comparator: dict[str, Any],
) -> dict[str, Any]:
    """Return a deterministic suite-level decision from three JSON summaries."""

    _validate_contract(contract)
    reasons: list[str] = []
    expected_inputs = contract["expected_inputs"]
    _check_identity_and_decision(
        name="qualification",
        summary=qualification,
        expected=expected_inputs["qualification"],
        reasons=reasons,
    )
    _check_identity_and_decision(
        name="arithmetic_certificate",
        summary=arithmetic_certificate,
        expected=expected_inputs["arithmetic_certificate"],
        reasons=reasons,
    )
    _check_identity_and_decision(
        name="continuum_comparator",
        summary=continuum_comparator,
        expected=expected_inputs["continuum_comparator"],
        reasons=reasons,
    )

    coverage = contract["coverage_contract"]
    expected_scenarios = set(contract["scope"]["scenario_ids"])
    expected_cells = set(contract["scope"]["finite_volume_cell_counts"])

    qualification_planned_budget = qualification.get("planned_budget")
    qualification_observed_budget = qualification.get("observed_budget")
    qualification_budget_matches = (
        isinstance(qualification_planned_budget, dict)
        and bool(qualification_planned_budget)
        and isinstance(qualification_observed_budget, dict)
        and bool(qualification_observed_budget)
        and qualification_planned_budget == qualification_observed_budget
    )
    _reason(
        reasons,
        "QUALIFICATION_BUDGET_MISMATCH",
        not qualification_budget_matches,
    )

    routes = qualification.get("routes", {})
    analytic = routes.get("analytic_discontinuity", {})
    smooth = routes.get("smooth_field", {})
    finite_volume = routes.get("finite_volume", {})
    _reason(
        reasons,
        "ANALYTIC_ROUTE_NOT_QUALIFIED",
        analytic.get("status") != coverage["analytic_route_status"],
    )
    _reason(
        reasons,
        "SMOOTH_ROUTE_NOT_QUALIFIED",
        smooth.get("status") != coverage["smooth_route_status"],
    )

    native_failures = set(finite_volume.get("native_failures", []))
    mesh_indeterminate = set(finite_volume.get("mesh_indeterminate_scenarios", []))
    expected_native_failures = set(coverage["finite_volume_native_failure_keys"])
    expected_mesh_indeterminate = set(
        coverage["finite_volume_mesh_indeterminate_scenarios"]
    )
    _reason(
        reasons,
        "FINITE_VOLUME_NATIVE_FAILURE_SET_MISMATCH",
        native_failures != expected_native_failures,
    )
    _reason(
        reasons,
        "FINITE_VOLUME_MESH_INDETERMINATE_SET_MISMATCH",
        mesh_indeterminate != expected_mesh_indeterminate,
    )

    finite_volume_rows = finite_volume.get("rows", [])
    observed_grid_keys: set[str] = set()
    observed_positive_counts: dict[str, int] = {}
    observed_grid_count = 0
    observed_scenario_ids: list[Any] = []
    for row in finite_volume_rows:
        scenario_id = row.get("scenario_id")
        observed_scenario_ids.append(scenario_id)
        for grid in row.get("grids", []):
            cells = grid.get("cells")
            key = f"{scenario_id}:{cells}"
            observed_grid_keys.add(key)
            observed_grid_count += 1
            _reason(
                reasons,
                "FINITE_VOLUME_NATIVE_FLUX_IDENTITY_FAILURE",
                grid.get("native_flux_identity") is not True,
            )
            _reason(
                reasons,
                "FINITE_VOLUME_MASS_FAILURE_PRESENT",
                grid.get("mass_failure_control_volumes") != 0,
            )
            positive_count = grid.get("resolved_positive_entropy_control_volumes")
            valid_positive_count = type(positive_count) is int and positive_count >= 0
            _reason(
                reasons,
                "FINITE_VOLUME_POSITIVE_COUNT_INVALID",
                not valid_positive_count,
            )
            if valid_positive_count and positive_count > 0:
                observed_positive_counts[key] = positive_count
    expected_grid_keys = {
        f"{scenario_id}:{cells}"
        for scenario_id in expected_scenarios
        for cells in expected_cells
    }
    _reason(
        reasons,
        "FINITE_VOLUME_GRID_COVERAGE_MISMATCH",
        observed_grid_keys != expected_grid_keys
        or observed_grid_count != len(expected_grid_keys)
        or len(observed_scenario_ids) != len(expected_scenarios)
        or set(observed_scenario_ids) != expected_scenarios,
    )
    expected_positive_counts = {
        str(key): int(value)
        for key, value in coverage[
            "finite_volume_native_positive_control_volume_counts"
        ].items()
    }
    _reason(
        reasons,
        "FINITE_VOLUME_POSITIVE_COUNT_SET_MISMATCH",
        observed_positive_counts != expected_positive_counts
        or set(expected_positive_counts) != native_failures,
    )

    certificate_planned_budget = arithmetic_certificate.get("planned_budget")
    certificate_observed_budget = arithmetic_certificate.get("observed_budget")
    _reason(
        reasons,
        "ARITHMETIC_CERTIFICATE_BUDGET_MISSING",
        not isinstance(certificate_planned_budget, dict)
        or not certificate_planned_budget
        or not isinstance(certificate_observed_budget, dict)
        or not certificate_observed_budget,
    )
    _reason(
        reasons,
        "ARITHMETIC_CERTIFICATE_BUDGET_EXCEEDED",
        arithmetic_certificate.get("budget_within_limits") is not True,
    )
    _reason(
        reasons,
        "ARITHMETIC_CERTIFICATE_UNRESOLVED_ENTROPY",
        arithmetic_certificate.get("unresolved_entropy_scenarios") != [],
    )
    certificate_coverage: set[str] = set()
    certificate_positive_counts: dict[str, int] = {}
    certificate_candidate_counts: dict[str, int] = {}
    expected_candidate_counts = {
        str(key): int(value)
        for key, value in coverage[
            "finite_volume_legacy_positive_candidate_counts"
        ].items()
    }
    certificate_rows = arithmetic_certificate.get("entropy_certificates", [])
    for row in certificate_rows:
        key = f"{row.get('scenario_id')}:{row.get('cells')}"
        if row.get("classification") == coverage["certificate_classification"]:
            certificate_coverage.add(key)
        expected_count = expected_positive_counts.get(key)
        row_counts = (
            row.get("expected_positive_control_volume_count"),
            row.get("observed_positive_control_volume_count"),
            row.get("legacy_positive_control_volume_count"),
        )
        positive_control_volumes = row.get("legacy_positive_control_volumes")
        valid_counts = (
            expected_count is not None
            and all(type(value) is int for value in row_counts)
            and all(value == expected_count for value in row_counts)
            and isinstance(positive_control_volumes, list)
            and len(positive_control_volumes) == expected_count
        )
        _reason(
            reasons,
            "ARITHMETIC_CERTIFICATE_POSITIVE_COUNT_MISMATCH",
            not valid_counts,
        )
        if valid_counts:
            certificate_positive_counts[key] = expected_count
        candidate_count = row.get("legacy_positive_candidate_count")
        if type(candidate_count) is int and candidate_count >= 0:
            certificate_candidate_counts[key] = candidate_count
        nested_candidate_count = 0
        nested_enclosures_valid = isinstance(positive_control_volumes, list)
        if isinstance(positive_control_volumes, list):
            for control_volume in positive_control_volumes:
                if not isinstance(control_volume, dict):
                    nested_enclosures_valid = False
                    continue
                update_enclosure = control_volume.get("aposteriori_update_enclosure")
                candidates = control_volume.get("candidates")
                if (
                    not isinstance(update_enclosure, (int, float))
                    or not math.isfinite(float(update_enclosure))
                    or float(update_enclosure) < 0.0
                    or not isinstance(candidates, list)
                    or not candidates
                ):
                    nested_enclosures_valid = False
                    continue
                nested_candidate_count += len(candidates)
                for candidate in candidates:
                    if not isinstance(candidate, dict):
                        nested_enclosures_valid = False
                        continue
                    margin = candidate.get("enclosure_minus_defect")
                    if (
                        candidate.get("classification")
                        != "ARITHMETICALLY_ENCLOSED"
                        or not isinstance(margin, (int, float))
                        or not math.isfinite(float(margin))
                        or float(margin) < 0.0
                    ):
                        nested_enclosures_valid = False
        _reason(
            reasons,
            "ARITHMETIC_CERTIFICATE_NESTED_ENCLOSURE_MISMATCH",
            not nested_enclosures_valid
            or nested_candidate_count != expected_candidate_counts.get(key)
            or candidate_count != nested_candidate_count,
        )
        _reason(
            reasons,
            "ARITHMETIC_CERTIFICATE_POSITIVES_NOT_ENCLOSED",
            row.get("classification") != coverage["certificate_classification"],
        )
    _reason(
        reasons,
        "ARITHMETIC_CERTIFICATE_COVERAGE_MISMATCH",
        certificate_coverage != native_failures
        or len(certificate_rows) != len(native_failures)
        or certificate_positive_counts != expected_positive_counts,
    )
    _reason(
        reasons,
        "ARITHMETIC_CERTIFICATE_CANDIDATE_COUNT_MISMATCH",
        certificate_candidate_counts != expected_candidate_counts,
    )

    comparator_planned_budget = continuum_comparator.get("planned_budget")
    comparator_observed_budget = continuum_comparator.get("observed_budget")
    comparator_budget_matches = (
        isinstance(comparator_planned_budget, dict)
        and bool(comparator_planned_budget)
        and isinstance(comparator_observed_budget, dict)
        and bool(comparator_observed_budget)
        and comparator_planned_budget == comparator_observed_budget
    )
    _reason(
        reasons,
        "CONTINUUM_COMPARATOR_BUDGET_MISMATCH",
        not comparator_budget_matches,
    )
    comparator_decision = continuum_comparator.get("decision", {})
    _reason(
        reasons,
        "CONTINUUM_COMPARATOR_REJECTED_SCENARIOS_PRESENT",
        comparator_decision.get("rejected_scenarios") != [],
    )
    comparator_rows = continuum_comparator.get("scenario_rows", [])
    comparator_scenarios = {row.get("scenario_id") for row in comparator_rows}
    _reason(
        reasons,
        "CONTINUUM_COMPARATOR_SCENARIO_COVERAGE_MISMATCH",
        comparator_scenarios != expected_scenarios
        or len(comparator_rows) != len(expected_scenarios),
    )
    minimum_order = float(coverage["continuum_order_minimum"])
    phase_count = int(coverage["continuum_phase_count_per_grid"])
    expected_phase_indices = set(range(phase_count))
    for row in comparator_rows:
        _reason(
            reasons,
            "CONTINUUM_COMPARATOR_ROW_NOT_QUALIFIED",
            row.get("continuum_comparator_qualified") is not True,
        )
        grids = row.get("grids")
        if not isinstance(grids, list):
            _reason(reasons, "CONTINUUM_COMPARATOR_GRID_COVERAGE_MISMATCH", True)
            continue
        grids_by_cells = {
            grid.get("cells"): grid for grid in grids if isinstance(grid, dict)
        }
        _reason(
            reasons,
            "CONTINUUM_COMPARATOR_GRID_COVERAGE_MISMATCH",
            len(grids) != len(expected_cells)
            or set(grids_by_cells) != expected_cells,
        )
        phase_means = row.get("phase_mean_normalized_l1_errors")
        if not isinstance(phase_means, dict):
            _reason(reasons, "CONTINUUM_COMPARATOR_PHASE_MEAN_MISMATCH", True)
            continue
        computed_means: dict[int, float] = {}
        for cells, grid in grids_by_cells.items():
            phase_rows = grid.get("phase_rows")
            if not isinstance(phase_rows, list):
                _reason(reasons, "CONTINUUM_COMPARATOR_PHASE_COVERAGE_MISMATCH", True)
                continue
            phase_indices = {phase.get("phase_index") for phase in phase_rows}
            values = [phase.get("normalized_l1_error") for phase in phase_rows]
            valid_values = all(
                isinstance(value, (int, float)) and math.isfinite(float(value))
                for value in values
            )
            _reason(
                reasons,
                "CONTINUUM_COMPARATOR_PHASE_COVERAGE_MISMATCH",
                len(phase_rows) != phase_count
                or phase_indices != expected_phase_indices
                or not valid_values,
            )
            if not valid_values or len(phase_rows) != phase_count:
                continue
            computed = math.fsum(float(value) for value in values) / phase_count
            computed_means[int(cells)] = computed
            recorded_grid_mean = grid.get("phase_mean_normalized_l1_error")
            recorded_row_mean = phase_means.get(str(cells))
            _reason(
                reasons,
                "CONTINUUM_COMPARATOR_PHASE_MEAN_MISMATCH",
                not isinstance(recorded_grid_mean, (int, float))
                or not isinstance(recorded_row_mean, (int, float))
                or not math.isclose(
                    computed, float(recorded_grid_mean), rel_tol=1e-12, abs_tol=1e-15
                )
                or not math.isclose(
                    computed, float(recorded_row_mean), rel_tol=1e-12, abs_tol=1e-15
                ),
            )
        if 400 in computed_means and 1600 in computed_means:
            recomputed_order = math.log(
                computed_means[400] / computed_means[1600]
            ) / math.log(4.0)
            recorded_order = row.get("qualification_order_400_to_1600")
            _reason(
                reasons,
                "CONTINUUM_COMPARATOR_ORDER_MISMATCH",
                not isinstance(recorded_order, (int, float))
                or not math.isclose(
                    recomputed_order,
                    float(recorded_order),
                    rel_tol=1e-12,
                    abs_tol=1e-12,
                ),
            )
    _reason(
        reasons,
        "CONTINUUM_COMPARATOR_ORDER_BELOW_MINIMUM",
        any(
            not isinstance(row.get("qualification_order_400_to_1600"), (int, float))
            or row["qualification_order_400_to_1600"] < minimum_order
            for row in comparator_rows
        ),
    )

    reasons.sort()
    qualified = not reasons
    decision_contract = contract["decision"]
    status = (
        decision_contract["qualified_status"]
        if qualified
        else decision_contract["unresolved_status"]
    )
    decision = dict(
        decision_contract[
            "qualified_flags" if qualified else "unresolved_flags"
        ]
    )
    decision["status"] = status

    return {
        "schema_version": contract["schema_version"],
        "experiment_id": contract["experiment_id"],
        "status": status,
        "scope": contract["scope"],
        "inputs": {
            "qualification": {
                "experiment_id": qualification.get("experiment_id"),
                "source_revision": qualification.get("source_revision"),
                "status": qualification.get("status"),
            },
            "arithmetic_certificate": {
                "experiment_id": arithmetic_certificate.get("experiment_id"),
                "source_revision": arithmetic_certificate.get("source_revision"),
                "status": arithmetic_certificate.get("status"),
            },
            "continuum_comparator": {
                "experiment_id": continuum_comparator.get("experiment_id"),
                "source_revision": continuum_comparator.get("source_revision"),
                "status": continuum_comparator.get("status"),
            },
        },
        "coverage": {
            "finite_volume_native_failures": sorted(native_failures),
            "arithmetic_certificate_coverage": sorted(certificate_coverage),
            "finite_volume_mesh_indeterminate_scenarios": sorted(mesh_indeterminate),
            "continuum_comparator_scenarios": sorted(
                item for item in comparator_scenarios if isinstance(item, str)
            ),
            "continuum_order_minimum": minimum_order,
        },
        "decision": decision,
        "reason_codes": reasons,
        "execution": contract["execution_policy"],
    }


def write_synthesis(
    output_path: Path,
    synthesis: dict[str, Any],
    *,
    input_paths: tuple[Path, Path, Path],
) -> None:
    output_resolved = output_path.resolve()
    if output_resolved in {path.resolve() for path in input_paths}:
        raise ValueError("output path must not be any input summary path")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(synthesis, handle, indent=2, sort_keys=True)
        handle.write("\n")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Synthesize three existing moving-shock diagnostic JSON summaries."
    )
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT)
    parser.add_argument("--qualification-summary", type=Path, required=True)
    parser.add_argument("--arithmetic-certificate-summary", type=Path, required=True)
    parser.add_argument("--continuum-comparator-summary", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    input_paths = (
        args.qualification_summary,
        args.arithmetic_certificate_summary,
        args.continuum_comparator_summary,
    )
    synthesis = synthesize_evidence(
        _load_json_object(args.contract),
        _load_json_object(args.qualification_summary),
        _load_json_object(args.arithmetic_certificate_summary),
        _load_json_object(args.continuum_comparator_summary),
    )
    write_synthesis(args.output, synthesis, input_paths=input_paths)
    return 0 if synthesis["decision"]["prospective_diagnostic_use_authorized"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
