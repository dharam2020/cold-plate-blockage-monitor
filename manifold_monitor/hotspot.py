"""Chip temperature prediction and distance-to-limit calculations."""

from __future__ import annotations

from typing import Optional, Sequence

import numpy as np

from .config import Fluid, ThermalModel


def predict_chip_temp(heat_w: float, flow_lpm: float, t_in_c: float,
                      thermal: ThermalModel, fluid: Fluid) -> float:
    """Predicted chip temperature for a branch at a given flow."""
    flow = max(flow_lpm, 1e-6)
    d_coolant = heat_w / (fluid.mass_flow(flow) * fluid.cp)
    return t_in_c + d_coolant + heat_w * thermal.resistance(flow)


def loss_at_limit(power_w: float, healthy_flow_lpm: float, t_in_c: float, limit_c: float,
                  thermal: ThermalModel, fluid: Fluid) -> Optional[float]:
    """Fraction of flow capacity a branch can lose before the chip reaches ``limit_c``.

    Returns 0.0 if it is already over the limit and None if it never gets there
    within a 95 % loss.
    """
    heat = thermal.heat_to_liquid * power_w

    def temp(loss: float) -> float:
        return predict_chip_temp(heat, healthy_flow_lpm * (1.0 - loss), t_in_c, thermal, fluid)

    if temp(0.0) >= limit_c:
        return 0.0
    if temp(0.95) < limit_c:
        return None
    lo, hi = 0.0, 0.95
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        if temp(mid) < limit_c:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def max_power_for_limit(flow_lpm: float, t_in_c: float, limit_c: float,
                        thermal: ThermalModel, fluid: Fluid) -> float:
    """Highest electrical power that keeps the chip at or below ``limit_c`` at this flow."""
    def temp(p: float) -> float:
        return predict_chip_temp(thermal.heat_to_liquid * p, flow_lpm, t_in_c, thermal, fluid)

    lo, hi = 0.0, 20000.0
    if temp(hi) <= limit_c:
        return hi
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        if temp(mid) <= limit_c:
            lo = mid
        else:
            hi = mid
    return lo


def hours_to_limit(hours: Sequence[float], loss: Sequence[float], loss_limit: float,
                   window_h: float = 6.0) -> Optional[float]:
    """Hours until the loss trend reaches ``loss_limit``, or None if it is not rising.

    Fits a straight line to the last ``window_h`` hours of the smoothed loss.
    """
    t = np.asarray(hours, dtype=float)
    y = np.asarray(loss, dtype=float)
    if len(t) < 5:
        return None
    sel = t >= t[-1] - window_h
    if sel.sum() < 5:
        return None
    slope, _ = np.polyfit(t[sel], y[sel], 1)
    if slope <= 1e-6:
        return None
    remaining = loss_limit - y[-1]
    return max(0.0, remaining / slope)


def flow_for_limit(power_w: float, t_in_c: float, target_c: float,
                   thermal: ThermalModel, fluid: Fluid) -> Optional[float]:
    """Smallest branch flow (L/min) that keeps the chip at or below ``target_c``.

    Returns None if even 200 L/min is not enough (the target is below the supply temperature
    plus the fixed resistance drop).
    """
    heat = thermal.heat_to_liquid * power_w
    if predict_chip_temp(heat, 200.0, t_in_c, thermal, fluid) > target_c:
        return None
    lo, hi = 0.05, 200.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if predict_chip_temp(heat, mid, t_in_c, thermal, fluid) > target_c:
            lo = mid
        else:
            hi = mid
    return hi
