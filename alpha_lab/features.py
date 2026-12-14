"""Feature dictionary + controlled feature access for candidate signals.

Every panel is indexed [date x ticker]. Row t = information known at the close of day t.
Candidate code never sees forward returns, labels, tickers, or dates: only these panels (via `f`) and the safe operators (via `ops`).
"""
from __future__ import annotations
import numpy as np
import pandas as pd

FEATURE_DICTIONARY = [
    dict(name="open", meaning="Opening price of day t, adjusted for splits and dividends", unit="USD (adjusted)",
         available="known at open of t (so at close of t)", missing="NaN if no trade/data; never filled"),
    dict(name="high", meaning="Intraday high of day t (adjusted)", unit="USD (adjusted)", available="close of t", missing="NaN if no data"),
    dict(name="low", meaning="Intraday low of day t (adjusted)", unit="USD (adjusted)", available="close of t", missing="NaN if no data"),
    dict(name="close", meaning="Closing price of day t, adjusted for splits and dividends (total-return style)", unit="USD (adjusted)",
         available="close of t", missing="NaN if no data"),
    dict(name="volume", meaning="Shares traded on day t (vendor, split-adjusted)", unit="shares",
         available="close of t", missing="NaN if no data; 0 possible (flag as suspicious)"),
    dict(name="dollar_volume", meaning="Raw close x volume on day t: traded dollars, comparable across stocks of different price", unit="USD",
         available="close of t", missing="NaN if either input NaN"),
    dict(name="close_raw", meaning="Unadjusted closing price of day t (price level, not a return)", unit="USD (raw)",
         available="close of t", missing="NaN if no data"),
    dict(name="ret_1d", meaning="Close-to-close return, close(t)/close(t-1)-1, adjusted", unit="fraction", available="close of t", missing="NaN if either close NaN"),
    dict(name="overnight_ret", meaning="open(t)/close(t-1)-1 (gap return)", unit="fraction", available="close of t", missing="NaN if either input NaN"),
    dict(name="intraday_ret", meaning="close(t)/open(t)-1", unit="fraction", available="close of t", missing="NaN if either input NaN"),
    dict(name="range_hl", meaning="(high-low)/close on day t: intraday range as a fraction of price", unit="fraction", available="close of t", missing="NaN if any input NaN"),
]
FEATURE_NAMES = [d["name"] for d in FEATURE_DICTIONARY]


def ext_feature_dictionary() -> list[dict]:
    from .extdata import feature_dictionary
    return feature_dictionary()


EXT_FEATURE_NAMES = [d["name"] for d in ext_feature_dictionary()]
ALL_FEATURE_NAMES = FEATURE_NAMES + EXT_FEATURE_NAMES      # the static vetter accepts all; a run only HAS the ext ones in protocol v0.3+


def build_feature_panels(panels: dict) -> dict:
    o, h, l, c = panels["open"], panels["high"], panels["low"], panels["close"]
    f = {
        "open": o, "high": h, "low": l, "close": c,
        "volume": panels["volume"], "dollar_volume": panels["dollar_volume"], "close_raw": panels["close_raw"],
        "ret_1d": c / c.shift(1) - 1,
        "overnight_ret": o / c.shift(1) - 1,
        "intraday_ret": c / o - 1,
        "range_hl": (h - l) / c,
    }
    f = {k: v.replace([np.inf, -np.inf], np.nan) for k, v in f.items()}
    if "ext" not in panels:
        return f                                   # v0.1 / v0.2: exactly the original 11 panels
    return ExtendedFeatures(f, panels)


