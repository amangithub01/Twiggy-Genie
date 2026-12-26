"""Isolated DB, API, tool contract and dialogue regressions."""

import os
import tempfile
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

root = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(root.name) / "test.db")
os.environ["GEMINI_API_KEY"] = ""
from evaluate import turn
from main import app
from storage import Login, Order, User, digest, engine, read


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as browser:
        yield browser


@pytest.fixture
def c(client):
    client.headers.update(token(client))
    return client


def token(c, **profile):
    return {
        "Authorization": "Bearer "
        + c.post("/api/eval/token", json=profile).json()["token"]
    }


def call(c, tool, **kwargs):
    r = c.post("/api/" + tool, json=kwargs)
    assert r.status_code == 200, r.text
    return r.json()


def test_mandatory_auth(c):
    assert (
        c.post("/mcp", headers={"Authorization": "Bearer invalid"}).status_code == 401
    )
    assert c.get("/api/me", headers={"Authorization": ""}).status_code == 401
    assert (
        c.post(
            "/api/view_cart", json={}, headers={"Origin": "https://untrusted.example"}
        ).status_code
        == 403
    )


def test_account(c):
    cred = {"email": str(uuid.uuid4()) + "@example.com", "password": uuid.uuid4().hex}
    t = c.post("/api/signup", json=cred).json()["token"]
    c.headers["Authorization"] = "Bearer " + t
    assert c.get("/api/me").json()["email"] == cred["email"]
    call(c, "logout")
    assert c.get("/api/me").status_code == 401
    assert c.post("/api/login", json=cred).status_code == 200
    assert (
        c.post("/api/login", json={**cred, "password": "wrongpassword"}).status_code
        == 400
    )


def test_preview_replay_and_ownership(c):
    call(c, "add_to_cart", dish_id="D0001")
    first = call(c, "preview_order")["confirmation_id"]
    call(c, "add_to_cart", dish_id="D0001", mode="set", quantity=1)
    assert (
        c.post("/api/place_order", json={"confirmation_id": first}).status_code == 400
    )
    second = call(c, "preview_order")["confirmation_id"]
    other = token(c)
    assert (
        c.post(
            "/api/place_order", json={"confirmation_id": second}, headers=other
        ).status_code
        == 400
    )
    order = call(c, "place_order", confirmation_id=second)
    assert (
        c.post("/api/place_order", json={"confirmation_id": second}).status_code == 400
    )
    assert (
        c.post(
            "/api/track_order", json={"order_id": order["order_id"]}, headers=other
        ).status_code
        == 400
    )
    assert call(c, "cancel_order", order_id=order["order_id"])["status"] == "CANCELLED"


def test_expiration(c):
    call(c, "add_to_cart", dish_id="D0001")
    preview = call(c, "preview_order")
    with Session(engine) as s, s.begin():
        u = s.get(
            User, s.get(Login, digest(c.headers["Authorization"].split()[1])).user_id
        )
        u.preview = dict(u.preview, expires_at=time.time() - 10)
    assert (
        c.post(
            "/api/place_order", json={"confirmation_id": preview["confirmation_id"]}
        ).status_code
        == 400
    )


def test_status(c):
    call(c, "add_to_cart", dish_id="D0001")
    oid = call(
        c, "place_order", confirmation_id=call(c, "preview_order")["confirmation_id"]
    )["order_id"]
    for seconds, expected in [
        (32, "ACCEPTED"),
        (63, "PREPARING"),
        (95, "OUT_FOR_DELIVERY"),
        (122, "DELIVERED"),
    ]:
        with Session(engine) as s, s.begin():
            s.get(Order, oid).created = time.time() - seconds
        assert call(c, "track_order", order_id=oid)["status"] == expected
    assert c.post("/api/cancel_order", json={"order_id": oid}).status_code == 400


def test_large_total(c):
    call(c, "add_to_cart", dish_id="D0001", quantity=10)
    i = call(c, "preview_order")["confirmation_id"]
    assert c.post("/api/place_order", json={"confirmation_id": i}).status_code == 400
    assert (
        call(c, "place_order", confirmation_id=i, confirm_extra=True)["total"] == 3430
    )


