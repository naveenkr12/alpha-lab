# Research run `batch_2` (multi_agent)

- Protocol v0.1 config `530ec904c20a` code `996c3835db`; LLM: **openai**
- Universe: top 300 by trailing dollar volume (today's S&P 500 constituents -> **survivorship bias**); timing: features at close t, trade open t+1, label open_to_open; cost 5.0 bps one-way
- Splits: dev ['2013-01-01', '2018-12-31'], validation ['2019-01-01', '2021-12-31']; **holdout not loaded by this run** (touched: False)
- Stop reason: **idea cap reached**; candidates: 8; dev trials counted: 5; validation accesses: 0/6
- Budget: 293,897 tokens (46 LLM calls), 14 tool calls, 1168.4s

**Outcome:** **no candidate qualified** (this is a valid research outcome)

| id | parent | name | status | diagnosis | dev IC (t) | dev net SR | turnover | val |
|---|---|---|---|---|---|---|---|---|
| C001 |  | Intraday Directional Efficiency | rejected_thesis | unsound_thesis |  | |  |  |
| C002 |  | Intraday-Return Persistence Across Sessions | rejected_dev | no_signal | -0.0057 (-1.5) | -2.51 | 0.56 |  |
| C003 |  | Range-Overlap Compression Rebound | invalid_code | coding_bug |  | |  |  |
| C004 |  | Prior-Range Gap Acceptance | rejected_dev | wrong_sign | -0.0056 (-2.0) | -4.33 | 1.57 |  |
| C005 |  | Alternating-Session Inventory Reset | rejected_dev | cost_kill | +0.0073 (+1.7) | -4.21 | 1.37 |  |
| C006 |  | Volume-Burst Recovery of Trading Capacity | rejected_thesis | unsound_thesis |  | |  |  |
| C007 |  | Broad-Turnover Flow-Shock Reversal | rejected_dev | cost_kill | +0.0084 (+2.1) | -2.77 | 1.04 |  |
| C008 |  | High-Activity Price-Resolution Failure | rejected_dev | wrong_sign | -0.0076 (-3.2) | -7.87 | 1.18 |  |

## Candidate records

### C001 Intraday Directional Efficiency: **rejected_thesis** (unsound_thesis)
*origin:* llm_generated  
*parent:* None  
*budget spent:* {'tokens': 26927, 'tool_calls': 0, 'seconds': 91.8}

**Thesis.** A close-to-open? No: use the day-t close relative to its open, scaled by the full intraday high-low range. A positive return that accounts for a large share of the day’s range may reflect steady informed execution and gradual information diffusion, whereas a similarly sized close-to-open move amid a much wider range may be noisier and less likely to continue. At close t, rank this measure cross-sectionally to predict open-to-open relative returns from t+1 to t+2.

**Counterparty / limits.** The counterparty is slow investors who discount steady, low-drama price moves or incorporate information gradually. Their delayed response could leave some continuation for the next session. The edge is limited by daily turnover, noisy one-day price measures, and trading costs; capacity is constrained because the strategy trades daily and the expected effect is modest.

**Direction.** Higher scores indicate a positive intraday return that is large relative to the day’s high-low range; negative returns receive negative scores, with larger-magnitude efficient directional moves more strongly penalized.  
**Stronger where.** Expect the relation to be clearest on ordinary-range days when the intraday move is meaningful relative to the range, consistent with directional rather than highly erratic trading.  
**Weaker/absent where.** Expect little useful ranking when the intraday return is tiny, or when an unusually wide range makes the close-to-open direction a poor summary of the session. The mechanism should be absent if the move-to-range ratio does not distinguish informed continuation from noisy price movement.  
**Falsified if.** Efficient positive intraday moves do not outperform less efficient or negative moves in the next open-to-open return, especially on ordinary-range days, or the apparent gross relation is consistently erased by turnover costs.  
**Known effect.** Related to familiar short-horizon momentum and intraday continuation; the directional-efficiency scaling is a specific formulation, not a claim of a newly discovered effect.  
**Expected turnover.** medium - Meaningful: the score is refreshed daily, so rank changes create recurring trading costs at 5 bps one-way. The signal is viable only if its cross-sectional continuation is sufficient to offset that turnover.

**Thesis critic:** reject. The proposed direction is plausible as short-horizon intraday continuation. However, the ratio measures net close-to-open displacement relative to the session’s high-low range; it does not establish steady or informed execution, so that mechanism is only indirectly proxied. Issues: ['Rejecting for near-duplication, not because the proposed direction is impossible or the formula is infeasible.']

### C002 Intraday-Return Persistence Across Sessions: **rejected_dev** (no_signal)
*origin:* llm_generated  
*parent:* None  
*budget spent:* {'tokens': 31623, 'tool_calls': 2, 'seconds': 101.8}

**Thesis.** Repeated positive open-to-close returns may indicate persistent institutional buying that is executed gradually during regular trading hours. If liquidity providers cannot fully absorb that directional demand within each session, some pressure may carry forward and predict relative next-day returns.

**Counterparty / limits.** The counterparties are liquidity providers and investors supplying shares to slow institutional buyers. Inventory and execution constraints may prevent them from absorbing the demand immediately, while the institutions’ own execution schedules spread demand across sessions. The edge is limited by competition from other momentum traders, daily turnover and trading costs; it may be most viable in liquid stocks where the signal can be traded without excessive price impact.

**Direction.** Score higher for stocks with a larger positive accumulated open-to-close return over the prior five sessions, including day t. Higher scores predict relative outperformance.  
**Stronger where.** Should be stronger when positive open-to-close returns recur across several sessions, consistent with ongoing regular-session demand rather than one isolated move.  
**Weaker/absent where.** Should be weaker or absent when the accumulated return is driven by a single session, when intraday moves reverse in subsequent sessions, or when the signal is merely a restatement of broader close-to-close momentum.  
**Falsified if.** The score does not predict next-day relative returns, or its continuation effect vanishes after conditioning on the accumulated intraday return itself and is not stronger for repeated same-direction sessions.  
**Known effect.** A familiar short-horizon momentum / slow-information-diffusion hypothesis, applied specifically to accumulated regular-session open-to-close returns. Not a claim of discovery; it differs from close-to-close momentum by isolating the intraday return component.  
**Expected turnover.** medium - Meaningful: daily rebalancing can create substantial turnover, so evaluate net of the stated 5 bps one-way cost. The five-session aggregation may dampen turnover relative to a one-day signal, but this is not assumed to eliminate cost drag.

**Revision of** Pre-screened C002 sketch: Intraday-Return Persistence Across Sessions: Develops the supplied mechanism and direction into a close-t, cross-sectional score while retaining its five-session aggregation, medium-turnover intent, and stated operator simplicity.

**Thesis critic:** approve. Gradual institutional execution can leave directional order-flow pressure that continues into the next session, so the proposed positive direction is consistent with the stated mechanism. The mechanism is plausible, not established by these features; OHLC data cannot identify institutional buying directly. Issues: ['The institutional-demand explanation is not directly observable in the allowed data and should be treated as a hypothesis.', 'The five-session sum does not itself encode whether returns recurred across sessions or came from one session.']

*Attempt 1* ok=True
```python
def compute_signal(f, ops):
    """Rank the trailing five-session sum of intraday returns."""
    return ops.cs_rank(ops.ts_sum(f.intraday_ret, 5))
```

**Correctness checks:** causality replay passed=True (cuts ['2016-08-09', '2018-05-29', '2020-03-17']); coverage=1.00; complexity nodes=22, features=['intraday_ret'], ops=['cs_rank', 'ts_sum']

**Dev (2013-01-02..2018-12-21, 1504 days):** IC -0.0057 (NW t -1.49), IC>0 days 49%, years positive 1/6; gross SR -0.71, net SR -2.51 (95% CI -3.17..-1.74); turnover 0.56/day; quintile bps [6.876, 5.457, 5.451, 4.387, 4.27]; liquidity-tercile IC {low_liq: +0.0005, mid_liq: -0.0034, high_liq: -0.0126}; sector-neutral IC -0.0051; net SR by cost bps {0.0: -0.71, 2.5: -1.61, 5.0: -2.51, 10.0: -4.31}; DSR(dev, N=1) 7.384457175380532e-10

**Dev gates:** passed=False; failed=['mean_ic>min', 'ic_tstat_nw', 'net_sharpe>min']

**Results critic:** The evidence does not support positive next-day continuation: mean IC is slightly negative and statistically below the gate, and the bucket returns decline monotonically as the score rises. The negative pattern is not strong enough to establish a reliable opposite-sign effect. Net Sharpe is negative and worsens with higher assumed costs; the development gates fail. | recommendation=reject | thesis_supported=no | flags=['Bucket returns decline monotonically with higher scores, contrary to the predicted direction.', 'Negative IC and Sharpe are weak or inconclusive before costs; do not treat this as evidence of a robust inverse effect.', 'Net Sharpe deteriorates as assumed transaction costs increase.'] | lesson: A plausible intraday-persistence story is not enough: this five-session score fails to predict next-day relative returns in the expected direction, including where repeated sessions should reinforce the effect.

### C003 Range-Overlap Compression Rebound: **invalid_code** (coding_bug)
*origin:* llm_generated  
*parent:* None  
*budget spent:* {'tokens': 55479, 'tool_calls': 3, 'seconds': 254.3}

**Thesis.** When successive sessions’ high-low ranges overlap unusually little, the stock has traversed new price territory rather than repeatedly trading within the same accepted range. A short-lived repricing or one-sided order-flow episode may then leave liquidity providers’ inventories unbalanced; as that inventory is unwound and liquidity replenishes, the next open-to-open return should partially reverse the recent move. This is a conditional, short-horizon inventory hypothesis, not a general low-volatility or return-reversal claim.

**Counterparty / limits.** The other side is liquidity providers and short-horizon traders who absorb directional demand while prices move into non-overlapping territory; inventory and risk limits can make their unwind gradual. Arbitrage is limited by uncertainty about whether the range separation reflects durable information, overnight gap risk, and the cost of trading a daily signal. The proposed score uses no signed-volume inference and should be tested net of the stated trading costs.

**Direction.** Score stocks with unusually low overlap between today’s high-low range and the prior session’s range negatively after an upward close-to-close move, and positively after a downward move; higher score therefore forecasts relative reversal. Use only sessions with valid OHLC data, and normalize the overlap statistic against each stock’s recent history.  
**Stronger where.** Expected to be stronger when the range separation follows an unusually large one-session move but the current session’s range is not exceptionally wide, consistent with a temporary inventory shock rather than ongoing high-uncertainty repricing.  
**Weaker/absent where.** Expected to be weak or absent when the move is accompanied by persistently expanding ranges, when ranges substantially overlap, or when the price move is driven by durable information. It should also be weak for stocks with sparse or unreliable OHLC observations.  
**Falsified if.** The conditional reversal has no positive out-of-sample rank IC, is concentrated in a few years, or disappears after realistic turnover costs; persistent continuation following the same range-separation events would directly contradict the inventory-unwind thesis.  
**Known effect.** A novel conditional application of short-horizon inventory-driven reversal, not a claim of discovery. It is distinct from generic reversal or close-location pressure because the conditioning variable is the geometric overlap of adjacent sessions’ full trading ranges.  
**Expected turnover.** high - High: the signal is event-driven and may change sharply from day to day. Evaluate net returns after 5 bps one-way costs and reject it if the gross effect does not comfortably exceed turnover drag.

**Thesis critic:** approve. The proposed direction follows the stated inventory-unwind mechanism: after a directional move into a range with little overlap with the prior session, score the move for reversal. Range separation is a plausible, though imperfect, proxy for a one-sided episode; this remains a testable hypothesis, not evidence that inventories are actually unbalanced. Issues: ['Range separation is only a proxy for liquidity-provider inventory imbalance and may also reflect durable information; test stability and net performance.']

*Attempt 1* ok=False failure_class=**coding_bug** (ast_violation): Too complex: 232 AST nodes > 150
```python
def compute_signal(f, ops):
    """Rank negative 20-day z-score of today's outside-range fraction times the 1-day close return."""
    priorhigh = ops.delay(f.high, 1)
    priorlow = ops.delay(f.low, 1)
    upper = (f.high + priorhigh - ops.abs(f.high - priorhigh)) / 2
    lower = (f.low + priorlow + ops.abs(f.low - priorlow)) / 2
    rawoverlap = upper - lower
    overlap = (rawoverlap + ops.abs(rawoverlap)) / 2
    unionhigh = (f.high + priorhigh + ops.abs(f.high - priorhigh)) / 2
    unionlow = (f.low + priorlow - ops.abs(f.low - priorlow)) / 2
    outside = (f.high - f.low - overlap) / (unionhigh - unionlow)
    z = ops.ts_zscore(outside, 20)
    return ops.cs_rank(-z * ops.ret(f.close, 1))
```

*Attempt 2* ok=False failure_class=**coding_bug** (ast_violation): Too complex: 174 AST nodes > 150
```python
def compute_signal(f, ops):
    """Rank negative 20-day z-score of outside-range fraction times the 1-day close return."""
    ph = ops.delay(f.high, 1)
    pl = ops.delay(f.low, 1)
    w = f.high - f.low
    pw = ph - pl
    half = (w + pw) / 2
    sep = ops.abs((f.high + f.low - ph - pl) / 2)
    q = half - sep
    overlap = (q + ops.abs(q)) / 2
    outside = ops.safe_div(w - overlap, half + sep)
    z = ops.ts_zscore(outside, 20)
    return ops.cs_rank(-z * ops.ret(f.close, 1))
```

*Attempt 3* ok=False failure_class=**coding_bug** (ast_violation): Too complex: 158 AST nodes > 150
```python
def compute_signal(f, ops):
    """Rank negative 20-day z-score of the outside-range fraction times the 1-day return."""
    ph = ops.delay(f.high, 1)
    pl = ops.delay(f.low, 1)
    w = f.high - f.low
    half = (w + ph - pl) / 2
    sep = ops.abs((f.high + f.low - ph - pl) / 2)
    q = half - sep
    outside = ops.safe_div(w - (q + ops.abs(q)) / 2, half + sep)
    z = ops.ts_zscore(outside, 20)
    return ops.cs_rank(-z * f.ret_1d)
```

**Issues detected by deterministic checks (before/while repairing):** [{"attempt": 1, "class": "coding_bug", "error_type": "ast_violation", "detail": "Too complex: 232 AST nodes > 150"}, {"attempt": 2, "class": "coding_bug", "error_type": "ast_violation", "detail": "Too complex: 174 AST nodes > 150"}, {"attempt": 3, "class": "coding_bug", "error_type": "ast_violation", "detail": "Too complex: 158 AST nodes > 150"}]

### C004 Prior-Range Gap Acceptance: **rejected_dev** (wrong_sign)
*origin:* llm_generated  
*parent:* None  
*budget spent:* {'tokens': 42153, 'tool_calls': 3, 'seconds': 183.4}

**Thesis.** An overnight opening gap that places a stock beyond the prior session’s entire high-low range is a more informative price-discovery event than an ordinary gap. If the stock also closes beyond the breached range edge, the session has accepted rather than promptly rejected the new price level. Underreaction to overnight information and gradual institutional execution may then produce continued relative performance over the next open-to-open day.

**Counterparty / limits.** The counterparty is investors who fade apparent overnight overshoots or delay reacting to information incorporated at the open; gradual execution by informed institutions can leave price discovery incomplete. Limits include overnight gap risk, uncertainty about whether a move reflects information or temporary order imbalance, and the difficulty of shorting or holding volatile gap stocks. The conditional setup should occur less often than ordinary gaps, but the signal is intentionally limited to apparent range escapes that survive the session.

**Direction.** Score positively when the open gaps above the prior session high and the close remains above that high; score negatively when the open gaps below the prior session low and the close remains below that low. Larger accepted excursions relative to the prior day’s range receive larger absolute scores. Higher scores predict outperformance.  
**Stronger where.** Expected to be strongest for clear opening gaps beyond the prior day’s full range that remain accepted through the close, especially when the gap is large relative to that prior range. It should be most interpretable in liquid stocks with valid OHLC data and ordinary trading conditions.  
**Weaker/absent where.** Should be weak or absent when the open remains within the prior day’s range, when the close returns inside that range, or when the apparent escape is tiny relative to the prior range. It may also be unreliable around extreme volatility or large transient order imbalances, which OHLCV alone cannot distinguish from information.  
**Falsified if.** The accepted-gap score has no positive cross-sectional association with next-day open-to-open returns, or its apparent gross predictability disappears after realistic turnover costs and out-of-sample testing. Consistent reversal after accepted gaps would directly contradict the proposed underreaction mechanism.  
**Known effect.** Related to familiar gap-and-go, breakout, and post-event underreaction effects; this is not a claimed discovery. The proposed distinction is requiring the opening price to escape the entire prior-session range and the close to remain beyond the breached edge, rather than using an unconditional gap or generic close pressure.  
**Expected turnover.** high - High: the signal is event-driven and can change sharply from day to day. Evaluate net results after the specified 5 bps one-way cost, including turnover; do not assume the conditionality alone makes trading cheap.

**Revision of** None: New candidate; not a revision. It is a conditional range-escape acceptance hypothesis, not an unconditional overnight-gap or intraday-pressure signal.

**Thesis critic:** approve. The direction is consistent with the stated mechanism: if an information-driven gap is not rejected during the session, delayed reactions or gradual informed execution could support further relative gains (and losses for downside breaks). OHLCV cannot establish that a gap is information-driven, so this remains a testable hypothesis rather than a demonstrated mechanism. Issues: ['The proposed conditional gap-continuation angle is close to previously explored gap-drift and breakout families, so its distinctiveness is limited; avoid presenting it as a novel general mechanism.']

*Attempt 1* ok=False failure_class=**coding_bug** (ast_violation): Too complex: 166 AST nodes > 150
```python
def compute_signal(f, ops):
    """Rank winsorized accepted-gap excursions scaled by the prior session range."""
    hi = ops.delay(f.high, 1)
    lo = ops.delay(f.low, 1)
    span = hi - lo
    up = ops.safe_div(f.open - hi, span).where((f.open > hi) & (f.close > hi), 0)
    down = ops.safe_div(f.open - lo, span).where((f.open < lo) & (f.close < lo), 0)
    raw = up + down + (f.open + f.close + hi + lo) * 0
    return ops.cs_rank(ops.cs_winsor(raw))
```

*Attempt 2* ok=True
```python
def compute_signal(f, ops):
    """Rank winsorized accepted opening gaps scaled by the prior session range."""
    hi = ops.delay(f.high, 1)
    lo = ops.delay(f.low, 1)
    span = hi - lo
    raw = ops.safe_div((f.open - hi).where((f.open > hi) & (f.close > hi), (f.open - lo).where((f.open < lo) & (f.close < lo), 0)), span)
    return ops.cs_rank(ops.cs_winsor(raw))
```

**Issues detected by deterministic checks (before/while repairing):** [{"attempt": 1, "class": "coding_bug", "error_type": "ast_violation", "detail": "Too complex: 166 AST nodes > 150"}]

**Correctness checks:** causality replay passed=True (cuts ['2016-08-09', '2018-05-29', '2020-03-17']); coverage=1.00; complexity nodes=123, features=['close', 'high', 'low', 'open'], ops=['cs_rank', 'cs_winsor', 'delay', 'safe_div']

**Dev (2013-01-02..2018-12-21, 1504 days):** IC -0.0056 (NW t -2.02), IC>0 days 46%, years positive 2/6; gross SR -0.31, net SR -4.33 (95% CI -5.31..-3.41); turnover 1.57/day; quintile bps [3.144, -1.965, 6.575, -4.215, 0.416]; liquidity-tercile IC {low_liq: +0.0024, mid_liq: -0.0041, high_liq: -0.0119}; sector-neutral IC -0.0058; net SR by cost bps {0.0: -0.31, 2.5: -2.32, 5.0: -4.33, 10.0: -8.34}; DSR(dev, N=2) 3.0434693254177035e-20

**Dev gates:** passed=False; failed=['mean_ic>min', 'ic_tstat_nw', 'net_sharpe>min', 'mean_daily_turnover']

**Results critic:** The accepted-gap score has a negative mean IC (-0.0056) and negative gross Sharpe (-0.31), so the evidence points against the proposed continuation effect rather than merely showing a cost problem. IC is negative in four of six reported years and remains negative after sector neutralization. The bucket returns are non-monotonic. Net Sharpe is substantially worse (-4.33), with turnover also failing its gate. The development gates fail; this is not evidence to retain for validation. | recommendation=reject | thesis_supported=no | flags=['Negative mean IC and gross Sharpe, indicating the wrong direction before costs.', 'IC is negative in four of six reported years, though near zero in 2014 and 2018.', 'Net Sharpe is strongly negative and worsens with higher assumed costs.', 'Mean daily turnover exceeds its gate threshold.', 'Bucket returns are non-monotonic; sector-neutral IC is also negative.'] | lesson: A plausible event definition is not evidence of continuation: accepted gaps show negative or near-zero association in this development sample, and high turnover makes the already-negative performance worse.

### C005 Alternating-Session Inventory Reset: **rejected_dev** (cost_kill)
*origin:* llm_generated  
*parent:* None  
*budget spent:* {'tokens': 35933, 'tool_calls': 2, 'seconds': 131.1}

**Thesis.** Frequent sign changes in recent close-to-close returns may indicate repeated, short-lived order imbalances rather than a sustained information-driven repricing. If liquidity providers absorb impatient trades and then unwind inventory as pressure reverses, the latest move should tend to correct. The signal therefore favors the opposite of the latest return, with its strength scaled by how often returns have alternated over the recent window.

**Counterparty / limits.** Impatient traders who repeatedly cross the spread to respond to short moves may pay liquidity providers for immediacy. Liquidity providers can profit if the resulting inventory imbalances subsequently unwind, but their balance-sheet and inventory-risk limits constrain how much capital they can commit. Trading costs and the risk that an apparent alternation is actually information-driven also limit arbitrage.

**Direction.** Higher scores indicate expected outperformance: take the opposite side of the latest daily return, with greater weight when recent return signs have alternated more frequently.  
**Stronger where.** Stocks with frequent recent return sign changes and little cumulative directional drift, where repeated temporary inventory imbalances are plausible.  
**Weaker/absent where.** Sustained directional repricing, where repeated moves are more likely to reflect information than inventory resets; also weaker when recent returns have few sign changes.  
**Falsified if.** Among stocks with frequent recent sign alternation, the opposite of the latest return does not predict next-day relative open-to-open returns, or any gross relationship disappears after realistic trading costs.  
**Known effect.** Short-term reversal is a familiar effect. Conditioning its strength on recent sign alternation is an inventory-reset hypothesis, not a claim of a newly discovered effect.  
**Expected turnover.** medium - Material: the latest daily return changes each session and the signal is rebalanced daily. The expected medium turnover must still earn enough gross return to cover 5.0 bps one-way costs on traded notional.

**Revision of** Pre-screened C005 sketch: Alternating-Session Inventory Reset: No mechanism or direction change. The formula and six-return observation window are made explicit for implementation while preserving the sketch's sign-alternation weighting.

**Thesis critic:** approve. The proposed direction follows the stated hypothesis: if recent moves tend to be temporary inventory imbalances, fading the latest return is plausible, and frequent sign changes serve as a proxy for short-lived rather than persistent pressure. Sign alternation is an imperfect proxy, not direct evidence of inventory, but that is a testable limitation rather than a defect in the mechanism. Issues: ['Sign alternation may reflect noise or other price dynamics, not specifically liquidity-provider inventory; it is an imperfect mechanism proxy.', 'Specify zero-return treatment and a minimum count of valid adjacent pairs consistently in code.']

*Attempt 1* ok=True
```python
def compute_signal(f, ops):
    """Rank negative daily return times the five-pair sign-alternation frequency, requiring three valid pairs."""
    r = f.ret_1d
    lag = ops.delay(r, 1)
    valid = (r == r) & (lag == lag)
    alt = (ops.sign(r) != ops.sign(lag)).where(valid)
    freq = ops.ts_mean(alt, 5).where(ops.ts_sum(valid, 5) >= 3)
    return ops.cs_rank(-r * freq)
```

**Correctness checks:** causality replay passed=True (cuts ['2016-08-09', '2018-05-29', '2020-03-17']); coverage=1.00; complexity nodes=104, features=['ret_1d'], ops=['cs_rank', 'delay', 'sign', 'ts_mean', 'ts_sum']

**Dev (2013-01-02..2018-12-21, 1504 days):** IC +0.0073 (NW t +1.69), IC>0 days 51%, years positive 4/6; gross SR +0.35, net SR -4.21 (95% CI -5.33..-3.38); turnover 1.37/day; quintile bps [4.765, 4.867, 5.193, 5.547, 6.005]; liquidity-tercile IC {low_liq: -0.0007, mid_liq: +0.0071, high_liq: +0.0147}; sector-neutral IC +0.0078; net SR by cost bps {0.0: +0.35, 2.5: -1.93, 5.0: -4.21, 10.0: -8.75}; DSR(dev, N=3) 1.074090432356795e-30

**Dev gates:** passed=False; failed=['ic_tstat_nw', 'net_sharpe>min']

**Results critic:** The signal has a small positive mean IC and monotonic bucket returns, but the IC is not statistically strong enough to pass its gate. More decisively, gross Sharpe is only modest and net Sharpe is strongly negative under the stated costs, with the confidence interval also below zero. The relationship is weaker in low-liquidity stocks, not concentrated there, but varies by year and is negative in 2013–2014. | recommendation=reject | thesis_supported=partly | flags=['Net Sharpe is -4.21 at the stated cost assumption, and the 95% confidence interval is entirely negative.', 'The IC t-statistic is 1.69, below the required 2.5.', 'IC is negative in 2013 and 2014, then positive in each reported year from 2015 through 2018.', 'The effect is weakest in the low-liquidity tercile and strongest in the high-liquidity tercile.'] | lesson: A weak positive gross reversal pattern is not enough to support the inventory-reset thesis as a tradable signal when realistic costs erase it and statistical strength is insufficient.

### C006 Volume-Burst Recovery of Trading Capacity: **rejected_thesis** (unsound_thesis)
*origin:* llm_generated  
*parent:* None  
*budget spent:* {'tokens': 12307, 'tool_calls': 0, 'seconds': 30.1}

**Thesis.** A sharp one-day increase in dollar volume can accompany temporary urgent selling and transfer of inventory to liquidity providers. If dollar volume returns toward its recent baseline by the close of the next session, the temporary execution pressure may have passed, leaving less supply to absorb and allowing a relative rebound over the following open-to-open day. The signal uses volume only, so it is a noisy proxy for this mechanism and should be expected to work only when bursts disproportionately reflect temporary sell-side pressure.

**Counterparty / limits.** Urgent institutional sellers may accept price concessions to complete a transfer quickly; liquidity providers absorb the flow but face inventory and adverse-selection risk. Once activity normalizes, those providers may unwind inventory and the temporary concession may partly reverse. Capital and inventory constraints can make liquidity provision costly during the burst, while the signal waits for normalization rather than trading into peak activity. The mechanism is limited because dollar volume does not reveal trade direction or distinguish forced transfers from information-driven activity.

**Direction.** Assign higher scores to stocks whose current dollar volume is close to its trailing baseline after a prior-day volume burst; persistent high activity and stocks far from normal volume receive lower scores.  
**Stronger where.** After an isolated, unusually high-volume session followed by a return toward the prior 20-session dollar-volume baseline. It should be strongest where the burst reflects temporary urgent selling rather than new information.  
**Weaker/absent where.** When high activity persists, when the prior session was not unusually active, or when bursts are primarily information-driven or buyer-initiated. The effect should also be weak if volume normalization does not identify the end of temporary selling pressure.  
**Falsified if.** Stocks with a prior-day volume burst and current volume near baseline fail to outperform on the next open-to-open return, or any gross association disappears after realistic turnover costs; the thesis is especially weakened if results are no stronger for normalized post-burst names than for other names.  
**Known effect.** Related to familiar liquidity-provision, temporary price-impact reversal, and post-shock liquidity-recovery ideas; this is a narrower volume-only normalization variant, not a claim of a new established effect.  
**Expected turnover.** medium - Potentially material: the score changes with daily volume normalization, and daily rebalancing incurs the stated cost on traded notional. The post-event timing avoids trading during the burst, but the signal must demonstrate net value after turnover costs.

**Revision of** C006 pre-screened sketch: Volume-Burst Recovery of Trading Capacity: Developed the proposed volume-normalization mechanism while retaining its direction, 20-session baselines, and formula structure. Clarified that volume is an imperfect proxy for urgent selling, so the thesis depends on the burst being disproportionately associated with temporary sell-side pressure.

**Thesis critic:** reject. The proposed liquidity-provider unwind could support a rebound after temporary sell-side price pressure, but the score observes only dollar volume. A burst followed by normalized volume does not establish that selling occurred, that prices were conceded, or that providers accumulated inventory to unwind. Without a reason these volume-only events disproportionately represent temporary sell pressure, the mechanism does not imply the stated positive direction. Issues: ['The signal cannot identify sell-side pressure or a price concession, yet those are necessary links in the stated rebound mechanism.']

### C007 Broad-Turnover Flow-Shock Reversal: **rejected_dev** (cost_kill)
*origin:* llm_generated  
*parent:* None  
*budget spent:* {'tokens': 48381, 'tool_calls': 2, 'seconds': 207.3}

**Thesis.** An unusually high aggregate trading-volume day paired with a broad market move may reflect temporary basket demand or supply (for example, index and ETF flows) as well as information. If the flow component pushes prices away from fair value, stocks that historically respond most strongly to this high-turnover market move should partially reverse afterward. The signal targets that conditional reversal, not ordinary market beta.

**Counterparty / limits.** The counterparty is the price-insensitive basket trader whose urgency moves correlated stocks together; liquidity providers and arbitrageurs absorb the flow but may require compensation for inventory and adverse-selection risk. The effect could persist because identifying and hedging temporary basket pressure is risky, and daily trading costs constrain smaller strategies. The mechanism is only a hypothesis: high turnover can also accompany genuine information, which would not reverse.

**Direction.** Estimate each stock’s sensitivity to the interaction of broad-market return and an aggregate dollar-volume surprise. On day t, score stocks negatively with that sensitivity times the day-t interaction: stocks more exposed to an unusually high-turnover market move receive lower scores, whether the move is up or down. Higher scores therefore predict relative outperformance over the next open-to-open interval.  
**Stronger where.** Should be strongest on days when the cross-sectional median market return is sizable and aggregate dollar volume is unusually high relative to its trailing baseline, particularly if the move appears broad rather than concentrated in a few stocks.  
**Weaker/absent where.** Should be weak on ordinary-volume days, on narrow stock-specific moves, and when high-turnover market moves reflect durable information. It may also be weak for stocks whose returns have little historical sensitivity to the volume-conditioned broad move.  
**Falsified if.** The exposure-weighted reversal does not predict next open-to-open relative returns, or the effect is as strong on ordinary-volume days as on high-volume market-move days. Persistent continuation after these shocks, especially after controlling for ordinary market exposure, would also contradict the proposed temporary-flow mechanism.  
**Known effect.** Related to temporary price pressure and reversal, but the proposed conditioning mechanism—stock-specific sensitivity to the interaction of broad market direction and aggregate dollar-volume surprise—is a distinct, testable variant. It is not claimed as a new discovery.  
**Expected turnover.** medium - The conditional shock may limit trading on quiet days, but the signal still changes with daily market moves and can incur material turnover on event days. Evaluate net of the specified 5 bps one-way cost; the thesis is not attractive if gross returns are small or concentrated in costly daily position changes.

**Thesis critic:** approve. The direction follows the proposed mechanism: if unusually high-turnover broad-market moves include temporary basket pressure, stocks historically more exposed to that conditional move should reverse more afterward. The thesis appropriately notes that genuine information can instead produce continuation; the mechanism is plausible, not guaranteed. Issues: ['The conditional exposure could be noisy or unstable; use adequate minimum history without sacrificing broad coverage.', 'Clarify the volume-surprise normalization and high-volume gate to align the implemented signal with the stated mechanism.']

*Attempt 1* ok=True
```python
def compute_signal(f, ops):
    """Negative lagged 60-day return-shock correlation times the current interaction of broad return and 20-day dollar-volume surprise."""
    ret = ops.cs_winsor(f.ret_1d)
    vol = ops.cs_winsor(f.dollar_volume)
    market = ret - ops.cs_demean(ret)
    flow = vol - ops.cs_demean(vol)
    shock = market * ops.ts_zscore(flow, 20)
    exposure = ops.delay(ops.ts_corr(ret, shock, 60), 1)
    return -exposure * shock
```

**Correctness checks:** causality replay passed=True (cuts ['2016-10-14', '2018-07-12', '2020-04-07']); coverage=0.89; complexity nodes=101, features=['dollar_volume', 'ret_1d'], ops=['cs_demean', 'cs_winsor', 'delay', 'ts_corr', 'ts_zscore']

**Dev (2013-01-02..2018-12-21, 1425 days):** IC +0.0084 (NW t +2.05), IC>0 days 53%, years positive 5/6; gross SR +0.84, net SR -2.77 (95% CI -3.52..-1.81); turnover 1.04/day; quintile bps [3.615, 3.76, 4.443, 5.562, 5.983]; liquidity-tercile IC {low_liq: +0.0079, mid_liq: +0.0087, high_liq: +0.0088}; sector-neutral IC +0.0054; net SR by cost bps {0.0: +0.84, 2.5: -1.00, 5.0: -2.77, 10.0: -5.94}; DSR(dev, N=4) 1.5814811922494658e-18

**Dev gates:** passed=False; failed=['ic_tstat_nw', 'net_sharpe>min']

**Results critic:** The signal has a small positive mean IC and monotonic bucket returns, but the IC t-statistic misses its gate and net Sharpe is strongly negative, with a 95% confidence interval entirely below zero. Gross Sharpe is positive, so costs are the decisive failure. The evidence is not concentrated in low-liquidity names, sector-neutral IC remains positive, and market beta is low. The reported metrics do not establish whether the effect is stronger under the thesis's specified high-volume, broad-move conditions. | recommendation=reject | thesis_supported=partly | flags=['Net Sharpe is -2.77 at 5 bps, and is negative even at 2.5 bps.', 'The net-Sharpe 95% confidence interval is entirely below zero.', 'IC t-statistic of 2.05 misses the 2.5 gate.', 'No reported conditional comparison verifies that the effect is stronger on high-volume broad-move days than on ordinary-volume or narrow-move days.'] | lesson: Positive gross association and monotonic buckets are insufficient when the strategy fails after costs. Test the stated conditioning mechanism directly and require viable net performance before retaining the signal.

### C008 High-Activity Price-Resolution Failure: **rejected_dev** (wrong_sign)
*origin:* llm_generated  
*parent:* None  
*budget spent:* {'tokens': 41094, 'tool_calls': 2, 'seconds': 168.2}

**Thesis.** A session with unusually high trading activity and a wide intraday range but little net close-to-close movement reflects intense disagreement without durable price discovery. When speculative attention fuels that disagreement, demand for volatile, attention-grabbing stocks can temporarily push prices above fundamentals; as that demand fades, these stocks should underperform over the next open-to-open day.

**Counterparty / limits.** The counterparties are liquidity providers and rational investors taking the other side of attention-driven demand. They may be compensated for absorbing short-lived speculative flows, but cannot eliminate the premium immediately because shorting is risky and costly, especially when prices can move sharply during high-disagreement sessions. The proposed edge is limited to the next day and may be capacity-constrained in the most volatile names.

**Direction.** Lower scores for stocks with high abnormal dollar volume and high intraday range relative to their net close-to-close move; higher scores for stocks without that combination. Higher score predicts relative outperformance.  
**Stronger where.** When both abnormal dollar volume and intraday range are elevated while the absolute close-to-close return remains small; the thesis is about active but unresolved trading, not simply high volatility.  
**Weaker/absent where.** When trading activity is ordinary, the range is narrow, or a large net move indicates that the session resolved in a clear direction. It should also weaken if high activity primarily reflects informed trading rather than speculative disagreement.  
**Falsified if.** The high-activity, high-range, low-net-move stocks do not underperform the next day, or any gross effect disappears after realistic turnover costs and is not concentrated in the specified unresolved-session conditions.  
**Known effect.** Related to behavioral disagreement and attention-driven overpricing, but this specific interaction is not a claim of a new established effect. It is distinct from directional close-location pressure: it uses high activity and range paired with little net price resolution, without assigning meaning to the direction of the close.  
**Expected turnover.** high - High: the signal is refreshed daily and may concentrate in volatile, expensive-to-trade stocks. Evaluate net performance after the stated 5 bps one-way cost and reject it if the effect does not survive turnover.

**Thesis critic:** approve. The proposed direction is coherent if high activity and large intraday excursions proxy for attention-driven speculative demand that temporarily overprices the stock, followed by demand fading. The features do not directly identify attention or overpricing, so this remains a testable hypothesis rather than a demonstrated mechanism; that limitation does not contradict the stated direction. Issues: ['High volume and range are only proxies for attention-driven buying; the proposed features cannot distinguish speculative demand from informed or balanced trading.', 'Check that the small-floor choice and winsorization do not make the score dominated by near-zero daily returns.']

*Attempt 1* ok=True
```python
def compute_signal(f, ops):
    """Negate the product of cross-sectional ranks of winsorized churn and 20-day log dollar-volume surprise."""
    churn = ops.cs_winsor(ops.safe_div(f.range_hl, ops.abs(f.ret_1d) + 0.001))
    activity = ops.cs_winsor(ops.log(f.dollar_volume) - ops.log(ops.ts_median(f.dollar_volume, 20)))
    return -1.0 * ops.cs_rank(churn) * ops.cs_rank(activity)
```

**Correctness checks:** causality replay passed=True (cuts ['2016-08-09', '2018-05-29', '2020-03-17']); coverage=1.00; complexity nodes=91, features=['dollar_volume', 'range_hl', 'ret_1d'], ops=['abs', 'cs_rank', 'cs_winsor', 'log', 'safe_div', 'ts_median']

**Dev (2013-01-02..2018-12-21, 1504 days):** IC -0.0076 (NW t -3.20), IC>0 days 46%, years positive 1/6; gross SR -1.20, net SR -7.87 (95% CI -9.20..-6.73); turnover 1.18/day; quintile bps [6.687, 5.862, 5.354, 4.419, 4.124]; liquidity-tercile IC {low_liq: -0.0042, mid_liq: -0.0111, high_liq: -0.0087}; sector-neutral IC -0.0039; net SR by cost bps {0.0: -1.20, 2.5: -4.54, 5.0: -7.87, 10.0: -14.52}; DSR(dev, N=5) 3.036839325518599e-97

**Dev gates:** passed=False; failed=['mean_ic>min', 'ic_tstat_nw', 'net_sharpe>min']

**Results critic:** The signal fails the development gates and runs in the opposite direction from the thesis: IC is negative, and bucket returns decline from 6.687 to 4.124 bps across the reported buckets. Gross Sharpe is also negative, so this is not solely a transaction-cost failure. IC is negative in five of six years and the sector-neutral IC remains negative. Turnover is high enough that costs further worsen results. | recommendation=reject | thesis_supported=no | flags=['Negative IC and bucket-return ordering contradict the predicted underperformance of high-activity, high-range, low-net-move stocks.', 'Gross Sharpe is negative, with net Sharpe deteriorating substantially as assumed costs rise.', 'Mean daily turnover is high at 1.183.'] | lesson: A clear and mostly persistent wrong-sign result is evidence against the stated effect, not a reason to relabel or reverse it. Evaluate gross direction before attributing failure to costs.

## Failure diagnosis log (auto-filled fields 1-5; fields 6-7 are for the human/system-revision record)

- **C001 Intraday Directional Efficiency** (rejected_thesis; origin: llm_generated)
  1. Input: scope+feature contract, memory of prior candidates, thesis request (new idea)
  2. Output: thesis `Intraday Directional Efficiency`, code attempts: 0
  3. Evidence: thesis critic rejected: ['Rejecting for near-duplication, not because the proposed direction is impossible or the formula is infeasible.']
  4. Detected by system: by LLM thesis critic
  5. Root cause (rule-based diagnosis): unsound_thesis
  6. Process change: TO FILL in docs/SYSTEM_REVISIONS.md
  7. Verification on new cases: TO FILL (rerun same budget, compare)
- **C002 Intraday-Return Persistence Across Sessions** (rejected_dev; origin: llm_generated)
  1. Input: scope+feature contract, memory of prior candidates, thesis request (new idea)
  2. Output: thesis `Intraday-Return Persistence Across Sessions`, code attempts: 1
  3. Evidence: dev IC -0.0057 (t -1.49); gross SR -0.71 -> net SR -2.51 at 5.0 bps; turnover 0.56
  4. Detected by system: yes, by deterministic checks
  5. Root cause (rule-based diagnosis): no_signal
  6. Process change: TO FILL in docs/SYSTEM_REVISIONS.md
  7. Verification on new cases: TO FILL (rerun same budget, compare)
- **C003 Range-Overlap Compression Rebound** (invalid_code; origin: llm_generated)
  1. Input: scope+feature contract, memory of prior candidates, thesis request (new idea)
  2. Output: thesis `Range-Overlap Compression Rebound`, code attempts: 3
  3. Evidence: coding_bug detected at attempt 1: Too complex: 232 AST nodes > 150 | coding_bug detected at attempt 2: Too complex: 174 AST nodes > 150 | coding_bug detected at attempt 3: Too complex: 158 AST nodes > 150
  4. Detected by system: yes, by deterministic checks
  5. Root cause (rule-based diagnosis): coding_bug
  6. Process change: TO FILL in docs/SYSTEM_REVISIONS.md
  7. Verification on new cases: TO FILL (rerun same budget, compare)
- **C004 Prior-Range Gap Acceptance** (rejected_dev; origin: llm_generated)
  1. Input: scope+feature contract, memory of prior candidates, thesis request (new idea)
  2. Output: thesis `Prior-Range Gap Acceptance`, code attempts: 2
  3. Evidence: coding_bug detected at attempt 1: Too complex: 166 AST nodes > 150 | dev IC -0.0056 (t -2.02); gross SR -0.31 -> net SR -4.33 at 5.0 bps; turnover 1.57
  4. Detected by system: yes, by deterministic checks
  5. Root cause (rule-based diagnosis): wrong_sign
  6. Process change: TO FILL in docs/SYSTEM_REVISIONS.md
  7. Verification on new cases: TO FILL (rerun same budget, compare)
- **C005 Alternating-Session Inventory Reset** (rejected_dev; origin: llm_generated)
  1. Input: scope+feature contract, memory of prior candidates, thesis request (new idea)
  2. Output: thesis `Alternating-Session Inventory Reset`, code attempts: 1
  3. Evidence: dev IC +0.0073 (t +1.69); gross SR +0.35 -> net SR -4.21 at 5.0 bps; turnover 1.37
  4. Detected by system: yes, by deterministic checks
  5. Root cause (rule-based diagnosis): cost_kill
  6. Process change: TO FILL in docs/SYSTEM_REVISIONS.md
  7. Verification on new cases: TO FILL (rerun same budget, compare)
- **C006 Volume-Burst Recovery of Trading Capacity** (rejected_thesis; origin: llm_generated)
  1. Input: scope+feature contract, memory of prior candidates, thesis request (new idea)
  2. Output: thesis `Volume-Burst Recovery of Trading Capacity`, code attempts: 0
  3. Evidence: thesis critic rejected: ['The signal cannot identify sell-side pressure or a price concession, yet those are necessary links in the stated rebound mechanism.']
  4. Detected by system: by LLM thesis critic
  5. Root cause (rule-based diagnosis): unsound_thesis
  6. Process change: TO FILL in docs/SYSTEM_REVISIONS.md
  7. Verification on new cases: TO FILL (rerun same budget, compare)
- **C007 Broad-Turnover Flow-Shock Reversal** (rejected_dev; origin: llm_generated)
  1. Input: scope+feature contract, memory of prior candidates, thesis request (new idea)
  2. Output: thesis `Broad-Turnover Flow-Shock Reversal`, code attempts: 1
  3. Evidence: dev IC +0.0084 (t +2.05); gross SR +0.84 -> net SR -2.77 at 5.0 bps; turnover 1.04
  4. Detected by system: yes, by deterministic checks
  5. Root cause (rule-based diagnosis): cost_kill
  6. Process change: TO FILL in docs/SYSTEM_REVISIONS.md
  7. Verification on new cases: TO FILL (rerun same budget, compare)
- **C008 High-Activity Price-Resolution Failure** (rejected_dev; origin: llm_generated)
  1. Input: scope+feature contract, memory of prior candidates, thesis request (new idea)
  2. Output: thesis `High-Activity Price-Resolution Failure`, code attempts: 1
  3. Evidence: dev IC -0.0076 (t -3.20); gross SR -1.20 -> net SR -7.87 at 5.0 bps; turnover 1.18
  4. Detected by system: yes, by deterministic checks
  5. Root cause (rule-based diagnosis): wrong_sign
  6. Process change: TO FILL in docs/SYSTEM_REVISIONS.md
  7. Verification on new cases: TO FILL (rerun same budget, compare)

## Honest limitations of this run
- Survivorship-biased universe; free vendor data; sector labels are current.
- Costs are a flat-bps assumption (no impact/borrow). Gate thresholds are placeholders until calibrated with placebo runs.
- Validation was accessed repeatedly during selection (counted above); the final holdout is the only clean test and is reserved.
- LLM training data may overlap the historical sample; restricting features does not eliminate that risk.
