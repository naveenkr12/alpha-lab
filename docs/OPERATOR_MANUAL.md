# Operator manual: what the human does when the system disappoints

The system proposes; the human owns the judgment. Every run leaves: `report.md`, `records/C*.json` (thesis, every code attempt, evidence,
diagnosis), `ledger.jsonl`, `llm_audit.jsonl`, `manifest.json`. Nothing is deleted.

## Human checkpoints
1. Before the run: freeze config (gates, budgets, splits) -- never tune them after seeing results.
2. After dev, before validation (`--human-gate`): read each waiting candidate (`cli review`). Approve only if the thesis is coherent and the
   evidence is not suspicious; write a one-line reason (`cli approve --note`). Reject with `--reject`.
3. Quarantined candidates (`quarantined_suspect_leakage`): inspect the code by hand before anything else. Too-good is a bug until proven otherwise.
4. Holdout: only for candidates that passed validation, once per protocol, from the live folder.

## Failure -> diagnosis -> what to change
| Symptom (record field) | First checks | System change to try (one at a time, log it in SYSTEM_REVISIONS.md) |
|---|---|---|
| `invalid_code` / `coding_bug` repeated | read `attempts[*].error`; is the error the LLM's or the feature dictionary's? | clearer feature/operator docs in the prompt; add an example; raise repair limit only if repairs usually succeed |
| `timing_violation` | which idiom? did repair fix it? | add the idiom to the prompt's "never do"; add it to the planted-leak selftest |
| `unsound_thesis` / thesis critic rejects | is the critic right? read thesis vs counterparty | tighten hypothesis prompt (require counterparty + falsifier); give critic a checklist |
| `no_signal` on many ideas | are ideas diverse or variants of known factors? | feed memory differently; widen the feature dictionary; check duplicates |
| `cost_kill` | gross vs net, turnover | revise with smoothing/slower horizon (planner allows 1 per lineage); do not loosen the cost assumption |
| high dev IC, validation collapse | years of IC, liquidity terciles, sector-neutral IC, DSR | stricter dev gates (e.g. year-stability); more trials accounting; ask critic about regime dependence |
| `suspect_leakage` | replay result, code | selftest case for the new leak; extend vet |
| `llm_error` (truncated / bad_json) | `llm_audit.jsonl` finish_reason | raise `max_output_tokens` or lower reasoning effort; shorten prompts |
| ideas pass dev but are known factors | thesis `known_effect` field | add a novelty check against a literature list |

## Improvement protocol (the "successive iterations" story)
Observe a failure in real runs -> write the diagnosis in `docs/SYSTEM_REVISIONS.md` -> change ONE thing -> rerun with matched budget/model/config
-> `cli compare run_a run_b` -> keep the change only if system metrics improve, and say plainly when n is too small to tell.
