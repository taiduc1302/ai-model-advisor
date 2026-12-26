from pathlib import Path

import pytest

from tools.ai_model_advisor.feedback import FeedbackStore, UsageRecord
from tools.ai_model_advisor.models import WorkloadProfile
from tools.ai_model_advisor.recommend import RecommendationEngine
from tools.ai_model_advisor.registry import ModelRegistry

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "tools" / "ai_model_advisor" / "registry.json"


def _implementation_workload() -> WorkloadProfile:
    return WorkloadProfile(
        coding=3.0,
        reasoning=2.5,
        agentic=1.5,
        ambiguity=2.0,
        breadth=1.5,
        parallelism=1.5,
        latency_sensitivity=3.0,
        cost_sensitivity=3.0,
        categories={"implementation": 6},
        activity_count=6,
    )


def _by_model(recommendations, model_id):
    return next(item for item in recommendations if item.model_id == model_id)


def _current_model(provider, execution_mode="single"):
    """Take a current model from the registry instead of naming one.

    These tests are about the engine. As long as they named models, a registry
    refresh that moved one to status=previous broke them without any defect.
    """
    return next(
        model.model_id
        for model in ModelRegistry(REGISTRY).candidates(providers=[provider])
        if "medium" in model.efforts and execution_mode in model.execution_modes
    )


def test_static_routing_keeps_heuristic_configuration_and_model_diversity():
    registry = ModelRegistry(REGISTRY)
    workload = _implementation_workload()
    engine = RecommendationEngine(registry)
    recommendations = engine.recommend(workload, top_n=10)

    assert len({item.model_id for item in recommendations}) == len(recommendations)
    for provider in ("openai", "anthropic"):
        item = _by_model(recommendations, _current_model(provider))
        assert item.effort == "medium"
        assert item.execution_mode == "single"
        assert item.configuration_adjustment == 0
        assert item.base_score == item.model_score


def test_exact_effort_history_can_override_static_effort_prior():
    model_id = _current_model("openai")
    registry = ModelRegistry(REGISTRY)
    workload = _implementation_workload()
    feedback = FeedbackStore(
        [
            UsageRecord(
                provider="openai",
                model_id=model_id,
                effort="high",
                execution_mode="single",
                outcome="success",
                task_category="implementation",
            )
            for _ in range(6)
        ]
    )

    item = _by_model(
        RecommendationEngine(registry, feedback).recommend(
            workload,
            providers=["openai"],
            top_n=10,
        ),
        model_id,
    )

    assert item.preferred_effort == "medium"
    assert item.effort == "high"
    assert item.execution_mode == "single"
    assert item.configuration_adjustment < 0
    assert item.quality_adjustment > 0
    assert item.quality_adjustment > abs(item.configuration_adjustment)
    assert round(item.base_score + item.empirical_adjustment, 2) == item.score


def test_exact_execution_history_can_override_static_execution_prior():
    model_id = _current_model("anthropic", execution_mode="subagents")
    registry = ModelRegistry(REGISTRY)
    workload = _implementation_workload()
    feedback = FeedbackStore(
        [
            UsageRecord(
                provider="anthropic",
                model_id=model_id,
                effort="medium",
                execution_mode="subagents",
                outcome="success",
                task_category="implementation",
            )
            for _ in range(6)
        ]
    )

    item = _by_model(
        RecommendationEngine(registry, feedback).recommend(
            workload,
            providers=["anthropic"],
            top_n=10,
        ),
        model_id,
    )

    assert item.preferred_execution_mode == "single"
    assert item.effort == "medium"
    assert item.execution_mode == "subagents"
    assert item.configuration_adjustment < 0
    assert item.quality_adjustment > 0
    assert item.quality_adjustment > abs(item.configuration_adjustment)


def test_configuration_prior_is_exposed_separately_from_model_score():
    model_id = _current_model("openai")
    registry = ModelRegistry(REGISTRY)
    workload = _implementation_workload()
    feedback = FeedbackStore(
        [
            UsageRecord(
                provider="openai",
                model_id=model_id,
                effort="high",
                execution_mode="single",
                outcome="success",
                task_category="implementation",
            )
            for _ in range(6)
        ]
    )
    item = _by_model(
        RecommendationEngine(registry, feedback).recommend(workload, top_n=10),
        model_id,
    )
    payload = item.as_dict()

    assert payload["model_score"] == item.model_score
    assert payload["configuration_adjustment"] == item.configuration_adjustment
    # Each part is rounded for display, so the sum of the parts may be off by 0.01.
    assert item.model_score + item.configuration_adjustment == pytest.approx(item.base_score, abs=0.011)
    assert payload["preferred_effort"] == "medium"
    assert payload["preferred_execution_mode"] == "single"
