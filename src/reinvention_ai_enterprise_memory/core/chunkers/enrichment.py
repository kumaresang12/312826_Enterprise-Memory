"""
Contextual Chunk Enrichment
===========================
Optional, separate pipeline step run AFTER ``chunk_document``. For each child
chunk it asks an LLM to situate the chunk within (a) a once-per-document summary
and (b) its parent section, then prepends that context (plus a
``[Document] [Section]`` breadcrumb) to the text that gets embedded — the
highest-ROI retrieval improvement for the lowest cost.

Pipeline shape (sync; the ingestion worker calls it via ``asyncio.to_thread``)::

    parents, children = chunker.chunk_document(markdown, doc_id)
    enriched = enricher.enrich(parents, children, doc_id, full_text=markdown)
    embeddings = embedding_service.generate_embeddings([e.enriched_text for e in enriched])

Design:
    - **LLM-agnostic.** Takes a ``llm: (system, user) -> str`` callable, so it
      never imports the LLM client. Use :func:`make_enricher_llm` to wire it to
      ``LiteLLMEmbeddingService``.
    - **Doc summary, once per doc.** ``summarize_document`` makes one LLM call
      (input-capped) and the result is reused for every chunk — global context
      that the parent section alone can't provide (e.g. "this supersedes v0.9").
      Skipped for tiny/single-section docs.
    - **Caching.** The system prefix = instructions + the per-doc summary, which
      is *stable across all of a document's chunk calls*, so it is sent as a
      cacheable system block (``cache_control: ephemeral``). 200 chunk calls on
      one document then cost a fraction.
    - **Concurrency.** Per-chunk LLM calls run on a ``ThreadPoolExecutor``
      (``max_workers``), matching the requests-based, sync ingestion path.
    - **Passthrough.** With no ``llm`` it returns EnrichedChunks with empty
      context and a breadcrumb-prefixed ``enriched_text``.
"""

from __future__ import annotations

import json
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple

from src.reinvention_ai_enterprise_memory.core.chunkers.markdown_aware_chunker import (
    ChildChunk,
    ParentChunk,
)

logger = logging.getLogger(__name__)

# Per-chunk context prompt. The document summary lives in the (cacheable) system
# prefix; only the section + chunk vary per call.
CONTEXTUAL_EMBEDDING_SYSTEM = """
Generate a succinct context to situate a given chunk within a larger document
for improved search retrieval.
1. Review the <document_summary> (overall document context), the <section>
   (the chunk's parent section), and the <chunk>.
2. Focus on:
- Main topic / theme of the document.
- Document structure (sections, chapters).
- Chunk's position relative to other parts.
- Key concepts preceding or following the chunk.
- Whether this chunk UPDATES, SUPERSEDES, or DEPENDS ON information
elsewhere in the document -- call this out explicitly.
3. Generate context (1-3 sentences):
- Where the chunk fits within the document.
- Relevant keywords / themes from the broader document.
- Do NOT repeat content from the chunk itself.
4. Extract chunk_topic and chunk_keywords from the chunk text.
   Keep it compact: at most 3 items in chunk_topic and at most 8 in chunk_keywords.
Output: a single JSON object only -- no extra explanation:
{
"context": "1-3 sentences describing position and relevance.",
"chunk_topic": ["topic_1", ..., "topic_n"],
"chunk_keywords": ["keyword_1", ..., "keyword_n"]
}
"""

CONTEXTUAL_EMBEDDING_INPUT = """
<input>
<section>{section}</section>
<chunk>{chunk_content}</chunk>
</input>
"""

# One-shot per-document summary prompt (stable across docs -> cacheable too).
SUMMARIZE_SYSTEM = """
Summarise the document below in 3 sentences, for use as retrieval context:
1. Domain and purpose.
2. Who/what system or process it concerns.
3. Any version, date, or status visible (note if it supersedes/updates anything).
Output only the 3-sentence summary -- no preamble.
"""

_HEADING_RE = re.compile(r"^#{1,6}\s+")


