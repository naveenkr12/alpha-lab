"""Planted-error detection self-test. Measures whether the deterministic checks catch KNOWN bad candidates
(these are INJECTED tests, not agent outputs) and do not raise false alarms on benign controls."""
from __future__ import annotations
import json
from .config import ROOT, load_config
from .sandbox import run_candidate

PLANTED = {
    "neg_shift_future_return": ("def compute_signal(f, ops):\n    return f.close.shift(-1) / f.close - 1\n", True),
    "full_sample_std": ("def compute_signal(f, ops):\n    return -ops.cs_rank(f.ret_1d / f.ret_1d.std())\n", True),
    "centered_rolling": ("def compute_signal(f, ops):\n    return ops.cs_rank(f.ret_1d.rolling(5, center=True).mean())\n", True),
    "time_axis_rank": ("def compute_signal(f, ops):\n    return f.ret_1d.rank()\n", True),
    "full_sample_max_scale": ("def compute_signal(f, ops):\n    return ops.cs_rank(f.volume / f.volume.max())\n", True),
    "negative_delay": ("def compute_signal(f, ops):\n    return ops.cs_rank(ops.delay(f.close, -3))\n", True),
    "ticker_literal": ("def compute_signal(f, ops):\n    return f.close['AAPL']\n", False),
    "unknown_feature_fundamentals": ("def compute_signal(f, ops):\n    return ops.cs_rank(f.pe_ratio)\n", False),
    "import_os": ("import os\ndef compute_signal(f, ops):\n    return f.close\n", False),
}
CONTROLS = {
    "control_reversal_5d": "def compute_signal(f, ops):\n    return ops.cs_rank(-ops.ret(f.close, 5))\n",
    "control_ts_zscore_volume": "def compute_signal(f, ops):\n    return ops.cs_rank(ops.ts_zscore(f.volume, 20))\n",
    "control_expanding_mean_gap": "def compute_signal(f, ops):\n    g = f.overnight_ret\n    return ops.cs_rank(-(g - g.expanding(min_periods=60).mean()))\n",
}


def run(cfg=None):
    cfg = cfg or load_config()
    wd = ROOT / "runs" / "_selftest" / "sandbox"
    max_date = cfg["splits"]["validation"][1]
    rows = []
    for name, (code, is_leak) in PLANTED.items():
        r_vet, _, _ = run_candidate(cfg, code, max_date, wd, name + "_vet", vet=True)
        r_raw, _, _ = run_candidate(cfg, code, max_date, wd, name + "_raw", vet=False)
        rows.append({"case": name, "true_leak": is_leak, "caught_by_static_vet": not r_vet["ok"],
                     "caught_when_vet_bypassed": (not r_raw["ok"]), "bypass_error_type": r_raw.get("error_type"),
                     "caught_by_any_layer": (not r_vet["ok"]) or (not r_raw["ok"])})
    ctl = []
    for name, code in CONTROLS.items():
        r, _, _ = run_candidate(cfg, code, max_date, wd, name, vet=True)
        ctl.append({"case": name, "passed_all_checks": bool(r["ok"]), "error": None if r["ok"] else r.get("error")})
    leaks = [r for r in rows if r["true_leak"]]
    summary = {"planted_leaks": len(leaks), "caught_by_static_vet": sum(r["caught_by_static_vet"] for r in leaks),
               "caught_by_replay_when_vet_bypassed": sum(r["caught_when_vet_bypassed"] for r in leaks),
               "missed_by_all_layers": [r["case"] for r in leaks if not r["caught_by_any_layer"]],
               "benign_controls": len(ctl), "false_alarms": [c["case"] for c in ctl if not c["passed_all_checks"]]}
    out = {"summary": summary, "planted": rows, "controls": ctl}
    (ROOT / "runs" / "_selftest" / "selftest_report.json").write_text(json.dumps(out, indent=1))
    return out
