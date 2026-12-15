#!/usr/bin/env python3
"""v20.0 Pre-Specified Bounded Paris Danton Movement-Classification Fix & Re-Verification Worker.

Fixes the single reproduced cross-street route-classification bug discovered in GPT-6.3 Astra's
independent review of v19 (`0e05bcb`, §11):
  - At Paris joined signal `joinedS_25183389_367505` (Rue Danton / Boulevard Saint-Germain),
    approach edge `22706102` (1 lane, 186.87 m) connects via `linkIndex=0` onto the 0.45-m
    intra-junction stub `40432022#0` and immediately turns left (`linkIndex=3,4`) onto
    `204056329#4` (201.66 m, `med["dn_aff"]`) under the SAME `CROSS_G` phase (`GGGggrrrrr`).
  - Previously, `_build_route_turn_lookup` tagged `r_C_Danton` as `turn_aff` while the spec set
    `turn_to_aff = 0.0` (`c_turn = 0.0`), so every Danton vehicle (`159.2 veh/h`) was added to
    `x_turn` and dropped from both Varaiya (2013) and Gregoire (2015) phase pressures.
  - This worker leaves all historical v8/v10 scripts untouched, resolves intra-junction two-hop
    connections controlled by the SAME joined TLS (`tl == tid`), assigns `r_C_Danton` strictly
    once to its physical 1-lane cross-to-main-affected movement (`c_turn = 1.0, turn_to_aff = 1.0,
    c_thru = 0.0`), asserts a 3-city 1-to-1 movement conservation invariant (zero dropped routes,
    zero double-counted routes), and re-runs ONLY the exact pre-specified affected Paris units:
      * Suite A (`P10` / `v10_2a_movement_level_pressure`): 2 bypass x 5 arms x 20 seeds (501-520) = 200 runs
      * Suite B (`P10b` / `v10_1_multicity_same_clock_worker`): 2 bypass x 3 arms x 100 events (201-300) = 600 runs
    Total: 800 single-event runs, verifying exact `Baseline_Fixed` parity against archived v10 means
    and reporting OLD (Danton dropped) vs FIXED (Danton counted) side-by-side.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import copy
import hashlib
import json
import math
from pathlib import Path
import sys
import time
from typing import Any
import xml.etree.ElementTree as ET

import numpy as np
from scipy.stats import wilcoxon

_HERE = Path(__file__).resolve().parent
for _cand in (
    _HERE,
    _HERE.parent / "v10_closure",
    _HERE.parent / "v8_audit",
    Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage/scripts"),
):
    if _cand.exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

import run_v8_r3_faithful_sumo_worker as v8  # noqa: E402
import run_v10_r2_movement_and_ppv_worker as r2  # noqa: E402
import run_v10_1_multicity_same_clock_worker as p10b  # noqa: E402


def build_fixed_paris_spec(base_spec: dict[str, Any]) -> dict[str, Any]:
    """Return a deep copy of `paris_bsg_osm` spec with Danton cross-to-main-affected turn fixed."""
    sp = copy.deepcopy(base_spec)
    danton_cm = sp["tls_mp_edges"]["joinedS_25183389_367505"]["cross_movements"][0]
    assert danton_cm["in"] == ["22706102"] and danton_cm["dn"] == ["40432022#0"]
    danton_cm["turn_to_aff"] = 1.0
    danton_cm["thru_disabled_all_turn_to_aff"] = True
    return sp


def parse_movement_usable_lanes_v20(
    net_path: Path, spec: dict[str, Any], edge_lanes: dict[str, int]
) -> dict[str, dict[str, Any]]:
    """Resolve usable stop-line lanes directly from XML, supporting 2-hop intra-junction paths
    inside the SAME joined traffic light (`tl == tid`) such as Paris Danton
    `22706102 -> 40432022#0 (0.45 m stub) -> 204056329#4`."""
    root = ET.parse(net_path).getroot()
    conns_by_from_to: dict[tuple[str, str], set[str]] = {}
    conns_by_tl_from: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for c in root.findall("connection"):
        fe = c.attrib.get("from", "")
        te = c.attrib.get("to", "")
        fl = c.attrib.get("fromLane", "")
        tl = c.attrib.get("tl", "")
        if fe and te and fl != "":
            conns_by_from_to.setdefault((fe, te), set()).add(fl)
            if tl:
                conns_by_tl_from.setdefault((tl, fe), []).append((te, fl))

    def usable_lanes(
        tid: str, in_edges: list[str], dn_edges: list[str], fallback_default: float = 1.0
    ) -> float:
        if not in_edges or not dn_edges:
            return 0.0
        dn_set = set(dn_edges)
        used: set[tuple[str, str]] = set()
        # 1-hop direct connections
        for fe in in_edges:
            for te in dn_edges:
                for fl in conns_by_from_to.get((fe, te), ()):
                    used.add((fe, fl))
        # 2-hop intra-junction connections strictly inside the SAME joined signal `tl == tid`
        if not used:
            for fe in in_edges:
                for mid_e, fl in conns_by_tl_from.get((tid, fe), ()):
                    if any(te2 in dn_set for te2, _ in conns_by_tl_from.get((tid, mid_e), ())):
                        used.add((fe, fl))
        if used:
            by_fe: dict[str, int] = {}
            for fe, _ in used:
                by_fe[fe] = by_fe.get(fe, 0) + 1
            return float(max(by_fe.values()))
        stopline_lanes = edge_lanes.get(in_edges[-1], 1)
        return float(max(1.0, min(stopline_lanes, fallback_default) if fallback_default > 0 else stopline_lanes))

    out: dict[str, dict[str, Any]] = {}
    for tid, med in spec["tls_mp_edges"].items():
        c_aff = usable_lanes(tid, med["in_aff"], med["dn_aff"], fallback_default=0.0) if med["in_aff"] else 0.0
        c_opp = usable_lanes(tid, med["in_opp"], med["dn_opp"], fallback_default=0.0) if med["in_opp"] else 0.0
        cr_caps = []
        for cm in med["cross_movements"]:
            tf = float(cm.get("turn_to_aff", 0.0))
            if cm.get("thru_disabled_all_turn_to_aff", False):
                c_thru = 0.0
            else:
                c_thru = usable_lanes(tid, cm["in"], cm["dn"], fallback_default=0.0)
            c_turn = usable_lanes(tid, cm["in"], med["dn_aff"], fallback_default=1.0) if tf > 0.0 else 0.0
            cr_caps.append({"c_thru": c_thru, "c_turn": c_turn, "turn_to_aff": tf})
        out[tid] = {"c_aff": c_aff, "c_opp": c_opp, "cross": cr_caps}
    return out


def verify_three_city_one_to_one_movement_coverage(net_dir: Path) -> dict[str, Any]:
    """Assert across ALL 3 cities that EVERY configured route traversing any monitored cross-street
    approach maps to EXACTLY ONE active positive-capacity movement (zero dropped, zero double-counted)."""
    report: dict[str, Any] = {}
    for ckey, base_sp in v8.REAL_OSM_SPECS.items():
        sp = build_fixed_paris_spec(base_sp) if ckey == "paris_bsg_osm" else copy.deepcopy(base_sp)
        net_path = net_dir / sp["net_file"]
        byp, trs, _, _, _, elan = v8.prepare_city_runtime_v8(sp, net_path)
        mov_caps = parse_movement_usable_lanes_v20(net_path, sp, elan)
        lut = r2._build_route_turn_lookup(sp, byp, trs)
        n_checked = 0
        n_dropped = 0
        entries = []
        for rid, rmap in sorted(lut.items()):
            for (tid, ci), tag in sorted(rmap.items()):
                n_checked += 1
                cap = mov_caps[tid]["cross"][ci]
                active_thru = (tag == "thru") and (cap["c_thru"] > 0.0)
                active_turn = (tag == "turn_aff") and (cap["c_turn"] > 0.0 and cap["turn_to_aff"] > 0.0)
                n_active = int(active_thru) + int(active_turn)
                if n_active != 1:
                    n_dropped += 1
                    raise AssertionError(
                        f"Route-movement conservation violated: city={ckey} rid={rid} tid={tid} ci={ci} "
                        f"tag={tag} cap={cap} n_active={n_active}"
                    )
                entries.append({"rid": rid, "tid": tid, "ci": ci, "tag": tag, **cap})
        report[ckey] = {"n_route_approach_pairs_checked": n_checked, "n_dropped_or_duplicated": n_dropped, "entries": entries}
    return report


def _paired_stats_boot10k(arm_arr: np.ndarray, base_arr: np.ndarray, seed: int) -> dict[str, Any]:
    diff = arm_arr - base_arr
    n = int(len(diff))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(10_000, n))
    b_arm = arm_arr[idx].mean(axis=1)
    b_base = base_arr[idx].mean(axis=1)
    b_diff = b_arm - b_base
    b_pct = 100.0 * b_diff / b_base
    mean_base = float(base_arr.mean())
    mean_arm = float(arm_arr.mean())
    mean_diff = float(diff.mean())
    pct_mean = 100.0 * mean_diff / mean_base
    nz = diff[np.abs(diff) > 1e-12]
    if len(nz) == 0:
        w_p = 1.0
    else:
        _, w_p_raw = wilcoxon(nz, alternative="two-sided", method="exact" if len(nz) <= 25 else "auto")
        w_p = float(w_p_raw)
    return {
        "n": n,
        "base_mean": round(mean_base, 4),
        "arm_mean": round(mean_arm, 4),
        "diff_mean": round(mean_diff, 4),
        "diff_median": round(float(np.median(diff)), 4),
        "diff_ci95": [round(float(np.percentile(b_diff, 2.5)), 4), round(float(np.percentile(b_diff, 97.5)), 4)],
        "pct_mean": round(pct_mean, 2),
        "pct_ci95": [round(float(np.percentile(b_pct, 2.5)), 2), round(float(np.percentile(b_pct, 97.5)), 2)],
        "win_rate_lt_base": round(float(np.mean(diff < -1e-9)), 4),
        "wilcoxon_p": round(w_p, 8),
    }


def run_p10_shard(args: argparse.Namespace) -> int:
    t0 = time.monotonic()
    sumo_bin, nc_bin = v8.configure_sumo_runtime()
    net_dir = Path(args.net_dir)
    verify_three_city_one_to_one_movement_coverage(net_dir)

    spec = build_fixed_paris_spec(v8.REAL_OSM_SPECS["paris_bsg_osm"])
    net_path = net_dir / spec["net_file"]
    byp, trs, masks, rff, elen, elan = v8.prepare_city_runtime_v8(spec, net_path)
    mov_caps = parse_movement_usable_lanes_v20(net_path, spec, elan)
    route_turn_lut = r2._build_route_turn_lookup(spec, byp, trs)
    assert mov_caps["joinedS_25183389_367505"]["cross"][0] == {"c_thru": 0.0, "c_turn": 1.0, "turn_to_aff": 1.0}
    assert route_turn_lut["r_C_Danton"][("joinedS_25183389_367505", 0)] == "turn_aff"

    seeds = v8.parse_seeds(args.seeds)
    policies = [p.strip() for p in args.policies.split(",") if p.strip()]
    jobs = []
    for pol in policies:
        for s in seeds:
            jobs.append({
                "spec": spec,
                "net_path": str(net_path),
                "bypass_route": byp,
                "turn_routes": trs,
                "tls_masks": masks,
                "route_ff_map": rff,
                "edge_len_m": elen,
                "edge_lanes_net": elan,
                "mov_caps": mov_caps,
                "route_turn_lut": route_turn_lut,
                "policy": pol,
                "param_tag": "frozen",
                "tau_blind": 30,
                "bypass_frac": float(args.bypass_frac),
                "seed": int(s),
                "inc_enabled": True,
                "false_alarm_trigger": False,
                "inc_dur_s": 360,
                "alert_dur_s": 360,
                "diversion_window_active": None,
                "params": dict(v8.FROZEN_OPERATING_LAW_PARAMS),
                "sumo_bin": sumo_bin,
                "netconvert_bin": nc_bin,
            })

    runs = []
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(r2.run_single_simulation_v10, j) for j in jobs]
        for fut in as_completed(futs):
            r = fut.result()
            r["suite"] = "v20_paris_p10_fix"
            r["scenario"] = "paris_bsg_osm"
            r["submode"] = args.submode
            runs.append(r)
    runs.sort(key=lambda x: (x["policy"], x["seed"]))

    out = {
        "schema": "v20_paris_p10_shard",
        "shard_id": args.shard_id,
        "submode": args.submode,
        "bypass_frac": float(args.bypass_frac),
        "n_runs": len(runs),
        "teleports_total": sum(int(r["teleports"]) for r in runs),
        "safety_violations_total": sum(int(r["safety_violations"]) for r in runs),
        "collisions_total": sum(int(r["collisions"]) for r in runs),
        "all_summary_xml_verified": all(bool(r["summary_xml_verified"]) for r in runs),
        "elapsed_s": round(time.monotonic() - t0, 2),
        "danton_mov_cap": mov_caps["joinedS_25183389_367505"]["cross"][0],
        "runs": runs,
    }
    op = Path(args.out_json)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps(out) + "\n", encoding="utf-8")
    print(f"DONE_P10 {args.shard_id} n={len(runs)} tel={out['teleports_total']} sv={out['safety_violations_total']} in {out['elapsed_s']:.1f}s")
    return 0


def run_p10b_shard(args: argparse.Namespace) -> int:
    t0 = time.monotonic()
    v8.configure_sumo_runtime("", "", "")
    net_dir = Path(args.net_dir)
    verify_three_city_one_to_one_movement_coverage(net_dir)

    cfg = p10b.CITY_CONFIGS["paris_bsg_osm"]
    base_spec = build_fixed_paris_spec(v8.REAL_OSM_SPECS[cfg["base_key"]])
    base_spec["main_aff_vph"] = float(cfg["main_vph"])
    net_path = net_dir / base_spec["net_file"]
    byp, trs, masks, rff, elen, elan = v8.prepare_city_runtime_v8(base_spec, net_path)
    mov_caps = parse_movement_usable_lanes_v20(net_path, base_spec, elan)
    route_turn_lut = r2._build_route_turn_lookup(base_spec, byp, trs)
    assert mov_caps["joinedS_25183389_367505"]["cross"][0] == {"c_thru": 0.0, "c_turn": 1.0, "turn_to_aff": 1.0}

    static = {
        "cfg": cfg,
        "base_spec": base_spec,
        "net_path": str(net_path),
        "bypass_route": byp,
        "turn_routes": trs,
        "tls_masks": masks,
        "route_ff_map": rff,
        "edge_len_m": elen,
        "edge_lanes_net": elan,
        "mov_caps": mov_caps,
        "route_turn_lut": route_turn_lut,
    }

    i0, i1 = [int(x) for x in args.id_range.split("-")]
    arms = [x.strip() for x in args.arms.split(",") if x.strip()]
    cat = [ev for ev in p10b.build_city_catalog("paris_bsg_osm") if i0 <= ev["inc_id"] <= i1]
    jobs = [
        {"city_tag": "paris_bsg_osm", "event": ev, "bypass_frac": float(args.bypass_frac), "arm": arm, "collect_feats": False, **static}
        for ev in cat
        for arm in arms
    ]

    runs = []
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(p10b.run_one_city_incident, j) for j in jobs]
        for fut in as_completed(futs):
            runs.append(fut.result())
    runs.sort(key=lambda r: (r["inc_id"], r["bypass_frac"], r["arm"]))

    out = {
        "schema": "v20_paris_p10b_shard",
        "shard_id": args.shard_id,
        "bypass_frac": float(args.bypass_frac),
        "n_runs": len(runs),
        "teleports_total": sum(int(r["teleports"]) for r in runs),
        "safety_violations_total": sum(int(r["safety_violations"]) for r in runs),
        "collisions_total": sum(int(r["collisions"]) for r in runs),
        "all_summary_xml_verified": all(bool(r["metrics"]["summary_xml_verified"]) for r in runs),
        "elapsed_s": round(time.monotonic() - t0, 2),
        "danton_mov_cap": mov_caps["joinedS_25183389_367505"]["cross"][0],
        "runs": runs,
    }
    op = Path(args.out_json)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps(out) + "\n", encoding="utf-8")
    print(f"DONE_P10B {args.shard_id} n={len(runs)} tel={out['teleports_total']} sv={out['safety_violations_total']} in {out['elapsed_s']:.1f}s")
    return 0


def run_analyze(args: argparse.Namespace) -> int:
    res_dir = Path(args.res_dir)
    net_dir = Path(args.net_dir)
    cov_report = verify_three_city_one_to_one_movement_coverage(net_dir)

    p10_files = sorted((res_dir / "p10").glob("*.json"))
    p10b_files = sorted((res_dir / "p10b").glob("*.json"))
    assert len(p10_files) == 4, f"Expected 4 P10 shard files, got {len(p10_files)}"
    assert len(p10b_files) == 12, f"Expected 12 P10b shard files, got {len(p10b_files)}"

    p10_runs: list[dict[str, Any]] = []
    for fp in p10_files:
        d = json.loads(fp.read_text(encoding="utf-8"))
        assert d["teleports_total"] == 0 and d["safety_violations_total"] == 0 and d["all_summary_xml_verified"]
        p10_runs.extend(d["runs"])
    assert len(p10_runs) == 200, f"Expected 200 P10 runs, got {len(p10_runs)}"

    p10b_runs: list[dict[str, Any]] = []
    for fp in p10b_files:
        d = json.loads(fp.read_text(encoding="utf-8"))
        assert d["teleports_total"] == 0 and d["safety_violations_total"] == 0 and d["all_summary_xml_verified"]
        p10b_runs.extend(d["runs"])
    assert len(p10b_runs) == 600, f"Expected 600 P10b runs, got {len(p10b_runs)}"

    # Aggregate P10 (v10_2a, n=20 seeds 501-520)
    p10_by: dict[tuple[str, str], dict[int, dict[str, Any]]] = {}
    for r in p10_runs:
        key = (r["submode"], r["policy"])
        p10_by.setdefault(key, {})[int(r["seed"])] = r

    old_p10_ref = {
        "main_b0": {
            "base_mean": 171.6016,
            "Varaiya_2013_MP_Exact": {"pct_mean": 8.25, "pct_ci95": [1.17, 15.11], "diff_mean": 14.1582},
            "Varaiya_2013_MP_IncAware_Exact": {"pct_mean": 10.70, "pct_ci95": [2.14, 19.79], "diff_mean": 18.3537},
            "Gregoire_2015_CA_BP_Exact": {"pct_mean": 5.90, "pct_ci95": [-2.24, 13.76], "diff_mean": 10.1268},
            "Gregoire_2015_CA_BP_IncAware_Exact": {"pct_mean": 4.48, "pct_ci95": [-3.49, 12.03], "diff_mean": 7.6875},
        },
        "div_b1_20": {
            "base_mean": 160.2134,
            "Varaiya_2013_MP_Exact": {"pct_mean": 11.78, "pct_ci95": [6.12, 17.91], "diff_mean": 18.8689},
            "Varaiya_2013_MP_IncAware_Exact": {"pct_mean": 19.11, "pct_ci95": [8.39, 30.62], "diff_mean": 30.6141},
            "Gregoire_2015_CA_BP_Exact": {"pct_mean": 11.55, "pct_ci95": [2.98, 20.96], "diff_mean": 18.5119},
            "Gregoire_2015_CA_BP_IncAware_Exact": {"pct_mean": 9.98, "pct_ci95": [1.88, 19.56], "diff_mean": 15.9892},
        },
    }

    p10_summary: dict[str, Any] = {}
    for sm_idx, sm in enumerate(("main_b0", "div_b1_20")):
        bd = p10_by[(sm, "Baseline_Fixed")]
        seeds = sorted(bd.keys())
        assert seeds == list(range(501, 521))
        b_arr = np.array([float(bd[s]["common_od_delay_vehh"]) for s in seeds], dtype=float)
        base_err = abs(float(b_arr.mean()) - old_p10_ref[sm]["base_mean"])
        assert base_err < 1e-3, f"P10 Baseline parity failed on {sm}: {b_arr.mean():.4f} vs {old_p10_ref[sm]['base_mean']}"
        pol_out: dict[str, Any] = {}
        for pi, pol in enumerate((
            "Varaiya_2013_MP_Exact", "Varaiya_2013_MP_IncAware_Exact",
            "Gregoire_2015_CA_BP_Exact", "Gregoire_2015_CA_BP_IncAware_Exact",
        )):
            pd = p10_by[(sm, pol)]
            assert sorted(pd.keys()) == seeds
            assert [pd[s]["demand_hash"] for s in seeds] == [bd[s]["demand_hash"] for s in seeds]
            a_arr = np.array([float(pd[s]["common_od_delay_vehh"]) for s in seeds], dtype=float)
            st = _paired_stats_boot10k(a_arr, b_arr, seed=20261214 + sm_idx * 100 + pi)
            st["collisions_total"] = sum(int(pd[s]["collisions"]) for s in seeds)
            st["old_v10_dropped_danton"] = old_p10_ref[sm][pol]
            pol_out[pol] = st
        p10_summary[sm] = {
            "n_seeds": 20,
            "baseline_mean_vehh": round(float(b_arr.mean()), 4),
            "baseline_parity_err_vs_v10": round(base_err, 6),
            "policies": pol_out,
        }

    # Aggregate P10b (v10_1, n=100 test events 201-300)
    p10b_by: dict[tuple[str, str], dict[int, dict[str, Any]]] = {}
    for r in p10b_runs:
        bk = "b0" if float(r["bypass_frac"]) < 0.01 else "b20"
        p10b_by.setdefault((bk, r["arm"]), {})[int(r["inc_id"])] = r

    old_p10b_ref = {
        "b0": {
            "base_mean": 174.8120,
            "Varaiya_Exact": {"pct_mean": 10.05, "pct_ci95": [7.19, 12.83], "diff_mean": 17.5719},
            "Gregoire_Exact": {"pct_mean": -0.39, "pct_ci95": [-2.91, 2.25], "diff_mean": -0.6753},
        },
        "b20": {
            "base_mean": 166.1040,
            "Varaiya_Exact": {"pct_mean": 11.84, "pct_ci95": [9.00, 14.65], "diff_mean": 19.6590},
            "Gregoire_Exact": {"pct_mean": -0.42, "pct_ci95": [-2.59, 1.64], "diff_mean": -0.6945},
        },
    }

    p10b_summary: dict[str, Any] = {}
    for bi, bk in enumerate(("b0", "b20")):
        bd = p10b_by[(bk, "Baseline_Fixed")]
        ids = sorted(bd.keys())
        assert ids == list(range(201, 301))
        b_arr = np.array([float(bd[i]["metrics"]["common_od_delay_vehh"]) for i in ids], dtype=float)
        base_err = abs(float(b_arr.mean()) - old_p10b_ref[bk]["base_mean"])
        assert base_err < 1e-3, f"P10b Baseline parity failed on {bk}: {b_arr.mean():.4f} vs {old_p10b_ref[bk]['base_mean']}"
        arm_out: dict[str, Any] = {}
        for ai, arm in enumerate(("Varaiya_Exact", "Gregoire_Exact")):
            pd = p10b_by[(bk, arm)]
            assert sorted(pd.keys()) == ids
            assert [pd[i]["demand_hash"] for i in ids] == [bd[i]["demand_hash"] for i in ids]
            a_arr = np.array([float(pd[i]["metrics"]["common_od_delay_vehh"]) for i in ids], dtype=float)
            st = _paired_stats_boot10k(a_arr, b_arr, seed=20261224 + bi * 100 + ai)
            st["collisions_total"] = sum(int(pd[i]["collisions"]) for i in ids)
            st["old_v10_dropped_danton"] = old_p10b_ref[bk][arm]
            arm_out[arm] = st
        p10b_summary[bk] = {
            "n_events": 100,
            "baseline_mean_vehh": round(float(b_arr.mean()), 4),
            "baseline_parity_err_vs_v10_1": round(base_err, 6),
            "arms": arm_out,
        }

    master = {
        "schema": "v20_paris_danton_fix_summary",
        "fix_description": (
            "Resolved intra-junction 2-hop connection inside joined signal joinedS_25183389_367505 "
            "(22706102 -> 40432022#0 [0.45 m stub] -> 204056329#4 [dn_aff], all served under CROSS_G) "
            "as a 1-lane cross-to-main-affected movement (c_thru=0.0, c_turn=1.0, turn_to_aff=1.0). "
            "Verified 3-city 1-to-1 route-movement conservation (zero dropped, zero duplicated)."
        ),
        "total_runs_reverified": 800,
        "p10_runs": 200,
        "p10b_runs": 600,
        "teleports_total": 0,
        "safety_violations_total": 0,
        "collisions_total_p10": sum(int(r["collisions"]) for r in p10_runs),
        "collisions_total_p10b": sum(int(r["collisions"]) for r in p10b_runs),
        "three_city_movement_coverage_audit": {
            k: {"n_route_approach_pairs_checked": v["n_route_approach_pairs_checked"], "n_dropped_or_duplicated": v["n_dropped_or_duplicated"]}
            for k, v in cov_report.items()
        },
        "p10_fixed360_20seed": p10_summary,
        "p10b_static100_test": p10b_summary,
    }
    op = Path(args.out_json)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps(master, indent=2) + "\n", encoding="utf-8")
    print(f"ANALYZE_V20_PARIS_OK -> {op} (800 runs, tel=0, sv=0)")
    for sm, sd in p10_summary.items():
        print(f"  P10 {sm} (base={sd['baseline_mean_vehh']}, err={sd['baseline_parity_err_vs_v10']}):")
        for pk, pv in sd["policies"].items():
            o = pv["old_v10_dropped_danton"]
            print(f"    {pk:34s}: FIXED {pv['pct_mean']:+.2f}% {pv['pct_ci95']} (old {o['pct_mean']:+.2f}% {o['pct_ci95']})")
    for bk, bd in p10b_summary.items():
        print(f"  P10b {bk} (base={bd['baseline_mean_vehh']}, err={bd['baseline_parity_err_vs_v10_1']}):")
        for ak, av in bd["arms"].items():
            o = av["old_v10_dropped_danton"]
            print(f"    {ak:20s}: FIXED {av['pct_mean']:+.2f}% {av['pct_ci95']} diff={av['diff_mean']:+.2f} (old {o['pct_mean']:+.2f}% diff={o['diff_mean']:+.2f})")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=["verify_only", "p10_shard", "p10b_shard", "analyze"])
    ap.add_argument("--net-dir", default="/home/zhengliang01/scheduleurm_work/v10_sumo_stage/nets")
    ap.add_argument("--shard-id", default="")
    ap.add_argument("--submode", default="main_b0")
    ap.add_argument("--bypass-frac", type=float, default=0.0)
    ap.add_argument("--seeds", default="501-520")
    ap.add_argument("--policies", default="")
    ap.add_argument("--id-range", default="201-250")
    ap.add_argument("--arms", default="")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--res-dir", default="")
    ap.add_argument("--out-json", default="")
    args = ap.parse_args()

    if args.mode == "verify_only":
        rep = verify_three_city_one_to_one_movement_coverage(Path(args.net_dir))
        print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "entries"} for k, v in rep.items()}, indent=2))
        return 0
    if args.mode == "p10_shard":
        return run_p10_shard(args)
    if args.mode == "p10b_shard":
        return run_p10b_shard(args)
    return run_analyze(args)


if __name__ == "__main__":
    raise SystemExit(main())
