"""Placebo calibration of the dev gates.  Two null generators evaluated on the DEV window only:
  (a) pure noise: iid N(0,1) scores per stock-day (no information by construction)
  (b) random-expression search: random 1-2 step transforms of base features (a dumb search over the same operator language the agent uses)
Reports the distribution of IC t-stats / net Sharpe and the fraction passing the current gates = empirical false-positive rate
of the gate stack for a search with no economic thinking. Use it to set thresholds and to interpret 'N trials' in the ledger."""
from __future__ import annotations
import json, time
import numpy as np
import pandas as pd

from .backtest import Market, evaluate, clean_json
from .config import ROOT
from .features import build_feature_panels, Ops

BASE = ["ret_1d", "overnight_ret", "intraday_ret", "range_hl", "volume", "dollar_volume"]
WINS = [2, 3, 5, 10, 20, 60]


def random_expression(rng, f, ops):
    if "mkt_vix" in f and rng.random() < 0.5:        # protocol v0.3: exposure of a stock quantity to a market-wide series
        from .extdata import FRED, YAHOO_LEVELS
        levels = [v[0] for v in FRED.values()] + [v[0] for v in YAHOO_LEVELS.values()]
        series = levels + [k for k in getattr(f, "names", []) if k.startswith("etf_")] + ["mkt_ret_1d", "sector_ret_1d", "sector_etf_ret"]
        e_name = str(rng.choice(series)); b_name = str(rng.choice(BASE))
        e = ops.delta(f[e_name], 1) if e_name in levels else f[e_name]
        n = int(rng.choice([20, 60, 120]))
        sign = int(rng.choice([-1, 1]))
        return ops.cs_rank(sign * ops.ts_corr(f[b_name], e, n)), [f"ts_corr({b_name},{e_name},{n})"], sign
    x = f[rng.choice(BASE)]
    desc = [str(x.name) if hasattr(x, "name") else "feat"]
    steps = []
    for _ in range(int(rng.integers(1, 3))):
        op = rng.choice(["ts_mean", "ts_std", "ts_zscore", "delay", "delta"])
        n = int(rng.choice(WINS))
        x = getattr(ops, op)(x, n); steps.append(f"{op}({n})")
    sign = int(rng.choice([-1, 1]))
    return ops.cs_rank(sign * x), steps, sign


def run(cfg: dict, n_noise=60, n_expr=60, seed=0, max_seconds=150, out_name="placebo_dev.json"):
    mkt = Market(cfg, cfg["splits"]["validation"][1])
    f = build_feature_panels(mkt.panels); ops = Ops(mkt.universe, mkt.panels["sector"])
    out_p = ROOT / "runs" / "calibration" / out_name
    out_p.parent.mkdir(parents=True, exist_ok=True)
    prev = json.load(open(out_p)) if out_p.exists() else {"noise": [], "expr": []}
    rng = np.random.default_rng(seed + len(prev["noise"]) + len(prev["expr"]))
    t0 = time.time()
    g = cfg["gates"]["dev"]
    def passes(m):
        ok = bool(m["ic_mean"] > g["min_mean_ic"] and m["ic_tstat_nw"] >= g["min_ic_tstat_nw"] and m["net_sharpe"] > g["min_net_sharpe"]
                  and m["mean_daily_turnover"] <= g["max_mean_daily_turnover"])
        if g.get("min_net_pnl_tstat") is not None:
            ok = ok and bool(np.isfinite(m["net_pnl_tstat"]) and m["net_pnl_tstat"] >= g["min_net_pnl_tstat"])
        return ok
    gv = cfg["gates"]["validation"]

    def val_pass(sig):
        """Dev-passers are also sent through the validation gate (the real pipeline's second filter)."""
        vm = evaluate(mkt, sig, "validation", fast=True)["metrics"]
        ok = bool(vm["ic_mean"] > gv["min_mean_ic"] and vm["ic_tstat_nw"] >= gv["min_ic_tstat_nw"] and vm["net_sharpe"] > gv["min_net_sharpe"])
        if gv.get("min_net_pnl_tstat") is not None:
            ok = ok and bool(np.isfinite(vm["net_pnl_tstat"]) and vm["net_pnl_tstat"] >= gv["min_net_pnl_tstat"])
        return ok

    while time.time() - t0 < max_seconds and (len(prev["noise"]) < n_noise or len(prev["expr"]) < n_expr):
        if len(prev["noise"]) < n_noise and (len(prev["noise"]) <= len(prev["expr"]) or len(prev["expr"]) >= n_expr):
            sig = pd.DataFrame(rng.standard_normal(mkt.universe.shape), mkt.universe.index, mkt.universe.columns)
            m = evaluate(mkt, sig, "dev", fast=True)["metrics"]
            p_ = passes(m)
            prev["noise"].append({**{k: m[k] for k in ["ic_mean", "ic_tstat_nw", "gross_sharpe", "net_sharpe", "net_pnl_tstat", "mean_daily_turnover"]}, "pass": p_,
                                  "val_pass": (val_pass(sig) if p_ else None)})
        else:
            sig, steps, sign = random_expression(rng, f, ops)
            m = evaluate(mkt, sig, "dev", fast=True)["metrics"]
            p_ = passes(m)
            prev["expr"].append({**{k: m[k] for k in ["ic_mean", "ic_tstat_nw", "gross_sharpe", "net_sharpe", "net_pnl_tstat", "mean_daily_turnover"]},
                                 "pass": p_, "val_pass": (val_pass(sig) if p_ else None), "steps": steps, "sign": sign})
    out_p.write_text(json.dumps(clean_json(prev), indent=1))
    return summarize(prev, g), len(prev["noise"]), len(prev["expr"])


def wilson(k: int, n: int, z: float = 1.96) -> list:
    """95% Wilson interval for a pass rate (with 0 passes in n trials the upper bound is still ~3.7/n -- never claim 'zero')."""
    if n == 0: return [None, None]
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(float(max(0, c - h)), 4), round(float(min(1, c + h)), 4)]


def summarize(prev: dict, g: dict) -> dict:
    res = {}
    for k in ["noise", "expr"]:
        a = prev[k]
        if not a: continue
        t = np.array([x["ic_tstat_nw"] for x in a], float); ns = np.array([x["net_sharpe"] for x in a], float)
        res[k] = {"n": len(a), "t_quantiles": {q: round(float(np.nanpercentile(t, q)), 2) for q in (50, 90, 95, 99)},
                  "frac_t>=gate": round(float((t >= g["min_ic_tstat_nw"]).mean()), 4),
                  "net_sharpe_quantiles": {q: round(float(np.nanpercentile(ns, q)), 2) for q in (50, 90, 99)},
                  "frac_net_sharpe>0": round(float((ns > 0).mean()), 3),
                  "frac_net_pnl_t>=gate": (round(float((np.array([x.get("net_pnl_tstat", np.nan) for x in a], float) >= g["min_net_pnl_tstat"]).mean()), 4) if g.get("min_net_pnl_tstat") is not None else None),
                  "gate_pass_rate": round(float(np.mean([x["pass"] for x in a])), 4),
                  "n_pass": int(sum(x["pass"] for x in a)),
                  "n_pass_dev_and_validation": int(sum(1 for x in a if x.get("val_pass"))),
                  "gate_pass_rate_95ci": wilson(int(sum(x["pass"] for x in a)), len(a))}
    return res
