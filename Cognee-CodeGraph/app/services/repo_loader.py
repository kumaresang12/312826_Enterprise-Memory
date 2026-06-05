"""Repo loader: clone a GitHub URL OR copy from a local path.

Owns the *I/O* side of ingestion — git clone, directory walk, file
read with the per-language allow-list. Returns an iterator of
``(relative_path, language_extension, source_text)`` tuples that the
ingest pipeline turns into ``ParsedFile``s.

Decisions worth remembering:

* **Shallow clone (depth=1)** — we never need history, and shallow
  clones pull ~10x less data on a typical repo.
* **No subprocess shell** — :class:`git.Repo.clone_from` is used
  directly, so no shell-quoting issues on Windows.
* **Excludes are layered** — built-in (``.git``, ``node_modules``,
  ``__pycache__``, ``dist``, ``build``, ``venv``, ``.venv``) plus
  caller-supplied are merged into one set before the walk.
* **Hard caps** — ``settings.max_files`` and
  ``settings.max_file_bytes`` are checked during the walk. The
  walker yields what's allowed and records the rest under
  ``skipped`` so the operator can see what didn't make it in.
"""

from __future__ import annotations

import contextlib
import logging
import os
import re
import shutil
import stat
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, List
from urllib.parse import urlparse

from app.config import settings

logger = logging.getLogger(__name__)


# ── Proxy-env safety net for git ───────────────────────────────────
#
# Background
# ----------
# Git on Windows uses libcurl for HTTPS, and libcurl reads proxy
# configuration from a handful of env vars (``HTTPS_PROXY``,
# ``HTTP_PROXY``, ``ALL_PROXY`` — lower- and upper-case both accepted).
# If ANY of those vars is set to a malformed value, libcurl rejects
# the request before it can even leave the machine, with::
#
#     fatal: unable to access 'https://github.com/...':
#     URL rejected: Port number was not a decimal number between 0 and 65535
#
# Common Windows corporate breakages we've seen produce this:
#
#   * literal placeholder strings:        ``http://proxy.corp.com:port``
#   * trailing colon, no port:            ``http://proxy.corp.com:``
#   * scheme-less host:                   ``proxy.corp.com:8080``
#   * out-of-range port:                  ``http://proxy.corp.com:99999``
#   * empty scheme with bad host:         ``://proxy:port``
#
# The user's interactive shell can be perfectly clean while the
# CodeGraph Python process inherits a bad value (e.g. from a venv
# activation script, a parent-process startup hook, or a corporate
# endpoint-management agent that injects per-process env). When that
# happens every git clone fails with the libcurl error above and
# the operator chases ghosts.
#
# What the helpers below do
# -------------------------
# ``_scrubbed_proxy_env_for_git`` is a context manager that, FOR THE
# DURATION of the block:
#
#   1. Scans ``os.environ`` for known proxy-URL vars.
#   2. Validates each one via ``_validate_proxy_value``.
#   3. Temporarily ``del``-s any that fail validation (saving the
#      original value so we restore it on block exit).
#   4. Logs each scrub at WARNING level with the var name + a
#      truncated value + a human-readable reason. The original
#      value is restored in the ``finally`` block, so we never
#      permanently affect litellm / cognee / other concurrent
#      consumers of ``os.environ`` — and the operator can still
#      see and fix the root cause in their shell config.
#
# We deliberately leave ``NO_PROXY`` alone: it's a comma list of
# host patterns, not a URL, and libcurl never produces ``CURLE_BAD_PORT``
# from it. Touching it could mask legitimate proxy bypass rules.
#
# Thread safety
# -------------
# CodeGraph runs uvicorn with ``workers=1`` (see ``main.py``) and the
# entire SDK section in ``ingest_pipeline.run_job`` runs inside
# ``CODEGRAPH_LOCK``, so two clones can never overlap. The brief
# ``os.environ`` mutation here is therefore safe. If we ever lift
# either constraint we'd need to switch to per-subprocess env
# injection (e.g. ``Repo.clone_from(..., env=...)``) instead.

# Case-insensitive match for the *URL-valued* proxy env vars. We
# intentionally exclude NO_PROXY (comma list, not a URL) and any
# library-specific knockoffs like ``GIT_PROXY_COMMAND`` (not a URL,
# and CodeGraph doesn't use it).
_PROXY_VAR_PATTERN = re.compile(r"^(?:HTTPS?|ALL)_PROXY$", re.IGNORECASE)

