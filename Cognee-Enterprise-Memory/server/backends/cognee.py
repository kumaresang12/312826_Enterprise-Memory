"""Cognee adapter — direct HTTP to upstream Cognee server.

Implements :class:`MemoryBackend` against Cognee's
``/api/v1/{add, cognify, improve, datasets, visualize}`` HTTP API.
No SDK is used — pure httpx.
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import time
from typing import Any, Iterable

import httpx

from .. import tracing
from ..config import settings
from . import BackendError, MemoryBackend

logger = logging.getLogger(__name__)

_TRANSIENT_STATUS = {408, 502, 503, 504}


def _summarise_req(params, json_body, data, files) -> str:
    parts = []
    if params:    parts.append(f"params={params!r}")
    if json_body: parts.append(f"json={json.dumps(json_body)[:300]}")
    if data:      parts.append(f"data={data!r}"[:300])
    if files:
        names = []
        for entry in files:
            # httpx accepts: (field, (filename, content, ctype)) or (field, fileobj)
            try:
                _field, payload = entry
                if isinstance(payload, tuple):
                    names.append(str(payload[0]))
                else:
                    names.append(str(_field))
            except Exception:
                names.append(repr(entry)[:40])
        parts.append(f"files=[{', '.join(names)}]")
    return " ".join(parts) or "(no body)"


class CogneeBackend(MemoryBackend):
    """Single async HTTP client to upstream Cognee — one instance per process."""

    name = "cognee"

    def __init__(self) -> None:
        limits = httpx.Limits(
            max_connections=settings.upstream_max_connections,
            max_keepalive_connections=settings.upstream_max_keepalive,
        )
        self._http = httpx.AsyncClient(
            base_url=settings.upstream_url,
            timeout=settings.upstream_timeout,
            limits=limits,
        )
        self._jwt: str | None = None
        self._jwt_lock = asyncio.Lock()

    async def close(self) -> None:
        await self._http.aclose()

    # ── Auth ──────────────────────────────────────────────────────────
    def _auth_headers(self) -> dict[str, str]:
        h: dict[str, str] = {}
        if self._jwt:
            h["Authorization"] = f"Bearer {self._jwt}"
        elif settings.upstream_static_token:
            h["Authorization"] = f"Bearer {settings.upstream_static_token}"
        return h

    async def _login(self) -> str | None:
        try:
            resp = await self._http.post(
                settings.upstream_login_path,
                data={
                    "username": settings.upstream_email,
                    "password": settings.upstream_password,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        except httpx.HTTPError as exc:
            logger.warning("upstream login transport error: %s", exc)
            return None
        if resp.status_code >= 400:
            logger.info(
                "upstream login HTTP %s — will try to register: %s",
                resp.status_code, resp.text[:200],
            )
            return None
        try:
            data = resp.json()
        except ValueError:
            return None
        return data.get("access_token") or data.get("token")

    async def _register(self) -> None:
        try:
            await self._http.post(
                settings.upstream_register_path,
                json={
                    "email": settings.upstream_email,
                    "password": settings.upstream_password,
                    "is_active": True,
                    "is_superuser": False,
                    "is_verified": True,
                },
            )
        except httpx.HTTPError as exc:
            logger.warning("upstream register transport error: %s", exc)

    async def _ensure_jwt(self) -> None:
        if self._jwt or settings.upstream_static_token:
            return
        async with self._jwt_lock:
            if self._jwt:
                return
            token = await self._login()
            if not token:
                await self._register()
                token = await self._login()
            if not token:
                raise BackendError(401, "upstream login failed after register")
            self._jwt = token

    # ── Core request with retry + one-shot JWT refresh ────────────────
    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any | None = None,
        data: Any | None = None,
        files: Any | None = None,
        extra_headers: dict[str, str] | None = None,
        timeout: float | None | object = ...,
    ) -> httpx.Response:
        await self._ensure_jwt()
        attempt = 0
        last_exc: Exception | None = None
        refreshed = False
        while attempt <= settings.retry_attempts:
            headers = self._auth_headers()
            if extra_headers:
                headers.update(extra_headers)
            t0 = time.perf_counter()
            req_kwargs: dict[str, Any] = dict(
                params=params, json=json_body, data=data, files=files, headers=headers,
            )
            if timeout is not ...:
                req_kwargs["timeout"] = timeout
            try:
                resp = await self._http.request(method, path, **req_kwargs)
            except httpx.HTTPError as exc:
                last_exc = exc
                dt = (time.perf_counter() - t0) * 1000
                tracing.record_upstream(
                    method=method,
                    url=f"{settings.upstream_url}{path}",
                    status=None,
                    duration_ms=dt,
                    request_summary=_summarise_req(params, json_body, data, files),
                    response_body=None,
                    response_ct=None,
                    error=f"{type(exc).__name__}: {exc or '(no detail)'}",
                )
                logger.warning(
                    "upstream transport error attempt=%d %s %s -> %s: %s",
                    attempt, method, path, type(exc).__name__, exc or "(no detail)",
                )
            else:
                dt = (time.perf_counter() - t0) * 1000
                tracing.record_upstream(
                    method=method,
                    url=f"{settings.upstream_url}{path}",
                    status=resp.status_code,
                    duration_ms=dt,
                    request_summary=_summarise_req(params, json_body, data, files),
                    response_body=resp.content,
                    response_ct=resp.headers.get("content-type"),
                )
                if resp.status_code == 401 and not refreshed:
                    refreshed = True
                    self._jwt = None
                    await self._ensure_jwt()
                    continue
                if resp.status_code not in _TRANSIENT_STATUS:
                    return resp
                logger.info(
                    "upstream %s %s -> %d (transient) attempt=%d",
                    method, path, resp.status_code, attempt,
                )
            attempt += 1
            if attempt > settings.retry_attempts:
                break
            backoff = min(
                settings.retry_max_backoff_ms,
                settings.retry_backoff_base_ms * (2 ** (attempt - 1)),
            )
            await asyncio.sleep(backoff / 1000 + random.random() * 0.05)
        if last_exc:
            raise BackendError(502, f"transport: {last_exc}")
        return resp  # type: ignore[return-value]

    # ── MemoryBackend impl ───────────────────────────────────────────
    async def list_datasets(self) -> list[dict[str, Any]]:
        resp = await self._request("GET", settings.upstream_datasets_path)
        if resp.status_code >= 400:
            raise BackendError(resp.status_code, resp.text)
        try:
            payload = resp.json()
        except ValueError:
            return []
        if isinstance(payload, dict) and "datasets" in payload:
            payload = payload["datasets"]
        return [d for d in (payload or []) if isinstance(d, dict)]

    async def add_files(
        self, dataset_name: str, files: Iterable[tuple[str, bytes, str]]
    ) -> dict[str, Any]:
        multipart = [
            (settings.add_file_field, (fn, content, ctype)) for fn, content, ctype in files
        ]
        if not multipart:
            raise BackendError(400, "no files provided")
        resp = await self._request(
            "POST",
            settings.upstream_add_path,
            data={settings.add_dataset_param: dataset_name},
            files=multipart,
        )
        if resp.status_code >= 400:
            raise BackendError(resp.status_code, resp.text)
        try:
            return resp.json()
        except ValueError:
            return {"status": "ok", "raw": resp.text[:240]}

    async def upload_ontology(self, key: str, file_bytes: bytes, filename: str) -> str:
        """Upload an ontology file to upstream Cognee under ``key``.

        Returns ``key`` so callers can store it directly.
        Upstream path is configurable via ``COGNEE_UPSTREAM_ONTOLOGY_PATH``.
        """
        resp = await self._request(
            "POST",
            settings.upstream_ontology_path,
            files=[(settings.upstream_ontology_file_field, (filename, file_bytes, "application/octet-stream"))],
            data={settings.upstream_ontology_key_field: key},
        )
        if resp.status_code >= 400:
            raise BackendError(resp.status_code, resp.text)
        return key

    async def delete_ontology(self, key: str) -> None:
        """Remove an ontology file from upstream Cognee by key. Tolerates 404."""
        resp = await self._request(
            "DELETE",
            f"{settings.upstream_ontology_path}/{key}",
        )
        if resp.status_code not in (200, 204, 404):
            raise BackendError(resp.status_code, resp.text)

    async def cognify(self, dataset_name: str, ontology_keys: list[str] | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {settings.dataset_field: [dataset_name]}
        if ontology_keys:
            body[settings.upstream_cognify_ontology_field] = ontology_keys
        resp = await self._request(
            "POST",
            settings.upstream_cognify_path,
            json_body=body,
            timeout=None,
        )
        if resp.status_code >= 400:
            raise BackendError(resp.status_code, resp.text)
        try:
            return resp.json()
        except ValueError:
            return {"status": "ok"}

    async def improve(self, dataset_name: str) -> dict[str, Any]:
        # NOTE: /improve has a DIFFERENT schema from /cognify — it wants the
        # singular ``dataset_name`` (or ``dataset_id``), not ``datasets: [..]``.
        resp = await self._request(
            "POST",
            settings.upstream_improve_path,
            json_body={"dataset_name": dataset_name},
            timeout=None,
        )
        if resp.status_code >= 400:
            raise BackendError(resp.status_code, resp.text)
        try:
            return resp.json()
        except ValueError:
            return {"status": "ok"}

    async def _resolve_dataset_id(self, name: str) -> str:
        for d in await self.list_datasets():
            if d.get("name") == name and d.get("id"):
                return str(d["id"])
        raise BackendError(404, f"dataset {name!r} not found upstream")

    async def delete_dataset(self, dataset_name: str) -> bool:
        try:
            dataset_id = await self._resolve_dataset_id(dataset_name)
        except BackendError as exc:
            if exc.status == 404:
                return False
            raise
        path = settings.upstream_delete_dataset_path.format(dataset_id=dataset_id)
        resp = await self._request("DELETE", path)
        if resp.status_code == 404:
            return False
        if resp.status_code >= 400:
            raise BackendError(resp.status_code, resp.text)
        return True

    async def search(
        self,
        dataset_name: str,
        query: str,
        query_type: str = "GRAPH_COMPLETION",
        top_k: int = 10,
        only_context: bool = False,
    ) -> list[dict[str, Any]]:
        """Forward a search request to upstream Cognee and normalise the response.

        Cognee's /api/v1/search returns different shapes depending on
        query_type and version:
          - CHUNKS:            [{"text": "...", "score": ...}, ...]
          - GRAPH_COMPLETION:  ["completion string", ...]  (bare list of strings)
          - ACL builds:        [{"dataset_id": ..., "search_result": [...]}]

        All shapes are coerced to List[{"text": str, "score": float, "metadata": dict}].
        """
        body: dict[str, Any] = {
            "query": query,
            "search_type": query_type,
            "datasets": [dataset_name],
            "top_k": top_k,
        }
        if only_context:
            body["only_context"] = True

        resp = await self._request(
            "POST",
            settings.upstream_search_path,
            json_body=body,
        )
        if resp.status_code >= 400:
            raise BackendError(resp.status_code, resp.text)

        try:
            payload = resp.json()
        except ValueError:
            return [{"text": resp.text, "score": 0.0, "metadata": {}}]

        return _coerce_search_response(payload, query_type)

    async def get_graph_html(self, dataset_name: str) -> str:
        dataset_id = await self._resolve_dataset_id(dataset_name)
        resp = await self._request(
            "GET",
            settings.upstream_visualize_path,
            params={"dataset_id": dataset_id},
        )
        ctype = resp.headers.get("content-type", "") or ""
        if resp.status_code == 409 and "application/json" in ctype:
            try:
                err = resp.json()
            except ValueError:
                err = {"error": resp.text[:240]}
            raise BackendError(409, f"visualize error: {err}")
        if resp.status_code >= 400:
            raise BackendError(resp.status_code, resp.text)
        body = resp.text
        if not body.strip():
            raise BackendError(
                502, f"upstream returned empty visualisation for {dataset_name!r} — cognify first?"
            )
        return body

    async def get_graph_json(self, dataset_name: str) -> dict[str, Any]:
        html = await self.get_graph_html(dataset_name)
        nodes, edges = _extract_graph(html)
        return {
            "subgraph": {"nodes": nodes, "edges": edges},
            "total_nodes_in_dataset": len(nodes),
            "total_edges_in_dataset": len(edges),
        }


# ── Search response normalisation ────────────────────────────────────

def _coerce_search_response(
    payload: Any, query_type: str
) -> list[dict[str, Any]]:
    """Normalise the many shapes cognee returns from /api/v1/search.

    All output dicts have the same three keys: text, score, metadata.
    """
    if not payload:
        return []

    # Shape: ACL builds wrap results per-dataset
    # [{"dataset_id": ..., "dataset_name": ..., "search_result": [...]}]
    if (
        isinstance(payload, list)
        and payload
        and isinstance(payload[0], dict)
        and "search_result" in payload[0]
    ):
        inner: list[Any] = []
        for block in payload:
            sr = block.get("search_result") or []
            inner.extend(sr if isinstance(sr, list) else [sr])
        payload = inner

    # Shape: GRAPH_COMPLETION — bare list of completion strings
    if isinstance(payload, list) and payload and isinstance(payload[0], str):
        return [{"text": t, "score": 0.0, "metadata": {"query_type": query_type}} for t in payload]

    # Shape: {"result": "..."} or {"answer": "..."}
    if isinstance(payload, dict):
        for k in ("result", "answer", "completion"):
            if k in payload:
                return [{"text": str(payload[k]), "score": 0.0, "metadata": {"query_type": query_type}}]
        if "chunks" in payload:
            payload = payload["chunks"]

    # Shape: standard chunk list [{"text": ..., "score": ..., ...}]
    if isinstance(payload, list):
        chunks = []
        for item in payload:
            if isinstance(item, str):
                chunks.append({"text": item, "score": 0.0, "metadata": {}})
            elif isinstance(item, dict):
                text = item.get("text") or item.get("content") or item.get("summary") or ""
                score = float(item.get("score") or item.get("similarity") or 0.0)
                meta = {k: v for k, v in item.items() if k not in ("text", "content", "score")}
                chunks.append({"text": str(text), "score": score, "metadata": meta})
        return chunks

    return [{"text": str(payload), "score": 0.0, "metadata": {}}]


# ── Graph extraction from upstream HTML ───────────────────────────────
_JSON_BLOCK = r"(\[\s*(?:\{[\s\S]*?\}\s*,?\s*)*\])"

_NODE_PATTERNS = [
    re.compile(r"\bvar\s+nodes\s*=\s*" + _JSON_BLOCK),
    re.compile(r"\blet\s+nodes\s*=\s*" + _JSON_BLOCK),
    re.compile(r"\bconst\s+nodes\s*=\s*" + _JSON_BLOCK),
    re.compile(r"\"nodes\"\s*:\s*" + _JSON_BLOCK),
]
_EDGE_PATTERNS = [
    re.compile(r"\bvar\s+(?:links|edges)\s*=\s*" + _JSON_BLOCK),
    re.compile(r"\blet\s+(?:links|edges)\s*=\s*" + _JSON_BLOCK),
    re.compile(r"\bconst\s+(?:links|edges)\s*=\s*" + _JSON_BLOCK),
    re.compile(r"\"(?:links|edges)\"\s*:\s*" + _JSON_BLOCK),
]


def _first_json_array(html: str, patterns: list[re.Pattern[str]]) -> list[dict[str, Any]]:
    for pat in patterns:
        m = pat.search(html)
        if not m:
            continue
        try:
            return _parse_jsonish(m.group(1))
        except ValueError:
            continue
    return []


def _parse_jsonish(raw: str) -> list[dict[str, Any]]:
    try:
        data = json.loads(raw)
    except ValueError:
        fixed = re.sub(r"([\{,]\s*)([A-Za-z_][\w]*)\s*:", r'\1"\2":', raw)
        fixed = fixed.replace("'", '"')
        fixed = re.sub(r",(\s*[\}\]])", r"\1", fixed)
        data = json.loads(fixed)
    if not isinstance(data, list):
        raise ValueError("expected array")
    return [d for d in data if isinstance(d, dict)]


def _normalize_node(raw: dict[str, Any]) -> dict[str, Any]:
    nid = raw.get("id") or raw.get("name") or raw.get("uuid")
    if nid is None:
        return {}
    label = raw.get("label") or raw.get("name") or raw.get("title") or str(nid)
    return {
        "id": str(nid),
        "label": str(label),
        "type": str(raw.get("type") or raw.get("group") or raw.get("category") or "Unknown"),
        "file_path": str(raw.get("file_path") or raw.get("source_file") or ""),
        "description": str(raw.get("description") or raw.get("summary") or ""),
        "role": "default",
    }


def _normalize_edge(raw: dict[str, Any]) -> dict[str, Any]:
    src = raw.get("source") or raw.get("from") or raw.get("src")
    tgt = raw.get("target") or raw.get("to") or raw.get("dst")
    if src is None or tgt is None:
        return {}
    if isinstance(src, dict):
        src = src.get("id") or src.get("name")
    if isinstance(tgt, dict):
        tgt = tgt.get("id") or tgt.get("name")
    return {
        "source": str(src),
        "target": str(tgt),
        "type": str(raw.get("type") or raw.get("relationship_name") or raw.get("label") or "related"),
    }


def _extract_graph(html: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    raw_nodes = _first_json_array(html, _NODE_PATTERNS)
    raw_edges = _first_json_array(html, _EDGE_PATTERNS)
    nodes = [n for n in (_normalize_node(r) for r in raw_nodes) if n]
    edges = [e for e in (_normalize_edge(r) for r in raw_edges) if e]
    node_ids = {n["id"] for n in nodes}
    edges = [e for e in edges if e["source"] in node_ids and e["target"] in node_ids]
    return nodes, edges
