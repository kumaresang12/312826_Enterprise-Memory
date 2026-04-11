# tests/test_selection_service.py
from selection_service import (
    deduplicate_candidates,
    identify_entities,
    load_companion,
    filter_companion_sections,
    parse_selection_response,
    Entity,
)


def test_deduplicate_candidates():
    chunks = [
        {"source_id": "sol-a", "similarity_percentage": 90.0},
        {"source_id": "sol-a", "similarity_percentage": 85.0},
        {"source_id": "sol-b", "similarity_percentage": 80.0},
        {"source_id": "sol-a", "similarity_percentage": 70.0},
        {"source_id": "sol-c", "similarity_percentage": 60.0},
    ]
    result = deduplicate_candidates(chunks, top_k=3)
    assert len(result) == 3
    assert result[0]["slug"] == "sol-a"
    assert result[0]["similarity"] == 90.0
    assert result[1]["slug"] == "sol-b"
    assert result[2]["slug"] == "sol-c"


def test_identify_entities_solution_with_chunk_count():
    """3 chunks from the same solution — chunk_count=3, confidence=max, all doc types collected."""
    chunks = [
        {"source_id": "energy-sap", "file_name": "energy-sap--usp.txt", "similarity_percentage": 90.0},
        {"source_id": "energy-sap", "file_name": "energy-sap--discovery.txt", "similarity_percentage": 85.0},
        {"source_id": "energy-sap", "file_name": "energy-sap--case-study.txt", "similarity_percentage": 70.0},
    ]
    entities = identify_entities(chunks)
    assert len(entities) == 1
    e = entities[0]
    assert e.entity_type == "solution"
    assert e.slug == "energy-sap"
    assert e.chunk_count == 3
    assert e.confidence == 90.0
    assert "usp" in e.content_types
    assert "discovery" in e.content_types
    assert "case-study" in e.content_types


def test_identify_entities_asset_content_type():
    """Asset chunk should have content_types=["asset"] and chunk_count=1."""
    chunks = [
        {"source_id": "asset.genwizard-for-sap", "file_name": "asset--genwizard-for-sap.txt", "similarity_percentage": 88.0},
    ]
    entities = identify_entities(chunks)
    assert len(entities) == 1
    e = entities[0]
    assert e.entity_type == "asset"
    assert e.slug == "genwizard-for-sap"
    assert e.content_types == ["asset"]
    assert e.chunk_count == 1


def test_identify_entities_mixed_ordering():
    """3 entities at different confidences — verify sorted descending."""
    chunks = [
        {"source_id": "sol-low", "file_name": "sol-low--overview.txt", "similarity_percentage": 60.0},
        {"source_id": "asset.asset-mid", "file_name": "asset--asset-mid.txt", "similarity_percentage": 75.0},
        {"source_id": "sol-high", "file_name": "sol-high--usp.txt", "similarity_percentage": 92.0},
    ]
    entities = identify_entities(chunks)
    assert len(entities) == 3
    assert entities[0].slug == "sol-high"
    assert entities[0].confidence == 92.0
    assert entities[1].slug == "asset-mid"
    assert entities[1].confidence == 75.0
    assert entities[2].slug == "sol-low"
    assert entities[2].confidence == 60.0


def test_identify_entities_no_cutoff():
    """20 chunks from 20 different entities — all 20 should be returned."""
    chunks = [
        {"source_id": f"sol-{i}", "file_name": f"sol-{i}--overview.txt", "similarity_percentage": float(i)}
        for i in range(20)
    ]
    entities = identify_entities(chunks)
    assert len(entities) == 20


# --- filter_companion_sections tests ---


