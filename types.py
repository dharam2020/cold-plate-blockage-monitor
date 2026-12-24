"""Input record for one scan of the manifold."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np


@dataclass
class Sample:
    """One time step of measurements from a rack or row manifold.

    Per-branch arrays have one entry per cold-plate branch (usually one per server).

    Attributes:
        time_s: Timestamp in seconds.
        t_in_c: Coolant supply temperature at the manifold inlet, degC.
        t_out_c: Coolant return temperature per branch, degC.
        power_w: Electrical power per branch (from the BMC or a PDU), W.
        dp_kpa: Supply-to-return differential pressure across the manifold, kPa. Optional.
        total_flow_lpm: Total manifold flow, L/min. Optional.
        flow_lpm: Per-branch flow from meters, L/min. Optional; if given it is used
            instead of the heat-balance estimate.
        t_chip_c: Per-branch chip temperature, degC. Optional; only used for reporting.
    """

    time_s: float
    t_in_c: float
    t_out_c: np.ndarray
    power_w: np.ndarray
    dp_kpa: Optional[float] = None
    total_flow_lpm: Optional[float] = None
    flow_lpm: Optional[np.ndarray] = None
    t_chip_c: Optional[np.ndarray] = None
