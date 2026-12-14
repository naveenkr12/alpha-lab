from __future__ import annotations
import json
from .features import FEATURE_DICTIONARY, ops_documentation


def scope_text(cfg: dict) -> str:
    s = cfg["scope"]
    h = int(s.get("horizon_days", 1))
    if h > 1:
        return scope_text_multiday(cfg, h)
    return (
        f"TASK: produce a DAILY CROSS-SECTIONAL alpha signal: one score per stock per day; the ranking of scores across stocks on a day "
        f"should predict relative (not absolute) forward returns. Universe: top {s['universe']['size']} liquid US large caps by trailing "
        f"dollar volume (point-in-time). Horizon: {s['horizon_days']} trading day.\n"
        f"TIMING CONTRACT: score[t] may use data through the CLOSE of day t only. Trade at the OPEN of t+1; return label = "
        f"{s['timing']['label']} (open[t+1] -> open[t+2]). Higher score = expected outperformance. "
        f"Portfolio = rank-weighted, dollar-neutral, rebalanced daily; assumed cost {cfg['costs']['one_way_bps']} bps one-way on traded notional.\n"
        f"DATA LIMITS: only the features below (daily adjusted OHLCV-derived). NO fundamentals, news, analyst data, or alternative data. "
        f"No ticker names, dates, or sector codes are visible to your code. Sample: dev {cfg['splits']['dev'][0]}..{cfg['splits']['dev'][1]} "
        f"(you may see dev results); later data is protected."
    )


def scope_text_multiday(cfg: dict, h: int) -> str:
    """Protocol v0.2+: h-day horizon with an overlapping book."""
    s = cfg["scope"]
    return (
        f"TASK: produce a DAILY CROSS-SECTIONAL alpha signal: one score per stock per day; the ranking of scores across stocks on a day "
        f"should predict relative (not absolute) forward returns over the next {h} trading days. Universe: top {s['universe']['size']} liquid "
        f"US large caps by trailing dollar volume (point-in-time). Horizon: {h} trading days.\n"
        f"TIMING CONTRACT: score[t] may use data through the CLOSE of day t only. Trade at the OPEN of t+1; prediction target = "
        f"open[t+1] -> open[t+{1 + h}] ({h}-day return). Higher score = expected outperformance. "
        f"Portfolio = rank-weighted, dollar-neutral, OVERLAPPING: each day 1/{h} of the book is re-formed from that day's scores and each "
        f"tranche is held {h} days, so a score that changes slowly trades little. Assumed cost {cfg['costs']['one_way_bps']} bps one-way on "
        f"traded notional. Slow mechanisms (days to weeks) are what this horizon can test; very fast day-to-day effects mostly wash out.\n"
        + ("DATA LIMITS: only the features below: daily OHLCV-derived stock panels plus market-wide market/macro series, ETF returns and "
           "sector averages. NO fundamentals, news, analyst data, or alternative data. "
           if cfg.get("data", {}).get("extended") else
           "DATA LIMITS: only the features below (daily adjusted OHLCV-derived). NO fundamentals, news, analyst data, or alternative data. ") +
        f"No ticker names, dates, or sector codes are visible to your code. Sample: dev {cfg['splits']['dev'][0]}..{cfg['splits']['dev'][1]} "
        f"(you may see dev results); later data is protected."
    )


def feature_text(cfg: dict | None = None) -> str:
    rows = [f"- f.{d['name']}: {d['meaning']} [{d['unit']}]; available: {d['available']}; missing: {d['missing']}" for d in FEATURE_DICTIONARY]
    out = "FEATURES (panels indexed [date x ticker], accessed as f.<name>):\n" + "\n".join(rows)
    if cfg and cfg.get("data", {}).get("extended"):
        from .features import ext_feature_dictionary
        ext = [f"- f.{d['name']}: {d['meaning']} [{d['unit']}]; available: {d['available']}; missing: {d['missing']}" for d in ext_feature_dictionary()]
        out += ("\nMARKET-WIDE AND SECTOR FEATURES (protocol v0.3; also [date x ticker] panels). Market-wide series have the SAME value for "
                "every stock on a day, so on their own they cannot rank stocks: use them through a stock-specific quantity (e.g. a stock's "
                "trailing ops.ts_corr of its returns with changes in the series = its exposure) or to condition a stock-level signal. "
                "Index levels and macro series are lagged one trading day.\n" + "\n".join(ext))
    return out


