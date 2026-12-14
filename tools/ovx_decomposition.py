"""Decomposition of the placebo-search lead  S = rank(-ts_corr(volume, delta(mkt_ovx,1), 120))  (docs/STAGE9_OVX_LEAD.md).
DEV + VALIDATION ONLY: Market is built with max_date = validation end, the holdout is never loaded. Usage: python tools/ovx_decomposition.py"""
from __future__ import annotations
import sys, json, pathlib
import numpy as np, pandas as pd
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from alpha_lab.config import load_config
from alpha_lab.backtest import Market, evaluate, _rank_ic
from alpha_lab.features import build_feature_panels, Ops
from alpha_lab.stats import newey_west_tstat

cfg = load_config(str(ROOT / "config" / "protocol_v05.yaml"))
VAL_END = cfg["splits"]["validation"][1]
mkt = Market(cfg, VAL_END)
assert mkt.index.max() <= pd.Timestamp(VAL_END), "holdout rows must not be loaded"
uni = mkt.universe; f = build_feature_panels(mkt.panels); sector = mkt.panels["sector"]
ops = Ops(uni, sector)
L1 = mkt.labels_1d; L = mkt.labels; min_n = cfg["portfolio"]["min_names_per_day"]
dev, val = mkt.window("dev"), mkt.window("validation")
OUT = {}


def ic_stats(S, dates, name):
    ic = _rank_ic(S.loc[dates], L.loc[dates], min_n).dropna()
    nw = newey_west_tstat(ic.values, cfg["stats"]["nw_lag"])
    return {"ic": float(nw["mean"]), "t": float(nw["t"])}


def both(S):
    return {"dev": ic_stats(S, dev, ""), "val": ic_stats(S, val, "")}


def rk(x): return x.where(uni).rank(axis=1, pct=True)


def xs_corr(A, B, dates):
    a, b = rk(A).loc[dates], rk(B).loc[dates]
    return float(a.corrwith(b, axis=1).mean())


# ------------------------------------------------------------------ the signal and its building blocks
dovx = ops.delta(f["mkt_ovx"], 1); dvix = ops.delta(f["mkt_vix"], 1)
S = ops.cs_rank(-1 * ops.ts_corr(f["volume"], dovx, 120))
OUT["signal"] = both(S)
print("raw signal           dev IC %.4f t %.2f | val IC %.4f t %.2f" % (OUT["signal"]["dev"]["ic"], OUT["signal"]["dev"]["t"], OUT["signal"]["val"]["ic"], OUT["signal"]["val"]["t"]))

# ------------------------------------------------------------------ characteristics (all computed from data known at close t)
ret = f["ret_1d"]; mret = f["mkt_ret_1d"]
chars = {
    "beta_mkt_120": ops.ts_corr(ret, mret, 120) * ops.ts_std(ret, 120) / ops.ts_std(mret, 120),
    "vol_60": ops.ts_std(ret, 60),
    "size_dv_120": np.log(ops.ts_mean(f["dollar_volume"], 120).where(lambda x: x > 0)),
    "mom_12_1": ops.ret(ops.delay(f["close"], 21), 231),
    "rev_5d": ops.ret(f["close"], 5),
    "oil_beta_uso_120": ops.ts_corr(ret, f["etf_uso_ret"], 120),
    "oil_vol_beta_120": ops.ts_corr(ret, dovx, 120),
    "vix_beta_120": ops.ts_corr(ret, dvix, 120),
    "volume_vs_absret_120": ops.ts_corr(f["volume"], ret.abs(), 120),
    "volume_vs_dVIX_120": ops.ts_corr(f["volume"], dvix, 120),
}
print("\nMean daily cross-sectional rank correlation of the signal with each characteristic (dev | val):")
OUT["char_corr"] = {}
for k, C in chars.items():
    c1, c2 = xs_corr(S, C, dev), xs_corr(S, C, val); OUT["char_corr"][k] = {"dev": c1, "val": c2}
    print(f"  {k:24s} {c1:+.3f} | {c2:+.3f}")

