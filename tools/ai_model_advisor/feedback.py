from __future__ import annotations

import json
import math
import os
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median

_OUTCOME_VALUE = {"success": 1.0, "partial": 0.5, "failure": 0.0}
EXACT_FEEDBACK_MIN = 3
CROSS_CONFIG_FEEDBACK_MIN = 6
CROSS_CONFIG_WEIGHT = 0.35
PAIRED_EFFICIENCY_MIN = 3
# The kind of a task in which no known word was found. Such tasks have nothing in common, so
# their outcomes are stored but count for no advice, not even for each other's.
UNRECOGNISED = "unrecognised"


def task_kind(categories: Mapping[str, int]) -> str:
    """The one kind of task under which outcomes are stored and looked up."""
    if not categories:
        return UNRECOGNISED
    return max(categories.items(), key=lambda item: (item[1], item[0]))[0]


def advisor_home() -> Path:
    """The one local folder of the Advisor. ``AI_MODEL_ADVISOR_HOME`` moves it."""
    configured = os.environ.get("AI_MODEL_ADVISOR_HOME")
    return Path(configured).expanduser() if configured else Path.home() / ".ai-model-advisor"


def default_feedback_path() -> Path:
    """Where the web page and the command line keep outcomes unless told otherwise."""
    return advisor_home() / "feedback.jsonl"


@dataclass(frozen=True)
class UsageRecord:
    provider: str
    model_id: str
    effort: str
    execution_mode: str
    outcome: str
    retries: int = 0
    latency_seconds: float | None = None
    cost_usd: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_tokens: int | None = None
    cache_creation_tokens: int | None = None
    credits: float | None = None
    task_category: str | None = None
    task_id: str | None = None
    source_id: str | None = None
    note: str = ""

    def __post_init__(self) -> None:
        if self.outcome not in _OUTCOME_VALUE:
            raise ValueError("outcome must be success, partial, or failure")
        if self.retries < 0:
            raise ValueError("retries must be >= 0")
        for name in ("latency_seconds", "cost_usd", "credits"):
            value = getattr(self, name)
            if value is not None and not math.isfinite(value):
                raise ValueError(f"{name} must be a finite number when provided")
        if self.latency_seconds is not None and self.latency_seconds <= 0:
            raise ValueError("latency_seconds must be > 0 when provided")
        if self.cost_usd is not None and self.cost_usd < 0:
            raise ValueError("cost_usd must be >= 0 when provided")
        for name in (
            "input_tokens",
            "output_tokens",
            "cached_tokens",
            "cache_creation_tokens",
        ):
            value = getattr(self, name)
            if value is not None and value < 0:
                raise ValueError(f"{name} must be >= 0 when provided")
        if self.input_tokens is not None:
            cache_read = self.cached_tokens or 0
            cache_write = self.cache_creation_tokens or 0
            if cache_read > self.input_tokens:
                raise ValueError("cached_tokens must be <= input_tokens when both are provided")
            if cache_write > self.input_tokens:
                raise ValueError("cache_creation_tokens must be <= input_tokens when both are provided")
            if cache_read + cache_write > self.input_tokens:
                raise ValueError("cached_tokens + cache_creation_tokens must be <= input_tokens")
        if self.credits is not None and self.credits < 0:
            raise ValueError("credits must be >= 0 when provided")

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


