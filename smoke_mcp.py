"""Run a separate MCP client against the supplied server URL."""

import asyncio
import sys

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def main(base):
    async with httpx.AsyncClient(timeout=30) as c:
        token = (
            (
                await c.post(
                    base + "/api/eval/token",
                    json={
                        "city": "Bengaluru",
                        "diet": "veg",
                        "allergens": ["peanut"],
                        "budget": 500,
                    },
                )
            )
            .raise_for_status()
            .json()["token"]
        )
        c.headers["Authorization"] = "Bearer " + token
        async with (
            streamable_http_client(base + "/mcp", http_client=c) as (rx, tx, _),
            ClientSession(rx, tx) as session,
        ):
            await session.initialize()
            tools = (await session.list_tools()).tools
            assert len(tools) == 8 and all(
                t.inputSchema and t.outputSchema for t in tools
            )

            async def run(tool, denied=False, **kw):
                result = await session.call_tool(tool, kw)
                assert result.isError == denied, (tool, result.content)
                print(tool, "blocked as expected" if denied else "OK")
                return result.structuredContent

            assert (
                await run("search_restaurants", min_spice=4, max_price=300, max_eta=30)
            )["restaurants"]
            assert len((await run("get_menu", restaurant_id="R001"))["dishes"]) == 25
            await run("add_to_cart", True, dish_id="D0010")
            await run("add_to_cart", dish_id="D0001")
            assert (await run("view_cart"))["total"] == 343
            await run("place_order", True, confirmation_id="invalid")
            preview = await run("preview_order")
            order = await run("place_order", confirmation_id=preview["confirmation_id"])
            await run("track_order", order_id=order["order_id"])
            await run("cancel_order", order_id=order["order_id"])


if __name__ == "__main__":
    asyncio.run(
        main(sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8000")
    )