# ------------------------------------------------------------------ sector tilt of the long and short legs (current GICS; only labelled names)
lab = sector.reindex(S.columns)
Sr = rk(S)
def leg_share(mask_fn, dates):
    res = {}
    tot = 0
    for sec in sorted(lab.dropna().unique()):
        cols = lab.index[lab == sec]
        res[sec] = float(mask_fn(Sr[cols]).loc[dates].sum().sum()); tot += res[sec]
    allm = float(mask_fn(Sr).loc[dates].sum().sum())
    res = {k: v / allm for k, v in res.items()}; res["(no sector label)"] = 1 - sum(res.values())
    return res
long_leg = leg_share(lambda x: (x >= 0.8).astype(float), dev); short_leg = leg_share(lambda x: (x <= 0.2).astype(float), dev)
uni_share = {sec: float(uni[lab.index[lab == sec]].loc[dev].sum().sum() / uni.loc[dev].sum().sum()) for sec in sorted(lab.dropna().unique())}
OUT["sector"] = {"long_top20": long_leg, "short_bottom20": short_leg, "universe": uni_share}
print("\nSector share of the LONG (top 20%) / SHORT (bottom 20%) legs vs universe, dev window:")
for sec in sorted(uni_share, key=lambda s: -uni_share[s]):
    print(f"  {sec:24s} long {long_leg[sec]:5.1%}  short {short_leg[sec]:5.1%}  universe {uni_share[sec]:5.1%}")
print(f"  {'(no sector label)':24s} long {long_leg['(no sector label)']:5.1%}  short {short_leg['(no sector label)']:5.1%}")

# ------------------------------------------------------------------ neutralisations: does the IC survive?
def residualise(y, X_list, dates_all):
    """per-day OLS residual of rank(y) on ranks of the characteristics (within the universe)"""
    Y = rk(y); Xs = [rk(x) for x in X_list]
    out = pd.DataFrame(np.nan, index=Y.index, columns=Y.columns)
    for d in dates_all:
        yv = Y.loc[d].values; X = np.column_stack([x.loc[d].values for x in Xs] + [np.ones(len(yv))])
        ok = np.isfinite(yv) & np.isfinite(X).all(axis=1)
        if ok.sum() < 60: continue
        b, *_ = np.linalg.lstsq(X[ok], yv[ok], rcond=None)
        r = np.full(len(yv), np.nan); r[ok] = yv[ok] - X[ok] @ b; out.loc[d] = r
    return out

alld = dev.union(val)
OUT["neutral"] = {"raw": both(S)}
OUT["neutral"]["sector_neutral"] = both(ops.cs_neutralize_sector(S))
energy = lab.index[lab == "Energy"]
S_noE = S.copy(); S_noE[energy] = np.nan
OUT["neutral"]["ex_energy"] = both(S_noE)
core = ["beta_mkt_120", "vol_60", "size_dv_120", "mom_12_1", "rev_5d"]
OUT["neutral"]["resid_risk_factors"] = both(residualise(S, [chars[k] for k in core], alld))
OUT["neutral"]["resid_risk_factors_plus_oil"] = both(residualise(S, [chars[k] for k in core + ["oil_beta_uso_120", "oil_vol_beta_120"]], alld))
OUT["neutral"]["resid_all_incl_vix_volume"] = both(residualise(S, [chars[k] for k in core + ["oil_beta_uso_120", "oil_vol_beta_120", "vix_beta_120", "volume_vs_absret_120"]], alld))
# oil-specific or general fear?  swap OVX for VIX; and OVX innovation orthogonal to VIX
S_vix = ops.cs_rank(-1 * ops.ts_corr(f["volume"], dvix, 120))
OUT["neutral"]["swap_ovx_for_vix"] = both(S_vix)
b = (dovx * dvix).rolling(250, min_periods=120).mean() / (dvix ** 2).rolling(250, min_periods=120).mean()   # backward-looking beta of dOVX on dVIX
dovx_orth = dovx - b * dvix
OUT["neutral"]["ovx_orthogonal_to_vix"] = both(ops.cs_rank(-1 * ops.ts_corr(f["volume"], dovx_orth, 120)))
print("\nIC / NW-t of the signal after neutralising (dev | validation):")
for k, v in OUT["neutral"].items():
    print(f"  {k:30s} dev IC {v['dev']['ic']:+.4f} t {v['dev']['t']:+5.2f} | val IC {v['val']['ic']:+.4f} t {v['val']['t']:+5.2f}")