class FeedbackStore:
    """Small local JSONL store for empirical model outcomes.

    Quality adjustments are deliberately conservative: fewer than three exact
    configuration observations have no routing effect. Evidence from other
    effort/execution configurations of the same model is used only after six
    category-compatible observations exist and is discounted relative to exact
    evidence. Larger samples are shrunk toward neutral so a short streak cannot
    dominate the static capability model. Category-tagged feedback never leaks
    into a different task category, and feedback of the category ``unrecognised``
    counts for no task at all.

    Cost and latency are stricter. They affect routing only when the same
    ``task_id`` was successfully attempted by the candidate configuration and
    at least one alternative configuration. This paired comparison prevents a
    quick small task from being treated as evidence against a slower large one.

    Token/cache counts and Hive credits are retained for auditability but do
    not currently affect routing. Cached/cache-creation tokens are subsets of
    input tokens and must never be added to input again when reporting totals.

    ``source_id`` is metadata only. Importers use it as an idempotency key so
    re-reading the same trace does not duplicate evidence.
    """

    def __init__(self, records: Iterable[UsageRecord] = ()) -> None:
        self.records = tuple(records)

    @classmethod
    def load(cls, path: str | Path | None) -> FeedbackStore:
        if not path:
            return cls()
        target = Path(path).expanduser()
        if not target.exists():
            return cls()
        records: list[UsageRecord] = []
        for line_number, line in enumerate(
            target.read_text(encoding="utf-8").splitlines(),
            start=1,
        ):
            if not line.strip():
                continue
            try:
                records.append(UsageRecord(**json.loads(line)))
            except (TypeError, ValueError, json.JSONDecodeError) as exc:
                raise ValueError(f"Invalid feedback record at line {line_number}: {exc}") from exc
        return cls(records)

    @staticmethod
    def append(path: str | Path, record: UsageRecord) -> None:
        target = Path(path).expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record.as_dict(), ensure_ascii=False) + "\n"
        with target.open("a+b") as handle:
            # A file edited by hand may lack its last line break.
            if handle.tell():
                handle.seek(-1, os.SEEK_END)
                if handle.read(1) != b"\n":
                    line = "\n" + line
            handle.write(line.encode("utf-8"))

    @staticmethod
    def delete_last(path: str | Path) -> bool:
        """Cut the last line off the file; it need not be a valid record."""
        target = Path(path).expanduser()
        if not target.exists():
            return False
        kept = target.read_bytes().rstrip()
        if not kept:
            return False
        with target.open("r+b") as handle:
            handle.truncate(kept.rfind(b"\n") + 1)
        return True

    @property
    def source_ids(self) -> frozenset[str]:
        return frozenset(record.source_id for record in self.records if record.source_id)

    def _matching_with_scope(
        self,
        model_id: str,
        effort: str,
        execution_mode: str,
        task_category: str | None = None,
    ) -> tuple[tuple[UsageRecord, ...], str]:
        if task_category == UNRECOGNISED:
            return (), "below_threshold"
        model_records = tuple(record for record in self.records if record.model_id == model_id)

        if task_category:
            category_records = tuple(record for record in model_records if record.task_category == task_category)
            exact_category = tuple(record for record in category_records if record.effort == effort and record.execution_mode == execution_mode)
            if len(exact_category) >= EXACT_FEEDBACK_MIN:
                return exact_category, "exact"
            if len(category_records) >= CROSS_CONFIG_FEEDBACK_MIN:
                return category_records, "cross_config"

            # Backward compatibility for feedback captured before categories
            # existed. Never borrow evidence from a different named category.
            untagged = tuple(record for record in model_records if record.task_category is None)
            exact_untagged = tuple(record for record in untagged if record.effort == effort and record.execution_mode == execution_mode)
            if len(exact_untagged) >= EXACT_FEEDBACK_MIN:
                return exact_untagged, "exact"
            if len(untagged) >= CROSS_CONFIG_FEEDBACK_MIN:
                return untagged, "cross_config"
            return exact_category or exact_untagged, "below_threshold"

        exact = tuple(record for record in model_records if record.effort == effort and record.execution_mode == execution_mode)
        if len(exact) >= EXACT_FEEDBACK_MIN:
            return exact, "exact"
        if len(model_records) >= CROSS_CONFIG_FEEDBACK_MIN:
            return model_records, "cross_config"
        return exact, "below_threshold"

    def matching(
        self,
        model_id: str,
        effort: str,
        execution_mode: str,
        task_category: str | None = None,
    ) -> tuple[UsageRecord, ...]:
        records, _ = self._matching_with_scope(
            model_id,
            effort,
            execution_mode,
            task_category,
        )
        return records

    def evidence_scope(
        self,
        model_id: str,
        effort: str,
        execution_mode: str,
        task_category: str | None = None,
    ) -> str:
        _, scope = self._matching_with_scope(
            model_id,
            effort,
            execution_mode,
            task_category,
        )
        return scope

    def adjustment(
        self,
        model_id: str,
        effort: str,
        execution_mode: str,
        task_category: str | None = None,
    ) -> float:
        records, scope = self._matching_with_scope(
            model_id,
            effort,
            execution_mode,
            task_category,
        )
        if len(records) < EXACT_FEEDBACK_MIN:
            return 0.0
        observed = sum(_OUTCOME_VALUE[record.outcome] for record in records) / len(records)
        retry_penalty = min(
            0.20,
            sum(record.retries for record in records) / max(1, len(records)) * 0.05,
        )
        quality = max(0.0, observed - retry_penalty)
        sample_weight = min(1.0, (len(records) - 2) / 8.0)
        shrunk = 0.5 + (quality - 0.5) * sample_weight
        adjustment = (shrunk - 0.5) * 16.0
        if scope == "cross_config":
            adjustment *= CROSS_CONFIG_WEIGHT
        return round(adjustment, 3)

    @staticmethod
    def _config_key(record: UsageRecord) -> tuple[str, str, str]:
        return record.model_id, record.effort, record.execution_mode

    def _paired_efficiency_scores(
        self,
        model_id: str,
        effort: str,
        execution_mode: str,
        task_category: str | None,
        latency_sensitivity: float,
        cost_sensitivity: float,
    ) -> list[float]:
        return [
            score
            for score, _ in self._paired_efficiency(
                model_id,
                effort,
                execution_mode,
                task_category,
                latency_sensitivity,
                cost_sensitivity,
            )
        ]

    def _paired_efficiency(
        self,
        model_id: str,
        effort: str,
        execution_mode: str,
        task_category: str | None,
        latency_sensitivity: float,
        cost_sensitivity: float,
    ) -> list[tuple[float, list[UsageRecord]]]:
        """One score per compared task, with the records it was computed from."""
        if task_category == UNRECOGNISED:
            return []
        target_key = (model_id, effort, execution_mode)
        candidate_by_task: dict[str, list[UsageRecord]] = defaultdict(list)
        for record in self.records:
            if self._config_key(record) != target_key:
                continue
            if record.outcome != "success" or not record.task_id:
                continue
            if task_category and record.task_category != task_category:
                continue
            candidate_by_task[record.task_id].append(record)

        latency_weight = max(0.0, min(1.0, latency_sensitivity / 5.0))
        cost_weight = max(0.0, min(1.0, cost_sensitivity / 5.0))
        task_scores: list[tuple[float, list[UsageRecord]]] = []

        for task_id, candidate_records in candidate_by_task.items():
            peers = [
                record
                for record in self.records
                if record.task_id == task_id
                and record.outcome == "success"
                and self._config_key(record) != target_key
                and (not task_category or record.task_category == task_category)
            ]
            if not peers:
                continue

            metric_scores: list[tuple[float, float]] = []
            candidate_latency = [record.latency_seconds for record in candidate_records if record.latency_seconds is not None]
            peer_latency = [record.latency_seconds for record in peers if record.latency_seconds is not None]
            if candidate_latency and peer_latency and latency_weight > 0:
                reference = median(peer_latency)
                if reference > 0:
                    delta = (reference - median(candidate_latency)) / reference
                    metric_scores.append((max(-0.5, min(0.5, delta)), latency_weight))

            candidate_cost = [record.cost_usd for record in candidate_records if record.cost_usd is not None]
            peer_cost = [record.cost_usd for record in peers if record.cost_usd is not None]
            if candidate_cost and peer_cost and cost_weight > 0:
                reference = median(peer_cost)
                if reference > 0:
                    delta = (reference - median(candidate_cost)) / reference
                    metric_scores.append((max(-0.5, min(0.5, delta)), cost_weight))

            if not metric_scores:
                continue
            weighted_total = sum(score * weight for score, weight in metric_scores)
            total_weight = sum(weight for _, weight in metric_scores)
            task_scores.append((weighted_total / total_weight, candidate_records + peers))

        return task_scores

    def efficiency_adjustment(
        self,
        model_id: str,
        effort: str,
        execution_mode: str,
        task_category: str | None = None,
        latency_sensitivity: float = 3.0,
        cost_sensitivity: float = 3.0,
    ) -> float:
        scores = self._paired_efficiency_scores(
            model_id,
            effort,
            execution_mode,
            task_category,
            latency_sensitivity,
            cost_sensitivity,
        )
        if len(scores) < PAIRED_EFFICIENCY_MIN:
            return 0.0
        sample_weight = min(1.0, (len(scores) - 2) / 6.0)
        observed = sum(scores) / len(scores)
        return round(observed * 6.0 * sample_weight, 3)

    def records_in_use(
        self,
        configurations: Iterable[tuple[str, str, str]],
        task_category: str | None = None,
        latency_sensitivity: float = 3.0,
        cost_sensitivity: float = 3.0,
    ) -> int:
        """How many stored records reach a threshold and count for these configurations."""
        used: set[int] = set()
        for configuration in configurations:
            records, scope = self._matching_with_scope(*configuration, task_category)
            if scope != "below_threshold":
                used.update(id(record) for record in records)
            paired = self._paired_efficiency(
                *configuration, task_category, latency_sensitivity, cost_sensitivity
            )
            if len(paired) >= PAIRED_EFFICIENCY_MIN:
                used.update(id(record) for _, records in paired for record in records)
        return len(used)

    def summary(
        self,
        model_id: str,
        effort: str,
        execution_mode: str,
        task_category: str | None = None,
    ) -> tuple[int, float]:
        records = self.matching(model_id, effort, execution_mode, task_category)
        return len(records), self.adjustment(model_id, effort, execution_mode, task_category)

    def efficiency_summary(
        self,
        model_id: str,
        effort: str,
        execution_mode: str,
        task_category: str | None = None,
        latency_sensitivity: float = 3.0,
        cost_sensitivity: float = 3.0,
    ) -> tuple[int, float]:
        scores = self._paired_efficiency_scores(
            model_id,
            effort,
            execution_mode,
            task_category,
            latency_sensitivity,
            cost_sensitivity,
        )
        return len(scores), self.efficiency_adjustment(
            model_id,
            effort,
            execution_mode,
            task_category,
            latency_sensitivity,
            cost_sensitivity,
        )
