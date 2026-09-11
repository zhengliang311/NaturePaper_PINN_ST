from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pytest

from cascade_pinn.mechanisms import m_core_v02_bound_execution as bound_execution
from cascade_pinn.mechanisms import m_core_v02_execution_attempt as execution_attempt
from cascade_pinn.mechanisms import m_core_v02_pre_event_queue_software_fixture as subject
from cascade_pinn.mechanisms import m_core_v02_raw_response_pairing as raw_pairing
from cascade_pinn.physics import queued_network
from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.network import SynchronousNetworkCTM


@pytest.fixture(scope="module")
def spec() -> subject.MCoreV02PreEventQueueFixtureSpec:
    return subject.construct_m_core_v02_pre_event_queue_fixture()


@pytest.fixture(scope="module")
def evidence(
    spec: subject.MCoreV02PreEventQueueFixtureSpec,
) -> subject.MCoreV02PreEventQueueFixtureEvidence:
    return subject.run_m_core_v02_pre_event_queue_fixture(spec)


def test_configuration_is_canonical_byte_bound_and_deeply_frozen(tmp_path) -> None:
    raw = subject.M_CORE_V02_PRE_EVENT_QUEUE_SOFTWARE_FIXTURE_CONFIG_PATH.read_bytes()
    assert raw.endswith(b"\n") and raw.count(b"\n") == 1 and b"\r" not in raw
    assert raw == subject._canonical_bytes(json.loads(raw))
    assert hashlib.sha256(raw).hexdigest() == (
        subject.M_CORE_V02_PRE_EVENT_QUEUE_SOFTWARE_FIXTURE_CONFIG_SHA256
    )
    contract = subject.load_m_core_v02_pre_event_queue_fixture_contract()
    subject.validate_m_core_v02_pre_event_queue_fixture_contract(contract)
    assert contract.document["dependency_closure_sha256"] == (subject._dependency_closure_sha256())
    dependency_binding = contract.document["dependency_binding"]
    assert dependency_binding["bound_execution_config_sha256"] == (
        bound_execution.M_CORE_V02_BOUND_EXECUTION_CONFIG_SHA256
    )
    assert (
        dependency_binding["bound_execution_source_sha256"]
        == hashlib.sha256(Path(bound_execution.__file__).read_bytes()).hexdigest()
    )
    declared_paths = {
        relative_path
        for _path_key, relative_path, _digest_key, _digest in subject._DIRECT_DEPENDENCIES
    }
    assert {
        "src/cascade_pinn/__init__.py",
        "src/cascade_pinn/mechanisms/__init__.py",
        "src/cascade_pinn/mechanisms/m_core_v02_bound_execution.py",
        "src/cascade_pinn/physics/__init__.py",
        "src/cascade_pinn/physics/ctm.py",
        "src/cascade_pinn/physics/external_queue.py",
        "src/cascade_pinn/physics/fundamental_diagram.py",
        "src/cascade_pinn/physics/general_junction.py",
        "src/cascade_pinn/physics/integrated_signal_network.py",
        "src/cascade_pinn/physics/junctions.py",
        "src/cascade_pinn/physics/matched_signal_projection.py",
        "src/cascade_pinn/physics/network.py",
        "src/cascade_pinn/physics/partial_fifo.py",
        "src/cascade_pinn/physics/queued_network.py",
        "src/cascade_pinn/physics/scenarios.py",
        "src/cascade_pinn/physics/signals.py",
    } <= declared_paths
    assert isinstance(contract.document, MappingProxyType)
    assert isinstance(contract.document["fixture"], MappingProxyType)
    with pytest.raises(TypeError):
        contract.document["status"] = "CHANGED"  # type: ignore[index]

    copied = tmp_path / "m_core_v02_pre_event_queue_software_fixture.json"
    copied.write_bytes(raw)
    with pytest.raises(subject.MCoreV02PreEventQueueFixtureConfigurationError, match="canonical"):
        subject.load_m_core_v02_pre_event_queue_fixture_contract(copied)


