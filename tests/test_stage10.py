"""Stage 10 (PREVIEW): revision #27 (F1, duplication decided by data) and #28 (F4, weak_after_costs diagnosis + one rule-driven revision)."""
import json, time
import numpy as np, pandas as pd, pytest

from alpha_lab.config import load_config, cache_dir, ROOT
from alpha_lab import orchestrator as O
from alpha_lab.orchestrator import rule_diagnosis, check_gates_dev
from alpha_lab import prompts as P

HAS_DATA = (cache_dir(load_config()) / "panel_close.parquet").exists()
slow_data = pytest.mark.skipif(not HAS_DATA, reason="no cached data")


class V:
    n_nodes = 20


def _m(**kw):
    base = dict(coverage=1.0, ic_mean=0.0227, ic_tstat_nw=5.25, gross_sharpe=1.49, net_sharpe=0.64, mean_daily_turnover=0.11,
                net_pnl_tstat=1.51, sector_neutral_ic=0.02, ic_years_positive=6, ic_years_total=6)
    base.update(kw); return base


# ------------------------------------------------------------------ F4
def test_weak_after_costs_regression_pl_nudge_r1_C002():
    """pl_nudge_r1:C002 (planted signal found, corr 0.84): IC t 5.25, only the net-P&L gate failed (1.51 < 1.64)."""
    g = load_config(str(ROOT / "config" / "protocol_v05.yaml"))["gates"]["dev"]
    m = _m(); gates = check_gates_dev(m, V, g)
    assert gates["failed"] == ["net_pnl_tstat"]
    assert rule_diagnosis(m, gates, g) == "no_signal"                       # the old label (the bug), kept when the flag is off
    assert rule_diagnosis(m, gates, g, weak_after_costs=True) == "weak_after_costs"


def test_weak_after_costs_boundaries():
    g = load_config(str(ROOT / "config" / "protocol_v05.yaml"))["gates"]["dev"]
    weak = lambda m: rule_diagnosis(m, check_gates_dev(m, V, g), g, weak_after_costs=True)
    assert weak(_m(ic_tstat_nw=2.0)) == "no_signal"                          # IC itself below its gate: not "weak after costs"
    assert weak(_m(net_sharpe=-1.0, net_pnl_tstat=-2.0)) == "cost_kill"      # costs wipe out a real gross signal: cost_kill keeps priority
    assert weak(_m(net_sharpe=0.1, net_pnl_tstat=0.3)) == "weak_after_costs"
    assert weak(_m(coverage=0.5)) == "low_coverage"
    assert weak(_m(net_pnl_tstat=3.0)) == "promising"                        # passes everything


@slow_data
def test_weak_after_costs_gets_one_rule_driven_revision_even_if_critic_rejects(monkeypatch):
    from alpha_lab.mock import MockLLM
    cfg = load_config(str(ROOT / "config" / "protocol_v05.yaml"))      # has the net-P&L gate and the F4 flag
    assert cfg["planner"]["weak_after_costs_label"] is True and cfg["planner"]["weak_after_costs_revision"] is False     # shipped: label ON, revision OFF
    cfg["planner"]["weak_after_costs_revision"] = True                                                                    # this test exercises the opt-in revision
    real_eval = O.evaluate

    def fake_eval(mkt, sig, split, *a, **k):
        res = real_eval(mkt, sig, split, *a, **k)
        res["metrics"].update(ic_mean=0.02, ic_tstat_nw=5.0, net_sharpe=0.5, net_pnl_tstat=1.0, mean_daily_turnover=0.1, coverage=1.0)
        return res
    monkeypatch.setattr(O, "evaluate", fake_eval)

    class RecLLM(MockLLM):
        users = []
        def complete_json(self, role, system, user, schema, ctx=None):
            if role == "hypothesis":
                RecLLM.users.append(user)
            return super().complete_json(role, system, user, schema, ctx)

    orch = O.Orchestrator(cfg, RecLLM(), f"test_weak_{int(time.time())}")
    orch.run(max_new_ideas=1)
    c1 = orch.store.candidates["C001"]
    assert c1["diagnosis"] == "weak_after_costs" and c1["status"] == "revised"
    assert c1["critic_results"]["recommendation"] == "reject" and "rule-driven revision" in c1["planner_note"]
    assert orch.store.candidates["C002"]["parent_id"] == "C001"
    assert "what_to_change" in RecLLM.users[-1] and "Do NOT add new conditions" in RecLLM.users[-1]
    assert len(orch.store.candidates) == 2                                     # exactly one revision per lineage


@slow_data
def test_flag_off_keeps_old_planner():
    from alpha_lab.mock import MockLLM
    orch = O.Orchestrator(load_config(), MockLLM(), f"test_noweak_{int(time.time())}")
    assert orch.weak_rev is False and orch.library is None and orch.xrun_thr is None


