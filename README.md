# AlphaLab

**An auditable, agentic AI research loop for daily cross-sectional equity signals.**

[![tests](../../actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)

AlphaLab is a research system in which LLM agents **propose → critique → implement → validate → backtest → diagnose → revise** alpha signals,
while deterministic code (not the LLM) does all arithmetic, gating and bookkeeping. The *research system itself* is evaluated separately from any
single alpha. Placebo worlds, planted effects and ablations are used to test whether the loop finds real signals and avoids inventing them.

> Design principle: the LLM generates and argues; it never computes a statistic, never sees labels, never decides a gate, and never touches the holdout.

---

## How it works

```mermaid
flowchart LR
    H[Hypothesis agent<br/>thesis + mechanism] --> TC{Thesis critic}
    TC -- reject --> L[(Ledger)]
    TC -- accept --> I[Implementation agent<br/>compute_signal code]
    I --> V[Vetting<br/>AST whitelist]
    V --> S[Sandbox run<br/>+ causality replay]
    S -- bug --> I
    S --> B[Backtest on DEV<br/>IC, NW-t, net Sharpe,<br/>turnover, costs]
    B --> G{Rule-based gates}
    G -- fail --> RC[Results critic<br/>diagnosis]
    RC -- cost problem --> H
    RC --> L
    G -- pass --> VAL[Validation access<br/>budgeted, optional human gate]
    VAL --> L
    L -. cross-run memory .-> H
```

| Stage | Who | What |
|---|---|---|
| Hypothesis | LLM | Economic thesis, counterparty, expected direction, falsification condition, expected turnover (optionally grounded in literature "paper cards") |
| Thesis critic | LLM | Rejects named defects (look-ahead, unsound mechanism, data-mined duplicate) before any code is written |
| Implementation | LLM | Writes `compute_signal(features, ops)` in a restricted operator language |
| Vetting & sandbox | Code | AST whitelist, subprocess with no API keys, **causality replay** (past scores must not change when future data is removed) |
| Backtest & gates | Code | Rank IC with Newey-West t, quintiles, dollar-neutral long-short net of costs, turnover, bootstrap CIs, factor exposure |
| Results critic | LLM | Diagnoses failures (`no_signal`, `wrong_sign`, `cost_kill`, `coding_bug`…) and can ask for one bounded revision |
| Planner | Code | Budgets, bounded repair, duplicate skipping, quarantine of too-good-to-be-true signals, stopping rules |

**Timing contract.** `score[t]` uses data through the close of day *t* → trade at the open of *t+1* → `label[t] = open[t+2]/open[t+1] − 1`.
Splits: dev 2013–2018, validation 2019–2021, **holdout 2022+ is never loaded by the loop** (a separate one-shot command, once per protocol hash).

See **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** for the module map and data flow.

---

## Quickstart

```bash
git clone <this-repo-url> alpha-lab && cd alpha-lab
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python -m pytest -q tests                  # unit tests (data-dependent tests skip until you fetch data)
python -m alpha_lab.cli fetch-data         # Yahoo daily bars -> data/cache (resumable, ~5 min, git-ignored)
python -m alpha_lab.cli quality            # data-quality report
python -m alpha_lab.cli selftest           # are planted look-ahead bugs caught? any false alarms?
python -m alpha_lab.cli baselines          # 4 predefined signals: pipeline sanity check
python -m alpha_lab.cli run --llm mock     # full loop with a scripted mock LLM (no API key needed)
```

To run with a real model:

```bash
cp .env.example .env                       # add OPENAI_API_KEY=... (never commit .env)
python -m alpha_lab.cli check-openai --schemas
python -m alpha_lab.cli run --llm openai --model <model-name> --max-ideas 8
```

Each run writes `runs/<run_id>/{report.md, summary.json, ledger.jsonl, records/*.json, code/*.py, manifest.json, llm_audit.jsonl}`.
Failed candidates are never deleted, because failures are research data.

To browse runs in a local web app, use `python3 app/server.py` (see [app/README.md](app/README.md)).

**Example output:** [`runs/example_batch/`](runs/example_batch/) is a real 8-idea run (multi-agent, protocol v0.1) in which no candidate qualified. Start with its
[`report.md`](runs/example_batch/report.md).

---

## Command reference

| Command | Purpose |
|---|---|
| `fetch-data`, `quality` | Download and check daily bars for the universe |
| `fetch-pit`, `pit-report` | Point-in-time S&P 500 membership (reduces survivorship bias; protocol v0.5) |
| `fetch-ext` | FRED and Yahoo macro/market/ETF series as point-in-time features |
| `run` | The research loop. Key flags: `--llm mock\|openai`, `--workflow multi\|single`, `--no-critic`, `--max-ideas`, `--cross-memory`, `--rich-feedback`, `--paper-cards K`, `--novelty-check`, `--nudge "..."`, `--human-gate`, `--slice S` / `--resume` |
| `run --null-labels SEED` | **Placebo:** forward returns permuted within each date, to check whether the loop invents discoveries |
| `run --planted NAME --planted-strength X` | **Power test:** plant a known effect and check whether the loop finds it |
| `run --shadow-rate P` | Backtest a share of critic-rejected theses anyway, to score the critic |
| `review`, `approve`, `validate` | Human gate before a validation access is spent |
| `calibrate` | Placebo distributions (noise signals, random expressions) to sanity-check gate thresholds |
| `critic-bench` | Test the thesis critic in isolation against labelled good and bad theses |
| `compare`, `scorecard`, `trials` | Compare runs and replicates; global trial ledger for multiple-testing accounting |
| `dedup-index`, `planted-oracle` | Cross-run signal library for data-driven duplicate detection; strength of a planted recipe |
| `holdout` | One-shot holdout evaluation, once per protocol hash (requires an explicit confirmation flag) |

`python -m alpha_lab.cli <command> -h` lists every option.

---

## Repository layout

```
alpha_lab/     core package (orchestrator, agents, prompts, LLM client, vetting, sandbox, backtest, stats, data, memory, dedup)
config/        frozen evaluation protocols: config.yaml (v0.1) ... protocol_v05.yaml
tests/         pytest suite (backtester correctness, vetting, orchestrator with mock LLM, memory, dedup, PIT universe)
app/           local browser viewer and live-run console (python3 app/server.py)
tools/         experiment scripts: replicates, scorecards, PIT comparison, re-scoring, decompositions
docs/          design notes, scope and assumption register, evaluation results, system revision log, pre-registrations
runs/example_batch/   one real example run
```

Protocols are versioned. Any change to gates, universe, horizon or costs creates a new protocol version with a new config hash, and every
*system* change (prompt, validator, workflow, memory) is logged in [docs/SYSTEM_REVISIONS.md](docs/SYSTEM_REVISIONS.md) and evaluated on a new batch only.

## Documentation

Start with **[docs/README.md](docs/README.md)**, a guided index of the design and evaluation documents. Key ones:
[SCOPE](docs/SCOPE.md) (assumptions and limitations), [EVALUATION_RESULTS](docs/EVALUATION_RESULTS.md) (ablations, placebo tests),
[SYSTEM_REVISIONS](docs/SYSTEM_REVISIONS.md) (change log), [OPERATOR_MANUAL](docs/OPERATOR_MANUAL.md) (what the human does).

## Known limitations

Free vendor data; flat-bps transaction costs, with no impact or capacity model; gate thresholds calibrated on placebo runs only; LLM training-data
overlap with the backtest period; the sandbox is not a security boundary; sample sizes per experiment are small. Protocol v0.5 reduces, but does
not remove, survivorship bias. Details are in [docs/SCOPE.md](docs/SCOPE.md).

This is a research prototype and is not investment advice.

## License

[MIT](LICENSE)
