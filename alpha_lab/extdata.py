"""Stage 5b (system revision #11): free public market / macro / ETF data, made point-in-time.

Sources (all free, no key): FRED csv endpoint (St. Louis Fed) and Yahoo Finance via yfinance (same client as the price data).
Point-in-time rules, applied when the series panel is built (never inside candidate code):
  * FRED series and index LEVELS (VIX, VVIX, SKEW, yields, spreads, dollar, oil, policy uncertainty): the value for date d is first
    usable at the close of the NEXT trading day (lag of one trading day). Gaps are forward-filled for at most 5 trading days.
  * ETF RETURNS (adjusted close-to-close): known at the close of day t, exactly like stock returns. No forward fill.
  * Revisions: these series are rarely revised (market prices, daily rates); FRED's latest vintage is used - a known limitation.
Not included (and why): ICE BofA high-yield OAS (FRED now serves only ~3 years of history), NFCI / financial-stress indices (revised
weekly), short interest and earnings dates (no free, complete point-in-time history), fundamentals (Stage 5c).
"""
from __future__ import annotations
import io
import json
import time
import urllib.request

import numpy as np
import pandas as pd

from .config import cache_dir

FRED = {  # id: (feature, meaning, unit)
    "VIXCLS": ("mkt_vix", "CBOE VIX: S&P 500 30-day implied volatility (market fear)", "index points"),
    "VXVCLS": ("mkt_vix3m", "CBOE 3-month VIX (term structure with mkt_vix)", "index points"),
    "OVXCLS": ("mkt_ovx", "CBOE crude-oil implied volatility", "index points"),
    "GVZCLS": ("mkt_gvz", "CBOE gold implied volatility", "index points"),
    "DGS3MO": ("rate_3m", "3-month Treasury constant-maturity yield", "percent"),
    "DGS2": ("rate_2y", "2-year Treasury yield", "percent"),
    "DGS10": ("rate_10y", "10-year Treasury yield", "percent"),
    "T10Y2Y": ("curve_10y2y", "10-year minus 2-year Treasury yield (yield-curve slope)", "percent"),
    "T10Y3M": ("curve_10y3m", "10-year minus 3-month Treasury yield", "percent"),
    "BAA10Y": ("credit_baa10y", "Moody's Baa corporate yield minus 10-year Treasury (credit spread)", "percent"),
    "AAA10Y": ("credit_aaa10y", "Moody's Aaa corporate yield minus 10-year Treasury", "percent"),
    "T10YIE": ("infl_breakeven10y", "10-year breakeven inflation (Treasury minus TIPS)", "percent"),
    "DFF": ("rate_fedfunds", "Effective federal funds rate", "percent"),
    "DTWEXBGS": ("usd_index", "Broad trade-weighted US dollar index", "index"),
    "DCOILWTICO": ("oil_wti", "WTI crude oil spot price", "USD per barrel"),
    "USEPUINDXD": ("policy_uncertainty", "Daily US economic policy uncertainty index (news-based)", "index"),
}
YAHOO_LEVELS = {"^VVIX": ("mkt_vvix", "CBOE VVIX: volatility of VIX", "index points"),
                "^SKEW": ("mkt_skew", "CBOE SKEW: price of S&P 500 tail risk from options", "index points")}
YAHOO_ETF = {"SPY": "S&P 500", "IWM": "Russell 2000 small caps", "QQQ": "Nasdaq-100", "TLT": "20+ year Treasuries", "IEF": "7-10 year Treasuries",
             "HYG": "high-yield corporate bonds", "LQD": "investment-grade corporate bonds", "GLD": "gold", "USO": "crude oil",
             "EEM": "emerging-market equities", "EFA": "developed ex-US equities"}
SECTOR_ETF = {"Information Technology": "XLK", "Financials": "XLF", "Energy": "XLE", "Health Care": "XLV", "Industrials": "XLI",
              "Consumer Discretionary": "XLY", "Consumer Staples": "XLP", "Utilities": "XLU", "Materials": "XLB", "Real Estate": "XLRE",
              "Communication Services": "XLC"}
LAG_LEVELS, FFILL_LIMIT = 1, 5


def _fred(series_id: str, start: str = "2010-01-01", timeout=30) -> pd.Series:
    """FRED csv endpoint. `requests` is used (a yfinance dependency): plain urllib hangs on this endpoint in some networks."""
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv"
    try:
        import requests
        r = requests.get(url, params={"id": series_id, "cosd": start}, timeout=timeout)
        r.raise_for_status(); txt = r.text
    except ImportError:
        req = urllib.request.Request(f"{url}?id={series_id}&cosd={start}", headers={"User-Agent": "Mozilla/5.0"})
        txt = urllib.request.urlopen(req, timeout=timeout).read().decode()
    df = pd.read_csv(io.StringIO(txt))
    s = pd.to_numeric(df.iloc[:, 1], errors="coerce")
    s.index = pd.to_datetime(df.iloc[:, 0])
    return s.dropna()


