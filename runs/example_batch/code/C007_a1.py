def compute_signal(f, ops):
    """Negative lagged 60-day return-shock correlation times the current interaction of broad return and 20-day dollar-volume surprise."""
    ret = ops.cs_winsor(f.ret_1d)
    vol = ops.cs_winsor(f.dollar_volume)
    market = ret - ops.cs_demean(ret)
    flow = vol - ops.cs_demean(vol)
    shock = market * ops.ts_zscore(flow, 20)
    exposure = ops.delay(ops.ts_corr(ret, shock, 60), 1)
    return -exposure * shock