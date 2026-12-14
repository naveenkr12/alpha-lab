"""Run manifest: everything needed to know exactly what a run was (and to refuse a holdout evaluation if the evaluation stack drifted)."""
from __future__ import annotations
import hashlib, json, platform, sys, time
import numpy as np, pandas as pd

from .config import cache_dir
from .registry import code_version, eval_code_version

_PANELS = ("panel_open", "panel_close", "panel_volume")
_fp_cache: dict = {}


def _panel_files(cfg: dict) -> tuple:
    if cfg["scope"]["universe"].get("membership"):        # PIT protocols: the universe mask is part of the data
        return ("panel_pit_open", "panel_pit_close", "panel_pit_volume", "panel_pit_universe")
    return _PANELS


def data_fingerprint(cfg: dict) -> str:
    d = cache_dir(cfg)
    names = _panel_files(cfg)
    key = tuple((p, (d / f"{p}.parquet").stat().st_mtime_ns, (d / f"{p}.parquet").stat().st_size) for p in names)
    if key in _fp_cache:
        return _fp_cache[key]
    h = hashlib.sha256()
    for p in names:
        h.update(p.encode()); h.update((d / f"{p}.parquet").read_bytes())
    _fp_cache[key] = h.hexdigest()[:16]
    return _fp_cache[key]


def build_manifest(cfg: dict, run_id: str, llm_name: str, workflow: str, flags: dict, models: dict | None = None) -> dict:
    d = cache_dir(cfg)
    try:
        dl = json.load(open(d / "download_report.json"))
    except Exception:
        dl = None
    return {
        "run_id": run_id, "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "protocol_version": cfg["protocol_version"], "config_hash": cfg["_hash"],
        "code_version": code_version(), "eval_code_version": eval_code_version(),
        "data_fingerprint": data_fingerprint(cfg), "download_report": dl, "provenance": cfg.get("provenance"),
        "llm": llm_name, "models": models, "workflow": workflow, "flags": flags,
        "splits": cfg["splits"], "timing": cfg["scope"]["timing"], "costs": cfg["costs"], "gates": cfg["gates"], "budgets": cfg["budgets"],
        "runtime": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__},
        "holdout_loaded_by_research_loop": False,
    }