# Schemes libcurl accepts for a proxy. ``socks*`` are included for
# the (rare) cases where a corporate egress is SOCKS rather than HTTP.
_VALID_PROXY_SCHEMES = {
    "http",
    "https",
    "socks4",
    "socks4a",
    "socks5",
    "socks5h",
}


def _validate_proxy_value(value: str) -> tuple[bool, str]:
    """Return ``(is_valid, reason)`` for a proxy env value.

    ``reason`` is empty when valid. An empty / whitespace-only value
    is treated as VALID — that's the standard "explicitly disable
    the proxy" idiom and libcurl handles it without issue.
    """
    if not value or not value.strip():
        # Empty string is the canonical "no proxy" override; leave it
        # alone so libcurl sees it and skips proxy resolution.
        return True, ""

    try:
        parsed = urlparse(value)
    except Exception as exc:  # noqa: BLE001
        return False, f"could not parse as URL ({exc.__class__.__name__})"

    if not parsed.scheme:
        return False, "missing URL scheme (expected e.g. 'http://')"
    if parsed.scheme.lower() not in _VALID_PROXY_SCHEMES:
        return False, (
            f"unsupported proxy scheme {parsed.scheme!r}; expected one "
            f"of {sorted(_VALID_PROXY_SCHEMES)}"
        )
    if not parsed.hostname:
        return False, "missing hostname"

    # ``parsed.port`` raises ValueError on non-numeric or out-of-range
    # ports. That's exactly what libcurl complains about, so use the
    # same check.
    try:
        port = parsed.port
    except ValueError as exc:
        return False, f"port is not a valid integer in 1..65535 ({exc})"
    if port is not None and not (1 <= port <= 65535):
        return False, f"port {port} is out of valid range 1..65535"

    return True, ""


def _truncate_value(value: str, limit: int = 80) -> str:
    """Shorten a proxy URL for log lines without leaking embedded creds.

    Most malformed values are short config typos (e.g. literal
    ``http://proxy:port``), but a tenant might also leak ``user:pw@``
    into a proxy URL. Truncating to 80 chars keeps logs readable AND
    severely limits credential exposure if any sneaks in.
    """
    if len(value) <= limit:
        return value
    return value[: limit - 3] + "..."


@contextlib.contextmanager
def _scrubbed_proxy_env_for_git() -> Iterator[None]:
    """Temporarily remove malformed *_PROXY env vars around a git call.

    Restores every removed var on exit, even when the wrapped clone
    raises. Logs each scrub at WARNING (so operators see what was
    wrong) and emits one INFO line at entry with the current proxy
    state so a future failure has a clear trail.
    """
    # Diagnostic snapshot — useful even when nothing needs scrubbing.
    proxy_snapshot = {
        k: _truncate_value(v)
        for k, v in os.environ.items()
        if _PROXY_VAR_PATTERN.match(k) or k.upper() == "NO_PROXY"
    }
    if proxy_snapshot:
        logger.info(
            "[REPO/PROXY] proxy env at clone time: %s", proxy_snapshot
        )
    else:
        logger.info(
            "[REPO/PROXY] proxy env at clone time: (none set)"
        )

    saved: dict[str, str] = {}
    for name in list(os.environ.keys()):
        if not _PROXY_VAR_PATTERN.match(name):
            continue
        value = os.environ[name]
        ok, reason = _validate_proxy_value(value)
        if ok:
            continue
        saved[name] = value
        del os.environ[name]
        logger.warning(
            "[REPO/PROXY] temporarily removing malformed proxy env var "
            "%s=%r for the git subprocess (%s). Git will proceed "
            "WITHOUT a proxy for this clone. Fix or unset this var at "
            "the source (shell startup, venv activate script, "
            "corporate endpoint-management agent, etc.) to make this "
            "warning go away.",
            name,
            _truncate_value(value),
            reason,
        )

    try:
        yield
    finally:
        # Restore unconditionally so litellm / cognee / any code that
        # runs AFTER the clone sees the original (broken) value and we
        # don't accidentally "fix" the env globally in a misleading way.
        for name, value in saved.items():
            os.environ[name] = value


