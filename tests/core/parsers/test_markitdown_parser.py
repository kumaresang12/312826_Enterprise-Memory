"""
All tests for MarkItDownDocumentParser.

Single parser, two fixture formats:
  - parser_test_fixture.pptx  — synthetic PPTX
  - parser_test_fixture.docx  — synthetic DOCX

Structure:
  TestMarkItDownDocumentParserUnit  — mocked, fast, no real files
  TestMarkItDownPptxExtraction      — real MarkItDown on PPTX fixture
  TestMarkItDownDocxExtraction      — real MarkItDown on DOCX fixture

Run with:
    .venv/bin/python -m pytest tests/core/parsers/test_markitdown_parser.py -v
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.reinvention_ai_enterprise_memory.core.parsers.markitdown_parser import MarkItDownDocumentParser

FIXTURE_PPTX = Path(__file__).parent / "data" / "parser_test_fixture.pptx"
FIXTURE_DOCX = Path(__file__).parent / "data" / "parser_test_fixture.docx"
FIXTURE_CSV  = Path(__file__).parent / "data" / "parser_test_fixture.csv"
FIXTURE_XLSX = Path(__file__).parent / "data" / "parser_test_fixture.xlsx"
FIXTURE_PDF  = Path(__file__).parent / "data" / "parser_test_fixture.pdf"


def _litellm_creds():
    """Read LiteLLM proxy creds from the EM .env. Returns (base_url, key, model)
    or None if unavailable. Never prints values."""
    env_path = Path(__file__).parents[3] / ".env"
    if not env_path.exists():
        return None
    env = {}
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    key = env.get("LITELLM_MASTER_KEY")
    if not key:
        return None
    return ("http://localhost:4000/v1", key,
            "us.anthropic.claude-sonnet-4-5-20250929-v1:0")


def _proxy_reachable(base_url: str) -> bool:
    import urllib.request
    root = base_url.rsplit("/v1", 1)[0]
    try:
        urllib.request.urlopen(root + "/health", timeout=3)
        return True
    except Exception as e:
        return "401" in str(e)  # 401 = proxy up, needs auth


_CREDS = _litellm_creds()


# ─── Unit tests (mocked, fast) ────────────────────────────────────────────────

class TestMarkItDownDocumentParserUnit:

    def test_returns_true_for_supported_extensions(self):
        parser = MarkItDownDocumentParser()
        for filename in ["report.pdf", "notes.docx", "deck.pptx", "data.xlsx",
                         "data.xlsm", "data.csv", "page.html", "image.png"]:
            assert parser.supports_file_type(filename), f"Expected True for {filename}"

    def test_returns_false_for_unsupported_extensions(self):
        parser = MarkItDownDocumentParser()
        for filename in ["data.parquet", "model.pkl", "archive.tar"]:
            assert not parser.supports_file_type(filename), f"Expected False for {filename}"

    def test_parse_returns_extracted_text_as_string(self):
        parser = MarkItDownDocumentParser()
        mock_result = MagicMock()
        mock_result.text_content = "## Slide 1\n\nHello world"
        mock_client = MagicMock()
        mock_client.convert_stream.return_value = mock_result

        with patch.object(parser, "_get_client", return_value=mock_client):
            result = parser.parse(b"fake-bytes", filename="deck.pptx")

        assert isinstance(result, str)
        assert result == "## Slide 1\n\nHello world"

    def test_parse_raises_value_error_for_unsupported_file_type(self):
        parser = MarkItDownDocumentParser()
        with pytest.raises(ValueError, match="Unsupported file type"):
            parser.parse(b"fake-bytes", filename="data.parquet")


# ─── PPTX extraction tests ────────────────────────────────────────────────────

@pytest.mark.skipif(not FIXTURE_PPTX.exists(), reason="PPTX fixture not found")
class TestMarkItDownPptxExtraction:
    """
    Runs MarkItDownDocumentParser against parser_test_fixture.pptx.

    Known MarkItDown output for this fixture:
      - Emits a slide number comment: <!-- Slide number: 1 -->
      - Images referenced as ![image.png](PictureN.jpg)
      - Table header row present with pipe syntax
      - Bullet and numbered list text extracted as plain text
    """

    @pytest.fixture(scope="class")
    def parsed_output(self):
        parser = MarkItDownDocumentParser()
        return parser.parse(FIXTURE_PPTX.read_bytes(), filename=FIXTURE_PPTX.name)

    def test_output_is_non_empty_string(self, parsed_output):
        assert isinstance(parsed_output, str)
        assert len(parsed_output) > 500

    def test_output_contains_slide_marker(self, parsed_output):
        assert "Slide number: 1" in parsed_output

    def test_extracts_slide_title(self, parsed_output):
        assert "Enterprise Document Parser" in parsed_output

    def test_extracts_tagline(self, parsed_output):
        assert "bold" in parsed_output.lower()
        assert "italic" in parsed_output.lower()
        assert "underline" in parsed_output.lower()

    def test_extracts_rich_text_paragraph(self, parsed_output):
        assert "This paragraph contains" in parsed_output
        assert "bold text" in parsed_output
        assert "italic text" in parsed_output
        assert "underlined text" in parsed_output

    def test_extracts_font_size_line(self, parsed_output):
        assert "Font sizes" in parsed_output

    def test_extracts_bullet_content(self, parsed_output):
        assert "Structural parsers read OOXML directly" in parsed_output
        assert "Fastest and lowest memory footprint" in parsed_output
        assert "Vision LLM parses rendered slide images" in parsed_output
        assert "Hybrid routing combines both strategies" in parsed_output

    def test_extracts_numbered_list(self, parsed_output):
        assert "Validate plain text extraction across all 24 slides" in parsed_output
        assert "Check emphasis detection" in parsed_output
        assert "Verify real PPTX table structure" in parsed_output

    def test_extracts_table_header(self, parsed_output):
        assert "| Parser |" in parsed_output
        assert "Format Support" in parsed_output
        assert "Speed" in parsed_output

    def test_extracts_parser_names_from_table(self, parsed_output):
        assert "python-pptx" in parsed_output
        assert "Docling" in parsed_output
        assert "MarkItDown" in parsed_output
        assert "VLM (Claude)" in parsed_output

    def test_extracts_speed_values_from_table(self, parsed_output):
        assert "0.15s" in parsed_output
        assert "1.32s" in parsed_output
        assert "101.68s" in parsed_output

    def test_images_are_referenced(self, parsed_output):
        assert parsed_output.count("![image.png]") == 3

    def test_extracts_stats_block(self, parsed_output):
        assert "Total slides tested: 24" in parsed_output
        assert "Parsers benchmarked: 5" in parsed_output
        assert "python-pptx @ 0.15s" in parsed_output


# ─── DOCX extraction tests ────────────────────────────────────────────────────

@pytest.mark.skipif(not FIXTURE_DOCX.exists(), reason="DOCX fixture not found")
class TestMarkItDownDocxExtraction:
    """
    Runs MarkItDownDocumentParser against parser_test_fixture.docx.

    Known MarkItDown output for this fixture:
      - Headings extracted as # / ## / ###
      - Bold text preserved
      - Bullet and numbered list text present
      - Table header and data rows present
      - Stats block with bold labels
    """

    @pytest.fixture(scope="class")
    def parsed_output(self):
        parser = MarkItDownDocumentParser()
        return parser.parse(FIXTURE_DOCX.read_bytes(), filename=FIXTURE_DOCX.name)

    def test_output_is_non_empty_string(self, parsed_output):
        assert isinstance(parsed_output, str)
        assert len(parsed_output) > 500

    def test_output_word_count_is_meaningful(self, parsed_output):
        assert len(parsed_output.split()) > 100

    def test_extracts_document_title(self, parsed_output):
        assert "Enterprise Document Parser" in parsed_output

    def test_extracts_section_headings(self, parsed_output):
        assert "Rich Text" in parsed_output
        assert "Bullet List" in parsed_output
        assert "Numbered List" in parsed_output
        assert "Key Metrics" in parsed_output

    def test_extracts_bold_text(self, parsed_output):
        assert "bold text" in parsed_output

    def test_extracts_italic_text(self, parsed_output):
        assert "italic text" in parsed_output

    def test_extracts_bullet_content(self, parsed_output):
        assert "Structural parsers read OOXML directly" in parsed_output
        assert "Fastest and lowest memory footprint" in parsed_output
        assert "Hybrid routing combines both approaches" in parsed_output

    def test_extracts_numbered_list_content(self, parsed_output):
        assert "Validate plain text extraction" in parsed_output
        assert "Check emphasis detection" in parsed_output

    def test_extracts_table_content(self, parsed_output):
        assert "python-pptx" in parsed_output
        assert "0.15s" in parsed_output
        assert "VLM (Claude)" in parsed_output

    def test_extracts_stats_block(self, parsed_output):
        assert "Total slides tested" in parsed_output
        assert "Parsers benchmarked" in parsed_output


# ─── CSV extraction tests ─────────────────────────────────────────────────────

@pytest.mark.skipif(not FIXTURE_CSV.exists(), reason="CSV fixture not found")
class TestMarkItDownCsvExtraction:
    """
    Runs MarkItDownDocumentParser against parser_test_fixture.csv.
    MarkItDown converts CSV to a Markdown table with pipe syntax.
    """

    @pytest.fixture(scope="class")
    def parsed_output(self):
        parser = MarkItDownDocumentParser()
        return parser.parse(FIXTURE_CSV.read_bytes(), filename=FIXTURE_CSV.name)

    def test_output_is_non_empty_string(self, parsed_output):
        assert isinstance(parsed_output, str)
        assert len(parsed_output) > 50

    def test_output_uses_markdown_table_syntax(self, parsed_output):
        assert "| Parser |" in parsed_output

    def test_extracts_header_row(self, parsed_output):
        assert "Parser" in parsed_output
        assert "Speed" in parsed_output
        assert "Cost" in parsed_output

    def test_extracts_data_rows(self, parsed_output):
        assert "python-pptx" in parsed_output
        assert "Docling" in parsed_output
        assert "VLM (Claude)" in parsed_output

    def test_extracts_values(self, parsed_output):
        assert "0.15s" in parsed_output
        assert "101.68s" in parsed_output
        assert "0.22" in parsed_output


# ─── XLSX extraction tests ────────────────────────────────────────────────────

@pytest.mark.skipif(not FIXTURE_XLSX.exists(), reason="XLSX fixture not found")
class TestMarkItDownXlsxExtraction:
    """
    Runs MarkItDownDocumentParser against parser_test_fixture.xlsx.
    MarkItDown extracts each sheet as a named section with a Markdown table.
    """

    @pytest.fixture(scope="class")
    def parsed_output(self):
        parser = MarkItDownDocumentParser()
        return parser.parse(FIXTURE_XLSX.read_bytes(), filename=FIXTURE_XLSX.name)

    def test_output_is_non_empty_string(self, parsed_output):
        assert isinstance(parsed_output, str)
        assert len(parsed_output) > 50

    def test_output_uses_markdown_table_syntax(self, parsed_output):
        assert "|" in parsed_output

    def test_extracts_sheet_name_as_heading(self, parsed_output):
        assert "Benchmark Results" in parsed_output

    def test_extracts_benchmark_sheet_data(self, parsed_output):
        assert "python-pptx" in parsed_output
        assert "VLM (Claude)" in parsed_output
        assert "0.15s" in parsed_output

    def test_extracts_findings_sheet(self, parsed_output):
        assert "Key Findings" in parsed_output
        assert "Fastest parser" in parsed_output
        assert "Recommendation" in parsed_output


# ─── PDF extraction tests ─────────────────────────────────────────────────────

@pytest.mark.skipif(not FIXTURE_PDF.exists(), reason="PDF fixture not found")
class TestMarkItDownPdfExtraction:
    """
    Runs MarkItDownDocumentParser against parser_test_fixture.pdf.

    MarkItDown extracts PDF text via pdfminer. Unlike Docling, it does NOT run
    a layout model, so column ordering can interleave — but all the text is
    preserved (including the table values Docling's layout model dropped).
    This is also the engine that recovers PDFs in the Docling fallback path,
    so verifying it on a real PDF matters.
    """

    @pytest.fixture(scope="class")
    def parsed_output(self):
        parser = MarkItDownDocumentParser()
        return parser.parse(FIXTURE_PDF.read_bytes(), filename=FIXTURE_PDF.name)

    # ── Basic sanity ──────────────────────────────────────────────────────────

    def test_output_is_non_empty_string(self, parsed_output):
        assert isinstance(parsed_output, str)
        assert len(parsed_output) > 500

    def test_output_word_count_is_meaningful(self, parsed_output):
        assert len(parsed_output.split()) > 100

    # ── Title & body ──────────────────────────────────────────────────────────

    def test_extracts_document_title(self, parsed_output):
        assert "Enterprise Document Parser" in parsed_output

    def test_extracts_rich_text_paragraph(self, parsed_output):
        assert "bold text" in parsed_output
        assert "italic text" in parsed_output
        assert "underlined text" in parsed_output

    def test_extracts_font_size_line(self, parsed_output):
        assert "Font sizes" in parsed_output

    # ── Bullet list ───────────────────────────────────────────────────────────

    def test_extracts_bullet_content(self, parsed_output):
        assert "Structural parsers read OOXML directly" in parsed_output
        assert "Fastest and lowest memory footprint" in parsed_output
        assert "Vision LLM parses rendered slide images" in parsed_output

    # ── Numbered list ─────────────────────────────────────────────────────────

    def test_extracts_numbered_list_content(self, parsed_output):
        assert "Validate plain text" in parsed_output
        assert "Check emphasis" in parsed_output

    # ── Table values ──────────────────────────────────────────────────────────

    def test_extracts_table_values(self, parsed_output):
        # MarkItDown's pdfminer extraction preserves all table values,
        # including ones Docling's layout model dropped on this PDF.
        assert "python-pptx" in parsed_output
        assert "0.15s" in parsed_output
        assert "101.68s" in parsed_output

    # ── Stats block ───────────────────────────────────────────────────────────

    def test_extracts_stats_block(self, parsed_output):
        assert "Total slides tested" in parsed_output
        assert "Parsers benchmarked" in parsed_output


# ─── Image description / OCR config (fast, no network) ────────────────────────

class TestMarkItDownImageDescriptionConfig:

    def test_describe_images_off_by_default(self):
        parser = MarkItDownDocumentParser()
        assert parser.describe_images is False

    def test_describe_images_requires_api_url(self):
        parser = MarkItDownDocumentParser(describe_images=True)
        with pytest.raises(ValueError, match="requires image_description_api_url"):
            parser._get_client()

    def test_full_chat_completions_url_is_normalised(self):
        # Passing the full /chat/completions URL must still build a client
        # (the OpenAI base_url suffix is stripped internally).
        parser = MarkItDownDocumentParser(
            describe_images=True,
            image_description_api_url="http://localhost:4000/v1/chat/completions",
            image_description_api_key="secret",
            image_description_model="some-model",
        )
        assert parser._get_client() is not None   # should not raise


# ─── Image OCR live test (markitdown-ocr plugin + Claude via proxy) ───────────

@pytest.mark.skipif(
    _CREDS is None or not _proxy_reachable(_CREDS[0]),
    reason="LiteLLM proxy/key not available — skipping live image-OCR test",
)
class TestMarkItDownImageOcrLive:
    """
    Live test: the markitdown-ocr plugin OCRs embedded images in a PPTX via
    Claude on the LiteLLM proxy — the office-format image capability Docling
    cannot provide (its SimplePipeline runs no enrichment).
    """

    def test_pptx_images_get_ocr_blocks(self):
        base_url, key, model = _CREDS
        parser = MarkItDownDocumentParser(
            describe_images=True,
            image_description_api_url=base_url,
            image_description_api_key=key,
            image_description_model=model,
        )
        out = parser.parse(FIXTURE_PPTX.read_bytes(), filename=FIXTURE_PPTX.name)
        assert "Image OCR" in out, "markitdown-ocr produced no OCR blocks"
        assert any(c in out.lower() for c in
                   ("square", "color", "colour", "purple", "orange", "teal", "turquoise"))

    def test_describe_images_off_produces_no_ocr_blocks(self):
        parser = MarkItDownDocumentParser()  # describe_images defaults False
        out = parser.parse(FIXTURE_PPTX.read_bytes(), filename=FIXTURE_PPTX.name)
        assert "Image OCR" not in out
