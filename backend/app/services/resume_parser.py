import io
import logging
import re
import threading
from typing import List, Tuple

from pypdf import PdfReader

from app import config

logger = logging.getLogger(__name__)

MIN_TEXT_CHARS = 100
OCR_MAX_PAGES = 3  # OCR is slow; a resume's content is in its first pages
GAP_FACTOR = 2.5
OCR_MAX_SIDE_PX = 2600   # longest side of a rendered page; bounds memory whatever size the PDF claims
OCR_MAX_SCALE = 3


def _tidy(text: str) -> str:
    """Drop NUL bytes, break up absurdly long unbroken runs and cap the length, so later steps stay fast."""
    text = text.replace("\x00", "")[:config.MAX_RESUME_CHARS * 2]
    text = re.sub(r"\S{201,}", lambda match: match.group(0)[:200], text)
    return text[:config.MAX_RESUME_CHARS]


_ocr_engine = None
_ocr_lock = threading.Lock()


class ResumeError(ValueError):
    """The upload cannot be used; the message is safe to show the user."""


def ocr_available() -> bool:
    """True when OCR is switched on and its optional packages are installed."""
    if not config.OCR_ENABLED:
        return False
    try:
        import pypdfium2  # noqa: F401
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except ImportError:
        return False


def _with_spaces(text: str, char_boxes, chars, box, gray) -> str:
    """The OCR model drops spaces between Latin words; put them back where the image shows a white gap."""
    if gray is None or not char_boxes or not chars or len(char_boxes) != len(chars) or len(chars) < 2:
        return text
    x0, x1 = int(min(p[0] for p in box)), int(max(p[0] for p in box))
    y0, y1 = int(min(p[1] for p in box)), int(max(p[1] for p in box))
    crop = gray[max(y0, 0):y1, max(x0, 0):x1]
    if crop.size == 0 or crop.max() - crop.min() < 40:
        return text
    ink = crop < (int(crop.min()) + int(crop.max())) / 2
    if ink.mean() > 0.5:  # light text on a dark band
        ink = ~ink
    columns = ink.any(axis=0)
    # white runs between ink: (middle x in page coordinates, width)
    runs, run_start, seen_ink = [], None, False
    for offset, has_ink in enumerate(columns):
        if has_ink:
            if run_start is not None and seen_ink:
                runs.append((x0 + (run_start + offset) / 2, offset - run_start))
            run_start, seen_ink = None, True
        elif run_start is None:
            run_start = offset
    if not runs:
        return text
    # most gaps on a line sit between letters, so a space is a gap clearly wider than the usual one
    widths = sorted(width for _, width in runs)
    usual = widths[len(widths) // 2]
    need = max(3, GAP_FACTOR * usual, 0.1 * (y1 - y0))
    gaps = [middle for middle, width in runs if width >= need]
    if not gaps:
        return text

    centers = [(min(p[0] for p in b) + max(p[0] for p in b)) / 2 for b in char_boxes]
    out, gap_index = [], 0
    for center, char in zip(centers, chars):
        crossed = False
        while gap_index < len(gaps) and center > gaps[gap_index]:
            gap_index += 1
            crossed = True
        if crossed and out and out[-1] != " " and char != " ":
            out.append(" ")
        out.append(char)
    return "".join(out)


def _lines_from_boxes(results, gray=None) -> List[str]:
    """Turn OCR boxes into reading-order lines: top to bottom, then left to right."""
    items = []
    for result in results or []:
        box, text = result[0], result[1]
        if len(result) >= 5:  # per-character boxes are present
            text = _with_spaces(text, result[3], result[4], box, gray)
        ys = [point[1] for point in box]
        items.append({"top": min(ys), "height": max(ys) - min(ys), "left": min(point[0] for point in box), "text": text})
    items.sort(key=lambda item: item["top"])

    lines, current = [], []
    for item in items:
        if current and item["top"] - current[0]["top"] > 0.6 * max(current[0]["height"], 1):
            lines.append(current)
            current = []
        current.append(item)
    if current:
        lines.append(current)
    return [" ".join(part["text"] for part in sorted(line, key=lambda part: part["left"])) for line in lines]


def ocr_pdf(data: bytes) -> str:
    """Read text from a scanned PDF. Returns '' if OCR is unavailable or finds nothing."""
    if not ocr_available():
        return ""
    global _ocr_engine
    try:
        import numpy
        import pypdfium2
        from rapidocr_onnxruntime import RapidOCR

        with _ocr_lock:  # the engine is not safe to share between threads
            if _ocr_engine is None:
                _ocr_engine = RapidOCR()
            document = pypdfium2.PdfDocument(data)
            pages = []
            for index in range(min(len(document), OCR_MAX_PAGES)):
                page = document[index]
                longest = max(page.get_size())
                if longest <= 0:
                    continue
                scale = min(OCR_MAX_SCALE, OCR_MAX_SIDE_PX / longest)
                # Straight to an array: no image-file decoding is involved anywhere in this path.
                pixels = numpy.ascontiguousarray(page.render(scale=scale).to_numpy()[:, :, :3])
                results, _ = _ocr_engine(pixels, return_word_box=True)
                pages.append("\n".join(_lines_from_boxes(results, pixels.mean(axis=2))))
            return "\n".join(pages)
    except Exception as error:
        logger.warning("OCR failed: %s", error)
        return ""


def extract_resume(data: bytes, max_pages: int = 10) -> Tuple[str, int, bool]:
    """Return (raw_text, page_count, scanned) for PDF bytes.

    scanned is True when the PDF had no text layer and the text came from OCR.
    """
    if not data.lstrip()[:5].startswith(b"%PDF"):
        raise ResumeError("This file is not a PDF. Export your resume as a PDF and upload that.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ResumeError("This PDF is password-protected. Remove the password and upload it again.")
        page_count = len(reader.pages)
        if page_count > max_pages:
            raise ResumeError(f"This PDF has {page_count} pages. Upload a resume of {max_pages} pages or fewer.")
        parts, size = [], 0
        for page in reader.pages:
            parts.append((page.extract_text() or "") + "\n")
            size += len(parts[-1])
            if size > config.MAX_RESUME_CHARS * 2:
                break  # far more text than any resume; the rest is not needed
        text = "".join(parts)
    except ResumeError:
        raise
    except Exception:
        raise ResumeError("This PDF could not be read. Try exporting it again from Word or Google Docs.")

    text = _tidy(text)
    if len(text.strip()) >= MIN_TEXT_CHARS:
        return text, page_count, False

    text = _tidy(ocr_pdf(data))
    if len(text.strip()) >= MIN_TEXT_CHARS:
        return text, page_count, True

    raise ResumeError(
        "No text could be read from this PDF. It looks like a scan or an image. "
        "Export a text-based PDF from Word, Google Docs or Overleaf and upload that."
    )


def extract_text_from_pdf(file):
    """Kept for older callers: lowercased text from a file object."""
    text, _, _ = extract_resume(file.read())
    return text.lower()
