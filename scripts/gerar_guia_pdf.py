from __future__ import annotations

import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    PageTemplate,
    Paragraph,
    Preformatted,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "GUIA_TECNICO_FUNCIONAL.md"
OUTPUT = ROOT / "output" / "pdf" / "guia_tecnico_funcional.pdf"
SUBTITLE = "Documentação descritiva da arquitetura, operação e regras de negócio"


def inline(text: str) -> str:
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`(.+?)`", r"<font name='Courier'>\1</font>", text)
    text = re.sub(r"\[(.+?)\]\((.+?)\)", r"\1 (\2)", text)
    return text.replace("—", "-").replace("–", "-").replace("‑", "-")


def decorate(canvas, doc):
    canvas.saveState()
    w, h = A4
    canvas.setStrokeColor(colors.HexColor("#D9E1EC"))
    canvas.line(18 * mm, h - 15 * mm, w - 18 * mm, h - 15 * mm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#53657D"))
    canvas.drawString(18 * mm, h - 12 * mm, "SIMETRIO CAPITAL | GUIA DO PROJETO")
    canvas.drawRightString(w - 18 * mm, 11 * mm, f"{doc.page}")
    canvas.restoreState()


def build_story():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="CoverTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=23, leading=28, textColor=colors.HexColor("#102A43"), alignment=TA_CENTER, spaceAfter=8))
    styles.add(ParagraphStyle(name="Subtitle", parent=styles["Normal"], fontName="Helvetica", fontSize=11, leading=15, textColor=colors.HexColor("#526777"), alignment=TA_CENTER, spaceAfter=16))
    styles.add(ParagraphStyle(name="H1x", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=16, leading=20, textColor=colors.HexColor("#102A43"), spaceBefore=13, spaceAfter=7, keepWithNext=True))
    styles.add(ParagraphStyle(name="H2x", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=colors.HexColor("#167D82"), spaceBefore=9, spaceAfter=4, keepWithNext=True))
    styles.add(ParagraphStyle(name="Bodyx", parent=styles["BodyText"], fontName="Helvetica", fontSize=9.3, leading=13, textColor=colors.HexColor("#243B53"), spaceAfter=6))
    styles.add(ParagraphStyle(name="Bulletx", parent=styles["Bodyx"], leftIndent=14, firstLineIndent=-8, spaceAfter=3))
    styles.add(ParagraphStyle(name="TableHead", parent=styles["Bodyx"], fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=colors.white, spaceAfter=0))
    styles.add(ParagraphStyle(name="TableBody", parent=styles["Bodyx"], fontSize=7.8, leading=10, spaceAfter=0))
    styles.add(ParagraphStyle(name="Codex", parent=styles["Code"], fontName="Courier", fontSize=7.4, leading=10, backColor=colors.HexColor("#F1F4F8"), borderColor=colors.HexColor("#D9E1EC"), borderWidth=0.5, borderPadding=6, spaceBefore=3, spaceAfter=7))

    lines = SOURCE.read_text(encoding="utf-8").splitlines()
    story = [Spacer(1, 12 * mm)]
    first_h1 = True
    in_code = False
    code_lines = []
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if line.startswith("```"):
            if in_code:
                story.append(Preformatted("\n".join(code_lines), styles["Codex"], maxLineLength=100))
                code_lines = []
                in_code = False
            else:
                in_code = True
            i += 1
            continue
        if in_code:
            code_lines.append(line)
            i += 1
            continue
        if not line.strip():
            i += 1
            continue
        if line.startswith("| "):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [cell.strip() for cell in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            if rows:
                data = [[Paragraph(inline(c), styles["TableHead"] if ri == 0 else styles["TableBody"]) for c in row] for ri, row in enumerate(rows)]
                widths = [44 * mm, 126 * mm] if len(rows[0]) == 2 else [170 * mm / len(rows[0])] * len(rows[0])
                t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
                t.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17324D")),
                    ("BACKGROUND", (0, 1), (-1, -1), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D9E1EC")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]))
                story += [t, Spacer(1, 5)]
            continue
        if line.startswith("# "):
            title = inline(line[2:])
            if first_h1:
                story += [Paragraph(title, styles["CoverTitle"]), Paragraph(SUBTITLE, styles["Subtitle"]), Spacer(1, 4 * mm)]
                first_h1 = False
            else:
                story.append(Paragraph(title, styles["H1x"]))
        elif line.startswith("## "):
            story.append(Paragraph(inline(line[3:]), styles["H1x"]))
        elif line.startswith("### "):
            story.append(Paragraph(inline(line[4:]), styles["H2x"]))
        elif re.match(r"^\d+\.\s", line):
            story.append(Paragraph(inline(re.sub(r"^\d+\.\s", "", line)), styles["Bulletx"], bulletText=re.match(r"^(\d+)\.", line).group(1) + "."))
        elif line.startswith("- "):
            story.append(Paragraph(inline(line[2:]), styles["Bulletx"], bulletText="•"))
        else:
            story.append(Paragraph(inline(line), styles["Bodyx"]))
        i += 1
    return story


def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc = BaseDocTemplate(str(OUTPUT), pagesize=A4, rightMargin=20 * mm, leftMargin=20 * mm, topMargin=22 * mm, bottomMargin=18 * mm, title="Guia técnico e funcional - Simetrio Capital", author="Simetrio Capital")
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="normal")
    doc.addPageTemplates([PageTemplate(id="main", frames=[frame], onPage=decorate)])
    doc.build(build_story())
    print(OUTPUT)


if __name__ == "__main__":
    main()
