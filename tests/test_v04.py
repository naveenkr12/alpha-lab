"""Protocol v0.4 (dev): optional smoothed book and optional net P&L t-stat gate. Both are OFF in v0.1-v0.3 (their numbers must not change)."""
import copy
import numpy as np, pandas as pd
from alpha_lab.config import load_config, ROOT
from alpha_lab.backtest import evaluate
from alpha_lab.orchestrator import check_gates_dev, check_gates_val
from test_backtest import synth_market

V04 = ROOT / "config" / "protocol_v04.yaml"


def test_v04_config_is_v03_plus_two_planned_changes():
    a, b = load_config(ROOT / "config" / "protocol_v03.yaml"), load_config(V04)
    assert b["protocol_version"] == "0.4" and b["portfolio"]["smoothing_halflife_days"] == 3
    assert b["gates"]["dev"]["min_net_pnl_tstat"] == 1.64 and b["gates"]["validation"]["min_net_pnl_tstat"] == 1.28
    for k in ("min_ic_tstat_nw", "min_net_sharpe", "max_mean_daily_turnover", "max_complexity_nodes", "min_coverage"):
        assert a["gates"]["dev"][k] == b["gates"]["dev"][k]
    assert a["gates"]["validation"]["min_ic_tstat_nw"] == b["gates"]["validation"]["min_ic_tstat_nw"]
    assert a["splits"] == b["splits"] and a["costs"] == b["costs"] and a["scope"]["horizon_days"] == b["scope"]["horizon_days"]


def test_older_protocols_have_no_smoothing_or_pnl_gate():
    for f in ("config.yaml", "protocol_v02.yaml", "protocol_v03.yaml"):
        c = load_config(ROOT / "config" / f)
        assert not c["portfolio"].get("smoothing_halflife_days")
        assert "min_net_pnl_tstat" not in c["gates"]["dev"] and "min_net_pnl_tstat" not in c["gates"]["validation"]


def test_smoothing_off_is_unchanged_and_on_cuts_turnover_not_ic():
    mkt, z, _ = synth_market(a=0.01, T=700, N=80)
    base = evaluate(mkt, z, "dev")["metrics"]
    mkt.cfg = copy.deepcopy(mkt.cfg); mkt.cfg["portfolio"]["smoothing_halflife_days"] = None
    off = evaluate(mkt, z, "dev")["metrics"]
    assert off["net_sharpe"] == base["net_sharpe"] and off["mean_daily_turnover"] == base["mean_daily_turnover"]
    mkt.cfg["portfolio"]["smoothing_halflife_days"] = 3
    on = evaluate(mkt, z, "dev")["metrics"]
    assert on["mean_daily_turnover"] < 0.6 * base["mean_daily_turnover"]
    assert on["ic_tstat_nw"] == base["ic_tstat_nw"]                    # the gate's IC is computed on the raw score, smoothing only changes the traded book


def test_net_pnl_tstat_reported_in_fast_and_full_modes():
    mkt, z, _ = synth_market(a=0.02, T=700, N=80)
    f, full = evaluate(mkt, z, "dev", fast=True)["metrics"], evaluate(mkt, z, "dev")["metrics"]
    assert np.isfinite(f["net_pnl_tstat"]) and f["net_pnl_tstat"] == full["net_pnl_tstat"]


def _m(**kw):
    m = dict(coverage=0.95, ic_mean=0.01, ic_tstat_nw=3.0, net_sharpe=0.8, mean_daily_turnover=0.1, net_pnl_tstat=2.0)
    m.update(kw); return m


def test_pnl_gate_only_binds_when_configured():
    g = {"min_coverage": 0.8, "min_mean_ic": 0.0, "min_ic_tstat_nw": 2.33, "min_net_sharpe": 0.0, "max_mean_daily_turnover": 1.5, "max_complexity_nodes": 150}
    weak = _m(net_pnl_tstat=0.5)
    assert check_gates_dev(weak, None, g)["passed"]                                          # v0.1-v0.3 behaviour: no such gate
    g2 = dict(g, min_net_pnl_tstat=1.64)
    r = check_gates_dev(weak, None, g2)
    assert not r["passed"] and r["failed"] == ["net_pnl_tstat"] and check_gates_dev(_m(), None, g2)["passed"]
    assert not check_gates_dev(_m(net_pnl_tstat=float("nan")), None, g2)["passed"]
    gv = {"min_mean_ic": 0.0, "min_ic_tstat_nw": 1.64, "min_net_sharpe": 0.0}
    vm = _m(ic_tstat_nw=2.0, net_pnl_tstat=1.0)
    assert check_gates_val(vm, gv)["passed"] and check_gates_val(vm, dict(gv, min_net_pnl_tstat=1.28))["failed"] == ["net_pnl_tstat"]
    assert check_gates_val({k: v for k, v in vm.items() if k != "net_pnl_tstat"}, gv)["passed"]   # old stored metrics without the key still work
