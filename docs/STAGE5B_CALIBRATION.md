# Stage 5b: public market / macro / ETF / sector data (protocol v0.3) - data and placebo calibration

## Data (fetched 2026-10-25, `python -m alpha_lab.cli --config config/protocol_v03.yaml fetch-ext`)
40 daily series, all with full 2013-2021 coverage except XLRE (from 2015-10) and XLC (from 2018-06):
- FRED (lagged one trading day): VIX, 3-month VIX, oil and gold implied vol, 3m/2y/10y Treasury yields, 10y-2y and 10y-3m curve,
  Moody's Baa and Aaa minus 10y credit spreads, 10y breakeven inflation, fed funds, broad dollar index, WTI oil, daily policy uncertainty.
- Yahoo index levels (lagged one day): VVIX, SKEW.
- Yahoo ETF daily returns (same timing as stock returns): SPY, IWM, QQQ, TLT, IEF, HYG, LQD, GLD, USO, EEM, EFA and the 11 sector SPDRs.
- Derived per stock: market (universe) mean return, own-sector mean return, own sector-ETF return (sector mean before XLRE/XLC existed).
Not included: ICE high-yield OAS (FRED now serves only ~3 years), NFCI / stress indices (revised), short interest, earnings dates
(no free complete point-in-time history), fundamentals (Stage 5c).

## Placebo calibration (dev only, 300 noise + 300 random expressions; half of the v0.3 expressions are random EXPOSURES:
rank of ts_corr(stock feature, change in a market series, 20/60/120 days))

| | v0.2 noise | v0.2 random expr | v0.3 noise | v0.3 random expr (all) | of which exposure to new series |
|---|---|---|---|---|---|
| IC t 95% / 99% / max | 1.58 / 2.23 / 3.02 | 1.88 / 2.12 / 2.28 | 1.61 / 2.27 / 3.16 | 1.99 / 2.40 / 3.13 | 2.00 / 2.88 / 3.13 |
| pass all dev gates | 0 / 300 | 0 / 300 | 0 / 300 | **3 / 300** | **3 / 156** |
| of those, pass validation | - | - | - | **0 / 3** | 0 / 3 |

The 3 dev-passers (all failed validation): rank of -ts_corr(volume, d rate_3m, 120) t=3.13; -ts_corr(ret_1d, sector_etf_ret, 120)
t=3.09 (low co-movement with own sector); ts_corr(range_hl, d breakeven, 20) t=2.70. None is a market-beta bet (|beta| <= 0.05).

Reading: the new series give a dumb search more degrees of freedom; about 1% of random expressions (2% of random exposures) clear the
dev gates, versus 0% under v0.2. The validation gate (t >= 1.5, separate 2019-2021 sample) rejected all of them. Raising the dev t gate
to 3.0 would still admit 2 of the 3; only t >= 3.2 would admit none.

PROPOSAL: keep the v0.2 gate values (dev t >= 2.5, validation t >= 1.5, others unchanged) and rely on validation as designed;
report the 1% dev false-pass rate with every v0.3 result. Awaiting the user's decision before any real v0.3 run.

DECISION (2026-10-25): option 1 - gate values kept unchanged (the user started the real v0.3 run with them after reviewing this calibration).
