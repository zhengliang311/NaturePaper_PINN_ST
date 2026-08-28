from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from cascade_pinn.sumo import (
    ControlledLink,
    EntityIdMap,
    EntityKind,
    IdBinding,
    MappingMode,
    RoadNetworkMapping,
    TlsControlledLinkGroup,
    TlsMovementBinding,
    TlsMovementMap,
    TlsMovementRef,
)


class TextSubclass(str):
    pass


class IdBindingSubclass(IdBinding):
    pass


def _link(label: str) -> ControlledLink:
    return ControlledLink(
        from_lane=f"from_{label}",
        to_lane=f"to_{label}",
        via_lane=f":junction_{label}",
    )


def _roads() -> EntityIdMap:
    return EntityIdMap(
        entity_kind=EntityKind.ROAD,
        bindings=(IdBinding("road_b", "edge_b"), IdBinding("road_a", "edge_a")),
    )


def _lanes() -> EntityIdMap:
    return EntityIdMap(
        entity_kind=EntityKind.LANE,
        bindings=(IdBinding("lane_a", "edge_a_0"),),
    )


def _movement_bindings() -> tuple[TlsMovementBinding, ...]:
    return (
        TlsMovementBinding(
            "north_to_east",
            TlsMovementRef("tls_0", 1),
            (_link("north"),),
        ),
        TlsMovementBinding(
            "south_to_west",
            TlsMovementRef("tls_0", 3),
            (_link("south"),),
        ),
    )


def _movements() -> TlsMovementMap:
    return TlsMovementMap(bindings=_movement_bindings())


def test_entity_map_checks_exact_pairs_not_only_marginal_sets() -> None:
    roads = _roads()
    expected = (
        IdBinding("road_b", "edge_b"),
        IdBinding("road_a", "edge_a"),
    )

    assert roads.model_ids == ("road_a", "road_b")
    assert roads.sumo_id_for("road_a") == "edge_a"
    assert roads.model_id_for("edge_b") == "road_b"
    roads.assert_complete(
        expected_bindings=expected,
        observed_sumo_ids=("edge_b", "edge_a"),
    )
    swapped = (
        IdBinding("road_a", "edge_b"),
        IdBinding("road_b", "edge_a"),
    )
    with pytest.raises(ValueError, match="pairs"):
        roads.assert_complete(
            expected_bindings=swapped,
            observed_sumo_ids=("edge_a", "edge_b"),
        )
    with pytest.raises(KeyError, match="unmapped"):
        roads.sumo_id_for("road_missing")
    with pytest.raises(FrozenInstanceError):
        roads.bindings[0].sumo_id = "changed"  # type: ignore[misc]


def test_bijection_rejects_duplicate_source_or_target_ids() -> None:
    with pytest.raises(ValueError, match="model ids"):
        EntityIdMap(
            EntityKind.ROAD,
            (IdBinding("r", "e0"), IdBinding("r", "e1")),
        )
    with pytest.raises(ValueError, match="SUMO ids"):
        EntityIdMap(
            EntityKind.ROAD,
            (IdBinding("r0", "e"), IdBinding("r1", "e")),
        )


@pytest.mark.parametrize(
    "bad_id",
    ["", " ", "padded ", "has space", "has\ttab", "line\nbreak", "nul\x00id", 1, True],
)
def test_bindings_reject_empty_whitespace_control_or_nonstr_ids(bad_id: object) -> None:
    with pytest.raises(ValueError):
        IdBinding(bad_id, "edge")  # type: ignore[arg-type]


def test_identifier_rejects_str_subclass() -> None:
    with pytest.raises(ValueError, match="exact str"):
        IdBinding(TextSubclass("road"), "edge")


def test_entity_map_rejects_subclass_and_deeply_revalidates_forged_binding() -> None:
    with pytest.raises(TypeError, match="exact IdBinding"):
        EntityIdMap(
            EntityKind.ROAD,
            (IdBindingSubclass("road", "edge"),),
        )

    forged = object.__new__(IdBinding)
    object.__setattr__(forged, "model_id", "road")
    object.__setattr__(forged, "sumo_id", "bad\x00edge")
    with pytest.raises(ValueError, match="control"):
        EntityIdMap(EntityKind.ROAD, (forged,))


def test_many_to_one_is_explicit_and_singular_reverse_lookup_fails_closed() -> None:
    mapping = EntityIdMap(
        EntityKind.ROAD,
        (IdBinding("r0", "aggregate"), IdBinding("r1", "aggregate")),
        mode=MappingMode.EXPLICIT_MANY_TO_ONE,
    )

    assert mapping.model_ids_for("aggregate") == ("r0", "r1")
    with pytest.raises(ValueError, match="ambiguous"):
        mapping.model_id_for("aggregate")


def test_entity_completeness_requires_exact_runtime_ids() -> None:
    roads = _roads()
    expected = roads.bindings
    with pytest.raises(ValueError, match="observations"):
        roads.assert_complete(
            expected_bindings=expected,
            observed_sumo_ids=("edge_a", "unknown"),
        )
    with pytest.raises(ValueError, match="duplicate"):
        roads.assert_complete(
            expected_bindings=expected,
            observed_sumo_ids=("edge_a", "edge_a"),
        )


def test_tls_mapping_binds_full_controlled_link_groups() -> None:
    movements = _movements()
    ref = TlsMovementRef("tls_0", 1)
    observed = tuple(binding.controlled_link_group for binding in _movement_bindings())

    assert movements.sumo_ref_for("north_to_east") == ref
    assert movements.model_movement_id_for(ref) == "north_to_east"
    assert movements.controlled_link_groups == observed
    movements.assert_complete(
        expected_bindings=_movement_bindings(),
        observed_controlled_link_groups=observed,
    )
    with pytest.raises(FrozenInstanceError):
        movements.bindings[0].controlled_links[0].via_lane = "changed"  # type: ignore[misc]


