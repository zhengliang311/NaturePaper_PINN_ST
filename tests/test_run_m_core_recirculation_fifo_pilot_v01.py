from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from cascade_pinn.mechanisms.m_core_recirculation_fifo_pilot_v01 import (
    LINK_ORDER,
    RecirculationFIFOCascadeCase,
)

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "run_m_core_recirculation_fifo_pilot_v01.py"
)
SPEC = importlib.util.spec_from_file_location("run_m_core_recirculation_fifo_pilot_v01", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
subject = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(subject)


def test_plan_has_fixed_matrix_source_commit_and_exact_budget() -> None:
    plan = subject.build_plan("recorded-source-commit")
    cases = plan["cases"]
    expected = [
        (grid, topology, structure, epsilon)
        for grid in ("G2", "G3")
        for topology in ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
        for structure in (
            "PF0_CROSS_FIFO_NONE",
            "PF1_NESTED_TWO_STRIP",
            "PF2_ACTIVE_PAIR_FULL_FIFO",
        )
        for epsilon in (0.0, 0.8)
    ]
    assert [
        (
            item["case"]["solver_grid_id"],
            item["case"]["topology_id"],
            item["case"]["restriction_structure_id"],
            item["case"]["epsilon"],
        )
        for item in cases
    ] == expected
    assert len(cases) == len({item["case_id"] for item in cases}) == 24
    assert all(
        isinstance(RecirculationFIFOCascadeCase(**item["case"]), RecirculationFIFOCascadeCase)
        for item in cases
    )
    assert plan["execution_scope"] == "DEVELOPMENT_PILOT"
    assert plan["formal_experiment_count"] == 0
    assert plan["source_commit"] == "recorded-source-commit"
    assert plan["pre_event_interval"] == [0.0, 2.0]
    assert plan["endpoint_interval"] == [2.0, 20.0]
    assert plan["analysis_interval"] == [2.0, 32.0]
    assert plan["minimum_persistent_receiving_duration"] == 0.25
    assert plan["budget"] == {
        "case_count": 24,
        "network_steps": 46080,
        "cell_updates": 7372800,
    }


def test_existing_output_directory_is_preserved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sentinel = tmp_path / "keep.txt"
    sentinel.write_text("existing result", encoding="utf-8")

    def unexpected_launch(directory: Path) -> dict:
        pytest.fail(f"existing directory must not launch {directory}")

    monkeypatch.setattr(subject, "launch_case", unexpected_launch)
    with pytest.raises(FileExistsError):
        subject.run_pilot(tmp_path, "source")
    assert list(tmp_path.iterdir()) == [sentinel]


def test_worker_command_fixes_numerical_threads_and_retains_native_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failed_process(command, *, stdout, stderr, env, check):
        assert command[0] == subject.sys.executable
        assert command[1:3] == ["-s", "-B"]
        assert command[-2] == "--worker-directory"
        assert Path(command[-1]) == tmp_path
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


def test_failed_probe_is_retained_and_remaining_cases_are_not_started(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []

    def failed_probe(directory: Path) -> dict:
        calls.append(directory)
        return {"case_id": directory.name, "status": "FAILED", "exit_code": 1}

    monkeypatch.setattr(subject, "launch_case", failed_probe)
    output = tmp_path / "pilot"
    assert subject.run_pilot(output, "source", max_workers=1) == 1
    summary = json.loads((output / "run_summary.json").read_text())
    assert len(calls) == 1
    assert summary == {
        "execution_scope": "DEVELOPMENT_PILOT",
        "max_workers": 1,
        "planned": 24,
        "attempted": 1,
        "succeeded": 0,
        "failed": 1,
        "not_started": 23,
        "receipts": [
            calls and {"case_id": calls[0].name, "status": "FAILED", "exit_code": 1}
        ],
    }


def test_first_case_is_a_serial_probe_before_bounded_parallel_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, bool]] = []
    pool_active = False

    def successful_launch(directory: Path) -> dict:
        calls.append((directory.name, pool_active))
        return {"case_id": directory.name, "status": "SUCCESS", "exit_code": 0}

    class RecordingPool:
        def __init__(self, *, max_workers: int) -> None:
            assert max_workers == 2

        def __enter__(self):
            nonlocal pool_active
            pool_active = True
            return self

        def map(self, function, directories):
            return [function(directory) for directory in directories]

        def __exit__(self, exc_type, exc, traceback) -> None:
            nonlocal pool_active
            pool_active = False

    monkeypatch.setattr(subject, "launch_case", successful_launch)
    monkeypatch.setattr(subject, "ThreadPoolExecutor", RecordingPool)
    output = tmp_path / "pilot"
    assert subject.run_pilot(output, "source", max_workers=2) == 0
    assert calls[0][1] is False
    assert all(in_pool for _, in_pool in calls[1:])
    summary = json.loads((output / "run_summary.json").read_text())
    assert summary["max_workers"] == 2
    assert (summary["planned"], summary["attempted"], summary["succeeded"]) == (24, 24, 24)


