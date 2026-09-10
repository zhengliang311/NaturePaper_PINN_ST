from __future__ import annotations

import json
import math
from collections.abc import Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

import pytest

import cascade_pinn.mechanisms.m_core_v02_operating_point_sensitivity as op


def _raw_document() -> dict[str, object]:
    return json.loads(
        op.M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_PATH.read_text(encoding="utf-8")
    )


def _point(
    operating_point_id: str = op.PRIMARY_OPERATING_POINT_ID,
) -> op.MCoreV02OperatingPointSensitivity:
    return op.construct_m_core_v02_operating_point_sensitivity(operating_point_id)


def test_canonical_contract_loads_with_all_bound_hashes_and_claims_closed() -> None:
    contract = op.load_m_core_v02_operating_point_sensitivity_contract()

    assert contract.sha256 == op.M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_SHA256
    assert contract.sha256 == op._sha256(
        op.M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_PATH.read_bytes()
    )
    assert contract.path == op.M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_PATH
    assert contract.execution_authorized is False
    assert contract.execution_overlay_binding_status == op.EXECUTION_OVERLAY_BINDING_STATUS
    assert contract.research_simulation_executed is False
    assert contract.publication_readiness_claimed is False
    op.validate_m_core_v02_operating_point_sensitivity_contract(contract)

    binding = contract.document["identity_binding"]
    assert binding == {
        "base_state_config_sha256": op.M_CORE_V02_BASE_STATES_CONFIG_SHA256,
        "matched_union_config_sha256": op.M_CORE_MATCHED_UNION_CONFIG_SHA256,
        "output_coordinate_config_sha256": (op.M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256),
        "phase1_roster_config_sha256": op.M_CORE_PHASE1_ROSTER_CONFIG_SHA256,
        "signal_execution_config_sha256": op.M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256,
    }


def test_configuration_is_one_canonical_lf_record_and_deeply_immutable() -> None:
    raw = op.M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_PATH.read_bytes()
    contract = op.load_m_core_v02_operating_point_sensitivity_contract()

    assert raw.count(b"\n") == 1
    assert raw.endswith(b"\n")
    assert b"\r" not in raw
    assert op._canonical_bytes(_raw_document()) == raw
    assert type(contract.document) is type(MappingProxyType({}))
    assert type(contract.document["operating_point_axis"]["levels"]) is tuple
    with pytest.raises(TypeError):
        contract.document["status"] = "FORGED"  # type: ignore[index]
    with pytest.raises(TypeError):
        contract.document["claim_boundary"]["empirical_evidence_claimed"] = True  # type: ignore[index]


@pytest.mark.parametrize(
    ("point_id", "arrival", "utilization", "strict", "boundary", "role"),
    [
        (
            "U_ON_0_600_DEMAND",
            0.15,
            0.6,
            True,
            False,
            "SUPPORTING_LOWER_STRICT_SUBCRITICAL",
        ),
        (
            "U_ON_0_800_DEMAND",
            0.2,
            0.8,
            True,
            False,
            "PRIMARY_STRICT_SUBCRITICAL",
        ),
        (
            "U_ON_0_900_DEMAND",
            0.225,
            0.9,
            True,
            False,
            "SUPPORTING_NEAR_CRITICAL_STRICT_SUBCRITICAL",
        ),
        (
            "U_ON_1_000_BOUNDARY",
            0.25,
            1.0,
            False,
            True,
            "CRITICAL_BOUNDARY_ONLY",
        ),
    ],
)
def test_frozen_level_order_values_roles_and_classification(
    point_id: str,
    arrival: float,
    utilization: float,
    strict: bool,
    boundary: bool,
    role: str,
) -> None:
    level = _point(point_id)

    assert op.OPERATING_POINT_IDS == (
        "U_ON_0_600_DEMAND",
        "U_ON_0_800_DEMAND",
        "U_ON_0_900_DEMAND",
        "U_ON_1_000_BOUNDARY",
    )
    assert level.source_arrival_rate == arrival
    assert level.on_utilization == utilization
    assert level.strict_subcritical is strict
    assert level.boundary_only is boundary
    assert level.role == role
    assert level.execution_authorized is False
    assert level.empirical_evidence_claimed is False
    assert level.causal_effect_claimed is False
    assert level.publication_readiness_claimed is False
    op.validate_m_core_v02_operating_point_sensitivity(level)


