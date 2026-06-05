"""In-memory request/response trace ring buffer.

Captures BOTH directions for debugging:
    * Incoming HTTP calls handled by this FastAPI app  (kind="server")
    * Outgoing HTTP calls to upstream Cognee           (kind="upstream")

Goals:
    * Zero external deps (no Redis/Elastic) \u2014 just a deque.
    * Bodies truncated and binary-safe (multipart uploads are summarised,
      not stored, so we don't keep megabytes per request).
    * Surfaced via GET /api/v1/_traces for the UI Trace tab.
"""
from __future__ import annotations

import threading
import time
import uuid
from collections import deque
from typing import Any

_MAX_TRACES = 200
_MAX_BODY_BYTES = 4096

_buffer: deque[dict[str, Any]] = deque(maxlen=_MAX_TRACES)
_lock = threading.Lock()


def _truncate_body(body: bytes | str | None, content_type: str | None = None) -> dict[str, Any]:
    if body is None:
        return {"kind": "empty"}
    if isinstance(body, str):
        body = body.encode("utf-8", errors="replace")
    n = len(body)
    if content_type and "multipart/form-data" in content_type:
        return {"kind": "multipart", "bytes": n, "preview": "<multipart upload omitted>"}
    if not body:
        return {"kind": "empty"}
    sample = body[:_MAX_BODY_BYTES]
    try:
        text = sample.decode("utf-8")
        kind = "text"
    except UnicodeDecodeError:
        return {"kind": "binary", "bytes": n}
    return {
        "kind": kind,
        "bytes": n,
        "truncated": n > _MAX_BODY_BYTES,
        "text": text,
    }


def record(entry: dict[str, Any]) -> None:
    entry.setdefault("id", uuid.uuid4().hex[:12])
    entry.setdefault("ts", time.time())
    with _lock:
        _buffer.append(entry)


def list_traces(limit: int = 100) -> list[dict[str, Any]]:
    with _lock:
        items = list(_buffer)
    items.reverse()  # newest first
    return items[: max(1, min(limit, _MAX_TRACES))]


def clear() -> None:
    with _lock:
        _buffer.clear()


# \u2500\u2500 Helpers used by middleware / upstream client \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
def record_server(
    *,
    method: str,
    path: str,
    status: int,
    duration_ms: float,
    request_body: bytes | None,
    response_body: bytes | None,
    request_ct: str | None,
    response_ct: str | None,
    query: str | None,
) -> None:
    record({
        "kind": "server",
        "method": method,
        "path": path,
        "query": query,
        "status": status,
        "duration_ms": round(duration_ms, 1),
        "request":  {"content_type": request_ct,  "body": _truncate_body(request_body, request_ct)},
        "response": {"content_type": response_ct, "body": _truncate_body(response_body, response_ct)},
    })


def record_upstream(
    *,
    method: str,
    url: str,
    status: int | None,
    duration_ms: float,
    request_summary: str,
    response_body: bytes | None,
    response_ct: str | None,
    error: str | None = None,
) -> None:
    record({
        "kind": "upstream",
        "method": method,
        "path": url,
        "status": status,
        "duration_ms": round(duration_ms, 1),
        "request":  {"summary": request_summary},
        "response": {"content_type": response_ct, "body": _truncate_body(response_body, response_ct)},
        "error": error,
    })
