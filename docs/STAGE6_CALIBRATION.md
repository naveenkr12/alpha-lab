# Stage 6 (promoted to live as an optional protocol, 2026-10-25): protocol v0.4 = v0.3 + smoothed book + net P&L t-stat gate

Both changes were designed AFTER seeing results (post-hoc, revision log #16 and #17). Calibrated on 600 random signals (300 iid noise, 300 random
expressions) on the DEV window only; validation was used only for dev-passers, the holdout was never loaded. Counts are small, so a count of 0 or 1
is not a measured zero rate.

| | v0.3 (stored, gates 2.33 / 1.64) | v0.4 (new) |
|---|---|---|
| noise: IC t >= 2.33 | 2 of 300 | 3 of 300 |
| noise: pass dev | 0 | 0 |
| random expressions: IC t >= 2.33 | 5 of 300 | 2 of 300 |
| random expressions: pass IC + net Sharpe gates (no P&L gate) | 4 of 300 | 2 of 300 |
| random expressions: pass dev incl. P&L gate | n/a | 1 of 300 |
| of those, pass validation | 0 of 3 known | 0 of 1 |
| median turnover per day, noise / expressions | 0.267 / 0.132 | 0.074 / 0.064 |

Net P&L t-stat of random signals (v0.4): noise q50 -5.6, max -2.9 (random scores lose money after costs); expressions q50 -1.1, q95 +1.1, q99 +1.5,
max +2.5; 2 of 300 at or above the 1.64 dev threshold. Correlation between IC t and net P&L t across random signals: 0.31.

Reading: the false-positive rate is not worse than v0.3 (it is lower, 1 vs 4 dev passes per 300 random expressions), mostly because smoothing cuts
turnover by about half. The dev P&L threshold 1.64 sits above the 99th percentile of the random expressions. The VALIDATION threshold 1.28 is a judgment
call, not calibrated (only 1 dev-passer existed to test it).

Power: of the 34 real 5-day ideas already scored, none would pass v0.4 (best net P&L t 1.13). Passing needs about net Sharpe 0.67 over the 6-year dev window.
