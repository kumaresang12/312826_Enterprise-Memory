# tests/test_companion_data_generator.py
import json
from pathlib import Path

from companion_data_generator import (
    generate_solution_companions,
    generate_asset_catalog,
    generate_asset_files,
    generate_indexes,
)
from data_loader import load_all_data
from em_ingestor import _asset_source_id
from slugify import slugify


def test_generate_solution_companions(tmp_path):
    data = load_all_data()
    result = generate_solution_companions(data, output_dir=tmp_path)
    assert len(result) == 147
    # Check one file
    sample_path = list(result.values())[0]
    companion = json.loads(sample_path.read_text())
    assert "slug" in companion
    assert "name" in companion
    assert "uid" in companion
    assert "deep_link" in companion
    assert "assets" in companion
    assert "kx_documents" in companion


def test_companion_has_solution_specific_asset_data(tmp_path):
    data = load_all_data()
    result = generate_solution_companions(data, output_dir=tmp_path)
    # Find Energy SAP solution
    for slug, path in result.items():
        if "energy-enterprise-transformation" in slug:
            companion = json.loads(path.read_text())
            assert len(companion["assets"]) > 0
            asset = companion["assets"][0]
            assert "is_featured" in asset
            assert "offering" in asset or "offerings" in asset
            assert "links" in asset
            break


def test_generate_asset_files(tmp_path):
    data = load_all_data()
    result = generate_asset_files(data, output_dir=tmp_path)
    assert len(result) > 1000

    # Check one file has all expected sections
    sample_path = list(result.values())[0]
    asset = json.loads(sample_path.read_text())

    # Base fields
    assert "name" in asset
    assert "slug" in asset
    assert "em_slug" in asset

    # Sections
    assert "catalog_links" in asset
    assert isinstance(asset["catalog_links"], dict)

    assert "contacts" in asset
    contacts = asset["contacts"]
    assert "owner" in contacts
    assert "poc" in contacts
    assert "sponsor" in contacts

    assert "metadata" in asset
    metadata = asset["metadata"]
    for key in ("platform", "asset_type", "asset_sub_type", "is_genai", "is_demo",
                "is_monetized", "is_catalogued", "onboarding_status", "version_uid"):
        assert key in metadata, f"metadata missing key: {key}"

    assert "client_stories" in asset
    assert isinstance(asset["client_stories"], list)

    assert "benefits" in asset
    assert isinstance(asset["benefits"], list)

    assert "description" in asset
    desc = asset["description"]
    assert "description" in desc
    assert "short_description" in desc
    assert "use_case" in desc

    assert "solutions" in asset
    assert isinstance(asset["solutions"], list)


def test_asset_file_has_client_stories_with_urls(tmp_path):
    data = load_all_data()
    result = generate_asset_files(data, output_dir=tmp_path)

    # Find an asset that has client stories
    found = False
    for slug, path in result.items():
        asset = json.loads(path.read_text())
        stories = asset.get("client_stories", [])
        if stories:
            found = True
            for story in stories:
                assert "url" in story, f"client story missing 'url' key in {slug}"
                assert "client_name" in story
                assert "title" in story
                assert "description" in story
            break

    assert found, "No asset files with client_stories found — check data fixture"


def test_asset_file_has_em_slug(tmp_path):
    data = load_all_data()
    result = generate_asset_files(data, output_dir=tmp_path)

    sample_slug, sample_path = next(iter(result.items()))
    asset = json.loads(sample_path.read_text())

    # em_slug must match what _asset_source_id() produces stripped of "asset." prefix
    expected_source_id = _asset_source_id(f"asset--{sample_slug}")
    expected_em_slug = expected_source_id.replace("asset.", "", 1)
    assert asset["em_slug"] == expected_em_slug


def test_generate_indexes(tmp_path):
    data = load_all_data()
    paths = generate_indexes(data, output_dir=tmp_path)
    assert "industry_index" in paths
    assert "platform_index" in paths

    industry = json.loads(paths["industry_index"].read_text())
    assert "Banking" in industry or "banking" in str(industry.keys()).lower()

    platform = json.loads(paths["platform_index"].read_text())
    assert len(platform) > 10  # 17 platforms


def test_companion_asset_entries_have_catalog_links(tmp_path):
    data = load_all_data()
    result = generate_solution_companions(data, output_dir=tmp_path)
    # Find Energy SAP (energy-enterprise-transformation) or any companion with catalog_links
    found = False
    for slug, path in result.items():
        companion = json.loads(path.read_text())
        for asset in companion.get("assets", []):
            catalog_links = asset.get("catalog_links", {})
            if catalog_links:
                found = True
                assert isinstance(catalog_links, dict)
                # At least one of the standard link keys should be present
                known_keys = {"direct_links", "demo_videos", "microsite", "product_roadmap", "additional_docs", "press_release"}
                assert known_keys & catalog_links.keys(), f"No known link keys in catalog_links: {catalog_links.keys()}"
                break
        if found:
            break
    assert found, "No companion asset with non-empty catalog_links found"


