"""Settings the Vercel deployment takes from the connected Neon database and storage. Import before app.config."""
import os

FROM_NEON = {
    "S3_ENDPOINT_URL": "AWS_ENDPOINT_URL_S3",
    "S3_ACCESS_KEY_ID": "AWS_ACCESS_KEY_ID",
    "S3_SECRET_ACCESS_KEY": "AWS_SECRET_ACCESS_KEY",
    "S3_REGION": "AWS_REGION",
}


def apply() -> None:
    # Neon's pooled address does not suit psycopg's prepared statements, so use the direct one when it is provided.
    if os.environ.get("DATABASE_URL_UNPOOLED"):
        os.environ["DATABASE_URL"] = os.environ["DATABASE_URL_UNPOOLED"]
    # Neon Object Storage speaks S3. Any S3_* value set by hand wins (all of them, so two providers never mix).
    if os.environ.get("AWS_ENDPOINT_URL_S3") and not os.environ.get("S3_ENDPOINT_URL"):
        for ours, theirs in FROM_NEON.items():
            os.environ[ours] = os.environ.get(theirs, "")
        os.environ.setdefault("S3_BUCKET", "edunova-files")
    # Vercel refuses requests above 4.5 MB, so say so in the app's own words first. Matches vercel.json's VITE_ values.
    os.environ.setdefault("MAX_UPLOAD_MB", "4")
    os.environ.setdefault("MAX_VIDEO_MB", "4")
