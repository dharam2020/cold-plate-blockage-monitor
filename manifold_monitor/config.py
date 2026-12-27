"""Configuration and physical property containers."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Fluid:
    """Coolant properties. Defaults are for 25 % propylene glycol near 40 degC."""

    density: float = 1020.0  # kg/m3
    cp: float = 3900.0       # J/(kg K)

    def mass_flow(self, lpm: float) -> float:
        """kg/s from L/min."""
        return lpm * self.density / 60000.0

    def lpm(self, mass_flow: float) -> float:
        """L/min from kg/s."""
        return mass_flow / self.density * 60000.0


@dataclass(frozen=True)
class ThermalModel:
    """Lumped model of one cold plate, used to predict chip temperature.

    T_chip = T_in + dT_coolant + Q_heat * R(flow)
    R(flow) = r_fixed + r_conv_nominal * (q_nominal_lpm / flow) ** flow_exponent

    The parameters should be calibrated per cold-plate model from bench data.
    """

    r_fixed: float = 0.0025         # K/W: spreading, TIM and wall conduction (branch-equivalent)
    r_conv_nominal: float = 0.0018  # K/W: convective term at nominal flow
    q_nominal_lpm: float = 7.5      # L/min
    flow_exponent: float = 0.5
    heat_to_liquid: float = 0.75    # fraction of electrical power captured by the liquid loop

    def resistance(self, flow_lpm: float) -> float:
        flow = max(flow_lpm, 1e-6)
        return self.r_fixed + self.r_conv_nominal * (self.q_nominal_lpm / flow) ** self.flow_exponent


@dataclass(frozen=True)
class DetectorConfig:
    """Tuning of the blockage detector. Times are in samples."""

    baseline_samples: int = 1440     # valid samples used to learn each branch's healthy flow share
    ewma_alpha: float = 0.02         # smoothing of the log flow-share ratio
    watch_loss: float = 0.05         # fraction of flow capacity lost
    warn_loss: float = 0.10
    alarm_loss: float = 0.25
    persist_samples: int = 30        # a threshold must hold this long before the state rises
    cusum_slack: float = 0.01        # ignored drift per sample (log units)
    cusum_limit: float = 4.0         # CUSUM statistic that triggers a warning
    min_delta_t_k: float = 3.0       # below this the heat balance is too noisy to use
    min_power_w: float = 500.0
    settle_samples: int = 3          # samples ignored after a power step
    power_step_frac: float = 0.08    # relative power change that counts as a step
    heat_to_liquid: float = 0.75
    manifold_alarm_ratio: float = 1.20  # dp / flow^2 rise over baseline that flags a common restriction
