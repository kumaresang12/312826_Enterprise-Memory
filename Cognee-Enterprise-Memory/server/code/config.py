"""Settings adapter for the repo loader, sourced from EM's config.

``server/code/services/repo_loader.py`` is a verbatim copy of
Cognee-CodeGraph's loader and expects a ``settings`` object with the
original attribute names (``max_files``, ``clone_root`` …). This thin
shim exposes exactly those names, pulling values from EM's single
:data:`server.config.settings` dataclass.

NOTE: this is a PURE-PYTHON path. EM clones a repo and pushes its
source files through the existing upstream ``/add`` + ``/cognify``
HTTP proxy (same as document uploads) — it does NOT import the cognee
SDK. So none of the SDK-era settings (service account, embed budget,
write batching) live here anymore.
"""

from __future__ import annotations

from server.config import settings as _em


class _CodeSettings:
    """Read-only view mapping EM config -> repo-loader attribute names."""

    # Walk caps.
    max_files: int = _em.code_max_files
    max_file_bytes: int = _em.code_max_file_bytes

    # Default file-extension allow-list (per-call override on the request).
    default_languages = list(_em.code_default_languages)

    # Clone workspace (empty -> OS temp dir) + optional PAT fallback.
    clone_root = _em.code_clone_root
    github_token = _em.code_github_token


settings = _CodeSettings()
