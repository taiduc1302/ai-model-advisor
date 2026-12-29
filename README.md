# AI Model Advisor

**Choose an AI model, reasoning effort and execution mode for a task, then learn from the actual outcome.** AI Model Advisor is a local-first, evidence-driven Python project with a small web UI and CLI. Its recommendations are heuristic; they are not calibrated success probabilities or proof that a model will succeed.

## See the workflow

![An illustration of AI Model Advisor's local three-step workflow: describe a task, inspect a heuristic model recommendation, and optionally record an outcome. All values are fictional.](docs/media/ui-walkthrough.svg)

*Illustration only — fictional model names, scores and metrics; this is not a live model execution, recorded video or benchmark.*

## Screenshots — local web UI

**1. Task input and preferences**

<a href="docs/media/advisor-home.webp"><img src="docs/media/advisor-home.webp" alt="Dark desktop UI with a task entry area, optimization priority controls and provider selector." width="560"></a>

**2. Example primary recommendation**

<a href="docs/media/advisor-recommendation.webp"><img src="docs/media/advisor-recommendation.webp" alt="Cropped recommendation screenshot showing a synthetic primary model suggestion and its score." width="560"></a>

The recommendation screenshot is **cropped**; it does not show the complete fallback, escalation and feedback sections. The [workflow diagram above](docs/media/ui-walkthrough.svg) explains those parts, using fictional values.

**Image provenance:** Browser-rendered screenshots of the **`main` UI baseline** at `7a8056bad3dbd76ec5c6ea3592c47c3140cd1743`, captured in an isolated Chromium environment using *synthetic example API data*. The images demonstrate the interface layout, not a live provider benchmark or a fully verified packaged build. They are older than the comparison table ([PR #23](https://github.com/taiduc1302/ai-model-advisor/pull/23)), so the current page looks different. The display and accessibility changes of [PR #25](https://github.com/taiduc1302/ai-model-advisor/pull/25) are not in them either.

## Try the web interface locally

Requires Python 3.11+:

```bash
python -m pip install -e .
ai-model-advisor-web
```

Open **http://127.0.0.1:8765** on the same computer (the server is loopback-only). No account or provider API key is needed to explore recommendations.

### 60-second walkthrough

1. **Describe a task.** Example: "Review my Python repository, identify why the integration tests fail, propose a safe fix and explain how to verify it."
2. **Choose a priority.** Balanced, Quality, Cost or Speed. Optionally limit the provider.
3. **Find best configuration.** Inspect the **primary suggestion**, its reasoning effort and execution mode. The app also explains a lower-priced fallback *when one qualifies*, escalation guidance and personal evidence.
4. **Run the work in your own AI tool.** The Advisor recommends a configuration; this button does **not** execute a model.
5. **Optionally record what happened.** Select success, partial success or failure, and enter time/cost if known. The feedback record contains configuration and metrics, not the task's original text.

### How the recommendation loop works

```mermaid
flowchart TD
    A["Describe task"] --> B["Select priority and provider"]
    B --> C["Local advisor: registry + workload heuristics"]
    C --> D["Primary recommendation"]
    C --> E["Qualified cheaper alternative, if any"]
    C --> F["Escalation guidance"]
    D --> G["Run the work separately"]
    E --> G
    F --> G
    G --> H["Optional: record actual outcome locally"]
    H -. "Evidence for later decisions" .-> C
```

**Interpret the result correctly:** The displayed routing score and heuristic confidence are **not** a measured success rate or a guarantee of quality, cost or speed. Registry information may be newer or older than the underlying benchmark evidence; actual provider performance must be verified separately.

**Not included:** public SaaS hosting, account login, automatic model execution from the web UI, or a completed browser QA sign-off. See [Web UX](docs/WEB_UX.md) and [Feedback UX](docs/FEEDBACK_UX.md).

It separates three decisions that are often mixed together:

- model/provider;
- reasoning effort;
- execution/orchestration mode.

The project tracks model capabilities, builds workload-aware recommendations, records outcome/cost/latency feedback, runs controlled experiments, evaluates empirical leaderboards, and prepares review-only promotion/canary/rollback decisions.

## Origin

This repository is extracted from the AI Model Advisor work originally developed inside `taiduc1302/hive`. The last pre-extraction development line reached internal version 0.41.0.

The standalone project restarts release numbering at **0.1.0**; the current standalone package line is **0.18.x**. The old 0.41 number describes the internal Hive-era iteration history, not a public standalone release.

## Architecture boundary

The Advisor core does not own Hive.

Core:
- model registry and source freshness;
- workload profiling and routing;
- feedback and telemetry scoring;
- controlled A/B experiments;
- empirical leaderboard;
- routing proposals;
- promotion/canary/rollback analysis.

Integrations:
- Hive runtime/telemetry adapters;
- direct provider execution adapters;
- future execution backends.

Hive-specific modules are kept as optional integration code. Installing and testing the standalone core does not require Hive.

## Install

```bash
python -m pip install -e .
```

## CLI

```bash
ai-model-advisor --help
```

Python users should prefer the stable public package:

```python
from ai_model_advisor import Advisor, WorkloadProfile

advisor = Advisor(feedback="feedback.jsonl")
recommendations = advisor.recommend_task(
    "Audit this repository, find the root cause of failing tests, and implement the fix.",
    cost_sensitivity=3,
    latency_sensitivity=2,
)
```

Hive is optional and explicit:

```python
from ai_model_advisor.integrations.hive import import_hive_trace
```

The legacy module entrypoint remains available during migration:

```bash
python -m tools.ai_model_advisor.cli --help
```

## Safety model

The Advisor is review-first. Recommendation, preflight, leaderboard, promotion planning and rollback planning do not automatically mutate production routing or Hive configuration. Provider execution must be explicit.

## Migration status

Source snapshot: Hive AI Model Advisor internal v0.41.0.

See `MIGRATION.md` for extraction decisions and remaining cleanup.

## Freshness monitoring

The **Model Registry Monitor** workflow is configured for weekly checks of official provider sources (subject to GitHub repository settings); it is not evidence that a scan has actually run. It carries a source-signal baseline forward through GitHub Actions
cache and publishes a Markdown/JSON report. When a newly observed unregistered
model-like signal appears on a source that already has history, it opens or
updates one review issue; the run itself fails only on scan, artifact or
issue-publication errors.
A changed webpage fingerprint alone is not treated as proof that a model changed.


## Personal learning without Hive

The standalone API can record the outcome of real work directly:

```python
advisor = Advisor(feedback="~/.ai-model-advisor/feedback.jsonl")

decision = advisor.recommend_task(
    "Audit this repository and fix the failing CI test.",
)

advisor.record_outcome(
    model_id=decision[0].model_id,
    effort=decision[0].effort,
    execution_mode=decision[0].execution_mode,
    outcome="success",
    task="Audit this repository and fix the failing CI test.",
    task_id="repo-ci-001",
    latency_seconds=42,
    cost_usd=0.17,
)
```

The new observation is immediately available to the same `Advisor` instance.
Exact configuration evidence still has to meet the existing conservative sample
thresholds before it can change routing scores.


## One-shot routing decisions

For normal use, prefer `decide_task(...)` when you want an operational answer
rather than a raw ranked list:

```python
decision = advisor.decide_task(
    "Audit this repository, find the root cause of failing tests, and implement the fix.",
    cost_sensitivity=3,
    latency_sensitivity=2,
)

print(decision.primary)
print(decision.cheaper_fallback)
print(decision.escalation)
print(decision.escalation_triggers)
print(decision.personal_evidence)
```

The cheaper fallback must actually have a lower provider list-price proxy and
remain within the configured score gap. The escalation option must represent a
higher capability tier rather than simply the second-ranked model.

Personal evidence is explicit. The decision reports whether repeated outcome or
paired same-task efficiency evidence changed the score, whether observations
exist but are still below threshold, or whether the decision is still driven
entirely by registry/workload priors.


## Decision CLI

The high-level decision layer is also available directly from the terminal:

```bash
ai-model-advisor decide \
  --task "Audit this repository, find the root cause of failing tests, and implement the fix." \
  --cost-sensitivity 3 \
  --latency-sensitivity 2
```

For automation, add `--json`:

```bash
ai-model-advisor decide \
  --task "Compare current models for this coding task." \
  --json
```

Your stored outcomes (see below) are included by default; `--feedback path/to/feedback.jsonl`
takes them from another file.
The command prints to stdout by default; `--output path` writes the complete
Markdown or JSON result to a file instead.


## Close the decision-feedback loop

One short command after the task stores how it went:

```bash
ai-model-advisor decide --task "Audit this repository and fix the failing tests."
# Run the work in your own AI tool, then:
ai-model-advisor done success          # or: partial, failure
```

- **What `done` stores:** the configuration of the last advice, the kind of task and
  the result, never the task text. Add `--used cheaper_fallback` or `--used escalation`
  if you took another offered configuration. Each advice takes one result.
- **Where:** `~/.ai-model-advisor/feedback.jsonl` on this computer, the same file the web
  page uses. Set `AI_MODEL_ADVISOR_HOME` to use another folder. Nothing is sent anywhere.
- **Look and delete:** `ai-model-advisor outcomes` shows the place and the last ten;
  `outcomes --delete-last` and `outcomes --delete-all` delete them. A web page that is
  already open reads the file again only after a restart.
- **What the next advice does with it:** its first line under *Personal evidence* says how
  many of your stored outcomes it rests on. Fewer than 3 for one configuration, or 6 for
  one model, in the same kind of task change nothing.
- **Tasks without a recognised kind:** the kind is found by English words, so a task in
  another language usually has none. Its outcome is stored as `unrecognised` and never
  counts. `decide --kind debugging` names the kind yourself (`decide --help` lists them); it
  decides which outcomes count, not how difficult the task is taken to be.

To keep the whole decision as a file instead, save it as JSON and record from it:

```bash
ai-model-advisor decide \
  --task "Audit this repository and fix the failing tests." \
  --json \
  --output decision.json

# Run the recommended configuration, then record what actually happened:
ai-model-advisor record-decision \
  --decision decision.json \
  --feedback ~/.ai-model-advisor/feedback.jsonl \
  --outcome success \
  --task-id repo-fix-001 \
  --latency-seconds 42 \
  --cost-usd 0.17
```

`record-decision` records the Primary model, effort, and execution mode exactly
as emitted by the saved decision. It also reuses the dominant task category
from the decision profile unless `--task-category` is supplied explicitly. One decision is
stored either with `done` or with `record-decision`, not with both.

## Offline task evaluation

Run `python -m ai_model_advisor.evaluation` for curated task-profile expectations. This is not empirical model performance measurement. See `docs/EVALUATION_PROTOCOL.md`.

## Controlled experiments

Freeze and validate a counterbalanced experiment before collecting real provider results. See [Controlled Experiment Protocol](docs/CONTROLLED_EXPERIMENT_PROTOCOL.md). No automatic model execution or routing promotion.

## Safe opt-in provider benchmarking

Preview one frozen experiment run using `python -m ai_model_advisor.benchmark_runner`. Add `--apply` only to authorize one provider call. See [Benchmark Runner](docs/BENCHMARK_RUNNER.md). The list-price estimate is **not** a guaranteed spending cap; CI never makes paid calls.

## Synthetic benchmark suite (v0.15)

Generate a frozen 20-task, four-category public benchmark with `python -m ai_model_advisor.benchmark_suite build --help`. Includes four training examples and sixteen deterministic JSON holdout tasks. No API calls are made by building or validating the bundle. These are synthetic, public checks rather than blind empirical model-quality benchmarks. See [Benchmark Suite](docs/BENCHMARK_SUITE.md).

## Benchmark results (v0.16)

Analyze matched outcomes, pass rates, paired costs and latency, uncertainty and missing evidence with `python -m ai_model_advisor.benchmark_analysis`. See [Benchmark Analysis](docs/BENCHMARK_ANALYSIS.md). Reports never change routing or infer an automatic winner.

## Web interface (v0.17)

After `pip install -e .`, run `ai-model-advisor-web` and open **http://127.0.0.1:8765**. Describe a task, choose Balanced/Quality/Cost/Speed and optionally filter the provider. View your primary recommendation, cheaper alternative, escalation and evidence. This web MVP is **local-only**, uses no external frontend CDN and does **not** call paid model APIs or save task text. A table compares the configurations of one recommendation, and an outcome can be saved locally (see below). It intentionally does not implement account management, deployment, a task history, or a free comparison of any two models. See [Web UX](docs/WEB_UX.md).

## Local feedback (v0.18)

After a recommendation, optionally record the configuration actually used and its success, partial success or failure. Submission saves only configuration/category/metrics, not task text. See [Feedback UX](docs/FEEDBACK_UX.md).
