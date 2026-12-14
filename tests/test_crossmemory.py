"""Stage 1 (cross-run memory): which runs are eligible, de-duplication, compaction, and that the default behaviour is unchanged."""
import json, pathlib
import pytest
from alpha_lab import crossmemory as X


def _mk(runs, name, created, ideas, llm="openai", placebo=None, protocol="0.1"):
    d = runs / name
    (d / "records").mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({"run_id": name, "created_utc": created, "llm": llm, "protocol_version": protocol,
                                                  "flags": {"placebo_permute_labels_seed": placebo}}))
    for i, (nm, ic, status) in enumerate(ideas, 1):
        rec = {"id": "C%03d" % i, "status": status, "diagnosis": "no_signal", "thesis": {"name": nm},
               "critic_results": {"lesson": "lesson about " + nm}}
        if ic is not None:
            rec["dev"] = {"metrics": {"ic_mean": ic, "ic_tstat_nw": 1.2, "net_sharpe": -0.3, "mean_daily_turnover": 0.4}}
        (d / "records" / ("C%03d.json" % i)).write_text(json.dumps(rec))


@pytest.fixture
def runs(tmp_path):
    r = tmp_path / "runs"
    r.mkdir()
    _mk(r, "real_a", "2026-10-01T00:00:00Z", [("Overnight Gap Drift", 0.01, "rejected_dev"), ("Low Vol Tilt", 0.002, "rejected_dev")])
    _mk(r, "real_b", "2026-10-02T00:00:00Z", [("Overnight Gap Drift", 0.01, "rejected_dev"), ("Momentum Skip", 0.003, "rejected_dev")])
    _mk(r, "placebo_x", "2026-10-03T00:00:00Z", [("Noise Idea", 0.0005, "rejected_dev")], placebo=7)
    _mk(r, "mock_run", "2026-10-03T00:00:00Z", [("Scripted Idea", 0.1, "rejected_dev")], llm="mock")
    _mk(r, "other_proto", "2026-10-03T00:00:00Z", [("Other Protocol Idea", 0.07, "rejected_dev")], protocol="0.2")
    _mk(r, "current", "2026-10-04T00:00:00Z", [("Being Worked On", 0.009, "rejected_dev")])
    return r


def test_eligibility_and_dedupe(runs):
    es = X.collect(runs, "current", "0.1")
    names = [e["name"] for e in es]
    assert names == ["Overnight Gap Drift", "Low Vol Tilt", "Momentum Skip"]          # oldest first; repeats merged
    assert es[0]["n_runs"] == 2 and es[0]["run"] == "real_a"
    for bad in ("Noise Idea", "Scripted Idea", "Other Protocol Idea", "Being Worked On"):
        assert bad not in names                                                         # null-world, mock, other protocol, the run itself


def test_in_progress_and_unnamed_ideas_are_skipped(runs):
    _mk(runs, "real_c", "2026-10-05T00:00:00Z", [("Half Done", None, "in_progress"), ("(none: LLM call failed)", None, "llm_error")])
    assert not any(e["run"] == "real_c" for e in X.collect(runs, "current", "0.1"))


def test_block_text_and_empty_case(runs, tmp_path):
    text, ids = X.build_block(runs, "current", "0.1")
    assert ids == ["real_a", "real_b"] and text.startswith("EARLIER RUNS") and "tried in 2 runs" in text
    assert "failed dev gates" in text and "lesson about Low Vol Tilt" in text
    empty = tmp_path / "empty"; empty.mkdir()
    assert X.build_block(empty, "x", "0.1") == ("", [])
    assert X.build_block(tmp_path / "missing", "x", "0.1") == ("", [])


def test_compaction_keeps_newest_when_too_long(tmp_path):
    r = tmp_path / "runs"; r.mkdir()
    for k in range(6):
        _mk(r, "run%d" % k, "2026-10-0%dT00:00:00Z" % (k + 1), [("Idea %d number %d" % (k, j), 0.001 * (k * 10 + j + 1), "rejected_dev") for j in range(8)])
    text, _ = X.build_block(r, "none", "0.1", max_chars=3000)
    assert len(text) <= 3000 and "omitted for length" in text
    assert "Idea 5 number 7" in text and "Idea 0 number 0" not in text                  # oldest dropped first


def test_orchestrator_flag_off_is_unchanged_and_on_adds_block(runs, monkeypatch, tmp_path):
    """No data/market needed: build the object without __init__ and call the two memory methods."""
    from alpha_lab.orchestrator import Orchestrator
    class S:  # minimal store
        candidates = {}
    o = Orchestrator.__new__(Orchestrator)
    o.use_memory, o.store, o._xmem = True, S(), ""
    base = o.memory_summary()
    assert base == "(empty: no candidates tried yet)"                                  # exactly the v0.2 text
    o._xmem, _ = X.build_block(runs, "current", "0.1")
    on = o.memory_summary()
    assert on.startswith("EARLIER RUNS") and on.endswith("THIS RUN SO FAR:\n" + base)
    o.use_memory = False
    assert o.memory_summary() == "(research memory disabled for this run)"             # --no-memory still wins


