"""Isolated DB, API, tool contract and dialogue regressions."""

import time
import uuid
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from evaluate import turn
from storage import Login, Order, User, digest, engine, read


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


def test_public_health_reports_config_without_spending_quota(client, monkeypatch):
    import gemini_planner

    monkeypatch.setattr(gemini_planner, "_last_check", {})
    monkeypatch.setenv("GEMINI_API_KEY", "example-test-credential")
    monkeypatch.setenv("GEMINI_MODEL", " models/gemini-2.5-flash ")
    for path in ("/health", "/api/health"):
        response = client.get(path, headers={"Authorization": ""})
        assert response.status_code == 200
        assert response.json()["gemini"] == {
            "configured": True,
            "model": "gemini-2.5-flash",
            "status": "untested",
            "available_flash_models": None,
            "active_model": None,
            "cooldown_models": [],
            "preferred_replacement": "gemini-3.6-flash",
        }
        assert "example-test-credential" not in response.text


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
    profile = {
        "name": "Test Customer",
        "city": "Bengaluru",
        "address": "12 Test Lane",
        "lat": 12.94,
        "lng": 77.62,
    }
    assert c.post("/api/signup", json=cred).status_code == 422
    for field in ("name", "address"):
        assert (
            c.post(
                "/api/signup", json={**cred, "profile": {**profile, field: "  "}}
            ).status_code
            == 422
        )
    t = c.post("/api/signup", json={**cred, "profile": profile}).json()["token"]
    c.headers["Authorization"] = "Bearer " + t
    assert c.get("/api/me").json()["email"] == cred["email"]
    call(c, "logout")
    assert c.get("/api/me").status_code == 401
    logged = c.post("/api/login", json=cred)
    assert logged.status_code == 200
    c.headers["Authorization"] = "Bearer " + logged.json()["token"]
    saved = c.get("/api/me").json()["profile"]
    assert all(saved[k] == v for k, v in profile.items())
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

    async def fake(*args, **kwargs):
        import httpx

        return httpx.Response(
            200,
            request=httpx.Request("POST", "https://provider.test"),
            json={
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
        )

    monkeypatch.setattr(agent.httpx.AsyncClient, "post", fake)
    metrics = {}
    proposal = asyncio.run(agent.plan("find dosa", metrics))
    assert proposal.action == "find" and metrics["mode"] == "local fallback"


def test_quantity_followups_without_planner(c, monkeypatch):
    import agent

    async def unexpected(*args, **kwargs):
        raise AssertionError("Quantity edits should never call Gemini")

    monkeypatch.setattr(agent, "plan", unexpected)
    call(c, "add_to_cart", dish_id="D0001", quantity=3)
    first, trace = turn(c, "make it twice the order")
    assert first["cart"]["items"][0]["quantity"] == 6
    assert trace == ["view_cart", "add_to_cart", "preview_order"]
    assert first["metrics"]["mode"] == "rules"
    second, trace = turn(c, "2")
    assert second["cart"]["items"][0]["quantity"] == 2
    assert second["kind"] == "preview"
    assert first["cart"]["confirmation_id"] != second["cart"]["confirmation_id"]
    assert (
        c.post(
            "/api/place_order",
            json={"confirmation_id": first["cart"]["confirmation_id"]},
        ).status_code
        == 400
    )
    assert not c.get("/api/me").json()["orders"]
    assert turn(c, "0")[0]["kind"] == "clarify"
    assert turn(c, "100")[0]["kind"] == "clarify"
    assert call(c, "view_cart")["items"][0]["quantity"] == 2


def test_active_cart_item_and_reset(c):
    assert turn(c, "2")[0]["kind"] == "clarify"
    call(c, "add_to_cart", dish_id="D0001")
    another = next(
        item["id"]
        for restaurant in call(c, "search_restaurants")["restaurants"]
        for item in restaurant["dishes"]
        if item["id"] != "D0001"
    )
    call(c, "add_to_cart", dish_id=another)
    assert "How many" in turn(c, "change quantity")[0]["text"]
    reply, _ = turn(c, "2")
    assert {i["id"]: i["quantity"] for i in reply["cart"]["items"]} == {
        "D0001": 1,
        another: 2,
    }
    c.post("/api/reset")
    assert turn(c, "2")[0]["kind"] == "clarify"
    assert turn(c, "add D0001")[0]["kind"] == "preview"
    reply, _ = turn(c, "double it")
    assert {i["id"]: i["quantity"] for i in reply["cart"]["items"]} == {
        "D0001": 4,
        another: 2,
    }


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
    assert c.post("/api/payments/qr/confirm", json={"order_id": oid}).status_code == 400
    assert c.post("/api/stripe/checkout", json=body).status_code == 400


def test_signed_stripe_events(c, monkeypatch):
    import hashlib
    import hmac
    import json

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
    assert c.post("/api/payments/qr/confirm", json={"order_id": oid}).status_code == 400


def test_menu_photos_cover_catalogue():
    import json

    mapped = json.loads(Path("web/src/dishes.json").read_text())
    assert len(set(mapped)) == 46
    assert mapped == sorted({d["name"].split(" (")[0] for d in read("dishes")})


def test_chat_recovers_from_gemini_quota_error(c, monkeypatch, caplog):
    import httpx

    import gemini_planner

    monkeypatch.setattr(gemini_planner, "_last_check", {})
    monkeypatch.setenv("GEMINI_API_KEY", "private-test-credential")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    responses = [
        (429, {"error": {"status": "RESOURCE_EXHAUSTED", "message": "quota"}}),
        (
            200,
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "functionCall": {
                                        "name": "plan_meal",
                                        "args": {"action": "find", "query": "dosa"},
                                    }
                                }
                            ]
                        }
                    }
                ]
            },
        ),
    ]
    original = httpx.AsyncClient.post

    async def fake(client, url, **kwargs):
        if not str(url).startswith("https://generativelanguage.googleapis.com/"):
            return await original(client, url, **kwargs)
        code, body = responses.pop(0)
        return httpx.Response(code, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", fake)
    failed, _ = turn(c, "find dosa")
    assert failed["metrics"]["reason"] == "quota_or_rate_limit"
    assert c.get("/health").json()["gemini"]["http_status"] == 429
    assert "RESOURCE_EXHAUSTED" in caplog.text
    assert "private-test-credential" not in caplog.text
    import llm

    paused, _ = turn(c, "find dosa")
    assert paused["metrics"]["reason"] == "cooldown"
    assert len(responses) == 1
    llm._pauses.clear()
    recovered, trace = turn(c, "find dosa")
    assert "search_restaurants" in trace and recovered["metrics"]["mode"] == "gemini"
    assert c.get("/api/health").json()["gemini"]["status"] == "ready"


def test_delivery_pin_affects_distance_preview_and_tracking(c):
    import math

    from commerce import distance_km

    profile = c.get("/api/me").json()["profile"]
    old = call(c, "add_to_cart", dish_id="D0001")["items"][0]
    before = call(c, "preview_order")
    pin = {**profile, "lat": 13.08, "lng": 77.58, "address": "12 Test Lane"}
    assert c.put("/api/profile", json={**pin, "lng": None}).status_code == 422
    assert c.put("/api/profile", json={**pin, "lat": 91}).status_code == 422
    updated = c.put("/api/profile", json=pin).json()["cart"]["items"][0]
    assert updated["distance_km"] != old["distance_km"] and updated["eta"] != old["eta"]
    assert (
        abs(updated["eta"] - updated["prep_minutes"] - 3 * updated["distance_km"])
        < 1.02
    )
    assert math.isclose(
        distance_km({"lat": 0, "lng": 1}, {"lat": 0, "lng": 0}), 111.195, abs_tol=0.01
    )
    assert (
        c.post(
            "/api/place_order", json={"confirmation_id": before["confirmation_id"]}
        ).status_code
        == 400
    )
    approved = call(c, "preview_order")
    order = call(c, "place_order", confirmation_id=approved["confirmation_id"])
    assert c.put("/api/profile", json=profile).status_code == 200
    tracked = call(c, "track_order", order_id=order["order_id"])
    assert tracked["items"][0]["distance_km"] == updated["distance_km"]
    assert tracked["address"] == "12 Test Lane, Bengaluru"
    assert "lat" not in tracked["items"][0]


def test_stripe_origin_and_configuration(c, monkeypatch):
    import payments

    oid = confirmed_order(c)
    for key in (
        "PUBLIC_BASE_URL",
        "RENDER_EXTERNAL_URL",
        "RENDER_EXTERNAL_HOSTNAME",
        "STRIPE_SECRET_KEY",
    ):
        monkeypatch.delenv(key, raising=False)

    def missing(reason):
        response = c.post("/api/stripe/checkout", json={"order_id": oid})
        assert response.status_code == 503 and reason in response.json()["detail"]
        assert not c.get("/api/me").json()["stripe"]["enabled"]

    missing("STRIPE_SECRET_KEY")
    monkeypatch.setenv("STRIPE_SECRET_KEY", " rk_test_example ")
    assert payments.settings() == ("rk_test_example", "http://127.0.0.1:8000")
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "example.onrender.com")
    assert payments.settings()[1] == "https://example.onrender.com"
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://test.onrender.com/")
    monkeypatch.setenv("PUBLIC_BASE_URL", " ")
    assert payments.settings()[1] == "https://test.onrender.com"
    monkeypatch.setenv("PUBLIC_BASE_URL", " https://example.com/// ")
    assert payments.settings()[1] == "https://example.com"
    for url in (
        "http://example.com",
        "https://example.com/extra",
        "https://a@b",
        "https://[invalid",
        "https://example.com:port",
        "https://test?foo=test",
        "https://example.com#test",
    ):
        monkeypatch.setenv("PUBLIC_BASE_URL", url)
        missing("PUBLIC_BASE_URL")


