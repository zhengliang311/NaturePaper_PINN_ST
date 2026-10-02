"""Exact source-field domains attached to existing single-link evidence.

Constant-rate source pieces are represented by semialgebraic sets in the two
retarded coordinates. These candidate sets need not be nonempty. Their number
is not a count of waves, and per-characteristic termination is not constructed.
Previously certified gradient bands, equality patches and finite contacts are
only bound to their original source indices; they are not recalculated.
"""

from __future__ import annotations

from fractions import Fraction as Q
from time import monotonic

from .continuous_signal_link import (
    Curve, EventBudget, Polynomial, Segment, Time, TriangularLink,
    UnclosedReference, affine_time, time_record,
)
from .continuous_interface_geometry import _compare, _endpoint


def _maximum(first: Time, second: Time) -> Time:
    return first if _compare(first, second) >= 0 else second


def _minimum(first: Time, second: Time) -> Time:
    return first if _compare(first, second) <= 0 else second


def _interval(lo: Time, hi: Time, width: Q) -> dict:
    return {"start_s": time_record(lo, width), "end_s": time_record(hi, width),
            "lower_inclusive": True, "upper_inclusive": False}


def _physical_domain(link: TriangularLink, horizon: Q) -> dict:
    v, w, tb = link.free_speed_mps, link.backward_speed_mps, link.backward_time
    alpha, beta, scale = v / (v + w), w / (v + w), v * w / (v + w)
    return {"tau_nonnegative": True, "eta_nonnegative": True,
            "strict_space": True, "space_m": ["0", str(link.length_m)],
            "time_s": ["0", str(horizon)],
            "time_lower_inclusive": False, "time_upper_inclusive": True,
            "time_coefficients": list(map(str, (beta * tb, alpha, beta))),
            "space_coefficients": list(map(str, (scale * tb, -scale, scale)))}


def _physical_pair_possible(f: Segment, g: Segment, link: TriangularLink,
                            horizon: Q) -> bool:
    """Decide rectangle/strict physical-strip intersection without sampling.

    The coordinatewise least point in the closed strip minimizes time because
    both time coefficients are positive. If it lies below the horizon, a small
    inward displacement realizes the strict strip. At the horizon the least
    point itself must already be strictly interior. No sum of unrelated surds
    is constructed: each time comparison has one surd on each side.
    """
    tau = _maximum(f.start, affine_time(g.start, offset=-link.free_time))
    eta = _maximum(g.start, affine_time(f.start, offset=-link.backward_time))
    if _compare(tau, f.end) >= 0 or _compare(eta, g.end) >= 0:
        return False
    v, w = link.free_speed_mps, link.backward_speed_mps
    alpha, beta = v / (v + w), w / (v + w)
    order = _compare(affine_time(tau, alpha),
                     affine_time(eta, -beta, horizon - beta * link.backward_time))
    if order:
        return order < 0
    return (_compare(tau, affine_time(eta, offset=link.backward_time)) < 0
            and _compare(eta, affine_time(tau, offset=link.free_time)) < 0)


def _source_directory(result: dict, entering: Curve, exiting: Curve,
                      gradient: dict, link: TriangularLink,
                      width: Q, budget: EventBudget) -> dict:
    gradient_owners = {}
    for family in gradient["families"]:
        budget.consume()
        key = (family["source"], family["source_segment_index"])
        if key in gradient_owners:
            raise UnclosedReference("duplicate original source index in existing gradient families")
        gradient_owners[key] = family
    owners = {}
    for source, curve in (("F", entering), ("G", exiting)):
        for index, segment in enumerate(curve.segments):
            budget.consume()
            key = (source, index)
            interval = _interval(segment.start, segment.end, width)
            if segment.polynomial.c2:
                family = gradient_owners.pop(key, None)
                if family is None:
                    raise UnclosedReference("quadratic source index is absent from existing gradient families")
                old_domain = family["source_interval"]
                if (family["cumulative_coefficients"] != segment.polynomial.record()
                        or _compare(_endpoint(old_domain["start_s"]), segment.start)
                        or _compare(_endpoint(old_domain["end_s"]), segment.end)):
                    raise UnclosedReference("existing gradient owner does not bind the original source piece")
                owner = {"kind": "gradient", "family_id": family["family_id"]}
            else:
                if key in gradient_owners:
                    raise UnclosedReference("constant source index is incorrectly owned by a gradient family")
                budget.consume()
                owner = {"kind": "constant", "family_id": len(result["constant_families"])}
                rate = segment.polynomial.c1
                density = (rate / link.free_speed_mps if source == "F" else
                           link.jam_density_vehpm - rate / link.backward_speed_mps)
                result["constant_families"].append({
                    "family_id": owner["family_id"], "source": source,
                    "source_segment_index": index, "flux_veh_per_s": str(rate),
                    "density_veh_per_m": str(density),
                    "speed_m_per_s": str(link.free_speed_mps if source == "F" else -link.backward_speed_mps),
                    "branch_state": ("free_flow" if source == "F" else
                                     "critical" if rate == link.capacity else "congested"),
                    "describes_branch_state_not_domain_nonemptiness": True,
                })
            owners[key] = owner
            result["source_catalog"].append({
                "source": source, "source_segment_index": index,
                "source_interval": interval, "cumulative_coefficients": segment.polynomial.record(),
                "owner": owner,
            })
    if gradient_owners:
        raise UnclosedReference("existing gradient family has no matching original source index")
    return owners


