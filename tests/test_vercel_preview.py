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
            host=HOST, content_type="application/json", length=None):
    raw = json.dumps(payload).encode() if payload is not None else b""
    captured = {}
    environ = {
        "REQUEST_METHOD": method, "PATH_INFO": path, "HTTP_HOST": host,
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
    assert b'hidden class="feedback-panel"' in body
    assert b"Your task stays on this machine" not in body
    assert headers["Cache-Control"] == "no-store"
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    for path in ("/app.js", "/app.css", "/favicon.svg"):
        assert request(path)[0].startswith("200")
    assert b".feedback-panel[hidden]" in request("/app.css")[2]


def test_real_engine_health_and_decision():
    assert json.loads(request("/api/health")[2])["ok"] is True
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
