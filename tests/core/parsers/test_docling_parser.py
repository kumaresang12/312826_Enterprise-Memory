"""
All tests for DoclingDocumentParser.

Single parser, two fixture formats:
  - parser_test_fixture.pptx  — synthetic PPTX (tests OOXML extraction)
  - parser_test_fixture.docx  — synthetic DOCX (tests Word extraction + real table)

Structure:
  TestDoclingDocumentParserUnit    — mocked, fast, no real files
  TestDoclingPptxExtraction        — real Docling on PPTX fixture
  TestDoclingDocxExtraction        — real Docling on DOCX fixture

Run with:
    .venv/bin/python -m pytest tests/core/parsers/test_docling_parser.py -v
"""

import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Force CPU for Docling's ML pipeline. On Apple Silicon, EasyOCR's MPS backend
# raises "Cannot convert a MPS Tensor to float64" during PDF layout inference.
# CPU is also what CI/production Linux uses, so this keeps the test deterministic.
os.environ.setdefault("DOCLING_DEVICE", "cpu")

from src.reinvention_ai_enterprise_memory.core.parsers.docling_parser import DoclingDocumentParser

FIXTURE_PPTX = Path(__file__).parent / "data" / "parser_test_fixture.pptx"
FIXTURE_DOCX = Path(__file__).parent / "data" / "parser_test_fixture.docx"
FIXTURE_CSV  = Path(__file__).parent / "data" / "parser_test_fixture.csv"
FIXTURE_XLSX = Path(__file__).parent / "data" / "parser_test_fixture.xlsx"
FIXTURE_PDF  = Path(__file__).parent / "data" / "parser_test_fixture.pdf"
FIXTURE_HYBRID_PDF = Path(__file__).parent / "data" / "hybrid_fixture.pdf"


# ─── Image-description config helpers ─────────────────────────────────────────

def _litellm_creds():
    """
    Read LiteLLM proxy creds from the EM .env for the live image-description
    test. Returns (url, key, model) or None if unavailable. Never prints them.
    """
    # test file: <repo>/tests/core/parsers/test_docling_parser.py
    #   parents[0]=parsers [1]=core [2]=tests [3]=<repo root, has .env>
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
    # Local proxy (the .env URL is an internal host that may not resolve here)
    return ("http://localhost:4000/v1/chat/completions", key,
            "us.anthropic.claude-sonnet-4-5-20250929-v1:0")


def _proxy_reachable(url: str) -> bool:
    import urllib.request
    base = url.rsplit("/v1/", 1)[0]
    try:
        urllib.request.urlopen(base + "/health", timeout=3)
        return True
    except Exception as e:
        # 401 means the proxy IS up (just needs auth) — good enough
        return "401" in str(e)


# ─── Unit tests (mocked, fast) ────────────────────────────────────────────────

class TestDoclingDocumentParserUnit:

    def test_returns_true_for_supported_extensions(self):
        parser = DoclingDocumentParser()
        for filename in ["report.pdf", "notes.docx", "deck.pptx", "data.xlsx",
                         "data.xlsm", "data.csv", "page.html", "readme.md"]:
            assert parser.supports_file_type(filename), f"Expected True for {filename}"

    def test_returns_false_for_unsupported_extensions(self):
        parser = DoclingDocumentParser()
        for filename in ["image.png", "photo.jpg", "archive.zip", "data.parquet"]:
            assert not parser.supports_file_type(filename), f"Expected False for {filename}"

    def test_parse_returns_extracted_text_as_string(self):
        parser = DoclingDocumentParser()
        mock_doc = MagicMock()
        mock_doc.export_to_markdown.return_value = "# Title\n\nHello world"
        mock_result = MagicMock()
        mock_result.document = mock_doc
        mock_converter = MagicMock()
        mock_converter.convert.return_value = mock_result
        mock_stream_cls = MagicMock()

        with (
            patch.object(parser, "_get_converter", return_value=mock_converter),
            patch.dict(
                "sys.modules",
                {"docling.datamodel.base_models": MagicMock(DocumentStream=mock_stream_cls)},
            ),
        ):
            result = parser.parse(b"fake-bytes", filename="report.pdf")

        assert isinstance(result, str)
        assert result == "# Title\n\nHello world"

    def test_parse_raises_value_error_for_unsupported_file_type(self):
        parser = DoclingDocumentParser()
        with pytest.raises(ValueError, match="Unsupported file type"):
            parser.parse(b"fake-bytes", filename="image.png")


