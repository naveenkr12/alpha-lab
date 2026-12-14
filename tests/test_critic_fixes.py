"""System revisions #12-#13: the thesis critic sees the operator list, and a rejection ONLY for a fixable defect gets one fix."""
import time
import pytest
from alpha_lab import prompts as P
from alpha_lab.config import load_config, cache_dir, ROOT

V03 = ROOT / "config" / "protocol_v03.yaml"
HAVE_DATA = (cache_dir(load_config()) / "panel_close.parquet").exists() and (cache_dir(load_config()) / "ext_series.parquet").exists()


def test_critic_prompt_and_schema_only_change_with_the_flags():
    for path in (None, ROOT / "config" / "protocol_v02.yaml"):
        c = load_config(path)
        c["llm"]["critic_thesis_prompt"] = "v2"
        t = P.critic_thesis_system(c)
        assert "OPERATORS THE IMPLEMENTER" not in t and "FIXABLE REJECTIONS" not in t          # v0.1 / v0.2 unchanged
        assert t == P._critic_thesis_system_base(c)
    c = load_config(V03); c["llm"]["critic_thesis_prompt"] = "v2"
    t = P.critic_thesis_system(c)
    assert "ops.cs_neutralize_sector(x)" in t and "market / sector average returns are features" in t and "FIXABLE REJECTIONS" in t
    props = P.CRITIC_THESIS_FIX_SCHEMA["schema"]["properties"]
    assert set(P.CRITIC_THESIS_SCHEMA["schema"]["properties"]) < set(props) and props["fixable"]["enum"] == ["no", "direction", "formula"]
    assert P.CRITIC_THESIS_FIX_SCHEMA["schema"]["required"] == list(props)                    # strict mode: every field required


def _spy(first_fixable):
    from alpha_lab.mock import MockLLM
    class Spy(MockLLM):
        def __init__(self):
            super().__init__(); self.n_crit = 0; self.modes = []
        def complete_json(self, role, system, user, schema, ctx=None):
            if role == "hypothesis":
                self.modes.append((ctx or {}).get("mode"))
            res = super().complete_json(role, system, user, schema, ctx)
            if role == "critic_thesis":
                self.n_crit += 1
                if self.n_crit == 1:      # first review of the first idea: reject, fixable or not
                    res.parsed = dict(res.parsed, verdict="reject", fixable=first_fixable, fix_instruction="invert the rank",
                                      issues=["direction inverted"])
            return res
    return Spy()


@pytest.mark.skipif(not HAVE_DATA, reason="no cached data")
@pytest.mark.parametrize("fixable", ["direction", "no"])
def test_one_fix_for_fixable_rejections(fixable):
    from alpha_lab.orchestrator import Orchestrator
    llm = _spy(fixable)
    o = Orchestrator(load_config(V03), llm, f"test_fix_{fixable}_{int(time.time())}")
    o.run(max_new_ideas=1)
    c = o.store.candidates["C001"]
    if fixable == "direction":
        assert c["thesis_fix"]["kind"] == "direction" and c["thesis_fix"]["second_verdict"] == "approve"
        assert "revise" in llm.modes and c["status"] != "rejected_thesis" and c["thesis_fix"]["original_thesis"]["name"]
    else:
        assert "thesis_fix" not in c and c["status"] == "rejected_thesis" and "revise" not in llm.modes
