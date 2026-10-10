"""Independent finite readout of one local point-capacity neural Riemann field.

Only NumPy arithmetic and the instantaneous canonical node solver are used.
The callback evaluates the *actual* density on a physical half-road; no loss,
optimizer, reference evolution, or neural implementation is imported here.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from fractions import Fraction

import numpy as np

from .fundamental_diagram import TriangularFundamentalDiagram
from .point_capacity_interface import solve_point_capacity_riemann


FAR_DENSITY = 27 / 2080
POINT_CAPACITY = 75 / 832
REFERENCE_LEFT_SPEED = -25 / 32
REFERENCE_LEFT_INNER = 267 / 2080
REFERENCE_RIGHT_INNER = 27 / 4160


def _settings(config: Mapping) -> dict:
    independent = config.get("independent", {})
    fd_config = config.get("fundamental_diagram", {})
    number = lambda value: float(Fraction(str(value)))
    values = {
        "horizon_s": number(config.get("horizon_s", 12)),
        "half_length_m": number(config.get("half_length_m", 250)),
        "cell_width_m": number(independent.get("cell_width_m", 25)),
        "snapshot_step_s": number(independent.get("snapshot_step_s", 1)),
        "v": number(fd_config.get("free_flow_speed_m_per_s", "125/9")),
        "w": number(fd_config.get("backward_wave_speed_m_per_s", "25/6")),
        "kj": number(fd_config.get("jam_density_veh_per_m", "3/20")),
        "left_density": number(config.get("left_density_veh_per_m", "27/2080")),
        "right_density": number(config.get("right_density_veh_per_m", "27/2080")),
        "capacity": number(config.get("point_capacity_veh_per_s", "75/832")),
    }
    expected = dict(horizon_s=12., half_length_m=250., cell_width_m=25.,
                    snapshot_step_s=1., v=125 / 9, w=25 / 6, kj=3 / 20,
                    left_density=FAR_DENSITY, right_density=FAR_DENSITY,
                    capacity=POINT_CAPACITY)
    if values != expected or independent.get("quadrature_orders", [6, 8]) != [6, 8]:
        raise ValueError("readout supports only the declared local capacity-drop design")
    return values


def analytic_reference_cell_mass(time_s: float, left_m: float, right_m: float) -> float:
    """Exact mass of the declared Riemann reference, only for independent readout."""
    if not left_m < right_m or left_m < -250 or right_m > 250 or not 0 <= time_s <= 12:
        raise ValueError("reference cell must lie in the declared finite domain")
    result = FAR_DENSITY * (right_m - left_m)
    for a, b, density in ((REFERENCE_LEFT_SPEED * time_s, 0., REFERENCE_LEFT_INNER),
                           (0., (125 / 9) * time_s, REFERENCE_RIGHT_INNER)):
        overlap = max(0., min(right_m, b) - max(left_m, a))
        result += overlap * (density - FAR_DENSITY)
    return result


def _cuts(a: float, b: float, points) -> np.ndarray:
    return np.unique(np.asarray([a, b, *(p for p in points if a < p < b)], float))


def _rule(a: float, b: float, nodes: np.ndarray, weights: np.ndarray):
    return (a + b) / 2 + (b - a) * nodes / 2, weights * (b - a) / 2


def _densities(predict: Callable, x, t, side: str, fd):
    x, t = np.broadcast_arrays(np.asarray(x, float), np.asarray(t, float))
    result = np.asarray(predict(x, t, side), float)
    if result.shape != x.shape:
        raise ValueError("predict must preserve the broadcast coordinate shape")
    if not np.all(np.isfinite(result)) or np.any(result < 0) or np.any(result > fd.jam_density):
        raise ValueError("predicted density is outside the finite physical interval")
    return result


def _space_masses(predict, times, edges, speed, side, nodes, weights, fd):
    xs, ts, ws, groups = [], [], [], []
    width = len(edges) - 1
    for ti, t in enumerate(times):
        for ci, (a, b) in enumerate(zip(edges[:-1], edges[1:])):
            cuts = _cuts(a, b, [speed * t])
            for lo, hi in zip(cuts[:-1], cuts[1:]):
                x, w = _rule(lo, hi, nodes, weights)
                xs.extend(x); ts.extend(np.full(x.shape, t)); ws.extend(w)
                groups.extend([ti * width + ci] * len(x))
    rho = _densities(predict, xs, ts, side, fd)
    mass = np.bincount(groups, weights=np.asarray(ws) * rho, minlength=len(times) * width)
    initial = rho[np.asarray(ts) == 0]
    return mass.reshape(len(times), width), float(np.max(np.abs(initial - FAR_DENSITY))), rho


def _node_values(predict, times, fd, capacity):
    left = _densities(predict, np.zeros_like(times), times, "left", fd)
    right = _densities(predict, np.zeros_like(times), times, "right", fd)
    solutions = [solve_point_capacity_riemann(fd, a, b, capacity) for a, b in zip(left, right)]
    q = np.asarray([item.flux for item in solutions])
    germ_left = np.asarray([item.left_trace for item in solutions])
    germ_right = np.asarray([item.right_trace for item in solutions])
    return left, right, q, germ_left, germ_right


def _face_integrals(predict, times, edges, speed, side, nodes, weights, fd, capacity):
    xs, ts, ws, groups = [], [], [], []
    width = len(edges)
    for ti, (a, b) in enumerate(zip(times[:-1], times[1:])):
        for ei, x in enumerate(edges):
            crossing = [] if speed == 0 else [x / speed]
            cuts = _cuts(a, b, crossing)
            for lo, hi in zip(cuts[:-1], cuts[1:]):
                t, w = _rule(lo, hi, nodes, weights)
                xs.extend(np.full(t.shape, x)); ts.extend(t); ws.extend(w)
                groups.extend([ti * width + ei] * len(t))
    xs, ts, ws = map(np.asarray, (xs, ts, ws))
    flux = np.array(fd.flux(_densities(predict, xs, ts, side, fd)), copy=True)
    at_node = xs == 0
    if np.any(at_node):
        flux[at_node] = _node_values(predict, ts[at_node], fd, capacity)[2]
    integral = np.bincount(groups, weights=ws * flux, minlength=(len(times) - 1) * width)
    return integral.reshape(len(times) - 1, width)


def _compact_entropy(predict, times, edges, speed, side, nodes, weights, fd, levels):
    """Fixed physical rectangles, split at candidate front crossings and positions."""
    xs, ts, wt, phi_t, phi_x, groups = [], [], [], [], [], []
    index = 0
    for ta, tb in zip(times[:-1], times[1:]):
        for xa, xb in zip(edges[:-1], edges[1:]):
            crossings = [] if speed == 0 else [xa / speed, xb / speed]
            tcuts = _cuts(ta, tb, crossings)
            for tlo, thi in zip(tcuts[:-1], tcuts[1:]):
                tq, tw = _rule(tlo, thi, nodes, weights)
                for t, time_weight in zip(tq, tw):
                    xcuts = _cuts(xa, xb, [speed * t])
                    tau = (t - ta) / (tb - ta)
                    for xlo, xhi in zip(xcuts[:-1], xcuts[1:]):
                        xq, xw = _rule(xlo, xhi, nodes, weights)
                        xi = 2 * (xq - (xa + xb) / 2) / (xb - xa)
                        spatial = (1 - xi * xi) ** 2
                        xs.extend(xq); ts.extend(np.full(xq.shape, t))
                        wt.extend(time_weight * xw)
                        phi_t.extend((2 * tau * (1 - tau) * (1 - 2 * tau)
                                      / (tb - ta)) * spatial)
                        phi_x.extend(tau * tau * (1 - tau) ** 2
                                     * (-8 * xi * (1 - xi * xi) / (xb - xa)))
                        groups.extend([index] * len(xq))
            index += 1
    rho = _densities(predict, xs, ts, side, fd)
    flow = np.asarray(fd.flux(rho))
    wt, phi_t, phi_x = map(np.asarray, (wt, phi_t, phi_x))
    result = []
    for k in levels:
        entropy = np.abs(rho - k)
        entropy_flow = np.sign(rho - k) * (flow - float(fd.flux(k)))
        result.append(np.bincount(groups, weights=wt * (entropy * phi_t + entropy_flow * phi_x),
                                  minlength=index))
    return np.asarray(result)


def _front_values(predict, times, speed, front_id, front_traces, fd):
    if front_traces is not None:
        minus, plus = (np.asarray(item, float) for item in front_traces(front_id, times))
        if minus.shape != times.shape or plus.shape != times.shape:
            raise ValueError("front_traces must preserve the supplied time shape")
        # Reuse the FD's ordinary domain validation without altering supplied traces.
        fd.flux(minus); fd.flux(plus)
        return minus, plus
    x = speed * times
    return (_densities(predict, np.nextafter(x, -np.inf), times, front_id, fd),
            _densities(predict, np.nextafter(x, np.inf), times, front_id, fd))


def _front_readout(predict, speed, front_id, front_traces, fd, horizon, nodes, weights, levels):
    if speed == 0:
        return {"degenerate_at_point_constraint": True}, None
    times, wt = _rule(0., horizon, nodes, weights)
    # Include the prescribed positive snapshots in pointwise defects; their
    # zero integration weights leave the independent GL integral unchanged.
    times = np.r_[times, np.arange(1., horizon + 1.)]
    wt = np.r_[wt, np.zeros(int(horizon))]
    minus, plus = _front_values(predict, times, speed, front_id, front_traces, fd)
    fminus, fplus = np.asarray(fd.flux(minus)), np.asarray(fd.flux(plus))
    rh = speed * (plus - minus) - (fplus - fminus)
    jumps = []
    for k in levels:
        eta_jump = np.abs(plus - k) - np.abs(minus - k)
        q_jump = (np.sign(plus - k) * (fplus - float(fd.flux(k)))
                  - np.sign(minus - k) * (fminus - float(fd.flux(k))))
        jumps.append(speed * eta_jump - q_jump)
    jumps = np.asarray(jumps)
    result = {
        "degenerate_at_point_constraint": False,
        "maximum_absolute_rh_residual_veh_per_s": float(np.max(np.abs(rh))),
        "integrated_absolute_rh_residual_veh": float(np.dot(wt, np.abs(rh))),
        "minimum_signed_entropy_jump_veh_per_s": float(np.min(jumps)),
        "integrated_negative_entropy_jump_veh": float(np.sum(np.maximum(-jumps, 0) * wt)),
        "minimum_density_jump_veh_per_m": float(np.min(np.abs(plus - minus))),
        "maximum_density_jump_veh_per_m": float(np.max(np.abs(plus - minus))),
    }
    return result, (rh, jumps)


def analyze(predict: Callable, left_speed: float, config: Mapping,
            *, front_traces: Callable | None = None) -> dict:
    """Read one learned local field, retaining raw physical errors without a pass rule.

    ``predict(x_m, t_s, side)`` accepts broadcast NumPy arrays and physical side
    ``'left'`` or ``'right'``. At x=0 it must return the actual corresponding
    one-sided spatial trace. Optional ``front_traces(front_id, times)`` returns
    actual (minus, plus) limits of that model's two regional fields; it must not
    substitute the canonical or reference states. This avoids floating-point
    ambiguity at a moving hard branch. The manual-fixture fallback uses adjacent
    representable coordinates. Only this fixed 12 s, +/-250 m design is supported.
    """
    settings = _settings(config)
    fd = TriangularFundamentalDiagram(settings["v"], settings["w"], settings["kj"])
    left_speed = float(left_speed)
    if not np.isfinite(left_speed) or not -fd.congestion_wave_speed <= left_speed <= 0:
        raise ValueError("learned left speed must lie in [-w,0]")
    horizon, length = settings["horizon_s"], settings["half_length_m"]
    times = np.arange(0., horizon + 1., settings["snapshot_step_s"])
    edges = {"left": np.arange(-length, 1., settings["cell_width_m"]),
             "right": np.arange(0., length + 1., settings["cell_width_m"])}
    speeds = {"left": left_speed, "right": fd.free_flow_speed}
    levels = np.asarray([0., fd.critical_density / 2, fd.critical_density,
                         (fd.critical_density + fd.jam_density) / 2, fd.jam_density])
    reference = {side: np.asarray([[analytic_reference_cell_mass(t, a, b)
                                  for a, b in zip(e[:-1], e[1:])] for t in times])
                 for side, e in edges.items()}
    sections, arrays = {}, {}
    for order in (6, 8):
        nodes, weights = np.polynomial.legendre.leggauss(order)
        masses, faces, cv, entropy = {}, {}, {}, {}
        initial_error, sampled_min, sampled_max = 0., fd.jam_density, 0.
        for side in ("left", "right"):
            mass, error, sampled = _space_masses(predict, times, edges[side], speeds[side],
                                                side, nodes, weights, fd)
            masses[side] = mass
            initial_error = max(initial_error, error)
            sampled_min = min(sampled_min, float(np.min(sampled)))
            sampled_max = max(sampled_max, float(np.max(sampled)))
            faces[side] = _face_integrals(predict, times, edges[side], speeds[side], side,
                                          nodes, weights, fd, settings["capacity"])
            cv[side] = np.diff(mass, axis=0) + np.diff(faces[side], axis=1)
            entropy[side] = _compact_entropy(predict, times, edges[side], speeds[side],
                                             side, nodes, weights, fd, levels)
        inventory = {side: value.sum(axis=1) for side, value in masses.items()}
        source, sink = faces["left"][:, 0], faces["right"][:, -1]
        total = inventory["left"] + inventory["right"]
        ledger = total - total[0] - np.r_[0., np.cumsum(source - sink)]
        half_ledgers = {
            "left": inventory["left"] - inventory["left"][0]
                    + np.r_[0., np.cumsum(faces["left"][:, -1] - source)],
            "right": inventory["right"] - inventory["right"][0]
                     + np.r_[0., np.cumsum(sink - faces["right"][:, 0])],
        }
        node_times, node_wt = _rule(0., horizon, nodes, weights)
        node_times = np.r_[node_times, times[1:]]
        node_wt = np.r_[node_wt, np.zeros(len(times) - 1)]
        left, right, q, gl, gr = _node_values(predict, node_times, fd, settings["capacity"])
        fl, fr = np.asarray(fd.flux(left)), np.asarray(fd.flux(right))
        front = {side: _front_readout(predict, speeds[side], side, front_traces, fd,
                                     horizon, nodes, weights, levels)[0]
                 for side in ("left", "right")}
        sections[f"GL{order}"] = {
            "initial_density_maximum_absolute_error_veh_per_m": initial_error,
            "sampled_density_minimum_veh_per_m": sampled_min,
            "sampled_density_maximum_veh_per_m": sampled_max,
            "inventory_veh": {side: values.tolist() for side, values in inventory.items()},
            "total_inventory_veh": total.tolist(),
            "maximum_absolute_ledger_residual_veh": float(np.max(np.abs(ledger))),
            "final_ledger_residual_veh": float(ledger[-1]),
            "maximum_absolute_half_road_ledger_residual_veh": {
                side: float(np.max(np.abs(value))) for side, value in half_ledgers.items()},
            "source_passage_veh": float(source.sum()), "sink_passage_veh": float(sink.sum()),
            "cellmean_l1_error_veh": {
                side: np.sum(np.abs(masses[side] - reference[side]), axis=1).tolist()
                for side in ("left", "right")},
            "maximum_cellmean_density_error_veh_per_m": {
                side: float(np.max(np.abs(masses[side] - reference[side])) / settings["cell_width_m"])
                for side in ("left", "right")},
            "fixed_control_volume_mass": {
                side: {"count": int(cv[side].size),
                       "maximum_absolute_residual_veh": float(np.max(np.abs(cv[side]))),
                       "sum_absolute_residual_veh": float(np.sum(np.abs(cv[side])))}
                for side in ("left", "right")},
            "point_constraint": {
                "minimum_shared_flow_veh_per_s": float(q.min()),
                "maximum_shared_flow_veh_per_s": float(q.max()),
                "shared_passage_veh": float(np.dot(node_wt, q)),
                "shared_flow_reference_maximum_error_veh_per_s": float(np.max(np.abs(q - POINT_CAPACITY))),
                "left_actual_flux_maximum_defect_veh_per_s": float(np.max(np.abs(fl - q))),
                "right_actual_flux_maximum_defect_veh_per_s": float(np.max(np.abs(fr - q))),
                "left_actual_flux_signed_difference_veh": float(np.dot(node_wt, fl - q)),
                "right_actual_flux_signed_difference_veh": float(np.dot(node_wt, fr - q)),
                "left_canonical_trace_maximum_defect_veh_per_m": float(np.max(np.abs(left - gl))),
                "right_canonical_trace_maximum_defect_veh_per_m": float(np.max(np.abs(right - gr))),
            },
            "fronts": front,
            "road_interior_compact_entropy": {
                side: {"test_count": int(entropy[side].size),
                       "minimum_signed_integral_veh": float(entropy[side].min()),
                       "total_negative_integral_veh": float(np.maximum(-entropy[side], 0).sum())}
                for side in ("left", "right")},
        }
        arrays[order] = dict(masses=masses, cv=cv, entropy=entropy, ledger=ledger)
    difference = {
        "maximum_ledger_difference_veh": float(np.max(np.abs(arrays[6]["ledger"] - arrays[8]["ledger"]))),
        "maximum_cellmean_density_difference_veh_per_m": {},
        "maximum_control_volume_difference_veh": {}, "maximum_compact_entropy_difference_veh": {},
        "shared_passage_difference_veh": abs(sections["GL6"]["point_constraint"]["shared_passage_veh"]
                                             - sections["GL8"]["point_constraint"]["shared_passage_veh"]),
        "actual_flux_signed_integral_difference_veh": {},
        "front_absolute_rh_integral_difference_veh": {},
        "front_negative_entropy_integral_difference_veh": {},
    }
    for side in ("left", "right"):
        for field, output, scale in (("masses", "maximum_cellmean_density_difference_veh_per_m", settings["cell_width_m"]),
                                      ("cv", "maximum_control_volume_difference_veh", 1.),
                                      ("entropy", "maximum_compact_entropy_difference_veh", 1.)):
            difference[output][side] = float(np.max(np.abs(arrays[6][field][side] - arrays[8][field][side])) / scale)
        flux_key = f"{side}_actual_flux_signed_difference_veh"
        difference["actual_flux_signed_integral_difference_veh"][side] = abs(
            sections["GL6"]["point_constraint"][flux_key] - sections["GL8"]["point_constraint"][flux_key])
        for field, output in (("integrated_absolute_rh_residual_veh", "front_absolute_rh_integral_difference_veh"),
                              ("integrated_negative_entropy_jump_veh", "front_negative_entropy_integral_difference_veh")):
            difference[output][side] = (abs(sections["GL6"]["fronts"][side][field]
                                           - sections["GL8"]["fronts"][side][field])
                                       if field in sections["GL6"]["fronts"][side] else None)
    return {
        "description": "Finite local capacity-drop neural-field physical readout",
        "time_s": times.tolist(), "entropy_levels_veh_per_m": levels.tolist(),
        "initial_far_field_density_veh_per_m": FAR_DENSITY,
        "reference_inventory_veh": {side: value.sum(axis=1).tolist() for side, value in reference.items()},
        "left_front_speed_m_per_s": left_speed,
        "left_front_speed_reference_error_m_per_s": left_speed - REFERENCE_LEFT_SPEED,
        "left_front_position_reference_error_m": ((left_speed - REFERENCE_LEFT_SPEED) * times).tolist(),
        "right_front_speed_m_per_s": fd.free_flow_speed,
        "quadrature": sections, "quadrature_difference": difference,
    }
