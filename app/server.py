#!/usr/bin/env python3
"""
Alpha Lab -- viewer and live-run console for the alpha_lab research system.

* Python standard library only (no pip install). Works with Python 3.8+.
* Reads runs/, docs/ and config/ in the repository root (or ALPHA_LAB_DIR). It never reads .env or the API key.
* It writes only inside this app folder (notes, live-run logs) -- except when YOU press
  "Run a fresh idea": then it starts `python -m alpha_lab.cli run ...` as a child process,
  and that command creates one new folder under runs/ (exactly as the CLI always does).
* Binds to 127.0.0.1 only. The API key never touches this app.

Run:   python3 server.py            (opens http://127.0.0.1:8765)
"""
import argparse
import collections
import glob
import http.server
import json
import mimetypes
import os
import re
import signal
import socketserver
import subprocess
import sys
import threading
import time
import uuid
import urllib.parse
import webbrowser

APP_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(APP_DIR, "static")
DATA_DIR = os.path.join(APP_DIR, "data")
COMMENTS_PATH = os.path.join(DATA_DIR, "comments.json")
LAB_DIR = os.path.abspath(os.environ.get("ALPHA_LAB_DIR") or os.path.join(APP_DIR, ".."))  # the repository root
RUNS_DIR = os.path.join(LAB_DIR, "runs")
DOCS_DIR = os.path.join(LAB_DIR, "docs")
CONFIG_PATH = os.path.join(LAB_DIR, "config", "config.yaml")

SAFE_ID = re.compile(r"^[A-Za-z0-9_.\-]{1,80}$")
ALLOWED_HOSTS = ("localhost", "127.0.0.1", "[::1]")
COMMENT_TAGS = ("strength", "concern", "question", "idea")
JOURNAL_URL = os.environ.get("ALPHA_LAB_JOURNAL_URL", "")  # optional link shown on the Story and Docs pages
DOC_FILES = collections.OrderedDict([
    ("SYSTEM_REVISIONS", ("System revision log", "Changes")),
    ("GENERATOR_BASELINE", ("Idea generator: baseline", "Stage reports")),
    ("GENERATOR_AFTER_STAGE1", ("After Stage 1: memory", "Stage reports")),
    ("GENERATOR_AFTER_STAGE1B", ("After Stage 1b: richer feedback", "Stage reports")),
    ("STAGE4_PLAN", ("Stage 4 plan: 5-day protocol", "Stage reports")),
    ("STAGE4_CALIBRATION", ("Stage 4: noise calibration", "Stage reports")),
    ("STAGE4_RESCORE", ("Stage 4: cost-killed ideas re-scored", "Stage reports")),
    ("GENERATOR_AFTER_STAGE4", ("After Stage 4: 5-day protocol", "Stage reports")),
    ("GENERATOR_AFTER_STAGE5A", ("After Stage 5a: paper cards", "Stage reports")),
    ("STAGE5B_CALIBRATION", ("Stage 5b: public data and calibration", "Stage reports")),
    ("GENERATOR_AFTER_STAGE5B", ("After Stage 5b: public data", "Stage reports")),
    ("GENERATOR_AFTER_CARDS2", ("After paper cards v2", "Stage reports")),
    ("EVALUATION_RESULTS", ("First evaluation (Oct 24)", "Reference")),
    ("SCOPE", ("Scope and assumptions", "Reference")),
    ("OPERATOR_MANUAL", ("Operator manual", "Reference")),
    ("V02_CHANGES", ("Code hardening before the first real runs (Oct 24)", "Reference")),
])
RUN_LABELS = {
    "real_a": ("Run A", "First real batch. Thesis critic v1; human gate on."),
    "real_b_v2critic": ("Run B", "Second real batch after the critic-prompt fix (v2)."),
    "abl_multi": ("Ablation: multi-agent", "Four roles, critics on. Same budget as the other arms."),
    "abl_single": ("Ablation: single agent", "One call writes thesis and code. Same gates and budget."),
    "abl_nocritic": ("Ablation: no critics", "Multi-agent with both critics switched off."),
    "placebo_multi_s1": ("Null world, seed 1", "Forward returns shuffled across stocks. Nothing real to find."),
    "placebo_multi_s2": ("Null world, seed 2", "Forward returns shuffled across stocks. Nothing real to find."),
    "xmem_1": ("Stage 1: memory, run 1", "Cross-run memory on: the idea agent sees every earlier idea and how it ended."),
    "xmem_2": ("Stage 1: memory, run 2", "A second run with cross-run memory, to check the repeat rate again."),
    "fb_1": ("Stage 1b: richer feedback", "Memory now says why each idea failed (no signal, killed by costs, too few stocks), plus a novelty check against past ideas."),
    "batch_1": ("Stage 2: batch ideas, run 1", "Sketch several ideas, screen them, develop the best. Built in the dev copy only; on hold."),
    "batch_2": ("Stage 2: batch ideas, run 2", "A second batch-ideas run. Dev copy only; on hold."),
    "hyp_1": ("Stage 3: more reasoning effort", "The idea agent with a higher reasoning-effort setting. Dev copy only; on hold."),
    "v02_1": ("Stage 4: 5-day protocol, run 1", "Protocol v0.2: 5-day forward returns and an overlapping book, so a fifth of the book trades each day. Same gates."),
    "v02_2": ("Stage 4: 5-day protocol, run 2", "A second run under protocol v0.2."),
    "v02_3": ("Stage 4: 5-day protocol, run 3", "Protocol v0.2 with the code-size hint: the implementer is told the real 150-node limit."),
    "cards_1": ("Stage 5a: paper cards", "Protocol v0.2, and the idea agent is shown 6 short summaries of published anomalies to start from."),
    "v03_1": ("Stage 5b: public data, run 1", "Protocol v0.3: v0.2 plus 33 features from free public data (VIX family, rates, credit, dollar, oil, ETF and sector returns)."),
    "v03_2": ("Stage 5b: public data, run 2", "A second run under protocol v0.3."),
    "v03_3": ("Stage 5b: critic fixes", "v0.3 with two critic fixes: the critic sees the operator list, and can send a thesis back once for a fixable sign or formula error."),
    "v03_4": ("Paper cards v2", "v0.3 with corrected and extra paper cards (54 in all), each shown with what it already produced in this lab."),
}

PROTO_LABEL = {"0.1": "1-day (v0.1)", "0.2": "5-day (v0.2)", "0.3": "5-day + public data (v0.3)", "0.4": "5-day, smoothed book + P&L gate (v0.4)"}
PROTO_CONFIG = {"0.1": "config/config.yaml", "0.2": "config/protocol_v02.yaml", "0.3": "config/protocol_v03.yaml", "0.4": "config/protocol_v04.yaml"}
CALIB_FILE = {"0.1": "placebo_dev.json", "0.2": "placebo_dev_v0.2.json", "0.3": "placebo_dev_v0.3.json", "0.4": "placebo_dev_v0.4.json"}
# system revision #8 (code-size hint) is in the v0.2 / v0.3 configs from run v02_3 on; v02_1 and v02_2 ran before it existed.
NO_CODE_HINT = {"v02_1", "v02_2"}

# The research journey, in order. Text is the author's summary of docs/SYSTEM_REVISIONS.md; every number on screen is computed from the runs.
JOURNEY = [
    {"key": "start", "short": "Start", "label": "Starting point", "runs": ["real_a", "real_b_v2critic", "abl_multi", "abl_single", "abl_nocritic"], "status": "live", "rev": [1, 2],
     "changed": "Four agents, gates fixed before any result, and a sealed holdout. The first critic prompt turned out too harsh and was rewritten (v2).",
     "learned": "Critic v1 stopped 5 of 8 ideas, mostly on vague worries; v2 let 8 of 8 through. One idea passed development at t = 2.50 and then failed validation. One new idea in five repeated an earlier run."},
    {"key": "s1", "short": "1 Memory", "label": "Stage 1: memory across runs", "runs": ["xmem_1", "xmem_2"], "status": "live", "flag": "--cross-memory", "rev": [3],
     "changed": "Each new run sees every earlier idea and how it ended.",
     "learned": "Repeats fell from 20% of new ideas to 0 of 16, and a new family of ideas (risk premia) appeared."},
    {"key": "s1b", "short": "1b Feedback", "label": "Stage 1b: richer feedback", "runs": ["fb_1"], "status": "live", "flag": "--rich-feedback --novelty-check", "rev": [4],
     "changed": "Memory says why each idea failed, and a novelty check flags near-repeats before the critic sees them.",
     "learned": "Ideas moved to less-explored families and traded far less. Still no development pass."},
    {"key": "s2", "short": "2 Batch", "label": "Stage 2: batch ideas", "runs": ["batch_1", "batch_2"], "status": "hold", "flag": "--batch-ideas (dev copy)", "rev": [],
     "changed": "Sketch several ideas, screen them cheaply, develop the best.",
     "learned": "No clear gain. At the 1-day horizon, trading costs still killed every idea with a real signal. Kept in the dev copy only."},
    {"key": "s3", "short": "3 Effort", "label": "Stage 3: more reasoning effort", "runs": ["hyp_1"], "status": "hold", "flag": "--hyp-effort (dev copy)", "rev": [],
     "changed": "A higher reasoning-effort setting for the idea agent.",
     "learned": "No clear gain, and the same cost problem. Kept in the dev copy only."},
    {"key": "s4", "short": "4 Five-day", "label": "Stage 4: 5-day protocol (v0.2)", "runs": ["v02_1", "v02_2", "v02_3"], "status": "optional", "flag": "--config config/protocol_v02.yaml", "rev": [7, 8],
     "changed": "Predict 5-day returns with an overlapping book, so costs fall about five times. Same gates, re-checked on noise first. Then the implementer is told the real code-size limit.",
     "learned": "Average turnover fell from about 1.0 to 0.2 of the book a day, and the first idea with positive net Sharpe after costs appeared. But the critic rejected many ideas as near-duplicates of a few mechanisms."},
    {"key": "s5a", "short": "5a Cards", "label": "Stage 5a: paper cards", "runs": ["cards_1"], "status": "live", "flag": "--paper-cards 6", "rev": [9, 10],
     "changed": "The idea agent starts from short summaries of published anomalies, and nearly empty code output is sent back for repair.",
     "learned": "7 of 8 ideas reached a backtest, with new mechanisms. Prices and volumes alone still gave no signal."},
    {"key": "s5b", "short": "5b Public data", "label": "Stage 5b: public market data (v0.3)", "runs": ["v03_1", "v03_2", "v03_3"], "status": "optional", "flag": "--config config/protocol_v03.yaml", "rev": [11, 12, 13],
     "changed": "Adds 33 features from free public data. Then two critic fixes: it sees the operator list, and can send a thesis back once for a fixable sign or formula error.",
     "learned": "The closest idea so far: exposure to VVIX changes, t = 2.31 and net Sharpe +0.48, short of the dev gate (2.5 at the time, 2.33 now). The critic stopped calling buildable ideas infeasible."},
    {"key": "c2", "short": "Cards v2", "label": "Paper cards v2", "runs": ["v03_4"], "status": "live", "flag": "(automatic with --paper-cards)", "rev": [14],
     "changed": "Corrected and extra cards (54 in all), each shown with what it already produced in this lab.",
     "learned": "8 of 8 ideas cited a card, 6 of them new. Near-duplicate rejections stayed at 4 of 8: the critic treats exposure to another market series as the same design."},
]
RUN_STAGE = {rid: st["key"] for st in JOURNEY for rid in st["runs"]}

