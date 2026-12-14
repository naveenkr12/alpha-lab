"""Data layer: universe list, price download (cached), panel construction, quality report.

DATA CONTRACT (see also features.FEATURE_DICTIONARY):
  * Daily bars from Yahoo Finance via yfinance (free). Open/High/Low/Close are adjusted for splits AND dividends
    (total-return style) using factor = AdjClose/Close applied to all four prices. Volume is the vendor's (split-adjusted) share volume.
  * Row t of every panel = information known at the CLOSE of trading day t.
  * Universe(t) = top-N tickers by trailing median dollar volume, computed with data <= t only (point-in-time liquidity rank).
  * KNOWN LIMITATION: ticker list = TODAY's S&P 500 constituents -> survivorship bias. Delisted/removed names are absent.
"""
from __future__ import annotations
import io, json, os, time, urllib.request
from pathlib import Path
import numpy as np
import pandas as pd

from .config import cache_dir

FIELDS = ["Open", "High", "Low", "Close", "Adj Close", "Volume"]
UA = {"User-Agent": "Mozilla/5.0 (alpha_lab research prototype)"}


def panel_prefix(cfg: dict) -> str:
    """Point-in-time panels (protocol v0.5+) live in their own files so protocols v0.1-v0.4 keep loading exactly the panels they always did."""
    return "panel_pit_" if cfg["scope"]["universe"].get("membership") else "panel_"


def fetch_sp500_list(cfg: dict, force: bool = False) -> pd.DataFrame:
    p = cache_dir(cfg) / "universe_list.csv"
    if p.exists() and not force:
        return pd.read_csv(p)
    req = urllib.request.Request("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", headers=UA)
    html = urllib.request.urlopen(req, timeout=30).read().decode()
    t = pd.read_html(io.StringIO(html))[0]
    df = pd.DataFrame({
        "symbol": t["Symbol"].astype(str),
        "yahoo_symbol": t["Symbol"].astype(str).str.replace(".", "-", regex=False),
        "sector": t["GICS Sector"].astype(str),
    })
    df.to_csv(p, index=False)
    return df


def _download_chunk(tickers, start, end, tries=3):
    import yfinance as yf
    yf.set_tz_cache_location(os.path.expanduser("~/.cache/alpha_lab_yf"))
    last = None
    for k in range(tries):
        try:
            df = yf.download(tickers, start=start, end=end, auto_adjust=False, progress=False,
                             threads=False, group_by="column")
            if df is not None and len(df):
                return df
        except Exception as e:  # noqa
            last = e
        time.sleep(2 * (k + 1))
    raise RuntimeError(f"download failed for {tickers[:3]}...: {last}")


