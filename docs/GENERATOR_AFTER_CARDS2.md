# After paper cards v2

Scores the idea **generator** on existing runs. No API calls. Families use a coarse keyword taxonomy (`alpha_lab/families.py`), so read family counts as indicative.

| Run | Kind | New ideas | Approved by thesis critic | Valid code (of those past thesis) | Reached backtest | Passed dev gates | Families (top share) | Repeats of earlier runs | Pre-check re-asks | Sketches (rule-dropped / critic-dropped) | Tokens / idea |
|---|---|---|---|---|---|---|---|---|---|---|---|
| real_a | real | 8 | 38% | 100% | 38% | 0% | 6 (25%) | 0 (0%) | – | – | 9,406 |
| real_b_v2critic | real | 8 | 100% | 100% | 100% | 0% | 5 (25%) | 1 (12%) | – | – | 13,100 |
| abl_multi | ablation | 8 | 88% | 86% | 75% | 0% | 6 (25%) | 5 (62%) | – | – | 11,683 |
| abl_nocritic | ablation | 8 | – | 75% | 75% | 12% | 6 (25%) | 1 (12%) | – | – | 10,170 |
| abl_single | ablation | 8 | – | 100% | 100% | 0% | 5 (25%) | 1 (12%) | – | – | 8,406 |
| placebo_multi_s1 | placebo | 8 | 100% | 75% | 75% | 0% | 6 (25%) | 0 (0%) | – | – | 14,981 |
| placebo_multi_s2 | placebo | 8 | 100% | 100% | 100% | 0% | 5 (38%) | 0 (0%) | – | – | 13,181 |
| xmem_1 | real | 8 | 88% | 86% | 75% | 0% | 5 (38%) | 0 (0%) | – | – | 18,836 |
| xmem_2 | real | 8 | 62% | 80% | 50% | 0% | 6 (25%) | 0 (0%) | – | – | 17,793 |
| fb_1 | real | 8 | 88% | 71% | 62% | 0% | 5 (38%) | 0 (0%) | – | – | 22,933 |
| batch_1 | real | 8 | 100% | 25% | 25% | 0% | 5 (38%) | 0 (0%) | – | 40 (1 / 31) | 38,108 |
| batch_2 | real | 8 | 75% | 83% | 62% | 0% | 4 (38%) | 0 (0%) | 2 | 56 (13 / 39) | 36,737 |
| hyp_1 | real | 8 | 50% | 50% | 25% | 0% | 6 (25%) | 0 (0%) | – | – | 23,090 |
| v02_1 | real | 8 | 62% | 100% | 62% | 0% | 5 (25%) | 1 (12%) | – | – | 16,059 |
| v02_2 | real | 8 | 62% | 40% | 25% | 0% | 4 (38%) | 0 (0%) | – | – | 20,820 |
| v02_3 | real | 8 | 38% | 0% | 0% | 0% | 5 (38%) | 0 (0%) | 1 | – | 17,740 |
| cards_1 | real | 8 | 88% | 100% | 88% | 0% | 4 (50%) | 0 (0%) | – | – | 20,105 |
| v03_1 | real | 8 | 75% | 100% | 75% | 0% | 7 (25%) | 0 (0%) | – | – | 23,951 |
| v03_2 | real | 8 | 50% | 100% | 50% | 0% | 3 (75%) | 1 (12%) | – | – | 23,114 |
| v03_3 | real | 8 | 50% | 75% | 38% | 0% | 4 (38%) | 1 (12%) | – | – | 28,010 |
| v03_4 | real | 8 | 50% | 100% | 50% | 0% | 5 (25%) | 1 (12%) | – | – | 22,311 |

## Real-data runs combined (real + ablations, excluding null worlds)

- New ideas: **152**; reached the backtest: **57%**; passed dev gates: **1%**
- Repeats of an idea from an earlier run (similar name or identical dev IC): **8%**
- Distinct mechanism families: **8**; the biggest family holds **24%** of ideas

| Family | Ideas |
|---|---|
| Momentum / drift / continuation | 37 |
| Short-term reversal | 27 |
| Overnight / gap effects | 22 |
| Low-volatility / lottery demand | 22 |
| Close-location / volume pressure | 15 |
| Illiquidity / price-impact premium | 14 |
| Risk premia (beta, downside, tail) | 9 |
| Other / unusual | 6 |

## Ideas that repeat an earlier run's idea

- `real_b_v2critic` Intermediate-Horizon Price Momentum  ≈  real_a:C006 Lagged Intermediate-Horizon Price Momentum
- `abl_multi` High-Volume Close-Location Pressure  ≈  real_a:C003 Persistent High-Volume Close Pressure
- `abl_multi` Rejected Overnight Gap Reversal  ≈  real_a:C001 Rejected Overnight-Gap Inventory Unwind
- `abl_multi` Persistent Low-Volatility Tilt  ≈  real_b_v2critic:C005 Slow Cross-Sectional Low-Volatility Premium
- `abl_multi` Overnight Information Drift  ≈  real_a:C004 Persistent Overnight Information Drift
- `abl_multi` Skip-Recent Intermediate Price Momentum  ≈  real_b_v2critic:C007 Intermediate-Horizon Price Momentum
- `abl_nocritic` Overnight Gap Drift  ≈  real_b_v2critic:C003 Overnight Gap Drift
- `abl_single` Gap-Orthogonalized Intraday Pressure Reversal  ≈  abl_nocritic:C001 Gap-Filtered High-Activity Intraday Pressure Reversal
- `v02_1` Persistent Abnormal-Volume Intraday Pressure Reversal  ≈  real_b_v2critic:C004 Abnormal-Volume Intraday Pressure Reversal
- `v03_2` Idiosyncratic-Volatility Discount  ≈  abl_nocritic:C002 Residual-Volatility Discount
- `v03_3` Persistent Downside-versus-Upside Price-Impact Premium  ≈  fb_1:C005 Persistent Downside Price-Impact Asymmetry Premium
- `v03_4` Persistent Idiosyncratic-Volatility Shock Deleveraging  ≈  xmem_1:C004 Volatility-Targeting Deleveraging Shock
