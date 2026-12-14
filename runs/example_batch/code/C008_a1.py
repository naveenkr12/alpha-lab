def compute_signal(f, ops):
    """Negate the product of cross-sectional ranks of winsorized churn and 20-day log dollar-volume surprise."""
    churn = ops.cs_winsor(ops.safe_div(f.range_hl, ops.abs(f.ret_1d) + 0.001))
    activity = ops.cs_winsor(ops.log(f.dollar_volume) - ops.log(ops.ts_median(f.dollar_volume, 20)))
    return -1.0 * ops.cs_rank(churn) * ops.cs_rank(activity)