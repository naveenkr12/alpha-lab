"""Stage 9 (revisions #22-#26, PREVIEW): DSR fix, global trial ledger, factor-neutral IC, planted-alpha power test,
critic shadow backtests, system scorecard. Fast unit tests first; tests on real cached data are marked `slow_data`."""
import json, time, types, pathlib
import numpy as np, pandas as pd, pytest

from alpha_lab.config import load_config, cache_dir, ROOT
from alpha_lab.stats import deflated_sharpe_ratio
from alpha_lab.registry import RunStore
from alpha_lab import trials_global as TG
from alpha_lab import factors as FX
from alpha_lab.orchestrator import check_gates_dev

HAS_DATA = (cache_dir(load_config()) / "panel_close.parquet").exists()
HAS_PIT = (cache_dir(load_config()) / "panel_pit_close.parquet").exists()
slow_data = pytest.mark.skipif(not HAS_DATA, reason="no cached data")


# ------------------------------------------------------------------ (a) DSR fix
def _strategy(sr_daily=0.12, T=1500, seed=0):
    r = np.random.default_rng(seed).normal(sr_daily * 0.01, 0.01, T)
    return r


def test_dsr_gross_basis_fixes_mis_scaling():
    """Regression for EVALUATION_RESULTS #4: cost-killed trials (net daily Sharpe ~ -0.4, about -6 annualised) made the trial
    variance huge, so DSR was ~0 for ANY candidate. With the gross basis a genuinely strong strategy gets a sensible DSR."""
    store = RunStore(load_config(), f"test_dsr_{int(time.time() * 1000)}")
    rng = np.random.default_rng(1)
    for i in range(30):
        killed = i < 20
        store.dev_trial_sharpes.append(float(rng.normal(-0.4 if killed else 0.0, 0.02)))     # net
        store.dev_trial_gross_sharpes.append(float(rng.normal(0.0, 0.025)))                    # gross: noise-like spread
    x = _strategy(0.12)
    old = deflated_sharpe_ratio(x, 31, store.trial_sr_var("net"))["dsr"]
    new = deflated_sharpe_ratio(x, 31, store.trial_sr_var("gross"))["dsr"]
    assert old < 0.01, old                 # the old estimator flags nothing (the bug)
    assert new > 0.9, new                  # a daily Sharpe of 0.12 (~1.9 annualised) over 6 years survives 31 noise-like trials
    noise = deflated_sharpe_ratio(_strategy(0.0, seed=5), 31, store.trial_sr_var("gross"))["dsr"]
    assert noise < 0.5, noise              # a zero-alpha strategy does not


def test_dsr_falls_as_trials_grow():
    x, v = _strategy(0.08), 0.03 ** 2
    d = [deflated_sharpe_ratio(x, n, v)["dsr"] for n in (2, 20, 200, 2000)]
    assert all(a > b for a, b in zip(d, d[1:])), d


def test_trial_sr_var_ignores_nan_and_needs_three():
    store = RunStore(load_config(), f"test_var_{int(time.time() * 1000)}")
    store.dev_trial_gross_sharpes = [0.01, float("nan")]
    assert np.isnan(store.trial_sr_var())
    store.dev_trial_gross_sharpes = [0.01, float("nan"), 0.03, -0.01]
    assert abs(store.trial_sr_var() - np.var([0.01, 0.03, -0.01], ddof=1)) < 1e-15


# ------------------------------------------------------------------ (a) global trial ledger
def _mk_run(base, name, manifest, records):
    d = base / name / "records"; d.mkdir(parents=True)
    (base / name / "manifest.json").write_text(json.dumps(manifest))
    for r in records:
        (d / f"{r['id']}.json").write_text(json.dumps(r))


