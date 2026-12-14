from __future__ import annotations
import hashlib, json
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_config(path: str | Path | None = None) -> dict:
    p = Path(path) if path else ROOT / "config" / "config.yaml"
    with open(p) as f:
        cfg = yaml.safe_load(f)
    canon = json.dumps(cfg, sort_keys=True, default=str)
    cfg["_hash"] = hashlib.sha1(canon.encode()).hexdigest()[:12]
    cfg["_path"] = str(p)
    return cfg


def cache_dir(cfg: dict) -> Path:
    d = ROOT / cfg["data"]["cache_dir"]
    d.mkdir(parents=True, exist_ok=True)
    return d
