#!/usr/bin/env python3
"""Server-only bounded optimization of the first known-supply neural forward case."""
from __future__ import annotations

from time import monotonic

PROCESS_STARTED = monotonic()

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def validate_config(config: dict) -> None:
    """Reject changed training/budget inputs before opening the reference."""
    fixed = {"seed": 622101, "steps": 600, "learning_rate": .001,
             "batch_per_field": 64, "log_every_steps": 25,
             "device": "cuda:0", "dtype": "float64", "spatial_cells_per_field": 4,
             "maximum_time_slab_s": 10, "quadrature_order": 2,
             "entropy_levels": ["0", "critical_density", "jam_density"],
             "objective_components": ["mass", "entropy", "initial", "trace_flux", "trace_density"],
             "component_weights": [1, 1, 1, 1, 1]}
    if (config.get("horizon_s") != 5400
            or any(config["training"].get(key) != value for key, value in fixed.items())):
        raise ValueError("the fixed neural forward optimization differs")
    budget = config["budget"]
    if (budget.get("training_wall_seconds") != 600
            or budget.get("maximum_peak_rss_mib") != 4096
            or budget.get("maximum_gpu_memory_mib") != 3072):
        raise ValueError("the bounded neural forward training budget differs")


def optimize(model, problem, *, steps: int, learning_rate: float,
             batch_per_field: int, seed: int, log_every_steps: int, log, guard) -> dict:
    """Execute the prescribed Adam steps; tiny artificial problems may test this loop.

    Reporting conversion occurs after backward and parameter update. It is not
    part of the connected objective. No tuning score or epoch selection exists.
    """
    import torch
    rng = np.random.default_rng(seed)
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
    state = {"completed_steps": 0, "final_metrics": None}
    try:
        for step in range(1, steps + 1):
            guard()
            optimizer.zero_grad(set_to_none=True)
            loss, metrics = problem.objective(model, rng, batch_per_field=batch_per_field)
            if not torch.isfinite(loss):
                raise RuntimeError("nonfinite neural objective")
            loss.backward()
            if any(p.grad is not None and not torch.isfinite(p.grad).all() for p in model.parameters()):
                raise RuntimeError("nonfinite neural gradient")
            optimizer.step()
            state["completed_steps"] = step
            state["final_metrics"] = {"total": float(loss.detach().cpu()),
                                      **{key: float(value.detach().cpu()) for key, value in metrics.items()}}
            if step % log_every_steps == 0 or step == 1 or step == steps:
                log.write(f"{datetime.now(timezone.utc).isoformat()} STEP {step} "
                          + json.dumps(state["final_metrics"], sort_keys=True) + "\n")
            guard()
    except Exception as exc:
        state["error"] = {"type": type(exc).__name__, "message": str(exc)}
    else:
        state["error"] = None
    return state


