"""
Markdown-Aware Chunker (+ token-window fallback)
================================================
Heading-driven, token-sized, atomic-preserving chunker that runs on the
clean Markdown produced by :class:`MarkdownProcessor`. It replaces the older
paragraph / meaningful / recursive / hierarchical / heading_aware / sentence /
fixed_size strategies, because the Markdown structure is now reliable input
from every parser (Docling and the MarkItDown fallback).

Two strategies, one deterministic selector (no LLM, no embeddings):

    heading_count >= 2  -> markdown_aware  (structured Markdown)
    otherwise           -> token_window    (flat text / no headings)

markdown_aware algorithm:
    1. Split into PARENT sections at ``#``/``##`` heading boundaries; each
       parent carries its full ``heading_path`` (e.g. "Setup Guide > Install").
    2. Split each parent into CHILD chunks targeting ``child_max_tokens``:
       - prose is packed sentence-by-sentence,
       - atomic blocks (code, tables, lists, blockquotes, math) are NEVER cut
         internally — each becomes its own typed child,
       - an oversized table is split but its header rows are REPEATED in every
         piece so each chunk is self-contained.
    3. ~``child_overlap_tokens`` of sentence-boundary overlap is added between
       adjacent prose siblings.
    4. Children inherit the parent ``heading_path``.

token_window algorithm (fallback):
    Pack sentences into ~``child_max_tokens`` windows with overlap, snapping to
    sentence boundaries so chunks never end mid-sentence. Flat list, no parents.

Sizing is token-based and uses the **embedding model's own tokenizer** when an
``embedding_model_id`` is supplied (e.g. Cohere's for ``cohere.embed-*``), so
the budget matches what the model actually consumes and respects its input
limit (512 tokens for Cohere embed v3). It falls back to tiktoken
``cl100k_base`` and then a character approximation. Character-based limits are
avoided because 1000 characters of English (~250 tokens), Chinese (~800
tokens), and code (~400 tokens) differ wildly. See :mod:`.tokenization`.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple

from src.reinvention_ai_enterprise_memory.core.chunkers.base_chunker import BaseChunker
from src.reinvention_ai_enterprise_memory.core.chunkers.tokenization import resolve_token_counter

logger = logging.getLogger(__name__)


@dataclass
class ParentChunk:
    """A document section (one per ``#``/``##`` boundary)."""

    parent_id: str
    heading_path: str          # "A > B > C" breadcrumb
    text: str                  # full section text (context for enrichment)
    child_ids: List[str] = field(default_factory=list)


@dataclass
class ChildChunk:
    """A retrieval-sized piece of a parent (or a token window in fallback mode)."""

    child_id: str
    parent_id: str
    heading_path: str
    text: str
    chunk_type: str = "prose"  # prose | code | table | list | blockquote | math
    token_count: int = 0
    chunk_index: int = 0


class MarkdownAwareChunker(BaseChunker):
    """Heading-driven, token-sized, atomic-preserving Markdown chunker."""

    # Heading boundary detection (ATX). Parents break on levels in PARENT_LEVELS.
    _HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
    # GFM table delimiter row: | --- | :--: | etc.
    _TABLE_DELIMITER_RE = re.compile(r"^\s*\|?[\s:|-]*-[\s:|-]*\|?\s*$")
    # Fenced code: ``` or ~~~ (3+), optional language.
    _FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([\w+-]*)\s*$")
    # List item start: -, *, + or "1." / "1)".
    _LIST_ITEM_RE = re.compile(r"^\s*([-*+]|\d+[.)])\s+\S")
    # Sentence boundary (snap points for packing/overlap).
    _SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
    # Selector signal: count of headings H1-H4.
    _SELECTOR_HEADING_RE = re.compile(r"^#{1,4}\s+\S", re.MULTILINE)
    # Floor for the per-chunk body budget (so a long breadcrumb can't drive it to 0).
    _MIN_CHILD_TOKENS = 50

    def __init__(
        self,
        parent_max_tokens: int = 2000,
        child_max_tokens: int = 500,
        child_overlap_tokens: int = 50,
        min_chunk_tokens: int = 100,
        preserve_atomic: Optional[List[str]] = None,
        tokenizer: str = "cl100k_base",
        parent_levels: Tuple[int, ...] = (1, 2),
        breadcrumb_max_depth: int = 4,
        embedding_model_id: Optional[str] = None,
        token_counter: Optional[Callable[[str], int]] = None,
        max_input_tokens: Optional[int] = None,
        reserve_tokens: int = 0,
    ) -> None:
        """
        Args:
            embedding_model_id: When set, chunks are sized with this embedding
                model's OWN tokenizer (e.g. Cohere's for ``cohere.embed-*``) so
                the token budget matches what the model actually consumes.
            token_counter: Explicit ``str -> int`` token counter; overrides
                ``embedding_model_id``/``tokenizer`` resolution.
            max_input_tokens: Override the embedding model's input-token limit
                (otherwise taken from the resolver, e.g. 512 for Cohere v3).
            tokenizer: tiktoken encoding used only when no ``embedding_model_id``
                / ``token_counter`` is given (default ``cl100k_base``).
            reserve_tokens: Extra token headroom kept free below
                ``max_input_tokens`` for content prepended *after* chunking
                (e.g. enrichment context). The breadcrumb is always reserved
                automatically on top of this. Children are sized so the final
                contextualized text (breadcrumb + body) never exceeds the
                embedding model's input limit.
        """
        super().__init__()
        self.parent_max_tokens = parent_max_tokens
        self.child_max_tokens = child_max_tokens
        self.child_overlap_tokens = child_overlap_tokens
        self.min_chunk_tokens = min_chunk_tokens
        self.reserve_tokens = reserve_tokens
        self.preserve_atomic = set(
            preserve_atomic or ["code", "table", "list", "blockquote", "math"]
        )
        self.parent_levels = set(parent_levels)
        # Headings deeper than the parent level (up to this level) deepen a
        # child's breadcrumb (e.g. H1 > H2 > H3) without creating new parents.
        self.breadcrumb_max_depth = breadcrumb_max_depth
        self.tokenizer = tokenizer
        self.embedding_model_id = embedding_model_id

        # Size chunks with the embedding model's own tokenizer (or an explicit
        # counter); fall back to the generic ``tokenizer`` encoding otherwise.
        if token_counter is not None:
            self._count = token_counter
            self.max_input_tokens = max_input_tokens or 512
        else:
            self._count, resolved_max = resolve_token_counter(
                embedding_model_id, fallback_encoding=tokenizer
            )
            self.max_input_tokens = max_input_tokens or resolved_max

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def chunk_document(
        self, text: str, doc_id: str
    ) -> Tuple[List[ParentChunk], List[ChildChunk]]:
        """Chunk a processed-Markdown document into (parents, children).

        Selector: >= 2 headings -> markdown_aware; else token_window (no parents).
        """
        if not text or not text.strip():
            return [], []

        heading_count = len(self._SELECTOR_HEADING_RE.findall(text))
        if heading_count >= 2:
            logger.info("MarkdownAwareChunker: markdown_aware path (%d headings)", heading_count)
            return self._markdown_aware(text, doc_id)

        # Headingless but containing atomic blocks (e.g. an all-tables XLSX):
        # token_window can't preserve those, so chunk under a single synthetic
        # parent with the atomic-aware splitter instead.
        if self._has_atomic(text):
            logger.info("MarkdownAwareChunker: headingless + atomic blocks -> single-parent split")
            parent = ParentChunk(parent_id=f"{doc_id}_p0", heading_path="", text=text.strip())
            children = self._split_children(parent, doc_id)
            parent.child_ids = [c.child_id for c in children]
            return [parent], children

        logger.info("MarkdownAwareChunker: token_window fallback (%d headings)", heading_count)
        return [], self._token_window_children(text, doc_id)

    def _has_atomic(self, text: str) -> bool:
        """True if the text contains any preserved atomic block (table/code/...)."""
        return any(seg_type != "prose" for seg_type, _ in self._segment(text))

    def chunk_text(self, text: str, **kwargs) -> List[str]:
        """BaseChunker-compatible entry: returns just the child texts.

        Honors tenant overrides (max_chunk_size -> child_max_tokens, etc.).
        Prefer :meth:`chunk_document` when you need parent/child structure.
        """
        if "max_chunk_size" in kwargs:
            self.child_max_tokens = int(kwargs["max_chunk_size"])
        if "child_max_tokens" in kwargs:
            self.child_max_tokens = int(kwargs["child_max_tokens"])
        if "chunk_overlap" in kwargs:
            self.child_overlap_tokens = int(kwargs["chunk_overlap"])
        _, children = self.chunk_document(text, doc_id=kwargs.get("doc_id", "doc"))
        return [c.text for c in children]

    def to_contextualized_dicts(self, children: List[ChildChunk]) -> List[dict]:
        """Serialize children into the flat, breadcrumb-prepended storage shape.

        Each dict is ``{index, text, n_chars, n_tokens, metadata: {headings}}``
        where ``text`` is the heading breadcrumb prepended to the chunk body
        (markdown heading markers stripped, so the breadcrumb isn't duplicated)
        and ``headings`` is the breadcrumb as a list. This is the form to embed
        and store; the original :class:`ParentChunk`/:class:`ChildChunk` objects
        are kept separately for the enrichment stage (parent context, overlap,
        chunk_type, ids).
        """
        out: List[dict] = []
        for i, child in enumerate(children):
            headings = [h for h in child.heading_path.split(" > ") if h]
            body_lines = [
                line for line in child.text.split("\n")
                if not self._HEADING_RE.match(line.strip())
            ]
            body = "\n".join(body_lines).strip()
            if headings and body:
                text = "\n".join(headings) + "\n" + body
            elif headings:
                text = "\n".join(headings)
            else:
                text = body
            out.append(
                {
                    "index": i,
                    "text": text,
                    "n_chars": len(text),
                    "n_tokens": self._count_tokens(text),
                    "metadata": {"headings": headings},
                }
            )
        return out

    # ------------------------------------------------------------------ #
    # markdown_aware
    # ------------------------------------------------------------------ #
    def _markdown_aware(
        self, text: str, doc_id: str
    ) -> Tuple[List[ParentChunk], List[ChildChunk]]:
        parents = self._build_parents(text, doc_id)
        children: List[ChildChunk] = []
        for parent in parents:
            parent_children = self._split_children(parent, doc_id)
            parent.child_ids = [c.child_id for c in parent_children]
            children.extend(parent_children)
        return parents, children

    def _build_parents(self, text: str, doc_id: str) -> List[ParentChunk]:
        """Split into sections at ``#``/``##`` boundaries, tracking heading_path."""
        parents: List[ParentChunk] = []
        heading_stack: List[Tuple[int, str]] = []   # (level, title)
        current_lines: List[str] = []
        current_path = ""
        index = 0

        def flush() -> None:
            nonlocal current_lines, index
            body = "\n".join(current_lines).strip()
            # Suppress heading-only sections (e.g. an H1 title with no body before
            # the first H2): its heading already lives in descendants' heading_path,
            # so emitting it as a chunk would just create an orphan title chunk.
            if body and self._has_body(current_lines):
                parents.append(
                    ParentChunk(parent_id=f"{doc_id}_p{index}", heading_path=current_path, text=body)
                )
                index += 1
            current_lines = []

        in_code = False
        for line in text.split("\n"):
            if self._FENCE_RE.match(line):
                in_code = not in_code
                current_lines.append(line)
                continue

            heading = None if in_code else self._HEADING_RE.match(line)
            if heading and len(heading.group(1)) in self.parent_levels:
                flush()                                   # close previous section
                level = len(heading.group(1))
                title = heading.group(2).strip()
                while heading_stack and heading_stack[-1][0] >= level:
                    heading_stack.pop()
                heading_stack.append((level, title))
                current_path = " > ".join(t for _, t in heading_stack)
                current_lines.append(line)               # keep heading in the section
            else:
                if heading:                               # deeper heading (###+): track path only
                    level = len(heading.group(1))
                    title = heading.group(2).strip()
                    while heading_stack and heading_stack[-1][0] >= level:
                        heading_stack.pop()
                    heading_stack.append((level, title))
                current_lines.append(line)

        flush()
        return parents

    def _split_children(self, parent: ParentChunk, doc_id: str) -> List[ChildChunk]:
        """Split one parent into typed, token-sized, atomic-preserving children.

        Within the parent, headings deeper than the parent level (``###``+, up
        to ``breadcrumb_max_depth``) deepen each child's breadcrumb without
        creating new parents — so a child under "## Install > ### Linux" gets
        the full ``... > Install > Linux`` trail while the parent stays coarse.
        """
        raw_children: List[Tuple[str, str, str]] = []   # (chunk_type, text, heading_path)
        for breadcrumb, sub_text in self._split_into_subsections(parent):
            # Budget bodies so breadcrumb + body fits the embedding input limit.
            body_max = self._effective_child_max(breadcrumb)
            # Prose gets sibling overlap prepended afterwards, so leave room for it.
            prose_max = max(1, body_max - self.child_overlap_tokens)
            for seg_type, seg_text in self._segment(sub_text):
                if seg_type == "prose":
                    for piece in self._pack_prose(seg_text, prose_max):
                        # Skip heading-only pieces (e.g. a section whose body is a
                        # table/list): the heading already lives in the breadcrumb,
                        # so a bare-heading chunk is a useless orphan.
                        if self._has_body(piece.split("\n")):
                            raw_children.append(("prose", piece, breadcrumb))
                elif seg_type == "table" and self._count_tokens(seg_text) > body_max:
                    for piece in self._split_table_with_header(seg_text, body_max):
                        raw_children.append(("table", piece, breadcrumb))
                elif seg_type == "list" and self._count_tokens(seg_text) > body_max:
                    for piece in self._split_list_by_items(seg_text, body_max):
                        raw_children.append(("list", piece, breadcrumb))
                else:
                    if self._count_tokens(seg_text) > body_max:
                        logger.warning(
                            "Atomic %s block in %s exceeds the body budget (%d) — emitting oversized",
                            seg_type, parent.parent_id, body_max,
                        )
                    raw_children.append((seg_type, seg_text, breadcrumb))

        # Merge sub-threshold prose siblings, then add overlap between the result.
        raw_children = self._merge_small_prose(raw_children)
        self._apply_prose_overlap(raw_children)

        children: List[ChildChunk] = []
        for i, (ctype, ctext, hpath) in enumerate(raw_children):
            children.append(
                ChildChunk(
                    child_id=f"{parent.parent_id}_c{i}",
                    parent_id=parent.parent_id,
                    heading_path=hpath,
                    text=ctext,
                    chunk_type=ctype,
                    token_count=self._count_tokens(ctext),
                    chunk_index=i,
                )
            )
        return children

    def _split_into_subsections(self, parent: ParentChunk) -> List[Tuple[str, str]]:
        """Split a parent's text at deeper headings into (breadcrumb, text) parts.

        Headings deeper than the parent level (e.g. ``###``) up to
        ``breadcrumb_max_depth`` start a new part whose breadcrumb extends the
        parent's heading_path. Heading-only parts are dropped (their title lives
        on in the breadcrumb of following parts). Fenced code is never scanned
        for headings.
        """
        max_parent_level = max(self.parent_levels)
        lines = parent.text.split("\n")
        subs: List[Tuple[str, str]] = []
        sub_stack: List[Tuple[int, str]] = []   # deeper (level, title)
        cur_lines: List[str] = []
        cur_breadcrumb = parent.heading_path
        in_code = False

        def flush() -> None:
            nonlocal cur_lines
            if self._has_body(cur_lines):
                subs.append((cur_breadcrumb, "\n".join(cur_lines).strip()))
            cur_lines = []

        for line in lines:
            if self._FENCE_RE.match(line):
                in_code = not in_code
                cur_lines.append(line)
                continue
            heading = None if in_code else self._HEADING_RE.match(line)
            if heading and max_parent_level < len(heading.group(1)) <= self.breadcrumb_max_depth:
                flush()
                level = len(heading.group(1))
                title = heading.group(2).strip()
                while sub_stack and sub_stack[-1][0] >= level:
                    sub_stack.pop()
                sub_stack.append((level, title))
                extra = " > ".join(t for _, t in sub_stack)
                cur_breadcrumb = f"{parent.heading_path} > {extra}" if parent.heading_path else extra
                cur_lines = [line]
            else:
                cur_lines.append(line)
        flush()

        # If the parent had no deeper headings and no emittable body (rare),
        # fall back to the whole parent under its own breadcrumb.
        return subs or [(parent.heading_path, parent.text.strip())]

    # ------------------------------------------------------------------ #
    # Segmentation (atomic preservation)
    # ------------------------------------------------------------------ #
    def _segment(self, text: str) -> List[Tuple[str, str]]:
        """Break section text into (type, text) segments; atomic blocks stay whole."""
        lines = text.split("\n")
        segments: List[Tuple[str, str]] = []
        prose: List[str] = []
        n = len(lines)
        i = 0

        def flush_prose() -> None:
            if prose:
                joined = "\n".join(prose).strip()
                if joined:
                    segments.append(("prose", joined))
                prose.clear()

        while i < n:
            line = lines[i]
            fence = self._FENCE_RE.match(line)

            if fence and "code" in self.preserve_atomic:
                flush_prose()
                marker = fence.group(2)[0]
                block = [line]
                i += 1
                while i < n:
                    block.append(lines[i])
                    stripped = lines[i].strip()
                    if stripped.startswith(marker * 3) and set(stripped) <= {marker}:
                        i += 1
                        break
                    i += 1
                segments.append(("code", "\n".join(block)))
                continue

            if "math" in self.preserve_atomic and line.strip() == "$$":
                flush_prose()
                block = [line]
                i += 1
                while i < n:
                    block.append(lines[i])
                    if lines[i].strip() == "$$":
                        i += 1
                        break
                    i += 1
                segments.append(("math", "\n".join(block)))
                continue

            if "table" in self.preserve_atomic and self._is_table_start(lines, i):
                flush_prose()
                block = [lines[i], lines[i + 1]]
                j = i + 2
                while j < n and lines[j].strip() and "|" in lines[j]:
                    block.append(lines[j])
                    j += 1
                segments.append(("table", "\n".join(block)))
                i = j
                continue

            if "blockquote" in self.preserve_atomic and line.lstrip().startswith(">"):
                flush_prose()
                block = []
                while i < n and (lines[i].lstrip().startswith(">") or (lines[i].strip() == "" and
                                  i + 1 < n and lines[i + 1].lstrip().startswith(">"))):
                    block.append(lines[i])
                    i += 1
                segments.append(("blockquote", "\n".join(block).strip()))
                continue

            if "list" in self.preserve_atomic and self._LIST_ITEM_RE.match(line):
                flush_prose()
                block = []
                while i < n and (
                    self._LIST_ITEM_RE.match(lines[i])
                    or lines[i].startswith((" ", "\t"))      # indented continuation
                    or (lines[i].strip() == "" and i + 1 < n and
                        (self._LIST_ITEM_RE.match(lines[i + 1]) or lines[i + 1].startswith((" ", "\t"))))
                ):
                    block.append(lines[i])
                    i += 1
                segments.append(("list", "\n".join(block).strip()))
                continue

            prose.append(line)
            i += 1

        flush_prose()
        return segments

    def _is_table_start(self, lines: List[str], idx: int) -> bool:
        if idx + 1 >= len(lines):
            return False
        return "|" in lines[idx] and bool(self._TABLE_DELIMITER_RE.match(lines[idx + 1].strip()))

    def _effective_child_max(self, heading_path: str) -> int:
        """Body-token budget so that breadcrumb + body fits the input limit.

        :meth:`to_contextualized_dicts` prepends the heading breadcrumb (and
        enrichment may prepend more, covered by ``reserve_tokens``), so the body
        must be sized below ``max_input_tokens`` by those amounts.
        """
        headings = [h for h in heading_path.split(" > ") if h]
        breadcrumb_tokens = self._count_tokens("\n".join(headings)) if headings else 0
        # Floor the budget (so a huge breadcrumb can't drive it to 0), THEN cap
        # by the configured child target — never raise a small child_max_tokens.
        budget = max(self._MIN_CHILD_TOKENS,
                     self.max_input_tokens - breadcrumb_tokens - self.reserve_tokens)
        return min(self.child_max_tokens, budget)

    # ------------------------------------------------------------------ #
    # Prose packing, overlap, table-split, token window
    # ------------------------------------------------------------------ #
    def _pack_prose(self, text: str, max_tokens: int) -> List[str]:
        """Pack prose into <= max_tokens children at sentence boundaries."""
        sentences = self._split_sentences(text)
        children: List[str] = []
        current: List[str] = []
        current_tokens = 0
        for sentence in sentences:
            stoks = self._count_tokens(sentence)
            if stoks > max_tokens:                       # a single huge sentence
                if current:
                    children.append(" ".join(current))
                    current, current_tokens = [], 0
                children.append(sentence)
                continue
            if current and current_tokens + stoks > max_tokens:
                children.append(" ".join(current))
                current, current_tokens = [sentence], stoks
            else:
                current.append(sentence)
                current_tokens += stoks
        if current:
            children.append(" ".join(current))
        return children

    def _apply_prose_overlap(self, raw_children: List[Tuple[str, str, str]]) -> None:
        """Prepend ~overlap_tokens of the previous child's tail.

        Only between adjacent prose children that share the same breadcrumb, so
        overlap never bleeds across a sub-heading boundary.
        """
        if self.child_overlap_tokens <= 0:
            return
        for i in range(1, len(raw_children)):
            ptype, ptext, ppath = raw_children[i - 1]
            ctype, ctext, cpath = raw_children[i]
            if ptype != "prose" or ctype != "prose" or ppath != cpath:
                continue
            tail = self._overlap_tail(ptext)
            if tail:
                raw_children[i] = (ctype, f"{tail} {ctext}", cpath)

    def _overlap_tail(self, text: str) -> str:
        """Trailing whole sentences of ``text`` up to child_overlap_tokens."""
        sentences = self._split_sentences(text)
        tail: List[str] = []
        used = 0
        for sentence in reversed(sentences):
            stoks = self._count_tokens(sentence)
            if used + stoks > self.child_overlap_tokens:
                break
            tail.insert(0, sentence)
            used += stoks
        return " ".join(tail)

    def _split_table_with_header(self, table_md: str, max_tokens: int) -> List[str]:
        """Split an oversized table, repeating the header+delimiter in each piece."""
        lines = table_md.split("\n")
        if len(lines) < 3:
            return [table_md]
        header, delimiter, rows = lines[0], lines[1], lines[2:]
        base_tokens = self._count_tokens(header) + self._count_tokens(delimiter)
        chunks: List[str] = []
        current = [header, delimiter]
        current_tokens = base_tokens
        for row in rows:
            rtoks = self._count_tokens(row)
            if len(current) > 2 and current_tokens + rtoks > max_tokens:
                chunks.append("\n".join(current))
                current = [header, delimiter, row]
                current_tokens = base_tokens + rtoks
            else:
                current.append(row)
                current_tokens += rtoks
        if len(current) > 2:
            chunks.append("\n".join(current))
        return chunks or [table_md]

    def _split_list_by_items(self, list_md: str, max_tokens: int) -> List[str]:
        """Split an oversized list at top-level items only — never inside an item.

        Top-level items are grouped (a marker line plus its indented/continuation
        lines stay together) and packed into chunks <= max_tokens. A single item
        larger than the budget is emitted whole with a warning.
        """
        lines = list_md.split("\n")
        indents = [
            len(ln) - len(ln.lstrip())
            for ln in lines if self._LIST_ITEM_RE.match(ln)
        ]
        base_indent = min(indents) if indents else 0

        # Group lines into top-level items.
        items: List[str] = []
        current: List[str] = []
        for line in lines:
            is_top_item = (
                self._LIST_ITEM_RE.match(line)
                and (len(line) - len(line.lstrip())) == base_indent
            )
            if is_top_item and current:
                items.append("\n".join(current))
                current = [line]
            else:
                current.append(line)
        if current:
            items.append("\n".join(current))

        # Pack whole items into chunks <= max_tokens.
        chunks: List[str] = []
        buf: List[str] = []
        buf_tokens = 0
        for item in items:
            itoks = self._count_tokens(item)
            if itoks > max_tokens:                       # a single oversized item
                if buf:
                    chunks.append("\n".join(buf))
                    buf, buf_tokens = [], 0
                logger.warning(
                    "List item exceeds the body budget (%d) — emitting oversized", max_tokens
                )
                chunks.append(item)
                continue
            if buf and buf_tokens + itoks > max_tokens:
                chunks.append("\n".join(buf))
                buf, buf_tokens = [item], itoks
            else:
                buf.append(item)
                buf_tokens += itoks
        if buf:
            chunks.append("\n".join(buf))
        return chunks or [list_md]

    def _merge_small_prose(
        self, raw_children: List[Tuple[str, str, str]]
    ) -> List[Tuple[str, str, str]]:
        """Merge sub-threshold prose chunks into an adjacent prose sibling.

        Avoids orphan chunks (< ``min_chunk_tokens``) that embed poorly. Only
        adjacent prose chunks sharing the same breadcrumb are merged, and only
        when the result still fits the prose budget (leaving room for overlap).
        Atomic chunks (table/code/list/...) are never merged.
        """
        if self.min_chunk_tokens <= 0:
            return raw_children
        out: List[Tuple[str, str, str]] = []
        for ctype, ctext, cpath in raw_children:
            if ctype == "prose" and out and out[-1][0] == "prose" and out[-1][2] == cpath:
                prev_text = out[-1][1]
                prev_small = self._count_tokens(prev_text) < self.min_chunk_tokens
                cur_small = self._count_tokens(ctext) < self.min_chunk_tokens
                if prev_small or cur_small:
                    combined = f"{prev_text} {ctext}"
                    budget = max(1, self._effective_child_max(cpath) - self.child_overlap_tokens)
                    if self._count_tokens(combined) <= budget:
                        out[-1] = ("prose", combined, cpath)
                        continue
            out.append((ctype, ctext, cpath))
        return out

    def _token_window_children(self, text: str, doc_id: str) -> List[ChildChunk]:
        """Flat sentence-boundary windows for headingless text (no parents)."""
        # No breadcrumb here, but still leave the enrichment reserve free, plus
        # room for the overlap prepended between adjacent windows.
        window_max = min(self.child_max_tokens,
                         max(self._MIN_CHILD_TOKENS, self.max_input_tokens - self.reserve_tokens))
        pack_max = max(1, window_max - self.child_overlap_tokens)
        windows = self._pack_prose(text, pack_max)
        # add overlap between adjacent windows
        for i in range(1, len(windows)):
            tail = self._overlap_tail(windows[i - 1])
            if tail:
                windows[i] = f"{tail} {windows[i]}"
        return [
            ChildChunk(
                child_id=f"{doc_id}_p0_c{i}",
                parent_id=f"{doc_id}_p0",
                heading_path="",
                text=window,
                chunk_type="prose",
                token_count=self._count_tokens(window),
                chunk_index=i,
            )
            for i, window in enumerate(windows)
        ]

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _count_tokens(self, text: str) -> int:
        return self._count(text)

    def _split_sentences(self, text: str) -> List[str]:
        text = text.strip()
        if not text:
            return []
        return [s.strip() for s in self._SENTENCE_RE.split(text) if s.strip()]

    def _has_body(self, lines: List[str]) -> bool:
        """True if any line is real content (non-empty and not a markdown heading)."""
        return any(line.strip() and not self._HEADING_RE.match(line.strip()) for line in lines)
