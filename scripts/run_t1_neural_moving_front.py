#!/usr/bin/env python3
"""One server-only, bounded neural moving-front optimization."""
from __future__ import annotations

from time import monotonic

PROCESS_STARTED = monotonic()

import argparse
from datetime import datetime, timezone
from fractions import Fraction
import json
import os
from pathlib import Path
import platform
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def build_model(config):
    from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
    from cascade_pinn.physics.neural_moving_front import NeuralMovingFront
    fd = config["fundamental_diagram"]
    number = lambda value: float(Fraction(str(value)))
    return NeuralMovingFront(
        fd=TriangularFundamentalDiagram(*(number(fd[key]) for key in (
            "free_flow_speed_m_per_s", "backward_wave_speed_m_per_s", "jam_density_veh_per_m"))),
        horizon_s=config["horizon_s"], left_density=number(config["left_density_veh_per_m"]),
        right_density=number(config["right_density_veh_per_m"]),
        point_capacity=number(config["point_capacity_veh_per_s"]),
    )


def optimize(model, problem, train, log, check):
    """Fixed field/front parameter groups; all physical evaluations are server-only."""
    import torch
    optimizer = torch.optim.Adam([
        {"params": model.fields.parameters(), "lr": train["learning_rate"]},
        {"params": [model.raw_left_speed], "lr": train["front_learning_rate"]},
    ])
    rng = np.random.default_rng(train["seed"])
    state = {"completed_steps": 0, "final_metrics": None, "error": None}
    try:
        for step in range(1, train["steps"] + 1):
            check()
            optimizer.zero_grad(set_to_none=True)
            loss, metrics = problem.objective(model, rng, batch_per_field=train["batch_per_field"])
            if not torch.isfinite(loss):
                raise RuntimeError("nonfinite moving-front objective")
            loss.backward()
            if any(p.grad is not None and not torch.isfinite(p.grad).all() for p in model.parameters()):
                raise RuntimeError("nonfinite moving-front gradient")
            optimizer.step()
            state["completed_steps"] = step
            state["final_metrics"] = {"total": float(loss.detach().cpu()),
                **{key: float(value.detach().cpu()) for key, value in metrics.items()}}
            if step == 1 or step % train["log_every_steps"] == 0 or step == train["steps"]:
                log.write(datetime.now(timezone.utc).isoformat() + f" STEP {step} "
                          + json.dumps(state["final_metrics"]) + "\n")
            check()
    except Exception as exc:
        state["error"] = {"type": type(exc).__name__, "message": str(exc)}
    return state


def run(args):
    if platform.system() != "Linux" or not os.environ.get("T1_REFERENCE_ALLOCATION_ID"):
        raise RuntimeError("actual optimization requires the declared server allocation")
    import resource
    import signal
    import torch
    from cascade_pinn.physics.neural_moving_front_losses import NeuralMovingFrontProblem
    from remote.run_t1_neural_density_forward import neural_runtime
    from remote.run_t1_signal_reference_attempt import source
    config = json.loads(args.config.read_text(encoding="utf-8"))
    args.output_dir.mkdir(parents=True, exist_ok=False)
    budget, train = config["budget"], config["training"]
    allocation = os.environ["T1_REFERENCE_ALLOCATION_ID"]
    observed = neural_runtime()
    commit = source()["commit"]
    torch.cuda.set_device(0)
    torch.manual_seed(train["seed"])
    torch.cuda.manual_seed_all(train["seed"])
    torch.cuda.reset_peak_memory_stats(0)
    peak_host = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.
    peak_gpu = lambda: torch.cuda.max_memory_reserved(0) / 1024.**2
    def check(_signum=None, _frame=None):
        if (monotonic() - PROCESS_STARTED > budget["training_wall_seconds"]
                or peak_host() > budget["maximum_peak_rss_mib"]
                or peak_gpu() > budget["maximum_gpu_memory_mib"]):
            raise RuntimeError("fixed moving-front training budget exceeded")
    model = None
    state = {"completed_steps": 0, "final_metrics": None, "error": None}
    after = None
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        signal.signal(signal.SIGALRM, check)
        signal.setitimer(signal.ITIMER_REAL, .5, .5)
        try:
            check()
            model = build_model(config).to("cuda:0")
            problem = NeuralMovingFrontProblem(horizon_s=config["horizon_s"],
                                               quadrature_order=train["quadrature_order"])
            log.write(datetime.now(timezone.utc).isoformat() + " LOCAL_NEURAL_START\n")
            state = optimize(model, problem, train, log, check)
            check()
        except Exception as exc:
            state["error"] = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        if model is not None:
            torch.save({"model_state_dict": model.state_dict(), "config": config,
                        "completed_steps": state["completed_steps"]}, args.output_dir / "trained-state.pt")
        try:
            torch.cuda.synchronize(0)
            after = neural_runtime()
            check()
            if after != observed:
                raise RuntimeError("current child GPU environment changed")
        except Exception as exc:
            if state["error"] is None:
                state["error"] = {"type": type(exc).__name__, "message": str(exc)}
        complete = state["error"] is None and state["completed_steps"] == train["steps"]
        summary = {**state, "scientific_status": "OPTIMIZATION_COMPLETE" if complete else "PARTIAL",
            "source_commit": commit, "allocation_id": allocation, "pid": os.getpid(), "ppid": os.getppid(),
            "runtime_before": observed, "runtime_after": after, "physical_validation": False,
            "elapsed_seconds": monotonic() - PROCESS_STARTED, "peak_rss_mib": peak_host(),
            "peak_gpu_memory_mib": peak_gpu(), "metrics_stage": "before_last_optimizer_step",
            "learned_left_speed_m_per_s": None if model is None else float(model.front_speed("left").detach().cpu()),
            "new_ctm_solutions": 0, "dataset_read": False, "calibration_or_holdout_generated": False}
        with (args.output_dir / "training-summary.json").open("x", encoding="utf-8") as stream:
            json.dump(summary, stream, indent=2, allow_nan=False)
        log.write(datetime.now(timezone.utc).isoformat() + " " + summary["scientific_status"] + "\n")
    print(json.dumps({key: summary[key] for key in ("scientific_status", "completed_steps", "error")}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
