"""Test Twiggy's public contract with the official Streamable HTTP client."""

import argparse
import asyncio
from contextlib import asynccontextmanager

import httpx
from jsonschema import Draft202012Validator
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

PROFILE = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}
TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


@asynccontextmanager
async def guest(base):
    async with httpx.AsyncClient(timeout=60) as c:
        data = (
            (await c.post(base + "/api/eval/token", json=PROFILE))
            .raise_for_status()
            .json()
        )
        assert (
            set(data) == {"token"} and isinstance(data["token"], str) and data["token"]
        )
        c.headers["Authorization"] = "Bearer " + data["token"]
        try:
            me = (await c.get(base + "/api/me")).raise_for_status().json()
            assert PROFILE.items() <= me["profile"].items()
            assert not me["cart"]["items"] and not me["orders"]
            yield c
        finally:
            await c.post(base + "/api/logout", json={})


@asynccontextmanager
async def connect(base, client):
    async with (
        streamable_http_client(base + "/mcp", http_client=client) as (rx, tx, _),
        ClientSession(rx, tx) as session,
    ):
        await session.initialize()
        tools = (await session.list_tools()).tools
        assert len(tools) == len(TOOLS) and {t.name for t in tools} == TOOLS
        for tool in tools:
            for schema in (tool.inputSchema, tool.outputSchema):
                assert schema and schema["type"] == "object" and "properties" in schema
                Draft202012Validator.check_schema(schema)
        schemas = {t.name: t for t in tools}
        assert "confirmation_id" in schemas["place_order"].inputSchema["required"]
        print("All 8 MCP names and input/output schemas verified")

        async def run(name, denied=False, **args):
            result = await session.call_tool(name, args)
            assert result.isError == denied, name
            print(name, "blocked as expected" if denied else "OK")
            if denied:
                return result.content[0].text
            Draft202012Validator(schemas[name].outputSchema).validate(
                result.structuredContent
            )
            return result.structuredContent

        yield run


async def main(base, expiry):
    async with guest(base) as c, guest(base) as other:
        assert c.headers["Authorization"] != other.headers["Authorization"]
        async with connect(base, c) as run:
            assert (
                await run("search_restaurants", min_spice=4, max_price=300, max_eta=30)
            )["restaurants"]
            assert len((await run("get_menu", restaurant_id="R001"))["dishes"]) == 25
            await run("add_to_cart", True, dish_id="D0010")
            await run("add_to_cart", dish_id="D0001")
            assert (await run("view_cart"))["total"] == 343
            assert not (await other.get(base + "/api/me")).json()["cart"]["items"]
            print("Two fresh users with isolated carts")
            preview = await run("preview_order")
            await run("place_order", True)
            await run("place_order", True, confirmation_id="")
            await run("place_order", True, confirmation_id="invalid")
            if not expiry:
                order = await run(
                    "place_order", confirmation_id=preview["confirmation_id"]
                )
                await run("track_order", order_id=order["order_id"])
                await run("cancel_order", order_id=order["order_id"])
                return
        print("Waiting out the server's five-minute approval window")
        await asyncio.sleep(302)
        async with connect(base, c) as run:
            reason = await run(
                "place_order", True, confirmation_id=preview["confirmation_id"]
            )
            assert "expired confirmation" in reason
            me = (await c.get(base + "/api/me")).raise_for_status().json()
            assert not me["orders"] and me["cart"]["total"] == 343
            print("Expired preview rejected with the cart unchanged")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", default="http://localhost:8000")
    parser.add_argument(
        "--expiry",
        action="store_true",
        help="Wait five minutes and test expiry instead of placing a simulated order",
    )
    args = parser.parse_args()
    asyncio.run(main(args.url.rstrip("/"), args.expiry))