# ─── Fallback-to-MarkItDown tests (mocked, fast) ──────────────────────────────

class TestDoclingFallbackToMarkItDown:
    """
    When Docling fails (raises or returns empty), DoclingDocumentParser logs a
    parse_warning and falls back to MarkItDown. These tests mock both engines.

    Helper `_run` patches:
      - the parser's Docling converter (success / raise / empty)
      - MarkItDownDocumentParser.parse (the fallback) so no real lib is needed
    """

    @staticmethod
    def _patched_parse(parser, *, docling_behaviour, markitdown_return=None,
                       markitdown_raises=None, filename="report.pdf", caplog=None):
        import logging as _logging
        from src.reinvention_ai_enterprise_memory.core.parsers import markitdown_parser

        # Configure the Docling converter mock
        mock_converter = MagicMock()
        if docling_behaviour == "raise":
            mock_converter.convert.side_effect = RuntimeError("boom")
        elif docling_behaviour == "empty":
            doc = MagicMock()
            doc.export_to_markdown.return_value = "   "
            res = MagicMock(); res.document = doc
            mock_converter.convert.return_value = res
        elif docling_behaviour == "success":
            doc = MagicMock()
            doc.export_to_markdown.return_value = "# Docling output"
            res = MagicMock(); res.document = doc
            mock_converter.convert.return_value = res

        # Configure the MarkItDown fallback mock
        mid_instance = MagicMock()
        if markitdown_raises is not None:
            mid_instance.parse.side_effect = markitdown_raises
        else:
            mid_instance.parse.return_value = markitdown_return

        ctx = [
            patch.object(parser, "_get_converter", return_value=mock_converter),
            patch.dict("sys.modules",
                       {"docling.datamodel.base_models": MagicMock(DocumentStream=MagicMock())}),
            patch.object(markitdown_parser, "MarkItDownDocumentParser",
                         return_value=mid_instance),
        ]
        if caplog is not None:
            ctx.append(caplog.at_level(_logging.WARNING))

        from contextlib import ExitStack
        with ExitStack() as stack:
            for c in ctx:
                stack.enter_context(c)
            return parser.parse(b"fake-bytes", filename=filename), mid_instance

    # ── Docling success → no fallback ─────────────────────────────────────────

    def test_docling_success_returns_docling_output_no_fallback(self):
        parser = DoclingDocumentParser()
        result, mid = self._patched_parse(
            parser, docling_behaviour="success",
            markitdown_return="should not be used",
        )
        assert result == "# Docling output"
        mid.parse.assert_not_called()   # fallback never invoked

    # ── Docling raises → fallback returns MarkItDown output ───────────────────

    def test_docling_raises_falls_back_to_markitdown(self, caplog):
        parser = DoclingDocumentParser()
        result, mid = self._patched_parse(
            parser, docling_behaviour="raise",
            markitdown_return="# MarkItDown output",
            caplog=caplog,
        )
        assert result == "# MarkItDown output"
        mid.parse.assert_called_once()
        assert "parse_warning" in caplog.text
        assert "falling back to markitdown" in caplog.text
        assert "boom" in caplog.text   # docling reason recorded

    # ── Docling empty → fallback returns MarkItDown output ────────────────────

    def test_docling_empty_falls_back_to_markitdown(self, caplog):
        parser = DoclingDocumentParser()
        result, mid = self._patched_parse(
            parser, docling_behaviour="empty",
            markitdown_return="# MarkItDown output",
            caplog=caplog,
        )
        assert result == "# MarkItDown output"
        mid.parse.assert_called_once()
        assert "parse_warning" in caplog.text
        assert "empty_output" in caplog.text

    # ── Both fail → raises ValueError naming both engines ─────────────────────

    def test_both_fail_raises_value_error(self):
        parser = DoclingDocumentParser()
        with pytest.raises(ValueError, match="Both Docling and MarkItDown failed"):
            self._patched_parse(
                parser, docling_behaviour="raise",
                markitdown_raises=RuntimeError("markitdown boom"),
            )


# ─── PPTX extraction tests ────────────────────────────────────────────────────

