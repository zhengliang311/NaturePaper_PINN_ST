"""Exact issue-visible observation callbacks for a causal serial LTM prefix.

This module prepares profiles and observation arithmetic. It does not load
datasets, generate evaluation targets, or solve traffic on import.
"""
from __future__ import annotations

from fractions import Fraction as Q

from .finite_supply_measurement import causal_count, cumulative_value
from ..physics.serial_signal_reference import RateProfile, RateSegment, SerialDesign
from ..physics.supply_probability import log_observation_likelihood


PANEL_FIELDS = {"issue_time_s", "design_id", "report", "observations",
                "phase_history", "known_fixed_timing_plan"}
OBSERVATION_FIELDS = {"channel_id", "kind", "observed_at_s", "available_at_s", "revised_at_s",
    "node_index", "interval_start_s", "segment_index", "left_m", "right_m", "sampling_model",
    "working_sigma", "value"}


def validate_visible_panel(panel):
    """Require the existing inference-only panel and its original visible clocks."""
    if set(panel) != PANEL_FIELDS:
        raise ValueError("panel contains fields outside the inference-only interface")
    issue = Q(str(panel["issue_time_s"]))
    report = panel["report"]
    if (Q(str(report["available_at_s"])) > issue
            or ("observed_at_s" in report and Q(str(report["observed_at_s"])) > issue)):
        raise ValueError("report was not available at issue time")
    for row in panel["observations"]:
        if set(row) - OBSERVATION_FIELDS:
            raise ValueError("observation contains fields outside the measurement interface")
        observed, available = Q(str(row["observed_at_s"])), Q(str(row["available_at_s"]))
        revised = row.get("revised_at_s")
        if observed > issue or available > issue or (revised is not None and Q(str(revised)) > issue):
            raise ValueError("future observation or revision in the visible panel")
        if row["kind"] == "COUNT_INCREMENT":
            if not Q(0) <= Q(str(row["interval_start_s"])) < observed:
                raise ValueError("count increment needs its original positive interval")
        elif row["kind"] != "SPATIAL_MEAN_DENSITY":
            raise ValueError("unsupported issue-visible observation")
    for row in panel["phase_history"]:
        if (Q(str(row["end_s"])) > issue or Q(str(row["observed_at_s"])) > issue
                or Q(str(row["available_at_s"])) > issue):
            raise ValueError("future executed phase in the visible panel")


def select_inputs(contents, config):
    """Select canonical tune inputs only; labels and additional fields are rejected."""
    selected = {}
    for row in contents["panels"]:
        if row["event_id"] != config["event_id"]:
            continue
        if set(row) != {"event_id", "role", "issue_time_s", "design_id", "observation_panel"}:
            raise ValueError("inference input contains non-input fields")
        key = str(row["issue_time_s"]), row["design_id"]
        panel = row["observation_panel"]
        if row["role"] != "tune" or key in selected:
            raise ValueError("canonical tune input role or duplication differs")
        if Q(str(panel["issue_time_s"])) != Q(key[0]) or panel["design_id"] != key[1]:
            raise ValueError("panel issue time or observation scheme differs")
        validate_visible_panel(panel)
        selected[key] = panel
    expected = {(t, d) for t in config["issue_times_s"] for d in config["observation_designs"]}
    if set(selected) != expected:
        raise ValueError("canonical input panel set differs")
    return selected


def panel_prefix_horizon(panel):
    """A count's observed_at is its interval end in the original data schema."""
    validate_visible_panel(panel)
    if not panel["observations"]:
        raise ValueError("the declared prefix comparison requires visible observations")
    horizon = max(Q(str(row["observed_at_s"])) for row in panel["observations"])
    if horizon <= 0:
        raise ValueError("causal prefix must have positive duration")
    return horizon


def issue_prefix_horizons(panels):
    """One shared prefix per issue covers both predeclared observation schemes."""
    horizons = {}
    for (issue, _scheme), panel in panels.items():
        horizons[issue] = max(horizons.get(issue, Q(0)), panel_prefix_horizon(panel))
    return horizons


def truncate_profile(profile, horizon):
    horizon = Q(str(horizon))
    if not 0 < horizon <= profile.end:
        raise ValueError("prefix horizon lies outside the prescribed rate profile")
    return RateProfile(tuple(RateSegment(s.start, min(s.end, horizon), s.rate)
                             for s in profile.segments if s.start < horizon))


def supply_stages(parameters, horizon):
    """Clip only the prescribed supply history, not any observed clock or value."""
    onset, t1, t2 = (Q(parameters[key]) for key in ("onset_s", "t1_s", "t2_s"))
    a0, a1, horizon = Q(parameters["a0"]), Q(parameters["a1"]), Q(str(horizon))
    if not 0 < onset < t1 < t2 or not 0 <= a0 <= a1 <= 1 or horizon <= 0:
        raise ValueError("supply stages are not a legal ordered restoration history")
    cuts = [Q(0), onset, t1, t2, max(horizon, t2 + 1)]
    return [{"start_s": str(a), "end_s": str(min(b, horizon)), "capacity_fraction": str(rate)}
            for a, b, rate in zip(cuts[:-1], cuts[1:], (Q(1), a0, a1, Q(1))) if a < horizon]


def build_supply_design(reference, parameters, horizon):
    """Same links and signal permission; only internal capacity and horizon change."""
    horizon = Q(str(horizon))
    if not 0 < horizon <= reference.horizon:
        raise ValueError("causal supply design exceeds the full reference horizon")
    caps = [truncate_profile(profile, horizon) for profile in reference.node_caps]
    stages = supply_stages(parameters, horizon)
    caps[3] = RateProfile(tuple(RateSegment(Q(s["start_s"]), Q(s["end_s"]),
        reference.links[0].capacity * Q(s["capacity_fraction"])) for s in stages))
    return SerialDesign(reference.links, tuple(caps), horizon, reference.signal_nodes), stages


def exact_observation_means(record, panel, base):
    """No targets or future observations enter this exact measurement operator."""
    validate_visible_panel(panel)
    if Q(record["completed_until_s"]) < panel_prefix_horizon(panel):
        raise ValueError("physical prefix does not cover the required observed time")
    means = []
    for row in panel["observations"]:
        time = row["observed_at_s"]
        if row["kind"] == "COUNT_INCREMENT":
            curve = record["boundaries"][row["node_index"]]
            means.append(cumulative_value(curve, time) - cumulative_value(curve, row["interval_start_s"]))
        else:
            i, left, right = (row[key] for key in ("segment_index", "left_m", "right_m"))
            if Q(str(right)) <= Q(str(left)):
                raise ValueError("density zone requires positive length")
            means.append((causal_count(record, i, time, left, base)
                          - causal_count(record, i, time, right, base)) / (Q(str(right)) - Q(str(left))))
    return means


def prefix_likelihood(record, panel, base, *, sigma, jam_density):
    """The original Poisson and truncated-normal likelihood, without forecasting."""
    means = exact_observation_means(record, panel, base)
    return means, log_observation_likelihood(panel["observations"], list(map(float, means)),
                                            sigma=sigma, jam_density=jam_density)
