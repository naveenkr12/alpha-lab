"""Point-in-time (PIT) index membership: who was in the S&P 500 on each past trading day (revision #18).

WHY: the v0.1-v0.4 universe was TODAY's S&P 500 constituents -> survivorship bias (names that were removed, acquired, or
went bankrupt are absent, and today's members are by construction the past winners). Here the research universe on day t
is restricted to the names that were index members ON day t, and prices for removed names are downloaded where Yahoo
still has them.

SOURCE of membership: the community dataset github.com/fja05680/sp500 ("S&P 500 Historical Components & Changes (Updated)"),
one row per change date with the full constituent list effective from that date (1996 -> 2026-08). It is a free third-party
reconstruction, not an official S&P file; it is cached locally so runs are reproducible.

HONEST LIMITS (also written to the coverage report):
  * Yahoo lacks prices for many delisted/acquired names -> bias is REDUCED, not removed. `coverage_report` measures how much.
  * A ticker can be reused by a different company; we cannot detect that cheaply (flagged only by overlap checks).
  * Sector labels exist only for today's members (current GICS). Removed names have NaN sector and are demeaned against the
    whole universe (see features.Ops.cs_neutralize_sector) -- never grouped as "unknown", which would reveal who gets removed.
  * Snapshots end at the last row of the file; later dates reuse the last snapshot (flagged in the report).
"""
from __future__ import annotations
import json, os, time, urllib.request
from pathlib import Path
import numpy as np
import pandas as pd

from .config import cache_dir

SNAP_URL = ("https://raw.githubusercontent.com/fja05680/sp500/master/"
            "S%26P%20500%20Historical%20Components%20%26%20Changes%20%28Updated%29.csv")
UA = {"User-Agent": "Mozilla/5.0 (alpha_lab research prototype)"}
SNAP_FILE = "pit_sp500_snapshots.csv"
PIT_FIELDS = ["Open", "High", "Low", "Close", "Adj Close", "Volume"]


# Pure ticker renames of the SAME company where Yahoo serves the full history under the NEW symbol. Applied only if the new
# symbol's prices cover >= 95% of the old ticker's member days (so e.g. DISCA->WBD or CBS->PSKY, whose Yahoo history starts in 2026, are
# rejected automatically). Deliberately short and conservative: a wrong alias would put another company's prices into the panel.
ALIASES = {"ANTM": "ELV", "ABC": "COR", "BK": "BNY", "CTL": "LUMN", "FLT": "CPAY", "JEC": "J", "KORS": "CPRI", "PKI": "RVTY",
           "UTX": "RTX", "WLTW": "WTW", "SYMC": "GEN", "MMC": "MRSH", "FI": "FISV"}


def to_yahoo(sym: str) -> str:
    return str(sym).strip().replace(".", "-")


def load_snapshots(path: str | Path) -> pd.DataFrame:
    """DataFrame indexed by snapshot date with column 'members' (frozenset of Yahoo symbols), sorted, unique dates."""
    df = pd.read_csv(path)
    df["date"] = pd.to_datetime(df["date"])
    df["members"] = df["tickers"].astype(str).map(lambda s: frozenset(to_yahoo(x) for x in s.split(",") if x.strip()))
    df = df.drop_duplicates("date", keep="last").sort_values("date").set_index("date")
    return df[["members"]]


def fetch_snapshots(cfg: dict, force: bool = False) -> pd.DataFrame:
    p = cache_dir(cfg) / SNAP_FILE
    if force or not p.exists():
        req = urllib.request.Request(SNAP_URL, headers=UA)
        p.write_bytes(urllib.request.urlopen(req, timeout=60).read())
    return load_snapshots(p)


def membership_matrix(snaps: pd.DataFrame, dates: pd.DatetimeIndex, columns=None) -> pd.DataFrame:
    """bool [date x ticker]: True if the ticker was a member on that trading day. Uses the latest snapshot dated <= the day
    (a snapshot dated on a weekend applies from the next trading day). No snapshot yet -> all False. Past the last snapshot
    the last one is reused."""
    dates = pd.DatetimeIndex(dates)
    pos = np.searchsorted(snaps.index.values, dates.values, side="right") - 1
    used = sorted({int(k) for k in pos if k >= 0})
    cols = list(columns) if columns is not None else sorted(set().union(*[snaps["members"].iloc[k] for k in used]) if used else [])
    cidx = {c: i for i, c in enumerate(cols)}
    out = np.zeros((len(dates), len(cols)), dtype=bool)
    vec = {}
    for r, k in enumerate(pos):
        if k < 0:
            continue
        k = int(k)
        if k not in vec:
            v = np.zeros(len(cols), dtype=bool)
            for s in snaps["members"].iloc[k]:
                j = cidx.get(s)
                if j is not None:
                    v[j] = True
            vec[k] = v
        out[r] = vec[k]
    return pd.DataFrame(out, index=dates, columns=cols)


