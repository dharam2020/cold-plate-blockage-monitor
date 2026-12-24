"""Hydraulics of parallel branches with quadratic resistance, dP = K * Q^2."""

from __future__ import annotations

import numpy as np


def flows_at_dp(k: np.ndarray, dp_kpa: float) -> np.ndarray:
    """Branch flows (L/min) for a common pressure difference."""
    return np.sqrt(dp_kpa / np.asarray(k, dtype=float))


def solve_parallel(k: np.ndarray, total_flow_lpm: float) -> tuple[np.ndarray, float]:
    """Split a fixed total flow across parallel branches.

    Returns (branch flows in L/min, common pressure difference in kPa).
    """
    k = np.asarray(k, dtype=float)
    inv = 1.0 / np.sqrt(k)
    flows = total_flow_lpm * inv / inv.sum()
    dp = float(k[0] * flows[0] ** 2)
    return flows, dp


def k_after_loss(k0: float, loss: float) -> float:
    """Resistance of a branch that has lost a fraction ``loss`` of its flow capacity."""
    if not 0.0 <= loss < 1.0:
        raise ValueError("loss must be in [0, 1)")
    return k0 / (1.0 - loss) ** 2


def pump_power_ratio(speed_ratio: float) -> float:
    """Pump power relative to the current point after a speed change (affinity laws)."""
    return speed_ratio ** 3
