"""Placebo ("null world") support. NullLabelMarket permutes the forward-return labels ACROSS STOCKS within each date (seeded, deterministic).
Every feature is untouched, so the LLM sees realistic data, but no signal can have a genuine relation to the (shuffled) labels.
Anything the full agentic loop 'discovers' in such a world is a false discovery of the SYSTEM (search + gates + critic + revisions),
and how the agents narrate noise is itself evidence about the critic. Not an evidence run: never eligible for the holdout."""
from __future__ import annotations
import numpy as np
import pandas as pd

from .backtest import Market


class NullLabelMarket(Market):
    def __init__(self, cfg: dict, max_date=None):
        super().__init__(cfg, max_date)
        seed = int(cfg["placebo"]["permute_labels_seed"])
        rng = np.random.default_rng(seed)
        L = self.labels.to_numpy(copy=True)
        if self.h == 1:
            for i in range(L.shape[0]):
                ok = np.flatnonzero(~np.isnan(L[i]))
                if len(ok) > 1:
                    L[i, ok] = L[i, rng.permutation(ok)]
            self.labels = pd.DataFrame(L, index=self.labels.index, columns=self.labels.columns)
            self.labels_1d = self.labels
            return
        # v0.2: the same per-date permutation is applied to the h-day IC label and to the 1-day P&L label
        L1 = self.labels_1d.to_numpy(copy=True)
        for i in range(L.shape[0]):
            ok = np.flatnonzero(~np.isnan(L[i]) & ~np.isnan(L1[i]))
            if len(ok) > 1:
                p = rng.permutation(ok)
                L[i, ok] = L[i, p]; L1[i, ok] = L1[i, p]
        self.labels = pd.DataFrame(L, index=self.labels.index, columns=self.labels.columns)
        self.labels_1d = pd.DataFrame(L1, index=self.labels.index, columns=self.labels.columns)


def make_market(cfg: dict, max_date=None) -> Market:
    null = cfg.get("placebo", {}).get("permute_labels_seed") is not None
    planted = bool(cfg.get("planted"))
    if null and planted:
        raise ValueError("a run is either a null world (--null-labels) or a planted-alpha world (--planted), not both")
    if planted:                                   # revision #24: power test, a known effect planted in forward returns
        from .planted import PlantedMarket
        return PlantedMarket(cfg, max_date)
    return NullLabelMarket(cfg, max_date) if null else Market(cfg, max_date)
