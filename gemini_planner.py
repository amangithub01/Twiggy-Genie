"""Gemini Developer API function calling, bounded diagnostics and optional pricing."""

import logging
import math
import os
import re
import time
from datetime import UTC, datetime

import httpx
from pydantic import ValidationError

log = logging.getLogger(__name__)
DEFAULT_MODEL = "gemini-3.5-flash-lite"
LEGACY_MODEL = "gemini-2.5-flash"
AUTO_FLASH = {DEFAULT_MODEL, LEGACY_MODEL}
# First replacement verified on Render. Only eligible if Google still lists it.
PREFERRED_FLASH = "gemini-3.6-flash"
_last_check = {}
MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models"
_catalog = None
_replacement = None
_cooldown = {}


async def available_flash_models(client, key):
    """Discover text-capable Flash IDs for this Render process after a model 404."""
    global _catalog
    if _catalog and time.monotonic() < _catalog[0]:
        return _catalog[1]
    try:
        response = await client.get(
            MODELS_URL,
            headers={"x-goog-api-key": key},
            params={"pageSize": 1000},
            timeout=5,
        )
        response.raise_for_status()
        models = [
            entry["name"].removeprefix("models/")
            for entry in response.json()["models"]
            if "generateContent" in entry.get("supportedGenerationMethods", [])
            and re.fullmatch(
                r"models/gemini-(?:[0-9]+(?:[.][0-9]+)?-)?flash(?:-lite)?(?:-latest|-preview(?:-[0-9-]+)?)?",
                entry.get("name", ""),
            )
        ]
    except (httpx.HTTPError, KeyError, TypeError, AttributeError, ValueError) as exc:
        log.warning("Gemini model lookup failed type=%s", type(exc).__name__)
        return []
    _catalog = time.monotonic() + 900, models
    return models


def legacy_render_default():
    # Older Render setups explicitly pinned the now-retired default.
    return bool(os.getenv("RENDER_EXTERNAL_HOSTNAME")) and (
        os.getenv("GEMINI_MODEL", "").strip().removeprefix("models/") == LEGACY_MODEL
    )


def config():
    key = os.getenv("GEMINI_API_KEY", "").strip()
    model = (
        os.getenv("GEMINI_MODEL", "").strip().removeprefix("models/") or DEFAULT_MODEL
    )
    if legacy_render_default():
        model = DEFAULT_MODEL
    # Only safe model identifiers can appear in URLs, logs and public health data.
    if model == key or not re.fullmatch(r"gemini-[a-z0-9][a-z0-9.-]{0,79}", model):
        model = None
    return key, model


def health():
    key, model = config()
    info = {"configured": bool(key), "model": model, "status": "untested"}
    if legacy_render_default():
        info["migrated_from"] = LEGACY_MODEL
    if not key:
        info.update(status="disabled", reason="missing_api_key")
    elif not model:
        info.update(status="error", reason="invalid_model_name")
    elif _last_check.get("model") == model:
        info.update(_last_check)
    info["available_flash_models"] = (
        _catalog[1] if _catalog and time.monotonic() < _catalog[0] else None
    )
    info.setdefault("active_model", None)
    info["preferred_replacement"] = PREFERRED_FLASH if model in AUTO_FLASH else None
    info["cooldown_models"] = [
        name for name, until in _cooldown.items() if until > time.monotonic()
    ]
    return info


def record(model, reason=None, http_status=None, *, attempted=None, switch_reason=None):
    global _last_check
    _last_check = {
        "model": model,
        "attempted_model": attempted,
        "active_model": None if reason else attempted,
        "model_switch_reason": switch_reason,
        "status": "error" if reason else "ready",
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "http_status": http_status,
        "reason": reason,
    }


def provider_detail(response):
    """Retain machine-readable Google diagnostics without echoing response text."""
    try:
        error = response.json()["error"]
        codes = [error.get("status")]
        codes.extend(
            d.get("reason") for d in error.get("details", []) if isinstance(d, dict)
        )
    except (ValueError, TypeError, AttributeError, KeyError):
        return None
    return (
        "/".join(
            code
            for code in codes
            if isinstance(code, str) and re.fullmatch(r"[A-Z][A-Z_]{1,63}", code)
        )[:160]
        or None
    )


