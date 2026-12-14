"""MOCK LLM: scripted outputs so the orchestration, validators, backtester and reporting can be exercised offline.
Everything produced here is LABELLED `mock_scripted` in the records. It is NOT evidence of autonomous LLM performance.
Some scenarios are deliberately INJECTED failures (leak, typo, unsound thesis, duplicate) to test detection + diagnosis."""
from __future__ import annotations
from .llm import LLMResult


def T(name, thesis, counter, direction, strong, weak, falsified, turn, cost, known, formula, feats, rev_of="", rev_reason=""):
    return dict(name=name, thesis=thesis, counterparty_and_limits=counter, direction_statement=direction, horizon_days=1,
                stronger_where=strong, weaker_or_absent_where=weak, falsified_if=falsified, expected_turnover=turn,
                cost_sensitivity=cost, known_effect=known, formula_description=formula, features_needed=feats,
                revision_of=rev_of, revision_reason=rev_reason)


REV5 = '''def compute_signal(f, ops):
    """5-day reversal: recent losers rank higher"""
    r5 = ops.ret(f.close, 5)
    return ops.cs_rank(-ops.cs_winsor(r5))
'''
REV10_SMOOTH = '''def compute_signal(f, ops):
    """10-day reversal smoothed with a 5-day linear decay to cut turnover"""
    r10 = ops.ret(f.close, 10)
    return ops.cs_rank(ops.ts_decay_linear(-r10, 5))
'''
GAP_LEAK = '''def compute_signal(f, ops):
    """INJECTED TEST: gap normalised by FULL-SAMPLE std (look-ahead)"""
    g = f.overnight_ret / f.overnight_ret.std()
    return ops.cs_rank(-g)
'''
GAP_FIX = '''def compute_signal(f, ops):
    """Fade overnight gaps that are large relative to the stock's own trailing 20d gap history"""
    return ops.cs_rank(-ops.ts_zscore(f.overnight_ret, 20))
'''
VOLSHOCK_TYPO = '''def compute_signal(f, ops):
    """INJECTED TEST: typo in operator name"""
    vol_z = ops.ts_zscor(f.volume, 20)
    return ops.cs_rank(vol_z.clip(lower=0)) * ops.cs_rank(-f.ret_1d)
'''
VOLSHOCK = '''def compute_signal(f, ops):
    """Fade yesterday's return when volume spiked vs its own 20d history"""
    vol_z = ops.ts_zscore(f.volume, 20)
    return ops.cs_rank(vol_z.clip(lower=0)) * ops.cs_rank(-f.ret_1d)
'''
REV5_SUM = '''def compute_signal(f, ops):
    """Losers over the last five sessions rebound (sum of daily returns)"""
    return ops.cs_rank(-ops.ts_sum(f.ret_1d, 5))
'''
LOWVOL = '''def compute_signal(f, ops):
    """Low-volatility: lower 60d realized vol ranks higher"""
    return ops.cs_rank(-ops.ts_std(f.ret_1d, 60))
'''
MOM = '''def compute_signal(f, ops):
    """12-1 momentum"""
    return ops.cs_rank(ops.ret(ops.delay(f.close, 21), 231))
'''
INTRA = '''def compute_signal(f, ops):
    """Intraday strength persists: 3-day mean of close-vs-open return"""
    return ops.cs_rank(ops.ts_mean(f.intraday_ret, 3))
'''