@pytest.mark.parametrize("point_id", op.OPERATING_POINT_IDS)
def test_on_and_off_steady_states_are_mechanically_reconstructed(
    point_id: str,
) -> None:
    level = _point(point_id)
    a = level.source_arrival_rate
    beta = op.BRANCH_FEEDBACK_FRACTION

    assert level.on_state.link_flow_in_link_order == (
        a,
        a / (1.0 - beta),
        beta * a / (1.0 - beta),
        0.0,
        a,
    )
    assert level.off_state.link_flow_in_link_order == (
        a,
        a,
        0.0,
        beta * a,
        (1.0 - beta) * a,
    )
    assert level.on_state.free_flow_density_in_link_order == level.on_state.link_flow_in_link_order
    assert (
        level.off_state.free_flow_density_in_link_order == level.off_state.link_flow_in_link_order
    )
    assert math.fsum(level.on_state.sink_discharge_in_sink_order) == a
    assert math.fsum(level.off_state.sink_discharge_in_sink_order) == a
    assert level.on_state.external_queue == level.off_state.external_queue == 0.0
    assert level.on_state.scientific_sample is False
    assert level.off_state.execution_authorized is False


@pytest.mark.parametrize(
    ("point_id", "margins", "threshold", "bracket"),
    [
        (
            "U_ON_0_600_DEMAND",
            (0.2, 0.1, 0.1, 0.35, 0.175, 0.175),
            0.4,
            (0.35, 0.5),
        ),
        (
            "U_ON_0_800_DEMAND",
            (0.1, 0.05, 0.05, 0.3, 0.15, 0.15),
            0.2,
            (0.18, 0.25),
        ),
        (
            "U_ON_0_900_DEMAND",
            (0.05, 0.025, 0.025, 0.275, 0.1375, 0.1375),
            0.1,
            (0.08, 0.125),
        ),
        (
            "U_ON_1_000_BOUNDARY",
            (0.0, 0.0, 0.0, 0.25, 0.125, 0.125),
            0.0,
            None,
        ),
    ],
)
def test_capacity_margins_and_existing_epsilon_brackets_are_frozen(
    point_id: str,
    margins: tuple[float, ...],
    threshold: float,
    bracket: tuple[float, float] | None,
) -> None:
    level = _point(point_id)

    assert level.capacity_margin_order == op.CAPACITY_MARGIN_ORDER
    assert level.capacity_margin_in_declared_order == margins
    assert level.static_capacity_loss_threshold == threshold
    assert level.on_relative_capacity_headroom == threshold
    assert level.epsilon_bracket == bracket
    if bracket is not None:
        assert bracket[0] < threshold < bracket[1]


def test_u80_is_the_only_primary_and_u100_is_boundary_only() -> None:
    levels = tuple(_point(point_id) for point_id in op.OPERATING_POINT_IDS)

    assert op.PRIMARY_OPERATING_POINT_ID == "U_ON_0_800_DEMAND"
    assert [level.operating_point_id for level in levels if level.role.startswith("PRIMARY")] == [
        op.PRIMARY_OPERATING_POINT_ID
    ]
    critical = levels[-1]
    assert critical.strict_subcritical is False
    assert critical.boundary_only is True
    assert critical.execution_overlay_binding_status == op.EXECUTION_OVERLAY_BINDING_STATUS
    assert critical.epsilon_bracket is None
    assert critical.on_state.link_flow_in_link_order[1] == op.TRUNK_CAPACITY
    assert critical.on_utilization == 1.0
    assert critical not in tuple(level for level in levels if level.strict_subcritical)
    analytic = op.load_m_core_v02_operating_point_sensitivity_contract().document[
        "operating_point_axis"
    ]["analytic_model"]
    assert analytic["strict_feasibility_domain"] == "0<a<(1-beta_branch)*C_trunk"
    assert (
        analytic["critical_boundary_fixture_policy"]
        == "U_ON_1_000_BOUNDARY_IS_AN_ANALYTIC_CRITICAL_BOUNDARY_FIXTURE_"
        "NEVER_A_STRICT_SUBCRITICAL_LEVEL"
    )