def api_reason(response):
    # Inspect provider messages locally. They may echo a credential or user text.
    code = response.status_code
    body = response.text[:16000].lower()
    if "leaked" in body:
        return "api_key_reported_leaked"
    if "api_key_expired" in body or "api key expired" in body:
        return "api_key_expired"
    if (
        "api_key_invalid" in body
        or "api key not valid" in body
        or "invalid api key" in body
        or code == 401
    ):
        return "invalid_api_key"
    if "api_key_" in body and "blocked" in body:
        return "api_key_restricted"
    if "service_disabled" in body or "has not been used in project" in body:
        return "api_disabled"
    if "user location is not supported" in body:
        return "unsupported_region"
    if code == 429 or "resource_exhausted" in body:
        if "limit: 0" in body or '"quotavalue": "0"' in body:
            return "quota_limit_zero"
        if "perday" in body or "per_day" in body:
            return "daily_quota_exceeded"
        if "perminute" in body or "per_minute" in body:
            return "minute_rate_limit"
        return "quota_or_rate_limit"
    if code == 404:
        if re.search(
            r"new (?:users?|customers?|projects?|developers?|accounts?)", body
        ):
            return "model_not_available_to_new_users"
        if any(
            word in body
            for word in (
                "retired",
                "shut down",
                "discontinued",
                "deprecated",
                "no longer available",
                "decommissioned",
            )
        ):
            return "model_deprecated_or_retired"
        if "access" in body and (
            "permission" in body or "does not have access" in body
        ):
            return "model_access_denied"
        if "not found for api version" in body:
            return "model_unavailable_for_api_version"
    if code == 400 and "thinking" in body:
        return "unsupported_thinking_config"
    if code == 404 or ("model" in body and "not supported" in body):
        return "model_not_found_or_unsupported"
    if code == 403:
        return "permission_denied"
    if code >= 500:
        return "provider_unavailable"
    if code == 400 and any(
        term in body for term in ("function_declarations", "parameters", "tools[")
    ):
        return "tool_schema_rejected"
    return "invalid_request" if code == 400 else "api_error"


def schema_for(plan_type):
    # Gemini function declarations use a subset of OpenAPI. Remove JSON Schema
    # defaults and nullable unions. Validate the full constraints on return.
    properties = {}
    for name, field in plan_type.model_json_schema()["properties"].items():
        if "anyOf" in field:
            field = next(item for item in field["anyOf"] if item["type"] != "null")
        prop = {"type": field["type"].upper()}
        if "enum" in field:
            prop["enum"] = field["enum"]
        if "items" in field:
            prop["items"] = {**field["items"], "type": field["items"]["type"].upper()}
        properties[name] = prop
    return {"type": "OBJECT", "properties": properties, "required": ["action"]}


def usage_cost(usage, metrics, prefix=""):
    inputs = usage.get("promptTokenCount")
    outputs = usage.get("candidatesTokenCount")
    thoughts = usage.get("thoughtsTokenCount", 0)
    if not all(type(n) is int and n >= 0 for n in (inputs, outputs, thoughts)):
        return
    metrics.update(input_tokens=inputs, output_tokens=outputs + thoughts)
    try:
        prices = [
            os.getenv(f"{prefix}{kind}_USD_PER_MILLION", "").strip()
            for kind in ("INPUT", "OUTPUT")
        ]
        if not all(prices):
            return
        a, b = map(float, prices)
        cost = (inputs * a + (outputs + thoughts) * b) / 1e6
        if min(a, b) < 0 or not math.isfinite(cost):
            raise ValueError
        metrics["cost_usd"] = cost
    except (ValueError, OverflowError):
        log.warning("Model pricing is invalid. Cost unavailable for this request.")


def stable_flash_models(models):
    # Avoid rolling aliases, previews, non-text variants, Pro and Lite.
    versions = {}
    for name in models:
        match = re.fullmatch(r"gemini-([0-9]{1,3})(?:[.]([0-9]{1,3}))?-flash", name)
        if match:
            versions[name] = (int(match[1]), int(match[2] or 0))
    return sorted(
        versions,
        key=lambda name: (name == PREFERRED_FLASH, versions[name]),
        reverse=True,
    )


async def generate(client, key, model, payload, route):
    """Only an unavailable default or legacy Flash can initiate a switch. Never retry a quota failure."""
    global _replacement

    async def post(name):
        route["attempted"] = name
        config = {"maxOutputTokens": 768}
        if name.startswith("gemini-3"):
            # Flash-Lite has no OFF level. MINIMAL is the documented near-off setting.
            level = (
                "MINIMAL"
                if "flash-lite" in name or name == "gemini-3.6-flash"
                else "LOW"
            )
            config["thinkingConfig"] = {
                "thinkingLevel": level,
                "includeThoughts": False,
            }
        elif name.startswith("gemini-2.5-flash"):
            config["thinkingConfig"] = {"thinkingBudget": 0}
        request = {**payload, "generationConfig": config}
        try:
            response = await client.post(
                f"{MODELS_URL}/{name}:generateContent",
                headers={"x-goog-api-key": key},
                json=request,
            )
            if name != model and (
                response.status_code >= 500
                or (
                    response.status_code == 400
                    and api_reason(response)
                    in {"unsupported_thinking_config", "model_not_found_or_unsupported"}
                )
            ):
                _cooldown[name] = time.monotonic() + 300
            return response
        except httpx.TimeoutException:
            # A timed-out generation could have been billed. Only route the NEXT
            # request elsewhere, and never rotate around auth or quota failures.
            if name != model:
                _cooldown[name] = time.monotonic() + 300
            raise

    if model not in AUTO_FLASH:
        return await post(model)
    if (
        _replacement
        and time.monotonic() < _replacement[0]
        and _cooldown.get(_replacement[1], 0) <= time.monotonic()
    ):
        _, selected, reason = _replacement
        route["switch_reason"] = reason
        response = await post(selected)
        if response.status_code != 404:
            return response
        _replacement = None
    else:
        response = await post(model)
        if response.status_code != 404:
            return response
        reason = api_reason(response)
        if not reason.startswith("model_"):
            return response
        selected = model
        log.warning(
            "Gemini model=%s http_status=404 reason=%s detail=%s",
            model,
            reason,
            provider_detail(response),
        )
    listed = await available_flash_models(client, key)
    available = stable_flash_models(listed)
    if DEFAULT_MODEL in listed:
        available.insert(0, DEFAULT_MODEL)
    alternatives = [
        name
        for name in available
        if name not in {model, selected} and _cooldown.get(name, 0) <= time.monotonic()
    ]
    for candidate in alternatives[:3]:
        route["switch_reason"] = reason
        log.warning(
            "Gemini trying stable replacement model=%s requested=%s reason=%s",
            candidate,
            model,
            reason,
        )
        response = await post(candidate)
        if response.is_success:
            _replacement = (time.monotonic() + 900, candidate, reason)
        if response.status_code != 404:
            break
    return response