CODE_CONTRACT = """CODE CONTRACT (enforced by a static checker + a causality replay; violations invalidate the candidate):
- Provide exactly one function:  def compute_signal(f, ops):  returning a pandas DataFrame [date x ticker] of scores (higher = expected outperformance).
- No imports, no loops, no indexing/subscripts, no string literals (except a docstring), no underscore names. `np` is available but only np.log/sqrt/abs/sign/exp.
- Use features as f.<name>; use time-series/cross-sectional operators as ops.<name>(...). Plain pandas arithmetic (+,-,*,/) between panels is fine.
- Allowed pandas methods on panels: abs, clip, where, mask, fillna, replace, rank(axis=1), mean/std/sum/min/max/median(axis=1) (cross-sectional) , rolling/ewm/expanding(...).<agg>, shift/diff/pct_change with NON-NEGATIVE periods, comparisons.
- FORBIDDEN (look-ahead): negative shifts, centered windows, any statistic over the full time axis (e.g. x.std() without axis=1). Use ops.ts_* for trailing statistics.
- Handle scaling across stocks explicitly (ranks / z-scores), outliers (ops.cs_winsor) and missing data (NaN scores are allowed; do not fill with future info).
OPERATORS:
"""


def hypothesis_system(cfg: dict) -> str:
    return (
        "You are the HYPOTHESIS agent of an equity alpha research team. You propose ONE economically motivated signal idea at a time.\n\n"
        + scope_text(cfg) + "\n\n" + feature_text(cfg) + "\n\n"
        "RULES:\n"
        "1. Every idea needs a mechanism (behavioral, structural/microstructure, or risk-premium), a counterparty (who is on the other side and why "
        "they keep losing), and limits to arbitrage that explain why the edge could persist (costs, capacity, risk, constraints).\n"
        "2. State where the effect should be STRONGER and where it should be ABSENT, and what observation would falsify the thesis.\n"
        "3. Be honest about novelty: if this is a familiar effect (e.g. reversal, momentum, low-vol), say so in known_effect. Do NOT claim discovery.\n"
        "4. Think about turnover and costs up front: a daily-rebalanced strategy pays costs on every unit of turnover.\n"
        "5. Do not repeat or trivially re-word ideas already tried (see RESEARCH MEMORY). Do not flip a failed signal's sign just because it lost money; "
        "a sign change needs a new economic argument.\n"
        "6. If asked to REVISE a candidate, change what the diagnosis says is wrong, keep the economic idea, and say exactly what changes and why.\n"
        "7. You cannot see data. Never invent numbers or results."
        + (HYPOTHESIS_V3_NOTE if cfg.get("llm", {}).get("critic_thesis_prompt") == "v3" else "")
    )


CRITIC_THESIS_V2_RULES = (
    "Check: (a) is there a real economic mechanism and counterparty, or just a plausible-sounding story / data-mined pattern? "
    "(b) is it implementable with ONLY the listed features and the timing contract? (c) is it an exact or near duplicate of an idea already in memory? "
    "(d) is the stated direction actually implied by the stated mechanism? (e) is novelty over-claimed?\n"
    "REJECT only for a DEFECT you can name: the mechanism contradicts or does not imply the stated direction; the 'mechanism' merely restates the "
    "expected pattern; the idea cannot be built from the listed features or needs future information; or it duplicates memory. "
    "Do NOT reject because a hypothesis is unproven, familiar, or because costs MIGHT overwhelm it: whether the edge exists and survives costs is "
    "decided by the deterministic backtest, not by you. Put such concerns in 'cost_assessment' / 'issues' as warnings and still approve. "
    "A thesis that is sound but probably weak should be approved."
)


CRITIC_THESIS_V3_RULES = (      # system revision #27 (F1): duplication is decided by data, not by the critic
    "Check: (a) is there a real economic mechanism and counterparty, or just a plausible-sounding story / data-mined pattern? "
    "(b) can it be built from ONLY the listed features and operators and the timing contract, exactly OR with a reasonable approximation? "
    "(c) is the stated direction actually implied by the stated mechanism? (d) is novelty over-claimed?\n"
    "REJECT only for a DEFECT you can name: the mechanism contradicts or does not imply the stated direction; the 'mechanism' merely restates the "
    "expected pattern; or the idea needs data we do not have or future information.\n"
    "Do NOT reject for similarity to ideas in memory: overlap is checked deterministically AFTER implementation by correlating the actual signal "
    "with every signal already backtested under this protocol, and near-copies are skipped there. Ideas in memory that were only rejected by a "
    "critic were never tested, so they are not evidence against a new idea. Put overlap concerns in 'novelty_assessment' as a warning and approve. "
    "Do NOT reject because one formula step has no exact operator when a reasonable approximation with the listed operators exists: approve and "
    "describe the approximation in 'issues'. Do NOT reject because a hypothesis is unproven, familiar, or because costs MIGHT overwhelm it: the "
    "deterministic backtest decides that. A thesis that is sound but probably weak, or similar to earlier ones, should be approved."
)

