from __future__ import annotations
import numpy as np
from scipy import stats as st

EULER = 0.5772156649015329


def newey_west_tstat(x, lag: int = 5) -> dict:
    """t-stat of the mean of a (possibly autocorrelated) series using Bartlett-kernel HAC variance."""
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    T = len(x)
    if T < 30:
        return {"mean": float(np.mean(x)) if T else np.nan, "t": np.nan, "se": np.nan, "n": T}
    m = x.mean(); d = x - m
    g0 = (d @ d) / T
    var = g0
    for l in range(1, min(lag, T - 1) + 1):
        gl = (d[l:] @ d[:-l]) / T
        var += 2 * (1 - l / (lag + 1)) * gl
    se = np.sqrt(max(var, 1e-18) / T)
    return {"mean": float(m), "t": float(m / se), "se": float(se), "n": T}


def sharpe(x, periods: int = 252) -> float:
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    if len(x) < 30 or x.std(ddof=1) == 0:
        return np.nan
    return float(x.mean() / x.std(ddof=1) * np.sqrt(periods))


def block_bootstrap_sharpe_ci(x, block: int = 20, n: int = 500, seed: int = 0, periods: int = 252) -> list:
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    T = len(x)
    if T < 3 * block:
        return [np.nan, np.nan]
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(T / block))
    starts = rng.integers(0, T - block + 1, size=(n, nb))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]).reshape(n, -1)[:, :T]
    s = x[idx]
    sr = s.mean(axis=1) / s.std(axis=1, ddof=1) * np.sqrt(periods)
    return [float(np.percentile(sr, 2.5)), float(np.percentile(sr, 97.5))]


def max_drawdown(pnl) -> float:
    c = np.cumsum(np.nan_to_num(np.asarray(pnl, float)))
    peak = np.maximum.accumulate(c)
    return float((c - peak).min())


def prob_sharpe_ratio(sr: float, n_obs: int, skew: float, kurt: float, sr_star: float = 0.0) -> float:
    """PSR (Bailey & Lopez de Prado 2012). sr, sr_star in per-observation (daily) units; kurt is RAW kurtosis."""
    denom = np.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr ** 2, 1e-12))
    return float(st.norm.cdf((sr - sr_star) * np.sqrt(n_obs - 1) / denom))


def deflated_sharpe_ratio(x, n_trials: int, trial_sr_var: float) -> dict:
    """DSR (Bailey & Lopez de Prado 2014): probability the true Sharpe > 0 after accounting for the number of trials.
    x: daily net pnl of the selected strategy. trial_sr_var: variance of daily Sharpe across ALL trials tried."""
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    T = len(x)
    if T < 60 or x.std(ddof=1) == 0:
        return {"dsr": np.nan, "sr0_daily": np.nan, "n_trials": n_trials}
    sr = x.mean() / x.std(ddof=1)
    sk, ku = st.skew(x), st.kurtosis(x, fisher=False)
    if n_trials < 2 or not np.isfinite(trial_sr_var) or trial_sr_var <= 0:
        sr0 = 0.0
    else:
        sr0 = np.sqrt(trial_sr_var) * ((1 - EULER) * st.norm.ppf(1 - 1 / n_trials)
                                       + EULER * st.norm.ppf(1 - 1 / (n_trials * np.e)))
    return {"dsr": prob_sharpe_ratio(sr, T, sk, ku, sr0), "sr_daily": float(sr), "sr0_daily": float(sr0),
            "n_trials": int(n_trials), "trial_sr_var": float(trial_sr_var) if np.isfinite(trial_sr_var) else None}