# Files that are basically never source code we want in the graph.
_BUILTIN_EXCLUDES: set[str] = {
    ".git",
    ".github",
    ".idea",
    ".vscode",
    "node_modules",
    "__pycache__",
    "dist",
    "build",
    "out",
    "venv",
    ".venv",
    ".pytest_cache",
    ".mypy_cache",
    ".tox",
    "target",  # Java/Maven
}


@dataclass
class LoadedRepo:
    """Result of :func:`load_repo`."""

    root: Path
    github_url: str | None
    branch: str | None
    cloned: bool  # True if we created the dir and should clean it up
    files_seen: int = 0
    skipped: List[str] = field(default_factory=list)


@dataclass
class FileEntry:
    """One walked source file, ready to hand off to a language adapter."""

    relative_path: str
    extension: str
    source: str


# ── Cloning ────────────────────────────────────────────────────────


def clone_or_open(
    github_url: str | None,
    local_path: str | None,
    branch: str | None,
    github_token: str | None = None,
) -> LoadedRepo:
    """Materialise the repo on disk and hand back a path.

    Exactly one of ``github_url`` / ``local_path`` must be set. The
    router validates that, so by the time we get here it's safe to
    branch unconditionally.

    ``github_token`` is the per-call PAT; when ``None`` we fall back
    to ``settings.github_token``. Anonymous clone is used when both
    are absent — fine for public repos, will 401/404 on private ones.
    The token is **never** written to logs: errors raised from the
    clone replace the auth URL with the plain ``github_url`` first.
    """
    if github_url and local_path:
        raise ValueError(
            "Pass either github_url OR local_path, not both."
        )
    if not github_url and not local_path:
        raise ValueError(
            "One of github_url or local_path is required."
        )

    if local_path:
        root = Path(local_path).resolve()
        if not root.exists() or not root.is_dir():
            raise ValueError(
                f"local_path {local_path!r} does not exist or isn't a "
                f"directory."
            )
        logger.info("[REPO] Using existing local path %s", root)
        return LoadedRepo(
            root=root,
            github_url=None,
            branch=None,
            cloned=False,
        )

    # GitHub clone path.
    if not github_url.lower().startswith("https://"):
        raise ValueError(
            "Only HTTPS GitHub URLs are supported (no ssh://, no git://)."
        )

    clone_root = settings.clone_root or tempfile.gettempdir()
    Path(clone_root).mkdir(parents=True, exist_ok=True)
    # ``pid + uuid4`` guarantees uniqueness across:
    #   1. concurrent ingests in the same process (different uuid),
    #   2. sequential ingests where a prior call's cleanup partially
    #      failed (Windows file-locking on git's pack files often
    #      leaves leftovers behind that ``rmtree(ignore_errors=True)``
    #      can't fully drop),
    #   3. multiple service processes sharing the same clone_root.
    # The pid is kept for human readability when inspecting temp dirs.
    target = Path(clone_root) / (
        f"codegraph-{os.getpid()}-{uuid.uuid4().hex[:8]}-"
        f"{_safe_name(github_url)}"
    )

    # Per-call token wins; the env-level fallback keeps headless
    # deployments working without changing the request body.
    effective_token = github_token or settings.github_token
    auth_url = _inject_github_token(github_url, effective_token)
    logger.info(
        "[REPO] Cloning %s (branch=%s) auth=%s -> %s",
        github_url,
        branch or "<default>",
        "per-call-token" if github_token else (
            "env-token" if settings.github_token else "anonymous"
        ),
        target,
    )

    try:
        from git import Repo  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "GitPython is not installed in the cognee venv. Run "
            "`pip install GitPython` and restart the service."
        ) from exc

    clone_kwargs = {"depth": 1, "single_branch": True}
    if branch:
        clone_kwargs["branch"] = branch

    try:
        # ``_scrubbed_proxy_env_for_git`` removes malformed *_PROXY
        # env vars (literal "port", trailing colons, scheme-less hosts,
        # …) for ONLY this clone call, then restores them. Without it
        # any one of those values bubbles up as the libcurl error
        # ``URL rejected: Port number was not a decimal number between
        # 0 and 65535`` and the clone fails before reaching GitHub.
        # See the module-level docstring on _scrubbed_proxy_env_for_git
        # for the full background.
        with _scrubbed_proxy_env_for_git():
            Repo.clone_from(auth_url, str(target), **clone_kwargs)
    except Exception as exc:  # noqa: BLE001
        # Bury the token in errors so we don't accidentally log it.
        safe_msg = str(exc).replace(auth_url, github_url)
        # GitHub returns a very specific stderr for auth failures —
        # detect it and prepend an actionable hint so the operator
        # doesn't have to parse Git's wording. We do this AFTER the
        # token scrub so the hint is the only thing that leaks
        # context about credentials.
        if _looks_like_auth_failure(safe_msg):
            hint = (
                "Authentication failed. If this is a private repo, "
                "paste a GitHub PAT into the `github_token` field "
                "on the ingest request (or the 'GitHub PAT' input in "
                "test-code.html). If the PAT is set but still failing, "
                "check ALL of the following: "
                "(1) the PAT has `repo` scope (classic) or "
                "`Contents: read` (fine-grained) on this repository "
                "and isn't expired; "
                "(2) if the repo lives in an SSO-enforced "
                "organisation (Accenture, most enterprise GitHubs), "
                "open the PAT settings page on github.com and click "
                "'Configure SSO' -> 'Authorize' for that org -- a "
                "non-SSO-authorised PAT is rejected with the exact "
                "same 'Invalid username or token' message even when "
                "the token itself is valid; "
                "(3) restart the Cognee-CodeGraph service if you "
                "just updated the code -- the running process keeps "
                "the old URL-injection logic until it's restarted."
            )
            raise RuntimeError(
                f"git clone failed for {github_url}: {hint} "
                f"-- git stderr: {safe_msg}"
            ) from None
        raise RuntimeError(
            f"git clone failed for {github_url}: {safe_msg}"
        ) from None

    return LoadedRepo(
        root=target.resolve(),
        github_url=github_url,
        branch=branch,
        cloned=True,
    )


