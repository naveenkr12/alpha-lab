"""v0.2 additions: intraday cost arithmetic, LLM cost-safety policy (fake client, no network), soft LLM failures, human gate, manifest."""
import json, time, types, pathlib
import numpy as np, pandas as pd, pytest
from alpha_lab.config import load_config, cache_dir, ROOT
from alpha_lab.backtest import traded_notional
from alpha_lab import llm as L

HAVE_DATA = (cache_dir(load_config()) / "panel_close.parquet").exists()
needs_data = pytest.mark.skipif(not HAVE_DATA, reason="no cached data")


# ---------------------------------------------------------------- costs
def test_traded_notional_open_to_open_vs_intraday():
    W = pd.DataFrame(np.tile([-0.5, 0.5], (5, 1)))          # constant book
    assert traded_notional(W, "open_to_open").iloc[1:].eq(0).all()        # carried positions do not trade
    assert np.allclose(traded_notional(W, "open_to_close"), 2.0)          # intraday: entry + exit every day
    with pytest.raises(ValueError):
        traded_notional(W, "close_to_close")


# ---------------------------------------------------------------- fake OpenAI client
class _Msg:  # minimal shape of chat.completions responses
    def __init__(self, content, refusal=None): self.content, self.refusal = content, refusal
class _Ch:
    def __init__(self, content, finish="stop", refusal=None): self.message, self.finish_reason = _Msg(content, refusal), finish
class _Resp:
    def __init__(self, content, tin=100, tout=50, finish="stop", refusal=None):
        self.choices = [_Ch(content, finish, refusal)]; self.usage = types.SimpleNamespace(prompt_tokens=tin, completion_tokens=tout)
class RateLimitError(Exception): pass


class FakeClient:
    def __init__(self, script):
        self.script, self.calls = list(script), 0
        self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=self._create))
    def _create(self, **kw):
        self.calls += 1
        x = self.script.pop(0)
        if isinstance(x, Exception): raise x
        return x


def make_llm(script, cap=400_000, max_out=1000):
    o = L.OpenAILLM.__new__(L.OpenAILLM)
    o.client = FakeClient(script); o.models = {"hypothesis": "m"}; o.max_out = max_out; o.cap = cap
    o.committed = 0; o.audit_path = None; o.max_rate_retries = 2
    return o