def test_common_arrival_is_exactly_equal_between_off_and_on_and_read_only() -> None:
    level = _point()
    arrivals = op.common_source_arrival_rate_by_topology(level)

    assert tuple(arrivals) == op.TOPOLOGY_IDS
    assert tuple(arrivals.values()) == (0.2, 0.2)
    assert type(arrivals) is type(MappingProxyType({}))
    with pytest.raises(TypeError):
        arrivals["MATCHED_RETURN_ON"] = 0.25  # type: ignore[index]


def test_contract_explicitly_keeps_non_demand_parameters_fixed() -> None:
    axis = op.load_m_core_v02_operating_point_sensitivity_contract().document[
        "operating_point_axis"
    ]
    invariants = axis["common_parameter_invariants"]

    assert invariants == {
        "base_state_vectors_unchanged": True,
        "capacity_parameters_unchanged": True,
        "fd_parameters_unchanged": True,
        "matched_change_scope": (
            "construction_invariant_only_the_common_external_SOURCE_arrival_rate_"
            "varies_and_is_exactly_equal_between_OFF_and_ON"
        ),
        "runner_arrival_only_whitelist_validated": False,
        "signal_plan_unchanged": True,
        "sink_supply_unchanged": True,
        "source_arrival_equal_between_off_and_on": True,
        "turning_ratios_unchanged": True,
    }
    assert axis["signal_plan_id"] == op.SIGNAL_PLAN_ID
    contract = op.load_m_core_v02_operating_point_sensitivity_contract()
    assert (
        contract.document["execution_overlay_binding_status"]
        == "RUNNER_BINDING_REQUIRED_BEFORE_RESEARCH_EXECUTION"
    )
    assert contract.document["execution_authorized"] is False


def test_static_threshold_and_base_state_claim_boundaries_are_explicit() -> None:
    axis = op.load_m_core_v02_operating_point_sensitivity_contract().document[
        "operating_point_axis"
    ]

    assert (
        axis["threshold_interpretation"]
        == "epsilon_static_star_is_an_analytic_pre_event_movement_service_"
        "threshold_not_a_cascade_threshold_or_phase_transition"
    )
    assert (
        axis["base_state_interpretation"]
        == "FREE_NEAR_CRITICAL_AND_QUEUED_BUT_FEASIBLE_ARE_FIXED_TRANSIENT_"
        "INITIAL_CONDITION_STRATA_NOT_OPERATING_POINT_STEADY_STATES"
    )


def test_external_queue_zero_is_a_mechanical_analytic_fixture_only() -> None:
    level = _point()
    dt = 0.1
    queue = 0.0
    admitted = level.source_arrival_rate
    available = queue / dt + level.source_arrival_rate
    next_queue = queue + dt * (level.source_arrival_rate - admitted)

    assert available == 0.2
    assert next_queue == 0.0
    queue_contract = op.load_m_core_v02_operating_point_sensitivity_contract().document[
        "operating_point_axis"
    ]["external_queue_coupling"]
    assert queue_contract["initial_external_queue"] == 0.0
    assert queue_contract["no_event_analytic_steady_state_queue"] == 0.0


@pytest.mark.parametrize(
    "payload",
    [
        b'{"a":1,"a":1}\n',
        b'{"a":NaN}\n',
        b'{"a":Infinity}\n',
        b'{"a":-Infinity}\n',
        b'{"a":1}\r\n',
        b'\xef\xbb\xbf{"a":1}\n',
        b'{"a":1}',
        b'{\n"a":1\n}\n',
    ],
)
def test_canonical_decoder_rejects_duplicate_nonfinite_and_noncanonical_bytes(
    payload: bytes,
) -> None:
    with pytest.raises(op.MCoreV02OperatingPointConfigurationError):
        op._decode_canonical_json(payload)


def test_document_validator_rejects_derived_string_bool_negative_zero_and_order() -> None:
    class DerivedString(str):
        pass

    derived = _raw_document()
    derived["status"] = DerivedString(derived["status"])
    with pytest.raises(op.MCoreV02OperatingPointConfigurationError):
        op._validate_document(derived)

    bool_as_int = _raw_document()
    bool_as_int["execution_authorized"] = 0
    with pytest.raises(op.MCoreV02OperatingPointConfigurationError):
        op._validate_document(bool_as_int)

    negative_zero = _raw_document()
    negative_zero["operating_point_axis"]["levels"][0][  # type: ignore[index]
        "source_arrival_rate"
    ] = -0.0
    with pytest.raises(
        op.MCoreV02OperatingPointConfigurationError,
        match="negative zero",
    ):
        op._validate_document(negative_zero)

    reversed_levels = _raw_document()
    reversed_levels["operating_point_axis"]["level_order"].reverse()  # type: ignore[index,union-attr]
    with pytest.raises(op.MCoreV02OperatingPointConfigurationError):
        op._validate_document(reversed_levels)