@pytest.mark.skipif(not FIXTURE_PPTX.exists(), reason="PPTX fixture not found")
class TestDoclingPptxExtraction:
    """
    Runs DoclingDocumentParser against parser_test_fixture.pptx.

    Known Docling output for this fixture:
      - Produces markdown with headings, bullets, numbered list, table
      - Images rendered as <!-- image --> placeholders (3 images)
      - Table fully reconstructed with all 4 data rows
    """

    @pytest.fixture(scope="class")
    def parsed_output(self):
        parser = DoclingDocumentParser()
        return parser.parse(FIXTURE_PPTX.read_bytes(), filename=FIXTURE_PPTX.name)

    def test_output_is_non_empty_string(self, parsed_output):
        assert isinstance(parsed_output, str)
        assert len(parsed_output) > 500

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

    def test_bullet_list_uses_markdown_syntax(self, parsed_output):
        assert "- Structural parsers" in parsed_output

    def test_extracts_numbered_list(self, parsed_output):
        assert "Validate plain text extraction across all 24 slides" in parsed_output
        assert "Check emphasis detection" in parsed_output
        assert "Verify real PPTX table structure" in parsed_output

    def test_numbered_list_uses_markdown_syntax(self, parsed_output):
        assert "1. Validate plain text" in parsed_output
        assert "2. Check emphasis" in parsed_output
        assert "3. Verify real PPTX" in parsed_output

    def test_extracts_table_header(self, parsed_output):
        assert "Parser" in parsed_output
        assert "Format Support" in parsed_output
        assert "Speed" in parsed_output

    def test_extracts_all_table_rows(self, parsed_output):
        assert "python-pptx" in parsed_output
        assert "Docling" in parsed_output
        assert "MarkItDown" in parsed_output
        assert "VLM (Claude)" in parsed_output

    def test_extracts_table_values(self, parsed_output):
        assert "0.15s" in parsed_output
        assert "1.32s" in parsed_output
        assert "101.68s" in parsed_output

    def test_table_uses_markdown_syntax(self, parsed_output):
        assert "|" in parsed_output

    def test_images_are_referenced(self, parsed_output):
        assert parsed_output.count("<!-- image -->") == 3

    def test_extracts_stats_block(self, parsed_output):
        assert "Total slides tested: 24" in parsed_output
        assert "Parsers benchmarked: 5" in parsed_output
        assert "python-pptx @ 0.15s" in parsed_output


# ─── DOCX extraction tests ────────────────────────────────────────────────────

@pytest.mark.skipif(not FIXTURE_DOCX.exists(), reason="DOCX fixture not found")
class TestDoclingDocxExtraction:
    """
    Runs DoclingDocumentParser against parser_test_fixture.docx.

    Known Docling output for this fixture:
      - Headings at 3 levels (##, ###, ####)
      - Bold (**text**), italic (*text*), bold-italic (***text***) preserved
      - Bullet and numbered list content extracted
      - Real Word table → full Markdown table with header row
      - Stats block with bold labels
    """

    @pytest.fixture(scope="class")
    def parsed_output(self):
        parser = DoclingDocumentParser()
        return parser.parse(FIXTURE_DOCX.read_bytes(), filename=FIXTURE_DOCX.name)

    def test_output_is_non_empty_string(self, parsed_output):
        assert isinstance(parsed_output, str)
        assert len(parsed_output) > 500

    def test_extracts_document_title(self, parsed_output):
        assert "Enterprise Document Parser" in parsed_output

    def test_extracts_section_headings(self, parsed_output):
        assert "Rich Text" in parsed_output
        assert "Bullet List" in parsed_output
        assert "Numbered List" in parsed_output
        assert "Key Findings" in parsed_output
        assert "Key Metrics" in parsed_output

    def test_extracts_sub_headings(self, parsed_output):
        assert "Speed comparison" in parsed_output
        assert "Quality comparison" in parsed_output

    def test_extracts_bold_text(self, parsed_output):
        assert "**bold text**" in parsed_output

    def test_extracts_italic_text(self, parsed_output):
        assert "*italic text*" in parsed_output

    def test_extracts_bold_italic_text(self, parsed_output):
        assert "***bold-italic combined***" in parsed_output

    def test_extracts_bullet_content(self, parsed_output):
        assert "Structural parsers read OOXML directly" in parsed_output
        assert "Fastest and lowest memory footprint" in parsed_output
        assert "Hybrid routing combines both approaches" in parsed_output

    def test_extracts_numbered_list_content(self, parsed_output):
        assert "Validate plain text extraction" in parsed_output
        assert "Check emphasis detection" in parsed_output
        assert "Verify real Word table structure" in parsed_output

    def test_extracts_table_header(self, parsed_output):
        assert "Parser" in parsed_output
        assert "Speed" in parsed_output
        assert "Bold Detected" in parsed_output

    def test_extracts_table_rows(self, parsed_output):
        assert "python-pptx" in parsed_output
        assert "Docling" in parsed_output
        assert "VLM (Claude)" in parsed_output

    def test_extracts_table_values(self, parsed_output):
        assert "0.15s" in parsed_output
        assert "1.32s" in parsed_output
        assert "101.68s" in parsed_output

    def test_table_uses_markdown_syntax(self, parsed_output):
        assert "|" in parsed_output

    def test_extracts_stats_block(self, parsed_output):
        assert "Total slides tested" in parsed_output
        assert "Parsers benchmarked" in parsed_output
        assert "python-pptx @ 0.15s" in parsed_output
        assert "$0.22" in parsed_output


