"""Unit tests for MarkdownProcessor (parser-output post-processing)."""

from src.reinvention_ai_enterprise_memory.core.processors.markdown_processor import (
    AtomicBlock,
    MarkdownProcessor,
    ProcessedMarkdown,
)


# --------------------------------------------------------------------------- #
# Step 1 - Clean Docling output
# --------------------------------------------------------------------------- #
class TestCleanOutput:
    def test_collapses_excessive_blank_lines(self):
        pre = MarkdownProcessor()
        out = pre.clean_output("A\n\n\n\n\nB")
        assert out == "A\n\nB"

    def test_strips_trailing_whitespace_and_tabs(self):
        pre = MarkdownProcessor()
        out = pre.clean_output("hello   \n\tworld   ")
        assert out == "hello\n    world"

    def test_removes_repeated_header_footer(self):
        pre = MarkdownProcessor(header_footer_min_repeats=3)
        text = "\n".join(
            [
                "ACME Confidential",
                "Real content one.",
                "ACME Confidential",
                "Real content two.",
                "ACME Confidential",
                "Real content three.",
            ]
        )
        out = pre.clean_output(text)
        assert "ACME Confidential" not in out
        assert "Real content one." in out
        assert "Real content three." in out

    def test_removes_page_number_lines(self):
        pre = MarkdownProcessor()
        out = pre.clean_output("Body text\nPage 3 of 12\nMore body")
        assert "Page 3 of 12" not in out
        assert "Body text" in out and "More body" in out

    def test_drops_garbled_line(self):
        pre = MarkdownProcessor()
        garbled = "@#$ %^& *() |}{ <>? ~`+"
        out = pre.clean_output(f"Clean sentence here.\n{garbled}\nAnother clean line.")
        assert garbled not in out
        assert "Clean sentence here." in out

    def test_keeps_normal_prose(self):
        pre = MarkdownProcessor()
        text = "This is a perfectly normal paragraph of text."
        assert pre.clean_output(text) == text


def _mojibake(text: str) -> str:
    """Recreate the corruption Docling produced: UTF-8 bytes read as cp1252.

    Restricted to characters whose UTF-8 bytes are all defined in cp1252 so
    the fixture is faithful and reversible (mirrors the deterministic repair).
    """
    return text.encode("utf-8").decode("cp1252")


# --------------------------------------------------------------------------- #
# Step 1 - Mojibake repair
# --------------------------------------------------------------------------- #
class TestRepairMojibake:
    def test_restores_original_text(self):
        pre = MarkdownProcessor()
        clean = "Strategy — Accenture, é à ü ñ × · bullet •"
        garbled = _mojibake(clean)
        assert garbled != clean                      # fixture is genuinely corrupted
        assert pre.repair_mojibake(garbled) == clean

    def test_is_idempotent_on_clean_text(self):
        pre = MarkdownProcessor()
        clean = "A normal sentence with an em-dash —."
        assert pre.repair_mojibake(clean) == clean
        assert pre.repair_mojibake(pre.repair_mojibake(_mojibake(clean))) == clean

    def test_leaves_non_cp1252_text_untouched(self):
        # CJK is outside cp1252; repair must not corrupt it.
        pre = MarkdownProcessor()
        cjk = "这是中文标题 — 测试"
        assert pre.repair_mojibake(cjk) == cjk

    def test_repairs_per_line_in_mixed_document(self):
        pre = MarkdownProcessor()
        clean_line = "Phase 1 — Scoping"
        doc = f"# {_mojibake(clean_line)}\nplain english line\n这是中文"
        out = pre.repair_mojibake(doc)
        assert clean_line in out
        assert "plain english line" in out
        assert "这是中文" in out

    def test_can_be_disabled(self):
        pre = MarkdownProcessor(fix_mojibake=False)
        garbled = _mojibake("Strategy — Accenture")
        assert pre.repair_mojibake(garbled) == garbled

    def test_repairs_lossy_remnants_by_context(self):
        # Lossy mojibake: a byte was dropped leaving a bare 'â'. Repaired by
        # context (em/en-dash, apostrophe) plus fixed maps for â¬/â¤/Â£/Â².
        pre = MarkdownProcessor()
        assert pre.repair_mojibake("Phase 1 â Stakeholder") == "Phase 1 — Stakeholder"
        assert pre.repair_mojibake("1â5 scale") == "1–5 scale"
        assert pre.repair_mojibake("JunâJul 2026") == "Jun–Jul 2026"
        assert pre.repair_mojibake("Brazilâs LGPD") == "Brazil’s LGPD"
        assert pre.repair_mojibake("â¬20 million") == "€20 million"
        assert pre.repair_mojibake("variance â¤ 3%") == "variance ≤ 3%"
        assert pre.repair_mojibake("Budget (Â£k)") == "Budget (£k)"
        assert pre.repair_mojibake("Â² RAG") == "² RAG"