# ------------------------------------------------------------------ stability over time
ic_d = _rank_ic(S.loc[alld], L.loc[alld], min_n).dropna()
by_year = {int(y): float(g.mean()) for y, g in ic_d.groupby(ic_d.index.year)}
by_year_n = {int(y): int(len(g)) for y, g in ic_d.groupby(ic_d.index.year)}
OUT["ic_by_year"] = by_year
crash = ic_d[(ic_d.index >= "2014-07-01") & (ic_d.index <= "2016-03-31")]; rest = ic_d.drop(crash.index)
OUT["oil_crash_vs_rest"] = {"crash_2014H2_2016Q1": {"ic": float(crash.mean()), "t": float(newey_west_tstat(crash.values, 10)["t"]), "n": int(len(crash))},
                            "rest": {"ic": float(rest.mean()), "t": float(newey_west_tstat(rest.values, 10)["t"]), "n": int(len(rest))}}
print("\nMean IC by year:", {y: round(v, 4) for y, v in by_year.items()})
print("Oil-crash window (2014-07..2016-03) vs the rest:", {k: (round(v['ic'], 4), round(v['t'], 2), v['n']) for k, v in OUT["oil_crash_vs_rest"].items()})

# ------------------------------------------------------------------ factor regression of the strategy's own long-short P&L
res = evaluate(mkt, S, "dev"); resv = evaluate(mkt, S, "validation")
def factor_ls(C, dates):
    r = rk(C).loc[dates]; lab1 = L1.loc[dates].where(uni.loc[dates])
    top = lab1.where(r >= 0.8).mean(axis=1); bot = lab1.where(r <= 0.2).mean(axis=1)
    return top - bot
def hac_ols(y, X, lag=10):
    X = np.column_stack([np.ones(len(y)), X]); b = np.linalg.lstsq(X, y, rcond=None)[0]; e = y - X @ b
    XtXi = np.linalg.inv(X.T @ X); S0 = (X * e[:, None]).T @ (X * e[:, None])
    for l in range(1, lag + 1):
        w = 1 - l / (lag + 1); G = (X[l:] * e[l:, None]).T @ (X[:-l] * e[:-l, None]); S0 += w * (G + G.T)
    cov = XtXi @ S0 @ XtXi; return b, b / np.sqrt(np.diag(cov))
OUT["pnl_regression"] = {}
for nm, rr, dates in (("dev", res, dev), ("val", resv, val)):
    net = rr["series"]["net"].reindex(dates).dropna(); idx = net.index
    mk = L1.loc[idx].where(uni.loc[idx]).mean(axis=1)
    en = L1.loc[idx, energy].where(uni.loc[idx, energy]).mean(axis=1) - mk
    F = pd.DataFrame({"market": mk, "energy_minus_mkt": en, "size": factor_ls(chars["size_dv_120"], idx), "mom": factor_ls(chars["mom_12_1"], idx),
                      "lowvol": -factor_ls(chars["vol_60"], idx), "rev5": -factor_ls(chars["rev_5d"], idx), "beta": factor_ls(chars["beta_mkt_120"], idx)}).loc[idx]
    ok = F.notna().all(axis=1) & net.notna(); y = net[ok].values; X = F[ok].values
    b, t = hac_ols(y, X); names = ["alpha"] + list(F.columns)
    ann = float(b[0] * 252)
    OUT["pnl_regression"][nm] = {"alpha_annualised": ann, "alpha_t": float(t[0]), "betas": {n: float(v) for n, v in zip(names[1:], b[1:])}, "t": {n: float(v) for n, v in zip(names[1:], t[1:])},
                                 "net_sharpe": float(net.mean() / net.std() * np.sqrt(252)), "n": int(ok.sum())}
    print(f"\nP&L regression ({nm}, n={ok.sum()}): net Sharpe {OUT['pnl_regression'][nm]['net_sharpe']:.2f}; alpha {ann:+.1%}/yr (NW t {t[0]:+.2f})")
    print("   loadings (t):", {n: f"{b[i+1]:+.2f} ({t[i+1]:+.1f})" for i, n in enumerate(names[1:])})
json.dump(OUT, open(ROOT / "runs" / "ovx_decomposition.json", "w"), indent=1)
print("\nsaved runs/ovx_decomposition.json; holdout loaded: NO (max date %s)" % mkt.index.max().date())
