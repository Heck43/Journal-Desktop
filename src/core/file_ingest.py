"""Safe attachment storage and text extraction for homework source files.

No archive is extracted to disk. ZIP members are read in-memory after checking
for traversal paths and strict size/count limits. Original files stay local.
"""

from __future__ import annotations

import hashlib
import html
import mimetypes
import re
import zipfile
from dataclasses import dataclass
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path, PurePosixPath

from core.config import settings

MAX_EXTRACTED_TEXT_CHARS = 55_000
MAX_ARCHIVE_MEMBERS = 100
MAX_ARCHIVE_MEMBER_BYTES = 2 * 1024 * 1024
MAX_ARCHIVE_TOTAL_BYTES = 12 * 1024 * 1024
TEXT_EXTENSIONS = {
    ".txt", ".md", ".markdown", ".java", ".py", ".js", ".ts", ".tsx", ".jsx",
    ".json", ".xml", ".yaml", ".yml", ".csv", ".tsv", ".sql", ".html", ".htm",
    ".css", ".scss", ".sh", ".bat", ".ps1", ".gradle", ".kt", ".kts", ".c",
    ".cpp", ".h", ".hpp", ".cs", ".go", ".rs", ".php", ".rb", ".swift", ".r",
}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}


@dataclass(slots=True)
class AttachmentAnalysis:
    content_type: str
    extraction_status: str
    extracted_text: str | None
    error_message: str | None = None


class _HTMLTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._ignored = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style", "noscript"}:
            self._ignored += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript"} and self._ignored:
            self._ignored -= 1

    def handle_data(self, data: str) -> None:
        if not self._ignored and data.strip():
            self.parts.append(data.strip())


def safe_filename(filename: str) -> str:
    """Return a portable basename; never trust a path supplied by the diary."""
    filename = str(filename or "attachment.bin").replace("\\", "/").split("/")[-1]
    filename = re.sub(r"[^\w.()\- ]+", "_", filename, flags=re.UNICODE).strip(" ._")
    if not filename:
        filename = "attachment.bin"
    return filename[:180]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def attachment_storage_path(assignment_id: str, attachment_id: str, filename: str) -> Path:
    root = settings.storage_dir.expanduser().resolve()
    safe_name = safe_filename(filename)
    target_dir = (root / "attachments" / assignment_id).resolve()
    attachments_root = (root / "attachments").resolve()
    if not target_dir.is_relative_to(attachments_root):
        raise ValueError("Invalid attachment storage directory")
    target_dir.mkdir(parents=True, exist_ok=True)
    target = (target_dir / f"{attachment_id}_{safe_name}").resolve()
    if not target.is_relative_to(target_dir):
        raise ValueError("Invalid attachment filename")
    return target


def resolve_storage_path(relative_or_absolute: str) -> Path:
    root = settings.storage_dir.expanduser().resolve()
    candidate = Path(relative_or_absolute)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("Attachment path is outside the configured storage directory")
    return resolved


def guess_content_type(filename: str, declared: str | None = None) -> str:
    guessed, _ = mimetypes.guess_type(filename)
    if declared and declared not in {"application/octet-stream", "binary/octet-stream"}:
        return declared.split(";", 1)[0].strip().lower()
    return guessed or "application/octet-stream"


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1251", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _trim_text(text: str) -> str:
    cleaned = text.replace("\x00", "").strip()
    if len(cleaned) > MAX_EXTRACTED_TEXT_CHARS:
        cleaned = (
            cleaned[:MAX_EXTRACTED_TEXT_CHARS]
            + "\n\n[Текст вложения обрезан по лимиту размера контекста.]"
        )
    return cleaned


