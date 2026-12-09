"""Protected Vercel preview only; the loopback server remains unchanged."""
from __future__ import annotations

import json
import os
import sys
from importlib.resources import files
from pathlib import Path

# Vercel can run the source tree without installing this project's wheel.
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

PREVIEW_REF = "preview/vercel-advisor-20261209"
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; "
    "img-src 'self'; connect-src 'self'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)


def respond(start_response, status, body, content_type="application/json; charset=utf-8"):
    if isinstance(body, dict):
        body = json.dumps(body, ensure_ascii=False).encode("utf-8")
    start_response(status, [
        ("Content-Type", content_type),
        ("Content-Length", str(len(body))),
        ("Cache-Control", "no-store"),
        ("X-Content-Type-Options", "nosniff"),
        ("Referrer-Policy", "no-referrer"),
        ("X-Frame-Options", "DENY"),
        ("Content-Security-Policy", CSP),
    ])
    return [body]


def preview_host(environ):
    """Only the isolated Git preview, never production or custom domains."""
    if os.environ.get("VERCEL_ENV") != "preview":
        return None
    if os.environ.get("VERCEL_GIT_COMMIT_REF") != PREVIEW_REF:
        return None
    host = environ.get("HTTP_HOST", "").lower()
    allowed = {
        os.environ.get("VERCEL_URL", "").lower(),
        os.environ.get("VERCEL_BRANCH_URL", "").lower(),
    }
    if not host.endswith(".vercel.app") or host not in allowed:
        return None
    return host


def preview_html(text):
    replacements = {
        "LOCAL MODE": "CLOUD PREVIEW",
        "Private by default.<br>Your task stays on this machine.":
            "Protected test deployment.<br>Use fictional tasks only. "
            "Task text is sent to the server; feedback is disabled.",
        '<section class="feedback-panel"':
            '<section hidden class="feedback-panel"',
        "Describe your task</label>": "Describe a fictional task</label>",
        "Personal evidence</h3>": "Personal evidence (disabled in preview)</h3>",
    }
    for before, after in replacements.items():
        if text.count(before) != 1:
            raise RuntimeError("Preview UI contract changed")
        text = text.replace(before, after)
    return text


def app(environ, start_response):
    """WSGI adapter. Vercel Authentication is required at the project boundary."""
    host = preview_host(environ)
    if not host:
        return respond(start_response, "403 Forbidden", {"error": "Preview only."})

    method = environ.get("REQUEST_METHOD", "")
    path = environ.get("PATH_INFO", "")
    try:
        from ai_model_advisor import Advisor, __version__
        from ai_model_advisor.web_server import (
            ASSETS, MAX_BODY_BYTES, PRIORITIES, parse_decision_request,
        )

        if method == "GET" and path in ASSETS:
            filename, content_type = ASSETS[path]
            body = files("ai_model_advisor").joinpath("web", filename).read_bytes()
            if path == "/":
                body = preview_html(body.decode("utf-8")).encode("utf-8")
            elif path == "/app.css":
                body += b"\n.feedback-panel[hidden]{display:none!important}\n"
            return respond(start_response, "200 OK", body, content_type)

        if method == "GET" and path in ("/api/meta", "/api/health"):
            advisor = Advisor()
            if path == "/api/health":
                decision = advisor.decide_task(
                    "Review a fictional Python repository and verify its tests."
                )
                return respond(start_response, "200 OK", {
                    "ok": decision.primary is not None,
                    "mode": "protected-preview", "provider_calls": False,
                })
            return respond(start_response, "200 OK", {
                "version": __version__, "registry_as_of": advisor.registry_as_of,
                "current_models": len(advisor.models()),
                "mode": "protected-preview", "provider_calls": False,
                "feedback_records": 0,
            })

        if path == "/api/feedback":
            return respond(start_response, "404 Not Found", {
                "error": "Feedback is disabled in cloud preview."
            })
        if method != "POST" or path != "/api/decide":
            return respond(start_response, "404 Not Found", {"error": "Not found."})
        if environ.get("HTTP_ORIGIN") != f"https://{host}":
            return respond(start_response, "403 Forbidden", {"error": "Invalid origin."})
        if environ.get("CONTENT_TYPE", "").split(";")[0].strip() != "application/json":
            return respond(start_response, "415 Unsupported Media Type", {
                "error": "Send JSON."
            })
        try:
            length = int(environ.get("CONTENT_LENGTH", "0"))
            if not 1 <= length <= MAX_BODY_BYTES:
                return respond(start_response, "413 Payload Too Large", {
                    "error": "Invalid body length."
                })
            raw = environ["wsgi.input"].read(length)
            if len(raw) != length:
                raise ValueError("Incomplete body")
            task, provider, priority = parse_decision_request(json.loads(raw))
        except (ValueError, TypeError, UnicodeError):
            return respond(start_response, "400 Bad Request", {"error": "Invalid request."})
        cost, latency = PRIORITIES[priority]
        decision = Advisor().decide_task(
            task, providers=None if provider == "all" else (provider,),
            cost_sensitivity=cost, latency_sensitivity=latency,
        )
        return respond(start_response, "200 OK", {
            "decision": decision.as_dict(),
            "feedback_options": [],
            "provider_calls": False,
        })
    except Exception:
        # Do not expose or log task text, tracebacks, or environment variables.
        return respond(start_response, "500 Internal Server Error", {
            "error": "Preview request failed."
        })