STAGES = [
    ("proposed", "Ideas proposed"),
    ("thesis_ok", "Survived thesis review"),
    ("coded", "Valid, causal code"),
    ("dev", "Backtested on dev data"),
    ("dev_pass", "Passed development gates"),
    ("val_pass", "Passed validation"),
]

# --------------------------------------------------------------------------- files
_cache = {}
_lock = threading.Lock()


def _stat_key(path):
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def read_text(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError):
        return None


def read_json(path):
    key = _stat_key(path)
    if key is None:
        return None
    hit = _cache.get(path)
    if hit and hit[0] == key:
        return hit[1]
    txt = read_text(path)
    if txt is None:
        return None
    try:
        obj = json.loads(txt)
    except ValueError:
        return None
    _cache[path] = (key, obj)
    return obj


def read_jsonl(path):
    key = _stat_key(path)
    if key is None:
        return []
    hit = _cache.get(path)
    if hit and hit[0] == key:
        return hit[1]
    rows = []
    txt = read_text(path) or ""
    for line in txt.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    _cache[path] = (key, rows)
    return rows


def run_dir(rid):
    if not rid or not SAFE_ID.match(rid):
        return None
    p = os.path.join(RUNS_DIR, rid)
    return p if os.path.isdir(p) else None


def run_label(rid):
    if rid in RUN_LABELS:
        return RUN_LABELS[rid]
    m = re.match(r"^live_(\d{8})_(\d{6})$", rid or "")
    if m:
        d, t = m.groups()
        return ("Live run %s-%s-%s %s:%s" % (d[:4], d[4:6], d[6:], t[:2], t[2:4]), "Started from the app with the Run button: one fresh idea through the full pipeline.")
    return (rid, "")


def list_run_ids():
    if not os.path.isdir(RUNS_DIR):
        return []
    out = []
    for name in sorted(os.listdir(RUNS_DIR)):
        if name.startswith((".", "_")):
            continue
        d = os.path.join(RUNS_DIR, name)
        if os.path.isdir(d) and (os.path.exists(os.path.join(d, "summary.json")) or os.path.isdir(os.path.join(d, "records"))):
            out.append(name)
    return out


def load_records(rid):
    d = run_dir(rid)
    if not d:
        return []
    recs = []
    for p in sorted(glob.glob(os.path.join(d, "records", "*.json"))):
        r = read_json(p)
        if isinstance(r, dict) and r.get("id"):
            recs.append(r)
    return recs


# --------------------------------------------------------------------------- tiny yaml (config only)
def _strip_comment(line):
    out, q = [], None
    for ch in line:
        if q:
            out.append(ch)
            if ch == q:
                q = None
        elif ch in ("'", '"'):
            q = ch
            out.append(ch)
        elif ch == "#":
            break
        else:
            out.append(ch)
    return "".join(out).rstrip()


def _scalar(v):
    v = v.strip()
    if v == "" or v in ("null", "~"):
        return None
    if v in ("true", "True"):
        return True
    if v in ("false", "False"):
        return False
    if v[0] in "\"'" and v[-1] == v[0] and len(v) >= 2:
        return v[1:-1]
    if v[0] == "[" and v[-1] == "]":
        try:
            return json.loads(v)
        except ValueError:
            return [x.strip().strip("\"'") for x in v[1:-1].split(",") if x.strip()]
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v)
    except ValueError:
        return v


def parse_config(text):
    root = {}
    stack = [(-1, root)]
    for raw in (text or "").splitlines():
        line = _strip_comment(raw)
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        body = line.strip()
        if ":" not in body:
            continue
        key, _, val = body.partition(":")
        key = key.strip().strip("\"'")
        while stack and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if val.strip() == "":
            child = {}
            parent[key] = child
            stack.append((indent, child))
        else:
            parent[key] = _scalar(val)
    return root


def gate_pair(cfg):
    g = (cfg or {}).get("gates") or {}
    return {"dev": num((g.get("dev") or {}).get("min_ic_tstat_nw")) or 2.33, "val": num((g.get("validation") or {}).get("min_ic_tstat_nw")) or 1.64}


def load_config():
    return parse_config(read_text(CONFIG_PATH) or "")


# --------------------------------------------------------------------------- helpers on records
def num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def dev_metrics(rec):
    return ((rec.get("dev") or {}).get("metrics")) or {}


def val_metrics(rec):
    return ((rec.get("validation") or {}).get("metrics")) or {}


def has_valid_code(rec):
    return any(a.get("ok") for a in (rec.get("attempts") or []))


def reached_dev(rec):
    return bool(dev_metrics(rec))


def dev_passed(rec):
    return bool((rec.get("gates_dev") or {}).get("passed"))


def val_passed(rec):
    return bool(((rec.get("validation") or {}).get("gates") or {}).get("passed"))


def stage_flags(rec):
    thesis_ok = rec.get("status") != "rejected_thesis"
    return {
        "proposed": True,
        "thesis_ok": thesis_ok,
        "coded": thesis_ok and has_valid_code(rec),
        "dev": reached_dev(rec),
        "dev_pass": dev_passed(rec),
        "val_pass": val_passed(rec),
    }


def funnel(recs):
    counts = collections.OrderedDict((k, 0) for k, _ in STAGES)
    for r in recs:
        f = stage_flags(r)
        for k, _ in STAGES:
            if f[k]:
                counts[k] += 1
    return [{"key": k, "label": lbl, "n": counts[k]} for k, lbl in STAGES]


STATUS_LABEL = {
    "rejected_thesis": "Stopped by thesis critic",
    "invalid_code": "Code never became valid",
    "rejected_dev": "Failed development gates",
    "rejected_validation": "Failed validation",
    "revised": "Sent back for revision",
    "revision_requested": "Sent back for revision",
    "validated": "Passed validation",
    "retained": "Passed validation",
}
DIAG_TEXT = {
    "no_signal": "No usable relationship between the score and forward returns",
    "cost_kill": "A weak signal that trading costs wipe out",
    "wrong_sign": "The signal points the opposite way to the thesis",
    "low_coverage": "Too few stocks received a score",
    "unstable_across_years": "The edge comes and goes from year to year",
    "sector_exposure": "The edge is mostly a sector bet",
    "thesis_contradicted": "The data contradicts the stated thesis",
    "promising": "Looked promising on development data",
    "unsound_thesis": "The thesis itself does not hold together",
}


def status_label(rec):
    if val_passed(rec):
        return "Passed validation"
    return STATUS_LABEL.get(rec.get("status"), str(rec.get("status") or "unknown").replace("_", " "))


def tone_of(rec):
    st = rec.get("status")
    if val_passed(rec):
        return "good"
    if st == "rejected_validation":
        return "bad"
    if st == "rejected_dev":
        return "bad"
    if st in ("rejected_thesis", "invalid_code"):
        return "warn"
    return "neutral"


def headline_of(rec):
    st = rec.get("status")
    dg = rec.get("diagnosis")
    if val_passed(rec):
        return "Cleared every gate, including out-of-sample validation"
    if st == "rejected_validation":
        return "Looked good in development, then failed out of sample"
    if st == "rejected_thesis":
        return "Stopped by the thesis critic before any code was written"
    if st == "invalid_code":
        return "The implementer never produced valid code"
    if st == "rejected_dev":
        return DIAG_TEXT.get(dg, "Failed the development gates")
    if st in ("revised", "revision_requested"):
        return "Sent back for one revision (%s)" % DIAG_TEXT.get(dg, "diagnosed problem").lower()
    return DIAG_TEXT.get(dg, status_label(rec))


def short_metrics(m):
    if not m:
        return None
    return {
        "ic_mean": num(m.get("ic_mean")),
        "t": num(m.get("ic_tstat_nw")),
        "net_sharpe": num(m.get("net_sharpe")),
        "gross_sharpe": num(m.get("gross_sharpe")),
        "turnover": num(m.get("mean_daily_turnover")),
        "coverage": num(m.get("coverage")),
        "n_days": num(m.get("n_days")),
    }


def cand_light(rid, rec):
    th = rec.get("thesis") or {}
    bs = rec.get("budget_spent") or {}
    f = stage_flags(rec)
    reached = 0
    for i, (k, _) in enumerate(STAGES):
        if f[k]:
            reached = i
    return {
        "run": rid,
        "id": rec.get("id"),
        "key": "%s/%s" % (rid, rec.get("id")),
        "name": th.get("name") or "(unnamed idea)",
        "status": rec.get("status"),
        "status_label": status_label(rec),
        "tone": tone_of(rec),
        "headline": headline_of(rec),
        "diagnosis": rec.get("diagnosis"),
        "parent_id": rec.get("parent_id"),
        "revised_by": rec.get("revised_by"),
        "known_effect": th.get("known_effect"),
        "expected_turnover": th.get("expected_turnover"),
        "dev": short_metrics(dev_metrics(rec)),
        "val": short_metrics(val_metrics(rec)),
        "dev_failed": (rec.get("gates_dev") or {}).get("failed") or [],
        "dev_passed": dev_passed(rec),
        "val_passed": val_passed(rec),
        "tokens": num(bs.get("tokens")),
        "seconds": num(bs.get("seconds")),
        "stage": reached,
        "thesis_verdict": (rec.get("thesis_review") or {}).get("verdict"),
    }