async def propose(text, prompt, plan_type, metrics, client):
    key, model = config()
    if not key:
        metrics.update(mode="local", reason="missing_api_key")
        return None

    route = {"attempted": model}

    def failed(reason, code=None, detail=None):
        record(model, reason, code, **route)
        metrics.update(mode="local fallback", reason=reason, cost_usd=None)
        log.warning(
            "Gemini planner fallback model=%s http_status=%s reason=%s detail=%s",
            route["attempted"],
            code,
            reason,
            detail,
        )

    if not model:
        return failed("invalid_model_name")
    if not key.isascii() or not key.isprintable() or any(c.isspace() for c in key):
        return failed("invalid_api_key_format")
    payload = {
        "systemInstruction": {
            "parts": [{"text": prompt + " Omit unspecified optional fields."}]
        },
        "contents": [{"role": "user", "parts": [{"text": text}]}],
        "tools": [
            {
                "functionDeclarations": [
                    {
                        "name": "plan_meal",
                        "description": "Extract meal constraints",
                        "parameters": schema_for(plan_type),
                    }
                ]
            }
        ],
        "toolConfig": {
            "functionCallingConfig": {
                "mode": "ANY",
                "allowedFunctionNames": ["plan_meal"],
            }
        },
    }
    try:
        response = await generate(client, key, model, payload, route)
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        metrics["retry_after"] = exc.response.headers.get("retry-after")
        return failed(
            api_reason(exc.response),
            exc.response.status_code,
            provider_detail(exc.response),
        )
    except httpx.TimeoutException as exc:
        return failed("timeout", detail=type(exc).__name__)
    except httpx.HTTPError as exc:
        return failed("transport_error", detail=type(exc).__name__)

    try:
        data = response.json()
    except ValueError:
        return failed("invalid_json", response.status_code)
    try:
        if data.get("promptFeedback", {}).get("blockReason"):
            return failed("prompt_blocked", response.status_code)
        candidate = data["candidates"][0]
        parts = candidate.get("content", {}).get("parts", [])
        calls = [part["functionCall"] for part in parts if "functionCall" in part]
        if len(calls) != 1 or calls[0].get("name") != "plan_meal":
            finish = candidate.get("finishReason")
            return failed(
                "missing_or_invalid_tool_call",
                response.status_code,
                finish
                if finish in ("SAFETY", "MAX_TOKENS", "MALFORMED_FUNCTION_CALL", "STOP")
                else None,
            )
        args = calls[0].get("args")
        if not isinstance(args, dict) or "action" not in args:
            return failed("missing_plan_arguments", response.status_code)
        plan = plan_type.model_validate(args, extra="forbid")
    except ValidationError as exc:
        error = exc.errors(include_input=False, include_url=False)[0]
        field = next(iter(error["loc"]), None)
        safe_field = field if field in plan_type.model_fields else "unknown"
        return failed(
            "invalid_plan", response.status_code, f"{safe_field}/{error['type']}"
        )
    except (KeyError, IndexError, TypeError, AttributeError):
        return failed("invalid_response_shape", response.status_code)

    metrics.update(mode="gemini", model=route["attempted"], cost_usd=None)
    if route["attempted"] != model:
        metrics.update(
            requested_model=model, model_switch_reason=route["switch_reason"]
        )
    usage = data.get("usageMetadata")
    if isinstance(usage, dict):
        usage_cost(usage, metrics)
        if route["attempted"] != model:
            # The configured unit prices describe the requested model only.
            metrics["cost_usd"] = None
    record(model, http_status=response.status_code, **route)
    return plan
