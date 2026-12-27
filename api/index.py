"""Vercel entry point: serves the unchanged FastAPI app from backend/ as one function (see vercel.json)."""
import os
import sys
from pathlib import Path

# Neon's pooled address does not suit psycopg's prepared statements, so use the direct one when it is provided.
if os.environ.get("DATABASE_URL_UNPOOLED"):
    os.environ["DATABASE_URL"] = os.environ["DATABASE_URL_UNPOOLED"]

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.main import app as fastapi_app  # noqa: E402


async def app(scope, receive, send):
    """Pass on the visitor's address (Vercel sets x-real-ip itself), which the sign-in rate limits are counted by."""
    if scope["type"] == "http":
        ip = dict(scope["headers"]).get(b"x-real-ip")
        if ip:
            scope = {**scope, "client": (ip.decode("latin-1").strip(), 0)}
    await fastapi_app(scope, receive, send)
