"""Scanned (image-only) resumes: OCR fallback, spacing repair and the score cap."""

import pytest

from app.services import resume_parser
from app.services.resume_analyzer import analyze_resume
from tests.conftest import RESUME_LINES, make_pdf


def test_scanned_resume_is_capped_and_flagged():
    text = "\n".join(RESUME_LINES)
    normal = analyze_resume(text, 1)
    scanned = analyze_resume(text, 1, scanned=True)
    assert scanned["scanned"] is True
    assert scanned["ats_score"] <= 49 < normal["ats_score"]
    parse_checks = [c for cat in scanned["categories"] if cat["name"] == "Parseability" for c in cat["checks"]]
    assert parse_checks[0]["passed"] is False and "OCR" in parse_checks[0]["detail"]


def test_pdf_without_text_falls_back_to_ocr(monkeypatch):
    monkeypatch.setattr(resume_parser, "ocr_pdf", lambda data: "\n".join(RESUME_LINES))
    text, pages, scanned = resume_parser.extract_resume(make_pdf([]))
    assert scanned is True and pages == 1 and "Riya Sharma" in text


def test_pdf_without_text_is_rejected_when_ocr_finds_nothing(monkeypatch):
    monkeypatch.setattr(resume_parser, "ocr_pdf", lambda data: "")
    with pytest.raises(resume_parser.ResumeError):
        resume_parser.extract_resume(make_pdf([]))


def test_text_pdf_never_uses_ocr(monkeypatch, resume_pdf):
    def fail(data):
        raise AssertionError("OCR should not run for a text PDF")

    monkeypatch.setattr(resume_parser, "ocr_pdf", fail)
    text, pages, scanned = resume_parser.extract_resume(resume_pdf)
    assert scanned is False and "Riya Sharma" in text


def test_ocr_is_off_when_disabled(monkeypatch):
    monkeypatch.setattr(resume_parser.config, "OCR_ENABLED", False)
    assert resume_parser.ocr_available() is False
    assert resume_parser.ocr_pdf(b"%PDF-1.4") == ""


def test_spaces_are_restored_from_gaps_in_the_image():
    numpy = pytest.importorskip("numpy")
    # "abcd" drawn as blocks 6px wide: 2px between letters, 10px between "ab" and "cd".
    gray = numpy.full((20, 60), 255.0)
    starts = [5, 13, 29, 37]
    for start in starts:
        gray[4:16, start:start + 6] = 0
    char_boxes = [[[s, 4], [s + 6, 4], [s + 6, 16], [s, 16]] for s in starts]
    box = [[5, 2], [43, 2], [43, 18], [5, 18]]
    assert resume_parser._with_spaces("abcd", char_boxes, list("abcd"), box, gray) == "ab cd"


def test_ocr_lines_are_read_top_to_bottom_then_left_to_right():
    def box(left, top):
        return [[left, top], [left + 50, top], [left + 50, top + 10], [left, top + 10]]

    results = [(box(200, 31), "right", 0.9), (box(10, 60), "below", 0.9), (box(10, 30), "left", 0.9)]
    assert resume_parser._lines_from_boxes(results) == ["left right", "below"]


@pytest.mark.skipif(not resume_parser.ocr_available(), reason="OCR packages are not installed")
def test_real_ocr_reads_an_image_only_pdf(resume_pdf):
    import io
    import pypdfium2

    image = pypdfium2.PdfDocument(resume_pdf)[0].render(scale=2).to_pil().convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="PDF", resolution=144)

    text, pages, scanned = resume_parser.extract_resume(buffer.getvalue())
    assert scanned is True and pages == 1
    assert "riya.sharma@example.com" in text.replace(" ", "")
    for phrase in ("Riya Sharma", "Software Intern", "FastAPI", "Docker"):
        assert phrase in text