def test_filter_companion_sections_solution():
    """Solution companion filtered to [assets, experts] keeps base fields + selected sections."""
    data = {
        "name": "My Solution",
        "slug": "my-solution",
        "uid": "123",
        "deep_link": "https://example.com",
        "kx_documents": [{"title": "doc1"}],
        "experts": [{"name": "Alice"}],
        "experts_deep_link": "https://experts.com",
        "offerings": ["offer1"],
        "asset_summary": "summary text",
        "assets": [{"name": "asset1"}],
        "industries": ["tech"],
        "services": ["consulting"],
    }
    result = filter_companion_sections(data, "solution", ["assets", "experts"])

    # Base fields always present
    assert result["name"] == "My Solution"
    assert result["slug"] == "my-solution"
    assert result["uid"] == "123"
    assert result["deep_link"] == "https://example.com"

    # Selected sections present
    assert result["assets"] == [{"name": "asset1"}]
    assert result["experts"] == [{"name": "Alice"}]

    # Non-selected sections excluded
    assert "kx_documents" not in result
    assert "experts_deep_link" not in result
    assert "offerings" not in result
    assert "asset_summary" not in result
    assert "industries" not in result
    assert "services" not in result


def test_filter_companion_sections_asset():
    """Asset companion filtered to [catalog_links, contacts] keeps base fields + selected sections."""
    data = {
        "name": "My Asset",
        "slug": "my-asset",
        "em_slug": "my-asset-em",
        "catalog_links": ["https://catalog.com"],
        "client_stories": ["story1"],
        "benefits": ["benefit1"],
        "description": "desc",
        "contacts": [{"name": "Bob"}],
        "solutions": ["sol1"],
        "metadata": {"key": "val"},
    }
    result = filter_companion_sections(data, "asset", ["catalog_links", "contacts"])

    # Base fields always present
    assert result["name"] == "My Asset"
    assert result["slug"] == "my-asset"
    assert result["em_slug"] == "my-asset-em"

    # Selected sections present
    assert result["catalog_links"] == ["https://catalog.com"]
    assert result["contacts"] == [{"name": "Bob"}]

    # Non-selected sections excluded
    assert "client_stories" not in result
    assert "benefits" not in result
    assert "description" not in result
    assert "solutions" not in result
    assert "metadata" not in result


def test_filter_companion_sections_all():
    """sections=None returns everything unchanged."""
    data = {
        "name": "Solution",
        "slug": "sol",
        "uid": "1",
        "deep_link": "link",
        "experts": [{"name": "Alice"}],
        "industries": ["tech"],
    }
    result = filter_companion_sections(data, "solution", None)
    assert result is data  # Same object, unchanged


# --- parse_selection_response tests ---


def test_parse_selection_response_valid():
    """Valid ENTITIES + SECTIONS lines are parsed correctly."""
    candidates = [
        Entity(entity_type="solution", slug="energy-sap", confidence=90.0),
        Entity(entity_type="asset", slug="genwizard", confidence=85.0),
        Entity(entity_type="solution", slug="cloud-migrate", confidence=70.0),
    ]
    response = "ENTITIES: energy-sap, genwizard\nSECTIONS: experts, assets, catalog_links"
    slugs, sections = parse_selection_response(response, candidates)
    assert slugs == ["energy-sap", "genwizard"]
    assert sections == ["experts", "assets", "catalog_links"]


def test_parse_selection_response_filters_invalid_slugs():
    """Slugs not in the candidate list are removed."""
    candidates = [
        Entity(entity_type="solution", slug="energy-sap", confidence=90.0),
    ]
    response = "ENTITIES: energy-sap, nonexistent-slug, another-bad\nSECTIONS: experts"
    slugs, sections = parse_selection_response(response, candidates)
    assert slugs == ["energy-sap"]
    assert sections == ["experts"]


def test_parse_selection_response_filters_invalid_sections():
    """Invalid section names are removed."""
    candidates = [
        Entity(entity_type="solution", slug="sol-a", confidence=90.0),
    ]
    response = "ENTITIES: sol-a\nSECTIONS: experts, fake_section, assets, blah"
    slugs, sections = parse_selection_response(response, candidates)
    assert slugs == ["sol-a"]
    assert sections == ["experts", "assets"]


def test_parse_selection_response_malformed():
    """Garbled response returns ([], [])."""
    candidates = [
        Entity(entity_type="solution", slug="sol-a", confidence=90.0),
    ]
    response = "I think you should look at sol-a because it has great experts."
    slugs, sections = parse_selection_response(response, candidates)
    assert slugs == []
    assert sections == []
