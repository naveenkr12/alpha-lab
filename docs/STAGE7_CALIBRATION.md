# Stage 7: placebo calibration of protocol v0.5 (point-in-time universe, node limit 200), 2026-10-25

Same procedure and size as the v0.4 calibration (docs/STAGE6_CALIBRATION.md): 300 iid-noise signals + 300 random expressions, DEV window only; dev-passers also
sent through the validation gate; holdout never loaded. Gates unchanged (IC t >= 2.33, net P&L t >= 1.64, net Sharpe > 0, turnover <= 1.5). File: runs/calibration/placebo_dev_v0.5.json.
Counts are tiny, so a count of 0 or 1 is not a measured zero rate (95% Wilson CI for 0/300 is [0, 1.3%]).

| | v0.4 (old universe) | v0.5 (PIT universe) |
|---|---|---|
| noise: IC t >= 2.33 | 3 of 300 | 3 of 300 |
| noise: pass dev / dev+validation | 0 / 0 | 0 / 0 |
| random expressions: IC t >= 2.33 | 2 of 300 | 5 of 300 |
| random expressions: pass dev | 1 of 300 | 2 of 300 |
| random expressions: pass dev AND validation | 0 | **1** |
| IC t q99, noise / expressions | 2.29 / 2.28 | 2.17 / 2.42 |
| net P&L t q99, noise / expressions | -3.32 / 1.51 | -3.36 / 1.93 |
| median turnover, noise / expressions | 0.074 / 0.064 | 0.074 / 0.067 |

Reading: noise behaves identically. Random expressions pass slightly more often (2 vs 1 on dev) but 1 vs 2 events is within sampling noise; this is NOT evidence the gates got weaker.

## The one random expression that passed everything
`-rank(ts_corr(volume, delta(mkt_ovx, 1), 120))` (a market-wide oil-volatility series against each stock's volume, found by a search with no economic thinking):
IC 0.020, IC t 4.76, net Sharpe 1.40, net P&L t 3.35 on dev; validation passed.

Check that it is not a point-in-time-universe artifact (same signal, three universes, identical code):
| universe | dev IC / t / net SR | validation IC / t / net SR |
|---|---|---|
| old (today's index) | 0.018 / 4.23 / 0.99 | 0.016 / 2.19 / 1.30 |
| PIT | 0.020 / 4.76 / 1.40 | 0.016 / 2.08 / 1.11 |
| PIT, today's members only | 0.019 / 4.16 / 1.05 | 0.015 / 1.94 / 1.06 |

So the pattern exists on both universes. Two readings, both worth presenting: (1) the gate stack has a false-discovery rate of order 0.3-0.7% per random expression, and a
search that tries hundreds of (stock feature x macro series x window) combinations will eventually produce a passer; (2) it may be a real exposure (e.g. an energy / oil-sensitivity
proxy). The gates cannot tell these apart. Treat it as a quarantined lead: needs a trial-count adjustment (the Deflated Sharpe fix in revision #2 is still open), a sector /
factor decomposition, and only then the one-shot holdout. It was NOT sent to the holdout.
