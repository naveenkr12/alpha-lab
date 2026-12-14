"""Runs ONE candidate in an isolated subprocess: loads data truncated at max_date, executes the vetted code,
replays it on truncated histories (causality test) and writes signal + report. No API keys are passed in the env."""
from __future__ import annotations
import json, sys, time, traceback
import numpy as np
import pandas as pd

SAFE_BUILTINS = {n: __builtins__[n] if isinstance(__builtins__, dict) else getattr(__builtins__, n)
                 for n in ["abs", "min", "max", "len", "float", "int", "round", "True", "False", "None"]
                 if (n in __builtins__ if isinstance(__builtins__, dict) else hasattr(__builtins__, n))}


def _limits(timeout):
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (int(timeout), int(timeout) + 5))
        resource.setrlimit(resource.RLIMIT_AS, (8 * 2**30, 8 * 2**30))
    except Exception:
        pass


def main():
    job = json.load(open(sys.argv[1]))
    _limits(job["timeout"])
    from alpha_lab.config import load_config
    from alpha_lab import data as D
    from alpha_lab.features import build_feature_panels, FeatureAccess, Ops
    cfg = load_config(job["config_path"])
    rep = {"ok": False, "error_type": None, "error": None, "nonce": job["nonce"]}
    t0 = time.time()
    try:
        code = open(job["code_path"]).read()
        ns = {}
        exec(compile(code, "<candidate>", "exec"), {"__builtins__": SAFE_BUILTINS, "np": np}, ns)
        fn = ns["compute_signal"]
        panels = D.load_panels(cfg, max_date=job["max_date"])

        def run(pan):
            feats = build_feature_panels(pan)
            return fn(FeatureAccess(feats), Ops(pan["universe"], pan["sector"]))

        sig = run(panels)
        if not isinstance(sig, pd.DataFrame):
            raise TypeError(f"compute_signal must return a DataFrame, got {type(sig).__name__}")
        sig = sig.reindex(index=panels["universe"].index, columns=panels["universe"].columns)
        sig = sig.replace([np.inf, -np.inf], np.nan)
        uni = panels["universe"]
        sig_u = sig.where(uni)
        rep["n_valid_scores"] = int(sig_u.notna().sum().sum())
        rep["coverage"] = float(sig_u.notna().sum().sum() / max(uni.sum().sum(), 1))
        rep["all_nan"] = bool(rep["n_valid_scores"] == 0)
        rep["const_cross_sections_frac"] = float((sig_u.std(axis=1).fillna(1) == 0).mean())
        # ---- causality replay: re-run with the future removed; past scores must not change ----
        idx = panels["universe"].index
        first_valid = sig_u.notna().any(axis=1).idxmax() if rep["n_valid_scores"] else idx[0]
        lo = idx.get_loc(first_valid)
        cuts = [idx[int(lo + (len(idx) - 1 - lo) * q)] for q in job["cut_quantiles"]]
        mism = []
        for cut in cuts:
            pc = {k: (v.loc[:cut] if hasattr(v, "loc") and k != "sector" else v) for k, v in panels.items()}
            sc = run(pc).reindex(index=pc["universe"].index, columns=pc["universe"].columns).replace([np.inf, -np.inf], np.nan)
            sc = sc.where(pc["universe"])
            full = sig_u.loc[:cut]
            a, b = full.to_numpy(float), sc.to_numpy(float)
            bad = ~np.isclose(a, b, rtol=1e-6, atol=1e-9, equal_nan=True)
            nb = int(bad.sum())
            if nb:
                rows = np.where(bad.any(axis=1))[0]
                mism.append({"cut": str(cut.date()), "n_mismatch_cells": nb, "first_changed_date": str(full.index[rows[0]].date()),
                             "n_changed_dates": int(len(rows))})
        rep["causality"] = {"cuts": [str(c.date()) for c in cuts], "mismatches": mism, "passed": not mism}
        if mism:
            rep["error_type"] = "causality_violation"
            rep["error"] = ("Signal values in the PAST changed when future rows were removed -> uses future information "
                            f"(e.g. full-sample statistics). Details: {mism[:2]}")
        else:
            sig_u.to_parquet(job["out_path"])
            rep["ok"] = True
    except Exception as e:  # noqa
        rep["error_type"] = "exec_error"
        tb = traceback.format_exc().strip().split("\n")
        rep["error"] = " | ".join(tb[-4:])[:1200]
    rep["runtime_sec"] = round(time.time() - t0, 2)
    json.dump(rep, open(job["report_path"], "w"))


if __name__ == "__main__":
    main()
