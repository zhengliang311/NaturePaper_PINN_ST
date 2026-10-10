"""Hand-integrable local wave fixtures, not another corridor trajectory."""
import numpy as np
import pytest

from cascade_pinn.physics.causal_wave_patches import (
    ConstrainedRiemannPatch,
    free_flow_source_patch,
)
from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram


FD = TriangularFundamentalDiagram(2.0, 1.0, 3.0)  # kc=1, C=2.


def flux(rho):
    """Independent hand formula for this finite artificial diagram."""
    return min(2.0 * rho, 3.0 - rho)


def entropy_jump(left, right, speed, level):
    def entropy_flux(rho):
        return np.sign(rho - level) * (flux(rho) - flux(level))
    return entropy_flux(right) - entropy_flux(left) - speed * (
        abs(right - level) - abs(left - level)
    )


@pytest.mark.parametrize(
    "left,right,capacity,coordinates,expected",
    [
        (1., 1., 0., [-3., -1., 1., 5.], [1., 3., 0., 1.]),
        (3., 0., 2., [-3., -1., 1., 5.], [3., 1., 1., 0.]),
        (0., 0., 0., [-3., -1., 1., 5.], [0., 0., 0., 0.]),
        (.5, 0., 0., [-3., -1., 1., 5.], [.5, .5, 0., 0.]),
    ],
)
def test_outgoing_domains_have_finite_propagation(left, right, capacity, coordinates, expected):
    patch = ConstrainedRiemannPatch(FD, left, right, capacity)
    np.testing.assert_allclose([patch.density(x, 2.) for x in coordinates], expected)
    # The previous far fields remain unchanged outside the characteristic cone.
    np.testing.assert_allclose([patch.density(x, 2.) for x in (-3., 5.)], [left, right])


@pytest.mark.parametrize("left,right,capacity,traces", [
    (1., 1., 0., (3., 0.)), (3., 0., 2., (1., 1.)),
    (0., 0., 0., (0., 0.)), (.5, 0., 0., (3., 0.)),
])
def test_physical_neighbourhoods_match_one_sided_traces(left, right, capacity, traces):
    patch = ConstrainedRiemannPatch(FD, left, right, capacity)
    np.testing.assert_allclose(patch.traces(2.), traces)
    for radius in (.1, .01):
        np.testing.assert_allclose([patch.density(x, 2.) for x in (-radius, radius)], traces)
    assert flux(traces[0]) == pytest.approx(flux(traces[1]))
    assert flux(traces[0]) <= capacity


@pytest.mark.parametrize("left,right,capacity,left_mass,right_mass", [
    (1., 1., 0., 14., 6.), (3., 0., 2., 26., 4.),
    (0., 0., 0., 0., 0.), (.5, 0., 0., 7., 0.),
])
def test_exact_inventory_and_each_half_domain_balance(left, right, capacity, left_mass, right_mass):
    patch = ConstrainedRiemannPatch(FD, left, right, capacity)
    assert patch.inventory(-10., 0., 2.) == pytest.approx(left_mass)
    assert patch.inventory(0., 10., 2.) == pytest.approx(right_mass)
    shared = flux(patch.traces(2.)[0])
    assert left_mass - 10. * left + 2. * (shared - flux(left)) == pytest.approx(0.)
    assert right_mass - 10. * right + 2. * (flux(right) - shared) == pytest.approx(0.)
    assert patch.inventory(-10., 10., 2.) == pytest.approx(left_mass + right_mass)


def test_clipped_inventory_after_front_crosses_interval_boundary():
    closing = ConstrainedRiemannPatch(FD, 1., 1., 0.)
    # Left wave crosses x=-1 at t=1; right wave crosses x=1 at t=.5.
    assert closing.inventory(-1., 1., 2.) == pytest.approx(3.)
    assert closing.inventory(-1., 1., 0.) == pytest.approx(2.)
    # Integrate external flux in the two exact switch intervals, not by samples.
    inflow = 2. * 1. + 0. * 1.
    outflow = 2. * .5 + 0. * 1.5
    assert 3. - 2. - inflow + outflow == pytest.approx(0.)


