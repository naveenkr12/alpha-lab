import time, json
import pytest
from alpha_lab import nudge as NG
from alpha_lab.config import load_config, cache_dir
from alpha_lab.mock import MockLLM
from alpha_lab.orchestrator import Orchestrator


class FakeClient:
    class audio:
        class transcriptions:
            @staticmethod
            def create(model, file):
                class R: text = "  look at oil   volatility and trading volume  "
                return R()

HAVE_DATA = (cache_dir(load_config()) / "panel_close.parquet").exists()


def test_build_text_and_limits():
    n = NG.build(text="  momentum   crashes  ")
    assert n["text"] == "momentum crashes" and n["source"] == "typed" and len(n["sha256"]) == 64
    assert NG.build() is None
    with pytest.raises(ValueError): NG.build(text="   ")
    with pytest.raises(ValueError): NG.build(text="x" * (NG.MAX_CHARS + 1))
    with pytest.raises(ValueError): NG.build(text="a", audio="b.m4a")


def test_text_file(tmp_path):
    p = tmp_path / "n.txt"; p.write_text("post-earnings drift in small caps\n")
    assert NG.build(text_file=str(p))["source"] == "text_file"


def test_audio_is_transcribed_and_labelled(tmp_path):
    a = tmp_path / "note.m4a"; a.write_bytes(b"fake")
    n = NG.build(audio=str(a), client=FakeClient())
    assert n["text"] == "look at oil volatility and trading volume" and n["source"] == "audio" and n["audio_file"] == "note.m4a"
    n2 = NG.build(audio=str(a), transcript_override="edited text")
    assert n2["text"] == "edited text" and n2["transcript_edited_by_user"] is True
    bad = tmp_path / "x.txt"; bad.write_bytes(b"x")
    with pytest.raises(ValueError): NG.transcribe(bad)


class Spy(MockLLM):
    def __init__(self):
        super().__init__(); self.hyp_prompts = []

    def complete_json(self, role, system, user, schema, ctx=None):
        if role == "hypothesis": self.hyp_prompts.append(user)
        return super().complete_json(role, system, user, schema, ctx)


@pytest.mark.skipif(not HAVE_DATA, reason="no cached data")
def test_nudge_reaches_hypothesis_with_cards_and_is_frozen():
    cfg = load_config(); spy = Spy(); rid = f"test_nudge_{int(time.time())}"
    n = NG.build(text="Try something about analyst-style attention shocks")
    orch = Orchestrator(cfg, spy, rid, paper_cards=3, nudge=n)
    orch.run(max_new_ideas=1)
    p = spy.hyp_prompts[0]
    assert "RESEARCHER NUDGE" in p and "attention shocks" in p and "RESEARCH" in p.upper()
    rec = next(iter(orch.store.candidates.values()))
    assert rec["nudge"]["sha256"] == n["sha256"]
    assert json.load(open(orch.store.dir / "manifest.json"))["flags"]["human_nudge"]["sha256"] == n["sha256"]
    assert NG.load_saved(orch.store.dir)["text"] == n["text"]
    # a resumed orchestrator without the flag still uses the frozen nudge
    o2 = Orchestrator(cfg, Spy(), rid, paper_cards=3, nudge=None)
    assert o2.nudge and o2.nudge["sha256"] == n["sha256"]


@pytest.mark.skipif(not HAVE_DATA, reason="no cached data")
def test_no_nudge_no_change():
    cfg = load_config(); spy = Spy()
    Orchestrator(cfg, spy, f"test_nonudge_{int(time.time())}").run(max_new_ideas=1)
    assert "RESEARCHER NUDGE" not in spy.hyp_prompts[0]
