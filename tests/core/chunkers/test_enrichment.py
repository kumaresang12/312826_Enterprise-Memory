"""Unit tests for contextual chunk enrichment."""

import json

from src.reinvention_ai_enterprise_memory.core.chunkers.markdown_aware_chunker import (
    MarkdownAwareChunker,
)
from src.reinvention_ai_enterprise_memory.core.chunkers.enrichment import (
    ChunkEnricher,
    EnrichedChunk,
    EnrichmentConfig,
)


def _words(text: str) -> int:
    return len(text.split())


DOC = (
    "# Setup Guide\n\n## Installation\n\n"
    "Download the installer from the portal. Run it as administrator.\n\n"
    "## Version History\n\nVersion 1.0 supersedes 0.9 which had an auth bug.\n"
)


class TestPassthrough:
    def test_disabled_returns_enriched_chunks_without_llm(self):
        chunker = MarkdownAwareChunker(token_counter=_words)
        parents, children = chunker.chunk_document(DOC, "doc123")
        out = ChunkEnricher(config=EnrichmentConfig()).enrich(parents, children, "doc123")

        assert out and all(isinstance(c, EnrichedChunk) for c in out)
        for c in out:
            assert c.context == "" and c.chunk_topic == [] and c.chunk_keywords == []
            assert c.doc_id == "doc123"
            # breadcrumb prefix is present; markdown heading markers are stripped from body
            assert c.enriched_text.startswith("[Document: Setup Guide] [Section:")
            assert "## " not in c.enriched_text

    def test_enabled_but_no_llm_is_passthrough(self):
        chunker = MarkdownAwareChunker(token_counter=_words)
        parents, children = chunker.chunk_document(DOC, "d")
        out = ChunkEnricher(config=EnrichmentConfig(), llm=None).enrich(parents, children, "d")
        assert all(c.context == "" for c in out)


class TestLLMEnrichment:
    def _fake_llm(self, calls):
        def llm(system: str, user: str) -> str:
            calls.append((system, user))
            return json.dumps({
                "context": "This chunk sits in the Installation section.",
                "chunk_topic": ["installation"],
                "chunk_keywords": ["installer", "administrator"],
            })
        return llm

    def test_enabled_populates_context_and_keywords(self):
        chunker = MarkdownAwareChunker(token_counter=_words)
        parents, children = chunker.chunk_document(DOC, "d")
        calls = []
        enricher = ChunkEnricher(
            llm=self._fake_llm(calls),
            config=EnrichmentConfig(),
            token_counter=_words,
        )
        out = enricher.enrich(parents, children, "d")          # no full_text -> no summary call

        assert len(calls) == len(children)                     # one LLM call per child
        assert not any("Summarise the document" in s for s, _ in calls)
        first = out[0]
        assert first.context == "This chunk sits in the Installation section."
        assert first.chunk_keywords == ["installer", "administrator"]
        assert "[Section:" in first.enriched_text
        assert "This chunk sits in the Installation section." in first.enriched_text

    def test_parent_section_is_sent_as_user_section(self):
        chunker = MarkdownAwareChunker(token_counter=_words)
        parents, children = chunker.chunk_document(DOC, "d")
        calls = []
        ChunkEnricher(llm=self._fake_llm(calls), config=EnrichmentConfig(),
                      token_counter=_words).enrich(parents, children, "d")
        # the parent section is in the user prompt's <section>
        assert any("Download the installer" in user for _, user in calls)

    def test_document_summary_computed_once_and_injected(self):
        chunker = MarkdownAwareChunker(token_counter=_words)
        parents, children = chunker.chunk_document(DOC, "d")
        calls = []
        enricher = ChunkEnricher(llm=self._fake_llm(calls), config=EnrichmentConfig(),
                                 token_counter=_words)
        enricher.enrich(parents, children, "d", full_text=DOC)
        # exactly one summary call, and every per-chunk system carries the summary
        summary_calls = [s for s, _ in calls if "Summarise the document" in s]
        chunk_calls = [s for s, _ in calls if "<document_summary>" in s]
        assert len(summary_calls) == 1
        assert len(chunk_calls) == len(children)

    def test_parent_context_is_capped(self):
        cfg = EnrichmentConfig(parent_context_tokens=5)
        calls = []
        enricher = ChunkEnricher(llm=self._fake_llm(calls), config=cfg, token_counter=_words)
        from src.reinvention_ai_enterprise_memory.core.chunkers.markdown_aware_chunker import (
            ParentChunk, ChildChunk,
        )
        parent = ParentChunk(parent_id="d_p0", heading_path="A", text="w " * 50)
        child = ChildChunk(child_id="d_p0_c0", parent_id="d_p0", heading_path="A",
                           text="child text", chunk_type="prose", token_count=2, chunk_index=0)
        enricher.enrich([parent], [child], "d")                # no full_text -> single per-chunk call
        _, user = calls[0]
        section_block = user.split("<section>")[1].split("</section>")[0]
        assert _words(section_block) <= 5

    def test_keywords_normalized_lowercased_deduped_capped(self):
        chunker = MarkdownAwareChunker(token_counter=_words)
        parents, children = chunker.chunk_document(DOC, "d")
        noisy = json.dumps({
            "context": "ctx",
            "chunk_topic": ["Setup", "Setup", "Install", "Config", "Extra"],   # dup + >3
            "chunk_keywords": ["SAP", "sap", "  S/4HANA ", "ERP", "ERP",
                               "k5", "k6", "k7", "k8", "k9", "k10"],            # dup/case + >8
        })
        out = ChunkEnricher(llm=lambda system, user: noisy,
                            config=EnrichmentConfig(max_keywords=8, max_topics=3),
                            token_counter=_words).enrich(parents, children, "d")
        kw = out[0].chunk_keywords
        assert len(kw) <= 8
        assert kw[:4] == ["sap", "s/4hana", "erp", "k5"]    # lowercased + deduped (SAP/sap, ERP/ERP)
        assert len(out[0].chunk_topic) <= 3

    def test_bad_json_degrades_gracefully(self):
        chunker = MarkdownAwareChunker(token_counter=_words)
        parents, children = chunker.chunk_document(DOC, "d")
        enricher = ChunkEnricher(llm=lambda system, user: "not json at all",
                                 config=EnrichmentConfig(), token_counter=_words)
        out = enricher.enrich(parents, children, "d")
        assert out and all(c.chunk_topic == [] for c in out)   # no crash; topics empty

    def test_llm_exception_degrades_gracefully(self):
        chunker = MarkdownAwareChunker(token_counter=_words)
        parents, children = chunker.chunk_document(DOC, "d")
        def boom(system, user): raise RuntimeError("proxy down")
        out = ChunkEnricher(llm=boom, config=EnrichmentConfig(),
                            token_counter=_words).enrich(parents, children, "d")
        assert all(c.context == "" for c in out)               # failure -> empty, not raised


