"""Local UI tests: no paid provider calls and no browser dependencies."""
import http.client
import json
import threading

import pytest

from ai_model_advisor.web_server import (
    MAX_TASK_CHARS,
    make_server,
    parse_decision_request,
)


@pytest.fixture
def local_server():
    server = make_server(port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()
    thread.join(timeout=3)


def request(server, method, path, body=None, *, host="127.0.0.1", headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    data = json.dumps(body) if body is not None else None
    options = {"Host": host}
    if data is not None:
        options["Content-Type"] = "application/json"
    if headers:
        options.update(headers)
    conn.request(method, path, body=data, headers=options)
    response = conn.getresponse()
    result = response.read()
    status = response.status
    response_headers = dict(response.getheaders())
    conn.close()
    return status, result, response_headers


def test_web_assets_and_security_headers(local_server):
    for path in ("/", "/app.css", "/app.js", "/favicon.svg"):
        status, body, headers = request(local_server, "GET", path)
        assert status == 200 and body
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert "default-src 'none'" in headers["Content-Security-Policy"]
    status, body, _ = request(local_server, "GET", "/")
    assert b"Find the right AI" in body


def test_local_meta_and_real_routing(local_server):
    code, body, _ = request(local_server, "GET", "/api/meta")
    meta = json.loads(body)
    assert code == 200
    assert meta["provider_calls"] is False
    assert meta["current_models"] > 0
    status, body, _ = request(
        local_server,
        "POST",
        "/api/decide",
        {"task": "Audit the repository, find failing tests, and fix errors.",
         "provider": "openai", "priority": "quality"},
    )
    payload = json.loads(body)
    assert status == 200
    assert payload["provider_calls"] is False
    assert payload["decision"]["primary"]["provider"] == "openai"
    assert payload["decision"]["escalation_triggers"]
    assert payload["decision"]["personal_evidence"]


@pytest.mark.parametrize("payload", [
    {},
    {"task": "", "provider": "all", "priority": "balanced"},
    {"task": "x" * (MAX_TASK_CHARS + 1), "provider": "all", "priority": "balanced"},
    {"task": "fix a bug", "provider": "evil", "priority": "balanced"},
    {"task": "fix a bug", "provider": "all", "priority": "invalid"},
    {"task": "fix", "provider": "all", "priority": "balanced", "unexpected": 1},
])
def test_invalid_requests_rejected(payload):
    with pytest.raises(ValueError):
        parse_decision_request(payload)


def test_rejects_remote_bind():
    with pytest.raises(ValueError, match="127.0.0.1"):
        make_server(host="0.0.0.0", port=0)


def test_host_origin_and_unknown_endpoints(local_server):
    status, _, _ = request(local_server, "GET", "/", host="evil.example")
    assert status == 403
    status, _, _ = request(
        local_server, "POST", "/api/decide",
        {"task": "test", "provider": "all", "priority": "balanced"},
        headers={"Origin": "http://evil.example"},
    )
    assert status == 403
    status, _, _ = request(local_server, "GET", "/unknown")
    assert status == 404
    status, _, _ = request(local_server, "POST", "/missing", {})
    assert status == 404


def test_oversized_post_is_rejected(local_server):
    status, _, _ = request(local_server, "POST", "/api/decide", {
        "task": "x" * 20000,
        "provider": "all",
        "priority": "balanced",
    })
    assert status == 413


@pytest.mark.parametrize("path,body,headers,status,message", [
    ("/api/decide", {"task": "x" * 60000, "provider": "all", "priority": "balanced"},
     None, 413, "too large"),
    ("/api/decide", {"task": "test", "provider": "all", "priority": "balanced"},
     {"Origin": "http://evil.example"}, 403, "Cross-origin"),
    ("/api/decide", {"task": "test", "provider": "all", "priority": "balanced"},
     {"Content-Type": "text/plain"}, 415, "send JSON"),
    ("/api/decide", {"task": "test", "provider": "all", "priority": "balanced"},
     {"Host": "evil.example"}, 403, "local requests"),
    ("/missing", {"task": "test"}, None, 404, "not found"),
])
def test_rejected_post_always_delivers_its_reply(
    local_server, path, body, headers, status, message
):
    """Windows resets a connection that is closed with unread input.

    The client then loses the status and message, so the browser can only say
    "Failed to fetch". Repeat each case because the loss depended on timing.
    """
    for _ in range(10):
        code, reply, _ = request(local_server, "POST", path, body, headers=headers)
        assert code == status
        assert message in json.loads(reply)["error"]


@pytest.mark.parametrize("character", ["a", "\u0436", "\u1ebf", "\u6d4b", "\u0e17"])
def test_longest_task_the_form_allows_is_accepted(local_server, character):
    """The form counts characters, the server counts bytes: any script must fit."""
    body = json.dumps(
        {"task": character * MAX_TASK_CHARS, "provider": "all", "priority": "balanced"},
        ensure_ascii=False,
    ).encode("utf-8")
    conn = http.client.HTTPConnection("127.0.0.1", local_server.server_port, timeout=5)
    conn.request("POST", "/api/decide", body=body, headers={"Content-Type": "application/json"})
    response = conn.getresponse()
    result = json.loads(response.read())
    conn.close()
    assert response.status == 200
    assert result["decision"]["task"] == character * MAX_TASK_CHARS


def test_design_reference_contract_in_existing_web_suite():
    """Execute the new UX contract as part of the existing, CI-selected web lane.

    CI explicitly runs tests/test_web_ui.py. Keep the separate focused test file
    discoverable without depending on GitHub Actions or a browser driver here.
    """
    from pathlib import Path
    from runpy import run_path

    checks = run_path(str(Path(__file__).with_name("test_design_reference_ux.py")))
    checks["test_decision_comparison_semantics_and_no_duplicate_ids"]()
    checks["test_comparison_is_local_text_only_and_uses_no_new_api"]()


def test_task_with_half_a_surrogate_pair_gets_an_answer(local_server):
    """The answer repeats the task, could not be encoded, and became an error 400."""
    task = "Fix the failing tests \ud800"
    status, body, _ = request(
        local_server, "POST", "/api/decide",
        {"task": task, "provider": "all", "priority": "balanced"},
    )
    assert status == 200
    assert json.loads(body)["decision"]["task"] == task
