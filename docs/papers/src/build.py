"""Build the paper PDF from content.py.  uv run --no-project --with reportlab python build.py <out.pdf>"""
import sys
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (KeepTogether, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

import content as c

INK, MUTED, RULE, TINT = colors.HexColor("#1d2330"), colors.HexColor("#5b6475"), colors.HexColor("#c9ced8"), colors.HexColor("#eef1f6")
ACCENT = colors.HexColor("#2f5d8a")

title = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=19, leading=23, textColor=INK, spaceAfter=6)
sub = ParagraphStyle("sub", fontName="Helvetica", fontSize=9, leading=12, textColor=MUTED, spaceAfter=14)
body = ParagraphStyle("body", fontName="Times-Roman", fontSize=10.5, leading=14.2, textColor=INK, alignment=TA_LEFT,
                      spaceAfter=7)
abs_label = ParagraphStyle("al", fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=ACCENT, spaceAfter=3)
abstract = ParagraphStyle("abs", parent=body, fontName="Times-Italic", fontSize=10, leading=13.6, spaceAfter=0)
head = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=11.5, leading=15, textColor=ACCENT, spaceBefore=10,
                      spaceAfter=5, keepWithNext=1)
bullet = ParagraphStyle("b", parent=body, spaceAfter=3)
cap = ParagraphStyle("cap", fontName="Helvetica-Oblique", fontSize=8.5, leading=11, textColor=MUTED, spaceBefore=2,
                     spaceAfter=9)
cell = ParagraphStyle("cell", fontName="Helvetica", fontSize=8.8, leading=11, textColor=INK)
cellh = ParagraphStyle("cellh", parent=cell, fontName="Helvetica-Bold", textColor=colors.white)


def page(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(20 * mm, 12 * mm, c.TITLE)
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, str(doc.page))
    canvas.setStrokeColor(RULE)
    canvas.line(20 * mm, 15 * mm, A4[0] - 20 * mm, 15 * mm)
    canvas.restoreState()


def table(caption, rows):
    data = [[Paragraph(x, cellh if i == 0 else cell) for x in r] for i, r in enumerate(rows)]
    n = len(rows[0])
    widths = {3: [52 * mm, 59 * mm, 59 * mm], 4: [32 * mm, 70 * mm, 34 * mm, 34 * mm],
              5: [58 * mm, 28 * mm, 28 * mm, 28 * mm, 28 * mm]}[n]
    t = Table(data, colWidths=widths, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, TINT]),
        ("LINEBELOW", (0, -1), (-1, -1), 0.6, RULE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return KeepTogether([Spacer(1, 3), t, Paragraph(caption, cap)])


story = [Paragraph(c.TITLE, title), Paragraph(c.SUB, sub)]
abs_t = Table([[[Paragraph("ABSTRACT", abs_label), Paragraph(c.ABSTRACT, abstract)]]], colWidths=[170 * mm])
abs_t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TINT), ("LINEBEFORE", (0, 0), (0, -1), 2.5, ACCENT),
                           ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 9)]))
story += [abs_t, Spacer(1, 6)]
for b in c.BLOCKS:
    if b[0] == "h":
        story.append(Paragraph(b[1], head))
    elif b[0] == "p":
        story.append(Paragraph(b[1], body))
    elif b[0] == "b":
        story.append(ListFlowable([ListItem(Paragraph(x, bullet), leftIndent=12, value="circle") for x in b[1]],
                                  bulletType="bullet", start="•", bulletFontSize=8, leftIndent=12, bulletColor=ACCENT,
                                  spaceAfter=6))
    elif b[0] == "t":
        story.append(table(b[1], b[2]))

doc = SimpleDocTemplate(sys.argv[1], pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                        bottomMargin=20 * mm, title=c.TITLE, author="Andre van Zuydam")
doc.build(story, onFirstPage=page, onLaterPages=page)
