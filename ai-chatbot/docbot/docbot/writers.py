"""Write made-up demo documents as PDF, Word, Markdown or HTML.

Only the demos' make_sample_data.py scripts use this. A document is a dict:

    {"file": "returns.pdf", "title": "Returns and refunds", "updated": "1 October 2026",
     "sections": [("Return window", ["Paragraph.", ["list item", "list item"],
                                     {"table": [["Header", "Header"], ["cell", "cell"]]}])]}

A block inside a section is a paragraph (str), a bullet list (list) or a table (dict).
PDF needs reportlab (`pip install reportlab`), loaded only when a PDF is written.
"""

from __future__ import annotations

import html
from pathlib import Path


def _blocks(doc: dict):
    for heading, blocks in doc["sections"]:
        yield heading, blocks


def write_markdown(doc: dict, path: Path):
    out = [f"# {doc['title']}", ""]
    if doc.get("updated"):
        out += [f"Last updated: {doc['updated']}", ""]
    for heading, blocks in _blocks(doc):
        out += [f"## {heading}", ""]
        for b in blocks:
            if isinstance(b, str):
                out += [b, ""]
            elif isinstance(b, list):
                out += [f"- {item}" for item in b] + [""]
            else:
                rows = b["table"]
                out.append("| " + " | ".join(rows[0]) + " |")
                out.append("|" + "---|" * len(rows[0]))
                out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
                out.append("")
    path.write_text("\n".join(out), encoding="utf-8")


def write_html(doc: dict, path: Path, company: str = ""):
    e = html.escape
    parts = [
        "<!doctype html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
        f"<title>{e(doc['title'])}{' | ' + e(company) if company else ''}</title>",
        "</head>", "<body>",
        f'<nav><a href="/">{e(company)}</a> / Help centre</nav>' if company else "",
        "<main>", f"<h1>{e(doc['title'])}</h1>",
    ]
    if doc.get("updated"):
        parts.append(f"<p><small>Last updated: {e(doc['updated'])}</small></p>")
    for heading, blocks in _blocks(doc):
        parts.append(f"<h2>{e(heading)}</h2>")
        for b in blocks:
            if isinstance(b, str):
                parts.append(f"<p>{e(b)}</p>")
            elif isinstance(b, list):
                parts.append("<ul>" + "".join(f"<li>{e(i)}</li>" for i in b) + "</ul>")
            else:
                rows = b["table"]
                head = "".join(f"<th>{e(c)}</th>" for c in rows[0])
                body = "".join("<tr>" + "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
                parts.append(f"<table><tr>{head}</tr>{body}</table>")
    parts += ["</main>", f"<footer>{e(company)}</footer>" if company else "", "</body>", "</html>"]
    path.write_text("\n".join(p for p in parts if p), encoding="utf-8")


def write_docx(doc: dict, path: Path):
    from docx import Document
    from docx.shared import Pt

    d = Document()
    d.styles["Normal"].font.size = Pt(11)
    d.add_heading(doc["title"], 0)
    if doc.get("updated"):
        d.add_paragraph(f"Last updated: {doc['updated']}")
    for heading, blocks in _blocks(doc):
        d.add_heading(heading, 1)
        for b in blocks:
            if isinstance(b, str):
                d.add_paragraph(b)
            elif isinstance(b, list):
                for item in b:
                    d.add_paragraph(item, style="List Bullet")
            else:
                rows = b["table"]
                t = d.add_table(rows=len(rows), cols=len(rows[0]))
                t.style = "Table Grid"
                for i, r in enumerate(rows):
                    for j, c in enumerate(r):
                        t.cell(i, j).text = c
                d.add_paragraph("")
    d.core_properties.title = doc["title"]
    d.save(str(path))


def write_pdf(doc: dict, path: Path, company: str = ""):
    from reportlab import rl_config
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    rl_config.invariant = 1  # same input -> byte-identical PDF (no timestamps)
    e = html.escape
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=10.5, leading=15, spaceAfter=7)
    title = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=22, leading=27, spaceAfter=6)
    h2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=14, leading=18, spaceBefore=10, spaceAfter=6)
    small = ParagraphStyle("small", parent=body, fontSize=9, textColor=colors.grey)

    story = [Paragraph(e(doc["title"]), title)]
    if doc.get("updated"):
        story.append(Paragraph(e(f"{company} · Last updated: {doc['updated']}" if company else doc["updated"]), small))
    story.append(Spacer(1, 4 * mm))
    for heading, blocks in _blocks(doc):
        story.append(Paragraph(e(heading), h2))
        for b in blocks:
            if isinstance(b, str):
                story.append(Paragraph(e(b), body))
            elif isinstance(b, list):
                story.append(ListFlowable([ListItem(Paragraph(e(i), body), leftIndent=12) for i in b],
                                          bulletType="bullet", leftIndent=14))
            else:
                rows = [[Paragraph(e(c), body) for c in r] for r in b["table"]]
                t = Table(rows, hAlign="LEFT", colWidths=[170 / len(rows[0]) * mm] * len(rows[0]))
                t.setStyle(TableStyle([
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8f1ec")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]))
                story += [t, Spacer(1, 4 * mm)]

    def footer(canvas, pdf):
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawString(20 * mm, 12 * mm, f"{company} · {doc['title']}")
        canvas.drawRightString(190 * mm, 12 * mm, f"Page {pdf.page}")

    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                      topMargin=20 * mm, bottomMargin=22 * mm, title=doc["title"]).build(
        story, onFirstPage=footer, onLaterPages=footer)


def write_document(doc: dict, folder: Path, company: str = "") -> Path:
    path = Path(folder) / doc["file"]
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        write_pdf(doc, path, company)
    elif suffix == ".docx":
        write_docx(doc, path)
    elif suffix in (".md", ".markdown"):
        write_markdown(doc, path)
    elif suffix in (".html", ".htm"):
        write_html(doc, path, company)
    else:
        raise ValueError(f"Can't write {suffix} files")
    return path
