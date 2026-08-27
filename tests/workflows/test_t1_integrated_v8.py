from __future__ import annotations

import copy
import json
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

import cascade_pinn.verification.t1_integrated_v8 as v8
from cascade_pinn.physics.integrated_signal_network import NetworkSignalPlan
from cascade_pinn.physics.signals import SignalMovement


@pytest.fixture(scope="module")
def frozen_arms() -> tuple[v8.FrozenArmDefinition, ...]:
    return v8.build_frozen_v8_arms()


@pytest.fixture(scope="module")
def report() -> dict[str, object]:
    return v8.run_t1_integrated_v8_falsification()


def _case(report: dict[str, object], case_id: str) -> dict[str, object]:
    matches = [
        item
        for item in report["case_assessments"]  # type: ignore[index]
        if item["case_id"] == case_id
    ]
    assert len(matches) == 1
    return matches[0]


def _arm(
    arms: tuple[v8.FrozenArmDefinition, ...],
    suffix: str,
) -> v8.FrozenArmDefinition:
    matches = [item for item in arms if item.arm_id.endswith(suffix)]
    assert len(matches) == 1
    return matches[0]



def _mutable_semantic_tree(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _mutable_semantic_tree(item) for key, item in value.items()}
    if type(value) is tuple:
        return tuple(_mutable_semantic_tree(item) for item in value)
    return value

def test_frozen_yaml_scope_sha_and_safe_parser_are_fail_closed(
    tmp_path: Path,
) -> None:
    specification = v8.load_frozen_v8_specification()
    assert specification.sha256 == v8.FROZEN_V8_SPEC_SHA256
    assert specification.sha256 == (
        "499de9e682fc337f7a4baa0a9677d3627605e460ba214e1c2b185f809513f126"
    )
    assert specification.analysis_contract_sha256 == (
        v8.FROZEN_V8_ANALYSIS_CONTRACT_SHA256
    )
    assert specification.analysis_contract_sha256 == (
        "8a886752d8373579d6bb0f8a0b1311ba40983cb4504e7ab3dd253781f06d5269"
    )
    assert v8._json_sha256(
        v8._analysis_contract_payload(specification.document)
    ) == specification.analysis_contract_sha256
    assert specification.document["domain_scope"]["network_meaning"] == (
        "road_transportation_network_only"
    )
    assert specification.document["scientific_positioning"]["time_basis"] == (
        "model_time_units"
    )
    assert specification.document["scientific_positioning"][
        "seconds_per_model_time_unit"
    ] is None
    assert specification.document["scientific_positioning"][
        "duration_minutes"
    ] is None
    assert specification.document["scientific_positioning"][
        "physical_calibration"
    ]["status"] == "BLOCKED"

    drifted = tmp_path / "drifted.yaml"
    raw = v8.FROZEN_V8_SPEC_PATH.read_bytes()
    drifted.write_bytes(raw.replace(b"step_count: 4", b"step_count: 5", 1))
    with pytest.raises(v8.FrozenSpecificationError, match="SHA-256"):
        v8.load_frozen_v8_specification(drifted)

    with pytest.raises(v8.FrozenSpecificationError):
        v8._safe_yaml_load(b"duplicate: 1\nduplicate: 2\n")


def test_all_frozen_definitions_are_exactly_bound(
    frozen_arms: tuple[v8.FrozenArmDefinition, ...],
) -> None:
    assert len(frozen_arms) == 28
    assert len({arm.arm_id for arm in frozen_arms}) == 28
    assert sum(arm.case_id == v8.CF1_ID for arm in frozen_arms) == 2
    assert sum(arm.case_id == v8.CF2_ID for arm in frozen_arms) == 2
    assert sum(arm.case_id == v8.CF3_ID for arm in frozen_arms) == 24
    for arm in frozen_arms:
        assert arm.specification_sha256 == v8.FROZEN_V8_SPEC_SHA256
        assert (
            arm.analysis_contract_sha256
            == v8.FROZEN_V8_ANALYSIS_CONTRACT_SHA256
        )
        assert arm.definition_sha256 == v8._json_sha256(v8._arm_payload(arm))
        assert arm.network.dt == 0.1
        assert arm.plans[0].configuration.dt == 0.1
        assert arm.plans[0].steps == arm.coordinates["steps"]
        assert all(
            movement in arm.plans[0].configuration.movements
            for movement in arm.plans[0].configuration.movements
        )