# --------------------------------------------------------------------------- #
# Step 1 - Repeated-title removal
# --------------------------------------------------------------------------- #
class TestRepeatedTitleRemoval:
    def test_removes_duplicate_h1_and_plain_echoes(self):
        pre = MarkdownProcessor()
        md = "# Annual Report\nintro\n# Annual Report\nbody\nAnnual Report\nmore"
        out = pre._remove_repeated_title(md)
        assert out.split("\n")[0] == "# Annual Report"   # first kept
        assert out.count("# Annual Report") == 1          # duplicate H1 dropped
        assert "\nAnnual Report\n" not in "\n" + out + "\n"  # plain echo dropped
        assert "intro" in out and "body" in out and "more" in out

    def test_keeps_distinct_headings(self):
        pre = MarkdownProcessor()
        md = "# Title\n## Section\n# Title"
        out = pre._remove_repeated_title(md)
        assert "## Section" in out
        assert out.count("# Title") == 1

    def test_disabled_keeps_echoes(self):
        pre = MarkdownProcessor(remove_repeated_title=False)
        out = pre.clean_output("# Repeated\nRepeated")
        assert out.count("Repeated") == 2


# --------------------------------------------------------------------------- #
# Step 2 - Normalize heading hierarchy
# --------------------------------------------------------------------------- #
class TestNormalizeHeadingHierarchy:
    def test_corrects_h1_to_h4_jump(self):
        pre = MarkdownProcessor()
        out = pre.normalize_heading_hierarchy("# Title\n#### Deep Section")
        assert out == "# Title\n## Deep Section"

    def test_preserves_valid_hierarchy(self):
        pre = MarkdownProcessor()
        text = "# A\n## B\n### C"
        assert pre.normalize_heading_hierarchy(text) == text

    def test_nested_siblings_remap_consistently(self):
        pre = MarkdownProcessor()
        text = "# A\n### B\n##### C\n### D"
        # H1 -> stays H1; H3 -> H2; H5 -> H3; second H3 -> H2 (sibling of B)
        out = pre.normalize_heading_hierarchy(text)
        assert out == "# A\n## B\n### C\n## D"

    def test_leaves_non_heading_lines_untouched(self):
        pre = MarkdownProcessor()
        text = "Some text\n#### Heading\nMore text"
        out = pre.normalize_heading_hierarchy(text)
        assert out == "Some text\n# Heading\nMore text"


# --------------------------------------------------------------------------- #
# Step 3 - Extract document-level metadata
# --------------------------------------------------------------------------- #
class TestExtractMetadata:
    def test_basic_metadata_from_filename(self):
        pre = MarkdownProcessor()
        meta = pre.extract_metadata("# Report Title\n\nbody", "quarterly_report.pdf")
        assert meta["filename"] == "quarterly_report.pdf"
        assert meta["document_type"] == "PDF"
        assert meta["file_extension"] == "pdf"
        assert meta["document_title"] == "Report Title"

    def test_title_falls_back_to_filename_stem(self):
        pre = MarkdownProcessor()
        meta = pre.extract_metadata("just body text, no headings", "my_doc.docx")
        assert meta["document_title"] == "my_doc"
        assert meta["document_type"] == "DOCX"

    def test_sees_through_markdown_wrapper_extension(self):
        # Docling/MarkItDown output is named <original>.<ext>.md — the real type
        # is the extension before the trailing .md, not "Markdown".
        pre = MarkdownProcessor()
        for fname, ext, dtype in [
            ("report.docx.md", "docx", "DOCX"),
            ("memo.pdf.md", "pdf", "PDF"),
            ("deck.pptx.md", "pptx", "PPTX"),
            ("notes.md", "md", "Markdown"),   # genuine markdown stays Markdown
            ("raw.pdf", "pdf", "PDF"),
        ]:
            meta = pre.extract_metadata("# T", fname)
            assert meta["file_extension"] == ext, fname
            assert meta["document_type"] == dtype, fname

    def test_uses_docling_metadata_when_present(self):
        pre = MarkdownProcessor()
        meta = pre.extract_metadata(
            "# Ignored\nbody",
            "f.pdf",
            docling_metadata={
                "title": "Official Title",
                "author": "Jane Doe",
                "creation_date": "2026-01-01",
            },
        )
        assert meta["document_title"] == "Official Title"
        assert meta["author"] == "Jane Doe"
        assert meta["creation_date"] == "2026-01-01"


