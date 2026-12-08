"""Safe multi-format File-to-Markdown & text extraction (.txt, .md, .pdf, .docx, .pptx, .xlsx, .csv, .html)."""
from __future__ import annotations

import csv
import io
import re
import zipfile
from html.parser import HTMLParser

from docx import Document as DocxDocument
from openpyxl import load_workbook
from pptx import Presentation
from pypdf import PdfReader

from services.errors import AppError

ALLOWED_DOC_EXTS = frozenset({
    ".txt", ".md", ".pdf", ".docx", ".pptx", ".xlsx", ".csv", ".html", ".htm",
    ".json", ".xml", ".yaml", ".yml", ".log",
})
BLOCKED_EXEC_EXTS = frozenset({".exe", ".dll", ".bat", ".cmd", ".ps1", ".sh", ".msi", ".vbs", ".scr", ".com", ".js"})
_ZIP_BASED = frozenset({".docx", ".pptx", ".xlsx"})
MAX_DOC_BYTES = 20 * 1024 * 1024


class _HtmlToMarkdownParser(HTMLParser):
    """Minimal pure-Python HTML -> clean GitHub-Flavored Markdown converter."""

    def __init__(self) -> None:
        super().__init__()
        self._skip = 0
        self._buf: list[str] = []
        self._tag_stack: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:  # noqa: ARG002
        t = tag.lower()
        if t in ("script", "style", "noscript"):
            self._skip += 1
            return
        self._tag_stack.append(t)
        if t in ("h1", "h2", "h3", "h4"):
            lvl = int(t[1])
            self._buf.append("\n" + ("#" * lvl) + " ")
        elif t in ("p", "div", "section", "tr", "br"):
            self._buf.append("\n")
        elif t == "li":
            self._buf.append("\n- ")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript"):
            self._skip = max(0, self._skip - 1)
            return
        if self._tag_stack and self._tag_stack[-1] == t:
            self._tag_stack.pop()
        if t in ("h1", "h2", "h3", "h4", "p", "table", "ul", "ol"):
            self._buf.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip > 0:
            return
        cleaned = re.sub(r"\s+", " ", data)
        if cleaned.strip():
            self._buf.append(cleaned)

    def get_markdown(self) -> str:
        raw = "".join(self._buf)
        return re.sub(r"\n{3,}", "\n\n", raw).strip()


def _md_cell(val: object) -> str:
    return re.sub(r"\s+", " ", str(val or "")).replace("|", "\\|").strip()


def _rows_to_md_table(headers: list[str], rows: list[list[str]]) -> list[str]:
    if not headers:
        return []
    safe_headers = [_md_cell(h or f"Col {i + 1}") for i, h in enumerate(headers)]
    out = [
        "| " + " | ".join(safe_headers) + " |",
        "| " + " | ".join("---" for _ in safe_headers) + " |",
    ]
    width = len(safe_headers)
    for row in rows:
        padded = [_md_cell(row[i] if i < len(row) else "") for i in range(width)]
        if any(padded):
            out.append("| " + " | ".join(padded) + " |")
    return out


def validate_upload_bytes(filename: str, content: bytes) -> str:
    if not content or len(content) > MAX_DOC_BYTES:
        raise AppError(422, "File is empty or exceeds 20 MB limit.", "INVALID_FILE_SIZE")
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext in BLOCKED_EXEC_EXTS:
        raise AppError(422, f"Blocked executable file type '{ext}'.", "BLOCKED_FILE_TYPE")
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


def _try_markitdown(filename: str, content: bytes, ext: str) -> str | None:
    """Use optional Microsoft markitdown library when available, else None."""
    if ext in (".md", ".txt"):
        return None
    try:
        from markitdown import MarkItDown  # type: ignore

        converter = MarkItDown()
        res = converter.convert_stream(io.BytesIO(content), file_extension=ext)
        text = getattr(res, "text_content", "") or ""
        if text.strip():
            return f"# {filename}\n\n{text.strip()}"
    except Exception:
        return None
    return None