# ─── CSV extraction tests ─────────────────────────────────────────────────────

@pytest.mark.skipif(not FIXTURE_CSV.exists(), reason="CSV fixture not found")
class TestDoclingCsvExtraction:
    """
    Runs DoclingDocumentParser against parser_test_fixture.csv.
    Docling converts CSV to a Markdown table.
    """

    @pytest.fixture(scope="class")
    def parsed_output(self):
        parser = DoclingDocumentParser()
        return parser.parse(FIXTURE_CSV.read_bytes(), filename=FIXTURE_CSV.name)

    def test_output_is_non_empty_string(self, parsed_output):
        assert isinstance(parsed_output, str)
        assert len(parsed_output) > 50

    def test_output_uses_markdown_table_syntax(self, parsed_output):
        assert "|" in parsed_output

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
class TestDoclingXlsxExtraction:
    """
    Runs DoclingDocumentParser against parser_test_fixture.xlsx.
    Docling extracts both sheets as Markdown tables.
    """

    @pytest.fixture(scope="class")
    def parsed_output(self):
        parser = DoclingDocumentParser()
        return parser.parse(FIXTURE_XLSX.read_bytes(), filename=FIXTURE_XLSX.name)

    def test_output_is_non_empty_string(self, parsed_output):
        assert isinstance(parsed_output, str)
        assert len(parsed_output) > 50

    def test_output_uses_markdown_table_syntax(self, parsed_output):
        assert "|" in parsed_output

    def test_extracts_benchmark_sheet_headers(self, parsed_output):
        assert "Parser" in parsed_output
        assert "Speed" in parsed_output
        assert "Cost" in parsed_output

    def test_extracts_benchmark_sheet_data(self, parsed_output):
        assert "python-pptx" in parsed_output
        assert "VLM (Claude)" in parsed_output
        assert "0.15s" in parsed_output

    def test_extracts_findings_sheet(self, parsed_output):
        assert "Fastest parser" in parsed_output
        assert "Recommendation" in parsed_output


# ─── PDF extraction tests ─────────────────────────────────────────────────────

@pytest.mark.skipif(not FIXTURE_PDF.exists(), reason="PDF fixture not found")
class TestDoclingPdfExtraction:
    """
    Runs DoclingDocumentParser against parser_test_fixture.pdf — the digital
    PDF rendered from the PPTX fixture. Docling runs its full ML layout
    pipeline (CPU-forced at module level) and reconstructs headings, body
    text, the table, and the stats block.

    This is the slowest test in the suite (~5-60s) because the layout model
    runs on every page. parse_score is 1.0 for a digital PDF; OCR does not
    fire because the text layer is present.
    """

    @pytest.fixture(scope="class")
    def parsed_output(self):
        parser = DoclingDocumentParser()
        return parser.parse(FIXTURE_PDF.read_bytes(), filename=FIXTURE_PDF.name)

    def test_output_is_non_empty_string(self, parsed_output):
        assert isinstance(parsed_output, str)
        assert len(parsed_output) > 500

    def test_extracts_document_title(self, parsed_output):
        assert "Enterprise Document Parser" in parsed_output

    def test_extracts_rich_text_paragraph(self, parsed_output):
        assert "This paragraph contains" in parsed_output
        assert "bold text" in parsed_output
        assert "italic text" in parsed_output

    def test_extracts_bullet_content(self, parsed_output):
        assert "Structural parsers read OOXML directly" in parsed_output
        assert "Fastest and lowest memory footprint" in parsed_output

    def test_extracts_numbered_list_content(self, parsed_output):
        assert "Validate plain text extraction" in parsed_output
        assert "Check emphasis detection" in parsed_output

    def test_extracts_table_rows(self, parsed_output):
        # TABLE FIDELITY FINDING: the PPTX→PDF→Docling round trip is lossy.
        # Docling's table-structure model reconstructs only the first 2 of the
        # 4 data rows from the rendered PDF (python-pptx, Docling). The
        # MarkItDown / Unstructured / VLM rows are dropped. This is expected
        # behaviour for re-extracting a table from a rendered image and is the
        # reason PPTX/DOCX (which read the table from OOXML directly) preserve
        # all rows while PDF does not.
        assert "python-pptx" in parsed_output
        assert "Docling" in parsed_output

    def test_extracts_table_values(self, parsed_output):
        # Values from the two table rows that survive the round trip.
        assert "0.15s" in parsed_output   # python-pptx row
        assert "1.32s" in parsed_output   # Docling row

    def test_table_uses_markdown_syntax(self, parsed_output):
        assert "|" in parsed_output

    def test_extracts_stats_block(self, parsed_output):
        assert "Total slides tested" in parsed_output
        assert "Parsers benchmarked" in parsed_output


