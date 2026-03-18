"""
Document Processor Module

This module handles document parsing and content extraction from multiple formats:
- .docx (Word documents)
- .pdf (PDF documents)  
- .txt (Plain text files)

Features:
- Text content extraction
- Table extraction and formatting
- Code block detection and extraction

- Document structure analysis
"""

import os
import re
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum

# DOCX support
try:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False
    print("[DocumentProcessor] python-docx not installed. DOCX support disabled.")

# PDF support
try:
    import PyPDF2
    PYPDF2_AVAILABLE = True
except ImportError:
    PYPDF2_AVAILABLE = False

try:
    import pdfplumber
    PDFPLUMBER_AVAILABLE = True
except ImportError:
    PDFPLUMBER_AVAILABLE = False

PDF_AVAILABLE = PYPDF2_AVAILABLE or PDFPLUMBER_AVAILABLE
if not PDF_AVAILABLE:
    print("[DocumentProcessor] PDF libraries not installed. PDF support disabled.")


class ContentType(Enum):
    """Types of content in a document."""
    TEXT = "text"
    TABLE = "table"
    CODE = "code"
    HEADING = "heading"
    LIST = "list"


@dataclass
class ContentBlock:
    """Represents a content block extracted from a document."""
    content: str
    content_type: ContentType
    position: int
    metadata: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class DocumentProcessor:
    """
    Document Processor for extracting structured content from multiple formats.
    
    Features:
    - Extracts paragraphs, headings, tables, and code blocks
    - Preserves document structure
    - Identifies code snippets using patterns and formatting
    """
    
    # Code detection patterns
    CODE_PATTERNS = [
        r'```[\s\S]*?```',  # Markdown code blocks
        r'`[^`]+`',  # Inline code
        r'^\s{4,}.*$',  # Indented code (4+ spaces)
        r'def\s+\w+\s*\(.*\):',  # Python function
        r'class\s+\w+.*:',  # Python class
        r'import\s+\w+',  # Python import
        r'from\s+\w+\s+import',  # Python from import
        r'function\s+\w+\s*\(.*\)',  # JavaScript function
        r'const\s+\w+\s*=',  # JavaScript const
        r'SELECT\s+.*\s+FROM',  # SQL
        r'CREATE\s+TABLE',  # SQL
        r'<\?php',  # PHP
        r'public\s+class',  # Java
        r'#include\s*<',  # C/C++
    ]
    
    # Code-related style names (common in Word documents)
    CODE_STYLES = [
        'code', 'source', 'snippet', 'console', 'terminal',
        'monospace', 'preformatted', 'listing'
    ]
    
    def __init__(self, detect_code: bool = True):
        """
        Initialize the document processor.
        
        Args:
            detect_code: Whether to detect code blocks
        """
        self.detect_code = detect_code
        self._code_pattern = re.compile(
            '|'.join(self.CODE_PATTERNS),
            re.MULTILINE | re.IGNORECASE
        )
    
    def process_document(self, file_path: str) -> List[ContentBlock]:
        """
        Process a document and extract all content blocks.
        
        Supports: .docx, .pdf, .txt files
        
        Args:
            file_path: Path to the document file
        
        Returns:
            List of ContentBlock objects
        """
        # Normalize path
        file_path = file_path.replace("\\", os.sep).replace("/", os.sep)
        
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Document not found: {file_path}")
        
        # Determine file type and process accordingly
        ext = os.path.splitext(file_path)[1].lower()
        
        if ext == '.docx':
            return self._process_docx(file_path)
        elif ext == '.pdf':
            return self._process_pdf(file_path)
        elif ext == '.txt':
            return self._process_txt(file_path)
        else:
            raise ValueError(f"Unsupported file format: {ext}. Supported: .docx, .pdf, .txt")
    
    def _process_docx(self, file_path: str) -> List[ContentBlock]:
        """Process a Word document (.docx)."""
        if not DOCX_AVAILABLE:
            raise ImportError("python-docx required for .docx files. Install: pip install python-docx")
        
        print(f"[DocumentProcessor] Processing DOCX: {file_path}")
        
        doc = Document(file_path)
        blocks = []
        position = 0
        
        # Process document body
        for element in doc.element.body:
            if element.tag.endswith('p'):  # Paragraph
                para = self._find_paragraph(doc, element)
                if para and para.text.strip():
                    block = self._process_paragraph(para, position)
                    if block:
                        blocks.append(block)
                        position += 1
            
            elif element.tag.endswith('tbl'):  # Table
                table = self._find_table(doc, element)
                if table:
                    block = self._process_table(table, position)
                    if block:
                        blocks.append(block)
                        position += 1
        
        print(f"[DocumentProcessor] Extracted {len(blocks)} content blocks")
        self._print_block_summary(blocks)
        
        return blocks
    
    def _process_pdf(self, file_path: str) -> List[ContentBlock]:
        """Process a PDF document (.pdf)."""
        if not PDF_AVAILABLE:
            raise ImportError("PyPDF2 or pdfplumber required for .pdf files. Install: pip install PyPDF2 pdfplumber")
        
        print(f"[DocumentProcessor] Processing PDF: {file_path}")
        
        blocks = []
        position = 0
        
        # Try pdfplumber first (better table extraction)
        if PDFPLUMBER_AVAILABLE:
            with pdfplumber.open(file_path) as pdf:
                for page_num, page in enumerate(pdf.pages):
                    # Extract text
                    text = page.extract_text()
                    if text:
                        paragraphs = text.split('\n\n')
                        for para_text in paragraphs:
                            para_text = para_text.strip()
                            if para_text:
                                content_type = ContentType.CODE if self._is_code_text(para_text) else ContentType.TEXT
                                blocks.append(ContentBlock(
                                    content=para_text,
                                    content_type=content_type,
                                    position=position,
                                    metadata={"source": "pdf", "page": page_num + 1}
                                ))
                                position += 1
                    
                    # Extract tables
                    tables = page.extract_tables()
                    for table in tables:
                        if table:
                            table_text = self._format_pdf_table(table)
                            if table_text:
                                blocks.append(ContentBlock(
                                    content=table_text,
                                    content_type=ContentType.TABLE,
                                    position=position,
                                    metadata={"source": "pdf", "page": page_num + 1}
                                ))
                                position += 1
        else:
            # Fallback to PyPDF2
            with open(file_path, 'rb') as file:
                reader = PyPDF2.PdfReader(file)
                for page_num, page in enumerate(reader.pages):
                    text = page.extract_text()
                    if text:
                        paragraphs = text.split('\n\n')
                        for para_text in paragraphs:
                            para_text = para_text.strip()
                            if para_text:
                                content_type = ContentType.CODE if self._is_code_text(para_text) else ContentType.TEXT
                                blocks.append(ContentBlock(
                                    content=para_text,
                                    content_type=content_type,
                                    position=position,
                                    metadata={"source": "pdf", "page": page_num + 1}
                                ))
                                position += 1
        
        print(f"[DocumentProcessor] Extracted {len(blocks)} content blocks from PDF")
        self._print_block_summary(blocks)
        
        return blocks
    
    def _process_txt(self, file_path: str) -> List[ContentBlock]:
        """Process a plain text file (.txt)."""
        print(f"[DocumentProcessor] Processing TXT: {file_path}")
        
        blocks = []
        position = 0
        
        with open(file_path, 'r', encoding='utf-8') as file:
            content = file.read()
        
        # Split by double newlines (paragraphs)
        paragraphs = re.split(r'\n\s*\n', content)
        
        for para_text in paragraphs:
            para_text = para_text.strip()
            if para_text:
                # Detect content type
                if self._is_code_text(para_text):
                    content_type = ContentType.CODE
                elif para_text.startswith('#') or para_text.startswith('='):
                    content_type = ContentType.HEADING
                elif para_text.startswith(('-', '*', '•')) or re.match(r'^\d+\.', para_text):
                    content_type = ContentType.LIST
                else:
                    content_type = ContentType.TEXT
                
                blocks.append(ContentBlock(
                    content=para_text,
                    content_type=content_type,
                    position=position,
                    metadata={"source": "txt"}
                ))
                position += 1
        
        print(f"[DocumentProcessor] Extracted {len(blocks)} content blocks from TXT")
        self._print_block_summary(blocks)
        
        return blocks
    
    def _format_pdf_table(self, table: List[List[str]]) -> str:
        """Format a PDF table as text."""
        if not table:
            return ""
        
        rows = []
        for row in table:
            if row:
                cells = [str(cell) if cell else "" for cell in row]
                rows.append(" | ".join(cells))
        
        return "\n".join(rows)
    
    def _is_code_text(self, text: str) -> bool:
        """Check if text looks like code (for PDF/TXT processing)."""
        if not self.detect_code:
            return False
        return bool(self._code_pattern.search(text))
    
    def _find_paragraph(self, doc: Document, element) -> Optional[Paragraph]:
        """Find paragraph object for an element."""
        for para in doc.paragraphs:
            if para._element == element:
                return para
        return None
    
    def _find_table(self, doc: Document, element) -> Optional[Table]:
        """Find table object for an element."""
        for table in doc.tables:
            if table._element == element:
                return table
        return None
    
    def _process_paragraph(
        self,
        para: Paragraph,
        position: int
    ) -> Optional[ContentBlock]:
        """
        Process a paragraph and determine its type.
        
        Args:
            para: Paragraph object
            position: Position in document
        
        Returns:
            ContentBlock or None
        """
        text = para.text.strip()
        if not text:
            return None
        
        # Check if heading
        if para.style and para.style.name.startswith('Heading'):
            return ContentBlock(
                content=text,
                content_type=ContentType.HEADING,
                position=position,
                metadata={
                    "style": para.style.name,
                    "level": self._get_heading_level(para.style.name)
                }
            )
        
        # Check if code
        if self.detect_code and self._is_code(para):
            return ContentBlock(
                content=text,
                content_type=ContentType.CODE,
                position=position,
                metadata={"detected_by": "style_or_pattern"}
            )
        
        # Check if list item
        if self._is_list_item(para):
            return ContentBlock(
                content=text,
                content_type=ContentType.LIST,
                position=position,
                metadata={"style": para.style.name if para.style else "unknown"}
            )
        
        # Regular text
        return ContentBlock(
            content=text,
            content_type=ContentType.TEXT,
            position=position,
            metadata={"style": para.style.name if para.style else "Normal"}
        )
    
    def _process_table(self, table: Table, position: int) -> Optional[ContentBlock]:
        """
        Process a table and convert to structured text.
        
        Args:
            table: Table object
            position: Position in document
        
        Returns:
            ContentBlock with formatted table
        """
        rows = []
        max_cols = 0
        
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            rows.append(cells)
            max_cols = max(max_cols, len(cells))
        
        if not rows:
            return None
        
        # Format as markdown table
        table_text = self._format_table_markdown(rows)
        
        return ContentBlock(
            content=table_text,
            content_type=ContentType.TABLE,
            position=position,
            metadata={
                "rows": len(rows),
                "cols": max_cols,
                "format": "markdown"
            }
        )
    
    def _format_table_markdown(self, rows: List[List[str]]) -> str:
        """
        Format table rows as markdown.
        
        Args:
            rows: List of row data
        
        Returns:
            Markdown formatted table string
        """
        if not rows:
            return ""
        
        # Determine column widths
        max_cols = max(len(row) for row in rows)
        
        # Pad rows to have equal columns
        padded_rows = [
            row + [''] * (max_cols - len(row)) for row in rows
        ]
        
        # Build markdown table
        lines = []
        
        # Header row
        header = padded_rows[0]
        lines.append("| " + " | ".join(header) + " |")
        
        # Separator
        lines.append("| " + " | ".join(["---"] * len(header)) + " |")
        
        # Data rows
        for row in padded_rows[1:]:
            lines.append("| " + " | ".join(row) + " |")
        
        return "\n".join(lines)
    
    def _is_code(self, para: Paragraph) -> bool:
        """
        Check if a paragraph contains code.
        
        Args:
            para: Paragraph to check
        
        Returns:
            True if paragraph appears to be code
        """
        text = para.text
        
        # Check style name
        if para.style:
            style_lower = para.style.name.lower()
            if any(cs in style_lower for cs in self.CODE_STYLES):
                return True
        
        # Check for monospace font
        for run in para.runs:
            if run.font.name and 'mono' in run.font.name.lower():
                return True
            if run.font.name and run.font.name in ['Consolas', 'Courier New', 'Monaco']:
                return True
        
        # Check for code patterns
        if self._code_pattern.search(text):
            return True
        
        return False
    
    def _is_list_item(self, para: Paragraph) -> bool:
        """Check if paragraph is a list item."""
        if para.style:
            style_lower = para.style.name.lower()
            if 'list' in style_lower or 'bullet' in style_lower:
                return True
        return False
    
    def _get_heading_level(self, style_name: str) -> int:
        """Extract heading level from style name."""
        match = re.search(r'\d+', style_name)
        return int(match.group()) if match else 1
    
    def _print_block_summary(self, blocks: List[ContentBlock]):
        """Print summary of extracted blocks."""
        type_counts = {}
        for block in blocks:
            t = block.content_type.value
            type_counts[t] = type_counts.get(t, 0) + 1
        
        print("[DocumentProcessor] Block summary:")
        for t, count in type_counts.items():
            print(f"  - {t}: {count}")
    
    def get_text_content(self, file_path: str) -> str:
        """
        Get all text content from document as a single string.
        
        Args:
            file_path: Path to document
        
        Returns:
            All text content concatenated
        """
        blocks = self.process_document(file_path)
        return "\n\n".join(block.content for block in blocks)
    
    def get_content_by_type(
        self,
        file_path: str,
        content_type: ContentType
    ) -> List[ContentBlock]:
        """
        Get content blocks of a specific type.
        
        Args:
            file_path: Path to document
            content_type: Type to filter by
        
        Returns:
            List of matching ContentBlocks
        """
        blocks = self.process_document(file_path)
        return [b for b in blocks if b.content_type == content_type]
    
    def extract_all(self, file_path: str) -> Dict[str, List[ContentBlock]]:
        """
        Extract all content organized by type.
        
        Args:
            file_path: Path to document
        
        Returns:
            Dictionary mapping content types to blocks
        """
        blocks = self.process_document(file_path)
        result = {}
        
        for block in blocks:
            type_name = block.content_type.value
            if type_name not in result:
                result[type_name] = []
            result[type_name].append(block)
        
        return result


