"""File storage for learning materials.

`local` stores files under UPLOAD_DIR (development). `s3` stores them in any S3-compatible bucket
(Cloudflare R2, Supabase Storage, AWS S3), which is what deployment uses because Render's disk is ephemeral.
Only metadata lives in PostgreSQL.
"""
import logging
import os
import uuid
from functools import lru_cache
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Material, User
from app.utils.validators import ALLOWED_EXTENSIONS, validate_upload

logger = logging.getLogger(__name__)


class LocalStorage:
    def __init__(self, root: str):
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root not in p.parents:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid storage key")
        return p

    def check(self) -> None:
        """A folder on this server: created on the first upload, nothing to reach."""

    def save(self, key: str, data: bytes, content_type: str) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def read(self, key: str) -> bytes:
        p = self._path(key)
        if not p.exists():
            raise HTTPException(status.HTTP_404_NOT_FOUND, "File is missing from storage")
        return p.read_bytes()

    def delete(self, key: str) -> None:
        p = self._path(key)
        if p.exists():
            p.unlink()


class S3Storage:
    """Private objects in an S3-compatible bucket; downloads are proxied through the API after auth checks."""

    def __init__(self):
        import boto3

        self.bucket = settings.S3_BUCKET
        self.client = boto3.client(
            "s3", endpoint_url=settings.S3_ENDPOINT_URL or None, region_name=settings.S3_REGION or None,
            aws_access_key_id=settings.S3_ACCESS_KEY_ID, aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY,
        )

    @staticmethod
    def _unavailable(action: str, exc: Exception) -> HTTPException:
        logger.error("S3 %s failed: %s", action, exc.__class__.__name__)
        return HTTPException(status.HTTP_502_BAD_GATEWAY, f"File storage is unavailable ({action} failed). Try again later.")

    def check(self) -> None:
        """Raise the usual 502 if the bucket cannot be reached with the configured keys."""
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except (BotoCoreError, ClientError) as exc:
            raise self._unavailable("check", exc) from exc

    def save(self, key: str, data: bytes, content_type: str) -> None:
        try:
            self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)
        except (BotoCoreError, ClientError) as exc:
            raise self._unavailable("upload", exc) from exc

    def read(self, key: str) -> bytes:
        try:
            return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404", "NotFound"):
                raise HTTPException(status.HTTP_404_NOT_FOUND, "File is missing from storage") from exc
            raise self._unavailable("download", exc) from exc
        except BotoCoreError as exc:
            raise self._unavailable("download", exc) from exc

    def delete(self, key: str) -> None:
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
        except (BotoCoreError, ClientError) as exc:
            # The DB row is already gone; an orphaned object is harmless, so log instead of failing the request.
            logger.warning("S3 delete of %s failed: %s", key, exc.__class__.__name__)


@lru_cache
def _storage_for(backend: str, upload_dir: str):
    return S3Storage() if backend == "s3" else LocalStorage(upload_dir)


def get_storage():
    return _storage_for(settings.STORAGE_BACKEND, settings.UPLOAD_DIR)


def save_material(db: Session, *, course_id: int, user: User, title: str, description: str, topic: str,
                  file: UploadFile) -> Material:
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    data = file.file.read(limit + 1)   # read at most limit+1 bytes so oversize is detected without buffering more
    ext = validate_upload(file.filename or "", len(data), data[:8])
    key = f"courses/{course_id}/{uuid.uuid4().hex}{ext}"
    content_type = ALLOWED_EXTENSIONS[ext]
    get_storage().save(key, data, content_type)
    material = Material(
        course_id=course_id, uploaded_by=user.id, title=title.strip(), description=description.strip(),
        topic=topic.strip(), original_filename=os.path.basename(file.filename or f"file{ext}")[:255],
        storage_key=key, content_type=content_type, size_bytes=len(data),
    )
    db.add(material)
    try:
        db.commit()
    except Exception:
        db.rollback()
        get_storage().delete(key)
        raise
    db.refresh(material)
    return material


def delete_material(db: Session, material: Material) -> None:
    key = material.storage_key
    db.delete(material)
    db.commit()
    get_storage().delete(key)