def extract_markdown(filename: str, content: bytes) -> str:
    """Validate and convert any supported upload into clean structured GitHub-Flavored Markdown."""
    ext = validate_upload_bytes(filename, content)

    via_mid = _try_markitdown(filename, content, ext)
    if via_mid:
        return via_mid

    if ext in (".txt", ".md", ".log"):
        body = content.decode("utf-8", errors="replace").strip()
        if ext in (".txt", ".log") and body and not body.lstrip().startswith("#"):
            return f"# {filename}\n\n{body}"
        return body

    if ext in (".json", ".xml", ".yaml", ".yml"):
        body = content.decode("utf-8", errors="replace").strip()
        lang_tag = "json" if ext == ".json" else ("xml" if ext == ".xml" else "yaml")
        return f"# {filename}\n\n```{lang_tag}\n{body}\n```" if body else ""

    if ext in (".html", ".htm"):
        parser = _HtmlToMarkdownParser()
        parser.feed(content.decode("utf-8", errors="replace"))
        md = parser.get_markdown()
        return md if md.lstrip().startswith("#") else f"# {filename}\n\n{md}".strip()

    if ext == ".csv":
        text = content.decode("utf-8-sig", errors="replace")
        rows = list(csv.reader(io.StringIO(text)))
        if not rows:
            return ""
        table_lines = _rows_to_md_table(rows[0], rows[1:])
        return "\n".join([f"# {filename}", "", *table_lines]).strip()

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(content))
        sections: list[str] = [f"# {filename}"]
        for idx, page in enumerate(reader.pages, 1):
            p = (page.extract_text() or "").strip()
            if p:
                sections.append(f"## Page {idx}\n\n{p}")
        return "\n\n".join(sections) if len(sections) > 1 else ""

    if ext == ".docx":
        doc = DocxDocument(io.BytesIO(content))
        parts: list[str] = [f"# {filename}"]
        for p in doc.paragraphs:
            txt = p.text.strip()
            if not txt:
                continue
            style = (p.style.name if p.style else "").lower()
            if "heading 1" in style:
                parts.append(f"## {txt}")
            elif "heading 2" in style:
                parts.append(f"### {txt}")
            elif "heading 3" in style:
                parts.append(f"#### {txt}")
            else:
                parts.append(txt)
        for t_idx, tbl in enumerate(doc.tables, 1):
            raw_rows = [[c.text.strip() for c in row.cells] for row in tbl.rows]
            if not raw_rows:
                continue
            parts.append(f"### Table {t_idx}")
            parts.extend(_rows_to_md_table(raw_rows[0], raw_rows[1:]))
        return "\n\n".join(parts) if len(parts) > 1 else ""

    if ext == ".pptx":
        prs = Presentation(io.BytesIO(content))
        parts = [f"# {filename}"]
        for idx, slide in enumerate(prs.slides, 1):
            slide_texts = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    t = shape.text_frame.text.strip()
                    if t:
                        slide_texts.append(f"- {t}")
            if slide_texts:
                parts.append(f"## Slide {idx}\n\n" + "\n".join(slide_texts))
        return "\n\n".join(parts) if len(parts) > 1 else ""

    if ext == ".xlsx":
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        sections = [f"# {filename}"]
        try:
            for name in wb.sheetnames:
                ws = wb[name]
                rows = list(ws.iter_rows(values_only=True))
                if not rows:
                    continue
                headers = [str(h or f"Col {i + 1}") for i, h in enumerate(rows[0])]
                data_rows = [[str(v) if v is not None else "" for v in r] for r in rows[1:]]
                sections.append(f"## Sheet: {name}")
                sections.extend(_rows_to_md_table(headers, data_rows))
        finally:
            wb.close()
        return "\n\n".join(sections) if len(sections) > 1 else ""

    return ""


def extract_text(filename: str, content: bytes) -> str:
    """Extract normalized Markdown text suitable for RAG chunking and search."""
    return extract_markdown(filename, content)
