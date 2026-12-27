"""Online blockage detector for parallel cold-plate branches.

Each branch's flow share (its flow divided by the median branch) is compared with the share
it had during a commissioning window. A fall in that ratio means the branch is taking less
flow than its peers, which is what a partly blocked cold plate looks like. A smoothed estimate
gives the severity and a CUSUM statistic gives early notice of small, persistent drifts.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Deque, List, Optional, Tuple

import numpy as np

from .config import DetectorConfig, Fluid
from .estimator import estimate_flows, flow_share
from .types import Sample


class BranchState(IntEnum):
    BASELINE = 0
    NORMAL = 1
    WATCH = 2
    WARNING = 3
    ALARM = 4


@dataclass
class BranchStatus:
    index: int
    state: BranchState
    loss: float        # estimated fraction of flow capacity lost, 0 means healthy
    cusum: float       # drift statistic, in log units


@dataclass
class Report:
    time_s: float
    branches: List[BranchStatus]
    manifold_ratio: Optional[float] = None   # dp/Q^2 relative to baseline
    manifold_flag: bool = False

    @property
    def worst(self) -> BranchStatus:
        return max(self.branches, key=lambda b: (int(b.state), b.loss))


class BlockageDetector:
    def __init__(self, n_branches: int, fluid: Fluid = Fluid(),
                 config: DetectorConfig = DetectorConfig(), history_len: int = 4320):
        self.n = n_branches
        self.fluid = fluid
        self.cfg = config
        self._buf: List[np.ndarray] = []
        self._flow_buf: List[np.ndarray] = []
        self._man_buf: List[float] = []
        self._baseline: Optional[np.ndarray] = None
        self._healthy_flow: Optional[np.ndarray] = None
        self._man_baseline: Optional[float] = None
        self._ewma = np.zeros(n_branches)
        self._cusum = np.zeros(n_branches)
        self._state = np.full(n_branches, int(BranchState.BASELINE))
        self._pending = np.zeros(n_branches, dtype=int)
        self._settle = np.zeros(n_branches, dtype=int)
        self._prev_power: Optional[np.ndarray] = None
        self._man_ewma: Optional[float] = None
        self._times: Deque[float] = deque(maxlen=history_len)
        self._loss_hist: List[Deque[float]] = [deque(maxlen=history_len) for _ in range(n_branches)]
        self._last: Optional[Report] = None

    # ------------------------------------------------------------------ public
    @property
    def healthy_flow_lpm(self) -> Optional[np.ndarray]:
        """Per-branch flow measured or estimated during the baseline window."""
        return self._healthy_flow

    def history(self, branch: int) -> Tuple[np.ndarray, np.ndarray]:
        """(hours, smoothed loss) for a branch, oldest first."""
        return np.asarray(self._times) / 3600.0, np.asarray(self._loss_hist[branch])

    def update(self, sample: Sample) -> Report:
        flows = self._usable_flows(sample)
        share = flow_share(flows)
        if not np.isfinite(share).any():
            return self._last or self._report(sample.time_s)
        if self._baseline is None:
            self._collect_baseline(sample, flows, share)
            self._last = self._report(sample.time_s)
            return self._last

        cfg = self.cfg
        x = np.log(share / self._baseline)
        ok = np.isfinite(x)
        self._ewma[ok] += cfg.ewma_alpha * (x[ok] - self._ewma[ok])
        self._cusum[ok] = np.minimum(
            np.maximum(0.0, self._cusum[ok] - x[ok] - cfg.cusum_slack), 3.0 * cfg.cusum_limit)
        loss = np.clip(1.0 - np.exp(self._ewma), 0.0, 0.99)
        self._cusum[loss < 0.5 * cfg.watch_loss] = 0.0
        self._update_states(loss)
        self._update_manifold(sample, flows)

        self._times.append(sample.time_s)
        for i in range(self.n):
            self._loss_hist[i].append(float(loss[i]))
        self._last = self._report(sample.time_s, loss)
        return self._last

    # ----------------------------------------------------------------- helpers
    def _usable_flows(self, sample: Sample) -> np.ndarray:
        """Flow estimates with samples taken just after a power step removed."""
        cfg = self.cfg
        power = np.asarray(sample.power_w, dtype=float)
        if self._prev_power is not None:
            rel = np.abs(power - self._prev_power) / np.maximum(self._prev_power, 1.0)
            self._settle[rel > cfg.power_step_frac] = cfg.settle_samples
        self._prev_power = power.copy()
        flows = estimate_flows(sample, self.fluid, cfg.heat_to_liquid, cfg.min_delta_t_k, cfg.min_power_w)
        flows[self._settle > 0] = np.nan
        self._settle = np.maximum(self._settle - 1, 0)
        return flows

    def _collect_baseline(self, sample: Sample, flows: np.ndarray, share: np.ndarray) -> None:
        if np.isfinite(share).all():
            self._buf.append(share)
            self._flow_buf.append(flows)
            man = self._manifold_ratio(sample, flows)
            if man is not None:
                self._man_buf.append(man)
        if len(self._buf) >= self.cfg.baseline_samples:
            self._baseline = np.median(np.vstack(self._buf), axis=0)
            self._healthy_flow = np.median(np.vstack(self._flow_buf), axis=0)
            if self._man_buf:
                self._man_baseline = float(np.median(self._man_buf))
            self._buf, self._flow_buf, self._man_buf = [], [], []
            self._state[:] = int(BranchState.NORMAL)

    def _level(self, loss: float, cusum: float, scale: float) -> BranchState:
        c = self.cfg
        if loss >= c.alarm_loss * scale:
            return BranchState.ALARM
        if loss >= c.warn_loss * scale or cusum >= c.cusum_limit * scale:
            return BranchState.WARNING
        if loss >= c.watch_loss * scale:
            return BranchState.WATCH
        return BranchState.NORMAL

    def _update_states(self, loss: np.ndarray) -> None:
        for i in range(self.n):
            cur = int(self._state[i])
            up = int(self._level(loss[i], self._cusum[i], 1.0))
            down = int(self._level(loss[i], self._cusum[i], 0.8))
            if up > cur:
                self._pending[i] += 1
                if self._pending[i] >= self.cfg.persist_samples:
                    self._state[i] = up
                    self._pending[i] = 0
            else:
                self._pending[i] = 0
                if down < cur:
                    self._state[i] = down

    def _manifold_ratio(self, sample: Sample, flows: np.ndarray) -> Optional[float]:
        if sample.dp_kpa is None:
            return None
        total = sample.total_flow_lpm
        if total is None:
            if not np.isfinite(flows).all():
                return None
            total = float(flows.sum())
        return float(sample.dp_kpa) / (total ** 2) if total > 0 else None

    def _update_manifold(self, sample: Sample, flows: np.ndarray) -> None:
        r = self._manifold_ratio(sample, flows)
        if r is None or self._man_baseline is None:
            return
        rel = r / self._man_baseline
        self._man_ewma = rel if self._man_ewma is None else self._man_ewma + self.cfg.ewma_alpha * (rel - self._man_ewma)

    def _report(self, time_s: float, loss: Optional[np.ndarray] = None) -> Report:
        loss = np.zeros(self.n) if loss is None else loss
        branches = [BranchStatus(i, BranchState(int(self._state[i])), float(loss[i]), float(self._cusum[i]))
                    for i in range(self.n)]
        flag = self._man_ewma is not None and self._man_ewma >= self.cfg.manifold_alarm_ratio
        return Report(time_s, branches, self._man_ewma, bool(flag))
