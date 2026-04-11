# tests/test_document_generator.py
import json
from pathlib import Path

from document_generator import generate_solution_documents, generate_asset_documents
from data_loader import load_all_data


def test_generate_solution_documents_creates_files(tmp_path):
    data = load_all_data()
    result = generate_solution_documents(data, output_dir=tmp_path)
    # Should create files for 147 solutions
    assert len(result) == 147
    # Each solution should have multiple files
    all_files = list(tmp_path.glob("*.txt"))
    assert len(all_files) > 147  # At least discovery + narrative per solution


def test_discovery_document_exists(tmp_path):
    data = load_all_data()
    generate_solution_documents(data, output_dir=tmp_path)
    discovery_files = list(tmp_path.glob("*--discovery.txt"))
    assert len(discovery_files) == 147


def test_discovery_document_content(tmp_path):
    data = load_all_data()
    generate_solution_documents(data, output_dir=tmp_path)
    # Pick a known solution
    doc = (tmp_path / "energy-enterprise-transformation-on-sap-technologies--discovery.txt").read_text()
    assert "Energy Enterprise Transformation" in doc
    assert len(doc) > 500  # Not empty


def test_assets_in_context_document(tmp_path):
    data = load_all_data()
    generate_solution_documents(data, output_dir=tmp_path)
    doc_path = tmp_path / "energy-enterprise-transformation-on-sap-technologies--assets-in-context.txt"
    assert doc_path.exists()
    content = doc_path.read_text()
    assert "GenWizard" in content  # Known asset for this solution


def test_generate_asset_documents_deduplication(tmp_path):
    data = load_all_data()
    result = generate_asset_documents(data, output_dir=tmp_path)
    # Should have ~1,567 unique assets, not duplicated per solution
    asset_files = list(tmp_path.glob("asset--*.txt"))
    assert 1400 < len(asset_files) < 1700


def test_asset_document_content(tmp_path):
    data = load_all_data()
    generate_asset_documents(data, output_dir=tmp_path)
    # Find any asset document and check it has prose content
    asset_files = list(tmp_path.glob("asset--*.txt"))
    assert len(asset_files) > 0
    content = asset_files[0].read_text()
    assert len(content) > 100  # Should have substantive content
