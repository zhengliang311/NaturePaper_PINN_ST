from __future__ import annotations

import ast
import hashlib
import inspect
import json
import math
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

import pytest

from cascade_pinn.mechanisms import m_core_v02_base_states as base_states
from cascade_pinn.mechanisms import m_core_v02_finite_amplitude_input_norms as subject
from cascade_pinn.mechanisms import m_core_v02_raw_response_pairing as raw_pairing


@pytest.fixture(scope="module")
def catalog() -> raw_pairing.MCoreV02RawResponsePairingCatalog:
    return raw_pairing.construct_m_core_v02_raw_response_pairing_catalog()


@pytest.fixture(scope="module")
def session(
    catalog: raw_pairing.MCoreV02RawResponsePairingCatalog,
) -> raw_pairing.ValidatedMCoreV02RawResponsePairingSession:
    return raw_pairing.open_m_core_v02_raw_response_pairing_session(catalog)


def _plan(
    catalog: raw_pairing.MCoreV02RawResponsePairingCatalog,
    **criteria: object,
) -> raw_pairing.RawResponsePairPlan:
    return next(
        item
        for item in catalog.raw_pair_plans
        if all(getattr(item, name) == value for name, value in criteria.items())
    )


def _capacity_plan(
    catalog: raw_pairing.MCoreV02RawResponsePairingCatalog,
    *,
    event_location_id: str = "UPSTREAM",
    recovery_id: str = "ABRUPT",
    epsilon_milli: int = 500,
    topology_id: str | None = None,
    solver_grid_id: str = "G0",
) -> raw_pairing.RawResponsePairPlan:
    if topology_id is None:
        topology_id = (
            "MATCHED_RETURN_ON" if event_location_id == "FEEDBACK_RETURN" else "MATCHED_RETURN_OFF"
        )
    return _plan(
        catalog,
        perturbation_family="MOVEMENT_CAPACITY_LOSS",
        topology_id=topology_id,
        base_state_id="FREE",
        logical_event_location_id=event_location_id,
        logical_recovery_id=recovery_id,
        epsilon_milli=epsilon_milli,
        solver_grid_id=solver_grid_id,
        restriction_structure_id="PF0_CROSS_FIFO_NONE",
        operating_point_id="U_ON_0_800_DEMAND",
    )


def _initial_plan(
    catalog: raw_pairing.MCoreV02RawResponsePairingCatalog,
    *,
    direction_id: str = "UPSTREAM_BUMP",
    epsilon_milli: int = 40,
    event_context_id: str = "NO_EVENT",
    solver_grid_id: str = "G0",
    topology_id: str = "MATCHED_RETURN_OFF",
    base_state_id: str = "FREE",
    restriction_structure_id: str = "PF0_CROSS_FIFO_NONE",
    operating_point_id: str = "U_ON_0_800_DEMAND",
) -> raw_pairing.RawResponsePairPlan:
    return _plan(
        catalog,
        perturbation_family="INITIAL_STATE_PERTURBATION",
        topology_id=topology_id,
        base_state_id=base_state_id,
        logical_direction_id=direction_id,
        event_context_id=event_context_id,
        epsilon_milli=epsilon_milli,
        solver_grid_id=solver_grid_id,
        restriction_structure_id=restriction_structure_id,
        operating_point_id=operating_point_id,
    )


def test_contract_is_canonical_byte_bound_deeply_frozen_and_formally_held(
    tmp_path: Path,
) -> None:
    contract = subject.load_m_core_v02_finite_amplitude_input_norm_contract()
    assert contract.path == subject.M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_PATH
    assert contract.sha256 == hashlib.sha256(contract.path.read_bytes()).hexdigest()
    assert isinstance(contract.document, MappingProxyType)
    assert contract.document["execution_authorized"] is False
    assert contract.document["claim_boundary"]["output_response_accepted"] is False
    assert contract.document["claim_boundary"]["formal_research_execution_allowed"] is False
    assert contract.document["scientific_scope"]["network_meaning"] == (
        "road_transportation_network_only"
    )
    assert tuple(contract.document["disposition_order"]) == (
        subject.APPLICABLE,
        subject.DEGENERATE,
        subject.STRUCTURAL_NOT_APPLICABLE,
        subject.HELD,
    )
    capacity = contract.document["family_contracts"][subject.MOVEMENT_CAPACITY_AMPLITUDE]
    assert capacity["norm_definition"] == {
        "L1": "mean_over_h4_of_absolute_fractional_nominal_capacity_loss",
        "L2": "root_mean_square_over_h4_of_fractional_nominal_capacity_loss",
        "LINFINITY": ("essential_supremum_over_h4_of_absolute_fractional_nominal_capacity_loss"),
    }
    initial = contract.document["family_contracts"][subject.INITIAL_STATE_PERTURBATION]
    assert initial["state_difference_authority"] == (
        "ACTUAL_BINARY64_PERTURBED_MINUS_BASE_STATE_DELIVERED_TO_TRAFFIC_SOLVER"
    )
    with pytest.raises(TypeError):
        contract.document["status"] = "FORGED"  # type: ignore[index]

    copied = tmp_path / contract.path.name
    copied.write_bytes(contract.path.read_bytes())
    with pytest.raises(
        subject.MCoreV02FiniteAmplitudeInputNormConfigurationError,
        match="canonical exact path",
    ):
        subject.load_m_core_v02_finite_amplitude_input_norm_contract(copied)


