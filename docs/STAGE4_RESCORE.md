# Stage 4 step C: the 4 cost-killed ideas re-scored under protocol v0.2 (gates frozen first)

Same stored code, dev sample only, no API, no validation access. These are 4 extra dev trials (logged here and in
`runs/_rescore_v02/rescore.json`; script `tools/rescore_v02.py`).

| Idea | v0.1 t / gross SR / net SR / turnover | v0.2 t / gross SR / net SR / turnover | v0.2 years IC>0 | v0.2 result |
|---|---|---|---|---|
| xmem_1:C004 Volatility-Targeting Deleveraging Shock | +2.37 / +0.62 / -1.50 / 0.47 | +1.08 / +0.17 / -1.22 / 0.25 | 4/6 | fail, no_signal |
| fb_1:C002 Conditional Liquidity-Impact Fragility | +1.72 / +0.77 / -1.08 / 0.28 | +1.56 / +0.63 / -0.29 / 0.13 | 3/6 | fail, cost_kill |
| batch_2:C005 Alternating-Session Inventory Reset | +1.69 / +0.35 / -4.21 / 1.37 | +1.80 / +0.81 / -1.29 / 0.27 | 6/6 | fail, cost_kill |
| batch_2:C007 Broad-Turnover Flow-Shock Reversal | +2.05 / +0.84 / -2.77 / 1.04 | +0.21 / +0.30 / -1.49 / 0.22 | 3/6 | fail, no_signal |

Reading: none passes. Turnover fell 2-5x and the cost drag shrank (e.g. C005 net -4.21 -> -1.29), but two signals were
1-day effects that wash out over 5 days (C004, C007: t collapses). C005 (t 1.80, positive in all 6 years) and C002 (net -0.29)
are the closest; these codes were written for a 1-day label, so a genuinely slow variant is a new idea for the generator, not a tweak here.