# ------------------------------------------------------------------ F1 prompts
def test_critic_v3_prompt_and_hypothesis_note_only_in_v3():
    cfg = load_config(str(ROOT / "config" / "protocol_v05.yaml"))
    assert cfg["llm"]["critic_thesis_prompt"] == "v3"
    s3 = P.critic_thesis_system(cfg)
    assert "Do NOT reject for similarity to ideas in memory" in s3 and "reasonable approximation" in s3
    assert "never backtested" in P.hypothesis_system(cfg)
    cfg2 = dict(cfg, llm={**cfg["llm"], "critic_thesis_prompt": "v2"})
    s2 = P.critic_thesis_system(cfg2)
    assert "or it duplicates memory" in s2 and "Do NOT reject for similarity" not in s2
    assert "never backtested" not in P.hypothesis_system(cfg2)
    v01 = load_config()
    assert v01["llm"]["critic_thesis_prompt"] == "v2" and "planner" not in v01 and "dedup" not in v01      # other protocols untouched


# ------------------------------------------------------------------ F1 deterministic cross-run dedup
def _mk_run(base, name, manifest, records):
    d = base / name / "records"; d.mkdir(parents=True)
    (base / name / "manifest.json").write_text(json.dumps(manifest))
    for r in records:
        (d / f"{r['id']}.json").write_text(json.dumps(r))


def _rec(cid, name, code, shadow=False):
    blk = {"metrics": {"ic_tstat_nw": 1.0, "net_sharpe": -0.1}}
    r = {"id": cid, "status": "rejected_dev", "thesis": {"name": name}, "attempts": [{"code": code}], "dev": blk}
    if shadow:
        r = {"id": cid, "status": "rejected_thesis", "thesis": {"name": name}, "shadow": {"attempts": [{"code": code}], "dev": blk}}
    return r


def test_library_entries_only_real_runs_of_same_question(tmp_path):
    from alpha_lab.dedup import library_entries
    from alpha_lab.mock import REV5, MOM, LOWVOL
    real = {"protocol_version": "0.1", "llm": "openai", "flags": {}}
    _mk_run(tmp_path, "r1", real, [_rec("C001", "rev", REV5), _rec("C002", "mom", MOM, shadow=True), {"id": "C003", "status": "rejected_thesis"}])
    _mk_run(tmp_path, "r2", {**real, "protocol_version": "0.3"}, [_rec("C001", "lv", LOWVOL)])
    _mk_run(tmp_path, "pl", {**real, "flags": {"planted": {"recipe": "x"}}}, [_rec("C001", "rev", REV5)])
    _mk_run(tmp_path, "nl", {**real, "flags": {"placebo_permute_labels_seed": 1}}, [_rec("C001", "rev", REV5)])
    _mk_run(tmp_path, "mk", {**real, "llm": "mock"}, [_rec("C001", "rev", REV5)])
    keys = [e["key"] for e in library_entries(tmp_path, "none", ["0.1"])]
    assert keys == ["r1:C001", "r1:C002:shadow"]
    assert [e["key"] for e in library_entries(tmp_path, "r1", ["0.1", "0.3"])] == ["r2:C001"]


@slow_data
def test_signal_library_catches_reworded_duplicate_but_not_different_signal(tmp_path):
    from alpha_lab.dedup import SignalLibrary
    from alpha_lab.mock import REV5, REV5_SUM, MOM, LOWVOL
    from alpha_lab.placebo import make_market
    from alpha_lab.orchestrator import _rank_frame
    from alpha_lab.sandbox import run_candidate
    cfg = load_config()
    _mk_run(tmp_path, "r1", {"protocol_version": "0.1", "llm": "openai", "flags": {}}, [_rec("C001", "rev5", REV5), _rec("C002", "lowvol", LOWVOL)])
    mkt = make_market(cfg, cfg["splits"]["validation"][1]); sub = mkt.window("dev")[::5]
    lib = SignalLibrary(cfg, mkt, sub, tmp_path, "new", ["0.1"], 0.7)
    info = lib.build()
    assert info == {"entries": 2, "indexed": 2, "new": 2, "failed": 0, "complete": True}
    assert SignalLibrary(cfg, mkt, sub, tmp_path, "new", ["0.1"], 0.7).build()["new"] == 0          # cached
    rf = lambda code: _rank_frame(run_candidate(cfg, code, cfg["splits"]["validation"][1], tmp_path / "sb", f"t{abs(hash(code)) % 9999}")[1]
                                  .where(mkt.universe), sub)
    hit = lib.match(rf(REV5_SUM))                      # "losers over five sessions rebound": same signal, different words
    assert hit and hit["key"] == "r1:C001" and hit["rank_corr"] > 0.9
    assert lib.match(rf(MOM)) is None                  # momentum is not a duplicate of reversal or low-vol


