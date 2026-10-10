#!/usr/bin/env python3
"""Independent bounded readout of one known-supply neural density field.

No optimization objective or differentiable loss is imported. Completed
readout means the prescribed raw quantities were evaluated, not that any
physical error meets an invented tolerance.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from fractions import Fraction as Q
import json
import math
import os
from pathlib import Path
import platform
import sys
from time import monotonic

PROCESS_STARTED = monotonic()

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.neural_density_readout import (
    load_first_training_reference, interface_trace_readout,
    external_trace_readout, independent_entropy_integral,
)
from analyze_t1_two_signal_supply_loss_reference import AffineCurve, reference_count

FIELDS = ("A", "B", "C_UP", "C_DOWN")
NODES = ("SOURCE", "J1", "J2", "I_INTERNAL", "SINK")


def fixed_time_knots(base, stages, width_s):
    """Split at every declared phase, supply and uniform readout cut."""
    horizon, width = Q(base["horizon_seconds"]), Q(str(width_s))
    cuts = {Q(0), horizon}
    cuts.update(min(index * width, horizon) for index in range(1, math.ceil(horizon / width)))
    phase_edges = [Q(0)]
    for duration in base["signals"]["phase_durations_seconds"]:
        phase_edges.append(phase_edges[-1] + Q(duration))
    cycle = Q(base["signals"]["cycle_seconds"])
    for node in base["nodes"][:2]:
        offset = Q(node["offset_seconds"])
        for index in range(-1, math.ceil(horizon / cycle) + 1):
            cuts.update(offset + index * cycle + edge for edge in phase_edges)
    cuts.update(Q(stage[key]) for stage in stages for key in ("start_s", "end_s"))
    return np.array([float(t) for t in sorted(cuts) if 0 <= t <= horizon])


def interval_rule(knots, order):
    nodes, weights = np.polynomial.legendre.leggauss(order)
    half, middle = np.diff(knots) / 2., (knots[:-1] + knots[1:]) / 2.
    return middle[:, None] + half[:, None] * nodes, half[:, None] * weights


def cell_means(predict, field, times, edges, order):
    points, weights = interval_rule(edges, order)
    values = predict(field, np.asarray(times)[:, None, None], points[None, :, :])
    means = np.sum(values * weights[None, :, :], axis=-1) / np.diff(edges)[None, :]
    return means, float(np.min(values)), float(np.max(values))


def capacities_at(times, base, stages, fd):
    """Separate NumPy evaluation of known clocks and supplied capacity stages."""
    times = np.asarray(times, dtype=float)
    cycle = float(Q(base["signals"]["cycle_seconds"]))
    green = float(Q(base["signals"]["permitted_local_interval_seconds"][1]))
    demand = float(Q(base["source"]["demand_veh_per_s"]))
    columns = [np.full(times.shape, demand)]
    for node in base["nodes"][:2]:
        offset = float(Q(node["offset_seconds"]))
        columns.append(fd.capacity * (((times - offset) % cycle) < green))
    point = np.full(times.shape, np.nan)
    for stage in stages:
        a, b, fraction = (float(Q(stage[key])) for key in ("start_s", "end_s", "capacity_fraction"))
        point[(times >= a) & (times < b)] = fd.capacity * fraction
    if not np.all(np.isfinite(point)):
        raise ValueError("known supply does not cover independent quadrature times")
    columns.extend((point, np.full(times.shape, fd.capacity * float(Q(base["sink"]["supply_capacity_fraction"])))))
    return np.stack(columns, axis=-1)


def boundary_readout(predict, times, time_weights, lengths, base, stages, fd, check):
    """Original canonical Riemann selection, independently from training code."""
    faces = [(predict(name, times, 0.), predict(name, times, lengths[i])) for i, name in enumerate(FIELDS)]
    caps = capacities_at(times, base, stages, fd)
    flows, summaries = np.empty((*times.shape, 5)), {}
    for node_index, node_id in enumerate(NODES):
        check()
        defect_rows = []
        for index in np.ndindex(times.shape):
            if node_index == 0:
                row = external_trace_readout(fd, float(faces[0][0][index]), "SOURCE", float(caps[index][0]))
                defects = {"right_flux_residual_veh_per_s": row["flux_residual_veh_per_s"],
                           "right_germ_density_residual_veh_per_m": row["germ_density_residual_veh_per_m"]}
            elif node_index == 4:
                row = external_trace_readout(fd, float(faces[-1][1][index]), "SINK", float(caps[index][4]))
                defects = {"left_flux_residual_veh_per_s": row["flux_residual_veh_per_s"],
                           "left_germ_density_residual_veh_per_m": row["germ_density_residual_veh_per_m"]}
            else:
                row = interface_trace_readout(fd, float(faces[node_index - 1][1][index]),
                    float(faces[node_index][0][index]), float(caps[index][node_index]))
                defects = {key: value for key, value in row.items() if "residual" in key}
            flows[index + (node_index,)] = row["shared_flux_veh_per_s"]
            defect_rows.append(defects)
        summaries[node_id] = {"sample_count": len(defect_rows),
            "maximum_absolute_defects": {key: max(abs(row[key]) for row in defect_rows) for key in defect_rows[0]},
            "shared_flow_minimum_veh_per_s":float(np.min(flows[...,node_index])),
            "shared_flow_maximum_veh_per_s":float(np.max(flows[...,node_index])),
            "integrated_flow_veh": float(np.sum(time_weights * flows[..., node_index]))}
        physical_sides = {}
        for key in defect_rows[0]:
            if key.endswith("_flux_residual_veh_per_s"):
                side=key.removesuffix("_flux_residual_veh_per_s")
                physical = flows[...,node_index]+np.array([row[key] for row in defect_rows]).reshape(times.shape)
                physical_sides[side]={"minimum_veh_per_s":float(np.min(physical)),
                    "maximum_veh_per_s":float(np.max(physical)),
                    "integrated_flux_veh":float(np.sum(time_weights*physical))}
        summaries[node_id]["neural_physical_side_fluxes"]=physical_sides
    return flows, summaries


def statistics(values):
    values = np.asarray(values, dtype=float)
    return {"count": int(values.size), "minimum": float(np.min(values)),
            "maximum": float(np.max(values)), "maximum_absolute": float(np.max(np.abs(values))),
            "sum_absolute": float(np.sum(np.abs(values)))}


def analyze_case(predict, reference, base, settings, sections, check=lambda: None,
                 progress=lambda message: None):
    """Pure bounded arithmetic; artificial callers supply small finite fixtures."""
    horizon = float(Q(base["horizon_seconds"]))
    lengths = [float(Q(link["length_m"])) for link in base["computational_links"]]
    fd_rows = base["fundamental_diagram"]
    fd = TriangularFundamentalDiagram(*(float(Q(fd_rows[key])) for key in (
        "free_flow_speed_m_per_s", "backward_wave_speed_m_per_s", "jam_density_veh_per_m")))
    orders, stages = settings["quadrature_orders"], reference["capacity_stages"]
    curves = [AffineCurve(rows, Q(str(horizon))) for rows in reference["boundaries"]]
    snapshots = np.arange(0., horizon + .5 * settings["snapshot_spacing_s"], settings["snapshot_spacing_s"])
    edges = [np.arange(0., length + .5 * settings["cell_width_m"], settings["cell_width_m"]) for length in lengths]
    sections["snapshots"] = {}
    for i, name in enumerate(FIELDS):
        check()
        exact_rows = []
        for t in snapshots:
            counts = [reference_count(Q(str(x)), Q(str(t)), curves[i], curves[i+1],
                Q(str(lengths[i])), Q(fd_rows["free_flow_speed_m_per_s"]),
                Q(fd_rows["backward_wave_speed_m_per_s"]), Q(fd_rows["jam_density_veh_per_m"])) for x in edges[i]]
            exact_rows.append([float((a-b)/Q(str(width)))
                for a,b,width in zip(counts[:-1],counts[1:],np.diff(edges[i]))])
        exact = np.array(exact_rows)
        by_order, means = {}, {}
        for order in orders:
            values, low, high = cell_means(predict, name, snapshots, edges[i], order)
            initial_points, _initial_weights = interval_rule(edges[i], order)
            initial_maximum = float(np.max(predict(name, 0., initial_points)))
            means[order] = values
            errors = np.sum(np.abs(values - exact) * np.diff(edges[i]), axis=1)
            inventory = np.sum(values * np.diff(edges[i]), axis=1)
            exact_inventory = np.array([float(curves[i].value(Q(str(t))) - curves[i+1].value(Q(str(t)))) for t in snapshots])
            by_order[str(order)] = {"maximum_cellmean_l1_error_veh": float(np.max(errors)),
                "mean_snapshot_cellmean_l1_error_veh": float(np.mean(errors)),
                "final_cellmean_l1_error_veh": float(errors[-1]),
                "maximum_inventory_error_veh": float(np.max(np.abs(inventory - exact_inventory))),
                "sampled_density_minimum_veh_per_m": low, "sampled_density_maximum_veh_per_m": high,
                "sampled_initial_maximum_density_veh_per_m": initial_maximum}
        difference = means[orders[0]] - means[orders[1]]
        sections["snapshots"][name] = {"snapshot_count": len(snapshots), "cell_count": len(edges[i])-1,
            "quadrature": by_order,
            "maximum_quadrature_cellmean_difference_veh_per_m": float(np.max(np.abs(difference))),
            "maximum_quadrature_inventory_difference_veh": float(np.max(np.abs(np.sum(difference*np.diff(edges[i]), axis=1))))}
        progress("SNAPSHOTS " + name)

    knots = fixed_time_knots(base, stages, settings["mass_time_width_s"])
    mass_records, inventories, flow_cumulative = {}, {}, {}
    sections["interfaces"], sections["mass"] = {}, {}
    for order in orders:
        check()
        times, weights = interval_rule(knots, order)
        shared, interfaces = boundary_readout(predict, times, weights, lengths, base, stages, fd, check)
        flow_cumulative[order] = np.concatenate((np.zeros((1,5)), np.cumsum(np.sum(shared*weights[...,None], axis=1), axis=0)))
        sections["interfaces"][str(order)] = interfaces
        mass_records[order], inventories[order] = {}, []
        for i, name in enumerate(FIELDS):
            check()
            means, _low, _high = cell_means(predict, name, knots, edges[i], order)
            inventories[order].append(np.sum(means*np.diff(edges[i]), axis=1))
            face_density = predict(name, times[...,None], edges[i][None,None,:])
            flux = np.asarray(fd.flux(face_density)).copy()
            flux[...,0], flux[...,-1] = shared[...,i], shared[...,i+1]
            integral = np.sum(flux*weights[...,None], axis=1)
            residual = np.diff(means,axis=0)*np.diff(edges[i]) + np.diff(integral,axis=1)
            mass_records[order][name] = residual
            sections["mass"].setdefault(name,{})[str(order)] = statistics(residual)
            progress(f"MASS GL{order} {name}")
    for name in FIELDS:
        sections["mass"][name]["maximum_quadrature_difference_veh"] = float(np.max(np.abs(
            mass_records[orders[0]][name]-mass_records[orders[1]][name])))
    sections["ledger"] = {}
    attempted = horizon * float(Q(base["source"]["demand_veh_per_s"]))
    for order in orders:
        inventory = np.sum(np.array(inventories[order]), axis=0)
        cumulative = flow_cumulative[order]
        ledger = inventory-inventory[0]-cumulative[:,0]+cumulative[:,-1]
        sections["ledger"][str(order)] = {"maximum_inventory_balance_residual_veh": float(np.max(np.abs(ledger))),
            "initial_inventory_veh": float(inventory[0]), "final_inventory_veh": float(inventory[-1]),
            "source_admitted_veh": float(cumulative[-1,0]), "sink_discharged_veh": float(cumulative[-1,-1]),
            "attempted_demand_veh": attempted, "unadmitted_demand_veh": attempted-float(cumulative[-1,0]),
            "reference_unadmitted_demand_veh": attempted-float(curves[0].value(Q(str(horizon))))}

    sections["entropy"] = {}
    time_edges = np.arange(0., horizon+.5*settings["entropy_time_width_s"],settings["entropy_time_width_s"])
    levels = (0., fd.critical_density/2, fd.critical_density, (fd.critical_density+fd.jam_density)/2, fd.jam_density)
    for i,name in enumerate(FIELDS):
        check()
        space_edges = np.linspace(0.,lengths[i],settings["entropy_cells_per_field"]+1)
        all_values = {}
        for order in orders:
            t_points,t_weights = interval_rule(time_edges,order)
            x_points,x_weights = interval_rule(space_edges,order)
            tau = (t_points-time_edges[:-1,None])/np.diff(time_edges)[:,None]
            xi = 2*(x_points-space_edges[:-1,None])/np.diff(space_edges)[:,None]-1
            ht, hx = tau**2*(1-tau)**2, (1-xi**2)**2
            ht_t = 2*tau*(1-tau)*(1-2*tau)/np.diff(time_edges)[:,None]
            hx_x = -8*xi*(1-xi**2)/np.diff(space_edges)[:,None]
            density = predict(name,t_points[:,None,:,None],x_points[None,:,None,:])
            phi = ht[:,None,:,None]*hx[None,:,None,:]
            phi_t = ht_t[:,None,:,None]*hx[None,:,None,:]
            phi_x = ht[:,None,:,None]*hx_x[None,:,None,:]
            area = t_weights[:,None,:,None]*x_weights[None,:,None,:]
            rows = []
            for ti in range(len(time_edges)-1):
                check()
                for si in range(len(space_edges)-1):
                    rows.append([independent_entropy_integral(fd,density=density[ti,si],k=k,
                        test_function=phi[ti,si],test_time_derivative=phi_t[ti,si],
                        test_space_derivative=phi_x[ti,si],area_weights=area[ti,si],
                        boundary_test_values=[0.,0.,0.,0.]) for k in levels])
            all_values[order] = np.array(rows)
        sections["entropy"][name] = {"rectangle_count": len(all_values[orders[0]]),
            "levels_veh_per_m": list(levels), "quadrature": {str(order): {
                "minimum_signed_integral_veh": float(np.min(values)),
                "total_negative_integral_magnitude_veh": float(np.sum(np.maximum(-values,0.))),
                "negative_integral_count": int(np.sum(values<0))} for order,values in all_values.items()},
            "maximum_quadrature_difference_veh": float(np.max(np.abs(all_values[orders[0]]-all_values[orders[1]])))}
        progress("ENTROPY " + name)
    sections["readout_geometry"] = {"mass_interval_count":len(knots)-1,
        "snapshot_spacing_s":settings["snapshot_spacing_s"],"cell_width_m":settings["cell_width_m"],
        "quadrature_orders":orders,"entropy_test_family_finite":True}


def run(args):
    if platform.system() != "Linux" or not os.environ.get("T1_REFERENCE_ALLOCATION_ID"):
        raise RuntimeError("neural physical readout requires its admitted server allocation")
    import resource
    import signal
    import torch
    from cascade_pinn.physics.neural_density_field import NeuralDensityField
    from remote.run_t1_neural_density_forward import neural_runtime
    config = json.loads(args.config.read_text(encoding="utf-8"))
    settings = config["independent"]
    expected = {"snapshot_spacing_s":10,"cell_width_m":25,"mass_time_width_s":10,
        "entropy_time_width_s":30,"entropy_cells_per_field":4,"quadrature_orders":[6,8],
        "entropy_levels":["0","critical_density/2","critical_density","(critical_density+jam_density)/2","jam_density"],
        "batch_size":8192,"wall_seconds":180,"maximum_peak_rss_mib":2048,
        "interpretation":"RAW_PHYSICAL_DEFECTS_AND_REFERENCE_ERRORS_NOT_A_PHYSICS_PASS_OR_ERROR_BOUND_CERTIFICATE"}
    if any(settings.get(key) != value for key,value in expected.items() if key != "interpretation"):
        raise ValueError("independent fixed geometry, quadrature or budget differs")
    args.output_dir.mkdir(parents=True,exist_ok=False)
    started, sections, error = PROCESS_STARTED,{},None
    allocation = os.environ["T1_REFERENCE_ALLOCATION_ID"]
    runtime_before = neural_runtime()
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
    training_summary = {}
    def check(_signum=None,_frame=None):
        if (monotonic()-started>180 or peak()>2048
                or torch.cuda.max_memory_allocated(0)/(1024*1024)>config["budget"]["maximum_gpu_memory_mib"]):
            raise RuntimeError("independent neural readout exceeded its fixed wall/host/GPU budget")
    signal.signal(signal.SIGALRM,check)
    signal.setitimer(signal.ITIMER_REAL,.25,.25)
    with (args.output_dir/"run.log").open("x",encoding="utf-8",buffering=1) as log:
        def progress(message):
            log.write(datetime.now(timezone.utc).isoformat()+" "+message+"\n")
        try:
            check()
            training_summary=json.loads((args.training_dir/"training-summary.json").read_text(encoding="utf-8"))
            if (training_summary["scientific_status"] not in ("OPTIMIZATION_COMPLETE","PARTIAL")
                    or training_summary["allocation_id"]!=allocation
                    or training_summary.get("runtime_before")!=runtime_before
                    or training_summary.get("runtime_after")!=runtime_before
                    or not 0 <= training_summary["completed_steps"] <= 600
                    or (training_summary["scientific_status"]=="OPTIMIZATION_COMPLETE"
                        and (training_summary["completed_steps"]!=600 or training_summary["error"] is not None))):
                raise ValueError("current training completion/allocation absent")
            base=json.loads((ROOT/config["base_design_path"]).read_text(encoding="utf-8"))
            if float(Q(base["horizon_seconds"]))!=5400:
                raise ValueError("independent horizon differs")
            reference=load_first_training_reference(args.reference_path)
            check()
            checkpoint=torch.load(args.training_dir/"trained-state.pt",map_location="cpu",weights_only=True)
            architecture=checkpoint["architecture"]
            if architecture!=training_summary["architecture"] or checkpoint["completed_steps"]!=training_summary["completed_steps"]:
                raise ValueError("final checkpoint architecture or completed steps differs")
            if (architecture["lengths_m"]!={name:float(Q(row["length_m"])) for name,row in zip(FIELDS,base["computational_links"])}
                    or architecture["horizon_s"]!=5400
                    or architecture["jam_density"]!=float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))):
                raise ValueError("neural architecture geometry or unchanged fundamental diagram differs")
            model=NeuralDensityField(lengths_m=architecture["lengths_m"],horizon_s=architecture["horizon_s"],
                jam_density=architecture["jam_density"]).to(device="cuda:0",dtype=torch.float64)
            model.load_state_dict(checkpoint["model_state_dict"],strict=True)
            model.eval()
            def predict(name,time,position):
                check()
                t,x=np.broadcast_arrays(np.asarray(time,dtype=float),np.asarray(position,dtype=float))
                result=np.empty(t.size,dtype=float)
                with torch.no_grad():
                    for first in range(0,t.size,8192):
                        check()
                        last=min(first+8192,t.size)
                        values=model(name,torch.as_tensor(t.ravel()[first:last],device="cuda:0"),
                            torch.as_tensor(x.ravel()[first:last],device="cuda:0"))
                        result[first:last]=values.cpu().numpy()
                return result.reshape(t.shape)
            analyze_case(predict,reference,base,settings,sections,check,progress)
            check()
        except Exception as exc:
            error={"type":type(exc).__name__,"message":str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL,0)
        runtime_after=None
        try:
            runtime_after=neural_runtime()
            check()
        except Exception as exc:
            if error is None:
                error={"type":type(exc).__name__,"message":str(exc)}
        if (runtime_before!=runtime_after or os.environ.get("T1_REFERENCE_ALLOCATION_ID")!=allocation) and error is None:
            error={"type":"RuntimeError","message":"independent runtime or allocation changed"}
        complete=error is None and all(len(sections.get(key,{}))==4 for key in ("snapshots","mass","entropy"))
        summary={"scientific_status":"NEURAL_DENSITY_RAW_READOUT_COMPLETE" if complete else "PARTIAL",
            "readout_complete":complete,"physical_tolerance_certified":False,
            "discrete_l1_bound_certified":False,"full_t1_or_pinn_benefit_certified":False,
            "allocation_id":allocation,"source_commit":training_summary.get("source_commit"),
            "training_status":training_summary.get("scientific_status"),
            "training_error":training_summary.get("error"),
            "training_completed_steps":training_summary.get("completed_steps"),
            "pid":os.getpid(),"ppid":os.getppid(),"runtime_before":runtime_before,"runtime_after":runtime_after,
            "elapsed_seconds":monotonic()-started,"peak_rss_mib":peak(),"error":error,
            "peak_gpu_memory_mib":torch.cuda.max_memory_allocated(0)/(1024*1024),
            "new_reference_solution_count":0,"new_ctm_solution_count":0,"sections":sections}
        source={"description":"Known-supply neural density forward, raw physical quantities",
            "sections":sections}
        for name,value in (("independent-summary.json",summary),("scientific-source-data.json",source)):
            with (args.output_dir/name).open("x",encoding="utf-8") as output:
                json.dump(value,output,ensure_ascii=False,separators=(",",":"),allow_nan=False)
        progress(summary["scientific_status"])
    print(json.dumps({key:summary[key] for key in ("scientific_status","readout_complete","error")}))
    return 0 if complete else 2


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("config","reference-path","training-dir","output-dir"):
        parser.add_argument("--"+name,type=Path,required=True)
    return run(parser.parse_args())


if __name__=="__main__":
    raise SystemExit(main())
