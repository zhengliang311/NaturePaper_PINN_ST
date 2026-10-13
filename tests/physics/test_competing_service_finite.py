"""Profile assembly and hand-written accounting only; no traffic evolution."""
from copy import deepcopy
from fractions import Fraction as Q
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from cascade_pinn.physics.competing_service import (
    ACTIONS, component_design, component_specs, component_statistics,
    network_cases, signal_profile, validate_design,
)
from cascade_pinn.physics.serial_signal_reference import CumulativeCurve, constant_profile


@pytest.fixture(scope="module")
def config():
    return json.loads((ROOT / "configs/physics/t1_competing_service_development_design.json").read_text(encoding="utf-8"))


def integral(profile, start, end):
    return sum((max(Q(0), min(end, piece.end) - max(start, piece.start)) * piece.rate
                for piece in profile.segments), Q(0))


def test_exact_component_reuse(config):
    specs, cases = component_specs(config), network_cases(config)
    assert len(specs) == 14 and len(cases) == 12
    counts = {group: sum(row["group"] == group for row in specs) for group in ("MAIN", "SIDE_J1", "SIDE_J2")}
    assert counts == {"MAIN": 6, "SIDE_J1": 2, "SIDE_J2": 6}
    assert {row["component_id"] for row in specs} == {item for case in cases for item in case["component_ids"].values()}
    assert len({case["component_ids"]["SIDE_J1"] for case in cases}) == 2


@pytest.mark.parametrize("junction", ["J1", "J2"])
@pytest.mark.parametrize("action", ACTIONS)
def test_conflicts_and_startup_are_not_served(config, junction, action):
    main, side = (signal_profile(config, junction, direction, action) for direction in ("MAIN", "SIDE"))
    cuts = sorted({piece.start for p in (main, side) for piece in p.segments})
    capacity = Q(25, 52)
    assert all((main.rate_at(t), side.rate_at(t)) in ((capacity, Q(0)), (Q(0), capacity), (Q(0), Q(0))) for t in cuts)
    # Inspect one full prescribed cycle, including the changed J2 cycle.
    begin = Q(1518) if junction == "J2" else Q(1500)
    selected = next(row for row in config["intervention"]["actions"] if row["id"] == (action if junction == "J2" else "KEEP"))
    gm, gs = Q(selected["main_green_s"]), Q(selected["side_green_s"])
    for time in (begin, begin + 1, begin + gm, begin + gm + Q(7, 2), begin + gm + 5, begin + gm + 6,
                 begin + gm + 5 + gs, begin + gm + 5 + gs + Q(7, 2)):
        assert main.rate_at(time) == side.rate_at(time) == 0
    assert main.rate_at(begin + 2) == side.rate_at(begin + gm + 7) == capacity


@pytest.mark.parametrize("action,main_seconds,side_seconds", [("KEEP", 23, 23), ("TO_SIDE", 15, 31), ("TO_MAIN", 31, 15)])
def test_one_cycle_redistribution_without_free_added_service(config, action, main_seconds, side_seconds):
    capacity = Q(25, 52)
    for direction, seconds in (("MAIN", main_seconds), ("SIDE", side_seconds)):
        profile = signal_profile(config, "J2", direction, action)
        baseline = signal_profile(config, "J2", direction, "KEEP")
        assert integral(profile, Q(1518), Q(1578)) == capacity * seconds
        cuts = sorted({s.start for p in (profile, baseline) for s in p.segments})
        assert all(profile.rate_at(t) == baseline.rate_at(t) for t in cuts if not 1518 <= t < 1578)
    assert main_seconds + side_seconds == 46


def test_main_and_side_assembly_preserves_exact_inputs(config):
    rows = {row["component_id"]: row for row in component_specs(config)}
    main = component_design(config, rows["M_1500_TO_SIDE"])
    longer = component_design(config, rows["M_2100_TO_SIDE"])
    assert [link.length_m for link in main.links] == [250, 250, 125, 125]
    assert main.signal_nodes == (1, 2) and len(main.node_caps) == 5
    assert main.node_caps[0].rate_at(Q(0)) == Q(391, 2496)
    assert sum(link.free_time for link in main.links) == 54
    assert [main.node_caps[3].rate_at(Q(t)) for t in (1199, 1200, 1499, 1500)] == [Q(25, 52), 0, 0, Q(25, 52)]
    # The service decision is unchanged across future clearance histories.
    assert main.node_caps[:3] == longer.node_caps[:3]
    for load, demand in (("LOW", Q(115, 1248)), ("HIGH", Q(437, 2496))):
        side = component_design(config, rows[f"S2_{load}_TO_SIDE"])
        assert [link.length_m for link in side.links] == [250, 250]
        assert side.signal_nodes == (1,) and len(side.node_caps) == 3
        assert side.node_caps[0].rate_at(Q(0)) == demand
        assert sum(link.free_time for link in side.links) == 36


@pytest.mark.parametrize("change", ["green", "budget", "geometry"])
def test_unsupported_action_budget_and_clearance_are_rejected(config, change):
    altered = deepcopy(config)
    if change == "green":
        altered["intervention"]["actions"][1]["main_green_s"] = "16"
    elif change == "budget":
        altered["budget"]["maximum_constructor_seconds_total"] = 241
    else:
        altered["signals"]["clearance_geometry"]["width_m"] = "140"
    with pytest.raises(ValueError):
        validate_design(altered)


def test_manual_curve_accounting_and_receiving_interval_merging():
    curves = []
    for delay in (Q(0), Q(1), Q(2)):
        curve = CumulativeCurve()
        if delay:
            curve.append(Q(0), delay, Q(0), Q(0))
        curve.append(delay, Q(10), Q(0), Q(1))
        curves.append(curve)
    design = SimpleNamespace(horizon=Q(10), node_caps=(constant_profile(Q(10), Q(1)),),
                             links=(SimpleNamespace(free_time=Q(1)), SimpleNamespace(free_time=Q(1))))
    intervals = [SimpleNamespace(start=Q(a), end=Q(b), green_receiving_limited=(False, limited, False))
                 for a, b, limited in ((0, 1, False), (1, 2, True), (2, 3, True), (3, 4, False), (4, 5, True), (5, 10, False))]
    result = component_statistics(SimpleNamespace(design=design, boundaries=curves, intervals=intervals), {"group": "SIDE_J2"})
    assert len(result["ledger"]) == 11
    assert result["ledger"]["finite_horizon_delay_lower_bound_veh_s"] == "0"
    assert result["ledger"]["in_network_vehicle_time_veh_s"] == "18"
    assert result["ledger"]["unfinished_vehicles"] == "2"
    assert result["max_inventory_veh"] == ["1", "1"]
    assert result["receiving_limited_intervals"] == {"J2": [["1", "3"], ["4", "5"]]}


def test_constructor_rejects_local_execution_before_reading_input(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("competing_service_entry", ROOT / "scripts/run_t1_competing_service.py")
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    monkeypatch.setattr(entry.platform, "system", lambda: "Windows")
    monkeypatch.setattr(entry, "solve_serial_reference", lambda *_: pytest.fail("local traffic execution"))
    args = SimpleNamespace(server_execution_ack=entry.ACK, config=tmp_path / "absent.json", output_dir=tmp_path / "output", source_commit="artificial")
    with pytest.raises(RuntimeError, match="declared server allocation"):
        entry.run(args)
    assert not args.output_dir.exists()
