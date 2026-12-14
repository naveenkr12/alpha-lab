# Pre-registration: OVX-volume lead (written BEFORE the holdout is touched)

Date written: 2026-10-25. Holdout (2022+) has NOT been loaded by any step so far (tools/ovx_decomposition.py ran with max date 2021-12-31).

## Signal (frozen)
`ops.cs_rank(-1 * ops.ts_corr(f["volume"], ops.delta(f["mkt_ovx"], 1), 120))` under config/protocol_v05.yaml (PIT S&P 500, 5 bps costs, rank-weighted dollar-neutral, open_to_open labels). Sign, window (120) and delta lag (1) are fixed; no re-tuning.

## Provenance and honest caveat
Found by the placebo search (300 random expression draws; 2/300 passed dev, 1/300 passed dev+validation). Family-wise p over 300 draws ~3e-4, so it is probably not pure luck, but it was *selected* on dev+validation, so those numbers are optimistic. Only the holdout is a clean test.

## Thesis
Stocks whose trading volume tends to RISE on days when oil-implied volatility (OVX) falls (and fall when OVX rises) outperform next-day/next-week. Mechanism (hypothesis, not proven): volume that co-moves with *falling* uncertainty reflects uninformed/liquidity-driven participation that the market is calm about; volume that surges when oil-fear surges reflects hedging/forced de-risking by holders with oil/macro-cyclical exposure, whose price pressure later reverses (a liquidity-provision premium). Oil-specific rather than generic fear: swapping OVX for VIX kills the signal (dev t 1.93, val t -0.76); OVX innovation orthogonal to VIX keeps it (dev t 4.26, val t 2.38).

## Decomposition evidence (dev | validation, runs/ovx_decomposition.json)
- Raw: IC 0.0204 t 4.76 | 0.0156 t 2.08.
- Not market-beta: rank corr with beta -0.05 | -0.03; P&L market loading ~0.
- Not mainly energy: energy is 4.3% of long leg, 6.9% of short leg vs 5.2% universe; ex-energy IC t 4.23 | 1.68.
- Risk-factor residual (beta, vol, size, mom, 5d reversal): t 5.38 | 2.36; plus oil betas: t 5.04 | 2.15.
- WEAK POINT: sector-neutral t 4.54 | 1.14 -> in validation roughly 2/3 of the IC is cross-sector tilt. P&L loads negatively on energy-minus-market (val t -5.2) and momentum sign flips between dev and val (+ then -). Edge is not clearly stable across regimes.
- P&L regression alpha: +2.5%/yr (t 3.0) dev, +4.0%/yr (t 2.08) val.
- IC positive in every year 2013-2021 (0.013-0.028); oil-crash window IC 0.015 vs 0.020 elsewhere.

## Decision rule (fixed now)
Primary test (single, one-sided): holdout NW t-stat of daily rank-IC >= 1.65 AND mean IC > 0.
Economic test: holdout net Sharpe (after 5 bps costs) > 0.5.
Robustness (reported, not gating): sector-neutral IC > 0; ex-energy IC > 0; P&L regression alpha sign.
- PASS: primary AND economic satisfied. -> "survives a clean out-of-sample test; still needs capacity/costs analysis".
- WEAK: mean IC > 0 but primary or economic fails. -> "direction holds, magnitude not established".
- FAIL: mean IC <= 0 or net Sharpe <= 0. -> "lead did not replicate; treat as selection artefact".
No post-hoc change of the rule, signal or window after seeing the holdout. The holdout is run exactly once via the guarded command, logged in runs/holdout_access.jsonl.
