"""
Build the parser test fixture PPTX.

Run with the project venv:
    .venv/bin/python tests/core/parsers/data/_build_fixture.py

Produces:  tests/core/parsers/data/parser_test_fixture.pptx
"""

from __future__ import annotations

import struct
import zlib
from io import BytesIO
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt, Emu
from lxml import etree


# ── Colours ────────────────────────────────────────────────────────────────
PURPLE     = RGBColor(0xA1, 0x00, 0xFF)   # Accenture purple
DARK       = RGBColor(0x1A, 0x1A, 0x1A)
MUTED      = RGBColor(0x59, 0x59, 0x59)
WHITE      = RGBColor(0xFF, 0xFF, 0xFF)
TINT       = RGBColor(0xF5, 0xEF, 0xFF)   # light purple fill
HEADER_BG  = RGBColor(0xA1, 0x00, 0xFF)
ROW_ALT    = RGBColor(0xF5, 0xEF, 0xFF)


# ── PNG generator (no external deps) ───────────────────────────────────────
def _png(width: int, height: int, r: int, g: int, b: int) -> bytes:
    """Return a minimal valid solid-colour PNG as bytes."""
    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw  = b"".join(b"\x00" + bytes([r, g, b] * width) for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


# ── OOXML bullet helpers ────────────────────────────────────────────────────
def _set_bullet(para, char: str = "•", level: int = 0) -> None:
    pPr = para._p.get_or_add_pPr()
    for tag in (qn("a:buNone"), qn("a:buChar"), qn("a:buAutoNum"), qn("a:buFont")):
        for el in pPr.findall(tag):
            pPr.remove(el)
    pPr.set("lvl", str(level))
    pPr.set("indent", str(-Emu(Inches(0.25))))
    pPr.set("marL", str(Emu(Inches(0.25 + level * 0.25))))
    buFont = etree.SubElement(pPr, qn("a:buFont"))
    buFont.set("typeface", "+mj-lt")
    buChar = etree.SubElement(pPr, qn("a:buChar"))
    buChar.set("char", char)


def _set_numbered(para, level: int = 0) -> None:
    pPr = para._p.get_or_add_pPr()
    for tag in (qn("a:buNone"), qn("a:buChar"), qn("a:buAutoNum"), qn("a:buFont")):
        for el in pPr.findall(tag):
            pPr.remove(el)
    pPr.set("lvl", str(level))
    pPr.set("indent", str(-Emu(Inches(0.3))))
    pPr.set("marL", str(Emu(Inches(0.3))))
    buAutoNum = etree.SubElement(pPr, qn("a:buAutoNum"))
    buAutoNum.set("type", "arabicPeriod")


def _set_no_bullet(para) -> None:
    pPr = para._p.get_or_add_pPr()
    for tag in (qn("a:buNone"), qn("a:buChar"), qn("a:buAutoNum")):
        for el in pPr.findall(tag):
            pPr.remove(el)
    etree.SubElement(pPr, qn("a:buNone"))


# ── Run helpers ─────────────────────────────────────────────────────────────
def _run(para, text: str, bold=False, italic=False, underline=False,
         size: int = 11, color: RGBColor | None = None) -> None:
    run = para.add_run()
    run.text = text
    run.font.bold      = bold
    run.font.italic    = italic
    run.font.underline = underline
    run.font.size      = Pt(size)
    if color:
        run.font.color.rgb = color


def _para(tf, space_before: int = 0, space_after: int = 0):
    para = tf.add_paragraph()
    para.space_before = Pt(space_before)
    para.space_after  = Pt(space_after)
    _set_no_bullet(para)
    return para


# ── Table cell helpers ───────────────────────────────────────────────────────
def _cell_text(cell, text: str, bold=False, size: int = 10,
               color: RGBColor | None = None, bg: RGBColor | None = None) -> None:
    tf = cell.text_frame
    tf.word_wrap = True
    para = tf.paragraphs[0]
    run = para.add_run()
    run.text = text
    run.font.bold = bold
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = color
    if bg:
        from pptx.oxml.ns import nsmap
        tc   = cell._tc
        tcPr = tc.get_or_add_tcPr()
        solidFill = etree.SubElement(tcPr, qn("a:solidFill"))
        srgbClr   = etree.SubElement(solidFill, qn("a:srgbClr"))
        srgbClr.set("val", str(bg))


# ── Main builder ─────────────────────────────────────────────────────────────
def build() -> Path:
    out = Path(__file__).parent / "parser_test_fixture.pptx"

    prs = Presentation()
    prs.slide_width  = Inches(13.33)   # widescreen 16:9
    prs.slide_height = Inches(7.5)

    blank = prs.slide_layouts[6]       # completely blank layout
    slide = prs.slides.add_slide(blank)

    # ── TITLE ──────────────────────────────────────────────────────────────
    tb = slide.shapes.add_textbox(Inches(0.3), Inches(0.15), Inches(12.73), Inches(0.6))
    tf = tb.text_frame
    tf.word_wrap = False
    para = tf.paragraphs[0]
    _set_no_bullet(para)
    _run(para, "Enterprise Document Parser ", bold=True, size=24, color=DARK)
    _run(para, "—", bold=False, size=24, color=PURPLE)
    _run(para, " Comprehensive Test Fixture", bold=True, size=24, color=DARK)

    # ── TAGLINE ─────────────────────────────────────────────────────────────
    tb = slide.shapes.add_textbox(Inches(0.3), Inches(0.78), Inches(12.73), Inches(0.35))
    tf = tb.text_frame
    para = tf.paragraphs[0]
    _set_no_bullet(para)
    _run(para,
         "Validates: bold · italic · underline · bullets · numbered lists · "
         "real PPTX tables · embedded image · hyperlink · speaker notes",
         italic=True, size=10, color=MUTED)

    # ═══════════════════════════════════════════════════════════════════════
    # LEFT COLUMN  (x=0.3", width=5.9")
    # ═══════════════════════════════════════════════════════════════════════
    LX, LW = Inches(0.3), Inches(5.9)
    top = Inches(1.25)

    # ── Section label ───────────────────────────────────────────────────────
    tb = slide.shapes.add_textbox(LX, top, LW, Inches(0.3))
    tf = tb.text_frame
    para = tf.paragraphs[0]
    _set_no_bullet(para)
    _run(para, "① Rich Text & Inline Formatting", bold=True, underline=True,
         size=11, color=PURPLE)

    # ── Mixed-formatting paragraph ──────────────────────────────────────────
    tb = slide.shapes.add_textbox(LX, Inches(1.6), LW, Inches(0.9))
    tf = tb.text_frame
    tf.word_wrap = True
    para = tf.paragraphs[0]
    _set_no_bullet(para)
    _run(para, "This paragraph contains ", size=10)
    _run(para, "bold text", bold=True, size=10)
    _run(para, ", ", size=10)
    _run(para, "italic text", italic=True, size=10)
    _run(para, ", ", size=10)
    _run(para, "underlined text", underline=True, size=10)
    _run(para, ", and ", size=10)
    _run(para, "bold-italic combined", bold=True, italic=True, size=10, color=PURPLE)
    _run(para, " all in the same paragraph.", size=10)

    para2 = tf.add_paragraph()
    _set_no_bullet(para2)
    para2.space_before = Pt(4)
    _run(para2, "Font sizes: ", bold=True, size=10)
    _run(para2, "small(8pt) ", size=8, color=MUTED)
    _run(para2, "normal(10pt) ", size=10)
    _run(para2, "large(13pt)", size=13, color=PURPLE)

    # ── Section label ───────────────────────────────────────────────────────
    tb = slide.shapes.add_textbox(LX, Inches(2.6), LW, Inches(0.3))
    tf = tb.text_frame
    para = tf.paragraphs[0]
    _set_no_bullet(para)
    _run(para, "② Bullet List (nested)", bold=True, underline=True, size=11, color=PURPLE)

    # ── Bullet list ─────────────────────────────────────────────────────────
    bullets = [
        (0, "•", "Structural parsers read OOXML directly"),
        (1, "◦", "Fastest and lowest memory footprint"),
        (1, "◦", "No external model or GPU required"),
        (0, "•", "Vision LLM parses rendered slide images"),
        (1, "◦", "Recovers graphical text and shape-drawn tables"),
        (1, "◦", "Costs ~$0.22 per 24-slide deck on Claude Sonnet"),
        (0, "•", "Hybrid routing combines both strategies"),
    ]
    tb = slide.shapes.add_textbox(LX, Inches(3.0), LW, Inches(2.2))
    tf = tb.text_frame
    tf.word_wrap = True
    first = True
    for level, char, text in bullets:
        para = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        _set_bullet(para, char=char, level=level)
        para.space_before = Pt(1)
        _run(para, text, size=10, bold=(level == 0))

    # ── Section label ───────────────────────────────────────────────────────
    tb = slide.shapes.add_textbox(LX, Inches(5.3), LW, Inches(0.3))
    tf = tb.text_frame
    para = tf.paragraphs[0]
    _set_no_bullet(para)
    _run(para, "③ Numbered List", bold=True, underline=True, size=11, color=PURPLE)

    # ── Numbered list ────────────────────────────────────────────────────────
    numbered = [
        "Validate plain text extraction across all 24 slides",
        "Check emphasis detection — bold runs and italic runs",
        "Verify real PPTX table structure is recovered as Markdown",
    ]
    tb = slide.shapes.add_textbox(LX, Inches(5.65), LW, Inches(1.0))
    tf = tb.text_frame
    tf.word_wrap = True
    first = True
    for item in numbered:
        para = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        _set_numbered(para)
        para.space_before = Pt(2)
        _run(para, item, size=10)

    # ═══════════════════════════════════════════════════════════════════════
    # RIGHT COLUMN  (x=6.5", width=6.5")
    # ═══════════════════════════════════════════════════════════════════════
    RX, RW = Inches(6.5), Inches(6.5)

    # ── Section label ───────────────────────────────────────────────────────
    tb = slide.shapes.add_textbox(RX, Inches(1.25), RW, Inches(0.3))
    tf = tb.text_frame
    para = tf.paragraphs[0]
    _set_no_bullet(para)
    _run(para, "④ Embedded Images", bold=True, underline=True, size=11, color=PURPLE)

    # ── Image 1: Accenture purple block ─────────────────────────────────────
    png1 = _png(120, 120, 0xA1, 0x00, 0xFF)
    slide.shapes.add_picture(BytesIO(png1), RX, Inches(1.6), Inches(1.3), Inches(1.3))

    # ── Image 2: Teal / green block ─────────────────────────────────────────
    png2 = _png(120, 120, 0x00, 0x99, 0x88)
    slide.shapes.add_picture(BytesIO(png2), Inches(8.0), Inches(1.6), Inches(1.3), Inches(1.3))

    # ── Image 3: Orange / warm block ────────────────────────────────────────
    png3 = _png(120, 120, 0xFF, 0x6B, 0x00)
    slide.shapes.add_picture(BytesIO(png3), Inches(9.5), Inches(1.6), Inches(1.3), Inches(1.3))

    # ── Caption ─────────────────────────────────────────────────────────────
    tb = slide.shapes.add_textbox(RX, Inches(3.0), RW, Inches(0.3))
    tf = tb.text_frame
    para = tf.paragraphs[0]
    _set_no_bullet(para)
    _run(para, "3 embedded PNG images (purple · teal · orange) — 120×120 px each",
         italic=True, size=9, color=MUTED)

    # ── Section label ───────────────────────────────────────────────────────
    tb = slide.shapes.add_textbox(RX, Inches(3.4), RW, Inches(0.3))
    tf = tb.text_frame
    para = tf.paragraphs[0]
    _set_no_bullet(para)
    _run(para, "⑤ Key-Value Stats Block", bold=True, underline=True, size=11, color=PURPLE)

    # ── Stats ────────────────────────────────────────────────────────────────
    stats = [
        ("Total slides tested",   "24"),
        ("Parsers benchmarked",   "5"),
        ("Fastest parser",        "python-pptx @ 0.15s"),
        ("Slowest parser",        "VLM @ 101.68s"),
        ("Cost (VLM / 24 slides)","$0.22"),
        ("Bold runs (python-pptx)","19"),
        ("Italic runs (python-pptx)","46"),
        ("Bullets detected (VLM)","222"),
    ]
    tb = slide.shapes.add_textbox(RX, Inches(3.75), RW, Inches(2.4))
    tf = tb.text_frame
    tf.word_wrap = False
    first = True
    for label, value in stats:
        para = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        _set_no_bullet(para)
        para.space_before = Pt(2)
        _run(para, f"{label}: ", size=10)
        _run(para, value, bold=True, size=10, color=PURPLE)

    # ═══════════════════════════════════════════════════════════════════════
    # FULL-WIDTH TABLE  (real <p:tbl> element)
    # ═══════════════════════════════════════════════════════════════════════

    # ── Table label ──────────────────────────────────────────────────────────
    tb = slide.shapes.add_textbox(Inches(0.3), Inches(6.3), Inches(12.73), Inches(0.25))
    tf = tb.text_frame
    para = tf.paragraphs[0]
    _set_no_bullet(para)
    _run(para, "⑥ Parser Benchmark Results — Real PPTX Table (6 columns × 5 rows)",
         bold=True, underline=True, size=11, color=PURPLE)

    tbl = slide.shapes.add_table(
        rows=5, cols=6,
        left=Inches(0.3), top=Inches(6.6),
        width=Inches(12.73), height=Inches(0.75),
    ).table

    # Column widths (proportional)
    col_widths = [Inches(2.1), Inches(2.3), Inches(1.3), Inches(1.8), Inches(2.6), Inches(2.63)]
    for i, w in enumerate(col_widths):
        tbl.columns[i].width = w

    headers = ["Parser", "Format Support", "Speed", "Bold Runs", "Italic Runs", "Tables Detected"]
    rows_data = [
        ["python-pptx",  "PPTX only",          "0.15s",    "19",  "46",  "0"],
        ["Docling",      "PDF, DOCX, PPTX, HTML","1.32s",  "0",   "0",   "0"],
        ["MarkItDown",   "Multi-format",         "0.23s",   "0",   "0",   "0"],
        ["VLM (Claude)", "PPTX, PDF",            "101.68s", "67",  "28",  "3 ← sole winner"],
    ]

    for col_idx, header in enumerate(headers):
        _cell_text(tbl.cell(0, col_idx), header,
                   bold=True, size=9, color=WHITE, bg=HEADER_BG)

    for row_idx, row_data in enumerate(rows_data, 1):
        bg = ROW_ALT if row_idx % 2 == 0 else None
        for col_idx, cell_text in enumerate(row_data):
            highlight = col_idx == 0
            _cell_text(tbl.cell(row_idx, col_idx), cell_text,
                       bold=highlight, size=9, bg=bg)

    # ═══════════════════════════════════════════════════════════════════════
    # SPEAKER NOTES
    # ═══════════════════════════════════════════════════════════════════════
    notes_slide = slide.notes_slide
    notes_tf    = notes_slide.notes_text_frame
    notes_tf.text = (
        "SYNTHETIC TEST FIXTURE — Created for unit testing document parsers in the "
        "Enterprise Memory system. "
        "This slide intentionally exercises every text formatting type: "
        "bold runs, italic runs, underlined text, "
        "mixed bold-italic runs, variable font sizes (8pt / 10pt / 13pt), "
        "nested bullet points (level-0 and level-1), "
        "numbered lists (arabicPeriod), "
        "a real PPTX <p:tbl> table (5 rows × 6 columns) with a styled header row and alternating row fills, "
        "three embedded PNG images (purple, teal, orange), "
        "and a key-value stats block. "
        "Expected extraction counts for well-configured parsers: "
        "bold≥10, italic≥5, bullets≥7, numbered≥3, tables=1, table_cells=30, images=3. "
        "This fixture is stored at tests/core/parsers/data/parser_test_fixture.pptx."
    )

    prs.save(out)
    print(f"Saved: {out}  ({out.stat().st_size:,} bytes)")
    return out


if __name__ == "__main__":
    build()
