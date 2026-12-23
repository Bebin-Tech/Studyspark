import io
import os
import zipfile
from pathlib import Path

import pymupdf
from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from flask import current_app, has_app_context
from lxml.etree import XMLSyntaxError

MAX_TEXT = 500_000


def extract_text(filename, original):
    extension = Path(filename).suffix.lower()
    if extension not in {".txt", ".docx", ".pdf"}:
        raise ValueError("Upload a PDF, DOCX, or TXT file.")
    try:
        if extension == ".txt":
            text = original.decode("utf-8-sig")
            if "\x00" in text:
                raise ValueError("Use a plain UTF-8 text file.")
        elif extension == ".docx":
            with zipfile.ZipFile(io.BytesIO(original)) as archive:
                if sum(item.file_size for item in archive.infolist()) > 40 * 1024 * 1024:
                    raise ValueError("The expanded DOCX is too large.")
            doc = Document(io.BytesIO(original))
            paragraphs = [paragraph.text for paragraph in doc.paragraphs]
            paragraphs.extend(" | ".join(cell.text for cell in row.cells) for table in doc.tables for row in table.rows)
            text = "\n".join(paragraphs)
        else:
            with pymupdf.open(stream=original, filetype="pdf") as pdf:
                if not pdf.is_pdf:
                    raise ValueError("Choose a valid PDF file.")
                if pdf.needs_pass or len(pdf) > 100:
                    raise ValueError("Use an unlocked PDF with at most 100 pages.")
                pages = []
                tessdata = os.environ.get("TESSDATA_PREFIX")
                if not tessdata and has_app_context():
                    local_data = Path(current_app.instance_path) / "tessdata"
                    if (local_data / "eng.traineddata").is_file():
                        tessdata = str(local_data)
                if not tessdata:
                    bundled = Path(__file__).resolve().parents[1] / "ocr"
                    if (bundled / "eng.traineddata").is_file():
                        tessdata = str(bundled)
                for page in pdf:
                    page_text = page.get_text()
                    if not page_text.strip() and tessdata:
                        page_text = page.get_text(textpage=page.get_textpage_ocr(dpi=150, full=True, tessdata=tessdata))
                    pages.append(page_text)
                text = "\n".join(pages)
    except (UnicodeError, OSError, RuntimeError, zipfile.BadZipFile,
            ValueError, KeyError, PackageNotFoundError, XMLSyntaxError) as exc:
        raise ValueError("The document could not be read. Check its format and size.") from exc
    text = text.strip()
    if not text or len(text) > MAX_TEXT:
        raise ValueError("The document must contain between 1 and 500,000 readable characters.")
    return text
