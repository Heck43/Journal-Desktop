import zipfile
from io import BytesIO

from core.file_ingest import analyze_attachment, safe_filename


def test_text_code_attachment_is_extracted():
    result = analyze_attachment(
        "Main.java",
        "text/x-java-source",
        b"public class Main { public static void main(String[] args) {} }",
    )
    assert result.extraction_status == "extracted"
    assert "public class Main" in (result.extracted_text or "")


def test_image_is_recognized_without_text_extraction():
    result = analyze_attachment("scan.png", "image/png", b"not-a-real-png-but-binary-data")
    assert result.extraction_status == "image"
    assert result.extracted_text is None
    assert result.content_type == "image/png"


def test_zip_reads_safe_text_members_without_extracting_paths():
    payload = BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        archive.writestr("src/Main.java", "public class Main {}")
        archive.writestr("../outside.java", "DO NOT INCLUDE")
    result = analyze_attachment("starter.zip", "application/zip", payload.getvalue())
    assert result.extraction_status == "extracted"
    assert "public class Main" in (result.extracted_text or "")
    assert "DO NOT INCLUDE" not in (result.extracted_text or "")


def test_safe_filename_strips_traversal_and_controlled_paths():
    assert safe_filename("../../private/folder/Task.pdf") == "Task.pdf"
    assert safe_filename("C:\\Users\\student\\Main.java") == "Main.java"


def test_extensionless_pdf_is_recognized_from_content_type():
    result = analyze_attachment("attachment.bin", "application/pdf", b"not-a-real-pdf")
    assert result.content_type == "application/pdf"
    assert result.extraction_status == "error"


def test_zip_without_supported_text_files_is_not_marked_as_readable():
    payload = BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        archive.writestr("photo.png", b"not-a-real-image")
    result = analyze_attachment("images.zip", "application/zip", payload.getvalue())
    assert result.extraction_status == "empty"
    assert result.extracted_text is None


def test_pdf_is_recognized_from_magic_bytes_when_cdn_omits_mime_type():
    result = analyze_attachment(
        "attachment.bin", "application/octet-stream", b"%PDF-1.7\nnot-a-complete-pdf"
    )
    assert result.content_type == "application/pdf"
    assert result.extraction_status == "error"


def test_image_is_recognized_from_magic_bytes_when_named_bin():
    png_signature = b"\x89PNG\r\n\x1a\n" + b"payload"
    result = analyze_attachment("download.bin", "application/octet-stream", png_signature)
    assert result.content_type == "image/png"
    assert result.extraction_status == "image"
