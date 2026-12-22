#!/usr/bin/env python3
"""Paper 1 v25.0 Experiment V25-2: Pre-Registered Out-of-Sample Independent History Validation
& Imperfect/Lagged Pre-Actuation Sensor Stress Test (Astra §§18, 22).

Pre-registered in `docs/first_paper_v25_pre_registered_protocol_and_revision_plan_2026-12-19.md`.
Evaluates the frozen `bcn1875_b0` logistic predictor & calibration scores (ZERO refitting, ZERO
threshold changes) on 40 completely unseen independent 4-shift histories (`traj_id = 21..40`,
disjoint seed blocks never touched in v8–v24; Eclipse SUMO 1.25.0):

  1. `bcn1875_b0_oos` (`bf = 0.0`, `s_off = 97100`, `traj_id = 21..40`, 20 histories = 80 unseen shifts):
     Evaluates 7 arms: `Baseline_Fixed (F)`, `Always_Meter (A)`, `Mondrian_Aug_Censored (C)`,
     `Mondrian_Aug_IPW20 (P)`, `Cancel_Only_PreAct_IPW20 (B)`, `Cond_PreAct_Gated_IPW20 (G)`, and
     `Cond_PreAct_SensorNoise_IPW20 (G_noisy: lag = 5 s, FN = 10%, FP = 2%)`.

  2. `bcn1875_b20_oos` (`bf = 0.2` on real-OSM 21-edge Barcelona Eixample bypass `r_bypass_aff`,
     `s_off = 97600`, `traj_id = 21..40`, 20 histories = 80 unseen shifts):
     Zero-shot cross-regime transfer evaluating 6 arms: `F, A, C, P, B, G` (all 5 active classes
     including `bypass_diverted`).

All outcomes are reported transparently regardless of sign, including strong-baseline `G - A`
and `G - F` simultaneous Bonferroni CIs, pure cancellation vs reweighting decomposition
`(G - P) = (B - P) + (G - B)`, controller-lagged `obs["up_rho"]`, executed metering green-second
deltas `Delta_green_s_meter`, exact Fieller 95% CIs, exact 3-world coverage (`bar0`, `pi0`,
`true_online_pi_cont`), and `G_noisy` sensor confusion-matrix counts.
"""

from __future__ import annotations

import argparse
from collections import deque
import heapq
import json
import math
from pathlib import Path
import random
import shutil
import sys
import tempfile
import time
from typing import Any

import numpy as np
from scipy.stats import t as student_t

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
import run_v25_1_armB_and_true_cont_worker as w251  # noqa: E402

# Pre-registered OOS strata (strictly disjoint seed offsets from v12's 95100..96204!)
OOS_STRATA = {
    "bcn1875_b0_oos": {
        "city_tag": "barcelona_imd_1875",
        "bundle_key": "bcn1875_b0",
        "bypass_frac": 0.0,
        "s_off": 97100,
        "arms": (
            "Baseline_Fixed",
            "Always_Meter",
            "Mondrian_Aug_Censored",
            "Mondrian_Aug_IPW20",
            "Cancel_Only_PreAct_IPW20",
            "Cond_PreAct_Gated_IPW20",
            "Cond_PreAct_SensorNoise_IPW20",
        ),
        "active_classes": ["main_affected", "crit_cross", "upstream_cross", "downstream_cross"],
    },
    "bcn1875_b20_oos": {
        "city_tag": "barcelona_imd_1875",
        "bundle_key": "bcn1875_b0",
        "bypass_frac": 0.2,
        "s_off": 97600,
        "arms": (
            "Baseline_Fixed",
            "Always_Meter",
            "Mondrian_Aug_Censored",
            "Mondrian_Aug_IPW20",
            "Cancel_Only_PreAct_IPW20",
            "Cond_PreAct_Gated_IPW20",
        ),
        "active_classes": ["main_affected", "crit_cross", "upstream_cross", "downstream_cross", "bypass_diverted"],
    },
}

# Locked imperfect pre-actuation sensor stress-test parameters (pre-registered in v25 protocol)
SENSOR_LAG_S = 5
SENSOR_FN = 0.10
SENSOR_FP = 0.02

COV_ARMS = (
    "Mondrian_Aug_IPW20",
    "Cancel_Only_PreAct_IPW20",
    "Cond_PreAct_Gated_IPW20",
    "Cond_PreAct_SensorNoise_IPW20",
)


