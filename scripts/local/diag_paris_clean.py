import pathlib, sys, tempfile, shutil
sys.path.insert(0, r"D:\Sumo\tools")
sys.path.insert(0, r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\scripts\remote\v3_s3_s4")
import traci, run_v4_real_osm_sumo_20seed as M

net_path = Path = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\artifacts\local_data\real_osm_v4\paris_bsg_real.net.xml")
spec = M.CITY_SPECS["paris_bsg_osm"]
byp = M.compute_bypass_route(net_path, spec["main_nb_route"][0], spec["main_nb_route"][-1], spec["bypass_forbid"])
masks = M.parse_tls_masks(net_path, spec)
tmp = pathlib.Path(tempfile.mkdtemp())
rou = tmp / "r.rou.xml"
M.write_routes_xml(rou, spec, byp, 999, False, 0.0)
traci.start([M.SUMO_BIN, "-n", str(net_path), "-r", str(rou), "--step-length", "1.0", "--time-to-teleport", "-1", "--no-warnings", "true", "--no-step-log", "true"])
ctrls = {tid: M.RealOSMTLSController(tid, masks[tid], spec["cycle_s"], spec["g_main"], spec["g_cross"], spec["yellow_s"], spec["allred_s"], spec["g_min"]) for _, tid, _ in spec["tls_ordered"]}
for t in range(1800):
    for _, tid, _ in spec["tls_ordered"]:
        traci.trafficlight.setRedYellowGreenState(tid, ctrls[tid].step())
    traci.simulationStep()
print("At t=1800, edge occupancies > 0.25 on Paris:")
for e in traci.edge.getIDList():
    if e.startswith(":"): continue
    occ = traci.edge.getLastStepOccupancy(e)
    n = traci.edge.getLastStepVehicleNumber(e)
    if occ > 0.25:
        print(f"  {e:16s} occ={occ:.3f} n_veh={n:3d} halt={traci.edge.getLastStepHaltingNumber(e):3d} mean_v={traci.edge.getLastStepMeanSpeed(e):.2f}")
traci.close()
shutil.rmtree(tmp, ignore_errors=True)
