# Stage 4 plan: protocol v0.2 (5-day horizon)

Status: PLAN ONLY. No code written. Every step below waits for the user's approval where marked.
Stages 2 (batch ideas) and 3 (hypothesis reasoning effort) stay in the dev copy only, on hold (user decision 2026-10-25).

## 1. Why

Across all real runs, every idea that showed a real gross signal died from trading costs at the 1-day horizon:

| Run:idea | dev t | gross Sharpe | net Sharpe | daily turnover |
|---|---|---|---|---|
| xmem_1:C004 Volatility-Targeting Deleveraging | +2.37 | +0.62 | -1.50 | high |
| fb_1:C002 Conditional Liquidity-Impact Fragility | +1.72 | +0.77 | -1.08 | 0.28 |
| batch_2:C005 Alternating-Session Inventory Reset | +1.69 | +0.35 | -4.21 | 1.37 |
| batch_2:C007 Broad-Turnover Flow-Shock Reversal | +2.05 | +0.84 | -2.77 | 1.04 |

Stages 2 and 3 showed that better idea selection and more model reasoning do not fix this: the generator keeps landing on the same
mechanisms (hyp_1: 4 of 8 rejected as near-duplicates). The binding constraint is the protocol (1-day label, daily rebalancing at
5 bps one-way), not the idea generator. A 5-day horizon cuts turnover roughly 5x and gives slower mechanisms a fair test.

## 2. What changes (protocol v0.2, a NEW config file; v0.1 untouched)

New file `config/protocol_v02.yaml`, selected with `run --config config/protocol_v02.yaml`. Default remains v0.1.

| Item | v0.1 (now) | v0.2 (proposed) | Reason |
|---|---|---|---|
| protocol_version | 0.1 | 0.2 | results never mixed |
| horizon_days | 1 | 5 | |
| IC label | open(t+1) -> open(t+2) | open(t+1) -> open(t+6) (5-day return) | measures what the idea predicts |
| Portfolio | rank weights, rebalanced daily | 5 overlapping sub-portfolios (Jegadeesh-Titman): each day 1/5 of the book is re-formed from today's score and held 5 days | daily P&L series stays clean (no overlapping returns), turnover ~1/5 |
| P&L | daily open-to-open | daily open-to-open on the averaged book (unchanged formula) | Sharpe stays comparable |
| Costs | 5 bps one-way on traded notional | unchanged | horizon, not cost assumption, is the change |
| purge_days | 5 | 10 | label now spans 6 days |
| Newey-West lag (IC t) | 5 | 10 | 5-day labels overlap: daily ICs are autocorrelated |
| dev / validation / holdout dates | 2013-18 / 2019-21 / 2022+ | unchanged | holdout stays sealed and never loaded |
| Gates | t >= 2.5, net Sharpe > 0, turnover <= 1.5, coverage >= 0.8, 150 nodes | same values, but t and the leakage-plausibility thresholds (IC > 0.08, net Sharpe > 6) are RE-CALIBRATED on placebos under v0.2 before any real run (step B) | a 5-day IC has a different scale |
| Prompts | "Horizon: 1 trading day", label text hard-coded | generated from config (horizon, label, rebalancing) | the agents must know the new contract |

Code touched: `backtest.py` (label of length H, overlapping-book weights, turnover of the averaged book), `prompts.py` (scope text from
config), `cli.py` (`--config`), `crossmemory.py` (see 3), `mock.py` (horizon field). Gate logic, sandbox, vetting, causality replay and
holdout code are not changed.

## 3. Memory across protocols

Cross-run memory filters by protocol version, so a v0.2 run would start with EMPTY memory and repeats would return. Proposed:
show v0.1 history in a separate, clearly labelled section ("tested at the 1-DAY horizon; costs killed most of them; a 5-day
version is a NEW test, not a repeat, only if the mechanism is genuinely slow"), and list the 1-day cost_kill ideas explicitly as
candidates worth re-testing. v0.2 runs feed v0.2 memory as usual.

## 4. Steps

| Step | What | API cost | Approval |
|---|---|---|---|
| A | Implement v0.2 in the dev copy behind `--config`; unit tests (label length, purge, overlapping book turnover = 1/H for a constant-rank signal, NW lag, v0.1 numbers byte-identical); mock run | none | after this plan |
| B | Under v0.2, run `calibrate` (placebo noise and random expressions) and `baselines` (reversal, momentum, low-vol etc.) on the Mac. Propose gate / plausibility values from the placebo false-pass rate | none | **user freezes v0.2 gates here, before any real-idea result is seen** |
| C | Re-score the stored code of the 4 cost_kill ideas above under v0.2 (deterministic, counted as dev trials and logged) | none | |
| D | 1-2 real runs: `--config config/protocol_v02.yaml --cross-memory --rich-feedback --novelty-check`, 8 ideas, critic v2 | ~180k tokens each | |
| E | Compare and decide; on approval promote to live as an optional config (v0.1 stays default unless you choose otherwise); log in SYSTEM_REVISIONS.md | none | **user** |

## 5. How we judge it

- Share of backtested ideas with gross t >= 2 (signal) and with net Sharpe > 0 (survives costs); cost_kill share (expect it to fall).
- Dev-gate passes and, if any, validation result (max 6 validation looks, unchanged).
- Placebo false-pass rate under the calibrated v0.2 gates (must stay low, e.g. <= 5%).
- Generator metrics as before (approval, reached backtest, repeats, tokens/idea).
- Not judged on: holdout (sealed), or one lucky idea.

## 6. Risks

- Fewer independent observations at 5 days: t-stats are noisier; handled by NW lag 10 and placebo-calibrated gates.
- Multiple testing: re-scoring old code and new runs add dev trials; all counted (DSR stays informational).
- Results cannot be compared 1:1 with v0.1 runs; reports and the app will show the protocol version on every run.
- Survivorship bias and the uncalibrated 5 bps cost assumption are unchanged (known limitations).
