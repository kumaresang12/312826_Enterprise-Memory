"""
Tokenizer resolution for chunk sizing.
======================================
Chunks must be sized with the **embedding model's own tokenizer**, not a
generic one — otherwise the token budget is wrong. ``cl100k_base`` (GPT/Claude)
under-counts versus Cohere's multilingual BPE for non-English text, so a chunk
sized to 500 ``cl100k`` tokens can exceed Cohere ``embed-multilingual-v3``'s
512-token input limit and get silently truncated at embed time.

:func:`resolve_token_counter` maps an ``embedding_model_id`` to a
``(count_tokens, max_input_tokens)`` pair:

    Cohere embed v3  -> the Cohere HuggingFace tokenizer (exact), limit 512
    anything else    -> tiktoken cl100k_base
    neither available -> character approximation (1 token ≈ 4 chars)

The Cohere tokenizer is loaded through HuggingFace ``transformers`` (already
present transitively via ``sentence-transformers``), so no new dependency is
added. It downloads/caches the tokenizer once; if the download or the library
is unavailable the resolver degrades gracefully with a warning.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Callable, Optional, Tuple

logger = logging.getLogger(__name__)

TokenCounter = Callable[[str], int]

# Cohere embed v3 family: HuggingFace tokenizer id + hard input-token limit.
_COHERE_MULTILINGUAL = ("Cohere/Cohere-embed-multilingual-v3.0", 512)
_COHERE_ENGLISH = ("Cohere/Cohere-embed-english-v3.0", 512)
_DEFAULT_MAX_INPUT_TOKENS = 512


def _char_approx(text: str) -> int:
    """Fallback: ~4 characters per token."""
    return max(1, len(text) // 4)


def resolve_token_counter(
    embedding_model_id: Optional[str],
    fallback_encoding: str = "cl100k_base",
) -> Tuple[TokenCounter, int]:
    """Return ``(count_tokens, max_input_tokens)`` for an embedding model.

    Args:
        embedding_model_id: e.g. ``"cohere.embed-multilingual-v3"``. ``None``
            selects the generic ``fallback_encoding`` tokenizer.
        fallback_encoding: tiktoken encoding used when the model is unknown or
            its native tokenizer cannot be loaded.
    """
    model = (embedding_model_id or "").lower()

    if "cohere" in model or "embed-multilingual" in model or "embed-english" in model:
        hf_id, max_tokens = _COHERE_ENGLISH if "english" in model else _COHERE_MULTILINGUAL
        counter = _load_hf_counter(hf_id)
        if counter is not None:
            logger.info("Chunk sizing: using embedding-model tokenizer %s (limit %d)", hf_id, max_tokens)
            return counter, max_tokens
        logger.warning(
            "Cohere tokenizer for %r unavailable; falling back to %s (token counts approximate)",
            embedding_model_id, fallback_encoding,
        )
        return _load_tiktoken_counter(fallback_encoding), max_tokens

    return _load_tiktoken_counter(fallback_encoding), _DEFAULT_MAX_INPUT_TOKENS


@lru_cache(maxsize=8)
def _load_hf_counter(hf_id: str) -> Optional[TokenCounter]:
    """Build a counter from a HuggingFace tokenizer, or None if unavailable.

    Cached so the tokenizer is loaded once per process, not per chunker/document.
    """
    try:
        from transformers import AutoTokenizer
    except Exception as exc:  # noqa: BLE001 - ImportError or optional-dep probing errors
        logger.warning("transformers unavailable (%s) — cannot load %s", exc, hf_id)
        return None
    try:
        tok = AutoTokenizer.from_pretrained(hf_id)
    except Exception as exc:  # noqa: BLE001 - network/auth/cache failures all degrade gracefully
        logger.warning("Failed to load HF tokenizer %r: %s", hf_id, exc)
        return None

    def count(text: str) -> int:
        return len(tok.encode(text, add_special_tokens=False))

    return count


@lru_cache(maxsize=8)
def _load_tiktoken_counter(encoding: str) -> TokenCounter:
    """Build a tiktoken counter (cached), falling back to char approximation."""
    try:
        import tiktoken
        enc = tiktoken.get_encoding(encoding)
        return lambda text: len(enc.encode(text))
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "tiktoken (%s) unavailable (%s); using char approximation (1 token ≈ 4 chars)",
            encoding, exc,
        )
        return _char_approx