class TestSeparateStep:
    """Enrichment is a separate pipeline step: chunk_document, then enrich."""

    def test_chunk_document_returns_plain_chunks(self):
        # chunk_document must NOT carry any enrichment fields.
        chunker = MarkdownAwareChunker(token_counter=_words)
        _, children = chunker.chunk_document(DOC, "d")
        assert children
        for ch in children:
            assert not hasattr(ch, "enriched_text")
            assert not hasattr(ch, "context")

    def test_pipeline_pattern_enrich_after_chunk(self):
        chunker = MarkdownAwareChunker(token_counter=_words)
        parents, children = chunker.chunk_document(DOC, "d")
        calls = []
        enricher = ChunkEnricher(
            llm=lambda system, user: (calls.append((system, user)) or json.dumps(
                {"context": "ctx", "chunk_topic": [], "chunk_keywords": []})),
            config=EnrichmentConfig(),
            token_counter=_words,
        )
        out = enricher.enrich(parents, children, "d")
        assert calls                                           # LLM was invoked
        assert out and all(isinstance(c, EnrichedChunk) for c in out)
        assert all(c.context == "ctx" for c in out)

    def test_section_prefix_drops_duplicated_h1_title(self):
        # heading_path "Setup Guide > Installation" -> [Document: Setup Guide]
        # [Section: Installation]  (H1 not repeated inside [Section]).
        chunker = MarkdownAwareChunker(token_counter=_words)
        parents, children = chunker.chunk_document(DOC, "d")
        out = ChunkEnricher(config=EnrichmentConfig()).enrich(parents, children, "d")
        sample = next(c for c in out if c.section_path.endswith("Installation"))
        assert "[Document: Setup Guide]" in sample.enriched_text
        assert "[Section: Installation]" in sample.enriched_text
        assert "[Section: Setup Guide" not in sample.enriched_text   # no title dup