def test_loader_rejects_any_byte_or_semantic_drift(tmp_path: Path) -> None:
    raw = op.M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_PATH.read_bytes()
    drifted = tmp_path / "m_core_v02_operating_point_sensitivity.json"
    drifted.write_bytes(raw.replace(b'"source_arrival_rate":0.2', b'"source_arrival_rate":0.21'))

    with pytest.raises(
        op.MCoreV02OperatingPointConfigurationError,
        match="canonical",
    ):
        op.load_m_core_v02_operating_point_sensitivity_contract(drifted)


def test_same_byte_noncanonical_copy_fails_loader_and_direct_contract(tmp_path: Path) -> None:
    canonical = op.load_m_core_v02_operating_point_sensitivity_contract()
    copied = tmp_path / "same-byte-operating-point.json"
    copied.write_bytes(canonical.path.read_bytes())

    with pytest.raises(op.MCoreV02OperatingPointConfigurationError, match="canonical"):
        op.load_m_core_v02_operating_point_sensitivity_contract(copied)
    with pytest.raises(op.MCoreV02OperatingPointConfigurationError, match="canonical"):
        op.MCoreV02OperatingPointSensitivityContract(
            copied,
            canonical.sha256,
            canonical.document,
        )


def test_public_validator_rechecks_declared_canonical_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    contract = op.load_m_core_v02_operating_point_sensitivity_contract()
    drifted = tmp_path / "canonical-path-drift.json"
    drifted.write_bytes(
        contract.path.read_bytes().replace(
            b'"execution_authorized":false', b'"execution_authorized":true'
        )
    )
    monkeypatch.setattr(op, "M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_PATH", drifted)

    with pytest.raises(op.MCoreV02OperatingPointConfigurationError, match="canonical"):
        op.validate_m_core_v02_operating_point_sensitivity_contract(contract)