# --------------------------------------------------------------------------- #
# Step 4 - Isolate atomic blocks
# --------------------------------------------------------------------------- #
class TestIsolateAtomicBlocks:
    def test_extracts_code_block(self):
        pre = MarkdownProcessor()
        md = "Intro\n```python\nprint('hi')\n```\nOutro"
        body, blocks = pre.isolate_atomic_blocks(md)
        assert len(blocks) == 1
        block = blocks[0]
        assert block.block_type == "code"
        assert block.content == "print('hi')"
        assert block.metadata["language"] == "python"
        assert "[code: python]" in body
        assert "print('hi')" not in body  # code body pulled out of prose

    def test_extracts_table_with_summary(self):
        pre = MarkdownProcessor()
        md = (
            "Before\n"
            "| Name | Role |\n"
            "| --- | --- |\n"
            "| Alice | Engineer |\n"
            "| Bob | Manager |\n"
            "After"
        )
        body, blocks = pre.isolate_atomic_blocks(md)
        tables = [b for b in blocks if b.block_type == "table"]
        assert len(tables) == 1
        table = tables[0]
        assert table.metadata["num_columns"] == 2
        assert table.metadata["num_rows"] == 2
        assert table.metadata["columns"] == ["Name", "Role"]
        assert "Alice" in table.raw_markdown          # raw retained
        assert "2 column" in table.content            # NL summary
        assert "Before" in body and "After" in body

    def test_table_summarizer_callback_used(self):
        pre = MarkdownProcessor(
            table_summarizer=lambda raw, headers, rows: "CUSTOM SUMMARY"
        )
        md = "| A | B |\n| - | - |\n| 1 | 2 |"
        _, blocks = pre.isolate_atomic_blocks(md)
        assert blocks[0].content == "CUSTOM SUMMARY"

    def test_extracts_figure_caption(self):
        pre = MarkdownProcessor()
        md = "Text\n![A bar chart of revenue](chart.png)\nMore"
        body, blocks = pre.isolate_atomic_blocks(md)
        figures = [b for b in blocks if b.block_type == "figure"]
        assert len(figures) == 1
        assert figures[0].content == "A bar chart of revenue"
        assert figures[0].metadata["url"] == "chart.png"
        assert "Figure: A bar chart of revenue" in body

    def test_block_order_is_recorded(self):
        pre = MarkdownProcessor()
        md = "```\ncode\n```\n| A |\n| - |\n| x |\n![cap](u.png)"
        _, blocks = pre.isolate_atomic_blocks(md)
        assert [b.order for b in blocks] == [0, 1, 2]
        assert [b.block_type for b in blocks] == ["code", "table", "figure"]


# --------------------------------------------------------------------------- #
# End-to-end orchestration
# --------------------------------------------------------------------------- #
_PIPELINE_MD = (
    "# Annual Report\n"
    "ACME Confidential\n"
    "#### Financials\n"
    "Revenue grew this year.\n"
    "| Quarter | Revenue |\n"
    "| --- | --- |\n"
    "| Q1 | 100 |\n"
    "ACME Confidential\n"
    "```sql\nSELECT 1;\n```\n"
)


class TestPreprocess:
    def test_default_keeps_tables_and_code_intact_inline(self):
        # Default (extract_blocks=False): tables/code stay verbatim in the
        # markdown, no AtomicBlocks, no summaries — the chunker handles atomicity.
        pre = MarkdownProcessor(header_footer_min_repeats=2)
        result = pre.process(_PIPELINE_MD, "annual_report.pdf")

        assert isinstance(result, ProcessedMarkdown)
        assert result.blocks == []                      # nothing extracted
        assert result.metadata["atomic_block_count"] == 0
        # Full table preserved (delimiter row + data row), not a summary line.
        assert "| Quarter | Revenue |" in result.markdown
        assert "| Q1 | 100 |" in result.markdown
        assert "Table with" not in result.markdown      # no NL summary leaked in
        # Code fence preserved verbatim.
        assert "```sql" in result.markdown and "SELECT 1;" in result.markdown
        # Cleaning still works around the protected blocks.
        assert "## Financials" in result.markdown        # H1->H4 jump fixed
        assert "ACME Confidential" not in result.markdown  # repeated footer gone
        assert result.metadata["document_title"] == "Annual Report"

    def test_legacy_extract_blocks_still_available(self):
        pre = MarkdownProcessor(header_footer_min_repeats=2, extract_blocks=True)
        result = pre.process(_PIPELINE_MD, "annual_report.pdf")
        assert result.metadata["atomic_block_count"] == 2
        assert sorted(b.block_type for b in result.blocks) == ["code", "table"]
        # In legacy mode the table is replaced by its summary line.
        assert "Table with" in result.markdown

    def test_table_delimiter_not_dropped_as_garble(self):
        # A `|---|` delimiter row is ~all symbols; it must survive cleaning.
        pre = MarkdownProcessor()
        md = "| A | B |\n| --- | --- |\n| 1 | 2 |"
        out = pre.process(md, "t.md").markdown
        assert "| --- | --- |" in out

    def test_empty_input_returns_empty_document(self):
        pre = MarkdownProcessor()
        result = pre.process("   ", "empty.pdf")
        assert result.markdown == ""
        assert result.blocks == []
        assert result.metadata["filename"] == "empty.pdf"

    def test_atomic_block_is_dataclass(self):
        block = AtomicBlock(
            block_type="code", content="x", raw_markdown="```\nx\n```", order=0
        )
        assert block.metadata == {}
