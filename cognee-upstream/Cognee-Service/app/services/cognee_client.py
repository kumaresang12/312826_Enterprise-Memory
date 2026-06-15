"""HTTP forwarder to an upstream Cognee server (``cognee --serve``).

Mirrors the LiteLLM-proxy pattern: this wrapper service exposes a
**stable internal contract** (``/api/v1/add``, ``/cognify``,
``/search``) and forwards each call over HTTP to an upstream Cognee
process that runs the SDK in its own venv / process / container.

Why HTTP and not the SDK?

- Supply-chain isolation. The ``cognee`` Python package pulls in
  ~50+ transitive deps (lancedb, kuzu, sqlalchemy, model loaders, …).
  None of them live inside this service's process.
- Process / memory isolation. Vector store + graph engine crashes in
  upstream Cognee do not take down this wrapper.
- Version independence. Upstream Cognee can be upgraded on its own
  cadence; we only re-test the few endpoint shapes we forward.

The wrapper deliberately keeps the same public method names
(``add_files``, ``cognify``, ``search``) so the routers don't have to
change when we toggle between SDK and proxy mode.
"""

from __future__ import annotations

import asyncio
import logging
import random
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


# Transient HTTP status codes that warrant a retry. Strictly the
# "infrastructure between us and the real workload misbehaved" set —
# NOT a generic "any 5xx retries" because 500 may be a real bug and
# 429 means the upstream is asking us to back off (retrying would
# amplify the problem).
#
# 408 Request Timeout    — proxies in front of cognee can emit this.
# 502 Bad Gateway        — cognee not reachable from its own front-end.
# 503 Service Unavailable — cognee is restarting / degraded.
# 504 Gateway Timeout    — upstream took too long to respond.
_RETRY_STATUS_CODES = frozenset({408, 502, 503, 504})

# Transport-level httpx exceptions worth retrying. ``ConnectError``
# and ``ReadTimeout`` cover the vast majority of real-world transient
# failures (cognee restarting, TCP RST, slow embedding call).
# ``RemoteProtocolError`` covers "connection closed mid-response"
# which httpx surfaces separately from ``ReadError``.
_RETRYABLE_EXCEPTIONS: tuple[type[BaseException], ...] = (
    httpx.ConnectError,
    httpx.ConnectTimeout,
    httpx.ReadTimeout,
    httpx.ReadError,
    httpx.RemoteProtocolError,
)


def _backoff_delay(attempt: int, base_s: float, max_s: float) -> float:
    """Compute an exponential-backoff delay (seconds) with ±50% jitter.

    ``attempt`` is 0-indexed (the first retry is attempt 0 → delay
    ≈ base_s). Jitter prevents the classic "thundering herd" where
    many concurrent retries fire at the same instant after a brief
    upstream outage and re-overwhelm it the moment it recovers.

    Capping at ``max_s`` keeps a misconfigured ``attempts=10`` from
    producing pathological multi-minute waits.
    """
    raw = base_s * (2 ** max(0, attempt))
    capped = min(raw, max_s)
    # Jitter: scale by a random value in [0.5, 1.5] — that is,
    # base*2^attempt ±50%.
    return capped * (0.5 + random.random())


@dataclass
class ChunkDTO:
    """Normalised search chunk surfaced to routers."""

    text: str
    score: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


class _UnauthenticatedError(Exception):
    """Internal marker: login returned 400/401/404 — caller should register."""

    def __init__(self, status: int, body: str) -> None:
        super().__init__(f"HTTP {status}: {body[:200]}")
        self.status = status
        self.body = body


