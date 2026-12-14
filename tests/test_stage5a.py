"""Stage 5a: literature cards (selection, rendering, only the Hypothesis agent sees them) and the empty-output repair."""
import json, time
import pytest
from alpha_lab import papercards as PC
from alpha_lab import families as FAM
from alpha_lab.config import load_config, cache_dir, ROOT
from alpha_lab.features import FEATURE_DICTIONARY

HAVE_DATA = (cache_dir(load_config()) / "panel_close.parquet").exists()


def test_cards_are_well_formed():
    cards = PC.load()
    assert len(cards) >= 54 and len({c["id"] for c in cards}) == len(cards)
    from alpha_lab.features import ALL_FEATURE_NAMES
    feats = set(ALL_FEATURE_NAMES)
    fams = {k for k, _l, _ in FAM.FAMILIES} | {FAM.OTHER[0]}
    for c in cards:
        assert set(c["needs"]) <= feats and c["family"] in fams and c["ref"] and c["mechanism"] and c["sketch"]


def test_select_rotates_prefers_untried_and_caps_families():
    cards = PC.load()
    tried = {"overnight_gap": 20, "momentum": 15, "reversal": 12, "low_vol_lottery": 10, "risk_premium": 8, "illiquidity": 7,
             "close_volume_pressure": 5, "other": 0}
    a = PC.select(cards, tried, set(), k=6, seed="x")
    assert len(a) == 6 and max(sum(1 for c in a if c["family"] == f) for f in {c["family"] for c in a}) <= 2
    assert not any(c["family"] == "overnight_gap" for c in a)                                   # most-tried family not picked first
    assert sum(1 for c in a if c["family"] == "other") == 2                                     # least-tried family picked
    b = PC.select(cards, tried, {c["id"] for c in a}, k=6, seed="x")
    assert not ({c["id"] for c in a} & {c["id"] for c in b})                                    # next idea sees new cards
    assert PC.select(cards, tried, set(), k=6, seed="x") == a                                   # deterministic
    assert not any(PC.tried_here(c) for c in a)                                                 # mechanisms already tried here come later
    assert PC.tried_here({"caveat": "Tried here (low coverage)."}) and PC.tried_here({"caveat": "ideas were often rejected here as near-duplicates"})


def test_render_and_cite():
    t = PC.render(PC.load()[:2], 5)
    assert t.startswith("LITERATURE CARDS") and "[L01]" in t and "5-day horizon" in t
    assert PC.cited("card L03: anchoring", "also L03 and L21", None) == ["L03", "L21"]


@pytest.mark.skipif(not HAVE_DATA, reason="no cached data")
def test_cards_reach_only_the_hypothesis_agent():
    from alpha_lab.orchestrator import Orchestrator
    from alpha_lab.mock import MockLLM
    class Spy(MockLLM):
        def __init__(self):
            super().__init__(); self.seen = []
        def complete_json(self, role, system, user, schema, ctx=None):
            self.seen.append((role, "LITERATURE CARDS" in user)); return super().complete_json(role, system, user, schema, ctx)
    llm = Spy()
    o = Orchestrator(load_config(), llm, f"test_cards_{int(time.time())}", paper_cards=4)
    o.run(max_new_ideas=2)
    new = [c for c in o.store.candidates.values() if not c.get("parent_id")]
    assert all(len(c["paper_cards_shown"]) == 4 for c in new)
    assert not set(new[0]["paper_cards_shown"]) & set(new[1]["paper_cards_shown"])
    assert any(r == "hypothesis" and s for r, s in llm.seen) and not any(r != "hypothesis" and s for r, s in llm.seen)
    assert (o.store.dir / "paper_cards_context.json").exists()


EMPTY = '''def compute_signal(f, ops):
    """broken on purpose: per-date mean aligned on columns"""
    x = ops.ret(f.close, 5)
    return x - x.mean(axis=1)
'''


