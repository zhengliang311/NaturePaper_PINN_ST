"""Diagnose finite-volume arithmetic residuals and moving-shock grid phase.

This server-only certificate does not alter the GP1 qualification result.  It
recomputes only the predeclared finite-volume cases, performs no training and
writes no trajectories or checkpoints.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import socket
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import scripts.run_pinn_moving_shock_diagnostic_qualification_v02 as base


SCHEMA_VERSION = "PINN-MOVING-SHOCK-FV-ARITHMETIC-PHASE-CERTIFICATE-v0.1"
SERVER_ACK = "GP1_FV_ARITHMETIC_PHASE_CERTIFICATE_ON_SERVER"
STATUS_COMPLETED = "DIAGNOSTIC_COMPLETED"
STATUS_UNRESOLVED = "DIAGNOSTIC_UNRESOLVED"
ENTROPY_SCENARIO_IDS = ("MS06", "MS15", "MS16")
ENTROPY_CELLS = 1600
EXPECTED_POSITIVE_CV_COUNTS = {"MS06": 1, "MS15": 2, "MS16": 1}
PHASE_SCENARIO_IDS = ("MS07", "MS11", "MS12", "MS13", "MS14")
PHASE_CELLS = (400, 800, 1600)
EXPECTED_BUDGET = {
    "training_runs": 0,
    "optimizer_steps": 0,
    "backward_passes": 0,
    "godunov_runs": 18,
    "godunov_total_time_steps": 5_640,
    "godunov_cell_updates": 7_344_000,
    "entropy_control_volumes_examined": 384,
    "legacy_positive_control_volumes_expected": 4,
    "entropy_k_candidate_evaluations_max": 170_112,
    "legacy_positive_candidate_replays_max": 170_112,
    "legacy_positive_control_volume_enclosures_max": 384,
    "argmax_raw_term_values": 960,
    "legacy_positive_update_cells_max": 2_304_000,
    "phase_evaluation_points": 60,
}


class CertificateContractError(ValueError):
    """The frozen diagnostic-only certificate contract drifted."""


@dataclass(frozen=True, slots=True)
class FrozenCertificate:
    document: dict[str, Any]
    qualification: base.FrozenQualification
    entropy_scenarios: tuple[base.Scenario, ...]
    phase_scenarios: tuple[base.Scenario, ...]


@dataclass(frozen=True, slots=True)
class HistoryCase:
    scenario: base.Scenario
    cells: int
    steps: int
    dx: float
    dt: float
    densities: NDArray[np.float64]
    fluxes: NDArray[np.float64]
    evaluation_rows: tuple[dict[str, float], ...]


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _runtime_environment() -> dict[str, str]:
    return {
        "hostname": socket.gethostname(),
        "operating_system": platform.system(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "omp_num_threads": os.environ.get("OMP_NUM_THREADS", "UNSET"),
        "mkl_num_threads": os.environ.get("MKL_NUM_THREADS", "UNSET"),
    }


def _require_exact(value: object, expected: object, *, name: str) -> None:
    if value != expected:
        raise CertificateContractError(f"{name} must equal {expected!r}")


def _mapping(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise CertificateContractError(f"{key} must be an object")
    return value


def load_frozen_certificate(path: Path) -> FrozenCertificate:
    with path.open("r", encoding="utf-8") as handle:
        document = json.load(handle)
    if not isinstance(document, dict):
        raise CertificateContractError("certificate root must be an object")
    _require_exact(document.get("schema_version"), SCHEMA_VERSION, name="schema")
    _require_exact(
        document.get("experiment_id"), SCHEMA_VERSION, name="experiment id"
    )
    _require_exact(
        document.get("status"), "FIXED_BEFORE_FIRST_EXECUTION", name="status"
    )
    _require_exact(
        document.get("scope"), "DIAGNOSTIC_ONLY_NO_REQUALIFICATION", name="scope"
    )
    base_relative = document.get("base_qualification_config")
    _require_exact(
        base_relative,
        "configs/physics/pinn_moving_shock_diagnostic_qualification_v0.2.json",
        name="base qualification config",
    )
    qualification = base.load_frozen_qualification(ROOT / str(base_relative))
    runtime = _mapping(document, "runtime_requirements")
    _require_exact(runtime.get("platform"), "Linux", name="platform")
    _require_exact(runtime.get("server_execution_ack"), SERVER_ACK, name="ack")
    marked = _mapping(document, "marked_sets")
    entropy = _mapping(marked, "native_entropy")
    phase = _mapping(marked, "mesh_phase")
    _require_exact(
        entropy.get("scenario_ids"), list(ENTROPY_SCENARIO_IDS), name="entropy ids"
    )
    _require_exact(entropy.get("cell_count"), ENTROPY_CELLS, name="entropy grid")
    _require_exact(
        entropy.get("expected_positive_control_volume_counts"),
        EXPECTED_POSITIVE_CV_COUNTS,
        name="prior positive control-volume counts",
    )
    _require_exact(
        phase.get("scenario_ids"), list(PHASE_SCENARIO_IDS), name="phase ids"
    )
    _require_exact(
        phase.get("ordered_cell_counts"), list(PHASE_CELLS), name="phase grids"
    )
    _require_exact(
        _mapping(document, "budget"), EXPECTED_BUDGET, name="planned budget"
    )
    decision = _mapping(document, "decision")
    _require_exact(
        decision,
        {
            "allowed_statuses": [STATUS_COMPLETED, STATUS_UNRESOLVED],
            "gp1_decision_authorized": False,
            "pinn_training_authorized": False,
            "publication_claim_authorized": False,
        },
        name="decision boundary",
    )
    _require_exact(
        _mapping(document, "output_policy"),
        {
            "allowed_files": ["run-summary.json", "run.log"],
            "save_trajectories": False,
            "save_checkpoints": False,
        },
        name="output policy",
    )
    by_id = {scenario.scenario_id: scenario for scenario in qualification.scenarios}
    if tuple(qualification.finite_volume_cells) != PHASE_CELLS:
        raise CertificateContractError("base finite-volume grids drifted")
    phase_times = _mapping(document, "phase_descriptor").get("evaluation_times")
    _require_exact(
        phase_times, list(qualification.evaluation_times), name="evaluation times"
    )
    return FrozenCertificate(
        document=document,
        qualification=qualification,
        entropy_scenarios=tuple(by_id[item] for item in ENTROPY_SCENARIO_IDS),
        phase_scenarios=tuple(by_id[item] for item in PHASE_SCENARIO_IDS),
    )


def run_history_case(
    spec: base.FrozenQualification,
    scenario: base.Scenario,
    *,
    cells: int,
) -> HistoryCase:
    dx = spec.domain_length / cells
    dt = spec.finite_volume_cfl * dx / spec.fd.maximum_wave_speed
    steps = int(round(spec.final_time / dt))
    solver = base.GodunovCTM(
        fd=spec.fd,
        length=spec.domain_length,
        n_cells=cells,
        dt=dt,
        boundary=base.OpenBoundary.from_reservoir_densities(
            spec.fd,
            upstream_density=scenario.left_density,
            downstream_density=scenario.right_density,
        ),
    )
    problem = scenario.problem(spec.fd)
    initial = problem.exact_shock_cell_averages(solver.cell_edges, time=0.0)
    result = solver.run(initial, steps=steps)
    rows: list[dict[str, float]] = []
    for time_value in spec.evaluation_times:
        index = int(round(time_value / dt))
        if not math.isclose(
            float(result.times[index]), time_value, rel_tol=0.0, abs_tol=1e-12
        ):
            raise CertificateContractError("evaluation time left the FV grid")
        exact = problem.exact_shock_cell_averages(solver.cell_edges, time=time_value)
        error = float(np.sum(np.abs(result.densities[index] - exact)) * dx)
        position = float(problem.shock_position(time_value))
        rows.append(
            {
                "time": time_value,
                "l1_error": error,
                "shock_position": position,
                "fractional_cell_phase": float((position / dx) % 1.0),
            }
        )
    return HistoryCase(
        scenario=scenario,
        cells=cells,
        steps=steps,
        dx=dx,
        dt=dt,
        densities=np.asarray(result.densities, dtype=np.float64),
        fluxes=np.asarray(result.fluxes, dtype=np.float64),
        evaluation_rows=tuple(rows),
    )


def _cv_indices(
    spec: base.FrozenQualification,
    case: HistoryCase,
    *,
    time_index: int,
    space_index: int,
) -> tuple[int, int, int, int]:
    cells_per_cv = case.cells // spec.nx
    steps_per_cv = case.steps // spec.nt
    return (
        time_index * steps_per_cv,
        (time_index + 1) * steps_per_cv,
        space_index * cells_per_cv,
        (space_index + 1) * cells_per_cv,
    )


def _candidate_values(
    spec: base.FrozenQualification,
    case: HistoryCase,
    *,
    n0: int,
    n1: int,
    i0: int,
    i1: int,
) -> NDArray[np.float64]:
    densities = case.densities
    left_outer = (
        np.full(n1 - n0, case.scenario.left_density)
        if i0 == 0
        else densities[n0:n1, i0 - 1]
    )
    right_outer = (
        np.full(n1 - n0, case.scenario.right_density)
        if i1 == case.cells
        else densities[n0:n1, i1]
    )
    return np.unique(
        np.concatenate(
            (
                np.array([0.0, spec.fd.critical_density, spec.fd.jam_density]),
                densities[n0, i0:i1],
                densities[n1, i0:i1],
                left_outer,
                densities[n0:n1, i0],
                densities[n0:n1, i1 - 1],
                right_outer,
            )
        )
    )


def _raw_entropy_terms(
    spec: base.FrozenQualification,
    case: HistoryCase,
    *,
    n0: int,
    n1: int,
    i0: int,
    i1: int,
    k: float,
) -> dict[str, NDArray[np.float64]]:
    densities = case.densities
    left_inner = densities[n0:n1, i0]
    left_outer = (
        np.full(n1 - n0, case.scenario.left_density)
        if i0 == 0
        else densities[n0:n1, i0 - 1]
    )
    right_inner = densities[n0:n1, i1 - 1]
    right_outer = (
        np.full(n1 - n0, case.scenario.right_density)
        if i1 == case.cells
        else densities[n0:n1, i1]
    )
    k_array = np.array([[k]], dtype=np.float64)
    return {
        "temporal_top": case.dx * np.abs(densities[n1, i0:i1] - k),
        "temporal_bottom": -case.dx * np.abs(densities[n0, i0:i1] - k),
        "right_entropy_flux": case.dt
        * base._numerical_entropy_flux(
            right_inner[None, :], right_outer[None, :], k_array, spec.fd
        )[0],
        "left_entropy_flux": -case.dt
        * base._numerical_entropy_flux(
            left_outer[None, :], left_inner[None, :], k_array, spec.fd
        )[0],
    }


def scan_legacy_entropy_positives(
    spec: base.FrozenQualification,
    case: HistoryCase,
) -> tuple[dict[str, Any], int]:
    normalizer = spec.fd.jam_density * (spec.domain_length / spec.nx)
    best: dict[str, Any] | None = None
    positive_control_volumes: list[dict[str, Any]] = []
    candidate_evaluations = 0
    for jt in range(spec.nt):
        for ix in range(spec.nx):
            n0, n1, i0, i1 = _cv_indices(
                spec, case, time_index=jt, space_index=ix
            )
            candidates = _candidate_values(
                spec, case, n0=n0, n1=n1, i0=i0, i1=i1
            )
            candidate_evaluations += int(candidates.size)
            positive_candidates: list[dict[str, float]] = []
            for k in candidates:
                terms = _raw_entropy_terms(
                    spec,
                    case,
                    n0=n0,
                    n1=n1,
                    i0=i0,
                    i1=i1,
                    k=float(k),
                )
                arrays = tuple(terms.values())
                defect = (
                    sum(float(np.sum(values)) for values in arrays) / normalizer
                )
                joined = np.concatenate(arrays)
                bound = base._roundoff_bound(
                    joined,
                    normalizer=normalizer,
                    safety_factor=spec.roundoff_safety_factor,
                )
                excess = defect - bound
                compact = {
                    "k": float(k),
                    "legacy_np_sum_defect": defect,
                    "legacy_roundoff_bound": bound,
                    "legacy_excess_above_bound": excess,
                }
                if excess > 0.0:
                    positive_candidates.append(compact)
                if best is None or excess > best["legacy_excess_above_bound"]:
                    best = {
                        "time_cv_index": jt,
                        "space_cv_index": ix,
                        "time_interval": [n0 * case.dt, n1 * case.dt],
                        "space_interval": [i0 * case.dx, i1 * case.dx],
                        "k": float(k),
                        "legacy_np_sum_defect": defect,
                        "legacy_roundoff_bound": bound,
                        "legacy_excess_above_bound": excess,
                    }
            if positive_candidates:
                positive_control_volumes.append(
                    {
                        "time_cv_index": jt,
                        "space_cv_index": ix,
                        "time_interval": [n0 * case.dt, n1 * case.dt],
                        "space_interval": [i0 * case.dx, i1 * case.dx],
                        "candidates": positive_candidates,
                    }
                )
    if best is None:
        raise CertificateContractError("entropy argmax was not evaluated")
    return (
        {
            "argmax": best,
            "positive_control_volumes": positive_control_volumes,
        },
        candidate_evaluations,
    )


def _f(value: float) -> Fraction:
    return Fraction.from_float(float(value))


def _fraction_godunov_flux(
    left: Fraction,
    right: Fraction,
    spec: base.FrozenQualification,
) -> Fraction:
    fd = spec.fd
    capacity = _f(fd.capacity)
    demand = min(_f(fd.free_flow_speed) * left, capacity)
    supply = min(capacity, _f(fd.congestion_wave_speed) * (_f(fd.jam_density) - right))
    return min(demand, supply)


def _fraction_entropy_flux(
    left: Fraction,
    right: Fraction,
    k: Fraction,
    spec: base.FrozenQualification,
) -> Fraction:
    return _fraction_godunov_flux(max(left, k), max(right, k), spec) - _fraction_godunov_flux(
        min(left, k), min(right, k), spec
    )


def _fraction_decimal(value: Fraction) -> str:
    with localcontext() as context:
        context.prec = 50
        return str(Decimal(value.numerator) / Decimal(value.denominator))


def fraction_entropy_defect(
    spec: base.FrozenQualification,
    case: HistoryCase,
    *,
    time_cv_index: int,
    space_cv_index: int,
    k_value: float,
) -> Fraction:
    n0, n1, i0, i1 = _cv_indices(
        spec, case, time_index=time_cv_index, space_index=space_cv_index
    )
    k = _f(k_value)
    dx = _f(case.dx)
    dt = _f(case.dt)
    normalizer = _f(spec.fd.jam_density * (spec.domain_length / spec.nx))
    densities = case.densities
    exact_defect = Fraction(0)
    for i in range(i0, i1):
        exact_defect += dx * abs(_f(densities[n1, i]) - k)
        exact_defect -= dx * abs(_f(densities[n0, i]) - k)
    for n in range(n0, n1):
        left_outer = (
            _f(case.scenario.left_density)
            if i0 == 0
            else _f(densities[n, i0 - 1])
        )
        left_inner = _f(densities[n, i0])
        right_inner = _f(densities[n, i1 - 1])
        right_outer = (
            _f(case.scenario.right_density)
            if i1 == case.cells
            else _f(densities[n, i1])
        )
        exact_defect += dt * _fraction_entropy_flux(
            right_inner, right_outer, k, spec
        )
        exact_defect -= dt * _fraction_entropy_flux(
            left_outer, left_inner, k, spec
        )
    return exact_defect / normalizer


def fraction_update_enclosure(
    spec: base.FrozenQualification,
    case: HistoryCase,
    *,
    time_cv_index: int,
    space_cv_index: int,
) -> tuple[Fraction, int]:
    n0, n1, i0, i1 = _cv_indices(
        spec, case, time_index=time_cv_index, space_index=space_cv_index
    )
    dx = _f(case.dx)
    dt = _f(case.dt)
    normalizer = _f(spec.fd.jam_density * (spec.domain_length / spec.nx))
    densities = case.densities
    update_residual_sum = Fraction(0)
    ratio = dt / dx
    for n in range(n0, n1):
        for i in range(i0, i1):
            state = _f(densities[n, i])
            left = (
                _f(case.scenario.left_density) if i == 0 else _f(densities[n, i - 1])
            )
            right = (
                _f(case.scenario.right_density)
                if i + 1 == case.cells
                else _f(densities[n, i + 1])
            )
            left_flux = _fraction_godunov_flux(left, state, spec)
            right_flux = _fraction_godunov_flux(state, right, spec)
            ideal_next = state + ratio * (left_flux - right_flux)
            update_residual_sum += abs(_f(densities[n + 1, i]) - ideal_next)
    enclosure = dx * update_residual_sum / normalizer
    return enclosure, (n1 - n0) * (i1 - i0)


def _compact_fraction_candidate(
    *,
    k_value: float,
    legacy: dict[str, float],
    exact_defect: Fraction,
    enclosure: Fraction,
) -> dict[str, Any]:
    margin = enclosure - exact_defect
    return {
        **legacy,
        "k": k_value,
        "exact_fraction_entropy_defect": float(exact_defect),
        "exact_fraction_entropy_defect_decimal": _fraction_decimal(exact_defect),
        "enclosure_minus_defect": float(margin),
        "enclosure_minus_defect_decimal": _fraction_decimal(margin),
        "classification": (
            "ARITHMETICALLY_ENCLOSED"
            if exact_defect <= enclosure
            else "ARITHMETIC_UNRESOLVED"
        ),
    }


def targeted_fraction_replay(
    spec: base.FrozenQualification,
    case: HistoryCase,
    *,
    time_cv_index: int,
    space_cv_index: int,
    k_value: float,
) -> dict[str, Any]:
    exact_defect = fraction_entropy_defect(
        spec,
        case,
        time_cv_index=time_cv_index,
        space_cv_index=space_cv_index,
        k_value=k_value,
    )
    enclosure, update_cells = fraction_update_enclosure(
        spec,
        case,
        time_cv_index=time_cv_index,
        space_cv_index=space_cv_index,
    )
    compact = _compact_fraction_candidate(
        k_value=k_value,
        legacy={},
        exact_defect=exact_defect,
        enclosure=enclosure,
    )
    return {
        **compact,
        "aposteriori_update_enclosure": float(enclosure),
        "aposteriori_update_enclosure_decimal": _fraction_decimal(enclosure),
        "targeted_update_cells": update_cells,
    }


def build_entropy_certificate(
    spec: base.FrozenQualification,
    case: HistoryCase,
) -> tuple[dict[str, Any], int]:
    scan, candidate_count = scan_legacy_entropy_positives(spec, case)
    argmax = scan["argmax"]
    n0, n1, i0, i1 = _cv_indices(
        spec,
        case,
        time_index=int(argmax["time_cv_index"]),
        space_index=int(argmax["space_cv_index"]),
    )
    raw = _raw_entropy_terms(
        spec,
        case,
        n0=n0,
        n1=n1,
        i0=i0,
        i1=i1,
        k=float(argmax["k"]),
    )
    normalizer = spec.fd.jam_density * (spec.domain_length / spec.nx)
    flat = [float(value) for values in raw.values() for value in values]
    fsum_defect = math.fsum(flat) / normalizer
    exact_saved = sum((_f(value) for value in flat), start=Fraction(0)) / _f(
        normalizer
    )
    positive_rows: list[dict[str, Any]] = []
    argmax_fraction_candidate: dict[str, Any] | None = None
    for control_volume in scan["positive_control_volumes"]:
        time_index = int(control_volume["time_cv_index"])
        space_index = int(control_volume["space_cv_index"])
        enclosure, update_cells = fraction_update_enclosure(
            spec,
            case,
            time_cv_index=time_index,
            space_cv_index=space_index,
        )
        candidates: list[dict[str, Any]] = []
        for legacy in control_volume["candidates"]:
            k_value = float(legacy["k"])
            exact_defect = fraction_entropy_defect(
                spec,
                case,
                time_cv_index=time_index,
                space_cv_index=space_index,
                k_value=k_value,
            )
            compact = _compact_fraction_candidate(
                k_value=k_value,
                legacy=legacy,
                exact_defect=exact_defect,
                enclosure=enclosure,
            )
            candidates.append(compact)
            if (
                time_index == int(argmax["time_cv_index"])
                and space_index == int(argmax["space_cv_index"])
                and k_value == float(argmax["k"])
            ):
                argmax_fraction_candidate = compact
        positive_rows.append(
            {
                "time_cv_index": time_index,
                "space_cv_index": space_index,
                "time_interval": control_volume["time_interval"],
                "space_interval": control_volume["space_interval"],
                "aposteriori_update_enclosure": float(enclosure),
                "aposteriori_update_enclosure_decimal": _fraction_decimal(enclosure),
                "targeted_update_cells": update_cells,
                "candidates": candidates,
            }
        )
    all_candidates = [
        candidate for control_volume in positive_rows for candidate in control_volume["candidates"]
    ]
    all_enclosed = bool(all_candidates) and all(
        candidate["classification"] == "ARITHMETICALLY_ENCLOSED"
        for candidate in all_candidates
    )
    expected_positive_cv_count = EXPECTED_POSITIVE_CV_COUNTS.get(
        case.scenario.scenario_id
    )
    if expected_positive_cv_count is None:
        raise CertificateContractError("entropy certificate scenario is not frozen")
    observed_positive_cv_count = len(positive_rows)
    if observed_positive_cv_count != expected_positive_cv_count:
        scenario_classification = "LEGACY_POSITIVE_CV_COUNT_MISMATCH"
    elif all_enclosed:
        scenario_classification = "ALL_LEGACY_POSITIVES_ENCLOSED"
    else:
        scenario_classification = "LEGACY_POSITIVES_UNRESOLVED"
    return (
        {
            "scenario_id": case.scenario.scenario_id,
            "cells": case.cells,
            "steps": case.steps,
            "argmax": argmax,
            "raw_terms": {name: values.tolist() for name, values in raw.items()},
            "raw_term_value_count": len(flat),
            "math_fsum_defect": fsum_defect,
            "exact_sum_of_saved_binary64_terms": float(exact_saved),
            "exact_sum_of_saved_binary64_terms_decimal": _fraction_decimal(exact_saved),
            "math_fsum_minus_exact_saved_sum": fsum_defect - float(exact_saved),
            "argmax_fraction_candidate": argmax_fraction_candidate,
            "legacy_positive_control_volumes": positive_rows,
            "expected_positive_control_volume_count": expected_positive_cv_count,
            "observed_positive_control_volume_count": observed_positive_cv_count,
            "legacy_positive_control_volume_count": observed_positive_cv_count,
            "legacy_positive_candidate_count": len(all_candidates),
            "legacy_positive_update_cells": sum(
                int(row["targeted_update_cells"]) for row in positive_rows
            ),
            "classification": scenario_classification,
        },
        candidate_count,
    )


def build_phase_descriptor(case: HistoryCase) -> dict[str, Any]:
    errors = [row["l1_error"] for row in case.evaluation_rows]
    return {
        "scenario_id": case.scenario.scenario_id,
        "cells": case.cells,
        "steps": case.steps,
        "evaluation_rows": list(case.evaluation_rows),
        "mean_l1_error": math.fsum(errors) / len(errors),
    }


def _write_json(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def _log(handle: Any, event: str, **fields: object) -> None:
    handle.write(
        json.dumps(
            {"time_utc": _utc_now(), "event": event, **fields},
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    )
    handle.flush()


def _require_server(acknowledgement: str) -> None:
    if platform.system() != "Linux":
        raise RuntimeError("finite-volume traffic evolution must run on a Linux server")
    if acknowledgement != SERVER_ACK:
        raise RuntimeError(f"--server-execution-ack must equal {SERVER_ACK!r}")


def run_certificate(
    config_path: Path,
    *,
    output_dir: Path,
    source_revision: str,
) -> dict[str, Any]:
    frozen = load_frozen_certificate(config_path)
    if output_dir.exists():
        raise FileExistsError(f"output directory already exists: {output_dir}")
    output_dir.mkdir(parents=True)
    with (output_dir / "run.log").open("x", encoding="utf-8", newline="\n") as log:
        _log(
            log,
            "RUN_STARTED",
            experiment_id=SCHEMA_VERSION,
            source_revision=source_revision,
            planned_budget=EXPECTED_BUDGET,
        )
        entropy_rows: list[dict[str, Any]] = []
        candidate_evaluations = 0
        total_steps = 0
        total_updates = 0
        for scenario in frozen.entropy_scenarios:
            case = run_history_case(
                frozen.qualification, scenario, cells=ENTROPY_CELLS
            )
            row, candidates = build_entropy_certificate(frozen.qualification, case)
            entropy_rows.append(row)
            candidate_evaluations += candidates
            total_steps += case.steps
            total_updates += case.cells * case.steps
        _log(log, "ENTROPY_CERTIFICATES_COMPLETED", rows=len(entropy_rows))

        phase_rows: list[dict[str, Any]] = []
        for scenario in frozen.phase_scenarios:
            for cells in PHASE_CELLS:
                case = run_history_case(frozen.qualification, scenario, cells=cells)
                phase_rows.append(build_phase_descriptor(case))
                total_steps += case.steps
                total_updates += case.cells * case.steps
        _log(log, "PHASE_DESCRIPTORS_COMPLETED", rows=len(phase_rows))

        observed_budget = {
            "training_runs": 0,
            "optimizer_steps": 0,
            "backward_passes": 0,
            "godunov_runs": len(entropy_rows) + len(phase_rows),
            "godunov_total_time_steps": total_steps,
            "godunov_cell_updates": total_updates,
            "entropy_control_volumes_examined": len(entropy_rows)
            * frozen.qualification.nx
            * frozen.qualification.nt,
            "entropy_k_candidate_evaluations": candidate_evaluations,
            "legacy_positive_candidate_replays": sum(
                int(row["legacy_positive_candidate_count"])
                for row in entropy_rows
            ),
            "legacy_positive_control_volume_enclosures": sum(
                int(row["legacy_positive_control_volume_count"])
                for row in entropy_rows
            ),
            "legacy_positive_control_volumes_observed": sum(
                int(row["observed_positive_control_volume_count"])
                for row in entropy_rows
            ),
            "argmax_raw_term_values": sum(
                int(row["raw_term_value_count"]) for row in entropy_rows
            ),
            "legacy_positive_update_cells": sum(
                int(row["legacy_positive_update_cells"]) for row in entropy_rows
            ),
            "phase_evaluation_points": sum(
                len(row["evaluation_rows"]) for row in phase_rows
            ),
        }
        fixed_keys = tuple(
            key
            for key in EXPECTED_BUDGET
            if not key.endswith("_max") and not key.endswith("_expected")
        )
        if any(observed_budget[key] != EXPECTED_BUDGET[key] for key in fixed_keys):
            raise CertificateContractError(
                f"observed fixed execution budget drifted: {observed_budget!r}"
            )
        maximum_pairs = {
            "entropy_k_candidate_evaluations": "entropy_k_candidate_evaluations_max",
            "legacy_positive_candidate_replays": "legacy_positive_candidate_replays_max",
            "legacy_positive_control_volume_enclosures": (
                "legacy_positive_control_volume_enclosures_max"
            ),
            "legacy_positive_update_cells": "legacy_positive_update_cells_max",
        }
        if any(
            observed_budget[observed] > EXPECTED_BUDGET[maximum]
            for observed, maximum in maximum_pairs.items()
        ):
            raise CertificateContractError("result-dependent diagnostic budget exceeded")
        unresolved = [
            row["scenario_id"]
            for row in entropy_rows
            if row["classification"] != "ALL_LEGACY_POSITIVES_ENCLOSED"
        ]
        status = STATUS_UNRESOLVED if unresolved else STATUS_COMPLETED
        summary = {
            "schema_version": SCHEMA_VERSION,
            "experiment_id": SCHEMA_VERSION,
            "source_revision": source_revision,
            "completed_at_utc": _utc_now(),
            "status": status,
            "environment": _runtime_environment(),
            "decision": {
                "status": status,
                "gp1_decision_authorized": False,
                "pinn_training_authorized": False,
                "publication_claim_authorized": False,
                "qualification_status_changed": False,
            },
            "planned_budget": EXPECTED_BUDGET,
            "observed_budget": observed_budget,
            "budget_within_limits": True,
            "entropy_certificates": entropy_rows,
            "unresolved_entropy_scenarios": unresolved,
            "phase_descriptors": phase_rows,
            "phase_automatic_decision_change": False,
        }
        _write_json(output_dir / "run-summary.json", summary)
        _log(log, "RUN_COMPLETED", status=status)
    return summary


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=(
            ROOT
            / "configs"
            / "physics"
            / "pinn_moving_shock_fv_arithmetic_phase_certificate_v0.1.json"
        ),
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    return parser


def main() -> int:
    args = _parser().parse_args()
    _require_server(args.server_execution_ack)
    run_certificate(
        args.config,
        output_dir=args.output_dir,
        source_revision=args.source_revision,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
