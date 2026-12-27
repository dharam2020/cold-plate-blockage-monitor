import numpy as np
import pytest

from manifold_monitor.config import Fluid, ThermalModel
from manifold_monitor.estimator import estimate_flows, flow_share
from manifold_monitor.hotspot import (flow_for_limit, hours_to_limit, loss_at_limit,
                                      max_power_for_limit, predict_chip_temp)
from manifold_monitor.hydraulics import flows_at_dp, k_after_loss, solve_parallel
from manifold_monitor.types import Sample

FLUID, THERMAL = Fluid(), ThermalModel()


def test_parallel_split_conserves_flow_and_pressure():
    k = np.array([1.0, 1.2, 0.9, 1.5])
    flows, dp = solve_parallel(k, 40.0)
    assert flows.sum() == pytest.approx(40.0)
    assert np.allclose(k * flows ** 2, dp)


def test_loss_definition_matches_flow_ratio():
    k0 = np.array([1.0, 1.0])
    k = np.array([k_after_loss(1.0, 0.3), 1.0])
    ratio = flows_at_dp(k, 10.0)[0] / flows_at_dp(k0, 10.0)[0]
    assert ratio == pytest.approx(0.7)


def test_heat_balance_recovers_flow_and_eta_cancels_in_share():
    true_flow = np.array([7.0, 8.0, 7.5, 6.0, 7.2])
    power = np.full(5, 5000.0)
    eta = 0.78
    dt = eta * power / (FLUID.mass_flow(true_flow) * FLUID.cp)
    s = Sample(0.0, 35.0, 35.0 + dt, power)
    est = estimate_flows(s, FLUID, heat_to_liquid=0.75, min_delta_t_k=3.0, min_power_w=500.0)
    assert np.allclose(est / true_flow, 0.75 / eta)              # constant factor error
    assert np.allclose(flow_share(est), flow_share(true_flow))   # which cancels in the share


def test_low_delta_t_is_rejected():
    s = Sample(0.0, 35.0, np.array([35.5, 45.0, 45.0, 45.0]), np.full(4, 5000.0))
    est = estimate_flows(s, FLUID, 0.75, 3.0, 500.0)
    assert np.isnan(est[0]) and np.isfinite(est[1:]).all()


def test_chip_temperature_rises_as_flow_falls():
    temps = [predict_chip_temp(3900, f, 35.0, THERMAL, FLUID) for f in (8, 6, 4, 2)]
    assert temps == sorted(temps)


def test_loss_at_limit_is_consistent_and_ordered():
    lim = 80.0
    low = loss_at_limit(4000, 7.5, 35.0, lim, THERMAL, FLUID)
    high = loss_at_limit(6000, 7.5, 35.0, lim, THERMAL, FLUID)
    assert 0 < high < low < 1
    heat = THERMAL.heat_to_liquid * 5000
    loss = loss_at_limit(5000, 7.5, 35.0, lim, THERMAL, FLUID)
    assert predict_chip_temp(heat, 7.5 * (1 - loss), 35.0, THERMAL, FLUID) == pytest.approx(lim, abs=1e-3)


def test_flow_and_power_limits_invert_the_model():
    flow = flow_for_limit(5000, 35.0, 75.0, THERMAL, FLUID)
    assert predict_chip_temp(THERMAL.heat_to_liquid * 5000, flow, 35.0, THERMAL, FLUID) == pytest.approx(75.0, abs=1e-3)
    p = max_power_for_limit(4.0, 35.0, 75.0, THERMAL, FLUID)
    assert predict_chip_temp(THERMAL.heat_to_liquid * p, 4.0, 35.0, THERMAL, FLUID) == pytest.approx(75.0, abs=1e-2)


def test_hours_to_limit_linear_trend_and_flat_trend():
    h = np.linspace(0, 6, 60)
    assert hours_to_limit(h, 0.05 * h, 0.5) == pytest.approx((0.5 - 0.3) / 0.05, rel=1e-3)
    assert hours_to_limit(h, np.full_like(h, 0.1), 0.5) is None
