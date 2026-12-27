"""Optional Stripe test payments against confirmed simulated orders."""

import logging
import os
import re
from urllib.parse import urlsplit

import stripe
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import Boolean, Column, ForeignKey, String, select
from sqlalchemy.orm import Session

from commerce import owned, principal
from storage import Base, RuleError, engine

router = APIRouter(prefix="/api")
logger = logging.getLogger("uvicorn.error")
# Stripe's default INFO log can contain the provider's unsanitized error message.
logging.getLogger("stripe").setLevel(logging.WARNING)


class Payment(Base):
    __tablename__ = "test_payments"
    order_id = Column(String, ForeignKey("orders.id"), primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    session_id = Column(String, unique=True, nullable=False)
    paid = Column(Boolean, default=False, nullable=False)


def settings():
    secret = os.getenv("STRIPE_SECRET_KEY", "").strip()
    if not secret:
        raise ValueError("STRIPE_SECRET_KEY is missing. Configure a Stripe test key.")
    if not secret.startswith(("sk_test_", "rk_test_")):
        raise ValueError(
            "STRIPE_SECRET_KEY must be a test secret or restricted test key."
        )

    # Only use server-controlled origins. Never redirect based on a client Host header.
    hostname = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
    render_url = os.getenv("RENDER_EXTERNAL_URL", "").strip() or (
        "https://" + hostname if hostname else ""
    )
    base = (
        os.getenv("PUBLIC_BASE_URL", "").strip()
        or render_url
        or "http://127.0.0.1:8000"
    ).rstrip("/")
    invalid = "PUBLIC_BASE_URL must be an HTTPS origin without credentials, a path or query. Localhost also supports HTTP."
    try:
        parsed = urlsplit(base)
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        raise ValueError(invalid) from None
    local = host in ("localhost", "127.0.0.1", "::1")
    if (
        not host
        or port == 0
        or parsed.username is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
        or re.search(r"[\s\\?#]", base)
        or (parsed.scheme != "https" and not (local and parsed.scheme == "http"))
    ):
        raise ValueError(invalid)
    if local and render_url:
        raise ValueError(
            "PUBLIC_BASE_URL points to localhost on Render. Remove it to use the Render URL."
        )
    return secret, base


def info(db):
    paid = db.scalars(
        select(Payment.order_id).filter_by(user_id=principal.get(), paid=True)
    )
    try:
        settings()
        problem = None
    except ValueError as exc:
        problem = str(exc)
    return {"enabled": not problem, "configuration_error": problem, "paid": list(paid)}


def client():
    try:
        secret, _ = settings()
    except ValueError as exc:
        logger.error("Stripe configuration error: %s", exc)
        raise HTTPException(503, str(exc)) from None
    return stripe.StripeClient(secret, max_network_retries=1).v1.checkout.sessions


def stripe_error(exc, operation):
    # Keep Stripe's explanation and support reference, never log keys or raw bodies.
    message = getattr(exc, "user_message", None) or str(exc)
    if isinstance(exc, stripe.APIConnectionError):
        message = message.split("(Network error", 1)[0]
    details = " ".join(
        str(part)
        for part in (
            type(exc).__name__,
            exc.code,
            getattr(exc, "param", None),
            message,
            exc.request_id,
        )
        if part
    )
    for variable in ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET"):
        value = os.getenv(variable, "").strip()
        if value:
            details = details.replace(value, "[redacted]")
    details = re.sub(
        r"(?i)\b(?:(?:sk|rk|pk|cs)_(?:test|live)_|whsec_|acct_)[^\s,;]+",
        "[redacted]",
        details,
    )
    details = " ".join(details.split())[:900]
    logger.error("Stripe %s HTTP %s: %s", operation, exc.http_status, details)
    return HTTPException(502, f"Stripe {operation} — {details}")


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


@router.post("/stripe/checkout")
def checkout(body: Checkout):
    with Session(engine) as db, db.begin():
        order = owned(db, body.order_id)
        if order.cancelled:
            raise RuleError("Cancelled orders cannot be paid.")
        payment = db.get(Payment, order.id)
        if order.summary.get("qr_demo_paid") or (payment and payment.paid):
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
                    "allowed_payment_method_types": ["card"],
                    "line_items": items,
                    "success_url": base + "/?checkout={CHECKOUT_SESSION_ID}",
                    "cancel_url": base + "/?checkout=cancel",
                },
                options={
                    "idempotency_key": f"twiggy-v2-{order.id}-{payment.session_id if payment else 'first'}"
                },
            )
        except stripe.StripeError as exc:
            raise stripe_error(exc, "checkout") from None
        link = checkout_link(session)
        if not payment:
            payment = Payment(order_id=order.id, user_id=order.user_id)
            db.add(payment)
        payment.session_id = session.id
        return link


class Return(BaseModel):
    session_id: str


@router.post("/stripe/verify")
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
        except stripe.StripeError as exc:
            raise stripe_error(exc, "verification") from None


@router.post("/payments/qr/confirm")
def confirm_qr(body: Checkout):
    """Record a simulation only. No bank or Stripe payment is attested here."""
    with Session(engine) as db, db.begin():
        order = owned(db, body.order_id)
        if order.cancelled:
            raise RuleError("Cancelled orders cannot be paid.")
        result = {
            "order_id": order.id,
            "amount": order.summary["total"],
            "method": "qr_demo",
        }
        if order.summary.get("qr_demo_paid"):
            return result
        payment = db.get(Payment, order.id)
        if payment:
            if payment.paid:
                raise RuleError("Already paid with Stripe.")
            # An abandoned Stripe tab must not remain payable after QR confirmation.
            try:
                gateway = client()
                session = gateway.retrieve(payment.session_id)
                if verify(db, payment, session)["paid"]:
                    return {**result, "method": "stripe"}
                if session.status == "open":
                    session = gateway.expire(payment.session_id)
                if session.status != "expired":
                    raise RuleError("Stripe payment is processing. Check My orders.")
            except stripe.StripeError as exc:
                raise stripe_error(exc, "checkout status") from None
        order.summary = {**order.summary, "qr_demo_paid": True}
        return result


@router.post("/stripe/webhook")
async def webhook(request: Request):
    secret = os.getenv("STRIPE_WEBHOOK_SECRET", "").strip()
    if not secret:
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
            elif (
                getattr(getattr(session, "metadata", None), "application", None)
                == "twiggy_genie"
            ):
                # Checkout can finish before our session mapping commits.
                # Ask Stripe to retry without accepting an unbound payment.
                raise HTTPException(503, "Waiting for the checkout record.")
    return {"received": True}