def _bind_existing(result: dict, owners: dict, geometry: dict,
                   jumps: dict, budget: EventBudget) -> dict:
    equality_pairs = {}
    for patch in geometry["patches"]:
        budget.consume()
        fi, gi = patch["entering_source_segment_index"], patch["exiting_source_segment_index"]
        result["equality_patch_bindings"].append({
            "patch_id": patch["patch_id"], "F_source_owner": owners[("F", fi)],
            "G_source_owner": owners[("G", gi)], "Q_plateau": patch["Q_plateau"],
            "location": patch["location"], "interface_kind": patch["interface_kind"],
        })
        equality_pairs.setdefault((fi, gi), []).append(patch["patch_id"])
    contacts = {}
    for source in ("F", "G"):
        collection = source + "_contacts"
        for index, contact in enumerate(jumps[collection]):
            budget.consume(0)
            contacts[(source, contact["source_cut_index"])] = {"collection": collection, "index": index}
    for knot in jumps["source_knots"]:
        budget.consume()
        source, index = knot["source"], knot["cut_index"]
        contact = contacts.get((source, index))
        if knot["kind"] == "density_rate_jump" and contact is None:
            raise UnclosedReference("existing genuine source jump lacks its finite-contact reference")
        result["jump_bindings"].append({
            "source": source, "cut_index": index, "kind": knot["kind"],
            "left_source_owner": owners[(source, knot["left_source_segment_index"])],
            "right_source_owner": owners[(source, knot["right_source_segment_index"])],
            "existing_contact_ref": contact if knot["kind"] == "density_rate_jump" else None,
        })
    return equality_pairs


def _cells(result: dict, entering: Curve, exiting: Curve, owners: dict,
           equality_pairs: dict, link: TriangularLink, horizon: Q,
           width: Q, budget: EventBudget) -> None:
    capacity = Polynomial(Q(0), link.capacity)
    physical = _physical_domain(link, horizon)
    first_g = 0
    for fi, f in enumerate(entering.segments):
        budget.consume(0)
        lower_eta = affine_time(f.start, offset=-link.backward_time)
        upper_eta = affine_time(f.end, offset=link.free_time)
        while first_g < len(exiting.segments) and _compare(exiting.segments[first_g].end, lower_eta) <= 0:
            budget.consume(0)
            first_g += 1
        gi = first_g
        while gi < len(exiting.segments) and _compare(exiting.segments[gi].start, upper_eta) < 0:
            budget.consume()
            g = exiting.segments[gi]
            fo, go = owners[("F", fi)], owners[("G", gi)]
            if ((fo["kind"] == "constant" or go["kind"] == "constant")
                    and _physical_pair_possible(f, g, link, horizon)):
                budget.consume()
                result["candidate_cells"].append({
                    "cell_id": len(result["candidate_cells"]),
                    "entering_source_segment_index": fi, "exiting_source_segment_index": gi,
                    "tau_domain": _interval(f.start, f.end, width),
                    "eta_domain": _interval(g.start, g.end, width),
                    "P_coefficients": (capacity - f.polynomial).record(),
                    "Q_coefficients": (capacity - g.polynomial).record(),
                    "equality_offset": str(link.capacity * link.free_time),
                    "physical_domain": physical,
                    "new_constant_regions": {
                        "free": {"predicate": "D<0", "source_owner": fo} if fo["kind"] == "constant" else None,
                        "receiving_branch": {"predicate": "D>0", "source_owner": go}
                                            if go["kind"] == "constant" else None,
                    },
                    "existing_gradient_source_refs": {
                        "F": fo if fo["kind"] == "gradient" else None,
                        "G": go if go["kind"] == "gradient" else None,
                    },
                    "existing_equal_value_patch_ids": equality_pairs.get((fi, gi), []),
                    "sign_subsets_may_be_empty": True,
                })
            gi += 1
        hi = _minimum(f.end, min(link.backward_time, horizon))
        lo = _maximum(f.start, Q(0))
        if _compare(lo, hi) < 0:
            budget.consume()
            result["early_F_cells"].append({
                "source_segment_index": fi, "source_owner": owners[("F", fi)],
                "tau_domain": _interval(lo, hi, width),
                "eta_lower_affine": [str(-link.backward_time), "1"],
                "eta_upper": "0", "strict_eta_bounds": True,
                "time_upper_s": str(horizon),
                "time_coefficients": physical["time_coefficients"],
                "space_coefficients": physical["space_coefficients"],
                "sole_causal_boundary_source": "F",
            })


