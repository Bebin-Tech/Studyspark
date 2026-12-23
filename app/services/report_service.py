from io import BytesIO
from pathlib import Path
from textwrap import wrap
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
    fonts = Path(__file__).resolve().parents[1] / "static" / "fonts"
    archive = pymupdf.Archive(str(fonts))
    css = """
        @font-face { font-family: Tamil; src: url(NotoSansTamil.ttf); }
        body { font-family: Tamil, sans-serif; margin: 0; }
        h1, h2, p { margin: 0 0 8pt; }
    """
    blocks = [("h2", "StudySpark"), ("h1", title)]
    for paragraph in body.splitlines():
        blocks.extend(("p", part) for part in wrap(paragraph, width=420, break_on_hyphens=False))

    output = BytesIO()
    page = pymupdf.paper_rect("a4")
    area = page + (42, 42, -42, -42)
    page_text = [[]]
    with pymupdf.DocumentWriter(output) as writer:
        device = writer.begin_page(page)
        remaining = pymupdf.Rect(area)
        for tag, text in blocks:
            story = pymupdf.Story(html=f'<{tag} lang="ta">{escape(text)}</{tag}>',
                                  user_css=css, archive=archive)
            more, bounds = story.place(remaining)
            if more:
                writer.end_page()
                device = writer.begin_page(page)
                page_text.append([])
                remaining = pymupdf.Rect(area)
                more, bounds = story.place(remaining)
            if more:
                raise ValueError("A PDF text block exceeds the page height.")
            story.draw(device)
            size = {"h1": 24, "h2": 18, "p": 12}[tag]
            page_text[-1].append((text, remaining.y0, size))
            remaining.y0 = bounds[3]
        writer.end_page()

    font_path = str(fonts / "NotoSansTamil.ttf")
    font = pymupdf.Font(fontfile=font_path)
    with pymupdf.open(stream=output.getvalue(), filetype="pdf") as rendered, pymupdf.open() as pdf:
        for rendered_page, text_blocks in zip(rendered, page_text, strict=True):
            result = pdf.new_page(width=page.width, height=page.height)
            # Keep shaping in the visible outlines and code-point order in the selectable layer.
            svg = rendered_page.get_svg_image(text_as_path=True)
            with pymupdf.open(stream=svg.encode("utf-8"), filetype="svg") as artwork:
                with pymupdf.open(stream=artwork.convert_to_pdf(), filetype="pdf") as vectors:
                    result.show_pdf_page(result.rect, vectors, 0)
            result.insert_font(fontname="NotoTamil", fontfile=font_path)
            for text, top, size in text_blocks:
                width = font.text_length(text, fontsize=size)
                selection_size = min(size, area.width * size / width) if width else size
                result.insert_text((area.x0, top + size), text, fontname="NotoTamil",
                                   fontsize=selection_size, render_mode=3)
        return BytesIO(pdf.tobytes(garbage=4, deflate=True))
