"""Deterministic topology-aware local supply-loss event generation."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Iterable, Mapping

import numpy as np

from .model import AssignmentRole, PairingContext, SegmentTopology, SupplyLossAssignment

_GENERATOR_NAME = "topology_aware_local_supply_loss"
_GENERATOR_VERSION = "1.0.0"
_SAMPLING_ALGORITHM = "sha256_labelled_53bit_v1"
_MANIFEST_SCHEMA_VERSION = "1.0.0"


def canonical_json(value: object) -> str:
    """Serialize a finite JSON value with a stable, whitespace-free encoding."""

    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def sha256_json(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def verify_manifest_hash(manifest: Mapping[str, object]) -> bool:
    """Verify the self-hash of a manifest returned by :meth:`manifest`."""

    if not isinstance(manifest, Mapping):
        raise TypeError("manifest must be a mapping")
    expected = manifest.get("manifest_sha256")
    if not isinstance(expected, str):
        return False
    payload = dict(manifest)
    del payload["manifest_sha256"]
    return sha256_json(payload) == expected


def _integer(value: int, *, name: str, lower: int, upper: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise TypeError(f"{name} must be an integer")
    value = int(value)
    if value < lower or value > upper:
        raise ValueError(f"{name} must be in [{lower}, {upper}]")
    return value


def _range(
    value: tuple[float, float],
    *,
    name: str,
    lower_bound: float,
    strict_lower: bool,
) -> tuple[float, float]:
    if not isinstance(value, tuple) or len(value) != 2:
        raise TypeError(f"{name} must be a (minimum, maximum) tuple")
    lower, upper = (float(item) for item in value)
    if not np.isfinite(lower) or not np.isfinite(upper):
        raise ValueError(f"{name} bounds must be finite")
    lower_valid = lower > lower_bound if strict_lower else lower >= lower_bound
    if not lower_valid or upper < lower:
        operator = ">" if strict_lower else ">="
        raise ValueError(
            f"{name} must satisfy minimum {operator} {lower_bound} and maximum >= minimum"
        )
    return lower, upper


@dataclass(frozen=True, slots=True)
class LocalSupplyLossDesign:
    """Frozen parameter space and negative-control rules for one generator."""

    onset_range: tuple[float, float]
    impairment_duration_range: tuple[float, float]
    recovery_duration_range: tuple[float, float]
    capacity_loss_fractions: tuple[float, ...]
    corridor_min_segments: int
    corridor_max_segments: int
    eligible_segments: tuple[str, ...] | None = None
    location_control_requires_disjoint: bool = True
    time_control_offsets: tuple[float, ...] = ()
    time_control_requires_nonoverlap: bool = True
    design_id: str = "anonymous_event_design"

    def __post_init__(self) -> None:
        if not isinstance(self.design_id, str) or not self.design_id.strip():
            raise ValueError("design_id must be a non-empty string")
        onset_range = _range(
            self.onset_range,
            name="onset_range",
            lower_bound=0.0,
            strict_lower=False,
        )
        impairment_range = _range(
            self.impairment_duration_range,
            name="impairment_duration_range",
            lower_bound=0.0,
            strict_lower=True,
        )
        recovery_range = _range(
            self.recovery_duration_range,
            name="recovery_duration_range",
            lower_bound=0.0,
            strict_lower=False,
        )

        if not isinstance(self.capacity_loss_fractions, tuple):
            raise TypeError("capacity_loss_fractions must be a tuple")
        losses = tuple(float(item) for item in self.capacity_loss_fractions)
        if not losses:
            raise ValueError("capacity_loss_fractions must not be empty")
        if any(not np.isfinite(item) or item <= 0.0 or item > 1.0 for item in losses):
            raise ValueError("capacity_loss_fractions must contain finite values in (0, 1]")
        if len(set(losses)) != len(losses):
            raise ValueError("capacity_loss_fractions must be unique")
        losses = tuple(sorted(losses))

        minimum = _integer(
            self.corridor_min_segments,
            name="corridor_min_segments",
            lower=1,
            upper=2**31 - 1,
        )
        maximum = _integer(
            self.corridor_max_segments,
            name="corridor_max_segments",
            lower=minimum,
            upper=2**31 - 1,
        )
        if not isinstance(self.location_control_requires_disjoint, bool):
            raise TypeError("location_control_requires_disjoint must be boolean")
        if not isinstance(self.time_control_requires_nonoverlap, bool):
            raise TypeError("time_control_requires_nonoverlap must be boolean")

        eligible: tuple[str, ...] | None
        if self.eligible_segments is None:
            eligible = None
        else:
            if not isinstance(self.eligible_segments, tuple):
                raise TypeError("eligible_segments must be a tuple or None")
            if not self.eligible_segments:
                raise ValueError("eligible_segments must not be empty")
            eligible = tuple(sorted(self.eligible_segments))
            if len(set(eligible)) != len(eligible):
                raise ValueError("eligible_segments must be unique")
            if any(not isinstance(item, str) or not item.strip() for item in eligible):
                raise ValueError("eligible_segments must contain non-empty strings")

        if not isinstance(self.time_control_offsets, tuple):
            raise TypeError("time_control_offsets must be a tuple")
        offsets = tuple(float(item) for item in self.time_control_offsets)
        if any(not np.isfinite(item) or item == 0.0 for item in offsets):
            raise ValueError("time_control_offsets must contain finite non-zero values")
        if len(set(offsets)) != len(offsets):
            raise ValueError("time_control_offsets must be unique")
        offsets = tuple(sorted(offsets))

        object.__setattr__(self, "onset_range", onset_range)
        object.__setattr__(self, "impairment_duration_range", impairment_range)
        object.__setattr__(self, "recovery_duration_range", recovery_range)
        object.__setattr__(self, "capacity_loss_fractions", losses)
        object.__setattr__(self, "corridor_min_segments", minimum)
        object.__setattr__(self, "corridor_max_segments", maximum)
        object.__setattr__(self, "eligible_segments", eligible)
        object.__setattr__(self, "time_control_offsets", offsets)
        object.__setattr__(self, "design_id", self.design_id.strip())

    def as_dict(self) -> dict[str, object]:
        return {
            "design_id": self.design_id,
            "onset_range": list(self.onset_range),
            "impairment_duration_range": list(self.impairment_duration_range),
            "recovery_duration_range": list(self.recovery_duration_range),
            "capacity_loss_fractions": list(self.capacity_loss_fractions),
            "corridor_min_segments": self.corridor_min_segments,
            "corridor_max_segments": self.corridor_max_segments,
            "eligible_segments": (
                None if self.eligible_segments is None else list(self.eligible_segments)
            ),
            "location_control_requires_disjoint": self.location_control_requires_disjoint,
            "time_control_offsets": list(self.time_control_offsets),
            "time_control_requires_nonoverlap": self.time_control_requires_nonoverlap,
        }


class _LabelledHashSampler:
    """Order-independent deterministic draws keyed by semantic labels."""

    def __init__(self, *, seed: int, draw_index: int, namespace: str) -> None:
        self.seed = _integer(seed, name="seed", lower=0, upper=2**64 - 1)
        self.draw_index = _integer(
            draw_index, name="draw_index", lower=0, upper=2**63 - 1
        )
        self.namespace = namespace

    def _digest(self, label: str) -> bytes:
        payload = canonical_json(
            {
                "algorithm": _SAMPLING_ALGORITHM,
                "seed": self.seed,
                "draw_index": self.draw_index,
                "namespace": self.namespace,
                "label": label,
            }
        )
        return hashlib.sha256(payload.encode("utf-8")).digest()

    def fraction(self, label: str) -> float:
        # Use the top 53 bits so every result is represented exactly as a
        # binary64 number in [0, 1), independent of NumPy/global RNG state.
        integer = int.from_bytes(self._digest(label)[:8], byteorder="big") >> 11
        return integer / 2**53

    def choice(self, values: tuple[object, ...], *, label: str) -> object:
        if not values:
            raise ValueError(f"cannot sample empty candidate set for {label}")
        index = min(int(self.fraction(label) * len(values)), len(values) - 1)
        return values[index]

    def uniform(self, bounds: tuple[float, float], *, label: str) -> float:
        lower, upper = bounds
        if lower == upper:
            return lower
        return lower + (upper - lower) * self.fraction(label)


def _role_tuple(roles: Iterable[AssignmentRole]) -> tuple[AssignmentRole, ...]:
    normalized = tuple(roles)
    if any(not isinstance(role, AssignmentRole) for role in normalized):
        raise TypeError("negative_controls must contain AssignmentRole values")
    if AssignmentRole.PRIMARY in normalized:
        raise ValueError("PRIMARY is implicit and cannot be requested as a negative control")
    if len(set(normalized)) != len(normalized):
        raise ValueError("negative_controls must not contain duplicates")
    return tuple(sorted(normalized, key=lambda role: role.value))


@dataclass(frozen=True, slots=True)
class GeneratedEventBundle:
    """Primary event plus matched controls and a self-hashing manifest view."""

    topology: SegmentTopology
    design: LocalSupplyLossDesign
    generator_seed: int
    draw_index: int
    assignments: tuple[SupplyLossAssignment, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.topology, SegmentTopology):
            raise TypeError("topology must be a SegmentTopology")
        if not isinstance(self.design, LocalSupplyLossDesign):
            raise TypeError("design must be a LocalSupplyLossDesign")
        object.__setattr__(
            self,
            "generator_seed",
            _integer(self.generator_seed, name="generator_seed", lower=0, upper=2**64 - 1),
        )
        object.__setattr__(
            self,
            "draw_index",
            _integer(self.draw_index, name="draw_index", lower=0, upper=2**63 - 1),
        )
        if not isinstance(self.assignments, tuple) or not self.assignments:
            raise ValueError("assignments must be a non-empty tuple")
        self.assert_pairing_invariants()

    @property
    def primary(self) -> SupplyLossAssignment:
        return next(item for item in self.assignments if item.role is AssignmentRole.PRIMARY)

    @property
    def controls(self) -> tuple[SupplyLossAssignment, ...]:
        return tuple(item for item in self.assignments if item.role is not AssignmentRole.PRIMARY)

    def control(self, role: AssignmentRole) -> SupplyLossAssignment:
        if role is AssignmentRole.PRIMARY:
            raise ValueError("use .primary for the primary assignment")
        for assignment in self.controls:
            if assignment.role is role:
                return assignment
        raise KeyError(f"bundle has no {role.value} control")

    def assert_pairing_invariants(self) -> None:
        roles = [item.role for item in self.assignments]
        if roles.count(AssignmentRole.PRIMARY) != 1:
            raise ValueError("bundle must contain exactly one primary assignment")
        if len(set(roles)) != len(roles):
            raise ValueError("bundle may contain at most one assignment per role")
        if len({item.assignment_id for item in self.assignments}) != len(self.assignments):
            raise ValueError("assignment_id values must be unique")
        primary = next(item for item in self.assignments if item.role is AssignmentRole.PRIMARY)
        if any(item.pair_id != primary.pair_id for item in self.assignments):
            raise ValueError("all assignments must share pair_id")
        if any(item.pairing_context != primary.pairing_context for item in self.assignments):
            raise ValueError("all assignments must share the complete pairing context")
        for assignment in self.assignments:
            if not self.topology.is_connected_corridor(assignment.corridor):
                raise ValueError("every assigned corridor must be a connected topology path")
            if assignment.capacity_loss_fraction != primary.capacity_loss_fraction:
                raise ValueError("all controls must preserve the planned loss fraction")

            if assignment.role is AssignmentRole.NO_EVENT:
                if assignment.corridor != primary.corridor:
                    raise ValueError("no-event control must preserve latent corridor")
                if (
                    assignment.onset,
                    assignment.impairment_end,
                    assignment.recovery_end,
                ) != (primary.onset, primary.impairment_end, primary.recovery_end):
                    raise ValueError("no-event control must preserve latent event timing")
            elif assignment.role is AssignmentRole.LOCATION_PERMUTATION:
                if assignment.corridor == primary.corridor:
                    raise ValueError("location control must move the corridor")
                if len(assignment.corridor) != len(primary.corridor):
                    raise ValueError("location control must preserve corridor length")
                if self.design.location_control_requires_disjoint and set(
                    assignment.corridor
                ).intersection(primary.corridor):
                    raise ValueError("location control corridor must be disjoint")
                if (
                    assignment.onset,
                    assignment.impairment_end,
                    assignment.recovery_end,
                ) != (primary.onset, primary.impairment_end, primary.recovery_end):
                    raise ValueError("location control must preserve timing")
            elif assignment.role is AssignmentRole.TIME_PERMUTATION:
                if assignment.corridor != primary.corridor:
                    raise ValueError("time control must preserve the corridor")
                if assignment.onset == primary.onset:
                    raise ValueError("time control must shift onset")
                scale = max(
                    1.0,
                    abs(primary.onset),
                    abs(primary.recovery_end),
                    abs(assignment.onset),
                    abs(assignment.recovery_end),
                )
                tolerance = 8.0 * np.finfo(np.float64).eps * scale
                if not np.isclose(
                    assignment.impairment_duration,
                    primary.impairment_duration,
                    rtol=0.0,
                    atol=tolerance,
                ):
                    raise ValueError("time control must preserve impairment duration")
                if not np.isclose(
                    assignment.recovery_duration,
                    primary.recovery_duration,
                    rtol=0.0,
                    atol=tolerance,
                ):
                    raise ValueError("time control must preserve recovery duration")
                if self.design.time_control_requires_nonoverlap:
                    overlaps = not (
                        assignment.recovery_end <= primary.onset
                        or assignment.onset >= primary.recovery_end
                    )
                    if overlaps:
                        raise ValueError(
                            "time control interval must not overlap the primary interval"
                        )

    def _manifest_without_hash(self) -> dict[str, object]:
        context = self.primary.pairing_context.as_dict()
        return {
            "schema_version": _MANIFEST_SCHEMA_VERSION,
            "purpose": "development_software_verification_input",
            "scientific_evidence": False,
            "generator": {
                "name": _GENERATOR_NAME,
                "version": _GENERATOR_VERSION,
                "sampling_algorithm": _SAMPLING_ALGORITHM,
                "seed": self.generator_seed,
                "draw_index": self.draw_index,
            },
            "topology": {
                "topology_id": self.topology.topology_id,
                "sha256": sha256_json(self.topology.as_dict()),
            },
            "design": {
                "design_id": self.design.design_id,
                "sha256": sha256_json(self.design.as_dict()),
            },
            "pairing": {
                "pair_id": self.primary.pair_id,
                "shared_fields": [
                    "demand_scenario_id",
                    "initial_state_id",
                    "control_context_id",
                    "behavior_version",
                    "simulation_seed",
                ],
                "context": context,
                "context_sha256": sha256_json(context),
                "invariants_verified": True,
            },
            "assignments": [item.as_dict() for item in self.assignments],
        }

    def manifest(self) -> dict[str, object]:
        payload = self._manifest_without_hash()
        payload["manifest_sha256"] = sha256_json(payload)
        return payload

    @property
    def manifest_sha256(self) -> str:
        return str(self.manifest()["manifest_sha256"])


@dataclass(frozen=True, slots=True)
class LocalSupplyLossGenerator:
    """Generate deterministic, matched local supply-loss assignments."""

    topology: SegmentTopology
    design: LocalSupplyLossDesign

    def __post_init__(self) -> None:
        if not isinstance(self.topology, SegmentTopology):
            raise TypeError("topology must be a SegmentTopology")
        if not isinstance(self.design, LocalSupplyLossDesign):
            raise TypeError("design must be a LocalSupplyLossDesign")
        if self.design.corridor_max_segments > len(self.topology.segment_ids):
            raise ValueError("corridor_max_segments exceeds topology size")
        # Validate topology/design compatibility immediately rather than fail
        # after a seed has been assigned to a run.
        corridors = self._corridors()
        if not corridors:
            raise ValueError("topology/design combination has no eligible connected corridors")

    def _corridors(self) -> tuple[tuple[str, ...], ...]:
        return self.topology.enumerate_corridors(
            min_segments=self.design.corridor_min_segments,
            max_segments=self.design.corridor_max_segments,
            eligible_segments=self.design.eligible_segments,
        )

    def generate(
        self,
        *,
        seed: int,
        pairing_context: PairingContext,
        draw_index: int = 0,
        negative_controls: Iterable[AssignmentRole] = (AssignmentRole.NO_EVENT,),
    ) -> GeneratedEventBundle:
        """Generate one primary event and requested matched controls.

        ``seed`` controls event-design draws.  ``simulation_seed`` lives in the
        shared pairing context and must be passed unchanged to every paired
        simulation.  No module-level or NumPy random state is read or mutated.
        """

        if not isinstance(pairing_context, PairingContext):
            raise TypeError("pairing_context must be a PairingContext")
        roles = _role_tuple(negative_controls)
        topology_hash = sha256_json(self.topology.as_dict())
        design_hash = sha256_json(self.design.as_dict())
        namespace = f"{topology_hash}:{design_hash}"
        sampler = _LabelledHashSampler(seed=seed, draw_index=draw_index, namespace=namespace)

        corridors = self._corridors()
        corridor = sampler.choice(corridors, label="primary_corridor")
        assert isinstance(corridor, tuple)
        loss = sampler.choice(
            self.design.capacity_loss_fractions, label="capacity_loss_fraction"
        )
        assert isinstance(loss, float)
        onset = sampler.uniform(self.design.onset_range, label="onset")
        impairment_duration = sampler.uniform(
            self.design.impairment_duration_range, label="impairment_duration"
        )
        recovery_duration = sampler.uniform(
            self.design.recovery_duration_range, label="recovery_duration"
        )
        impairment_end = onset + impairment_duration
        recovery_end = impairment_end + recovery_duration

        pair_payload = {
            "generator": _GENERATOR_NAME,
            "version": _GENERATOR_VERSION,
            "seed": sampler.seed,
            "draw_index": sampler.draw_index,
            "topology_sha256": topology_hash,
            "design_sha256": design_hash,
            "pairing_context": pairing_context.as_dict(),
        }
        pair_id = f"pair-{sha256_json(pair_payload)[:20]}"

        def assignment(
            *,
            role: AssignmentRole,
            selected_corridor: tuple[str, ...],
            selected_onset: float,
        ) -> SupplyLossAssignment:
            end = selected_onset + impairment_duration
            recovered = end + recovery_duration
            return SupplyLossAssignment(
                assignment_id=f"{pair_id}:{role.value}",
                pair_id=pair_id,
                role=role,
                corridor=selected_corridor,
                capacity_loss_fraction=loss,
                onset=selected_onset,
                impairment_end=end,
                recovery_end=recovered,
                pairing_context=pairing_context,
            )

        generated: list[SupplyLossAssignment] = [
            SupplyLossAssignment(
                assignment_id=f"{pair_id}:{AssignmentRole.PRIMARY.value}",
                pair_id=pair_id,
                role=AssignmentRole.PRIMARY,
                corridor=corridor,
                capacity_loss_fraction=loss,
                onset=onset,
                impairment_end=impairment_end,
                recovery_end=recovery_end,
                pairing_context=pairing_context,
            )
        ]

        for role in roles:
            if role is AssignmentRole.NO_EVENT:
                generated.append(
                    assignment(
                        role=role,
                        selected_corridor=corridor,
                        selected_onset=onset,
                    )
                )
            elif role is AssignmentRole.LOCATION_PERMUTATION:
                alternatives = tuple(
                    candidate
                    for candidate in corridors
                    if candidate != corridor
                    and len(candidate) == len(corridor)
                    and (
                        not self.design.location_control_requires_disjoint
                        or not set(candidate).intersection(corridor)
                    )
                )
                if not alternatives:
                    raise ValueError(
                        "requested location control has no eligible alternative corridor"
                    )
                alternate = sampler.choice(alternatives, label="location_control_corridor")
                assert isinstance(alternate, tuple)
                generated.append(
                    assignment(
                        role=role,
                        selected_corridor=alternate,
                        selected_onset=onset,
                    )
                )
            elif role is AssignmentRole.TIME_PERMUTATION:
                valid_offsets = tuple(
                    offset
                    for offset in self.design.time_control_offsets
                    if onset + offset >= 0.0
                    and (
                        not self.design.time_control_requires_nonoverlap
                        or onset + offset >= recovery_end
                        or recovery_end + offset <= onset
                    )
                )
                if not valid_offsets:
                    raise ValueError("requested time control has no valid registered offset")
                offset = sampler.choice(valid_offsets, label="time_control_offset")
                assert isinstance(offset, float)
                generated.append(
                    assignment(
                        role=role,
                        selected_corridor=corridor,
                        selected_onset=onset + offset,
                    )
                )
            else:  # pragma: no cover - Enum exhaustiveness guard
                raise AssertionError(f"unsupported role: {role}")

        generated.sort(key=lambda item: (item.role is not AssignmentRole.PRIMARY, item.role.value))
        return GeneratedEventBundle(
            topology=self.topology,
            design=self.design,
            generator_seed=sampler.seed,
            draw_index=sampler.draw_index,
            assignments=tuple(generated),
        )
