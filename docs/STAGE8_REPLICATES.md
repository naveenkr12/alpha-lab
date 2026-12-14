# Stage 8: replicate batches, 200-node arm vs 150-node control (protocol v0.5), 2026-10-25

Question left open by v05_1: revision #18 (PIT universe) and #19 (node limit 200) were confounded. Design: 3 replicates per arm, identical in everything (protocol v0.5, PIT universe, 8 ideas,
400k token budget, 2 repairs, cross-run memory, rich feedback, novelty check, 6 paper cards, gpt-6-luna); only `gates.dev.max_complexity_nodes` differs (`config/protocol_v05.yaml` = 200,
`config/protocol_v05_n150.yaml` = 150). Runs were executed in parallel so every replicate saw almost the same cross-run memory (the later-started ones saw 1-4 partial runs of the others).
Holdout never touched; 0 validation accesses (nothing passed dev).

| arm | runs | thesis rejected | backtested | invalid code | node-limit hits / implementation attempts | best dev IC t | mean tokens/run |
|---|---|---|---|---|---|---|---|
| 200 nodes | v05_1, v05_2, v05_3 | 14 | 11 | 1 | 6 / 18 | 1.50 | 226k |
| 150 nodes (control) | n150_1, n150_2, n150_3 | 12 | 13 | 0 | 5 / 20 | 1.90 | 208k |

Reading (honest):
* **Nothing qualified in 6 batches (48 ideas, including v05_1).** Best dev IC t-stat per run: 0.49, 0.87, 1.50 (200 nodes) and 1.59, 0.91, 1.90 (150 nodes); the old gate needs 2.33.
* **No measurable benefit from 200 nodes.** The implementer is told the limit, so it writes longer code when it gets more room: the hit rate stayed about the same (33% vs 25%), and the 200-node arm even had the only `invalid_code` (v05_2:C006). Differences between arms are within noise at n = 3 per arm.
* About 40-50% of ideas die at the thesis critic in both arms; this, not code length, is the dominant loss.
* Combined with v05_1, the PIT universe (#18) shows no sign of producing better ideas either: the best t across the three v0.5 200-node runs is 1.50, below the old-universe near-miss (2.31).
* Revision #19 is therefore "kept at the user's request, no measured benefit". Reverting is one number in each config.
* Caveat: 3 replicates per arm, one model, ideas are correlated across runs (shared memory). This is a screening comparison, not a significance test.
