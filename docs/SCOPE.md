# Scope specification and assumption register (protocol v0.1)

**Objective.** An AI research workflow that proposes, implements, validates, backtests, critiques and iteratively improves *daily cross-sectional equity alpha signals*, with an auditable record of every candidate (including failures) and a separate evaluation of the research *system* itself.

## Scope (first version, deliberately narrow)
| Item | Decision |
|---|---|
| Universe | Top-300 by trailing 60d median dollar volume (re-ranked daily, point-in-time) among today's S&P 500 constituents, price >= $5, >= 252d history |
| Horizon | 1 trading day |
| Timing | Features observed at close of t; trade at open of t+1; label = open(t+1) -> open(t+2) |
| Signal family | Price/volume-derived features only (no fundamentals/news). Operator language = `alpha_lab.features.Ops` |
| Portfolio | Rank-weighted, dollar-neutral, gross 1, daily rebalance; 5 bps one-way (sensitivity 0/2.5/5/10) |
| Splits | dev 2013-2018, validation 2019-2021, holdout 2022+ (never loaded by the research loop), 5-day purge |
| Budgets | 8 new ideas, 1 revision per lineage, 2 repairs per candidate, 400k tokens, 300 tool calls, 60 min, 6 validation accesses |

## Assumptions (state them whenever results are shown)
1. "Production features" are replaced by free Yahoo daily bars (adjusted OHLC, volume). Real production features would replace `data.py`/`features.py` only.
2. **Survivorship bias**: ticker list is today's S&P 500; removed/delisted names are absent. Results are optimistic in unknown ways.
3. Sector labels are current GICS and applied historically.
4. Flat-bps costs; no market impact, borrow costs or capacity model.
5. Gate thresholds are placeholders pending placebo calibration (`python -m alpha_lab.cli calibrate`).
6. The LLM's training data may overlap the sample; restricting inputs reduces but does not eliminate this.
7. Sandbox = AST whitelist + subprocess + causality replay. It is a research-integrity control, **not** a security boundary.

## What is built vs mocked vs unresolved
- Built: data layer, feature contract, safe operator language, static vetting, subprocess sandbox with causality replay, backtester/metrics, ledger/budgets, planner rules, 4 LLM roles (+ single-agent baseline), placebo calibration, planted-error selftest, one-shot holdout script, reports.
- Mocked: `--llm mock` replays scripted ideas (some *injected* failures, labelled). It demonstrates the machinery, not LLM research skill.
- Unresolved: PIT universe/fundamentals, impact/capacity model, calibrated gates, multiple-seed system comparisons, literature-corpus retrieval, human-labelled evaluation of critic quality.
