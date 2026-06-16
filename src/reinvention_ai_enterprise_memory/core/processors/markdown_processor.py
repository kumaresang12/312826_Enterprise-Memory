"""
Markdown Processor
==================
Post-processing stage for parser output (Docling / MarkItDown markdown),
applied AFTER :meth:`DocumentProcessor.read_document_from_bytes` and BEFORE
the chunker runs.

Raw parser markdown keeps the document's semantic structure (headings, tables,
code blocks, lists) but also carries artifacts: mojibake from encoding
mismatches (``â€”``/``â`` for ``—``, ``Â£`` for ``£``), repeated page
headers/footers, OCR garble, and inconsistent heading levels. Feeding that
straight into a chunker produces low-quality chunks. This module returns a
single cleaned markdown string (plus document-level metadata) that is ready to
hand to a structure-aware chunker such as Docling's HybridChunker.

Design note — atomic blocks:
    By default (``extract_blocks=False``) tables, code blocks, and figures are
    kept FULLY INTACT inline in the cleaned markdown; the chunker is trusted to
    preserve them as atomic units. There is no separate JSON/side-channel.
    Cleaning and heading-normalization are block-aware, so a table's ``|---|``
    delimiter is never dropped as garble and a ``#`` inside a code fence is
    never renumbered as a heading. The legacy ``extract_blocks=True`` mode
    instead pulls each block out into an :class:`AtomicBlock` (tables get an NL
    summary) and replaces it inline with a reference line.

Steps (labelled per the user story) and their methods:
    Step 1 - Clean output (encoding + artifacts) -> repair_mojibake() + clean_output()
    Step 2 - Normalize heading hierarchy         -> normalize_heading_hierarchy()
    Step 3 - Extract document metadata           -> extract_metadata()
    Step 4 - Atomic blocks (kept inline; legacy: isolated) -> isolate_atomic_blocks()

Actual execution order in :meth:`process`:
    1. repair_mojibake()             — two passes: reversible cp1252<->utf-8
       round-trip, then best-effort lossy-remnant fixes (a dropped byte left a
       bare ``â``, mapped by context to em/en-dash or apostrophe).
    2. isolate_atomic_blocks()       — only when extract_blocks=True (legacy).
    3. clean_output()                — block-aware artifact/whitespace removal.
    4. normalize_heading_hierarchy() — block-aware heading-jump correction.
    5. extract_metadata()            — on the cleaned body.

The orchestrating entrypoint is :meth:`process`, which returns a
:class:`ProcessedMarkdown` carrying the cleaned markdown (for the chunker), the
document-level metadata (attach as payload to every chunk), and — only in
legacy ``extract_blocks=True`` mode — the list of :class:`AtomicBlock`
instances (empty by default).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


# File extension -> human-readable document type, for Step 3 metadata.
_EXTENSION_DOC_TYPE: Dict[str, str] = {
    "pdf": "PDF",
    "docx": "DOCX",
    "doc": "DOC",
    "pptx": "PPTX",
    "ppt": "PPT",
    "xlsx": "XLSX",
    "xls": "XLS",
    "xlsm": "XLSM",
    "csv": "CSV",
    "html": "HTML",
    "htm": "HTML",
    "md": "Markdown",
    "txt": "Text",
    "png": "Image",
    "jpg": "Image",
    "jpeg": "Image",
    "gif": "Image",
    "webp": "Image",
    "bmp": "Image",
}


@dataclass
class AtomicBlock:
    """A self-contained block extracted from the document (Step 4).

    Each atomic block becomes its own retrieval unit so a table is never split
    mid-row and a code block is never broken across chunks.
    """

    block_type: str               # "table" | "code" | "figure"
    content: str                  # retrieval text (NL summary for tables, code body, caption)
    raw_markdown: str             # original markdown of the block (verbatim)
    order: int                    # position of the block within the document (0-based)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ProcessedMarkdown:
    """Result of :meth:`MarkdownProcessor.process`."""

    markdown: str                 # cleaned, heading-normalized markdown for the chunker
    metadata: Dict[str, Any]      # document-level metadata, attach to every chunk
    blocks: List[AtomicBlock]     # isolated atomic blocks (tables, code, figures)


class MarkdownProcessor:
    """Clean and structure Docling/MarkItDown markdown before chunking.

    The processor is deterministic and dependency-free (regex + heuristics).
    For Step 4, table summarization can optionally be delegated to an LLM by
    passing ``table_summarizer``; by default a deterministic structural
    summary is produced.
    """

    # A line that contains a pipe and is bracketed by pipes is a candidate
    # table row; the row immediately under the header must be a delimiter.
    _TABLE_DELIMITER_RE = re.compile(r"^\s*\|?[\s:|-]*-[\s:|-]*\|?\s*$")
    # Fenced code blocks: ``` or ~~~ (3+), optional language after the fence.
    _FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([\w+-]*)\s*$")
    # ATX markdown heading: 1-6 leading '#'.
    _HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
    # Standalone markdown image (figure): ![alt](url "title")
    _IMAGE_LINE_RE = re.compile(r"^\s*!\[(?P<alt>.*?)\]\((?P<url>\S*?)(?:\s+\"(?P<title>.*?)\")?\)\s*$")
    # Page-number / "Page x of y" footers, removed regardless of repeat count.
    _PAGE_MARKER_RE = re.compile(
        r"^\s*(?:-+\s*)?(?:page\s+)?\d+(?:\s*(?:/|of)\s*\d+)?\s*(?:-+)?\s*$",
        re.IGNORECASE,
    )

    def __init__(
        self,
        *,
        header_footer_min_repeats: int = 3,
        max_header_footer_len: int = 80,
        drop_garbled: bool = True,
        garble_min_len: int = 8,
        garble_alpha_ratio: float = 0.4,
        table_summarizer: Optional[Callable[[str, List[str], List[List[str]]], str]] = None,
        table_summary_sample_rows: int = 1,
        fix_mojibake: bool = True,
        remove_repeated_title: bool = True,
        extract_blocks: bool = False,
    ) -> None:
        """
        Args:
            header_footer_min_repeats: A short line repeated at least this many
                times across the document is treated as a page header/footer
                and removed (Step 1).
            max_header_footer_len: Only lines no longer than this are eligible
                for repeated header/footer removal.
            drop_garbled: When True, drop lines that look like OCR garble from
                low-quality scans (Step 1). Conservative by design.
            garble_min_len: Minimum non-space length before a line is even
                considered for the garble heuristic.
            garble_alpha_ratio: A line with an alphabetic-character ratio below
                this (and length >= ``garble_min_len``) is treated as garble.
            table_summarizer: Optional callback ``(raw_markdown, headers, rows)
                -> str`` to produce a natural-language table summary (e.g. an
                LLM call). Falls back to a deterministic structural summary.
            table_summary_sample_rows: Number of leading data rows to include
                in the deterministic table summary.
            fix_mojibake: When True, repair UTF-8-decoded-as-Windows-1252
                mojibake (e.g. ``â€”`` -> ``—``) line by line (Step 1). Gated
                and reversal-guarded so correct text is never corrupted.
            remove_repeated_title: When True, drop later verbatim copies of the
                document's first H1 title (the classic "title stamped on every
                page" artifact), keeping the first occurrence (Step 1).
            extract_blocks: When True (legacy), tables/code/figures are pulled
                out into separate :class:`AtomicBlock` objects and replaced in
                the body by a reference line. When False (default), they are
                kept fully intact inline in the cleaned markdown — the chunker
                (e.g. Docling's HybridChunker) is then responsible for atomic
                preservation. Cleaning/normalization always protect these
                regions regardless of this flag.
        """
        self.header_footer_min_repeats = header_footer_min_repeats
        self.max_header_footer_len = max_header_footer_len
        self.drop_garbled = drop_garbled
        self.garble_min_len = garble_min_len
        self.garble_alpha_ratio = garble_alpha_ratio
        self.table_summarizer = table_summarizer
        self.table_summary_sample_rows = max(0, table_summary_sample_rows)
        self.fix_mojibake = fix_mojibake
        self.remove_repeated_title = remove_repeated_title
        self.extract_blocks = extract_blocks

    # ------------------------------------------------------------------ #
    # Orchestration
    # ------------------------------------------------------------------ #
    def process(
        self,
        markdown: str,
        filename: str,
        docling_metadata: Optional[Dict[str, Any]] = None,
    ) -> ProcessedMarkdown:
        """Run all four pre-processing steps and return the result.

        Args:
            markdown: Raw markdown from the parser.
            filename: Original filename (drives document-type metadata).
            docling_metadata: Optional metadata dict surfaced by the parser
                (e.g. author, creation date). Safe to omit.

        Returns:
            ProcessedMarkdown: cleaned markdown + metadata + atomic blocks.
        """
        if not markdown or not markdown.strip():
            logger.warning("MarkdownProcessor received empty input for '%s'", filename)
            return ProcessedMarkdown(
                markdown="",
                metadata=self.extract_metadata("", filename, docling_metadata),
                blocks=[],
            )

        # repair mojibake up front, on the whole document,
        # so table cells and headings are fixed too.
        markdown = self.repair_mojibake(markdown)

        # Legacy: optionally pull tables/code/figures out into AtomicBlocks.
        # Default: keep them fully intact inline (the chunker handles atomicity).
        if self.extract_blocks:
            body, blocks = self.isolate_atomic_blocks(markdown)
        else:
            body, blocks = markdown, []

        # clean prose artifacts/whitespace (table and code regions are protected).
        body = self.clean_output(body)

        # normalize the heading hierarchy (code regions are protected).
        body = self.normalize_heading_hierarchy(body)

        # extract document-level metadata, attached to every chunk downstream.
        metadata = self.extract_metadata(body, filename, docling_metadata)
        metadata["atomic_block_count"] = len(blocks)

        logger.info(
            "MarkdownProcessor '%s': %d chars in -> %d chars out, %d atomic blocks "
            "(%d tables, %d code, %d figures)",
            filename,
            len(markdown),
            len(body),
            len(blocks),
            sum(b.block_type == "table" for b in blocks),
            sum(b.block_type == "code" for b in blocks),
            sum(b.block_type == "figure" for b in blocks),
        )
        return ProcessedMarkdown(markdown=body, metadata=metadata, blocks=blocks)

    # ------------------------------------------------------------------ #
    # Clean Docling output
    # ------------------------------------------------------------------ #
    def clean_output(self, markdown: str) -> str:
        """Remove repeated headers/footers, garble, and excess whitespace.

        - Repairs mojibake (idempotent; a no-op once already repaired).
        - Removes later verbatim copies of the document title.
        - Strips trailing whitespace and normalizes tabs.
        - Removes page-number lines and short lines that repeat across the
          document (page headers/footers).
        - Drops lines that look like OCR garble (optional, conservative).
        - Collapses runs of 3+ blank lines down to a single blank line.
        """
        markdown = self.repair_mojibake(markdown)
        if self.remove_repeated_title:
            markdown = self._remove_repeated_title(markdown)

        lines = [line.replace("\t", "    ").rstrip() for line in markdown.split("\n")]

        # Lines inside tables/code fences are kept verbatim — never dropped as
        # page markers/garble (a table's `|---|` delimiter looks like garble).
        protected = self._protected_line_indices(lines)
        repeated = self._find_repeated_header_footer_lines(lines)

        kept: List[str] = []
        for idx, line in enumerate(lines):
            if idx in protected:
                kept.append(line)
                continue
            stripped = line.strip()
            if stripped and self._PAGE_MARKER_RE.match(stripped):
                continue
            if stripped and stripped in repeated:
                continue
            if self.drop_garbled and self._is_garbled(stripped):
                logger.debug("Dropping garbled line: %r", line[:60])
                continue
            kept.append(line)

        # Collapse excessive blank lines: 3+ newlines -> exactly one blank line.
        cleaned = "\n".join(kept)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
        return cleaned.strip()

    # -- Mojibake repair -------------------------------------------------- #
    def repair_mojibake(self, text: str) -> str:
        """Repair UTF-8 text that was wrongly decoded as Windows-1252.

        Classic symptoms: ``â€”`` for ``—``, ``Â·`` for ``·``, ``Ã©`` for
        ``é``. Two passes:

        Pass 1 (reversible): re-encode each line to cp1252 bytes and decode as
        UTF-8. This losslessly fixes byte-intact mojibake (``Ã©``, ``â€”``,
        ``Â£``) on lines that are fully cp1252-encodable. Accepted only when it
        reduces the mojibake signature and introduces no replacement chars.

        Pass 2 (best-effort): some Docling output is *lossy* — a byte was
        dropped, leaving a bare ``â`` (e.g. an em-dash ``—`` reduced to ``â``)
        that no round-trip can recover. This pass maps the common remnants by
        context (``â`` between spaces -> em-dash, between word and capital/digit
        -> en-dash, before a contraction -> apostrophe; ``â¬`` -> ``€`` etc.).
        Best-effort and English-leaning; disable via ``fix_mojibake=False``.
        """
        if not self.fix_mojibake or not text:
            return text
        text = "\n".join(self._repair_line(line) for line in text.split("\n"))
        text = self._repair_remnants(text)
        return text

    # Lossy remnant -> correct character (a byte was dropped; not reversible).
    _MOJIBAKE_REMNANTS = (
        ("â¤", "≤"), ("â¥", "≥"), ("â¬", "€"), ("â¢", "•"), ("â¦", "…"),
        ("Â£", "£"), ("Â§", "§"), ("Â·", "·"), ("Â°", "°"),
        ("Â¹", "¹"), ("Â²", "²"), ("Â³", "³"),
        ("Â\xa0", " "), ("Â ", " "),
    )

    def _repair_remnants(self, text: str) -> str:
        for bad, good in self._MOJIBAKE_REMNANTS:
            text = text.replace(bad, good)
        # ``â`` before a contraction/possessive suffix -> apostrophe (Brazilâs).
        text = re.sub(r"(?<=[A-Za-z])â(?=(?:s|t|re|ve|ll|d|m)\b)", "’", text)
        # ``â`` between a word char and a capital/digit -> en-dash (1â5, JunâJul).
        text = re.sub(r"(?<=[\w%])â(?=[A-Z0-9])", "–", text)
        # ``â`` padded by spaces -> em-dash ("Phase 1 â Stakeholder").
        text = text.replace(" â ", " — ")
        return text

    def _repair_line(self, line: str) -> str:
        if self._mojibake_score(line) == 0:
            return line
        try:
            candidate = line.encode("cp1252").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return line
        if "�" in candidate:
            return line
        if self._mojibake_score(candidate) < self._mojibake_score(line):
            return candidate
        return line

    @staticmethod
    def _mojibake_score(text: str) -> int:
        """Count tell-tale mojibake sequences in a string (0 == looks clean)."""
        return text.count("Ã") + text.count("Â") + text.count("â€") + text.count("€")

    # -- Repeated-title removal ------------------------------------------- #
    def _remove_repeated_title(self, text: str) -> str:
        """Drop later verbatim copies of the first H1 title, keep the first.

        Documents often stamp the title on every page, so it reappears either
        as a duplicate ``# Title`` heading or as a bare ``Title`` line. We keep
        the first H1 and remove the echoes.
        """
        title: Optional[str] = None
        kept: List[str] = []
        for line in text.split("\n"):
            stripped = line.strip()
            match = self._HEADING_RE.match(stripped)

            if title is None:
                if match and len(match.group(1)) == 1:
                    title = match.group(2).strip()
                kept.append(line)
                continue

            # Drop a later duplicate, whether re-stamped as an H1 or as plain text.
            is_duplicate_heading = (
                match is not None
                and len(match.group(1)) == 1
                and match.group(2).strip() == title
            )
            if is_duplicate_heading or stripped == title:
                continue
            kept.append(line)

        return "\n".join(kept)

    def _find_repeated_header_footer_lines(self, lines: List[str]) -> set:
        """Return short non-structural lines that repeat enough to be chrome."""
        counts: Dict[str, int] = {}
        for line in lines:
            stripped = line.strip()
            if not stripped or len(stripped) > self.max_header_footer_len:
                continue
            # Never treat structural markdown as a header/footer.
            if self._HEADING_RE.match(stripped) or stripped.startswith(("|", ">", "-", "*", "#")):
                continue
            counts[stripped] = counts.get(stripped, 0) + 1

        return {
            text
            for text, count in counts.items()
            if count >= self.header_footer_min_repeats
        }

    def _is_garbled(self, line: str) -> bool:
        """Heuristic: True if a line looks like OCR garble. Conservative."""
        if len(line) < self.garble_min_len:
            return False

        non_space = [ch for ch in line if not ch.isspace()]
        if not non_space:
            return False

        alpha = sum(ch.isalpha() for ch in non_space)
        if alpha / len(non_space) < self.garble_alpha_ratio:
            return True

        # Many isolated single characters ("a b c d e f g") -> likely garble.
        tokens = line.split()
        if len(tokens) >= 6:
            singletons = sum(1 for tok in tokens if len(tok) == 1)
            if singletons / len(tokens) > 0.6:
                return True

        return False

    def _protected_line_indices(self, lines: List[str]) -> set:
        """Indices of lines inside fenced code blocks or GFM tables.

        These regions are kept verbatim by cleaning and heading-normalization
        so a table's ``|---|`` delimiter is never dropped as garble and a ``#``
        comment inside code is never renumbered as a heading.
        """
        protected: set = set()
        in_code = False
        i = 0
        n = len(lines)
        while i < n:
            if self._FENCE_RE.match(lines[i]):
                protected.add(i)
                in_code = not in_code
                i += 1
                continue
            if in_code:
                protected.add(i)
                i += 1
                continue
            if self._is_table_start(lines, i):
                protected.add(i)
                protected.add(i + 1)
                j = i + 2
                while j < n and lines[j].strip() and "|" in lines[j]:
                    protected.add(j)
                    j += 1
                i = j
                continue
            i += 1
        return protected

    # ------------------------------------------------------------------ #
    # Step 2 - Normalize heading hierarchy
    # ------------------------------------------------------------------ #
    def normalize_heading_hierarchy(self, markdown: str) -> str:
        """Correct heading-level jumps so levels increase by at most one.

        Example: ``# A`` followed by ``#### B`` (an H1 -> H4 jump) is rewritten
        so ``B`` becomes an H2. Relative nesting is preserved via a stack of
        ``(input_level, output_level)`` pairs. Lines inside fenced code blocks
        and tables are protected, so a ``#`` comment inside code is never
        mistaken for a heading.
        """
        lines = markdown.split("\n")
        protected = self._protected_line_indices(lines)
        out_lines: List[str] = []
        stack: List[Tuple[int, int]] = []  # (input_level, normalized_level)

        for idx, line in enumerate(lines):
            match = None if idx in protected else self._HEADING_RE.match(line)
            if not match:
                out_lines.append(line)
                continue

            in_level = len(match.group(1))
            title = match.group(2)

            # Pop siblings/deeper headings; parent is whatever remains.
            while stack and stack[-1][0] >= in_level:
                stack.pop()
            parent_out = stack[-1][1] if stack else 0
            out_level = min(parent_out + 1, 6)
            stack.append((in_level, out_level))

            if out_level != in_level:
                logger.debug("Normalized heading H%d -> H%d: %r", in_level, out_level, title)
            out_lines.append(f"{'#' * out_level} {title}")

        return "\n".join(out_lines)

    # ------------------------------------------------------------------ #
    # Step 3 - Extract document-level metadata
    # ------------------------------------------------------------------ #
    def extract_metadata(
        self,
        markdown: str,
        filename: str,
        docling_metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Build document-level metadata to attach to every chunk."""
        docling_metadata = docling_metadata or {}

        extension = self._source_extension(filename)
        doc_type = _EXTENSION_DOC_TYPE.get(extension, extension.upper() or "Unknown")

        title = self._extract_title(markdown, docling_metadata) or self._filename_stem(filename)
        author = docling_metadata.get("author") or docling_metadata.get("authors")
        created = (
            docling_metadata.get("creation_date")
            or docling_metadata.get("created")
            or docling_metadata.get("created_at")
        )

        metadata: Dict[str, Any] = {
            "filename": filename,
            "document_title": title,
            "document_type": doc_type,
            "file_extension": extension,
        }
        if author:
            metadata["author"] = author
        if created:
            metadata["creation_date"] = created
        return metadata

    def _extract_title(self, markdown: str, docling_metadata: Dict[str, Any]) -> Optional[str]:
        if docling_metadata.get("title"):
            return str(docling_metadata["title"]).strip()
        # First H1 in the document. If the document has no heading structure we
        # return None so the caller falls back to the filename stem, which is
        # more predictable than guessing from the first line of prose.
        for line in markdown.split("\n"):
            match = self._HEADING_RE.match(line.strip())
            if match and len(match.group(1)) == 1:
                return match.group(2).strip()
        return None

    @staticmethod
    def _filename_stem(filename: str) -> str:
        base = filename.rsplit("/", 1)[-1]
        return base.rsplit(".", 1)[0] if "." in base else base

    @staticmethod
    def _source_extension(filename: str) -> str:
        """Resolve the original source extension, seeing through a Markdown
        wrapper. Docling/MarkItDown output is named ``<original>.<ext>.md``
        (e.g. ``report.docx.md``), so the meaningful type is the extension
        *before* a trailing ``.md``/``.markdown``.

        ``report.docx.md`` -> ``docx``;  ``memo.pdf.md`` -> ``pdf``;
        ``notes.md`` -> ``md``;  ``report.pdf`` -> ``pdf``.
        """
        base = filename.rsplit("/", 1)[-1].lower()
        parts = base.split(".")
        if len(parts) < 2:
            return ""
        ext = parts[-1]
        if ext in ("md", "markdown") and len(parts) >= 3:
            return parts[-2]
        return ext

    # ------------------------------------------------------------------ #
    # Step 4 - Isolate atomic blocks
    # ------------------------------------------------------------------ #
    def isolate_atomic_blocks(self, markdown: str) -> Tuple[str, List[AtomicBlock]]:
        """Extract tables, code blocks, and figures from the markdown body.

        Each block is pulled out into an :class:`AtomicBlock` and, in the body,
        replaced by a single readable reference line so the surrounding prose
        stays coherent:
            - table  -> natural-language summary line (raw markdown retained)
            - code   -> ``[code: <lang>]`` placeholder (code body retained)
            - figure -> ``Figure: <caption>`` line

        Returns:
            (body_with_references, blocks)
        """
        lines = markdown.split("\n")
        out_lines: List[str] = []
        blocks: List[AtomicBlock] = []
        order = 0
        i = 0
        n = len(lines)

        while i < n:
            line = lines[i]

            # --- Code fence ------------------------------------------------
            fence = self._FENCE_RE.match(line)
            if fence:
                lang = fence.group(3) or ""
                raw, next_i = self._consume_code_fence(lines, i, fence.group(2))
                code_body = self._strip_code_fence(raw)
                blocks.append(
                    AtomicBlock(
                        block_type="code",
                        content=code_body,
                        raw_markdown=raw,
                        order=order,
                        metadata={"language": lang} if lang else {},
                    )
                )
                out_lines.append(f"[code: {lang}]" if lang else "[code]")
                order += 1
                i = next_i
                continue

            # --- Table -----------------------------------------------------
            if self._is_table_start(lines, i):
                raw, headers, rows, next_i = self._consume_table(lines, i)
                summary = self._summarize_table(raw, headers, rows)
                blocks.append(
                    AtomicBlock(
                        block_type="table",
                        content=summary,
                        raw_markdown=raw,
                        order=order,
                        metadata={
                            "num_columns": len(headers),
                            "num_rows": len(rows),
                            "columns": headers,
                        },
                    )
                )
                out_lines.append(summary)
                order += 1
                i = next_i
                continue

            # --- Figure (standalone image) ---------------------------------
            image = self._IMAGE_LINE_RE.match(line)
            if image:
                caption = (image.group("title") or image.group("alt") or "").strip()
                blocks.append(
                    AtomicBlock(
                        block_type="figure",
                        content=caption or "Figure",
                        raw_markdown=line.strip(),
                        order=order,
                        metadata={"url": image.group("url"), "caption": caption},
                    )
                )
                out_lines.append(f"Figure: {caption}" if caption else "Figure")
                order += 1
                i += 1
                continue

            out_lines.append(line)
            i += 1

        return "\n".join(out_lines), blocks

    def _consume_code_fence(self, lines: List[str], start: int, fence_token: str) -> Tuple[str, int]:
        """Collect a fenced code block, returning (raw_markdown, next_index)."""
        collected = [lines[start]]
        marker = fence_token[0]  # ` or ~
        i = start + 1
        while i < len(lines):
            collected.append(lines[i])
            stripped = lines[i].strip()
            # Closing fence: same marker, 3+ repeats, nothing else meaningful.
            if stripped.startswith(marker * 3) and set(stripped) <= {marker}:
                i += 1
                break
            i += 1
        return "\n".join(collected), i

    @staticmethod
    def _strip_code_fence(raw: str) -> str:
        """Return the code body without the opening/closing fence lines."""
        parts = raw.split("\n")
        if len(parts) <= 2:
            return ""
        return "\n".join(parts[1:-1])

    def _is_table_start(self, lines: List[str], idx: int) -> bool:
        """A GFM table is a header row followed by a delimiter row."""
        if idx + 1 >= len(lines):
            return False
        header = lines[idx].strip()
        delim = lines[idx + 1].strip()
        if "|" not in header:
            return False
        return bool(self._TABLE_DELIMITER_RE.match(delim))

    def _consume_table(
        self, lines: List[str], start: int
    ) -> Tuple[str, List[str], List[List[str]], int]:
        """Collect a markdown table; return (raw, headers, rows, next_index)."""
        raw_lines = [lines[start], lines[start + 1]]
        headers = self._split_table_row(lines[start])
        rows: List[List[str]] = []

        i = start + 2
        while i < len(lines):
            stripped = lines[i].strip()
            if "|" not in stripped or not stripped:
                break
            raw_lines.append(lines[i])
            rows.append(self._split_table_row(lines[i]))
            i += 1

        return "\n".join(raw_lines), headers, rows, i

    @staticmethod
    def _split_table_row(line: str) -> List[str]:
        cells = line.strip().split("|")
        # Drop the empty leading/trailing cells from bordered "| a | b |" rows.
        if cells and cells[0].strip() == "":
            cells = cells[1:]
        if cells and cells[-1].strip() == "":
            cells = cells[:-1]
        return [cell.strip() for cell in cells]

    def _summarize_table(
        self, raw: str, headers: List[str], rows: List[List[str]]
    ) -> str:
        """Produce a natural-language summary of a table (Step 4)."""
        if self.table_summarizer is not None:
            try:
                summary = self.table_summarizer(raw, headers, rows)
                if summary and summary.strip():
                    return summary.strip()
            except Exception as exc:  # noqa: BLE001 - never fail processing on summary
                logger.warning("table_summarizer failed, using deterministic summary: %s", exc)

        col_desc = ", ".join(h for h in headers if h) or "unlabeled columns"
        parts = [
            f"Table with {len(headers)} column(s) ({col_desc}) and {len(rows)} data row(s)."
        ]

        for row in rows[: self.table_summary_sample_rows]:
            pairs = [
                f"{headers[c]}: {row[c]}"
                for c in range(min(len(headers), len(row)))
                if headers[c] and row[c]
            ]
            if pairs:
                parts.append("Example row — " + "; ".join(pairs) + ".")

        return " ".join(parts)


# --------------------------------------------------------------------------- #
# TEMPORARY manual test harness — delete before merging.
# Run directly:  python src/reinvention_ai_enterprise_memory/core/processors/markdown_processor.py
# Optionally pass a file or directory of .md files:
#   python .../markdown_processor.py scratch/preprocessor_inputs
# For each .md it prints the resolved metadata and writes a <name>.cleaned.md.
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    import json
    import pathlib
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else "scratch/preprocessor_inputs"
    target_path = pathlib.Path(target)
    if target_path.is_dir():
        md_files = sorted(target_path.glob("*.md"))
    elif target_path.is_file():
        md_files = [target_path]
    else:
        print(f"No such file or directory: {target_path}")
        sys.exit(1)

    if not md_files:
        print(f"No .md files found in {target_path}")
        sys.exit(1)

    out_dir = pathlib.Path("scratch/preprocessor_output")
    out_dir.mkdir(parents=True, exist_ok=True)
    processor = MarkdownProcessor()

    for md_file in md_files:
        raw = md_file.read_text(encoding="utf-8")
        result = processor.process(raw, md_file.name)

        print("=" * 78)
        print(md_file.name)
        print("=" * 78)
        print("metadata:")
        print(json.dumps(result.metadata, indent=2, ensure_ascii=False))
        print(f"blocks: {len(result.blocks)}")
        print("--- cleaned markdown (first 25 lines) ---")
        for line in result.markdown.split("\n")[:25]:
            print(line)
        print("... [truncated]\n")

        cleaned_path = out_dir / f"{md_file.name[:-3]}.cleaned.md"
        cleaned_path.write_text(result.markdown, encoding="utf-8")
        print(f"wrote {cleaned_path}\n")
