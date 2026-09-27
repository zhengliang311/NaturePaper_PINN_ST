# Dublin Urban original-nominal no-event pilot: pre-run record

This is a **new development-city exposure and safety pilot**, not a formal T2 result. The original ITSC2020 Dublin Urban `Base` source at `E:\papers\Nature_SignalControl\data\raw\candidate_cities\ITSC2020_CAV_impact-master\Urban\Simulations\Base\` is used unchanged (Gueriau and Dusparic; source `LICENSE.md` is GPLv3). Its nominal `DCC_simulation.sumo.cfg` loads the original network, actuated traffic lights, vehicle types, routes, emitters and detector POIs. It does **not** load the aligned-v3 holiday, sports or lockdown emitter variants. The source schedules 418,078 vehicles across 0–86,400 s; 58,658 have departures before 28,800 s (another 414 depart exactly at the excluded endpoint). The preselected three-edge chain appears in 1,144 route definitions, with 658 vehicles scheduled to depart on those routes in 07:00–08:00; dynamic rerouting means simulated traversal remains unknown until measured.

The pilot copies only these seven original files to a fresh server output directory: `DCC_simulation.sumo.cfg`, `DCC.net.xml`, `DCC_trafficlights.add.xml`, `vtypes.add.xml`, `DCC_routes.rou.xml`, `DCC_emitters.emi.xml`, `DCC_detectors.poi.xml`. The original directory is read-only. Only the run horizon (0–28,800 s), explicit seed (42), error-log path and quiet step logging are command-line overrides. Step length stays 0.5 s; original rerouting probability 1, eight rerouting threads and actuated TLS programs remain intact. Use the selected server's `/usr/bin/sumo` version 1.18.0 and its matching TraCI tools. Wall cap: 7,200 s.

Preselected chain: `-128571079#1` → `-20848447#3` → `-20848447#0` (target). The upstream and target approaches are controlled at two distinct physical signalized junctions, TLS `1426048871` and `cluster_1276069391_1426048854`. The 07:00–08:00 observation hour records actual chain-edge entries, distinct target vehicles, and the subset observed entering all three edges in order. Compact per-vehicle progress is cleared for alternate outgoing turns (`129211848#0`, `376465145#0`), arrivals and teleports; no trajectories are stored. The hour also records halted-vehicle seconds, occupancy and signal phases. All 480 minute rows retain departures, arrivals, teleports, collision/emergency-stop observations and edge-level exposure; the summary retains end-active vehicles and SUMO log counts. No route errors are ignored. Safety events, no-connection warnings or absent ordered exposure are retained as adverse development outcomes, not converted into a usable event design.

GPU2 launch, after placing the script in the existing fresh stage root:

```bash
python3 /home/erzhu419/NaturePaper_PINN_ST_runs/t2_dublin_nominal_20260927_stage/run_t2_dublin_urban_nominal_baseline_probe_v01.py \
  --source-base-dir /home/erzhu419/NaturePaper_PINN_ST_runs/t2_dublin_nominal_20260927_stage/inputs \
  --sumo-bin /usr/bin/sumo --sumo-tools /usr/share/sumo/tools \
  --output-dir /home/erzhu419/NaturePaper_PINN_ST_runs/t2_dublin_nominal_20260927_stage/nominal_output \
  --server-execution-ack RUN_T2_DUBLIN_URBAN_NOMINAL_BASELINE_ON_SERVER_ONLY \
  > /home/erzhu419/NaturePaper_PINN_ST_runs/t2_dublin_nominal_20260927_stage/dublin_nominal_launcher.log 2>&1
```

Retrieve only `probe-summary.json`, the compact log and selected minute rows initially; leave the full source and minute JSON on the server. No traffic simulation had been run when this record was written.
