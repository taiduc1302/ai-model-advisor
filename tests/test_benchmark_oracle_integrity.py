"""Offline checks of the content-addressed benchmark oracle contract."""
import hashlib
import json
from copy import deepcopy

import pytest

from ai_model_advisor.benchmark_runner import BenchmarkRunnerError, fixtures
from ai_model_advisor.experiment_protocol import make_plan


def bundle(custom_id=None):
    prompts = {f"case-{i}": f"Synthetic prompt {i}" for i in range(3)}
    checks = [
        {"task_id": task, "expected": '"caf\u00e9"', "mode": "json-equal"}
        for task in prompts
    ]
    canonical = json.dumps(checks, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    evaluator_id = custom_id or "json-oracle-" + hashlib.sha256(canonical.encode()).hexdigest()[:16]
    spec = {
        "schema_version": 1, "experiment_id": "oracle-test", "seed": 42,
        "dataset_id": "synthetic-v1", "environment_id": "offline",
        "evaluator_id": evaluator_id, "training_task_ids": [],
        "arms": {
            "A": {"provider": "openai", "model_id": "synthetic", "effort": "low", "execution_mode": "single"},
            "B": {"provider": "openai", "model_id": "synthetic", "effort": "medium", "execution_mode": "single"},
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
    return make_plan(spec), tasks, {"schema_version": 1, "evaluator_id": evaluator_id, "checks": checks}


def test_content_bound_oracle_accepts_original_and_key_reordering():
    plan, tasks, oracle = bundle()
    assert len(fixtures(plan, tasks, oracle)[1]) == 3
    oracle["checks"] = [dict(reversed(list(row.items()))) for row in oracle["checks"]]
    assert len(fixtures(plan, tasks, oracle)[1]) == 3


@pytest.mark.parametrize("change", ["expected", "mode", "order"])
def test_content_bound_oracle_rejects_changed_checks(change):
    plan, tasks, oracle = bundle()
    if change == "expected":
        oracle["checks"][0]["expected"] = '"wrong"'
    elif change == "mode":
        oracle["checks"][0]["mode"] = "exact"
    else:
        oracle["checks"].reverse()
    with pytest.raises(BenchmarkRunnerError, match="oracle content digest"):
        fixtures(plan, tasks, oracle)


def test_malformed_reserved_identity_rejected():
    plan, tasks, oracle = bundle("json-oracle-not-a-digest")
    with pytest.raises(BenchmarkRunnerError, match="oracle content digest"):
        fixtures(plan, tasks, oracle)


def test_legacy_custom_identity_retains_existing_contract():
    plan, tasks, oracle = bundle("custom-v1")
    assert len(fixtures(plan, tasks, oracle)[1]) == 3


def test_original_prompt_and_plan_checks_still_apply():
    plan, tasks, oracle = bundle()
    changed = deepcopy(tasks)
    changed["tasks"][0]["prompt"] += " changed"
    with pytest.raises(BenchmarkRunnerError, match="prompt SHA-256 mismatch"):
        fixtures(plan, changed, oracle)
    plan["spec"]["seed"] += 1
    with pytest.raises(ValueError, match="modified or corrupted"):
        fixtures(plan, tasks, oracle)
