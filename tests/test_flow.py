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


def test_order_history_tolerates_older_snapshots(c):
    call(c, "add_to_cart", dish_id="D0001")
    order = call(
        c, "place_order", confirmation_id=call(c, "preview_order")["confirmation_id"]
    )
    oid = order["order_id"]
    with Session(engine) as s, s.begin():
        row = s.get(Order, oid)
        row.summary = {**row.summary, "legacy_flag": True, "status": "STALE"}
    tracked = call(c, "track_order", order_id=oid)
    assert tracked == order
    assert c.get("/api/me").json()["orders"] == [tracked]
    with Session(engine) as s:
        assert s.get(Order, oid).summary["legacy_flag"] is True


def test_status(c):
    call(c, "add_to_cart", dish_id="D0001")
    oid = call(
        c, "place_order", confirmation_id=call(c, "preview_order")["confirmation_id"]
    )["order_id"]
    assert call(c, "track_order", order_id=oid)["status"] == "PLACED"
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
