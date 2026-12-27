"""Generation inputs: text from uploaded materials and safe URL fetching; exact question counts; typed AI output."""
import io
import json
import socket

import httpx
import pytest

from app.config import settings
from app.services import ai_service, content_service


def _pdf(text_: str) -> bytes:
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 720, text_)
    c.save()
    return buf.getvalue()


def _docx(text_: str) -> bytes:
    import docx
    d = docx.Document()
    d.add_paragraph(text_)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _pptx(text_: str) -> bytes:
    from pptx import Presentation
    p = Presentation()
    slide = p.slides.add_slide(p.slide_layouts[1])
    slide.shapes.title.text = "Slide"
    slide.placeholders[1].text = text_
    buf = io.BytesIO()
    p.save(buf)
    return buf.getvalue()


@pytest.mark.parametrize("name,maker", [("notes.pdf", _pdf), ("notes.docx", _docx), ("deck.pptx", _pptx),
                                        ("notes.txt", lambda t: t.encode())])
def test_text_is_extracted_from_materials(name, maker):
    out = content_service.extract_text(maker("Binary search halves the interval"), name)
    assert "Binary search halves the interval" in out


def test_unreadable_or_unsupported_files_give_empty_text():
    assert content_service.extract_text(b"not really a pdf", "x.pdf") == ""
    assert content_service.extract_text(b"\x89PNG....", "x.png") == ""


def test_long_text_is_capped():
    out = content_service.extract_text(("word " * 20000).encode(), "big.txt")
    assert len(out) <= content_service.MAX_CHARS


def _resolve_to(ip):
    return lambda host, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))]


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://example.com/x", "javascript:alert(1)",
                                 "http://", "http://user:pw@example.com/"])
def test_urls_with_bad_schemes_are_refused(url):
    with pytest.raises(content_service.ContentError):
        content_service.fetch_url_text(url)


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.1.2.3", "192.168.0.10", "169.254.169.254", "172.16.0.1", "::1"])
def test_urls_resolving_to_private_addresses_are_refused(monkeypatch, ip):
    monkeypatch.setattr(socket, "getaddrinfo", _resolve_to(ip))
    with pytest.raises(content_service.ContentError):
        content_service.fetch_url_text("https://looks-public.example/page")


def test_public_page_text_is_fetched_without_scripts(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _resolve_to("93.184.216.34"))
    html = ("<html><head><title>Sorting</title><style>p{}</style><script>steal()</script></head>"
            "<body><h1>Merge sort</h1><p>Divide and conquer.</p></body></html>")
    transport = httpx.MockTransport(lambda req: httpx.Response(200, html=html))
    out = content_service.fetch_url_text("https://example.com/sorting", transport=transport)
    assert "Merge sort" in out and "Divide and conquer." in out and "steal" not in out


def test_redirect_to_a_private_address_is_refused(monkeypatch):
    def resolver(host, *a, **k):
        ip = "10.0.0.9" if host == "internal.example" else "93.184.216.34"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))]
    monkeypatch.setattr(socket, "getaddrinfo", resolver)
    transport = httpx.MockTransport(lambda req: httpx.Response(302, headers={"location": "http://internal.example/"})
                                    if req.url.host == "example.com" else httpx.Response(200, text="secret"))
    with pytest.raises(content_service.ContentError):
        content_service.fetch_url_text("https://example.com/", transport=transport)


def test_oversized_pages_are_cut(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _resolve_to("93.184.216.34"))
    transport = httpx.MockTransport(lambda req: httpx.Response(200, text="x" * (3 * 1024 * 1024)))
    out = content_service.fetch_url_text("https://example.com/big", transport=transport)
    assert len(out) <= content_service.MAX_CHARS


# ---- generation -------------------------------------------------------------------------------------------------

def _mcq(n, offset=0):
    return [{"text": f"Generated question number {i + offset}?", "options": ["w", "x", "y", "z"], "correct_option": 1,
             "explanation": "Because x.", "topic": "T", "difficulty": "EASY"} for i in range(n)]


