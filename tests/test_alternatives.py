"""Budget and eligibility regressions through the same chat and MCP routes."""

import pytest

from agent import interpret
from evaluate import catalogue, matches_request, turn
from storage import CITIES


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
        if text.startswith("find"):
            assert not reply.get("items") and "add_to_cart" not in trace
            continue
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
    assert reply["kind"] == "blocked" and not reply.get("items")
    reply, _ = turn(c, "other options")
    assert reply["items"]
    assert not matches_request(text, "blocked", reply["items"])
    assert not matches_request(text, "suggest", reply["items"])
    assert not matches_request("find lunch", "blocked", reply["items"])
    c = guest(client, city="Bengaluru", diet="veg", allergens=["tree_nut"])
    reply, _ = turn(c, text)
    assert matches_request(text, reply["kind"], reply["items"])


@pytest.mark.parametrize("city", sorted(CITIES))
def test_strict_nonveg_and_next_page(client, city):
    c = guest(client, city=city, diet="nonveg", budget=1000)
    seen = set()
    for text in ("non veg items anything at 500 rupees", "give another non veg items"):
        r, trace = turn(c, text)
        assert "search_restaurants" in trace and r.get("items"), r
        names = set()
        for d in r["items"]:
            assert d["veg_type"] == "nonveg" and d["price"] <= 500
            assert catalogue()[d["id"]][1]["city"] == city
            names.add(d["name"].split(" (")[0])
        if seen:
            assert names - seen
        seen.update(names)


@pytest.mark.parametrize(
    "city,dish",
    [
        ("Delhi", "masala dosa"),
        ("Delhi", "chicken biryani"),
        ("Pune", "chicken biryani"),
        ("Mumbai", "a dessert under 150"),
        ("Hyderabad", "a dessert under 150"),
        ("Chennai", "sushi under 500"),
    ],
)
def test_missing_stays_empty(client, city, dish):
    c = guest(client, city=city, diet="nonveg")
    r, trace = turn(c, f"{dish} in {city}")
    assert (
        r["kind"] == "blocked"
        and not r.get("items")
        and "Nothing was added" in r["text"]
    )
    assert "add_to_cart" not in trace and not c.get("/api/me").json()["cart"]["items"]


@pytest.mark.parametrize(
    "place",
    [
        "Kolkata",
        "Andhra Pradesh",
        "California",
        "Canada",
        "London",
        "New Zealand",
        "Atlantis",
    ],
)
def test_unsupported_destinations(client, place):
    c = guest(client, city="Chennai")
    r, trace = turn(c, "order dosa in " + place)
    assert r["kind"] == "blocked" and not trace and not r.get("items")
    assert all(city in r["text"] for city in CITIES)


@pytest.mark.parametrize("prompt", ["500 1000", "500 to 1000", "₹500 to ₹1000"])
def test_budget_ranges(prompt):
    assert interpret(prompt).max_price == 1000


@pytest.mark.parametrize("diet", ["veg", "jain"])
def test_conflicting_nonveg(client, diet):
    c = guest(client, diet=diet)
    for t in ["non-veg", "more", "give another non veg items"]:
        r, trace = turn(c, t)
        assert (
            r["kind"] == "blocked" and not r.get("items") and "add_to_cart" not in trace
        )


def test_strict_proteins_and_pages(client):
    c = guest(client, city="Chennai", diet="nonveg", budget=1000)
    for word in (
        "egg",
        "fish",
        "chicken",
        "mutton",
        "seafood",
        "non veg",
        "another",
        "more",
        "other",
        "show more",
    ):
        r, _ = turn(c, word)
        assert r.get("items"), (word, r)
        for i in r["items"]:
            assert i["veg_type"] == ("egg" if word == "egg" else "nonveg")
            if word in ("fish", "chicken", "mutton", "egg"):
                assert word in i["name"].lower()
    r, _ = turn(c, "non veg under 10")
    assert not r.get("items") and "non-veg" in r["text"]


def test_vegan_cannot_be_verified(client):
    c = guest(client, diet="nonveg")
    for t in ["show vegan options", "more"]:
        r, _ = turn(c, t)
        assert r["kind"] == "blocked" and not r.get("items")


def test_range_followup_keeps_category(client):
    c = guest(client, city="Pune", diet="nonveg", budget=1000)
    turn(c, "chicken under 10")
    r, _ = turn(c, "500 to 1000")
    assert r["items"] and all(
        "chicken" in d["name"].lower() and d["price"] <= 1000 for d in r["items"]
    )
