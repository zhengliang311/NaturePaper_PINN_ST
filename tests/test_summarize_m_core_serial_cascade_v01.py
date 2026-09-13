from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "summarize_m_core_serial_cascade_v01.py"
SPEC = importlib.util.spec_from_file_location("summarize_m_core_serial_cascade_v01", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
subject = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(subject)

TIMES = np.asarray([2.0, 2.125, 2.25, 2.375, 2.5, 4.0, 8.0, 20.0])


def _case(site: str = "DOWNSTREAM_EXIT", epsilon: float = 0.8, grid: str = "G2") -> dict:
    return {"solver_grid_id": grid, "event_site_id": site, "epsilon": epsilon}


def _arrays(
    case: dict,
    active: dict[str, tuple[int, ...]] | None = None,
) -> dict[str, np.ndarray]:
    active = active or {}
    density = np.full((len(TIMES), 4, 2), 0.4, dtype=np.float64)
    for boundary, intervals in active.items():
        incoming, outgoing = subject.BOUNDARY_LINKS[boundary]
        for index in intervals:
            density[index, subject.LINK_ORDER.index(incoming), -1] = 0.8
            density[index, subject.LINK_ORDER.index(outgoing), 0] = 0.8

    steps = len(TIMES) - 1
    fluxes = {link: np.full((steps, 3), 0.4, dtype=np.float64) for link in subject.LINK_ORDER}
    for boundary, (incoming, outgoing) in subject.BOUNDARY_LINKS.items():
        demand = np.minimum(density[:-1, subject.LINK_ORDER.index(incoming), -1], 0.5)
        supply = np.minimum(1.0 - density[:-1, subject.LINK_ORDER.index(outgoing), 0], 0.5)
        capacity = subject._event_capacity(case, boundary, TIMES[:-1])
        actual = np.minimum(np.minimum(demand, supply), capacity)
        fluxes[incoming][:, -1] = actual
        fluxes[outgoing][:, 0] = actual

    network_mass = 0.5 * np.sum(density, axis=(1, 2))
    return {
        "analysis_times": TIMES.copy(),
        "analysis_density": density,
        "analysis_queue": np.zeros(len(TIMES), dtype=np.float64),
        "analysis_network_mass": network_mass.astype(np.float64),
        "analysis_admitted": fluxes["SOURCE"][:, 0].copy(),
        "analysis_sink_discharge": fluxes["EXIT"][:, -1, None].copy(),
        **{f"analysis_flux_{link}": values for link, values in fluxes.items()},
    }


def _depth(case: dict, active: dict[str, tuple[int, ...]]) -> dict:
    arrays = _arrays(case, active)
    return subject._complete_case(case, arrays, _arrays(_case(epsilon=0.0)), 0.25)


def test_activation_requires_one_contiguous_quarter_unit() -> None:
    mask = np.asarray([True, False, True, False, False, False, False])
    summary = subject.activation_summary(TIMES, mask, minimum_duration=0.25)
    assert summary["total_duration"] == pytest.approx(0.25)
    assert summary["maximum_continuous_duration"] == pytest.approx(0.125)
    assert summary["persistent"] is False
    assert summary["first_persistent_time"] is None


@pytest.mark.parametrize(
    ("active", "expected"),
    [
        ({}, 0),
        ({"B": (0, 1)}, 1),
        ({"B": (0, 1), "A": (2, 3)}, 2),
    ],
)
def test_downstream_event_classifies_k0_k1_k2(
    active: dict[str, tuple[int, ...]], expected: int
) -> None:
    result = _depth(_case(), active)
    assert result["development_cascade_depth"] == expected
    assert result["classification"] == f"K{expected}"
    assert result["qualified_ordered_prefix"] == ["B", "A"][:expected]


def test_reverse_activation_does_not_extend_the_ordered_prefix() -> None:
    result = _depth(_case(), {"A": (0, 1), "B": (2, 3)})
    assert result["boundaries"]["A"]["physical_receiving_constraint"]["persistent"]
    assert result["boundaries"]["B"]["physical_receiving_constraint"]["persistent"]
    assert result["development_cascade_depth"] == 1
    assert result["qualified_ordered_prefix"] == ["B"]


def test_simultaneous_activation_does_not_count_as_k2() -> None:
    result = _depth(_case(), {"A": (0, 1), "B": (0, 1)})
    assert result["development_cascade_depth"] == 1
    assert result["qualified_ordered_prefix"] == ["B"]


@pytest.mark.parametrize(
    ("site", "active", "expected"),
    [
        ("MIDDLE_TRANSFER", {"A": (2, 3), "B": (0, 1), "C": (0, 1)}, 1),
        ("UPSTREAM_ENTRY", {"A": (0, 1), "B": (2, 3)}, 0),
    ],
)
def test_event_location_imposes_its_structural_depth_limit(
    site: str, active: dict[str, tuple[int, ...]], expected: int
) -> None:
    result = _depth(_case(site), active)
    assert result["development_cascade_depth"] == expected
    assert result["structural_maximum_cascade_depth"] == expected


def _write_case(root: Path, case_id: str, case: dict, active: dict[str, tuple[int, ...]]) -> None:
    directory = root / case_id
    directory.mkdir()
    (directory / "case.json").write_text(json.dumps(case), encoding="utf-8")
    (directory / "summary.json").write_text(json.dumps({"status": "SUCCESS"}), encoding="utf-8")
    np.savez_compressed(directory / "trajectories.npz", **_arrays(case, active))


def test_runner_artifact_interface_and_paired_metrics(tmp_path: Path) -> None:
    plan_cases = []
    patterns = {
        ("DOWNSTREAM_EXIT", 0.0): {},
        ("DOWNSTREAM_EXIT", 0.25): {},
        ("DOWNSTREAM_EXIT", 0.5): {"B": (0, 1)},
        ("DOWNSTREAM_EXIT", 0.8): {"B": (0, 1), "A": (2, 3)},
        ("MIDDLE_TRANSFER", 0.8): {"A": (2, 3)},
        ("UPSTREAM_ENTRY", 0.8): {},
    }
    for grid in ("G2", "G3"):
        for (site, epsilon), active in patterns.items():
            case = _case(site, epsilon, grid)
            case_id = f"{grid}_{site}_E{int(epsilon * 1000):04d}"
            plan_cases.append({"case_id": case_id, "case": case})
            _write_case(tmp_path, case_id, case, active)
    plan = {
        "execution_scope": "DEVELOPMENT_PILOT",
        "source_commit": "source",
        "analysis_interval": [2.0, 20.0],
        "minimum_persistent_receiving_duration": 0.25,
        "structural_maximum_cascade_depth_by_event_site": (subject.STRUCTURAL_MAXIMUM_DEPTH),
        "cases": plan_cases,
    }
    (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")

    output = tmp_path / "constraint-summary.json"
    assert subject.main([str(tmp_path), "--output", str(output)]) == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["complete_case_count"] == 12
    assert report["unavailable_case_count"] == 0
    assert report["classification_counts"] == {"K0": 6, "K1": 4, "K2": 2}
    assert len(report["grid_comparisons"]) == 6
    assert all(row["classification_agreement"] for row in report["grid_comparisons"])
    k2 = next(
        row
        for row in report["cases"]
        if row["case"]["solver_grid_id"] == "G2"
        and row["case"]["event_site_id"] == "DOWNSTREAM_EXIT"
        and row["case"]["epsilon"] == 0.8
    )
    assert k2["reference_case_id"] == "G2_DOWNSTREAM_EXIT_E0000"
    assert k2["traffic_metrics"]["extra_network_time_spent"] == pytest.approx(
        k2["traffic_metrics"]["case_minus_reference"]["network_time_spent"]
    )
    assert k2["traffic_metrics"]["terminal_extra_mass"] == pytest.approx(
        k2["traffic_metrics"]["case_minus_reference"]["terminal_total_mass"]
    )