def test_tls_expected_bindings_reject_exchanged_pairing_with_same_margins() -> None:
    movements = _movements()
    north, south = _movement_bindings()
    swapped = (
        TlsMovementBinding(north.model_movement_id, south.sumo_ref, south.controlled_links),
        TlsMovementBinding(south.model_movement_id, north.sumo_ref, north.controlled_links),
    )

    with pytest.raises(ValueError, match="expected"):
        movements.assert_complete(
            expected_bindings=swapped,
            observed_controlled_link_groups=movements.controlled_link_groups,
        )


def test_tls_runtime_rejects_missing_exchanged_via_drift_and_multi_link_groups() -> None:
    movements = _movements()
    north, south = movements.controlled_link_groups

    with pytest.raises(ValueError, match="missing"):
        movements.assert_complete(
            expected_bindings=movements.bindings,
            observed_controlled_link_groups=(north,),
        )

    exchanged = (
        TlsControlledLinkGroup(north.sumo_ref, south.controlled_links),
        TlsControlledLinkGroup(south.sumo_ref, north.controlled_links),
    )
    with pytest.raises(ValueError, match="exchanged"):
        movements.assert_complete(
            expected_bindings=movements.bindings,
            observed_controlled_link_groups=exchanged,
        )

    original = north.controlled_links[0]
    drifted = TlsControlledLinkGroup(
        north.sumo_ref,
        (ControlledLink(original.from_lane, original.to_lane, ":drifted_via"),),
    )
    with pytest.raises(ValueError, match="via drift"):
        movements.assert_complete(
            expected_bindings=movements.bindings,
            observed_controlled_link_groups=(drifted, south),
        )

    multi = TlsControlledLinkGroup(
        north.sumo_ref,
        (north.controlled_links[0], ControlledLink("from_extra", "to_extra", ":via_extra")),
    )
    with pytest.raises(ValueError, match="multiple links"):
        movements.assert_complete(
            expected_bindings=movements.bindings,
            observed_controlled_link_groups=(multi, south),
        )


@pytest.mark.parametrize("bad_index", [True, -1, 1.0, float("nan"), float("inf")])
def test_tls_reference_rejects_boolean_noninteger_or_nonfinite_index(
    bad_index: object,
) -> None:
    with pytest.raises((TypeError, ValueError)):
        TlsMovementRef("tls", bad_index)  # type: ignore[arg-type]


def test_tls_bijection_rejects_multi_link_duplicate_ref_and_duplicate_triple() -> None:
    ref0 = TlsMovementRef("tls", 0)
    ref1 = TlsMovementRef("tls", 1)
    link0 = _link("zero")
    link1 = _link("one")
    with pytest.raises(ValueError, match="exactly one"):
        TlsMovementMap((TlsMovementBinding("m0", ref0, (link0, link1)),))
    with pytest.raises(ValueError, match="references"):
        TlsMovementMap(
            (
                TlsMovementBinding("m0", ref0, (link0,)),
                TlsMovementBinding("m1", ref0, (link0,)),
            )
        )
    with pytest.raises(ValueError, match="triples"):
        TlsMovementMap(
            (
                TlsMovementBinding("m0", ref0, (link0,)),
                TlsMovementBinding("m1", ref1, (link0,)),
            )
        )


def test_tls_many_to_one_retains_ambiguous_reverse_failure() -> None:
    ref = TlsMovementRef("tls", 0)
    link = _link("shared")
    mapping = TlsMovementMap(
        (
            TlsMovementBinding("m0", ref, (link,)),
            TlsMovementBinding("m1", ref, (link,)),
        ),
        mode=MappingMode.EXPLICIT_MANY_TO_ONE,
    )

    assert mapping.model_movement_ids_for(ref) == ("m0", "m1")
    with pytest.raises(ValueError, match="ambiguous"):
        mapping.model_movement_id_for(ref)


def test_t2_network_mapping_rejects_many_to_one_in_any_table() -> None:
    many_roads = EntityIdMap(
        EntityKind.ROAD,
        (IdBinding("r0", "edge"), IdBinding("r1", "edge")),
        MappingMode.EXPLICIT_MANY_TO_ONE,
    )
    many_lanes = EntityIdMap(
        EntityKind.LANE,
        (IdBinding("l0", "lane"), IdBinding("l1", "lane")),
        MappingMode.EXPLICIT_MANY_TO_ONE,
    )
    ref = TlsMovementRef("tls", 0)
    link = _link("shared")
    many_tls = TlsMovementMap(
        (
            TlsMovementBinding("m0", ref, (link,)),
            TlsMovementBinding("m1", ref, (link,)),
        ),
        MappingMode.EXPLICIT_MANY_TO_ONE,
    )

    for roads, lanes, tls in (
        (many_roads, _lanes(), _movements()),
        (_roads(), many_lanes, _movements()),
        (_roads(), _lanes(), many_tls),
    ):
        with pytest.raises(ValueError, match="three tables"):
            RoadNetworkMapping(roads=roads, lanes=lanes, tls_movements=tls)


def test_network_mapping_rejects_swapped_entity_kinds() -> None:
    with pytest.raises(ValueError, match="ROAD"):
        RoadNetworkMapping(roads=_lanes(), lanes=_lanes(), tls_movements=_movements())

    mapping = RoadNetworkMapping(roads=_roads(), lanes=_lanes(), tls_movements=_movements())
    assert mapping.roads.entity_kind is EntityKind.ROAD
