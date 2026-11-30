"""Reads the text out of an uploaded lab report: digital PDF, scanned PDF, or photo.

Everything runs locally in memory — the file is never written to disk and never sent to a third
party. Digital PDFs use their embedded text layer (exact). Scans and photos use OCR when the
optional `rapidocr-onnxruntime` package is installed; without it the caller gets a clear error.
"""
import io
from dataclasses import dataclass
from functools import lru_cache

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PDF_PAGES = 6
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}
_MIN_TEXT_CHARS = 40   # fewer than this in a PDF's text layer => treat as a scan


class UnsupportedFileError(Exception):
    """Not a PDF/PNG/JPG, or the bytes do not match the extension."""


class OcrUnavailableError(Exception):
    """A scan or photo was uploaded but the OCR package is not installed."""


class EmptyDocumentError(Exception):
    """No readable text was found."""


@dataclass(frozen=True)
class ExtractedText:
    text: str
    method: str   # 'pdf_text' | 'ocr_pdf' | 'ocr_image'
    pages: int


def _sniff(content: bytes, filename: str) -> str:
    """'pdf' or 'image', judged by the file's real bytes (not just its name)."""
    name = filename.lower()
    ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
    if content[:5] == b"%PDF-":
        return "pdf"
    if content[:8] == b"\x89PNG\r\n\x1a\n" or content[:3] == b"\xff\xd8\xff":
        return "image"
    raise UnsupportedFileError(
        "Unsupported file. Upload a PDF, PNG or JPG lab report"
        + (f" ('{ext}' content does not match)." if ext else ".")
    )


@lru_cache(maxsize=1)
def _ocr_engine():
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as exc:  # pragma: no cover - exercised only without the package
        raise OcrUnavailableError(
            "This looks like a scan or photo, which needs OCR. Install it with: pip install rapidocr-onnxruntime"
        ) from exc
    return RapidOCR()


def _ocr_to_lines(image) -> str:
    """Run OCR on a PIL image and rebuild reading-order lines from the word boxes."""
    import numpy as np

    result, _ = _ocr_engine()(np.array(image.convert("RGB")))
    if not result:
        return ""
    words = []
    for box, text, _score in result:
        ys = [p[1] for p in box]
        xs = [p[0] for p in box]
        words.append({"x": min(xs), "yc": (min(ys) + max(ys)) / 2, "h": max(ys) - min(ys), "t": text})
    words.sort(key=lambda w: w["yc"])
    lines, current = [], [words[0]]
    for w in words[1:]:
        tolerance = max(8, 0.6 * (sum(c["h"] for c in current) / len(current)))
        if abs(w["yc"] - sum(c["yc"] for c in current) / len(current)) <= tolerance:
            current.append(w)
        else:
            lines.append(current)
            current = [w]
    lines.append(current)
    return "\n".join("  ".join(w["t"] for w in sorted(line, key=lambda w: w["x"])) for line in lines)


def extract_text(content: bytes, filename: str) -> ExtractedText:
    if not content:
        raise EmptyDocumentError("The file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise UnsupportedFileError(f"File is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    kind = _sniff(content, filename)

    if kind == "image":
        from PIL import Image

        text = _ocr_to_lines(Image.open(io.BytesIO(content)))
        if not text.strip():
            raise EmptyDocumentError("No text could be read from the image. Try a sharper, well-lit photo.")
        return ExtractedText(text=text, method="ocr_image", pages=1)

    import pdfplumber

    try:
        pdf = pdfplumber.open(io.BytesIO(content))
    except Exception as exc:
        raise UnsupportedFileError("The PDF could not be opened (it may be corrupted or password-protected).") from exc
    with pdf:
        pages = pdf.pages[:MAX_PDF_PAGES]
        text = "\n".join((page.extract_text() or "") for page in pages)
        if len(text.strip()) >= _MIN_TEXT_CHARS:
            return ExtractedText(text=text, method="pdf_text", pages=len(pages))
        # scanned PDF: render each page and OCR it
        ocr_text = "\n".join(_ocr_to_lines(page.to_image(resolution=200).original) for page in pages)
        if not ocr_text.strip():
            raise EmptyDocumentError("No readable text was found in the PDF.")
        return ExtractedText(text=ocr_text, method="ocr_pdf", pages=len(pages))
