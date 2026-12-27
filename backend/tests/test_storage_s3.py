"""S3Storage against a stubbed boto3 client (botocore.stub.Stubber). No network, no real bucket."""
import io

import pytest
from botocore.response import StreamingBody
from botocore.stub import Stubber
from fastapi import HTTPException

from app.config import settings
from app.services.material_service import S3Storage


@pytest.fixture
def s3(monkeypatch):
    monkeypatch.setattr(settings, "S3_BUCKET", "test-bucket")
    monkeypatch.setattr(settings, "S3_ENDPOINT_URL", "https://example.r2.cloudflarestorage.com")
    monkeypatch.setattr(settings, "S3_ACCESS_KEY_ID", "test-key-id")
    monkeypatch.setattr(settings, "S3_SECRET_ACCESS_KEY", "test-secret")
    monkeypatch.setattr(settings, "S3_REGION", "auto")
    storage = S3Storage()
    with Stubber(storage.client) as stub:
        yield storage, stub
        stub.assert_no_pending_responses()


def test_s3_save_puts_private_object_with_content_type(s3):
    storage, stub = s3
    stub.add_response("put_object", {}, {"Bucket": "test-bucket", "Key": "courses/1/a.pdf",
                                         "Body": b"%PDF-1", "ContentType": "application/pdf"})
    storage.save("courses/1/a.pdf", b"%PDF-1", "application/pdf")   # no ACL param => bucket default (private)


def test_s3_read_returns_bytes(s3):
    storage, stub = s3
    body = StreamingBody(io.BytesIO(b"%PDF-data"), len(b"%PDF-data"))
    stub.add_response("get_object", {"Body": body}, {"Bucket": "test-bucket", "Key": "k.pdf"})
    assert storage.read("k.pdf") == b"%PDF-data"


def test_s3_read_missing_key_is_404(s3):
    storage, stub = s3
    stub.add_client_error("get_object", service_error_code="NoSuchKey", http_status_code=404)
    with pytest.raises(HTTPException) as e:
        storage.read("gone.pdf")
    assert e.value.status_code == 404


def test_s3_read_access_denied_is_clean_502(s3):
    storage, stub = s3
    stub.add_client_error("get_object", service_error_code="AccessDenied", http_status_code=403)
    with pytest.raises(HTTPException) as e:
        storage.read("k.pdf")
    assert e.value.status_code == 502
    assert "storage" in e.value.detail.lower()


def test_s3_save_failure_is_clean_502(s3):
    storage, stub = s3
    stub.add_client_error("put_object", service_error_code="InvalidAccessKeyId", http_status_code=403)
    with pytest.raises(HTTPException) as e:
        storage.save("k.pdf", b"x", "application/pdf")
    assert e.value.status_code == 502


def test_s3_delete(s3):
    storage, stub = s3
    stub.add_response("delete_object", {}, {"Bucket": "test-bucket", "Key": "k.pdf"})
    storage.delete("k.pdf")
