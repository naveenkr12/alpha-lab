"""Deterministic backtester + metrics. NOTHING here is computed by an LLM.

TIMING CONVENTION (config.scope.timing):
  score[t] uses data through the close of day t  ->  trade at open[t+1]  ->  label[t] = open[t+2]/open[t+1]-1  (open_to_open)
  (alt 'open_to_close': label[t] = close[t+1]/open[t+1]-1). Labels are NEVER passed to candidate code.
PORTFOLIO: rank-based, dollar-neutral, gross leverage 1 (long 0.5 / short 0.5), rebalanced daily.
COSTS: open_to_open: cost[t] = one_way_bps/1e4 * sum_i |w[t,i]-w[t-1,i]| (weight drift ignored).
       open_to_close (intraday, flat overnight): traded notional = 2*sum|w| per day (entry+exit). [fixed after comparing with v0_1]
"""
from __future__ import annotations
import numpy as np
import pandas as pd

from . import data as D
from .stats import newey_west_tstat, sharpe, block_bootstrap_sharpe_ci, max_drawdown


def compute_labels(panels: dict, mode: str, h: int = 1) -> pd.DataFrame:
    """h-day label (protocol v0.2): open_to_open over h days = open[t+1+h]/open[t+1]-1. h=1 is exactly the v0.1 label."""
    o, c = panels["open"], panels["close"]
    if mode == "open_to_open":
        lab = o.shift(-2) / o.shift(-1) - 1 if h == 1 else o.shift(-1 - h) / o.shift(-1) - 1
    elif mode == "open_to_close":
        if h != 1:
            raise ValueError("open_to_close labels are defined for a 1-day horizon only")
        lab = c.shift(-1) / o.shift(-1) - 1
    else:
        raise ValueError(mode)
    return lab.replace([np.inf, -np.inf], np.nan)


class Market:
    """Panels + labels, hard-truncated at max_date. The research loop is constructed with max_date = validation end."""

    def __init__(self, cfg: dict, max_date=None):
        self.cfg = cfg
        self.panels = D.load_panels(cfg, max_date)
        self.h = int(cfg["scope"].get("horizon_days", 1))
        self.labels = compute_labels(self.panels, cfg["scope"]["timing"]["label"], self.h)       # IC label (h days)
        # P&L label: always 1 day. For h=1 it is the same object, so v0.1 numbers are unchanged.
        self.labels_1d = self.labels if self.h == 1 else compute_labels(self.panels, cfg["scope"]["timing"]["label"], 1)
        self.universe = self.panels["universe"]
        self.index = self.universe.index

    def window(self, split: str) -> pd.DatetimeIndex:
        s, e = (pd.Timestamp(x) for x in self.cfg["splits"][split])
        pg = self.cfg["splits"]["purge_days"]
        idx = self.index[(self.index >= s) & (self.index <= e)]
        if split in ("dev", "validation") and len(idx) > pg:
            idx = idx[:-pg]
        if split in ("validation", "holdout") and len(idx) > pg:
            idx = idx[pg:]
        return idx


def _rank_ic(S: pd.DataFrame, L: pd.DataFrame, min_names: int) -> pd.Series:
    m = S.notna() & L.notna()
    Sm, Lm = S.where(m), L.where(m)
    rs, rl = Sm.rank(axis=1), Lm.rank(axis=1)
    rs = rs.sub(rs.mean(axis=1), axis=0); rl = rl.sub(rl.mean(axis=1), axis=0)
    num = (rs * rl).sum(axis=1)
    den = np.sqrt((rs ** 2).sum(axis=1) * (rl ** 2).sum(axis=1))
    ic = (num / den).where(m.sum(axis=1) >= min_names)
    return ic.replace([np.inf, -np.inf], np.nan)