def _validate_office_archive(data: bytes) -> None:
    """Reject suspicious OOXML zip containers before handing them to parsers."""
    with zipfile.ZipFile(BytesIO(data)) as archive:
        infos = archive.infolist()
        if len(infos) > 1_000:
            raise ValueError("Документ содержит слишком много элементов.")
        total_uncompressed = 0
        for info in infos:
            member = PurePosixPath(info.filename.replace("\\", "/"))
            if member.is_absolute() or ".." in member.parts or info.file_size < 0:
                raise ValueError("Недопустимый путь внутри документа.")
            total_uncompressed += info.file_size
            if info.file_size > 30 * 1024 * 1024 or total_uncompressed > 80 * 1024 * 1024:
                raise ValueError("Документ превышает безопасный лимит распаковки.")
            if info.compress_size and info.file_size / info.compress_size > 500:
                raise ValueError("Подозрительная степень сжатия внутри документа.")


def _extract_pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(data), strict=False)
    pages = []
    for index, page in enumerate(reader.pages[:100], start=1):
        page_text = page.extract_text() or ""
        if page_text.strip():
            pages.append(f"[Страница {index}]\n{page_text.strip()}")
    return "\n\n".join(pages)


def _extract_docx(data: bytes) -> str:
    from docx import Document

    document = Document(BytesIO(data))
    parts: list[str] = []
    for paragraph in document.paragraphs:
        if paragraph.text.strip():
            parts.append(paragraph.text.strip())
    for table_index, table in enumerate(document.tables, start=1):
        parts.append(f"[Таблица {table_index}]")
        for row in table.rows:
            parts.append(" | ".join(cell.text.strip().replace("\n", " / ") for cell in row.cells))
    return "\n".join(parts)


def _extract_pptx(data: bytes) -> str:
    from pptx import Presentation

    presentation = Presentation(BytesIO(data))
    parts: list[str] = []
    for index, slide in enumerate(presentation.slides, start=1):
        parts.append(f"[Слайд {index}]")
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False) and shape.text.strip():
                parts.append(shape.text.strip())
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    parts.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(parts)


def _extract_xlsx(data: bytes) -> str:
    from openpyxl import load_workbook

    workbook = load_workbook(BytesIO(data), read_only=True, data_only=True)
    parts: list[str] = []
    try:
        for sheet in workbook.worksheets[:20]:
            parts.append(f"[Лист: {sheet.title}]")
            for row_count, row in enumerate(sheet.iter_rows(values_only=True), start=1):
                values = [str(value) for value in row if value is not None]
                if values:
                    parts.append(" | ".join(values[:40]))
                if row_count >= 500:
                    parts.append("[Остальные строки листа пропущены по лимиту]")
                    break
    finally:
        workbook.close()
    return "\n".join(parts)


def _safe_archive_text(data: bytes) -> str:
    parts: list[str] = ["Содержимое ZIP-архива (только текстовые исходники/документы):"]
    total_bytes = 0
    accepted = 0
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                if accepted >= MAX_ARCHIVE_MEMBERS or total_bytes >= MAX_ARCHIVE_TOTAL_BYTES:
                    parts.append("[Остальные файлы архива пропущены по лимиту количества/размера]")
                    break
                member_path = PurePosixPath(info.filename.replace("\\", "/"))
                if member_path.is_absolute() or ".." in member_path.parts or info.file_size < 0:
                    continue
                suffix = member_path.suffix.lower()
                if suffix not in TEXT_EXTENSIONS:
                    continue
                if info.file_size > MAX_ARCHIVE_MEMBER_BYTES:
                    continue
                if total_bytes + info.file_size > MAX_ARCHIVE_TOTAL_BYTES:
                    parts.append("[Остальные файлы архива пропущены по лимиту общего размера]")
                    break
                member_data = archive.read(info)
                total_bytes += len(member_data)
                accepted += 1
                parts.append(
                    f"\n--- Файл: {member_path.as_posix()} ---\n{_decode_text(member_data)}"
                )
    except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
        raise ValueError("Не удалось прочитать ZIP-архив. Проверь, что файл не повреждён.") from exc
    if not accepted:
        parts.append("[В архиве не найдены поддерживаемые текстовые исходники или документы.] ")
    return "\n".join(parts)


