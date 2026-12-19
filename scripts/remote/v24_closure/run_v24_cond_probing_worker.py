#!/usr/bin/env python3
"""Paper 1 v24.0 Experiment V24-2 (R03): Pre-Actuation-Gated Conditional Probing
Closed-Loop Mechanism Test (Astra v23 §21).

Pre-registered in `docs/first_paper_v24_decisive_mechanism_and_revision_plan_2026-12-19.md`.
Evaluates two strictly causal closed-loop arms on the exact locked 20 independent 4-shift
histories across all 3 Stage-2 strata (`bcn1875_b0`, `slc_b0`, `slc_b20`; Eclipse SUMO 1.25.0):

  1. `Censored_PreAct_Obs` (pre-actuation sensing control):
     - Never withholds metering for feedback (`act = is_s1`, `probed = False`).
     - Logs all non-metered events (`not act`) with unit weight `w = 1.0`, AND logs any
       metered `{1}` alert whose 1-s connected queue already crossed the boundary during
       the pre-actuation lead `(t_0 + 60, t_0 + 70]` with unit weight `w = 1.0`.
     - Isolates pure pre-actuation observability from conditional holdout probing.

  2. `Cond_PreAct_Gated_IPW20` (Astra §21 falsifiable candidate):
     - At `t_0 + 60 s`: computes conformal set `(in0, in1, is_s1)` and marks
       `pending_probe = (is_s1 and probe_u < 0.20)`.
     - During `(t_0 + 60, t_0 + 70]`: monitors the causal 1-s connected queue criterion.
     - At `t_0 + 70 s` (earliest safe metering enablement, zero lookahead):
       * If `is_s1` and `preact_hit`: cancels any pending holdout probe (`probed = False`,
         `cancelled_preact_probe = pending_probe`), executes metering (`act = True`), and logs
         the already-observed positive (`y_obs = 1`) with unit weight `w = 1.0` (NOT `1/q`!).
       * If `is_s1` and NOT `preact_hit` (genuinely unresolved at `t_0 + 70 s`):
         - If `pending_probe`: executes holdout probe (`probed = True`, `act = False`) and
           logs `(abs_av, y_obs, err, w = 1/0.20 = 5.0)`.
         - Else: executes metering (`act = True`); outcome is genuinely censored (not pushed).
       * If `not is_s1`: `act = False`, logs `(abs_av, y_obs, err, w = 1.0)`.
     - Preserves exact single-step conditional unbiasedness `E[w_i Z_i e_i | F_i] = e_i`
       (proved machine-checked in Lean 4 Theorem #30 `preact_gated_ipw_unbiased`).

Also evaluates exact unentered/unfinished vehicle counts, all 4/5/6 approach classes,
realized vs cancelled probe counts, upstream guard saturation diagnostics (`h_d == 0`),
and exact 3-world coverage (`bar0` unblocked, `pi0` fixed-policy common-prefix counterfactual,
`pi_cont` live-continuation counterfactual) on every trajectory!

Usage:
  Worker shard (complete 4-shift histories, NEVER split across shards):
    python run_v24_cond_probing_worker.py worker --stage-dir ... --stratum bcn1875_b0 --trajs 1,2 --out-json ... [--verify-v12-parity]
  Remote merge & verify:
    python run_v24_cond_probing_worker.py analyze --res-dir ... --stage-dir ... --out-json ...
"""

from __future__ import annotations

import argparse
from collections import deque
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
    _HERE.parent / "v14_closure",
    _HERE.parent / "v13_closure",
    _HERE.parent / "v12_closure",
    _HERE.parent / "v10_closure",
    _HERE.parent / "v8_audit",
    Path("/home/erzhu419/scheduleurm_work/v24_mechanism_stage/scripts"),
    Path("/home/erzhu419/scheduleurm_work/v20_paris_fix_stage/scripts"),
):
    if _cand.exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

import run_v8_r3_faithful_sumo_worker as v8  # noqa: E402
import run_v10_r2_movement_and_ppv_worker as r2  # noqa: E402
import run_v10_r3_same_clock_worker as r3  # noqa: E402
import run_v12_c1_causal_bifurcation_worker as c12  # noqa: E402
import run_v13_c_exact_causal_worker as c13  # noqa: E402