# ---------------------------------------------------------------- Stage 1b: rich feedback + novelty pre-check
def test_rich_block_explains_why_and_scoreboard(runs):
    p = runs / "real_a" / "records" / "C001.json"
    r = json.loads(p.read_text())
    r["gates_dev"] = {"checks": {"ic_tstat_nw": {"value": 1.2, "threshold": 2.5, "pass": False},
                                 "net_sharpe>min": {"value": -0.3, "threshold": 0.0, "pass": False}}}
    r["dev"]["metrics"].update(gross_sharpe=0.4, ic_years_positive=3, ic_years_total=6)
    p.write_text(json.dumps(r))
    text, ids = X.build_block(runs, "current", "0.1", style="rich")
    assert ids == ["real_a", "real_b"]
    assert "SCOREBOARD BY MECHANISM FAMILY" in text and "CLOSEST MISSES" in text
    assert "Overnight / gap effects: 2 tried" in text                                # merged repeat counts twice
    assert "Risk premia (beta, downside, tail): untried" in text
    assert "t 1.20 < 2.50" in text and "gross Sharpe +0.40 but net -0.30" in text
    assert "- no_signal: no predictive power" in text
    basic, _ = X.build_block(runs, "current", "0.1")
    assert "SCOREBOARD" not in basic                                                    # default text unchanged


def test_rich_thesis_rejection_shows_critic_reason(runs):
    _mk(runs, "real_c", "2026-10-05T00:00:00Z", [("Dividend Clientele Rebound", None, "rejected_thesis")])
    p = runs / "real_c" / "records" / "C001.json"
    r = json.loads(p.read_text()); r["diagnosis"] = "unsound_thesis"; r["thesis_review"] = {"issues": ["Near-duplicate of X."]}
    p.write_text(json.dumps(r))
    text, _ = X.build_block(runs, "current", "0.1", style="rich")
    assert "critic: Near-duplicate of X." in text


def test_nearest_name_match():
    prior = [{"name": "Overnight Gap Drift"}, {"name": "Low Vol Tilt"}]
    j, p = X.nearest("Overnight Gap Drift Premium", prior)
    assert p["name"] == "Overnight Gap Drift" and j == 1.0
    assert X.nearest("Ex-Dividend Clientele Rebound", prior) is None


def test_novelty_retry_reasks_then_accepts(runs):
    from alpha_lab.orchestrator import Orchestrator
    class Hyp:
        def __init__(self): self.calls = []
        def propose(self, mem, revise_of):
            self.calls.append(mem); return {"name": "Coskewness Risk Compensation"}
    class Store:
        candidates = {}
        def log(self, *a, **k): pass
    class Bud:
        def exhausted(self): return None
    o = Orchestrator.__new__(Orchestrator)
    o.store, o.budget, o.run_id, o.hyp = Store(), Bud(), "current", Hyp()
    o._prior = [{"name": e["name"], "run": e["run"], "id": e["id"], "status": e["status"], "diag": e["diag"]} for e in X.collect(runs, "current", "0.1")]
    rec = {"id": "C001"}
    th = o._novelty_retry(rec, {"name": "Overnight Gap Drift"}, "MEM")
    assert th["name"] == "Coskewness Risk Compensation"
    assert len(o.hyp.calls) == 1 and "NOVELTY CHECK FAILED" in o.hyp.calls[0] and "Overnight Gap Drift" in o.hyp.calls[0]
    assert [x["result"] for x in rec["novelty_check"]] == ["repeat", "novel"]
    rec2 = {"id": "C002"}
    assert o._novelty_retry(rec2, {"name": "Brand New Idea"}, "MEM")["name"] == "Brand New Idea" and rec2["novelty_check"][0]["result"] == "novel"


def test_rich_never_drops_an_idea_name(tmp_path):
    r = tmp_path / "runs"; r.mkdir()
    for k in range(8):
        _mk(r, "run%d" % k, "2026-10-0%dT00:00:00Z" % (k + 1), [("Idea %d number %d" % (k, j), 0.001 * (k * 10 + j + 1), "rejected_dev") for j in range(8)])
    text, _ = X.build_block(r, "none", "0.1", max_chars=3500, style="rich")
    assert len(text) <= 3500 and "ALSO TRIED EARLIER (names only)" in text
    assert "Idea 7 number 7 [" in text and "Idea 0 number 0" in text                  # newest in full, oldest still named
