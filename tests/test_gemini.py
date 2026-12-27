"""Offline provider contract tests. No Google requests or credentials required."""

import asyncio
import json

import httpx
import pytest

import agent
import gemini_planner
import llm
from main import health


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", " private-test-credential ")
    monkeypatch.setenv("GEMINI_MODEL", " models/gemini-2.5-flash ")
    monkeypatch.setattr(gemini_planner, "_last_check", {})
    monkeypatch.setattr(gemini_planner, "_catalog", None)
    monkeypatch.setattr(gemini_planner, "_replacement", None)
    monkeypatch.setattr(gemini_planner, "_cooldown", {})

    async def get_models(client, url, **kwargs):
        assert url == gemini_planner.MODELS_URL
        assert kwargs["headers"]["x-goog-api-key"] == "private-test-credential"
        return httpx.Response(
            200, request=httpx.Request("GET", url), json={"models": []}
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", get_models)


def run(monkeypatch, payload, status=200):
    async def post(self, url, **kwargs):
        assert url.endswith("/models/gemini-2.5-flash:generateContent")
        assert kwargs["headers"]["x-goog-api-key"] == "private-test-credential"
        schema = kwargs["json"]["tools"][0]["functionDeclarations"][0]["parameters"]
        assert "anyOf" not in json.dumps(schema)
        if isinstance(payload, Exception):
            raise payload
        return httpx.Response(status, request=httpx.Request("POST", url), json=payload)

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    metrics = {}
    plan = asyncio.run(agent.plan("find dosa under 300 no peanuts", metrics))
    return plan, metrics


@pytest.mark.parametrize(
    ("status", "message", "reason"),
    [
        (400, "Thinking level not supported for model", "unsupported_thinking_config"),
        (400, "API_KEY_INVALID", "invalid_api_key"),
        (403, "Your API key was reported as leaked", "api_key_reported_leaked"),
        (403, "API_KEY_SERVICE_BLOCKED", "api_key_restricted"),
        (404, "models/unknown", "model_not_found_or_unsupported"),
        (
            404,
            "Model is not available to new users",
            "model_not_available_to_new_users",
        ),
        (404, "Model has been retired", "model_deprecated_or_retired"),
        (429, "RESOURCE_EXHAUSTED", "quota_or_rate_limit"),
        (429, "Quota exceeded, limit: 0", "quota_limit_zero"),
        (400, "invalid tools[0].function_declarations", "tool_schema_rejected"),
        (503, "unavailable", "provider_unavailable"),
    ],
)
def test_safe_diagnostics(monkeypatch, caplog, status, message, reason):
    assert health()["gemini"]["status"] == "untested"
    plan, metrics = run(
        monkeypatch,
        {"error": {"message": message + " private-test-credential find dosa"}},
        status,
    )
    assert plan.query == "dosa"
    assert metrics["mode"] == "local fallback"
    assert metrics["reason"] == reason
    assert health()["gemini"]["http_status"] == status
    assert health()["gemini"]["reason"] == reason
    assert health()["agent"] == "Local"
    assert reason in caplog.text
    public = json.dumps([health(), metrics]) + caplog.text
    assert "private-test-credential" not in public
    assert "find dosa" not in public


@pytest.mark.parametrize(
    ("payload", "reason"),
    [
        (httpx.ReadTimeout("secret"), "timeout"),
        (httpx.ConnectError("secret"), "transport_error"),
        ({"candidates": []}, "invalid_response_shape"),
        ({"candidates": [{"finishReason": "SAFETY"}]}, "missing_or_invalid_tool_call"),
        ({"promptFeedback": {"blockReason": "SAFETY"}}, "prompt_blocked"),
        (
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "functionCall": {
                                        "name": "plan_meal",
                                        "args": {"action": "place_order"},
                                    }
                                }
                            ]
                        }
                    }
                ]
            },
            "invalid_plan",
        ),
    ],
)
def test_bad_response(monkeypatch, payload, reason, caplog):
    plan, metrics = run(monkeypatch, payload)
    assert plan.action == "find" and metrics["reason"] == reason
    assert "secret" not in caplog.text


def test_recovery_without_valid_pricing(monkeypatch):
    run(monkeypatch, {}, 429)
    llm._pauses.clear()  # Simulate the end of Retry-After.
    monkeypatch.setenv("INPUT_USD_PER_MILLION", "unknown")
    monkeypatch.setenv("OUTPUT_USD_PER_MILLION", "1")
    plan, metrics = run(
        monkeypatch,
        {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "functionCall": {
                                    "name": "plan_meal",
                                    "args": {"action": "find", "query": "masala dosa"},
                                }
                            }
                        ]
                    }
                }
            ],
            "usageMetadata": {
                "promptTokenCount": 5,
                "candidatesTokenCount": 10,
                "thoughtsTokenCount": 3,
            },
        },
    )
    assert (
        plan.query == "masala dosa"
        and plan.max_price == 300
        and "peanut" in plan.exclude_allergens
    )
    assert (
        metrics["mode"] == "gemini"
        and metrics["output_tokens"] == 13
        and metrics["cost_usd"] is None
    )
    assert health()["gemini"]["status"] == "ready"
    assert health()["gemini"]["reason"] is None