def cleanup_clone(repo: LoadedRepo) -> None:
    """Remove the clone directory if we created it. Local paths stay put.

    On Windows, git creates read-only files inside ``.git/objects/pack``
    that defeat plain ``shutil.rmtree``. The ``_on_rmtree_error`` hook
    chmods the offender writable and retries the failed op, which is
    enough for every git-clone leftover I've seen in the wild.
    """
    if not repo.cloned:
        return
    try:
        shutil.rmtree(repo.root, onerror=_on_rmtree_error)
        logger.info("[REPO] Cleaned up clone at %s", repo.root)
    except Exception as exc:  # noqa: BLE001
        # Non-fatal — the next ingest gets a unique target dir anyway,
        # so leaked temp space is the worst outcome. Log for the
        # operator who might want to clean it up by hand.
        logger.warning("[REPO] cleanup failed for %s: %s", repo.root, exc)


def _on_rmtree_error(func, path, exc_info) -> None:
    """``shutil.rmtree`` callback that retries after chmod +w.

    Git stores pack files with the read-only bit set; on Windows that
    causes ``os.unlink`` / ``os.rmdir`` to raise ``PermissionError``.
    Toggling the writable bit and retrying is the canonical fix.
    """
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception:  # noqa: BLE001
        # If even the chmod-retry fails the outer try will swallow it.
        raise


# ── Walking ────────────────────────────────────────────────────────