def test_complete_development_report_has_exact_frozen_outcomes(
    report: dict[str, object],
) -> None:
    assert report["status"] == "PASS"
    assert report["report_schema_version"] == "0.8.1"
    assert report["specification_sha256"] == v8.FROZEN_V8_SPEC_SHA256
    assert (
        report["analysis_contract_sha256"]
        == v8.FROZEN_V8_ANALYSIS_CONTRACT_SHA256
    )
    assert (
        report["arm_definition_manifest_sha256"]
        == v8.FROZEN_V8_DEVELOPMENT_ARM_MANIFEST_SHA256
    )
    assert (
        report["report_content_sha256"]
        == v8.FROZEN_V8_DEVELOPMENT_REPORT_CONTENT_SHA256
    )
    v8.validate_t1_integrated_v8_report(
        report,  # type: ignore[arg-type]
        expected_content_sha256=v8.FROZEN_V8_DEVELOPMENT_REPORT_CONTENT_SHA256,
    )
    assert report["execution_integrity_status"] == "PASS"
    assert report["scientific_falsification_status"] == "PASS"
    assert report["formal_replay_claimed"] is False
    assert report["execution_phase"] == (
        "development_validation_not_formal_repository_evidence_replay"
    )
    assert report["network_domain"] == "road_transportation_network_only"
    assert report["scientific_scope"] == "software_model_falsification_only"
    assert report["time_basis"] == "model_time_units"
    assert report["seconds_per_model_time_unit"] is None
    assert report["duration_minutes"] is None
    assert report["physical_calibration_status"] == "BLOCKED"
    assert report["external_preregistration"] is False
    assert report["gate_status"] == "NOT_ASSESSED"
    assert report["empirical_cascade_claim_supported"] is False
    assert report["causal_intervention_claim_supported"] is False
    assert report["nature_or_subjournal_readiness_claim_supported"] is False
    assert report["scheduled_arm_count"] == 28
    assert report["retained_arm_count"] == 28
    assert report["error_arm_count"] == 0
    assert report["failed_arm_count"] == 0
    json.dumps(report, sort_keys=True, allow_nan=False)

    cf1 = _case(report, v8.CF1_ID)
    assert cf1["status"] == "PASS"
    assert cf1["endpoint_values_model_mass_units"] == {
        "full_cross_fifo": 0.0,
        "lane_specific_partial_fifo": 20.0,
    }
    assert cf1["scientific_outcome"]["contrast_model_mass_units"] == 20.0

    cf2 = _case(report, v8.CF2_ID)
    assert cf2["status"] == "PASS"
    assert cf2["endpoint_values_model_mass_units"] == {
        "canonical_safe_alternating": 100.0,
        "exact_edge_omission_joint_phase_negative_control": 400.0,
    }
    assert cf2["scientific_outcome"]["contrast_model_mass_units"] == 300.0
    assert cf2["canonical_conflict_audit"] == {
        "safe_conflicting_positive_capacity_event_count": 0,
        "negative_control_conflicting_positive_capacity_event_count": 40,
        "status": "PASS",
    }
    assert cf2["negative_control_candidate_controller_eligible"] is False
    assert cf2["negative_control_is_control_evidence"] is False

    cf3 = _case(report, v8.CF3_ID)
    assert cf3["status"] == "PASS"
    primary = cf3["primary"]
    assert primary["reversal_classification"] == "direction_reversal"
    assert primary["topologies"]["DAG"][
        "delta_candidate_minus_baseline_model_mass_units"
    ] == pytest.approx(12.764321460730002, rel=0.0, abs=1.0e-12)
    assert primary["topologies"]["CYCLE"][
        "delta_candidate_minus_baseline_model_mass_units"
    ] == pytest.approx(-10.816666481762866, rel=0.0, abs=1.0e-12)
    robustness = {
        item["scenario_id"]: (
            item["topologies"]["DAG"][
                "delta_candidate_minus_baseline_model_mass_units"
            ],
            item["topologies"]["CYCLE"][
                "delta_candidate_minus_baseline_model_mass_units"
            ],
        )
        for item in cf3["robustness"]
    }
    expected = {
        "beta_075_h40": (11.046817413241797, -11.01425778464801),
        "beta_085_h40": (14.550864204302457, -10.550552447441135),
        "beta_075_h45": (35.111575823479996, -11.5333807424621),
        "beta_080_h45": (39.08003063258769, -10.728962689030254),
        "beta_085_h45": (43.15553019543188, -9.818269053490496),
    }
    assert robustness.keys() == expected.keys()
    for scenario_id, observed in robustness.items():
        assert observed == pytest.approx(
            expected[scenario_id],
            rel=0.0,
            abs=1.0e-12,
        )


