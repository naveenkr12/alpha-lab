"""Stage 5a (system revision #9): a small library of literature cards shown to the Hypothesis agent.

Problem it addresses: with only OHLCV data the generator keeps returning to the same few mechanisms (beta / liquidity-risk /
overnight premia); in v02_3, 3 of 5 thesis rejections were near-duplicates. The model knows the literature but does not reach for it.

What it does (flag `run --paper-cards K`, OFF by default): before each NEW idea, K cards (default 6) are picked from
alpha_lab/papercards.yaml - cards not yet shown in this run first, then families least tried across all real runs, at most 2 per
family - and appended to the Hypothesis agent's memory text only (the critics do not see them). The agent is asked to adapt or
combine a card for this horizon and to cite card ids in known_effect. Shown and cited ids are saved in each candidate record.
Selection is deterministic (seeded by run id and candidate id), so a run is reproducible.
"""
from __future__ import annotations
import hashlib
import json
import re
from pathlib import Path

import yaml

CARDS_PATH = Path(__file__).with_name("papercards.yaml")
CITE = re.compile(r"\bL\d{2}\b")


def load(path=None) -> list[dict]:
    with open(path or CARDS_PATH, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or []


def family_counts(entries: list[dict]) -> dict:
    out: dict = {}
    for e in entries:
        f = e.get("family") or "other"
        out[f] = out.get(f, 0) + int(e.get("n_runs", 1) or 1)
    return out


TRIED_HERE = re.compile(r"\b(tried|rejected)\b[^.]*\bhere\b", re.I)


def tried_here(card: dict) -> bool:
    """The card's caveat records that this lab already tried (or rejected) the mechanism."""
    return bool(TRIED_HERE.search(str(card.get("caveat", ""))))


# ---------------------------------------------------------------- system revision #14: what each card already produced here
def _rj(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def card_history(runs_dir, exclude_run: str = "") -> dict:
    """card id -> earlier real-run ideas that CITED it: run, id, name, status, diagnosis, dev t, net Sharpe, protocol.
    Mock and null-world (placebo) runs are excluded; every protocol counts (a card is a mechanism, not a horizon)."""
    out: dict = {}
    runs_dir = Path(runs_dir)
    if not runs_dir.is_dir():
        return out
    for d in sorted(runs_dir.iterdir()):
        if not d.is_dir() or d.name.startswith((".", "_", "test_")) or d.name == exclude_run or not (d / "records").is_dir():
            continue
        m = _rj(d / "manifest.json") or {}
        if m.get("llm") == "mock" or (m.get("flags") or {}).get("placebo_permute_labels_seed") is not None or (m.get("flags") or {}).get("planted"):
            continue
        for p in sorted((d / "records").glob("C*.json")):
            r = _rj(p)
            if isinstance(r, dict):
                add_history(out, r, d.name, str(m.get("protocol_version")))
    return out


def add_history(hist: dict, rec: dict, run: str, protocol: str = "") -> None:
    dm = (rec.get("dev") or {}).get("metrics") or {}
    for cid in rec.get("paper_cards_cited") or []:
        hist.setdefault(cid, []).append({"run": run, "id": rec.get("id"), "name": (rec.get("thesis") or {}).get("name", ""),
                                         "status": rec.get("status"), "diag": rec.get("diagnosis"), "protocol": protocol,
                                         "t": dm.get("ic_tstat_nw"), "ns": dm.get("net_sharpe")})


def promising(h: dict) -> bool:
    return (h.get("t") or -9) >= 1.5 and (h.get("ns") or -9) > 0


def outcome_class(card: dict, hist: dict) -> int:
    """0 = not tried here yet; 1 = tried and at least one idea came close (t >= 1.5, net Sharpe > 0); 2 = tried without promise.
    A caveat that says the mechanism was tried before the cards existed counts as 2 when no cited idea exists."""
    h = hist.get(card["id"]) or []
    if not h:
        return 2 if tried_here(card) else 0
    return 1 if any(promising(x) for x in h) else 2


def history_line(card: dict, hist: dict, max_items: int = 3) -> str:
    h = hist.get(card["id"]) or []
    if not h:
        return "Results here: not built on yet."
    def one(x):
        if x.get("t") is not None:
            return "%s %s t %+.2f, net Sharpe %+.2f" % (x["run"], x["id"], x["t"], x["ns"] if x.get("ns") is not None else float("nan"))
        what = {"rejected_thesis": "thesis rejected", "invalid_code": "code never valid"}.get(x.get("status"), x.get("status") or "?")
        return "%s %s %s" % (x["run"], x["id"], what)
    best = sorted(h, key=lambda x: -(x.get("t") if x.get("t") is not None else -9))[:max_items]
    tested = [x for x in h if x.get("t") is not None]
    tag = ("came close" if any(promising(x) for x in h) else "no signal so far" if tested
           else "never reached a backtest")
    return "Results here (%d idea%s, %s): %s." % (len(h), "" if len(h) == 1 else "s", tag, "; ".join(one(x) for x in best))


def select(cards: list[dict], tried: dict, shown: set, k: int = 6, seed: str = "", per_family: int = 2,
           history: dict | None = None, available: set | None = None) -> list[dict]:
    """Order: not yet shown in this run > untried here, then came close, then tried without promise > family least tried
    across real runs > seeded tie-break. Cards whose data is not in this protocol are never shown."""
    hist = history or {}
    pool = [c for c in cards if available is None or set(c["needs"]) <= set(available)]
    def key(c):
        return (c["id"] in shown, outcome_class(c, hist), tried.get(c["family"], 0), hashlib.md5((seed + c["id"]).encode()).hexdigest())
    out, per = [], {}
    for c in sorted(pool, key=key):
        if per.get(c["family"], 0) >= per_family:
            continue
        per[c["family"]] = per.get(c["family"], 0) + 1
        out.append(c)
        if len(out) >= k:
            break
    return out


def render(cards: list[dict], horizon_days: int, history: dict | None = None) -> str:
    head = ("LITERATURE CARDS (published cross-sectional effects that can be built from the features you have; short summaries written "
            "for this lab - check the mechanism yourself). Use one or two as the STARTING POINT: adapt, condition or combine them for a "
            f"{horizon_days}-day horizon and this large-cap universe. Plain replication is allowed but must be labelled as replication. "
            "In known_effect, cite the card id(s) you used (e.g. 'card L07: ...') and say what is new. If the research memory shows the same "
            "mechanism already failed here, pick another card. Respect the data limits (no shares outstanding, no news, no fundamentals).\n"
            + ("Each card ends with what earlier ideas built on it scored HERE. Prefer cards not built on yet; reuse a tried card only "
               "with a substantively different mechanism, never a re-wording of the idea listed.\n" if history is not None else ""))
    lines = []
    for c in cards:
        lines.append(f"[{c['id']}] {c['theme']} - {c['ref']}. Mechanism: {c['mechanism']} Sketch: {c['sketch']}. "
                     f"Original horizon: {c['horizon']}. Needs: {', '.join(c['needs'])}. Caveat: {c['caveat']} Fit here: {c['fit']}."
                     + (" " + history_line(c, history) if history is not None else ""))
    return head + "\n".join(lines)


def cited(*texts) -> list[str]:
    found = []
    for t in texts:
        for m in CITE.findall(str(t or "")):
            if m not in found:
                found.append(m)
    return found
