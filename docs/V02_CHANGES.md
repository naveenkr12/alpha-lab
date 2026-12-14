# v0.2 (dev preview) -- what changed vs the live `alpha_lab` and why

Status: **PROMOTED to live on 2026-10-24 (approved by the user). Pre-promotion snapshot: `_snapshots/v0.1_pre_promotion`.** (Originally a preview in `alpha_lab_dev/`.) The live folder is untouched except one earlier in-place fix (intraday cost, below).
Promote only after review: copy `alpha_lab_dev/{alpha_lab,tests,docs,config}` over the live folder, then restore the live
`config.yaml` `cache_dir: data/cache`. The dev copy reads the live folder's cached data, and its holdout command refuses to run.

Sources of the ideas: gaps found while comparing with an independent, earlier prototype of the same idea (`v0_1`), plus an audit of the
first-real-LLM-run risks.

| # | Change | Why |
|---|---|---|
| 1 | `llm.py`: tokens **reserved before dispatch**; only 429-type errors retried; billed tokens of unusable responses (truncated / refusal / bad JSON) still accounted; `store=False`; per-call audit file `llm_audit.jsonl` (prompts, raw output, tokens, finish reason; no key) | first real run costs money and an unaccounted/duplicated call is invisible; reasoning models can burn the output cap on hidden tokens |
| 2 | Orchestrator: an LLM failure becomes a recorded `llm_error` candidate; run continues; 3 consecutive failures stop it | v0_1 aborts on the first bad response; failures are research data |
| 3 | `check-openai --schemas`: probes that the API accepts our 5 strict JSON schemas (tiny cost) | schema rejection should be found before a full run |
| 4 | `manifest.json` per run: data fingerprint, eval-code version, code version, provenance (source, adjustment, universe, known limitations), models, flags | provenance and reproducibility (from v0_1) |
| 5 | Holdout: refuses if data fingerprint or **evaluation-code** version changed since the run, if the candidate is not `retained_for_further_research`, or if run from a `_dev` folder | stricter freeze (from v0_1's hash binding) |
| 6 | Human gate (`run --human-gate`, then `review` / `approve [--reject] --note` / `validate`) | a human sign-off before a validation access is spent; decisions are logged with notes |
| 7 | `compare` command: system-level metrics across runs (valid-code rate, repairs, look-ahead attempts caught, thesis rejections, duplicates, LLM errors, tokens per evaluated candidate) with comparability warnings | the prompt asks us to evaluate the SYSTEM, not one signal |
| 8 | Intraday cost: `open_to_close` mode charges entry+exit (2x gross) via `traded_notional`, numerically tested | bug found while reading v0_1 (it had this right) |
| 9 | Sandbox scratch files cleaned after each run; disk-full/memory errors classified `environment_error` (never repaired, never blamed on the candidate, run stops) | a full disk silently turned every candidate into a "coding bug" during testing |

Tests: 38 pass (24 inherited + 14 new: cost arithmetic, LLM policy with a fake client, soft failures, manifest, human gate, compare, env errors, holdout guard).

## Not done (deliberately)
* Expression-tree DSL replacing generated Python (big design change; revisit after the first real-LLM failure analysis).
* Anything that needs the real API: schema acceptance, model name, real token costs, real failure examples.
