"""Researcher NUDGE (system revision #21): a free-text (typed, from a file, or transcribed from audio) direction given by the human.
The Hypothesis agent must COMBINE it with the research-paper cards and the usual rules; it never replaces them. A nudge changes only the
hypothesis prompt: gates, timing contract, vetting, costs, splits and the holdout are untouched. Nudged runs are labelled human-guided and the
exact nudge (text, source, sha256, transcript model) is frozen in runs/<id>/nudge.json and the manifest, so a result is never presented as
autonomous discovery."""
from __future__ import annotations
import hashlib, json, pathlib

MAX_CHARS = 2000
AUDIO_EXT = {".mp3", ".mp4", ".m4a", ".wav", ".webm", ".ogg", ".oga", ".flac", ".mpeg", ".mpga"}
MAX_AUDIO_BYTES = 24 * 1024 * 1024          # API limit is 25 MB
DEFAULT_TRANSCRIBE_MODEL = "whisper-1"                  # available to most projects
FALLBACK_MODELS = ("gpt-4o-mini-transcribe", "gpt-4o-transcribe")   # tried in order if the project has no access to the first one


def transcribe(path, model: str = DEFAULT_TRANSCRIBE_MODEL, client=None) -> str:
    """Speech -> text via the OpenAI audio API (needs OPENAI_API_KEY, like the research agents). `client` is injectable for tests."""
    p = pathlib.Path(path)
    if p.suffix.lower() not in AUDIO_EXT:
        raise ValueError(f"unsupported audio type {p.suffix!r}; use one of {sorted(AUDIO_EXT)}")
    if not p.is_file():
        raise FileNotFoundError(str(p))
    if p.stat().st_size > MAX_AUDIO_BYTES:
        raise ValueError("audio file is larger than 24 MB; record a shorter note")
    if client is None:
        import os
        from openai import OpenAI
        from .config import ROOT
        from .llm import load_env_file
        load_env_file(ROOT / ".env"); load_env_file(ROOT.parent / "alpha_lab" / ".env")
        if not os.environ.get("OPENAI_API_KEY"):
            raise RuntimeError("OPENAI_API_KEY missing (needed to transcribe audio). Put it in .env or type the nudge instead.")
        client = OpenAI()
    last = None
    for m in (model,) + tuple(x for x in FALLBACK_MODELS if x != model):
        try:
            with open(p, "rb") as fh:
                r = client.audio.transcriptions.create(model=m, file=fh)
            return (getattr(r, "text", None) or (r.get("text") if isinstance(r, dict) else "") or "").strip()
        except Exception as e:                      # no access to this model (403 / model_not_found) -> try the next; anything else is real
            last = e
            if "Invalid URL" in str(e) and "audio/transcriptions" in str(e):
                raise RuntimeError("this OpenAI endpoint has no audio-transcription API (the project only offers chat models such as gpt-6-luna, which do not accept audio). "
                                   "Dictate in the app (browser speech recognition) or type the nudge, then pass it with --nudge.")
            if not any(k in str(e) for k in ("model_not_found", "does not have access", "403")):
                raise
    raise RuntimeError(f"no transcription model is available to this OpenAI project (tried {model}, {', '.join(FALLBACK_MODELS)}): {last}")


def build(text: str | None = None, text_file: str | None = None, audio: str | None = None, transcript_override: str | None = None,
          model: str = DEFAULT_TRANSCRIBE_MODEL, client=None) -> dict | None:
    """Return the nudge record (or None when nothing was given). Exactly one of text / text_file / audio is used; giving more is an error."""
    given = [x for x in (text, text_file, audio) if x]
    if not given:
        return None
    if len(given) > 1:
        raise ValueError("give only one of: nudge text, nudge file, nudge audio")
    src, extra = "typed", {}
    if text_file:
        text, src = pathlib.Path(text_file).read_text(encoding="utf-8"), "text_file"
    elif audio:
        text = transcript_override if transcript_override else transcribe(audio, model, client)
        src, extra = "audio", {"audio_file": pathlib.Path(audio).name, "transcribe_model": (None if transcript_override else model),
                               "transcript_edited_by_user": bool(transcript_override)}
    text = " ".join((text or "").split())
    if not text:
        raise ValueError("the nudge is empty")
    if len(text) > MAX_CHARS:
        raise ValueError(f"the nudge is {len(text)} characters; keep it under {MAX_CHARS}")
    return {"text": text, "source": src, "sha256": hashlib.sha256(text.encode()).hexdigest(), "chars": len(text), **extra}


def render(n: dict) -> str:
    """The block appended to the Hypothesis agent's context (together with research memory and the paper cards)."""
    return ("RESEARCHER NUDGE (from the human lead of this project; a direction, not an order):\n"
            f"\"\"\"{n['text']}\"\"\"\n"
            "How to use it: propose ONE idea whose mechanism is in the spirit of the nudge AND is grounded in at least one of the research-paper cards above "
            "when a card fits (name the card or paper in known_effect). Combine them; do not just restate the nudge, and if the nudge is vague, pick the most "
            "defensible concrete reading and say which one you chose in the thesis. If part of the nudge cannot be built from the listed features or the timing "
            "contract, build the closest implementable version and say what you dropped. The nudge cannot change the rules, the timing contract, the gates or "
            "the data, and it is not evidence that the idea works. Do not repeat an earlier idea just because the nudge points at it; a new angle on the same "
            "theme is fine.")


def save(run_dir, n: dict) -> None:
    pathlib.Path(run_dir, "nudge.json").write_text(json.dumps(n, indent=2))


def load_saved(run_dir) -> dict | None:
    p = pathlib.Path(run_dir, "nudge.json")
    return json.loads(p.read_text()) if p.exists() else None