@pytest.mark.parametrize(
    "relative_path",
    ["src/cascade_pinn/__init__.py", "src/cascade_pinn/mechanisms/__init__.py"],
)
def test_initializer_byte_drift_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
    relative_path: str,
) -> None:
    contract = subject.load_m_core_v02_pre_event_queue_fixture_contract()
    target = (subject.PROJECT_ROOT / relative_path).resolve()
    original_read_bytes = Path.read_bytes

    def drifted_read_bytes(path: Path) -> bytes:
        payload = original_read_bytes(path)
        return (
            payload + b"\n# simulated initializer drift\n" if path.resolve() == target else payload
        )

    monkeypatch.setattr(Path, "read_bytes", drifted_read_bytes)
    with pytest.raises(
        subject.MCoreV02PreEventQueueFixtureConfigurationError,
        match="bound dependency bytes drifted",
    ):
        subject._validate_direct_dependencies(subject._thaw(contract.document))


def test_initializer_dependency_declaration_memory_tamper_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tampered = tuple(
        (
            path_key,
            relative_path,
            digest_key,
            "0" * 64 if relative_path == "src/cascade_pinn/mechanisms/__init__.py" else digest,
        )
        for path_key, relative_path, digest_key, digest in subject._DIRECT_DEPENDENCIES
    )
    monkeypatch.setattr(subject, "_DIRECT_DEPENDENCIES", tampered)
    with pytest.raises(
        subject.MCoreV02PreEventQueueFixtureConfigurationError,
        match="semantics drifted",
    ):
        subject.load_m_core_v02_pre_event_queue_fixture_contract()


def test_duplicate_and_semantically_changed_configuration_fail_closed() -> None:
    raw = subject.M_CORE_V02_PRE_EVENT_QUEUE_SOFTWARE_FIXTURE_CONFIG_PATH.read_bytes()
    duplicate = raw.replace(b"{", b'{"status":"DUPLICATE",', 1)
    with pytest.raises(subject.MCoreV02PreEventQueueFixtureConfigurationError, match="duplicate"):
        subject._decode_canonical_json(duplicate)

    document = json.loads(raw)
    document["fixture"]["pre_event_arrival_rate"] = 0.74
    with pytest.raises(
        subject.MCoreV02PreEventQueueFixtureConfigurationError,
        match="semantics",
    ):
        subject._validate_document(document)


def test_fixture_parameters_are_predeclared_and_analytically_over_capacity(
    spec: subject.MCoreV02PreEventQueueFixtureSpec,
) -> None:
    subject.validate_m_core_v02_pre_event_queue_fixture(spec)
    assert spec.topology_id == "MATCHED_RETURN_OFF"
    assert spec.solver_grid_id == "G0"
    assert spec.partial_fifo_restriction_id == "PF0_CROSS_FIFO_NONE"
    assert spec.base_state_id == "FREE"
    assert spec.signal_plan_id == "ALL_MOVEMENTS_PASS_THROUGH"
    assert spec.event_id == "NO_EVENT"
    assert spec.dt == 0.1
    assert spec.initial_external_queue.hex() == (0.0).hex()
    assert spec.source_free_flow_speed.hex() == (1.0).hex()
    assert spec.source_congestion_wave_speed.hex() == (1.0).hex()
    assert spec.source_jam_density.hex() == (1.0).hex()
    assert spec.source_capacity.hex() == (0.5).hex()
    assert (
        spec.pre_event_arrival_rate.hex()
        == (subject.PRE_EVENT_ARRIVAL_MULTIPLIER * spec.source_capacity).hex()
    )
    assert spec.pre_event_arrival_rate > spec.source_capacity
    assert spec.analysis_arrival_rate == 0.2


