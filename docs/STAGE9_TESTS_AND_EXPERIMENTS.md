# Stage 9: more tests (a) and system experiments (b) — PREVIEW in `alpha_lab_tests_dev`, NOT live

Built 2026-10-30 after the review "what would an experienced researcher attack first". Gates, costs, horizon, splits, universe and
holdout are UNCHANGED. Everything new is informational, or an opt-in flag that is OFF by default.

## (a) Correctness fixes + unit/regression tests (no API cost)
| # | What | Why |
|---|---|---|
| 22a | Deflated Sharpe uses the variance of **gross** trial Sharpes (`RunStore.trial_sr_var`) | Net Sharpes of cost-killed trials (~-6 annualised) made the benchmark absurd, so DSR was ~0 for every candidate (EVALUATION_RESULTS #4). |
| 22b | Factor-neutral IC on every dev backtest (`alpha_lab/factors.py`): IC left after removing beta, size/liquidity, volatility, 12-1 momentum, 5-day reversal and sector | Is the "alpha" a known factor in disguise? Check: a 5-day reversal signal keeps ~0% of its IC (R² 0.999 on the factors). Optional gate key `min_factor_neutral_ic_tstat` (absent in all configs). |
| 23 | Global trial ledger (`alpha_lab/trials_global.py`, `cli trials`) | Gates counted ~8 trials per run; the project has run **115 real dev backtests**, 1 validation access and 3,000 random-search placebo trials. Šidák 5% bar at 115 trials ≈ **3.32** (shown next to the frozen 2.33 gate; never used as a gate). Each record now has `dev.multiple_testing` (global N, global DSR, Šidák bar). |

Tests: `tests/test_stage9.py` (16 new tests). Full suite: 95 test functions (79 before).

## (b) System experiments (cost tokens; opt-in flags)
| # | Flag / command | What it measures |
|---|---|---|
| 24 | `run --planted RECIPE --planted-strength BPS`; `planted-oracle` | **Power / recall.** A known effect is planted in forward returns (features untouched). Does the loop find it? Mirror image of the placebo (false-positive) test. Recipes: `abnormal_volume`, `range_compression`, `close_strength`, or `custom` + `--planted-code`. Each record gets `planted_match.rank_corr_with_planted`; `runs/<id>/planted.json` holds the recipe's own score (oracle). Planted runs are labelled `_planted`, excluded from memory/cards/trial ledger, refused by the holdout. |
| 25 | `run --shadow-rate P` | **Critic precision.** A share P of critic-rejected theses is still implemented and dev-backtested (status stays `rejected_thesis`; never validated). Scorecard compares promising-rate of approved vs rejected ideas. Shadow tokens recorded separately. |
| 26 | `tools/run_replicates.sh NAME N ...`; `cli scorecard G=run1,run2,...` | **Replicates + metrics that move when nothing passes**: median/max dev t, share t ≥ 1.5, promising share, tokens per backtest, critic table, planted recall; mean [min..max] over replicates. |

### Planted strength (oracle, protocol v0.5, abnormal_volume)
| bps | dev IC / t | dev net SR / P&L t | val IC / t | passes all gates? |
|---|---|---|---|---|
| 1 | 0.010 / 2.41 | -0.12 / -0.28 | 0.018 / 2.71 | no (net P&L) |
| **2 (default)** | 0.027 / 6.76 | 0.86 / 2.07 | 0.032 / 4.73 | yes, modest |
| 3 | 0.045 / 11.1 | 1.85 / 4.42 | 0.046 / 6.65 | yes, easy |
| 5 | 0.080 / 19.6 | 3.81 / 9.12 | 0.074 / 10.2 | at the 0.08 leakage-quarantine limit |
In the REAL market the same recipe has dev IC -0.008 (t -1.88): the planted effect is the only reason it works.

## Caveats
* Planted labels change forward returns only; prices/features are the real ones, so price-based features do not "see" the planted returns.
* A planted recipe is a plausible, literature-backed effect; recall depends on whether the agent thinks of it (with or without a nudge). Report both.
* Shadow backtests ARE dev trials (they count in DSR and the ledger).
* Sandbox note: 2 PIT tests fail only on the Cowork Linux shell (it cannot delete files in connected folders); they pass on the Mac.
