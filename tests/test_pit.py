"""Revision #18: point-in-time membership. Synthetic data only (no network)."""
import sys, pathlib, io
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
from alpha_lab import pit
from alpha_lab.features import Ops


def _snaps(rows):
    df = pd.DataFrame(rows, columns=["date", "tickers"]); p = io.StringIO(); df.to_csv(p, index=False); p.seek(0)
    tmp = pathlib.Path(__file__).parent / "_tmp_snaps.csv"; tmp.write_text(p.getvalue())
    try:
        return pit.load_snapshots(tmp)
    finally:
        tmp.unlink()


def test_membership_no_lookahead_and_weekend_snapshots():
    s = _snaps([("2020-01-01", "AAA,BBB,BRK.B"), ("2020-01-04", "AAA,CCC,BRK.B"), ("2020-01-10", "CCC")])   # 01-04 = Saturday
    dates = pd.bdate_range("2019-12-30", "2020-01-14")
    m = pit.membership_matrix(s, dates)
    assert "BRK-B" in m.columns and "BRK.B" not in m.columns                  # Yahoo symbol form
    assert not m.loc["2019-12-30", "AAA"]                                    # before the first snapshot: nobody is a member
    assert m.loc["2020-01-02", "BBB"] and not m.loc["2020-01-02", "CCC"]     # CCC not yet added (no look-ahead)
    assert not m.loc["2020-01-03", "CCC"]
    assert m.loc["2020-01-06", "CCC"] and not m.loc["2020-01-06", "BBB"]     # Saturday snapshot applies from Monday
    assert m.loc["2020-01-10", "CCC"] and not m.loc["2020-01-10", "AAA"]     # removal effective on its date
    assert m.loc["2020-01-14", "CCC"]                                        # past the last snapshot: last one is reused


def test_needed_tickers_includes_names_removed_inside_window():
    s = _snaps([("2010-01-01", "OLD,KEEP"), ("2013-06-01", "KEEP,NEW"), ("2021-01-01", "KEEP,NEW,LATE")])
    assert set(pit.needed_tickers(s, "2012-01-01", "2020-01-01")) == {"OLD", "KEEP", "NEW"}   # OLD was a member at the window start
    assert "LATE" not in pit.needed_tickers(s, "2012-01-01", "2020-01-01")


def test_unknown_sector_names_are_not_a_group_of_their_own():
    idx = pd.bdate_range("2020-01-01", periods=3)
    x = pd.DataFrame({"A": [1.0, 2, 3], "B": [3.0, 4, 5], "U1": [10.0, 10, 10], "U2": [20.0, 20, 20]}, index=idx)
    uni = pd.DataFrame(True, index=idx, columns=x.columns)
    sector = pd.Series({"A": "tech", "B": "tech", "U1": np.nan, "U2": np.nan})
    out = Ops(uni, sector).cs_neutralize_sector(x)
    assert np.allclose(out["A"] + out["B"], 0)                                # labelled names: demeaned within sector
    m = x.mean(axis=1)
    assert np.allclose(out["U1"], x["U1"] - m) and np.allclose(out["U2"], x["U2"] - m)   # unlabelled: demeaned vs WHOLE universe
    assert not np.allclose(out["U1"] + out["U2"], 0)                          # NOT demeaned as a separate "unknown" group


def test_build_panels_restricts_universe_to_members(tmp_path, monkeypatch):
    from alpha_lab import data as D
    n = 400; idx = pd.bdate_range("2019-01-01", periods=n); cols = ["AAA", "BBB", "CCC"]
    rng = np.random.default_rng(0)
    close = pd.DataFrame(50 * np.exp(np.cumsum(rng.normal(0, 0.01, (n, 3)), axis=0)), index=idx, columns=cols)
    vol = pd.DataFrame(1e6, index=idx, columns=cols)
    for f, df in {"Open": close, "High": close, "Low": close, "Close": close, "Adj_Close": close, "Volume": vol}.items():
        df.to_parquet(tmp_path / f"raw_{f}.parquet")
    snap = tmp_path / pit.SNAP_FILE
    snap.write_text("date,tickers\n2019-01-01,\"AAA,BBB\"\n2020-03-02,\"BBB,CCC\"\n")           # CCC joins, AAA leaves on 2020-03-02
    cfg = {"data": {"cache_dir": str(tmp_path), "start": "2019-01-01", "end": None},
           "scope": {"universe": {"membership": "pit_sp500", "size": 3, "lookback_days": 20, "min_history_days": 30, "min_price": 5.0}}}
    pan = D.build_panels(cfg)
    assert (tmp_path / "panel_pit_universe.parquet").exists() and not (tmp_path / "panel_universe.parquet").exists()   # PIT panels never overwrite the old ones
    u = pan["universe"]
    assert not u.loc[:"2020-03-01", "CCC"].any() and u.loc["2020-03-03":, "CCC"].all()          # no pre-membership trading
    assert u.loc[:"2020-03-01", "AAA"].iloc[40:].all() and not u.loc["2020-03-03":, "AAA"].any()
    cfg["scope"]["universe"].pop("membership")                                                   # old behaviour unchanged
    assert D.build_panels(cfg)["universe"].loc["2019-06-01":, ["AAA", "BBB", "CCC"]].all().all()
    assert (tmp_path / "panel_universe.parquet").exists()
