"""Push ONE human-seeded idea (the placebo-search OVX lead) through the real pipeline: thesis critic, sandbox, dev gates, validation, results critic.
Hypothesis + implementation are scripted (labelled `human_seeded`); critics are the real model. Records are NOT forged - gates decide.
Usage: python tools/seeded_run.py <run_id> [--resume]"""
import sys, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from alpha_lab.config import load_config
from alpha_lab.llm import OpenAILLM, LLMResult
from alpha_lab.orchestrator import Orchestrator

CODE = '''def compute_signal(f, ops):
    """Stocks whose volume co-moves with FALLING oil-implied vol (OVX) over 120d rank higher"""
    dovx = ops.delta(f["mkt_ovx"], 1)
    return ops.cs_rank(-1 * ops.ts_corr(f["volume"], dovx, 120))
'''
THESIS = dict(
    name="volume_ovx_hedging_demand_120d",
    thesis="Stocks whose raw trading activity is systematically tied to oil-implied-volatility shocks (activity rises on days after OVX jumps) are the names investors use to hedge or express oil/macro fear. Persistent hedging demand is paid for through an insurance-like premium: such stocks are overpriced and earn lower subsequent returns, while stocks whose activity is unrelated to or moves against OVX shocks earn higher returns. The measure is unsigned (it does not claim the flow is selling); it identifies where oil-fear-driven demand is concentrated.",
    counterparty_and_limits="Other side: hedgers and fear-driven participants who pay for protection/immediacy in oil-sensitive stocks. Persists because absorbing that demand requires bearing oil-vol risk; limited by costs, regime dependence (needs OVX variation) and crowding.",
    direction_statement="Higher score = lower 120d correlation between volume and daily change in OVX (expected outperformance over the next 5 trading days; high co-movement = hedging-demand stock expected to underperform)",
    horizon_days=5, stronger_where="Oil-sensitive and cyclical names; periods of oil-vol turbulence", weaker_or_absent_where="Defensive names insensitive to oil; calm-oil regimes",
    falsified_if="Rank IC <= 0 on dev, or the edge vanishes when OVX is replaced by orthogonal-to-VIX OVX or is explained entirely by energy-sector or beta exposure",
    expected_turnover="medium", cost_sensitivity="Slow 120d rolling statistic; turnover moderate", known_effect="none claimed (found by placebo expression search; selection-biased)",
    formula_description="score = cross-sectional rank of minus the 120d rolling correlation between raw volume and the 1-day change in the mkt_ovx panel series (which is itself lagged one trading day, so volume at t is paired with the OVX change of the prior session); raw volume level, not a surge measure", features_needed=["volume", "mkt_ovx"])


class Seeded(OpenAILLM):
    def origin_of(self, name):
        return "human_seeded | placebo-search lead (selection-biased), critics real"

    def complete_json(self, role, system, user, schema, ctx=None):
        if role == "hypothesis":
            return LLMResult(THESIS, tokens_in=0, tokens_out=0, raw=str(THESIS), model="human_seeded")
        if role == "implement":
            out = dict(code=CODE, formula_explanation=THESIS["formula_description"], normalization_and_missing_rules="cross-sectional rank; NaN where inputs NaN", assumptions="OVX known at close t")
            return LLMResult(out, tokens_in=0, tokens_out=0, raw=str(out), model="human_seeded")
        return super().complete_json(role, system, user, schema, ctx)


if __name__ == "__main__":
    cfg = load_config(str(ROOT / "config" / "protocol_v05.yaml"))
    orch = Orchestrator(cfg, Seeded(cfg), sys.argv[1], use_critic=True, label="human_seeded")
    orch.run(max_new_ideas=1, **({"resume": True} if "--resume" in sys.argv else {}))