def test_every_arm_reports_full_boundaries_mass_and_unified_binding(
    report: dict[str, object],
) -> None:
    for arm in report["arms"]:
        assert arm["execution_status"] == "PASS"
        assert arm[
            "unified_topology_signal_incident_partial_fifo_same_run"
        ] is True
        assert arm["positive_movement_cycle_definition"] == (
            "horizon_union_of_positive_beta_movements_with_effective_factor_"
            "positive_in_at_least_one_step"
        )
        assert type(arm["horizon_union_positive_movement_graph_has_cycle"]) is bool
        assert type(arm["positive_capacity_cycle_event_steps"]) is list
        assert arm["mass_closure"]["status"] == "PASS"
        assert arm["mass_closure"]["stepwise_pass"] is True
        assert arm["mass_closure"]["cumulative_pass"] is True
        assert all(value == 0 for value in arm["hard_constraint_counts"].values())
        coordinates = arm["coordinates"]
        steps = coordinates["steps"]
        if arm["case_id"] == v8.CF3_ID:
            cycle_candidate = (
                coordinates["topology_id"] == "CYCLE"
                and coordinates["policy_id"] == "candidate_branch_open"
            )
            assert (
                arm["horizon_union_positive_movement_graph_has_cycle"]
                is cycle_candidate
            )
            assert arm["positive_capacity_cycle_event_steps"] == (
                list(range(steps)) if cycle_candidate else []
            )
        source_count = sum(
            record["boundary_kind"] == "external_source"
            for record in arm["full_boundary_records"]
        )
        assert source_count == steps
        boundary_count = 3
        if (
            arm["case_id"] == v8.CF3_ID
            and coordinates["topology_id"] == "CYCLE"
        ):
            boundary_count = 2
        assert len(arm["full_boundary_records"]) == boundary_count * steps
        for boundary in arm["full_boundary_records"]:
            assert boundary["time_end_model_time_units"] > boundary[
                "time_start_model_time_units"
            ]
            if boundary["boundary_kind"] == "external_source":
                assert "configured_source_demand_rate" in boundary
                assert "source_link_receiving_rate" in boundary
                assert "realized_admitted_rate" in boundary
            else:
                assert "configured_sink_supply_rate" in boundary
                assert "sink_link_sending_rate" in boundary
                assert "realized_discharged_rate" in boundary
        assert len(arm["node_movement_flow_history"]) >= steps
        assert len(arm["link_density_history"]) >= 3
        assert len(arm["link_interface_flow_history"]) >= 3
        assert arm["start_time_model_time_units"] == 0.0
        assert arm["seconds_per_model_time_unit"] is None
        assert arm["duration_minutes"] is None
        for node in arm["signal_transition_and_factor_history"].values():
            assert node[
                "effective_equals_signal_times_incident_exactly"
            ] is True
            assert len(node["steps"]) == steps


@pytest.mark.parametrize(
    ("value", "expected", "outcome"),
    [
        (0.0, "greater", "null"),
        (2.0, "greater", "expected_direction_below_or_equal_sesoi"),
        (-2.0, "greater", "opposite_direction"),
        (0.0, "less", "null"),
        (-2.0, "less", "expected_direction_below_or_equal_sesoi"),
        (2.0, "less", "opposite_direction"),
    ],
)
def test_null_nonreversal_and_threshold_failures_are_retained(
    value: float,
    expected: str,
    outcome: str,
) -> None:
    assessment = v8.classify_frozen_contrast(
        value,
        expected=expected,
        sesoi=5.0,
    )
    assert assessment["status"] == "FAIL"
    assert assessment["outcome_classification"] == outcome
    assert assessment["retained"] is True


