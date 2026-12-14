"""Factor-neutral evaluation (revision #22, PREVIEW). Is a candidate's IC just a known risk factor in disguise?

Each day the candidate's score is cross-sectionally regressed on standard, point-in-time risk exposures
(market beta, size/liquidity, volatility, 12-1 momentum, 5-day reversal) plus sector dummies; the IC of the RESIDUAL is reported.
All exposures use data through the close of day t only (same timing as candidate scores). Informational unless the config has
gates.dev.min_factor_neutral_ic_tstat (absent in every shipped config). Deterministic, no LLM.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

from .stats import newey_west_tstat

FACTOR_NAMES = ["beta_252", "size_dv60", "vol_60", "mom_12_1", "rev_5"]


def factor_exposures(panels: dict, universe: pd.DataFrame) -> dict:
    """Point-in-time exposures [date x ticker]. Size uses log 60d median dollar volume (no market caps in free data)."""
    c = panels["close"]
    uni = universe.astype(bool)
    r = (c / c.shift(1) - 1).replace([np.inf, -np.inf], np.nan)
    mkt = r.where(uni).mean(axis=1)
    mvar = mkt.rolling(252, min_periods=126).var()
    cov = r.rolling(252, min_periods=126).cov(mkt)
    beta = cov.div(mvar, axis=0)
    dv = panels["dollar_volume"]
    size = np.log(dv.where(dv > 0).rolling(60, min_periods=40).median())
    vol = r.rolling(60, min_periods=40).std()
    mom = c.shift(21) / c.shift(252) - 1
    rev = c / c.shift(5) - 1
    out = {"beta_252": beta, "size_dv60": size, "vol_60": vol, "mom_12_1": mom, "rev_5": rev}
    return {k: v.replace([np.inf, -np.inf], np.nan) for k, v in out.items()}


def _z(a: np.ndarray) -> np.ndarray:
    """rank -> z within the valid entries of a 1-d array (ties averaged)."""
    out = np.full(a.shape, np.nan)
    ok = np.isfinite(a)
    if ok.sum() < 3:
        return out
    rk = pd.Series(a[ok]).rank().to_numpy()
    rk = (rk - rk.mean())
    sd = rk.std()
    out[ok] = rk / sd if sd > 0 else 0.0
    return out


def neutralize(sig: pd.DataFrame, exposures: dict, sector: pd.Series | None, universe: pd.DataFrame, dates,
               min_names: int = 50) -> tuple[pd.DataFrame, pd.Series, pd.DataFrame]:
    """Per date: z(rank(score)) ~ 1 + z(rank(each factor)) + sector dummies (labelled sectors only). Returns residuals,
    R^2 per date, and the per-date factor loadings (slopes on the z-scored factors)."""
    cols = universe.columns
    S = sig.reindex(index=dates, columns=cols).where(universe.reindex(index=dates, columns=cols).fillna(False).astype(bool))
    F = {k: v.reindex(index=dates, columns=cols) for k, v in exposures.items()}
    sec = sector.reindex(cols) if sector is not None else pd.Series(index=cols, dtype=object)
    labs = [s for s in sec.dropna().unique()]
    D = np.column_stack([(sec == s).to_numpy(float) for s in labs]) if labs else np.zeros((len(cols), 0))
    if D.shape[1] > 1:
        D = D[:, 1:]                                   # drop one dummy (intercept present); unlabelled names load on the intercept only
    resid = np.full(S.shape, np.nan)
    r2 = np.full(len(dates), np.nan)
    loads = np.full((len(dates), len(F)), np.nan)
    Sv = S.to_numpy(float)
    Fv = [F[k].to_numpy(float) for k in FACTOR_NAMES if k in F]
    for i in range(len(dates)):
        y = _z(Sv[i])
        Xf = np.column_stack([_z(f[i]) for f in Fv])
        ok = np.isfinite(y) & np.isfinite(Xf).all(axis=1)
        if ok.sum() < max(min_names, Xf.shape[1] + D.shape[1] + 5):
            continue
        X = np.column_stack([np.ones(ok.sum()), Xf[ok], D[ok]])
        keep = X.std(axis=0) > 0
        keep[0] = True
        X = X[:, keep]
        b, *_ = np.linalg.lstsq(X, y[ok], rcond=None)
        e = y[ok] - X @ b
        resid[i, np.flatnonzero(ok)] = e
        tss = ((y[ok] - y[ok].mean()) ** 2).sum()
        r2[i] = 1 - (e ** 2).sum() / tss if tss > 0 else np.nan
        nf = len(Fv)
        fk = keep[1:1 + nf]
        lv = np.full(nf, np.nan); lv[fk] = b[1:1 + int(fk.sum())]
        loads[i] = lv
    return (pd.DataFrame(resid, index=dates, columns=cols), pd.Series(r2, index=dates),
            pd.DataFrame(loads, index=dates, columns=[k for k in FACTOR_NAMES if k in F]))


def factor_report(mkt, sig: pd.DataFrame, split: str) -> dict:
    """Raw vs factor-neutral rank IC on one split of a Market (exposures cached on the market object)."""
    from .backtest import _rank_ic
    cfg = mkt.cfg
    min_n = cfg["portfolio"]["min_names_per_day"]
    if getattr(mkt, "_factor_exp", None) is None:
        mkt._factor_exp = factor_exposures(mkt.panels, mkt.universe)
    dates = mkt.window(split)
    resid, r2, loads = neutralize(sig, mkt._factor_exp, mkt.panels.get("sector"), mkt.universe, dates, min_n)
    L = mkt.labels.loc[dates]
    S = sig.reindex(index=dates, columns=mkt.universe.columns).where(mkt.universe.loc[dates])
    ic_raw = _rank_ic(S.where(resid.notna()), L, min_n)
    ic_res = _rank_ic(resid, L, min_n)
    lag = cfg["stats"]["nw_lag"]
    nr, nn = newey_west_tstat(ic_raw.dropna().values, lag), newey_west_tstat(ic_res.dropna().values, lag)
    raw_mean = nr["mean"]
    return {"split": split, "factors": list(loads.columns) + ["sector"], "n_days": int(ic_res.notna().sum()),
            "ic_raw_same_days": raw_mean, "ic_tstat_raw_same_days": nr["t"],
            "ic_factor_neutral": nn["mean"], "ic_tstat_factor_neutral": nn["t"],
            "share_of_ic_kept": (float(nn["mean"] / raw_mean) if raw_mean and np.isfinite(raw_mean) and abs(raw_mean) > 1e-12 else None),
            "mean_r2_on_factors": float(np.nanmean(r2.values)) if r2.notna().any() else None,
            "mean_loadings": {k: float(v) for k, v in loads.mean().items()}}
