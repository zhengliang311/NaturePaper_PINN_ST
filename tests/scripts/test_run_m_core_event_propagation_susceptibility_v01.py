from __future__ import annotations

import json
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

import pytest

import scripts.run_m_core_event_propagation_susceptibility_v01 as runner


@pytest.fixture
def workspace_tmp_path() -> Path:
    path = Path.cwd() / f".test-susceptibility-runner-{uuid.uuid4().hex}"
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path)


@dataclass(frozen=True)
class FakeCondition:
    condition_id: str
    planned_feedback_passage_share: float
    density_fraction: float
    event_id: str
    remaining_service_ratio: float


@dataclass(frozen=True)
class FakeRun:
    solver_grid_id: str
    condition: FakeCondition

    @property
    def run_id(self) -> str:
        return f"{self.solver_grid_id}_{self.condition.condition_id}"


@dataclass(frozen=True)
class FakeResult:
    run: FakeRun


def _condition_id(phi: float, density: float, event_id: str) -> str:
    return (
        f"PHI{int(phi * 100):03d}_D{int(density * 100):03d}_{event_id}"
    )


def _fake_runs() -> tuple[FakeRun, ...]:
    service = {"NO_EVENT": 1.0, "PARTIAL": 0.5, "FULL": 0.0}
    runs = [
        FakeRun(
            grid_id,
            FakeCondition(
                condition_id=_condition_id(phi, density, event_id),
                planned_feedback_passage_share=phi,
                density_fraction=density,
                event_id=event_id,
                remaining_service_ratio=service[event_id],
            ),
        )
        for grid_id in reversed(runner.GRID_ORDER)
        for phi, density in reversed(runner.COORDINATE_ORDER)
        for event_id in reversed(runner.EVENT_ORDER)
    ]
    return tuple(runs)


