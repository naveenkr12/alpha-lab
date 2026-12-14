# Stage 7: first real batch on protocol v0.5 (PIT universe + node limit 200), run v05_1, 2026-10-25

Command: `--config config/protocol_v05.yaml run --llm openai --run-id v05_1 --max-ideas 8 --critic-prompt v2 --cross-memory --rich-feedback --novelty-check --paper-cards 6`
Same budget as the v03 batches (8 ideas, 400k tokens, 2 repairs, 6 validation accesses), model gpt-6-luna. One replicate. Holdout not touched; 0 validation accesses.

| run | protocol | thesis rejected | rejected at dev | invalid | best dev IC t | tokens | node-limit hits / implementation attempts |
|---|---|---|---|---|---|---|---|
| v03_1 | 0.3 | 2 | 6 | 0 | 2.31 | 192k | 0 / 6 |
| v03_2 | 0.3 | 4 | 4 | 0 | 1.64 | 185k | 0 / 5 |
| v03_3 | 0.3 | 4 | 3 | 1 | 0.37 | 224k | 4 / 9 (limit 150) |
| v03_4 | 0.3 | 4 | 4 | 0 | 1.33 | 178k | 0 / 4 |
| **v05_1** | **0.5** | **4** | **4** | **0** | **0.49** | **238k** | **1 / 6 (limit 200)** |

Result: no candidate qualified (4 thesis rejections, 4 backtested ideas all with dev IC t between -0.47 and +0.49, all net Sharpe < 0). The best earlier near-misses
(v03_1:C008 t 2.31) came from the OLD universe; nothing comparable appeared on the PIT universe. With one replicate this does NOT show the PIT universe removes alpha;
it is also consistent with the earlier ideas having been survivorship-flattered, with this batch simply drawing weaker ideas, or both.

Node limit: 1 of 6 implementation attempts exceeded 200 nodes (252), versus 4 of 9 above 150 in v03_3; no idea was lost to "Too complex". Not enough data to say the new limit helps beyond
removing the one failure mode seen before.

Confounds: the batch changes the universe (#18) AND the node limit (#19) AND draws from a larger cross-run memory (earlier ideas listed), so no single cause can be assigned. A clean read needs
several replicates, and a v0.5 batch with limit 150 (one number in the config) to separate #18 from #19.

Token cost: 238k of the 400k budget (higher than the v03 batches because of longer cross-run memory and paper-card context).
