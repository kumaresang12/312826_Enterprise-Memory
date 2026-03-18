"""HTML document parser for web pages and HTML files."""

import base64
import logging
from importlib import import_module
import mimetypes
import os
import tempfile
from typing import Any
from typing import Optional
import re
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

from src.reinvention_ai_enterprise_memory.core.parsers.base_parser import BaseDocumentParser

logger = logging.getLogger(__name__)


class HTMLDocumentParser(BaseDocumentParser):
    """
    Document parser for HTML files and web pages.
    Extracts clean, readable text from HTML markup.
    
    Features:
    - Removes scripts, styles, and navigation elements
    - Preserves document structure (headings, paragraphs, lists)
    - Extracts table content
    - Converts links to readable format
    - Handles both HTML4 and HTML5
    """
    
    # File types supported by this parser
    SUPPORTED_EXTENSIONS = {'html', 'htm'}
    TEXT_SOURCE_MARKER = "[[SRC_TEXT]]"
    IMAGE_OCR_SOURCE_MARKER = "[[SRC_IMAGE_OCR]]"
    
    def __init__(
        self,
        preserve_structure: bool = True,
        include_links: bool = False,
        extract_tables: bool = True,
        remove_nav: bool = True,
        use_image_ocr: bool = True,
        litellm_proxy_url: str | None = None,
        litellm_api_key: str | None = None,
        litellm_team_id: str | None = None,
        llm_request_timeout: int | None = None,
        **_: Any,
    ):
        """
        Initialize HTML parser.
        
        Args:
            preserve_structure: Preserve heading hierarchy and structure
            include_links: Include link URLs in extracted text
            extract_tables: Extract and format table content
            remove_nav: Remove navigation, header, footer elements
            use_image_ocr: Extract text from inline/base64 HTML images via OCR
        """
        self.preserve_structure = preserve_structure
        self.include_links = include_links
        self.extract_tables = extract_tables
        self.remove_nav = remove_nav
        self.use_image_ocr = use_image_ocr
        self._ocr_parser = None

        if self.use_image_ocr:
            try:
                tesseract_parser_module = import_module(
                    "src.reinvention_ai_enterprise_memory.core.parsers.tesseract_parser"
                )
                self._ocr_parser = tesseract_parser_module.TesseractDocumentParser()
            except Exception as ocr_init_error:
                logger.debug("HTML image OCR unavailable: %s", ocr_init_error)
                self._ocr_parser = None
    
    def parse(self, file_bytes: bytes, filename: str, **kwargs) -> str:
        """
        Parse HTML document and extract text content.
        
        Args:
            file_bytes: Raw bytes of the HTML file
            filename: Original filename
            **kwargs: Additional parameters
                - encoding: str (character encoding, default: 'utf-8')
            
        Returns:
            str: Extracted and cleaned text content
            
        Raises:
            ValueError: If parsing fails or file type not supported
        """
        if not self.supports_file_type(filename):
            raise ValueError(
                f"Unsupported file type for HTML parser: {filename}. "
                f"Supported: {', '.join(self.SUPPORTED_EXTENSIONS)}"
            )
        
        try:
            try:
                BeautifulSoup = import_module("bs4").BeautifulSoup
            except Exception as import_error:
                raise ValueError(
                    "beautifulsoup4 is required for HTML parsing. "
                    "Install with: pip install beautifulsoup4"
                ) from import_error

            # Decode bytes to string
            encoding = kwargs.get('encoding', 'utf-8')
            html_content = file_bytes.decode(encoding, errors='ignore')
            
            # Parse HTML
            soup = BeautifulSoup(html_content, 'html.parser')

            base_tag = soup.find('base')
            base_url = kwargs.get('base_url')
            if not base_url and base_tag and base_tag.get('href'):
                base_url = base_tag.get('href')

            # Remove unwanted elements
            self._remove_unwanted_elements(soup)

            # Extract text based on configuration
            base_path = kwargs.get('base_path') or os.getenv("HTML_IMAGE_BASE_PATH")
            if self.preserve_structure:
                text = self._extract_structured_text(
                    soup,
                    filename=filename,
                    base_url=base_url,
                    base_path=base_path,
                )
            else:
                text = self._extract_plain_text(
                    soup,
                    filename=filename,
                    base_url=base_url,
                    base_path=base_path,
                )

            total_images = len((soup.find('main') or soup.find('article') or soup.find('body') or soup).find_all('img'))
            extracted_image_markers = text.count(self.IMAGE_OCR_SOURCE_MARKER)
            logger.info(
                "HTML image extraction summary for %s: total_images=%s, ocr_extracted=%s",
                filename,
                total_images,
                extracted_image_markers,
            )
            
            # Clean up whitespace
            text = self._clean_whitespace(text)
            
            if not text.strip():
                raise ValueError(f"No text content extracted from HTML: {filename}")
            
            logger.info(f"Extracted {len(text)} characters from HTML document")
            
            return text
            
        except Exception as e:
            logger.error(f"Error parsing HTML document: {str(e)}", exc_info=True)
            raise ValueError(f"Error parsing HTML document: {str(e)}")
    
    def _remove_unwanted_elements(self, soup: Any):
        """
        Remove unwanted HTML elements (scripts, styles, etc.).
        
        Args:
            soup: BeautifulSoup object (modified in place)
        """
        # Elements to remove
        unwanted_tags = ['script', 'style', 'meta', 'link', 'noscript']
        
        if self.remove_nav:
            unwanted_tags.extend(['nav', 'header', 'footer', 'aside'])
        
        # Remove all unwanted tags
        for tag in unwanted_tags:
            for element in soup.find_all(tag):
                element.decompose()
        
        # Remove comments
        for comment in soup.find_all(string=lambda text: isinstance(text, str) and text.strip().startswith('<!--')):
            comment.extract()
    
    def _extract_structured_text(
        self,
        soup: Any,
        filename: str,
        base_url: str | None = None,
        base_path: str | None = None,
    ) -> str:
        """
        Extract text while preserving document structure.
        
        Args:
            soup: BeautifulSoup object
            
        Returns:
            Structured text content
        """
        text_parts = []
        
        # Extract title
        title = soup.find('title')
        if title and title.string:
            text_parts.append(f"{self.TEXT_SOURCE_MARKER}=== {title.string.strip()} ===\n")
        
        # Extract main content
        main_content = soup.find('main') or soup.find('article') or soup.find('body') or soup
        
        # Process elements in order
        for element in main_content.descendants:
            if element.name is None:
                continue
            
            # Headings
            if element.name in ['h1', 'h2', 'h3', 'h4', 'h5', 'h6']:
                level = int(element.name[1])
                prefix = '#' * level
                text = element.get_text(strip=True)
                if text:
                    text_parts.append(f"{self.TEXT_SOURCE_MARKER}\n{prefix} {text}\n")
            
            # Paragraphs
            elif element.name == 'p':
                text = element.get_text(strip=True)
                if text:
                    text_parts.append(f"{self.TEXT_SOURCE_MARKER}{text}\n")
            
            # Lists
            elif element.name in ['ul', 'ol']:
                list_text = self._extract_list_text(element)
                if list_text:
                    text_parts.append(f"{self.TEXT_SOURCE_MARKER}{list_text}")
            
            # Tables
            elif self.extract_tables and element.name == 'table':
                table_text = self._extract_table_text(element)
                if table_text:
                    text_parts.append(f"{self.TEXT_SOURCE_MARKER}{table_text}")

            # Images
            elif element.name == 'img':
                image_content = self._extract_image_content_text(
                    element,
                    filename=filename,
                    base_url=base_url,
                    base_path=base_path,
                )
                if image_content:
                    text_parts.append(f"{image_content}\n")
            
            # Links (if enabled)
            elif self.include_links and element.name == 'a':
                href = element.get('href', '')
                text = element.get_text(strip=True)
                if text and href:
                    text_parts.append(f"{self.TEXT_SOURCE_MARKER}[{text}]({href})")
        
        return ''.join(text_parts)
    
    def _extract_plain_text(
        self,
        soup: Any,
        filename: str,
        base_url: str | None = None,
        base_path: str | None = None,
    ) -> str:
        """
        Extract plain text without structure.
        
        Args:
            soup: BeautifulSoup object
            
        Returns:
            Plain text content
        """
        # Find main content area
        main_content = soup.find('main') or soup.find('article') or soup.find('body') or soup
        
        # Get text
        text = main_content.get_text(separator='\n', strip=True)

        image_parts = []
        for img in main_content.find_all('img'):
            image_content = self._extract_image_content_text(
                img,
                filename=filename,
                base_url=base_url,
                base_path=base_path,
            )
            if image_content:
                image_parts.append(image_content)

        if image_parts:
            text = f"{self.TEXT_SOURCE_MARKER}{text}\n\n" + "\n".join(image_parts)
        else:
            text = f"{self.TEXT_SOURCE_MARKER}{text}"
        
        return text

    def _extract_image_content_text(
        self,
        image_element: Any,
        filename: str,
        base_url: str | None = None,
        base_path: str | None = None,
    ) -> str:
        src = (image_element.get('src') or '').strip()
        if not src:
            src = self._resolve_image_src_from_alternatives(image_element)
        if not src:
            return ""

        temp_image_path: str | None = None
        try:
            image_bytes, image_suffix = self._load_image_bytes(
                src=src,
                base_url=base_url,
                base_path=base_path,
            )
            if not image_bytes:
                logger.debug("No image bytes resolved for HTML image source: %s", src)
                return ""

            temp_image_path = self._write_temp_image(image_bytes, image_suffix)
            logger.debug("HTML image downloaded to temp file for OCR: %s", temp_image_path)
            with open(temp_image_path, 'rb') as temp_image_file:
                temp_image_bytes = temp_image_file.read()

            ocr_parser = self._ocr_parser
            if self.use_image_ocr and ocr_parser is not None:
                ocr_text = ocr_parser.parse(
                    temp_image_bytes,
                    os.path.basename(temp_image_path),
                ).strip()
                if ocr_text:
                    return f"{self.IMAGE_OCR_SOURCE_MARKER}{ocr_text}"

            return ""
        except Exception as image_ocr_error:
            logger.debug("HTML image OCR failed for %s: %s", filename, image_ocr_error)
            return ""
        finally:
            if temp_image_path:
                self._delete_temp_file(temp_image_path)

    @staticmethod
    def _load_image_bytes(
        src: str,
        base_url: str | None = None,
        base_path: str | None = None,
    ) -> tuple[bytes | None, str]:
        if src.startswith("//"):
            src = f"https:{src}"

        if src.startswith('data:image'):
            try:
                header, encoded_data = src.split(',', 1)
                image_suffix = '.png'
                if ';base64' in header:
                    mime_type = header.split(';')[0].split(':', 1)[-1]
                    guessed_suffix = mimetypes.guess_extension(mime_type)
                    if guessed_suffix:
                        image_suffix = guessed_suffix
                return base64.b64decode(encoded_data), image_suffix
            except Exception:
                return None, '.png'

        try:
            requests = import_module("requests")
        except Exception:
            requests = None

        resolved_src = src
        if base_url and not src.startswith(("http://", "https://", "file://")):
            resolved_src = urljoin(base_url, src)

        parsed_src = urlparse(resolved_src)
        image_suffix = os.path.splitext(parsed_src.path)[1] or '.png'

        if resolved_src.startswith(("http://", "https://")):
            # Remote image fetching is enabled by default for HTML image OCR.
            # Set HTML_PARSER_ALLOW_REMOTE_IMAGE_FETCH to a falsy value to disable.
            allow_remote = os.environ.get("HTML_PARSER_ALLOW_REMOTE_IMAGE_FETCH", "true")
            if allow_remote.lower() not in {"1", "true", "yes", "on"}:
                logger.debug(
                    "Remote image fetch blocked for URL %s; enable via HTML_PARSER_ALLOW_REMOTE_IMAGE_FETCH",
                    resolved_src,
                )
                return None, image_suffix

            if requests is not None:
                try:
                    response = requests.get(resolved_src, timeout=20)
                    response.raise_for_status()
                    content_type = response.headers.get("Content-Type", "")
                    mime_suffix = (
                        mimetypes.guess_extension(content_type.split(';')[0])
                        if content_type
                        else None
                    )
                    return response.content, mime_suffix or image_suffix
                except Exception as request_error:
                    logger.debug("Requests-based HTML image download failed for %s: %s", resolved_src, request_error)

            try:
                request = Request(
                    resolved_src,
                    headers={"User-Agent": "EnterpriseMemoryHTMLParser/1.0"},
                )
                with urlopen(request, timeout=20) as response:
                    response_body = response.read()
                    content_type = response.headers.get("Content-Type", "")
                    mime_suffix = (
                        mimetypes.guess_extension(content_type.split(';')[0])
                        if content_type
                        else None
                    )
                    return response_body, mime_suffix or image_suffix
            except Exception as url_error:
                logger.debug("urllib-based HTML image download failed for %s: %s", resolved_src, url_error)
                return None, image_suffix

        if resolved_src.startswith("file://"):
            local_path = parsed_src.path
            if os.name == "nt" and local_path.startswith('/'):
                local_path = local_path[1:]
            if os.path.isfile(local_path):
                try:
                    with open(local_path, 'rb') as local_file:
                        return local_file.read(), image_suffix
                except Exception:
                    return None, image_suffix
            return None, image_suffix

        candidate_path = resolved_src
        if base_path and not os.path.isabs(candidate_path):
            candidate_path = os.path.join(base_path, candidate_path)

        if os.path.isfile(candidate_path):
            try:
                with open(candidate_path, 'rb') as local_file:
                    local_suffix = os.path.splitext(candidate_path)[1] or image_suffix
                    return local_file.read(), local_suffix
            except Exception:
                return None, image_suffix

        return None, image_suffix

    @staticmethod
    def _resolve_image_src_from_alternatives(image_element: Any) -> str:
        candidates = [
            image_element.get('data-src'),
            image_element.get('data-original'),
            image_element.get('data-lazy-src'),
            image_element.get('data-url'),
        ]

        srcset = image_element.get('srcset') or image_element.get('data-srcset')
        if srcset:
            first_srcset = srcset.split(',')[0].strip().split(' ')[0].strip()
            if first_srcset:
                candidates.insert(0, first_srcset)

        for candidate in candidates:
            if candidate and str(candidate).strip():
                return str(candidate).strip()

        return ""

    @staticmethod
    def _write_temp_image(image_bytes: bytes, image_suffix: str) -> str:
        suffix = image_suffix if image_suffix.startswith('.') else f".{image_suffix}"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
            temp_file.write(image_bytes)
            return temp_file.name

    @staticmethod
    def _delete_temp_file(file_path: str) -> None:
        try:
            os.remove(file_path)
        except Exception:
            pass
    
    def _extract_list_text(self, list_element) -> str:
        """
        Extract text from list elements (ul/ol).
        
        Args:
            list_element: BeautifulSoup list element
            
        Returns:
            Formatted list text
        """
        list_parts = []
        is_ordered = list_element.name == 'ol'
        
        for idx, li in enumerate(list_element.find_all('li', recursive=False), start=1):
            text = li.get_text(strip=True)
            if text:
                prefix = f"{idx}." if is_ordered else "•"
                list_parts.append(f"{prefix} {text}")
        
        if list_parts:
            return '\n'.join(list_parts) + '\n\n'
        
        return ''
    
    def _extract_table_text(self, table_element) -> str:
        """
        Extract and format table content.
        
        Args:
            table_element: BeautifulSoup table element
            
        Returns:
            Formatted table text
        """
        try:
            table_parts = ["\n[Table]"]
            
            # Extract rows
            rows = table_element.find_all('tr')
            
            for row in rows:
                # Get all cells (th and td)
                cells = row.find_all(['th', 'td'])
                cell_texts = [cell.get_text(strip=True) for cell in cells]
                
                if any(cell_texts):  # Only add non-empty rows
                    row_text = " | ".join(cell_texts)
                    table_parts.append(row_text)
            
            table_parts.append("")  # Blank line after table
            
            return '\n'.join(table_parts)
            
        except Exception as e:
            logger.debug(f"Error extracting table: {e}")
            return ""
    
    def _clean_whitespace(self, text: str) -> str:
        """
        Clean up excessive whitespace and normalize line breaks.
        
        Args:
            text: Input text
            
        Returns:
            Cleaned text
        """
        # Replace multiple spaces with single space
        text = re.sub(r' +', ' ', text)
        
        # Replace multiple newlines with maximum of 2
        text = re.sub(r'\n{3,}', '\n\n', text)
        
        # Remove leading/trailing whitespace from lines
        lines = [line.strip() for line in text.split('\n')]
        text = '\n'.join(lines)
        
        return text.strip()
    
    def supports_file_type(self, filename: str) -> bool:
        """
        Check if this parser can handle the file type.
        
        Args:
            filename: Name of the file
            
        Returns:
            bool: True if file extension is supported
        """
        extension = self.get_file_extension(filename)
        return extension in self.SUPPORTED_EXTENSIONS
    
    @staticmethod
    def extract_metadata(file_bytes: bytes) -> dict:
        """
        Extract metadata from HTML document.
        
        Args:
            file_bytes: HTML file bytes
            
        Returns:
            Dictionary of metadata
        """
        try:
            try:
                BeautifulSoup = import_module("bs4").BeautifulSoup
            except Exception as import_error:
                raise ValueError(
                    "beautifulsoup4 is required for HTML parsing. "
                    "Install with: pip install beautifulsoup4"
                ) from import_error

            html_content = file_bytes.decode('utf-8', errors='ignore')
            soup = BeautifulSoup(html_content, 'html.parser')
            
            metadata = {}
            
            # Title
            title = soup.find('title')
            if title and title.string:
                metadata['title'] = title.string.strip()
            
            # Meta tags
            for meta in soup.find_all('meta'):
                name = meta.get('name') or meta.get('property')
                content = meta.get('content')
                
                if name and content:
                    metadata[name] = content
            
            return metadata
            
        except Exception as e:
            logger.debug(f"Error extracting HTML metadata: {e}")
            return {}
