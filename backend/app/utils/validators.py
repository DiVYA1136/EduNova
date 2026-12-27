"""Reusable input validators."""
import os
import re

from fastapi import HTTPException, status

from app.config import settings

ALLOWED_EXTENSIONS: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}

# File signatures, so a renamed executable is not accepted as a PDF.
_MAGIC: dict[str, tuple[bytes, ...]] = {
    ".pdf": (b"%PDF",),
    ".docx": (b"PK\x03\x04",),
    ".pptx": (b"PK\x03\x04",),
    ".png": (b"\x89PNG",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
}


def validate_password_strength(pw: str) -> str:
    if len(pw) < 8 or not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        raise ValueError("Password must be at least 8 characters and contain letters and digits")
    return pw


_ID_NUMBER = re.compile(r"^[A-Z0-9][A-Z0-9\-_/.]{2,29}$")


def normalize_id_number(value: str) -> str:
    """ID / roll number: 3-30 letters, digits, - _ / . ; compared case-insensitively (stored upper-case)."""
    v = (value or "").strip().upper()
    if not _ID_NUMBER.match(v):
        raise ValueError("ID / Roll number must be 3-30 characters: letters, digits, - _ / . (starting with a letter or digit)")
    return v


def validate_upload(filename: str, size: int, head: bytes) -> str:
    """Return the normalised extension, or raise HTTP 400/413."""
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"File type '{ext or 'none'}' is not allowed. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )
    if size <= 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File is empty")
    if size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File exceeds {settings.MAX_UPLOAD_MB} MB limit")
    sigs = _MAGIC.get(ext)
    if sigs and not any(head.startswith(s) for s in sigs):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"File content does not match the {ext} type")
    return ext


# ---- assignment attachments: more document types, images, ZIP and video -----------------------------------------

ASSIGNMENT_EXTENSIONS: dict[str, str] = {
    **ALLOWED_EXTENSIONS,
    ".doc": "application/msword",
    ".ppt": "application/vnd.ms-powerpoint",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".zip": "application/zip",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".mov": "video/quicktime",
}
VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov"}
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"     # old Word / PowerPoint files


def _assignment_content_ok(ext: str, head: bytes) -> bool:
    if ext in _MAGIC:
        return any(head.startswith(s) for s in _MAGIC[ext])
    if ext in (".doc", ".ppt"):
        return head.startswith(_OLE)
    if ext == ".gif":
        return head.startswith((b"GIF87a", b"GIF89a"))
    if ext == ".webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if ext == ".zip":
        return head.startswith((b"PK\x03\x04", b"PK\x05\x06"))
    if ext in (".mp4", ".mov"):
        return head[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip")
    if ext == ".webm":
        return head.startswith(b"\x1a\x45\xdf\xa3")
    return True                                      # .txt / .md: plain text, nothing to check


def assignment_limit_bytes(filename: str) -> int:
    ext = os.path.splitext(filename or "")[1].lower()
    mb = settings.MAX_VIDEO_MB if ext in VIDEO_EXTENSIONS else settings.MAX_UPLOAD_MB
    return mb * 1024 * 1024


def validate_assignment_file(filename: str, size: int, head: bytes) -> str:
    """Return the normalised extension of an assignment attachment, or raise HTTP 400/413."""
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in ASSIGNMENT_EXTENSIONS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"File type '{ext or 'none'}' is not allowed. "
                            f"Allowed: {', '.join(sorted(ASSIGNMENT_EXTENSIONS))}")
    if size <= 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{filename} is empty")
    if size > assignment_limit_bytes(filename):
        mb = settings.MAX_VIDEO_MB if ext in VIDEO_EXTENSIONS else settings.MAX_UPLOAD_MB
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"{filename} is larger than the {mb} MB limit")
    if not _assignment_content_ok(ext, head):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"The content of {filename} does not match the {ext} type")
    return ext