@pytest.mark.parametrize("kind", ["input", "auth", "restricted", "network"])
def test_stripe_error_preserves_reason_and_redacts_secrets(
    c, monkeypatch, caplog, kind
):
    from types import SimpleNamespace

    import stripe

    import payments

    key = "rk_test_" + "fixture"
    monkeypatch.setenv("STRIPE_SECRET_KEY", key)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://demo.example/")
    oid = confirmed_order(c)
    reasons = {
        "input": (
            stripe.InvalidRequestError(
                "Unsupported currency", "currency", code="currency_invalid"
            ),
            "Unsupported currency",
        ),
        "auth": (
            stripe.AuthenticationError(
                "Invalid API Key provided: sk_test_abcdef******AA"
            ),
            "Invalid API Key",
        ),
        "restricted": (
            stripe.PermissionError("Permission denied for " + key + " on acct_1234"),
            "Permission denied",
        ),
        "network": (
            stripe.APIConnectionError(
                "TLS certificate verification failed (Network error: internal host)"
            ),
            "certificate verification failed",
        ),
    }
    exc, reason = reasons[kind]

    def fail(params, options):
        assert params["allowed_payment_method_types"] == ["card"]
        assert "payment_method_types" not in params
        assert (
            params["success_url"]
            == "https://demo.example/?checkout={CHECKOUT_SESSION_ID}"
        )
        assert params["cancel_url"] == "https://demo.example/?checkout=cancel"
        raise exc

    monkeypatch.setattr(payments, "client", lambda: SimpleNamespace(create=fail))
    response = c.post("/api/stripe/checkout", json={"order_id": oid})
    assert response.status_code == 502
    for text in (response.json()["detail"], caplog.text):
        assert reason in text and type(exc).__name__ in text
        assert all(
            v not in text for v in (key, "acct_1234", "sk_test_abcdef", "internal host")
        )
    assert call(c, "payments/qr/confirm", order_id=oid)["method"] == "qr_demo"


