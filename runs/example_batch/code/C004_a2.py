def compute_signal(f, ops):
    """Rank winsorized accepted opening gaps scaled by the prior session range."""
    hi = ops.delay(f.high, 1)
    lo = ops.delay(f.low, 1)
    span = hi - lo
    raw = ops.safe_div((f.open - hi).where((f.open > hi) & (f.close > hi), (f.open - lo).where((f.open < lo) & (f.close < lo), 0)), span)
    return ops.cs_rank(ops.cs_winsor(raw))