def _rec(cid, t=1.0, gross=0.5, val=False, shadow=False, passed=False, status="rejected_dev", name=None, corr=None, scorr=None, review=None):
    r = {"id": cid, "status": status, "thesis": {"name": name or f"idea {cid}"}, "parent_id": None}
    if review:
        r["thesis_review"] = {"verdict": review}
    if not shadow:
        r["dev"] = {"metrics": {"ic_tstat_nw": t, "gross_sharpe": gross, "ic_mean": 0.001 * t}}
        r["gates_dev"] = {"passed": passed, "checks": {}}
    else:
        r["status"] = "rejected_thesis"
        r["shadow"] = {"outcome": "backtested", "tokens": 1000, "dev": {"metrics": {"ic_tstat_nw": t, "gross_sharpe": gross}},
                       "gates_dev": {"passed": passed}}
        if scorr is not None:
            r["shadow"]["planted_match"] = {"rank_corr_with_planted": scorr}
    if val:
        r["validation"] = {"gates": {"passed": status == "retained_for_further_research"}}
    if corr is not None:
        r["planted_match"] = {"rank_corr_with_planted": corr}
    return r


def test_global_trials_counts_real_runs_and_excludes_synthetic(tmp_path):
    real = {"protocol_version": "0.5", "llm": "openai", "flags": {}}
    _mk_run(tmp_path, "r1", real, [_rec("C001", gross=0.5, val=True), _rec("C002", shadow=True, gross=-0.2), {"id": "C003", "status": "rejected_thesis"}])
    _mk_run(tmp_path, "r2", {**real, "protocol_version": "0.1"}, [_rec("C001")])
    _mk_run(tmp_path, "m", {**real, "llm": "mock"}, [_rec("C001")])
    _mk_run(tmp_path, "p", {**real, "flags": {"placebo_permute_labels_seed": 1}}, [_rec("C001")])
    _mk_run(tmp_path, "pl", {**real, "flags": {"planted": {"recipe": "abnormal_volume"}}}, [_rec("C001")])
    _mk_run(tmp_path, "test_x", real, [_rec("C001")])
    pr = TG.prior(tmp_path, "nothing", ["0.5"])
    assert pr["runs"] == ["r1"] and pr["n_dev_trials"] == 2                     # dev + shadow of the same protocol
    assert pr["n_dev_trials_all_protocols"] == 3 and pr["validation_accesses_all_protocols"] == 1
    assert np.allclose(sorted(pr["gross_sr_daily"]), sorted([0.5 / np.sqrt(252), -0.2 / np.sqrt(252)]))
    assert TG.prior(tmp_path, "r1", ["0.5"])["n_dev_trials"] == 0               # the run itself is excluded
    s = TG.summary(tmp_path)
    assert s["synthetic_runs"] == {"mock": 1, "placebo": 1, "planted": 1} and s["real_total_dev_trials"] == 3


def test_sidak_bar():
    assert abs(TG.sidak_t_bar(1) - 1.6449) < 1e-3
    bars = [TG.sidak_t_bar(n) for n in (1, 10, 100, 1000)]
    assert all(a < b for a, b in zip(bars, bars[1:])) and 3.0 < TG.sidak_t_bar(200) < 3.6


def test_live_runs_folder_is_counted():
    s = TG.summary(ROOT / "runs")
    assert s["real_total_dev_trials"] >= 0 and "sidak_t_bar_at_5pct" in s