def test_identity_topology_and_schedule_mutations_fail_before_execution(
    frozen_arms: tuple[v8.FrozenArmDefinition, ...],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def must_not_run(*args: object, **kwargs: object) -> None:
        raise AssertionError("a drifted arm reached numerical execution")

    monkeypatch.setattr(v8, "run_integrated_signal_network", must_not_run)

    identity_arm = _arm(frozen_arms, "::lane_specific_partial_fifo")
    identity_plan = identity_arm.plans[0]
    changed_configuration = replace(
        identity_plan.configuration,
        movements=tuple(reversed(identity_plan.configuration.movements)),
    )
    changed_identity_plan = replace(
        identity_plan,
        configuration=changed_configuration,
    )
    with pytest.raises(v8.FrozenDefinitionMismatch, match="differs"):
        v8.execute_frozen_v8_arm(
            replace(identity_arm, plans=(changed_identity_plan,))
        )

    schedule_arm = _arm(frozen_arms, "::canonical_safe_alternating")
    schedule_plan = schedule_arm.plans[0]
    changed_requests = list(schedule_plan.request_by_step)
    changed_requests[1] = schedule_plan.configuration.phases[1].phase_id
    changed_schedule_plan = NetworkSignalPlan(
        schedule_plan.node_id,
        schedule_plan.configuration,
        schedule_plan.initial_phase_id,
        tuple(changed_requests),
        schedule_plan.incident_factor_by_step,
    )
    with pytest.raises(v8.FrozenDefinitionMismatch, match="differs"):
        v8.execute_frozen_v8_arm(
            replace(schedule_arm, plans=(changed_schedule_plan,))
        )

    cycle_arm = _arm(frozen_arms, "::CYCLE_candidate")
    dag_arm = _arm(frozen_arms, "::DAG_candidate")
    with pytest.raises(v8.FrozenDefinitionMismatch, match="differs"):
        v8.execute_frozen_v8_arm(
            replace(cycle_arm, network=dag_arm.network)
        )


@pytest.mark.parametrize(
    "mutation",
    [
        "schema",
        "cross_case_dt",
        "cf1_formula",
        "cf1_contrast",
        "cf1_direction",
        "cf1_sesoi",
        "cf1_rule",
        "cf2_removed_edge",
        "cf2_derivation",
        "cf3_beta",
        "cf3_signal_key",
        "cf3_topology_edit",
        "cf3_factorial",
        "hard_maximum",
        "retention",
        "formal_selective_reporting",
    ],
)
def test_typed_analysis_contract_rejects_semantic_mutations(
    mutation: str,
) -> None:
    document = _mutable_semantic_tree(
        v8.load_frozen_v8_specification().document
    )
    cf1, cf2, cf3 = document["counterexamples"]
    if mutation == "schema":
        document["schema_version"] = "0.8.2"
    elif mutation == "cross_case_dt":
        cf1["time_metadata"]["dt"] = 0.2
    elif mutation == "cf1_formula":
        cf1["endpoint"]["formula_id"] = "unbound_formula"
    elif mutation == "cf1_contrast":
        cf1["endpoint"]["contrast"] = "full_cross_fifo - lane_specific_partial_fifo"
    elif mutation == "cf1_direction":
        cf1["endpoint"]["expected_direction"] = (
            "full_cross_fifo > lane_specific_partial_fifo"
        )
    elif mutation == "cf1_sesoi":
        cf1["endpoint"]["sesoi_model_mass"] = 4.0
    elif mutation == "cf1_rule":
        cf1["endpoint"]["success_rule"] = "contrast_nonnegative"
    elif mutation == "cf2_removed_edge":
        cf2["unique_mutation"]["exact_removed_edges"] = ()
    elif mutation == "cf2_derivation":
        cf2["deterministic_phase_derivation"]["algorithm"] = "greedy"
    elif mutation == "cf3_beta":
        cf3["primary_four_arm_design"]["beta_branch"] = 0.7
    elif mutation == "cf3_signal_key":
        cf3["signal"]["signal_factors"].pop("primary_sink_movement")
    elif mutation == "cf3_topology_edit":
        cf3["exact_cycle_to_dag_edit"]["changes"][0]["dag_value"] = "a"
    elif mutation == "cf3_factorial":
        cf3["primary_four_arm_design"]["required_arms"][3][
            "topology_id"
        ] = "DAG"
    elif mutation == "hard_maximum":
        document["required_reporting_and_validation"]["hard_constraints"][
            "negative_flow_count_max"
        ] = 1
    elif mutation == "retention":
        document["freeze_governance"]["outcome_retention"][
            "retain_execution_errors"
        ] = False
    elif mutation == "formal_selective_reporting":
        document["formal_replay_contract"]["selective_reporting_allowed"] = True
    else:
        raise AssertionError(f"unhandled mutation {mutation}")
    with pytest.raises(v8.FrozenSpecificationError):
        v8._analysis_contract_payload(document)


@pytest.mark.parametrize(
    ("suffix", "message"),
    [
        ("lane_specific_partial_fifo", "CF1 executable arms differ"),
        (
            "exact_edge_omission_joint_phase_negative_control",
            "CF2 executable arms differ",
        ),
        ("DAG_candidate", "CF3 policy arms differ"),
    ],
)
def test_executable_mutation_closure_rejects_hidden_arm_drift(
    frozen_arms: tuple[v8.FrozenArmDefinition, ...],
    monkeypatch: pytest.MonkeyPatch,
    suffix: str,
    message: str,
) -> None:
    original = v8._mutable_arm_payload

    def drifted_payload(arm: v8.FrozenArmDefinition) -> dict[str, Any]:
        payload = original(arm)
        if arm.arm_id.endswith(f"::{suffix}"):
            payload["network"]["mass_balance_tolerance"] = 2.0e-12
        return payload

    monkeypatch.setattr(v8, "_mutable_arm_payload", drifted_payload)
    with pytest.raises(v8.FrozenSpecificationError, match=message):
        v8._validate_arm_mutation_closure(frozen_arms)

def test_stateful_endpoint_subclass_is_rejected_before_projection(
    frozen_arms: tuple[v8.FrozenArmDefinition, ...],
) -> None:
    class StatefulEndpoint(SignalMovement):
        __slots__ = ("_reads",)

        def __getattribute__(self, name: str) -> Any:
            if name == "outgoing_link_id":
                reads = object.__getattribute__(self, "_reads")
                object.__setattr__(self, "_reads", reads + 1)
                if reads:
                    return "stateful_endpoint_drift"
            return object.__getattribute__(self, name)

    arm = _arm(frozen_arms, "::lane_specific_partial_fifo")
    endpoint = arm.endpoint_movement
    assert endpoint is not None
    stateful = object.__new__(StatefulEndpoint)
    object.__setattr__(stateful, "incoming_link_id", endpoint.incoming_link_id)
    object.__setattr__(stateful, "outgoing_link_id", endpoint.outgoing_link_id)
    object.__setattr__(stateful, "_reads", 0)

    with pytest.raises(TypeError, match="exact SignalMovement"):
        replace(arm, endpoint_movement=stateful)


def test_execution_uses_rebuilt_canonical_object_identities(
    frozen_arms: tuple[v8.FrozenArmDefinition, ...],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    canonical = _arm(frozen_arms, "::lane_specific_partial_fifo")
    supplied = replace(
        canonical,
        network=replace(canonical.network),
        initial_densities={
            key: np.array(value, dtype=np.float64, copy=True)
            for key, value in canonical.initial_densities.items()
        },
    )
    assert supplied is not canonical
    assert supplied.network is not canonical.network
    assert supplied.initial_densities is not canonical.initial_densities
    assert v8._json_sha256(v8._arm_payload(supplied)) == (
        canonical.definition_sha256
    )

    witness = object()

    def canonical_run(
        network: object,
        initial_densities: object,
        plans: object,
    ) -> object:
        assert network is canonical.network
        assert initial_densities is canonical.initial_densities
        assert plans is canonical.plans
        return witness

    def canonical_report(
        arm: v8.FrozenArmDefinition,
        integrated: object,
    ) -> dict[str, bool]:
        assert arm is canonical
        assert integrated is witness
        return {"canonical_identity_used": True}

    monkeypatch.setattr(v8, "run_integrated_signal_network", canonical_run)
    monkeypatch.setattr(v8, "_arm_report", canonical_report)
    assert v8._execute_with_canonical(
        supplied,
        {canonical.arm_id: canonical},
    ) == {"canonical_identity_used": True}

def test_horizon_union_cycle_does_not_imply_a_per_step_cycle() -> None:
    links = (
        SimpleNamespace(link_id="left"),
        SimpleNamespace(link_id="right"),
    )
    junctions = (
        SimpleNamespace(
            node_id="forward",
            node_type="mutual_restriction_partial_fifo",
            incoming_links=("left",),
            outgoing_links=("right",),
            turning_ratios=((1.0,),),
        ),
        SimpleNamespace(
            node_id="reverse",
            node_type="mutual_restriction_partial_fifo",
            incoming_links=("right",),
            outgoing_links=("left",),
            turning_ratios=((1.0,),),
        ),
    )
    arm = SimpleNamespace(
        network=SimpleNamespace(links=links, junctions=junctions),
        plans=(
            SimpleNamespace(node_id="forward"),
            SimpleNamespace(node_id="reverse"),
        ),
    )
    result = SimpleNamespace(
        network_result=SimpleNamespace(times=np.asarray([0.0, 0.1, 0.2])),
        effective_factor_by_step={
            "forward": np.asarray([[1.0], [0.0]]),
            "reverse": np.asarray([[0.0], [1.0]]),
        },
    )
    audit = v8._positive_capacity_cycle_audit(arm, result)
    assert audit == {
        "definition": (
            "horizon_union_of_positive_beta_movements_with_effective_factor_"
            "positive_in_at_least_one_step"
        ),
        "horizon_union_has_cycle": True,
        "positive_capacity_cycle_event_steps": [],
    }

def test_report_content_seal_and_independent_replay_reject_finite_mutation(
    report: dict[str, object],
) -> None:
    original_sha = report["report_content_sha256"]
    tampered = copy.deepcopy(report)
    target = next(
        arm
        for arm in tampered["arms"]  # type: ignore[index]
        if arm["arm_id"].endswith("::lane_specific_partial_fifo")
    )
    target["endpoint"]["value_model_mass_units"] += 1.0

    with pytest.raises(v8.FrozenDefinitionMismatch, match="content SHA-256"):
        v8.validate_t1_integrated_v8_report(tampered)  # type: ignore[arg-type]

    tampered["report_content_sha256"] = v8._report_content_sha256(tampered)
    with pytest.raises(v8.FrozenDefinitionMismatch, match="expected content"):
        v8.validate_t1_integrated_v8_report(
            tampered,  # type: ignore[arg-type]
            expected_content_sha256=original_sha,  # type: ignore[arg-type]
        )
    with pytest.raises(v8.FrozenDefinitionMismatch, match="endpoint"):
        v8.validate_t1_integrated_v8_report(tampered)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "mutation",
    [
        "mass_final",
        "mass_top_cumulative",
        "mass_top_residual",
        "mass_relative",
        "mass_maximum",
        "mass_tolerance",
        "mass_flag",
        "mass_status",
        "mass_step_residual",
        "mass_before_recurrence",
        "mass_step_cumulative",
        "mass_step_time",
        "mass_step_bool_index",
        "mass_steps_tuple",
        "boundary_mass",
        "boundary_cumulative",
        "boundary_time",
        "boundary_rate",
        "boundary_bool_index",
        "density_shape",
        "density_value",
        "density_row_tuple",
        "flux_shape",
        "flux_value",
        "node_matrix_shape",
        "node_flow_vector",
        "node_raw_fd",
        "node_effective",
        "signal_factor_shape",
        "signal_step_bool",
        "hard_recount",
        "conflict_count",
        "conflict_event",
        "cycle_union",
        "cycle_events",
    ],
)
def test_resealed_nested_report_mutations_fail_semantic_replay(
    report: dict[str, object],
    mutation: str,
) -> None:
    tampered: Any = copy.deepcopy(report)
    arms = tampered["arms"]
    target = next(
        arm
        for arm in arms
        if arm["arm_id"].endswith("::lane_specific_partial_fifo")
    )
    closure = target["mass_closure"]
    first_step = closure["steps"][0]
    second_step = closure["steps"][1]
    source = next(
        record
        for record in target["full_boundary_records"]
        if record["boundary_kind"] == "external_source"
    )
    node = target["node_movement_flow_history"][0]
    signal = target["signal_transition_and_factor_history"]["junction"]

    if mutation == "mass_final":
        closure["final_mass"] = 999.0
    elif mutation == "mass_top_cumulative":
        closure["cumulative_external_inflow_mass"] += 1.0
    elif mutation == "mass_top_residual":
        closure["cumulative_balance_residual"] += 1.0
    elif mutation == "mass_relative":
        closure["relative_balance_error"] = 1.0
    elif mutation == "mass_maximum":
        closure["maximum_absolute_step_residual"] = 1.0
    elif mutation == "mass_tolerance":
        closure["configured_absolute_relative_tolerance"] = 2.0e-12
    elif mutation == "mass_flag":
        closure["stepwise_pass"] = 1
    elif mutation == "mass_status":
        closure["status"] = "FAIL"
    elif mutation == "mass_step_residual":
        first_step["step_balance_residual"] = 1.0
    elif mutation == "mass_before_recurrence":
        second_step["mass_before"] += 1.0
    elif mutation == "mass_step_cumulative":
        second_step["cumulative_external_outflow_mass"] += 1.0
    elif mutation == "mass_step_time":
        first_step["time_end_model_time_units"] += 0.01
    elif mutation == "mass_step_bool_index":
        first_step["step_index"] = False
    elif mutation == "mass_steps_tuple":
        closure["steps"] = tuple(closure["steps"])
    elif mutation == "boundary_mass":
        source["realized_admitted_mass"] += 1.0
    elif mutation == "boundary_cumulative":
        source["cumulative_admitted_mass"] += 1.0
    elif mutation == "boundary_time":
        source["time_end_model_time_units"] += 0.01
    elif mutation == "boundary_rate":
        source["configured_source_demand_rate"] += 1.0
    elif mutation == "boundary_bool_index":
        source["step_index"] = False
    elif mutation == "density_shape":
        target["link_density_history"]["incoming"][0].pop()
    elif mutation == "density_value":
        target["link_density_history"]["incoming"][1][0] += 1.0
    elif mutation == "density_row_tuple":
        density = target["link_density_history"]["incoming"]
        density[0] = tuple(density[0])
    elif mutation == "flux_shape":
        target["link_interface_flow_history"]["incoming"][0].pop()
    elif mutation == "flux_value":
        target["link_interface_flow_history"]["incoming"][0][1] += 1.0
    elif mutation == "node_matrix_shape":
        node["movement_flow_rate_matrix"][0].append(0.0)
    elif mutation == "node_flow_vector":
        node["incoming_flow_rates"][0] += 1.0
    elif mutation == "node_raw_fd":
        node["raw_incoming_demand_rates"][0] += 1.0
    elif mutation == "node_effective":
        node["effective_outgoing_supply_rates"][0] += 1.0
    elif mutation == "signal_factor_shape":
        signal["effective_factor_by_step"][0].pop()
    elif mutation == "signal_step_bool":
        signal["steps"][0]["next_step_index"] = True
    elif mutation == "hard_recount":
        target["hard_constraint_counts"]["negative_flow_count"] = 1
    elif mutation in {"conflict_count", "conflict_event"}:
        target = next(
            arm
            for arm in arms
            if arm["arm_id"].endswith(
                "::exact_edge_omission_joint_phase_negative_control"
            )
        )
        audit = target["canonical_conflict_audit"]
        if mutation == "conflict_count":
            audit["conflicting_positive_capacity_event_count"] += 1
        else:
            audit["events"][0]["left_effective_factor"] = 0.5
    elif mutation in {"cycle_union", "cycle_events"}:
        target = next(
            arm for arm in arms if arm["arm_id"].endswith("::CYCLE_candidate")
        )
        if mutation == "cycle_union":
            target["horizon_union_positive_movement_graph_has_cycle"] = False
        else:
            target["positive_capacity_cycle_event_steps"].pop()
    else:
        raise AssertionError(f"unhandled nested mutation {mutation}")

    tampered["report_content_sha256"] = v8._report_content_sha256(tampered)
    with pytest.raises(v8.FrozenDefinitionMismatch):
        v8.validate_t1_integrated_v8_report(tampered)


def test_public_validator_rejects_nonfinite_history_before_resealing(
    report: dict[str, object],
) -> None:
    tampered: Any = copy.deepcopy(report)
    target = next(
        arm
        for arm in tampered["arms"]
        if arm["arm_id"].endswith("::lane_specific_partial_fifo")
    )
    target["link_density_history"]["incoming"][0][0] = float("nan")

    with pytest.raises(ValueError):
        v8._report_content_sha256(tampered)
    with pytest.raises(v8.FrozenDefinitionMismatch, match="finite JSON"):
        v8.validate_t1_integrated_v8_report(tampered)


@pytest.mark.parametrize(
    "mutation",
    [
        "candidate_coordinate",
        "primary_coordinate",
        "start_time",
        "error_count",
        "failed_count",
        "assessment_numeric",
    ],
)
def test_resealed_boolean_numeric_aliases_are_rejected(
    report: dict[str, object],
    mutation: str,
) -> None:
    tampered: Any = copy.deepcopy(report)
    arms = tampered["arms"]
    if mutation == "candidate_coordinate":
        arm = next(
            item
            for item in arms
            if item["coordinates"].get("candidate_controller_eligible") is True
        )
        arm["coordinates"]["candidate_controller_eligible"] = 1
    elif mutation == "primary_coordinate":
        arm = next(
            item for item in arms if item["coordinates"].get("is_primary") is True
        )
        arm["coordinates"]["is_primary"] = 1
    elif mutation == "start_time":
        arms[0]["start_time_model_time_units"] = False
    elif mutation == "error_count":
        tampered["error_arm_count"] = False
    elif mutation == "failed_count":
        tampered["failed_arm_count"] = False
    elif mutation == "assessment_numeric":
        assessment = next(
            item
            for item in tampered["case_assessments"]
            if item["case_id"] == v8.CF1_ID
        )
        assessment["endpoint_values_model_mass_units"]["full_cross_fifo"] = False
    else:
        raise AssertionError(f"unhandled boolean alias mutation {mutation}")

    tampered["report_content_sha256"] = v8._report_content_sha256(tampered)
    with pytest.raises(v8.FrozenDefinitionMismatch):
        v8.validate_t1_integrated_v8_report(tampered)


def test_nth_arm_exception_is_retained_and_all_other_arms_continue(
    report: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    normal_by_id = {
        arm["arm_id"]: arm
        for arm in report["arms"]  # type: ignore[index]
    }
    call_count = 0
    error_ordinal = 9

    def fail_nth_arm(
        arm: v8.FrozenArmDefinition,
        canonical_by_id: Mapping[str, v8.FrozenArmDefinition],
    ) -> dict[str, Any]:
        nonlocal call_count
        call_count += 1
        assert arm is canonical_by_id[arm.arm_id]
        if call_count == error_ordinal:
            raise RuntimeError("synthetic nth-arm execution error")
        return copy.deepcopy(normal_by_id[arm.arm_id])

    monkeypatch.setattr(v8, "_execute_with_canonical", fail_nth_arm)
    errored = v8.run_t1_integrated_v8_falsification()

    assert call_count == 28
    assert errored["scheduled_arm_count"] == 28
    assert errored["retained_arm_count"] == 28
    assert errored["error_arm_count"] == 1
    assert errored["failed_arm_count"] == 0
    assert errored["status"] == "ERROR"
    assert errored["execution_integrity_status"] == "ERROR"
    assert errored["scientific_falsification_status"] == "NOT_ASSESSED"
    retained = errored["arms"]
    assert len(retained) == 28
    errors = [arm for arm in retained if arm["execution_status"] == "ERROR"]
    assert len(errors) == 1
    assert sum(arm["execution_status"] == "PASS" for arm in retained) == 27
    error = errors[0]
    assert error["error"] == {
        "stage": "numerical_execution_or_arm_reporting",
        "exception_type": "RuntimeError",
        "message": "synthetic nth-arm execution error",
    }
    assert error["endpoint"]["value_model_mass_units"] is None
    assert error["mass_closure"]["status"] == "NOT_ASSESSED"
    assert error["canonical_conflict_audit"]["status"] == "NOT_ASSESSED"
    assert all(value is None for value in error["hard_constraint_counts"].values())
    assert all(
        value == expected
        for value, expected in (
            (error["full_boundary_records"], []),
            (error["link_density_history"], {}),
            (error["link_interface_flow_history"], {}),
            (error["node_movement_flow_history"], []),
            (error["signal_transition_and_factor_history"], {}),
        )
    )
    errored_case = _case(errored, v8.CF3_ID)
    assert errored_case["status"] == "ERROR"
    assert errored_case["scientific_outcome"]["status"] == "NOT_ASSESSED"
    assert _case(errored, v8.CF1_ID)["status"] == "PASS"
    assert _case(errored, v8.CF2_ID)["status"] == "PASS"
    json.dumps(errored, sort_keys=True, ensure_ascii=False, allow_nan=False)
    v8.validate_t1_integrated_v8_report(errored)
