"""Finite signal-corridor measurement arithmetic, with no traffic solver or file I/O.

Actual recorded arrays are supplied only by the server entry point. Local tests
use artificial arrays and affine curves; this module does not load evidence.
"""
from __future__ import annotations

from bisect import bisect_right
from fractions import Fraction as Q
import math

import numpy as np


def cumulative_value(rows, time):
    """Evaluate original rational affine coefficients, including the causal zero past."""
    time = Q(str(time))
    if time < 0:
        return Q(0)
    index = bisect_right([Q(row["start_s"]) for row in rows], time) - 1
    if index < 0 or time > Q(rows[index]["end_s"]):
        raise ValueError("requested cumulative time is outside the recorded curve")
    row = rows[index]
    return Q(row["initial_count_veh"]) + (time - Q(row["start_s"])) * Q(row["rate_veh_per_s"])


def causal_count(candidate, segment_index, time, position_m, base_design):
    """Empty-initial triangular LWR cumulative count at one physical position."""
    link = base_design["computational_links"][segment_index]
    length, x, time = Q(link["length_m"]), Q(str(position_m)), Q(str(time))
    if not 0 <= x <= length:
        raise ValueError("density footprint lies outside its physical segment")
    fd = base_design["fundamental_diagram"]
    v, w, jam = (Q(fd[key]) for key in (
        "free_flow_speed_m_per_s", "backward_wave_speed_m_per_s", "jam_density_veh_per_m"))
    entering, exiting = candidate["boundaries"][segment_index:segment_index + 2]
    return min(cumulative_value(entering, time - x / v),
               cumulative_value(exiting, time - (length - x) / w) + jam * (length - x))


def candidate_prediction(candidate, observation, base_design):
    time = observation["observed_at_s"]
    if observation["kind"] == "COUNT_INCREMENT":
        curve = candidate["boundaries"][observation["node_index"]]
        return float(cumulative_value(curve, time)
                     - cumulative_value(curve, observation["interval_start_s"]))
    if observation["kind"] != "SPATIAL_MEAN_DENSITY":
        raise ValueError("unsupported finite-corridor observation")
    i, left, right = (observation[key] for key in ("segment_index", "left_m", "right_m"))
    return float((causal_count(candidate, i, time, left, base_design)
                  - causal_count(candidate, i, time, right, base_design))
                 / (Q(str(right)) - Q(str(left))))


def _array_time_index(arrays, time):
    index = int(np.searchsorted(arrays["time_s"], time))
    if index >= len(arrays["time_s"]) or float(arrays["time_s"][index]) != time:
        raise ValueError("scheduled observation does not have a recorded state")
    return index


def _density_zone(arrays, time_index, channel):
    i = channel["segment_index"]
    first, last = map(int, arrays["segment_cell_offsets"][i:i + 2])
    dx = float(arrays["dx_m"])
    edges = np.arange(last - first + 1, dtype=float) * dx
    left, right = float(Q(channel["left_m"])), float(Q(channel["right_m"]))
    overlap = np.maximum(0., np.minimum(edges[1:], right) - np.maximum(edges[:-1], left))
    if not math.isclose(float(np.sum(overlap)), right - left, abs_tol=1e-12):
        raise ValueError("recorded cells do not cover the prescribed density zone")
    return float(np.dot(arrays["step_density_veh_per_m"][time_index, first:last], overlap)
                 / (right - left))


def _phase_history(base_design, start, end):
    """Executed synthetic history only; future timing plan is a separate assumption."""
    result = []
    durations = list(map(float, base_design["signals"]["phase_durations_seconds"]))
    edges = np.concatenate(([0.], np.cumsum(durations)))
    cycle = float(Q(base_design["signals"]["cycle_seconds"]))
    for node in base_design["nodes"][:2]:
        offset = float(Q(node["offset_seconds"]))
        cuts = {start, end}
        for n in range(math.floor((start - offset) / cycle) - 1,
                       math.floor((end - offset) / cycle) + 2):
            cuts.update(offset + n * cycle + edge for edge in edges
                        if start < offset + n * cycle + edge < end)
        cuts = sorted(cuts)
        for a, b in zip(cuts[:-1], cuts[1:]):
            phase = min(len(durations) - 1,
                        bisect_right(edges, ((a + b) / 2 - offset) % cycle) - 1)
            result.append({"node_id": node["node_id"], "start_s": a, "end_s": b,
                           "phase_index": phase, "movement_permitted": phase == 0,
                           "observed_at_s": b, "available_at_s": b + 5.})
    return result


