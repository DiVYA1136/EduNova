"""Vercel production build step: make sure the private file bucket exists and works (run from backend/).

Safe to repeat. An S3 client can only create private buckets on Neon; the API checks access before every download."""
import sys
import uuid

from app import deploy_env

deploy_env.apply()

from botocore.exceptions import BotoCoreError, ClientError  # noqa: E402

from app.config import settings  # noqa: E402
from app.services.material_service import S3Storage  # noqa: E402


def main() -> None:
    if not settings.S3_ENDPOINT_URL:
        print("No file storage is connected: uploads stay off.")
        return
    storage = S3Storage()
    try:
        names = [b["Name"] for b in storage.client.list_buckets().get("Buckets", [])]
        if storage.bucket not in names:
            storage.client.create_bucket(Bucket=storage.bucket)
            print("Created the file bucket.")
        key, body = f"deploy-check/{uuid.uuid4().hex}.txt", b"storage check"
        storage.client.put_object(Bucket=storage.bucket, Key=key, Body=body, ContentType="text/plain")
        same = storage.client.get_object(Bucket=storage.bucket, Key=key)["Body"].read() == body
        storage.client.delete_object(Bucket=storage.bucket, Key=key)
    except (BotoCoreError, ClientError) as exc:
        code = exc.response.get("Error", {}).get("Code") if isinstance(exc, ClientError) else ""
        sys.exit(f"File storage check failed: {type(exc).__name__} {code}")
    if not same:
        sys.exit("File storage check failed: the file read back was different.")
    print("File storage works: a test file was saved, read back and removed.")


if __name__ == "__main__":
    main()