def rank_weights(S: pd.DataFrame, min_names: int) -> pd.DataFrame:
    r = S.rank(axis=1)
    w = r.sub(r.mean(axis=1), axis=0)
    w = w.div(w.abs().sum(axis=1), axis=0)
    w = w.where(S.notna().sum(axis=1) >= min_names, 0.0).fillna(0.0)
    return w


def traded_notional(W: pd.DataFrame, label_mode: str) -> pd.Series:
    """Per-day traded notional per unit gross. open_to_open: positions carried, only changes trade. open_to_close (intraday, flat
    overnight): everything is bought/sold at the open and unwound at the close -> entry + exit = 2 * gross every active day."""
    if label_mode == "open_to_close":
        return 2.0 * W.abs().sum(axis=1)
    if label_mode == "open_to_open":
        return W.diff().abs().sum(axis=1)
    raise ValueError(label_mode)


def evaluate(mkt: Market, signal: pd.DataFrame, split: str, bps_list=None, fast: bool = False) -> dict:
    cfg = mkt.cfg
    min_n = cfg["portfolio"]["min_names_per_day"]
    bps_list = bps_list or cfg["costs"]["sensitivity_bps"]
    base_bps = cfg["costs"]["one_way_bps"]
    sig = signal.reindex(index=mkt.index, columns=mkt.universe.columns).where(mkt.universe)
    dates = mkt.window(split)
    L = mkt.labels
    h = getattr(mkt, "h", 1)
    L1 = getattr(mkt, "labels_1d", L) if h > 1 else L
    S_w, L_w = sig.loc[dates], L.loc[dates]
    ic = _rank_ic(S_w, L_w, min_n)
    nw = newey_west_tstat(ic.dropna().values, cfg["stats"]["nw_lag"])
    W = rank_weights(sig, min_n)
    sm = cfg["portfolio"].get("smoothing_halflife_days")
    if sm:      # protocol v0.4 (optional): cost-aware book, target weights are exponentially smoothed over time before trading (halflife in days)
        W = W.ewm(halflife=float(sm), adjust=False).mean()
    if h > 1:   # v0.2 overlapping book (Jegadeesh-Titman): each day 1/h of the book is re-formed from today's score; each tranche is held h days
        W = W.rolling(h, min_periods=1).mean()
    turn = traded_notional(W, cfg["scope"]["timing"]["label"])
    gross = (W * L1.fillna(0.0)).sum(axis=1)
    g, tn = gross.loc[dates], turn.loc[dates]
    active = (S_w.notna().sum(axis=1) >= min_n)
    g, tn = g[active], tn[active]
    nets = {b: g - b / 1e4 * tn for b in bps_list}
    net = g - base_bps / 1e4 * tn
    net_t = newey_west_tstat(net.values, cfg["stats"]["nw_lag"])["t"]      # significance of the strategy's own net daily P&L (protocol v0.4 gate)
    # buckets
    nb = cfg["portfolio"]["buckets"]
    m = S_w.notna() & L_w.notna()
    pct = S_w.where(m).rank(axis=1, pct=True)
    bucket_means = []
    for b in range(nb):
        lo, hi = b / nb, (b + 1) / nb
        sel = (pct > lo) & (pct <= hi) if b > 0 else (pct >= 0) & (pct <= hi)
        bucket_means.append(float(L_w.where(sel).mean(axis=1).mean()))
    bucket_means = np.array(bucket_means)
    mono = float(pd.Series(bucket_means).corr(pd.Series(range(nb)), method="spearman"))
    if fast:
        out = {"split": split, "n_days": int(len(g)), "coverage": float(S_w.notna().sum().sum() / max(mkt.universe.loc[dates].sum().sum(), 1)),
               "ic_mean": nw["mean"], "ic_tstat_nw": nw["t"], "gross_sharpe": sharpe(g.values), "net_sharpe": sharpe(net.values),
               "net_pnl_tstat": net_t, "mean_daily_turnover": float(tn.mean())}
        return {"metrics": out, "series": {"ic": ic, "gross": g, "net": net, "turnover": tn}}
    # breakdowns
    ic_year = ic.groupby(ic.index.year).mean()
    dv = mkt.panels["dollar_volume"].reindex(index=mkt.index, columns=mkt.universe.columns).where(mkt.universe).loc[dates]
    dvp = dv.rank(axis=1, pct=True)
    tercile_ic = {}
    for k, (lo, hi) in enumerate([(0, 1 / 3), (1 / 3, 2 / 3), (2 / 3, 1.0001)]):
        sel = (dvp >= lo) & (dvp < hi)
        tercile_ic[["low_liq", "mid_liq", "high_liq"][k]] = float(_rank_ic(S_w.where(sel), L_w, 15).mean())
    sector = mkt.panels["sector"].reindex(sig.columns)
    S_sn = S_w.copy()
    for s in sector.dropna().unique():
        cols = sector.index[sector == s]
        sub = S_w[cols]
        S_sn[cols] = sub.sub(sub.mean(axis=1), axis=0)
    unk = sector.index[sector.isna()]
    if len(unk):                                       # PIT universe: unlabeled names are demeaned vs the whole cross-section
        S_sn[unk] = S_w[unk].sub(S_w.mean(axis=1), axis=0)
    sector_neutral_ic = float(_rank_ic(S_sn, L_w, min_n).mean())
    mkt_ret = L1.loc[dates].where(mkt.universe.loc[dates]).mean(axis=1)[active]
    cov = np.cov(g.values, mkt_ret.values)
    beta = float(cov[0, 1] / cov[1, 1]) if cov[1, 1] > 0 else np.nan
    cov_frac = float(S_w.notna().sum().sum() / max(mkt.universe.loc[dates].sum().sum(), 1))
    out = {
        "split": split, "n_days": int(len(g)), "start": str(dates[0].date()), "end": str(dates[-1].date()),
        "coverage": cov_frac,
        "ic_mean": nw["mean"], "ic_std": float(ic.std()), "ic_ir_daily": float(nw["mean"] / ic.std()) if ic.std() else np.nan,
        "ic_tstat_nw": nw["t"], "ic_pos_frac": float((ic.dropna() > 0).mean()),
        "ic_by_year": {int(k): float(v) for k, v in ic_year.items()},
        "ic_years_positive": int((ic_year > 0).sum()), "ic_years_total": int(len(ic_year)),
        "ic_by_liquidity_tercile": tercile_ic, "sector_neutral_ic": sector_neutral_ic,
        "bucket_mean_returns_bps": [round(float(x) * 1e4, 3) for x in bucket_means], "bucket_monotonicity": mono,
        "top_minus_bottom_bps": float((bucket_means[-1] - bucket_means[0]) * 1e4),
        "gross_sharpe": sharpe(g.values), "net_sharpe": sharpe(net.values), "net_pnl_tstat": net_t, "base_bps": base_bps,
        "net_sharpe_by_bps": {str(b): sharpe(n.values) for b, n in nets.items()},
        "net_sharpe_ci95": block_bootstrap_sharpe_ci(net.values, cfg["stats"]["bootstrap_block"], cfg["stats"]["bootstrap_n"]),
        "mean_daily_turnover": float(tn.mean()), "ann_gross_return": float(g.mean() * 252), "ann_net_return": float(net.mean() * 252),
        "max_drawdown_net": max_drawdown(net.values), "beta_to_ew_market": beta,
        "corr_to_ew_market": float(np.corrcoef(g.values, mkt_ret.values)[0, 1]),
    }
    series = {"ic": ic, "gross": g, "net": net, "turnover": tn}
    return {"metrics": out, "series": series}


def _clean_json(o):
    if isinstance(o, dict): return {str(k): _clean_json(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [_clean_json(v) for v in o]
    if isinstance(o, (np.floating, float)): return None if not np.isfinite(o) else float(o)
    if isinstance(o, (np.integer,)): return int(o)
    return o


clean_json = _clean_json
