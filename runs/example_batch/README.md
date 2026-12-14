# Example run

A real run of the multi-agent loop (protocol v0.1, 8 new ideas, real LLM, dev and validation splits only, holdout untouched).
**Outcome: no candidate qualified**, which is a valid research outcome. Two theses were rejected by the critic, one implementation was invalid,
and five ideas failed the dev gates (no signal, wrong sign, or killed by costs).

| File | Contents |
|---|---|
| `report.md` | Human-readable report: per-candidate thesis, critique, metrics, diagnosis |
| `summary.json` | Status counts, token/tool budget by role, config hash, code version |
| `ledger.jsonl` | Append-only event ledger |
| `records/C00x.json` | Full record of each candidate |
| `code/C00x_aN.py` | The candidate signal code that was executed (`aN` = attempt N) |
| `batches/B00x.json` | Per-batch idea-generation context |
| `manifest.json` | Data fingerprint, code version, models, flags |
| `llm_audit.jsonl` | Every LLM call: prompt, raw output, tokens, finish reason (no API key) |