class ExtendedFeatures(dict):
    """The 11 base panels plus market-wide series broadcast to [date x ticker] and sector features, built LAZILY on first use
    (a broadcast panel is ~12 MB; most candidates use one or two)."""

    def __init__(self, base: dict, panels: dict):
        super().__init__(base)
        self._ext, self._uni, self._sector = panels["ext"], panels["universe"], panels["sector"]
        self.names = list(base) + EXT_FEATURE_NAMES

    def __contains__(self, k):
        return k in self.names

    def __missing__(self, k):
        if k not in self.names:
            raise KeyError(k)
        v = self._build(k)
        dict.__setitem__(self, k, v)
        return v

    def _bc(self, s: pd.Series) -> pd.DataFrame:
        s = s.reindex(self._uni.index)
        return pd.DataFrame(np.repeat(s.to_numpy(dtype=float)[:, None], self._uni.shape[1], axis=1), index=self._uni.index, columns=self._uni.columns)

    def _sector_mean(self) -> pd.DataFrame:
        r = self["ret_1d"].where(self._uni)
        out = pd.DataFrame(np.nan, index=r.index, columns=r.columns)
        for sec in self._sector.dropna().unique():
            cols = self._sector.index[self._sector == sec]
            out[cols] = np.repeat(r[cols].mean(axis=1).to_numpy()[:, None], len(cols), axis=1)
        unk = self._sector.index[self._sector.isna()]          # PIT universe (v0.5): names without a sector use the market mean
        if len(unk):
            out[unk] = np.repeat(r.mean(axis=1).to_numpy()[:, None], len(unk), axis=1)
        return out

    def _build(self, k: str) -> pd.DataFrame:
        from .extdata import SECTOR_ETF
        if k == "mkt_ret_1d":
            return self._bc(self["ret_1d"].where(self._uni).mean(axis=1))
        if k == "sector_ret_1d":
            return self._sector_mean()
        if k == "sector_etf_ret":
            out = pd.DataFrame(np.nan, index=self._uni.index, columns=self._uni.columns)
            for sec, etf in SECTOR_ETF.items():
                col = f"etf_{etf.lower()}_ret"
                cols = self._sector.index[self._sector == sec]
                if col in self._ext.columns and len(cols):
                    out[cols] = np.repeat(self._ext[col].reindex(out.index).to_numpy()[:, None], len(cols), axis=1)
            return out.fillna(self["sector_ret_1d"])
        if k in self._ext.columns:
            return self._bc(self._ext[k])
        return pd.DataFrame(np.nan, index=self._uni.index, columns=self._uni.columns)


class FeatureAccess:
    """Read-only access: every attribute returns a COPY so candidate code cannot mutate shared state."""

    def __init__(self, feats: dict):
        object.__setattr__(self, "_feats", feats)

    def __getattr__(self, name):
        feats = object.__getattribute__(self, "_feats")
        if name in feats:
            return feats[name].copy()
        raise AttributeError(f"unknown feature '{name}'. Available: {', '.join(getattr(feats, 'names', None) or FEATURE_NAMES)}")

    def __setattr__(self, k, v):
        raise AttributeError("FeatureAccess is read-only")


def _clean(x: pd.DataFrame) -> pd.DataFrame:
    return x.replace([np.inf, -np.inf], np.nan)


