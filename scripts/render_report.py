"""Render the checked-in research note and talk outline as simple PDFs."""

from html import escape
from pathlib import Path
import re


def _inline(text):
    text = escape(text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    return re.sub(r"`([^`]+)`", r'<font name="Courier">\1</font>', text)


def render_markdown(source, destination, *, slides=False):
    import reportlab
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Preformatted
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    source, destination = Path(source), Path(destination)
    # Embed the bundled fonts so the exported note does not depend on a reader's
    # substitution for the standard PDF fonts.
    fonts = Path(reportlab.__file__).parent / "fonts"
    for name, file in (("ResearchSans", "Vera.ttf"), ("ResearchSans-Bold", "VeraBd.ttf"),
                       ("ResearchSans-Italic", "VeraIt.ttf"), ("ResearchSans-BoldItalic", "VeraBI.ttf")):
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(fonts / file)))
    pdfmetrics.registerFontFamily("ResearchSans", normal="ResearchSans", bold="ResearchSans-Bold",
                                  italic="ResearchSans-Italic", boldItalic="ResearchSans-BoldItalic")
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Body", fontName="ResearchSans", fontSize=16 if slides else 10.2,
                              leading=23 if slides else 14, textColor=colors.HexColor("#24303a"), spaceAfter=9))
    styles["Title"].fontName = "ResearchSans-Bold"; styles["Title"].fontSize = 25 if slides else 22
    styles["Title"].leading = 30 if slides else 27
    styles["Heading2"].fontName = "ResearchSans-Bold"
    styles["Heading2"].fontSize = 22 if slides else 14; styles["Heading2"].leading = 27 if slides else 18
    styles["Heading2"].spaceBefore = 14; styles["Heading2"].spaceAfter = 10
    page = landscape(A4) if slides else A4
    doc = SimpleDocTemplate(str(destination), pagesize=page, rightMargin=50, leftMargin=50, topMargin=44, bottomMargin=42,
                            title="Adaptive Event VO — research note" if not slides else "Adaptive Event VO — research presentation",
                            author="Arya Upadhyay")
    story, paragraph, code, in_code, section_count = [], [], [], False, 0
    def flush():
        if paragraph:
            story.append(Paragraph(_inline(" ".join(paragraph)), styles["Body"]))
            paragraph.clear()
    for line in source.read_text().splitlines():
        if line.startswith("```"):
            flush()
            if in_code:
                story.append(Preformatted("\n".join(code), styles["Code"])); code.clear()
            in_code = not in_code
            continue
        if in_code:
            code.append(line); continue
        if line.startswith("## "):
            flush()
            if slides and section_count:
                story.append(PageBreak())
            story.append(Paragraph(_inline(line[3:]), styles["Heading2"]))
            section_count += 1
        elif line.startswith("# "):
            flush()
            if not slides:
                story.append(Paragraph(_inline(line[2:]), styles["Title"]))
        elif line.startswith("!["):
            flush()
            match = re.fullmatch(r"!\[([^\]]*)\]\(([^)]+)\)", line)
            if not match:
                raise ValueError("invalid report image")
            path = (source.parent / match[2]).resolve()
            image = Image(str(path))
            max_width, max_height = page[0] - 100, 260 if slides else 315
            factor = min(max_width / image.imageWidth, max_height / image.imageHeight)
            image.drawWidth, image.drawHeight = image.imageWidth * factor, image.imageHeight * factor
            block = [Spacer(1, 8), image, Spacer(1, 6)]
            if not slides:
                block.append(Paragraph(_inline(match[1]), styles["Body"]))
            story.append(KeepTogether(block))
        elif line.startswith("- "):
            flush(); story.append(Paragraph("• " + _inline(line[2:]), styles["Body"]))
        elif not line.strip():
            flush()
        else:
            paragraph.append(line.strip())
    flush()
    if in_code:
        raise ValueError("unclosed code block in research note")
    def footer(canvas, document):
        canvas.setFont("ResearchSans", 8)
        canvas.setFillColor(colors.HexColor("#67737d"))
        canvas.drawString(50, 24, "Adaptive Event VO · technical report · v0.9.0")
        canvas.drawRightString(page[0] - 50, 24, str(document.page))
    destination.parent.mkdir(parents=True, exist_ok=True)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path); parser.add_argument("output", type=Path)
    parser.add_argument("--slides", action="store_true")
    args = parser.parse_args()
    render_markdown(args.source, args.output, slides=args.slides)