def test_qr_isolation_cancellation_and_replay(c):
    other = token(c)
    path = "/api/payments/qr/confirm"
    oid = confirmed_order(c)
    body = {"order_id": oid, "amount": 1}
    assert c.post(path, json=body, headers=other).status_code == 400
    assert not call(c, "track_order", order_id=oid)["qr_demo_paid"]
    for _ in range(2):
        assert c.post(path, json=body).json() == {
            "method": "qr_demo",
            "order_id": oid,
            "amount": 343,
        }
    assert call(c, "track_order", order_id=oid)["qr_demo_paid"]
    me = c.get("/api/me").json()
    assert me["orders"][0]["qr_demo_paid"] and not me["stripe"]["paid"]
    assert c.post("/api/stripe/checkout", json=body).status_code == 400
    cancelled = confirmed_order(c)
    call(c, "cancel_order", order_id=cancelled)
    assert c.post(path, json={"order_id": cancelled}).status_code == 400


def test_qr_switch_closes_abandoned_stripe_checkout(c, monkeypatch):
    from types import SimpleNamespace

    import payments

    oid = confirmed_order(c)
    session = SimpleNamespace(
        id="cs_test_" + oid,
        livemode=False,
        client_reference_id=oid,
        currency="inr",
        mode="payment",
        amount_total=34300,
        status="open",
        payment_status="unpaid",
        url="https://checkout.stripe.com/c/pay/fake",
    )

    def expire(sid):
        assert sid == session.id
        session.status = "expired"
        return session

    gateway = SimpleNamespace(
        create=lambda params, options: session,
        retrieve=lambda sid: session,
        expire=expire,
    )
    monkeypatch.setattr(payments, "client", lambda: gateway)
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_example")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://demo.example/")
    call(c, "stripe/checkout", order_id=oid)
    assert call(c, "payments/qr/confirm", order_id=oid)["method"] == "qr_demo"
    assert session.status == "expired"
    assert not c.get("/api/me").json()["stripe"]["paid"]


