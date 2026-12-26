"""Optional Stripe test payments against confirmed simulated orders."""

import os
from urllib.parse import urlsplit

import stripe
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import Boolean, Column, ForeignKey, String, select
from sqlalchemy.orm import Session

from commerce import owned, principal
from storage import Base, RuleError, engine

router = APIRouter(prefix="/api/stripe")


class Payment(Base):
    __tablename__ = "test_payments"
    order_id = Column(String, ForeignKey("orders.id"), primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    session_id = Column(String, unique=True, nullable=False)
    paid = Column(Boolean, default=False, nullable=False)


def settings():
    secret = os.getenv("STRIPE_SECRET_KEY", "")
    base = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
    parsed = urlsplit(base)
    allowed = parsed.scheme == "https" or (
        parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1")
    )
    if (
        not secret.startswith("sk_test_")
        or not allowed
        or not parsed.hostname
        or parsed.username
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        return None
    return secret, base


def info(db):
    paid = db.scalars(
        select(Payment.order_id).filter_by(user_id=principal.get(), paid=True)
    )
    return {"enabled": bool(settings()), "paid": list(paid)}


def client():
    config = settings()
    if not config:
        raise HTTPException(
            503, "Stripe test mode needs a test secret and public base URL."
        )
    return stripe.StripeClient(config[0], max_network_retries=1).v1.checkout.sessions


def checkout_link(session):
    if (
        session.livemode is not False
        or not session.url
        or not session.url.startswith("https://checkout.stripe.com/")
    ):
        raise RuleError("Unexpected payment destination.")
    return {"url": session.url}


def verify(db, payment, session):
    from storage import Order

    order = db.get(Order, payment.order_id)
    if (
        session.id != payment.session_id
        or session.livemode is not False
        or session.client_reference_id != order.id
        or session.currency != "inr"
        or session.amount_total != order.summary["total"] * 100
        or session.mode != "payment"
    ):
        raise RuleError("Stripe verification failed.")
    if session.payment_status == "paid" and session.status == "complete":
        payment.paid = True
    return {"paid": payment.paid, "order_id": order.id}


class Checkout(BaseModel):
    order_id: str


@router.post("/checkout")
def checkout(body: Checkout):
    with Session(engine) as db, db.begin():
        order = owned(db, body.order_id)
        if order.cancelled:
            raise RuleError("Cancelled orders cannot be paid.")
        payment = db.get(Payment, order.id)
        if payment and payment.paid:
            raise RuleError("Already paid.")
        gateway = client()
        base = settings()[1]
        try:
            if payment:
                old = gateway.retrieve(payment.session_id)
                verified = verify(db, payment, old)
                if verified["paid"]:
                    return verified
                if old.status == "open":
                    return checkout_link(old)
                if old.status != "expired":
                    raise RuleError("Payment is processing.")
            items = [
                {
                    "price_data": {
                        "currency": "inr",
                        "product_data": {"name": i["name"]},
                        "unit_amount": 100 * i["price"],
                    },
                    "quantity": i["quantity"],
                }
                for i in order.summary["items"]
            ]
            session = gateway.create(
                {
                    "mode": "payment",
                    "client_reference_id": order.id,
                    "metadata": {"application": "twiggy_genie"},
                    "payment_method_types": ["card"],
                    "line_items": items,
                    "success_url": base + "/?checkout={CHECKOUT_SESSION_ID}",
                    "cancel_url": base + "/?checkout=cancel",
                },
                options={
                    "idempotency_key": f"twiggy-{order.id}-{payment.session_id if payment else 'first'}"
                },
            )
        except stripe.StripeError:
            raise HTTPException(
                502,
                "Stripe checkout unavailable. Check test credentials and try again.",
            ) from None
        link = checkout_link(session)
        if not payment:
            payment = Payment(order_id=order.id, user_id=order.user_id)
            db.add(payment)
        payment.session_id = session.id
        return link


class Return(BaseModel):
    session_id: str


@router.post("/verify")
def returned(body: Return):
    with Session(engine) as db, db.begin():
        payment = db.scalar(
            select(Payment).filter_by(
                session_id=body.session_id, user_id=principal.get()
            )
        )
        if not payment:
            raise RuleError("Checkout not found for this account.")
        try:
            return verify(db, payment, client().retrieve(payment.session_id))
        except stripe.StripeError:
            raise HTTPException(
                502, "Could not verify payment. Recheck from My orders."
            ) from None


@router.post("/webhook")
async def webhook(request: Request):
    secret = os.getenv("STRIPE_WEBHOOK_SECRET")
    if not secret or not settings():
        raise HTTPException(503, "Webhook not configured.")
    try:
        event = stripe.Webhook.construct_event(
            await request.body(), request.headers.get("stripe-signature", ""), secret
        )
    except (ValueError, stripe.SignatureVerificationError):
        raise HTTPException(400, "Invalid signature.") from None
    if event.type == "checkout.session.completed":
        session = event.data.object
        with Session(engine) as db, db.begin():
            payment = db.scalar(select(Payment).filter_by(session_id=session.id))
            if payment:
                verify(db, payment, session)
            elif getattr(getattr(session, "metadata", None), "application", None) == "twiggy_genie":
                # Checkout can finish before our session mapping commits.
                # Ask Stripe to retry without accepting an unbound payment.
                raise HTTPException(503, "Waiting for the checkout record.")
    return {"received": True}
