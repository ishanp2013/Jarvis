"""Builds a finished Word document (reports, study notes, revision sheets, summaries)."""
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

from . import plain, rows, texts

NAVY, MUTED = RGBColor(0x1B, 0x2A, 0x41), RGBColor(0x6B, 0x72, 0x80)


def build(doc, path, images=None):
    """doc: {'title', 'subtitle', 'sections': [{'heading', 'paragraphs': [], 'bullets': [], 'table': {'columns', 'rows'}}],
    'sources': [{'title', 'url'}]}; images: {section index: {'path', 'credit'}}."""
    images = images or {}
    d = Document()
    st = d.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(11.5)
    for name, size in (("Title", 26), ("Heading 1", 16), ("Heading 2", 13)):
        d.styles[name].font.color.rgb = NAVY
        d.styles[name].font.size = Pt(size)
    d.add_heading(plain(doc.get("title")) or "Document", 0)
    if subtitle := plain(doc.get("subtitle")):
        p = d.add_paragraph(subtitle)
        p.runs[0].italic = True
        p.runs[0].font.color.rgb = MUTED
    for i, sec in enumerate(doc.get("sections", [])):
        if heading := plain(sec.get("heading")):
            d.add_heading(heading, 1)
        for para in texts(sec.get("paragraphs")):
            d.add_paragraph(para)
        for b in texts(sec.get("bullets")):
            d.add_paragraph(b, style="List Bullet")
        t = sec.get("table") if isinstance(sec.get("table"), dict) else {}
        columns = t.get("columns") if isinstance(t.get("columns"), list) else []
        if columns and (body := rows(t.get("rows"), columns)):
            table = d.add_table(rows=1, cols=len(columns))
            table.style = "Light Grid Accent 1"
            for c, name in enumerate(columns):
                table.rows[0].cells[c].text = plain(name)
            for row in body[:40]:
                cells = table.add_row().cells
                for c, v in enumerate(row[:len(columns)]):
                    cells[c].text = str(v)
        if img := images.get(i):
            d.add_picture(img["path"], width=Pt(380))
            d.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
            cap = d.add_paragraph(img["credit"])
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cap.runs[0].font.size, cap.runs[0].font.color.rgb = Pt(8), MUTED
    if doc.get("sources"):
        d.add_heading("Sources", 1)
        for s in doc["sources"]:
            d.add_paragraph(plain(f"{s.get('title', '')}: {s.get('url', '')}"), style="List Number")
    d.save(path)
    return len(doc.get("sections", []))


def check(path):
    d = Document(path)
    words = sum(len(p.text.split()) for p in d.paragraphs) + sum(
        len(c.text.split()) for t in d.tables for r in t.rows for c in r.cells)
    return {"paragraphs": len(d.paragraphs), "words": words, "headings": sum(p.style.name.startswith("Heading") for p in d.paragraphs)}
