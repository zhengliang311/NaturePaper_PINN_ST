#!/usr/bin/env python3
"""Paper 1 v25.0 Experiment V25-1: Arm B Cancel-Only Decomposition, True Online Policy-Continuation
Counterfactuals, Controller-Lagged Guard Diagnostics, and Executed Metering Green-Time Delta.

Pre-registered in `docs/first_paper_v25_pre_registered_protocol_and_revision_plan_2026-12-19.md`.
Evaluates 4 arms on ALL 60 locked independent 4-shift histories (`bcn1875_b0`, `slc_b0`, `slc_b20`,
`traj_id = 1..20`; Eclipse SUMO 1.25.0):

  1. `Mondrian_Aug_IPW20` (`P`): verified against archived `v12` shift delays (`<= 1e-4`) and exact
     actions across ALL 60/60 histories, recording exact 1-s executed metering green seconds for
     paired event-by-event `Delta_green_s_meter` contrasts.
  2. `Cancel_Only_PreAct_IPW20` (`B`, Astra §§12 & 22 intermediate arm):
     - Identical actuation gating to `G`: cancels holdout withholding on drawn pre-70 s `{1}` hits
       (`acted = True, probed = False` at `t_0 + 70 s`).
     - Identical feedback-weighting rule to `P`: `not is_s1 -> w = 1.0`, `is_s1 & pending_probe ->
       w = 1/q = 5.0` (strictly causal since pre-70 s hit is observed by `t_0 + 70 s`), `is_s1 & not
       pending_probe -> censored`.
     - Yields exact per-history additive decomposition `(G - P) = (B - P) + (G - B)` separating pure
       withholding cancellation (`B - P`) from feedback reweighting (`G - B`).
  3. `Cond_PreAct_Gated_IPW20` (`G`): cancels redundant probes AND logs all pre-70 s `{1}` hits with
     unit weight `w = 1.0` and unresolved drawn probes with `w = 5.0`.
  4. `Censored_PreAct_Obs` (`S`): never probes (`acted = is_s1`), logs non-metered and pre-70 s hits
     with `w = 1.0`.

Closes Astra v24 §§05-07, 11-12, 16:
  - True online live policy-continuation counterfactual (`y_true_online_pi_cont`, verifying `<= 1e-9`
    fork parity on `(p_hat, a0, a1)` and re-running online prediction/conformal/gating at all later
    slots `j > si` inside `hor_i`), audited event-by-event against `y_fixed_future_pi_cont`,
    `y_exact_pi0`, and `y_base_0bar`.
  - Exact 10-s controller-lagged `obs["up_rho"]` and `hd_lagged` at `t_0 + 70 s` alongside
    instantaneous `up_rho_inst_at_t70`, plus exact ground-truth executed affected-main green seconds
    (`exec_main_g_s`) and commanded cut-active seconds on every cancelled probe and every shift.
  - Fixed small-sample Wilcoxon (`n_nz == 0 -> None / "—"`, `1 <= n_nz <= 50` no ties -> exact
    enumeration, so `n_nz = 2` same-sign gives exact `P = 0.5000`).
  - Complete public 20-history paired shift-mean vectors (`F, A, C, S, P, B, G`, total & all active
    approach classes), direct `G - A` and `G - F` simultaneous Bonferroni CIs, and exact Fieller
    95% CI for `(P - G) / (P - C)`.
"""

from __future__ import annotations

import argparse
from collections import deque
import copy
import heapq
import json
import math
from pathlib import Path
import shutil
import sys
import tempfile
import time
from typing import Any

import numpy as np
from scipy.stats import t as student_t, wilcoxon

_HERE = Path(__file__).resolve().parent
for _cand in (
    _HERE,
    _HERE.parent / "v24_closure",
    _HERE.parent / "v14_closure",
    _HERE.parent / "v13_closure",
    _HERE.parent / "v12_closure",
    _HERE.parent / "v10_closure",
    _HERE.parent / "v8_audit",
    Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage/scripts"),
):
    if _cand.exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

import run_v8_r3_faithful_sumo_worker as v8  # noqa: E402
import run_v10_r2_movement_and_ppv_worker as r2  # noqa: E402
import run_v10_r3_same_clock_worker as r3  # noqa: E402
import run_v12_c1_causal_bifurcation_worker as c12  # noqa: E402
import run_v13_c_exact_causal_worker as c13  # noqa: E402

RUN_ARMS = (
    "Mondrian_Aug_IPW20",
    "Cancel_Only_PreAct_IPW20",
    "Cond_PreAct_Gated_IPW20",
    "Censored_PreAct_Obs",
)
PREACT_ARMS = (
    "Cancel_Only_PreAct_IPW20",
    "Cond_PreAct_Gated_IPW20",
    "Censored_PreAct_Obs",
)
STRATA_ALL = ("bcn1875_b0", "slc_b0", "slc_b20")
SG_KEYS = ("main_affected", "main_opposing", "crit_cross", "upstream_cross", "downstream_cross", "bypass_diverted")


def configure_sumo_bin() -> str:
    sb, _ = v8.configure_sumo_runtime("", "", "")
    return sb


def _fb_weight_for_arm(arm: str, is_s1: bool, acted: bool, probed: bool, pending_probe: bool, preact_hit: bool) -> float | None:
    """Single source of truth for strictly causal feedback weights across all arms."""
    if arm == "Mondrian_Aug_Censored":
        return 1.0 if (not acted) else None
    if arm == "Mondrian_Aug_IPW20":
        if not is_s1:
            return 1.0
        return (1.0 / c12.Q_PROBE_LOCKED) if probed else None
    if arm == "Cancel_Only_PreAct_IPW20":
        # Identical feedback-weighting rule to Mondrian_Aug_IPW20, strictly causal because
        # preact_hit is already observed by t_act = t_0 + 70 s regardless of metering!
        if not is_s1:
            return 1.0
        return (1.0 / c12.Q_PROBE_LOCKED) if pending_probe else None
    if arm == "Cond_PreAct_Gated_IPW20":
        if not is_s1:
            return 1.0
        if preact_hit:
            return 1.0
        return (1.0 / c12.Q_PROBE_LOCKED) if probed else None
    if arm == "Censored_PreAct_Obs":
        if (not acted) or preact_hit:
            return 1.0
        return None
    raise ValueError(f"Unknown arm: {arm}")


def _resolve_preact_decision(arm: str, is_s1: bool, pending_probe: bool, preact_hit: bool) -> tuple[bool, bool, bool]:
    """Return `(acted, probed, cancelled_preact_probe)` at `t_act = t_0 + 70 s`."""
    if arm == "Censored_PreAct_Obs":
        return bool(is_s1), False, False
    if arm in ("Cancel_Only_PreAct_IPW20", "Cond_PreAct_Gated_IPW20"):
        if not is_s1:
            return False, False, False
        if preact_hit:
            return True, False, bool(pending_probe)
        if pending_probe:
            return False, True, False
        return True, False, False
    raise ValueError(f"Not a pre-actuation arm: {arm}")