def needed_tickers(snaps: pd.DataFrame, start, end) -> list[str]:
    """Every ticker that is a member on at least one day in [start, end]."""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    k0 = max(int(np.searchsorted(snaps.index.values, start.to_datetime64(), side="right")) - 1, 0)
    k1 = int(np.searchsorted(snaps.index.values, end.to_datetime64(), side="right"))
    return sorted(set().union(*[snaps["members"].iloc[k] for k in range(k0, max(k1, k0 + 1))]))


# ---------------------------------------------------------------- price download for names missing from the base raw panels
def _paths(cd: Path):
    return cd / "chunks_pit", cd / "pit_download_state.json", cd / "pit_download_report.json"


def _end_date(cfg: dict) -> str:
    return cfg["data"]["end"] or (pd.Timestamp.today().normalize() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")


def missing_tickers(cfg: dict) -> list[str]:
    cd = cache_dir(cfg)
    snaps = fetch_snapshots(cfg)
    need = needed_tickers(snaps, cfg["data"]["start"], _end_date(cfg))
    base = set(pd.read_parquet(cd / "raw_Close.parquet").columns)
    return [t for t in need if t not in base]


def download_missing(cfg: dict, chunk: int = 25, max_seconds: float | None = None, limit: int | None = None) -> dict:
    """Resumable. Downloads Yahoo history for PIT members that are NOT in the base raw panels. State is kept in
    data/cache/pit_download_state.json; re-run until status == 'complete'. Writes rawpit_<field>.parquet when complete."""
    from .data import _download_chunk
    cd = cache_dir(cfg)
    chd, state_p, rep_p = _paths(cd)
    chd.mkdir(exist_ok=True)
    state = json.load(open(state_p)) if state_p.exists() else {"missing": None, "unavailable": []}
    if state["missing"] is None:                      # freeze the list on first run so chunk numbering is stable
        state["missing"] = missing_tickers(cfg)
    miss = state["missing"][: limit or None]
    start, end = cfg["data"]["start"], _end_date(cfg)
    t0 = time.time()
    n_chunks = (len(miss) + chunk - 1) // chunk
    for ci in range(n_chunks):
        fp = chd / f"chunk_{ci:03d}.parquet"
        if fp.exists():
            continue
        if max_seconds and time.time() - t0 > max_seconds:
            break
        sub = miss[ci * chunk:(ci + 1) * chunk]
        try:
            df = _download_chunk(sub, start, end, tries=2)
            if not isinstance(df.columns, pd.MultiIndex):
                df.columns = pd.MultiIndex.from_product([df.columns, sub[:1]])
        except Exception as e:  # noqa  whole chunk empty/failed: probe tickers one by one, give up quickly
            print(f"chunk {ci} bulk failed ({str(e)[:60]}); probing singly", flush=True)
            parts = []
            for t in sub:
                try:
                    d1 = _download_chunk([t], start, end, tries=1)
                    if not isinstance(d1.columns, pd.MultiIndex):
                        d1.columns = pd.MultiIndex.from_product([d1.columns, [t]])
                    parts.append(d1)
                except Exception:  # noqa
                    pass
            df = pd.concat(parts, axis=1) if parts else pd.DataFrame(columns=pd.MultiIndex.from_product([PIT_FIELDS, sub[:1]]))
        df.to_parquet(fp)
        print(f"pit chunk {ci + 1}/{n_chunks} ok", flush=True)
        time.sleep(0.5)
    done = sorted(chd.glob("chunk_*.parquet"))
    status = "complete" if len(done) == n_chunks else "partial"
    rep = {"status": status, "chunks_done": len(done), "chunks_total": n_chunks, "n_missing_tickers": len(miss),
           "start": start, "end": end}
    if status == "complete":
        rep.update(_finalize(cfg, miss, done))
        state["unavailable"] = rep["unavailable"]
    json.dump(state, open(state_p, "w"))
    json.dump(rep, open(rep_p, "w"), indent=2)
    return rep


def _finalize(cfg: dict, miss: list[str], chunk_files: list) -> dict:
    """Merge the downloaded chunks into rawpit_<field>.parquet (only tickers with a usable Close), then add alias columns."""
    cd = cache_dir(cfg)
    frames = [pd.read_parquet(p) for p in chunk_files]
    panels = {}
    for f in PIT_FIELDS:
        parts = [fr[f] for fr in frames if len(fr.columns) and f in fr.columns.get_level_values(0)]
        if not parts:
            continue
        panel = pd.concat(parts, axis=1)
        panel = panel.loc[:, ~panel.columns.duplicated()].sort_index()
        panel.index = pd.to_datetime(panel.index).tz_localize(None)
        panels[f] = panel
    ok = set(panels["Close"].columns[panels["Close"].notna().any()]) if "Close" in panels else set()
    panels = {f: x[[c for c in x.columns if c in ok]] for f, x in panels.items()}
    # ---- aliases: copy the new symbol's series to the old ticker's column when it covers the old ticker's member days
    snaps = fetch_snapshots(cfg)
    base = {f: pd.read_parquet(cd / f"raw_{f.replace(' ', '_')}.parquet") for f in PIT_FIELDS}
    dates = base["Close"].index[base["Close"].index >= pd.Timestamp(cfg["data"]["start"])]
    mem = membership_matrix(snaps, dates, columns=sorted(set(ALIASES) & set(miss)))
    aliased, rejected = {}, {}
    for old, new in ALIASES.items():
        if old not in mem.columns or old in ok:
            continue
        src = {f: (panels[f][new] if f in panels and new in panels[f].columns else (base[f][new] if new in base[f].columns else None)) for f in PIT_FIELDS}
        if any(v is None for v in src.values()):
            rejected[old] = f"{new}: no prices"; continue
        md = mem.index[mem[old]]
        cov = float(src["Close"].reindex(md).notna().mean()) if len(md) else 0.0
        if cov < 0.95:
            rejected[old] = f"{new}: covers only {cov:.0%} of member days"; continue
        for f in PIT_FIELDS:
            s_ = src[f].copy(); s_.name = old
            panels[f] = pd.concat([panels.get(f, pd.DataFrame(index=s_.index)), s_], axis=1)
        aliased[old] = new
        ok.add(old)
    for f, x in panels.items():
        x.to_parquet(cd / f"rawpit_{f.replace(' ', '_')}.parquet")
    unavailable = sorted(set(miss) - ok)
    return {"n_downloaded_ok": len(ok) - len(aliased), "n_aliased": len(aliased), "aliased": aliased, "alias_rejected": rejected,
            "n_unavailable": len(unavailable), "unavailable": unavailable}


# ---------------------------------------------------------------- how much survivorship bias is left?
def coverage_report(cfg: dict, panels: dict | None = None) -> dict:
    """Per year: average number of index members per day, how many of them have prices, and how much of the research
    universe consists of names that are NOT in today's index (zero under v0.1-v0.4 by construction)."""
    from .data import fetch_sp500_list
    cd = cache_dir(cfg)
    snaps = fetch_snapshots(cfg)
    from .data import panel_prefix
    rd = lambda n: pd.read_parquet(cd / f"{panel_prefix(cfg)}{n}.parquet")
    close, uni, openp = (panels["close"], panels["universe"], panels["open"]) if panels else (rd("close"), rd("universe"), rd("open"))
    dates = close.index[close.index >= pd.Timestamp(cfg["data"]["start"])]
    # members over ALL snapshot tickers (not only those with prices) -> shows what is missing
    mem_all = membership_matrix(snaps, dates)
    has_px = (close.reindex(dates).notna() & openp.reindex(dates).notna())
    has_px = has_px.reindex(columns=mem_all.columns, fill_value=False)
    today = set(fetch_sp500_list(cfg)["yahoo_symbol"])
    gone_cols = [c for c in mem_all.columns if c not in today]
    rows = {}
    for y in sorted(set(dates.year)):
        m = mem_all[dates.year == y]; h = has_px[dates.year == y]
        n_mem = float(m.sum(axis=1).mean()); n_px = float((m & h).sum(axis=1).mean())
        u = uni.reindex(dates)[dates.year == y]
        gone_in_u = float(u[[c for c in u.columns if c in set(gone_cols)]].sum().sum() / max(u.sum().sum(), 1))
        mg = m[gone_cols]; hg = h[gone_cols]
        n_gone = float(mg.sum(axis=1).mean()); n_gone_px = float((mg & hg).sum(axis=1).mean())
        rows[int(y)] = {"members_per_day": round(n_mem, 1), "members_with_prices_per_day": round(n_px, 1),
                        "price_coverage": round(n_px / n_mem, 3) if n_mem else None,
                        "later_removed_members_per_day": round(n_gone, 1),
                        "later_removed_with_prices_per_day": round(n_gone_px, 1),
                        "share_of_research_universe_not_in_today_index": round(gone_in_u, 4)}
    rep = {"last_snapshot_date": str(snaps.index.max().date()), "n_snapshots": int(len(snaps)),
           "tickers_ever_member_in_window": int(mem_all.any().sum()),
           "tickers_ever_member_with_prices": int((mem_all & has_px).any().sum()),
           "by_year": rows,
           "note": ("price_coverage < 1 means some past members are still missing (Yahoo lacks delisted names): residual survivorship bias. "
                    "later_removed_* counts members on that day that are not in today's index.")}
    json.dump(rep, open(cd / "pit_coverage_report.json", "w"), indent=2)
    return rep