NEW_ARMS = ("Censored_PreAct_Obs", "Cond_PreAct_Gated_IPW20")
STRATA_ALL = ("bcn1875_b0", "slc_b0", "slc_b20")
SG_KEYS = ("main_affected", "main_opposing", "crit_cross", "upstream_cross", "downstream_cross", "bypass_diverted")


def configure_gpu1_sumo() -> str:
    sumo_home = Path("/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo")
    sumo_bin = sumo_home / "bin" / "sumo"
    tools = sumo_home / "tools"
    if sumo_bin.exists():
        import os
        os.environ["SUMO_HOME"] = str(sumo_home)
        if str(tools) not in sys.path:
            sys.path.insert(0, str(tools))
        return str(sumo_bin)
    sb, _ = v8.configure_sumo_runtime("", "", "")
    return sb


def _run_exact_branch_y(
    sumo_bin: str, st: dict, cfg: dict, spec: dict, rou_p: Path,
    seed: int, evs: list[dict], target_si: int, action_vec: tuple[int, int, int, int],
    live_ep: str,
) -> tuple[int, int, int, int]:
    """Exact common-prefix `[0, hor]` SUMO rollout returning `(y_target, col, tel, sv)` for target slot `target_si`."""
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

    a0 = float(c12.ALPHA_TARGET)
    a1 = float(c12.ALPHA_TARGET)
    fb_heap: list[tuple[float, int, float, float]] = []
    shift_records = []
    event_records = []
    branch_col = branch_tel = branch_sv = 0
    n_branch_replays = 0

    for sh_info in shifts:
        sh_idx = int(sh_info["shift_idx"])
        evs = sh_info["events"]
        seed = int(sh_info["seed"])
        lf = float(sh_info["load_factor"])
        abs_off = float((sh_idx - 1) * c12.SHIFT_END_S)
        spec = c12.scale_spec(st["base_spec"], cfg["main_vph"], lf, evs[0]["t_0"], evs[0]["dur_s"], c12.SHIFT_END_S)
        tmpdir = Path(tempfile.mkdtemp(prefix=f"v24cp_{stratum[:3]}_t{traj_id}_s{sh_idx}_{arm[:6]}_"))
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

                    # Resolve act/probed at t_act BEFORE pushing feedback for NEW_ARMS!
                    for si, ev in enumerate(evs):
                        if t == ev["t_act"] and si in ev_state:
                            es = ev_state[si]
                            preact_hit = bool(ev_thit[si] is not None)
                            es["preact_hit_by_t70"] = preact_hit
                            es["up_rho_at_t70"] = round(float(up_rho), 5)
                            es["prior_det_active_at_t70"] = bool(active_det is not None)
                            if arm == "Censored_PreAct_Obs":
                                # Always meter on {1}; never probe
                                es["acted"] = bool(es["is_s1"])
                                es["probed"] = False
                                es["cancelled_preact_probe"] = False
                            elif arm == "Cond_PreAct_Gated_IPW20":
                                if es["is_s1"]:
                                    pend = bool(ev_pending_probe.get(si, False))
                                    if preact_hit:
                                        # Cancel redundant probe; meter; log y=1 with w=1.0!
                                        es["acted"] = True
                                        es["probed"] = False
                                        es["cancelled_preact_probe"] = pend
                                    else:
                                        if pend:
                                            es["acted"] = False
                                            es["probed"] = True
                                            es["cancelled_preact_probe"] = False
                                        else:
                                            es["acted"] = True
                                            es["probed"] = False
                                            es["cancelled_preact_probe"] = False
                                else:
                                    es["acted"] = False
                                    es["probed"] = False
                                    es["cancelled_preact_probe"] = False
                            # Enable metering if acted == True
                            if es["acted"]:
                                active_det = r3.CausalClearanceDetector(
                                    t_0=ev["t_0"], t_act=ev["t_act"], v_ff=v_ff,
                                    min_active_s=30, confirm_s=15, max_cap_s=660,
                                )

                    # Feedback pushing (identical timing for archived arms; causal >= t_act resolution for NEW_ARMS)
                    for si, ev in enumerate(evs):
                        hor = min(c12.SHIFT_END_S - 1, ev["t_0"] + c12.LABEL_HORIZON_S)
                        if si in ev_state and si not in ev_pushed:
                            es = ev_state[si]
                            # For NEW_ARMS, wait until t >= t_act so acted/probed/preact_hit is finalized
                            if arm in NEW_ARMS and t < ev["t_act"]:
                                continue
                            m_pos = ev_thit[si] is not None
                            m_neg = t >= hor
                            if m_pos or m_neg:
                                y_obs = 1 if m_pos else 0
                                abs_av = abs_off + float(ev_thit[si] if m_pos else hor)
                                es["y_obs_sim"] = y_obs
                                es["abs_t_avail"] = abs_av
                                err = 0.0 if ((y_obs == 0 and es["in0"]) or (y_obs == 1 and es["in1"])) else 1.0
                                w_pushed = None
                                if arm == "Mondrian_Aug_Censored":
                                    if not es["acted"]:
                                        w_pushed = 1.0
                                elif arm == "Mondrian_Aug_IPW20":
                                    if not es["is_s1"]:
                                        w_pushed = 1.0
                                    elif es["probed"]:
                                        w_pushed = 1.0 / c12.Q_PROBE_LOCKED
                                elif arm == "Censored_PreAct_Obs":
                                    if (not es["acted"]) or bool(es.get("preact_hit_by_t70")):
                                        w_pushed = 1.0
                                elif arm == "Cond_PreAct_Gated_IPW20":
                                    if not es["is_s1"]:
                                        w_pushed = 1.0
                                    elif bool(es.get("preact_hit_by_t70")):
                                        w_pushed = 1.0
                                    elif es["probed"]:
                                        w_pushed = 1.0 / c12.Q_PROBE_LOCKED
                                es["fb_weight_pushed"] = w_pushed
                                if w_pushed is not None:
                                    heapq.heappush(fb_heap, (abs_av, y_obs, err, float(w_pushed)))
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
                            elif arm in NEW_ARMS:
                                ev_pending_probe[si] = bool(is_s1 and float(ev["probe_u"]) < c12.Q_PROBE_LOCKED)
                                act = is_s1  # provisional until finalized at t_act
                            ev_state[si] = {
                                "global_idx": int(ev["global_idx"]), "shift_idx": sh_idx, "regime": sh_info["regime"],
                                "slot": si, "t_0": int(ev["t_0"]), "dur_s": int(ev["dur_s"]), "n_blk": int(ev["n_blk"]),
                                "abs_t_issue": abs_now, "n_fb_popped": n_pop,
                                "a0_at_issue": round(a0, 5), "a1_at_issue": round(a1, 5),
                                "q0_at_issue": round(q0, 5), "q1_at_issue": round(q1, 5),
                                "p_hat": round(p_hat, 5),
                                "in0": in0, "in1": in1, "is_s1": is_s1, "is_empty": is_emp, "is_abstain_01": is_amb,
                                "probed": probed, "acted": act, "cancelled_preact_probe": False,
                                "preact_hit_by_t70": None, "up_rho_at_t70": None, "prior_det_active_at_t70": None,
                                "fb_weight_pushed": None, "y_obs_sim": None, "abs_t_avail": None,
                                "y_base_0bar": int(base_y_map[int(ev["global_idx"])]),
                                "y_exact_pi0": None, "y_exact_pi_cont": None,
                            }

                    buf.append({"up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt})
                    obs = buf[0]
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
                    traci.simulationStep()
                    col += int(traci.simulation.getCollidingVehiclesNumber())
                    tel += int(traci.simulation.getStartingTeleportNumber())
                max_g = max((ctrls[tid].max_link_cont_green for tid in zone_tids), default=0)
                sv = sum(c.safety_violations for c in ctrls.values())
            finally:
                traci.close()

            assert max_g <= cfg["max_g_s"], f"maxG violation: {max_g}"
            metrics = r2.verify_and_reconcile_sumo_outputs(trip_p, summ_p, veh_meta, st["rff"], float(c12.SHIFT_END_S), tel)

            # Exact 3-world counterfactual labels (`pi_0` and `pi_cont`) for NEW_ARMS!
            if arm in NEW_ARMS:
                realized_vec = [int(bool(ev_state[j]["acted"])) for j in range(4)]
                for si in range(4):
                    es = ev_state[si]
                    t0_i = int(evs[si]["t_0"])
                    hor_i = min(c12.SHIFT_END_S - 1, t0_i + c12.LABEL_HORIZON_S)
                    if bool(es["preact_hit_by_t70"]):
                        # Hit strictly before t_act => BOTH pi_0 and pi_cont are deterministically 1!
                        es["y_exact_pi0"] = 1
                        es["y_exact_pi_cont"] = 1
                    else:
                        # Check if any later metered event could enter inside [t_0, hor_i]
                        later_acted_in_win = any(
                            realized_vec[j] == 1 and int(evs[j]["t_act"]) <= hor_i
                            for j in range(si + 1, 4)
                        )
                        if not bool(es["acted"]):
                            # Already unmetered at si!
                            es["y_exact_pi_cont"] = int(es["y_obs_sim"])
                            if not later_acted_in_win:
                                es["y_exact_pi0"] = int(es["y_obs_sim"])
                            else:
                                # Replay pi_0 with 0 from si onward
                                v_pi0 = tuple(realized_vec[j] if j < si else 0 for j in range(4))
                                y0, c0, t0r, s0 = _run_exact_branch_y(sumo_bin, st, cfg, spec, rou_p, seed, evs, si, v_pi0, live_ep)
                                es["y_exact_pi0"] = y0
                                branch_col += c0; branch_tel += t0r; branch_sv += s0; n_branch_replays += 1
                        else:
                            # Metered & unresolved at t_act: replay pi_0 (0 from si onward) AND pi_cont (0 at si, realized_vec for j > si)
                            v_pi0 = tuple(realized_vec[j] if j < si else 0 for j in range(4))
                            y0, c0, t0r, s0 = _run_exact_branch_y(sumo_bin, st, cfg, spec, rou_p, seed, evs, si, v_pi0, live_ep)
                            es["y_exact_pi0"] = y0
                            branch_col += c0; branch_tel += t0r; branch_sv += s0; n_branch_replays += 1
                            if not later_acted_in_win:
                                es["y_exact_pi_cont"] = y0
                            else:
                                v_pc = tuple(0 if j == si else realized_vec[j] for j in range(4))
                                yc, cc, tcr, sc = _run_exact_branch_y(sumo_bin, st, cfg, spec, rou_p, seed, evs, si, v_pc, live_ep)
                                es["y_exact_pi_cont"] = yc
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
        "branch_collisions": branch_col,
        "branch_teleports": branch_tel,
        "branch_safety_violations": branch_sv,
        "shifts": shift_records,
        "events": event_records,
    }


def run_worker(stage_dir: Path, stratum: str, trajs: list[int], out_json: Path, verify_v12_parity: bool) -> None:
    sumo_bin = configure_gpu1_sumo()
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

        if verify_v12_parity:
            for ref_arm in ("Mondrian_Aug_Censored", "Mondrian_Aug_IPW20"):
                res_chk = run_one_arm_trajectory(sumo_bin, st, cfg, sb, stratum, traj_id, bf, ref_arm, base_y_map)
                ref_sh = {int(s["shift_idx"]): float(s["common_od_delay_vehh"]) for s in v12_by_arm[ref_arm]["shifts"]}
                new_sh = {int(s["shift_idx"]): float(s["common_od_delay_vehh"]) for s in res_chk["shifts"]}
                max_d = max(abs(new_sh[s] - ref_sh[s]) for s in range(1, 5))
                ref_act = [bool(e["acted"]) for e in v12_by_arm[ref_arm]["events"]]
                new_act = [bool(e["acted"]) for e in res_chk["events"]]
                assert max_d <= 1e-4 and ref_act == new_act, f"v12 parity FAILED on {stratum} t{traj_id} {ref_arm}: max_d={max_d}"
                parity_checks[f"{stratum}_t{traj_id:02d}_{ref_arm}"] = {"max_delay_err_vehh": round(max_d, 7), "actions_exact_match": True}

        arms_res = []
        for arm in NEW_ARMS:
            arms_res.append(run_one_arm_trajectory(sumo_bin, st, cfg, sb, stratum, traj_id, bf, arm, base_y_map))
        traj_out.append({"stratum": stratum, "traj_id": int(traj_id), "arm_results": arms_res})

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps({
        "stage": "v24_2_cond_probing_shard",
        "stratum": stratum,
        "trajs": trajs,
        "parity_checks": parity_checks,
        "elapsed_s": round(time.time() - t0_w, 2),
        "trajectories": traj_out,
    }, indent=2), encoding="utf-8")
    print(f"V24-2 {stratum} trajs={trajs} OK (parity={bool(parity_checks)}, {round(time.time()-t0_w,1)}s)")