def download_prices(cfg: dict, force: bool = False, chunk: int = 25, limit: int | None = None,
                    max_seconds: float | None = None) -> dict:
    """Resumable: each chunk is cached to data/cache/chunks/. Re-run until status == 'complete'."""
    cd = cache_dir(cfg)
    ch = cd / "chunks"; ch.mkdir(exist_ok=True)
    lst = fetch_sp500_list(cfg)
    syms = list(lst["yahoo_symbol"])[: limit or None]
    start = cfg["data"]["start"]
    end = cfg["data"]["end"] or (pd.Timestamp.today().normalize() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    t0 = time.time()
    failed = []
    n_chunks = (len(syms) + chunk - 1) // chunk
    for ci in range(n_chunks):
        sub = syms[ci * chunk:(ci + 1) * chunk]
        fp = ch / f"chunk_{ci:03d}.parquet"
        if fp.exists() and not force:
            continue
        if max_seconds and time.time() - t0 > max_seconds:
            break
        try:
            df = _download_chunk(sub, start, end)
        except Exception as e:  # noqa
            failed += sub
            print(f"chunk {ci} failed: {e}", flush=True)
            continue
        if not isinstance(df.columns, pd.MultiIndex):
            df.columns = pd.MultiIndex.from_product([df.columns, sub[:1]])
        df.to_parquet(fp)
        print(f"chunk {ci + 1}/{n_chunks} ok", flush=True)
        time.sleep(0.5)
    done = sorted(ch.glob("chunk_*.parquet"))
    status = "complete" if len(done) == n_chunks else "partial"
    rep = {"status": status, "chunks_done": len(done), "chunks_total": n_chunks, "failed_tickers_this_run": failed,
           "start": start, "end": end}
    if status == "complete":
        frames = [pd.read_parquet(p) for p in done]
        for f in FIELDS:
            parts = [fr[f] for fr in frames if f in fr.columns.get_level_values(0)]
            panel = pd.concat(parts, axis=1)
            panel = panel.loc[:, ~panel.columns.duplicated()].sort_index()
            panel.index = pd.to_datetime(panel.index).tz_localize(None)
            panel.to_parquet(cd / f"raw_{f.replace(' ', '_')}.parquet")
        close = pd.read_parquet(cd / "raw_Close.parquet")
        rep.update(tickers_with_data=int(close.notna().any().sum()), n_dates=int(len(close)),
                   first_date=str(close.index.min().date()), last_date=str(close.index.max().date()))
    json.dump(rep, open(cd / "download_report.json", "w"), indent=2)
    return rep


def build_panels(cfg: dict) -> dict:
    """Build and cache base panels (adjusted OHLC, volume, dollar volume, raw close, universe mask)."""
    cd = cache_dir(cfg)

    def rd(n):                       # base raw panel (+ rawpit_<n> = price history of PIT members missing from the base list, see pit.py)
        base = pd.read_parquet(cd / f"raw_{n}.parquet")
        extra = cd / f"rawpit_{n}.parquet"
        if cfg["scope"]["universe"].get("membership") and extra.exists():
            ex = pd.read_parquet(extra)
            ex = ex[[c for c in ex.columns if c not in base.columns]]
            base = pd.concat([base, ex], axis=1).sort_index()
        return base
    o, h, l, c, ac, v = (rd(n) for n in ["Open", "High", "Low", "Close", "Adj_Close", "Volume"])
    fac = (ac / c).replace([np.inf, -np.inf], np.nan)
    panels = {
        "open": o * fac, "high": h * fac, "low": l * fac, "close": ac,
        "volume": v, "close_raw": c, "dollar_volume": c * v,
    }
    u = cfg["scope"]["universe"]
    med = panels["dollar_volume"].rolling(u["lookback_days"], min_periods=u["lookback_days"] // 2).median()
    hist = panels["close"].notna().cumsum()
    elig = (hist >= u["min_history_days"]) & (c >= u["min_price"]) & panels["close"].notna() & med.notna() \
        & panels["open"].notna()
    if u.get("membership") == "pit_sp500":           # protocol v0.5: only names that were index members ON that day (pit.py)
        from . import pit
        mem = pit.membership_matrix(pit.fetch_snapshots(cfg), panels["close"].index, columns=panels["close"].columns)
        elig = elig & mem
        panels["membership"] = mem
    rank = med.where(elig).rank(axis=1, ascending=False)
    panels["universe"] = (rank <= u["size"])
    for k, df in panels.items():
        df.to_parquet(cd / f"{panel_prefix(cfg)}{k}.parquet")
    return panels


def load_panels(cfg: dict, max_date: str | pd.Timestamp | None = None) -> dict:
    """Load cached panels, hard-truncated at max_date (the research loop never gets holdout rows)."""
    cd = cache_dir(cfg)
    names = ["open", "high", "low", "close", "volume", "close_raw", "dollar_volume", "universe"]
    out = {}
    for n in names:
        df = pd.read_parquet(cd / f"{panel_prefix(cfg)}{n}.parquet")
        if max_date is not None:
            df = df.loc[:pd.Timestamp(max_date)]
        out[n] = df
    lst = fetch_sp500_list(cfg).set_index("yahoo_symbol")["sector"]
    out["sector"] = lst.reindex(out["close"].columns)
    if cfg.get("data", {}).get("extended"):            # protocol v0.3+: market / macro / ETF series (alpha_lab/extdata.py)
        p = cd / "ext_series.parquet"
        if not p.exists():
            raise FileNotFoundError("extended data missing: run `python -m alpha_lab.cli --config <protocol file> fetch-ext`")
        ext = pd.read_parquet(p)
        if max_date is not None:
            ext = ext.loc[:pd.Timestamp(max_date)]
        out["ext"] = ext.reindex(out["close"].index)
    return out


def quality_report(cfg: dict) -> dict:
    cd = cache_dir(cfg)
    pan = {n: pd.read_parquet(cd / f"{panel_prefix(cfg)}{n}.parquet") for n in ["close", "volume", "universe", "open"]}
    c, v, u = pan["close"], pan["volume"], pan["universe"]
    ret = c.pct_change(fill_method=None)
    cov = c.notna().mean()
    first = c.apply(lambda s: s.first_valid_index())
    rep = {
        "n_tickers": int(c.shape[1]), "n_dates": int(c.shape[0]),
        "date_range": [str(c.index.min().date()), str(c.index.max().date())],
        "tickers_missing_more_than_20pct_of_their_life": int(
            (c.apply(lambda s: s.loc[s.first_valid_index():].isna().mean() if s.first_valid_index() is not None else 1.0) > 0.2).sum()),
        "tickers_starting_after_2015": int((first > pd.Timestamp("2015-01-01")).sum()),
        "extreme_daily_moves_abs_gt_50pct": int((ret.abs() > 0.5).sum().sum()),
        "zero_volume_days": int((v == 0).sum().sum()),
        "universe_size_per_day": {"min": int(u.sum(axis=1).min()), "median": float(u.sum(axis=1).median()),
                                  "max": int(u.sum(axis=1).max())},
        "universe_first_valid_date": str(u.index[u.sum(axis=1) > 0][0].date()),
        "open_missing_where_close_present": int((pan["open"].isna() & c.notna()).sum().sum()),
        "limitations": [
            ("Universe = point-in-time S&P 500 membership (pit.py); Yahoo lacks prices for some delisted names -> RESIDUAL survivorship bias, "
             "measured in pit_coverage_report.json." if cfg["scope"]["universe"].get("membership")
             else "Survivorship bias: ticker list is today's S&P 500 constituents."),
            "Vendor data (Yahoo) has no point-in-time corrections; adjusted prices are restated retroactively.",
            "Sector labels are current GICS, applied to the whole history" + (" (NaN for names no longer in the index)." if cfg["scope"]["universe"].get("membership") else "."),
        ],
    }
    json.dump(rep, open(cd / "quality_report.json", "w"), indent=2)
    return rep