def test_empty_key_and_bad_model(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "bad/credential")
    assert health()["gemini"]["reason"] == "invalid_model_name"
    assert "bad/credential" not in json.dumps(health())
    monkeypatch.setenv("GEMINI_MODEL", " ")
    monkeypatch.setenv("GEMINI_API_KEY", " ")
    metrics = {}
    asyncio.run(agent.plan("find dosa", metrics))
    assert metrics["mode"] == "local"
    assert health()["gemini"]["model"] == "gemini-3.5-flash-lite"
    assert health()["gemini"]["status"] == "disabled"


def test_flash_model_discovery_filters_and_caches(monkeypatch):
    fetched = []

    async def list_models(client, url, **kwargs):
        fetched.append(url)
        items = [
            {
                "name": "models/" + name,
                "supportedGenerationMethods": ["generateContent"],
            }
            for name in [
                "gemini-3.5-flash",
                "gemini-3-flash-preview",
                "gemini-2.5-pro",
                "gemini-3.1-flash-lite",
                "gemini-flash-latest",
                "gemini-3-flash-image",
            ]
        ]
        items.append(
            {
                "name": "models/gemini-5-flash",
                "supportedGenerationMethods": ["embedContent"],
            }
        )
        return httpx.Response(
            200, request=httpx.Request("GET", url), json={"models": items}
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", list_models)

    async def check():
        async with httpx.AsyncClient() as client:
            for _ in range(2):
                assert await gemini_planner.available_flash_models(client, "dummy") == [
                    "gemini-3.5-flash",
                    "gemini-3-flash-preview",
                    "gemini-3.1-flash-lite",
                    "gemini-flash-latest",
                ]

    asyncio.run(check())
    assert fetched == [gemini_planner.MODELS_URL]


def test_stable_flash_only():
    assert gemini_planner.stable_flash_models(
        ["gemini-3.8-flash", "gemini-3.6-flash"]
    ) == ["gemini-3.6-flash", "gemini-3.8-flash"]
    names = [
        "gemini-3.7-flash",
        "gemini-3.10-flash",
        "gemini-4-flash-preview",
        "gemini-5-pro",
        "gemini-6-flash-lite",
        "gemini-flash-latest",
    ]
    assert gemini_planner.stable_flash_models(names) == [
        "gemini-3.10-flash",
        "gemini-3.7-flash",
    ]


@pytest.mark.parametrize("replacement_code", [200, 403, 429, 503])
def test_model_switch_and_cache(monkeypatch, replacement_code):
    urls = []

    async def post(self, url, **kwargs):
        urls.append(url)
        if "2.5-flash" in url:
            return httpx.Response(
                404,
                request=httpx.Request("POST", url),
                json={"error": {"message": "unavailable to new users"}},
            )
        call = {"name": "plan_meal", "args": {"action": "find", "query": "dosa"}}
        data = {"candidates": [{"content": {"parts": [{"functionCall": call}]}}]}
        return httpx.Response(
            replacement_code, request=httpx.Request("POST", url), json=data
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    monkeypatch.setattr(
        gemini_planner,
        "_catalog",
        (
            float("inf"),
            [
                "gemini-2.5-flash",
                "gemini-3.7-flash",
                "gemini-3.8-flash",
                "gemini-4-flash-preview",
            ],
        ),
    )
    metrics = {}
    asyncio.run(agent.plan("find dosa", metrics))
    assert len(urls) == 2 and "3.8-flash:" in urls[-1]
    assert (
        health()["gemini"]["model_switch_reason"] == "model_not_available_to_new_users"
    )
    if replacement_code == 200:
        assert metrics["mode"] == "gemini"
        assert (
            metrics["model"] == health()["gemini"]["active_model"] == "gemini-3.8-flash"
        )
        assert metrics["requested_model"] == "gemini-2.5-flash"
        asyncio.run(agent.plan("find dosa", {}))
        assert len(urls) == 3 and urls[1] == urls[2]
    else:
        assert metrics["mode"] == "local fallback"
        assert health()["gemini"]["http_status"] == replacement_code
        assert bool(health()["gemini"]["cooldown_models"]) == (replacement_code >= 500)


def test_timeout_only_switches_on_next_request(monkeypatch):
    urls = []

    async def post(self, url, **kwargs):
        urls.append(url)
        if "2.5-flash" in url:
            return httpx.Response(
                404,
                request=httpx.Request("POST", url),
                json={"error": {"message": "unavailable to new users"}},
            )
        assert (
            kwargs["json"]["generationConfig"]["thinkingConfig"]["thinkingLevel"]
            == "LOW"
        )
        if "3.8-flash" in url:
            raise httpx.ReadTimeout("timeout")
        return httpx.Response(200, request=httpx.Request("POST", url), json={})

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    monkeypatch.setattr(
        gemini_planner,
        "_catalog",
        (float("inf"), ["gemini-3.7-flash", "gemini-3.8-flash"]),
    )
    metrics = {}
    asyncio.run(agent.plan("find dosa", metrics))
    assert metrics["reason"] == "timeout" and len(urls) == 2
    assert health()["gemini"]["cooldown_models"] == ["gemini-3.8-flash"]
    llm._pauses.clear()  # Next eligible attempt after a transport timeout.
    asyncio.run(agent.plan("find biryani", {}))
    assert len(urls) == 4 and "3.7-flash" in urls[-1]