HYPOTHESIS_V3_NOTE = (
    "\n8. In RESEARCH MEMORY, ideas marked 'thesis rejected' were never backtested (often only called duplicates): there is no evidence against "
    "them. Ideas that WERE backtested and failed are evidence. Before inventing a complicated variant to look novel, prefer the simplest clean "
    "version of a mechanism you believe in; near-copies of signals already backtested are filtered automatically by correlation."
)


THESIS_FIX_RULES = (
    "\n\nFIXABLE REJECTIONS: if you reject ONLY because (a) the formula's sign or direction contradicts the stated mechanism "
    "(fixable='direction'), or (b) the formula does not express an otherwise sound, non-duplicate mechanism that CAN be built from the "
    "listed features and operators (fixable='formula'), say exactly what to change in fix_instruction. The author gets ONE chance to fix "
    "it and you will review the fixed version. For duplicates, unsound mechanisms, or ideas that need data we do not have, set fixable='no'. "
    "When you approve, set fixable='no' and fix_instruction=''.")


def critic_thesis_system(cfg: dict) -> str:
    """Base critic prompt (v1/v2) plus, only when the protocol asks for it, the operator list (system revision #12) and the
    fixable-rejection rules (system revision #13). With both flags off the text is exactly the earlier one."""
    s = _critic_thesis_system_base(cfg)
    llm = cfg.get("llm", {})
    if llm.get("critic_sees_ops"):
        from .features import ops_documentation as od
        s += ("\n\nOPERATORS THE IMPLEMENTER CAN USE (judge feasibility against these and the features above; e.g. a within-sector "
              "comparison is possible with ops.cs_neutralize_sector" + (", and market / sector average returns are features" if cfg.get("data", {}).get("extended") else "")
              + "):\n" + od())
    if llm.get("thesis_fix"):
        s += THESIS_FIX_RULES
    return s


def _critic_thesis_system_base(cfg: dict) -> str:
    if cfg.get("llm", {}).get("critic_thesis_prompt", "v1") == "v3":
        return ("You are the CRITIC agent. You review a proposed signal thesis BEFORE any code is written. Be specific and brief.\n\n"
                + scope_text(cfg) + "\n\n" + feature_text(cfg) + "\n\n" + CRITIC_THESIS_V3_RULES)
    if cfg.get("llm", {}).get("critic_thesis_prompt", "v1") == "v2":
        return ("You are the CRITIC agent. You review a proposed signal thesis BEFORE any code is written. Be specific and brief.\n\n"
                + scope_text(cfg) + "\n\n" + feature_text(cfg) + "\n\n" + CRITIC_THESIS_V2_RULES)
    return (
        "You are the CRITIC agent. You review a proposed signal thesis BEFORE any code is written. Be skeptical, specific and brief.\n\n"
        + scope_text(cfg) + "\n\n" + feature_text(cfg) + "\n\n"
        "Check: (a) is there a real economic mechanism and counterparty, or just a plausible-sounding story / data-mined pattern? "
        "(b) is it implementable with ONLY the listed features and the timing contract? (c) is it a duplicate of an idea already tried? "
        "(d) would costs at daily rebalancing likely overwhelm it? (e) is novelty over-claimed?\n"
        "Verdict 'approve' only if mechanism, feasibility and non-duplication are acceptable. Otherwise 'reject' with concrete reasons. "
        "Never approve a thesis whose mechanism is merely a restatement of the expected pattern."
    )


SIMPLE_CODE_HINT = (
    "\n\nCOMPLEXITY LIMIT (hard gate): the static checker rejects code over {N} AST nodes. Every name, attribute (f.x, ops.y), call, "
    "number, comparison and arithmetic step counts; the docstring counts too. {N} nodes is roughly {LINES} SHORT lines. Build the core of the idea "
    "with 2-4 operator steps; leave out optional filters, extra residualizations and safety conditions. If a previous attempt failed with "
    "'Too complex', REMOVE steps (keep the single most important transformation), do not just merge lines.")


def _simple_code_hint(cfg: dict) -> str:
    """The hint states the REAL node limit from the config (revision #19: read from the gate instead of a hardcoded number)."""
    n = int(cfg["gates"]["dev"]["max_complexity_nodes"])
    return SIMPLE_CODE_HINT.replace("{N}", str(n)).replace("{LINES}", f"{round(n / 25)}-{round(n / 17)}")


