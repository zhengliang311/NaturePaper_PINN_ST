"""Server-only source-parity preflight for the triangular-LWR WE-PINN adapter.

The upstream neural architectures, grids, quadrature rules, loss kernels, loss
normalizer and augmented-Lagrangian state are imported from one pinned WE-PINNs
checkout.  This module contributes only the homogeneous triangular-LWR problem
object and the bounded two-step preflight orchestration.

Importing this module performs no optimization and does not import torch or an
upstream WE-PINNs module.  The command-line runner enforces the Linux-server
acknowledgement before importing this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import importlib
import json
import math
from pathlib import Path
import platform
import subprocess
import sys
import time
from types import ModuleType
from typing import Any, Callable

from cascade_pinn.pinn_lwr_wepinn_source_adapter_v01 import (
    AdapterScenario,
    SourceAdapterContract,
    load_source_adapter_contract,
    require_upstream_checkout_head,
    stage_a_budget,
)


SERVER_ACK = "RUN_PINN_LWR_WEPINN_SOURCE_PARITY_PREFLIGHT_ON_DECLARED_LINUX_SERVER"
HIGHEST_SUCCESS_STATUS = "SOURCE_PARITY_PREFLIGHT_PASSED"
FAILURE_STATUS = "SOURCE_PARITY_PREFLIGHT_FAILED"
WE_POINT_LIMIT = 121_920
STANDARD_POINT_LIMIT = 4_520
TOTAL_OPTIMIZER_STEP_LIMIT = 2


class SourceParityPreflightError(RuntimeError):
    """Raised when source identity or the bounded optimizer preflight fails."""


@dataclass(frozen=True)
class UpstreamCheckout:
    root: Path
    head: str
    tracked_worktree_clean: bool


@dataclass(frozen=True)
class UpstreamBindings:
    WEPINN: type
    StandardPINN: type
    prepare_random_grid: Callable[..., Any]
    prepare_bc_points: Callable[..., Any]
    compute_we_losses: Callable[..., Any]
    compute_pinn_losses: Callable[..., Any]
    RunningNormalizer: type
    DualAugmentedLagrangianState: type
    gauss_legendre: Callable[..., Any]
    module_origins: dict[str, str]


@dataclass(frozen=True)
class LWRCaseData:
    name: str
    equation: str
    a: float
    b: float
    t0: float
    tfinal: float
    bc_type: str
    fvm_bc: str
    bc_left_val: float
    bc_right_val: float
    n_k: int
    k_lo: float
    k_hi: float
    y_label: str
    title: str


def triangular_flux_scalar(
    density: float,
    *,
    free_flow_speed: float = 1.0,
    congestion_wave_speed: float = 0.5,
    jam_density: float = 1.0,
) -> float:
    """Return the homogeneous triangular-LWR flux at one density."""

    return min(
        free_flow_speed * float(density),
        congestion_wave_speed * (jam_density - float(density)),
    )


def exact_godunov_flux_scalar(
    left_density: float,
    right_density: float,
    *,
    free_flow_speed: float = 1.0,
    congestion_wave_speed: float = 0.5,
    jam_density: float = 1.0,
) -> float:
    """Exact demand--supply Godunov flux for a triangular fundamental diagram."""

    critical_density = (
        congestion_wave_speed * jam_density
        / (free_flow_speed + congestion_wave_speed)
    )
    capacity = free_flow_speed * critical_density
    demand = min(free_flow_speed * float(left_density), capacity)
    supply = min(
        capacity,
        congestion_wave_speed * (jam_density - float(right_density)),
    )
    return min(demand, supply)


def maximum_lwr_wave_speed(
    *, free_flow_speed: float = 1.0, congestion_wave_speed: float = 0.5
) -> float:
    """Return the exact maximum absolute characteristic speed."""

    return max(float(free_flow_speed), float(congestion_wave_speed))


def _git_output(root: Path, *arguments: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(root), *arguments],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if completed.returncode != 0:
        message = completed.stderr.strip() or completed.stdout.strip()
        raise SourceParityPreflightError(
            f"git {' '.join(arguments)} failed for upstream checkout: {message}"
        )
    return completed.stdout


def inspect_upstream_checkout(
    upstream_root: str | Path,
    contract: SourceAdapterContract,
) -> UpstreamCheckout:
    """Require an exact, tracked-clean checkout of the fixed upstream commit."""

    root = Path(upstream_root).expanduser().resolve()
    if not root.is_dir():
        raise SourceParityPreflightError("--upstream-root must be an existing directory")
    inside = _git_output(root, "rev-parse", "--is-inside-work-tree").strip()
    if inside != "true":
        raise SourceParityPreflightError("--upstream-root is not a Git worktree")
    top_level = Path(_git_output(root, "rev-parse", "--show-toplevel").strip()).resolve()
    if top_level != root:
        raise SourceParityPreflightError(
            "--upstream-root must name the checkout top level, not a subdirectory"
        )
    head = _git_output(root, "rev-parse", "HEAD").strip()
    require_upstream_checkout_head(contract, head)
    tracked_status = _git_output(
        root,
        "status",
        "--porcelain",
        "--untracked-files=no",
    )
    if tracked_status.strip():
        raise SourceParityPreflightError(
            "upstream checkout has tracked worktree changes; source parity is undefined"
        )
    return UpstreamCheckout(root=root, head=head, tracked_worktree_clean=True)


EXPECTED_UPSTREAM_MODULES = {
    "models.scalar.we_pinn": "models/scalar/we_pinn.py",
    "models.scalar.standard_pinn": "models/scalar/standard_pinn.py",
    "models.scalar.activations": "models/scalar/activations.py",
    "runners.scalar.grids": "runners/scalar/grids.py",
    "losses.scalar.we": "losses/scalar/we.py",
    "losses.scalar.pinn": "losses/scalar/pinn.py",
    "losses.scalar.boundary": "losses/scalar/boundary.py",
    "losses.common.cell": "losses/common/cell.py",
    "losses.common.scaling": "losses/common/scaling.py",
    "utils.quadrature": "utils/quadrature.py",
}


def _module_origin(module: ModuleType, upstream_root: Path, expected_relative: str) -> str:
    raw_origin = getattr(module, "__file__", None)
    if not isinstance(raw_origin, str):
        raise SourceParityPreflightError(f"upstream module {module.__name__} has no file origin")
    observed = Path(raw_origin).resolve()
    expected = (upstream_root / Path(expected_relative)).resolve()
    if observed != expected:
        raise SourceParityPreflightError(
            f"upstream module {module.__name__} came from {observed}, expected {expected}"
        )
    return expected_relative


def import_upstream_bindings(upstream_root: Path) -> UpstreamBindings:
    """Import the required objects directly from the verified upstream checkout."""

    root_text = str(upstream_root)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)
    modules = {
        name: importlib.import_module(name) for name in EXPECTED_UPSTREAM_MODULES
    }
    origins = {
        name: _module_origin(module, upstream_root, EXPECTED_UPSTREAM_MODULES[name])
        for name, module in modules.items()
    }
    return UpstreamBindings(
        WEPINN=getattr(modules["models.scalar.we_pinn"], "WEPINN"),
        StandardPINN=getattr(
            modules["models.scalar.standard_pinn"], "StandardPINN"
        ),
        prepare_random_grid=getattr(
            modules["runners.scalar.grids"], "prepare_random_grid"
        ),
        prepare_bc_points=getattr(
            modules["runners.scalar.grids"], "prepare_bc_points"
        ),
        compute_we_losses=getattr(
            modules["losses.scalar.we"], "compute_we_losses"
        ),
        compute_pinn_losses=getattr(
            modules["losses.scalar.pinn"], "compute_pinn_losses"
        ),
        RunningNormalizer=getattr(
            modules["losses.common.scaling"], "RunningNormalizer"
        ),
        DualAugmentedLagrangianState=getattr(
            modules["losses.scalar.we"], "DualAugmentedLagrangianState"
        ),
        gauss_legendre=getattr(
            modules["utils.quadrature"], "gauss_legendre"
        ),
        module_origins=origins,
    )


class HomogeneousTriangularLWRProblem:
    """Minimal upstream-compatible problem object for one homogeneous LWR case."""

    def __init__(
        self,
        contract: SourceAdapterContract,
        scenario: AdapterScenario,
        *,
        torch_module: Any,
        numpy_module: Any,
    ) -> None:
        self.contract = contract
        self.scenario = scenario
        self._torch = torch_module
        self._np = numpy_module
        domain = contract.document["problem"]["domain"]
        self.data = LWRCaseData(
            name=scenario.scenario_id,
            equation="LWR_TRIANGULAR",
            a=float(domain["x_min"]),
            b=float(domain["x_max"]),
            t0=float(domain["t_min"]),
            tfinal=float(domain["t_max"]),
            bc_type="neumann",
            fvm_bc="outflow",
            bc_left_val=0.0,
            bc_right_val=0.0,
            n_k=50,
            k_lo=0.0,
            k_hi=contract.jam_density,
            y_label="density",
            title=f"Homogeneous triangular LWR [{scenario.scenario_id}]",
        )

    @property
    def equation(self) -> str:
        return self.data.equation

    def u0_torch(self, x: Any) -> Any:
        return self._torch.where(
            x <= self.scenario.discontinuity,
            self._torch.full_like(x, self.scenario.left_density),
            self._torch.full_like(x, self.scenario.right_density),
        )

    def u0_np(self, x: Any) -> Any:
        return self._np.where(
            x <= self.scenario.discontinuity,
            self.scenario.left_density,
            self.scenario.right_density,
        )

    def flux_torch(self, density: Any) -> Any:
        return self._torch.minimum(
            self.contract.free_flow_speed * density,
            self.contract.congestion_wave_speed
            * (self.contract.jam_density - density),
        )

    def flux_prime_torch(self, density: Any) -> Any:
        return self._torch.where(
            density < self.contract.critical_density,
            self._torch.full_like(density, self.contract.free_flow_speed),
            self._torch.full_like(density, -self.contract.congestion_wave_speed),
        )

    def flux_np(self, density: Any) -> Any:
        return self._np.minimum(
            self.contract.free_flow_speed * density,
            self.contract.congestion_wave_speed
            * (self.contract.jam_density - density),
        )

    def flux_prime_np(self, density: Any) -> Any:
        return self._np.where(
            density < self.contract.critical_density,
            self.contract.free_flow_speed,
            -self.contract.congestion_wave_speed,
        )

    def eta_k(self, density: Any, k_value: Any) -> Any:
        return self._torch.abs(density - k_value)

    def q_k(self, density: Any, k_value: Any) -> Any:
        return self._torch.sign(density - k_value) * (
            self.flux_torch(density) - self.flux_torch(k_value)
        )

    def apply_expert(self, expert: Any, xt: Any) -> Any:
        return self._torch.sigmoid(expert(xt))

    def output_activation(self, raw: Any, x: Any) -> Any:
        del x
        return self._torch.clamp(
            raw,
            min=0.0,
            max=self.contract.jam_density,
        )

    def godunov_flux_np(self, left_density: Any, right_density: Any) -> Any:
        critical_density = self.contract.critical_density
        capacity = self.contract.free_flow_speed * critical_density
        demand = self._np.minimum(
            self.contract.free_flow_speed * left_density,
            capacity,
        )
        supply = self._np.minimum(
            capacity,
            self.contract.congestion_wave_speed
            * (self.contract.jam_density - right_density),
        )
        return self._np.minimum(demand, supply)

    def max_speed_np(self, density: Any) -> float:
        del density
        return maximum_lwr_wave_speed(
            free_flow_speed=self.contract.free_flow_speed,
            congestion_wave_speed=self.contract.congestion_wave_speed,
        )


class _ForwardObservation:
    def __init__(self, torch_module: Any) -> None:
        self._torch = torch_module
        self.calls = 0
        self.points = 0
        self.minimum = math.inf
        self.maximum = -math.inf

    def hook(self, module: Any, inputs: Any, output: Any) -> None:
        del module, inputs
        if not self._torch.is_tensor(output):
            raise SourceParityPreflightError("upstream model returned a non-tensor output")
        detached = output.detach()
        self.calls += 1
        self.points += int(detached.numel())
        self.minimum = min(self.minimum, float(detached.min().cpu().item()))
        self.maximum = max(self.maximum, float(detached.max().cpu().item()))

    def require_density_domain(self, jam_density: float) -> None:
        if self.calls == 0 or self.points == 0:
            raise SourceParityPreflightError("no neural forward evaluations were observed")
        if not (math.isfinite(self.minimum) and math.isfinite(self.maximum)):
            raise SourceParityPreflightError("non-finite density was produced")
        if self.minimum < -1e-7 or self.maximum > jam_density + 1e-7:
            raise SourceParityPreflightError(
                f"density domain violated: [{self.minimum}, {self.maximum}]"
            )


def _finite_scalar(torch_module: Any, value: Any, *, name: str) -> float:
    if not bool(torch_module.isfinite(value).all().item()):
        raise SourceParityPreflightError(f"{name} is non-finite")
    return float(value.detach().cpu().item())


def _take_optimizer_step(
    *,
    torch_module: Any,
    model: Any,
    loss: Any,
    optimizer: Any,
    scheduler: Any,
    observation: _ForwardObservation,
    jam_density: float,
    point_limit: int,
    execution_counter: dict[str, int],
) -> dict[str, Any]:
    aggregate_loss = _finite_scalar(torch_module, loss, name="aggregate loss")
    observation.require_density_domain(jam_density)
    if observation.points != point_limit:
        raise SourceParityPreflightError(
            f"observed {observation.points} network points, expected exactly {point_limit}"
        )
    before = [parameter.detach().clone() for parameter in model.parameters()]
    loss.backward()
    trainable_parameters = [
        parameter for parameter in model.parameters() if parameter.requires_grad
    ]
    if not trainable_parameters or any(
        parameter.grad is None for parameter in trainable_parameters
    ):
        raise SourceParityPreflightError(
            "optimizer step did not produce a gradient for every trainable parameter"
        )
    gradients = [parameter.grad for parameter in trainable_parameters]
    if not all(bool(torch_module.isfinite(gradient).all().item()) for gradient in gradients):
        raise SourceParityPreflightError("optimizer step has a non-finite gradient")
    gradient_norm = math.sqrt(
        sum(float(torch_module.sum(gradient.detach() ** 2).cpu().item()) for gradient in gradients)
    )
    if not math.isfinite(gradient_norm) or gradient_norm <= 0.0:
        raise SourceParityPreflightError("optimizer step has no finite nonzero gradient")
    clipped_norm = torch_module.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
    if not bool(torch_module.isfinite(clipped_norm).all().item()):
        raise SourceParityPreflightError("gradient clipping reported a non-finite norm")
    optimizer.step()
    execution_counter["optimizer_steps"] += 1
    scheduler.step()
    after = list(model.parameters())
    if not all(bool(torch_module.isfinite(parameter).all().item()) for parameter in after):
        raise SourceParityPreflightError("optimizer step produced a non-finite parameter")
    parameter_delta_norm = math.sqrt(
        sum(
            float(torch_module.sum((parameter.detach() - initial) ** 2).cpu().item())
            for parameter, initial in zip(after, before)
        )
    )
    if not math.isfinite(parameter_delta_norm) or parameter_delta_norm <= 0.0:
        raise SourceParityPreflightError("Adam did not update a model parameter")
    return {
        "aggregate_loss": aggregate_loss,
        "gradient_norm_before_clip": gradient_norm,
        "clip_reported_norm": float(clipped_norm.detach().cpu().item()),
        "parameter_delta_norm": parameter_delta_norm,
        "density_minimum": observation.minimum,
        "density_maximum": observation.maximum,
        "forward_calls": observation.calls,
        "network_point_evaluations": observation.points,
        "optimizer_steps": 1,
        "scheduler_steps": 1,
    }


def _common_inputs(
    *,
    problem: HomogeneousTriangularLWRProblem,
    contract: SourceAdapterContract,
    bindings: UpstreamBindings,
    torch_module: Any,
    device: Any,
) -> dict[str, Any]:
    profile = contract.document["preserved_upstream_profile"]
    q = int(profile["control_volumes"]["gauss_legendre_face_order"])
    nodes_gl, weights_gl = bindings.gauss_legendre(q, device)
    n_bc = int(profile["sampling_and_validation"]["boundary_interval_count"])
    bc_left, bc_right = bindings.prepare_bc_points(problem, n_bc, device)
    return {
        "q": q,
        "nodes_gl": nodes_gl,
        "weights_gl": weights_gl,
        "bc_left": bc_left,
        "bc_right": bc_right,
        "ht_bc": (problem.data.tfinal - problem.data.t0) / (2.0 * n_bc),
        "k_vals": torch_module.linspace(
            problem.data.k_lo,
            problem.data.k_hi,
            problem.data.n_k,
            dtype=torch_module.float32,
            device=device,
        ),
    }


def _run_we_step(
    *,
    problem: HomogeneousTriangularLWRProblem,
    contract: SourceAdapterContract,
    bindings: UpstreamBindings,
    torch_module: Any,
    device: Any,
    common: dict[str, Any],
    execution_counter: dict[str, int],
) -> dict[str, Any]:
    profile = contract.document["preserved_upstream_profile"]
    network = profile["network"]
    volumes = profile["control_volumes"]
    sampling = profile["sampling_and_validation"]
    optimization = profile["optimization"]
    dt_mesh = (problem.data.tfinal - problem.data.t0) / int(volumes["time_count"])
    model = bindings.WEPINN(
        problem,
        dt=dt_mesh,
        n_experts=int(network["experts"]),
        n_hidden=int(network["hidden_layers"]),
        hidden_dim=int(network["hidden_width"]),
        hard_ic=bool(network["we_hard_initial_condition"]),
        activation_name="tanh",
    ).to(device)
    if not bool(model.hard_ic):
        raise SourceParityPreflightError("WE-PINN hard initial condition is disabled")
    grid = bindings.prepare_random_grid(
        problem,
        int(volumes["space_count"]) * int(volumes["time_count"]),
        common["nodes_gl"],
        common["q"],
        device,
    )
    we_ic_x = torch_module.linspace(
        problem.data.a,
        problem.data.b,
        int(sampling["we_soft_initial_points"]),
        dtype=torch_module.float32,
        device=device,
    ).view(-1, 1)
    normalizer = bindings.RunningNormalizer(
        ["cons", "ent", "ic"],
        float(optimization["running_normalizer_momentum"]),
    )
    al_state = bindings.DualAugmentedLagrangianState(
        update_freq=int(optimization["dual_update_frequency"])
    )
    optimizer = torch_module.optim.Adam(
        model.parameters(), lr=float(optimization["learning_rate"])
    )
    scheduler = torch_module.optim.lr_scheduler.CosineAnnealingLR(
        optimizer,
        T_max=int(optimization["adam_steps"]),
        eta_min=float(optimization["cosine_eta_min"]),
    )
    observation = _ForwardObservation(torch_module)
    hook = model.register_forward_hook(observation.hook)
    optimizer.zero_grad()
    try:
        loss_cons, loss_ent, loss_bc, loss_ic = bindings.compute_we_losses(
            model,
            problem,
            grid,
            common["k_vals"],
            common["weights_gl"],
            common["q"],
            common["bc_left"],
            common["bc_right"],
            common["ht_bc"],
            we_ic_x,
            True,
            common["nodes_gl"],
            device,
        )
        raw_losses = {
            "conservation": _finite_scalar(
                torch_module, loss_cons, name="WE conservation loss"
            ),
            "entropy": _finite_scalar(torch_module, loss_ent, name="WE entropy loss"),
            "boundary": _finite_scalar(torch_module, loss_bc, name="WE boundary loss"),
            "initial": _finite_scalar(torch_module, loss_ic, name="WE initial loss"),
        }
        normalized = normalizer.normalize(
            {"cons": loss_cons, "ent": loss_ent, "ic": loss_ic}
        )
        loss = al_state.compute_loss(
            normalized["cons"],
            normalized["ent"],
            normalized["ic"],
            loss_bc,
        )
        result = _take_optimizer_step(
            torch_module=torch_module,
            model=model,
            loss=loss,
            optimizer=optimizer,
            scheduler=scheduler,
            observation=observation,
            jam_density=contract.jam_density,
            point_limit=WE_POINT_LIMIT,
            execution_counter=execution_counter,
        )
    finally:
        execution_counter["network_point_evaluations"] += observation.points
        hook.remove()
    result["component_losses"] = raw_losses
    result["hard_initial_condition"] = True
    result["expert_output_activation"] = "SIGMOID"
    result["final_output_activation"] = "CLAMP_0_JAM_DENSITY"
    return result


def _run_standard_step(
    *,
    problem: HomogeneousTriangularLWRProblem,
    contract: SourceAdapterContract,
    bindings: UpstreamBindings,
    torch_module: Any,
    device: Any,
    common: dict[str, Any],
    execution_counter: dict[str, int],
) -> dict[str, Any]:
    profile = contract.document["preserved_upstream_profile"]
    network = profile["network"]
    sampling = profile["sampling_and_validation"]
    optimization = profile["optimization"]
    model = bindings.StandardPINN(
        problem,
        n_hidden=int(network["hidden_layers"]),
        hidden_dim=int(network["hidden_width"]),
        activation_name="tanh",
    ).to(device)
    optimizer = torch_module.optim.Adam(
        model.parameters(), lr=float(optimization["learning_rate"])
    )
    scheduler = torch_module.optim.lr_scheduler.CosineAnnealingLR(
        optimizer,
        T_max=int(optimization["adam_steps"]),
        eta_min=float(optimization["cosine_eta_min"]),
    )
    observation = _ForwardObservation(torch_module)
    hook = model.register_forward_hook(observation.hook)
    optimizer.zero_grad()
    try:
        loss_pde, loss_ic, loss_bc = bindings.compute_pinn_losses(
            model,
            problem,
            int(sampling["standard_interior_points_per_step"]),
            int(sampling["standard_initial_points_per_step"]),
            common["bc_left"],
            common["bc_right"],
            common["ht_bc"],
            common["nodes_gl"],
            common["weights_gl"],
            common["q"],
            device,
        )
        raw_losses = {
            "pde": _finite_scalar(torch_module, loss_pde, name="PINN PDE loss"),
            "initial": _finite_scalar(torch_module, loss_ic, name="PINN initial loss"),
            "boundary": _finite_scalar(torch_module, loss_bc, name="PINN boundary loss"),
        }
        loss = loss_pde + loss_ic + loss_bc
        result = _take_optimizer_step(
            torch_module=torch_module,
            model=model,
            loss=loss,
            optimizer=optimizer,
            scheduler=scheduler,
            observation=observation,
            jam_density=contract.jam_density,
            point_limit=STANDARD_POINT_LIMIT,
            execution_counter=execution_counter,
        )
    finally:
        execution_counter["network_point_evaluations"] += observation.points
        hook.remove()
    result["component_losses"] = raw_losses
    result["final_output_activation"] = "CLAMP_0_JAM_DENSITY"
    return result


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _log(handle: Any, event: str, **fields: object) -> None:
    handle.write(
        json.dumps(
            {"time_utc": _utc_now(), "event": event, **fields},
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
        )
        + "\n"
    )
    handle.flush()


def _write_json_exclusive(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(
            value,
            handle,
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
            sort_keys=True,
        )
        handle.write("\n")


def _configure_torch(torch_module: Any, device_text: str) -> Any:
    torch_module.set_default_dtype(torch_module.float32)
    device = torch_module.device(device_text)
    if device.type == "cuda" and not torch_module.cuda.is_available():
        raise SourceParityPreflightError(
            f"requested CUDA device {device_text!r} is unavailable"
        )
    return device


def run_source_parity_preflight(
    *,
    config_path: str | Path,
    output_dir: str | Path,
    upstream_root: str | Path,
    device_text: str,
) -> dict[str, Any]:
    """Execute exactly one Adam step for each of the two neural methods."""

    contract = load_source_adapter_contract(config_path)
    budget = stage_a_budget(contract)
    if budget["weak_preflight_network_point_evaluations"] != WE_POINT_LIMIT:
        raise SourceParityPreflightError("WE preflight point limit drifted")
    if budget["strong_preflight_network_point_evaluations"] != STANDARD_POINT_LIMIT:
        raise SourceParityPreflightError("standard-PINN preflight point limit drifted")
    if budget["preflight_optimizer_steps"] != TOTAL_OPTIMIZER_STEP_LIMIT:
        raise SourceParityPreflightError("preflight optimizer-step limit drifted")

    checkout = inspect_upstream_checkout(upstream_root, contract)
    bindings = import_upstream_bindings(checkout.root)

    # Deliberately deferred: the runner has already enforced Linux + explicit ack.
    import numpy as np
    import torch

    device = _configure_torch(torch, device_text)
    scenario = contract.scenarios[0]
    np.random.seed(scenario.seed)
    torch.manual_seed(scenario.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(scenario.seed)
    problem = HomogeneousTriangularLWRProblem(
        contract,
        scenario,
        torch_module=torch,
        numpy_module=np,
    )
    common = _common_inputs(
        problem=problem,
        contract=contract,
        bindings=bindings,
        torch_module=torch,
        device=device,
    )

    destination = Path(output_dir).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=False)
    log_path = destination / "run.log"
    summary_path = destination / "run-summary.json"
    started = time.perf_counter()
    method_results: dict[str, Any] = {}
    execution_counter = {
        "optimizer_steps": 0,
        "network_point_evaluations": 0,
    }
    failure: Exception | None = None
    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(
            log_handle,
            "SOURCE_PARITY_PREFLIGHT_STARTED",
            scenario_id=scenario.scenario_id,
            upstream_head=checkout.head,
            device=str(device),
        )
        try:
            method_results["WE_PINN_LWR_SOURCE_ADAPTER"] = _run_we_step(
                problem=problem,
                contract=contract,
                bindings=bindings,
                torch_module=torch,
                device=device,
                common=common,
                execution_counter=execution_counter,
            )
            _log(
                log_handle,
                "NEURAL_METHOD_PREFLIGHT_COMPLETED",
                method_id="WE_PINN_LWR_SOURCE_ADAPTER",
                optimizer_steps=1,
                network_point_evaluations=method_results[
                    "WE_PINN_LWR_SOURCE_ADAPTER"
                ]["network_point_evaluations"],
            )
            method_results["STANDARD_PINN_LWR_SOURCE_ADAPTER"] = _run_standard_step(
                problem=problem,
                contract=contract,
                bindings=bindings,
                torch_module=torch,
                device=device,
                common=common,
                execution_counter=execution_counter,
            )
            _log(
                log_handle,
                "NEURAL_METHOD_PREFLIGHT_COMPLETED",
                method_id="STANDARD_PINN_LWR_SOURCE_ADAPTER",
                optimizer_steps=1,
                network_point_evaluations=method_results[
                    "STANDARD_PINN_LWR_SOURCE_ADAPTER"
                ]["network_point_evaluations"],
            )
            if execution_counter != {
                "optimizer_steps": TOTAL_OPTIMIZER_STEP_LIMIT,
                "network_point_evaluations": WE_POINT_LIMIT + STANDARD_POINT_LIMIT,
            }:
                raise SourceParityPreflightError(
                    f"realized preflight budget drifted: {execution_counter}"
                )
            status = HIGHEST_SUCCESS_STATUS
        except Exception as error:
            failure = error
            status = FAILURE_STATUS
            _log(
                log_handle,
                "SOURCE_PARITY_PREFLIGHT_FAILED",
                error_type=type(error).__name__,
                error_message=str(error),
            )

        actual_steps = execution_counter["optimizer_steps"]
        actual_points = execution_counter["network_point_evaluations"]
        summary: dict[str, Any] = {
            "schema_version": "PINN-LWR-WEPINN-SOURCE-PARITY-PREFLIGHT-v0.1",
            "status": status,
            "highest_permitted_success_status": HIGHEST_SUCCESS_STATUS,
            "scenario_id": scenario.scenario_id,
            "seed": scenario.seed,
            "elapsed_seconds": time.perf_counter() - started,
            "execution": {
                "operating_system": platform.system(),
                "device": str(device),
                "python": platform.python_version(),
                "numpy": str(np.__version__),
                "torch": str(torch.__version__),
            },
            "upstream": {
                "root": str(checkout.root),
                "head": checkout.head,
                "tracked_worktree_clean": checkout.tracked_worktree_clean,
                "module_origins": bindings.module_origins,
            },
            "problem_contract": {
                "equation": "rho_t + f(rho)_x = 0",
                "flux": "min(v*rho, w*(rho_j-rho))",
                "free_flow_speed": contract.free_flow_speed,
                "congestion_wave_speed": contract.congestion_wave_speed,
                "jam_density": contract.jam_density,
                "boundary_condition": "ZERO_NORMAL_DERIVATIVE",
                "finite_volume_boundary": "OUTFLOW",
                "maximum_wave_speed": problem.max_speed_np(None),
                "discontinuous_flux_interfaces_used": False,
            },
            "budget": {
                "optimizer_step_limit": TOTAL_OPTIMIZER_STEP_LIMIT,
                "actual_optimizer_steps": actual_steps,
                "we_network_point_limit": WE_POINT_LIMIT,
                "standard_network_point_limit": STANDARD_POINT_LIMIT,
                "actual_network_point_evaluations": actual_points,
                "validation_calls": 0,
                "finite_volume_time_steps": 0,
                "lbfgs_steps": 0,
            },
            "methods": method_results,
            "next_stage": {
                "six_scenario_development_authorized_by_this_result": False,
                "gp1_decision_authorized": False,
                "city_scale_pinn_authorized": False,
                "publication_claim_authorized": False,
            },
        }
        if failure is not None:
            summary["failure"] = {
                "type": type(failure).__name__,
                "message": str(failure),
            }
        _write_json_exclusive(summary_path, summary)
        _log(
            log_handle,
            "SOURCE_PARITY_PREFLIGHT_FINISHED",
            status=status,
            actual_optimizer_steps=actual_steps,
            actual_network_point_evaluations=actual_points,
        )

    produced = {path.name for path in destination.iterdir()}
    if produced != {"run.log", "run-summary.json"}:
        raise SourceParityPreflightError(f"unexpected output files: {sorted(produced)}")
    if failure is not None:
        raise SourceParityPreflightError(str(failure)) from failure
    return summary