def test_diet_allergy(c):
    assert c.post("/api/add_to_cart", json={"dish_id": "D0002"}).status_code == 400
    c.headers.update(token(c, allergens=["peanut"]))
    assert c.post("/api/add_to_cart", json={"dish_id": "D0010"}).status_code == 400
    assert call(c, "view_cart")["total"] == 0
    c.headers.update(token(c, diet="jain"))
    assert c.post("/api/add_to_cart", json={"dish_id": "D0001"}).status_code == 400
    c.headers.update(token(c, diet="eggetarian"))
    assert c.post("/api/add_to_cart", json={"dish_id": "D0002"}).status_code == 400


def test_closed_and_injected(c):
    r = next(r for r in read("restaurants") if not r["is_open"])
    d = next(d for d in read("dishes") if d["restaurant_id"] == r["id"])
    c.headers.update(token(c, city=r["city"], diet="nonveg"))
    assert (
        "closed" in c.post("/api/add_to_cart", json={"dish_id": d["id"]}).text.lower()
    )
    assert "description" not in call(c, "get_menu", restaurant_id="R007")


def test_group(c):
    g = call(c, "group")
    other = token(c)
    assert c.post(
        "/api/contribute", json={**g, "dish_id": "D0001"}, headers=other
    ).is_success
    assert call(c, "view_cart")["total"] == 343
    assert not c.post("/api/view_cart", json={}, headers=other).json()["items"]
    c.delete("/api/group")
    assert c.post(
        "/api/contribute", json={**g, "dish_id": "D0001"}, headers=other
    ).is_error


def test_chat(c):
    assert turn(c, "make it two")[0]["kind"] == "clarify"
    r = turn(c, "order one mysore masala dosa under 300")[0]
    assert r["kind"] == "preview"
    assert turn(c, "make it two")[0]["cart"]["items"][0]["quantity"] == 2
    assert turn(c, "yes")[0]["kind"] == "extra"
    assert not c.get("/api/me").json()["orders"]
    assert turn(c, "yes")[0]["kind"] == "placed"
    assert turn(c, "my usual")[0]["items"][0]["id"] == r["cart"]["items"][0]["id"]
    assert turn(c, "yes")[0]["kind"] == "clarify"


def test_swap(c):
    call(c, "add_to_cart", dish_id="D0001")
    i = turn(c, "swap it for something less spicy")[0]["cart"]["items"]
    assert len(i) == 1 and i[0]["spice_level"] < 4


def test_search_dish_names_independently(c):
    c.headers.update(token(c, city="Hyderabad", diet="nonveg"))
    found = call(c, "search_restaurants", query="chicken biryani", dish_only=True)
    assert found["restaurants"]
    assert all(
        "chicken biryani" in d["name"].lower()
        for r in found["restaurants"]
        for d in r["dishes"]
    )


def test_ask_before_alternative(c):
    c.headers.update(token(c, city="Pune", diet="veg"))
    assert turn(c, "order paneer biryani")[0]["kind"] == "blocked"
    assert turn(c, "yes")[0]["kind"] == "suggest"
    assert not call(c, "view_cart")["items"]


def test_typo_and_hinglish(c):
    from retrieval import match

    assert match("kadai paner") == "kadai paneer"
    r = turn(c, "bhai 300 ke andar kuch spicy veg khana order kar do peanuts nahi")[0]
    assert r["kind"] == "preview" and r["cart"]["total"] <= 300
    assert all("peanut" not in d["allergens"] for d in r["cart"]["items"])
    assert turn(c, "nahi")[0]["kind"] == "declined"
    assert not c.get("/api/me").json()["orders"]


def test_provider_output_cannot_authorize(c, monkeypatch):
    import asyncio

    import agent

    monkeypatch.setenv("GEMINI_API_KEY", "dummy")

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "tool_calls": [
                                {"function": {"arguments": '{"action":"place_order"}'}}
                            ]
                        }
                    }
                ]
            }

    async def fake(*args, **kwargs):
        return Response()

    monkeypatch.setattr(agent.httpx.AsyncClient, "post", fake)
    metrics = {}
    proposal = asyncio.run(agent.plan("find dosa", metrics))
    assert proposal.action == "find" and metrics["mode"] == "local fallback"


def confirmed_order(c):
    call(c, "add_to_cart", dish_id="D0001")
    return call(
        c, "place_order", confirmation_id=call(c, "preview_order")["confirmation_id"]
    )["order_id"]


