"""Human-in-the-loop checkpoint. With human_review.require_approval_before_validation, dev-passing candidates wait here.
The human reads the thesis + evidence, approves or rejects (with a note, appended to runs/<id>/human_decisions.jsonl), and only
then `validate` spends a validation access. The approval is part of the audit trail, never silent."""
from __future__ import annotations
import json, time

from .backtest import Market, evaluate, clean_json
from .config import ROOT
from .orchestrator import check_gates_val
from .registry import RunStore, run_base
from .sandbox import run_candidate


def _run_dir(run_id):
    return run_base(run_id) / run_id


def load_records(run_id) -> dict:
    d = _run_dir(run_id) / "records"
    return {p.stem: json.load(open(p)) for p in sorted(d.glob("C*.json"))}


def queue(run_id) -> list:
    return [r for r in load_records(run_id).values() if r["status"] == "awaiting_human_approval"]


def decisions(run_id) -> dict:
    p = _run_dir(run_id) / "human_decisions.jsonl"
    out = {}
    if p.exists():
        for l in open(p):
            d = json.loads(l); out[d["cand"]] = d                    # last decision wins; history stays in the file
    return out


def decide(run_id: str, cand: str, decision: str, note: str = "") -> dict:
    if decision not in ("approve", "reject"):
        raise ValueError(decision)
    recs = load_records(run_id)
    if cand not in recs or recs[cand]["status"] != "awaiting_human_approval":
        raise SystemExit(f"{cand} is not awaiting approval in {run_id}")
    d = {"ts": time.time(), "cand": cand, "decision": decision, "note": note}
    with open(_run_dir(run_id) / "human_decisions.jsonl", "a") as f:
        f.write(json.dumps(d) + "\n")
    return d


def describe(r: dict) -> str:
    m = r["dev"]["metrics"]; c = r.get("critic_results") or {}
    return (f"{r['id']} {r['thesis']['name']}: IC {m['ic_mean']:+.4f} (t {m['ic_tstat_nw']:+.1f}), net SR {m['net_sharpe']:+.2f}, "
            f"turnover {m['mean_daily_turnover']:.2f}, sector-neutral IC {m['sector_neutral_ic']:+.4f}, years+ {m['ic_years_positive']}/{m['ic_years_total']}\n"
            f"   thesis: {r['thesis'].get('thesis','')[:300]}\n   falsified if: {r['thesis'].get('falsified_if','')[:200]}\n"
            f"   critic: {str(c.get('assessment',''))[:300]}")


def validate_approved(cfg: dict, run_id: str) -> list:
    d = _run_dir(run_id)
    val_end = cfg["splits"]["validation"][1]
    recs = load_records(run_id)
    dec = decisions(run_id)
    used = sum(1 for r in recs.values() if r.get("validation"))
    cap = cfg["budgets"]["max_validation_accesses"]
    store = RunStore(cfg, run_id)
    out, mkt = [], None
    for cid, r in recs.items():
        if r["status"] != "awaiting_human_approval" or cid not in dec:
            continue
        h = dec[cid]
        r["human_review"] = {"decision": h["decision"], "note": h["note"], "ts": h["ts"]}
        if h["decision"] == "reject":
            r["status"] = "rejected_by_human"
        elif used >= cap:
            out.append((cid, "skipped: validation access budget exhausted")); continue
        else:
            mkt = mkt or Market(cfg, max_date=val_end)                # holdout rows are still never loaded
            rep, sig, vr = run_candidate(cfg, r["attempts"][-1]["code"], val_end, d / "sandbox", f"{cid}_val")
            if sig is None:
                r["status"] = "invalid_code"; out.append((cid, f"re-run failed: {rep.get('error')}")); store.candidates[cid] = r
                (d / "records" / f"{cid}.json").write_text(json.dumps(clean_json(r), indent=2, default=str)); continue
            used += 1
            vm = evaluate(mkt, sig, "validation")["metrics"]
            vg = check_gates_val(vm, cfg["gates"]["validation"])
            r["validation"] = {"metrics": vm, "gates": vg, "access_number": used, "after_human_approval": True}
            r["status"] = "retained_for_further_research" if vg["passed"] else "rejected_validation"
            store.log("validation", id=cid, passed=vg["passed"], access=used, human_approved=True)
        store.log("human_decision", id=cid, decision=h["decision"], note=h["note"])
        (d / "records" / f"{cid}.json").write_text(json.dumps(clean_json(r), indent=2, default=str))
        out.append((cid, r["status"]))
    # refresh summary counts
    sp = d / "summary.json"
    if sp.exists():
        recs = load_records(run_id)
        s = json.load(open(sp))
        counts = {}
        for r in recs.values(): counts[r["status"]] = counts.get(r["status"], 0) + 1
        s["status_counts"] = counts; s["retained"] = [k for k, r in recs.items() if r["status"] == "retained_for_further_research"]
        s["no_candidate_qualified"] = not s["retained"]; s["budget"]["val_accesses"] = used
        sp.write_text(json.dumps(clean_json(s), indent=2))
    return out
