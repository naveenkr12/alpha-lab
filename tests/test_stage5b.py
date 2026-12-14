"""Stage 5b (protocol v0.3): public market / macro / ETF data. Point-in-time lags, lazy features, vetting, prompts, memory, causality."""
import json, hashlib, time
import numpy as np, pandas as pd, pytest
from alpha_lab.config import load_config, cache_dir, ROOT
from alpha_lab import extdata as E, prompts as P, crossmemory as X

V03 = ROOT / "config" / "protocol_v03.yaml"
HAVE_EXT = (cache_dir(load_config()) / "ext_series.parquet").exists()


def _synthetic(tmp_path):
    cal = pd.bdate_range("2020-01-01", periods=12)
    cd = tmp_path / "cache"; (cd / "ext").mkdir(parents=True)
    pd.DataFrame({"A": 1.0}, index=cal).to_parquet(cd / "panel_close.parquet")
    fred = pd.Series([10.0, 11.0, 12.0], index=pd.to_datetime([cal[0], cal[1], cal[3]]), name="VIXCLS")   # gap on cal[2]
    fred.to_csv(cd / "ext" / "fred_VIXCLS.csv")
    px = pd.DataFrame({"SPY": np.linspace(100, 111, 12)}, index=cal)
    px.to_parquet(cd / "ext" / "yahoo_adjclose.parquet")
    cfg = load_config(); cfg["data"]["cache_dir"] = str(cd)
    return cfg, cal, px


def test_point_in_time_lags(tmp_path):
    cfg, cal, px = _synthetic(tmp_path)
    out = E.build(cfg)
    v = out["mkt_vix"]
    assert np.isnan(v.iloc[0]) and v.iloc[1] == 10.0 and v.iloc[2] == 11.0      # value of day d usable at the close of d+1
    assert v.iloc[3] == 11.0 and v.iloc[4] == 12.0                             # gap forward-filled, still lagged
    r = out["etf_spy_ret"]
    assert np.isnan(r.iloc[0]) and r.iloc[1] == pytest.approx(px["SPY"].iloc[1] / px["SPY"].iloc[0] - 1)   # ETF return: same day, like stocks


def test_dictionary_vetting_and_prompts():
    from alpha_lab.vet import vet_code
    names = E.ext_names()
    assert {"mkt_vix", "curve_10y2y", "credit_baa10y", "etf_spy_ret", "sector_etf_ret", "mkt_ret_1d"} <= set(names)
    ok = vet_code("def compute_signal(f, ops):\n    return ops.cs_rank(ops.ts_corr(f.ret_1d, ops.delta(f.mkt_vix, 1), 60))\n")
    assert not ok.errors
    a = load_config()
    assert hashlib.md5(P.hypothesis_system(a).encode()).hexdigest() == "e1ae0f0241d75b0eeea76bff0c4a1e0c"   # v0.1 unchanged
    b = load_config(ROOT / "config" / "protocol_v02.yaml")
    assert "MARKET-WIDE" not in P.feature_text(b) and "f.mkt_vix" not in P.hypothesis_system(b)          # v0.2 unchanged
    c = load_config(V03)
    assert "MARKET-WIDE" in P.feature_text(c) and "f.mkt_vix" in P.hypothesis_system(c) and "ETF returns" in P.scope_text(c)


def test_v03_config():
    b, c = load_config(ROOT / "config" / "protocol_v02.yaml"), load_config(V03)
    assert c["protocol_version"] == "0.3" and c["data"]["extended"] is True and c["memory"]["same_as"] == ["0.2"]
    assert c["gates"] == b["gates"] and c["scope"] == b["scope"] and c["splits"] == b["splits"] and c["costs"] == b["costs"]


def test_memory_treats_listed_protocols_as_same(tmp_path):
    r = tmp_path / "runs"
    for name, pv in [("old1", "0.1"), ("v2", "0.2")]:
        d = r / name; (d / "records").mkdir(parents=True)
        (d / "manifest.json").write_text(json.dumps({"created_utc": "2026-10-0" + pv[-1], "llm": "openai", "protocol_version": pv, "flags": {}}))
        (d / "records" / "C001.json").write_text(json.dumps({"id": "C001", "status": "rejected_dev", "diagnosis": "no_signal", "thesis": {"name": "Idea " + name},
                                                             "dev": {"metrics": {"ic_mean": 0.001 * len(name), "ic_tstat_nw": 0.5, "net_sharpe": -1, "gross_sharpe": 0.1, "mean_daily_turnover": 0.2}}}))
    assert [e["run"] for e in X.collect(r, "x", ["0.3", "0.2"])] == ["v2"]
    assert [e["run"] for e in X.collect(r, "x", ["0.3", "0.2"], match="other")] == ["old1"]


@pytest.mark.skipif(not HAVE_EXT, reason="ext data not fetched")
def test_features_on_real_data_and_causality(tmp_path):
    from alpha_lab import data as D
    from alpha_lab.features import build_feature_panels
    from alpha_lab.sandbox import run_candidate
    c = load_config(V03)
    pan = D.load_panels(c, max_date="2014-12-31")
    f = build_feature_panels(pan)
    base = build_feature_panels(D.load_panels(load_config(), max_date="2014-12-31"))
    for k in base:
        pd.testing.assert_frame_equal(f[k], base[k])                                            # base panels identical
    m = f["mkt_ret_1d"]; u = pan["universe"]
    d = u.index[u.sum(axis=1) > 100][50]
    assert m.loc[d].nunique() == 1 and m.loc[d].iloc[0] == pytest.approx(f["ret_1d"].loc[d][u.loc[d]].mean())
    se = f["sector_etf_ret"]
    assert se.loc["2014"].notna().mean().mean() > 0.95                                          # XLRE/XLC gaps filled with sector means
    code = "def compute_signal(f, ops):\n    return ops.cs_rank(-ops.ts_corr(f.ret_1d, ops.delta(f.mkt_vix, 1), 60))\n"
    rep, sig, vr = run_candidate(c, code, c["splits"]["validation"][1], tmp_path, "vixbeta")
    assert rep["ok"] and rep["causality"]["passed"] and rep["coverage"] > 0.8
