"""Which conditions let the benchmark runner reach a provider. Always a fake client."""
import json

import pytest

from ai_model_advisor import benchmark_runner
from ai_model_advisor.benchmark_runner import BenchmarkRunnerError, main, run_one
from test_benchmark_runner import fake_transport, setup
from tools.ai_model_advisor.registry import DEFAULT_REGISTRY, ModelRegistry


@pytest.fixture
def cli(tmp_path, monkeypatch):
    """Run the command line with credentials set, so only its own guards stop a call."""
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    calls = []
    monkeypatch.setattr(benchmark_runner, "_http_json", fake_transport(calls))
    plan, tasks, oracle = setup()
    argv = ["--run-id", plan["runs"][0]["run_id"], "--observations", str(tmp_path / "runs.jsonl")]
    for name, content in (("plan", plan), ("tasks", tasks), ("oracle", oracle)):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(content), encoding="utf-8")
        argv += [f"--{name}", str(path)]
    return argv, calls


@pytest.mark.parametrize("extra", [
    [],
    ["--max-cost-usd", "1"],
])
def test_no_call_without_the_apply_switch(cli, extra):
    argv, calls = cli
    assert main([*argv, *extra]) == 0
    assert calls == []


@pytest.mark.parametrize("limit", [
    [],
    ["--max-cost-usd", "0"],
    ["--max-cost-usd=-1"],
    ["--max-cost-usd", "nan"],
    ["--max-cost-usd", "inf"],
    ["--max-cost-usd", "0.00000000001"],
])
def test_no_call_without_a_usable_limit(cli, limit):
    argv, calls = cli
    with pytest.raises((SystemExit, BenchmarkRunnerError)):
        main([*argv, "--apply", *limit])
    assert calls == []


def test_python_entry_point_needs_the_limit_too(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    plan, tasks, oracle = setup()
    calls = []
    with pytest.raises(BenchmarkRunnerError, match="max_cost_usd"):
        run_one(
            plan, tasks, oracle, ModelRegistry(), run_id=plan["runs"][0]["run_id"],
            observations_path=tmp_path / "runs.jsonl", max_cost_usd=None,
            transport=fake_transport(calls),
        )
    assert calls == []


def test_switch_and_limit_together_make_exactly_one_call(cli):
    argv, calls = cli
    assert main([*argv, "--apply", "--max-cost-usd", "1"]) == 0
    assert len(calls) == 1


PRICES = ("input_usd_per_mtok", "output_usd_per_mtok")


@pytest.mark.parametrize("change", [
    {name: None for name in PRICES},
    {"input_usd_per_mtok": None},
    {"output_usd_per_mtok": None},
    {name: 0 for name in PRICES},
    {name: -1 for name in PRICES},
    {"output_usd_per_mtok": float("nan")},
    {"output_usd_per_mtok": float("inf")},
], ids=["no-prices", "no-input", "no-output", "zero", "negative", "nan", "infinite"])
def test_model_without_a_usable_price_is_never_called(cli, tmp_path, change):
    """A missing price is read as 0.0, so every positive limit looked sufficient."""
    argv, calls = cli
    raw = json.loads(DEFAULT_REGISTRY.read_text(encoding="utf-8"))
    model = next(item for item in raw["models"] if item["model_id"] == "gpt-6-luna")
    for name, value in change.items():
        if value is None:
            del model[name]
        else:
            model[name] = value
    registry = tmp_path / "registry.json"
    registry.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(BenchmarkRunnerError, match="no usable list price"):
        main([*argv, "--registry", str(registry), "--apply", "--max-cost-usd", "1"])
    assert calls == []
    assert not (tmp_path / "runs.jsonl.attempts.jsonl").exists()
