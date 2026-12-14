"""Old universe (today's S&P 500) vs point-in-time universe on the SAME baseline signals (revision #18 evidence).
Everything except the universe mask is identical (same prices, horizon, costs, gates, code). Resumable: results are cached per
(universe, signal) in runs/_pit_compare/results.json. Usage: python tools/pit_compare.py [--max-seconds 150]"""
from __future__ import annotations
import sys, json, time, pathlib
import numpy as np, pandas as pd
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from alpha_lab.config import load_config, cache_dir
from alpha_lab import data as D
from alpha_lab.backtest import Market, evaluate
from alpha_lab.baselines import BASELINES
from alpha_lab.features import build_feature_panels, FeatureAccess, Ops

OUT = ROOT / "runs" / "_pit_compare"; OUT.mkdir(parents=True, exist_ok=True)
RES = OUT / "results.json"


def old_universe_mask(cfg: dict, panels: dict) -> pd.DataFrame:
    """The v0.1-v0.4 rule: top-N by liquidity among TODAY's constituents (= columns of the base raw panel), no membership."""
    cd = cache_dir(cfg); u = cfg["scope"]["universe"]
    base_cols = pd.read_parquet(cd / "raw_Close.parquet").columns
    c = panels["close_raw"]; dv = panels["dollar_volume"]
    med = dv.rolling(u["lookback_days"], min_periods=u["lookback_days"] // 2).median()
    hist = panels["close"].notna().cumsum()
    elig = (hist >= u["min_history_days"]) & (c >= u["min_price"]) & panels["close"].notna() & med.notna() & panels["open"].notna()
    elig = elig & pd.DataFrame(np.tile(panels["close"].columns.isin(base_cols), (len(c), 1)), index=c.index, columns=c.columns)
    return med.where(elig).rank(axis=1, ascending=False) <= u["size"]


def evaluate_on(cfg, mask, name, tag):
    mkt = Market(cfg, cfg["splits"]["validation"][1])
    mkt.panels["universe"] = mask; mkt.universe = mask
    feats = build_feature_panels(mkt.panels)
    sig = BASELINES[name]
    ns = {}; exec(sig, {"np": np}, ns)
    s = ns["compute_signal"](FeatureAccess(feats), Ops(mask, mkt.panels["sector"]))
    out = {}
    for sp in ["dev", "validation"]:
        m = evaluate(mkt, s, sp)["metrics"]
        out[sp] = {k: m[k] for k in ["ic_mean", "ic_tstat_nw", "gross_sharpe", "net_sharpe", "mean_daily_turnover", "n_days", "coverage"]}
    return out


def main():
    max_s = float(sys.argv[sys.argv.index("--max-seconds") + 1]) if "--max-seconds" in sys.argv else 150
    t0 = time.time()
    cfg = load_config(str(ROOT / "config" / "protocol_v05.yaml"))
    res = json.load(open(RES)) if RES.exists() else {}
    panels = D.load_panels(cfg, cfg["splits"]["validation"][1])   # PIT panels (panel_pit_*)
    new_mask = panels["universe"]
    old_mask = old_universe_mask(cfg, panels)
    # --- validate the old-universe reconstruction against the LIVE project's cached universe (must be identical on shared cells)
    live = ROOT.parent / "alpha_lab" / "data" / "cache" / "panel_universe.parquet"
    if live.exists() and "check" not in res:
        lv = pd.read_parquet(live).loc[:old_mask.index.max()]
        cols = lv.columns.intersection(old_mask.columns); idx = lv.index.intersection(old_mask.index)
        diff = int((lv.loc[idx, cols].astype(bool) != old_mask.loc[idx, cols].astype(bool)).sum().sum())
        res["check"] = {"cells_compared": int(len(idx) * len(cols)), "cells_different": diff}
        print("old-universe reconstruction vs live cache:", res["check"], flush=True)
    comp = {"old_universe_names_per_day": float(old_mask.sum(axis=1).median()), "new_universe_names_per_day": float(new_mask.sum(axis=1).median())}
    both = (old_mask & new_mask).sum().sum(); either = (old_mask | new_mask).sum().sum()
    comp["jaccard_universe_cells"] = float(both / either)
    comp["share_new_universe_cells_not_in_old"] = float((new_mask & ~old_mask).sum().sum() / new_mask.sum().sum())
    res["composition"] = comp
    for tag, mask in [("old", old_mask), ("pit", new_mask)]:
        for name in BASELINES:
            key = f"{tag}/{name}"
            if key in res or time.time() - t0 > max_s:
                continue
            res[key] = evaluate_on(cfg, mask, name, tag)
            print(key, {sp: (round(v["ic_mean"], 4), round(v["ic_tstat_nw"], 2), round(v["net_sharpe"], 2)) for sp, v in res[key].items()}, flush=True)
            json.dump(res, open(RES, "w"), indent=1)
    json.dump(res, open(RES, "w"), indent=1)
    left = [f"{t}/{n}" for t in ("old", "pit") for n in BASELINES if f"{t}/{n}" not in res]
    print("remaining:", left or "none")


if __name__ == "__main__":
    main()
