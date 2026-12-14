"""Planted-alpha world (revision #24, PREVIEW): can the agentic loop FIND a real effect when one exists?

Placebo (null-label) runs measure false discoveries. This is the mirror image, a POWER test: a known, economically plausible
signal is planted into the forward returns with a chosen strength, and we count how often the full loop (ideas, critic, code,
gates) finds it. Mechanics:
  * score s[t] = a fixed recipe computed from ordinary features (data through close of t), z = z-score of its daily rank;
  * every 1-day P&L label gets  + strength * mean(z[t-h+1..t])  (an h-day effect for an h-day protocol);
  * the h-day IC label is rebuilt from those 1-day labels, so IC and P&L see the same world.
  With strength 0 the labels are identical to the real market (tested).
Features and prices are NOT changed, so the agents see exactly the real data; only "what happens next" differs.
Runs are labelled `_planted`, excluded from cross-run memory, paper-card history, the global trial ledger, and can never touch
the holdout. Holdout rows are never loaded (same max_date as every research run).
"""
from __future__ import annotations
import numpy as np
import pandas as pd

from .backtest import Market, evaluate

RECIPES = {
    "abnormal_volume": dict(
        story="High-volume return premium (Gervais, Kaniel & Mingelgrin 2001): unusually high recent volume raises a stock's "
              "visibility and is followed by higher returns.",
        code='''def compute_signal(f, ops):
    """PLANTED: 5-day vs 60-day average volume"""
    return ops.cs_rank(ops.safe_div(ops.ts_mean(f.volume, 5), ops.ts_mean(f.volume, 60)))
'''),
    "range_compression": dict(
        story="Volatility compression: stocks whose intraday range has shrunk relative to their own history outperform "
              "(lower perceived risk, less forced selling).",
        code='''def compute_signal(f, ops):
    """PLANTED: 10-day vs 60-day average intraday range, negated"""
    return ops.cs_rank(-ops.safe_div(ops.ts_mean(f.range_hl, 10), ops.ts_mean(f.range_hl, 60)))
'''),
    "close_strength": dict(
        story="Close-location persistence: stocks that repeatedly close near the day's high keep outperforming "
              "(buying pressure into the close).",
        code='''def compute_signal(f, ops):
    """PLANTED: 10-day mean of (close-low)/(high-low)"""
    return ops.cs_rank(ops.ts_mean(ops.safe_div(f.close - f.low, f.high - f.low), 10))
'''),
}


def compute_score(panels: dict, code: str) -> pd.DataFrame:
    """Runs a recipe exactly like candidate code (same feature access and operators). The recipe is ours, not LLM output."""
    from .features import build_feature_panels, FeatureAccess, Ops
    ns: dict = {}
    exec(compile(code, "<planted>", "exec"), {"np": np}, ns)
    feats = build_feature_panels(panels)
    s = ns["compute_signal"](FeatureAccess(feats), Ops(panels["universe"], panels["sector"]))
    return s.reindex(index=panels["universe"].index, columns=panels["universe"].columns).replace([np.inf, -np.inf], np.nan)


def recipe_code(p: dict) -> str:
    if p.get("code"):
        return p["code"]
    if p.get("recipe") not in RECIPES:
        raise ValueError(f"unknown planted recipe {p.get('recipe')!r}; choose one of {sorted(RECIPES)} or pass code")
    return RECIPES[p["recipe"]]["code"]


class PlantedMarket(Market):
    def __init__(self, cfg: dict, max_date=None):
        super().__init__(cfg, max_date)
        p = cfg["planted"]
        a = float(p.get("strength_bps", 0.0)) / 1e4
        uni = self.universe.astype(bool)
        s = compute_score(self.panels, recipe_code(p)).where(uni)
        rk = s.rank(axis=1)
        z = rk.sub(rk.mean(axis=1), axis=0).div(rk.std(axis=1), axis=0).fillna(0.0)
        self.planted_score = s
        zbar = z.rolling(self.h, min_periods=1).mean() if self.h > 1 else z
        L1 = self.labels_1d
        L1p = L1 + a * zbar.reindex_like(L1).fillna(0.0)
        if self.h == 1:
            self.labels = L1p
            self.labels_1d = L1p
            return
        # rebuild the h-day label: (1+L_h[t]) = prod_{j<h} (1+L1[t+j]); multiply by the planted part only, so strength 0 is exact
        ratio = (np.log1p(L1p) - np.log1p(L1)).fillna(0.0)
        fwd = ratio.rolling(self.h, min_periods=1).sum().shift(-(self.h - 1)).fillna(0.0)
        self.labels = (1.0 + self.labels) * np.exp(fwd) - 1.0
        self.labels_1d = L1p


def oracle(cfg: dict, max_date=None) -> dict:
    """The planted recipe itself, scored in the planted world AND in the real market: shows the gates CAN pass it,
    and how much of it was already real. Dev + validation only."""
    max_date = max_date or cfg["splits"]["validation"][1]
    pm = PlantedMarket(cfg, max_date)
    real_cfg = {k: v for k, v in cfg.items() if k != "planted"}
    rm = Market(real_cfg, max_date)
    out = {"recipe": cfg["planted"].get("recipe") or "custom", "strength_bps": float(cfg["planted"].get("strength_bps", 0.0))}
    keys = ["ic_mean", "ic_tstat_nw", "gross_sharpe", "net_sharpe", "net_pnl_tstat", "mean_daily_turnover"]
    for name, mk in (("planted_world", pm), ("real_market", rm)):
        for sp in ("dev", "validation"):
            m = evaluate(mk, pm.planted_score, sp, fast=True)["metrics"]
            out[f"{name}_{sp}"] = {k: m[k] for k in keys}
    return out
