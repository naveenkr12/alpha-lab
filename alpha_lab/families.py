"""Coarse mechanism taxonomy for research ideas (keyword heuristic, NOT a model).
Used (a) by tools/generator_metrics.py to measure how diverse the idea generator is, and later (b) to steer it toward under-explored families.
First match wins, tested on the idea name first, then on name + known_effect + thesis text."""
from __future__ import annotations

FAMILIES = [
    ("overnight_gap", "Overnight / gap effects", ("overnight", "gap")),
    ("reversal", "Short-term reversal", ("reversal", "reverse", "rebound", "fade", "mean-revert", "mean revert", "unwind")),
    ("momentum", "Momentum / drift / continuation", ("momentum", "drift", "continuation", "breakout", "trend")),
    ("low_vol_lottery", "Low-volatility / lottery demand", ("low-vol", "low vol", "volatility", "lottery", "skew", "max-return", "max return")),
    ("illiquidity", "Illiquidity / price-impact premium", ("illiquid", "amihud", "liquidity", "price-impact", "price impact", "impact")),
    ("close_volume_pressure", "Close-location / volume pressure", ("close-location", "close pressure", "close-pressure", "pressure", "participation", "volume", "wick", "range")),
    ("risk_premium", "Risk premia (beta, downside, tail)", ("beta", "downside", "tail", "risk premium", "risk-premium")),
]
OTHER = ("other", "Other / unusual")


def classify(name: str, known_effect: str = "", thesis: str = "") -> str:
    n = (name or "").lower()
    for key, _label, kws in FAMILIES:
        if any(k in n for k in kws):
            return key
    t = ((name or "") + " " + (known_effect or "") + " " + (thesis or "")[:300]).lower()
    for key, _label, kws in FAMILIES:
        if any(k in t for k in kws):
            return key
    return OTHER[0]


def label_of(key: str) -> str:
    for k, label, _ in FAMILIES:
        if k == key:
            return label
    return OTHER[1]