def run(args) -> int:
    allocation_id = os.environ.get("T1_REFERENCE_ALLOCATION_ID")
    if platform.system() != "Linux" or not allocation_id:
        raise RuntimeError("neural forward training requires its declared server allocation")
    config = json.loads(args.config.read_text(encoding="utf-8"))
    validate_config(config)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    import resource
    import signal

    model, architecture, runtime_before, runtime_after = None, None, None, None
    state = {"completed_steps": 0, "final_metrics": None, "error": None}
    source_commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
    ).strip()
    torch, gpu_initialized = None, False
    def peak_rss_mib():
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0

    def peak_gpu_mib():
        return 0.0 if not gpu_initialized else torch.cuda.max_memory_reserved(0) / (1024.0 ** 2)

    def guard(_signal=None, _frame=None):
        if (monotonic() - PROCESS_STARTED > config["budget"]["training_wall_seconds"]
                or peak_rss_mib() > config["budget"]["maximum_peak_rss_mib"]
                or peak_gpu_mib() > config["budget"]["maximum_gpu_memory_mib"]):
            raise RuntimeError("neural training reached its fixed time or memory budget")

    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        signal.signal(signal.SIGALRM, guard)
        signal.setitimer(signal.ITIMER_REAL, .5, .5)
        try:
            import torch as torch_module
            torch = torch_module
            from cascade_pinn.physics.neural_density_field import NeuralDensityField
            from cascade_pinn.physics.neural_density_forward_problem import (
                LENGTHS_M, NeuralDensityForwardProblem,
            )
            from cascade_pinn.physics.neural_density_readout import load_first_training_reference
            from remote.run_t1_neural_density_forward import neural_runtime

            if not torch.cuda.is_available():
                raise RuntimeError("the declared CUDA device is unavailable")
            torch.set_num_threads(1)
            torch.set_num_interop_threads(1)
            torch.set_default_dtype(torch.float64)
            torch.cuda.set_device(0)
            gpu_initialized = True
            torch.backends.cuda.matmul.allow_tf32 = False
            torch.backends.cudnn.allow_tf32 = False
            torch.backends.cudnn.benchmark = False
            torch.backends.cudnn.deterministic = True
            torch.use_deterministic_algorithms(True)
            torch.manual_seed(config["training"]["seed"])
            torch.cuda.manual_seed_all(config["training"]["seed"])
            torch.cuda.reset_peak_memory_stats(0)
            runtime_before = neural_runtime()
            guard()
            reference = load_first_training_reference(args.reference_path)
            # Only the known supply enters the objective; recorded F/G are not training targets.
            problem = NeuralDensityForwardProblem(reference["capacity_stages"])
            del reference
            architecture = {"lengths_m": LENGTHS_M, "horizon_s": problem.horizon_s,
                "jam_density": problem.fd.jam_density, "hidden_layers": [32, 32],
                "activation": "tanh", "features": ["t/H", "x/L", "sin(2*pi*t/60)", "cos(2*pi*t/60)"],
                "output": "jam_density*sigmoid"}
            model = NeuralDensityField(lengths_m=LENGTHS_M, horizon_s=problem.horizon_s,
                jam_density=problem.fd.jam_density).to("cuda:0")
            log.write(f"{datetime.now(timezone.utc).isoformat()} TRAIN_00 OPTIMIZATION_START\n")
            train = config["training"]
            state = optimize(model, problem, steps=train["steps"], learning_rate=train["learning_rate"],
                batch_per_field=train["batch_per_field"], seed=train["seed"],
                log_every_steps=train["log_every_steps"], log=log, guard=guard)
            guard()
        except Exception as exc:
            state["error"] = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        runtime_capture_error = None
        if runtime_before is not None:
            try:
                torch.cuda.synchronize(0)
                runtime_after = neural_runtime()
            except Exception as exc:
                runtime_capture_error = {"type": type(exc).__name__, "message": str(exc)}
                if state["error"] is None:
                    state["error"] = runtime_capture_error
        # Evidence finalization is retained even after a budget stop; it never
        # resumes optimization, and its actual cost remains in the summary.
        if model is not None:
            torch.save({"model_state_dict": model.state_dict(), "architecture": architecture,
                "completed_steps": state["completed_steps"], "seed": config["training"]["seed"]},
                args.output_dir / "trained-state.pt")
        if state["error"] is None:
            try:
                guard()
            except Exception as exc:
                state["error"] = {"type": type(exc).__name__, "message": str(exc)}
        complete = state["error"] is None and state["completed_steps"] == config["training"]["steps"]
        summary = {**state, "scientific_status": "OPTIMIZATION_COMPLETE" if complete else "PARTIAL",
            "physical_validation": False, "source_commit": source_commit,
            "allocation_id": allocation_id, "pid": os.getpid(), "ppid": os.getppid(),
            "runtime_before": runtime_before, "runtime_after": runtime_after,
            "runtime_capture_error": runtime_capture_error,
            "reference_path": str(args.reference_path), "reference_event_id": "TRAIN_00",
            "known_supply_only_training": True, "architecture": architecture,
            "metrics_stage": "before_last_completed_optimizer_step",
            "elapsed_seconds": monotonic() - PROCESS_STARTED, "peak_rss_mib": peak_rss_mib(),
            "peak_gpu_memory_mib": peak_gpu_mib(), "checkpoint": "trained-state.pt" if model is not None else None,
            "calibration_events_generated": 0, "locked_test_events_generated": 0,
            "new_ctm_solutions": 0, "new_continuous_reference_solutions": 0}
        with (args.output_dir / "training-summary.json").open("x", encoding="utf-8") as stream:
            json.dump(summary, stream, ensure_ascii=False, indent=2, allow_nan=False)
        log.write(f"{datetime.now(timezone.utc).isoformat()} {summary['scientific_status']}\n")
    print(json.dumps({key: summary[key] for key in ("scientific_status", "completed_steps", "error")}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "reference-path", "output-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
