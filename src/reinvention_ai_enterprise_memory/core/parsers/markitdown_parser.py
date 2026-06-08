"""MarkItDown document parser — Microsoft's multi-format Markdown converter."""

import logging
from io import BytesIO
from typing import Any

from src.reinvention_ai_enterprise_memory.core.parsers.base_parser import BaseDocumentParser

logger = logging.getLogger(__name__)


class MarkItDownDocumentParser(BaseDocumentParser):
    """
    Document parser using MarkItDown (Microsoft, MIT license).
    Converts a wide range of file types to Markdown-formatted plain text.

    Broad format coverage: PDF, DOCX, PPTX, XLSX, HTML, Markdown, plain
    text, and images (when an llm_client is provided for alt-text generation).

    Note: PPTX emphasis (bold/italic) is not preserved — MarkItDown's PPTX
    backend does not surface run-level font attributes. For structure-aware
    PPTX parsing use PowerPointDocumentParser instead.

    Installation:
        pip install markitdown
        pip install markitdown[all]   # full format support (docx, xlsx, etc.)
    """

    SUPPORTED_EXTENSIONS = {
        'pdf',
        'docx', 'doc',
        'pptx', 'ppt',
        'xlsx', 'xls', 'xlsm', 'csv',
        'html', 'htm',
        'md', 'txt',
        'png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp',
    }

    def __init__(
        self,
        enable_plugins: bool = False,
        describe_images: bool = False,
        image_description_api_url: str | None = None,
        image_description_api_key: str | None = None,
        image_description_model: str | None = None,
        **_: Any,
    ) -> None:
        """
        Args:
            enable_plugins: Enable MarkItDown community plugins (audio
                transcription, YouTube, etc.). Disabled by default.

            describe_images: When True, extract text/descriptions from embedded
                images via a vision LLM. Unlike Docling (PDF-only), MarkItDown
                covers images across **PDF, DOCX, PPTX, XLSX** — it uses the
                native llm_client (image descriptions for pptx/images) plus the
                markitdown-ocr plugin (OCR of embedded images in all four
                office formats). Off by default — adds a vision-LLM call per
                image (cost + latency). Requires the markitdown-ocr plugin and
                an OpenAI-compatible client (pip install markitdown-ocr openai).
            image_description_api_url: OpenAI-compatible endpoint. Accepts the
                base ("http://host:4000/v1") or the full chat-completions URL
                ("http://host:4000/v1/chat/completions") — the suffix is
                stripped automatically. Required when describe_images=True.
            image_description_api_key: Bearer token for that endpoint.
            image_description_model: Vision-capable model id (e.g. a Claude).
        """
        self.enable_plugins = enable_plugins
        self.describe_images = describe_images
        self.image_description_api_url = image_description_api_url
        self.image_description_api_key = image_description_api_key
        self.image_description_model = image_description_model
        # Lazily instantiated in _get_client() to defer the import cost.
        self._client = None

    def _get_client(self):
        """Return a shared MarkItDown instance, creating it on first call."""
        if self._client is None:
            try:
                from markitdown import MarkItDown
            except ImportError as e:
                raise ValueError(
                    "markitdown is required for MarkItDownDocumentParser. "
                    "Install with: pip install markitdown"
                ) from e

            if self.describe_images:
                # Image OCR/description across all office formats via the
                # markitdown-ocr plugin + a vision LLM. Needs plugins enabled
                # and an OpenAI-compatible client.
                if not self.image_description_api_url:
                    raise ValueError(
                        "describe_images=True requires image_description_api_url "
                        "(an OpenAI-compatible vision endpoint)."
                    )
                try:
                    from openai import OpenAI
                except ImportError as e:
                    raise ValueError(
                        "describe_images=True requires the openai client. "
                        "Install with: pip install markitdown-ocr openai"
                    ) from e

                # OpenAI client wants the base URL; strip a chat-completions
                # suffix if the caller passed the full endpoint.
                base_url = self.image_description_api_url
                if base_url.endswith("/chat/completions"):
                    base_url = base_url[: -len("/chat/completions")]

                llm_client = OpenAI(
                    base_url=base_url,
                    api_key=self.image_description_api_key or "not-needed",
                )
                self._client = MarkItDown(
                    enable_plugins=True,   # markitdown-ocr requires plugins on
                    llm_client=llm_client,
                    llm_model=self.image_description_model,
                )
            else:
                self._client = MarkItDown(enable_plugins=self.enable_plugins)
        return self._client

    def parse(self, file_bytes: bytes, filename: str, **kwargs) -> str:
        """
        Parse a single document and return extracted text as Markdown.

        Args:
            file_bytes: Raw bytes of the document.
            filename: Original filename — used as a format hint via extension.
            **kwargs:
                mime_type (str): Optional MIME type hint for format detection.

        Returns:
            str: Extracted content in Markdown format.

        Raises:
            ValueError: If the file type is unsupported, the library is
                missing, or parsing produces no output.
        """
        if not self.supports_file_type(filename):
            raise ValueError(
                f"Unsupported file type for MarkItDownDocumentParser: {filename}. "
                f"Supported: {', '.join(sorted(self.SUPPORTED_EXTENSIONS))}"
            )

        try:
            from markitdown import StreamInfo
        except ImportError as e:
            raise ValueError(
                "markitdown is required for MarkItDownDocumentParser. "
                "Install with: pip install markitdown"
            ) from e

        try:
            client = self._get_client()
            ext = (
                "." + self.get_file_extension(filename)
                if "." in filename
                else None
            )
            stream_info = StreamInfo(
                mimetype=kwargs.get("mime_type"),
                extension=ext,
                filename=filename,
            )
            result = client.convert_stream(BytesIO(file_bytes), stream_info=stream_info)
            text = result.text_content or ""

            if not text.strip():
                raise ValueError(
                    f"No text content extracted from document: {filename}"
                )

            logger.info(
                "MarkItDownDocumentParser extracted %d chars from '%s'",
                len(text), filename,
            )
            return text

        except ValueError:
            raise
        except Exception as e:
            raise ValueError(
                f"Error parsing document with MarkItDownDocumentParser: {e}"
            ) from e

    def supports_file_type(self, filename: str) -> bool:
        """Return True if MarkItDown can handle this file's extension."""
        return self.get_file_extension(filename) in self.SUPPORTED_EXTENSIONS
