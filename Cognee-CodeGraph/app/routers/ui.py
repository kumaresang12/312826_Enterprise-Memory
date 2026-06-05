"""Static UI surface — serves the bundled test-code.html."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, RedirectResponse

# Sits next to ``app/`` at the service root.
_HTML_PATH = Path(__file__).resolve().parent.parent.parent / "test-code.html"

router = APIRouter(tags=["ui"])


@router.get("/", include_in_schema=False)
async def root_redirect() -> RedirectResponse:
    """Friendly landing: send / to the test page."""
    return RedirectResponse(url="/test-code.html", status_code=307)


@router.get("/ui/code", include_in_schema=False)
async def ui_code() -> RedirectResponse:
    """Alias used by the README and other docs."""
    return RedirectResponse(url="/test-code.html", status_code=307)


@router.get("/test-code.html", include_in_schema=False)
async def serve_test_code() -> FileResponse:
    """Serve the bundled HTML test page (no static-mount needed)."""
    if not _HTML_PATH.exists():
        raise HTTPException(
            status_code=500,
            detail=(
                f"test-code.html not found at {_HTML_PATH}. The file "
                "must live next to ``app/`` in the Cognee-CodeGraph "
                "service folder."
            ),
        )
    return FileResponse(str(_HTML_PATH), media_type="text/html")
