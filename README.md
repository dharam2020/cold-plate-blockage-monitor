# Cold plate blockage monitor

Finds a partly blocked cold plate in a liquid-cooled rack, sizes the flow lost, and predicts when
the chip will reach its temperature limit. Written for parallel cold-plate branches fed from one
manifold, such as a rack or row of direct-to-chip cooled servers.

**Live simulator:** https://dharam2020.github.io/cold-plate-blockage-monitor/
Pick which of twelve branches clogs, then drag the time slider.

## The idea

A blocked cold plate takes less flow than its neighbours. Without per-branch flow meters, each
branch's flow can be inferred from server power and return temperature. Comparing a branch with the
median branch cancels pump speed and fluid changes, so only a real change in that branch shows.
A smoothed estimate gives severity, and a CUSUM statistic gives early notice of slow drift.
Pressure drop divided by flow squared is tracked separately to tell a shared restriction (filter,
strainer, header) from a single blocked plate.

From the estimated loss the code predicts chip temperature, the loss at which the chip reaches its
limit, and the hours remaining at the current trend, then suggests a response: inspect, raise pump
speed, cap server power, or isolate the branch.

## Result on simulated data

Twelve branches, one blockage growing to 70 % loss over five days, 0.1 K temperature noise:

| Event | Hour |
|---|---|
| Blockage starts | 48 |
| Detector flags the correct branch (about 4 % loss) | 60 |
| Alarm (25 % loss) | 100 |
| Chip would cross 80 °C | 138 |

No alerts on healthy branches across the test seeds. A common restriction is flagged at the manifold
without blaming a branch. The code is tested with `pytest` (20 tests).

## Run it

```
pip install -e .[dev]
python -m manifold_monitor.demo --plot
pytest
```

```python
from manifold_monitor import BlockageDetector, BranchState, Sample, recommend

detector = BlockageDetector(n_branches=12)
report = detector.update(Sample(time_s=t, t_in_c=supply_c, t_out_c=return_c_array, power_w=power_w_array))
```

The first day or so of readings is used to learn each branch's healthy flow share, so the system must
be healthy when the detector starts.

## Layout

| Path | Contents |
|---|---|
| `manifold_monitor/` | Python package: estimator, detector, hotspot model, actions, simulator |
| `tests/` | Unit and scenario tests |
| `index.html`, `app.js`, `model.js`, `charts.js`, `style.css` | Browser simulator (plain HTML and JavaScript, served by GitHub Pages) |

## Limits

- Everything shown here is simulated. Nothing has been validated on a real loop.
- Simulated temperature sensors are cleaner than many real ones. Quantised or biased sensors slow
  detection; flow meters on a few critical rows remove that dependence.
- Time to the chip limit is a first-order estimate. It uses the highest power the branch drew in the
  last 24 hours and a straight-line trend of the smoothed loss. In five test seeds it was within about
  25 hours of the true crossing once the loss was above 20 %; at 10 % loss it can be much further off,
  and a heavier workload than the last day's peak makes it optimistic.
- The chip temperature model is lumped and needs calibrating for the actual cold plate.
- Recommendations are advisory. Do not connect them to pumps or power limits without site-specific
  interlocks and review.
