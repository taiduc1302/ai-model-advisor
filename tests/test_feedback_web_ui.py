import http.client
import json
import re
import threading
from importlib.resources import files

import pytest

from ai_model_advisor.api import Advisor
from ai_model_advisor.web_server import make_server


@pytest.fixture
def server(tmp_path):
    instance = make_server(port=0, feedback_path=tmp_path / "observations.jsonl")
    thread = threading.Thread(target=instance.serve_forever, daemon=True)
    thread.start()
    yield instance, tmp_path / "observations.jsonl"
    instance.shutdown()
    instance.server_close()
    thread.join(timeout=3)


def post(server, route, body, origin=None):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    headers = {"Content-Type": "application/json"}
    if origin:
        headers["Origin"] = origin
    conn.request("POST", route, json.dumps(body), headers)
    result = conn.getresponse()
    status, payload = result.status, json.loads(result.read())
    conn.close()
    return status, payload


def decide(server):
    status, result = post(server, "/api/decide", {
        "task": "Audit this repository and fix failing tests",
        "provider": "all", "priority": "balanced",
    })
    assert status == 200
    return result


def test_feedback_round_trip_persists_without_task_text(server):
    instance, path = server
    decision = decide(instance)
    assert "primary" in decision["feedback_options"]
    assert len(decision["decision_id"]) >= 20
    status, saved = post(instance, "/api/feedback", {
        "decision_id": decision["decision_id"],
        "configuration": "primary", "outcome": "partial",
        "latency_seconds": 28.5, "cost_usd": 0.25,
    })
    assert status == 200
    assert saved["saved"] is True
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1
    assert rows[0]["outcome"] == "partial"
    assert rows[0]["model_id"] == decision["decision"]["primary"]["model_id"]
    assert rows[0]["latency_seconds"] == 28.5
    assert rows[0]["cost_usd"] == 0.25
    assert rows[0]["task_id"].startswith("web-")
    assert "Audit this repository" not in path.read_text(encoding="utf-8")
    status, _ = post(instance, "/api/feedback", {
        "decision_id": decision["decision_id"],
        "configuration": "primary", "outcome": "success",
    })
    assert status == 409
    assert len(path.read_text(encoding="utf-8").splitlines()) == 1


@pytest.mark.parametrize("field,value", [
    ("outcome", "excellent"),
    ("configuration", "arbitrary"),
    ("latency_seconds", -5),
    ("cost_usd", -1),
    ("cost_usd", "free"),
])
def test_invalid_feedback_rejected_without_write(server, field, value):
    instance, path = server
    issued = decide(instance)
    payload = {
        "decision_id": issued["decision_id"],
        "configuration": "primary", "outcome": "success",
    }
    payload[field] = value
    status, _ = post(instance, "/api/feedback", payload)
    assert status == 400
    assert not path.exists()


def test_unknown_token_and_foreign_origin_denied(server):
    instance, path = server
    status, _ = post(instance, "/api/feedback", {
        "decision_id": "X" * 32, "configuration": "primary", "outcome": "success",
    })
    assert status == 409
    issued = decide(instance)
    status, _ = post(instance, "/api/feedback", {
        "decision_id": issued["decision_id"],
        "configuration": "primary", "outcome": "success",
    }, origin="https://evil.example")
    assert status == 403
    assert not path.exists()


def test_feedback_button_label_is_reset_for_each_recommendation():
    """After one saved result the button kept saying "Result saved" for the next one."""
    web = files("ai_model_advisor").joinpath("web")
    page = web.joinpath("index.html").read_text(encoding="utf-8")
    script = web.joinpath("app.js").read_text(encoding="utf-8")
    label = re.search(r'id="feedback-submit"[^>]*>([^<]+)<', page).group(1)
    render = script[script.index("function render("):script.index("function showError(")]
    assert f'$("feedback-submit").textContent="{label}"' in render


def test_decision_waits_for_a_result_that_is_being_recorded(tmp_path):
    """Recording swaps the evidence and the engine one after the other."""
    recording, deciding = threading.Event(), threading.Event()
    seen_half_way = []

    class SlowAdvisor(Advisor):
        def record_outcome(self, **values):
            recording.set()
            deciding.wait(timeout=0.5)  # Room for a decision that does not wait.
            result = super().record_outcome(**values)
            recording.clear()
            return result

        def decide_task(self, *args, **options):
            deciding.set()
            seen_half_way.append(recording.is_set())
            return super().decide_task(*args, **options)

    instance = make_server(port=0, advisor=SlowAdvisor(feedback=tmp_path / "rows.jsonl"))
    thread = threading.Thread(target=instance.serve_forever, daemon=True)
    thread.start()
    try:
        token = decide(instance)["decision_id"]
        deciding.clear()
        replies = []
        saving = threading.Thread(target=lambda: replies.append(post(
            instance, "/api/feedback",
            {"decision_id": token, "configuration": "primary", "outcome": "success"},
        )))
        saving.start()
        assert recording.wait(timeout=3)
        decide(instance)
        saving.join(timeout=3)
    finally:
        instance.shutdown()
        instance.server_close()
        thread.join(timeout=3)
    assert replies[0][0] == 200
    assert seen_half_way == [False, False]


def test_feedback_selects_are_not_held_at_the_height_of_the_provider_select():
    """43px minus border and 11px padding leaves 19px, less than one line of 16px text."""
    css = files("ai_model_advisor").joinpath("web", "app.css").read_text(encoding="utf-8")
    rules = dict(re.findall(r"([^{}]+)\{([^{}]*)\}", css))
    assert "height:43px" in rules["select"]
    assert "height:auto" in rules[".feedback-panel select"].split(";")
