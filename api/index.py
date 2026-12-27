"""Vercel entry point: serves the unchanged FastAPI app from backend/ as one function (see vercel.json)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app import deploy_env  # noqa: E402

deploy_env.apply()

from app.main import app as fastapi_app  # noqa: E402


async def app(scope, receive, send):
    """Pass on the visitor's address (Vercel sets x-real-ip itself), which the sign-in rate limits are counted by."""
    if scope["type"] == "http":
        ip = dict(scope["headers"]).get(b"x-real-ip")
        if ip:
            scope = {**scope, "client": (ip.decode("latin-1").strip(), 0)}
    await fastapi_app(scope, receive, send)
