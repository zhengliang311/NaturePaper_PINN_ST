#!/usr/bin/env python3
"""Independent server readout of the preserved local neural moving-front state."""
from __future__ import annotations

from time import monotonic

PROCESS_STARTED = monotonic()

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def run(args):
    if platform.system() != "Linux" or not os.environ.get("T1_REFERENCE_ALLOCATION_ID"):
        raise RuntimeError("actual neural physical readout requires the declared server allocation")
    import resource
    import signal
    import torch
    from cascade_pinn.physics.neural_moving_front_readout import analyze
    from remote.run_t1_neural_density_forward import neural_runtime
    from remote.run_t1_signal_reference_attempt import source
    from cascade_pinn.physics.neural_moving_front import build_model
    config = json.loads(args.config.read_text(encoding="utf-8"))
    args.output_dir.mkdir(parents=True, exist_ok=False)
    allocation = os.environ["T1_REFERENCE_ALLOCATION_ID"]
    observed = neural_runtime()
    readout_source = source()
    settings = config["independent"]
    peak_host = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.
    def check(_signum=None, _frame=None):
        if (monotonic() - PROCESS_STARTED > settings["wall_seconds"]
                or peak_host() > settings["maximum_peak_rss_mib"]
                or torch.cuda.max_memory_reserved(0) / 1024.**2 > config["budget"]["maximum_gpu_memory_mib"]):
            raise RuntimeError("fixed independent front readout budget exceeded")
    sections, training, error, after = {}, {}, None, None
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        signal.signal(signal.SIGALRM, check)
        signal.setitimer(signal.ITIMER_REAL, .5, .5)
        try:
            check()
            training = json.loads((args.training_dir / "training-summary.json").read_text(encoding="utf-8"))
            origin = getattr(args, "completed_training_run", None)
            if origin is not None:
                from remote.run_t1_neural_moving_front_readout import TRAINING_RUN, completed_training
                if origin.resolve() != TRAINING_RUN or args.training_dir.resolve() != TRAINING_RUN / "neural-results":
                    raise ValueError("readout must use the preserved registered training state")
                records = [json.loads((origin / name).read_text(encoding="utf-8")) for name in
                           ("preflight.json", "host-completion.json", "0-process.json")]
                if not completed_training([*records, training], observed, config["training"]["steps"]):
                    raise ValueError("completed original training child is not supported")
            elif (training.get("allocation_id") != allocation or training.get("runtime_before") != observed
                  or training.get("runtime_after") != observed
                  or training.get("scientific_status") not in ("OPTIMIZATION_COMPLETE", "PARTIAL")):
                raise ValueError("current neural training allocation/environment is incomplete")
            saved = torch.load(args.training_dir / "trained-state.pt", map_location="cpu", weights_only=True)
            if saved["config"] != config or saved["completed_steps"] != training["completed_steps"]:
                raise ValueError("saved neural state does not match the current training/configuration")
            model = build_model(config).to("cuda:0")
            model.load_state_dict(saved["model_state_dict"], strict=True)
            model.eval()
            def tensors(x, t):
                x, t = np.broadcast_arrays(np.asarray(x, dtype=float), np.asarray(t, dtype=float))
                return (torch.as_tensor(np.array(x, copy=True), device="cuda:0"),
                        torch.as_tensor(np.array(t, copy=True), device="cuda:0"))
            def predict(x, t, side):
                check()
                xx, tt = tensors(x, t)
                with torch.no_grad():
                    return model.predict(xx, tt, interface_side=side).cpu().numpy()
            def front_traces(side, t):
                check()
                tt = torch.as_tensor(np.asarray(t, dtype=float), device="cuda:0")
                rr = torch.full_like(tt, 0. if side == "left" else 1.)
                with torch.no_grad():
                    inside = model.wedge_density(side, tt, rr).cpu().numpy()
                outside = np.full_like(inside, model.left_density if side == "left" else model.right_density)
                return (outside, inside) if side == "left" else (inside, outside)
            speed = float(model.front_speed("left").detach().cpu())
            log.write(datetime.now(timezone.utc).isoformat() + " INDEPENDENT_PHYSICAL_READOUT_START\n")
            sections = analyze(predict, speed, config, front_traces=front_traces)
            check()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        try:
            after = neural_runtime()
            check()
            if after != observed or source() != readout_source:
                raise RuntimeError("independent current GPU environment changed")
        except Exception as exc:
            if error is None:
                error = {"type": type(exc).__name__, "message": str(exc)}
        complete = error is None and bool(sections)
        summary = {"scientific_status": "LOCAL_FRONT_RAW_READOUT_COMPLETE" if complete else "PARTIAL",
            "readout_complete": complete, "physical_tolerance_certified": False,
            "allocation_id": allocation, "source_commit": readout_source["commit"],
            "training_source_commit": training.get("source_commit"),
            "training_allocation_id": training.get("allocation_id"), "training_dir": str(args.training_dir),
            "new_training_steps": 0,
            "training_status": training.get("scientific_status"), "training_completed_steps": training.get("completed_steps"),
            "pid": os.getpid(), "ppid": os.getppid(), "runtime_before": observed, "runtime_after": after,
            "elapsed_seconds": monotonic() - PROCESS_STARTED, "peak_rss_mib": peak_host(),
            "peak_gpu_memory_mib": torch.cuda.max_memory_reserved(0) / 1024.**2,
            "error": error, "sections": sections, "new_ctm_solutions": 0,
            "dataset_read": False, "full_corridor_or_pinn_benefit": False}
        for filename, value in (("independent-summary.json", summary),
                                ("scientific-source-data.json", {"description": "Local neural supply-loss forward, raw physical quantities", "sections": sections})):
            with (args.output_dir / filename).open("x", encoding="utf-8") as stream:
                json.dump(value, stream, separators=(",", ":"), allow_nan=False)
        log.write(datetime.now(timezone.utc).isoformat() + " " + summary["scientific_status"] + "\n")
    print(json.dumps({key: summary[key] for key in ("scientific_status", "readout_complete", "error")}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "training-dir", "output-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--completed-training-run", type=Path)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
