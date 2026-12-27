"""Text that AI question generation may use: uploaded course materials and public web pages.

URL fetching is guarded against server-side request forgery: http(s) only, no credentials in the URL, every
address the host resolves to must be public, redirects are followed manually (each hop re-checked, at most 3),
5-second timeout and a 2 MB download cap.
"""
import io
import ipaddress
import logging
import re
import socket
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

log = logging.getLogger(__name__)

MAX_CHARS = 20_000
MAX_DOWNLOAD = 2 * 1024 * 1024
TIMEOUT = 5.0
MAX_REDIRECTS = 3


class ContentError(ValueError):
    """The source cannot be used (message is safe to show to the instructor)."""


def _clip(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    return text[:MAX_CHARS]


def extract_text(data: bytes, filename: str) -> str:
    """Readable text of a PDF, DOCX, PPTX or TXT file; "" for other types or unreadable files."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    try:
        if ext == "pdf":
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            parts = []
            for page in reader.pages[:60]:
                parts.append(page.extract_text() or "")
                if sum(map(len, parts)) > MAX_CHARS:
                    break
            return _clip("\n".join(parts))
        if ext == "docx":
            import docx
            d = docx.Document(io.BytesIO(data))
            return _clip("\n".join(p.text for p in d.paragraphs))
        if ext == "pptx":
            from pptx import Presentation
            prs = Presentation(io.BytesIO(data))
            parts = [shape.text_frame.text for slide in prs.slides for shape in slide.shapes if shape.has_text_frame]
            return _clip("\n".join(parts))
        if ext in ("txt", "md"):
            return _clip(data[: MAX_CHARS * 4].decode("utf-8", errors="ignore"))
    except Exception as e:  # corrupt or encrypted files: generation continues without them
        log.info("Could not extract text from %s: %s", filename, e.__class__.__name__)
    return ""


def material_text(db: Session, course_id: int, material_ids: list[int]) -> tuple[str, list[str]]:
    """(combined text, titles) of the selected materials of this course. Materials of other courses are ignored."""
    from app.models import Material
    from app.services import material_service

    if not material_ids:
        return "", []
    rows = db.scalars(select(Material).where(Material.course_id == course_id, Material.id.in_(material_ids))).all()
    storage = material_service.get_storage()
    parts, titles = [], []
    for m in rows:
        titles.append(m.title)
        try:
            data = storage.read(m.storage_key)
        except Exception:
            continue
        text = extract_text(data, m.original_filename)
        if text:
            parts.append(f"## {m.title}\n{text}")
    return _clip("\n\n".join(parts)), titles


def _check_host(host: str) -> None:
    try:
        infos = socket.getaddrinfo(host, None)
    except (socket.gaierror, UnicodeError) as e:
        raise ContentError("That web address could not be found.") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global or ip.is_multicast:
            raise ContentError("Only public web pages can be used; that address points to a private network.")


def _check_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ContentError("Enter a full web address starting with http:// or https://.")
    if parts.username or parts.password:
        raise ContentError("Web addresses with a user name or password are not allowed.")
    _check_host(parts.hostname)
    return parts.geturl()


class _TextFromHTML(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template", "iframe"}
    BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "br", "tr", "section", "article", "title"}

    def __init__(self):
        super().__init__()
        self.out: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.out.append(data)


def html_to_text(html: str) -> str:
    p = _TextFromHTML()
    p.feed(html)
    return _clip("".join(p.out))


def fetch_url_text(url: str, transport: httpx.BaseTransport | None = None) -> str:
    """Text of a public web page (HTML reduced to text). Raises ContentError with a user-facing message."""
    current = _check_url(url)
    with httpx.Client(timeout=TIMEOUT, follow_redirects=False, transport=transport,
                      headers={"User-Agent": "LearnTrack-question-generator/1.0"}) as client:
        for _ in range(MAX_REDIRECTS + 1):
            try:
                with client.stream("GET", current) as r:
                    if r.is_redirect:
                        current = _check_url(urljoin(current, r.headers.get("location", "")))
                        continue
                    if r.status_code != 200:
                        raise ContentError(f"The page could not be loaded (HTTP {r.status_code}).")
                    body = b""
                    for chunk in r.iter_bytes():
                        body += chunk
                        if len(body) >= MAX_DOWNLOAD:
                            body = body[:MAX_DOWNLOAD]
                            break
                    ctype = r.headers.get("content-type", "")
            except httpx.HTTPError as e:
                raise ContentError("The page could not be loaded (it did not respond in time).") from e
            text = body.decode(r.encoding or "utf-8", errors="ignore")
            return html_to_text(text) if "html" in ctype or text.lstrip()[:1] == "<" else _clip(text)
    raise ContentError("The page redirected too many times.")
