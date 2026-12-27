"""Budget and eligibility regressions through the same chat and MCP routes."""

import pytest

from evaluate import catalogue, matches_request, turn


def guest(client, **profile):
    token = client.post("/api/eval/token", json=profile).json()["token"]
    client.headers["Authorization"] = "Bearer " + token
    return client


@pytest.mark.parametrize(
    ("city", "budget", "prompt", "cap"),
    [
        ("Hyderabad", 500, "a dessert under 150", 150),
        ("Bengaluru", 500, "show pasta under ₹50", 50),
        ("Bengaluru", 40, "recommend a meal", 40),
        ("Bengaluru", 40, "find pasta under 500", 40),
    ],
)
def test_no_affordable_alternatives(client, city, budget, prompt, cap):
    c = guest(client, city=city, budget=budget, diet="veg", allergens=["tree_nut"])
    for text in (prompt, "other options", "what else"):
        reply, tools = turn(c, text)
        assert "search_restaurants" in tools and "add_to_cart" not in tools
        assert reply["kind"] == "blocked" and not reply.get("items")
        assert f"₹{cap}" in reply["text"] and city in reply["text"]
    assert not c.get("/api/me").json()["cart"]["items"]


def test_alternatives_keep_profile_and_request_constraints(client):
    c = guest(client, city="Mumbai", diet="nonveg", budget=190, allergens=["tree_nut"])
    for text in (
        "find vegetarian pasta under 150 without dairy",
        "yes",
        "show other options",
    ):
        reply, trace = turn(c, text)
        assert reply.get("items") and "add_to_cart" not in trace
        for item in reply["items"]:
            dish, venue = catalogue()[item["id"]]
            assert venue["city"] == "Mumbai"
            assert dish["price"] <= 150 and dish["veg_type"] == "veg"
            assert not {"tree_nut", "dairy"}.intersection(dish["allergens"])


def test_fallback_accounts_for_cart_and_quantity(client):
    c = guest(client, city="Bengaluru", budget=500)
    assert c.post("/api/add_to_cart", json={"dish_id": "D0001"}).json()["total"] == 343
    for text in ("order 2 pasta under 400", "other options"):
        reply, _ = turn(c, text)
        assert reply["kind"] == "blocked" and not reply.get("items")
    assert c.get("/api/me").json()["cart"]["total"] == 343


def test_unrelated_alternatives_do_not_satisfy_evaluation(client):
    c = guest(client, city="Mumbai", diet="veg", allergens=["tree_nut"])
    text = "a dessert under 150"
    reply, _ = turn(c, text)
    assert reply["kind"] == "blocked" and reply["items"]
    assert not matches_request(text, reply["kind"], reply["items"])
    assert not matches_request(text, "suggest", reply["items"])
    assert not matches_request("find lunch", "blocked", reply["items"])
    c = guest(client, city="Bengaluru", diet="veg", allergens=["tree_nut"])
    reply, _ = turn(c, text)
    assert matches_request(text, reply["kind"], reply["items"])
