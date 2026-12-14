"""Global trial ledger (revision #23, PREVIEW): how many signals has the WHOLE project tested, not just this run?

Gates and the Deflated Sharpe used to count trials inside one run only (about 8). Across the project, hundreds of ideas were
backtested on the same dev window and the validation window was opened many times. This module scans runs/ and counts:
  * real-data dev backtests (incl. shadow backtests of critic-rejected theses, revision #25) per protocol;
  * validation accesses (the 2019-21 window is no longer clean after many looks);
  * random-search trials of the placebo calibration (runs/calibration/placebo_dev*.json), reported separately.
Mock, null-world (placebo) and planted-alpha (revision #24) runs are synthetic worlds: excluded from real counts.
Everything here is informational. The gates are unchanged (user decision, revision #20).
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from scipy import stats as st


def _rj(p: Path):
    try:
        with open(p) as fh:
            return json.load(fh)
    except Exception:
        return None


def world_kind(manifest: dict | None, run_name: str = "") -> str:
    """'mock' | 'placebo' | 'planted' | 'real' (ablation runs are real data)."""
    m = manifest or {}
    flags = m.get("flags") or {}
    if m.get("llm") == "mock":
        return "mock"
    if flags.get("placebo_permute_labels_seed") is not None:
        return "placebo"
    if flags.get("planted"):
        return "planted"
    return "real"


def is_synthetic(manifest: dict | None) -> bool:
    return world_kind(manifest) != "real"


def scan(runs_dir: Path, exclude_run: str | None = None) -> list[dict]:
    """One row per run folder with records: kind, protocol, ideas, dev backtests, shadow backtests, validation accesses,
    and the daily GROSS Sharpe of every dev backtest (for the trial-variance estimate of the Deflated Sharpe)."""
    rows = []
    runs_dir = Path(runs_dir)
    if not runs_dir.is_dir():
        return rows
    for d in sorted(runs_dir.iterdir()):
        if not d.is_dir() or d.name.startswith((".", "_", "test_")) or d.name == exclude_run or not (d / "records").is_dir():
            continue
        man = _rj(d / "manifest.json")
        kind = world_kind(man, d.name)
        row = {"run": d.name, "kind": kind, "protocol": str((man or {}).get("protocol_version")), "ideas": 0, "dev": 0, "shadow": 0,
               "validation": 0, "gross_sr_daily": []}
        for p in sorted((d / "records").glob("C*.json")):
            r = _rj(p)
            if not isinstance(r, dict):
                continue
            row["ideas"] += 1
            for blk, key in ((r.get("dev"), "dev"), ((r.get("shadow") or {}).get("dev"), "shadow")):
                m = (blk or {}).get("metrics") if isinstance(blk, dict) else None
                if m:
                    row[key] += 1
                    g = m.get("gross_sharpe")
                    if g is not None and np.isfinite(g):
                        row["gross_sr_daily"].append(float(g) / np.sqrt(252))
            if r.get("validation"):
                row["validation"] += 1
        rows.append(row)
    return rows


def random_search_trials(runs_dir: Path) -> dict:
    out = {}
    for p in sorted((Path(runs_dir) / "calibration").glob("placebo_dev*.json")):
        d = _rj(p) or {}
        out[p.name] = {k: len(v) for k, v in d.items() if isinstance(v, list)}
    return out


def prior(runs_dir: Path, exclude_run: str, protocol_versions) -> dict:
    """Frozen per run at its start: real-data dev trials of the same research question (protocol list) before this run."""
    want = {str(x) for x in (protocol_versions if isinstance(protocol_versions, (list, tuple, set)) else [protocol_versions])}
    rows = [r for r in scan(runs_dir, exclude_run) if r["kind"] == "real"]
    same = [r for r in rows if r["protocol"] in want]
    return {"protocols": sorted(want), "runs": [r["run"] for r in same],
            "n_dev_trials": int(sum(r["dev"] + r["shadow"] for r in same)),
            "n_dev_trials_all_protocols": int(sum(r["dev"] + r["shadow"] for r in rows)),
            "validation_accesses_all_protocols": int(sum(r["validation"] for r in rows)),
            "gross_sr_daily": [x for r in same for x in r["gross_sr_daily"]]}


def sidak_t_bar(n_trials: int, alpha: float = 0.05) -> float:
    """One-sided normal bar that keeps the family-wise false-positive rate at alpha over n independent trials (Sidak).
    Informational: shown next to the frozen gate, never used as a gate."""
    n = max(int(n_trials), 1)
    a1 = 1 - (1 - alpha) ** (1.0 / n)
    return float(st.norm.ppf(1 - a1))


def summary(runs_dir: Path) -> dict:
    rows = scan(runs_dir)
    real = [r for r in rows if r["kind"] == "real"]
    by_p: dict = {}
    for r in real:
        b = by_p.setdefault(r["protocol"], {"runs": 0, "ideas": 0, "dev": 0, "shadow": 0, "validation": 0})
        b["runs"] += 1
        for k in ("ideas", "dev", "shadow", "validation"):
            b[k] += r[k]
    n_dev = sum(r["dev"] + r["shadow"] for r in real)
    return {"real_by_protocol": by_p, "real_total_dev_trials": n_dev,
            "real_total_validation_accesses": sum(r["validation"] for r in real),
            "synthetic_runs": {k: sum(1 for r in rows if r["kind"] == k) for k in ("mock", "placebo", "planted")},
            "random_search_trials": random_search_trials(runs_dir),
            "sidak_t_bar_at_5pct": sidak_t_bar(n_dev) if n_dev else None}