@pytest.fixture
def fake_ai(monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-key")
    calls = []

    def install(responses):
        it = iter(responses)

        def fake(prompt, count, question_type="MULTIPLE_CHOICE"):
            calls.append({"prompt": prompt, "count": count})
            return json.dumps({"questions": next(it)})
        monkeypatch.setattr(ai_service, "_call_openai", fake)
        return calls
    return install


def _gen(**kw):
    args = dict(course_title="Algorithms", topic="Sorting", difficulty="EASY", count=5,
                question_type="MULTIPLE_CHOICE", source_text="", material_titles=[], avoid_texts=[])
    args.update(kw)
    return ai_service.generate_questions(**args)


def test_missing_questions_are_requested_again_until_the_count_is_exact(fake_ai):
    calls = fake_ai([_mcq(3), _mcq(2, offset=3)])
    res = _gen(count=5)
    assert len(res.questions) == 5 and [c["count"] for c in calls] == [5, 2]
    assert res.source == "AI" and "of 5" not in res.notice


def test_never_more_than_requested(fake_ai):
    fake_ai([_mcq(8)])
    assert len(_gen(count=5).questions) == 5


def test_shortfall_after_three_rounds_is_reported(fake_ai):
    calls = fake_ai([_mcq(1), _mcq(1, 1), _mcq(1, 2)])
    res = _gen(count=5)
    assert len(res.questions) == 3 and len(calls) == 3 and "Generated 3 of 5" in res.notice


def test_duplicates_across_rounds_do_not_count(fake_ai):
    fake_ai([_mcq(2), _mcq(2), _mcq(1, offset=2)])  # round 2 repeats round 1
    res = _gen(count=3)
    assert len(res.questions) == 3 and len({q.text for q in res.questions}) == 3


def test_material_text_is_sent_to_the_model(fake_ai):
    calls = fake_ai([_mcq(1)])
    _gen(count=1, source_text="Quicksort picks a pivot and partitions the array.")
    assert "Quicksort picks a pivot" in calls[0]["prompt"]


@pytest.mark.parametrize("qtype,item,check", [
    ("TRUE_FALSE", {"text": "Merge sort is stable, true or false?", "correct_option": 0, "explanation": "It is."},
     lambda q: q.options == ["True", "False"] and q.correct_option == 0),
    ("FILL_BLANK", {"text": "Binary search runs in ____ time.", "accepted_answers": ["O(log n)", "logarithmic"],
                    "explanation": "Halving."}, lambda q: q.accepted_answers == ["O(log n)", "logarithmic"]),
    ("SHORT_ANSWER", {"text": "Name the sort that uses a pivot.", "accepted_answers": ["quicksort"],
                      "explanation": "Pivot."}, lambda q: q.accepted_answers == ["quicksort"]),
    ("DESCRIPTIVE", {"text": "Explain why merge sort is O(n log n).", "model_answer": "log n levels, n work each.",
                     "explanation": "Recurrence."}, lambda q: q.model_answer.startswith("log n")),
    ("CODING", {"text": "Write a function that reverses a list.", "model_answer": "def rev(a): return a[::-1]",
                "explanation": "Slicing.", "language": "python"}, lambda q: q.language == "python"),
])
def test_typed_questions_are_parsed(fake_ai, qtype, item, check):
    fake_ai([[{**item, "topic": "T", "difficulty": "EASY"}]])
    res = _gen(count=1, question_type=qtype)
    assert len(res.questions) == 1 and res.questions[0].question_type == qtype and check(res.questions[0])


def test_invalid_typed_items_are_dropped(fake_ai):
    fake_ai([[{"text": "Fill this ____ in please.", "accepted_answers": [], "explanation": "x", "topic": "T",
              "difficulty": "EASY"}]] * 3)
    res = _gen(count=1, question_type="FILL_BLANK")
    assert res.questions == [] or len(res.questions) == 0


def test_without_a_key_nothing_is_generated(monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    for qtype in ("MULTIPLE_CHOICE", "DESCRIPTIVE"):
        res = _gen(count=2, topic="Python Basics", question_type=qtype)
        assert res.questions == [] and "OPENAI_API_KEY" in res.notice