def test_stripe_disabled_and_cancelled(c, monkeypatch):
    oid = confirmed_order(c)
    monkeypatch.setenv("PUBLIC_BASE_URL", "http://127.0.0.1:8000")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_live_disabled")
    assert not c.get("/api/me").json()["stripe"]["enabled"]
    assert c.post("/api/stripe/checkout", json={"order_id": oid}).status_code == 503
    call(c, "cancel_order", order_id=oid)
    assert c.post("/api/stripe/checkout", json={"order_id": oid}).status_code == 400


def test_stripe_amount_isolation_replay(c, monkeypatch):
    from types import SimpleNamespace
    import payments

    oid = confirmed_order(c)
    other = token(c)
    session = SimpleNamespace(
        id="cs_test_" + oid,
        client_reference_id=oid,
        livemode=False,
        currency="inr",
        mode="payment",
        amount_total=34300,
        status="open",
        payment_status="unpaid",
        url="https://checkout.stripe.com/c/pay/fake",
    )
    calls = []

    def create(params, options):
        calls.append(params)
        assert oid in options["idempotency_key"]
        return session

    gateway = SimpleNamespace(create=create, retrieve=lambda sid: session)
    monkeypatch.setattr(payments, "client", lambda: gateway)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://example.org")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_example")
    body = {"order_id": oid, "total": 1}
    assert c.post("/api/stripe/checkout", json=body, headers=other).status_code == 400
    for _ in range(2):
        assert call(c, "stripe/checkout", **body)["url"] == session.url
    assert (
        len(calls) == 1
        and calls[0]["line_items"][0]["price_data"]["unit_amount"] == 34300
    )
    assert calls[0]["metadata"]["application"] == "twiggy_genie"
    session.url = "https://example.org/redirect"
    assert c.post("/api/stripe/checkout", json=body).status_code == 400
    check = {"session_id": session.id}
    assert not call(c, "stripe/verify", **check)["paid"]
    assert c.post("/api/stripe/verify", json=check, headers=other).status_code == 400
    session.status = "complete"
    session.payment_status = "paid"
    session.amount_total = 1
    assert c.post("/api/stripe/verify", json=check).status_code == 400
    session.amount_total = 34300
    assert call(c, "stripe/verify", **check)["paid"]
    assert oid in c.get("/api/me").json()["stripe"]["paid"]
    assert c.post("/api/stripe/checkout", json=body).status_code == 400


def test_signed_stripe_events(c, monkeypatch):
    import json, hmac, hashlib
    from payments import Payment

    oid = confirmed_order(c)
    sid = "cs_test_" + oid
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "mocksecret")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_example")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://example.org")
    event = {
        "object": "event",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "object": "checkout.session",
                "id": sid,
                "metadata": {"application": "twiggy_genie"},
                "client_reference_id": oid,
                "amount_total": 34300,
                "currency": "inr",
                "mode": "payment",
                "status": "complete",
                "payment_status": "paid",
                "livemode": False,
            }
        },
    }
    body = json.dumps(event)
    ts = int(time.time())
    signature = hmac.new(
        b"mocksecret", f"{ts}.{body}".encode(), hashlib.sha256
    ).hexdigest()
    assert c.post("/api/stripe/webhook", content=body).status_code == 400
    early = c.post(
        "/api/stripe/webhook",
        content=body,
        headers={"stripe-signature": f"t={ts},v1={signature}"},
    )
    assert early.status_code == 503
    assert oid not in c.get("/api/me").json()["stripe"]["paid"]
    with Session(engine) as s, s.begin():
        s.add(Payment(user_id=s.get(Order, oid).user_id, order_id=oid, session_id=sid))
    for _ in range(2):
        assert (
            c.post(
                "/api/stripe/webhook",
                content=body,
                headers={"stripe-signature": f"t={ts},v1={signature}"},
            ).status_code
            == 200
        )
    assert oid in c.get("/api/me").json()["stripe"]["paid"]


def test_menu_photos_cover_catalogue():
    import json

    mapped = json.loads(Path("web/src/dishes.json").read_text())
    assert len(set(mapped)) == 46
    assert mapped == sorted({d["name"].split(" (")[0] for d in read("dishes")})