def assert_grounded_options(reply, *, diet="veg", allergen=None, budget=500):
    items = reply.get("items") or []
    assert 3 <= len(items) <= 4
    for item in items:
        if diet in ("veg", "jain"):
            assert item["veg_type"] == "veg"
        if diet == "jain":
            assert item["jain_friendly"]
        if allergen:
            assert allergen not in item["allergens"]
        if budget is not None:
            assert item["price"] <= budget
        assert item["name"] in reply["text"]
        assert item["restaurant"] in reply["text"]
        assert f"₹{item['price']}" in reply["text"]
        assert f"{item['eta']} min" in reply["text"]
    assert "What would you like to eat" not in reply["text"]


@pytest.mark.parametrize(
    "prompt",
    [
        "for dinner what should I eat",
        "recommend something good",
        "what other options can you show",
    ],
)
def test_open_ended_and_meal_recommendations(c, prompt):
    c.headers.update(token(c, city="Bengaluru", diet="veg", allergens=["peanut"], budget=450))
    reply, trace = turn(c, prompt)
    assert reply["kind"] == "suggest"
    assert "search_restaurants" in trace
    assert_grounded_options(reply, diet="veg", allergen="peanut", budget=450)
    assert not call(c, "view_cart")["items"]
    assert turn(c, "something nice")[0]["kind"] == "clarify"


@pytest.mark.parametrize(
    ("prompt", "missing_word"),
    [
        ("can I have a pasta", "pasta"),
        ("maggi noodles", "maggi"),
        ("poha", "poha"),
    ],
)
def test_unavailable_dishes_suggest_closest_alternatives(c, prompt, missing_word):
    c.headers.update(token(c, city="Bengaluru", diet="veg", allergens=["peanut"], budget=500))
    reply, trace = turn(c, prompt)
    assert reply["kind"] == "blocked"
    assert "search_restaurants" in trace
    assert missing_word in reply["text"].lower()
    assert "isn’t available" in reply["text"].lower() or "couldn’t find" in reply["text"].lower()
    assert_grounded_options(reply, diet="veg", allergen="peanut", budget=500)
    assert not call(c, "view_cart")["items"]


def test_noodles_and_other_options_followup(c):
    c.headers.update(token(c, city="Bengaluru", diet="veg", budget=500))
    first, trace1 = turn(c, "noodles")
    assert first["kind"] == "suggest" and "search_restaurants" in trace1
    assert any("noodles" in item["name"].lower() for item in first["items"])
    followup, trace2 = turn(c, "what other options can you show")
    assert followup["kind"] == "suggest" and "search_restaurants" in trace2
    assert_grounded_options(followup, diet="veg", budget=500)
    assert all("noodles" not in item["name"].lower() for item in followup["items"])

    c.headers.update(token(c, city="Hyderabad", diet="veg", budget=500))
    missing, _ = turn(c, "noodles")
    assert missing["kind"] == "blocked"
    assert "noodles" in missing["text"].lower()
    assert_grounded_options(missing, diet="veg", budget=500)
    more, trace3 = turn(c, "what other options can you show")
    assert more["kind"] == "suggest" and "search_restaurants" in trace3
    assert_grounded_options(more, diet="veg", budget=500)
    assert not call(c, "view_cart")["items"]


def test_dinner_prefers_main_courses_over_desserts_and_snacks(c):
    import agent

    c.headers.update(token(c, city="Bengaluru", diet="veg", allergens=[], budget=500))
    reply, trace = turn(c, "what can I eat for dinner")
    assert reply["kind"] == "suggest" and "search_restaurants" in trace
    assert_grounded_options(reply, diet="veg", budget=500)
    assert all(agent.main_course_tier(item) == 0 for item in reply["items"])
    assert not call(c, "view_cart")["items"]
