"""Exercise the real app against simulated Supabase Auth HTTP responses."""

from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from main import app
from storage import User, engine, seed

URL = "https://example.supabase.co"
KEY = "sb_publishable_mock"


@pytest.fixture(scope="module")
def browser():
    # Only REST routes are needed. The MCP lifespan runs once in test_flow.
    seed()
    client = TestClient(app)
    yield client
    client.close()


@pytest.fixture
def auth(monkeypatch):
    email = f"{uuid4()}@example.com"
    body = {"email": email, "password": uuid4().hex}
    user = {
        "id": str(uuid4()),
        "email": email,
        "email_confirmed_at": "2026-01-01T00:00:00Z",
    }
    queue = []

    def post(url, *, headers, json, **options):
        endpoint, status, payload = queue.pop(0)
        assert url == f"{URL}/auth/v1/{endpoint}"
        assert headers == {"apikey": KEY}
        assert json == body  # No commerce data reaches Supabase.
        assert options["follow_redirects"] is False
        return httpx.Response(status, json=payload)

    monkeypatch.setenv("SUPABASE_URL", URL)
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", KEY)
    monkeypatch.setattr(httpx, "post", post)
    yield body, user, queue
    assert not queue


def bearer(token):
    return {"Authorization": "Bearer " + token}


def test_auth_confirmation_profile_and_logout(browser, auth):
    body, user, queue = auth
    guest = bearer(browser.post("/api/eval/token", json={}).json()["token"])
    queue.append(("signup", 200, {"id": user["id"], "email": user["email"]}))
    assert browser.post("/api/signup", json=body).json() == {
        "confirmation_required": True
    }
    with Session(engine) as db:
        assert not db.scalar(select(User).filter_by(email=user["email"]))
    verified = (
        "token?grant_type=password",
        200,
        {"user": user, "access_token": "opaque"},
    )
    queue.extend([verified, verified])
    login = browser.post(
        "/api/login", json={**body, "profile": {"city": "Pune"}}
    ).json()
    assert set(login) == {"token"} and login["token"] != "opaque"
    session = bearer(login["token"])
    profile = browser.get("/api/me", headers=session).json()
    assert profile["auth_provider"] == "supabase"
    assert profile["email"] == user["email"]
    with Session(engine) as db:
        saved = db.scalar(select(User).filter_by(email=user["email"]))
        assert saved.password is None and saved.id.endswith(user["id"])
    assert browser.post("/api/logout", headers=session).is_success
    assert browser.get("/api/me", headers=session).status_code == 401
    again = bearer(browser.post("/api/login", json=body).json()["token"])
    assert browser.get("/api/me", headers=again).json()["profile"]["city"] == "Pune"
    assert browser.get("/api/me", headers=guest).json()["email"] is None


def test_no_link_by_email(browser, auth):
    body, user, queue = auth
    queue.append(("signup", 200, {"user": user, "access_token": "opaque"}))
    assert "token" in browser.post("/api/signup", json=body).json()
    changed = dict(user, id=str(uuid4()))
    queue.append(
        ("token?grant_type=password", 200, {"user": changed, "access_token": "opaque"})
    )
    assert browser.post("/api/login", json=body).status_code == 400


def test_bad_credentials_and_missing_configuration(browser, auth, monkeypatch):
    body, user, queue = auth
    for status, data, expected in [
        (400, {"code": "email_not_confirmed"}, 400),
        (429, {}, 429),
        (500, {}, 503),
        (200, {"user": user}, 503),
        (
            200,
            {"access_token": "opaque", "user": dict(user, email_confirmed_at=None)},
            400,
        ),
    ]:
        queue.append(("token?grant_type=password", status, data))
        result = browser.post("/api/login", json=body)
        assert result.status_code == expected
        assert "token" not in result.json()
    monkeypatch.delenv("SUPABASE_PUBLISHABLE_KEY")
    assert browser.post("/api/signup", json=body).status_code == 503
    assert browser.post("/api/eval/token", json={}).is_success