def _install_successful_model_fakes(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[list[str], list[tuple[str, str]], list[tuple[str, str, str, str]]]:
    execution_calls: list[str] = []
    compact_calls: list[tuple[str, str]] = []
    comparison_calls: list[tuple[str, str, str, str]] = []

    monkeypatch.setattr(runner, "fixed_runs", _fake_runs)

    def run_case(run: FakeRun) -> FakeResult:
        execution_calls.append(run.run_id)
        return FakeResult(run)

    def compact(event: FakeResult, reference: FakeResult) -> dict[str, object]:
        compact_calls.append((event.run.run_id, reference.run.run_id))
        return {
            "run_id": event.run.run_id,
            "solver_grid_id": event.run.solver_grid_id,
            "technical_validity": {"status": "VALID"},
            "baseline": {"status": "STABLE"},
            "observables": {"fixture_marker": event.run.condition.event_id},
            "event_increment_interpretable": True,
        }

    def compare(
        g2_event: FakeResult,
        g2_reference: FakeResult,
        g3_event: FakeResult,
        g3_reference: FakeResult,
    ) -> dict[str, object]:
        comparison_calls.append(
            (
                g2_event.run.run_id,
                g2_reference.run.run_id,
                g3_event.run.run_id,
                g3_reference.run.run_id,
            )
        )
        return {
            "condition_id": g2_event.run.condition.condition_id,
            "status": "QUALITATIVELY_CONSISTENT",
            "numerical_convergence_claimed": False,
        }

    monkeypatch.setattr(runner, "run_susceptibility_case", run_case)
    monkeypatch.setattr(runner, "build_compact_result", compact)
    monkeypatch.setattr(runner, "compare_grid_results", compare)
    return execution_calls, compact_calls, comparison_calls


def _expected_execution_order() -> list[str]:
    return [
        f"{grid_id}_{_condition_id(phi, density, event_id)}"
        for phi, density in runner.COORDINATE_ORDER
        for grid_id in runner.GRID_ORDER
        for event_id in runner.EVENT_ORDER
    ]


def test_execute_runs_exact_matrix_in_group_order_and_writes_only_compact_json(
    workspace_tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    execution_calls, compact_calls, comparison_calls = _install_successful_model_fakes(
        monkeypatch
    )
    output = workspace_tmp_path / "study"

    assert runner.execute(output, "fixture-source") == 0

    assert execution_calls == _expected_execution_order()
    assert len(compact_calls) == 16
    assert len(comparison_calls) == 8
    for event_id, call in zip(runner.EVENT_ORDER[1:] * 4, comparison_calls, strict=True):
        assert call[0].endswith(event_id)
        assert call[2].endswith(event_id)
        assert call[1].endswith("NO_EVENT")
        assert call[3].endswith("NO_EVENT")

    expected_files = {
        "environment.json",
        "plan.json",
        "study-summary.json",
        "run_summary.json",
        *(f"group-{label}.json" for label in runner.GROUP_LABELS.values()),
    }
    assert {path.name for path in output.iterdir()} == expected_files
    assert all(path.is_file() and path.suffix == ".json" for path in output.iterdir())

    plan = json.loads((output / "plan.json").read_text(encoding="utf-8"))
    assert plan["budget"] == {
        "case_count": 24,
        "network_steps": 86400,
        "cell_updates": 11520000,
    }
    assert [case["run_id"] for case in plan["cases"]] == execution_calls
    assert plan["execution_model"]["process_count"] == 1
    assert plan["execution_model"]["numerical_thread_count"] == 1
    assert plan["execution_model"]["machines_are_scientific_replicates"] is False
    assert plan["execution_model"]["solver_grids_are_statistical_replicates"] is False

    environment = json.loads((output / "environment.json").read_text(encoding="utf-8"))
    assert set(environment["execution_model"]["thread_environment"].values()) == {"1"}
    assert isinstance(environment["execution_model"]["python_no_user_site"], bool)
    assert environment["execution_model"]["machines_are_scientific_replicates"] is False
    assert environment["execution_model"]["solver_grids_are_statistical_replicates"] is False

    study = json.loads((output / "study-summary.json").read_text(encoding="utf-8"))
    assert study["status"] == "COMPLETE"
    assert study["interpretation_scope"]["scientific_claim_from_execution_alone"] is False
    assert [group["group_id"] for group in study["groups"]] == list(
        runner.GROUP_LABELS.values()
    )

    summary = json.loads((output / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "SUCCESS"
    assert (
        summary["attempted_cases"],
        summary["executed_cases"],
        summary["completed_cases"],
    ) == (24, 24, 24)


def test_case_failure_is_preserved_and_later_coordinate_groups_still_run(
    workspace_tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    execution_calls, _, _ = _install_successful_model_fakes(monkeypatch)
    failed_run_id = "G2_PHI000_D030_PARTIAL"
    original = runner.run_susceptibility_case

    def fail_one(run: FakeRun) -> FakeResult:
        if run.run_id == failed_run_id:
            execution_calls.append(run.run_id)
            raise RuntimeError("fixture event execution failed")
        return original(run)

    monkeypatch.setattr(runner, "run_susceptibility_case", fail_one)
    output = workspace_tmp_path / "study"

    assert runner.execute(output, "fixture-source") == 1

    assert execution_calls == _expected_execution_order()
    first_group = json.loads(
        (output / "group-phi000-d030.json").read_text(encoding="utf-8")
    )
    failed = next(item for item in first_group["case_results"] if item["run_id"] == failed_run_id)
    assert failed["status"] == "EXECUTION_FAILED"
    assert failed["error"]["error_type"] == "RuntimeError"
    assert "fixture event execution failed" in failed["error"]["message"]
    assert "RuntimeError" in failed["error"]["traceback"]

    last_group = json.loads(
        (output / "group-phi050-d040.json").read_text(encoding="utf-8")
    )
    assert last_group["status"] == "COMPLETED"
    summary = json.loads((output / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "FAILED"
    assert summary["attempted_cases"] == 24
    assert summary["executed_cases"] == 23
    assert summary["completed_cases"] == 23


def test_nonempty_output_is_rejected_before_any_case_execution(
    workspace_tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    execution_calls, _, _ = _install_successful_model_fakes(monkeypatch)
    output = workspace_tmp_path / "study"
    output.mkdir()
    (output / "existing.json").write_text("{}\n", encoding="utf-8")

    with pytest.raises(FileExistsError, match="must be empty"):
        runner.execute(output, "fixture-source")

    assert execution_calls == []
    assert [path.name for path in output.iterdir()] == ["existing.json"]


def test_main_exposes_only_the_two_campaign_arguments(
    workspace_tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed: list[tuple[Path, str]] = []

    def fake_execute(output_directory: Path, source_commit: str) -> int:
        observed.append((output_directory, source_commit))
        return 7

    monkeypatch.setattr(runner, "execute", fake_execute)
    output = workspace_tmp_path / "study"
    assert runner.main(
        ["--output-directory", str(output), "--source-commit", "fixture-source"]
    ) == 7
    assert observed == [(output.resolve(), "fixture-source")]