def build_oos_traj_shifts(stratum: str, traj_id: int) -> list[dict[str, Any]]:
    """Build completely unseen independent 4-shift history for `traj_id in 21..40`."""
    assert 21 <= int(traj_id) <= 40, f"OOS traj_id must be in 21..40, got {traj_id}"
    scfg = OOS_STRATA[stratum]
    ct = scfg["city_tag"]
    s_off = int(scfg["s_off"])
    cfg = c12.CITY_CFGS[ct]
    rng = random.Random(s_off * 100 + int(traj_id) * 37 + 1219)
    shifts = []
    for sh in range(1, c12.N_SHIFTS_PER_TRAJ + 1):
        is_surge = (sh > c12.N_SHIFTS_PER_TRAJ // 2)
        lf = round(rng.uniform(1.00, 1.30) if is_surge else rng.uniform(0.85, 1.15), 4)
        evs = []
        for slot in range(c12.N_EVENTS_PER_SHIFT):
            t0 = 600 + slot * c12.EVENT_SPACING_S + rng.randint(-30, 30)
            dur = rng.randint(60, 480)
            nb = rng.choices(cfg["n_blk_choices"], weights=cfg["n_blk_weights"], k=1)[0]
            evs.append({
                "global_idx": (sh - 1) * c12.N_EVENTS_PER_SHIFT + slot, "slot": slot,
                "t_0": t0, "t_issue": t0 + 60, "t_act": t0 + 70, "dur_s": dur, "n_blk": nb,
                "abs_t_0": float((sh - 1) * c12.SHIFT_END_S + t0),
                "abs_t_issue": float((sh - 1) * c12.SHIFT_END_S + t0 + 60),
                "probe_u": round(rng.random(), 6),
            })
        seed_val = s_off + int(traj_id) * 10 + sh
        assert seed_val > 97000, f"Seed overlap guard failed: {seed_val}"
        shifts.append({
            "shift_idx": sh, "regime": "surge_15pct" if is_surge else "nominal",
            "seed": seed_val, "load_factor": lf, "events": evs,
        })
    return shifts


def eval_noisy_preact_sensor(seed: int, slot: int, t_0: int, thit: int | None) -> tuple[bool, str]:
    """Deterministic causal lagged/noisy pre-actuation sensor evaluated at `t_act = t_0 + 70 s`."""
    u_sens = random.Random(int(seed) * 100003 + int(slot) * 997 + 20261219).random()
    true_hit_by_70 = (thit is not None)
    detectable = (thit is not None and int(thit) <= int(t_0) + 70 - SENSOR_LAG_S)
    if detectable:
        if u_sens >= SENSOR_FN:
            return True, "TP_preact"
        return False, "FN_missed"
    if u_sens < SENSOR_FP:
        return True, ("FP_unresolved" if not true_hit_by_70 else "TP_lagged_fp")
    return False, ("FN_lag_missed" if true_hit_by_70 else "TN_unresolved")


def _run_oos_true_online_pi_cont_y(
    sumo_bin: str, st: dict, cfg: dict, sb: dict, spec: dict, rou_p: Path,
    seed: int, abs_off: float, evs: list[dict], target_si: int, arm: str,
    prefix_actions: list[bool], parent_target_meta: dict[str, Any],
    a0_shift_start: float, a1_shift_start: float, fb_heap_shift_start: list[tuple[float, int, float, float]],
    live_ep: str,
) -> dict[str, Any]:
    """Exact true online policy-continuation rollout supporting P, B, G, and G_noisy."""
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

            if ev_thit[target_si] is not None:
                break

            # Resolve at t_act
            for si, ev in enumerate(evs):
                if t == ev["t_act"] and si in ev_state:
                    es = ev_state[si]
                    preact_hit = bool(ev_thit[si] is not None)
                    es["preact_hit"] = preact_hit
                    pend = bool(ev_pending_probe.get(si, False))
                    sensor_hit = preact_hit
                    if arm == "Cond_PreAct_SensorNoise_IPW20":
                        sensor_hit, _ = eval_noisy_preact_sensor(seed, si, int(ev["t_0"]), ev_thit[si])
                    es["sensor_hit"] = sensor_hit

                    if si == target_si:
                        acted = False
                        probed = bool(es["is_s1"])
                        if probed:
                            ev_pending_probe[si] = True
                        es["sensor_hit"] = False
                    elif arm == "Mondrian_Aug_IPW20":
                        probed = bool(es["is_s1"] and pend)
                        acted = bool(es["is_s1"] and (not probed))
                    elif arm == "Cond_PreAct_SensorNoise_IPW20":
                        acted, probed, _ = w251._resolve_preact_decision("Cond_PreAct_Gated_IPW20", es["is_s1"], pend, sensor_hit)
                    else:
                        acted, probed, _ = w251._resolve_preact_decision(arm, es["is_s1"], pend, preact_hit)
                    if si < target_si:
                        assert acted == bool(prefix_actions[si]), f"OOS true-cont prefix mismatch at slot {si}"
                    es["acted"] = acted
                    es["probed"] = probed
                    if acted:
                        active_det = r3.CausalClearanceDetector(
                            t_0=ev["t_0"], t_act=ev["t_act"], v_ff=v_ff,
                            min_active_s=30, confirm_s=15, max_cap_s=660,
                        )

            # Feedback pushing
            for si, ev in enumerate(evs):
                hor = min(c12.SHIFT_END_S - 1, ev["t_0"] + c12.LABEL_HORIZON_S)
                if si in ev_state and si not in ev_pushed:
                    es = ev_state[si]
                    if arm != "Mondrian_Aug_IPW20" and t < ev["t_act"]:
                        continue
                    if arm == "Cond_PreAct_SensorNoise_IPW20" and es["is_s1"] and es.get("sensor_hit"):
                        # Sensor declared positive at t_act => push y_sensor = 1 with w = 1.0 immediately at t_act!
                        y_push = 1
                        abs_av = abs_off + float(ev["t_act"])
                        err = 0.0 if es["in1"] else 1.0
                        heapq.heappush(fb_heap, (abs_av, y_push, err, 1.0))
                        ev_pushed.add(si)
                        continue
                    m_pos = ev_thit[si] is not None
                    m_neg = t >= hor
                    if m_pos or m_neg:
                        y_obs = 1 if m_pos else 0
                        abs_av = abs_off + float(ev_thit[si] if m_pos else hor)
                        err = 0.0 if ((y_obs == 0 and es["in0"]) or (y_obs == 1 and es["in1"])) else 1.0
                        if arm == "Cond_PreAct_SensorNoise_IPW20":
                            w_p = 1.0 if (not es["is_s1"]) else ((1.0 / c12.Q_PROBE_LOCKED) if es["probed"] else None)
                        else:
                            w_p = w251._fb_weight_for_arm(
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
                        assert prefix_p_diff <= 1e-9, f"OOS fork p_hat mismatch: {p_hat} vs {parent_target_meta['p_hat']}"
                        assert abs(round(a0, 5) - float(parent_target_meta["a0_at_issue"])) <= 1e-9
                        assert abs(round(a1, 5) - float(parent_target_meta["a1_at_issue"])) <= 1e-9
                    pend_i = bool(is_s1 and float(ev["probe_u"]) < c12.Q_PROBE_LOCKED)
                    ev_pending_probe[si] = pend_i
                    if arm == "Mondrian_Aug_IPW20":
                        if si == target_si:
                            pr_init, ac_init = bool(is_s1), False
                        else:
                            pr_init, ac_init = pend_i, bool(is_s1 and (not pend_i))
                    else:
                        pr_init, ac_init = False, bool(is_s1)
                    ev_state[si] = {"in0": in0, "in1": in1, "is_s1": is_s1, "acted": ac_init, "probed": pr_init, "preact_hit": False, "sensor_hit": False}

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
        "prefix_p_diff": float(prefix_p_diff),
        "collisions": int(col),
        "teleports": int(tel),
        "safety_violations": int(sv),
    }


def run_one_oos_arm(
    sumo_bin: str, st: dict, cfg: dict, sb: dict, stratum: str, traj_id: int,
    bf: float, arm: str, shifts: list[dict[str, Any]], base_y_map: dict[int, int] | None,
) -> dict[str, Any]:
    import traci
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
        a0_shift_start = float(a0)
        a1_shift_start = float(a1)
        fb_heap_shift_start = list(fb_heap)

        tmpdir = Path(tempfile.mkdtemp(prefix=f"v25oos_{stratum[-6:]}_t{traj_id}_s{sh_idx}_{arm[:5]}_"))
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

            meter_cmd_cut_active_s_shift = 0
            meter_exec_g_at_tact: dict[int, int] = {}
            ev_cmd_cut_active_s: list[int] = [0] * c12.N_EVENTS_PER_SHIFT
            ev_meter_exec_g_win: list[int | None] = [None] * c12.N_EVENTS_PER_SHIFT
            enable_meter_arm = (arm != "Baseline_Fixed")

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

                    # Resolve act/probed at t_act
                    for si, ev in enumerate(evs):
                        if t == ev["t_act"] and si in ev_state:
                            es = ev_state[si]
                            preact_hit = bool(ev_thit[si] is not None)
                            es["preact_hit_by_t70"] = preact_hit
                            es["up_rho_inst_at_t70"] = round(float(up_rho), 5)
                            es["prior_det_active_at_t70"] = bool(active_det is not None)
                            pend = bool(ev_pending_probe.get(si, False))
                            if arm in ("Cancel_Only_PreAct_IPW20", "Cond_PreAct_Gated_IPW20"):
                                acted, probed, can_p = w251._resolve_preact_decision(arm, es["is_s1"], pend, preact_hit)
                                es["acted"] = acted; es["probed"] = probed; es["cancelled_preact_probe"] = can_p
                            elif arm == "Cond_PreAct_SensorNoise_IPW20":
                                s_hit, s_cat = eval_noisy_preact_sensor(seed, si, int(ev["t_0"]), ev_thit[si])
                                es["sensor_preact_hit"] = s_hit
                                es["sensor_category"] = s_cat
                                acted, probed, can_p = w251._resolve_preact_decision("Cond_PreAct_Gated_IPW20", es["is_s1"], pend, s_hit)
                                es["acted"] = acted; es["probed"] = probed; es["cancelled_preact_probe"] = can_p
                            meter_exec_g_at_tact[si] = int(sum(ctrls[tid].exec_main_g_s for tid in meter_list))
                            if es["acted"] and enable_meter_arm:
                                active_det = r3.CausalClearanceDetector(
                                    t_0=ev["t_0"], t_act=ev["t_act"], v_ff=v_ff,
                                    min_active_s=30, confirm_s=15, max_cap_s=660,
                                )

                    # Feedback pushing
                    for si, ev in enumerate(evs):
                        hor = min(c12.SHIFT_END_S - 1, ev["t_0"] + c12.LABEL_HORIZON_S)
                        if si in ev_state and si not in ev_pushed:
                            es = ev_state[si]
                            if arm in ("Cancel_Only_PreAct_IPW20", "Cond_PreAct_Gated_IPW20", "Cond_PreAct_SensorNoise_IPW20") and t < ev["t_act"]:
                                continue
                            if arm == "Cond_PreAct_SensorNoise_IPW20" and es["is_s1"] and es.get("sensor_preact_hit"):
                                # Sensor-declared pre-actuation positive pushed immediately at t_act with w=1.0!
                                abs_av = abs_off + float(ev["t_act"])
                                err = 0.0 if es["in1"] else 1.0
                                es["fb_weight_pushed"] = 1.0
                                es["y_pushed_sensor"] = 1
                                heapq.heappush(fb_heap, (abs_av, 1, err, 1.0))
                                ev_pushed.add(si)
                                continue
                            m_pos = ev_thit[si] is not None
                            m_neg = t >= hor
                            if m_pos or m_neg:
                                y_obs = 1 if m_pos else 0
                                abs_av = abs_off + float(ev_thit[si] if m_pos else hor)
                                es["y_obs_sim"] = y_obs
                                es["abs_t_avail"] = abs_av
                                if arm in ("Baseline_Fixed", "Always_Meter"):
                                    ev_pushed.add(si)
                                    continue
                                err = 0.0 if ((y_obs == 0 and es["in0"]) or (y_obs == 1 and es["in1"])) else 1.0
                                if arm == "Cond_PreAct_SensorNoise_IPW20":
                                    w_p = 1.0 if (not es["is_s1"]) else ((1.0 / c12.Q_PROBE_LOCKED) if es["probed"] else None)
                                else:
                                    w_p = w251._fb_weight_for_arm(
                                        arm, es["is_s1"], es["acted"], es["probed"],
                                        bool(ev_pending_probe.get(si, False)), bool(es.get("preact_hit_by_t70")),
                                    )
                                es["fb_weight_pushed"] = w_p
                                if w_p is not None:
                                    heapq.heappush(fb_heap, (abs_av, y_obs, err, float(w_p)))
                                ev_pushed.add(si)

                    # Still record true y_obs_sim at maturity even if G_noisy already pushed y_sensor at t_act!
                    for si, ev in enumerate(evs):
                        hor = min(c12.SHIFT_END_S - 1, ev["t_0"] + c12.LABEL_HORIZON_S)
                        if si in ev_state and ev_state[si]["y_obs_sim"] is None:
                            if ev_thit[si] is not None:
                                ev_state[si]["y_obs_sim"] = 1
                                ev_state[si]["abs_t_avail"] = abs_off + float(ev_thit[si])
                            elif t >= hor:
                                ev_state[si]["y_obs_sim"] = 0
                                ev_state[si]["abs_t_avail"] = abs_off + float(hor)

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
                            probed = False
                            act = False
                            if arm == "Baseline_Fixed":
                                act = False
                            elif arm == "Always_Meter":
                                act = True
                            elif arm == "Mondrian_Aug_Censored":
                                act = is_s1
                            elif arm == "Mondrian_Aug_IPW20":
                                if is_s1 and float(ev["probe_u"]) < c12.Q_PROBE_LOCKED:
                                    probed = True; act = False
                                else:
                                    act = is_s1
                                ev_pending_probe[si] = probed
                            else:
                                ev_pending_probe[si] = bool(is_s1 and float(ev["probe_u"]) < c12.Q_PROBE_LOCKED)
                                act = is_s1
                            ev_state[si] = {
                                "global_idx": int(ev["global_idx"]), "shift_idx": sh_idx, "regime": sh_info["regime"],
                                "slot": si, "t_0": int(ev["t_0"]), "dur_s": int(ev["dur_s"]), "n_blk": int(ev["n_blk"]),
                                "abs_t_issue": abs_now,
                                "a0_at_issue": round(a0, 5), "a1_at_issue": round(a1, 5),
                                "p_hat": round(p_hat, 5),
                                "in0": in0, "in1": in1, "is_s1": is_s1,
                                "probed": probed, "acted": act, "cancelled_preact_probe": False,
                                "preact_hit_by_t70": None,
                                "sensor_preact_hit": None, "sensor_category": None,
                                "up_rho_inst_at_t70": None, "up_rho_lagged_obs_at_t70": None, "hd_lagged_at_t70": None,
                                "prior_det_active_at_t70": None,
                                "meter_cmd_cut_active_s_win": 0, "meter_exec_main_g_s_win": None,
                                "fb_weight_pushed": None, "y_obs_sim": None, "abs_t_avail": None,
                                "y_base_0bar": (int(base_y_map[int(ev["global_idx"])]) if base_y_map is not None else None),
                                "y_exact_pi0": None, "y_true_online_pi_cont": None,
                            }

                    buf.append({"up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt})
                    obs = buf[0]
                    for si, ev in enumerate(evs):
                        if t == ev["t_act"] and si in ev_state:
                            u_lag = float(obs["up_rho"])
                            ev_state[si]["up_rho_lagged_obs_at_t70"] = round(u_lag, 5)
                            ev_state[si]["hd_lagged_at_t70"] = round(max(0.0, min(1.0, (r_hi - u_lag) / (r_hi - r_lo))), 5)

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
                    c12._apply_sawh_step(traci, spec, cfg, ctrls, zone_tids, meter_list, local_tid, obs, active_inc, in_hold, params, enable_meter=enable_meter_arm)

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

                    for si, ev in enumerate(evs):
                        hor = min(c12.SHIFT_END_S - 1, ev["t_0"] + c12.LABEL_HORIZON_S)
                        if t == hor and si in meter_exec_g_at_tact:
                            ev_meter_exec_g_win[si] = int(sum(ctrls[tid].exec_main_g_s for tid in meter_list)) - meter_exec_g_at_tact[si]

                max_g = max((ctrls[tid].max_link_cont_green for tid in zone_tids), default=0)
                sv = sum(c.safety_violations for c in ctrls.values())
                shift_meter_exec_g_s = int(sum(ctrls[tid].exec_main_g_s for tid in meter_list))
            finally:
                traci.close()

            assert max_g <= cfg["max_g_s"], f"maxG violation: {max_g}"
            for si in range(c12.N_EVENTS_PER_SHIFT):
                ev_state[si]["meter_cmd_cut_active_s_win"] = int(ev_cmd_cut_active_s[si])
                ev_state[si]["meter_exec_main_g_s_win"] = ev_meter_exec_g_win[si]

            metrics = r2.verify_and_reconcile_sumo_outputs(trip_p, summ_p, veh_meta, st["rff"], float(c12.SHIFT_END_S), tel)

            # Exact 3-world counterfactuals (`bar0`, `pi0`, `true_online_pi_cont`) for COV_ARMS!
            if arm in COV_ARMS:
                realized_vec = [int(bool(ev_state[j]["acted"])) for j in range(4)]
                for si in range(4):
                    es = ev_state[si]
                    t0_i = int(evs[si]["t_0"])
                    hor_i = min(c12.SHIFT_END_S - 1, t0_i + c12.LABEL_HORIZON_S)
                    if bool(es["preact_hit_by_t70"]):
                        es["y_exact_pi0"] = 1
                        es["y_true_online_pi_cont"] = 1
                    else:
                        any_later_slot_in_win = any(int(evs[j]["t_act"]) <= hor_i for j in range(si + 1, 4))
                        later_realized_acted_in_win = any(
                            realized_vec[j] == 1 and int(evs[j]["t_act"]) <= hor_i
                            for j in range(si + 1, 4)
                        )
                        if not bool(es["acted"]):
                            es["y_true_online_pi_cont"] = int(es["y_obs_sim"])
                            if not later_realized_acted_in_win:
                                es["y_exact_pi0"] = int(es["y_obs_sim"])
                            else:
                                v_pi0 = tuple(realized_vec[j] if j < si else 0 for j in range(4))
                                y0, c0, t0r, s0 = w251._run_fixed_action_branch_y(sumo_bin, st, cfg, spec, rou_p, seed, evs, si, v_pi0, live_ep)
                                es["y_exact_pi0"] = y0
                                branch_col += c0; branch_tel += t0r; branch_sv += s0; n_branch_replays += 1
                        else:
                            v_pi0 = tuple(realized_vec[j] if j < si else 0 for j in range(4))
                            y0, c0, t0r, s0 = w251._run_fixed_action_branch_y(sumo_bin, st, cfg, spec, rou_p, seed, evs, si, v_pi0, live_ep)
                            es["y_exact_pi0"] = y0
                            branch_col += c0; branch_tel += t0r; branch_sv += s0; n_branch_replays += 1
                            if not any_later_slot_in_win:
                                es["y_true_online_pi_cont"] = y0
                            else:
                                tr_res = _run_oos_true_online_pi_cont_y(
                                    sumo_bin, st, cfg, sb, spec, rou_p, seed, abs_off, evs, si, arm,
                                    [bool(x) for x in realized_vec[:si]], es,
                                    a0_shift_start, a1_shift_start, fb_heap_shift_start, live_ep,
                                )
                                es["y_true_online_pi_cont"] = int(tr_res["y_true_online"])
                                max_fork_p_diff = max(max_fork_p_diff, float(tr_res["prefix_p_diff"]))
                                branch_col += tr_res["collisions"]; branch_tel += tr_res["teleports"]; branch_sv += tr_res["safety_violations"]
                                n_branch_replays += 1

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


def run_worker(stage_dir: Path, stratum: str, trajs: list[int], out_json: Path) -> None:
    sumo_bin = w251.configure_sumo_bin()
    scfg = OOS_STRATA[stratum]
    bnd = json.loads((stage_dir / "outputs" / "v12_c1a_connected_endpoint_bundles.json").read_text(encoding="utf-8"))
    sb = bnd["strata"][scfg["bundle_key"]]
    ct = scfg["city_tag"]
    bf = float(scfg["bypass_frac"])
    cfg = c12.CITY_CFGS[ct]
    st = c12._prepare_static(stage_dir, ct)
    if bf > 0.0:
        assert st["byp"] and len(st["byp"]) > 0, f"Bypass route missing for {ct}"

    t0_w = time.time()
    traj_out = []
    for traj_id in trajs:
        shifts = build_oos_traj_shifts(stratum, traj_id)
        arms_res = []
        base_y_map: dict[int, int] | None = None
        for arm in scfg["arms"]:
            res_a = run_one_oos_arm(sumo_bin, st, cfg, sb, stratum, traj_id, bf, arm, shifts, base_y_map)
            if arm == "Baseline_Fixed":
                base_y_map = {int(e["global_idx"]): int(e["y_obs_sim"]) for e in res_a["events"]}
                for e in res_a["events"]:
                    e["y_base_0bar"] = int(e["y_obs_sim"])
            arms_res.append(res_a)
        traj_out.append({"stratum": stratum, "traj_id": int(traj_id), "arm_results": arms_res})

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps({
        "stage": "v25_2_oos_transfer_and_sensor_shard",
        "stratum": stratum,
        "trajs": trajs,
        "sensor_params": {"lag_s": SENSOR_LAG_S, "fn": SENSOR_FN, "fp": SENSOR_FP},
        "elapsed_s": round(time.time() - t0_w, 2),
        "trajectories": traj_out,
    }, indent=2), encoding="utf-8")
    print(f"V25-2 {stratum} trajs={trajs} OK ({round(time.time()-t0_w,1)}s)")


def run_analyze(res_dir: Path, out_json: Path) -> None:
    by_key: dict[tuple[str, int], dict[str, Any]] = {}
    tot_col = tot_tel = tot_sv = tot_bcol = tot_btel = tot_bsv = tot_brep = 0
    max_fork_p_diff_all = 0.0
    all_xml = True

    for fp in sorted(res_dir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        for tr in d["trajectories"]:
            k = (str(tr["stratum"]), int(tr["traj_id"]))
            assert k not in by_key, f"Duplicate OOS trajectory {k}"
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

    exp_keys = {(s, t) for s in OOS_STRATA for t in range(21, 41)}
    assert set(by_key.keys()) == exp_keys, f"Missing OOS keys: {sorted(exp_keys - set(by_key.keys()))[:10]}"
    assert tot_col == 0 and tot_tel == 0 and tot_sv == 0 and tot_bcol == 0 and tot_btel == 0 and tot_bsv == 0 and all_xml

    strata_summary = {}
    for stratum, scfg in OOS_STRATA.items():
        arms = list(scfg["arms"])
        cls_active = list(scfg["active_classes"])
        arms_shift_delay: dict[str, list[float]] = {a: [] for a in arms}
        arms_cls_delay: dict[str, dict[str, list[float]]] = {a: {c: [] for c in cls_active} for a in arms}
        arms_exec_g: dict[str, list[float]] = {a: [] for a in arms}
        arms_cmd_cut: dict[str, list[float]] = {a: [] for a in arms}
        arms_events: dict[str, list[list[dict[str, Any]]]] = {a: [] for a in arms}

        for t in range(21, 41):
            tr_map = {a["arm"]: a for a in by_key[(stratum, t)]["arm_results"]}
            for a in arms:
                shs = tr_map[a]["shifts"]
                arms_shift_delay[a].append(float(np.mean([float(s["common_od_delay_vehh"]) for s in shs])))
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
                per_c[c] = w251._p20(dc)
            holms = w251.holm_exact([per_c[c]["wilcoxon_p"] for c in cls_active])
            m_f = len(cls_active)
            tcrit_bonf = float(student_t.ppf(1.0 - 0.05 / (2.0 * m_f), df=19))
            for c, hp in zip(cls_active, holms):
                per_c[c]["holm_p_full"] = hp
                per_c[c]["sim_ci95_bonf_full"] = [round(per_c[c]["mean"] - tcrit_bonf * per_c[c]["se"], 4), round(per_c[c]["mean"] + tcrit_bonf * per_c[c]["se"], 4)]
            return {"total": w251._p20(d_tot), "classes": per_c}

        p_ev_lookup = {}
        for hi_idx, lst in enumerate(arms_events["Mondrian_Aug_IPW20"], 1):
            for e in lst:
                p_ev_lookup[(hi_idx, int(e["shift_idx"]), int(e["slot"]))] = e

        ev_diag = {}
        for a in arms:
            if a in ("Baseline_Fixed", "Always_Meter", "Mondrian_Aug_Censored"):
                continue
            flat = [e for lst in arms_events[a] for e in lst]
            n_s1 = sum(1 for e in flat if bool(e["is_s1"]))
            n_pre_s1 = sum(1 for e in flat if bool(e["is_s1"]) and bool(e["preact_hit_by_t70"]))
            n_pr = sum(1 for e in flat if bool(e["probed"]))
            n_can = sum(1 for e in flat if bool(e["cancelled_preact_probe"]))
            n_can_lag_sat = 0
            n_can_nz_dg = 0
            for hi_idx, lst in enumerate(arms_events[a], 1):
                for e in lst:
                    if bool(e["cancelled_preact_probe"]):
                        if (e.get("up_rho_lagged_obs_at_t70") or 0.0) >= 0.65:
                            n_can_lag_sat += 1
                        pe = p_ev_lookup[(hi_idx, int(e["shift_idx"]), int(e["slot"]))]
                        if int(e["meter_exec_main_g_s_win"]) != int(pe["meter_exec_main_g_s_win"]):
                            n_can_nz_dg += 1
            rec = {
                "n_events": len(flat),
                "n_singleton_1_alerts": n_s1,
                "n_preact_hit_among_s1": n_pre_s1,
                "n_realized_probes": n_pr,
                "n_cancelled_preact_probes": n_can,
                "n_cancelled_lagged_obs_up_rho_ge_065": n_can_lag_sat,
                "n_cancelled_nonzero_exec_green_delta_vs_P": n_can_nz_dg,
                "mean_shift_delay_vehh": round(float(np.mean(arms_shift_delay[a])), 5),
                "coverage_3worlds": {
                    "world_bar0": w251._cov_summary(arms_events[a], "y_base_0bar"),
                    "world_pi0": w251._cov_summary(arms_events[a], "y_exact_pi0"),
                    "world_true_online_pi_cont": w251._cov_summary(arms_events[a], "y_true_online_pi_cont"),
                },
            }
            if a == "Cond_PreAct_SensorNoise_IPW20":
                s1_flat = [e for e in flat if bool(e["is_s1"])]
                cats: dict[str, int] = {}
                for e in s1_flat:
                    ck = str(e.get("sensor_category"))
                    cats[ck] = cats.get(ck, 0) + 1
                fp_true_y0 = sum(1 for e in s1_flat if e.get("sensor_category") == "FP_unresolved" and int(e["y_exact_pi0"]) == 0)
                rec["sensor_s1_confusion_counts"] = cats
                rec["sensor_fp_with_true_pi0_zero"] = fp_true_y0
            ev_diag[a] = rec

        contrasts = {
            "Aug_IPW20_minus_Censored": _contrast("Mondrian_Aug_IPW20", "Mondrian_Aug_Censored"),
            "Cond_Gated_minus_Aug_IPW20": _contrast("Cond_PreAct_Gated_IPW20", "Mondrian_Aug_IPW20"),
            "Cancel_Only_minus_Aug_IPW20": _contrast("Cancel_Only_PreAct_IPW20", "Mondrian_Aug_IPW20"),
            "Cond_Gated_minus_Cancel_Only": _contrast("Cond_PreAct_Gated_IPW20", "Cancel_Only_PreAct_IPW20"),
            "Cond_Gated_minus_Censored": _contrast("Cond_PreAct_Gated_IPW20", "Mondrian_Aug_Censored"),
            "Cond_Gated_minus_Always": _contrast("Cond_PreAct_Gated_IPW20", "Always_Meter"),
            "Cond_Gated_minus_Baseline_Fixed": _contrast("Cond_PreAct_Gated_IPW20", "Baseline_Fixed"),
        }
        if "Cond_PreAct_SensorNoise_IPW20" in arms:
            contrasts["SensorNoise_minus_Aug_IPW20"] = _contrast("Cond_PreAct_SensorNoise_IPW20", "Mondrian_Aug_IPW20")
            contrasts["SensorNoise_minus_Cond_Gated"] = _contrast("Cond_PreAct_SensorNoise_IPW20", "Cond_PreAct_Gated_IPW20")
            contrasts["SensorNoise_minus_Censored"] = _contrast("Cond_PreAct_SensorNoise_IPW20", "Mondrian_Aug_Censored")
            contrasts["SensorNoise_minus_Always"] = _contrast("Cond_PreAct_SensorNoise_IPW20", "Always_Meter")

        num_g = [arms_shift_delay["Mondrian_Aug_IPW20"][i] - arms_shift_delay["Cond_PreAct_Gated_IPW20"][i] for i in range(20)]
        den_p = [arms_shift_delay["Mondrian_Aug_IPW20"][i] - arms_shift_delay["Mondrian_Aug_Censored"][i] for i in range(20)]
        fieller_noisy = None
        if "Cond_PreAct_SensorNoise_IPW20" in arms:
            num_n = [arms_shift_delay["Mondrian_Aug_IPW20"][i] - arms_shift_delay["Cond_PreAct_SensorNoise_IPW20"][i] for i in range(20)]
            fieller_noisy = w251.fieller_ratio_ci95(num_n, den_p)

        strata_summary[stratum] = {
            "bypass_frac": scfg["bypass_frac"],
            "seed_offset": scfg["s_off"],
            "traj_ids": list(range(21, 41)),
            "active_classes": cls_active,
            "arm_mean_shift_delays_vehh": {a: round(float(np.mean(v)), 5) for a, v in arms_shift_delay.items()},
            "arm_mean_shift_meter_exec_main_g_s": {a: round(float(np.mean(v)), 3) for a, v in arms_exec_g.items()},
            "arm_diagnostics": ev_diag,
            "fieller_surcharge_recovery_G": w251.fieller_ratio_ci95(num_g, den_p),
            "fieller_surcharge_recovery_G_noisy": fieller_noisy,
            "paired_contrasts_20hist": contrasts,
            "per_history_20_vectors": {
                "traj_ids": list(range(21, 41)),
                "total_shift_mean_vehh": {a: [round(x, 6) for x in arms_shift_delay[a]] for a in arms},
                "class_shift_mean_vehh": {
                    a: {c: [round(x, 6) for x in arms_cls_delay[a][c]] for c in cls_active}
                    for a in arms
                },
            },
        }

    out = {
        "stage": "v25_2_oos_transfer_and_sensor_summary",
        "n_oos_strata": 2,
        "n_histories_per_stratum": 20,
        "traj_id_range": [21, 40],
        "sensor_params": {"lag_s": SENSOR_LAG_S, "fn": SENSOR_FN, "fp": SENSOR_FP},
        "all_summary_xml_verified": all_xml,
        "collisions": tot_col, "teleports": tot_tel, "safety_violations": tot_sv,
        "branch_replays_total": tot_brep,
        "max_true_online_fork_p_diff": max_fork_p_diff_all,
        "branch_collisions": tot_bcol, "branch_teleports": tot_btel, "branch_safety_violations": tot_bsv,
        "strata": strata_summary,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"V25-2 OOS MERGE OK (40/40 unseen histories, 0 col/tel/sv, branch_replays={tot_brep}, max_fork_p_diff={max_fork_p_diff_all})!")
    for s in OOS_STRATA:
        ss = strata_summary[s]
        c_pc = ss["paired_contrasts_20hist"]["Aug_IPW20_minus_Censored"]["total"]
        c_gp = ss["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
        c_bp = ss["paired_contrasts_20hist"]["Cancel_Only_minus_Aug_IPW20"]["total"]
        c_gb = ss["paired_contrasts_20hist"]["Cond_Gated_minus_Cancel_Only"]["total"]
        c_ga = ss["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["total"]
        msg = (
            f"  {s:16s}: P-C={c_pc['mean']:+.2f} | G-P={c_gp['mean']:+.2f} {c_gp['ci95_t']} (P_W={c_gp['wilcoxon_p_sci']}) = "
            f"(B-P {c_bp['mean']:+.2f}) + (G-B {c_gb['mean']:+.2f}) | G-A={c_ga['mean']:+.2f}"
        )
        if "SensorNoise_minus_Aug_IPW20" in ss["paired_contrasts_20hist"]:
            c_np = ss["paired_contrasts_20hist"]["SensorNoise_minus_Aug_IPW20"]["total"]
            msg += f" | G_noisy-P={c_np['mean']:+.2f} {c_np['ci95_t']} (P_W={c_np['wilcoxon_p_sci']})"
        print(msg)


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("worker")
    w.add_argument("--stage-dir", required=True)
    w.add_argument("--stratum", required=True, choices=tuple(OOS_STRATA.keys()))
    w.add_argument("--trajs", required=True)
    w.add_argument("--out-json", required=True)
    a = sub.add_parser("analyze")
    a.add_argument("--res-dir", required=True)
    a.add_argument("--out-json", required=True)
    args = ap.parse_args()
    if args.cmd == "worker":
        trajs = [int(x) for x in args.trajs.split(",") if x.strip()]
        run_worker(Path(args.stage_dir), args.stratum, trajs, Path(args.out_json))
    else:
        run_analyze(Path(args.res_dir), Path(args.out_json))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
