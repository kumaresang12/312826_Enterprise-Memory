"""Static UI surface — serves the bundled test-graph.html."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, RedirectResponse

# Sits next to ``app/`` at the service root.
_HTML_PATH = Path(__file__).resolve().parent.parent.parent / "test-graph.html"

router = APIRouter(tags=["ui"])


@router.get("/", include_in_schema=False)
async def root_redirect() -> RedirectResponse:
    """Friendly landing: send / to the test page."""
    return RedirectResponse(url="/test-graph.html", status_code=307)


@router.get("/test-graph.html", include_in_schema=False)
async def serve_test_graph() -> FileResponse:
    """Serve the bundled HTML test page (no static-mount needed)."""
    if not _HTML_PATH.exists():
        raise HTTPException(
            status_code=500,
            detail=(
                f"test-graph.html not found at {_HTML_PATH}. The file "
                "must live next to ``app/`` in the Cognee-Migration "
                "service folder."
            ),
        )
    # ``FileResponse`` adds the correct content-type and ETag headers
    # so browser caching works once the file stabilises.
    return FileResponse(str(_HTML_PATH), media_type="text/html")