@dataclass
class EnrichmentConfig:
    """Tuning for contextual enrichment (no on/off flag — the pipeline decides
    by whether it runs the step; with no ``llm`` it passes through)."""

    model: str = "claude-haiku-4-5"
    max_tokens: int = 256
    temperature: float = 0.0
    parent_context_tokens: int = 800        # cap on the parent section sent as <section>
    prepend_context_prefix: bool = True     # add "[Document: …] [Section: …]" to enriched_text
    max_keywords: int = 8                    # hard cap on chunk_keywords (server-side)
    max_topics: int = 3                      # hard cap on chunk_topic (server-side)
    # Document summary
    use_document_summary: bool = True
    summary_max_input_chars: int = 4000     # cap on the text summarised
    min_chunks_for_summary: int = 2         # skip summary for tiny/single-section docs
    # Performance
    max_workers: int = 8                    # ThreadPool size for per-chunk LLM calls
    cache_system_prompt: bool = True        # cache the (stable) system + summary prefix

    @classmethod
    def from_env(cls) -> "EnrichmentConfig":
        return cls(
            model=os.getenv("CHUNK_ENRICHMENT_MODEL", cls.model),
            max_tokens=int(os.getenv("CHUNK_ENRICHMENT_MAX_TOKENS", cls.max_tokens)),
            parent_context_tokens=int(
                os.getenv("CHUNK_ENRICHMENT_PARENT_TOKENS", cls.parent_context_tokens)
            ),
            max_workers=int(os.getenv("CHUNK_ENRICHMENT_MAX_WORKERS", cls.max_workers)),
        )


@dataclass
class EnrichedChunk:
    """A child chunk plus its retrieval payload and the text to embed."""

    doc_id: str
    child_id: str
    parent_id: str
    section_path: str          # = heading_path breadcrumb
    chunk_index: int
    chunk_type: str            # prose | table | code | list | blockquote | figure | math
    token_count: int
    text: str                  # raw chunk — shown to the user at retrieval
    enriched_text: str         # breadcrumb prefix + context + body — what gets embedded
    context: str = ""
    chunk_topic: List[str] = field(default_factory=list)
    chunk_keywords: List[str] = field(default_factory=list)