@pytest.mark.parametrize(
    "drifted",
    (
        True,
        "0" * 64,
    ),
)
def test_main_runtime_digest_wrong_exact_types_and_values_fail_closed(
    drifted: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(op, "M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_SHA256", drifted)
    with pytest.raises(op.MCoreV02OperatingPointConfigurationError, match="runtime main"):
        op.load_m_core_v02_operating_point_sensitivity_contract()


def test_main_runtime_digest_derived_string_rejected_without_comparison_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class HostileDigest(str):
        comparison_calls = 0

        def __eq__(self, other: object) -> bool:
            type(self).comparison_calls += 1
            raise AssertionError("hostile digest equality escaped")

        def __ne__(self, other: object) -> bool:
            type(self).comparison_calls += 1
            raise AssertionError("hostile digest inequality escaped")

    hostile = HostileDigest(op.M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_SHA256)
    monkeypatch.setattr(op, "M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_SHA256", hostile)
    with pytest.raises(op.MCoreV02OperatingPointConfigurationError, match="runtime main"):
        op.load_m_core_v02_operating_point_sensitivity_contract()
    assert HostileDigest.comparison_calls == 0


def test_contract_rejects_dynamic_mapping_without_invoking_it() -> None:
    class HostileMapping(Mapping[str, object]):
        def __getitem__(self, key: str) -> object:
            raise AssertionError("dynamic mapping was invoked")

        def __iter__(self) -> Iterator[str]:
            raise AssertionError("dynamic mapping was invoked")

        def __len__(self) -> int:
            raise AssertionError("dynamic mapping was invoked")

    with pytest.raises(op.MCoreV02OperatingPointConfigurationError, match="dynamic"):
        op.MCoreV02OperatingPointSensitivityContract(
            op.M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_PATH,
            op.M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_SHA256,
            HostileMapping(),
        )


def test_mappingproxy_hostile_backing_is_normalized_to_contract_error() -> None:
    class HostileBacking(Mapping[str, object]):
        def __getitem__(self, key: str) -> object:
            raise AssertionError("hostile backing getitem escaped")

        def __iter__(self) -> Iterator[str]:
            raise AssertionError("hostile backing iteration escaped")

        def __len__(self) -> int:
            raise AssertionError("hostile backing length escaped")

    canonical = op.load_m_core_v02_operating_point_sensitivity_contract()
    hostile_proxy = MappingProxyType(HostileBacking())
    with pytest.raises(op.MCoreV02OperatingPointConfigurationError, match="observed"):
        op.MCoreV02OperatingPointSensitivityContract(
            canonical.path,
            canonical.sha256,
            hostile_proxy,
        )


def test_mappingproxy_duplicate_key_backing_is_rejected_before_normalization() -> None:
    class DuplicateKeyBacking(Mapping[str, object]):
        def __init__(self, source: Mapping[str, object]) -> None:
            self.source = source
            self.key_sequence = tuple(source) + ("status",)

        def __getitem__(self, key: str) -> object:
            return self.source[key]

        def __iter__(self) -> Iterator[str]:
            return iter(self.key_sequence)

        def __len__(self) -> int:
            return len(self.key_sequence)

    canonical = op.load_m_core_v02_operating_point_sensitivity_contract()
    duplicate_proxy = MappingProxyType(DuplicateKeyBacking(canonical.document))
    with pytest.raises(op.MCoreV02OperatingPointConfigurationError, match="duplicate keys"):
        op.MCoreV02OperatingPointSensitivityContract(
            canonical.path,
            canonical.sha256,
            duplicate_proxy,
        )


def test_direct_contract_rejects_reordered_mappingproxy_keys() -> None:
    canonical = op.load_m_core_v02_operating_point_sensitivity_contract()
    reordered_proxy = MappingProxyType(
        {key: canonical.document[key] for key in reversed(tuple(canonical.document))}
    )

    with pytest.raises(op.MCoreV02OperatingPointConfigurationError, match="exact ordered"):
        op.MCoreV02OperatingPointSensitivityContract(
            canonical.path,
            canonical.sha256,
            reordered_proxy,
        )


def test_document_validator_rejects_hostile_comparator_without_equality_dispatch() -> None:
    class HostileComparator:
        equality_calls = 0

        def __eq__(self, other: object) -> bool:
            type(self).equality_calls += 1
            raise AssertionError("hostile equality escaped")

        def __ne__(self, other: object) -> bool:
            type(self).equality_calls += 1
            raise AssertionError("hostile inequality escaped")

    document = _raw_document()
    document["status"] = HostileComparator()
    with pytest.raises(op.MCoreV02OperatingPointConfigurationError, match="non-JSON"):
        op._validate_document(document)
    assert HostileComparator.equality_calls == 0


def test_contract_detaches_mappingproxy_from_mutable_backing() -> None:
    canonical = op.load_m_core_v02_operating_point_sensitivity_contract()
    mutable_backing = op._snapshot_frozen_json_once(
        canonical.document,
        name="test.document",
    )
    supplied = op._deep_freeze(mutable_backing)
    direct = op.MCoreV02OperatingPointSensitivityContract(
        canonical.path,
        canonical.sha256,
        supplied,
    )
    mutable_backing["status"] = "MUTATED_AFTER_CONSTRUCTION"

    assert direct.document["status"] == op.M_CORE_V02_OPERATING_POINT_SENSITIVITY_STATUS
    op.validate_m_core_v02_operating_point_sensitivity_contract(direct)


def test_contract_direct_forgery_and_wrong_exact_types_fail() -> None:
    canonical = op.load_m_core_v02_operating_point_sensitivity_contract()
    forged = op._snapshot_frozen_json_once(canonical.document, name="test.document")
    forged["execution_authorized"] = True

    with pytest.raises(op.MCoreV02OperatingPointConfigurationError):
        op.MCoreV02OperatingPointSensitivityContract(
            canonical.path,
            canonical.sha256,
            op._deep_freeze(forged),
        )
    with pytest.raises(TypeError):
        op.MCoreV02OperatingPointSensitivityContract(
            str(canonical.path),  # type: ignore[arg-type]
            canonical.sha256,
            canonical.document,
        )
    with pytest.raises(TypeError):
        op.MCoreV02OperatingPointSensitivityContract(
            canonical.path,
            str(canonical.sha256).upper(),
            canonical.document,
        )


def test_identifier_rejects_derived_string_without_equality_dispatch() -> None:
    class HostileString(str):
        def __eq__(self, other: object) -> bool:
            raise AssertionError("derived equality was invoked")

        def __hash__(self) -> int:
            raise AssertionError("derived hash was invoked")

    with pytest.raises(TypeError, match="exact built-in string"):
        op.construct_m_core_v02_operating_point_sensitivity(
            HostileString(op.PRIMARY_OPERATING_POINT_ID)
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("source_arrival_rate", True),
        ("source_arrival_rate", -0.0),
        ("on_utilization", float("nan")),
        ("strict_subcritical", 1),
        ("boundary_only", True),
        ("execution_overlay_binding_status", "RUNNER_BINDING_COMPLETE"),
        ("role", "FORGED_ROLE"),
        ("on_utilization_label", "0.801"),
        ("static_capacity_loss_threshold", 0.21),
        ("epsilon_bracket", (0.19, 0.25)),
        ("capacity_margin_order", tuple(reversed(op.CAPACITY_MARGIN_ORDER))),
    ],
)
def test_direct_level_forgery_wrong_types_and_negative_zero_fail(
    field: str,
    value: object,
) -> None:
    level = _point()
    with pytest.raises((TypeError, op.MCoreV02OperatingPointValidationError)):
        replace(level, **{field: value})


