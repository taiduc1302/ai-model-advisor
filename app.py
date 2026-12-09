"""Protected Vercel preview only; the loopback server remains unchanged."""
from __future__ import annotations

import json
import os
import sys
from importlib.resources import files
from pathlib import Path
from urllib.parse import parse_qs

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


SCENARIOS = {
    "code": "Audit a fictional Python repository, find the root cause of failing tests, fix it and run tests.",
    "tender": "Review a fictional civil tender PDF, compare quantities in Excel, identify missing scope and prepare an RFI report.",
    "research": "Research several public sources, compare evidence and write a concise report with limitations.",
    "email": "Write a short polite email asking a fictional supplier for an updated quote.",
    "automation": "Design an automation workflow across multiple services, with independent checks and manual approval.",
}
PREVIEW_ASSETS = {
    "/": ("preview.html", "text/html; charset=utf-8"),
    "/preview.js": ("preview.js", "text/javascript; charset=utf-8"),
    "/preview.css": ("preview.css", "text/css; charset=utf-8"),
    "/favicon.svg": ("favicon.svg", "image/svg+xml"),
}


def model_catalog(advisor):
    return {
        "registry_as_of": advisor.registry_as_of,
        "models": [
            {
                "provider": m.provider, "model_id": m.model_id, "label": m.label,
                "context_tokens": m.context_tokens, "max_output_tokens": m.max_output_tokens,
                "input_usd_per_mtok": m.input_usd_per_mtok,
                "output_usd_per_mtok": m.output_usd_per_mtok,
                "efforts": list(m.efforts), "execution_modes": list(m.execution_modes),
                "capabilities": m.capabilities, "source_ids": list(m.source_ids),
            }
            for m in advisor.models()
        ],
    }


def decision_payload(decision, analysis, priority):
    data = decision.as_dict()
    # Keep the original task in the browser, not in a second response copy.
    data.pop("task", None)
    return {
        "decision": data, "analysis": analysis, "priority": priority,
        "feedback_options": [], "provider_calls": analysis["mode"] == "ai",
    }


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
            MAX_BODY_BYTES, PRIORITIES, parse_decision_request,
        )

        from ai_model_advisor.semantic import MODEL, SemanticUnavailable, enabled, semantic_decision

        if method == "GET" and path in PREVIEW_ASSETS:
            filename, content_type = PREVIEW_ASSETS[path]
            body = files("ai_model_advisor").joinpath("web", filename).read_bytes()
            return respond(start_response, "200 OK", body, content_type)

        if method == "GET" and path == "/api/catalog":
            return respond(start_response, "200 OK", model_catalog(Advisor()))

        if method == "GET" and path == "/api/experiment":
            query = parse_qs(environ.get("QUERY_STRING", ""))
            if set(query) != {"scenario"} or len(query["scenario"]) != 1:
                return respond(start_response, "400 Bad Request", {"error": "Choose a scenario."})
            scenario = query["scenario"][0]
            if scenario not in SCENARIOS:
                return respond(start_response, "400 Bad Request", {"error": "Unknown scenario."})
            advisor = Advisor()
            rows = []
            for priority, (cost, latency) in PRIORITIES.items():
                decision = advisor.decide_task(
                    SCENARIOS[scenario], cost_sensitivity=cost, latency_sensitivity=latency,
                )
                rows.append(decision_payload(decision, {"mode": "rules"}, priority))
            return respond(start_response, "200 OK", {
                "scenario": scenario, "task": SCENARIOS[scenario], "rows": rows,
                "provider_calls": False, "registry_as_of": advisor.registry_as_of,
            })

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
                "feedback_records": 0, "ai_available": enabled(), "classifier": MODEL,
                "rules_language": "English-first",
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
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError("Expected an object")
            if set(payload) - {"task", "provider", "priority", "mode", "consent"}:
                raise ValueError("Unexpected field")
            mode = payload.get("mode", "rules")
            if mode not in ("rules", "ai"):
                raise ValueError("Invalid mode")
            if mode == "ai" and payload.get("consent") is not True:
                return respond(start_response, "400 Bad Request", {
                    "error": "Explicit consent is required for AI analysis."
                })
            task, provider, priority = parse_decision_request(
                {key: payload[key] for key in ("task", "provider", "priority")}
            )
        except (ValueError, TypeError, UnicodeError, KeyError):
            return respond(start_response, "400 Bad Request", {"error": "Invalid request."})
        cost, latency = PRIORITIES[priority]
        advisor = Advisor()
        if mode == "ai":
            if not enabled():
                return respond(start_response, "503 Service Unavailable", {
                    "error": "AI analysis is disabled. Use rules mode.",
                    "code": "ai_disabled",
                })
            try:
                decision, analysis = semantic_decision(advisor, task, provider, cost, latency)
            except SemanticUnavailable as exc:
                return respond(start_response, "503 Service Unavailable", {
                    "error": str(exc), "code": "ai_unavailable",
                })
        else:
            decision = advisor.decide_task(
                task, providers=None if provider == "all" else (provider,),
                cost_sensitivity=cost, latency_sensitivity=latency,
            )
            analysis = {"mode": "rules"}
        return respond(start_response, "200 OK", decision_payload(decision, analysis, priority))
    except Exception:
        # Do not expose or log task text, tracebacks, or environment variables.
        return respond(start_response, "500 Internal Server Error", {
            "error": "Preview request failed."
        })
