from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from cascade_pinn.mechanisms.m_core_pilot_v02 import PilotCase
from cascade_pinn.mechanisms.m_core_v02_output_coordinates import LINK_ORDER

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "run_m_core_pilot_v02.py"
SPEC = importlib.util.spec_from_file_location("run_m_core_pilot_v02", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
subject = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(subject)


def test_plan_has_twelve_cases_and_the_preselected_computational_budget() -> None:
    plan = subject.pilot_plan("recorded-source-commit")
    cases = plan["cases"]
    assert len(cases) == len({item["case_id"] for item in cases}) == 12
    assert {
        (item["case"]["solver_grid_id"], item["case"]["topology_id"], item["case"]["epsilon"])
        for item in cases
    } == {
        (grid, topology, epsilon)
        for grid in ("G0", "G1", "G2")
        for topology in ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
        for epsilon in (0.0, 0.5)
    }
    steps = updates = 0
    for item in cases:
        case = item["case"]
        refinement = 2 ** int(case["solver_grid_id"][1:])
        case_steps = 100 * refinement
        steps += case_steps
        updates += case_steps * (5 * 4 * refinement)
        assert case["operating_point_id"] == "U_ON_0_800_DEMAND"
        assert (case["event_location_id"], case["recovery_id"]) == (
            "PRIMARY_EXIT",
            "SHORT_LINEAR",
        )
    assert (
        plan["budget"]
        == {
            "case_count": 12,
            "network_steps": steps,
            "cell_updates": updates,
        }
        == {"case_count": 12, "network_steps": 2800, "cell_updates": 168000}
    )


def test_matched_utilization_plan_is_separate_and_has_eight_cases() -> None:
    plan = subject.pilot_plan("source", "MATCHED_UTILIZATION_STEADY")
    assert plan["base_state"] == "ANALYTIC_FREE_STEADY"
    assert plan["budget"] == {"case_count": 8, "network_steps": 2400, "cell_updates": 160000}
    assert plan["source_arrival_by_topology"] == {
        "MATCHED_RETURN_OFF": 0.4,
        "MATCHED_RETURN_ON": 0.2,
    }
    cases = plan["cases"]
    assert len(cases) == len({item["case_id"] for item in cases}) == 8
    assert {item["case"]["solver_grid_id"] for item in cases} == {"G1", "G2"}
    assert all(item["case"]["comparison_id"] == "MATCHED_UTILIZATION_STEADY" for item in cases)


def test_dose_plan_has_twenty_four_cases_and_precomputed_budget() -> None:
    plan = subject.pilot_plan("source", "MATCHED_UTILIZATION_DOSE")
    assert plan["budget"] == {
        "case_count": 24,
        "network_steps": 11200,
        "cell_updates": 1344000,
    }
    cases = plan["cases"]
    assert len(cases) == len({item["case_id"] for item in cases}) == 24
    assert {
        (item["case"]["solver_grid_id"], item["case"]["topology_id"], item["case"]["epsilon"])
        for item in cases
    } == {
        (grid, topology, epsilon)
        for grid in ("G1", "G2", "G3")
        for topology in ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
        for epsilon in (0.0, 0.18, 0.25, 0.5)
    }


def test_long_recovery_plan_has_sixteen_unique_supported_cases_and_exact_budget() -> None:
    plan = subject.pilot_plan("source", "MATCHED_UTILIZATION_LONG_RECOVERY")
    cases = [PilotCase(**item["case"]) for item in plan["cases"]]
    assert len(cases) == len({item["case_id"] for item in plan["cases"]}) == 16
    assert {(case.solver_grid_id, case.topology_id, case.epsilon) for case in cases} == {
        (grid, topology, epsilon)
        for grid in ("G2", "G3")
        for topology in ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
        for epsilon in (0.0, 0.25, 0.5, 0.8)
    }
    assert all(case.comparison_id == "MATCHED_UTILIZATION_LONG_RECOVERY" for case in cases)
    assert all(case.recovery_id == "LONG_LINEAR" for case in cases)
    steps = updates = 0
    for case in cases:
        refinement = 2 ** int(case.solver_grid_id[1:])
        case_steps = 100 * refinement
        steps += case_steps
        updates += case_steps * 5 * 4 * refinement
    assert (
        plan["budget"]
        == {
            "case_count": 16,
            "network_steps": steps,
            "cell_updates": updates,
        }
        == {"case_count": 16, "network_steps": 9600, "cell_updates": 1280000}
    )
    assert plan["pre_event_interval"] == [0.0, 2.0]
    assert plan["analysis_interval"] == [2.0, 10.0]
    assert plan["base_state"] == "ANALYTIC_FREE_STEADY"
    assert plan["source_arrival_by_topology"] == {
        "MATCHED_RETURN_OFF": 0.4,
        "MATCHED_RETURN_ON": 0.2,
    }


def test_existing_output_directory_is_preserved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    sentinel = tmp_path / "keep.txt"
    sentinel.write_text("existing result", encoding="utf-8")

    def unexpected_launch(directory: Path):
        pytest.fail(f"existing directory must not launch {directory}")

    monkeypatch.setattr(subject, "launch_case", unexpected_launch)
    with pytest.raises(FileExistsError):
        subject.run_pilot(tmp_path, "source")
    assert list(tmp_path.iterdir()) == [sentinel]
    assert sentinel.read_text(encoding="utf-8") == "existing result"


def test_nonzero_worker_exit_retains_native_logs_and_process_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    def failed_process(command, *, stdout, stderr, env, check):
        assert command[1:3] == ["-s", "-B"]
        assert check is False
        assert "PYTHONPATH" not in env and "PYTHONHOME" not in env
        assert all(env[key] == value for key, value in subject.THREAD_ENVIRONMENT.items())
        stdout.write(b"native stdout\x00\xff\n")
        stderr.write(b"native error\r\n")
        return SimpleNamespace(returncode=19)

    monkeypatch.setattr(subject.subprocess, "run", failed_process)
    receipt = subject.launch_case(tmp_path)
    assert receipt["exit_code"] == 19
    assert receipt["status"] == "NO_RESULT"
    assert (tmp_path / "stdout.log").read_bytes() == b"native stdout\x00\xff\n"
    assert (tmp_path / "stderr.log").read_bytes() == b"native error\r\n"
    assert json.loads((tmp_path / "process.json").read_text())["exit_code"] == 19


def test_failed_initial_probe_leaves_the_remaining_cases_unstarted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    calls = []

    def failed_probe(directory: Path):
        calls.append(directory)
        return {"case_id": directory.name, "status": "FAILED", "exit_code": 1}

    monkeypatch.setattr(subject, "launch_case", failed_probe)
    output = tmp_path / "pilot"
    assert subject.run_pilot(output, "source") == 1
    summary = json.loads((output / "run_summary.json").read_text())
    assert len(calls) == 1
    assert summary["attempted"] == summary["failed"] == 1
    assert summary["succeeded"] == 0
    assert summary["not_started"] == 11


def _synthetic_segment(start: float) -> SimpleNamespace:
    density = np.asarray([[0.1, 0.2], [0.2, 0.3], [0.3, 0.4]], dtype=np.float64)
    return SimpleNamespace(
        times=np.asarray([start, start + 1.0, start + 2.0], dtype=np.float64),
        link_densities={key: density.copy() for key in LINK_ORDER},
        queues=np.asarray([1.0, 2.0, 0.0], dtype=np.float64).reshape(3, 1, 1),
        reconstructed_network_mass=np.asarray([1.0, 2.0, 3.0]),
        admitted_rates=np.asarray([0.2, 0.3], dtype=np.float64).reshape(2, 1, 1),
        sink_discharge_rates=np.asarray([[[0.1], [0.2]], [[0.3], [0.4]]]),
        arrival_rates=np.asarray([0.4, 0.6], dtype=np.float64).reshape(2, 1, 1),
        step_start_available_rates=np.asarray([0.8, 0.9], dtype=np.float64).reshape(2, 1, 1),
        augmented_mass_ledger=SimpleNamespace(
            step_residuals=np.asarray([1e-12, -2e-12]),
            cumulative_residuals=np.asarray([0.0, 1e-12, -1e-12]),
        ),
        solver_independent_mass_difference=np.asarray([0.0, 1e-12, 0.0]),
        network_result=SimpleNamespace(
            link_fluxes={key: np.arange(6, dtype=np.float64).reshape(2, 3) for key in LINK_ORDER}
        ),
    )


def test_retained_arrays_and_metrics_preserve_each_supported_axis(tmp_path: Path):
    links = tuple(
        SimpleNamespace(link_id=key, fd=SimpleNamespace(jam_density=1.0), dx=0.5, n_cells=2)
        for key in LINK_ORDER
    )
    result = SimpleNamespace(
        inputs=SimpleNamespace(network=SimpleNamespace(links=links), source_arrival_rate=0.5),
        pre_event=_synthetic_segment(0.0),
        analysis=_synthetic_segment(2.0),
    )
    retained = subject.retain_result(result, tmp_path)
    assert retained["budget"] == {
        "case_count": 1,
        "segment_count": 2,
        "network_steps": 4,
        "cell_updates": 40,
    }
    for label in ("pre", "analysis"):
        metrics = retained["metrics"][label]
        assert metrics["queue_time_integral"] == pytest.approx(2.5)
        assert metrics["network_time_integral"] == pytest.approx(4.0)
        assert metrics["attempted_arrivals"] == pytest.approx(1.0)
        assert metrics["admitted"] == pytest.approx(0.5)
        assert metrics["discharged"] == pytest.approx(1.0)
        assert metrics["queue_terminal"] == 0.0
        assert metrics["augmented_step_residual_max_abs"] == 2e-12
        assert all(
            value == pytest.approx(0.65)
            for value in metrics["minimum_remaining_storage_by_link"].values()
        )
    with np.load(tmp_path / "trajectories.npz", allow_pickle=False) as stored:
        expected_names = {
            f"{label}_{name}"
            for label in ("pre", "analysis")
            for name in (
                "times",
                "density",
                "queue",
                "network_mass",
                "admitted",
                "sink_discharge",
                "arrival",
                "available",
                "augmented_step_residual",
                "augmented_cumulative_residual",
                "independent_mass_difference",
                *(f"flux_{key}" for key in LINK_ORDER),
            )
        }
        assert set(stored.files) == expected_names
        assert stored["analysis_density"].shape == (3, 5, 2)
        assert stored["analysis_sink_discharge"].shape == (2, 2)
        np.testing.assert_array_equal(stored["analysis_times"], [2.0, 3.0, 4.0])
        np.testing.assert_array_equal(stored["pre_queue"], [1.0, 2.0, 0.0])
        for key in LINK_ORDER:
            np.testing.assert_array_equal(
                stored[f"analysis_flux_{key}"], np.arange(6).reshape(2, 3)
            )
    with pytest.raises(FileExistsError):
        subject.retain_result(result, tmp_path)
