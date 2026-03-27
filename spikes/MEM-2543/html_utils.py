"""HTML stripping utilities."""

import html
import re


def strip_html(text: str | None) -> str:
    """Strip HTML tags and decode entities from a string."""
    if not text:
        return ""
    # Remove HTML tags
    clean = re.sub(r"<[^>]+>", "", text)
    # Decode HTML entities (&amp; → &, etc.)
    clean = html.unescape(clean)
    # Collapse whitespace
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean
