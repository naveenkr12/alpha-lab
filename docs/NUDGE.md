# Researcher nudge (revision #21)

Give the idea agent a direction in your own words; it combines it with the paper cards and memory.

Typed:   python -m alpha_lab.cli --config config/protocol_v05.yaml run --llm openai --max-ideas 1 --paper-cards 6 --cross-memory --nudge "oil-price shocks and how attention reacts"
From file: --nudge-file my_idea.txt
Spoken:  --nudge-audio note.m4a        (transcribed with the OpenAI audio API; transcript printed and saved; needs OPENAI_API_KEY)
Check a transcript first:  python -m alpha_lab.cli transcribe --file note.m4a   then pass the (edited) text with --nudge-audio note.m4a --nudge-transcript "..."
App: Run live -> "Your nudge": type, or press "Speak your nudge" (browser speech recognition, Chrome/Safari; en-IN / en-US / Hindi); edit the text; run.
NOTE: the current OpenAI project only exposes gpt-6-luna, which has no audio endpoint (checked 2026-10-26: /v1/audio/transcriptions 404, chat accepts only text/image blocks). `--nudge-audio` therefore works only on a project that has a transcription model.

Rules: the nudge is a direction, not evidence; it cannot change gates or data. Max 2000 characters. Applies to new ideas only. Runs are labelled `_human_nudge`;
cite them as human-guided, and do not count their results as autonomous discovery. Frozen in runs/<id>/nudge.json (resume reuses it).