def test_companion_asset_entries_have_contacts(tmp_path):
    data = load_all_data()
    result = generate_solution_companions(data, output_dir=tmp_path)
    # Every asset entry must have a contacts dict with owner, poc, sponsor keys
    sample_companion = json.loads(next(iter(result.values())).read_text())
    # Check at least one companion has assets with contacts
    for slug, path in result.items():
        companion = json.loads(path.read_text())
        if companion.get("assets"):
            asset = companion["assets"][0]
            assert "contacts" in asset, f"Asset in {slug} missing 'contacts'"
            contacts = asset["contacts"]
            assert "owner" in contacts
            assert "poc" in contacts
            assert "sponsor" in contacts
            break


def test_companion_asset_entries_have_client_stories(tmp_path):
    data = load_all_data()
    result = generate_solution_companions(data, output_dir=tmp_path)
    # Find any companion with an asset that has client_stories
    found = False
    for slug, path in result.items():
        companion = json.loads(path.read_text())
        for asset in companion.get("assets", []):
            stories = asset.get("client_stories", [])
            if stories:
                found = True
                for story in stories:
                    assert "url" in story, f"client story missing 'url' key in companion {slug}"
                    assert "client_name" in story
                    assert "title" in story
                    assert "description" in story
                break
        if found:
            break
    assert found, "No companion asset with client_stories found"


def test_companion_asset_entries_have_is_demo(tmp_path):
    data = load_all_data()
    result = generate_solution_companions(data, output_dir=tmp_path)
    # Every asset entry must have is_demo key
    for slug, path in result.items():
        companion = json.loads(path.read_text())
        if companion.get("assets"):
            asset = companion["assets"][0]
            assert "is_demo" in asset, f"Asset in companion {slug} missing 'is_demo'"
            assert isinstance(asset["is_demo"], bool)
            break


def test_companion_experts_are_emails(tmp_path):
    data = load_all_data()
    result = generate_solution_companions(data, output_dir=tmp_path)
    # Find a companion with experts and verify each is a @accenture.com email
    found = False
    for slug, path in result.items():
        companion = json.loads(path.read_text())
        experts = companion.get("experts", [])
        if experts:
            found = True
            for expert in experts:
                assert isinstance(expert, str), f"Expert should be a string email, got {type(expert)}"
                assert expert.endswith("@accenture.com"), f"Expert email missing @accenture.com domain: {expert}"
                local_part = expert.replace("@accenture.com", "")
                assert "." in local_part, f"Expert local part should be dotted: {local_part}"
                parts = local_part.split(".")
                assert all(p.isalpha() and p for p in parts), f"Expert local part has non-alpha parts: {parts}"
            break
    assert found, "No companion with experts found"


def test_companion_has_experts_deep_link(tmp_path):
    data = load_all_data()
    result = generate_solution_companions(data, output_dir=tmp_path)
    # Find a companion with a non-empty experts_deep_link
    found = False
    for slug, path in result.items():
        companion = json.loads(path.read_text())
        deep_link = companion.get("experts_deep_link", "")
        if deep_link:
            found = True
            assert "preview-who/experts" in deep_link, (
                f"experts_deep_link missing expected path 'preview-who/experts': {deep_link}"
            )
            assert "/digitalbriefcase/new/briefcase/" in deep_link, (
                f"experts_deep_link missing /digitalbriefcase/ prefix: {deep_link}"
            )
            break
    assert found, "No companion with non-empty experts_deep_link found"


def test_companion_deep_link_has_digitalbriefcase_prefix(tmp_path):
    data = load_all_data()
    result = generate_solution_companions(data, output_dir=tmp_path)
    for slug, path in result.items():
        companion = json.loads(path.read_text())
        deep_link = companion.get("deep_link", "")
        if deep_link:
            assert "/digitalbriefcase/new/briefcase/" in deep_link, (
                f"deep_link in {slug} missing /digitalbriefcase/ prefix: {deep_link}"
            )
            break


def test_companion_asset_direct_links_are_labelled_lists(tmp_path):
    data = load_all_data()
    result = generate_solution_companions(data, output_dir=tmp_path)
    found = False
    for slug, path in result.items():
        companion = json.loads(path.read_text())
        for asset in companion.get("assets", []):
            direct_links = asset.get("catalog_links", {}).get("direct_links", [])
            if direct_links:
                found = True
                assert isinstance(direct_links, list)
                for link in direct_links:
                    assert "label" in link, f"direct_links entry missing 'label': {link}"
                    assert "url" in link, f"direct_links entry missing 'url': {link}"
                    assert link["url"].startswith("http"), f"direct_links URL invalid: {link['url']}"
                break
        if found:
            break
    assert found, "No companion asset with direct_links found"