SCENARIOS = [
    dict(origin="mock: classic known effect (cost-sensitive)", codes=[REV5], flaw=None, thesis=T(
        "short_term_reversal_5d",
        "Liquidity demanders (forced sellers, impatient retail) push prices away from fundamental value over a few days; liquidity providers who absorb the flow are paid as prices revert.",
        "Other side: impatient sellers/buyers paying for immediacy. Persists because providing liquidity requires capital, inventory risk and turnover costs.",
        "Higher score = larger 5-day loss (expected rebound)", "Stocks with elevated volume or sharp moves; smaller/less liquid names",
        "Low-volatility megacaps, and around earnings (news-driven moves do not revert)", "No positive rank IC on the dev sample, or edge entirely consumed by costs",
        "high", "Daily rebalancing on a 5-day signal turns over a lot; costs may dominate", "short-term reversal (Jegadeesh 1990, Lehmann 1990)",
        "score = cross-sectional rank of minus the winsorized 5-day return", ["close"])),
    dict(origin="INJECTED: look-ahead bug in first code attempt (full-sample std)", codes=[GAP_LEAK, GAP_FIX], flaw=None, thesis=T(
        "overnight_gap_fade",
        "Overnight gaps are partly driven by thin pre-market liquidity and sentiment overshoot; after unusually large gaps the move partially reverses.",
        "Other side: traders chasing the gap at the open. Persists due to limited arbitrage capital at the open and costs.",
        "Higher score = gap more negative than usual (expected rebound)", "Stocks with large gaps without matching volume expansion",
        "Gaps caused by earnings or major news", "Rank IC <= 0 on dev, or IC only in high-news names", "high",
        "Open-to-open holding captures part of the gap; turnover high", "gap reversal / overnight-intraday reversal literature",
        "score = cross-sectional rank of minus the 20d z-score of the overnight return", ["overnight_ret"])),
    dict(origin="INJECTED: unsound thesis (should be rejected before any code)", codes=['def compute_signal(f, ops):\n    """Rank of raw share price"""\n    return ops.cs_rank(f.close_raw)\n'], flaw="unsound", thesis=T(
        "high_nominal_price_premium",
        "Stocks with a higher nominal share price outperform because a high price signals quality to investors.",
        "Other side: investors who prefer low-priced stocks. No further explanation.", "Higher score = higher raw share price",
        "All stocks", "None stated", "Never falsified", "low", "Low turnover",
        "none claimed", "score = cross-sectional rank of raw close price", ["close_raw"])),
    dict(origin="INJECTED: typo in operator name in first code attempt", codes=[VOLSHOCK_TYPO, VOLSHOCK], flaw=None, thesis=T(
        "volume_shock_reversal",
        "Price moves on abnormal volume are more likely liquidity-driven than information-driven, so they revert more than low-volume moves.",
        "Other side: liquidity demanders on high-volume days; edge limited by inventory risk and costs.",
        "Higher score = yesterday's loser on abnormal volume", "Large abnormal volume on no news", "News/earnings days", "IC of the interaction not above plain 1-day reversal",
        "high", "High daily turnover", "volume-conditioned reversal (Campbell, Grossman, Wang 1993)",
        "score = rank(max(volume z-score, 0)) * rank(minus 1-day return)", ["volume", "ret_1d"])),
    dict(origin="INJECTED: reworded duplicate of short_term_reversal_5d", codes=[REV5_SUM], flaw=None, thesis=T(
        "loser_rebound_five_sessions",
        "Stocks that fell over the last five sessions rebound as liquidity providers are compensated.",
        "Other side: impatient sellers.", "Higher score = bigger 5-session loss", "Volatile names", "Quiet megacaps", "No rebound on dev",
        "high", "High turnover", "short-term reversal", "score = rank of minus the 5-day sum of daily returns", ["ret_1d"])),
    dict(origin="mock: classic known effect (expected weak in this universe)", codes=[LOWVOL], flaw=None, thesis=T(
        "low_volatility_60d",
        "Leverage-constrained and lottery-seeking investors overpay for high-volatility stocks, so low-volatility stocks earn higher risk-adjusted returns.",
        "Other side: leverage-constrained investors bidding up high-beta/lottery stocks; arbitrage limited by benchmarking and leverage.",
        "Higher score = lower 60d realized vol", "Periods of retail speculation", "Crash/high-vol-rally regimes", "Rank IC <= 0 in dev", "low", "Low turnover",
        "low-volatility anomaly (Ang et al. 2006; Frazzini-Pedersen 2014)", "score = rank of minus 60d std of daily returns", ["ret_1d"])),
    dict(origin="mock: classic known effect", codes=[MOM], flaw=None, thesis=T(
        "momentum_12_1",
        "Investors underreact to information and herd, so past winners continue to outperform over months.",
        "Other side: slow-to-update investors. Persists due to crash risk and costs.", "Higher score = higher 12-1 month return",
        "Information-poor stocks", "After sharp market reversals", "Rank IC <= 0 in dev", "low", "Low turnover; but 1-day horizon is mismatched with a monthly signal",
        "price momentum (Jegadeesh-Titman 1993)", "score = rank of return from t-252 to t-21", ["close"])),
    dict(origin="mock: plausible intraday persistence idea", codes=[INTRA], flaw=None, thesis=T(
        "intraday_strength_persistence",
        "Informed buying during the session is not fully absorbed by the close; stocks that closed strong vs their own open continue next day.",
        "Other side: slower participants who trade later; limited by costs and fast information diffusion.",
        "Higher score = stronger recent close-vs-open performance", "Names with institutional order splitting", "Highly efficient megacaps",
        "Rank IC <= 0 in dev", "high", "High turnover", "intraday momentum (Gao et al. 2018, index-level)", "score = rank of 3-day mean of close/open-1", ["intraday_ret"])),
]
REVISIONS = {"short_term_reversal_5d": dict(origin="mock: scripted revision for cost", code=REV10_SMOOTH, thesis=T(
    "short_term_reversal_10d_smoothed",
    "Same liquidity-provision mechanism, but a smoother, slower signal to cut turnover so that the edge is not consumed by costs.",
    "Same as parent: impatient flow; slower signal reduces cost drag.", "Higher score = larger smoothed 10-day loss",
    "Same as parent", "Same as parent", "Net Sharpe still <= 0 after the turnover reduction", "medium", "Turnover should fall materially vs parent",
    "short-term reversal", "score = rank of 5-day linear-decay average of minus the 10-day return", ["close"],
    rev_of="short_term_reversal_5d", rev_reason="Parent had positive gross but negative net performance: turnover too high. Smooth and lengthen."))}


