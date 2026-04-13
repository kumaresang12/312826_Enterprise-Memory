"""HTML stripping, KX link extraction, and text cleanup utilities."""

import html
import re

# Windows-1252 characters that were double-encoded as UTF-8 (mojibake).
#
# Three-byte sequences (smart quotes, dashes, special spaces):
# The original UTF-8 bytes E2 80 xx were read as single-byte characters.
# Two patterns exist depending on how the middle byte 0x80 was decoded:
#   Pattern A (Latin-1): 0x80 → U+0080 (control char)
#   Pattern B (Windows-1252): 0x80 → U+20AC (€)
# Some exports produce hybrid patterns (€ for 0x80, but Latin-1 for 0x9D).
_MOJIBAKE_MAP = {
    # Pattern A (Latin-1 interpretation — satellite CSVs)
    "\u00e2\u0080\u0099": "\u2019",  # right single quote '
    "\u00e2\u0080\u0098": "\u2018",  # left single quote '
    "\u00e2\u0080\u009c": "\u201c",  # left double quote "
    "\u00e2\u0080\u009d": "\u201d",  # right double quote "
    "\u00e2\u0080\u0093": "\u2013",  # en-dash –
    "\u00e2\u0080\u0094": "\u2014",  # em-dash —
    "\u00e2\u0080\u00a6": "\u2026",  # ellipsis …
    "\u00e2\u0080\u00a2": "\u2022",  # bullet •
    "\u00e2\u0080\u00af": "\u202f",  # narrow no-break space
    "\u00e2\u0080\u008b": "\u200b",  # zero-width space
    "\u00e2\u0080\u0091": "\u2011",  # non-breaking hyphen
    # Pattern B (Windows-1252 interpretation — AssetDetails.csv / Excel exports)
    "\u00e2\u20ac\u2122": "\u2019",  # right single quote '  (â€™)
    "\u00e2\u20ac\u02dc": "\u2018",  # left single quote '  (â€˜)
    "\u00e2\u20ac\u0153": "\u201c",  # left double quote "  (â€œ)
    "\u00e2\u20ac\u009d": "\u201d",  # right double quote "  (â€ + \x9d — hybrid)
    "\u00e2\u20ac\u201c": "\u2013",  # en-dash –            (â€")
    "\u00e2\u20ac\u201d": "\u2014",  # em-dash —            (â€")
    "\u00e2\u20ac\u00a6": "\u2026",  # ellipsis …           (â€¦)
    "\u00e2\u20ac\u00a2": "\u2022",  # bullet •             (â€¢)
    "\u00e2\u20ac\u00af": "\u202f",  # narrow no-break space (â€¯)
    "\u00e2\u20ac\u2039": "\u200b",  # zero-width space     (â€‹)
    "\u00e2\u20ac\u2018": "\u2011",  # non-breaking hyphen  (â€')
}

# Two-byte UTF-8 double-encoding: byte C2 read as Â (U+00C2) in Latin-1,
# followed by the actual character (U+0080-U+00BF range).
# Examples: Â\xa0 → non-breaking space, Âº → º, Â° → °, Â® → ®
_C2_PREFIX_RE = re.compile("\u00c2([\u0080-\u00bf])")


def fix_mojibake(text: str) -> str:
    """Fix Windows-1252 characters that were double-encoded as UTF-8."""
    # Three-byte sequences (smart quotes, dashes, special spaces)
    for bad, good in _MOJIBAKE_MAP.items():
        text = text.replace(bad, good)
    # Two-byte sequences: Â + second byte → just the second byte
    text = _C2_PREFIX_RE.sub(r"\1", text)
    return text

KX_URL_PATTERN = re.compile(
    r'<a[^>]*href="(https://kxdocuments\.accenture\.com[^"]+)"[^>]*>([^<]+)</a>',
    re.IGNORECASE,
)

KX_BRACKET_PATTERN = re.compile(r"\[KX\]\s*([^\[\]\n]+)")

# Generic anchor text that doesn't describe the document
_GENERIC_TITLES = {"link", "details", "here", "click here", "read more", "more"}


def extract_kx_links(text: str | None) -> list[dict[str, str]]:
    """Extract KX document links from HTML content.

    Returns list of {"title": ..., "url": ...} dicts.
    For [KX] plain-text references (no URL), url is empty.
    """
    if not text:
        return []

    links: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    # HTML <a> tags with kxdocuments URLs
    for url, title in KX_URL_PATTERN.findall(text):
        clean_title = html.unescape(title).strip()
        if url not in seen_urls and clean_title.lower() not in _GENERIC_TITLES:
            seen_urls.add(url)
            links.append({"title": clean_title, "url": url})

    # [KX] plain-text references (e.g., in STUSP)
    for title in KX_BRACKET_PATTERN.findall(text):
        clean_title = title.strip()
        if clean_title and not any(l["title"] == clean_title for l in links):
            links.append({"title": clean_title, "url": ""})

    return links


def strip_kx_anchors(text: str) -> str:
    """Remove KX document anchor tags and their inner text entirely."""
    return KX_URL_PATTERN.sub("", text)


def strip_html(text: str | None) -> str:
    """Strip HTML tags and decode entities from a string.

    KX document links are removed entirely (tag + inner text) to avoid
    polluting vector search content with document titles.
    """
    if not text:
        return ""
    clean = strip_kx_anchors(text)
    clean = re.sub(r"<[^>]+>", "", clean)
    clean = html.unescape(clean)
    clean = fix_mojibake(clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean


def truncate_text(text: str, max_chars: int) -> str:
    """Truncate text to max_chars, breaking at the last sentence boundary."""
    if len(text) <= max_chars:
        return text
    truncated = text[:max_chars]
    # Try to break at a sentence boundary
    last_period = truncated.rfind(". ")
    if last_period > max_chars * 0.5:
        return truncated[: last_period + 1]
    return truncated.rstrip() + "..."
