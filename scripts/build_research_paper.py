"""Render the frozen portfolio manuscript to a consistently formatted PDF."""
import argparse
import html
import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
GREEN = colors.HexColor("#153f38")
INK = colors.HexColor("#263b38")
MUTED = colors.HexColor("#4f645d")
W = A4[0] - 100
STYLES = {
    "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=26,
                            leading=30, textColor=GREEN, spaceAfter=15),
    "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=17,
                         leading=21, textColor=GREEN, spaceAfter=11),
    "h3": ParagraphStyle("h3", fontName="Helvetica-Bold", fontSize=12,
                         leading=15, textColor=GREEN, spaceBefore=5, spaceAfter=6),
    "body": ParagraphStyle("body", fontName="Helvetica", fontSize=10.4,
                           leading=14.1, textColor=INK, spaceAfter=8),
    "caption": ParagraphStyle("caption", fontName="Helvetica-Oblique", fontSize=9,
                              leading=11.8, textColor=MUTED, spaceAfter=9, spaceBefore=4),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=9.0,
                           leading=11.4, textColor=INK),
    "headcell": ParagraphStyle("headcell", fontName="Helvetica-Bold", fontSize=9,
                               leading=11.4, textColor=colors.white),
}


def inline(text):
    text = text.translate(str.maketrans({"–":"-", "—":"-", "−":"-", "’":"'", "‘":"'", "“":'"', "”":'"', "·":" | ", "×":"x"}))
    text = html.escape(text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<link href="\2" color="#16695c">\1</link>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*", r"<i>\1</i>", text)
    return text


def table(rows):
    header = rows[0]
    widths = {
        "Dataset": [.24,.29,.47],
        "Phase": [.17,.39,.44],
        "Horizon": [.15,.20,.20,.16,.29] if header[1] == "Last value MAE" else [.13,.38,.16,.17,.16],
        "Transformation": [.25,.37,.38],
        "Modeled quantity": [.64,.36],
        "Market": [.55,.45],
        "Record": [.54,.46],
    }[header[0]]
    cells = [[Paragraph(inline(v), STYLES["headcell" if i == 0 else "cell"])
              for v in row] for i,row in enumerate(rows)]
    out = Table(cells, colWidths=[W*x for x in widths], repeatRows=1, hAlign="LEFT")
    out.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), GREEN),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.HexColor("#edf3ef"), colors.white]),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("LEFTPADDING", (0,0), (-1,-1), 7),
        ("RIGHTPADDING", (0,0), (-1,-1), 7),
        ("TOPPADDING", (0,0), (-1,-1), 4.5),
        ("BOTTOMPADDING", (0,0), (-1,-1), 4.5),
        ("LINEBELOW", (0,-1), (-1,-1), .6, colors.HexColor("#d0ded6")),
    ]))
    return out


def render(source, dest):
    lines = source.read_text(encoding="utf-8").splitlines()
    flow = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        i += 1
        if not line:
            continue
        if line == "<!-- pagebreak -->":
            flow.append(PageBreak())
        elif line.startswith("|"):
            rows = []
            while True:
                fields = [v.strip() for v in line.strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", x) for x in fields):
                    rows.append(fields)
                if i == len(lines) or not lines[i].startswith("|"):
                    break
                line = lines[i]
                i += 1
            flow.extend([table(rows), Spacer(1,8)])
        elif line.startswith("!["):
            path = re.fullmatch(r"!\[[^\]]+\]\(([^)]+)\)", line)[1]
            img = Image(str(source.parent/path))
            max_width = W if "heldout" not in path else W*.88
            scale = min(max_width/img.imageWidth, 224/img.imageHeight)
            img.drawWidth, img.drawHeight = img.imageWidth*scale, img.imageHeight*scale
            img.hAlign = "CENTER"
            flow.append(img)
        elif line.startswith("# "):
            flow.append(Paragraph(inline(line[2:]),STYLES["title"]))
        elif line.startswith("## "):
            flow.append(Paragraph(inline(line[3:]),STYLES["h2"]))
        elif line.startswith("### "):
            flow.append(Paragraph(inline(line[4:]),STYLES["h3"]))
        elif line.startswith("*Figure") or line.startswith("*Table"):
            flow.append(Paragraph(inline(line),STYLES["caption"]))
        else:
            flow.append(Paragraph(inline(line),STYLES["body"]))

    def decorate(canvas, doc):
        canvas.saveState()
        page_w,page_h = A4
        canvas.setStrokeColor(colors.HexColor("#d0ded6"))
        canvas.line(50,page_h-34,page_w-50,page_h-34)
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica",8)
        canvas.drawString(50,page_h-27,"FLEMISH PIG PRICE BRIEF  |  PORTFOLIO RESEARCH")
        canvas.line(50,36,page_w-50,36)
        canvas.drawString(50,23,"Archived evidence  |  December 2026  |  martinsato/flemish-pig-brief")
        canvas.drawRightString(page_w-50,23,str(doc.page))
        canvas.restoreState()

    dest.parent.mkdir(parents=True,exist_ok=True)
    doc = SimpleDocTemplate(str(dest), pagesize=A4, leftMargin=50, rightMargin=50,
                            topMargin=49, bottomMargin=49, title="Belgian pig prices, feed-grain purchasing power and forecast reliability",
                            author="Flemish Pig Price Brief", invariant=1)
    doc.build(flow,onFirstPage=decorate,onLaterPages=decorate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=ROOT/"docs/flemish_pig_market_research.pdf")
    args = parser.parse_args()
    render(ROOT/"docs/research_paper.md",args.out)
    print(f"Rendered {args.out}")