def fetch(cfg: dict) -> dict:
    """Download raw series into data/cache/ext/ (resumable: existing files are kept unless older than 1 day)."""
    from .data import _download_chunk
    d = cache_dir(cfg) / "ext"; d.mkdir(exist_ok=True)
    start = cfg["data"]["start"]
    end = cfg["data"]["end"] or (pd.Timestamp.today().normalize() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    rep = {"fred": {}, "yahoo": {}}
    for sid in FRED:
        p = d / f"fred_{sid}.csv"
        if not p.exists() or time.time() - p.stat().st_mtime > 86400:
            try:
                _fred(sid, start=str(pd.Timestamp(start) - pd.DateOffset(months=1)).split(" ")[0]).rename(sid).to_csv(p)
            except Exception as e:      # noqa: one bad series must not stop the rest
                rep["fred"][sid] = "FAILED: %s" % str(e)[:120]; continue
        rep["fred"][sid] = "ok"
    tick = list(YAHOO_LEVELS) + list(YAHOO_ETF) + list(SECTOR_ETF.values())
    p = d / "yahoo_adjclose.parquet"
    if not p.exists() or time.time() - p.stat().st_mtime > 86400:
        raw = _download_chunk(tick, start, end)
        px = raw["Adj Close"] if "Adj Close" in raw.columns.get_level_values(0) else raw["Close"]
        px.to_parquet(p)
    px = pd.read_parquet(p)
    for t in tick:
        rep["yahoo"][t] = "ok" if t in px.columns and px[t].notna().any() else "MISSING"
    (d / "fetch_report.json").write_text(json.dumps({"fetched_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **rep}, indent=1))
    return rep


def build(cfg: dict) -> pd.DataFrame:
    """Align every series to the stock trading calendar with the point-in-time rules above; save data/cache/ext_series.parquet."""
    cd = cache_dir(cfg); d = cd / "ext"
    cal = pd.read_parquet(cd / ("panel_close.parquet" if (cd / "panel_close.parquet").exists() else "panel_pit_close.parquet")).index
    cols = {}

    def level(s: pd.Series) -> pd.Series:
        s = s.sort_index()
        s = s.reindex(s.index.union(cal)).ffill(limit=FFILL_LIMIT).reindex(cal)
        return s.shift(LAG_LEVELS)                       # known at the close of the NEXT trading day

    for sid, (name, _m, _u) in FRED.items():
        p = d / f"fred_{sid}.csv"
        if p.exists():
            s = pd.read_csv(p, index_col=0, parse_dates=True).iloc[:, 0]
            cols[name] = level(s)
    px = pd.read_parquet(d / "yahoo_adjclose.parquet")
    for t, (name, _m, _u) in YAHOO_LEVELS.items():
        if t in px.columns:
            cols[name] = level(px[t].dropna())
    for t in list(YAHOO_ETF) + list(SECTOR_ETF.values()):
        if t in px.columns:
            p_ = px[t].reindex(cal)
            cols[f"etf_{t.lower()}_ret"] = (p_ / p_.shift(1) - 1).replace([np.inf, -np.inf], np.nan)   # same timing as stock returns
    out = pd.DataFrame(cols, index=cal)
    out.to_parquet(cd / "ext_series.parquet")
    summary = {c: {"first": str(out[c].first_valid_index().date()) if out[c].notna().any() else None,
                   "coverage_2013_2021": float(out[c].loc["2013":"2021"].notna().mean())} for c in out.columns}
    (d / "build_report.json").write_text(json.dumps(summary, indent=1))
    return out


def feature_dictionary() -> list[dict]:
    """Rows for the prompt / vetting, in the same format as features.FEATURE_DICTIONARY."""
    rows = []
    lag = "value of the PREVIOUS trading day (published with a lag); same number for every stock on a day"
    for _sid, (name, meaning, unit) in FRED.items():
        rows.append(dict(name=name, meaning=meaning, unit=unit, available=lag, missing="NaN before the series starts; gaps filled <= 5 days"))
    for _t, (name, meaning, unit) in YAHOO_LEVELS.items():
        rows.append(dict(name=name, meaning=meaning, unit=unit, available=lag, missing="NaN before the series starts"))
    for t, what in YAHOO_ETF.items():
        rows.append(dict(name=f"etf_{t.lower()}_ret", meaning=f"daily total return of the {t} ETF ({what})", unit="fraction",
                         available="close of t; same number for every stock on a day", missing="NaN if no data"))
    rows += [
        dict(name="mkt_ret_1d", meaning="equal-weighted mean ret_1d of the day's universe (the market move); same for every stock",
             unit="fraction", available="close of t", missing="NaN on days without data"),
        dict(name="sector_ret_1d", meaning="equal-weighted mean ret_1d of the stock's GICS sector within the day's universe", unit="fraction",
             available="close of t", missing="NaN if the sector has no universe stock that day"),
        dict(name="sector_etf_ret", meaning="daily return of the stock's sector SPDR ETF (XLK, XLF, ...); before XLRE (2015) / XLC (2018) "
             "existed, sector_ret_1d is used instead", unit="fraction", available="close of t", missing="NaN if both are missing"),
    ]
    return rows


def ext_names() -> list[str]:
    return [r["name"] for r in feature_dictionary()]
