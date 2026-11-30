# AGENTS.md — AI Model Advisor

Read README.md, docs/CONTROLLED_EXPERIMENT_PROTOCOL.md, docs/BENCHMARK_RUNNER.md and docs/BENCHMARK_ANALYSIS.md before modifying evaluation logic. Check open issues and PRs; preserve unrelated work, especially the separate accessibility PR.

## Shared engineering reference

Consult the [Engineering Reference Library](https://github.com/taiduc1302/design-reference-library/tree/main/engineering), [catalog](https://github.com/taiduc1302/design-reference-library/blob/main/engineering/catalog.json), [reuse workflow](https://github.com/taiduc1302/design-reference-library/blob/main/engineering/REUSE_WORKFLOW.md) and [acceptance contract](https://github.com/taiduc1302/design-reference-library/blob/main/engineering/AGENT_ACCEPTANCE_CONTRACT.md) before proposing new functionality. Prefer existing Advisor implementations; library entries are research leads, not authorization to install, copy or execute software. Record relevant ENG IDs, baseline, evidence, actual tests and limitations locally. Never publish private data or raw prompts.

## First reuse pilot (review-only)

ENG-032/033/038/039: inspect existing benchmark suite, runner, experiment protocol and judges before changes. Frozen schedules, prompt hashes, missing pairs, attempt markers and deterministic text/JSON judging already exist. Do not build another benchmark engine. Candidate gap: benchmark_runner.fixtures compares evaluator_id and validates check coverage/modes, but does not itself recompute the oracle content digest; benchmark_suite generates an evaluator ID from the checks hash. Test whether changing expected values while retaining the identifier can pass fixture validation. Inspect custom evaluator compatibility before any fix. Separate provider/infrastructure failure from candidate outcome; distinguish offline fixtures from live evidence. Reproduced on isolated source slices; targeted digest check and seven offline regression cases added in PR #30. Full checkout regression remains NOT_RUN. Custom evaluator IDs are legacy labels, not content-integrity evidence.

Use synthetic offline tests; no provider calls, production routing promotion, new dependencies or GitHub Actions for this pilot. Preserve existing explicit opt-in execution and review-only gates. Record exact commands and NOT_RUN checks. Work on a dedicated branch; no merge without explicit owner confirmation.
