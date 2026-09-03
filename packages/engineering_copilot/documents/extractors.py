"""Format extractors. Document content is DATA, never instructions."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class ExtractedTable:
    page: int | None
    headers: list[str]
    rows: list[list[str]]


@dataclass
class ExtractedPage:
    page_number: int
    text: str
    width: float | None = None
    height: float | None = None


@dataclass
class ExtractionResult:
    text: str
    pages: list[ExtractedPage] = field(default_factory=list)
    tables: list[ExtractedTable] = field(default_factory=list)
    images: int = 0
    language: str | None = None
    extra: dict = field(default_factory=dict)


def extract(data: bytes, mime: str, filename: str) -> ExtractionResult:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    handler = _handler_for(mime, ext)
    return handler(data)


def _handler_for(mime: str, ext: str) -> Callable[[bytes], ExtractionResult]:
    if ext == "pdf" or mime == "application/pdf":
        return _pdf
    if ext == "docx" or "wordprocessingml" in mime:
        return _docx
    if ext == "xlsx" or "spreadsheetml" in mime:
        return _xlsx
    if ext == "pptx" or "presentationml" in mime:
        return _pptx
    if ext in {"html", "htm"} or mime == "text/html":
        return _html
    if ext == "csv" or mime == "text/csv":
        return _csv
    if ext in {"png", "jpg", "jpeg", "tif", "tiff"} or mime.startswith("image/"):
        return _image
    if ext in {"eml"} or mime == "message/rfc822":
        return _eml
    return _text


def _text(data: bytes) -> ExtractionResult:
    text = data.decode("utf-8", errors="replace")
    return ExtractionResult(text=text, pages=[ExtractedPage(1, text)])


def _csv(data: bytes) -> ExtractionResult:
    text = data.decode("utf-8", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    headers = rows[0] if rows else []
    body = rows[1:] if len(rows) > 1 else []
    table = ExtractedTable(page=1, headers=headers, rows=body)
    rendered = "\n".join([", ".join(r) for r in rows])
    return ExtractionResult(text=rendered, pages=[ExtractedPage(1, rendered)], tables=[table])


def _html(data: bytes) -> ExtractionResult:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(data, "lxml")
    for tag in soup(["script", "style"]):
        tag.decompose()
    text = soup.get_text("\n", strip=True)
    tables: list[ExtractedTable] = []
    for i, tbl in enumerate(soup.find_all("table"), start=1):
        rows = []
        for tr in tbl.find_all("tr"):
            rows.append([c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])])
        headers = rows[0] if rows else []
        tables.append(ExtractedTable(page=1, headers=headers, rows=rows[1:]))
    return ExtractionResult(text=text, pages=[ExtractedPage(1, text)], tables=tables)


def _pdf(data: bytes) -> ExtractionResult:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    pages: list[ExtractedPage] = []
    texts: list[str] = []
    for i, page in enumerate(reader.pages, start=1):
        t = page.extract_text() or ""
        box = page.mediabox
        pages.append(
            ExtractedPage(
                page_number=i,
                text=t,
                width=float(box.width) if box else None,
                height=float(box.height) if box else None,
            )
        )
        texts.append(t)
    full = "\n\n".join(texts)
    return ExtractionResult(text=full, pages=pages, extra={"pdf_encrypted": bool(reader.is_encrypted)})


def _docx(data: bytes) -> ExtractionResult:
    from docx import Document as Docx

    doc = Docx(io.BytesIO(data))
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    tables: list[ExtractedTable] = []
    for tbl in doc.tables:
        rows = [[c.text.strip() for c in row.cells] for row in tbl.rows]
        headers = rows[0] if rows else []
        tables.append(ExtractedTable(page=None, headers=headers, rows=rows[1:]))
        paragraphs.append("\n".join([", ".join(r) for r in rows]))
    text = "\n".join(paragraphs)
    return ExtractionResult(text=text, pages=[ExtractedPage(1, text)], tables=tables)


def _xlsx(data: bytes) -> ExtractionResult:
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    pages: list[ExtractedPage] = []
    tables: list[ExtractedTable] = []
    texts: list[str] = []
    for i, name in enumerate(wb.sheetnames, start=1):
        ws = wb[name]
        rows = []
        for row in ws.iter_rows(values_only=True):
            rows.append(["" if c is None else str(c) for c in row])
        headers = rows[0] if rows else []
        tables.append(ExtractedTable(page=i, headers=headers, rows=rows[1:]))
        rendered = f"# Sheet: {name}\n" + "\n".join([", ".join(r) for r in rows[:500]])
        pages.append(ExtractedPage(i, rendered))
        texts.append(rendered)
    wb.close()
    return ExtractionResult(text="\n\n".join(texts), pages=pages, tables=tables)


def _pptx(data: bytes) -> ExtractionResult:
    from pptx import Presentation

    prs = Presentation(io.BytesIO(data))
    pages: list[ExtractedPage] = []
    texts: list[str] = []
    for i, slide in enumerate(prs.slides, start=1):
        chunks = []
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text:
                chunks.append(shape.text)
        t = "\n".join(chunks)
        pages.append(ExtractedPage(i, t))
        texts.append(t)
    return ExtractionResult(text="\n\n".join(texts), pages=pages)


def _image(data: bytes) -> ExtractionResult:
    from PIL import Image

    img = Image.open(io.BytesIO(data))
    text = ""
    extra = {"width": img.width, "height": img.height, "mode": img.mode, "ocr": False}
    from engineering_copilot.config import get_settings

    if get_settings().feature_ocr:
        try:
            import pytesseract

            text = pytesseract.image_to_string(img)
            extra["ocr"] = True
        except Exception as exc:  # OCR is optional
            extra["ocr_error"] = str(exc)
    if not text:
        text = f"[Image {img.width}x{img.height} {img.format or 'unknown'} — OCR not available]"
    return ExtractionResult(text=text, pages=[ExtractedPage(1, text)], images=1, extra=extra)


def _eml(data: bytes) -> ExtractionResult:
    import email

    msg = email.message_from_bytes(data)
    parts = [
        f"From: {msg.get('from', '')}",
        f"To: {msg.get('to', '')}",
        f"Subject: {msg.get('subject', '')}",
        f"Date: {msg.get('date', '')}",
        "",
    ]
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True) or b""
                parts.append(payload.decode("utf-8", errors="replace"))
    else:
        payload = msg.get_payload(decode=True) or b""
        if isinstance(payload, bytes):
            parts.append(payload.decode("utf-8", errors="replace"))
    text = "\n".join(parts)
    return ExtractionResult(text=text, pages=[ExtractedPage(1, text)])


HEADING_RE = re.compile(r"^(#{1,6}\s+|[A-Z][A-Z0-9 \-]{8,}|(\d+(\.\d+)*)\s+[A-Z].+)$")


def classify_document(text: str, filename: str) -> str:
    sample = (filename + "\n" + text[:4000]).lower()
    rules = [
        ("ncr", ("ncr", "nonconformance", "non-conformance")),
        ("eco", ("eco", "engineering change", "change order")),
        ("requirement", ("shall ", "requirement", "acceptance criteria")),
        ("sop", ("sop", "standard operating", "work instruction")),
        ("test_report", ("test report", "test result", "passed", "failed")),
        ("drawing", ("drawing number", "rev ", "revision", "dwg")),
        ("ticket", ("customer ticket", "complaint", "support request")),
        ("meeting", ("minutes", "attendees", "action items")),
        ("specification", ("specification", "material spec", "nace")),
        ("bom", ("bill of materials", "find number", "qty")),
    ]
    for label, keys in rules:
        if any(k in sample for k in keys):
            return label
    return "general"
