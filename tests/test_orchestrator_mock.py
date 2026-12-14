"""Integration test of the full loop with the scripted mock LLM on real cached data (needs data/cache; ~30-60 s)."""
import copy, json, pathlib, time
import pandas as pd, pytest
from alpha_lab.config import load_config, cache_dir
from alpha_lab.orchestrator import Orchestrator, rule_diagnosis, check_gates_dev
from alpha_lab.mock import MockLLM

pytestmark = pytest.mark.skipif(not (cache_dir(load_config()) / "panel_close.parquet").exists(), reason="no cached data")


def test_rule_diagnosis_cases():
    g = load_config()["gates"]["dev"]
    base = dict(coverage=1.0, ic_mean=0.01, ic_tstat_nw=3.0, gross_sharpe=1.0, net_sharpe=0.5, mean_daily_turnover=0.3,
                sector_neutral_ic=0.01, ic_years_positive=6, ic_years_total=6)
    class V: n_nodes = 20
    gates = check_gates_dev(base, V, g)
    assert gates["passed"] and rule_diagnosis(base, gates, g) == "promising"
    cost = {**base, "net_sharpe": -1.0, "ic_tstat_nw": 2.0}
    assert rule_diagnosis(cost, check_gates_dev(cost, V, g), g) == "cost_kill"
    wrong = {**base, "ic_mean": -0.01, "ic_tstat_nw": -3.0, "gross_sharpe": -1, "net_sharpe": -2}
    assert rule_diagnosis(wrong, check_gates_dev(wrong, V, g), g) == "wrong_sign"
    none = {**base, "ic_tstat_nw": 0.2, "gross_sharpe": 0.1, "net_sharpe": -0.2}
    assert rule_diagnosis(none, check_gates_dev(none, V, g), g) == "no_signal"


def test_full_loop_strict_gates_and_holdout_not_loaded():
    cfg = load_config()
    orch = Orchestrator(cfg, MockLLM(), f"test_strict_{int(time.time())}")
    assert orch.mkt.index.max() <= pd.Timestamp(cfg["splits"]["validation"][1])        # holdout rows never loaded
    s = orch.run(max_new_ideas=4)
    assert s["holdout_touched"] is False and s["n_candidates"] >= 4
    st = {c["thesis"]["name"]: c["status"] for c in orch.store.candidates.values()}
    assert st["high_nominal_price_premium"] == "rejected_thesis"
    gap = next(c for c in orch.store.candidates.values() if c["thesis"]["name"] == "overnight_gap_fade")
    assert gap["attempts"][0]["failure_class"] == "timing_violation" and gap["attempts"][-1]["ok"]   # injected leak caught, then repaired
    assert any(i["class"] == "timing_violation" for i in gap["detected_issues"])


def test_validation_path_with_relaxed_gates_counts_accesses():
    cfg = load_config()
    cfg["gates"]["dev"].update(min_ic_tstat_nw=0.5, min_net_sharpe=-99.0, max_mean_daily_turnover=2.0)
    cfg["budgets"]["max_validation_accesses"] = 2
    orch = Orchestrator(cfg, MockLLM(), f"test_relaxed_{int(time.time())}")
    s = orch.run(max_new_ideas=5)
    assert 1 <= s["budget"]["val_accesses"] <= 2                                         # access budget enforced
    assert any(c["status"] in ("retained_for_further_research", "rejected_validation") for c in orch.store.candidates.values())
    assert any(c["status"] == "dev_passed_no_validation_budget" for c in orch.store.candidates.values()) or s["budget"]["val_accesses"] < 2


def test_suspiciously_good_signal_is_quarantined_not_validated(monkeypatch):
    """INJECTED TEST: a 'signal' that equals the future label must be quarantined as suspect leakage and never reach validation."""
    from alpha_lab.vet import vet_code
    cfg = load_config()
    orch = Orchestrator(cfg, MockLLM(), f"test_quarantine_{int(time.time())}")
    labels = orch.mkt.labels

    def fake(cfg_, code, max_date, workdir, tag, vet=True, cut_quantiles=None):
        rep = {"ok": True, "causality": {"cuts": [], "mismatches": [], "passed": True}, "coverage": 1.0, "n_valid_scores": 10,
               "all_nan": False, "const_cross_sections_frac": 0.0, "runtime_sec": 0.0}
        return rep, labels.copy(), vet_code(code)
    monkeypatch.setattr("alpha_lab.orchestrator.run_candidate", fake)
    s = orch.run(max_new_ideas=1)
    c = next(iter(orch.store.candidates.values()))
    assert c["status"] == "quarantined_suspect_leakage" and s["budget"]["val_accesses"] == 0
