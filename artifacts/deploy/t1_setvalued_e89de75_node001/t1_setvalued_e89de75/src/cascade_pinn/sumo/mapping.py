"""Fail-closed road, lane, and traffic-signal movement identifier mappings."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .model import _identifier, _identifier_tuple, _strict_nonnegative_int


class MappingMode(str, Enum):
    """Allowed mapping cardinality from study ids to SUMO targets."""

    BIJECTIVE = "bijective"
    EXPLICIT_MANY_TO_ONE = "explicit_many_to_one"


class EntityKind(str, Enum):
    ROAD = "road"
    LANE = "lane"


@dataclass(frozen=True, slots=True)
class IdBinding:
    """One study-id to SUMO-id binding."""

    model_id: str
    sumo_id: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "model_id", _identifier(self.model_id, name="model_id"))
        object.__setattr__(self, "sumo_id", _identifier(self.sumo_id, name="sumo_id"))


def _rebuild_id_binding(value: object) -> IdBinding:
    if type(value) is not IdBinding:
        raise TypeError("every binding must be an exact IdBinding")
    try:
        return IdBinding(model_id=value.model_id, sumo_id=value.sumo_id)
    except AttributeError as exc:
        raise ValueError("malformed IdBinding") from exc


@dataclass(frozen=True, slots=True)
class EntityIdMap:
    """A complete declared mapping for either roads or lanes."""

    entity_kind: EntityKind
    bindings: tuple[IdBinding, ...]
    mode: MappingMode = MappingMode.BIJECTIVE

    def __post_init__(self) -> None:
        if type(self.entity_kind) is not EntityKind:
            raise TypeError("entity_kind must be an exact EntityKind")
        if type(self.mode) is not MappingMode:
            raise TypeError("mode must be an exact MappingMode")
        if not isinstance(self.bindings, tuple):
            raise TypeError("bindings must be a tuple")
        if not self.bindings:
            raise ValueError("bindings must not be empty")
        rebuilt = tuple(_rebuild_id_binding(binding) for binding in self.bindings)
        normalized = tuple(sorted(rebuilt, key=lambda item: item.model_id))
        model_ids = tuple(binding.model_id for binding in normalized)
        sumo_ids = tuple(binding.sumo_id for binding in normalized)
        if len(set(model_ids)) != len(model_ids):
            raise ValueError("model ids must be unique")
        if self.mode is MappingMode.BIJECTIVE and len(set(sumo_ids)) != len(sumo_ids):
            raise ValueError(
                "SUMO ids must be unique in BIJECTIVE mode; select "
                "EXPLICIT_MANY_TO_ONE to allow shared targets"
            )
        object.__setattr__(self, "bindings", normalized)

    @property
    def model_ids(self) -> tuple[str, ...]:
        return tuple(binding.model_id for binding in self.bindings)

    @property
    def sumo_ids(self) -> tuple[str, ...]:
        return tuple(sorted({binding.sumo_id for binding in self.bindings}))

    def sumo_id_for(self, model_id: str) -> str:
        key = _identifier(model_id, name="model_id")
        for binding in self.bindings:
            if binding.model_id == key:
                return binding.sumo_id
        raise KeyError(f"unmapped {self.entity_kind.value} model id: {key}")

    def model_ids_for(self, sumo_id: str) -> tuple[str, ...]:
        key = _identifier(sumo_id, name="sumo_id")
        result = tuple(
            binding.model_id for binding in self.bindings if binding.sumo_id == key
        )
        if not result:
            raise KeyError(f"unmapped {self.entity_kind.value} SUMO id: {key}")
        return result

    def model_id_for(self, sumo_id: str) -> str:
        result = self.model_ids_for(sumo_id)
        if len(result) != 1:
            raise ValueError(
                f"ambiguous reverse mapping for {self.entity_kind.value} SUMO id: {sumo_id}"
            )
        return result[0]

    def assert_complete(
        self,
        *,
        expected_bindings: tuple[IdBinding, ...],
        observed_sumo_ids: tuple[str, ...],
    ) -> None:
        expected = EntityIdMap(
            entity_kind=self.entity_kind,
            bindings=expected_bindings,
            mode=self.mode,
        )
        observed = _identifier_tuple(
            observed_sumo_ids,
            name="observed_sumo_ids",
            allow_empty=False,
        )
        if expected.bindings != self.bindings:
            raise ValueError(
                f"declared {self.entity_kind.value} bindings do not exactly match "
                "expected model_id-to-SUMO-id pairs"
            )
        if observed != self.sumo_ids:
            raise ValueError(
                f"declared {self.entity_kind.value} SUMO ids do not exactly match observations"
            )


@dataclass(frozen=True, slots=True, order=True)
class TlsMovementRef:
    """Identity of one SUMO traffic-light signal group."""

    tls_id: str
    link_index: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "tls_id", _identifier(self.tls_id, name="tls_id"))
        object.__setattr__(
            self,
            "link_index",
            _strict_nonnegative_int(self.link_index, name="link_index"),
        )


def _rebuild_movement_ref(value: object) -> TlsMovementRef:
    if type(value) is not TlsMovementRef:
        raise TypeError("sumo_ref must be an exact TlsMovementRef")
    try:
        return TlsMovementRef(tls_id=value.tls_id, link_index=value.link_index)
    except AttributeError as exc:
        raise ValueError("malformed TlsMovementRef") from exc


@dataclass(frozen=True, slots=True, order=True)
class ControlledLink:
    """Exact SUMO ``(from_lane, to_lane, via_lane)`` controlled-link triple."""

    from_lane: str
    to_lane: str
    via_lane: str

    def __post_init__(self) -> None:
        for field_name in ("from_lane", "to_lane", "via_lane"):
            object.__setattr__(
                self,
                field_name,
                _identifier(getattr(self, field_name), name=field_name),
            )


def _rebuild_controlled_link(value: object) -> ControlledLink:
    if type(value) is not ControlledLink:
        raise TypeError("controlled links must be exact ControlledLink objects")
    try:
        return ControlledLink(
            from_lane=value.from_lane,
            to_lane=value.to_lane,
            via_lane=value.via_lane,
        )
    except AttributeError as exc:
        raise ValueError("malformed ControlledLink") from exc


def _controlled_links(values: object, *, name: str) -> tuple[ControlledLink, ...]:
    if not isinstance(values, tuple):
        raise TypeError(f"{name} must be a tuple")
    if not values:
        raise ValueError(f"{name} must not be empty")
    rebuilt = tuple(_rebuild_controlled_link(value) for value in values)
    if len(set(rebuilt)) != len(rebuilt):
        raise ValueError(f"{name} must not contain duplicate triples")
    return tuple(sorted(rebuilt))


@dataclass(frozen=True, slots=True)
class TlsControlledLinkGroup:
    """Runtime controlled-link group observed for one TLS link index."""

    sumo_ref: TlsMovementRef
    controlled_links: tuple[ControlledLink, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "sumo_ref", _rebuild_movement_ref(self.sumo_ref))
        object.__setattr__(
            self,
            "controlled_links",
            _controlled_links(self.controlled_links, name="controlled_links"),
        )


@dataclass(frozen=True, slots=True)
class TlsMovementBinding:
    """One model movement bound to a full SUMO controlled-link group."""

    model_movement_id: str
    sumo_ref: TlsMovementRef
    controlled_links: tuple[ControlledLink, ...]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "model_movement_id",
            _identifier(self.model_movement_id, name="model_movement_id"),
        )
        object.__setattr__(self, "sumo_ref", _rebuild_movement_ref(self.sumo_ref))
        object.__setattr__(
            self,
            "controlled_links",
            _controlled_links(self.controlled_links, name="controlled_links"),
        )

    @property
    def controlled_link_group(self) -> TlsControlledLinkGroup:
        return TlsControlledLinkGroup(self.sumo_ref, self.controlled_links)


def _rebuild_movement_binding(value: object) -> TlsMovementBinding:
    if type(value) is not TlsMovementBinding:
        raise TypeError("every binding must be an exact TlsMovementBinding")
    try:
        return TlsMovementBinding(
            model_movement_id=value.model_movement_id,
            sumo_ref=value.sumo_ref,
            controlled_links=value.controlled_links,
        )
    except AttributeError as exc:
        raise ValueError("malformed TlsMovementBinding") from exc


def _rebuild_controlled_link_group(value: object) -> TlsControlledLinkGroup:
    if type(value) is not TlsControlledLinkGroup:
        raise TypeError("runtime groups must be exact TlsControlledLinkGroup objects")
    try:
        return TlsControlledLinkGroup(
            sumo_ref=value.sumo_ref,
            controlled_links=value.controlled_links,
        )
    except AttributeError as exc:
        raise ValueError("malformed TlsControlledLinkGroup") from exc


@dataclass(frozen=True, slots=True)
class TlsMovementMap:
    bindings: tuple[TlsMovementBinding, ...]
    mode: MappingMode = MappingMode.BIJECTIVE

    def __post_init__(self) -> None:
        if type(self.mode) is not MappingMode:
            raise TypeError("mode must be an exact MappingMode")
        if not isinstance(self.bindings, tuple):
            raise TypeError("bindings must be a tuple")
        if not self.bindings:
            raise ValueError("bindings must not be empty")
        rebuilt = tuple(_rebuild_movement_binding(binding) for binding in self.bindings)
        normalized = tuple(sorted(rebuilt, key=lambda item: item.model_movement_id))
        model_ids = tuple(binding.model_movement_id for binding in normalized)
        if len(set(model_ids)) != len(model_ids):
            raise ValueError("model movement ids must be unique")

        groups_by_ref: dict[TlsMovementRef, tuple[ControlledLink, ...]] = {}
        for binding in normalized:
            previous = groups_by_ref.get(binding.sumo_ref)
            if previous is not None and previous != binding.controlled_links:
                raise ValueError("one SUMO TLS reference has contradictory controlled-link groups")
            groups_by_ref[binding.sumo_ref] = binding.controlled_links

        if self.mode is MappingMode.BIJECTIVE:
            if len(groups_by_ref) != len(normalized):
                raise ValueError("SUMO TLS references must be unique in BIJECTIVE mode")
            if any(len(binding.controlled_links) != 1 for binding in normalized):
                raise ValueError(
                    "BIJECTIVE T2 mode requires exactly one controlled link per signal group"
                )
            triples = tuple(binding.controlled_links[0] for binding in normalized)
            if len(set(triples)) != len(triples):
                raise ValueError("controlled-link triples must be unique in BIJECTIVE mode")
        object.__setattr__(self, "bindings", normalized)

    @property
    def model_movement_ids(self) -> tuple[str, ...]:
        return tuple(binding.model_movement_id for binding in self.bindings)

    @property
    def sumo_refs(self) -> tuple[TlsMovementRef, ...]:
        return tuple(sorted({binding.sumo_ref for binding in self.bindings}))

    @property
    def controlled_link_groups(self) -> tuple[TlsControlledLinkGroup, ...]:
        by_ref: dict[TlsMovementRef, tuple[ControlledLink, ...]] = {}
        for binding in self.bindings:
            by_ref[binding.sumo_ref] = binding.controlled_links
        return tuple(
            TlsControlledLinkGroup(ref, by_ref[ref]) for ref in sorted(by_ref)
        )

    def sumo_ref_for(self, model_movement_id: str) -> TlsMovementRef:
        key = _identifier(model_movement_id, name="model_movement_id")
        for binding in self.bindings:
            if binding.model_movement_id == key:
                return binding.sumo_ref
        raise KeyError(f"unmapped model movement id: {key}")

    def model_movement_ids_for(self, sumo_ref: TlsMovementRef) -> tuple[str, ...]:
        key = _rebuild_movement_ref(sumo_ref)
        result = tuple(
            binding.model_movement_id
            for binding in self.bindings
            if binding.sumo_ref == key
        )
        if not result:
            raise KeyError(
                f"unmapped SUMO TLS movement reference: {key.tls_id}[{key.link_index}]"
            )
        return result

    def model_movement_id_for(self, sumo_ref: TlsMovementRef) -> str:
        key = _rebuild_movement_ref(sumo_ref)
        result = self.model_movement_ids_for(key)
        if len(result) != 1:
            raise ValueError(
                "ambiguous reverse mapping for SUMO TLS movement reference: "
                f"{key.tls_id}[{key.link_index}]"
            )
        return result[0]

    def assert_complete(
        self,
        *,
        expected_bindings: tuple[TlsMovementBinding, ...],
        observed_controlled_link_groups: tuple[TlsControlledLinkGroup, ...],
    ) -> None:
        expected = TlsMovementMap(bindings=expected_bindings, mode=self.mode)
        if expected.bindings != self.bindings:
            raise ValueError(
                "declared TLS bindings do not exactly match expected model-to-reference "
                "and controlled-link triples"
            )
        if not isinstance(observed_controlled_link_groups, tuple):
            raise TypeError("observed_controlled_link_groups must be a tuple")
        rebuilt = tuple(
            _rebuild_controlled_link_group(group)
            for group in observed_controlled_link_groups
        )
        refs = tuple(group.sumo_ref for group in rebuilt)
        if len(set(refs)) != len(refs):
            raise ValueError("runtime controlled-link groups must have unique TLS references")
        if self.mode is MappingMode.BIJECTIVE and any(
            len(group.controlled_links) != 1 for group in rebuilt
        ):
            raise ValueError(
                "BIJECTIVE T2 runtime observation has a signal group with multiple links"
            )
        observed = tuple(sorted(rebuilt, key=lambda group: group.sumo_ref))
        if observed != self.controlled_link_groups:
            raise ValueError(
                "runtime controlled-link groups are missing, exchanged, or have lane/via drift"
            )


def _rebuild_entity_map(value: object, *, name: str) -> EntityIdMap:
    if type(value) is not EntityIdMap:
        raise TypeError(f"{name} must be an exact EntityIdMap")
    try:
        return EntityIdMap(value.entity_kind, value.bindings, value.mode)
    except AttributeError as exc:
        raise ValueError(f"malformed {name} EntityIdMap") from exc


def _rebuild_tls_map(value: object) -> TlsMovementMap:
    if type(value) is not TlsMovementMap:
        raise TypeError("tls_movements must be an exact TlsMovementMap")
    try:
        return TlsMovementMap(value.bindings, value.mode)
    except AttributeError as exc:
        raise ValueError("malformed TlsMovementMap") from exc


@dataclass(frozen=True, slots=True)
class RoadNetworkMapping:
    """Frozen bijective bindings required before a T2 road-network run."""

    roads: EntityIdMap
    lanes: EntityIdMap
    tls_movements: TlsMovementMap

    def __post_init__(self) -> None:
        roads = _rebuild_entity_map(self.roads, name="roads")
        lanes = _rebuild_entity_map(self.lanes, name="lanes")
        tls_movements = _rebuild_tls_map(self.tls_movements)
        if roads.entity_kind is not EntityKind.ROAD:
            raise ValueError("roads must have entity_kind ROAD")
        if lanes.entity_kind is not EntityKind.LANE:
            raise ValueError("lanes must have entity_kind LANE")
        if any(
            mode is not MappingMode.BIJECTIVE
            for mode in (roads.mode, lanes.mode, tls_movements.mode)
        ):
            raise ValueError("T2 RoadNetworkMapping requires all three tables to be BIJECTIVE")
        object.__setattr__(self, "roads", roads)
        object.__setattr__(self, "lanes", lanes)
        object.__setattr__(self, "tls_movements", tls_movements)
