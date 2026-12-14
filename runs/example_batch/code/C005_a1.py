def compute_signal(f, ops):
    """Rank negative daily return times the five-pair sign-alternation frequency, requiring three valid pairs."""
    r = f.ret_1d
    lag = ops.delay(r, 1)
    valid = (r == r) & (lag == lag)
    alt = (ops.sign(r) != ops.sign(lag)).where(valid)
    freq = ops.ts_mean(alt, 5).where(ops.ts_sum(valid, 5) >= 3)
    return ops.cs_rank(-r * freq)