@slow_data
def test_orchestrator_skips_cross_run_duplicate_before_backtest(tmp_path):
    from alpha_lab.dedup import SignalLibrary
    from alpha_lab.mock import MockLLM, REV5
    cfg = load_config(); cfg["dedup"] = {"cross_run_rank_corr": 0.7}
    orch = O.Orchestrator(cfg, MockLLM(), f"test_xrun_{int(time.time())}")
    assert orch.library is None and "synthetic world or mock" in orch.library_info["note"]          # mock never uses real history
    _mk_run(tmp_path, "r1", {"protocol_version": "0.1", "llm": "openai", "flags": {}}, [_rec("C001", "rev5 earlier", REV5)])
    orch.library = SignalLibrary(cfg, orch.mkt, orch.sub_dates, tmp_path, orch.run_id, ["0.1"], 0.7); orch.library.build()
    s = orch.run(max_new_ideas=1)                      # mock idea 1 is the 5-day reversal
    c = orch.store.candidates["C001"]
    assert c["status"] == "duplicate_xrun" and c["duplicate_of"] == "r1:C001" and "dev" not in c
    assert s["dev_trials"] == 0                        # no trial spent on a known signal


def test_planted_world_never_uses_real_library():
    cfg = load_config(str(ROOT / "config" / "protocol_v05.yaml"))
    assert cfg["dedup"]["cross_run_rank_corr"] == 0.7
    src = (ROOT / "alpha_lab" / "orchestrator.py").read_text()
    assert "synthetic = bool(self.planted)" in src


# ------------------------------------------------------------------ revision #29: a revision may resemble its parent
@slow_data
def test_revision_is_not_skipped_as_duplicate_of_its_own_parent():
    """pl_fix_r2: the F4 revision of a weak-after-costs signal had rank corr 0.715 with its parent and was skipped as `duplicate_near`
    (in-run threshold had been lowered to 0.7). Ancestors are now exempt; unrelated earlier signals still count."""
    from alpha_lab.mock import MockLLM
    cfg = load_config(str(ROOT / "config" / "protocol_v05.yaml"))
    orch = O.Orchestrator(cfg, MockLLM(), f"test_lineage_{int(time.time())}")
    orch.store.candidates["C001"] = {"id": "C001", "parent_id": None}
    orch.store.candidates["C002"] = {"id": "C002", "parent_id": "C001"}
    orch.store.candidates["C003"] = {"id": "C003", "parent_id": "C002"}
    assert orch._lineage(orch.store.candidates["C003"]) == {"C001", "C002"}
    assert orch._lineage(orch.store.candidates["C001"]) == set()
    src = (ROOT / "alpha_lab" / "orchestrator.py").read_text()
    assert "if oid in lineage:" in src


@slow_data
def test_mock_revision_with_high_parent_correlation_reaches_backtest(monkeypatch):
    """End to end: weak-after-costs parent -> revision whose signal correlates >= 0.7 with the parent is still backtested."""
    from alpha_lab.mock import MockLLM
    cfg = load_config(str(ROOT / "config" / "protocol_v05.yaml"))
    cfg["planner"]["weak_after_costs_revision"] = True
    real_eval = O.evaluate

    def fake_eval(mkt, sig, split, *a, **k):
        res = real_eval(mkt, sig, split, *a, **k)
        res["metrics"].update(ic_mean=0.02, ic_tstat_nw=5.0, net_sharpe=0.5, net_pnl_tstat=1.0, mean_daily_turnover=0.1, coverage=1.0)
        return res
    monkeypatch.setattr(O, "evaluate", fake_eval)
    monkeypatch.setattr(O, "_mean_rowwise_corr", lambda a, b: 0.9)      # force "revision resembles its parent" (pl_fix_r2 had 0.715)
    orch = O.Orchestrator(cfg, MockLLM(), f"test_lin2_{int(time.time())}")
    orch.run(max_new_ideas=1)
    c1, c2 = orch.store.candidates["C001"], orch.store.candidates["C002"]
    assert c1["diagnosis"] == "weak_after_costs" and c2["parent_id"] == "C001"
    assert c2["status"] != "duplicate_near" and "dev" in c2          # mock revision (10d smoothed reversal) is highly correlated with its parent


@slow_data
def test_shipped_config_labels_weak_after_costs_but_does_not_revise(monkeypatch):
    from alpha_lab.mock import MockLLM
    cfg = load_config(str(ROOT / "config" / "protocol_v05.yaml"))          # label ON, revision OFF
    real_eval = O.evaluate

    def fake_eval(mkt, sig, split, *a, **k):
        res = real_eval(mkt, sig, split, *a, **k)
        res["metrics"].update(ic_mean=0.02, ic_tstat_nw=5.0, net_sharpe=0.5, net_pnl_tstat=1.0, mean_daily_turnover=0.1, coverage=1.0)
        return res
    monkeypatch.setattr(O, "evaluate", fake_eval)
    orch = O.Orchestrator(cfg, MockLLM(), f"test_labelonly_{int(time.time())}")
    assert orch.weak_rev is True and orch.weak_revise is False
    orch.run(max_new_ideas=1)
    c1 = orch.store.candidates["C001"]
    assert c1["diagnosis"] == "weak_after_costs" and c1["status"] == "rejected_dev" and len(orch.store.candidates) == 1