class Ops:
    """Safe operator library. Time-series ops look BACKWARD only. Cross-sectional ops act within the day's universe."""

    def __init__(self, universe: pd.DataFrame, sector: pd.Series):
        self._u = universe.astype(bool)
        self._sector = sector

    # ---- time-series (trailing windows, strict: NaN until the window is full) ----
    def delay(self, x, n):
        """x lagged by n>=0 days (value known n days ago)."""
        if n < 0: raise ValueError("delay needs n >= 0")
        return x.shift(int(n))

    def delta(self, x, n):
        """x - delay(x, n)"""
        return x - self.delay(x, n)

    def ret(self, x, n):
        """x / delay(x, n) - 1 (n>=1): n-day return of a price-like panel"""
        if n < 1: raise ValueError("ret needs n >= 1")
        return _clean(x / x.shift(int(n)) - 1)

    def ts_mean(self, x, n): return x.rolling(int(n), min_periods=int(n)).mean()
    def ts_std(self, x, n): return x.rolling(int(n), min_periods=int(n)).std()
    def ts_sum(self, x, n): return x.rolling(int(n), min_periods=int(n)).sum()
    def ts_min(self, x, n): return x.rolling(int(n), min_periods=int(n)).min()
    def ts_max(self, x, n): return x.rolling(int(n), min_periods=int(n)).max()
    def ts_median(self, x, n): return x.rolling(int(n), min_periods=int(n)).median()
    def ts_rank(self, x, n):
        """percentile rank of today's value within its own trailing n-day window (0..1)"""
        return x.rolling(int(n), min_periods=int(n)).rank(pct=True)

    def ts_zscore(self, x, n):
        """(x - trailing mean) / trailing std over n days"""
        return _clean((x - self.ts_mean(x, n)) / self.ts_std(x, n))

    def ts_corr(self, x, y, n): return _clean(x.rolling(int(n), min_periods=int(n)).corr(y))

    def ts_decay_linear(self, x, n):
        """linearly decay-weighted trailing mean (most recent day has weight n, oldest weight 1)"""
        n = int(n); num = 0; den = 0
        for k in range(n):
            w = n - k
            num = num + w * x.shift(k); den = den + w
        return _clean(num / den)

    # ---- cross-sectional (within the day's universe only) ----
    def _m(self, x): return x.where(self._u.reindex_like(x).fillna(False))

    def cs_rank(self, x):
        """percentile rank across the day's universe (0..1)"""
        return self._m(x).rank(axis=1, pct=True)

    def cs_zscore(self, x):
        x = self._m(x); return _clean(x.sub(x.mean(axis=1), axis=0).div(x.std(axis=1), axis=0))

    def cs_demean(self, x):
        x = self._m(x); return x.sub(x.mean(axis=1), axis=0)

    def cs_winsor(self, x, k=3.0):
        """clip each day's cross-section at mean +/- k std"""
        x = self._m(x); m = x.mean(axis=1); s = x.std(axis=1)
        return x.clip(lower=m - k * s, upper=m + k * s, axis=0)

    def cs_neutralize_sector(self, x):
        """subtract the day's sector mean (sector labels are current GICS; names without a label are demeaned vs the whole universe)"""
        x = self._m(x)
        sec = self._sector.reindex(x.columns)
        out = x.copy()
        for s in sec.dropna().unique():
            cols = sec.index[sec == s]
            sub = x[cols]
            out[cols] = sub.sub(sub.mean(axis=1), axis=0)
        unk = sec.index[sec.isna()]                              # no sector label (PIT universe): demean vs the whole universe, never a group of their own
        if len(unk):
            out[unk] = x[unk].sub(x.mean(axis=1), axis=0)
        return out

    def cs_residual(self, y, x):
        """per-day cross-sectional OLS residual of y on x (e.g. neutralize a signal to log dollar volume)"""
        y = self._m(y); x = self._m(x)
        xm = x.sub(x.mean(axis=1), axis=0); ym = y.sub(y.mean(axis=1), axis=0)
        beta = (xm * ym).sum(axis=1) / (xm ** 2).sum(axis=1)
        return _clean(ym.sub(xm.mul(beta, axis=0)))

    # ---- element-wise helpers ----
    def sign(self, x): return np.sign(x)
    def log(self, x): return np.log(x.where(x > 0))
    def sqrt(self, x): return np.sqrt(x.where(x >= 0))
    def abs(self, x): return x.abs()
    def safe_div(self, a, b): return _clean(a / b)
    def clip(self, x, lo, hi): return x.clip(lower=lo, upper=hi)
    def fill(self, x, v=0.0): return x.fillna(v)


def ops_documentation() -> str:
    lines = []
    for name in sorted(n for n in dir(Ops) if not n.startswith("_")):
        fn = getattr(Ops, name)
        doc = (fn.__doc__ or "").strip().split("\n")[0]
        import inspect
        sig = str(inspect.signature(fn)).replace("(self, ", "(").replace("(self)", "()")
        lines.append(f"ops.{name}{sig}" + (f"  # {doc}" if doc else ""))
    return "\n".join(lines)


OPS_NAMES = [n for n in dir(Ops) if not n.startswith("_")]
