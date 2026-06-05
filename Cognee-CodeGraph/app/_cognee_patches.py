"""Cognee SDK patches needed for Cognee-CodeGraph.

This is the smaller cousin of ``Cognee-Migration/app/_cognee_patches``:
the migrate-table SQL-quoting workaround isn't relevant here, but two
LiteLLM-side fixes very much are.

1. **``dimensions`` strip** — Cognee runs the
   ``LiteLLMEmbeddingEngine`` to embed every node we ingest, and that
   engine always forwards ``dimensions=<embed_dim>`` to
   ``litellm.aembedding``. LiteLLM's OpenAI-compat validator rejects
   the kwarg for any model that isn't ``text-embedding-3``-family
   (which includes every Bedrock-hosted Cohere model we use). We
   strip the kwarg ourselves before LiteLLM gets to see it.

2. **Per-input truncation** — Bedrock's
   ``cohere.embed-multilingual-v3`` (and the English variant) front-
   end enforces a hard ``maxLength: 2048`` characters on every entry
   in the ``texts`` array. Anything over that is refused outright
   with ``BedrockException: Context Window Error`` — Bedrock does NOT
   auto-truncate. Source files in real repos routinely produce
   ``FunctionDefinition.source_code`` or
   ``TextSummary.text`` longer than 2 KB. We pre-truncate each input
   string here so the embedding call always lands inside Cohere's
   window. Truncation is logged (count + original max length) so
   operators can see when it's biting.

Both patches are intentionally idempotent — a marker attribute on the
wrapped callable prevents double-wrapping when ``apply_all`` is
invoked more than once per process (boot + startup hook).
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def apply_all() -> None:
    """Apply boot-time patches this process needs.

    Order matters:

    1. Upstream env loader runs FIRST so cognee picks up
       ``DB_PROVIDER=postgres`` (and the storage roots) before any
       cognee config singleton is constructed.
    2. The truncation wrapper sits OUTSIDE the dimensions one so when
       an inbound call arrives we first shrink the inputs and then
       strip the unsupported kwarg before delegating to the real
       ``litellm.*embedding``.
    """
    _load_upstream_cognee_env()
    _apply_litellm_dimensions_patch()
    _apply_litellm_truncate_patch()
    _apply_litellm_empty_message_patch()


def _load_upstream_cognee_env() -> None:
    """Load the upstream cognee ``.env`` into this process's environment.

    Why this is necessary
    ---------------------
    Cognee-CodeGraph imports the cognee SDK in-process (see
    ``ingest_pipeline._write_to_cognee`` and ``_run_cognify_layer``).
    Cognee resolves its backend configuration lazily, via
    ``RelationalConfig`` / ``VectorConfig`` / ``GraphConfig`` —
    pydantic-settings classes with ``env_file=".env"`` (relative to
    CWD) and **no env prefix**. That means cognee reads bare
    variables like ``DB_PROVIDER``, ``DATA_ROOT_DIRECTORY``, etc.

    Cognee-CodeGraph's OWN ``.env`` (``Cognee-CodeGraph/.env``) uses
    the prefix ``COGNEE_CODEGRAPH_*`` (see ``app/config.py``), and
    deliberately does NOT contain the cognee backend variables. So
    if we don't seed ``os.environ`` ourselves, cognee inside this
    process falls back to its defaults:

      * ``DB_PROVIDER=sqlite``     → spins up a LOCAL SQLite file
      * ``DATA_ROOT_DIRECTORY``    → ``./.data_storage`` (CWD-relative)
      * ``SYSTEM_ROOT_DIRECTORY``  → ``./.cognee_system`` (CWD-relative)
      * ``CACHE_ROOT_DIRECTORY``   → ``./.cognee_cache``  (CWD-relative)

    Two concrete failure modes that produces:

      1. CodeGraph's SQLite hits ``OperationalError: database is locked``
         under the parallel writers that ``cognee.add`` /
         ``cognee.cognify`` fan out (the same class of bug we
         already fixed for the upstream server by switching to
         Postgres). The user sees 30-minute hangs that eventually
         error out.
      2. CodeGraph writes its LanceDB + Kuzu/Ladybug data into a
         DIFFERENT directory tree than the upstream server, so
         ingests done via CodeGraph are INVISIBLE to the upstream
         server's ``/search`` / ``/datasets`` routes (and vice
         versa). The "shared backend" architecture silently breaks
         in two.

    Loading the upstream ``.env`` into our process unifies CodeGraph
    and the upstream onto the same Postgres + same storage roots,
    so the two processes share state correctly and CodeGraph stops
    creating its own orphan SQLite file.

    Configuration
    -------------
    Path comes from ``COGNEE_UPSTREAM_ENV_PATH`` (default
    ``C:\\Projects\\Reinv.AI\\cognee\\.env``). ``override=False`` so
    explicit OS env vars (CI / containers) still win over the file —
    same precedence the upstream launcher uses.
    """
    import os  # noqa: WPS433 — keep this self-contained for safety
    from pathlib import Path

    default_path = Path(r"C:\Projects\Reinv.AI\cognee\.env")
    env_path = Path(
        os.environ.get("COGNEE_UPSTREAM_ENV_PATH", str(default_path))
    )

    if not env_path.is_file():
        logger.warning(
            "[PATCH/ENV] upstream cognee .env not found at %s; "
            "cognee inside this process will fall back to its "
            "defaults (DB_PROVIDER=sqlite, ./.data_storage, "
            "./.cognee_system, ./.cognee_cache) which will (a) hit "
            "lock contention under parallel writes and (b) be "
            "invisible to the upstream cognee server. Set "
            "COGNEE_UPSTREAM_ENV_PATH or copy the upstream .env "
            "into place.",
            env_path,
        )
        return

    try:
        from dotenv import load_dotenv  # type: ignore[import-not-found]
    except ImportError:
        logger.warning(
            "[PATCH/ENV] python-dotenv not available; cannot load "
            "upstream env from %s — falling back to whatever is "
            "already in os.environ.",
            env_path,
        )
        return

    load_dotenv(dotenv_path=env_path, override=False)

    db_provider = os.environ.get("DB_PROVIDER", "<unset>")
    db_host = os.environ.get("DB_HOST", "<unset>")
    db_name = os.environ.get("DB_NAME", "<unset>")
    system_root = os.environ.get("SYSTEM_ROOT_DIRECTORY", "<unset>")
    logger.info(
        "[PATCH/ENV] loaded upstream cognee env from %s "
        "(DB_PROVIDER=%s DB_HOST=%s DB_NAME=%s SYSTEM_ROOT_DIRECTORY=%s)",
        env_path,
        db_provider,
        db_host,
        db_name,
        system_root,
    )
    if db_provider == "sqlite":
        logger.warning(
            "[PATCH/ENV] upstream .env still has DB_PROVIDER=sqlite; "
            "CodeGraph will hit the same SQLite lock-contention bugs "
            "the upstream just got fixed for. Switch the upstream "
            ".env to DB_PROVIDER=postgres (and run the bootstrap "
            "script) before re-running ingests."
        )


def _apply_litellm_dimensions_patch() -> None:
    """Strip ``dimensions=`` from litellm embedding calls.

    See ``Cognee-Migration/app/_cognee_patches.py`` for the full
    rationale — this is a byte-for-byte port of that fix into a
    sibling process so we don't depend on Cognee-Migration being
    importable.
    """
    try:
        import litellm  # type: ignore
    except ImportError:
        logger.error(
            "[PATCH/LITELLM] litellm is not importable — is the "
            "cognee venv active? Run "
            "C:\\Projects\\Reinv.AI\\cognee\\.venv\\Scripts\\Activate.ps1 "
            "first."
        )
        return

    if not getattr(litellm.aembedding, "_dim_strip_patched", False):
        _original_aembedding = litellm.aembedding

        async def _patched_aembedding(*args: Any, **kwargs: Any) -> Any:
            kwargs.pop("dimensions", None)
            return await _original_aembedding(*args, **kwargs)

        _patched_aembedding._dim_strip_patched = True  # type: ignore[attr-defined]
        _patched_aembedding.__wrapped__ = _original_aembedding  # type: ignore[attr-defined]
        litellm.aembedding = _patched_aembedding
        logger.info(
            "[PATCH/LITELLM] wrapped litellm.aembedding to strip the "
            "unsupported 'dimensions' kwarg before each call."
        )

    if hasattr(litellm, "embedding") and not getattr(
        litellm.embedding, "_dim_strip_patched", False
    ):
        _original_embedding = litellm.embedding

        def _patched_embedding(*args: Any, **kwargs: Any) -> Any:
            kwargs.pop("dimensions", None)
            return _original_embedding(*args, **kwargs)

        _patched_embedding._dim_strip_patched = True  # type: ignore[attr-defined]
        _patched_embedding.__wrapped__ = _original_embedding  # type: ignore[attr-defined]
        litellm.embedding = _patched_embedding
        logger.info(
            "[PATCH/LITELLM] wrapped litellm.embedding (sync) to "
            "strip the unsupported 'dimensions' kwarg before each call."
        )


def _apply_litellm_truncate_patch() -> None:
    """Truncate every input string before calling the embedding endpoint.

    Bedrock's Cohere embed front-end enforces ``maxLength: 2048``
    chars per item in ``texts``. Any longer input is rejected with
    ``Malformed input request`` and no auto-truncation. We clip on
    our side using a configurable budget (``settings.embed_max_chars``,
    default 2000 — slightly under the wall to leave headroom for
    multi-byte UTF-8 and provider-side token mapping).

    Cognee can pass the input as a positional arg, as ``input=``, or
    (legacy) ``texts=``. We normalise all three so the truncation
    sits in one place. Strings ARE silently mutated; lists are
    rebuilt to a list of clipped strings (numerical inputs are left
    untouched).
    """
    try:
        import litellm  # type: ignore
    except ImportError:
        logger.error(
            "[PATCH/LITELLM] litellm is not importable for truncate "
            "patch."
        )
        return

    try:
        from app.config import settings
        max_chars = int(getattr(settings, "embed_max_chars", 2000) or 2000)
    except Exception:  # noqa: BLE001
        # Config import shouldn't fail here, but if it does fall
        # back to the conservative Bedrock-Cohere ceiling.
        max_chars = 2000

    def _clip(value: Any) -> tuple[Any, int]:
        """Return ``(clipped_value, truncated_count)``.

        ``truncated_count`` is the number of strings we actually
        shortened — used purely for the log line below.
        """
        if isinstance(value, str):
            if len(value) > max_chars:
                return value[:max_chars], 1
            return value, 0
        if isinstance(value, list):
            count = 0
            out: list[Any] = []
            for item in value:
                if isinstance(item, str) and len(item) > max_chars:
                    out.append(item[:max_chars])
                    count += 1
                else:
                    out.append(item)
            return out, count
        return value, 0

    def _apply_to_kwargs(args: tuple, kwargs: dict) -> tuple[tuple, dict, int]:
        """Clip whichever of args[0] / kwargs[input|texts] holds the
        embedding input. Returns the rewritten ``(args, kwargs, n)``."""
        total = 0

        for key in ("input", "texts"):
            if key in kwargs:
                kwargs[key], n = _clip(kwargs[key])
                total += n

        if args and total == 0:
            # Some callers pass the input positionally — first arg
            # is the only candidate per litellm's signature.
            first, n = _clip(args[0])
            args = (first,) + tuple(args[1:])
            total += n

        return args, kwargs, total

    if not getattr(litellm.aembedding, "_truncate_patched", False):
        _aembedding = litellm.aembedding

        async def _truncating_aembedding(*args: Any, **kwargs: Any) -> Any:
            args, kwargs, n = _apply_to_kwargs(args, kwargs)
            if n:
                logger.info(
                    "[PATCH/LITELLM] truncated %d embedding input(s) "
                    "to %d chars to fit Bedrock/Cohere's window.",
                    n,
                    max_chars,
                )
            return await _aembedding(*args, **kwargs)

        _truncating_aembedding._truncate_patched = True  # type: ignore[attr-defined]
        _truncating_aembedding.__wrapped__ = _aembedding  # type: ignore[attr-defined]
        litellm.aembedding = _truncating_aembedding
        logger.info(
            "[PATCH/LITELLM] wrapped litellm.aembedding to clip each "
            "input string to <=%d chars before forwarding to the "
            "provider.",
            max_chars,
        )

    if hasattr(litellm, "embedding") and not getattr(
        litellm.embedding, "_truncate_patched", False
    ):
        _embedding = litellm.embedding

        def _truncating_embedding(*args: Any, **kwargs: Any) -> Any:
            args, kwargs, n = _apply_to_kwargs(args, kwargs)
            if n:
                logger.info(
                    "[PATCH/LITELLM] truncated %d embedding input(s) "
                    "to %d chars (sync) to fit Bedrock/Cohere's "
                    "window.",
                    n,
                    max_chars,
                )
            return _embedding(*args, **kwargs)

        _truncating_embedding._truncate_patched = True  # type: ignore[attr-defined]
        _truncating_embedding.__wrapped__ = _embedding  # type: ignore[attr-defined]
        litellm.embedding = _truncating_embedding
        logger.info(
            "[PATCH/LITELLM] wrapped litellm.embedding (sync) to clip "
            "each input string to <=%d chars before forwarding to the "
            "provider.",
            max_chars,
        )


# Non-whitespace stand-in for chunk text that normalises to empty. Must
# contain at least one non-whitespace character to satisfy Bedrock's
# Claude validator.
_EMPTY_MESSAGE_PLACEHOLDER = "(empty)"


def _scrub_empty_message_content(messages: Any) -> int:
    """Replace whitespace-only message content in-place; return #fixed.

    Handles both ``content: str`` and the Anthropic multi-block
    ``content: [{"type": "text", "text": ...}]`` shapes.
    """
    if not isinstance(messages, list):
        return 0
    fixed = 0
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        content = msg.get("content")
        if isinstance(content, str):
            if content.strip() == "":
                msg["content"] = _EMPTY_MESSAGE_PLACEHOLDER
                fixed += 1
        elif isinstance(content, list):
            for block in content:
                if (
                    isinstance(block, dict)
                    and block.get("type") == "text"
                    and isinstance(block.get("text"), str)
                    and block["text"].strip() == ""
                ):
                    block["text"] = _EMPTY_MESSAGE_PLACEHOLDER
                    fixed += 1
    return fixed


def _apply_litellm_empty_message_patch() -> None:
    """Sanitise whitespace-only message content before completion calls.

    Why this is necessary here (and not only upstream)
    --------------------------------------------------
    Cognee-CodeGraph runs ``cognee.cognify`` IN-PROCESS (see
    ``ingest_pipeline._run_cognify_layer``), so the per-chunk extraction
    completion calls execute against THIS process's ``litellm`` — the
    upstream launcher's identical patch never touches them. A repo whose
    files include comment-only / whitespace-only sources produces chunks
    that normalise to empty text, and Bedrock's Claude validator rejects
    the resulting message::

        litellm.BadRequestError: BedrockException - {"message":"... messages:
        text content blocks must contain non-whitespace text"}

    instructor then retries the SAME empty input (identical failures)
    until the cognify job aborts. We swap blank content for a single
    non-whitespace placeholder so the request is valid; the model
    returns a trivial result for that chunk and the pipeline continues.
    Idempotent via a marker attribute.
    """
    try:
        import litellm  # type: ignore
    except ImportError:
        logger.error(
            "[PATCH/LITELLM] litellm is not importable for empty-message "
            "patch."
        )
        return

    if not getattr(litellm.acompletion, "_empty_msg_patched", False):
        _acompletion = litellm.acompletion

        async def _patched_acompletion(*args: Any, **kwargs: Any) -> Any:
            fixed = _scrub_empty_message_content(kwargs.get("messages"))
            if fixed:
                logger.info(
                    "[PATCH/LITELLM] empty-message patch: replaced %d blank "
                    "message content block(s) with %r before acompletion.",
                    fixed,
                    _EMPTY_MESSAGE_PLACEHOLDER,
                )
            return await _acompletion(*args, **kwargs)

        _patched_acompletion._empty_msg_patched = True  # type: ignore[attr-defined]
        _patched_acompletion.__wrapped__ = _acompletion  # type: ignore[attr-defined]
        litellm.acompletion = _patched_acompletion
        logger.info(
            "[PATCH/LITELLM] wrapped litellm.acompletion to replace blank "
            "message content before each call (avoids Bedrock/Claude "
            "'non-whitespace text' rejection)."
        )

    if hasattr(litellm, "completion") and not getattr(
        litellm.completion, "_empty_msg_patched", False
    ):
        _completion = litellm.completion

        def _patched_completion(*args: Any, **kwargs: Any) -> Any:
            fixed = _scrub_empty_message_content(kwargs.get("messages"))
            if fixed:
                logger.info(
                    "[PATCH/LITELLM] empty-message patch: replaced %d blank "
                    "message content block(s) with %r before completion (sync).",
                    fixed,
                    _EMPTY_MESSAGE_PLACEHOLDER,
                )
            return _completion(*args, **kwargs)

        _patched_completion._empty_msg_patched = True  # type: ignore[attr-defined]
        _patched_completion.__wrapped__ = _completion  # type: ignore[attr-defined]
        litellm.completion = _patched_completion
        logger.info(
            "[PATCH/LITELLM] wrapped litellm.completion (sync) to replace "
            "blank message content before each call."
        )