def _synthetic_segment(start: float) -> SimpleNamespace:
    density = np.asarray([[0.1, 0.2], [0.2, 0.3], [0.3, 0.4]], dtype=np.float64)
    return SimpleNamespace(
        times=np.asarray([start, start + 1.0, start + 2.0], dtype=np.float64),
        link_densities={key: density.copy() for key in LINK_ORDER},
        queues=np.asarray([1.0, 2.0, 0.0], dtype=np.float64).reshape(3, 1, 1),
        reconstructed_network_mass=np.asarray([1.0, 2.0, 3.0]),
        admitted_rates=np.asarray([0.2, 0.3], dtype=np.float64).reshape(2, 1, 1),
        sink_discharge_rates=np.asarray(
            [[[0.1], [0.2]], [[0.3], [0.4]]], dtype=np.float64
        ),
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


def test_lightweight_retention_preserves_required_axes_and_budget(tmp_path: Path) -> None:
    links = tuple(
        SimpleNamespace(link_id=key, fd=SimpleNamespace(jam_density=1.0), dx=0.5, n_cells=2)
        for key in LINK_ORDER
    )
    result = SimpleNamespace(
        inputs=SimpleNamespace(
            network=SimpleNamespace(links=links),
            source_arrival_rate=0.5,
            lane_counts={key: 1 for key in LINK_ORDER},
        ),
        pre_event=_synthetic_segment(0.0),
        analysis=_synthetic_segment(2.0),
    )
    retained = subject.retain_result(result, tmp_path)
    assert retained["budget"] == {
        "case_count": 1,
        "segment_count": 2,
        "network_steps": 4,
        "cell_updates": 48,
    }
    assert retained["lane_counts"] == {key: 1 for key in LINK_ORDER}
    for label in ("pre", "analysis"):
        metrics = retained["metrics"][label]
        assert metrics["density_min"] == 0.1
        assert metrics["density_max"] == 0.4
        assert metrics["queue_peak"] == 2.0
        assert metrics["queue_terminal"] == 0.0
        assert metrics["queue_time_integral"] == pytest.approx(2.5)
        assert metrics["network_mass_terminal"] == 3.0
        assert metrics["network_time_integral"] == pytest.approx(4.0)
        assert metrics["attempted_arrivals"] == pytest.approx(1.0)
        assert metrics["admitted"] == pytest.approx(0.5)
        assert metrics["discharged"] == pytest.approx(1.0)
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
        assert stored["analysis_density"].shape == (3, 6, 2)
        assert stored["analysis_sink_discharge"].shape == (2, 2)
        for key in LINK_ORDER:
            np.testing.assert_array_equal(
                stored[f"analysis_flux_{key}"], np.arange(6).reshape(2, 3)
            )
