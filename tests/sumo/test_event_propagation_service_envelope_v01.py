from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from cascade_pinn.sumo import event_propagation_service_envelope_v01 as design
from cascade_pinn.sumo import event_propagation_service_mapping_v01 as mapping
from cascade_pinn.sumo import recirculation_transfer_pilot_v01 as legacy


ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = (
    ROOT
    / "configs"
    / "physics"
    / "m_core_event_propagation_sumo_service_envelope_v0.1.json"
)
RUNNER_PATH = (
    ROOT
    / "scripts"
    / "sumo"
    / "run_m_core_event_propagation_service_envelope_v01.py"
)
SPEC = importlib.util.spec_from_file_location("service_envelope_runner", RUNNER_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _forbid_unmocked_local_traffic(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("focused local tests must not execute SUMO traffic")

    monkeypatch.setattr(runner, "_execute_saturated_validation", forbidden)
    monkeypatch.setattr(runner, "_execute_network_case", forbidden)


def test_config_reuses_exact_capacity_staircase_and_freezes_budget() -> None:
    config = _config()
    runner._validate_config(config)

    assert design.capacity_points()[0].crossings_per_120_cycles == 0
    assert design.capacity_points()[21].crossings_per_120_cycles == 180
    assert design.capacity_points()[36].crossings_per_120_cycles == 320
    assert design.capacity_points()[-1].crossings_per_120_cycles == 400
    assert tuple(
        config["measured_capacity_staircase"][
            "primary_crossings_per_120_cycles_by_green_step"
        ]
    ) == design.FROZEN_CAPACITY_CROSSINGS_120_CYCLES
    assert config["budget"]["stage_A_saturated_composite_validation"] == {
        "run_count": 4,
        "maximum_sumo_steps": 24000,
    }
    assert config["budget"]["stage_B_full_network"] == {
        "run_count": 6,
        "maximum_sumo_steps": 36000,
    }
    assert config["budget"]["maximum_sumo_steps"] == 60000


def test_four_composite_programmes_bracket_every_cumulative_prefix() -> None:
    config = _config()
    programmes = design.saturated_validation_programmes()

    assert [programme.validation_id for programme in programmes] == [
        "PHI000_LOWER",
        "PHI000_UPPER",
        "PHI050_LOWER",
        "PHI050_UPPER",
    ]
    for programme in programmes:
        contract = design.programme_prefix_contract(programme)
        assert contract["passed"] is True
        frozen = config["signal_service_envelopes"][
            "frozen_event_green_seconds_by_cycle"
        ][f"{programme.planned_feedback_share:.1f}"][programme.side.value]
        assert list(programme.green_seconds_by_cycle) == frozen
        for target, predicted in zip(
            programme.target_service_vehicles_by_cycle,
            programme.predicted_service_vehicles_by_cycle,
            strict=True,
        ):
            if programme.side is design.EnvelopeSide.LOWER:
                assert predicted <= target
            else:
                assert predicted >= target


def test_network_and_demand_reuse_single_lane_signal_and_exact_phi_roster() -> None:
    assert design.classify_cascade is legacy.classify_cascade
    assert design.persistent_intervals is legacy.persistent_intervals

    zero_counts = design.loop_counts_for_source_cohort(0.0)
    half_counts = design.loop_counts_for_source_cohort(0.5)
    assert len(zero_counts) == 150 and sum(zero_counts) == 0
    assert len(half_counts) == 75 and sum(half_counts) == 75

    assets = design.full_network_plain_xml_assets(0.5)
    edges = ET.fromstring(assets["edges.edg.xml"])
    assert {edge.attrib["numLanes"] for edge in edges} == {"1"}
    assert {edge.attrib["speed"] for edge in edges} == {"5.0"}
    connections = ET.fromstring(assets["connections.con.xml"])
    controlled = [
        (
            row.attrib["from"],
            row.attrib["to"],
            row.attrib["linkIndex"],
        )
        for row in connections
        if "linkIndex" in row.attrib
    ]
    assert controlled == [
        ("DOWNSTREAM", "RETURN_OUT", "0"),
        ("DOWNSTREAM", "PRIMARY_EXIT", "1"),
    ]
    routes = ET.fromstring(assets["routes.rou.xml"])
    vehicle_type = next(row for row in routes if row.tag == "vType")
    assert vehicle_type.attrib["length"] == "5.0"
    assert vehicle_type.attrib["minGap"] == "7.0"
    assert vehicle_type.attrib["tau"] == "0.6"
    assert vehicle_type.attrib["sigma"] == "0.0"


def test_inherited_classification_enforces_strict_k2_and_no_a_for_k1() -> None:
    k2 = design.classify_cascade(
        [True] * 50,
        [False] * 10 + [True] * 40,
        start_time_seconds=600.2,
    )
    assert k2.label == "K2"
    assert design.classification_contract(k2)["passed"] is True
    assert k2.first_b_start_seconds < k2.first_a_start_seconds

    simultaneous = design.classify_cascade(
        [True] * 50,
        [True] * 50,
        start_time_seconds=600.2,
    )
    assert simultaneous.label == "UNORDERED_SIMULTANEOUS"
    assert simultaneous.label != "K2"

    k1 = design.classify_cascade(
        [True] * 50,
        [True] * 24 + [False] * 26,
        start_time_seconds=600.2,
    )
    assert k1.label == "K1"
    assert not k1.a_intervals
    contract = design.classification_contract(k1)
    assert contract["K1_forbids_persistent_A"] is True
    assert contract["passed"] is True


def _no_event(phi: float, *, valid: bool = True) -> dict:
    return {
        "case_id": f"NO_EVENT_{phi}",
        "planned_feedback_share": phi,
        "arm": design.NetworkArm.NO_EVENT.value,
        "technical_valid": valid,
        "pre_event_classification": {"label": "K0"},
        "classification": {"label": "K0"},
        "pre_event_source_queue_intervals": [],
        "source_queue_intervals": [],
        "pre_event_matches_no_event": True,
        "classification_contract_passed": True,
        "event_exposure_passed": None,
        "executed_simulation_steps": 6000,
    }


def _event(phi: float, arm: design.NetworkArm, label: str) -> dict:
    return {
        "case_id": f"EVENT_{phi}_{arm.value}",
        "planned_feedback_share": phi,
        "arm": arm.value,
        "technical_valid": True,
        "pre_event_classification": {"label": "K0"},
        "classification": {"label": label},
        "pre_event_source_queue_intervals": [],
        "source_queue_intervals": [],
        "pre_event_matches_no_event": True,
        "classification_contract_passed": True,
        "event_exposure_passed": True,
        "executed_simulation_steps": 6000,
    }


def _complete_results(*, phi_zero_upper: str = "K2") -> list[dict]:
    return [
        _no_event(0.0),
        _no_event(0.5),
        _event(0.0, design.NetworkArm.EVENT_LOWER, "K2"),
        _event(0.0, design.NetworkArm.EVENT_UPPER, phi_zero_upper),
        _event(0.5, design.NetworkArm.EVENT_LOWER, "K1"),
        _event(0.5, design.NetworkArm.EVENT_UPPER, "K1"),
    ]


def test_no_event_invalidity_and_envelope_disagreement_fail_closed() -> None:
    invalid = _no_event(0.0)
    invalid["source_queue_intervals"] = [{"duration_seconds": 5.0}]
    assert design.assess_no_event_physical_validity(invalid)["passed"] is False

    divergent = design.terminal_decision(_complete_results(phi_zero_upper="K1"))
    assert divergent["status"] == "ACTUATION_OR_GENERATOR_SENSITIVE"
    assert divergent["claim_authorized"] is False


def test_only_both_envelopes_preserving_the_ctm_pair_authorizes_claim() -> None:
    preserved = design.terminal_decision(_complete_results())
    assert preserved["status"] == "CONDITIONAL_CROSS_GENERATOR_CONTRAST_PRESERVED"
    assert preserved["claim_authorized"] is True

    wrong = _complete_results()
    wrong[2]["classification"] = {"label": "K1"}
    wrong[3]["classification"] = {"label": "K1"}
    rejected = design.terminal_decision(wrong)
    assert rejected["status"] == "CROSS_GENERATOR_CONTRAST_NOT_PRESERVED"
    assert rejected["claim_authorized"] is False


def _arguments(output: Path, acknowledgement: str) -> argparse.Namespace:
    return argparse.Namespace(
        config=CONFIG_PATH,
        output_dir=output,
        sumo_binary="sumo",
        netconvert_binary="netconvert",
        server_execution_ack=acknowledgement,
    )


def test_linux_ack_fails_before_binary_start_output_or_traffic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with tempfile.TemporaryDirectory(
        prefix="service-envelope-ack-", dir=ROOT
    ) as temporary:
        output = Path(temporary) / "forbidden-output"

        def forbidden_binary(*_: object, **__: object) -> object:
            raise AssertionError("binary must not start before server acknowledgement")

        monkeypatch.setattr(runner, "_binary_version", forbidden_binary)
        monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
        with pytest.raises(runner.ServiceEnvelopeRunError, match="acknowledgement"):
            runner.run_study(_arguments(output, "WRONG_ACK"))
        assert not output.exists()

        monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
        ack = _config()["execution_policy"]["required_server_acknowledgement"]
        with pytest.raises(runner.ServiceEnvelopeRunError, match="Linux server"):
            runner.run_study(_arguments(output, ack))
        assert not output.exists()


def _valid_version(binary: str) -> dict:
    return {
        "command": binary,
        "return_code": 0,
        "first_line": f"Eclipse SUMO {binary} 1.25.0",
    }


def _mock_network_result(case: design.NetworkCase) -> dict:
    if case.arm is design.NetworkArm.NO_EVENT:
        result = _no_event(case.planned_feedback_share)
    else:
        result = _event(
            case.planned_feedback_share,
            case.arm,
            design.EXPECTED_CTM_CLASS_BY_PHI[case.planned_feedback_share],
        )
    result["case_id"] = case.case_id
    result["_pre_event_snapshot"] = {"phi": case.planned_feedback_share}
    return result


def test_mocked_runner_executes_four_plus_six_and_writes_only_compact_outputs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with tempfile.TemporaryDirectory(
        prefix="service-envelope-success-", dir=ROOT
    ) as temporary:
        output = Path(temporary) / "result"
        ack = _config()["execution_policy"]["required_server_acknowledgement"]
        monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
        monkeypatch.setattr(runner, "_binary_version", _valid_version)
        monkeypatch.setattr(runner, "_compile_assets", lambda *args, **kwargs: None)
        monkeypatch.setattr(
            runner,
            "_execute_saturated_validation",
            lambda programme, *args, **kwargs: {
                "validation_id": programme.validation_id,
                "validation_passed": True,
                "executed_simulation_steps": 6000,
            },
        )
        monkeypatch.setattr(
            runner,
            "_execute_network_case",
            lambda case, *args, **kwargs: _mock_network_result(case),
        )

        assert runner.run_study(_arguments(output, ack)) == 0
        assert {path.name for path in output.iterdir()} == {
            "run.log",
            "run-summary.json",
        }
        summary = json.loads(
            (output / "run-summary.json").read_text(encoding="utf-8")
        )
        assert (
            summary["status"]
            == "CONDITIONAL_CROSS_GENERATOR_CONTRAST_PRESERVED"
        )
        assert summary["budget"]["executed"] == {
            "stage_A_saturated_composite_run_count": 4,
            "stage_A_sumo_steps": 24000,
            "stage_B_full_network_run_count": 6,
            "stage_B_sumo_steps": 36000,
            "total_sumo_steps": 60000,
        }


def test_saturated_failure_consumes_only_stage_a_and_never_starts_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with tempfile.TemporaryDirectory(
        prefix="service-envelope-stage-a-", dir=ROOT
    ) as temporary:
        output = Path(temporary) / "stage-a-hold"
        ack = _config()["execution_policy"]["required_server_acknowledgement"]
        monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
        monkeypatch.setattr(runner, "_binary_version", _valid_version)
        monkeypatch.setattr(runner, "_compile_assets", lambda *args, **kwargs: None)
        monkeypatch.setattr(
            runner,
            "_execute_saturated_validation",
            lambda programme, *args, **kwargs: {
                "validation_id": programme.validation_id,
                "validation_passed": programme.validation_id != "PHI000_LOWER",
                "executed_simulation_steps": 6000,
            },
        )

        assert runner.run_study(_arguments(output, ack)) == 2
        summary = json.loads(
            (output / "run-summary.json").read_text(encoding="utf-8")
        )
        assert summary["status"] == "SATURATED_ENVELOPE_VALIDATION_FAILED"
        assert summary["budget"]["executed"]["stage_A_sumo_steps"] == 24000
        assert summary["budget"]["executed"]["stage_B_sumo_steps"] == 0


def test_runner_has_no_top_level_traci_or_large_artifact_outputs() -> None:
    tree = ast.parse(RUNNER_PATH.read_text(encoding="utf-8"))
    imports = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert "traci" not in imports
    source = RUNNER_PATH.read_text(encoding="utf-8")
    for suffix in (".csv", ".npz", ".npy", ".ckpt", "trace.jsonl"):
        assert suffix not in source
    assert _config()["execution_policy"]["allowed_output_files"] == [
        "run.log",
        "run-summary.json",
    ]
