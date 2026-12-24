"""Synthetic manifold data for testing and tuning. Not used by the detector itself."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

import numpy as np

from .config import Fluid, ThermalModel
from .hotspot import predict_chip_temp
from .hydraulics import k_after_loss, solve_parallel
from .types import Sample


@dataclass
class Scenario:
    n_branches: int = 12
    blocked: Optional[int] = 6          # branch index, or None for a healthy run
    onset_h: float = 48.0
    ramp_h: float = 120.0               # time from onset to final_loss
    final_loss: float = 0.70
    common_restriction: float = 1.0     # final resistance multiplier on every branch (e.g. a clogged strainer)
    hours: float = 14 * 24
    dt_s: float = 60.0
    t_in_c: float = 35.0
    design_dt_k: float = 10.0
    mean_power_w: float = 5000.0
    k_spread: float = 0.10              # branch-to-branch resistance variation
    heat_to_liquid_true: float = 0.78   # the detector assumes a different value on purpose
    sensor_lag_s: float = 60.0
    temp_noise_k: float = 0.10
    power_noise: float = 0.01
    seed: int = 0


@dataclass
class Truth:
    time_s: np.ndarray
    loss: np.ndarray        # (T, N) true capacity loss
    chip_c: np.ndarray      # (T, N) true chip temperature
    flows: np.ndarray       # (T, N) true branch flows


def generate(sc: Scenario, thermal: ThermalModel = ThermalModel(), fluid: Fluid = Fluid()):
    """Return (samples, truth)."""
    rng = np.random.default_rng(sc.seed)
    n = sc.n_branches
    steps = int(sc.hours * 3600 / sc.dt_s)
    k0 = 1.0 * (1.0 + sc.k_spread * rng.standard_normal(n))
    base_power = sc.mean_power_w * (1.0 + 0.15 * (2 * rng.random(n) - 1))
    level = np.ones(n)
    next_change = rng.exponential(6 * 3600 / sc.dt_s, n)
    total_heat = sc.heat_to_liquid_true * base_power.sum()
    total_flow = total_heat / (fluid.cp * sc.design_dt_k) / fluid.density * 60000.0
    t_out_state = np.full(n, sc.t_in_c + sc.design_dt_k)
    alpha = min(1.0, sc.dt_s / sc.sensor_lag_s)

    samples: List[Sample] = []
    loss_t = np.zeros((steps, n)); chip_t = np.zeros((steps, n)); flow_t = np.zeros((steps, n))
    for s in range(steps):
        t = s * sc.dt_s
        h = t / 3600.0
        for i in np.where(next_change <= s)[0]:                       # workload changes
            level[i] = np.clip(1.0 + 0.15 * rng.standard_normal(), 0.5, 1.2)
            next_change[i] = s + rng.exponential(6 * 3600 / sc.dt_s)
        diurnal = 1.0 + 0.08 * np.sin(2 * np.pi * (h - 8) / 24)
        power = base_power * level * diurnal * (1 + 0.02 * rng.standard_normal(n))
        loss = np.zeros(n)
        frac = min(1.0, max(0.0, (h - sc.onset_h) / sc.ramp_h))
        if sc.blocked is not None:
            loss[sc.blocked] = sc.final_loss * frac ** 1.2
        k = np.array([k_after_loss(k0[i], loss[i]) for i in range(n)]) * (1.0 + (sc.common_restriction - 1.0) * frac)
        flows, dp = solve_parallel(k, total_flow)
        heat = sc.heat_to_liquid_true * power
        t_ss = sc.t_in_c + heat / (fluid.mass_flow(1.0) * flows * fluid.cp)
        t_out_state += alpha * (t_ss - t_out_state)
        chip = np.array([predict_chip_temp(heat[i], flows[i], sc.t_in_c, thermal, fluid) for i in range(n)])
        samples.append(Sample(
            time_s=t,
            t_in_c=sc.t_in_c + 0.05 * rng.standard_normal(),
            t_out_c=t_out_state + sc.temp_noise_k * rng.standard_normal(n),
            power_w=power * (1 + sc.power_noise * rng.standard_normal(n)),
            dp_kpa=dp * (1 + 0.01 * rng.standard_normal()),
            total_flow_lpm=total_flow * (1 + 0.01 * rng.standard_normal()),
            t_chip_c=chip + 0.3 * rng.standard_normal(n),
        ))
        loss_t[s], chip_t[s], flow_t[s] = loss, chip, flows
    return samples, Truth(np.arange(steps) * sc.dt_s, loss_t, chip_t, flow_t)
