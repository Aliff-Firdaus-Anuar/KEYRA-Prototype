"""Safe multi-format document extraction (.txt, .md, .pdf, .docx, .pptx, .xlsx, .csv)."""
from __future__ import annotations

import csv
import io
import zipfile

from docx import Document as DocxDocument
from openpyxl import load_workbook
from pptx import Presentation
from pypdf import PdfReader

from services.errors import AppError

ALLOWED_DOC_EXTS = frozenset({".txt", ".md", ".pdf", ".docx", ".pptx", ".xlsx", ".csv"})
_ZIP_BASED = frozenset({".docx", ".pptx", ".xlsx"})
MAX_DOC_BYTES = 20 * 1024 * 1024


def validate_upload_bytes(filename: str, content: bytes) -> str:
    if not content or len(content) > MAX_DOC_BYTES:
        raise AppError(422, "File is empty or exceeds 20 MB limit.", "INVALID_FILE_SIZE")
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_DOC_EXTS:
        raise AppError(422, f"Unsupported document type '{ext}'.", "UNSUPPORTED_FILE_TYPE")
    if ext == ".pdf" and not content.lstrip().startswith(b"%PDF"):
        raise AppError(422, "File content is not a valid PDF.", "INVALID_MAGIC_BYTES")
    if ext in _ZIP_BASED:
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                if len(zf.infolist()) > 500:
                    raise AppError(422, "Archive contains too many entries.", "ZIP_LIMIT_EXCEEDED")
                total_uncomp = sum(info.file_size for info in zf.infolist())
                if total_uncomp > 50 * 1024 * 1024:
                    raise AppError(422, "Decompressed document exceeds safety limit.", "ZIP_BOMB_BLOCKED")
        except zipfile.BadZipFile:
            raise AppError(422, "Corrupt Office document archive.", "INVALID_OFFICE_FILE")
    return ext


def extract_text(filename: str, content: bytes) -> str:
    ext = validate_upload_bytes(filename, content)

    if ext in (".txt", ".md"):
        return content.decode("utf-8", errors="replace").strip()

    if ext == ".csv":
        text = content.decode("utf-8-sig", errors="replace")
        rows = list(csv.reader(io.StringIO(text)))
        if not rows:
            return ""
        headers = rows[0]
        lines = []
        for row in rows[1:]:
            pairs = [f"{headers[i] if i < len(headers) else f'col{i}'}: {val}" for i, val in enumerate(row) if str(val).strip()]
            if pairs:
                lines.append(" | ".join(pairs))
        return "\n".join(lines)

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(content))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(p.strip() for p in pages if p.strip())

    if ext == ".docx":
        doc = DocxDocument(io.BytesIO(content))
        parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for tbl in doc.tables:
            for row in tbl.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        return "\n".join(parts)

    if ext == ".pptx":
        prs = Presentation(io.BytesIO(content))
        parts = []
        for idx, slide in enumerate(prs.slides, 1):
            slide_texts = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    t = shape.text_frame.text.strip()
                    if t:
                        slide_texts.append(t)
            if slide_texts:
                parts.append(f"Slide {idx}: " + "\n".join(slide_texts))
        return "\n\n".join(parts)

    if ext == ".xlsx":
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        lines = []
        for name in wb.sheetnames:
            ws = wb[name]
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                continue
            headers = [str(h or f"col{i}") for i, h in enumerate(rows[0])]
            for r in rows[1:]:
                pairs = [f"{headers[i] if i < len(headers) else f'col{i}'}: {v}" for i, v in enumerate(r) if v is not None and str(v).strip()]
                if pairs:
                    lines.append(f"[{name}] " + " | ".join(pairs))
        wb.close()
        return "\n".join(lines)

    return ""
