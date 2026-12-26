"""Tests must never call a configured Supabase project or use a production DB."""

import os
import tempfile
from pathlib import Path

_test_dir = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_test_dir.name) / "test.db")
for name in (
    "SUPABASE_URL",
    "SUPABASE_PUBLISHABLE_KEY",
    "AUTH_PROVIDER",
    "RENDER_EXTERNAL_HOSTNAME",
    "GEMINI_API_KEY",
    "STRIPE_SECRET_KEY",
    "STRIPE_WEBHOOK_SECRET",
):
    os.environ[name] = ""
