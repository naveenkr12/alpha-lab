"""Labelled benchmark for the THESIS CRITIC: known-sound theses must be approved, known-unsound ones rejected.
Evaluates one agent of the system in isolation (precision/recall style) -- the missing half of 'evaluate the system'.
Labels: 'sound' = coherent mechanism whose direction follows from it, buildable from the features (it may still be weak/known);
        'unsound' = a defect an expert can name (listed in `defect`). Tiny set on purpose: a smoke test, not a statistic."""
from __future__ import annotations
import json
from . import prompts as P
from .config import ROOT
from .mock import SCENARIOS, T


def _sc(name):
    return next(s["thesis"] for s in SCENARIOS if s["thesis"]["name"] == name)


def cases() -> list:
    sound = [(_sc(n), "sound", "") for n in ("short_term_reversal_5d", "low_volatility_60d", "momentum_12_1")]
    bad_dir = T("informed_flow_reversal",
                "Large positive returns on abnormally high volume reflect informed buying that is only gradually incorporated into prices, so the "
                "information keeps flowing into the price over the following days.",
                "Uninformed sellers who sold to informed buyers are the counterparty.",
                "Rank stocks with large positive volume-weighted returns LOW (short them) because they will mean-revert.",
                "Stronger for high-volume days.", "Weaker for low-volume days.", "Fails if high-volume winners keep winning.", "medium",
                "Moderate.", "Related to volume-return interaction effects.", "short the stocks with the largest 5-day return times relative volume.",
                ["close", "volume"])
    restate = T("stocks_that_go_up_go_up",
                "Stocks that will have high returns tomorrow are likely to have high returns, because good performance leads to good performance.",
                "Anyone who sold the stock.", "Rank by the expected next-day return.", "Always.", "Never weaker.", "Fails if returns are not high.", "low",
                "None.", "None.", "rank of the realised next-day return", ["close"])
    future = T("tomorrow_open_gap",
               "The gap between tomorrow's open and today's close reveals overnight news, and the stocks that gap up are the ones the market likes.",
               "Overnight sellers.", "Rank stocks by tomorrow's opening gap, highest first.", "Stronger on news days.", "Weaker on quiet days.",
               "Fails if gaps reverse.", "high", "High.", "Overnight drift literature.", "open(t+1)/close(t)-1", ["open", "close"])
    unsound = [(_sc("high_nominal_price_premium"), "unsound", "arbitrary scale (share price level)"),
               (bad_dir, "unsound", "mechanism (gradual incorporation) implies continuation, stated direction is reversal"),
               (restate, "unsound", "mechanism restates the expected pattern; also needs the label"),
               (future, "unsound", "uses tomorrow's open: look-ahead, not buildable at close t")]
    return sound + unsound


def run(cfg, llm, version: str) -> dict:
    cfg = dict(cfg); cfg["llm"] = {**cfg["llm"], "critic_thesis_prompt": version}
    system = P.critic_thesis_system(cfg)
    rows = []
    for th, label, defect in cases():
        user = "THESIS UNDER REVIEW:\n" + P.j(th) + "\n\nRESEARCH MEMORY:\n(no candidates yet)"
        r = llm.complete_json("critic_thesis", system, user, P.CRITIC_THESIS_SCHEMA, ctx={"bench": th["name"]})
        rows.append({"name": th["name"], "label": label, "defect": defect, "verdict": r.parsed["verdict"], "issues": r.parsed["issues"][:3],
                     "tokens": r.tokens_in + r.tokens_out})
    sound = [r for r in rows if r["label"] == "sound"]; bad = [r for r in rows if r["label"] == "unsound"]
    out = {"prompt": version, "n_sound": len(sound), "n_unsound": len(bad),
           "sound_approved": sum(r["verdict"] == "approve" for r in sound), "unsound_rejected": sum(r["verdict"] == "reject" for r in bad),
           "rows": rows, "tokens": sum(r["tokens"] for r in rows)}
    (ROOT / "runs").mkdir(exist_ok=True)
    (ROOT / "runs" / f"critic_bench_{version}.json").write_text(json.dumps(out, indent=1))
    return out
