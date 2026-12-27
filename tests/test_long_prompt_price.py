"""Providers charge more for a long prompt; the cost limit has to use that price."""
import hashlib
import json

import pytest

from ai_model_advisor.benchmark_runner import BenchmarkRunnerError, preview, run_one
from ai_model_advisor.experiment_protocol import make_plan
from tools.ai_model_advisor.registry import DEFAULT_REGISTRY, ModelRegistry, RegistryError

# Official prices for long prompts, read on 2026-12-26: tokens above which they
# apply to the whole request, then USD per million input and output tokens.
# https://platform.claude.com/docs/en/about-claude/pricing
# https://developers.openai.com/api/docs/pricing
LONG = {
    "claude-haiku-5-5": (100_000, 0.5, 2.5),
    "gpt-6.3-astra": (272_000, 16, 60),
    "gpt-6.2-sol": (272_000, 4, 15),
    "gpt-6.1-terra": (272_000, 2, 7.5),
    "gpt-6-luna": (272_000, 0.2, 0.75),
    "gpt-6-astra": (272_000, 20, 75),
    "gpt-6.1-sol": (272_000, 4, 15),
    "gpt-6-sol": (272_000, 4, 15),
    "gpt-5.6-sol": (272_000, 10, 45),
    "gpt-5.6-terra": (272_000, 4, 18),
    "gpt-5.6-luna": (272_000, 0.4, 1.8),
}


def _experiment(provider, model_id, prompt_bytes):
    prompts = {f"holdout-{i}": f"{i}" + "x" * (prompt_bytes - 1) for i in range(3)}
    plan = make_plan({
        "schema_version": 1, "experiment_id": "long-prompt", "seed": 42,
        "dataset_id": "tiny-v1", "environment_id": "python311",
        "evaluator_id": "deterministic-v1", "training_task_ids": ["train-1"],
        "arms": {
            arm: {"provider": provider, "model_id": model_id, "effort": effort, "execution_mode": "single"}
            for arm, effort in (("A", "low"), ("B", "medium"))
        },
        "tasks": [
            {"task_id": task, "category": "coding", "prompt_sha256": hashlib.sha256(text.encode()).hexdigest()}
            for task, text in prompts.items()
        ],
        "minimum_pairs": 3,
    })
    tasks = {"schema_version": 1, "tasks": [{"task_id": k, "prompt": v} for k, v in prompts.items()]}
    oracle = {"schema_version": 1, "evaluator_id": "deterministic-v1", "checks": [
        {"task_id": task, "mode": "strip-exact", "expected": "42"} for task in prompts
    ]}
    return plan, tasks, oracle


def _reserve(provider, model_id, prompt_bytes, limit=1.0):
    plan, tasks, oracle = _experiment(provider, model_id, prompt_bytes)
    return preview(
        plan, tasks, oracle, ModelRegistry(), run_id=plan["runs"][0]["run_id"],
        max_cost_usd=limit, max_output_tokens=1000,
    )


def test_registry_holds_the_official_long_prompt_prices():
    found = {
        model.model_id: (
            model.long_prompt.above_input_tokens,
            model.long_prompt.input_usd_per_mtok,
            model.long_prompt.output_usd_per_mtok,
        )
        for model in ModelRegistry().models if model.long_prompt
    }
    assert found == LONG


@pytest.mark.parametrize(("provider", "model_id", "prompt_bytes", "expected"), [
    ("anthropic", "claude-haiku-5-5", 100_000, 0.0105),
    ("anthropic", "claude-haiku-5-5", 100_001, 0.0525005),
    ("openai", "gpt-6-luna", 272_000, 0.0277),
    ("openai", "gpt-6-luna", 272_001, 0.0551502),
    ("anthropic", "claude-sonnet-5-6", 300_000, 0.61),
])
def test_reservation_uses_the_price_of_the_prompt_length(provider, model_id, prompt_bytes, expected):
    report = _reserve(provider, model_id, prompt_bytes)
    assert report["reserved_list_price_proxy_usd"] == pytest.approx(expected, abs=1e-8)


def test_long_prompt_above_the_limit_is_never_sent(tmp_path, monkeypatch):
    """At the base price this prompt seemed to cost 0.0155 USD; it costs up to 0.0775."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    plan, tasks, oracle = _experiment("anthropic", "claude-haiku-5-5", 150_000)
    calls = []
    with pytest.raises(BenchmarkRunnerError, match="exceeds max_cost_usd"):
        run_one(
            plan, tasks, oracle, ModelRegistry(), run_id=plan["runs"][0]["run_id"],
            observations_path=tmp_path / "runs.jsonl", max_cost_usd=0.05,
            max_output_tokens=1000, transport=lambda *args: calls.append(args),
        )
    assert calls == []


def test_recorded_estimate_uses_the_reported_input_tokens(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    plan, tasks, oracle = _experiment("openai", "gpt-6-luna", 400_000)

    def transport(request, timeout):
        return {
            "status": "completed", "model": "gpt-6-luna",
            "reasoning": {"effort": request.configuration["effort"]}, "output_text": "42",
            "usage": {"input_tokens": next(tokens), "output_tokens": 1000},
        }

    tokens = iter([272_000, 272_001])
    costs = [
        run_one(
            plan, tasks, oracle, ModelRegistry(), run_id=run["run_id"],
            observations_path=tmp_path / "runs.jsonl", max_cost_usd=1.0,
            max_output_tokens=1000, transport=transport,
        )["estimated_cost_usd"]
        for run in plan["runs"][:2]
    ]
    assert costs == pytest.approx([0.0277, 0.0551502], abs=1e-8)


@pytest.mark.parametrize("change", [
    {"above_input_tokens": 0},
    {"above_input_tokens": 1.5},
    {"input_usd_per_mtok": 0},
    {"output_usd_per_mtok": float("nan")},
    {"input_usd_per_mtok": None},
    {"output_usd_per_mtok": "2.5"},
])
def test_unusable_long_prompt_price_is_refused(tmp_path, change):
    raw = json.loads(DEFAULT_REGISTRY.read_text(encoding="utf-8"))
    model = next(item for item in raw["models"] if item["model_id"] == "claude-haiku-5-5")
    model["long_prompt"] = {
        "above_input_tokens": 100_000, "input_usd_per_mtok": 0.5, "output_usd_per_mtok": 2.5, **change,
    }
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(RegistryError, match="long prompt price"):
        ModelRegistry(path)
