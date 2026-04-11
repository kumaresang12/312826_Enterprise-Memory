"""HTML processing utilities: mojibake fixing, tag stripping, KX link extraction."""

import html as html_mod
import re

_MOJIBAKE_MAP = {
    "\u00e2\u0080\u0099": "\u2019",
    "\u00e2\u0080\u009c": "\u201c",
    "\u00e2\u0080\u009d": "\u201d",
    "\u00e2\u0080\u0093": "\u2013",
    "\u00e2\u0080\u0094": "\u2014",
    "\u00e2\u0080\u00a2": "\u2022",
    "\u00e2\u0080\u00a6": "\u2026",
    "\u00e2\u0080\u0098": "\u2018",
    "\u00e2\u20ac\u2122": "\u2019",
    "\u00e2\u20ac\u0153": "\u201c",
    "\u00e2\u20ac\u009d": "\u201d",
    "\u00e2\u20ac\u201c": "\u2013",
    "\u00e2\u20ac\u201d": "\u2014",
    "\u00e2\u20ac\u00a2": "\u2022",
    "\u00e2\u20ac\u00a6": "\u2026",
    "\u00e2\u20ac\u2018": "\u2018",
}

_C2_PATTERN = re.compile(r"\u00c2([\u0080-\u00bf])")

KX_URL_PATTERN = re.compile(
    r'<a[^>]*href="(https://kxdocuments\.accenture\.com[^"]+)"[^>]*>([^<]+)</a>',
    re.IGNORECASE,
)

_GENERIC_TITLES = {"link", "details", "here", "click here", "read more", "more"}


def fix_mojibake(text: str) -> str:
    """Fix double-encoded UTF-8 mojibake characters."""
    if not text:
        return text
    for bad, good in _MOJIBAKE_MAP.items():
        text = text.replace(bad, good)
    text = _C2_PATTERN.sub(r"\1", text)
    return text


def strip_html(text: str | None) -> str:
    """Strip HTML tags, unescape entities, fix mojibake, normalize whitespace."""
    if not text:
        return ""
    clean = re.sub(r"<[^>]+>", "", text)
    clean = html_mod.unescape(clean)
    clean = fix_mojibake(clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean


def truncate_text(text: str, max_chars: int) -> str:
    """Truncate text at sentence boundary if possible."""
    if len(text) <= max_chars:
        return text
    cutoff = text[:max_chars]
    last_period = cutoff.rfind(". ", max_chars // 2)
    if last_period > 0:
        return cutoff[: last_period + 1]
    return cutoff[:max_chars] + "..."


def extract_kx_links(text: str | None) -> list[dict[str, str]]:
    """Extract KX document links from HTML content."""
    if not text:
        return []
    links = []
    seen_urls: set[str] = set()
    for url, title in KX_URL_PATTERN.findall(text):
        title = title.strip()
        if title.lower() in _GENERIC_TITLES:
            continue
        if url not in seen_urls:
            seen_urls.add(url)
            links.append({"title": fix_mojibake(title), "url": url})
    return links


def parse_asset_links(links_text: str) -> dict[str, str]:
    """Parse asset Links field ('Label:URL' per line) into a dict."""
    result: dict[str, str] = {}
    for line in links_text.split("\n"):
        line = line.strip()
        if not line:
            continue
        match = re.match(r"^([^:]+?):\s*(https?://.+)$", line)
        if match:
            label = fix_mojibake(match.group(1).strip())
            url = match.group(2).strip()
            result[label] = url
    return result