def test_fixture_types_cannot_enter_formal_attempt_or_raw_pairing(
    spec: subject.MCoreV02PreEventQueueFixtureSpec,
    evidence: subject.MCoreV02PreEventQueueFixtureEvidence,
) -> None:
    assert spec.fixture_scope == subject.SOFTWARE_VERIFICATION_ONLY
    assert evidence.fixture_scope == subject.SOFTWARE_VERIFICATION_ONLY
    assert evidence.dependency_closure_sha256 == spec.dependency_closure_sha256
    assert evidence.status == subject.FIXTURE_STATUS
    assert evidence.execution_authorized is False
    assert evidence.formal_research_eligible is False
    assert evidence.attempt_eligible is False
    assert evidence.raw_pair_eligible is False
    assert evidence.scientific_sample is False
    assert not isinstance(evidence, bound_execution.SoftwareVerificationExecutionOutcome)
    assert not isinstance(evidence, execution_attempt.BoundExecutionAttemptRecord)
    assert not isinstance(evidence, raw_pairing.BoundRawResponsePair)
    assert not hasattr(spec, "semantic_identity")
    assert not hasattr(spec, "attempt_identity")
    assert not hasattr(spec, "raw_pair_member_role")
    with pytest.raises(TypeError, match="BoundQueuedMatchedExecution"):
        bound_execution.validate_m_core_v02_bound_execution(spec)
    with pytest.raises(TypeError, match="BoundQueuedMatchedExecution"):
        execution_attempt.run_m_core_v02_execution_attempt(spec)  # type: ignore[arg-type]


def test_pre_event_has_twenty_intervals_twenty_one_boundaries_and_nonzero_queue(
    evidence: subject.MCoreV02PreEventQueueFixtureEvidence,
) -> None:
    pre = evidence.pre_event_result
    assert pre.arrival_rates.shape == (20, 1, 1)
    assert pre.admitted_rates.shape == (20, 1, 1)
    assert pre.queues.shape == (21, 1, 1)
    assert pre.times.shape == (21,)
    assert pre.times[0].hex() == (0.0).hex()
    assert pre.times[-1].hex() == (2.0).hex()
    assert pre.queues[0, 0, 0].hex() == (0.0).hex()
    assert pre.queues[1, 0, 0] >= subject.PRE_EVENT_FIRST_QUEUE_LOWER_BOUND
    assert pre.queues[-1, 0, 0] >= subject.PRE_EVENT_TERMINAL_QUEUE_LOWER_BOUND
    assert pre.queues[1, 0, 0] == 0.025
    assert pre.queues[-1, 0, 0] == 0.5


@pytest.mark.parametrize("segment_name", ["pre_event_result", "analysis_result"])
def test_available_admitted_and_queue_recurrence_are_step_coupled(
    evidence: subject.MCoreV02PreEventQueueFixtureEvidence,
    segment_name: str,
) -> None:
    result = getattr(evidence, segment_name)
    available = result.queues[:-1] / subject.DT + result.arrival_rates
    assert np.array_equal(result.step_start_available_rates, available)
    assert np.all(result.admitted_rates >= 0.0)
    assert np.all(result.admitted_rates <= result.step_start_available_rates)
    assert np.all(result.admitted_rates <= subject.SOURCE_CAPACITY)
    canonical_next = subject.DT * (result.step_start_available_rates - result.admitted_rates)
    assert np.array_equal(result.queues[1:], canonical_next)
    direct_next = result.queues[:-1] + subject.DT * (result.arrival_rates - result.admitted_rates)
    assert np.array_equal(
        result.external_queues.queue_recurrence_roundoff,
        result.queues[1:] - direct_next,
    )