def _run_fixed_action_branch_y(
    sumo_bin: str, st: dict, cfg: dict, spec: dict, rou_p: Path,
    seed: int, evs: list[dict], target_si: int, action_vec: tuple[int, int, int, int],
    live_ep: str,
) -> tuple[int, int, int, int]:
    """Fixed-action-vector common-prefix `[0, hor]` SUMO rollout (`pi_0` and `fixed_future_pi_cont`)."""
    import traci
    elen, elan = st["edge_len_m"], st["edge_lanes_net"]
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)
    t_0 = int(evs[target_si]["t_0"])
    t_issue = int(evs[target_si]["t_issue"])
    hor = min(c12.SHIFT_END_S - 1, t_0 + c12.LABEL_HORIZON_S)
    cmd = [
        sumo_bin, "-n", st["net_path"], "-r", str(rou_p),
        "--step-length", "1.0", "--time-to-teleport", "-1",
        "--collision.action", "warn", "--seed", str(seed),
        "--no-warnings", "true", "--no-step-log", "true",
    ]
    c13._traci_start_safe(traci, cmd)
    col = tel = 0
    y_hit = 0
    consec = 0
    try:
        ctrls = {
            tid: v8.FairNEMAControllerV8(
                tid, st["masks"][tid], spec["cycle_s"], spec["g_main"], spec["g_cross"],
                spec["yellow_s"], spec["allred_s"], spec["g_min"],
            )
            for _, tid, _ in spec["tls_ordered"]
        }
        valid_e = set(traci.edge.getIDList())
        blk_e = spec["block_edge"]
        crit_es = [e for e in spec["crit_block_edges"] if e in valid_e]
        up_es = [e for e in spec["upstream_guard_edges"] if e in valid_e]
        all_mon = set(crit_es) | set(up_es) | {blk_e}
        entry_lanes = int(elan[crit_es[0]])
        all_lanes = list(spec["block_lanes"])
        orig_spds = {f"{blk_e}_{li}": float(traci.lane.getMaxSpeed(f"{blk_e}_{li}")) for li in all_lanes}
        v_ff = float(np.mean(list(orig_spds.values()))) if orig_spds else 13.89
        zone_tids = set(spec["tls_mp_edges"].keys())
        meter_list = list(spec["meter_tls"])
        local_tid = spec["local_tls"]
        hold_sawh = int(cfg["hold_sawh_s"])
        buf: deque[dict[str, float]] = deque(maxlen=11)
        active_det = None
        hold_until = -1

        for t in range(hor + 1):
            blk_n = 0
            for ev in evs:
                if ev["t_0"] <= t < ev["t_0"] + ev["dur_s"]:
                    blk_n = max(blk_n, int(ev["n_blk"]))
            if any(t == ev["t_0"] or t == ev["t_0"] + ev["dur_s"] for ev in evs):
                for li in all_lanes:
                    traci.lane.setMaxSpeed(f"{blk_e}_{li}", 0.001 if li < blk_n else orig_spds[f"{blk_e}_{li}"])
            ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon}
            _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, up_es)
            _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, crit_es)
            _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [blk_e])
            blk_spd = float(traci.edge.getLastStepMeanSpeed(blk_e))
            blk_halt = float(traci.edge.getLastStepHaltingNumber(blk_e))

            if t_issue < t <= hor and y_hit == 0:
                epm = c12.measure_corridor_endpoints(traci, crit_es, elen, blk_e, entry_lanes)
                if live_ep == "y_conn_25m" and epm["conn_hit"]:
                    y_hit = 1
                    break
                elif live_ep == "y_conn_sust5s":
                    consec = (consec + 1) if epm["conn_hit"] else 0
                    if consec >= 5:
                        y_hit = 1
                        break

            for si, ev in enumerate(evs):
                if t == ev["t_act"] and bool(action_vec[si]):
                    active_det = r3.CausalClearanceDetector(
                        t_0=ev["t_0"], t_act=ev["t_act"], v_ff=v_ff,
                        min_active_s=30, confirm_s=15, max_cap_s=660,
                    )
            buf.append({"up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt})
            obs = buf[0]
            active_inc = False
            if active_det is not None:
                if active_det.update(t, obs["blk_spd"], obs["blk_rho"], obs["blk_halt"]):
                    hold_until = max(hold_until, t + hold_sawh)
                    active_det = None
                else:
                    active_inc = True
            in_hold = (not active_inc) and (t < hold_until)
            c12._apply_sawh_step(traci, spec, cfg, ctrls, zone_tids, meter_list, local_tid, obs, active_inc, in_hold, params, enable_meter=True)
            traci.simulationStep()
            col += int(traci.simulation.getCollidingVehiclesNumber())
            tel += int(traci.simulation.getStartingTeleportNumber())
        sv = sum(c.safety_violations for c in ctrls.values())
    finally:
        traci.close()
    return int(y_hit), int(col), int(tel), int(sv)


def _run_true_online_pi_cont_y(
    sumo_bin: str, st: dict, cfg: dict, sb: dict, spec: dict, rou_p: Path,
    seed: int, abs_off: float, evs: list[dict], target_si: int, arm: str,
    prefix_actions: list[bool], parent_target_meta: dict[str, Any],
    a0_shift_start: float, a1_shift_start: float, fb_heap_shift_start: list[tuple[float, int, float, float]],
    live_ep: str,
) -> dict[str, Any]:
    """TRUE live online policy-continuation rollout (`Astra §11`).

    Replays `t = 0..hor_target` from clean shift start:
      - Slots `j < target_si`: follows exact parent prefix & feedback heap.
      - Slot `j == target_si`: asserts exact `<= 1e-9` fork parity on `(p_hat, a0, a1)` at `t_issue`,
        then intervenes `do(A_i = 0)` (`acted = False`; for IPW arms `B`/`G` on an unresolved metered
        `{1}` alert this equals flipping the probe coin `probe_i = 1`, pushing `w = 1/q = 5.0` upon
        maturity; for `S` no probe weight exists -> `w = None`).
      - Slots `j > target_si` inside `hor_target`: re-runs the FULL live online policy (`fb_heap`
        pops, `s10` feature extraction, logistic `p_hat`, augmented Mondrian quantiles, live 1-s
        pre-actuation monitoring over `(t_0 + 60, t_0 + 70]`, and exact arm decision at `t_act`).
    """
    import traci
    elen, elan = st["edge_len_m"], st["edge_lanes_net"]
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)
    lr_m = sb["logreg"]
    s0_cal = np.asarray(sb["cal_s0_sorted"], dtype=np.float64)
    s1_cal = np.asarray(sb["cal_s1_sorted"], dtype=np.float64)

    a0 = float(a0_shift_start)
    a1 = float(a1_shift_start)
    fb_heap = list(fb_heap_shift_start)
    heapq.heapify(fb_heap)

    hor_t = min(c12.SHIFT_END_S - 1, int(evs[target_si]["t_0"]) + c12.LABEL_HORIZON_S)
    cmd = [
        sumo_bin, "-n", st["net_path"], "-r", str(rou_p),
        "--step-length", "1.0", "--time-to-teleport", "-1",
        "--collision.action", "warn", "--seed", str(seed),
        "--no-warnings", "true", "--no-step-log", "true",
    ]
    c13._traci_start_safe(traci, cmd)
    col = tel = 0
    prefix_p_diff = 0.0
    later_actions_map: dict[int, bool] = {}

    try:
        ctrls = {
            tid: v8.FairNEMAControllerV8(
                tid, st["masks"][tid], spec["cycle_s"], spec["g_main"], spec["g_cross"],
                spec["yellow_s"], spec["allred_s"], spec["g_min"],
            )
            for _, tid, _ in spec["tls_ordered"]
        }
        valid_e = set(traci.edge.getIDList())
        blk_e = spec["block_edge"]
        crit_es = [e for e in spec["crit_block_edges"] if e in valid_e]
        up_es = [e for e in spec["upstream_guard_edges"] if e in valid_e]
        cr_es = [e for e in spec["crit_cross_edges"] if e in valid_e]
        opp_es = [e for e in spec.get("opp_block_edges", []) if e in valid_e]
        entry_lanes = int(elan[crit_es[0]])
        all_lanes = list(spec["block_lanes"])
        n_tot_l = len(all_lanes)
        orig_spds = {f"{blk_e}_{li}": float(traci.lane.getMaxSpeed(f"{blk_e}_{li}")) for li in all_lanes}
        v_ff = float(np.mean(list(orig_spds.values()))) if orig_spds else 13.89
        all_mon = set(crit_es) | set(up_es) | set(cr_es) | set(opp_es) | {blk_e}
        zone_tids = set(spec["tls_mp_edges"].keys())
        meter_list = list(spec["meter_tls"])
        local_tid = spec["local_tls"]
        hold_sawh = int(cfg["hold_sawh_s"])

        acc = {k: 0.0 for k in ("blk_occ", "blk_spd", "blk_halt", "crit_occ", "crit_spd", "crit_halt", "up_occ", "up_spd", "opp_occ", "cross_occ")}
        acc_n = 0
        s10: list[dict[str, float]] = []
        buf: deque[dict[str, float]] = deque(maxlen=11)
        active_det = None
        hold_until = -1

        ev_state: dict[int, dict[str, Any]] = {}
        ev_thit: list[int | None] = [None] * c12.N_EVENTS_PER_SHIFT
        ev_consec: list[int] = [0] * c12.N_EVENTS_PER_SHIFT
        ev_pushed: set[int] = set()
        ev_pending_probe: dict[int, bool] = {}

        for t in range(hor_t + 1):
            blk_n_now = 0
            for ev in evs:
                if ev["t_0"] <= t < ev["t_0"] + ev["dur_s"]:
                    blk_n_now = max(blk_n_now, int(ev["n_blk"]))
            if any(t == ev["t_0"] or t == ev["t_0"] + ev["dur_s"] for ev in evs):
                for li in all_lanes:
                    traci.lane.setMaxSpeed(f"{blk_e}_{li}", 0.001 if li < blk_n_now else orig_spds[f"{blk_e}_{li}"])

            ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon}
            _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, up_es)
            _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, crit_es)
            _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [blk_e])
            blk_spd = float(traci.edge.getLastStepMeanSpeed(blk_e))
            blk_halt = float(traci.edge.getLastStepHaltingNumber(blk_e))

            epm = c12.measure_corridor_endpoints(traci, crit_es, elen, blk_e, entry_lanes)
            for si, ev in enumerate(evs):
                hor = min(c12.SHIFT_END_S - 1, ev["t_0"] + c12.LABEL_HORIZON_S)
                if ev["t_issue"] < t <= hor and ev_thit[si] is None:
                    if live_ep == "y_conn_25m" and epm["conn_hit"]:
                        ev_thit[si] = t
                    elif live_ep == "y_conn_sust5s":
                        ev_consec[si] = (ev_consec[si] + 1) if epm["conn_hit"] else 0
                        if ev_consec[si] >= 5:
                            ev_thit[si] = t

            # Early stop as soon as target slot hits!
            if ev_thit[target_si] is not None:
                break

            # Resolve act/probed at t_act causally!
            for si, ev in enumerate(evs):
                if t == ev["t_act"] and si in ev_state:
                    es = ev_state[si]
                    preact_hit = bool(ev_thit[si] is not None)
                    es["preact_hit"] = preact_hit
                    pend = bool(ev_pending_probe.get(si, False))
                    if si < target_si:
                        acted, probed, _ = _resolve_preact_decision(arm, es["is_s1"], pend, preact_hit)
                        assert acted == bool(prefix_actions[si]), f"True-cont prefix action mismatch at slot {si}"
                    elif si == target_si:
                        # Intervene do(A_i = 0) on unresolved metered event
                        acted = False
                        probed = bool((arm in ("Cancel_Only_PreAct_IPW20", "Cond_PreAct_Gated_IPW20")) and es["is_s1"] and (not preact_hit))
                        if probed:
                            ev_pending_probe[si] = True
                    else:
                        # Live online continuation under arm's true policy!
                        acted, probed, _ = _resolve_preact_decision(arm, es["is_s1"], pend, preact_hit)
                        later_actions_map[si] = bool(acted)
                    es["acted"] = acted
                    es["probed"] = probed
                    if acted:
                        active_det = r3.CausalClearanceDetector(
                            t_0=ev["t_0"], t_act=ev["t_act"], v_ff=v_ff,
                            min_active_s=30, confirm_s=15, max_cap_s=660,
                        )

            # Feedback pushing (identical timing to live rollout: wait until t >= t_act)
            for si, ev in enumerate(evs):
                hor = min(c12.SHIFT_END_S - 1, ev["t_0"] + c12.LABEL_HORIZON_S)
                if si in ev_state and si not in ev_pushed:
                    if t < ev["t_act"]:
                        continue
                    m_pos = ev_thit[si] is not None
                    m_neg = t >= hor
                    if m_pos or m_neg:
                        es = ev_state[si]
                        y_obs = 1 if m_pos else 0
                        abs_av = abs_off + float(ev_thit[si] if m_pos else hor)
                        err = 0.0 if ((y_obs == 0 and es["in0"]) or (y_obs == 1 and es["in1"])) else 1.0
                        if si == target_si and arm == "Censored_PreAct_Obs":
                            # Under forced holdout of a metered censored alert, no probe weight exists (same as v13)
                            w_p = None
                        else:
                            w_p = _fb_weight_for_arm(
                                arm, es["is_s1"], es["acted"], es["probed"],
                                bool(ev_pending_probe.get(si, False)), bool(es["preact_hit"]),
                            )
                        if w_p is not None:
                            heapq.heappush(fb_heap, (abs_av, y_obs, err, float(w_p)))
                        ev_pushed.add(si)

            crit_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in crit_es]))
            crit_halt = float(sum(traci.edge.getLastStepHaltingNumber(e) for e in crit_es))
            up_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in up_es]))
            _, _, cr_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, cr_es)
            _, _, opp_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, opp_es) if opp_es else (0, 0, 0.0, 0, 0)
            acc["blk_occ"] += blk_rho; acc["blk_spd"] += blk_spd; acc["blk_halt"] += blk_halt
            acc["crit_occ"] += crit_rho; acc["crit_spd"] += crit_spd; acc["crit_halt"] += crit_halt
            acc["up_occ"] += up_rho; acc["up_spd"] += up_spd; acc["opp_occ"] += opp_rho; acc["cross_occ"] += cr_rho
            acc_n += 1
            if acc_n == 10 or any(t == ev["t_issue"] for ev in evs):
                r10 = {k: acc[k] / acc_n for k in acc}
                r10["t_end"] = float(t)
                r10["still_blk"] = 1.0 if blk_n_now > 0 else 0.0
                s10.append(r10)
                for k in acc:
                    acc[k] = 0.0
                acc_n = 0

            for si, ev in enumerate(evs):
                if t == ev["t_issue"]:
                    abs_now = abs_off + float(t)
                    while fb_heap and fb_heap[0][0] <= abs_now:
                        _, yy, ee, ww = heapq.heappop(fb_heap)
                        if yy == 0:
                            a0 = float(np.clip(a0 + c12.GAMMA_LOCKED * ww * (c12.ALPHA_TARGET - ee), c12.CLIP_LO, c12.CLIP_HI))
                        else:
                            a1 = float(np.clip(a1 + c12.GAMMA_LOCKED * ww * (c12.ALPHA_TARGET - ee), c12.CLIP_LO, c12.CLIP_HI))
                    ff = r3.extract_causal_features_at_issue(s10, t_0=ev["t_0"], t_issue=ev["t_issue"], n_blk=ev["n_blk"], cycle_s=int(spec["cycle_s"]))
                    ff[0] = float(ev["n_blk"]) / float(n_tot_l)
                    p_hat = c12._pred_lr(lr_m, ff)
                    q0 = float(c12.conformal_quantile_standard_augmented(s0_cal, a0))
                    q1 = float(c12.conformal_quantile_standard_augmented(s1_cal, a1))
                    in0 = bool(p_hat <= q0)
                    in1 = bool((1.0 - p_hat) <= q1)
                    is_s1 = bool((not in0) and in1)
                    if si == target_si:
                        prefix_p_diff = abs(round(p_hat, 5) - float(parent_target_meta["p_hat"]))
                        assert prefix_p_diff <= 1e-9, f"True-cont fork p_hat mismatch at slot {si}: {p_hat} vs {parent_target_meta['p_hat']}"
                        assert abs(round(a0, 5) - float(parent_target_meta["a0_at_issue"])) <= 1e-9, f"Fork a0 mismatch: {a0} vs {parent_target_meta['a0_at_issue']}"
                        assert abs(round(a1, 5) - float(parent_target_meta["a1_at_issue"])) <= 1e-9, f"Fork a1 mismatch: {a1} vs {parent_target_meta['a1_at_issue']}"
                    ev_pending_probe[si] = bool(is_s1 and float(ev["probe_u"]) < c12.Q_PROBE_LOCKED)
                    ev_state[si] = {"in0": in0, "in1": in1, "is_s1": is_s1, "acted": is_s1, "probed": False, "preact_hit": False}

            buf.append({"up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt})
            obs = buf[0]
            active_inc = False
            if active_det is not None:
                if active_det.update(t, obs["blk_spd"], obs["blk_rho"], obs["blk_halt"]):
                    hold_until = max(hold_until, t + hold_sawh)
                    active_det = None
                else:
                    active_inc = True
            in_hold = (not active_inc) and (t < hold_until)
            c12._apply_sawh_step(traci, spec, cfg, ctrls, zone_tids, meter_list, local_tid, obs, active_inc, in_hold, params, enable_meter=True)
            traci.simulationStep()
            col += int(traci.simulation.getCollidingVehiclesNumber())
            tel += int(traci.simulation.getStartingTeleportNumber())
        sv = sum(c.safety_violations for c in ctrls.values())
    finally:
        traci.close()

    return {
        "y_true_online": 1 if ev_thit[target_si] is not None else 0,
        "later_actions_map": later_actions_map,
        "prefix_p_diff": float(prefix_p_diff),
        "collisions": int(col),
        "teleports": int(tel),
        "safety_violations": int(sv),
    }


def run_one_arm_trajectory(
    sumo_bin: str, st: dict, cfg: dict, sb: dict, stratum: str, traj_id: int,
    bf: float, arm: str, base_y_map: dict[int, int],
) -> dict[str, Any]:
    import traci
    shifts = c12.build_traj_shifts(stratum, traj_id)
    live_ep = str(sb["endpoint"])
    lr_m = sb["logreg"]
    s0_cal = np.asarray(sb["cal_s0_sorted"], dtype=np.float64)
    s1_cal = np.asarray(sb["cal_s1_sorted"], dtype=np.float64)
    elen, elan = st["edge_len_m"], st["edge_lanes_net"]
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)
    r_lo, r_hi = float(params["sawh_rho_lo"]), float(params["sawh_rho_hi"])
    g_m_nom = int(st["base_spec"]["g_main"])

    a0 = float(c12.ALPHA_TARGET)
    a1 = float(c12.ALPHA_TARGET)
    fb_heap: list[tuple[float, int, float, float]] = []
    shift_records = []
    event_records = []
    branch_col = branch_tel = branch_sv = 0
    n_branch_replays = 0
    max_fork_p_diff = 0.0

    for sh_info in shifts:
        sh_idx = int(sh_info["shift_idx"])
        evs = sh_info["events"]
        seed = int(sh_info["seed"])
        lf = float(sh_info["load_factor"])
        abs_off = float((sh_idx - 1) * c12.SHIFT_END_S)
        spec = c12.scale_spec(st["base_spec"], cfg["main_vph"], lf, evs[0]["t_0"], evs[0]["dur_s"], c12.SHIFT_END_S)

        # Snapshot exact shift-start online state for true online policy-continuation replays!
        a0_shift_start = float(a0)
        a1_shift_start = float(a1)
        fb_heap_shift_start = list(fb_heap)

        tmpdir = Path(tempfile.mkdtemp(prefix=f"v25a_{stratum[:3]}_t{traj_id}_s{sh_idx}_{arm[:5]}_"))
        try:
            rou_p = tmpdir / "r.rou.xml"
            trip_p = tmpdir / "t.xml"
            summ_p = tmpdir / "s.xml"
            vehs = c12._gen_multi_demand(spec, st["byp"], st["trs"], seed, bf, evs, c12.SHIFT_END_S)
            v8.write_routes_xml_v8(rou_p, spec, st["byp"], st["trs"], vehs)
            veh_meta = {vid: (dep, brid, sg) for dep, vid, _, brid, sg in vehs}

            cmd = [
                sumo_bin, "-n", st["net_path"], "-r", str(rou_p),
                "--tripinfo-output", str(trip_p), "--tripinfo-output.write-unfinished", "true",
                "--summary-output", str(summ_p), "--step-length", "1.0",
                "--time-to-teleport", "-1", "--collision.action", "warn",
                "--seed", str(seed), "--no-warnings", "true", "--no-step-log", "true",
            ]
            c13._traci_start_safe(traci, cmd)
            col = tel = 0
            cap_exits = 0
            ev_state: dict[int, dict[str, Any]] = {}
            ev_thit: list[int | None] = [None] * c12.N_EVENTS_PER_SHIFT
            ev_consec: list[int] = [0] * c12.N_EVENTS_PER_SHIFT
            ev_pushed: set[int] = set()
            ev_pending_probe: dict[int, bool] = {}

            # Executed metering green-second & commanded cut tracking
            meter_cmd_cut_active_s_shift = 0
            meter_exec_g_at_tact: dict[int, int] = {}
            local_exec_g_at_tact: dict[int, int] = {}
            ev_cmd_cut_active_s: list[int] = [0] * c12.N_EVENTS_PER_SHIFT
            ev_meter_exec_g_win: list[int | None] = [None] * c12.N_EVENTS_PER_SHIFT
            ev_local_exec_g_win: list[int | None] = [None] * c12.N_EVENTS_PER_SHIFT

            try:
                ctrls = {
                    tid: v8.FairNEMAControllerV8(
                        tid, st["masks"][tid], spec["cycle_s"], spec["g_main"], spec["g_cross"],
                        spec["yellow_s"], spec["allred_s"], spec["g_min"],
                    )
                    for _, tid, _ in spec["tls_ordered"]
                }
                valid_e = set(traci.edge.getIDList())
                blk_e = spec["block_edge"]
                crit_es = [e for e in spec["crit_block_edges"] if e in valid_e]
                up_es = [e for e in spec["upstream_guard_edges"] if e in valid_e]
                cr_es = [e for e in spec["crit_cross_edges"] if e in valid_e]
                opp_es = [e for e in spec.get("opp_block_edges", []) if e in valid_e]
                entry_lanes = int(elan[crit_es[0]])
                all_lanes = list(spec["block_lanes"])
                n_tot_l = len(all_lanes)
                orig_spds = {f"{blk_e}_{li}": float(traci.lane.getMaxSpeed(f"{blk_e}_{li}")) for li in all_lanes}
                v_ff = float(np.mean(list(orig_spds.values()))) if orig_spds else 13.89
                all_mon = set(crit_es) | set(up_es) | set(cr_es) | set(opp_es) | {blk_e}
                zone_tids = set(spec["tls_mp_edges"].keys())
                meter_list = list(spec["meter_tls"])
                local_tid = spec["local_tls"]
                hold_sawh = int(cfg["hold_sawh_s"])

                acc = {k: 0.0 for k in ("blk_occ", "blk_spd", "blk_halt", "crit_occ", "crit_spd", "crit_halt", "up_occ", "up_spd", "opp_occ", "cross_occ")}
                acc_n = 0
                s10: list[dict[str, float]] = []
                buf: deque[dict[str, float]] = deque(maxlen=11)
                active_det = None
                hold_until = -1

                for t in range(c12.SHIFT_END_S):
                    blk_n_now = 0
                    for ev in evs:
                        if ev["t_0"] <= t < ev["t_0"] + ev["dur_s"]:
                            blk_n_now = max(blk_n_now, int(ev["n_blk"]))
                    if any(t == ev["t_0"] or t == ev["t_0"] + ev["dur_s"] for ev in evs):
                        for li in all_lanes:
                            traci.lane.setMaxSpeed(f"{blk_e}_{li}", 0.001 if li < blk_n_now else orig_spds[f"{blk_e}_{li}"])

                    ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon}
                    _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, up_es)
                    _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, crit_es)
                    _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [blk_e])
                    blk_spd = float(traci.edge.getLastStepMeanSpeed(blk_e))
                    blk_halt = float(traci.edge.getLastStepHaltingNumber(blk_e))

                    epm = c12.measure_corridor_endpoints(traci, crit_es, elen, blk_e, entry_lanes)
                    for si, ev in enumerate(evs):
                        hor = min(c12.SHIFT_END_S - 1, ev["t_0"] + c12.LABEL_HORIZON_S)
                        if ev["t_issue"] < t <= hor and ev_thit[si] is None:
                            if live_ep == "y_conn_25m" and epm["conn_hit"]:
                                ev_thit[si] = t
                            elif live_ep == "y_conn_sust5s":
                                ev_consec[si] = (ev_consec[si] + 1) if epm["conn_hit"] else 0
                                if ev_consec[si] >= 5:
                                    ev_thit[si] = t

                    # Resolve act/probed at t_act BEFORE feedback pushing
                    for si, ev in enumerate(evs):
                        if t == ev["t_act"] and si in ev_state:
                            es = ev_state[si]
                            preact_hit = bool(ev_thit[si] is not None)
                            es["preact_hit_by_t70"] = preact_hit
                            es["up_rho_inst_at_t70"] = round(float(up_rho), 5)
                            es["prior_det_active_at_t70"] = bool(active_det is not None)
                            if arm in PREACT_ARMS:
                                pend = bool(ev_pending_probe.get(si, False))
                                acted, probed, can_p = _resolve_preact_decision(arm, es["is_s1"], pend, preact_hit)
                                es["acted"] = acted
                                es["probed"] = probed
                                es["cancelled_preact_probe"] = can_p
                            # Snapshot cumulative executed main green right BEFORE t_act step
                            meter_exec_g_at_tact[si] = int(sum(ctrls[tid].exec_main_g_s for tid in meter_list))
                            local_exec_g_at_tact[si] = int(ctrls[local_tid].exec_main_g_s)
                            if es["acted"]:
                                active_det = r3.CausalClearanceDetector(
                                    t_0=ev["t_0"], t_act=ev["t_act"], v_ff=v_ff,
                                    min_active_s=30, confirm_s=15, max_cap_s=660,
                                )

                    # Feedback pushing
                    for si, ev in enumerate(evs):
                        hor = min(c12.SHIFT_END_S - 1, ev["t_0"] + c12.LABEL_HORIZON_S)
                        if si in ev_state and si not in ev_pushed:
                            es = ev_state[si]
                            if arm in PREACT_ARMS and t < ev["t_act"]:
                                continue
                            m_pos = ev_thit[si] is not None
                            m_neg = t >= hor
                            if m_pos or m_neg:
                                y_obs = 1 if m_pos else 0
                                abs_av = abs_off + float(ev_thit[si] if m_pos else hor)
                                es["y_obs_sim"] = y_obs
                                es["abs_t_avail"] = abs_av
                                err = 0.0 if ((y_obs == 0 and es["in0"]) or (y_obs == 1 and es["in1"])) else 1.0
                                w_p = _fb_weight_for_arm(
                                    arm, es["is_s1"], es["acted"], es["probed"],
                                    bool(ev_pending_probe.get(si, False)), bool(es.get("preact_hit_by_t70")),
                                )
                                es["fb_weight_pushed"] = w_p
                                if w_p is not None:
                                    heapq.heappush(fb_heap, (abs_av, y_obs, err, float(w_p)))
                                ev_pushed.add(si)

                    crit_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in crit_es]))
                    crit_halt = float(sum(traci.edge.getLastStepHaltingNumber(e) for e in crit_es))
                    up_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in up_es]))
                    _, _, cr_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, cr_es)
                    _, _, opp_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, opp_es) if opp_es else (0, 0, 0.0, 0, 0)
                    acc["blk_occ"] += blk_rho; acc["blk_spd"] += blk_spd; acc["blk_halt"] += blk_halt
                    acc["crit_occ"] += crit_rho; acc["crit_spd"] += crit_spd; acc["crit_halt"] += crit_halt
                    acc["up_occ"] += up_rho; acc["up_spd"] += up_spd; acc["opp_occ"] += opp_rho; acc["cross_occ"] += cr_rho
                    acc_n += 1
                    if acc_n == 10 or any(t == ev["t_issue"] for ev in evs):
                        r10 = {k: acc[k] / acc_n for k in acc}
                        r10["t_end"] = float(t)
                        r10["still_blk"] = 1.0 if blk_n_now > 0 else 0.0
                        s10.append(r10)
                        for k in acc:
                            acc[k] = 0.0
                        acc_n = 0

                    for si, ev in enumerate(evs):
                        if t == ev["t_issue"]:
                            abs_now = abs_off + float(t)
                            n_pop = 0
                            while fb_heap and fb_heap[0][0] <= abs_now:
                                _, yy, ee, ww = heapq.heappop(fb_heap)
                                if yy == 0:
                                    a0 = float(np.clip(a0 + c12.GAMMA_LOCKED * ww * (c12.ALPHA_TARGET - ee), c12.CLIP_LO, c12.CLIP_HI))
                                else:
                                    a1 = float(np.clip(a1 + c12.GAMMA_LOCKED * ww * (c12.ALPHA_TARGET - ee), c12.CLIP_LO, c12.CLIP_HI))
                                n_pop += 1
                            ff = r3.extract_causal_features_at_issue(s10, t_0=ev["t_0"], t_issue=ev["t_issue"], n_blk=ev["n_blk"], cycle_s=int(spec["cycle_s"]))
                            ff[0] = float(ev["n_blk"]) / float(n_tot_l)
                            p_hat = c12._pred_lr(lr_m, ff)
                            q0 = float(c12.conformal_quantile_standard_augmented(s0_cal, a0))
                            q1 = float(c12.conformal_quantile_standard_augmented(s1_cal, a1))
                            in0 = bool(p_hat <= q0)
                            in1 = bool((1.0 - p_hat) <= q1)
                            is_s1 = bool((not in0) and in1)
                            is_emp = bool((not in0) and (not in1))
                            is_amb = bool(in0 and in1)
                            probed = False
                            act = False
                            if arm == "Mondrian_Aug_Censored":
                                act = is_s1
                            elif arm == "Mondrian_Aug_IPW20":
                                if is_s1 and float(ev["probe_u"]) < c12.Q_PROBE_LOCKED:
                                    probed = True
                                    act = False
                                else:
                                    act = is_s1
                                ev_pending_probe[si] = probed
                            elif arm in PREACT_ARMS:
                                ev_pending_probe[si] = bool(is_s1 and float(ev["probe_u"]) < c12.Q_PROBE_LOCKED)
                                act = is_s1  # provisional until t_act
                            ev_state[si] = {
                                "global_idx": int(ev["global_idx"]), "shift_idx": sh_idx, "regime": sh_info["regime"],
                                "slot": si, "t_0": int(ev["t_0"]), "dur_s": int(ev["dur_s"]), "n_blk": int(ev["n_blk"]),
                                "abs_t_issue": abs_now, "n_fb_popped": n_pop,
                                "a0_at_issue": round(a0, 5), "a1_at_issue": round(a1, 5),
                                "q0_at_issue": round(q0, 5), "q1_at_issue": round(q1, 5),
                                "p_hat": round(p_hat, 5),
                                "in0": in0, "in1": in1, "is_s1": is_s1, "is_empty": is_emp, "is_abstain_01": is_amb,
                                "probed": probed, "acted": act, "cancelled_preact_probe": False,
                                "preact_hit_by_t70": None,
                                "up_rho_inst_at_t70": None,
                                "up_rho_lagged_obs_at_t70": None,
                                "hd_lagged_at_t70": None,
                                "prior_det_active_at_t70": None,
                                "meter_cmd_cut_active_s_win": 0,
                                "meter_exec_main_g_s_win": None,
                                "local_exec_main_g_s_win": None,
                                "fb_weight_pushed": None, "y_obs_sim": None, "abs_t_avail": None,
                                "y_base_0bar": int(base_y_map[int(ev["global_idx"])]),
                                "y_exact_pi0": None,
                                "y_true_online_pi_cont": None,
                                "y_fixed_future_pi_cont": None,
                                "later_action_diff_vs_realized": False,
                            }

                    buf.append({"up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt})
                    obs = buf[0]

                    # Record EXACT 10-s lagged controller input obs["up_rho"] at t == ev["t_act"]!
                    for si, ev in enumerate(evs):
                        if t == ev["t_act"] and si in ev_state:
                            u_lag = float(obs["up_rho"])
                            hd_lag = max(0.0, min(1.0, (r_hi - u_lag) / (r_hi - r_lo)))
                            ev_state[si]["up_rho_lagged_obs_at_t70"] = round(u_lag, 5)
                            ev_state[si]["hd_lagged_at_t70"] = round(hd_lag, 5)

                    active_inc = False
                    if active_det is not None:
                        if active_det.update(t, obs["blk_spd"], obs["blk_rho"], obs["blk_halt"]):
                            if active_det.exit_reason == "safety_cap":
                                cap_exits += 1
                            hold_until = max(hold_until, t + hold_sawh)
                            active_det = None
                        else:
                            active_inc = True
                    in_hold = (not active_inc) and (t < hold_until)
                    c12._apply_sawh_step(traci, spec, cfg, ctrls, zone_tids, meter_list, local_tid, obs, active_inc, in_hold, params, enable_meter=True)

                    # Inspect exact commanded metering reduction right after _apply_sawh_step
                    any_meter_cut = any(
                        (ctrls[tid].g_aff_cur if ctrls[tid].dir_meter_active else ctrls[tid].g_main_cur) < g_m_nom
                        for tid in meter_list
                    )
                    if any_meter_cut:
                        meter_cmd_cut_active_s_shift += 1
                        for si, ev in enumerate(evs):
                            hor = min(c12.SHIFT_END_S - 1, ev["t_0"] + c12.LABEL_HORIZON_S)
                            if ev["t_act"] <= t <= hor:
                                ev_cmd_cut_active_s[si] += 1

                    traci.simulationStep()
                    col += int(traci.simulation.getCollidingVehiclesNumber())
                    tel += int(traci.simulation.getStartingTeleportNumber())

                    # Snapshot cumulative executed main green at window horizon hor
                    for si, ev in enumerate(evs):
                        hor = min(c12.SHIFT_END_S - 1, ev["t_0"] + c12.LABEL_HORIZON_S)
                        if t == hor and si in meter_exec_g_at_tact:
                            ev_meter_exec_g_win[si] = int(sum(ctrls[tid].exec_main_g_s for tid in meter_list)) - meter_exec_g_at_tact[si]
                            ev_local_exec_g_win[si] = int(ctrls[local_tid].exec_main_g_s) - local_exec_g_at_tact[si]

                max_g = max((ctrls[tid].max_link_cont_green for tid in zone_tids), default=0)
                sv = sum(c.safety_violations for c in ctrls.values())
                shift_meter_exec_g_s = int(sum(ctrls[tid].exec_main_g_s for tid in meter_list))
                shift_local_exec_g_s = int(ctrls[local_tid].exec_main_g_s)
            finally:
                traci.close()

            assert max_g <= cfg["max_g_s"], f"maxG violation: {max_g}"
            for si in range(c12.N_EVENTS_PER_SHIFT):
                ev_state[si]["meter_cmd_cut_active_s_win"] = int(ev_cmd_cut_active_s[si])
                ev_state[si]["meter_exec_main_g_s_win"] = ev_meter_exec_g_win[si]
                ev_state[si]["local_exec_main_g_s_win"] = ev_local_exec_g_win[si]

            metrics = r2.verify_and_reconcile_sumo_outputs(trip_p, summ_p, veh_meta, st["rff"], float(c12.SHIFT_END_S), tel)

            # Exact 4-world counterfactual labels (`bar0`, `pi0`, `true_online_pi_cont`, `fixed_future_pi_cont`) for PREACT_ARMS!
            if arm in PREACT_ARMS:
                realized_vec = [int(bool(ev_state[j]["acted"])) for j in range(4)]
                for si in range(4):
                    es = ev_state[si]
                    t0_i = int(evs[si]["t_0"])
                    hor_i = min(c12.SHIFT_END_S - 1, t0_i + c12.LABEL_HORIZON_S)
                    if bool(es["preact_hit_by_t70"]):
                        es["y_exact_pi0"] = 1
                        es["y_true_online_pi_cont"] = 1
                        es["y_fixed_future_pi_cont"] = 1
                    else:
                        any_later_slot_in_win = any(int(evs[j]["t_act"]) <= hor_i for j in range(si + 1, 4))
                        later_realized_acted_in_win = any(
                            realized_vec[j] == 1 and int(evs[j]["t_act"]) <= hor_i
                            for j in range(si + 1, 4)
                        )
                        if not bool(es["acted"]):
                            # Already unmetered at si => realized path IS the true online continuation!
                            es["y_true_online_pi_cont"] = int(es["y_obs_sim"])
                            es["y_fixed_future_pi_cont"] = int(es["y_obs_sim"])
                            if not later_realized_acted_in_win:
                                es["y_exact_pi0"] = int(es["y_obs_sim"])
                            else:
                                v_pi0 = tuple(realized_vec[j] if j < si else 0 for j in range(4))
                                y0, c0, t0r, s0 = _run_fixed_action_branch_y(sumo_bin, st, cfg, spec, rou_p, seed, evs, si, v_pi0, live_ep)
                                es["y_exact_pi0"] = y0
                                branch_col += c0; branch_tel += t0r; branch_sv += s0; n_branch_replays += 1
                        else:
                            # Metered & unresolved at t_act: replay pi_0 AND true online pi_cont (and fixed-future comparator when later realized acted)
                            v_pi0 = tuple(realized_vec[j] if j < si else 0 for j in range(4))
                            y0, c0, t0r, s0 = _run_fixed_action_branch_y(sumo_bin, st, cfg, spec, rou_p, seed, evs, si, v_pi0, live_ep)
                            es["y_exact_pi0"] = y0
                            branch_col += c0; branch_tel += t0r; branch_sv += s0; n_branch_replays += 1

                            if not any_later_slot_in_win:
                                # Terminal slot 4 (no later slot inside hor_i) => pi_cont == pi_0 identically!
                                es["y_true_online_pi_cont"] = y0
                                es["y_fixed_future_pi_cont"] = y0
                            else:
                                # TRUE live online policy continuation!
                                tr_res = _run_true_online_pi_cont_y(
                                    sumo_bin, st, cfg, sb, spec, rou_p, seed, abs_off, evs, si, arm,
                                    [bool(x) for x in realized_vec[:si]], es,
                                    a0_shift_start, a1_shift_start, fb_heap_shift_start, live_ep,
                                )
                                es["y_true_online_pi_cont"] = int(tr_res["y_true_online"])
                                max_fork_p_diff = max(max_fork_p_diff, float(tr_res["prefix_p_diff"]))
                                branch_col += tr_res["collisions"]; branch_tel += tr_res["teleports"]; branch_sv += tr_res["safety_violations"]
                                n_branch_replays += 1
                                # Check if any later slot action inside hor_i differed from realized_vec
                                lmap = tr_res["later_actions_map"]
                                ldiff = any(bool(act_j) != bool(realized_vec[j]) for j, act_j in lmap.items())
                                es["later_action_diff_vs_realized"] = bool(ldiff)

                                # Fixed-future v24 comparator
                                if not later_realized_acted_in_win:
                                    es["y_fixed_future_pi_cont"] = y0
                                elif not ldiff:
                                    # Identical later actions inside hor_i => exact same rollout!
                                    es["y_fixed_future_pi_cont"] = int(tr_res["y_true_online"])
                                else:
                                    v_pc = tuple(0 if j == si else realized_vec[j] for j in range(4))
                                    yc, cc, tcr, sc = _run_fixed_action_branch_y(sumo_bin, st, cfg, spec, rou_p, seed, evs, si, v_pc, live_ep)
                                    es["y_fixed_future_pi_cont"] = yc
                                    branch_col += cc; branch_tel += tcr; branch_sv += sc; n_branch_replays += 1

            for si in range(c12.N_EVENTS_PER_SHIFT):
                event_records.append(ev_state[si])
            shift_records.append({
                "stratum": stratum, "traj_id": traj_id, "shift_idx": sh_idx, "regime": sh_info["regime"],
                "arm": arm, "seed": seed,
                "common_od_delay_vehh": round(float(metrics["common_od_delay_vehh"]), 5),
                "unentered_od_excess_vehh": round(float(metrics["unentered_od_excess_vehh"]), 5),
                "n_demand": int(metrics["n_demand"]),
                "n_arrived": int(metrics["n_arrived"]),
                "n_unfinished": int(metrics["n_unfinished"]),
                "n_unentered": int(metrics["n_unentered"]),
                "meter_cmd_cut_active_s": int(meter_cmd_cut_active_s_shift),
                "meter_exec_main_g_s": int(shift_meter_exec_g_s),
                "local_exec_main_g_s": int(shift_local_exec_g_s),
                "class_delay_vehh": {
                    k: round(float(v["common_od_delay_vehh"]) if isinstance(v, dict) else float(v), 5)
                    for k, v in (metrics.get("subgroups") or metrics.get("class_delay_vehh") or {}).items()
                },
                "summary_xml_verified": bool(metrics["summary_xml_verified"]),
                "collisions": col, "teleports": tel, "safety_violations": int(sv),
                "max_cont_green_zone": int(max_g), "safety_cap_exits": cap_exits,
            })
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    return {
        "arm": arm,
        "final_a0": round(a0, 5),
        "final_a1": round(a1, 5),
        "branch_replays": n_branch_replays,
        "max_fork_p_diff": round(max_fork_p_diff, 10),
        "branch_collisions": branch_col,
        "branch_teleports": branch_tel,
        "branch_safety_violations": branch_sv,
        "shifts": shift_records,
        "events": event_records,
    }


def run_worker(stage_dir: Path, stratum: str, trajs: list[int], out_json: Path, verify_censored_parity: bool) -> None:
    sumo_bin = configure_sumo_bin()
    bnd = json.loads((stage_dir / "outputs" / "v12_c1a_connected_endpoint_bundles.json").read_text(encoding="utf-8"))
    sb = bnd["strata"][stratum]
    ct, bf, _ = c12.STRATA_POOL[stratum]
    cfg = c12.CITY_CFGS[ct]
    st = c12._prepare_static(stage_dir, ct)

    t0_w = time.time()
    traj_out = []
    parity_checks = {}

    for traj_id in trajs:
        v12_shard = json.loads((stage_dir / "results_v12" / "v12_r1" / "c1b_live" / f"v12_c1b_{stratum}_t{traj_id:02d}.json").read_text(encoding="utf-8"))
        v12_by_arm = {a["arm"]: a for a in v12_shard["arm_results"]}
        base_y_map = {int(e["global_idx"]): int(e["y_obs_sim"]) for e in v12_by_arm["Baseline_Fixed"]["events"]}

        if verify_censored_parity:
            res_c = run_one_arm_trajectory(sumo_bin, st, cfg, sb, stratum, traj_id, bf, "Mondrian_Aug_Censored", base_y_map)
            ref_sh = {int(s["shift_idx"]): float(s["common_od_delay_vehh"]) for s in v12_by_arm["Mondrian_Aug_Censored"]["shifts"]}
            new_sh = {int(s["shift_idx"]): float(s["common_od_delay_vehh"]) for s in res_c["shifts"]}
            max_d = max(abs(new_sh[s] - ref_sh[s]) for s in range(1, 5))
            ref_act = [bool(e["acted"]) for e in v12_by_arm["Mondrian_Aug_Censored"]["events"]]
            new_act = [bool(e["acted"]) for e in res_c["events"]]
            assert max_d <= 1e-4 and ref_act == new_act, f"v12 Censored parity FAILED: {max_d}"
            parity_checks[f"{stratum}_t{traj_id:02d}_Mondrian_Aug_Censored"] = {"max_delay_err_vehh": round(max_d, 7), "actions_exact_match": True}

        arms_res = []
        for arm in RUN_ARMS:
            res_a = run_one_arm_trajectory(sumo_bin, st, cfg, sb, stratum, traj_id, bf, arm, base_y_map)
            if arm == "Mondrian_Aug_IPW20":
                # Verify exact v12 parity on ALL 60/60 histories!
                ref_sh = {int(s["shift_idx"]): float(s["common_od_delay_vehh"]) for s in v12_by_arm[arm]["shifts"]}
                new_sh = {int(s["shift_idx"]): float(s["common_od_delay_vehh"]) for s in res_a["shifts"]}
                max_d = max(abs(new_sh[s] - ref_sh[s]) for s in range(1, 5))
                ref_act = [bool(e["acted"]) for e in v12_by_arm[arm]["events"]]
                new_act = [bool(e["acted"]) for e in res_a["events"]]
                assert max_d <= 1e-4 and ref_act == new_act, f"v12 IPW20 parity FAILED on {stratum} t{traj_id}: max_d={max_d}"
                parity_checks[f"{stratum}_t{traj_id:02d}_Mondrian_Aug_IPW20"] = {"max_delay_err_vehh": round(max_d, 7), "actions_exact_match": True}
            arms_res.append(res_a)
        traj_out.append({"stratum": stratum, "traj_id": int(traj_id), "arm_results": arms_res})

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps({
        "stage": "v25_1_armB_and_true_cont_shard",
        "stratum": stratum,
        "trajs": trajs,
        "parity_checks": parity_checks,
        "elapsed_s": round(time.time() - t0_w, 2),
        "trajectories": traj_out,
    }, indent=2), encoding="utf-8")
    print(f"V25-1 {stratum} trajs={trajs} OK (parity_n={len(parity_checks)}, {round(time.time()-t0_w,1)}s)")


def holm_exact(pvals: list[float | None]) -> list[float | None]:
    """Holm step-down adjustment; `None` (`n_nz == 0`) enters conservatively as `1.0` in rank order."""
    m = len(pvals)
    eff = [1.0 if p is None else float(p) for p in pvals]
    order = sorted(range(m), key=lambda i: eff[i])
    adj: list[float | None] = [None] * m
    rmax = 0.0
    for rank, idx in enumerate(order):
        rmax = max(rmax, min(1.0, (m - rank) * eff[idx]))
        adj[idx] = None if pvals[idx] is None else float(rmax)
    return adj


def wilcoxon_fixed(diffs: np.ndarray) -> dict[str, Any]:
    """Fixed deterministic two-sided Wilcoxon signed-rank test (closes Astra §16 small-sample bug).

    - `n_nz == 0`: `p = None`, `method = "no_nonzero_diffs"`, `p_sci = "—"` (never misreports 1.0!).
    - `1 <= n_nz <= 50` and no ties: exact enumeration (`n_nz = 2` same-sign -> exact `0.5000`).
    - Otherwise (`n_nz > 50` or ties): asymptotic normal approximation.
    """
    arr = np.asarray(diffs, dtype=np.float64)
    nz = arr[np.abs(arr) > 1e-12]
    n_nz = int(nz.size)
    if n_nz == 0:
        return {
            "wilcoxon_n_nonzero": 0,
            "wilcoxon_method": "no_nonzero_diffs",
            "wilcoxon_stat": None,
            "wilcoxon_p": None,
            "wilcoxon_p_sci": "—",
        }
    ties = bool(len(np.unique(np.round(np.abs(nz), 12))) < n_nz)
    use_ex = (n_nz <= 50) and (not ties)
    wr = wilcoxon(nz, zero_method="wilcox", alternative="two-sided", method=("exact" if use_ex else "approx"))
    wp = float(wr.pvalue)
    return {
        "wilcoxon_n_nonzero": n_nz,
        "wilcoxon_method": ("exact_enumeration" if use_ex else "asymptotic_normal"),
        "wilcoxon_stat": float(wr.statistic),
        "wilcoxon_p": wp,
        "wilcoxon_p_sci": f"{wp:.4e}",
    }


def _p20(vals: list[float]) -> dict[str, Any]:
    arr = np.asarray(vals, dtype=np.float64)
    n = len(arr)
    m = float(np.mean(arr))
    sd = float(np.std(arr, ddof=1)) if n > 1 else 0.0
    se = sd / math.sqrt(n) if n > 0 else 0.0
    tc = float(student_t.ppf(0.975, df=n - 1)) if n > 1 else 0.0
    w = wilcoxon_fixed(arr)
    loo = [float(np.mean(np.delete(arr, i))) for i in range(n)]
    return {
        "n_histories": n,
        "mean": round(m, 6),
        "sd": round(sd, 6),
        "se": round(se, 6),
        "ci95_t": [round(m - tc * se, 6), round(m + tc * se, 6)],
        **w,
        "n_pos": int(np.sum(arr > 1e-12)),
        "n_neg": int(np.sum(arr < -1e-12)),
        "n_zero": int(np.sum(np.abs(arr) <= 1e-12)),
        "loo_range": [round(min(loo), 6), round(max(loo), 6)],
    }


def fieller_ratio_ci95(num_vals: list[float], den_vals: list[float]) -> dict[str, Any]:
    """Exact paired Fieller 95% confidence interval for ratio R = E[num] / E[den] (df = n - 1)."""
    y = np.asarray(num_vals, dtype=np.float64)
    x = np.asarray(den_vals, dtype=np.float64)
    n = len(x)
    mx, my = float(np.mean(x)), float(np.mean(y))
    if abs(mx) < 1e-12:
        return {"point_ratio": None, "bounded": False, "ci95_fieller": None}
    r_hat = my / mx
    cov = np.cov(x, y, ddof=1)
    vx, vy, cxy = float(cov[0, 0]) / n, float(cov[1, 1]) / n, float(cov[0, 1]) / n
    t2 = float(student_t.ppf(0.975, df=n - 1)) ** 2
    A = mx * mx - t2 * vx
    B = -2.0 * (mx * my - t2 * cxy)
    C = my * my - t2 * vy
    disc = B * B - 4.0 * A * C
    if A > 0.0 and disc >= 0.0:
        s = math.sqrt(disc)
        lo = (-B - s) / (2.0 * A)
        hi = (-B + s) / (2.0 * A)
        return {
            "point_ratio": round(r_hat, 6),
            "point_pct": round(100.0 * r_hat, 2),
            "bounded": True,
            "ci95_fieller_ratio": [round(lo, 6), round(hi, 6)],
            "ci95_fieller_pct": [round(100.0 * lo, 2), round(100.0 * hi, 2)],
        }
    return {
        "point_ratio": round(r_hat, 6),
        "point_pct": round(100.0 * r_hat, 2),
        "bounded": False,
        "ci95_fieller_ratio": None,
        "ci95_fieller_pct": None,
    }


def _cov_summary(ev_list_by_traj: list[list[dict[str, Any]]], y_key: str) -> dict[str, Any]:
    all_e = [e for lst in ev_list_by_traj for e in lst]

    def _rate(evs, pred):
        sub = [e for e in evs if pred(e)]
        if not sub:
            return None, 0, 0
        hit = sum(1 for e in sub if (int(e[y_key]) == 0 and bool(e["in0"])) or (int(e[y_key]) == 1 and bool(e["in1"])))
        return round(100.0 * hit / len(sub), 2), hit, len(sub)

    ov_r, ov_h, ov_n = _rate(all_e, lambda e: True)
    neg_r, neg_h, neg_n = _rate(all_e, lambda e: int(e[y_key]) == 0)
    pos_r, pos_h, pos_n = _rate(all_e, lambda e: int(e[y_key]) == 1)
    h_neg = []
    for lst in ev_list_by_traj:
        negs = [e for e in lst if int(e[y_key]) == 0]
        if negs:
            h_neg.append(100.0 * sum(1 for e in negs if bool(e["in0"])) / len(negs))
    return {
        "overall_pct": ov_r, "overall_frac": f"{ov_h}/{ov_n}",
        "neg_pooled_pct": neg_r, "neg_frac": f"{neg_h}/{neg_n}",
        "pos_pooled_pct": pos_r, "pos_frac": f"{pos_h}/{pos_n}",
        "neg_equal_hist_mean_pct": round(float(np.mean(h_neg)), 2) if h_neg else None,
        "n_hist_with_neg": len(h_neg),
    }


def run_analyze(res_dir: Path, stage_dir: Path, out_json: Path) -> None:
    by_key: dict[tuple[str, int], dict[str, Any]] = {}
    tot_col = tot_tel = tot_sv = tot_bcol = tot_btel = tot_bsv = tot_brep = 0
    max_fork_p_diff_all = 0.0
    all_xml = True
    parity_all = {}

    for fp in sorted(res_dir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        parity_all.update(d.get("parity_checks", {}))
        for tr in d["trajectories"]:
            k = (str(tr["stratum"]), int(tr["traj_id"]))
            assert k not in by_key, f"Duplicate trajectory {k}"
            by_key[k] = tr
            for ar in tr["arm_results"]:
                tot_bcol += int(ar["branch_collisions"])
                tot_btel += int(ar["branch_teleports"])
                tot_bsv += int(ar["branch_safety_violations"])
                tot_brep += int(ar["branch_replays"])
                max_fork_p_diff_all = max(max_fork_p_diff_all, float(ar.get("max_fork_p_diff", 0.0)))
                for sh in ar["shifts"]:
                    tot_col += int(sh["collisions"])
                    tot_tel += int(sh["teleports"])
                    tot_sv += int(sh["safety_violations"])
                    all_xml = all_xml and bool(sh["summary_xml_verified"])

    exp_keys = {(s, t) for s in STRATA_ALL for t in range(1, 21)}
    assert set(by_key.keys()) == exp_keys, f"Missing keys: {sorted(exp_keys - set(by_key.keys()))[:10]}"
    assert tot_col == 0 and tot_tel == 0 and tot_sv == 0 and tot_bcol == 0 and tot_btel == 0 and tot_bsv == 0 and all_xml

    ALL_ARMS = (
        "Baseline_Fixed",
        "Always_Meter",
        "Mondrian_Aug_Censored",
        "Mondrian_Aug_IPW20",
        "Cancel_Only_PreAct_IPW20",
        "Cond_PreAct_Gated_IPW20",
        "Censored_PreAct_Obs",
    )

    strata_summary = {}
    for stratum in STRATA_ALL:
        cls_active = ["main_affected", "crit_cross", "upstream_cross", "downstream_cross"] if stratum == "bcn1875_b0" else (
            ["main_affected", "main_opposing", "crit_cross", "upstream_cross", "downstream_cross"] if stratum == "slc_b0" else list(SG_KEYS)
        )
        arms_shift_delay: dict[str, list[float]] = {a: [] for a in ALL_ARMS}
        arms_cls_delay: dict[str, dict[str, list[float]]] = {a: {c: [] for c in cls_active} for a in ALL_ARMS}
        arms_unent: dict[str, list[float]] = {a: [] for a in RUN_ARMS}
        arms_unfin: dict[str, list[float]] = {a: [] for a in RUN_ARMS}
        arms_exec_g: dict[str, list[float]] = {a: [] for a in RUN_ARMS}
        arms_cmd_cut: dict[str, list[float]] = {a: [] for a in RUN_ARMS}
        arms_events: dict[str, list[list[dict[str, Any]]]] = {a: [] for a in RUN_ARMS}

        for t in range(1, 21):
            v12 = json.loads((stage_dir / "results_v12" / "v12_r1" / "c1b_live" / f"v12_c1b_{stratum}_t{t:02d}.json").read_text(encoding="utf-8"))
            v12_map = {a["arm"]: a for a in v12["arm_results"]}
            for a in ("Baseline_Fixed", "Always_Meter", "Mondrian_Aug_Censored"):
                shs = v12_map[a]["shifts"]
                arms_shift_delay[a].append(float(np.mean([float(s["common_od_delay_vehh"]) for s in shs])))
                for c in cls_active:
                    arms_cls_delay[a][c].append(float(np.mean([float(s["class_delay_vehh"][c]) for s in shs])))
            tr_map = {a["arm"]: a for a in by_key[(stratum, t)]["arm_results"]}
            for a in RUN_ARMS:
                shs = tr_map[a]["shifts"]
                arms_shift_delay[a].append(float(np.mean([float(s["common_od_delay_vehh"]) for s in shs])))
                arms_unent[a].append(float(np.mean([float(s["n_unentered"]) for s in shs])))
                arms_unfin[a].append(float(np.mean([float(s["n_unfinished"]) for s in shs])))
                arms_exec_g[a].append(float(np.mean([float(s["meter_exec_main_g_s"]) for s in shs])))
                arms_cmd_cut[a].append(float(np.mean([float(s["meter_cmd_cut_active_s"]) for s in shs])))
                arms_events[a].append(tr_map[a]["events"])
                for c in cls_active:
                    arms_cls_delay[a][c].append(float(np.mean([float(s["class_delay_vehh"][c]) for s in shs])))

        def _contrast(a_hi: str, a_lo: str) -> dict[str, Any]:
            d_tot = [arms_shift_delay[a_hi][i] - arms_shift_delay[a_lo][i] for i in range(20)]
            per_c = {}
            for c in cls_active:
                dc = [arms_cls_delay[a_hi][c][i] - arms_cls_delay[a_lo][c][i] for i in range(20)]
                per_c[c] = _p20(dc)
            holms = holm_exact([per_c[c]["wilcoxon_p"] for c in cls_active])
            m_f = len(cls_active)
            tcrit_bonf = float(student_t.ppf(1.0 - 0.05 / (2.0 * m_f), df=19))
            for c, hp in zip(cls_active, holms):
                per_c[c]["holm_p_full"] = hp
                per_c[c]["sim_ci95_bonf_full"] = [round(per_c[c]["mean"] - tcrit_bonf * per_c[c]["se"], 4), round(per_c[c]["mean"] + tcrit_bonf * per_c[c]["se"], 4)]
            return {"total": _p20(d_tot), "classes": per_c}

        # Event-level diagnostics + executed metering green-second pairing vs P
        p_ev_lookup: dict[tuple[int, int, int], dict[str, Any]] = {}
        for hi_idx, lst in enumerate(arms_events["Mondrian_Aug_IPW20"], 1):
            for e in lst:
                p_ev_lookup[(hi_idx, int(e["shift_idx"]), int(e["slot"]))] = e

        ev_diag = {}
        for a in PREACT_ARMS:
            flat = [e for lst in arms_events[a] for e in lst]
            n_s1 = sum(1 for e in flat if bool(e["is_s1"]))
            n_pr = sum(1 for e in flat if bool(e["probed"]))
            n_can = sum(1 for e in flat if bool(e["cancelled_preact_probe"]))
            n_act = sum(1 for e in flat if bool(e["acted"]))
            n_pre_s1 = sum(1 for e in flat if bool(e["is_s1"]) and bool(e["preact_hit_by_t70"]))
            n_w1_pre = sum(1 for e in flat if bool(e["is_s1"]) and bool(e["preact_hit_by_t70"]) and e["fb_weight_pushed"] == 1.0)
            n_w5 = sum(1 for e in flat if e["fb_weight_pushed"] == 5.0)

            # Cancelled pre-70 s probe guard saturation (BOTH instantaneous and 10-s lagged controller obs) & executed green-second delta vs P!
            n_can_inst_sat = 0
            n_can_lag_sat = 0
            n_can_hd_zero = 0
            n_can_prior_det = 0
            n_can_nonzero_exec_g_delta = 0
            n_can_nonzero_cmd_cut_delta = 0
            can_exec_g_deltas = []
            can_cmd_cut_deltas = []
            for hi_idx, lst in enumerate(arms_events[a], 1):
                for e in lst:
                    if bool(e["cancelled_preact_probe"]):
                        if (e.get("up_rho_inst_at_t70") or 0.0) >= 0.65:
                            n_can_inst_sat += 1
                        if (e.get("up_rho_lagged_obs_at_t70") or 0.0) >= 0.65:
                            n_can_lag_sat += 1
                        if (e.get("hd_lagged_at_t70") or 0.0) <= 0.02:
                            n_can_hd_zero += 1
                        if bool(e.get("prior_det_active_at_t70")):
                            n_can_prior_det += 1
                        pe = p_ev_lookup[(hi_idx, int(e["shift_idx"]), int(e["slot"]))]
                        dg_exec = int(e["meter_exec_main_g_s_win"]) - int(pe["meter_exec_main_g_s_win"])
                        dc_cmd = int(e["meter_cmd_cut_active_s_win"]) - int(pe["meter_cmd_cut_active_s_win"])
                        can_exec_g_deltas.append(dg_exec)
                        can_cmd_cut_deltas.append(dc_cmd)
                        if dg_exec != 0:
                            n_can_nonzero_exec_g_delta += 1
                        if dc_cmd != 0:
                            n_can_nonzero_cmd_cut_delta += 1

            # True online pi_cont vs fixed-future pi_cont discrepancy audit!
            n_disagree_true_vs_fixed = sum(
                1 for e in flat if int(e["y_true_online_pi_cont"]) != int(e["y_fixed_future_pi_cont"])
            )
            n_later_act_diff = sum(1 for e in flat if bool(e.get("later_action_diff_vs_realized")))

            ev_diag[a] = {
                "n_events": len(flat),
                "n_singleton_1_alerts": n_s1,
                "n_preact_hit_among_s1": n_pre_s1,
                "n_realized_probes": n_pr,
                "n_cancelled_preact_probes": n_can,
                "n_cancelled_inst_up_rho_ge_065": n_can_inst_sat,
                "n_cancelled_lagged_obs_up_rho_ge_065": n_can_lag_sat,
                "n_cancelled_lagged_hd_le_002": n_can_hd_zero,
                "n_cancelled_prior_det_active": n_can_prior_det,
                "n_cancelled_nonzero_exec_green_delta_vs_P": n_can_nonzero_exec_g_delta,
                "n_cancelled_nonzero_cmd_cut_delta_vs_P": n_can_nonzero_cmd_cut_delta,
                "cancelled_exec_green_delta_vs_P_mean_s": round(float(np.mean(can_exec_g_deltas)), 3) if can_exec_g_deltas else None,
                "cancelled_cmd_cut_delta_vs_P_mean_s": round(float(np.mean(can_cmd_cut_deltas)), 3) if can_cmd_cut_deltas else None,
                "n_metered_events": n_act,
                "n_unit_weight_preact_s1_updates": n_w1_pre,
                "n_ipw5_updates": n_w5,
                "mean_shift_delay_vehh": round(float(np.mean(arms_shift_delay[a])), 5),
                "mean_shift_meter_exec_main_g_s": round(float(np.mean(arms_exec_g[a])), 3),
                "mean_shift_meter_cmd_cut_active_s": round(float(np.mean(arms_cmd_cut[a])), 3),
                "mean_unentered_per_shift": round(float(np.mean(arms_unent[a])), 3),
                "mean_unfinished_per_shift": round(float(np.mean(arms_unfin[a])), 3),
                "n_disagree_true_online_vs_fixed_future_pi_cont": n_disagree_true_vs_fixed,
                "n_events_later_action_diff_under_true_online": n_later_act_diff,
                "coverage_4worlds": {
                    "world_bar0": _cov_summary(arms_events[a], "y_base_0bar"),
                    "world_pi0": _cov_summary(arms_events[a], "y_exact_pi0"),
                    "world_true_online_pi_cont": _cov_summary(arms_events[a], "y_true_online_pi_cont"),
                    "world_fixed_future_pi_cont": _cov_summary(arms_events[a], "y_fixed_future_pi_cont"),
                },
            }

        # Exact Fieller 95% CI for probing-surcharge recovery ratio (P - G) / (P - C) and (P - B) / (P - C)
        num_g = [arms_shift_delay["Mondrian_Aug_IPW20"][i] - arms_shift_delay["Cond_PreAct_Gated_IPW20"][i] for i in range(20)]
        num_b = [arms_shift_delay["Mondrian_Aug_IPW20"][i] - arms_shift_delay["Cancel_Only_PreAct_IPW20"][i] for i in range(20)]
        den_p = [arms_shift_delay["Mondrian_Aug_IPW20"][i] - arms_shift_delay["Mondrian_Aug_Censored"][i] for i in range(20)]

        # Verify exact per-history additive identity (G - P) == (B - P) + (G - B)
        id_err = max(
            abs(
                (arms_shift_delay["Cond_PreAct_Gated_IPW20"][i] - arms_shift_delay["Mondrian_Aug_IPW20"][i])
                - (
                    (arms_shift_delay["Cancel_Only_PreAct_IPW20"][i] - arms_shift_delay["Mondrian_Aug_IPW20"][i])
                    + (arms_shift_delay["Cond_PreAct_Gated_IPW20"][i] - arms_shift_delay["Cancel_Only_PreAct_IPW20"][i])
                )
            )
            for i in range(20)
        )
        assert id_err <= 1e-9, f"Additive decomposition identity failed: {id_err}"

        # Executed green-time shift-level contrast vs P
        shift_exec_g_G_minus_P = _p20([arms_exec_g["Cond_PreAct_Gated_IPW20"][i] - arms_exec_g["Mondrian_Aug_IPW20"][i] for i in range(20)])
        shift_cmd_cut_G_minus_P = _p20([arms_cmd_cut["Cond_PreAct_Gated_IPW20"][i] - arms_cmd_cut["Mondrian_Aug_IPW20"][i] for i in range(20)])

        strata_summary[stratum] = {
            "active_classes": cls_active,
            "arm_mean_shift_delays_vehh": {a: round(float(np.mean(v)), 5) for a, v in arms_shift_delay.items()},
            "arm_mean_shift_meter_exec_main_g_s": {a: round(float(np.mean(v)), 3) for a, v in arms_exec_g.items()},
            "arm_mean_shift_meter_cmd_cut_active_s": {a: round(float(np.mean(v)), 3) for a, v in arms_cmd_cut.items()},
            "new_arm_diagnostics": ev_diag,
            "shift_exec_green_delta_G_minus_P_s": shift_exec_g_G_minus_P,
            "shift_cmd_cut_active_delta_G_minus_P_s": shift_cmd_cut_G_minus_P,
            "fieller_surcharge_recovery_G": fieller_ratio_ci95(num_g, den_p),
            "fieller_surcharge_recovery_B": fieller_ratio_ci95(num_b, den_p),
            "additive_identity_max_err": id_err,
            "paired_contrasts_20hist": {
                "Cond_Gated_minus_Aug_IPW20": _contrast("Cond_PreAct_Gated_IPW20", "Mondrian_Aug_IPW20"),
                "Cancel_Only_minus_Aug_IPW20": _contrast("Cancel_Only_PreAct_IPW20", "Mondrian_Aug_IPW20"),
                "Cond_Gated_minus_Cancel_Only": _contrast("Cond_PreAct_Gated_IPW20", "Cancel_Only_PreAct_IPW20"),
                "Cancel_Only_minus_Censored": _contrast("Cancel_Only_PreAct_IPW20", "Mondrian_Aug_Censored"),
                "Cond_Gated_minus_Censored": _contrast("Cond_PreAct_Gated_IPW20", "Mondrian_Aug_Censored"),
                "Cond_Gated_minus_Censored_PreAct_Obs": _contrast("Cond_PreAct_Gated_IPW20", "Censored_PreAct_Obs"),
                "Censored_PreAct_Obs_minus_Censored": _contrast("Censored_PreAct_Obs", "Mondrian_Aug_Censored"),
                "Cond_Gated_minus_Always": _contrast("Cond_PreAct_Gated_IPW20", "Always_Meter"),
                "Cond_Gated_minus_Baseline_Fixed": _contrast("Cond_PreAct_Gated_IPW20", "Baseline_Fixed"),
                "Aug_IPW20_minus_Censored_ref": _contrast("Mondrian_Aug_IPW20", "Mondrian_Aug_Censored"),
            },
            # Complete 20-history paired shift-mean vectors for public Source Data verification!
            "per_history_20_vectors": {
                "traj_ids": list(range(1, 21)),
                "total_shift_mean_vehh": {a: [round(x, 6) for x in arms_shift_delay[a]] for a in ALL_ARMS},
                "class_shift_mean_vehh": {
                    a: {c: [round(x, 6) for x in arms_cls_delay[a][c]] for c in cls_active}
                    for a in ALL_ARMS
                },
            },
        }

    out = {
        "stage": "v25_1_armB_and_true_cont_summary",
        "n_strata": 3,
        "n_histories_per_stratum": 20,
        "n_shifts_per_arm": 240,
        "parity_checks_count": len(parity_all),
        "parity_checks_max_err_vehh": max((float(v["max_delay_err_vehh"]) for v in parity_all.values()), default=0.0),
        "all_summary_xml_verified": all_xml,
        "collisions": tot_col, "teleports": tot_tel, "safety_violations": tot_sv,
        "branch_replays_total": tot_brep,
        "max_true_online_fork_p_diff": max_fork_p_diff_all,
        "branch_collisions": tot_bcol, "branch_teleports": tot_btel, "branch_safety_violations": tot_bsv,
        "strata": strata_summary,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"V25-1 MERGE OK (60/60 histories, parity={len(parity_all)}, max_err={out['parity_checks_max_err_vehh']}, 0 col/tel/sv, branch_replays={tot_brep}, max_fork_p_diff={max_fork_p_diff_all})!")
    for s in STRATA_ALL:
        ss = strata_summary[s]
        c_gp = ss["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
        c_bp = ss["paired_contrasts_20hist"]["Cancel_Only_minus_Aug_IPW20"]["total"]
        c_gb = ss["paired_contrasts_20hist"]["Cond_Gated_minus_Cancel_Only"]["total"]
        c_ga = ss["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["total"]
        dg = ss["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
        print(
            f"  {s:10s}: G-P={c_gp['mean']:+.2f} = (B-P {c_bp['mean']:+.2f}) + (G-B {c_gb['mean']:+.2f}) | G-A={c_ga['mean']:+.2f} | "
            f"can={dg['n_cancelled_preact_probes']} lag_sat={dg['n_cancelled_lagged_obs_up_rho_ge_065']} nz_dG={dg['n_cancelled_nonzero_exec_green_delta_vs_P']} | "
            f"disagree_true_vs_fixed={dg['n_disagree_true_online_vs_fixed_future_pi_cont']} | "
            f"neg_cov(true_cont)={dg['coverage_4worlds']['world_true_online_pi_cont']['neg_pooled_pct']}%"
        )


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("worker")
    w.add_argument("--stage-dir", required=True)
    w.add_argument("--stratum", required=True, choices=STRATA_ALL)
    w.add_argument("--trajs", required=True)
    w.add_argument("--out-json", required=True)
    w.add_argument("--verify-censored-parity", action="store_true")
    a = sub.add_parser("analyze")
    a.add_argument("--res-dir", required=True)
    a.add_argument("--stage-dir", required=True)
    a.add_argument("--out-json", required=True)
    args = ap.parse_args()
    if args.cmd == "worker":
        trajs = [int(x) for x in args.trajs.split(",") if x.strip()]
        run_worker(Path(args.stage_dir), args.stratum, trajs, Path(args.out_json), bool(args.verify_censored_parity))
    else:
        run_analyze(Path(args.res_dir), Path(args.stage_dir), Path(args.out_json))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
