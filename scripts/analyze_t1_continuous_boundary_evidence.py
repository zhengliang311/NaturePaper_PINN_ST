"""Independently read exact boundary records; never evolve traffic or import a solver.

Rational polynomial inequalities are checked over whole intervals, including
quadratic-algebraic endpoints and interior stationary points. Public interface
records are checked individually; complete spacetime wave lineage is not claimed.
"""

from __future__ import annotations

import argparse
from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction as Q
from functools import total_ordering
import json
from math import isqrt
import os
from pathlib import Path
import platform
import sys
from time import monotonic


def sign(value):
    return (value > 0) - (value < 0)


def radical_sign(a, b, r):
    """Exact sign of a+b*sqrt(r), using rational comparisons only."""
    if not b or not r:
        return sign(a)
    if not a or sign(a) == sign(b):
        return sign(b)
    return sign(a) * sign(a * a - b * b * r)


@total_ordering
@dataclass(frozen=True)
class Endpoint:
    centre: Q
    radicand: Q = Q(0)
    side: int = 0

    @classmethod
    def rational(cls, value):
        return cls(Q(value))

    def compare(self, other):
        a = self.centre - other.centre
        first = radical_sign(a, Q(self.side), self.radicand)
        second = -other.side if other.radicand else 0
        if not second:
            return first
        if not first or first == second:
            return second
        squared = radical_sign(
            a * a + self.radicand - other.radicand,
            2 * a * self.side, self.radicand,
        )
        return first * squared

    def __eq__(self, other):
        return isinstance(other, Endpoint) and not self.compare(other)

    def __lt__(self, other):
        return self.compare(other) < 0

    def shifted(self, amount):
        return Endpoint(self.centre + amount, self.radicand, self.side)

    def scaled(self, factor, offset=Q(0)):
        return Endpoint(factor * self.centre + offset, factor * factor * self.radicand,
                        self.side * sign(factor))

    def bounds(self, bits=48):
        if not self.radicand:
            return self.centre, self.centre
        den = self.radicand.denominator * (1 << bits)
        floor = isqrt(self.radicand.numerator * self.radicand.denominator << (2 * bits))
        low, high = Q(floor, den), Q(floor + 1, den)
        return ((self.centre + low, self.centre + high) if self.side > 0
                else (self.centre - high, self.centre - low))


ZERO = (Q(0), Q(0), Q(0))


def plus(a, b):
    return tuple(x + y for x, y in zip(a, b))


def minus(a, b):
    return tuple(x - y for x, y in zip(a, b))


def derivative(p):
    return p[1], 2 * p[2], Q(0)


def compose(p, scale=Q(1), offset=Q(0)):
    return (p[0] + p[1] * offset + p[2] * offset * offset,
            scale * (p[1] + 2 * p[2] * offset), p[2] * scale * scale)


def polynomial_sign(p, time):
    a = p[0] + p[1] * time.centre + p[2] * (time.centre ** 2 + time.radicand)
    b = time.side * (p[1] + 2 * p[2] * time.centre)
    return radical_sign(a, b, time.radicand)


def nonnegative(p, lo, hi):
    points = [lo, hi]
    if p[2]:
        vertex = Endpoint.rational(-p[1] / (2 * p[2]))
        if lo < vertex < hi:
            points.append(vertex)
    return all(polynomial_sign(p, t) >= 0 for t in points)


def zero_product(a, b):
    return all(sum(a[i] * b[j] for i in range(3) for j in range(3) if i + j == k) == 0
               for k in range(5))


def rational_interior(lo, hi):
    bits = 32
    while True:
        left = lo.bounds(bits)[1]
        right = hi.bounds(bits)[0]
        if left < right:
            return (left + right) / 2
        bits *= 2


class Readout:
    def __init__(self):
        self.checks = {}
        self.failures = []
        self.started = monotonic()
        self.interval_count = 0

    def require(self, name, passed, detail=""):
        self.checks[name] = self.checks.get(name, True) and bool(passed)
        if not passed and len(self.failures) < 12:
            self.failures.append({"condition": name, "detail": detail})

    def time(self):
        if monotonic() - self.started > 60:
            raise RuntimeError("independent algebraic readout exceeded 60 seconds")

    def endpoint(self, record, width):
        p = [Q(x) for x in record["minimal_polynomial_ascending"]]
        if len(p) == 2:
            value = Endpoint.rational(-p[0] / p[1])
            self.require("endpoint_root_selection", record["root_index"] == 0)
        elif len(p) == 3 and p[2]:
            centre = -p[1] / (2 * p[2])
            radicand = centre * centre - p[0] / p[2]
            if radicand <= 0 or record["root_index"] not in (0, 1):
                raise ValueError("unsupported or non-real quadratic endpoint")
            value = Endpoint(centre, radicand, 2 * record["root_index"] - 1)
        else:
            raise ValueError("boundary endpoint is not linear or quadratic")
        lo, hi = [Q(x) for x in record["isolating_interval"]]
        self.require("endpoint_enclosure", Endpoint.rational(lo) <= value <= Endpoint.rational(hi)
                     and 0 <= hi - lo <= width)
        return value


