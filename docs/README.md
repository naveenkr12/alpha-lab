# Documentation index

The documents were written as the project evolved, and many record a stage of development. Suggested reading order:

## 1. Start here
| Document | What it covers |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | Module map, data flow of one candidate, how the system itself is evaluated |
| [SCOPE.md](SCOPE.md) | Scope specification and assumption register: universe, timing, costs, splits, known limitations |
| [OPERATOR_MANUAL.md](OPERATOR_MANUAL.md) | What the human operator does when the system disappoints |
| [EVALUATION_RESULTS.md](EVALUATION_RESULTS.md) | First real-model runs: multi-agent vs single-agent vs no-critic ablation, placebo tests, a dev-pass/validation-fail case study |
| [SYSTEM_REVISIONS.md](SYSTEM_REVISIONS.md) | Change log of every system revision (prompts, validators, workflow, memory) and its evidence |

## 2. Development stages (chronological)
| Document | Stage |
|---|---|
| [V02_CHANGES.md](V02_CHANGES.md) | v0.2: LLM cost safety, audit trail, manifests, human gate, resumable runs, placebo runs |
| [GENERATOR_BASELINE.md](GENERATOR_BASELINE.md) | Idea-generator baseline before any generator changes |
| [GENERATOR_AFTER_STAGE1.md](GENERATOR_AFTER_STAGE1.md), [GENERATOR_AFTER_STAGE1B.md](GENERATOR_AFTER_STAGE1B.md) | Stage 1: cross-run memory, rich feedback and the novelty check |
| [STAGE4_PLAN.md](STAGE4_PLAN.md), [STAGE4_CALIBRATION.md](STAGE4_CALIBRATION.md), [STAGE4_RESCORE.md](STAGE4_RESCORE.md), [GENERATOR_AFTER_STAGE4.md](GENERATOR_AFTER_STAGE4.md) | Stage 4: protocol v0.2 (5-day horizon) |
| [GENERATOR_AFTER_STAGE5A.md](GENERATOR_AFTER_STAGE5A.md), [GENERATOR_AFTER_CARDS2.md](GENERATOR_AFTER_CARDS2.md) | Stage 5a: literature "paper cards" |
| [STAGE5B_CALIBRATION.md](STAGE5B_CALIBRATION.md), [GENERATOR_AFTER_STAGE5B.md](GENERATOR_AFTER_STAGE5B.md) | Stage 5b: public macro, market and ETF data (protocol v0.3) |
| [STAGE6_CALIBRATION.md](STAGE6_CALIBRATION.md) | Stage 6: protocol v0.4 (smoothed book, net P&L t-stat gate) |
| [PIT_UNIVERSE.md](PIT_UNIVERSE.md) | Point-in-time S&P 500 universe (protocol v0.5) |
| [STAGE7_CALIBRATION.md](STAGE7_CALIBRATION.md), [STAGE7_BATCH_v05_1.md](STAGE7_BATCH_v05_1.md) | Stage 7: calibration and first batch on protocol v0.5 |
| [STAGE8_REPLICATES.md](STAGE8_REPLICATES.md) | Stage 8: replicate batches and the complexity-limit experiment |
| [NUDGE.md](NUDGE.md) | Researcher nudge (typed or spoken human direction) |
| [STAGE9_TESTS_AND_EXPERIMENTS.md](STAGE9_TESTS_AND_EXPERIMENTS.md) | Stage 9: global trial ledger, planted-effect power tests, critic shadow runs |
| [STAGE10_DEDUP_AND_WEAK.md](STAGE10_DEDUP_AND_WEAK.md) | Stage 10: data-driven duplicate detection, revisions for ideas that are weak after costs |

## 3. Pre-registration
| Document | |
|---|---|
| [PREREG_OVX_LEAD.md](PREREG_OVX_LEAD.md) (+ `.sha256`) | A hypothesis pre-registered before any holdout access; the hash freezes the text |
| [PREREG_OVX_LEAD_AMENDMENT1.md](PREREG_OVX_LEAD_AMENDMENT1.md) | Amendment, also written before any holdout access |

Some stage documents mention `*_dev` folders and "PREVIEW" status. These refer to the build-in-preview, promote-after-review workflow used during development.
The promoted code is what is in this repository.