def test_free_source_front_is_empty_initially_and_has_exact_demand_inventory():
    patch = free_flow_source_patch(FD, 1.)
    np.testing.assert_allclose([patch.density(x, 0.) for x in (.01, 1., 10.)], 0.)
    np.testing.assert_allclose([patch.density(x, 2.) for x in (1., 3., 5.)], [.5, .5, 0.])
    assert patch.inventory(0., 10., 2.) == pytest.approx(2.)
    assert patch.inventory(0., 1., 2.) == pytest.approx(.5)
    # Earliest arrival is v, not a smooth global amplitude ramp.
    assert patch.density(1.e-4, 1.e-4) == pytest.approx(.5)


@pytest.mark.parametrize("left,right,speed", [
    (.5, 0., 2.), (1., 3., -1.), (0., 1., 2.),
    (3., 1., -1.), (1., 0., 2.), (.5, 3., -.4),
])
def test_moving_front_rankine_hugoniot_and_entropy(left, right, speed):
    assert flux(right) - flux(left) - speed * (right - left) == pytest.approx(0.)
    for level in (0., .25, .5, 1., 2., 3.):
        assert entropy_jump(left, right, speed, level) <= 1.e-14


def test_free_arrival_closure_is_a_strict_entropy_shock_not_only_contacts():
    patch = ConstrainedRiemannPatch(FD, .5, 0., 0.)
    np.testing.assert_allclose([patch.density(x, 5.) for x in (-2.1, -1.9)], [.5, 3.])
    assert entropy_jump(.5, 3., -.4, 1.) < 0.
    assert patch.inventory(-10., 0., 5.) == pytest.approx(10.)


def test_homogeneous_entropy_is_not_imposed_across_active_signal():
    # The stationary (jam,vacuum) jump is selected by the point constraint.
    assert entropy_jump(3., 0., 0., 1.) == 4.
    patch = ConstrainedRiemannPatch(FD, 1., 1., 0.)
    assert patch.traces(1.) == pytest.approx((3., 0.))
    assert flux(patch.traces(1.)[0]) == flux(patch.traces(1.)[1]) == 0.


def test_actual_project_units_for_free_source_and_empty_red():
    fd = TriangularFundamentalDiagram(125. / 9., 25. / 6., 3. / 20.)
    source = free_flow_source_patch(fd, 75. / 416.)
    assert source.inventory(0., 250., 10.) == pytest.approx(750. / 416.)
    assert source.density(100., 10.) == pytest.approx(27. / 2080.)
    red = ConstrainedRiemannPatch(fd, 0., 0., 0.)
    assert red.inventory(-250., 250., 10.) == 0.


def test_initial_state_and_interface_value_are_not_confused_with_right_time_trace():
    patch = ConstrainedRiemannPatch(FD, 1., 1., 0.)
    np.testing.assert_allclose([patch.density(x, 0.) for x in (-.01, .01)], [1., 1.])
    assert patch.density(0., 2., interface_side="left") == 3.
    assert patch.density(0., 2., interface_side="right") == 0.
    with pytest.raises(ValueError, match="side"):
        patch.density(0., 2.)


@pytest.mark.parametrize("left,right,capacity", [
    (1., 1., 0.), (3., 0., 2.), (.5, 0., 0.), (.5, 0., .25), (0., 0., 0.),
])
def test_exported_wave_fronts_match_physical_profiles(left, right, capacity):
    patch = ConstrainedRiemannPatch(FD, left, right, capacity)
    for front in patch.wave_fronts(2.):
        if front.side == "interface":
            assert front.position_m == front.speed_m_per_s == 0.
            continue
        assert front.position_m == pytest.approx(2. * front.speed_m_per_s)
        assert patch.density(front.position_m - .001, 2.) == pytest.approx(front.left_density)
        assert patch.density(front.position_m + .001, 2.) == pytest.approx(front.right_density)
        assert flux(front.right_density) - flux(front.left_density) == pytest.approx(
            front.speed_m_per_s * (front.right_density - front.left_density)
        )
        assert entropy_jump(front.left_density, front.right_density,
                            front.speed_m_per_s, 1.) <= 1.e-14
