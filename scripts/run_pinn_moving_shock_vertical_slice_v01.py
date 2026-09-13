"""Train the paired moving-shock PINN development slice on one server.

The runner writes only ``run-summary.json`` and a short JSON-lines ``run.log``.
It never writes model checkpoints, optimizer histories, or field trajectories.
The highest possible status is ``DEVELOPMENT_COMPLETED``; this program cannot
make a GP1 decision.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
THREAD_ENVIRONMENT = {
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
}
os.environ.update(THREAD_ENVIRONMENT)
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import numpy as np
from numpy.typing import ArrayLike, NDArray

from cascade_pinn.physics import GodunovCTM, OpenBoundary
from cascade_pinn.pinn_moving_shock_vertical_slice_v01 import (
    HIGHEST_RESULT_STATUS,
    METHOD_IDS,
    REQUIRED_PRELAUNCH_ENVIRONMENT,
    FixedVerticalSlice,
    MovingShockScenario,
    build_execution_plan,
    control_volume_mass_residuals_from_faces,
    gauss_legendre_unit,
    godunov_flux_numpy,
    kruzkov_entropy_supremum_from_faces,
    load_fixed_vertical_slice,
    shock_position_from_cell_averages,
    training_point_evaluation_budget,
)


SERVER_ACK = "DEVELOPMENT_PINN_TRAINING_ON_SERVER"


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _write_json(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def _log(handle: Any, event: str, **fields: object) -> None:
    record = {"time_utc": _utc_now(), "event": event, **fields}
    handle.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
    handle.flush()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=ROOT / "configs" / "physics" / "pinn_moving_shock_vertical_slice_v0.1.json",
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--device", default="cuda:0")
    parser.add_argument("--server-execution-ack", required=True)
    return parser


def _require_server(args: argparse.Namespace) -> None:
    if platform.system() != "Linux":
        raise RuntimeError("PINN development training is restricted to a Linux server")
    if args.server_execution_ack != SERVER_ACK:
        raise RuntimeError(f"--server-execution-ack must equal {SERVER_ACK!r}")
    mismatches = {
        name: {"expected": expected, "actual": os.environ.get(name)}
        for name, expected in REQUIRED_PRELAUNCH_ENVIRONMENT.items()
        if os.environ.get(name) != expected
    }
    if mismatches:
        raise RuntimeError(
            "required environment must be set before Python starts: "
            + json.dumps(mismatches, sort_keys=True)
        )


def _configure_torch(torch: Any, *, device_text: str) -> Any:
    torch.set_default_dtype(torch.float64)
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    if hasattr(torch, "set_deterministic_debug_mode"):
        torch.set_deterministic_debug_mode("error")
    if hasattr(torch.backends, "cudnn"):
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False
        torch.backends.cudnn.allow_tf32 = False
    if hasattr(torch.backends, "cuda") and hasattr(torch.backends.cuda, "matmul"):
        torch.backends.cuda.matmul.allow_tf32 = False
    if hasattr(torch, "set_float32_matmul_precision"):
        torch.set_float32_matmul_precision("highest")
    device = torch.device(device_text)
    if device.type == "cuda" and not torch.cuda.is_available():
        raise RuntimeError(f"requested CUDA device {device_text!r} is unavailable")
    return device


def _runtime_record(torch: Any, device: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "numpy": np.__version__,
        "torch": str(torch.__version__),
        "device": str(device),
        "default_dtype": str(torch.get_default_dtype()),
        "deterministic_algorithms": bool(torch.are_deterministic_algorithms_enabled()),
        "torch_threads": int(torch.get_num_threads()),
        "torch_interop_threads": int(torch.get_num_interop_threads()),
        "thread_environment": dict(THREAD_ENVIRONMENT),
        "required_prelaunch_environment": {
            name: os.environ.get(name) for name in REQUIRED_PRELAUNCH_ENVIRONMENT
        },
    }
    if device.type == "cuda":
        properties = torch.cuda.get_device_properties(device)
        cudnn_version = torch.backends.cudnn.version()
        record["accelerator"] = {
            "name": properties.name,
            "total_memory_bytes": int(properties.total_memory),
            "cuda_runtime": str(torch.version.cuda),
            "cudnn_version": int(cudnn_version) if cudnn_version is not None else None,
        }
    else:
        record["accelerator"] = None
    return record


def _torch_seed(torch: Any, seed: int) -> None:
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def _build_model(torch: Any, spec: FixedVerticalSlice, device: Any) -> Any:
    model_spec = spec.document["shared_model"]
    width = int(model_spec["hidden_width"])
    layers = int(model_spec["hidden_layers"])
    length = spec.domain_length
    final_time = spec.final_time
    jam_density = spec.fd.jam_density

    class DensityMLP(torch.nn.Module):
        def __init__(self) -> None:
            super().__init__()
            dimensions = [2, *([width] * layers), 1]
            modules: list[Any] = []
            for index in range(len(dimensions) - 1):
                linear = torch.nn.Linear(dimensions[index], dimensions[index + 1])
                torch.nn.init.xavier_uniform_(linear.weight)
                torch.nn.init.zeros_(linear.bias)
                modules.append(linear)
                if index < len(dimensions) - 2:
                    modules.append(torch.nn.Tanh())
            self.network = torch.nn.Sequential(*modules)

        def forward(self, coordinates: Any) -> Any:
            x = 2.0 * coordinates[:, 0:1] / length - 1.0
            t = 2.0 * coordinates[:, 1:2] / final_time - 1.0
            return jam_density * torch.sigmoid(self.network(torch.cat((x, t), dim=1)))

    return DensityMLP().to(device=device, dtype=torch.float64)


def _parameter_vector(model: Any) -> NDArray[np.float64]:
    values = [parameter.detach().cpu().numpy().reshape(-1) for parameter in model.parameters()]
    return np.concatenate(values).astype(np.float64, copy=False)


def _map_nodes(nodes: NDArray[np.float64], low: ArrayLike, high: ArrayLike) -> NDArray[np.float64]:
    low_array = np.asarray(low, dtype=np.float64)
    high_array = np.asarray(high, dtype=np.float64)
    return 0.5 * (low_array[..., None] + high_array[..., None]) + 0.5 * (
        high_array[..., None] - low_array[..., None]
    ) * nodes


def _coordinates(x: ArrayLike, t: ArrayLike) -> NDArray[np.float64]:
    x_array, t_array = np.broadcast_arrays(
        np.asarray(x, dtype=np.float64), np.asarray(t, dtype=np.float64)
    )
    return np.column_stack((x_array.reshape(-1), t_array.reshape(-1)))


def _training_arrays(
    spec: FixedVerticalSlice, scenario: MovingShockScenario
) -> dict[str, NDArray[np.float64]]:
    sampling = spec.document["shared_sampling"]
    rng = np.random.default_rng(scenario.seed)
    length = spec.domain_length
    final_time = spec.final_time

    initial_cells = int(sampling["initial_condition_cells"])
    initial_q = int(sampling["initial_condition_quadrature_order"])
    initial_nodes, initial_weights = gauss_legendre_unit(initial_q)
    initial_edges = np.linspace(0.0, length, initial_cells + 1, dtype=np.float64)
    initial_x = _map_nodes(initial_nodes, initial_edges[:-1], initial_edges[1:])
    initial_coordinates = _coordinates(initial_x, np.zeros_like(initial_x))
    initial_targets = scenario.problem(spec.fd).exact_shock_cell_averages(
        initial_edges, time=0.0
    )

    boundary_count = int(sampling["boundary_time_points_per_side"])
    boundary_times = np.linspace(0.0, final_time, boundary_count + 2, dtype=np.float64)[1:-1]
    boundary_left = _coordinates(np.zeros(boundary_count), boundary_times)
    boundary_right = _coordinates(np.full(boundary_count, length), boundary_times)

    strong_count = int(sampling["strong_form_interior_points"])
    strong_coordinates = _coordinates(
        rng.uniform(0.0, length, size=strong_count),
        rng.uniform(0.0, final_time, size=strong_count),
    )

    volume_count = int(sampling["weak_control_volumes"])
    q = int(sampling["weak_face_quadrature_order"])
    nodes, face_weights = gauss_legendre_unit(q)
    hx = float(sampling["weak_space_half_width"])
    ht = float(sampling["weak_time_half_width"])
    centers_x = rng.uniform(hx, length - hx, size=volume_count)
    centers_t = rng.uniform(ht, final_time - ht, size=volume_count)
    face_x = centers_x[:, None] + hx * nodes[None, :]
    face_t = centers_t[:, None] + ht * nodes[None, :]
    weak_bottom = _coordinates(face_x, np.broadcast_to((centers_t - ht)[:, None], face_x.shape))
    weak_top = _coordinates(face_x, np.broadcast_to((centers_t + ht)[:, None], face_x.shape))
    weak_left = _coordinates(
        np.broadcast_to((centers_x - hx)[:, None], face_t.shape), face_t
    )
    weak_right = _coordinates(
        np.broadcast_to((centers_x + hx)[:, None], face_t.shape), face_t
    )
    return {
        "initial_coordinates": initial_coordinates,
        "initial_targets": np.asarray(initial_targets, dtype=np.float64),
        "initial_weights": initial_weights,
        "boundary_left": boundary_left,
        "boundary_right": boundary_right,
        "strong_coordinates": strong_coordinates,
        "weak_bottom": weak_bottom,
        "weak_top": weak_top,
        "weak_left": weak_left,
        "weak_right": weak_right,
        "weak_face_weights": face_weights,
    }


def _tensor_bundle(
    torch: Any, arrays: dict[str, NDArray[np.float64]], device: Any
) -> dict[str, Any]:
    return {
        key: torch.as_tensor(value, dtype=torch.float64, device=device)
        for key, value in arrays.items()
    }


def _torch_flux(torch: Any, density: Any, spec: FixedVerticalSlice) -> Any:
    return torch.minimum(
        spec.fd.free_flow_speed * density,
        spec.fd.congestion_wave_speed * (spec.fd.jam_density - density),
    )


def _shared_data_losses(
    torch: Any,
    model: Any,
    tensors: dict[str, Any],
    spec: FixedVerticalSlice,
    scenario: MovingShockScenario,
) -> tuple[Any, Any]:
    q = int(spec.document["shared_sampling"]["initial_condition_quadrature_order"])
    initial_predictions = model(tensors["initial_coordinates"]).reshape(-1, q)
    initial_averages = 0.5 * torch.sum(
        tensors["initial_weights"][None, :] * initial_predictions, dim=1
    )
    initial_loss = torch.mean(
        ((initial_averages - tensors["initial_targets"]) / spec.fd.jam_density) ** 2
    )
    left_predictions = model(tensors["boundary_left"])
    right_predictions = model(tensors["boundary_right"])
    left_target = torch.full_like(left_predictions, scenario.left_density)
    right_target = torch.full_like(right_predictions, scenario.right_density)
    boundary_loss = 0.5 * (
        torch.mean(((left_predictions - left_target) / spec.fd.jam_density) ** 2)
        + torch.mean(((right_predictions - right_target) / spec.fd.jam_density) ** 2)
    )
    return initial_loss, boundary_loss


def _strong_physics_loss(
    torch: Any, model: Any, tensors: dict[str, Any], spec: FixedVerticalSlice
) -> Any:
    coordinates = tensors["strong_coordinates"].detach().clone().requires_grad_(True)
    density = model(coordinates)
    gradient = torch.autograd.grad(
        density,
        coordinates,
        grad_outputs=torch.ones_like(density),
        create_graph=True,
    )[0]
    free_branch = spec.fd.free_flow_speed * density <= spec.fd.congestion_wave_speed * (
        spec.fd.jam_density - density
    )
    flux_slope = torch.where(
        free_branch,
        torch.full_like(density, spec.fd.free_flow_speed),
        torch.full_like(density, -spec.fd.congestion_wave_speed),
    )
    residual = gradient[:, 1:2] + flux_slope * gradient[:, 0:1]
    scale = spec.fd.jam_density / spec.final_time + spec.fd.capacity / spec.domain_length
    return torch.mean((residual / scale) ** 2)


def _weak_physics_losses(
    torch: Any, model: Any, tensors: dict[str, Any], spec: FixedVerticalSlice
) -> tuple[Any, Any]:
    count = int(spec.document["shared_sampling"]["weak_control_volumes"])
    q = int(spec.document["shared_sampling"]["weak_face_quadrature_order"])
    weights = tensors["weak_face_weights"]
    bottom = model(tensors["weak_bottom"]).reshape(count, q)
    top = model(tensors["weak_top"]).reshape(count, q)
    left = model(tensors["weak_left"]).reshape(count, q)
    right = model(tensors["weak_right"]).reshape(count, q)
    width = 2.0 * float(spec.document["shared_sampling"]["weak_space_half_width"])
    height = 2.0 * float(spec.document["shared_sampling"]["weak_time_half_width"])
    temporal = 0.5 * width * torch.sum(weights[None, :] * (top - bottom), dim=1)
    spatial = 0.5 * height * torch.sum(
        weights[None, :] * (_torch_flux(torch, right, spec) - _torch_flux(torch, left, spec)),
        dim=1,
    )
    normalizer = spec.fd.jam_density * width
    conservation_loss = torch.mean(((temporal + spatial) / normalizer) ** 2)

    fixed = torch.tensor(
        [0.0, spec.fd.critical_density, spec.fd.jam_density],
        dtype=torch.float64,
        device=bottom.device,
    ).expand(count, 3)
    breakpoints = torch.cat(
        (fixed, bottom.detach(), top.detach(), left.detach(), right.detach()), dim=1
    )
    k = torch.clamp(breakpoints, 0.0, spec.fd.jam_density)[:, :, None]
    eta_delta = torch.abs(top[:, None, :] - k) - torch.abs(bottom[:, None, :] - k)

    def entropy_flux(trace: Any) -> Any:
        trace_k = trace[:, None, :]
        upper = torch.maximum(trace_k, k)
        lower = torch.minimum(trace_k, k)
        return _torch_flux(torch, upper, spec) - _torch_flux(torch, lower, spec)

    entropy_temporal = 0.5 * width * torch.sum(weights * eta_delta, dim=2)
    entropy_spatial = 0.5 * height * torch.sum(
        weights * (entropy_flux(right) - entropy_flux(left)), dim=2
    )
    supremum = torch.max(entropy_temporal + entropy_spatial, dim=1).values
    entropy_violation = torch.relu(supremum) / normalizer
    entropy_loss = torch.mean(entropy_violation**2)
    return conservation_loss, entropy_loss


def _fit_model(
    torch: Any,
    *,
    method_id: str,
    model: Any,
    tensors: dict[str, Any],
    spec: FixedVerticalSlice,
    scenario: MovingShockScenario,
    device: Any,
) -> dict[str, Any]:
    optimization = spec.document["shared_optimization"]
    weights = spec.document["loss_weights"]
    optimizer = torch.optim.Adam(model.parameters(), lr=float(optimization["learning_rate"]))
    planned_steps = int(optimization["optimizer_steps"])
    completed_steps = 0
    first_components: dict[str, float] | None = None
    final_components: dict[str, float] | None = None
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(device)
        torch.cuda.synchronize(device)
    start = time.perf_counter()
    model.train()
    for _ in range(planned_steps):
        optimizer.zero_grad(set_to_none=True)
        initial_loss, boundary_loss = _shared_data_losses(
            torch, model, tensors, spec, scenario
        )
        if method_id == "STANDARD_STRONG_FORM_PINN":
            physics_loss = _strong_physics_loss(torch, model, tensors, spec)
            entropy_loss = torch.zeros((), dtype=torch.float64, device=device)
        elif method_id == "WEAK_CV_ENTROPY_CANDIDATE":
            physics_loss, entropy_loss = _weak_physics_losses(
                torch, model, tensors, spec
            )
        else:
            raise RuntimeError(f"unsupported method_id {method_id!r}")
        total = (
            float(weights["initial_condition"]) * initial_loss
            + float(weights["boundary_trace"]) * boundary_loss
            + float(weights["physics"]) * physics_loss
            + float(weights["entropy"]) * entropy_loss
        )
        if not bool(torch.isfinite(total).item()):
            raise FloatingPointError(f"non-finite training loss after {completed_steps} steps")
        total.backward()
        optimizer.step()
        completed_steps += 1
        components = {
            "total": float(total.detach().cpu()),
            "initial_condition": float(initial_loss.detach().cpu()),
            "boundary_trace": float(boundary_loss.detach().cpu()),
            "physics": float(physics_loss.detach().cpu()),
            "entropy": float(entropy_loss.detach().cpu()),
        }
        if first_components is None:
            first_components = components
        final_components = components
    if device.type == "cuda":
        torch.cuda.synchronize(device)
    elapsed = time.perf_counter() - start
    point_budget = training_point_evaluation_budget(spec)
    return {
        "optimizer_steps_planned": planned_steps,
        "optimizer_steps_completed": completed_steps,
        "backward_passes_completed": completed_steps,
        "network_point_evaluations": completed_steps
        * point_budget["total_per_step_per_method"],
        "parameter_count": int(sum(parameter.numel() for parameter in model.parameters())),
        "optimizer_wall_seconds": elapsed,
        "peak_accelerator_memory_bytes": (
            int(torch.cuda.max_memory_allocated(device)) if device.type == "cuda" else None
        ),
        "first_loss_components": first_components,
        "final_loss_components": final_components,
    }


def _predict_numpy(
    torch: Any, model: Any, coordinates: NDArray[np.float64], device: Any
) -> NDArray[np.float64]:
    outputs: list[NDArray[np.float64]] = []
    model.eval()
    with torch.no_grad():
        for start in range(0, coordinates.shape[0], 65536):
            batch = torch.as_tensor(
                coordinates[start : start + 65536], dtype=torch.float64, device=device
            )
            outputs.append(model(batch).detach().cpu().numpy().reshape(-1))
    return np.concatenate(outputs).astype(np.float64, copy=False)


def _cell_averages(
    torch: Any,
    model: Any,
    *,
    time_value: float,
    cell_edges: NDArray[np.float64],
    quadrature_order: int,
    device: Any,
) -> tuple[NDArray[np.float64], NDArray[np.float64], int]:
    nodes, weights = gauss_legendre_unit(quadrature_order)
    x = _map_nodes(nodes, cell_edges[:-1], cell_edges[1:])
    predictions = _predict_numpy(
        torch, model, _coordinates(x, np.full_like(x, time_value)), device
    ).reshape(cell_edges.size - 1, quadrature_order)
    averages = 0.5 * np.sum(weights[None, :] * predictions, axis=1)
    return averages, predictions.reshape(-1), int(predictions.size)


def _evaluation_faces(
    spec: FixedVerticalSlice,
) -> tuple[
    NDArray[np.float64],
    NDArray[np.float64],
    NDArray[np.float64],
    NDArray[np.float64],
    NDArray[np.float64],
    float,
    float,
]:
    evaluation = spec.document["evaluation"]
    nx = int(evaluation["entropy_control_volume_x_cells"])
    nt = int(evaluation["entropy_control_volume_t_cells"])
    q = int(evaluation["entropy_face_quadrature_order"])
    nodes, weights = gauss_legendre_unit(q)
    x_edges = np.linspace(0.0, spec.domain_length, nx + 1)
    t_edges = np.linspace(0.0, spec.final_time, nt + 1)
    x_left, t_bottom = np.meshgrid(x_edges[:-1], t_edges[:-1], indexing="xy")
    x_right, t_top = np.meshgrid(x_edges[1:], t_edges[1:], indexing="xy")
    x_left = x_left.reshape(-1)
    x_right = x_right.reshape(-1)
    t_bottom = t_bottom.reshape(-1)
    t_top = t_top.reshape(-1)
    x_face = _map_nodes(nodes, x_left, x_right)
    t_face = _map_nodes(nodes, t_bottom, t_top)
    bottom = _coordinates(x_face, np.broadcast_to(t_bottom[:, None], x_face.shape))
    top = _coordinates(x_face, np.broadcast_to(t_top[:, None], x_face.shape))
    left = _coordinates(np.broadcast_to(x_left[:, None], t_face.shape), t_face)
    right = _coordinates(np.broadcast_to(x_right[:, None], t_face.shape), t_face)
    return bottom, top, left, right, weights, spec.domain_length / nx, spec.final_time / nt


def _evaluate_model(
    torch: Any,
    *,
    model: Any,
    spec: FixedVerticalSlice,
    scenario: MovingShockScenario,
    device: Any,
) -> dict[str, Any]:
    evaluation = spec.document["evaluation"]
    times = tuple(float(value) for value in evaluation["times"])
    shock_fraction = float(evaluation["shock_minimum_resolved_jump_fraction"])
    n_cells = int(evaluation["spatial_cells"])
    q = int(evaluation["cell_average_quadrature_order"])
    cell_edges = np.linspace(0.0, spec.domain_length, n_cells + 1, dtype=np.float64)
    problem = scenario.problem(spec.fd)
    point_values: list[NDArray[np.float64]] = []
    point_count = 0
    averages_by_time: dict[float, NDArray[np.float64]] = {}
    l1_errors: list[float] = []
    shock_errors: list[float] = []
    shock_available = 0
    for time_value in (0.0, *times):
        averages, points, count = _cell_averages(
            torch,
            model,
            time_value=time_value,
            cell_edges=cell_edges,
            quadrature_order=q,
            device=device,
        )
        averages_by_time[time_value] = averages
        point_values.append(points)
        point_count += count
        if time_value > 0.0:
            exact = problem.exact_shock_cell_averages(cell_edges, time=time_value)
            l1_errors.append(
                float(
                    np.sum(np.abs(averages - exact))
                    * (spec.domain_length / n_cells)
                )
            )
            estimate = shock_position_from_cell_averages(
                averages,
                cell_edges,
                left_density=scenario.left_density,
                right_density=scenario.right_density,
                minimum_resolved_jump_fraction=shock_fraction,
            )
            if estimate is not None:
                shock_available += 1
                shock_errors.append(abs(estimate - problem.shock_position(time_value)))

    initial_mass = float(
        np.sum(averages_by_time[0.0]) * (spec.domain_length / n_cells)
    )
    mass_absolute: list[float] = []
    mass_relative: list[float] = []
    boundary_order = int(evaluation["boundary_time_quadrature_order"])
    time_nodes, time_weights = gauss_legendre_unit(boundary_order)
    for time_value in times:
        quadrature_times = 0.5 * time_value * (time_nodes + 1.0)
        left_density = _predict_numpy(
            torch,
            model,
            _coordinates(np.zeros(boundary_order), quadrature_times),
            device,
        )
        right_density = _predict_numpy(
            torch,
            model,
            _coordinates(np.full(boundary_order, spec.domain_length), quadrature_times),
            device,
        )
        point_values.extend((left_density, right_density))
        point_count += 2 * boundary_order
        inflow = godunov_flux_numpy(scenario.left_density, left_density, spec.fd)
        outflow = godunov_flux_numpy(right_density, scenario.right_density, spec.fd)
        signed_throughput = float(0.5 * time_value * np.sum(time_weights * (inflow - outflow)))
        absolute_throughput = float(
            0.5 * time_value * np.sum(time_weights * (np.abs(inflow) + np.abs(outflow)))
        )
        final_mass = float(
            np.sum(averages_by_time[time_value]) * (spec.domain_length / n_cells)
        )
        residual = final_mass - initial_mass - signed_throughput
        mass_absolute.append(abs(residual))
        mass_relative.append(abs(residual) / max(abs(initial_mass) + absolute_throughput, 1e-15))

    bottom_xy, top_xy, left_xy, right_xy, face_weights, width, height = _evaluation_faces(spec)
    volume_count = int(evaluation["entropy_control_volume_x_cells"]) * int(
        evaluation["entropy_control_volume_t_cells"]
    )
    face_q = int(evaluation["entropy_face_quadrature_order"])
    face_predictions = [
        _predict_numpy(torch, model, coordinates, device).reshape(volume_count, face_q)
        for coordinates in (bottom_xy, top_xy, left_xy, right_xy)
    ]
    for values in face_predictions:
        point_values.append(values.reshape(-1))
        point_count += values.size
    cv_mass = control_volume_mass_residuals_from_faces(
        rho_bottom=face_predictions[0],
        rho_top=face_predictions[1],
        rho_left=face_predictions[2],
        rho_right=face_predictions[3],
        quadrature_weights=face_weights,
        widths=width,
        heights=height,
        fd=spec.fd,
    )
    entropy_supremum = kruzkov_entropy_supremum_from_faces(
        rho_bottom=face_predictions[0],
        rho_top=face_predictions[1],
        rho_left=face_predictions[2],
        rho_right=face_predictions[3],
        quadrature_weights=face_weights,
        widths=width,
        heights=height,
        fd=spec.fd,
    )
    normalized_entropy_positive = np.maximum(
        entropy_supremum / (spec.fd.jam_density * width), 0.0
    )
    entropy_tolerance = float(evaluation["entropy_violation_tolerance"])
    all_values = np.concatenate(point_values)
    nonfinite_count = int(np.count_nonzero(~np.isfinite(all_values)))
    if nonfinite_count:
        raise FloatingPointError(
            f"evaluation produced {nonfinite_count} non-finite density values"
        )
    below = np.maximum(-all_values, 0.0)
    above = np.maximum(all_values - spec.fd.jam_density, 0.0)
    excess = np.maximum(below, above)
    return {
        "l1_space_time_mean": float(np.mean(l1_errors)),
        "l1_space_time_max": float(np.max(l1_errors)),
        "shock_position_mae": (
            float(np.mean(shock_errors)) if shock_available == len(times) else None
        ),
        "shock_position_available_times": shock_available,
        "shock_position_evaluation_times": len(times),
        "global_mass_balance": {
            "absolute_residual_max": float(np.max(mass_absolute)),
            "relative_residual_max": float(np.max(mass_relative)),
        },
        "control_volume_mass_balance": {
            "normalized_absolute_mean": float(
                np.mean(np.abs(cv_mass) / (spec.fd.jam_density * width))
            ),
            "normalized_absolute_max": float(
                np.max(np.abs(cv_mass) / (spec.fd.jam_density * width))
            ),
        },
        "entropy_violation": {
            "control_volume_count": int(normalized_entropy_positive.size),
            "positive_count_above_tolerance": int(
                np.count_nonzero(normalized_entropy_positive > entropy_tolerance)
            ),
            "positive_fraction_above_tolerance": float(
                np.mean(normalized_entropy_positive > entropy_tolerance)
            ),
            "mean_positive_part": float(np.mean(normalized_entropy_positive)),
            "p95_positive_part": float(np.quantile(normalized_entropy_positive, 0.95)),
            "max_positive_part": float(np.max(normalized_entropy_positive)),
            "tolerance": entropy_tolerance,
        },
        "density_domain": {
            "evaluated_point_count": int(all_values.size),
            "minimum": float(np.min(all_values)),
            "maximum": float(np.max(all_values)),
            "hard_violation_count": int(np.count_nonzero(excess > 0.0)),
            "maximum_excess": float(np.max(excess)),
        },
        "nonfinite_value_count": nonfinite_count,
        "evaluation_network_point_evaluations": point_count,
    }


def _godunov_reference(
    spec: FixedVerticalSlice, scenario: MovingShockScenario
) -> dict[str, Any]:
    reference = spec.document["reference"]
    evaluation_times = tuple(float(value) for value in spec.document["evaluation"]["times"])
    shock_fraction = float(
        spec.document["evaluation"]["shock_minimum_resolved_jump_fraction"]
    )
    n_cells = int(reference["godunov_cells"])
    dx = spec.domain_length / n_cells
    dt = float(reference["godunov_cfl"]) * dx / spec.fd.maximum_wave_speed
    steps = int(round(spec.final_time / dt))
    solver = GodunovCTM(
        fd=spec.fd,
        length=spec.domain_length,
        n_cells=n_cells,
        dt=dt,
        boundary=OpenBoundary.from_reservoir_densities(
            spec.fd,
            upstream_density=scenario.left_density,
            downstream_density=scenario.right_density,
        ),
    )
    problem = scenario.problem(spec.fd)
    initial = problem.exact_shock_cell_averages(solver.cell_edges, time=0.0)
    started = time.perf_counter()
    result = solver.run(initial, steps=steps)
    elapsed = time.perf_counter() - started
    l1_errors: list[float] = []
    shock_errors: list[float] = []
    shock_available = 0
    mass_absolute: list[float] = []
    mass_relative: list[float] = []
    initial_mass = float(np.sum(result.densities[0]) * dx)
    for time_value in evaluation_times:
        index = int(round(time_value / dt))
        density = result.densities[index]
        exact = problem.exact_shock_cell_averages(solver.cell_edges, time=time_value)
        l1_errors.append(float(np.sum(np.abs(density - exact)) * dx))
        estimate = shock_position_from_cell_averages(
            density,
            solver.cell_edges,
            left_density=scenario.left_density,
            right_density=scenario.right_density,
            minimum_resolved_jump_fraction=shock_fraction,
        )
        if estimate is not None:
            shock_available += 1
            shock_errors.append(abs(estimate - problem.shock_position(time_value)))
        mass = float(np.sum(density) * dx)
        net = float(dt * np.sum(result.fluxes[:index, 0] - result.fluxes[:index, -1]))
        absolute_throughput = float(
            dt * np.sum(np.abs(result.fluxes[:index, 0]) + np.abs(result.fluxes[:index, -1]))
        )
        residual = mass - initial_mass - net
        mass_absolute.append(abs(residual))
        mass_relative.append(abs(residual) / max(abs(initial_mass) + absolute_throughput, 1e-15))
    density_values = np.asarray(result.densities, dtype=np.float64)
    below = np.maximum(-density_values, 0.0)
    above = np.maximum(density_values - spec.fd.jam_density, 0.0)
    excess = np.maximum(below, above)
    return {
        "solver": "GODUNOV_CTM",
        "cells": n_cells,
        "time_step": dt,
        "steps": steps,
        "wall_seconds": elapsed,
        "l1_space_time_mean": float(np.mean(l1_errors)),
        "l1_space_time_max": float(np.max(l1_errors)),
        "shock_position_mae": (
            float(np.mean(shock_errors)) if shock_available == len(evaluation_times) else None
        ),
        "shock_position_available_times": shock_available,
        "global_mass_balance": {
            "absolute_residual_max": float(np.max(mass_absolute)),
            "relative_residual_max": float(np.max(mass_relative)),
        },
        "density_domain": {
            "minimum": float(np.min(density_values)),
            "maximum": float(np.max(density_values)),
            "hard_violation_count": int(np.count_nonzero(excess > 0.0)),
            "maximum_excess": float(np.max(excess)),
        },
    }


def _paired_differences(methods: dict[str, dict[str, Any]]) -> dict[str, float] | None:
    if any(methods.get(method_id, {}).get("status") != "COMPLETED" for method_id in METHOD_IDS):
        return None
    strong = methods[METHOD_IDS[0]]
    weak = methods[METHOD_IDS[1]]
    strong_metrics = strong["metrics"]
    weak_metrics = weak["metrics"]
    return {
        "weak_minus_strong_l1_space_time_mean": weak_metrics["l1_space_time_mean"]
        - strong_metrics["l1_space_time_mean"],
        "weak_minus_strong_global_mass_relative_residual_max": weak_metrics[
            "global_mass_balance"
        ]["relative_residual_max"]
        - strong_metrics["global_mass_balance"]["relative_residual_max"],
        "weak_minus_strong_entropy_mean_positive_part": weak_metrics["entropy_violation"][
            "mean_positive_part"
        ]
        - strong_metrics["entropy_violation"]["mean_positive_part"],
        "weak_minus_strong_optimizer_wall_seconds": weak["training_cost"][
            "optimizer_wall_seconds"
        ]
        - strong["training_cost"]["optimizer_wall_seconds"],
    }


def _aggregate(scenarios: list[dict[str, Any]]) -> dict[str, Any]:
    completed_by_method: dict[str, int] = {method_id: 0 for method_id in METHOD_IDS}
    l1_by_method: dict[str, list[float]] = {method_id: [] for method_id in METHOD_IDS}
    paired_l1: list[float] = []
    failed_runs: list[str] = []
    for scenario in scenarios:
        for method_id in METHOD_IDS:
            method = scenario["methods"].get(method_id, {})
            if method.get("status") == "COMPLETED":
                completed_by_method[method_id] += 1
                l1_by_method[method_id].append(float(method["metrics"]["l1_space_time_mean"]))
            else:
                failed_runs.append(f"{scenario['scenario_id']}:{method_id}")
        paired = scenario.get("paired_descriptive_differences")
        if paired is not None:
            paired_l1.append(float(paired["weak_minus_strong_l1_space_time_mean"]))
    return {
        "completed_runs_by_method": completed_by_method,
        "failed_run_ids": failed_runs,
        "mean_l1_by_method": {
            method_id: (float(np.mean(values)) if values else None)
            for method_id, values in l1_by_method.items()
        },
        "paired_scenario_count": len(paired_l1),
        "mean_weak_minus_strong_l1": float(np.mean(paired_l1)) if paired_l1 else None,
        "inferential_interval_computed": False,
        "gp1_threshold_applied": False,
    }


def _error_record(stage: str, exc: Exception) -> dict[str, Any]:
    return {
        "status": "FAILED",
        "failure_stage": stage,
        "error_type": type(exc).__name__,
        "error_message": str(exc)[:500],
    }


def run(args: argparse.Namespace) -> int:
    _require_server(args)
    spec = load_fixed_vertical_slice(args.config)
    plan = build_execution_plan(
        spec, source_revision=args.source_revision, device=args.device
    )
    args.output_dir.mkdir(parents=True, exist_ok=False)
    log_path = args.output_dir / "run.log"
    summary_path = args.output_dir / "run-summary.json"
    summary: dict[str, Any] = {
        "schema_version": "PINN-MOVING-SHOCK-DEVELOPMENT-RESULT-v0.1",
        "status": "DEVELOPMENT_INCOMPLETE",
        "started_utc": _utc_now(),
        "completed_utc": None,
        "plan": plan,
        "runtime": None,
        "scenarios": [],
        "summary": None,
        "claim_boundary": dict(spec.document["claim_boundary"]),
    }
    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(log_handle, "RUN_STARTED", scenario_count=len(spec.scenarios))
        try:
            import torch

            device = _configure_torch(torch, device_text=args.device)
            summary["runtime"] = _runtime_record(torch, device)
            for scenario in spec.scenarios:
                _log(log_handle, "SCENARIO_STARTED", scenario_id=scenario.scenario_id)
                scenario_record: dict[str, Any] = {
                    "scenario_id": scenario.scenario_id,
                    "seed_shared_by_methods": scenario.seed,
                    "left_density": scenario.left_density,
                    "right_density": scenario.right_density,
                    "discontinuity": scenario.discontinuity,
                    "analytical_shock_speed": scenario.problem(spec.fd).shock_speed,
                    "analytical_final_shock_position": scenario.problem(spec.fd).shock_position(
                        spec.final_time
                    ),
                    "reference": None,
                    "methods": {},
                    "identical_initial_parameters": None,
                    "paired_descriptive_differences": None,
                }
                try:
                    scenario_record["reference"] = _godunov_reference(spec, scenario)
                except Exception as exc:
                    scenario_record["reference"] = _error_record("GODUNOV_REFERENCE", exc)
                    _log(
                        log_handle,
                        "REFERENCE_FAILED",
                        scenario_id=scenario.scenario_id,
                        error_type=type(exc).__name__,
                    )

                arrays = _training_arrays(spec, scenario)
                tensors = _tensor_bundle(torch, arrays, device)
                paired_initial: NDArray[np.float64] | None = None
                initial_match_verified = False
                for method_id in METHOD_IDS:
                    _log(
                        log_handle,
                        "METHOD_STARTED",
                        scenario_id=scenario.scenario_id,
                        method_id=method_id,
                    )
                    stage = "MODEL_INITIALIZATION"
                    try:
                        _torch_seed(torch, scenario.seed)
                        model = _build_model(torch, spec, device)
                        initial_parameters = _parameter_vector(model)
                        if paired_initial is None:
                            paired_initial = initial_parameters.copy()
                        elif not np.array_equal(paired_initial, initial_parameters):
                            raise RuntimeError(
                                "paired methods did not start from identical parameters"
                            )
                        else:
                            initial_match_verified = True
                        stage = "TRAINING"
                        training_cost = _fit_model(
                            torch,
                            method_id=method_id,
                            model=model,
                            tensors=tensors,
                            spec=spec,
                            scenario=scenario,
                            device=device,
                        )
                        stage = "EVALUATION"
                        evaluation_started = time.perf_counter()
                        metrics = _evaluate_model(
                            torch,
                            model=model,
                            spec=spec,
                            scenario=scenario,
                            device=device,
                        )
                        evaluation_wall = time.perf_counter() - evaluation_started
                        method_record = {
                            "status": "COMPLETED",
                            "shared_seed": scenario.seed,
                            "initial_parameter_l2_norm": float(
                                np.linalg.norm(initial_parameters)
                            ),
                            "training_cost": training_cost,
                            "evaluation_wall_seconds": evaluation_wall,
                            "metrics": metrics,
                        }
                        scenario_record["methods"][method_id] = method_record
                        _log(
                            log_handle,
                            "METHOD_COMPLETED",
                            scenario_id=scenario.scenario_id,
                            method_id=method_id,
                            optimizer_steps=training_cost["optimizer_steps_completed"],
                        )
                    except Exception as exc:
                        scenario_record["methods"][method_id] = _error_record(stage, exc)
                        _log(
                            log_handle,
                            "METHOD_FAILED",
                            scenario_id=scenario.scenario_id,
                            method_id=method_id,
                            failure_stage=stage,
                            error_type=type(exc).__name__,
                        )
                    finally:
                        if "model" in locals():
                            del model
                        if device.type == "cuda":
                            torch.cuda.empty_cache()
                scenario_record["identical_initial_parameters"] = initial_match_verified
                scenario_record["paired_descriptive_differences"] = _paired_differences(
                    scenario_record["methods"]
                )
                summary["scenarios"].append(scenario_record)
                _log(log_handle, "SCENARIO_COMPLETED", scenario_id=scenario.scenario_id)

            summary["summary"] = _aggregate(summary["scenarios"])
            all_completed = not summary["summary"]["failed_run_ids"] and all(
                scenario["reference"] is not None
                and scenario["reference"].get("solver") == "GODUNOV_CTM"
                for scenario in summary["scenarios"]
            )
            summary["status"] = (
                HIGHEST_RESULT_STATUS if all_completed else "DEVELOPMENT_INCOMPLETE"
            )
        except Exception as exc:
            summary["fatal_error"] = _error_record("RUN", exc)
            _log(log_handle, "RUN_FAILED", error_type=type(exc).__name__)
        summary["completed_utc"] = _utc_now()
        _log(log_handle, "RUN_COMPLETED", status=summary["status"])
    _write_json(summary_path, summary)
    return 0 if summary["status"] == HIGHEST_RESULT_STATUS else 2


def main() -> int:
    return run(_parser().parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
