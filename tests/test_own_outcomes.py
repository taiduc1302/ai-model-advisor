"""One command after a task stores its outcome locally; the next advice says what it rests on."""
import http.client
import json
import threading
from pathlib import Path

import pytest

from ai_model_advisor import Advisor, FeedbackStore, UsageRecord
from ai_model_advisor.cli import build_parser
from ai_model_advisor.web_server import make_server
from tools.ai_model_advisor.feedback import default_feedback_path

TASK = "Audit this invented repository, investigate the failing tests and implement the fix."


def run(*arguments: str) -> int:
    args = build_parser().parse_args(arguments)
    return args.func(args)


def advice(capsys) -> dict:
    capsys.readouterr()
    run("decide", "--task", TASK, "--json")
    return json.loads(capsys.readouterr().out)


def test_done_stores_the_last_advice_without_task_text(advisor_home, capsys) -> None:
    primary = advice(capsys)["primary"]
    run("done", "success", "--latency-seconds", "42")

    out = capsys.readouterr().out
    store = advisor_home / "feedback.jsonl"
    record = json.loads(store.read_text(encoding="utf-8"))
    assert {key: record[key] for key in ("provider", "model_id", "effort", "execution_mode")} == {
        key: primary[key] for key in ("provider", "model_id", "effort", "execution_mode")
    }
    assert (record["outcome"], record["latency_seconds"]) == ("success", 42)
    assert record["task_category"]
    assert str(store) in out and "Own outcomes stored: 1" in out
    assert not any("invented" in path.read_text("utf-8") for path in advisor_home.iterdir())


def test_the_open_advice_is_kept_without_task_text(advisor_home, capsys) -> None:
    advice(capsys)
    assert "invented" not in (advisor_home / "last-decision.json").read_text(encoding="utf-8")


def test_one_advice_takes_one_result(advisor_home, capsys) -> None:
    advice(capsys)
    run("done", "failure")
    with pytest.raises(SystemExit, match="No advice is waiting"):
        run("done", "failure")
    assert len(FeedbackStore.load(advisor_home / "feedback.jsonl").records) == 1


def test_done_can_name_another_offered_configuration(advisor_home, capsys) -> None:
    offered = advice(capsys)
    other = next(name for name in ("cheaper_fallback", "escalation") if offered[name])
    run("done", "partial", "--used", other)
    record = FeedbackStore.load(advisor_home / "feedback.jsonl").records[0]
    assert record.model_id == offered[other]["model_id"]


def test_a_refused_value_keeps_the_advice_open(advisor_home, capsys) -> None:
    advice(capsys)
    with pytest.raises(SystemExit, match="latency_seconds"):
        run("done", "success", "--latency-seconds", "0")
    run("done", "success")
    assert len(FeedbackStore.load(advisor_home / "feedback.jsonl").records) == 1


def test_advice_counts_own_outcomes_and_changes_nothing_below_three(capsys) -> None:
    first = advice(capsys)
    assert "none stored yet" in first["personal_evidence"][0]
    for stored in (1, 2):
        run("done", "failure")
        now = advice(capsys)
        assert f"{stored} stored, but this advice rests on none" in now["personal_evidence"][0]
        for part in ("primary", "cheaper_fallback", "escalation"):
            assert now[part] == first[part]

    run("done", "failure")
    now = advice(capsys)
    assert "rests on 3 of 3 stored" in now["personal_evidence"][0]
    assert now["primary"] != first["primary"]


def test_outcomes_of_another_kind_of_task_are_stored_but_not_counted() -> None:
    primary = Advisor().decide_task(TASK).primary
    other = UsageRecord(
        primary.provider, primary.model_id, primary.effort, primary.execution_mode,
        "failure", task_category="another kind",
    )
    decision = Advisor(feedback=FeedbackStore([other] * 9)).decide_task(TASK)
    assert "9 stored, but this advice rests on none" in decision.personal_evidence[0]
    assert decision.primary == primary


def test_balanced_outcomes_count_and_are_not_called_below_the_threshold() -> None:
    decision = Advisor().decide_task(TASK)
    primary = decision.primary
    records = [
        UsageRecord(
            primary.provider, primary.model_id, primary.effort, primary.execution_mode,
            "partial", task_category=decision.task_category, task_id=str(number),
        )
        for number in range(4)
    ]
    evidence = Advisor(feedback=FeedbackStore(records)).decide_task(TASK).personal_evidence
    assert "rests on 4 of 4 stored" in evidence[0]
    assert "balance out" in evidence[1]


def test_outcomes_shows_and_deletes(advisor_home, capsys) -> None:
    store = advisor_home / "feedback.jsonl"
    for outcome in ("success", "failure"):
        advice(capsys)
        run("done", outcome)
    capsys.readouterr()
    run("outcomes")
    shown = capsys.readouterr().out
    assert "stored: 2" in shown and str(store) in shown

    run("outcomes", "--delete-last")
    assert [item.outcome for item in FeedbackStore.load(store).records] == ["success"]
    advice(capsys)
    run("outcomes", "--delete-all")
    assert list(advisor_home.iterdir()) == []
    run("outcomes", "--delete-last")
    assert "No outcomes stored" in capsys.readouterr().out


def test_a_broken_file_is_named_and_can_be_repaired(advisor_home, capsys) -> None:
    store = advisor_home / "feedback.jsonl"
    advice(capsys)
    run("done", "success")
    with store.open("a", encoding="utf-8") as handle:
        handle.write("half a rec")
    with pytest.raises(SystemExit, match="line 2"):
        run("decide", "--task", TASK)
    run("outcomes", "--delete-last")
    assert len(FeedbackStore.load(store).records) == 1


def test_the_web_page_uses_the_same_place(advisor_home) -> None:
    FeedbackStore.append(
        default_feedback_path(), UsageRecord("openai", "invented", "low", "single", "success")
    )
    server = make_server(port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        connection.request("GET", "/api/meta")
        assert json.loads(connection.getresponse().read())["feedback_records"] == 1
        connection.close()
    finally:
        server.shutdown()
        server.server_close()


def test_default_place_is_in_the_home_folder(monkeypatch) -> None:
    monkeypatch.delenv("AI_MODEL_ADVISOR_HOME")
    assert default_feedback_path() == Path.home() / ".ai-model-advisor" / "feedback.jsonl"


def test_a_tilde_means_the_home_folder(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    advisor = Advisor(feedback="~/own/feedback.jsonl")
    advisor.record_outcome(
        provider="openai", model_id="invented", effort="low", execution_mode="single",
        outcome="success",
    )
    assert (tmp_path / "own" / "feedback.jsonl").is_file()
    assert not (tmp_path / "~").exists()
