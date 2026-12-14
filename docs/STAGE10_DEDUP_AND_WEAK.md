# Stage 10: duplication decided by data (F1, revision #27) and weak-after-costs revisions (F4, revision #28) — PREVIEW in `alpha_lab_dedup_dev`

## Why (evidence from Stage 9 runs)
* `planted_av2` (3 runs, no nudge): the planted high-volume effect (oracle dev t 6.76) was never approached (best corr 0.11), although card L34
  (exactly this effect) was shown in all 3 runs. Chain: `abl_nocritic/C007` (v0.1, 1-day) wrong sign -> `v03_2/C001` rejected by the critic as a
  "duplicate" (never backtested) -> `v03_3/C008` rejected as a duplicate of v03_2/C001 -> the family was locked out.
* `pl_nudge_r2/C001` (nudged, the plain version of the effect): critic called the mechanism plausible, then rejected it as "duplicate" and
  "not expressible" (an approximation was expressible; r1 built one).
* `pl_nudge_r1/C002` (nudged): FOUND the planted signal (corr 0.84, IC t 5.25, every year positive). Failed only the net-P&L gate (1.51 < 1.64).
  The planner labelled it `no_signal` and gave no revision (revisions only for `cost_kill`).
* `shadow50`: all 6 critic rejections were "near-duplicate". Measured on the actual signals: `shadow50_r1/C003` vs the idea it was called a
  duplicate of: rank corr **-0.04** (and it was the promising one, t 1.77); `shadow50_r2/C005` vs `v05_1/C005`: **-0.85** (a real duplicate).
* Library audit (74 backtested signals of the v0.5 question): **10 pairs with |corr| >= 0.7 were all backtested anyway** (e.g. 0.98
  Income-Clientele vs Trailing Cash-Distribution Carry). The LLM check both blocks non-duplicates and lets real duplicates through.
* The planted recipe's highest correlation with any library signal is 0.42: a data check would never have blocked it.

## What changed (protocol v0.5 and v0.5_n150 config only; v0.1-v0.4 unchanged and tested)
| | Change |
|---|---|
| F1 prompt | Thesis critic **v3**: may reject only for a named defect (direction not implied, restated pattern, missing data / look-ahead). Overlap and "no exact operator" become warnings. Hypothesis agent is told that 'thesis rejected' ideas were never tested. |
| F1 data | `alpha_lab/dedup.py`: after implementation, the signal is rank-correlated with every signal already backtested (incl. shadow) under the same question in real runs; `|corr| >= 0.7` -> `duplicate_xrun`, skipped BEFORE the backtest (no trial spent). In-run threshold also 0.7. Cache: `runs/_dedup_cache/` (`cli dedup-index`). Synthetic worlds (planted, null, mock) use the in-run check only. |
| F4 | New diagnosis `weak_after_costs`: IC clears its gate and ONLY net-P&L / net-Sharpe gates fail. Gets ONE revision even if the results critic says reject; the revision prompt says: same idea, slower/smoother score, no new filters, no sign change. |
Gates, costs, horizon, universe, splits, holdout: unchanged.

## Tests
`tests/test_stage10.py` (9): F4 regression on the exact pl_nudge_r1:C002 numbers, boundaries (cost_kill priority, IC below gate), rule-driven
revision in a mock loop (critic says reject, one revision happens, prompt carries the advice); critic v3 / hypothesis note only in v3, other
protocols untouched; library excludes synthetic runs and other protocols; a reworded 5-day reversal is caught (corr > 0.9), momentum is not;
the orchestrator skips a cross-run duplicate before any trial; planted worlds never use the real library.

## How to evaluate (new batch, same budget)
1. `critic-bench --prompt v3`: unsound cases must still be rejected (4/4).
2. Planted power test again (no nudge, 3 runs; nudge, 2 runs) vs `planted_av2` (0/3) and `pl_nudge` (0/2, best corr 0.84 / 0.05).
3. Optional real-world batch with `--shadow-rate 0.5` vs `shadow50`: duplicate skips, trials saved, critic table.


## Results of the first planted batch after F1/F4 (`pl_fix`, 3 runs, 2 bps, no nudge) and offline follow-ups
| | planted_av2 (before) | pl_fix (after) |
|---|---|---|
| thesis approval | 71% | 96% |
| best corr with planted score | 0.01 / 0.11 / 0.11 | 0.02 / **0.93** / 0.06 |
| passed dev | 0/3 | 0/3 |
* r2 built the planted effect without any nudge (C002, corr 0.93, IC t 5.70, every gate but net-P&L t 1.44 < 1.64). The cross-run dedup never fired in
  planted worlds (by design: they use the in-run check only), so the change that helped is critic v3 (fewer rejections), n = 3.
* r3:C002 found the planted effect with the WRONG SIGN (corr -0.78, IC t -4.14; thesis: reversal). Direction is part of the hypothesis; a sign flip needs a new economic argument.
* Offline (no API) gate replay of the signals the system itself built, at other planted strengths (dev / validation):
  | planted bps | r2:C002 | r2:C003 (F4 revision) | nudge_r1:C002 |
  |---|---|---|---|
  | 2 | fail net-P&L / fail net-P&L | fail net-P&L / fail | fail net-P&L / fail net-P&L |
  | 3 | PASS / PASS | PASS / fail net-P&L | PASS / fail net-P&L |
  | 4 | PASS / PASS | PASS / fail net-P&L | PASS / PASS |
  | 5 | PASS / PASS | PASS / PASS | PASS / PASS |
  The oracle itself passes at 2 bps (dev P&L t 2.07, validation 1.90): the agent's 0.93-correlated copy gives 1.44 / 1.22. At 2 bps the net-P&L gate needs a near-exact copy;
  at 3 bps (oracle IC 0.045) the system's own copies pass.
* The F4 revision lowered turnover only 0.114 -> 0.097 and the P&L t FELL (1.44 -> 0.79) at 2 bps: lengthening windows costs more edge than it saves. Revision advice needs rethinking.
