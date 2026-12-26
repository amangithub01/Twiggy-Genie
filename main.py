"""Single-origin web, JSON API, event streams and authenticated MCP transport."""

import asyncio
import inspect
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, create_model
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

import agent
import gemini_planner
import payments
from commerce import (
    TOOLS,
    edit,
    history,
    mcp,
    principal,
    search_restaurants,
    summarize,
    user,
)
from storage import (
    CITIES,
    ROOT,
    Login,
    Profile,
    RuleError,
    User,
    account,
    digest,
    engine,
    identify,
    issue,
    key,
    seed,
)

transport = mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(app):
    seed()
    status = gemini_planner.health()
    logging.getLogger("uvicorn.error").info(
        "Gemini planner configuration model=%s status=%s reason=%s",
        status["model"],
        status["status"],
        status.get("reason"),
    )
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie", lifespan=lifespan)
app.include_router(payments.router)
hosts = ["127.0.0.1", "localhost", "testserver"] + [
    s.strip() for s in os.getenv("ALLOWED_HOSTS", "").split(",") if s.strip()
]
if render_host := os.getenv("RENDER_EXTERNAL_HOSTNAME"):
    hosts.append(render_host)
origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
if any(
    "*" in origin or not origin.startswith(("https://", "http://"))
    for origin in origins
):
    raise RuntimeError("ALLOWED_ORIGINS requires exact HTTP or HTTPS origins")

public = {
    "/api/stripe/webhook",
    "/api/eval/token",
    "/api/signup",
    "/api/login",
    "/api/health",
}


class Identity:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        req = Request(scope)
        origin = req.headers.get("origin")
        if (
            origin
            and urlsplit(origin).netloc != req.headers.get("host")
            and origin not in origins
        ):
            return await JSONResponse({"detail": "Origin not allowed"}, 403)(
                scope, receive, send
            )
        if path in public or not path.startswith(("/mcp", "/api/")):
            return await self.app(scope, receive, send)
        scheme, _, token = req.headers.get("authorization", "").partition(" ")
        uid = (
            await asyncio.to_thread(identify, token)
            if scheme.lower() == "bearer"
            else None
        )
        if not uid:
            return await JSONResponse(
                {"detail": "Please sign in again."},
                401,
                headers={"WWW-Authenticate": "Bearer"},
            )(scope, receive, send)
        ctx = principal.set(uid)
        req.state.token = token
        try:
            await self.app(scope, receive, send)
        finally:
            principal.reset(ctx)


app.add_middleware(Identity)
# Handle browser preflights before bearer authentication, including streaming calls.
if origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
app.router.routes.extend(transport.routes)


@app.exception_handler(RuleError)
async def invalid(req, e):
    return JSONResponse({"detail": str(e)}, 400)


@app.exception_handler(StaleDataError)
@app.exception_handler(IntegrityError)
async def conflict(req, e):
    return JSONResponse({"detail": "Data changed. Refresh and try again."}, 409)


class Credentials(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    password: str = Field(min_length=8, max_length=128)
    profile: Profile = Field(default_factory=Profile)


class SignupProfile(Profile):
    # Guest/evaluation defaults must not silently become a new account's identity.
    name: str = Field(min_length=1, max_length=60)
    address: str = Field(min_length=1, max_length=250)
    city: str


class Signup(Credentials):
    profile: SignupProfile


@app.get("/health")
@app.get("/api/health")
def health():
    status = gemini_planner.health()
    # Liveness checks must never spend quota or restart a healthy local controller.
    return {
        "ok": True,
        "agent": "Local" if status["status"] in {"disabled", "error"} else "Gemini",
        "gemini": status,
    }


@app.post("/api/eval/token")
def tester(profile: Profile):
    with Session(engine) as s, s.begin():
        u = User(profile=profile.model_dump())
        s.add(u)
        return issue(s, u)


@app.post("/api/signup")
def signup(c: Signup):
    return account(c.email, c.password, True, c.profile)


@app.post("/api/login")
def login(c: Credentials):
    return account(c.email, c.password, False, c.profile)


@app.post("/api/logout")
def logout(request: Request):
    with Session(engine) as s, s.begin():
        s.delete(s.get(Login, digest(request.state.token)))
    return {"ok": True}


@app.get("/api/me")
def me():
    with Session(engine) as s:
        u = s.get(User, principal.get())
        current = {
            "profile": u.profile,
            "city_centres": CITIES,
            "email": u.email,
            "cart": summarize(s, u).model_dump(),
            "agent": health()["agent"],
            "stripe": payments.info(s),
        }
    return dict(**current, orders=history())


@app.put("/api/profile")
def update(profile: Profile, request: Request):
    with Session(engine) as s, s.begin():
        u = user(s)
        if u.profile["city"] != profile.city and u.cart:
            raise RuleError("Clear your cart before changing cities.")
        u.profile = profile.model_dump()
        u.preview = None
        u.group = None
        summarize(s, u)
        s.get(Login, digest(request.state.token)).context = {}
    return me()


def register(fn):
    sig = inspect.signature(fn)
    body = create_model(
        fn.__name__ + "Request",
        **{
            n: (
                p.annotation,
                ... if p.default is inspect.Parameter.empty else p.default,
            )
            for n, p in sig.parameters.items()
        },
    )

    def execute(args: body, request: Request):
        result = fn(**args.model_dump())
        if fn.__name__ == "add_to_cart":
            state = agent.context(request.state.token)
            agent.remember_edit(state, args.dish_id, args.mode)
            agent.context(request.state.token, state)
        return result

    app.add_api_route(
        "/api/" + fn.__name__,
        execute,
        methods=["POST"],
        response_model=sig.return_annotation,
        name=fn.__name__,
    )


for fn in TOOLS:
    register(fn)


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=600)


