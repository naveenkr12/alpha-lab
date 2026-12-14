# Evaluation results (real GPT runs, 2026-10-24) -- read the caveats first

Model `gpt-6-luna` (the only model the project key could access), protocol config as in `config/config.yaml` (critic prompt v2), 8 new ideas per run,
no run was allowed near the holdout. Universe has survivorship bias. **n is tiny everywhere: these are anecdotes that tell us where to look,
not statistics.** One replicate per arm; LLM sampling noise was not measured.

## 1. Ablation: same model, config, idea cap (8), no human gate
| arm | ideas | reached dev backtest | valid code (first try) | repaired ok | thesis-critic rejected | dev-gate passes | validated | tokens | tokens per dev-evaluated idea |
|---|---|---|---|---|---|---|---|---|---|
| multi-agent (hypothesis+critic+implementer+results critic) | 8 | 6 | 0.86 (0.86) | 0 | 1 | 0 | 0 | 93k | 15.6k |
| single agent (one call writes thesis+code) | 9 (8 + 1 revision) | 9 | 1.0 (0.78) | 2 | 0 | 0 | 0 | 67k | 7.5k |
| multi-agent, NO critics | 8 | 6 | 0.88 (0.62) | 2 | 0 | **1** | 1 (failed) | 81k | 13.6k |

Readings (tentative): (a) the single agent was ~2x cheaper per evaluated idea and no worse on first-try code validity here; (b) the extra roles did not buy
better signals in 8 ideas -- none qualified in any arm; (c) the multi-agent arms' first-try validity was not better than single-agent, so the implementer role
is not obviously earning its tokens; (d) the critic's value cannot be judged from these runs (it rejected 1/8 live ideas) -- see `critic-bench` for the isolated test;
(e) every arm re-invented the same families (overnight drift/gap, low-vol, reversal, momentum, illiquidity) and at least two signals were re-invented in 3 separate
runs with identical IC/Sharpe: there is no cross-run memory (system gap, proposal below).

## 2. Placebo: do the gates / the full agentic loop produce false discoveries?
* **No-LLM calibration (dev window)**: 300 iid-noise signals and 300 random expressions from the same operator language: **0 / 600 passed the dev gates**
  (95% upper bound on the pass rate ~1.3% each; a zero count never proves a zero rate). Only 2.3-2.7% reached t >= 2.5 on their own; every one of those had negative
  net Sharpe after costs, which is what blocks the gate stack. (One batch of 300 noise signals had 8 hits at t >= 2.5; a fresh independent batch of 271 had 0, and the
  NW t-statistic on synthetic iid series is calibrated: P(t >= 2.5) = 0.57% vs 0.62% theory.)
* **Full agentic loop in a null world** (`run --null-labels SEED`: forward returns permuted across stocks within each date; features untouched; 2 seeds x 8 ideas
  = 16 LLM ideas): **0 passed dev gates**; dev t-statistics ranged -1.4..+1.4; the results critic said "reject / no reliable relationship" every time and did **not**
  invent stories for noise; no revision was triggered. Power caveat: with ~0.6% per-idea false-positive probability, 16 ideas can only detect a large problem.
* Conclusion for the placeholder gates: **no sign they are too loose against pure noise**. They are also not shown to be tight enough for *real-but-weak* effects (section 3).

## 3. Real "looked good in dev, failed validation" case: `abl_nocritic/C008`
Skipped-recent-return momentum (126-21 day), a well-known effect; the LLM said so itself.
| | dev 2013-18 | validation 2019-21 |
|---|---|---|
| mean rank IC (NW t) | +0.0118 (**2.501**, gate 2.5) | +0.0057 (0.62, gate 1.5) |
| net Sharpe (95% block-bootstrap CI) | +0.05 (-0.63..+0.72) | -0.45 (-1.35..+0.37) |
| quintile monotonicity | +0.9 | -0.4 |
Diagnosis: (1) it cleared the t gate by 0.001 -- a knife-edge pass after 6 prior dev trials; (2) the net-Sharpe gate is "> 0" so +0.05 with a CI spanning zero passes;
(3) mechanism was a standard factor with a thin, regime-dependent daily edge; dev-year ICs were all positive but small (0.005-0.02); (4) no critic was present in this arm, so nothing
questioned the knife-edge. The validation gate did its job, and the failed validation access was spent on it (1 of 6).
**Not yet changed (see SYSTEM_REVISIONS #2, proposed)**: multiple-testing-aware t threshold; require the net-Sharpe CI to be informative; fix the Deflated-Sharpe
estimator (below).

## 4. Known defect found while analysing: Deflated Sharpe is mis-scaled
For C008 the recorded DSR is ~5e-15 (sr0 = 0.203 daily ~ 3.2 annualised) because the variance across trial Sharpes is dominated by cost-killed strategies with Sharpes around -6.
The expected-maximum benchmark is therefore absurdly high, so DSR is ~0 for any candidate. It is currently informational only (shown to the results critic), not a gate, but it is
misleading as shown. Fix before using DSR for anything: estimate trial variance from gross or de-meaned Sharpes, or use only trials with comparable turnover.

## 5. Bugs found and fixed during these runs
* Resume crash: NaN metrics are stored as null, `None` was formatted in the memory summary and in the report (found in the no-critic arm). Fixed + regression tests.
* Earlier: sandbox scratch files filled the disk and every candidate looked like a "coding bug" -> scratch cleaned; infrastructure errors are classified separately.
