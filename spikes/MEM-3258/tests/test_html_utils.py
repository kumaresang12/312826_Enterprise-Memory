from html_utils import fix_mojibake, strip_html, truncate_text, extract_kx_links, parse_asset_links


def test_fix_mojibake_right_quote():
    assert "\u2019" in fix_mojibake("company\u00e2\u0080\u0099s")


def test_fix_mojibake_en_dash():
    assert "\u2013" in fix_mojibake("2020\u00e2\u0080\u00932025")


def test_fix_mojibake_clean_text():
    assert fix_mojibake("Hello world") == "Hello world"


def test_strip_html_basic():
    result = strip_html("<p>Hello <b>world</b></p>")
    assert result == "Hello world"


def test_strip_html_with_entities():
    result = strip_html("&amp; &lt;tag&gt;")
    assert result == "& <tag>"


def test_strip_html_none():
    assert strip_html(None) == ""


def test_truncate_text_within_limit():
    text = "Short text."
    assert truncate_text(text, 100) == text


def test_truncate_text_at_sentence():
    text = "First sentence. Second sentence. Third sentence."
    result = truncate_text(text, 35)
    assert result == "First sentence. Second sentence."


def test_truncate_text_no_sentence_boundary():
    text = "A" * 200
    result = truncate_text(text, 100)
    assert len(result) == 103
    assert result.endswith("...")


def test_extract_kx_links():
    html = '<a href="https://kxdocuments.accenture.com/contribution/abc-123">Stage 0 Deck</a>'
    links = extract_kx_links(html)
    assert len(links) == 1
    assert links[0]["title"] == "Stage 0 Deck"
    assert links[0]["url"] == "https://kxdocuments.accenture.com/contribution/abc-123"


def test_extract_kx_links_filters_generic():
    html = '<a href="https://kxdocuments.accenture.com/x">click here</a>'
    links = extract_kx_links(html)
    assert len(links) == 0


def test_parse_asset_links():
    text = "Demo:https://mediaexchange.accenture.com/media/t/1_abc\nStage 0:https://kxdocuments.accenture.com/xyz"
    result = parse_asset_links(text)
    assert result["Demo"] == "https://mediaexchange.accenture.com/media/t/1_abc"
    assert result["Stage 0"] == "https://kxdocuments.accenture.com/xyz"


def test_parse_asset_links_empty():
    assert parse_asset_links("") == {}
    assert parse_asset_links("N/A") == {}