@pytest.mark.skipif(not HAVE_DATA, reason="no cached data")
@pytest.mark.parametrize("flag", [True, False])
def test_empty_output_is_repaired_only_with_the_flag(flag):
    from alpha_lab.orchestrator import Orchestrator
    from alpha_lab.mock import MockLLM
    from alpha_lab.llm import LLMResult
    class Broken(MockLLM):
        def complete_json(self, role, system, user, schema, ctx=None):
            if role == "implement" and ctx.get("attempt") == 1:
                return LLMResult(dict(code=EMPTY, formula_explanation="x", normalization_and_missing_rules="x", assumptions="x"), 10, 10, raw="", model="mock")
            return super().complete_json(role, system, user, schema, ctx)
    cfg = load_config(); cfg["llm"]["repair_empty_output"] = flag
    o = Orchestrator(cfg, Broken(), f"test_empty_{int(flag)}_{int(time.time())}")
    o.run(max_new_ideas=1)
    c = o.store.candidates["C001"]
    if flag:
        assert c["attempts"][0]["failure_class"] == "empty_output" and "cs_demean" in c["attempts"][0]["error"]
        assert len(c["attempts"]) >= 2 and c.get("diagnosis") != "low_coverage"
    else:
        assert len(c["attempts"]) == 1 and c["diagnosis"] == "low_coverage"                     # default behaviour unchanged



# ---------------------------------------------------------------- system revision #14: protocol filter + per-card history
def test_cards_needing_market_data_only_show_in_v03():
    cards = PC.load()
    base = {d["name"] for d in FEATURE_DICTIONARY}
    from alpha_lab.features import ALL_FEATURE_NAMES
    ext_ids = {c["id"] for c in cards if not set(c["needs"]) <= base}
    assert {"L43", "L44", "L45", "L47", "L48", "L51", "L52", "L53", "L54"} <= ext_ids
    shown = set()
    for i in range(12):
        pick = PC.select(cards, {}, shown, k=6, seed=str(i), available=base)
        assert not ({c["id"] for c in pick} & ext_ids)
        shown |= {c["id"] for c in pick}
    pick = PC.select(cards, {}, set(), k=54, seed="x", per_family=99, available=set(ALL_FEATURE_NAMES))
    assert ext_ids <= {c["id"] for c in pick}


def test_history_ranks_untried_then_close_then_failed(tmp_path):
    r = tmp_path / "runs"
    def mk(run, recs, **man):
        d = r / run; (d / "records").mkdir(parents=True)
        (d / "manifest.json").write_text(json.dumps({"llm": "openai", "protocol_version": "0.3", "flags": {}, **man}))
        for x in recs:
            (d / "records" / (x["id"] + ".json")).write_text(json.dumps(x))
    ok = lambda i, cid, t, ns: {"id": i, "status": "rejected_dev", "diagnosis": "no_signal", "thesis": {"name": "n" + i},
                                "paper_cards_cited": [cid], "dev": {"metrics": {"ic_tstat_nw": t, "net_sharpe": ns}}}
    mk("v03_x", [ok("C001", "L01", 0.2, -1.0), ok("C002", "L02", 2.3, 0.5),
                 {"id": "C003", "status": "rejected_thesis", "diagnosis": "unsound_thesis", "thesis": {"name": "dup"}, "paper_cards_cited": ["L01"]}])
    mk("mock_x", [ok("C001", "L03", 3.0, 1.0)], llm="mock")                                   # mock runs never count
    mk("null_x", [ok("C001", "L03", 3.0, 1.0)], flags={"placebo_permute_labels_seed": 1})       # nor null worlds
    h = PC.card_history(r)
    assert set(h) == {"L01", "L02"} and len(h["L01"]) == 2
    cards = [c for c in PC.load() if c["id"] in ("L01", "L02", "L03")]
    assert [PC.outcome_class(c, h) for c in cards] == [2, 1, 0]
    order = [c["id"] for c in PC.select(cards, {}, set(), k=3, seed="s", per_family=9, history=h)]
    assert order == ["L03", "L02", "L01"]
    line = PC.history_line(cards[0], h)
    assert line.startswith("Results here (2 ideas, no signal so far)") and "v03_x C001 t +0.20" in line and "thesis rejected" in line
    assert PC.history_line(cards[2], h) == "Results here: not built on yet."
    only_rej = {"L03": [{"run": "r", "id": "C009", "status": "rejected_thesis", "t": None, "ns": None}]}
    assert "never reached a backtest" in PC.history_line(cards[2], only_rej)
    t = PC.render(cards, 5, history=h)
    assert "Prefer cards not built on yet" in t and "came close" in t
    assert "Results here" not in PC.render(cards, 5)                                            # without history: old text


def test_v03_caveats_updated():
    by = {c["id"]: c for c in PC.load()}
    assert "mkt_vix" in by["L20"]["caveat"] and "not in our data" not in by["L20"]["caveat"]
    assert "sector_ret_1d" in by["L09"]["caveat"] and "mkt_skew" in by["L29"]["caveat"]
