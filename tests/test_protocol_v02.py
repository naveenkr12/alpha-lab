"""Stage 4 (protocol v0.2, 5-day horizon): v0.1 is byte-identical; v0.2 labels, overlapping book, placebo, prompts and memory."""
import hashlib, json, pathlib, time
import numpy as np, pandas as pd, pytest
from alpha_lab.config import load_config, cache_dir, ROOT
from alpha_lab import prompts as P, crossmemory as X
from alpha_lab.backtest import compute_labels

V02 = ROOT / "config" / "protocol_v02.yaml"
HAVE_DATA = (cache_dir(load_config()) / "panel_close.parquet").exists()


def test_v02_config_differs_only_where_planned():
    a, b = load_config(), load_config(V02)
    assert (b["protocol_version"], b["scope"]["horizon_days"], b["splits"]["purge_days"], b["stats"]["nw_lag"]) == ("0.2", 5, 10, 10)
    for k in ("universe", "timing"):
        assert {kk: v for kk, v in a["scope"][k].items() if kk != "label"} == {kk: v for kk, v in b["scope"][k].items() if kk != "label"}
    assert a["gates"] == b["gates"] and a["costs"] == b["costs"] and a["splits"]["dev"] == b["splits"]["dev"]
    assert a["splits"]["holdout"] == b["splits"]["holdout"] and a["budgets"] == b["budgets"]


def test_v01_prompts_unchanged_and_v02_prompt_states_contract():
    a = load_config()
    assert hashlib.md5(P.scope_text(a).encode()).hexdigest() == "8625b4e44599d9b38a79454f06cf6e23"
    assert hashlib.md5(P.hypothesis_system(a).encode()).hexdigest() == "e1ae0f0241d75b0eeea76bff0c4a1e0c"
    t = P.scope_text(load_config(V02))
    assert "Horizon: 5 trading days" in t and "open[t+1] -> open[t+6]" in t and "OVERLAPPING" in t


def test_labels():
    idx = pd.date_range("2020-01-01", periods=12)
    o = pd.DataFrame({"A": np.arange(1, 13, dtype=float)}, index=idx)
    p = {"open": o, "close": o}
    l1, l5 = compute_labels(p, "open_to_open"), compute_labels(p, "open_to_open", 5)
    assert l1["A"].iloc[0] == 3 / 2 - 1 and l5["A"].iloc[0] == 7 / 2 - 1 and np.isnan(l5["A"].iloc[6])
    with pytest.raises(ValueError):
        compute_labels(p, "open_to_close", 5)


def test_other_protocol_memory_section(tmp_path):
    r = tmp_path / "runs"
    for name, proto, ideas in [("old", "0.1", [("Slow Liquidity Fragility", 1.8, 0.8, -1.1, "cost_kill"), ("Fast Noise", -0.3, -0.2, -2.0, "no_signal")])]:
        d = r / name; (d / "records").mkdir(parents=True)
        (d / "manifest.json").write_text(json.dumps({"created_utc": "2026-10-01", "llm": "openai", "protocol_version": proto, "flags": {}}))
        for i, (nm, t, gs, ns, dg) in enumerate(ideas, 1):
            (d / "records" / ("C%03d.json" % i)).write_text(json.dumps({"id": "C%03d" % i, "status": "rejected_dev", "diagnosis": dg,
                "thesis": {"name": nm}, "dev": {"metrics": {"ic_mean": 0.001 * i, "ic_tstat_nw": t, "gross_sharpe": gs, "net_sharpe": ns, "mean_daily_turnover": 0.3}}}))
    assert X.build_block(r, "new", "0.2") == ("", [])                                      # default: other protocols invisible
    text, runs = X.build_block(r, "new", "0.2", style="rich", include_other=True)
    assert runs == ["old"] and "EARLIER PROTOCOL (v0.1" in text and "protocol v0.2" in text
    assert "Slow Liquidity Fragility (old:C001) dev t=+1.8" in text and "names only): Fast Noise" in text
    assert X.collect(r, "new", "0.2") == []                                                # novelty index stays same-protocol only


@pytest.mark.skipif(not HAVE_DATA, reason="no cached data")
def test_v01_numbers_identical_and_v02_turnover_lower(tmp_path):
    from alpha_lab.backtest import Market, evaluate
    from alpha_lab.sandbox import run_candidate
    rec = json.loads((ROOT / "runs" / "fb_1" / "records" / "C002.json").read_text()) if (ROOT / "runs" / "fb_1").exists() else None
    if rec is None:
        pytest.skip("fb_1 run not present")
    code = rec["attempts"][-1]["code"]
    a = load_config()
    _, sig, _ = run_candidate(a, code, a["splits"]["validation"][1], tmp_path, "v01")
    m1 = evaluate(Market(a, a["splits"]["validation"][1]), sig, "dev")["metrics"]
    for k in ("ic_mean", "ic_tstat_nw", "gross_sharpe", "net_sharpe", "mean_daily_turnover", "coverage"):
        assert m1[k] == pytest.approx(rec["dev"]["metrics"][k], abs=1e-12), k                 # v0.1 unchanged by the v0.2 code
    b = load_config(V02)
    m5 = evaluate(Market(b, b["splits"]["validation"][1]), sig, "dev")["metrics"]
    assert m5["mean_daily_turnover"] < 0.5 * m1["mean_daily_turnover"] and m5["n_days"] < m1["n_days"]


@pytest.mark.skipif(not HAVE_DATA, reason="no cached data")
def test_v02_placebo_permutes_both_labels_together():
    from alpha_lab.placebo import NullLabelMarket
    from alpha_lab.backtest import Market
    b = load_config(V02); b["placebo"] = {"permute_labels_seed": 3}
    end = b["splits"]["dev"][1]
    real, null = Market(b, end), NullLabelMarket(b, end)
    d = real.index[300]
    pairs = lambda m: sorted(zip(m.labels.loc[d].round(12), m.labels_1d.loc[d].round(12)), key=str)
    keep = real.labels.loc[d].notna() & real.labels_1d.loc[d].notna()
    assert not null.labels.loc[d][keep].equals(real.labels.loc[d][keep])                  # shuffled
    rp = sorted(zip(real.labels.loc[d][keep].round(12), real.labels_1d.loc[d][keep].round(12)))
    npairs = sorted(zip(null.labels.loc[d][keep].round(12), null.labels_1d.loc[d][keep].round(12)))
    assert rp == npairs                                                                      # (5-day, 1-day) pairs stay together


def test_v02_turns_on_real_code_limit_hint_only_there():
    assert "COMPLEXITY LIMIT" not in P.implement_system(load_config())                       # v0.1 implementer prompt unchanged
    b = load_config(V02)
    assert b["llm"]["simple_code_hint"] is True and "COMPLEXITY LIMIT" in P.implement_system(b)
    assert b["gates"]["dev"]["max_complexity_nodes"] == 200                                   # revision #19: 150 -> 200
    assert "over 200 AST nodes" in P.implement_system(b) and "{N}" not in P.implement_system(b)   # hint reads the real limit