def test_runtime_and_upstream_digest_drift_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        subject,
        "M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_SHA256",
        "0" * 64,
    )
    with pytest.raises(
        subject.MCoreV02FiniteAmplitudeInputNormConfigurationError,
        match="runtime digest identity",
    ):
        subject.load_m_core_v02_finite_amplitude_input_norm_contract()

    monkeypatch.undo()
    monkeypatch.setattr(raw_pairing, "M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256", "0" * 64)
    with pytest.raises(
        subject.MCoreV02FiniteAmplitudeInputNormConfigurationError,
        match="upstream module constant drifted",
    ):
        subject.load_m_core_v02_finite_amplitude_input_norm_contract()


def test_duplicate_and_semantically_resigned_configuration_fail_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    duplicate = tmp_path / "duplicate.json"
    duplicate.write_bytes(b'{"schema_version":"0.2.0","schema_version":"0.2.0"}\n')
    duplicate_sha = hashlib.sha256(duplicate.read_bytes()).hexdigest()
    monkeypatch.setattr(
        subject,
        "M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_PATH",
        duplicate.resolve(),
    )
    monkeypatch.setattr(subject, "_CONFIG_SHA_LITERAL", duplicate_sha)
    monkeypatch.setattr(
        subject,
        "M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_SHA256",
        duplicate_sha,
    )
    with pytest.raises(
        subject.MCoreV02FiniteAmplitudeInputNormConfigurationError,
        match="duplicate",
    ):
        subject.load_m_core_v02_finite_amplitude_input_norm_contract(duplicate)

    monkeypatch.undo()
    document = json.loads(subject.M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_PATH.read_text())
    capacity = document["family_contracts"][subject.MOVEMENT_CAPACITY_AMPLITUDE]
    reference_capacity = capacity["event_location_reference_capacity"]
    capacity["event_location_reference_capacity"] = dict(
        reversed(tuple(reference_capacity.items()))
    )
    subject._validate_document(document)
    reordered = tmp_path / "reordered.json"
    reordered.write_text(
        json.dumps(
            document,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=False,
        )
        + "\n",
        encoding="utf-8",
        newline="",
    )
    reordered_sha = hashlib.sha256(reordered.read_bytes()).hexdigest()
    monkeypatch.setattr(
        subject,
        "M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_PATH",
        reordered.resolve(),
    )
    monkeypatch.setattr(subject, "_CONFIG_SHA_LITERAL", reordered_sha)
    monkeypatch.setattr(
        subject,
        "M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_SHA256",
        reordered_sha,
    )
    with pytest.raises(
        subject.MCoreV02FiniteAmplitudeInputNormConfigurationError,
        match="canonical JSON",
    ):
        subject.load_m_core_v02_finite_amplitude_input_norm_contract(reordered)

    monkeypatch.undo()
    document = json.loads(subject.M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_PATH.read_text())
    document["grid_and_activity_rules"][
        "input_norm_scales_and_weights_may_not_be_selected_from_results"
    ] = False
    mutated = tmp_path / "mutated.json"
    mutated.write_text(
        json.dumps(
            document, allow_nan=False, ensure_ascii=False, separators=(",", ":"), sort_keys=True
        )
        + "\n",
        encoding="utf-8",
        newline="",
    )
    mutated_sha = hashlib.sha256(mutated.read_bytes()).hexdigest()
    monkeypatch.setattr(
        subject,
        "M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_PATH",
        mutated.resolve(),
    )
    monkeypatch.setattr(subject, "_CONFIG_SHA_LITERAL", mutated_sha)
    monkeypatch.setattr(
        subject,
        "M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_SHA256",
        mutated_sha,
    )
    with pytest.raises(
        subject.MCoreV02FiniteAmplitudeInputNormConfigurationError,
        match="grid or active-set rule drifted",
    ):
        subject.load_m_core_v02_finite_amplitude_input_norm_contract(mutated)


