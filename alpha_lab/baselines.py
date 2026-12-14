"""Predefined simple signals: sanity checks for the pipeline (NOT agent outputs)."""
BASELINES = {
    "reversal_5d": '''def compute_signal(f, ops):
    """Short-term reversal: losers over 5 days expected to rebound"""
    return ops.cs_rank(-ops.ret(f.close, 5))
''',
    "momentum_12_1": '''def compute_signal(f, ops):
    """12-1 momentum: return from t-252 to t-21, skipping the most recent month"""
    return ops.cs_rank(ops.ret(ops.delay(f.close, 21), 231))
''',
    "low_vol_60d": '''def compute_signal(f, ops):
    """Low-volatility: lower 60d realized vol ranks higher"""
    return ops.cs_rank(-ops.ts_std(f.ret_1d, 60))
''',
    "reversal_1d": '''def compute_signal(f, ops):
    """1-day reversal (expect high turnover)"""
    return ops.cs_rank(-f.ret_1d)
''',
}
