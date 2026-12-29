"""Run the detector on a simulated blockage and print a timeline.

    python -m manifold_monitor.demo            # blockage on branch 6
    python -m manifold_monitor.demo --plot     # also write demo.png (needs matplotlib)
"""

from __future__ import annotations

import argparse

import numpy as np

from .actions import recommend
from .config import Fluid, ThermalModel
from .detector import BlockageDetector, BranchState
from .simulate import Scenario, generate

CHIP_LIMIT_C = 80.0


def run(sc: Scenario, limit_c: float = CHIP_LIMIT_C):
    thermal, fluid = ThermalModel(), Fluid()
    samples, truth = generate(sc, thermal, fluid)
    det = BlockageDetector(sc.n_branches, fluid)
    first = {s: None for s in (BranchState.WATCH, BranchState.WARNING, BranchState.ALARM)}
    false_alarms = set()
    reports, actions, seen_actions = [], [], set()
    for k, smp in enumerate(samples):
        rep = det.update(smp)
        reports.append(rep)
        for b in rep.branches:
            if b.state >= BranchState.WATCH and b.index != sc.blocked:
                false_alarms.add(b.index)
        if sc.blocked is not None:
            st = rep.branches[sc.blocked]
            for s in first:
                if first[s] is None and st.state >= s:
                    first[s] = smp.time_s / 3600.0
            if st.state >= BranchState.WARNING and k % 60 == 0:
                lo = max(0, k - 1439)
                peak = float(max(x.power_w[sc.blocked] for x in samples[lo:k + 1]))
                act = recommend(
                    st, power_w=float(smp.power_w[sc.blocked]), peak_power_w=peak,
                    healthy_flow_lpm=float(det.healthy_flow_lpm[sc.blocked]), t_in_c=smp.t_in_c,
                    limit_c=limit_c, thermal=thermal, fluid=fluid, history=det.history(sc.blocked))
                if act.kind not in seen_actions:
                    seen_actions.add(act.kind)
                    actions.append((smp.time_s / 3600.0, act))
    over = None
    if sc.blocked is not None:
        idx = np.where(truth.chip_c[:, sc.blocked] > limit_c)[0]
        over = truth.time_s[idx[0]] / 3600.0 if len(idx) else None
    return samples, truth, reports, first, over, false_alarms, actions


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plot", action="store_true")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--temp-noise", type=float, default=0.10, help="return/supply sensor noise, K")
    args = ap.parse_args()
    sc = Scenario(seed=args.seed, temp_noise_k=args.temp_noise)
    samples, truth, reports, first, over, fa, actions = run(sc)
    print(f"Blockage on branch {sc.blocked}: starts at {sc.onset_h:.0f} h, reaches {sc.final_loss:.0%} loss at {sc.onset_h + sc.ramp_h:.0f} h")
    for s, t in first.items():
        print(f"  first {s.name:<8}: " + ("never" if t is None else f"{t:6.1f} h"))
    print(f"  chip over {CHIP_LIMIT_C:.0f} C : " + ("never" if over is None else f"{over:6.1f} h"))
    if over is not None and first[BranchState.WARNING] is not None:
        print(f"  warning came {over - first[BranchState.WARNING]:.1f} h before the chip limit")
    print(f"  false alarms on other branches: {sorted(fa) or 'none'}")
    print("  first time each action was recommended:")
    for t, act in actions:
        print(f"  {t:6.1f} h  [{act.kind.value}] {act.message}")
    if args.plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        h = truth.time_s / 3600.0
        b = sc.blocked
        fig, ax = plt.subplots(3, 1, figsize=(9, 8), sharex=True)
        ax[0].plot(h, truth.loss[:, b] * 100, label="true loss")
        ax[0].plot(h, [r.branches[b].loss * 100 for r in reports], label="estimated loss")
        ax[0].set_ylabel("Flow capacity lost (%)"); ax[0].legend()
        ax[1].plot(h, [int(r.branches[b].state) for r in reports], drawstyle="steps-post")
        ax[1].set_yticks(range(5), [s.name for s in BranchState]); ax[1].set_ylabel("Detector state")
        ax[2].plot(h, truth.chip_c[:, b]); ax[2].axhline(CHIP_LIMIT_C, ls="--", color="gray")
        ax[2].set_ylabel("Chip temp (C)"); ax[2].set_xlabel("Hours")
        fig.tight_layout(); fig.savefig("demo.png", dpi=110)
        print("  wrote demo.png")


if __name__ == "__main__":
    main()
