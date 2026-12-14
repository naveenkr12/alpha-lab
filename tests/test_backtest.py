import numpy as np, pandas as pd, pytest
from alpha_lab.config import load_config
from alpha_lab.backtest import Market, compute_labels, evaluate, rank_weights
from alpha_lab.stats import deflated_sharpe_ratio, newey_west_tstat
from alpha_lab.vet import vet_code


def synth_market(a=0.02, T=900, N=120, seed=0):
    rng = np.random.default_rng(seed)
    cfg = load_config()
    cfg["splits"] = {"dev": ["2010-01-01", "2012-12-31"], "validation": ["2013-01-01", "2013-06-30"],
                     "holdout": ["2013-07-01", "2099-01-01"], "purge_days": 2}
    idx = pd.bdate_range("2010-01-01", periods=T)
    cols = [f"S{i}" for i in range(N)]
    z = pd.DataFrame(rng.standard_normal((T, N)), idx, cols)
    r = a * z + 0.02 * pd.DataFrame(rng.standard_normal((T, N)), idx, cols)       # r[t] = label for signal date t
    op = pd.DataFrame(100.0, idx, cols)
    for t in range(T - 2):
        op.iloc[t + 2] = op.iloc[t + 1] * (1 + r.iloc[t])
    op.iloc[T - 1] = op.iloc[T - 1]
    m = Market.__new__(Market)
    m.cfg = cfg
    m.panels = {"open": op, "close": op, "universe": pd.DataFrame(True, idx, cols),
                "dollar_volume": pd.DataFrame(1e7, idx, cols), "sector": pd.Series(["A", "B"] * (N // 2), cols)}
    m.labels = compute_labels(m.panels, "open_to_open")
    m.universe, m.index = m.panels["universe"], idx
    return m, z, r


def test_label_alignment():
    m, z, r = synth_market()
    lab = m.labels
    np.testing.assert_allclose(lab.iloc[:-3].values, r.iloc[:-3].values, rtol=1e-9, atol=1e-12)    # label[t] == r[t]
    assert lab.iloc[-1].isna().all() and lab.iloc[-2].isna().all()


def test_planted_signal_recovered():
    m, z, r = synth_market(a=0.02)
    res = evaluate(m, z, "dev")["metrics"]
    assert res["ic_mean"] > 0.3 and res["ic_tstat_nw"] > 10 and res["gross_sharpe"] > 5
    assert res["bucket_monotonicity"] > 0.9


def test_shuffled_signal_is_null():
    m, z, r = synth_market(a=0.02, seed=1)
    rng = np.random.default_rng(5)
    zs = pd.DataFrame(rng.standard_normal(z.shape), z.index, z.columns)             # independent of labels
    res = evaluate(m, zs, "dev")["metrics"]
    assert abs(res["ic_tstat_nw"]) < 3.5 and abs(res["gross_sharpe"]) < 1.5


def test_wrong_sign_is_negative():
    m, z, r = synth_market()
    assert evaluate(m, -z, "dev")["metrics"]["ic_mean"] < -0.3


def test_future_label_leak_would_be_detected_by_inflated_ic():
    # sanity: a signal equal to the label itself must have IC ~ 1 (this is what leakage looks like)
    m, z, r = synth_market()
    assert evaluate(m, m.labels, "dev")["metrics"]["ic_mean"] > 0.99


def test_turnover_and_cost_arithmetic():
    m, z, r = synth_market()
    const = pd.DataFrame(np.tile(np.arange(120.0), (len(z), 1)), z.index, z.columns)
    res = evaluate(m, const, "dev")["metrics"]
    assert res["mean_daily_turnover"] < 1e-9
    alt = const.copy()
    alt.iloc[::2] = -alt.iloc[::2]                                                  # flips book every day
    res2 = evaluate(m, alt, "dev")["metrics"]
    assert abs(res2["mean_daily_turnover"] - 2.0) < 0.05
    # net = gross - bps/1e4 * turnover, daily
    ev = evaluate(m, alt, "dev")["series"]
    diff = (ev["gross"] - ev["net"]) / ev["turnover"]
    np.testing.assert_allclose(diff.dropna().values, m.cfg["costs"]["one_way_bps"] / 1e4, rtol=1e-9)


def test_weights_dollar_neutral_gross_one():
    m, z, r = synth_market()
    w = rank_weights(z, 50)
    np.testing.assert_allclose(w.sum(axis=1).values, 0, atol=1e-12)
    np.testing.assert_allclose(w.abs().sum(axis=1).values, 1, atol=1e-12)


def test_dsr_penalizes_more_trials():
    x = np.random.default_rng(0).normal(0.0006, 0.01, 750)
    d1 = deflated_sharpe_ratio(x, 1, 0.0)["dsr"]
    d50 = deflated_sharpe_ratio(x, 50, 1e-5)["dsr"]
    d500 = deflated_sharpe_ratio(x, 500, 1e-5)["dsr"]
    assert d1 > d50 > d500


def test_newey_west_wider_for_autocorrelated():
    rng = np.random.default_rng(0)
    e = rng.standard_normal(3000); x = np.zeros(3000)
    for t in range(1, 3000): x[t] = 0.7 * x[t - 1] + e[t]
    assert newey_west_tstat(x, 10)["se"] > newey_west_tstat(x, 0)["se"] * 1.5


@pytest.mark.parametrize("code,ok", [
    ("def compute_signal(f, ops):\n    return ops.cs_rank(-ops.ret(f.close, 5))\n", True),
    ("def compute_signal(f, ops):\n    return f.close.shift(-1) / f.close\n", False),
    ("def compute_signal(f, ops):\n    return f.ret_1d / f.ret_1d.std()\n", False),
    ("def compute_signal(f, ops):\n    return ops.cs_rank(f.ret_1d.rank())\n", False),
    ("def compute_signal(f, ops):\n    return f.ret_1d.rolling(5, center=True).mean()\n", False),
    ("def compute_signal(f, ops):\n    return ops.delay(f.close, -3)\n", False),
    ("import os\ndef compute_signal(f, ops):\n    return f.close\n", False),
    ("def compute_signal(f, ops):\n    return f.close['AAPL']\n", False),
    ("def compute_signal(f, ops):\n    return f.fundamentals\n", False),
    ("def compute_signal(f, ops):\n    return ops.cs_rank(f.ret_1d.rolling(10).mean())\n", True),
    ("def compute_signal(f, ops):\n    x = f.ret_1d.__class__\n    return f.close\n", False),
])
def test_vet(code, ok):
    assert vet_code(code).ok is ok