# ─── OCR-path tests (EasyOCR actually fires) ─────────────────────────────────

@pytest.mark.skipif(not FIXTURE_HYBRID_PDF.exists(), reason="hybrid PDF fixture not found")
class TestDoclingEasyOcrPath:
    """
    Validates that EasyOCR (the default OCR engine) actually runs and reads
    text from a scanned/image page — the one capability EasyOCR exists for.

    hybrid_fixture.pdf has two pages:
      - Page 1: digital text (a real text layer — OCR does NOT fire here)
      - Page 2: a rasterised image of text (NO text layer — forces OCR)

    Without OCR, page-2 text would be completely absent from the output.
    Its presence is end-to-end proof that EasyOCR fired AND read the pixels.

    OCR is imperfect, so assertions use only the words EasyOCR reads cleanly
    ("Enterprise Memory System", "CONFIDENTIAL", "Page count"). Mangled words
    like "Classification"->"Classitication" are deliberately not asserted on.
    """

    @pytest.fixture(scope="class")
    def parsed_output(self):
        parser = DoclingDocumentParser()  # EasyOCR is the default engine
        return parser.parse(FIXTURE_HYBRID_PDF.read_bytes(), filename=FIXTURE_HYBRID_PDF.name)

    # ── Page 1 (digital text layer — no OCR) ──────────────────────────────────

    def test_extracts_digital_page_text(self, parsed_output):
        assert "This page has a proper text layer" in parsed_output
        assert "python-pptx" in parsed_output

    # ── Page 2 (scanned image — OCR must fire) ────────────────────────────────

    def test_ocr_reads_image_only_text(self, parsed_output):
        # This text exists ONLY as pixels on page 2. If it appears in the
        # output, EasyOCR fired and read it. If OCR were off, it'd be absent.
        assert "Enterprise Memory System" in parsed_output

    def test_ocr_reads_confidential_marker(self, parsed_output):
        assert "CONFIDENTIAL" in parsed_output

    def test_ocr_reads_page_count_label(self, parsed_output):
        assert "Page count" in parsed_output

    # ── ocr_score proves the OCR engine ran ───────────────────────────────────

    def test_ocr_score_is_real_not_nan(self):
        """
        Confirms OCR actually executed by checking the confidence report.
        Uses the parser's OWN converter (with its EasyOCR config), so the
        assertion is tied directly to the parser's configuration.
        """
        import math
        from io import BytesIO
        from docling.datamodel.base_models import DocumentStream

        parser = DoclingDocumentParser()
        converter = parser._get_converter()
        result = converter.convert(
            DocumentStream(name=FIXTURE_HYBRID_PDF.name,
                           stream=BytesIO(FIXTURE_HYBRID_PDF.read_bytes()))
        )
        ocr_score = result.confidence.ocr_score
        assert not math.isnan(ocr_score), (
            "ocr_score is nan — EasyOCR did not fire. The OCR path is broken."
        )
        assert 0.0 <= ocr_score <= 1.0


# ─── Per-format fallback tests (Docling forced to fail → REAL MarkItDown) ─────