@pytest.mark.parametrize(
    ("event_location_id", "reference_capacity"),
    [
        ("UPSTREAM", 0.5),
        ("FEEDBACK_RETURN", 0.25),
        ("MATCHED_BYPASS", 0.25),
        ("PRIMARY_EXIT", 0.25),
    ],
)
@pytest.mark.parametrize(
    ("recovery_id", "factors"),
    [
        ("ABRUPT", {"L1": 0.5, "L2": math.sqrt(1.0 / 2.0), "LINFINITY": 1.0}),
        ("SHORT_LINEAR", {"L1": 0.625, "L2": math.sqrt(7.0 / 12.0), "LINFINITY": 1.0}),
        ("LONG_LINEAR", {"L1": 0.875, "L2": math.sqrt(19.0 / 24.0), "LINFINITY": 1.0}),
    ],
)
def test_capacity_h4_analytic_norms_have_separate_physical_and_scaled_views(
    catalog: raw_pairing.MCoreV02RawResponsePairingCatalog,
    session: raw_pairing.ValidatedMCoreV02RawResponsePairingSession,
    event_location_id: str,
    reference_capacity: float,
    recovery_id: str,
    factors: dict[str, float],
) -> None:
    plan = _capacity_plan(
        catalog,
        event_location_id=event_location_id,
        recovery_id=recovery_id,
    )
    for norm_id, factor in factors.items():
        physical = subject.construct_m_core_v02_capacity_physical_input_norm(session, plan, norm_id)
        scaled = subject.construct_m_core_v02_capacity_scaled_input_norm(session, plan, norm_id)
        assert physical.value == pytest.approx(reference_capacity * 0.5 * factor, abs=1e-15)
        assert scaled.value == pytest.approx(0.5 * factor, abs=1e-15)
        assert physical.disposition == scaled.disposition == subject.APPLICABLE
        assert physical.view_id != scaled.view_id
        assert physical.unit_id != scaled.unit_id
        assert physical.contrast_id != scaled.contrast_id
        assert physical.content_sha256 != scaled.content_sha256
        subject.validate_m_core_v02_capacity_physical_input_norm(
            session, plan, physical, expected_norm_id=norm_id
        )
        subject.validate_m_core_v02_capacity_scaled_input_norm(
            session, plan, scaled, expected_norm_id=norm_id
        )


def test_capacity_zero_alias_and_structural_na_are_distinct_nonapplicable_cases(
    catalog: raw_pairing.MCoreV02RawResponsePairingCatalog,
    session: raw_pairing.ValidatedMCoreV02RawResponsePairingSession,
) -> None:
    zero = _capacity_plan(catalog, epsilon_milli=0)
    zero_record = subject.construct_m_core_v02_capacity_physical_input_norm(session, zero, "L1")
    assert zero_record.disposition == subject.DEGENERATE
    assert zero_record.reason_id == "EXACT_ZERO_LOGICAL_ALIAS"
    assert zero_record.value is not None and zero_record.value.hex() == (0.0).hex()

    structural = catalog.structural_not_applicable_contexts[0]
    physical = subject.construct_m_core_v02_capacity_physical_input_norm(session, structural, "L1")
    scaled = subject.construct_m_core_v02_capacity_scaled_input_norm(session, structural, "L1")
    assert physical.disposition == scaled.disposition == subject.STRUCTURAL_NOT_APPLICABLE
    assert physical.value is scaled.value is None
    assert structural.epsilon_milli > 0

    with pytest.raises((TypeError, subject.MCoreV02FiniteAmplitudeInputNormValidationError)):
        replace(zero_record, value=-0.0)
    with pytest.raises(subject.MCoreV02FiniteAmplitudeInputNormValidationError):
        replace(physical, value=0.0)