def test_pre_event_to_analysis_handoff_is_exact_and_queue_is_not_reset(
    evidence: subject.MCoreV02PreEventQueueFixtureEvidence,
) -> None:
    pre = evidence.pre_event_result
    analysis = evidence.analysis_result
    assert analysis.times.shape == (81,)
    assert analysis.arrival_rates.shape == (80, 1, 1)
    assert analysis.times[0].hex() == (2.0).hex()
    assert analysis.times[-1].hex() == (10.0).hex()
    assert analysis.queues[0, 0, 0].hex() == pre.queues[-1, 0, 0].hex()
    assert analysis.queues[0, 0, 0] >= 0.5
    for link_id in subject.LINK_ORDER:
        assert subject._array_sha256(analysis.link_densities[link_id][0]) == (
            subject._array_sha256(pre.link_densities[link_id][-1])
        )


def test_self_consistent_source_capacity_point_four_replay_is_rejected(
    evidence: subject.MCoreV02PreEventQueueFixtureEvidence,
) -> None:
    components = subject._build_fixture_components()
    changed_source = replace(
        components.network.links[0],
        fd=TriangularFundamentalDiagram(
            free_flow_speed=1.0,
            congestion_wave_speed=1.0,
            jam_density=0.8,
        ),
    )
    changed_network = SynchronousNetworkCTM(
        links=(changed_source, *components.network.links[1:]),
        junctions=components.network.junctions,
        dt=components.network.dt,
        source_demands=components.network.source_demands,
        sink_supplies=components.network.sink_supplies,
        mass_balance_tolerance=components.network.mass_balance_tolerance,
        require_acyclic=components.network.require_acyclic,
    )
    assert changed_source.fd.capacity.hex() == (0.4).hex()
    pre = bound_execution.run_m_core_v02_queued_segment_software_adapter(
        canonical_network=changed_network,
        initial_densities=components.initial_densities,
        lane_counts=components.lane_counts,
        initial_external_queue=subject.INITIAL_EXTERNAL_QUEUE,
        arrival_rates=np.full((20, 1, 1), 0.75, dtype=np.float64),
        start_time=0.0,
        segment_id="HOSTILE_PRE_EVENT",
    )
    analysis_densities, analysis_queue = (
        bound_execution.extract_m_core_v02_queued_segment_terminal_state(pre)
    )
    analysis = bound_execution.run_m_core_v02_queued_segment_software_adapter(
        canonical_network=changed_network,
        initial_densities=analysis_densities,
        lane_counts=components.lane_counts,
        initial_external_queue=analysis_queue,
        arrival_rates=np.full((80, 1, 1), 0.2, dtype=np.float64),
        start_time=2.0,
        segment_id="HOSTILE_ANALYSIS",
    )
    assert bound_execution._network_replay_spec_sha256(
        pre.network_result.network_spec
    ) == bound_execution._network_replay_spec_sha256(analysis.network_result.network_spec)
    with pytest.raises(
        bound_execution.MCoreV02BoundExecutionValidationError,
        match="replay-spec",
    ):
        replace(evidence, pre_event_result=pre, analysis_result=analysis)


def test_analysis_cumulative_coordinates_reset_to_positive_zero_and_use_n_intervals(
    evidence: subject.MCoreV02PreEventQueueFixtureEvidence,
) -> None:
    admitted = evidence.analysis_cumulative_admitted
    discharged = evidence.analysis_cumulative_discharged
    assert admitted.shape == (81,)
    assert discharged.shape == (81, 2)
    assert admitted[0].hex() == (0.0).hex()
    assert all(value.hex() == (0.0).hex() for value in discharged[0])
    expected_admitted = bound_execution.accumulate_m_core_v02_interval_rates_fsum(
        np.ascontiguousarray(
            evidence.analysis_result.admitted_rates[:, 0, :],
            dtype=np.float64,
        ),
        dt=subject.DT,
    )
    expected_discharged = bound_execution.accumulate_m_core_v02_interval_rates_fsum(
        np.ascontiguousarray(
            evidence.analysis_result.sink_discharge_rates[:, :, 0],
            dtype=np.float64,
        ),
        dt=subject.DT,
    )
    assert admitted.tobytes() == expected_admitted[:, 0].tobytes()
    assert discharged.tobytes() == expected_discharged.tobytes()
    assert evidence.analysis_result.queues[0, 0, 0] > 0.0


