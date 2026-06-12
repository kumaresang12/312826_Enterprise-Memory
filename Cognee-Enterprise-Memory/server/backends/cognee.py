"""Cognee adapter — direct HTTP to upstream Cognee server.

Implements :class:`MemoryBackend` against Cognee's
``/api/v1/{add, cognify, improve, datasets, visualize}`` HTTP API.
No SDK is used — pure httpx.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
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
    if params:
        parts.append(f"params={params!r}")
    if json_body:
        parts.append(f"json={json.dumps(json_body)[:300]}")
    if data:
        parts.append(f"data={data!r}"[:300])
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


def _upstream_error(resp: httpx.Response) -> BackendError:
    """Convert upstream failures into clearer backend errors where possible."""
    detail = (resp.text or "").strip()
    lowered = detail.lower()

    # Cognee returns 500 with PipelineRunFailedError when no loader exists for
    # a given file extension. Expose this as a client-side 400 with guidance.
    if "no loader found for file:" in lowered:
        match = re.search(r"no loader found for file:\s*([^'\"\]]+)", detail, re.IGNORECASE)
        file_hint = "uploaded file"
        if match:
            raw_path = match.group(1).strip()
            file_hint = os.path.basename(raw_path) or file_hint
        return BackendError(
            400,
            (
                "unsupported file type for upstream ingestion"
                f" ({file_hint}). "
                "Upstream loader for this extension is not available. "
                "Use a supported format (for example pdf, txt, docx, pptx, csv) "
                "or rebuild cognee-upstream with document/spreadsheet loader dependencies "
                "(python-docx, python-pptx, docx2txt, unstructured, openpyxl)."
            ),
        )

    # Search-mode prerequisites vary by query_type and upstream version. Convert
    # noisy upstream 404/500 payloads into stable client-facing 400 messages.
    if "search prerequisites not met" in lowered or "nodataerror" in lowered:
        return BackendError(
            400,
            (
                "search prerequisites are not satisfied for this dataset/query_type. "
                "Run ingest (add) and indexing pipelines (cognify/memify) for the dataset, "
                "then retry. Upstream detail: "
                f"{detail}"
            ),
        )

    if "create_triplet_embeddings" in lowered or "triplet_completion" in lowered:
        return BackendError(
            400,
            (
                "TRIPLET_COMPLETION requires triplet embeddings. "
                "Run the create_triplet_embeddings memify pipeline for this dataset first. "
                f"Upstream detail: {detail}"
            ),
        )

    if "cyphersearcherror" in lowered:
        return BackendError(
            400,
            (
                "CYPHER/NATURAL_LANGUAGE query execution failed in upstream graph search. "
                "Validate graph index and query prerequisites for this dataset. "
                f"Upstream detail: {detail}"
            ),
        )

    if "no module named 'asyncpg'" in lowered or 'no module named "asyncpg"' in lowered:
        return BackendError(
            502,
            (
                "upstream service is missing runtime dependency 'asyncpg' required by this search mode. "
                "Install asyncpg in cognee-upstream image/environment and restart upstream. "
                f"Upstream detail: {detail}"
            ),
        )

    return BackendError(resp.status_code, detail)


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
                detail = (resp.text or "").strip().replace("\n", " ")[:300]
                logger.info(
                    "upstream %s %s -> %d (transient) attempt=%d detail=%s",
                    method,
                    path,
                    resp.status_code,
                    attempt,
                    detail or "(empty)",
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

    async def cognify(self, dataset_name: str) -> dict[str, Any]:
        resp = await self._request(
            "POST",
            settings.upstream_cognify_path,
            json_body={settings.dataset_field: [dataset_name]},
            timeout=None,
        )
        if resp.status_code >= 400:
            raise BackendError(resp.status_code, resp.text)
        try:
            return resp.json()
        except ValueError:
            return {"status": "ok"}

    async def add_data_points(
        self,
        dataset_name: str,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        *,
        run_summaries: bool = False,
    ) -> dict[str, Any]:
        """Proxy a structural code graph to the upstream wrapper endpoint.

        The upstream ``/api/v1/code/datapoints`` route (mounted by
        run_upstream_cognee.py) rebuilds typed cognee DataPoints from this
        JSON and calls ``add_data_points`` server-side. Long-running, so
        the per-call timeout is disabled (mirrors ``cognify``).
        """
        resp = await self._request(
            "POST",
            settings.upstream_code_datapoints_path,
            json_body={
                "dataset_name": dataset_name,
                "nodes": nodes,
                "edges": edges,
                "run_summaries": run_summaries,
                "write_batch_size": settings.code_write_batch_size,
            },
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

    async def code_impact(
        self,
        dataset_name: str,
        target: dict[str, Any],
        depth: int = 3,
        max_nodes: int = 50,
    ) -> dict[str, Any]:
        resp = await self._request(
            "POST",
            settings.upstream_code_impact_path,
            json_body={
                "dataset_name": dataset_name,
                "target": target,
                "depth": depth,
                "max_nodes": max_nodes,
            },
            timeout=None,
        )
        if resp.status_code >= 400:
            raise _upstream_error(resp)
        try:
            return resp.json()
        except ValueError:
            return {"dataset_name": dataset_name}

    async def code_fix_plan(
        self,
        dataset_name: str,
        target: dict[str, Any] | None,
        intent: str,
        depth: int = 3,
        max_nodes: int = 50,
    ) -> dict[str, Any]:
        resp = await self._request(
            "POST",
            settings.upstream_code_fix_plan_path,
            json_body={
                "dataset_name": dataset_name,
                "target": target,
                "intent": intent,
                "depth": depth,
                "max_nodes": max_nodes,
            },
            timeout=None,
        )
        if resp.status_code >= 400:
            raise _upstream_error(resp)
        try:
            return resp.json()
        except ValueError:
            return {"dataset_name": dataset_name, "intent": intent}

    async def search(
        self,
        dataset_name: str,
        query: str,
        *,
        query_type: str = "GRAPH_COMPLETION",
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        body: dict[str, Any] = {
            "dataset_name": dataset_name,
            settings.dataset_field: [dataset_name],
            "query": query,
            "query_type": query_type,
            "search_type": query_type,
            "top_k": top_k,
        }
        if filters:
            body["filters"] = filters

        resp = await self._request(
            "POST",
            settings.upstream_search_path,
            json_body=body,
        )
        if resp.status_code >= 400:
            raise _upstream_error(resp)
        try:
            payload = resp.json()
        except ValueError:
            return []
        if isinstance(payload, dict):
            # Cognee variants use different container keys depending on
            # query_type/version: chunks/results/items/hits/data.
            for key in ("chunks", "results", "items", "hits", "data"):
                rows = payload.get(key)
                if isinstance(rows, list):
                    return [c for c in rows if isinstance(c, dict)]

            # Completion-style responses may return only an answer string.
            answer = payload.get("answer") or payload.get("response") or payload.get("completion")
            if isinstance(answer, str) and answer.strip():
                return [{"text": answer, "score": 1.0, "metadata": {"source": "completion"}}]

            # Some responses are a single result object.
            if any(k in payload for k in ("text", "chunk", "content", "summary")):
                return [payload]
        if isinstance(payload, list):
            out: list[dict[str, Any]] = []
            for c in payload:
                if isinstance(c, dict):
                    out.append(c)
                elif isinstance(c, str) and c.strip():
                    out.append({"text": c})
            return out
        return []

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
        "type": str(
            raw.get("type")
            or raw.get("relation")          # cognee visualize uses this key
            or raw.get("relationship_name")
            or raw.get("label")
            or "related"
        ),
    }


def _extract_graph(html: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    raw_nodes = _first_json_array(html, _NODE_PATTERNS)
    raw_edges = _first_json_array(html, _EDGE_PATTERNS)
    nodes = [n for n in (_normalize_node(r) for r in raw_nodes) if n]
    edges = [e for e in (_normalize_edge(r) for r in raw_edges) if e]
    node_ids = {n["id"] for n in nodes}
    edges = [e for e in edges if e["source"] in node_ids and e["target"] in node_ids]
    return nodes, edges