class ChunkEnricher:
    """Enrich children with LLM context (or passthrough when no llm)."""

    def __init__(
        self,
        llm: Optional[Callable[[str, str], str]] = None,
        config: Optional[EnrichmentConfig] = None,
        token_counter: Optional[Callable[[str], int]] = None,
    ) -> None:
        # llm(system, user) -> str. system is the cacheable prefix.
        self.llm = llm
        self.config = config or EnrichmentConfig()
        self._count = token_counter or (lambda t: max(1, len(t) // 4))

    # ------------------------------------------------------------------ #
    def summarize_document(self, full_text: str) -> str:
        """One LLM call per document — a short summary reused for every chunk."""
        if self.llm is None or not full_text or not full_text.strip():
            return ""
        capped = full_text[: self.config.summary_max_input_chars]
        try:
            return (self.llm(SUMMARIZE_SYSTEM.strip(), capped) or "").strip()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Document summary failed: %s", exc)
            return ""

    def enrich(
        self,
        parents: List[ParentChunk],
        children: List[ChildChunk],
        doc_id: str = "",
        full_text: Optional[str] = None,
    ) -> List[EnrichedChunk]:
        """Return one :class:`EnrichedChunk` per child.

        With an ``llm``: computes a per-doc summary (once), then fans out the
        per-chunk context calls across a thread pool. Without one: passthrough.
        """
        parent_map = {p.parent_id: p for p in parents}

        doc_summary = ""
        if (
            self.llm is not None
            and self.config.use_document_summary
            and full_text
            and len(children) >= self.config.min_chunks_for_summary
        ):
            doc_summary = self.summarize_document(full_text)

        system = self._build_system(doc_summary)

        def work(child: ChildChunk) -> Tuple[str, List[str], List[str]]:
            if self.llm is None:
                return "", [], []
            parent = parent_map.get(child.parent_id)
            section = self._cap(parent.text if parent else "")
            user = CONTEXTUAL_EMBEDDING_INPUT.format(section=section, chunk_content=child.text)
            return self._call(system, user)

        if self.llm is not None and len(children) > 1 and self.config.max_workers > 1:
            with ThreadPoolExecutor(max_workers=self.config.max_workers) as pool:
                results = list(pool.map(work, children))   # order preserved
        else:
            results = [work(c) for c in children]

        out: List[EnrichedChunk] = []
        for child, (context, topics, keywords) in zip(children, results):
            out.append(
                EnrichedChunk(
                    doc_id=doc_id,
                    child_id=child.child_id,
                    parent_id=child.parent_id,
                    section_path=child.heading_path,
                    chunk_index=child.chunk_index,
                    chunk_type=child.chunk_type,
                    token_count=child.token_count,
                    text=child.text,
                    enriched_text=self._assemble(child, context),
                    context=context,
                    chunk_topic=topics,
                    chunk_keywords=keywords,
                )
            )
        return out

    # ------------------------------------------------------------------ #
    def _build_system(self, doc_summary: str) -> str:
        """System prefix = instructions + the per-doc summary (stable -> cacheable)."""
        system = CONTEXTUAL_EMBEDDING_SYSTEM.strip()
        if doc_summary:
            system += f"\n\n<document_summary>{doc_summary}</document_summary>"
        return system

    def _call(self, system: str, user: str) -> Tuple[str, List[str], List[str]]:
        try:
            raw = self.llm(system, user)  # type: ignore[misc]
        except Exception as exc:  # noqa: BLE001 - never fail the pipeline on enrichment
            logger.warning("Enrichment LLM call failed: %s", exc)
            return "", [], []
        data = self._parse_json(raw)
        context = str(data.get("context", "")).strip()
        # Topics: dedupe + cap (case preserved). Keywords: lowercase + dedupe + cap.
        topics = self._normalize(data.get("chunk_topic", []), self.config.max_topics, lower=False)
        keywords = self._normalize(data.get("chunk_keywords", []), self.config.max_keywords, lower=True)
        return context, topics, keywords

    @staticmethod
    def _normalize(items, cap: int, lower: bool) -> List[str]:
        """Strip, optionally lowercase, dedupe (order-preserving), and hard-cap."""
        seen: set = set()
        out: List[str] = []
        for raw_item in items or []:
            item = str(raw_item).strip()
            if lower:
                item = item.lower()
            if not item or item in seen:
                continue
            seen.add(item)
            out.append(item)
            if len(out) >= cap:
                break
        return out

    @staticmethod
    def _parse_json(raw: str) -> dict:
        if not raw:
            return {}
        text = raw.strip()
        if text.startswith("```"):
            text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text).strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        start, end = text.find("{"), text.rfind("}")
        if 0 <= start < end:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                pass
        logger.warning("Enrichment response was not valid JSON; treating as plain context")
        return {"context": text}

    def _assemble(self, child: ChildChunk, context: str) -> str:
        """Build the text to embed: breadcrumb prefix + context + body."""
        parts: List[str] = []
        if self.config.prepend_context_prefix:
            headings = [h for h in child.heading_path.split(" > ") if h]
            prefix: List[str] = []
            if headings:
                prefix.append(f"[Document: {headings[0]}]")
                # Section is the breadcrumb BELOW the document title (H1), so the
                # title isn't duplicated. Omitted when there are no deeper levels.
                if len(headings) > 1:
                    prefix.append(f"[Section: {' > '.join(headings[1:])}]")
            if prefix:
                parts.append(" ".join(prefix))
        if context:
            parts.append(context)
        body = self._body(child.text)
        if body:
            parts.append(body)
        return "\n\n".join(parts)

    @staticmethod
    def _body(text: str) -> str:
        """Chunk text with markdown heading markers stripped (avoids duplicating the breadcrumb)."""
        kept = [line for line in text.split("\n") if not _HEADING_RE.match(line.strip())]
        return "\n".join(kept).strip()

    def _cap(self, text: str) -> str:
        """Cap the parent section to ``parent_context_tokens`` (word-truncated)."""
        limit = self.config.parent_context_tokens
        if self._count(text) <= limit:
            return text
        words = text.split()
        acc: List[str] = []
        for word in words:
            acc.append(word)
            if self._count(" ".join(acc)) > limit:
                acc.pop()
                break
        return " ".join(acc)


def make_enricher_llm(svc, config: EnrichmentConfig) -> Callable[[str, str], str]:
    """Adapt a ``LiteLLMEmbeddingService``-like object to the ``(system, user) -> str``
    callable the enricher expects, with system-prompt caching enabled.

    ``svc`` is duck-typed (must expose ``generate_llm_response``), so this module
    never imports the LLM client.
    """
    def llm(system: str, user: str) -> str:
        return svc.generate_llm_response(
            prompt=user,
            model=config.model,
            system=system,
            cache_system=config.cache_system_prompt,
            max_tokens=config.max_tokens,
            temperature=config.temperature,
        )
    return llm