def walk_source_files(
    repo: LoadedRepo,
    languages: List[str],
    paths: List[str] | None,
    excludes: List[str] | None,
) -> Iterator[FileEntry]:
    """Yield ``FileEntry`` for every source file inside the allow-list.

    Mutates ``repo.files_seen`` / ``repo.skipped`` so the caller can
    surface them in the job report.

    Iteration order is deterministic (sorted by relative path) — gives
    repeatable test runs and a stable order in the symbol table when
    two definitions collide by name.
    """
    exclude_set = set(_BUILTIN_EXCLUDES)
    if excludes:
        exclude_set.update(_normalise_excludes(excludes))
    languages_set = {lang.lower() for lang in languages}
    prefix_filter = _build_prefix_filter(paths) if paths else None

    max_files = settings.max_files
    max_bytes = settings.max_file_bytes

    yielded = 0
    for path in _walk_paths(repo.root, exclude_set):
        rel = path.relative_to(repo.root).as_posix()

        # Path prefix filter: keep only files under the supplied dirs.
        if prefix_filter and not _matches_any_prefix(rel, prefix_filter):
            continue

        ext = path.suffix.lstrip(".").lower()
        if ext not in languages_set:
            continue

        repo.files_seen += 1

        try:
            size = path.stat().st_size
        except OSError as exc:
            logger.debug("[WALK] stat failed for %s: %s", rel, exc)
            repo.skipped.append(f"{rel} (stat failed)")
            continue

        if size > max_bytes:
            repo.skipped.append(f"{rel} (>{max_bytes} bytes)")
            continue

        try:
            source = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            logger.debug("[WALK] read failed for %s: %s", rel, exc)
            repo.skipped.append(f"{rel} (read failed)")
            continue

        yielded += 1
        if yielded > max_files:
            repo.skipped.append(f"<truncated at {max_files} files>")
            return

        yield FileEntry(relative_path=rel, extension=ext, source=source)


# ── Helpers ────────────────────────────────────────────────────────


def _walk_paths(root: Path, excludes: set[str]) -> Iterator[Path]:
    """Yield every file under ``root`` excluding directories in ``excludes``.

    We use ``os.walk`` (not ``Path.rglob``) so we can prune excluded
    directories *before* descending into them — avoids the noticeable
    delay on a checkout that contains a deep ``node_modules`` tree.
    """
    for dirpath, dirnames, filenames in os.walk(root):
        # Mutate dirnames in place to prune the walk.
        dirnames[:] = [d for d in dirnames if d not in excludes]
        for name in filenames:
            yield Path(dirpath) / name


def _build_prefix_filter(paths: List[str]) -> List[str]:
    """Normalise user-supplied path prefixes for relative-path matching."""
    out: List[str] = []
    for raw in paths:
        cleaned = raw.replace("\\", "/").strip().strip("/")
        if cleaned:
            out.append(cleaned)
    return out


def _matches_any_prefix(rel_path: str, prefixes: List[str]) -> bool:
    rel = rel_path.replace("\\", "/")
    for p in prefixes:
        if rel == p or rel.startswith(p + "/"):
            return True
    return False


def _normalise_excludes(items: List[str]) -> List[str]:
    return [
        item.strip().strip("/").split("/")[-1]
        for item in items
        if item and item.strip()
    ]


def _safe_name(github_url: str) -> str:
    """Turn a GitHub URL into a filesystem-safe directory suffix."""
    return (
        github_url.rstrip("/")
        .split("github.com/")[-1]
        .replace("/", "-")
        .replace(":", "-")
        .replace(".git", "")
    )[:120]


def _inject_github_token(url: str, token: str | None) -> str:
    """Stamp a PAT into the URL so the clone can fetch a private repo.

    Uses the ``x-access-token`` placeholder username form — i.e.
    ``https://x-access-token:<TOKEN>@github.com/...`` — which is the
    only PAT URL format GitHub guarantees to accept across **all**
    PAT flavours:

    * classic PATs,
    * fine-grained PATs,
    * GitHub App installation tokens.

    The bare ``https://<TOKEN>@github.com/...`` form (no username)
    works for *some* classic PATs but is silently rejected with
    ``Invalid username or token`` against fine-grained PATs and most
    enterprise / SSO-enforced organisations. The placeholder username
    fixes that without changing anything for callers that already
    happen to work.
    """
    if not token:
        return url
    if "@github.com" in url:
        # Already authenticated — don't double-stamp.
        return url
    return url.replace("https://", f"https://x-access-token:{token}@", 1)


# Patterns GitHub returns from a failed clone with no / bad creds. We
# match conservatively (substring, case-insensitive) so a future
# wording change degrades to "no hint" rather than a wrong hint.
_AUTH_FAILURE_HINTS = (
    "authentication failed",
    "invalid username or token",
    "could not read username",
    "password authentication is not supported",
    "remote: not found",  # 404 from a private repo accessed anonymously
)


def _looks_like_auth_failure(stderr: str) -> bool:
    needle = stderr.lower()
    return any(hint in needle for hint in _AUTH_FAILURE_HINTS)
