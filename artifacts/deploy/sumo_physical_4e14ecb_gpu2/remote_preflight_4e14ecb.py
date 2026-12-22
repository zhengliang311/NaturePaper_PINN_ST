from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace


sys.dont_write_bytecode = True
RUN_ROOT = Path(__file__).resolve().parent
SOURCE = RUN_ROOT / "source"
SRC = SOURCE / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cascade_pinn.sumo import event_propagation_physical_recalibration_v01 as design


RUNNER_PATH = (
    SOURCE
    / "scripts"
    / "sumo"
    / "run_m_core_event_propagation_physical_recalibration_v01.py"
)
CONFIG_PATH = (
    SOURCE
    / "configs"
    / "physics"
    / "m_core_event_propagation_sumo_physical_recalibration_v0.1.json"
)
SUMO = Path(
    "/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo/bin/sumo"
)
NETCONVERT = Path(
    "/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo/bin/netconvert"
)

spec = importlib.util.spec_from_file_location("physical_recalibration_runner", RUNNER_PATH)
assert spec is not None and spec.loader is not None
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

config = runner._load_config(CONFIG_PATH)
runner._validate_config(config)
assert design.DESIGN_ID == "M_CORE_EVENT_PROPAGATION_PHYSICAL_RECALIBRATION_V01"
assert design.MAXIMUM_RUN_COUNT == 26
assert design.MAXIMUM_SUMO_STEPS == 161_500
assert design.TECHNICAL_WITNESS_STEPS == 1_000
assert design.CALIBRATION_RUN_COUNT == 21
assert design.CALIBRATION_STEPS_PER_RUN == 6_500
assert design.NETWORK_RUN_COUNT == 4
assert design.NETWORK_STEPS_PER_RUN == 6_000
assert config["execution_policy"]["allowed_output_files"] == [
    "run.log",
    "run-summary.json",
    "traffic-errors.log",
]
assert config["no_event_matrix"]["fixed_order"] == [
    "PHI000_D030_NO_EVENT_LOWER",
    "PHI000_D030_NO_EVENT_UPPER",
    "PHI050_D030_NO_EVENT_LOWER",
    "PHI050_D030_NO_EVENT_UPPER",
]
assert "--no-warnings" not in RUNNER_PATH.read_text(encoding="utf-8")

# The wrong acknowledgement must fail before config reading, output creation,
# binary probing, imports of TraCI inside execution functions, or traffic.
forbidden_output = RUN_ROOT / "FORBIDDEN_PRE_ACK_OUTPUT"
load_attempted = False


def forbidden_load(*_args: object, **_kwargs: object) -> object:
    global load_attempted
    load_attempted = True
    raise AssertionError("config was read before acknowledgement")


original_load = runner._load_config
runner._load_config = forbidden_load
try:
    try:
        runner.run_study(
            SimpleNamespace(
                server_execution_ack="WRONG_ACK",
                config=CONFIG_PATH,
                output_dir=forbidden_output,
                sumo_binary=str(SUMO),
                netconvert_binary=str(NETCONVERT),
            )
        )
    except runner.PhysicalRecalibrationRunError as error:
        assert "acknowledgement" in str(error)
    else:
        raise AssertionError("wrong acknowledgement was accepted")
finally:
    runner._load_config = original_load
assert load_attempted is False
assert not forbidden_output.exists()
runner._require_server_execution(design.REQUIRED_SERVER_ACKNOWLEDGEMENT)

# Imports and --version calls do not create a SUMO traffic process.
import traci  # type: ignore[import-not-found]  # noqa: E402


def version(binary: Path) -> str:
    completed = subprocess.run(
        [str(binary), "--version"],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0
    lines = (completed.stdout or completed.stderr).splitlines()
    assert lines and lines[0].strip().endswith(" 1.25.0")
    return lines[0].strip()


report = {
    "status": "REMOTE_NO_TRAFFIC_PREFLIGHT_PASSED",
    "source_revision": "4e14ecbd270f3f261ea4da0c29866a74d1cb419d",
    "design_id": design.DESIGN_ID,
    "python": sys.version.split()[0],
    "traci_imported": traci is not None,
    "sumo": version(SUMO),
    "netconvert": version(NETCONVERT),
    "ack_before_config_output_binary_traffic": True,
    "planned_run_count": design.MAXIMUM_RUN_COUNT,
    "planned_sumo_steps": design.MAXIMUM_SUMO_STEPS,
}
print(json.dumps(report, sort_keys=True, separators=(",", ":")))