class Curve:
    def __init__(self, records, readout, width, horizon):
        self.pieces = []
        self.starts = []
        previous = None
        for row in records:
            lo, hi = (readout.endpoint(row[k], width) for k in ("start_s", "end_s"))
            p = tuple(Q(x) for x in row["global_coefficients"])
            if len(p) != 3:
                raise ValueError("expected global degree-at-most-two coefficients")
            readout.require("curve_interval_and_continuity", lo < hi and
                            (previous is None and lo == Endpoint.rational(0) or
                             previous is not None and previous[1] == lo and
                             polynomial_sign(minus(previous[2], p), lo) == 0))
            self.pieces.append((lo, hi, p))
            self.starts.append(lo)
            previous = lo, hi, p
        readout.require("curve_domain_coverage", bool(previous) and previous[1] >= horizon)
        if not self.pieces:
            raise ValueError("empty boundary curve")

    def at(self, time):
        index = bisect_right(self.starts, time) - 1
        if index < 0 or time > self.pieces[-1][1]:
            raise ValueError("curve query outside recorded history")
        return self.pieces[index][2]


def merge_ranges(ranges):
    result = []
    for lo, hi in sorted(ranges):
        if result and result[-1][1] == lo:
            result[-1] = result[-1][0], hi
        else:
            result.append((lo, hi))
    return result


def endpoint_certificate(time, width):
    bits = 32
    while True:
        lo, hi = time.bounds(bits)
        if hi - lo <= width:
            break
        bits *= 2
    polynomial = ([str(-time.centre), "1"] if not time.radicand else
                  [str(time.centre ** 2 - time.radicand), str(-2 * time.centre), "1"])
    return {"minimal_polynomial_ascending": polynomial,
            "root_index": 0 if time.side <= 0 else 1,
            "isolating_interval": [str(lo), str(hi)]}


def exact_value(p, time):
    a = p[0] + p[1] * time.centre + p[2] * (time.centre ** 2 + time.radicand)
    b = time.side * (p[1] + 2 * p[2] * time.centre)
    return str(a) if not b or not time.radicand else {
        "rational_part": str(a), "sqrt_coefficient": str(b), "radicand": str(time.radicand)}