def holm_exact(pvals: list[float]) -> list[float]:
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    adj = [0.0] * m
    rmax = 0.0
    for rank, idx in enumerate(order):
        rmax = max(rmax, min(1.0, (m - rank) * float(pvals[idx])))
        adj[idx] = float(rmax)
    return adj


def _p20(vals: list[float]) -> dict[str, Any]:
    arr = np.asarray(vals, dtype=np.float64)
    n = len(arr)
    m = float(np.mean(arr))
    sd = float(np.std(arr, ddof=1)) if n > 1 else 0.0
    se = sd / math.sqrt(n) if n > 0 else 0.0
    tc = float(student_t.ppf(0.975, df=n - 1)) if n > 1 else 0.0
    nz = arr[np.abs(arr) > 1e-12]
    n_nz = int(nz.size)
    if n_nz < 3:
        wp, meth, wstat = 1.0, "degenerate_n_lt_3", 0.0
    else:
        ties = bool(len(np.unique(np.round(np.abs(nz), 12))) < n_nz)
        use_ex = (n_nz <= 50) and (not ties)
        wr = wilcoxon(nz, zero_method="wilcox", alternative="two-sided", method=("exact" if use_ex else "approx"))
        wp, meth, wstat = float(wr.pvalue), ("exact_enumeration" if use_ex else "asymptotic_normal"), float(wr.statistic)
    loo = [float(np.mean(np.delete(arr, i))) for i in range(n)]
    return {
        "n_histories": n,
        "mean": round(m, 6),
        "sd": round(sd, 6),
        "se": round(se, 6),
        "ci95_t": [round(m - tc * se, 6), round(m + tc * se, 6)],
        "wilcoxon_n_nonzero": n_nz,
        "wilcoxon_method": meth,
        "wilcoxon_stat": wstat,
        "wilcoxon_p": wp,
        "wilcoxon_p_sci": f"{wp:.4e}",
        "n_pos": int(np.sum(arr > 1e-12)),
        "n_neg": int(np.sum(arr < -1e-12)),
        "n_zero": int(np.sum(np.abs(arr) <= 1e-12)),
        "loo_range": [round(min(loo), 6), round(max(loo), 6)],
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
    # Equal-weight per-history negative coverage (over histories with >= 1 negative)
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
                for sh in ar["shifts"]:
                    tot_col += int(sh["collisions"])
                    tot_tel += int(sh["teleports"])
                    tot_sv += int(sh["safety_violations"])
                    all_xml = all_xml and bool(sh["summary_xml_verified"])

    exp_keys = {(s, t) for s in STRATA_ALL for t in range(1, 21)}
    assert set(by_key.keys()) == exp_keys, f"Missing keys: {sorted(exp_keys - set(by_key.keys()))[:10]}"
    assert tot_col == 0 and tot_tel == 0 and tot_sv == 0 and tot_bcol == 0 and tot_btel == 0 and tot_bsv == 0 and all_xml

    strata_summary = {}
    for stratum in STRATA_ALL:
        cls_active = ["main_affected", "crit_cross", "upstream_cross", "downstream_cross"] if stratum == "bcn1875_b0" else (
            ["main_affected", "main_opposing", "crit_cross", "upstream_cross", "downstream_cross"] if stratum == "slc_b0" else list(SG_KEYS)
        )
        # Load archived v12 Censored, Aug_IPW20, Always_Meter, Baseline_Fixed for exact paired contrasts on identical 20 histories!
        arms_shift_delay: dict[str, list[float]] = {a: [] for a in ("Baseline_Fixed", "Always_Meter", "Mondrian_Aug_Censored", "Mondrian_Aug_IPW20", "Censored_PreAct_Obs", "Cond_PreAct_Gated_IPW20")}
        arms_cls_delay: dict[str, dict[str, list[float]]] = {a: {c: [] for c in cls_active} for a in arms_shift_delay}
        arms_unent: dict[str, list[float]] = {a: [] for a in NEW_ARMS}
        arms_unfin: dict[str, list[float]] = {a: [] for a in NEW_ARMS}
        arms_events: dict[str, list[list[dict[str, Any]]]] = {a: [] for a in NEW_ARMS}

        for t in range(1, 21):
            v12 = json.loads((stage_dir / "results_v12" / "v12_r1" / "c1b_live" / f"v12_c1b_{stratum}_t{t:02d}.json").read_text(encoding="utf-8"))
            v12_map = {a["arm"]: a for a in v12["arm_results"]}
            for a in ("Baseline_Fixed", "Always_Meter", "Mondrian_Aug_Censored", "Mondrian_Aug_IPW20"):
                shs = v12_map[a]["shifts"]
                arms_shift_delay[a].append(float(np.mean([float(s["common_od_delay_vehh"]) for s in shs])))
                for c in cls_active:
                    arms_cls_delay[a][c].append(float(np.mean([float(s["class_delay_vehh"][c]) for s in shs])))
            tr_map = {a["arm"]: a for a in by_key[(stratum, t)]["arm_results"]}
            for a in NEW_ARMS:
                shs = tr_map[a]["shifts"]
                arms_shift_delay[a].append(float(np.mean([float(s["common_od_delay_vehh"]) for s in shs])))
                arms_unent[a].append(float(np.mean([float(s["n_unentered"]) for s in shs])))
                arms_unfin[a].append(float(np.mean([float(s["n_unfinished"]) for s in shs])))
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

        # Event-level diagnostics for NEW_ARMS
        ev_diag = {}
        for a in NEW_ARMS:
            flat = [e for lst in arms_events[a] for e in lst]
            n_s1 = sum(1 for e in flat if bool(e["is_s1"]))
            n_pr = sum(1 for e in flat if bool(e["probed"]))
            n_can = sum(1 for e in flat if bool(e["cancelled_preact_probe"]))
            n_act = sum(1 for e in flat if bool(e["acted"]))
            n_pre_s1 = sum(1 for e in flat if bool(e["is_s1"]) and bool(e["preact_hit_by_t70"]))
            n_w1_pre = sum(1 for e in flat if bool(e["is_s1"]) and bool(e["preact_hit_by_t70"]) and e["fb_weight_pushed"] == 1.0)
            n_w5 = sum(1 for e in flat if e["fb_weight_pushed"] == 5.0)
            # Check upstream guard saturation (up_rho >= 0.65) on cancelled pre-70s probes
            can_evs = [e for e in flat if bool(e["cancelled_preact_probe"])]
            n_can_guard_sat = sum(1 for e in can_evs if (e.get("up_rho_at_t70") or 0.0) >= 0.65)
            n_can_prior_det = sum(1 for e in can_evs if bool(e.get("prior_det_active_at_t70")))
            ev_diag[a] = {
                "n_events": len(flat),
                "n_singleton_1_alerts": n_s1,
                "n_preact_hit_among_s1": n_pre_s1,
                "n_realized_probes": n_pr,
                "n_cancelled_preact_probes": n_can,
                "n_cancelled_with_up_rho_ge_065": n_can_guard_sat,
                "n_cancelled_with_prior_det_active": n_can_prior_det,
                "n_metered_events": n_act,
                "n_unit_weight_preact_s1_updates": n_w1_pre,
                "n_ipw5_unresolved_updates": n_w5,
                "mean_shift_delay_vehh": round(float(np.mean(arms_shift_delay[a])), 5),
                "mean_unentered_per_shift": round(float(np.mean(arms_unent[a])), 3),
                "mean_unfinished_per_shift": round(float(np.mean(arms_unfin[a])), 3),
                "coverage_3worlds": {
                    "world_bar0": _cov_summary(arms_events[a], "y_base_0bar"),
                    "world_pi0": _cov_summary(arms_events[a], "y_exact_pi0"),
                    "world_pi_cont": _cov_summary(arms_events[a], "y_exact_pi_cont"),
                },
            }

        strata_summary[stratum] = {
            "active_classes": cls_active,
            "arm_mean_shift_delays_vehh": {a: round(float(np.mean(v)), 5) for a, v in arms_shift_delay.items()},
            "new_arm_diagnostics": ev_diag,
            "paired_contrasts_20hist": {
                "Cond_Gated_minus_Aug_IPW20": _contrast("Cond_PreAct_Gated_IPW20", "Mondrian_Aug_IPW20"),
                "Cond_Gated_minus_Censored": _contrast("Cond_PreAct_Gated_IPW20", "Mondrian_Aug_Censored"),
                "Cond_Gated_minus_Censored_PreAct_Obs": _contrast("Cond_PreAct_Gated_IPW20", "Censored_PreAct_Obs"),
                "Censored_PreAct_Obs_minus_Censored": _contrast("Censored_PreAct_Obs", "Mondrian_Aug_Censored"),
                "Cond_Gated_minus_Always": _contrast("Cond_PreAct_Gated_IPW20", "Always_Meter"),
                "Aug_IPW20_minus_Censored_ref": _contrast("Mondrian_Aug_IPW20", "Mondrian_Aug_Censored"),
            },
        }

    out = {
        "stage": "v24_2_preact_gated_conditional_probing_summary",
        "n_strata": 3,
        "n_histories_per_stratum": 20,
        "n_shifts_per_arm": 240,
        "parity_checks": parity_all,
        "all_summary_xml_verified": all_xml,
        "collisions": tot_col, "teleports": tot_tel, "safety_violations": tot_sv,
        "branch_replays_total": tot_brep,
        "branch_collisions": tot_bcol, "branch_teleports": tot_btel, "branch_safety_violations": tot_bsv,
        "strata": strata_summary,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"V24-2 MERGE OK (60/60 histories, 0 col/tel/sv, branch_replays={tot_brep})!")
    for s in STRATA_ALL:
        ss = strata_summary[s]
        c_ipw = ss["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
        c_cen = ss["paired_contrasts_20hist"]["Cond_Gated_minus_Censored"]["total"]
        c_obs = ss["paired_contrasts_20hist"]["Censored_PreAct_Obs_minus_Censored"]["total"]
        dg = ss["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
        print(f"  {s:10s}: probes={dg['n_realized_probes']} cancelled={dg['n_cancelled_preact_probes']} | Cond-IPW20={c_ipw['mean']:+.2f} {c_ipw['ci95_t']} (P_W={c_ipw['wilcoxon_p_sci']}) | Cond-Cen={c_cen['mean']:+.2f} {c_cen['ci95_t']} | CenObs-Cen={c_obs['mean']:+.2f} | neg_cov(pi0)={dg['coverage_3worlds']['world_pi0']['neg_pooled_pct']}%")


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("worker")
    w.add_argument("--stage-dir", required=True)
    w.add_argument("--stratum", required=True, choices=STRATA_ALL)
    w.add_argument("--trajs", required=True)
    w.add_argument("--out-json", required=True)
    w.add_argument("--verify-v12-parity", action="store_true")
    a = sub.add_parser("analyze")
    a.add_argument("--res-dir", required=True)
    a.add_argument("--stage-dir", required=True)
    a.add_argument("--out-json", required=True)
    args = ap.parse_args()
    if args.cmd == "worker":
        trajs = [int(x) for x in args.trajs.split(",") if x.strip()]
        run_worker(Path(args.stage_dir), args.stratum, trajs, Path(args.out_json), bool(args.verify_v12_parity))
    else:
        run_analyze(Path(args.res_dir), Path(args.stage_dir), Path(args.out_json))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
