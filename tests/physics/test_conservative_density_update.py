"""Hand-defined finite updates only, not the server's144-case matrix."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

from cascade_pinn.physics.conservative_density_update import (
    conservative_density_step, weighted_l1,
)
from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram


FD = TriangularFundamentalDiagram(2.,1.,3.)
WIDTHS = [2.,2.,1.,1.]


def step(state,gates=(1.,1.),point=1.,dt=.5):
    return conservative_density_step(FD,state,WIDTHS,dt,gates,point,
                                     source_demand=.75,sink_supply=2.)


def test_exact_shared_flow_update_and_mass_balance():
    result=step([.2,.4,2.5,2.7])
    assert result.shared_fluxes==pytest.approx([.75,.4,.5,.3,2.])
    assert result.densities==pytest.approx([.2875,.375,2.6,1.85])
    assert result.cell_cfl==(.5,.5,1.,1.)
    assert result.mass_balance_residual_veh==pytest.approx(0.,abs=1e-14)


def test_red_and_closed_interfaces_share_zero_flux():
    result=step([.2,.4,2.5,2.7],gates=(0.,0.),point=0.)
    assert result.shared_fluxes==(.75,0.,0.,0.,2.)
    assert result.densities==pytest.approx([.3875,.4,2.5,1.7])


@pytest.mark.parametrize("state",[[0.,0.,0.,0.],[3.,3.,3.,3.],[1.,1.,1.,1.]])
def test_boundary_cfl_preserves_density_domain(state):
    result=step(state)
    assert all(0.<=r<=3. for r in result.densities)


def test_cfl_violation_is_rejected_instead_of_clipped():
    with pytest.raises(ValueError,match="CFL"):
        step([0.,0.,0.,.4],point=0.,dt=.6)
    # If admitted, the last cell would become .4-.6*.8=-.08.
    assert .4-.6*.8==pytest.approx(-.08)


def test_weighted_l1_uses_physical_volume_widths():
    assert weighted_l1([1.,-1.,2.,-2.],WIDTHS)==8.


def load_script(name):
    scripts=Path(__file__).resolve().parents[2]/"scripts"
    sys.path.insert(0,str(scripts))
    spec=importlib.util.spec_from_file_location(name,scripts/(name+".py"))
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture():
    return {"fundamental_diagram":{"free_flow_speed":2.,"congestion_wave_speed":1.,"jam_density":3.},
        "control_volume_widths_m":WIDTHS,"source_demand_capacity_fraction":3/8,
        "sink_supply_capacity_fraction":1.,"field_next_mixing_fraction":1/16,
        "comparison":{"absolute_flux_tolerance":1e-10,"absolute_density_tolerance":1e-10,
            "absolute_mass_tolerance_veh":1e-10,"absolute_l1_tolerance_veh":1e-10,
            "absolute_jacobian_tolerance":1e-10}}


@pytest.mark.parametrize("first,second,gates,capacity",[
    ([.2,.4,2.5,2.7],[.4,.2,2.7,2.5],[1.,1.],1.),
    ([0.,0.,0.,0.],[3.,3.,3.,3.],[0.,0.],0.),
    ([1.,1.,1.,1.],[1.,1.,1.,1.],[1.,0.],.25),
])
def test_independent_ordered_l1_and_field_residual(first,second,gates,capacity):
    constructor=load_script("read_t1_conservative_density_update")
    independent=load_script("analyze_t1_conservative_density_update")
    pair={"pair_id":"ARTIFICIAL","first":first,"second":second}
    row=constructor.pair_readout(FD,pair,WIDTHS,.5,gates,capacity,3/8,1.,1/16)
    row=json.loads(json.dumps(row))
    result=independent.verify_row(row,pair,gates,capacity,.5,fixture())
    assert result["all_checks_passed"]
    assert result["weighted_l1_change_veh"]<=1e-10
    assert result["field_error_minus_upper_bound_veh"]<=1e-10
    if first[0]==.2:
        assert result["regular_jacobian_count"]>0


def test_independent_rejects_inconsistent_shared_flux_and_field_bound():
    constructor=load_script("read_t1_conservative_density_update")
    independent=load_script("analyze_t1_conservative_density_update")
    pair={"pair_id":"ARTIFICIAL","first":[.2,.4,2.5,2.7],"second":[.4,.2,2.7,2.5]}
    row=json.loads(json.dumps(constructor.pair_readout(FD,pair,WIDTHS,.5,[1.,1.],1.,3/8,1.,1/16)))
    row["steps"]["first"]["shared_fluxes"][2]+=.1
    with pytest.raises(ValueError,match="shared_fluxes"):
        independent.verify_row(row,pair,[1.,1.],1.,.5,fixture())
    row=json.loads(json.dumps(constructor.pair_readout(FD,pair,WIDTHS,.5,[1.,1.],1.,3/8,1.,1/16)))
    row["field_error_upper_bound_veh"]-=.1
    with pytest.raises(ValueError,match="field_error_upper_bound"):
        independent.verify_row(row,pair,[1.,1.],1.,.5,fixture())
