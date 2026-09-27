# LuST original-nominal no-event development baseline: prepared, not run

The original source is `E:\papers\Nature_SignalControl\data\raw\lust\LuSTScenario\scenario\due.actuated.sumocfg` (MIT licence; retain its notice when redistributing). Its ten referenced inputs are present; the server stage must contain those ten files **and** the unchanged `.sumocfg`, preserving `DUERoutes/` relative paths (11 files, 181,904,856 bytes). The runner refuses a different route schedule or two-signal topology. Static route inspection found 215,526 scheduled local vehicles, 3,000 scheduled vehicle paths through the ordered chain `--30542#1 → -19544 → --30872#11 → -4948 → --30872#10`, and 668 chain-vehicle **departures**, not observed traversals, during 08:00–09:00. Both junctions have actuated signal programs.

The prospective server-only run is a no-event simulation from 00:00 to 09:00 at the source's 1 s step, with seed 42 and a 7,200 s wall-clock cap. Only begin/end, seed, step logging, and error-log placement are command-line overrides; routes, signals, demand, teleport settings, and route-error behavior remain original. It records minute-level edge entries/halting, ordered target entries, two signal phases, departures/arrivals, teleports, collisions, emergency stops, and SUMO warning/error counts. A missing safety log, SUMO error, or runtime failure is retained as failure evidence. No event arm is authorized by this preparation.

Stage the 11 files without editing them at `/home/erzhu419/NaturePaper_PINN_ST_runs/t2_lust_nominal_20260927_stage/inputs/`; place the runner at `/home/erzhu419/NaturePaper_PINN_ST_runs/t2_lust_nominal_20260927_stage/run_t2_lust_nominal_baseline_probe_v01.py`. On GPU2, the exact run contract is:

```text
/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python /home/erzhu419/NaturePaper_PINN_ST_runs/t2_lust_nominal_20260927_stage/run_t2_lust_nominal_baseline_probe_v01.py \
  --source-dir /home/erzhu419/NaturePaper_PINN_ST_runs/t2_lust_nominal_20260927_stage/inputs \
  --sumo-bin /usr/bin/sumo --sumo-tools /usr/share/sumo/tools \
  --output-dir /home/erzhu419/NaturePaper_PINN_ST_runs/t2_lust_nominal_baseline_r1 \
  --server-execution-ack RUN_T2_LUST_ORIGINAL_NOMINAL_BASELINE_ON_SERVER_ONLY
```

First inspect only server logs and `probe-summary.json`; pull neither route data nor checkpoint files. If there are safety events, no-connection warnings, emergency-braking warnings, or no observed ordered-chain exposure, retain the result and reassess city suitability before designing a paired supply-loss event. Source LuST documentation states that its measured mobility validation was made with SUMO 0.26; the selected server SUMO 1.18.0 run is development evidence, **not** independent real-world validation. Formal T2 and real-incident validation remain unrun.