def test_capacity_public_validator_rejects_resigned_value_context_and_slot_substitution(
    catalog: raw_pairing.MCoreV02RawResponsePairingCatalog,
    session: raw_pairing.ValidatedMCoreV02RawResponsePairingSession,
) -> None:
    plan = _capacity_plan(catalog, recovery_id="LONG_LINEAR")
    physical_l1 = subject.construct_m_core_v02_capacity_physical_input_norm(session, plan, "L1")
    physical_l2 = subject.construct_m_core_v02_capacity_physical_input_norm(session, plan, "L2")
    resigned_value = replace(physical_l1, value=physical_l1.value * 0.5)  # type: ignore[operator]
    with pytest.raises(
        subject.MCoreV02FiniteAmplitudeInputNormValidationError,
        match="mechanical reconstruction",
    ):
        subject.validate_m_core_v02_capacity_physical_input_norm(
            session, plan, resigned_value, expected_norm_id="L1"
        )
    forged_source_id = "RAW_PAIR::FORGED_BUT_SELF_SIGNED"
    resigned_source = replace(
        physical_l1,
        source_context_id=forged_source_id,
        source_semantic_sha256="0" * 64,
        contrast_id=(
            f"INPUT_CONTRAST::{forged_source_id}::VIEW::{physical_l1.view_id}::"
            f"UNIT::{physical_l1.unit_id}::NORM::{physical_l1.norm_id}"
        ),
    )
    with pytest.raises(subject.MCoreV02FiniteAmplitudeInputNormValidationError):
        subject.validate_m_core_v02_capacity_physical_input_norm(
            session, plan, resigned_source, expected_norm_id="L1"
        )
    with pytest.raises(
        subject.MCoreV02FiniteAmplitudeInputNormValidationError,
        match="wrong frozen norm slot",
    ):
        subject.validate_m_core_v02_capacity_physical_input_norm(
            session, plan, physical_l2, expected_norm_id="L1"
        )
    other = _capacity_plan(catalog, recovery_id="SHORT_LINEAR")
    with pytest.raises(subject.MCoreV02FiniteAmplitudeInputNormValidationError):
        subject.validate_m_core_v02_capacity_physical_input_norm(
            session, other, physical_l1, expected_norm_id="L1"
        )
    with pytest.raises(TypeError, match="exact CapacityScaledInputNorm"):
        subject.validate_m_core_v02_capacity_scaled_input_norm(
            session,
            plan,
            physical_l1,
            expected_norm_id="L1",  # type: ignore[arg-type]
        )


def test_capacity_norm_is_grid_restriction_and_operating_point_invariant(
    catalog: raw_pairing.MCoreV02RawResponsePairingCatalog,
    session: raw_pairing.ValidatedMCoreV02RawResponsePairingSession,
) -> None:
    g3 = next(
        item
        for item in catalog.raw_pair_plans
        if item.perturbation_family == "MOVEMENT_CAPACITY_LOSS"
        and item.solver_grid_id == "G3"
        and not item.zero_alias
    )
    observed: list[float] = []
    for grid_id in raw_pairing.GRID_ORDER:
        for restriction_id in raw_pairing.RESTRICTION_STRUCTURE_ORDER:
            for operating_id in raw_pairing.OPERATING_POINT_ORDER:
                plan = _plan(
                    catalog,
                    logical_scenario_id=g3.logical_scenario_id,
                    solver_grid_id=grid_id,
                    restriction_structure_id=restriction_id,
                    operating_point_id=operating_id,
                )
                record = subject.construct_m_core_v02_capacity_scaled_input_norm(
                    session, plan, "L2"
                )
                assert record.value is not None
                observed.append(record.value)
    assert len({value.hex() for value in observed}) == 1


def test_positive_floored_semantics_do_not_override_canonical_reconstruction(
    catalog: raw_pairing.MCoreV02RawResponsePairingCatalog,
    session: raw_pairing.ValidatedMCoreV02RawResponsePairingSession,
) -> None:
    plan = _capacity_plan(catalog)
    record = subject.construct_m_core_v02_capacity_scaled_input_norm(session, plan, "L1")
    self_consistent_but_noncanonical = replace(
        record,
        disposition=subject.DEGENERATE,
        value=subject.CAPACITY_SCALED_FLOOR / 2.0,
        reason_id="POSITIVE_MECHANICAL_NORM_AT_OR_BELOW_VIEW_FLOOR",
    )
    assert self_consistent_but_noncanonical.content_sha256 != record.content_sha256
    with pytest.raises(subject.MCoreV02FiniteAmplitudeInputNormValidationError):
        subject.validate_m_core_v02_capacity_scaled_input_norm(
            session,
            plan,
            self_consistent_but_noncanonical,
            expected_norm_id="L1",
        )
    with pytest.raises(TypeError):
        subject.construct_m_core_v02_capacity_scaled_input_norm(
            session,
            None,  # type: ignore[arg-type]
            "L1",
        )