def _sniff_file_type(data: bytes) -> tuple[str, str] | None:
    """Detect common formats from file signatures, not the server's MIME header."""
    if b"%PDF-" in data[:1024]:
        return ".pdf", "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg", "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp", "image/webp"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif", "image/gif"
    if data.startswith(b"BM"):
        return ".bmp", "image/bmp"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return ".tiff", "image/tiff"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(BytesIO(data)) as archive:
                names = set(archive.namelist())
            if "word/document.xml" in names and "[Content_Types].xml" in names:
                return (
                    ".docx",
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            if "ppt/presentation.xml" in names and "[Content_Types].xml" in names:
                return (
                    ".pptx",
                    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                )
            if "xl/workbook.xml" in names and "[Content_Types].xml" in names:
                return (
                    ".xlsx",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
        except (OSError, zipfile.BadZipFile):
            pass
        return ".zip", "application/zip"
    return None


def analyze_attachment(
    filename: str, declared_content_type: str | None, data: bytes
) -> AttachmentAnalysis:
    """Extract searchable text and classify attachment content type."""
    filename = safe_filename(filename)
    extension = Path(filename).suffix.lower()
    content_type = guess_content_type(filename, declared_content_type)
    detected = _sniff_file_type(data) if data else None
    if detected:
        extension, content_type = detected
    if extension in {"", ".bin", ".dat"}:
        extension = {
            "application/pdf": ".pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
            "application/zip": ".zip",
            "image/png": ".png",
            "image/jpeg": ".jpg",
            "image/webp": ".webp",
            "image/gif": ".gif",
            "image/bmp": ".bmp",
            "image/tiff": ".tiff",
        }.get(content_type, "")

    if not data:
        return AttachmentAnalysis(content_type, "error", None, "Файл пустой.")

    try:
        if extension == ".pdf" or content_type == "application/pdf":
            text = _trim_text(_extract_pdf(data))
            return AttachmentAnalysis(
                content_type,
                "extracted" if text else "empty",
                text or None,
            )
        if extension == ".docx":
            _validate_office_archive(data)
            text = _trim_text(_extract_docx(data))
            return AttachmentAnalysis(content_type, "extracted" if text else "empty", text or None)
        if extension == ".pptx":
            _validate_office_archive(data)
            text = _trim_text(_extract_pptx(data))
            return AttachmentAnalysis(content_type, "extracted" if text else "empty", text or None)
        if extension == ".xlsx":
            _validate_office_archive(data)
            text = _trim_text(_extract_xlsx(data))
            return AttachmentAnalysis(content_type, "extracted" if text else "empty", text or None)
        if extension in IMAGE_EXTENSIONS or content_type.startswith("image/"):
            return AttachmentAnalysis(
                content_type if content_type.startswith("image/") else "image/jpeg",
                "image",
                None,
            )
        if extension in TEXT_EXTENSIONS:
            text = _decode_text(data)
            if extension in {".html", ".htm"}:
                parser = _HTMLTextParser()
                parser.feed(text)
                text = html.unescape("\n".join(parser.parts))
            text = _trim_text(text)
            return AttachmentAnalysis(content_type, "extracted" if text else "empty", text or None)
        if extension == ".zip":
            text = _trim_text(_safe_archive_text(data))
            if "не найдены поддерживаемые текстовые исходники" in text.lower():
                return AttachmentAnalysis(content_type, "empty", None)
            return AttachmentAnalysis(content_type, "extracted", text)
    except Exception:  # noqa: BLE001 — intentional boundary to avoid leaking parser internals
        return AttachmentAnalysis(
            content_type,
            "error",
            None,
            f"Не удалось извлечь текст из файла {filename}. Можно скачать его и проверить вручную.",
        )

    return AttachmentAnalysis(
        content_type,
        "unsupported",
        None,
        f"Формат {extension or content_type} пока нельзя прочитать автоматически. Сохрани файл как PDF, DOCX, TXT, ZIP или изображение.",
    )
