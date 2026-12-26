"""Keep tests isolated from hosted databases and external services."""

import os
import tempfile
from pathlib import Path

_test_dir = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_test_dir.name) / "test.db")
for name in (
    "RENDER_EXTERNAL_HOSTNAME",
    "GEMINI_API_KEY",
    "STRIPE_SECRET_KEY",
    "STRIPE_WEBHOOK_SECRET",
):
    os.environ[name] = ""
