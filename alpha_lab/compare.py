"""System-level evaluation: compare runs (e.g. multi-agent vs single-agent vs no-critic vs no-memory) on the SYSTEM's behaviour,
not just on whether a signal got lucky. Fair only when the runs used the same model, config hash and budgets (flagged below)."""
from __future__ import annotations
import json
from .config import ROOT
from .registry import run_base


def _load(run_id):
    d = run_base(run_id) / run_id
    s = json.load(open(d / "summary.json"))
    recs = [json.load(open(p)) for p in sorted((d / "records").glob("C*.json"))]
    man = json.load(open(d / "manifest.json")) if (d / "manifest.json").exists() else {}
    return s, recs, man


def system_metrics(run_id: str) -> dict:
    s, recs, man = _load(run_id)
    n = len(recs)
    sandboxed = [r for r in recs if r.get("attempts")]
    valid = [r for r in sandboxed if r["attempts"][-1]["ok"]]
    first_try = [r for r in sandboxed if r["attempts"][0]["ok"]]
    repaired = [r for r in valid if len(r["attempts"]) > 1]
    caught = sum(1 for r in recs for i in r.get("detected_issues", []) if i["class"] == "timing_violation")
    dev_eval = [r for r in recs if r.get("dev")]
    st = s["status_counts"]
    tokens = s["budget"]["tokens_total"]
    return {
        "run": run_id, "workflow": s["workflow"], "llm": s["llm"], "model": (man.get("models") or {}).get("hypothesis"),
        "config_hash": s["config_hash"], "ideas": n,
        "valid_code_rate": round(len(valid) / len(sandboxed), 2) if sandboxed else None,
        "first_try_valid_rate": round(len(first_try) / len(sandboxed), 2) if sandboxed else None,
        "repaired_ok": len(repaired), "look_ahead_attempts_caught": caught,
        "thesis_rejected": st.get("rejected_thesis", 0), "duplicates": st.get("duplicate_exact", 0) + st.get("duplicate_near", 0) + st.get("duplicate_xrun", 0),
        "llm_errors": st.get("llm_error", 0), "dev_evaluated": len(dev_eval),
        "dev_passed": sum(1 for r in dev_eval if r["gates_dev"]["passed"]),
        "quarantined": st.get("quarantined_suspect_leakage", 0), "retained": len(s["retained"]),
        "tokens": tokens, "llm_calls": s["budget"]["llm_calls"],
        "tokens_per_dev_evaluated": round(tokens / len(dev_eval)) if dev_eval else None,
        "stop_reason": s["stop_reason"],
    }


def compare(run_ids: list[str]) -> str:
    rows = [system_metrics(r) for r in run_ids]
    keys = list(rows[0])
    out = ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
    for r in rows:
        out.append("| " + " | ".join(str(r[k]) for k in keys) + " |")
    warn = []
    if len({r["config_hash"] for r in rows}) > 1: warn.append("config hashes differ")
    if len({r["model"] for r in rows}) > 1: warn.append("models differ")
    if len({r["llm"] for r in rows}) > 1: warn.append("LLM backends differ (mock vs real is not comparable)")
    if any(r["llm"] == "mock" for r in rows): warn.append("mock runs are scripted: orchestration check only, NOT evidence about LLM behaviour")
    if warn:
        out.append("\n> **Comparability warnings:** " + "; ".join(warn))
    out.append("\n> n is tiny (a handful of ideas per arm): treat differences as anecdotes unless repeated over several seeds/runs.")
    return "\n".join(out)
