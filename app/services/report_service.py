from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import pymupdf
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate


def text_pdf(title, body):
    if any("\u0b80" <= character <= "\u0bff" for character in title + body):
        return tamil_pdf(title, body)
    output = BytesIO()
    styles = getSampleStyleSheet()
    elements = [Paragraph("StudySpark", styles["Heading2"]), Paragraph(escape(title), styles["Title"])]
    elements.extend(Paragraph(escape(line), styles["BodyText"]) for line in body.splitlines() if line.strip())
    SimpleDocTemplate(output, pagesize=A4, title=title).build(elements)
    output.seek(0)
    return output


def tamil_pdf(title, body):
    output = BytesIO()
    paragraphs = "".join(f"<p>{escape(line)}</p>" for line in body.splitlines() if line.strip())
    fonts = Path(__file__).resolve().parents[1] / "static" / "fonts"
    css = """
        @font-face { font-family: Tamil; src: url(NotoSansTamil.ttf); }
        body { font-family: Tamil, sans-serif; }
    """
    story = pymupdf.Story(
        html=f'<h2>StudySpark</h2><h1>{escape(title)}</h1><div lang="ta">{paragraphs}</div>',
        user_css=css, archive=pymupdf.Archive(str(fonts)),
    )
    page = pymupdf.paper_rect("a4")
    area = page + (42, 42, -42, -42)
    with pymupdf.DocumentWriter(output) as writer:
        more = True
        while more:
            device = writer.begin_page(page)
            more, _ = story.place(area)
            story.draw(device)
            writer.end_page()
    output.seek(0)
    return output