def test_nested_state_cross_pair_and_direct_state_forgery_fail() -> None:
    u80 = _point("U_ON_0_800_DEMAND")
    u90 = _point("U_ON_0_900_DEMAND")

    with pytest.raises(op.MCoreV02OperatingPointValidationError, match="another"):
        replace(u80, on_state=u90.on_state)
    with pytest.raises(op.MCoreV02OperatingPointValidationError, match="flow"):
        replace(
            u80.on_state,
            link_flow_in_link_order=(0.2, 0.39, 0.2, 0.0, 0.2),
        )
    with pytest.raises(op.MCoreV02OperatingPointValidationError, match="positive zero"):
        replace(
            u80.off_state,
            sink_discharge_in_sink_order=(-0.0, 0.1),
        )
    with pytest.raises(TypeError):
        replace(
            u80.on_state,
            link_order=list(op.LINK_ORDER),  # type: ignore[arg-type]
        )


def test_post_construction_object_forgery_is_detected_by_public_validator() -> None:
    level = _point()
    object.__setattr__(level, "source_arrival_rate", 0.21)

    with pytest.raises(op.MCoreV02OperatingPointValidationError):
        op.validate_m_core_v02_operating_point_sensitivity(level)


def test_content_digests_bind_every_nested_analytical_object() -> None:
    level = _point()

    assert len(level.content_digest) == 64
    assert len(level.off_state.content_digest) == 64
    assert len(level.on_state.content_digest) == 64
    forged_state = _point().on_state
    object.__setattr__(forged_state, "total_network_mass", 1.01)
    with pytest.raises(op.MCoreV02OperatingPointValidationError):
        op.validate_analytic_operating_point_steady_state(forged_state)


def test_float_subclasses_are_not_coerced_in_direct_dataclasses() -> None:
    class DerivedFloat(float):
        pass

    level = _point()
    with pytest.raises(TypeError, match="exact built-in float"):
        replace(level, source_arrival_rate=DerivedFloat(0.2))


def test_unknown_ids_and_wrong_level_sequence_are_fail_closed() -> None:
    with pytest.raises(op.MCoreV02OperatingPointValidationError, match="unknown"):
        op.construct_m_core_v02_operating_point_sensitivity("UNKNOWN")

    document = _raw_document()
    levels = document["operating_point_axis"]["levels"]  # type: ignore[index]
    levels[0], levels[1] = levels[1], levels[0]  # type: ignore[index]
    with pytest.raises(op.MCoreV02OperatingPointConfigurationError):
        op._validate_document(document)


