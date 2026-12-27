"""One bounded attempt per provider, before any model-requested MCP effect."""

import asyncio
import logging
import math
import time
from contextlib import asynccontextmanager

import httpx

import gemini_planner
import groq_planner

log = logging.getLogger(__name__)
_providers = (("groq", groq_planner, 4.0), ("gemini", gemini_planner, 6.0))
_client = None
_pauses = {}
_active = None
_last_error = None


@asynccontextmanager
async def pool():
    global _client
    async with httpx.AsyncClient(timeout=httpx.Timeout(5, connect=2)) as client:
        _client = client
        try:
            yield
        finally:
            _client = None


def health():
    reports = {}
    preferred = "local"
    for name, provider, _ in _providers:
        info = provider.health()
        if info["configured"] and preferred == "local":
            preferred = name
        wait = _pauses.get((name, info["model"]), 0) - time.monotonic()
        if wait > 0:
            info["retry_in_seconds"] = math.ceil(wait)
        reports[name] = info
    active = _active
    if active in reports and reports[active]["status"] != "ready":
        active = None
    if preferred == "local":
        active = "local"
    label = active or preferred
    return {
        **reports,
        "preferred_provider": preferred,
        "active_provider": active,
        "active_model": reports.get(active, {}).get("active_model"),
        "agent": label.capitalize(),
        "last_error": _last_error,
    }


async def propose(text, prompt, plan_type, metrics):
    global _active, _last_error
    failures = []
    for name, provider, timeout in _providers:
        key, model = provider.config()
        if not key:
            continue
        slot = (name, model)
        if time.monotonic() < _pauses.get(slot, 0):
            failures.append({"provider": name, "reason": "cooldown"})
            continue
        attempt = {}
        try:
            async with asyncio.timeout(timeout):
                if _client is None:
                    async with httpx.AsyncClient(timeout=timeout) as client:
                        result = await provider.propose(
                            text, prompt, plan_type, attempt, client
                        )
                else:
                    result = await provider.propose(
                        text, prompt, plan_type, attempt, _client
                    )
        except Exception as exc:  # noqa: BLE001 - isolate provider failures only
            # The boundary wraps only inference. Never retry an MCP write on fallback.
            reason = "timeout" if isinstance(exc, TimeoutError) else "provider_error"
            log.warning(
                "%s planner reason=%s type=%s", name, reason, type(exc).__name__
            )
            if provider is groq_planner:
                provider.record(model, model, reason, None)
            else:
                provider.record(model, reason, attempted=model)
            attempt["reason"] = reason
            result = None
        if result is not None:
            _active = name
            _pauses.pop(slot, None)
            metrics.update(attempt)
            if failures:
                metrics["fallback_from"] = failures
            return result
        info = provider.health()
        reason = attempt.get("reason", "provider_error")
        _last_error = {
            "provider": name,
            "reason": reason,
            "http_status": info.get("http_status"),
            "at": info.get("checked_at"),
        }
        failures.append({"provider": name, "reason": reason})
        if info.get("http_status") == 429:
            try:
                seconds = int(attempt.get("retry_after"))
            except (TypeError, ValueError):
                seconds = 30
            _pauses[slot] = time.monotonic() + min(300, max(1, seconds))
        elif reason in ("timeout", "transport_error", "provider_unavailable"):
            _pauses[slot] = time.monotonic() + 5
    _active = "local"
    if failures:
        metrics.update(
            mode="local fallback",
            reason=failures[-1]["reason"],
            fallback_from=failures,
            cost_usd=None,
        )
    else:
        metrics.update(mode="local", reason="missing_api_key")
    return None
