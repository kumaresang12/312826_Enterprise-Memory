from data_loader import _split_and_label_urls, load_all_data


def test_load_all_data_returns_expected_keys():
    data = load_all_data()
    assert "master_solutions" in data
    assert "satellites" in data
    assert "asset_details" in data
    assert "solution_components" in data
    assert "featured_assets" in data
    assert "asset_extract" in data
    assert "offerings" in data


def test_master_solutions_count():
    data = load_all_data()
    assert len(data["master_solutions"]) == 147


def test_satellites_has_expected_keys():
    data = load_all_data()
    sats = data["satellites"]
    assert "narrative" in sats
    assert "csuite" in sats
    assert "usp" in sats
    assert "components" in sats
    assert "ecosystem" in sats
    assert "sustainability" in sats
    assert "st360" in sats
    assert "client_stories" in sats
    assert "thought_leadership" in sats
    assert "bpm" in sats
    assert "client_journey" in sats
    assert "custom" in sats
    assert "experts" in sats


def test_satellites_keyed_by_uid():
    data = load_all_data()
    narrative = data["satellites"]["narrative"]
    for key in list(narrative.keys())[:3]:
        assert len(key) > 10


def test_asset_details_structure():
    data = load_all_data()
    details = data["asset_details"]
    assert len(details) > 0
    sample_key = next(iter(details))
    assert isinstance(sample_key, tuple)
    assert len(sample_key) == 2


def test_solution_components_keyed_by_solution():
    data = load_all_data()
    components = data["solution_components"]
    assert len(components) > 100


def test_asset_extract_has_assets():
    data = load_all_data()
    extract = data["asset_extract"]
    assert len(extract) > 1000


def test_asset_extract_direct_links_are_labelled_lists():
    data = load_all_data()
    extract = data["asset_extract"]
    for uid, asset in extract.items():
        direct_links = asset["links"]["direct_links"]
        assert isinstance(direct_links, list), f"direct_links should be a list for {uid}"
        for entry in direct_links:
            assert "label" in entry and "url" in entry, f"Bad entry in {uid}: {entry}"
        break  # spot check first asset


def test_split_and_label_urls_empty():
    assert _split_and_label_urls("") == []
    assert _split_and_label_urls("nan") == []
    assert _split_and_label_urls(None) == []


def test_split_and_label_urls_single():
    result = _split_and_label_urls("https://demo.momentum.accenture.com/")
    assert len(result) == 1
    assert result[0]["url"] == "https://demo.momentum.accenture.com/"
    assert result[0]["label"] == "demo.momentum.accenture.com"


def test_split_and_label_urls_multi():
    raw = (
        "https://demo.momentum.accenture.com/;"
        "https://kxdocuments.accenture.com/contribution/abc123;"
        "https://mediaexchange.accenture.com/media/t/1_xyz"
    )
    result = _split_and_label_urls(raw)
    assert len(result) == 3
    assert result[0]["label"] == "demo.momentum.accenture.com"
    assert result[1]["label"] == "KX Document"
    assert result[2]["label"] == "Demo Video"


def test_split_and_label_urls_console_paths():
    raw = (
        "https://reinventionconsole.accenture.com/assetdatahub/explorer?x=1;"
        "https://reinventionconsole.accenture.com/genusecase/usecase-details/abc;"
        "https://reinventionconsole.accenture.com/explore/asset-details/xyz;"
        "https://reinventionconsole.accenture.com/omod/ioa"
    )
    result = _split_and_label_urls(raw)
    assert len(result) == 4
    assert result[0]["label"] == "Asset Data Hub"
    assert result[1]["label"] == "GenAI Use Case"
    assert result[2]["label"] == "Asset Detail Page"
    assert result[3]["label"] == "Reinvention Console"