SCHEMA = {"name": "x", "schema": {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a"], "additionalProperties": False}}


def test_llm_success_and_accounting():
    o = make_llm([_Resp('{"a":"1"}', 120, 30)])
    r = o.complete_json("hypothesis", "sys", "user", SCHEMA)
    assert r.parsed == {"a": "1"} and (r.tokens_in, r.tokens_out) == (120, 30) and o.committed == 150


def test_llm_reservation_blocks_call_before_dispatch():
    o = make_llm([_Resp('{"a":"1"}')], cap=500, max_out=1000)
    with pytest.raises(L.BudgetExceeded):
        o.complete_json("hypothesis", "sys", "user", SCHEMA)
    assert o.client.calls == 0                                              # nothing was sent


def test_llm_ambiguous_failure_is_not_retried():
    o = make_llm([TimeoutError("read timeout"), _Resp('{"a":"1"}')])
    with pytest.raises(L.LLMError) as ei:
        o.complete_json("hypothesis", "sys", "user", SCHEMA)
    assert ei.value.kind == "ambiguous" and o.client.calls == 1


def test_llm_rate_limit_is_retried_then_succeeds(monkeypatch):
    monkeypatch.setattr(L.time, "sleep", lambda s: None)
    o = make_llm([RateLimitError("429"), _Resp('{"a":"1"}')])
    assert o.complete_json("hypothesis", "sys", "user", SCHEMA).parsed == {"a": "1"} and o.client.calls == 2


def test_llm_truncated_and_bad_json_still_account_tokens():
    o = make_llm([_Resp('{"a":', 100, 1000, finish="length"), _Resp("not json", 100, 20)])
    with pytest.raises(L.LLMError) as e1: o.complete_json("hypothesis", "s", "u", SCHEMA)
    with pytest.raises(L.LLMError) as e2: o.complete_json("hypothesis", "s", "u", SCHEMA)
    assert e1.value.kind == "truncated" and e2.value.kind == "bad_json" and o.committed == 100 + 1000 + 100 + 20


def test_llm_audit_file_has_no_key(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-SECRET-TEST")
    o = make_llm([_Resp('{"a":"1"}')]); o.audit_path = tmp_path / "a.jsonl"
    o.complete_json("hypothesis", "sys", "user", SCHEMA)
    txt = o.audit_path.read_text()
    assert "sk-SECRET-TEST" not in txt and json.loads(txt.splitlines()[0])["status"] == "ok"


# ---------------------------------------------------------------- orchestrator integration
class Flaky:
    """Wraps MockLLM; raises LLMError on the chosen call numbers (INJECTED failure for tests)."""
    name = "mock"
    def __init__(self, inner, fail_on):
        self.inner, self.fail_on, self.n = inner, set(fail_on), 0
    def __getattr__(self, k): return getattr(self.inner, k)
    def complete_json(self, *a, **kw):
        self.n += 1
        if self.n in self.fail_on:
            raise L.LLMError("injected failure", 10, 5, kind="truncated")
        return self.inner.complete_json(*a, **kw)


@needs_data
def test_llm_failure_is_soft_and_billed_tokens_counted():
    from alpha_lab.orchestrator import Orchestrator
    from alpha_lab.mock import MockLLM
    orch = Orchestrator(load_config(), Flaky(MockLLM(), fail_on=[2]), f"test_flaky_{int(time.time())}")
    s = orch.run(max_new_ideas=3)
    st = [c["status"] for c in orch.store.candidates.values()]
    assert "llm_error" in st and len(st) >= 3 and s["n_candidates"] >= 3      # run continued past the failure
    assert s["budget"]["tokens_total"] >= 15                                   # 10+5 billed tokens of the failed call were accounted


@needs_data
def test_three_consecutive_llm_failures_stop_run():
    from alpha_lab.orchestrator import Orchestrator
    from alpha_lab.mock import MockLLM
    orch = Orchestrator(load_config(), Flaky(MockLLM(), fail_on=range(1, 50)), f"test_allfail_{int(time.time())}")
    s = orch.run(max_new_ideas=8)
    assert s["stop_reason"] == "3 consecutive LLM failures" and s["n_candidates"] == 3


@needs_data
def test_manifest_written_with_fingerprints():
    from alpha_lab.orchestrator import Orchestrator
    from alpha_lab.mock import MockLLM
    orch = Orchestrator(load_config(), MockLLM(), f"test_manifest_{int(time.time())}")
    orch.run(max_new_ideas=1)
    m = json.load(open(orch.store.dir / "manifest.json"))
    assert len(m["data_fingerprint"]) == 16 and m["eval_code_version"] and m["provenance"]["source"] and m["holdout_loaded_by_research_loop"] is False


@needs_data
def test_human_gate_blocks_validation_until_approved():
    from alpha_lab.orchestrator import Orchestrator
    from alpha_lab.mock import MockLLM
    from alpha_lab import review
    cfg = load_config()
    cfg["gates"]["dev"].update(min_ic_tstat_nw=0.5, min_net_sharpe=-99.0, max_mean_daily_turnover=2.0)   # relaxed: let candidates reach the gate
    cfg["human_review"]["require_approval_before_validation"] = True
    rid = f"test_human_{int(time.time())}"
    orch = Orchestrator(cfg, MockLLM(), rid)
    s = orch.run(max_new_ideas=4)
    assert s["budget"]["val_accesses"] == 0                                   # nothing validated without a human
    q = review.queue(rid)
    assert q, "expected at least one candidate waiting for approval"
    a, b = q[0]["id"], (q[1]["id"] if len(q) > 1 else None)
    review.decide(rid, a, "approve", "thesis is coherent")
    if b: review.decide(rid, b, "reject", "mechanism not credible")
    out = dict(review.validate_approved(cfg, rid))
    recs = review.load_records(rid)
    assert recs[a]["status"] in ("retained_for_further_research", "rejected_validation") and recs[a]["human_review"]["decision"] == "approve"
    if b: assert recs[b]["status"] == "rejected_by_human" and "validation" not in recs[b]
    assert json.load(open(review._run_dir(rid) / "summary.json"))["budget"]["val_accesses"] == 1
    with pytest.raises(SystemExit):
        review.decide(rid, a, "approve", "again")                              # already decided/validated: no longer awaiting


def test_holdout_refuses_in_dev_copy():
    if not ROOT.name.endswith("_dev"):
        pytest.skip("only meaningful in the dev copy")
    from alpha_lab import holdout
    with pytest.raises(SystemExit) as e:
        holdout.run_final(load_config(), "x", "C001", holdout.CONFIRM)
    assert "LIVE folder" in str(e.value)


def test_environment_errors_are_not_blamed_on_the_candidate():
    from alpha_lab.orchestrator import classify_vet_failure
    assert classify_vet_failure("exec_error", "OSError: [Errno 28] No space left on device") == "environment_error"
    assert classify_vet_failure("exec_error", "NameError: foo") == "coding_bug"


@needs_data
def test_compare_reports_system_metrics_and_mock_warning():
    from alpha_lab.orchestrator import Orchestrator
    from alpha_lab.mock import MockLLM
    from alpha_lab import compare
    ids = []
    for wf in ("multi_agent", "single_agent"):
        rid = f"test_cmp_{wf}_{int(time.time())}"; ids.append(rid)
        Orchestrator(load_config(), MockLLM(), rid, label=wf).run(max_new_ideas=4)
    m = compare.system_metrics(ids[0])
    assert m["ideas"] >= 4 and m["look_ahead_attempts_caught"] >= 1 and m["tokens"] > 0
    txt = compare.compare(ids)
    assert "NOT evidence about LLM behaviour" in txt and "multi_agent" in txt and "single_agent" in txt


@needs_data
def test_time_sliced_resume_matches_uninterrupted_run():
    """Resume must reproduce the same statuses as one straight run (state: records, budget, fingerprints, revision bookkeeping)."""
    from alpha_lab.orchestrator import Orchestrator
    from alpha_lab.mock import MockLLM
    cfg = load_config()
    straight = Orchestrator(cfg, MockLLM(), f"test_straight_{int(time.time())}")
    straight.run(max_new_ideas=5)
    want = [(c["id"], c["status"]) for c in straight.store.candidates.values()]
    llm, rid, calls = MockLLM(), f"test_sliced_{int(time.time())}", 0
    first = True
    while True:
        o = Orchestrator(cfg, llm, rid)
        out = o.run(max_new_ideas=5, slice_seconds=0, resume=not first)
        first, calls = False, calls + 1
        if not out.get("paused") or calls > 20:
            break
    got = [(c["id"], c["status"]) for c in o.store.candidates.values()]
    assert calls >= 4 and got == want


def test_critic_v2_prompt_does_not_ask_for_cost_speculation_and_bench_is_balanced():
    from alpha_lab import prompts as P, critic_bench
    cfg = load_config(); assert cfg["llm"]["critic_thesis_prompt"] == "v2"
    v2 = P.critic_thesis_system(cfg)
    cfg["llm"]["critic_thesis_prompt"] = "v1"; v1 = P.critic_thesis_system(cfg)
    assert "costs at daily rebalancing likely overwhelm" in v1 and "costs at daily rebalancing likely overwhelm" not in v2
    cs = critic_bench.cases()
    assert sum(1 for c in cs if c[1] == "sound") == 3 and sum(1 for c in cs if c[1] == "unsound") == 4


def test_memory_summary_survives_null_metrics_after_resume():
    """Regression: NaN metrics are stored as null; a resumed run formatted None and crashed (found in the ablation no-critic arm)."""
    from alpha_lab.orchestrator import _nf
    assert _nf(None, "+.4f") == "nan" and _nf(0.0123, "+.4f") == "+0.0123"


def test_report_formats_null_metrics():
    from alpha_lab.report import _denull
    import math
    d = _denull({"a": None, "b": [1.0, None], "c": {"x": None, "y": 2}})
    assert math.isnan(d["a"]) and math.isnan(d["b"][1]) and math.isnan(d["c"]["x"]) and d["c"]["y"] == 2


@needs_data
def test_null_label_market_destroys_signal_but_keeps_distribution():
    from alpha_lab.backtest import Market, evaluate
    from alpha_lab.placebo import NullLabelMarket
    cfg = load_config(); real = Market(cfg, cfg["splits"]["validation"][1])
    cfg2 = load_config(); cfg2["placebo"] = {"permute_labels_seed": 3}
    null = NullLabelMarket(cfg2, cfg2["splits"]["validation"][1])
    a, b = real.labels.iloc[500].dropna().sort_values().to_numpy(), null.labels.iloc[500].dropna().sort_values().to_numpy()
    assert np.allclose(a, b)                                              # same cross-sectional distribution (a permutation)
    assert not np.allclose(real.labels.iloc[500].fillna(0).to_numpy(), null.labels.iloc[500].fillna(0).to_numpy())
    assert null.labels.isna().equals(real.labels.isna())                  # NaN pattern unchanged
    # deterministic given the seed
    null2 = NullLabelMarket(cfg2, cfg2["splits"]["validation"][1]); assert np.allclose(null.labels.fillna(0), null2.labels.fillna(0))
    # a 'perfect' signal in the real world has IC ~ 1 on dev; against permuted labels it is noise
    sig_real = real.labels.shift(0)
    ic_real = evaluate(real, sig_real, "dev", fast=True)["metrics"]["ic_mean"]
    ic_null = evaluate(null, sig_real, "dev", fast=True)["metrics"]["ic_mean"]
    assert ic_real > 0.9 and abs(ic_null) < 0.02