class CogneeClient:
    """Thin HTTP forwarder pointed at an upstream Cognee server.

    Endpoint paths are read from settings so they can be adjusted to
    whichever Cognee build is deployed without code changes.
    """

    def __init__(self) -> None:
        if not settings.upstream_url:
            raise RuntimeError(
                "COGNEE_UPSTREAM_URL is not set. Point it at a running "
                "Cognee server (e.g. http://localhost:8091)."
            )
        self._base_url = settings.upstream_url.rstrip("/")
        self._timeout = httpx.Timeout(settings.upstream_timeout)
        self._headers: dict[str, str] = {}
        # Legacy static-token mode (left for backward-compat / non-ACL
        # deployments). The JWT we acquire below stacks on top of this.
        if settings.upstream_token:
            self._headers["Authorization"] = f"Bearer {settings.upstream_token}"

        # ── Cached JWT for the single service-account user ─────────────
        # Cognee 1.1 forces auth on whenever ENABLE_BACKEND_ACCESS_CONTROL
        # is true — which is the only mode that gives us strict
        # per-dataset query scoping. We obtain a JWT lazily on first
        # call and cache it for the process lifetime. On any 401 from
        # upstream we drop the token and retry once (handles
        # JWT_LIFETIME_SECONDS expiry without a long-poll refresh job).
        self._jwt: str | None = None
        self._jwt_lock = asyncio.Lock()

        # ── Singleton HTTP client with connection pool ─────────────────
        # One long-lived ``httpx.AsyncClient`` is reused across every
        # forwarded request from this worker. The TCP + TLS handshake is
        # paid once and amortised; without this the previous design ate
        # a full handshake on every /add /cognify /search call.
        #
        # The Authorization header is NOT baked onto the client because
        # the JWT can rotate (after a 401). Instead each outbound call
        # passes ``headers=self._auth_headers()`` which reads the
        # current cached token under the GIL — atomic in async Python.
        #
        # httpx is lazy about loop binding (no event loop is required
        # to instantiate), so creating this in ``__init__`` is safe
        # whether we're inside or outside an async context.
        self._http = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=self._timeout,
            limits=httpx.Limits(
                max_connections=settings.upstream_max_connections,
                max_keepalive_connections=settings.upstream_max_keepalive_connections,
            ),
        )

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def aclose(self) -> None:
        """Release the underlying HTTP connection pool.

        Call once on process shutdown (FastAPI ``on_event("shutdown")``).
        After this returns the client is no longer usable; further
        forwarded calls will raise.
        """
        await self._http.aclose()

    def _auth_headers(self) -> dict[str, str]:
        """Build per-request headers, stacking the JWT on top of any
        legacy static token.

        Reading ``self._jwt`` here is safe even under concurrent
        refreshes — assignment of a Python string reference is atomic
        in CPython, and the ``_jwt_lock`` only guards the *write* path
        in :meth:`_ensure_jwt` and :meth:`_run`.
        """
        headers = dict(self._headers)
        if self._jwt:
            headers["Authorization"] = f"Bearer {self._jwt}"
        return headers

    # ------------------------------------------------------------------
    # Authentication (fastapi-users JWT against upstream)
    # ------------------------------------------------------------------

    async def _ensure_jwt(self) -> str:
        """Return a usable JWT, acquiring one if needed.

        On first call:
          1. Try ``POST /api/v1/auth/login`` with the configured email +
             password (form-encoded — fastapi-users uses
             ``OAuth2PasswordRequestForm``, not JSON).
          2. If login fails with ``401`` or ``400`` (user doesn't exist
             yet on a freshly-wiped Cognee), call
             ``POST /api/v1/auth/register`` then retry login.

        The double-checked lock prevents multiple concurrent requests
        from racing to log in on cold start.
        """
        if self._jwt:
            return self._jwt
        async with self._jwt_lock:
            if self._jwt:
                return self._jwt

            try:
                self._jwt = await self._login()
                logger.info(
                    "[AUTH] Obtained Cognee JWT as %s",
                    settings.upstream_auth_email,
                )
            except _UnauthenticatedError as exc:
                logger.info(
                    "[AUTH] Login failed (%s) — registering service "
                    "account %s and retrying",
                    exc.status,
                    settings.upstream_auth_email,
                )
                await self._register_service_user()
                self._jwt = await self._login()
                logger.info(
                    "[AUTH] Registered + logged in as %s",
                    settings.upstream_auth_email,
                )

            return self._jwt

    async def _login(self) -> str:
        """POST credentials to fastapi-users login; return access_token."""
        # fastapi-users login uses OAuth2PasswordRequestForm — content
        # type must be application/x-www-form-urlencoded with the
        # username field carrying the email. We deliberately do NOT
        # include the existing JWT (if any) here because this call IS
        # the credential exchange.
        data = {
            "username": settings.upstream_auth_email,
            "password": settings.upstream_auth_password,
        }
        resp = await self._http.post(settings.upstream_auth_login_path, data=data)

        if resp.status_code == 200:
            payload = resp.json()
            token = payload.get("access_token")
            if not token:
                raise RuntimeError(
                    f"login succeeded but no access_token in response: {payload!r}"
                )
            return str(token)

        # 400 / 401 are the "user doesn't exist or credentials wrong"
        # cases — caller retries with a register step. We log the exact
        # response body so operators can see whether it's
        # LOGIN_BAD_CREDENTIALS, LOGIN_USER_NOT_VERIFIED, or something else.
        if resp.status_code in (400, 401, 404):
            logger.warning(
                "[AUTH] Login HTTP %s for %s: %s",
                resp.status_code,
                settings.upstream_auth_email,
                resp.text[:300],
            )
            raise _UnauthenticatedError(resp.status_code, resp.text)

        raise RuntimeError(
            f"login HTTP {resp.status_code}: {resp.text[:240]}"
        )

    async def _register_service_user(self) -> None:
        """POST to fastapi-users register; idempotent (400=exists is OK)."""
        body = {
            "email": settings.upstream_auth_email,
            "password": settings.upstream_auth_password,
        }
        resp = await self._http.post(
            settings.upstream_auth_register_path, json=body
        )

        if resp.status_code in (200, 201):
            return
        # fastapi-users returns 400 with detail "REGISTER_USER_ALREADY_EXISTS"
        # if the email is already on file — that's fine, login will succeed.
        # But 400 can ALSO mean REGISTER_INVALID_PASSWORD or invalid email
        # format; log the body so the operator can distinguish.
        if resp.status_code == 400:
            logger.info(
                "[AUTH] Register HTTP 400 for %s: %s",
                settings.upstream_auth_email,
                resp.text[:300],
            )
            # Only treat as idempotent-OK if the upstream actually says
            # "user already exists". Other 400s (invalid password,
            # malformed email) should propagate.
            text_lower = resp.text.lower()
            if (
                "already_exists" in text_lower
                or "already exists" in text_lower
                or "user_already" in text_lower
            ):
                return
            # Genuine validation failure — raise so the caller doesn't
            # silently retry login (which will also fail).
            raise RuntimeError(
                f"register rejected by upstream "
                f"({resp.status_code}): {resp.text[:240]}"
            )

        raise RuntimeError(
            f"register HTTP {resp.status_code}: {resp.text[:240]}"
        )

    async def _run(
        self,
        fn: Callable[[], Awaitable[httpx.Response]],
    ) -> httpx.Response:
        """Run an upstream request with transient-error retries + 401 refresh.

        Two layered concerns, on purpose:

        1. **Transport reliability** (this method, outer loop).
           Retries failures that are likely transient — TCP/connection
           errors and the small set of HTTP status codes that mean
           "infrastructure between us and the workload is unhealthy"
           (408 / 502 / 503 / 504). Uses exponential backoff with
           jitter, bounded by ``upstream_retry_attempts``.

        2. **Credential refresh** (``_run_once``, inner).
           A 401 means the JWT we hold is no longer accepted; that's
           an auth concern, not a transport one. Inner handles it by
           dropping the cached token and trying exactly once with a
           freshly-acquired JWT. The outer loop never retries on 401
           — that would loop forever if the credentials were genuinely
           bad.

        We never retry on 4xx (other than 408), 429, or 500. Those
        are either client mistakes (4xx) or "upstream is overloaded;
        backing off via the caller" (429) or potentially-real bugs
        (500). Retrying them either won't help or makes things worse.

        All our forwarded operations (``add``, ``cognify``, ``search``,
        ``list_datasets``) are documented to be idempotent on cognee's
        side, so retrying mutations is safe for our specific API
        surface. If you add a non-idempotent endpoint later, gate its
        callsite away from this method.
        """
        attempts = max(1, settings.upstream_retry_attempts)
        base_s = settings.upstream_retry_backoff_base_ms / 1000.0
        max_s = settings.upstream_retry_max_backoff_ms / 1000.0

        for attempt in range(attempts):
            try:
                resp = await self._run_once(fn)
            except _RETRYABLE_EXCEPTIONS as exc:
                if attempt + 1 >= attempts:
                    logger.error(
                        "[RETRY] giving up after %d attempt(s); last "
                        "transport error: %s — %s",
                        attempts,
                        exc.__class__.__name__,
                        str(exc)[:200],
                    )
                    raise
                delay = _backoff_delay(attempt, base_s, max_s)
                logger.warning(
                    "[RETRY] attempt %d/%d transport error (%s) — "
                    "retrying in %.0fms",
                    attempt + 1,
                    attempts,
                    exc.__class__.__name__,
                    delay * 1000,
                )
                await asyncio.sleep(delay)
                continue

            if resp.status_code in _RETRY_STATUS_CODES and attempt + 1 < attempts:
                delay = _backoff_delay(attempt, base_s, max_s)
                logger.warning(
                    "[RETRY] attempt %d/%d upstream HTTP %d — "
                    "retrying in %.0fms",
                    attempt + 1,
                    attempts,
                    resp.status_code,
                    delay * 1000,
                )
                await asyncio.sleep(delay)
                continue

            # Either success (2xx/3xx), a non-retryable error
            # (4xx/429/500), OR an exhausted-retry transient (5xx on
            # the last attempt). Return as-is — caller decides.
            if resp.status_code in _RETRY_STATUS_CODES:
                logger.error(
                    "[RETRY] giving up after %d attempt(s); last "
                    "upstream HTTP %d body=%s",
                    attempts,
                    resp.status_code,
                    resp.text[:240],
                )
            return resp

        # Defensive — the loop above should always either ``return`` or
        # ``raise`` on its final iteration. If somehow we exit cleanly,
        # surface a clear error rather than silently returning None.
        raise RuntimeError("retry loop exhausted without returning a response")

    async def _run_once(
        self,
        fn: Callable[[], Awaitable[httpx.Response]],
    ) -> httpx.Response:
        """Single transport attempt; handles 401 → JWT refresh + one retry.

        On a 401 we drop the cached JWT and reacquire one, then call
        ``fn`` again exactly once. This is intentionally NOT part of
        the outer retry loop:

        * A 401 means "your credentials are stale", not "the network
          flapped". Mixing them would cause us to backoff-and-retry on
          a permanent credential failure, which wastes time and noise.
        * If the JWT-refreshed retry still gets a 401, that's a
          permanent auth problem — return it so the operator sees
          the real failure rather than burning the retry budget.
        """
        await self._ensure_jwt()
        resp = await fn()
        if resp.status_code != 401:
            return resp

        logger.info(
            "[AUTH] Upstream returned 401 — refreshing JWT and retrying once"
        )
        async with self._jwt_lock:
            self._jwt = None
        await self._ensure_jwt()
        return await fn()

    # ------------------------------------------------------------------
    # Ingestion
    # ------------------------------------------------------------------

    async def add_files(
        self, dataset: str, files: list[tuple[str, bytes]]
    ) -> dict[str, Any]:
        """Forward a multipart upload to the upstream ``/add`` endpoint."""
        if not files:
            return {"dataset": dataset, "files_ingested": 0}

        # NB: httpx requires multipart payloads to be re-built per call
        # (the underlying readers are consumed during a request). We
        # therefore put the build inside the closure so the 401-retry
        # path gets a fresh copy.
        def _build_multipart() -> list[tuple[str, tuple[str, bytes, str]]]:
            return [
                (
                    settings.upstream_add_file_field,
                    (
                        fname or "unnamed",
                        content,
                        "application/octet-stream",
                    ),
                )
                for (fname, content) in files
            ]

        form_fields = {settings.upstream_add_dataset_param: dataset}

        logger.info(
            "[FORWARD/add] dataset=%s files=%d upstream=%s%s",
            dataset,
            len(files),
            self._base_url,
            settings.upstream_add_path,
        )

        async def _do_post() -> httpx.Response:
            return await self._http.post(
                settings.upstream_add_path,
                data=form_fields,
                files=_build_multipart(),
                headers=self._auth_headers(),
            )

        resp = await self._run(_do_post)
        resp.raise_for_status()
        payload = _safe_json(resp)

        return {
            "dataset": dataset,
            "files_ingested": len(files),
            "detail": payload,
        }

    # ------------------------------------------------------------------
    # Cognify
    # ------------------------------------------------------------------

    async def cognify(self, dataset: str) -> dict[str, Any]:
        """Forward to the upstream ``/cognify`` endpoint."""
        body = {settings.upstream_dataset_field: [dataset]}
        logger.info(
            "[FORWARD/cognify] dataset=%s upstream=%s%s",
            dataset,
            self._base_url,
            settings.upstream_cognify_path,
        )

        async def _do_post() -> httpx.Response:
            return await self._http.post(
                settings.upstream_cognify_path,
                json=body,
                headers=self._auth_headers(),
            )

        resp = await self._run(_do_post)
        resp.raise_for_status()
        payload = _safe_json(resp)
        return {"dataset": dataset, "status": "ok", "detail": payload}

    # ------------------------------------------------------------------
    # Datasets (diagnostic — list-only)
    # ------------------------------------------------------------------

    async def list_datasets(self) -> list[dict[str, Any]]:
        """Forward to upstream ``GET /datasets`` and return the raw list.

        Used by IH (and by extension the test-chat / canvas) as a
        diagnostic surface: "what does Cognee actually know about right
        now?". Crucial for ruling out the classic failure mode where a
        single dataset accidentally contains multiple unrelated docs
        because the uploader reused the dataset name.

        Returns whatever Cognee returns (list of objects with at least
        ``id`` and ``name``); upstream-shape changes don't need a proxy
        code change because we don't reshape.
        """
        logger.info(
            "[FORWARD/datasets] upstream=%s%s",
            self._base_url,
            settings.upstream_datasets_path,
        )

        async def _do_get() -> httpx.Response:
            return await self._http.get(
                settings.upstream_datasets_path,
                headers=self._auth_headers(),
            )

        resp = await self._run(_do_get)
        resp.raise_for_status()
        payload = _safe_json(resp)
        # ``_safe_json`` wraps bare lists as ``{"value": [...]}`` for
        # consistent downstream handling; unwrap here.
        if (
            isinstance(payload, dict)
            and "value" in payload
            and isinstance(payload["value"], list)
        ):
            return payload["value"]
        if isinstance(payload, list):
            return payload
        logger.warning(
            "[FORWARD/datasets] Unexpected upstream payload shape: %s",
            str(payload)[:200],
        )
        return []

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    async def search(
        self,
        dataset: str,
        query: str,
        query_type: str = "GRAPH_COMPLETION",
        top_k: int = 10,
    ) -> list[ChunkDTO]:
        """Forward to the upstream ``/search`` endpoint and normalise."""
        body = {
            "query": query,
            "search_type": query_type,
            settings.upstream_dataset_field: [dataset],
            "top_k": top_k,
        }
        logger.info(
            "[FORWARD/search] dataset=%s query=%r query_type=%s top_k=%d upstream=%s%s",
            dataset,
            query[:120],
            query_type,
            top_k,
            self._base_url,
            settings.upstream_search_path,
        )

        async def _do_post() -> httpx.Response:
            return await self._http.post(
                settings.upstream_search_path,
                json=body,
                headers=self._auth_headers(),
            )

        resp = await self._run(_do_post)
        # Surface upstream's reason on routing / permission errors so the
        # operator does not have to dig into the cognee server logs. The
        # most common 404 is ``DatasetNotFoundError`` raised by
        # ``get_authorized_existing_datasets`` — the dataset name we sent
        # is either misspelled, owned by a different user, or in a
        # different tenant scope.
        if resp.status_code >= 400:
            logger.error(
                "[FORWARD/search] upstream HTTP %s for dataset=%s body=%s",
                resp.status_code,
                dataset,
                resp.text[:600],
            )
        resp.raise_for_status()
        payload = _safe_json(resp)

        chunks = _coerce_chunks(payload)
        logger.info(
            "[FORWARD/search] dataset=%s returned %d chunk(s)", dataset, len(chunks)
        )
        # When we extract nothing, surface the raw upstream payload (capped) so
        # operators can diagnose Cognee response-shape changes without
        # re-running with the debug client.
        if not chunks:
            try:
                import json as _json  # local import keeps hot path free
                _preview = _json.dumps(payload)[:600]
            except Exception:  # noqa: BLE001
                _preview = str(payload)[:600]
            logger.warning(
                "[FORWARD/search] dataset=%s extracted 0 chunks — raw upstream payload preview=%s",
                dataset,
                _preview,
            )
        return chunks

    # ------------------------------------------------------------------
    # Graph visualisation
    # ------------------------------------------------------------------

    async def get_graph_html(self, dataset: str) -> tuple[str, str]:
        """Fetch an interactive HTML visualisation of a dataset's graph.

        Cognee's upstream ``/api/v1/visualize`` endpoint returns a
        self-contained HTML page (d3-based) rendered server-side from
        the dataset's knowledge-graph nodes + edges. Two awkward
        upstream constraints we hide here:

        * It requires the dataset **UUID**, not the name. Everything
          else in our API surface is name-keyed, so we resolve the
          UUID by listing datasets and matching on ``name`` — that
          name→UUID translation never leaks above this layer.
        * On any error it returns a JSON envelope (``{"error": "..."}``)
          with status 409 instead of the natural 4xx/5xx. We surface
          those as :class:`RuntimeError` so the router can map them to
          a clean HTTP response.

        Returns:
            (html_bytes_decoded, content_type) — the raw HTML body the
            iframe will render, plus the upstream's content-type so we
            can pass-through any charset declaration verbatim.

        Raises:
            LookupError: if no dataset with that name exists upstream.
            RuntimeError: for any other upstream failure (transport,
                permission, JSON-error envelope, etc.).
        """
        datasets = await self.list_datasets()
        dataset_id: str | None = None
        for d in datasets:
            if not isinstance(d, dict):
                continue
            if d.get("name") == dataset:
                # Cognee stores the UUID under ``id``; cast to str
                # so the URL builder doesn't choke on UUID objects.
                _id = d.get("id")
                if _id:
                    dataset_id = str(_id)
                    break

        if not dataset_id:
            available = [
                str(d.get("name"))
                for d in datasets
                if isinstance(d, dict) and d.get("name")
            ]
            raise LookupError(
                f"Dataset {dataset!r} not found upstream. "
                f"Available: {available[:10]}"
            )

        logger.info(
            "[FORWARD/graph] dataset=%s (id=%s) upstream=%s%s",
            dataset,
            dataset_id,
            self._base_url,
            settings.upstream_visualize_path,
        )

        async def _do_get() -> httpx.Response:
            return await self._http.get(
                settings.upstream_visualize_path,
                params={"dataset_id": dataset_id},
                headers=self._auth_headers(),
            )

        resp = await self._run(_do_get)

        # Cognee's visualize endpoint uses a 409 envelope for ANY error
        # (auth, missing graph, render failure). We don't want to
        # blindly forward that body — it would render as raw JSON in
        # the iframe and be confusing. Translate to a real error.
        ctype = resp.headers.get("content-type", "") or ""
        if resp.status_code == 409 and "application/json" in ctype:
            try:
                err = resp.json()
            except ValueError:
                err = {"error": resp.text[:240]}
            raise RuntimeError(
                f"Upstream visualize returned 409 for dataset={dataset}: {err}"
            )

        if resp.status_code >= 400:
            raise RuntimeError(
                f"Upstream visualize HTTP {resp.status_code} for "
                f"dataset={dataset}: {resp.text[:240]}"
            )

        # Empty / non-HTML response is almost certainly an upstream
        # render failure (e.g. the dataset has been added but not
        # cognified yet, so the graph is empty). Bail with a clear
        # message rather than silently returning an empty page.
        body = resp.text
        if not body.strip():
            raise RuntimeError(
                f"Upstream returned an empty visualisation for "
                f"dataset={dataset}. Has it been cognified yet?"
            )

        # Fall back to text/html if upstream omitted the header. The
        # iframe needs SOMETHING here to render correctly.
        if "text/html" not in ctype:
            ctype = "text/html; charset=utf-8"

        return body, ctype


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _safe_json(resp: httpx.Response) -> dict[str, Any]:
    """Return the JSON body if parseable, else stash the raw text."""
    ctype = resp.headers.get("content-type") or ""
    if "application/json" not in ctype:
        return {"raw": resp.text}
    try:
        data = resp.json()
    except ValueError:
        return {"raw": resp.text}
    if isinstance(data, dict):
        return data
    return {"value": data}