def analyse_arm(arm_id, arm, config, readout):
    q = Endpoint.rational
    link = config["link"]
    length, v, w, kj = (Q(link[k]) for k in
        ("length_m", "free_flow_speed_m_per_s", "backward_wave_speed_m_per_s", "jam_density_veh_per_m"))
    capacity, storage = kj / (1 / v + 1 / w), kj * length
    demand, tf, tb = capacity * Q(config["demand_capacity_fraction"]), length / v, length / w
    horizon = readout.endpoint(arm["completed_until_s"], Q(config["representation"]["maximum_time_root_enclosure_width_seconds"]))
    readout.require("recorded_horizon_within_fixed_design", q(0) <= horizon <= q(config["horizon_seconds"]))
    width = Q(config["representation"]["maximum_time_root_enclosure_width_seconds"])
    curves = {key: Curve(arm[name], readout, width, horizon) for key, name in {
        "F": "entering_segments", "G": "exiting_segments", "H": "service_segments",
        "U": "upstream_running_max_segments", "V": "downstream_running_max_segments"}.items()}
    for curve in curves.values():
        readout.require("zero_initial_cumulative_values", polynomial_sign(curve.at(q(0)), q(0)) == 0)
    cycle = Q(config["signal"]["cycle_seconds"])
    green_start, green_end = map(Q, config["signal"]["permitted_interval_seconds"])
    arm_input = next(x for x in config["arms"] if x["arm_id"] == arm_id)
    cuts = [q(0), horizon, q(tf), q(tb)]
    for key, curve in curves.items():
        for lo, hi, p in curve.pieces:
            cuts.extend((lo, hi))
            if key in ("F", "G"):
                delay = tf if key == "F" else tb
                cuts.extend((lo.shifted(delay), hi.shifted(delay)))
    for n in range(int(Q(config["horizon_seconds"]) / cycle) + 1):
        cuts.extend((q(n * cycle + green_start), q(n * cycle + green_end)))
    if arm_id == "EVENT_RECOVERY":
        onset, low_end, recovery_end = (Q(arm_input[k]) for k in
            ("onset_seconds", "low_supply_end_seconds", "recovery_end_seconds"))
        severity = Q(arm_input["low_supply_factor"])
        cuts.extend((q(onset), q(low_end), q(recovery_end)))
    ordered = sorted(c for c in cuts if q(0) <= c <= horizon)
    ordered = [t for i, t in enumerate(ordered) if not i or t != ordered[i - 1]]
    restrictions, contacts, zero_margin_points = [], [], []
    for lo, hi in zip(ordered, ordered[1:]):
        readout.time()
        readout.interval_count += 1
        mid = rational_interior(lo, hi)
        f, g, h_record, u, unused = (curves[key].at(q(mid)) for key in ("F", "G", "H", "U", "V"))
        fr, gr = derivative(f), derivative(g)
        rate = ZERO
        if green_start <= mid % cycle < green_end:
            factor = (Q(1), Q(0), Q(0))
            if arm_id == "EVENT_RECOVERY" and onset <= mid < low_end:
                factor = severity, Q(0), Q(0)
            elif arm_id == "EVENT_RECOVERY" and low_end <= mid < recovery_end:
                slope = (1 - severity) / (recovery_end - low_end)
                factor = severity - slope * low_end, slope, Q(0)
            rate = tuple(capacity * x for x in factor)
        a = ZERO if mid < tf else compose(curves["F"].at(q(mid - tf)), offset=-tf)
        b = ((Q(0), kj * w, Q(0)) if mid < tb else
             plus(compose(curves["G"].at(q(mid - tb)), offset=-tb), (storage, Q(0), Q(0))))
        queue, room = minus(a, g), minus(b, f)
        inequalities = (fr, gr, minus((demand, Q(0), Q(0)), fr),
                        minus((capacity, Q(0), Q(0)), gr), minus(rate, gr),
                        queue, room, minus(f, g), minus((storage, Q(0), Q(0)), minus(f, g)),
                        u, unused, derivative(u), derivative(unused))
        readout.require("all_interval_physical_inequalities", all(nonnegative(p, lo, hi) for p in inequalities))
        readout.require("prescribed_signal_and_supply", derivative(h_record) == rate)
        readout.require("demand_and_service_accounting", u == minus((Q(0), demand, Q(0)), f)
                        and unused == minus(h_record, g))
        readout.require("reflection_complementarity", zero_product(derivative(u), room)
                        and zero_product(derivative(unused), queue))
        if room == ZERO:
            contacts.append((lo, hi))
            if derivative(u) != ZERO:
                restrictions.append((lo, hi))
        else:
            candidates = [lo, hi]
            if room[2]:
                vertex = q(-room[1] / (2 * room[2]))
                if lo < vertex < hi:
                    candidates.append(vertex)
            zero_margin_points.extend(t for t in candidates if t >= q(tb) and polynomial_sign(room, t) == 0)
    restrictions, contacts = merge_ranges(restrictions), merge_ranges(contacts)
    reported = arm["receiving_and_entrance_contact"]
    exported = [(readout.endpoint(row["start_s"], width), readout.endpoint(row["end_s"], width))
                for row in reported["receiving_restriction_intervals"]]
    readout.require("receiving_interval_union", merge_ranges(exported) == restrictions)
    isolated = sorted(t for t in zero_margin_points if not any(lo <= t <= hi for lo, hi in contacts))
    isolated = [t for i, t in enumerate(isolated) if not i or t != isolated[i - 1]]
    exported_isolated = [readout.endpoint(row, width) for row in reported["isolated_zero_margin_points"]]
    readout.require("isolated_contact_classification", exported_isolated == isolated)
    if arm_id == "EVENT_RECOVERY" and horizon >= q(1650):
        starts = [lo for lo, hi in contacts] + isolated
        readout.require("independent_first_contact_hand_example", bool(starts) and min(starts) == q(1650)
                        and bool(restrictions) and restrictions[0][0] == q(1650))
    if arm_id == "NO_EVENT":
        readout.require("no_event_hand_example", not restrictions and all(p == (Q(0), demand, Q(0))
                                                                        for lo, hi, p in curves["F"].pieces))
    spacing = Q(config["readout"]["public_sample_spacing_seconds"])
    expected_public = [n * spacing for n in range(int(Q(config["horizon_seconds"]) / spacing) + 1)
                       if q(n * spacing) <= horizon]
    readout.require("public_time_coverage", [Q(row["time_s"]) for row in arm["public_readout"]] == expected_public)
    public_count, interface_count = 0, 0
    for row in arm["public_readout"]:
        readout.time()
        t = Q(row["time_s"])
        fp, gp = curves["F"].at(q(t)), curves["G"].at(q(t))
        value = lambda p: p[0] + t * p[1] + t * t * p[2]
        fv, gv = value(fp), value(gp)
        readout.require("public_cumulative_accounting", (fv, gv, fv - gv, demand * t - fv) ==
                        tuple(Q(row[k]) for k in ("F_vehicles", "G_vehicles", "inventory_vehicles", "rejected_vehicles")))
        public_count += 1
        readout.require("sampled_interface_unique", len(row["fronts"]) == 1 if t >= tb else len(row["fronts"]) <= 1)
        for front in row["fronts"]:
            x = readout.endpoint(front["position_m"], Q(config["representation"]["maximum_front_root_enclosure_width_m"]))
            fa, ga = x.scaled(-1 / v, t), x.scaled(1 / w, t - tb)
            actual_f, actual_g = curves["F"].at(fa), curves["G"].at(ga)
            difference = minus(compose(actual_f, -1 / v, t),
                               plus(compose(actual_g, 1 / w, t - tb), (kj * length, -kj, Q(0))))
            readout.require("sampled_interface_geometry", q(0) <= x <= q(length)
                            and polynomial_sign(difference, x) == 0)
            actual_rate = compose(derivative(actual_g), 1 / w, t - tb)
            queue_front = polynomial_sign(minus((capacity, Q(0), Q(0)), actual_rate), x) > 0
            location = ("upstream_boundary" if x == q(0) else
                        "downstream_boundary" if x == q(length) else "interior")
            expected_kind = (location + "_contact" if location != "interior" else
                             "free_congested_queue_front" if queue_front else "free_critical_contact")
            readout.require("sampled_interface_kind", front["kind"] == expected_kind
                            and front["location_class"] == location)
            interface_count += 1
    end_values = {key: exact_value(curve.at(horizon), horizon) for key, curve in curves.items()}
    end_values["F_MINUS_G"] = exact_value(minus(curves["F"].at(horizon), curves["G"].at(horizon)), horizon)
    return {"recorded_status": arm["status"], "full_horizon_boundary_recorded": horizon == q(config["horizon_seconds"]),
            "completed_until_s": endpoint_certificate(horizon, width), "endpoint_vehicles": end_values,
            "first_receiving_restriction_start_s": endpoint_certificate(restrictions[0][0], width) if restrictions else None,
            "first_entrance_zero_margin_s": endpoint_certificate(min([lo for lo, hi in contacts] + isolated), width)
                                          if contacts or isolated else None,
            "receiving_interval_count": len(restrictions), "public_time_count": public_count,
            "sampled_interface_count": interface_count, "full_spacetime_front_lineage_independently_verified": False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("independent readout already exists; refusing to overwrite")
    evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
    config = json.loads(args.config.read_text(encoding="utf-8"))
    readout, arms, error = Readout(), {}, None
    try:
        readout.require("fixed_input_scope", evidence["scope"] == config["scope"] ==
                        "T1_SINGLE_SIGNALIZED_LINK_BOUNDARY_REFERENCE_DEVELOPMENT_ONLY")
        readout.require("registered_horizon_and_arms", Q(config["horizon_seconds"]) == 5400
                        and [a["arm_id"] for a in config["arms"]] == ["NO_EVENT", "EVENT_RECOVERY"]
                        and list(evidence["arms"]) == ["NO_EVENT", "EVENT_RECOVERY"])
        for arm_id, arm in evidence["arms"].items():
            arms[arm_id] = analyse_arm(arm_id, arm, config, readout)
    except (ValueError, RuntimeError, KeyError) as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    passed = error is None and all(readout.checks.values()) and set(arms) == {a["arm_id"] for a in config["arms"]}
    result = {"scope": "INDEPENDENT_CONTINUOUS_BOUNDARY_EVIDENCE_READOUT_NOT_TRAFFIC_EVOLUTION",
              "input_source": {"evidence_path": str(args.evidence), "fixed_pre_run_config_path": str(args.config),
                               "prescribed_arms": [a["arm_id"] for a in config["arms"]],
                               "physical_input_inferred_from_results": False},
              "all_completed_recorded_boundary_conditions_passed": passed,
              "full_horizon_boundaries_independently_verified": passed and all(a["full_horizon_boundary_recorded"] for a in arms.values()),
              "full_spacetime_front_lineage_independently_verified": False,
              "whole_interval_checks": readout.checks, "interval_count": readout.interval_count,
              "elapsed_seconds": monotonic() - readout.started, "arms": arms,
              "failures": readout.failures, "error": error,
              "environment": {"hostname": platform.node(), "python": sys.version,
                  "python_executable": sys.executable, "machine": platform.machine(), "kernel_release": platform.release(),
                  "numpy_used": False,
                  "cpu_affinity": sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
                  "allocation_id": os.environ.get("T1_REFERENCE_ALLOCATION_ID"),
                  "thread_environment": {k: os.environ.get(k) for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}}}
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps({k: result[k] for k in ("all_completed_recorded_boundary_conditions_passed", "interval_count", "elapsed_seconds", "error")}))
    return 0 if passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
