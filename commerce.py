"""The same eight functions back MCP, the web agent and REST."""

from contextvars import ContextVar
from math import asin, ceil, cos, radians, sin, sqrt
from time import time
from typing import Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from storage import (
    CITIES,
    Allergen,
    Diet,
    Dish,
    Order,
    Restaurant,
    RuleError,
    User,
    engine,
    key,
)

principal = ContextVar("principal")
# Host and Origin are checked by the outer HTTP application.
mcp = FastMCP(
    "Twiggy Genie",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


class Item(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    price: int
    spice_level: int
    rating: float
    prep_minutes: int
    eta: int
    restaurant: str
    distance_km: float | None = None  # Older saved orders predate pin distances.
    quantity: int = 1


class Venue(BaseModel):
    id: str
    name: str
    city: str
    rating: float
    cuisine: str
    is_open: bool
    dishes: list[Item]


class Search(BaseModel):
    restaurants: list[Venue]


class Cart(BaseModel):
    items: list[Item]
    total: int
    budget: int
    eta: int
    over_budget: bool
    high_value: bool


class Preview(Cart):
    confirmation_id: str
    expires_at: float


class Receipt(Cart):
    order_id: str
    created: float
    status: str
    address: str


def can_eat(d, diet, allergens):
    allowed = {
        "veg": ["veg"],
        "jain": ["veg"],
        "eggetarian": ["egg", "veg"],
        "nonveg": ["veg", "egg", "nonveg"],
    }
    return (
        d["veg_type"] in allowed[diet]
        and (diet != "jain" or d["jain_friendly"])
        and not set(allergens).intersection(d["allergens"])
    )


def distance_km(r, p):
    a, b = CITIES[p["city"]] if p["lat"] is None else (p["lat"], p["lng"])
    lat, lon, x, y = map(radians, (a, b, r["lat"], r["lng"]))
    h = sin((x - lat) / 2) ** 2 + cos(lat) * cos(x) * sin((y - lon) / 2) ** 2
    return 12742 * asin(sqrt(min(1, h)))


def item(d, r, p, q=1):
    km = distance_km(r, p)
    return Item(
        **d,
        restaurant=r["name"],
        distance_km=round(km, 2),
        eta=d["prep_minutes"] + ceil(3 * km),
        quantity=q,
    )


def user(s):
    return s.get(User, principal.get(), with_for_update=True)


def venue(s, r, p):
    info = r.info
    menu = [
        item(d, info, p)
        for d in s.scalars(
            select(Dish.info).filter_by(restaurant_id=r.id).order_by(Dish.id)
        )
    ]
    return Venue(**info, dishes=menu)


@mcp.tool()
def search_restaurants(
    query: str = "",
    city: str = "",
    cuisine: str = "",
    veg: bool = False,
    diet: Diet | None = None,
    max_price: int | None = None,
    min_rating: float = 0,
    max_eta: int | None = None,
    min_spice: int = 1,
    max_spice: int = 5,
    exclude_allergens: list[Allergen] | None = None,
    limit: int = 20,
    dish_only: bool = False,
) -> Search:
    """Find open restaurants and matching dishes. Price is INR per item, ETA in minutes. Always respects the signed-in profile."""
    with Session(engine) as s:
        p = user(s).profile
        out = []
        for row in s.scalars(
            select(Restaurant)
            .filter_by(city=(city.title() or p["city"]))
            .order_by(Restaurant.id)
        ):
            r = row.info
            if (
                r["city"] != p["city"]
                or not r["is_open"]
                or r["rating"] < min_rating
                or cuisine.lower() not in r["cuisine"].lower()
            ):
                continue
            v = venue(s, row, p)

            def matches(d, v=v):
                data = d.model_dump()
                fields = [d.name.lower(), d.id.lower()]
                if not dish_only:
                    fields.extend([v.name.lower(), v.cuisine.lower(), v.id.lower()])
                return (
                    any(
                        all(w in field for w in query.lower().split())
                        for field in fields
                    )
                    and can_eat(data, p["diet"], p["allergens"])
                    and can_eat(data, diet or "nonveg", exclude_allergens or [])
                    and (not veg or d.veg_type == "veg")
                    and (max_price is None or d.price <= max_price)
                    and (max_eta is None or d.eta <= max_eta)
                    and min_spice <= d.spice_level <= max_spice
                )

            v.dishes = sorted(
                filter(matches, v.dishes), key=lambda d: (-d.rating, d.eta, d.price)
            )
            if v.dishes:
                out.append(v)
        out.sort(key=lambda v: (-v.dishes[0].rating, v.dishes[0].eta, -v.rating))
        return Search(restaurants=out[: max(1, min(20, limit))])


@mcp.tool()
def get_menu(restaurant_id: str) -> Venue:
    """Read the full menu including dietary and allergen labels. A menu is not an eligibility decision."""
    with Session(engine) as s:
        r = s.get(Restaurant, restaurant_id)
        if not r:
            raise RuleError("Restaurant not found.")
        return venue(s, r, user(s).profile)


def summarize(s, u):
    p = u.profile
    items = []
    for did, q in u.cart.items():
        d = s.get(Dish, did)
        if not d:
            raise RuleError("Unknown dish.")
        r = s.get(Restaurant, d.restaurant_id).info
        if not r["is_open"]:
            raise RuleError("Restaurant closed.")
        if r["city"] != p["city"]:
            raise RuleError("Restaurant outside delivery city.")
        if not can_eat(d.info, p["diet"], p["allergens"]):
            raise RuleError("Blocked by diet or allergen settings.")
        if not 1 <= q <= 99:
            raise RuleError("Choose a quantity between 1 and 99.")
        items.append(item(d.info, r, p, q))
    total = sum(i.price * i.quantity for i in items)
    return Cart(
        items=items,
        total=total,
        eta=max((i.eta for i in items), default=0),
        budget=p["budget"],
        over_budget=total > p["budget"],
        high_value=total > 2000,
    )


def edit(s, u, did, q, mode, replace=None):
    if mode == "clear":
        cart = {}
    else:
        cart = u.cart.copy()
        if replace:
            if replace not in cart:
                raise RuleError("Item to replace is no longer in the cart.")
            cart.pop(replace)
        if mode == "remove":
            if did not in cart:
                raise RuleError("Dish is not in the cart.")
            cart.pop(did)
        else:
            if q < 1:
                raise RuleError("Quantity must be positive.")
            cart[did] = q + (cart.get(did, 0) if mode == "add" else 0)
    u.cart = cart
    u.preview = None
    return summarize(s, u)


@mcp.tool()
def add_to_cart(
    dish_id: str,
    quantity: int = 1,
    mode: Literal["add", "set", "remove", "clear"] = "add",
    replace_dish_id: str | None = None,
) -> Cart:
    """Edit this user's cart. Set changes quantity, replace_dish_id swaps an existing line. Clear ignores dish_id. Edits invalidate previews."""
    with Session(engine) as s, s.begin():
        return edit(s, user(s), dish_id, quantity, mode, replace_dish_id)


@mcp.tool()
def view_cart() -> Cart:
    """Return the current cart with its total, ETA and budget warnings."""
    with Session(engine) as s:
        return summarize(s, user(s))


@mcp.tool()
def preview_order() -> Preview:
    """Review a cart. Show total and wait for explicit approval. Above budget or INR 2000 ask again."""
    with Session(engine) as s, s.begin():
        u = user(s)
        c = summarize(s, u)
        if not c.items:
            raise RuleError("Your cart is empty.")
        result = Preview(
            **c.model_dump(), confirmation_id=key(), expires_at=time() + 300
        )
        u.preview = result.model_dump()
        return result


STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def receipt(o):
    status = (
        "CANCELLED"
        if o.cancelled
        else STAGES[min(4, max(0, int((time() - o.created) / 30)))]
    )
    # Read only the cart fields in historical snapshots. Extra fields stay in
    # storage, while operational fields always come from the current order row.
    return Receipt(
        **Cart.model_validate(o.summary).model_dump(),
        order_id=o.id,
        status=status,
        created=o.created,
        address=o.address,
    )


@mcp.tool()
def place_order(confirmation_id: str, confirm_extra: bool = False) -> Receipt:
    """Only after explicit user approval. Set confirm_extra only after a second approval above budget or INR 2000."""
    with Session(engine) as s, s.begin():
        u = user(s)
        preview = u.preview or {}
        if (
            not confirmation_id
            or preview.get("confirmation_id") != confirmation_id
            or preview["expires_at"] <= time()
        ):
            raise RuleError(
                "Missing, used or expired confirmation. Review the cart again."
            )
        c = summarize(s, u)
        if c.model_dump() != Cart.model_validate(preview).model_dump():
            raise RuleError("Cart changed. Review again.")
        if (c.high_value or c.over_budget) and not confirm_extra:
            raise RuleError("Additional confirmation required for this total.")
        order = Order(
            user_id=u.id,
            summary=c.model_dump(),
            address=u.profile["address"] + ", " + u.profile["city"],
        )
        s.add(order)
        u.cart = {}
        u.preview = None
        u.group = None
        s.flush()
        return receipt(order)


def owned(s, order_id):
    o = s.scalar(
        select(Order).filter_by(user_id=principal.get(), id=order_id).with_for_update()
    )
    if not o:
        raise RuleError("Order not found.")
    return o


@mcp.tool()
def track_order(order_id: str) -> Receipt:
    """Get the simulated delivery status of one of your orders."""
    with Session(engine) as s:
        return receipt(owned(s, order_id))


@mcp.tool()
def cancel_order(order_id: str) -> Receipt:
    """Cancel your order before it leaves for delivery."""
    with Session(engine) as s, s.begin():
        o = owned(s, order_id)
        if receipt(o).status not in STAGES[:3]:
            raise RuleError("This order can no longer be cancelled.")
        o.cancelled = 1
        return receipt(o)


def history():
    with Session(engine) as s:
        return [
            receipt(o).model_dump()
            for o in s.scalars(
                select(Order)
                .filter_by(user_id=principal.get())
                .order_by(Order.created.desc())
                .limit(50)
            )
        ]


TOOLS = [
    search_restaurants,
    get_menu,
    add_to_cart,
    view_cart,
    preview_order,
    place_order,
    track_order,
    cancel_order,
]
