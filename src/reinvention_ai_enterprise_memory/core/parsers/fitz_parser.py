"""Fitz (PyMuPDF) document parser for PDF, Word, and text documents."""

import logging
import base64
from io import BytesIO
from importlib import import_module
from typing import Any
import zipfile
import tempfile
import os
import xml.etree.ElementTree as ET
from src.reinvention_ai_enterprise_memory.core.parsers.base_parser import BaseDocumentParser

logger = logging.getLogger(__name__)


class FitzDocumentParser(BaseDocumentParser):
    """
    Document parser using PyMuPDF (fitz) library.
    Supports: PDF, DOCX, DOC, TXT and other formats supported by fitz.
    """
    
    # File types supported by fitz
    SUPPORTED_EXTENSIONS = {'pdf', 'docx', 'doc', 'txt', 'xps', 'epub', 'mobi', 'fb2', 'cbz', 'svg'}
    TEXT_SOURCE_MARKER = "[[SRC_TEXT]]"
    IMAGE_OCR_SOURCE_MARKER = "[[SRC_IMAGE_OCR]]"

    def __init__(
        self,
        litellm_proxy_url: str | None = None,
        litellm_api_key: str | None = None,
        litellm_team_id: str | None = None,
        llm_request_timeout: int | None = None,
        **_: Any,
    ):
        pass

    @staticmethod
    def _load_fitz():
        try:
            return import_module("fitz")
        except Exception as first_error:
            try:
                return import_module("pymupdf")
            except Exception:
                raise ValueError(
                    "PyMuPDF import failed. Ensure `PyMuPDF>=1.24.0` is installed from requirements.txt. "
                    "If the issue persists, remove conflicting package `fitz` and reinstall PyMuPDF. "
                    f"Original error: {first_error}"
                )

    @staticmethod
    def _open_document(fitz: Any, file_bytes: bytes, file_type: str):
        try:
            return fitz.open(stream=file_bytes, filetype=file_type), None
        except Exception as stream_error:
            if file_type not in {"docx", "doc"}:
                raise stream_error

            suffix = f".{file_type}"
            temp_path = None
            try:
                with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
                    temp_file.write(file_bytes)
                    temp_path = temp_file.name
                return fitz.open(temp_path), temp_path
            except Exception:
                if temp_path and os.path.exists(temp_path):
                    os.unlink(temp_path)
                raise stream_error
    
    def parse(self, file_bytes: bytes, filename: str, **kwargs) -> str:
        """
        Parse document using PyMuPDF (fitz).
        
        Args:
            file_bytes: Raw bytes of the document
            filename: Original filename
            **kwargs: Additional parameters (not used for fitz)
            
        Returns:
            str: Extracted text content
            
        Raises:
            ValueError: If parsing fails
        """
        if not self.supports_file_type(filename):
            raise ValueError(
                f"Unsupported file type for FitzParser: {filename}. "
                f"Supported: {', '.join(self.SUPPORTED_EXTENSIONS)}"
            )
        
        try:
            fitz = self._load_fitz()

            # Determine file type from extension
            file_type = self.get_file_extension(filename)

            ocr_parser = None
            if file_type in {'pdf', 'docx'}:
                try:
                    from src.reinvention_ai_enterprise_memory.core.parsers.tesseract_parser import (
                        TesseractDocumentParser,
                    )
                    ocr_parser = TesseractDocumentParser()
                except Exception as ocr_init_error:
                    logger.debug("OCR parser unavailable for PDF fallback: %s", ocr_init_error)

            temp_path = None
            try:
                doc, temp_path = self._open_document(fitz, file_bytes, file_type)
            except Exception as open_error:
                if file_type == 'docx':
                    logger.warning(
                        "PyMuPDF failed to open DOCX %s (%s). Falling back to XML extraction.",
                        filename,
                        open_error,
                    )
                    return self._parse_docx_xml_fallback(file_bytes, filename, ocr_parser)
                raise

            with doc:
                text_parts = []
                for page_num, page in enumerate(doc, start=1):
                    page_parts = []

                    if file_type == 'pdf':
                        blocks = self._get_ordered_blocks(page)
                        if blocks:
                            for block_index, block in enumerate(blocks, start=1):
                                block_type = block.get("type")
                                if block_type == 0:
                                    block_text = self._extract_text_from_block(block)
                                    if block_text:
                                        page_parts.append(f"{self.TEXT_SOURCE_MARKER}{block_text}")
                                elif block_type == 1 and ocr_parser:
                                    image_source, image_text = self._extract_content_from_image_block(
                                        page=page,
                                        block=block,
                                        fitz_module=fitz,
                                        ocr_parser=ocr_parser,
                                        filename=filename,
                                        page_num=page_num,
                                        block_index=block_index,
                                    )
                                    if image_text:
                                        page_parts.append(f"{self.IMAGE_OCR_SOURCE_MARKER}{image_text}")
                        else:
                            page_text = str(page.get_text() or "").strip()
                            if page_text:
                                page_parts.append(f"{self.TEXT_SOURCE_MARKER}{page_text}")
                    else:
                        page_text = str(page.get_text() or "").strip()
                        if page_text:
                            page_parts.append(page_text)

                    if not page_parts and file_type == 'pdf' and ocr_parser:
                        try:
                            pix = page.get_pixmap()
                            image_bytes = pix.tobytes("png")
                            image_source, image_text = self._process_image_bytes(
                                image_bytes=image_bytes,
                                image_name=f"{filename}-page-{page_num}.png",
                                ocr_parser=ocr_parser,
                            )
                            if image_text:
                                page_parts.append(f"{self.IMAGE_OCR_SOURCE_MARKER}{image_text}")
                        except Exception as ocr_error:
                            logger.debug(
                                "OCR fallback failed for %s page %s: %s",
                                filename,
                                page_num,
                                ocr_error,
                            )

                    if page_parts:
                        text_parts.append("\n".join(page_parts))

                if file_type == 'docx' and ocr_parser:
                    docx_image_texts = self._extract_docx_image_ocr_texts(
                        file_bytes=file_bytes,
                        filename=filename,
                        ocr_parser=ocr_parser,
                    )
                    if docx_image_texts:
                        text_parts.extend(docx_image_texts)

                # Join all pages with double newline
                full_text = "\n\n".join(text_parts)

                if not full_text.strip():
                    raise ValueError(f"No text content extracted from document: {filename}")

                return full_text

        except Exception as e:
            raise ValueError(f"Error parsing document with FitzParser: {str(e)}") from e
        finally:
            if 'temp_path' in locals() and temp_path and os.path.exists(temp_path):
                try:
                    os.unlink(temp_path)
                except Exception:
                    pass
    
    def supports_file_type(self, filename: str) -> bool:
        """
        Check if fitz can parse this file type.
        
        Args:
            filename: Name of the file
            
        Returns:
            bool: True if file extension is supported
        """
        extension = self.get_file_extension(filename)
        return extension in self.SUPPORTED_EXTENSIONS

    @staticmethod
    def _get_ordered_blocks(page: Any) -> list[dict[str, Any]]:
        try:
            page_dict = page.get_text("dict")
            blocks = page_dict.get("blocks", [])
            return sorted(
                blocks,
                key=lambda block: (
                    (block.get("bbox") or [0, 0, 0, 0])[1],
                    (block.get("bbox") or [0, 0, 0, 0])[0],
                ),
            )
        except Exception:
            return []

    @staticmethod
    def _extract_text_from_block(block: dict[str, Any]) -> str:
        lines = []
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            line_text = "".join(span.get("text", "") for span in spans).strip()
            if line_text:
                lines.append(line_text)
        return "\n".join(lines).strip()

    def _extract_content_from_image_block(
        self,
        page: Any,
        block: dict[str, Any],
        fitz_module: Any,
        ocr_parser: Any,
        filename: str,
        page_num: int,
        block_index: int,
    ) -> tuple[str, str]:
        try:
            bbox = block.get("bbox")
            if not bbox or len(bbox) != 4:
                return "", ""

            clip_rect = fitz_module.Rect(*bbox)
            if clip_rect.width <= 1 or clip_rect.height <= 1:
                return "", ""

            pix = page.get_pixmap(clip=clip_rect, dpi=300)
            image_bytes = pix.tobytes("png")
            return self._process_image_bytes(
                image_bytes=image_bytes,
                image_name=f"{filename}-page-{page_num}-block-{block_index}.png",
                ocr_parser=ocr_parser,
            )
        except Exception:
            return "", ""

    
    def _parse_docx_xml_fallback(
        self,
        file_bytes: bytes,
        filename: str,
        ocr_parser: Any,
    ) -> str:
        """Extract DOCX text from word/document.xml when PyMuPDF cannot open the file."""
        paragraph_texts: list[str] = []

        with zipfile.ZipFile(BytesIO(file_bytes)) as zf:
            document_xml = zf.read("word/document.xml")

        root = ET.fromstring(document_xml)
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

        for paragraph in root.findall(".//w:body/w:p", ns):
            runs = [node.text for node in paragraph.findall(".//w:t", ns) if node.text]
            line = "".join(runs).strip()
            if line:
                paragraph_texts.append(f"{self.TEXT_SOURCE_MARKER}{line}")

        full_text = "\n\n".join(paragraph_texts).strip()

        if ocr_parser:
            docx_image_texts = self._extract_docx_image_ocr_texts(
                file_bytes=file_bytes,
                filename=filename,
                ocr_parser=ocr_parser,
            )
            if docx_image_texts:
                if full_text:
                    full_text = f"{full_text}\n\n" + "\n\n".join(docx_image_texts)
                else:
                    full_text = "\n\n".join(docx_image_texts)

        if not full_text.strip():
            raise ValueError(f"No text content extracted from document: {filename}")

        return full_text

    def _extract_docx_image_ocr_texts(
        self,
        file_bytes: bytes,
        filename: str,
        ocr_parser: Any,
    ) -> list[str]:
        image_texts: list[str] = []

        try:
            with zipfile.ZipFile(BytesIO(file_bytes)) as zf:
                media_files = sorted(
                    [name for name in zf.namelist() if name.startswith("word/media/")]
                )

                for idx, media_name in enumerate(media_files, start=1):
                    try:
                        image_bytes = zf.read(media_name)
                        image_source, image_text = self._process_image_bytes(
                            image_bytes=image_bytes,
                            image_name=f"{filename}-embedded-image-{idx}.png",
                            ocr_parser=ocr_parser,
                        )
                        if image_text:
                            image_texts.append(f"{self.IMAGE_OCR_SOURCE_MARKER}{image_text}")
                    except Exception as image_error:
                        logger.debug(
                            "DOCX embedded image OCR failed for %s (%s): %s",
                            filename,
                            media_name,
                            image_error,
                        )

        except Exception as docx_ocr_error:
            logger.debug("DOCX image OCR extraction failed for %s: %s", filename, docx_ocr_error)

        return image_texts

    def _process_image_bytes(
        self,
        image_bytes: bytes,
        image_name: str,
        ocr_parser: Any,
    ) -> tuple[str, str]:
        try:
            ocr_text = ocr_parser.parse(image_bytes, image_name).strip()
            if ocr_text:
                return "ocr", ocr_text
        except Exception:
            pass

        return "", ""

    @staticmethod
    def _detect_image_format(image_bytes: bytes) -> str:
        if image_bytes.startswith(b'\xff\xd8\xff'):
            return 'jpeg'
        if image_bytes.startswith(b'\x89PNG'):
            return 'png'
        if image_bytes.startswith(b'GIF8'):
            return 'gif'
        if image_bytes.startswith(b'RIFF') and b'WEBP' in image_bytes[:12]:
            return 'webp'
        if image_bytes.startswith(b'II*\x00') or image_bytes.startswith(b'MM\x00*'):
            return 'tiff'
        return 'jpeg'

    @staticmethod
    def _to_image_data_url(image_bytes: bytes, image_format: str) -> str:
        base64_image = base64.b64encode(image_bytes).decode('utf-8')
        return f"data:image/{image_format};base64,{base64_image}"
