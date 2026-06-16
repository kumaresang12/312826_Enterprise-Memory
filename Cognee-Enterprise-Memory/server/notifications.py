"""Notification publisher for codify/cognify completion events."""
from __future__ import annotations

import base64
import json
import logging
from typing import Any, Mapping

import httpx

from .config import settings

logger = logging.getLogger(__name__)


def _jwt_payload_from_bearer_token(authorization: str) -> dict[str, Any]:
    """Best-effort JWT payload extraction from Authorization header."""
    if not authorization:
        return {}
    parts = authorization.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return {}

    token = parts[1].strip()
    token_parts = token.split(".")
    if len(token_parts) != 3:
        return {}
    try:
        payload_b64 = token_parts[1] + ("=" * (-len(token_parts[1]) % 4))
        payload = json.loads(base64.urlsafe_b64decode(payload_b64).decode("utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    return payload if isinstance(payload, dict) else {}


def _sub_from_bearer_token(authorization: str) -> str:
    """Best-effort extraction of JWT ``sub`` from Authorization header."""
    payload = _jwt_payload_from_bearer_token(authorization)
    sub = payload.get("sub") if isinstance(payload, dict) else ""
    return str(sub).strip() if sub else ""


def _realm_from_bearer_token(authorization: str) -> str:
    """Best-effort extraction of realm from JWT payload/issuer."""
    payload = _jwt_payload_from_bearer_token(authorization)
    if not payload:
        return ""

    direct_realm = payload.get("realm")
    if isinstance(direct_realm, str) and direct_realm.strip():
        return direct_realm.strip()

    iss = payload.get("iss")
    if isinstance(iss, str) and "/realms/" in iss:
        realm = iss.rsplit("/realms/", 1)[-1].strip().strip("/")
        return realm
    return ""


def notification_context_from_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """Extract optional notification context from incoming request headers."""
    ctx: dict[str, str] = {}

    def _pick(*keys: str) -> str:
        for key in keys:
            value = headers.get(key)
            if value:
                return value.strip()
        return ""

    ctx["tenant_id"] = _pick("tenant-id", "tenant_id")
    ctx["org_name"] = _pick("org-name", "org_name")
    ctx["recipient_user_id"] = _pick(
        "recipient-user-id",
        "recipient_user_id",
        "x-user-id",
        "user-id",
    )
    ctx["triggered_by"] = _pick(
        "x-user-email",
        "user-email",
        "x-user-name",
        "x-productcaller",
    )
    ctx["authorization"] = _pick("authorization")
    return ctx


async def publish_status_notification(
    *,
    workflow: str,
    collection_name: str,
    status: str,
    collection_id: str | None = None,
    error: str | None = None,
    counts: dict[str, Any] | None = None,
    context: Mapping[str, str] | None = None,
) -> None:
    """Send completion notification for codify/cognify terminal states."""
    if not settings.notifications_enabled:
        logger.info(
            "notification skipped: disabled workflow=%s collection=%s status=%s",
            workflow,
            collection_name,
            status,
        )
        return
    if not settings.notification_publish_url:
        logger.warning(
            "notification skipped: publish URL missing workflow=%s collection=%s status=%s",
            workflow,
            collection_name,
            status,
        )
        return

    context = context or {}
    succeeded = status in {"success", "succeeded", "completed"}
    tool_name = f"enterprise_memory.{workflow}"
    authorization = context.get("authorization") or ""
    org_id = (
        _realm_from_bearer_token(authorization)
        or context.get("tenant_id")
        or settings.notification_org_id
    )
    org_name = context.get("org_name") or settings.notification_org_name
    recipient_user_id = (
        _sub_from_bearer_token(authorization)
        or context.get("recipient_user_id")
    )

    if not recipient_user_id:
        logger.warning(
            "notification skipped for %s/%s: recipient_user_id missing",
            workflow,
            collection_name,
        )
        return

    status_text = "completed successfully" if succeeded else "failed"
    if workflow == "codify":
        description = (
            f'Structural code graph generation for collection "{collection_name}" '
            + ("completed successfully." if succeeded else "failed.")
        )
    elif workflow == "cognify":
        description = (
            f'Semantic knowledge graph enrichment for collection "{collection_name}" '
            + ("completed successfully." if succeeded else "failed.")
        )
    else:
        description = (
            f'Knowledge graph workflow "{workflow}" for collection "{collection_name}" '
            + ("completed successfully." if succeeded else "failed.")
        )

    detail = (
        f'The knowledge graph is generated for collection "{collection_name}". '
    )
    if error:
        detail = f"{detail} Error: {error[:500]}"

    key_details: list[dict[str, str]] = [
        {"label": "Workflow", "value": workflow},
        {"label": "Collection Name", "value": collection_name},
        {"label": "Collection ID", "value": collection_id or ""},
        {"label": "Status", "value": status},
        {"label": "Org", "value": org_id},
    ]

    if counts:
        if workflow == "codify":
            key_details.extend([
                {"label": "Files Seen", "value": str(counts.get("files_seen", 0))},
                {"label": "Files Parsed", "value": str(counts.get("files_parsed", 0))},
                {"label": "Nodes", "value": str(counts.get("nodes", 0))},
                {"label": "Edges", "value": str(counts.get("edges", 0))},
                {"label": "Functions", "value": str(counts.get("functions", 0))},
                {"label": "Classes", "value": str(counts.get("classes", 0))},
                {"label": "Imports", "value": str(counts.get("imports", 0))},
                {"label": "Calls", "value": str(counts.get("calls", 0))},
                {"label": "Inherits", "value": str(counts.get("inherits", 0))},
                {"label": "Tests", "value": str(counts.get("tests", 0))},
                {"label": "Routes", "value": str(counts.get("routes", 0))},
                {"label": "Config Keys", "value": str(counts.get("config_keys", 0))},
            ])
            if "summaries" in counts:
                key_details.append({"label": "Summaries", "value": str(counts.get("summaries", 0))})
        elif workflow == "cognify":
            cognify_counts = counts.get("cognify") if isinstance(counts.get("cognify"), dict) else {}
            key_details.extend([
                {"label": "Files Seen", "value": str(counts.get("files_seen", 0))},
                {"label": "Files Uploaded", "value": str(counts.get("files_uploaded", 0))},
                {"label": "Skipped", "value": str(counts.get("skipped", 0))},
                {"label": "Cognify Status", "value": str(cognify_counts.get("status", status))},
            ])
            cognify_message = cognify_counts.get("message")
            if cognify_message:
                key_details.append({"label": "Cognify Message", "value": str(cognify_message)[:200]})

    if error:
        key_details.append({"label": "Error", "value": error[:300]})

    payload: dict[str, Any] = {
        "title": "Knowledge Graph Generated",
        "description": description,
        "priority": "medium" if succeeded else "high",
        "type": "completed" if succeeded else "failed",
        "source_product": "memory",
        "org_id": org_id,
        "org_name": org_name,
        "recipient_user_id": recipient_user_id,
        "action_url": "",
        "action_label": "",
        "detail_body": detail,
        "key_details": key_details,
        "notes": None,
        "attachments": [],
        "actor_name": "enterprise-memory",
        "actor_id": tool_name,
        "entity_id": collection_id or collection_name,
        "entity_type": "memory",
        "tags": [workflow, status],
        "expires_at": None,
    }

    logger.info(
        "notification publish start workflow=%s collection=%s status=%s recipient=%s url=%s",
        workflow,
        collection_name,
        status,
        recipient_user_id,
        settings.notification_publish_url,
    )
    logger.info("notification payload: %s", json.dumps(payload, ensure_ascii=True))

    try:
        request_headers = {"Content-Type": "application/json"}
        if authorization:
            request_headers["Authorization"] = authorization
        async with httpx.AsyncClient(timeout=settings.notification_timeout_seconds) as client:
            resp = await client.post(
                settings.notification_publish_url,
                json=payload,
                headers=request_headers,
            )
        if resp.status_code >= 400:
            logger.warning(
                "notification publish failed: status=%s body=%s",
                resp.status_code,
                resp.text[:500],
            )
        else:
            logger.info(
                "notification publish success workflow=%s collection=%s status=%s code=%s",
                workflow,
                collection_name,
                status,
                resp.status_code,
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("notification publish error: %s", exc)