@pytest.mark.parametrize("segment_name", ["pre_event_result", "analysis_result"])
def test_augmented_network_queue_mass_ledger_is_conservative(
    evidence: subject.MCoreV02PreEventQueueFixtureEvidence,
    segment_name: str,
) -> None:
    result = getattr(evidence, segment_name)
    ledger = result.augmented_mass_ledger
    for index, residual in enumerate(ledger.step_residuals):
        scale = max(
            1.0,
            abs(float(ledger.augmented_mass[index])),
            abs(float(ledger.augmented_mass[index + 1])),
        )
        assert abs(float(residual)) <= result.mass_balance_tolerance * scale
    assert np.max(np.abs(result.solver_independent_mass_difference)) <= (
        result.mass_balance_tolerance * max(1.0, float(np.max(result.reconstructed_network_mass)))
    )


def test_all_pass_signal_and_no_event_are_retained_on_every_interval(
    evidence: subject.MCoreV02PreEventQueueFixtureEvidence,
) -> None:
    expected_a = np.asarray((1.0, 1.0), dtype=np.float64)
    expected_b = np.asarray((0.0, 1.0, 1.0), dtype=np.float64)
    for result in (evidence.pre_event_result, evidence.analysis_result):
        assert all(
            np.array_equal(item["A"].movement_capacity_factors, expected_a)
            and np.array_equal(item["B"].movement_capacity_factors, expected_b)
            for item in result.network_result.node_flow_history
        )


def test_negative_zero_dormant_factor_is_rejected_bitwise(
    evidence: subject.MCoreV02PreEventQueueFixtureEvidence,
) -> None:
    result = evidence.pre_event_result
    history = list(result.network_result.node_flow_history)
    first = dict(history[0])
    dormant_negative_zero = np.asarray((-0.0, 1.0, 1.0), dtype=np.float64)
    first["B"] = replace(
        first["B"],
        movement_capacity_factors=dormant_negative_zero,
    )
    history[0] = MappingProxyType(first)
    changed_network_result = replace(
        result.network_result,
        node_flow_history=tuple(history),
    )
    changed_binding = queued_network._result_binding(
        source_link_ids=result.source_link_ids,
        sink_link_ids=result.sink_link_ids,
        class_ids=result.class_ids,
        link_ids=result.link_ids,
        lane_counts=result.lane_counts,
        mass_balance_tolerance=result.mass_balance_tolerance,
        require_acyclic=result.require_acyclic,
        network_result=changed_network_result,
        external_queues=result.external_queues,
        augmented_mass_ledger=result.augmented_mass_ledger,
        reconstructed_network_mass=result.reconstructed_network_mass,
        solver_independent_mass_difference=result.solver_independent_mass_difference,
    )
    changed_result = replace(
        result,
        network_result=changed_network_result,
        ordered_identity_binding_sha256=changed_binding,
    )
    with pytest.raises(
        subject.MCoreV02PreEventQueueFixtureValidationError,
        match="movement factors",
    ):
        replace(evidence, pre_event_result=changed_result)


