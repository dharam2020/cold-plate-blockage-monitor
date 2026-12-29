import numpy as np
import pytest

from manifold_monitor.actions import ActionKind, recommend
from manifold_monitor.config import Fluid, ThermalModel
from manifold_monitor.detector import BlockageDetector, BranchState, BranchStatus
from manifold_monitor.simulate import Scenario, generate


def run_detector(sc):
    samples, truth = generate(sc)
    det = BlockageDetector(sc.n_branches)
    reports = [det.update(s) for s in samples]
    return samples, truth, det, reports


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_healthy_manifold_raises_no_alert(seed):
    _, _, _, reports = run_detector(Scenario(blocked=None, hours=7 * 24, seed=seed))
    worst = max(int(b.state) for r in reports for b in r.branches)
    assert worst <= int(BranchState.NORMAL)
    assert not any(r.manifold_flag for r in reports)


@pytest.mark.parametrize("seed,branch", [(0, 6), (1, 2), (2, 11)])
def test_blocked_branch_is_localised_and_caught_before_chip_limit(seed, branch):
    sc = Scenario(blocked=branch, seed=seed)
    _, truth, _, reports = run_detector(sc)
    first_warn = next(i for i, r in enumerate(reports) if r.worst.state >= BranchState.WARNING)
    assert reports[first_warn].worst.index == branch
    # no other branch ever leaves NORMAL
    others = [b.state for r in reports for b in r.branches if b.index != branch]
    assert max(int(s) for s in others) <= int(BranchState.NORMAL)
    over = np.where(truth.chip_c[:, branch] > 80.0)[0]
    assert len(over) and first_warn < over[0] - 24 * 60        # at least a day earlier
    assert any(r.branches[branch].state == BranchState.ALARM for r in reports)


def test_loss_estimate_matches_truth_once_established():
    sc = Scenario(blocked=4, seed=3)
    _, truth, _, reports = run_detector(sc)
    est = reports[-1].branches[4].loss
    assert est == pytest.approx(truth.loss[-1, 4], abs=0.05)


def test_metered_flow_path_works_too():
    sc = Scenario(blocked=1, seed=4)
    samples, truth = generate(sc)
    rng = np.random.default_rng(0)
    det = BlockageDetector(sc.n_branches)
    for s, f in zip(samples, truth.flows):
        s.flow_lpm = f * (1 + 0.01 * rng.standard_normal(len(f)))
        rep = det.update(s)
    assert rep.branches[1].state == BranchState.ALARM


def test_common_restriction_flags_manifold_not_branches():
    sc = Scenario(blocked=None, common_restriction=1.8, hours=10 * 24, seed=5)
    _, _, _, reports = run_detector(sc)
    assert reports[-1].manifold_flag
    assert max(int(b.state) for b in reports[-1].branches) <= int(BranchState.NORMAL)


def test_power_steps_do_not_trigger_false_alerts():
    sc = Scenario(blocked=None, hours=5 * 24, seed=6, sensor_lag_s=240.0)  # slow sensors make steps worse
    _, _, _, reports = run_detector(sc)
    assert max(int(b.state) for r in reports for b in r.branches) <= int(BranchState.NORMAL)


def _status(state, loss, idx=0):
    return BranchStatus(idx, state, loss, 0.0)


KW = dict(power_w=5000.0, healthy_flow_lpm=7.5, t_in_c=35.0, limit_c=80.0,
          thermal=ThermalModel(), fluid=Fluid())


def test_actions_escalate_with_severity():
    assert recommend(_status(BranchState.NORMAL, 0.0), **KW).kind == ActionKind.NONE
    assert recommend(_status(BranchState.WATCH, 0.06), **KW).kind == ActionKind.MONITOR
    assert recommend(_status(BranchState.WARNING, 0.12), **KW).kind == ActionKind.INSPECT
    mid = recommend(_status(BranchState.ALARM, 0.66), **KW)
    assert mid.kind in (ActionKind.RAISE_PUMP, ActionKind.POWER_CAP)
    assert recommend(_status(BranchState.ALARM, 0.93), **KW).kind in (ActionKind.POWER_CAP, ActionKind.ISOLATE)


def test_power_cap_keeps_predicted_chip_below_limit():
    act = recommend(_status(BranchState.ALARM, 0.75), **KW)
    assert act.kind in (ActionKind.POWER_CAP, ActionKind.ISOLATE)
    from manifold_monitor.hotspot import predict_chip_temp
    t = predict_chip_temp(0.75 * act.details["power_cap_w"], 7.5 * 0.25, 35.0, ThermalModel(), Fluid())
    assert t <= 80.0 - 5.0 + 0.1


def test_peak_power_makes_the_limit_estimate_more_cautious():
    status = _status(BranchState.ALARM, 0.31)
    present = recommend(status, **KW)
    peaked = recommend(status, peak_power_w=6500.0, **KW)
    assert peaked.details["loss_at_limit"] < present.details["loss_at_limit"]
    assert peaked.details["margin_c"] < present.details["margin_c"]


def test_peak_below_present_power_is_ignored():
    status = _status(BranchState.ALARM, 0.31)
    a = recommend(status, **KW)
    b = recommend(status, peak_power_w=3000.0, **KW)
    assert a.details["loss_at_limit"] == b.details["loss_at_limit"]
