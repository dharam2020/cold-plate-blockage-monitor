"""Branch flow estimation and peer-relative flow share."""

from __future__ import annotations

import numpy as np

from .config import Fluid
from .types import Sample


def estimate_flows(sample: Sample, fluid: Fluid, heat_to_liquid: float,
                   min_delta_t_k: float, min_power_w: float) -> np.ndarray:
    """Branch flows in L/min. Entries are NaN where the estimate is unreliable.

    Uses metered flow when available. Otherwise applies the heat balance
    m = eta * P / (cp * dT). The factor ``heat_to_liquid`` is the same for every branch,
    so any error in it cancels in ``flow_share`` and in the learned baseline.
    """
    if sample.flow_lpm is not None:
        return np.asarray(sample.flow_lpm, dtype=float).copy()
    dt = np.asarray(sample.t_out_c, dtype=float) - sample.t_in_c
    power = np.asarray(sample.power_w, dtype=float)
    ok = (dt >= min_delta_t_k) & (power >= min_power_w)
    safe_dt = np.where(ok, dt, np.nan)
    mass_flow = heat_to_liquid * power / (fluid.cp * safe_dt)
    return fluid.lpm(mass_flow)


def flow_share(flows: np.ndarray) -> np.ndarray:
    """Each branch's flow relative to the median branch.

    Dividing by the median removes pump speed, viscosity and common-mode drift, so only
    a branch that differs from its peers moves. Returns all-NaN if fewer than half of the
    branches have a valid estimate.
    """
    valid = np.isfinite(flows)
    if valid.sum() < max(3, len(flows) // 2):
        return np.full_like(flows, np.nan, dtype=float)
    return flows / np.nanmedian(flows)