def implement_system(cfg: dict) -> str:
    from .features import ops_documentation as od
    hint = _simple_code_hint(cfg) if cfg.get("llm", {}).get("simple_code_hint") else ""
    if cfg.get("llm", {}).get("repair_empty_output"):
        hint += ("\n\nCROSS-SECTIONAL MEANS: never write `x - x.mean(axis=1)` or `x / x.mean(axis=1)`: pandas aligns the per-date Series "
                 "with the ticker columns and the result is all NaN. Use ops.cs_demean(x), ops.cs_zscore(x) or ops.cs_rank(x).")
    return (
        "You are the IMPLEMENTATION agent. You translate an approved thesis into a single Python function `compute_signal(f, ops)`.\n\n"
        + scope_text(cfg) + "\n\n" + feature_text(cfg) + "\n\n" + CODE_CONTRACT + od() + "\n\n"
        "Keep the code short and readable (<= ~25 lines). The formula in your explanation must match the code exactly (same sign, same windows, "
        "same normalization). If given an ERROR from a previous attempt, fix exactly that problem without changing the thesis. "
        "Write in the docstring a one-line description of the formula." + hint
    )


def critic_results_system(cfg: dict) -> str:
    return (
        "You are the CRITIC agent reviewing backtest evidence on the DEVELOPMENT sample for one candidate signal. All numbers were computed by "
        "deterministic code; never invent or recompute numbers, only interpret them. Be skeptical: look for leakage-like symptoms "
        "(implausibly high IC/Sharpe), concentration in one year, dependence on illiquid names, cost sensitivity, and whether the evidence "
        "supports the STATED thesis (including where it said the effect should be stronger/absent).\n"
        "diagnosis must be one of: promising, no_signal, wrong_sign, cost_kill, unstable_across_years, sector_exposure, low_coverage, thesis_contradicted.\n"
        "recommendation: 'retain_for_validation' only if gates passed and nothing suspicious; 'revise' only if a specific, thesis-consistent change could fix "
        "the diagnosed problem; otherwise 'reject'. Gate pass/fail is decided by code, you cannot override it."
    )


# ---------------- JSON schemas (OpenAI strict mode: all fields required, additionalProperties false) ----------------
def _obj(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


S = {"type": "string"}
THESIS_SCHEMA = {"name": "thesis", "schema": _obj({
    "name": S, "thesis": S, "counterparty_and_limits": S, "direction_statement": S,
    "horizon_days": {"type": "integer"}, "stronger_where": S, "weaker_or_absent_where": S, "falsified_if": S,
    "expected_turnover": {"type": "string", "enum": ["low", "medium", "high"]}, "cost_sensitivity": S,
    "known_effect": S, "formula_description": S, "features_needed": {"type": "array", "items": S},
    "revision_of": S, "revision_reason": S})}
CRITIC_THESIS_SCHEMA = {"name": "critic_thesis", "schema": _obj({
    "verdict": {"type": "string", "enum": ["approve", "reject"]}, "mechanism_assessment": S, "novelty_assessment": S,
    "feasibility_assessment": S, "cost_assessment": S, "issues": {"type": "array", "items": S}})}
CRITIC_THESIS_FIX_SCHEMA = {"name": "critic_thesis", "schema": _obj({**CRITIC_THESIS_SCHEMA["schema"]["properties"],
    "fixable": {"type": "string", "enum": ["no", "direction", "formula"]}, "fix_instruction": S})}
IMPLEMENT_SCHEMA = {"name": "implementation", "schema": _obj({
    "code": S, "formula_explanation": S, "normalization_and_missing_rules": S, "assumptions": S})}
CRITIC_RESULTS_SCHEMA = {"name": "critic_results", "schema": _obj({
    "assessment": S, "diagnosis": {"type": "string", "enum": ["promising", "no_signal", "wrong_sign", "cost_kill", "unstable_across_years",
                                                                   "sector_exposure", "low_coverage", "thesis_contradicted"]},
    "thesis_supported": {"type": "string", "enum": ["yes", "partly", "no"]}, "suspicious_flags": {"type": "array", "items": S},
    "recommendation": {"type": "string", "enum": ["retain_for_validation", "revise", "reject"]},
    "revision_suggestion": S, "lesson": S})}


def j(x) -> str:
    return json.dumps(x, indent=1, default=str)


def single_system(cfg: dict) -> str:
    from .features import ops_documentation as od
    return (hypothesis_system(cfg).replace("HYPOTHESIS agent of an equity alpha research team. You propose ONE economically motivated signal idea at a time.",
            "SINGLE research agent. In ONE response you propose ONE economically motivated signal idea AND implement it. Critique your own idea "
            "honestly before answering (mechanism, counterparty, novelty, costs) - there is no separate critic.")
            + "\n\n" + CODE_CONTRACT + od() + "\n\nThe code must match the formula exactly. If given an ERROR from a previous attempt, fix exactly that problem.")


SINGLE_SCHEMA = {"name": "single", "schema": _obj({**THESIS_SCHEMA["schema"]["properties"], **IMPLEMENT_SCHEMA["schema"]["properties"]})}
THESIS_KEYS = list(THESIS_SCHEMA["schema"]["properties"])
IMPL_KEYS = list(IMPLEMENT_SCHEMA["schema"]["properties"])