def test_bound_files_match_the_explicit_external_contract_digests() -> None:
    bindings = (
        (op.M_CORE_MATCHED_UNION_CONFIG_PATH, op.M_CORE_MATCHED_UNION_CONFIG_SHA256),
        (op.M_CORE_PHASE1_ROSTER_CONFIG_PATH, op.M_CORE_PHASE1_ROSTER_CONFIG_SHA256),
        (op.M_CORE_V02_BASE_STATES_CONFIG_PATH, op.M_CORE_V02_BASE_STATES_CONFIG_SHA256),
        (
            op.M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH,
            op.M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256,
        ),
        (
            op.M_CORE_V02_SIGNAL_EXECUTION_CONFIG_PATH,
            op.M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256,
        ),
    )

    for path, expected in bindings:
        assert op._sha256(path.read_bytes()) == expected
    op._validate_bound_configuration_files()


@pytest.mark.parametrize(
    ("path_global", "canonical_path"),
    (
        ("M_CORE_MATCHED_UNION_CONFIG_PATH", op.M_CORE_MATCHED_UNION_CONFIG_PATH),
        ("M_CORE_PHASE1_ROSTER_CONFIG_PATH", op.M_CORE_PHASE1_ROSTER_CONFIG_PATH),
        ("M_CORE_V02_BASE_STATES_CONFIG_PATH", op.M_CORE_V02_BASE_STATES_CONFIG_PATH),
        (
            "M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH",
            op.M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH,
        ),
        ("M_CORE_V02_SIGNAL_EXECUTION_CONFIG_PATH", op.M_CORE_V02_SIGNAL_EXECUTION_CONFIG_PATH),
    ),
)
def test_same_byte_upstream_path_splices_fail_closed(
    path_global: str,
    canonical_path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    copied = tmp_path / f"{path_global}.json"
    copied.write_bytes(canonical_path.read_bytes())
    monkeypatch.setattr(op, path_global, copied)

    with pytest.raises(op.MCoreV02OperatingPointConfigurationError, match="exact canonical"):
        op._validate_bound_configuration_files()


def test_bound_typed_semantics_cover_capacity_epsilon_base_and_signal() -> None:
    matched = json.loads(op.M_CORE_MATCHED_UNION_CONFIG_PATH.read_text(encoding="utf-8"))
    roster = json.loads(op.M_CORE_PHASE1_ROSTER_CONFIG_PATH.read_text(encoding="utf-8"))
    base = json.loads(op.M_CORE_V02_BASE_STATES_CONFIG_PATH.read_text(encoding="utf-8"))
    output = json.loads(op.M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH.read_text(encoding="utf-8"))
    signal = json.loads(op.M_CORE_V02_SIGNAL_EXECUTION_CONFIG_PATH.read_text(encoding="utf-8"))

    assert matched["road_network_identity"]["fundamental_diagram"]["derived_capacity"] == 0.5
    assert matched["matched_parameterization"]["beta_branch"] == 0.5
    assert matched["matched_parameterization"]["branch_nominal_capacity_C"] == 0.25
    epsilons = roster["capacity_event_matrix"]["epsilon_values"]
    assert tuple(epsilons[4:10]) == (
        "0.080",
        "0.125",
        "0.180",
        "0.250",
        "0.350",
        "0.500",
    )
    assert base["scientific_scope"]["purpose"].startswith("result_neutral_base_state")
    assert output["capacity_input"]["event_location_reference_capacity"] == {
        "FEEDBACK_RETURN": 0.25,
        "MATCHED_BYPASS": 0.25,
        "PRIMARY_EXIT": 0.25,
        "UPSTREAM": 0.5,
    }
    assert output["coordinates"]["MOVEMENT_DEMAND_CAPACITY_FLOW"]["block_order"] == [
        "DEMAND",
        "EXOGENOUS_EFFECTIVE_MOVEMENT_CAPACITY",
        "REALIZED_FLOW",
    ]
    assert output["coordinates"]["MOVEMENT_DEMAND_CAPACITY_FLOW"][
        "exogenous_effective_movement_capacity_definition"
    ] == (
        "K_equals_nominal_movement_capacity_times_signal_factor_times_event_factor_"
        "and_excludes_demand_and_endogenous_receiving_supply"
    )
    assert signal["signal_identity"]["executable_phase_order"] == [op.SIGNAL_PLAN_ID]
    assert signal["signal_execution"]["pass_through_union_grant"] == [1.0, 1.0, 1.0]
    assert signal["signal_execution"]["grant_total_variation"] == 0.0