# ------------------------------------------------------------------ (a) factor-neutral IC
def _synthetic_panels(T=420, N=90, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2015-01-01", periods=T); cols = [f"S{i}" for i in range(N)]
    r = rng.normal(0, 0.015, (T, N)) + rng.normal(0, 0.01, (T, 1)) * rng.uniform(0.5, 1.5, N)
    close = pd.DataFrame(100 * np.exp(np.cumsum(r, axis=0)), idx, cols)
    dv = pd.DataFrame(np.exp(rng.normal(17, 1, (T, N))), idx, cols)
    uni = pd.DataFrame(True, idx, cols)
    sector = pd.Series([f"sec{i % 4}" for i in range(N)], index=cols)
    sector.iloc[:5] = np.nan                            # PIT-style unlabelled names
    return {"close": close, "dollar_volume": dv, "universe": uni, "sector": sector}


def test_pure_factor_signal_is_fully_explained():
    p = _synthetic_panels()
    ex = FX.factor_exposures(p, p["universe"])
    dates = p["close"].index[300:]
    _, r2, loads = FX.neutralize(ex["mom_12_1"], ex, p["sector"], p["universe"], dates, 50)
    assert r2.dropna().min() > 0.999                      # momentum score = momentum factor: nothing left
    assert loads["mom_12_1"].mean() > 0.99
    noise = pd.DataFrame(np.random.default_rng(3).normal(size=p["close"].shape), p["close"].index, p["close"].columns)
    _, r2n, _ = FX.neutralize(noise, ex, p["sector"], p["universe"], dates, 50)
    assert r2n.mean() < 0.2                               # independent score: factors explain little (9 regressors / 90 names)


def test_factor_report_keeps_ic_of_independent_signal_and_kills_factor_ic():
    p = _synthetic_panels(seed=2)
    ex = FX.factor_exposures(p, p["universe"])
    rng = np.random.default_rng(7)
    alpha = pd.DataFrame(rng.normal(size=p["close"].shape), p["close"].index, p["close"].columns)
    mom = ex["mom_12_1"]
    mz = mom.sub(mom.mean(axis=1), axis=0).div(mom.std(axis=1), axis=0)
    labels = 0.3 * alpha + 0.3 * mz.fillna(0) + pd.DataFrame(rng.normal(size=alpha.shape), alpha.index, alpha.columns)
    idx = p["close"].index
    mkt = types.SimpleNamespace(cfg={"portfolio": {"min_names_per_day": 50}, "stats": {"nw_lag": 5}}, panels=p, universe=p["universe"],
                                labels=labels, _factor_exp=None, window=lambda split: idx[300:])
    good = FX.factor_report(mkt, alpha, "dev")
    assert good["ic_tstat_factor_neutral"] > 10 and good["share_of_ic_kept"] > 0.8
    disguised = FX.factor_report(mkt, mom, "dev")
    assert disguised["ic_raw_same_days"] > 0.1 and abs(disguised["ic_factor_neutral"]) < 0.02 and disguised["mean_r2_on_factors"] > 0.99


def test_factor_gate_is_optional():
    g = dict(load_config()["gates"]["dev"])
    m = dict(coverage=1.0, ic_mean=0.01, ic_tstat_nw=3.0, gross_sharpe=1.0, net_sharpe=0.5, mean_daily_turnover=0.3, net_pnl_tstat=3.0,
             factor_neutral_ic_tstat=0.4)
    class V: n_nodes = 20
    assert "factor_neutral_ic_tstat" not in check_gates_dev(m, V, g)["checks"]          # shipped configs: no effect
    g["min_factor_neutral_ic_tstat"] = 1.64
    out = check_gates_dev(m, V, g)
    assert not out["passed"] and out["failed"] == ["factor_neutral_ic_tstat"]


# ------------------------------------------------------------------ (b) planted alpha
@pytest.mark.skipif(not HAS_PIT, reason="no PIT panels")
def test_planted_world_zero_strength_is_exact_and_positive_strength_is_detectable():
    from alpha_lab.backtest import Market, evaluate
    from alpha_lab.planted import PlantedMarket
    cfg = load_config(str(ROOT / "config" / "protocol_v05.yaml"))
    ve = cfg["splits"]["validation"][1]
    real = Market(cfg, ve)
    cfg0 = dict(cfg, planted={"recipe": "abnormal_volume", "strength_bps": 0.0})
    pm0 = PlantedMarket(cfg0, ve)
    assert pm0.index.max() <= pd.Timestamp(ve)                                          # holdout never loaded
    a, b = real.labels.to_numpy(float), pm0.labels.to_numpy(float)
    assert np.allclose(a, b, equal_nan=True, rtol=1e-12, atol=1e-14)                   # 5-day label rebuilt exactly
    assert np.allclose(real.labels_1d.to_numpy(float), pm0.labels_1d.to_numpy(float), equal_nan=True)
    pm = PlantedMarket(dict(cfg, planted={"recipe": "abnormal_volume", "strength_bps": 3.0}), ve)
    t_real = evaluate(real, pm.planted_score, "dev", fast=True)["metrics"]["ic_tstat_nw"]
    t_pl = evaluate(pm, pm.planted_score, "dev", fast=True)["metrics"]["ic_tstat_nw"]
    assert t_pl > t_real + 2.0, (t_real, t_pl)
    unrel = -real.panels["close"].pct_change(fill_method=None).rolling(60).std()
    d_un = abs(evaluate(pm, unrel, "dev", fast=True)["metrics"]["ic_mean"] - evaluate(real, unrel, "dev", fast=True)["metrics"]["ic_mean"])
    assert d_un < 0.01


def test_planted_and_null_world_are_exclusive():
    from alpha_lab.placebo import make_market
    cfg = load_config(); cfg["placebo"] = {"permute_labels_seed": 1}; cfg["planted"] = {"recipe": "abnormal_volume", "strength_bps": 1}
    with pytest.raises(ValueError):
        make_market(cfg, cfg["splits"]["validation"][1])


def test_crossmemory_and_cards_exclude_planted_runs(tmp_path):
    from alpha_lab import crossmemory, papercards
    man = {"protocol_version": "0.5", "llm": "openai", "flags": {}}
    rec = {"id": "C001", "status": "rejected_dev", "thesis": {"name": "Real idea", "known_effect": "L01"}, "diagnosis": "no_signal"}
    _mk_run(tmp_path, "real1", man, [rec])
    _mk_run(tmp_path, "plant1", {**man, "flags": {"planted": {"recipe": "abnormal_volume", "strength_bps": 3}}},
            [{**rec, "thesis": {"name": "Planted world idea", "known_effect": "L01"}}])
    names = [e["name"] for e in crossmemory.collect(tmp_path, "x", "0.5")]
    assert names == ["Real idea"]
    hist = papercards.card_history(tmp_path, "x")
    assert all(h.get("run") != "plant1" for v in hist.values() for h in (v if isinstance(v, list) else []))


def test_holdout_refuses_planted_run(tmp_path, monkeypatch):
    src = (ROOT / "alpha_lab" / "holdout.py").read_text()
    assert "PLANTED-ALPHA run" in src and 'get("planted")' in src


# ------------------------------------------------------------------ (b) shadow backtests + planted, full loop with the mock LLM
@slow_data
def test_shadow_backtest_of_rejected_thesis_mock_loop():
    from alpha_lab.orchestrator import Orchestrator
    from alpha_lab.mock import MockLLM
    cfg = load_config(); cfg["experiments"] = {"shadow_rate": 1.0}
    orch = Orchestrator(cfg, MockLLM(), f"test_shadow_{int(time.time())}")
    s = orch.run(max_new_ideas=3)                      # the 3rd scripted idea is the injected unsound thesis
    rej = next(c for c in orch.store.candidates.values() if c["thesis"]["name"] == "high_nominal_price_premium")
    assert rej["status"] == "rejected_thesis"                                    # status is never changed by a shadow test
    sh = rej["shadow"]
    assert sh["outcome"] == "backtested" and sh["dev"]["metrics"]["ic_tstat_nw"] is not None and "validation" not in rej
    assert rej["id"] not in orch.rank_frames and rej["id"] not in orch.fps.values()    # never a duplicate reference
    n_dev = sum(1 for c in orch.store.candidates.values() if c.get("dev"))
    assert s["shadow_backtests"] == 1 and s["dev_trials"] == n_dev + 1          # the shadow look IS a trial
    ok = next(c for c in orch.store.candidates.values() if c.get("dev"))
    mt = ok["dev"]["multiple_testing"]
    assert mt["n_trials_global"] >= mt["n_trials_in_run"] and mt["sidak_t_bar_global_5pct"] > 1.6
    assert ok["dev"]["dsr"]["trial_sr_basis"] == "gross"
    fn = ok["dev"]["factor_neutral"]
    assert "error" not in fn and fn["n_days"] > 500 and fn["mean_r2_on_factors"] is not None
    man = json.loads((orch.store.dir / "manifest.json").read_text())
    assert man["flags"]["shadow_rate"] == 1.0


@slow_data
def test_planted_mock_loop_records_match_and_oracle():
    from alpha_lab.orchestrator import Orchestrator
    from alpha_lab.mock import MockLLM
    cfg = load_config(); cfg["planted"] = {"recipe": "abnormal_volume", "strength_bps": 3.0}
    orch = Orchestrator(cfg, MockLLM(), f"test_planted_{int(time.time())}")
    s = orch.run(max_new_ideas=1)
    assert s["planted"]["recipe"] == "abnormal_volume"
    pj = json.loads((orch.store.dir / "planted.json").read_text())
    assert pj["oracle_in_planted_world"]["dev"]["ic_tstat_nw"] > 2.0
    r = next(c for c in orch.store.candidates.values() if c.get("dev"))
    assert -1 <= r["planted_match"]["rank_corr_with_planted"] <= 1
    assert json.loads((orch.store.dir / "manifest.json").read_text())["flags"]["planted"]["recipe"] == "abnormal_volume"


# ------------------------------------------------------------------ (b) scorecard
def test_scorecard_metrics_critic_and_planted(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("sc", ROOT / "tools" / "system_scorecard.py")
    sc = importlib.util.module_from_spec(spec); spec.loader.exec_module(sc)
    man = {"protocol_version": "0.5", "llm": "openai", "flags": {"planted": {"recipe": "abnormal_volume", "strength_bps": 3}, "shadow_rate": 0.3}}
    recs = [_rec("C001", t=2.5, gross=0.8, passed=True, status="retained_for_further_research", val=True, corr=0.7, review="approve"),
            _rec("C002", t=0.3, gross=-0.1, corr=0.1, review="approve"),
            _rec("C003", shadow=True, t=1.8, gross=0.4, scorr=0.6, review="reject"),
            {"id": "C004", "status": "rejected_thesis", "thesis": {"name": "x"}, "thesis_review": {"verdict": "reject"}}]
    _mk_run(tmp_path, "pl_r1", man, recs)
    (tmp_path / "pl_r1" / "planted.json").write_text(json.dumps({"recipe": "abnormal_volume", "strength_bps": 3,
                                                                 "oracle_in_planted_world": {"dev": {"ic_tstat_nw": 4.0}, "validation": {"ic_tstat_nw": 2.1}}}))
    _mk_run(tmp_path, "pl_r2", man, [_rec("C001", t=1.0, gross=0.1, corr=0.2, review="approve")])
    out = sc.build(tmp_path, ["pl=pl_r1,pl_r2"])
    r1 = out[0]["runs"][0]
    assert r1["new_ideas"] == 4 and r1["n_backtested"] == 2 and r1["dev_passes"] == 1 and r1["validation_passes"] == 1
    assert r1["thesis_approval"] == 0.5 and r1["promising_share"] == 0.5
    c = r1["critic"]
    assert c["rejected_shadow_backtested"] == 1 and c["rejected_promising"] == 1 and c["approved_promising"] == 1
    p = r1["planted"]
    assert p["found_dev"] and p["found_validated"] and p["killed_by_critic"] == 1 and p["proposed"] == 1 and p["best_corr"] == 0.7
    assert not out[0]["runs"][1]["planted"]["found_dev"]
    txt = sc.render(out)
    assert "found (dev) in 1/2 runs" in txt and "Thesis critic vs outcomes" in txt
