"""Finite artificial readout interfaces; no neural training or real reference."""
from pathlib import Path
import sys

import numpy as np
import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import analyze_t1_neural_density_forward as analysis


def artificial_base():
    return {"horizon_seconds":"20", "computational_links":[{"length_m":"10"} for _ in range(4)],
        "fundamental_diagram":{"free_flow_speed_m_per_s":"2", "backward_wave_speed_m_per_s":"1",
            "jam_density_veh_per_m":"1", "capacity_veh_per_s":"2/3"},
        "source":{"demand_veh_per_s":"1/10"}, "sink":{"supply_capacity_fraction":"1"},
        "signals":{"cycle_seconds":"10", "phase_durations_seconds":["4","1","5"],
            "permitted_local_interval_seconds":["0","4"]},
        "nodes":[{"offset_seconds":"0"},{"offset_seconds":"1"}]}


def artificial_reference():
    zero = [{"start_s":"0","end_s":"20","initial_count_veh":"0","rate_veh_per_s":"0"}]
    return {"candidate_id":"TRAIN_00","role":"train","status":"SERIAL_BOUNDARIES_CLOSED",
        "boundaries":[zero for _ in range(5)], "capacity_stages":[
            {"start_s":"0","end_s":"8","capacity_fraction":"1"},
            {"start_s":"8","end_s":"13","capacity_fraction":"1/2"},
            {"start_s":"13","end_s":"20","capacity_fraction":"1"}]}


def settings():
    return {"snapshot_spacing_s":10,"cell_width_m":5,"mass_time_width_s":10,
        "entropy_time_width_s":10,"entropy_cells_per_field":2,"quadrature_orders":[6,8]}


def constant_predictor(_name, time, position):
    return np.full(np.broadcast_shapes(np.shape(time), np.shape(position)), .2)


def test_time_knots_split_all_phase_and_supply_cuts():
    knots=analysis.fixed_time_knots(artificial_base(),artificial_reference()["capacity_stages"],10)
    assert knots[0]==0 and knots[-1]==20
    assert {1.,4.,5.,6.,8.,10.,11.,13.,14.,15.,16.}.issubset(set(knots))
    assert np.all(np.diff(knots)>0)


def test_interval_rule_physical_units_and_exact_linear_integral():
    points,weights=analysis.interval_rule(np.array([0.,2.,5.]),6)
    assert np.sum(weights,axis=1)==pytest.approx([2.,3.])
    assert np.sum(points*weights,axis=1)==pytest.approx([2.,10.5])


def test_cellmean_is_density_not_vehicle_inventory():
    means,low,high=analysis.cell_means(constant_predictor,"A",[0.,10.],np.array([0.,5.,10.]),8)
    assert means==pytest.approx(np.full((2,2),.2))
    assert low==high==.2
    assert np.sum(means[0]*5)==pytest.approx(2.)


def test_finite_readout_retains_nonzero_defects_without_pass_label():
    sections={}
    analysis.analyze_case(constant_predictor,artificial_reference(),artificial_base(),settings(),sections)
    assert set(sections["snapshots"])==set(analysis.FIELDS)
    assert set(sections["mass"])==set(analysis.FIELDS)
    assert set(sections["entropy"])==set(analysis.FIELDS)
    for field in analysis.FIELDS:
        snapshot=sections["snapshots"][field]
        assert snapshot["snapshot_count"]==3 and snapshot["cell_count"]==2
        assert snapshot["quadrature"]["6"]["maximum_cellmean_l1_error_veh"]==pytest.approx(2.)
        assert snapshot["quadrature"]["8"]["sampled_initial_maximum_density_veh_per_m"]==pytest.approx(.2)
        assert sections["entropy"][field]["rectangle_count"]==4
        assert sections["entropy"][field]["maximum_quadrature_difference_veh"]<1e-12
        assert "physical_pass" not in sections["entropy"][field]
    assert sections["interfaces"]["6"]["SOURCE"]["maximum_absolute_defects"]["right_flux_residual_veh_per_s"]>0
    source_interface=sections["interfaces"]["6"]["SOURCE"]
    assert set(source_interface["neural_physical_side_fluxes"])=={"right"}
    assert source_interface["neural_physical_side_fluxes"]["right"]["minimum_veh_per_s"]==pytest.approx(.4)
    assert source_interface["shared_flow_maximum_veh_per_s"]==pytest.approx(.1)
    ledger=sections["ledger"]["8"]
    assert ledger["attempted_demand_veh"]==pytest.approx(2.)
    assert ledger["initial_inventory_veh"]==pytest.approx(8.)
    assert ledger["source_admitted_veh"]+ledger["unadmitted_demand_veh"]==pytest.approx(2.)


def test_interior_flux_faces_and_physical_shared_boundary_are_not_confused():
    sections={}
    def empty(_name,time,position):
        return np.zeros(np.broadcast_shapes(np.shape(time),np.shape(position)))
    analysis.analyze_case(empty,artificial_reference(),artificial_base(),settings(),sections)
    # Empty neural fields have zero constitutive flux, but known external
    # attempted demand still offers .1 veh/s. The resulting balance defect
    # must not be hidden by substituting f(rho) for the shared entrance flow.
    assert sections["mass"]["A"]["8"]["sum_absolute"]==pytest.approx(2.)
    assert sections["ledger"]["8"]["maximum_inventory_balance_residual_veh"]==pytest.approx(2.)


def test_partial_sections_survive_a_bounded_readout_interruption():
    sections={}
    def progress(message):
        if message=="SNAPSHOTS A":
            raise RuntimeError("artificial budget stop")
    with pytest.raises(RuntimeError,match="artificial budget stop"):
        analysis.analyze_case(constant_predictor,artificial_reference(),artificial_base(),settings(),sections,
                              progress=progress)
    assert set(sections["snapshots"])=={"A"}
    assert "entropy" not in sections


def test_runtime_entry_refuses_local_physical_readout_before_evidence_access(monkeypatch):
    monkeypatch.setattr(analysis.platform,"system",lambda:"Windows")
    with pytest.raises(RuntimeError,match="admitted server allocation"):
        analysis.run(object())
