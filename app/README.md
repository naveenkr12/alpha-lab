# AlphaLab viewer

A local browser app over the research loop: every idea, its statistics, why it passed or failed, and a **Run live** page that sends a
fresh idea through the real pipeline. The server uses only the Python standard library.

```bash
python3 app/server.py            # opens http://127.0.0.1:8765 (next free port if busy)
```

On macOS you can also double-click `run_app.command`. Options: `--port 9000`, `--no-open`.

- Reads `runs/`, `docs/` and `config/` in the repository root. Set `ALPHA_LAB_DIR` to view another copy, and `ALPHA_LAB_PYTHON` to choose the Python used for live runs.
- A fresh clone shows only `runs/example_batch`. Pages that compare specific experiments fill in as you add runs under `runs/`.
- **Run live** needs `pip install -r requirements.txt`, the price cache (`python -m alpha_lab.cli fetch-data`) and `OPENAI_API_KEY` in `.env`.
- The 5-day option (v0.5) also needs `fetch-pit` and `fetch-ext`, each run as `python -m alpha_lab.cli --config config/protocol_v05.yaml <command>`.
- Binds to 127.0.0.1 only and never reads `.env` or the API key. Notes and live-run logs stay in `app/data/` (git-ignored).
