"""Docling document parser — IBM/HuggingFace ML-based multi-format parser."""

import logging
from io import BytesIO
from typing import Any, Literal

from src.reinvention_ai_enterprise_memory.core.parsers.base_parser import BaseDocumentParser

logger = logging.getLogger(__name__)

OcrEngine = Literal["easyocr", "rapidocr"]


class DoclingDocumentParser(BaseDocumentParser):
    """
    Document parser using Docling (IBM/HuggingFace, MIT license).
    Supports: PDF, DOCX, PPTX, XLSX, HTML, Markdown.

    Uses ML-based layout understanding for high-fidelity extraction —
    particularly strong on PDFs with complex layouts, tables, and figures.

    OCR engine (applies to PDF only — all other formats read text directly):
        "easyocr"  — default; 80+ languages, more accurate on complex layouts
        "rapidocr" — lighter, faster, fewer languages

    Note on PPTX: Docling converts PPTX → PDF internally before running
    its layout model. This means run-level font emphasis (bold/italic) is
    not preserved for PPTX inputs. Use PowerPointDocumentParser when
    emphasis fidelity matters for slides.

    Installation:
        pip install docling
        pip install "docling[easyocr]"   # required when ocr_engine="easyocr"
    """

    SUPPORTED_EXTENSIONS = {
        'pdf', 'docx', 'doc',
        'pptx', 'ppt',
        'xlsx', 'xls', 'xlsm',
        'csv',
        'html', 'htm',
        'md',
    }

    def __init__(
        self,
        ocr_engine: OcrEngine = "easyocr",
        describe_images: bool = False,
        image_description_api_url: str | None = None,
        image_description_api_key: str | None = None,
        image_description_model: str | None = None,
        image_description_prompt: str = (
            "Describe this image in 1-2 sentences for a document search index."
        ),
        **_: Any,
    ) -> None:
        """
        Args:
            ocr_engine: OCR engine for PDF scanned pages ("easyocr" | "rapidocr").
                        No effect on PPTX / DOCX / XLSX / HTML / MD.

            describe_images: When True, generate text descriptions ("alt-text")
                for images via a remote vision LLM. **PDF pipeline ONLY** —
                Docling's office-format pipeline (SimplePipeline, used for
                PPTX/DOCX/XLSX) does not run enrichment, so image description
                is impossible there regardless of this flag. Off by default
                because it adds a vision-LLM call per image (cost + latency).
            image_description_api_url: OpenAI-compatible endpoint
                (e.g. the LiteLLM proxy "http://host:4000/v1/chat/completions").
                Required when describe_images=True.
            image_description_api_key: Bearer token for that endpoint.
            image_description_model: Model id (e.g. a vision-capable Claude).
            image_description_prompt: Prompt sent with each image.

        Why lazy initialisation:
            DocumentConverter() triggers Docling to load its ML models (layout
            model, TableFormer, EasyOCR/RapidOCR) into memory — 3-10 s and
            500 MB+ RAM. Deferring to the first parse() call keeps boot fast
            and only loads models when a document is actually parsed. The
            converter is then cached in self._converter and reused.
        """
        self.ocr_engine = ocr_engine
        self.describe_images = describe_images
        self.image_description_api_url = image_description_api_url
        self.image_description_api_key = image_description_api_key
        self.image_description_model = image_description_model
        self.image_description_prompt = image_description_prompt
        self._converter = None

    def _get_converter(self):
        """Return the cached DocumentConverter, creating it on first call."""
        if self._converter is None:
            try:
                from docling.document_converter import DocumentConverter, PdfFormatOption
                from docling.datamodel.base_models import InputFormat
                from docling.datamodel.pipeline_options import PdfPipelineOptions
            except ImportError as e:
                raise ValueError(
                    "docling is required for DoclingDocumentParser. "
                    "Install with: pip install docling"
                ) from e

            if self.ocr_engine == "easyocr":
                try:
                    from docling.datamodel.pipeline_options import EasyOcrOptions
                    ocr_options = EasyOcrOptions(lang=["en"])
                except ImportError as e:
                    raise ValueError(
                        "EasyOCR is not installed. "
                        "Install with: pip install \"docling[easyocr]\""
                    ) from e
            else:
                from docling.datamodel.pipeline_options import RapidOcrOptions
                ocr_options = RapidOcrOptions()

            pdf_pipeline_options = PdfPipelineOptions(ocr_options=ocr_options)

            # Image description ("alt-text") — PDF pipeline ONLY. The office
            # SimplePipeline does not run enrichment, so this cannot apply to
            # PPTX/DOCX/XLSX even if requested.
            if self.describe_images:
                if not self.image_description_api_url:
                    raise ValueError(
                        "describe_images=True requires image_description_api_url "
                        "(an OpenAI-compatible vision endpoint)."
                    )
                from docling.datamodel.pipeline_options import PictureDescriptionApiOptions

                headers = {}
                if self.image_description_api_key:
                    headers["Authorization"] = f"Bearer {self.image_description_api_key}"
                params = {}
                if self.image_description_model:
                    params["model"] = self.image_description_model

                pdf_pipeline_options.do_picture_description = True
                pdf_pipeline_options.enable_remote_services = True
                pdf_pipeline_options.generate_picture_images = True
                pdf_pipeline_options.picture_description_options = PictureDescriptionApiOptions(
                    url=self.image_description_api_url,
                    headers=headers,
                    params=params,
                    prompt=self.image_description_prompt,
                    timeout=90,
                )

            self._converter = DocumentConverter(
                format_options={
                    InputFormat.PDF: PdfFormatOption(pipeline_options=pdf_pipeline_options)
                }
            )
            logger.info(
                "DoclingDocumentParser initialised with OCR engine: %s "
                "(describe_images=%s)", self.ocr_engine, self.describe_images
            )
        return self._converter

    def parse(self, file_bytes: bytes, filename: str, **kwargs) -> str:
        """
        Parse document using Docling and return extracted text as Markdown.

        Docling is the primary parser. If it raises an exception OR returns
        empty text, a parse_warning is logged and the document is handed to
        MarkItDown as a universal fallback (MarkItDown covers the same
        formats — PDF, DOCX, PPTX, XLSX, CSV, HTML). Only if BOTH parsers
        fail does this method raise.

        Args:
            file_bytes: Raw bytes of the document.
            filename: Original filename — used as a format hint via the extension.
            **kwargs: Forwarded to the fallback parser (e.g. mime_type).

        Returns:
            str: Extracted content in Markdown format (from Docling, or
                 MarkItDown if Docling failed).

        Raises:
            ValueError: If the file type is unsupported, or if BOTH Docling
                and the MarkItDown fallback fail.
        """
        if not self.supports_file_type(filename):
            raise ValueError(
                f"Unsupported file type for DoclingDocumentParser: {filename}. "
                f"Supported: {', '.join(sorted(self.SUPPORTED_EXTENSIONS))}"
            )

        # ── Primary: Docling ──────────────────────────────────────────────
        try:
            from docling.datamodel.base_models import DocumentStream

            converter = self._get_converter()
            stream = DocumentStream(name=filename, stream=BytesIO(file_bytes))
            result = converter.convert(stream)
            doc = result.document

            # escape_html=False   — keeps & as & (avoids &amp; noise)
            # escape_underscores=False — keeps underscores readable
            text = doc.export_to_markdown(
                escape_html=False,
                escape_underscores=False,
            )

            if text.strip():
                logger.info(
                    "DoclingDocumentParser extracted %d chars from '%s'",
                    len(text), filename,
                )
                return text

            # Docling succeeded but produced nothing usable → fall back.
            reason = "empty_output"
            logger.warning(
                "parse_warning: docling returned empty text | file=%s reason=%s",
                filename, reason,
            )

        except Exception as e:
            # Docling raised (conversion error, missing lib, etc.) → fall back.
            reason = f"{type(e).__name__}: {e}"
            logger.warning(
                "parse_warning: docling raised during parse | file=%s reason=%s",
                filename, reason,
            )

        # ── Fallback: MarkItDown ──────────────────────────────────────────
        return self._fallback_to_markitdown(file_bytes, filename, reason, **kwargs)

    @staticmethod
    def _fallback_to_markitdown(
        file_bytes: bytes, filename: str, docling_reason: str, **kwargs
    ) -> str:
        """
        Universal fallback: parse the document with MarkItDown after Docling
        failed. MarkItDown is imported lazily so it's only loaded on a miss.

        Raises:
            ValueError: If MarkItDown also fails — the document is genuinely
                unparseable by both engines.
        """
        from src.reinvention_ai_enterprise_memory.core.parsers.markitdown_parser import (
            MarkItDownDocumentParser,
        )

        logger.warning(
            "parse_warning: falling back to markitdown | file=%s docling_reason=%s",
            filename, docling_reason,
        )
        try:
            text = MarkItDownDocumentParser().parse(file_bytes, filename, **kwargs)
            logger.info(
                "MarkItDown fallback extracted %d chars from '%s'",
                len(text), filename,
            )
            return text
        except Exception as e:
            raise ValueError(
                f"Both Docling and MarkItDown failed for '{filename}'. "
                f"Docling: {docling_reason}. "
                f"MarkItDown: {type(e).__name__}: {e}"
            ) from e

    def supports_file_type(self, filename: str) -> bool:
        """Return True if Docling can handle this file's extension."""
        return self.get_file_extension(filename) in self.SUPPORTED_EXTENSIONS
