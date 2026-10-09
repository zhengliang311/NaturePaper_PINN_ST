#!/usr/bin/env python3
"""Independent scalar Euler equations, ordering, L1 contraction and residual bound.

No density-update kernel, constructor, CTM runner or neural module is imported.
At nonsmooth density/active-flux ties, ordered differences replace a classical
Jacobian; arbitrary incompatible min-subgradients are not treated as Jacobians.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import platform
from time import monotonic

from analyze_t1_two_signal_finite_measurement import environment


def require(condition, name):
    if not condition:
        raise ValueError(name)


def scalar_equations(state, widths, dt, gates, fraction, p, source_fraction, sink_fraction):
    v, w, jam = (p[name] for name in ("free_flow_speed", "congestion_wave_speed", "jam_density"))
    if v <= w:
        critical, capacity = jam / (1+v/w), v * (jam / (1+v/w))
    else:
        critical, capacity = jam * ((w/v)/(1+w/v)), w * (jam/(1+w/v))
    demand = [min(v*r, capacity) for r in state]
    supply = [min(w*(jam-r), capacity) for r in state]
    permission = [capacity*gates[0], capacity*gates[1], capacity*fraction]
    flux = [min(source_fraction*capacity, supply[0])]
    flux += [min(demand[i], supply[i+1], permission[i]) for i in range(3)]
    flux += [min(demand[-1], sink_fraction*capacity)]
    updated = [state[i] + dt*(flux[i]-flux[i+1])/widths[i] for i in range(4)]
    cfl = [max(v,w)*dt/dx for dx in widths]
    mass_residual = math.fsum(widths[i]*(updated[i]-state[i]) for i in range(4)) - dt*(flux[0]-flux[-1])
    return {"densities": updated, "shared_fluxes": flux, "cell_cfl": cfl,
            "mass_balance_residual_veh": mass_residual}, (demand, supply, permission, critical, capacity)


def regular_jacobian(state, widths, dt, gates, fraction, p, source_fraction, sink_fraction):
    _, values = scalar_equations(state, widths, dt, gates, fraction, p, source_fraction, sink_fraction)
    demand, supply, permission, critical, capacity = values
    if any(r == critical for r in state):
        return None
    v, w = p["free_flow_speed"], p["congestion_wave_speed"]
    derivatives = [[0.]*4 for _ in range(5)]
    candidates = [[(source_fraction*capacity, [0.]*4),
                   (supply[0], [-w if state[0]>critical else 0.,0.,0.,0.])]]
    for i in range(3):
        left, right = [0.]*4, [0.]*4
        left[i], right[i+1] = v if state[i]<critical else 0., -w if state[i+1]>critical else 0.
        candidates.append([(demand[i], left), (supply[i+1], right), (permission[i], [0.]*4)])
    candidates.append([(demand[-1], [0.,0.,0.,v if state[-1]<critical else 0.]),
                       (sink_fraction*capacity, [0.]*4)])
    for i, choices in enumerate(candidates):
        least = min(value for value, _ in choices)
        active = [gradient for value, gradient in choices if value == least]
        if any(gradient != active[0] for gradient in active):
            return None
        derivatives[i] = active[0]
    return [[float(i==j) + dt/widths[i]*(derivatives[i][j]-derivatives[i+1][j])
             for j in range(4)] for i in range(4)]


def verify_row(row, pair, gates, capacity, dt, config):
    p, tol = config["fundamental_diagram"], config["comparison"]
    widths, alpha = config["control_volume_widths_m"], config["field_next_mixing_fraction"]
    ft, rt, mt, lt, jt = (tol[name] for name in ("absolute_flux_tolerance",
        "absolute_density_tolerance", "absolute_mass_tolerance_veh",
        "absolute_l1_tolerance_veh", "absolute_jacobian_tolerance"))
    norm = lambda values: math.fsum(dx*abs(value) for dx, value in zip(widths, values))
    def close(name, actual, expected, tolerance):
        require(isinstance(actual, (int,float)) and not isinstance(actual,bool)
                and math.isfinite(actual) and abs(actual-expected)<=tolerance, name + " differs")
    require(row["pair_id"] == pair["pair_id"] and row["time_step_s"] == dt
            and row["signal_gates"] == gates and row["point_capacity_fraction"] == capacity,
            "fixed pair/gate/dt differs")
    a, b = pair["first"], pair["second"]
    inputs = {"first": a, "second": b,
              "lower": [min(x,y) for x,y in zip(a,b)], "upper": [max(x,y) for x,y in zip(a,b)]}
    updates, jac_count, max_mass = {}, 0, 0.
    for key, state in inputs.items():
        require(row["inputs"][key] == state, key + " input differs")
        expected, details = scalar_equations(state, widths, dt, gates, capacity, p,
            config["source_demand_capacity_fraction"], config["sink_supply_capacity_fraction"])
        recorded = row["steps"][key]
        for name, tolerance in (("densities",rt), ("shared_fluxes",ft), ("cell_cfl",jt)):
            require(len(recorded[name]) == len(expected[name]), key + "." + name + " length")
            for i, (actual, value) in enumerate(zip(recorded[name],expected[name])):
                close(key+"."+name+str(i), actual, value, tolerance)
        close(key+".mass_balance_residual_veh", recorded["mass_balance_residual_veh"], expected["mass_balance_residual_veh"],mt)
        require(abs(expected["mass_balance_residual_veh"])<=mt, "shared-flow mass balance failed")
        require(max(expected["cell_cfl"])<=1., "CFL failed")
        require(all(-rt<=value<=p["jam_density"]+rt for value in expected["densities"]), "invariant domain failed")
        permission = [config["source_demand_capacity_fraction"]*details[-1],
                      details[2][0],details[2][1],details[2][2],config["sink_supply_capacity_fraction"]*details[-1]]
        require(all(0<=flow<=cap for flow,cap in zip(expected["shared_fluxes"],permission)), "flux permission failed")
        max_mass = max(max_mass,abs(expected["mass_balance_residual_veh"]))
        updates[key] = expected["densities"]
        jac = regular_jacobian(state,widths,dt,gates,capacity,p,
            config["source_demand_capacity_fraction"],config["sink_supply_capacity_fraction"])
        if jac is not None:
            jac_count += 1
            require(min(value for line in jac for value in line)>=-jt, "regular Jacobian monotonicity failed")
            require(all(math.fsum(widths[i]*jac[i][j] for i in range(4))<=widths[j]+jt
                        for j in range(4)), "weighted Jacobian column contraction failed")
    require(all(updates["lower"][i]<=updates[key][i]+rt and updates[key][i]<=updates["upper"][i]+rt
                for key in ("first","second") for i in range(4)), "ordered envelope monotonicity failed")
    ordered_before = math.fsum(widths[i]*(inputs["upper"][i]-inputs["lower"][i]) for i in range(4))
    ordered_after = math.fsum(widths[i]*(updates["upper"][i]-updates["lower"][i]) for i in range(4))
    require(ordered_after<=ordered_before+lt, "ordered mass contraction failed")
    before = norm([x-y for x,y in zip(a,b)])
    after = norm([x-y for x,y in zip(updates["first"],updates["second"])])
    require(after<=before+lt and after<=ordered_after+lt, "signed-pair L1 nonexpansiveness failed")
    field_next = [(1-alpha)*x+alpha*y for x,y in zip(updates["first"],b)]
    residual = [x-y for x,y in zip(field_next,updates["first"])]
    for name, expected in (("field_next",field_next),("field_discrete_residual",residual)):
        require(len(row[name])==4, name+" length")
        for i,(actual,value) in enumerate(zip(row[name],expected)):
            close(name+str(i),actual,value,rt)
    rnorm = norm(residual)
    field_error = norm([x-y for x,y in zip(field_next,updates["second"])])
    upper_bound = before+rnorm
    for name, expected in (("weighted_l1_before_veh",before),("weighted_l1_after_veh",after),
                          ("weighted_residual_norm_veh",rnorm),("field_error_next_veh",field_error),
                          ("field_error_upper_bound_veh",upper_bound)):
        close(name,row[name],expected,lt)
    require(field_error<=upper_bound+lt, "discrete field residual-error bound failed")
    return {"pair_id":pair["pair_id"],"time_step_s":dt,"signal_gates":gates,
            "point_capacity_fraction":capacity,"all_checks_passed":True,
            "regular_jacobian_count":jac_count,"nondifferentiable_update_count":4-jac_count,
            "maximum_mass_balance_residual_veh":max_mass,
            "weighted_l1_change_veh":after-before,
            "ordered_mass_change_veh":ordered_after-ordered_before,
            "field_error_minus_upper_bound_veh":field_error-upper_bound}


def run(args):
    if platform.system()!="Linux" or os.environ.get("T1_REFERENCE_ALLOCATION_ID")!=args.allocation_id:
        raise RuntimeError("finite-density independent readout requires current server allocation")
    import resource
    import signal
    args.output_dir.mkdir(parents=True,exist_ok=False)
    started, rows, error = monotonic(),[],None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
    def guard(_signum=None,_frame=None):
        if monotonic()-started>60 or peak()>512:
            signal.setitimer(signal.ITIMER_REAL,0)
            raise RuntimeError("finite-density independent60s/512MiB budget")
    signal.signal(signal.SIGALRM,guard)
    signal.setitimer(signal.ITIMER_REAL,.25,.25)
    with (args.output_dir/"run.log").open("x",encoding="utf-8",buffering=1) as log:
        try:
            config=json.loads(args.config.read_text(encoding="utf-8"))
            full=json.loads((args.construction_dir/"conservative-density-readout.json").read_text(encoding="utf-8"))
            small=json.loads((args.construction_dir/"conservative-density-summary.json").read_text(encoding="utf-8"))
            require(full["pair_gate_dt_count"]==small["pair_gate_dt_count"]==len(full["rows"])==144,"finite matrix incomplete")
            for record in (full,small):
                require(record["source_commit"]==args.source_commit and record["scope"]==config["scope"]
                        and record["environment"]["analysis_allocation_id"]==args.allocation_id
                        and record["all_requested_checks_passed"] is True and record["error"] is None
                        and record["elapsed_seconds"]<=60 and record["peak_rss_mib"]<=512,
                        "constructor source/allocation/completion or budget differs")
            for pair in config["density_pairs"]:
                for gates in config["signal_gate_pairs"]:
                    for cap in config["point_capacity_fractions"]:
                        for dt in config["time_steps_s"]:
                            guard()
                            rows.append(verify_row(full["rows"][len(rows)],pair,gates,cap,dt,config))
                            log.write(f"{datetime.now(timezone.utc).isoformat()} P{len(rows):03d} INDEPENDENT_PASS\n")
            guard()
        except Exception as exc:
            error={"type":type(exc).__name__,"message":str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL,0)
        complete=error is None and len(rows)==144
        summary={"scope":"T1_CONSERVATIVE_DENSITY_UPDATE_DEVELOPMENT_ONLY","source_commit":args.source_commit,
            "environment":environment(args.allocation_id),"all_requested_checks_passed":complete,
            "scientific_status":"CONSERVATIVE_DENSITY_INDEPENDENT_COMPLETE" if complete else "PARTIAL",
            "pair_gate_dt_count":len(rows),"regular_jacobian_count":sum(r["regular_jacobian_count"] for r in rows),
            "nondifferentiable_update_count":sum(r["nondifferentiable_update_count"] for r in rows),
            "maximum_mass_balance_residual_veh":max((r["maximum_mass_balance_residual_veh"] for r in rows),default=None),
            "maximum_weighted_l1_change_veh":max((r["weighted_l1_change_veh"] for r in rows),default=None),
            "maximum_ordered_mass_change_veh":max((r["ordered_mass_change_veh"] for r in rows),default=None),
            "maximum_field_error_minus_bound_veh":max((r["field_error_minus_upper_bound_veh"] for r in rows),default=None),
            "error":error,"elapsed_seconds":monotonic()-started,"peak_rss_mib":peak(),
            "full_traffic_trajectory_count":0,"neural_training_count":0,"new_reference_truth_count":0,
            "continuous_entropy_or_posterior_error_certified":False}
        for name,value in (("independent-readout.json",{**summary,"rows":rows}),("independent-summary.json",summary)):
            with (args.output_dir/name).open("x",encoding="utf-8") as stream:
                json.dump(value,stream,separators=(",",":"),allow_nan=False)
        log.write(f"{datetime.now(timezone.utc).isoformat()} {summary['scientific_status']}\n")
    print(json.dumps({"all_requested_checks_passed":complete,"pair_gate_dt_count":len(rows),"error":error}))
    return 0 if complete else 2


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("config","construction-dir","output-dir"):
        parser.add_argument("--"+name,type=Path,required=True)
    for name in ("source-commit","allocation-id"):
        parser.add_argument("--"+name,required=True)
    return run(parser.parse_args())


if __name__=="__main__":
    raise SystemExit(main())
