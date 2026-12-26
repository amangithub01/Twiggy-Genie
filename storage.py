"""Relational storage and authenticated identities. Prices are whole INR in this dataset."""

import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from typing import Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import (
    JSON,
    Column,
    Float,
    ForeignKey,
    Integer,
    String,
    create_engine,
    insert,
    select,
)
from sqlalchemy.orm import Session, declarative_base

import supabase_auth

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
url = os.getenv("DATABASE_URL") or "sqlite:///" + str(ROOT / "twiggy.db")
engine = create_engine(
    url.replace("postgresql://", "postgresql+psycopg://"), pool_pre_ping=True
)
Base = declarative_base()


def key():
    return secrets.token_urlsafe(24)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def uid():
    return Column(String, primary_key=True, default=key)


def owner():
    return Column(String, ForeignKey("users.id"), nullable=False, index=True)


class User(Base):
    __tablename__ = "users"
    id = uid()
    email = Column(String, unique=True)
    password = Column(String)
    profile = Column(JSON, nullable=False)
    cart = Column(JSON, default=dict)
    revision = Column(Integer, default=1, nullable=False)
    __mapper_args__ = {"version_id_col": revision}  # noqa: RUF012
    preview = Column(JSON, nullable=True)
    group = Column(String, unique=True)
    group_until = Column(Float, default=0)


class Login(Base):
    __tablename__ = "logins"
    id = uid()
    user_id = owner()
    expires = Column(Float)
    context = Column(JSON, default=dict)


class Restaurant(Base):
    __tablename__ = "restaurants"
    id = uid()
    city = Column(String, index=True)
    info = Column(JSON)


class Dish(Base):
    __tablename__ = "dishes"
    id = uid()
    restaurant_id = Column(String, ForeignKey("restaurants.id"), index=True)
    info = Column(JSON)


class Order(Base):
    __tablename__ = "orders"
    id = uid()
    user_id = owner()
    created = Column(Float, default=time.time)
    summary = Column(JSON)
    cancelled = Column(Integer, default=0)
    address = Column(String)


CITIES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.076, 72.8777),
    "Delhi": (28.6139, 77.209),
    "Hyderabad": (17.385, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}
Diet = Literal["veg", "eggetarian", "nonveg", "jain"]
Allergen = Literal["dairy", "egg", "peanut", "tree_nut", "soy", "gluten", "shellfish"]


class Profile(BaseModel):
    name: str = Field(default="Guest", max_length=60)
    address: str = Field(default="City centre", max_length=250)
    city: str = "Bengaluru"
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    diet: Diet = "veg"
    allergens: list[Allergen] = Field(default_factory=list, max_length=10)
    budget: int = Field(default=500, gt=0, le=1000000)

    @field_validator("city")
    @classmethod
    def valid_city(cls, v):
        v = v.strip().title()
        if v not in CITIES:
            raise ValueError("Choose a supported city.")
        return v

    @model_validator(mode="after")
    def coords(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Provide both coordinates.")
        return self


class RuleError(ValueError):
    pass


def read(name):
    return json.loads((ROOT / "data" / f"{name}.json").read_text())


def seed():
    Base.metadata.create_all(engine)
    with Session(engine) as s, s.begin():
        if s.scalar(select(Restaurant.id).limit(1)):
            return
        restaurants, dishes = read("restaurants"), read("dishes")
        ids = {r["id"] for r in restaurants}
        if (
            len(ids) != 120
            or len({d["id"] for d in dishes}) != 3000
            or any(d["restaurant_id"] not in ids for d in dishes)
        ):
            raise RuntimeError("Invalid catalog")
        s.execute(
            insert(Restaurant),
            [{"id": r["id"], "city": r["city"], "info": r} for r in restaurants],
        )
        s.execute(
            insert(Dish),
            [
                {"id": d["id"], "restaurant_id": d["restaurant_id"], "info": d}
                for d in dishes
            ],
        )


hasher = PasswordHasher()


def issue(s, u):
    s.flush()
    token = key()
    s.add(Login(id=digest(token), user_id=u.id, expires=time.time() + 86400))
    return {"token": token}


def external_account(email, password, signup, profile):
    subject = supabase_auth.authenticate(email, password, signup)
    if subject is None:
        return {"confirmation_required": True}

    # Never use an email match to inherit someone else's cart or order history.
    uid = "sb:" + digest(supabase_auth.project()) + ":" + subject
    with Session(engine) as s, s.begin():
        u = s.get(User, uid)
        if s.scalar(select(User.id).where(User.email == email, User.id != uid)):
            raise RuleError(
                "A different account already uses this email. Contact support."
            )
        if u is None:
            u = User(id=uid, email=email, profile=profile.model_dump())
            s.add(u)
        elif u.email != email:
            u.email = email
        return issue(s, u)


def account(email, password, signup, profile):
    email = email.strip().lower()
    if supabase_auth.enabled():
        return external_account(email, password, signup, profile)
    with Session(engine) as s, s.begin():
        u = s.scalar(select(User).filter_by(email=email))
        if signup:
            if u:
                raise RuleError("Email already registered.")
            u = User(
                email=email,
                password=hasher.hash(password),
                profile=profile.model_dump(),
            )
            s.add(u)
        else:
            try:
                if not u or not u.password or not hasher.verify(u.password, password):
                    raise RuleError("Invalid email or password.")
            except VerificationError:
                raise RuleError("Invalid email or password.")
        return issue(s, u)


def identify(token):
    with Session(engine) as s:
        identity = s.execute(
            select(User.id, User.email)
            .join(Login, Login.user_id == User.id)
            .where(Login.id == digest(token), Login.expires > time.time())
        ).first()
        if not identity:
            return None
        user_id, email = identity
        if email is None:  # Guest and evaluator sessions are independent.
            return user_id
        if supabase_auth.enabled():
            if user_id.startswith("sb:" + digest(supabase_auth.project()) + ":"):
                return user_id
        elif not user_id.startswith("sb:"):
            return user_id
        return None