def _coerce_chunks(payload: Any) -> list[ChunkDTO]:
    """Best-effort map from an upstream Cognee search response to chunks.

    Cognee's ``/api/v1/search`` returns very different shapes depending on
    ``search_type``:

    - ``CHUNKS``        → ``[{"text": "...", "score": ..., ...}, ...]``
    - ``GRAPH_COMPLETION`` (and other ``*_COMPLETION`` variants)
                        → ``["The RFP outlines ..."]``  (bare list of
                          completion strings — usually exactly one)
    - Older builds      → ``{"result": "..."}`` or ``{"chunks": [...]}``

    On top of that, our ``_safe_json`` helper wraps any non-dict body as
    ``{"value": <decoded>}`` so the rest of the code can always treat
    the payload as a dict. That means by the time we get here, a bare
    list ``[...]`` looks like ``{"value": [...]}``. We unwrap that here.

    Unknown shapes return an empty list — the caller logs a preview of
    the raw payload so deployments can iterate on shape support.
    """
    out: list[ChunkDTO] = []
    if payload is None:
        return out

    # 1) Unwrap the ``_safe_json`` non-dict wrapper. After this, a bare
    # upstream list reaches the list-handling branch below as expected.
    if isinstance(payload, dict) and set(payload.keys()) == {"value"}:
        payload = payload["value"]

    # 2) Single completion string shapes (older / edge-case responses).
    if isinstance(payload, str):
        text = payload.strip()
        if text:
            out.append(ChunkDTO(text=text, metadata={"shape": "str"}))
        return out

    if isinstance(payload, dict) and isinstance(payload.get("result"), str):
        text = payload["result"].strip()
        if text:
            out.append(ChunkDTO(text=text, metadata={"shape": "dict.result"}))
        return out

    if isinstance(payload, dict) and isinstance(payload.get("answer"), str):
        text = payload["answer"].strip()
        if text:
            out.append(ChunkDTO(text=text, metadata={"shape": "dict.answer"}))
        return out

    # 3) Locate the list-of-items, supporting the various keys Cognee
    # has used across versions plus bare lists (GRAPH_COMPLETION).
    items: list[Any] = []
    if isinstance(payload, dict):
        for key in ("chunks", "results", "data", "items", "value"):
            value = payload.get(key)
            if isinstance(value, list):
                items = value
                break
    elif isinstance(payload, list):
        items = payload

    if not items:
        return out

    # 4) Normalise each item. Cognee returns three shapes here depending
    # on ``search_type`` and version:
    #
    #   a. Plain strings           (older GRAPH_COMPLETION builds):
    #        ["The RFP outlines ..."]
    #   b. Chunk dicts             (CHUNKS / RAG_COMPLETION):
    #        [{"text": "...", "score": 0.83, ...}]
    #   c. Per-dataset envelope    (Cognee 1.1 GRAPH_COMPLETION):
    #        [{"dataset_id": "...", "dataset_name": "...",
    #          "search_result": ["The RFP outlines ..."]}]
    #
    # Shape (c) is what the current upstream returns and what was
    # silently producing "0 chunks" — we flatten the ``search_result``
    # list into one ChunkDTO per completion string, tagging the dataset
    # name in metadata so consumers can attribute the answer.
    for raw in items:
        if isinstance(raw, str):
            text = raw.strip()
            if text:
                out.append(
                    ChunkDTO(text=text, metadata={"shape": "list.str"})
                )
            continue
        if not isinstance(raw, dict):
            continue

        # Shape (c): per-dataset envelope with a ``search_result`` payload.
        # ``search_result`` is usually a list[str] for completion modes
        # but some versions emit a single str — handle both.
        if "search_result" in raw:
            sr = raw.get("search_result")
            ds_meta = {
                "shape": "dataset_envelope",
                "dataset_id": raw.get("dataset_id"),
                "dataset_name": raw.get("dataset_name"),
                "dataset_tenant_id": raw.get("dataset_tenant_id"),
            }
            if isinstance(sr, str):
                sr_iter: list[Any] = [sr]
            elif isinstance(sr, list):
                sr_iter = sr
            else:
                sr_iter = []
            for entry in sr_iter:
                if isinstance(entry, str):
                    entry_text = entry.strip()
                    if entry_text:
                        out.append(
                            ChunkDTO(text=entry_text, metadata=dict(ds_meta))
                        )
                elif isinstance(entry, dict):
                    # Nested chunk-dict inside the envelope (e.g.
                    # CHUNKS mode under access-control). Fall through
                    # to the generic dict handler below.
                    entry_text = (
                        entry.get("text")
                        or entry.get("content")
                        or entry.get("chunk_text")
                        or ""
                    )
                    if isinstance(entry_text, str) and entry_text.strip():
                        md = dict(ds_meta)
                        md.update(
                            {
                                k: v
                                for k, v in entry.items()
                                if k not in {"text", "content", "chunk_text"}
                            }
                        )
                        score_val = (
                            entry.get("score")
                            or entry.get("similarity")
                            or entry.get("similarity_score")
                            or 0.0
                        )
                        try:
                            score = float(score_val)
                        except (TypeError, ValueError):
                            score = 0.0
                        out.append(
                            ChunkDTO(
                                text=entry_text.strip(),
                                score=score,
                                metadata=md,
                            )
                        )
            continue

        text = (
            raw.get("text")
            or raw.get("content")
            or raw.get("chunk_text")
            or raw.get("answer")
            or raw.get("completion")
            or ""
        )
        if not isinstance(text, str) or not text.strip():
            continue
        score_val = (
            raw.get("score")
            or raw.get("similarity")
            or raw.get("similarity_score")
            or 0.0
        )
        try:
            score = float(score_val)
        except (TypeError, ValueError):
            score = 0.0
        metadata = {
            k: v
            for k, v in raw.items()
            if k
            not in {
                "text",
                "content",
                "chunk_text",
                "answer",
                "completion",
                "score",
                "similarity",
                "similarity_score",
            }
        }
        out.append(ChunkDTO(text=text.strip(), score=score, metadata=metadata))
    return out
