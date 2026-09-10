from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pytest

from cascade_pinn.mechanisms import m_core_v02_base_states as states


def _ultimate_base(value: np.ndarray) -> object:
    base: object = value
    while type(base) is np.ndarray:
        base = base.base
    return base


def _immutable(values: list[float]) -> np.ndarray:
    return np.frombuffer(np.asarray(values, dtype=np.float64).tobytes(), dtype=np.float64)


def _raw_document() -> dict:
    return json.loads(states.M_CORE_V02_BASE_STATES_CONFIG_PATH.read_text(encoding="utf-8"))


def test_configuration_is_canonical_byte_bound_deep_frozen_and_unauthorized() -> None:
    raw = states.M_CORE_V02_BASE_STATES_CONFIG_PATH.read_bytes()
    document = json.loads(raw)
    canonical = (
        json.dumps(
            document,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")
    config = states.load_m_core_v02_base_states_configuration()

    assert raw == canonical
    assert hashlib.sha256(raw).hexdigest() == states.M_CORE_V02_BASE_STATES_CONFIG_SHA256
    assert config.sha256 == states.M_CORE_V02_BASE_STATES_CONFIG_SHA256
    assert config.document["status"] == states.M_CORE_V02_BASE_STATES_STATUS
    assert config.document["execution_authorized"] is False
    assert config.execution_authorized is False
    assert config.document["scientific_scope"]["network_meaning"] == (
        "road_transportation_network_only"
    )
    assert all(value is False for value in config.document["claim_boundary"].values())
    with pytest.raises(TypeError):
        config.document["status"] = "EXECUTE"
    with pytest.raises(TypeError):
        config.document["geometry"]["grid_refinement"]["G0"] = 99
    with pytest.raises(TypeError):
        config.document["base_states"]["FREE"]["SOURCE"][0] = 0.9


def test_configuration_binds_exact_current_phase1_roster_axes_and_epsilons() -> None:
    config = states.load_m_core_v02_base_states_configuration()
    binding = config.document["phase1_roster_binding"]

    assert tuple(binding["positive_initial_state_epsilon_labels"]) == (
        "0.010",
        "0.020",
        "0.040",
        "0.080",
        "0.120",
        "0.200",
    )
    assert binding["config_sha256"] == (
        "b3a43a0ef778c9d7c90d738a5e2df5808097b850e8b04817f9ec64b8aaa25d23"
    )
    assert states.POSITIVE_INITIAL_STATE_EPSILON_LABELS == tuple(
        binding["positive_initial_state_epsilon_labels"]
    )


@pytest.mark.parametrize("base_state_id", states.BASE_STATE_IDS)
@pytest.mark.parametrize("grid_id,refinement", states.GRID_REFINEMENT.items())
def test_base_states_are_piecewise_constant_refinements_and_bytes_backed(
    base_state_id: str,
    grid_id: str,
    refinement: int,
) -> None:
    snapshot = states.construct_m_core_v02_base_state(base_state_id, grid_id)
    coarse = states.construct_m_core_v02_base_state(base_state_id, "G0")

    assert snapshot.link_order == states.LINK_ORDER
    assert tuple(snapshot.densities) == states.LINK_ORDER
    assert snapshot.dx == 1.0 / (4 * refinement)
    assert snapshot.execution_authorized is False
    assert snapshot.research_simulation_executed is False
    assert len(snapshot.content_sha256) == 64
    for link_id in states.LINK_ORDER:
        vector = snapshot.densities[link_id]
        assert type(vector) is np.ndarray
        assert vector.dtype == np.dtype(np.float64)
        assert vector.shape == (4 * refinement,)
        assert vector.flags.c_contiguous
        assert vector.flags.writeable is False
        assert type(_ultimate_base(vector)) is bytes
        assert not np.any(np.signbit(vector[vector == 0.0]))
        assert np.array_equal(vector.reshape(4, refinement)[:, 0], coarse.densities[link_id])
        assert np.all(vector.reshape(4, refinement) == vector.reshape(4, refinement)[:, :1])
        with pytest.raises(ValueError):
            vector[0] = 1.0
    states.validate_m_core_v02_base_state(snapshot)


def test_base_state_values_and_queued_state_semantics_are_exact() -> None:
    free = states.construct_m_core_v02_base_state("FREE", "G0")
    near = states.construct_m_core_v02_base_state("NEAR_CRITICAL", "G0")
    queued = states.construct_m_core_v02_base_state("QUEUED_BUT_FEASIBLE", "G0")

    for link_id in ("SOURCE", "TRUNK", "PRIMARY_EXIT"):
        assert np.array_equal(free.densities[link_id], np.full(4, 0.2))
        assert np.array_equal(near.densities[link_id], np.full(4, 0.45))
    assert np.array_equal(queued.densities["SOURCE"], [0.3, 0.4, 0.6, 0.7])
    assert np.array_equal(queued.densities["TRUNK"], [0.3, 0.4, 0.6, 0.7])
    assert np.array_equal(queued.densities["PRIMARY_EXIT"], np.full(4, 0.45))
    assert np.count_nonzero(queued.densities["SOURCE"] > 0.5) == 2
    for snapshot in (free, near, queued):
        for link_id in ("FEEDBACK_RETURN", "MATCHED_BYPASS"):
            assert np.array_equal(snapshot.densities[link_id], np.zeros(4))
            assert not np.any(np.signbit(snapshot.densities[link_id]))


@pytest.mark.parametrize("base_state_id", states.BASE_STATE_IDS)
@pytest.mark.parametrize("direction_id", states.DIRECTION_IDS)
@pytest.mark.parametrize(
    "epsilon",
    [0.01, 0.02, 0.04, 0.08, 0.12, 0.2],
)
@pytest.mark.parametrize("grid_id", tuple(states.GRID_REFINEMENT))
def test_all_288_positive_initial_states_are_feasible_immutable_and_analytic(
    base_state_id: str,
    direction_id: str,
    epsilon: float,
    grid_id: str,
) -> None:
    result = states.construct_m_core_v02_initial_state_perturbation(
        base_state_id,
        direction_id,
        epsilon,
        grid_id,
    )
    expected_norm = (
        epsilon / math.sqrt(2.0) if direction_id == ("NEAR_SPILLBACK_WAVE_PACKET") else epsilon
    )

    assert result.one_sided_scheme == "POSITIVE_DIRECTION_ONLY_NOT_A_CENTRAL_DIFFERENCE"
    assert result.execution_authorized is False
    assert result.research_simulation_executed is False
    assert math.isclose(result.input_norm, expected_norm, rel_tol=2e-14, abs_tol=2e-16)
    assert tuple(result.densities) == states.LINK_ORDER
    for mapping in (result.base_densities, result.direction, result.densities):
        for vector in mapping.values():
            assert vector.dtype == np.dtype(np.float64)
            assert vector.flags.c_contiguous and not vector.flags.writeable
            assert type(_ultimate_base(vector)) is bytes
            assert not np.any(np.signbit(vector[vector == 0.0]))
    minimum = min(float(np.min(value)) for value in result.densities.values())
    maximum = max(float(np.max(value)) for value in result.densities.values())
    assert 0.0 <= minimum <= maximum <= 0.85 < 1.0
    for link_id in ("FEEDBACK_RETURN", "MATCHED_BYPASS"):
        assert np.array_equal(result.direction[link_id], np.zeros_like(result.direction[link_id]))
        assert np.array_equal(result.densities[link_id], np.zeros_like(result.densities[link_id]))
    mechanically_replayed = states.initial_state_input_norm(
        result.base_densities,
        result.densities,
        result.direction,
        solver_grid_id=grid_id,
    )
    assert mechanically_replayed == result.input_norm
    states.validate_m_core_v02_initial_state_perturbation(result)


@pytest.mark.parametrize("base_state_id", states.BASE_STATE_IDS)
@pytest.mark.parametrize("grid_id", tuple(states.GRID_REFINEMENT))
@pytest.mark.parametrize("epsilon", [0.01, 0.02, 0.04, 0.08, 0.12, 0.2])
def test_mass_preserving_shift_conserves_internal_mass_within_roundoff(
    base_state_id: str,
    grid_id: str,
    epsilon: float,
) -> None:
    result = states.construct_m_core_v02_initial_state_perturbation(
        base_state_id,
        "MASS_PRESERVING_UPSTREAM_SHIFT",
        epsilon,
        grid_id,
    )
    direction_mass = math.fsum(
        float(value) * result.dx
        for link_id in states.LINK_ORDER
        for value in result.direction[link_id]
    )

    assert direction_mass == 0.0
    assert abs(result.mass_change) <= 64.0 * np.finfo(np.float64).eps


@pytest.mark.parametrize("grid_id,refinement", states.GRID_REFINEMENT.items())
def test_fine_to_g0_density_and_mass_aggregation_is_conservative(
    grid_id: str,
    refinement: int,
) -> None:
    fine = states.construct_m_core_v02_base_state("QUEUED_BUT_FEASIBLE", grid_id)
    coarse = states.construct_m_core_v02_base_state("QUEUED_BUT_FEASIBLE", "G0")
    for link_id in states.LINK_ORDER:
        blocks = fine.densities[link_id].reshape(4, refinement)
        aggregated_density = np.sum(blocks * fine.dx, axis=1) / 0.25
        fine_mass = math.fsum(float(value) * fine.dx for value in fine.densities[link_id])
        coarse_mass = math.fsum(float(value) * coarse.dx for value in coarse.densities[link_id])
        assert np.allclose(aggregated_density, coarse.densities[link_id], rtol=0.0, atol=1e-15)
        assert math.isclose(fine_mass, coarse_mass, rel_tol=0.0, abs_tol=2e-16)


@pytest.mark.parametrize(
    "epsilon",
    [
        True,
        1,
        "0.010",
        np.float64(0.01),
        0.0,
        -0.0,
        -0.01,
        float("nan"),
        float("inf"),
        0.03,
    ],
)
def test_epsilon_requires_exact_positive_bound_builtin_float(epsilon: object) -> None:
    with pytest.raises((TypeError, states.MCoreV02BaseStateConstructionError)):
        states.construct_m_core_v02_initial_state_perturbation(
            "FREE",
            "UPSTREAM_BUMP",
            epsilon,  # type: ignore[arg-type]
            "G0",
        )


def test_float_subclass_and_hostile_float_proxy_are_never_coerced() -> None:
    class FloatSubclass(float):
        pass

    class HostileFloat:
        def __float__(self) -> float:
            raise AssertionError("hostile conversion executed")

    for value in (FloatSubclass(0.01), HostileFloat()):
        with pytest.raises(TypeError):
            states.construct_m_core_v02_initial_state_perturbation(
                "FREE",
                "UPSTREAM_BUMP",
                value,  # type: ignore[arg-type]
                "G0",
            )


def test_string_subclasses_unknown_ids_wrong_order_and_missing_keys_are_rejected() -> None:
    class StringSubclass(str):
        pass

    with pytest.raises(states.MCoreV02BaseStateConstructionError):
        states.construct_m_core_v02_base_state(StringSubclass("FREE"), "G0")
    with pytest.raises(states.MCoreV02BaseStateConstructionError):
        states.construct_m_core_v02_base_state("FREE", StringSubclass("G0"))
    with pytest.raises(states.MCoreV02BaseStateConstructionError):
        states.construct_m_core_v02_base_state("UNKNOWN", "G0")

    wrong_order = _raw_document()
    wrong_order["geometry"]["link_order"] = list(reversed(states.LINK_ORDER))
    with pytest.raises(states.MCoreV02BaseStateConfigurationError):
        states._validate_document(wrong_order)
    missing = _raw_document()
    del missing["base_states"]["FREE"]["SOURCE"]
    with pytest.raises(states.MCoreV02BaseStateConfigurationError):
        states._validate_document(missing)
    extra = _raw_document()
    extra["direction_templates"]["UPSTREAM_BUMP"]["EXTRA"] = [0.0] * 4
    with pytest.raises(states.MCoreV02BaseStateConfigurationError):
        states._validate_document(extra)


@pytest.mark.parametrize("bad_value", [-0.0, float("nan"), float("inf"), True, 0, "0.0"])
def test_configuration_rejects_negative_zero_nonfinite_and_wrong_numeric_types(
    bad_value: object,
) -> None:
    document = _raw_document()
    document["base_states"]["FREE"]["FEEDBACK_RETURN"][0] = bad_value
    with pytest.raises(states.MCoreV02BaseStateConfigurationError):
        states._validate_document(document)


def test_noncanonical_duplicate_or_byte_modified_configuration_is_rejected(
    tmp_path: Path,
) -> None:
    pretty = tmp_path / "pretty.json"
    pretty.write_text(json.dumps(_raw_document(), indent=2), encoding="utf-8")
    with pytest.raises(states.MCoreV02BaseStateConfigurationError):
        states.load_m_core_v02_base_states_configuration(pretty)

    duplicate = b'{"a":1,"a":1}\n'
    with pytest.raises(states.MCoreV02BaseStateConfigurationError):
        states._decode_canonical_json(duplicate)
    carriage_return = states.M_CORE_V02_BASE_STATES_CONFIG_PATH.read_bytes().replace(b"\n", b"\r\n")
    with pytest.raises(states.MCoreV02BaseStateConfigurationError):
        states._decode_canonical_json(carriage_return)


def test_norm_rejects_object_arrays_proxies_and_mutable_backing_without_coercion() -> None:
    result = states.construct_m_core_v02_initial_state_perturbation(
        "FREE", "UPSTREAM_BUMP", 0.01, "G0"
    )

    object_mapping = MappingProxyType(dict(result.base_densities))
    object_mapping_dict = dict(object_mapping)
    object_mapping_dict["SOURCE"] = np.asarray([0.2] * 4, dtype=object)
    with pytest.raises(states.MCoreV02BaseStateValidationError):
        states.initial_state_input_norm(
            MappingProxyType(object_mapping_dict),
            result.densities,
            result.direction,
            solver_grid_id="G0",
        )

    class HostileArray:
        def __array__(self) -> np.ndarray:
            raise AssertionError("hostile array conversion executed")

    proxy_mapping = dict(result.base_densities)
    proxy_mapping["SOURCE"] = HostileArray()
    with pytest.raises(states.MCoreV02BaseStateValidationError):
        states.initial_state_input_norm(
            MappingProxyType(proxy_mapping),
            result.densities,
            result.direction,
            solver_grid_id="G0",
        )

    mutable_mapping = dict(result.base_densities)
    mutable_mapping["SOURCE"] = np.asarray([0.2] * 4, dtype=np.float64)
    with pytest.raises(states.MCoreV02BaseStateValidationError):
        states.initial_state_input_norm(
            MappingProxyType(mutable_mapping),
            result.densities,
            result.direction,
            solver_grid_id="G0",
        )


def test_norm_rejects_support_forgery_and_mapping_order_drift() -> None:
    result = states.construct_m_core_v02_initial_state_perturbation(
        "FREE", "UPSTREAM_BUMP", 0.01, "G0"
    )
    forged = dict(result.densities)
    forged["TRUNK"] = _immutable([0.21, 0.2, 0.2, 0.2])
    with pytest.raises(states.MCoreV02BaseStateValidationError):
        states.initial_state_input_norm(
            result.base_densities,
            MappingProxyType(forged),
            result.direction,
            solver_grid_id="G0",
        )
    reordered = MappingProxyType(
        {link_id: result.densities[link_id] for link_id in reversed(states.LINK_ORDER)}
    )
    with pytest.raises(states.MCoreV02BaseStateValidationError):
        states.initial_state_input_norm(
            result.base_densities,
            reordered,
            result.direction,
            solver_grid_id="G0",
        )


def test_revalidation_detects_frozen_object_tampering_and_exact_type_forgery() -> None:
    snapshot = states.construct_m_core_v02_base_state("FREE", "G0")
    forged = dict(snapshot.densities)
    forged["SOURCE"] = _immutable([0.21, 0.2, 0.2, 0.2])
    object.__setattr__(snapshot, "densities", MappingProxyType(forged))
    with pytest.raises(states.MCoreV02BaseStateValidationError):
        states.validate_m_core_v02_base_state(snapshot)

    class BaseSubclass(states.MCoreV02BaseState):
        pass

    with pytest.raises(TypeError):
        BaseSubclass(
            "FREE",
            "G0",
            MappingProxyType({link: _immutable([0.2] * 4) for link in states.LINK_ORDER}),
            0.25,
            states.M_CORE_V02_BASE_STATES_CONFIG_SHA256,
            "b3a43a0ef778c9d7c90d738a5e2df5808097b850e8b04817f9ec64b8aaa25d23",
        )


def test_direct_result_construction_enforces_fixed_state_and_perturbation_semantics() -> None:
    forged_densities = MappingProxyType(
        {link_id: _immutable([0.99] * 4) for link_id in states.LINK_ORDER}
    )
    with pytest.raises(states.MCoreV02BaseStateValidationError, match="density values drifted"):
        states.MCoreV02BaseState(
            "FREE",
            "G0",
            forged_densities,
            0.25,
            states.M_CORE_V02_BASE_STATES_CONFIG_SHA256,
            "b3a43a0ef778c9d7c90d738a5e2df5808097b850e8b04817f9ec64b8aaa25d23",
        )

    valid = states.construct_m_core_v02_initial_state_perturbation(
        "FREE", "UPSTREAM_BUMP", 0.01, "G0"
    )
    for field_name, bad_value in (
        ("epsilon", -0.0),
        ("input_norm", 1.0),
        ("mass_change", -0.0),
    ):
        with pytest.raises(states.MCoreV02BaseStateValidationError):
            replace(valid, **{field_name: bad_value})


def test_result_mappings_reject_string_subclass_keys_and_detach_external_backing() -> None:
    class StringSubclass(str):
        pass

    base = states.construct_m_core_v02_base_state("FREE", "G0")
    hostile_keys = MappingProxyType(
        {
            (StringSubclass(key) if key == "SOURCE" else key): value
            for key, value in base.densities.items()
        }
    )
    with pytest.raises(states.MCoreV02BaseStateValidationError, match="road-link order"):
        replace(base, densities=hostile_keys)

    external_backing = dict(base.densities)
    isolated = replace(base, densities=MappingProxyType(external_backing))
    external_backing.pop("SOURCE")
    assert tuple(isolated.densities) == states.LINK_ORDER


def test_hostile_string_subclass_keys_are_rejected_before_equality() -> None:
    class HostileString(str):
        called = False

        def __eq__(self, other: object) -> bool:
            type(self).called = True
            raise AssertionError("hostile equality must not execute")

        __hash__ = str.__hash__

    base = states.construct_m_core_v02_base_state("FREE", "G0")
    hostile_densities = MappingProxyType(
        {
            (HostileString(key) if key == "SOURCE" else key): value
            for key, value in base.densities.items()
        }
    )
    with pytest.raises(states.MCoreV02BaseStateValidationError, match="road-link order"):
        replace(base, densities=hostile_densities)
    assert HostileString.called is False

    config = states.load_m_core_v02_base_states_configuration()
    hostile_document = dict(config.document)
    status = hostile_document.pop("status")
    hostile_document[HostileString("status")] = status
    with pytest.raises(states.MCoreV02BaseStateConfigurationError, match="typed byte-derived"):
        states.MCoreV02BaseStateConfiguration(
            config.path,
            config.sha256,
            MappingProxyType(hostile_document),
        )
    assert HostileString.called is False


def test_result_constructor_uses_one_stable_snapshot_of_dynamic_mappingproxy() -> None:
    class SwitchingMapping(Mapping[str, np.ndarray]):
        def __init__(
            self,
            first: Mapping[str, np.ndarray],
            later: Mapping[str, np.ndarray],
        ) -> None:
            self.first = first
            self.later = later
            self.reads = 0

        def __getitem__(self, key: str) -> np.ndarray:
            self.reads += 1
            source = self.first if self.reads <= len(states.LINK_ORDER) else self.later
            return source[key]

        def __iter__(self) -> Iterator[str]:
            return iter(states.LINK_ORDER)

        def __len__(self) -> int:
            return len(states.LINK_ORDER)

    canonical = states.construct_m_core_v02_base_state("FREE", "G0")
    later = {link_id: _immutable([0.99] * 4) for link_id in states.LINK_ORDER}
    switching = SwitchingMapping(canonical.densities, later)
    isolated = states.MCoreV02BaseState(
        "FREE",
        "G0",
        MappingProxyType(switching),
        0.25,
        states.M_CORE_V02_BASE_STATES_CONFIG_SHA256,
        "b3a43a0ef778c9d7c90d738a5e2df5808097b850e8b04817f9ec64b8aaa25d23",
    )

    assert switching.reads == len(states.LINK_ORDER)
    for _ in range(len(states.LINK_ORDER)):
        _ = switching["SOURCE"]
    np.testing.assert_array_equal(isolated.densities["SOURCE"], [0.2] * 4)


def test_configuration_constructor_revalidates_bytes_and_detaches_external_backing() -> None:
    canonical = states.load_m_core_v02_base_states_configuration()
    external_backing = dict(canonical.document)
    isolated = states.MCoreV02BaseStateConfiguration(
        canonical.path,
        canonical.sha256,
        MappingProxyType(external_backing),
    )
    external_backing["execution_authorized"] = True
    assert isolated.document["execution_authorized"] is False

    with pytest.raises(states.MCoreV02BaseStateConfigurationError):
        states.MCoreV02BaseStateConfiguration(
            canonical.path,
            "0" * 64,
            canonical.document,
        )


def test_result_permission_properties_cannot_be_overwritten() -> None:
    result = states.construct_m_core_v02_initial_state_perturbation(
        "FREE", "UPSTREAM_BUMP", 0.01, "G0"
    )
    assert result.execution_authorized is False
    with pytest.raises((AttributeError, TypeError)):
        result.execution_authorized = True  # type: ignore[misc]
    with pytest.raises((AttributeError, TypeError)):
        object.__setattr__(result, "execution_authorized", True)


def test_mechanical_norm_is_not_copied_from_the_epsilon_label() -> None:
    wave = states.construct_m_core_v02_initial_state_perturbation(
        "QUEUED_BUT_FEASIBLE",
        "NEAR_SPILLBACK_WAVE_PACKET",
        0.2,
        "G3",
    )
    assert wave.input_norm != wave.epsilon
    assert math.isclose(wave.input_norm, 0.2 / math.sqrt(2.0), rel_tol=2e-14)
    assert np.array_equal(
        wave.direction["TRUNK"].reshape(4, 8)[:, 0],
        [0.0, 0.5, 1.0, 0.5],
    )