@pytest.mark.parametrize(
    ("direction_id", "expected_factors", "support_factor"),
    [
        ("UPSTREAM_BUMP", {"L1": 0.1, "L2": 1.0 / math.sqrt(10.0), "LINFINITY": 1.0}, 1.0),
        (
            "DOWNSTREAM_BUMP",
            {"L1": 0.1, "L2": 1.0 / math.sqrt(10.0), "LINFINITY": 1.0},
            1.0,
        ),
        (
            "MASS_PRESERVING_UPSTREAM_SHIFT",
            {"L1": 0.2, "L2": 1.0 / math.sqrt(5.0), "LINFINITY": 1.0},
            1.0,
        ),
        (
            "NEAR_SPILLBACK_WAVE_PACKET",
            {"L1": 0.1, "L2": math.sqrt(3.0 / 40.0), "LINFINITY": 1.0},
            1.0 / math.sqrt(2.0),
        ),
    ],
)
def test_initial_fixed_domain_norms_and_support_rms_diagnostic_are_distinct(
    catalog: raw_pairing.MCoreV02RawResponsePairingCatalog,
    session: raw_pairing.ValidatedMCoreV02RawResponsePairingSession,
    direction_id: str,
    expected_factors: dict[str, float],
    support_factor: float,
) -> None:
    plan = _initial_plan(catalog, direction_id=direction_id)
    epsilon = plan.epsilon
    records = {
        norm_id: subject.construct_m_core_v02_initial_fixed_domain_input_norm(
            session, plan, norm_id
        )
        for norm_id in subject.NORM_ORDER
    }
    for norm_id, record in records.items():
        assert record.value == pytest.approx(epsilon * expected_factors[norm_id], abs=2e-16)
        assert record.support_rms_l2_diagnostic == pytest.approx(
            epsilon * support_factor, abs=2e-16
        )
        assert record.diagnostic_role_id == ("DIAGNOSTIC_ONLY_NOT_THE_FIXED_DOMAIN_INPUT_NORM")
        assert record.scientific_sample is False
        assert record.execution_authorized is False
        subject.validate_m_core_v02_initial_fixed_domain_input_norm(
            session, plan, record, expected_norm_id=norm_id
        )
    assert records["L2"].value != records["L2"].support_rms_l2_diagnostic


def test_initial_fixed_domain_norm_is_grid_invariant_through_g3(
    catalog: raw_pairing.MCoreV02RawResponsePairingCatalog,
    session: raw_pairing.ValidatedMCoreV02RawResponsePairingSession,
) -> None:
    g3 = next(
        item
        for item in catalog.raw_pair_plans
        if item.perturbation_family == "INITIAL_STATE_PERTURBATION"
        and item.solver_grid_id == "G3"
        and not item.zero_alias
    )
    values: dict[str, tuple[float, float, float]] = {}
    for grid_id in raw_pairing.GRID_ORDER:
        plan = _plan(
            catalog,
            logical_scenario_id=g3.logical_scenario_id,
            solver_grid_id=grid_id,
            restriction_structure_id=g3.restriction_structure_id,
            operating_point_id=g3.operating_point_id,
        )
        values[grid_id] = tuple(
            subject.construct_m_core_v02_initial_fixed_domain_input_norm(
                session, plan, norm_id
            ).value
            for norm_id in subject.NORM_ORDER
        )
    assert values["G0"] == values["G1"] == values["G2"] == values["G3"]