def test_terminal_n_plus_one_validation_calls_compute_flows_but_never_step(
    monkeypatch: pytest.MonkeyPatch,
    evidence: subject.MCoreV02PreEventQueueFixtureEvidence,
) -> None:
    def forbidden_step(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("terminal dry run called step")

    monkeypatch.setattr(SynchronousNetworkCTM, "step", forbidden_step)
    subject.validate_m_core_v02_pre_event_queue_fixture_evidence(evidence)
    assert evidence.terminal_boundary_index == 80
    assert evidence.terminal_model_time == 10.0
    assert evidence.density_state_advanced is False
    assert evidence.external_queue_advanced is False
    assert evidence.cumulative_ledgers_advanced is False
    assert evidence.terminal_flux_integrated is False


def test_queue_handoff_reset_counterexample_is_rejected(
    evidence: subject.MCoreV02PreEventQueueFixtureEvidence,
) -> None:
    components = subject._build_fixture_components()
    reset_analysis = queued_network.run_queued_synchronous_network(
        components.network,
        evidence.pre_event_result.network_result.final_density,
        source_link_ids=subject.SOURCE_ORDER,
        sink_link_ids=subject.SINK_ORDER,
        class_ids=subject.VEHICLE_CLASS_ORDER,
        lane_counts=components.lane_counts,
        initial_queues=np.zeros((1, 1), dtype=np.float64),
        arrival_rates=np.full((80, 1, 1), subject.ANALYSIS_ARRIVAL_RATE, dtype=np.float64),
        start_time=2.0,
    )
    with pytest.raises(
        subject.MCoreV02PreEventQueueFixtureValidationError,
        match="queue handoff",
    ):
        replace(evidence, analysis_result=reset_analysis)


def test_hostile_types_mutable_cumulatives_and_status_changes_fail_closed(
    spec: subject.MCoreV02PreEventQueueFixtureSpec,
    evidence: subject.MCoreV02PreEventQueueFixtureEvidence,
) -> None:
    with pytest.raises(TypeError, match="exact finite float"):
        replace(spec, pre_event_arrival_rate=np.float64(0.75))
    with pytest.raises(TypeError, match="immutable"):
        replace(
            evidence,
            analysis_cumulative_admitted=np.array(
                evidence.analysis_cumulative_admitted,
                copy=True,
            ),
        )
    changed_origin = np.array(evidence.analysis_cumulative_admitted, copy=True)
    changed_origin[0] = -0.0
    frozen_changed_origin = subject._immutable_array(
        changed_origin,
        name="changed_origin",
        ndim=1,
    )
    with pytest.raises(
        subject.MCoreV02PreEventQueueFixtureValidationError,
        match="positive zero",
    ):
        replace(evidence, analysis_cumulative_admitted=frozen_changed_origin)
    with pytest.raises(
        subject.MCoreV02PreEventQueueFixtureValidationError,
        match="fixture-only boundary",
    ):
        replace(evidence, execution_authorized=True)
    with pytest.raises(
        subject.MCoreV02PreEventQueueFixtureValidationError,
        match="dependency closure",
    ):
        replace(evidence, dependency_closure_sha256="0" * 64)

    class TextAlias(str):
        pass

    with pytest.raises(
        subject.MCoreV02PreEventQueueFixtureValidationError,
        match="scope or status",
    ):
        replace(evidence, fixture_scope=TextAlias(subject.SOFTWARE_VERIFICATION_ONLY))
    with pytest.raises(
        subject.MCoreV02PreEventQueueFixtureValidationError,
        match="scope or status",
    ):
        replace(evidence, status=TextAlias(subject.FIXTURE_STATUS))
    with pytest.raises(
        subject.MCoreV02PreEventQueueFixtureValidationError,
        match="terminal or fixture-only boundary",
    ):
        replace(evidence, terminal_flux_integrated=True)
    with pytest.raises(
        subject.MCoreV02PreEventQueueFixtureValidationError,
        match="terminal dry-run flow",
    ):
        replace(evidence, terminal_flow_sha256="0" * 64)


def test_evidence_content_digest_is_reconstructed(
    evidence: subject.MCoreV02PreEventQueueFixtureEvidence,
) -> None:
    subject.validate_m_core_v02_pre_event_queue_fixture_evidence(evidence)
    with pytest.raises(
        subject.MCoreV02PreEventQueueFixtureValidationError,
        match="evidence digest",
    ):
        replace(evidence, content_sha256="0" * 64)
