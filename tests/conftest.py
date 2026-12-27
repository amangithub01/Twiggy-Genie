"""Keep tests isolated from hosted databases and external services."""

import os
import tempfile
from pathlib import Path

import pytest

_test_dir = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_test_dir.name) / "test.db")
for name in (
    "RENDER_EXTERNAL_HOSTNAME",
    "GEMINI_API_KEY",
    "GROQ_API_KEY",
    "STRIPE_SECRET_KEY",
    "STRIPE_WEBHOOK_SECRET",
):
    os.environ[name] = ""


@pytest.fixture(autouse=True)
def isolate_planners(monkeypatch):
    import gemini_planner
    import groq_planner
    import llm

    monkeypatch.setattr(llm, "_pauses", {})
    monkeypatch.setattr(llm, "_last_error", None)
    monkeypatch.setattr(llm, "_active", None)
    monkeypatch.setattr(groq_planner, "_last_check", {})
    monkeypatch.setattr(groq_planner, "_replacement_until", 0)
    monkeypatch.setattr(gemini_planner, "_last_check", {})


@pytest.fixture(scope="session")
def client():
    # FastMCP's StreamableHTTP session manager can only be started once.
    from fastapi.testclient import TestClient

    from main import app

    with TestClient(app) as browser:
        yield browser
