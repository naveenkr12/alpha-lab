def compute_signal(f, ops):
    """Rank the trailing five-session sum of intraday returns."""
    return ops.cs_rank(ops.ts_sum(f.intraday_ret, 5))