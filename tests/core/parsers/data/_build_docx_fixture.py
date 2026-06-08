"""
Build the DOCX parser test fixture.

Run with:
    .venv/bin/python tests/core/parsers/data/_build_docx_fixture.py

Produces: tests/core/parsers/data/parser_test_fixture.docx

The document intentionally exercises every formatting type:
  - Heading 1 / Heading 2 / Heading 3
  - Bold, italic, underline, bold+italic runs in the same paragraph
  - Bullet list (unordered)
  - Numbered list (ordered)
  - A real Word table (4 rows × 3 columns)
  - Paragraph with hyperlink text
  - Multiple body paragraphs
"""

from pathlib import Path
from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

OUT = Path(__file__).parent / "parser_test_fixture.docx"


def build() -> Path:
    doc = Document()

    # ── Title ─────────────────────────────────────────────────────────────────
    title = doc.add_heading("Enterprise Document Parser — DOCX Test Fixture", level=1)

    # ── Intro paragraph ───────────────────────────────────────────────────────
    doc.add_paragraph(
        "This document is a synthetic test fixture for unit testing document "
        "parsers in the Enterprise Memory system. It intentionally contains "
        "every major formatting type so extraction coverage can be verified."
    )

    # ── Section 1: Rich text ──────────────────────────────────────────────────
    doc.add_heading("① Rich Text & Inline Formatting", level=2)

    para = doc.add_paragraph()
    para.add_run("This paragraph contains ")
    bold_run = para.add_run("bold text")
    bold_run.bold = True
    para.add_run(", ")
    italic_run = para.add_run("italic text")
    italic_run.italic = True
    para.add_run(", ")
    underline_run = para.add_run("underlined text")
    underline_run.underline = True
    para.add_run(", and ")
    bi_run = para.add_run("bold-italic combined")
    bi_run.bold = True
    bi_run.italic = True
    para.add_run(" — all in the same paragraph.")

    doc.add_paragraph(
        "Font sizes vary across documents: small body text, large headings, "
        "and caption-sized footnotes are all common in enterprise reports."
    )

    # ── Section 2: Bullet list ────────────────────────────────────────────────
    doc.add_heading("② Bullet List", level=2)

    bullets = [
        "Structural parsers read OOXML directly from the file",
        "Fastest and lowest memory footprint of all parser types",
        "No external model or GPU dependencies required",
        "Vision LLM parses rendered document images",
        "Recovers graphical text and shape-drawn tables",
        "Hybrid routing combines both approaches for best results",
    ]
    for item in bullets:
        doc.add_paragraph(item, style="List Bullet")

    # ── Section 3: Numbered list ──────────────────────────────────────────────
    doc.add_heading("③ Numbered List", level=2)

    numbered = [
        "Validate plain text extraction across all document pages",
        "Check emphasis detection — bold runs and italic runs",
        "Verify real Word table structure is recovered as Markdown",
        "Confirm hyperlinks and URLs are present in output",
    ]
    for item in numbered:
        doc.add_paragraph(item, style="List Number")

    # ── Section 4: Table ──────────────────────────────────────────────────────
    doc.add_heading("④ Parser Benchmark Table", level=2)

    doc.add_paragraph("Results from the document parser comparison experiment:")

    table = doc.add_table(rows=4, cols=3)
    table.style = "Table Grid"

    headers = ["Parser", "Speed", "Bold Detected"]
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = h
        cell.paragraphs[0].runs[0].bold = True

    rows_data = [
        ["python-pptx", "0.15s", "19"],
        ["Docling",      "1.32s", "0"],
        ["VLM (Claude)", "101.68s", "67"],
    ]
    for row_idx, row_data in enumerate(rows_data, 1):
        for col_idx, value in enumerate(row_data):
            table.rows[row_idx].cells[col_idx].text = value

    # ── Section 5: Sub-headings ───────────────────────────────────────────────
    doc.add_heading("⑤ Key Findings", level=2)
    doc.add_heading("Speed comparison", level=3)

    doc.add_paragraph(
        "python-pptx is 800× faster than VLM for PPTX extraction. "
        "For batch ingestion at scale, the structural parser is the right default."
    )

    doc.add_heading("Quality comparison", level=3)

    doc.add_paragraph(
        "VLM is the sole parser that detects shape-drawn tables (3 tables, "
        "45 cells). All structural parsers return 0 tables on this fixture "
        "because there are no real <p:tbl> elements in the PPTX source."
    )

    # ── Section 6: Stats block ────────────────────────────────────────────────
    doc.add_heading("⑥ Key Metrics", level=2)

    stats = [
        ("Total slides tested",    "24"),
        ("Parsers benchmarked",    "5"),
        ("Fastest parser",         "python-pptx @ 0.15s"),
        ("Slowest parser",         "VLM @ 101.68s"),
        ("Cost (VLM / 24 slides)", "$0.22"),
    ]
    for label, value in stats:
        para = doc.add_paragraph()
        run_label = para.add_run(f"{label}: ")
        run_label.bold = True
        para.add_run(value)

    doc.save(OUT)
    print(f"Saved: {OUT}  ({OUT.stat().st_size:,} bytes)")
    return OUT


if __name__ == "__main__":
    build()