@pytest.mark.parametrize(
    "base_state_id",
    ["FREE", "NEAR_CRITICAL", "QUEUED_BUT_FEASIBLE"],
)
@pytest.mark.parametrize(
    "direction_id",
    [
        "UPSTREAM_BUMP",
        "DOWNSTREAM_BUMP",
        "MASS_PRESERVING_UPSTREAM_SHIFT",
        "NEAR_SPILLBACK_WAVE_PACKET",
    ],
)
@pytest.mark.parametrize(
    "event_context_id",
    ["NO_EVENT", "FIXED_CAPACITY_EVENT_EPSILON_0_500"],
)
@pytest.mark.parametrize("epsilon_milli", [10, 200])
def test_initial_fixed_domain_norm_is_grid_invariant_across_extreme_contexts(
    catalog: raw_pairing.MCoreV02RawResponsePairingCatalog,
    session: raw_pairing.ValidatedMCoreV02RawResponsePairingSession,
    base_state_id: str,
    direction_id: str,
    event_context_id: str,
    epsilon_milli: int,
) -> None:
    values: dict[str, tuple[str, str, str]] = {}
    for grid_id in ("G0", "G1", "G2"):
        plan = _initial_plan(
            catalog,
            base_state_id=base_state_id,
            direction_id=direction_id,
            event_context_id=event_context_id,
            epsilon_milli=epsilon_milli,
            solver_grid_id=grid_id,
        )
        values[grid_id] = tuple(
            subject.construct_m_core_v02_initial_fixed_domain_input_norm(
                session, plan, norm_id
            ).value.hex()
            for norm_id in subject.NORM_ORDER
        )
    assert values["G0"] == values["G1"] == values["G2"]


def test_initial_event_context_is_identity_only_and_never_changes_norm_value(
    catalog: raw_pairing.MCoreV02RawResponsePairingCatalog,
    session: raw_pairing.ValidatedMCoreV02RawResponsePairingSession,
) -> None:
    no_event = _initial_plan(catalog)
    fixed_event = _initial_plan(
        catalog,
        event_context_id="FIXED_CAPACITY_EVENT_EPSILON_0_500",
    )
    no_event_record = subject.construct_m_core_v02_initial_fixed_domain_input_norm(
        session, no_event, "L2"
    )
    fixed_event_record = subject.construct_m_core_v02_initial_fixed_domain_input_norm(
        session, fixed_event, "L2"
    )
    assert no_event_record.value.hex() == fixed_event_record.value.hex()
    assert no_event_record.event_context_id != fixed_event_record.event_context_id
    assert no_event_record.content_sha256 != fixed_event_record.content_sha256
    assert fixed_event_record.context_capacity_epsilon_milli == 500