def extract_observation_panel(arrays, config, issue_time_s, design_id, base_design):
    """Select only available records; callers guard real evidence access on the server."""
    if design_id not in config["observations"]["designs"]:
        raise ValueError("unknown predeclared observation design")
    issue = float(Q(str(issue_time_s)))
    schedule = config["observations"]
    start, interval = float(Q(schedule["start_s"])), float(Q(schedule["interval_s"]))
    channels = [(channel, "COUNT_INCREMENT") for channel in schedule["counts"]]
    if design_id == "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES":
        channels += [(channel, "SPATIAL_MEAN_DENSITY") for channel in schedule["densities"]]
    observations = []
    for index in range(max(0, int((issue - start) // interval))):
        observed = start + (index + 1) * interval
        for channel, kind in channels:
            available = observed + float(Q(channel["available_delay_s"]))
            if (index % schedule["temporal_retention_every_n"] != channel["retain_remainder"]
                    or available > issue):
                continue
            row = {"channel_id": channel["id"], "kind": kind,
                   "observed_at_s": observed, "available_at_s": available,
                   "revised_at_s": None}
            time_index = _array_time_index(arrays, observed)
            if kind == "COUNT_INCREMENT":
                row.update(node_index=channel["node_index"], interval_start_s=observed - interval,
                           working_sigma=float(Q(channel["working_sigma_veh"])))
                previous = _array_time_index(arrays, observed - interval)
                row["value"] = float(arrays["node_cumulative_veh"][time_index, channel["node_index"]]
                                     - arrays["node_cumulative_veh"][previous, channel["node_index"]])
            else:
                row.update(segment_index=channel["segment_index"],
                           left_m=float(Q(channel["left_m"])), right_m=float(Q(channel["right_m"])),
                           working_sigma=float(Q(channel["working_sigma_veh_per_m"])))
                row["value"] = _density_zone(arrays, time_index, channel)
            observations.append(row)
    report = dict(config["synthetic_report"])
    if float(Q(report["available_at_s"])) > issue:
        raise ValueError("the synthetic initial report is not yet available")
    signal = base_design["signals"]
    return {"issue_time_s": issue, "design_id": design_id, "report": report,
            "observations": observations,
            "phase_history": _phase_history(base_design, start, max(start, issue - 5.)),
            "known_fixed_timing_plan": {"cycle_seconds": signal["cycle_seconds"],
                "phase_durations_seconds": signal["phase_durations_seconds"],
                "movement_service_factors": signal["movement_service_factors"],
                "offset_seconds": [node["offset_seconds"] for node in base_design["nodes"][:2]],
                "assumption": "ISSUE_TIME_KNOWN_FIXED_PLAN_ASSUMED_UNCHANGED"}}


def capacity_fraction(candidate, time):
    time = Q(str(time))
    for stage in candidate["capacity_stages"]:
        if Q(stage["start_s"]) <= time < Q(stage["end_s"]):
            return Q(stage["capacity_fraction"])
    raise ValueError("target time is outside the prescribed candidate supply trajectory")


def candidate_targets(candidate, issue_time_s, config, base_design):
    counts = [cumulative_value(curve, issue_time_s) for curve in candidate["boundaries"]]
    jam = Q(base_design["fundamental_diagram"]["jam_density_veh_per_m"])
    lengths = [Q(row["length_m"]) for row in base_design["computational_links"]]
    state = [float((counts[a] - counts[b]) / (jam * length))
             for a, b, length in ((0, 1, lengths[0]), (1, 2, lengths[1]),
                                   (2, 4, lengths[2] + lengths[3]))]
    return {"state": state, "severity": [float(1 - capacity_fraction(candidate, issue_time_s))],
            "recovery": [float(1 - capacity_fraction(candidate, time))
                         for time in config["targets"]["future_times_s"]]}


def condition_candidates(candidates, panel, config, base_design):
    """Uniform finite prior and fixed Gaussian working likelihood, without refitting."""
    predictions = [[candidate_prediction(candidate, row, base_design)
                    for row in panel["observations"]] for candidate in candidates]
    likelihoods = [-.5 * math.fsum(((row["value"] - prediction) / row["working_sigma"]) ** 2
                                 for row, prediction in zip(panel["observations"], values))
                   for values in predictions]
    maximum = max(likelihoods)
    unnormalized = [math.exp(value - maximum) for value in likelihoods]
    total = math.fsum(unnormalized)
    weights = [value / total for value in unnormalized]
    conditional = {}
    for severity in sorted({candidate["initial_capacity_fraction"] for candidate in candidates}):
        indices = [i for i, candidate in enumerate(candidates)
                   if candidate["initial_capacity_fraction"] == severity]
        local_max = max(likelihoods[i] for i in indices)
        local_weights = [math.exp(likelihoods[i] - local_max) for i in indices]
        local_total = math.fsum(local_weights)
        conditional[severity] = {"candidate_ids": [candidates[i]["candidate_id"] for i in indices],
                                 "weights": [value / local_total for value in local_weights]}
    discrepancies = [abs(row["value"] - value) / row["working_sigma"] for values in predictions
                     for row, value in zip(panel["observations"], values)]
    raw_by_channel = {}
    for values in predictions:
        for row, value in zip(panel["observations"], values):
            channel = row["channel_id"]
            raw_by_channel[channel] = max(raw_by_channel.get(channel, 0.), abs(row["value"] - value))
    return {"candidate_ids": [candidate["candidate_id"] for candidate in candidates],
            "prior_weights": [1. / len(candidates)] * len(candidates),
            "posterior_weights": weights, "log_likelihood": likelihoods,
            "candidate_observation_predictions": predictions,
            "effective_support": 1. / math.fsum(value * value for value in weights),
            "conditional_recovery_weights": conditional,
            "maximum_observation_discrepancy": max(discrepancies, default=0.),
            "maximum_raw_discrepancy_by_channel": raw_by_channel,
            "targets_by_candidate": [candidate_targets(candidate, panel["issue_time_s"],
                                                       config, base_design) for candidate in candidates]}


def weighted_atom_crps(atoms, weights, truth):
    """Proper score of the finite weighted CDF, not a corrected ensemble statistic."""
    first = math.fsum(weight * abs(atom - truth) for atom, weight in zip(atoms, weights))
    second = math.fsum(weights[i] * weights[j] * abs(atoms[i] - atoms[j])
                       for i in range(len(atoms)) for j in range(i))
    return first - second


def weighted_cdf_interval(atoms, weights):
    pairs = sorted(zip(atoms, weights))
    def quantile(probability):
        cumulative = 0.
        for atom, weight in pairs:
            cumulative += weight
            if cumulative >= probability:
                return float(atom)
        return float(pairs[-1][0])
    return [quantile(.025), quantile(.975)]


def score_predictions(target_atoms, weights, truths):
    """Equal semantic components, with no reweighting around missing truth."""
    if len(target_atoms) != len(weights) or not math.isclose(math.fsum(weights), 1., abs_tol=1e-12):
        raise ValueError("finite target atoms and normalized weights must match")
    components = {}
    for component in ("state", "severity", "recovery"):
        truth_values = truths.get(component)
        expected = len(target_atoms[0][component])
        if (truth_values is None or len(truth_values) != expected
                or any(value is None for value in truth_values)):
            components[component] = {"status": "NOT_EVALUABLE", "mean_crps": None, "targets": []}
            continue
        rows = []
        for index, truth in enumerate(truth_values):
            atoms = [candidate[component][index] for candidate in target_atoms]
            interval = weighted_cdf_interval(atoms, weights)
            rows.append({"target_index": index, "truth": float(truth),
                         "crps": weighted_atom_crps(atoms, weights, truth),
                         "central_95_interval": interval,
                         "truth_in_interval": bool(interval[0] <= truth <= interval[1]),
                         "predictive_mean": math.fsum(atom * weight for atom, weight in zip(atoms, weights))})
        components[component] = {"status": "EVALUABLE", "targets": rows,
                                 "mean_crps": math.fsum(row["crps"] for row in rows) / expected}
    evaluable = all(component["status"] == "EVALUABLE" for component in components.values())
    return {"status": "EVALUABLE" if evaluable else "NOT_EVALUABLE",
            "component_scores": components, "semantic_component_weights": [1 / 3] * 3,
            "three_component_crps": (math.fsum(component["mean_crps"] for component in components.values()) / 3
                                     if evaluable else None)}
