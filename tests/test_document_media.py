from pathlib import Path

import pymupdf
import pytest

from app import create_app
from app.services.document_service import extract_text
from app.services.report_service import text_pdf


def test_scanned_pdf_uses_local_tessdata(monkeypatch):
    monkeypatch.delenv("TESSDATA_PREFIX", raising=False)
    app = create_app({"TESTING": True, "SECRET_KEY": "test-only"})
    if not (Path(app.instance_path) / "tessdata" / "eng.traineddata").is_file():
        pytest.skip("Install the local English Tesseract language data to run this OCR test.")
    with pymupdf.open() as source, pymupdf.open() as scan:
        page = source.new_page()
        page.insert_text((45, 70), "StudySpark scanned notes", fontsize=24)
        scan.new_page().insert_image(page.rect, pixmap=page.get_pixmap(dpi=150))
        assert not scan[0].get_text()
        with app.app_context():
            assert extract_text("scan.pdf", scan.tobytes()) == "StudySpark scanned notes"


def test_tamil_pdf_preserves_logical_text_across_pages():
    sample = "\u0ba4\u0bae\u0bbf\u0bb4\u0bcd \u0bae\u0bca\u0bb4\u0bbf"
    paragraphs = [f"{index}. {sample}" for index in range(60)]
    with pymupdf.open(stream=text_pdf("Study Notes", "\n".join(paragraphs)).getvalue()) as pdf:
        assert len(pdf) > 1
        assert any("Noto Sans Tamil" in font[3] for font in pdf[0].get_fonts())
        copied = "".join(page.get_text() for page in pdf).splitlines()
        assert copied == ["StudySpark", "Study Notes", *paragraphs]
