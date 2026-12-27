"""Turn a branch status into a recommended action."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Optional, Tuple

import numpy as np

from .config import Fluid, ThermalModel
from .detector import BranchState, BranchStatus
from .hotspot import (flow_for_limit, hours_to_limit, loss_at_limit,
                      max_power_for_limit, predict_chip_temp)
from .hydraulics import pump_power_ratio


class ActionKind(Enum):
    NONE = "none"
    MONITOR = "monitor"
    INSPECT = "inspect"
    RAISE_PUMP = "raise_pump"
    POWER_CAP = "power_cap"
    ISOLATE = "isolate"


@dataclass
class Action:
    kind: ActionKind
    message: str
    details: Dict[str, float] = field(default_factory=dict)


def recommend(status: BranchStatus, *, power_w: float, healthy_flow_lpm: float, t_in_c: float,
              limit_c: float, thermal: ThermalModel = ThermalModel(), fluid: Fluid = Fluid(),
              margin_c: float = 5.0, max_speed_ratio: float = 1.15,
              history: Optional[Tuple[np.ndarray, np.ndarray]] = None) -> Action:
    """Choose a response for one branch.

    Escalation order once the chip is within ``margin_c`` of its limit, or the branch is in ALARM:
    raise pump speed if that restores enough flow within ``max_speed_ratio``; otherwise cap the
    server power; if the cap would remove most of the load, isolate the branch.
    """
    if status.state in (BranchState.BASELINE, BranchState.NORMAL):
        return Action(ActionKind.NONE, "Branch healthy.")

    flow_now = healthy_flow_lpm * (1.0 - status.loss)
    heat = thermal.heat_to_liquid * power_w
    temp_now = predict_chip_temp(heat, flow_now, t_in_c, thermal, fluid)
    margin_now = limit_c - temp_now
    lim_loss = loss_at_limit(power_w, healthy_flow_lpm, t_in_c, limit_c, thermal, fluid)
    eta_h = None
    if history is not None and lim_loss is not None:
        eta_h = hours_to_limit(history[0], history[1], lim_loss)
    info = {"loss": status.loss, "predicted_chip_c": temp_now, "margin_c": margin_now}
    if lim_loss is not None:
        info["loss_at_limit"] = lim_loss
    if eta_h is not None:
        info["hours_to_limit"] = eta_h

    if status.state == BranchState.WATCH:
        return Action(ActionKind.MONITOR, f"Branch {status.index}: flow share down {status.loss:.0%}. Log and review at next visit.", info)

    if margin_now > margin_c:
        eta = f", about {eta_h:.0f} h to the chip limit at the current trend" if eta_h is not None else ""
        urgency = "Inspect or flush soon" if status.state == BranchState.ALARM else "Schedule inspection or flush"
        return Action(ActionKind.INSPECT,
                      f"Branch {status.index}: flow capacity down {status.loss:.0%}{eta}. {urgency}.", info)

    target = limit_c - margin_c
    need = flow_for_limit(power_w, t_in_c, target, thermal, fluid)
    if need is not None:
        speed = need / max(flow_now, 1e-6)
        if speed <= max_speed_ratio:
            info.update(speed_ratio=speed, pump_power_ratio=pump_power_ratio(speed))
            return Action(ActionKind.RAISE_PUMP,
                          f"Branch {status.index}: raise pump speed by {speed - 1:.0%} "
                          f"(pump power x{pump_power_ratio(speed):.2f}) to hold the chip {margin_c:.0f} K below its limit.", info)
    cap = max_power_for_limit(flow_now, t_in_c, target, thermal, fluid)
    frac = cap / power_w if power_w > 0 else 0.0
    info.update(power_cap_w=cap, power_cap_fraction=frac)
    if frac >= 0.3:
        return Action(ActionKind.POWER_CAP,
                      f"Branch {status.index}: cap server power at {cap:.0f} W ({frac:.0%} of present) "
                      f"and schedule a flush.", info)
    return Action(ActionKind.ISOLATE,
                  f"Branch {status.index}: cooling cannot support more than {frac:.0%} of present load. "
                  f"Migrate workload and isolate the branch.", info)
