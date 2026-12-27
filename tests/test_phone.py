"""Replay phone transcripts against chat and MCP with an isolated profile."""

from test_alternatives import guest

from evaluate import catalogue, turn


def test_dessert_session(client):
    c = guest(client, city="Bengaluru", diet="veg", allergens=["peanut"], budget=500)
    for text in (
        "show the desert menu",
        "in Bangalore does any dessert is available which I can order it",
        "any other desert is available",
        "what other things is there",
        "increase my budget 2000 and check if any desert is available under in this money",
        "show more",
    ):
        r, trace = turn(c, text)
        assert r["kind"] == "suggest" and r["items"], (text, r)
        assert "add_to_cart" not in trace
        for i in r["items"]:
            assert catalogue()[i["id"]][1]["cuisine"] == "Desserts"
            assert i["veg_type"] == "veg" and "peanut" not in i["allergens"]
        if "2000" in text:
            assert "₹2000" in r["text"]
    me = c.get("/api/me").json()
    assert me["profile"]["budget"] == 500 and not me["cart"]["items"]


def test_indian_foods(client):
    c = guest(client, city="Bengaluru", diet="veg")
    r, _ = turn(c, "spicy Indian foods")
    assert r["kind"] == "suggest" and r["items"]
    for i in r["items"]:
        assert "Indian" in catalogue()[i["id"]][1]["cuisine"]
        assert i["spice_level"] >= 4


def test_repeated_order_review(client):
    c = guest(client, city="Bengaluru", diet="veg")
    for text in ("Chhole bhature", "Pav Bhaji"):
        r, trace = turn(c, text)
        assert r["kind"] == "suggest" and "add_to_cart" not in trace
    r, _ = turn(c, "add Pav Bhaji to my card")
    assert r["kind"] == "preview"
    original = r["cart"]["items"]
    assert len(original) == 1 and original[0]["name"].startswith("Pav Bhaji")
    for text in (
        "place disorder",
        "place the order in my card",
        "proceed my order in the card Pav Bhaji and chole bhature",
    ):
        r, trace = turn(c, text)
        assert r["kind"] == "preview" and r["cart"]["items"] == original
        assert "add_to_cart" not in trace and "place_order" not in trace
    r, trace = turn(c, "place this order")
    assert r["kind"] == "placed" and trace == ["place_order"]
    assert r["order"]["items"] == original
    r, trace = turn(c, "place this order")
    assert "place_order" not in trace and "add_to_cart" not in trace


def test_menu_question_does_not_place_order(client):
    c = guest(client, city="Bengaluru", diet="veg")
    for text in ("show me the menu", "can I order dosa", "is pav bhaji available"):
        r, trace = turn(c, text)
        assert r["kind"] == "suggest" and r["items"]
        assert "add_to_cart" not in trace


def test_no_desserts_does_not_switch_category(client):
    c = guest(client, city="Mumbai", diet="veg")
    for text in ("show desert menu", "what other things are there", "show more"):
        r, trace = turn(c, text)
        assert r["kind"] == "blocked" and not r.get("items")
        assert "add_to_cart" not in trace
