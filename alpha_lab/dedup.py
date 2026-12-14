"""Deterministic cross-run duplicate check (system revision #27, F1, PREVIEW).

Before: the thesis critic (an LLM) decided "duplicate" from names and stories, often against ideas that had never been backtested
(planted_av2, pl_nudge_r2: the planted high-volume effect was blocked this way). Now: after a candidate is implemented, its signal is
rank-correlated (daily, on every 5th dev date) with EVERY signal already backtested under the same research question (protocol +
memory.same_as), in real-data runs only, including shadow backtests. If the correlation is >= dedup.cross_run_rank_corr the
candidate is skipped as `duplicate_xrun` before its dev backtest (no trial is spent) and the record names the earlier signal.

Synthetic worlds (planted / null labels) use only their own run: real-world dev results are not facts in a synthetic world.
Library signals are re-executed once from their stored code under the CURRENT protocol and cached as rank frames in
runs/_dedup_cache/<config hash>_<eval code version>/ (build ahead with `python -m alpha_lab.cli dedup-index`).
"""
from __future__ import annotations
import json, time
from pathlib import Path
import numpy as np
import pandas as pd

from . import trials_global as TG


def _rj(p: Path):
    try:
        return json.load(open(p))
    except Exception:
        return None


def library_entries(runs_dir: Path, exclude_run: str, versions) -> list[dict]:
    """Every dev-backtested (incl. shadow) candidate of real-data runs whose protocol is in `versions`."""
    want = {str(v) for v in versions}
    out = []
    runs_dir = Path(runs_dir)
    if not runs_dir.is_dir():
        return out
    for d in sorted(runs_dir.iterdir()):
        if not d.is_dir() or d.name.startswith((".", "_", "test_")) or d.name == exclude_run or not (d / "records").is_dir():
            continue
        man = _rj(d / "manifest.json")
        if TG.world_kind(man) != "real" or str((man or {}).get("protocol_version")) not in want:
            continue
        for p in sorted((d / "records").glob("C*.json")):
            r = _rj(p)
            if not isinstance(r, dict):
                continue
            for blk, att, kind in ((r.get("dev"), r.get("attempts"), "main"),
                                   ((r.get("shadow") or {}).get("dev"), (r.get("shadow") or {}).get("attempts"), "shadow")):
                m = (blk or {}).get("metrics") if isinstance(blk, dict) else None
                if not m or not att or not att[-1].get("code"):
                    continue
                out.append({"key": f"{d.name}:{r['id']}" + (":shadow" if kind == "shadow" else ""), "run": d.name, "id": r["id"],
                            "name": (r.get("thesis") or {}).get("name"), "status": r.get("status"), "kind": kind,
                            "protocol": str((man or {}).get("protocol_version")), "t": m.get("ic_tstat_nw"),
                            "net_sharpe": m.get("net_sharpe"), "code": att[-1]["code"]})
    return out


def mean_rowwise_corr(a: pd.DataFrame, b: pd.DataFrame) -> float:
    a, b = a.align(b, join="inner")
    ad, bd = a.sub(a.mean(axis=1), axis=0), b.sub(b.mean(axis=1), axis=0)
    num = (ad * bd).sum(axis=1)
    den = np.sqrt((ad ** 2).sum(axis=1) * (bd ** 2).sum(axis=1))
    return float((num / den).replace([np.inf, -np.inf], np.nan).mean())


class SignalLibrary:
    def __init__(self, cfg: dict, mkt, sub_dates, runs_dir: Path, exclude_run: str, versions, threshold: float):
        from .registry import eval_code_version
        self.cfg, self.mkt, self.sub_dates, self.threshold = cfg, mkt, sub_dates, float(threshold)
        self.entries = library_entries(runs_dir, exclude_run, versions)
        self.cache = Path(runs_dir) / "_dedup_cache" / f"{cfg['_hash']}_{eval_code_version()}"
        self.frames: dict[str, pd.DataFrame] = {}
        self.failed: list[str] = []

    def _rank_frame(self, sig: pd.DataFrame) -> pd.DataFrame:
        return sig.where(self.mkt.universe).loc[self.sub_dates].rank(axis=1).astype("float32")

    def build(self, max_seconds: float | None = None, verbose: bool = False) -> dict:
        """Load cached frames; execute the stored code of the rest (resumable: stops after max_seconds)."""
        from .sandbox import run_candidate
        self.cache.mkdir(parents=True, exist_ok=True)
        t0, done, new = time.time(), 0, 0
        for e in self.entries:
            if e["key"] in self.frames:
                done += 1; continue
            fp = self.cache / (e["key"].replace(":", "__") + ".parquet")
            if fp.exists():
                try:
                    self.frames[e["key"]] = pd.read_parquet(fp); done += 1; continue
                except Exception:
                    pass
            if (self.cache / (e["key"].replace(":", "__") + ".failed")).exists():
                self.failed.append(e["key"]); continue
            if max_seconds is not None and time.time() - t0 > max_seconds:
                break
            rep, sig, _ = run_candidate(self.cfg, e["code"], self.cfg["splits"]["validation"][1], self.cache / "sandbox",
                                        e["key"].replace(":", "__"), vet=False)
            if sig is None:
                (self.cache / (e["key"].replace(":", "__") + ".failed")).write_text(str(rep.get("error"))[:500])
                self.failed.append(e["key"]); continue
            rf = self._rank_frame(sig)
            rf.to_parquet(fp)
            self.frames[e["key"]] = rf; done += 1; new += 1
            if verbose:
                print(f"  indexed {e['key']} {e['name']}", flush=True)
        return {"entries": len(self.entries), "indexed": len(self.frames), "new": new, "failed": len(self.failed),
                "complete": len(self.frames) + len(self.failed) >= len(self.entries)}

    def match(self, rf: pd.DataFrame) -> dict | None:
        """Most correlated library signal if |corr| >= threshold (a sign flip of a tested signal is the same test)."""
        best = None
        meta = {e["key"]: e for e in self.entries}
        for k, f in self.frames.items():
            c = mean_rowwise_corr(rf, f)
            if np.isfinite(c) and abs(c) >= self.threshold and (best is None or abs(c) > abs(best["rank_corr"])):
                e = meta[k]
                best = {"key": k, "rank_corr": c, "name": e["name"], "status": e["status"], "dev_t": e["t"],
                        "net_sharpe": e["net_sharpe"], "kind": e["kind"]}
        return best