# --------------------------------------------------------------------------- run-level
def run_kind(rid, manifest, summary):
    flags = (manifest or {}).get("flags") or {}
    if flags.get("placebo_permute_labels_seed") is not None:
        return "placebo"
    llm = (summary or {}).get("llm") or (manifest or {}).get("llm")
    if llm == "mock":
        return "mock"
    if rid.startswith("abl_"):
        return "ablation"
    return "real"


def critic_prompt_version(manifest):
    flags = (manifest or {}).get("flags") or {}
    if flags.get("use_critic") is False:
        return "off"
    return flags.get("critic_thesis_prompt") or "v1"


def run_meta(rid):
    d = run_dir(rid)
    summary = read_json(os.path.join(d, "summary.json")) or {}
    manifest = read_json(os.path.join(d, "manifest.json")) or {}
    recs = load_records(rid)
    kind = run_kind(rid, manifest, summary)
    label, blurb = run_label(rid)
    b = summary.get("budget") or {}
    ledger_hold = any(bool(e.get("holdout_loaded")) for e in read_jsonl(os.path.join(d, "ledger.jsonl")) if e.get("event") in ("run_start", "run_resume"))
    reached = sum(1 for r in recs if reached_dev(r))
    tokens = num(b.get("tokens_total"))
    proto = str(manifest.get("protocol_version") or "0.1")
    flags = manifest.get("flags") or {}
    if rid.startswith("live_"):
        blurb = "Started from the app: one fresh idea through the full pipeline, protocol %s." % PROTO_LABEL.get(proto, proto)
    feats = []
    if flags.get("cross_memory"):
        feats.append("memory")
    if flags.get("rich_feedback"):
        feats.append("feedback")
    if flags.get("novelty_check"):
        feats.append("novelty check")
    if flags.get("batch_ideas"):
        feats.append("batch ideas")
    if flags.get("reasoning_effort_by_role"):
        feats.append("more effort")
    if flags.get("paper_cards"):
        feats.append("paper cards")
    if flags.get("critic_sees_ops"):
        feats.append("critic sees ops")
    if flags.get("thesis_fix"):
        feats.append("thesis fix")
    st = RUN_STAGE.get(rid)
    return {
        "id": rid,
        "label": label,
        "blurb": blurb,
        "protocol": proto,
        "protocol_label": PROTO_LABEL.get(proto, "v" + proto),
        "stage": st,
        "features": feats,
        "created": manifest.get("created_utc"),
        "kind": kind,
        "workflow": summary.get("workflow") or manifest.get("workflow"),
        "llm": summary.get("llm") or manifest.get("llm"),
        "critic_prompt": critic_prompt_version(manifest),
        "human_gate": bool((manifest.get("flags") or {}).get("human_gate")),
        "n_candidates": len(recs),
        "new_ideas": sum(1 for r in recs if not r.get("parent_id")),
        "status_counts": summary.get("status_counts") or dict(collections.Counter(r.get("status") for r in recs)),
        "stop_reason": summary.get("stop_reason"),
        "tokens": tokens,
        "tokens_per_dev": (tokens / reached) if (tokens and reached) else None,
        "llm_calls": num(b.get("llm_calls")),
        "elapsed_sec": num(b.get("elapsed_sec")),
        "val_accesses": num(b.get("val_accesses")),
        "limits": b.get("limits") or {},
        "by_role": b.get("by_role") or {},
        "holdout_touched": bool(summary.get("holdout_touched")) or ledger_hold,
        "no_candidate_qualified": summary.get("no_candidate_qualified"),
        "config_hash": summary.get("config_hash") or manifest.get("config_hash"),
        "funnel": funnel(recs),
    }


def api_overview():
    cfg = load_config()
    runs = [run_meta(r) for r in list_run_ids()]
    groups = {"real": [], "ablation": [], "placebo": [], "mock": []}
    for r in runs:
        groups.setdefault(r["kind"], []).append(r["id"])
    funnels = {}
    for kind, ids in groups.items():
        recs = []
        for rid in ids:
            recs += load_records(rid)
        funnels[kind] = {"runs": ids, "funnel": funnel(recs), "n": len(recs)}
    real_ids = groups["real"] + groups["ablation"]
    recs = []
    for rid in real_ids:
        recs += load_records(rid)
    funnels["real_all"] = {"runs": real_ids, "funnel": funnel(recs), "n": len(recs)}
    by_proto = collections.OrderedDict()
    for p in ("0.1", "0.2", "0.3", "0.4"):
        ids = [r["id"] for r in runs if r["kind"] in ("real", "ablation") and r["protocol"] == p]
        if ids:
            by_proto[p] = protocol_stats(p, ids)
            funnels["p" + p] = {"runs": ids, "funnel": by_proto[p]["funnel"], "n": by_proto[p]["n"]}
    # best near miss among real LLM runs
    best = None
    for rid in real_ids:
        for rec in load_records(rid):
            m = dev_metrics(rec)
            t = num(m.get("ic_tstat_nw"))
            if t is not None and (best is None or t > best["t"]):
                best = {"run": rid, "id": rec["id"], "name": (rec.get("thesis") or {}).get("name"), "t": t,
                        "net_sharpe": num(m.get("net_sharpe")), "status": status_label(rec), "key": "%s/%s" % (rid, rec["id"])}
    val_fail = []
    for rid in real_ids:
        for rec in load_records(rid):
            if dev_passed(rec) and not val_passed(rec) and rec.get("validation"):
                val_fail.append(cand_light(rid, rec))
    return {
        "lab_dir": LAB_DIR,
        "config": cfg,
        "protocols": protocol_configs(),
        "by_protocol": by_proto,
        "journey": journey(),
        "gates": gate_pair(cfg),
        "thesis_fixes": thesis_fixes(),
        "journal_url": JOURNAL_URL,
        "runs": runs,
        "funnels": funnels,
        "best_near_miss": best,
        "validation_failures": val_fail,
        "tokens_total": sum(r["tokens"] or 0 for r in runs if r["kind"] != "mock"),
        "revisions": parse_revisions(),
        "role_tokens": role_tokens(runs),
        "holdout_touched_any": any(r["holdout_touched"] for r in runs),
        "now": time.time(),
    }


def protocol_configs():
    out = collections.OrderedDict()
    for p, rel in PROTO_CONFIG.items():
        c = parse_config(read_text(os.path.join(LAB_DIR, rel)) or "")
        if not c:
            continue
        sc, sp, st = c.get("scope") or {}, c.get("splits") or {}, c.get("stats") or {}
        out[p] = {"label": PROTO_LABEL[p], "file": rel, "horizon_days": sc.get("horizon_days") or 1, "purge_days": sp.get("purge_days"),
                  "nw_lag": st.get("nw_lag"), "extended": bool((c.get("data") or {}).get("extended")), "gates": c.get("gates"),
                  "one_way_bps": (c.get("costs") or {}).get("one_way_bps"), "construction": (c.get("portfolio") or {}).get("construction"),
                  "smoothing_halflife_days": (c.get("portfolio") or {}).get("smoothing_halflife_days")}
    return out


def idea_dot(rid, rec):
    m = dev_metrics(rec)
    return {"run": rid, "id": rec.get("id"), "key": "%s/%s" % (rid, rec.get("id")), "name": (rec.get("thesis") or {}).get("name"),
            "t": num(m.get("ic_tstat_nw")), "net_sharpe": num(m.get("net_sharpe")), "gross_sharpe": num(m.get("gross_sharpe")),
            "turnover": num(m.get("mean_daily_turnover")), "dev_passed": dev_passed(rec), "val_passed": val_passed(rec), "run_label": run_label(rid)[0]}


