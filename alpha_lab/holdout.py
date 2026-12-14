"""ONE-SHOT final holdout evaluation. Not callable from the research loop (which never loads holdout rows).
Policy: each frozen protocol (config hash) may touch the holdout once; every access is appended to runs/holdout_access.jsonl."""
from __future__ import annotations
import json, time
from pathlib import Path

from .backtest import Market, evaluate, clean_json
from .config import ROOT
from .registry import code_version, eval_code_version
from .manifest import data_fingerprint
from .sandbox import run_candidate

CONFIRM = "I-UNDERSTAND-THE-HOLDOUT-IS-ONE-SHOT"


def run_final(cfg: dict, run_id: str, cand_id: str, confirm: str) -> dict:
    if ROOT.name.endswith("_dev"):
        raise SystemExit("Refusing: the holdout is one-shot per protocol and must only be run from the LIVE folder (alpha_lab), never a dev copy.")
    if confirm != CONFIRM:
        raise SystemExit(f"Refusing: pass --confirm {CONFIRM}")
    log_p = ROOT / "runs" / "holdout_access.jsonl"
    prior = [json.loads(l) for l in open(log_p)] if log_p.exists() else []
    if any(p["config_hash"] == cfg["_hash"] for p in prior):
        raise SystemExit("Holdout already accessed under this frozen protocol (config hash). A new protocol version is a new experiment; "
                         "the previous holdout result stands and must be reported.")
    rec = json.load(open(ROOT / "runs" / run_id / "records" / f"{cand_id}.json"))
    if rec["status"] != "retained_for_further_research":
        raise SystemExit(f"Refusing: {cand_id} status is '{rec['status']}', only candidates that passed dev AND validation may touch the holdout.")
    mp = ROOT / "runs" / run_id / "manifest.json"
    man = json.load(open(mp)) if mp.exists() else None
    if man is not None:
        if (man.get("flags") or {}).get("placebo_permute_labels_seed") is not None:
            raise SystemExit("Refusing: this is a PLACEBO (null-label) run; it can never be taken to the holdout.")
        if (man.get("flags") or {}).get("planted"):
            raise SystemExit("Refusing: this is a PLANTED-ALPHA run (synthetic forward returns); it can never be taken to the holdout.")
        if man.get("data_fingerprint") != data_fingerprint(cfg):
            raise SystemExit("Refusing: price data changed since this run froze the candidate (data fingerprint mismatch).")
        if man.get("eval_code_version") != eval_code_version():
            raise SystemExit("Refusing: evaluation code (backtest/features/vet/sandbox/stats/data) changed since the run. Treat as a new protocol and re-run research.")
    code = rec["attempts"][-1]["code"]
    mkt = Market(cfg, max_date=None)                                  # full history incl. holdout
    rep, sig, vr = run_candidate(cfg, code, str(mkt.index.max().date()), ROOT / "runs" / run_id / "sandbox", f"{cand_id}_holdout")
    if sig is None:
        raise SystemExit(f"candidate failed on full data: {rep}")
    res = evaluate(mkt, sig, "holdout")["metrics"]
    entry = {"ts": time.time(), "run_id": run_id, "cand_id": cand_id, "config_hash": cfg["_hash"], "code_version": code_version(), "eval_code_version": eval_code_version(), "data_fingerprint": data_fingerprint(cfg), "manifest_present": man is not None,
             "ic_mean": res["ic_mean"], "ic_tstat_nw": res["ic_tstat_nw"], "net_sharpe": res["net_sharpe"]}
    with open(log_p, "a") as f:
        f.write(json.dumps(clean_json(entry)) + "\n")
    out = {"candidate": cand_id, "thesis": rec["thesis"]["name"], "holdout_metrics": res, "frozen_config_hash": cfg["_hash"],
           "dev_ic": rec["dev"]["metrics"]["ic_mean"], "validation_ic": (rec.get("validation") or {}).get("metrics", {}).get("ic_mean")}
    (ROOT / "runs" / run_id / f"holdout_{cand_id}.json").write_text(json.dumps(clean_json(out), indent=2))
    return out
