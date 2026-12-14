# Point-in-time universe (revision #18, protocol v0.5 PREVIEW)

Status: **LIVE as an optional protocol** (promoted 2026-10-25 after approval; built first in the preview copy `alpha_lab_pit_dev`). PIT panels are `data/cache/panel_pit_*.parquet`; v0.1-v0.4 unchanged.

## What changed
Until v0.4 the research universe was *today's* S&P 500 constituents: names removed, acquired or bankrupt were absent, and today's
members are by construction past winners (survivorship bias). v0.5 changes ONE thing: on day t the universe is the top 300 by trailing
dollar volume **among names that were S&P 500 members on day t** (`alpha_lab/pit.py`). Gates, costs, horizon (5d), smoothing, splits,
budgets are identical to v0.4, so differences in results are attributable to the universe.

Membership source: community dataset github.com/fja05680/sp500 ("Historical Components & Changes (Updated)", 2720 snapshots, last 2026-08-18).
Free third-party reconstruction, not an official S&P file; cached locally for reproducibility.

## How to run
```
python -m alpha_lab.cli --config config/protocol_v05.yaml fetch-pit      # resumable; downloads prices of removed names, rebuilds panels
python -m alpha_lab.cli --config config/protocol_v05.yaml pit-report     # coverage per year
python tools/pit_compare.py                                              # old vs PIT universe on the 4 baseline signals
python -m alpha_lab.cli --config config/protocol_v05.yaml run --llm openai ...
```

## How much bias is removed? (the honest part)
814 tickers were index members at some point since 2012; **621** have prices (base list + 137 downloaded + 13 ticker-rename aliases).
167 remain unavailable on Yahoo (mostly acquired / bankrupt / merged names). So the bias is **reduced, not removed**.

| year | index members per day | with prices | members per day that LEFT the index later | of those, with prices | research universe cells from names not in today's index |
|---|---|---|---|---|---|
| 2012 | 497 | 70% | 207 | 31% | 0.0% |
| 2013 | 497 | 72% | 198 | 33% | 15.4% |
| 2014 | 498 | 74% | 194 | 35% | 14.9% |
| 2015 | 501 | 76% | 186 | 36% | 13.2% |
| 2016 | 505 | 79% | 172 | 40% | 11.9% |
| 2017 | 506 | 82% | 156 | 42% | 11.1% |
| 2018 | 506 | 84% | 145 | 44% | 8.0% |
| 2019 | 505 | 86% | 132 | 47% | 5.7% |
| 2020 | 505 | 89% | 110 | 48% | 4.3% |
| 2021 | 505 | 90% | 98 | 51% | 4.5% |

Reading: in the dev period (2013-18) roughly 70-80% of past members have prices, but only about 30-35% of the names that were *later removed*
(the ones survivorship bias hides most). The missing ones are disproportionately bankruptcies (losers) and takeover targets (winners),
so the direction of the residual bias is not obvious; it is smaller than before, not zero. Use this table whenever a result is presented.

## Old vs point-in-time universe on identical signals (protocol v0.5 settings, single run, small n)
The old-universe reconstruction was verified against the live cache: 0 differing cells out of 1,266,051.
Universe overlap: Jaccard 0.79; 11.7% of PIT universe cells are names outside today's index.

| signal | split | old IC | old t | old net SR | PIT IC | PIT t | PIT net SR |
|---|---|---|---|---|---|---|---|
| reversal_5d | dev | +0.0132 | +2.06 | +0.27 | +0.0105 | +1.58 | +0.06 |
| reversal_5d | validation | +0.0157 | +0.97 | -0.18 | +0.0160 | +0.98 | -0.26 |
| momentum_12_1 | dev | +0.0120 | +1.15 | +0.05 | +0.0144 | +1.34 | +0.10 |
| momentum_12_1 | validation | -0.0015 | -0.07 | -0.31 | -0.0037 | -0.18 | -0.39 |
| low_vol_60d | dev | -0.0070 | -0.64 | -0.43 | +0.0074 | +0.69 | +0.12 |
| low_vol_60d | validation | -0.0107 | -0.53 | -0.65 | -0.0026 | -0.12 | -0.45 |
| reversal_1d | dev | +0.0071 | +1.85 | +0.05 | +0.0051 | +1.30 | -0.22 |
| reversal_1d | validation | +0.0184 | +2.09 | +0.35 | +0.0196 | +2.20 | +0.36 |

Observations (not conclusions, one run each): (1) reversal signals look weaker in dev on the PIT universe (5d reversal t 2.06 -> 1.58; 1d reversal t 1.85 -> 1.30, net SR +0.05 -> -0.22),
consistent with survivors flattering "buy the losers"; (2) low-vol flips sign in dev (IC -0.007 -> +0.007); (3) validation numbers barely move. Differences are within noise for several rows; the point is that
the old universe was not neutral, not that these baselines are good or bad.

## Design decisions
* **Sector labels** exist only for today's members. Names without a label are demeaned against the whole universe (`Ops.cs_neutralize_sector`, `sector_ret_1d`, backtest sector-neutral IC), never grouped as "unknown": such a group would be exactly "removed later" = future information.
* **Aliases**: 13 pure renames of the same company (e.g. UTX -> RTX, ANTM -> ELV, BK -> BNY) are mapped to the new Yahoo symbol, only if its prices cover >= 95% of the old ticker's member days. WBD/PSKY-type cases (history starts in 2026) are rejected automatically. Short list on purpose: a wrong alias puts another company's prices in the panel.
* **Membership timing**: snapshot effective from its date; weekend dates apply from the next trading day; past the last snapshot the last one is reused (affects only dates after {c['last_snapshot_date']}, outside the research window).
* Backward compatible: protocols without `scope.universe.membership` behave exactly as before (tests cover this).

## Known limits / next steps
* Ticker reuse by a different company cannot be detected cheaply.
* Sectors for removed names; GICS history is not available free.
* Closing the remaining price gap needs a delisted-prices source (paid, out of scope) or accepting the residual and reporting it.
* No LLM run has been done on v0.5 yet. Before promotion: re-run placebo calibration (`calibrate`) on the new universe, then one new real batch (revision #2 rule: evaluate system changes on a NEW batch).
* Tests: `tests/test_pit.py` (membership has no look-ahead, weekend snapshots, needed-ticker window, unlabelled-sector rule, universe restricted to members while old behaviour is unchanged). Full suite: 55 passed.
