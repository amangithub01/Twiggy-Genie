"""Use Supabase Auth only for the email/password exchange."""

import os
import re
from uuid import UUID

import httpx
from fastapi import HTTPException


def enabled():
    # Render must never silently fall back to a local password database.
    return bool(
        os.getenv("RENDER_EXTERNAL_HOSTNAME")
        or os.getenv("SUPABASE_URL")
        or os.getenv("SUPABASE_PUBLISHABLE_KEY")
        or os.getenv("AUTH_PROVIDER") == "supabase"
    )


def project():
    return os.getenv("SUPABASE_URL", "").strip().rstrip("/").lower()


def unavailable():
    return HTTPException(503, "Sign-in is unavailable. Please try again later.")


def authenticate(email: str, password: str, signup: bool):
    """Return an authenticated subject, or None while waiting for confirmation."""
    url = project()
    public_key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
    if not re.fullmatch(
        r"https://[a-z0-9-]+\.supabase\.co", url
    ) or not public_key.startswith("sb_publishable_"):
        raise unavailable()

    route = "signup" if signup else "token?grant_type=password"
    try:
        response = httpx.post(
            f"{url}/auth/v1/{route}",
            headers={"apikey": public_key},
            json={"email": email, "password": password},
            timeout=10,
            follow_redirects=False,
        )
        if response.status_code == 429:
            raise HTTPException(
                429, "Too many attempts. Please wait before trying again."
            )
        if response.status_code in (400, 422):
            code = response.json().get("code")
            if code == "email_not_confirmed":
                raise HTTPException(400, "Confirm your email, then log in.")
            if code == "weak_password":
                raise HTTPException(400, "Choose a stronger password.")
            if signup and code in ("user_already_exists", "email_exists"):
                return None
            raise HTTPException(400, "Check your email and password and try again.")
        if not response.is_success:
            raise unavailable()
        payload = response.json()
        if not isinstance(payload, dict):
            raise unavailable()
        if not payload.get("access_token"):
            if signup and payload.get("id"):
                return None
            raise unavailable()
        # Only trust the provider response to this server's own exchange.
        identity = payload["user"]
        if (
            not identity.get("email_confirmed_at")
            or identity["email"].strip().lower() != email
        ):
            raise HTTPException(400, "Confirm your email, then log in.")
        return str(UUID(identity["id"]))
    except (httpx.HTTPError, ValueError, KeyError, AttributeError, TypeError):
        raise unavailable() from None