class DocumentBatchProcessor:
    """
    Process multiple documents in batch.
    """
    
    def __init__(self, processor: Optional[DocumentProcessor] = None):
        self.processor = processor or DocumentProcessor()
    
    def process_directory(
        self,
        directory: str,
        recursive: bool = True
    ) -> Dict[str, List[ContentBlock]]:
        """
        Process all .docx files in a directory.
        
        Args:
            directory: Directory path
            recursive: Whether to process subdirectories
        
        Returns:
            Dictionary mapping file paths to content blocks
        """
        results = {}
        
        if recursive:
            for root, dirs, files in os.walk(directory):
                for file in files:
                    if file.endswith('.docx') and not file.startswith('~$'):
                        file_path = os.path.join(root, file)
                        try:
                            blocks = self.processor.process_document(file_path)
                            results[file_path] = blocks
                        except Exception as e:
                            print(f"[BatchProcessor] Error processing {file_path}: {e}")
        else:
            for file in os.listdir(directory):
                if file.endswith('.docx') and not file.startswith('~$'):
                    file_path = os.path.join(directory, file)
                    try:
                        blocks = self.processor.process_document(file_path)
                        results[file_path] = blocks
                    except Exception as e:
                        print(f"[BatchProcessor] Error processing {file_path}: {e}")
        
        return results


def process_docx(file_path: str) -> List[ContentBlock]:
    """
    Convenience function to process a single document.
    
    Args:
        file_path: Path to .docx file
    
    Returns:
        List of ContentBlocks
    """
    processor = DocumentProcessor()
    return processor.process_document(file_path)


def extract_tables(file_path: str) -> List[str]:
    """
    Extract all tables from a document.
    
    Args:
        file_path: Path to .docx file
    
    Returns:
        List of markdown-formatted tables
    """
    processor = DocumentProcessor()
    blocks = processor.get_content_by_type(file_path, ContentType.TABLE)
    return [b.content for b in blocks]


def extract_code(file_path: str) -> List[str]:
    """
    Extract all code blocks from a document.
    
    Args:
        file_path: Path to .docx file
    
    Returns:
        List of code strings
    """
    processor = DocumentProcessor()
    blocks = processor.get_content_by_type(file_path, ContentType.CODE)
    return [b.content for b in blocks]
