"""Experiment registry (append-only ledger) + budget accounting. Failed candidates are never deleted."""
from __future__ import annotations
import json, time, hashlib, subprocess, tempfile
from pathlib import Path
import numpy as np

from .config import ROOT
from .backtest import clean_json


def code_version() -> str:
    h = hashlib.sha1()
    for p in sorted((ROOT / "alpha_lab").glob("*.py")):
        h.update(p.read_bytes())
    return h.hexdigest()[:10]


EVAL_MODULES = ("backtest", "features", "data", "vet", "sandbox", "sandbox_worker", "stats", "config")


def eval_code_version() -> str:
    """Hash of only the evaluation-critical modules (what defines a signal's measured performance). A holdout run must see
    the same value as the research run that froze the candidate; edits to LLM/prompt/report code do not invalidate it."""
    h = hashlib.sha1()
    for m in EVAL_MODULES:
        h.update((ROOT / "alpha_lab" / f"{m}.py").read_bytes())
    return h.hexdigest()[:10]


class Budget:
    def __init__(self, cfg: dict):
        b = cfg["budgets"]
        self.max_tokens, self.max_tool_calls = b["max_total_tokens"], b["max_tool_calls"]
        self.max_seconds = b["max_runtime_minutes"] * 60
        self.max_val = b["max_validation_accesses"]
        self.tokens_in = self.tokens_out = self.tool_calls = self.llm_calls = self.val_accesses = 0
        self.t0 = time.time()
        self.by_role = {}

    @property
    def tokens(self): return self.tokens_in + self.tokens_out

    def add_llm(self, role, tin, tout):
        self.tokens_in += tin; self.tokens_out += tout; self.llm_calls += 1
        r = self.by_role.setdefault(role, {"calls": 0, "tokens_in": 0, "tokens_out": 0})
        r["calls"] += 1; r["tokens_in"] += tin; r["tokens_out"] += tout

    def tool(self, n=1): self.tool_calls += n

    def exhausted(self):
        if self.tokens >= self.max_tokens: return "token budget exhausted"
        if self.tool_calls >= self.max_tool_calls: return "tool-call budget exhausted"
        if time.time() - self.t0 >= self.max_seconds: return "runtime budget exhausted"
        return None

    def snapshot(self):
        return {"tokens_in": self.tokens_in, "tokens_out": self.tokens_out, "tokens_total": self.tokens,
                "llm_calls": self.llm_calls, "tool_calls": self.tool_calls, "val_accesses": self.val_accesses,
                "elapsed_sec": round(time.time() - self.t0, 1), "by_role": self.by_role,
                "limits": {"tokens": self.max_tokens, "tool_calls": self.max_tool_calls,
                           "seconds": self.max_seconds, "validation_accesses": self.max_val}}


def run_base(run_id: str) -> Path:
    return Path(tempfile.gettempdir()) / "alpha_lab_test_runs" if run_id.startswith("test_") else ROOT / "runs"


class RunStore:
    def __init__(self, cfg: dict, run_id: str):
        self.cfg, self.run_id = cfg, run_id
        self.dir = run_base(run_id) / run_id
        for sub in ("records", "code", "sandbox"):
            (self.dir / sub).mkdir(parents=True, exist_ok=True)
        self.ledger_path = self.dir / "ledger.jsonl"
        self.candidates: dict[str, dict] = {}
        self.dev_trial_sharpes: list[float] = []          # daily NET Sharpe of every dev backtest (kept for the record)
        self.dev_trial_gross_sharpes: list[float] = []    # daily GROSS Sharpe: basis of the trial variance (revision #22 DSR fix)

    def log(self, event: str, **kw):
        rec = {"ts": round(time.time(), 2), "event": event, **kw}
        with open(self.ledger_path, "a") as f:
            f.write(json.dumps(clean_json(rec), default=str) + "\n")

    def new_id(self) -> str:
        return f"C{len(self.candidates) + 1:03d}"

    def save(self, rec: dict):
        self.candidates[rec["id"]] = rec
        (self.dir / "records" / f"{rec['id']}.json").write_text(json.dumps(clean_json(rec), indent=2, default=str))

    def n_dev_trials(self) -> int:
        return len(self.dev_trial_sharpes)

    def trial_sr_var(self, basis: str = "gross") -> float:
        """Variance of the per-trial daily Sharpe. Revision #22: GROSS by default. Net Sharpes of cost-killed trials (about -6
        annualised) inflated the variance, so the Deflated Sharpe benchmark was absurd (~3 annualised) and DSR was ~0 for everything."""
        a = np.array(self.dev_trial_gross_sharpes if basis == "gross" else self.dev_trial_sharpes, float)
        a = a[np.isfinite(a)]
        return float(np.var(a, ddof=1)) if len(a) >= 3 else float("nan")
