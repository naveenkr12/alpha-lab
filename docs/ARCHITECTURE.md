# Architecture

AlphaLab separates **generation**, done by LLM agents, from **evaluation, gating and bookkeeping**, done by deterministic Python. Agents only see the
`complete_json(role, system, user, schema)` interface, so the same orchestration runs with a real model (`llm.py`) or a scripted mock (`mock.py`).

## Data flow of one candidate

1. **Hypothesis** (`agents.HypothesisAgent`): proposes a thesis with a mechanism, counterparty, direction, where it should be stronger or weaker, a falsification
   condition and expected turnover. Context: feature dictionary, run ledger, optional cross-run memory (`crossmemory.py`), literature cards (`papercards.py`)
   and a human nudge (`nudge.py`).
2. **Thesis critic** (`agents.ThesisCritic`): approves or rejects named defects before any code tokens are spent. Duplicate detection is decided by data,
   not by the LLM (`dedup.py`, protocol v0.5).
3. **Implementation** (`agents.ImplementationAgent`): writes `compute_signal(f, ops) -> DataFrame[date x ticker]` using only the feature panels `f` and the
   operator language `ops` (`features.py`).
4. **Vetting** (`vet.py`): an AST whitelist that blocks imports, loops, subscripting tricks, look-ahead idioms and excessive complexity (a node limit).
5. **Sandbox** (`sandbox.py` → `sandbox_worker.py`): runs the code in a subprocess with no API keys, then a **causality replay**: the signal is
   recomputed on truncated histories, and past scores must not change when future rows are removed. Failures go back to the implementer for a bounded
   number of repairs.
6. **Backtest** (`backtest.py`, `stats.py`, `factors.py`): on the DEV split only. Rank IC with a Newey-West t, quintile monotonicity, rank-weighted
   dollar-neutral long-short (gross and net of costs), turnover, cost sensitivity, block-bootstrap CIs, Deflated Sharpe, and IC after neutralising standard
   risk factors.
7. **Gates and diagnosis** (`orchestrator.check_gates_dev` and related functions): pure functions with thresholds taken from the protocol YAML.
8. **Results critic** (`agents.ResultsCritic`): interprets the numbers it is given, assigns a diagnosis and may request one revision (only for diagnosed
   cost problems).
9. **Validation** (`orchestrator`, `review.py`): dev-passers spend a budgeted validation access, optionally after human approval.
10. **Ledger** (`registry.py`, `report.py`, `manifest.py`): every candidate, pass or fail, is appended with its code, metrics, tokens and diagnosis. Each run
    has a manifest (data fingerprint, code version, config hash, models, flags) and an LLM audit log.

The **holdout** (`holdout.py`) is never loaded by the loop. It is a separate CLI command, allowed once per protocol hash and logged.

## Module map

| Area | Modules |
|---|---|
| Orchestration | `orchestrator.py` (planner rules, budgets, stopping), `registry.py` (append-only ledger, budget accounting), `cli.py` |
| Agents & LLM | `agents.py`, `prompts.py`, `llm.py` (OpenAI client: token reservation, retry policy, audit), `mock.py` |
| Data | `data.py` (prices, universe, quality), `pit.py` (point-in-time index membership), `extdata.py` (FRED/Yahoo macro and ETF series), `features.py` |
| Safety of candidate code | `vet.py`, `sandbox.py`, `sandbox_worker.py` |
| Evaluation | `backtest.py`, `stats.py`, `factors.py`, `holdout.py` |
| Memory & diversity | `crossmemory.py`, `dedup.py`, `families.py`, `papercards.py` + `papercards.yaml`, `nudge.py` |
| Evaluating the system | `calibrate.py` (placebo gate calibration), `placebo.py` (null-label world), `planted.py` (planted-effect power tests), `selftest.py` (planted look-ahead bugs), `critic_bench.py`, `compare.py`, `trials_global.py` (project-wide trial count) |
| Human in the loop | `review.py` (approve/reject before validation), `nudge.py` |
| Reporting | `report.py`, `manifest.py`, `baselines.py` |

## Protocols

`config/config.yaml` is protocol v0.1. `protocol_v02.yaml` … `protocol_v05.yaml` are later frozen protocols (for example a 5-day horizon, macro features, a
smoothed book with a net P&L gate, and a point-in-time universe with data-driven dedup). Each protocol has its own config hash. Results from different
protocols are never pooled, and the holdout can be touched once per hash. The history and rationale are in `docs/SYSTEM_REVISIONS.md`.

## How the system is evaluated

| Question | Tool |
|---|---|
| Do the gates let noise through? | `calibrate` (iid noise and random expressions), `run --null-labels` (full loop in a permuted-label world) |
| Can the loop find a real effect? | `run --planted ... --planted-strength ...`, `planted-oracle` |
| Is each role earning its tokens? | `run --workflow single`, `run --no-critic`, `compare`, `scorecard` over replicates |
| Is the critic accurate? | `critic-bench`, `run --shadow-rate` |
| Are look-ahead bugs caught? | `selftest` |
| How many trials has the project spent? | `trials` |
