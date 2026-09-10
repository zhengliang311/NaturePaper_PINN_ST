from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator, Mapping
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pytest

import cascade_pinn.mechanisms.m_core_v02_partial_fifo_sensitivity as sensitivity
from cascade_pinn.physics.general_junction import general_full_fifo_junction
from cascade_pinn.physics.partial_fifo import mutual_restriction_partial_fifo_junction


def _decoded_document() -> dict[str, object]:
    return json.loads(
        sensitivity.M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_PATH.read_text(encoding="utf-8")
    )


def _endpoint(structure_id: str, topology_id: str = "MATCHED_RETURN_OFF"):
    companion = sensitivity.build_m_core_v02_partial_fifo_sensitivity_companion()
    return sensitivity.get_m_core_v02_partial_fifo_endpoint_restriction(
        companion,
        structure_id=structure_id,
        topology_id=topology_id,
    )


def _solve_two(endpoint, supplies: list[float]):
    return mutual_restriction_partial_fifo_junction(
        [100.0], [[0.5, 0.5]], [1.0], supplies, endpoint.active_tensor
    )


def test_configuration_has_canonical_bytes_and_frozen_sha() -> None:
    path = sensitivity.M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_PATH
    raw = path.read_bytes()
    decoded = json.loads(raw)
    canonical = (
        json.dumps(
            decoded,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    ).encode()

    assert raw == canonical
    assert hashlib.sha256(raw).hexdigest() == (
        sensitivity.M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_SHA256
    )


def test_loader_binds_all_four_upstream_byte_identities() -> None:
    configuration = sensitivity.load_m_core_v02_partial_fifo_sensitivity_configuration()
    binding = configuration.document["identity_binding"]
    expected = {
        "base_state_config_sha256": (
            "02bc819a57bb177493c1460df8302ba07f19c3522f6d0781534b05e3832d2f78"
        ),
        "matched_union_config_sha256": (
            "0a15fe59be1f7626ff6322ef8cc5b6cb262fd67c986d0034f043cf92d79ac957"
        ),
        "output_coordinate_config_sha256": (
            "eedfd8bedef97b04e366291faaec6de6b68a3c039f16490017e5561ca8799cce"
        ),
        "phase1_roster_config_sha256": (
            "8107f47ef7e9a2dbb21f1a06d8b00ce36d81793c87e7725376132945dc8fe220"
        ),
    }
    assert {key: binding[key] for key in expected} == expected


def test_configuration_tree_and_dataclass_are_deeply_immutable() -> None:
    configuration = sensitivity.load_m_core_v02_partial_fifo_sensitivity_configuration()
    with pytest.raises(TypeError):
        configuration.document["status"] = "changed"  # type: ignore[index]
    with pytest.raises(TypeError):
        configuration.document["movement_axis"]["outgoing_link_order"][0] = "changed"  # type: ignore[index]
    with pytest.raises(FrozenInstanceError):
        configuration.sha256 = "0" * 64  # type: ignore[misc]


def test_contract_freezes_semantics_without_authorizing_execution() -> None:
    configuration = sensitivity.load_m_core_v02_partial_fifo_sensitivity_configuration()
    encoding = configuration.document["interval_encoding"]
    envelope = configuration.document["robustness_envelope"]
    applicability = configuration.document["scientific_applicability"]

    assert "NO_PHYSICAL_LANE_SIDE_MEANING" in encoding["canonical_lateral_anchor"]
    assert (
        "DIRECTED_BLOCKED_LENGTHS_ONLY"
        in encoding["alpha_endpoint_solver_response_equivalence_scope"]
    )
    assert envelope["effect_threshold"] is None
    assert envelope["effect_threshold_status"] == sensitivity.EFFECT_THRESHOLD_STATUS
    assert envelope["required_structure_ids"] == sensitivity.RESTRICTION_STRUCTURE_IDS
    assert envelope["result_based_structure_selection_allowed"] is False
    assert applicability["endpoint_solver_response_equivalence"] == (
        "DIRECTED_BLOCKED_LENGTHS_ONLY_UNDER_ALL_REQUIRED_CONDITIONS"
    )
    assert applicability["required_conditions"] == (
        "ALPHA_EXACT_ENDPOINT_ZERO_OR_ONE",
        "DORMANT_UNION_MOVEMENT_EXACT_POSITIVE_ZERO",
        "SINGLE_INCOMING_LINK",
        "CURRENT_NODE_SOLVER_SINGLE_BLOCKER_RESPONSE",
    )
    assert applicability["extrapolation_to_interior_alpha_allowed"] is False
    assert applicability["extrapolation_to_multiple_blockers_allowed"] is False
    assert applicability["physical_lateral_geometry_identified"] is False
    assert configuration.execution_authorized is False


def test_phase1_roster_expansion_is_exact_and_not_a_sample_count() -> None:
    roster = sensitivity.load_m_core_v02_partial_fifo_sensitivity_configuration().document[
        "roster_expansion"
    ]
    assert roster["expected_logical_rows"] == 3816
    assert roster["expected_canonical_scenarios"] == 2862
    assert roster["expected_execution_rows_including_26_unexpanded_legacy_rows"] == 8945
    assert roster["expected_g3_rows"] == 333
    assert roster["expected_maximum_full_sensitivity_keys"] == 1_717_440
    assert roster["g3_hash_selected_base_scenario_groups"] == 95
    assert roster["g3_reference_support_base_scenario_groups"] == 16
    assert roster["g3_reference_support_expanded_rows"] == 48
    assert roster["g3_reference_support_groups_are_hash_selected"] is False
    assert roster["g3_reference_support_rows_are_scientific_samples"] is False
    assert roster["rows_are_scientific_samples"] is False


def test_complete_tensors_and_directed_lengths_are_exact() -> None:
    companion = sensitivity.build_m_core_v02_partial_fifo_sensitivity_companion()
    expected_lengths = ((0.0, 0.0), (0.5, 1.0), (1.0, 1.0))

    for structure, lengths in zip(companion.structures, expected_lengths, strict=True):
        assert structure.union_tensor.shape == (1, 3, 3, 2)
        np.testing.assert_array_equal(
            structure.union_tensor[0, np.arange(3), np.arange(3)],
            np.tile([0.0, 1.0], (3, 1)),
        )
        np.testing.assert_array_equal(structure.union_tensor[0, 0, 1], [0.0, 0.0])
        np.testing.assert_array_equal(structure.union_tensor[0, 1, 0], [0.0, 0.0])
        assert structure.branch_to_primary_blocked_fraction == lengths[0]
        assert structure.primary_to_branch_blocked_fraction == lengths[1]


def test_off_on_topologies_share_one_union_tensor_per_structure() -> None:
    companion = sensitivity.build_m_core_v02_partial_fifo_sensitivity_companion()
    for offset in range(0, 6, 2):
        off, on = companion.endpoint_restrictions[offset : offset + 2]
        assert off.active_union_indices == (1, 2)
        assert on.active_union_indices == (0, 2)
        assert off.structure is on.structure
        assert off.union_tensor is on.union_tensor
        np.testing.assert_array_equal(off.active_tensor, on.active_tensor)


@pytest.mark.parametrize(
    ("structure_id", "expected"),
    [
        ("PF0_CROSS_FIFO_NONE", [[0.0, 50.0]]),
        ("PF1_NESTED_TWO_STRIP", [[0.0, 25.0]]),
        ("PF2_ACTIVE_PAIR_FULL_FIFO", [[0.0, 0.0]]),
    ],
)
def test_branch_closure_has_frozen_analytic_primary_flow(
    structure_id: str, expected: list[list[float]]
) -> None:
    result = _solve_two(_endpoint(structure_id), [0.0, 100.0])
    np.testing.assert_array_equal(result.movement_flows, expected)


@pytest.mark.parametrize(
    ("structure_id", "expected"),
    [
        ("PF0_CROSS_FIFO_NONE", [[50.0, 0.0]]),
        ("PF1_NESTED_TWO_STRIP", [[0.0, 0.0]]),
        ("PF2_ACTIVE_PAIR_FULL_FIFO", [[0.0, 0.0]]),
    ],
)
def test_primary_closure_has_frozen_analytic_branch_flow(
    structure_id: str, expected: list[list[float]]
) -> None:
    result = _solve_two(_endpoint(structure_id), [100.0, 0.0])
    np.testing.assert_array_equal(result.movement_flows, expected)


@pytest.mark.parametrize(
    ("demands", "ratios", "priorities", "supplies"),
    [
        ([100.0], [[0.5, 0.5]], [1.0], [25.0, 100.0]),
        ([40.0], [[0.25, 0.75]], [3.0], [100.0, 5.0]),
        ([0.0], [[0.5, 0.5]], [1.0], [0.0, 0.0]),
        ([1.0], [[1.0, 0.0]], [2.0], [0.2, 0.0]),
    ],
)
def test_pf2_projection_degenerates_exactly_to_existing_full_fifo(
    demands: list[float],
    ratios: list[list[float]],
    priorities: list[float],
    supplies: list[float],
) -> None:
    endpoint = _endpoint("PF2_ACTIVE_PAIR_FULL_FIFO")
    partial = mutual_restriction_partial_fifo_junction(
        demands, ratios, priorities, supplies, endpoint.active_tensor
    )
    full = general_full_fifo_junction(demands, ratios, priorities, supplies)
    np.testing.assert_allclose(partial.movement_flows, full.movement_flows, atol=0.0)
    np.testing.assert_allclose(partial.incoming_flows, full.incoming_flows, atol=0.0)
    np.testing.assert_allclose(partial.outgoing_flows, full.outgoing_flows, atol=0.0)


@pytest.mark.parametrize(
    ("topology_id", "ratios", "supplies"),
    [
        ("MATCHED_RETURN_OFF", [[0.0, 0.5, 0.5]], [0.0, 0.0, 100.0]),
        ("MATCHED_RETURN_ON", [[0.5, 0.0, 0.5]], [0.0, 0.0, 100.0]),
    ],
)
def test_return_bypass_cross_terms_are_dormant_negative_controls(
    topology_id: str, ratios: list[list[float]], supplies: list[float]
) -> None:
    endpoint = _endpoint("PF1_NESTED_TWO_STRIP", topology_id)
    baseline = mutual_restriction_partial_fifo_junction(
        [100.0], ratios, [1.0], supplies, endpoint.union_tensor
    )
    changed = endpoint.union_tensor.copy()
    changed[0, 0, 1] = (0.0, 1.0)
    changed[0, 1, 0] = (0.0, 1.0)
    counterfactual = mutual_restriction_partial_fifo_junction(
        [100.0], ratios, [1.0], supplies, changed
    )
    np.testing.assert_array_equal(counterfactual.movement_flows, baseline.movement_flows)


class _HostileMapping(Mapping[str, object]):
    def __getitem__(self, key: str) -> object:
        raise AssertionError("hostile mapping must not be traversed")

    def __iter__(self) -> Iterator[str]:
        raise AssertionError("hostile mapping must not be traversed")

    def __len__(self) -> int:
        raise AssertionError("hostile mapping must not be traversed")


@pytest.mark.parametrize(
    "document",
    [
        _HostileMapping(),
        MappingProxyType({}),
        MappingProxyType(_HostileMapping()),
    ],
)
def test_direct_configuration_rejects_malicious_or_shallow_mappings(
    document: Mapping[str, object],
) -> None:
    loaded = sensitivity.load_m_core_v02_partial_fifo_sensitivity_configuration()
    with pytest.raises(sensitivity.MCoreV02PartialFIFOSensitivityConfigurationError):
        sensitivity.MCoreV02PartialFIFOSensitivityConfiguration(
            path=loaded.path,
            sha256=loaded.sha256,
            document=document,
        )


class _HostileString(str):
    calls = 0

    def __eq__(self, other: object) -> bool:
        type(self).calls += 1
        raise AssertionError("hostile equality must not be invoked")

    def __ne__(self, other: object) -> bool:
        type(self).calls += 1
        raise AssertionError("hostile inequality must not be invoked")

    def __hash__(self) -> int:
        type(self).calls += 1
        raise AssertionError("hostile hashing must not be invoked")


@pytest.mark.parametrize(
    "mutator",
    [
        lambda document, value: document.__setitem__("schema_version", value),
        lambda document, value: document["scientific_scope"].__setitem__("domain", value),
        lambda document, value: document["interval_encoding"].__setitem__(
            "alpha_endpoint_solver_response_equivalence_scope", value
        ),
        lambda document, value: document["robustness_envelope"].__setitem__(
            "aggregation_across_structures", value
        ),
        lambda document, value: document["scientific_applicability"].__setitem__(
            "endpoint_solver_response_equivalence", value
        ),
    ],
)
def test_document_scalar_types_precede_hostile_comparison(mutator) -> None:
    document = _decoded_document()
    value = _HostileString("0.2.0")
    mutator(document, value)
    _HostileString.calls = 0

    with pytest.raises(sensitivity.MCoreV02PartialFIFOSensitivityConfigurationError):
        sensitivity.validate_m_core_v02_partial_fifo_sensitivity_configuration_document(document)
    assert _HostileString.calls == 0


def test_derived_string_identifiers_fail_closed() -> None:
    class DerivedString(str):
        pass

    companion = sensitivity.build_m_core_v02_partial_fifo_sensitivity_companion()
    with pytest.raises(sensitivity.MCoreV02PartialFIFOSensitivityConstructionError):
        sensitivity.get_m_core_v02_partial_fifo_endpoint_restriction(
            companion,
            structure_id=DerivedString("PF0_CROSS_FIFO_NONE"),
            topology_id="MATCHED_RETURN_OFF",
        )


@pytest.mark.parametrize(
    "mutator",
    [
        lambda document: document["interval_encoding"].__setitem__("endpoint_denominator", True),
        lambda document: document["interval_encoding"].__setitem__("endpoint_denominator", -0.0),
        lambda document: document.__setitem__(
            "restriction_structure_order",
            list(reversed(document["restriction_structure_order"])),
        ),
        lambda document: document.__setitem__(
            "restriction_structures", list(reversed(document["restriction_structures"]))
        ),
    ],
)
def test_boolean_negative_zero_and_reordered_documents_fail_closed(mutator) -> None:
    document = _decoded_document()
    mutator(document)
    with pytest.raises(sensitivity.MCoreV02PartialFIFOSensitivityConfigurationError):
        sensitivity.validate_m_core_v02_partial_fifo_sensitivity_configuration_document(document)


def test_direct_structure_rejects_boolean_half_units_and_negative_zero() -> None:
    valid = _endpoint("PF1_NESTED_TWO_STRIP").structure
    with pytest.raises(TypeError, match="exact half-unit integers"):
        replace(valid, branch_to_primary_blocked_fraction_half_units=True)
    changed = valid.union_tensor.copy()
    changed[0, 0, 1, 0] = -0.0
    with pytest.raises(
        sensitivity.MCoreV02PartialFIFOSensitivityConstructionError,
        match="negative zero",
    ):
        replace(valid, union_tensor=changed)


def test_direct_endpoint_and_companion_reordering_fail_closed() -> None:
    companion = sensitivity.build_m_core_v02_partial_fifo_sensitivity_companion()
    endpoint = companion.endpoint_restrictions[0]
    with pytest.raises(sensitivity.MCoreV02PartialFIFOSensitivityConstructionError):
        replace(endpoint, active_union_indices=(0, 2))
    with pytest.raises(sensitivity.MCoreV02PartialFIFOSensitivityConstructionError):
        replace(companion, structures=tuple(reversed(companion.structures)))
    with pytest.raises(sensitivity.MCoreV02PartialFIFOSensitivityConstructionError):
        replace(companion, execution_authorized=True)


def test_tensors_are_owned_immutable_buffers() -> None:
    structure = _endpoint("PF1_NESTED_TWO_STRIP").structure
    with pytest.raises(ValueError):
        structure.union_tensor[0, 0, 2, 1] = 1.0
    with pytest.raises(ValueError):
        structure.union_tensor.setflags(write=True)


def test_independent_validator_detects_reflection_tampering() -> None:
    companion = sensitivity.build_m_core_v02_partial_fifo_sensitivity_companion()
    object.__setattr__(companion, "robustness_rule_id", "result-selected")
    with pytest.raises(sensitivity.MCoreV02PartialFIFOSensitivityValidationError):
        sensitivity.validate_m_core_v02_partial_fifo_sensitivity_companion(companion)


def test_validation_receipt_cannot_be_forged() -> None:
    companion = sensitivity.build_m_core_v02_partial_fifo_sensitivity_companion()
    receipt = sensitivity.validate_m_core_v02_partial_fifo_sensitivity_companion(companion)
    assert receipt.off_on_union_tensor_shared == (True, True, True)
    assert receipt.execution_authorized is False
    with pytest.raises(sensitivity.MCoreV02PartialFIFOSensitivityValidationError):
        replace(receipt, execution_authorized=True)


def test_configuration_path_requires_exact_platform_path_type() -> None:
    loaded = sensitivity.load_m_core_v02_partial_fifo_sensitivity_configuration()
    with pytest.raises(TypeError, match="platform pathlib path"):
        sensitivity.MCoreV02PartialFIFOSensitivityConfiguration(
            path=str(loaded.path),  # type: ignore[arg-type]
            sha256=loaded.sha256,
            document=loaded.document,
        )


def test_loader_and_contract_reject_identical_bytes_at_noncanonical_path(tmp_path: Path) -> None:
    loaded = sensitivity.load_m_core_v02_partial_fifo_sensitivity_configuration()
    copied = tmp_path / "same-bytes-partial-fifo.json"
    copied.write_bytes(loaded.path.read_bytes())

    with pytest.raises(TypeError, match="exact platform pathlib path"):
        sensitivity.load_m_core_v02_partial_fifo_sensitivity_configuration(str(loaded.path))  # type: ignore[arg-type]
    with pytest.raises(
        sensitivity.MCoreV02PartialFIFOSensitivityConfigurationError,
        match="canonical partial-FIFO record",
    ):
        sensitivity.load_m_core_v02_partial_fifo_sensitivity_configuration(copied)
    with pytest.raises(
        sensitivity.MCoreV02PartialFIFOSensitivityConfigurationError,
        match="canonical partial-FIFO record",
    ):
        sensitivity.MCoreV02PartialFIFOSensitivityConfiguration(
            path=copied,
            sha256=loaded.sha256,
            document=loaded.document,
        )


def test_public_configuration_validator_reconstructs_from_canonical_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loaded = sensitivity.load_m_core_v02_partial_fifo_sensitivity_configuration()
    sensitivity.validate_m_core_v02_partial_fifo_sensitivity_configuration(loaded)

    copied = tmp_path / "spliced-partial-fifo.json"
    copied.write_bytes(loaded.path.read_bytes())
    object.__setattr__(loaded, "path", copied)
    with pytest.raises(sensitivity.MCoreV02PartialFIFOSensitivityConfigurationError):
        sensitivity.validate_m_core_v02_partial_fifo_sensitivity_configuration(loaded)

    loaded = sensitivity.load_m_core_v02_partial_fifo_sensitivity_configuration()
    monkeypatch.setattr(
        sensitivity,
        "M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_PATH",
        tmp_path / "missing-canonical.json",
    )
    with pytest.raises(
        sensitivity.MCoreV02PartialFIFOSensitivityConfigurationError,
        match="missing or inaccessible",
    ):
        sensitivity.validate_m_core_v02_partial_fifo_sensitivity_configuration(loaded)


def test_public_configuration_validator_normalizes_hostile_backing_and_digest_errors() -> None:
    loaded = sensitivity.load_m_core_v02_partial_fifo_sensitivity_configuration()
    object.__setattr__(loaded, "document", MappingProxyType(_HostileMapping()))
    with pytest.raises(sensitivity.MCoreV02PartialFIFOSensitivityConfigurationError):
        sensitivity.validate_m_core_v02_partial_fifo_sensitivity_configuration(loaded)

    loaded = sensitivity.load_m_core_v02_partial_fifo_sensitivity_configuration()
    object.__setattr__(loaded, "sha256", _HostileString(loaded.sha256))
    _HostileString.calls = 0
    with pytest.raises(sensitivity.MCoreV02PartialFIFOSensitivityConfigurationError):
        sensitivity.validate_m_core_v02_partial_fifo_sensitivity_configuration(loaded)
    assert _HostileString.calls == 0
