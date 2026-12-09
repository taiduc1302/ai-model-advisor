"""Offline contract for the isolated, stateless Vercel adapter."""
import io
import json
from unittest.mock import patch

from app import PREVIEW_REF, app

HOST = "example-preview.vercel.app"
ENV = {
    "VERCEL_ENV": "preview",
    "VERCEL_GIT_COMMIT_REF": PREVIEW_REF,
    "VERCEL_URL": HOST,
}
SAMPLE = {"task": "Review a fictional Python repo and run tests.",
          "provider": "all", "priority": "balanced"}


def request(path="/", method="GET", payload=None, origin=None, env=None,
            host=HOST, content_type="application/json", length=None, query=""):
    raw = json.dumps(payload).encode() if payload is not None else b""
    captured = {}
    environ = {
        "REQUEST_METHOD": method, "PATH_INFO": path, "HTTP_HOST": host, "QUERY_STRING": query,
        "HTTP_ORIGIN": origin if origin is not None else "https://" + HOST,
        "CONTENT_TYPE": content_type,
        "CONTENT_LENGTH": str(len(raw) if length is None else length),
        "wsgi.input": io.BytesIO(raw),
    }

    def start_response(status, headers):
        captured.update(status=status, headers=dict(headers))

    with patch.dict("os.environ", ENV if env is None else env, clear=True):
        body = b"".join(app(environ, start_response))
    return captured["status"], captured["headers"], body


def test_closed_outside_exact_preview():
    for env in ({}, {**ENV, "VERCEL_ENV": "production"},
                {**ENV, "VERCEL_GIT_COMMIT_REF": "main"}):
        assert request(env=env)[0].startswith("403")
    assert request(host="other.vercel.app")[0].startswith("403")
    assert request(host="example.com")[0].startswith("403")


def test_assets_and_disclosure():
    status, headers, body = request()
    assert status.startswith("200")
    assert b"CLOUD PREVIEW" in body
    assert b"Use fictional tasks only" in body
    assert b'AI mode' in body or b'AI Gateway' in body
    assert b'page-results' in body and b'page-compare' in body and b'page-lab' in body
    assert b"Your task stays on this machine" not in body
    assert headers["Cache-Control"] == "no-store"
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    for path in ("/preview.js", "/preview.css", "/favicon.svg"):
        assert request(path)[0].startswith("200")
    assert b"[hidden]{display:none!important}" in request("/preview.css")[2]

def test_real_engine_health_and_decision():
    health = json.loads(request("/api/health")[2])
    assert health["ok"] is True and all(health["checks"].values())
    meta = json.loads(request("/api/meta")[2])
    assert meta["mode"] == "protected-preview" and meta["current_models"] > 0
    status, _, body = request("/api/decide", "POST", SAMPLE)
    assert status.startswith("200")
    data = json.loads(body)
    assert data["decision"]["primary"]
    assert data["provider_calls"] is False
    assert data["feedback_options"] == [] and "decision_id" not in data


def test_no_feedback_no_cross_origin_and_bounded_requests():
    assert request("/api/feedback", "POST", {})[0].startswith("404")
    assert request("/api/decide", "POST", SAMPLE,
                   origin="https://other.example")[0].startswith("403")
    assert request("/api/decide", "POST", SAMPLE, origin="")[0].startswith("403")
    assert request("/api/decide", "POST", SAMPLE,
                   content_type="text/plain")[0].startswith("415")
    assert request("/api/decide", "POST", SAMPLE, length=16385)[0].startswith("413")
    assert request("/api/decide", "POST", {**SAMPLE, "priority": []})[0].startswith("400")
    assert request("/api/decide", "POST", {**SAMPLE, "task": ""})[0].startswith("400")
    assert request("/unknown")[0].startswith("404")


def test_catalog_and_experiment_use_registry_and_rules():
    status, _, raw = request("/api/catalog")
    assert status.startswith("200")
    catalog = json.loads(raw)
    assert catalog["registry_as_of"] and catalog["models"]
    status, _, raw = request("/api/experiment", query="scenario=tender")
    assert status.startswith("200")
    result = json.loads(raw)
    assert {r["priority"] for r in result["rows"]} == {"balanced", "quality", "cost", "speed"}
    assert all(r["decision"]["primary"] for r in result["rows"])
    assert result["provider_calls"] is False
    assert request("/api/experiment", query="scenario=unknown")[0].startswith("400")


def test_ai_is_explicit_and_disabled_by_default():
    assert json.loads(request("/api/meta")[2])["ai_available"] is False
    assert request("/api/decide", "POST", {**SAMPLE, "mode": "ai"})[0].startswith("400")
    assert request("/api/decide", "POST", {**SAMPLE, "mode": "ai", "consent": True})[0].startswith("503")
    assert request("/api/decide", "POST", {**SAMPLE, "mode": "other"})[0].startswith("400")
    data = json.loads(request("/api/decide", "POST", {**SAMPLE, "mode": "rules"})[2])
    assert data["analysis"]["mode"] == "rules" and "task" not in data["decision"]


def test_mock_gateway_classification_and_ranking():
    from ai_model_advisor.semantic import DIMENSIONS, MODEL

    profile = {
        "category": "debugging", "summary": "Synthetic task interpretation",
        **{dimension: 3 for dimension in DIMENSIONS},
    }
    reply = {
        "choices": [{"message": {"content": json.dumps(profile)}}],
        "usage": {"prompt_tokens": 110, "completion_tokens": 50},
    }

    class FakeResponse:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self, limit):
            return json.dumps(reply).encode()

    with patch("ai_model_advisor.semantic.urlopen", return_value=FakeResponse()) as mocked:
        status, _, raw = request(
            "/api/decide", "POST", {**SAMPLE, "mode": "ai", "consent": True},
            env={**ENV, "ADVISOR_AI_ENABLED": "1", "VERCEL_OIDC_TOKEN": "synthetic"},
        )
        assert status.startswith("200")
        assert mocked.call_count == 1
        sent = json.loads(mocked.call_args.args[0].data)
        assert sent["model"] == MODEL and sent["max_tokens"] == 1024
    result = json.loads(raw)
    assert result["analysis"]["mode"] == "ai" and result["decision"]["primary"]
    assert result["analysis"]["usage"]["prompt_tokens"] == 110
    assert result["provider_calls"] is True
