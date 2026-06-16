"""Unit tests for MarkdownAwareChunker (markdown_aware + token_window)."""

from src.reinvention_ai_enterprise_memory.core.chunkers.markdown_aware_chunker import (
    ChildChunk,
    MarkdownAwareChunker,
    ParentChunk,
)
from src.reinvention_ai_enterprise_memory.core.chunkers.tokenization import (
    resolve_token_counter,
)


def _char4(text: str) -> int:
    """Deterministic ~4-chars-per-token counter for size-sensitive tests.

    Injected so split/overlap assertions are independent of whether tiktoken or
    the Cohere tokenizer happens to be installed in the test environment.
    """
    return max(1, len(text) // 4)


# --------------------------------------------------------------------------- #
# Selector
# --------------------------------------------------------------------------- #
class TestSelector:
    def test_two_headings_builds_parents(self):
        c = MarkdownAwareChunker()
        text = "# A\n\nAlpha body.\n\n## B\n\nBeta body."
        parents, children = c.chunk_document(text, "d")
        assert len(parents) >= 2
        assert all(isinstance(p, ParentChunk) for p in parents)
        assert children and all(isinstance(ch, ChildChunk) for ch in children)

    def test_headingless_flat_prose_uses_token_window(self):
        c = MarkdownAwareChunker()
        text = "Sentence one is here. Sentence two follows. And a third sentence."
        parents, children = c.chunk_document(text, "d")
        assert parents == []                      # token_window: no parent layer
        assert children and all(ch.chunk_type == "prose" for ch in children)
        assert all(ch.parent_id == "d_p0" for ch in children)

    def test_headingless_with_table_gets_single_parent(self):
        c = MarkdownAwareChunker()
        text = "| A | B |\n| --- | --- |\n| 1 | 2 |\n| 3 | 4 |"
        parents, children = c.chunk_document(text, "d")
        assert len(parents) == 1                  # synthetic single parent
        assert any(ch.chunk_type == "table" for ch in children)

    def test_empty_input(self):
        c = MarkdownAwareChunker()
        assert c.chunk_document("", "d") == ([], [])
        assert c.chunk_document("   \n\n", "d") == ([], [])


# --------------------------------------------------------------------------- #
# Heading path
# --------------------------------------------------------------------------- #
class TestHeadingPath:
    def test_heading_path_inherited_and_nested(self):
        c = MarkdownAwareChunker()
        text = "# Setup Guide\n\nintro\n\n## Installation\n\nDownload it."
        parents, children = c.chunk_document(text, "d")
        paths = {p.heading_path for p in parents}
        assert "Setup Guide" in paths
        assert "Setup Guide > Installation" in paths
        # No deeper headings here -> children keep the parent's 2-level path.
        for ch in children:
            parent = next(p for p in parents if p.parent_id == ch.parent_id)
            assert ch.heading_path == parent.heading_path

    def test_deeper_headings_extend_child_breadcrumb(self):
        # Parents stay at H1/H2, but children under an H3 get a 3-level trail,
        # and siblings under different H3s differ — without new parents.
        c = MarkdownAwareChunker()
        text = (
            "# Setup Guide\n\n## Installation\n\nGeneral intro here.\n\n"
            "### Linux\n\nLinux steps here.\n\n"
            "### Windows\n\nWindows steps here.\n"
        )
        parents, children = c.chunk_document(text, "d")
        # Parent granularity unchanged: one parent for the H2 section.
        assert [p.heading_path for p in parents] == ["Setup Guide > Installation"]
        child_paths = {ch.heading_path for ch in children}
        assert "Setup Guide > Installation" in child_paths              # the intro
        assert "Setup Guide > Installation > Linux" in child_paths      # 3-level
        assert "Setup Guide > Installation > Windows" in child_paths
        # all children still belong to the single parent
        assert all(ch.parent_id == parents[0].parent_id for ch in children)

    def test_breadcrumb_depth_is_capped(self):
        # breadcrumb_max_depth excludes headings deeper than the cap.
        c = MarkdownAwareChunker(breadcrumb_max_depth=3)
        text = "# A\n\n## B\n\n### C\n\ntext\n\n#### D\n\nmore text"
        _, children = c.chunk_document(text, "d")
        # H4 'D' is past the cap -> it does not appear in any breadcrumb.
        assert all("D" not in ch.heading_path.split(" > ") for ch in children)
        assert any(ch.heading_path == "A > B > C" for ch in children)


# --------------------------------------------------------------------------- #
# Atomic preservation
# --------------------------------------------------------------------------- #
class TestAtomicPreservation:
    def test_code_block_never_split(self):
        # Tiny child budget — the code block must STILL stay whole as one child.
        c = MarkdownAwareChunker(child_max_tokens=3, token_counter=_char4)
        text = "# H\n\n## Code\n\n```py\nline_one()\nline_two()\nline_three()\n```"
        _, children = c.chunk_document(text, "d")
        code = [ch for ch in children if ch.chunk_type == "code"]
        assert len(code) == 1
        assert "line_one()" in code[0].text and "line_three()" in code[0].text

    def test_small_list_kept_whole(self):
        # A list that fits the budget stays a single atomic 'list' chunk.
        c = MarkdownAwareChunker(child_max_tokens=100, token_counter=_char4)
        text = "# H\n\n## L\n\n- first item\n- second item\n- third item"
        _, children = c.chunk_document(text, "d")
        lists = [ch for ch in children if ch.chunk_type == "list"]
        assert len(lists) == 1
        for item in ("first item", "second item", "third item"):
            assert item in lists[0].text

    def test_oversized_list_splits_at_top_level_items(self):
        # A list over budget splits at top-level items — never inside an item.
        c = MarkdownAwareChunker(child_max_tokens=3, token_counter=_char4)
        text = "# H\n\n## L\n\n- first item\n- second item\n- third item"
        _, children = c.chunk_document(text, "d")
        lists = [ch for ch in children if ch.chunk_type == "list"]
        assert len(lists) >= 2                       # actually split
        # every item survives, each as a whole "- X item" line
        body = "\n".join(l.text for l in lists)
        for item in ("- first item", "- second item", "- third item"):
            assert item in body

    def test_list_item_with_nested_lines_never_split(self):
        # A multi-line top-level item stays intact even when the list is split.
        c = MarkdownAwareChunker(child_max_tokens=3, token_counter=_char4)
        text = ("# H\n\n## L\n\n"
                "- item one\n  continuation of one\n"
                "- item two\n  continuation of two")
        _, children = c.chunk_document(text, "d")
        lists = [ch for ch in children if ch.chunk_type == "list"]
        # the continuation line stays in the same chunk as its marker line
        for l in lists:
            if "- item one" in l.text:
                assert "continuation of one" in l.text
            if "- item two" in l.text:
                assert "continuation of two" in l.text

    def test_oversized_table_split_repeats_header(self):
        c = MarkdownAwareChunker(child_max_tokens=6, token_counter=_char4)  # forces a multi-piece split
        rows = "\n".join(f"| {i} | v{i} |" for i in range(1, 9))
        text = f"# H\n\n## T\n\n| ID | Val |\n| --- | --- |\n{rows}"
        _, children = c.chunk_document(text, "d")
        tables = [ch for ch in children if ch.chunk_type == "table"]
        assert len(tables) >= 2                    # actually split
        for t in tables:
            lines = t.text.split("\n")
            assert lines[0] == "| ID | Val |"      # header repeated in every piece
            assert set(lines[1].strip()) <= set("|-: ")
        # every data row survives exactly once across the pieces
        body = "\n".join(t.text for t in tables)
        for i in range(1, 9):
            assert f"| {i} | v{i} |" in body

    def test_small_table_kept_as_single_child(self):
        c = MarkdownAwareChunker()
        text = "# H\n\n## T\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n| 3 | 4 |"
        _, children = c.chunk_document(text, "d")
        tables = [ch for ch in children if ch.chunk_type == "table"]
        assert len(tables) == 1
        assert "| 1 | 2 |" in tables[0].text and "| 3 | 4 |" in tables[0].text


# --------------------------------------------------------------------------- #
# Prose sizing + overlap
# --------------------------------------------------------------------------- #
class TestProseSizingAndOverlap:
    def test_prose_split_into_multiple_children(self):
        c = MarkdownAwareChunker(child_max_tokens=5, child_overlap_tokens=0, token_counter=_char4)
        body = " ".join(f"Sentence number {i} here." for i in range(1, 12))
        text = f"# H\n\n## Section\n\n{body}"
        _, children = c.chunk_document(text, "d")
        prose = [ch for ch in children if ch.chunk_type == "prose" and ch.heading_path.endswith("Section")]
        assert len(prose) >= 2

    def test_overlap_prepends_previous_tail(self):
        # Use the flat token_window path (no heading line to merge into the
        # first sentence) so the overlap behaviour is unambiguous.
        c = MarkdownAwareChunker(child_max_tokens=8, child_overlap_tokens=5, token_counter=_char4)
        text = ("First sentence here. Second sentence here. "
                "Third sentence here. Fourth sentence here.")
        parents, children = c.chunk_document(text, "d")
        assert parents == []                       # token_window path
        assert len(children) >= 2
        # Each window after the first carries the tail of the previous one.
        assert "First sentence here" in children[1].text


# --------------------------------------------------------------------------- #
# BaseChunker compatibility
# --------------------------------------------------------------------------- #
class TestHeadingOnlySuppression:
    def test_title_only_section_is_not_emitted(self):
        # "# Title" with no body before the first "## A" must NOT become a chunk;
        # its title lives in the children's heading_path instead.
        c = MarkdownAwareChunker()
        text = "# Title\n\n## A\n\nAlpha body here.\n\n## B\n\nBeta body here."
        parents, children = c.chunk_document(text, "d")
        assert all(p.heading_path != "Title" for p in parents)   # no title-only parent
        assert all(ch.text.strip() not in ("# Title", "Title") for ch in children)
        # but the title is still in every child's breadcrumb
        assert all(ch.heading_path.startswith("Title > ") for ch in children)

    def test_section_with_body_is_kept(self):
        c = MarkdownAwareChunker()
        text = "# Title\n\nPreamble under the title.\n\n## A\n\nAlpha."
        parents, _ = c.chunk_document(text, "d")
        paths = [p.heading_path for p in parents]
        assert "Title" in paths            # preamble keeps the title section
        assert "Title > A" in paths


class TestContextualizedSerializer:
    def test_shape_and_breadcrumb_prepended(self):
        c = MarkdownAwareChunker()
        text = "# Setup Guide\n\n## Installation\n\nDownload the installer. Run it."
        _, children = c.chunk_document(text, "d")
        dicts = c.to_contextualized_dicts(children)
        assert len(dicts) == len(children)
        d0 = dicts[0]
        assert set(d0) == {"index", "text", "n_chars", "n_tokens", "metadata"}
        assert d0["index"] == 0
        assert d0["metadata"] == {"headings": ["Setup Guide", "Installation"]}
        # breadcrumb prepended, markdown heading markers stripped, body present
        assert d0["text"].startswith("Setup Guide\nInstallation\n")
        assert "# Setup Guide" not in d0["text"] and "## Installation" not in d0["text"]
        assert "Download the installer." in d0["text"]
        assert d0["n_chars"] == len(d0["text"])
        assert d0["n_tokens"] >= 1

    def test_indices_are_sequential(self):
        c = MarkdownAwareChunker(child_max_tokens=5)
        text = "# H\n\n## S\n\n" + " ".join(f"Sentence {i} body." for i in range(30))
        _, children = c.chunk_document(text, "d")
        dicts = c.to_contextualized_dicts(children)
        assert [d["index"] for d in dicts] == list(range(len(dicts)))

    def test_table_child_keeps_markdown_in_body(self):
        c = MarkdownAwareChunker()
        text = "# H\n\n## T\n\n| A | B |\n| --- | --- |\n| 1 | 2 |"
        _, children = c.chunk_document(text, "d")
        dicts = c.to_contextualized_dicts(children)
        table_dict = next(d for d in dicts if "| 1 | 2 |" in d["text"])
        assert table_dict["metadata"]["headings"] == ["H", "T"]
        assert table_dict["text"].startswith("H\nT\n")


class TestTokenizerSizing:
    def test_resolver_cohere_uses_512_limit(self):
        # Cohere embed v3 input limit is 512 regardless of whether the native
        # tokenizer loads (it degrades to cl100k/char-approx but keeps the limit).
        counter, max_tokens = resolve_token_counter("cohere.embed-multilingual-v3")
        assert max_tokens == 512
        assert callable(counter) and counter("hello world") >= 1

    def test_resolver_unknown_model_defaults(self):
        counter, max_tokens = resolve_token_counter(None)
        assert max_tokens == 512
        assert callable(counter)

    def test_chunker_picks_up_embedding_model_limit(self):
        c = MarkdownAwareChunker(embedding_model_id="cohere.embed-multilingual-v3")
        assert c.max_input_tokens == 512

    def test_explicit_token_counter_is_used(self):
        # Inject a word counter; sizing must use it (not tiktoken/char-approx).
        c = MarkdownAwareChunker(token_counter=lambda t: len(t.split()))
        assert c._count_tokens("one two three four") == 4

    def test_max_input_tokens_override(self):
        c = MarkdownAwareChunker(embedding_model_id="cohere.embed-english-v3",
                                 max_input_tokens=256)
        assert c.max_input_tokens == 256


def _words(text: str) -> int:
    """Exact, additive token counter (1 token = 1 whitespace-token) for budget tests."""
    return len(text.split())


class TestTokenBudget:
    def test_effective_child_max_reserves_breadcrumb_and_reserve(self):
        # breadcrumb "Alpha\nBeta" = 2 tokens under the word counter
        c = MarkdownAwareChunker(token_counter=_words, max_input_tokens=200,
                                 child_max_tokens=500, reserve_tokens=0)
        assert c._effective_child_max("Alpha > Beta") == 198            # 200 - 2
        c2 = MarkdownAwareChunker(token_counter=_words, max_input_tokens=200,
                                  child_max_tokens=500, reserve_tokens=50)
        assert c2._effective_child_max("Alpha > Beta") == 148           # 200 - 2 - 50
        c3 = MarkdownAwareChunker(token_counter=_words, max_input_tokens=200,
                                  child_max_tokens=30)
        assert c3._effective_child_max("Alpha > Beta") == 30            # capped by child target

    def test_contextualized_never_exceeds_input_limit(self):
        # With the breadcrumb reserved, no embedded (breadcrumb + body) chunk may
        # exceed the model input limit — the bug that produced a 529>512 chunk.
        c = MarkdownAwareChunker(token_counter=_words, max_input_tokens=120,
                                 child_max_tokens=500, reserve_tokens=0)
        body = " ".join(f"Sentence {i} alpha beta." for i in range(80))
        text = f"# Document Title Alpha\n\n## Section Beta Gamma\n\n{body}"
        _, children = c.chunk_document(text, "d")
        dicts = c.to_contextualized_dicts(children)
        assert len(dicts) >= 2                                          # actually split
        assert all(d["n_tokens"] <= 120 for d in dicts)


class TestMergeSmallChunks:
    def test_small_prose_merged_into_previous_sibling(self):
        c = MarkdownAwareChunker(token_counter=_words, min_chunk_tokens=5)
        raw = [
            ("prose", "one two three four five six", "Doc > Sec"),
            ("prose", "tiny bit", "Doc > Sec"),          # 2 words < 5 -> merge
            ("table", "| a |", "Doc > Sec"),
        ]
        out = c._merge_small_prose(raw)
        assert len(out) == 2
        assert out[0][0] == "prose" and "tiny bit" in out[0][1]
        assert out[1][0] == "table"                       # atomic block untouched

    def test_leading_small_prose_absorbs_next(self):
        c = MarkdownAwareChunker(token_counter=_words, min_chunk_tokens=5)
        raw = [
            ("prose", "tiny", "P"),                        # small, no prior prose
            ("prose", "a slightly bigger chunk here now", "P"),
        ]
        out = c._merge_small_prose(raw)
        assert len(out) == 1 and out[0][1].startswith("tiny")

    def test_no_merge_across_different_breadcrumbs(self):
        c = MarkdownAwareChunker(token_counter=_words, min_chunk_tokens=5)
        raw = [("prose", "big enough chunk of words here", "A"),
               ("prose", "tiny", "B")]
        out = c._merge_small_prose(raw)
        assert len(out) == 2                               # different sections, not merged

    def test_merge_can_be_disabled(self):
        c = MarkdownAwareChunker(token_counter=_words, min_chunk_tokens=0)
        raw = [("prose", "big chunk here now", "P"), ("prose", "tiny", "P")]
        assert c._merge_small_prose(raw) == raw

    def test_no_orphans_end_to_end(self):
        # A section that would split into a tiny trailing remainder ends up with
        # no orphan chunks below the threshold.
        c = MarkdownAwareChunker(token_counter=_words, child_max_tokens=10,
                                 child_overlap_tokens=0, min_chunk_tokens=4)
        body = " ".join(f"s{i} a b." for i in range(25))   # 4-word sentences
        text = f"# Title\n\n## Section\n\n{body}"
        _, children = c.chunk_document(text, "d")
        prose = [ch for ch in children if ch.chunk_type == "prose"]
        assert len(prose) >= 2
        assert all(ch.token_count >= 4 for ch in prose)    # no sub-threshold orphans


class TestBaseChunkerCompat:
    def test_chunk_text_returns_list_of_strings(self):
        c = MarkdownAwareChunker()
        out = c.chunk_text("# A\n\nbody a.\n\n## B\n\nbody b.")
        assert isinstance(out, list)
        assert out and all(isinstance(s, str) for s in out)

    def test_chunk_text_honors_max_chunk_size_override(self):
        c = MarkdownAwareChunker(token_counter=_char4)
        out = c.chunk_text("# H\n\n## S\n\n" + " ".join(f"S{i} here." for i in range(40)),
                           max_chunk_size=5)
        assert len(out) >= 2
