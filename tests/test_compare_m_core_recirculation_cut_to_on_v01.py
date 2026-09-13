from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "compare_m_core_recirculation_cut_to_on_v01.py"
)
SPEC = importlib.util.spec_from_file_location("compare_m_core_recirculation_cut_to_on_v01", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
subject = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(subject)


def _effect(value: float) -> dict[str, float]:
    return {metric: value for metric in subject.COMMON_METRICS}


def _summary(topology: str, value: float) -> dict:
    cases = []
    for grid in subject.GRIDS:
        for structure in (
            "PF0_CROSS_FIFO_NONE",
            "PF1_NESTED_TWO_STRIP",
            "PF2_ACTIVE_PAIR_FULL_FIFO",
        ):
            cases.append(
                {
                    "status": "COMPLETE",
                    "case": {
                        "solver_grid_id": grid,
                        "topology_id": topology,
                        "restriction_structure_id": structure,
                        "epsilon": 0.8,
                    },
                    "classification": "K2",
                    "qualified_ordered_prefix": ["B", "A"],
                    "single_blocker_interpretable": True,
                    "boundaries": {
                        node: {
                            "physical_receiving_constraint": {
                                "first_persistent_start_time": 4.0 if node == "B" else 6.0
                            }
                        }
                        for node in ("B", "A")
                    },
                    "partial_fifo_node_C": {
                        "first_multi_blocker_time": None,
                        "maximum_simultaneous_blocker_count": 1,
                    },
                    "terminal_state_difference_at_32": {
                        "maximum_absolute_density_difference": 0.0,
                        "absolute_queue_difference": 0.0,
                        "total_mass_difference": 0.0,
                    },
                    "traffic_metrics": {
                        window: {
                            "values": {"not_compared": 999.0},
                            "reference_values": {"not_compared": -999.0},
                            "case_minus_reference": _effect(value),
                        }
                        for window in subject.WINDOWS
                    },
                }
            )
    result = {"status": "COMPLETE", "source_commit": topology, "cases": cases}
    if topology == subject.CUT_TOPOLOGY:
        result["topology_id"] = topology
        result["execution_complete"] = True
        result["scientific_checks_passed"] = True
        result["g4_trigger_assessment"] = {"triggered": False}
    return result


def test_comparison_uses_only_within_topology_event_effects() -> None:
    report = subject.compare_summaries(
        _summary(subject.CUT_TOPOLOGY, 3.0), _summary(subject.ON_TOPOLOGY, 1.0)
    )
    assert report["status"] == "COMPLETE"
    assert report["raw_cross_topology_totals_compared"] is False
    assert len(report["rows"]) == 6
    assert report["g4_trigger_assessment"]["triggered"] is False
    assert all(
        value == 2.0
        for row in report["rows"]
        for window in row["cut_minus_return_on_event_effect"].values()
        for value in window.values()
    )
    assert all(
        all(item["event_effect_difference_sign_agreement"][window].values())
        for item in report["cross_grid_checks"]
        for window in subject.WINDOWS
    )


def test_incomplete_or_wrong_topology_summary_is_rejected() -> None:
    cut = _summary(subject.CUT_TOPOLOGY, 1.0)
    cut["status"] = "INCOMPLETE"
    try:
        subject.compare_summaries(cut, _summary(subject.ON_TOPOLOGY, 1.0))
    except ValueError as exc:
        assert "must be COMPLETE" in str(exc)
    else:
        raise AssertionError("incomplete scientific summary was accepted")

    cut = _summary(subject.CUT_TOPOLOGY, 1.0)
    cut["status"] = "SCIENTIFIC_CHECKS_FAILED"
    cut["scientific_checks_passed"] = False
    try:
        subject.compare_summaries(cut, _summary(subject.ON_TOPOLOGY, 1.0))
    except ValueError as exc:
        assert "must be COMPLETE" in str(exc)
    else:
        raise AssertionError("failed scientific checks were accepted")

    cut = _summary(subject.CUT_TOPOLOGY, 1.0)
    cut["scientific_checks_passed"] = False
    try:
        subject.compare_summaries(cut, _summary(subject.ON_TOPOLOGY, 1.0))
    except ValueError as exc:
        assert "checks must both pass" in str(exc)
    else:
        raise AssertionError("COMPLETE summary with failed checks was accepted")


def test_trigger_metric_strict_sign_reversal_triggers_g4() -> None:
    cut = _summary(subject.CUT_TOPOLOGY, 3.0)
    for row in cut["cases"]:
        if row["case"]["solver_grid_id"] == "G3":
            for window in subject.WINDOWS:
                row["traffic_metrics"][window]["case_minus_reference"] = _effect(-3.0)
    report = subject.compare_summaries(cut, _summary(subject.ON_TOPOLOGY, 1.0))
    assessment = report["g4_trigger_assessment"]
    assert assessment["cut_on_event_effect_sign_reversal_cross_grid"] is True
    assert assessment["triggered"] is True


def test_zero_to_positive_change_does_not_trigger_g4() -> None:
    cut = _summary(subject.CUT_TOPOLOGY, 1.0)
    for row in cut["cases"]:
        if row["case"]["solver_grid_id"] == "G3":
            for window in subject.WINDOWS:
                row["traffic_metrics"][window]["case_minus_reference"] = _effect(3.0)
    report = subject.compare_summaries(cut, _summary(subject.ON_TOPOLOGY, 1.0))
    assessment = report["g4_trigger_assessment"]
    assert assessment["cut_on_event_effect_sign_reversal_cross_grid"] is False
    assert assessment["triggered"] is False


def test_nontrigger_metric_sign_reversal_does_not_trigger_g4() -> None:
    cut = _summary(subject.CUT_TOPOLOGY, 1.0)
    for row in cut["cases"]:
        grid_value = 2.0 if row["case"]["solver_grid_id"] == "G2" else 0.0
        for window in subject.WINDOWS:
            row["traffic_metrics"][window]["case_minus_reference"][
                "maximum_density"
            ] = grid_value
    report = subject.compare_summaries(cut, _summary(subject.ON_TOPOLOGY, 1.0))
    assessment = report["g4_trigger_assessment"]
    assert assessment["cut_on_event_effect_sign_reversal_cross_grid"] is False
    assert assessment["triggered"] is False
    assert any(
        not item["event_effect_difference_sign_agreement"]["2_to_20"][
            "maximum_density"
        ]
        for item in report["cross_grid_checks"]
    )
