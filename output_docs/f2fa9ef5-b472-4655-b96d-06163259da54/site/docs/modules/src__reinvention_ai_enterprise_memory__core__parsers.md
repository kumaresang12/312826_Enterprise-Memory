# Module — `src/reinvention_ai_enterprise_memory/core/parsers`

_Domain hint: `Enterprise document ingestion and content extraction for AI memory / knowledge base systems`_

## Responsibility

Provides a pluggable document parsing subsystem that extracts text (and OCR'd image content) from a variety of file formats — PDFs, Office documents (Word, Excel, PowerPoint), HTML, raw images, and BPMN XML. It defines a common `BaseDocumentParser` interface, format-specific implementations, a `DocumentTypeDetector` for classifying files and recommending strategies, and a `DocumentParserFactory` for instantiating the correct parser per file type or named strategy. This module is consumed by `src/reinvention_ai_enterprise_memory/core/processors`, which relies on it as the foundational text-extraction layer feeding downstream document processing pipelines.

## Public surface

- `BaseDocumentParser`
- `DocumentParserFactory`
- `FitzDocumentParser`
- `TesseractDocumentParser`
- `ExcelDocumentParser`
- `PowerPointDocumentParser`
- `HTMLDocumentParser`
- `ImageVisionParser`
- `BPMNDocumentParser`
- `MultimodalDocumentParser`
- `DocumentTypeDetector`
- `DocumentType`
- `ContentFormat`

## Collaborators

- `src/reinvention_ai_enterprise_memory/core/processors`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/core/parsers/__init__.py` | This is the parsers package initialization file that aggregates and exposes all parser implementa… | `base_parser`, `fitz_parser`, `tesseract_parser`, … (+6) |
| `src/reinvention_ai_enterprise_memory/core/parsers/base_parser.py` | Defines the abstract base class (BaseDocumentParser) that establishes the interface contract for… | `BaseDocumentParser` |
| `src/reinvention_ai_enterprise_memory/core/parsers/bpmn_parser.py` | This file is responsible for parsing BPMN 2.0 XML files and converting them into human-readable t… | `BPMNDocumentParser` |
| `src/reinvention_ai_enterprise_memory/core/parsers/document_type_detector.py` | This file provides document type detection capabilities by analyzing file extensions and magic by… | `DocumentType`, `ContentFormat`, `DocumentTypeDetector` |
| `src/reinvention_ai_enterprise_memory/core/parsers/excel_parser.py` | This file provides an Excel and CSV document parser that extracts text content from spreadsheet f… | `ExcelDocumentParser` |
| `src/reinvention_ai_enterprise_memory/core/parsers/fitz_parser.py` | This file provides a document parser using PyMuPDF (fitz) to extract text and images from various… | `FitzDocumentParser` |
| `src/reinvention_ai_enterprise_memory/core/parsers/html_parser.py` | This file implements an HTML document parser that extracts clean, readable text from HTML files a… | `HTMLDocumentParser` |
| `src/reinvention_ai_enterprise_memory/core/parsers/image_vision_parser.py` | Provides an ImageVisionParser class that extracts text and metadata from image files using OCR (p… | `ImageVisionParser` |
| `src/reinvention_ai_enterprise_memory/core/parsers/multimodal_parser.py` | Provides a parser for multimodal documents (PDF and DOCX) that extracts both text content and emb… | `MultimodalDocumentParser` |
| `src/reinvention_ai_enterprise_memory/core/parsers/parser_factory.py` | This file implements a factory pattern for creating document parser instances. It provides a cent… | `DocumentParserFactory` |
| `src/reinvention_ai_enterprise_memory/core/parsers/powerpoint_parser.py` | This file provides a PowerPoint document parser that extracts text content from .ppt and .pptx fi… | `PowerPointDocumentParser` |
| `src/reinvention_ai_enterprise_memory/core/parsers/tesseract_parser.py` | This file implements an OCR-based document parser that extracts text from images and scanned PDFs… | `TesseractDocumentParser` |

---

See also: [Modules index](index.md) — every module in this run.
