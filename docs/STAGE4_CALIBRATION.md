# Stage 4 step B: placebo calibration and baselines under protocol v0.2

No API calls. Placebos: 300 pure-noise signals + 300 random feature expressions, dev sample only (`calibrate`, file
`runs/calibration/placebo_dev_v0.2.json`). v0.1 numbers from the live folder's `runs/calibration/placebo_dev.json` (300 + 300).

| | v0.1 noise | v0.1 random expr | v0.2 noise | v0.2 random expr |
|---|---|---|---|---|
| IC t: 95% / 99% / max | 1.78 / 3.16 / 3.80 | 2.21 / 2.78 / 3.10 | 1.58 / 2.23 / 3.02 | 1.88 / 2.12 / 2.28 |
| share with t >= 2.5 | 2.7% | 2.3% | 0.3% | 0.0% |
| abs IC: 99% / max | 0.0046 / 0.0057 | 0.0079 / 0.0093 | 0.0037 / 0.0046 | 0.0122 / 0.0154 |
| net Sharpe: 99% / max | -10.3 / -9.9 | 0.27 / 0.55 | -4.1 / -3.9 | 0.38 / 0.59 |
| share with net Sharpe > 0 | 0% | 5% | 0% | 9% |
| median daily turnover | 1.33 | 0.90 | 0.27 | 0.24 |
| pass all dev gates | 0 / 300 | 0 / 300 | 0 / 300 | 0 / 300 |

Reading:
- With NW lag 10 the 5-day IC t-statistic is well behaved on placebos: t >= 2.5 in 1 of 600 cases (v0.1: 15 of 600). The t >= 2.5 gate is
  at least as strict under v0.2 as under v0.1.
- Costs no longer protect against noise by themselves (9% of random expressions have net Sharpe > 0, v0.1: 5%), so the t gate does the work.
- Placebo |IC| never exceeds 0.016; the leakage quarantine thresholds (IC > 0.08, net Sharpe > 6) stay far above anything noise produces.

Baselines (dev only; validation not inspected here):

| Baseline | v0.1 t / gross SR / net SR / turnover | v0.2 t / gross SR / net SR / turnover |
|---|---|---|
| reversal_1d | +1.74 / +0.43 / -3.60 / 1.32 | +1.85 / +0.83 / -0.95 / 0.26 |
| reversal_5d | +1.78 / +0.75 / -0.94 / 0.57 | +2.06 / +0.83 / -0.14 / 0.27 |
| momentum_12_1 | +2.37 / +0.19 / -0.02 / 0.09 | +1.15 / +0.11 / +0.02 / 0.04 |
| low_vol_60d | -0.02 / -0.36 / -0.49 / 0.06 | -0.64 / -0.37 / -0.44 / 0.03 |

Cost drag on the reversal baselines falls from 3-4 Sharpe points to about 1; still no baseline passes the gates.

PROPOSAL: freeze v0.2 with the SAME gate values as v0.1 (coverage 0.80, IC > 0, t >= 2.5, net Sharpe > 0, turnover <= 1.5,
150 nodes, quarantine IC > 0.08 / net Sharpe > 6, validation t >= 1.5). Awaiting the user's decision before step C.

DECISION (user, 2026-10-25): option 1, gates FROZEN unchanged (t >= 2.5 etc.), before any real idea was scored under v0.2.