# (filename, a substring MarkItDown reliably extracts from that file)
_FALLBACK_CASES = [
    ("parser_test_fixture.pptx", "Enterprise Document Parser"),
    ("parser_test_fixture.docx", "Enterprise Document Parser"),
    ("parser_test_fixture.xlsx", "python-pptx"),
    ("parser_test_fixture.csv",  "python-pptx"),
    ("parser_test_fixture.pdf",  "Enterprise Document Parser"),
]


class TestDoclingFallbackPerFormat:
    """
    For EVERY supported format, force Docling to fail and verify the document
    is still recovered by the REAL MarkItDown fallback (not mocked).

    This is the end-to-end proof that the fallback path works per format:
      - Docling is forced to raise (its converter is patched to blow up)
      - MarkItDown actually parses the real fixture bytes
      - The expected content appears in the output
    """

    @pytest.mark.parametrize(
        "filename,expected_substring",
        _FALLBACK_CASES,
        ids=[c[0] for c in _FALLBACK_CASES],
    )
    def test_fallback_recovers_each_format(self, filename, expected_substring, caplog):
        import logging
        fixture = Path(__file__).parent / "data" / filename
        if not fixture.exists():
            pytest.skip(f"fixture {filename} not found")

        parser = DoclingDocumentParser()

        # Force Docling to fail by making its converter raise. The REAL
        # MarkItDown fallback then has to recover the document.
        with (
            patch.object(parser, "_get_converter",
                         side_effect=RuntimeError("docling forced failure")),
            caplog.at_level(logging.WARNING),
        ):
            result = parser.parse(fixture.read_bytes(), filename=filename)

        # MarkItDown recovered real content
        assert isinstance(result, str)
        assert len(result.strip()) > 50
        assert expected_substring in result, (
            f"{filename}: fallback output missing '{expected_substring}'"
        )

        # The fallback was logged
        assert "parse_warning" in caplog.text
        assert "falling back to markitdown" in caplog.text


# ─── Image description ("alt-text") config + live test ────────────────────────

class TestDoclingImageDescriptionConfig:
    """Fast, no-network tests for the describe_images configuration."""

    def test_describe_images_off_by_default(self):
        parser = DoclingDocumentParser()
        assert parser.describe_images is False

    def test_describe_images_requires_api_url(self):
        # Building the converter with describe_images=True but no URL must fail.
        parser = DoclingDocumentParser(describe_images=True)
        with pytest.raises(ValueError, match="requires image_description_api_url"):
            parser._get_converter()

    def test_describe_images_config_is_stored(self):
        parser = DoclingDocumentParser(
            describe_images=True,
            image_description_api_url="http://localhost:4000/v1/chat/completions",
            image_description_api_key="secret",
            image_description_model="some-vision-model",
        )
        assert parser.describe_images is True
        assert parser.image_description_api_url.endswith("/v1/chat/completions")
        assert parser.image_description_model == "some-vision-model"


_CREDS = _litellm_creds()


@pytest.mark.skipif(
    _CREDS is None or not _proxy_reachable(_CREDS[0]),
    reason="LiteLLM proxy/key not available — skipping live image-description test",
)
class TestDoclingImageDescriptionLive:
    """
    Live test: PDF pipeline image description via the Claude Sonnet vision
    model on the LiteLLM proxy. Skips automatically when the proxy isn't up.

    Proves alt-text generation works end-to-end on a real image: the 3 colored
    squares in parser_test_fixture.pdf get a Claude-generated description.
    """

    def test_pdf_image_gets_description_from_claude(self):
        url, key, model = _CREDS
        parser = DoclingDocumentParser(
            describe_images=True,
            image_description_api_url=url,
            image_description_api_key=key,
            image_description_model=model,
        )
        converter = parser._get_converter()

        from io import BytesIO
        from docling.datamodel.base_models import DocumentStream
        result = converter.convert(
            DocumentStream(name=FIXTURE_PDF.name, stream=BytesIO(FIXTURE_PDF.read_bytes()))
        )

        # At least one picture should carry a non-empty description annotation
        descriptions = []
        for pic in result.document.pictures:
            for ann in getattr(pic, "annotations", []):
                txt = getattr(ann, "text", None)
                if txt:
                    descriptions.append(txt)

        assert descriptions, "No image description produced — alt-text path failed"
        # The fixture images are colored squares; Claude should mention colour/shape
        joined = " ".join(descriptions).lower()
        assert any(word in joined for word in ("square", "color", "colour", "image", "purple", "orange", "teal"))