class MockLLM:
    name = "mock"

    def __init__(self):
        self.i_new = 0

    def origin_of(self, name):
        sc = next((s for s in SCENARIOS if s["thesis"]["name"] == name), None)
        if sc: return "mock_scripted | " + sc["origin"]
        return "mock_scripted | " + REVISIONS.get(next((k for k, v in REVISIONS.items() if v["thesis"]["name"] == name), ""), {}).get("origin", "?")

    def complete_json(self, role, system, user, schema, ctx=None) -> LLMResult:
        ctx = ctx or {}
        if role == "hypothesis":
            if ctx.get("mode") == "revise" and ctx["parent_name"] in REVISIONS:
                out = REVISIONS[ctx["parent_name"]]["thesis"]
            else:
                out = SCENARIOS[min(self.i_new, len(SCENARIOS) - 1)]["thesis"]; self.i_new += 1
        elif role == "critic_thesis":
            th = ctx["thesis"]; sc = next((s for s in SCENARIOS if s["thesis"]["name"] == th["name"]), None)
            if sc and sc["flaw"]:
                out = dict(verdict="reject", mechanism_assessment="[MOCK critic] Mechanism is a restatement of the expected pattern; share price level is an arbitrary scale (splits), no counterparty or limit to arbitrage.",
                           novelty_assessment="Not a recognised effect.", feasibility_assessment="Implementable but meaningless.",
                           cost_assessment="n/a", issues=["unsupported mechanism", "no counterparty", "unfalsifiable"])
            else:
                out = dict(verdict="approve", mechanism_assessment="[MOCK critic] Mechanism and counterparty are stated and plausible.",
                           novelty_assessment="Known effect, honestly labelled." if th["known_effect"] != "none claimed" else "n/a",
                           feasibility_assessment="Implementable with listed features.",
                           cost_assessment=f"Expected turnover {th['expected_turnover']}.", issues=[])
        elif role == "single":
            if ctx.get("mode") == "repair":
                name = ctx["thesis_name"]
                th = next((x["thesis"] for x in SCENARIOS if x["thesis"]["name"] == name), None) or REVISIONS[next(k for k, v in REVISIONS.items() if v["thesis"]["name"] == name)]["thesis"]
                impl = self.complete_json("implement", system, user, schema, ctx).parsed
                out = {**th, **impl}
            else:
                th = self.complete_json("hypothesis", system, user, schema, ctx).parsed
                impl = self.complete_json("implement", system, user, schema, {"thesis_name": th["name"], "attempt": 1}).parsed
                out = {**th, **impl}
        elif role == "implement":
            name = ctx["thesis_name"]
            sc = next((s for s in SCENARIOS if s["thesis"]["name"] == name), None)
            codes = sc["codes"] if sc else [REVISIONS[k]["code"] for k in REVISIONS if REVISIONS[k]["thesis"]["name"] == name]
            code = codes[min(ctx["attempt"] - 1, len(codes) - 1)]
            out = dict(code=code, formula_explanation="[MOCK implementation] see thesis.formula_description", normalization_and_missing_rules="cross-sectional rank; NaN where inputs are NaN", assumptions="none")
        elif role == "critic_results":
            b = ctx["bundle"]; g = b["gates_dev"]; dg = b["rule_based_diagnosis"]
            passed = g["passed"]
            has_rev = b["thesis"]["name"] in REVISIONS
            rec = "retain_for_validation" if passed else ("revise" if (dg == "cost_kill" and has_rev) else "reject")
            out = dict(assessment=f"[MOCK critic: rule-based text] diagnosis={dg}; failed gates={g['failed']}", diagnosis=dg,
                       thesis_supported="yes" if passed else ("partly" if dg == "cost_kill" else "no"), suspicious_flags=[],
                       recommendation=rec,
                       revision_suggestion="Reduce turnover (longer window and smoothing) while keeping the same mechanism." if rec == "revise" else "",
                       lesson=f"Diagnosed as {dg} on dev sample.")
        else:
            raise ValueError(role)
        txt = str(out)
        return LLMResult(out, tokens_in=len(user) // 4 + len(system) // 4, tokens_out=len(txt) // 4, raw=txt, model="mock")