def build_constant_source_coverage(
    link: TriangularLink, demand: Q, entering: Curve, exiting: Curve,
    geometry: dict, jumps: dict, gradient: dict, horizon: Q, *,
    max_events: int = 20000, max_seconds: float = 60,
    time_width: Q = Q(1, 10 ** 12),
) -> dict:
    """Bind all source pieces and exact physical branch domains, not wave rays."""
    budget = EventBudget(max_events, max_seconds)
    result = {"status": "UNRESOLVED", "error": None,
              "complete_single_link_source_field_coverage_closed": False,
              "full_source_wave_lineage_closed": False,
              "source_catalog": [], "constant_families": [], "candidate_cells": [],
              "early_F_cells": [], "initial_empty_domain": None,
              "equality_patch_bindings": [], "jump_bindings": [],
              "counts": {}, "budget": {}}
    try:
        if not (geometry["equality_graph_closed"] and geometry["physical_location_classification_closed"]
                and jumps["finite_jump_contacts_closed"] and gradient["gradient_characteristic_bands_closed"]):
            raise UnclosedReference("source coverage requires the existing certified graph, contacts and gradient bands")
        if not Q(0) < demand < link.capacity:
            raise UnclosedReference("the source-field contract requires demand below road-link capacity")
        for curve in (entering, exiting):
            if _compare(curve.segments[0].start, Q(0)) or _compare(curve.end, horizon) < 0:
                raise UnclosedReference("original boundary pieces do not cover the physical time domain")
        owners = _source_directory(result, entering, exiting, gradient, link, time_width, budget)
        equality_pairs = _bind_existing(result, owners, geometry, jumps, budget)
        budget.consume()
        result["initial_empty_domain"] = {
            "tau_strictly_negative": True, "cumulative_vehicles": "0",
            "physical_domain": {"strict_space": True, "space_m": ["0", str(link.length_m)],
                                "time_s": ["0", str(horizon)], "time_lower_inclusive": False,
                                "time_upper_inclusive": True},
            "existing_initial_arrival_line": jumps["initial_arrival_line"],
        }
        _cells(result, entering, exiting, owners, equality_pairs, link, horizon, time_width, budget)
        result["complete_single_link_source_field_coverage_closed"] = True
        result["status"] = "SINGLE_LINK_SOURCE_FIELD_COVERAGE_CLOSED_FULL_SOURCE_LINEAGE_PARTIAL"
    except UnclosedReference as error:
        result["error"] = f"{type(error).__name__}: {error}"
    result["counts"] = {
        "original_source_pieces": len(result["source_catalog"]),
        "constant_source_pieces": len(result["constant_families"]),
        "referenced_gradient_source_pieces": sum(r["owner"]["kind"] == "gradient" for r in result["source_catalog"]),
        "candidate_source_pair_cells": len(result["candidate_cells"]),
        "early_single_F_cells": len(result["early_F_cells"]),
        "referenced_equal_value_patches": len(result["equality_patch_bindings"]),
        "referenced_critical_coedges": sum(r["Q_plateau"] for r in result["equality_patch_bindings"]),
        "referenced_source_cuts": len(result["jump_bindings"]),
    }
    result["budget"] = {
        "analytic_events": budget.events, "elapsed_seconds": monotonic() - budget.started,
        "maximum_events": max_events, "maximum_seconds": max_seconds,
        "new_root_events": 0,
        "counted_scope": "source and owner records, candidate-pair examinations, domain cells and existing-object bindings",
    }
    return result