def event(data):
    return "data: " + json.dumps(data, ensure_ascii=False) + "\n\n"


@app.post("/api/chat")
async def chat(req: Request, msg: Message):
    token = req.state.token
    profile = (await asyncio.to_thread(me))["profile"]

    async def generate():
        queue = asyncio.Queue()

        async def work():
            try:
                result = await agent.respond(app, token, profile, msg.text, queue.put)
                words = result["text"].split()
                for i in range(0, len(words), 3):
                    await queue.put({"delta": " ".join(words[i : i + 3]) + " "})
                    await asyncio.sleep(0.012)
                await queue.put({"result": result})
            except Exception:
                logging.getLogger(__name__).exception("Conversation failed")
                await queue.put(
                    {
                        "error": "Unable to complete this request. Check your cart and orders before retrying."
                    }
                )
            finally:
                await queue.put(None)

        task = asyncio.create_task(work())
        try:
            while (data := await queue.get()) is not None:
                yield event(data)
        finally:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/reset")
def reset(req: Request):
    agent.context(req.state.token, {})
    return {"ok": True}


@app.get("/api/events")
async def updates(req: Request):
    async def stream():
        last = None
        for i in range(150):
            if i % 10 == 0 and not await asyncio.to_thread(identify, req.state.token):
                return
            current = await asyncio.to_thread(me)
            if current != last:
                yield event(current)
            elif i % 6 == 0:
                yield ": alive\n\n"
            last = current
            await asyncio.sleep(2)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/group")
def share():
    with Session(engine) as s, s.begin():
        u = user(s)
        link = key()
        u.group = digest(link)
        u.group_until = time.time() + 3600
        return {"link": link}


@app.delete("/api/group")
def stop():
    with Session(engine) as s, s.begin():
        user(s).group = None
    return {"ok": True}


class Contribution(BaseModel):
    link: str
    dish_id: str


@app.post("/api/contribute")
def contribute(args: Contribution):
    with Session(engine) as s, s.begin():
        guest = user(s)
        host = s.scalar(
            select(User).filter_by(group=digest(args.link)).with_for_update()
        )
        if not host or host.group_until < time.time():
            raise RuleError("Group link expired.")
        if host.id == guest.id:
            raise RuleError("Share this link with a friend.")
        if host.profile["city"] != guest.profile["city"]:
            raise RuleError("Choose the same city as your group.")
        # Both profiles must allow the dish. Guests never receive host order details.
        from commerce import Dish, can_eat

        d = s.get(Dish, args.dish_id)
        if not d or not can_eat(
            d.info, guest.profile["diet"], guest.profile["allergens"]
        ):
            raise RuleError("Dish unavailable.")
        edit(s, host, d.id, 1, "add")
        return {"ok": True}


@app.get("/api/picks")
async def picks(weather: bool = False):
    p = (await asyncio.to_thread(me))["profile"]
    hour = datetime.now(ZoneInfo("Asia/Kolkata")).hour
    label, term = (
        ("Breakfast", "idli")
        if 5 <= hour < 11
        else ("Lunch", "thali")
        if 11 <= hour < 16
        else ("Evening snacks", "chaat")
        if 16 <= hour < 19
        else ("Dinner", "biryani")
    )
    if weather:
        lat, lng = CITIES[p["city"]]
        try:
            async with httpx.AsyncClient(timeout=4) as c:
                r = await c.get(
                    "https://api.open-meteo.com/v1/forecast",
                    params={
                        "latitude": lat,
                        "longitude": lng,
                        "current": "temperature_2m,precipitation",
                    },
                )
                sky = r.json()["current"]
                label = f"{sky['temperature_2m']}°C in {p['city']}"
                term = (
                    "dosa"
                    if sky["precipitation"]
                    else "salad"
                    if sky["temperature_2m"] >= 30
                    else "biryani"
                )
        except (httpx.HTTPError, ValueError, KeyError):
            label += " · weather unavailable"
    found = await asyncio.to_thread(
        search_restaurants, query=term, dish_only=True, max_price=p["budget"]
    )
    if not found.restaurants:
        label += " · alternatives"
        for alternate in ("dosa", "rice", "paneer", "idli", ""):
            found = await asyncio.to_thread(
                search_restaurants,
                query=alternate,
                dish_only=True,
                max_price=p["budget"],
            )
            if found.restaurants:
                break
    if not found.restaurants:
        label += " · no dishes within your budget"
    return {"label": label, "items": [r.dishes[0] for r in found.restaurants[:3]]}


if (ROOT / "web/dist").exists():
    app.mount("/", StaticFiles(directory=ROOT / "web/dist", html=True))