def test_initial_zero_alias_skips_positive_perturbation_constructor(
    catalog: raw_pairing.MCoreV02RawResponsePairingCatalog,
    session: raw_pairing.ValidatedMCoreV02RawResponsePairingSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    zero = next(
        item
        for item in catalog.raw_pair_plans
        if item.perturbation_family == "INITIAL_STATE_PERTURBATION"
        and item.zero_alias
        and item.solver_grid_id == "G0"
    )

    def forbidden_positive_constructor(*args: object, **kwargs: object) -> object:
        raise AssertionError("zero alias entered the positive perturbation constructor")

    monkeypatch.setattr(
        base_states,
        "construct_m_core_v02_initial_state_perturbation",
        forbidden_positive_constructor,
    )
    record = subject.construct_m_core_v02_initial_fixed_domain_input_norm(
        session, zero, "LINFINITY"
    )
    assert record.disposition == subject.DEGENERATE
    assert record.reason_id == "EXACT_ZERO_LOGICAL_ALIAS"
    assert record.value.hex() == (0.0).hex()
    assert record.support_rms_l2_diagnostic.hex() == (0.0).hex()


def test_initial_public_validator_rejects_resigned_value_and_slot_substitution(
    catalog: raw_pairing.MCoreV02RawResponsePairingCatalog,
    session: raw_pairing.ValidatedMCoreV02RawResponsePairingSession,
) -> None:
    plan = _initial_plan(catalog)
    l1 = subject.construct_m_core_v02_initial_fixed_domain_input_norm(session, plan, "L1")
    l2 = subject.construct_m_core_v02_initial_fixed_domain_input_norm(session, plan, "L2")
    forged = replace(l1, value=l1.value * 2.0)
    with pytest.raises(subject.MCoreV02FiniteAmplitudeInputNormValidationError):
        subject.validate_m_core_v02_initial_fixed_domain_input_norm(
            session, plan, forged, expected_norm_id="L1"
        )
    with pytest.raises(
        subject.MCoreV02FiniteAmplitudeInputNormValidationError,
        match="wrong frozen norm slot",
    ):
        subject.validate_m_core_v02_initial_fixed_domain_input_norm(
            session, plan, l2, expected_norm_id="L1"
        )
    with pytest.raises((TypeError, subject.MCoreV02FiniteAmplitudeInputNormValidationError)):
        replace(l1, value=-0.0)


@pytest.mark.parametrize(
    "changed_context",
    [
        {"direction_id": "DOWNSTREAM_BUMP"},
        {"base_state_id": "NEAR_CRITICAL"},
        {"event_context_id": "FIXED_CAPACITY_EVENT_EPSILON_0_500"},
        {"topology_id": "MATCHED_RETURN_ON"},
        {"solver_grid_id": "G1"},
        {"restriction_structure_id": "PF1_NESTED_TWO_STRIP"},
        {"operating_point_id": "U_ON_0_900_DEMAND"},
    ],
)
def test_initial_public_validator_rejects_every_context_axis_substitution(
    catalog: raw_pairing.MCoreV02RawResponsePairingCatalog,
    session: raw_pairing.ValidatedMCoreV02RawResponsePairingSession,
    changed_context: dict[str, str],
) -> None:
    canonical = _initial_plan(catalog)
    evidence = subject.construct_m_core_v02_initial_fixed_domain_input_norm(
        session, canonical, "L2"
    )
    substituted = _initial_plan(catalog, **changed_context)
    with pytest.raises(subject.MCoreV02FiniteAmplitudeInputNormValidationError):
        subject.validate_m_core_v02_initial_fixed_domain_input_norm(
            session,
            substituted,
            evidence,
            expected_norm_id="L2",
        )


@pytest.mark.parametrize(
    "family_id",
    [
        subject.EVENT_LOCATION_RELOCATION,
        subject.EVENT_RECOVERY_PROFILE,
        subject.BEHAVIOUR_PARAMETER_PERTURBATION,
    ],
)
def test_unfrozen_families_are_nonnumeric_held_records(family_id: str) -> None:
    for norm_id in subject.NORM_ORDER:
        record = subject.construct_m_core_v02_held_input_norm(family_id, norm_id)
        assert record.disposition == subject.HELD
        assert record.value is None
        assert record.categorical_id_numeric_encoding_allowed is False
        assert record.scientific_sample is False
        assert record.execution_authorized is False
        subject.validate_m_core_v02_held_input_norm(
            record,
            expected_family_id=family_id,
            expected_norm_id=norm_id,
        )


def test_held_validator_rejects_family_and_norm_slot_substitution() -> None:
    record = subject.construct_m_core_v02_held_input_norm(
        subject.EVENT_RECOVERY_PROFILE,
        "L2",
    )
    with pytest.raises(
        subject.MCoreV02FiniteAmplitudeInputNormValidationError,
        match="wrong frozen family or norm slot",
    ):
        subject.validate_m_core_v02_held_input_norm(
            record,
            expected_family_id=subject.EVENT_LOCATION_RELOCATION,
            expected_norm_id="L2",
        )
    with pytest.raises(
        subject.MCoreV02FiniteAmplitudeInputNormValidationError,
        match="wrong frozen family or norm slot",
    ):
        subject.validate_m_core_v02_held_input_norm(
            record,
            expected_family_id=subject.EVENT_RECOVERY_PROFILE,
            expected_norm_id="L1",
        )
    with pytest.raises((TypeError, subject.MCoreV02FiniteAmplitudeInputNormValidationError)):
        replace(record, value=1.0)
    with pytest.raises(TypeError):
        subject.construct_m_core_v02_held_input_norm(1, "L1")  # type: ignore[arg-type]


def test_public_input_norm_api_cannot_accept_responses_or_emit_gain_ratio_or_supremum() -> None:
    public_names = tuple(subject.__all__)
    for forbidden in ("gain", "ratio", "supremum"):
        assert all(forbidden not in name.lower().split("_") for name in public_names)
    for name in public_names:
        value = getattr(subject, name)
        if callable(value) and name.startswith(("construct_", "validate_")):
            parameter_names = set(inspect.signature(value).parameters)
            assert parameter_names.isdisjoint(
                {"response", "output", "outcome", "numerator", "gain", "ratio", "supremum"}
            )

    tree = ast.parse(Path(subject.__file__).read_text(encoding="utf-8"))
    forbidden_calls = {
        "capacity_input_norm",
        "capacity_raw_integral",
        "paired_coordinate_response_norm",
        "scheduled_capacity_directional_ratio",
    }
    called_names = {
        node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name))
    }
    assert called_names.isdisjoint(forbidden_calls)