def group_stats(ids):
    recs, dots = [], []
    for rid in ids:
        for rec in load_records(rid):
            recs.append(rec)
            if reached_dev(rec):
                dots.append(idea_dot(rid, rec))
    new = [r for r in recs if not r.get("parent_id")]
    open_ = [d for d in dots if not d["dev_passed"] and d["t"] is not None]
    best = max(open_, key=lambda d: d["t"]) if open_ else None
    tos = sorted(d["turnover"] for d in dots if d["turnover"] is not None)
    return {"runs": ids, "n": len(recs), "new_ideas": len(new), "funnel": funnel(recs), "backtested": len(dots),
            "thesis_rejected": sum(1 for r in recs if r.get("status") == "rejected_thesis"),
            "gross_pos": sum(1 for d in dots if (d["gross_sharpe"] or 0) > 0), "net_pos": sum(1 for d in dots if (d["net_sharpe"] or 0) > 0),
            "dev_pass": sum(1 for d in dots if d["dev_passed"]), "val_pass": sum(1 for d in dots if d["val_passed"]),
            "median_turnover": tos[len(tos) // 2] if tos else None, "best_open": best, "dots": dots,
            "tokens": sum(num(((r.get("budget_spent") or {}).get("tokens"))) or 0 for r in recs)}


def protocol_stats(p, ids):
    g = group_stats(ids)
    g["protocol"] = p
    g["label"] = PROTO_LABEL.get(p, p)
    return g


def journey():
    have = set(list_run_ids())
    out = []
    for st in JOURNEY:
        ids = [r for r in st["runs"] if r in have]
        if not ids:
            continue
        g = group_stats(ids)
        protos = sorted(set(run_meta(r)["protocol"] for r in ids))
        out.append(dict(st, runs=ids, protocols=protos, stats=g))
    return out


def thesis_fixes():
    out = []
    for rid in list_run_ids():
        for rec in load_records(rid):
            tf = rec.get("thesis_fix")
            if not tf:
                continue
            out.append({"run": rid, "id": rec.get("id"), "key": "%s/%s" % (rid, rec.get("id")), "run_label": run_label(rid)[0], "kind": tf.get("kind"),
                        "instruction": tf.get("instruction"), "original_name": (tf.get("original_thesis") or {}).get("name"), "fixed_name": tf.get("fixed_name"),
                        "second_verdict": tf.get("second_verdict"), "status": status_label(rec), "t": num(dev_metrics(rec).get("ic_tstat_nw"))})
    return out


def role_tokens(runs):
    agg = collections.OrderedDict()
    for r in runs:
        if r["kind"] not in ("real", "ablation"):
            continue
        for role, v in (r["by_role"] or {}).items():
            a = agg.setdefault(role, {"calls": 0, "tokens_in": 0, "tokens_out": 0})
            a["calls"] += v.get("calls", 0)
            a["tokens_in"] += v.get("tokens_in", 0)
            a["tokens_out"] += v.get("tokens_out", 0)
    return agg


def ledger_summary(rid):
    d = run_dir(rid)
    rows = read_jsonl(os.path.join(d, "ledger.jsonl"))
    finals = {}
    for e in rows:
        if e.get("event") == "candidate_final":
            finals[e.get("id")] = {"seconds": e.get("seconds"), "tokens": e.get("tokens"), "tool_calls": e.get("tool_calls")}
    return finals


def api_run(rid):
    if not run_dir(rid):
        return None
    meta = run_meta(rid)
    d = run_dir(rid)
    manifest = read_json(os.path.join(d, "manifest.json")) or {}
    cands = [cand_light(rid, r) for r in load_records(rid)]
    finals = ledger_summary(rid)
    for c in cands:
        c["ledger"] = finals.get(c["id"])
    prov = manifest.get("provenance") or {}
    dl = manifest.get("download_report") or {}
    return {
        "run": meta,
        "candidates": cands,
        "manifest": {
            "created": manifest.get("created_utc"),
            "protocol_version": manifest.get("protocol_version"),
            "config_hash": manifest.get("config_hash"),
            "code_version": manifest.get("code_version"),
            "data_fingerprint": manifest.get("data_fingerprint"),
            "models": manifest.get("models"),
            "flags": manifest.get("flags"),
            "provenance": prov,
            "tickers": dl.get("tickers_with_data"),
            "first_date": dl.get("first_date"),
            "last_date": dl.get("last_date"),
        },
    }


# --------------------------------------------------------------------------- explanations
def fx(x, nd=2):
    return "n/a" if x is None else ("%.*f" % (nd, x))


def gate_sentence(name, chk, dev, gates_cfg):
    v, thr = num(chk.get("value")), chk.get("threshold")
    gross, net = num(dev.get("gross_sharpe")), num(dev.get("net_sharpe"))
    bps = dev.get("base_bps")
    if name == "coverage":
        return ("bad", "Too few stocks were scored", "Only %s%% of stock-days received a score (the gate needs at least %s%%)." % (fx((v or 0) * 100, 0), fx((thr or 0) * 100, 0)))
    if name == "mean_ic>min":
        return ("bad", "The ranking does not predict returns", "Average rank IC is %s, which is not above %s. Higher scores did not earn higher forward returns." % (fx(v, 4), fx(thr, 1)))
    if name == "ic_tstat_nw":
        return ("bad", "Not distinguishable from noise", "Newey-West t-statistic is %s; the gate needs %s or more. With this many days a t this low is what pure noise produces." % (fx(v, 2), fx(thr, 1)))
    if name == "net_sharpe>min":
        if gross is not None and gross > 0:
            return ("bad", "Costs eat the edge", "Gross Sharpe is %s, but after %s bps one-way trading cost it is %s. There is a signal, but not a tradable one." % (fx(gross), fx(bps, 1), fx(net)))
        return ("bad", "No edge even before costs", "Gross Sharpe is already %s, so costs are not the main problem: the signal itself earns nothing." % fx(gross))
    if name == "mean_daily_turnover":
        return ("bad", "Trades too much", "Turns over %s of the book per day (limit %s)." % (fx(v, 2), fx(thr, 2)))
    if name == "complexity_nodes":
        return ("bad", "Too complex", "The formula has %s code nodes (limit %s). Complex formulas fit noise more easily." % (fx(v, 0), fx(thr, 0)))
    return ("bad", "%s failed" % name, "Value %s against threshold %s." % (fx(v, 4), thr))


def explain(rid, rec, manifest):
    items = []
    dev = dev_metrics(rec)
    val = val_metrics(rec)
    cfg = load_config()
    gates_cfg = (cfg.get("gates") or {})
    st = rec.get("status")
    review = rec.get("thesis_review") or {}
    cp = critic_prompt_version(manifest)

    if review:
        issues = review.get("issues") or []
        if review.get("verdict") == "reject":
            items.append({"tone": "warn", "title": "The thesis critic said no" + (" (critic prompt %s)" % cp if cp in ("v1", "v2") else ""),
                          "detail": (review.get("mechanism_assessment") or "")[:600],
                          "bullets": issues[:4]})
        else:
            items.append({"tone": "good", "title": "The thesis critic approved the idea",
                          "detail": (review.get("mechanism_assessment") or "")[:500],
                          "bullets": issues[:3]})
    elif st != "rejected_thesis" and (manifest.get("flags") or {}).get("use_critic") is False:
        items.append({"tone": "neutral", "title": "No thesis critic in this run", "detail": "This arm switched the critics off on purpose, so the idea went straight to coding.", "bullets": []})

    if st == "invalid_code" or (not has_valid_code(rec) and rec.get("attempts")):
        att = rec.get("attempts") or []
        errs = [a.get("error") or "" for a in att]
        nodes = []
        for e in errs:
            m = re.search(r"(\d+) AST nodes > (\d+)", e)
            if m:
                nodes.append(int(m.group(1)))
        if nodes:
            items.append({"tone": "bad", "title": "Every code attempt was too complex",
                          "detail": "The vetting step rejects formulas above the complexity cap. The implementer was shown the error and retried, but the formula did not get simpler: %s nodes across %d attempts." % (" then ".join(str(n) for n in nodes), len(nodes)),
                          "bullets": ["The system labels this a coding bug, but it is really a complexity-cap violation."]})
        else:
            items.append({"tone": "bad", "title": "Code never passed the checks", "detail": "; ".join(e for e in errs if e)[:400], "bullets": []})

    gd = rec.get("gates_dev") or {}
    if reached_dev(rec):
        failed = gd.get("failed") or []
        checks = gd.get("checks") or {}
        for name in failed:
            tone, title, detail = gate_sentence(name, checks.get(name) or {}, dev, gates_cfg)
            items.append({"tone": tone, "title": title, "detail": detail, "bullets": []})
        if gd.get("passed"):
            items.append({"tone": "good", "title": "Passed every development gate",
                          "detail": "t-stat %s, net Sharpe %s, turnover %s per day." % (fx(num(dev.get("ic_tstat_nw"))), fx(num(dev.get("net_sharpe"))), fx(num(dev.get("mean_daily_turnover")))),
                          "bullets": []})
            t, thr = num(dev.get("ic_tstat_nw")), num((checks.get("ic_tstat_nw") or {}).get("threshold"))
            ntr = (rec.get("dev") or {}).get("n_trials_so_far")
            if t is not None and thr is not None and t - thr < 0.1:
                items.append({"tone": "warn", "title": "It cleared the bar by a hair",
                              "detail": "t = %s against a gate of %s, after %s development trials. With that many looks, a pass this thin is what luck alone produces now and then. The gate does not account for the number of trials." % (fx(t, 3), fx(thr, 1), ntr if ntr is not None else "several"),
                              "bullets": []})
            ci = dev.get("net_sharpe_ci95")
            if isinstance(ci, list) and len(ci) == 2 and ci[0] is not None and ci[1] is not None and ci[0] < 0 < ci[1]:
                items.append({"tone": "warn", "title": "Net Sharpe is positive, but not reliably",
                              "detail": "Net Sharpe %s, but the 95%% bootstrap interval runs from %s to %s, so zero is inside it. The gate only asks for 'greater than zero'." % (fx(num(dev.get("net_sharpe"))), fx(ci[0]), fx(ci[1])),
                              "bullets": []})
        yp, yt = dev.get("ic_years_positive"), dev.get("ic_years_total")
        if gd.get("passed") is False and num(dev.get("gross_sharpe")) is not None and num(dev.get("gross_sharpe")) > 0:
            by = dev.get("net_sharpe_by_bps") or {}
            if num(by.get("2.5")) is not None and num(by.get("2.5")) > 0 and num(dev.get("net_sharpe")) is not None and num(dev.get("net_sharpe")) <= 0:
                items.append({"tone": "info", "title": "It would survive cheaper trading", "detail": "Net Sharpe is positive at 2.5 bps (%s) but not at the assumed %s bps." % (fx(num(by.get("2.5"))), fx(dev.get("base_bps"), 1)), "bullets": []})
        if yp is not None and yt and yp < yt:
            items.append({"tone": "warn", "title": "Not stable across years", "detail": "Rank IC was positive in %d of %d development years." % (yp, yt), "bullets": []})

    if rec.get("validation"):
        vg = (rec["validation"].get("gates") or {})
        if vg.get("passed"):
            items.append({"tone": "good", "title": "Held up on validation data", "detail": "t-stat %s and net Sharpe %s on 2019-2021 data the idea had never been tuned on." % (fx(num(val.get("ic_tstat_nw"))), fx(num(val.get("net_sharpe")))), "bullets": []})
        else:
            bullets = []
            if num(dev.get("bucket_monotonicity")) is not None and num(val.get("bucket_monotonicity")) is not None:
                bullets.append("Quintile monotonicity went from %s to %s: the top-ranked stocks no longer beat the bottom-ranked ones." % (fx(dev.get("bucket_monotonicity"), 1), fx(val.get("bucket_monotonicity"), 1)))
            if num(dev.get("net_sharpe")) is not None and num(val.get("net_sharpe")) is not None:
                bullets.append("Net Sharpe went from %s to %s." % (fx(dev.get("net_sharpe")), fx(val.get("net_sharpe"))))
            items.append({"tone": "bad", "title": "It did not survive out of sample",
                          "detail": "Development t-stat %s fell to %s on validation (gate %s). One of the six validation looks was spent finding this out." % (
                              fx(num(dev.get("ic_tstat_nw"))), fx(num(val.get("ic_tstat_nw"))), fx(num(((vg.get("checks") or {}).get("ic_tstat_nw") or {}).get("threshold")), 2)),
                          "bullets": bullets})

    cr = rec.get("critic_results") or {}
    if cr:
        flags = cr.get("suspicious_flags") or []
        items.append({"tone": "info", "title": "Results critic (language model): %s" % str(cr.get("diagnosis") or "").replace("_", " "),
                      "detail": (cr.get("assessment") or "")[:700],
                      "bullets": flags[:3]})

    dsr = (rec.get("dev") or {}).get("dsr") or {}
    if num(dsr.get("dsr")) is not None and dsr["dsr"] < 1e-6:
        items.append({"tone": "info", "title": "Ignore the Deflated Sharpe on this record",
                      "detail": "It reads %.1e, but the estimator is mis-scaled (known defect, see Failure lab): trial Sharpes are dominated by cost-killed strategies, so the benchmark is absurdly high. It is informational only and not used as a gate." % dsr["dsr"],
                      "bullets": []})
    return items


def audit_rows_for(rid, cid):
    d = run_dir(rid)
    ledger = read_jsonl(os.path.join(d, "ledger.jsonl"))
    finals = sorted((float(e["ts"]), e.get("id")) for e in ledger if e.get("event") == "candidate_final" and e.get("ts") is not None)
    start = None
    end = None
    prev = None
    for ts, i in finals:
        if i == cid:
            start, end = prev, ts
            break
        prev = ts
    rows = read_jsonl(os.path.join(d, "llm_audit.jsonl"))
    out = []
    if end is None:
        return out
    for r in rows:
        try:
            ts = float(r.get("ts"))
        except (TypeError, ValueError):
            continue
        if (start is None or ts > start) and ts <= end + 0.01:
            out.append({
                "role": r.get("role"), "model": r.get("model"), "status": r.get("status"),
                "tokens_in": r.get("tokens_in"), "tokens_out": r.get("tokens_out"), "latency": r.get("latency_sec"),
                "user": (r.get("user") or "")[:5000], "raw": (r.get("raw") or "")[:5000],
            })
    return out


def api_candidate(rid, cid):
    d = run_dir(rid)
    if not d or not cid or not SAFE_ID.match(cid):
        return None
    rec = read_json(os.path.join(d, "records", cid + ".json"))
    if not isinstance(rec, dict):
        return None
    manifest = read_json(os.path.join(d, "manifest.json")) or {}
    attempts = rec.get("attempts") or []
    good = [a for a in attempts if a.get("ok")]
    chosen = (good[-1] if good else (attempts[-1] if attempts else {})) or {}
    cfg = load_config()
    proto = str(rec.get("protocol_version") or manifest.get("protocol_version") or "0.1")
    pcfg = protocol_configs().get(proto) or {}
    return {
        "origin": candidate_origin(rid, rec, manifest),
        "protocol": {"id": proto, "label": PROTO_LABEL.get(proto, proto), "horizon_days": pcfg.get("horizon_days") or 1},
        "light": cand_light(rid, rec),
        "run": {"id": rid, "label": run_label(rid)[0], "kind": run_kind(rid, manifest, read_json(os.path.join(d, "summary.json")) or {}), "critic_prompt": critic_prompt_version(manifest)},
        "record": {k: rec.get(k) for k in ("thesis", "thesis_review", "critic_results", "dev", "validation", "gates_dev", "validator", "vet", "attempts", "detected_issues", "diagnosis", "parent_id", "revised_by", "budget_spent", "planner_note")},
        "code": chosen.get("code"),
        "formula": chosen.get("formula_explanation"),
        "normalization": chosen.get("normalization_and_missing_rules"),
        "explain": explain(rid, rec, manifest),
        "audit": audit_rows_for(rid, cid),
        "gates_cfg": manifest.get("gates") or cfg.get("gates"),
        "siblings": [x["id"] for x in [cand_light(rid, r) for r in load_records(rid)]],
    }


_cards_cache = {"key": None, "cards": {}}


def paper_cards():
    """Minimal reader for alpha_lab/papercards.yaml (a list of flat mappings). Standard library only."""
    path = os.path.join(LAB_DIR, "alpha_lab", "papercards.yaml")
    key = _stat_key(path)
    if key is None:
        return {}
    if _cards_cache["key"] == key:
        return _cards_cache["cards"]
    cards, cur = collections.OrderedDict(), None
    for raw in (read_text(path) or "").splitlines():
        line = _strip_comment(raw)
        if not line.strip():
            continue
        m = re.match(r"^-\s+id:\s*(.+)$", line)
        if m:
            cur = {"id": _scalar(m.group(1))}
            cards[cur["id"]] = cur
            continue
        m = re.match(r"^\s+([a-z_]+):\s*(.*)$", line)
        if m and cur is not None:
            cur[m.group(1)] = _scalar(m.group(2))
    _cards_cache.update(key=key, cards=cards)
    return cards


def candidate_origin(rid, rec, manifest):
    flags = manifest.get("flags") or {}
    d = run_dir(rid)
    cards = paper_cards()
    hist = read_json(os.path.join(d, "paper_cards_history.json")) or {}
    cited = set(rec.get("paper_cards_cited") or [])
    shown = []
    for cid in rec.get("paper_cards_shown") or []:
        c = cards.get(cid) or {}
        shown.append({"id": cid, "theme": c.get("theme"), "ref": c.get("ref"), "family": c.get("family"), "mechanism": c.get("mechanism"),
                      "cited": cid in cited, "history": [{k: h.get(k) for k in ("run", "id", "name", "status", "t", "ns", "protocol")} for h in (hist.get(cid) or [])][:6]})
    tf = rec.get("thesis_fix")
    fix = None
    if tf:
        fr = tf.get("first_review") or {}
        fix = {"kind": tf.get("kind"), "instruction": tf.get("instruction"), "original_name": (tf.get("original_thesis") or {}).get("name"),
               "fixed_name": tf.get("fixed_name"), "second_verdict": tf.get("second_verdict"), "first_issues": (fr.get("issues") or [])[:3]}
    return {
        "cross_memory": bool(flags.get("cross_memory")), "memory_runs": len(flags.get("cross_memory_runs") or []),
        "rich_feedback": bool(flags.get("rich_feedback")), "novelty": rec.get("novelty_check") or [],
        "cards_shown": shown, "cards_cited": sorted(cited), "thesis_fix": fix, "cards_history": os.path.isfile(os.path.join(d, "paper_cards_history.json")), "known_effect": (rec.get("thesis") or {}).get("known_effect"),
    }


# --------------------------------------------------------------------------- revisions / docs
def parse_revisions():
    txt = read_text(os.path.join(DOCS_DIR, "SYSTEM_REVISIONS.md")) or ""
    rows = []
    for line in txt.splitlines():
        line = line.strip()
        if not line.startswith("|") or line.startswith("|---") or line.startswith("| #"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 8 or not cells[0].isdigit():
            continue
        date = cells[1]
        kept = cells[7]
        dl, kl = date.lower(), kept.lower()
        if "proposed" in dl and "not applied" in dl:
            state = "proposed"
        elif kl.startswith(("kept", "approved")) or "promoted" in dl or "live" in dl:
            state = "applied"
        elif "pending" in kl or "proposed" in dl:
            state = "proposed"
        else:
            state = "open"
        rows.append({"n": int(cells[0]), "date": date, "observed": cells[2], "diagnosis": cells[3], "change": cells[4],
                     "plan": cells[5], "result": cells[6], "kept": kept, "state": state})
    return rows


def api_docs():
    out = []
    for key, (title, group) in DOC_FILES.items():
        txt = read_text(os.path.join(DOCS_DIR, key + ".md"))
        if txt is not None:
            out.append({"key": key, "title": title, "group": group, "chars": len(txt)})
    return out


def api_doc(name):
    if name not in DOC_FILES:
        return None
    txt = read_text(os.path.join(DOCS_DIR, name + ".md"))
    if txt is None:
        return None
    return {"key": name, "title": DOC_FILES[name][0], "group": DOC_FILES[name][1], "text": txt, "journal_url": JOURNAL_URL}


# --------------------------------------------------------------------------- failure lab
CURATED_NAMED = {"C001", "C008"}   # SYSTEM_REVISIONS #1: rejections that named a real defect
CURATED_GENERIC = {"C002", "C004", "C005"}   # SYSTEM_REVISIONS #1: generic rejections


def api_failures():
    out = {}
    # 1) critic over-rejection: Run A vs Run B
    a_recs = load_records("real_a")
    rejected = []
    for r in a_recs:
        if r.get("status") == "rejected_thesis":
            rv = r.get("thesis_review") or {}
            label = "named defect" if r["id"] in CURATED_NAMED else ("generic worry" if r["id"] in CURATED_GENERIC else "unlabelled")
            rejected.append({"id": r["id"], "name": (r.get("thesis") or {}).get("name"), "issue": (rv.get("issues") or [""])[0], "label": label, "key": "real_a/%s" % r["id"]})
    out["overreject"] = {
        "a": run_meta("real_a") if run_dir("real_a") else None,
        "b": run_meta("real_b_v2critic") if run_dir("real_b_v2critic") else None,
        "rejected": rejected,
        "bench": {v: read_json(os.path.join(RUNS_DIR, "critic_bench_%s.json" % v)) for v in ("v1", "v2")},
    }
    # 2) dev-pass / validation-fail cases
    cases = []
    for rid in list_run_ids():
        meta_kind = run_meta(rid)["kind"]
        if meta_kind in ("placebo", "mock"):
            continue
        for rec in load_records(rid):
            if dev_passed(rec) and rec.get("validation") and not val_passed(rec):
                c = cand_light(rid, rec)
                dm, vm = dev_metrics(rec), val_metrics(rec)
                c["dev_full"] = {k: dm.get(k) for k in ("ic_mean", "ic_tstat_nw", "net_sharpe", "gross_sharpe", "net_sharpe_ci95", "bucket_monotonicity", "bucket_mean_returns_bps", "ic_by_year", "mean_daily_turnover")}
                c["val_full"] = {k: vm.get(k) for k in ("ic_mean", "ic_tstat_nw", "net_sharpe", "gross_sharpe", "net_sharpe_ci95", "bucket_monotonicity", "bucket_mean_returns_bps", "ic_by_year", "mean_daily_turnover")}
                c["gates_dev"] = rec.get("gates_dev")
                c["gates_val"] = (rec.get("validation") or {}).get("gates")
                c["n_trials"] = (rec.get("dev") or {}).get("n_trials_so_far")
                c["dsr"] = (rec.get("dev") or {}).get("dsr")
                c["explain"] = explain(rid, rec, read_json(os.path.join(run_dir(rid), "manifest.json")) or {})
                cases.append(c)
    out["knife_edge"] = cases
    # 3) complexity-cap failures
    cx = []
    for rid in list_run_ids():
        for rec in load_records(rid):
            if rec.get("status") == "invalid_code":
                nodes = []
                for a in rec.get("attempts") or []:
                    m = re.search(r"(\d+) AST nodes > (\d+)", a.get("error") or "")
                    if m:
                        nodes.append({"nodes": int(m.group(1)), "cap": int(m.group(2))})
                pv = str(rec.get("protocol_version") or "0.1")
                cx.append({"run": rid, "run_label": run_label(rid)[0], "id": rec["id"], "name": (rec.get("thesis") or {}).get("name"), "nodes": nodes,
                           "key": "%s/%s" % (rid, rec["id"]), "classified_as": [a.get("failure_class") for a in rec.get("attempts") or []][:3],
                           "protocol": pv, "hint": pv != "0.1" and rid not in NO_CODE_HINT})
    out["complexity"] = cx
    # coded attempts with and without the code-size hint (revision #8), for a fair denominator
    tried = {"hint": {"tried": 0, "failed": 0}, "no_hint": {"tried": 0, "failed": 0}}
    for rid in list_run_ids():
        if run_meta(rid)["kind"] in ("placebo", "mock"):
            continue
        for rec in load_records(rid):
            if rec.get("attempts"):
                pv = str(rec.get("protocol_version") or "0.1")
                k = "hint" if (pv != "0.1" and rid not in NO_CODE_HINT) else "no_hint"
                tried[k]["tried"] += 1
                if rec.get("status") == "invalid_code" and any(re.search(r"AST nodes >", a.get("error") or "") for a in rec.get("attempts") or []):
                    tried[k]["failed"] += 1
    out["complexity_tried"] = tried
    # 4) the same signal re-invented in different runs. Different wording and different code can still
    #    give a bit-for-bit identical development IC, which is the evidence used here (no cross-run memory).
    fp = collections.defaultdict(list)
    for rid in list_run_ids():
        if run_kind(rid, read_json(os.path.join(run_dir(rid), "manifest.json")) or {}, {}) in ("placebo", "mock"):
            continue
        for rec in load_records(rid):
            m = dev_metrics(rec)
            ic = num(m.get("ic_mean"))
            if ic is not None:
                mf = read_json(os.path.join(run_dir(rid), "manifest.json")) or {}
                fp[round(ic, 9)].append({"run": rid, "run_label": run_label(rid)[0], "id": rec["id"], "name": (rec.get("thesis") or {}).get("name"),
                                         "ic": ic, "t": num(m.get("ic_tstat_nw")), "net_sharpe": num(m.get("net_sharpe")), "key": "%s/%s" % (rid, rec["id"]),
                                         "memory": bool((mf.get("flags") or {}).get("cross_memory")), "created": mf.get("created_utc") or ""})
    rep = []
    for f, items in fp.items():
        runs = set(i["run"] for i in items)
        if len(runs) >= 2:
            rep.append({"fingerprint": "%.6f" % f, "items": items, "n_runs": len(runs), "identical_results": True})
    rep.sort(key=lambda x: (-x["n_runs"], x["fingerprint"]))
    out["repeats"] = rep
    # Which runs did the repeating? The first appearance of a signal is not a repeat; every later one is.
    split = {"memory": {"repeats": 0, "backtested": 0}, "no_memory": {"repeats": 0, "backtested": 0}}
    for items in fp.values():
        items = sorted(items, key=lambda i: (i["created"], i["run"]))
        first_run = items[0]["run"]
        for i in items:
            k = "memory" if i["memory"] else "no_memory"
            split[k]["backtested"] += 1
            if i["run"] != first_run:
                split[k]["repeats"] += 1
    out["repeat_split"] = split
    # Thesis rejections under the 5-day protocols, by kind (the current bottleneck)
    dup_re = re.compile(r"duplicat|\brepeats?\b|already[- ]tested|previously (tested|tried|reviewed)|same (design|architecture|family)", re.I)
    kinds = []
    for rid in list_run_ids():
        mt = run_meta(rid)
        if mt["kind"] in ("placebo", "mock") or mt["protocol"] == "0.1":
            continue
        for rec in load_records(rid):
            if rec.get("status") != "rejected_thesis":
                continue
            tr = rec.get("thesis_review") or {}
            first = str((tr.get("issues") or [""])[0])
            if dup_re.search(first):
                kind = "near-duplicate"
            elif re.search(r"infeasib", first, re.I):
                kind = "said infeasible"
            elif re.search(r"\bdirection|\binvert|\bsign\b|\breverse", first, re.I):
                kind = "sign or formula"
            else:
                kind = "mechanism"
            kinds.append({"run": rid, "run_label": mt["label"], "protocol": mt["protocol"], "stage": mt["stage"], "id": rec["id"], "key": "%s/%s" % (rid, rec["id"]),
                          "name": (rec.get("thesis") or {}).get("name"), "issue": first[:260], "kind": kind, "fixable": tr.get("fixable")})
    out["thesis_rejections"] = kinds
    # 5) DSR example
    out["dsr"] = [{"key": c["key"], "name": c["name"], "dsr": c["dsr"]} for c in cases if c.get("dsr")]
    out["revisions"] = parse_revisions()
    return out


# --------------------------------------------------------------------------- trust
def calib_groups(cal, gate_t, gdev=None):
    groups = {}
    for name in ("noise", "expr"):
        rows = cal.get(name) or []
        ts = [num(r.get("ic_tstat_nw")) for r in rows]
        ns = [num(r.get("net_sharpe")) for r in rows]
        high = [i for i, t in enumerate(ts) if t is not None and t >= gate_t]
        gd = gdev or {}

        def dev_ok(r):
            # recomputed with the CURRENT gates; the stored "pass" flag was set with the gates in force when the calibration ran
            t, ic, nsr, to = num(r.get("ic_tstat_nw")), num(r.get("ic_mean")), num(r.get("net_sharpe")), num(r.get("mean_daily_turnover"))
            if None in (t, ic, nsr):
                return bool(r.get("pass"))
            ok = ic > (gd.get("min_mean_ic") or 0) and t >= gate_t and nsr > (gd.get("min_net_sharpe") or 0) and (to is None or to <= (gd.get("max_mean_daily_turnover") or 9))
            pg = num(gd.get("min_net_pnl_tstat"))       # protocol v0.4 only
            if pg is not None:
                pt = num(r.get("net_pnl_tstat"))
                ok = ok and pt is not None and pt >= pg
            return ok
        passers = [r for r in rows if dev_ok(r)]
        groups[name] = {
            "n": len(rows),
            "t": [round(t, 3) for t in ts if t is not None],
            "n_pass": len(passers),
            "n_val_unknown": sum(1 for r in passers if r.get("val_pass") is None),
            "n_high_t": len(high),
            "high_t_all_lost_money": all((ns[i] is not None and ns[i] <= 0) for i in high) if high else None,
            "median_net_sharpe": sorted(x for x in ns if x is not None)[len([x for x in ns if x is not None]) // 2] if any(x is not None for x in ns) else None,
            "n_val_checked": sum(1 for r in rows if r.get("val_pass") is not None),
            "n_val_pass": sum(1 for r in rows if r.get("val_pass") is True),
        }
    return groups


def api_trust():
    gdev = (load_config().get("gates") or {}).get("dev") or {}
    gate_t = gdev.get("min_ic_tstat_nw", 2.33)
    cals = collections.OrderedDict()
    for p, fn in CALIB_FILE.items():
        cal = read_json(os.path.join(RUNS_DIR, "calibration", fn))
        if cal:
            pc = parse_config(read_text(os.path.join(LAB_DIR, PROTO_CONFIG[p])) or "") or {}
            pg = ((pc.get("gates") or {}).get("dev")) or gdev          # each calibration is judged with its own protocol's gates
            cals[p] = dict(calib_groups(cal, pg.get("min_ic_tstat_nw", gate_t), pg), label=PROTO_LABEL[p])
    groups = cals.get("0.1") or calib_groups({}, gate_t, gdev)
    null_runs = []
    for rid in list_run_ids():
        meta = run_meta(rid)
        if meta["kind"] != "placebo":
            continue
        null_runs.append({"meta": meta, "candidates": [cand_light(rid, r) for r in load_records(rid)]})
    return {
        "gate_t": gate_t,
        "calibration": groups,
        "calibrations": cals,
        "null_runs": null_runs,
        "selftest": read_json(os.path.join(RUNS_DIR, "_selftest", "selftest_report.json")),
        "bench": {v: read_json(os.path.join(RUNS_DIR, "critic_bench_%s.json" % v)) for v in ("v1", "v2")},
    }


# --------------------------------------------------------------------------- compare
def run_metrics(rid):
    meta = run_meta(rid)
    recs = load_records(rid)
    tried = [r for r in recs if r.get("attempts")]
    first_ok = sum(1 for r in tried if (r["attempts"][0] or {}).get("ok"))
    ever_ok = sum(1 for r in tried if has_valid_code(r))
    repaired = sum(1 for r in tried if not (r["attempts"][0] or {}).get("ok") and has_valid_code(r))
    meta.update({
        "reached_dev": sum(1 for r in recs if reached_dev(r)),
        "dev_pass": sum(1 for r in recs if dev_passed(r)),
        "val_pass": sum(1 for r in recs if val_passed(r)),
        "thesis_rejected": sum(1 for r in recs if r.get("status") == "rejected_thesis"),
        "invalid_code": sum(1 for r in recs if r.get("status") == "invalid_code"),
        "first_try_valid": (first_ok / len(tried)) if tried else None,
        "ever_valid": (ever_ok / len(tried)) if tried else None,
        "repaired_ok": repaired,
        "n_coded_tried": len(tried),
    })
    return meta


def api_compare():
    rows = [run_metrics(r) for r in list_run_ids()]
    return {"runs": rows}


# --------------------------------------------------------------------------- holdout
def api_holdout():
    cfg = load_config()
    split = ((cfg.get("splits") or {}).get("holdout")) or ["2022-01-01", "2099-12-31"]
    runs = [run_meta(r) for r in list_run_ids()]
    found = []
    for pat in ("holdout*", os.path.join("*", "holdout*")):
        for p in glob.glob(os.path.join(RUNS_DIR, pat)):
            found.append(os.path.relpath(p, LAB_DIR))
    loaded = []
    for r in runs:
        for e in read_jsonl(os.path.join(RUNS_DIR, r["id"], "ledger.jsonl")):
            if e.get("event") in ("run_start", "run_resume") and e.get("holdout_loaded"):
                loaded.append(r["id"])
                break
    return {
        "window": split,
        "runs_checked": [{"id": r["id"], "label": r["label"], "kind": r["kind"], "holdout_touched": r["holdout_touched"]} for r in runs],
        "result_files": sorted(set(found)),
        "ledger_loaded_in": sorted(set(loaded)),
        "val_end": ((cfg.get("splits") or {}).get("validation") or [None, None])[1],
        "purge_days": (cfg.get("splits") or {}).get("purge_days"),
    }


# --------------------------------------------------------------------------- comments
def load_comments():
    try:
        with open(COMMENTS_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def save_comments(items):
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = COMMENTS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(items, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, COMMENTS_PATH)


def clip(s, n):
    return str(s or "")[:n]


def add_comment(body):
    text = clip(body.get("text"), 2000).strip()
    tag = body.get("tag")
    tgt = body.get("target") or {}
    if not text or tag not in COMMENT_TAGS or not tgt.get("type") or not tgt.get("key"):
        return None
    item = {
        "id": uuid.uuid4().hex[:12],
        "ts": time.time(),
        "author": clip(body.get("author"), 40).strip() or "Reviewer",
        "tag": tag,
        "text": text,
        "target": {"type": clip(tgt.get("type"), 30), "key": clip(tgt.get("key"), 200), "label": clip(tgt.get("label"), 200), "href": clip(tgt.get("href"), 200)},
        "resolved": False,
    }
    with _lock:
        items = load_comments()
        items.append(item)
        save_comments(items)
    return item


def comments_markdown():
    items = load_comments()
    by = collections.OrderedDict()
    for c in sorted(items, key=lambda c: c.get("ts", 0)):
        by.setdefault((c["target"].get("label") or c["target"].get("key")), []).append(c)
    tag_name = {"strength": "Strength", "concern": "Concern", "question": "Question", "idea": "Idea"}
    lines = ["# Reviewer notes", "", "Exported %s. %d notes." % (time.strftime("%Y-%m-%d %H:%M"), len(items)), ""]
    for label, cs in by.items():
        lines.append("## " + label)
        for c in cs:
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(c.get("ts", 0)))
            mark = " (resolved)" if c.get("resolved") else ""
            lines.append("- **%s**%s, %s, %s: %s" % (tag_name.get(c["tag"], c["tag"]), mark, c.get("author"), when, c["text"].replace("\n", " ")))
        lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------- http

# --------------------------------------------------------------------------- live run (the only thing here that starts a process)
LIVE_DIR = os.path.join(DATA_DIR, "live")
PYTHON_OVERRIDE = os.environ.get("ALPHA_LAB_PYTHON")
_live = {"proc": None, "run_id": None, "started": None, "ended": None, "rc": None, "log": None, "mode": None, "model": None, "cmd": None, "stopped": False}
_live_lock = threading.Lock()


MODS = ("numpy", "pandas", "scipy", "yaml", "openai")
_py_cache = {"t": 0, "res": None}


def python_candidates():
    import shutil
    home = os.path.expanduser("~")
    c = []
    if PYTHON_OVERRIDE:
        c.append(PYTHON_OVERRIDE)
    for rel in (".venv/bin/python", "venv/bin/python", ".venv/Scripts/python.exe"):
        c.append(os.path.join(LAB_DIR, rel))
    c.append(sys.executable)
    for name in ("python3", "python"):
        w = shutil.which(name)
        if w:
            c.append(w)
    fixed = ["~/anaconda3/bin/python", "~/miniconda3/bin/python", "~/miniforge3/bin/python", "~/opt/anaconda3/bin/python", "/opt/anaconda3/bin/python",
             "/opt/miniconda3/bin/python", "/opt/homebrew/bin/python3", "/usr/local/bin/python3", "/usr/bin/python3"]
    c += [os.path.expanduser(x) for x in fixed]
    for pat in ("~/.pyenv/versions/*/bin/python", "~/.conda/envs/*/bin/python", "~/anaconda3/envs/*/bin/python", "/opt/anaconda3/envs/*/bin/python",
                "~/miniconda3/envs/*/bin/python"):
        c += sorted(glob.glob(os.path.expanduser(pat)))
    seen, out = set(), []
    for x in c:
        if x and x not in seen and os.path.isfile(x) and os.access(x, os.X_OK):
            seen.add(x)
            out.append(x)
    return out


def probe_python(py):
    code = "import importlib,json\nr={}\nfor m in %r:\n    try:\n        importlib.import_module(m); r[m]=True\n    except Exception:\n        r[m]=False\nprint(json.dumps(r))" % (MODS,)
    try:
        out = subprocess.run([py, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, cwd=LAB_DIR, universal_newlines=True)
        return json.loads(out.stdout.strip().splitlines()[-1])
    except Exception:
        return None


def pick_python(force=False):
    """Try every Python we can find; use the first that has everything alpha_lab needs."""
    if not force and _py_cache["res"] and time.time() - _py_cache["t"] < 60:
        return _py_cache["res"]
    tried, best = [], None
    for py in python_candidates()[:14]:
        mods = probe_python(py)
        if mods is None:
            continue
        n = sum(1 for m in MODS if mods.get(m))
        tried.append({"python": py, "have": n, "missing": [m for m in MODS if not mods.get(m)]})
        if best is None or n > best["have"]:
            best = tried[-1]
        if n == len(MODS):
            break
    res = {"python": (best or {}).get("python") or sys.executable, "mods": {m: m not in (best or {}).get("missing", list(MODS)) for m in MODS}, "tried": tried}
    _py_cache.update(t=time.time(), res=res)
    return res


def lab_python():
    return pick_python()["python"]


def default_model():
    best = None
    for rid in list_run_ids():
        m = read_json(os.path.join(run_dir(rid), "manifest.json")) or {}
        if (m.get("llm") or "") == "mock" or (m.get("flags") or {}).get("placebo_permute_labels_seed") is not None:
            continue
        models = m.get("models") or {}
        vals = [v for v in models.values() if isinstance(v, str)]
        if vals:
            best = collections.Counter(vals).most_common(1)[0][0]
    return best or os.environ.get("OPENAI_MODEL") or ""


def preflight(force=False, user_python=None):
    if user_python and os.path.isfile(user_python) and os.access(user_python, os.X_OK):
        mods = probe_python(user_python) or {}
        pk = {"python": user_python, "mods": {m: bool(mods.get(m)) for m in MODS}, "tried": []}
    else:
        pk = pick_python(force)
    py, mods = pk["python"], pk["mods"]
    checks = []
    checks.append({"key": "lab", "ok": os.path.isdir(os.path.join(LAB_DIR, "alpha_lab")), "label": "alpha_lab code found", "detail": LAB_DIR})
    checks.append({"key": "data", "ok": os.path.isdir(os.path.join(LAB_DIR, "data", "cache")), "label": "Market data cache present", "detail": "data/cache is missing. Run: python -m alpha_lab.cli fetch-data"})
    checks.append({"key": "key", "ok": os.path.isfile(os.path.join(LAB_DIR, ".env")) or bool(os.environ.get("OPENAI_API_KEY")),
                   "label": "API key configured", "detail": "Put OPENAI_API_KEY in .env (same as for the CLI). This app only checks the file exists; it never reads it."})
    base = all(mods.get(m) for m in ("numpy", "pandas", "scipy", "yaml"))
    missing = [m for m in MODS if not mods.get(m)]
    checks.append({"key": "python", "ok": bool(base), "label": "A Python that can run alpha_lab", "detail": "Using %s. Missing packages: %s. Fix: %s -m pip install %s" % (py, ", ".join(missing) or "none", py, " ".join(("pyyaml" if m == "yaml" else m) for m in missing))})
    checks.append({"key": "openai", "ok": bool(mods.get("openai")), "label": "OpenAI package installed",
                   "detail": "Not found in any Python I could find (tried %d). Fix: %s -m pip install openai" % (len(pk.get("tried") or []), py)})
    return {"checks": checks, "python": py, "tried": pk.get("tried"), "default_model": default_model(), "protocols": protocols_available(),
            "ready_real": all(c["ok"] for c in checks), "ready_mock": all(c["ok"] for c in checks if c["key"] not in ("key", "openai"))}


def _live_wait(proc, log_fh):
    rc = proc.wait()
    try:
        log_fh.close()
    except Exception:
        pass
    with _live_lock:
        if _live.get("proc") is proc:
            _live["rc"] = rc
            _live["ended"] = time.time()


def live_running():
    p = _live.get("proc")
    return p is not None and p.poll() is None


# Evaluation protocols the live console can run. v0.1 is the original 1-day protocol (unchanged command).
# v0.2 = 5-day horizon with an overlapping book (system revision #7), run with the memory settings used in the v0.2 research runs.
PROTOCOLS = {
    "v01": {"label": "1-day horizon (v0.1, simple case)", "file": None, "args": []},
    "v05": {"label": "5-day horizon, point-in-time S&P 500 (v0.5) + paper cards", "file": "config/protocol_v05.yaml", "needs": "data/cache/ext_series.parquet",
            "args": ["--config", "config/protocol_v05.yaml", "--cross-memory", "--rich-feedback", "--novelty-check", "--paper-cards", "6"]},
}


def protocols_available():
    return [{"id": k, "label": v["label"], "available": all(os.path.isfile(os.path.join(LAB_DIR, x)) for x in (v.get("file"), v.get("needs")) if x)}
            for k, v in PROTOCOLS.items()]


def live_start(body):
    mode = "openai" if (body or {}).get("mode") == "openai" else "mock"
    model = str((body or {}).get("model") or "").strip()
    if model and not re.match(r"^[A-Za-z0-9_.:\-]{1,60}$", model):
        return 400, {"error": "bad model name"}
    if mode == "openai" and (body or {}).get("confirm") is not True:
        return 400, {"error": "confirmation required: this calls the OpenAI API"}
    with _live_lock:
        if live_running():
            return 409, {"error": "a live run is already in progress", "run_id": _live["run_id"]}
        up = str((body or {}).get("python") or "").strip() or None
        pf = preflight(user_python=up)
        if not (pf["ready_real"] if mode == "openai" else pf["ready_mock"]):
            return 412, {"error": "setup incomplete", "preflight": pf}
        proto = str((body or {}).get("protocol") or "v01")
        if proto not in PROTOCOLS:
            return 400, {"error": "unknown protocol"}
        pfile = PROTOCOLS[proto]["file"]
        for need in (pfile, PROTOCOLS[proto].get("needs")):
            if need and not os.path.isfile(os.path.join(LAB_DIR, need)):
                return 412, {"error": "%s not found in alpha_lab" % need}
        nudge = " ".join(str((body or {}).get("nudge") or "").split())
        naudio = str((body or {}).get("nudge_audio") or "")
        if len(nudge) > 2000:
            return 400, {"error": "the nudge is longer than 2000 characters"}
        if nudge and mode == "mock":
            return 400, {"error": "the dry run replays scripted ideas and ignores a nudge; use a real run"}
        if naudio and not (nudge and re.match(r"^nudge_[0-9_]{8,40}\.[a-z0-9]{2,5}$", naudio) and os.path.isfile(os.path.join(LIVE_DIR, naudio))):
            return 400, {"error": "bad or missing audio file for the nudge"}
        rid = "live_" + time.strftime("%Y%m%d_%H%M%S")
        cmd = [pf["python"], "-m", "alpha_lab.cli", "run", "--llm", mode, "--max-ideas", "1", "--critic-prompt", "v2", "--run-id", rid] + PROTOCOLS[proto]["args"]
        if mode == "openai" and model:
            cmd += ["--model", model]
        if nudge:
            cmd += (["--nudge-audio", os.path.join(LIVE_DIR, naudio), "--nudge-transcript", nudge] if naudio else ["--nudge", nudge])
        os.makedirs(LIVE_DIR, exist_ok=True)
        log_path = os.path.join(LIVE_DIR, rid + ".log")
        fh = open(log_path, "wb")
        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        kw = {"start_new_session": True} if os.name != "nt" else {}
        try:
            proc = subprocess.Popen(cmd, cwd=LAB_DIR, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, **kw)
        except Exception as exc:
            fh.close()
            return 500, {"error": "could not start: %s" % str(exc)[:160]}
        _live.update(proc=proc, run_id=rid, started=time.time(), ended=None, rc=None, log=log_path, mode=mode, model=model, cmd=" ".join(cmd[1:]), stopped=False,
                     protocol=proto, nudge=bool(nudge))
        threading.Thread(target=_live_wait, args=(proc, fh), daemon=True).start()
    return 200, {"ok": True, "run_id": rid, "mode": mode, "protocol": proto}


def live_stop():
    with _live_lock:
        p = _live.get("proc")
        if p is None or p.poll() is not None:
            return {"ok": True, "state": "idle"}
        _live["stopped"] = True
        try:
            if os.name != "nt":
                os.killpg(os.getpgid(p.pid), signal.SIGTERM)
            else:
                p.terminate()
        except Exception:
            try:
                p.terminate()
            except Exception:
                pass
    return {"ok": True, "state": "stopping"}


def live_status():
    with _live_lock:
        rid = _live.get("run_id")
        running = live_running()
        rc, started, ended = _live.get("rc"), _live.get("started"), _live.get("ended")
        log_path, mode, model, stopped, cmd = _live.get("log"), _live.get("mode"), _live.get("model"), _live.get("stopped"), _live.get("cmd")
        proto = _live.get("protocol") or "v01"
    if not rid:
        return {"state": "idle"}
    tail = ""
    if log_path and os.path.isfile(log_path):
        try:
            with open(log_path, "rb") as fh:
                fh.seek(0, os.SEEK_END)
                size = fh.tell()
                fh.seek(max(0, size - 6000))
                tail = fh.read().decode("utf-8", "replace")
        except OSError:
            tail = ""
    events = []
    d = run_dir(rid)
    cands = []
    if d:
        for e in read_jsonl(os.path.join(d, "ledger.jsonl"))[-60:]:
            events.append({k: e.get(k) for k in ("ts", "event", "id", "status", "diagnosis", "kind", "role") if e.get(k) is not None})
        cands = [r.get("id") for r in load_records(rid)]
    state = "running" if running else ("stopped" if stopped else ("done" if rc == 0 else "failed"))
    return {"state": state, "run_id": rid, "label": run_label(rid)[0], "mode": mode, "model": model, "cmd": cmd, "rc": rc, "started": started, "ended": ended,
            "protocol": proto, "protocol_label": PROTOCOLS.get(proto, {}).get("label", proto),
            "elapsed": (ended or time.time()) - started if started else None, "log_tail": tail, "events": events, "candidates": cands}


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "AlphaLabViewer/1.0"

    def log_message(self, fmt, *args):
        if getattr(self.server, "verbose", False):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # -- plumbing
    def _host_ok(self):
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0] if not (self.headers.get("Host") or "").startswith("[") else (self.headers.get("Host") or "").split("]")[0] + "]"
        return host in ALLOWED_HOSTS

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False, allow_nan=False, default=lambda o: None).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json_or_404(self, obj):
        if obj is None:
            self._send(404, {"error": "not found"})
        else:
            self._send(200, obj)

    def _read_body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > 20000:
            return None
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except ValueError:
            return None

    def _write_guard(self):
        if self.headers.get("X-AlphaLab") != "1":
            self._send(403, {"error": "missing header"})
            return False
        return True

    # -- verbs
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, {"error": "bad host"})
        url = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
        p = url.path
        try:
            if p == "/api/health":
                return self._send(200, {"ok": True, "lab_dir": LAB_DIR, "lab_found": os.path.isdir(RUNS_DIR)})
            if p == "/api/live/status":
                return self._send(200, live_status())
            if p == "/api/live/preflight":
                return self._send(200, preflight(force=q.get("refresh") == "1"))
            if p == "/api/overview":
                return self._send(200, api_overview())
            if p == "/api/run":
                return self._json_or_404(api_run(q.get("id")))
            if p == "/api/candidate":
                return self._json_or_404(api_candidate(q.get("run"), q.get("id")))
            if p == "/api/failures":
                return self._send(200, api_failures())
            if p == "/api/trust":
                return self._send(200, api_trust())
            if p == "/api/compare":
                return self._send(200, api_compare())
            if p == "/api/holdout":
                return self._send(200, api_holdout())
            if p == "/api/docs":
                return self._send(200, api_docs())
            if p == "/api/doc":
                return self._json_or_404(api_doc(q.get("name")))
            if p == "/api/comments":
                return self._send(200, load_comments())
            if p == "/api/comments/export":
                return self._send(200, comments_markdown(), "text/markdown; charset=utf-8",
                                  {"Content-Disposition": 'attachment; filename="alpha_lab_reviewer_notes.md"'})
            if p.startswith("/api/"):
                return self._send(404, {"error": "unknown endpoint"})
            return self._static(p)
        except Exception as exc:  # keep the demo alive; report what happened
            sys.stderr.write("error in %s: %r\n" % (p, exc))
            return self._send(500, {"error": "server error", "detail": str(exc)[:200]})

    def do_POST(self):
        if not self._host_ok():
            return self._send(403, {"error": "bad host"})
        if not self._write_guard():
            return
        url = urllib.parse.urlparse(self.path)
        p = url.path
        if p == "/api/comments":
            body = self._read_body()
            if not isinstance(body, dict):
                return self._send(400, {"error": "bad body"})
            item = add_comment(body)
            return self._send(200, item) if item else self._send(400, {"error": "invalid note"})
        if p == "/api/live/start":
            code, obj = live_start(self._read_body() or {})
            return self._send(code, obj)
        if p == "/api/live/preflight":
            b = self._read_body() or {}
            return self._send(200, preflight(force=True, user_python=str(b.get("python") or "").strip() or None))
        if p == "/api/live/stop":
            return self._send(200, live_stop())
        m = re.match(r"^/api/comments/([a-f0-9]{12})/resolve$", p)
        if m:
            with _lock:
                items = load_comments()
                for c in items:
                    if c.get("id") == m.group(1):
                        c["resolved"] = not c.get("resolved")
                        save_comments(items)
                        return self._send(200, c)
            return self._send(404, {"error": "not found"})
        return self._send(404, {"error": "unknown endpoint"})

    def do_DELETE(self):
        if not self._host_ok():
            return self._send(403, {"error": "bad host"})
        if not self._write_guard():
            return
        m = re.match(r"^/api/comments/([a-f0-9]{12})$", urllib.parse.urlparse(self.path).path)
        if not m:
            return self._send(404, {"error": "unknown endpoint"})
        with _lock:
            items = load_comments()
            keep = [c for c in items if c.get("id") != m.group(1)]
            if len(keep) == len(items):
                return self._send(404, {"error": "not found"})
            save_comments(keep)
        return self._send(200, {"ok": True})

    def _static(self, path):
        if path in ("", "/"):
            path = "/index.html"
        rel = os.path.normpath(urllib.parse.unquote(path)).lstrip("/\\")
        full = os.path.abspath(os.path.join(STATIC_DIR, rel))
        if not full.startswith(STATIC_DIR + os.sep) or not os.path.isfile(full):
            return self._send(404, "Not found", "text/plain; charset=utf-8")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as fh:
            return self._send(200, fh.read(), ctype)


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    ap = argparse.ArgumentParser(description="Alpha Lab viewer and live-run console")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-open", action="store_true", help="do not open the browser")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    srv = None
    port = args.port
    for p in range(port, port + 20):
        try:
            srv = Server(("127.0.0.1", p), Handler)
            port = p
            break
        except OSError:
            continue
    if srv is None:
        sys.exit("Could not find a free port near %d." % args.port)
    srv.verbose = args.verbose
    url = "http://127.0.0.1:%d/" % port
    print("Alpha Lab Viewer")
    print("  reading research data from: %s%s" % (LAB_DIR, "" if os.path.isdir(RUNS_DIR) else "   (NOT FOUND: set ALPHA_LAB_DIR)"))
    print("  notes are saved to:         %s" % COMMENTS_PATH)
    print("  open:                       %s   (Ctrl+C to stop)" % url)
    if not args.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
