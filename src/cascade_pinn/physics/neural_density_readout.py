"""Small independent arithmetic for one known-supply neural forward case.

Actual reference and model evidence is read on a server only. The dedicated
JSON reader stops after the first event object; a chunk may pre-read later
bytes, but subsequent events and evaluation labels are never decoded.
"""
from __future__ import annotations

from fractions import Fraction as Q
import json
import math
from pathlib import Path

import numpy as np

from ..observations.finite_supply_measurement import causal_count
from .fundamental_diagram import TriangularFundamentalDiagram
from .neural_density_weak_form import (
    interior_kruzkov_entropy_integral as independent_entropy_integral,
)
from .point_capacity_interface import solve_point_capacity_riemann

PREFIX_LIMIT_BYTES = 16 * 1024 * 1024


def load_first_training_reference(path: str | Path) -> dict:
    """Read only the metadata prefix and complete first ``TRAIN_00`` object.

    This is for the existing dataset-readout top-level object, not a general
    streaming JSON interface. Later file bytes need not form valid JSON for
    this bounded selector, whose job is not to revalidate the old dataset.
    """
    decoder, buffer, position, consumed = json.JSONDecoder(), "", 0, 0
    with Path(path).open("r", encoding="utf-8") as stream:
        def fill():
            nonlocal buffer, consumed
            chunk = stream.read(4096)
            if not chunk:
                raise ValueError("first training event is incomplete or absent")
            consumed += len(chunk.encode("utf-8"))
            if consumed > PREFIX_LIMIT_BYTES:
                raise ValueError("first training event exceeds the 16 MiB prefix budget")
            buffer += chunk

        def next_character():
            nonlocal position
            while True:
                if position == len(buffer):
                    fill()
                if buffer[position] not in " \t\r\n":
                    return buffer[position]
                position += 1

        def expect(character):
            nonlocal position
            if next_character() != character:
                raise ValueError("unexpected dataset metadata structure before first event")
            position += 1

        def value():
            nonlocal position
            next_character()
            while True:
                try:
                    result, end = decoder.raw_decode(buffer, position)
                except json.JSONDecodeError:
                    fill()
                    continue
                # A numeric metadata token can end exactly at a chunk edge.
                # Objects and strings are already self-delimited.
                if end == len(buffer) and not isinstance(result, (dict, list, str)):
                    fill()
                    continue
                position = end
                return result

        expect("{")
        while True:
            key = value()
            if not isinstance(key, str):
                raise ValueError("dataset metadata key must be a string")
            expect(":")
            if key == "events":
                expect("[")
                event = value()
                if (not isinstance(event, dict) or event.get("candidate_id") != "TRAIN_00"
                        or event.get("role") != "train"
                        or event.get("status") != "SERIAL_BOUNDARIES_CLOSED"):
                    raise ValueError("first dataset event must be the completed TRAIN_00 reference")
                return event
            value()
            if next_character() == "}":
                raise ValueError("dataset metadata has no events array")
            expect(",")


def exact_cell_mean_density(reference, segment_index, time_s, left_m, right_m, base_design) -> float:
    """Project recorded rational F/G curves; never generate reference traffic."""
    left, right = Q(str(left_m)), Q(str(right_m))
    if left >= right:
        raise ValueError("reference cell must have positive physical width")
    count_left = causal_count(reference, segment_index, time_s, left, base_design)
    count_right = causal_count(reference, segment_index, time_s, right, base_design)
    return float((count_left - count_right) / (right - left))


def independent_mass_residual(*, start_density, end_density, space_weights,
                              left_flux, right_flux, time_weights) -> float:
    """Independent vehicle balance: inventory change plus integrated net outflow."""
    initial, final, dx = map(lambda a: np.asarray(a, dtype=float),
                             (start_density, end_density, space_weights))
    incoming, outgoing, dt = map(lambda a: np.asarray(a, dtype=float),
                                 (left_flux, right_flux, time_weights))
    if (initial.size == 0 or incoming.size == 0
            or initial.shape != final.shape or initial.shape != dx.shape
            or incoming.shape != outgoing.shape or incoming.shape != dt.shape
            or not all(np.all(np.isfinite(a)) for a in (initial, final, dx, incoming, outgoing, dt))
            or np.any(dx < 0) or np.any(dt < 0)
            or not np.any(dx > 0) or not np.any(dt > 0)):
        raise ValueError("finite face samples and positive physical quadrature measures must match")
    return (math.fsum(map(float, ((final - initial) * dx).flat))
            + math.fsum(map(float, ((outgoing - incoming) * dt).flat)))


def interface_trace_readout(fd: TriangularFundamentalDiagram, left_density: float,
                            right_density: float, capacity: float) -> dict:
    """Report signed flux and canonical-germ defects, without a fitted tolerance."""
    solution = solve_point_capacity_riemann(fd, left_density, right_density, capacity)
    return {
        "shared_flux_veh_per_s": solution.flux,
        "canonical_left_density_veh_per_m": solution.left_trace,
        "canonical_right_density_veh_per_m": solution.right_trace,
        "left_flux_residual_veh_per_s": float(fd.flux(left_density)) - solution.flux,
        "right_flux_residual_veh_per_s": float(fd.flux(right_density)) - solution.flux,
        "left_germ_density_residual_veh_per_m": float(left_density) - solution.left_trace,
        "right_germ_density_residual_veh_per_m": float(right_density) - solution.right_trace,
        "point_constraint_active": solution.point_constraint_active,
    }


def external_trace_readout(fd: TriangularFundamentalDiagram, density: float,
                           boundary: str, demand_or_supply: float) -> dict:
    """Use a free source ghost or empty sink ghost and retain only the road trace."""
    capacity = float(demand_or_supply)
    if not math.isfinite(capacity) or not 0 <= capacity <= fd.capacity:
        raise ValueError("external demand/supply must lie within the unchanged FD capacity")
    if boundary == "SOURCE":
        result = interface_trace_readout(fd, capacity / fd.free_flow_speed, density, capacity)
        side = "right"
    elif boundary == "SINK":
        result = interface_trace_readout(fd, density, 0.0, capacity)
        side = "left"
    else:
        raise ValueError("external boundary must be SOURCE or SINK")
    return {"shared_flux_veh_per_s": result["shared_flux_veh_per_s"],
            "canonical_density_veh_per_m": result[f"canonical_{side}_density_veh_per_m"],
            "flux_residual_veh_per_s": result[f"{side}_flux_residual_veh_per_s"],
            "germ_density_residual_veh_per_m": result[f"{side}_germ_density_residual_veh_per_m"]}
