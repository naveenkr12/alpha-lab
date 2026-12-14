# After Stage 1 (cross-run memory), xmem_1 + xmem_2

Scores the idea **generator** on existing runs. No API calls. Families use a coarse keyword taxonomy (`alpha_lab/families.py`), so read family counts as indicative.

| Run | Kind | New ideas | Approved by thesis critic | Valid code (of those past thesis) | Reached backtest | Passed dev gates | Families (top share) | Repeats of earlier runs | Tokens / idea |
|---|---|---|---|---|---|---|---|---|---|
| real_a | real | 8 | 38% | 100% | 38% | 0% | 6 (25%) | 0 (0%) | 9,406 |
| real_b_v2critic | real | 8 | 100% | 100% | 100% | 0% | 5 (25%) | 1 (12%) | 13,100 |
| abl_multi | ablation | 8 | 88% | 86% | 75% | 0% | 6 (25%) | 5 (62%) | 11,683 |
| abl_nocritic | ablation | 8 | – | 75% | 75% | 12% | 6 (25%) | 1 (12%) | 10,170 |
| abl_single | ablation | 8 | – | 100% | 100% | 0% | 5 (25%) | 1 (12%) | 8,406 |
| placebo_multi_s1 | placebo | 8 | 100% | 75% | 75% | 0% | 6 (25%) | 0 (0%) | 14,981 |
| placebo_multi_s2 | placebo | 8 | 100% | 100% | 100% | 0% | 5 (38%) | 0 (0%) | 13,181 |
| xmem_1 | real | 8 | 88% | 86% | 75% | 0% | 5 (38%) | 0 (0%) | 18,836 |
| xmem_2 | real | 8 | 62% | 80% | 50% | 0% | 6 (25%) | 0 (0%) | 17,793 |

## Real-data runs combined (real + ablations, excluding null worlds)

- New ideas: **56**; reached the backtest: **73%**; passed dev gates: **2%**
- Repeats of an idea from an earlier run (similar name or identical dev IC): **14%**
- Distinct mechanism families: **8**; the biggest family holds **23%** of ideas

| Family | Ideas |
|---|---|
| Overnight / gap effects | 13 |
| Low-volatility / lottery demand | 11 |
| Momentum / drift / continuation | 11 |
| Short-term reversal | 8 |
| Illiquidity / price-impact premium | 5 |
| Close-location / volume pressure | 4 |
| Other / unusual | 2 |
| Risk premia (beta, downside, tail) | 2 |

## Ideas that repeat an earlier run's idea

- `real_b_v2critic` Intermediate-Horizon Price Momentum  ≈  real_a:C006 Lagged Intermediate-Horizon Price Momentum
- `abl_multi` High-Volume Close-Location Pressure  ≈  real_a:C003 Persistent High-Volume Close Pressure
- `abl_multi` Rejected Overnight Gap Reversal  ≈  real_a:C001 Rejected Overnight-Gap Inventory Unwind
- `abl_multi` Persistent Low-Volatility Tilt  ≈  real_b_v2critic:C005 Slow Cross-Sectional Low-Volatility Premium
- `abl_multi` Overnight Information Drift  ≈  real_a:C004 Persistent Overnight Information Drift
- `abl_multi` Skip-Recent Intermediate Price Momentum  ≈  real_b_v2critic:C007 Intermediate-Horizon Price Momentum
- `abl_nocritic` Overnight Gap Drift  ≈  real_b_v2critic:C003 Overnight Gap Drift
- `abl_single` Gap-Orthogonalized Intraday Pressure Reversal  ≈  abl_nocritic:C001 Gap-Filtered High-Activity Intraday Pressure Reversal
