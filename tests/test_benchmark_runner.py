"""Benchmark tests use fake transports; no paid provider calls."""
import hashlib
import json
import subprocess
import sys
from dataclasses import replace

import pytest

from ai_model_advisor import benchmark_runner
from ai_model_advisor.benchmark_runner import (
    BenchmarkRunnerError,
    fixtures,
    preview,
    run_one,
)
from ai_model_advisor.experiment_protocol import evaluate_plan, make_plan
from tools.ai_model_advisor.expected_output_judge import (
    ExpectedOutputJudgeError,
    judge_expected_output,
)
from tools.ai_model_advisor.registry import ModelRegistry


def setup():
    prompts = {f"holdout-{i}": f"Answer exactly 42. Case {i}." for i in range(3)}
    spec = {
        "schema_version": 1, "experiment_id": "runner-fixture", "seed": 42,
        "dataset_id": "tiny-v1", "environment_id": "python311",
        "evaluator_id": "deterministic-v1", "training_task_ids": ["train-1"],
        "arms": {
            "A": {"provider": "openai", "model_id": "gpt-6-luna", "effort": "low", "execution_mode": "single"},
            "B": {"provider": "openai", "model_id": "gpt-6-luna", "effort": "medium", "execution_mode": "single"},
        },
        "tasks": [
            {"task_id": task, "category": "coding", "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest()}
            for task, prompt in prompts.items()
        ],
        "minimum_pairs": 3,
    }
    tasks = {"schema_version": 1, "tasks": [
        {"task_id": task, "prompt": prompt} for task, prompt in prompts.items()
    ]}
    oracle = {"schema_version": 1, "evaluator_id": "deterministic-v1", "checks": [
        {"task_id": task, "mode": "strip-exact", "expected": "42"}
        for task in prompts
    ]}
    return make_plan(spec), tasks, oracle


def fake_transport(calls):
    def transport(request, timeout):
        calls.append((request, timeout))
        return {
            "status": "completed", "model": request.configuration["model_id"],
            "reasoning": {"effort": request.configuration["effort"]},
            "output_text": "42", "usage": {"input_tokens": 17, "output_tokens": 3},
        }
    return transport


def test_preview_is_offline_without_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    plan, tasks, oracle = setup()
    report = preview(
        plan, tasks, oracle, ModelRegistry(),
        run_id=plan["runs"][0]["run_id"],
        max_cost_usd=1.0, max_output_tokens=48,
    )
    assert report["requires_explicit_apply"] is True
    assert report["budget_preflight_passed"] is True
    assert report["safe_to_apply"] is False
    assert "provider-enforced" in report["caveat"]


def test_single_run_records_judged_result_without_secrets(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "secret-test-token")
    plan, tasks, oracle = setup()
    first = plan["runs"][0]
    path = tmp_path / "runs.jsonl"
    calls = []
    result = run_one(
        plan, tasks, oracle, ModelRegistry(), run_id=first["run_id"],
        observations_path=path, max_cost_usd=1.0, max_output_tokens=48,
        transport=fake_transport(calls),
    )
    assert result["recorded"] is True
    assert result["outcome"] == "success"
    assert result["billed_cost_usd"] is None
    assert len(calls) == 1
    assert calls[0][0].body["max_output_tokens"] == 48
    assert calls[0][0].body["store"] is False
    stored = path.read_text(encoding="utf-8")
    assert "secret-test-token" not in stored
    assert "Answer exactly 42" not in stored
    row = json.loads(stored.strip())
    assert row["input_tokens"] == 17
    assert row["output_tokens"] == 3
    assert row["estimated_cost_usd"] >= 0
    assert "cost_usd" not in row
    assert evaluate_plan(plan, [row])["received_runs"] == 1
    assert path.with_name(path.name + ".attempts.jsonl").exists()


def test_ordered_runs_and_duplicates_are_blocked(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    plan, tasks, oracle = setup()
    first, second = plan["runs"][:2]
    path = tmp_path / "result.jsonl"
    calls = []
    with pytest.raises(BenchmarkRunnerError, match="first scheduled arm"):
        run_one(
            plan, tasks, oracle, ModelRegistry(), run_id=second["run_id"],
            observations_path=path, max_cost_usd=1, transport=fake_transport(calls),
        )
    assert calls == []
    run_one(
        plan, tasks, oracle, ModelRegistry(), run_id=first["run_id"],
        observations_path=path, max_cost_usd=1, transport=fake_transport(calls),
    )
    with pytest.raises(BenchmarkRunnerError, match="already recorded"):
        run_one(
            plan, tasks, oracle, ModelRegistry(), run_id=first["run_id"],
            observations_path=path, max_cost_usd=1, transport=fake_transport(calls),
        )
    assert len(calls) == 1


def test_budget_failure_calls_nobody(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    plan, tasks, oracle = setup()
    path = tmp_path / "result.jsonl"
    calls = []
    with pytest.raises(BenchmarkRunnerError, match="exceeds"):
        run_one(
            plan, tasks, oracle, ModelRegistry(), run_id=plan["runs"][0]["run_id"],
            observations_path=path, max_cost_usd=0.00000000001,
            transport=fake_transport(calls),
        )
    assert calls == []
    assert not path.exists()


def test_uncertain_provider_failure_blocks_retries(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    plan, tasks, oracle = setup()
    path = tmp_path / "result.jsonl"
    calls = []

    def failed(request, timeout):
        calls.append("attempt")
        raise RuntimeError("secret-raw-error")

    with pytest.raises(BenchmarkRunnerError, match="manual reconciliation") as exc:
        run_one(
            plan, tasks, oracle, ModelRegistry(), run_id=plan["runs"][0]["run_id"],
            observations_path=path, max_cost_usd=1, transport=failed,
        )
    assert "secret-raw-error" not in str(exc.value)
    assert len(calls) == 1
    assert not path.exists()
    with pytest.raises(BenchmarkRunnerError, match="already attempted"):
        run_one(
            plan, tasks, oracle, ModelRegistry(), run_id=plan["runs"][0]["run_id"],
            observations_path=path, max_cost_usd=1, transport=failed,
        )
    assert len(calls) == 1


def test_fixture_tampering_and_oracle_coverage_rejected():
    plan, tasks, oracle = setup()
    tasks["tasks"][0]["prompt"] = "changed prompt"
    with pytest.raises(BenchmarkRunnerError, match="SHA-256 mismatch"):
        fixtures(plan, tasks, oracle)
    plan, tasks, oracle = setup()
    oracle["checks"].pop()
    with pytest.raises(BenchmarkRunnerError, match="exactly cover"):
        fixtures(plan, tasks, oracle)


def test_list_price_estimates_do_not_become_billed_costs():
    plan, _, _ = setup()
    rows = []
    for run in plan["runs"]:
        record = {k: v for k, v in run.items() if k != "order"}
        record.update({
            "outcome": "success",
            "estimated_cost_usd": 0.1 if run["arm"] == "A" else 0.08,
        })
        rows.append(record)
    stats = evaluate_plan(plan, rows)["overall"]
    assert stats["paired_cost_count"] == 0
    assert stats["paired_estimated_cost_count"] == 3
    assert stats["candidate_B_minus_A_median_estimated_cost_usd"] == pytest.approx(-0.02)


def test_cli_dry_run_requires_no_credentials(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    plan, tasks, oracle = setup()
    paths = [tmp_path / filename for filename in ("plan.json", "tasks.json", "oracle.json")]
    for path, obj in zip(paths, (plan, tasks, oracle)):
        path.write_text(json.dumps(obj), encoding="utf-8")
    proc = subprocess.run([
        sys.executable, "-m", "ai_model_advisor.benchmark_runner",
        "--plan", str(paths[0]), "--tasks", str(paths[1]),
        "--oracle", str(paths[2]), "--run-id", plan["runs"][0]["run_id"],
        "--observations", str(tmp_path / "results.jsonl"), "--max-cost-usd", "1",
    ], capture_output=True, text=True, check=True)
    assert json.loads(proc.stdout)["requires_explicit_apply"] is True
    assert not (tmp_path / "results.jsonl").exists()


def test_anthropic_default_effort_single_run(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "anthropic-secret-test")
    # Every current model has effort control. Claude Haiku 4.5 is the one registry
    # entry without it, so treat it as current here.
    registry = ModelRegistry()
    registry.models = tuple(
        replace(model, status="active") if model.model_id == "claude-haiku-4-5-20251001" else model
        for model in registry.models
    )
    initial, tasks, oracle = setup()
    config = dict(initial["spec"])
    config["arms"]["B"] = {
        "provider": "anthropic",
        "model_id": "claude-haiku-4-5-20251001",
        "effort": "default",
        "execution_mode": "single",
    }
    plan = make_plan(config)
    first_b = next(
        run for run in plan["runs"]
        if run["arm"] == "B" and run["order"] == 1
    )
    calls = []

    def fake_anthropic(request, timeout):
        calls.append(request)
        return {
            "model": request.configuration["model_id"],
            "stop_reason": "end_turn",
            "content": [{"type": "text", "text": "42"}],
            "usage": {"input_tokens": 9, "output_tokens": 3},
        }

    path = tmp_path / "anthropic.jsonl"
    result = run_one(
        plan, tasks, oracle, registry,
        run_id=first_b["run_id"], observations_path=path,
        max_cost_usd=1.0, max_output_tokens=48,
        transport=fake_anthropic,
    )
    assert result["outcome"] == "success"
    assert len(calls) == 1
    assert calls[0].body["max_tokens"] == 48
    assert "output_config" not in calls[0].body
    assert "anthropic-secret-test" not in path.read_text(encoding="utf-8")
    assert json.loads(path.read_text(encoding="utf-8"))["provider"] == "anthropic"


def test_unfinished_openai_response_requires_manual_review(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    plan, tasks, oracle = setup()
    path = tmp_path / "unfinished.jsonl"

    def unfinished(request, timeout):
        return {
            "status": "in_progress",
            "model": request.configuration["model_id"],
            "output_text": "42",
            "usage": {"input_tokens": 10, "output_tokens": 2},
        }

    with pytest.raises(BenchmarkRunnerError, match="not completed"):
        run_one(
            plan, tasks, oracle, ModelRegistry(),
            run_id=plan["runs"][0]["run_id"],
            observations_path=path, max_cost_usd=1.0,
            transport=unfinished,
        )
    assert not path.exists()
    assert path.with_name(path.name + ".attempts.jsonl").exists()


@pytest.mark.parametrize("expected", ["", "  \n"])
def test_blank_contains_check_is_rejected(expected):
    """An empty string is part of every answer, so every answer counted as a success."""
    plan, tasks, oracle = setup()
    oracle["checks"][0].update(mode="contains", expected=expected)
    with pytest.raises(BenchmarkRunnerError, match="contains check"):
        fixtures(plan, tasks, oracle)
    with pytest.raises(ExpectedOutputJudgeError, match="contains"):
        judge_expected_output(
            {"adapter_result": {"response_text": "wrong answer"}},
            expected=expected, mode="contains",
        )


@pytest.mark.parametrize("content,mode,expected", [
    ([], "strip-exact", "42"),
    ([], "strip-exact", ""),
    ([{"type": "text", "text": "42 is where I stop."}], "contains", "42"),
])
def test_anthropic_refusal_is_recorded_as_a_failed_task(
    tmp_path, monkeypatch, content, mode, expected
):
    """A refusal is a finished, possibly billed answer. Dropping it flattered the model."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    registry = ModelRegistry()
    model = registry.candidates(providers=["anthropic"])[0]
    initial, tasks, oracle = setup()
    spec = dict(initial["spec"])
    spec["arms"]["B"] = {
        "provider": "anthropic", "model_id": model.model_id,
        "effort": "default", "execution_mode": "single",
    }
    plan = make_plan(spec)
    run = next(item for item in plan["runs"] if item["arm"] == "B" and item["order"] == 1)
    for check in oracle["checks"]:
        check.update(mode=mode, expected=expected)

    def refuse(request, timeout):
        return {
            "model": model.model_id, "stop_reason": "refusal", "content": content,
            "usage": {"input_tokens": 9, "output_tokens": 3},
        }

    path = tmp_path / "refusal.jsonl"
    result = run_one(
        plan, tasks, oracle, registry, run_id=run["run_id"], observations_path=path,
        max_cost_usd=1.0, max_output_tokens=48, transport=refuse,
    )
    assert result["recorded"] is True
    assert result["outcome"] == "failure"
    row = json.loads(path.read_text(encoding="utf-8"))
    assert row["outcome"] == "failure"
    assert "provider_status=refusal" in row["note"]
    assert row["output_tokens"] == 3


def test_ledger_lock_blocks_a_second_runner_but_not_a_later_one(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    plan, tasks, oracle = setup()
    path = tmp_path / "runs.jsonl"
    calls = []

    def run():
        return run_one(
            plan, tasks, oracle, ModelRegistry(), run_id=plan["runs"][0]["run_id"],
            observations_path=path, max_cost_usd=1, transport=fake_transport(calls),
        )

    with benchmark_runner._lock(path):
        with pytest.raises(BenchmarkRunnerError, match="locked by another runner"):
            run()
    assert calls == []
    assert run()["recorded"] is True
    assert len(calls) == 1


def test_ledger_is_free_again_after_a_runner_was_killed(tmp_path):
    """The lock was a file that only a clean exit removed."""
    path = tmp_path / "runs.jsonl"
    killed = subprocess.run([
        sys.executable, "-c",
        "import os, sys; from ai_model_advisor.benchmark_runner import _lock\n"
        "with _lock(__import__('pathlib').Path(sys.argv[1])): os._exit(9)",
        str(path),
    ])
    assert killed.returncode == 9
    with benchmark_runner._lock(path):
        pass
